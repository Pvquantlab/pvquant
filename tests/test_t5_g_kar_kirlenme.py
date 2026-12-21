"""T5-G — kar ve kirlenme: mevcut Kimber / HSU / NREL uygulamalarının aynı saatlerde senaryo kıyası. Çarpan bir kez uygulanır; eksik girdi
«temiz panel» sayılmaz; gözlem yetersizse sonuç belirsizdir; hiçbir model etkinleştirilmez."""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pandas as pd
import pytest

from pvquant.services.degerlendirme import kar_kirlenme as kk
from pvquant.services.degerlendirme import sentetik as sn


@pytest.fixture(scope="module")
def veri():
    return sn.kar_kirlenme_girdileri()


@pytest.fixture(scope="module")
def kiyas(veri):
    return kk.senaryo_kiyasi(veri["meteo"], veri["spec"], veri["olcum_kw"], kapasite_kwp=1000.0, kunye={"veri_turu": "sentetik"})


def _degis(md, **kw):
    return dataclasses.replace(md, **kw)


# ---- dört senaryo aynı saatlerde; kayıp çarpanı iki kez uygulanmaz -------------------------------------------------------------------
def test_dort_senaryo_ayni_saatlerde_ve_kayiplar_toplanir(kiyas):
    s = kiyas["senaryolar"]
    assert list(s) == ["kapali", "yalniz_kar", "yalniz_kirlenme", "birlikte"] and all(v["durum"] == "olculdu" for v in s.values())
    assert len({v["n_gunduz"] for v in s.values()}) == 1 and len({v["olcum"]["n"] for v in s.values()}) == 1          # aynı saat kümesi
    assert s["kapali"]["kwh_fark"] == 0.0 and s["yalniz_kar"]["kwh_fark"] < 0 and s["yalniz_kirlenme"]["kwh_fark"] < 0
    assert s["birlikte"]["kwh_fark"] < min(s["yalniz_kar"]["kwh_fark"], s["yalniz_kirlenme"]["kwh_fark"])
    assert s["birlikte"]["kwh_fark"] > s["yalniz_kar"]["kwh_fark"] + s["yalniz_kirlenme"]["kwh_fark"] - 1e-6            # çarpımsal: toplamdan AZ kayıp (çift sayım yok)
    assert kiyas["kalibrasyon"].startswith("sabit") and kiyas["birimler"]["fark"] == "senaryo − kapalı referans"


def test_carpan_tek_uygulanir_bagimsiz_hesapla_ayni(kiyas):
    k = kiyas["cift_carpan_kontrolu"]
    assert k["tek_uygulama"] is True and k["kirlenme_bagimsiz_hesapla"] < 1e-9 and k["kar_bagimsiz_hesapla"] < 1e-9 and k["birlikte_esittir_kar_carpi_kirlenme"] < 1e-9
    assert kiyas["senaryolar"]["yalniz_kirlenme"]["en_dusuk_carpan"] >= 0.7                                             # Kimber tabanı


def test_gercek_kayipli_santralde_birlikte_senaryo_olcume_en_yakin_ve_sapma_azalir(kiyas):
    s = kiyas["senaryolar"]
    w = {a: v["olcum"]["wmape_pct"] for a, v in s.items()}
    assert w["birlikte"] < w["yalniz_kar"] < w["kapali"] and w["birlikte"] < w["yalniz_kirlenme"] < w["kapali"] and w["birlikte"] < 3.0
    assert s["kapali"]["olcum"]["sapma_pct"] > 8.0 and abs(s["birlikte"]["olcum"]["sapma_pct"]) < 1.0                  # sapma = tahmin − gerçekleşen
    assert s["birlikte"]["wmape_fark_pt"] == pytest.approx(w["birlikte"] - w["kapali"]) and s["birlikte"]["mevsimsel_bozulma"] == []
    assert set(s["birlikte"]["ay"]) == {"2026-01", "2026-02", "2026-03"}
    assert sum(v["kwh"] for v in s["birlikte"]["ay"].values()) == pytest.approx(s["birlikte"]["kwh"])


def test_temiz_santralde_model_acmak_ayrilmis_olcumde_kotulestirir_ve_bozulma_gorunur():
    v = sn.kar_kirlenme_girdileri(gercek=("none", "none"))
    r = kk.senaryo_kiyasi(v["meteo"], v["spec"], v["olcum_kw"], kapasite_kwp=1000.0)["senaryolar"]
    assert r["kapali"]["olcum"]["wmape_pct"] < 3.0 and r["birlikte"]["wmape_fark_pt"] > 5.0 and r["yalniz_kirlenme"]["wmape_fark_pt"] > 0
    assert r["birlikte"]["mevsimsel_bozulma"] and all(b["wmape_fark_pt"] > 0 for b in r["birlikte"]["mevsimsel_bozulma"])
    assert r["birlikte"]["olcum"]["sapma_pct"] < -5.0                                                                  # eksik tahmin: yön etiketli


# ---- olay testleri: kar yok, birikme ve erime, kuru dönem, temizlik, gece, sınır ------------------------------------------------------
def test_kar_yok_ise_kar_senaryosu_referansla_ayni_ve_bu_olculmus_sifirdir():
    v = sn.kar_kirlenme_girdileri(kar_olaylari=())
    r = kk.senaryo_kiyasi(v["meteo"], v["spec"], kapasite_kwp=1000.0)
    assert r["girdi"]["kar"]["durum"] == "gecerli" and r["girdi"]["kar"]["kar_gunu"] == 0
    assert r["senaryolar"]["yalniz_kar"]["durum"] == "olculdu" and r["senaryolar"]["yalniz_kar"]["kwh_fark"] == 0.0     # gerçek sıfır: girdi VAR, kar yok
    assert r["cift_carpan_kontrolu"]["kar_bagimsiz_hesapla"] == 0.0


def test_kar_birikmesi_ve_erime(veri):
    md, spec = veri["meteo"], veri["spec"]
    kapali = sn.model_ciktisi(md, spec)["p_ac_kw"]
    karli = sn.model_ciktisi(md, dataclasses.replace(spec, kar_model="nrel"))["p_ac_kw"]
    ix = md.ghi.index
    olay_gunu = (ix >= ix[5 * 24 + 20]) & (ix < ix[7 * 24])                                # 5. gün 20:00 kar → ertesi gün
    sonra = (ix >= ix[10 * 24]) & (ix < ix[30 * 24])
    assert kapali[olay_gunu].sum() > 100 and karli[olay_gunu].sum() < 0.5 * kapali[olay_gunu].sum()      # birikme: üretim düşer
    assert np.allclose(karli[sonra], kapali[sonra])                                                      # erime: örtü kalkınca referansa döner
    assert (karli <= kapali + 1e-9).all()                                                                # kar üretimi artırmaz


def test_kuru_donemde_kirlenme_birikir_yagis_temizler_ve_taban_sinirlar(veri):
    md, spec = veri["meteo"], dataclasses.replace(veri["spec"], kar_model="none")
    kapali = sn.model_ciktisi(md, spec)
    kirli = sn.model_ciktisi(md, dataclasses.replace(spec, soiling_model="kimber"))
    oran = (kirli["poa_global"] / kapali["poa_global"]).where(kapali["poa_global"] > 1).dropna()
    gun = oran.resample("D").mean().dropna()
    assert gun.iloc[1] > gun.iloc[10] > gun.iloc[24] and gun.iloc[24] == pytest.approx(1 - 0.004 * 25, abs=0.006)        # kuru dönem: günde %0,4 birikir
    assert gun.loc["2026-02-01"] > 0.99                                                                                 # 31 Ocak yağışı (12 mm) temizledi
    assert gun.loc["2026-02-26"] < 0.92                                                                                 # 2 mm'lik yağış (eşik 6 mm) TEMİZLEMEDİ
    t = kk.girdi_denetimi(md, spec)["kirlenme"]["takvim"]
    assert t["temizleyen_yagis_gunu"] == 1 and t["temizleyen_gunler"] == ["2026-01-31"] and t["en_uzun_kuru_donem_gun"] == 33 and "elle" in t["elle_temizlik"]
    hizli = kk.senaryo_kiyasi(md, dataclasses.replace(spec, soiling_gunluk_kayip=0.01, soiling_temizleme_mm=1000.0), kapasite_kwp=1000.0)   # hiç temizlenmez
    s = hizli["senaryolar"]["yalniz_kirlenme"]
    assert s["en_dusuk_carpan"] == pytest.approx(0.7) and s["tabana_dayanan_saat"] > 100                                # tavan %30: çarpan 0,70'in altına inmez


def test_gece_saatleri_sifir_ve_olcume_girmez(kiyas, veri):
    assert kiyas["saat"]["gece_cikti_sifir"] is True and kiyas["saat"]["gunduz"] + kiyas["saat"]["gece"] == kiyas["saat"]["toplam"] == 60 * 24
    assert kiyas["senaryolar"]["birlikte"]["olcum"]["n"] == kiyas["saat"]["gunduz"]                                     # gerçek sıfırlı gündüz saatleri DAHİL, gece hariç
    assert int((veri["olcum_kw"] == 0).sum()) > kiyas["saat"]["gece"] - 5


# ---- eksik / hatalı girdi: «temiz panel» diye yorumlanmaz ----------------------------------------------------------------------------
def test_girdi_yoksa_senaryo_belirsiz_ve_fark_bos_kalir(veri):
    md = _degis(veri["meteo"], precipitation=None, snowfall=None)
    r = kk.senaryo_kiyasi(md, veri["spec"], veri["olcum_kw"], kapasite_kwp=1000.0)
    for ad in ("yalniz_kar", "yalniz_kirlenme", "birlikte"):
        s = r["senaryolar"][ad]
        assert s["durum"] == "belirsiz" and s["kwh_fark"] is None and s["kwh"] is None and s["wmape_fark_pt"] is None and "temiz panel" in s["not_"]
    assert r["senaryolar"]["kapali"]["durum"] == "olculdu" and r["cift_carpan_kontrolu"]["tek_uygulama"] is None        # ölçülemeyen kontrol «geçti» sayılmaz
    assert r["girdi"]["kirlenme"]["durum"] == "girdi_yok" and r["girdi"]["kar"]["durum"] == "girdi_yok"


def test_kapsama_yetersizse_eksik_saat_kuru_ya_da_karsiz_sayilmaz(veri):
    md = veri["meteo"]
    yagis = md.precipitation.copy(); yagis.iloc[100:400] = np.nan                         # %21 eksik
    kar = md.snowfall.copy(); kar.iloc[::3] = np.nan                                      # %33 eksik
    r = kk.senaryo_kiyasi(_degis(md, precipitation=yagis, snowfall=kar), veri["spec"], veri["olcum_kw"], kapasite_kwp=1000.0)
    assert r["girdi"]["kirlenme"]["durum"] == "kapsama_yetersiz" and r["girdi"]["kirlenme"]["yagis"]["eksik_saat"] == 300
    assert r["girdi"]["kar"]["durum"] == "kapsama_yetersiz" and "sayılamaz" in r["girdi"]["kar"]["neden"]
    assert all(r["senaryolar"][a]["durum"] == "belirsiz" and r["senaryolar"][a]["kwh_fark"] is None for a in ("yalniz_kar", "yalniz_kirlenme", "birlikte"))
    az = md.precipitation.copy(); az.iloc[:50] = np.nan                                   # %3,5 eksik: kapsama yeterli → ölçülür
    r2 = kk.senaryo_kiyasi(_degis(md, precipitation=az), veri["spec"], kapasite_kwp=1000.0)
    assert r2["girdi"]["kirlenme"]["durum"] == "gecerli" and r2["senaryolar"]["yalniz_kirlenme"]["durum"] == "olculdu"


def test_birim_ve_parametre_denetimi(veri):
    md, spec = veri["meteo"], veri["spec"]
    g = kk.girdi_denetimi(_degis(md, precipitation=md.precipitation / 1000.0), spec)      # metre girilmiş
    assert g["kirlenme"]["durum"] == "birim_supheli" and "metre" in g["kirlenme"]["neden"]
    g = kk.girdi_denetimi(_degis(md, snowfall=md.snowfall * 100.0), spec)                 # mm girilmiş (200–300 «cm/sa»)
    assert g["kar"]["durum"] == "birim_supheli"
    g = kk.girdi_denetimi(_degis(md, precipitation=-md.precipitation), spec)
    assert g["kirlenme"]["durum"] == "gecersiz" and "negatif" in g["kirlenme"]["neden"]
    g = kk.girdi_denetimi(_degis(md, temp_air=md.temp_air + 273.15), spec)                # Kelvin
    assert g["kar"]["durum"] == "birim_supheli" and "sıcaklık" in g["kar"]["neden"]
    g = kk.girdi_denetimi(md, dataclasses.replace(spec, soiling_gunluk_kayip=0.2))
    assert g["kirlenme"]["durum"] == "gecersiz" and "günlük kayıp" in g["kirlenme"]["neden"]
    g = kk.girdi_denetimi(md, dataclasses.replace(spec, tilt=0.0))
    assert g["kar"]["durum"] == "gecerli" and "kayma olmaz" in g["kar"]["uyari"]
    g = kk.girdi_denetimi(md, dataclasses.replace(spec, tilt=120.0))
    assert g["kar"]["durum"] == "gecersiz"
    assert kk.girdi_denetimi(md, spec)["kar"]["sicaklik"]["durum"] == "gecerli"            # eksi sıcaklık geçerlidir


def test_gozlem_yetersizse_sonuc_belirsiz():
    v = sn.kar_kirlenme_girdileri(gun=6, kar_olaylari=(), yagis_olaylari=())
    r = kk.senaryo_kiyasi(v["meteo"], v["spec"], v["olcum_kw"], kapasite_kwp=1000.0)
    assert r["saat"]["gunduz"] < 72 and all(s["durum"] == "belirsiz" and "gözlem yetersiz" in s["neden"] for s in r["senaryolar"].values())
    v2 = sn.kar_kirlenme_girdileri()
    seyrek = v2["olcum_kw"].copy(); seyrek.iloc[48:] = np.nan                              # hava tam, ölçüm yalnız iki gün
    r2 = kk.senaryo_kiyasi(v2["meteo"], v2["spec"], seyrek, kapasite_kwp=1000.0)
    assert r2["senaryolar"]["birlikte"]["durum"] == "belirsiz" and r2["senaryolar"]["birlikte"]["wmape_fark_pt"] is None
    assert r2["senaryolar"]["birlikte"]["kwh_fark"] is not None                            # model farkı ölçülür; ölçüm kıyası ölçülmez


# ---- HSU (parçacık): yalnız deneyde, bir kez, gerçek zincirle -------------------------------------------------------------------------
def test_hsu_parcacik_olcumuyle_olculur_ve_urune_bagli_degildir(veri):
    ix = veri["meteo"].ghi.index
    pm25, pm10 = pd.Series(25.0, index=ix), pd.Series(60.0, index=ix)
    r = kk.senaryo_kiyasi(veri["meteo"], veri["spec"], kapasite_kwp=1000.0, pm2_5=pm25, pm10=pm10)
    h = r["senaryolar"]["hsu_kirlenme"]
    assert r["girdi"]["hsu"]["durum"] == "gecerli" and h["durum"] == "olculdu" and h["kwh_fark"] < 0 and 0.9 < h["ortalama_carpan"] < 1.0 and h["urun_baglantisi"] == "yok"
    ters = kk.senaryo_kiyasi(veri["meteo"], veri["spec"], kapasite_kwp=1000.0, pm2_5=pm10, pm10=pm25)
    assert ters["girdi"]["hsu"]["durum"] == "gecersiz" and ters["senaryolar"]["hsu_kirlenme"]["durum"] == "belirsiz" and ters["senaryolar"]["hsu_kirlenme"]["kwh_fark"] is None
    mg = kk.girdi_denetimi(veri["meteo"], veri["spec"], pm2_5=pm25 * 1000, pm10=pm10 * 1000)   # µg yerine ng/pg karışıklığı
    assert mg["hsu"]["durum"] == "birim_supheli"
    assert "hsu_kirlenme" not in kk.senaryo_kiyasi(veri["meteo"], veri["spec"], kapasite_kwp=1000.0)["senaryolar"]


# ---- ayrı deney: yalnız eğitim döneminde yeniden uyarlama -------------------------------------------------------------------------------
def test_yeniden_uyarlama_verim_kirlenme_kaybini_telafi_eder_kar_kaybini_etmez(veri):
    d = kk.yeniden_uyarlama_deneyi(veri["meteo"], veri["spec"], veri["olcum_kw"], kapasite_kwp=1000.0)
    s = d["senaryolar"]
    assert d["dilimler"]["egitim"]["bit"] == d["dilimler"]["sinama"]["bas"] and d["eta_kelepce"] == [0.70, 0.99]
    assert s["yalniz_kirlenme"]["eta_bos"] > s["kapali"]["eta_bos"] * 1.03 and s["yalniz_kirlenme"]["telafi_orani"] > 0.5      # η kaybı üstlenmişti
    assert s["yalniz_kar"]["eta_bos"] == pytest.approx(s["kapali"]["eta_bos"]) and s["yalniz_kar"]["telafi_orani"] == pytest.approx(0.0)
    assert s["yalniz_kar"]["egitim_model_kaybi_pct"] > 1.0                               # kar kaybı var ama tam örtülü saat uyarlamaya girmiyor
    assert all(v["durum"] == "olculdu" and v["sinira_dayandi"] is False for v in s.values())
    assert s["birlikte"]["ayrilmis_veride"] == "iyilesti" and s["birlikte"]["sinama_wmape_fark_pt"] < -3.0
    assert s["birlikte"]["sinama"]["yeniden_uyarlanmis"]["n"] == s["kapali"]["sinama"]["yeniden_uyarlanmis"]["n"] >= 72


def test_yeniden_uyarlama_temiz_santralde_kotulesir_ve_sinira_dayanma_gorunur():
    v = sn.kar_kirlenme_girdileri(gercek=("none", "none"), eta_bos=0.97)
    hizli = dataclasses.replace(v["spec"], soiling_gunluk_kayip=0.01)
    d = kk.yeniden_uyarlama_deneyi(v["meteo"], hizli, v["olcum_kw"], kapasite_kwp=1000.0)
    k = d["senaryolar"]["yalniz_kirlenme"]
    assert k["sinira_dayandi"] is True and k["eta_bos"] == pytest.approx(0.99) and k["telafi_orani"] < 0.5              # η tavana dayandı: kaybı telafi EDEMEDİ
    assert k["ayrilmis_veride"] == "kotulesti" and k["sinama_wmape_fark_pt"] > 0
    assert d["senaryolar"]["kapali"]["sinira_dayandi"] is False


def test_yeniden_uyarlama_eksik_girdide_belirsiz(veri):
    d = kk.yeniden_uyarlama_deneyi(_degis(veri["meteo"], snowfall=None), veri["spec"], veri["olcum_kw"], kapasite_kwp=1000.0)
    assert d["senaryolar"]["yalniz_kar"]["durum"] == "belirsiz" and d["senaryolar"]["birlikte"]["durum"] == "belirsiz"
    assert d["senaryolar"]["yalniz_kirlenme"]["durum"] == "olculdu" and "eta_bos" not in d["senaryolar"]["yalniz_kar"]


# ---- aktivasyon kapalı; çıktı belirleyici ---------------------------------------------------------------------------------------------
def test_santral_ayari_degismez_ve_cikti_belirleyici(veri, kiyas):
    assert veri["spec"].soiling_model == "none" and veri["spec"].kar_model == "none"                                    # deney künyeyi değiştirmedi
    assert "kapalı" in kiyas["aktivasyon"] and "öneri" in kiyas["aktivasyon"]
    ikinci = kk.senaryo_kiyasi(veri["meteo"], veri["spec"], veri["olcum_kw"], kapasite_kwp=1000.0, kunye={"veri_turu": "sentetik"})
    assert json.dumps(kiyas, sort_keys=True, default=str) == json.dumps(ikinci, sort_keys=True, default=str)


# ---- ürün düzeltmesi (ext.tahmin.kirlenme.soiling_hsu): tabanda her çağrı TypeError veriyordu; parçacık birimi dönüştürülmüyordu --------
def test_urun_soiling_hsu_calisir_ve_parcacik_birimi_ug_m3():
    """RC8 tabanında: `pvlib.soiling.hsu(... depo_velocity=...)` → TypeError (pvlib anahtarı `depo_veloc`). Ayrıca pvlib g/m³ bekler; yordamın
    sözleşmesi µg/m³ — dönüştürülmezse oran ilk saatte modelin tabanına (~0,656) iner. Kanıt: kanit/G/once_rc8_soiling_hsu.json."""
    from pvquant.ext.tahmin import kirlenme as kr
    ix = pd.date_range("2026-06-01", periods=24 * 30, freq="h", tz="UTC")
    kuru = pd.Series(0.0, index=ix)
    oran = kr.soiling_hsu(kuru, pd.Series(25.0, index=ix), pd.Series(60.0, index=ix), 25.0)
    assert oran.index.equals(ix) and oran.iloc[0] > 0.999 and oran.is_monotonic_decreasing                    # kuru dönemde birikir
    assert 0.95 < oran.iloc[-1] < 0.985                                                                       # 30 kuru gün, orta düzey toz: ~%3 kayıp (taban değil)
    yagisli = kuru.copy(); yagisli.iloc[24 * 20] = 5.0
    temiz = kr.soiling_hsu(yagisli, pd.Series(25.0, index=ix), pd.Series(60.0, index=ix), 25.0)
    assert temiz.iloc[24 * 20 + 1] > 0.999 and temiz.iloc[24 * 20 - 1] < 0.985                                 # eşik üstü yağış temizler
    tozlu = kr.soiling_hsu(kuru, pd.Series(250.0, index=ix), pd.Series(600.0, index=ix), 25.0)
    assert tozlu.iloc[-1] < oran.iloc[-1] and tozlu.min() >= 0.656                                            # on kat toz → daha çok kayıp; model tabanı
    dik = kr.soiling_hsu(kuru, pd.Series(25.0, index=ix), pd.Series(60.0, index=ix), 60.0)
    assert dik.iloc[-1] > oran.iloc[-1]                                                                       # dik panelde birikim az (cos eğim)
    ozel = kr.soiling_hsu(kuru, pd.Series(25.0, index=ix), pd.Series(60.0, index=ix), 25.0, depo_hizi_pm2_5=0.0, depo_hizi_pm10=0.0)
    assert (ozel == 1.0).all()                                                                                # çökelme hızı parametresi modele ulaşıyor
