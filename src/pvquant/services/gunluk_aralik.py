"""YH-006 (27.12.2026; kapsamlı ürün denetimi G2-B28, V2-Y01) — GÜNLÜK OLASI ARALIK: Tahminler, Yarının riski ve Paylaşım için TEK hesap yolu.

Eskiden üç yüzey üç ayrı yoldan gidiyordu: Tahminler (web) ve Paylaşım saatlik P10 / P90'ları TOPLUYOR (günlük aralık değildir: saatlerin tam
bağımlı olduğunu varsayar, aralığı şişirir), Yarının riski senaryo gün toplamının kantilini alıyordu — ama ufkun TAMAMI için tek seferde çekilen
senaryo kümesinden, yani aynı günün aralığı ufkun kaç gün olduğuna göre değişiyordu.

Burada her gün KENDİ saatlerinden, sabit tohumla hesaplanır: sonuç ufuktan, çağıran yüzeyden ve öteki günlerden bağımsızdır; aynı girdi her
yerde aynı sayıyı verir. Yöntem RC8'in «senaryo toplamı»dır: senaryolar üretilir, her senaryoda günün saatleri TOPLANIR, sonra kantil alınır.

Bu modül ÜRÜN zincirindedir (risk servisi, portföy / paylaşım servisi ve tahmin ucu çağırır). Değerlendirme paketi (`services/degerlendirme`,
deney yolu) ürün zincirine içe aktarılamaz (tests/test_t5_deney_yolu_siniri.py); oradaki `belirsizlik.gunluk_enerji_araligi` aynı formülün
deney tarafındaki eşidir ve iki işlevin aynı sayıyı verdiği testle sabitlenir (tests/test_yh006_gunluk_aralik.py). Saf: veritabanı ve ağ yok."""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.ext.platform import risk_motoru as rm

N_SENARYO = 400   # finansal_risk_service.N_SENARYO ve degerlendirme.belirsizlik.N_SENARYO ile aynı
TOHUM = 0


def gunluk_enerji_araligi(p10, p50, p90, tavan_kw: float | None = None, n: int = N_SENARYO, seed: int = TOHUM, aralik_dk: int = 60) -> dict:
    """Bir günün saatlik bandından günlük enerji aralığı (kWh): senaryolar üretilir, her senaryoda saatler TOPLANIR, sonra kantil alınır.
    Saatlik P10 / P90'ların toplamı DEĞİLDİR. Bütün saatler tek güne aittir (gün içi bağımlılık `risk_motoru.VARSAYILAN_RHO`)."""
    q10, q50, q90 = (np.asarray(x, dtype=float) for x in (p10, p50, p90))
    sen = rm.senaryo_uret(q10, q50, q90, np.zeros(len(q50), dtype=int), n=n, seed=seed, ust_sinir=tavan_kw)
    alt, orta, ust = (float(v) * aralik_dk / 60.0 for v in np.quantile(sen.sum(axis=1), [0.10, 0.50, 0.90]))
    return {"p10_kwh": alt, "p50_kwh": orta, "p90_kwh": ust, "yontem": "senaryo_toplami", "n_senaryo": n}


def gunluk_olasi_araliklar(df: pd.DataFrame | None, tz: str, tavan_kw: float | None = None) -> dict:
    """Bir koşunun saatlik bandından YEREL GÜN başına günlük olası aralık (kWh): {gun (date): {p10_kwh, p50_kwh, p90_kwh, saat}}.

    Kural (Yarının riski'nin T4.6 A3 kuralı): günün P50'si olan HER saatinde P10 ve P90 da sonluysa aralık verilir; bir saatte uç eksikse o gün
    için aralık YOKTUR (eksik uç 0 sayılmaz, saatlik toplam günlük aralık diye sunulmaz). P50'si olmayan saat güne katılmaz (kısmi gün: var
    olan saatlerden; `saat` kaç saatin girdiğini söyler). `tavan_kw`: kurulu güç (kWp); senaryo değeri bunu aşamaz. Değerler yuvarlanmaz:
    üç yüzey aynı sayıyı (kWh / 1000) gösterir."""
    if df is None or len(df) == 0 or "p50_kw" not in df:
        return {}
    ix = pd.DatetimeIndex(df.index)
    ix = ix.tz_localize("UTC") if ix.tz is None else ix.tz_convert("UTC")
    sira = np.argsort(ix.asi8, kind="stable"); ix = ix[sira]
    kol = lambda ad: (pd.to_numeric(df[ad], errors="coerce").to_numpy(float)[sira] if ad in df else np.full(len(ix), np.nan))   # noqa: E731
    p10, p50, p90 = kol("p10_kw"), kol("p50_kw"), kol("p90_kw")
    gun = np.asarray(ix.tz_convert(tz).date)
    tavan = float(tavan_kw) if (tavan_kw is not None and np.isfinite(float(tavan_kw)) and float(tavan_kw) > 0) else None
    out: dict = {}
    for g in sorted(set(gun)):
        m = (gun == g) & np.isfinite(p50)
        if not m.any() or not (np.isfinite(p10[m]).all() and np.isfinite(p90[m]).all()):
            continue
        a = gunluk_enerji_araligi(p10[m], p50[m], p90[m], tavan_kw=tavan)
        out[g] = {"p10_kwh": a["p10_kwh"], "p50_kwh": a["p50_kwh"], "p90_kwh": a["p90_kwh"], "saat": int(m.sum())}
    return out
