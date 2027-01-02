"""M1 (08.12.2026): meteo_motoru — kaynak kaydı, otomatik plan = eski gecmis zinciriyle BİREBİR (senaryo tablosu), elle plan, künye; ağsız."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.kaynak import uydu_isinim
from pvquant.ext.kaynak.atif import KAYNAKLAR
from pvquant.io import acik_nwp
from pvquant.io import arsiv_isinim as ai
from pvquant.io import meteo_motoru as mm
from pvquant.io.meteo import MeteoData

IDX = pd.date_range("2025-06-01", periods=24 * 10, freq="h", tz="UTC")
BAS, BIT = "2025-06-01", "2025-06-10"


def _md(kaynak="nwp-arsiv", etiket="ECMWF IFS + ICON-EU (arşiv)"):
    s = pd.Series(100.0, index=IDX)
    return MeteoData(ghi=s, temp_air=s * 0 + 20, wind_speed_10m=s * 0 + 2, relative_humidity=None, cloud_cover=None,
                     latitude=37.7, longitude=33.5, timezone="UTC", kaynak=kaynak, nwp_model=etiket)


def _ayar(monkeypatch, **k):
    taban = dict(cams_email="x@y", tarihsel_sicaklik_yedegi="otomatik", cds_key=None, nwp_dizin="var/nwp")
    taban.update(k)
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(**taban))


def _cams(monkeypatch, ghi=200.0):
    monkeypatch.setattr(ai, "cams_df", lambda la, lo, s, e, email: pd.DataFrame({"ghi": ghi, "temp_air": np.nan, "wind_speed_10m": np.nan}, index=IDX))


def test_kayit_tam_ve_atiflar_lisans_tablosunda():
    for k, v in mm.KAYIT.items():
        assert v.bilesenler <= set(mm.BILESENLER)
        if v.atif:
            assert v.atif in KAYNAKLAR and KAYNAKLAR[v.atif].ticari_kullanim, k
    assert set(mm.OTOMATIK_SIRA["ghi"]) <= set(mm.KAYIT) and "era5_land" not in mm.OTOMATIK_SIRA["temp"]   # M0 kapalı varsayılan
    assert {"anahtar", "ad", "bilesenler", "atif"} <= set(mm.kayit_ozeti()[0])


def test_plan_dogrulama():
    assert mm.Plan().otomatik_mi and mm.Plan().dogrula().sozluk() == {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}
    with pytest.raises(ValueError):
        mm.Plan(ghi="yok_boyle").dogrula()
    with pytest.raises(ValueError):
        mm.Plan(ghi="era5").dogrula()   # ERA5 alan yolu ışınım için kayıtta değil


# --- Otomatik plan: eski gecmis() karar tablosu ---------------------------------------------------------------
def test_otomatik_1_nwp_arsivi_oncelikli(monkeypatch):
    _ayar(monkeypatch)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: _md())
    monkeypatch.setattr(ai, "cams_df", lambda *a, **k: (_ for _ in ()).throw(AssertionError("CAMS çağrılmamalı")))
    md = ai.gecmis(37.7, 33.5, BAS, BIT)
    assert md.kaynak == "nwp-arsiv" and md.nwp_model == "ECMWF IFS + ICON-EU (arşiv)"
    assert md.kunye["bilesenler"]["ghi"]["kaynak"] == "nwp_arsiv" and md.kunye["bilesenler"]["temp"]["kaynak"] == "nwp_arsiv"


def test_otomatik_2_cams_ve_sicaklik_tamamlama_etiketi(monkeypatch):
    _ayar(monkeypatch)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    _cams(monkeypatch)
    monkeypatch.setattr(ai, "_era5_sicaklik", lambda *a: None)
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: pd.DataFrame({"temp_air": 21.0, "wind_speed_10m": 2.5}, index=IDX))
    md = ai.gecmis(37.7, 33.5, BAS, BIT)
    assert md.kaynak == "cams" and md.nwp_model == "CAMS Radiation (Copernicus) + sıcaklık/rüzgar: nasa-power (kapsama 1.0)"   # eski etiket birebir
    k = md.kunye
    assert k["plan"] == {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"} and k["surum"] == "M1"
    assert k["bilesenler"]["ghi"]["denenen"] == ["nwp_arsiv:yok", "cams:ok"] and k["bilesenler"]["temp"]["kaynak"] == "nasa-power"
    assert k["atif"] == ["cams"]   # nasa-power adı KAYIT anahtarı değil (tamamlama adı) → atıf listesi ışınım kaynağı; M2 eşler
    assert float(md.temp_air.iloc[0]) == 21.0


def test_otomatik_3_cams_kapsama_yetersiz_pvgis_donem_disi_nasa_gecikme(monkeypatch):
    """CAMS kapsamıyor, dönem 2025 (PVGIS dışı), NASA ≥120 g eşiğini geçmiyor → None (eski davranış)."""
    _ayar(monkeypatch)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    monkeypatch.setattr(ai, "cams_df", lambda *a, **k: pd.DataFrame({"ghi": np.nan, "temp_air": np.nan, "wind_speed_10m": np.nan}, index=IDX))
    monkeypatch.setattr(uydu_isinim, "nasa_power_saatlik", lambda *a, **k: (_ for _ in ()).throw(AssertionError("gecikme eşiği geçilmedi")))
    bit_yakin = (pd.Timestamp.now() - pd.Timedelta(days=30)).strftime("%Y-%m-%d")
    bas_yakin = (pd.Timestamp.now() - pd.Timedelta(days=40)).strftime("%Y-%m-%d")
    assert ai.gecmis(37.7, 33.5, bas_yakin, bit_yakin) is None


def test_otomatik_4_cams_epostasiz_pvgis_2023(monkeypatch):
    _ayar(monkeypatch, cams_email=None)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    monkeypatch.setattr(ai, "cams_df", lambda *a, **k: (_ for _ in ()).throw(AssertionError("e-posta yokken CAMS çağrılmamalı")))
    idx23 = pd.date_range("2023-06-01", periods=24 * 10, freq="h", tz="UTC")
    df = pd.DataFrame({"ghi": 300.0, "temp_air": 25.0, "wind_speed_10m": 3.0}, index=idx23)
    df.attrs.update(kaynak="pvgis-sarah3", etiket="PVGIS-SARAH3 (JRC)")
    monkeypatch.setattr(ai, "pvgis_df", lambda la, lo, y1, y2: df)
    md = ai.gecmis(37.7, 33.5, "2023-06-01", "2023-06-10")
    assert md.kaynak == "pvgis-sarah3" and md.nwp_model == "PVGIS-SARAH3 (JRC)"
    assert md.kunye["bilesenler"]["ghi"]["denenen"] == ["nwp_arsiv:yok", "cams:e-posta_yok", "pvgis:ok"] and md.kunye["atif"] == ["pvgis"]


def test_otomatik_5_nasa_son_care(monkeypatch):
    _ayar(monkeypatch, cams_email=None)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    idx24 = pd.date_range("2024-06-01", periods=24 * 10, freq="h", tz="UTC")
    cer = SimpleNamespace(df=pd.DataFrame({"ghi": 250.0, "temp_air": 24.0, "wind_speed_10m": 3.0}, index=idx24))
    monkeypatch.setattr(uydu_isinim, "nasa_power_saatlik", lambda *a, **k: cer)
    md = ai.gecmis(37.7, 33.5, "2024-06-01", "2024-06-10")
    assert md.kaynak == "nasa-power" and md.nwp_model == "NASA POWER (1°, kaba)"
    assert md.kunye["bilesenler"]["ghi"]["denenen"] == ["nwp_arsiv:yok", "cams:e-posta_yok", "pvgis:donem_disi", "nasa_power:ok"]


def test_otomatik_6_cams_hatasi_sessiz_gecilir(monkeypatch, capsys):
    _ayar(monkeypatch)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    monkeypatch.setattr(ai, "cams_df", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("502")))
    idx23 = pd.date_range("2023-06-01", periods=24 * 10, freq="h", tz="UTC")
    df = pd.DataFrame({"ghi": 300.0, "temp_air": 25.0, "wind_speed_10m": 3.0}, index=idx23)
    monkeypatch.setattr(ai, "pvgis_df", lambda la, lo, y1, y2: df)
    md = ai.gecmis(37.7, 33.5, "2023-06-01", "2023-06-10")
    assert md.kaynak == "pvgis-sarah3" and "CAMS alınamadı: RuntimeError" in capsys.readouterr().out
    assert md.kunye["bilesenler"]["ghi"]["denenen"][1] == "cams:hata:RuntimeError"


# --- Elle plan (M2 öncesi altyapı) --------------------------------------------------------------------------------
def test_elle_sicaklik_era5_land_ruzgar_nasa(monkeypatch):
    _ayar(monkeypatch, cds_key="x")
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    _cams(monkeypatch)
    monkeypatch.setattr(ai, "_era5_land_sicaklik", lambda *a: pd.DataFrame({"temp_air": 18.0, "wind_speed_10m": 9.0}, index=IDX))
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: pd.DataFrame({"temp_air": 30.0, "wind_speed_10m": 4.0}, index=IDX))
    md = mm.getir(37.7, 33.5, BAS, BIT, plan=mm.Plan(temp="era5_land", wind="nasa_power"))
    assert float(md.temp_air.iloc[0]) == 18.0 and float(md.wind_speed_10m.iloc[0]) == 4.0   # bileşen bağımsız
    assert md.kunye["bilesenler"]["temp"]["kaynak"] == "era5_land" and md.kunye["bilesenler"]["wind"]["kaynak"] == "nasa_power"
    assert md.kunye["atif"] == ["cams", "era5_land", "nasa_power"] and "sıcaklık: era5_land / rüzgar: nasa_power" in md.nwp_model


def test_elle_kaynak_kapsamiyorsa_none(monkeypatch, capsys):
    _ayar(monkeypatch, cds_key="x")
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    _cams(monkeypatch)
    yarim = pd.DataFrame({"temp_air": 18.0, "wind_speed_10m": 1.0}, index=IDX[: len(IDX) // 2])
    monkeypatch.setattr(ai, "_era5_land_sicaklik", lambda *a: yarim)
    assert mm.getir(37.7, 33.5, BAS, BIT, plan=mm.Plan(temp="era5_land", wind="era5_land")) is None   # fail-closed
    assert "kapsamıyor" in capsys.readouterr().out


def test_elle_nwp_arsivi_uzerine_sicaklik_degisimi(monkeypatch):
    _ayar(monkeypatch)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: _md())
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: pd.DataFrame({"temp_air": 30.0, "wind_speed_10m": 4.0}, index=IDX))
    md = mm.getir(37.7, 33.5, BAS, BIT, plan=mm.Plan(temp="nasa_power"))
    assert md.kaynak == "nwp-arsiv" and float(md.temp_air.iloc[0]) == 30.0 and float(md.wind_speed_10m.iloc[0]) == 2.0
    assert md.kunye["bilesenler"]["wind"]["kaynak"] == "nwp_arsiv" and md.kunye["bilesenler"]["temp"]["kaynak"] == "nasa_power"
