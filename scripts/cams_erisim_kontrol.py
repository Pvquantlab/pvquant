"""CAMS RADIATION ERİŞİM KONTROLÜ (08.12.2026) — tek sınırlı istek (1 gün, 1 nokta), salt-okunur, e-posta YAZDIRILMAZ.
Kullanım: PVQUANT_CAMS_EMAIL=<kayıtlı e-posta> python scripts/cams_erisim_kontrol.py [--lat 37.7 --lon 33.5 --gun 2026-11-15]
Doğrular: istek başarılı mı, satır sayısı/kapsama, zaman damgası UTC ve saatlik mi, GHI birimi (W/m², gündüz tepe), sıcaklık/rüzgar NaN (CAMS vermez;
zincir NWP/PVGIS'ten tamamlar). Üretim zinciri (`arsiv_isinim.gecmis`) ile aynı istemci (`cams_df`)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--lat", type=float, default=37.70)
    p.add_argument("--lon", type=float, default=33.50)
    p.add_argument("--gun", default="2026-11-15")
    a = p.parse_args()
    email = os.environ.get("PVQUANT_CAMS_EMAIL", "").strip()
    print(f"PVQUANT_CAMS_EMAIL: {'tanımlı' if email else 'BOŞ'}")
    if not email:
        return 2
    import pandas as pd

    from pvquant.io import arsiv_isinim
    try:
        df = arsiv_isinim.cams_df(a.lat, a.lon, a.gun, a.gun, email)
    except Exception as e:   # noqa: BLE001 — erişim hatası dürüstçe raporlanır
        print(json.dumps({"durum": "hata", "tur": type(e).__name__, "mesaj": str(e)[:200].replace(email, "<e-posta>")}, ensure_ascii=False))
        return 1
    idx = pd.DatetimeIndex(df.index)
    ghi = df["ghi"] if "ghi" in df.columns else df.iloc[:, 0]
    out = {"durum": "ok", "satir": int(len(df)), "kolonlar": list(df.columns)[:8], "ilk": str(idx.min()), "son": str(idx.max()),
           "tz": str(idx.tz), "saatlik": bool(len(idx) > 1 and (idx[1] - idx[0]) == pd.Timedelta(hours=1)),
           "ghi_max_wm2": float(pd.to_numeric(ghi, errors="coerce").max()), "ghi_gunduz_saat": int((pd.to_numeric(ghi, errors="coerce") > 10).sum()),
           "sicaklik_var": bool("temp_air" in df.columns and df["temp_air"].notna().any())}
    print(json.dumps(out, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
