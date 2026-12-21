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
