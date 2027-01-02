"""T4.5-D (D08-02, D08-04) — rapor doğruluğu, gerçek TimescaleDB üzerinde.

«Beklenen – gerçekleşen» şablonu iki tarafı tek yerel tarih aralığından (santral yerel gününe göre tamamlanmış günler) okur ve yalnız ortak günleri
toplar; dönem raporu aynı veride aynı sapmayı verir; Excel raporu boş fizik değerinde düşmez ve JSON çıktısıyla aynı saatlik değerleri taşır.
Veriler sentetiktir; başvuru günleri görev paketindeki `03_Sentetik/Rapor_ortak_gun.csv` ile aynıdır (tablo yükleme ucuna gönderilmez, satırlar doğrudan yazılır).
"""
from __future__ import annotations

import io
import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami
from pvquant.services import aylik_rapor_service as ar
from pvquant.services import sablon_rapor_service as sr

IST = "Europe/Istanbul"


def _kur(tz: str = IST) -> tuple[str, str, str]:
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 't45-d', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                       "VALUES(:p, :t, 'T45 D GES', 1000, 1000, 37.87, 32.49, :tz, '{}'::jsonb)"), {"p": pid, "t": tid, "tz": tz})
        rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, mode, model) VALUES (CAST(:t AS uuid), :p, 'C', 'test') RETURNING id"), {"t": tid, "p": pid}).scalar()
    return tid, pid, str(rid)


def _plant(pid: str) -> dict:
    with sistem_baglami() as s:
        return dict(s.execute(text("SELECT p.*, p.tenant_id FROM plants p WHERE id=:p"), {"p": pid}).first()._mapping)


def _beklenen(tid, pid, rid, gunler: dict) -> None:
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO forecast_daily(tenant_id, plant_id, gun, p50_kwh, p10_kwh, p90_kwh, run_id, saat_sayisi) VALUES(:t, :p, :g, :v, :v, :v, :r, 24)"),
                  [{"t": tid, "p": pid, "r": rid, "g": g, "v": float(v)} for g, v in gunler.items()])


def _olcum(tid, pid, tz: str, gun: date, saatler: dict, flag: str = "valid", doldur: bool = True) -> None:
    """saatler: {yerel saat: kWh ya da None}. Güç ve enerji aynı değerdir (saatlik).
    T4.5-Ek (21.12.2026): kısmi gün karşılaştırmaya girmediğinden, günün verilmeyen saatleri varsayılan olarak GEÇERLİ SIFIR ölçümle doldurulur
    (gün tam; günlük toplam değişmez). `doldur=False`: yalnız verilen saatler yazılır (kısmi / işaretli gün senaryoları)."""
    dilim = ZoneInfo(tz)
    satirlar = {h: v for h, v in saatler.items()}
    if doldur:
        for h in range(24):
            satirlar.setdefault(h, 0.0)
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :v, :v, :f, 60)"),
                  [{"t": tid, "p": pid, "f": (flag if h in saatler else "valid"), "v": (None if v is None else float(v)), "ts": datetime.combine(gun, time(h), tzinfo=dilim).astimezone(timezone.utc)}
                   for h, v in satirlar.items()])


def _sil(tid: str) -> None:
    with bakim_baglami() as s:
        for t in ("report_log", "forecast_daily", "forecast_values", "forecast_runs", "scada_hourly"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM plants WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


@pytest.fixture()
def basvuru():
    """1 Kas: 100 / 90 · 2 Kas: 200 / 180 · 3 Kas: 400 / ölçüm yok · 4 Kas: beklenti yok / 100."""
    tid, pid, rid = _kur()
    _beklenen(tid, pid, rid, {date(2026, 11, 1): 100, date(2026, 11, 2): 200, date(2026, 11, 3): 400})
    _olcum(tid, pid, IST, date(2026, 11, 1), {10: 40, 11: 50}); _olcum(tid, pid, IST, date(2026, 11, 2), {10: 80, 11: 100}); _olcum(tid, pid, IST, date(2026, 11, 4), {10: 100})
    yield tid, pid
    _sil(tid)


def _toplam(r):
    ay = dict(r.bolumler)["Aylık"]
    return ay.loc["Toplam"]


def test_db_basvuru_tablosu_tek_aralik_ve_ortak_gunler(basvuru):
    tid, pid = basvuru; plant = _plant(pid)
    for gun in (4, 30):
        r = sr.beklenen_gerceklesen(tid, plant, gun=gun, bugun=date(2026, 11, 5))
        t = _toplam(r)
        assert t["Beklenen (kWh)"] == 300.0 and t["Gerçekleşen (kWh)"] == 270.0 and t["Fark (kWh)"] == -30.0 and t["Fark (%)"] == pytest.approx(-10.0) and int(t["Ortak gün"]) == 2
        assert r.ozet["ortak"] == 2 and r.ozet["yalniz_beklenen"] == 1 and r.ozet["yalniz_gerceklesen"] == 1
    assert "01.11.2026 – 04.11.2026" in sr.beklenen_gerceklesen(tid, plant, gun=4, bugun=date(2026, 11, 5)).donem
    # aralık iki tarafa birlikte uygulanır: 3 Kasım'da biten pencerede 4 Kasım ölçümü, 2 Kasım'da başlayan pencerede 1 Kasım çifti yoktur
    r = sr.beklenen_gerceklesen(tid, plant, gun=2, bugun=date(2026, 11, 4))          # [2 Kas, 4 Kas)
    assert _toplam(r)["Beklenen (kWh)"] == 200.0 and _toplam(r)["Gerçekleşen (kWh)"] == 180.0 and r.ozet["yalniz_beklenen"] == 1 and r.ozet["yalniz_gerceklesen"] == 0


def test_db_donem_raporu_ayni_veride_ayni_sapmayi_verir(basvuru):
    """İlgili çıktı: dönem raporu. Özet sapması zaten ortak günlerdendi; çeyrek/yıl raporundaki AY SATIRI tabanda iki toplamdan (370 ↔ 700 → −%47,1) bölünüyordu."""
    tid, pid = basvuru; plant = _plant(pid)
    sablon = sr.beklenen_gerceklesen(tid, plant, gun=30, bugun=date(2026, 12, 1))     # Kasım'ın tamamı
    assert sablon.ozet["fark_pct"] == pytest.approx(-10.0)
    ay = ar.veri(tid, plant, "2026-11", bugun=date(2026, 12, 2))["ozet"]
    assert ay["ortak_gun"] == sablon.ozet["ortak"] == 2 and ay["sapma_pct"] == round(sablon.ozet["fark_pct"], 1) == -10.0
    assert ay["uretim_kwh"] == 370.0 and ay["beklenen_kwh"] == 700.0, "dönem raporunun özet toplamları (bütün günler) değiştirilmedi"
    ceyrek = ar.veri(tid, plant, "2026-Q4", bugun=date(2027, 1, 5))
    assert ceyrek["ozet"]["sapma_pct"] == -10.0
    kasim = next(a for a in ceyrek["aylar"] if a["ay"] == "2026-11")
    assert kasim["sapma_pct"] == -10.0, "ay satırının sapması özetle aynı kuralla (ortak günler)"
    assert kasim["uretim_kwh"] == 370.0 and kasim["beklenen_kwh"] == 700.0 and set(kasim) >= {"ay", "uretim_kwh", "beklenen_kwh", "saat", "gun", "sapma_pct"}   # T4.5-Ek: + uretim_ortak_kwh, beklenen_ortak_kwh, ortak_gun, kismi_gun
    ekim = next(a for a in ceyrek["aylar"] if a["ay"] == "2026-10")
    assert ekim["sapma_pct"] is None and ekim["uretim_kwh"] == 0.0, "ortak günü olmayan ayda sapma boş"


def test_db_gercek_sifir_olculen_gun_korunur(basvuru):
    tid, pid = basvuru; plant = _plant(pid)
    with bakim_baglami() as s:
        s.execute(text("UPDATE scada_hourly SET power_kw = 0, energy_kwh = 0 WHERE plant_id = :p AND ts_utc < :b"), {"p": pid, "b": datetime(2026, 11, 1, 21, tzinfo=timezone.utc)})
    r = sr.beklenen_gerceklesen(tid, plant, gun=4, bugun=date(2026, 11, 5)); t = _toplam(r)
    assert t["Beklenen (kWh)"] == 300.0 and t["Gerçekleşen (kWh)"] == 180.0 and t["Fark (kWh)"] == -120.0 and t["Fark (%)"] == pytest.approx(-40.0) and int(t["Ortak gün"]) == 2
    assert r.ozet["ortakta_sifir_gerceklesen"] == 1
    assert ar.veri(tid, plant, "2026-11", bugun=date(2026, 12, 2))["ozet"]["sapma_pct"] == -40.0


def test_db_olcumu_bos_gun_sifir_sayilmaz(basvuru):
    """3 Kasım'da satır var ama güç değeri boş: gün «ölçüm yok»tur, 0 kWh değildir. Bayraklı (geçersiz) satır da ölçüm sayılmaz."""
    tid, pid = basvuru; plant = _plant(pid)
    _olcum(tid, pid, IST, date(2026, 11, 3), {10: None, 11: None}, doldur=False)
    _olcum(tid, pid, IST, date(2026, 11, 3), {12: 55.0}, flag="over_capacity", doldur=False)
    r = sr.beklenen_gerceklesen(tid, plant, gun=4, bugun=date(2026, 11, 5)); t = _toplam(r)
    assert t["Beklenen (kWh)"] == 300.0 and t["Gerçekleşen (kWh)"] == 270.0 and t["Fark (%)"] == pytest.approx(-10.0)
    assert r.ozet["yalniz_beklenen"] == 1 and r.ozet["ortak"] == 2 and r.ozet["ortakta_sifir_gerceklesen"] == 0


def test_db_ortak_gun_yoksa_oran_verilmez_veri_yoksa_eski_hata(basvuru):
    tid, pid = basvuru; plant = _plant(pid)
    r = sr.beklenen_gerceklesen(tid, plant, gun=2, bugun=date(2026, 11, 5))           # [3 Kas, 5 Kas): 3'ü yalnız beklenen, 4'ü yalnız ölçüm
    assert r.ozet["ortak"] == 0 and r.ozet["yalniz_beklenen"] == 1 and r.ozet["yalniz_gerceklesen"] == 1 and r.ozet["fark_pct"] is None
    assert isinstance(dict(r.bolumler)["Aylık"], str) and "hesaplanmadı" in r.markdown() and "nan" not in r.markdown().lower()
    with pytest.raises(ValueError):                                                    # pencerede iki taraf da boş: önceki davranış (API'de 409)
        sr.beklenen_gerceklesen(tid, plant, gun=3, bugun=date(2026, 10, 20))


def test_db_pencere_kenari_gercek_zamanda_fark_uretmez():
    """Son 7 yerel günün her saati 10 kWh, her günün beklentisi 240 kWh → gerçek fark %0. Tabanda −%17,4 çıkıyordu: ilk gün ölçümü kayan an yüzünden
    kısmi, içinde bulunulan gün ise tam beklentiye karşı yarım ölçümle karşılaştırılıyordu."""
    for deneme in range(2):
        tid, pid, rid = _kur()
        try:
            dilim = ZoneInfo(IST); simdi = datetime.now(timezone.utc); bugun = simdi.astimezone(dilim).date()
            _beklenen(tid, pid, rid, {bugun - timedelta(days=i): 240 for i in range(0, 8)})
            t0 = datetime.combine(bugun - timedelta(days=7), time.min, tzinfo=dilim).astimezone(timezone.utc)
            with sistem_baglami() as s:
                s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag) VALUES(:t, :p, :ts, 10, 10, 'valid')"),
                          [{"t": tid, "p": pid, "ts": t0 + timedelta(hours=i)} for i in range(int((simdi - t0).total_seconds() // 3600))])
            plant = _plant(pid)
            r = sr.beklenen_gerceklesen(tid, plant, gun=5)
            api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": tid, "role": "viewer", "exp": 0}
            try:
                c = TestClient(api_main.app)
                ht = c.get(f"/v1/plants/{pid}/rapor-sablon/beklenen-gerceklesen?gun=5"); md = c.get(f"/v1/plants/{pid}/rapor-sablon/beklenen-gerceklesen?gun=5&fmt=md")
            finally:
                api_main.app.dependency_overrides.clear()
            if datetime.now(timezone.utc).astimezone(dilim).date() != bugun and deneme == 0:
                continue                                                               # sınama gece yarısına denk geldi: bir kez yinele
            t = _toplam(r)
            assert t["Beklenen (kWh)"] == 1200.0 and t["Gerçekleşen (kWh)"] == 1200.0 and t["Fark (kWh)"] == 0.0 and t["Fark (%)"] == 0.0 and int(t["Ortak gün"]) == 5
            assert r.ozet["yalniz_beklenen"] == 0 and r.ozet["yalniz_gerceklesen"] == 0, "içinde bulunulan gün aralığın dışındadır; tek taraflı gün diye de sayılmaz"
            assert f"{bugun - timedelta(days=5):%d.%m.%Y} – {bugun - timedelta(days=1):%d.%m.%Y}" in r.donem
            # API çıktıları açılır: HTML ve Markdown aynı toplamı ve aynı dönemi taşır
            assert ht.status_code == 200 and md.status_code == 200, (ht.status_code, md.status_code)
            assert "1,200.00" in ht.text and "1200.00" in md.text and r.donem in ht.text and r.donem in md.text
            toplam_md = next(s for s in md.text.splitlines() if s.startswith("| Toplam"))
            assert [h.strip() for h in toplam_md.strip("|").split("|")] == ["Toplam", "1200.00", "1200.00", "0.00", "0.00", "5"]
            assert "Karşılaştırılan gün (iki değer de var)" in ht.text and "Karşılaştırılan gün (iki değer de var)" in md.text
            return
        finally:
            _sil(tid)


def test_db_yabanci_dilimde_aralik_santral_yerel_gunudur():
    """America/Denver, 1 Kasım 2026 (yaz saati bitişi: 25 saatlik gün). Aralık o yerel günün tamamıdır; komşu günlerin saatleri girmez."""
    tz = "America/Denver"; dilim = ZoneInfo(tz); tid, pid, rid = _kur(tz)
    try:
        g = date(2026, 11, 1)
        a = datetime.combine(g, time.min, tzinfo=dilim).astimezone(timezone.utc); b = datetime.combine(g + timedelta(days=1), time.min, tzinfo=dilim).astimezone(timezone.utc)
        n = int((b - a).total_seconds() // 3600); assert n == 25
        with sistem_baglami() as s:
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag) VALUES(:t, :p, :ts, :v, :v, 'valid')"),
                      [{"t": tid, "p": pid, "ts": a + timedelta(hours=i), "v": 10.0} for i in range(n)]
                      + [{"t": tid, "p": pid, "ts": a - timedelta(hours=1), "v": 999.0}, {"t": tid, "p": pid, "ts": b, "v": 999.0}])
        _beklenen(tid, pid, rid, {g: 250})
        r = sr.beklenen_gerceklesen(tid, _plant(pid), gun=1, bugun=date(2026, 11, 2)); t = _toplam(r)
        assert t["Beklenen (kWh)"] == 250.0 and t["Gerçekleşen (kWh)"] == 250.0 and t["Fark (%)"] == 0.0 and int(t["Ortak gün"]) == 1
        assert r.ozet["yalniz_gerceklesen"] == 0 and "01.11.2026 – 01.11.2026" in r.donem
    finally:
        _sil(tid)


def test_db_excel_bos_fizik_degerinde_500_vermez_ve_json_ile_ayni_saatlik_degerleri_tasir():
    """Yayımlanmış koşuda `physics_kw` dört saatte BOŞ, gece saatlerinde GERÇEK SIFIR. Tabanda `GET /report?fmt=xlsx` HTTP 500 veriyordu."""
    tid, pid, _ = _kur(); rid = str(uuid.uuid4())
    try:
        bas = pd.Timestamp.now(tz=IST).normalize() + pd.Timedelta(days=1)
        ix = pd.date_range(bas, bas + pd.Timedelta(days=2), freq="h", inclusive="left")
        bos = {(0, 3), (0, 10), (0, 11), (0, 12)}                                      # (gün sırası, yerel saat): fizik değeri yok
        satir = []
        for i, ts in enumerate(ix):
            p50 = 0.0 if ts.hour < 7 or ts.hour > 17 else 100.0 * (6 - abs(12 - ts.hour))
            satir.append({"t": tid, "r": rid, "p": pid, "ts": ts.tz_convert("UTC").to_pydatetime(), "a": p50, "f": (None if (i // 24, ts.hour) in bos else round(p50 * 1.1, 3))})
        with sistem_baglami() as s:
            s.execute(text("INSERT INTO forecast_runs(id, tenant_id, plant_id, run_at, mode, model, meteo_source, ufuk_saat, kapasite_kwp, satir_sayisi) "
                           "VALUES(:i, :t, :p, now(), 'A', 'fizik', 'sentetik', 48, 1000, 48)"), {"i": rid, "t": tid, "p": pid})
            s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw, physics_kw) VALUES(:t, :r, :p, :ts, :a, :a, :a, :f)"), satir)
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": tid, "role": "viewer", "exp": 0}
        try:
            c = TestClient(api_main.app)
            x = c.get(f"/v1/plants/{pid}/report?fmt=xlsx"); j = c.get(f"/v1/plants/{pid}/report?fmt=json")
        finally:
            api_main.app.dependency_overrides.clear()
        assert x.status_code == 200, x.text[:200]
        assert j.status_code == 200, j.text[:200]
        ws = load_workbook(io.BytesIO(x.content))["Saatlik"]                           # indirilen dosya yeniden açılır
        assert ws.max_row == 49
        dc = [ws.cell(row=i, column=5).value for i in range(2, 50)]; ac = [ws.cell(row=i, column=6).value for i in range(2, 50)]
        for i, (r, hucre) in enumerate(zip(satir, dc)):
            if r["f"] is None:
                assert hucre is None, f"saat {i}: boş fizik değeri boş hücre olmalı (0 yazılmaz)"
            else:
                assert hucre is not None and hucre == pytest.approx(r["f"]), f"saat {i}"
        assert sum(v is None for v in dc) == 4 and sum(1 for v in dc if v == 0) == 25, "dört boş hücre; 25 gece saati sayısal sıfır"
        # API (JSON) ile Excel aynı saatlik P50 değerlerini ve aynı toplamı taşır
        js = j.json()["hourly"]
        assert len(js) == 48 and [h["p50_kw"] for h in js] == pytest.approx(ac) and sum(ac) == pytest.approx(7200.0) and sum(h["p50_kw"] for h in js) == pytest.approx(7200.0)
        assert [pd.Timestamp(h["ts"]).tz_convert(IST).tz_localize(None).to_pydatetime() for h in js] == [ws.cell(row=i, column=1).value for i in range(2, 50)]
    finally:
        _sil(tid)
