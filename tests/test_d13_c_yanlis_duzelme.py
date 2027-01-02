"""D13 paket C (20.12.2026) — yanlış «düzeldi» bildirimleri. Bu dosya İZLEME uyarıları bölümünü sınar (PVQ_IZLEME_GUNLUK_OZET=acik);
iş hatası adayı (PVQ_UYARI_IS_DUZELME_KANITI) ayrı yamada ve bu dosyanın sonundaki bölümdedir.

Kabul: boş, eksik, başarısız ya da eski hesap ve listeden geçici olarak eksilen santral iyileşme kanıtı SAYILMAZ; düzelme mesajı yalnız
olumlu yeni kanıtla ve TEK kez üretilir. Mevcut (bayrak kapalı) kusurlu davranış tests/test_d13_0_mevcut_davranis.py içinde belgelidir."""
from __future__ import annotations

import json

import pytest

import d13_arac as a
from d13_arac import A_BOZ, A_KAP, B_BOZ, B_KAP, anlik, ozetler, z
from pvquant.services import izleme_ozet_service as ozs


@pytest.fixture(autouse=True)
def _acik(monkeypatch):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")


def _duzeldi_var(k) -> bool:
    return any("düzeldi" in m["konu"].lower() or "[Düzeldi]" in m["metin"] for m in k.mektup)


def _eksik_hesap(d):
    ham = a.izleme_hesapla(z(20, 6, 45))
    del ham["uyarilar"]                       # yapısı eksik sonuç: uyarı listesi yok
    d.ekle("mod_c_izleme", z(20, 6, 45), "ok", ham)


def _zamansiz_hesap(d):
    ham = a.izleme_hesapla(z(20, 6, 45), skill=a.hepsi_duzelir())
    ham["hesap_zamani"] = None                # hangi hesaba ait olduğu bilinmeyen «uyarısız» sonuç
    d.ekle("mod_c_izleme", z(20, 6, 45), "ok", ham)


@pytest.mark.parametrize("ad,hazirla,neden", [
    ("hesap_yok", lambda d: None, None),
    ("hesap_basarisiz", lambda d: d.ekle("mod_c_izleme", z(20, 6, 45), "error", None, "RuntimeError: izleme sorgusu düştü"), None),
    ("hesap_bos", lambda d: a.izleme_kos(d, z(20, 6, 45), santraller=[]), "bos_hesap"),
    ("hesap_eksik", _eksik_hesap, "eksik_hesap"),
    ("hesap_zamansiz", _zamansiz_hesap, "hesap_zamani_yok"),
])
def test_c01_bos_eksik_basarisiz_ya_da_eski_hesap_duzelme_kaniti_sayilmaz(ad, hazirla, neden):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    hazirla(d)
    sonuclar = [a.tur(d, k, z(20, s, 55)) for s in range(6, 24)] + [a.tur(d, k, z(21, s, 55)) for s in range(0, 12)]
    assert not _duzeldi_var(k)
    assert len(ozetler(k)) == 1                                    # yeni özet YOK (geçerli yeni hesap yok)
    assert all(set(r["izleme_aktif"]) == {A_BOZ, A_KAP, B_BOZ, B_KAP} for r in sonuclar)      # dört uyarı açık kalır
    if ad == "hesap_basarisiz":                                    # sistem arızası bastırılmaz: anlık yoldan bildirilir
        assert anlik(k) and "1 başarısız iş" in anlik(k)[0]["konu"] and anlik(k)[0]["zaman"] == z(20, 6, 55)
    if neden:
        assert sonuclar[0]["ozet_karar"] == {"isletme": neden} and sonuclar[0]["izleme_durumu"] == "bilinmiyor"
    # hesap_yok / hesap_basarisiz: 19 Aralık hesabı 26 saatlik pencereden çıkınca (20 Aralık 08:45 UTC sonrası) sonuç «bilinmiyor» olur
    if ad in ("hesap_yok", "hesap_basarisiz"):
        assert sonuclar[-1]["izleme_durumu"] == "bilinmiyor"
    # sonra geçerli ve gerçekten temiz hesap gelirse TEK düzelme mektubu gider
    a.izleme_kos(d, z(21, 12, 45), skill=a.hepsi_duzelir())
    a.gun_kos(d, k, 21, range(12, 24))
    assert [m["konu"] for m in k.mektup if "düzeldi" in m["konu"]] == ["[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"]


def test_c02_olculemedi_degerlendirilemedi_olarak_yazilir_acik_kalir_her_gun_mesaj_uretmez():
    d, k = a.Defter(), a.Kutu()
    sk = [r for r in a.gozlem_verisi() if r["plant_id"] == a.A_ID]
    for r in sk:
        r["picp80"] = None
    a.izleme_kos(d, z(19, 6, 45), skill=sk, santraller=[a.SANTRALLER[0]]); a.tur(d, k, z(19, 6, 55))
    a.izleme_kos(d, z(20, 6, 45), skill=sk, santraller=[a.SANTRALLER[0]], kosu_modu="A")   # servis modu A: Mod A karnesi yok → ölçülemedi
    r = a.tur(d, k, z(20, 6, 55))
    assert len(k.mektup) == 2 and "[Değerlendirilemedi] Tahmin hatası: Bu hesapta değerlendirilemedi." in k.mektup[1]["metin"]
    assert "Karşılaştırma için yeterli geçerli gün yok. Önceki uyarı kapatılmadı. İlk bildirim 19 Aralık." in k.mektup[1]["metin"]
    # D13.3-12 (D13-15) ile DEĞİŞEN BEKLENTİ: eski konu «[PVQuant] İzleme özeti: açık uyarı yok · 20 Aralık» idi; oysa bu mektubun tek satırı
    # «Değerlendirilemedi … Önceki uyarı kapatılmadı» diyor ve uyarı açık (izleme_aktif). Konu artık genel iddiada bulunmaz.
    assert k.mektup[1]["konu"] == "[PVQuant] İzleme özeti: 1 uyarı değerlendirilemedi · 20 Aralık" and r["izleme_aktif"] == [A_BOZ] and not _duzeldi_var(k)
    assert "açık uyarı yok" not in k.mektup[1]["konu"] + k.mektup[1]["metin"] and "Açık izleme uyarısı yok" not in k.mektup[1]["metin"] + k.mektup[1]["html"]
    a.gun_kos(d, k, 20, range(7, 24))
    for g in (21, 22):                                              # ölçülemedi sürüyor: yeni bilgi yok → yeni mesaj yok, uyarı yine açık
        a.izleme_kos(d, z(g, 6, 45), skill=sk, santraller=[a.SANTRALLER[0]], kosu_modu="A")
        r = a.tur(d, k, z(g, 6, 55))
        assert r["izleme_aktif"] == [A_BOZ] and r["ozet_karar"] == {"isletme": "degisiklik_yok"}
    assert len(k.mektup) == 2
    # ölçüt yeniden ölçülebilir ve hâlâ sınırın üstünde: «Devam ediyor» (yeni alarm değil), ilk bildirim korunur
    a.izleme_kos(d, z(23, 6, 45), skill=sk, santraller=[a.SANTRALLER[0]]); a.tur(d, k, z(23, 6, 55))
    assert "[Devam ediyor] Tahmin hatası" in k.mektup[-1]["metin"] and "İlk bildirim 19 Aralık." in k.mektup[-1]["metin"] and "[Yeni]" not in k.mektup[-1]["metin"]


def test_c03_listeden_gecici_olarak_eksilen_santral_duzeldi_sayilmaz_donunce_suren_olur():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    a.izleme_kos(d, z(20, 6, 45), santraller=a.SANTRALLER[1:])     # GES A bu hesapta YOK (geçici: sorgu/arşiv/senkron)
    r = a.tur(d, k, z(20, 6, 55))
    t = k.mektup[1]["metin"]
    assert t.count("[Değerlendirilemedi]") == 2 and "Santral bu hesapta yer almadı. Önceki uyarı kapatılmadı." in t and t.count("[Devam ediyor]") == 2
    assert "GES A" in t and "aaaaaaaa" not in t                     # ad önceki durumdan taşınır; iç kimlik yazılmaz
    assert set(r["izleme_aktif"]) == {A_BOZ, A_KAP, B_BOZ, B_KAP} and not _duzeldi_var(k)
    assert k.mektup[1]["konu"] == "[PVQuant] 1 santralde 2 izleme uyarısı (yeni yok) · 20 Aralık"
    a.izleme_kos(d, z(21, 6, 45)); a.tur(d, k, z(21, 6, 55))        # GES A geri geldi, uyarı sürüyor
    t = k.mektup[2]["metin"]
    assert t.count("[Devam ediyor]") == 4 and "[Yeni]" not in t and t.count("İlk bildirim 19 Aralık.") == 4


def test_c04_surekli_degerlendirilemeyen_uyari_bir_kez_takipten_cikarilir_duzeldi_denmez():
    d, k = a.Defter(), a.Kutu()
    sk = [r for r in a.gozlem_verisi() if r["plant_id"] == a.B_ID]
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    for i in range(1, ozs.TASIMA_SINIR_HESAP + 3):                  # GES A artık hiç gelmiyor (kalıcı olarak çıkarıldı); GES B de düzeldi
        g = 19 + i
        a.izleme_kos(d, z(g, 6, 45), santraller=a.SANTRALLER[1:], skill=[dict(x, mape=45.0, picp80=0.8) for x in sk])
        a.gun_kos(d, k, g, range(6, 24))
    konular = [m["konu"] for m in k.mektup]
    assert len(k.mektup) == 3 and not any("düzeldi —" in x for x in konular)        # 19: özet · 20: B düzeldi + A değerlendirilemedi · 26: takipten çıkarıldı
    son = k.mektup[-1]["metin"]
    assert k.mektup[-1]["zaman"] == z(19 + ozs.TASIMA_SINIR_HESAP, 6, 55)
    assert son.count(f"Art arda {ozs.TASIMA_SINIR_HESAP} hesapta değerlendirilemedi; uyarı takipten çıkarıldı.") == 2 and son.count("Bu bir düzelme değildir") == 2
    son_durum = json.loads([r for r in d.satirlar if r["job"] == "hizmet_uyari"][-1]["sonuc_json"])
    assert son_durum["aktif"] == [] and son_durum["ozet"]["kapsamlar"]["isletme"]["tasinan"] == {}


def test_c05_duzelme_yalniz_olumlu_kanitla():
    """Uyarının listede olmaması tek başına kanıt değildir: ölçütün ölçüldüğü ve sınır içinde olduğu açıkça okunmalıdır."""
    s_normal = {"bozulma_durum": "normal", "kapsama": {"picp80_durum": "hedefte"}, "artefakt": {"yas_gun": 10}}
    assert ozs._kanit("bozulma", s_normal) == (True, None) and ozs._kanit("kapsama", s_normal) == (True, None) and ozs._kanit("artefakt_yasi", s_normal) == (True, None)
    for kod, s in (("bozulma", None), ("bozulma", {}), ("bozulma", {"bozulma_durum": "olculemedi"}), ("bozulma", {"bozulma_durum": "bozulma"}),
                   ("kapsama", {}), ("kapsama", {"kapsama": {"picp80_durum": "olculemedi"}}), ("kapsama", {"kapsama": {"picp80_durum": "genis"}}),
                   ("artefakt_yasi", {}), ("artefakt_yasi", {"artefakt": None}), ("artefakt_yasi", {"artefakt": {"yas_gun": None}}), ("artefakt_yasi", {"artefakt": {"yas_gun": 400}}),
                   ("bilinmeyen_kod", s_normal)):
        ok, neden = ozs._kanit(kod, s)
        assert ok is False and neden, (kod, s)


def test_c06_tek_duzelme_mesaji_ve_sonrasinda_tekrar_yok():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    a.izleme_kos(d, z(20, 6, 45), skill=a.hepsi_duzelir())
    a.gun_kos(d, k, 20, range(6, 24))
    for g in (21, 22):
        a.izleme_kos(d, z(g, 6, 45), skill=a.hepsi_duzelir()); a.gun_kos(d, k, g, range(0, 24))
    assert [m["konu"] for m in k.mektup][1:] == ["[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"]


def test_c07_eski_tarihli_hesap_yeni_kanit_sayilmaz():
    """Daha ESKİ zaman damgalı bir hesap (geç yazılan satır) karar üretmez: düzeldi demez, yeni özet göndermez."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); a.tur(d, k, z(19, 6, 55))
    eski = a.izleme_hesapla(z(19, 5, 0), skill=a.hepsi_duzelir())    # 05:00 damgalı «temiz» sonuç, satırı 07:10'da yazılmış
    d.ekle("mod_c_izleme", z(19, 7, 10), "ok", eski)
    r = a.tur(d, k, z(19, 7, 55))
    assert r["ozet_karar"] == {"isletme": "eski_hesap"} and len(k.mektup) == 1 and not _duzeldi_var(k)
    assert set(r["izleme_aktif"]) == {A_BOZ, A_KAP, B_BOZ, B_KAP}
