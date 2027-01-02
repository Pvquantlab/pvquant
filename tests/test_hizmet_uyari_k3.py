"""13.12.2026 K-3 (FABLE_HANDOFF §3 B-5): mod_c_izleme koşusu hata verirse (`_logla_tek` → status='error', sonuc_json=NULL) son izleme satırı
boş okunuyor, önceki izleme uyarıları «çözüldü» sayılıyor ve kalite koşulu sürerken sahte «düzeldi» gidiyordu. Düzeltme: izleme sonucu
BİLİNMİYORSA (son satır NULL ya da pencerede satır yok) önceki izleme imzaları aktif kalır (yeniden gönderilmez), düzelme ancak başarılı
bir izleme koşusu uyarısız dönünce gider. İzleme işinin kendi hatası 2 saat boyunca «başarısız iş» olarak bildirilmeye devam eder."""
from __future__ import annotations

import datetime as dt
import json
import uuid
from contextlib import contextmanager

import pytest

from pvquant.services import hizmet_uyari_service as h

SIMDI = dt.datetime(2026, 12, 11, 8, 55, tzinfo=dt.timezone.utc)
P8 = "5405d559"
BOZ, KAP = f"mod_c_izleme|{P8}|bozulma", f"mod_c_izleme|{P8}|kapsama"
IZLEME_HATA = "mod_c_izleme|-|RuntimeError"


def _izleme(*kodlar):
    return json.dumps({"durum": "uyari" if kodlar else "ok", "uyarilar": [
        {"imza": f"mod_c_izleme|{P8}|{k}", "plant": P8, "zaman": "2026-12-11T06:45:00+00:00", "seviye": "dikkat", "metin": f"Karapınar: {k}"} for k in kodlar]})


class _Oturum:
    def __init__(self, hatalar=(), izleme=None, onceki=None):
        self.hatalar, self.izleme, self.onceki = list(hatalar), izleme, onceki

    def execute(self, sql, params=None):
        o, metin = self, str(sql)

        class R:
            def mappings(self):
                class M:
                    def all(self):
                        return o.hatalar
                return M()

            def scalar(self):
                return o.izleme if "mod_c_izleme" in metin else (json.dumps(o.onceki) if o.onceki is not None else None)
        return R()


def _b(**k):
    @contextmanager
    def b():
        yield _Oturum(**k)
    return b


def _onceki(gonderim_saat_once=2, **ek):
    z = (SIMDI - dt.timedelta(hours=gonderim_saat_once)).isoformat()
    return {"aktif": [BOZ, KAP], "gonderim": {BOZ: z, KAP: z}, **ek}


def _izleme_hata_satiri(dk):
    return {"job": "mod_c_izleme", "plant_id": None, "started": SIMDI - dt.timedelta(minutes=dk), "detail": "RuntimeError: izleme sorgusu düştü"}


@pytest.fixture
def kanal(monkeypatch):
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek")
    monkeypatch.setenv("PVQ_ALARM_TO", "ops@ornek.test")
    kutu = []
    return kutu, (lambda kime, konu, govde, html=None: kutu.append((konu, govde)) or True)


def test_k3_izleme_hatasi_sahte_duzelme_uretmez(kanal):
    """Yeniden üretim: izleme 06:45'te düştü (NULL), hata satırı 2 saatten eski → eski kod «düzeldi» gönderiyordu."""
    kutu, gonder = kanal
    r = h.calistir(SIMDI, gonder=gonder, baglam=_b(izleme=None, onceki=_onceki()))
    assert r["durum"] == "ok" and kutu == [] and sorted(r["aktif"]) == sorted([BOZ, KAP])
    assert r["izleme_durumu"] == "bilinmiyor" and sorted(r["izleme_aktif"]) == sorted([BOZ, KAP])
    assert r["gonderim"][BOZ] == (SIMDI - dt.timedelta(hours=2)).isoformat()          # tekilleme zamanı korunur, yeniden gönderim yok


def test_k3_gecici_hata_gercek_uyariyi_bastirmaz(kanal):
    """İzleme işinin kendi hatası (2 s içinde) başarısız iş olarak gider; önceki izleme uyarıları aktif kalır."""
    kutu, gonder = kanal
    r = h.calistir(SIMDI, gonder=gonder, baglam=_b(hatalar=[_izleme_hata_satiri(10)], izleme=None, onceki=_onceki()))
    assert r["durum"] == "uyari_gonderildi" and r["gonderilen"] == 1 and len(kutu) == 1
    assert kutu[0][0].startswith(f"{h.KONU_ONEK} 1 başarısız iş (") and "izleme uyarısı" not in kutu[0][0]
    assert set(r["aktif"]) == {BOZ, KAP, IZLEME_HATA} and r["izleme_durumu"] == "bilinmiyor"


def test_k3_ardisik_bilinmeyen_turlar_sessiz_ve_6_saat_sonra_hatirlatmaz(kanal):
    """Bilinmeyen durum sürdükçe taşınan imzalar ne düzelir ne de (metni olmadığından) yeniden gönderilir."""
    kutu, gonder = kanal
    durum = _onceki()
    for saat in (1, 6, 20):
        r = h.calistir(SIMDI + dt.timedelta(hours=saat), gonder=gonder, baglam=_b(izleme=None, onceki={k: durum[k] for k in ("aktif", "gonderim")}))
        durum = r
    assert kutu == [] and sorted(r["aktif"]) == sorted([BOZ, KAP])


def test_k3_izleme_geri_gelir_uyari_surer_kadans_ayni(kanal):
    kutu, gonder = kanal
    d1 = h.calistir(SIMDI, gonder=gonder, baglam=_b(izleme=None, onceki=_onceki()))
    r = h.calistir(SIMDI + dt.timedelta(hours=1), gonder=gonder, baglam=_b(izleme=_izleme("bozulma", "kapsama"), onceki={"aktif": d1["aktif"], "gonderim": d1["gonderim"]}))
    assert r["gonderilen"] == 0 and r["izleme_durumu"] == "ok" and kutu == []       # 3 sa önce bildirildi → sus
    r2 = h.calistir(SIMDI + dt.timedelta(hours=4), gonder=gonder, baglam=_b(izleme=_izleme("kapsama"), onceki={"aktif": r["aktif"], "gonderim": r["gonderim"]}))
    assert r2["gonderilen"] == 1 and "1 izleme uyarısı" in kutu[0][0] and r2["aktif"] == [KAP]   # 6 sa doldu → hatırlatma; bozulma çözüldü


def test_k3_gercek_duzelme_calisir(kanal):
    kutu, gonder = kanal
    r = h.calistir(SIMDI, gonder=gonder, baglam=_b(izleme=_izleme(), onceki=_onceki()))
    assert r["durum"] == "duzeldi" and len(kutu) == 1 and "düzeldi" in kutu[0][0] and r["aktif"] == []


def test_k3_eski_durum_bicimi_turetilir_hata_imzasi_tasinmaz(kanal):
    """Göç öncesi durum (izleme_aktif anahtarı yok): izleme imzaları biçimden türetilir; izleme işinin hata imzası (santral '-') taşınmaz."""
    kutu, gonder = kanal
    z = (SIMDI - dt.timedelta(hours=3)).isoformat()
    onceki = {"aktif": [KAP, IZLEME_HATA], "gonderim": {KAP: z, IZLEME_HATA: z}}
    r = h.calistir(SIMDI, gonder=gonder, baglam=_b(izleme=None, onceki=onceki))
    assert r["aktif"] == [KAP] and r["izleme_aktif"] == [KAP] and kutu == []        # hata 2 s penceresinden çıktı → çözüldü; izleme taşındı


def test_k3_pencerede_izleme_satiri_yoksa_da_bilinmiyor(kanal):
    kutu, gonder = kanal
    r = h.calistir(SIMDI, gonder=gonder, baglam=_b(izleme=None, onceki={"aktif": [], "gonderim": {}}))
    assert r["durum"] == "ok" and r["aktif"] == [] and r["izleme_durumu"] == "bilinmiyor" and kutu == []   # taşınacak bir şey yok, uydurma yok


# ---- gerçek DB: _logla_tek'in yazdığı NULL izleme satırı (CI servis DB'si; gelecek tarihli işaretli satırlar, sonda silinir) ----------
def test_k3_db_null_izleme_satiri_sahte_duzelme_yok(monkeypatch):
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    from pvquant.services import posta_service
    monkeypatch.setattr(posta_service, "yapilandirildi", lambda: True)
    isaret = f"K3-TEST-{uuid.uuid4().hex[:10]}"
    simdi = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) + dt.timedelta(days=401)
    z = (simdi - dt.timedelta(hours=3)).isoformat()
    kutu = []
    try:
        with sistem_baglami() as s:
            for job, bas, durum, sj in (
                ("mod_c_izleme", simdi - dt.timedelta(hours=26, minutes=-10), "ok", {"durum": "uyari", "uyarilar": [{"imza": KAP, "plant": P8, "seviye": "dikkat", "metin": "k"}]}),
                ("hizmet_uyari", simdi - dt.timedelta(hours=3), "ok", {"durum": "uyari_gonderildi", "aktif": [KAP], "izleme_aktif": [KAP], "gonderim": {KAP: z}}),
                ("mod_c_izleme", simdi - dt.timedelta(hours=2, minutes=10), "error", None),      # _logla_tek istisna satırı
            ):
                s.execute(text("INSERT INTO jobs_log(job, started, finished, status, detail, sonuc_json) VALUES(:j, :b, :b, :d, :det, CAST(:sj AS jsonb))"),
                          {"j": job, "b": bas, "d": durum, "det": f"{isaret}: test", "sj": (json.dumps(sj) if sj is not None else None)})
        r = h.calistir(simdi, gonder=lambda kime, konu, govde, html=None: kutu.append(konu) or True, kime="ops@ornek.test", baglam=sistem_baglami)
        assert r["durum"] == "ok" and kutu == [] and r["aktif"] == [KAP] and r["izleme_durumu"] == "bilinmiyor"
    finally:
        with sistem_baglami() as s:
            s.execute(text("DELETE FROM jobs_log WHERE detail LIKE :m"), {"m": f"{isaret}%"})
