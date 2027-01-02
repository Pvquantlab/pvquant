"""M2 (08.12.2026): elle meteo planı → kalibre_et (sessiz ikame yok), quality_json.meteo künyesi, plan doğrulama, CLI ayrıştırma; DB'siz."""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest

from pvquant.io.meteo import MeteoData
from pvquant.services import calib_service as cs

IDX = pd.date_range("2025-06-01", periods=24 * 20, freq="h", tz="UTC")


def _md(kunye):
    s = pd.Series(300.0, index=IDX)
    return MeteoData(ghi=s, temp_air=s * 0 + 22, wind_speed_10m=s * 0 + 2, relative_humidity=None, cloud_cover=None, latitude=37.7, longitude=33.5,
                     timezone="UTC", kaynak="cams", nwp_model="CAMS Radiation (Copernicus) + sıcaklık: era5_land / rüzgar: nasa_power", kunye=kunye)


def test_meteo_plani_dogrulama():
    assert cs.meteo_plani(None) is None
    assert cs.meteo_plani({"ghi": "otomatik"}).otomatik_mi
    p = cs.meteo_plani({"temp": "era5_land", "wind": None})
    assert p.sozluk() == {"ghi": "otomatik", "temp": "era5_land", "wind": "otomatik"}
    with pytest.raises(ValueError):
        cs.meteo_plani({"ghi": "era5"})          # ERA5 ışınım vermez
    with pytest.raises(ValueError):
        cs.meteo_plani({"nem": "cams"})          # bilinmeyen alan


def _hazirla(monkeypatch, scada_idx=IDX):
    sc = SimpleNamespace(power_kw=pd.Series(100.0, index=scada_idx))
    monkeypatch.setattr(cs, "_scada_data", lambda t, p, **k: (sc, None, {"sinif": "tarihsel", "pencere_saat": 240}))
    monkeypatch.setattr(cs, "calibrate_from_scada", lambda **kw: SimpleNamespace(eta_bos=0.9, bg=0.3, warnings=[], n_valid_hours=400, plant=None,
                                                                             validation_after=SimpleNamespace(mape_pct=20.0, wmape_pct=18.0, total_deviation_pct=1.0),
                                                                             validation_before=SimpleNamespace(mape_pct=30.0, wmape_pct=25.0, total_deviation_pct=5.0)))
    monkeypatch.setattr(cs, "_kronolojik_holdout", lambda *a, **k: {"wmape_holdout_pct": None, "holdout_not": "yetersiz", "holdout_saat": 0})   # kapı düşer → yazma yok
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: None)
    monkeypatch.setattr(cs, "kimliklenebilirlik_kunyesi", lambda *a, **k: ({}, []))
    monkeypatch.setattr(cs, "_plant_spec", lambda p: SimpleNamespace(capacity_kwp=1000.0, lat=37.7, lon=33.5))
    monkeypatch.setattr(cs, "tenant_baglami", lambda *a, **k: (_ for _ in ()).throw(AssertionError("DB'ye yazılmamalı")))


def test_elle_plan_motoru_cagirir_ve_kunye_sonuca_girer(monkeypatch):
    _hazirla(monkeypatch)
    from pvquant.io import meteo_motoru as mm
    cagri: list = []
    kunye = {"surum": "M1", "plan": {"ghi": "otomatik", "temp": "era5_land", "wind": "nasa_power"},
             "bilesenler": {"ghi": {"kaynak": "cams", "kapsama": 1.0, "denenen": ["nwp_arsiv:yok", "cams:ok"]}, "temp": {"kaynak": "era5_land", "kapsama": 1.0, "denenen": ["era5_land:ok"]},
                            "wind": {"kaynak": "nasa_power", "kapsama": 1.0, "denenen": ["nasa_power:ok"]}}, "atif": ["cams", "era5_land", "nasa_power"]}
    monkeypatch.setattr(mm, "getir", lambda la, lo, s, e, plan=None, asgari_kapsama=0.9: cagri.append(plan.sozluk()) or _md(kunye))
    monkeypatch.setattr(cs.OpenMeteoClient, "get_historical", lambda *a, **k: (_ for _ in ()).throw(AssertionError("elle planda eski yol çağrılmamalı")))
    r = cs.kalibre_et("t", {"id": "p", "lat": 37.7, "lon": 33.5}, meteo_plan={"temp": "era5_land", "wind": "nasa_power"})
    assert cagri == [{"ghi": "otomatik", "temp": "era5_land", "wind": "nasa_power"}]
    assert r["mode"] == "atlandi"   # holdout yetersiz → Mod B kapısı düştü (eşik aynen), kayıt yok
    assert r["meteo"]["plan"] == {"ghi": "otomatik", "temp": "era5_land", "wind": "nasa_power"} and r["meteo"]["uygulandi"] is True
    assert r["meteo"]["kunye"]["bilesenler"]["temp"]["kaynak"] == "era5_land" and r["meteo"]["kaynak"] == "cams"
    assert r["pencere"]["meteo_kaynak"] == "cams"


def test_elle_plan_kapsamiyorsa_atlandi_ikame_yok(monkeypatch):
    _hazirla(monkeypatch)
    from pvquant.io import meteo_motoru as mm
    monkeypatch.setattr(mm, "getir", lambda *a, **k: None)
    eski = []
    monkeypatch.setattr(cs.OpenMeteoClient, "get_historical", lambda *a, **k: eski.append(1) or _md(None))
    r = cs.kalibre_et("t", {"id": "p", "lat": 37.7, "lon": 33.5}, meteo_plan={"ghi": "cams", "temp": "era5", "wind": "era5"})
    assert r["mode"] == "atlandi" and "elle seçilen meteo kaynakları uygulanamadı" in r["kapi"] and r["calibration_id"] is None
    assert r["meteo"] == {"plan": {"ghi": "cams", "temp": "era5", "wind": "era5"}, "kunye": None, "uygulandi": False, "neden": r["kapi"]}
    assert eski == []   # operasyonel pencereye / eski zincire DÜŞÜLMEDİ


def test_plan_yoksa_eski_imza_ve_kunye_alani(monkeypatch):
    _hazirla(monkeypatch)
    monkeypatch.setattr(cs, "_meteo", lambda p, idx: _md({"surum": "M1", "plan": {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}, "bilesenler": {}, "atif": ["cams"]}))
    r = cs.kalibre_et("t", {"id": "p", "lat": 37.7, "lon": 33.5})
    assert r["meteo"]["plan"] == {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"} and r["meteo"]["kunye"]["atif"] == ["cams"]


def test_cli_meteo_plan_ayristir():
    import importlib.util
    from pathlib import Path
    yol = Path(__file__).resolve().parent.parent / "scripts" / "kalibrasyon_kos.py"
    spec = importlib.util.spec_from_file_location("kalibrasyon_kos", yol)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.meteo_plan_ayristir(None) is None and m.meteo_plan_ayristir("") is None
    assert m.meteo_plan_ayristir("ghi=cams, temp=era5_land") == {"ghi": "cams", "temp": "era5_land"}
    with pytest.raises(SystemExit):
        m.meteo_plan_ayristir("cams")


def test_kalibrasyon_ozeti_meteo_ve_pencere(monkeypatch):
    r = SimpleNamespace(mode="B", quality_json={"meteo": {"plan": {"ghi": "otomatik"}}, "pencere": {"sinif": "tarihsel"}, "warnings": []}, params_json={"eta_bos": 0.9, "bg": 0.3},
                        n_valid_hours=100, created_at=None)
    monkeypatch.setattr(cs, "aktif_kalibrasyon", lambda t, p: r)
    monkeypatch.setattr(cs, "fizik_terimleri", lambda t, p: {})
    o = cs.kalibrasyon_ozeti("t", "p")
    assert o["meteo"] == {"plan": {"ghi": "otomatik"}} and o["pencere"] == {"sinif": "tarihsel"}


# --- API (TestClient; DB'siz) ---------------------------------------------------------------------------------------
@pytest.fixture
def istemci(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    monkeypatch.setattr(api_main.plant_service, "getir", lambda t, p: {"id": p, "tenant_id": t, "lat": 37.7, "lon": 33.5, "capacity_kwp": 1000.0} if p == "p1" else None)
    yield TestClient(api_main.app), api_main
    api_main.app.dependency_overrides.clear()


def test_api_meteo_kaynaklari(istemci, monkeypatch):
    c, _ = istemci
    from pvquant import config
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(cams_email="x", cds_key=None))
    r = c.get("/v1/meteo/kaynaklar")
    assert r.status_code == 200
    g = r.json()
    k = {x["anahtar"]: x for x in g["kaynaklar"]}
    assert set(k) == {"nwp_arsiv", "cams", "pvgis", "nasa_power", "era5", "era5_land"} and g["otomatik_sira"]["temp"] == ["nwp_arsiv", "era5", "nasa_power"]
    assert k["cams"]["kullanilabilir"] is True and k["era5_land"]["kullanilabilir"] is False and "CDS" in k["era5_land"]["eksik"]
    assert k["cams"]["lisans"] == "CC BY 4.0" and "üstünlüğü iddiası yoktur" in g["not"]
    assert "x" not in r.text   # e-posta sızmaz


def test_api_calistir_onay_plan_ve_santral_kapilari(istemci, monkeypatch):
    c, _ = istemci
    from pvquant.services import calib_service
    monkeypatch.setattr(calib_service, "kalibre_et", lambda *a, **k: (_ for _ in ()).throw(AssertionError("kapılar geçilmeden çağrılmamalı")))
    assert c.post("/v1/plants/p1/kalibrasyon/calistir", json={"onay": False}).status_code == 400
    assert c.post("/v1/plants/p1/kalibrasyon/calistir", json={"onay": True, "meteo_plan": {"ghi": "era5"}}).status_code == 422   # sunucu tarafı plan doğrulama
    assert c.post("/v1/plants/p1/kalibrasyon/calistir", json={"onay": True, "pencere": "yok"}).status_code == 422
    assert c.post("/v1/plants/baska/kalibrasyon/calistir", json={"onay": True}).status_code == 404   # kiracı dışı/yok santral


def test_api_calistir_viewer_403(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "viewer", "exp": 0}
    try:
        assert TestClient(api_main.app).post("/v1/plants/p1/kalibrasyon/calistir", json={"onay": True}).status_code == 403
    finally:
        api_main.app.dependency_overrides.clear()


def test_api_calistir_basarili_yanit(istemci, monkeypatch):
    c, _ = istemci
    from pvquant.services import calib_service
    gelen: dict = {}

    def _kal(tenant_id, plant, hibrit=False, *, pencere="otomatik", meteo_getir=None, meteo_plan=None):
        gelen.update(tenant_id=tenant_id, plant_id=plant["id"], pencere=pencere, meteo_plan=meteo_plan, hibrit=hibrit)
        return {"mode": "atlandi", "kapi": "elle seçilen meteo kaynakları uygulanamadı: kapsamıyor", "kapi_kaydi": {"gecti": False}, "calibration_id": None, "gate": None,
                "pencere": {"sinif": "tarihsel"}, "meteo": {"plan": meteo_plan, "kunye": None, "uygulandi": False, "neden": "kapsamıyor"}, "warnings": []}
    monkeypatch.setattr(calib_service, "kalibre_et", _kal)
    r = c.post("/v1/plants/p1/kalibrasyon/calistir", json={"onay": True, "pencere": "tarihsel", "meteo_plan": {"ghi": "cams", "temp": "era5_land", "wind": "otomatik"}})
    assert r.status_code == 200
    g = r.json()
    assert gelen == {"tenant_id": "t", "plant_id": "p1", "pencere": "tarihsel", "meteo_plan": {"ghi": "cams", "temp": "era5_land", "wind": "otomatik"}, "hibrit": False}
    assert g["durum"] == "atlandi" and g["meteo"]["uygulandi"] is False and "uygulanamadı" in g["kabul_sebebi"] and g["calibration_id"] is None
