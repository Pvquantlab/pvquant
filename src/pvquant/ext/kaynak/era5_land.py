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
# 17.12.2026 — yağış ve kar (Kimber kirlenme / NREL kar modelleri için), FABLE_HANDOFF §43–§44.
# Veri seti: reanalysis-era5-land-timeseries (ARCO) `total_precipitation` (tp) ve `snowfall` (sf). SÖZLEŞME (PUG, ECMWF Confluence
# 536218894, son değişiklik 09.11.2026, Tablo 2 ve 8; CDS formu «Total precipitation (de-accumulated)», «Snowfall (de-accumulated)»):
# ARCO üretiminde birikimli değişkenler zaten SAATLİK miktara de-akümüle edilmiştir (24 saatlik dönem; dönemin ilk örneği olduğu gibi
# bırakılır) → istemci tarafında YENİDEN fark alınmaz (fcdf4cd'deki çift de-akümülasyon 17.12 düzeltildi). Birim: m su eşdeğeri/saat.
# tp donmuş yağışı da içerir → sıvı yağmur = tp − sf (≥0). sf su eşdeğeridir; NREL kar modeli TAZE KAR DERİNLİĞİ (cm/saat) bekler →
# yoğunluk varsayımıyla dönüştürülür (KAR_YOGUNLUGU_KG_M3, ρ=100 kg/m³ ⇒ 1 mm su eşdeğeri = 1,0 cm taze kar; literatürde 50–150).
# Varsayım künyede yazılır; su eşdeğeri ile derinlik hiçbir yerde birebir eşitlenmez. Eksik değer (NaN) sıfırla karıştırılmaz;
# geçerli sıfır korunur. Tam ERA5-Land (saatlik, NetCDF alan) veri seti BİRİKİMLİDİR — bu adaptör onu desteklemez (dataset sabit).
DEGISKENLER_YAGIS = ("total_precipitation", "snowfall")
KAR_YOGUNLUGU_KG_M3 = 100.0
SU_YOGUNLUGU_KG_M3 = 1000.0
YAGIS_ISLEME_SURUMU = "arco-saatlik-v3"   # v1 (fcdf4cd) çift fark; v2 (1b4f7fb) aralık SONU etiketi; v3 (§48) aralık BAŞI — künye/attrs taşır
DAMGA_SOZLESMESI = "aralik_basi"            # PVQuant çerçevesi: damga = aralığın başı, değer [t, t+Δt) (era5.py ssrd, Open-Meteo ghi ile aynı)


def saatlik_miktar(s: pd.Series) -> pd.Series:
    """SAF. ARCO zaten saatlik de-akümüle seriyi olduğu gibi alır: fark YOK, gece yarısı özel durumu YOK. Yalnız sayısal gürültü
    (küçük negatif) 0'a kırpılır; NaN korunur (eksik ≠ sıfır)."""
    s = pd.to_numeric(s, errors="coerce").sort_index()
    return s.clip(lower=0.0).where(s.notna())


def yagmur_ve_kar(tp_m: pd.Series, sf_m: pd.Series) -> pd.DataFrame:
    """SAF. Saatlik tp ve sf [m su eşdeğeri/saat] → precipitation (sıvı yağmur, mm/saat) ve snowfall (taze kar, cm/saat).
    rain = max(tp − sf, 0); snow_cm = sf_mm_we × (ρ_su/ρ_kar) / 10. Girdisi NaN olan saat NaN kalır; sıfır geçerli değerdir."""
    tp_mm, sf_mm = tp_m * 1000.0, sf_m * 1000.0
    yagmur = (tp_mm - sf_mm).clip(lower=0.0).where(tp_mm.notna() & sf_mm.notna())
    kar_cm = (sf_mm * (SU_YOGUNLUGU_KG_M3 / KAR_YOGUNLUGU_KG_M3) / 10.0).where(sf_mm.notna())
    return pd.DataFrame({"precipitation": yagmur, "snowfall": kar_cm})


def oku_yagis_kar(dosya: str | Path) -> pd.DataFrame:
    """Zip/NetCDF (tp, sf; m su eşdeğeri, ARCO saatlik) → DataFrame(precipitation mm/saat, snowfall cm/saat; saatlik UTC).
    attrs: kaynak, atif, varsayim, isleme_surumu. Fark alınmaz (bkz. modül notu)."""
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
    tp = tp[~tp.index.duplicated(keep="last")]; sf = sf[~sf.index.duplicated(keep="last")]
    df = yagmur_ve_kar(saatlik_miktar(tp), saatlik_miktar(sf))
    # §48 (17.12.2026): ERA5-Land tp/sf(t) = (t−1 sa, t] toplamı (aralık SONU). PVQuant sözleşmesi aralık BAŞI → damga TAM BİR KEZ, burada,
    # bir saat geri alınır (era5.py ssrd ile aynı kural). Kaydırma yalnız bu fonksiyonda; attrs damga_sozlesmesi="aralik_basi" ikinci kaydırmayı önler.
    adim = pd.Series(df.index).diff().dropna().median() if len(df) > 1 else pd.Timedelta(hours=1)
    df.index = df.index - adim
    df.attrs.update(kaynak="era5_land", atif=KAYNAKLAR["era5_land"].ad, isleme_surumu=YAGIS_ISLEME_SURUMU, damga_sozlesmesi=DAMGA_SOZLESMESI,
                    ham_damga="aralik_sonu", kaydirma_saat=-round(adim.total_seconds() / 3600, 4),
                    kar_yogunlugu_kg_m3=KAR_YOGUNLUGU_KG_M3,
                    varsayim=f"ARCO saatlik de-akümüle girdi (fark alınmadı); damga aralık sonundan başına −{adim.total_seconds() / 3600:g} sa; "
                             f"kar derinliği: su eşdeğeri × ρ_su/ρ_kar (ρ_kar={KAR_YOGUNLUGU_KG_M3:.0f} kg/m³ ⇒ 1 mm = {SU_YOGUNLUGU_KG_M3 / KAR_YOGUNLUGU_KG_M3 / 10:.1f} cm); yağmur = tp − sf")
    return df


def yagis_kar_serisi(lat: float, lon: float, start: str, end: str, *, dizin: str | Path, url: str | None = None, key: str | None = None) -> pd.DataFrame:
    """Nokta × aralık HAM önbelleği (`<dizin>/era5land_yk2_<la>_<lo>_<a>_<b>.nc`; sıcaklık/rüzgar önbelleğinden ve v1 (`era5land_yk_`) adından AYRI).
    Ham CDS yanıtı v2'den beri aynı sözleşme (ARCO saatlik, aralık sonu) → dosya yeniden kullanılır; işleme (fark yok, −Δt etiket, birim) her okumada
    yeniden yapılır, işlenmiş çıktı diske yazılmaz → bayat işlenmiş önbellek yok; `attrs.isleme_surumu` tüketiciye sürümü söyler. Tek CDS isteği."""
    a, b = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    la, lo = round(float(lat), 3), round(float(lon), 3)
    dosya = Path(dizin) / f"era5land_yk2_{la}_{lo}_{a}_{b}.nc"
    if not dosya.exists():
        indir(dosya, la, lo, str(a), str(b), degiskenler=DEGISKENLER_YAGIS, url=url, key=key, dataset=DATASET)
    df = oku_yagis_kar(dosya)
    out = df.loc[str(a):str(b)]            # aralık başı etiketiyle: a 00:00 … b 23:00 − Δt (b günü son saati bir sonraki günün 00 UTC damgasını gerektirir)
    out.attrs.update(df.attrs)
    return out
