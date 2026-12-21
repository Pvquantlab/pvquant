"""T5 — SENTETİK girdiler (belirleyici; tohum sabit). Kabul örneklerini üretim sözleşmesine eşler ve A–H tek komutlu
değerlendirmesinin sabit girdilerini üretir. Hiçbiri müşteri verisi değildir; sonuçlar hesap doğruluğunu gösterir, saha başarısını değil."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from pvquant.zaman import PIYASA_TZ

TOHUM = 20261221
KABUL_DONGU_ASLI = "2026-12-11T06:00:00Z"    # üç modun ortak döngüsü (aynı NWP yayını)
KABUL_DONGU_GEC = "2026-12-11T12:00:00Z"     # aynı hedefin daha geç koşusu = ayrı NWP yayını


def kabul_dizini() -> Path:
    """Depodaki kabul örnekleri (tests/data/t5/kabul). Paket kurulu ama depo yoksa çağıran yolu kendisi verir."""
    return Path(__file__).resolve().parents[4] / "tests" / "data" / "t5" / "kabul"


def kabul_satirlari(dizin=None, ek: bool = False) -> pd.DataFrame:
    """01_ortak_saat.csv (ek=True ise 02_ek_satirlar.csv) → seçim sözleşmesi. Eşleme OKU.md'de; değerlere dokunulmaz."""
    d = Path(dizin) if dizin is not None else kabul_dizini()
    df = pd.read_csv(d / ("02_ek_satirlar.csv" if ek else "01_ortak_saat.csv"))
    out = pd.DataFrame({"tenant_id": df["tenant"], "plant_id": df["plant"], "ts_utc": pd.to_datetime(df["ts_utc"], utc=True),
                        "run_at": pd.to_datetime(df["run_at"], utc=True), "run_id": df["run_id"], "mode": df["mode"],
                        "etiket": df["etiket"].where(df["etiket"] != "backtest", "yayin"),
                        "model": np.where(df["etiket"] == "backtest", "backtest", np.where(df["mode"] == "C", "hybrid_residual", "barhdadi_bennis")),
                        "meteo_source": "acik-nwp",
                        "nwp_kosu_zamani": pd.to_datetime(np.where(df["run_id"].astype(str).str.startswith("gec"), KABUL_DONGU_GEC, KABUL_DONGU_ASLI), utc=True),
                        "geri_dusus": None, "p50_kw": df["p50_kw"], "p10_kw": df["p10_kw"], "p90_kw": df["p90_kw"], "gercek_kw": df["gercek_kw"]})
    out.attrs["kapasite_kwp"] = float(df["capacity_kwp"].iloc[0])
    return out


# ---------------------------------------------------------------- sentetik santral / hava / üretim (C–H ve tek komut)
def santral(kapasite_kwp: float = 1000.0, *, lat: float = 37.9, lon: float = 32.5, ad: str = "Sentetik GES", **ek) -> dict:
    """Sentetik santral satırı (plants tablosu biçiminde). Koordinat İç Anadolu kutusunda; gerçek bir tesisi temsil etmez."""
    p = {"id": "sentetik-ges", "tenant_id": "sentetik-kurulus", "name": ad, "capacity_kwp": float(kapasite_kwp), "ac_limit_kw": float(kapasite_kwp) * 0.9,
         "lat": float(lat), "lon": float(lon), "tz": PIYASA_TZ, "tilt": 25.0, "azimuth": 180.0, "panel_tech": "monofacial", "params_json": {}}
    p.update(ek)
    return p


def plant_spec(plant: dict, kalibrasyon: dict | None = None):
    """Ürünün TEK PlantSpec kurucusu (plant_spec_service.plant_spec_kur) — deneyler de aynı kurucuyu kullanır."""
    from pvquant.services.plant_spec_service import plant_spec_kur
    return plant_spec_kur(plant, kalibrasyon)


def meteo(bas: str, gun: int, *, lat: float = 37.9, lon: float = 32.5, tohum: int = TOHUM, bulutlu_gun_orani: float = 0.35, kosu_zamani=None,
          yagis: pd.Series | None = None, kar: pd.Series | None = None, sicaklik_kaydir: float = 0.0):
    """Belirleyici sentetik MeteoData: açık-gök GHI (pvlib Ineichen, aralık ortası) × günlük berraklık (bulutlu günler 0,25–0,6) × saatlik
    küçük oynaklık. Sıcaklık mevsim + gün içi. Ağ yok."""
    import pvlib

    from pvquant.io.meteo import MeteoData
    ix = pd.date_range(bas, periods=gun * 24, freq="h", tz="UTC")
    rng = np.random.default_rng(tohum)
    cs = pvlib.location.Location(lat, lon).get_clearsky(ix + pd.Timedelta(minutes=30), model="ineichen")["ghi"].values
    gunluk = np.where(rng.random(gun) < bulutlu_gun_orani, rng.uniform(0.25, 0.6, gun), rng.uniform(0.9, 1.0, gun))
    kt = np.repeat(gunluk, 24) * rng.uniform(0.95, 1.05, len(ix))
    saat = (ix.hour + lon / 15.0) % 24
    gun_no = ix.day_of_year.values
    temp = 12.0 + 12.0 * np.sin(2 * np.pi * (gun_no - 110) / 365.0) + 6.0 * np.sin(np.pi * (saat - 8) / 12.0) + sicaklik_kaydir
    return MeteoData(ghi=pd.Series(np.clip(cs * kt, 0, None), index=ix), temp_air=pd.Series(temp, index=ix), wind_speed_10m=pd.Series(3.0, index=ix),
                     relative_humidity=pd.Series(50.0, index=ix), cloud_cover=pd.Series(np.clip((1 - kt) * 100, 0, 100), index=ix),
                     latitude=lat, longitude=lon, timezone="UTC", precipitation=yagis, snowfall=kar, kaynak="sentetik", nwp_model="sentetik",
                     kosu_zamani=(pd.Timestamp(kosu_zamani) if kosu_zamani is not None else None))


def meteo_kopya(md, **degisen):
    """MeteoData kopyası; verilen alanlar değişir (ör. ghi=...)."""
    import dataclasses
    return dataclasses.replace(md, **degisen)


def model_ciktisi(md, spec, olculmus_poa: pd.Series | None = None) -> pd.DataFrame:
    """Ürün fizik zinciri (forecast_7day) saatlik çıktısı — sentetik «gerçek» üretim ve POA bununla kurulur."""
    from pvquant.pipeline.forecast import forecast_7day
    return forecast_7day(md, spec, measured_poa=olculmus_poa).hourly
