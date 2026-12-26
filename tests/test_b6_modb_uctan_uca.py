"""B6 (01.12.2026): Mod B uçtan uca — izole test DB (RLS). Sentetik 60 gün SCADA → kalibrasyon (B2 kapısı geçer) → champion/challenger ve
tavan retleri (aktif kayıt korunur) → servis koşusu (mode B, kalibrasyon_id, ham_fizik ≠ kalibre fizik, bant «nominal») → karne
mod/kalibrasyon kırılımı + PICP50 (B1/B5 kolonları gerçek SQL ile) → B3 hata yolu (OpenMeteoError → jobs_log error → tek yeniden deneme
başarır, ikincisi atlanır). Çekirdek formül/parametre değişmez; kalibrasyon davranışı yalnız kabul kararında sertleşmiştir.
18.12.2026 (§58, CI 50292874619): holdout WMAPE eşiği (<10) takvime bağlı kayıyordu — paylaşılan `_sentetik_meteo` GHI'si sabit sinüs
(03–15 UTC) olduğundan Aralık güneş geometrisiyle (37°K, doğuş ~06 UTC) çelişiyor, holdout (son %20) kış gündönümüne yaklaştıkça
WMAPE artıyordu (çevrimdışı: 10.12 8,8 · 17.12 9,9 · 18.12 10,0 · 31.12 11,4 · Nis 2,0). Aynı SHA 17.12'de geçmişti → regresyon değil, test
kararsızlığı. Düzeltme: bu testte güneş geometrisiyle tutarlı açık-gök GHI (`_sentetik_meteo_gunes`, pvlib Ineichen) — kalıcı %15 kayıp
senaryosu ve tüm eşikler/kabul ölçütleri aynen; WMAPE yıl boyu 1,4–5,9 (çevrimdışı). Tarih seçimi yok; paylaşılan yardımcı değişmedi."""
from __future__ import annotations

import datetime as dt
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_kosu_kunyesi_v2572 import _sentetik_meteo   # servis koşusu için aynen; kalibrasyon/SCADA için güneş-tutarlı üretici (§58)

from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.io.meteo import OpenMeteoError
from pvquant.pipeline.forecast import forecast_7day
from pvquant.services import bagimsiz_dogrulama_service as bd
from pvquant.services import calib_service as cs
from pvquant.services import forecast_service as fs
from pvquant.services.plant_spec_service import plant_spec_kur

KAP, AC = 1200.0, 1000.0


def _sentetik_meteo_gunes(bas: str, gun: int, kosu_zamani=None):
    """§58: güneş geometrisiyle tutarlı sentetik GHI — pvlib Ineichen açık-gök (37°K/32°D; aralık ortası, damga = aralık başı), 20 °C / 3 m/s.
    Sabit sinüs yerine; şekil tarihe göre doğal değişir, fizik ↔ SCADA ilişkisi yıl boyu sabit η ile tutarlı kalır."""
    import pvlib
    from pvquant.io.meteo import MeteoData
    ix = pd.date_range(bas, periods=gun * 24, freq="h", tz="UTC")
    cs_ = pvlib.location.Location(37.0, 32.0, tz="UTC").get_clearsky(ix + pd.Timedelta(minutes=30), model="ineichen")
    ghi = pd.Series(np.clip(cs_["ghi"].values, 0, None), index=ix)
    return MeteoData(ghi=ghi, temp_air=pd.Series(20.0, index=ix), wind_speed_10m=pd.Series(3.0, index=ix), relative_humidity=None, cloud_cover=None,
                     latitude=37.0, longitude=32.0, timezone="UTC", kaynak="acik-nwp", nwp_model="test", kosu_zamani=kosu_zamani)


@pytest.fixture()
def santral_b6():
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'b6-test', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                       "VALUES(:p, :t, 'B6 GES', :k, :a, 37.0, 32.0, 'Europe/Istanbul', '{}')"), {"p": pid, "t": tid, "k": KAP, "a": AC})
    plant = {"id": pid, "tenant_id": tid, "name": "B6 GES", "capacity_kwp": KAP, "ac_limit_kw": AC, "lat": 37.0, "lon": 32.0, "tz": "Europe/Istanbul",
             "params_json": {}}
    yield tid, plant
    with bakim_baglami() as s:
        for t in ("skill_daily", "forecast_values", "forecast_runs", "ml_models", "calibrations", "scada_hourly", "jobs_log"):
            s.execute(text(f"DELETE FROM {t} WHERE plant_id=:p"), {"p": pid})
        s.execute(text("DELETE FROM plants WHERE id=:p"), {"p": pid})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


class _Meteo:
    """OpenMeteoClient yerine: geçmiş (kalibrasyon) ve tahmin (servis) için aynı sentetik şekil; `patla` → OpenMeteoError (01.10/01.11 vakası)."""
    patla = False

    def get_historical(self, latitude, longitude, start_date, end_date):
        if _Meteo.patla:
            raise OpenMeteoError("archive-api: tarih aralığı arşivde yok (sentetik)")
        gun = (pd.Timestamp(end_date) - pd.Timestamp(start_date)).days + 1
        return _sentetik_meteo_gunes(start_date, gun)

    def get_forecast(self, latitude, longitude, days):
        # servis koşusu (bölüm 4: AC tavanı saatleri) mevsimden bağımsız 850 W/m² tepe ister → paylaşılan sinüs üretici AYNEN (önceki davranış)
        return _sentetik_meteo(pd.Timestamp.now("UTC").strftime("%Y-%m-%d"), 3, kosu_zamani=pd.Timestamp.now("UTC").floor("h"))


def _scada_yaz(tid, pid, seri: pd.Series):
    satirlar = [{"t": tid, "p": pid, "ts": ts.to_pydatetime(), "pw": float(v)} for ts, v in seri.items()]
    with tenant_baglami(tid) as s:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, flag, kirpma, kaynak) "
                       "VALUES(:t, :p, :ts, :pw, 'valid', false, 'elle')"), satirlar)


def _kosu_yaz(tid, plant, run_at: pd.Timestamp, mode: str, kid, scada: pd.Series, saat: int = 48, ic_bant: bool = True):
    rid = str(uuid.uuid4())
    ix = pd.date_range(run_at.floor("D"), periods=saat, freq="h", tz="UTC")
    y = scada.reindex(ix).fillna(0.0)
    with tenant_baglami(tid) as s:
        s.execute(text("INSERT INTO forecast_runs(id, tenant_id, plant_id, run_at, mode, model, meteo_source, kalibrasyon_id, etiket, cozunurluk_dk) "
                       "VALUES(:id, :t, :p, :ra, :m, 'barhdadi_bennis', 'test', CAST(:k AS uuid), 'yayin', 60)"),
                  {"id": rid, "t": tid, "p": plant["id"], "ra": run_at.to_pydatetime(), "m": mode, "k": kid})
        s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw, p25_kw, p75_kw, physics_kw, ham_fizik_kw) "
                       "VALUES(:t, :r, :p, :ts, :p50, :p10, :p90, :p25, :p75, :ph, :hf)"),
                  [{"t": tid, "r": rid, "p": plant["id"], "ts": ts.to_pydatetime(), "p50": float(v * 1.05), "p10": float(v * 0.8), "p90": float(v * 1.25),
                    "p25": (float(v * 0.95) if ic_bant else None), "p75": (float(v * 1.15) if ic_bant else None), "ph": float(v * 1.05), "hf": float(v * 1.2)}
                   for ts, v in y.items()])
    return rid


def test_modb_uctan_uca(santral_b6, monkeypatch):
    tid, plant = santral_b6
    monkeypatch.setattr(cs, "OpenMeteoClient", _Meteo)
    monkeypatch.setattr(fs, "OpenMeteoClient", _Meteo)
    _Meteo.patla = False
    # ── 1. sentetik SCADA: arşiv kesiminden (02.10.2026) dün 23:00'a; gerçek = kalibrasyonsuz fizik × 0,85 × gürültü (kalıcı %15 kayıp)
    from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
    bas = pd.Timestamp(ARSIV_KESIM_UTC).tz_localize("UTC") if pd.Timestamp(ARSIV_KESIM_UTC).tzinfo is None else pd.Timestamp(ARSIV_KESIM_UTC)
    bit = pd.Timestamp.now("UTC").floor("D") - pd.Timedelta(hours=1)
    gun = (bit - bas).days + 1
    meteo = _sentetik_meteo_gunes(bas.strftime("%Y-%m-%d"), gun)
    fizik = forecast_7day(meteo, plant_spec_kur(plant)).hourly["p_ac_kw"]
    rng = np.random.default_rng(6)
    scada = (fizik * 0.85 * rng.uniform(0.97, 1.03, len(fizik))).clip(lower=0.0)
    scada = scada[scada.index <= bit]
    _scada_yaz(tid, plant["id"], scada)
    # ── 2. kalibrasyon → Mod B, B2 kapısı geçer, künye dolu
    r = cs.kalibre_et(tid, plant, hibrit=False)
    assert r["mode"] == "B" and r["calibration_id"], r
    cid = str(r["calibration_id"])
    assert 0.72 <= r["eta_bos"] <= 0.90   # 0,93 × 0,85 ≈ 0,79; kelepçeye dayanmaz
    with tenant_baglami(tid) as s:
        k = s.execute(text("SELECT id, mode, active, quality_json FROM calibrations WHERE plant_id=:p"), {"p": plant["id"]}).mappings().all()
    assert len(k) == 1 and k[0]["active"] and k[0]["mode"] == "B"
    q = k[0]["quality_json"]
    assert q["kapi"]["gecti"] is True and q["kapi"]["onceki_aktif_holdout_wmape_pct"] is None and q["kapi"]["tavan_pct"] == 35.0
    assert q["wmape_holdout_pct"] is not None and q["wmape_holdout_pct"] < 10 and q["holdout_saat"] >= 72
    assert q["kimliklenebilirlik"]["poa_kaynagi"] == "nwp_perez" and q["kimliklenebilirlik"]["ac_limit_kw"] == AC and q["poa_kaynagi"] == "nwp_perez"
    assert q["wmape_holdout_nwp_poa_pct"] == q["wmape_holdout_pct"] and q["holdout_kirpma_saat"] == 0
    assert q["degerlendirme"] == "orneklem_ici+holdout"
    # ── 3. challenger reddi: önceki aktif holdout «1 %» gibi davranırsa yeni kayıt yazılmaz, aktif kayıt korunur
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: 0.01)
    monkeypatch.setattr(cs, "MOD_B_CHALLENGER_TOLERANS_PT", 0.0)   # §58: açık-gök GHI ile holdout ≈ %1,4 → 0,01 + 3 pt toleransı geçerdi; ret senaryosu için tolerans test içinde 0 (üretim sabiti değişmez, undo ile geri)
    r2 = cs.kalibre_et(tid, plant, hibrit=False)
    assert r2["mode"] == "atlandi" and "challenger" in r2["kapi"] and r2["kapi_kaydi"]["onceki_aktif_holdout_wmape_pct"] == 0.01
    monkeypatch.undo()
    monkeypatch.setattr(cs, "OpenMeteoClient", _Meteo)
    monkeypatch.setattr(fs, "OpenMeteoClient", _Meteo)
    # ── 3b. tavan reddi
    monkeypatch.setattr(cs, "MOD_B_HOLDOUT_WMAPE_TAVAN_PCT", 0.01)
    r3 = cs.kalibre_et(tid, plant, hibrit=False)
    assert r3["mode"] == "atlandi" and "tavanı" in r3["kapi"]
    monkeypatch.setattr(cs, "MOD_B_HOLDOUT_WMAPE_TAVAN_PCT", 35.0)
    with tenant_baglami(tid) as s:
        k2 = s.execute(text("SELECT id, active FROM calibrations WHERE plant_id=:p"), {"p": plant["id"]}).mappings().all()
    assert len(k2) == 1 and str(k2[0]["id"]) == cid and k2[0]["active"]
    # ── 4. servis koşusu: mode B, kalibrasyon_id, ham fizik ayrı, bant «nominal»
    run_id = fs.uret_ve_kaydet(tid, plant, etiket="elle")
    with tenant_baglami(tid) as s:
        ko = s.execute(text("SELECT mode, kalibrasyon_id, veri_kalitesi_json FROM forecast_runs WHERE id=CAST(:r AS uuid)"), {"r": str(run_id)}).mappings().first()
        dg = s.execute(text("SELECT physics_kw, ham_fizik_kw, p50_kw FROM forecast_values WHERE run_id=CAST(:r AS uuid) AND physics_kw > 1 ORDER BY ts_utc"),
                       {"r": str(run_id)}).mappings().all()
    assert ko["mode"] == "B" and str(ko["kalibrasyon_id"]) == cid
    vk = ko["veri_kalitesi_json"]
    assert vk["ham_fizik"] == "ayri" and vk["bant_etiketi"] == "nominal" and vk["ufuk_sigma_uyumlu"] is None and vk["geri_dusus"] is None
    oran = np.array([d["physics_kw"] / d["ham_fizik_kw"] for d in dg if d["ham_fizik_kw"] and d["ham_fizik_kw"] < 0.95 * AC])   # AC tavanı dışı saatler
    assert len(oran) >= 4 and 0.8 <= float(np.median(oran)) <= 0.9   # kalibre fizik / ham fizik ≈ η_kalibre / η_varsayılan ≈ 0,85
    assert any(d["ham_fizik_kw"] >= 0.99 * AC and d["physics_kw"] >= 0.99 * AC for d in dg)   # tavan saatlerinde ikisi de AC sınırında (tavan modellenir)
    # ── 5. karne: iki yayın koşusu (B iç bantlı, A iç bantsız) → skill_daily mod/kalibrasyon/PICP50 kolonları
    import apps.worker.main as w
    bugun = pd.Timestamp.now("UTC").floor("D")
    _kosu_yaz(tid, plant, bugun - pd.Timedelta(days=3, hours=-3), "B", cid, scada, ic_bant=True)
    _kosu_yaz(tid, plant, bugun - pd.Timedelta(days=6, hours=-3), "A", None, scada, ic_bant=False)
    w.gece_skill(plant, pencere_gun=10)
    with tenant_baglami(tid) as s:
        sk = s.execute(text("SELECT date, horizon_bucket, mode, kalibrasyon_id, mod_karisik, picp80, picp50, ic_bant_n FROM skill_daily "
                            "WHERE plant_id=:p ORDER BY date, horizon_bucket"), {"p": plant["id"]}).mappings().all()
    assert sk, "karne satırı yok"
    b_sat = [x for x in sk if x["mode"] == "B"]
    a_sat = [x for x in sk if x["mode"] == "A"]
    assert b_sat and a_sat and all(str(x["kalibrasyon_id"]) == cid and not x["mod_karisik"] for x in b_sat)
    assert all(x["kalibrasyon_id"] is None for x in a_sat)
    assert all(x["picp50"] is not None and x["ic_bant_n"] >= 3 for x in b_sat) and all(x["picp50"] is None for x in a_sat)
    assert all(x["picp80"] is not None for x in b_sat + a_sat)
    # bağımsız doğrulama okuyucusu yeni kolonları gerçek SQL ile okur
    df, kosular = bd.tahmin_oku(tid, plant["id"], (bugun - pd.Timedelta(days=7)).to_pydatetime(), bugun.to_pydatetime())
    assert {"p25_kw", "p75_kw", "ham_fizik_kw"} <= set(df.columns) and {"A", "B"} <= set(kosular["mode"])
    # ── 6. B3 hata yolu: aylık kalibrasyon OpenMeteoError → jobs_log error → ertesi gün tek yeniden deneme başarır → ikincisi atlanır
    monkeypatch.setattr(w, "_tum_santraller", lambda: [plant])
    _Meteo.patla = True
    w._logla("aylik_kalibrasyon", w.aylik_kalibrasyon)()
    with sistem_baglami() as s:
        j = s.execute(text("SELECT status, detail FROM jobs_log WHERE job='aylik_kalibrasyon' AND plant_id=:p ORDER BY started DESC LIMIT 1"),
                      {"p": plant["id"]}).mappings().first()
    assert j["status"] == "error" and j["detail"].startswith("OpenMeteoError:")
    _Meteo.patla = False
    w._logla("kalibrasyon_yeniden_deneme", w.kalibrasyon_yeniden_deneme)()
    with sistem_baglami() as s:
        d = s.execute(text("SELECT status, sonuc_json FROM jobs_log WHERE job='kalibrasyon_yeniden_deneme' AND plant_id=:p ORDER BY started DESC LIMIT 1"),
                      {"p": plant["id"]}).mappings().first()
    assert d["status"] == "ok" and d["sonuc_json"]["yeniden_deneme"] is True and d["sonuc_json"]["mode"] in ("B", "C")   # aylık iş hibrit=True: sentetik veride C kapısı geçebilir (servis yine bekçiye tabi)
    with tenant_baglami(tid) as s:
        k3 = s.execute(text("SELECT count(*) AS n, count(*) FILTER (WHERE active) AS aktif FROM calibrations WHERE plant_id=:p"), {"p": plant["id"]}).mappings().first()
    assert k3["n"] == 2 and k3["aktif"] == 1   # yeniden deneme yeni kaydı yazdı (champion kıyası geçti), tek aktif
    # Mod C servis bekçisi: kalibrasyon C olsa bile servis koşusu C yazmaz (mod_c_musteri kapalı → geri_dusus=mod_c_kapali)
    run2 = fs.uret_ve_kaydet(tid, plant, etiket="elle")
    with tenant_baglami(tid) as s:
        ko2 = s.execute(text("SELECT mode, veri_kalitesi_json FROM forecast_runs WHERE id=CAST(:r AS uuid)"), {"r": str(run2)}).mappings().first()
    assert ko2["mode"] in ("A", "B") and ko2["mode"] != "C"
    if d["sonuc_json"]["mode"] == "C":
        assert ko2["veri_kalitesi_json"]["geri_dusus"] == "mod_c_kapali"
    r4 = w.kalibrasyon_yeniden_deneme(plant)
    assert r4["durum"] == "atlandi" and "zaten yapıldı" in r4["neden"]
    _ = dt
