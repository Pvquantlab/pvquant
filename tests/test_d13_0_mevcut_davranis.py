"""D13 (20.12.2026) — MEVCUT davranışın belgelenmesi (karakterizasyon). Bütün bayraklar KAPALI.

Bu dosya «olması gereken»i değil «olan»ı sabitler: bayraklar kapalıyken D13 yamaları davranışı DEĞİŞTİRMEZ ve aşağıdaki sonuçlar
bd8a37a4 tabanında da aynen geçer. İçindeki bazı testler BİLİNEN KUSURLARI belgeler (D13-01, -02, -04, -05, -06, -07, -09 ve kısmi
alıcı reddinin görünmemesi); bunlar KABUL ÖLÇÜTÜ DEĞİLDİR. Kabul ölçütleri bayrak açık davranışı sınayan test_d13_a/b/c/d/e
dosyalarındadır. Bir kusur varsayılan davranışta da düzeltilirse ilgili test burada bilinçli olarak güncellenmelidir."""
from __future__ import annotations

import datetime as dt
import email
from email import policy

import pytest

import d13_arac as a
from d13_arac import A_BOZ, A_KAP, B_BOZ, B_KAP, SahteSMTP, h, izl, z
from pvquant.services import posta_service

BAYRAKLAR = ("PVQ_IZLEME_GUNLUK_OZET", "PVQ_UYARI_IS_DUZELME_KANITI", "PVQ_UYARI_KILIT", "PVQ_UYARI_TESLIM_DURUMU", "PVQ_UYARI_KRITIK_KONU")


@pytest.fixture(autouse=True)
def _kapali(monkeypatch):
    for b in BAYRAKLAR:
        monkeypatch.delenv(b, raising=False)
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")   # yalnız «yapılandırıldı» denetimi; bağlantı kurulmaz (gonder enjekte edilir)


# ------------------------------------------------------------------ izleme hesabı (değişmedi; metin ve örneklem)
def test_m01_urunun_hesabi_ileti_metnini_birebir_uretir():
    """19 Aralık 06:45 UTC hesabı: dört uyarı, iletideki metinle aynı (yuvarlama dahil)."""
    m = {u["imza"]: u["metin"] for u in a.izleme_hesapla(z(19, 6, 45))["uyarilar"]}
    assert m[A_BOZ] == "GES A: Mod B 7 g WMAPE %77.2 − 30 g %48.1 = +29.2 pt (> 5; n7=7 12.12–18.12, n30=10 02.12–11.12)"
    assert m[B_BOZ] == "GES B: Mod B 7 g WMAPE %58.0 − 30 g %47.1 = +11.0 pt (> 5; n7=7 12.12–18.12, n30=10 02.12–11.12)"
    assert m[A_KAP] == "GES A: PICP80 7 g %87 genis (hedef 75–85; n=45 sa/7 g, ±6.0 pt)"
    assert m[B_KAP] == "GES B: PICP80 7 g %86 genis (hedef 75–85; n=58 sa/7 g, ±5.3 pt)"


def test_m02_fark_ham_degerden_hesaplanir_yuvarlanmis_degerlerin_farki_degildir():
    """%77,2 − %48,1 = 29,1 görünür; iletide +29,2 yazar: fark ham değerlerden alınıp AYRICA yuvarlanır. Tutarlılık gösterimidir."""
    s = {x["ad"]: x for x in a.izleme_hesapla(z(19, 6, 45))["santraller"]}
    assert round(s["GES A"]["wmape_7g"], 1) == 77.2 and round(s["GES A"]["wmape_30g"], 1) == 48.1 and round(s["GES A"]["bozulma_pt"], 1) == 29.2
    assert round(round(s["GES A"]["wmape_7g"], 1) - round(s["GES A"]["wmape_30g"], 1), 1) == 29.1
    assert round(s["GES B"]["bozulma_pt"], 1) == 11.0 and round(58.0 - 47.1, 1) == 10.9


def test_m03_bozulma_19_aralikta_yeni_cunku_taban_ilk_kez_10_gune_ulasti():
    """«30 g» etiketi 30 günlük PENCEREYİ anlatır; içinde aynı modda yalnız 10 geçerli gün var. 18 Aralık: n30=9 < 10 → «ölçülemedi»,
    uyarı YOK. 19 Aralık: n30=10 → uyarı ilk kez ölçülebilir. «Yeni» etiketi hatanın 19'unda başladığını göstermez."""
    r18, r19 = a.izleme_hesapla(z(18, 6, 45)), a.izleme_hesapla(z(19, 6, 45))
    s18 = {x["ad"]: x for x in r18["santraller"]}
    assert s18["GES A"]["bozulma_durum"] == "olculemedi" and s18["GES A"]["bozulma_orneklem"]["n30"] == 9
    assert not [u for u in r18["uyarilar"] if u["imza"].endswith("bozulma")]
    assert {u["imza"] for u in r19["uyarilar"] if u["imza"].endswith("bozulma")} == {A_BOZ, B_BOZ}
    assert s18["GES A"]["wmape_7g"] is not None and s18["GES A"]["wmape_7g"] > 70   # yükseklik 18'inde de vardı, yalnız kıyaslanamıyordu


def test_m04_picp_arti_eksi_binom_standart_sapmasidir_ve_ornek_sayisi_ic_banttan_gelir():
    """±6,0 = sqrt(0,8·0,2/45)·100. p=0,80 SABİT, 1 sigma. n = skill_daily.ic_bant_n toplamı: P25–P75 İÇ bandının saat sayısı
    (bagimsiz_dogrulama_service.metrikler: `ic_bant_n = len(p25/p75 dolu saatler)`); PICP80'in kendi bandı P10–P90'dır (`bant_n`)."""
    assert round((0.8 * 0.2 / 45) ** 0.5 * 100, 1) == 6.0 and round((0.8 * 0.2 / 58) ** 0.5 * 100, 1) == 5.3
    o = izl._picp_orneklemi([{"picp80": 0.9, "ic_bant_n": 20}, {"picp80": 0.8, "ic_bant_n": 25}])
    assert o == {"n_gun": 2, "n_saat": 45, "belirsizlik_pt": 6.0}
    assert izl._picp_orneklemi([{"picp80": 0.9, "ic_bant_n": None}])["n_saat"] is None   # saat bilinmiyorsa uydurulmaz
    import inspect
    from pvquant.services import bagimsiz_dogrulama_service as bd
    kaynak = inspect.getsource(bd.metrikler)
    assert 'out["bant_n"] = int(len(b))' in kaynak and 'e["p10_kw"].notna() & e["p90_kw"].notna()' in kaynak        # PICP80 bandı: P10–P90 saatleri
    assert 'out["ic_bant_n"] = int(len(ic))' in kaynak and 'e["p25_kw"].notna() & e["p75_kw"].notna()' in kaynak    # iç bant: P25–P75 saatleri
    sorgu = inspect.getsource(izl.calistir)
    assert "picp50, ic_bant_n FROM skill_daily" in sorgu and " bant_n" not in sorgu   # izleme hesabı İÇ bant sayısını okur; P10–P90 sayısını (bant_n) okumaz


def test_m05_picp80_gunluk_oranlarin_agirliksiz_ortalamasidir():
    """2 saatlik gün ile 10 saatlik gün aynı ağırlığı alır: saat ağırlıklı kapsama 10/12=%83 (hedefte), ürün %75 hesaplar."""
    s = [{"plant_id": a.A_ID, "date": dt.date(2026, 12, 17), "mode": "B", "mape": 10.0, "picp80": 0.5, "picp50": None, "ic_bant_n": 2},
         {"plant_id": a.A_ID, "date": dt.date(2026, 12, 18), "mode": "B", "mape": 10.0, "picp80": 1.0, "picp50": None, "ic_bant_n": 10}]
    r = a.izleme_hesapla(z(19, 6, 45), skill=s, santraller=[a.SANTRALLER[0]])
    assert r["santraller"][0]["picp80_7g"] == 0.75


# ------------------------------------------------------------------ 6 saat kuralı (D13-01, D13-02)
def test_m06_olay_bazli_6_saat_kurali_ayni_hesaptan_yedi_eposta_uretir_besi_gozlendi():
    """19 Aralık gözleminin yeniden üretimi. VARSAYIM (görüntü yok): GES A kapsama için önceki hatırlatma 19.12 01:55, GES B kapsama için
    03:55 UTC. Aynı 06:45 hesabı → 7 e-posta; 5'i gözlenen saatlerle (06:55, 07:55, 09:55, 13:55, 20:55 UTC) eşleşir, 10 uyarı satırı."""
    d, k = a.Defter(), a.Kutu()
    onceki = {"durum": "uyari_gonderildi", "aktif": [A_KAP, B_KAP], "izleme_aktif": [A_KAP, B_KAP],
              "gonderim": {A_KAP: z(19, 1, 55, 0.5).isoformat(), B_KAP: z(19, 3, 55, 0.5).isoformat()},
              "ilk": {A_KAP: z(16, 6, 55).isoformat(), B_KAP: z(15, 6, 55).isoformat()}}
    d.ekle("hizmet_uyari", z(19, 5, 55), "ok", onceki)
    kayma = {6: 0.9, 7: 0.6, 9: 0.6, 12: 0.1, 13: 0.9, 19: 0.1, 20: 0.9}
    a.izleme_kos(d, z(19, 6, 45))
    a.gun_kos(d, k, 19, range(6, 24), lambda s: kayma.get(s, 0.5))
    saatler = [m["zaman"].strftime("%H:%M") for m in k.mektup]
    assert saatler == ["06:55", "07:55", "09:55", "13:55", "16:55", "20:55", "22:55"]
    gozlenen = [m for m in k.mektup if m["zaman"].strftime("%H:%M") in ("06:55", "07:55", "09:55", "13:55", "20:55")]
    assert len(gozlenen) == 5 and sum(m["metin"].count("\n- mod_c_izleme") for m in gozlenen) == 10
    assert all("2026-12-19T06:45:00+00:00" in m["metin"] for m in k.mektup)          # hepsi AYNI hesaba atıf yapar
    assert "| yeni" in k.mektup[0]["metin"] and "hatırlatma (ilk: 16.12 06:55 UTC)" in k.mektup[1]["metin"]
    assert "hatırlatma (ilk: 15.12 06:55 UTC)" in k.mektup[2]["metin"] and "hatırlatma (ilk: 19.12 06:55 UTC)" in gozlenen[3]["metin"]
    assert gozlenen[3]["metin"].count("\n- mod_c_izleme") == 3 and gozlenen[4]["metin"].count("\n- mod_c_izleme") == 3
    assert all(m["metin"].count("\n- mod_c_izleme") == 1 for m in k.mektup if m not in gozlenen)   # 16:55 ve 22:55: model öngörüsü, GÖZLENMEDİ


def test_m07_ms_duzeyinde_kayma_6_saati_7_saate_cevirir():
    """Saf karar: önceki gönderim 06:55:00.900, şimdi 12:55:00.100 → 5 sa 59 dk 59,2 sn < 6 sa → GÖNDERİLMEZ; 13:55'te gider."""
    sg = [{"imza": A_BOZ, "job": "mod_c_izleme", "tur": "izleme", "plant": "aaaaaaaa", "zaman": "x", "metin": "m"}]
    onc = {"aktif": [A_BOZ], "gonderim": {A_BOZ: z(19, 6, 55, 0.9).isoformat()}}
    assert h.karar(sg, onc, z(19, 12, 55, 0.1))["gonderilecek"] == []
    assert len(h.karar(sg, onc, z(19, 13, 55, 0.1))["gonderilecek"]) == 1
    assert len(h.karar(sg, onc, z(19, 12, 55, 0.9))["gonderilecek"]) == 1   # kayma yoksa tam 6 saatte gider


def test_m08_kaymasiz_saatte_bile_ayni_hesap_gunde_dort_kez_gider():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    a.gun_kos(d, k, 19, range(6, 24))
    a.gun_kos(d, k, 20, range(0, 6))
    assert [m["zaman"].strftime("%d %H:%M") for m in k.mektup] == ["19 06:55", "19 12:55", "19 18:55", "20 00:55"]


def test_m09_basarisiz_gonderim_basarili_isaretlenmez_sonraki_turda_yeniden_denenir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    k.mod = "red"
    r = a.tur(d, k, z(19, 6, 55))
    assert r["durum"] == "error" and d.satirlar[-1]["sonuc_json"] is None and k.mektup == []
    k.mod = "kabul"
    r = a.tur(d, k, z(19, 7, 55))
    assert r["durum"] == "uyari_gonderildi" and len(k.mektup) == 1 and k.mektup[0]["metin"].count("| yeni") == 4


# ------------------------------------------------------------------ yanlış düzelme (D13-04, D13-05) — BİLİNEN KUSUR
def test_m10_KUSUR_is_hatasi_2_saat_sonra_pencereden_cikinca_duzeldi_mektubu_gider():
    """D13-05: günde bir koşan iş 03:30'da düşerse 05:55'te pencereden çıkar ve iş HİÇ başarıyla koşmadan «düzeldi» mektubu gider.
    Düzeltme adayı: PVQ_UYARI_IS_DUZELME_KANITI (tests/test_d13_c_yanlis_duzelme.py)."""
    d, k = a.Defter(), a.Kutu()
    d.ekle("gece_skill", z(19, 3, 30), "error", None, "RuntimeError: karne yazılamadı")
    a.izleme_kos(d, z(18, 6, 45), skill=[])   # izleme bilinen ve uyarısız
    for s in (3, 4, 5):
        a.tur(d, k, z(19, s, 55))
    assert [("başarısız iş" in m["konu"], "düzeldi" in m["konu"]) for m in k.mektup] == [(True, False), (False, True)]
    assert not [r for r in d.satirlar if r["job"] == "gece_skill" and r["status"] == "ok"]   # iş hiç düzelmedi


def test_m11_KUSUR_olculemedi_durumu_duzeldi_sayilir():
    """D13-04: bozulma uyarısı açıkken ölçüt «ölçülemedi»ye dönerse imza listeden düşer ve «düzeldi» mektubu gider."""
    d, k = a.Defter(), a.Kutu()
    sk = [r for r in a.gozlem_verisi() if r["plant_id"] == a.A_ID]
    for r in sk:
        r["picp80"] = None
    a.izleme_kos(d, z(19, 6, 45), skill=sk, santraller=[a.SANTRALLER[0]])
    a.tur(d, k, z(19, 6, 55))
    assert "1 izleme uyarısı" in k.mektup[0]["konu"]
    r20 = a.izleme_kos(d, z(20, 6, 45), skill=sk, santraller=[a.SANTRALLER[0]], kosu_modu="A")   # baskın mod A: Mod A karnesi yok → ölçülemedi
    assert r20["santraller"][0]["bozulma_durum"] == "olculemedi" and r20["uyarilar"] == []
    a.tur(d, k, z(20, 6, 55))
    assert "düzeldi" in k.mektup[-1]["konu"]


@pytest.mark.parametrize("ad,santraller", [("bos_hesap", []), ("santral_listeden_eksildi", a.SANTRALLER[:1])])
def test_m12_KUSUR_bos_hesap_ve_eksilen_santral_duzeldi_sayilir(ad, santraller):
    """D13-04b: izleme koşusu HİÇ santral değerlendirmezse ya da bir santral listeden eksilirse onun uyarıları sessizce düşer;
    hepsi düşerse «düzeldi» mektubu gider."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), skill=[r for r in a.gozlem_verisi() if r["plant_id"] == a.B_ID or ad == "bos_hesap"])
    a.tur(d, k, z(19, 6, 55))
    onceki = len(d.satirlar)
    r = a.izleme_kos(d, z(20, 6, 45), santraller=santraller, skill=[])
    assert r["uyarilar"] == [] and len(d.satirlar) == onceki + 1
    a.tur(d, k, z(20, 6, 55))
    assert "düzeldi" in k.mektup[-1]["konu"]


def test_m13_izleme_kosusu_dusunce_duzeldi_denmez_ve_ariza_ayrica_bildirilir():
    """K-3 koruması (kusur değil): izleme işi hata verirse önceki uyarılar taşınır, sahte düzelme yok; arıza «başarısız iş» olarak gider."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    a.tur(d, k, z(19, 6, 55))
    d.ekle("mod_c_izleme", z(20, 6, 45), "error", None, "RuntimeError: izleme sorgusu düştü")
    r = a.tur(d, k, z(20, 6, 55))
    assert r["izleme_durumu"] == "bilinmiyor" and len(r["izleme_aktif"]) == 4
    assert "1 başarısız iş" in k.mektup[-1]["konu"] and "düzeldi" not in k.mektup[-1]["konu"]


def test_m14_kritik_uyari_ayni_yoldan_gider_konu_ayirt_etmez():
    """D13-09: kritik uyarı anlık yoldan gider (doğru); konu satırı kritik olanı dikkat uyarısından AYIRMAZ (kusur; aday: PVQ_UYARI_KRITIK_KONU)."""
    d, k = a.Defter(), a.Kutu()
    r = a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")
    assert any(u["seviye"] == "kritik" and u["imza"].endswith("c_onaysiz_servis") for u in r["uyarilar"])
    a.tur(d, k, z(19, 6, 55))
    assert "[kritik]" in k.mektup[0]["metin"] and k.mektup[0]["konu"].startswith("[PVQuant uyarı]")


# ------------------------------------------------------------------ eski `gonder` (D13-06, D13-07, kısmi ret) — yerel sahte SMTP
@pytest.fixture
def sunucu(monkeypatch):
    acik = []

    def kur(**senaryo):
        s = SahteSMTP(**senaryo)
        s.ortam(monkeypatch)
        acik.append(s)
        return s
    yield kur
    for s in acik:
        s.kapat()


def test_p01_KUSUR_eski_gonder_quit_hatasinda_kabul_edilmis_mektubu_basarisiz_sayar(sunucu):
    """D13-06: sunucu mektubu kabul etti (250) ama QUIT'e 221 dışı yanıt verdi → `gonder` False döner; çağıran bir saat sonra AYNI
    mektubu yeniden gönderir (çift teslim). Düzeltme adayı: PVQ_UYARI_TESLIM_DURUMU (kritik yol) ve özet yolundaki gonder_ayrintili."""
    s = sunucu(quit="451 kapanis hatasi")
    assert posta_service.gonder("ops@alici.ornek.invalid", "konu", "gövde") is False
    assert len(s.kabul) == 1                                                       # oysa mektup teslim alınmıştı


def test_p02_eski_gonder_message_id_basligi_yazmaz(sunucu):
    """D13-07: Message-ID yok → çift teslim sonradan kanıtlanamaz (sunucu kendi kimliğini ekleyebilir; ürün yazmaz)."""
    s = sunucu()
    assert posta_service.gonder("ops@alici.ornek.invalid", "konu", "gövde", html="<p>x</p>") is True
    m = email.message_from_bytes(s.kabul[0]["ham"], policy=policy.default)
    assert m["Message-ID"] is None and m.get_content_type() == "multipart/alternative"


def test_p02b_KUSUR_eski_gonder_kismi_alici_reddini_basari_sayar(sunucu):
    """Yeni bulgu (D13-13): iki alıcıdan biri reddedilirse `gonder` True döner; reddedilen alıcı hiçbir yerde görünmez."""
    s = sunucu(alici_red={"nobet@alici.ornek.invalid"})
    assert posta_service.gonder("ops@alici.ornek.invalid, nobet@alici.ornek.invalid", "konu", "gövde") is True
    assert s.kabul[0]["alicilar"] == ["ops@alici.ornek.invalid"]


def test_p02c_eski_gonder_belirsiz_teslimi_basarisiz_sayar_ve_yeniden_gonderir(sunucu):
    """Belirsiz teslimde eski yol False döner → sonraki turda yeniden gönderim («en az bir kez»; çift olabilir). Kritik yol için bilinçli tercih."""
    s = sunucu(govde="KOP")
    assert posta_service.gonder("ops@alici.ornek.invalid", "konu", "gövde") is False and s.belirsiz is not None
