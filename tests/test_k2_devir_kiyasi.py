"""13.12.2026 K-2 (yetki «K-2 calibration handover comparison — APPROVED»): tarihsel↔operasyonel DEVİRDE aday ve şampiyon AYNI
sızıntısız kesim-sonrası holdout'ta kıyaslanır (ortak_holdout); tolerans MOD_B_CHALLENGER_TOLERANS_PT (3 pt), tavanlar, eşikler, kapılar
DEĞİŞMEZ. Skor üretilemezse devir DOĞRULANAMAMIŞ sayılır (kayıt yok, şampiyon korunur). Aynı kaynakta B2 kayıtlı holdout kıyası aynen.
DB gerekmez (yazma yolu monkeypatch ile kilitli). Konya gerçek veri testi: Zenodo 19245713 ölçümü + ERA5 Konya 2025 (Open-Meteo arşiv dosyası)."""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pvquant.io.scada import SCADAData
from pvquant.services import calib_service as cs

KOK = Path(__file__).resolve().parents[1]
PLANT = {"id": "p", "name": "t", "capacity_kwp": 1000.0, "lat": 37.9, "lon": 32.5, "tz": "UTC", "tenant_id": "t"}


class _Yazildi(Exception):
    """Kapı geçti → kalibre_et DB'ye yazmaya geçti (tenant_baglami çağrıldı)."""


def _df(bas: str, saat: int, kw: float = 300.0) -> pd.DataFrame:
    ix = pd.date_range(bas, periods=saat, freq="h", tz="UTC")
    return pd.DataFrame({"power_kw": np.where((ix.hour >= 6) & (ix.hour <= 17), kw, 0.0)}, index=ix)


def _scada(df: pd.DataFrame) -> SCADAData:
    return SCADAData(power_kw=df["power_kw"], energy_kwh=None, poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None,
                     plant_name="t", timestep_minutes=60)


def _cr(eta=0.9):
    return SimpleNamespace(eta_bos=eta, bg=0.3, warnings=[], n_valid_hours=360, plant=None,
                           validation_after=SimpleNamespace(total_deviation_pct=1.0, mape_pct=9.0, wmape_pct=9.0),
                           validation_before=SimpleNamespace(total_deviation_pct=5.0, mape_pct=12.0, wmape_pct=12.0))


def _kur(monkeypatch, *, ortak, onceki_kaynak, holdout_wmape=25.0, params={"eta_bos": 0.88, "bg": 0.3}):
    """Aday: operasyonel pencere, kendi NWP; şampiyon: `onceki_kaynak`. `ortak` → _kronolojik_holdout'un ortak_holdout çıktısı (None → alan yok)."""
    yeni = _df("2026-10-10", 24 * 30)
    cagri = {}

    def _sd(t, p, kirpma_dondur=False, pencere="operasyonel"):
        df, b = cs.pencere_sec(yeni, p, "operasyonel")
        return _scada(df), None, b

    def _kh(*a, **k):
        cagri["sampiyon_params"] = k.get("sampiyon_params")
        out = {"wmape_holdout_pct": holdout_wmape, "holdout_saat": 100, "holdout_bas": "2026-11-01T00:00:00+00:00", "holdout_bit": "2026-11-12T00:00:00+00:00"}
        if ortak is not None:
            out["ortak_holdout"] = ortak
        return out
    monkeypatch.setattr(cs, "_scada_data", _sd)
    monkeypatch.setattr(cs, "_meteo", lambda p, idx: SimpleNamespace(kaynak="acik-nwp", nwp_model="ECMWF+ICON"))
    monkeypatch.setattr(cs, "calibrate_from_scada", lambda **kw: _cr())
    monkeypatch.setattr(cs, "_kronolojik_holdout", _kh)
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: 20.0)
    monkeypatch.setattr(cs, "onceki_aktif_meteo_kaynagi", lambda t, p: onceki_kaynak)
    monkeypatch.setattr(cs, "onceki_aktif_parametreler", lambda t, p: params)
    monkeypatch.setattr(cs, "tenant_baglami", lambda *a, **k: (_ for _ in ()).throw(_Yazildi()))
    return cagri


TARIHSEL = {"meteo_kaynak": "cams", "sinif": "tarihsel"}


def test_devir_ortak_holdoutta_gerileme_reddedilir(monkeypatch):
    """Aday %24,5 > şampiyon %20 + 3 pt → devir reddedilir; kayıt yok; kıyas kaydı (tür, kaynak farkı, ortak holdout) dolu; eşik aynı (3)."""
    oh = {"aday_wmape_pct": 24.5, "sampiyon_wmape_pct": 20.0, "saat": 150, "bas": "x", "bit": "y", "not": None}
    cagri = _kur(monkeypatch, ortak=oh, onceki_kaynak=TARIHSEL)
    r = cs.kalibre_et("t", PLANT, hibrit=False, pencere="operasyonel")
    assert r["mode"] == "atlandi" and "ortak holdout" in r["kapi"] and "şampiyon korunur" in r["kapi"]
    k = r["kapi_kaydi"]
    assert k["kiyas_turu"] == "ortak_holdout" and k["ortak_holdout"] == oh and k["onceki_aktif_holdout_wmape_pct"] is None
    assert k["kaynak_farki"] == {"onceki": TARIHSEL, "aday": {"sinif": "operasyonel", "meteo_kaynak": "acik-nwp"}}
    assert "aday %24.5 vs şampiyon %20.0" in k["challenger_notu"] and "tarihsel/cams → operasyonel/acik-nwp" in k["challenger_notu"]
    assert k["challenger_tolerans_pt"] == cs.MOD_B_CHALLENGER_TOLERANS_PT == 3.0 and k["tavan_pct"] == 35.0
    assert cagri["sampiyon_params"] == {"eta_bos": 0.88, "bg": 0.3}   # şampiyon parametreleri holdout'a verildi


def test_devir_ortak_holdoutta_tolerans_icinde_gecer(monkeypatch):
    """Aday %22,9 ≤ %20 + 3 → challenger geçer, diğer kapılar aynen → kayıt yazılmaya geçilir (sentinel)."""
    oh = {"aday_wmape_pct": 22.9, "sampiyon_wmape_pct": 20.0, "saat": 150, "bas": "x", "bit": "y", "not": None}
    _kur(monkeypatch, ortak=oh, onceki_kaynak=TARIHSEL)
    with pytest.raises(_Yazildi):
        cs.kalibre_et("t", PLANT, hibrit=False, pencere="operasyonel")


def test_devir_skor_yoksa_dogrulanamaz_ve_sampiyon_korunur(monkeypatch):
    """Ortak dilim yetersiz (not dolu) ya da şampiyon parametresi okunamadı → «devir doğrulanamadı», kayıt yok."""
    oh = {"aday_wmape_pct": None, "sampiyon_wmape_pct": None, "saat": 40, "not": "ortak kesim-sonrası holdout yetersiz (40 saat < 72)"}
    _kur(monkeypatch, ortak=oh, onceki_kaynak=TARIHSEL)
    r = cs.kalibre_et("t", PLANT, hibrit=False, pencere="operasyonel")
    assert r["mode"] == "atlandi" and "devir doğrulanamadı" in r["kapi"] and "40 saat < 72" in r["kapi"]
    _kur(monkeypatch, ortak=None, onceki_kaynak=TARIHSEL, params=None)
    r2 = cs.kalibre_et("t", PLANT, hibrit=False, pencere="operasyonel")
    assert r2["mode"] == "atlandi" and "şampiyon parametreleri okunamadı" in r2["kapi"]


def test_ayni_kaynakta_b2_kayitli_holdout_kiyasi_aynen(monkeypatch):
    """Aynı kaynak/sınıf → ortak holdout istenmez (sampiyon_params None), B2 kayıtlı holdout kıyası (25 > 20 + 3) aynen uygulanır."""
    cagri = _kur(monkeypatch, ortak=None, onceki_kaynak={"meteo_kaynak": "acik-nwp", "sinif": "operasyonel"})
    r = cs.kalibre_et("t", PLANT, hibrit=False, pencere="operasyonel")
    assert r["mode"] == "atlandi" and "challenger holdout %25.0 > önceki aktif %20.0 + 3 pt" in r["kapi"]
    assert r["kapi_kaydi"]["kiyas_turu"] == "kayitli_holdout" and r["kapi_kaydi"]["ortak_holdout"] is None and r["kapi_kaydi"]["kaynak_farki"] is None
    assert cagri["sampiyon_params"] is None


def test_sampiyon_yoksa_serbest_ve_ortak_istenmez(monkeypatch):
    _kur(monkeypatch, ortak=None, onceki_kaynak=None)
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: None)
    with pytest.raises(_Yazildi):
        cs.kalibre_et("t", PLANT, hibrit=False, pencere="operasyonel")


def test_ortak_holdout_skoru_saf_yetersiz_dilim_uydurmaz():
    """Saf yardımcı: kesim sonrası satır < 72 → skor None + sebep; sayı uydurulmaz."""
    ix = pd.date_range("2026-09-01", periods=200, freq="h", tz="UTC")
    pred = pd.Series(100.0, index=ix); gercek = pd.Series(90.0, index=ix)
    r = cs._ortak_holdout_skoru(pred, gercek, ix, None, None, None, {"eta_bos": 0.9, "bg": 0.3}, "2026-09-08 00:00", 1.0, 72)
    assert r["aday_wmape_pct"] is None and r["sampiyon_wmape_pct"] is None and r["saat"] == 32 and "yetersiz" in r["not"]
    assert r["kesim_utc"].startswith("2026-09-08") and r["sampiyon_eta_bos"] == 0.9


# ─────────────────────────────────────────────── Konya gerçek veri (dosya tabanlı; ağ ve DB yok) ───────────────────────────────────────────────
ZENODO = Path.home() / "Desktop/PVQuant_Gercek_GES_Verileri_2026-11-06/01_Turkiye_GES_Verileri/Akademik_GES/Zenodo_19245713_PV_Data.xlsx"
ERA5 = Path.home() / "Desktop/PVQuant_Gercek_GES_Verileri_2026-11-06/03_Meteorolojik_Veriler/Reanaliz/OpenMeteo_ERA5_Reanalysis_Konya1_2025.json"
KONYA = {"id": "konya", "name": "Konya çatı (Zenodo 19245713)", "lat": 37.87, "lon": 32.49, "capacity_kwp": 1.43, "ac_limit_kw": 1.2,
         "tz": "Europe/Istanbul", "params_json": {}, "tenant_id": "t"}


def _konya_scada() -> SCADAData:
    """Zenodo DATA sayfası: kolon 0 yılın günü, 2 saat (1..24 → aralık başı N−1 yerel), 4 sıcaklık, 6 rüzgar, 20 PV gücü W (onboarding_prova dönüştürücüsüyle aynı)."""
    df = pd.read_excel(ZENODO, sheet_name="DATA", header=None)
    ts = (pd.to_datetime("2025-01-01") + pd.to_timedelta(df[0].astype(int) - 1, unit="D") + pd.to_timedelta(df[2].astype(int) - 1, unit="h"))
    ix = pd.DatetimeIndex(ts).tz_localize("Europe/Istanbul", ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")
    kw = pd.Series(df[20].astype(float).values / 1000.0, index=ix).sort_index()
    kw = kw[~kw.index.isna()]
    kw = kw[~kw.index.duplicated(keep="first")].asfreq("h")
    t = pd.Series(df[4].astype(float).values, index=ix).sort_index(); w = pd.Series(df[6].astype(float).values, index=ix).sort_index()
    t = t[~t.index.isna()]; w = w[~w.index.isna()]
    t = t[~t.index.duplicated(keep="first")].reindex(kw.index); w = w[~w.index.duplicated(keep="first")].reindex(kw.index)
    return SCADAData(power_kw=kw, energy_kwh=None, poa_irradiance=None, temp_ambient=t, temp_module=None, wind_speed=w, plant_name="Konya", timestep_minutes=60)


@pytest.mark.skipif(not (ZENODO.exists() and ERA5.exists()), reason="Konya gerçek veri dosyaları bu makinede yok")
def test_konya_gercek_veri_devir_kiyasi_ortak_holdout():
    """Gerçek Konya ölçümü (Oca–Eki 2025) + ERA5 meteo: «şampiyon» ilk dönem (Oca–May) uydurması, «aday» kronolojik holdout akışı; ortak
    kesim (sentetik 2025-06-01, prod'da NWP arşiv kesimi) sonrası dilimde iki WMAPE de hesaplanır, aynı satır sayısı, sonlu değer. Üstünlük
    iddiası yok; yalnız kıyasın gerçek veriyle çalıştığı ve sızıntısız dilimde kaldığı doğrulanır."""
    spec = importlib.util.spec_from_file_location("kalibrasyon_kos", KOK / "scripts" / "kalibrasyon_kos.py")
    kk = importlib.util.module_from_spec(spec); spec.loader.exec_module(kk)
    scada = _konya_scada()
    meteo = kk.meteo_dosyadan(str(ERA5))(KONYA, scada.power_kw.index)
    plant_spec = cs._plant_spec(KONYA)
    # şampiyon: yalnız Ocak–Mayıs ölçümüyle uydurma (geçmiş dönem benzeri)
    m = scada.power_kw.index < pd.Timestamp("2025-06-01", tz="UTC")
    sampiyon_scada = SCADAData(power_kw=scada.power_kw[m], energy_kwh=None, poa_irradiance=None, temp_ambient=scada.temp_ambient[m], temp_module=None,
                               wind_speed=scada.wind_speed[m], plant_name="Konya", timestep_minutes=60)
    cr_s = cs.calibrate_from_scada(scada=sampiyon_scada, historical_meteo=meteo, plant=plant_spec, fit_bg=True, fit_eta_bos=True, clean_outliers=True)
    sp = {"eta_bos": float(cr_s.eta_bos), "bg": float(cr_s.bg)}
    h = cs._kronolojik_holdout(scada, meteo, plant_spec, sampiyon_params=sp, ortak_kesim="2025-06-01")
    oh = h["ortak_holdout"]
    print("\nKONYA K-2:", {"holdout_wmape_aday_kayitli": h.get("wmape_holdout_pct"), **oh, "sampiyon": sp})
    assert oh["not"] is None, oh
    assert oh["saat"] >= cs.HOLDOUT_ASGARI_SAAT and oh["bas"] >= "2025-06-01" and oh["bit"] <= "2025-10-31"
    for k in ("aday_wmape_pct", "sampiyon_wmape_pct"):
        assert oh[k] is not None and math.isfinite(oh[k]) and 0 < oh[k] < 100, (k, oh[k])
    # kayıtlı holdout metriği (eski B2 alanı) ile ortak dilim metriği aynı mantıkla (validate) üretildi; devir kararı tolerans 3 pt ile kalibre_et'te
    assert h["wmape_holdout_pct"] is not None and math.isfinite(h["wmape_holdout_pct"])
    # ayırt edicilik: bilerek bozulmuş bir «şampiyon» (η_BoS 0,80) aynı dilimde farklı (daha kötü) skor alır → kıyas gerçekten parametreye duyarlı;
    # 3 pt toleransla devir kuralı bu durumda adayı geçirir (aday ≤ şampiyon + 3), tersi (bozuk aday) reddedilir — kural kalibre_et'te
    h2 = cs._kronolojik_holdout(scada, meteo, plant_spec, sampiyon_params={"eta_bos": 0.80, "bg": 0.347}, ortak_kesim="2025-06-01")["ortak_holdout"]
    print("KONYA K-2 bozuk şampiyon:", {k: h2[k] for k in ("aday_wmape_pct", "sampiyon_wmape_pct", "saat")})
    assert h2["saat"] == oh["saat"] and h2["aday_wmape_pct"] == oh["aday_wmape_pct"]
    assert h2["sampiyon_wmape_pct"] > h2["aday_wmape_pct"] + cs.MOD_B_CHALLENGER_TOLERANS_PT
