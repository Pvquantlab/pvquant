"""K8.4 (19.12.2026): gölge koşusu meta verisi (saf) + finansal üretim özetinde farkın gerçek saat kümesi (sunucu değerleri).
Mevcut değerler (sapma.mwh/pct/yon/ortak_saat) değişmez; eksik ölçüm (NaN) ile gerçek sıfır (0 kW) ayrılır; küme boşsa None."""
import sys
sys.path.insert(0, "tests")
import numpy as np
import pandas as pd
import pytest

import test_finansal_etki_v2580 as t
from pvquant.services import finansal_etki_service as fe
from pvquant.services import golge_meta_service as gs

SIMDI = pd.Timestamp("2026-12-19T06:00:00Z")


def _kosu(gun_once: float, mode: str, saat: int = 2):
    return {"run_at": (SIMDI.normalize() - pd.Timedelta(days=gun_once) + pd.Timedelta(hours=saat)).to_pydatetime(), "mode": mode}


def test_golge_meta_yok_eski_var():
    y = gs.golge_meta_saf([], SIMDI, listede=False)
    assert y["durum"] == "yok" and y["son_kosu"] is None and y["modlar"] == [] and y["pencere"]["gun"] == 0 and y["listede"] is False
    e = gs.golge_meta_saf([_kosu(5, "A"), _kosu(5, "B")], SIMDI, listede=True)
    assert e["durum"] == "eski" and e["yas_saat"] > gs.GOLGE_META_ESKI_SAAT and e["modlar"] == ["A", "B"] and e["pencere"]["gun"] == 1
    v = gs.golge_meta_saf([_kosu(k, m) for k in range(0, 11) for m in ("A", "B", "C")], SIMDI, listede=True)
    assert v["durum"] == "var" and v["modlar"] == ["A", "B", "C"] and v["pencere"] == {"gun": 11, "hedef_gun": 30, "ilk_kosu": v["pencere"]["ilk_kosu"]}
    assert v["son_kosu"] == (SIMDI.normalize() + pd.Timedelta(hours=2)).isoformat() and v["yas_saat"] == 4.0
    for d in (y, e, v):
        assert "aktivasyon kararı değildir" in d["not"] and not any(k in d for k in ("wmape", "picp", "kabul", "esik"))   # ima yok, eşik yok


def test_golge_meta_pencere_ve_gelecek_satir():
    # pencere dışı eski koşular gün sayısına girmez; simdi'den sonraki satır (saat dilimi hatası) sayılmaz; son gün modları yalnız o güne ait
    kos = [_kosu(40, "A"), _kosu(31, "B"), _kosu(29, "A"), _kosu(1, "A"), _kosu(0, "B"), {"run_at": (SIMDI + pd.Timedelta(hours=3)).to_pydatetime(), "mode": "C"}]
    m = gs.golge_meta_saf(kos, SIMDI, listede=True)
    assert m["pencere"]["gun"] == 3 and m["modlar"] == ["B"] and m["durum"] == "var"
    # tz'siz naive zamanlar UTC sayılır; string de kabul
    m2 = gs.golge_meta_saf([{"run_at": "2026-12-19T02:00:00+00:00", "mode": "c"}], SIMDI)
    assert m2["modlar"] == ["C"] and m2["listede"] is None


def _bagimsiz(df, iz):
    ger = df["gercek_kw"] / 1000.0; on = df["kgup_kw"] / 1000.0
    ortak = ger.notna() & on.notna()
    r = lambda s: None if s.notna().sum() == 0 else round(float(s.sum()), 3)
    return {"ortak_program": r(on[ortak]), "ortak_olculen": r(ger[ortak]), "olcumsuz_program": r(on[on.notna() & ger.isna()]),
            "programsiz_olculen": r(ger[ger.notna() & on.isna()]),
            "kume": {"ortak": int(ortak.sum()), "planlanan": int(on.notna().sum()), "olculen": int(ger.notna().sum()),
                     "program_olcumsuz": int((on.notna() & ger.isna()).sum()), "olculen_programsiz": int((ger.notna() & on.isna()).sum()), "izgara": len(iz)}}


def test_saat_kumesi_kismi_veri_bagimsiz_hesapla_eslesir():
    d, iz = t._izgara("2026-10-05")
    df = t._df(iz, gercek_yok=[10, 11], oneri_yok=[20])   # 2 ölçüm saati eksik, 1 program saati eksik
    o = fe.uretim_ozeti_saf(d, iz, df, None, "scada", None, 1000.0)
    b = _bagimsiz(df, iz); s = o["sapma"]
    assert s["ortak_program_mwh"] == b["ortak_program"] and s["ortak_olculen_mwh"] == b["ortak_olculen"]
    assert s["olcumsuz_program_mwh"] == b["olcumsuz_program"] and s["programsiz_olculen_mwh"] == b["programsiz_olculen"]
    assert s["saat_kumesi"] == b["kume"] == {"ortak": 21, "planlanan": 23, "olculen": 22, "program_olcumsuz": 2, "olculen_programsiz": 1, "izgara": 24}
    # mevcut değerler değişmedi ve tutarlı: fark = ortak ölçülen − ortak program
    assert s["mwh"] == round(s["ortak_olculen_mwh"] - s["ortak_program_mwh"], 3) and s["ortak_saat"] == 21
    # toplamlar: planlanan = ortak program + ölçümsüz program; ölçülen = ortak ölçülen + programsız ölçülen
    assert o["planlanan"]["mwh"] == round(s["ortak_program_mwh"] + s["olcumsuz_program_mwh"], 3)
    assert o["gerceklesen"]["mwh"] == round(s["ortak_olculen_mwh"] + s["programsiz_olculen_mwh"], 3)


def test_saat_kumesi_tam_eksik_ve_gercek_sifir():
    d, iz = t._izgara("2026-10-05")
    tam = fe.uretim_ozeti_saf(d, iz, t._df(iz), None, "scada", None)["sapma"]
    assert tam["saat_kumesi"]["ortak"] == 24 == tam["saat_kumesi"]["planlanan"] == tam["saat_kumesi"]["olculen"] and tam["olcumsuz_program_mwh"] is None and tam["programsiz_olculen_mwh"] is None
    # tamamen eksik ölçüm: küme boş, toplamlar None (sıfır uydurulmaz); mevcut sapma None korunur
    bos = fe.uretim_ozeti_saf(d, iz, t._df(iz, gercek_yok=list(range(24))), None, "scada", None)["sapma"]
    assert bos["mwh"] is None and bos["ortak_program_mwh"] is None and bos["ortak_olculen_mwh"] is None and bos["saat_kumesi"]["ortak"] == 0 and bos["saat_kumesi"]["olculen"] == 0
    assert bos["olcumsuz_program_mwh"] == fe.uretim_ozeti_saf(d, iz, t._df(iz), None, "scada", None)["planlanan"]["mwh"]
    # gerçek sıfır üretim: 0 kW ölçümdür → ortak kümede, ortak ölçülen 0.0 (None değil)
    df0 = t._df(iz); df0["gercek_kw"] = 0.0
    sif = fe.uretim_ozeti_saf(d, iz, df0, None, "scada", None)["sapma"]
    assert sif["saat_kumesi"]["ortak"] == 24 and sif["ortak_olculen_mwh"] == 0.0 and sif["ortak_program_mwh"] > 0 and sif["mwh"] == round(-sif["ortak_program_mwh"], 3)


def test_summary_golge_sarmalayici_hata_yutar_ve_degeri_gecirir(monkeypatch):
    """Özet ucu: gölge meta alınamazsa None (uç düşmez, NameError yok — CI 50460817309 dersi); alınırsa aynen geçer."""
    import apps.api.main as m
    from pvquant.services import golge_meta_service as g
    monkeypatch.setattr(g, "golge_meta", lambda t, p: (_ for _ in ()).throw(RuntimeError("DB yok")))
    assert m._golge_meta_guvenli("t", "p") is None
    monkeypatch.setattr(g, "golge_meta", lambda t, p: {"durum": "var", "modlar": ["A"]})
    assert m._golge_meta_guvenli("t", "p") == {"durum": "var", "modlar": ["A"]}
