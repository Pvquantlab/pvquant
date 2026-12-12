"""12.12.2026 bildirim düzeltmesi (FABLE_HANDOFF §5–6): D-1 başarısız iş / izleme uyarısı ayrımı (konu + iki bölüm + «düzeldi» metni),
D-2 tekilleme durumunu yalnız durum taşıyan hizmet_uyari satırından okuma. Kadans (PENCERE_SAAT=2, TEKRAR_SAAT=6, 26 s izleme penceresi),
imza biçimi, sır süzgeci ve gerçek uyarılar DEĞİŞMEZ. T1–T7 sahte oturumla, T9–T10 gerçek DB ile (CI servis DB'si)."""
from __future__ import annotations

import datetime as dt
import json
import uuid
from contextlib import contextmanager

import pytest

from pvquant.services import hizmet_uyari_service as h

SIMDI = dt.datetime(2026, 12, 10, 20, 55, tzinfo=dt.timezone.utc)
IZLEME_ZAMAN = "2026-12-10T06:45:00.003826+00:00"
P8 = "5405d559"


def _izleme(*uyarilar):
    return json.dumps({"durum": "uyari", "uyarilar": list(uyarilar)})


def _u(kod, seviye="dikkat", metin="Karapınar RT-2579: örnek"):
    return {"imza": f"mod_c_izleme|{P8}|{kod}", "job": "mod_c_izleme", "plant": P8, "zaman": IZLEME_ZAMAN, "seviye": seviye, "metin": metin}


BOZULMA = _u("bozulma", metin="Karapınar RT-2579: Mod B 7 g WMAPE %58.0 − 30 g %21.7 = +36.3 pt (> 5)")
KAPSAMA = _u("kapsama", metin="Karapınar RT-2579: PICP80 7 g %73 dar (hedef 75–85)")
BILGI = _u("c_servis_edilmiyor", seviye="bilgi", metin="kalibrasyon C, servis {'B': 21}")


def _hata(dk=20):
    return {"job": "gece_meteo", "plant_id": "8d9acd11-aaaa", "started": SIMDI - dt.timedelta(minutes=dk),
            "detail": "OperationalError: connection to postgresql://u:gizli@db:5432 failed"}


class _Oturum:
    """Sahte DB: SQL metnine göre izleme sonucu / error satırları / önceki hizmet_uyari durumu."""
    def __init__(self, hatalar=(), izleme=None, onceki=None):
        self.hatalar, self.izleme, self.onceki, self.sorgular = list(hatalar), izleme, onceki, []

    def execute(self, sql, params=None):
        o, metin = self, str(sql)
        o.sorgular.append(metin)

        class R:
            def mappings(self):
                class M:
                    def all(self):
                        return o.hatalar
                return M()

            def scalar(self):
                return o.izleme if "mod_c_izleme" in metin else (json.dumps(o.onceki) if o.onceki is not None else None)
        return R()


def _baglam(**k):
    oturum = _Oturum(**k)

    @contextmanager
    def b():
        yield oturum
    b.oturum = oturum
    return b


@pytest.fixture
def kanal(monkeypatch):
    monkeypatch.setenv("PVQ_SMTP_HOST", "smtp.ornek")
    monkeypatch.setenv("PVQ_ALARM_TO", "ops@ornek.test")
    kutu = []
    return kutu, (lambda kime, konu, govde, html=None: kutu.append((kime, konu, govde)) or True)


def test_t1_yalniz_izleme_basarisiz_is_demez(kanal):
    kutu, gonder = kanal
    r = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(izleme=_izleme(BOZULMA, KAPSAMA, BILGI)))
    assert r["durum"] == "uyari_gonderildi" and r["gonderilen"] == 2 and len(kutu) == 1
    _, konu, govde = kutu[0]
    assert konu == f"{h.KONU_ONEK} 2 izleme uyarısı (10.12 20:55 UTC)" and "başarısız iş" not in konu
    assert "son 2 saat" not in govde and "Başarısız işler" not in govde and "İzleme uyarıları" in govde
    assert "mod_c_izleme" in govde and P8 in govde and "06:45" in govde and "c_servis_edilmiyor" not in govde   # bilgi süzülür


def test_t2_karisik_iki_bolum_ve_sir_maskesi(kanal):
    kutu, gonder = kanal
    r = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(hatalar=[_hata()], izleme=_izleme(KAPSAMA)))
    assert r["gonderilen"] == 2 and len(kutu) == 1
    _, konu, govde = kutu[0]
    assert konu == f"{h.KONU_ONEK} 1 başarısız iş + 1 izleme uyarısı (10.12 20:55 UTC)"
    b1, b2 = govde.index("Başarısız işler (son 2 saat"), govde.index("İzleme uyarıları")
    assert b1 < govde.index("gece_meteo") < b2 < govde.index("PICP80")          # hata kendi bölümünde, izleme kendi bölümünde
    assert "gizli" not in govde and "://***@" in govde


def test_t3_yalniz_hata(kanal):
    kutu, gonder = kanal
    r = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(hatalar=[_hata(), _hata(dk=50)]))
    assert r["gonderilen"] == 1
    _, konu, govde = kutu[0]
    assert konu == f"{h.KONU_ONEK} 1 başarısız iş (10.12 20:55 UTC)" and "izleme" not in konu
    assert "Başarısız işler (son 2 saat, jobs_log status='error')" in govde and "İzleme uyarıları" not in govde


def test_t4_kritik_gider_bilgi_gitmez(kanal):
    kutu, gonder = kanal
    kritik = _u("c_onaysiz_servis", seviye="kritik", metin="Mod C servis edilmiş ama santral onay kaydı açık değil")
    r = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(izleme=_izleme(kritik, BILGI)))
    assert r["gonderilen"] == 1 and "[kritik]" in kutu[0][2] and "1 izleme uyarısı" in kutu[0][1]
    kutu.clear()
    r2 = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(izleme=_izleme(BILGI)))
    assert r2["durum"] == "ok" and r2["gonderilen"] == 0 and r2["aktif"] == [] and kutu == []


def test_t5_izleme_duzelince_tek_mektup(kanal):
    kutu, gonder = kanal
    onceki = {"aktif": [KAPSAMA["imza"]], "gonderim": {KAPSAMA["imza"]: (SIMDI - dt.timedelta(hours=3)).isoformat()}}
    r = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(izleme=_izleme(), onceki=onceki))
    assert r["durum"] == "duzeldi" and len(kutu) == 1 and kutu[0][1] == f"{h.KONU_ONEK} düzeldi — aktif uyarı kalmadı"
    assert "izleme uyarıları" in kutu[0][2] and "düzeldi" in kutu[0][1]
    r2 = h.calistir(SIMDI + dt.timedelta(hours=1), gonder=gonder, baglam=_baglam(izleme=_izleme(), onceki={"aktif": r["aktif"], "gonderim": r["gonderim"]}))
    assert r2["durum"] == "ok" and len(kutu) == 1


def test_t6_kadans_degismez(kanal):
    kutu, gonder = kanal
    iz = _izleme(BOZULMA, KAPSAMA)
    r0 = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(izleme=iz))
    durum = {"aktif": r0["aktif"], "gonderim": r0["gonderim"]}
    sayilar = []
    for saat in (1, 2, 6):
        r = h.calistir(SIMDI + dt.timedelta(hours=saat), gonder=gonder, baglam=_baglam(izleme=iz, onceki=durum))
        sayilar.append(r["gonderilen"])
    assert r0["gonderilen"] == 2 and sayilar == [0, 0, 2] and len(kutu) == 2      # +1/+2 sa sessiz, +6 sa hatırlatma (iki imza tek mektupta)


def test_t7_metin_degisikligi_durumu_degistirmez(kanal):
    kutu, gonder = kanal
    oturum = _Oturum(hatalar=[_hata()], izleme=_izleme(BOZULMA, KAPSAMA))
    sg, onceki = h.sinyaller(oturum, SIMDI), h.onceki_durum(oturum)
    k = h.karar(sg, onceki, SIMDI)
    r = h.calistir(SIMDI, gonder=gonder, baglam=_baglam(hatalar=[_hata()], izleme=_izleme(BOZULMA, KAPSAMA)))
    assert r["aktif"] == k["aktif"] and r["gonderilen"] == len(k["gonderilecek"]) == 3
    assert r["gonderim"] == {g["imza"]: SIMDI.isoformat() for g in k["gonderilecek"]}
    assert {g["tur"] for g in sg} == {"hata", "izleme"} and all(set(g) >= {"imza", "job", "plant", "zaman", "metin", "tur"} for g in sg)


def test_t8_onceki_durum_sorgusu_null_satiri_atlar():
    """D-2 sözleşmesi (sahte oturum): sorgu sonuc_json IS NOT NULL süzgeci taşır; durum yoksa boş başlar."""
    oturum = _Oturum()
    assert h.onceki_durum(oturum) == {"aktif": [], "gonderim": {}}
    assert "sonuc_json IS NOT NULL" in oturum.sorgular[-1] and "job = :j" in oturum.sorgular[-1]


# ---------------------------------------------------------------- T9/T10: gerçek DB (CI servis DB'si, sistem bağlamı) --------------
def _db_satirlari(isaret, satirlar):
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        for job, bas, durum, sj in satirlar:
            s.execute(text("INSERT INTO jobs_log(job, started, finished, status, detail, sonuc_json) VALUES(:j, :b, :b, :d, :det, CAST(:sj AS jsonb))"),
                      {"j": job, "b": bas, "d": durum, "det": f"{isaret}: test", "sj": (json.dumps(sj) if sj is not None else None)})


def _db_temizle(isaret):
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        s.execute(text("DELETE FROM jobs_log WHERE detail LIKE :m"), {"m": f"{isaret}%"})


@pytest.fixture
def db_kanal(monkeypatch):
    from pvquant.services import posta_service
    monkeypatch.setattr(posta_service, "yapilandirildi", lambda: True)
    kutu = []
    isaret = f"D2-TEST-{uuid.uuid4().hex[:10]}"
    simdi = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) + dt.timedelta(days=400)   # gelecek: başka testlerin satırları pencereye girmez
    yield kutu, (lambda kime, konu, govde, html=None: kutu.append((konu, govde)) or True), isaret, simdi
    _db_temizle(isaret)


def test_t9_db_error_null_satiri_tekillemeyi_sifirlamaz(db_kanal):
    from pvquant.db import sistem_baglami
    kutu, gonder, isaret, simdi = db_kanal
    imza = f"d2_test_isi|-|{isaret}"
    _db_satirlari(isaret, [
        ("hizmet_uyari", simdi - dt.timedelta(hours=2), "ok", {"durum": "uyari_gonderildi", "aktif": [imza], "gonderim": {imza: (simdi - dt.timedelta(hours=2)).isoformat()}}),
        ("hizmet_uyari", simdi - dt.timedelta(hours=1), "error", None),        # _logla_tek istisna satırı: sonuc_json NULL
        ("d2_test_isi", simdi - dt.timedelta(minutes=20), "error", None),       # hata sürüyor (aynı imza)
    ])
    r = h.calistir(simdi, gonder=gonder, kime="ops@ornek.test", baglam=sistem_baglami)
    assert r["aktif"] == [imza] and r["gonderilen"] == 0 and r["durum"] == "ok" and kutu == []   # eski kod: durum sıfırlanır → erken yeniden gönderim
    assert r["gonderim"][imza] == (simdi - dt.timedelta(hours=2)).isoformat()


def test_t10_db_duzelme_gonderimi_dusunce_sonraki_turda_yeniden(db_kanal):
    from pvquant.db import sistem_baglami
    kutu, gonder, isaret, simdi = db_kanal
    imza = f"d2_test_isi|-|{isaret}"
    _db_satirlari(isaret, [
        ("hizmet_uyari", simdi - dt.timedelta(hours=2), "ok", {"durum": "uyari_gonderildi", "aktif": [imza], "gonderim": {imza: (simdi - dt.timedelta(hours=3)).isoformat()}}),
        ("hizmet_uyari", simdi - dt.timedelta(hours=1), "error", None),        # «düzeldi» gönderimi düştü (RuntimeError → NULL)
    ])
    r = h.calistir(simdi, gonder=gonder, kime="ops@ornek.test", baglam=sistem_baglami)
    assert r["durum"] == "duzeldi" and r["gonderilen"] == 1 and len(kutu) == 1 and "düzeldi" in kutu[0][0]   # eski kod: mektup kaybolurdu
