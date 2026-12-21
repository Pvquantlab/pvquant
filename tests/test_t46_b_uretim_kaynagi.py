"""T4.6 B (B3) — veritabanısız birim testleri: 03_Kontroller/uretim.csv örneği ve üç çağrı yolunun santral ayarını okuması.

Okuma katmanı (_program_ham, sayac_oku, fiyat, bildirim) ikame edilir; program_df'in birleştirme kuralı ve hesap çekirdeği gerçektir. Nihai
sayılar ve gerçek SQL tests/test_db_t46_b_uretim_kaynagi.py içinde sınanır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.services import dengesizlik_service as ds
from pvquant.services import piyasa_service, sayac_service

TZ = "Europe/Istanbul"
SAAT = pd.DatetimeIndex([pd.Timestamp(f"2026-12-21T{h}:00:00+03:00") for h in (10, 11, 12)]).tz_convert("UTC")


def _ham(tenant_id, plant_id, gun):
    return pd.DataFrame({"ts_utc": SAAT, "gercek_kw": [100.0, 200.0, 300.0], "kgup_kw": [150.0, 150.0, 150.0], "naif_kw": [None, None, None]})


def _sayac(satirlar: dict):
    def oku(tenant_id, plant_id, bas, bit):
        if not satirlar:
            return pd.DataFrame(columns=["kaynak", "veris_kwh", "cekis_kwh", "nitelik", "n_dilim"], index=pd.DatetimeIndex([], tz="UTC", name="ts_utc"))
        idx = pd.DatetimeIndex(list(satirlar), name="ts_utc")
        return pd.DataFrame({"kaynak": "osos", "veris_kwh": [v[0] for v in satirlar.values()], "cekis_kwh": [v[2] if len(v) > 2 else None for v in satirlar.values()],
                             "nitelik": [v[1] for v in satirlar.values()], "n_dilim": 4}, index=idx)
    return oku


CSV_SAYAC = {SAAT[0]: (0.0, "olculmus"), SAAT[2]: (250.0, "tahmini")}   # ikinci saatte sayaç satırı yok


def test_uretim_csv_ornegi(monkeypatch):
    monkeypatch.setattr(ds, "_program_ham", _ham); monkeypatch.setattr(sayac_service, "sayac_oku", _sayac(CSV_SAYAC))
    sc = ds.program_df("t", "p", 30, "scada"); sy = ds.program_df("t", "p", 30, "sayac")
    assert list(sc["gercek_kw"]) == [100.0, 200.0, 300.0] and sc["gercek_kw"].sum() == 600.0 and set(sc["uretim_kaynak"]) == {"scada"}
    assert list(sy["gercek_kw"]) == [0.0, 200.0, 250.0] and sy["gercek_kw"].sum() == 450.0
    assert list(sy["uretim_kaynak"]) == ["sayac_olculmus", "scada", "sayac_tahmini"]
    assert list(sy["ts_utc"]) == list(sc["ts_utc"]) == list(SAAT)


@pytest.mark.parametrize("satirlar, beklenen, kaynak", [
    ({}, [100.0, 200.0, 300.0], ["scada"] * 3),                                                         # sayaç hiç yok → SCADA; sıfır uydurulmaz
    ({SAAT[0]: (None, "yok"), SAAT[1]: (np.nan, "olculmus")}, [100.0, 200.0, 300.0], ["scada"] * 3),   # veriş değeri boş satır → SCADA
    ({SAAT[1]: (0.0, "doldurulmus")}, [100.0, 0.0, 300.0], ["scada", "sayac_tahmini", "scada"]),       # doldurulmuş sıfır: sayaç değeri, tahmini etiketi
    ({pd.Timestamp("2026-12-21T05:00:00Z"): (999.0, "olculmus")}, [100.0, 200.0, 300.0], ["scada"] * 3)])   # SCADA'da olmayan saat eklenmez
def test_sayac_eksikse_scada_kalir(monkeypatch, satirlar, beklenen, kaynak):
    monkeypatch.setattr(ds, "_program_ham", _ham); monkeypatch.setattr(sayac_service, "sayac_oku", _sayac(satirlar))
    sy = ds.program_df("t", "p", 30, "sayac")
    assert list(sy["gercek_kw"]) == beklenen and list(sy["uretim_kaynak"]) == kaynak and len(sy) == 3


def test_iki_kaynak_da_yokken_bos(monkeypatch):
    monkeypatch.setattr(ds, "_program_ham", lambda *a: pd.DataFrame({"ts_utc": pd.DatetimeIndex([], tz="UTC"), "gercek_kw": [], "kgup_kw": [], "naif_kw": []}))
    monkeypatch.setattr(sayac_service, "sayac_oku", _sayac(CSV_SAYAC))
    assert ds.program_df("t", "p", 30, "sayac").empty and ds.program_df("t", "p", 30, "scada").empty


@pytest.fixture()
def izli(monkeypatch):
    """program_df çağrılarını (santral, üretim) olarak kaydeder; çerçeve üretim kaynağına göre FARKLI döner (sayaç = SCADA'nın yarısı)."""
    cagri = []
    idx = pd.date_range("2026-12-19T21:00:00Z", periods=48, freq="h")

    def pdf(tenant_id, plant_id, gun=90, uretim="scada"):
        cagri.append((str(plant_id), uretim))
        g = np.full(48, 1000.0) * (0.5 if uretim == "sayac" else 1.0)
        return pd.DataFrame({"ts_utc": idx, "gercek_kw": g, "kgup_kw": 1000.0, "naif_kw": 1000.0,
                             "uretim_kaynak": "sayac_olculmus" if uretim == "sayac" else "scada", "cekis_kw": np.nan})
    monkeypatch.setattr(ds, "program_df", pdf)
    monkeypatch.setattr(ds, "bildirilen_serisi", lambda *a, **k: pd.Series(dtype=float))
    monkeypatch.setattr(ds, "_ariza", lambda *a, **k: 0)
    monkeypatch.setattr(piyasa_service, "fiyatlar", lambda index, *a, **k: pd.DataFrame({"ptf": 2000.0, "smf": 2200.0, "yon": "acik", "kaynak": "epias"}, index=pd.DatetimeIndex(index)))
    return cagri


@pytest.mark.parametrize("pj, beklenen, mwh", [({"segment": "lisansli_serbest", "uzlastirma_girdi": "sayac"}, "sayac", 24.0), ({"segment": "lisansli_serbest"}, "scada", 48.0),
                                               ({"segment": "lisansli_serbest", "uzlastirma_girdi": "bilinmeyen"}, "scada", 48.0),
                                               ('{"segment": "lisansli_serbest", "uzlastirma_girdi": "sayac"}', "sayac", 24.0)])   # params_json metin olarak da gelebilir
def test_simulasyon_santral_ayarini_okur(izli, pj, beklenen, mwh):
    sim = ds.simulasyon("t", {"id": "p1", "params_json": pj}, gun=30)
    assert izli == [("p1", beklenen)]
    assert sum(a["uretim_mwh"] for a in sim["aylar"]) == pytest.approx(mwh) and sim["uretim_kaynak"]["secim"] == beklenen
    assert sim["uretim_kaynak"]["sayac_olculmus_saat"] == (48 if beklenen == "sayac" else 0) and sim["uretim_kaynak"]["scada_saat"] == (0 if beklenen == "sayac" else 48)


def test_uretim_kunyesi_bicimi():
    assert ds.uretim_kunyesi("scada") == {"secim": "scada", "etiket": ds.URETIM_SECENEKLERI["scada"], "sayac_olculmus_saat": 0, "sayac_tahmini_saat": 0, "scada_saat": 0}
    k = ds.uretim_kunyesi("sayac", ["sayac_olculmus", "scada", "sayac_tahmini", "sayac_olculmus"])
    assert (k["sayac_olculmus_saat"], k["sayac_tahmini_saat"], k["scada_saat"]) == (2, 1, 1)
    assert ds._uretim_izi("sayac", None) == {"uretim": "sayac", "sayac_saat": 0}
