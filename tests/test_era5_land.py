"""M0 (08.12.2026): ERA5-Land ARCO adaptörü — istek gövdesi, zip/NetCDF ayrıştırma (birim/UTC), önbellek; ağa gitmez (sahte cdsapi)."""
from __future__ import annotations

import sys
import types
import zipfile

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from pvquant.ext.kaynak import era5_land


def _nc(yol, idx, **degiskenler):
    ds = xr.Dataset({k: ("valid_time", np.asarray(v, dtype="float32")) for k, v in degiskenler.items()},
                    coords={"valid_time": idx.tz_localize(None), "latitude": 37.7, "longitude": 33.5})
    ds.to_netcdf(yol)


def _zip_olustur(dizin, idx):
    a, b = dizin / "sic.nc", dizin / "ruz.nc"
    _nc(a, idx, t2m=273.15 + np.linspace(10, 20, len(idx)))
    _nc(b, idx, u10=np.full(len(idx), 3.0), v10=np.full(len(idx), 4.0))
    z = dizin / "era5land.nc"
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(a, "era5land-2m-temperature.nc")
        zf.write(b, "era5land-wind.nc")
    return z


def test_istek_govdesi():
    i = era5_land.istek(37.70, 33.50, "2025-06-15", "2025-06-16")
    assert i["variable"] == list(era5_land.DEGISKENLER) and i["location"] == {"longitude": 33.5, "latitude": 37.7}
    assert i["date"] == ["2025-06-15/2025-06-16"] and i["data_format"] == "netcdf"


def test_oku_zip_birim_utc_ruzgar(tmp_path):
    idx = pd.date_range("2025-06-15", periods=24, freq="h", tz="UTC")
    df = era5_land.oku(_zip_olustur(tmp_path, idx), 37.7, 33.5)
    assert len(df) == 24 and str(df.index.tz) == "UTC" and df.index[0] == idx[0]
    assert abs(df["temp_air"].iloc[0] - 10.0) < 1e-3 and abs(df["temp_air"].iloc[-1] - 20.0) < 1e-3   # K → °C
    assert np.allclose(df["wind_speed_10m"], 5.0)   # √(3²+4²)
    assert df.attrs["kaynak"] == "era5_land" and df.attrs["atif"].startswith("ERA5-Land") and (df.attrs["latitude"], df.attrs["longitude"]) == (37.7, 33.5)


def test_zaman_serisi_onbellek_ve_anahtar(tmp_path, monkeypatch):
    idx = pd.date_range("2025-06-15", periods=24, freq="h", tz="UTC")
    kayit: dict = {}
    mod = types.ModuleType("cdsapi")

    class Client:
        def __init__(self, url=None, key=None, **k):
            kayit["url"], kayit["key"] = url, key

        def retrieve(self, dataset, istek, hedef):
            kayit["dataset"], kayit["istek"] = dataset, istek
            kayit["n"] = kayit.get("n", 0) + 1
            import shutil
            shutil.copy(_zip_olustur(tmp_path / "kaynak", idx), hedef)
    mod.Client = Client
    (tmp_path / "kaynak").mkdir()
    monkeypatch.setitem(sys.modules, "cdsapi", mod)
    df1 = era5_land.zaman_serisi(37.7, 33.5, "2025-06-15", "2025-06-15", dizin=tmp_path / "cache", url="https://cds.climate.copernicus.eu/api", key="GIZLI")
    df2 = era5_land.zaman_serisi(37.7, 33.5, "2025-06-15", "2025-06-15", dizin=tmp_path / "cache", url="https://cds.climate.copernicus.eu/api", key="GIZLI")
    assert kayit["n"] == 1 and kayit["dataset"] == era5_land.DATASET and kayit["key"] == "GIZLI"
    assert kayit["istek"]["location"] == {"longitude": 33.5, "latitude": 37.7}
    assert len(df1) == 24 and df1.equals(df2) and list(df1.columns) == ["temp_air", "wind_speed_10m"]


def test_arsiv_isinim_era5_land_yalniz_elle(monkeypatch):
    """Otomatik yedek zinciri era5_land'i ÇAĞIRMAZ (varsayılan kapalı); yalnız tarihsel_sicaklik_yedegi=era5_land ile."""
    from types import SimpleNamespace

    from pvquant.io import acik_nwp
    from pvquant.io import arsiv_isinim as ai
    idx = pd.date_range("2025-06-15", periods=24, freq="h", tz="UTC")
    df = pd.DataFrame({"ghi": 100.0, "temp_air": np.nan, "wind_speed_10m": np.nan}, index=idx)
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    cagri: list = []
    monkeypatch.setattr(ai, "_era5_sicaklik", lambda *a: cagri.append("era5") or None)
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: cagri.append("nasa") or pd.DataFrame({"temp_air": 20.0, "wind_speed_10m": 2.0}, index=idx))
    monkeypatch.setattr(ai, "_era5_land_sicaklik", lambda *a: cagri.append("land") or pd.DataFrame({"temp_air": 21.0, "wind_speed_10m": 3.0}, index=idx))
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(tarihsel_sicaklik_yedegi="otomatik", cds_key=None, nwp_dizin="var/nwp"))
    out = ai._sicaklik_tamamla(df.copy(), 37.7, 33.5, "2025-06-15", "2025-06-15")
    assert cagri == ["era5", "nasa"] and out.attrs["sicaklik_kaynagi"] == "nasa-power"
    cagri.clear()
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(tarihsel_sicaklik_yedegi="era5_land", cds_key="x", nwp_dizin="var/nwp"))
    out = ai._sicaklik_tamamla(df.copy(), 37.7, 33.5, "2025-06-15", "2025-06-15")
    assert cagri == ["land"] and out.attrs["sicaklik_kaynagi"] == "era5-land" and float(out["temp_air"].iloc[0]) == 21.0


def test_era5_land_sicaklik_anahtarsiz_none(monkeypatch):
    from types import SimpleNamespace

    from pvquant.io import arsiv_isinim as ai
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(cds_key=None))
    assert ai._era5_land_sicaklik(37.7, 33.5, "2025-06-15", "2025-06-15") is None


def test_plan_era5_land_dogrulama():
    from pvquant.io.meteo_motoru import Plan
    Plan(temp="era5_land", wind="era5_land").dogrula()
    with pytest.raises(ValueError):
        Plan(ghi="era5_land").dogrula()   # ışınım vermez


def test_era5_nokta_serisi_dataset_ve_onek(tmp_path, monkeypatch):
    """M2 ERA5 düzeltmesi: `_era5_sicaklik` artık tek-seviye NOKTA serisi (dataset/onek/kaynak parametreleri), alan×yıl isteği yok."""
    from types import SimpleNamespace

    from pvquant.io import arsiv_isinim as ai
    idx = pd.date_range("2025-06-15", periods=24, freq="h", tz="UTC")
    kayit: dict = {}
    mod = types.ModuleType("cdsapi")

    class Client:
        def __init__(self, url=None, key=None, **k):
            kayit["key"] = key

        def retrieve(self, dataset, istek, hedef):
            kayit["dataset"], kayit["istek"] = dataset, istek
            _nc(hedef, idx, t2m=np.full(24, 278.15), u10=np.zeros(24), v10=np.full(24, 2.0))
    mod.Client = Client
    monkeypatch.setitem(sys.modules, "cdsapi", mod)
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(cds_key="GIZLI", cds_url="https://cds.climate.copernicus.eu/api"))
    monkeypatch.setattr(ai, "_yedek_dizin", lambda ad: (tmp_path / ad).mkdir(parents=True, exist_ok=True) or (tmp_path / ad))
    df = ai._era5_sicaklik(37.7, 33.5, "2025-06-15", "2025-06-15")
    assert kayit["dataset"] == era5_land.DATASET_ERA5 and kayit["key"] == "GIZLI"
    assert kayit["istek"]["location"] == {"longitude": 33.5, "latitude": 37.7} and "year" not in kayit["istek"]   # alan/yıl isteği yok
    assert len(df) == 24 and abs(float(df["temp_air"].iloc[0]) - 5.0) < 1e-3 and abs(float(df["wind_speed_10m"].iloc[0]) - 2.0) < 1e-3
    assert df.attrs["kaynak"] == "era5" and (tmp_path / "era5" / "era5ts_37.7_33.5_2025-06-15_2025-06-15.nc").exists()
