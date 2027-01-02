"""DWD ICON-EU Open Data okuyucu — CC BY 4.0 ("Quelle: Deutscher Wetterdienst").

v1 düzeni (10.12.2026 — DWD eski `…/weather/nwp/icon-eu/grib/…` adresini kaldırdı, 404):
  {KOK}/{PARAM}/r/{YYYY-MM-DDTHH:MM}/s/PT{hhh}H00M.grib2   (bz2 yok)
Dosyalar ICON DOĞAL (ikosahedral, `unstructured_grid`) ızgarasındadır: 768 608 hücre, 1-B `values`; enlem/boylam ayrı
CLAT/CLON (tlat/tlon, derece K/D) dosyalarından okunur; noktaya en yakın hücre haversine ile seçilir ve ızgara diske
(`icon-eu-izgara.npz`, eski-koşu temizliğinin dışında) + sürece önbelleklenir. Birimler değişmedi: ASWDIR_S/ASWDIFD_S W m⁻²
(stepType avg, koşu başından ortalama → `ortalamadan_aralik`), T_2M K, U_10M/V_10M m s⁻¹, CLCT %.
Eksik dosya (404) artık sessiz atlanmaz: `IndirmeRaporu.eksik` parametre başına sayılır; hiç dosya yoksa çağıran ICON'u
«eksik» raporlar ve künyeye yazmaz. Doğrulama: 10.12.2026 03Z koşusu, Karapınar hücresi 1,4 km (16_ §12).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

from .atif import KAYNAKLAR
from .ortak import MeteoCerceve, ruzgar_hizi

KOK = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p"
PARAMLAR = {"aswdir_s": "ASWDIR_S", "aswdifd_s": "ASWDIFD_S", "t_2m": "T_2M", "u_10m": "U_10M", "v_10m": "V_10M", "clct": "CLCT"}
IZGARA_PARAMLAR = ("CLAT", "CLON")
ADIMLAR = list(range(0, 79)) + list(range(81, 121, 3))   # ana koşular 00/06/12/18Z: 0–120 s (DWD v1 saatlik yayımlar; bu alt küme hepsi mevcut)
ARA_ADIMLAR = list(range(0, 52))                         # ara koşular 03/09/15/21Z: 0–51 s saatlik (12.12.2026 dizin listesiyle doğrulandı)
IZGARA_DOSYA = "icon-eu-izgara.npz"                     # acik_nwp.eski_temizle 'icon_eu_*' kalıbıyla eşleşmez → kalıcı
ALAN_DISI_KM = 25.0                                     # ICON-EU hücre aralığı ~6,5 km; en yakın hücre bundan uzaksa nokta ALAN DIŞIDIR (veri verilmez)


class IzgaraUyumsuz(RuntimeError):
    """Veri dosyasının hücre sayısı önbellekteki CLAT/CLON ile uyuşmuyor (DWD ızgara değişimi) — veri KULLANILMAZ."""


@dataclass
class IndirmeRaporu:
    dizin: Path
    kosu: pd.Timestamp
    dosyalar: list[Path] = field(default_factory=list)
    eksik: dict[str, int] = field(default_factory=dict)   # PARAM → 404 sayısı
    istek: int = 0

    @property
    def toplam_eksik(self) -> int:
        return sum(self.eksik.values())

    @property
    def tam(self) -> bool:
        """Beklenen (koşuya göre) tüm dosyalar var mı — eksik girdi «tam» raporlanmaz."""
        return bool(self.dosyalar) and self.toplam_eksik == 0

    def ozet(self) -> str:
        e = ", ".join(f"{k} {v}" for k, v in self.eksik.items() if v) or "yok"
        return f"ICON {self.kosu.isoformat()}: {'tam' if self.tam else 'EKSİK'}, {len(self.dosyalar)} dosya, eksik {e}, istek {self.istek}"


def son_kosu(simdi: pd.Timestamp | None = None, gecikme_saat: int = 4) -> pd.Timestamp:
    t = (simdi or pd.Timestamp.now(tz="UTC")) - pd.Timedelta(hours=gecikme_saat)
    t = t.tz_localize("UTC") if t.tz is None else t.tz_convert("UTC")
    saat = (t.hour // 3) * 3
    return t.floor("D") + pd.Timedelta(hours=saat)


def beklenen_adimlar(kosu: pd.Timestamp) -> list[int]:
    """Koşu saatine göre DWD'nin gerçekten yayımladığı adımlar (12.12.2026 v1 dizin listesi: 00Z/06Z PT000–PT120 saatlik, 21Z PT000–PT051).
    Ara koşuda 52–120 istenseydi her gece/gün içi koşuda ~250 sahte «eksik» ve boş istek üretilirdi."""
    return ADIMLAR if kosu.tz_convert("UTC").hour % 6 == 0 else ARA_ADIMLAR


def kosu_yolu(kosu: pd.Timestamp) -> str:
    """v1 koşu dizini: ISO saat, iki nokta URL-kodlu (`2026-12-10T03%3A00`)."""
    return kosu.tz_convert("UTC").strftime("%Y-%m-%dT%H") + "%3A00"


def dosya_url(param: str, kosu: pd.Timestamp, adim: int) -> str:
    return f"{KOK}/{param}/r/{kosu_yolu(kosu)}/s/PT{adim:03d}H00M.grib2"


def yerel_ad(param: str, adim: int) -> str:
    """`PT003H00M_ASWDIR_S.grib2` — `*_{PARAM}.grib2` kalıbı korunur (acik_nwp.icon_noktalar / oku aynı glob)."""
    return f"PT{adim:03d}H00M_{param}.grib2"


def _indir_tek(c: httpx.Client, url: str, yol: Path) -> bool:
    r = c.get(url)
    if r.status_code == 404:
        return False
    r.raise_for_status()
    yol.write_bytes(r.content)
    return True


def indir(hedef_dizin: str | Path, kosu: pd.Timestamp | None = None, adimlar: list[int] | None = None,
          timeout: float = 60.0, paramlar: dict[str, str] | None = None) -> IndirmeRaporu:
    """Seçili parametre ve adımların GRIB2 dosyalarını indirir (var olanı atlar). 404 sayılır, sessiz geçilmez;
    öteki HTTP hataları yükseltilir. Döner IndirmeRaporu (dizin, dosyalar, eksik, istek)."""
    kosu = kosu or son_kosu()
    kosu = kosu.tz_localize("UTC") if kosu.tz is None else kosu.tz_convert("UTC")
    hedef = Path(hedef_dizin) / f"icon_eu_{kosu.strftime('%Y%m%d%H')}"; hedef.mkdir(parents=True, exist_ok=True)
    rapor = IndirmeRaporu(hedef, kosu)
    with httpx.Client(timeout=timeout, follow_redirects=True) as c:
        for buyuk in (paramlar or PARAMLAR).values():
            rapor.eksik[buyuk] = 0
            for s in (adimlar or beklenen_adimlar(kosu)):
                yol = hedef / yerel_ad(buyuk, s)
                if yol.exists():
                    rapor.dosyalar.append(yol); continue
                rapor.istek += 1
                if _indir_tek(c, dosya_url(buyuk, kosu, s), yol):
                    rapor.dosyalar.append(yol)
                else:
                    rapor.eksik[buyuk] += 1
    return rapor


# ----------------------------------------------------------------------------- ızgara --------------------------
def _grib_oku(yol: Path) -> tuple[np.ndarray, pd.Timestamp, pd.Timestamp]:
    """Tek GRIB2 dosyası → (1-B değerler, koşu zamanı UTC, geçerlilik zamanı UTC). cfgrib gerekir."""
    import xarray as xr
    ds = xr.open_dataset(yol, engine="cfgrib", backend_kwargs={"indexpath": ""})
    try:
        var = list(ds.data_vars)[0]
        vals = np.asarray(ds[var].values, dtype=float).reshape(-1)
        t0 = pd.Timestamp(ds.time.values).tz_localize("UTC")
        tv = pd.Timestamp(ds.valid_time.values).tz_localize("UTC")
    finally:
        ds.close()
    return vals, t0, tv


def izgara_indir(dizin: str | Path, kosu: pd.Timestamp, timeout: float = 60.0) -> tuple[np.ndarray, np.ndarray]:
    """CLAT/CLON (PT000) iki istekle indirilir ve `IZGARA_DOSYA`'ya yazılır."""
    dizin = Path(dizin); gecici = dizin / "icon-eu-izgara-indirme"; gecici.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=timeout, follow_redirects=True) as c:
        for p in IZGARA_PARAMLAR:
            yol = gecici / f"PT000H00M_{p}.grib2"
            if not yol.exists() and not _indir_tek(c, dosya_url(p, kosu, 0), yol):
                raise RuntimeError(f"ICON ızgarası alınamadı: {p} {kosu.isoformat()} 404")
    clat = _grib_oku(gecici / "PT000H00M_CLAT.grib2")[0]
    clon = _grib_oku(gecici / "PT000H00M_CLON.grib2")[0]
    if clat.shape != clon.shape or clat.size == 0 or not (np.isfinite(clat).all() and np.isfinite(clon).all()):
        raise RuntimeError("ICON ızgarası geçersiz (CLAT/CLON boyut ya da NaN)")
    np.savez_compressed(dizin / IZGARA_DOSYA, clat=clat.astype(np.float32), clon=clon.astype(np.float32), kosu=str(kosu))
    for f in gecici.glob("*"):
        f.unlink(missing_ok=True)
    return clat, clon


_IZGARA: dict[str, tuple[np.ndarray, np.ndarray]] = {}
_INDEKS: dict[tuple[int, float, float], int] = {}


def izgara_yukle(dizin: str | Path, kosu: pd.Timestamp | None = None, timeout: float = 60.0) -> tuple[np.ndarray, np.ndarray]:
    """Süreç önbelleği → diskteki npz → (yoksa) indirme. Aynı dizin için CLAT/CLON bir kez okunur."""
    dizin = Path(dizin); anahtar = str(dizin.resolve())
    if anahtar in _IZGARA:
        return _IZGARA[anahtar]
    yol = dizin / IZGARA_DOSYA
    if yol.exists():
        z = np.load(yol)
        clat, clon = np.asarray(z["clat"], dtype=float), np.asarray(z["clon"], dtype=float)
    else:
        clat, clon = izgara_indir(dizin, kosu or son_kosu(), timeout=timeout)
    _IZGARA[anahtar] = (clat, clon)
    return clat, clon


def izgara_unut(dizin: str | Path | None = None) -> None:
    """Uyumsuzlukta önbelleği boşaltır (bir sonraki yükleme yeniden indirir)."""
    _IZGARA.clear(); _INDEKS.clear()
    if dizin is not None:
        (Path(dizin) / IZGARA_DOSYA).unlink(missing_ok=True)


def en_yakin_hucre(clat: np.ndarray, clon: np.ndarray, lat: float, lon: float) -> tuple[int, float]:
    """Haversine ile (en yakın hücre indeksi, uzaklık km); boylam −180..180'e indirgenir (CLON aralığı −25..64).
    Eski düzenli ızgarada `sel(method="nearest")` alan dışı noktaya (ör. Colorado referans santrali) sessizce kenar hücresini
    veriyordu; uzaklık çağıranın alan-dışı kapısı içindir."""
    lon = ((float(lon) + 180.0) % 360.0) - 180.0
    anahtar = (int(clat.size), round(float(lat), 4), round(lon, 4))
    if anahtar in _INDEKS:
        return _INDEKS[anahtar]
    la1, lo1 = np.radians(float(lat)), np.radians(lon)
    la2, lo2 = np.radians(clat), np.radians(clon)
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    i = int(np.argmin(a))
    km = float(2 * 6371.0 * np.arcsin(np.sqrt(min(max(a[i], 0.0), 1.0))))
    _INDEKS[anahtar] = (i, km)
    return i, km


def hucre_degeri(vals: np.ndarray, clat: np.ndarray, i: int) -> float | None:
    """Hücre sayısı ızgarayla uyuşmazsa IzgaraUyumsuz; değer sonlu değilse None (geçersiz veri alınmaz)."""
    if vals.size != clat.size:
        raise IzgaraUyumsuz(f"veri {vals.size} hücre, ızgara {clat.size}")
    v = float(vals[i])
    return v if np.isfinite(v) else None


def ortalamadan_aralik(ort: pd.Series) -> pd.Series:
    """Koşu başından ortalama (W/m²) → aralık ortalaması: A_i = (m_i·t_i − m_{i−1}·t_{i−1})/(t_i − t_{i−1})."""
    t = (ort.index - ort.index[0]) / pd.Timedelta(hours=1)
    t = np.asarray(t, dtype=float)
    kum = ort.values * t
    fark = np.diff(kum, prepend=0.0); dt = np.diff(t, prepend=0.0); dt[0] = 1.0
    return pd.Series(np.clip(fark / dt, 0.0, None), index=ort.index)


def seriler_oku(dizin: str | Path, noktalar: list[tuple[float, float]], izgara_dizini: str | Path | None = None,
                kosu: pd.Timestamp | None = None) -> tuple[dict[tuple[float, float], dict[str, dict]], pd.Timestamp | None]:
    """Koşu dizinindeki tüm GRIB2'leri BİR kez açıp her nokta için {param: {geçerlilik: değer}} döner.
    Geçerlilik = koşu + adım doğrulanır; sonlu olmayan değer atlanır; hücre sayısı uyuşmazsa IzgaraUyumsuz."""
    dizin = Path(dizin)
    clat, clon = izgara_yukle(izgara_dizini or dizin.parent, kosu)
    idx: dict = {}
    for n in noktalar:
        i, km = en_yakin_hucre(clat, clon, *n)
        if km <= ALAN_DISI_KM:
            idx[n] = i   # alan dışı nokta: seri boş kalır → çağıran ICON'suz (ECMWF) devam eder, uydurma kenar değeri yok
    seriler: dict[tuple[float, float], dict[str, dict]] = {n: {k: {} for k in PARAMLAR} for n in noktalar}
    kosu_z: pd.Timestamp | None = None
    for kucuk, buyuk in PARAMLAR.items():
        for f in sorted(dizin.glob(f"*_{buyuk}.grib2")):
            vals, t0, tv = _grib_oku(f)
            kosu_z = kosu_z or t0
            if tv < t0:
                continue   # bozuk zaman damgası — alınmaz
            for n, i in idx.items():
                v = hucre_degeri(vals, clat, i)
                if v is not None:
                    seriler[n][kucuk][tv] = v
    return seriler, kosu_z


def oku(dizin: str | Path, lat: float, lon: float) -> MeteoCerceve:
    """İndirilmiş dizindeki GRIB2'leri okuyup saatlik çerçeve döner (tek nokta; cfgrib gerekir)."""
    seriler, kosu = seriler_oku(dizin, [(lat, lon)])
    S = {k: pd.Series(v).sort_index() for k, v in seriler[(lat, lon)].items()}
    if S["aswdir_s"].empty:
        raise RuntimeError("ICON: bu nokta için ışınım verisi yok")
    idx = S["aswdir_s"].index
    df = pd.DataFrame(index=idx)
    dir_ = ortalamadan_aralik(S["aswdir_s"]); dif = ortalamadan_aralik(S["aswdifd_s"].reindex(idx))
    df["ghi"] = (dir_ + dif).clip(lower=0.0)
    df["dhi"] = dif
    # DNI = direkt yatay / cos(zenit); zenit>85° için sınırla
    from .ortak import gunes_konumu
    z = np.radians(gunes_konumu(idx, lat, lon)["apparent_zenith"].values)
    cosz = np.clip(np.cos(z), 0.0872, None)  # ≥ cos(85°)
    df["dni"] = np.where(np.degrees(z) < 88, dir_.values / cosz, 0.0)
    df["temp_air"] = S["t_2m"].reindex(idx) - 273.15
    df["wind_speed_10m"] = ruzgar_hizi(S["u_10m"].reindex(idx), S["v_10m"].reindex(idx))
    df["cloud_cover"] = S["clct"].reindex(idx)
    df = df.resample("h").interpolate(limit=3)
    return MeteoCerceve(df, lat, lon, KAYNAKLAR["icon"], kosu)
