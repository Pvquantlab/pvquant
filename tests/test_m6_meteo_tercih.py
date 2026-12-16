"""M6 (16.12.2026) Adaptif Meteoroloji — kalıcı müşteri tercihi: okuma/yazma doğrulaması, aylık kalibrasyonun tercihi kullanması, API."""
from __future__ import annotations

import pytest

from pvquant.services import calib_service as cs


def _plant(tercih=None):
    return {"id": "p1", "tenant_id": "t", "lat": 37.7, "lon": 33.5, "capacity_kwp": 1000.0, "params_json": ({"meteo_tercih": tercih} if tercih is not None else {})}


def test_tercih_oku_dogrular_ve_bozuk_kaydi_otomatik_sayar():
    assert cs.meteo_tercihi_oku(_plant()) is None and cs.meteo_tercihi_oku(None) is None
    t = cs.meteo_tercihi_oku(_plant({"plan": {"ghi": "otomatik", "temp": "era5", "wind": "era5"}, "pencere": "tarihsel", "guncelleme": "x", "guncelleyen": "u"}))
    assert t == {"plan": {"ghi": "otomatik", "temp": "era5", "wind": "era5"}, "pencere": "tarihsel", "guncelleme": "x", "guncelleyen": "u"}
    assert cs.meteo_tercihi_oku(_plant({"plan": {"ghi": "yok_boyle"}, "pencere": "otomatik"})) is None        # bilinmeyen kaynak → otomatik
    assert cs.meteo_tercihi_oku(_plant({"plan": None, "pencere": "yanlis"})) is None                            # pencere geçersiz → otomatik
    assert cs.meteo_tercihi_oku(_plant({"plan": {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}, "pencere": "operasyonel"}))["plan"] is None


def test_tercih_yaz_otomatik_siler_elle_kaydeder(monkeypatch):
    from pvquant.services import plant_service
    yazilan = {}
    monkeypatch.setattr(plant_service, "params_birlestir", lambda t, p, **k: yazilan.update(k) or k)
    r = cs.meteo_tercihi_yaz("t", "p1", None, "otomatik", aktor_id="u")
    assert yazilan == {"meteo_tercih": None} and r["plan"] is None                                            # otomatiğe dön = kayıt silinir
    r = cs.meteo_tercihi_yaz("t", "p1", {"ghi": "otomatik", "temp": "era5", "wind": "otomatik"}, "tarihsel", aktor_id="u")
    k = yazilan["meteo_tercih"]
    assert k["plan"] == {"ghi": "otomatik", "temp": "era5", "wind": "otomatik"} and k["pencere"] == "tarihsel" and k["guncelleyen"] == "u" and k["guncelleme"]
    with pytest.raises(ValueError):
        cs.meteo_tercihi_yaz("t", "p1", {"ghi": "bilinmeyen"}, "otomatik")
    with pytest.raises(ValueError):
        cs.meteo_tercihi_yaz("t", "p1", None, "yanlis")


def test_tercihli_kalibre_et_tercihi_gecirir_cekirdek_imzasi_ayni(monkeypatch):
    cagri = {}
    monkeypatch.setattr(cs, "kalibre_et", lambda t, p, hibrit=False, **kw: cagri.update({"hibrit": hibrit, **kw}) or {"mode": "B"})
    r = cs.tercihli_kalibre_et("t", _plant({"plan": {"ghi": "otomatik", "temp": "era5", "wind": "era5"}, "pencere": "tarihsel"}), hibrit=True)
    assert cagri == {"hibrit": True, "pencere": "tarihsel", "meteo_plan": {"ghi": "otomatik", "temp": "era5", "wind": "era5"}}
    assert r["meteo_tercih_kaynagi"] == "kayitli" and r["meteo_tercih"]["pencere"] == "tarihsel"
    r2 = cs.tercihli_kalibre_et("t", _plant(), hibrit=True)
    assert cagri["pencere"] == "otomatik" and cagri["meteo_plan"] is None and r2["meteo_tercih_kaynagi"] == "otomatik"   # tercih yoksa birebir eski davranış


def test_aylik_kalibrasyon_tercihli_yolu_kullanir():
    import inspect

    import apps.worker.main as w
    kaynak = inspect.getsource(w.aylik_kalibrasyon)
    assert "tercihli_kalibre_et(" in kaynak and "calib_service.kalibre_et(" not in kaynak


# --- API (TestClient; DB'siz) ---------------------------------------------------------------------------------------
@pytest.fixture
def istemci(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    monkeypatch.setattr(api_main.plant_service, "getir",
                        lambda t, p: _plant({"plan": {"ghi": "otomatik", "temp": "era5", "wind": "otomatik"}, "pencere": "operasyonel", "guncelleme": "2026-12-16T10:00:00+00:00", "guncelleyen": "u"}) if p == "p1" else None)
    yield TestClient(api_main.app), api_main
    api_main.app.dependency_overrides.clear()


def test_api_tercih_oku_yaz_kapilar(istemci, monkeypatch):
    c, api_main = istemci
    g = c.get("/v1/plants/p1/meteo/tercih")
    assert g.status_code == 200 and g.json()["plan"]["temp"] == "era5" and g.json()["pencere"] == "operasyonel"
    assert c.get("/v1/plants/yok/meteo/tercih").status_code == 404
    assert c.put("/v1/plants/p1/meteo/tercih", json={"onay": False}).status_code == 400
    assert c.put("/v1/plants/p1/meteo/tercih", json={"onay": True, "plan": {"ghi": "bilinmeyen"}}).status_code == 422
    assert c.put("/v1/plants/p1/meteo/tercih", json={"onay": True, "pencere": "yok"}).status_code == 422
    yazilan = {}
    monkeypatch.setattr(cs, "meteo_tercihi_yaz", lambda t, p, plan, pencere, aktor_id=None: yazilan.update({"plan": plan, "pencere": pencere, "aktor": aktor_id}) or {"plan": plan, "pencere": pencere, "guncelleme": "z", "guncelleyen": aktor_id})
    denetim = []
    monkeypatch.setattr(api_main._denetim, "kaydet", lambda *a, **k: denetim.append(k))
    r = c.put("/v1/plants/p1/meteo/tercih", json={"onay": True, "plan": {"ghi": "otomatik", "temp": "era5", "wind": "era5"}, "pencere": "tarihsel"})
    assert r.status_code == 200 and yazilan == {"plan": {"ghi": "otomatik", "temp": "era5", "wind": "era5"}, "pencere": "tarihsel", "aktor": "u"}
    assert denetim and denetim[0]["ayrinti"]["onceki"]["pencere"] == "operasyonel" and denetim[0]["ayrinti"]["yeni"]["pencere"] == "tarihsel"
    r = c.put("/v1/plants/p1/meteo/tercih", json={"onay": True})                                       # otomatiğe dön
    assert r.status_code == 200 and yazilan["plan"] is None and yazilan["pencere"] == "otomatik"


def test_api_tercih_viewer_403():
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "viewer", "exp": 0}
    try:
        assert TestClient(api_main.app).put("/v1/plants/p1/meteo/tercih", json={"onay": True}).status_code == 403
    finally:
        api_main.app.dependency_overrides.clear()
