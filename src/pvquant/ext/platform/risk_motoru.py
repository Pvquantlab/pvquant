"""F2 (02.12.2026) — saatlik finansal risk motoru: beklenen E[EDT + KÜPST] ve kantiller, SENARYO dağılımından.

SAF modül (DB/ağ yok). Kurallar yeniden yazılmaz: birim fiyatlar `dengesizlik.birim_fiyatlar` (k/l, V, B, AFL; yöne ve teslim gününe bağlı) ve
KÜPST çerçevesi `kurallar.parametre_cercevesi` (m, n, taban, net sapma) ile aynı tablodan gelir; saatlik aritmetik `dengesizlik.saatlik`
ile birebirdir (pozisyon = program, BUDÜP = program, UEÇM = 0; test_f2_risk_motoru eşdeğerlik testi). Yeni finansal formül yoktur.

Senaryo üretimi (C11): gerçekleşen üretim, tahmin bandının (P10/P50/P90) parçalı doğrusal kantil fonksiyonundan, gün içi ρ korelasyonlu
Gauss kopulasıyla örneklenir; saatlik kantiller TOPLANMAZ — gün ve dönem dağılımı senaryo toplamlarından okunur. Sistem yönü ve SMF
yayılımı açık varsayımdır (geçmişten ya da varsayılan; her ikisi de çıktıda yazılır). P50 planı gerçekleşme sayılmaz: her program için
gerçekleşen aynı senaryo kümesinden gelir (N1 — döngüsel «revizyon farkı» yok). KÜPST'lü kantil kapalı formülle değil, aynı senaryo
kümesinde beklenen maliyeti en küçükleyen kantil taranarak bulunur (τ_senaryo); kural τ* (`optimal_teklif_kantili`) ayrıca verilir.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import kurallar as kr

YONLER = ("acik", "fazla", "dengede")
VARSAYILAN_YON = {"acik": 0.5, "fazla": 0.5, "dengede": 0.0}   # senaryo_spread ile aynı varsayım (yön bilgisi yoksa)
VARSAYILAN_SPREAD = {"acik": 0.2, "fazla": 0.2}                # SMF = PTF·(1 ± spread); senaryo_spread ile aynı
VARSAYILAN_RHO = 0.5                                             # gün içi saatler arası korelasyon (kopula); açık varsayım
KANTIL_IZGARASI = tuple(round(x, 2) for x in np.arange(0.05, 0.96, 0.05))


def _phi(z: np.ndarray) -> np.ndarray:
    """Standart normal dağılım fonksiyonu Φ(z) = ½(1 + erf(z/√2)); erf için Abramowitz–Stegun 7.1.26 (|hata| < 1,5e-7) — bağımlılıksız.
    Faz 3 tur 2 düzeltmesi: 7.1.26 erf'in argümanı x = |z|/√2'dir; t daha önce |z| ile kuruluyordu (Φ hatası 0,037'ye kadar, alt kuyruk gerilmiş)."""
    x = np.abs(np.asarray(z, dtype=float)) / np.sqrt(2.0)
    t = 1.0 / (1.0 + 0.3275911 * x)
    y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-x * x)
    return np.where(z >= 0, 0.5 * (1.0 + y), 0.5 * (1.0 - y))


def kantil_fonksiyonu(u: np.ndarray, p10: np.ndarray, p50: np.ndarray, p90: np.ndarray, ust_sinir: float | None = None) -> np.ndarray:
    """Parçalı doğrusal kantil: (0,1 → P10), (0,5 → P50), (0,9 → P90); alt kuyruk 0'a, üst kuyruk P50–P90 eğimiyle uzar; [0, üst sınır] kırpılır.
    u: (S, H) ya da (H,); p*: (H,). Bant bozuksa (p10 > p50 ya da p50 > p90) sıralanır (uydurulmaz, yalnız tutarlılık)."""
    lo = np.minimum(np.minimum(p10, p50), p90); hi = np.maximum(np.maximum(p10, p50), p90); mid = np.clip(p50, lo, hi)
    u = np.asarray(u, dtype=float)
    alt = np.clip(lo - lo * (0.1 - u) / 0.1, 0.0, None)                      # u < 0,1
    orta1 = lo + (mid - lo) * (u - 0.1) / 0.4                                 # 0,1 ≤ u < 0,5
    orta2 = mid + (hi - mid) * (u - 0.5) / 0.4                                # 0,5 ≤ u ≤ 0,9
    ust = hi + (hi - mid) * (u - 0.9) / 0.4                                   # u > 0,9
    q = np.where(u < 0.1, alt, np.where(u < 0.5, orta1, np.where(u <= 0.9, orta2, ust)))
    q = np.clip(q, 0.0, None)
    if ust_sinir is not None and ust_sinir > 0:
        q = np.minimum(q, ust_sinir)
    return q


def senaryo_uret(p10: np.ndarray, p50: np.ndarray, p90: np.ndarray, gun_idx: np.ndarray, n: int = 400, rho: float = VARSAYILAN_RHO,
                 seed: int = 0, ust_sinir: float | None = None) -> np.ndarray:
    """(n, H) gerçekleşen senaryoları. gun_idx: saat → gün sırası (0..D−1); aynı günün saatleri √ρ·Z_gün + √(1−ρ)·ε_saat ile bağlanır."""
    rng = np.random.default_rng(seed)
    n_saat = len(p50); n_gun = int(gun_idx.max()) + 1 if n_saat else 0
    z_gun = rng.standard_normal((n, n_gun)); eps = rng.standard_normal((n, n_saat))
    z = np.sqrt(rho) * z_gun[:, gun_idx] + np.sqrt(1.0 - rho) * eps
    u = _phi(z)
    return kantil_fonksiyonu(u, p10, p50, p90, ust_sinir)


def yon_senaryolari(olasilik: pd.DataFrame, gun_idx: np.ndarray, n: int, rho: float = VARSAYILAN_RHO, seed: int = 1) -> np.ndarray:
    """(n, H) yön kodları (0 = acik, 1 = fazla, 2 = dengede). olasilik: index saat, kolonlar acik/fazla/dengede (satır toplamı 1)."""
    rng = np.random.default_rng(seed)
    n_saat = len(olasilik); n_gun = int(gun_idx.max()) + 1 if n_saat else 0
    z = np.sqrt(rho) * rng.standard_normal((n, n_gun))[:, gun_idx] + np.sqrt(1.0 - rho) * rng.standard_normal((n, n_saat))
    u = _phi(z)
    p = olasilik[list(YONLER)].to_numpy(dtype=float); p = p / np.clip(p.sum(axis=1, keepdims=True), 1e-9, None)
    c = np.cumsum(p, axis=1)   # (H, 3)
    return (u[:, :, None] > c[None, :, :]).sum(axis=2).clip(0, 2)


@dataclass
class SaatlikFiyatCercevesi:
    """Yöne göre birim fiyatlar (p_neg/p_poz, H×3) ve KÜPST çerçevesi — kural tablolarından BİR kez; senaryolar vektörel kullanır."""
    idx: pd.DatetimeIndex
    ptf: np.ndarray
    smf_yon: np.ndarray          # (H, 3) yöne göre SMF senaryosu
    p_neg: np.ndarray            # (H, 3)
    p_poz: np.ndarray            # (H, 3)
    m: np.ndarray
    n: np.ndarray
    taban: np.ndarray
    kural_surumu: list[str] = field(default_factory=list)
    yon_eksik: np.ndarray | None = None


def fiyat_cercevesi(idx: pd.DatetimeIndex, ptf: pd.Series, spread: dict[str, float], kat: d.Katsayilar | None, segment: str | None,
                    ariza_sayisi: int = 0, luy_istisna: bool = False, smf: pd.Series | None = None) -> SaatlikFiyatCercevesi:
    """Her yön için `dengesizlik.birim_fiyatlar` (aynı kural tablosu). SMF: verilmişse (gerçek/D-1) o; yoksa PTF·(1+spread) açıkta, PTF·(1−spread) fazlada, PTF dengede."""
    kat = kat or d.Katsayilar()
    ptf_s = ptf.reindex(idx).astype(float)
    smf_yon = np.zeros((len(idx), 3)); p_neg = np.zeros((len(idx), 3)); p_poz = np.zeros((len(idx), 3)); eksik = np.zeros(len(idx), dtype=bool)
    for j, yn in enumerate(YONLER):
        if smf is not None and smf.reindex(idx).notna().all():
            smf_s = smf.reindex(idx).astype(float)
        else:
            carpan = 1.0 + float(spread.get("acik", VARSAYILAN_SPREAD["acik"])) if yn == "acik" else (1.0 - float(spread.get("fazla", VARSAYILAN_SPREAD["fazla"])) if yn == "fazla" else 1.0)
            smf_s = (ptf_s * carpan).clip(lower=0.0)
        f = d.birim_fiyatlar(ptf_s, smf_s, yn, segment=segment)
        smf_yon[:, j] = smf_s.values; p_neg[:, j] = f["p_neg"].values; p_poz[:, j] = f["p_poz"].values; eksik |= f["yon_eksik"].values
    prm = kr.parametre_cercevesi(idx, segment, ariza_sayisi, False, luy_istisna=luy_istisna)
    m = prm["m"].values.astype(float); n = prm["n"].values.astype(float)
    if kat.kupst_tolerans is not None:
        m = np.full(len(idx), float(kat.kupst_tolerans))
    if kat.kupst_n is not None:
        n = np.full(len(idx), float(kat.kupst_n))
    if not kat.kupst_kgup_yukumlu:
        n = np.zeros(len(idx))
    return SaatlikFiyatCercevesi(idx=idx, ptf=ptf_s.values, smf_yon=smf_yon, p_neg=p_neg, p_poz=p_poz, m=np.nan_to_num(m, nan=0.0), n=np.nan_to_num(n, nan=0.0),
                                 taban=prm["taban"].values.astype(float), kural_surumu=sorted(set(prm["surum"].astype(str))), yon_eksik=eksik)


def saatlik_maliyet(program: np.ndarray, gerceklesen: np.ndarray, yon: np.ndarray, fc: SaatlikFiyatCercevesi) -> dict[str, np.ndarray]:
    """(S, H) maliyetler — `dengesizlik.saatlik` aritmetiğiyle birebir (pozisyon = BUDÜP = program; UEÇM = 0):
    kayıp = (+sapma)·(PTF − P(+)) + (−sapma)·(P(−) − PTF); KÜPSM = max(|sapma| − m·program, 0); KÜPST = KÜPSM · max(taban, PTF, SMF) · n."""
    prog = np.asarray(program, dtype=float)[None, :]; ger = np.asarray(gerceklesen, dtype=float)
    h = np.arange(prog.shape[1])
    p_poz = fc.p_poz[h, yon]; p_neg = fc.p_neg[h, yon]; smf = fc.smf_yon[h, yon]
    sapma = ger - prog
    poz = np.clip(sapma, 0.0, None); neg = np.clip(-sapma, 0.0, None)
    edt_poz = poz * p_poz; edt_neg = neg * p_neg
    kayip = poz * (fc.ptf[None, :] - p_poz) + neg * (p_neg - fc.ptf[None, :])
    kupsm = np.clip(np.abs(sapma) - fc.m[None, :] * prog, 0.0, None)
    kupst = kupsm * np.maximum(np.maximum(fc.taban[None, :], fc.ptf[None, :]), smf) * fc.n[None, :]
    return {"sapma": sapma, "edt_poz": edt_poz, "edt_neg": edt_neg, "edt_net": edt_poz - edt_neg, "kayip": kayip, "kupst": kupst, "toplam": kayip + kupst}


def _kantiller(x: np.ndarray) -> dict:
    return {"p10": float(np.quantile(x, 0.10)), "p50": float(np.quantile(x, 0.50)), "p90": float(np.quantile(x, 0.90)), "ortalama": float(np.mean(x))}


def degerlendir(program: np.ndarray, senaryolar: np.ndarray, yon: np.ndarray, fc: SaatlikFiyatCercevesi, gun_idx: np.ndarray) -> dict:
    """Bir program için: saatlik beklenen maliyet, gün ve dönem dağılımı (senaryo toplamlarından), kalem ortalamaları."""
    c = saatlik_maliyet(program, senaryolar, yon, fc)
    gun_say = int(gun_idx.max()) + 1 if len(gun_idx) else 0
    gunler = []
    for g in range(gun_say):
        m = gun_idx == g
        t = c["toplam"][:, m].sum(axis=1)
        gunler.append({**_kantiller(t), "edt_kayip_tl": float(c["kayip"][:, m].sum(axis=1).mean()), "kupst_tl": float(c["kupst"][:, m].sum(axis=1).mean()),
                       "edt_net_tl": float(c["edt_net"][:, m].sum(axis=1).mean())})
    donem = c["toplam"].sum(axis=1)
    return {"saatlik_beklenen_tl": c["toplam"].mean(axis=0), "saatlik_p90_tl": np.quantile(c["toplam"], 0.9, axis=0), "saatlik_kupst_tl": c["kupst"].mean(axis=0),
            "saatlik_kayip_tl": c["kayip"].mean(axis=0), "gunler": gunler, "donem": _kantiller(donem),
            "kayip_tl": float(c["kayip"].sum(axis=1).mean()), "kupst_tl": float(c["kupst"].sum(axis=1).mean())}


def kantil_programi(tau: np.ndarray | float, p10: np.ndarray, p50: np.ndarray, p90: np.ndarray, ust_sinir: float | None = None) -> np.ndarray:
    """Kantil(ler)den program: aynı kantil fonksiyonu (senaryo üretimiyle tutarlı)."""
    t = np.broadcast_to(np.asarray(tau, dtype=float), p50.shape)
    return kantil_fonksiyonu(t, p10, p50, p90, ust_sinir)


def kural_tau(fc: SaatlikFiyatCercevesi, kat: d.Katsayilar | None, tarihler: list[date]) -> np.ndarray:
    """Saat başına kural τ* (`optimal_teklif_kantili`; teslim günü kuralı tarih parametresiyle). KÜPST içermez — kural tanımı böyledir."""
    j_a, j_f = YONLER.index("acik"), YONLER.index("fazla")
    return np.array([d.optimal_teklif_kantili(float(fc.ptf[h]), float(fc.smf_yon[h, j_a]), float(fc.smf_yon[h, j_f]), kat, tarih=tarihler[h]) for h in range(len(fc.ptf))])


def tau_senaryo(p10, p50, p90, senaryolar, yon, fc, gun_idx, ust_sinir=None, izgara=KANTIL_IZGARASI) -> tuple[float, dict]:
    """KÜPST'lü kantil: tek (dönem geneli) τ için beklenen maliyet taranır, en küçüğü seçilir. Kapalı formül değil, aynı senaryo kümesi."""
    en = None
    for t in izgara:
        r = degerlendir(kantil_programi(t, p10, p50, p90, ust_sinir), senaryolar, yon, fc, gun_idx)
        if en is None or r["donem"]["ortalama"] < en[1]["donem"]["ortalama"]:
            en = (float(t), r)
    return en if en else (0.5, {})
