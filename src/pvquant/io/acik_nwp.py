"""v2.268 — Dalga 0: açık kaynak NWP yolu (ECMWF Open Data IFS + DWD ICON-EU), koşu arşivi.

Ücretsiz Open-Meteo katmanı ticari üründe uyumluluk borcuydu; profesyonel abonelik reddedildi (6 Eyl 2026).
Bu modül aynı MeteoData sözleşmesini iki CC BY 4.0 kaynaktan üretir:
  • ECMWF IFS (0.25°, 15 gün; 0–144 s 3 saatlik, sonra 6 saatlik) — ssrd/2t/10u/10v/tcc/tp
  • ICON-EU (0.0625°, +120 s saatlik; Türkiye alan içinde) — aswdir_s/aswdifd_s/t_2m/u_10m/v_10m/clct
Harman: örtüşen saatlerde gök açıklığı endeksi (kt) uzayında eşit ağırlık (pvquant.ext.kaynak.harman);
ICON'un bitiminden sonra yalnız ECMWF. Yağış ECMWF'den (tp). Kar yağışı açık veride yok → None (kar modeli
'—'). GRIB'ler ham hâlde tutulmaz (koşu başına yüz MB'lar): nokta serileri `meteo_arsiv` tablosuna yazılır,
GRIB'ler son `nwp_kosu_tut` koşu dışında silinir. Arşiv aynı zamanda eğitim/servis kayma denetiminin ve
kalibrasyonun (v2.269) 'servis meteosu' kaynağıdır — eğitim ve servis aynı NWP'den beslenir.
Bağımlılık: ecmwf-opendata, xarray, cfgrib, eccodes (pip; eccodes wheel'i kütüphaneyi bindirir).
Çekirdek modele DOKUNMAZ; yalnız meteoroloji girdisi üretir (KIRMIZI ÇİZGİ).
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from pvquant.config import get_settings

KAYNAK = "acik-nwp"                      # forecast_runs.meteo_source metni
KAYNAK_ETIKET = "ECMWF IFS + ICON-EU + GFS"   # nwp_model alanı (v2.277: üç model, kt-uzayında eşit ağırlık)
ECMWF_PARAM = ["ssrd", "2t", "2d", "10u", "10v", "tcc", "tp"]   # v2.274: 2d → bağıl nem (spektral terim)
ECMWF_ADIMLAR = list(range(0, 145, 3)) + list(range(150, 361, 6))
KOLONLAR = ["ghi", "dni", "dhi", "temp_air", "wind_speed_10m", "cloud_cover", "precipitation", "relative_humidity"]


def bagil_nem(t_c, td_c):
    """Magnus (Alduchov-Eskridge): T ve çiy noktası (°C) → bağıl nem (%), 0–100."""
    e = lambda x: np.exp(17.625 * x / (243.04 + x))
    return np.clip(100.0 * e(np.asarray(td_c, dtype=float)) / e(np.asarray(t_c, dtype=float)), 0.0, 100.0)


def uye_saklama_gun() -> int:
    """G5-P3: meteo_uye saklama süresi (gün), Settings.meteo_uye_saklama_gun; geçersiz/0 → 45 (eski sabit). SAF (ayar okur)."""
    from pvquant.config import get_settings
    try:
        g = int(getattr(get_settings(), "meteo_uye_saklama_gun", 45) or 45)
    except (TypeError, ValueError):
        g = 45
    return g if g >= 1 else 45


def _nokta_anahtar(lat: float, lon: float) -> tuple[float, float]:
    return round(float(lat), 3), round(float(lon), 3)


def _dizin() -> Path:
    d = Path(get_settings().nwp_dizin); d.mkdir(parents=True, exist_ok=True); return d


# ----------------------------------------------------------------------------- ECMWF ---------------------------
def ecmwf_indir(dizin: Path | None = None, kosu: pd.Timestamp | None = None) -> tuple[Path, pd.Timestamp]:
    """Son (ya da verilen) IFS koşusunun ihtiyaç duyulan alanlarını indirir; dosya varsa yeniden indirmez."""
    from ecmwf.opendata import Client
    dizin = dizin or _dizin()
    c = Client(source="ecmwf", model="ifs")
    istek = dict(param=ECMWF_PARAM, step=ECMWF_ADIMLAR, type="fc", stream="oper")
    if kosu is None:
        kosu = pd.Timestamp(c.latest(**istek))
    kosu = kosu.tz_localize("UTC") if kosu.tz is None else kosu.tz_convert("UTC")
    dosya = dizin / f"ecmwf_ifs_{kosu.strftime('%Y%m%d%H')}.grib2"
    gecici = dosya.with_suffix(".part")
    _baskasi_indiriyorsa_bekle(dosya, gecici)
    if not dosya.exists():
        c.retrieve(target=str(gecici), date=kosu.strftime("%Y%m%d"), time=int(kosu.hour), **istek)
        gecici.rename(dosya)
    return dosya, kosu


def _baskasi_indiriyorsa_bekle(dosya: Path, gecici: Path, taze_sn: float = 900.0, azami_sn: float = 3600.0) -> None:
    """Başka bir süreç (worker gece_meteo ↔ API tetiklemesi) aynı koşuyu indiriyorsa (.part son 15 dk'da büyüdüyse)
    bitmesini bekler; ECMWF 503 'Slow Down' yüzünden indirme uzun sürebilir. Bayat .part ise silinip yeniden başlanır."""
    import time
    bas = time.time()
    while gecici.exists() and not dosya.exists() and time.time() - bas < azami_sn:
        if time.time() - gecici.stat().st_mtime > taze_sn:
            gecici.unlink(missing_ok=True); return
        time.sleep(15)
    if gecici.exists() and not dosya.exists():
        gecici.unlink(missing_ok=True)


def ecmwf_noktalar(dosya: Path, noktalar: list[tuple[float, float]]) -> dict[tuple[float, float], pd.DataFrame]:
    """GRIB'i BİR kez açar; her nokta için saatlik çerçeve (ghi/temp/wind/cloud/precipitation)."""
    import cfgrib
    from pvquant.ext.kaynak.ortak import biriktirilmisten_saatlik, kaba_adimi_saatlige_indir, ruzgar_hizi, saatlik_utc_index
    dss = cfgrib.open_datasets(str(dosya), backend_kwargs={"indexpath": ""})
    degisken: dict[str, object] = {}
    for ds in dss:
        for v in ds.data_vars:
            degisken[v] = ds[v]
    eksik = [v for v in ("ssrd", "t2m", "u10", "v10", "tcc") if v not in degisken]
    if eksik:
        raise ValueError(f"ECMWF GRIB eksik alan: {eksik}")
    gecerli = pd.DatetimeIndex(pd.to_datetime(degisken["ssrd"].valid_time.values)).tz_localize("UTC")
    # adım süresi saat cinsinden — pandas 2 datetime64[s] çözünürlüğünde de doğru (int64/ns varsayımı tuzak)
    adim = pd.Series(np.r_[3.0, np.asarray((gecerli[1:] - gecerli[:-1]) / pd.Timedelta(hours=1), dtype=float)], index=gecerli)
    hedef = saatlik_utc_index(gecerli[0], int((gecerli[-1] - gecerli[0]) / pd.Timedelta(hours=1)) + 1)
    out = {}
    for lat, lon in noktalar:
        def seri(ad):
            da = degisken[ad]
            lon_ds = lon % 360 if float(da.longitude.max()) > 180 else lon
            n = da.sel(latitude=lat, longitude=lon_ds, method="nearest")
            return pd.Series(np.asarray(n.values, dtype=float).ravel()[: len(gecerli)], index=gecerli)
        ssrd_W = biriktirilmisten_saatlik(seri("ssrd"), adim)
        df = pd.DataFrame(index=hedef)
        df["ghi"] = kaba_adimi_saatlige_indir(ssrd_W, lat, lon, hedef)
        df["temp_air"] = (seri("t2m") - 273.15).reindex(hedef).interpolate(limit_direction="both")
        df["wind_speed_10m"] = ruzgar_hizi(seri("u10"), seri("v10")).reindex(hedef).interpolate(limit_direction="both")
        df["cloud_cover"] = (seri("tcc") * 100.0).reindex(hedef).interpolate(limit_direction="both")
        if "d2m" in degisken:   # v2.274: nem — ECMWF 2d (çiy noktası, K)
            t = seri("t2m") - 273.15; td = seri("d2m") - 273.15
            df["relative_humidity"] = pd.Series(bagil_nem(t.values, td.values), index=t.index).reindex(hedef).interpolate(limit_direction="both")
        if "tp" in degisken:
            tp = seri("tp"); fark = tp.diff(); fark.iloc[0] = tp.iloc[0]
            mm_saat = (fark * 1000.0 / adim).clip(lower=0.0)          # m/adım → mm/saat
            df["precipitation"] = mm_saat.reindex(hedef).bfill().fillna(0.0)
        out[_nokta_anahtar(lat, lon)] = df
    return out


# ----------------------------------------------------------------------------- ICON-EU -------------------------
def icon_indir(dizin: Path | None = None, kosu: pd.Timestamp | None = None) -> tuple[Path, pd.Timestamp, "object"]:
    """10.12.2026 (DWD v1): (koşu dizini, koşu, IndirmeRaporu). Eksik dosyalar raporda sayılır; hiç dosya yoksa dizin boştur
    (icon_noktalar boş döner → çağıran ICON'u «eksik» yazar, künyeye koymaz)."""
    from pvquant.ext.kaynak import nwp_icon
    dizin = dizin or _dizin()
    kosu = kosu or nwp_icon.son_kosu()
    rapor = nwp_icon.indir(dizin, kosu=kosu, timeout=120.0)
    return rapor.dizin, kosu, rapor


def icon_aralik_saatlik(dir_son: pd.Series, dif_son: pd.Series, lat: float, lon: float) -> pd.DataFrame:
    """v2.382 — ICON aralık ortalamaları (ortalamadan_aralik çıktısı; t_i değeri (t_{i-1}, t_i] ortalaması,
    ARALIK SONU damgalı) → saat başı damgalı [h, h+1) ortalamaları (ghi/dhi/dni). 1 ve 3 saatlik adımlar
    aynı yoldan (kaba_adimi_saatlige_indir) geçer; eskiden aralık sonu damgası olduğu gibi kullanılıyordu
    (GHI bir saat gecikmeli)."""
    from pvquant.ext.kaynak.ortak import gunes_konumu, kaba_adimi_saatlige_indir, saatlik_utc_index
    idx = dir_son.index
    hedef = saatlik_utc_index(idx[0], max(int((idx[-1] - idx[0]) / pd.Timedelta(hours=1)), 1))
    ghi_son = (dir_son + dif_son.reindex(idx).fillna(0.0)).clip(lower=0.0).iloc[1:]   # ilk değer koşu anı (aralık yok)
    out = pd.DataFrame(index=hedef)
    out["ghi"] = kaba_adimi_saatlige_indir(ghi_son, lat, lon, hedef)
    out["dhi"] = np.minimum(kaba_adimi_saatlige_indir(dif_son.reindex(idx).fillna(0.0).iloc[1:], lat, lon, hedef).values,
                            out["ghi"].values)
    z = np.radians(gunes_konumu(hedef, lat, lon)["apparent_zenith"].values)          # saat ortası
    cosz = np.clip(np.cos(z), 0.0872, None)
    out["dni"] = np.where(np.degrees(z) < 88, (out["ghi"].values - out["dhi"].values) / cosz, 0.0)
    return out


def icon_noktalar(kosu_dizini: Path, noktalar: list[tuple[float, float]]) -> dict[tuple[float, float], pd.DataFrame]:
    """Her GRIB dosyasını BİR kez açıp tüm noktaları çıkarır. 10.12.2026: ICON doğal ızgarası — en yakın hücre nwp_icon.seriler_oku
    (CLAT/CLON önbelleği) ile; hücre sayısı uyuşmazsa IzgaraUyumsuz yükselir (çağıran ICON'u eksik sayar). Veri yoksa {}."""
    from pvquant.ext.kaynak.nwp_icon import ortalamadan_aralik, seriler_oku
    from pvquant.ext.kaynak.ortak import ruzgar_hizi
    noktalar = [_nokta_anahtar(*n) for n in noktalar]
    if not any(Path(kosu_dizini).glob("*.grib2")):
        return {}
    seriler, _ = seriler_oku(kosu_dizini, noktalar)
    out = {}
    for (lat, lon), S0 in seriler.items():
        S = {k: pd.Series(v).sort_index() for k, v in S0.items()}
        if S["aswdir_s"].empty or len(S["aswdir_s"]) < 2:
            continue
        idx = S["aswdir_s"].index
        dir_ = ortalamadan_aralik(S["aswdir_s"]); dif = ortalamadan_aralik(S["aswdifd_s"].reindex(idx).ffill())
        df = icon_aralik_saatlik(dir_, dif, lat, lon)                     # v2.382: saat başı damgası
        anlik = pd.DataFrame({"temp_air": S["t_2m"].reindex(idx) - 273.15,
                              "wind_speed_10m": ruzgar_hizi(S["u_10m"].reindex(idx), S["v_10m"].reindex(idx)),
                              "cloud_cover": S["clct"].reindex(idx)})
        anlik = anlik.reindex(anlik.index.union(df.index)).interpolate(method="time", limit=3).reindex(df.index)
        for kol in anlik.columns:
            df[kol] = anlik[kol]
        out[(lat, lon)] = df
    return out


# ----------------------------------------------------------------------------- Harman --------------------------
def harmanla(ecmwf: pd.DataFrame | None, icon: pd.DataFrame | None, lat: float, lon: float,
             gfs: pd.DataFrame | None = None, agirliklar: dict[str, float] | None = None) -> pd.DataFrame:
    """Örtüşen saatlerde kt-uzayında harman (v2.277: ECMWF + ICON + GFS/GEFS-kontrol; ağırlık verilmezse eşit —
    ölçülen ışınım olmadan beceri ağırlığı üretilmez, uydurma yok); ICON/GFS bitince ECMWF; tek kaynak varsa o."""
    from pvquant.ext.kaynak.atif import KAYNAKLAR
    from pvquant.ext.kaynak.harman import harmanla as _h
    from pvquant.ext.kaynak.ortak import MeteoCerceve
    if ecmwf is None and icon is None and gfs is None:
        raise ValueError("harmanlanacak NWP yok")
    if ecmwf is not None and icon is None and gfs is not None and not ecmwf.index.intersection(gfs.index).empty:
        icon = None   # aşağıdaki çoklu yol ECMWF+GFS ile çalışır
    if ecmwf is None and icon is None:
        icon = gfs; gfs = None
    if ecmwf is None or (icon is None and gfs is None) or (icon is not None and ecmwf.index.intersection(icon.index).empty and gfs is None):
        tek = ecmwf if (icon is None and gfs is None) else (icon if icon is not None else gfs)
        c = MeteoCerceve(tek[[k for k in tek.columns if k not in ("precipitation", "relative_humidity")]].copy(), lat, lon,
                         KAYNAKLAR["ecmwf" if tek is ecmwf else "icon"])
        df = c.df
        if ecmwf is not None:
            for kol in ("precipitation", "relative_humidity"):
                if kol in ecmwf:
                    df[kol] = ecmwf[kol].reindex(df.index)
        return df
    ce = MeteoCerceve(ecmwf[[k for k in ecmwf.columns if k not in ("precipitation", "relative_humidity")]].copy(), lat, lon, KAYNAKLAR["ecmwf"])
    modeller = {"ecmwf": ce}
    for ad, df_m in (("icon", icon), ("gfs", gfs)):
        if df_m is None:
            continue
        m = df_m.copy()
        for kol in ("ghi", "temp_air", "wind_speed_10m", "cloud_cover"):   # eksik adım (404) → ECMWF değeri; harman NaN üretmesin
            if kol in m and kol in ecmwf:
                m[kol] = m[kol].fillna(ecmwf[kol].reindex(m.index))
            elif kol not in m and kol in ecmwf:
                m[kol] = ecmwf[kol].reindex(m.index)
        m = m.dropna(subset=["ghi"])
        if not m.empty and not ce.df.index.intersection(m.index).empty:
            modeller[ad] = MeteoCerceve(m, lat, lon, KAYNAKLAR[ad])
    if len(modeller) == 1:
        df = ce.df
        for kol in ("precipitation", "relative_humidity"):
            if kol in ecmwf:
                df[kol] = ecmwf[kol].reindex(df.index)
        return df[[k for k in KOLONLAR if k in df.columns]]
    # modeller farklı ufuklarda biter (ICON 5 g, GFS 10 g): ortak aralık bütün modellerle, sonrası kalanlarla, en son yalnız ECMWF
    parcalar = []
    kalan = dict(modeller)
    while len(kalan) > 1:
        h = _h(kalan, {a: (agirliklar or {}).get(a, 1.0) for a in kalan}).df
        parcalar.append(h)
        en_kisa = min((a for a in kalan if a != "ecmwf"), key=lambda a: kalan[a].df.index.max())
        sinir = kalan[en_kisa].df.index.max()
        kalan = {a: c.kes(sinir + pd.Timedelta(hours=1)) for a, c in kalan.items() if a != en_kisa and len(c.df.loc[sinir + pd.Timedelta(hours=1):]) > 0}
        kalan = {a: c for a, c in kalan.items() if not c.df.empty}
        if "ecmwf" not in kalan:
            break
    ortak = pd.concat(parcalar).sort_index()
    ortak = ortak[~ortak.index.duplicated(keep="first")]
    # bölgesel koşu ECMWF'den geç başlayabilir (06z vs 00z): baştaki ve sondaki saatler yalnız ECMWF'den
    bas = ce.df.loc[ce.df.index < ortak.index.min()]
    kuyruk = ce.df.loc[ce.df.index > ortak.index.max()]
    df = pd.concat([bas, ortak, kuyruk]).sort_index()
    df = df[~df.index.duplicated(keep="first")]
    for kol in ("precipitation", "relative_humidity"):
        if kol in ecmwf:
            df[kol] = ecmwf[kol].reindex(df.index)
    for kol in ("temp_air", "wind_speed_10m", "cloud_cover"):      # son bekçi: zorunlu kolonlarda NaN kalmasın
        if kol in df:
            df[kol] = df[kol].fillna(ecmwf[kol].reindex(df.index) if kol in ecmwf else np.nan).interpolate(limit_direction="both")
    return df[[k for k in KOLONLAR if k in df.columns]]


# ----------------------------------------------------------------------------- Arşiv (DB) ----------------------
def satirlar_uret(df: pd.DataFrame, kaynak: str, kosu: pd.Timestamp, lat: float, lon: float) -> list[dict]:
    la, lo = _nokta_anahtar(lat, lon)
    out = []
    for ts, r in df.iterrows():
        if pd.isna(r.get("ghi")):
            continue
        out.append({"k": kaynak, "z": kosu.to_pydatetime(), "la": la, "lo": lo, "ts": ts.to_pydatetime(),
                    **{c: (None if pd.isna(r.get(c)) else float(r.get(c))) for c in KOLONLAR}})
    return out


def _arsive_yaz(satirlar: list[dict]) -> int:
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    if not satirlar:
        return 0
    with sistem_baglami() as s:
        s.execute(text(
            "INSERT INTO meteo_arsiv(kaynak,kosu_zamani,lat,lon,ts_utc,ghi,dni,dhi,temp_air,wind_speed_10m,cloud_cover,precipitation,relative_humidity) "
            "VALUES(:k,:z,:la,:lo,:ts,:ghi,:dni,:dhi,:temp_air,:wind_speed_10m,:cloud_cover,:precipitation,:relative_humidity) "
            "ON CONFLICT (kaynak,kosu_zamani,lat,lon,ts_utc) DO NOTHING"), satirlar)
    return len(satirlar)


def kosu_cek_ve_arsivle(noktalar: list[tuple[float, float]], dizin: Path | None = None,
                        ecmwf: bool = True, icon: bool = True, gefs: bool = False) -> dict:
    """Gecelik iş: iki koşuyu indir, noktaları çıkar, harmanı arşive yaz, eski GRIB'leri temizle.
    Kaynaklardan biri düşerse öteki yeter; ikisi de düşerse yükseltir (koşu meteosuz kalmaz — 'başsız run' ilkesi)."""
    dizin = dizin or _dizin()
    noktalar = sorted({_nokta_anahtar(*n) for n in noktalar})
    rapor: dict = {"noktalar": len(noktalar), "ecmwf": None, "icon": None, "satir": 0, "hata": []}
    e_df = i_df = None; e_kosu = i_kosu = None
    if ecmwf:
        try:
            dosya, e_kosu = ecmwf_indir(dizin); e_df = ecmwf_noktalar(dosya, noktalar); rapor["ecmwf"] = e_kosu.isoformat()
        except Exception as ex:   # noqa: BLE001
            rapor["hata"].append(f"ecmwf: {type(ex).__name__}: {ex}")
    if icon:
        try:
            kd, i_kosu, i_rapor = icon_indir(dizin); i_df = icon_noktalar(kd, noktalar)
            rapor["icon_indirme"] = i_rapor.ozet()
            if not i_df:   # 10.12.2026: veri yoksa ICON katkı vermedi → künyeye girmez, koşu zamanı ECMWF'den; sessiz «başarı» yok
                rapor["hata"].append(f"icon eksik: {i_rapor.ozet()} — nokta verisi yok, harman ICON'suz")
                i_df, i_kosu = None, None
            else:
                rapor["icon"] = i_kosu.isoformat()
        except Exception as ex:   # noqa: BLE001
            rapor["hata"].append(f"icon: {type(ex).__name__}: {ex}")
            i_df, i_kosu = None, None
    if e_df is None and i_df is None:
        raise RuntimeError("açık NWP: iki kaynak da alınamadı — " + "; ".join(rapor["hata"]))
    kosu = max(k for k in (e_kosu, i_kosu) if k is not None)
    g_kontrol: dict = {}
    g_kosu: dict = {}
    if gefs:   # v2.273: üye verisi (bant) — düşerse ana koşu etkilenmez; v2.277: kontrol üyesi harmana üçüncü model
        # 10.12.2026 (NWP yaşı bulgusu): ÖNCE yalnız kontrol üyesi (gec00, ~1/31 iş) → deterministik harman + arşiv + künye hemen yazılır;
        # 30 üye (saatler süren NOMADS indirmesi) arşiv yazımından SONRA alınır. Harman bileşimi (ECMWF+ICON+GFS kontrol) AYNEN; yalnız sıra.
        rapor["gefs"] = {}
        for lat, lon in noktalar:
            try:
                kd, gk = gefs_indir(lat, lon, dizin, uyeler=[0])
                g_kosu[(lat, lon)] = gk
                kontrol = gefs_uye_noktalar(kd, lat, lon, uyeler=[0]).get(0)
                if kontrol is not None:
                    g_kontrol[(lat, lon)] = kontrol
                rapor["gefs"][f"{lat},{lon}"] = {"kosu": gk.isoformat(), "kontrol": kontrol is not None}
            except Exception as ex:   # noqa: BLE001
                rapor["hata"].append(f"gefs kontrol {lat},{lon}: {type(ex).__name__}: {ex}")
    satirlar = []
    for lat, lon in noktalar:
        e = e_df.get((lat, lon)) if e_df else None
        i = i_df.get((lat, lon)) if i_df else None
        if e is None and i is None:
            continue
        satirlar += satirlar_uret(harmanla(e, i, lat, lon, gfs=g_kontrol.get((lat, lon))), KAYNAK, kosu, lat, lon)
    rapor["satir"] = _arsive_yaz(satirlar); rapor["kosu"] = kosu.isoformat()
    rapor["modeller"] = sum(1 for x in (e_df, i_df) if x) + (1 if g_kontrol else 0)   # 10.12: yalnız gerçekten katkı veren modeller
    # v2.597 (F4-B): bileşen künyesi — hangi model hangi koşu zamanıyla harmana girdi (nokta başına; GFS kontrol üyesi varsa onun koşusu)
    bilesenler_ortak = {k: v.isoformat() for k, v in (("ECMWF IFS", e_kosu), ("ICON-EU", i_kosu)) if v is not None}
    kunyeler = []
    for lat, lon in noktalar:
        b = dict(bilesenler_ortak)
        gk = (rapor.get("gefs") or {}).get(f"{lat},{lon}", {}).get("kosu")
        if (lat, lon) in g_kontrol and gk:
            b["GFS"] = gk
        kunyeler.append({"k": KAYNAK, "z": kosu.to_pydatetime(), "la": lat, "lo": lon, "b": json.dumps(b)})
    rapor["bilesenler"] = _kunye_yaz(kunyeler)
    rapor["arsiv_yazildi"] = pd.Timestamp.now(tz="UTC").isoformat()   # deterministik arşiv bu anda hazır (02:00 yayını bunu bekler)
    if gefs:   # üyeler: arşiv yazıldıktan sonra; kontrol dosyaları diskte olduğundan yeniden indirilmez (idempotent); düşerse ana koşu etkilenmez
        for lat, lon in noktalar:
            try:
                rp = gefs_cek_ve_arsivle(lat, lon, dizin, kosu=g_kosu.get((lat, lon)))
                rapor["gefs"].setdefault(f"{lat},{lon}", {}).update({k: v for k, v in rp.items() if k != "kontrol"})   # kontrol düştüyse anahtar yok
            except Exception as ex:   # noqa: BLE001
                rapor["hata"].append(f"gefs üyeler {lat},{lon}: {type(ex).__name__}: {ex}")
    eski_temizle(dizin, get_settings().nwp_kosu_tut)
    return rapor


def _kunye_yaz(kunyeler: list[dict]) -> int:
    """DB (v2.597): meteo_kosu_kunye — koşunun bileşen → koşu zamanı sözlüğü (nokta başına)."""
    if not kunyeler:
        return 0
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        s.execute(text(
            "INSERT INTO meteo_kosu_kunye(kaynak,kosu_zamani,lat,lon,bilesenler_json) VALUES(:k,:z,:la,:lo,CAST(:b AS jsonb)) "
            "ON CONFLICT (kaynak,kosu_zamani,lat,lon) DO NOTHING"), kunyeler)
    return len(kunyeler)


def _kunye_oku(s, kosu, lat: float, lon: float) -> dict | None:
    """DB (v2.597): koşunun bileşen künyesi; göç öncesi koşularda yok → None (uydurulmaz)."""
    from sqlalchemy import text
    r = s.execute(text("SELECT bilesenler_json FROM meteo_kosu_kunye WHERE kaynak=:k AND kosu_zamani=:z AND lat=:la AND lon=:lo"),
                  {"k": KAYNAK, "z": kosu, "la": lat, "lo": lon}).scalar()
    if r is None:
        return None
    return json.loads(r) if isinstance(r, str) else dict(r)


def nwp_model_etiketi(bilesenler: dict | None) -> str:
    """Künyeden model listesi (yalnız harmana gerçekten giren modeller); künye yoksa eski sabit etiket."""
    if not bilesenler:
        return KAYNAK_ETIKET
    sira = ["ECMWF IFS", "ICON-EU", "GFS"]
    return " + ".join([m for m in sira if m in bilesenler] + [m for m in bilesenler if m not in sira])


def eski_temizle(dizin: Path, tut: int = 2) -> list[str]:
    """Kaynak başına son `tut` koşu kalır; gerisi silinir (GRIB'ler büyüktür; arşiv DB'dedir)."""
    silinen = []
    for kalip in ("ecmwf_ifs_*.grib2", "icon_eu_*", "gefs_*"):
        adaylar = sorted(dizin.glob(kalip), key=lambda p: p.name)
        for p in adaylar[:-tut] if tut > 0 else adaylar:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True); silinen.append(p.name)
    for p in dizin.glob("*.part"):
        p.unlink(missing_ok=True)
    return silinen


def _cerceve_to_meteodata(df: pd.DataFrame, lat: float, lon: float, nwp_model: str | None = None, kosu_zamani=None, bilesenler: dict | None = None):
    from pvquant.io.meteo import MeteoData
    df = df.sort_index()
    nwp_model = nwp_model or nwp_model_etiketi(bilesenler)   # v2.597: künye varsa gerçek bileşen listesi
    return MeteoData(ghi=df["ghi"], temp_air=df["temp_air"], wind_speed_10m=df["wind_speed_10m"],
                     relative_humidity=(df["relative_humidity"] if "relative_humidity" in df and df["relative_humidity"].notna().any() else None),
                     cloud_cover=df["cloud_cover"] if "cloud_cover" in df else None,
                     latitude=float(lat), longitude=float(lon), timezone="UTC",
                     precipitation=df["precipitation"] if "precipitation" in df else None, snowfall=None,
                     kaynak=KAYNAK, nwp_model=nwp_model,
                     kosu_zamani=(pd.Timestamp(kosu_zamani).tz_convert("UTC") if kosu_zamani is not None and pd.Timestamp(kosu_zamani).tzinfo is not None
                                  else (pd.Timestamp(kosu_zamani, tz="UTC") if kosu_zamani is not None else None)),   # v2.572: künye
                     bilesenler=bilesenler)   # v2.597: bileşen künyesi (yoksa None)


def arsivden_tahmin(lat: float, lon: float, days: int, past_days: int = 0, azami_yas_saat: float = 36.0):
    """Arşivdeki en taze koşudan ileri `days` gün; `past_days` için her saat en taze (≤24 s öncü) koşudan.
    Koşu yoksa ya da bayatsa None (çağıran indirmeyi tetikler)."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    la, lo = _nokta_anahtar(lat, lon)
    simdi = pd.Timestamp.now(tz="UTC")
    with sistem_baglami() as s:
        kosu = s.execute(text("SELECT max(kosu_zamani) FROM meteo_arsiv WHERE kaynak=:k AND lat=:la AND lon=:lo"),
                         {"k": KAYNAK, "la": la, "lo": lo}).scalar()
        if kosu is None or (simdi - pd.Timestamp(kosu).tz_convert("UTC")) > pd.Timedelta(hours=azami_yas_saat):
            return None
        bas = simdi.floor("D")
        ileri = pd.read_sql(text(
            "SELECT ts_utc, ghi, dni, dhi, temp_air, wind_speed_10m, cloud_cover, precipitation, relative_humidity FROM meteo_arsiv "
            "WHERE kaynak=:k AND lat=:la AND lon=:lo AND kosu_zamani=:z AND ts_utc >= :a AND ts_utc < :b ORDER BY ts_utc"),
            s.connection(), params={"k": KAYNAK, "la": la, "lo": lo, "z": kosu, "a": bas, "b": bas + pd.Timedelta(days=days)},
            index_col="ts_utc", parse_dates=["ts_utc"])
        gecmis = pd.DataFrame()
        if past_days:
            gecmis = pd.read_sql(text(
                "SELECT DISTINCT ON (ts_utc) ts_utc, ghi, dni, dhi, temp_air, wind_speed_10m, cloud_cover, precipitation, relative_humidity "
                "FROM meteo_arsiv WHERE kaynak=:k AND lat=:la AND lon=:lo AND ts_utc >= :a AND ts_utc < :b "
                "AND ts_utc - kosu_zamani BETWEEN INTERVAL '0 hour' AND INTERVAL '24 hour' ORDER BY ts_utc, kosu_zamani DESC"),
                s.connection(), params={"k": KAYNAK, "la": la, "lo": lo, "a": bas - pd.Timedelta(days=past_days), "b": bas},
                index_col="ts_utc", parse_dates=["ts_utc"])
        bilesenler = _kunye_oku(s, kosu, la, lo)   # v2.597: bileşen künyesi (göç öncesi koşuda None)
    df = pd.concat([gecmis, ileri]).sort_index()
    if df.empty:
        return None
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    return _cerceve_to_meteodata(df, la, lo, kosu_zamani=kosu, bilesenler=bilesenler)   # v2.572 (Faz 1 F1-A): künye — ileri ufuk bu koşudan


#: v2.382 (zaman sözleşmesi mühürü): bu andan ÖNCEKİ koşularla yazılmış arşiv
#: satırlarının ışınımı 1 saat geçti (yama 07/08 öncesi dağıtımların ürünü) —
#: o veriyle kalibrasyon bifacial kazancını alt sınıra çökertiyordu (BG 0,05;
#: doğru girdiyle 0,35). Kaydırma göçü yaklaşık ve riskli (teslim BENIOKU
#: uyarısı: kesim koşu zamanıyla sessizce taze satır da kaydırır, denetimi
#: kendini doğrular); DÜRÜST yol eski arşivi kalibrasyondan dışlamak — zincir
#: CAMS/PVGIS/NASA POWER'a düşer. Servis tahminleri etkilenmez (onlar taze
#: koşudan çalışır); yalnız geçmiş-meteo okuyan kalibrasyon/kayma yolları.
ARSIV_KESIM_UTC = pd.Timestamp("2026-10-02 06:00", tz="UTC")


def arsivden_gecmis(lat: float, lon: float, start_date: str, end_date: str, asgari_kapsama: float = 0.9):
    """Kalibrasyon için 'servis meteosu' geçmişi: her saat en taze ≤24 s öncülü koşudan. Kapsama yetersizse None."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    la, lo = _nokta_anahtar(lat, lon)
    a = pd.Timestamp(start_date, tz="UTC"); b = pd.Timestamp(end_date, tz="UTC") + pd.Timedelta(days=1)
    with sistem_baglami() as s:
        df = pd.read_sql(text(
            "SELECT DISTINCT ON (ts_utc) ts_utc, ghi, dni, dhi, temp_air, wind_speed_10m, cloud_cover, precipitation, relative_humidity "
            "FROM meteo_arsiv WHERE kaynak=:k AND lat=:la AND lon=:lo AND ts_utc >= :a AND ts_utc < :b "
            "AND kosu_zamani >= :kesim "   # v2.382: 1 sa geç damgalı eski arşiv kalibrasyona girmez
            "AND ts_utc - kosu_zamani BETWEEN INTERVAL '0 hour' AND INTERVAL '24 hour' ORDER BY ts_utc, kosu_zamani DESC"),
            s.connection(), params={"k": KAYNAK, "la": la, "lo": lo, "a": a, "b": b, "kesim": ARSIV_KESIM_UTC}, index_col="ts_utc", parse_dates=["ts_utc"])
    beklenen = int((b - a) / pd.Timedelta(hours=1))
    if df.empty or len(df) < asgari_kapsama * beklenen:
        return None
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    return _cerceve_to_meteodata(df, la, lo)


def arsiv_durumu() -> dict:
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        r = s.execute(text("SELECT kaynak, max(kosu_zamani) AS son, count(DISTINCT (lat,lon)) AS nokta, count(*) AS satir, "
                           "min(ts_utc) AS ilk, max(ts_utc) AS son_ts FROM meteo_arsiv GROUP BY kaynak")).mappings().all()
    return {x["kaynak"]: {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dict(x).items() if k != "kaynak"} for x in r}


# ----------------------------------------------------------------------------- v2.273: GEFS üyeleri ------------
# NOAA GEFS 0.25° (kamu malı): 30 karışık üye + kontrol; NOMADS süzgeciyle nokta çevresi ±0,5° kutu → dosya başına ~1 KB.
# Mayer & Yang 2022 kalıbı: üye başına fizik koşusu → ampirik kantiller (ensemble_service). ECMWF ENS 'enfo' akışı
# (50+1 üye, koşu başına GB'lar, 503 Slow Down) bilerek ertelendi; GEFS aynı işi 2.500 küçük istekle görür.
GEFS_KAYNAK = "gefs"
GEFS_ADIMLAR = list(range(3, 241, 3))          # 3 s çözünürlük, 10 gün
GEFS_UYELER = list(range(0, 31))               # 0 = kontrol
GEFS_ISTEK_ARASI_SN = 0.35                     # NOMADS ~120 istek/dk sınırı


def gefs_indir(lat: float, lon: float, dizin: Path | None = None, kosu: pd.Timestamp | None = None,
               uyeler: list[int] | None = None, adimlar: list[int] | None = None) -> tuple[Path, pd.Timestamp]:
    """Üye × adım dosyaları (var olanı atlar); 429/503'te üstel bekleme. Döner (koşu dizini, koşu zamanı)."""
    import time
    from pvquant.ext.kaynak import nwp_gfs
    dizin = dizin or _dizin()
    kosu = kosu or nwp_gfs.son_kosu()
    la, lo = _nokta_anahtar(lat, lon)
    kd = dizin / f"gefs_{kosu.strftime('%Y%m%d%H')}_{la}_{lo}"
    for u in (uyeler or GEFS_UYELER):
        bekle = 2.0
        for deneme in range(6):
            try:
                nwp_gfs.indir(kd, la, lo, kosu=kosu, adimlar=adimlar or GEFS_ADIMLAR, uye=u, timeout=60.0)
                break
            except Exception as e:   # noqa: BLE001 — httpx durum/ağ hataları
                if deneme == 5:
                    raise
                time.sleep(bekle); bekle = min(bekle * 2, 60.0)
        time.sleep(GEFS_ISTEK_ARASI_SN)
    return kd, kosu


def _gefs_uye_oku(dosyalar: list[Path], lat: float, lon: float) -> pd.DataFrame | None:
    """Bir üyenin adım dosyaları → saatlik çerçeve (ghi/temp_air/wind_speed_10m/cloud_cover)."""
    import cfgrib
    from pvquant.ext.kaynak.ortak import kaba_adimi_saatlige_indir, ruzgar_hizi, saatlik_utc_index, sifirlamali_ortalamadan_aralik
    kayit: dict[pd.Timestamp, dict[str, float]] = {}
    kosu = None
    for f in sorted(dosyalar):
        try:
            dss = cfgrib.open_datasets(str(f), backend_kwargs={"indexpath": ""})
        except Exception:   # noqa: BLE001 — bozuk/boş dosya atlanır
            continue
        for ds in dss:
            n = ds.sel(latitude=lat, longitude=lon % 360 if float(ds.longitude.max()) > 180 else lon, method="nearest")
            gecerli = pd.Timestamp(n.valid_time.values).tz_localize("UTC")
            kosu = kosu or pd.Timestamp(n.time.values).tz_localize("UTC")
            for v in ds.data_vars:
                ad = {"sdswrf": "ghi_kaba", "dswrf": "ghi_kaba", "t2m": "temp_air", "u10": "u", "v10": "v", "tcc": "cloud_cover"}.get(v)
                if ad:
                    kayit.setdefault(gecerli, {})[ad] = float(n[v].values)
    if not kayit:
        return None
    ham = pd.DataFrame(kayit).T.sort_index()
    if "ghi_kaba" not in ham or ham["ghi_kaba"].dropna().empty:
        return None
    hedef = saatlik_utc_index(ham.index[0] - pd.Timedelta(hours=3), int((ham.index[-1] - ham.index[0]) / pd.Timedelta(hours=1)) + 3)
    df = pd.DataFrame(index=hedef)
    # v2.382: GEFS DSWRF 6 s sıfırlamalı ortalama (0-3, 0-6, 6-9 …) → 3 s aralık ortalaması → saatlik (kt sabit)
    df["ghi"] = kaba_adimi_saatlige_indir(sifirlamali_ortalamadan_aralik(ham["ghi_kaba"], kosu or ham.index[0] - pd.Timedelta(hours=3)),
                                          lat, lon, hedef)
    df["temp_air"] = (ham["temp_air"] - 273.15).reindex(hedef).interpolate(limit_direction="both") if "temp_air" in ham else np.nan
    df["wind_speed_10m"] = (ruzgar_hizi(ham["u"], ham["v"]).reindex(hedef).interpolate(limit_direction="both") if "u" in ham and "v" in ham else np.nan)
    df["cloud_cover"] = ham["cloud_cover"].reindex(hedef).interpolate(limit_direction="both") if "cloud_cover" in ham else np.nan
    return df.dropna(subset=["ghi"])


def gefs_uye_noktalar(kosu_dizini: Path, lat: float, lon: float, uyeler: list[int] | None = None) -> dict[int, pd.DataFrame]:
    """Koşu dizinindeki üye dosyalarını üye numarasına göre gruplayıp okur (`uyeler` verilirse yalnız onlar; 10.12: kontrol-önce)."""
    kd = Path(kosu_dizini)
    out = {}
    for u in (uyeler or GEFS_UYELER):
        on_ek = "gec00" if u == 0 else f"gep{u:02d}"
        dosyalar = sorted(kd.rglob(f"{on_ek}.t*"))   # ext.nwp_gfs.indir kendi alt dizinini (gefs_<koşu>) açar → özyinelemeli
        if len(dosyalar) < 0.8 * len(GEFS_ADIMLAR):     # eksik üye (NOMADS 404'leri) alınmaz — kantil çarpılmasın
            continue
        df = _gefs_uye_oku(dosyalar, lat, lon)
        if df is not None:
            out[u] = df
    return out


def uye_satirlari(uyeler: dict[int, pd.DataFrame], kosu: pd.Timestamp, lat: float, lon: float) -> list[dict]:
    la, lo = _nokta_anahtar(lat, lon)
    rows = []
    for u, df in uyeler.items():
        for ts, r in df.iterrows():
            if pd.isna(r.get("ghi")):
                continue
            rows.append({"k": GEFS_KAYNAK, "z": kosu.to_pydatetime(), "la": la, "lo": lo, "u": int(u), "ts": ts.to_pydatetime(),
                         "ghi": float(r["ghi"]), "temp_air": None if pd.isna(r.get("temp_air")) else float(r["temp_air"]),
                         "wind_speed_10m": None if pd.isna(r.get("wind_speed_10m")) else float(r["wind_speed_10m"]),
                         "cloud_cover": None if pd.isna(r.get("cloud_cover")) else float(r["cloud_cover"])})
    return rows


def _uyeleri_yaz(rows: list[dict]) -> int:
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    if not rows:
        return 0
    with sistem_baglami() as s:
        for i in range(0, len(rows), 5000):
            s.execute(text(
                "INSERT INTO meteo_uye(kaynak,kosu_zamani,lat,lon,uye,ts_utc,ghi,temp_air,wind_speed_10m,cloud_cover) "
                "VALUES(:k,:z,:la,:lo,:u,:ts,:ghi,:temp_air,:wind_speed_10m,:cloud_cover) "
                "ON CONFLICT (kaynak,kosu_zamani,lat,lon,uye,ts_utc) DO NOTHING"), rows[i:i + 5000])
        s.execute(text("DELETE FROM meteo_uye WHERE kosu_zamani < now() - make_interval(days => :g)"),   # üye arşivi kısa ömürlü; G5-P3: süre ayardan
                  {"g": uye_saklama_gun()})
    return len(rows)


def gefs_cek_ve_arsivle(lat: float, lon: float, dizin: Path | None = None, kosu: pd.Timestamp | None = None) -> dict:
    """Tüm üyeler (0–30) → meteo_uye. `kosu` verilirse kontrol-önce adımıyla AYNI koşu kullanılır (gece yarısı yeni GFS döngüsü çıksa bile
    kontrol ve üyeler ayrışmaz)."""
    kd, kosu = gefs_indir(lat, lon, dizin, kosu=kosu)
    uyeler = gefs_uye_noktalar(kd, *_nokta_anahtar(lat, lon))
    n = _uyeleri_yaz(uye_satirlari(uyeler, kosu, lat, lon))
    return {"kosu": kosu.isoformat(), "uye": len(uyeler), "satir": n, "kontrol": uyeler.get(0)}   # v2.277: kontrol üyesi harman için


def arsivden_uyeler(lat: float, lon: float, days: int, azami_yas_saat: float = 36.0) -> dict[int, "pd.DataFrame"] | None:
    """En taze GEFS koşusunun üyeleri (uye → saatlik df); yoksa/bayatsa None."""
    return arsivden_uyeler_kunyeli(lat, lon, days, azami_yas_saat)[0]


def arsivden_uye_kosusu(lat: float, lon: float):
    """v2.597 künye: arşivdeki en taze GEFS üye koşusunun yayın zamanı (UTC) ya da None."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    la, lo = _nokta_anahtar(lat, lon)
    with sistem_baglami() as s:
        kosu = s.execute(text("SELECT max(kosu_zamani) FROM meteo_uye WHERE kaynak=:k AND lat=:la AND lon=:lo"),
                         {"k": GEFS_KAYNAK, "la": la, "lo": lo}).scalar()
    return pd.Timestamp(kosu).tz_convert("UTC") if kosu is not None else None


def arsivden_uyeler_kunyeli(lat: float, lon: float, days: int, azami_yas_saat: float = 36.0) -> tuple[dict[int, pd.DataFrame] | None, pd.Timestamp | None]:
    """v2.597 (F4-B künye): (üyeler, üye koşusunun yayın zamanı); yoksa/bayatsa (None, None)."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    la, lo = _nokta_anahtar(lat, lon)
    simdi = pd.Timestamp.now(tz="UTC")
    with sistem_baglami() as s:
        kosu = s.execute(text("SELECT max(kosu_zamani) FROM meteo_uye WHERE kaynak=:k AND lat=:la AND lon=:lo"),
                         {"k": GEFS_KAYNAK, "la": la, "lo": lo}).scalar()
        if kosu is None or (simdi - pd.Timestamp(kosu).tz_convert("UTC")) > pd.Timedelta(hours=azami_yas_saat):
            return None, None
        bas = simdi.floor("D")
        df = pd.read_sql(text(
            "SELECT uye, ts_utc, ghi, temp_air, wind_speed_10m, cloud_cover FROM meteo_uye "
            "WHERE kaynak=:k AND lat=:la AND lon=:lo AND kosu_zamani=:z AND ts_utc >= :a AND ts_utc < :b ORDER BY uye, ts_utc"),
            s.connection(), params={"k": GEFS_KAYNAK, "la": la, "lo": lo, "z": kosu, "a": bas, "b": bas + pd.Timedelta(days=days)},
            parse_dates=["ts_utc"])
    if df.empty:
        return None, None
    out = {}
    for u, g in df.groupby("uye"):
        g = g.set_index(pd.DatetimeIndex(g["ts_utc"])).drop(columns=["uye", "ts_utc"])
        if g.index.tz is None:
            g.index = g.index.tz_localize("UTC")
        out[int(u)] = g
    return out, pd.Timestamp(kosu).tz_convert("UTC")


# ----------------------------------------------------------------------------- v2.276: gün içi güncelleme --------
def _arsivden_son_kosu_df(lat: float, lon: float) -> tuple[pd.DataFrame | None, pd.Timestamp | None]:
    """Arşivdeki en taze koşunun tüm ufku (ECMWF+ICON harmanı) — gün içi ICON tazelemesinde ECMWF 'omurgası' olarak kullanılır."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    la, lo = _nokta_anahtar(lat, lon)
    with sistem_baglami() as s:
        kosu = s.execute(text("SELECT max(kosu_zamani) FROM meteo_arsiv WHERE kaynak=:k AND lat=:la AND lon=:lo"),
                         {"k": KAYNAK, "la": la, "lo": lo}).scalar()
        if kosu is None:
            return None, None
        df = pd.read_sql(text(
            "SELECT ts_utc, ghi, dni, dhi, temp_air, wind_speed_10m, cloud_cover, precipitation, relative_humidity FROM meteo_arsiv "
            "WHERE kaynak=:k AND lat=:la AND lon=:lo AND kosu_zamani=:z ORDER BY ts_utc"),
            s.connection(), params={"k": KAYNAK, "la": la, "lo": lo, "z": kosu}, index_col="ts_utc", parse_dates=["ts_utc"])
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    return df, pd.Timestamp(kosu).tz_convert("UTC")


def gun_ici_tazele(noktalar: list[tuple[float, float]], dizin: Path | None = None) -> dict:
    """Gün içi (GİP revizyonu için): yalnız ICON-EU'nun en taze koşusu indirilir (~5 dk), arşivdeki son harmanın
    ECMWF omurgasıyla yeniden harmanlanır ve ICON koşu zamanıyla yeni arşiv satırları yazılır. ECMWF indirilmez.
    Arşivde omurga yoksa ICON tek başına (5 gün) yazılır — dürüst: ufuk kısalır."""
    dizin = dizin or _dizin()
    noktalar = sorted({_nokta_anahtar(*n) for n in noktalar})
    rapor: dict = {"icon": None, "noktalar": len(noktalar), "satir": 0, "hata": [], "durum": "yazilmadi"}
    try:
        kd, i_kosu, i_rapor = icon_indir(dizin)
        rapor["icon_indirme"] = i_rapor.ozet()
        i_df = icon_noktalar(kd, noktalar)
    except Exception as ex:   # noqa: BLE001 — 10.12.2026: sessiz 0 satır yerine koşu düzeyinde teşhis
        rapor["hata"].append(f"icon: {type(ex).__name__}: {ex}")
        return rapor
    if not i_df:
        rapor["hata"].append(f"ICON eksik: {i_rapor.ozet()} — arşiv tazelenmedi")
        return rapor
    rapor["icon"] = i_kosu.isoformat()
    satirlar = []
    for lat, lon in noktalar:
        i = i_df.get((lat, lon))
        if i is None:
            rapor["hata"].append(f"{lat},{lon}: ICON noktası yok"); continue
        e, e_kosu = _arsivden_son_kosu_df(lat, lon)
        if e_kosu is not None and e_kosu >= i_kosu:
            rapor["hata"].append(f"{lat},{lon}: arşiv zaten {e_kosu.isoformat()} — ICON {i_kosu.isoformat()} daha eski/aynı, atlandı"); continue
        satirlar += satirlar_uret(harmanla(e, i, lat, lon), KAYNAK, i_kosu, lat, lon)
    rapor["satir"] = _arsive_yaz(satirlar)
    rapor["durum"] = "ok" if rapor["satir"] > 0 else "yazilmadi"
    eski_temizle(dizin, get_settings().nwp_kosu_tut)
    return rapor
