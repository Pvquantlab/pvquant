"""T5-B — gerçek TimescaleDB üzerinde F4b kıyası: gölge A/B/C koşuları program kuralıyla (D-1 kesimi öncesi son döngü) seçilir; ölçüm,
fiyat ve kural ürünün kendi girdi toplayıcısından gelir. Fiyat kaynağı sabitlenir (ağ yok). Salt okunur."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t5_db_yardimci import iki_kurulus, kosu_yaz, olcum_yaz, tablo_parmak_izi  # noqa: F401 — fixture

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.services import piyasa_service
from pvquant.services.degerlendirme import maliyet_kiyas as mq

GUN = pd.date_range("2026-12-14T21:00Z", periods=24, freq="h")       # teslim günü 15.12.2026 (İstanbul)
BAS, BIT = GUN[0], GUN[-1] + pd.Timedelta(hours=1)


def _fiyat(index, *a, **k) -> pd.DataFrame:
    idx = pd.DatetimeIndex(index)
    cift = idx.hour % 2 == 0
    return pd.DataFrame({"ptf": 3000.0, "smf": np.where(cift, 3500.0, 2500.0), "yon": np.where(cift, "acik", "fazla"), "kaynak": "epias"}, index=idx)


@pytest.fixture(autouse=True)
def _sabit_fiyat(monkeypatch):
    monkeypatch.setattr(piyasa_service, "fiyatlar", _fiyat)


def _gercek() -> pd.Series:
    h = GUN.tz_convert("Europe/Istanbul").hour.values
    return pd.Series(np.round(600.0 * np.clip(np.sin((h - 7) / 10 * np.pi), 0, None), 1), index=GUN)


CARPAN = {"A": 1.15, "B": 0.95, "C": 1.03}


def _kosular(tenant: str, kimlik: str, run_at: str, dongu: str, ek: float = 0.0, etiket: str = "golge", modlar="ABC") -> pd.DataFrame:
    g = _gercek()
    return pd.concat([pd.DataFrame({"tenant_id": tenant, "plant_id": "S", "ts_utc": GUN, "run_at": pd.Timestamp(run_at), "run_id": f"{kimlik}-{m}", "mode": m,
                                    "etiket": etiket, "model": "hybrid_residual" if m == "C" else "barhdadi_bennis", "meteo_source": "acik-nwp",
                                    "nwp_kosu_zamani": pd.Timestamp(dongu), "geri_dusus": None, "p50_kw": g.values * CARPAN[m] + ek, "p10_kw": np.nan, "p90_kw": np.nan})
                      for m in modlar])


def test_db_program_kuraliyla_uc_modelin_maliyeti_saf_hesapla_ayni_ve_yazma_yok(iki_kurulus):   # noqa: F811
    t1, p1 = iki_kurulus["K1"]
    kosu_yaz(t1, p1["id"], _kosular("K1", "son", "2026-12-14T08:00Z", "2026-12-14T06:00Z"))                      # kesimden (12:30 UTC) önceki son döngü
    kosu_yaz(t1, p1["id"], _kosular("K1", "erken", "2026-12-13T20:00Z", "2026-12-13T18:00Z", ek=40.0))           # daha erken döngü: programa kaynak değil
    kosu_yaz(t1, p1["id"], _kosular("K1", "gec", "2026-12-14T13:00Z", "2026-12-14T12:00Z", ek=-40.0))            # kesimden sonra
    kosu_yaz(t1, p1["id"], _kosular("K1", "yayin", "2026-12-14T08:05Z", "2026-12-14T06:00Z", ek=5.0, etiket="yayin", modlar="B"))   # müşteri kanalı: model değil
    olcum_yaz(t1, p1["id"], _gercek())
    once = tablo_parmak_izi(t1)
    r = mq.maliyet_kiyas(t1, p1, BAS, BIT)
    assert tablo_parmak_izi(t1) == once, "F4b kıyası salt okunur olmalı"
    u = r["uclu"]
    assert u["saat"] == 24 and u["gun"] == 1 and r["kunye"]["segment"] == "lisansli_serbest" and r["kunye"]["uretim_secimi"] == "scada"
    assert r["kunye"]["secim"]["kural"] == "program" and r["kunye"]["secim"]["dislanan"]["kesimden_sonra"] == 72
    assert r["kunye"]["secim"]["kanal_satir"]["yayin"] == 24
    # aynı girdilerle SAF hesap (yalnız «son» döngünün programları) birebir aynı sonucu verir
    g = _gercek()
    saf = mq.program_maliyetleri({m: g * CARPAN[m] for m in "ABC"}, g, _fiyat(GUN), kat=d.Katsayilar(), segment="lisansli_serbest")
    for m in "ABC":
        for a in ("tl", "edt_tl", "kupst_tl", "fark_tl"):
            assert u["mod"][m][a] == pytest.approx(saf["uclu"]["mod"][m][a], abs=1e-6), (m, a)
    assert u["mod"]["A"]["tl"] > u["mod"]["B"]["tl"] and u["mod"]["A"]["fark_tl"] < 0
    assert u["karsilastirilabilir_mwh"] == pytest.approx(float(g.sum()) / 1000.0)
    assert r["karar"]["durum"] == "beklemede" and r["bildirilen_referans"] is None


def test_db_baska_kurulus_ve_eksik_model_yanlis_fark_uretmez(iki_kurulus):   # noqa: F811
    (t1, p1), (t2, p2) = iki_kurulus["K1"], iki_kurulus["K2"]
    kosu_yaz(t1, p1["id"], _kosular("K1", "son", "2026-12-14T08:00Z", "2026-12-14T06:00Z", modlar="AB"))         # C hiç yok
    kosu_yaz(t2, p2["id"], _kosular("K2", "son", "2026-12-14T08:00Z", "2026-12-14T06:00Z", ek=300.0))
    olcum_yaz(t1, p1["id"], _gercek())
    olcum_yaz(t2, p2["id"], _gercek())
    r = mq.maliyet_kiyas(t1, p1, BAS, BIT)
    assert r["uclu"]["durum"] == "yok" and r["ikili"]["A-B"]["saat"] == 24 and r["ikili"]["B-C"]["durum"] == "yok"
    assert r["dislanan"]["C"]["program_eksik"] == 24
    capraz = mq.maliyet_kiyas(t2, p1, BAS, BIT)                                                                # K2 bağlamıyla K1 santrali
    assert capraz["saat"] == 0 and capraz["uclu"]["durum"] == "yok"
