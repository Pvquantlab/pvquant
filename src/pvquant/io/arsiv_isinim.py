"""v2.269 — Dalga 0: kalibrasyon/iklim için AÇIK arşiv ışınım yolu (Open-Meteo arşivinin yerine).

Sıra (kapsama yeterliyse ilk uyan kazanır; her sonuç MeteoData.kaynak ile etiketlenir):
  1. meteo_arsiv — kendi NWP koşularımızın ≤24 s öncülü saatleri ('servis meteosu'; eğitim = servis, kayma yok)
  2. CAMS Radiation (Copernicus, CC BY 4.0; ~2 gün gecikme — gözlem, sağlayıcı belgesinde yok; PVQUANT_CAMS_EMAIL kayıtlı e-posta ister)
  3. PVGIS-SARAH3 (JRC, CC BY 4.0; 2005–2023 saatlik; kayıt istemez) — yalnız 2023 sonuna kadar
  4. NASA POWER — ışınımı aylar gecikmeli gelir (NASA_GECIKME_GUN eşiği PVQuant seçimi); yalnız eski dönem ve son çare (kaba 1°)
Hiçbiri kapsamıyorsa None: çağıran dürüstçe hata verir ("CAMS e-postası tanımlayın ya da arşiv biriksin"),
sessizce Open-Meteo'ya dönmez (v2.270 ile kapatıldı).
08.12.2026 (M1): seçim mantığı `pvquant.io.meteo_motoru`'nda (kaynak kaydı + plan + çözücü + künye); bu modül adaptörleri barındırır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.config import get_settings

PVGIS_ILK_YIL, PVGIS_SON_YIL = 2005, 2023
NASA_GECIKME_GUN = 120


def _md(df: pd.DataFrame, lat: float, lon: float, kaynak: str, etiket: str, kunye: dict | None = None):
    from pvquant.io.meteo import MeteoData
    df = df.sort_index()
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    return MeteoData(ghi=df["ghi"].astype(float), temp_air=df["temp_air"].astype(float), wind_speed_10m=df["wind_speed_10m"].astype(float),
                     relative_humidity=None, cloud_cover=df["cloud_cover"] if "cloud_cover" in df else None,
                     latitude=float(lat), longitude=float(lon), timezone="UTC",
                     precipitation=df["precipitation"] if "precipitation" in df else None, snowfall=None,
                     kaynak=kaynak, nwp_model=etiket, kunye=kunye)


def pvgis_df(lat: float, lon: float, yil_bas: int, yil_son: int) -> pd.DataFrame:
    """PVGIS-SARAH3 saatlik, yatay düzlem (pvlib 0.15 kolonları: poa_direct = yatay direkt, poa_sky_diffuse = DHI).

    v2.382: PVGIS değerleri :09/:10 damgalı ANLIK değerlerdir (uydu tarama anı; Kıvanç 2'de 110 berrak günde
    açık-gök oranının saçılımı ofset 0'da en küçük, ±10 dk'da iki katı). Sözleşmemiz "damga = saatin başı,
    değer = [t, t+1 sa) ortalaması" olduğundan açık-gök endeksi (kt) ve yayılı oran dört çeyrek ortasına
    doğrusal taşınır, açık gökle (Ineichen) çarpılıp ortalanır; DNI saat ortası güneşinden türetilir.
    Eski yol anlık değeri saat başına yuvarlıyordu: güneşi saat ortasında hesaplayan tüketicilerle
    (forecast_7day v2.382, kayip_agaci) ~20 dk uyumsuzdu."""
    import pvlib
    yil_bas = max(yil_bas, PVGIS_ILK_YIL); yil_son = min(yil_son, PVGIS_SON_YIL)
    if yil_bas > yil_son:
        return pd.DataFrame()
    df, veritabani = _pvgis_cek(lat, lon, yil_bas, yil_son)
    an = pd.DatetimeIndex(df.index)
    if an.tz is None:
        an = an.tz_localize("UTC")
    bhi = df["poa_direct"].values.astype(float); dhi = df["poa_sky_diffuse"].values.astype(float)
    zemin = df["poa_ground_diffuse"].values.astype(float) if "poa_ground_diffuse" in df else 0.0
    ghi_an = np.clip(bhi + dhi + zemin, 0.0, None)
    konum = pvlib.location.Location(lat, lon)
    cs_an = konum.get_clearsky(an, model="ineichen")["ghi"].values
    kt = np.where(cs_an > 20.0, np.clip(ghi_an / np.where(cs_an > 20.0, cs_an, 1.0), 0.0, 1.3), 0.0)
    fd = np.where(ghi_an > 1.0, np.clip(dhi / np.where(ghi_an > 1.0, ghi_an, 1.0), 0.0, 1.0), 1.0)   # yayılı oran
    idx = pd.DatetimeIndex(an.floor("h").unique())
    q = idx.repeat(4) + pd.to_timedelta(np.tile([7.5, 22.5, 37.5, 52.5], len(idx)), unit="min")
    ns = lambda ix: pd.DatetimeIndex(ix).as_unit("ns").asi8      # pandas 2/3: birim us/s olabilir — ns'ye sabitle
    ktq = np.interp(ns(q), ns(an), kt); fdq = np.interp(ns(q), ns(an), fd)
    ghiq = ktq * konum.get_clearsky(q, model="ineichen")["ghi"].values
    out = pd.DataFrame(index=idx)
    out["ghi"] = np.clip(ghiq.reshape(-1, 4).mean(axis=1), 0.0, None)
    out["dhi"] = np.minimum((fdq * ghiq).reshape(-1, 4).mean(axis=1), out["ghi"].values)
    orta = idx + pd.Timedelta(minutes=30)
    sp = konum.get_solarposition(orta)
    cosz = np.clip(np.cos(np.radians(sp["apparent_zenith"].values)), 0.0872, None)
    out["dni"] = np.where(sp["apparent_elevation"].values > 2.0, (out["ghi"].values - out["dhi"].values) / cosz, 0.0)
    out["temp_air"] = np.interp(ns(orta), ns(an), df["temp_air"].values.astype(float))
    out["wind_speed_10m"] = np.interp(ns(orta), ns(an), df["wind_speed"].values.astype(float))
    out.attrs["kaynak"] = PVGIS_KAYNAK[veritabani]; out.attrs["etiket"] = PVGIS_ETIKET[veritabani]
    return out


PVGIS_KAYNAK = {"PVGIS-SARAH3": "pvgis-sarah3", "PVGIS-ERA5": "pvgis-era5"}
PVGIS_ETIKET = {"PVGIS-SARAH3": "PVGIS-SARAH3 (JRC)", "PVGIS-ERA5": "PVGIS-ERA5 (JRC; SARAH-3 kapsamı dışı)"}


def _pvgis_cek(lat: float, lon: float, yil_bas: int, yil_son: int):
    """v2.536 (04.11 canlı bulgusu): SARAH-3 Meteosat alanıyla sınırlı — alan dışındaki nokta için PVGIS «Location out of the spatial
    coverage … (PVGIS-ERA5)» döndürür; o zaman aynı çağrı PVGIS-ERA5 ile yinelenir (aynı sütunlar; damga saat ortası :30, kt taşıması
    bunu anlık örnek olarak doğru ele alır). Döner (df, veritabanı adı)."""
    import pvlib
    import requests
    ortak = dict(start=yil_bas, end=yil_son, components=True, surface_tilt=0, surface_azimuth=180, outputformat="json", map_variables=True)
    try:
        df, _ = pvlib.iotools.get_pvgis_hourly(lat, lon, raddatabase="PVGIS-SARAH3", **ortak)
        return df, "PVGIS-SARAH3"
    except requests.HTTPError as e:
        if "spatial coverage" not in str(e):
            raise
        print(f"[meteo][uyari] PVGIS-SARAH3 kapsam dışı ({lat}, {lon}) → PVGIS-ERA5")
        df, _ = pvlib.iotools.get_pvgis_hourly(lat, lon, raddatabase="PVGIS-ERA5", **ortak)
        return df, "PVGIS-ERA5"


def cams_df(lat: float, lon: float, start: str, end: str, email: str) -> pd.DataFrame:
    """CAMS radiation (uydu bulut düzeltmeli); sıcaklık/rüzgar vermez → NaN (kalibrasyon sıcaklığı NWP arşivinden tamamlanır)."""
    import pvlib
    df, _ = pvlib.iotools.get_cams(lat, lon, pd.Timestamp(start), pd.Timestamp(end), email, identifier="cams_radiation",
                                   time_step="1h", map_variables=True)
    out = pd.DataFrame({"ghi": df["ghi"], "dni": df["dni"], "dhi": df["dhi"]})
    out.index = pd.DatetimeIndex(out.index).floor("h")
    out["temp_air"] = np.nan; out["wind_speed_10m"] = np.nan
    return out


SICAKLIK_ASGARI_KAPSAMA = 0.8     # yedek sıcaklık/rüzgar serisi istenen aralığın en az bu oranını kapsamalı (aksi kaynak sayılmaz)
NASA_SICAKLIK_GECIKME_GUN = 7     # NASA POWER T2M/WS10M gecikmesi (ışınım için NASA_GECIKME_GUN ayrı); bitiş bu kadar geri çekilir


def _yedek_dizin(ad: str):
    from pvquant.io.acik_nwp import _dizin
    d = _dizin() / ad
    d.mkdir(parents=True, exist_ok=True)
    return d


def _era5_sicaklik(lat: float, lon: float, start: str, end: str) -> pd.DataFrame | None:
    """08.12: Copernicus CDS ERA5 (0,25°; ücretsiz, Copernicus lisansı, ticari ✓). Yalnız `cds_key` tanımlıysa ve `cdsapi` kuruluysa.
    Önbellek: nokta × yıl NetCDF (`<nwp_dizin>/era5/`); dosya varsa indirilmez (sınırlı istek: yalnız aralıktaki yıllar). Döner temp_air °C, wind m/s, UTC saatlik."""
    s = get_settings()
    if not getattr(s, "cds_key", None):
        return None
    try:
        from pvquant.ext.kaynak import era5
        from pvquant.io.acik_nwp import _nokta_anahtar
    except Exception:   # noqa: BLE001
        return None
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    la, lo = _nokta_anahtar(lat, lon)
    parcalar = []
    for yil in range(a.year, b.year + 1):
        dosya = _yedek_dizin("era5") / f"era5_{la}_{lo}_{yil}.nc"
        if not dosya.exists():
            era5.indir(dosya, float(la), float(lo), yil, yil, url=s.cds_url, key=s.cds_key)
        c = era5.oku(dosya, float(la), float(lo))
        parcalar.append(c.df[["temp_air", "wind_speed_10m"]])
    if not parcalar:
        return None
    out = pd.concat(parcalar).sort_index()
    out = out[~out.index.duplicated(keep="last")]
    return out.loc[str(a.date()):str(b.date())]


def _era5_land_sicaklik(lat: float, lon: float, start: str, end: str) -> pd.DataFrame | None:
    """08.12 M0: ERA5-Land ARCO nokta zaman serisi (0,1° kara; CDS anahtarı). Varsayılan zincirde YOK — yalnız elle plan ya da
    `tarihsel_sicaklik_yedegi=era5_land`. Nokta × aralık önbelleği (`<nwp_dizin>/era5_land/`). Döner temp_air °C, wind m/s, UTC saatlik."""
    s = get_settings()
    if not getattr(s, "cds_key", None):
        return None
    from pvquant.ext.kaynak import era5_land
    return era5_land.zaman_serisi(lat, lon, start, end, dizin=_yedek_dizin("era5_land"), url=s.cds_url, key=s.cds_key)


YEDEKLER = {"era5-cds": _era5_sicaklik, "era5-land": _era5_land_sicaklik}   # nasa-power / nwp-arsiv aşağıda tanımlanır (yedek_cerceve)


def yedek_cerceve(ad: str, lat: float, lon: float, start: str, end: str) -> pd.DataFrame | None:
    """M1 motoru için: adıyla sıcaklık/rüzgar çerçevesi (nwp-arsiv | era5-cds | era5-land | nasa-power). Modül öznitelikleri üzerinden
    çağırır (testler yamalayabilir). Bilinmeyen ad → ValueError."""
    if ad == "nwp-arsiv":
        from pvquant.io import acik_nwp
        try:
            md = acik_nwp.arsivden_gecmis(lat, lon, start, end, asgari_kapsama=0.0)
        except Exception:   # noqa: BLE001
            md = None
        return None if md is None else pd.DataFrame({"temp_air": md.temp_air, "wind_speed_10m": md.wind_speed_10m})
    if ad == "era5-cds":
        return _era5_sicaklik(lat, lon, start, end)
    if ad == "era5-land":
        return _era5_land_sicaklik(lat, lon, start, end)
    if ad == "nasa-power":
        return _nasa_sicaklik(lat, lon, start, end)
    raise ValueError(f"bilinmeyen sıcaklık yedeği: {ad}")


def _nasa_sicaklik(lat: float, lon: float, start: str, end: str) -> pd.DataFrame | None:
    """08.12: NASA POWER saatlik T2M/WS10M (MERRA-2, 0,5°×0,625°; hesap istemez; NASA veri politikası, ticari ✓). Bitiş bugün−7 g ile sınırlanır
    (gecikme); nokta × aralık CSV önbelleği (`<nwp_dizin>/nasa/`). Tek sınırlı HTTP isteği. Döner temp_air °C, wind m/s, UTC saatlik."""
    from pvquant.ext.kaynak import uydu_isinim
    from pvquant.io.acik_nwp import _nokta_anahtar
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    son = pd.Timestamp.now().normalize() - pd.Timedelta(days=NASA_SICAKLIK_GECIKME_GUN)
    b = min(b, son)
    if b < a:
        return None
    la, lo = _nokta_anahtar(lat, lon)
    dosya = _yedek_dizin("nasa") / f"nasa_sicaklik_{la}_{lo}_{a.date()}_{b.date()}.csv"
    if dosya.exists():
        out = pd.read_csv(dosya, index_col=0, parse_dates=True)
        out.index = pd.DatetimeIndex(out.index)
        out.index = out.index.tz_localize("UTC") if out.index.tz is None else out.index.tz_convert("UTC")
        return out
    c = uydu_isinim.nasa_power_saatlik(float(la), float(lo), a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d"))
    out = c.df[["temp_air", "wind_speed_10m"]].copy()
    out = out.replace(-999.0, np.nan)   # NASA dolgu değeri
    out.to_csv(dosya)
    return out


def _sicaklik_tamamla(df: pd.DataFrame, lat: float, lon: float, start: str, end: str) -> pd.DataFrame:
    """CAMS'ın vermediği sıcaklık/rüzgarı doldurur. Sıra: kendi NWP arşivi (kesim sonrası) → [08.12] yedek zinciri (`tarihsel_sicaklik_yedegi`:
    otomatik = ERA5 CDS (anahtar varsa) → NASA POWER; tek kaynak ya da kapalı) → kalanı NaN kalır (kalibrasyon NaN saatleri atar — uydurma yok).
    Künye: `df.attrs['sicaklik_kaynagi']` (nwp-arsiv | era5-cds | nasa-power | yok) ve kapsama oranı."""
    from pvquant.io import acik_nwp
    try:
        ars = acik_nwp.arsivden_gecmis(lat, lon, start, end, asgari_kapsama=0.0)
    except Exception:   # noqa: BLE001
        ars = None
    kaynaklar = []
    if ars is not None:
        once = df["temp_air"].isna().sum()
        df["temp_air"] = df["temp_air"].fillna(ars.temp_air.reindex(df.index))
        df["wind_speed_10m"] = df["wind_speed_10m"].fillna(ars.wind_speed_10m.reindex(df.index))
        if df["temp_air"].isna().sum() < once:
            kaynaklar.append("nwp-arsiv")
    eksik = float(df["temp_air"].isna().mean()) if len(df) else 0.0
    secim = getattr(get_settings(), "tarihsel_sicaklik_yedegi", "otomatik")
    if eksik > 0 and secim != "kapali":
        adaylar = [("era5-cds", _era5_sicaklik), ("nasa-power", _nasa_sicaklik)]   # otomatik: ERA5 → NASA (era5_land otomatikte YOK)
        if secim == "era5":
            adaylar = adaylar[:1]
        elif secim == "nasa_power":
            adaylar = adaylar[1:]
        elif secim == "era5_land":   # 08.12 M0: yalnız açık seçimle
            adaylar = [("era5-land", _era5_land_sicaklik)]
        for ad, fn in adaylar:
            try:
                ek = fn(lat, lon, start, end)
            except Exception as e:   # noqa: BLE001 — bir yedek düşerse sıradaki denenir; sebep günlüğe
                print(f"[meteo][uyari] sıcaklık yedeği {ad} alınamadı: {type(e).__name__}: {e}")
                ek = None
            if ek is None or ek.empty:
                continue
            ek.index = ek.index.tz_localize("UTC") if ek.index.tz is None else ek.index.tz_convert("UTC")
            hedef = df.index[df["temp_air"].isna()]
            kapsama = float(ek["temp_air"].reindex(hedef).notna().mean()) if len(hedef) else 1.0
            if kapsama < SICAKLIK_ASGARI_KAPSAMA:
                print(f"[meteo][uyari] sıcaklık yedeği {ad} kapsaması %{kapsama*100:.0f} < %{SICAKLIK_ASGARI_KAPSAMA*100:.0f}; atlandı")
                continue
            df["temp_air"] = df["temp_air"].fillna(ek["temp_air"].reindex(df.index))
            df["wind_speed_10m"] = df["wind_speed_10m"].fillna(ek["wind_speed_10m"].reindex(df.index))
            kaynaklar.append(ad)
            break
    df.attrs["sicaklik_kaynagi"] = "+".join(kaynaklar) if kaynaklar else "yok"
    df.attrs["sicaklik_kapsama"] = round(float(df["temp_air"].notna().mean()), 3) if len(df) else None
    return df


def gecmis(lat: float, lon: float, start_date: str, end_date: str, asgari_kapsama: float = 0.9):
    """Kalibrasyon dönemi meteosu; kaynak sırası modül başlığında. Kapsama yetersizse None.
    08.12.2026 (M1): çözümleme `pvquant.io.meteo_motoru.getir` — otomatik plan bu modülün eski sırası ve kapılarıyla BİREBİR
    (adaptörler aynı modül özniteliklerinden çağrılır); fark yalnız dönen MeteoData.kunye (yapısal künye) alanıdır."""
    from pvquant.io import meteo_motoru
    return meteo_motoru.getir(lat, lon, start_date, end_date, plan=None, asgari_kapsama=asgari_kapsama)


def iklim_serisi(lat: float, lon: float, yil_sayisi: int = 20) -> tuple[pd.DataFrame, int, int]:
    """Aylık iklim beklentisi için uzun saatlik GHI: PVGIS-SARAH3 (2005–2023). Döner (df, ilk_yil, son_yil)."""
    son = PVGIS_SON_YIL
    ilk = max(PVGIS_ILK_YIL, son - yil_sayisi + 1)
    df = pvgis_df(lat, lon, ilk, son)
    return df, ilk, son
