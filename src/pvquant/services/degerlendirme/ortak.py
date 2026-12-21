"""T5 ortak yardımcılar (SAF): künye, birim/zaman kuralları ve metrik çekirdeği. DB yok, ağ yok, saat okunmaz."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from pvquant.services.degerlendirme import DENEY_SURUMU

VERI_TURLERI = ("sentetik", "gecmise_donuk", "ileriye_donuk")


def utc_damga(s) -> pd.Series:
    """Zaman sütununu tz-aware UTC'ye çevirir (naif damga UTC sayılır — pvquant.zaman.utc ile aynı kural)."""
    return pd.to_datetime(s, utc=True)


def sayi(v):
    """Sonlu sayı → float, aksi None (NaN/inf JSON'a sızmaz)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def oran_pct(pay, payda):
    """Payda sıfır/eksik → None (oran uydurulmaz)."""
    p, q = sayi(pay), sayi(payda)
    if p is None or q is None or q == 0.0:
        return None
    return p / q * 100.0


def kunye(*, tenant_id=None, plant_id=None, veri_turu: str, hedef_bas=None, hedef_bit=None, kesim=None, saat_dilimi: str | None = None,
          kaynak: str | None = None, model: dict | None = None, kalibrasyon_id=None, aralik_dk: int = 60, ek: dict | None = None) -> dict:
    """Her T5 çıktısının izlenebilirlik künyesi. Sır/dosya yolu taşımaz; kimlikler metne çevrilir. `veri_turu` zorunlu ve kapalı kümeden."""
    if veri_turu not in VERI_TURLERI:
        raise ValueError("veri_turu " + "|".join(VERI_TURLERI))
    try:
        from pvquant.surum import yazilim_surumu
        surum = yazilim_surumu()
    except Exception:   # sürüm okunamazsa künye yine üretilir
        surum = None

    def _t(x):
        return None if x is None else pd.Timestamp(x).isoformat()
    k = {"kapsam": {"kurulus": None if tenant_id is None else str(tenant_id), "santral": None if plant_id is None else str(plant_id)},
         "yazilim_surumu": surum, "deney_surumu": DENEY_SURUMU, "veri_turu": veri_turu,
         "hedef_donem": {"bas": _t(hedef_bas), "bit": _t(hedef_bit)}, "kesim_zamani": _t(kesim), "saat_dilimi": saat_dilimi,
         "zaman_tabani": "UTC, aralık başı damgası", "kaynak": kaynak, "model": model or None,
         "kalibrasyon_id": None if kalibrasyon_id is None else str(kalibrasyon_id),
         "birimler": {"guc": "kW", "enerji": "kWh", "aralik_dk": int(aralik_dk), "sapma_isareti": "tahmin − gerçekleşen"}}
    if ek:
        k.update(ek)
    return k


def nokta_metrikleri(gercek_kw: pd.Series, tahmin_kw: pd.Series, kapasite_kwp: float | None, aralik_dk: int = 60) -> dict:
    """Aynı indeksli iki seri (kW) → n, gerçek toplamı (kW ve kWh), WMAPE, MAE, RMSE, nMAE (% kWp), işaretli sapma (tahmin − gerçek).
    Çağıran ortak saat kümesini ÖNCEDEN kurar; burada eksik satır atılmaz (eksik → hata: sessiz küçülme yok). Payda 0 → oran None."""
    g = pd.to_numeric(gercek_kw, errors="coerce").astype(float)
    p = pd.to_numeric(tahmin_kw, errors="coerce").astype(float)
    if len(g) != len(p) or g.isna().any() or p.isna().any():
        raise ValueError("nokta_metrikleri: ortak küme eksiksiz verilmelidir (eksik değer/uzunluk farkı)")
    n = len(g)
    if n == 0:
        return {"n": 0, "gercek_kw_toplami": None, "gercek_kwh": None, "wmape_pct": None, "mae_kw": None, "rmse_kw": None, "nmae_pct": None,
                "sapma_pct": None, "mutlak_hata_kw_toplami": None}
    h = p.values - g.values
    gt = float(g.sum())
    kap = sayi(kapasite_kwp)
    return {"n": int(n), "gercek_kw_toplami": gt, "gercek_kwh": gt * aralik_dk / 60.0, "wmape_pct": oran_pct(np.abs(h).sum(), gt),
            "mae_kw": float(np.abs(h).mean()), "rmse_kw": float(np.sqrt((h ** 2).mean())),
            "nmae_pct": (None if not kap else float(np.abs(h).mean()) / kap * 100.0), "sapma_pct": oran_pct(h.sum(), gt),
            "mutlak_hata_kw_toplami": float(np.abs(h).sum())}


def pinball_kaybi(gercek: np.ndarray, kantil: np.ndarray, tau: float) -> float:
    """Ortalama kantil (pinball) kaybı, kW. gercek/kantil eşit uzunlukta, eksiksiz."""
    d = np.asarray(gercek, dtype=float) - np.asarray(kantil, dtype=float)
    return float(np.mean(np.maximum(tau * d, (tau - 1.0) * d)))


def aralik_skoru(gercek: np.ndarray, alt: np.ndarray, ust: np.ndarray, alpha: float = 0.2) -> float:
    """Winkler aralık skoru (ortalama, kW): genişlik + (2/α)·dışarıda kalma. Küçük = iyi; yalnız genişleterek iyileşmez."""
    g, lo, hi = (np.asarray(x, dtype=float) for x in (gercek, alt, ust))
    return float(np.mean((hi - lo) + (2.0 / alpha) * np.maximum(lo - g, 0.0) + (2.0 / alpha) * np.maximum(g - hi, 0.0)))


def bant_metrikleri(gercek_kw: pd.Series, alt_kw: pd.Series, ust_kw: pd.Series, p50_kw: pd.Series | None = None, alpha: float = 0.2) -> dict:
    """Ortak bant kümesinde (alt/üst uçları dolu saatler — çağıran kurar) PICP, ortalama genişlik, kantil kaybı ve aralık skoru."""
    g = pd.to_numeric(gercek_kw, errors="coerce").astype(float).values
    lo = pd.to_numeric(alt_kw, errors="coerce").astype(float).values
    hi = pd.to_numeric(ust_kw, errors="coerce").astype(float).values
    if len(g) == 0:
        return {"n_bant": 0, "picp80_pct": None, "genislik_kw": None, "kantil_kaybi_kw": None, "aralik_skoru_kw": None, "ters_sira": 0}
    if np.isnan(g).any() or np.isnan(lo).any() or np.isnan(hi).any():
        raise ValueError("bant_metrikleri: ortak bant kümesi eksiksiz verilmelidir")
    kk = [pinball_kaybi(g, lo, alpha / 2.0), pinball_kaybi(g, hi, 1.0 - alpha / 2.0)]
    if p50_kw is not None:
        m = pd.to_numeric(p50_kw, errors="coerce").astype(float).values
        if not np.isnan(m).any():
            kk.append(pinball_kaybi(g, m, 0.5))
    return {"n_bant": len(g), "picp80_pct": float(((g >= lo) & (g <= hi)).mean() * 100.0), "genislik_kw": float((hi - lo).mean()),
            "kantil_kaybi_kw": float(np.mean(kk)), "aralik_skoru_kw": aralik_skoru(g, lo, hi, alpha), "ters_sira": int((lo > hi).sum())}


def yuvarla(nesne, hane: int = 4):
    """Sunum yuvarlaması (yalnız gösterim/dışa aktarım; hesap ham değerle yapılır). Sözlük/liste içinde özyinelemeli."""
    if isinstance(nesne, dict):
        return {k: yuvarla(v, hane) for k, v in nesne.items()}
    if isinstance(nesne, (list, tuple)):
        return [yuvarla(v, hane) for v in nesne]
    if isinstance(nesne, bool) or nesne is None:
        return nesne
    if isinstance(nesne, (float, np.floating)):
        return None if not math.isfinite(float(nesne)) else round(float(nesne), hane)
    if isinstance(nesne, np.integer):
        return int(nesne)
    return nesne
