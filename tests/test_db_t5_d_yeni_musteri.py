"""T5-D — gerçek TimescaleDB: aday akışı santralin ölçümünü ve etkin kalibrasyonunu OKUR, hiçbir tabloya yazmaz. Kabul maddesi:
«Etkin kalibrasyon ve model tablosunda fark sıfır olsun»."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t5_db_yardimci import iki_kurulus, olcum_yaz, tablo_parmak_izi  # noqa: F401 — fixture

from pvquant.db import sistem_baglami
from pvquant.services.degerlendirme import sentetik as sn
from pvquant.services.degerlendirme import yeni_musteri as ym

HAVA = sn.meteo("2026-04-01", 100)


def _uretim(plant: dict, gurultu: float, tohum: int) -> pd.Series:
    p = sn.model_ciktisi(HAVA, sn.plant_spec(plant, {"eta_bos": 0.85}))["p_ac_kw"].astype(float)
    return (p * np.exp(np.random.default_rng(tohum).normal(0.0, gurultu, len(p)))).clip(lower=0.0, upper=float(plant["capacity_kwp"])).iloc[: 90 * 24]   # tepe kurulu gücü aşmaz (veri denetimi engeli tetiklenmesin)


def test_db_aday_akisi_olcer_ama_yazmaz_etkin_kalibrasyon_ve_model_tablosu_ayni(iki_kurulus):   # noqa: F811
    (t1, p1), (t2, p2) = iki_kurulus["K1"], iki_kurulus["K2"]
    for p in (p1, p2):
        p["params_json"] = {**p["params_json"], "izleyici": "sabit", "olcum_siniri": "inverter_ac"}
    olcum_yaz(t1, p1["id"], _uretim(p1, 0.03, 7))
    olcum_yaz(t2, p2["id"], _uretim(p2, 0.25, 11))
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO calibrations(tenant_id, plant_id, mode, params_json, quality_json, n_valid_hours, active) "
                       "VALUES(:t, :p, 'B', '{\"eta_bos\": 0.85}', '{\"wmape_holdout_pct\": 2.0}', 900, true)"), {"t": t2, "p": p2["id"]})
    once = {t: tablo_parmak_izi(t) for t in (t1, t2)}
    getir = lambda plant, idx: HAVA   # noqa: E731 — deney yolunda meteoroloji çağıran tarafından verilir (ağ yok)
    r1 = ym.santral_degerlendir(t1, p1, getir)
    r2 = ym.santral_degerlendir(t2, p2, getir)
    assert {t: tablo_parmak_izi(t) for t in (t1, t2)} == once, "aday akışı hiçbir tabloya yazmamalı"
    with sistem_baglami() as s:
        assert s.execute(text("SELECT count(*) FROM calibrations WHERE tenant_id=:t"), {"t": t1}).scalar() == 0      # yeni santral: etkin kayıt YAZILMADI
        assert s.execute(text("SELECT count(*) FROM ml_models WHERE tenant_id IN (:a, :b)"), {"a": t1, "b": t2}).scalar() == 0
    # K1: etkin kalibrasyonu olmayan yeni santral → aday B ölçüldü, öneri B (kayıt yok)
    assert r1["mevcut"] is None and r1["onerilen_mod"] == "B" and r1["aday"]["kapi"]["gecti"] is True
    assert r1["kunye"]["kapsam"] == {"kurulus": t1, "santral": p1["id"]} and r1["kunye"]["veri_turu"] == "gecmise_donuk"
    assert r1["kullanilabilir"]["gun"] == 90
    # K2: iyi etkin kalibrasyon (holdout %2) + zayıf aday → etkin kalibrasyon korunur
    assert r2["mevcut"]["mode"] == "B" and r2["mevcut"]["holdout_wmape_pct"] == 2.0 and r2["kunye"]["kalibrasyon_id"] == r2["mevcut"]["kalibrasyon_id"]
    assert r2["aday"]["kapi"]["gecti"] is False and r2["onerilen_mod"] == "B" and "etkin kalibrasyon korunur" in r2["neden"]


def test_db_olcumsuz_santral_ve_baska_kurulus_baglami(iki_kurulus):   # noqa: F811
    (t1, p1), (t2, _p2) = iki_kurulus["K1"], iki_kurulus["K2"]
    p1["params_json"] = {**p1["params_json"], "izleyici": "sabit", "olcum_siniri": "inverter_ac"}
    r = ym.santral_degerlendir(t1, p1, lambda plant, idx: HAVA)
    assert r["onerilen_mod"] == "A" and r["kullanilabilir"]["saat"] == 0
    olcum_yaz(t1, p1["id"], _uretim(p1, 0.03, 7))
    capraz = ym.santral_degerlendir(t2, p1, lambda plant, idx: HAVA)          # K2 bağlamıyla K1 santrali: RLS ölçüm vermez → ölçümsüz sayılır
    assert capraz["kullanilabilir"]["saat"] == 0 and capraz["aday"] is None
