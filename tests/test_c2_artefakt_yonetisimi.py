"""C2 (01.12.2026): Mod C artefakt yaşam döngüsü + santral kapsamlı aktivasyon — saf kurallar ve izole test DB (RLS).
Değişmez artefakt kaydı (sha256, sürüm, holdout), champion/challenger (eşdeğer holdout dilimi), yalnız-ekleme onay izi, geri alma,
küresel kesici fail-closed, kiracı yalıtımı. Çekirdek/LightGBM/eşik değişmez."""
from __future__ import annotations

import pickle
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_kosu_kunyesi_v2572 import _sentetik_meteo

from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.pipeline.forecast import forecast_7day
from pvquant.services import calib_service as cs
from pvquant.services import forecast_service as fs
from pvquant.services import mod_c_aktivasyon_service as ms
from pvquant.services import mod_c_bekcisi as mb
from pvquant.services.plant_spec_service import plant_spec_kur

KAP, AC = 1200.0, 1000.0


# ───────────────────────────────────────────── saf
def test_sampiyon_karari():
    assert cs.sampiyon_karari(20.0, None, sampiyon_var=False)[0] == "sampiyon"
    assert cs.sampiyon_karari(None, 15.0, sampiyon_var=True) == ("reddedildi", "aday holdout skoru hesaplanamadı")
    assert cs.sampiyon_karari(20.0, None, sampiyon_var=True)[0] == "sampiyon"            # şampiyon skorlanamaz → aday devralır
    assert cs.sampiyon_karari(18.0, 15.0, sampiyon_var=True)[0] == "sampiyon"            # 18 ≤ 15 + 3
    assert cs.sampiyon_karari(18.01, 15.0, sampiyon_var=True)[0] == "reddedildi"
    assert cs.sampiyon_karari(float("nan"), 15.0, sampiyon_var=True)[0] == "reddedildi"
    assert cs.SAMPIYON_TOLERANS_PT == 3.0


def test_santral_onayi_gecerli_ve_bekci_zinciri(tmp_path):
    assert mb.santral_onayi_gecerli(None, "abc") == (False, "mod_c_santral_onaysiz")
    assert mb.santral_onayi_gecerli({"durum": "kapali", "artefakt_sha16": "abc"}, "abc") == (False, "mod_c_santral_onaysiz")
    assert mb.santral_onayi_gecerli({"durum": "acik", "artefakt_sha16": "eski"}, "abc") == (False, "hibrit_artefakt_onaysiz")   # şampiyon değişti
    assert mb.santral_onayi_gecerli({"durum": "ACIK", "artefakt_sha16": "ABC"}, "abc") == (True, None)
    yol = tmp_path / "hyb.pkl"
    yol.write_bytes(b"artefakt")
    sha = fs._artefakt_sha16(str(yol))
    yuklendi = []

    def _yukle(y):
        yuklendi.append(y)
        return object()
    akt = {"etkin": True, "onayli": frozenset()}
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, str(yol), akt, yukle=_yukle, sha16=fs._artefakt_sha16, santral_onay=None)
    assert (g.mode, g.geri_dusus, yuklendi) == ("B", "mod_c_santral_onaysiz", [])              # onay yok → pickle hiç yüklenmez
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, str(yol), {"etkin": False, "onayli": frozenset()}, yukle=_yukle, sha16=fs._artefakt_sha16,
                        santral_onay={"durum": "acik", "artefakt_sha16": sha})
    assert (g.mode, g.geri_dusus, yuklendi) == ("B", "mod_c_kapali", [])                         # küresel kesici üstün
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, str(yol), {"etkin": True, "onayli": frozenset({"baska"})}, yukle=_yukle, sha16=fs._artefakt_sha16,
                        santral_onay={"durum": "acik", "artefakt_sha16": sha})
    assert (g.mode, g.geri_dusus, yuklendi) == ("B", "hibrit_artefakt_onaysiz", [])              # ortam listesi doluysa ek kısıt


class _Model:
    """Picklable sahte hibrit artefakt: skor sabiti ve bölme künyesi."""
    def __init__(self, oran, kesim):
        self.oran = oran
        self._bolme = {"yontem": "kronolojik_uc_yollu", "kesim_holdout": kesim}
        self._conformal_offset_kw = 0.0


def test_sampiyon_holdout_wmape_esdeger_dilim(monkeypatch):
    ix = pd.date_range("2026-11-01", periods=240, freq="h", tz="UTC")
    y = pd.Series(np.where(ix.hour.isin(range(6, 18)), 500.0, 0.0), index=ix)
    scada = SimpleNamespace(power_kw=y)
    monkeypatch.setattr("pvquant.pipeline.hybrid_ui.hybrid_forecast_hourly", lambda m, meteo: pd.DataFrame({"p50_kw": y * m.oran}))
    kesim = "2026-11-08T00:00:00+00:00"
    assert cs.sampiyon_holdout_wmape(_Model(1.10, kesim), None, scada, kesim) == pytest.approx(10.0)
    assert cs.sampiyon_holdout_wmape(_Model(0.95, kesim), None, scada, kesim) == pytest.approx(5.0)
    assert cs.sampiyon_holdout_wmape(None, None, scada, kesim) is None
    assert cs.sampiyon_holdout_wmape(_Model(1.0, kesim), None, scada, "2026-11-10T22:00:00+00:00") is None   # <24 gündüz saati → None


# ───────────────────────────────────────────── DB
@pytest.fixture()
def santral_c2():
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'c2-test', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                       "VALUES(:p, :t, 'C2 GES', :k, :a, 37.0, 32.0, 'Europe/Istanbul', '{}')"), {"p": pid, "t": tid, "k": KAP, "a": AC})
    plant = {"id": pid, "tenant_id": tid, "name": "C2 GES", "capacity_kwp": KAP, "ac_limit_kw": AC, "lat": 37.0, "lon": 32.0, "tz": "Europe/Istanbul",
             "params_json": {}}
    yield tid, plant
    with bakim_baglami() as s:
        for t in ("mod_c_aktivasyon", "skill_daily", "forecast_values", "forecast_runs", "ml_models", "calibrations", "scada_hourly", "jobs_log"):
            s.execute(text(f"DELETE FROM {t} WHERE plant_id=:p"), {"p": pid})
        s.execute(text("DELETE FROM plants WHERE id=:p"), {"p": pid})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


class _Meteo:
    def get_historical(self, latitude, longitude, start_date, end_date):
        return _sentetik_meteo(start_date, (pd.Timestamp(end_date) - pd.Timestamp(start_date)).days + 1)

    def get_forecast(self, latitude, longitude, days):
        return _sentetik_meteo(pd.Timestamp.now("UTC").strftime("%Y-%m-%d"), 3, kosu_zamani=pd.Timestamp.now("UTC").floor("h"))


def _scada_yaz(tid, pid, seri):
    with tenant_baglami(tid) as s:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, flag, kirpma, kaynak) VALUES(:t, :p, :ts, :pw, 'valid', false, 'elle')"),
                  [{"t": tid, "p": pid, "ts": ts.to_pydatetime(), "pw": float(v)} for ts, v in seri.items()])


def _hibrit_sonuc(model, holdout=15.0, fizik=20.0):
    return SimpleNamespace(ok=True, error=None, model=model, holdout_mape_pct=holdout, holdout_wmape_pct=holdout, holdout_rmse_kw=50.0,
                           physics_mape_pct=fizik, physics_wmape_pct=fizik, improvement_pct=(fizik - holdout) / fizik * 100, holdout_hours=200,
                           trained_at=None, coverage_p10_p90_pct=80.0, band_width_mean_kw=100.0, band_width_pct_of_p50=20.0, raw_report={})


def test_db_artefakt_yasam_dongusu_ve_aktivasyon(santral_c2, monkeypatch):
    tid, plant = santral_c2
    monkeypatch.setattr(cs, "OpenMeteoClient", _Meteo)
    monkeypatch.setattr(fs, "OpenMeteoClient", _Meteo)
    from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
    bas = pd.Timestamp(ARSIV_KESIM_UTC)
    bas = bas.tz_localize("UTC") if bas.tzinfo is None else bas
    bit = pd.Timestamp.now("UTC").floor("D") - pd.Timedelta(hours=1)
    meteo = _sentetik_meteo(bas.strftime("%Y-%m-%d"), (bit - bas).days + 1)
    fizik = forecast_7day(meteo, plant_spec_kur(plant)).hourly["p_ac_kw"]
    scada = (fizik * 0.85 * np.random.default_rng(3).uniform(0.97, 1.03, len(fizik))).clip(lower=0.0)
    _scada_yaz(tid, plant["id"], scada[scada.index <= bit])
    kesim = (bit - pd.Timedelta(days=12)).isoformat()
    # skor: sahte artefakt oranı ile (ölçüm × oran) → WMAPE = |oran − 1| × 100 (eşdeğer dilimde aday ve şampiyon aynı fonksiyonla)
    monkeypatch.setattr("pvquant.pipeline.hybrid_ui.hybrid_forecast_hourly", lambda m, mt: pd.DataFrame({"p50_kw": pd.Series(scada) * m.oran}))
    adaylar = iter([_Model(1.10, kesim), _Model(1.20, kesim), _Model(1.05, kesim)])
    monkeypatch.setattr(cs, "run_hybrid_training", lambda **k: _hibrit_sonuc(next(adaylar)))
    # ── 1. ilk aday (07.12 ayrışma): Mod B kapısı geçer → kalibrasyon cal1 (önce, ayrı işlem); hibrit cal1'e bağlı eğitilir → artefakt
    #      'aday', active=false (terfi yalnız onay_yaz); kalibrasyon mode 'C' damgası artefaktla aynı işlemde
    r1 = cs.kalibre_et(tid, plant, hibrit=True)
    assert r1["mode"] == "C" and r1["gate"]["gecti"] and r1["gate"]["sampiyon"]["karar"] == "sampiyon" and r1["calibration_id"]
    cal1 = str(r1["calibration_id"])
    assert r1["artefakt"]["onay_durumu"] == "aday" and r1["artefakt"]["kalibrasyon_id"] == cal1 and r1["artefakt"]["kalibrasyon_kaynak"] == "yeni"
    assert r1["gate"]["kalibrasyon_baglami"] == {"kalibrasyon_id": cal1, "kaynak": "yeni", "eta_bos": r1["eta_bos"], "bg": r1["bg"]}
    arts = ms.artefaktlar(tid, plant["id"])
    assert len(arts) == 1 and arts[0]["surum"] == 1 and arts[0]["active"] is False and arts[0]["onay_durumu"] == "aday" and len(arts[0]["artefakt_sha16"]) == 16
    assert arts[0]["kalibrasyon_id"] == cal1 and arts[0]["holdout_json"]["kesim_holdout"] == kesim and arts[0]["holdout_json"]["aday_esdeger_wmape_pct"] == pytest.approx(10.0, abs=0.5)
    m1 = arts[0]["id"]
    with tenant_baglami(tid) as s:
        yol, s256, kal_mode = s.execute(text("SELECT m.artifact_path, m.artefakt_sha256, c.mode FROM ml_models m JOIN calibrations c ON c.id=CAST(:c AS uuid) "
                                             "WHERE m.id=CAST(:m AS uuid)"), {"m": m1, "c": cal1}).first()
        import hashlib
        assert hashlib.sha256(Path(yol).read_bytes()).hexdigest() == s256 and kal_mode == "C"   # dosya bütünlüğü; mode C damgası
        with pytest.raises(Exception, match="değişmez"):                                        # değişmezlik tetikleyicisi (bağ da training_report_json'da)
            s.execute(text("UPDATE ml_models SET artifact_path='/tmp/x' WHERE id=CAST(:m AS uuid)"), {"m": m1})
    # ── 1b. idempotent: aynı artefakt (aynı sha256) aynı kalibrasyona ikinci kez yazılmaz, dosya/satır yok
    servis = {"kalibrasyon_id": cal1, "eta_bos": r1["eta_bos"], "bg": r1["bg"], "mode": "B", "created_at": None, "kaynak": "yeni"}
    hyb = _hibrit_sonuc(_Model(1.10, kesim))
    a2 = cs._artefakt_yaz(tid, plant, hyb, hyb, None, servis, SimpleNamespace(power_kw=scada), None, kalibrasyon_mode_c=False)
    assert a2["idempotent"] is True and a2["ml_model_id"] == m1 and len(ms.artefaktlar(tid, plant["id"])) == 1
    # ── 2. onay yok → B (aday var, aktif yok → künye santral_onaysiz, «artefakt yok» değil); terfi = onay_yaz(acik): bağ (cal1 = aktif) ∧ dosya
    #      sha256 doğrulanır → active + sampiyon → servis C (küresel kesici açık, uyum sahte)
    def _girdi():
        g = fs.girdileri_topla(tid, plant, 3)
        return g.mode, g.geri_dusus
    monkeypatch.setattr(mb, "get_settings", lambda: SimpleNamespace(mod_c_musteri="acik", mod_c_onayli_artefakt="", kt_referans="toa"))
    monkeypatch.setattr(mb, "artefakt_uyumlu", lambda m: (True, None))
    monkeypatch.setattr(fs, "_model_yukle", lambda yol: _Model(1.0, kesim))
    assert ms.son_onay(tid, plant["id"]) is None and _girdi() == ("B", "mod_c_santral_onaysiz")
    with pytest.raises(ValueError):
        ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="", ml_model_id=m1)        # onaylayan zorunlu
    with pytest.raises(ValueError):
        ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="op", ml_model_id=str(uuid.uuid4()))   # başka santral/yok
    ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", gerekce="pilot", ml_model_id=m1)
    arts = ms.artefaktlar(tid, plant["id"])
    assert arts[0]["active"] is True and arts[0]["onay_durumu"] == "sampiyon" and arts[0]["kiyas_json"]["terfi"]["kalibrasyon_id"] == cal1
    assert ms.son_onay(tid, plant["id"])["artefakt_sha16"] == arts[0]["artefakt_sha16"] and _girdi() == ("C", None)
    # ── 3. daha kötü aday (WMAPE 20 > şampiyon 10 + 3) → 'reddedildi', active=false, şampiyon m1 korunur; AMA Mod B challenger kapısı geçti →
    #      yeni kalibrasyon cal2 → m1 cal1'e bağlı → servis bekçisi OTOMATİK B: hibrit_kalibrasyon_uyumsuz (Mod B şampiyonu değişti)
    r2 = cs.kalibre_et(tid, plant, hibrit=True)
    assert r2["mode"] == "C" and r2["gate"]["sampiyon"]["karar"] == "reddedildi" and r2["gate"]["sampiyon"]["sampiyon_kaynak"] == "esdeger_dilim"
    cal2 = str(r2["calibration_id"])
    assert cal2 != cal1 and r2["artefakt"]["onay_durumu"] == "reddedildi" and r2["artefakt"]["kalibrasyon_id"] == cal2
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    assert [a["onay_durumu"] for a in arts] == ["sampiyon", "reddedildi"] and [a["active"] for a in arts] == [True, False]
    assert "şampiyon korunur" in arts[1]["red_neden"] and _girdi() == ("B", "hibrit_kalibrasyon_uyumsuz")
    with pytest.raises(ValueError, match="terfi edilemez"):
        ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", ml_model_id=arts[1]["id"])   # reddedilen aday terfi edemez
    # ── 4. daha iyi aday (5 ≤ 10 + 3) → 'aday' cal3'e bağlı; m1 active kalır (terfi yok); m1'e onay → uyumsuz (ValueError, otomatik ret);
    #      m3'e onay → terfi (bağ cal3 = aktif) → C, m1 emekli
    r3 = cs.kalibre_et(tid, plant, hibrit=True)
    assert r3["gate"]["sampiyon"]["karar"] == "sampiyon" and r3["artefakt"]["onay_durumu"] == "aday"
    cal3 = str(r3["calibration_id"])
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    assert [a["onay_durumu"] for a in arts] == ["sampiyon", "reddedildi", "aday"] and [a["active"] for a in arts] == [True, False, False]
    assert arts[2]["kalibrasyon_id"] == cal3
    m3, sha3 = arts[2]["id"], arts[2]["artefakt_sha16"]
    with pytest.raises(ValueError, match="uyumsuz"):
        ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", gerekce="pilot", ml_model_id=m1)   # cal1 ≠ aktif cal3
    assert _girdi() == ("B", "hibrit_kalibrasyon_uyumsuz")                                   # m1 hâlâ aktif ama bağı kopuk → B
    ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", gerekce="pilot", ml_model_id=m3)
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    assert [a["onay_durumu"] for a in arts] == ["emekli", "reddedildi", "sampiyon"] and [a["active"] for a in arts] == [False, False, True]
    assert ms.son_onay(tid, plant["id"])["artefakt_sha16"] == sha3 and _girdi() == ("C", None)
    monkeypatch.setattr(mb, "get_settings", lambda: SimpleNamespace(mod_c_musteri="kapali", mod_c_onayli_artefakt="", kt_referans="toa"))
    assert _girdi() == ("B", "mod_c_kapali")                                              # küresel kesici her zaman üstün
    monkeypatch.setattr(mb, "get_settings", lambda: SimpleNamespace(mod_c_musteri="acik", mod_c_onayli_artefakt="", kt_referans="toa"))
    # ── 5. kapat → B; denetim izi yalnız ekleme (UPDATE yasak); geçmiş 3 satır (acik m1, acik m3, kapali)
    ms.onay_yaz(tid, plant["id"], durum="kapali", onaylayan="urun sahibi", gerekce="geri alma")
    assert _girdi() == ("B", "mod_c_santral_onaysiz") and len(ms.gecmis(tid, plant["id"])) == 3
    with tenant_baglami(tid) as s, pytest.raises(Exception, match="yalnız ekleme|permission denied"):   # kiracı rolü: yetki yok (ve tetikleyici)
        s.execute(text("UPDATE mod_c_aktivasyon SET durum='acik' WHERE plant_id=CAST(:p AS uuid)"), {"p": plant["id"]})
    with bakim_baglami() as s, pytest.raises(Exception, match="yalnız ekleme"):                           # sahip rolü bile UPDATE edemez (tetikleyici)
        s.execute(text("UPDATE mod_c_aktivasyon SET durum='acik' WHERE plant_id=CAST(:p AS uuid)"), {"p": plant["id"]})
    # ── 6. şampiyon geri alma: m1 yeniden aktif ama cal1'e bağlı → onay (kapalı) → B; m1'e onay → uyumsuz ValueError (otomatik ret);
    #      m3'e onay → terfi → C (bağ cal3 = aktif), m1 emekli
    ms.sampiyonu_geri_al(tid, plant["id"], m1, aktor="urun sahibi", gerekce="m3 sahada kötü")
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    assert [a["active"] for a in arts] == [True, False, False] and arts[0]["onay_durumu"] == "sampiyon" and arts[2]["onay_durumu"] == "emekli"
    assert _girdi() == ("B", "mod_c_santral_onaysiz")
    with pytest.raises(ValueError, match="uyumsuz"):
        ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", ml_model_id=m1)
    ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", ml_model_id=m3)
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    assert [a["active"] for a in arts] == [False, False, True] and arts[0]["onay_durumu"] == "emekli" and _girdi() == ("C", None)
    # ── 7. kiracı yalıtımı: başka kiracı bu santralın onay/artefakt kayıtlarını göremez, yazamaz
    yabanci = str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'c2-yabanci', 'active')"), {"t": yabanci})
    try:
        with tenant_baglami(yabanci) as s:
            assert s.execute(text("SELECT count(*) FROM mod_c_aktivasyon WHERE plant_id=CAST(:p AS uuid)"), {"p": plant["id"]}).scalar() == 0
            assert s.execute(text("SELECT count(*) FROM ml_models WHERE plant_id=CAST(:p AS uuid)"), {"p": plant["id"]}).scalar() == 0
        with pytest.raises(Exception):
            ms.onay_yaz(yabanci, plant["id"], durum="kapali", onaylayan="saldirgan")   # yabancı bağlamda santral görünmez / RLS WITH CHECK
    finally:
        with bakim_baglami() as s:
            s.execute(text("DELETE FROM mod_c_aktivasyon WHERE tenant_id=:t"), {"t": yabanci})
            s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": yabanci})
    _ = pickle
