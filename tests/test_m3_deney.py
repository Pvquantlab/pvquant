"""M3 (09.12.2026): rapor-only karşılaştırma motoru — dilimler, ortak saat metrikleri, kabul kapısı (eşik aynen), iptal, plan sınırı; DB'siz ve ağsız."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pvquant.io.meteo import MeteoData
from pvquant.io.scada import SCADAData
from pvquant.services import calib_service as cs
from pvquant.services import deney_service as ds

IDX = pd.date_range("2025-05-01", periods=24 * 60, freq="h", tz="UTC")   # 60 gün
GUNDUZ = np.array([max(0.0, np.sin((h - 6) / 12 * np.pi)) for h in IDX.hour])
GERCEK = pd.Series(800.0 * GUNDUZ, index=IDX)


def _scada():
    return SCADAData(power_kw=GERCEK.copy(), energy_kwh=None, poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None,
                     plant_name="Deney GES", timestep_minutes=60)


def _md(plan, temp_k="era5"):
    s = pd.Series(600.0 * GUNDUZ, index=IDX)
    kunye = {"surum": "M1", "plan": plan, "atif": ["cams"], "bilesenler": {"ghi": {"kaynak": "cams", "kapsama": 1.0, "denenen": ["cams:ok"]},
             "temp": {"kaynak": temp_k, "kapsama": 0.97, "denenen": [f"{temp_k}:ok"]}, "wind": {"kaynak": temp_k, "kapsama": 0.97, "denenen": [f"{temp_k}:ok"]}}}
    return MeteoData(ghi=s, temp_air=s * 0 + 20, wind_speed_10m=s * 0 + 2, relative_humidity=None, cloud_cover=None, latitude=37.7, longitude=33.5,
                     timezone="UTC", kaynak="cams", nwp_model="x", kunye=kunye)


def _uydur_fabrikasi(carpan: float):
    """Sahte uydurma: eğitim dilimi dışına tahmin üretmez (dilim sınırı testi); tahmin = gerçek × çarpan."""
    def _uydur(scada_e, md, spec, scada_tum):
        assert scada_e.power_kw.index.max() < scada_tum.power_kw.index[int(len(IDX) * 0.6)]   # eğitim yalnız ilk %60
        cr = SimpleNamespace(eta_bos=0.9, bg=0.3, n_valid_hours=int((scada_e.power_kw > 1).sum()), plant=None,
                             validation_after=SimpleNamespace(total_deviation_pct=(carpan - 1) * 100))
        return cr, GERCEK * carpan
    return _uydur


@pytest.fixture
def plant(monkeypatch):
    monkeypatch.setattr(cs, "_plant_spec", lambda p: SimpleNamespace(capacity_kwp=1000.0))
    return {"id": "p", "tenant_id": "t", "lat": 37.7, "lon": 33.5, "capacity_kwp": 1000.0, "name": "Deney GES"}


def test_plan_listesi_dogrulama_tekilleme_sinir():
    assert ds.plan_listesi(None) == [{"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}]
    assert len(ds.plan_listesi([{"temp": "era5"}, {"temp": "era5"}, {}])) == 2
    with pytest.raises(ValueError):
        ds.plan_listesi([{"temp": k} for k in ("era5", "era5_land", "nasa_power", "nwp_arsiv", "pvgis")])
    with pytest.raises(ValueError):
        ds.plan_listesi([{"ghi": "era5"}])


def test_metrikler_esik_ve_formuller():
    g = pd.Series([0.0, 10.0, 20.0], index=IDX[:3])
    p = pd.Series([5.0, 12.0, 16.0], index=IDX[:3])
    m = ds._metrikler(p, g)
    assert m["n"] == 2 and m["wmape_pct"] == 20.0 and m["mae_kw"] == 3.0 and m["mbe_kw"] == -1.0 and abs(m["rmse_kw"] - np.sqrt(10)) < 0.01
    assert ds._metrikler(p, g * 0)["n"] == 0


def test_karsilastir_ortak_saat_ve_kabul(plant):
    planlar = [{}, {"temp": "nasa_power"}]
    cagri = []
    def _getir(p, idx, meteo_plan=None):
        cagri.append(meteo_plan)
        return _md(meteo_plan or {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}, "nasa_power" if meteo_plan else "era5")
    uydurlar = iter([_uydur_fabrikasi(1.10), _uydur_fabrikasi(0.95)])
    r = ds.karsilastir("t", plant, planlar, scada=_scada(), pb={"sinif": "tarihsel"}, meteo_getir=_getir, uydur=lambda *a: next(uydurlar)(*a))
    assert cagri == [None, {"ghi": "otomatik", "temp": "nasa_power", "wind": "otomatik"}]   # otomatik plan eski imzayla
    assert r["yazma"].startswith("hayır") and r["uygulanan_plan"] == 2 and r["dilimler"]["egitim"]["saat"] > r["dilimler"]["holdout"]["saat"]
    p0, p1 = r["planlar"]
    assert p0["kaynaklar"]["temp"] == "era5" and p1["kaynaklar"]["temp"] == "nasa_power" and p1["kapsama"]["temp"] == 0.97
    assert r["ortak_saat"]["holdout"] > 0 and p0["holdout"]["n"] == p1["holdout"]["n"] == r["ortak_saat"]["holdout"]   # aynı ortak küme
    assert p0["holdout"]["wmape_pct"] == 10.0 and p1["holdout"]["wmape_pct"] == 5.0 and p1["holdout"]["mbe_kw"] < 0 < p0["holdout"]["mbe_kw"]
    assert p0["kabul"]["gecti"] is True and p1["kabul"]["gecti"] is True and p0["kendi_holdout"]["wmape_pct"] == 10.0
    assert "üstünlük" in r["not"]


def test_plan_uygulanamazsa_ve_kapi_reddi(plant):
    def _getir(p, idx, meteo_plan=None):
        if meteo_plan and meteo_plan.get("temp") == "era5_land":
            raise RuntimeError("kapsamıyor")
        return _md({"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"})
    r = ds.karsilastir("t", plant, [{}, {"temp": "era5_land"}], scada=_scada(), meteo_getir=_getir, uydur=_uydur_fabrikasi(1.60))   # %60 fazla → sapma tavanı
    p0, p1 = r["planlar"]
    assert p1["uygulandi"] is False and "kapsamıyor" in p1["neden"] and p1["holdout"] is None
    assert p0["uygulandi"] is True and p0["kabul"]["gecti"] is False and p0["kabul"]["sebep"]   # eşik aynen: red, sebepli
    assert r["uygulanan_plan"] == 1 and p0["holdout"]["n"] == r["ortak_saat"]["holdout"]


def test_iptal_ve_ilerleme(plant):
    adimlar = []
    sayac = {"n": 0}
    def _iptal():
        sayac["n"] += 1
        return sayac["n"] > 1   # ilk plandan sonra iptal
    r = ds.karsilastir("t", plant, [{}, {"temp": "era5"}, {"temp": "nasa_power"}], scada=_scada(), meteo_getir=lambda p, idx, meteo_plan=None: _md({}),
                       uydur=_uydur_fabrikasi(1.0), ilerleme=lambda a, t, m: adimlar.append((a, t)), iptal=_iptal)
    assert [p["neden"] for p in r["planlar"]] == [None, "iptal edildi", "iptal edildi"] and adimlar[0] == (1, 3) and r["uygulanan_plan"] == 1


def test_yetersiz_olcum(plant):
    sc = _scada()
    sc = SCADAData(power_kw=sc.power_kw.iloc[:100], energy_kwh=None, poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None,
                                  plant_name="x", timestep_minutes=60)
    r = ds.karsilastir("t", plant, [{}], scada=sc)
    assert "yetersiz" in r["hata"] and r["planlar"] == []


# --- API iş kaydı (TestClient; sahte karşılaştırma) --------------------------------------------------------------------
@pytest.fixture
def istemci(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    from pvquant.services import deney_isleri
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    monkeypatch.setattr(api_main.plant_service, "getir", lambda t, p: {"id": p, "tenant_id": t, "lat": 37.7, "lon": 33.5, "capacity_kwp": 1000.0, "name": "x"} if p == "p1" else None)
    deney_isleri._isler.clear()
    yield TestClient(api_main.app), deney_isleri
    api_main.app.dependency_overrides.clear()
    deney_isleri._isler.clear()


def test_api_deney_kapilar(istemci):
    c, _ = istemci
    assert c.post("/v1/plants/p1/kalibrasyon/deney", json={"onay": False, "planlar": []}).status_code == 400
    assert c.post("/v1/plants/p1/kalibrasyon/deney", json={"onay": True, "planlar": [{"ghi": "era5"}]}).status_code == 422
    assert c.post("/v1/plants/p1/kalibrasyon/deney", json={"onay": True, "planlar": [{"temp": k} for k in ("era5", "era5_land", "nasa_power", "nwp_arsiv", "pvgis")]}).status_code == 422
    assert c.post("/v1/plants/yok/kalibrasyon/deney", json={"onay": True}).status_code == 404
    assert c.get("/v1/plants/p1/kalibrasyon/deney/yokboyle").status_code == 404


def test_api_deney_yasam_dongusu_ve_sinir(istemci, monkeypatch):
    import threading
    import time
    c, isler = istemci
    from pvquant.services import deney_service
    kapi = threading.Event()
    def _sahte(tenant_id, plant, planlar, *, pencere="otomatik", ilerleme=None, iptal=None, **k):
        ilerleme(1, len(planlar), "plan 1: meteo alınıyor")
        kapi.wait(5)
        return {"rapor": True, "planlar": [{"plan": p, "uygulandi": not (iptal and iptal())} for p in planlar], "iptal_goruldu": bool(iptal and iptal())}
    monkeypatch.setattr(deney_service, "karsilastir", _sahte)
    r = c.post("/v1/plants/p1/kalibrasyon/deney", json={"onay": True, "planlar": [{}, {"temp": "era5"}], "pencere": "tarihsel"})
    assert r.status_code == 202
    did = r.json()["deney_id"]
    time.sleep(0.2)
    d = c.get(f"/v1/plants/p1/kalibrasyon/deney/{did}").json()
    assert d["durum"] == "calisiyor" and d["ilerleme"]["adim"] == 1 and d["ilerleme"]["toplam"] == 2
    assert c.post("/v1/plants/p1/kalibrasyon/deney", json={"onay": True}).status_code == 409   # kiracı başına 1 çalışan iş
    assert c.get(f"/v1/plants/baska/kalibrasyon/deney/{did}").status_code == 404   # başka santral kimliğiyle görünmez
    assert c.post(f"/v1/plants/p1/kalibrasyon/deney/{did}/iptal").json()["iptal"] is True
    kapi.set()
    for _ in range(50):
        d = c.get(f"/v1/plants/p1/kalibrasyon/deney/{did}").json()
        if d["durum"] != "calisiyor":
            break
        time.sleep(0.05)
    assert d["durum"] == "iptal" and d["sonuc"]["iptal_goruldu"] is True and d["sonuc"]["rapor"] is True
    assert isler.durum("baska-kiraci", did) is None   # kiracı yalıtımı


def test_api_deney_viewer_403(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "viewer", "exp": 0}
    try:
        assert TestClient(api_main.app).post("/v1/plants/p1/kalibrasyon/deney", json={"onay": True}).status_code == 403
        assert TestClient(api_main.app).post("/v1/plants/p1/kalibrasyon/deney/x/iptal").status_code == 403
    finally:
        api_main.app.dependency_overrides.clear()


def test_cli_deney_plan_ayristirma():
    import importlib.util
    from pathlib import Path
    yol = Path(__file__).resolve().parent.parent / "scripts" / "kalibrasyon_kos.py"
    spec = importlib.util.spec_from_file_location("kalibrasyon_kos", yol)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    planlar = [m.meteo_plan_ayristir(x) if x.strip() not in ("otomatik", "") else {} for x in "otomatik;temp=era5; ghi=cams,wind=nasa_power".split(";")]
    assert planlar == [{}, {"temp": "era5"}, {"ghi": "cams", "wind": "nasa_power"}]
