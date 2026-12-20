"""Paket 4 (T-03) — karne zinciri, TimescaleDB: gece işi (gece_skill) → skill_daily → API (/skill) → rapor Excel ve JSON, AYNI sentetik veriyle.

Kurgu (KANIT/D06_12/08_Rapor_Cikti/testler/d08_t03.py): altı gün, 1 MW; 3. günün sabah ölçümü YOK → 4. günde naif (dünkü aynı saat) sabah saatlerinde
yok. Model sabah %30 fazla, öğleden sonra tam isabetli. 4. gün: genel WMAPE tüm gündüz saatlerinde > 0; naifin dolu olduğu ORTAK saatlerde model
hatasız → beceri %100 olmalı (eski tanım aynı günde %85 yazıyordu). Beklenenler bağımsız hesaplanır; ürün çıktısından kopyalanmaz.
Eski kayıtlar topluca hesaplanmaz: gece işi yalnız kendi penceresini (10 gün) yazar; pencere dışındaki satır test içinde değişmeden kalır."""
from __future__ import annotations

import io
import json
import uuid

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import text

import apps.api.main as api_main
import apps.worker.main as w
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami

TZ = "Europe/Istanbul"


def _kur():
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    bit = pd.Timestamp.now(tz=TZ).normalize(); ix = pd.date_range(bit - pd.Timedelta(days=6), bit, freq="h", inclusive="left")
    saat = ix.hour.values; gun_no = ((ix - ix[0]).days).values
    sek = np.clip(np.sin(np.pi * (saat - 8) / 9.0), 0, None) * ((saat >= 9) & (saat <= 16))
    carp = np.array([1.0, 0.9, 1.0, 0.5, 1.0, 0.8])[gun_no]                       # 4. gün (indeks 3) bulutlu: naif kötü
    olcum = pd.Series(np.round(600 * sek * carp, 1), index=ix.tz_convert("UTC"))
    eksik = (gun_no == 2) & (saat < 13)                                           # 3. gün sabahı ölçüm yok
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'p8-t03', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                       "VALUES(:p, :t, 'T03 Örnek GES', 1000, 1000, 37.87, 32.49, :tz, '{}'::jsonb)"), {"p": pid, "t": tid, "tz": TZ})
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                  [{"t": tid, "p": pid, "ts": ts.to_pydatetime(), "kw": float(v)} for ts, v in olcum[~eksik].items()])
        for g in sorted(set(ix.normalize())):                                     # her gün 05:00 TSİ koşusu (0-24 kovası)
            rid = str(uuid.uuid4()); gd = olcum[(olcum.index >= g.tz_convert("UTC")) & (olcum.index < (g + pd.Timedelta(days=1)).tz_convert("UTC"))]
            s.execute(text("INSERT INTO forecast_runs(id, tenant_id, plant_id, run_at, mode, model, meteo_source, ufuk_saat, kapasite_kwp, satir_sayisi) "
                           "VALUES(:i, :t, :p, :r, 'A', 'fizik', 'sentetik', 48, 1000, 24)"), {"i": rid, "t": tid, "p": pid, "r": (g + pd.Timedelta(hours=5)).tz_convert("UTC").to_pydatetime()})
            s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw, physics_kw) VALUES(:t, :r, :p, :ts, :a, :b, :c, :a)"),
                      [{"t": tid, "r": rid, "p": pid, "ts": ts.to_pydatetime(), "a": float(v) * (1.3 if ts.tz_convert(TZ).hour < 13 else 1.0), "b": float(v) * 0.7, "c": float(v) * 1.5}
                       for ts, v in gd.items()])
        # pencere DIŞI eski kayıt (40 gün önce): gece işi buna dokunmamalı
        s.execute(text("INSERT INTO skill_daily(tenant_id, plant_id, date, horizon_bucket, mape, rmse, skill_vs_naive, naive_wmape) VALUES(:t, :p, :d, '0-24', 15.0, 1.0, -39.83, 10.73)"),
                  {"t": tid, "p": pid, "d": (bit - pd.Timedelta(days=40)).date()})
        plant = dict(s.execute(text("SELECT p.*, p.tenant_id FROM plants p WHERE id=:p"), {"p": pid}).first()._mapping)
    return tid, pid, plant, bit, olcum, gun_no, saat, eksik


def _sil(tid):
    with bakim_baglami() as s:
        tablolar = [r[0] for r in s.execute(text("SELECT table_name FROM information_schema.columns WHERE column_name='tenant_id' AND table_schema='public' "
                                                 "AND table_name IN ('skill_daily','forecast_values','forecast_runs','scada_hourly','report_log','plants')"))]
        for t in ("skill_daily", "forecast_values", "forecast_runs", "scada_hourly", "report_log", "plants"):
            if t in tablolar:
                s.execute(text(f"DELETE FROM {t} WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


def test_db_t03_gece_isi_skill_daily_api_excel_json_ayni_deger_ve_kapsam():
    tid, pid, plant, bit, olcum, gun_no, saat, eksik = _kur()
    try:
        sonuc = w.gece_skill(plant)
        assert sonuc["durum"] == "ok", sonuc
        hedef = (bit - pd.Timedelta(days=3)).date()                               # 4. gün
        # ---- bağımsız beklenen (4. gün)
        g4 = olcum[gun_no == 3]; g3 = olcum[gun_no == 2]; s4 = saat[gun_no == 3]
        f4 = g4 * np.where(s4 < 13, 1.3, 1.0)
        gunduz = g4 > 20.0                                                         # karne gündüz maskesi: ölçüm > kurulu gücün %2'si
        dun_var = pd.Series(~(saat[gun_no == 2] < 13), index=g4.index)             # dünkü aynı saat ölçülmüş mü
        ortak = gunduz & dun_var
        wm_tum = float((f4 - g4).abs()[gunduz].sum() / g4[gunduz].sum() * 100)
        wm_ortak = float((f4 - g4).abs()[ortak].sum() / g4[ortak].sum() * 100)
        naif_yaklasik = float((pd.Series(g3.values, index=g4.index) - g4).abs()[ortak].sum() / g4[ortak].sum() * 100)   # berrak gök oranı düzeltmesi hariç
        assert int(gunduz.sum()) == 8 and int(ortak.sum()) == 4 and wm_tum > 10.0 and wm_ortak == 0.0 and naif_yaklasik > 90.0
        # ---- skill_daily
        with sistem_baglami() as s:
            sk = pd.read_sql(text("SELECT date, horizon_bucket, mape, naive_wmape, skill_vs_naive, yeniden_hesap_sayisi FROM skill_daily WHERE plant_id=:p ORDER BY 1, 2"),
                             s.connection(), params={"p": pid})
        satir = sk[(sk["date"] == hedef) & (sk["horizon_bucket"] == "0-24")].iloc[0]
        assert float(satir["mape"]) == pytest.approx(wm_tum, abs=1e-6), "genel WMAPE tüm gündüz saatlerinde"
        assert float(satir["skill_vs_naive"]) == pytest.approx(100.0, abs=1e-9), "ortak dört saatte model hatasız → beceri %100 (eski tanım %85 yazardı)"
        assert float(satir["naive_wmape"]) == pytest.approx(naif_yaklasik, abs=1.0), "naif WMAPE ortak saatlerde (berrak gök oranı farkı ±1 puan)"
        ilk = sk[(sk["date"] == (bit - pd.Timedelta(days=6)).date()) & (sk["horizon_bucket"] == "0-24")]
        assert len(ilk) == 1 and pd.isna(ilk.iloc[0]["skill_vs_naive"]) and pd.isna(ilk.iloc[0]["naive_wmape"]), "ilk günde dünkü ölçüm yok: beceri boş (uydurulmaz)"
        eski = sk[sk["date"] == (bit - pd.Timedelta(days=40)).date()].iloc[0]
        assert float(eski["skill_vs_naive"]) == pytest.approx(-39.83) and float(eski["naive_wmape"]) == pytest.approx(10.73), "pencere dışındaki eski kayıt yeniden hesaplanmadı"
        # ---- API
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": tid, "role": "viewer", "exp": 0}
        try:
            c = TestClient(api_main.app)
            y = c.get(f"/v1/plants/{pid}/skill?bucket=0-24&gun=30"); assert y.status_code == 200, y.text[:200]
            yj = y.json(); gunluk = {g["tarih"]: g for g in yj["gunluk"]}
            api_gun = gunluk[hedef.isoformat()]
            assert api_gun["wmape"] == pytest.approx(wm_tum, abs=0.01) and api_gun["naif_wmape"] == pytest.approx(float(satir["naive_wmape"]), abs=0.01)
            dolu = sk[(sk["horizon_bucket"] == "0-24") & sk["skill_vs_naive"].notna() & (sk["date"] > (bit - pd.Timedelta(days=30)).date())]
            assert yj["naife_ustunluk_gun_ort_pct"] == pytest.approx(float(dolu["skill_vs_naive"].mean()), abs=0.01), "günlük becerilerin ortalaması skill_daily ile aynı"
            model_ortak = (dolu["naive_wmape"] * (1 - dolu["skill_vs_naive"] / 100.0)).mean(); beklenen_donem = (1 - model_ortak / dolu["naive_wmape"].mean()) * 100
            assert yj["naife_ustunluk_pct"] == pytest.approx(float(beklenen_donem), abs=0.01), "dönem becerisi aynı gün ve saatlerde"
            assert "birlikte geçerli olduğu saatlerde" in yj["beceri_yontem"]
            # ---- Excel ve JSON (aynı rapor üreticisi)
            x = c.get(f"/v1/plants/{pid}/report?fmt=xlsx"); assert x.status_code == 200, x.text[:200]
            j = c.get(f"/v1/plants/{pid}/report?fmt=json"); assert j.status_code == 200, j.text[:200]
        finally:
            api_main.app.dependency_overrides.clear()
        ws = load_workbook(io.BytesIO(x.content))["Accuracy-ReportCard"]
        satirlar = list(ws.iter_rows(values_only=True))
        bas = next(i for i, r in enumerate(satirlar) if r and r[0] == "tarih")
        kolon = {ad: k for k, ad in enumerate(satirlar[bas])}
        assert {"tarih", "wmape_0_24", "naif_wmape", "skill", "olculdu", "kapsama_pct"} <= set(kolon)
        ex = next(r for r in satirlar[bas + 1:] if r and hasattr(r[0], "date") and r[0].date() == hedef)
        assert ex[kolon["skill"]] == pytest.approx(1.0, abs=1e-6), "Excel beceri 0–1 kesir: 1,00 (eski tanım 0,85)"
        assert ex[kolon["naif_wmape"]] == pytest.approx(round(float(satir["naive_wmape"]), 1), abs=0.051) and ex[kolon["wmape_0_24"]] == pytest.approx(wm_tum, abs=0.051)
        assert ex[kolon["olculdu"]] in (True, "evet", 1)
        gunler = {d["date"]: d for d in json.loads(j.content)["accuracy"]["daily"]}
        jg = gunler[hedef.isoformat()]
        assert jg["skill"] == pytest.approx(1.0, abs=1e-6) and jg["measured"] is True
        assert jg["naive_wmape"] == pytest.approx(ex[kolon["naif_wmape"]], abs=1e-9) and jg["wmape_0_24"] == pytest.approx(ex[kolon["wmape_0_24"]], abs=1e-9)
        assert jg["coverage_pct"] == ex[kolon["kapsama_pct"]], "kapsam Excel ile JSON'da aynı"
        # ---- yeniden koşu: sonuç deterministik, yalnız pencere içi satırlar güncellenir
        w.gece_skill(plant)
        with sistem_baglami() as s:
            sk2 = pd.read_sql(text("SELECT date, skill_vs_naive, naive_wmape, yeniden_hesap_sayisi FROM skill_daily WHERE plant_id=:p AND horizon_bucket='0-24' ORDER BY 1"),
                              s.connection(), params={"p": pid})
        s2 = sk2[sk2["date"] == hedef].iloc[0]; e2 = sk2[sk2["date"] == (bit - pd.Timedelta(days=40)).date()].iloc[0]
        assert float(s2["skill_vs_naive"]) == pytest.approx(100.0, abs=1e-9) and int(s2["yeniden_hesap_sayisi"]) == int(satir["yeniden_hesap_sayisi"]) + 1
        assert int(e2["yeniden_hesap_sayisi"]) == int(eski["yeniden_hesap_sayisi"]) and float(e2["skill_vs_naive"]) == pytest.approx(-39.83)
    finally:
        _sil(tid)


def test_db_t03_donem_ozeti_ayni_gun_ve_saatlerde():
    """Excel özeti (santral_karne_ozeti): dönem becerisi yalnız beceri puanı olan günlerden; referanssız günün WMAPE'si paya girmez."""
    from pvquant.services import dogrulama_service as dgs
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4()); bugun = pd.Timestamp.now(tz=TZ).normalize()
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'p8-t03b', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) VALUES(:p, :t, 'T03 Özet GES', 1000, 1000, 37.87, 32.49, :tz, '{}'::jsonb)"),
                  {"p": pid, "t": tid, "tz": TZ})
        # gün 1: referans var — model(ortak) %5, referans %10 → beceri %50.  gün 2: referans YOK, genel WMAPE %40 (eski tanım bunu paya katardı).
        # gün 3: referans %20, beceri %100 → model(ortak) %0.
        for k, (mape, naif, beceri) in enumerate([(5.0, 10.0, 50.0), (40.0, None, None), (12.0, 20.0, 100.0)]):
            s.execute(text("INSERT INTO skill_daily(tenant_id, plant_id, date, horizon_bucket, mape, rmse, skill_vs_naive, naive_wmape) VALUES(:t, :p, :d, '0-24', :m, 1.0, :s, :n)"),
                      {"t": tid, "p": pid, "d": (bugun - pd.Timedelta(days=k + 1)).date(), "m": mape, "s": beceri, "n": naif})
        k = dgs.santral_karne_ozeti(s, pid)
    try:
        assert k["gun"] == 3 and k["wmape_pct"] == pytest.approx(19.0), "genel WMAPE ortalaması bütün günlerde kalır"
        assert k["naif_wmape_pct"] == pytest.approx(15.0)
        assert k["beceri_naif_pct"] == pytest.approx(round((1 - ((5.0 + 0.0) / 2) / 15.0) * 100, 0)), "(%5 + %0)/2 = %2,5 model; %15 referans → %83"
        assert k["beceri_naif_pct"] != pytest.approx(round((1 - 19.0 / 15.0) * 100, 0)), "eski tanım −%27 verirdi"
    finally:
        _sil(tid)
