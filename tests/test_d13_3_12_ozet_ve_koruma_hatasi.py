"""D13.3 yama 12 (20.12.2026) — D13-15 (günlük özetin genel «açık uyarı yok» iddiası) ve R16 (koruma hesabı bozulunca yanlış «düzeldi»).

D13-15 (yalnız PVQ_IZLEME_GUNLUK_OZET açıkken): özetin izlediği satırların hepsi kapandığında, özet DIŞINDA açık bir sinyal (anlık yoldaki
kritik uyarı, iş hatası) sürerken özet «İzleme özeti: açık uyarı yok», «Açık izleme uyarısı yok», «İşlem gerekmiyor.» diyordu.
Kabul: konu, HTML ve düz metinde genel iddia YOK; yalnız ilgili satırın kapandığı bildirilir; başka alıcı kapsamına ait santral, uyarı, sayı
ya da durum görünmez; kritik bildirim anında gider. Korunan yollar: gerçek «tümü kapandı», belirsiz durum, başka iş hatası, özet kapalı.

R16 (yalnız PVQ_UYARI_YENI_OLAY açıkken): kapanış kanıtı hesabı ya da geçmiş okuması istisna verirse eski kritik durum korunur, genel
«düzeldi» gitmez, yeni kritik sinyal engellenmez; kanıt geri gelince doğru TEK kapanış. Altı saatlik hatırlatma ve gerçek kapanış sonrası
anlık tekrar korunur.

Dış etki yok: bellek içi jobs_log, sahte posta kutusu, GERÇEK `mod_c_izleme_service.hesapla` ve `hizmet_uyari_service.calistir`."""
from __future__ import annotations

import datetime as dt

import pytest

import d13_arac as a
from d13_arac import h, izl, z
from test_d13_2_11_kritik_duzelme import (A, AD, B, B_KRITIK, BAYRAK, DUZELDI, KR, KRITIK, SAGLIKLI, YALNIZ_B,   # noqa: F401
                                          _ortam, b, cizelge, hesap, koruma, saatlik)

OZET_BAYRAK = "PVQ_IZLEME_GUNLUK_OZET"
B_YAS = "mod_c_izleme|bbbb0000|artefakt_yasi"
SKILL_IMZA = "gece_skill|-|RuntimeError"
GENEL_IDDIALAR = ("açık uyarı yok", "açık izleme uyarısı yok", "işlem gerekmiyor", "aktif uyarı kalmadı")
YENI_OLAY = pytest.mark.parametrize("yeni_olay", ["kapali", "acik"])


@pytest.fixture
def ozet(monkeypatch):
    monkeypatch.setenv(OZET_BAYRAK, "acik")


def karma(t: dt.datetime, a_mod="C", b_yas: int | None = 120, a_var: bool = True) -> dict:
    """GERÇEK üretici: A (a_mod='C' → KRİTİK c_onaysiz_servis) + B (model dosyası b_yas günlük; > 90 → dikkat düzeyinde artefakt_yasi)."""
    modlar = ({A: a_mod} if a_var else {}) | {B: "B"}
    santraller = [{"id": p, "name": AD[p], "kalib_mode": "B"} for p in modlar]
    kosular = [{"plant_id": p, "mode": m, "geri_dusus": None, "run_at": t - dt.timedelta(days=1)} for p, m in modlar.items() if m is not None]
    art = {B: {"created_at": t - dt.timedelta(days=b_yas), "onay_durumu": None, "sha16": None}} if b_yas is not None else {}
    return izl.hesapla(t, santraller, kosular, art, {}, [], [], {})


def _hepsi(m: dict) -> str:
    return (m["konu"] + "\n" + m["metin"] + "\n" + (m.get("html") or "")).casefold()


def _genel_iddia_yok(m: dict):
    metin = _hepsi(m)
    for iddia in GENEL_IDDIALAR:
        assert iddia.casefold() not in metin, (iddia, m["konu"])


# ============================================================================================ D13-15
@YENI_OLAY
def test_o01_kritik_surerken_ozet_satiri_kapaninca_genel_iddia_yok(b, ozet, monkeypatch, yeni_olay):
    """KABUL (D13-15). A'da kritik sürüyor; B'nin model dosyası yaşı uyarısı kapanıyor. Özet YALNIZ B satırının kapandığını bildirir:
    konu, düz metin ve HTML'de «açık uyarı yok», «Açık izleme uyarısı yok», «İşlem gerekmiyor» YOK. Kritik bildirim ilk turda anında gitti;
    kapanış turunda «düzeldi — aktif uyarı kalmadı» mektubu da gitmez. Koruma bayrağı açık ve kapalı iki durumda aynı."""
    monkeypatch.setenv(BAYRAK, yeni_olay)
    k = a.Kutu()
    r = saatlik(b, k, {0: karma, 24: lambda t: karma(t, b_yas=2)}, 25)
    ilk, son = k.mektup[:2], k.mektup[-1]
    assert [m["tur"] for m in ilk] == ["anlik", "ozet"] and ilk[0]["zaman"] == z(19, 6, 55)      # kritik bildirim anında, özeti beklemeden
    assert "[kritik] GES A: Mod C servis edilmiş" in ilk[0]["metin"] and "Model dosyası yaşı" not in ilk[0]["metin"]
    assert son["tur"] == "ozet" and son["zaman"] == z(20, 6, 55)
    assert son["konu"] == "[PVQuant] İzleme özeti: 1 uyarı kapandı · 20 Aralık"
    assert "1 izleme uyarısı kapandı" in son["metin"] and "[Düzeldi] Model dosyası yaşı: Model dosyası yenilendi." in son["metin"]
    assert "Bu özet yalnız aşağıdaki satırın kapandığını bildirir; başka uyarıların durumu hakkında bilgi vermez." in son["metin"]
    assert "1 izleme uyarısı kapandı" in son["html"] and "başka uyarıların durumu hakkında bilgi vermez" in son["html"]
    _genel_iddia_yok(son)
    assert all(m["konu"] != DUZELDI for m in k.mektup) and r[24]["aktif"] == [KRITIK]            # kritik AÇIK: genel düzelme yok
    assert "GES A" not in son["metin"] and "GES A" not in son["html"] and "kritik" not in _hepsi(son).replace("kritik uyarılar ve iş hataları", "")
    # kritik hatırlatmalar 6 saatte bir sürdü (özet onu susturmadı)
    assert [m["zaman"] for m in a.anlik(k)] == [z(19, 6, 55), z(19, 12, 55), z(19, 18, 55), z(20, 0, 55), z(20, 6, 55)]


def test_o02_KUSUR_KAYDI_eski_metin_bugun_uretilmiyor(b, ozet):
    """Eski kanıtın kaydı (yama 11 kodunda bu senaryoda konu «[PVQuant] İzleme özeti: açık uyarı yok · 20 Aralık», başlık «Açık izleme
    uyarısı yok», kutu «İşlem gerekmiyor.» idi; bkz. kanit/01_D13_3/once). Aynı senaryoda bugün üçü de yok."""
    k = a.Kutu()
    saatlik(b, k, {0: karma, 24: lambda t: karma(t, b_yas=2)}, 25)
    son = k.mektup[-1]
    assert son["konu"] != "[PVQuant] İzleme özeti: açık uyarı yok · 20 Aralık"
    assert "Açık izleme uyarısı yok" not in son["metin"] and "İşlem gerekmiyor." not in son["metin"]


def test_o03_gercek_tumu_kapandi_yolu_korunur(b, ozet):
    """KORUNAN YOL. A sağlıklı değerlendirildi (kritik gerçekten kapandı) VE B'nin satırı kapandı → özet gitmez, mevcut TEK «düzeldi — aktif
    uyarı kalmadı» mektubu gider (çift mesaj yok)."""
    k = a.Kutu()
    r = saatlik(b, k, {0: karma, 1: lambda t: karma(t, a_mod="B", b_yas=2)}, 3)
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet", "anlik"] and k.mektup[-1]["konu"] == DUZELDI
    assert r[1]["ozet_karar"] == {"isletme": "tumu_duzeldi_mevcut_mektup"} and r[1]["aktif"] == [] and r[2]["gonderilen"] == 0


def test_o04_belirsiz_kritik_yolu_korunur(b, ozet, koruma):
    """KORUNAN YOL (yama 11, `test_k41` ile aynı beklenti). A sonraki hesapta YOK (kapandığı doğrulanamıyor), B'nin satırı kapandı → ne
    «düzeldi — aktif uyarı kalmadı» ne de genel iddialı özet; olay açık. A doğrulanınca tek «düzeldi»."""
    k = a.Kutu()
    r = saatlik(b, k, {0: karma, 1: lambda t: karma(t, a_var=False, b_yas=2)}, 3)
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"] and r[1]["aktif"] == [KRITIK] and r[1]["dogrulanamayan_kritik"] == 1
    for m in k.mektup:
        _genel_iddia_yok(m)
    r = saatlik(b, k, {3: lambda t: karma(t, a_mod="B", b_yas=2)}, 4, ilk=3)
    assert [m["konu"] for m in k.mektup[2:]] == [DUZELDI] and r[0]["aktif"] == []


def test_o05_degerlendirilemeyen_satir_acik_uyari_yok_demez(b, ozet):
    """Belirsiz durum (özet satırı). B sonraki hesapta yer almıyor → satır «Değerlendirilemedi», uyarı KAPATILMADI. Eski metin bu mektupta da
    «İzleme özeti: açık uyarı yok» / «Açık izleme uyarısı yok» diyordu; artık yalnız değerlendirilemediğini söyler."""
    k = a.Kutu()
    r = saatlik(b, k, {0: lambda t: karma(t, a_mod="B"), 24: lambda t: hesap(t, {A: "B"})}, 25)
    son = k.mektup[-1]
    assert son["tur"] == "ozet" and son["konu"] == "[PVQuant] İzleme özeti: 1 uyarı değerlendirilemedi · 20 Aralık"
    assert "1 izleme uyarısı değerlendirilemedi" in son["metin"] and "Önceki uyarı kapatılmadı." in son["metin"]
    assert "açık uyarı yok" not in _hepsi(son) and "açık izleme uyarısı yok" not in _hepsi(son)
    assert r[24]["izleme_aktif"] == [B_YAS] and all(m["konu"] != DUZELDI for m in k.mektup)


def test_o06_baska_is_hatasi_surerken_ozet_satiri_kapaninca_genel_iddia_yok(b, ozet):
    """KORUNAN YOL + D13-15. Özet dışındaki açık sinyal bir İŞ HATASI: B'nin satırı kapanır, iş hatası penceresinde sürer. Özet yalnız
    satırın kapandığını bildirir; iş hatasının adı, sayısı ya da durumu özete girmez; iş hatası anlık yoldan ayrıca bildirilmiştir."""
    k = a.Kutu()
    saatlik(b, k, {0: lambda t: karma(t, a_mod="B")}, 1)
    b.ekle("gece_skill", z(20, 6, 30), "error", None, "RuntimeError: sentetik")
    r = saatlik(b, k, {24: lambda t: karma(t, a_mod="B", b_yas=2)}, 25, ilk=24)
    anlik, son = a.anlik(k)[-1], a.ozetler(k)[-1]
    assert "1 başarısız iş" in anlik["konu"] and anlik["zaman"] == z(20, 6, 55) and SKILL_IMZA in r[0]["aktif"]
    assert son["konu"] == "[PVQuant] İzleme özeti: 1 uyarı kapandı · 20 Aralık" and "gece_skill" not in _hepsi(son) and "başarısız" not in _hepsi(son)
    _genel_iddia_yok(son)


def test_o07_baska_kapsamin_santrali_uyarisi_sayisi_ve_durumu_gorunmez(b, ozet):
    """İki alıcı kapsamı: «musteri_b» yalnız GES B'yi görür; A'nın kritik uyarısı işletme kanalındadır. B'nin satırı kapanınca müşteri özeti
    yalnız kendi satırının kapandığını söyler: A'nın adı, kritik uyarısı, uyarı sayısı ya da durumu YOK; genel iddia da YOK."""
    kapsamlar = [{"ad": "isletme", "kime": a.KIME}, {"ad": "musteri_b", "kime": "b@ornek.invalid", "secici": lambda s: s["id"] == B}]
    k = a.Kutu()
    saatlik(b, k, {0: karma, 24: lambda t: karma(t, b_yas=2)}, 25, kapsamlar=kapsamlar)
    musteri = [m for m in a.ozetler(k) if m["kime"] == "b@ornek.invalid"]
    assert len(musteri) == 2 and musteri[-1]["konu"] == "[PVQuant] İzleme özeti: 1 uyarı kapandı · 20 Aralık"
    for m in musteri:
        metin = _hepsi(m)
        assert "ges a" not in metin and "aaaa0000" not in metin and "mod c servis" not in metin and "c_onaysiz" not in metin
    _genel_iddia_yok(musteri[-1])
    assert all(m["kime"] == a.KIME for m in a.anlik(k))                                          # kritik anlık mektup yalnız işletmeye


def test_o08_ozet_kapaliyken_eski_davranis(b):
    """KORUNAN YOL. PVQ_IZLEME_GUNLUK_OZET kapalı: özet mektubu yok; iki uyarı anlık yoldan; B kapanınca (A sürerken) mektup yok."""
    k = a.Kutu()
    r = saatlik(b, k, {0: karma, 1: lambda t: karma(t, b_yas=2)}, 3)
    assert [m["tur"] for m in k.mektup] == ["anlik"] and "2 izleme uyarısı" in k.mektup[0]["konu"]
    assert all("ozet" not in x and "ozet_karar" not in x for x in r) and r[1]["aktif"] == [KRITIK]


def test_o09_model_dogrudan_cagri_genel_iddia_yalniz_gercekten_kapaliyken(ozet):
    """Şablon birimi: «Açık izleme uyarısı yok» / «İşlem gerekmiyor.» yalnız bütün satırlar kapanmış VE özet dışında açık sinyal yokken."""
    from pvquant.services import izleme_ozet_service as ozs
    t0, t1 = z(19, 6, 45), z(20, 6, 45)
    once = ozs.ozet_karar(ozs.kapsam_suz(karma(t0, a_mod="B")), None)
    for diger, konu, kutu in ((False, "[PVQuant] İzleme özeti: açık uyarı yok · 20 Aralık", "İşlem gerekmiyor."),
                              (True, "[PVQuant] İzleme özeti: 1 uyarı kapandı · 20 Aralık", ozs._YALNIZ_KAPANAN[0])):
        kr = ozs.ozet_karar(ozs.kapsam_suz(karma(t1, a_mod="B", b_yas=2)), once["durum"], diger_aktif=diger)
        ep = ozs.eposta(kr)
        assert ep["konu"] == konu and kutu in ep["metin"] and kutu in ep["html"] and kr["diger_aktif"] is diger
        assert kr["gonder"] is diger                                                             # tümü kapandı + başka açık yok → özet gitmez


# ============================================================================================ R16
BOZUKLAR = pytest.mark.parametrize("bozuk", ["_izleme_kaniti", "_izleme_gecmisi", "_yeni_olay", "_yeni_olay_is_hatalari"])


def _boz(monkeypatch, ad):
    ozgun = getattr(h, ad)

    def patla(*args, **kw):
        raise ValueError("sentetik hata")
    monkeypatch.setattr(h, ad, patla)
    return lambda: monkeypatch.setattr(h, ad, ozgun)


@BOZUKLAR
@pytest.mark.parametrize("orta", ["santral_yok", "saglikli"])
def test_r01_koruma_bozulunca_kritik_durum_korunur_kanit_gelince_tek_kapanis(b, koruma, monkeypatch, capsys, bozuk, orta):
    """KABUL (R16). 06.55 A kritik bildirildi · 07.55 koruma hesabı / geçmiş okuması İSTİSNA verir (A o hesapta yok ya da sağlıklı) →
    «düzeldi» GİTMEZ, A açık taşınır, tekilleme ve olay kaydı korunur, hata günlükte ve iş kaydında görünür · 08.55 koruma düzeldi: A
    sağlıklı değerlendirilmiş hesapla TEK «düzeldi»."""
    k = a.Kutu()
    r0 = saatlik(b, k, {0: KR}, 1)
    duzelt = _boz(monkeypatch, bozuk)
    r1 = saatlik(b, k, {1: YALNIZ_B if orta == "santral_yok" else SAGLIKLI}, 2, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni")] and r1[0]["durum"] == "ok" and r1[0]["gonderilen"] == 0
    assert r1[0]["aktif"] == [KRITIK] and r1[0]["izleme_aktif"] == [KRITIK] and r1[0]["yeni_olay_hata"] == "ValueError"
    assert r1[0]["dogrulanamayan_kritik"] == 1 and r1[0]["gonderim"] == r0[0]["gonderim"] and r1[0]["ilk"] == r0[0]["ilk"]
    assert r1[0]["olay"]["izleme"][KRITIK]["s"] == r0[0]["olay"]["izleme"][KRITIK]["s"] and r1[0]["olay"]["izleme"][KRITIK]["n"] == "koruma_hatasi"
    assert "[hizmet_uyari][yeni_olay_hata] ValueError" in capsys.readouterr().out
    duzelt()
    r2 = saatlik(b, k, {2: SAGLIKLI}, 4, ilk=2)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 08:55", "duzeldi")] and r2[0]["aktif"] == [] and r2[1]["gonderilen"] == 0
    assert "yeni_olay_hata" not in r2[0] and "dogrulanamayan_kritik" not in r2[0]


@BOZUKLAR
def test_r02_koruma_bozukken_yeni_kritik_sinyal_engellenmez(b, koruma, monkeypatch, bozuk):
    """Koruma bozukken B'de YENİ bir kritik uyarı doğar (A o hesapta yok): B'nin uyarısı aynı turda bildirilir; A açık kalır; «düzeldi» yok."""
    k = a.Kutu()
    saatlik(b, k, {0: KR}, 1)
    _boz(monkeypatch, bozuk)
    r = saatlik(b, k, {1: lambda t: hesap(t, {B: "C"})}, 2, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "yeni")] and "[kritik] GES B: Mod C servis edilmiş" in k.mektup[-1]["metin"]
    assert sorted(r[0]["aktif"]) == sorted([KRITIK, B_KRITIK]) and r[0]["durum"] == "uyari_gonderildi"


@BOZUKLAR
def test_r03_koruma_bozukken_alti_saatlik_hatirlatma_korunur(b, koruma, monkeypatch, bozuk):
    """Koruma altı tur boyunca bozuk, A kritik sinyali sürüyor: ilk bildirimden 6 saat sonra OLAĞAN hatırlatma gider (ilk bildirim zamanı
    korunur); arada mektup yok. Sinyal sürerken taşınan kayıt yok → `dogrulanamayan_kritik` yazılmaz."""
    k = a.Kutu()
    saatlik(b, k, {0: KR}, 1)
    _boz(monkeypatch, bozuk)
    r = saatlik(b, k, {}, 7, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 12:55", "hatirlatma")] and "hatırlatma (ilk: 19.12 06:55 UTC)" in k.mektup[-1]["metin"]
    assert all(x["aktif"] == [KRITIK] and "dogrulanamayan_kritik" not in x and x["yeni_olay_hata"] == "ValueError" for x in r)


def test_r04_gercek_kapanistan_sonra_donen_olay_koruma_bozukken_de_aninda_bildirilir(b, koruma, monkeypatch):
    """06.55 kritik · 07.55 doğrulanmış kapanış («düzeldi», kapanış KAYDI yazıldı) · 08.55 kritik geri döndü ve koruma o turda bozuk:
    kapanış kayıttan okunur → 6 saat beklenmeden «yeniden oluştu». Kayıt tüketilir: sonraki sağlam turda aynı olay yinelenmez."""
    k = a.Kutu()
    saatlik(b, k, {0: KR, 1: SAGLIKLI}, 2)
    duzelt = _boz(monkeypatch, "_izleme_kaniti")
    r = saatlik(b, k, {2: KR}, 3, ilk=2)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi"), ("19 08:55", "yeniden")]
    assert r[0]["olay"]["kapali"] == {} and r[0]["olay"]["seviye"][KRITIK] == "kritik"
    duzelt()
    r = saatlik(b, k, {}, 5, ilk=3)
    assert len(k.mektup) == 3 and all(x["gonderilen"] == 0 and x["aktif"] == [KRITIK] for x in r)


def test_r05_koruma_bozukken_kritik_olmayan_uyari_eski_davranista(b, koruma, monkeypatch):
    """Sınır (yama 11 kapsamıyla aynı): düzeyi «dikkat» olarak KAYITLI anlık yol uyarısı koruma bozukken de açık tutulmaz (eski davranış:
    sinyal kaybolunca «düzeldi»). Yalnız kritik (ya da düzeyi hiç kaydedilmemiş) uyarı taşınır."""
    k = a.Kutu()
    r0 = saatlik(b, k, {0: lambda t: karma(t, a_mod="B")}, 1)
    assert r0[0]["olay"]["izleme"][B_YAS]["k"] is False
    _boz(monkeypatch, "_izleme_kaniti")
    r = saatlik(b, k, {1: lambda t: karma(t, a_mod="B", b_yas=2)}, 2, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi")] and r[0]["aktif"] == [] and r[0]["yeni_olay_hata"] == "ValueError"


def test_r06_koruma_ilk_acildigi_turda_bozulursa_duzeyi_bilinmeyen_uyari_tasinir(b, monkeypatch):
    """Koruma kapalıyken A kritik bildirildi (olay kaydı yok). Koruma açıldığı İLK turda bozulur ve A o hesapta yok: düzeyi kayıtlı olmayan
    izleme uyarısı kritik OLABİLİR → açık taşınır, «düzeldi» yok. Kayıt yazılmaz; sonraki sağlam tur kaynak hesabı geçmişten çözer ve A
    sağlıklı değerlendirilince tek «düzeldi» gider."""
    k = a.Kutu()
    saatlik(b, k, {0: KR}, 1)
    monkeypatch.setenv(BAYRAK, "acik")
    duzelt = _boz(monkeypatch, "_izleme_gecmisi")
    r = saatlik(b, k, {1: YALNIZ_B}, 2, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni")] and r[0]["aktif"] == [KRITIK] and "olay" not in r[0] and r[0]["dogrulanamayan_kritik"] == 1
    duzelt()
    r = saatlik(b, k, {2: YALNIZ_B, 3: SAGLIKLI}, 4, ilk=2)
    assert r[0]["aktif"] == [KRITIK] and r[0]["olay"]["izleme"][KRITIK]["n"] == "santral_yok"
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 09:55", "duzeldi")]


def test_r07_koruma_kapaliyken_hata_yolu_hic_calismaz(b, monkeypatch):
    """Varsayılan (koruma KAPALI): yama 12'nin R16 kodu hiç çalışmaz; işlevler bozuk olsa bile taban davranışı aynen (yanlış «düzeldi» dahil)."""
    for ad in ("_izleme_kaniti", "_izleme_gecmisi", "_yeni_olay", "_yeni_olay_is_hatalari", "_koruma_hatasinda_tasi", "_olay_tasi"):
        _boz(monkeypatch, ad)
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: YALNIZ_B}, 2)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi")]
    assert all("olay" not in x and "yeni_olay_hata" not in x and "dogrulanamayan_kritik" not in x for x in r)


def test_r08_guvenli_tasima_da_bozulursa_en_tutucu_yol(b, koruma, monkeypatch, capsys):
    """Güvenli taşımanın kendi hesabı da bozulursa (burada düzey okuması): önceki bütün izleme imzaları açık taşınır; «düzeldi» yok, yeni
    olay zorlanmaz, iş düşmez. A ve B kritik bildirildi; bozuk turda yalnız B'nin sinyali var."""
    k = a.Kutu()
    saatlik(b, k, {0: lambda t: hesap(t, {A: "C", B: "C"})}, 1)
    _boz(monkeypatch, "_izleme_kaniti")
    _boz(monkeypatch, "_seviye")
    r = saatlik(b, k, {1: lambda t: hesap(t, {B: "C"})}, 2, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni")] and sorted(r[0]["aktif"]) == sorted([KRITIK, B_KRITIK]) and r[0]["durum"] == "ok"
    assert r[0]["dogrulanamayan_kritik"] == 1 and capsys.readouterr().out.count("[hizmet_uyari][yeni_olay_hata]") == 2
