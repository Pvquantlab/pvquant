"""M4 (09.12.2026): kanıt tabanı — bölge/mevsim sınıflama, satır hazırlama (onay/rıza/izlenebilirlik), tekilleştirme, öneri eşikleri; DB'siz."""
from __future__ import annotations

import pytest

from pvquant.services import kanit_service as ks


def _rapor(planlar_metrik):
    """planlar_metrik: [(plan, dogrulama_wmape, n, kapsama_temp)]"""
    return {"rapor": True, "pencere": {"sinif": "tarihsel"}, "dilimler": {"egitim": {"bas": "2025-01-01T00:00:00+00:00", "bit": "2025-06-27T00:00:00+00:00", "saat": 4200},
            "dogrulama": {"bas": "2025-06-27T00:00:00+00:00", "bit": "2025-08-24T00:00:00+00:00", "saat": 1400}, "holdout": {"bas": "2025-08-24T00:00:00+00:00", "bit": "2025-10-22T00:00:00+00:00", "saat": 1400}},
            "planlar": [{"plan": p, "uygulandi": True, "neden": None, "kaynaklar": {"ghi": "cams", "temp": p.get("temp", "otomatik") if p.get("temp", "otomatik") != "otomatik" else "era5", "wind": "era5"},
                         "kapsama": {"ghi": 1.0, "temp": kap, "wind": kap}, "dogrulama": {"n": n, "wmape_pct": w, "mae_kw": 1, "rmse_kw": 2, "mbe_kw": 0},
                         "holdout": {"n": n, "wmape_pct": w + 1, "mae_kw": 1, "rmse_kw": 2, "mbe_kw": 0}, "kabul": {"gecti": True, "sebep": "kapı geçti"}, "egitim_saat": 2000, "sure_sn": 5}
                        for p, w, n, kap in planlar_metrik] + [{"plan": {"ghi": "otomatik", "temp": "pvgis", "wind": "otomatik"}, "uygulandi": False, "neden": "dönem dışı"}]}


def test_bolge_ve_mevsim():
    assert ks.bolge_bul(37.77, 33.57) == "İç Anadolu" and ks.bolge_bul(41.0, 28.97) == "Marmara" and ks.bolge_bul(38.42, 27.14) == "Ege"
    assert ks.bolge_bul(36.9, 30.7) == "Akdeniz" and ks.bolge_bul(41.0, 39.72) == "Karadeniz" and ks.bolge_bul(38.5, 43.4) == "Doğu Anadolu" and ks.bolge_bul(37.16, 38.79) == "Güneydoğu Anadolu"
    assert ks.bolge_bul(48.0, 2.0) is None and ks.bolge_bul(None, 30.0) is None
    assert ks.mevsim_bul("2025-06-27T00:00:00+00:00", "2025-08-24T00:00:00+00:00") == "yaz" and ks.mevsim_bul("2025-12-01", "2026-02-20") == "kış"


def test_satirlar_hazirla_izlenebilir_ve_duplike_anahtari():
    plant = {"id": "p1", "lat": 37.77, "lon": 33.57, "params_json": {"il": "Konya", "rakim_m": 1000}}
    r = _rapor([({"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}, 10.0, 300, 1.0), ({"ghi": "otomatik", "temp": "nasa_power", "wind": "otomatik"}, 9.0, 300, 1.0)])
    s = ks.satirlar_hazirla("t", plant, r, deney_id="d1", onay_veren="u@x", anonim_paylasim=True, yazilim_surumu="g1")
    assert len(s) == 2   # uygulanmayan plan yazılmaz
    assert s[0]["bolge"] == "İç Anadolu" and s[0]["il"] == "Konya" and s[0]["rakim_m"] == 1000 and s[0]["mevsim"] == "yaz" and s[0]["anonim_paylasim"] is True
    assert s[0]["onay_veren"] == "u@x" and s[0]["deney_id"] == "d1" and s[0]["n_dogrulama"] == 300 and s[0]["rapor_sha256"] != s[1]["rapor_sha256"]
    assert ks.satirlar_hazirla("t", plant, r, deney_id="d1", onay_veren="u@x", anonim_paylasim=False, yazilim_surumu="g1")[0]["rapor_sha256"] == s[0]["rapor_sha256"]   # aynı rapor → aynı özet (duplike)
    assert ks.satirlar_hazirla("t", plant, {"hata": "yetersiz"}, deney_id="d", onay_veren="u", anonim_paylasim=True, yazilim_surumu="g") == []


def _satir(santral, deney, temp, wmape, n=300, kap=1.0, created="2025-09-01", dbas="2025-06-27T00:00:00+00:00", dbit="2025-08-24T00:00:00+00:00",
           holdout=None, kabul=True):
    """17.12 (holdout kapısı): holdout verilmezse doğrulama ile aynı fark korunmuş sayılır (wmape+5); kabul=False → Mod B kapısından geçmemiş plan."""
    return {"santral_h": santral, "deney_id": deney, "created_at": created, "mevsim": "yaz", "dogrulama_bas": dbas, "dogrulama_bit": dbit,
            "plan": {"ghi": "otomatik", "temp": temp, "wind": "otomatik"}, "kaynaklar": {"ghi": "cams", "temp": temp if temp != "otomatik" else "era5", "wind": "era5"},
            "kapsama": {"ghi": 1.0, "temp": kap, "wind": kap}, "dogrulama": {"n": n, "wmape_pct": wmape}, "n_dogrulama": n,
            "holdout": ({"n": n, "wmape_pct": wmape + 5.0} if holdout is None else holdout), "kabul": {"gecti": kabul, "sebep": None}}


def test_oneri_kanit_yetersiz_varsayilan():
    r = ks.oneri_hesapla([])
    assert r["durum"] == "kanit_yetersiz" and r["mesaj"] == "Kanıt yetersiz — varsayılan kaynak zinciri" and r["adaylar"] == {}
    # 2 santral (eşik 3) → yetersiz, aday istatistiği yine raporlanır (sıralama yok)
    rows = [_satir("a", "d1", "otomatik", 12.0), _satir("a", "d1", "nasa_power", 10.0), _satir("b", "d2", "otomatik", 11.0), _satir("b", "d2", "nasa_power", 9.5)]
    r = ks.oneri_hesapla(rows)
    assert r["durum"] == "kanit_yetersiz" and r["adaylar"]["nasa_power"]["n_santral"] == 2 and r["adaylar"]["nasa_power"]["yeterli"] is False


def test_oneri_tekrar_deneyler_sismez_ve_esikler():
    # aynı santralın 5 tekrar deneyi → yalnız EN YENİ sayılır → 1 santral → yetersiz
    rows = []
    for i in range(5):
        rows += [_satir("a", f"d{i}", "otomatik", 12.0, created=f"2025-09-0{i+1}"), _satir("a", f"d{i}", "nasa_power", 9.0, created=f"2025-09-0{i+1}")]
    r = ks.oneri_hesapla(rows)
    assert r["n_santral"] == 1 and r["adaylar"]["nasa_power"]["n_deney"] == 1 and r["durum"] == "kanit_yetersiz"
    # 3 farklı santral, tutarlı ≥1 pt iyileşme → öneri (gözlem dili, üstünlük yok)
    rows = []
    for s, (wo, wa) in zip("abc", [(12.0, 10.5), (11.0, 9.8), (13.0, 11.0)], strict=True):
        rows += [_satir(s, "d" + s, "otomatik", wo), _satir(s, "d" + s, "nasa_power", wa)]
    r = ks.oneri_hesapla(rows)
    assert r["durum"] == "oneri" and r["aday"] == "nasa_power" and r["adaylar"]["nasa_power"]["n_santral"] == 3 and "üstünlük iddiası değildir" in r["mesaj"]
    # küçük fark (<1 pt) → yetersiz
    rows2 = [x for x in rows]
    for x in rows2:
        if x["plan"]["temp"] == "nasa_power":
            x["dogrulama"] = {"n": 300, "wmape_pct": x["dogrulama"]["wmape_pct"] + 1.2}
    assert ks.oneri_hesapla(rows2)["durum"] == "kanit_yetersiz"
    # tutarsız işaret (1/3 kötü) → tutarlılık 0,67 < 0,75 → yetersiz
    rows3 = []
    for s, (wo, wa) in zip("abc", [(12.0, 9.0), (11.0, 8.0), (13.0, 15.0)], strict=True):
        rows3 += [_satir(s, "d" + s, "otomatik", wo), _satir(s, "d" + s, "nasa_power", wa)]
    assert ks.oneri_hesapla(rows3)["durum"] == "kanit_yetersiz"
    # kapsama < 0,9 ya da n < 72 olan çiftler sayılmaz
    rows4 = [_satir(s, "d" + s, "otomatik", 12.0) for s in "abc"] + [_satir(s, "d" + s, "nasa_power", 9.0, kap=0.5) for s in "abc"]
    assert ks.oneri_hesapla(rows4)["adaylar"] == {}
    rows5 = [_satir(s, "d" + s, "otomatik", 12.0, n=50) for s in "abc"] + [_satir(s, "d" + s, "nasa_power", 9.0, n=50) for s in "abc"]
    assert ks.oneri_hesapla(rows5)["adaylar"] == {}


def test_oneri_pencere_karsilastirilabilirligi_ve_esik_belgesi():
    rows = []
    for s, (wo, wa) in zip("abc", [(12.0, 10.0), (11.0, 9.0), (13.0, 11.0)], strict=True):
        rows += [_satir(s, "d" + s, "otomatik", wo), _satir(s, "d" + s, "nasa_power", wa)]
    rows[0]["dogrulama_bas"], rows[0]["dogrulama_bit"] = "2024-01-01T00:00:00+00:00", "2025-01-01T00:00:00+00:00"   # 366 gün ↔ 58 gün → karşılaştırılamaz
    r = ks.oneri_hesapla(rows)
    assert r["durum"] == "kanit_yetersiz" and "karşılaştırılabilir" in r["not"]
    assert ks.ESIK["asgari_santral"] == 3 and ks.ESIK["asgari_fark_pt"] == 1.0 and ks.ESIK["asgari_tutarlilik"] == 0.75 and ks.ESIK["asgari_kapsama"] == 0.9
    with pytest.raises(KeyError):
        _ = ks.ESIK["yok"]


# --- API (TestClient; DB'siz) ---------------------------------------------------------------------------------------
@pytest.fixture
def istemci(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    from pvquant.services import deney_isleri
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "email": "u@x", "tenant_id": "t", "role": "editor", "exp": 0}
    monkeypatch.setattr(api_main.plant_service, "getir", lambda t, p: {"id": p, "tenant_id": t, "lat": 37.77, "lon": 33.57, "capacity_kwp": 1000.0, "name": "x"} if p == "p1" else None)
    deney_isleri._isler.clear()
    yield TestClient(api_main.app), deney_isleri
    api_main.app.dependency_overrides.clear()
    deney_isleri._isler.clear()


def test_api_kanit_kapilari_ve_kayit(istemci, monkeypatch):
    c, isler = istemci
    gelen = {}
    monkeypatch.setattr(ks, "kayit_ekle", lambda t, plant, rapor, **k: gelen.update(t=t, plant=plant["id"], deney=k["deney_id"], riza=k["anonim_paylasim"], onay=k["onay_veren"]) or {"eklenen": 2, "atlanan_duplike": 0, "bolge": "İç Anadolu", "deney_id": k["deney_id"]})
    assert c.post("/v1/plants/p1/kalibrasyon/deney/x/kanit", json={"onay": False}).status_code == 400
    assert c.post("/v1/plants/p1/kalibrasyon/deney/x/kanit", json={"onay": True}).status_code == 404   # iş yok
    rapor = _rapor([({"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}, 10.0, 300, 1.0)])
    isler._isler["d1"] = {"deney_id": "d1", "tenant_id": "t", "plant_id": "p1", "durum": "calisiyor", "ilerleme": {}, "sonuc": None, "hata": None, "iptal": False, "baslangic": 0, "bitis": None}
    assert c.post("/v1/plants/p1/kalibrasyon/deney/d1/kanit", json={"onay": True}).status_code == 409   # bitmemiş
    isler._isler["d1"].update(durum="bitti", sonuc=rapor, bitis=1)
    r = c.post("/v1/plants/p1/kalibrasyon/deney/d1/kanit", json={"onay": True, "anonim_paylasim": True})
    assert r.status_code == 201 and r.json()["eklenen"] == 2 and gelen == {"t": "t", "plant": "p1", "deney": "d1", "riza": True, "onay": "u@x"}
    isler._isler["d1"]["tenant_id"] = "baska"
    assert c.post("/v1/plants/p1/kalibrasyon/deney/d1/kanit", json={"onay": True}).status_code == 404   # kiracı yalıtımı


def test_api_oneri_ve_kanit_listesi(istemci, monkeypatch):
    c, _ = istemci
    gelen = {}
    monkeypatch.setattr(ks, "_kiraci_bolge_satirlari_oku", lambda t, b: gelen.update(t=t, b=b) or [])
    monkeypatch.setattr(ks, "_bolge_satirlari_oku", lambda b: (_ for _ in ()).throw(AssertionError("kiracılar arası okuma KAPALI olmalı")))
    r = c.get("/v1/plants/p1/meteo/oneri").json()
    assert r["durum"] == "kanit_yetersiz" and r["mesaj"] == "Kanıt yetersiz — varsayılan kaynak zinciri" and r["bolge"] == "İç Anadolu" and "yaklaşık" in r["bolge_notu"]
    assert gelen == {"t": "t", "b": "İç Anadolu"} and ks.KIRACILAR_ARASI is False and "kapalı" in r["kapsam"]
    assert c.get("/v1/plants/p1/meteo/oneri?bilesen=nem").status_code == 422
    monkeypatch.setattr(ks, "kendi_kanitlari", lambda t, p: [{"id": "k1", "deney_id": "d1"}])
    assert c.get("/v1/plants/p1/meteo/kanit").json() == {"kanitlar": [{"id": "k1", "deney_id": "d1"}]}
    assert c.get("/v1/plants/yok/meteo/oneri").status_code == 404


def test_api_viewer_kanit_403(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "viewer", "exp": 0}
    try:
        assert TestClient(api_main.app).post("/v1/plants/p1/kalibrasyon/deney/d/kanit", json={"onay": True}).status_code == 403
    finally:
        api_main.app.dependency_overrides.clear()
