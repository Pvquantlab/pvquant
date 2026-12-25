"""MKT01 (24.12.2026) — vitrin başvuru ucu toplayıcı / DSG / santral sahibi alanlarını kabul eder; sözleşme geriye uyumlu.

DB'siz (servis içindeki oturum taklit edilir; `test_api_vitrin_basvuru.py` ile aynı yöntem). Şema değişmediği için yeni alanlar
`santral_adi` sütununa işlenir; INSERT'in sütun ve parametre kümesi eskisiyle aynıdır."""
import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
from pvquant.services import basvuru_service


@pytest.fixture()
def istemci(monkeypatch):
    kayitlar: list[dict] = []
    sorgular: list[str] = []

    class _SahteOturum:
        def execute(self, sql, p):
            sorgular.append(str(sql))
            assert set(p) == {"e", "a", "k"}, "INSERT parametreleri değişmedi (şema ve göç yok)"
            kayitlar.append({"eposta": p["e"], "santral_adi": p["a"], "kurulu_guc_kwp": p["k"]})

    class _SahteBaglam:
        def __enter__(self):
            return _SahteOturum()

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(basvuru_service, "sistem_baglami", lambda: _SahteBaglam())
    monkeypatch.setattr(basvuru_service.posta_service, "gonder", lambda *a, **k: False)
    api_main.limiter.reset()   # uçta saatlik sınır (10/saat) var: bu dosyanın istekleri sınıra takılmasın
    c = TestClient(api_main.app)
    c.kayitlar = kayitlar  # type: ignore[attr-defined]
    c.sorgular = sorgular  # type: ignore[attr-defined]
    yield c
    api_main.limiter.reset()   # ve sonraki dosyaların payını tüketmesin


def test_kurumsal_alanlar_tek_sutuna_islenir(istemci):
    y = istemci.post("/v1/vitrin/basvuru", json={
        "eposta": "Yetkili@Ornek-Enerji.test", "kurulus_adi": "  Örnek Enerji  ", "rol": "toplayici",
        "santral_sayisi": 12, "kurulu_guc_kwp": 48500})
    assert y.status_code == 200 and y.json() == {"tamam": True, "teyit": False}   # yanıt biçimi aynı
    assert istemci.kayitlar == [{"eposta": "yetkili@ornek-enerji.test",
                                 "santral_adi": "Örnek Enerji · Toplayıcı · 12 santral", "kurulu_guc_kwp": 48500.0}]
    assert "vitrin_basvurulari (eposta, santral_adi, kurulu_guc_kwp)" in istemci.sorgular[0]


@pytest.mark.parametrize("rol,ad", sorted(basvuru_service.ROLLER.items()))
def test_her_rol_gorunen_adiyla_yazilir(istemci, rol, ad):
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", "rol": rol})
    assert y.status_code == 200
    assert istemci.kayitlar[0]["santral_adi"] == ad


def test_tanimsiz_rol_422_kayit_dusmez(istemci):
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", "rol": "yonetici"})
    assert y.status_code == 422 and y.json()["detail"] == "Rol tanımsız."
    assert istemci.kayitlar == []


def test_eski_govde_birebir_ayni_kayit(istemci):
    """Yeni alan gönderilmeyen istek (eski istemci, eski sürüm sayfa) eskisiyle aynı satırı üretir."""
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "Ornek@Firma.test", "santral_adi": "Deneme GES", "kurulu_guc_kwp": 4514})
    assert y.status_code == 200
    assert istemci.kayitlar == [{"eposta": "ornek@firma.test", "santral_adi": "Deneme GES", "kurulu_guc_kwp": 4514.0}]
    istemci.post("/v1/vitrin/basvuru", json={"eposta": "yalniz@ornek.test"})
    assert istemci.kayitlar[1] == {"eposta": "yalniz@ornek.test", "santral_adi": None, "kurulu_guc_kwp": None}


@pytest.mark.parametrize("adet", [0, -3, 10**9])
def test_akil_disi_santral_sayisi_yok_sayilir(istemci, adet):
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "a@ornek.test", "kurulus_adi": "Örnek", "rol": "dsg", "santral_sayisi": adet})
    assert y.status_code == 200
    assert istemci.kayitlar[0]["santral_adi"] == "Örnek · DSG"


def test_balkupu_yeni_alanlarla_da_sessizce_yutulur(istemci):
    y = istemci.post("/v1/vitrin/basvuru", json={"eposta": "bot@ornek.test", "rol": "dsg", "kurulus_adi": "x", "web": "http://spam"})
    assert y.status_code == 200 and y.json()["tamam"] is True
    assert istemci.kayitlar == []


def test_kayit_adi_saf_ve_sutun_tavaninda():
    k = basvuru_service.kayit_adi
    assert k(None) is None and k("  ") is None
    assert k(" Deneme GES ") == "Deneme GES"                         # eski davranış
    assert k("Deneme GES", "Örnek Enerji", "santral_sahibi", 1) == "Örnek Enerji · Deneme GES · Santral sahibi · 1 santral"
    assert k(None, None, "bilinmeyen", None) is None                  # sözlükte olmayan rol metne sızmaz (uç ayrıca reddeder)
    uzun = k("S" * 200, "K" * 200, "toplayici", 99999)
    assert len(uzun) == 120 and uzun.startswith("K" * 80 + " · ")


def test_bildirim_postasi_kurumsal_alanlari_tasir(monkeypatch):
    class _S:
        def execute(self, *a, **k):
            return None

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    kutu: list[tuple[str, str, str]] = []
    monkeypatch.setattr(basvuru_service, "sistem_baglami", lambda: _S())
    monkeypatch.setattr(basvuru_service.posta_service, "gonder", lambda kime, konu, govde: kutu.append((kime, konu, govde)) or True)
    monkeypatch.setenv("PVQ_BILDIRIM_EPOSTA", "sahip@ornek.test")
    r = basvuru_service.kaydet("yetkili@ornek.test", None, 48500.0, kurulus_adi="Örnek Enerji", rol="dsg", santral_sayisi=12)
    assert r == {"tamam": True, "teyit": True}
    basvuran = next(g for kime, _, g in kutu if kime == "yetkili@ornek.test")
    sahip = next(g for kime, _, g in kutu if kime == "sahip@ornek.test")
    for metin in (basvuran, sahip):
        assert "Rol: DSG" in metin and "Santral sayısı: 12" in metin
    assert "Kuruluş: Örnek Enerji" in basvuran and "Kurulu güç: 48.5 MW" in basvuran
    assert "Santral: Örnek Enerji · DSG · 12 santral" in sahip
