"""D13.1 yama 08 (20.12.2026) — YENİ OLAY ile HATIRLATMANIN ayrılması (PVQ_UYARI_YENI_OLAY; varsayılan KAPALI).

Bağımsız incelemenin 1. ve 2. deneyi depo test düzenine taşındı ve gerçek `calistir` + gerçek `mod_c_izleme_service.hesapla` ile
yeniden üretildi (kanit/ betikleri çalıştırılmadı; onların sahte DB yanıtı yerine d13_arac.Defter ve — dosyanın sonunda — GERÇEK
TimescaleDB üzerindeki jobs_log kopyası kullanılır).

Kusur (taban bd8a37a4'te de var, D13 01–07 değiştirmedi): `karar()` son gönderim zamanını olay KAPANDIKTAN sonra da 6 saat tutar; aynı
imza bu sürede YENİDEN oluşursa «hatırlatma süresi dolmadı» sayılır ve hiç bildirilmez. Kritik bir olay 06.55'te bildirilip 07.55'te
kapanır ve 08.55'te yeniden oluşursa işletme «düzeldi» mektubuyla baş başa kalır.

Koruma açıkken (kabul):
- güvenilir kapanış kanıtından SONRA yeniden oluşan olay YENİ olaydır: ilk turda bildirilir; kesintisiz olayda 6 saat kuralı AYNEN sürer;
- kapanış kanıtı yalnız YENİ ve GEÇERLİ bir izleme hesabıdır (daha yeni damga, yapılı, santral o hesapta değerlendirilmiş). Eski damgalı,
  eksik/boş ya da bilinmeyen hesap ve santralin hesaptan eksilmesi yeni olay YARATMAZ;
- iş hatasında kapanış kanıtı = iki hata koşusu ARASINDA aynı işin aynı (tam kimlikli) santralde BAŞARILI koşusu; hatanın iki saatlik
  pencereden çıkması kanıt DEĞİLDİR;
- daha düşük düzeyde bildirilmiş imza KRİTİK düzeye yükselirse bekleme onu susturmaz (bayrak geçişi dahil: sentetik dayanıklılık vakası);
- günlük özet, GÖNDERİLMEMİŞ bir anlık iletiye yönlendirmez (bu düzeltme özet bayrağının içindedir; koruma kapalıyken de geçerlidir).
Üreticinin (mod_c_izleme) alarm kodları, düzeyleri ve eşikleri DEĞİŞMEZ."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import d13_arac as a
from d13_arac import A_KAP, anlik, h, ozetler, z
from test_d13_d_cift_gonderim import Vt, _db_var, calisan, iki_calisan

A_TEK = [a.SANTRALLER[0]]
B_TEK = [a.SANTRALLER[1]]
A_KRITIK = "mod_c_izleme|aaaaaaaa|c_onaysiz_servis"
SKILL_IMZA = "gece_skill|-|RuntimeError"
DUZELDI = "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"
BAYRAK = "PVQ_UYARI_YENI_OLAY"
TUM_BAYRAKLAR = ("PVQ_IZLEME_GUNLUK_OZET", "PVQ_UYARI_KILIT", "PVQ_UYARI_IS_DUZELME_KANITI", "PVQ_UYARI_TESLIM_DURUMU", "PVQ_UYARI_KRITIK_KONU", BAYRAK)


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    for ad in TUM_BAYRAKLAR:
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")   # yalnız «yapılandırıldı» denetimi; gönderim sahte kutuya gider, ağ YOK


@pytest.fixture
def koruma(monkeypatch):
    monkeypatch.setenv(BAYRAK, "acik")


def kritik(d, t, santraller=A_TEK):
    """Geçerli izleme hesabı: santral Mod C servis etmiş, onay kaydı yok → üreticinin KRİTİK uyarısı (c_onaysiz_servis)."""
    return a.izleme_kos(d, t, skill=[], santraller=santraller, kosu_modu="C")


def saglikli(d, t, santraller=A_TEK):
    """Geçerli ve SAĞLIKLI izleme hesabı: santral değerlendirildi, uyarı yok."""
    return a.izleme_kos(d, t, skill=[], santraller=santraller)


def _saat(m):
    return m["zaman"].strftime("%d %H:%M")


def _uc_tur(d, k):
    """İncelemenin 1. deneyi: 06.55 kritik bildirildi · 07.55 geçerli sağlıklı hesapla kapandı · 08.55 yeniden oluştu."""
    kritik(d, z(19, 6, 45)); r1 = a.tur(d, k, z(19, 6, 55))
    saglikli(d, z(19, 7, 45)); r2 = a.tur(d, k, z(19, 7, 55))
    kritik(d, z(19, 8, 45)); r3 = a.tur(d, k, z(19, 8, 55))
    return r1, r2, r3


# ============================================================================================ 1) kapanıp yeniden oluşan kritik olay
def test_y00_KUSUR_koruma_kapaliyken_yeniden_olusan_kritik_olay_bildirilmez():
    """Yeniden üretim (taban davranışı; bayrak KAPALI): 08.55 turunda mektup YOK, durum 'ok'. İnceleme bulgusu 1 doğrulandı."""
    d, k = a.Defter(), a.Kutu()
    r1, r2, r3 = _uc_tur(d, k)
    assert [(_saat(m), m["konu"]) for m in k.mektup] == [("19 06:55", "[PVQuant uyarı] 1 izleme uyarısı (19.12 06:55 UTC)"), ("19 07:55", DUZELDI)]
    assert (r1["durum"], r2["durum"], r3["durum"]) == ("uyari_gonderildi", "duzeldi", "ok") and r3["aktif"] == [A_KRITIK] and r3["gonderilen"] == 0
    assert "olay" not in r3                                                    # koruma kapalıyken durum kaydına hiçbir şey eklenmez
    a.gun_kos(d, k, 19, range(9, 13))
    assert [_saat(m) for m in k.mektup] == ["19 06:55", "19 07:55", "19 12:55"]   # ilk bildirimden 6 saat sonra «hatırlatma» diye gelir: 4 saat sessizlik
    assert "hatırlatma (ilk: 19.12 06:55 UTC)" in k.mektup[-1]["metin"]


@pytest.mark.parametrize("ozet", ["kapali", "acik"])
def test_y01_kapanip_yeniden_olusan_kritik_olay_hemen_bildirilir(koruma, monkeypatch, ozet):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    d, k = a.Defter(), a.Kutu()
    r1, r2, r3 = _uc_tur(d, k)
    assert [(_saat(m), m["konu"]) for m in k.mektup] == [("19 06:55", "[PVQuant uyarı] 1 izleme uyarısı (19.12 06:55 UTC)"), ("19 07:55", DUZELDI),
                                                         ("19 08:55", "[PVQuant uyarı] 1 izleme uyarısı (19.12 08:55 UTC)")]
    assert (r1["durum"], r2["durum"], r3["durum"]) == ("uyari_gonderildi", "duzeldi", "uyari_gonderildi") and r3["gonderilen"] == 1
    son = k.mektup[-1]["metin"]
    assert "[kritik] GES A: Mod C servis edilmiş" in son and "| yeniden oluştu (önceki bildirim: 19.12 06:55 UTC; arada kapandığı doğrulandı)" in son
    assert "hatırlatma" not in son.split("\n\n")[1]                            # yeni olay «hatırlatma» diye etiketlenmez
    assert r3["gonderim"][A_KRITIK] == z(19, 8, 55).isoformat() and r3["ilk"][A_KRITIK] == z(19, 8, 55).isoformat()   # yeni olayın İLK bildirimi
    assert r3["olay"]["kapali"] == {} and r2["olay"]["kapali"] == {A_KRITIK: z(19, 7, 55).isoformat()}
    # yeni olay da kesintisiz sürerse 6 saat kuralı: bir sonraki mektup 14.55 hatırlatmasıdır
    a.gun_kos(d, k, 19, range(9, 16))
    assert [_saat(m) for m in k.mektup[3:]] == ["19 14:55"] and "hatırlatma (ilk: 19.12 08:55 UTC)" in k.mektup[-1]["metin"]


@pytest.mark.parametrize("ozet", ["kapali", "acik"])
def test_y02_kesintisiz_kritik_olayda_alti_saat_kurali_korunur(koruma, monkeypatch, ozet):
    """Kesintisiz olay: aynı hesabın yeniden taranması da, uyarıyı YİNE içeren yeni hesaplar da yeni olay değildir."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    d, k = a.Defter(), a.Kutu()
    kritik(d, z(19, 6, 45)); a.gun_kos(d, k, 19, range(6, 9))                  # aynı hesap üç kez tarandı
    for s in range(9, 20):                                                     # her saat yeni hesap, uyarı sürüyor
        kritik(d, z(19, s, 45)); a.tur(d, k, z(19, s, 55))
    assert [(_saat(m), "hatırlatma" in m["metin"].split("\n\n")[1]) for m in k.mektup] == [("19 06:55", False), ("19 12:55", True), ("19 18:55", True)]
    assert not [m for m in k.mektup if "yeniden oluştu" in m["metin"]]


def _eski_damgali(d, t):
    ham = a.izleme_hesapla(z(18, 6, 45), skill=[], santraller=A_TEK)           # sağlıklı ama damgası 06.45 kritik hesabından ESKİ
    d.ekle("mod_c_izleme", t, "ok", ham)


def _eksik(d, t):
    ham = a.izleme_hesapla(t, skill=[], santraller=A_TEK)
    del ham["santraller"]                                                      # yapısı eksik hesap
    d.ekle("mod_c_izleme", t, "ok", ham)


def _damgasiz(d, t):
    ham = a.izleme_hesapla(t, skill=[], santraller=A_TEK)
    del ham["hesap_zamani"]
    d.ekle("mod_c_izleme", t, "ok", ham)


@pytest.mark.parametrize("ozet", ["kapali", "acik"])
@pytest.mark.parametrize("ad,kapat", [
    ("bilinmeyen_sonuc", lambda d, t: d.ekle("mod_c_izleme", t, "ok", None)),                                          # sonucu okunamayan satır (sonuc_json NULL)
    ("eski_damgali_hesap", _eski_damgali),
    ("eksik_hesap", _eksik),
    ("damgasiz_hesap", _damgasiz),
    ("bos_hesap", lambda d, t: a.izleme_kos(d, t, skill=[], santraller=[])),                                          # hiç santral değerlendirmeyen hesap
    ("santral_hesapta_yok", lambda d, t: saglikli(d, t, santraller=B_TEK)),                                           # GES A o hesapta değerlendirilmedi
])
def test_y03_guvenilmez_kapanis_yeni_olay_yaratmaz(koruma, monkeypatch, ozet, ad, kapat):
    """Eski, eksik ya da bilinmeyen hesap kapanış KANITI değildir: 08.55'te imza yeniden görünse de yeni kritik mektubu gitmez; olay aynı
    olaydır ve 6 saat kuralıyla 12.55'te hatırlatılır. (Bayraklar kapalıyken bu hesapların bir kısmı eski yoldan «düzeldi» de üretir:
    D13-04. D13.2 yama 11'den beri KRİTİK uyarıda bu koruma o sahte «düzeldi» mektubunu da engeller; bkz. test_d13_2_11_kritik_duzelme.)"""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    d, k = a.Defter(), a.Kutu()
    kritik(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    kapat(d, z(19, 7, 45)); r2 = a.tur(d, k, z(19, 7, 55))
    kritik(d, z(19, 8, 45)); r3 = a.tur(d, k, z(19, 8, 55))
    assert r2["olay"]["kapali"] == {}, ad                                      # kapanış kanıtı kaydedilmedi
    assert r3["durum"] == "ok" and r3["gonderilen"] == 0 and r3["aktif"] == [A_KRITIK], ad
    assert not [m for m in k.mektup if m["zaman"] == z(19, 8, 55)] and not [m for m in k.mektup if "yeniden oluştu" in m["metin"]], ad
    a.gun_kos(d, k, 19, range(9, 13))
    assert _saat(k.mektup[-1]) == "19 12:55" and "hatırlatma (ilk: 19.12 06:55 UTC)" in k.mektup[-1]["metin"], ad
    # D13.2 yama 11: buradaki «BİLİNEN SINIR» kapandı. Yama 10'a kadar altı durumda (özet kapalıyken eski damgalı, eksik, damgasız, boş hesap
    # ve santralin hesapta olmaması; özet açıkken santralin hesapta olmaması) eski yol «düzeldi» diyordu ve bu test onu sınır olarak
    # sabitliyordu (`konular[1] == DUZELDI`). Artık koruma açıkken on iki durumun HİÇBİRİNDE sahte «düzeldi» yoktur (beklenti sıkılaştı).
    assert DUZELDI not in [m["konu"] for m in k.mektup], ad


def test_y04_kapanis_kaniti_bilinmeyen_turdan_sonra_gelen_yeni_gecerli_hesapla_da_sayilir(koruma):
    """06.55 kritik · 07.55 izleme bilinmiyor (taşınır) · 08.55 YENİ geçerli sağlıklı hesap (kapanış) · 09.55 yeniden oluştu → yeni olay."""
    d, k = a.Defter(), a.Kutu()
    kritik(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    d.ekle("mod_c_izleme", z(19, 7, 45), "ok", None); r2 = a.tur(d, k, z(19, 7, 55))          # sonucu okunamayan izleme satırı
    assert r2["aktif"] == [A_KRITIK] and r2["izleme_durumu"] == "bilinmiyor" and len(k.mektup) == 1
    saglikli(d, z(19, 8, 45)); r3 = a.tur(d, k, z(19, 8, 55))
    assert r3["durum"] == "duzeldi" and r3["olay"]["kapali"] == {A_KRITIK: z(19, 8, 55).isoformat()}
    kritik(d, z(19, 9, 45)); r4 = a.tur(d, k, z(19, 9, 55))
    assert r4["durum"] == "uyari_gonderildi" and "yeniden oluştu" in k.mektup[-1]["metin"] and _saat(k.mektup[-1]) == "19 09:55"


def test_y05_koruma_acilirken_onceden_bildirilmis_etkin_kritik_yinelenmez(monkeypatch):
    """Etkinleşme: koruma açıldığı turda durum kaydı (olay) henüz yoktur → hiçbir şey yeniden gönderilmez. D13.2 yama 11: açılış turunda
    görülen kapanış artık DOĞRULANIR (uyarıyı üreten hesap jobs_log'dan çözülür); yama 10'a kadar «kanıtlanamadı» kalıyordu."""
    d, k = a.Defter(), a.Kutu()
    kritik(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))                         # koruma KAPALI
    monkeypatch.setenv(BAYRAK, "acik")
    r = a.tur(d, k, z(19, 7, 55))                                              # koruma açıldı, olay sürüyor
    assert r["gonderilen"] == 0 and len(k.mektup) == 1 and r["olay"]["hesap"] == z(19, 6, 45).isoformat()
    # açılış turunda görülen kapanış. Yama 10'a kadar: önceki hesap damgası kayıtlı değildi → kanıt sayılmıyor (kapali == {}), eski yol yine de
    # «düzeldi» diyor, 08.55'te dönen olay 6 saat susuyordu (gonderilen == 0). D13.2 yama 11: kaynak hesap (06.45) jobs_log'dan çözülür; 07.45
    # hesabı daha yeni, geçerli ve aynı santrali sağlıklı değerlendirmiş → «düzeldi» DOĞRULANMIŞTIR ve dönen olay hemen bildirilir.
    d2, k2 = a.Defter(), a.Kutu()
    monkeypatch.delenv(BAYRAK)
    kritik(d2, z(19, 6, 45)); a.tur(d2, k2, z(19, 6, 55))
    monkeypatch.setenv(BAYRAK, "acik")
    saglikli(d2, z(19, 7, 45)); r2 = a.tur(d2, k2, z(19, 7, 55))
    kritik(d2, z(19, 8, 45)); r3 = a.tur(d2, k2, z(19, 8, 55))
    assert r2["olay"]["kapali"] == {A_KRITIK: z(19, 7, 55).isoformat()} and r3["gonderilen"] == 1
    assert [m["konu"] for m in k2.mektup][1] == DUZELDI and len(k2.mektup) == 3 and "yeniden oluştu" in k2.mektup[-1]["metin"]


def test_y06_koruma_kapatilinca_eski_davranis_ve_durum_anahtari_birakilir(koruma, monkeypatch):
    """Geri dönüş: değişken kaldırılır → sonraki turda eski davranış; `olay` anahtarı yazılmaz ve eski kod onu okumaz (göç/temizlik yok)."""
    d, k = a.Defter(), a.Kutu()
    kritik(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    saglikli(d, z(19, 7, 45)); r2 = a.tur(d, k, z(19, 7, 55))
    assert A_KRITIK in r2["olay"]["kapali"]
    monkeypatch.delenv(BAYRAK)
    kritik(d, z(19, 8, 45)); r3 = a.tur(d, k, z(19, 8, 55))
    assert "olay" not in r3 and r3["gonderilen"] == 0 and len(k.mektup) == 2   # eski davranış: susturuldu
    monkeypatch.setenv(BAYRAK, "acik")                                         # yeniden açılırsa eski kapanış kaydı YOK: yinelenen mektup üretmez
    r4 = a.tur(d, k, z(19, 9, 55))
    assert r4["gonderilen"] == 0 and r4["olay"]["kapali"] == {}


# ============================================================================================ 2) iş hataları
def _is_hazir():
    d, k = a.Defter(), a.Kutu()
    saglikli(d, z(18, 6, 45))                                                  # izleme bilinen ve uyarısız
    d.ekle("gece_skill", z(19, 3, 30), "error", None, "RuntimeError: karne yazılamadı")
    return d, k


def test_y10_KUSUR_koruma_kapaliyken_basaridan_sonra_yinelenen_is_hatasi_bildirilmez():
    """Yeniden üretim (taban): 03.30 hata → 03.55 mektup · 04.10 başarılı koşu · 06.30 YENİ hata → hiç bildirilmez; işletme iki kez
    «düzeldi» alır (05.55 ve 08.55), ikinci hatayı hiç görmez."""
    d, k = _is_hazir()
    a.gun_kos(d, k, 19, range(3, 6))
    d.ekle("gece_skill", z(19, 4, 10), "ok", {"durum": "ok"})
    d.ekle("gece_skill", z(19, 6, 30), "error", None, "RuntimeError: karne yazılamadı")
    a.gun_kos(d, k, 19, range(6, 10))
    assert [(_saat(m), m["konu"]) for m in k.mektup] == [("19 03:55", "[PVQuant uyarı] 1 başarısız iş (19.12 03:55 UTC)"), ("19 05:55", DUZELDI), ("19 08:55", DUZELDI)]


def test_y11_basarili_kosudan_sonra_yinelenen_is_hatasi_yeni_olaydir(koruma):
    d, k = _is_hazir()
    a.gun_kos(d, k, 19, range(3, 6))
    d.ekle("gece_skill", z(19, 4, 10), "ok", {"durum": "ok"})                  # iki hata ARASINDA başarılı koşu = kapanış kanıtı
    d.ekle("gece_skill", z(19, 6, 30), "error", None, "RuntimeError: karne yazılamadı")
    r = a.tur(d, k, z(19, 6, 55))
    assert [(_saat(m), m["konu"]) for m in k.mektup] == [("19 03:55", "[PVQuant uyarı] 1 başarısız iş (19.12 03:55 UTC)"), ("19 05:55", DUZELDI),
                                                         ("19 06:55", "[PVQuant uyarı] 1 başarısız iş (19.12 06:55 UTC)")]
    assert "| yeniden oluştu (önceki bildirim: 19.12 03:55 UTC; arada kapandığı doğrulandı)" in k.mektup[-1]["metin"] and r["ilk"][SKILL_IMZA] == z(19, 6, 55).isoformat()


def test_y12_arada_basari_yoksa_pencereden_cikip_donen_is_hatasi_yeni_olay_degildir(koruma):
    """Hatanın iki saatlik pencereden çıkması kapanış kanıtı DEĞİLDİR: iş arada başarıyla koşmadıysa aynı olaydır (eski 6 saat kuralı)."""
    d, k = _is_hazir()
    a.gun_kos(d, k, 19, range(3, 6))
    d.ekle("gece_skill", z(19, 6, 30), "error", None, "RuntimeError: karne yazılamadı")
    for ek in (lambda: None, lambda: d.ekle("gece_skill", z(19, 6, 40), "atlandi", {"durum": "atlandi"}),       # atlanan koşu kanıt değildir
               lambda: d.ekle("gece_meteo", z(19, 4, 10), "ok", {"durum": "ok"}),                              # başka işin başarısı
               lambda: d.ekle("gece_skill", z(19, 4, 10), "ok", {"durum": "ok"}, plant_id=a.A_ID),             # aynı işin BAŞKA santraldeki başarısı
               lambda: d.ekle("gece_skill", z(19, 3, 10), "ok", {"durum": "ok"}),                              # ilk hatadan ÖNCEKİ başarı
               lambda: d.ekle("gece_skill", z(19, 6, 45), "ok", {"durum": "ok"})):                             # ikinci hatadan SONRAKİ başarı (arada değil)
        ek()
        r = a.tur(d, k, z(19, 6, 55))
        assert r["gonderilen"] == 0 and len([m for m in k.mektup if "başarısız iş" in m["konu"]]) == 1
        d.satirlar = [s for s in d.satirlar if not (s["job"] == "hizmet_uyari" and s["started"] == z(19, 6, 55))]   # aynı turu sıradaki ekle yinele


def test_y13_pencere_icinde_basaridan_sonra_yeniden_dusen_is_yeni_olaydir(koruma):
    """03.30 hata (bildirildi) · 03.58 başarı · 04.20 yeniden hata: imza pencereden hiç çıkmadı ama arada başarılı koşu var → yeni olay."""
    d, k = _is_hazir()
    a.tur(d, k, z(19, 3, 55))
    d.ekle("gece_skill", z(19, 3, 58), "ok", {"durum": "ok"})
    d.ekle("gece_skill", z(19, 4, 20), "error", None, "RuntimeError: karne yazılamadı")
    a.tur(d, k, z(19, 4, 55))
    assert [_saat(m) for m in k.mektup] == ["19 03:55", "19 04:55"] and "yeniden oluştu" in k.mektup[-1]["metin"]


def test_y14_her_saat_dusen_iste_alti_saat_kurali_korunur(koruma):
    d, k = a.Defter(), a.Kutu()
    saglikli(d, z(18, 6, 45))
    for s in range(3, 12):
        d.ekle("saatlik_is", z(19, s, 30), "error", None, "TimeoutError: kaynak", plant_id=a.A_ID)
        a.tur(d, k, z(19, s, 55))
    assert [_saat(m) for m in k.mektup] == ["19 03:55", "19 09:55"] and "hatırlatma (ilk: 19.12 03:55 UTC)" in k.mektup[-1]["metin"]


# ============================================================================================ 3) kritik düzeye yükselme ve bayrak geçişi
def _kritige_yukselt(d, t):
    ham = a.izleme_hesapla(t)
    for u in ham["uyarilar"]:
        if u["imza"] == A_KAP:
            u["seviye"] = "kritik"                                             # SENTETİK: üretici bugün «kapsama»yı yalnız dikkat düzeyinde üretir
    d.ekle("mod_c_izleme", t, "ok", ham)


def test_y20_KUSUR_koruma_kapaliyken_kritige_yukselen_imza_bekletilir():
    """Yeniden üretim (inceleme deneyi 2'nin özetsiz hâli): 06.55 dikkat bildirildi · 07.55 aynı imza KRİTİK → mektup yok (6 saat bekler)."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    _kritige_yukselt(d, z(19, 7, 45)); r = a.tur(d, k, z(19, 7, 55))
    assert len(k.mektup) == 1 and r["gonderilen"] == 0


def test_y21_daha_dusuk_duzeyde_bildirilen_imza_kritige_yukselirse_hemen_bildirilir(koruma):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); r1 = a.tur(d, k, z(19, 6, 55))
    assert r1["olay"]["seviye"][A_KAP] == "dikkat"
    _kritige_yukselt(d, z(19, 7, 45)); r2 = a.tur(d, k, z(19, 7, 55))
    assert len(k.mektup) == 2 and r2["gonderilen"] == 1 and r2["olay"]["seviye"][A_KAP] == "kritik"
    g = k.mektup[-1]["metin"]
    assert g.count("\n- mod_c_izleme") == 1 and "[kritik] GES A: PICP80" in g and "| önem düzeyi yükseldi (önceki bildirim: 19.12 06:55 UTC)" in g
    for s in range(8, 14):                                                     # kritik düzeyde sürüyor: 6 saat kuralı (kritik bildirimden itibaren)
        _kritige_yukselt(d, z(19, s, 45)); a.tur(d, k, z(19, s, 55))
    assert [_saat(m) for m in k.mektup] == ["19 06:55", "19 07:55", "19 12:55", "19 13:55"]   # 12.55 = öteki üç dikkat imzasının hatırlatması


def _gecis(monkeypatch, *, koruma_once: bool, koruma_sonra: bool):
    d, k = a.Defter(), a.Kutu()
    if koruma_once:
        monkeypatch.setenv(BAYRAK, "acik")
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))                   # özet KAPALI: dört dikkat uyarısı anlık yoldan bildirildi
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    if koruma_sonra:
        monkeypatch.setenv(BAYRAK, "acik")
    _kritige_yukselt(d, z(19, 7, 45)); r = a.tur(d, k, z(19, 7, 55))
    return d, k, r


def test_y22_KUSUR_bayrak_gecisinde_koruma_kapaliyken_kritik_anlik_mektup_gitmez(monkeypatch):
    """Yeniden üretim (inceleme deneyi 2): özet KAPALIYKEN dikkat anlık bildirildi; bir saat sonra özet AÇILDI ve aynı imza kritik oldu →
    yalnız özet gider, anlık kritik mektup gitmez (6 saat bekler). Koruma kapalıyken 08'den sonra da böyledir; özetin bu durumda
    gönderilmemiş bir iletiye yönlendirmemesi test_y23'te, korumanın mektubu göndermesi test_y24'te sınanır."""
    d, k, r = _gecis(monkeypatch, koruma_once=False, koruma_sonra=False)
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"] and r["gonderilen"] == 0 and A_KAP in r["aktif"]
    assert "[Önem düzeyi değişti]" in ozetler(k)[0]["metin"]


def test_y23_bayrak_gecisinde_ozet_gonderilmemis_anlik_iletiye_yonlendirmez(monkeypatch):
    """Koruma KAPALI, özet açıldı: anlık mektup (eski 6 saat kuralı) gitmez. Özet bunu DOĞRU söyler: «ayrıca gönderilen anlık bildirimi
    inceleyin» demez; kritik düzeyin ilk kez bu özetle bildirildiğini yazar."""
    d, k, r = _gecis(monkeypatch, koruma_once=False, koruma_sonra=False)
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"] and r["durum"] == "ozet_gonderildi"
    oz = ozetler(k)[0]
    for govde in (oz["metin"], oz["html"]):
        assert "ayrıca gönderilen anlık bildirimi inceleyin" not in govde and "kritik uyarılar bu özeti beklemeden ayrıca bildirilir" not in govde
        assert "Bu uyarı için ayrı bir anlık bildirim gönderilmedi" in govde and "son anlık bildirim 19 Aralık 09.55 TSİ" in govde
    assert "[Önem düzeyi değişti] Tahmin aralığı kapsaması: Önem düzeyi değişti (şimdi: kritik)." in oz["metin"] and "Uyarı kapanmadı." in oz["metin"]
    assert "Önem düzeyi değişen uyarıyı aşağıdaki satırdan inceleyin" in oz["metin"]


@pytest.mark.parametrize("koruma_once", [False, True])
def test_y24_bayrak_gecisinde_koruma_acikken_kritik_anlik_gider_ozet_dogru_yonlendirir(monkeypatch, koruma_once):
    """Koruma AÇIK (özetle aynı anda açılmış ya da baştan açık): bekleme kritiğe yükselen imzayı susturmaz. Anlık mektup ÖNCE gider; özet
    «ayrıca gönderilen anlık bildirim» der ve bu kez doğrudur."""
    d, k, r = _gecis(monkeypatch, koruma_once=koruma_once, koruma_sonra=True)
    assert [m["tur"] for m in k.mektup] == ["anlik", "anlik", "ozet"] and r["durum"] == "uyari_gonderildi" and r["gonderilen"] == 1
    g = k.mektup[1]["metin"]
    assert g.count("\n- mod_c_izleme") == 1 and "[kritik] GES A: PICP80" in g and "önem düzeyi yükseldi (önceki bildirim: 19.12 06:55 UTC)" in g
    oz = ozetler(k)[0]["metin"]
    assert "Önem düzeyi değişen uyarı için ayrıca gönderilen anlık bildirimi inceleyin." in oz and "ayrı bir anlık bildirim gönderilmedi" not in oz
    assert r["olay"]["seviye"][A_KAP] == "kritik"
    a.gun_kos(d, k, 19, range(8, 14))                                          # sonrası: kritik imza 6 saat kuralıyla (13.55), öteki üçü özette
    assert [(_saat(m), m["tur"]) for m in k.mektup[3:]] == [("19 13:55", "anlik")]


def test_y25_ozet_bastan_acikken_yukselme_davranisi_degismez_ve_baska_aliciya_anlik_atfi_yok(monkeypatch):
    """Özet baştan açık (07'de de doğru çalışan yol): dikkat özetteydi, kritik olunca anlık mektup gider. İki alıcı kapsamı varsa anlık
    mektup YALNIZ işletme alıcısına gider; müşteri kapsamının özeti kendisine gönderilmemiş bir anlık iletiye yönlendirmez."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    kapsamlar = [{"ad": "isletme", "kime": a.KIME}, {"ad": "musteri_a", "kime": "musteri@ornek.invalid", "secici": lambda s: s["id"] == a.A_ID}]
    for koruma_acik in (False, True):
        if koruma_acik:
            monkeypatch.setenv(BAYRAK, "acik")
        d, k = a.Defter(), a.Kutu()
        a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55), kapsamlar=kapsamlar)
        _kritige_yukselt(d, z(20, 6, 45)); a.tur(d, k, z(20, 6, 55), kapsamlar=kapsamlar)
        son = k.mektup[2:]
        assert [(m["tur"], m["kime"]) for m in son] == [("anlik", a.KIME), ("ozet", a.KIME), ("ozet", "musteri@ornek.invalid")]
        assert "Önem düzeyi değişen uyarı için ayrıca gönderilen anlık bildirimi inceleyin." in son[1]["metin"]
        assert "ayrıca gönderilen anlık bildirim" not in son[2]["metin"] and "ayrıca bildirilir. Uyarı kapanmadı." not in son[2]["metin"]
        assert "[Önem düzeyi değişti]" in son[2]["metin"] and "Bu alıcıya ayrı bir anlık bildirim gönderilmedi" in son[2]["metin"]


# ============================================================================================ 4) varsayılan, compose ve durum kaydı
def test_y30_varsayilan_kapali_ve_compose_gecisi(monkeypatch):
    assert h.yeni_olay_etkin() is False
    for deger, beklenen in (("acik", True), ("1", True), ("true", True), ("ACIK ", True), ("kapali", False), ("", False), ("0", False)):
        monkeypatch.setenv(BAYRAK, deger)
        assert h.yeni_olay_etkin() is beklenen, deger
    worker = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text().split("\n  worker:")[1].split("\n  api:")[0]
    assert "PVQ_UYARI_YENI_OLAY: ${PVQ_UYARI_YENI_OLAY:-}" in worker


def test_y31_durum_kaydi_kimlik_ve_adres_tasimaz(koruma):
    """`olay` kaydı: yalnız imza (üreticinin kısa kodlu sözleşmesi), zaman, düzey ve tam kimliğin GERİ DÖNDÜRÜLEMEZ özeti. Tam santral kimliği
    ve alıcı adresi durum kaydına ve çıktıya yazılmaz."""
    d, k = a.Defter(), a.Kutu()
    saglikli(d, z(18, 6, 45))
    d.ekle("golge_tahmin", z(19, 3, 30), "error", None, "TimeoutError: gefs", plant_id=a.A_ID)
    r = a.tur(d, k, z(19, 3, 55))
    ham = json.dumps(r, ensure_ascii=False)
    assert a.A_ID not in ham and a.KIME not in ham and a.A_ID not in k.mektup[0]["metin"]
    assert list(r["olay"]["hata"]) == ["golge_tahmin|aaaaaaaa|TimeoutError"] and list(r["olay"]["hata"]["golge_tahmin|aaaaaaaa|TimeoutError"]) == [h.kimlik_ozeti(a.A_ID)]
    assert len(h.kimlik_ozeti(a.A_ID)) == 16 and h.kimlik_ozeti(a.A_ID) != h.kimlik_ozeti(a.B_ID) and h.kimlik_ozeti(None) == "-"


def test_y32_kapanis_ve_duzey_kayitlari_tekilleme_kaydiyla_birlikte_duser(koruma):
    """Sınırsız büyüme yok: `olay` içindeki kayıtlar `gonderim` (tekilleme) kaydıyla birlikte yaşar ve 6 saat sonra birlikte düşer."""
    d, k = a.Defter(), a.Kutu()
    kritik(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    saglikli(d, z(19, 7, 45)); a.gun_kos(d, k, 19, range(7, 14))
    r = json.loads([s for s in d.satirlar if s["job"] == "hizmet_uyari"][-1]["sonuc_json"])
    assert r["gonderim"] == {} and r["olay"]["kapali"] == {} and r["olay"]["seviye"] == {} and r["olay"]["hata"] == {}
    kritik(d, z(19, 14, 45)); a.tur(d, k, z(19, 14, 55))                       # 6 saatten sonra zaten «yeni» (eski kural); çift etiket yok
    assert "| yeni" in k.mektup[-1]["metin"] and "yeniden oluştu" not in k.mektup[-1]["metin"]


# ============================================================================================ 5) GERÇEK veritabanı: jobs_log + iki çalışan + yeniden başlatma
db = pytest.mark.skipif(not _db_var(), reason="test DB yok (CI'da koşar)")


@pytest.fixture
def vt():
    v = Vt()
    yield v
    v.kapat()


@db
@pytest.mark.parametrize("koruma_acik", [False, True])
def test_y40_gercek_db_kapanip_yeniden_olusan_kritik(vt, monkeypatch, koruma_acik):
    """Aynı üç tur gerçek TimescaleDB'deki jobs_log kopyasında (jsonb gidiş-dönüşü, timestamptz). Koruma kapalı: 2 mektup (kusur);
    açık: 3 mektup. Bellek içi defter ile gerçek DB aynı mektupları üretir."""
    if koruma_acik:
        monkeypatch.setenv(BAYRAK, "acik")
    k, d, k_bellek = a.Kutu(), a.Defter(), a.Kutu()
    for adim, t in ((kritik, 6), (saglikli, 7), (kritik, 8)):
        adim(vt, z(19, t, 45)); calisan(vt, k, z(19, t, 55))()
        adim(d, z(19, t, 45)); a.tur(d, k_bellek, z(19, t, 55))
    assert [(m["zaman"], m["konu"], m["metin"]) for m in k.mektup] == [(m["zaman"], m["konu"], m["metin"]) for m in k_bellek.mektup]
    assert len(k.mektup) == (3 if koruma_acik else 2)
    son = vt.uyari_satirlari()[-1]
    assert son["status"] == "ok" and ("olay" in son["sonuc_json"]) is koruma_acik
    assert son["sonuc_json"] == json.loads([s for s in d.satirlar if s["job"] == "hizmet_uyari"][-1]["sonuc_json"])


@db
def test_y41_gercek_db_is_hatasi_basaridan_sonra_yeniden(vt, koruma):
    """Başarı kanıtı sorgusu gerçek PostgreSQL'de (uuid karşılaştırması, zaman aralığı): aynı santralin başarısı kanıttır, başka santralinki değil."""
    k = a.Kutu()
    saglikli(vt, z(18, 6, 45))
    vt.ekle("golge_tahmin", z(19, 3, 30), "error", None, "TimeoutError: gefs", plant_id=a.A_ID)
    for s in (3, 4, 5):
        calisan(vt, k, z(19, s, 55))()
    vt.ekle("golge_tahmin", z(19, 4, 10), "ok", {"durum": "ok"}, plant_id=a.B_ID)          # BAŞKA santral: kanıt değil
    vt.ekle("golge_tahmin", z(19, 6, 30), "error", None, "TimeoutError: gefs", plant_id=a.A_ID)
    calisan(vt, k, z(19, 6, 55))()
    assert [m["konu"] for m in k.mektup] == ["[PVQuant uyarı] 1 başarısız iş (19.12 03:55 UTC)", DUZELDI]
    vt.ekle("golge_tahmin", z(19, 6, 40), "ok", {"durum": "ok"}, plant_id=a.A_ID)          # AYNI santral başarıyla koştu
    vt.ekle("golge_tahmin", z(19, 7, 30), "error", None, "TimeoutError: gefs", plant_id=a.A_ID)
    calisan(vt, k, z(19, 7, 55))()
    assert len(k.mektup) == 3 and "yeniden oluştu" in k.mektup[-1]["metin"] and a.A_ID not in k.mektup[-1]["metin"]


@db
@pytest.mark.parametrize("kilit", ["kapali", "acik"])
def test_y42_iki_calisan_yeniden_olusan_kritigi_ayni_anda_tarar(vt, monkeypatch, koruma, kilit):
    """İki işçi 08.55 turunu AYNI ANDA yürütür. Kilit adayı (PVQ_UYARI_KILIT) açıkken yeni olay TEK mektupla bildirilir; kapalıyken iki
    mektup gider (D13-08: bilinen sınır, koruma bunu ne düzeltir ne kötüleştirir)."""
    monkeypatch.setenv("PVQ_UYARI_KILIT", kilit)
    k = a.Kutu()
    kritik(vt, z(19, 6, 45)); calisan(vt, k, z(19, 6, 55))()
    saglikli(vt, z(19, 7, 45)); calisan(vt, k, z(19, 7, 55))()
    kritik(vt, z(19, 8, 45))
    kutu, sonuc = iki_calisan(vt, z(19, 8, 55))
    assert len(kutu.mektup) == (1 if kilit == "acik" else 2) and all("yeniden oluştu" in m["metin"] for m in kutu.mektup)
    if kilit == "acik":
        assert sorted(str(type(v).__name__) for v in sonuc.values()) == ["NoneType", "dict"]     # biri yürüttü, öteki turu atladı
    calisan(vt, kutu, z(19, 9, 55))()                                          # sonraki tur: hangi çalışanın satırı «son» olursa olsun yinelenmez
    assert len(kutu.mektup) == (1 if kilit == "acik" else 2)


@db
def test_y43_surec_yeniden_baslasa_da_kapanis_kaydi_veritabanindadir(vt, koruma):
    """Yeniden başlatma: kapanış kanıtı ve düzey kaydı bellekte değil jobs_log.sonuc_json'dadır. Kapanıştan sonra süreç yeniden başlasa da
    yeniden oluşan olay bir kez bildirilir; ikinci yeniden başlatmadan sonra yinelenmez."""
    k = a.Kutu()
    kritik(vt, z(19, 6, 45)); calisan(vt, k, z(19, 6, 55))()
    saglikli(vt, z(19, 7, 45)); calisan(vt, k, z(19, 7, 55))()
    vt.motor.dispose()                                                         # «süreç yeniden başladı»
    kritik(vt, z(19, 8, 45)); calisan(vt, k, z(19, 8, 55))()
    vt.motor.dispose()
    calisan(vt, k, z(19, 9, 55))(); calisan(vt, k, z(19, 10, 55))()
    assert [(_saat(m), "yeniden oluştu" in m["metin"]) for m in k.mektup] == [("19 06:55", False), ("19 07:55", False), ("19 08:55", True)]
