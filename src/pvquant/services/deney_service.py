"""Adaptif Meteoroloji M3 (09.12.2026) — RAPOR-ONLY karşılaştırmalı kalibrasyon deneyi.

Aynı ölçüm penceresi, aynı eğitim dilimi, aynı model ayarları ve aynı kabul kapısıyla birden çok meteo kaynak PLANI'nı yan yana
uydurur; hiçbir kayıt yazmaz (calibrations/ml_models dokunulmaz), şampiyon değişmez, kaynak terfisi yoktur.
Zaman sırasıyla üç dilim: EĞİTİM (ilk %60) → KAYNAK-SEÇİM DOĞRULAMASI (%20) → DOKUNULMAMIŞ NİHAİ HOLDOUT (son %20; kalibre_et'in
holdout payıyla aynı son dilim). Metrikler plan başına değil, TÜM planların geçerli tahmin ürettiği ORTAK saatlerde hesaplanır
(WMAPE, MAE, RMSE, MBE, n; eşik üstü ölçüm saatleri). Kabul durumu `mod_b_kapisi` ile (eşikler değişmez; challenger kıyası yok,
çünkü rapor). Sınırlar: en çok 4 plan, planlar sıralı (dış kaynak isteği aynı anda bir), iptal kancası, plan başına süre ölçümü,
meteo önbelleği (motor) yeniden kullanılır. Üstünlük iddiası üretmez: yalnız sayısal fark + n + kapsama; hüküm okuyucunun."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from pvquant.services import calib_service as cs

AZAMI_PLAN = 4
PAYLAR = (0.6, 0.8)   # eğitim | doğrulama | holdout kesimleri (kümülatif)
ESIK_KW = 1.0


def plan_listesi(planlar) -> list[dict]:
    """SAF: plan sözlüklerini doğrular (sunucu tarafı), tekilleştirir, en çok AZAMI_PLAN. Boş → [otomatik]."""
    out: list[dict] = []
    for p in (planlar or [{}]):
        d = cs.meteo_plani(p or {}).sozluk()
        if d not in out:
            out.append(d)
    if len(out) > AZAMI_PLAN:
        raise ValueError(f"en çok {AZAMI_PLAN} plan karşılaştırılır ({len(out)} verildi)")
    return out


def _metrikler(pred: pd.Series, gercek: pd.Series, esik: float = ESIK_KW) -> dict:
    """SAF: eşik üstü (gündüz) ölçüm saatlerinde WMAPE/MAE/RMSE/MBE/n. n<1 → None'lar."""
    g = pd.to_numeric(gercek, errors="coerce")
    p = pd.to_numeric(pred, errors="coerce").reindex(g.index)
    m = (g > esik) & p.notna()
    n = int(m.sum())
    if n == 0:
        return {"n": 0, "wmape_pct": None, "mae_kw": None, "rmse_kw": None, "mbe_kw": None}
    f = (p[m] - g[m]).astype(float)
    return {"n": n, "wmape_pct": round(float(f.abs().sum() / g[m].sum() * 100.0), 2), "mae_kw": round(float(f.abs().mean()), 2),
            "rmse_kw": round(float(np.sqrt((f ** 2).mean())), 2), "mbe_kw": round(float(f.mean()), 2)}


def _dilimler(pw: pd.Series) -> tuple[pd.Timestamp, pd.Timestamp]:
    n = len(pw)
    return pw.index[int(n * PAYLAR[0])], pw.index[int(n * PAYLAR[1])]


def _scada_kes(scada, bit):
    from pvquant.io.scada import SCADAData
    def _d(s):
        return None if s is None else s[s.index < bit]
    return SCADAData(power_kw=_d(scada.power_kw), energy_kwh=_d(scada.energy_kwh), poa_irradiance=_d(scada.poa_irradiance),
                     temp_ambient=_d(scada.temp_ambient), temp_module=_d(scada.temp_module), wind_speed=_d(scada.wind_speed),
                     plant_name=scada.plant_name, timestep_minutes=scada.timestep_minutes)


def _varsayilan_uydur(scada_e, meteo, spec, scada_tum):
    """Üretimle aynı bayraklarla eğitim dilimine uydurur; tüm pencere için saatlik tahmin serisi döner."""
    from pvquant.pipeline.forecast import forecast_7day
    cr = cs.calibrate_from_scada(scada=scada_e, historical_meteo=meteo, plant=spec, fit_bg=True, fit_eta_bos=True, clean_outliers=True, threshold_kw=ESIK_KW)
    pred = forecast_7day(meteo, cr.plant, measured_poa=scada_tum.poa_irradiance).hourly["p_ac_kw"]
    return cr, pred


def karsilastir(tenant_id, plant: dict, planlar, *, pencere: str = "otomatik", scada=None, kirpma_pw=None, pb: dict | None = None,
                ilerleme=None, iptal=None, meteo_getir=None, uydur=None) -> dict:
    """Rapor-only deney. `scada` verilmezse `_scada_data` (DB, yalnız okuma). `ilerleme(adim, toplam, mesaj)`, `iptal() -> bool`.
    `meteo_getir(plant, idx, meteo_plan=)` ve `uydur(scada_e, meteo, spec, scada_tum)` enjekte edilebilir (test / dosya)."""
    t0 = time.perf_counter()
    planlar = plan_listesi(planlar)
    if scada is None:
        _r = cs._scada_data(tenant_id, plant, kirpma_dondur=True, pencere=pencere)
        scada, _kirpma, pb = (_r[0], _r[1], dict(_r[2])) if isinstance(_r, tuple) else (_r, None, {"sinif": "operasyonel"})
    pb = pb or {"sinif": pencere}
    pw = scada.power_kw.dropna().sort_index()
    rapor: dict = {"rapor": True, "yazma": "hayır — kayıt yok, şampiyon değişmez, kaynak terfisi yok", "pencere": pb, "planlar": [], "ortak_saat": {},
                   "dilimler": None, "esik_kw": ESIK_KW, "sure_sn": None, "not": "Metrikler tüm planların geçerli tahmin ürettiği ORTAK saatlerde; kabul = "
                   "Mod B kapısı (eşikler aynen, challenger kıyası yok). Sayısal fark üstünlük iddiası değildir; n ve kapsamayla birlikte okunur."}
    asgari = 3 * cs.HOLDOUT_ASGARI_SAAT
    if len(pw) < asgari:
        rapor["hata"] = f"deney için yetersiz ölçüm ({len(pw)} saat < {asgari})"
        rapor["sure_sn"] = round(time.perf_counter() - t0, 1)
        return rapor
    k1, k2 = _dilimler(pw)
    rapor["dilimler"] = {"egitim": {"bas": pw.index.min().isoformat(), "bit": k1.isoformat(), "saat": int((pw.index < k1).sum())},
                         "dogrulama": {"bas": k1.isoformat(), "bit": k2.isoformat(), "saat": int(((pw.index >= k1) & (pw.index < k2)).sum())},
                         "holdout": {"bas": k2.isoformat(), "bit": pw.index.max().isoformat(), "saat": int((pw.index >= k2).sum())}}
    scada_e = _scada_kes(scada, k1)
    spec = cs._plant_spec(plant)
    getir = meteo_getir or cs._meteo
    uydur = uydur or _varsayilan_uydur
    tahminler: dict[int, pd.Series] = {}
    for i, plan in enumerate(planlar):
        kayit = {"plan": plan, "uygulandi": False, "neden": None, "meteo": None, "kaynaklar": None, "kapsama": None, "eta_bos": None, "bg": None,
                 "egitim_saat": None, "sapma_pct": None, "kabul": None, "dogrulama": None, "holdout": None, "kendi_holdout": None, "sure_sn": None}
        rapor["planlar"].append(kayit)
        if iptal and iptal():
            kayit["neden"] = "iptal edildi"
            continue
        if ilerleme:
            ilerleme(i + 1, len(planlar), f"plan {i + 1}/{len(planlar)}: meteo alınıyor ({', '.join(f'{k} {v}' for k, v in plan.items() if v != 'otomatik') or 'otomatik'})")
        tp = time.perf_counter()
        try:
            md = getir(plant, scada.power_kw.index, meteo_plan=plan) if any(v != "otomatik" for v in plan.values()) else getir(plant, scada.power_kw.index)
        except Exception as e:   # noqa: BLE001 — kaynak kapsamıyor / erişim yok: plan dürüstçe «uygulanamadı»
            kayit["neden"] = f"meteo alınamadı: {type(e).__name__}: {e}"[:300]
            kayit["sure_sn"] = round(time.perf_counter() - tp, 1)
            continue
        kunye = getattr(md, "kunye", None) or {}
        bil = kunye.get("bilesenler") or {}
        kayit["meteo"] = {"kaynak": getattr(md, "kaynak", None), "etiket": getattr(md, "nwp_model", None), "kunye": kunye}
        kayit["kaynaklar"] = {b: (bil.get(b) or {}).get("kaynak") for b in ("ghi", "temp", "wind")}
        kayit["kapsama"] = {b: (bil.get(b) or {}).get("kapsama") for b in ("ghi", "temp", "wind")}
        if ilerleme:
            ilerleme(i + 1, len(planlar), f"plan {i + 1}/{len(planlar)}: uydurma ve tahmin")
        try:
            cr, pred = uydur(scada_e, md, spec, scada)
        except Exception as e:   # noqa: BLE001
            kayit["neden"] = f"uydurma başarısız: {type(e).__name__}: {e}"[:300]
            kayit["sure_sn"] = round(time.perf_counter() - tp, 1)
            continue
        pred = pd.to_numeric(pd.Series(pred), errors="coerce")
        kayit.update(uygulandi=True, eta_bos=getattr(cr, "eta_bos", None), bg=getattr(cr, "bg", None), egitim_saat=getattr(cr, "n_valid_hours", None),
                     sapma_pct=getattr(getattr(cr, "validation_after", None), "total_deviation_pct", None))
        # planın KENDİ holdout'u (kabul kapısı için; ortak küme sonra)
        g_h = pw[pw.index >= k2]
        kh = _metrikler(pred, g_h)
        kayit["kendi_holdout"] = kh
        gun = (g_h.index.max() - g_h.index.min()).total_seconds() / 86400.0 if len(g_h) else None
        ok, neden = cs.mod_b_kapisi(cr.n_valid_hours, kh["wmape_pct"], kayit["sapma_pct"], onceki_holdout_wmape_pct=None, eta_bos=cr.eta_bos,
                                    holdout_saat=kh["n"], holdout_gun=gun)
        kayit["kabul"] = {"gecti": bool(ok), "sebep": neden}
        tahminler[i] = pred
        kayit["sure_sn"] = round(time.perf_counter() - tp, 1)
    # ORTAK saatler: tüm uygulanan planların geçerli tahmini olan ve eşik üstü ölçüm bulunan saatler
    if tahminler:
        ortak_idx = None
        for p in tahminler.values():
            ix = p.dropna().index
            ortak_idx = ix if ortak_idx is None else ortak_idx.intersection(ix)
        for ad, m in (("dogrulama", (pw.index >= k1) & (pw.index < k2)), ("holdout", pw.index >= k2)):
            g = pw[m]
            g = g[g.index.isin(ortak_idx)]
            g = g[g > ESIK_KW]
            rapor["ortak_saat"][ad] = len(g)
            for i, p in tahminler.items():
                rapor["planlar"][i][ad] = _metrikler(p, g)
    rapor["uygulanan_plan"] = len(tahminler)
    rapor["sure_sn"] = round(time.perf_counter() - t0, 1)
    return rapor
