"""D13 paket E (20.12.2026) — kritik bildirim güvenilirliği: günlük özet AÇIKKEN anlık yolun korunması.

Kabul: yeni kritik olaylar, bilinmeyen uyarılar, iş hataları ve devre kesici mevcut anlık yolu (ilk turda gönderim, 6 saatte bir hatırlatma)
korur; önceki dikkat imzası kritik seviyeye yükselirse eski özet listesi onu SUSTURMAZ; özet hesabı, şablonu ya da teslimi kritik yolu
ENGELLEMEZ. Kritik yolun yeniden deneme kuralı bu dosyada DEĞİŞMEZ (değiştiren aday ayrı yamada ve kapalı: test_d13_e_kritik_aday.py)."""
from __future__ import annotations

import json

import pytest

import d13_arac as a
from d13_arac import A_BOZ, A_KAP, B_BOZ, B_KAP, anlik, h, ozetler, z
from pvquant.services import izleme_ozet_service as ozs

A_KRITIK = "mod_c_izleme|aaaaaaaa|c_onaysiz_servis"


@pytest.fixture(autouse=True)
def _acik(monkeypatch):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")


def _ham_ekle(d, simdi, degistir):
    ham = a.izleme_hesapla(simdi)
    degistir(ham)
    d.ekle("mod_c_izleme", simdi, "ok", ham)
    return ham


def test_k01_kritik_olay_ve_is_hatasi_ozeti_beklemez_hatirlatma_kurali_degismez():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    d.ekle("golge_tahmin", z(19, 10, 20), "error", None, "TimeoutError: gefs", plant_id=a.A_ID)   # bağımsız sistem arızası, gün ortası
    a.tur(d, k, z(19, 10, 55))
    assert len(anlik(k)) == 1 and "1 başarısız iş" in anlik(k)[0]["konu"] and anlik(k)[0]["zaman"] == z(19, 10, 55)
    # kritik izleme uyarısı (Mod C onaysız servis): özetle AYNI turda ama AYRI ve ÖNCE giden mektup
    d2, k2 = a.Defter(), a.Kutu()
    a.izleme_kos(d2, z(19, 6, 45), kosu_modu="C"); a.tur(d2, k2, z(19, 6, 55))
    assert [m["tur"] for m in k2.mektup] == ["anlik", "ozet"]
    assert "[kritik]" in anlik(k2)[0]["metin"] and "bozulma" not in anlik(k2)[0]["metin"] and anlik(k2)[0]["metin"].count("\n- mod_c_izleme") == 2
    assert "onay kaydı" not in ozetler(k2)[0]["metin"]                                            # kritik satır özete karışmaz
    a.gun_kos(d2, k2, 19, range(7, 14))                                                           # kritik hatırlatma eski 6 saat kuralıyla sürer
    assert [m["zaman"].strftime("%H:%M") for m in anlik(k2)] == ["06:55", "12:55"] and len(ozetler(k2)) == 1


def test_k02_ayni_gun_ikinci_hesapta_dogan_kritik_aninda_gider():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    a.izleme_kos(d, z(19, 9, 10), kosu_modu="C")   # elle yeniden koşu: aynı gün ikinci hesap, kritik eklendi
    a.tur(d, k, z(19, 9, 55))
    assert len(anlik(k)) == 1 and "[kritik]" in anlik(k)[0]["metin"] and anlik(k)[0]["zaman"] == z(19, 9, 55)


def test_k03_kritik_seviyeye_yukselen_onceki_dikkat_imzasi_susturulmaz():
    """19 Aralık: GES A kapsama uyarısı DİKKAT seviyesinde özette. 20 Aralık: AYNI imza KRİTİK seviyede gelir. Eski özet listesi onu
    bastırmaz: anlık mektup ilk turda gider, 6 saatte bir hatırlatılır; özet «Düzeldi» DEMEZ, «Önem düzeyi değişti» der."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.gun_kos(d, k, 19, range(6, 24)); a.gun_kos(d, k, 20, range(0, 6))
    assert len(k.mektup) == 1

    def yukselt(ham):
        for u in ham["uyarilar"]:
            if u["imza"] == A_KAP:
                u["seviye"] = "kritik"
    _ham_ekle(d, z(20, 6, 45), yukselt)
    r = a.tur(d, k, z(20, 6, 55))
    assert [m["tur"] for m in k.mektup[1:]] == ["anlik", "ozet"]
    assert A_KAP in r["gonderim"] and "[kritik] GES A: PICP80" in anlik(k)[0]["metin"] and anlik(k)[0]["metin"].count("\n- mod_c_izleme") == 1
    oz = ozetler(k)[1]["metin"]
    assert "[Önem düzeyi değişti] Tahmin aralığı kapsaması: Önem düzeyi değişti (şimdi: kritik)." in oz and "Uyarı kapanmadı." in oz
    assert "[Düzeldi]" not in oz and oz.count("[Devam ediyor]") == 3
    assert A_KAP not in r["ozet"]["kapsamlar"]["isletme"]["imzalar"] and A_KAP in r["aktif"]
    a.gun_kos(d, k, 20, range(7, 20))
    assert [m["zaman"].strftime("%H:%M") for m in anlik(k)] == ["06:55", "12:55", "18:55"]        # kritik: 6 saatte bir hatırlatma
    # seviye yeniden dikkate inerse özet onu «Yeni» diye geri alır; anlık hatırlatma durur
    a.izleme_kos(d, z(21, 6, 45)); a.gun_kos(d, k, 21, range(6, 24))
    assert len(anlik(k)) == 3 and "[Yeni] Tahmin aralığı kapsaması" in ozetler(k)[-1]["metin"]


@pytest.mark.parametrize("ad,uyari", [
    ("bilinmeyen_kod", {"imza": "mod_c_izleme|aaaaaaaa|yeni_bir_kod", "seviye": "dikkat", "metin": "GES A: tanımlanmamış yeni uyarı"}),
    ("bilinmeyen_seviye", {"imza": "mod_c_izleme|aaaaaaaa|kapsama", "seviye": "uyari", "metin": "GES A: seviyesi tanınmayan uyarı"}),
    ("seviyesiz", {"imza": "mod_c_izleme|aaaaaaaa|bozulma", "metin": "GES A: seviyesi olmayan uyarı"}),
    ("devre_kesici", {"imza": "mod_c_izleme|aaaaaaaa|devre_kesici", "seviye": "dikkat", "metin": "GES A: gölge devre kesici: art arda 3 hata (sınır 3)"}),
    ("is_hatasi_sayaci", {"imza": "mod_c_izleme|aaaaaaaa|hata_golge_tahmin", "seviye": "dikkat", "metin": "GES A: golge_tahmin son 24 sa 2 hata"}),
])
def test_k04_bilinmeyen_uyari_devre_kesici_ve_is_hatasi_anlik_yolda_kalir(ad, uyari):
    d, k = a.Defter(), a.Kutu()

    def ekle(ham):
        ham["uyarilar"] = [u for u in ham["uyarilar"] if u["imza"] != uyari["imza"]]
        ham["uyarilar"].append({"job": "mod_c_izleme", "plant": "aaaaaaaa", "zaman": ham["hesap_zamani"], **uyari})
    _ham_ekle(d, z(19, 6, 45), ekle)
    r = a.tur(d, k, z(19, 6, 55))
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"]
    assert uyari["metin"] in anlik(k)[0]["metin"] and anlik(k)[0]["metin"].count("\n- mod_c_izleme") == 1 and uyari["imza"] in r["gonderim"]
    assert uyari["metin"] not in ozetler(k)[0]["metin"]
    a.gun_kos(d, k, 19, range(7, 14))
    assert [m["zaman"].strftime("%H:%M") for m in anlik(k)] == ["06:55", "12:55"]                 # eski 6 saat kuralı


def test_k05_ozet_hesabi_cokerse_kritik_yol_calisir_ve_hicbir_uyari_kaybolmaz(monkeypatch):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))                                       # özet kuruldu: dört imza özette
    onceki_ozet = a.tur.__globals__["json"].loads(d.satirlar[-1]["sonuc_json"])["ozet"]

    def patla(*x, **y):
        raise ZeroDivisionError("sentetik özet hesabı hatası")
    monkeypatch.setattr(ozs, "ozet_karar", patla)
    ham = a.izleme_kos(d, z(20, 6, 45), kosu_modu="C")                                             # yeni hesap: 2 kritik + 2 dikkat (kapsama)
    assert sorted(u["seviye"] for u in ham["uyarilar"]) == ["dikkat", "dikkat", "kritik", "kritik"]
    r = a.tur(d, k, z(20, 6, 55))
    assert r["durum"] == "uyari_gonderildi" and r["ozet_hata"] == "ZeroDivisionError"              # iş düşmedi, hata görünür
    m = anlik(k)[-1]
    assert m["metin"].count("[kritik]") == 2 and m["metin"].count("[dikkat]") == 2                 # özet devre dışı: dört uyarının hepsi anlık yoldan
    assert set(r["aktif"]) == {A_BOZ, A_KAP, B_BOZ, B_KAP, A_KRITIK, A_KRITIK.replace("aaaaaaaa", "bbbbbbbb")}   # özette izlenen bozulma imzaları da açık kaldı
    assert r["ozet"] == onceki_ozet and len(ozetler(k)) == 1                                       # özet durumu ilerlemedi
    # hesap boş dönse de çökmüş özet yüzünden «düzeldi» denmez
    d2, k2 = a.Defter(), a.Kutu()
    monkeypatch.undo(); monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik"); monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")
    a.izleme_kos(d2, z(19, 6, 45)); a.tur(d2, k2, z(19, 6, 55))
    monkeypatch.setattr(ozs, "hesap_gecerli", patla)
    a.izleme_kos(d2, z(20, 6, 45), skill=a.hepsi_duzelir())
    r = a.tur(d2, k2, z(20, 6, 55))
    assert set(r["aktif"]) == {A_BOZ, A_KAP, B_BOZ, B_KAP} and not [m for m in k2.mektup if "düzeldi" in m["konu"]]


def test_k06_sablon_cokerse_yalin_ozet_gider_kritik_etkilenmez(monkeypatch):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")

    def patla(*x, **y):
        raise KeyError("sentetik şablon hatası")
    monkeypatch.setattr(ozs, "model", patla)
    r = a.tur(d, k, z(19, 6, 55))
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"] and "[kritik]" in anlik(k)[0]["metin"]
    y = ozetler(k)[0]
    assert y["konu"] == "[PVQuant] İzleme özeti (yalın biçim): 2 satır" and y["html"] is None and y["metin"].count("- [Yeni] GES ") == 2
    assert r["ozet_karar"] == {"isletme": "gonderildi_yalin_bicim"} and r["ozet"]["kapsamlar"]["isletme"]["yalin_bicim"] is True
    a.gun_kos(d, k, 19, range(7, 12))
    assert len(ozetler(k)) == 1                                                                    # yalın özet de hesap başına bir kez


def test_k07_ozet_teslim_edilemese_de_ayni_turdaki_kritik_mektubun_kaydi_kaybolmaz():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")
    gercek = k.gonder_ozet
    k.gonder_ozet = lambda *x, **y: "red"
    r = a.tur(d, k, z(19, 6, 55))
    assert r["durum"] == "uyari_gonderildi" and r["ozet_karar"] == {"isletme": "gonderilemedi_yeniden_denenecek"} and len(anlik(k)) == 1
    k.gonder_ozet = gercek
    a.tur(d, k, z(19, 7, 55))
    assert len(anlik(k)) == 1 and len(ozetler(k)) == 1      # kritik yinelenmedi (kaydı korundu), özet bir saat sonra gitti

    def cok(*x, **y):
        raise OSError("sentetik posta kapısı hatası")
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")
    k.gonder_ozet = cok                                      # özet gönderimi istisna atsa bile iş düşmez, kritik kaydı durur
    r = a.tur(d, k, z(19, 6, 55))
    assert r["durum"] == "uyari_gonderildi" and len(anlik(k)) == 1 and r["ozet_karar"] == {"isletme": "gonderilemedi_yeniden_denenecek"}


def test_k08_kritik_gonderilemezse_basarili_isaretlenmez_ozetten_once_yeniden_denenir():
    """Kritik yolun mevcut kuralı AYNEN: gönderim başarısızsa iş 'error', durum yazılmaz, bir sonraki turda yeniden (en az bir kez)."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")
    k.mod = "red"
    r = a.tur(d, k, z(19, 6, 55))
    assert r["durum"] == "error" and k.mektup == [] and d.satirlar[-1]["sonuc_json"] is None
    k.mod = "kabul"
    a.tur(d, k, z(19, 7, 55))
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"] and k.mektup[0]["metin"].count("| yeni") == 2


def test_k09_izleme_isi_duserse_ariza_anlik_gider_ozet_imzalari_acik_kalir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    d.ekle("mod_c_izleme", z(20, 6, 45), "error", None, "RuntimeError: izleme sorgusu düştü")
    r = a.tur(d, k, z(20, 6, 55))
    assert r["izleme_durumu"] == "bilinmiyor" and set(r["izleme_aktif"]) == {A_BOZ, A_KAP, B_BOZ, B_KAP}
    assert "1 başarısız iş" in anlik(k)[0]["konu"] and "düzeldi" not in anlik(k)[0]["konu"] and len(ozetler(k)) == 1


def test_k10_alici_ya_da_smtp_yoksa_atlandi_ve_ozet_durumu_ilerlemez(monkeypatch):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    monkeypatch.delenv("PVQ_SMTP_HOST")
    r = a.tur(d, k, z(19, 6, 55))
    assert r["durum"] == "atlandi" and k.mektup == [] and r["ozet"]["kapsamlar"] == {}             # sessiz başarı yanılsaması yok
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")
    a.tur(d, k, z(19, 7, 55))
    assert len(ozetler(k)) == 1 and ozetler(k)[0]["metin"].count("[Yeni]") == 4


def test_k11_alicisi_olmayan_kapsam_uyarilari_bastirmaz_anlik_yoldan_gider():
    """Özeleştiri bulgusu: alıcısı tanımsız bir kapsam özet gönderemez; uyarılarını özete ayırıp anlık yoldan ÇIKARMAK onları kaybettirirdi."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    kaps = [{"ad": "kurulus-1", "kime": "a@kurulus1.ornek.invalid", "secici": lambda s: s.get("ad") == "GES A"},
            {"ad": "kurulus-2", "kime": "  ", "secici": lambda s: s.get("ad") == "GES B"}]
    r = a.tur(d, k, z(19, 6, 55), kapsamlar=kaps)
    assert [m["kime"] for m in ozetler(k)] == ["a@kurulus1.ornek.invalid"] and "GES B" not in ozetler(k)[0]["metin"]
    assert len(anlik(k)) == 1 and anlik(k)[0]["metin"].count("\n- mod_c_izleme") == 2 and "bbbbbbbb" in anlik(k)[0]["metin"] and "aaaaaaaa" not in anlik(k)[0]["metin"]
    assert r["ozet_karar"] == {"kurulus-1": "gonderildi", "kurulus-2": "alici_yok_anlik_yol"}


def test_k12_ozet_durumu_yazilamazsa_o_tur_eski_davranisa_donulur_hicbir_uyari_kaybolmaz(monkeypatch, capsys):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")
    a.tur(d, k, z(19, 6, 55))                                   # sağlıklı tur: 1 kritik anlık + 1 özet; özet durumu yazıldı
    onceki_ozet = json.loads(d.satirlar[-1]["sonuc_json"])["ozet"]
    a.izleme_kos(d, z(20, 6, 45), kosu_modu="C")
    monkeypatch.setattr(h, "_ozet_durum_yaz", lambda *_: (_ for _ in ()).throw(KeyError("bozuk durum")))
    r = a.tur(d, k, z(20, 12, 55))                              # kritik hatırlatma zamanı + özet durumu yazılamıyor
    assert r["durum"] == "uyari_gonderildi" and r["ozet_hata"] == "KeyError" and r["ozet"] == onceki_ozet and "ozet_karar" not in r
    assert anlik(k)[-1]["zaman"] == z(20, 12, 55) and anlik(k)[-1]["metin"].count("\n- mod_c_izleme") == 4   # dikkat sınıfı da ESKİ yoldan gitti
    assert len(ozetler(k)) == 1 and "[hizmet_uyari][ozet_hata] KeyError" in capsys.readouterr().out


def test_k13_ozet_gonderiminde_beklenmedik_hata_gonderilmis_kritik_mektubun_kaydini_dusurmez(monkeypatch):
    """Yoksa iş 'error' olur, durum satırı NULL yazılır ve AYNI kritik mektup bir saat sonra yeniden giderdi."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")
    monkeypatch.setattr(h, "_ozet_gonder", lambda *_: (_ for _ in ()).throw(TypeError("beklenmedik")))
    r = a.tur(d, k, z(19, 6, 55))
    assert r["durum"] == "uyari_gonderildi" and r["ozet_hata"] == "TypeError" and len(anlik(k)) == 1
    monkeypatch.undo()
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik"); monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")
    a.tur(d, k, z(19, 7, 55))
    assert len(anlik(k)) == 1 and len(ozetler(k)) == 1          # kritik yinelenmedi; özet bir sonraki turda gitti
