"""D13.2 yama 11 (20.12.2026) — KRİTİK izleme uyarısında «düzeldi» yalnız DOĞRULANMIŞ kapanışla (PVQ_UYARI_YENI_OLAY içinde; varsayılan KAPALI).

D13.1 teslimindeki R4 (bağımsız incelemenin `kanit/kontrol131.py` örneği) depo test düzenine taşındı: o betik ÇALIŞTIRILMADI; sahte SQL
yanıtı yerine d13_arac.Defter ve GERÇEK TimescaleDB'deki jobs_log kopyası, sahte kapsama yardımcısı yerine gerçek
`mod_c_izleme_service.hesapla` kullanılır. Zincirin tamamı sınanır: gerçek izleme hesabı → jobs_log.sonuc_json → `hizmet_uyari_service.calistir`
kararı → (sahte) posta.

Kusur (yama 10 durumunda, koruma AÇIKKEN de; tabanda da var): kritik uyarı (c_onaysiz_servis) verilen A santrali sonraki hesapta YOKSA
— yalnız başka bir santral (B) değerlendirildiyse, ya da ilk 8 hanesi A ile aynı olan C değerlendirildiyse, ya da hesap boş / eksik / eski
damgalıysa — eski yol «düzeldi — aktif uyarı kalmadı» mektubunu gönderir. Yama 08 bunu kapanış kanıtı SAYMAZ ama mektubu da ENGELLEMEZ;
ayrıca kanıtı kimliğin ilk 8 hanesiyle aradığı için C'nin sağlıklı sonucunu A'nın kapanışı sayar ve A dönünce sahte «yeniden oluştu» der.

Koruma açıkken (kabul):
- kapanış da yeniden oluşma kararı da AYNI kanıta dayanır: daha YENİ ve geçerli bir hesapta AYNI santral (TAM kimlik özeti) güvenilir
  biçimde değerlendirilmiş VE kritik koşul giderilmiş. Kanıt yoksa olay AÇIK kalır: «düzeldi» ve «aktif uyarı kalmadı» denmez;
- eksik gözlem yeni kritik alarm ya da sürekli hatırlatma ÜRETMEZ; ilk bildirimin 6 saatlik hatırlatma süresi korunur, süre dolduğunda
  sinyal hâlâ geliyorsa olağan hatırlatma gider;
- doğrulanmış kapanıştan sonra aynı kritik olay 6 saat dolmadan dönerse HEMEN bildirilir (yama 08 kuralı, artık aynı kanıtla);
- başka bir olayın (iş hatası, başka santral) kapanması, doğrulanamayan kritik olay açıkken «düzeldi» mektubu tetiklemez;
- belirsiz eski kayıt (kaynağı bulunamayan) kendiliğinden EŞLENMEZ; tam kimlik ve alıcı adresi durum kaydına ve mektuba yazılmaz.
Üreticinin kodları, düzeyleri, eşikleri ve imza sözleşmesi (iş|santral8|kod) DEĞİŞMEZ. Koruma kapalıyken hiçbir şey değişmez."""
from __future__ import annotations

import datetime as dt
import json

import pytest

import d13_arac as a
from d13_arac import h, izl, z
from test_d13_1_09_santral_ayrimi import _Bellek, _Gercek
from test_d13_d_cift_gonderim import _db_var, calisan, iki_calisan

A = "aaaa0000-0000-4000-8000-000000000001"
B = "bbbb0000-0000-4000-8000-000000000002"
C = "aaaa0000-0000-4000-8000-000000000003"   # A ile ilk 8 hanesi AYNI, tam kimliği FARKLI
AD = {A: "GES A", B: "GES B", C: "GES C"}
KRITIK = "mod_c_izleme|aaaa0000|c_onaysiz_servis"
B_KRITIK = "mod_c_izleme|bbbb0000|c_onaysiz_servis"
SKILL_IMZA = "gece_skill|-|RuntimeError"
DUZELDI = "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"
BAYRAK = "PVQ_UYARI_YENI_OLAY"
TUM_BAYRAKLAR = ("PVQ_IZLEME_GUNLUK_OZET", "PVQ_UYARI_KILIT", "PVQ_UYARI_IS_DUZELME_KANITI", "PVQ_UYARI_TESLIM_DURUMU", "PVQ_UYARI_KRITIK_KONU", BAYRAK)
BAS = z(19, 6, 55)   # ilk bildirim turu (izleme hesabı 10 dakika önce: 06.45 UTC)
OZET = pytest.mark.parametrize("ozet", ["kapali", "acik"])


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    for ad in TUM_BAYRAKLAR:
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")   # yalnız «yapılandırıldı» denetimi; gönderim sahte kutuya gider, ağ YOK


@pytest.fixture
def koruma(monkeypatch):
    monkeypatch.setenv(BAYRAK, "acik")


@pytest.fixture(params=["bellek", pytest.param("gercek_db", marks=pytest.mark.skipif(not _db_var(), reason="test DB yok (CI'da koşar)"))])
def o(request):
    """Aynı senaryo gövdesi hem bellek içi defterde hem GERÇEK TimescaleDB'deki jobs_log kopyasında (jsonb, timestamptz, uuid) koşar."""
    ort = _Bellek() if request.param == "bellek" else _Gercek()
    yield ort
    ort.kapat()


@pytest.fixture
def b():
    return _Bellek()


# ------------------------------------------------------------------ sentetik izleme hesabı (GERÇEK hesapla ile)
def hesap(t: dt.datetime, modlar: dict, *, onay=(), hatalar=()) -> dict:
    """modlar = {santral tam kimliği: son 7 günde servis edilen mod}. 'C' servis edilmiş + onay kaydı açık değil → üreticinin KRİTİK
    uyarısı (c_onaysiz_servis). Mod None = santral listede ama son 7 günde hiç servis kaydı yok. Hesapta yer almayan santral o hesapta
    DEĞERLENDİRİLMEMİŞTİR."""
    santraller = [{"id": p, "name": AD[p], "kalib_mode": "B"} for p in modlar]
    kosular = [{"plant_id": p, "mode": m, "geri_dusus": None, "run_at": t - dt.timedelta(days=1)} for p, m in modlar.items() if m is not None]
    return izl.hesapla(t, santraller, kosular, {}, {p: {"durum": "acik", "artefakt_sha16": None} for p in onay}, [], list(hatalar), {})


def KR(t):
    return hesap(t, {A: "C", B: "B"})          # A kritik, B sağlıklı


def SAGLIKLI(t):
    return hesap(t, {A: "B", B: "B"})          # A değerlendirildi; kritik koşul yok


def YALNIZ_B(t):
    return hesap(t, {B: "B"})                  # A bu hesapta YOK


def YALNIZ_C(t):
    return hesap(t, {C: "B"})                  # yalnız C (A ile aynı ilk 8 hane) değerlendirildi, sağlıklı


def _sil(ham: dict, *anahtarlar) -> dict:
    return {k: v for k, v in ham.items() if k not in anahtarlar}


def _girdi_eksik(t):
    ham = SAGLIKLI(t)
    for s in ham["santraller"]:
        if s["id"] == A:
            del s["servis_modlari_7g"]          # A listede ama değerlendirmesi eksik: koşulun giderildiği OKUNAMIYOR
    return ham


def _celiskili(t):
    ham = KR(t)
    ham["uyarilar"] = []                        # A'nın girdisi koşulun SÜRDÜĞÜNÜ gösteriyor, uyarı listesi boş: belirsiz sonuç
    return ham


GUVENILMEZ = {
    "bilinmeyen_sonuc": lambda t: None,                                   # sonucu okunamayan satır (sonuc_json NULL)
    "bos_hesap": lambda t: hesap(t, {}),                                  # hiç santral değerlendirmeyen hesap, uyarı listesi boş
    "santral_listesi_yok": lambda t: _sil(SAGLIKLI(t), "santraller"),
    "uyari_listesi_yok": lambda t: _sil(SAGLIKLI(t), "uyarilar"),
    "damgasiz_hesap": lambda t: _sil(SAGLIKLI(t), "hesap_zamani"),
    "eski_damgali_hesap": lambda t: SAGLIKLI(z(18, 6, 45)),               # sağlıklı ama damgası uyarının görüldüğü hesaptan ESKİ
    "ayni_damgali_hesap": lambda t: SAGLIKLI(z(19, 6, 45)),               # uyarının görüldüğü hesapla AYNI damga, farklı içerik
    "santral_hesapta_yok": YALNIZ_B,
    "ayni_kisa_kodlu_baska_santral": YALNIZ_C,
    "santral_girdisi_eksik": _girdi_eksik,
    "servis_kaydi_hic_yok": lambda t: hesap(t, {A: None, B: "B"}),         # A listede, ama son 7 günde servis gözlemi BOŞ: koşulun bittiği söylenemez
    "celiskili_sonuc": _celiskili,
}


def saatlik(ort, k, hesaplar: dict, tur_sayisi: int, bas: dt.datetime = BAS, ilk: int = 0, **ek) -> list[dict]:
    """Saatlik bildirim turları (worker'daki :55 işi). hesaplar = {tur no: t → izleme sonucu}; sonuç o turdan 10 dakika önce yazılır
    (worker'daki 06.45 işi gibi). Döner: turların sonuç sözlükleri."""
    out = []
    for n in range(ilk, tur_sayisi):
        t = bas + dt.timedelta(hours=n)
        if n in hesaplar:
            th = t - dt.timedelta(minutes=10)
            ort.ekle("mod_c_izleme", th, "ok", hesaplar[n](th))
        out.append(ort.tur(k, t, **ek))
    return out


def _tur(m: dict) -> str:
    if m["tur"] == "ozet":
        return "ozet"
    if m["konu"] == DUZELDI:
        return "duzeldi"
    g = m["metin"]
    for ad, iz in (("yeniden", "| yeniden oluştu"), ("baska_santral", "| yeni (aynı kısa kodu taşıyan başka bir santral)"), ("hatirlatma", "| hatırlatma"), ("yeni", "| yeni")):
        if iz in g:
            return ad
    return "?"


def cizelge(k) -> list[tuple]:
    return [(m["zaman"].strftime("%d %H:%M"), _tur(m)) for m in k.mektup]


def _iddia_yok(k):
    """Hiçbir mektup «düzeldi» / «aktif uyarı kalmadı» / «açık uyarı yok» demiyor."""
    for m in k.mektup:
        metin = m["konu"] + "\n" + m["metin"]
        assert "düzeldi" not in metin.replace("tümü düzelince tek «düzeldi» mektubu gelir", "") and "aktif uyarı kalmadı" not in metin, m["konu"]
        assert "açık uyarı yok" not in metin and "Açık izleme uyarısı yok" not in metin, m["konu"]


# ============================================================================================ 0) koruma KAPALI: eski davranış aynen
def test_k00_KUSUR_koruma_kapaliyken_santrali_eksilen_kritik_uyari_duzeldi_alir(b):
    """Taban davranışı (bütün bayraklar kapalı; yama 11 DEĞİŞTİRMEZ): A hesapta yokken «düzeldi» gider, A dönünce 6 saat susar."""
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: YALNIZ_B, 2: KR}, 3)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi")]
    assert [x["durum"] for x in r] == ["uyari_gonderildi", "duzeldi", "ok"] and all("olay" not in x and "dogrulanamayan_kritik" not in x for x in r)


# ============================================================================================ 1) R4: santral hesapta yok / yalnız aynı kısa kodlu santral
@OZET
@pytest.mark.parametrize("orta", ["santral_hesapta_yok", "ayni_kisa_kodlu_baska_santral"])
def test_k10_kisa_aralik_dogrulanmayan_kapanis_duzeldi_uretmez(o, koruma, monkeypatch, ozet, orta):
    """İnceleme tablosu, kısa aralıklı yeniden hesap (dayanıklılık): 06.55 kritik bildirildi · 07.55 A hesapta YOK (yalnız B ya da yalnız C)
    · 08.55 A aynı kritik koşulla döndü. Beklenen: «düzeldi» YOK, olay açık, A dönünce yeni mektup YOK (sahte yeniden açılma yok),
    ilk bildirimden 6 saat sonra (12.55) olağan hatırlatma."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(o, k, {0: KR, 1: GUVENILMEZ[orta], 2: KR}, 7)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 12:55", "hatirlatma")]
    assert [x["durum"] for x in r] == ["uyari_gonderildi", "ok", "ok", "ok", "ok", "ok", "uyari_gonderildi"]
    assert all(x["aktif"] == [KRITIK] for x in r) and r[1]["gonderilen"] == 0 and r[2]["gonderilen"] == 0
    assert r[1]["dogrulanamayan_kritik"] == 1 and "dogrulanamayan_kritik" not in r[2]          # A döndü: olay yine GÖZLENİYOR
    assert r[1]["olay"]["kapali"] == {} and r[2]["olay"]["kapali"] == {}                       # kapanış kanıtı da kaydedilmedi (aynı kanıt)
    assert "hatırlatma (ilk: 19.12 06:55 UTC)" in k.mektup[-1]["metin"] and "[kritik] GES A: Mod C servis edilmiş" in k.mektup[-1]["metin"]
    _iddia_yok(k)


@OZET
def test_k11_olumlu_kontrol_dogrulanmis_kapanis_duzeldi_ve_hemen_yeniden_bildirim(o, koruma, monkeypatch, ozet):
    """İnceleme tablosunun 1. satırı (KORUNUR): A gerçekten sağlıklı değerlendirildi (B de var) → tek «düzeldi»; bir saat sonra dönen
    kritik olay 6 saat beklemeden «yeniden oluştu» diye bildirilir."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(o, k, {0: KR, 1: SAGLIKLI, 2: KR}, 3)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi"), ("19 08:55", "yeniden")]
    assert r[1]["aktif"] == [] and r[1]["olay"]["kapali"] == {KRITIK: z(19, 7, 55).isoformat()} and "dogrulanamayan_kritik" not in r[1]
    assert "önceki bildirim: 19.12 06:55 UTC; arada kapandığı doğrulandı" in k.mektup[-1]["metin"]


@OZET
@pytest.mark.parametrize("orta,beklenen_son", [
    ("santral_hesapta_yok", [("21 06:55", "hatirlatma")]),
    ("ayni_kisa_kodlu_baska_santral", [("21 06:55", "hatirlatma")]),
    ("saglikli", [("20 06:55", "duzeldi"), ("21 06:55", "yeni")]),
])
def test_k12_gunluk_hesap_saatlik_bildirim(b, koruma, monkeypatch, ozet, orta, beklenen_son):
    """İnceleme tablosu, olağan düzen: günde bir hesap (06.45 UTC), saatte bir bildirim turu; 19 Aralık kritik · 20 Aralık orta hesap ·
    21 Aralık kritik yeniden. A hesapta yokken 20 Aralık'ta «düzeldi» gitmez, gün boyu HİÇBİR mektup gitmez (eksik gözlemden alarm ya da
    hatırlatma yok); 21 Aralık'ta sinyal geri gelince, süresi dolmuş olağan HATIRLATMA gider (yeni olay değil). Olumlu kontrolde 20 Aralık
    «düzeldi», 21 Aralık yeni bildirim."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 24: SAGLIKLI if orta == "saglikli" else GUVENILMEZ[orta], 48: KR}, 50)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 12:55", "hatirlatma"), ("19 18:55", "hatirlatma"), ("20 00:55", "hatirlatma")] + beklenen_son
    if orta != "saglikli":
        assert all(x["aktif"] == [KRITIK] and x["gonderilen"] == 0 and x["dogrulanamayan_kritik"] == 1 for x in r[24:48])
        assert "hatırlatma (ilk: 19.12 06:55 UTC)" in k.mektup[-1]["metin"]                    # olay AYNI olay: ilk bildirim zamanı korunur
        _iddia_yok(k)
    else:
        assert all(x["aktif"] == [] for x in r[24:48]) and "| yeni" in k.mektup[-1]["metin"]


# ============================================================================================ 2) güvenilmez sonuçların hepsi
@OZET
@pytest.mark.parametrize("ad", list(GUVENILMEZ))
def test_k13_guvenilmez_sonuc_olumlu_kapanis_cikarmaz(b, koruma, monkeypatch, ozet, ad):
    """Eski, geçersiz, boş, eksik ya da belirsiz sonuç ve santralin değerlendirilmemesi kapanış DEĞİLDİR: «düzeldi» yok, olay açık, A
    dönünce yeni kritik alarm yok, 6 saat dolunca (sinyal sürüyorsa) olağan hatırlatma."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: GUVENILMEZ[ad], 2: KR}, 7)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 12:55", "hatirlatma")], ad
    assert all(x["aktif"] == [KRITIK] for x in r) and r[1]["durum"] == "ok" and r[1]["gonderilen"] == 0, ad
    assert r[1]["olay"]["kapali"] == {} and r[1]["dogrulanamayan_kritik"] == 1, ad
    _iddia_yok(k)


@OZET
@pytest.mark.parametrize("ad,orta", [
    ("yalniz_a_saglikli_uyari_listesi_bos", lambda t: hesap(t, {A: "B"})),                    # geçerli hesap, uyarı listesi BOŞ, A değerlendirildi
    ("onay_kaydi_acildi", lambda t: hesap(t, {A: "C", B: "B"}, onay=[A])),                    # Mod C sürüyor ama onay kaydı artık açık
    ("mod_c_servisi_bitti", SAGLIKLI),
])
def test_k14_olumlu_kanitla_kapanis(b, koruma, monkeypatch, ozet, ad, orta):
    """Olumlu kontrol: daha yeni ve geçerli hesapta AYNI santral değerlendirilmiş ve koşul giderilmiş → tek «düzeldi»."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: orta}, 4)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi")], ad
    assert r[1]["durum"] == "duzeldi" and r[1]["aktif"] == [] and all(x["gonderilen"] == 0 for x in r[2:]), ad


@OZET
def test_k15_ayni_hesabin_yeniden_taranmasi(b, koruma, monkeypatch, ozet):
    """Aynı hesap tekrarı: tek hesap 13 tur boyunca yeniden taranır → yalnız 6 saatlik hatırlatmalar; kapanış ya da yeni olay yok."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(b, k, {0: KR}, 13)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 12:55", "hatirlatma"), ("19 18:55", "hatirlatma")]
    assert all(x["aktif"] == [KRITIK] and "dogrulanamayan_kritik" not in x for x in r)


# ============================================================================================ 3) karma olay: başka olayın kapanması
@OZET
def test_k16_baska_olayin_kapanmasi_yanlis_duzeldi_tetiklemez(b, koruma, monkeypatch, ozet):
    """06.55 A kritik · 07.55 A hesapta yok (açık kalır) · 08.30 başka bir iş hatası (08.55 bildirilir), 10.55'te penceresinden çıkar.
    Yama 10'da bu an ikinci bir «düzeldi — aktif uyarı kalmadı» üretir. Beklenen: doğrulanamayan kritik olay açıkken HİÇBİR «düzeldi» yok;
    13.45'te A sağlıklı değerlendirilince TEK «düzeldi»."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: YALNIZ_B}, 2)
    b.ekle("gece_skill", z(19, 8, 30), "error", None, "RuntimeError: karne yazılamadı")
    r += saatlik(b, k, {7: SAGLIKLI}, 9, ilk=2)
    assert [(m["zaman"].strftime("%d %H:%M"), m["konu"]) for m in k.mektup] == [
        ("19 06:55", "[PVQuant uyarı] 1 izleme uyarısı (19.12 06:55 UTC)"), ("19 08:55", "[PVQuant uyarı] 1 başarısız iş (19.12 08:55 UTC)"), ("19 13:55", DUZELDI)]
    assert r[2]["aktif"] == [SKILL_IMZA, KRITIK] and r[4]["aktif"] == [KRITIK] and r[4]["durum"] == "ok"   # iş hatası kapandı: «düzeldi» YOK
    assert all(x["dogrulanamayan_kritik"] == 1 for x in r[1:7]) and r[7]["durum"] == "duzeldi" and r[8]["gonderilen"] == 0


def test_k17_iki_kritik_olaydan_biri_dogrulanamazsa_duzeldi_yok(b, koruma):
    """A ve B kritik. B'nin kapandığı doğrulandı, A hesapta yok → «düzeldi» yok. Sonra A da doğrulanınca tek «düzeldi»."""
    k = a.Kutu()
    r = saatlik(b, k, {0: lambda t: hesap(t, {A: "C", B: "C"}), 1: YALNIZ_B, 2: SAGLIKLI}, 4)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 08:55", "duzeldi")]
    assert r[0]["aktif"] == [KRITIK, B_KRITIK] and r[1]["aktif"] == [KRITIK] and r[1]["olay"]["kapali"] == {B_KRITIK: z(19, 7, 55).isoformat()}


@OZET
def test_k18_veri_eksikliginden_sonra_dogrulanan_kapanis_ve_hemen_yeniden_bildirim(o, koruma, monkeypatch, ozet):
    """06.55 kritik · 07.55 A hesapta yok (açık) · 08.55 A sağlıklı değerlendirildi → TEK «düzeldi» · 09.55 kritik yeniden → ilk bildirimin
    üzerinden 3 saat geçmişken HEMEN bildirilir (gerçek kapanıştan sonra dönen olay)."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    k = a.Kutu()
    r = saatlik(o, k, {0: KR, 1: YALNIZ_B, 2: SAGLIKLI, 3: KR}, 5)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 08:55", "duzeldi"), ("19 09:55", "yeniden")]
    assert r[2]["aktif"] == [] and r[4]["gonderilen"] == 0


def test_k19_eksik_gozlem_alarm_hatirlatma_ya_da_buyuyen_durum_uretmez(b, koruma):
    """A 30 saat boyunca hiçbir hesapta yok (her gün yeni hesap, yalnız B): tek mektup ilk bildirimdir; durum kaydı büyümez."""
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: YALNIZ_B, 24: YALNIZ_B}, 31)
    assert cizelge(k) == [("19 06:55", "yeni")]
    assert all(x["aktif"] == [KRITIK] and x["gonderilen"] == 0 and x["dogrulanamayan_kritik"] == 1 for x in r[1:])
    assert len(json.dumps(r[-1]["olay"])) == len(json.dumps(r[1]["olay"])) < 500 and r[-1]["gonderim"] == r[0]["gonderim"] and r[-1]["ilk"] == r[0]["ilk"]


def test_k20_sinirli_saklama_duzeldi_demeden_birakir(b, koruma, monkeypatch):
    """Santral kalıcı olarak hesaptan çıktıysa olay sonsuza dek açık tutulmaz: DOGRULANAMAYAN_AZAMI_GUN sonra «düzeldi» DENMEDEN bırakılır
    (iş kaydında görünür). Bırakıldığı turda da «düzeldi» mektubu gitmez; sonrasında başka olayların olağan «düzeldi» mektubu yeniden çalışır."""
    k = a.Kutu()
    saatlik(b, k, {0: KR, 1: YALNIZ_B}, 2)
    r = None
    for gun in range(1, h.DOGRULANAMAYAN_AZAMI_GUN + 2):                                       # günde bir hesap (yalnız B) ve bir tur
        t = BAS + dt.timedelta(days=gun, hours=1)
        b.ekle("mod_c_izleme", t - dt.timedelta(minutes=10), "ok", YALNIZ_B(t - dt.timedelta(minutes=10)))
        r = b.tur(k, t)
        if gun <= h.DOGRULANAMAYAN_AZAMI_GUN:
            assert r["aktif"] == [KRITIK] and r["dogrulanamayan_kritik"] == 1 and "dogrulanamayan_birakilan" not in r, gun
    assert r["aktif"] == [] and r["dogrulanamayan_birakilan"] == 1 and r["durum"] == "ok" and r["gonderilen"] == 0 and "dogrulanamayan_kritik" not in r
    assert cizelge(k) == [("19 06:55", "yeni")]                                                # 36 günde tek mektup; bırakılırken «düzeldi» yok
    t = BAS + dt.timedelta(days=h.DOGRULANAMAYAN_AZAMI_GUN + 1, hours=2)
    b.ekle("gece_skill", t - dt.timedelta(minutes=25), "error", None, "RuntimeError: karne yazılamadı")
    for s in range(4):
        r = b.tur(k, t + dt.timedelta(hours=s))
    assert [m["konu"] for m in k.mektup[1:]] == [f"[PVQuant uyarı] 1 başarısız iş ({t:%d.%m %H:%M} UTC)", DUZELDI] and KRITIK not in json.dumps(r)


# ============================================================================================ 4) koruma açılışı, kapatma, hata
def test_k21_koruma_acilisi_etkin_olayi_yinelemez_ve_sonraki_eksikligi_yakalar(b, monkeypatch):
    """Koruma, kritik uyarı ESKİ yoldan bildirildikten sonra açılır ve olay sürmektedir: açılış turunda yinelenen mektup yok; sonraki
    hesapta A yoksa «düzeldi» yok."""
    k = a.Kutu()
    saatlik(b, k, {0: KR}, 1)
    monkeypatch.setenv(BAYRAK, "acik")
    r = saatlik(b, k, {2: YALNIZ_B, 3: KR}, 7, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 12:55", "hatirlatma")] and all(x["aktif"] == [KRITIK] for x in r)


@pytest.mark.parametrize("orta", ["santral_hesapta_yok", "ayni_kisa_kodlu_baska_santral", "bos_hesap"])
def test_k22_koruma_tam_eksik_hesabin_goruldugu_turda_acilirsa_da_duzeldi_yok(o, monkeypatch, orta):
    """Açılış turu = A'nın eksildiği hesabın ilk görüldüğü tur. Olayın kaynağı (uyarıyı üreten hesap) jobs_log'dadır: düzeyi ve santralin
    TAM kimlik özeti oradan okunur; kanıt yoksa olay açık kalır."""
    k = a.Kutu()
    saatlik(o, k, {0: KR}, 1)                                                                  # koruma KAPALI: eski yoldan bildirildi
    monkeypatch.setenv(BAYRAK, "acik")
    r = saatlik(o, k, {1: GUVENILMEZ[orta], 2: KR}, 7, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 12:55", "hatirlatma")] and all(x["aktif"] == [KRITIK] for x in r)
    assert r[0]["dogrulanamayan_kritik"] == 1


def test_k23_koruma_acilis_turunda_dogrulanan_kapanis(o, monkeypatch):
    """Açılış turunda A daha yeni, geçerli hesapta sağlıklı değerlendirilmiş: kaynak hesap jobs_log'dan çözülür → doğrulanmış «düzeldi»;
    bir saat sonra dönen kritik olay hemen bildirilir (kapanış ve yeniden oluşma aynı kanıta dayanır)."""
    k = a.Kutu()
    saatlik(o, k, {0: KR}, 1)
    monkeypatch.setenv(BAYRAK, "acik")
    r = saatlik(o, k, {1: SAGLIKLI, 2: KR}, 3, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi"), ("19 08:55", "yeniden")]
    assert r[0]["olay"]["kapali"] == {KRITIK: z(19, 7, 55).isoformat()}


def test_k24_belirsiz_eski_kayit_kendiliginden_eslenmez(b, monkeypatch):
    """Eski yoldan bildirilmiş kritik uyarının kaynağı (uyarıyı üreten hesap satırı) jobs_log'da YOKSA santralin tam kimliği bilinemez.
    Aynı kısa kodu taşıyan bir santral sağlıklı değerlendirilse bile kayıt ona kendiliğinden EŞLENMEZ: «düzeldi» yok, belirsiz diye
    işaretlenir. Sinyal geri gelip kimlik gözlenince olağan akış sürer ve sonraki doğrulanmış kapanış «düzeldi» üretir."""
    k = a.Kutu()
    saatlik(b, k, {0: KR}, 1)
    b.d.satirlar = [s for s in b.d.satirlar if s["job"] != "mod_c_izleme"]                     # kaynak hesap satırı artık yok
    monkeypatch.setenv(BAYRAK, "acik")
    r = saatlik(b, k, {1: SAGLIKLI}, 3, ilk=1)
    assert cizelge(k) == [("19 06:55", "yeni")] and all(x["aktif"] == [KRITIK] and x["dogrulanamayan_kritik"] == 1 for x in r)
    assert r[0]["olay"]["izleme"][KRITIK]["n"] == "kimlik_belirsiz"
    r = saatlik(b, k, {3: KR, 4: SAGLIKLI}, 6, ilk=3)                                          # sinyal geri geldi: kimlik artık GÖZLENDİ
    assert cizelge(k)[1:] == [("19 10:55", "duzeldi")] and r[1]["aktif"] == []


def test_k25_koruma_kapatilinca_eski_davranis_geri_doner(b, koruma, monkeypatch):
    """Geri dönüş (belgelenen sonuç): koruma, doğrulanamayan bir kritik olay açıkken kapatılırsa sonraki tur ESKİ davranıştır; eski yol o
    turda «düzeldi» der ve `olay` anahtarı yazılmaz."""
    k = a.Kutu()
    saatlik(b, k, {0: KR, 1: YALNIZ_B}, 2)
    monkeypatch.delenv(BAYRAK)
    r = saatlik(b, k, {}, 3, ilk=2)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 08:55", "duzeldi")] and "olay" not in r[0] and "dogrulanamayan_kritik" not in r[0]


@pytest.mark.parametrize("bozuk", ["_izleme_kaniti", "_izleme_gecmisi"])
def test_k26_koruma_hesabi_hata_verirse_is_dusmez(b, koruma, monkeypatch, capsys, bozuk):
    """Koruma hesabı istisna verirse bildirim turu DÜŞMEZ ve hata günlüğe düşer.
    D13.3-12 (R16) ile DEĞİŞEN BEKLENTİ. Eski beklenti (yama 11): «o tur eski davranış sürer», yani bu senaryoda r[0]["durum"] == "duzeldi"
    — A hesapta yokken giden YANLIŞ «düzeldi — aktif uyarı kalmadı» mektubu (D13.2 R16; eski kanıt: kanit/01_D13_3/once). Yeni beklenti:
    eski kritik durum KORUNUR (A açık taşınır, tekilleme kaydı durur), genel «düzeldi» GİTMEZ, hata iş kaydında da görünür."""
    k = a.Kutu()
    r0 = saatlik(b, k, {0: KR}, 1)

    def patla(*args, **kw):
        raise ValueError("sentetik hata")
    monkeypatch.setattr(h, bozuk, patla)
    r = saatlik(b, k, {1: YALNIZ_B}, 2, ilk=1)
    assert r[0]["durum"] == "ok" and "[hizmet_uyari][yeni_olay_hata] ValueError" in capsys.readouterr().out
    assert cizelge(k) == [("19 06:55", "yeni")] and r[0]["aktif"] == [KRITIK] and r[0]["yeni_olay_hata"] == "ValueError"
    assert r[0]["gonderim"] == r0[0]["gonderim"] and r[0]["dogrulanamayan_kritik"] == 1


# ============================================================================================ 5) A ve C: ilk 8 hane aynı, tam kimlik farklı
def test_k30_c_nin_kritik_uyarisi_a_nin_hatirlatmasi_sayilmaz(o, koruma):
    """A bildirildi; sonraki hesapta A yok, C (aynı kısa kod) AYNI kritik koşulda: imza aynıdır ama santral BAŞKADIR → 6 saat beklemeden
    «yeni (aynı kısa kodu taşıyan başka bir santral)» diye bildirilir. A'nın olayı kapanmış sayılmaz."""
    k = a.Kutu()
    r = saatlik(o, k, {0: KR, 1: lambda t: hesap(t, {C: "C"}), 2: lambda t: hesap(t, {C: "B"})}, 4)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "baska_santral")]
    assert "[kritik] GES C: Mod C servis edilmiş" in k.mektup[-1]["metin"] and all(x["aktif"] == [KRITIK] for x in r)
    assert r[2]["dogrulanamayan_kritik"] == 1                                                  # C düzeldi ama A hâlâ doğrulanamıyor: «düzeldi» yok


def test_k31_eszamanli_ayni_kisa_kodlu_santraller(b, koruma):
    """A ve C aynı hesapta. (a) yalnız A kritik: kapanış için A'nın kendisi değerlendirilmeli; C'nin sağlıklı sonucu yetmez. (b) ikisi de
    kritik (tek imza, üretici sözleşmesi DEĞİŞMEDİ): ikisi de sağlıklı değerlendirilmeden kapanmaz."""
    k = a.Kutu()
    r = saatlik(b, k, {0: lambda t: hesap(t, {A: "C", C: "B", B: "B"}), 1: lambda t: hesap(t, {C: "B", B: "B"}),
                       2: lambda t: hesap(t, {A: "B", C: "B", B: "B"})}, 3)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 08:55", "duzeldi")] and r[1]["aktif"] == [KRITIK]
    b2, k2 = _Bellek(), a.Kutu()
    r = saatlik(b2, k2, {0: lambda t: hesap(t, {A: "C", C: "C"}), 1: lambda t: hesap(t, {A: "B"}), 2: lambda t: hesap(t, {C: "B"}),
                         3: lambda t: hesap(t, {A: "B", C: "B"})}, 4)
    assert cizelge(k2) == [("19 06:55", "yeni"), ("19 09:55", "duzeldi")] and r[1]["aktif"] == [KRITIK] and r[2]["aktif"] == [KRITIK]
    # (c) A kritik; aynı hesapta C listede ama hiç servis kaydı yok: C koşulu GÖSTERMİYOR → taşıyıcı yalnız A'dır; A sağlıklı
    # değerlendirilince (C'nin gözlemi hâlâ boşken de) kapanır.
    b3, k3 = _Bellek(), a.Kutu()
    r = saatlik(b3, k3, {0: lambda t: hesap(t, {A: "C", C: None}), 1: lambda t: hesap(t, {C: None, B: "B"}), 2: lambda t: hesap(t, {A: "B", C: None})}, 3)
    assert cizelge(k3) == [("19 06:55", "yeni"), ("19 08:55", "duzeldi")] and r[0]["olay"]["izleme"][KRITIK]["s"] == [h.kimlik_ozeti(A)] and r[1]["aktif"] == [KRITIK]


def test_k32_durum_kaydi_ve_mektup_tam_kimlik_ve_adres_tasimaz(b, koruma):
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: YALNIZ_C, 2: lambda t: hesap(t, {C: "C"})}, 3)
    ham = json.dumps(r, ensure_ascii=False) + "".join(m["konu"] + m["metin"] for m in k.mektup)
    assert A not in ham and C not in ham and B not in ham and a.KIME not in ham
    kayit = r[1]["olay"]["izleme"][KRITIK]
    assert kayit["s"] == [h.kimlik_ozeti(A)] and kayit["k"] is True and kayit["n"] == "santral_yok" and set(kayit) <= {"s", "h", "k", "d", "n"}


# ============================================================================================ 6) kapsam: kritik OLMAYAN anlık yol uyarıları
def test_k40_kritik_olmayan_anlik_uyari_bu_yamanin_kapsaminda_degil(b, koruma):
    """BİLİNEN SINIR (belgelenir): koruma yalnız KRİTİK düzeydeki izleme uyarısını açık tutar. Özet kapalıyken anlık yoldan giden dikkat
    düzeyindeki uyarı (burada iş hatası sayacı) santrali hesaptan eksilince eski yoldan «düzeldi» almayı sürdürür; onu günlük özet
    bayrağı (özet sınıfındaki kodlar) kapsar."""
    k = a.Kutu()
    dikkat = lambda t: hesap(t, {A: "B", B: "B"}, hatalar=[{"job": "golge_tahmin", "plant_id": A, "n": 2}])   # noqa: E731
    r = saatlik(b, k, {0: dikkat, 1: YALNIZ_B}, 2)
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 07:55", "duzeldi")] and "dogrulanamayan_kritik" not in r[1]
    assert r[0]["olay"]["izleme"]["mod_c_izleme|aaaa0000|hata_golge_tahmin"]["k"] is False


def test_k41_ozet_acikken_ozet_satirlari_duzelse_de_yanlis_iddia_yok(b, koruma, monkeypatch):
    """Karma olay, günlük özet AÇIK: A kritik (anlık yol) + B'nin dikkat uyarısı (özet). Sonraki hesapta A yok, B düzeldi. Beklenen: ne eski
    yoldan «düzeldi — aktif uyarı kalmadı» ne de «açık uyarı yok» diyen bir özet; A doğrulanınca tek «düzeldi»."""
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    k = a.Kutu()

    def karma(t, b_bozuk):
        ham = hesap(t, {A: "C", B: "B"} if b_bozuk else {B: "B"})
        for s in ham["santraller"]:
            if s["id"] == B:
                s["artefakt"] = {"onay_durumu": None, "sha16": None, "yas_gun": 120 if b_bozuk else 10}
        if b_bozuk:
            ham["uyarilar"].append({"imza": "mod_c_izleme|bbbb0000|artefakt_yasi", "job": "mod_c_izleme", "plant": "bbbb0000", "zaman": t.isoformat(),
                                    "seviye": "dikkat", "metin": "GES B: aktif hibrit artefakt 120 g (> 90)"})
        return ham
    r = saatlik(b, k, {0: lambda t: karma(t, True), 1: lambda t: karma(t, False)}, 3)
    assert [(m["zaman"].strftime("%d %H:%M"), m["tur"]) for m in k.mektup] == [("19 06:55", "anlik"), ("19 06:55", "ozet")]
    assert r[1]["aktif"] == [KRITIK] and r[1]["ozet_karar"] == {"isletme": "tumu_duzeldi_mevcut_mektup"} and r[1]["dogrulanamayan_kritik"] == 1
    r = saatlik(b, k, {3: SAGLIKLI}, 4, ilk=3)
    assert [m["konu"] for m in k.mektup[2:]] == [DUZELDI] and r[0]["aktif"] == []


# ============================================================================================ 6b) rastgele diziler, bağımsız beklenti modeli
_TURLER = {"KR": KR, "SAG": SAGLIKLI, "YB": YALNIZ_B, "YC": YALNIZ_C, "BOS": GUVENILMEZ["bos_hesap"], "YOK": GUVENILMEZ["bilinmeyen_sonuc"],
           "ESKI": GUVENILMEZ["eski_damgali_hesap"], "EKSIK": GUVENILMEZ["santral_girdisi_eksik"], "SERVISSIZ": GUVENILMEZ["servis_kaydi_hic_yok"]}


@OZET
def test_k45_rastgele_dizilerde_duzeldi_yalniz_dogrulanmis_kapanista(koruma, monkeypatch, ozet):
    """Sabit tohumlu 150 rastgele dizi (14 saatlik tur; her turda %60 olasılıkla yeni bir izleme sonucu: kritik, sağlıklı ya da dokuz
    güvenilmez türden biri). Beklenti ürün kodundan BAĞIMSIZ küçük bir modelle hesaplanır:
    «düzeldi» = olay açıkken, son kritik gözlemden daha yeni, geçerli ve A'yı sağlıklı değerlendiren hesabın görüldüğü tur (yalnız o tur);
    bildirim = sinyal varken (ilk kez) ya da (son mektuptan 6 saat sonra) ya da (son mektuptan beri kapanış doğrulanmışsa);
    başka HİÇBİR turda mektup yok (eksik gözlemden alarm, hatırlatma ya da «düzeldi» üretilmez)."""
    import random
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", ozet)
    rnd = random.Random(20261220)
    for dizi in range(150):
        ort, k = _Bellek(), a.Kutu()
        plan = {0: "KR", **{n: rnd.choice(list(_TURLER)) for n in range(1, 14) if rnd.random() < 0.6}}
        saatlik(ort, k, {n: _TURLER[ad] for n, ad in plan.items()}, 14)
        beklenen, son_tur, acik, son_mektup, kapandi = [], None, False, None, False
        for n in range(14):
            son_tur = plan.get(n, son_tur)
            if son_tur == "KR":
                if son_mektup is None or n - son_mektup >= 6 or kapandi:
                    # kapanıştan sonra dönen olay, tekilleme kaydı yaşarken (son mektuptan en çok 6 saat sonra) «yeniden oluştu» diye etiketlenir;
                    # daha geç dönerse kayıt düşmüştür ve olağan «yeni» bildirimidir. Mektubun ZAMANI iki durumda da aynıdır.
                    beklenen.append((n, "yeniden" if kapandi and son_mektup is not None and n - son_mektup <= 6 else "bildirim"))
                    son_mektup, kapandi = n, False
                acik = True
            elif son_tur == "SAG" and acik:
                beklenen.append((n, "duzeldi"))
                acik, kapandi = False, True
        gercek = [(int((m["zaman"] - BAS).total_seconds() // 3600), {"duzeldi": "duzeldi", "yeniden": "yeniden"}.get(_tur(m), "bildirim")) for m in k.mektup]
        assert gercek == beklenen, (dizi, sorted(plan.items()), gercek, beklenen)


def test_k46_butun_d13_bayraklari_acikken_de_ayni_sonuc(b, monkeypatch):
    """Öteki aday bayraklarla birlikte (günlük özet, iş hatası kanıtı, teslim durumu, kritik konu öneki, yeni olay): A yalnız C
    değerlendirilirken açık kalır; doğrulanınca tek «düzeldi»; dönünce hemen bildirilir. Bir iş hatasının başarı kanıtıyla kapanması da
    doğrulanamayan kritik olay açıkken «düzeldi» üretmez."""
    for ad in TUM_BAYRAKLAR:
        if ad != "PVQ_UYARI_KILIT":   # kilit gerçek veritabanı ister (test_k50, test_k51)
            monkeypatch.setenv(ad, "acik")
    k = a.Kutu()
    r = saatlik(b, k, {0: KR, 1: YALNIZ_C}, 2)
    b.ekle("gece_skill", z(19, 8, 30), "error", None, "RuntimeError: karne yazılamadı")
    r += saatlik(b, k, {}, 3, ilk=2)
    b.ekle("gece_skill", z(19, 9, 10), "ok", {"durum": "ok"})                                   # iş hatası başarı kanıtıyla kapandı
    r += saatlik(b, k, {3: KR, 5: SAGLIKLI, 6: KR}, 7, ilk=3)
    assert [(m["zaman"].strftime("%d %H:%M"), m["konu"]) for m in k.mektup] == [
        ("19 06:55", "[PVQuant KRİTİK] 1 izleme uyarısı (19.12 06:55 UTC)"), ("19 08:55", "[PVQuant uyarı] 1 başarısız iş (19.12 08:55 UTC)"),
        ("19 11:55", DUZELDI), ("19 12:55", "[PVQuant KRİTİK] 1 izleme uyarısı (19.12 12:55 UTC)")]
    assert "yeniden oluştu" in k.mektup[-1]["metin"] and r[3]["aktif"] == [SKILL_IMZA, KRITIK] and r[4]["aktif"] == [KRITIK] and r[4]["bekleyen"] == {} and r[5]["aktif"] == []


# ============================================================================================ 7) GERÇEK veritabanı: iki işçi, kilit, yeniden başlatma
db = pytest.mark.skipif(not _db_var(), reason="test DB yok (CI'da koşar)")


@pytest.fixture
def g():
    ort = _Gercek()
    yield ort
    ort.kapat()


@db
@pytest.mark.parametrize("kilit,beklenen", [("acik", 1), ("kapali", 2)])
def test_k50_iki_isci_dogrulanmis_kapanisi_ayni_anda_tarar(g, koruma, monkeypatch, kilit, beklenen):
    """İki eşzamanlı işçi, doğrulanmış kapanış turunu AYNI ANDA yürütür. Kilit (PVQ_UYARI_KILIT) açıkken TEK «düzeldi»; kapalıyken iki
    (D13-08: bilinen sınır; bu yama onu ne düzeltir ne kötüleştirir)."""
    monkeypatch.setenv("PVQ_UYARI_KILIT", kilit)
    k = a.Kutu()
    saatlik(g, k, {0: KR, 1: YALNIZ_B}, 2)
    g.ekle("mod_c_izleme", z(19, 8, 45), "ok", SAGLIKLI(z(19, 8, 45)))
    kutu, sonuc = iki_calisan(g.d, z(19, 8, 55))
    assert [m["konu"] for m in kutu.mektup] == [DUZELDI] * beklenen
    if kilit == "acik":
        assert sorted(type(v).__name__ for v in sonuc.values()) == ["NoneType", "dict"]        # biri yürüttü, öteki turu atladı
    assert g.tur(kutu, z(19, 9, 55))["gonderilen"] == 0 and len(kutu.mektup) == beklenen       # sonraki turda yinelenmez


@db
def test_k51_iki_isci_veri_eksikligi_turunda_hic_mektup_uretmez_ve_donuste_tek_hatirlatma(g, koruma, monkeypatch):
    """Kilit açık, iki eşzamanlı işçi: A'nın eksik olduğu turda SIFIR mektup (iki işçi de «düzeldi» demez); A döndükten sonra süresi dolan
    hatırlatma turunda TEK mektup."""
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")
    k = a.Kutu()
    saatlik(g, k, {0: KR}, 1)
    g.ekle("mod_c_izleme", z(19, 7, 45), "ok", YALNIZ_C(z(19, 7, 45)))
    kutu, _ = iki_calisan(g.d, z(19, 7, 55))
    assert kutu.mektup == [] and g.son()["aktif"] == [KRITIK] and g.son()["dogrulanamayan_kritik"] == 1
    g.ekle("mod_c_izleme", z(19, 12, 45), "ok", KR(z(19, 12, 45)))
    kutu, _ = iki_calisan(g.d, z(19, 12, 55))
    assert len(kutu.mektup) == 1 and "hatırlatma (ilk: 19.12 06:55 UTC)" in kutu.mektup[0]["metin"]


@db
def test_k52_surec_yeniden_baslasa_da_acik_olay_veritabaninda_kalir(g, koruma):
    """Yeniden başlatma: açık (doğrulanamayan) olay ve santralin kimlik özeti bellekte değil jobs_log.sonuc_json'dadır. Her turdan sonra
    süreç yeniden başlasa da «düzeldi» gitmez; doğrulanmış kapanışta tek «düzeldi», sonra yinelenmez."""
    k = a.Kutu()
    for n, hs in enumerate([KR, YALNIZ_B, None, YALNIZ_C, SAGLIKLI, None]):
        saatlik(g, k, {n: hs} if hs else {}, n + 1, ilk=n)
        g.d.motor.dispose()                                                                    # «süreç yeniden başladı»
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 10:55", "duzeldi")]
    kayitlar = [s["sonuc_json"] for s in g.d.uyari_satirlari()]
    assert [x.get("dogrulanamayan_kritik") for x in kayitlar] == [None, 1, 1, 1, None, None] and kayitlar[3]["olay"]["izleme"][KRITIK]["s"] == [h.kimlik_ozeti(A)]


@db
def test_k53_gercek_db_bellek_ici_defterle_ayni_mektuplari_uretir(g, koruma, b):
    """Kaynak hesabın jobs_log'dan çözülmesi dahil bütün zincir, gerçek PostgreSQL'de (jsonb gidiş-dönüşü) bellek içi defterle AYNI sonucu verir."""
    senaryo = {0: KR, 1: YALNIZ_C, 2: KR, 3: SAGLIKLI, 4: KR, 5: lambda t: hesap(t, {C: "C"})}
    kg, kb = a.Kutu(), a.Kutu()
    rg, rb = saatlik(g, kg, senaryo, 8), saatlik(b, kb, senaryo, 8)
    assert [(m["zaman"], m["konu"], m["metin"]) for m in kg.mektup] == [(m["zaman"], m["konu"], m["metin"]) for m in kb.mektup]
    assert cizelge(kg) == [("19 06:55", "yeni"), ("19 09:55", "duzeldi"), ("19 10:55", "yeniden"), ("19 11:55", "baska_santral")]
    assert json.loads(json.dumps(rg, default=str)) == json.loads(json.dumps(rb, default=str))


@db
def test_k54_BILINEN_SINIR_gonderim_ile_durum_kaydi_arasinda_cokme_tek_teslim_garantisi_vermez(g, koruma, monkeypatch):
    """GARANTİ VERİLMEZ (D13 kararı 9; bu yama değiştirmez): işçi doğrulanmış «düzeldi» mektubunu gönderip durum satırını yazamadan çökerse
    sonraki tur aynı mektubu YENİDEN gönderir (en az bir kez teslim). Kilit bunu önlemez; kalıcı gönderim kaydı ayrı karardır. Koruma bu
    sınırı ne düzeltir ne büyütür: yinelenen mektup yine DOĞRULANMIŞ kapanışa aittir, sahte «düzeldi» değildir."""
    monkeypatch.setenv("PVQ_UYARI_KILIT", "acik")
    k = a.Kutu()
    saatlik(g, k, {0: KR, 1: YALNIZ_B}, 2)
    g.ekle("mod_c_izleme", z(19, 8, 45), "ok", SAGLIKLI(z(19, 8, 45)))
    calisan(g.d, k, z(19, 8, 55), yaz=False)()                                                 # gönderdi, durum satırını yazamadan çöktü
    assert g.tur(k, z(19, 9, 55))["durum"] == "duzeldi" and g.tur(k, z(19, 10, 55))["gonderilen"] == 0
    assert cizelge(k) == [("19 06:55", "yeni"), ("19 08:55", "duzeldi"), ("19 09:55", "duzeldi")]
