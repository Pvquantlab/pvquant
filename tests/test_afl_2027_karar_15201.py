"""Karar 15201 (30.12.2026; RG 31.12.2026-33477) — 1.1.2027'den azami fiyat limiti: GÖP 7.500, DGP 6.000 TL/MWh.

Sicildeki kayıtlarda ilk kez iki piyasanın limiti farklıdır. DUY m.110(2) AFL'yi «Usul ve Esaslar uyarınca belirlenen azami fiyat limiti» diye tanımlar, hangi
piyasanın limiti olduğunu söylemez; sicil GÖP limitini alır (YORUM). Bu dosya değeri, gün sınırını ve yorumun hesaptaki sonucunu sabitler."""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import kural_sicili as ks
from pvquant.ext.turkiye import kurallar as kr
from pvquant.ext.turkiye import kunye

YENI = date(2027, 1, 1)


def _birim(zaman: str, ptf: float, smf: float, yon: str = "acik"):
    idx = pd.DatetimeIndex([pd.Timestamp(zaman, tz="Europe/Istanbul").tz_convert("UTC")])
    return d.birim_fiyatlar(pd.Series([ptf], index=idx), pd.Series([smf], index=idx), yon, segment="lisansli_serbest").iloc[0]


def test_deger_ve_yururluk_gunu():
    assert kr.afl(date(2026, 12, 31)) == 4500.0 and kr.afl(YENI) == 7500.0 and kr.afl(date(2027, 12, 31)) == 7500.0
    onceki, yeni = ks.ara("afl", date(2026, 12, 31)), ks.ara("afl", YENI)
    assert onceki.yururluk_bit == YENI and yeni.yururluk_bit is None and yeni.degisiklik == onceki.surum == "afl-2026-04-04"


def test_kayit_kunyeli_ve_yorum_isaretli():
    k = ks.ara("afl", YENI)
    assert k.yayim_rg == "31.12.2026-33477" and "Karar 15201" in k.gerekce
    assert "GÖP 7.500" in k.gerekce and "DGP 6.000" in k.gerekce      # DGP limiti kayıtta görünür, sessizce düşmez
    assert k.dogrulama == "yorum" and "yorum" in k.gerekce            # değer karardan; m.110'da GÖP limitinin alınması yorum
    assert "Karar 15201 RG 31.12.2026-33477" in kunye.kunye("AFL_UE")


def test_gun_siniri_istanbul_gunune_gore():
    idx = pd.DatetimeIndex(["2026-12-31 20:00", "2026-12-31 21:00"], tz="UTC")   # TSİ 31.12 23:00 ve 01.01 00:00
    assert list(kr.parametre_cercevesi(idx, "lisansli_serbest")["AFL"]) == [4500.0, 7500.0]


def test_eski_tavan_2027de_tavan_sayilmaz():
    """Kayıt eksik kalsaydı 4.500 ve üstü her saat tavan dalına düşer, P(−) 4.500 × 1,05 × 1,06 = 5.008,5'te takılırdı."""
    son = _birim("2026-12-31 18:00", 4500.0, 4500.0)
    assert son["dal_neg"] == "AFL" and son["p_neg"] == pytest.approx(5008.5)
    ilk = _birim("2027-01-01 18:00", 4500.0, 4500.0)
    assert ilk["dal_neg"] == "normal" and ilk["p_neg"] == pytest.approx(4770.0)
    yuksek = _birim("2027-01-01 18:00", 7000.0, 5000.0)
    assert yuksek["dal_neg"] == "normal" and yuksek["p_neg"] == pytest.approx(7420.0)


def test_yeni_tavan_ve_dgp_limiti():
    tavan = _birim("2027-01-04 18:00", 7500.0, 6000.0)
    assert tavan["dal_neg"] == "AFL" and tavan["p_neg"] == pytest.approx(7500 * 1.05 * 1.06)
    dgp = _birim("2027-01-04 18:00", 5000.0, 6000.0)                  # yalnız DGP limitine değen saat: bu yorumda tavan dalı DEĞİL
    assert dgp["dal_neg"] == "normal" and dgp["p_neg"] == pytest.approx(6360.0)


def test_gip_ust_limiti_yeni_limitten():
    assert kr.gip_ust_limit(date(2026, 12, 31)) == pytest.approx(4635.0) and kr.gip_ust_limit(YENI) == pytest.approx(7725.0)


def test_sicil_surumu_ve_sayisi():
    assert ks.SURUM == "2026-12-31-K15201" and ks.sicil_sha16() != "d00970ac9a65fe11"   # önceki yayın sürümü 2026-12-22-M3
    assert len(ks.SICIL) == 72 and len(ks.kayitlar("afl")) == 38
