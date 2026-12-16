"""G2-08 (16.12.2026) — tahmin ufku şeffaflığı: bandın gerçek ufku künyeye yazılır, /runs ile yüzeye çıkar.
Çekirdek/eşik değişmez; yalnız ölçülen ufuk raporlanır (sabit süre garantisi yok)."""
from __future__ import annotations

import inspect
from pathlib import Path

import numpy as np
import pandas as pd

from pvquant.services import forecast_service as fs


def _cerceve(saat: int, bant_saat: int | None, tz: str | None = "UTC") -> pd.DataFrame:
    ix = pd.date_range("2026-12-16 02:00", periods=saat, freq="h", tz=tz)
    h = pd.DataFrame({"p50_kw": np.linspace(10, 100, saat)}, index=ix)
    h["p10_kw"] = np.nan; h["p90_kw"] = np.nan
    if bant_saat:
        h.iloc[:bant_saat, h.columns.get_loc("p10_kw")] = 5.0
        h.iloc[:bant_saat, h.columns.get_loc("p90_kw")] = 50.0
    return h


def test_bant_ufku_bant_p50den_kisa():
    simdi = pd.Timestamp("2026-12-16 02:00", tz="UTC")
    h = _cerceve(346, 207)
    assert fs.bant_ufku_saat(h, simdi) == 206            # son dolu satır 02:00 + 206 s
    assert int((h.index.max() - simdi).total_seconds() // 3600) == 345   # P50 ufku daha ileri → künyede ikisi ayrı


def test_bant_ufku_yoksa_none_ve_yalniz_tek_kantil_sayilmaz():
    simdi = pd.Timestamp("2026-12-16 02:00", tz="UTC")
    assert fs.bant_ufku_saat(_cerceve(48, None), simdi) is None
    h = _cerceve(48, 24); h["p90_kw"] = np.nan                 # p10 var, p90 yok → bant yok
    assert fs.bant_ufku_saat(h, simdi) is None
    assert fs.bant_ufku_saat(pd.DataFrame(), simdi) is None and fs.bant_ufku_saat(None, simdi) is None


def test_bant_ufku_naive_indeks_ve_gecmis_kirpma():
    h = _cerceve(24, 24, tz=None)                            # naive → UTC varsayımı (arsive_yaz ile aynı)
    assert fs.bant_ufku_saat(h, pd.Timestamp("2026-12-16 02:00", tz="UTC")) == 23
    assert fs.bant_ufku_saat(h, pd.Timestamp("2026-12-20 00:00", tz="UTC")) == 0   # tamamen geçmişte → negatif değil


def test_kunye_ve_runs_alanlari_statik_pin():
    """arsive_yaz künyeye iki alanı yazar; kosu_gecmisi SELECT ve /runs aynı adlarla taşır (DB'siz sözleşme pini)."""
    kaynak = inspect.getsource(fs.arsive_yaz)
    assert '"tahmin_ufuk_saat": ufuk_saat' in kaynak and '"bant_ufuk_saat": bant_ufku_saat(h, simdi)' in kaynak
    sel = inspect.getsource(fs.kosu_ufuk_kunyeleri)
    assert "veri_kalitesi_json->>'bant_ufuk_saat' AS b" in sel and "golge_disi_sql" in sel   # gölge koşu sızmaz
    api = Path(__file__).resolve().parents[1].joinpath("apps/api/main.py").read_text(encoding="utf-8")
    assert "_kosu_ufuk_ekle(_kosu_listesi_uret(" in api and 's["bant_ufuk_saat"] = k.get("bant_ufuk_saat")' in api


def test_kosu_ufuk_ekle_eski_kosuda_none(monkeypatch):
    """API katmanı: künye yoksa alanlar None; künye okuması patlarsa liste bozulmaz."""
    import importlib, sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    main = importlib.import_module("apps.api.main")
    monkeypatch.setattr(fs, "kosu_ufuk_kunyeleri", lambda t, p, n=10: {"2026-12-16T02:00:00+00:00": {"bant_ufuk_saat": 206, "tahmin_ufuk_saat": 345}})
    out = main._kosu_ufuk_ekle([{"run_at": "2026-12-16T02:00:00+00:00"}, {"run_at": "2026-12-15T02:00:00+00:00"}], "t", "p")
    assert out[0]["bant_ufuk_saat"] == 206 and out[0]["tahmin_ufuk_saat"] == 345 and out[1]["bant_ufuk_saat"] is None
    monkeypatch.setattr(fs, "kosu_ufuk_kunyeleri", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db yok")))
    assert main._kosu_ufuk_ekle([{"run_at": "x"}], "t", "p")[0]["tahmin_ufuk_saat"] is None
