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


# ---------------------------------------------------------------------------------------------------------------------------
# 17.12.2026 — yağış ve kar (Kimber kirlenme / NREL kar modelleri için), FABLE_HANDOFF §43.
# Veri seti: reanalysis-era5-land-timeseries `total_precipitation` (tp) ve `snowfall` (sf). Birim: m su eşdeğeri; ERA5-Land'de
# saatlik değerler o günün 00 UTC'sinden itibaren BİRİKİMLİDİR (00 UTC adımı önceki günün 24 saatlik toplamıdır) → saatlik
# miktar = ardışık fark; 01 UTC adımı ham değerin kendisidir. tp donmuş yağışı da içerir → sıvı yağmur = tp − sf (≥0).
# sf su eşdeğeridir; NREL kar modeli TAZE KAR DERİNLİĞİ (cm/saat) bekler → yoğunluk varsayımıyla dönüştürülür (KAR_YOGUNLUGU_KG_M3,
# ρ=100 kg/m³ ⇒ 1 mm su eşdeğeri = 1,0 cm taze kar; literatürde 50–150 kg/m³). Varsayım künyede yazılır; su eşdeğeri ile derinlik
# hiçbir yerde birebir eşitlenmez. Eksik değer (NaN) sıfırla karıştırılmaz.
DEGISKENLER_YAGIS = ("total_precipitation", "snowfall")
KAR_YOGUNLUGU_KG_M3 = 100.0
SU_YOGUNLUGU_KG_M3 = 1000.0


def de_akumule(s: pd.Series) -> pd.Series:
    """SAF. ERA5-Land günlük birikimli (00 UTC'den) seriden saatlik miktar. 01 UTC adımı ham değer; diğer adımlar ardışık fark;
    serinin ilk adımı (fark tanımsız) 01 UTC değilse NaN kalır (eksik ≠ sıfır). Negatif sayısal gürültü 0'a kırpılır."""
    s = s.sort_index()
    saat = pd.Index(s.index.hour)
    fark = s.diff()
    out = pd.Series(np.where(saat == 1, s.values, fark.values), index=s.index, dtype=float)
    return out.clip(lower=0.0).where(out.notna())


def yagmur_ve_kar(tp_m: pd.Series, sf_m: pd.Series) -> pd.DataFrame:
    """SAF. Saatlik (de-akümüle edilmiş) tp ve sf [m su eşdeğeri] → precipitation (sıvı yağmur, mm/saat) ve snowfall (taze kar, cm/saat).
    rain = max(tp − sf, 0); snow_cm = sf_mm_we × (ρ_su/ρ_kar) / 10. Girdisi NaN olan saat NaN kalır."""
    tp_mm, sf_mm = tp_m * 1000.0, sf_m * 1000.0
    yagmur = (tp_mm - sf_mm).clip(lower=0.0).where(tp_mm.notna() & sf_mm.notna())
    kar_cm = (sf_mm * (SU_YOGUNLUGU_KG_M3 / KAR_YOGUNLUGU_KG_M3) / 10.0).where(sf_mm.notna())
    return pd.DataFrame({"precipitation": yagmur, "snowfall": kar_cm})


def oku_yagis_kar(dosya: str | Path) -> pd.DataFrame:
    """Zip/NetCDF (tp, sf; m, günlük birikimli) → DataFrame(precipitation mm/saat, snowfall cm/saat; saatlik UTC). attrs: kaynak, varsayım."""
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
    sq = lambda ad: pd.Series(np.asarray(ds[ad].values, dtype=float).squeeze(), index=idx)   # noqa: E731
    eksik = [ad for ad in ("tp", "sf") if ad not in ds]
    for d in dsler:
        d.close()
    if eksik:
        raise ValueError(f"ERA5-Land yanıtında değişken yok: {eksik} (tp/sf bekleniyordu)")
    tp, sf = sq("tp"), sq("sf")
    tp = tp[~tp.index.duplicated(keep="last")].sort_index(); sf = sf[~sf.index.duplicated(keep="last")].sort_index()
    df = yagmur_ve_kar(de_akumule(tp), de_akumule(sf))
    df.attrs.update(kaynak="era5_land", atif=KAYNAKLAR["era5_land"].ad,
                    varsayim=f"kar derinliği: su eşdeğeri × ρ_su/ρ_kar (ρ_kar={KAR_YOGUNLUGU_KG_M3:.0f} kg/m³ ⇒ 1 mm = {SU_YOGUNLUGU_KG_M3 / KAR_YOGUNLUGU_KG_M3 / 10:.1f} cm); yağmur = tp − sf")
    return df


def yagis_kar_serisi(lat: float, lon: float, start: str, end: str, *, dizin: str | Path, url: str | None = None, key: str | None = None) -> pd.DataFrame:
    """Nokta × aralık önbelleği (`<dizin>/era5land_yk_<la>_<lo>_<a>_<b>.nc`; sıcaklık/rüzgar önbelleğinden AYRI anahtar). Tek CDS isteği."""
    a, b = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    la, lo = round(float(lat), 3), round(float(lon), 3)
    dosya = Path(dizin) / f"era5land_yk_{la}_{lo}_{a}_{b}.nc"
    if not dosya.exists():
        indir(dosya, la, lo, str(a), str(b), degiskenler=DEGISKENLER_YAGIS, url=url, key=key, dataset=DATASET)
    df = oku_yagis_kar(dosya)
    out = df.loc[str(a):str(b)]
    out.attrs.update(df.attrs)
    return out
