"""T5-A — gerçek TimescaleDB üzerinde model kıyası: kabul verisi iki sentetik kuruluşa yazılır; yükleyici kiracı bağlamında (RLS) okur.
Salt okunur: kıyas öncesi/sonrası arşiv ve model tablolarının parmak izi aynıdır."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t5_db_yardimci import iki_kurulus, kosu_yaz, olcum_yaz, tablo_parmak_izi  # noqa: E402, F401 — fixture

from pvquant.services.degerlendirme import model_kiyas as mk  # noqa: E402
from pvquant.services.degerlendirme import sentetik as sn  # noqa: E402

BAS, BIT = pd.Timestamp("2026-12-12T00:00Z"), pd.Timestamp("2026-12-13T00:00Z")
BEKLENEN = json.loads((sn.kabul_dizini() / "04_beklenen.json").read_text(encoding="utf-8"))


def _yukle(k):
    (t1, p1), (t2, p2) = k["K1"], k["K2"]
    asli, ek = sn.kabul_satirlari(), sn.kabul_satirlari(ek=True)
    hepsi = pd.concat([ek, asli])
    kosu_yaz(t1, p1["id"], hepsi[hepsi["tenant_id"] == "K1"])
    kosu_yaz(t2, p2["id"], hepsi[hepsi["tenant_id"] == "K2"])
    gercek = asli.drop_duplicates("ts_utc").set_index("ts_utc")["gercek_kw"]
    olcum_yaz(t1, p1["id"], gercek)
    olcum_yaz(t2, p2["id"], gercek)
    return t1, p1, t2, p2


def test_db_kabul_verisi_rls_altinda_ayni_sonuc_ve_yazma_yok(iki_kurulus):   # noqa: F811
    t1, p1, t2, p2 = _yukle(iki_kurulus)
    once = tablo_parmak_izi(t1)
    r = mk.model_kiyas(t1, p1, BAS, BIT, kural="golge_kova")
    u = r["kovalar"]["00-24"]["uclu"]
    assert u["n"] == 3 and r["kural"] == "golge_kova"
    for m in "ABC":
        for a in ("wmape_pct", "sapma_pct", "rmse_kw"):
            assert u["mod"][m][a] == pytest.approx(BEKLENEN[m][a], abs=5e-7)
        assert u["bant"]["mod"][m]["picp80_pct"] == pytest.approx(BEKLENEN[m]["picp80_pct"])
    assert r["kovalar"]["00-24"]["ikili"]["A-B"]["n"] == 4
    s = r["secim"]
    assert s["kanal_satir"]["gun_ici"] == 1 and s["kanal_satir"]["geriye_donuk"] == 1 and s["dislanan"]["baska_kurulus"] == 0   # K2 satırı RLS ile hiç okunmadı
    k = r["kunye"]
    assert k["kapsam"] == {"kurulus": t1, "santral": p1["id"]} and k["veri_turu"] == "ileriye_donuk" and k["saat_dilimi"] == "Europe/Istanbul"
    assert set(k["kimlikler"]) == {"A", "B", "C"} and k["kimlikler"]["C"]["model"] == ["hybrid_residual"]
    assert tablo_parmak_izi(t1) == once, "kıyas salt okunur olmalı"
    # ana karne kuralı aynı veride aynı ortak kümeyi verir; program kuralında kesim öncesi koşu yok → satır yok
    assert mk.model_kiyas(t1, p1, BAS, BIT, kural="ana_karne")["kovalar"]["0-24"]["uclu"]["mod"]["A"]["wmape_pct"] == pytest.approx(10.0)
    assert mk.model_kiyas(t1, p1, BAS, BIT, kural="program")["kovalar"] == {}


def test_db_baska_kurulus_santrali_okunamaz_ve_tek_modla_ustunluk_cikmaz(iki_kurulus):   # noqa: F811
    t1, p1, t2, p2 = _yukle(iki_kurulus)
    capraz = mk.model_kiyas(t2, p1, BAS, BIT, kural="golge_kova")     # K2 bağlamıyla K1'in santrali: RLS hiçbir satır vermez
    assert capraz["kovalar"] == {} and capraz["secim"]["girdi_satir"] == 0
    kendi = mk.model_kiyas(t2, p2, BAS, BIT, kural="golge_kova")      # K2'nin tek B koşusu: üçlü yok, kazanan yok
    b = kendi["kovalar"]["00-24"]
    assert b["mevcut_modlar"] == ["B"] and b["uclu"]["durum"] == "yok" and b["tekil"]["B"]["en_dusuk_wmape"] is None
    assert kendi["karar"]["durum"] == "beklemede"


def test_db_gecersiz_bayrakli_olcum_eksik_sayilir_sifir_sayilmaz(iki_kurulus):   # noqa: F811
    t1, p1, _t2, _p2 = _yukle(iki_kurulus)
    olcum_yaz(t1, p1["id"], pd.Series({pd.Timestamp("2026-12-12T07:00Z"): 100.0}), flag="kisinti")   # karne süzgeci dışı
    u = mk.model_kiyas(t1, p1, BAS, BIT, kural="golge_kova")["kovalar"]["00-24"]["uclu"]
    assert u["n"] == 2 and u["dislanan"]["olcum_eksik"] == 2   # 07 UTC (kısıntı bayrağı) + 13 UTC (ölçüm yok)
    assert u["mod"]["A"]["gercek_kw_toplami"] == pytest.approx(600.0)
