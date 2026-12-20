"""Paket 4 (T-03) — karne beceri puanı: model ile referans AYNI geçerli saatlerde karşılaştırılır (naif ve CLIPER için ayrı ayrı). SAF testler.

Elle hesap (KANIT/KONTROL/T03_ortak_saat.csv; altı saat, dördü ortak):
  ölçüm 100 / 200 / 400 / 300 / 500 / 250 kW; P50 100 / 200 / 400 / 300 / 200 / 450 kW; referans 110 / 220 / 440 / 330 / yok / yok.
  Ortak dört saatte model hatası 0 → model WMAPE(ortak) %0; referans hatası 10+20+40+30 = 100, ölçüm 1000 → referans WMAPE %10 → beceri %100.
  Genel WMAPE altı saatte: (300 + 200) / 1750 = %28,571… (DEĞİŞMEZ). Eski tanım: 100 × (1 − 28,571 / 10) = −%185,7.
Ters yanlılık: model yalnız ortak saatlerde hatalı (20+40+80+60 = 200 → %20), referansı olmayan iki saatte hatasız.
  Yeni beceri 100 × (1 − 20 / 10) = −%100; eski tanım 100 × (1 − (200/1750×100) / 10) = −%14,3 (olduğundan iyi gösteriyordu)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import apps.worker.main as w
from pvquant.services import dogrulama_service as dgs

GUN = "2026-07-01"
OLCUM = [100.0, 200.0, 400.0, 300.0, 500.0, 250.0]
P50 = [100.0, 200.0, 400.0, 300.0, 200.0, 450.0]
REF = [110.0, 220.0, 440.0, 330.0, np.nan, np.nan]


def _cerceve(olcum, p50, naif=None, cliper=None):
    d = pd.DataFrame({"gun": GUN, "kova": "0-24", "power_kw": olcum, "p50_kw": p50, "naif": naif if naif is not None else [np.nan] * len(olcum)})
    if cliper is not None:
        d["cliper"] = cliper
    return d


def _tek(d, kap=1000.0):
    r = w.kova_skorlari(d, kap, "t", "p")
    assert len(r) == 1
    return r[0]


def test_t03_alti_saatin_dort_ortak_saatinde_model_hatasiz_beceri_yuz():
    r = _tek(_cerceve(OLCUM, P50, naif=REF, cliper=REF))
    assert r["n"] == pytest.approx(10.0) and r["s"] == pytest.approx(100.0), "naif: ortak dört saatte model hatasız → %100"
    assert r["cw"] == pytest.approx(10.0) and r["sc"] == pytest.approx(100.0), "CLIPER: aynı kural, ayrı hesap"
    assert r["m"] == pytest.approx(500.0 / 1750.0 * 100), "genel WMAPE tüm geçerli saatlerde kalır"


def test_t03_ters_yanlilik_model_yalniz_ortak_saatlerde_hatali():
    p50 = [120.0, 240.0, 480.0, 360.0, 500.0, 250.0]
    r = _tek(_cerceve(OLCUM, p50, naif=REF, cliper=REF))
    assert r["m"] == pytest.approx(200.0 / 1750.0 * 100)
    assert r["s"] == pytest.approx(-100.0) and r["sc"] == pytest.approx(-100.0), "ortak saatlerde model %20, referans %10 → −%100 (eski tanım −%14,3 derdi)"


def test_t03_naif_ve_cliper_kendi_ortak_saatlerinde_ayri_ayri():
    """Naif ilk dört saatte, CLIPER son dört saatte dolu: her beceri kendi referansının ortak saatlerinde."""
    cliper = [np.nan, np.nan, 440.0, 330.0, 550.0, 275.0]   # son dört saat: ölçümün %10 üstü → 40+30+50+25 = 145 / 1450 = %10
    r = _tek(_cerceve(OLCUM, P50, naif=REF, cliper=cliper))
    assert r["s"] == pytest.approx(100.0)
    model_ortak = (0 + 0 + 300 + 200) / 1450.0 * 100
    assert r["cw"] == pytest.approx(10.0) and r["sc"] == pytest.approx(100 * (1 - model_ortak / 10.0))


def test_t03_referans_tam_dolu_iken_eski_ve_yeni_tanim_ayni():
    o = [100.0, 200.0, 400.0, 300.0]
    r = _tek(_cerceve(o, [110.0, 180.0, 430.0, 300.0], naif=[120.0, 160.0, 460.0, 300.0]))
    assert r["n"] == pytest.approx(12.0) and r["m"] == pytest.approx(6.0) and r["s"] == pytest.approx(50.0)


def test_t03_tanimsiz_beceri_uydurulmaz():
    # boş kesişim: referans hiç yok
    r = _tek(_cerceve(OLCUM, P50))
    assert r["n"] is None and r["s"] is None and "cw" in r and r["cw"] is None and r["sc"] is None
    # kesişim 3 saatten az
    r = _tek(_cerceve(OLCUM, P50, naif=[110.0, 220.0, np.nan, np.nan, np.nan, np.nan]))
    assert r["n"] is None and r["s"] is None
    # sıfır payda: ortak saatlerde ölçüm toplamı 0 (gün genelinde ölçüm var)
    r = _tek(_cerceve([0.0, 0.0, 0.0, 300.0, 500.0, 250.0], [0.0, 0.0, 0.0, 300.0, 500.0, 250.0], naif=[5.0, 5.0, 5.0, np.nan, np.nan, np.nan]))
    assert r["n"] is None and r["s"] is None and r["m"] == 0.0
    # hatasız referans: referans WMAPE 0 → oran tanımsız; referans WMAPE'si (0) saklanır, beceri boş
    r = _tek(_cerceve(OLCUM, P50, naif=[100.0, 200.0, 400.0, 300.0, np.nan, np.nan]))
    assert r["n"] == 0.0 and r["s"] is None


def test_t03_eksik_olcum_ve_eksik_model_ortak_kumeye_girmez():
    """SAF çekirdek: ölçümü ya da P50'si boş satır referans dolu olsa da ortak saat sayılmaz (gece işi zaten ölçümle eşleşen satırları verir)."""
    g = _cerceve([100.0, 200.0, 400.0, np.nan, 500.0, 250.0], [100.0, 200.0, 400.0, 300.0, np.nan, 450.0], naif=[110.0, 220.0, 440.0, 330.0, 550.0, np.nan])
    ref_w, beceri = w.referans_becerisi(g, "naif")
    assert ref_w == pytest.approx(70.0 / 700.0 * 100) and beceri == pytest.approx(100.0), "ortak: yalnız ilk üç saat"
    assert w.referans_becerisi(g, "yok") == (None, None)


def test_t03_referans_gelecek_olcumu_kullanmaz():
    """Naif kaynağı yayın anından ÖNCE gözlenmiş son aynı saattir (t − 24k saat); yayından sonraki ölçüm değişse de referans değişmez."""
    ts = pd.Series(pd.to_datetime(["2026-07-03 09:00", "2026-07-03 10:00", "2026-07-03 11:00"], utc=True))
    run = pd.Series(pd.to_datetime(["2026-07-01 12:00"] * 3, utc=True))   # hedef 3 Temmuz, yayın 1 Temmuz öğlen → ufuk 45–47 saat → k = 2
    kaynak = w.persistans_kaynak_ts(ts, run)
    assert list(kaynak) == list(ts - pd.Timedelta(hours=48)) and (kaynak < run).all(), "kaynak saat yayından öncedir"
    df = pd.DataFrame({"ts_utc": ts, "run_at": run})
    act = pd.Series([500.0, 600.0, 700.0, 111.0, 222.0, 333.0], index=list(ts - pd.Timedelta(hours=48)) + list(ts - pd.Timedelta(hours=24)))
    a = w.akilli_persistans(df, act, 37.87, 32.49, 3.0)
    act2 = act.copy(); act2.loc[list(ts - pd.Timedelta(hours=24))] = [9999.0, 9999.0, 9999.0]   # yayından SONRA gözlenen gün (2 Temmuz) değişti
    b = w.akilli_persistans(df, act2, 37.87, 32.49, 3.0)
    assert a.notna().all() and list(a.round(6)) == list(b.round(6))


def test_t03_donem_becerisi_ayni_gun_ve_saatlerde():
    """Dönem (Excel özeti, açık karne) becerisi: yalnız beceri puanı olan günler; model WMAPE(ortak) = referans × (1 − beceri/100)."""
    assert dgs.donem_becerisi(None, 10.0) is None and dgs.donem_becerisi(5.0, None) is None and dgs.donem_becerisi(5.0, 0.0) is None
    assert dgs.donem_becerisi(0.0, 10.0) == 100.0 and dgs.donem_becerisi(5.0, 10.0) == 50.0 and dgs.donem_becerisi(20.0, 10.0) == -100.0
    sql = dgs._BECERI_SQL.format(ref="naive_wmape", skill="skill_vs_naive", ad="naif")
    assert "avg(naive_wmape * (1 - skill_vs_naive / 100.0)) FILTER (WHERE skill_vs_naive IS NOT NULL AND naive_wmape IS NOT NULL) AS naif_model_ortak" in sql
    assert "avg(naive_wmape) FILTER (WHERE skill_vs_naive IS NOT NULL AND naive_wmape IS NOT NULL) AS naif_ref_ortak" in sql
