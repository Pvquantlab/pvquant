"""T5 DB test yardımcıları — iki SENTETİK kuruluş (K1, K2), her birinde bir santral (1.000 kWp). Gerçek TimescaleDB; satır güvenliği
etkin uygulama rolüyle okunur (PVQ_DB_URL = pvq_api); temizlik bakım bağlamıyla (DB sahibi). Müşteri verisi yoktur."""
from __future__ import annotations

import json
import uuid

import pandas as pd
import pytest
from sqlalchemy import text

from pvquant.db import bakim_baglami, sistem_baglami

TABLOLAR = ("mod_c_aktivasyon", "ml_models", "forecast_values", "forecast_runs", "scada_hourly", "konformal_ayar", "calibrations")


def kurulus_olustur(ad: str, kapasite: float = 1000.0, params: dict | None = None) -> tuple[str, dict]:
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, :a, 'active')"), {"t": tid, "a": f"t5-{ad}-{tid[:8]}"})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, tilt, azimuth, panel_tech, params_json) "
                       "VALUES(:p, :t, :a, :k, :k, 37.9, 32.5, 'Europe/Istanbul', 25, 180, 'bifacial', CAST(:pj AS jsonb))"),
                  {"p": pid, "t": tid, "a": f"T5 {ad} GES", "k": kapasite, "pj": json.dumps(params or {})})
    return tid, {"id": pid, "tenant_id": tid, "name": f"T5 {ad} GES", "capacity_kwp": kapasite, "ac_limit_kw": kapasite, "lat": 37.9, "lon": 32.5,
                 "tz": "Europe/Istanbul", "tilt": 25.0, "azimuth": 180.0, "panel_tech": "bifacial", "params_json": dict(params or {})}


def kurulus_sil(tid: str) -> None:
    with bakim_baglami() as s:
        for t in TABLOLAR:
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM jobs_log WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM plants WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


@pytest.fixture()
def iki_kurulus():
    (t1, p1), (t2, p2) = kurulus_olustur("K1", params={"segment": "lisansli_serbest"}), kurulus_olustur("K2", params={"segment": "lisansli_serbest"})
    try:
        yield {"K1": (t1, p1), "K2": (t2, p2)}
    finally:
        kurulus_sil(t1)
        kurulus_sil(t2)


def _ham(satir, kolon: str, varsayilan):
    """Ham bant kolonu varsa o (T5-H: servis ≠ ham), yoksa servis değeri (eski davranış)."""
    v = getattr(satir, kolon, varsayilan)
    return None if v is None or pd.isna(v) else float(v)


def kosu_yaz(tid: str, pid: str, df: pd.DataFrame, *, kalibrasyon_id=None) -> dict:
    """Seçim sözleşmesindeki satırları (run_id başına bir koşu) arşiv tablolarına yazar; {metin run_id: uuid} döner. Yalnız test kurulumudur."""
    kimlik: dict = {}
    with bakim_baglami() as s:
        for rid, g in df.groupby("run_id", sort=False):
            r0 = g.iloc[0]
            uid = str(uuid.uuid4())
            kimlik[str(rid)] = uid
            dusus = r0.get("geri_dusus")
            dusus = None if dusus is None or (isinstance(dusus, float) and pd.isna(dusus)) else str(dusus)
            nwp = r0.get("nwp_kosu_zamani")
            s.execute(text("INSERT INTO forecast_runs(id, tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json, kalibrasyon_id, nwp_kosu_zamani, etiket, satir_sayisi, yazilim_surumu) "
                           "VALUES(:i, :t, :p, :r, :m, :mo, :ms, CAST(:oz AS jsonb), :k, :n, :e, :ss, 't5-test')"),
                      {"i": uid, "t": tid, "p": pid, "r": pd.Timestamp(r0["run_at"]).to_pydatetime(), "m": r0["mode"], "mo": r0.get("model") or "barhdadi_bennis",
                       "ms": r0.get("meteo_source") or "acik-nwp", "oz": json.dumps({"geri_dusus": dusus, "etiket": r0.get("etiket") or "yayin"}),
                       "k": kalibrasyon_id, "n": (None if nwp is None or pd.isna(nwp) else pd.Timestamp(nwp).to_pydatetime()), "e": r0.get("etiket") or "yayin", "ss": len(g)})
            s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw, p10_ham_kw, p90_ham_kw) VALUES(:t, :i, :p, :ts, :a, :b, :c, :hb, :hc)"),
                      [{"t": tid, "i": uid, "p": pid, "ts": pd.Timestamp(x.ts_utc).to_pydatetime(), "a": float(x.p50_kw),
                        "b": (None if pd.isna(x.p10_kw) else float(x.p10_kw)), "c": (None if pd.isna(x.p90_kw) else float(x.p90_kw)),
                        "hb": _ham(x, "p10_ham_kw", x.p10_kw), "hc": _ham(x, "p90_ham_kw", x.p90_kw)} for x in g.itertuples()])
    return kimlik


def olcum_yaz(tid: str, pid: str, seri: pd.Series, flag: str = "valid") -> None:
    """Saatlik gerçekleşen (kW = kWh/saat). NaN yazılmaz (ölçüm yok = satır yok)."""
    sat = [{"t": tid, "p": pid, "ts": pd.Timestamp(ts).to_pydatetime(), "v": float(v), "f": flag} for ts, v in seri.dropna().items()]
    if sat:
        with bakim_baglami() as s:
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :v, :v, :f, 60) "
                           "ON CONFLICT (plant_id, ts_utc) DO UPDATE SET power_kw=EXCLUDED.power_kw, energy_kwh=EXCLUDED.energy_kwh, flag=EXCLUDED.flag"), sat)


def tablo_parmak_izi(tid: str, tablolar=("calibrations", "ml_models", "mod_c_aktivasyon", "konformal_ayar", "forecast_runs", "forecast_values")) -> dict:
    """Yazma olmadığını kanıtlamak için: kiracının tablo başına satır sayısı + içerik özeti (md5)."""
    out = {}
    with sistem_baglami() as s:
        for t in tablolar:
            r = s.execute(text(f"SELECT count(*), COALESCE(md5(string_agg(md5(x::text), '' ORDER BY md5(x::text))), '') FROM {t} x WHERE tenant_id=:t"), {"t": tid}).one()
            out[t] = (int(r[0]), r[1])
    return out
