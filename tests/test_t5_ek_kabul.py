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
