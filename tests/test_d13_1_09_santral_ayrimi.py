"""D13.1 yama 09 (20.12.2026) — SANTRAL AYRIMI: ilk 8 hanesi aynı, kalanı farklı iki santral kimliği.

Bağımsız incelemenin 3. deneyi depo test düzenine taşındı ve TAM jobs_log + bildirim yolu üzerinden (bellek içi defter VE gerçek
TimescaleDB'deki jobs_log kopyası) yeniden üretildi.

Kusur (D13 yama 04'ün adayında, PVQ_UYARI_IS_DUZELME_KANITI açıkken): başarı kanıtı kısaltılmış (8 haneli) kimlikle eşleniyordu →
B'nin başarılı koşusu A'nın iş hatasını kapatıyor, A hiç başarıyla koşmadan «düzeldi» mektubu gidiyordu. Aynı kısa kod günlük özette de
(PVQ_IZLEME_GUNLUK_OZET) alıcı kapsamı seçimini karıştırıyordu: A'nın uyarısı yalnız B'yi gören kapsamın özetine giriyordu.

Düzeltme (yeni bayrak YOK; iki kusur da kapalı aday bayraklarının İÇİNDE, bayraklar kapalıyken hiçbir şey değişmez):
- iş ve santral eşlemesi TAM kimlik üzerinden (durum kaydında tam kimliğin geri döndürülemez özeti tutulur; kimlik mektuba, durum
  kaydına ve günlüğe yazılmaz);
- eski kısa kayıt (yalnız 8 hane) kısa kod jobs_log'da TEK bir santrale aitse o santralle eşlenir; birden çok santral aynı kısa kodu
  taşıyorsa KENDİLİĞİNDEN EŞLENMEZ (açık kalır, sayısı görünür, süre dolunca «düzeldi» denmeden bırakılır);
- özet: aynı kısa kodu paylaşan santrallerin uyarısı hangi santrale ait olduğu kesinleşmediği için hiçbir alıcı kapsamının özetine
  girmez, olumlu «düzeldi» kanıtı sayılmaz; üreticinin kendi metniyle işletme alıcısına ANLIK yoldan gider (alıcı kapsamı genişlemez).
Üreticinin imza sözleşmesi (iş|santral8|kod) DEĞİŞMEDİ; kalıcı çözüm ayrı karardır (02_Riskler_ve_Kararlar)."""
from __future__ import annotations

import datetime as dt
import json

import pytest

import d13_arac as a
from d13_arac import anlik, h, ozetler, z
from pvquant.services import izleme_ozet_service as ozs
from test_d13_d_cift_gonderim import Vt, _db_var, calisan, iki_calisan

A1 = "aaaa0000-0000-4000-8000-000000000001"   # ilk 8 hane aynı,
A2 = "aaaa0000-0000-4000-8000-000000000002"   # kalan kısım farklı
KOD = "aaaa0000"
IMZA = f"golge_tahmin|{KOD}|TimeoutError"
BOZ, KAP = f"mod_c_izleme|{KOD}|bozulma", f"mod_c_izleme|{KOD}|kapsama"
DUZELDI = "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"
TUM_BAYRAKLAR = ("PVQ_IZLEME_GUNLUK_OZET", "PVQ_UYARI_KILIT", "PVQ_UYARI_IS_DUZELME_KANITI", "PVQ_UYARI_TESLIM_DURUMU", "PVQ_UYARI_KRITIK_KONU", "PVQ_UYARI_YENI_OLAY")


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    for ad in TUM_BAYRAKLAR:
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")


@pytest.fixture
def kanit(monkeypatch):
    monkeypatch.setenv("PVQ_UYARI_IS_DUZELME_KANITI", "acik")


@pytest.fixture
def ozet(monkeypatch):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")


class _Bellek:
    """Bellek içi defter üzerinde `calisan` arayüzü (gerçek DB ile aynı senaryo gövdesi koşsun diye)."""
    def __init__(self):
        self.d = a.Defter()

    def ekle(self, *args, **kw):
        self.d.ekle(*args, **kw)

    def tur(self, kutu, simdi, **ek):
        return a.tur(self.d, kutu, simdi, **ek)

    def son(self):
        return json.loads([s for s in self.d.satirlar if s["job"] == "hizmet_uyari" and s["sonuc_json"]][-1]["sonuc_json"])

    def kapat(self):
        pass


class _Gercek:
    """GERÇEK TimescaleDB'deki jobs_log kopyası (plant_id uuid, jsonb, timestamptz) — tam jobs_log yolu."""
    def __init__(self):
        self.d = Vt()

    def ekle(self, *args, **kw):
        self.d.ekle(*args, **kw)

    def tur(self, kutu, simdi, **ek):
        r = calisan(self.d, kutu, simdi, **ek)()
        return {"durum": "error"} if r == "error" else r

    def son(self):
        return [s for s in self.d.uyari_satirlari() if s["sonuc_json"]][-1]["sonuc_json"]

    def kapat(self):
        self.d.kapat()


@pytest.fixture(params=["bellek", pytest.param("gercek_db", marks=pytest.mark.skipif(not _db_var(), reason="test DB yok (CI'da koşar)"))])
def ortam(request):
    o = _Bellek() if request.param == "bellek" else _Gercek()
    a.izleme_kos(o.d, z(18, 6, 45), skill=[])   # izleme bilinen ve uyarısız
    yield o
    o.kapat()


def _konular(k):
    return [(m["zaman"].strftime("%d %H:%M"), m["konu"]) for m in k.mektup]


# ============================================================================================ 1) iş hatası: tam jobs_log + bildirim yolu
def test_s01_b_nin_basarisi_a_yi_kapatamaz_a_nin_basarisi_kapatir(ortam, kanit, capsys):
    """Görev senaryosu: A iş hatası · B başarılı iş · ardından A başarılı iş. «Düzeldi» yalnız A'nın kendi başarısından sonra gider."""
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    for s in (2, 3, 4):
        ortam.tur(k, z(19, s, 55))                                             # 04.55: hata iki saatlik pencereden çıktı, kanıt bekliyor
    ortam.ekle("golge_tahmin", z(19, 5, 10), "ok", {"durum": "ok"}, plant_id=A2)   # B (aynı ilk 8 hane, BAŞKA santral) başarıyla koştu
    r = ortam.tur(k, z(19, 5, 55))
    assert _konular(k) == [("19 02:55", "[PVQuant uyarı] 1 başarısız iş (19.12 02:55 UTC)")], "B'nin başarısı A'yı kapattı"
    assert r["aktif"] == [IMZA] and r["bekleyen_sayisi"] == 1 and r["durum"] == "ok"
    ortam.tur(k, z(19, 6, 55))
    ortam.ekle("golge_tahmin", z(19, 7, 10), "ok", {"durum": "ok"}, plant_id=A1)   # A'nın kendisi başarıyla koştu
    r = ortam.tur(k, z(19, 7, 55))
    assert _konular(k)[1:] == [("19 07:55", DUZELDI)] and r["aktif"] == [] and r["bekleyen"] == {}
    # kimlikler kullanıcıya, durum kaydına ve ham günlüğe yazılmaz: yalnız 8 haneli kısa kod (mevcut sözleşme) ve geri döndürülemez özet
    cikti = capsys.readouterr().out
    for metin in [m["metin"] + m["konu"] for m in k.mektup] + [cikti]:
        assert A1 not in metin and A2 not in metin
    assert f"santral {KOD} |" in k.mektup[0]["metin"]


def test_s02_durum_kaydi_tam_kimligi_ozetle_tutar_kimligi_yazmaz(ortam, kanit):
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    ortam.tur(k, z(19, 2, 55))
    son = ortam.son()
    kayit = son["bekleyen"][IMZA]
    assert kayit["job"] == "golge_tahmin" and kayit["plant"] == KOD and list(kayit["santraller"]) == [h.kimlik_ozeti(A1)]
    assert A1 not in json.dumps(son) and A2 not in json.dumps(son) and h.kimlik_ozeti(A1) != h.kimlik_ozeti(A2)


def test_s03_ayni_kisa_kodlu_iki_santral_de_dustuyse_ikisinin_de_basarisi_gerekir(ortam, kanit):
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    ortam.ekle("golge_tahmin", z(19, 2, 12), "error", None, "TimeoutError: gefs", plant_id=A2)
    for s in (2, 3, 4):
        ortam.tur(k, z(19, s, 55))
    assert len(ortam.son()["bekleyen"][IMZA]["santraller"]) == 2
    ortam.ekle("golge_tahmin", z(19, 5, 10), "ok", {"durum": "ok"}, plant_id=A1)
    r = ortam.tur(k, z(19, 5, 55))
    assert r["aktif"] == [IMZA] and len(k.mektup) == 1                         # A düzeldi, B hâlâ başarısız → «düzeldi» yok
    ortam.ekle("golge_tahmin", z(19, 6, 10), "ok", {"durum": "ok"}, plant_id=A2)
    ortam.tur(k, z(19, 6, 55))
    assert _konular(k)[1:] == [("19 06:55", DUZELDI)]


def test_s04_santralsiz_is_ile_santralli_is_birbirini_kapatamaz(ortam, kanit):
    k = a.Kutu()
    ortam.ekle("gece_skill", z(19, 2, 10), "error", None, "RuntimeError: karne")                       # küresel (santralsiz) iş
    for s in (2, 3, 4):
        ortam.tur(k, z(19, s, 55))
    ortam.ekle("gece_skill", z(19, 5, 10), "ok", {"durum": "ok"}, plant_id=A1)                         # aynı işin santralli koşusu kanıt değil
    r = ortam.tur(k, z(19, 5, 55))
    assert r["aktif"] == ["gece_skill|-|RuntimeError"] and len(k.mektup) == 1
    ortam.ekle("gece_skill", z(19, 6, 10), "ok", {"durum": "ok"})
    ortam.tur(k, z(19, 6, 55))
    assert k.mektup[-1]["konu"] == DUZELDI


# ---------------------------------------------------------------------------- eski kısa kayıtlar (yama 04 biçimi: yalnız 8 hane)
def _eski_kisa_durum(ortam, t):
    """Yama 04'ün yazdığı biçimde bir önceki durum satırı: bekleyen kaydında yalnız kısa kod var (tam kimlik özeti YOK)."""
    ortam.ekle("hizmet_uyari", t, "ok", {"durum": "ok", "aktif": [IMZA], "izleme_aktif": [], "gonderim": {IMZA: z(19, 2, 55).isoformat()},
                                         "ilk": {IMZA: z(19, 2, 55).isoformat()}, "gonderilen": 0, "sinyal": 0, "izleme_durumu": "ok",
                                         "bekleyen": {IMZA: {"job": "golge_tahmin", "plant": KOD, "zaman": z(19, 2, 10).isoformat()}}, "bekleyen_sayisi": 1})


def test_s05_eski_kisa_kayit_kisa_kod_tek_santrale_aitse_o_santralle_eslenir(ortam, kanit):
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)        # jobs_log'da bu kısa kodu taşıyan TEK santral
    _eski_kisa_durum(ortam, z(19, 4, 55))
    r = ortam.tur(k, z(19, 5, 55))
    assert r["aktif"] == [IMZA] and "bekleyen_belirsiz" not in r
    assert list(r["bekleyen"][IMZA]["santraller"]) == [h.kimlik_ozeti(A1)]     # kayıt tam kimlik özetine yükseltildi
    ortam.ekle("golge_tahmin", z(19, 6, 10), "ok", {"durum": "ok"}, plant_id=A1)
    ortam.tur(k, z(19, 6, 55))
    assert [m["konu"] for m in k.mektup] == [DUZELDI]


def test_s06_eski_kisa_kayit_belirsizse_kendiliginden_eslenmez(ortam, kanit):
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    ortam.ekle("gece_tahmin", z(19, 1, 0), "ok", {"durum": "ok"}, plant_id=A2)                        # aynı kısa kodu taşıyan İKİNCİ santral de jobs_log'da
    _eski_kisa_durum(ortam, z(19, 4, 55))
    ortam.ekle("golge_tahmin", z(19, 5, 10), "ok", {"durum": "ok"}, plant_id=A2)
    r = ortam.tur(k, z(19, 5, 55))
    assert r["aktif"] == [IMZA] and r["bekleyen_belirsiz"] == 1 and not k.mektup                       # B'nin başarısı kapatmadı
    ortam.ekle("golge_tahmin", z(19, 6, 10), "ok", {"durum": "ok"}, plant_id=A1)
    r = ortam.tur(k, z(19, 6, 55))
    assert r["aktif"] == [IMZA] and r["bekleyen_belirsiz"] == 1 and not k.mektup                       # kesin eşleme yok → kendiliğinden kapanmaz
    assert "santraller" not in r["bekleyen"][IMZA] and r["bekleyen"][IMZA]["belirsiz"] is True
    # hata YENİDEN görülürse kayıt tam kimliğe kavuşur ve o santralin başarısıyla kapanır
    ortam.ekle("golge_tahmin", z(19, 8, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    r = ortam.tur(k, z(19, 8, 55))
    assert list(r["bekleyen"][IMZA]["santraller"]) == [h.kimlik_ozeti(A1)] and "bekleyen_belirsiz" not in r
    for s in (9, 10):
        ortam.tur(k, z(19, s, 55))
    ortam.ekle("golge_tahmin", z(19, 11, 10), "ok", {"durum": "ok"}, plant_id=A2)
    assert ortam.tur(k, z(19, 11, 55))["aktif"] == [IMZA]
    ortam.ekle("golge_tahmin", z(19, 12, 10), "ok", {"durum": "ok"}, plant_id=A1)
    ortam.tur(k, z(19, 12, 55))
    assert k.mektup[-1]["konu"] == DUZELDI


def test_s07_belirsiz_eski_kayit_sure_dolunca_duzeldi_denmeden_birakilir(kanit):
    o = _Bellek()
    a.izleme_kos(o.d, z(18, 6, 45), skill=[])
    k = a.Kutu()
    o.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    o.ekle("gece_tahmin", z(19, 1, 0), "ok", {"durum": "ok"}, plant_id=A2)
    _eski_kisa_durum(o, z(19, 4, 55))
    r = o.tur(k, z(19, 5, 55))
    assert r["bekleyen_belirsiz"] == 1
    gec = z(19, 2, 10) + dt.timedelta(days=h.BEKLEYEN_AZAMI_GUN, hours=1)
    a.izleme_kos(o.d, gec - dt.timedelta(hours=1), skill=[])
    r = o.tur(k, gec)
    assert r["aktif"] == [] and r["bekleyen"] == {} and not k.mektup           # bırakıldı; «düzeldi» mektubu YOK


def test_s08_bayrak_acilirken_onceden_aktif_imza_tam_kimlikle_izlenir(ortam, monkeypatch):
    """Geçiş: bayrak kapalıyken bildirilen hata, bayrak açıldığında hâlâ penceredeyse kayıt doğrudan tam kimlik özetiyle açılır."""
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    ortam.tur(k, z(19, 2, 55))                                                 # bayrak KAPALI
    monkeypatch.setenv("PVQ_UYARI_IS_DUZELME_KANITI", "acik")
    r = ortam.tur(k, z(19, 3, 55))
    assert list(r["bekleyen"][IMZA]["santraller"]) == [h.kimlik_ozeti(A1)]
    ortam.tur(k, z(19, 4, 55))
    ortam.ekle("golge_tahmin", z(19, 5, 10), "ok", {"durum": "ok"}, plant_id=A2)
    assert ortam.tur(k, z(19, 5, 55))["aktif"] == [IMZA] and len(k.mektup) == 1


def test_s09_KUSUR_bayrak_kapaliyken_taban_davranisi_degismez(ortam):
    """Bayraklar KAPALI (taban): iş hatası iki saatlik pencereden çıkınca, kimsenin başarısına bakılmadan «düzeldi» denir (D13-05).
    Yama 09 bu davranışa DOKUNMAZ; düzeltme yalnız kapalı aday bayrağının içindedir."""
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    for s in (2, 3, 4):
        r = ortam.tur(k, z(19, s, 55))
    assert _konular(k) == [("19 02:55", "[PVQuant uyarı] 1 başarısız iş (19.12 02:55 UTC)"), ("19 04:55", DUZELDI)] and "bekleyen" not in r


def test_s10_yeni_olay_korumasi_da_tam_kimlikle_ayirir(ortam, monkeypatch):
    """Yama 08 koruması + aynı kısa kod: (a) A'nın iki hatası arasında B'nin başarısı kapanış kanıtı DEĞİLDİR; (b) A bildirildikten sonra
    aynı iş B'de de düşerse (aynı imza!) bu ayrı bir olaydır ve 6 saat beklemeden bildirilir."""
    monkeypatch.setenv("PVQ_UYARI_YENI_OLAY", "acik")
    k = a.Kutu()
    ortam.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
    ortam.tur(k, z(19, 2, 55))
    ortam.ekle("golge_tahmin", z(19, 3, 0), "ok", {"durum": "ok"}, plant_id=A2)
    ortam.ekle("golge_tahmin", z(19, 3, 30), "error", None, "TimeoutError: gefs", plant_id=A1)
    r = ortam.tur(k, z(19, 3, 55))
    assert len(k.mektup) == 1 and r["gonderilen"] == 0                         # (a) B'nin başarısı A'yı «yeni olay» yapmaz
    ortam.ekle("golge_tahmin", z(19, 4, 30), "error", None, "TimeoutError: gefs", plant_id=A2)
    r = ortam.tur(k, z(19, 4, 55))
    assert len(k.mektup) == 2 and "| yeni (aynı kısa kodu taşıyan başka bir santral)" in k.mektup[-1]["metin"]   # (b)
    assert A2 not in k.mektup[-1]["metin"] and len(ortam.son()["olay"]["hata"][IMZA]) == 2


S3 = [{"id": A1, "name": "GES Kuzey", "kalib_mode": "B"}, {"id": A2, "name": "GES Güney", "kalib_mode": "B"}, {"id": a.B_ID, "name": "GES B", "kalib_mode": "B"}]


def _skill(kuzey_bozuk=True):
    """GES Kuzey (A1): 19 Aralık gözlemindeki «GES A» serisi (hata artışı + kapsama) · GES Güney (A2): sağlıklı · GES B: gözlemdeki «GES B»."""
    d = dt.date
    kuzey = a.skill_satirlari(A1, (lambda g: 48.06 if g <= d(2026, 12, 11) else 77.24) if kuzey_bozuk else (lambda g: 45.0),
                              (lambda g: 0.80 if g <= d(2026, 12, 8) else (0.84 if g <= d(2026, 12, 14) else (0.93 if g == d(2026, 12, 15) else 0.88))) if kuzey_bozuk else (lambda g: 0.80),
                              lambda g: 6)
    guney = a.skill_satirlari(A2, lambda g: 45.0, lambda g: 0.80, lambda g: 6)
    b = a.skill_satirlari(a.B_ID, lambda g: 47.06 if g <= d(2026, 12, 11) else 58.04, lambda g: 0.86, lambda g: 8)
    return kuzey + guney + b


@pytest.mark.skipif(not _db_var(), reason="test DB yok (CI'da koşar)")
@pytest.mark.parametrize("kilit", ["kapali", "acik"])
def test_s11_gercek_db_iki_calisan_ve_yeniden_baslatma(kanit, monkeypatch, kilit):
    """İki işçi B'nin başarısını AYNI ANDA tarar: hiçbiri A'yı kapatmaz. Süreç yeniden başlar (durum jobs_log'da); A'nın başarısından sonra
    «düzeldi» gider — kilit açıkken tek mektup; kilit kapalıyken iki eşzamanlı çalışan iki mektup gönderebilir (D13-08, bilinen sınır)."""
    monkeypatch.setenv("PVQ_UYARI_KILIT", kilit)
    vt, k = Vt(), a.Kutu()
    try:
        a.izleme_kos(vt, z(18, 6, 45), skill=[])
        vt.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=A1)
        for s in (2, 3, 4):
            calisan(vt, k, z(19, s, 55))()
        vt.ekle("golge_tahmin", z(19, 5, 10), "ok", {"durum": "ok"}, plant_id=A2)
        kutu, _ = iki_calisan(vt, z(19, 5, 55))
        assert kutu.mektup == [] and all(r["sonuc_json"]["aktif"] == [IMZA] for r in vt.uyari_satirlari() if r["started"] == z(19, 5, 55))
        vt.motor.dispose()                                                     # «süreç yeniden başladı»
        calisan(vt, k, z(19, 6, 55))()
        vt.ekle("golge_tahmin", z(19, 7, 10), "ok", {"durum": "ok"}, plant_id=A1)
        kutu, _ = iki_calisan(vt, z(19, 7, 55))
        assert [m["konu"] for m in kutu.mektup] == [DUZELDI] * (1 if kilit == "acik" else 2) and len(k.mektup) == 1
        calisan(vt, k, z(19, 8, 55))()
        assert len(k.mektup) == 1                                              # sonraki turda yinelenmez
    finally:
        vt.kapat()


def test_s12_kapsama_gore_ayir_belirsiz_uyariyi_dagitmaz():
    ham = a.izleme_hesapla(z(19, 6, 45), skill=_skill(), santraller=S3)
    parca = ozs.kapsama_gore_ayir(ham, lambda s: {A1: "kuzey", A2: "guney"}.get(s["id"], "b"))
    assert parca["kuzey"]["uyarilar"] == [] and parca["guney"]["uyarilar"] == [] and len(parca["b"]["uyarilar"]) == 2


# ============================================================================================ 2) günlük özet ve alıcı seçimi
def test_s20_uretici_ayni_kisa_kodla_imza_uretir_ozet_bunu_belirsiz_sayar():
    ham = a.izleme_hesapla(z(19, 6, 45), skill=_skill(), santraller=S3)
    assert {u["imza"] for u in ham["uyarilar"]} == {BOZ, KAP, a.B_BOZ, a.B_KAP}                         # üretici sözleşmesi: imzada yalnız 8 hane
    assert ozs.belirsiz_kodlar(ham) == {KOD}
    assert ozs.belirsiz_kodlar(a.izleme_hesapla(z(19, 6, 45))) == set()                                 # sıradan durumda hiçbir kod belirsiz değildir


def test_s21_belirsiz_kisa_kodlu_uyari_ozete_girmez_anlik_yoldan_isletmeye_gider(ozet):
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), skill=_skill(), santraller=S3)
    r = a.tur(d, k, z(19, 6, 55))
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"]
    an, oz = anlik(k)[0]["metin"], ozetler(k)[0]["metin"]
    assert an.count("\n- mod_c_izleme") == 2 and "[dikkat] GES Kuzey: Mod B 7 g WMAPE" in an and "GES Güney" not in an   # üreticinin kendi metni: doğru santral adı
    assert "GES B" in oz and "GES Kuzey" not in oz and "GES Güney" not in oz and oz.count("[Yeni]") == 2 and "1 santralde 2 izleme uyarısı" in oz
    kap = r["ozet"]["kapsamlar"]["isletme"]
    assert set(kap["imzalar"]) == {a.B_BOZ, a.B_KAP} and BOZ in r["gonderim"] and KAP in r["gonderim"]
    for metin in (an, oz, json.dumps(r, ensure_ascii=False)):
        assert A1 not in metin and A2 not in metin
    # ertesi gün GES Kuzey düzelir: özet «Düzeldi» satırını ÖBÜR santralin ölçümünden türetmez; anlık yol eski kuralla kapanır
    a.izleme_kos(d, z(20, 6, 45), skill=_skill(kuzey_bozuk=False), santraller=S3)
    r = a.tur(d, k, z(20, 6, 55))
    assert all("GES Kuzey" not in m["metin"] and "GES Güney" not in m["metin"] for m in ozetler(k))
    assert BOZ not in r["aktif"] and KAP not in r["aktif"]


def test_s22_iki_alici_kapsaminda_belirsiz_uyari_yanlis_gruba_gitmez(ozet):
    """Kuzey ve Güney ayrı müşteri kapsamlarında. Kuzey'in uyarısı (imzada yalnız ortak kısa kod) Güney kapsamının özetine GİRMEZ; kesin
    eşleme yapılamadığı için Kuzey kapsamının özetine de girmez. Yalnız işletme alıcısı anlık mektubu alır (alıcı kapsamı genişlemez)."""
    kapsamlar = [{"ad": "isletme", "kime": a.KIME},
                 {"ad": "musteri_kuzey", "kime": "kuzey@ornek.invalid", "secici": lambda s: s["id"] == A1},
                 {"ad": "musteri_guney", "kime": "guney@ornek.invalid", "secici": lambda s: s["id"] == A2},
                 {"ad": "musteri_b", "kime": "b@ornek.invalid", "secici": lambda s: s["id"] == a.B_ID}]
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), skill=_skill(), santraller=S3)
    r = a.tur(d, k, z(19, 6, 55), kapsamlar=kapsamlar)
    assert sorted((m["tur"], m["kime"]) for m in k.mektup) == [("anlik", a.KIME), ("ozet", "b@ornek.invalid"), ("ozet", a.KIME)]
    assert not [m for m in k.mektup if m["kime"] in ("kuzey@ornek.invalid", "guney@ornek.invalid")]
    assert r["ozet_karar"]["musteri_kuzey"] == "uyari_yok" and r["ozet_karar"]["musteri_guney"] == "uyari_yok"
    for m in ozetler(k):
        assert "GES Kuzey" not in m["metin"] and "GES Güney" not in m["metin"] and "PICP80 7 g" not in m["metin"]


def test_s23_onceden_izlenen_imza_sonradan_belirsizlesirse_duzeldi_denmez(ozet):
    """19 Aralık: kısa kodu taşıyan TEK santral var (GES Kuzey), uyarıları özette izleniyor. 20 Aralık: aynı kısa kodlu ikinci santral
    listeye eklendi. Özet «Düzeldi» ya da «Önem düzeyi değişti» DEMEZ: «Değerlendirilemedi» der ve nedenini yazar; uyarı anlık yoldan sürer."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45), skill=_skill(), santraller=[S3[0], S3[2]])
    a.tur(d, k, z(19, 6, 55))
    assert "GES Kuzey" in ozetler(k)[0]["metin"] and not anlik(k)
    a.izleme_kos(d, z(20, 6, 45), skill=_skill(), santraller=S3)
    r = a.tur(d, k, z(20, 6, 55))
    oz = ozetler(k)[1]["metin"]
    assert oz.count("[Değerlendirilemedi]") == 2 and "Aynı kısa kodu paylaşan birden çok santral var" in oz and "Önceki uyarı kapatılmadı." in oz
    assert "[Düzeldi]" not in oz and "[Önem düzeyi değişti]" not in oz
    assert len(anlik(k)) == 1 and anlik(k)[0]["metin"].count("\n- mod_c_izleme") == 2 and BOZ in r["aktif"] and KAP in r["aktif"]


def test_s24_belirsizlik_yokken_ozet_davranisi_aynen(ozet):
    """Geriye uyum: kısa kodlar benzersizken (olağan durum) özet metni, konusu ve durumu yama 07 ile AYNIDIR (sabit beklenti)."""
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45)); r = a.tur(d, k, z(19, 6, 55))
    assert [m["tur"] for m in k.mektup] == ["ozet"] and ozetler(k)[0]["konu"] == "[PVQuant] 2 santralde 4 izleme uyarısı (4 yeni) · 19 Aralık"
    assert set(r["ozet"]["kapsamlar"]["isletme"]["imzalar"]) == {a.A_BOZ, a.A_KAP, a.B_BOZ, a.B_KAP}


def test_s25_kapsam_suz_ve_karar_dogrudan(ozet):
    ham = a.izleme_hesapla(z(19, 6, 45), skill=_skill(), santraller=S3)
    bel = ozs.belirsiz_kodlar(ham)
    guney = ozs.kapsam_suz(ham, lambda s: s["id"] == A2, belirsiz=bel)
    assert [s["ad"] for s in guney["santraller"]] == ["GES Güney"] and guney["uyarilar"] == []          # 07'de: Kuzey'in iki uyarısı buraya düşüyordu
    kr = ozs.ozet_karar(guney, None, belirsiz=bel)
    assert kr["gonder"] is False and kr["neden"] == "uyari_yok"
    eski = ozs.kapsam_suz(ham, lambda s: s["id"] == A2)                                                 # belirsiz kümesi verilmezse eski davranış (geriye uyum)
    assert len(eski["uyarilar"]) == 2
