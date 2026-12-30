"""30.12.2026 — fiyatlandırma sayfasından başvuruya taşınan seçim (paket / API / santral türü / kaynak).

DB'siz (servis içindeki oturum taklit edilir; `test_mkt01_basvuru.py` ile aynı yöntem). Göç yok: seçim `santral_adi` sütununun
BAŞINA kısa etiketle yazılır ve 120 karakter tavanında kırpılmaz; `kaynak` sütunu yalnız bu yolda açıkça yazılır."""
import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
from pvquant.services import basvuru_service
from pvquant.services.basvuru_service import kayit_adi, secim_etiketi


@pytest.fixture()
def istemci(monkeypatch):
    kayitlar: list[dict] = []
    sorgular: list[str] = []
    postalar: list[tuple] = []

    class _SahteOturum:
        def execute(self, sql, p):
            sorgular.append(str(sql))
            kayitlar.append(dict(p))

    class _SahteBaglam:
        def __enter__(self):
            return _SahteOturum()

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(basvuru_service, "sistem_baglami", lambda: _SahteBaglam())
    monkeypatch.setattr(basvuru_service.posta_service, "gonder", lambda *a, **k: postalar.append(a) or True)
    monkeypatch.setenv("PVQ_BILDIRIM_EPOSTA", "sahip@ornek.test")
    api_main.limiter.reset()
    c = TestClient(api_main.app)
    c.kayitlar, c.sorgular, c.postalar = kayitlar, sorgular, postalar  # type: ignore[attr-defined]
    yield c
    api_main.limiter.reset()


def test_secim_sutunun_basina_ve_kaynak_sutununa_yazilir(istemci):
    y = istemci.post("/v1/vitrin/basvuru", json={
        "eposta": "Yetkili@Ornek-Enerji.test", "kurulus_adi": "Örnek Enerji", "rol": "santral_sahibi", "santral_sayisi": 3,
        "paket": "program", "santral_turu": "lisansli", "api_ihtiyaci": True, "kaynak": "fiyatlandirma"})
    assert y.status_code == 200 and y.json()["tamam"] is True
    k = istemci.kayitlar[0]
    assert set(k) == {"e", "a", "k", "s"} and k["s"] == "fiyatlandirma"
    assert k["a"] == f"Paket: Program + API · Lisanslı · Örnek Enerji · {basvuru_service.ROLLER['santral_sahibi']} · 3 santral"
    assert "vitrin_basvurulari (eposta, santral_adi, kurulu_guc_kwp, kaynak)" in istemci.sorgular[0]


def test_secimsiz_govde_eski_insert_ile_ayni(istemci):
    """Yeni alan gönderilmeyince sütun ve parametre kümesi eskisiyle birebir aynıdır (kaynak sütunu varsayılanını alır)."""
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", "santral_adi": "Deneme GES"})
    assert y.status_code == 200
    assert istemci.kayitlar == [{"e": "a@ornek.test", "a": "Deneme GES", "k": None}]
    assert "vitrin_basvurulari (eposta, santral_adi, kurulu_guc_kwp) " in istemci.sorgular[0]


@pytest.mark.parametrize("alan,deger,neden", [
    ("paket", "altin", "Paket tanımsız."), ("paket", "Program", "Paket tanımsız."),
    ("santral_turu", "hibrit", "Santral türü tanımsız."),
    ("kaynak", "yukseltme", "Kaynak tanımsız."), ("kaynak", "sanayi_ges", "Kaynak tanımsız."), ("kaynak", "x", "Kaynak tanımsız."),
])
def test_sozluk_disi_deger_422_kayit_dusmez(istemci, alan, deger, neden):
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", alan: deger})
    assert y.status_code == 422 and y.json()["detail"] == neden
    assert istemci.kayitlar == [] and istemci.postalar == []


@pytest.mark.parametrize("paket", sorted(basvuru_service.PAKETLER))
def test_her_paket_kisa_etiketiyle_yazilir(istemci, paket):
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", "paket": paket, "kaynak": "fiyatlandirma"})
    assert y.status_code == 200
    assert istemci.kayitlar[0]["a"] == f"Paket: {basvuru_service.PAKET_KISA[paket]}"


def test_yalniz_api_eklentisi(istemci):
    istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", "api_ihtiyaci": True, "kaynak": "fiyatlandirma"})
    assert istemci.kayitlar[0]["a"] == "Eklenti: API"


def test_secim_120_karakter_tavaninda_kirpilmaz():
    """Seçim, rol ve santral adedi korunur; tavan aşılırsa önce santral adı, sonra kuruluş adı kısalır."""
    uzun = kayit_adi("Z" * 200, "K" * 200, "santral_sahibi", 12, paket="kurumsal", santral_turu="lisanssiz", api_ihtiyaci=True)
    assert len(uzun) <= 120
    assert uzun.startswith("Paket: Kurumsal + API · Lisanssız · K")
    assert uzun.endswith(f" · {basvuru_service.ROLLER['santral_sahibi']} · 12 santral")
    assert "Z" not in uzun               # kuruluş payın tamamını aldı; santral adına yer kalmadı
    orta = kayit_adi("Konya Karapınar GES", "K" * 60, None, None, paket="izleme")
    assert orta == "Paket: İzleme · " + "K" * 60 + " · Konya Karapınar GES" and len(orta) <= 120
    for paket in basvuru_service.PAKETLER:                   # her birleşimde tavan ve baştaki seçim
        for tur in (None, *basvuru_service.SANTRAL_TURLERI):
            for api in (False, True):
                r = kayit_adi("Ş" * 120, "Ö" * 80, "toplayici", 99_999, paket=paket, santral_turu=tur, api_ihtiyaci=api)
                assert len(r) <= 120 and r.startswith(secim_etiketi(paket, tur, api)) and r.endswith("99999 santral")


def test_secim_etiketi_saf_ve_sozluk_disini_yazmaz():
    assert secim_etiketi() is None and secim_etiketi("altin", "hibrit", False) is None
    assert secim_etiketi("program", "lisansli", True) == "Paket: Program + API · Lisanslı"
    assert secim_etiketi(None, "lisanssiz", None) == "Lisanssız"
    assert max(len(secim_etiketi(p, t, True)) for p in basvuru_service.PAKETLER for t in basvuru_service.SANTRAL_TURLERI) <= 40
    assert kayit_adi("Deneme GES", "Örnek", "toplayici", 2) == "Örnek · Deneme GES · Toplayıcı · 2 santral"   # seçimsiz: eski biçim


def test_sahip_bildirimi_paketi_ve_kaynagi_tasir(istemci):
    istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", "kurulus_adi": "Örnek", "paket": "kurumsal",
                                             "santral_turu": "lisansli", "api_ihtiyaci": True, "kaynak": "fiyatlandirma"})
    sahip = next(p for p in istemci.postalar if p[0] == "sahip@ornek.test")
    assert sahip[1] == "[PVQuant] Yeni vitrin başvurusu — Paket: Kurumsal + API · Lisanslı"
    for satir in ("Paket: Çoklu Santral ve Kurumsal\n", "API erişimi: istendi\n", "Santral türü: Lisanslı\n", "Kaynak: fiyatlandırma sayfası\n"):
        assert satir in sahip[2]
    teyit = next(p for p in istemci.postalar if p[0] == "a@ornek.test")
    assert "Paket: Çoklu Santral ve Kurumsal\n" in teyit[2]


def test_secimsiz_bildirim_konusu_degismedi(istemci):
    istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test"})
    sahip = next(p for p in istemci.postalar if p[0] == "sahip@ornek.test")
    assert sahip[1] == "[PVQuant] Yeni vitrin başvurusu" and "Paket" not in sahip[2] and "Kaynak" not in sahip[2]


def test_kaynak_etiketi_platform_listesinde():
    assert basvuru_service.KAYNAK_ETIKET["fiyatlandirma"] == "fiyatlandırma sayfası"
    assert set(basvuru_service.BASVURU_KAYNAKLARI) <= set(basvuru_service.KAYNAK_ETIKET)
    assert set(basvuru_service.PAKET_KISA) == set(basvuru_service.PAKETLER)
