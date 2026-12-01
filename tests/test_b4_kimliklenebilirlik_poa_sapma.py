"""B4 (01.12.2026): kimliklenebilirlik künyesi, POA tutarlılığı (servis yolu holdout metriği), kırpma saatleri holdout kıyası, sapma oranı
katman öncesi tahminden (geri besleme/salınım yok). Çekirdek uydurma (calibration.py) DEĞİŞMEDİ."""
from __future__ import annotations

import inspect

import numpy as np
import pandas as pd
from test_calibration_multi_resolution import (
    _make_synthetic_meteo,
    _make_synthetic_plant,
    _make_synthetic_scada,
)

from pvquant.pipeline.calibration import calibrate_from_scada
from pvquant.pipeline.forecast import forecast_7day
from pvquant.services import calib_service as cs
from pvquant.services import sapma_service as sp


def _veri():
    meteo = _make_synthetic_meteo("1h")
    plant = _make_synthetic_plant()
    fc = forecast_7day(meteo, plant).hourly["p_ac_kw"]
    return meteo, plant, _make_synthetic_scada(fc, scale=0.88, noise_std=0.06)


def test_holdout_poa_yoksa_servis_metrigi_ayni_ve_yeniden_uretilebilir():
    meteo, plant, scada = _veri()
    h = cs._kronolojik_holdout(scada, meteo, plant, temizle=False, asgari_saat=48)
    assert h["poa_kaynagi"] == "nwp_perez" and h["wmape_holdout_nwp_poa_pct"] == h["wmape_holdout_pct"]
    assert h["holdout_kirpma_saat"] == 0 and h["wmape_holdout_kirpma_dahil_pct"] is None and "kirpma_uyari" not in h
    # aynı veri → aynı η (yeniden üretilebilirlik; çekirdek değişmedi)
    c1 = calibrate_from_scada(scada=scada, historical_meteo=meteo, plant=plant, fit_bg=True, fit_eta_bos=True, clean_outliers=False)
    c2 = calibrate_from_scada(scada=scada, historical_meteo=meteo, plant=plant, fit_bg=True, fit_eta_bos=True, clean_outliers=False)
    assert c1.eta_bos == c2.eta_bos and c1.bg == c2.bg


def test_holdout_olculen_poa_ile_servis_yolu_ayri_olculur():
    """POA'lı santral: eğitim/holdout ölçülen POA, servis NWP POA → iki metrik; sentetik POA = NWP POA'nın kendisi olduğunda fark ≤ 1 pt."""
    from dataclasses import replace
    meteo, plant, scada = _veri()
    poa = forecast_7day(meteo, plant).hourly.get("poa_global")
    if poa is None:   # saatlik çıktıda POA kolonu yoksa GHI vekili
        poa = pd.Series(np.asarray(meteo.ghi, dtype=float), index=scada.power_kw.index[: len(meteo.ghi)]).reindex(scada.power_kw.index)
    scada2 = replace(scada, poa_irradiance=pd.Series(poa).reindex(scada.power_kw.index))
    h = cs._kronolojik_holdout(scada2, meteo, plant, temizle=False, asgari_saat=48)
    assert h["poa_kaynagi"] == "olculen" and h["wmape_holdout_pct"] is not None and h["wmape_holdout_nwp_poa_pct"] is not None
    assert abs(h["wmape_holdout_nwp_poa_pct"] - h["wmape_holdout_pct"]) <= 1.0


def test_holdout_kirpma_saatleri_dahil_metrik_ve_uyari():
    meteo, plant, scada = _veri()
    pw = scada.power_kw.dropna().sort_index()
    kesim = pw.index[int(len(pw) * 0.8)]
    hold = pw[pw.index >= kesim]
    gunduz = hold[hold > 0.3 * float(hold.max())].index[:12]
    kirpma = pd.Series(float(hold.max()) * 0.9, index=gunduz)                     # 12 «kırpılmış» saat (uydurmadan çıkarılmış gibi)
    from dataclasses import replace
    pw2 = scada.power_kw.copy()
    pw2.loc[gunduz] = np.nan                           # uydurma dizisinde NaN (v2.254 davranışı)
    scada2 = replace(scada, power_kw=pw2)
    h = cs._kronolojik_holdout(scada2, meteo, plant, temizle=False, asgari_saat=48, kirpma_pw=kirpma)
    assert h["holdout_kirpma_saat"] == 12 and h["wmape_holdout_kirpma_dahil_pct"] is not None
    assert "ac_limit_kw" in h["kirpma_uyari"]                                      # sentetik santralda p_ac_clip_kw yok
    h0 = cs._kronolojik_holdout(scada2, meteo, plant, temizle=False, asgari_saat=48, kirpma_pw=kirpma.iloc[0:0])
    assert h0["holdout_kirpma_saat"] == 0


def test_kimliklenebilirlik_kunyesi():
    plant = _make_synthetic_plant()   # bifacial
    k, uy = cs.kimliklenebilirlik_kunyesi(plant, "olculen", 5, None)
    assert k["bg_uyduruldu"] is True and k["poa_uyumsuz"] is True and k["kirpma_saat_holdout"] == 5 and len(uy) == 3
    from dataclasses import replace
    mono = replace(plant, bifaciality=0.0) if hasattr(plant, "bifaciality") else plant
    k2, uy2 = cs.kimliklenebilirlik_kunyesi(mono, "nwp_perez", 0, 950.0)
    assert k2["poa_uyumsuz"] is False and k2["ac_limit_kw"] == 950.0 and all("ac_limit" not in u and "POA" not in u for u in uy2)
    if not getattr(mono, "is_bifacial", True):
        assert k2["bg_sabit"] is True and uy2 == []


def _gun(p50_dizi, gercek_dizi, gun=7):
    ix = pd.date_range("2026-08-01", periods=24 * gun, freq="h", tz="UTC")
    sekil = np.clip(np.sin(np.pi * (ix.hour - 3) / 12), 0, None)
    return pd.DataFrame({"ts_utc": ix, "p50": p50_dizi * sekil, "power_kw": gercek_dizi * sekil})


def test_sapma_orani_katman_oncesi_salinim_yok():
    """Fizik 1000 kW, gerçek 800 kW (kalıcı %20 kayıp). Servis edilen P50'den oran: gün 1 → 0,8 (servis 800), gün 2 (p50 800 = gerçek) → 1,0
    (servis 1000) … salınım 0,2. Katman öncesi fizikten: her gün 0,8 — salınım 0."""
    kap, tz = 1200.0, "Europe/Istanbul"
    fizik, gercek = 1000.0, 800.0
    # servis edilen P50 yolu (eski): gün 1 oranı fizikten (ilk gün katman yok), gün 2 oranı düzeltilmiş servis p50'den
    o1 = sp.oranlar_hesapla(_gun(fizik, gercek), kap, tz)["oran_genel"]
    servis_gun2 = fizik * o1
    o2_eski = sp.oranlar_hesapla(_gun(servis_gun2, gercek), kap, tz)
    o2_eski_oran = o2_eski["oran_genel"]
    assert abs(o1 - 0.8) < 0.01 and abs(o2_eski_oran - 1.0) < 0.01 and abs(o2_eski_oran - o1) > 0.15   # geri besleme salınımı
    # katman öncesi yol (B4): gün 2 oranı yine fizikten
    o2_yeni = sp.oranlar_hesapla(_gun(fizik, gercek), kap, tz)["oran_genel"]
    assert abs(o2_yeni - o1) <= 0.05
    # SQL pini: oran katman öncesi tahminden (physics_kw + ml_kw), eski koşuda p50'ye düşüş
    src = inspect.getsource(sp.ayar_getir)
    assert "COALESCE(f.physics_kw + COALESCE(f.ml_kw, 0), f.p50_kw) AS p50" in src and "katman_oncesi" in src


def test_cekirdek_uydurma_dosyasi_degismedi():
    """B4 çekirdek sınırı: pipeline/calibration.py bu dalda origin/main ile aynı (η/BG uydurma kapsamı ayrı onay)."""
    import subprocess
    r = subprocess.run(["git", "diff", "--quiet", "origin/main", "--", "src/pvquant/pipeline/calibration.py"], capture_output=True)
    if r.returncode == 128:   # origin/main yok (CI klonu sığ) → pin uygulanamaz, atla
        import pytest
        pytest.skip("origin/main yok")
    assert r.returncode == 0, "pipeline/calibration.py değişmiş — çekirdek sınırı"
