"""T1/T2 (08.12.2026): müşteri alım provası ve veri kalitesi DB sargısı — SAF testler (DB/ağ yok)."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

KOK = Path(__file__).resolve().parent.parent


def _yukle():
    spec = importlib.util.spec_from_file_location("onboarding_prova", KOK / "scripts" / "onboarding_prova.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_zenodo_donusturucu_zaman_damgasi_ve_birimler(tmp_path, monkeypatch):
    m = _yukle()
    # DATA sayfası başlıksız: gün 1..2, saat 1..24; güç W → kW; saat N → aralık başı N−1
    satir = []
    for gun in (1, 2):
        for saat in range(1, 25):
            satir.append([gun, 0.99, saat, 0.0, 5.0, 80, 2.0, 900.0, 10, 400.0 if 9 <= saat <= 16 else 0.0] + [0, 0] * 5 + [1000.0 if 9 <= saat <= 16 else 0.0])
    df = pd.DataFrame(satir)
    monkeypatch.setattr(pd, "read_excel", lambda *a, **k: df)
    cikti = tmp_path / "k.csv"
    r = m.zenodo_konya_donustur(tmp_path / "x.xlsx", 2025, cikti)
    out = pd.read_csv(cikti)
    assert r["satir"] == 48 and out["Time"].iloc[0] == "2025-01-01 00:00:00" and out["Time"].iloc[-1] == "2025-01-02 23:00:00"
    assert out["Active Power(kW)"].max() == pytest.approx(1.0) and "GHI(W/m2)" in out.columns and "POA" not in " ".join(out.columns)
    assert list(out.columns) == ["Time", "Active Power(kW)", "Ambient Temperature(°C)", "Wind Speed(m/s)", "GHI(W/m2)"]


def test_db_guvenlik_kapisi_yerel_disi_reddeder(monkeypatch):
    m = _yukle()
    a = SimpleNamespace(dosya="x.csv", cikti=None, uretim_onayi=False)
    p = m.Prova(a)
    monkeypatch.setenv("PVQ_DB_URL", "postgresql+psycopg://pvq_api:gizli@178.18.206.235:5432/pvquant")
    with pytest.raises(RuntimeError, match="yerel değil"):
        p.a0_guvenlik()
    monkeypatch.setenv("PVQ_DB_URL", "postgresql+psycopg://pvquant:x@127.0.0.1:55432/pvquant")
    import pvquant.db as db
    class _S:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, q):
            return SimpleNamespace(scalar=lambda: ("v2681" if "alembic" in str(q) else 3))
    monkeypatch.setattr(db, "sistem_baglami", lambda: _S())
    r = p.a0_guvenlik()
    assert r["db_host"] == "127.0.0.1" and r["alembic"] == "v2681"


def test_santral_tara_db_sargisi_okur_yazmaz(monkeypatch):
    from pvquant.services import ingest_service
    from pvquant.services import veri_kalite_tarama as vk
    ix = pd.date_range("2025-01-01", periods=24 * 120, freq="h", tz="UTC")
    saat = ix.hour
    ghi = pd.Series(np.where((saat >= 6) & (saat <= 17), 500.0, 0.0), index=ix)
    p = (ghi / 1000.0 * 1.2).clip(upper=1.5)                      # 1,5 kW AC sınırında; aşım yok
    df = pd.DataFrame({"power_kw": p, "poa_wm2": ghi, "t_air": 10.0, "energy_kwh": np.nan, "t_module": np.nan, "wind_ms": np.nan, "kirpma": False})
    monkeypatch.setattr(ingest_service, "scada_oku", lambda t, pid: df)
    plant = {"id": "p", "capacity_kwp": 1.5, "ac_limit_kw": 1.5}
    r = vk.santral_tara("t", plant)
    assert r["kaynak"]["ghi"].startswith("olculen_poa") and r["ac_asimi"]["sinif"] == "temiz" and r["zaman_kaymasi"]["sinif"] == "temiz"
    r2 = vk.santral_tara("t", plant, ghi=ghi.shift(1).fillna(0.0))   # verilen seri önceliklidir
    assert r2["kaynak"]["ghi"] == "verilen seri"
    monkeypatch.setattr(ingest_service, "scada_oku", lambda t, pid: df.drop(columns=["poa_wm2"]).assign(poa_wm2=np.nan))
    r3 = vk.santral_tara("t", plant)
    assert r3["kaynak"]["ghi"] == "yok" and r3["zaman_kaymasi"]["sinif"] == "uygulanamaz" and r3["ac_asimi"]["sinif"] == "temiz"
    monkeypatch.setattr(ingest_service, "scada_oku", lambda t, pid: pd.DataFrame())
    assert vk.santral_tara("t", plant)["durum"] == "veri_yok"


def test_kalibre_et_bos_pencere_cokmez_acik_sebep(monkeypatch):
    """08.12 prova bulgusu: NWP arşiv kesimi öncesi veri → kalibrasyon penceresi boş → eskiden NaT.strftime ile çöküyordu; artık fail-closed + sebep."""
    from pvquant.services import calib_service as cs
    ix = pd.date_range("2025-01-01", periods=48, freq="h", tz="UTC")
    scada = SimpleNamespace(power_kw=pd.Series(np.nan, index=ix[:0]), poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None, energy_kwh=None)
    monkeypatch.setattr(cs, "_scada_data", lambda t, p, **k: (scada, None))
    monkeypatch.setattr(cs, "_meteo", lambda *a, **k: (_ for _ in ()).throw(AssertionError("boş pencerede meteo çekilmemeli")))
    def _yasak(*a, **k):
        raise AssertionError("DB'ye yazılmamalı")
    monkeypatch.setattr(cs, "tenant_baglami", _yasak)
    r = cs.kalibre_et("t", {"id": "p", "name": "t", "capacity_kwp": 1.5, "lat": 37.9, "lon": 32.5, "tz": "UTC"}, hibrit=True)
    assert r["mode"] == "atlandi" and "penceresinde ölçüm yok" in r["kapi"] and r["kapi_kaydi"]["pencere_saat"] == 0 and r["artefakt"] is None and r["calibration_id"] is None
