"""B3 (01.12.2026): kalibrasyon hatası görünürlüğü, sınırlı yeniden deneme, izleme — 01.10/01.11 vakası (OpenMeteoError, NWP arşivi yok)
uçtan uca yeniden üretilir: aylık iş 'error' → hizmet_uyari sinyali → kalibrasyon yaşı FAILED → ertesi gün tek yeniden deneme."""
from __future__ import annotations

import datetime as dt
from contextlib import contextmanager

from pvquant.services import hizmet_uyari_service as h
from pvquant.services import sistem_service as ss

SIMDI = dt.datetime(2026, 11, 1, 3, 30, tzinfo=dt.timezone.utc)
PLANT = {"tenant_id": "00000000-0000-4000-8000-000000000001", "id": "11111111-1111-4111-8111-111111111111", "name": "Golden 33"}


class _Kayit:
    """jobs_log INSERT'lerini yakalayan sahte sistem oturumu; SELECT'lere verilen satırları döner."""
    def __init__(self, son=None, deneme=None):
        self.yazilan, self.son, self.deneme = [], son, deneme

    def execute(self, sql, params=None):
        o, metin = self, str(sql)
        if "INSERT INTO jobs_log" in metin:
            self.yazilan.append(dict(params))

        class R:
            def first(self):
                return o.son

            def scalar(self):
                return o.deneme
        return R()


def _baglam(k):
    @contextmanager
    def b():
        yield k
    return b


def test_openmeteo_hatasi_jobs_log_error_ve_uyari_sinyali(monkeypatch):
    """01.10/01.11: NWP arşivi yok → kalibre_et OpenMeteoError → _logla 'error' (detail hata türüyle başlar) → hizmet_uyari tek imza üretir ve gönderir."""
    import apps.worker.main as w
    from pvquant.io.meteo import OpenMeteoError
    from pvquant.services import ingest_service

    k = _Kayit()
    monkeypatch.setattr(w, "_tum_santraller", lambda: [PLANT])
    monkeypatch.setattr(w, "sistem_baglami", _baglam(k))
    # son ölçüm GERÇEK saate göre iki gün önce: iş tazelik eşiğini (60 gün) gerçek saatle sınar. Sabit SIMDI (01.11.2026) ile 30.12.2026'dan
    # itibaren ölçüm 61 günlük sayılıp iş «atlandı» yazıyor, hata yoluna hiç girmiyordu (test tarihe bağlı kırılıyordu).
    monkeypatch.setattr(ingest_service, "veri_ozeti", lambda t, p: {"son_ts": (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).isoformat()})

    def _patla(t, p, hibrit=True):
        raise OpenMeteoError("archive-api 400: tarih aralığı arşivde yok")
    monkeypatch.setattr(w.calib_service, "kalibre_et", _patla)
    w._logla("aylik_kalibrasyon", w.aylik_kalibrasyon)()
    assert len(k.yazilan) == 1 and k.yazilan[0]["s"] == "error" and k.yazilan[0]["d"].startswith("OpenMeteoError:")
    # uyarı: aynı satır hizmet_uyari penceresine düşer → tek imza, gönderilecek
    satir = {"job": "aylik_kalibrasyon", "plant_id": PLANT["id"], "started": SIMDI, "detail": k.yazilan[0]["d"]}
    sg = h.sinyaller(_Oturum([satir]), SIMDI + dt.timedelta(minutes=30))
    assert len(sg) == 1 and sg[0]["imza"].startswith("aylik_kalibrasyon|") and "OpenMeteoError" in sg[0]["imza"]
    kr = h.karar(sg, {"aktif": [], "gonderim": {}}, SIMDI)
    assert len(kr["gonderilecek"]) == 1
    # kalibrasyon yaşı: 01.10'da yazılmış B kaydı + 01.11 hata → FAILED (bayatlıktan önce)
    d, yas = ss.kalibrasyon_durumu("B", SIMDI - dt.timedelta(days=31), "error", SIMDI, SIMDI, 60)
    assert d == "FAILED" and yas == 31


class _Oturum:
    def __init__(self, satirlar):
        self.satirlar = satirlar

    def execute(self, sql, params=None):
        o = self

        class R:
            def mappings(self):
                class M:
                    def all(self):
                        return o.satirlar
                return M()
        return R()


def test_yeniden_deneme_karari_sinirli():
    import apps.worker.main as w
    bas = SIMDI - dt.timedelta(hours=24)
    assert w.yeniden_deneme_karari(("error", bas), None, SIMDI)[0] is True
    assert w.yeniden_deneme_karari(("error", bas), bas + dt.timedelta(hours=1), SIMDI) == (False, "bu başarısızlık için yeniden deneme zaten yapıldı (sınır 1)")
    assert w.yeniden_deneme_karari(("error", bas), bas - dt.timedelta(days=30), SIMDI)[0] is True   # önceki ayın denemesi bu hatayı kapatmaz
    assert w.yeniden_deneme_karari(("ok", bas), None, SIMDI)[0] is False
    assert w.yeniden_deneme_karari(("atlandi", bas), None, SIMDI)[0] is False
    assert w.yeniden_deneme_karari(None, None, SIMDI)[0] is False
    assert w.yeniden_deneme_karari(("error", SIMDI - dt.timedelta(hours=49)), None, SIMDI)[0] is False
    assert w.yeniden_deneme_karari(("error", bas.replace(tzinfo=None)), None, SIMDI)[0] is True   # tz'siz = UTC


def test_yeniden_deneme_isi_bir_kez_kosar_ve_sonra_atlanir(monkeypatch):
    import apps.worker.main as w

    class _Son:
        status, started = "error", SIMDI - dt.timedelta(hours=20)
    kosu = []
    monkeypatch.setattr(w, "aylik_kalibrasyon", lambda p: (kosu.append(p["id"]) or {"durum": "ok", "mesaj": "kalibrasyon B yazıldı", "mode": "B"}))
    monkeypatch.setattr(w, "sistem_baglami", _baglam(_Kayit(son=_Son(), deneme=None)))
    r = w.kalibrasyon_yeniden_deneme(PLANT, simdi=SIMDI)
    assert kosu == [PLANT["id"]] and r["durum"] == "ok" and r["yeniden_deneme"] is True and r["mesaj"].startswith("yeniden deneme:")
    # ikinci koşu: deneme kaydı var → atlandı, aylik_kalibrasyon çağrılmaz
    monkeypatch.setattr(w, "sistem_baglami", _baglam(_Kayit(son=_Son(), deneme=SIMDI - dt.timedelta(hours=1))))
    r2 = w.kalibrasyon_yeniden_deneme(PLANT, simdi=SIMDI)
    assert kosu == [PLANT["id"]] and r2["durum"] == "atlandi" and w._is_durumu(r2, str(r2)) == "atlandi"
    # başarılı aylık iş → gerek yok
    class _Ok:
        status, started = "ok", SIMDI
    monkeypatch.setattr(w, "sistem_baglami", _baglam(_Kayit(son=_Ok(), deneme=None)))
    assert w.kalibrasyon_yeniden_deneme(PLANT, simdi=SIMDI)["durum"] == "atlandi"


def test_yeniden_deneme_hatasi_error_olarak_dusur(monkeypatch):
    """İkinci deneme de düşerse istisna yutulmaz → _logla 'error' (hizmet_uyari yeniden bildirir); üçüncü deneme yok (iş ayda bir)."""
    import apps.worker.main as w
    from pvquant.io.meteo import OpenMeteoError

    class _Son:
        status, started = "error", SIMDI - dt.timedelta(hours=20)
    k = _Kayit(son=_Son(), deneme=None)

    def _patla(p):
        raise OpenMeteoError("yine arşiv yok")
    monkeypatch.setattr(w, "aylik_kalibrasyon", _patla)
    monkeypatch.setattr(w, "_tum_santraller", lambda: [PLANT])
    monkeypatch.setattr(w, "sistem_baglami", _baglam(k))
    w._logla("kalibrasyon_yeniden_deneme", lambda p: w.kalibrasyon_yeniden_deneme(p, simdi=SIMDI))()
    assert k.yazilan[-1]["s"] == "error" and k.yazilan[-1]["j"] == "kalibrasyon_yeniden_deneme"


def test_kalibrasyon_yasi_90_gun_uyarisi():
    simdi = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
    satirlar = [
        {"plant_id": "a", "name": "A", "mode": "B", "created_at": simdi - dt.timedelta(days=95), "son_is_durum": "ok", "son_is_zaman": None},
        {"plant_id": "b", "name": "B", "mode": "B", "created_at": simdi - dt.timedelta(days=70), "son_is_durum": "ok", "son_is_zaman": None},
        {"plant_id": "c", "name": "C", "mode": "B", "created_at": simdi - dt.timedelta(days=10), "son_is_durum": "ok", "son_is_zaman": None},
    ]
    kb = ss.kalibrasyon_ozeti_kur(satirlar, simdi)
    assert kb["uyari_gun"] == 90 and [x["yas_uyari"] for x in kb["santraller"]] == [True, False, False]
    assert [x["durum"] for x in kb["santraller"]] == ["STALE", "STALE", "HEALTHY"]
    from pvquant.services.durum_sozlugu import Durum

    def k(d, neden, **ek):
        return {"durum": d, "neden": neden, **ek}
    h_ = ss._kalibrasyon_sinifla(kb, k, Durum)
    assert h_["durum"] == Durum.DIKKAT and "A (bayat, 95 g > 90 g UYARI, Mod B)" in h_["neden"] and "B (bayat, 70 g, Mod B)" in h_["neden"]


def test_yeniden_deneme_zamanlayicida_ve_isim_haritasinda():
    import re
    with open("apps/worker/main.py", encoding="utf-8") as f:
        src = f.read()
    from pvquant.services import isler_service as js
    assert "kalibrasyon_yeniden_deneme" in js.ISIM_TR
    m = re.search(r'_logla\("kalibrasyon_yeniden_deneme", kalibrasyon_yeniden_deneme\),[^\n]*\n\s*"cron", day=cfg.worker_day_calibration \+ 1', src)
    assert m, "yeniden deneme işi kalibrasyon gününün ertesi gününe kurulmalı"
