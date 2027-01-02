"""Fable için yeni kabul testleri. Tam RC8 + T5 kopyasında tests/test_t5_ek_kabul.py olarak çalıştırın."""
import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.services import mod_c_yonetim_service as panel
from pvquant.services.degerlendirme import maliyet_kiyas as mk


@pytest.mark.parametrize("n", [0, 1, 29, 30])
def test_ikili_gun_sayisi_uclu_karari_tasimaz(n):
    idx = pd.date_range("2026-11-01T09:00Z", periods=30, freq="D")
    g = pd.Series(500.0, index=idx)
    c = g * 1.02
    c.iloc[n:] = float("nan")
    fiyat = pd.DataFrame({"ptf": 3000.0, "smf": 3500.0, "yon": "acik", "kaynak": "epias"}, index=idx)
    r = mk.program_maliyetleri({"A": g * 1.1, "B": g * 0.97, "C": c}, g, fiyat,
                                kat=d.Katsayilar(), segment="lisansli_serbest")
    assert r["ikili"]["A-B"]["gun"] == 30
    assert r["uclu"].get("gun", 0) == n
    assert r["karar"]["eslesmis_gun"] == n
    assert r["karar"]["durum"] == ("beklemede" if n < 30 else "degerlendirilebilir")

def test_ortak_saatlerde_panel_ve_motor_ayni_yon():
    idx = pd.date_range("2026-12-12T07:00Z", periods=4, freq="h")
    m = mk.maliyet_topla(pd.DataFrame({"A": [80, 0, 100, 40], "B": [60, 20, 80, 10],
                                        "C": [40, 0, None, 50]}, index=idx))
    assert m["ikili"]["A-B"]["mod"]["A"]["fark_tl"] == -50
    p = panel._maliyet({"maliyet": m})
    assert p["saat"] == 3
    for aday, fark in (("A", -30), ("C", 0)):
        assert p["fark_tl"][f"B-{aday}"] == m["uclu"]["mod"][aday]["fark_tl"] == fark

@pytest.mark.parametrize("tz", ["Europe/Berlin", "Europe/Istanbul"])
@pytest.mark.parametrize("an,ilk,son", [
    ("2026-04-10T12:00Z", "2026-03-11", "2026-04-10"),
    ("2026-11-10T12:00Z", "2026-10-11", "2026-11-10"),
])
def test_otuz_tam_yerel_gun(tz, an, ilk, son):
    bas, bit = panel.kanit_penceresi(an, tz)
    assert bas == pd.Timestamp(ilk, tz=tz)
    assert bit == pd.Timestamp(son, tz=tz)
    dates = pd.date_range(ilk, periods=30, freq="D").strftime("%Y-%m-%d").tolist()
    g = {"plant": {"tz": tz}, "pencere": {"bas": bas, "bit": bit},
         "eslesmis_gunler": dates[:29] + [ilk, son]}
    k = panel._kanit(g)
    assert k["pencere"]["gun"] == 30
    assert k["gecerli_gun"] == 29
    assert k["eksik_gunler"] == [dates[-1]]


@pytest.mark.parametrize("tz,an,saat", [
    ("Europe/Berlin", "2026-04-10T12:00Z", 719),      # 29 Mart ileri alma penceresinin içinde: 30 yerel gün = 719 saat
    ("Europe/Berlin", "2026-11-10T12:00Z", 721),      # 25 Ekim geri alma: 721 saat
    ("Europe/Istanbul", "2026-04-10T12:00Z", 720),    # yaz saati yok: 720 saat
    ("Europe/Istanbul", "2026-11-10T12:00Z", 720),
])
def test_pencere_saat_sayisi_yaz_saatinde_719_721_istanbulda_720(tz, an, saat):
    """T5-Ek3: pencere yerel takvimde 30 tam gün; saat sayısı yaz saati geçişinde 719 / 721, İstanbul'da 720 (eski kod hep 720 saat alıyordu)."""
    bas, bit = panel.kanit_penceresi(an, tz)
    assert (bit - bas) == pd.Timedelta(hours=saat)
    assert bas.tz_convert(tz).hour == 0 and bit.tz_convert(tz).hour == 0, "iki sınır da yerel gece yarısı"
    assert panel._kanit({"plant": {"tz": tz}, "pencere": {"bas": bas, "bit": bit}, "eslesmis_gunler": []})["pencere"]["gun"] == 30
