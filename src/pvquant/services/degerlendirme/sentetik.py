"""T5 — SENTETİK girdiler (belirleyici; tohum sabit). Kabul örneklerini üretim sözleşmesine eşler ve A–H tek komutlu
değerlendirmesinin sabit girdilerini üretir. Hiçbiri müşteri verisi değildir; sonuçlar hesap doğruluğunu gösterir, saha başarısını değil."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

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
