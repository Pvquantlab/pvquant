"""T4.5-Ek (21.12.2026) — rapor karşılaştırması, GERÇEK TimescaleDB; yalnız sentetik veri. Düzenek `test_db_t45_d_rapor_kapsam`.

• Kısmi gün (gündüz ölçümü eksik) iki raporda da karşılaştırma dışıdır ve sayılır.
• Şablon ve dönem raporu aynı enerji kaynağını toplar: energy_kwh varsa o (power_kw değil).
• Dönem raporu özeti: karşılaştırılan toplamlar ortak günlerden, bütün dönem toplamları ayrı alanda; HTML ikisini de yazar."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from pvquant.db import sistem_baglami
from pvquant.services import aylik_rapor_service as ar
from pvquant.services import sablon_rapor_service as sr
from test_db_t45_d_rapor_kapsam import IST, _beklenen, _kur, _plant, _sil, _toplam


def _saat(tid, pid, gun: date, saatler: dict[int, tuple[float, float | None]], flag="valid"):
    """saatler: {yerel saat: (güç kW, enerji kWh ya da None)}"""
    d = ZoneInfo(IST)
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :g, :e, :f, 60)"),
                  [{"t": tid, "p": pid, "f": flag, "g": float(g), "e": (None if e is None else float(e)), "ts": datetime.combine(gun, time(h), tzinfo=d).astimezone(timezone.utc)}
                   for h, (g, e) in saatler.items()])


@pytest.fixture()
def veri():
    """1 Kas: 24 saat güç 10 / enerji 12 (enerji ≠ güç) → tam gün, gerçekleşen 288 kWh (enerji). 2 Kas: yalnız 10–11 (kısmi). 3 Kas: 24 saat geçerli sıfır (tam, 0 kWh).
    Beklenen: 1 Kas 300, 2 Kas 300, 3 Kas 300."""
    tid, pid, rid = _kur()
    _beklenen(tid, pid, rid, {date(2026, 11, 1): 300, date(2026, 11, 2): 300, date(2026, 11, 3): 300})
    _saat(tid, pid, date(2026, 11, 1), {h: (10.0, 12.0) for h in range(24)})
    _saat(tid, pid, date(2026, 11, 2), {10: (5.0, 5.0), 11: (5.0, 5.0)})
    _saat(tid, pid, date(2026, 11, 3), {h: (0.0, 0.0) for h in range(24)})
    yield tid, pid
    _sil(tid)


def test_db_sablon_kismi_gunu_disarda_birakir_ve_enerjiyi_toplar(veri):
    tid, pid = veri; plant = _plant(pid)
    r = sr.beklenen_gerceklesen(tid, plant, gun=4, bugun=date(2026, 11, 5))
    t = _toplam(r)
    assert t["Gerçekleşen (kWh)"] == 288.0, "1 Kas enerji 12×24 (güç 10×24=240 DEĞİL) + 3 Kas 0"
    assert t["Beklenen (kWh)"] == 600.0 and int(t["Ortak gün"]) == 2 and r.ozet["kismi_gun"] == 1 and r.ozet["ortak"] == 2
    kapsam = dict(r.bolumler)["Kapsam"]
    assert int(kapsam.loc["Kısmi gün (gündüz ölçümü eksik; karşılaştırma dışı)", "Sayı"]) == 1
    assert "kısmi" in dict(r.bolumler)["Not"].lower() and "enerji" in dict(r.bolumler)["Not"].lower()


def test_db_donem_raporu_karsilastirma_ortak_gunlerden_butun_donem_ayri(veri):
    tid, pid = veri; plant = _plant(pid)
    v = ar.veri(tid, plant, "2026-11", bugun=date(2026, 12, 2)); oz = v["ozet"]; k = oz["karsilastirma"]
    assert (k["uretim_kwh"], k["beklenen_kwh"], k["ortak_gun"], k["kismi_gun"]) == (288.0, 600.0, 2, 1)
    assert oz["ortak_gun"] == 2 and oz["kismi_gun"] == 1 and oz["sapma_pct"] == round((288 - 600) / 600 * 100, 1)
    assert oz["uretim_kwh"] == 298.0 and oz["beklenen_kwh"] == 900.0, "bütün dönem toplamları (kısmi gün dâhil) ayrı alanda ve değişmedi"
    g = {x["gun"]: x for x in v["gunler"]}
    assert g["2026-11-02"]["kwh"] == 10.0 and g["2026-11-02"]["saat"] == 2, "günlük satırda kısmi gün yine görünür (karşılaştırma dışı olduğu özette söylenir)"
    sablon = sr.beklenen_gerceklesen(tid, plant, gun=4, bugun=date(2026, 11, 5))
    assert round(sablon.ozet["fark_pct"], 1) == oz["sapma_pct"], "iki rapor aynı veride aynı sapmayı verir"
    r, _ = ar.rapor(tid, plant, "2026-11", bugun=date(2026, 12, 2)); h = ar.html(r)
    assert "karşılaştırılan günler" in h and "bütün dönem" in h and "kısmi gün" in h
    c = ar.veri(tid, plant, "2026-Q4", bugun=date(2027, 1, 5)); kasim = next(a for a in c["aylar"] if a["ay"] == "2026-11")
    assert (kasim["uretim_ortak_kwh"], kasim["beklenen_ortak_kwh"], kasim["ortak_gun"], kasim["kismi_gun"]) == (288.0, 600.0, 2, 1)
    assert kasim["uretim_kwh"] == 298.0 and kasim["beklenen_kwh"] == 900.0


def test_db_isaretli_saat_gunu_kismi_yapar(veri):
    tid, pid = veri; plant = _plant(pid)
    with sistem_baglami() as s:   # 3 Kas öğle saati işaretli (geçerli sayılmaz) → gündüz ölçümü eksik → kısmi
        s.execute(text("UPDATE scada_hourly SET flag='over_capacity' WHERE plant_id=:p AND ts_utc = :ts"),
                  {"p": pid, "ts": datetime.combine(date(2026, 11, 3), time(12), tzinfo=ZoneInfo(IST)).astimezone(timezone.utc)})
    oz = ar.veri(tid, plant, "2026-11", bugun=date(2026, 12, 2))["ozet"]
    assert oz["ortak_gun"] == 1 and oz["kismi_gun"] == 2 and oz["karsilastirma"]["uretim_kwh"] == 288.0
