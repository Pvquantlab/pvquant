"""F2 (02.12.2026) — saatlik risk motoru: kural eşdeğerliği, işaret duyarlılığı, döngüsel P50 olmaması, kantillerin senaryodan gelmesi, τ taraması."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import risk_motoru as rm
from pvquant.ext.turkiye import dengesizlik as d


def _izgara(gun: date = date(2026, 12, 3), n_gun: int = 1) -> pd.DatetimeIndex:
    bas = pd.Timestamp(gun, tz="Europe/Istanbul")
    return pd.date_range(bas, bas + pd.Timedelta(days=n_gun), freq="h", inclusive="left").tz_convert("UTC")


def _bant(idx):
    h = np.array([t.hour for t in idx.tz_convert("Europe/Istanbul")])
    p50 = np.clip(np.sin((h - 6) / 12 * np.pi), 0, None) * 10.0   # MWh, gündüz çanı
    return (p50 * 0.7, p50, p50 * 1.3)


def test_vektorel_maliyet_dengesizlik_saatlik_ile_birebir():
    idx = _izgara(); p10, p50, p90 = _bant(idx)
    ptf = pd.Series(2650.0, index=idx); kat = d.Katsayilar()
    fc = rm.fiyat_cercevesi(idx, ptf, {"acik": 0.2, "fazla": 0.2}, kat, "lisansli_serbest")
    gun_idx = np.zeros(len(idx), dtype=int)
    sen = rm.senaryo_uret(p10, p50, p90, gun_idx, n=5, seed=3)
    yon = np.array([[0, 1, 2] * 8] * 5)
    c = rm.saatlik_maliyet(p50, sen, yon, fc)
    for s in range(5):
        yon_ser = pd.Series([rm.YONLER[j] for j in yon[s]], index=idx)
        smf = pd.Series(fc.smf_yon[np.arange(24), yon[s]], index=idx)
        ref = d.saatlik(pd.Series(p50, index=idx), pd.Series(sen[s], index=idx), ptf, smf, kat, yon=yon_ser, segment="lisansli_serbest")
        assert np.allclose(c["toplam"][s], ref["toplam_maliyet"].values, atol=1e-6)
        assert np.allclose(c["kupst"][s], ref["kupst"].values, atol=1e-6)
        assert np.allclose(c["kayip"][s], ref["dengesizlik_maliyeti"].values, atol=1e-6)


def test_isarete_duyarli_ve_p50_dongusel_degil():
    idx = _izgara(); p10, p50, p90 = _bant(idx)
    fc = rm.fiyat_cercevesi(idx, pd.Series(2650.0, index=idx), {"acik": 0.2, "fazla": 0.2}, d.Katsayilar(), "lisansli_serbest")
    gun_idx = np.zeros(len(idx), dtype=int)
    sen = rm.senaryo_uret(p10, p50, p90, gun_idx, n=300, seed=0)
    # aynı sapma büyüklüğü, ters işaret, aynı yön: maliyet eşit değil (N2 — spread + max(k,l) simetrisi yok)
    eksik = rm.saatlik_maliyet(p50, (p50 * 0.8)[None, :], np.zeros((1, 24), dtype=int), fc)["toplam"].sum()
    fazla = rm.saatlik_maliyet(p50, (p50 * 1.2)[None, :], np.zeros((1, 24), dtype=int), fc)["toplam"].sum()
    assert eksik != pytest.approx(fazla)
    # P50 programı gerçekleşme sayılmaz: beklenen maliyet > 0 (N1)
    yon = rm.yon_senaryolari(pd.DataFrame({"acik": 0.5, "fazla": 0.5, "dengede": 0.0}, index=idx), gun_idx, 300)
    r = rm.degerlendir(p50, sen, yon, fc, gun_idx)
    assert r["donem"]["ortalama"] > 0 and r["gunler"][0]["p50"] > 0
    # kantiller senaryo toplamından: gün P90 ≤ saatlik P90'ların toplamı (saatlik kantiller toplanmaz — C11)
    assert r["gunler"][0]["p90"] <= r["saatlik_p90_tl"].sum() + 1e-6
    assert r["gunler"][0]["p10"] <= r["gunler"][0]["p50"] <= r["gunler"][0]["p90"]


def test_kantil_fonksiyonu_ve_senaryo_bandi():
    p10, p50, p90 = np.array([2.0]), np.array([5.0]), np.array([8.0])
    assert rm.kantil_fonksiyonu(np.array([0.1]), p10, p50, p90)[0] == pytest.approx(2.0)
    assert rm.kantil_fonksiyonu(np.array([0.5]), p10, p50, p90)[0] == pytest.approx(5.0)
    assert rm.kantil_fonksiyonu(np.array([0.9]), p10, p50, p90)[0] == pytest.approx(8.0)
    assert rm.kantil_fonksiyonu(np.array([0.0]), p10, p50, p90)[0] == 0.0
    assert rm.kantil_fonksiyonu(np.array([1.0]), p10, p50, p90, ust_sinir=8.5)[0] == 8.5
    idx = _izgara(n_gun=2); b = _bant(idx); gi = np.repeat([0, 1], 24)
    s = rm.senaryo_uret(*b, gi, n=2000, seed=1)
    gunduz = b[1] > 1.0
    orta = np.quantile(s[:, gunduz], 0.5, axis=0)
    assert np.allclose(orta, b[1][gunduz], rtol=0.08)   # ortanca ≈ P50 (kopula marjinali korur)
    assert (s >= 0).all()


def test_tau_senaryo_taramasi_ve_kural_tau():
    idx = _izgara(); p10, p50, p90 = _bant(idx)
    fc = rm.fiyat_cercevesi(idx, pd.Series(2650.0, index=idx), {"acik": 0.3, "fazla": 0.1}, d.Katsayilar(), "lisansli_serbest")
    gi = np.zeros(24, dtype=int); sen = rm.senaryo_uret(p10, p50, p90, gi, n=200, seed=2)
    yon = rm.yon_senaryolari(pd.DataFrame({"acik": 0.6, "fazla": 0.4, "dengede": 0.0}, index=idx), gi, 200)
    t, r = rm.tau_senaryo(p10, p50, p90, sen, yon, fc, gi)
    assert 0.05 <= t <= 0.95
    r50 = rm.degerlendir(p50, sen, yon, fc, gi)
    assert r["donem"]["ortalama"] <= r50["donem"]["ortalama"] + 1e-9   # tarama P50'den kötü olamaz (P50 ızgarada)
    kt = rm.kural_tau(fc, d.Katsayilar(), [date(2026, 12, 3)] * 24)
    assert kt.shape == (24,) and ((kt >= 0.05) & (kt <= 0.95)).all()
