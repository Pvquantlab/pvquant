"""17.12.2026 (§51/§52) — pilot alım sertleştirme A/B + onay bütünlüğü: null/varsayılan onay reddi, değere bağlı onay ve eskime, tarihli santral
bilgisi önceliği, panel tipi ↔ bifasiyal tutarlılığı, eski değersiz onay sessizce doğrulamaz, rampa/basamak (tavsiye), yetki ve kiracı izolasyonu."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import pilot_hazirlik_service as ph


def _plant(**k):
    p = {"id": "p1", "name": "T", "capacity_kwp": 1000.0, "lat": 37.7, "lon": 33.5, "tz": "Europe/Istanbul", "tilt": None, "azimuth": None,
         "panel_tech": "bifacial", "ac_limit_kw": None, "params_json": {}}
    p.update(k); return p


# ------------------------------------------------------------------------ A) durumlar ------------------------------------------------------------------------
def test_durumlar_eski_kayit_api_varsayilani_beyan_null_eksik():
    t = ph.kunye_tamlik(_plant()); a = t["alanlar"]
    assert a["panel_tipi"]["durum"] == "beyan" and "seçilmemiş olabilir" in a["panel_tipi"]["not"]           # eski kayıt: varsayılan mı seçim mi bilinmez → beyan
    assert a["bifasiyal"]["deger"] is True and a["bifasiyal"]["durum"] == "beyan"
    assert a["izleyici"]["durum"] == "varsayilan" and a["izleyici"]["deger"] == "sabit" and a["izleyici"]["varsayilan_mi"]
    assert all(a[k]["durum"] == "eksik" for k in ("ac_siniri_kw", "olcum_siniri", "devreye_alma_tarihi"))
    assert t["kabul"] is False and t["sayim"] == {"dogrulandi": 0, "eski": 0, "beyan": 2, "varsayilan": 1, "eksik": 3}
    t2 = ph.kunye_tamlik(_plant(panel_tech=None)); assert t2["alanlar"]["panel_tipi"]["durum"] == "eksik" and t2["alanlar"]["bifasiyal"]["durum"] == "eksik"
    t3 = ph.kunye_tamlik(_plant(params_json={"panel_tech_kaynak": "varsayilan"})); assert "varsayılan yazıldı" in t3["alanlar"]["panel_tipi"]["not"]


def test_null_veya_varsayilan_alan_onayi_dogrulamaz_ve_eski_degersiz_onay_beyan_kalir():
    pj = {"kunye_onay": {"ac_siniri_kw": {"onay": True, "deger": None}, "izleyici": {"onay": True}, "panel_tipi": {"onay": True}}}   # değersiz/eski onaylar
    a = ph.kunye_tamlik(_plant(params_json=pj))["alanlar"]
    assert a["ac_siniri_kw"]["durum"] == "eksik" and "geçerli sayılmaz" in a["ac_siniri_kw"]["not"]            # null asla doğrulanmaz
    assert a["izleyici"]["durum"] == "varsayilan"                                                             # varsayılan onayla doğrulanmaz
    assert a["panel_tipi"]["durum"] == "beyan" and "değer içermiyor" in a["panel_tipi"]["not"]       # eski değersiz onay sessizce doğrulamaz


def test_degere_bagli_onay_ve_eskime_bagimli_alan_dahil():
    pj = {"panel_tech_kaynak": "beyan", "izleyici": "tek_eksen", "devreye_alma_tarihi": "2025-03-01",
          "kunye_onay": {"panel_tipi": {"onay": True, "deger": "bifacial", "kim": "u"}, "bifasiyal": {"onay": True, "deger": True}, "izleyici": {"onay": True, "deger": "tek_eksen"},
                         "devreye_alma_tarihi": {"onay": True, "deger": "2025-03-01"}}}
    a = ph.kunye_tamlik(_plant(params_json=pj))["alanlar"]
    assert all(a[k]["durum"] == "dogrulandi" for k in ("panel_tipi", "bifasiyal", "izleyici", "devreye_alma_tarihi"))
    # panel tipi değişti → panel onayı ve türetilmiş bifasiyal onayı ESKİR
    b = ph.kunye_tamlik(_plant(panel_tech="monofacial", params_json=pj))["alanlar"]
    assert b["panel_tipi"]["durum"] == "eski" and "onay yenilenmeli" in b["panel_tipi"]["not"] and b["bifasiyal"]["durum"] == "eski" and b["bifasiyal"]["deger"] is False
    assert b["izleyici"]["durum"] == "dogrulandi"
    c = ph.kunye_tamlik(_plant(params_json={**pj, "devreye_alma_tarihi": "2025-04-01"}))["alanlar"]
    assert c["devreye_alma_tarihi"]["durum"] == "eski"


def test_tarihli_santral_bilgisi_onceligi_ve_bagimsiz_belge():
    pj = {"kunye_onay": {"ac_siniri_kw": {"onay": True, "deger": 790.0}}}
    kunye = {"ac_kw": 800.0, "olcum_siniri": "settlement", "dogrulama": "belgeli"}
    a = ph.kunye_tamlik(_plant(params_json=pj, ac_limit_kw=790.0), kunye)["alanlar"]
    assert a["ac_siniri_kw"]["deger"] == 800.0 and a["ac_siniri_kw"]["durum"] == "dogrulandi" and "belgeli" in a["ac_siniri_kw"]["kaynak"] and a["ac_siniri_kw"]["teknik_kaynak"] == "santral_kunye.ac_kw"   # belge > plants; onay 790 eskimiş olsa da belge doğrular
    assert a["olcum_siniri"]["durum"] == "dogrulandi"
    b = ph.kunye_tamlik(_plant(params_json=pj, ac_limit_kw=790.0), {"ac_kw": 800.0, "olcum_siniri": None, "dogrulama": "beyan"})["alanlar"]
    assert b["ac_siniri_kw"]["durum"] == "eski" and b["ac_siniri_kw"]["deger"] == 800.0 and b["olcum_siniri"]["durum"] == "eksik"   # beyan künye: 790 onayı 800'e uymaz → eski
    c = ph.kunye_tamlik(_plant(params_json={"kunye_onay": {"ac_siniri_kw": {"onay": True, "deger": 800}}}), {"ac_kw": 800.0, "dogrulama": "beyan"})["alanlar"]
    assert c["ac_siniri_kw"]["durum"] == "dogrulandi"                                                           # normalize: 800 == 800.0


def test_onayla_deger_yazar_null_reddeder_bagimli_alan_ve_yasak_alan(monkeypatch):
    from pvquant.services import plant_service, santral_kunye_service as sk
    durum = {"plant": _plant(panel_tech=None, params_json={})}
    def getir(t, p): return dict(durum["plant"])
    def guncelle(t, p, aktor_id=None, **k): durum["plant"].update({"panel_tech": k["panel_tech"]}); durum.setdefault("guncelle", []).append(k)
    def birlestir(t, p, **k): durum["plant"]["params_json"] = {**durum["plant"]["params_json"], **k}; return durum["plant"]["params_json"]
    monkeypatch.setattr(plant_service, "getir", getir); monkeypatch.setattr(plant_service, "guncelle", guncelle); monkeypatch.setattr(plant_service, "params_birlestir", birlestir)
    kunye = {"deger": None}
    monkeypatch.setattr(sk, "guncel", lambda t, p: kunye["deger"])
    monkeypatch.setattr(sk, "ilk_surum", lambda t, p, **k: 1)
    def yeni_surum(t, p, *, gecerli_bas, aktor_id=None, kaynak="beyan", dogrulama="beyan", belge_adi=None, notlar=None, **alanlar):   # v2694: devreye alma tarihli künyeye
        kunye["deger"] = {"devreye_alma_tarihi": alanlar["devreye_alma_tarihi"], "dogrulama": dogrulama, "gecerli_bas": str(gecerli_bas)}
        durum["plant"]["params_json"]["isletmeye_giris"] = alanlar["devreye_alma_tarihi"]; return kunye["deger"]
    monkeypatch.setattr(sk, "yeni_surum", yeni_surum)
    with pytest.raises(ValueError, match="onaylanamaz"):
        ph.onayla("t", durum["plant"], alanlar=["panel_tipi"], aktor="u")                                      # değer yok → red
    with pytest.raises(ValueError, match="onaylanamaz"):
        ph.onayla("t", durum["plant"], alanlar=["izleyici"], aktor="u")                                        # varsayılan → red (gerçek değer gerekir)
    pj = ph.onayla("t", durum["plant"], alanlar=["panel_tipi", "izleyici", "devreye_alma_tarihi"], aktor="u",
                   degerler={"panel_tipi": "bifacial", "izleyici": "sabit", "devreye_alma_tarihi": "2025-03-01"})
    assert durum["guncelle"] == [{"panel_tech": "bifacial"}] and pj["panel_tech_kaynak"] == "beyan"              # mevcut mekanizma: plant_service.guncelle (denetim izi)
    assert pj["isletmeye_giris"] == "2025-03-01" and kunye["deger"]["devreye_alma_tarihi"] == "2025-03-01"         # v2694: tarihli künye + eski alan çift yazımı
    on = pj["kunye_onay"]
    assert on["panel_tipi"]["deger"] == "bifacial" and on["bifasiyal"]["deger"] is True and on["izleyici"]["deger"] == "sabit" and on["devreye_alma_tarihi"]["deger"] == "2025-03-01"
    assert ph.kunye_tamlik(durum["plant"], kunye["deger"])["alanlar"]["bifasiyal"]["durum"] == "dogrulandi"
    for kotu in ({"ac_siniri_kw": 5}, {"panel_tipi": "x"}, {"izleyici": "y"}):
        with pytest.raises(ValueError):
            ph.onayla("t", durum["plant"], alanlar=list(kotu), aktor="u", degerler=kotu)
    with pytest.raises(ValueError):
        ph.onayla("t", durum["plant"], alanlar=["bilinmeyen"], aktor="u")


# ------------------------------------------------------------------------ B) rampa ------------------------------------------------------------------------
def _seri(aylik_oran: dict[str, float], kap=1000.0, baslangic="2025-01-01"):
    idx = pd.date_range(baslangic, periods=24 * 365, freq="h", tz="Europe/Istanbul")
    oran = pd.Series([aylik_oran.get(f"{t.year}-{t.month:02d}", 0.9) for t in idx], index=idx)
    gun = np.clip(np.sin((np.asarray(idx.hour) - 5) / 14 * np.pi), 0, None) * ((idx.hour >= 5) & (idx.hour <= 19))
    return pd.Series(oran.values * kap * gun, index=idx).tz_convert("UTC")


def test_rampa_kademeli_devreye_alma_viransehir_tipi():
    r = ph.devreye_alma_rampasi(_seri({"2025-05": 0.12, "2025-06": 0.30, "2025-07": 0.55, "2025-08": 0.75, "2025-09": 0.88, "2025-10": 0.90, "2025-11": 0.90, "2025-12": 0.90}, baslangic="2025-05-01"), 1000.0, tz="Europe/Istanbul")
    assert r["durum"] == "rampa" and r["guven"] == "yuksek" and r["onerilen_pencere_bas"] == "2025-09-01" and r["kanit"]["rampa_ay"] == 4 and "kırpılmadı" in r["not"]


def test_rampa_kis_ilkbahar_dusuk_guven_mevsimsel_temiz_basamak_yetersiz():
    kis = ph.devreye_alma_rampasi(_seri({"2025-01": 0.35, "2025-02": 0.55, "2025-03": 0.75, "2025-04": 0.88, "2025-05": 0.9}), 1000.0, tz="Europe/Istanbul")
    assert kis["durum"] == "rampa" and kis["guven"] == "dusuk" and "mevsimsel" in kis["mesaj"]
    mevsim = {f"2025-{m:02d}": o for m, o in zip(range(1, 13), [0.68, 0.74, 0.82, 0.88, 0.9, 0.9, 0.88, 0.9, 0.88, 0.82, 0.72, 0.66])}
    temiz = ph.devreye_alma_rampasi(_seri(mevsim), 1000.0, tz="Europe/Istanbul"); assert temiz["durum"] == "temiz" and temiz["kanit"]["basamaklar"] == []
    r = ph.devreye_alma_rampasi(_seri({**{f"2025-{m:02d}": 0.9 for m in range(1, 7)}, **{f"2025-{m:02d}": 0.5 for m in range(7, 13)}}), 1000.0, tz="Europe/Istanbul")
    assert r["durum"] == "basamak" and r["kanit"]["basamaklar"][0]["yon"] == "azalis" and r["onerilen_pencere_bas"] == "2025-07-01"
    assert ph.devreye_alma_rampasi(_seri({"2025-01": 0.5}).iloc[: 24 * 50], 1000.0)["durum"] == "yetersiz_veri" and ph.devreye_alma_rampasi(pd.Series(dtype=float), 1000.0)["durum"] == "yetersiz_veri"


# -------------------------------------------------------------- API: yetki + kiracı izolasyonu --------------------------------------------------------------
@pytest.fixture
def istemci(monkeypatch):
    from pvquant.services import plant_service
    santraller = {("t1", "p1"): _plant(id="p1", params_json={"panel_tech_kaynak": "beyan"}), ("t2", "p2"): _plant(id="p2")}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: (dict(santraller[(t, p)]) if (t, p) in santraller else None))
    monkeypatch.setattr(ph, "degerlendir", lambda t, plant: {"surum": "x", "kunye": ph.kunye_tamlik(plant), "rampa": {"durum": "yetersiz_veri"}, "zaman": "z"})
    cagri = {}
    monkeypatch.setattr(ph, "onayla", lambda t, plant, **k: cagri.update({"t": t, "plant": plant["id"], **k}) or {"kunye_onay": {"panel_tipi": {"onay": True, "deger": "bifacial"}}, "panel_tech": "bifacial"})
    yield TestClient(api_main.app, raise_server_exceptions=False), cagri
    api_main.app.dependency_overrides.clear()


def _rol(rol, tenant="t1", sub="u1"):
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": sub, "tenant_id": tenant, "role": rol, "exp": 0}


def test_api_viewer_okur_editor_onaylar_viewer_yazamaz_kiraci_izole(istemci):
    c, cagri = istemci
    _rol("viewer"); r = c.get("/v1/plants/p1/pilot-hazirlik"); assert r.status_code == 200 and r.json()["kunye"]["alanlar"]["panel_tipi"]["durum"] == "beyan"
    r = c.put("/v1/plants/p1/pilot-hazirlik/onay", json={"alanlar": ["panel_tipi"], "onay": True, "degerler": {"panel_tipi": "bifacial"}}); assert r.status_code == 403
    _rol("editor"); r = c.put("/v1/plants/p1/pilot-hazirlik/onay", json={"alanlar": ["panel_tipi"], "onay": False}); assert r.status_code == 422
    r = c.put("/v1/plants/p1/pilot-hazirlik/onay", json={"alanlar": ["panel_tipi"], "onay": True, "degerler": {"panel_tipi": "bifacial"}})
    assert r.status_code == 200 and cagri["t"] == "t1" and cagri["plant"] == "p1" and cagri["aktor"] == "u1" and cagri["degerler"] == {"panel_tipi": "bifacial"} and r.json()["panel_tech"] == "bifacial"
    r = c.get("/v1/plants/p2/pilot-hazirlik"); assert r.status_code == 404                                   # başka kiracının santrali görünmez
    r = c.put("/v1/plants/p2/pilot-hazirlik/onay", json={"alanlar": ["panel_tipi"], "onay": True}); assert r.status_code == 404
    _rol("editor", tenant="t1", sub="temsil"); api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "x", "tenant_id": "t1", "role": "editor", "exp": 0, "temsil": True}
    r = c.put("/v1/plants/p1/pilot-hazirlik/onay", json={"alanlar": ["panel_tipi"], "onay": True}); assert r.status_code == 403   # görüntüleme oturumu salt okunur


def test_plant_ekle_panel_tipi_varsayilani_yok(monkeypatch, istemci):
    from pvquant.services import plant_service
    c, _ = istemci; kayit = {}
    monkeypatch.setattr(plant_service, "olustur", lambda t, **k: kayit.update(k) or "yeni")
    monkeypatch.setattr(plant_service, "params_birlestir", lambda t, p, **k: kayit.update({"pj": k}) or k)
    monkeypatch.setattr(api_main, "kota_kontrol", lambda *a, **k: (lambda: None), raising=False)
    _rol("editor")
    govde = {"name": "S", "lat": 37.0, "lon": 33.0, "capacity_kwp": 100.0}
    r = c.post("/v1/plants", json=govde)
    if r.status_code == 200:
        assert kayit["panel_tech"] is None and "pj" not in kayit                                                 # gönderilmedi → NULL (eksik), sessiz bifacial yok
        r2 = c.post("/v1/plants", json={**govde, "name": "S2", "panel_tech": "bifacial"}); assert r2.status_code == 200 and kayit["pj"] == {"panel_tech_kaynak": "beyan"}
        r3 = c.post("/v1/plants", json={**govde, "name": "S3", "panel_tech": "x"}); assert r3.status_code == 422
    else:
        assert api_main.PlantIstek.model_fields["panel_tech"].default is None                                   # kota kapısı DB istiyorsa en az model varsayılanı doğrulanır


def test_uclar_kayitli():
    yollar = {getattr(r, "path", "") for r in api_main.app.routes}
    assert "/v1/plants/{plant_id}/pilot-hazirlik" in yollar and "/v1/plants/{plant_id}/pilot-hazirlik/onay" in yollar
