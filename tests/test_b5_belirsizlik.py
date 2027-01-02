"""B5 (01.12.2026): belirsizlik kalibrasyonu — PICP50 (iç bant), kapsama hükmü, σ(kova) havuzunun mod/kalibrasyon ayrımı, dürüst bant etiketi."""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.services import bagimsiz_dogrulama_service as bd
from pvquant.services import forecast_service as fs
from pvquant.services import ufuk_service as uf

KAP = 1000.0


def _e(n=48, ic_bant=True, ic_dar=False):
    ts = pd.date_range("2026-11-01 06:00", periods=n, freq="h", tz="UTC")
    y = 400 + 50 * np.sin(np.arange(n))
    d = pd.DataFrame({"ts_utc": ts, "y": y, "p50_kw": y * 1.02, "p10_kw": y * 0.7, "p90_kw": y * 1.3, "gun": ts.date})
    if ic_bant:
        k = 0.001 if ic_dar else 0.15
        d["p25_kw"] = d["p50_kw"] * (1 - k)   # iç bant P50 çevresinde (gerçek p50'nin %2 altında)
        d["p75_kw"] = d["p50_kw"] * (1 + k)
    else:
        d["p25_kw"] = np.nan
        d["p75_kw"] = np.nan
    return d


def test_metrikler_picp50_ve_kapsama():
    m = bd.metrikler(_e(), KAP)
    assert m["picp80"] == 100.0 and m["picp50"] == 100.0 and m["ic_bant_n"] == 48
    assert m["kapsama"]["picp80_durum"] == "genis" and m["kapsama"]["picp50_durum"] == "genis" and len(m["kapsama"]["uyari"]) == 2
    m2 = bd.metrikler(_e(ic_dar=True), KAP)   # gerçek p50'den %2 uzakta; iç bant ±%0,1 → kapsama 0
    assert m2["picp50"] == 0.0 and m2["kapsama"]["picp50_durum"] == "dar"


def test_metrikler_ic_bant_yoksa_none_ve_not():
    """Mod A/B model bandı p25/p75 taşımaz → PICP50 None, açık not; PICP80 etkilenmez; kapsama «olculemedi» (uydurma yok)."""
    m = bd.metrikler(_e(ic_bant=False), KAP)
    assert m["picp50"] is None and m["ic_bant_n"] == 0 and "iç bant" in m["picp50_not"] and m["picp80"] == 100.0
    assert m["kapsama"]["picp50_durum"] == "olculemedi" and m["kapsama"]["picp80_durum"] == "genis"
    e = _e(ic_bant=False).drop(columns=["p25_kw", "p75_kw"])   # eski eşleştirme çıktısı (kolon yok) da çökmez
    assert bd.metrikler(e, KAP)["picp50"] is None


def test_kapsama_hukmu_esikleri():
    assert bd.kapsama_hukmu(80.0, 50.0) == {"picp80_hedef": [75.0, 85.0], "picp50_hedef": [40.0, 60.0], "picp80_durum": "hedefte", "picp50_durum": "hedefte", "uyari": []}
    assert bd.kapsama_hukmu(74.9, 60.1)["picp80_durum"] == "dar" and bd.kapsama_hukmu(74.9, 60.1)["picp50_durum"] == "genis"
    assert bd.kapsama_hukmu(None, None)["uyari"] == []
    assert bd.PICP80_HEDEF == (75.0, 85.0)   # golge_service GOLGE_ESIKLER / Aralık protokolü ile aynı


def test_mod_kesiti_picp50_tasir():
    e = _e(n=60)
    e["run_id"] = ["r1"] * 30 + ["r2"] * 30
    kosular = pd.DataFrame({"run_id": ["r1", "r2"], "mode": ["A", "C"], "kalibrasyon_id": [None, "k1"]})
    kes = bd.mod_kesiti(e, KAP, kosular)
    assert [k["kesit"] for k in kes] == ["A", "C"] and all(k["picp50"] == 100.0 and k["kapsama"]["picp50_durum"] == "genis" for k in kes)


def test_worker_ic_bant_skoru_ve_olasiliksal():
    from apps.worker.main import ic_bant_skoru, olasiliksal_skorlar
    ts = pd.date_range("2026-07-01 06:00", periods=12, freq="h", tz="UTC")
    y = np.full(12, 500.0)
    g = pd.DataFrame({"ts_utc": ts, "power_kw": y, "p50_kw": y, "p10_kw": y * 0.8, "p90_kw": y * 1.2})
    assert ic_bant_skoru(g) == {"pc50": None, "icn": None}
    o = olasiliksal_skorlar(g, KAP)
    assert o["pc"] == 1.0 and o["pc50"] is None and o["icn"] is None
    g["p25_kw"] = y * 0.9
    g["p75_kw"] = y * 1.1
    g.loc[g.index[:6], "p75_kw"] = y[:6] * 0.95   # ilk 6 saat üst iç sınır gerçeğin altında → dışarıda
    o2 = olasiliksal_skorlar(g, KAP)
    assert o2["pc50"] == 0.5 and o2["icn"] == 12
    g2 = g.copy()
    g2.loc[g2.index[2:], ["p25_kw", "p75_kw"]] = np.nan
    assert ic_bant_skoru(g2) == {"pc50": None, "icn": 2}


def _havuz(modlar, kids, run_at):
    n = len(modlar)
    return pd.DataFrame({"ts_utc": pd.date_range("2026-11-01", periods=n, freq="h", tz="UTC"), "run_at": run_at, "p50_kw": 100.0, "power_kw": 90.0,
                         "mode": modlar, "kalibrasyon_id": kids})


def test_havuz_sec_tek_mod_ve_kalibrasyon():
    t0 = pd.Timestamp("2026-11-01", tz="UTC")
    ra = [t0] * 4 + [t0 + pd.Timedelta(days=5)] * 4
    df = _havuz(["A"] * 4 + ["B"] * 4, [None] * 4 + ["k1"] * 4, ra)
    y, k = uf.havuz_sec(df)
    assert k == {"havuz": "tek_mod", "mode": "B", "kalibrasyon_id": "k1", "n_toplam": 8, "n_havuz": 4} and set(y["mode"]) == {"B"}
    # yeni kalibrasyon (k2) devreye girdi → k1 artıkları havuzda kalmaz
    df2 = _havuz(["B"] * 6, ["k1"] * 4 + ["k2"] * 2, [t0] * 4 + [t0 + pd.Timedelta(days=5)] * 2)
    _y2, k2 = uf.havuz_sec(df2)
    assert k2["kalibrasyon_id"] == "k2" and k2["n_havuz"] == 2
    # en yeni koşu A (kalibrasyon yok) → yalnız A
    df3 = _havuz(["B"] * 3 + ["A"] * 3, ["k1"] * 3 + [None] * 3, [t0] * 3 + [t0 + pd.Timedelta(days=5)] * 3)
    y3, k3 = uf.havuz_sec(df3)
    assert k3["mode"] == "A" and k3["kalibrasyon_id"] is None and len(y3) == 3
    # mode kolonu yok / hepsi NULL → eski davranış, künye «karisik»
    y4, k4 = uf.havuz_sec(df.drop(columns=["mode", "kalibrasyon_id"]))
    assert len(y4) == 8 and k4["havuz"] == "karisik"
    y5, k5 = uf.havuz_sec(_havuz([None] * 4, [None] * 4, [t0] * 4))
    assert len(y5) == 4 and k5["havuz"] == "karisik"
    assert uf.havuz_sec(pd.DataFrame())[1]["havuz"] == "karisik"


def test_havuz_sec_sigma_hesabini_bozmaz():
    """sigma_hesapla_df (çekirdek sınırı, değişmedi) süzülmüş havuzla aynı imzayla çalışır; yetersiz havuz → None (uydurma yok)."""
    rng = np.random.default_rng(1)
    n = 400
    ts = pd.date_range("2026-10-01", periods=n, freq="h", tz="UTC")
    ra = ts.floor("D") - pd.Timedelta(hours=3)
    df = pd.DataFrame({"ts_utc": ts, "run_at": ra, "p50_kw": 2000 + rng.normal(0, 100, n), "power_kw": 2000 + rng.normal(0, 150, n),
                       "mode": ["A"] * 200 + ["B"] * 200, "kalibrasyon_id": [None] * 200 + ["k1"] * 200})
    y, k = uf.havuz_sec(df)
    assert k["mode"] == "B" and len(y) == 200
    a = uf.sigma_hesapla_df(y, 4000.0)
    assert a is not None and set(a) >= {"sigma_kw", "n", "kova_saat"} and a["n"] == 200
    assert uf.sigma_hesapla_df(y.iloc[:10], 4000.0) is None


def test_bant_kunyesi_durust():
    b0 = fs.bant_kunyesi("B", None, None, {"kaynak": "model"})
    assert (b0["bant_etiketi"], b0["ufuk_sigma_havuz"], b0["ufuk_sigma_uyumlu"], b0["ic_bant_kaynagi"]) == ("nominal", None, None, "yok")   # C1: iç bant künyesi
    eski = {"sigma_kw": {"0": 10.0}}   # B5 öncesi ayar (havuz künyesi yok)
    assert fs.bant_kunyesi("B", eski, None, {"kaynak": "model"})["bant_etiketi"] == "nominal_sigma_kova"
    yeni = {"sigma_kw": {"0": 10.0}, "havuz": {"havuz": "tek_mod", "mode": "B", "kalibrasyon_id": "k1"}}
    assert fs.bant_kunyesi("B", yeni, None, {"kaynak": "model"})["ufuk_sigma_uyumlu"] is True
    assert fs.bant_kunyesi("A", yeni, None, {"kaynak": "model"})["ufuk_sigma_uyumlu"] is False   # A servis, σ B'den öğrenilmiş → uyumsuz (görünür)
    assert fs.bant_kunyesi("C", yeni, {"q": 1}, {"kaynak": "model"})["bant_etiketi"] == "konformal_gece"   # C1: eski «konformal» = gece q̂
    assert fs.bant_kunyesi("C", yeni, None, {"kaynak": "model"})["bant_etiketi"] == "nominal_sigma_kova"   # C ama konformal ayar yok → ampirik düzeltme yok
    assert fs.bant_kunyesi("B", None, None, {"kaynak": "gefs", "uye": 31})["bant_etiketi"] == "ensemble_nominal"
    assert fs.bant_kunyesi("B", None, None, {"kaynak": "gefs", "uye": 31})["ic_bant_kaynagi"] == "gefs"
    # G2-04 (16.12): bant_yontemi uygulanan katmanı söyler; müşteri yüzeyi için yöntem/kaynak adı taşımaz
    e = fs.bant_kunyesi("B", yeni, None, {"kaynak": "gefs", "uye": 31})
    assert e["konformal_durumu"] == "uygulanmadi" and "ufka göre genişleyen" in e["bant_yontemi"] and "düzeltmesi yok" in e["bant_yontemi"]
    assert fs.bant_kunyesi("C", yeni, {"q": 1}, {"kaynak": "model"})["konformal_durumu"] == "gece_qhat"
    for et in ("konformal_model", "konformal_gece", "ensemble_nominal", "nominal_sigma_kova", "nominal"):
        m = fs.konformal_yontem_metni(et, True, 12.3)
        assert m and not any(y in m for y in ("GEFS", "CQR", "NWP", "konformal", "sigma", "σ", "holdout"))
    karisik = {"sigma_kw": {}, "havuz": {"havuz": "karisik", "mode": None}}
    assert fs.bant_kunyesi("B", karisik, None, None)["ufuk_sigma_uyumlu"] is None


def test_goc_zinciri_tek_bas():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    sd = ScriptDirectory.from_config(Config("alembic.ini"))
    # 03.12.2026: Mod C zinciri (v2676 ← v2675) canlı zincirle (v2678 ← v2675 + v2677) v2679'da birleşir; canlı tarihçe korunur.
    # 06.12.2026: Faz 3 tur 2 (v2680 ← v2678) ile canlı Mod C zinciri (v2679) boş birleşme v2681'de tek başa iner (03 §3.4, 05 plan P8).
    assert sd.get_heads() == ["v2696_kvkk_sira06"]   # 01.01.2027 Sıra 06: KVKK göçü (v2695 üstüne); 26.12.2026: P6 göçü ana zincirde (v2694 üstüne); 13.12 Faz 9 P3/P4: v2683 (v2682 üstüne)
    b = sd.get_revision("v2681_birlesme_modc_faz3")
    assert set(b.down_revision) == {"v2679_birlesme_modc_faz2", "v2680_portfoy_tur2"}
    c = sd.get_revision("v2679_birlesme_modc_faz2")
    assert set(c.down_revision) == {"v2676_mod_c_artefakt_yonetisimi", "v2678_birlesme_modb_faz2"}
    assert sd.get_revision("v2680_portfoy_tur2").down_revision == "v2678_birlesme_modb_faz2"
    m = sd.get_revision("v2678_birlesme_modb_faz2")
    assert set(m.down_revision) == {"v2675_picp50", "v2677_sayac_revizyon_fem_girdi"}
    assert sd.get_revision("v2676_mod_c_artefakt_yonetisimi").down_revision == "v2675_picp50"
    r = sd.get_revision("v2675_picp50")
    assert r.down_revision == "v2674_ham_fizik_mod_kirilimi"
    assert sd.get_revision("v2677_sayac_revizyon_fem_girdi").down_revision == "v2667_golge_etiket"
