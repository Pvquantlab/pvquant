"""ERA5 (Copernicus CDS) ERİŞİM KONTROLÜ (08.12.2026) — tek sınırlı istek (1 gün, 1 nokta, 3 değişken: 2m sıcaklık, 10m u/v rüzgar),
salt-okunur (DB yok), JETON HİÇBİR ÇIKTIYA YAZILMAZ.
Kullanım: PYTHONPATH=src python scripts/era5_erisim_kontrol.py [--lat 37.70 --lon 33.50 --gun 2025-06-15]
Jeton kaynağı (sırayla): PVQUANT_CDS_KEY ortam değişkeni → PVQUANT_CDS_KEY_DOSYA ya da ~/.config/pvquant/cds_key dosyası (chmod 600)
→ ~/.cdsapirc (`key:` satırı). Uç nokta: ayar `cds_url` (varsayılan https://cds.climate.copernicus.eu/api).
Doğrular: istek başarılı mı, 24 saatlik UTC satır, sıcaklık °C (K−273,15; −60…60 aralığı), rüzgar m/s (√(u²+v²); 0…60), kapsama.
Üretim zinciri (`arsiv_isinim._era5_sicaklik`) ile aynı istemci (`ext.kaynak.era5.indir`)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

DEGISKENLER = ("2m_temperature", "10m_u_component_of_wind", "10m_v_component_of_wind")


def jeton_bul() -> tuple[str | None, str]:
    """(jeton, kaynak_adı). Jeton değeri çağırana döner, asla yazdırılmaz."""
    k = os.environ.get("PVQUANT_CDS_KEY", "").strip()
    if k:
        return k, "env:PVQUANT_CDS_KEY"
    dosya = Path(os.environ.get("PVQUANT_CDS_KEY_DOSYA") or Path.home() / ".config" / "pvquant" / "cds_key")
    if dosya.is_file():
        k = dosya.read_text().strip()
        if k:
            return k, f"dosya:{dosya}"
    rc = Path.home() / ".cdsapirc"
    if rc.is_file():
        for satir in rc.read_text().splitlines():
            if satir.strip().startswith("key:"):
                k = satir.split(":", 1)[1].strip()
                if k:
                    return k, "dosya:~/.cdsapirc"
    return None, "yok"


def gizle(metin: str, jeton: str) -> str:
    return metin.replace(jeton, "<jeton>") if jeton else metin


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--lat", type=float, default=37.70)
    p.add_argument("--lon", type=float, default=33.50)
    p.add_argument("--gun", default="2025-06-15", help="UTC gün (ERA5 gecikmesi ~5 gün; eski bir gün seç)")
    p.add_argument("--hedef", default=None, help="NetCDF çıktı yolu (varsayılan: <nwp_dizin>/era5/kontrol_<gün>.nc)")
    a = p.parse_args()
    jeton, kaynak = jeton_bul()
    print(json.dumps({"jeton": "tanımlı" if jeton else "BOŞ", "kaynak": kaynak, "uzunluk": len(jeton or "")}, ensure_ascii=False))
    if not jeton:
        return 2
    import numpy as np
    import pandas as pd

    from pvquant.config import get_settings
    from pvquant.ext.kaynak import era5
    from pvquant.ext.kaynak.ortak import ruzgar_hizi
    from pvquant.io.arsiv_isinim import _yedek_dizin

    s = get_settings()
    gun = pd.Timestamp(a.gun)
    hedef = Path(a.hedef) if a.hedef else _yedek_dizin("era5") / f"kontrol_{a.lat:.2f}_{a.lon:.2f}_{gun.date()}.nc"
    try:
        era5.indir(hedef, a.lat, a.lon, gun.year, gun.year, url=s.cds_url, key=jeton,
                   degiskenler=DEGISKENLER, aylar=[gun.month], gunler=[gun.day])
    except Exception as e:
        print(json.dumps({"durum": "hata", "tur": type(e).__name__, "mesaj": gizle(str(e), jeton)[:300], "uc_nokta": s.cds_url}, ensure_ascii=False))
        return 1
    import xarray as xr
    ds = xr.open_dataset(hedef)
    zaman = "valid_time" if "valid_time" in ds.dims else "time"
    n = ds.sel(latitude=a.lat, longitude=a.lon, method="nearest")
    idx = pd.DatetimeIndex(pd.to_datetime(n[zaman].values)).tz_localize("UTC")
    t = pd.Series(np.asarray(n["t2m"].values, dtype=float) - 273.15, index=idx)
    w = ruzgar_hizi(pd.Series(np.asarray(n["u10"].values, dtype=float), index=idx), pd.Series(np.asarray(n["v10"].values, dtype=float), index=idx))
    saatlik = bool(len(idx) > 1 and (pd.Series(idx).diff().dropna() == pd.Timedelta(hours=1)).all())
    out = {"durum": "ok", "uc_nokta": s.cds_url, "dosya_bayt": hedef.stat().st_size, "satir": len(idx), "tz": str(idx.tz), "saatlik": saatlik,
           "ilk": str(idx.min()), "son": str(idx.max()), "grid_lat": float(n["latitude"].values), "grid_lon": float(n["longitude"].values),
           "sicaklik_c_min": round(float(t.min()), 1), "sicaklik_c_max": round(float(t.max()), 1), "sicaklik_kapsama": round(float(t.notna().mean()), 3),
           "ruzgar_ms_max": round(float(w.max()), 1), "ruzgar_kapsama": round(float(w.notna().mean()), 3),
           "birim_kontrol": bool(t.min() > -60 and t.max() < 60 and w.min() >= 0 and w.max() < 60)}
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0 if (out["satir"] == 24 and saatlik and out["birim_kontrol"] and out["sicaklik_kapsama"] == 1.0) else 1


if __name__ == "__main__":
    sys.exit(main())
