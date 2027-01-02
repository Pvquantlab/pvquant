"""Faz 3 tur 2 P1 (ZR-04 / FD-09, AT-28): rejim alt toplamları = portföy toplamı; santral-saat kapsamı yanıtta; `portfoy_kapsama_saf` (Faz 2) ile aynı sayı."""
from __future__ import annotations

import pytest

from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import portfoy_finans as pf
from pvquant.services import finansal_etki_service as fe


def _b(kod, tutar, taban=None, kapsam=24, beklenen=24):
    return fn.Bilesen(kod, kod, tutar_tl=tutar, nitelik="hesaplanan", kapsam_saat=kapsam, beklenen_saat=beklenen, taban=taban).sozluk()


def _ozet(rejim, gelir, edt, kupst, kapsam=24):
    nakit = [_b("satis_geliri", gelir, "pozisyon_ptf" if rejim == "ptf" else "pozisyon_tarife", kapsam), _b("dengesizlik", edt, "edt_brut", kapsam), _b("kupst", kupst, None, kapsam)]
    top = fn.toplam([fn.Bilesen(**{k: v for k, v in x.items() if k in ("kod", "ad", "tutar_tl", "nitelik", "toplanir", "taban")}) for x in nakit])
    return {"bilesenler": nakit, "toplam": top, "uretim": {"planlanan": {"mwh": 10.0}, "gerceklesen": {"mwh": 9.0}, "sapma": {"mwh": -1.0, "pct": -10.0}},
            "mercekler": {"nakit": {"bilesenler": nakit, "toplam": top}, "rejim": rejim, "dengesizlik_sorumlusu": {"sorumlu": "santral"}},
            "meta": {"cikti_surumu": "1.2", "segment": "lisansli_serbest", "rejim": rejim, "hesap_durumu": "tam"}, "uyarilar": [], "donem": {"kod": "2026-11"}}


def test_rejim_alt_toplami_esittir_toplam_ve_kapsam():
    oz = {"PTF-1": _ozet("ptf", 1000.0, -100.0, -10.0), "PTF-2": _ozet("ptf", 500.0, 20.0, 0.0, kapsam=20), "Sabit": _ozet("sabit", 800.0, -50.0, -5.0), "YEKDEM": _ozet("yekdem", 1200.0, 0.0, -20.0)}
    r = pf.birlestir(oz, None, None, "2026-11")
    rej = r["kapsam"]["rejim_alt_toplam"]
    assert set(rej) == {"ptf", "sabit", "yekdem"} and rej["ptf"]["santral"] == 2
    assert sum(v["tutar_tl"] for v in rej.values()) == pytest.approx(r["toplam"]["tutar_tl"], abs=0.01)
    assert r["kapsam"]["santral_saat_kapsam"] == 92 and r["kapsam"]["santral_saat_beklenen"] == 96 and r["kapsam"]["saat_tamlik"]["kismi_santral"] == ["PTF-2"]
    # Faz 2 yolu ile aynı sayı (portfoy_kapsama_saf satır sözleşmesi)
    sat = [{"ad": s["ad"], "kapsam_saat": s["kapsam_saat"], "beklenen_saat": s["beklenen_saat"], "rejim": s["rejim"], "toplam": s["toplam"], "uyarilar": []} for s in r["santraller"]]
    f2 = fe.portfoy_kapsama_saf(sat)
    assert f2["santral_saat_kapsam"] == r["kapsam"]["santral_saat_kapsam"] and f2["rejim_alt_toplam"]["ptf"]["tutar_tl"] == rej["ptf"]["tutar_tl"]
    assert r["rejimler"] == rej and r["kismi"]["etiket"] == "tam"
