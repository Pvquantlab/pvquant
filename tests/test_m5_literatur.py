"""10.12.2026 M5 — literatür danışma katmanı: atlas yükleme/şema/değişmezler (21 hücre, 7 plan, 2/8/11), karar kuralları (LOW/INSUFFICIENT →
otomatik; MEDIUM → koşullu era5 yalnız Ege t2m/ws10; kullanılamayan kaynak → otomatik + sebep; bilinmeyen bölge; bozuk atlas → kapalı),
API ucu (kiracı yalıtımı, izleyici okur, yazma yok), M4/Plan/KAYIT değişmezliği. DB ve ağ yok."""
from __future__ import annotations

import json
from collections import Counter

import pytest

from pvquant.io import meteo_motoru as mm
from pvquant.services import atlas_service as a
from pvquant.services import kanit_service as ks

EGE, ANKARA, PARIS = {"lat": 38.42, "lon": 27.14}, {"lat": 39.93, "lon": 32.85}, {"lat": 48.85, "lon": 2.35}
BOLGE_KOORD = {"Marmara": (40.9, 29.0), "Ege": (38.42, 27.14), "Akdeniz": (36.9, 30.7), "İç Anadolu": (39.93, 32.85), "Karadeniz": (41.0, 39.7),
               "Doğu Anadolu": (39.9, 41.3), "Güneydoğu Anadolu": (37.9, 40.2)}
HEPSI_ACIK = {k: True for k in mm.KAYIT}


@pytest.fixture(autouse=True)
def _temiz():
    a.yukle.cache_clear()
    yield
    a.yukle.cache_clear()


def test_atlas_yuklenir_sema_ve_degismezler():
    y = a.yukle()
    assert "veri" in y and y["surum"] == "1.0.1" and len(y["sha256"]) == 64 and a.durum()["yuklendi"] is True
    d = y["veri"]
    assert len(d["degerlendirmeler"]) == 21 and len(d["kaynak_planlari"]) == 7
    assert Counter(e["guven"] for e in d["degerlendirmeler"]) == {"INSUFFICIENT": 11, "LOW": 8, "MEDIUM": 2}
    assert {e["kimlik"] for e in d["degerlendirmeler"] if e["guven"] == "MEDIUM"} == {"ege.t2m", "ege.ws10"}
    assert all(e["otomatik_plan_degisti"] is False for e in d["degerlendirmeler"]) and d["danisma"]["otomatik_plan_degistirmez"] is True
    assert {PARAMETRE: tuple(v) for PARAMETRE, v in d["otomatik_zincir"].items()} == {"ghi": mm.OTOMATIK_SIRA["ghi"], "t2m": mm.OTOMATIK_SIRA["temp"], "ws10": mm.OTOMATIK_SIRA["wind"]}
    # paket sağlama toplamları dosya ile birebir (izlenebilirlik)
    from importlib import resources
    sums = dict(reversed(satir.split()) for satir in (resources.files("pvquant.veri.meteo_atlas") / "SHA256SUMS").read_text().splitlines() if satir.strip())
    assert sums[a.VERI_DOSYASI] == y["sha256"] and sums[a.SEMA_DOSYASI] == y["sema_sha256"]


def test_yedi_bolge_planlari_ve_k1():
    for bolge, (lat, lon) in BOLGE_KOORD.items():
        r = a.oneri({"lat": lat, "lon": lon}, HEPSI_ACIK)
        assert r["bolge"] == bolge and r["yuklendi"] and r["katman"] == "literatur" and r["otomatik_plan_degisti"] is False and r["atlas_surum"] == "1.0.1"
        beklenen = {"ghi": "otomatik", "temp": "era5", "wind": "era5"} if bolge == "Ege" else {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}
        assert r["kaynak_plani"] == beklenen, bolge
        for b, x in r["bilesenler"].items():
            assert x["kanit_kaynagi"] == "literatur" and x["bilesen"] == b and x["guven"] in ("LOW", "INSUFFICIENT", "MEDIUM")
            if x["guven"] in ("LOW", "INSUFFICIENT"):
                assert x["onerilen"] == "otomatik" and ("otomatik seçim önerilir" in x["sebep"])
                assert x["sebep"].startswith("Kanıt yetersiz" if x["guven"] == "INSUFFICIENT" else "Düşük kanıt düzeyi")
    ege = a.oneri(EGE, HEPSI_ACIK)["bilesenler"]
    assert ege["temp"]["onerilen"] == "era5" and ege["temp"]["guven_etiketi"] == "Orta" and ege["temp"]["n_bagimsiz_kanit"] == 2 and ege["temp"]["oneri_turu"] == "en_iyi_dogrulanmis"
    assert ege["wind"]["onerilen"] == "era5" and ege["wind"]["n_bagimsiz_kanit"] == 1 and ege["wind"]["oneri_turu"] == "karsilastirmali" and "üstünlük kanıtı değildir" in ege["wind"]["sebep"]
    assert ege["ghi"]["onerilen"] == "otomatik" and ege["ghi"]["guven"] == "LOW"
    assert ege["wind"]["atiflar"][0]["kanit_id"] == "tulgerkara2024" and ege["wind"]["atiflar"][0]["doi"] and ege["wind"]["kullanilabilir"] is True
    assert ege["temp"]["onerilen_ad"] == mm.KAYIT["era5"].ad and ege["temp"]["sinanan_urun_surumleri"] and ege["temp"]["onerilen_urun_surum"]
    assert "üstünlük garantisi vermez" in a.oneri(EGE)["aciklama"]


def test_kullanilamayan_kaynak_ve_yetenek():
    r = a.oneri(EGE, {**HEPSI_ACIK, "era5": False})
    assert r["kaynak_plani"] == {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}
    assert "kullanılamıyor" in r["bilesenler"]["temp"]["sebep"] and r["bilesenler"]["temp"]["kaynak_eksik"] == "era5" and r["bilesenler"]["temp"]["guven"] == "MEDIUM"
    # kullanılabilirlik bilinmiyorsa (None) öneri verilir, kullanilabilir None
    assert a.oneri(EGE)["bilesenler"]["temp"]["onerilen"] == "era5" and a.oneri(EGE)["bilesenler"]["temp"]["kullanilabilir"] is None


def test_bilinmeyen_bolge_ve_bozuk_atlas(monkeypatch):
    r = a.oneri(PARIS, HEPSI_ACIK)
    assert r["bolge"] is None and r["kaynak_plani"] == {b: "otomatik" for b in mm.BILESENLER} and "Bölge belirlenemedi" in r["hata"] and r["yuklendi"] is True
    a.yukle.cache_clear()
    monkeypatch.setattr(a, "_oku", lambda ad: b'{"surum": "1.0.1"}' if "sema" not in ad else b'{"type": "object"}')
    r = a.oneri(EGE, HEPSI_ACIK)
    assert r["yuklendi"] is False and r["kaynak_plani"] == {b: "otomatik" for b in mm.BILESENLER} and "doğrulanamadı" in r["hata"]
    assert a.durum()["yuklendi"] is False and a.durum()["hata"]
    a.yukle.cache_clear()
    # K-1 değişmezi: INSUFFICIENT hücreye plan 'era5' verilirse katman kapanır (fail-closed)
    from importlib import resources
    ham = json.loads((resources.files("pvquant.veri.meteo_atlas") / a.VERI_DOSYASI).read_bytes())
    sema = (resources.files("pvquant.veri.meteo_atlas") / a.SEMA_DOSYASI).read_bytes()
    for p in ham["kaynak_planlari"]:
        if p["bolge"] == "marmara":
            p["ghi"] = "era5"
    monkeypatch.setattr(a, "_oku", lambda ad: json.dumps(ham).encode() if "sema" not in ad else sema)
    assert a.oneri(ANKARA, HEPSI_ACIK)["yuklendi"] is False


def test_m4_ve_plan_degismezligi():
    """M5 M4'e dokunmaz: aynı bölge çözücüsü, ESIK/KIRACILAR_ARASI aynı, Plan varsayılanı otomatik, KAYIT 6 kaynak."""
    assert ks.bolge_bul(38.42, 27.14) == "Ege" and ks.KIRACILAR_ARASI is False and set(ks.ESIK) >= {"asgari_santral", "asgari_deney", "asgari_fark_pt"}
    assert mm.Plan().otomatik_mi and set(mm.KAYIT) == {"nwp_arsiv", "cams", "pvgis", "nasa_power", "era5", "era5_land"}
    assert mm.OTOMATIK_SIRA == {"ghi": ("nwp_arsiv", "cams", "pvgis", "nasa_power"), "temp": ("nwp_arsiv", "era5", "nasa_power"), "wind": ("nwp_arsiv", "era5", "nasa_power")}
    r = a.oneri(EGE, HEPSI_ACIK)
    assert "adaylar" not in r and "n_deney" not in r   # M4 alanları literatür yanıtında yok (ayrı kanıt kaynağı)


# --- API ----------------------------------------------------------------------------------------------------------------
@pytest.fixture
def istemci(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "email": "u@x", "tenant_id": "t", "role": "viewer", "exp": 0}
    santraller = {"ege1": {"id": "ege1", "tenant_id": "t", "lat": 38.42, "lon": 27.14, "capacity_kwp": 1000.0, "name": "x"},
                  "ank1": {"id": "ank1", "tenant_id": "t", "lat": 39.93, "lon": 32.85, "capacity_kwp": 1000.0, "name": "y"}}
    monkeypatch.setattr(api_main.plant_service, "getir", lambda t, p: santraller.get(p) if t == "t" else None)
    yield TestClient(api_main.app), api_main
    api_main.app.dependency_overrides.clear()


def test_api_literatur_ucu(istemci, monkeypatch):
    c, api_main = istemci
    cagri = {"n": 0}
    orijinal = api_main._meteo_kaynaklari_yaniti
    monkeypatch.setattr(api_main, "_meteo_kaynaklari_yaniti", lambda: cagri.__setitem__("n", cagri["n"] + 1) or orijinal())
    r = c.get("/v1/plants/ege1/meteo/literatur")
    assert r.status_code == 200
    d = r.json()
    assert d["katman"] == "literatur" and d["otomatik_plan_degisti"] is False and d["bolge"] == "Ege" and d["atlas_surum"] == "1.0.1"
    assert set(d["bilesenler"]) == {"ghi", "temp", "wind"} and d["bilesenler"]["temp"]["guven"] == "MEDIUM" and cagri["n"] == 1   # kullanılabilirlik ortamdan okunur
    era5_hazir = {k["anahtar"]: k["kullanilabilir"] for k in orijinal()["kaynaklar"]}["era5"]
    t = d["bilesenler"]["temp"]
    assert (t["onerilen"], t["kullanilabilir"]) == (("era5", True) if era5_hazir else ("otomatik", None)) and (era5_hazir or t["kaynak_eksik"] == "era5")
    assert c.get("/v1/plants/ank1/meteo/literatur").json()["kaynak_plani"] == {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}
    assert c.get("/v1/plants/yok/meteo/literatur").status_code == 404      # kiracı yalıtımı / bilinmeyen santral
    # izleyici rolü OKUR (salt-okunur uç); yazma ucu yok: POST 405
    assert c.post("/v1/plants/ege1/meteo/literatur").status_code == 405
    # M4 ucu değişmedi
    monkeypatch.setattr(ks, "_kiraci_bolge_satirlari_oku", lambda t, b: [])
    o = c.get("/v1/plants/ege1/meteo/oneri").json()
    assert o["durum"] == "kanit_yetersiz" and o["bolge"] == "Ege" and "katman" not in o
