"""P6 6.1 — çoklu santral dönem riski. KT-101…103, FD-13 sınırları ve 01_KABUL 6.1 senaryoları (tek üye, tam/negatif korelasyon, tekil ve PSD olmayan matris,
eksik üye, az geçmiş, eksik tarih, artık yıl şubatı). Saf testler DB'siz ve sabit tohumlu; `test_db_*` gerçek ürün yolunu sınar. Veriler SENTETİKTİR."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import p6_donem_riski as dr
from pvquant.ext.tahmin import portfoy_belirsizlik as pb
from pvquant.services import portfoy_program_service as pp


def _gunler(n, ilk=date(2026, 1, 5)):
    return [ilk + timedelta(days=i) for i in range(n)]


def _ar1(n, rho, sigma, tohum):
    r = np.random.default_rng(tohum); e = np.zeros(n); e[0] = r.normal(0, sigma)
    for i in range(1, n):
        e[i] = rho * e[i - 1] + r.normal(0, sigma * np.sqrt(1 - rho * rho))
    return e


# ------------------------------------------------------------------------------------------------ bloklar
def test_eksik_tarih_uzerinden_blok_kurulmaz():
    g = _gunler(10)
    s = pd.Series(np.arange(10.0), index=g).drop([g[4]])            # 5. gün yok
    b3 = dr.ardisik_bloklar(s, 3)
    assert len(b3) == 2 + 3                                           # [0..3] → 2 blok, [5..9] → 3 blok; eksik günü aşan blok yok
    assert not any(4.0 in list(b) for b in b3) and [3.0, 5.0] not in [list(b[:2]) for b in b3]
    for blok in b3:
        assert list(np.diff(blok)) == [1.0, 1.0]
    assert len(dr.ardisik_bloklar(s, 1)) == 9 and len(dr.ardisik_bloklar(s, 6)) == 0 and len(dr.ardisik_bloklar(pd.Series(dtype=float), 2)) == 0
    nanli = pd.Series([1.0, np.nan, 3.0, 4.0], index=_gunler(4))
    assert len(dr.ardisik_bloklar(nanli, 2)) == 1                    # NaN gün eksik gündür


def test_blok_uzunlugu_gerekcesi_ve_sinirlar():
    bagimsiz = dr.blok_uzunlugu(pd.Series(_ar1(120, 0.0, 100, 1), index=_gunler(120)))
    assert bagimsiz["blok"] == 1 and abs(bagimsiz["rho1"]) < 0.2 and "bağımlılık yok" in bagimsiz["gerekce"]
    kalici = dr.blok_uzunlugu(pd.Series(_ar1(120, 0.7, 100, 2), index=_gunler(120)))
    assert 2 <= kalici["blok"] <= dr.AZAMI_BLOK and kalici["rho1"] > 0.4 and "öz ilişki" in kalici["gerekce"] and "n = 120" in kalici["gerekce"]
    az = dr.blok_uzunlugu(pd.Series([1.0, 2.0, 3.0], index=_gunler(3)))
    assert az["blok"] == 1 and az["rho1"] is None and "yetersiz" in az["gerekce"]


def test_blok_bootstrap_sabit_tohum_ve_yetersiz_veride_sayi_yok():
    s = pd.Series(_ar1(90, 0.6, 100, 3), index=_gunler(90))
    a = dr.blok_bootstrap(s, 7, 3, 500, 0); b = dr.blok_bootstrap(s, 7, 3, 500, 0); c = dr.blok_bootstrap(s, 7, 3, 500, 1)
    assert a["durum"] == "ok" and a["q10_kwh"] == b["q10_kwh"] and a["q90_kwh"] == b["q90_kwh"] and a["q10_kwh"] != c["q10_kwh"]
    assert a["q10_kwh"] < a["ortanca_kwh"] < a["q90_kwh"] and a["n_blok"] == 88 and "ardışık 3 günlük" in a["yontem"]
    az = dr.blok_bootstrap(s.iloc[:8], 7, 3, 500, 0)
    assert az["durum"] == "yetersiz_veri" and az["q10_kwh"] is None and az["q90_kwh"] is None and "en az 10" in az["neden"]
    # pozitif öz ilişkide ardışık bloklar haftalık toplamın yayılımını tekil günlerden GENİŞ verir (bağımlılık korunur)
    blok = dr.blok_bootstrap(s, 7, 4, 4000, 5); tekil = dr.blok_bootstrap(s, 7, 1, 4000, 5)
    assert (blok["q90_kwh"] - blok["q10_kwh"]) > 1.15 * (tekil["q90_kwh"] - tekil["q10_kwh"])
    # blok = 1 → mevcut tekil gün yöntemiyle aynı dağılım ailesi (aynı girdi; yakın kantiller)
    eski = pb.donem_bandi(s, 7, reps=4000, seed=5)
    assert abs((tekil["q90_kwh"] - tekil["q10_kwh"]) - (eski["q90_kwh"] - eski["q10_kwh"])) < 0.08 * (eski["q90_kwh"] - eski["q10_kwh"])


def test_gercek_takvim_ayi_ve_iso_haftasi():
    assert dr.donem_araligi("ay", date(2028, 2, 10)) == (date(2028, 2, 1), date(2028, 3, 1), "2028-02")           # artık yıl şubatı 29 gün
    assert (dr.donem_araligi("ay", date(2027, 2, 10))[1] - dr.donem_araligi("ay", date(2027, 2, 10))[0]).days == 28
    assert dr.donem_araligi("ay", date(2026, 12, 31))[:2] == (date(2026, 12, 1), date(2027, 1, 1)) and dr.donem_araligi("ay", date(2027, 1, 1))[2] == "2027-01"
    assert dr.donem_araligi("hafta", date(2026, 12, 31)) == (date(2026, 12, 28), date(2027, 1, 4), "2026-W53")
    with pytest.raises(ValueError):
        dr.donem_araligi("gun", date(2026, 1, 1))


# ------------------------------------------------------------------------------------------------ geçmişten ileri sınav
def _gunluk(n, rho=0.6, tohum=7, ilk=date(2026, 1, 5)):
    g = _gunler(n, ilk); p50 = np.full(n, 10.0); e = _ar1(n, rho, 1.0, tohum)
    return pd.DataFrame({"y_mwh": p50 - e, "p50_mwh": p50}, index=g)


def test_donem_sinavi_gecmisten_ileri_eski_yeni_ayni_girdide():
    d = _gunluk(210)
    s = dr.donem_sinavi(d, "hafta", reps=400, tohum=0)
    assert s["sinav_turu"] == "donem_hafta" and s["n_donem"] >= dr.DOGRULAMA_DONEM and s["durum"] in ("dogrulandi", "dogrulanmadi")
    assert set(s["yeni"]) == {"picp80", "alt_ihlal", "ust_ihlal", "bant_genisligi_mwh", "bant_genisligi_oran", "aralik_skoru_mwh"} == set(s["eski"])
    assert abs(s["yeni"]["picp80"] + s["yeni"]["alt_ihlal"] + s["yeni"]["ust_ihlal"] - 100.0) < 0.21
    assert s["yeni"]["bant_genisligi_mwh"] > s["eski"]["bant_genisligi_mwh"]                    # bağımlı günlerde eski yöntem dar kalır
    assert s["kiyas"]["bant_genisligi_fark_mwh"] > 0 and "yan yana" in s["kiyas"]["yorum"]
    # yalnız GEÇMİŞ kullanılır: her dönemin eğitim günü, o dönemin başlangıcından önceki gün sayısıdır
    for r in s["satirlar"]:
        assert r["egitim_gun"] == (date.fromisoformat(r["bas"]) - d.index[0]).days >= dr.MIN_EGITIM_GUN and r["gun"] == 7
    # gelecekteki veriyi değiştirmek geçmiş dönemin bandını değiştirmez
    d2 = d.copy(); d2.iloc[-30:, 0] = d2.iloc[-30:, 0] * 3
    s2 = dr.donem_sinavi(d2, "hafta", reps=400, tohum=0)
    assert s["satirlar"][0]["yeni_p10_mwh"] == s2["satirlar"][0]["yeni_p10_mwh"] and s["satirlar"][3]["yeni_p90_mwh"] == s2["satirlar"][3]["yeni_p90_mwh"]
    # tekrar üretilebilir
    assert dr.donem_sinavi(d, "hafta", reps=400, tohum=0)["yeni"] == s["yeni"]


def test_donem_sinavi_az_gecmis_dogrulanmis_sayilmaz_ve_eksik_gunlu_donem_atlanir():
    kisa = dr.donem_sinavi(_gunluk(70), "hafta", reps=200)
    assert 0 < kisa["n_donem"] < dr.DOGRULAMA_DONEM and kisa["durum"] == "yetersiz_veri" and "en az 12" in kisa["neden"] and kisa["yeni"]["picp80"] is not None
    assert "kazanç iddiası olarak okunmaz" in kisa["kiyas"]["yorum"]
    cok_kisa = dr.donem_sinavi(_gunluk(20), "hafta", reps=200)
    assert cok_kisa["n_donem"] == 0 and cok_kisa["durum"] == "yetersiz_veri" and cok_kisa["yeni"] is None
    assert dr.donem_sinavi(pd.DataFrame(columns=["y_mwh", "p50_mwh"]), "ay")["durum"] == "yetersiz_veri"
    d = _gunluk(120); eksik_gun = d.index[60]
    delikli = dr.donem_sinavi(d.drop([eksik_gun]), "hafta", reps=200)
    assert any(a["neden"] == "dönemde eksik gün var" for a in delikli["atlanan"])
    assert all(not (date.fromisoformat(r["bas"]) <= eksik_gun < date.fromisoformat(r["bit"])) for r in delikli["satirlar"])
    ay = dr.donem_sinavi(_gunluk(400, ilk=date(2027, 11, 1)), "ay", reps=200)
    gunler = {r["donem"]: r["gun"] for r in ay["satirlar"]}
    assert gunler["2028-02"] == 29 and gunler["2028-01"] == 31 and gunler["2028-04"] == 30 and ay["sinav_turu"] == "donem_ay"     # 30 gün varsayılmaz
    with pytest.raises(ValueError):
        dr.donem_sinavi(d, "gun")


def test_monte_carlo_duyarliligi_raporlanir():
    s = pd.Series(_ar1(120, 0.5, 100, 4), index=_gunler(120))
    m = dr.monte_carlo_duyarliligi(s, 7, 3, reps=2000)
    assert m["durum"] == "ok" and [x["reps"] for x in m["satirlar"]] == [500, 2000] and all(x["tohum_sayisi"] == 5 for x in m["satirlar"])
    assert m["satirlar"][1]["yayilim_bant_orani_pct"] < 15 and m["satirlar"][1]["q10_yayilim_kwh"] >= 0
    assert dr.monte_carlo_duyarliligi(s.iloc[:5], 7, 3)["durum"] == "yetersiz_veri"


# ------------------------------------------------------------------------------------------------ üç sonuç ve korelasyon
def _uyeler(n=120, rho_capraz=0.0, tohum=11, adlar=("A", "B")):
    r = np.random.default_rng(tohum); ortak = r.normal(0, 100, n)
    veri = {}
    for i, ad in enumerate(adlar):
        ozel = r.normal(0, 100, n)
        veri[ad] = np.sqrt(abs(rho_capraz)) * ortak * (1 if rho_capraz >= 0 or i % 2 == 0 else -1) + np.sqrt(1 - abs(rho_capraz)) * ozel
    return pd.DataFrame(veri, index=_gunler(n))


def test_kt103_uc_sonuc_ayri_ve_urun_yontemi_diye_adlandirilir():
    u = dr.uc_sonuc(_uyeler(rho_capraz=0.5), 7, blok=1, reps=3000, tohum=0)
    s = u["sonuclar"]
    assert set(s) == {"tahmini", "tam_bagimli", "bagimsiz"} and all(x["durum"] == "ok" for x in s.values())
    gen = {k: v["q90_kwh"] - v["q10_kwh"] for k, v in s.items()}
    assert gen["bagimsiz"] < gen["tahmini"] < gen["tam_bagimli"]                       # üç sonuç gerçekten farklı
    assert u["yontem_etiketi"] == "Ürün yöntemi (mevzuat kuralı değildir)" and "mevzuat kuralı" not in s["tahmini"]["ad"]
    assert u["kapsam"] == {"hesaba_giren": 2, "eksik": 0, "eksik_uyeler": [], "tam": True}
    assert dr.uc_sonuc(_uyeler(rho_capraz=0.5), 7, blok=1, reps=3000, tohum=0)["sonuclar"]["tahmini"]["q10_kwh"] == s["tahmini"]["q10_kwh"]


def test_tek_uye_tam_korelasyon_negatif_korelasyon():
    tek = dr.uc_sonuc(_uyeler(adlar=("A",)), 7, blok=1, reps=2000, tohum=0)["sonuclar"]
    assert tek["tahmini"]["q10_kwh"] == tek["tam_bagimli"]["q10_kwh"] and tek["tahmini"]["q90_kwh"] == tek["tam_bagimli"]["q90_kwh"]      # tek üyede üç sonuç çakışır
    assert dr.korelasyon_ozeti(_uyeler(adlar=("A",)))["durum"] == "tek_uye"
    tam = _uyeler(adlar=("A",)); tam["B"] = tam["A"] * 2.0                              # tam bağımlı (ρ = 1): matris tekil
    k = dr.korelasyon_ozeti(tam)
    assert k["durum"] == "ok" and k["rho"]["A"]["B"] == 1.0 and k["tekil"] is True and "tekil" in k["neden"]
    st = dr.uc_sonuc(tam, 7, blok=1, reps=4000, tohum=0)["sonuclar"]
    assert abs((st["tahmini"]["q90_kwh"] - st["tahmini"]["q10_kwh"]) / (st["tam_bagimli"]["q90_kwh"] - st["tam_bagimli"]["q10_kwh"]) - 1) < 0.05
    neg = _uyeler(rho_capraz=-0.8)
    kn = dr.korelasyon_ozeti(neg)
    assert kn["rho"]["A"]["B"] < -0.5 and kn["psd_izdusum"] is False
    sn = dr.uc_sonuc(neg, 7, blok=1, reps=4000, tohum=0)["sonuclar"]
    assert (sn["tahmini"]["q90_kwh"] - sn["tahmini"]["q10_kwh"]) < (sn["bagimsiz"]["q90_kwh"] - sn["bagimsiz"]["q10_kwh"])               # negatif bağımlılık bandı daraltır


def test_psd_olmayan_matris_duzenlemesi_gorunur():
    from pvquant.ext.platform import portfoy_senaryo as ps
    R = np.array([[1.0, 0.9, -0.9], [0.9, 1.0, 0.9], [-0.9, 0.9, 1.0]])               # geçerli bir korelasyon matrisi değil
    assert np.linalg.eigvalsh(R).min() < 0
    Rm, meta = ps.rho_hazirla(pd.DataFrame(R, index=list("ABC"), columns=list("ABC")), list("ABC"))
    assert meta["psd_izdusum"] is True and np.linalg.eigvalsh(Rm).min() > -1e-9 and np.allclose(np.diag(Rm), 1.0)
    sabit = _uyeler(); sabit["B"] = 5.0                                                 # sabit üye: ilişki tanımsız → görünür
    assert dr.korelasyon_ozeti(sabit)["sabit_uyeler"] == ["B"]


def test_eksik_uye_ve_az_gecmis_tam_portfoy_gibi_sunulmaz():
    u = dr.uc_sonuc(_uyeler(), 7, blok=1, reps=500, eksik_uyeler=["C"])
    assert u["kapsam"] == {"hesaba_giren": 2, "eksik": 1, "eksik_uyeler": ["C"], "tam": False}
    az = _uyeler(n=10)
    k = dr.korelasyon_ozeti(az)
    assert k["durum"] == "yetersiz_veri" and k["rho"] is None and "en az 14" in k["neden"] and "Tahmini bağımlılık sonucu verilmez" in k["neden"]
    sa = dr.uc_sonuc(az, 7, blok=1, reps=500)["sonuclar"]
    assert sa["tahmini"]["durum"] == "ok" or sa["tahmini"]["q10_kwh"] is None                # blok yeterliyse sayı var; servis korelasyon yetersizse gizler
    kisa = dr.uc_sonuc(_uyeler(n=6), 7, blok=1, reps=500)["sonuclar"]
    assert all(x["durum"] == "yetersiz_veri" and x["q10_kwh"] is None for x in kisa.values())
    bos = dr.uc_sonuc(pd.DataFrame(), 7)
    assert bos["kapsam"]["tam"] is False and all(x["q10_kwh"] is None for x in bos["sonuclar"].values())
    # ortak gün: bir üyenin eksik günü toplamdan düşer (0 sayılmaz)
    delik = _uyeler(); delik.iloc[5, 1] = np.nan
    assert dr.korelasyon_ozeti(delik)["n_ortak_gun"] == 119


def test_bant_merkez_yoksa_deger_yok_sifir_yazilmaz():
    s = {"q10_kwh": -2000.0, "q90_kwh": 3000.0}
    assert dr.bant(100.0, s) == {"p50_mwh": 100.0, "p10_mwh": 97.0, "p90_mwh": 102.0, "bant_mwh": 5.0}
    assert dr.bant(None, s) == {"p50_mwh": None, "p10_mwh": None, "p90_mwh": None, "bant_mwh": None}
    assert dr.bant(100.0, {"q10_kwh": None, "q90_kwh": None})["p10_mwh"] is None
    assert dr.bant(1.0, {"q10_kwh": -500.0, "q90_kwh": 5000.0})["p10_mwh"] == 0.0


# ------------------------------------------------------------------------------------------------ FD-13 (mevcut kapı; değişmedi) sınırları
def _m(picp, gun):
    return {"picp80": picp, "n_gun": gun}


@pytest.mark.parametrize("picp_s, gun_s, picp_g, gun_g, acik", [
    (80.0, 30, 80.0, 30, True), (80.0, 29, 80.0, 30, False), (80.0, 30, 80.0, 29, False),            # 29/30 gün
    (69.9, 30, 80.0, 30, False), (70.0, 30, 80.0, 30, True), (90.0, 30, 90.0, 30, True), (90.1, 30, 80.0, 30, False),
    (80.0, 30, 69.9, 30, False), (80.0, 30, 90.1, 30, False), (80.0, 30, None, 30, False),
])
def test_fd13_sinirlari(picp_s, gun_s, picp_g, gun_g, acik):
    k = pp.kapi("gun_oncesi", 1, _m(picp_s, gun_s), "gun_oncesi", 1, _m(picp_g, gun_g))
    assert k["acik"] is acik and (k["neden"] is None) is acik and k["esik"] == {"min_gun": 30, "picp_aralik": [70.0, 90.0]}


def test_fd13_uyusmayan_ufuk_eksik_kural_ve_santral_esiginin_tasinmadigi():
    iyi = _m(80.0, 45)
    assert pp.kapi("gun_oncesi", 2, iyi, "gun_oncesi", 1, iyi)["acik"] is False                       # ufuk uyuşmuyor
    assert pp.kapi("gun_oncesi", 1, iyi, "son", 1, iyi)["acik"] is False                              # kural uyuşmuyor
    assert pp.kapi("gun_oncesi", 1, None, None, None, None)["acik"] is False                          # sınav yok
    assert pp.kapi("gun_oncesi", 1, _m(72.0, 30), "gun_oncesi", 1, _m(88.0, 30))["acik"] is True      # %75–85 santral eşiği buraya taşınmadı
    assert pb.PICP_ARALIK == (70.0, 90.0) and dr.PICP_ARALIK == pb.PICP_ARALIK


# ------------------------------------------------------------------------------------------------ DB: gerçek ürün yolu
BUGUN = date(2026, 12, 14)          # pazartesi


@pytest.fixture(scope="module")
def portfoy():
    from tests import p6_ortak as o
    from pvquant.db import sistem_baglami
    from pvquant.services import portfoy_varlik_service as pv
    o.sema_kur()
    with sistem_baglami() as s:
        k = o.kurulus_kur(s, "Örnek Toplayıcı", {"admin1": "admin", "admin2": "admin", "viewer": "viewer"})
        dis = o.kurulus_kur(s, "İlgisiz Kuruluş", {"admin": "admin"})
        k["plant"] = {}
        for i, (ad, kap) in enumerate((("GES A", 1000.0), ("GES B", 800.0), ("GES C", 600.0))):
            pid = o.santral_kur(s, k["tid"], ad, kap); k["plant"][ad] = pid
            if ad != "GES C":                                                           # C'nin verisi yok: eksik üye
                o.veri_yaz(s, k["tid"], pid, kap, date(2026, 8, 3), date(2026, 12, 22), olcum_son_haric=BUGUN, tohum=20 + i, carpan=1.0 + 0.03 * i)
    a1 = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    k["tam"] = pv.portfoy_ekle(k["tid"], "İki üyeli", "toplayici", "2026-01-01", aktor=a1)
    k["eksikli"] = pv.portfoy_ekle(k["tid"], "Üç üyeli", "ozel", "2026-01-01", aktor=a1)
    k["bos"] = pv.portfoy_ekle(k["tid"], "Boş", "ozel", "2026-01-01", aktor=a1)
    for ad in ("GES A", "GES B"):
        pv.uyelik_ekle(k["tid"], k["tam"], k["plant"][ad], "2026-08-01", aktor=a1, neden="sentetik test", dogrulama="belgeli", belge_adi="b.pdf", bugun=BUGUN)
    for ad in ("GES A", "GES B", "GES C"):
        pv.uyelik_ekle(k["tid"], k["eksikli"], k["plant"][ad], "2026-08-01", aktor=a1, bugun=BUGUN)
    yield k, dis
    o.temizle([k["tid"], dis["tid"]])


def test_db_donem_riski_hafta_uc_sonuc_sinav_ve_kayit(portfoy):
    from pvquant.services import p6_onbellek
    from pvquant.services import p6_risk_service as rs
    k, _ = portfoy
    p6_onbellek.temizle()
    akt = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    o = rs.donem_riski(k["tid"], akt, k["tam"], "hafta", bugun=BUGUN)
    assert o["durum"] == "ok" and o["donem"] == {"kod": "2026-W52", "bas": "2026-12-21", "bit": "2026-12-28", "gun": 7, "saat_dilimi": "Europe/Istanbul"}
    assert o["kapsam"]["uye"] == 2 and o["kapsam"]["tam"] is True and o["kapsam"]["ortak_gun"] > 100 and o["yontem_etiketi"].startswith("Ürün yöntemi")
    s = o["sonuclar"]
    assert all(s[x]["durum"] == "ok" and s[x]["artik_q10_mwh"] is not None for x in ("tahmini", "tam_bagimli", "bagimsiz"))
    assert s["bagimsiz"]["artik_q90_mwh"] - s["bagimsiz"]["artik_q10_mwh"] <= s["tam_bagimli"]["artik_q90_mwh"] - s["tam_bagimli"]["artik_q10_mwh"]
    # merkez beklenti: dönemin yalnız ilk günü (21 Aralık) için tahmin var → toplanmaz, bant uçları boş kalır (0 yazılmaz)
    assert o["merkez"]["p50_mwh"] is None and o["merkez"]["tahminli_gun"] == 1 and s["tahmini"]["p10_mwh"] is None and s["tahmini"]["p50_mwh"] is None
    assert o["sinav"]["sinav_turu"] == "donem_hafta" and o["sinav"]["n_donem"] >= 12 and o["sinav"]["eski"] is not None and o["sinav"]["durum"] in ("dogrulandi", "dogrulanmadi")
    assert o["monte_carlo"]["durum"] == "ok" and o["blok"]["kullanilan"] >= 1 and o["blok"]["gerekce"]
    assert o["tl_senaryo"]["acik"] is False and "kapsama sınavı yok" in o["tl_senaryo"]["neden"] and o["gerceklesen"]["y_mwh"] > 0       # geçmiş gerçekleşen gizlenmez
    assert o["k1"] is None and len(o["kural_dilimleri"]) == 1 and o["kural_dilimleri"][0]["belirsiz_2027"] is False
    assert {x["tur"] for x in o["uye_kaynaklari"]} == {"yerel"} and o["onbellek"] == "iska" and o["meta"]["kayit_id"]
    # aynı istek: önbellekten, yeni kayıt açmadan; sonuç aynı
    o2 = rs.donem_riski(k["tid"], akt, k["tam"], "hafta", bugun=BUGUN)
    assert o2["onbellek"] == "isabet" and o2["sonuclar"] == o["sonuclar"] and len(rs.kayitlar(k["tid"], k["tam"])) == 1
    # farklı tohum ayrı sonuç; önbelleksiz yeniden üretim aynı sayıları verir
    o3 = rs.donem_riski(k["tid"], akt, k["tam"], "hafta", bugun=BUGUN, onbellek=False, kaydet=False)
    assert o3["sonuclar"] == o["sonuclar"] and o3["sinav"]["yeni"] == o["sinav"]["yeni"]
    assert rs.donem_riski(k["tid"], akt, k["tam"], "hafta", bugun=BUGUN, tohum=3, kaydet=False)["sonuclar"]["tahmini"] != o["sonuclar"]["tahmini"]
    csv = rs.csv_yaz(o)
    assert "sonuc,tahmini,ok,,,," in csv and csv.count("\nsinav,") == o["sinav"]["n_donem"] and "Ürün yöntemi" in csv.splitlines()[0]


def test_db_donem_riski_ay_k1_ve_kural_dilimleri(portfoy):
    """KT-101/102: Aralık–Ocak geçişinde kural teslim gününe göre; 2027 dönemi «kurum teyidi bekliyor» etiketi taşır; TL üretilmez."""
    from pvquant.services import p6_risk_service as rs
    k, _ = portfoy
    akt = {"sub": k["kullanici"]["viewer"], "role": "viewer"}
    ocak = rs.donem_riski(k["tid"], akt, k["tam"], "ay", bugun=BUGUN, kaydet=False)
    assert ocak["donem"]["kod"] == "2027-01" and ocak["donem"]["gun"] == 31
    assert ocak["k1"]["etiket"] == "Ön hesap — kurum teyidi bekliyor" and ocak["k1"]["kesin_kullanim"] is False and ocak["k1"]["donem"] == {"bas": "2027-01-01", "bit": "2027-01-31"}
    assert all(d["belirsiz_2027"] for d in ocak["kural_dilimleri"]) and ocak["tl_senaryo"]["acik"] is False
    hafta53 = rs.donem_riski(k["tid"], akt, k["tam"], "hafta", hedef=date(2026, 12, 31), bugun=BUGUN, kaydet=False)
    d = hafta53["kural_dilimleri"]
    assert [x["belirsiz_2027"] for x in d] == [False, True] and d[0]["bit"] == "2027-01-01" == d[1]["bas"]            # 31.12 → 2026, 01.01 → 2027 (yerel gün)
    assert hafta53["k1"]["donem"] == {"bas": "2027-01-01", "bit": "2027-01-03"}
    assert "tutar" not in str(ocak["sonuclar"]) and "_tl" not in str(ocak["sonuclar"])


def test_db_eksik_uye_bos_portfoy_ve_api(portfoy):
    from tests import p6_ortak as o
    from pvquant.services import p6_risk_service as rs
    k, dis = portfoy
    akt = {"sub": k["kullanici"]["admin1"], "role": "admin"}
    e = rs.donem_riski(k["tid"], akt, k["eksikli"], "hafta", bugun=BUGUN, kaydet=False)
    assert e["durum"] == "kismi" and e["kapsam"]["uye"] == 3 and e["kapsam"]["hesaba_giren"] == 2 and e["kapsam"]["tam"] is False
    assert e["kapsam"]["eksik_uyeler"][0]["ad"] == "GES C" and "0 sayılmadı" in e["kapsam"]["not"] and "tam portföyü göstermez" in e["kapsam"]["not"]
    bos = rs.donem_riski(k["tid"], akt, k["bos"], "hafta", bugun=BUGUN)
    assert bos["durum"] == "uye_yok" and bos["santral"] == 0 and "sonuclar" not in bos and rs.kayitlar(k["tid"], k["bos"]) == []
    app = o.uygulama()
    vi = o.Istemci(app, k["tid"], "viewer", k["kullanici"]["viewer"]); yb = o.Istemci(app, dis["tid"], "admin", dis["kullanici"]["admin"])
    r = vi.get(f"/v1/portfoyler/{k['tam']}/donem-riski?tur=hafta&bugun=2026-12-14")
    assert r.status_code == 200 and r.json()["donem"]["kod"] == "2026-W52" and r.json()["meta"]["kayit_id"] is None       # viewer kayıt açmaz
    c = vi.get(f"/v1/portfoyler/{k['tam']}/donem-riski?tur=hafta&bugun=2026-12-14&fmt=csv")
    assert c.status_code == 200 and c.headers["content-type"].startswith("text/csv") and "sonuc,tam_bagimli,ok" in c.text
    for yol, kod in ((f"/v1/portfoyler/{k['tam']}/donem-riski?tur=yil", 422), (f"/v1/portfoyler/{k['tam']}/donem-riski?hedef=dun", 422),
                     (f"/v1/portfoyler/{k['tam']}/donem-riski?fmt=pdf", 422), ("/v1/portfoyler/abc/donem-riski", 422)):
        assert vi.get(yol).status_code == kod, yol
    assert yb.get(f"/v1/portfoyler/{k['tam']}/donem-riski").status_code == 404 and yb.get(f"/v1/portfoyler/{k['tam']}/donem-riski/kayitlar").status_code == 404
    assert vi.get(f"/v1/portfoyler/{k['tam']}/donem-riski/kayitlar").json()["kayitlar"][0]["donem_kodu"] == "p6-hafta:2026-W52"
