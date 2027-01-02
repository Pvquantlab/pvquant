"""D13 paket E ADAYI (20.12.2026) — KRİTİK (anlık) bildirim yolunun teslim kuralı. AYRI, KAPALI, AÇIKÇA İŞARETLİ.

Bu dosyadaki «aday» testleri kritik yolun YENİDEN DENEME KURALINI değiştiren iki bayrağı sınar; ikisi de varsayılan KAPALIDIR:
  PVQ_UYARI_TESLIM_DURUMU=acik → anlık yol `posta_service.gonder_ayrintili` kullanır (kabul / kismi / red / belirsiz)
  PVQ_UYARI_KRITIK_KONU=acik   → mektupta kritik uyarı varsa konu öneki «[PVQuant KRİTİK]» (D13-09)
Bayraklar kapalıyken bugünkü davranış aynen sürer (ilk testler bunu uçtan uca, sahte SMTP ile belgeler).
Bütün gönderimler 127.0.0.1 üzerindeki SAHTE SMTP sunucusuna gider; gerçek SMTP'ye bağlanılmaz."""
from __future__ import annotations

from pathlib import Path

import pytest

import d13_arac as a
from d13_arac import SahteSMTP, h, z

IKI = "ops@alici.ornek.invalid, nobet@alici.ornek.invalid"


@pytest.fixture
def sunucu(monkeypatch):
    for ad in ("PVQ_UYARI_TESLIM_DURUMU", "PVQ_UYARI_KRITIK_KONU", "PVQ_IZLEME_GUNLUK_OZET", "PVQ_UYARI_KILIT", "PVQ_UYARI_IS_DUZELME_KANITI"):
        monkeypatch.delenv(ad, raising=False)
    acik = []

    def kur(**senaryo):
        s = SahteSMTP(**senaryo)
        s.ortam(monkeypatch)
        acik.append(s)
        return s
    yield kur
    for s in acik:
        s.kapat()


def tur(d: a.Defter, simdi, kime=IKI):
    """Worker turu, GERÇEK posta kapısıyla (gonder verilmez → posta_service; hedef yerel sahte sunucu)."""
    try:
        r = h.calistir(simdi, kime=kime, baglam=d.baglam)
        d.ekle("hizmet_uyari", simdi, "atlandi" if r.get("durum") == "atlandi" else "ok", r)
        return r
    except Exception as e:   # noqa: BLE001
        d.ekle("hizmet_uyari", simdi, "error", None, f"{type(e).__name__}: {e}")
        return {"durum": "error", "hata": str(e)}


def _kritik_defter():
    d = a.Defter()
    a.izleme_kos(d, z(19, 6, 45), kosu_modu="C")   # iki santralde onaysız Mod C servisi → 2 kritik + 2 dikkat
    return d


# ------------------------------------------------------------------------------------------------------- bugünkü davranış (bayraklar kapalı)
def test_x01_BUGUN_quit_hatasi_kabul_edilmis_kritik_mektubu_bir_saat_sonra_yeniden_gonderir(sunucu):
    s = sunucu(quit="451 kapanis hatasi")
    d = _kritik_defter()
    assert tur(d, z(19, 6, 55))["durum"] == "error" and tur(d, z(19, 7, 55))["durum"] == "error"
    assert len(s.kabul) == 2                                                       # D13-06: aynı mektup her saat yeniden (sunucu ikisini de kabul etti)


def test_x02_BUGUN_kismi_alici_reddi_hicbir_yerde_gorunmez(sunucu):
    s = sunucu(alici_red={"nobet@alici.ornek.invalid"})
    r = tur(_kritik_defter(), z(19, 6, 55))
    assert r["durum"] == "uyari_gonderildi" and "teslim" not in r and "reddedilen_alici" not in r and s.kabul[0]["alicilar"] == ["ops@alici.ornek.invalid"]


# ------------------------------------------------------------------------------------------------------- ADAY: PVQ_UYARI_TESLIM_DURUMU=acik
@pytest.mark.parametrize("quit", ["451 kapanis hatasi", "KOP"])
def test_x03_ADAY_quit_hatasi_kabulu_bozmaz_mektup_yinelenmez(sunucu, monkeypatch, quit):
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", "acik")
    s = sunucu(quit=quit)
    d = _kritik_defter()
    r = tur(d, z(19, 6, 55))
    assert r["durum"] == "uyari_gonderildi" and r["teslim"] == "kabul" and r["gonderilen"] == 4
    for saat in range(7, 12):
        tur(d, z(19, saat, 55))
    assert len(s.kabul) == 1                                                       # 6 saat dolmadan yeniden gönderim yok
    tur(d, z(19, 12, 55))
    assert len(s.kabul) == 2                                                       # 6 saatlik hatırlatma kuralı DEĞİŞMEDİ


def test_x04_ADAY_kismi_alici_reddi_kayda_gecer_kabul_edene_yeniden_gonderilmez(sunucu, monkeypatch, capsys):
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", "acik")
    s = sunucu(alici_red={"nobet@alici.ornek.invalid"})
    d = _kritik_defter()
    r = tur(d, z(19, 6, 55))
    assert r["durum"] == "uyari_kismi_teslim" and r["teslim"] == "kismi" and r["reddedilen_alici"] == 1 and r["gonderilen"] == 4
    assert tur(d, z(19, 7, 55))["gonderilen"] == 0 and len(s.kabul) == 1
    cikti = capsys.readouterr().out
    assert "[posta][kismi]" in cikti and "nobet@" not in cikti                     # günlükte sayı var, adres yok


def test_x05_ADAY_belirsiz_teslim_basarili_gosterilmez_ve_yeniden_denenir(sunucu, monkeypatch):
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", "acik")
    s = sunucu(govde="KOP")
    d = _kritik_defter()
    r = tur(d, z(19, 6, 55))
    assert r["durum"] == "error" and "BELİRSİZ" in r["hata"] and "başarılı sayılmadı" in r["hata"]
    satir = [x for x in d.satirlar if x["job"] == "hizmet_uyari"][-1]
    assert satir["status"] == "error" and satir["sonuc_json"] is None              # durum İLERLEMEDİ: «gönderildi» kaydı yok
    s.senaryo.clear()                                                              # sunucu düzeldi
    r = tur(d, z(19, 7, 55))
    assert r["durum"] == "uyari_gonderildi" and r["teslim"] == "kabul" and len(s.kabul) == 1
    assert s.belirsiz is not None                                                  # ilk kopya ulaşmış da olabilir: çift teslim olasılığı AÇIKÇA kabul edilir


@pytest.mark.parametrize("senaryo", [{"gonderici_red": True}, {"alici_red": {"ops@alici.ornek.invalid", "nobet@alici.ornek.invalid"}},
                                     {"govde": "554 icerik reddedildi"}, {"data_komut": "451 simdi olmaz"}])
def test_x06_ADAY_kesin_red_bugunku_gibi_is_hatasi_ve_sonraki_turda_yeniden(sunucu, monkeypatch, senaryo):
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", "acik")
    s = sunucu(**senaryo)
    d = _kritik_defter()
    r = tur(d, z(19, 6, 55))
    assert r["durum"] == "error" and "gönderilemedi" in r["hata"] and s.kabul == []
    s.senaryo.clear()
    assert tur(d, z(19, 7, 55))["durum"] == "uyari_gonderildi" and len(s.kabul) == 1


@pytest.mark.parametrize("bayrak,beklenen", [("kapali", 2), ("acik", 1)])
def test_x07_duzeldi_mektubu_quit_hatasinda_bugun_iki_kez_adayla_bir_kez(sunucu, monkeypatch, bayrak, beklenen):
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", bayrak)
    s = sunucu()
    d = a.Defter()
    a.izleme_kos(d, z(19, 6, 45))
    tur(d, z(19, 6, 55))
    a.izleme_kos(d, z(20, 6, 45), skill=a.hepsi_duzelir())
    s.senaryo["quit"] = "451 kapanis hatasi"
    tur(d, z(20, 6, 55)); tur(d, z(20, 7, 55))
    duzeldi = [m for m in s.kabul if b"aktif uyar" in m["ham"] or "düzeldi" in _konu(m)]
    assert len(duzeldi) == beklenen


def _konu(m) -> str:
    import email
    from email import policy
    return str(email.message_from_bytes(m["ham"], policy=policy.default)["Subject"])


# ------------------------------------------------------------------------------------------------------- ADAY: PVQ_UYARI_KRITIK_KONU=acik (D13-09)
def test_x08_kritik_konu_oneki_yalniz_bayrak_acik_ve_kritik_varken(sunucu, monkeypatch):
    s = sunucu()
    tur(_kritik_defter(), z(19, 6, 55))
    assert _konu(s.kabul[0]).startswith("[PVQuant uyarı] 4 izleme uyarısı")        # bugün: kritik ile dikkat konuda ayrışmaz
    monkeypatch.setenv("PVQ_UYARI_KRITIK_KONU", "acik")
    tur(_kritik_defter(), z(19, 6, 55))
    assert _konu(s.kabul[1]) == "[PVQuant KRİTİK] 4 izleme uyarısı (19.12 06:55 UTC)"
    d = a.Defter()                                                                 # yalnız dikkat + iş hatası → önek DEĞİŞMEZ (eski süzgeçler çalışır)
    a.izleme_kos(d, z(19, 6, 45))
    d.ekle("gece_skill", z(19, 6, 30), "error", None, "RuntimeError: karne yazılamadı")
    tur(d, z(19, 6, 55))
    assert _konu(s.kabul[2]) == "[PVQuant uyarı] 1 başarısız iş + 4 izleme uyarısı (19.12 06:55 UTC)"
    a.izleme_kos(d, z(20, 6, 45), skill=a.hepsi_duzelir())
    tur(d, z(20, 6, 55))
    assert _konu(s.kabul[3]) == "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"


def test_x09_ozet_acikken_kritik_onek_yalniz_anlik_mektupta(sunucu, monkeypatch):
    monkeypatch.setenv("PVQ_UYARI_KRITIK_KONU", "acik")
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", "acik")
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    s = sunucu()
    r = tur(_kritik_defter(), z(19, 6, 55))
    konular = [_konu(m) for m in s.kabul]
    assert konular[0] == "[PVQuant KRİTİK] 2 izleme uyarısı (19.12 06:55 UTC)" and konular[1].startswith("[PVQuant] ") and len(konular) == 2
    assert r["teslim"] == "kabul" and r["ozet_gonderilen"] == 1


# ------------------------------------------------------------------------------------------------------- varsayılan kapalı
def test_x10_varsayilan_kapali_eski_gonder_cagrilir_ve_compose_gecisi(sunucu, monkeypatch):
    from pvquant.services import posta_service
    cagri = []
    monkeypatch.setattr(posta_service, "gonder", lambda *a_, **k_: cagri.append("gonder") or True)
    monkeypatch.setattr(posta_service, "gonder_ayrintili", lambda *a_, **k_: cagri.append("ayrintili") or {"durum": "kabul", "reddedilen": 0})
    sunucu()
    assert h.teslim_durumu_etkin() is False and h.kritik_konu_etkin() is False
    r = tur(_kritik_defter(), z(19, 6, 55))
    assert cagri == ["gonder"] and "teslim" not in r
    monkeypatch.setenv("PVQ_UYARI_TESLIM_DURUMU", "acik")
    tur(_kritik_defter(), z(19, 6, 55))
    assert cagri == ["gonder", "ayrintili"]
    worker = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text().split("\n  worker:")[1].split("\n  api:")[0]
    assert "PVQ_UYARI_TESLIM_DURUMU: ${PVQ_UYARI_TESLIM_DURUMU:-}" in worker and "PVQ_UYARI_KRITIK_KONU: ${PVQ_UYARI_KRITIK_KONU:-}" in worker
