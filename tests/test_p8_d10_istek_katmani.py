"""Paket 8 (D10) — istek katmanları (veritabanı gerekmez): ortak katman, santral başına taze kapsam, içerik özeti, toplu ön okuma sözlüğü,
üst küme dilimi ve eşdeğer saatlik hesap anahtarı. Kapsam dışında hiçbir şey saklanmaz; kapatma anahtarı her katmanı kapatır."""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.services import dengesizlik_service as ds
from pvquant.services import istek_onbellegi as io_


def _sayac():
    n = {"c": 0}

    def f(x):
        n["c"] += 1
        return pd.DataFrame({"a": [x, x + 1]})
    return n, f


def test_ortak_katman_santral_kapsamlari_arasinda_paylasilir_ve_istek_bitince_silinir():
    n, f = _sayac()
    ortak = io_.tekille("t.ortak", lambda x: (x,), ortak=True)(f)
    yerel = io_.tekille("t.yerel", lambda x: (x,))(f)
    with io_.ortak_kapsam():
        for _ in range(3):                 # üç «santral»
            with io_.yeni_kapsam():
                ortak(1); ortak(1); yerel(1); yerel(1)
        assert n["c"] == 1 + 3, "ortak okuma istek boyunca 1 kez; santrala özgü okuma santral başına 1 kez"
    with io_.kapsam():
        ortak(1)
    assert n["c"] == 5, "ortak katman kapandıktan sonra girdi taşınmaz"
    ortak(1); yerel(1)
    assert n["c"] == 7, "kapsam dışında tekilleme yok"


def test_yeni_kapsam_dis_kapsamdan_bagimsizdir_ve_cikista_disi_geri_verir():
    n, f = _sayac()
    g = io_.tekille("t.g", lambda x: (x,))(f)
    with io_.kapsam():
        g(1)
        dis = io_.kapsam_sozlugu()
        with io_.yeni_kapsam():
            assert io_.kapsam_sozlugu() is not dis and not io_.kapsam_sozlugu()
            g(1)
        assert io_.kapsam_sozlugu() is dis
        g(1)
    assert n["c"] == 2 and io_.kapsam_sozlugu() is None


def test_donen_deger_kopyadir_cagiran_degistirse_de_onbellek_bozulmaz():
    _, f = _sayac()
    g = io_.tekille("t.k", lambda x: (x,), ortak=True)(f)
    with io_.ortak_kapsam():
        a = g(5); a.loc[0, "a"] = -1
        assert g(5)["a"].tolist() == [5, 6]


def test_kapatma_anahtari_butun_katmanlari_kapatir(monkeypatch):
    monkeypatch.setenv("PVQ_ISTEK_ONBELLEK", "0")
    n, f = _sayac()
    g = io_.tekille("t.kapali", lambda x: (x,), ortak=True)(f)
    with io_.ortak_kapsam(), io_.kapsam(), io_.yeni_kapsam():
        g(1); g(1)
        io_.on_okuma_yaz("k", {"p": {"olay": False}})
        assert io_.on_okuma_satiri("k", "p") is None and not io_.tabloda_yok("olay", "k", "p") and io_.kapsam_sozlugu() is None
    assert n["c"] == 2


def test_toplu_on_okuma_sozlugu_yalniz_kesin_bilgide_atlatir():
    assert not io_.tabloda_yok("olay", "k1", "p1"), "ön okuma yokken sorgu yapılır"
    with io_.ortak_kapsam():
        io_.on_okuma_yaz("k1", {"p1": {"olay": False, "sayac": True}})
        assert io_.tabloda_yok("olay", "k1", "p1") is True
        assert io_.tabloda_yok("sayac", "k1", "p1") is False, "satır var → sorgu yapılır"
        assert io_.tabloda_yok("kgup_musteri", "k1", "p1") is False, "ön okunmamış tablo → sorgu yapılır"
        assert io_.tabloda_yok("olay", "k1", "p2") is False, "ön okunmamış santral → sorgu yapılır"
        assert io_.tabloda_yok("olay", "k2", "p1") is False, "başka kiracının ön okuması kullanılmaz"
    assert not io_.tabloda_yok("olay", "k1", "p1")


def test_cerceve_ozeti_icerige_bakar():
    a = pd.DataFrame({"x": [1.0, np.nan]}, index=pd.date_range("2026-01-01", periods=2, freq="h", tz="UTC"))
    b = a.copy()
    assert io_.cerceve_ozeti(a) == io_.cerceve_ozeti(b) and a is not b
    b.iloc[0, 0] = 2.0
    assert io_.cerceve_ozeti(a) != io_.cerceve_ozeti(b)
    assert io_.cerceve_ozeti(a) != io_.cerceve_ozeti(a.rename(columns={"x": "y"})), "sütun adı kimliğe girer"
    assert io_.cerceve_ozeti(a) != io_.cerceve_ozeti(a.set_axis(a.index + pd.Timedelta(hours=1))), "dizin kimliğe girer"
    assert io_.cerceve_ozeti(None) is None and io_.cerceve_ozeti(3) == "3"


def test_saatlik_hesap_anahtari_girdi_degisince_degisir():
    ix = pd.date_range("2026-11-01", periods=3, freq="h", tz="UTC")
    df = pd.DataFrame({"ts_utc": ix, "gercek_kw": [1.0, 2.0, 3.0], "kgup_kw": [1.0, 1.0, 1.0]})
    fiyat = pd.DataFrame({"ptf": [1.0, 2.0, 3.0], "smf": [1.0, 2.0, 3.0]}, index=ix)
    k0 = ds._saatlik_hesap_anahtari(df, fiyat, None, "lisansli_serbest", 0, False, None, {"kaynak": "program"})
    assert k0 == ds._saatlik_hesap_anahtari(df.copy(), fiyat.copy(), None, "lisansli_serbest", 0, False, None, {"kaynak": "program"})
    d2 = df.copy(); d2.loc[1, "gercek_kw"] = 9.0
    f2 = fiyat.copy(); f2.iloc[0, 0] = 7.0
    farkli = [ds._saatlik_hesap_anahtari(d2, fiyat, None, "lisansli_serbest", 0, False, None, {"kaynak": "program"}),
              ds._saatlik_hesap_anahtari(df, f2, None, "lisansli_serbest", 0, False, None, {"kaynak": "program"}),
              ds._saatlik_hesap_anahtari(df, fiyat, None, "lisanssiz", 0, False, None, {"kaynak": "program"}),
              ds._saatlik_hesap_anahtari(df, fiyat, None, "lisansli_serbest", 30, False, None, {"kaynak": "program"}),
              ds._saatlik_hesap_anahtari(df, fiyat, None, "lisansli_serbest", 0, True, None, {"kaynak": "program"}),
              ds._saatlik_hesap_anahtari(df, fiyat, None, "lisansli_serbest", 0, False, pd.Series([0.1, 0.1, 0.1], index=ix), {"kaynak": "program"}),
              ds._saatlik_hesap_anahtari(df, fiyat, None, "lisansli_serbest", 0, False, None, {"kaynak": "sabit", "sabit_mwh": 1.0})]
    assert len({k0, *farkli}) == 8, "her girdi anahtarı ayırır (yanlış paylaşım olmaz)"


def test_ust_kume_dilimi_bos_sutunu_dar_sorgunun_bicimine_getirir():
    ix = pd.date_range("2026-11-01", periods=4, freq="h", tz="UTC")
    df = pd.DataFrame({"ts_utc": ix, "gercek_kw": [1.0, 2.0, 3.0, 4.0], "kgup_kw": [1.0, 1.0, np.nan, np.nan], "naif_kw": [np.nan, 1.0, 2.0, 3.0]})
    dar = ds._ham_dilim(df, np.array([False, False, True, True]))
    assert dar["ts_utc"].tolist() == list(ix[2:]) and dar.index.tolist() == [0, 1]
    assert dar["kgup_kw"].dtype == object and dar["kgup_kw"].tolist() == [None, None], "bütünüyle NULL sütun: kendi sorgusundaki gibi object/None"
    assert dar["gercek_kw"].dtype == float and dar["naif_kw"].dtype == float
    assert df["kgup_kw"].dtype == float and len(df) == 4, "üst küme çerçevesi değişmez"
    bos = ds._ham_dilim(df, np.zeros(4, dtype=bool))
    assert bos.empty and list(bos.columns) == list(df.columns)


def test_program_penceresi_ipucu_kapsam_disinda_etkisiz_ve_azalmaz():
    ds.program_penceresi_ipucu("k", "p", 120)
    assert io_.kapsam_sozlugu() is None
    with io_.kapsam():
        ds.program_penceresi_ipucu("k", "p", 120); ds.program_penceresi_ipucu("k", "p", 30)
        assert io_.kapsam_sozlugu()[("ds.program_gun_ipucu", "k", "p")] == 120
        assert ("ds.program_gun_ipucu", "k", "p2") not in io_.kapsam_sozlugu()
    assert ds.PROGRAM_DF_UST_SQL != ds.PROGRAM_DF_SQL and ":g2" in ds.PROGRAM_DF_UST_SQL and ":g2" not in ds.PROGRAM_DF_SQL
    assert ds.PROGRAM_DF_UST_SQL.replace(", (g.ts_utc >= (SELECT max(ts_utc) FROM g) - (:g2 * INTERVAL '1 day')) AS dar, current_setting('TimeZone') AS oturum_tz", "") == ds.PROGRAM_DF_SQL
