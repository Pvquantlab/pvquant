"""17.12.2026 (§51) — pilot alım sertleştirme A/B: künye tamlığı sınıflandırması, devreye alma rampası / kapasite basamağı (yalnız tavsiye),
mevsimsel sabit santral temiz, yetersiz veri, uç kaydı. DB yok."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.services import pilot_hazirlik_service as ph


def _plant(**k):
    p = {"id": "p1", "name": "T", "capacity_kwp": 1000.0, "lat": 37.7, "lon": 33.5, "tz": "Europe/Istanbul", "tilt": None, "azimuth": None,
         "panel_tech": "bifacial", "ac_limit_kw": None, "params_json": {}}
    p.update(k); return p


def test_kunye_tamlik_durumlari():
    t = ph.kunye_tamlik(_plant())
    a = t["alanlar"]
    assert a["panel_tipi"]["durum"] == "beyan" and a["bifasiyal"]["deger"] is True and a["bifasiyal"]["durum"] == "beyan"   # API varsayılanı ayırt edilemez
    assert a["izleyici"]["durum"] == "varsayilan" and a["izleyici"]["deger"] == "sabit"
    assert a["ac_siniri_kw"]["durum"] == "eksik" and a["olcum_siniri"]["durum"] == "eksik" and a["devreye_alma_tarihi"]["durum"] == "eksik"
    assert t["kabul"] is False and t["sayim"] == {"dogrulandi": 0, "beyan": 2, "varsayilan": 1, "eksik": 3} and t["kabul_satiri"].startswith("☐")


def test_kunye_tamlik_onay_ve_tarihli_kunye():
    pj = {"izleyici": "tek_eksen", "devreye_alma_tarihi": "2025-03-01", "kunye_onay": {"panel_tipi": {"onay": True}, "bifasiyal": {"onay": True}, "izleyici": {"onay": True}, "devreye_alma_tarihi": {"onay": True}}}
    kunye = {"ac_kw": 800.0, "olcum_siniri": "settlement", "dogrulama": "belgeli"}
    t = ph.kunye_tamlik(_plant(params_json=pj, ac_limit_kw=790.0), kunye)
    a = t["alanlar"]
    assert all(a[k]["durum"] == "dogrulandi" for k in ph.ALANLAR), {k: v["durum"] for k, v in a.items()}
    assert a["ac_siniri_kw"]["deger"] == 800.0 and a["ac_siniri_kw"]["kaynak"] == "santral_kunye.ac_kw"   # tarihli künye plants kolonunun önünde
    assert t["kabul"] is True and t["kabul_satiri"].startswith("☑")
    t2 = ph.kunye_tamlik(_plant(params_json=pj, ac_limit_kw=790.0), {"ac_kw": 800.0, "olcum_siniri": None, "dogrulama": "beyan"})
    assert t2["alanlar"]["ac_siniri_kw"]["durum"] == "beyan" and t2["alanlar"]["olcum_siniri"]["durum"] == "eksik"


def _seri(aylik_oran: dict[str, float], kap=1000.0, baslangic="2025-01-01"):
    """Her ay için günlük tepe = oran × kap; gündüz çan eğrisi; saatlik UTC."""
    idx = pd.date_range(baslangic, periods=24 * 365, freq="h", tz="Europe/Istanbul")
    oran = pd.Series([aylik_oran.get(f"{t.year}-{t.month:02d}", 0.9) for t in idx], index=idx)
    gun = np.clip(np.sin((np.asarray(idx.hour) - 5) / 14 * np.pi), 0, None) * ((idx.hour >= 5) & (idx.hour <= 19))
    return pd.Series(oran.values * kap * gun, index=idx).tz_convert("UTC")


def test_rampa_kademeli_devreye_alma_viransehir_tipi():
    r = ph.devreye_alma_rampasi(_seri({"2025-05": 0.12, "2025-06": 0.30, "2025-07": 0.55, "2025-08": 0.75, "2025-09": 0.88, "2025-10": 0.90, "2025-11": 0.90, "2025-12": 0.90}, baslangic="2025-05-01"), 1000.0, tz="Europe/Istanbul")
    assert r["durum"] == "rampa" and r["guven"] == "yuksek" and r["onerilen_pencere_bas"] == "2025-09-01"
    assert r["kanit"]["rampa_ay"] == 4 and r["kanit"]["kis_ilkbahar"] is False and "kırpılmadı" in r["not"]


def test_rampa_kis_ilkbahar_dusuk_guven_ve_mevsimsel_sabit_temiz():
    kis = ph.devreye_alma_rampasi(_seri({"2025-01": 0.35, "2025-02": 0.55, "2025-03": 0.75, "2025-04": 0.88, "2025-05": 0.9}), 1000.0, tz="Europe/Istanbul")
    assert kis["durum"] == "rampa" and kis["guven"] == "dusuk" and "mevsimsel" in kis["mesaj"]
    mevsim = {f"2025-{m:02d}": o for m, o in zip(range(1, 13), [0.68, 0.74, 0.82, 0.88, 0.9, 0.9, 0.88, 0.9, 0.88, 0.82, 0.72, 0.66])}
    temiz = ph.devreye_alma_rampasi(_seri(mevsim), 1000.0, tz="Europe/Istanbul")
    assert temiz["durum"] == "temiz" and temiz["guven"] == "yuksek" and temiz["kanit"]["basamaklar"] == []        # kış tepe %66–74: eşik altı → yanlış alarm yok


def test_basamak_kalici_azalis_ve_yetersiz_veri():
    r = ph.devreye_alma_rampasi(_seri({**{f"2025-{m:02d}": 0.9 for m in range(1, 7)}, **{f"2025-{m:02d}": 0.5 for m in range(7, 13)}}), 1000.0, tz="Europe/Istanbul")
    assert r["durum"] == "basamak" and r["guven"] == "orta" and r["kanit"]["basamaklar"][0]["yon"] == "azalis" and r["onerilen_pencere_bas"] == "2025-07-01"
    az = ph.devreye_alma_rampasi(_seri({"2025-01": 0.5, "2025-02": 0.9}, baslangic="2025-01-01").iloc[: 24 * 50], 1000.0)
    assert az["durum"] == "yetersiz_veri" and "<" in az["mesaj"]
    assert ph.devreye_alma_rampasi(pd.Series(dtype=float), 1000.0)["durum"] == "yetersiz_veri" and ph.devreye_alma_rampasi(_seri({}), 0)["durum"] == "yetersiz_veri"


def test_onayla_alan_ve_deger_dogrulamasi(monkeypatch):
    from pvquant.services import plant_service
    yazilan = {}
    monkeypatch.setattr(plant_service, "params_birlestir", lambda t, p, **k: yazilan.update(k) or k)
    ph.onayla("t", _plant(), alanlar=["izleyici", "devreye_alma_tarihi"], aktor="u", degerler={"devreye_alma_tarihi": "2025-03-01", "izleyici": "tek_eksen"})
    assert yazilan["devreye_alma_tarihi"] == "2025-03-01" and yazilan["izleyici"] == "tek_eksen" and set(yazilan["kunye_onay"]) == {"izleyici", "devreye_alma_tarihi"}
    with pytest.raises(ValueError):
        ph.onayla("t", _plant(), alanlar=["ac_siniri_kw"], aktor="u", degerler={"ac_siniri_kw": 5})                         # AC değeri bu uçtan yazılmaz
    with pytest.raises(ValueError):
        ph.onayla("t", _plant(), alanlar=["bilinmeyen"], aktor="u")


def test_uclar_kayitli():
    import apps.api.main as api_main
    yollar = {getattr(r, "path", "") for r in api_main.app.routes}
    assert "/v1/plants/{plant_id}/pilot-hazirlik" in yollar and "/v1/plants/{plant_id}/pilot-hazirlik/onay" in yollar
