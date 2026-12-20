"""D13 paket E/D (20.12.2026) — posta kapısında teslim durumu: `posta_service.gonder_ayrintili` / `gonder_durumlu`.

Yerel SAHTE SMTP sunucusuyla (127.0.0.1, rastgele port; gerçek SMTP'ye bağlanılmaz) dört senaryo: kesin red, kısmi alıcı reddi,
belirsiz teslim, DATA kabulünden sonra QUIT hatası. Kabul: belirsiz teslim başarılı GÖSTERİLMEZ; kapanış hatası kabul edilmiş mektubu
başarısız SAYMAZ; kısmi ret görünür olur; Message-ID yalnız iz sürmek içindir. Eski `gonder` işlevi DEĞİŞMEDİ (ayrı dosyada belgelenir:
tests/test_d13_0_mevcut_davranis.py)."""
from __future__ import annotations

import email
from email import policy

import pytest

from d13_arac import SahteSMTP
from pvquant.services import posta_service

KIME = "ops@alici.ornek.invalid"
IKI = "ops@alici.ornek.invalid, nobet@alici.ornek.invalid"
KIMLIK = "<izleme-ozet.0123456789abcdef01234567@gonderen.ornek.invalid>"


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


def test_e01_kabul_utf8_multipart_message_id_ve_tarih(sunucu):
    s = sunucu()
    r = posta_service.gonder_ayrintili(KIME, "[PVQuant] İzleme özeti · ş ğ ü", "düz metin çğış", "<p>çğış</p>", KIMLIK)
    assert r == {"durum": "kabul", "asama": "kabul", "neden": "", "alici": 1, "reddedilen": 0}
    assert len(s.kabul) == 1 and s.kabul[0]["alicilar"] == [KIME] and s.kabul[0]["gonderici"] == "pvquant@gonderen.ornek.invalid"
    m = email.message_from_bytes(s.kabul[0]["ham"], policy=policy.default)
    assert m["Message-ID"] == KIMLIK and m["Date"] and m["Subject"] == "[PVQuant] İzleme özeti · ş ğ ü" and m["To"] == KIME
    p = list(m.iter_parts())
    assert m.get_content_type() == "multipart/alternative" and [x.get_content_type() for x in p] == ["text/plain", "text/html"]
    assert all(x.get_content_charset() == "utf-8" for x in p) and p[0].get_content().strip() == "düz metin çğış" and p[1].get_content().strip() == "<p>çğış</p>"
    assert s.komutlar[-1] == "QUIT"                                              # bağlantı düzgün kapatıldı
    assert posta_service.gonder_durumlu(KIME, "k", "g") == "kabul" and len(s.kabul) == 2


@pytest.mark.parametrize("ad,senaryo", [
    ("butun_alicilar_reddedildi", {"alici_red": {"ops@alici.ornek.invalid"}}),
    ("gonderici_reddedildi", {"gonderici_red": True}),
    ("data_komutu_reddedildi", {"data_komut": "554 islem reddedildi"}),
    ("govdeye_kalici_ret", {"govde": "554 icerik reddedildi"}),
    ("govdeye_gecici_ret", {"govde": "451 daha sonra deneyin"}),
    ("selamlama_reddi", {"selam": "554 hizmet yok"}),
])
def test_e02_kesin_red_basarili_isaretlenmez(sunucu, ad, senaryo):
    s = sunucu(**senaryo)
    r = posta_service.gonder_ayrintili(KIME, "konu", "gövde", None, KIMLIK)
    assert r["durum"] == "red" and r["neden"], r                                 # sunucu açıkça reddetti → KESİN gönderilmedi
    assert s.kabul == [] and s.belirsiz is None
    assert posta_service.gonder_durumlu(KIME, "konu", "gövde") == "red"
    if ad == "butun_alicilar_reddedildi":
        assert r["reddedilen"] == 1 and r["alici"] == 1


def test_e02b_baglanti_kurulamazsa_ve_yapilandirma_yoksa_red(monkeypatch):
    s = SahteSMTP()
    s.ortam(monkeypatch)
    s.kapat()                                                                    # port kapandı: bağlantı reddedilir
    r = posta_service.gonder_ayrintili(KIME, "konu", "gövde")
    assert r["durum"] == "red" and r["asama"] == "baglanti"
    monkeypatch.delenv("PVQ_SMTP_HOST")
    assert posta_service.gonder_ayrintili(KIME, "konu", "gövde")["asama"] == "yapilandirma"
    monkeypatch.setenv("PVQ_SMTP_HOST", "127.0.0.1")
    assert posta_service.gonder_ayrintili("", "konu", "gövde")["durum"] == "red"


def test_e03_kismi_alici_reddi_gorunur_ve_kabul_edilen_alici_mektubu_alir(sunucu):
    s = sunucu(alici_red={"nobet@alici.ornek.invalid"})
    r = posta_service.gonder_ayrintili(IKI, "konu", "gövde", None, KIMLIK)
    assert r == {"durum": "kismi", "asama": "kabul", "neden": "", "alici": 2, "reddedilen": 1}
    assert len(s.kabul) == 1 and s.kabul[0]["alicilar"] == ["ops@alici.ornek.invalid"]    # mektup bir alıcıya GİTTİ: yeniden göndermek ona çift olur
    assert posta_service.gonder_durumlu(IKI, "konu", "gövde") == "kismi"


def test_e04_belirsiz_teslim_basarili_gosterilmez(sunucu):
    """Sunucu gövdeyi aldı ama yanıt veremeden bağlantı koptu: gönderici teslim edildi mi BİLEMEZ → 'belirsiz' (kabul değil, red değil)."""
    s = sunucu(govde="KOP")
    r = posta_service.gonder_ayrintili(KIME, "konu", "gövde", None, KIMLIK)
    assert r["durum"] == "belirsiz" and r["asama"] == "govde" and r["neden"]
    assert s.kabul == [] and s.belirsiz is not None and KIMLIK.encode() in s.belirsiz     # gövde sunucuya ULAŞTI: «red» demek yanlış olurdu
    assert posta_service.gonder_durumlu(KIME, "konu", "gövde") == "belirsiz"


@pytest.mark.parametrize("quit", ["451 kapanis hatasi", "554 hata", "KOP"])
def test_e05_data_kabulunden_sonra_quit_hatasi_kabulu_bozmaz(sunucu, quit):
    s = sunucu(quit=quit)
    r = posta_service.gonder_ayrintili(KIME, "konu", "gövde", None, KIMLIK)
    assert r["durum"] == "kabul" and len(s.kabul) == 1                            # mektup alındı; kapanış hatası yeniden gönderim NEDENİ DEĞİL
    assert posta_service.gonder_durumlu(KIME, "konu", "gövde") == "kabul" and len(s.kabul) == 2


def test_e06_message_id_alani_gonderici_adresinden_gelir_uydurulmaz(monkeypatch):
    for k in ("PVQ_SMTP_FROM", "PVQ_SMTP_USER"):
        monkeypatch.delenv(k, raising=False)
    assert posta_service.kimlik_alani() == "pvquant.invalid"                      # bilinmiyorsa ayrılmış, çözülmeyen ad
    monkeypatch.setenv("PVQ_SMTP_USER", "kullanici@posta.ornek.invalid")
    assert posta_service.kimlik_alani() == "posta.ornek.invalid"
    monkeypatch.setenv("PVQ_SMTP_FROM", "PVQuant <Bildirim@Gonderen.Ornek.Invalid>")
    assert posta_service.kimlik_alani() == "gonderen.ornek.invalid"
    for bozuk in ("adres-yok", "a@", "a@tekparca", "a@kötü alan.com", "a@x..y"):
        monkeypatch.setenv("PVQ_SMTP_FROM", bozuk)
        assert posta_service.kimlik_alani() == "pvquant.invalid", bozuk


def test_e07_message_id_verilmezse_baslik_yazilmaz_ve_duz_metin_tek_parca(sunucu):
    s = sunucu()
    assert posta_service.gonder_durumlu(KIME, "konu", "yalnız düz metin") == "kabul"
    m = email.message_from_bytes(s.kabul[0]["ham"], policy=policy.default)
    assert m["Message-ID"] is None and m.get_content_type() == "text/plain" and m.get_content().strip() == "yalnız düz metin"
