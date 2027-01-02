"""Tarihsel kalibrasyon penceresi (08.12.2026) — SAF testler: pencere seçimi, meteo geri dönüşü, açık sebep, challenger karşılaştırılabilirliği,
künye. Kapı/eşik/formül değişmedi; kesim öncesi KENDİ NWP arşivi hiçbir zaman okunmaz (arsivden_gecmis SQL'i; burada dokunulmaz)."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pvquant.io.meteo import OpenMeteoError
from pvquant.services import calib_service as cs

PLANT = {"id": "p", "name": "t", "capacity_kwp": 1000.0, "lat": 37.9, "lon": 32.5, "tz": "UTC", "tenant_id": "t"}


def _df(bas: str, saat: int, kw: float = 300.0) -> pd.DataFrame:
    ix = pd.date_range(bas, periods=saat, freq="h", tz="UTC")
    return pd.DataFrame({"power_kw": np.where((ix.hour >= 6) & (ix.hour <= 17), kw, 0.0)}, index=ix)


def test_pencere_sec_kararlari():
    eski = _df("2025-06-01", 24 * 30)              # kesim öncesi (02.10.2026)
    yeni = _df("2026-10-10", 24 * 3)               # kesim sonrası az (36 gündüz saati < 100)
    df = pd.concat([eski, yeni])
    sec, b = cs.pencere_sec(df, PLANT, "otomatik")
    assert b["sinif"] == "tarihsel" and b["kesim_oncesi_olcum"] and b["n_gunduz_operasyonel"] == 36 and len(sec) == len(df)
    sec, b = cs.pencere_sec(df, PLANT, "operasyonel")
    assert b["sinif"] == "operasyonel" and len(sec) == 24 * 3
    cok = pd.concat([eski, _df("2026-10-10", 24 * 20)])          # 240 gündüz saati ≥ 100 → otomatik = operasyonel
    sec, b = cs.pencere_sec(cok, PLANT, "otomatik")
    assert b["sinif"] == "operasyonel" and len(sec) == 24 * 20
    sec, b = cs.pencere_sec(cok, PLANT, "tarihsel")
    assert b["sinif"] == "tarihsel" and len(sec) == len(cok)
    sec, b = cs.pencere_sec(yeni, PLANT, "tarihsel")               # kesim öncesi ölçüm yoksa tarihsel = operasyonel
    assert b["sinif"] == "operasyonel"
    with pytest.raises(ValueError):
        cs.pencere_sec(df, PLANT, "yok")
    assert cs.pencere_sec(pd.DataFrame(), PLANT, "otomatik")[1]["sinif"] == "operasyonel"


def _scada(df):
    return SimpleNamespace(power_kw=df["power_kw"], poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None, energy_kwh=None)


def test_tarihsel_meteo_yoksa_operasyonele_duser_ve_sebep_kunyede(monkeypatch):
    eski, yeni = _df("2025-06-01", 24 * 30), _df("2026-10-10", 24 * 3)
    cagri = []
    def _sd(t, p, kirpma_dondur=False, pencere="operasyonel"):
        cagri.append(pencere)
        df, b = cs.pencere_sec(pd.concat([eski, yeni]), p, pencere)
        return _scada(df), None, b
    monkeypatch.setattr(cs, "_scada_data", _sd)
    def _meteo(p, idx):
        if pd.Timestamp(idx.min()) < pd.Timestamp("2026-10-02", tz="UTC"):
            raise OpenMeteoError("açık arşiv meteosu yok: CAMS e-postası tanımlı değil")
        return SimpleNamespace(kaynak="acik-nwp", nwp_model="ECMWF IFS")
    monkeypatch.setattr(cs, "_meteo", _meteo)
    monkeypatch.setattr(cs, "calibrate_from_scada", lambda **kw: SimpleNamespace(eta_bos=0.9, bg=0.3, warnings=[], n_valid_hours=36, plant=None,
                                                                              validation_after=SimpleNamespace(total_deviation_pct=1.0, mape_pct=9.0, wmape_pct=9.0),
                                                                              validation_before=SimpleNamespace(total_deviation_pct=5.0, mape_pct=12.0, wmape_pct=12.0)))
    monkeypatch.setattr(cs, "_kronolojik_holdout", lambda *a, **k: {"wmape_holdout_pct": None, "holdout_not": "yetersiz"})   # kapı düşer → DB yok
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: None)
    monkeypatch.setattr(cs, "tenant_baglami", lambda *a, **k: (_ for _ in ()).throw(AssertionError("DB'ye yazılmamalı")))
    r = cs.kalibre_et("t", PLANT, hibrit=False, pencere="otomatik")
    assert cagri == ["otomatik", "operasyonel"] and r["mode"] == "atlandi"
    assert r["pencere"]["sinif"] == "operasyonel" and "CAMS" in r["pencere"]["tarihsel_denendi_hata"] and r["pencere"]["meteo_kaynak"] == "acik-nwp"


def test_tarihsel_pencere_bos_operasyonel_acik_sebep(monkeypatch):
    eski = _df("2025-06-01", 24 * 30)   # yalnız kesim öncesi veri
    def _sd(t, p, kirpma_dondur=False, pencere="operasyonel"):
        df, b = cs.pencere_sec(eski, p, pencere)
        return _scada(df), None, b
    monkeypatch.setattr(cs, "_scada_data", _sd)
    monkeypatch.setattr(cs, "_meteo", lambda p, idx: (_ for _ in ()).throw(OpenMeteoError("CAMS e-postası tanımlı değil")))
    monkeypatch.setattr(cs, "tenant_baglami", lambda *a, **k: (_ for _ in ()).throw(AssertionError("DB'ye yazılmamalı")))
    r = cs.kalibre_et("t", PLANT, hibrit=False)
    assert r["mode"] == "atlandi" and "tarihsel pencere denendi, meteo yok" in r["kapi"] and "CAMS" in r["kapi"] and r["calibration_id"] is None


def test_challenger_kiyasi_farkli_kaynakta_atlanir_kapilar_aynen(monkeypatch):
    eski = _df("2025-06-01", 24 * 30)
    def _sd(t, p, kirpma_dondur=False, pencere="operasyonel"):
        df, b = cs.pencere_sec(eski, p, "tarihsel")
        return _scada(df), None, b
    monkeypatch.setattr(cs, "_scada_data", _sd)
    monkeypatch.setattr(cs, "_meteo", lambda p, idx: SimpleNamespace(kaynak="cams", nwp_model="CAMS Radiation"))
    monkeypatch.setattr(cs, "calibrate_from_scada", lambda **kw: SimpleNamespace(eta_bos=0.9, bg=0.3, warnings=[], n_valid_hours=360, plant=None,
                                                                              validation_after=SimpleNamespace(total_deviation_pct=1.0, mape_pct=9.0, wmape_pct=9.0),
                                                                              validation_before=SimpleNamespace(total_deviation_pct=5.0, mape_pct=12.0, wmape_pct=12.0)))
    # holdout 25 > önceki aktif 20 + 3. Kapı sırası: … → η kelepçe → challenger (son). Farklı kaynakta kıyas ATLANIR; serbest geçiş olmasın diye
    # η'yı kelepçeye (0,70) dayatıp bir önceki kapıda düşürüyoruz (DB'ye yazılmaz) — künyede challenger notu ve «önceki None» görünür.
    monkeypatch.setattr(cs, "_kronolojik_holdout", lambda *a, **k: {"wmape_holdout_pct": 25.0, "holdout_saat": 100, "holdout_bas": None, "holdout_bit": None})
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: 20.0)
    monkeypatch.setattr(cs, "tenant_baglami", lambda *a, **k: (_ for _ in ()).throw(AssertionError("DB'ye yazılmamalı")))
    monkeypatch.setattr(cs, "onceki_aktif_meteo_kaynagi", lambda t, p: {"meteo_kaynak": "acik-nwp", "sinif": "operasyonel"})
    monkeypatch.setattr(cs, "calibrate_from_scada", lambda **kw: SimpleNamespace(eta_bos=0.70, bg=0.3, warnings=[], n_valid_hours=360, plant=None,
                                                                              validation_after=SimpleNamespace(total_deviation_pct=1.0, mape_pct=9.0, wmape_pct=9.0),
                                                                              validation_before=SimpleNamespace(total_deviation_pct=5.0, mape_pct=12.0, wmape_pct=12.0)))
    r = cs.kalibre_et("t", PLANT, hibrit=False, pencere="tarihsel")
    assert r["mode"] == "atlandi" and "kelepçe" in r["kapi"]                                      # diğer kapılar aynen (serbest geçiş yok)
    # 13.12 K-2: farklı kaynakta kayıtlı holdout kıyası yine atlanır (önceki None); artık devir kıyası ORTAK holdout'ta yapılır (kiyas_turu),
    # bu senaryoda kelepçe kapısı önce düştüğü için kıyasa gelinmez (challenger_notu None) — bkz. tests/test_k2_devir_kiyasi.py
    assert r["kapi_kaydi"]["onceki_aktif_holdout_wmape_pct"] is None and r["kapi_kaydi"]["challenger_notu"] is None
    assert r["kapi_kaydi"]["kiyas_turu"] == "ortak_holdout" and r["kapi_kaydi"]["kaynak_farki"]["onceki"]["meteo_kaynak"] == "acik-nwp"
    assert r["kapi_kaydi"]["pencere"]["sinif"] == "tarihsel" and r["kapi_kaydi"]["pencere"]["meteo_kaynak"] == "cams"
    monkeypatch.setattr(cs, "calibrate_from_scada", lambda **kw: SimpleNamespace(eta_bos=0.9, bg=0.3, warnings=[], n_valid_hours=360, plant=None,
                                                                              validation_after=SimpleNamespace(total_deviation_pct=1.0, mape_pct=9.0, wmape_pct=9.0),
                                                                              validation_before=SimpleNamespace(total_deviation_pct=5.0, mape_pct=12.0, wmape_pct=12.0)))
    monkeypatch.setattr(cs, "onceki_aktif_meteo_kaynagi", lambda t, p: {"meteo_kaynak": "cams", "sinif": "tarihsel"})   # aynı kaynak → challenger uygulanır
    r2 = cs.kalibre_et("t", PLANT, hibrit=False, pencere="tarihsel")
    assert "challenger" in r2["kapi"] and r2["kapi_kaydi"]["onceki_aktif_holdout_wmape_pct"] == 20.0 and r2["kapi_kaydi"]["challenger_notu"] is None


def test_meteo_dosyadan_yukleyici_utc_saatlik_ve_etiket(tmp_path):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("kalibrasyon_kos", Path(__file__).resolve().parent.parent / "scripts" / "kalibrasyon_kos.py")
    kk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kk)
    ix = pd.date_range("2025-03-01", periods=72, freq="h")
    veri = {"latitude": 37.9, "longitude": 32.5, "timezone": "UTC", "hourly": {"time": [t.strftime("%Y-%m-%dT%H:%M") for t in ix],
            "shortwave_radiation": [float(500 if 6 <= t.hour <= 17 else 0) for t in ix], "temperature_2m": [10.0] * 72, "wind_speed_10m": [7.2] * 72},
            "hourly_units": {"wind_speed_10m": "km/h"}}
    yol = tmp_path / "era5_test.json"
    yol.write_text(__import__("json").dumps(veri))
    getir = kk.meteo_dosyadan(str(yol))
    md = getir(PLANT, pd.date_range("2025-03-02", periods=24, freq="h", tz="UTC"))
    assert md.kaynak == "dosya:open-meteo-arsiv" and "ERA5" in md.nwp_model and str(md.ghi.index.tz) == "UTC"
    assert (md.ghi.index[1] - md.ghi.index[0]) == pd.Timedelta(hours=1) and md.ghi.max() == 500.0 and md.temp_air.notna().all()
    assert md.wind_speed_10m.iloc[0] == pytest.approx(2.0)   # 7,2 km/h → 2,0 m/s


# ───────────────────────────────────────────── DB: tarihsel pencere kalibrasyon kaydı (izole test DB, sentetik ölçüm; kaynak etiketi test)
def test_db_tarihsel_pencere_kalibrasyon_yazilir_kunyeli(monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sqlalchemy import text
    from test_c2_artefakt_yonetisimi import _scada_yaz, santral_c2 as _fx  # noqa: F401
    from test_kosu_kunyesi_v2572 import _sentetik_meteo
    from pvquant.db import tenant_baglami
    from pvquant.pipeline.forecast import forecast_7day
    from pvquant.services.plant_spec_service import plant_spec_kur
    import dataclasses
    gen = _fx.__wrapped__() if hasattr(_fx, "__wrapped__") else None
    assert gen is not None, "fixture jeneratörü"
    tid, plant = next(gen)
    try:
        bas = pd.Timestamp("2026-06-01", tz="UTC")                      # KESİM (02.10.2026) ÖNCESİ 60 gün — operasyonel pencere boş
        meteo = _sentetik_meteo(bas.strftime("%Y-%m-%d"), 60)
        fizik = forecast_7day(meteo, plant_spec_kur(plant)).hourly["p_ac_kw"]
        scada = (fizik * 0.85 * np.random.default_rng(21).uniform(0.97, 1.03, len(fizik))).clip(lower=0.0)
        _scada_yaz(tid, plant["id"], scada)
        kendi_arsiv = []
        monkeypatch.setattr(cs, "_meteo", lambda p, idx: kendi_arsiv.append(1) or (_ for _ in ()).throw(OpenMeteoError("kendi arşivi okunmamalı")))
        md = dataclasses.replace(meteo, kaynak="sentetik-test", nwp_model="test")
        r = cs.kalibre_et(tid, plant, hibrit=False, pencere="otomatik", meteo_getir=lambda p, idx: md)
        assert r["mode"] == "B" and r["calibration_id"] and r["pencere"]["sinif"] == "tarihsel" and r["pencere"]["n_gunduz_operasyonel"] == 0
        assert kendi_arsiv == [] and r["pencere"]["meteo_kaynak"] == "sentetik-test"
        with tenant_baglami(tid) as s:
            q = s.execute(text("SELECT quality_json FROM calibrations WHERE plant_id=:p AND active"), {"p": plant["id"]}).scalar()
        assert q["pencere"]["sinif"] == "tarihsel" and q["meteo_kaynak"] == "sentetik-test" and q["kapi"]["gecti"] is True and q["kapi"]["challenger_notu"] is None
        # ikinci koşu, farklı kaynak etiketi (13.12 K-2): kayıtlı holdout'lar karşılaştırılmaz; devir ORTAK kesim-sonrası holdout'ta kıyaslanır.
        # Bu sentetik ölçüm tümüyle kesim ÖNCESİ → ortak dilim 0 saat → devir DOĞRULANAMAZ: kayıt yazılmaz, ilk (şampiyon) kalibrasyon korunur.
        md2 = dataclasses.replace(meteo, kaynak="cams", nwp_model="CAMS")
        r2 = cs.kalibre_et(tid, plant, hibrit=False, pencere="tarihsel", meteo_getir=lambda p, idx: md2)
        assert r2["pencere"]["meteo_kaynak"] == "cams" and r2["mode"] == "atlandi" and "devir doğrulanamadı" in r2["kapi"] and "0 saat < 72" in r2["kapi"]
        k2 = r2["kapi_kaydi"]
        assert k2["kiyas_turu"] == "ortak_holdout" and k2["kaynak_farki"]["onceki"]["meteo_kaynak"] == "sentetik-test" and k2["kaynak_farki"]["aday"]["meteo_kaynak"] == "cams"
        assert k2["ortak_holdout"]["sampiyon_wmape_pct"] is None and "yetersiz" in k2["ortak_holdout"]["not"]
        with tenant_baglami(tid) as s:   # şampiyon korunur: aktif kayıt hâlâ ilk kalibrasyon
            assert str(s.execute(text("SELECT id FROM calibrations WHERE plant_id=:p AND active"), {"p": plant["id"]}).scalar()) == str(r["calibration_id"])
    finally:
        try:
            next(gen)
        except StopIteration:
            pass
