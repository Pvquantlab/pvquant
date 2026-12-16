"""C1 (01.12.2026): Mod C bandında TEK konformal düzeltme — artefakt ofseti (K3) varsa gece CQR q̂ uygulanmaz; künye/etiket dürüst;
iç bant (P25–P75) uydurulmaz. A/B davranışı, models_v2 sözleşmesi ve LightGBM değişmez."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_altin_cekirdek import KALIBRASYON, PLANT, _meteo

from pvquant.services import bagimsiz_dogrulama_service as bd
from pvquant.services import ensemble_service as es
from pvquant.services import forecast_service as fs
from pvquant.services import konformal_service as kf

GECE = {"grup": "saat", "q_hat": {"_genel": 10.0}, "hesap_zamani": "2026-06-20T03:00:00+00:00"}


class _Model:
    """Hibrit artefakt vekili: yalnız `conformal_offset_kw` alanı (save_ml_layer payload'ı ile aynı ad; models_v2 değişmez)."""
    def __init__(self, ofset):
        self._conformal_offset_kw = ofset


@pytest.fixture(autouse=True)
def _bant_kapali(monkeypatch):
    monkeypatch.setattr(es, "get_settings", lambda: SimpleNamespace(bant_kaynagi="model", ensemble_min_uye=20))


def test_katman_secimi_saf():
    a, k = fs.konformal_katman_sec("C", _Model(12.5), GECE)
    assert a is None and k["katman"] == "model" and k["model_ofset_kw"] == 12.5 and k["gece_qhat_mevcut"] is True
    a, k = fs.konformal_katman_sec("C", _Model(0.0), GECE)
    assert a is GECE and k["katman"] == "gece"
    a, k = fs.konformal_katman_sec("C", _Model(None), GECE)                 # eski artefakt: ofset yok → gece q̂ (eski davranış)
    assert a is GECE and k["katman"] == "gece" and k["model_ofset_kw"] is None
    a, k = fs.konformal_katman_sec("C", _Model("bozuk"), GECE)              # okunamayan alan → bilinmiyor → eski davranış
    assert a is GECE and k["katman"] == "gece" and k["model_ofset_kw"] is None
    a, k = fs.konformal_katman_sec("C", _Model(None), None)
    assert a is None and k["katman"] is None and "nominal" in k["neden"]
    a, k = fs.konformal_katman_sec("B", _Model(12.5), GECE)                 # A/B: gece q̂ zaten yok; değişmez
    assert a is None and k["katman"] is None and k["neden"] == "mod C değil"
    a, k = fs.konformal_katman_sec("C", None, GECE)
    assert a is None and k["neden"] == "model yok"


def _hh(model, meteo):
    ix = meteo.ghi.index
    p50 = pd.Series(np.clip(700.0 * np.sin(np.pi * (np.arange(len(ix)) % 24 - 3.5) / 13.0), 0, None), index=ix)
    return pd.DataFrame({"p50_kw": p50, "p10_kw": p50 * 0.8, "p90_kw": p50 * 1.2})


def _girdi(model):
    return fs.TahminGirdisi(mode="C", kalibrasyon_id="kal-1", kalibrasyon_params=KALIBRASYON, ml_model_id="ml-1", model=model,
                            konformal_ayar=dict(GECE), sapma_ayar={"aktif": False, "neden": "test"})


def test_tahmin_uret_artefakt_ofseti_varsa_gece_qhat_uygulanmaz(monkeypatch):
    monkeypatch.setattr(fs, "hybrid_forecast_hourly", _hh)
    cagri = []
    orijinal = kf.uygula_df
    monkeypatch.setattr(kf, "uygula_df", lambda h, ayar, tavan, run_at=None: (cagri.append(ayar), orijinal(h, ayar, tavan, run_at=run_at))[1])
    s = fs.tahmin_uret(PLANT, _meteo(), _girdi(_Model(15.0)), simdi=pd.Timestamp("2026-06-21", tz="UTC"))
    assert s.mode == "C" and s.konformal_ayar is None and cagri == [None]           # gece q̂ ÇAĞRILMADI (None ile geçildi → değişmez)
    assert s.konformal_kaynak["katman"] == "model" and s.konformal_kaynak["model_ofset_kw"] == 15.0
    h = s.h; g = h["p50_kw"] > 0
    assert np.allclose(h.loc[g, "p10_kw"], (h.loc[g, "p50_kw"] * 0.8)) or (h.loc[g, "p10_kw"] <= h.loc[g, "p50_kw"]).all()   # bant hibrit kantili (σ katmanı yok)
    assert h["p25_kw"].isna().all() and h["p75_kw"].isna().all()                        # iç bant uydurulmadı
    k = fs.bant_kunyesi(s.mode, s.ufuk, s.konformal_ayar, s.bant, s.konformal_kaynak)
    assert k["bant_etiketi"] == "konformal_model" and k["ic_bant_kaynagi"] == "yok" and k["konformal_kaynak"]["katman"] == "model"
    # G2-04: dürüst yöntem metaverisi — K3 ofseti görünür, gece düzeltmesi «uygulanmadı», yöntem/kaynak adı yok
    assert k["konformal_durumu"] == "artefakt_k3" and k["konformal_ofset_kw"] == 15.0
    assert "15 kW" in k["bant_yontemi"] and "gece düzeltmesi uygulanmadı" in k["bant_yontemi"]


def test_tahmin_uret_eski_artefakt_gece_qhat_uygulanir(monkeypatch):
    """Eski artefakt (ofset yok): gece q̂ eski davranışla uygulanır — v2597 testiyle aynı sonuç; etiket konformal_gece."""
    monkeypatch.setattr(fs, "hybrid_forecast_hourly", _hh)
    s = fs.tahmin_uret(PLANT, _meteo(), _girdi(_Model(None)), simdi=pd.Timestamp("2026-06-21", tz="UTC"))
    assert s.mode == "C" and s.konformal_ayar is not None and s.konformal_kaynak["katman"] == "gece"
    h = s.h; g = h["p50_kw"] > 0
    assert (h.loc[g, "p10_kw"] <= h.loc[g, "p10_ham_kw"] - 9.0).all()                    # q̂=10 ham bandı genişletti
    assert fs.bant_kunyesi(s.mode, s.ufuk, s.konformal_ayar, s.bant, s.konformal_kaynak)["bant_etiketi"] == "konformal_gece"


def test_mod_b_davranisi_degismez(monkeypatch):
    """A/B: gece q̂ hiç okunmaz; künye nominal; iç bant yok. (Hibrit geri düşüşü dâhil.)"""
    s = fs.tahmin_uret(PLANT, _meteo(), fs.TahminGirdisi(mode="B", kalibrasyon_id="kal-1", kalibrasyon_params=KALIBRASYON,
                                                          sapma_ayar={"aktif": False, "neden": "test"}), simdi=pd.Timestamp("2026-06-21", tz="UTC"))
    assert s.mode == "B" and s.konformal_ayar is None and s.konformal_kaynak["katman"] is None
    k = fs.bant_kunyesi(s.mode, s.ufuk, s.konformal_ayar, s.bant, s.konformal_kaynak)
    assert k["bant_etiketi"] == "nominal" and k["ic_bant_kaynagi"] == "yok"
    assert k["konformal_durumu"] == "uygulanmadi" and k["konformal_ofset_kw"] is None and "ampirik kapsama düzeltmesi yok" in k["bant_yontemi"]   # G2-04
    assert fs.bant_kunyesi("C", None, GECE, {"kaynak": "model"})["bant_etiketi"] == "konformal_gece"   # eski çağrı biçimi (kaynak yok) geriye uyumlu


def test_ic_bant_notu_durust():
    ts = pd.date_range("2026-11-01 06:00", periods=48, freq="h", tz="UTC")
    y = np.full(48, 400.0)
    e = pd.DataFrame({"ts_utc": ts, "y": y, "p50_kw": y, "p10_kw": y * 0.7, "p90_kw": y * 1.3, "p25_kw": np.nan, "p75_kw": np.nan, "gun": ts.date})
    m = bd.metrikler(e, 1000.0)
    assert m["picp50"] is None and "hibrit (C" in m["picp50_not"] and "GEFS" in m["picp50_not"]
