"""D13 paket C ADAYI (20.12.2026) — iş hatasında «düzeldi» yalnız aynı işin başarılı YENİ koşusuyla (PVQ_UYARI_IS_DUZELME_KANITI=acik).

Bu bir KRİTİK AKIŞ POLİTİKASI değişikliğidir: varsayılan KAPALIDIR ve ayrı yamadadır. Kapalıyken bugünkü davranış aynen sürer
(tests/test_d13_0_mevcut_davranis.py::test_m10). Açıkken: iş hatası iki saatlik pencereden düşse de, aynı işin hatadan sonra başlamış
başarılı bir koşusu görülmeden «düzeldi — aktif uyarı kalmadı» mektubu GİTMEZ; hatırlatma sayısı değişmez."""
from __future__ import annotations

import pytest

import d13_arac as a
from d13_arac import anlik, h, ozetler, z

SKILL_IMZA = "gece_skill|-|RuntimeError"


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    monkeypatch.setenv("PVQ_UYARI_IS_DUZELME_KANITI", "acik")
    monkeypatch.delenv("PVQ_IZLEME_GUNLUK_OZET", raising=False)
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek.invalid")


def _hazir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(18, 6, 45), skill=[])                      # izleme bilinen ve uyarısız
    d.ekle("gece_skill", z(19, 3, 30), "error", None, "RuntimeError: karne yazılamadı")
    return d, k


def test_i01_is_hic_basarili_kosmadan_duzeldi_denmez():
    d, k = _hazir()
    sonuclar = [a.tur(d, k, z(19, s, 55)) for s in range(3, 24)]
    assert [m["konu"] for m in k.mektup] == ["[PVQuant uyarı] 1 başarısız iş (19.12 03:55 UTC)"]      # tek bildirim; düzeldi YOK; ek hatırlatma YOK
    assert all(r["aktif"] == [SKILL_IMZA] for r in sonuclar)                                           # pencereden çıktıktan sonra da açık
    assert sonuclar[-1]["bekleyen"][SKILL_IMZA]["zaman"] == z(19, 3, 30).isoformat() and sonuclar[-1]["bekleyen_sayisi"] == 1
    assert sonuclar[0]["bekleyen_sayisi"] == 0                                                         # pencere içindeyken «taşınan» değil, canlı sinyal


def test_i02_ayni_isin_basarili_yeni_kosusu_gelince_tek_duzeldi_mektubu():
    d, k = _hazir()
    for s in range(3, 24):
        a.tur(d, k, z(19, s, 55))
    d.ekle("gece_skill", z(20, 3, 30), "ok", {"durum": "ok"})                                          # ertesi gece iş başarıyla koştu
    for s in range(0, 12):
        a.tur(d, k, z(20, s, 55))
    assert [(m["zaman"], m["konu"]) for m in k.mektup][1:] == [(z(20, 3, 55), "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı")]
    son = [r for r in d.satirlar if r["job"] == "hizmet_uyari"][-1]
    assert '"bekleyen": {}' in son["sonuc_json"] and '"aktif": []' in son["sonuc_json"]


@pytest.mark.parametrize("ad,ekle", [
    ("hatadan_onceki_basari", lambda d: d.ekle("gece_skill", z(19, 2, 0), "ok", {"durum": "ok"})),             # eski başarı kanıt değildir
    ("atlanan_kosu", lambda d: d.ekle("gece_skill", z(20, 3, 30), "atlandi", {"durum": "atlandi"})),            # atlanan koşu başarı değildir
    ("baska_isin_basarisi", lambda d: d.ekle("gece_meteo", z(20, 1, 0), "ok", {"durum": "ok"})),
    ("baska_santralin_basarisi", lambda d: d.ekle("gece_skill", z(20, 3, 30), "ok", {"durum": "ok"}, plant_id=a.A_ID)),
])
def test_i03_olumlu_kanit_sayilmayanlar(ad, ekle):
    d, k = _hazir()
    for s in range(3, 24):
        a.tur(d, k, z(19, s, 55))
    ekle(d)
    r = [a.tur(d, k, z(20, s, 55)) for s in range(0, 12)][-1]
    assert r["aktif"] == [SKILL_IMZA] and len(k.mektup) == 1, ad


def test_i04_santral_bazli_is_hatasi_ayni_santralin_basarisiyla_kapanir():
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(18, 6, 45), skill=[])
    d.ekle("golge_tahmin", z(19, 2, 10), "error", None, "TimeoutError: gefs", plant_id=a.A_ID)
    d.ekle("golge_tahmin", z(19, 2, 11), "error", None, "TimeoutError: gefs", plant_id=a.B_ID)
    for s in range(2, 10):
        a.tur(d, k, z(19, s, 55))
    d.ekle("golge_tahmin", z(20, 2, 10), "ok", {"durum": "ok"}, plant_id=a.A_ID)                       # yalnız GES A düzeldi
    r = a.tur(d, k, z(20, 2, 55))
    assert r["aktif"] == ["golge_tahmin|bbbbbbbb|TimeoutError"] and len(k.mektup) == 1                 # B hâlâ açık → «düzeldi» yok
    d.ekle("golge_tahmin", z(20, 3, 10), "ok", {"durum": "ok"}, plant_id=a.B_ID)
    a.tur(d, k, z(20, 3, 55))
    assert k.mektup[-1]["konu"] == "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı" and len(k.mektup) == 2


def test_i05_hata_yinelenirse_yeniden_bildirilir_ve_kanit_zamani_ilerler():
    d, k = _hazir()
    for s in range(3, 24):
        a.tur(d, k, z(19, s, 55))
    d.ekle("gece_skill", z(20, 3, 30), "error", None, "RuntimeError: karne yazılamadı")                # ertesi gece yine düştü
    r = a.tur(d, k, z(20, 3, 55))
    assert len(k.mektup) == 2 and "1 başarısız iş" in k.mektup[1]["konu"] and r["bekleyen"][SKILL_IMZA]["zaman"] == z(20, 3, 30).isoformat()
    d.ekle("gece_skill", z(20, 3, 40), "ok", {"durum": "ok"})                                          # 19'undaki hatadan sonra ama 20'sindeki İLE aynı gece: 03:40 > 03:30 → kanıt
    for s in range(4, 8):
        a.tur(d, k, z(20, s, 55))
    assert k.mektup[-1]["konu"] == "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı" and k.mektup[-1]["zaman"] == z(20, 5, 55)   # pencereden çıkınca, kanıtla


def test_i06_kanit_gelmeyen_kayit_sure_dolunca_duzeldi_denmeden_birakilir():
    d, k = _hazir()
    a.tur(d, k, z(19, 3, 55)); a.tur(d, k, z(19, 6, 55))
    gec = z(19, 3, 30) + a.dt.timedelta(days=h.BEKLEYEN_AZAMI_GUN, hours=1)
    r = a.tur(d, k, gec)
    assert r["aktif"] == [] and r["bekleyen"] == {} and len(k.mektup) == 1                             # bırakıldı; «düzeldi» mektubu YOK
    r = a.tur(d, k, gec + a.dt.timedelta(hours=1))
    assert len(k.mektup) == 1


def test_i07_bayrak_sonradan_acilirsa_onceden_aktif_is_hatasi_korunur(monkeypatch):
    """Geçiş: bayrak kapalıyken bildirilmiş ve hâlâ aktif iş hatası, bayrak açıldıktan sonra pencereden çıksa da açık kalır."""
    d, k = _hazir()
    monkeypatch.delenv("PVQ_UYARI_IS_DUZELME_KANITI")
    a.tur(d, k, z(19, 3, 55)); a.tur(d, k, z(19, 4, 55))
    monkeypatch.setenv("PVQ_UYARI_IS_DUZELME_KANITI", "acik")
    r = [a.tur(d, k, z(19, s, 55)) for s in range(5, 12)][-1]
    assert r["aktif"] == [SKILL_IMZA] and len(k.mektup) == 1
    d.ekle("gece_skill", z(19, 12, 30), "ok", {"durum": "ok"})                                         # elle yeniden koşu başarılı
    a.tur(d, k, z(19, 12, 55))
    assert k.mektup[-1]["konu"] == "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"


def test_i08_gunluk_ozetle_birlikte_izleme_uyarilari_ve_is_hatasi_ayri_ayri_kapanir(monkeypatch):
    monkeypatch.setenv("PVQ_IZLEME_GUNLUK_OZET", "acik")
    d, k = a.Defter(), a.Kutu()
    a.izleme_kos(d, z(19, 6, 45))
    d.ekle("gece_skill", z(19, 6, 30), "error", None, "RuntimeError: karne yazılamadı")
    a.gun_kos(d, k, 19, range(6, 24))
    assert [m["tur"] for m in k.mektup] == ["anlik", "ozet"]
    a.izleme_kos(d, z(20, 6, 45), skill=a.hepsi_duzelir())                                             # izleme uyarıları olumlu kanıtla düzeldi; iş hâlâ başarısız
    r = a.tur(d, k, z(20, 6, 55))
    assert r["aktif"] == [SKILL_IMZA] and len(ozetler(k)) == 2 and ozetler(k)[1]["metin"].count("[Düzeldi]") == 4
    assert not [m for m in k.mektup if "düzeldi —" in m["konu"]]                                       # toplu «düzeldi» yok: iş hatası açık
    d.ekle("gece_skill", z(20, 7, 30), "ok", {"durum": "ok"})
    a.tur(d, k, z(20, 7, 55))
    assert anlik(k)[-1]["konu"] == "[PVQuant uyarı] düzeldi — aktif uyarı kalmadı"


def test_i09_varsayilan_kapali_ve_compose_gecisi(monkeypatch):
    from pathlib import Path
    monkeypatch.delenv("PVQ_UYARI_IS_DUZELME_KANITI")
    assert h.is_kaniti_etkin() is False
    d, k = _hazir()
    r = a.tur(d, k, z(19, 3, 55))
    assert "bekleyen" not in r
    worker = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_text().split("\n  worker:")[1].split("\n  api:")[0]
    assert "PVQ_UYARI_IS_DUZELME_KANITI: ${PVQ_UYARI_IS_DUZELME_KANITI:-}" in worker
