"""Paket 7 (T-01, T-02, F-06, T-10) — eksik meteoroloji ve yerel günün tahmin kapsamı. SAF testler (veritabanı yok, ağ yok).

Kaynak senaryolar: KANIT/D05 (M00–M13) ve KANIT/KONTROL/F06_saat_kontrolu.csv. Beklenen sayılar o kontrol tablosundan
DEĞİŞMEZ olarak yazılmıştır; gündüz maskesi ve açık gök ışınımı ürünün güneş konumu zincirinden BAĞIMSIZ basit astronomik
formülle (Spencer + zaman denklemi, Haurwitz) kurulur. Yalnız sentetik veri.
"""
from __future__ import annotations

import datetime as dt
import math
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from pvquant.io import acik_nwp
from pvquant.io.meteo import MeteoData, OpenMeteoClient
from pvquant.services import forecast_service as fs
from pvquant.services import genel_bakis_service as gb
from pvquant.services import gun_kapsami as gk
from pvquant.services import ozet_service as oz
from pvquant.services import portfoy_service as ps
from pvquant.services import report_service as rs

LAT, LON, TZ = 37.87, 32.49, "Europe/Istanbul"
HEDEF = dt.date(2026, 6, 22)
PLANT = {"id": "s", "name": "S", "capacity_kwp": 1000.0, "lat": LAT, "lon": LON, "tz": TZ, "params_json": {}}
SIMDI = pd.Timestamp("2026-06-20 12:00", tz="UTC")


# ---------------------------------------------------------------- bağımsız referans (ürün kodu kullanmaz)
def ref_cos_zenit(ts_utc: pd.Timestamp, lat=LAT, lon=LON) -> float:
    n = ts_utc.day_of_year
    g = 2 * math.pi * (n - 1) / 365.0
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
           - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eot = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    gun_dk = ts_utc.hour * 60 + ts_utc.minute + eot + 4 * lon
    ha = math.radians(gun_dk / 4.0 - 180.0)
    la = math.radians(lat)
    return math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha)


def ref_ghi_acik(ts_utc: pd.Timestamp) -> float:
    c = ref_cos_zenit(ts_utc + pd.Timedelta(minutes=30))
    return 0.0 if c <= 0 else 1098.0 * c * math.exp(-0.059 / c)


def izgara(bas="2026-06-20 21:00", saat=72):
    """UTC saatlik; 20 Haz 21:00 UTC = 21 Haz 00:00 İstanbul → 3 tam yerel gün."""
    return pd.date_range(bas, periods=saat, freq="h", tz="UTC")


def gunduz_maskesi(idx, lat=LAT, lon=LON):
    return pd.Series([ref_cos_zenit(t + pd.Timedelta(minutes=30), lat, lon) > 0 for t in idx], index=idx)


def yerel_gun(idx):
    return pd.Index(idx.tz_convert(TZ).date)


def meteo_kur(idx, ghi=None, temp=20.0, ruzgar=3.0) -> MeteoData:
    g = pd.Series([ref_ghi_acik(t) for t in idx], index=idx, dtype=float) if ghi is None else pd.Series(ghi, index=idx, dtype=float)
    f = lambda v: pd.Series(v, index=idx, dtype=float) if not isinstance(v, pd.Series) else v.astype(float)   # noqa: E731
    return MeteoData(ghi=g, temp_air=f(temp), wind_speed_10m=f(ruzgar), relative_humidity=None, cloud_cover=None,
                     latitude=LAT, longitude=LON, timezone="UTC")


def kur(ad: str) -> MeteoData:
    """KANIT/D05 f06_senaryolar ile aynı 14 senaryo. NaN = boş değer; «satır yok» = saat dizinden çıkarılır."""
    idx = izgara()
    m = meteo_kur(idx)
    g, t, w = m.ghi.copy(), m.temp_air.copy(), m.wind_speed_10m.copy()
    gun = pd.Series(yerel_gun(idx) == HEDEF, index=idx)
    gd = gunduz_maskesi(idx)
    hg, hgd, hgece = gun, gun & gd, gun & ~gd
    ogle = pd.Timestamp("2026-06-22 09:00", tz="UTC")           # 12:00 İstanbul
    uc = [ogle + pd.Timedelta(hours=i) for i in (-1, 0, 1)]
    sil = None
    if ad == "M00_tam":
        pass
    elif ad == "M01_gun_null":
        g[hg] = np.nan
    elif ad == "M02_gun_satir_yok":
        sil = hg
    elif ad == "M03_gunduz_null_gece_sifir":
        g[hgd] = np.nan
    elif ad == "M04_gunduz_satir_yok_gece_sifir":
        sil = hgd
    elif ad == "M05_gece_null":
        g[hgece] = np.nan
    elif ad == "M06_ogle_1_saat_null":
        g[ogle] = np.nan
    elif ad == "M07_ogle_1_saat_satir_yok":
        sil = pd.Series(idx == ogle, index=idx)
    elif ad == "M08_ardisik_3_saat_null":
        g[uc] = np.nan
    elif ad == "M09_gecerli_sifir_gun":
        g[hg] = 0.0
    elif ad == "M10_tek_gercek_sifir_gerisi_null":
        g[hg] = np.nan
        g[pd.Timestamp("2026-06-21 22:00", tz="UTC")] = 0.0      # 01:00 İstanbul
    elif ad == "M11_sicaklik_null_gunduz":
        t[hgd] = np.nan
    elif ad == "M12_ruzgar_null_gunduz":
        w[hgd] = np.nan
    elif ad == "M13_kismi_ilk_son_gun":
        sil = pd.Series((idx < pd.Timestamp("2026-06-21 07:00", tz="UTC")) | (idx >= pd.Timestamp("2026-06-23 10:00", tz="UTC")), index=idx)
    else:
        raise KeyError(ad)
    if sil is not None:
        k = ~sil.values
        return meteo_kur(idx[k], ghi=g[k].values, temp=t[k].values, ruzgar=w[k].values)
    return meteo_kur(idx, ghi=g.values, temp=t.values, ruzgar=w.values)


_KOSU: dict[str, pd.DataFrame] = {}


def kosu(ad: str) -> pd.DataFrame:
    """Santral yolu: tahmin_uret → kırpma (boş saat satır olarak yazılmaz) → arşive giden çerçeve."""
    if ad not in _KOSU:
        _KOSU[ad] = fs.tahmin_uret(PLANT, kur(ad), fs.TahminGirdisi(mode="A"), simdi=SIMDI).h[["p50_kw", "p10_kw", "p90_kw"]]
    return _KOSU[ad]


# KANIT/KONTROL/F06_saat_kontrolu.csv — (geçerli gündüz saati, beklenen gündüz saati, mevcut tahmin toplamı kWh, beklenen kapsam)
KONTROL = {
    "M00_tam": (14, 14, 7161.150, "tam"),
    "M01_gun_null": (0, 14, 0.0, "veri_yok"),
    "M02_gun_satir_yok": (0, 14, 0.0, "veri_yok"),
    "M03_gunduz_null_gece_sifir": (0, 14, 0.0, "veri_yok"),
    "M04_gunduz_satir_yok_gece_sifir": (0, 14, 0.0, "veri_yok"),
    "M05_gece_null": (14, 14, 7161.150, "tam"),
    "M06_ogle_1_saat_null": (13, 14, 6302.644, "kismi"),
    "M07_ogle_1_saat_satir_yok": (13, 14, 6302.644, "kismi"),
    "M08_ardisik_3_saat_null": (11, 14, 4634.561, "kismi"),
    "M09_gecerli_sifir_gun": (14, 14, 0.0, "tam"),
    "M10_tek_gercek_sifir_gerisi_null": (0, 14, 0.0, "veri_yok"),
    "M11_sicaklik_null_gunduz": (0, 14, 0.0, "veri_yok"),
    "M12_ruzgar_null_gunduz": (0, 14, 0.0, "veri_yok"),
    "M13_kismi_ilk_son_gun": (14, 14, 7161.150, "tam"),
}


# ================================================================ ortak yardımcı: 14 senaryo × kontrol tablosu
@pytest.mark.parametrize("ad", list(KONTROL))
def test_kontrol_tablosu_gecerli_beklenen_gunduz_saati_ve_kapsam(ad):
    gecerli, beklenen, mevcut_toplam, kapsam = KONTROL[ad]
    k = gk.gun_kapsami(kosu(ad), TZ, LAT, LON)[HEDEF]
    assert (k.gecerli_gunduz_saat, k.beklenen_gunduz_saat, k.kapsam) == (gecerli, beklenen, kapsam)
    if kapsam == "veri_yok":
        assert k.toplam_kwh is None, "gündüz verisi yokken toplam boş olmalı (gece sıfırları sonuç sayılmaz)"
        assert k.neden == "eksik" and "tahmin yok" in k.aciklama
    else:
        assert k.toplam_kwh == pytest.approx(mevcut_toplam, abs=0.001)
        assert (k.neden is None and k.aciklama == "") if kapsam == "tam" else (k.neden == "eksik" and k.aciklama == f"kısmi: {gecerli}/{beklenen} gündüz saati")


def test_gecerli_sifir_gun_ile_gunduzu_eksik_gun_ayirt_edilir():
    """M09 (gerçek sıfır) ve M03 (gündüz eksik, gece 0) eskiden ikisi de «0,0 kWh» idi."""
    m09 = gk.gun_kapsami(kosu("M09_gecerli_sifir_gun"), TZ, LAT, LON)[HEDEF]
    m03 = gk.gun_kapsami(kosu("M03_gunduz_null_gece_sifir"), TZ, LAT, LON)[HEDEF]
    assert m09.kapsam == "tam" and m09.toplam_kwh == 0.0
    assert m03.kapsam == "veri_yok" and m03.toplam_kwh is None and m03.saat == 10     # 10 gece satırı var; sonuç yine boş


def test_hic_satiri_olmayan_ara_gun_kaybolmaz():
    k = gk.gun_kapsami(kosu("M02_gun_satir_yok"), TZ, LAT, LON)
    assert list(k) == [dt.date(2026, 6, 21), HEDEF, dt.date(2026, 6, 23)]
    assert k[HEDEF].saat == 0 and k[HEDEF].kapsam == "veri_yok" and k[HEDEF].neden == "eksik"


def test_ongoru_ufku_tam_takvim_gunu_degildir():
    """M13: koşu ilk gün 10:00'da başlar, son gün 13:00'te biter. Uç günlerin eksiği «ufuk»tur (koşu o saatleri kapsamıyor),
    «eksik» (kapsanan aralıkta boşluk) değildir; ortadaki gün tamdır."""
    k = gk.gun_kapsami(kosu("M13_kismi_ilk_son_gun"), TZ, LAT, LON, gunler=[dt.date(2026, 6, 24)])
    ilk, son, sonraki = k[dt.date(2026, 6, 21)], k[dt.date(2026, 6, 23)], k[dt.date(2026, 6, 24)]
    assert (ilk.kapsam, ilk.neden, ilk.gecerli_gunduz_saat) == ("kismi", "ufuk", 10) and ilk.aciklama == "tahmin günün 10/14 gündüz saatini kapsıyor"
    assert (son.kapsam, son.neden, son.gecerli_gunduz_saat) == ("kismi", "ufuk", 7)
    assert (sonraki.kapsam, sonraki.neden, sonraki.toplam_kwh) == ("veri_yok", "ufuk", None) and sonraki.aciklama == "tahmin bu günü kapsamıyor"
    assert k[HEDEF].tam and k[HEDEF].tam_takvim_gunu
    assert not ilk.tam_takvim_gunu


@pytest.mark.parametrize("gun,lat,lon,tz", [("2026-06-22", 37.87, 32.49, "Europe/Istanbul"), ("2026-12-21", 37.87, 32.49, "Europe/Istanbul"),
                                            ("2026-03-21", 37.87, 32.49, "Europe/Istanbul"), ("2026-09-10", 41.67, 26.56, "Europe/Istanbul"),
                                            ("2026-06-22", 39.74, -104.99, "America/Denver"), ("2026-03-29", 52.52, 13.40, "Europe/Berlin")])
def test_beklenen_gunduz_saati_bagimsiz_gunes_konumuyla_ayni(gun, lat, lon, tz):
    """Gündüz = saat ortasında güneş ufkun üstünde; gün = santral zaman dilimindeki takvim günü (yaz saati geçişi dâhil: 29 Mart Berlin 23 saat)."""
    g = pd.Timestamp(gun).date()
    k = gk.gun_kapsami(None, tz, lat, lon, gunler=[g])[g]
    bas = pd.Timestamp(gun).tz_localize(tz)
    bit = (pd.Timestamp(gun) + pd.Timedelta(days=1)).tz_localize(tz)
    idx = pd.date_range(bas.tz_convert("UTC"), bit.tz_convert("UTC"), freq="h", inclusive="left")
    c = [ref_cos_zenit(t + pd.Timedelta(minutes=30), lat, lon) for t in idx]
    sinirda = sum(1 for x in c if abs(x) < 0.012)          # ufka < ~0,7° yakın saat: iki bağımsız formül farklı sınıflayabilir
    assert k.takvim_saat == len(idx)
    assert abs(k.beklenen_gunduz_saat - sum(1 for x in c if x > 0)) <= sinirda
    if not sinirda:
        assert k.beklenen_gunduz_saat == sum(1 for x in c if x > 0)


def test_koordinat_yoksa_butun_takvim_saatleri_beklenir():
    """Gündüz belirlenemiyorsa eksik gizlenmez: 23 saatlik gün kısmi, 24 saatlik gün tam."""
    k = gk.gun_kapsami(kosu("M07_ogle_1_saat_satir_yok"), TZ)
    assert (k[HEDEF].kapsam, k[HEDEF].gecerli_gunduz_saat, k[HEDEF].beklenen_gunduz_saat) == ("kismi", 23, 24)
    assert k[dt.date(2026, 6, 21)].tam


def test_bos_ve_gecersiz_girdi():
    assert gk.gun_kapsami(None, TZ, LAT, LON) == {}
    assert gk.gun_kapsami(pd.DataFrame(), TZ, LAT, LON) == {}
    bos = gk.gun_kapsami(None, TZ, LAT, LON, gunler=[HEDEF])[HEDEF]
    assert (bos.kapsam, bos.neden, bos.toplam_kwh, bos.beklenen_gunduz_saat) == ("veri_yok", "ufuk", None, 14)
    nan = kosu("M00_tam").copy()
    nan["p50_kw"] = np.nan
    assert gk.gun_kapsami(nan, TZ, LAT, LON) == {}


def test_naive_dizin_utc_sayilir_ve_tekrarli_damga_bir_kez_sayilir():
    df = kosu("M00_tam")
    naive = df.copy()
    naive.index = naive.index.tz_localize(None)
    cift = pd.concat([df, df.iloc[30:40]])
    a, b, c = (gk.gun_kapsami(x, TZ, LAT, LON)[HEDEF] for x in (df, naive, cift))
    assert a == b == c


def test_birlesik_kapsam_bir_santral_eksikse_toplam_tam_degildir():
    assert gk.birlesik_kapsam(["tam", "tam"]) == "tam"
    assert gk.birlesik_kapsam(["tam", "kismi", "tam"]) == "kismi"
    assert gk.birlesik_kapsam(["tam", None]) is None and gk.birlesik_kapsam(["kismi", "veri_yok"]) is None
    assert gk.birlesik_kapsam([]) is None


# ================================================================ tam veride sayılar değişmez
def test_tam_veride_toplamlar_eski_hesapla_birebir_ayni():
    df = kosu("M00_tam")
    yerel = df.tz_convert(TZ)
    eski = yerel["p50_kw"].groupby(yerel.index.date).sum()
    k = gk.gun_kapsami(df, TZ, LAT, LON)
    for g in eski.index:
        assert k[g].toplam_kwh == float(eski[g]), "tam günde toplam yuvarlanmaz, sırası ve değeri eskisiyle aynıdır"
        assert k[g].tam and k[g].saat == 24
    # portföy / dış bildirim satırı: eski alanlar aynı, yeni alanlar ek
    eski_satir = {g.isoformat(): round(float(v), 1) for g, v in eski.items()}
    yeni = ps.gunluk_toplamlar(df, TZ, lat=LAT, lon=LON)
    assert {g: r["p50_kwh"] for g, r in yeni.items()} == eski_satir
    assert all(r["saat"] == 24 and r["kapsam"] == "tam" and r["kismi"] is False for r in yeni.values())
    # yedi gün serisi: tam veride kapsamlı süzgeç eski «> 0» süzgeciyle aynı günleri ve değerleri verir
    gunluk = eski / 1000.0
    pd.testing.assert_series_equal(oz.yedi_gun_serisi(gunluk, k).rename(None), oz.yedi_gun_serisi(gunluk).astype(float).rename(None), check_names=False, check_index_type=False)


def test_on_alti_gunluk_tam_kosuda_yedi_gun_ve_sifir_kuyruk():
    """16 gün + 3 gece saatlik kuyruk: kuyruk günü koşunun kapsamadığı gündür (ufuk) → düşer; ilk 7 gün kalır."""
    idx = pd.date_range("2026-06-20 21:00", periods=16 * 24 + 3, freq="h", tz="UTC")
    gd = gunduz_maskesi(idx)
    df = pd.DataFrame({"p50_kw": np.where(gd.values, 500.0, 0.0)}, index=idx)
    k = gk.gun_kapsami(df, TZ, LAT, LON)
    kuyruk = max(k)
    assert (k[kuyruk].kapsam, k[kuyruk].neden, k[kuyruk].saat) == ("veri_yok", "ufuk", 3)
    yerel = df.tz_convert(TZ)
    gunluk = yerel["p50_kw"].groupby(yerel.index.date).sum() / 1000.0
    yeni, eski = oz.yedi_gun_serisi(gunluk, k), oz.yedi_gun_serisi(gunluk)
    assert list(yeni.index) == list(eski.index) and len(yeni) == 7 and float(yeni.sum()) == float(eski.sum())


# ================================================================ T-02: özet kartı ve yedi günlük liste
def _ozet_hesabi(ad):
    df = kosu(ad)
    k = gk.gun_kapsami(df, TZ, LAT, LON)
    yerel = df.tz_convert(TZ)
    seri = oz.yedi_gun_serisi(yerel["p50_kw"].groupby(yerel.index.date).sum() / 1000.0, k)
    return k, seri


def test_eksik_gun_yedi_gunluk_listeden_kaybolmaz():
    for ad in ("M01_gun_null", "M02_gun_satir_yok", "M03_gunduz_null_gece_sifir", "M04_gunduz_satir_yok_gece_sifir", "M10_tek_gercek_sifir_gerisi_null"):
        k, seri = _ozet_hesabi(ad)
        assert list(seri.index) == [dt.date(2026, 6, 21), HEDEF, dt.date(2026, 6, 23)], ad
        assert math.isnan(seri[HEDEF]), "gündüzü eksik günün değeri boş; 0 değil"
        assert seri[dt.date(2026, 6, 23)] == pytest.approx(7.16115, abs=1e-4), "sonraki gün öne kaymaz"
        assert oz._gk.kapsam_ozeti(k[g] for g in seri.index) == {"gun": 3, "tam": 2, "kismi": 0, "veri_yok": 1}


def test_gercek_sifir_gun_listede_sifir_olarak_kalir():
    k, seri = _ozet_hesabi("M09_gecerli_sifir_gun")
    assert list(seri.index) == [dt.date(2026, 6, 21), HEDEF, dt.date(2026, 6, 23)] and seri[HEDEF] == 0.0


def test_kismi_gun_degeriyle_ve_isaretiyle_kalir():
    k, seri = _ozet_hesabi("M06_ogle_1_saat_null")
    assert seri[HEDEF] == pytest.approx(6.302644, abs=1e-6) and k[HEDEF].sozluk()["aciklama"] == "kısmi: 13/14 gündüz saati"


def test_kapsam_verilmezse_yedi_gun_serisi_eski_davranisinda():
    s = pd.Series([0.0, 30.0, 0.0, 31.0], index=pd.date_range("2026-07-30", periods=4, freq="D").date)
    assert list(oz.yedi_gun_serisi(s).values) == [30.0, 31.0]


def test_icgoru_cumlesi_eksik_gunle_kurulmaz():
    """«Verisi TAM olan ilk şablon» kuralı gün kapsamına da uygulanır: eksik günün toplamı kıyas ya da en yüksek gün cümlesine girmez."""
    k, seri = _ozet_hesabi("M06_ogle_1_saat_null")
    o = oz.GununOzeti()
    o.hava_3gun = [{"g": 1}, {"g": 2}]
    o.bugun_kwh, o.yarin_kwh = k[dt.date(2026, 6, 21)].toplam_kwh, k[HEDEF].toplam_kwh
    o.bugun_kapsam, o.yarin_kapsam = k[dt.date(2026, 6, 21)].sozluk(), k[HEDEF].sozluk()
    o.gunler = ["BUGÜN", "YARIN", "ÇAR"]
    o.gunluk_mwh = [None if v != v else float(v) for v in seri.values]
    o.gunluk_kapsam = [k[g].sozluk() for g in seri.index]
    o.hafta_mwh = None
    assert oz._icgoru_sec(o, "t", {"id": "s"}) is None
    # tam veride aynı çağrı cümleyi kurar (davranış değişmedi)
    k0, seri0 = _ozet_hesabi("M00_tam")
    o.yarin_kwh, o.yarin_kapsam = k0[HEDEF].toplam_kwh, k0[HEDEF].sozluk()
    o.gunluk_mwh = [float(v) for v in seri0.values]
    o.gunluk_kapsam = [k0[g].sozluk() for g in seri0.index]
    assert oz._icgoru_sec(o, "t", {"id": "s"}) == "Yarın beklenen üretim bugünle aynı seviyede."


# ================================================================ T-10: portföy / dış bildirim günlük toplamı
def test_portfoy_gunluk_toplam_kismi_gunu_isaretler():
    m06 = ps.gunluk_toplamlar(kosu("M06_ogle_1_saat_null"), TZ, lat=LAT, lon=LON)["2026-06-22"]
    assert m06["kismi"] is True and m06["kapsam"] == "kismi" and (m06["gecerli_gunduz_saat"], m06["beklenen_gunduz_saat"], m06["saat"]) == (13, 14, 23)
    assert m06["p50_kwh"] == pytest.approx(6302.6, abs=0.05)
    m08 = ps.gunluk_toplamlar(kosu("M08_ardisik_3_saat_null"), TZ, lat=LAT, lon=LON)["2026-06-22"]
    assert m08["kismi"] is True and (m08["gecerli_gunduz_saat"], m08["saat"]) == (11, 21)


def test_portfoy_yalniz_gece_eksik_gun_tamdir():
    """M05: 14 satır (< 20) ama gündüz eksiksiz. Eskiden gün yazılmıyordu; artık tam gün olarak yazılır, toplam tam günle aynıdır."""
    g = ps.gunluk_toplamlar(kosu("M05_gece_null"), TZ, lat=LAT, lon=LON)["2026-06-22"]
    assert g["kismi"] is False and g["kapsam"] == "tam" and g["saat"] == 14 and g["p50_kwh"] == pytest.approx(7161.2, abs=0.05)


@pytest.mark.parametrize("ad", ["M01_gun_null", "M02_gun_satir_yok", "M03_gunduz_null_gece_sifir", "M04_gunduz_satir_yok_gece_sifir", "M10_tek_gercek_sifir_gerisi_null"])
def test_portfoy_gunduzu_olmayan_gun_yazilmaz(ad):
    assert "2026-06-22" not in ps.gunluk_toplamlar(kosu(ad), TZ, lat=LAT, lon=LON)


def test_portfoy_taban_degismedi_kismi_gun_20_saatin_altinda_yazilmaz():
    """Eski taban (20 saat) kısmi günler için aynen geçerli; değeri değiştirilmedi."""
    df = kosu("M00_tam")
    kisa = df[~((yerel_gun(df.index) == HEDEF) & (df.index >= pd.Timestamp("2026-06-22 05:00", tz="UTC")) & (df.index < pd.Timestamp("2026-06-22 10:00", tz="UTC")))]
    assert int((yerel_gun(kisa.index) == HEDEF).sum()) == 19
    assert "2026-06-22" not in ps.gunluk_toplamlar(kisa, TZ, lat=LAT, lon=LON)
    assert ps.gunluk_toplamlar(kosu("M08_ardisik_3_saat_null"), TZ, lat=LAT, lon=LON, min_saat=22).get("2026-06-22") is None


def test_portfoy_toplami_bir_santral_eksikse_tam_gosterilmez():
    gunler = {ad: ps.gunluk_toplamlar(kosu(ad), TZ, lat=LAT, lon=LON).get("2026-06-22") for ad in ("M00_tam", "M06_ogle_1_saat_null", "M03_gunduz_null_gece_sifir")}
    alan = {ad: ps._kapsam_alani(g) for ad, g in gunler.items()}
    assert alan["M00_tam"] == {"kapsam": "tam", "gecerli_gunduz_saat": 14, "beklenen_gunduz_saat": 14}
    assert alan["M03_gunduz_null_gece_sifir"] is None
    # tam + kısmi → toplam sayı var ama kapsamı «kismi»
    ikili = [gunler["M00_tam"], gunler["M06_ogle_1_saat_null"]]
    assert ps._toplam([g["p50_kwh"] for g in ikili]) == pytest.approx(13463.8, abs=0.11)
    assert gk.birlesik_kapsam((ps._kapsam_alani(g) or {}).get("kapsam") for g in ikili) == "kismi"
    # tam + gündüzü olmayan → toplam yok
    uclu = [gunler[a] for a in gunler]
    assert ps._toplam([(g or {}).get("p50_kwh") for g in uclu]) is None
    assert gk.birlesik_kapsam((ps._kapsam_alani(g) or {}).get("kapsam") for g in uclu) is None


# ================================================================ genel bakış ve rapor aynı yardımcıyı kullanır
def test_genel_bakis_gunduzu_eksik_gunde_sifir_demez():
    ist = ZoneInfo(TZ)
    assert gb._gun_toplami(kosu("M03_gunduz_null_gece_sifir"), HEDEF, ist, LAT, LON) == (None, 10)
    assert gb._gun_toplami(kosu("M09_gecerli_sifir_gun"), HEDEF, ist, LAT, LON) == (0.0, 24)
    assert gb._gun_toplami(kosu("M01_gun_null"), HEDEF, ist, LAT, LON) == (None, 0)
    t, saat = gb._gun_toplami(kosu("M06_ogle_1_saat_null"), HEDEF, ist, LAT, LON)
    assert saat == 23 and t == pytest.approx(6302.6, abs=0.05)
    not06 = gb._beklenen_notu(gb._gun(kosu("M06_ogle_1_saat_null"), HEDEF, ist, LAT, LON))
    assert not06["kapsam"] == "kismi" and not06["aciklama"] == "kısmi: 13/14 gündüz saati"
    assert gb._beklenen_notu(gb._gun(kosu("M00_tam"), HEDEF, ist, LAT, LON)) is None
    assert gb._gun_toplami(kosu("M00_tam"), dt.date(2026, 6, 30), ist, LAT, LON) == (None, 0)      # koşu o günü kapsamıyor


def test_rapor_tam_gun_kurali_ayni_ve_eksik_gun_baglamda_tasinir():
    for ad, var in (("M00_tam", True), ("M06_ogle_1_saat_null", False), ("M03_gunduz_null_gece_sifir", False), ("M09_gecerli_sifir_gun", True), ("M05_gece_null", False)):
        _gr, tam = rs._tam_yerel_gunler(kosu(ad), TZ, LAT, LON)
        assert (HEDEF in list(tam)) is var, ad
    eksik = rs._eksik_gunler(kosu("M06_ogle_1_saat_null"), TZ, LAT, LON)
    assert [(e["gun"], e["kapsam"], e["gecerli_gunduz_saat"], e["beklenen_gunduz_saat"]) for e in eksik] == [("2026-06-22", "kismi", 13, 14)]
    assert [e["kapsam"] for e in rs._eksik_gunler(kosu("M03_gunduz_null_gece_sifir"), TZ, LAT, LON)] == ["veri_yok"]
    assert rs._eksik_gunler(kosu("M00_tam"), TZ, LAT, LON) == []
    assert rs._eksik_gunler(kosu("M13_kismi_ilk_son_gun"), TZ, LAT, LON) == [], "ufuk kırpığı eksik gün değildir"
    assert rs._eksik_gunler(kosu("M05_gece_null"), TZ, LAT, LON) == [], "yalnız gece eksik: gündüz tam"


# ================================================================ T-01: Open-Meteo kaynak yolu (sentetik yanıt)
def _om_json(ghi_bos=None, temp_bos=None, idx=None, lat=LAT, lon=LON):
    idx = izgara() if idx is None else idx
    v = [ref_ghi_acik(t - pd.Timedelta(hours=1)) for t in idx]          # Open-Meteo: t damgası = ÖNCEKİ saatin ortalaması
    return {"latitude": lat, "longitude": lon, "timezone": "UTC", "hourly": {
        "time": [t.strftime("%Y-%m-%dT%H:%M") for t in idx],
        "shortwave_radiation": [None if (ghi_bos and ghi_bos(t)) else x for t, x in zip(idx, v)],
        "temperature_2m": [None if (temp_bos and temp_bos(t)) else 20.0 for t in idx],
        "wind_speed_10m": [3.0] * len(idx)}}


def _om(**kw):
    m = OpenMeteoClient()._parse_response(_om_json(**kw))
    s = fs.tahmin_uret(PLANT, m, fs.TahminGirdisi(mode="A"), simdi=SIMDI)
    return m, s, s.h[yerel_gun(s.h.index) == HEDEF]


GUNDUZ22 = lambda t: pd.Timestamp("2026-06-22 03:00", tz="UTC") < t <= pd.Timestamp("2026-06-22 17:00", tz="UTC")   # noqa: E731


def test_open_meteo_bos_isinim_sifir_olarak_kaydedilmez():
    """KANIT/D05 test_K07 / test_B01. Eski: 24 satır, hepsi 0 kW, eksik sayacı 0 → «geçerli sıfır üretim günü»."""
    m, s, d = _om(ghi_bos=GUNDUZ22)
    assert int(m.ghi.isna().sum()) == 14, "boş ışınım boş kalır"
    assert s.n_eksik >= 14 and len(d) == 10 and float(d["p50_kw"].sum()) == 0.0
    k = gk.gun_kapsami(s.h, TZ, LAT, LON)[HEDEF]
    assert (k.kapsam, k.gecerli_gunduz_saat, k.beklenen_gunduz_saat, k.toplam_kwh) == ("veri_yok", 0, 14, None)


def test_open_meteo_tek_ogle_saati_bos_kismi_gun():
    m, s, d = _om(ghi_bos=lambda t: t == pd.Timestamp("2026-06-22 10:00", tz="UTC"))
    assert len(d) == 23 and s.n_eksik == 1
    k = gk.gun_kapsami(s.h, TZ, LAT, LON)[HEDEF]
    assert (k.kapsam, k.gecerli_gunduz_saat, k.beklenen_gunduz_saat) == ("kismi", 13, 14) and k.toplam_kwh == pytest.approx(6302.644, abs=0.5)


def test_open_meteo_ayni_eksik_isinimda_da_sicaklikta_da_ayni_sonucu_verir():
    """KANIT/D05 test_K08: aynı eksik, değişkene göre iki farklı davranıştı (ışınım → 0 kW satır; sıcaklık → satır yok)."""
    _, s_g, d_g = _om(ghi_bos=GUNDUZ22)
    _, s_t, d_t = _om(temp_bos=lambda t: pd.Timestamp("2026-06-22 03:00", tz="UTC") <= t < pd.Timestamp("2026-06-22 17:00", tz="UTC"))
    assert len(d_g) == len(d_t) == 10 and s_g.n_eksik == s_t.n_eksik == 14
    assert list(d_g.index) == list(d_t.index)


def test_open_meteo_tam_yanitta_sayilar_degismez():
    """Boş değer yokken yeni ayrıştırma eskisiyle (shift(-1).fillna(0)) birebir aynı seriyi verir (ufuk sonu gece)."""
    j = _om_json()
    m = OpenMeteoClient()._parse_response(j)
    eski = pd.Series(j["hourly"]["shortwave_radiation"], index=m.ghi.index, dtype=float).shift(-1).fillna(0.0)
    pd.testing.assert_series_equal(m.ghi, eski, check_names=False)
    assert int(m.ghi.isna().sum()) == 0


def test_open_meteo_ufuk_sonu_gunduzse_son_saat_sifir_degil_bos():
    """Öngörü ufku tam takvim günü değildir: UTC ufku 23:00'te biter; Denver'da (UTC−6/−7) o saat öğleden sonradır.
    Kaydırmanın açtığı son saatin değeri bilinmez → boş. İstanbul'da aynı saat gecedir → 0 gerçek değerdir."""
    idx = pd.date_range("2026-06-21 00:00", periods=48, freq="h", tz="UTC")
    denver = OpenMeteoClient()._parse_response(_om_json(idx=idx, lat=39.74, lon=-104.99))
    assert ref_cos_zenit(idx[-1] + pd.Timedelta(minutes=30), 39.74, -104.99) > 0.3
    assert math.isnan(denver.ghi.iloc[-1]) and int(denver.ghi.isna().sum()) == 1
    istanbul = OpenMeteoClient()._parse_response(_om_json(idx=idx))
    assert ref_cos_zenit(idx[-1] + pd.Timedelta(minutes=30)) < 0
    assert istanbul.ghi.iloc[-1] == 0.0 and int(istanbul.ghi.isna().sum()) == 0


def test_open_meteo_yerel_dilimli_yanit_da_ayni_kural():
    """timezone='Europe/Istanbul' yanıtı (yerel, dilimsiz damga): boş ışınım yine boş, yerel gece yarısı sonu 0."""
    idx = pd.date_range("2026-06-21 00:00", periods=48, freq="h", tz=TZ)
    j = _om_json(idx=idx.tz_convert("UTC"), ghi_bos=lambda t: t == pd.Timestamp("2026-06-22 09:00", tz="UTC"))
    j["timezone"] = TZ
    j["hourly"]["time"] = [t.strftime("%Y-%m-%dT%H:%M") for t in idx]
    m = OpenMeteoClient()._parse_response(j)
    assert int(m.ghi.isna().sum()) == 1 and m.ghi.iloc[-1] == 0.0
    bos = m.ghi[m.ghi.isna()].index[0]
    assert bos.tz_convert("UTC") == pd.Timestamp("2026-06-22 08:00", tz="UTC")     # değer bir saat geri alınır (aralık başı damgası)


# ================================================================ varsayılan arşiv yolu (kendi NWP arşivi; sentetik çerçeve)
def test_varsayilan_arsiv_yolu_bos_isinimi_satir_olarak_yazmaz():
    """Sağlayıcı ayarı DEĞİŞMEDİ (varsayılan «acik»). Arşive yazım: ışınımı boş saat satır olmaz (0 yazılmaz) → koşuda o saatin
    satırı yoktur → gün kapsamı yardımcısı eksik gündüzü sayar."""
    from pvquant.config import get_settings
    assert get_settings().meteo_kaynak == "acik"
    idx = izgara()
    gd = gunduz_maskesi(idx)
    hedef_gunduz = (yerel_gun(idx) == HEDEF) & gd.values
    df = pd.DataFrame({"ghi": [ref_ghi_acik(t) for t in idx], "temp_air": 20.0, "wind_speed_10m": 3.0, "cloud_cover": 10.0}, index=idx)
    df.loc[hedef_gunduz, "ghi"] = np.nan
    satirlar = acik_nwp.satirlar_uret(df, acik_nwp.KAYNAK, pd.Timestamp("2026-06-20 18:00", tz="UTC"), LAT, LON)
    assert len(satirlar) == 72 - 14 and all(r["ghi"] is not None for r in satirlar), "boş ışınım 0 olarak arşive girmez"
    okunan = pd.DataFrame([{k: r[k] for k in ("ghi", "temp_air", "wind_speed_10m", "cloud_cover")} for r in satirlar],
                          index=pd.DatetimeIndex([pd.Timestamp(r["ts"]) for r in satirlar]))
    m = acik_nwp._cerceve_to_meteodata(okunan, LAT, LON)
    s = fs.tahmin_uret(PLANT, m, fs.TahminGirdisi(mode="A"), simdi=SIMDI)
    k = gk.gun_kapsami(s.h, TZ, LAT, LON)[HEDEF]
    assert (k.kapsam, k.neden, k.gecerli_gunduz_saat, k.saat, k.toplam_kwh) == ("veri_yok", "eksik", 0, 10, None)
    assert s.n_eksik == 0, "satır hiç gelmediğinde koşunun eksik sayacı 0 kalır; ayrımı gün kapsamı yapar"
    # tam çerçevede aynı yol tam gün verir
    tam = pd.DataFrame({"ghi": [ref_ghi_acik(t) for t in idx], "temp_air": 20.0, "wind_speed_10m": 3.0, "cloud_cover": 10.0}, index=idx)
    s2 = fs.tahmin_uret(PLANT, acik_nwp._cerceve_to_meteodata(tam, LAT, LON), fs.TahminGirdisi(mode="A"), simdi=SIMDI)
    assert gk.gun_kapsami(s2.h, TZ, LAT, LON)[HEDEF].tam


# ================================================================ rapor JSON: eksik gün anahtarı yalnız varsa yazılır
def test_rapor_json_eksik_gun_blogu_yalniz_eksik_varsa():
    from pvquant.reporting import schemas
    alanlar = schemas.ForecastReport.model_fields
    assert "missing_days" in alanlar and alanlar["missing_days"].default is None
    md = schemas.MissingDay(date="2026-06-22", coverage="partial", valid_daytime_hours=13, expected_daytime_hours=14)
    assert md.model_dump() == {"date": "2026-06-22", "coverage": "partial", "valid_daytime_hours": 13, "expected_daytime_hours": 14}


# ================================================================ portföy tahmini (ortak saat kümesi) aynı yardımcıyı kullanır
def test_portfoy_ortak_saat_kumesi_en_kotu_uyenin_kapsamini_tasir():
    """Portföy tahmini üyelerin ORTAK saatlerinden kurulur: bir üyenin eksik öğle saati bütün portföyden düşer (23 saat ≥ 20 → gün listelenir).
    Gün artık «kismi» işaretlidir; iki üye de tamsa «tam»."""
    tam, eksik = kosu("M00_tam"), kosu("M07_ogle_1_saat_satir_yok")
    ortak = tam.index.intersection(eksik.index)
    k = gk.ortak_kapsam(ortak, TZ, [(LAT, LON), (38.4, 27.1)])
    assert (k[HEDEF].kapsam, k[HEDEF].neden) == ("kismi", "eksik") and k[HEDEF].beklenen_gunduz_saat - k[HEDEF].gecerli_gunduz_saat == 1
    assert k[dt.date(2026, 6, 21)].tam and k[dt.date(2026, 6, 23)].tam
    assert all(x.tam for x in gk.ortak_kapsam(tam.index, TZ, [(LAT, LON), (38.4, 27.1)]).values())
    assert gk.ortak_kapsam(pd.DatetimeIndex([], tz="UTC"), TZ, [(LAT, LON)]) == {}
    # gündüzü hiç olmayan ortak küme: veri yok
    gunduzsuz = tam.index.intersection(kosu("M04_gunduz_satir_yok_gece_sifir").index)
    assert gk.ortak_kapsam(gunduzsuz, TZ, [(LAT, LON)])[HEDEF].kapsam == "veri_yok"


def test_portfoy_yarin_kpi_kismi_gunu_notla_verir():
    from pvquant.services import portfoy_alan_service as pa
    bugun = dt.date(2026, 6, 21)
    k = gk.gun_kapsami(kosu("M06_ogle_1_saat_null"), TZ, LAT, LON)[HEDEF].sozluk()
    o = {"gunluk": [{"gun": "2026-06-22", "p50_mwh": 6.3, "p10_mwh": 5.0, "p90_mwh": 7.0, "saat": 23, "kapsam": "kismi", "kismi": True}],
         "gunluk_kapsam": [k], "belirsizlik": {"durum": "sinanmadi"}, "kural": "program"}
    y = pa._yarin_cikar(o, bugun, "canli")
    assert y["p50"] == 6.3 and y["kapsam"] == "kismi" and y["kapsam_notu"] == "kısmi: 13/14 gündüz saati" and y["neden"] is None
    # gündüzü olmayan gün listede yoktur → sayı yok, neden açık
    k3 = gk.gun_kapsami(kosu("M03_gunduz_null_gece_sifir"), TZ, LAT, LON)[HEDEF].sozluk()
    y3 = pa._yarin_cikar({"gunluk": [], "gunluk_kapsam": [k3], "belirsizlik": {}}, bugun, "canli")
    assert y3["p50"] is None and y3["neden"] == "yarının gündüz saatleri için tahmin yok (hava verisi eksik)" and y3["kapsam"] == "veri_yok" and y3["kapsam_notu"] is None
    # eski ara kayıt (kapsam alanı yok): davranış eskisi gibi
    eski = pa._yarin_cikar({"gunluk": [{"gun": "2026-06-22", "p50_mwh": 7.1, "p10_mwh": 6.0, "p90_mwh": 8.0, "saat": 24}], "belirsizlik": {}}, bugun, "ara_kayit")
    assert eski["p50"] == 7.1 and eski["neden"] is None and eski["kapsam"] is None and eski["kapsam_notu"] is None
    assert pa._yarin_cikar({"gunluk": [], "belirsizlik": {}}, bugun, "canli")["neden"] == "yarın için tahmin saati yok"
