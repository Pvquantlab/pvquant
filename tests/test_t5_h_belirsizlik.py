"""T5-H — belirsizlik kalibrasyonu: ham / mevcut (servis) / aday bantlar aynı ileri dilimlerde ve ortak geçerli saatlerde. Ayar ham banttan,
yalnız geçmişten öğrenilir; az veride ayar üretilmez; çıktı sonlu ve sıralıdır; P50 ve geçmiş yayın değişmez."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import risk_motoru as rm
from pvquant.services import konformal_service as ks
from pvquant.services.degerlendirme import belirsizlik as bl
from pvquant.services.degerlendirme import sentetik as sn

KAP = 1000.0


@pytest.fixture(scope="module")
def satirlar():
    return sn.bant_satirlari()


@pytest.fixture(scope="module")
def sonuc(satirlar):
    return bl.ileri_degerlendir(satirlar, KAP, kunye={"veri_turu": "sentetik"})


def _kucuk(n=30, p50=500.0, yari=50.0, ufuk=10.0, bas="2026-06-01"):
    ix = pd.date_range(bas + " 08:00", periods=n, freq="D", tz="UTC")
    return pd.DataFrame({"ts_utc": ix, "power_kw": p50, "p10": p50 - yari, "p50": p50, "p90": p50 + yari, "ufuk_saat": ufuk})


# ---- mevcut yöntem ürünle aynı; ham banttan ve yalnız geçmişten öğrenme -------------------------------------------------------------------
def test_mevcut_uygula_urunun_uygula_df_kuraliyla_ayni():
    ix = pd.date_range("2026-06-10 00:00", periods=48, freq="h", tz="UTC")
    rng = np.random.default_rng(3)
    p50 = pd.Series(rng.uniform(0, 900, 48), index=ix)
    h = pd.DataFrame({"p10_kw": p50 * 0.8, "p50_kw": p50, "p90_kw": p50 * 1.25})
    h.iloc[5, 0] = np.nan; h.iloc[9, 1] = np.nan; h.iloc[11, 2] = np.nan                     # tek taraflı ve P50'siz satırlar
    saatlik = {str(k): float(v) for k, v in zip(range(24), rng.uniform(-120, 80, 24), strict=True)}
    for ayar in ({"grup": "saat", "q_hat": {**saatlik, "_genel": -30.0}},
                 {"grup": "saat_ufuk", "q_hat": {"0-24": {**saatlik, "_genel": 10.0}, "24-72": {"_genel": 60.0}, "_genel": 5.0}}):
        urun = ks.uygula_df(h, ayar, KAP, run_at=ix[0])
        d = pd.DataFrame({"ts_utc": ix, "power_kw": 0.0, "p10": h["p10_kw"].values, "p50": h["p50_kw"].values, "p90": h["p90_kw"].values,
                          "ufuk_saat": (ix - ix[0]).total_seconds() / 3600.0})
        d["saat"] = d["ts_utc"].dt.hour
        a, b = bl.mevcut_uygula(d, ayar, KAP)
        assert np.allclose(a.values, urun["p10_kw"].values, equal_nan=True) and np.allclose(b.values, urun["p90_kw"].values, equal_nan=True)
    a, b = bl.mevcut_uygula(d, None, KAP)
    assert np.allclose(a.values, d["p10"].values, equal_nan=True) and np.allclose(b.values, d["p90"].values, equal_nan=True)   # ayar yok → ham = servis


def test_ayar_ham_banttan_ogrenilir_servis_kolonu_ogrenmeyi_degistirmez(satirlar):
    d, _ = bl.hazirla(satirlar, KAP)
    servisli = d.assign(p10_servis=d["p10"] * 0.5, p90_servis=d["p90"] * 1.5)
    assert bl.aday_ayar(d, KAP) == bl.aday_ayar(servisli, KAP) and bl.mevcut_ayar(d, KAP) == bl.mevcut_ayar(servisli, KAP)
    genis = d.assign(p10=d["p10"] * 0.5, p90=d["p90"] * 1.5)                                  # HAM bant değişirse ayar değişir
    assert bl.aday_ayar(genis, KAP)["genel"] < bl.aday_ayar(d, KAP)["genel"]


def test_ileri_dilim_gelecegi_ogrenmeye_sokmaz(satirlar, sonuc):
    """Bir sınama dilimindeki ve sonrasındaki ölçümler bozulursa, O dilimin ayarı (dilim başından önce öğrenilen) değişmez."""
    k = sonuc["dilimler"][6]
    t0 = pd.Timestamp(k["sinama"]["bas"])
    bozuk = satirlar.copy()
    bozuk.loc[bozuk["ts_utc"] >= t0, "power_kw"] = 0.0
    r2 = bl.ileri_degerlendir(bozuk, KAP)
    for i in range(7):
        assert r2["dilimler"][i]["mevcut_ayar"] == sonuc["dilimler"][i]["mevcut_ayar"] and r2["dilimler"][i]["aday_ayar"] == sonuc["dilimler"][i]["aday_ayar"]
    assert r2["dilimler"][8]["aday_ayar"] != sonuc["dilimler"][8]["aday_ayar"]                 # sonraki dilimler bozuk ölçümü (artık geçmiş) görür
    assert all(x["egitim"]["bit"] == x["sinama"]["bas"] for x in sonuc["dilimler"])


# ---- az veri: ayar üretilmez; saat grubu azsa genel düzeltmeye dönülür ----------------------------------------------------------------------
def test_toplam_yetersizse_ayar_uretilmez_ve_sonuc_belirsiz():
    az = sn.bant_satirlari(gun=10)                                                           # 10 gün × 12 saat < 168 gündüz saati/kova
    d, _ = bl.hazirla(az[az["ufuk_saat"] < 24], KAP)
    assert len(d) < bl.MIN_TOPLAM and bl.aday_ayar(d, KAP) is None and bl.aday_ayar(d, KAP, skor="oransal") is None and bl.mevcut_ayar(d, KAP) is None
    r = bl.ileri_degerlendir(az[az["ufuk_saat"] < 24], KAP)
    assert r["karar"]["sonuc"] == "belirsiz" and r["ortak"]["ayarli_dilim"] == 0 and r["yontemler"] == {}
    y10, y90, dz = bl.aday_uygula(d, None, KAP)
    assert (dz == "ayar_yok").all() and np.allclose(y10, d["p10"]) and np.allclose(y90, d["p90"])                                  # ayar yok → bant ham kalır


def test_saat_grubu_azsa_kova_geneline_o_da_yoksa_genel_duzeltmeye_doner(satirlar):
    d, _ = bl.hazirla(satirlar, KAP)
    egitim = d[d["ts_utc"] < pd.Timestamp("2026-06-24", tz="UTC")]                             # seyrek saatler (03 ve 16 UTC) 9 gündür var: < MIN_GRUP
    a = bl.aday_ayar(egitim, KAP)
    yakin = a["kovalar"]["0-24"]
    assert "3" not in yakin["saat"] and "16" not in yakin["saat"] and "10" in yakin["saat"] and yakin["saat"]["10"]["n"] >= bl.MIN_GRUP
    assert a["kovalar"]["72-168"] == {"n": 0, "genel": None, "saat": {}}
    q, duzey = bl.aday_q(a, [10, 3, 10], ["0-24", "0-24", "72-168"])
    assert list(duzey) == ["saat_kova", "kova", "genel"] and q[1] == yakin["genel"] and q[2] == a["genel"]
    assert q[0] < 0 and q[1] < 0                                                             # yakın ufukta ham bant fazla geniş → negatif q̂


# ---- negatif düzeltmenin sınırı: dar bantlı saat başka saatlerin kW'ıyla P50'ye çökmez --------------------------------------------------------
def test_negatif_duzeltme_siniri_mevcut_kural_coker_aday_cokmez(sonuc):
    y = sonuc["yontemler"]
    assert y["mevcut"]["sifir_genislik"] > 20 and y["aday_oransal"]["sifir_genislik"] == 0 and y["aday"]["sifir_genislik"] < y["mevcut"]["sifir_genislik"] / 5
    safak = sonuc["kirilim"]["saat_yerel"]["6"]                                              # 03 UTC = 06 yerel: yalnız dönem sonunda görünen dar bantlı saat
    assert safak["mevcut"]["picp80_pct"] < 70.0 and safak["aday"]["picp80_pct"] >= 80.0 and safak["aday_oransal"]["picp80_pct"] >= 75.0
    assert y["aday"]["duzey_dagilimi"]["kova"] > 0 and y["aday"]["duzey_dagilimi"]["saat_kova"] > 0


def test_oransal_aday_orta_noktayi_gecemez_ve_mutlak_aday_baska_grubun_negatifini_uygulamaz():
    d, _ = bl.hazirla(_kucuk(4, yari=10.0), KAP)
    oransal = {"skor": "oransal", "genel": -3.0, "kovalar": {}}                               # uç: q̂ = −3 (genişliğin 3 katı daralt)
    a, b, _ = bl.aday_uygula(d, oransal, KAP)
    assert np.allclose(a, 500.0) and np.allclose(b, 500.0)                                   # −0,5 ile sınırlandı: orta nokta, ötesi değil
    mutlak_genel = {"skor": "mutlak", "genel": -400.0, "kovalar": {}}
    a, b, dz = bl.aday_uygula(d, mutlak_genel, KAP)
    assert (dz == "genel").all() and np.allclose(a, 490.0) and np.allclose(b, 510.0)          # başka grubun negatifi uygulanmadı: bant ham kaldı
    kendi = {"skor": "mutlak", "genel": 0.0, "kovalar": {"0-24": {"n": 99, "genel": 0.0, "saat": {"8": {"q": -400.0, "n": 30}}}}}
    a, b, dz = bl.aday_uygula(d, kendi, KAP)
    assert (dz == "saat_kova").all() and np.allclose(a, 500.0) and np.allclose(b, 500.0)      # kendi grubunun negatifi: sıralama sınırına kadar
    genislet = {"skor": "mutlak", "genel": 2000.0, "kovalar": {}}
    a, b, _ = bl.aday_uygula(d, genislet, KAP)
    assert np.allclose(a, 0.0) and np.allclose(b, KAP)                                       # pozitif düzeltme fiziksel sınırda durur


# ---- ortak geçerli saatler ve ölçütler ------------------------------------------------------------------------------------------------------
def test_tum_yontemler_ayni_ortak_saatlerde_ve_olcutler_tam(sonuc):
    y = sonuc["yontemler"]
    assert set(y) == {"ham", "mevcut", "aday", "aday_oransal"} and len({v["n"] for v in y.values()}) == 1 and y["ham"]["n"] == sonuc["ortak"]["n"] > bl.MIN_TOPLAM
    for v in y.values():
        assert v["sonlu"] and v["ters_sira"] == 0 and v["negatif_alt"] == 0 and v["tavan_ustu"] == 0 and v["p50_bant_disi"] == 0
        assert all(v[k] is not None for k in ("picp80_pct", "genislik_kw", "kantil_kaybi_kw", "aralik_skoru_kw", "kapsama_hatasi_pt"))
    d = sonuc["ortak"]["dislanan"]
    assert d["ilk_dilim_oncesi"] > 0 and d["ayar_ogrenilemeyen_dilim"] > 0 and sonuc["ortak"]["ayarli_dilim"] == sonuc["ortak"]["toplam_dilim"] - 1
    assert sum(k["n"] for k in sonuc["kirilim"]["ufuk"].values()) == sonuc["ortak"]["n"] == sum(k["n"] for k in sonuc["kirilim"]["saat_yerel"].values())
    assert set(sonuc["kirilim"]["mevsim"]) == {"ilkbahar", "yaz"} and set(sonuc["kirilim"]["ufuk"]) == {"0-24", "24-72"}


def test_ham_bant_yakinda_fazla_genis_uzakta_dar_ve_kalibrasyon_ikisini_de_duzeltir(sonuc):
    u = sonuc["kirilim"]["ufuk"]
    assert u["0-24"]["ham"]["picp80_pct"] > 95.0 and u["24-72"]["ham"]["picp80_pct"] < 80.0
    for ad in ("mevcut", "aday", "aday_oransal"):
        assert abs(u["24-72"][ad]["picp80_pct"] - 80.0) < 4.0 and u["0-24"][ad]["genislik_kw"] < u["0-24"]["ham"]["genislik_kw"]
        assert u["24-72"][ad]["genislik_kw"] > u["24-72"]["ham"]["genislik_kw"]


def test_genisleyerek_gelen_kapsama_iyilesme_sayilmaz():
    m = {"picp80_pct": 70.0, "aralik_skoru_kw": 200.0, "genislik_kw": 100.0}
    genis = {"picp80_pct": 79.0, "aralik_skoru_kw": 205.0, "genislik_kw": 140.0}
    k = bl._karar(m, genis, 1000, 5, bl.MIN_TOPLAM)
    assert k["sonuc"] == "yalniz_genisleme" and "iyileşme sayılmaz" in k["neden"] and k["genislik_fark_kw"] == 40.0
    iyi = {"picp80_pct": 79.0, "aralik_skoru_kw": 180.0, "genislik_kw": 110.0}
    assert bl._karar(m, iyi, 1000, 5, bl.MIN_TOPLAM)["sonuc"] == "aday_daha_iyi"
    kotu = {"picp80_pct": 60.0, "aralik_skoru_kw": 230.0, "genislik_kw": 80.0}
    assert bl._karar(m, kotu, 1000, 5, bl.MIN_TOPLAM)["sonuc"] == "aday_daha_kotu"
    sisirilmis = {"picp80_pct": 99.0, "aralik_skoru_kw": 190.0, "genislik_kw": 185.0}          # skor düşse de kapsama hedeften uzaklaştı
    assert bl._karar({"picp80_pct": 80.0, "aralik_skoru_kw": 200.0, "genislik_kw": 100.0}, sisirilmis, 1000, 5, bl.MIN_TOPLAM)["sonuc"] != "aday_daha_iyi"
    assert bl._karar(m, iyi, bl.MIN_TOPLAM - 1, 5, bl.MIN_TOPLAM)["sonuc"] == "belirsiz" and bl._karar(m, iyi, 1000, 0, bl.MIN_TOPLAM)["sonuc"] == "belirsiz"


def test_karar_olcumdur_servis_ayarini_degistirmez(sonuc):
    assert sonuc["karar"]["sonuc"] in ("aday_daha_iyi", "fark_yok", "aday_daha_kotu", "yalniz_genisleme") and "değiştirmez" in sonuc["karar"]["not"]
    assert sonuc["karar"]["aday_oransal"]["sonuc"] == "aday_daha_iyi" and sonuc["karar"]["aday_oransal"]["aralik_skoru_fark_kw"] < 0
    assert "P50" in sonuc["degismeyen"] and sonuc["parametreler"]["min_toplam"] == ks.MIN_TOPLAM and sonuc["parametreler"]["min_grup"] == ks.MIN_GRUP


# ---- kenar durumları: sonlu ve sıralı çıktı --------------------------------------------------------------------------------------------------
def test_kenar_durumlari_sayilir_ve_cikti_sonlu_sirali(satirlar):
    d = satirlar.copy().reset_index(drop=True)
    son = d.index[-400:]
    d.loc[son[0:10], ["p10", "p90"]] = np.nan                                                 # eksik bant
    d.loc[son[10:20], "p90"] = np.nan                                                         # tek taraflı sınır
    d.loc[son[20:30], ["p10", "p90"]] = d.loc[son[20:30], ["p90", "p10"]].values               # ters sıralama
    d.loc[son[30:40], ["p10", "p90"]] = np.c_[d.loc[son[30:40], "p50"].values, d.loc[son[30:40], "p50"].values]   # sabit (sıfır genişlik)
    d.loc[son[40:50], "p90"] = 5000.0                                                         # aşırı geniş: fiziksel sınırın üstü
    d.loc[son[50:60], "p10"] = -50.0                                                          # negatif alt uç
    d.loc[son[60:70], "power_kw"] = 0.0                                                       # gerçek sıfır (gündüz, bant var)
    d.loc[son[70:80], "p50"] = np.nan                                                         # P50 eksik
    d.loc[son[80:90], "p90"] = np.inf                                                         # sonsuz
    d.loc[son[90:95], "power_kw"] = np.nan                                                    # ölçüm eksik
    d = pd.concat([d, d.iloc[:7]], ignore_index=True)                                         # yinelenen satır
    r = bl.ileri_degerlendir(d, KAP)
    v = r["veri"]
    assert v["yinelenen"] == 7 and v["eksik_bant"] == 20 and v["tek_tarafli"] == 10 and v["ters_sira"] == 10 and v["sabit_bant"] == 10
    assert v["tavan_ustu"] == 10 and v["negatif_alt"] == 10 and v["p50_eksik"] == 10 and v["sonsuz"] == 10 and v["olcum_eksik"] == 5 and v["gercek_sifir"] == 10
    assert r["ortak"]["gercek_sifir"] == 10 and r["ortak"]["dislanan"]["olcum_eksik"] == 5      # gerçek sıfır ölçüte GİRER; eksik ölçüm girmez
    for ad in ("mevcut", "aday", "aday_oransal"):
        y = r["yontemler"][ad]
        assert y["sonlu"] and y["ters_sira"] == 0 and y["negatif_alt"] == 0 and y["tavan_ustu"] == 0, (ad, y)
    assert r["yontemler"]["ham"]["ters_sira"] == 10 and r["yontemler"]["ham"]["tavan_ustu"] == 10 and r["yontemler"]["ham"]["negatif_alt"] == 10   # ham olduğu gibi ölçülür


def test_aday_uygula_her_satirda_sirali_p50_degismez(satirlar):
    d, _ = bl.hazirla(satirlar, KAP)
    d.loc[d.index[:50], ["p10", "p90"]] = d.loc[d.index[:50], ["p90", "p10"]].values           # ters
    d.loc[d.index[50:80], "p50"] = d.loc[d.index[50:80], "p90"] + 40.0                         # P50 bandın dışında
    once = d["p50"].copy()
    for skor in bl.ADAY_SKORLARI:
        a = bl.aday_ayar(d, KAP, skor=skor)
        y10, y90, _ = bl.aday_uygula(d, a, KAP)
        assert np.isfinite(y10).all() and np.isfinite(y90).all() and (y10 >= 0).all() and (y90 <= KAP + 1e-9).all() and (y10 <= y90 + 1e-9).all()
        assert (y10 <= d["p50"].clip(upper=KAP) + 1e-9).all() and (y90 >= d["p50"].clip(upper=KAP) - 1e-9).all()
    pd.testing.assert_series_equal(d["p50"], once)


def test_girdi_cercevesi_degismez_ve_cikti_belirleyici(satirlar, sonuc):
    kopya = satirlar.copy(deep=True)
    ikinci = bl.ileri_degerlendir(satirlar, KAP, kunye={"veri_turu": "sentetik"})
    pd.testing.assert_frame_equal(satirlar, kopya)                                           # P50 ve geçmiş satırlar olduğu gibi
    assert json.dumps(sonuc, sort_keys=True, default=str) == json.dumps(ikinci, sort_keys=True, default=str)
    with pytest.raises(ValueError, match="eksik kolon"):
        bl.ileri_degerlendir(satirlar.drop(columns=["ufuk_saat"]), KAP)


def test_kayitli_servis_bandi_varsa_ayrica_olculur(satirlar):
    s = satirlar.assign(p10_servis=satirlar["p10"] * 0.9, p90_servis=satirlar["p90"] * 1.1)
    r = bl.ileri_degerlendir(s, KAP)
    assert "servis_kayitli" in r["yontemler"] and r["yontemler"]["servis_kayitli"]["genislik_kw"] > r["yontemler"]["ham"]["genislik_kw"]
    assert r["yontemler"]["servis_kayitli"]["n"] == r["yontemler"]["ham"]["n"]


# ---- günlük enerji aralığı: RC8 senaryo toplamı ----------------------------------------------------------------------------------------------
def test_gunluk_enerji_araligi_senaryo_toplami_yontemi_korunur(sonuc):
    p50 = np.array([100.0, 400.0, 700.0, 800.0, 600.0, 300.0, 80.0])
    p10, p90 = p50 * 0.8, p50 * 1.2
    r = bl.gunluk_enerji_araligi(p10, p50, p90, KAP)
    sen = rm.senaryo_uret(p10, p50, p90, np.zeros(7, dtype=int), n=400, seed=0, ust_sinir=KAP)     # finansal_risk_service (T4.6 A2) ile aynı çağrı
    alt, orta, ust = np.quantile(sen.sum(axis=1), [0.10, 0.50, 0.90])
    assert (r["p10_kwh"], r["p50_kwh"], r["p90_kwh"]) == (pytest.approx(alt), pytest.approx(orta), pytest.approx(ust)) and r["yontem"] == "senaryo_toplami"
    assert abs(r["p10_kwh"] - p10.sum()) > 1.0 and abs(r["p90_kwh"] - p90.sum()) > 1.0             # saatlik kantillerin toplamı DEĞİL (senaryo toplamının kantili)
    assert r["p10_kwh"] < r["p50_kwh"] < r["p90_kwh"] and r["p90_kwh"] < p90.sum()
    assert bl.gunluk_enerji_araligi(p10, p50, p90, KAP) == r                                   # aynı tohum → aynı sonuç
    g = sonuc["gunluk_enerji"]
    assert "saatlik kantiller toplanmaz" in g["yontem"] and all(v["n_gun"] > 100 and v["picp80_pct"] is not None for v in g["yontemler"].values())
    assert len({v["n_gun"] for v in g["yontemler"].values()}) == 1
