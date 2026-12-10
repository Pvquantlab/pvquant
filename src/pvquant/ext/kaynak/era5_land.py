"""ERA5-Land ARCO zaman serisi (Copernicus CDS, `reanalysis-era5-land-timeseries`) — M0 (08.12.2026).

Nokta + tarih aralığı isteği (alan/yıl NetCDF gerekmez); 0,1° kara gridi; 1950→; ~5 gün gecikme. Yanıt: zip içinde değişken grubu
başına NetCDF (sıcaklık, rüzgar) ya da tek NetCDF. Çıktı sözleşmesi: saatlik UTC, temp_air °C (K−273,15), wind_speed_10m m/s (√(u²+v²)).
Lisans/atıf: `atif.KAYNAKLAR["era5_land"]` (Copernicus, CC BY 4.0). Anahtar `cds_key` (sır; hiçbir çıktıya yazılmaz).
Varsayılan KAPALI: yalnız elle plan (`meteo_motoru.Plan(temp="era5_land")`) ya da `tarihsel_sicaklik_yedegi=era5_land` ile.
Doğrulama 08.12 05:25: Karapınar 2025-06-15 → 24 h UTC, 15,7…26,5 °C, rüzgar ≤5,2 m/s, kapsama 1,0, ~24 s.
Not: ERA5-Land 10 m rüzgarı ERA5 zorlamasından türetilir (bağımsız ürün değildir); üstünlük iddiası yok (karşılaştırma M3).
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .atif import KAYNAKLAR
from .ortak import ruzgar_hizi

DATASET = "reanalysis-era5-land-timeseries"
DATASET_ERA5 = "reanalysis-era5-single-levels-timeseries"   # 08.12 M2: ERA5 tek-seviye NOKTA serisi (alan/yıl isteği CDS maliyet sınırına takılıyordu)
DEGISKENLER = ("2m_temperature", "10m_u_component_of_wind", "10m_v_component_of_wind")


def istek(lat: float, lon: float, start: str, end: str, degiskenler=DEGISKENLER) -> dict:
    """SAF: CDS istek gövdesi (test edilir)."""
    a, b = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    return {"variable": list(degiskenler), "location": {"longitude": round(float(lon), 4), "latitude": round(float(lat), 4)},
            "date": [f"{a}/{b}"], "data_format": "netcdf"}


def indir(hedef: str | Path, lat: float, lon: float, start: str, end: str, degiskenler=DEGISKENLER,
          url: str | None = None, key: str | None = None, dataset: str = DATASET) -> Path:
    """Tek sınırlı istek; `url`/`key` verilirse ~/.cdsapirc yerine kullanılır (anahtar yazdırılmaz)."""
    try:
        import cdsapi
    except ImportError as e:  # pragma: no cover
        raise ImportError("pip install cdsapi") from e
    hedef = Path(hedef)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    istemci = cdsapi.Client(url=url, key=key, quiet=True, progress=False) if (url and key) else cdsapi.Client(quiet=True, progress=False)
    istemci.retrieve(dataset, istek(lat, lon, start, end, degiskenler), str(hedef))
    return hedef


def _parcalar(dosya: Path) -> list[Path]:
    """Zip ise açar (yanında `<ad>_parcalar/`), NetCDF üyelerini döner; değilse dosyanın kendisi."""
    if zipfile.is_zipfile(dosya):
        hedef = dosya.with_name(dosya.stem + "_parcalar")
        hedef.mkdir(exist_ok=True)
        with zipfile.ZipFile(dosya) as z:
            adlar = [n for n in z.namelist() if n.endswith(".nc")]
            z.extractall(hedef, members=adlar)
        return sorted(hedef / n for n in adlar)
    return [dosya]


def oku(dosya: str | Path, lat: float, lon: float, kaynak: str = "era5_land") -> pd.DataFrame:
    """Zip/NetCDF → DataFrame(temp_air °C, wind_speed_10m m/s; saatlik UTC); `attrs`: kaynak="era5_land", latitude/longitude (yanıtın değeri),
    atif=KAYNAKLAR["era5_land"].ad. (MeteoCerceve ışınım şart koşar; bu adaptör yalnız sıcaklık/rüzgar verir.)"""
    try:
        import xarray as xr
    except ImportError as e:  # pragma: no cover
        raise ImportError("pip install xarray netCDF4") from e
    parcalar = _parcalar(Path(dosya))
    dsler = [xr.open_dataset(p) for p in parcalar]
    ds = xr.merge(dsler, compat="override", join="outer") if len(dsler) > 1 else dsler[0]
    zaman = "valid_time" if "valid_time" in ds.coords else "time"
    idx = pd.DatetimeIndex(pd.to_datetime(ds[zaman].values))
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    sq = lambda ad: np.asarray(ds[ad].values, dtype=float).squeeze()   # noqa: E731
    df = pd.DataFrame(index=idx)
    df["temp_air"] = sq("t2m") - 273.15
    df["wind_speed_10m"] = ruzgar_hizi(pd.Series(sq("u10"), index=idx), pd.Series(sq("v10"), index=idx)).values
    df = df[~df.index.duplicated(keep="last")].sort_index()
    la = float(ds["latitude"].values.squeeze()) if "latitude" in ds.coords else float(lat)
    lo = float(ds["longitude"].values.squeeze()) if "longitude" in ds.coords else float(lon)
    for d in dsler:
        d.close()
    df.attrs.update(kaynak=kaynak, latitude=la, longitude=lo, atif=KAYNAKLAR[kaynak].ad)
    return df


def zaman_serisi(lat: float, lon: float, start: str, end: str, *, dizin: str | Path, url: str | None = None, key: str | None = None,
                 dataset: str = DATASET, kaynak: str = "era5_land", onek: str = "era5land") -> pd.DataFrame:
    """Nokta × aralık önbelleği (`<dizin>/<onek>_<la>_<lo>_<a>_<b>.nc`); dosya varsa indirilmez. Döner temp_air/wind_speed_10m, UTC saatlik.
    `dataset/kaynak/onek`: ERA5-Land (varsayılan) ya da ERA5 tek-seviye nokta serisi (DATASET_ERA5, kaynak "era5", onek "era5ts")."""
    a, b = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    la, lo = round(float(lat), 3), round(float(lon), 3)
    dosya = Path(dizin) / f"{onek}_{la}_{lo}_{a}_{b}.nc"
    if not dosya.exists():
        indir(dosya, la, lo, str(a), str(b), url=url, key=key, dataset=dataset)
    df = oku(dosya, la, lo, kaynak=kaynak)
    out = df.loc[str(a):str(b)]
    out.attrs.update(df.attrs)
    return out
