"""T4.6 A (DB + HTTP) — gerçek TimescaleDB, gerçek okuma yolu (tahmin_oku → forecast_runs/forecast_values), gerçek uç.

A1: aynı saatler için dört koşu yazılır — yayımlanmış (eski), gölge, arşiv meteolu ve backtest modeli (hepsi daha yeni). Risk ucu yalnız
    yayımlanmış koşuyu seçmeli; künye ve bant o koşudan gelmeli. Gölge arşivi (forecast_runs/forecast_values satırları) değişmemeli.
A2/A3: günlük enerji bandı gerçek uçta senaryo gün toplamlarından; yanıt katı JSON (NaN/Infinity yok).
İkinci kiracı aynı santral kimliğiyle hiçbir şey göremez (404). Zaman ve kimlikler sabittir; ağ yoktur.
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.ext.platform import risk_motoru as rm
from pvquant.services import finansal_risk_service as fr

TZ = "Europe/Istanbul"
BUGUN = date(2026, 12, 21)
SIMDI = datetime(2026, 12, 21, 10, 0, tzinfo=ZoneInfo(TZ))
KAP_KWP = 2000.0


def _ucgen_kw(idx) -> np.ndarray:
    h = idx.tz_convert(TZ).hour.values
    return np.maximum(0.0, 1.0 - np.abs(h - 12) / 5.0) * 1000.0


@pytest.fixture()
def santral():
    tid, tid2, pid = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    g = pd.date_range(pd.Timestamp("2026-12-22", tz=TZ), pd.Timestamp("2026-12-24", tz=TZ), freq="h", inclusive="left").tz_convert("UTC")
    p = _ucgen_kw(g)
    kosular = {}
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 't46-a', 'active'), (:t2, 't46-a-2', 'active')"), {"t": tid, "t2": tid2})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, 'T46 A GES', :k, 37.0, 32.0, :tz, '{\"segment\": \"lisansli_serbest\"}')"),
                  {"p": pid, "t": tid, "k": KAP_KWP, "tz": TZ})
        # (ad, koşu zamanı, model, meteo, etiket, P50 çarpanı) — uygunsuz üç koşu yayımlanandan DAHA YENİ
        for ad, ra, model, meteo, etiket, carpan in [
                ("yayin", "2026-12-20T03:00:00Z", "barhdadi_bennis", "acik-nwp", "yayin", 1.0),
                ("golge", "2026-12-21T04:00:00Z", "barhdadi_bennis", "acik-nwp", "golge", 1.9),
                ("arsiv", "2026-12-21T05:00:00Z", "barhdadi_bennis", "open-meteo-arsiv", "yayin", 1.7),   # eski damga: etiket varsayılanı «yayin», meteo arşiv
                ("backtest", "2026-12-21T06:00:00Z", "backtest", "acik-nwp", "yayin", 1.5)]:              # eski damga: model backtest
            rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json, etiket) "
                                 "VALUES(CAST(:t AS uuid), :p, :ra, 'B', :m, :ms, '{}', :e) RETURNING id"),
                            {"t": tid, "p": pid, "ra": pd.Timestamp(ra).to_pydatetime(), "m": model, "ms": meteo, "e": etiket}).scalar()
            kosular[ad] = str(rid)
            s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :p50, :p10, :p90)"),
                      [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "p50": float(v * carpan), "p10": float(v * carpan * 0.5), "p90": float(min(v * carpan * 1.5, KAP_KWP))}
                       for t, v in zip(g, p, strict=True)])
    yield {"tid": tid, "tid2": tid2, "pid": pid, "izgara": g, "p_mw": p / 1000.0, "kosular": kosular}
    api_main.app.dependency_overrides.clear()
    with bakim_baglami() as s:
        for t in ("denetim_izi", "forecast_values", "forecast_runs", "plants"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id IN (:t, :t2)"), {"t": tid, "t2": tid2})
        s.execute(text("DELETE FROM tenants WHERE id IN (:t, :t2)"), {"t": tid, "t2": tid2})


def _arsiv_ozeti(tid, pid) -> list:
    with tenant_baglami(tid) as s:
        return [tuple(r) for r in s.execute(text(
            "SELECT r.id::text, r.etiket, r.model, r.meteo_source, count(f.*), round(sum(f.p50_kw)::numeric, 6) FROM forecast_runs r JOIN forecast_values f ON f.run_id = r.id "
            "WHERE r.plant_id = CAST(:p AS uuid) GROUP BY r.id, r.etiket, r.model, r.meteo_source ORDER BY r.run_at"), {"p": pid})]


def _plant(tid, pid) -> dict:
    with tenant_baglami(tid) as s:
        return dict(s.execute(text("SELECT id, name, capacity_kwp, tz, lat, lon, params_json FROM plants WHERE id = CAST(:p AS uuid)"), {"p": pid}).mappings().first())


def test_db_a1_servis_yalniz_yayimlanan_kosuyu_secer_golge_arsivi_degismez(santral):
    tid, pid = santral["tid"], santral["pid"]
    once = _arsiv_ozeti(tid, pid)
    assert [x[1] for x in once] == ["yayin", "golge", "yayin", "yayin"] and [x[3] for x in once][2] == "open-meteo-arsiv" and [x[2] for x in once][3] == "backtest"
    r = fr.risk(tid, _plant(tid, pid), gun_ileri=2, bugun=BUGUN, simdi=SIMDI)
    json.dumps(r, allow_nan=False)
    assert r["kosu"]["run_id"] == santral["kosular"]["yayin"] and r["kosu"]["model"] == "barhdadi_bennis" and r["bant_hata"] is None
    p_mw = santral["p_mw"]
    for i, gun in enumerate(r["gunler"]):
        assert gun["nokta_mwh"] == pytest.approx(5.0) and gun["kapsam"] == "tam" and gun["bant_saat"] == 24   # gölge (9,5), arşiv (8,5), backtest (7,5) değil
        # YH-006 (27.12.2026): günlük aralık ufuktan bağımsız ortak işlevden — her gün kendi saatleriyle, tek günlük ufukla aynı sayı
        s = slice(i * 24, (i + 1) * 24)
        sen = rm.senaryo_uret(p_mw[s] * 0.5, p_mw[s], np.minimum(p_mw[s] * 1.5, KAP_KWP / 1000.0), np.zeros(24, dtype=int), n=400, seed=0, ust_sinir=KAP_KWP / 1000.0)
        np.testing.assert_allclose([gun["bant_mwh"][k] for k in ("p10", "p50", "p90")], np.quantile(sen.sum(axis=1), [0.1, 0.5, 0.9]), atol=1e-9)
    assert _arsiv_ozeti(tid, pid) == once   # okuma yolu arşive yazmaz


def test_db_a1_yalniz_golge_kalinca_kunye_bos_bant_olculemez(santral):
    tid, pid = santral["tid"], santral["pid"]
    with bakim_baglami() as s:
        s.execute(text("DELETE FROM forecast_values WHERE run_id <> CAST(:g AS uuid) AND plant_id = CAST(:p AS uuid)"), {"g": santral["kosular"]["golge"], "p": pid})
        s.execute(text("DELETE FROM forecast_runs WHERE id <> CAST(:g AS uuid) AND plant_id = CAST(:p AS uuid)"), {"g": santral["kosular"]["golge"], "p": pid})
    r = fr.risk(tid, _plant(tid, pid), gun_ileri=2, bugun=BUGUN, simdi=SIMDI)
    assert r["kosu"] is None and all(g["bant_mwh"] == {"p10": None, "p50": None, "p90": None} and g["kapsam"] == "yok" for g in r["gunler"])
    assert r["kapsam"]["durum"] == "yok" and r["saatlik"] == []


def test_db_a_http_ucu_ayni_secim_kati_json_ve_kiraci_yalitimi(santral, monkeypatch):
    tid, pid = santral["tid"], santral["pid"]
    asil = fr.risk
    monkeypatch.setattr(fr, "risk", lambda t, p, gun_ileri=3, **k: asil(t, p, gun_ileri=gun_ileri, bugun=BUGUN, simdi=SIMDI, **k))   # yalnız saat sabitlenir
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": "editor", "exp": 0}   # Rapor Faz 0 (R4): tutar uçları Editör / Yönetici ister
    y = TestClient(api_main.app).get(f"/v1/plants/{pid}/finans/risk?gun=1&taze=1")   # tek gün: 05_Kanit/OKU.md hedefiyle aynı senaryo kümesi
    assert y.status_code == 200, y.text
    assert "NaN" not in y.text and "Infinity" not in y.text
    j = y.json()
    assert j["kosu"]["run_id"] == santral["kosular"]["yayin"] and j["ufuk"] == {"bas": "2026-12-22", "bit": "2026-12-23", "gun": 1}
    g0 = j["gunler"][0]
    assert g0["tarih"] == "2026-12-22" and g0["program_kaynak"] == "son_tahmin" and g0["bant_kaynak"] == "senaryo" and g0["nokta_mwh"] == pytest.approx(5.0)
    np.testing.assert_allclose([g0["bant_mwh"][k] for k in ("p10", "p50", "p90")], [2.81525427, 4.95641858, 6.80731198], atol=1e-6)
    # geçmiş ölçüm yok → kalibrasyon kapısı geçmez → TL yok; enerji bandı yine var
    assert j["kalibre"] is False and g0["beklenen_tl"] is None and g0["kantil_tl"] is None and j["kgup_senaryolari"]["durum"] == "kalibre_degil" and "donem" not in j
    assert j["kapsam"] == {"saat": 24, "bant_saat": 24, "dagilim_saat": 24, "hesap_saat": 24, "hesap_gun": 1, "durum": "tam"}
    # ikinci kiracı: aynı santral kimliği görünmez
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": santral["tid2"], "role": "admin", "exp": 0}
    assert TestClient(api_main.app).get(f"/v1/plants/{pid}/finans/risk?gun=2&taze=1").status_code == 404
