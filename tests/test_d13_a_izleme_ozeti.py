"""D13 paket A (20.12.2026) — günlük izleme özeti (PVQ_IZLEME_GUNLUK_OZET=acik). Sentetik saat, bellek içi iş günlüğü, sahte kutu.

Kabul: yalnız mod_c_izleme kaynağındaki dikkat seviyeli bozulma / kapsama / artefakt_yasi kodları toplanır; alıcı kapsamı ve yeni başarılı
hesap başına en çok bir özet; aynı hesabın yeniden taranması ek mesaj üretmez; aynı TSİ günündeki ikinci hesap ayrıca gösterilir ve metin
kuralı doğru anlatır; sessiz günde mesaj yok; yeni / süren / düzelen / değerlendirilemeyen ayrılır; WMAPE için gerçek karşılaştırma gün
sayısı yazılır; ilk ölçülebilir gün bozulmanın başlangıcı sayılmaz; PICP80 örnek büyüklüğünün hangi banttan geldiği yazılır.
Eşik, formül ve model değişmez (hesap ürünün kendi `mod_c_izleme_service.hesapla` işleviyle yapılır)."""
from __future__ import annotations

import datetime as dt
import json
import re

import pytest

import d13_arac as a
from d13_arac import A_BOZ, A_KAP, B_BOZ, B_KAP, anlik, h, ozetler, z
from pvquant.services import izleme_ozet_service as ozs


@pytest.fixture(autouse=True)
def _acik(monkeypatch):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")   # yalnız «yapılandırıldı» denetimi; bağlantı kurulmaz (gönderim enjekte edilir)
    monkeypatch.setenv("PVQ_SMTP_FROM", "pvquant@gonderen.ornek.invalid")


def _durum(d: a.Defter, kapsam="isletme") -> dict:
    son = [r for r in d.satirlar if r["job"] == "hizmet_uyari" and r["sonuc_json"]][-1]
    return json.loads(son["sonuc_json"])["ozet"]["kapsamlar"].get(kapsam, {})


# ------------------------------------------------------------------ kabul 01–03: tek özet, yeniden tarama, ertesi gün
def test_a01_tek_hesap_dort_dikkat_uyarisi_tek_ozet_dort_satir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    a.gun_kos(d, k, 19, range(6, 24))
    assert len(k.mektup) == 1 and k.mektup[0]["tur"] == "ozet" and k.mektup[0]["zaman"] == z(19, 6, 55)
    m = k.mektup[0]
    assert m["konu"] == "[PVQuant] 2 santralde 4 izleme uyarısı (4 yeni) · 19 Aralık"
    assert m["metin"].count("[Yeni]") == 4 and "GES A" in m["metin"] and "GES B" in m["metin"]
    assert m["html"] and re.fullmatch(r"<izleme-ozet\.[0-9a-f]{24}@gonderen\.ornek\.invalid>", m["kimlik"])
    assert "OPS" not in m["konu"]   # OPS günlük raporu ayrı akıştır (ops/kontrol/rapor.sh)
    s = _durum(d)
    assert s["hesap"] == z(19, 6, 45).isoformat() and s["teslim"] == "kabul" and set(s["imzalar"]) == {A_BOZ, A_KAP, B_BOZ, B_KAP} and s["gun_sira"] == 1


def test_a02_ayni_hesap_yeniden_taraninca_ek_mesaj_yok():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    a.gun_kos(d, k, 19, range(6, 24))
    a.gun_kos(d, k, 20, range(0, 6))   # 23 saat boyunca 23 tarama, aynı hesap
    assert len(k.mektup) == 1
    son = [r for r in d.satirlar if r["job"] == "hizmet_uyari"][-1]
    assert son["status"] == "ok" and json.loads(son["sonuc_json"])["ozet_karar"] == {"isletme": "ayni_hesap"}


def test_a03_ertesi_gun_yeni_hesap_suren_uyarilar_tek_ozette_guncel_degerle():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.gun_kos(d, k, 19, range(6, 24))
    a.gun_kos(d, k, 20, range(0, 6)); a.izleme_kos(d, z(20, 6, 45)); a.gun_kos(d, k, 20, range(6, 24))
    assert len(k.mektup) == 2 and k.mektup[1]["zaman"] == z(20, 6, 55)
    m = k.mektup[1]
    assert m["konu"] == "[PVQuant] 2 santralde 4 izleme uyarısı (yeni yok) · 20 Aralık"
    assert m["metin"].count("[Devam ediyor]") == 4 and "[Yeni]" not in m["metin"] and "İlk bildirim 19 Aralık." in m["metin"]
    assert "%50,7" in m["metin"]   # karşılaştırma dönemi değeri bir gün kaydı: yeni alarm DEĞİL, aynı uyarının güncel değeri
    assert k.mektup[0]["kimlik"] != k.mektup[1]["kimlik"]


# ------------------------------------------------------------------ aynı TSİ gününde iki farklı hesap
def test_a04_ayni_tsi_gununde_iki_hesap_ayri_gosterilir_ve_metin_kurali_dogru_anlatir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.gun_kos(d, k, 19, range(6, 9))
    a.izleme_kos(d, z(19, 9, 10), skill=a.a_duzelir())          # elle yeniden koşu: aynı gün (TSİ 12.10) ikinci hesap, GES A düzeldi
    a.gun_kos(d, k, 19, range(9, 24))
    assert len(k.mektup) == 2 and [m["zaman"] for m in k.mektup] == [z(19, 6, 55), z(19, 9, 55)]     # hesap başına bir özet, toplam iki
    ilk, ikinci = k.mektup
    assert ilk["konu"].endswith("· 19 Aralık") and ikinci["konu"] == "[PVQuant] 1 santralde 2 izleme uyarısı (yeni yok) · 19 Aralık, günün 2. hesabı 12.10"
    assert "Bu, 19 Aralık günü için 2. izleme hesabıdır (12.10 TSİ)." in ikinci["metin"] and "2. izleme hesabıdır" not in ilk["metin"]
    assert ikinci["metin"].count("[Düzeldi]") == 2 and ikinci["metin"].count("[Devam ediyor]") == 2
    assert ilk["kimlik"] != ikinci["kimlik"] and _durum(d)["gun_sira"] == 2 and _durum(d)["gun"] == "2026-12-19"
    for m in k.mektup:                                              # kural metni: «günde bir» değil, «hesap başına bir»
        assert "her yeni izleme hesabı için bir kez gönderilir" in m["metin"] and "Aynı gün ikinci bir hesap yapılırsa onun özeti ayrıca gönderilir." in m["metin"]
        assert "Aynı hesap yeniden tarandığında özet yinelenmez." in m["metin"] and "günde bir kez" not in m["metin"]
    a.izleme_kos(d, z(20, 6, 45), skill=a.a_duzelir()); a.tur(d, k, z(20, 6, 55))
    assert k.mektup[-1]["konu"].endswith("· 20 Aralık") and _durum(d)["gun_sira"] == 1        # ertesi gün sayaç yeniden 1


# ------------------------------------------------------------------ iki alıcı kapsamı
def _kapsamlar():
    return [{"ad": "kurulus-1", "kime": "a@kurulus1.ornek.invalid", "secici": lambda s: s.get("ad") == "GES A"},
            {"ad": "kurulus-2", "kime": "b@kurulus2.ornek.invalid", "secici": lambda s: s.get("ad") == "GES B"}]


def test_a05_iki_alici_kapsami_ayri_ozet_ayri_durum_izinsiz_birlestirme_yok():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    a.gun_kos(d, k, 19, range(6, 24), kapsamlar=_kapsamlar())
    assert len(k.mektup) == 2 and {m["kime"] for m in k.mektup} == {"a@kurulus1.ornek.invalid", "b@kurulus2.ornek.invalid"}
    m1 = next(m for m in k.mektup if m["kime"].startswith("a@"))
    m2 = next(m for m in k.mektup if m["kime"].startswith("b@"))
    assert "GES A" in m1["metin"] and "GES B" not in m1["metin"] and "GES B" not in m1["html"]
    assert "GES B" in m2["metin"] and "GES A" not in m2["metin"] and "GES A" not in m2["html"]
    assert m1["konu"] == m2["konu"] == "[PVQuant] 1 santralde 2 izleme uyarısı (2 yeni) · 19 Aralık" and m1["kimlik"] != m2["kimlik"]
    assert set(_durum(d, "kurulus-1")["imzalar"]) == {A_BOZ, A_KAP} and set(_durum(d, "kurulus-2")["imzalar"]) == {B_BOZ, B_KAP}
    # ertesi gün: bir kapsamın teslimi reddedilirse ötekine YENİDEN gönderilmez; reddedilen kapsam sonraki turda tek başına yeniden denenir
    a.izleme_kos(d, z(20, 6, 45))
    gercek = k.gonder_ozet
    k.gonder_ozet = lambda kime, *x, **y: "red" if kime.startswith("b@") else gercek(kime, *x, **y)
    r = a.tur(d, k, z(20, 6, 55), kapsamlar=_kapsamlar())
    assert r["ozet_karar"] == {"kurulus-1": "gonderildi", "kurulus-2": "gonderilemedi_yeniden_denenecek"} and len(k.mektup) == 3
    k.gonder_ozet = gercek
    a.gun_kos(d, k, 20, range(7, 24), kapsamlar=_kapsamlar())
    assert [m["kime"][0] for m in k.mektup] == ["a", "b", "a", "b"] and k.mektup[3]["zaman"] == z(20, 7, 55)
    assert k.mektup[3]["metin"].count("[Devam ediyor]") == 2 and "GES A" not in k.mektup[3]["metin"]


def test_a05b_kapsam_disi_santralin_uyarisi_kaybolmaz_anlik_yoldan_gider():
    """Hiçbir kapsama düşmeyen santralin dikkat uyarısı özetle BASTIRILMAZ: eski anlık yoldan (işletme alıcısına) gider."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    a.tur(d, k, z(19, 6, 55), kapsamlar=_kapsamlar()[:1])           # yalnız GES A bir kapsamda
    assert len(ozetler(k)) == 1 and "GES B" not in ozetler(k)[0]["metin"]
    assert len(anlik(k)) == 1 and anlik(k)[0]["metin"].count("\n- mod_c_izleme | santral bbbbbbbb") == 2 and "aaaaaaaa" not in anlik(k)[0]["metin"]


def test_a05c_kapsama_gore_ayir_yardimcisi():
    ham = a.izleme_hesapla(z(19, 6, 45))
    parca = ozs.kapsama_gore_ayir(ham, lambda s: {"GES A": "kurulus-1", "GES B": "kurulus-2"}[s["ad"]])
    assert set(parca) == {"kurulus-1", "kurulus-2"}
    assert [s["ad"] for s in parca["kurulus-1"]["santraller"]] == ["GES A"] and {u["imza"] for u in parca["kurulus-1"]["uyarilar"]} == {A_BOZ, A_KAP}
    assert ozs.kapsama_gore_ayir(ham, lambda s: None) == {}       # kapsamı bilinmeyen santral hiçbir özete girmez
    assert ozs.mesaj_kimligi("kurulus-1", "h") != ozs.mesaj_kimligi("kurulus-2", "h") and "kurulus" not in ozs.mesaj_kimligi("kurulus-1", "h")


# ------------------------------------------------------------------ sessiz gün, kısmi düzelme, tümü düzeldi
def test_a06_sessiz_gunlerde_mesaj_yok():
    d, k = a.Defter(), a.Kutu()
    for g in (19, 20, 21):
        a.izleme_kos(d, z(g, 6, 45), skill=a.hepsi_duzelir())
        a.gun_kos(d, k, g, range(0, 24))
    assert k.mektup == []
    son = [r for r in d.satirlar if r["job"] == "hizmet_uyari"][-1]
    assert son["status"] == "ok" and json.loads(son["sonuc_json"])["ozet_karar"] == {"isletme": "ayni_hesap"}
    assert _durum(d)["teslim"] == "gerekmedi"


def test_a07_biri_duzeldi_biri_suruyor_ayri_durum_toplu_duzeldi_yok():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    r = a.izleme_kos(d, z(20, 6, 45), skill=a.a_duzelir())
    assert {u["imza"] for u in r["uyarilar"]} == {B_BOZ, B_KAP}
    a.gun_kos(d, k, 20, range(6, 24))
    assert len(k.mektup) == 2 and not [m for m in k.mektup if "düzeldi —" in m["konu"]]
    t = k.mektup[1]["metin"]
    assert t.count("[Düzeldi]") == 2 and t.count("[Devam ediyor]") == 2
    assert k.mektup[1]["konu"] == "[PVQuant] 1 santralde 2 izleme uyarısı (yeni yok) · 20 Aralık"
    a_blok = t.split("GES A")[1].split("GES B")[0]
    assert "[Düzeldi]" in a_blok and "[Devam" not in a_blok
    assert "[Düzeldi] Tahmin hatası: Uyarı sınırının altına döndü." in t and "[Düzeldi] Tahmin aralığı kapsaması: Hedef aralığa döndü: %80 (hedef %75–85)." in t


def test_a08_tamami_duzeldi_tek_duzelme_mektubu_cift_mesaj_yok():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    assert a.izleme_kos(d, z(20, 6, 45), skill=a.hepsi_duzelir())["uyarilar"] == []
    a.gun_kos(d, k, 20, range(6, 24)); a.gun_kos(d, k, 21, range(0, 6))   # düzelmeden sonra 23 tarama
    assert len(k.mektup) == 2 and k.mektup[1]["tur"] == "anlik" and k.mektup[1]["konu"] == "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"


# ------------------------------------------------------------------ metin: WMAPE dönemi, ilk ölçülebilir gün, PICP80 örneklemi
def test_a09_wmape_gercek_karsilastirma_gun_sayisi_ve_ilk_olculebilir_gun_baslangic_sayilmaz():
    d, k = a.Defter(), a.Kutu()
    r18 = a.izleme_kos(d, z(18, 6, 45))                              # 18 Aralık: karşılaştırma dönemi 9 gün → «ölçülemedi», bozulma uyarısı yok
    assert {s["ad"]: s["bozulma_durum"] for s in r18["santraller"]} == {"GES A": "olculemedi", "GES B": "olculemedi"}
    a.tur(d, k, z(18, 6, 55))
    assert k.mektup[0]["metin"].count("[Yeni]") == 2 and "Tahmin hatası" not in k.mektup[0]["metin"]      # yalnız iki kapsama uyarısı
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    m = k.mektup[1]["metin"]
    assert "[Yeni] Tahmin hatası: Son 7 günde %77,2. Karşılaştırma döneminde %48,1, fark +29,2 puan." in m
    assert "Ölçüt Mod B WMAPE, günlük değerlerin ortalaması. Son dönem 12–18 Aralık, 7 geçerli gün. Karşılaştırma dönemi 2–11 Aralık, 10 geçerli gün." in m
    assert m.count("Karşılaştırma bu hesapta ilk kez yapılabildi; önceki hesapta yeterli geçerli gün yoktu. Bu tarih hatanın başladığı gün değildir.") == 2
    assert "30 g" not in m and "30 gün" not in m                     # yanıltıcı «30 g» etiketi yok: gerçek dönem ve gün sayısı yazılır
    assert m.count("[Devam ediyor] Tahmin aralığı kapsaması") == 2 and k.mektup[1]["konu"] == "[PVQuant] 2 santralde 4 izleme uyarısı (2 yeni) · 19 Aralık"
    # önceki ölçüm durumu BİLİNMİYORSA (ilk özet) cümle yine başlangıç iddia etmez
    d2, k2 = a.Defter(), a.Kutu()
    a.izleme_kos(d2, z(19, 6, 45)); a.tur(d2, k2, z(19, 6, 55))
    assert k2.mektup[0]["metin"].count("Bu ilk bildirimdir; hatanın bu tarihte başladığını göstermez.") == 2
    # önceki hesapta ölçüt sınırın altındaysa bu da açıkça yazılır
    d3, k3 = a.Defter(), a.Kutu()
    a.izleme_kos(d3, z(19, 6, 45), skill=a.a_duzelir()); a.tur(d3, k3, z(19, 6, 55))      # GES A normal, GES B bozulma
    a.izleme_kos(d3, z(20, 6, 45)); a.tur(d3, k3, z(20, 6, 55))                           # GES A şimdi bozuldu
    assert "[Yeni] Tahmin hatası" in k3.mektup[1]["metin"] and "Önceki hesapta ölçüt sınırın altındaydı." in k3.mektup[1]["metin"]


def test_a10_picp80_orneklem_buyuklugunun_hangi_banttan_geldigi_yazilir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    m = k.mektup[0]["metin"]
    assert "[Yeni] Tahmin aralığı kapsaması: Oran %87, hedef %75–85. Aralık gereğinden geniş." in m and "Oran %86, hedef %75–85." in m
    assert "Ölçüt PICP80: ölçümlerin P10–P90 tahmin aralığı içinde kalan payı, günlük oranların ortalaması. Doğruluk ölçüsü değildir." in m
    assert "Örneklem 45 saat, 7 gün; örneklem belirsizliği yaklaşık ±6,0 puan. Saat sayısı iç bant (P25–P75) kaydından alınır; P10–P90 aralığının kendi saat sayısı farklı olabilir." in m
    assert "Örneklem 58 saat, 7 gün; örneklem belirsizliği yaklaşık ±5,3 puan." in m


def test_a11_ust_bolum_sirasi():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    t = k.mektup[0]["metin"].splitlines()
    assert t[0] == "2 santralde 4 izleme uyarısı" and t[2] == "Durum: 4 yeni." and t[4] == "Ne kontrol edilmeli"
    assert t[5] == "Önce GES A santralinde 12–18 Aralık ölçüm eksiklerini ve saatlik tahmin farklarını inceleyin. Ardından GES B santralini kontrol edin."


def test_a12_utc_gece_yarisi_tsi_gun_siniri():
    """Hesap 19 Aralık 21:30 UTC = 20 Aralık 00:30 TSİ → özet tarihi 20 Aralık; teknik notta UTC tarihi 19 Aralık kalır."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 21, 30)); a.tur(d, k, z(19, 21, 55))
    m = k.mektup[0]
    assert m["konu"].endswith("· 20 Aralık") and "İzleme hesabı 20 Aralık 2026, 00.30 TSİ." in m["metin"]
    assert "Teknik not: hesap zamanı 2026-12-19 21:30 UTC." in m["metin"] and _durum(d)["gun"] == "2026-12-20"
    d, k = a.Defter(), a.Kutu()                                      # yıl sınırı
    sk = a.skill_satirlari(a.A_ID, lambda g: 48.0 if g.day <= 20 else 80.0, lambda g: 0.8, lambda g: 6, bas=dt.date(2026, 12, 5), bit=dt.date(2026, 12, 31))
    a.izleme_kos(d, z(31, 22, 0), skill=sk, santraller=[a.SANTRALLER[0]]); a.tur(d, k, z(31, 22, 55))
    assert k.mektup[0]["konu"].endswith("· 1 Ocak") and "1 Ocak 2027, 01.00 TSİ" in k.mektup[0]["metin"]
    # UTC'de iki ayrı gün ama TSİ'de AYNI gün olan iki hesap «günün 2. hesabı» sayılır
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 21, 30)); a.tur(d, k, z(19, 21, 55))      # TSİ 20 Aralık 00.30
    a.izleme_kos(d, z(20, 6, 45)); a.tur(d, k, z(20, 6, 55))        # TSİ 20 Aralık 09.45
    assert k.mektup[1]["konu"].endswith("· 20 Aralık, günün 2. hesabı 09.45")


# ------------------------------------------------------------------ özet sınıfı: kapalı liste, yalnız mod_c_izleme, yalnız dikkat
@pytest.mark.parametrize("u,beklenen", [
    ({"imza": "mod_c_izleme|aaaaaaaa|bozulma", "seviye": "dikkat", "job": "mod_c_izleme"}, True),
    ({"imza": "mod_c_izleme|aaaaaaaa|kapsama", "seviye": "dikkat"}, True),
    ({"imza": "mod_c_izleme|aaaaaaaa|artefakt_yasi", "seviye": "dikkat"}, True),
    ({"imza": "mod_c_izleme|aaaaaaaa|bozulma", "seviye": "kritik"}, False),            # seviye yükseldi → anlık yol
    ({"imza": "mod_c_izleme|aaaaaaaa|bozulma", "seviye": "uyari"}, False),             # bilinmeyen seviye → anlık yol
    ({"imza": "mod_c_izleme|aaaaaaaa|bozulma"}, False),
    ({"imza": "mod_c_izleme|aaaaaaaa|c_onaysiz_servis", "seviye": "kritik"}, False),
    ({"imza": "mod_c_izleme|aaaaaaaa|devre_kesici", "seviye": "dikkat"}, False),       # devre kesici → anlık yol
    ({"imza": "mod_c_izleme|aaaaaaaa|hata_golge_tahmin", "seviye": "dikkat"}, False),  # iş hatası → anlık yol
    ({"imza": "mod_c_izleme|aaaaaaaa|yeni_bir_kod", "seviye": "dikkat"}, False),       # bilinmeyen kod → anlık yol
    ({"imza": "baska_is|aaaaaaaa|bozulma", "seviye": "dikkat"}, False),                # başka kaynak
    ({"imza": "mod_c_izleme|aaaaaaaa|bozulma", "seviye": "dikkat", "job": "baska_is"}, False),
    ({"imza": "mod_c_izleme|-|bozulma", "seviye": "dikkat"}, False),                   # santralsiz satır (işin kendi hata satırı biçimi)
    ({"imza": "bozulma", "seviye": "dikkat"}, False), ("metin", False), (None, False),
])
def test_a13_ozet_sinifi_kapali_liste(u, beklenen):
    assert ozs.ozet_sinifi_mi(u) is beklenen


# ------------------------------------------------------------------ içerik güvenliği ve biçim (kabul 14)
UZUN = "Karapınar-Ereğli Organize Sanayi Bölgesi 4. Etap Çatı ve Arazi Tipi Güneş Enerjisi Santrali (Lisanssız) — Blok_C/Trafo#12 <b>&\"'"


def _eposta(ad_a=None, mape_carpan=1.0):
    sant = [dict(s) for s in a.SANTRALLER]
    if ad_a:
        sant[0]["name"] = ad_a
    sk = a.gozlem_verisi()
    for r in sk:
        r["mape"] *= mape_carpan
    ham = a.izleme_hesapla(z(19, 6, 45), skill=sk, santraller=sant)
    return ozs.eposta(ozs.ozet_karar(ham, None)), ham


def test_a14_uzun_ad_ozel_karakter_guvenli_ve_tam():
    e, _ = _eposta(UZUN + "<script>alert(1)</script><img src=x onerror=1>")
    assert "<script" not in e["html"] and "<img" not in e["html"] and "&lt;script&gt;" in e["html"] and "onerror=1&gt;" in e["html"]
    assert UZUN in e["metin"]                                                  # düz metinde ad kesilmeden, olduğu gibi
    assert "aaaaaaaa" not in e["metin"] and "aaaaaaaa" not in e["html"]        # santral iç kimliği ana metne taşınmaz
    assert "2026-12-19T06:45" not in e["metin"]                               # uzun zaman damgası yok; UTC yalnız teknik notta
    assert e["metin"].index("09.45 TSİ") < e["metin"].index("Teknik not") < e["metin"].index("06:45 UTC")


def test_a15_buyuk_deger_ve_eksik_alan_uydurulmaz():
    e, _ = _eposta(mape_carpan=180.0)
    assert "Son 7 günde %13903,2." in e["metin"] and "fark +5252,4 puan." in e["metin"]
    ham = a.izleme_hesapla(z(19, 6, 45))
    for s in ham["santraller"]:
        s["wmape_7g"] = None; s["picp80_orneklem"] = {"n_gun": 7, "n_saat": None, "belirsizlik_pt": None}
    t = ozs.eposta(ozs.ozet_karar(ham, None))["metin"]
    assert "sayısal değer bu kayıtta yok" in t and "saat sayısı kayıtlı değil" in t and "None" not in t and not re.search(r"\bnan\b", t.lower())


def test_a16_html_kurallari_harici_kaynak_yok_satir_ici_css():
    html = _eposta(UZUN)[0]["html"]
    alt = html.lower()
    for yasak in ("<script", "<img", "<link", "<style", "<iframe", "http://", "https://", "url(", "@import", "onclick", "onload", "javascript:", "<a ", "src="):
        assert yasak not in alt, yasak
    assert '<html lang="tr">' in html and 'charset="UTF-8"' in html and "width=device-width" in html
    assert "max-width:620px" in html and "table-layout:fixed" in html and "overflow-wrap:anywhere" in html and "width:100%" in html
    assert not re.search(r"(?<![-\w])width:\s*(\d{3,})px", re.sub(r"max-width:\d+px", "", html))   # 375 px'i aşan sabit genişlik yok
    yazi = re.sub(r"<[^>]+>", " ", html)
    for kelime in ("Yeni", "Tahmin hatası", "İnceleme gerekiyor", "Ne kontrol edilmeli"):          # renk olmadan anlaşılabilirlik
        assert kelime in yazi
    assert "font-weight:700" not in html and "font-weight:bold" not in html
    metin_yazi = " ".join(_eposta(UZUN)[0]["metin"].split())
    for satir in ("Son 7 günde %77,2.", "Oran %87, hedef %75–85.", "İzleme hesabı 19 Aralık 2026, 09.45 TSİ."):
        assert satir in metin_yazi and satir in " ".join(_html_coz(yazi).split())                    # düz metin ile HTML aynı bilgiyi taşır


def _html_coz(s: str) -> str:
    import html
    return html.unescape(s)


def test_a17_renk_kontrasti_wcag_aa():
    def parlaklik(hx):
        r, g, b = [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4   # noqa: E731
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def oran(x, y):
        p, q = sorted((parlaklik(x), parlaklik(y)), reverse=True)
        return (p + 0.05) / (q + 0.05)
    ciftler = list(ozs._ROZET.values()) + [(ozs._KART, ozs._METIN), (ozs._KART, ozs._IKINCIL), (ozs._KART, ozs._SOLUK), (ozs._YUZEY, ozs._METIN), (ozs._YUZEY, ozs._SOLUK)]
    sonuc = {c: round(oran(*c), 2) for c in ciftler}
    assert all(v >= 4.5 for v in sonuc.values()), sonuc


# ------------------------------------------------------------------ teslim: red, belirsiz, kısmi (özet yolu)
def test_a18_kesin_red_basarili_isaretlenmez_sonraki_turda_yeniden_denenir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    k.mod = "red"
    r = a.tur(d, k, z(19, 6, 55))
    assert r["durum"] == "error" and d.satirlar[-1]["sonuc_json"] is None and k.mektup == []      # başarılı işaretlenmedi, iş 'error' (görünür)
    assert a.tur(d, k, z(19, 7, 55))["durum"] == "error"
    k.mod = "kabul"
    r = a.tur(d, k, z(19, 8, 55))
    assert r["durum"] == "ozet_gonderildi" and r["ozet"]["kapsamlar"]["isletme"]["teslim"] == "kabul" and len(k.mektup) == 1
    assert k.mektup[0]["metin"].count("[Yeni]") == 4                                               # yeniden denemede içerik aynı (yeni/devam kayması yok)


def test_a19_belirsiz_teslim_ayri_kayit_yeniden_gonderim_yok_basarili_gosterilmez():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    k.mod = "belirsiz"
    r = a.tur(d, k, z(19, 6, 55))
    s = r["ozet"]["kapsamlar"]["isletme"]
    assert r["durum"] == "ozet_teslim_belirsiz" and s["teslim"] == "belirsiz" and s["mesaj_kimligi"].startswith("<izleme-ozet.")
    assert r["ozet_gonderilen"] == 0 and r["ozet_karar"] == {"isletme": "teslim_belirsiz"}        # «gönderildi» DENMEZ
    k.mod = "kabul"
    a.gun_kos(d, k, 19, range(7, 24))
    assert len(k.mektup) == 1                                                                     # yeniden gönderilmedi (çift riski yok)
    a.izleme_kos(d, z(20, 6, 45)); a.tur(d, k, z(20, 6, 55))
    assert "Önceki özetin teslimi doğrulanamadı; bu özet güncel durumu tam olarak içerir." in k.mektup[-1]["metin"]
    assert k.mektup[-1]["metin"].count("[Devam ediyor]") == 4


def test_a20_kismi_alici_reddi_gorunur_yeniden_gonderim_yok():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    k.simdi = z(19, 6, 55)
    r = h.calistir(z(19, 6, 55), gonder=k.gonder, kime=a.KIME, baglam=d.baglam,
                   gonder_ozet=lambda *x: (k.gonder_ozet(*x), {"durum": "kismi", "asama": "kabul", "neden": "", "alici": 2, "reddedilen": 1})[1])
    d.ekle("hizmet_uyari", z(19, 6, 55), "ok", r)
    s = r["ozet"]["kapsamlar"]["isletme"]
    assert r["durum"] == "ozet_kismi_teslim" and s["teslim"] == "kismi" and s["reddedilen_alici"] == 1 and r["ozet_karar"] == {"isletme": "kismi_teslim"}
    a.gun_kos(d, k, 19, range(7, 24))
    assert len(k.mektup) == 1                                                                     # kabul eden alıcıya ikinci kez gitmez
    a.izleme_kos(d, z(20, 6, 45)); a.tur(d, k, z(20, 6, 55))
    assert "Önceki özet alıcıların bir kısmına ulaşmadı" in k.mektup[-1]["metin"]


# ------------------------------------------------------------------ yeniden başlatma, geçiş ve geri dönüş
def test_a21_yeniden_baslatma_kalici_durumdan_devam_eder():
    """Durum jobs_log.sonuc_json'dadır (süreç belleğinde değil): worker yeniden başlasa da aynı hesap için ikinci özet gitmez."""
    import importlib
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    importlib.reload(ozs); importlib.reload(a.h)   # süreç yeniden başladı: modül durumu sıfır
    k2 = a.Kutu()                                  # yeni süreç, aynı iş günlüğü
    a.gun_kos(d, k2, 19, range(7, 24))
    assert len(k.mektup) == 1 and k2.mektup == []


def test_a22_bayrak_ilk_acildiginda_eski_aktif_uyarilar_suren_sayilir_yeni_degil(monkeypatch):
    d, k = a.Defter(), a.Kutu()
    monkeypatch.delenv("PVQ_IZLEME_GUNLUK_OZET")
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    assert len(anlik(k)) == 1
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    k.mod = "red"                                                    # geçiş turunda ilk özet reddedilse bile «devam» bilgisi kaybolmaz
    a.tur(d, k, z(19, 7, 55))
    k.mod = "kabul"
    a.gun_kos(d, k, 19, range(8, 24))
    assert len(k.mektup) == 2 and k.mektup[1]["metin"].count("[Devam ediyor]") == 4   # geçişte TEK özet (durum kuruldu), sonra sessiz
    assert k.mektup[1]["metin"].count("İlk bildirim 19 Aralık.") == 4                   # ilk bildirim zamanı eski kayıttan taşındı
    a.izleme_kos(d, z(20, 6, 45)); a.gun_kos(d, k, 20, range(0, 24))
    assert len(k.mektup) == 3 and k.mektup[2]["metin"].count("[Devam ediyor]") == 4


def test_a23_geri_donus_bayrak_kapaninca_eski_davranis(monkeypatch):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    monkeypatch.delenv("PVQ_IZLEME_GUNLUK_OZET")
    r = a.tur(d, k, z(19, 7, 55))
    assert k.mektup[-1]["tur"] == "anlik" and k.mektup[-1]["metin"].count("| yeni") == 4   # eski yol: dört uyarı anlık, «yeni» etiketiyle
    assert "ozet" not in r and "ozet_karar" not in r                                        # kapalıyken sonuçta özet alanı YOK
    a.gun_kos(d, k, 19, range(8, 14))
    assert [m["zaman"].strftime("%H:%M") for m in anlik(k)] == ["07:55", "13:55"]


@pytest.mark.parametrize("deger", [None, "", "kapali", "0", "hayir", "ACIK ", "acik"])
def test_a24_bayrak_varsayilan_kapali(monkeypatch, deger):
    if deger is None:
        monkeypatch.delenv("PVQ_IZLEME_GUNLUK_OZET")
    else:
        monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", deger)
    assert h.ozet_etkin() is (deger is not None and deger.strip().lower() == "acik")
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    r = a.tur(d, k, z(19, 6, 55))
    if not h.ozet_etkin():
        assert set(r) == {"durum", "aktif", "izleme_aktif", "gonderim", "ilk", "gonderilen", "sinyal", "izleme_durumu"} and k.mektup[0]["tur"] == "anlik"


def test_a25_bayrak_compose_dosyasinda_worker_ortamina_geciriliyor():
    """Bayrak .env'e yazılsa bile compose dosyasında worker ortamına geçirilmezse konteynere ULAŞMAZ."""
    from pathlib import Path
    compose = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text()
    worker = compose.split("\n  worker:")[1].split("\n  api:")[0]
    assert "PVQ_IZLEME_GUNLUK_OZET: ${PVQ_IZLEME_GUNLUK_OZET:-}" in worker
