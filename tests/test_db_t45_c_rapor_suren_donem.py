"""T4.5-C (F-02, F-12) — dönem raporu, süren dönem: henüz yaşanmamış saat eksik ölçüm sayılmaz; son günde de «süren dönem». GERÇEK TimescaleDB.

Yalnız sentetik veri. «Şimdi» dönem çözümleyicinin saatinde sabitlenir (finans.datetime); ölçümler o ana kadar tamdır. Beklenenler elle hesaplanır."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from pvquant.db import bakim_baglami, sistem_baglami
from pvquant.ext.platform import finans as fn
from pvquant.services import aylik_rapor_service as ar

TSI = timezone(timedelta(hours=3))


@pytest.fixture()
def kiraci():
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 't45-c-rapor', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                       "VALUES(:p, :t, 'Süren Dönem GES', 1200, 1000, 37.0, 32.0, 'Europe/Istanbul', '{}'::jsonb)"), {"p": pid, "t": tid})
    yield tid, pid, {"id": pid, "name": "Süren Dönem GES", "capacity_kwp": 1200.0, "ac_limit_kw": 1000.0, "tz": "Europe/Istanbul", "params_json": {}}
    with bakim_baglami() as s:
        for t in ("olay", "forecast_daily", "forecast_runs", "scada_hourly", "sayac_saatlik", "uzlastirma_bildirimi"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM plants WHERE id=:p"), {"p": pid})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


def _olcum_yaz(tid, pid, bas: datetime, saat: int):
    """bas (TSİ) anından başlayarak `saat` adet ardışık saatlik geçerli ölçüm (50 kWh)."""
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag) VALUES(:t, :p, :ts, 50, 50, 'valid')"),
                  [{"t": tid, "p": pid, "ts": (bas + timedelta(hours=i)).astimezone(timezone.utc)} for i in range(saat)])


def _simdi(monkeypatch, an: datetime):
    class _Saat(datetime):
        @classmethod
        def now(cls, tz=None):
            return an.astimezone(tz) if tz else an.astimezone(timezone.utc).replace(tzinfo=None)
    monkeypatch.setattr(fn, "datetime", _Saat)


def test_db_suren_ayda_bugunun_yasanmamis_saatleri_eksik_sayilmaz(kiraci, monkeypatch):
    """19 Ara 2026 12:30 TSİ. Pencere 1–19 Ara = 456 saat; tamamlanan 18 × 24 + 12 = 444; ölçüm 444 saat (hepsi).
    Eski (taban): beklenen 456 → «Kısmi: 444/456 saat ölçülü (%97)»: bugünün gelmemiş 12 saati eksik ölçüm gibi görünürdü."""
    tid, pid, plant = kiraci
    _olcum_yaz(tid, pid, datetime(2026, 12, 1, 0, tzinfo=TSI), 444)
    _simdi(monkeypatch, datetime(2026, 12, 19, 12, 30, tzinfo=TSI))
    oz = ar.veri(tid, plant, "2026-12")["ozet"]
    assert (oz["saat"], oz["beklenen_saat"], oz["kapsam_pct"], oz["veri_durumu"]) == (444, 444, 100.0, "tam")
    assert oz["veri_durumu_metni"] == ("Tam: dönemin 444 saatinin 444'i ölçülü. Süren dönem; bugüne kadar. "
                                       "Bugünün henüz tamamlanmamış 12 saati eksik sayılmadı.")
    assert oz["uretim_kwh"] == 444 * 50.0


def test_db_suren_ayda_gercek_eksik_saat_yine_eksiktir(kiraci, monkeypatch):
    """Aynı an; ölçüm yalnız ilk 400 saat. Tamamlanan 444 saatin 44'ü gerçekten eksik: gelecek saat ayrımı gerçek eksiği gizlemez."""
    tid, pid, plant = kiraci
    _olcum_yaz(tid, pid, datetime(2026, 12, 1, 0, tzinfo=TSI), 400)
    _simdi(monkeypatch, datetime(2026, 12, 19, 12, 30, tzinfo=TSI))
    oz = ar.veri(tid, plant, "2026-12")["ozet"]
    assert (oz["saat"], oz["beklenen_saat"], oz["kapsam_pct"], oz["veri_durumu"]) == (400, 444, 90.1, "kismi")
    assert oz["veri_durumu_metni"].startswith("Kısmi: 400/444 saat ölçülü (%90)") and "Süren dönem; bugüne kadar." in oz["veri_durumu_metni"]


def test_db_donemin_son_gununde_de_suren_donem_ve_tamamlanan_saat(kiraci, monkeypatch):
    """31 Ara 2026 10:30 TSİ (son gün). Pencere = takvim = 744 saat; tamamlanan 730. Eski: «süren dönem» notu yoktu, beklenen 744 idi."""
    tid, pid, plant = kiraci
    _olcum_yaz(tid, pid, datetime(2026, 12, 1, 0, tzinfo=TSI), 730)
    _simdi(monkeypatch, datetime(2026, 12, 31, 10, 30, tzinfo=TSI))
    v = ar.veri(tid, plant, "2026-12")
    oz = v["ozet"]
    assert v["donem"]["kirpildi"] is False and v["donem"]["suruyor"] is True and v["donem"]["takvim_saat"] == 744 and v["donem"]["saat"] == 744
    assert "süren dönem" in v["donem"]["etiket"]
    assert (oz["saat"], oz["beklenen_saat"], oz["kapsam_pct"], oz["veri_durumu"]) == (730, 730, 100.0, "tam")
    assert "Süren dönem; bugüne kadar." in oz["veri_durumu_metni"] and "14 saati eksik sayılmadı" in oz["veri_durumu_metni"]


def test_db_kapanmis_donem_ve_sabit_bugun_ile_cagri_degismedi(kiraci, monkeypatch):
    """Kapanmış ay: beklenen = takvim saati (744). `bugun` verilerek çağrıda (sınama, geçmiş tarihli üretim) saat içi an bilinmez → pencere saati."""
    tid, pid, plant = kiraci
    _olcum_yaz(tid, pid, datetime(2026, 12, 1, 0, tzinfo=TSI), 444)
    _simdi(monkeypatch, datetime(2027, 1, 5, 9, 0, tzinfo=TSI))
    oz = ar.veri(tid, plant, "2026-12")["ozet"]
    assert (oz["saat"], oz["beklenen_saat"], oz["veri_durumu"]) == (444, 744, "kismi") and "Süren dönem" not in oz["veri_durumu_metni"]
    sabit = ar.veri(tid, plant, "2026-12", bugun=date(2026, 12, 19))["ozet"]
    assert (sabit["saat"], sabit["beklenen_saat"]) == (444, 456) and sabit["veri_durumu_metni"].endswith("Süren dönem; bugüne kadar.")
