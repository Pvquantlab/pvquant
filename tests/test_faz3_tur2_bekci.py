"""Faz 3 ikinci tur (P0, 04.12.2026) — BEKÇİLER: 01 §3 kusurlarını sabitleyen testler; ilk koşuda kırmızı yazıldı (05 P0), P1–P3 ile yeşile döner.

F-01  kayıtlı + anında karışık portföy toplamı = Σ santral nakit merceği toplamı; F0 öncesi (cikti_surumu < 1.2) kayıt toplanmaz; bileşenler `taban` taşır (FD-01..03)
F-03  tek başına ↔ DSG içi aynı saat kümesinde (H); bir üyedeki ölçüm boşluğu netleşme farkını yalnız boşluk saatleri kadar değiştirir (FD-05, NS-01..04)
B9    aynı katılımcının iki UEVÇB'si: KÜPST = Σ santral KÜPST (katılımcı birleştirmesi KÜPST'e uygulanmaz; KB-03)
B10   DSG üyesinde net sapma: UEÇM düşülür → DSG içi üye KÜPST'ü = tek santral yolunun KÜPST'ü (KB-02, Karar 14907)
Y-01  viewer `GET /v1/portfoyler/{id}` sözleşme alanlarını görmez
Y-11  santral kapsamı kısıtlı dış API anahtarı portföy düzeyi uçları okuyamaz (403; türetilmiş değer sızmaz)
Y-12  GÖP sonrası PTF (`kaynak='epias_gop'`) fiyat sayılır; «fiyat bulunamadı» satırı üretilmez
"""
from __future__ import annotations

import uuid
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_portfoy_dsg_db_v2591 import dsg as _dsg

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, tenant_baglami
from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import portfoy_finans as pf
from pvquant.ext.turkiye import dengesizlik as d
from pvquant.services import api_anahtar_service as ak
from pvquant.services import dengesizlik_service as ds
from pvquant.services import portfoy_dsg_service as sd

dsg = _dsg
BUGUN = date(2026, 9, 11)
TZ = "Europe/Istanbul"


# ---------------------------------------------------------------- yardımcılar (saf)
def _bilesen(kod, ad, tutar, taban, toplanir=True, nitelik="hesaplanan"):
    return {"kod": kod, "ad": ad, "tutar_tl": tutar, "alacak_tl": max(tutar, 0.0), "borc_tl": max(-tutar, 0.0), "nitelik": nitelik, "kaynak": "test",
            "kapsam_saat": 24, "beklenen_saat": 24, "kural_surumu": "edt-2026", "dayanak": None, "toplanir": toplanir, "notlar": [], "taban": taban}


def _ozet(satis, edt, kupst, *, cikti="1.2", kayitli=False, ref_gelir=None):
    """F0 biçimli (cikti 1.2) santral özeti: üst düzey `bilesenler` nakit listesi + bilgi satırları; `mercekler.nakit` ayrı. ref_gelir verilirse
    üst düzey listede UEVM×PTF geliri TOPLANIR işaretli ikinci bir gelir satırı bulunur (kayıtlı eski/karma biçim) — portföy yalnız nakit merceğini toplamalı."""
    nakit = [_bilesen("satis_geliri", "Enerji satışı (pozisyon × PTF)", satis, "pozisyon_ptf"), _bilesen("dengesizlik", "Enerji dengesizlik tutarı", edt, "edt_brut"),
             _bilesen("kupst", "KGÜP sapma tutarı", kupst, None)]
    ust = list(nakit)
    if ref_gelir is not None:
        ust = [_bilesen("satis_geliri", "Enerji satışı (UEVM × PTF)", ref_gelir, "uevm_ptf")] + ust[1:]
    nak_top = fn.toplam([fn.Bilesen(**{k: v for k, v in b.items()}) for b in nakit])
    return {"plant_id": str(uuid.uuid4()), "bilesenler": ust, "toplam": nak_top, "kayitli": kayitli, "uretim": {"planlanan": {"mwh": 10.0}, "gerceklesen": {"mwh": 9.0}, "sapma": {"mwh": -1.0, "pct": -10.0}},
            "mercekler": {"nakit": {"bilesenler": nakit, "toplam": nak_top, "etiket": "nakit"}, "performans": {"bilesenler": [], "toplam": None, "etiket": "performans"},
                          "varsayilan": "nakit", "rejim": "ptf", "dengesizlik_sorumlusu": {"sorumlu": "santral"}, "notlar": []},
            "meta": {"cikti_surumu": cikti, "segment": "lisansli_serbest", "hesap_durumu": "tam", "fiyat": {"epias_saat": 24, "senaryo_saat": 0}}, "donem": {"kod": "2026-11"}}


def _eski_ozet(gelir_uevm, edt_brut, kupst):
    """F0 ÖNCESİ (cikti 1.0) kayıt: gelir UEVM×PTF + brüt EDT aynı listede toplanır (K1 çift sayımı); mercekler yok."""
    bil = [_bilesen("satis_geliri", "Enerji satışı", gelir_uevm, None), _bilesen("dengesizlik", "Enerji dengesizlik tutarı", edt_brut, None), _bilesen("kupst", "KGÜP sapma tutarı", kupst, None)]
    top = fn.toplam([fn.Bilesen(**b) for b in bil])
    return {"plant_id": str(uuid.uuid4()), "bilesenler": bil, "toplam": top, "kayitli": True, "uretim": {"planlanan": {"mwh": 10.0}, "gerceklesen": {"mwh": 9.0}, "sapma": {"mwh": -1.0, "pct": -10.0}},
            "meta": {"cikti_surumu": "1.0", "segment": "lisansli_serbest", "hesap_durumu": "tam"}, "donem": {"kod": "2026-11"}}


# ---------------------------------------------------------------- F-01 / FD-01..03
def test_f01_portfoy_toplami_nakit_mercegi_toplamidir():
    o = {"GES A": _ozet(1000.0, -100.0, -50.0), "GES B": _ozet(800.0, 40.0, -10.0, kayitli=True, ref_gelir=1200.0)}
    r = pf.birlestir(o, None, {"GES A": 1000.0, "GES B": 800.0}, "2026-11")
    beklenen = sum(x["mercekler"]["nakit"]["toplam"]["tutar_tl"] for x in o.values())
    assert r["toplam"]["tutar_tl"] == pytest.approx(beklenen, abs=0.01), (r["toplam"], beklenen)   # 850 + 830 = 1.680; eski yol B'de 1.200 + 40 − 10 alırdı
    kod = {b["kod"]: b for b in r["bilesenler"] if b.get("toplanir")}
    assert kod["satis_geliri"]["taban"] == "pozisyon_ptf" and kod["dengesizlik"]["taban"] == "edt_brut"   # FD-03: portföy bileşenleri taban taşır
    assert kod["satis_geliri"]["tutar_tl"] == pytest.approx(1800.0, abs=0.01)


def test_f01_eski_bicimli_kayit_toplanmaz():
    o = {"GES A": _ozet(1000.0, -100.0, -50.0), "GES E": _eski_ozet(1200.0, -100.0, -50.0)}
    r = pf.birlestir(o, None, None, "2026-11")
    assert "GES E" in r["toplama_girmeyen"] and r["toplam"]["tutar_tl"] == pytest.approx(850.0, abs=0.01)
    assert any("eski biçim" in n or "cikti_surumu" in n for n in r["notlar"]), r["notlar"]


def test_f01_taban_bekcisi_portfoyde_calisir():
    """AT-02: `uevm_ptf` geliri ile `edt_brut` aynı portföy toplamında bulunamaz (bekçi fiilen çalışır)."""
    o = {"GES A": _ozet(1000.0, -100.0, -50.0)}
    o["GES A"]["mercekler"]["nakit"]["bilesenler"][0]["taban"] = "uevm_ptf"
    o["GES A"]["bilesenler"][0]["taban"] = "uevm_ptf"
    with pytest.raises(ValueError):
        pf.birlestir(o, None, None, "2026-11")


# ---------------------------------------------------------------- F-03 / FD-05 / NS-01..04 (DB)
def test_f03_olcum_boslugu_sahte_netlesme_farki_uretmez(dsg):
    tid, tid2, pid, tp, pl = dsg
    o = sd.donem(tid, pid, "2026-09-10", bugun=BUGUN)
    assert o["durum"] == "ok"
    b = o["bakislar"]                                                           # yeni: NS-01..04 bakışları
    assert b["saat_kumesi"]["h_saat"] == 24 and b["saat_kumesi"]["h_disi_saat"] == 0
    assert b["tek_basina_H_tl"] == pytest.approx(o["dsg"]["edt_tek_tl"], abs=0.5) and b["kural_H_tl"] == pytest.approx(o["dsg"]["edt_dsg_tl"], abs=0.5)
    assert b["netlesme_farki_H_tl"] == pytest.approx(o["dsg"]["edt_dsg_tl"] - o["dsg"]["edt_tek_tl"], abs=0.5)
    fark0 = b["netlesme_farki_H_tl"]
    # GES C'de 10 Eylül'ün öğleden sonrası (12 saat) ölçümsüz: H 12 saate düşer; fark yalnız kalan saatlerden
    with bakim_baglami() as s:
        s.execute(text("DELETE FROM scada_hourly WHERE tenant_id = CAST(:t AS uuid) AND plant_id = CAST(:p AS uuid) AND ts_utc >= :a AND ts_utc < :b"),
                  {"t": tid, "p": pl["C"], "a": pd.Timestamp("2026-09-10 12:00", tz=TZ).tz_convert("UTC").to_pydatetime(), "b": pd.Timestamp("2026-09-11", tz=TZ).tz_convert("UTC").to_pydatetime()})
    o2 = sd.donem(tid, pid, "2026-09-10", bugun=BUGUN)
    b2 = o2["bakislar"]
    assert b2["saat_kumesi"]["h_saat"] == 12 and b2["saat_kumesi"]["h_disi_saat"] == 24      # H dışı santral-saat: A 12 + B 12 (C'nin ölçümsüz saati hesaba girmez)
    assert b2["saat_kumesi"]["eksik_saat"]["GES C"] == 12 and b2["saat_kumesi"]["h_disi_uye"]["GES C"] == 0.0
    assert b2["tek_basina_H_tl"] == pytest.approx(o2["dsg"]["edt_tek_tl"], abs=0.5)                                 # tek başına da yalnız H'de
    assert b2["netlesme_farki_H_tl"] == pytest.approx(o2["dsg"]["edt_dsg_tl"] - o2["dsg"]["edt_tek_tl"], abs=0.5)
    assert abs(b2["netlesme_farki_H_tl"]) <= abs(fark0) + 0.5 or b2["netlesme_farki_H_tl"] * fark0 >= 0            # boşluk «lehte fark» üretmez
    assert b2["h_disi_tek_basina_tl"] is not None and b2["portfoy_dengesizlik_tl"] == pytest.approx(b2["kural_H_tl"] + b2["h_disi_tek_basina_tl"], abs=0.5)   # NS-04


# ---------------------------------------------------------------- B9 / B10 (saf)
def _saatler(gun: str):
    idx = pd.date_range(pd.Timestamp(gun, tz=TZ), periods=24, freq="h").tz_convert("UTC")
    h = idx.tz_convert(TZ).hour.values
    return idx, h


def _fiyat(idx):
    return pd.DataFrame({"ptf": 2500.0, "smf": 2700.0, "yon": "acik", "kaynak": "epias"}, index=idx)


def test_b9_kupst_uevcb_bazinda_toplanir():
    idx, h = _saatler("2026-11-10")
    prog = 10.0 * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None)              # MWh
    a = prog * 1.15; b = prog * 0.85                                             # karşıt sapmalar (katılımcı toplamında netleşir, KÜPST'te netleşmez)
    dfs = {"S1": pd.DataFrame({"ts_utc": idx, "gercek_kw": a * 1000, "kgup_kw": prog * 1000}), "S2": pd.DataFrame({"ts_utc": idx, "gercek_kw": b * 1000, "kgup_kw": prog * 1000})}
    kodlar = {"S1": "KAT-1", "S2": "KAT-1"}; seg = {"S1": "lisansli_serbest", "S2": "lisansli_serbest"}
    f = _fiyat(idx)
    kb = ds.katilimci_birlestir(dfs, kodlar, {}, seg, {}, {})
    r = ds.dsg_hesapla_df(kb["programlar"], f, segmentler=kb["segmentler"], ariza_sayilari=kb["ariza"], luy_istisnalar=kb["luy"], pozisyonlar=kb["pozisyonlar"])
    ptf, smf = f["ptf"], f["smf"]
    tek = sum(float(d.saatlik(pd.Series(prog, index=idx), pd.Series(x, index=idx), ptf, smf, yon="acik", segment="lisansli_serbest")["kupst"].sum()) for x in (a, b))
    assert tek > 0 and r["kupst_uye_tl"] == pytest.approx(tek, abs=1.0), (r["kupst_uye_tl"], tek)   # birleşik seri KÜPST'ü ~0 verirdi


def test_b10_dsg_uyesinde_net_sapma_uecm_dusulur():
    idx, h = _saatler("2026-11-10")
    prog = pd.Series(10.0 * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None), index=idx)
    ger = prog * 1.2; uecm = pd.Series(np.where(prog > 0, 0.5, 0.0), index=idx)
    f = _fiyat(idx)
    r = d.dsg_saatlik({"S1": prog, "S2": prog * 0.9}, {"S1": ger, "S2": prog * 0.95}, f["ptf"], f["smf"], yon="acik",
                      segmentler={"S1": "lisansli_serbest", "S2": "lisansli_serbest"}, uecm={"S1": uecm})
    tek = float(d.saatlik(prog, ger, f["ptf"], f["smf"], yon="acik", segment="lisansli_serbest", uecm_mwh=uecm)["kupst"].sum())
    brut = float(d.saatlik(prog, ger, f["ptf"], f["smf"], yon="acik", segment="lisansli_serbest")["kupst"].sum())
    assert tek < brut and float(r["uyeler"]["S1"]["kupst"].sum()) == pytest.approx(tek, abs=0.01)


# ---------------------------------------------------------------- Y-01 / Y-11 (DB, API)
def test_y01_viewer_sozlesme_alanlarini_gormez(dsg):
    tid, tid2, pid, tp, pl = dsg
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": "viewer", "exp": 0}
    try:
        c = TestClient(api_main.app)
        r = c.get(f"/v1/portfoyler/{pid}"); assert r.status_code == 200
        govde = r.text
        assert "parametreler_json" not in govde and "yonetim_ucreti_tl" not in govde and "belge_sha256" not in govde, "viewer sözleşme ayrıntısını görmemeli"
        for z in r.json().get("sozlesmeler") or []:
            assert set(z) <= {"id", "tur", "gecerli_bas", "gecerli_bit", "dagilim_etiketi", "dogrulama_ad", "dogrulama"}, z.keys()
        r2 = c.get(f"/v1/portfoyler/{pid}/dsg?donem=2026-09-10&bugun=2026-09-11"); assert r2.status_code == 200
        assert "belge_adi" not in (r2.json().get("sozlesme") or {}) and "parametreler" not in r2.text
    finally:
        api_main.app.dependency_overrides.clear()


def test_y11_kismi_kapsamli_anahtar_portfoy_duzeyini_okuyamaz(dsg, monkeypatch):
    tid, tid2, pid, tp, pl = dsg
    monkeypatch.setattr(ak, "_paylasimli_izin", lambda p, r, t: ak._kova_izin(p, r))
    k_a = ak.uret(tid, "dar", ["portfoy:oku", "finans:oku"], plant_ids=[pl["A"]])["anahtar"]
    k_tum = ak.uret(tid, "tum", ["portfoy:oku", "finans:oku"])["anahtar"]
    try:
        c = TestClient(api_main.app)
        r = c.get(f"/v1/dis/portfoy/{pid}/finansal-etki?donem=2026-09-10", headers={"X-API-Key": k_a})
        assert r.status_code == 403 and r.json().get("kod") == "portfoy_kapsam_disi", (r.status_code, r.text[:200])
        assert "GES B" not in r.text and "toplam" not in r.json()
        r2 = c.get("/v1/dis/portfoyler", headers={"X-API-Key": k_a})
        assert r2.status_code == 200 and all(p.get("uye_sayisi") is None for p in r2.json()["portfoyler"] if p["id"] == pid), r2.text[:300]   # türetilmiş değer yok
        r3 = c.get(f"/v1/dis/portfoy/{pid}/finansal-etki?donem=2026-09-10", headers={"X-API-Key": k_tum})
        assert r3.status_code == 200
    finally:
        with bakim_baglami() as s:
            s.execute(text("DELETE FROM api_keys WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})


# ---------------------------------------------------------------- Y-12 (saf)
def test_y12_gop_sonrasi_ptf_fiyat_sayilir():
    from pvquant.services import portfoy_revizyon_service as rv
    idx = pd.date_range("2026-11-10", periods=24, freq="h", tz="UTC")
    f = pd.DataFrame({"ptf": 2500.0, "smf": np.nan, "yon": None, "kaynak": "epias_gop"}, index=idx)
    o = rv.fiyat_ozeti(f)
    assert o["epias_saat"] == 24 and o["senaryo_saat"] == 0 and o.get("gop_saat") == 24
