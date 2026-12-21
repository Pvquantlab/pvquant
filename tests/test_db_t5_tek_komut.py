"""T5 — tek komutun SAHA kipi gerçek TimescaleDB üzerinde: arşivden salt okunur A / B / H; kiracı bağlamı (RLS); yazma yok."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t5_db_yardimci import iki_kurulus, kosu_yaz, olcum_yaz, tablo_parmak_izi  # noqa: E402, F401 — fixture

from pvquant.services.degerlendirme import model_kiyas as mk  # noqa: E402
from pvquant.services.degerlendirme import sentetik as sn  # noqa: E402

KOK = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("t5_degerlendir_db", KOK / "scripts" / "t5_degerlendir.py")
td = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(td)
BAS, BIT = "2026-12-12", "2026-12-13"


def test_db_saha_kipi_arsivden_okur_yazmaz_ve_baska_kurulusu_gormez(iki_kurulus, tmp_path):   # noqa: F811
    (t1, p1), (t2, _p2) = iki_kurulus["K1"], iki_kurulus["K2"]
    asli = sn.kabul_satirlari()
    kosu_yaz(t1, p1["id"], asli[asli["tenant_id"] == "K1"])
    olcum_yaz(t1, p1["id"], asli.drop_duplicates("ts_utc").set_index("ts_utc")["gercek_kw"])
    once = tablo_parmak_izi(t1)
    kod = td.calistir(tmp_path / "a", ("A",), {"kurulus": t1, "santral": p1["id"], "bas": BAS, "bit": BIT})
    assert kod == 0 and tablo_parmak_izi(t1) == once, "saha kipi salt okunur olmalı"
    d = json.loads((tmp_path / "a" / "t5_degerlendirme.json").read_text(encoding="utf-8"))
    s = d["saha"]
    assert s["durum"] == "var" and s["kapsam"]["kurulus"] == t1 and s["kapsam"]["santral"] == p1["id"]
    dogrudan = mk.model_kiyas(t1, p1, pd.Timestamp(BAS, tz="UTC"), pd.Timestamp(BIT, tz="UTC"))
    assert s["A"]["kovalar"]["00-24"]["uclu"]["mod"]["C"]["wmape_pct"] == pytest.approx(dogrudan["kovalar"]["00-24"]["uclu"]["mod"]["C"]["wmape_pct"])
    assert s["A"]["kunye"]["veri_turu"] == "ileriye_donuk" and s["A"]["kunye"]["kapsam"] == {"kurulus": t1, "santral": p1["id"]}
    assert "B" in s and "H" in s and list(d["paketler"]) == ["A"]
    # başka kuruluşun bağlamıyla aynı santral: yok (RLS); hiçbir sayı dönmez
    td.calistir(tmp_path / "b", ("A",), {"kurulus": t2, "santral": p1["id"], "bas": BAS, "bit": BIT})
    yabanci = json.loads((tmp_path / "b" / "t5_degerlendirme.json").read_text(encoding="utf-8"))["saha"]
    assert yabanci == {"durum": "yok", "neden": "santral bu kuruluşta bulunamadı"}
