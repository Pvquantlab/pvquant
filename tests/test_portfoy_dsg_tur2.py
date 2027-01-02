"""Faz 3 tur 2 P2 (saf) — DSG çekirdeği mevzuat düzeltmeleri (02 §7.3 örnekleri birebir):
ÖR-4 / PK-03 iç tüketimli katılımcı eşiği PH = max(NAM, NSM) (14; kod 12), ÖR-3 / PK-02 sıfır payda → «hesaplanamadı» (eşit paya düşüş yok; eşik aşımı üyede),
pay «—» (grup tutarı 0), ÖR-2b / PK-01 aynı katılımcının iki santrali (abs(w_p) santrallere abs(e_i)/Σabs(e); KÜPST UEVÇB bazında), üye başına
Katsayilar geçersiz kılması DSG yolunda etkili, KÜPST 14029 (Oca–Eki 2026, brüt) / 14907 (Kas 2026'dan, net) dönem ayrımı DSG üyesinde."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import kurallar as kr
from pvquant.services import dengesizlik_service as ds

TZ = "Europe/Istanbul"


def _idx(gun: str, saat: int = 24):
    return pd.date_range(pd.Timestamp(gun, tz=TZ), periods=saat, freq="h").tz_convert("UTC")


def _f(idx, ptf=2500.0, smf=2800.0):
    return pd.Series(ptf, index=idx), pd.Series(smf, index=idx)


# ---------------------------------------------------------------- ÖR-4 / PK-03
def test_or4_ic_tuketimli_katilimci_ph_max_nam_nsm():
    idx = _idx("2026-11-10", 1); ptf, smf = _f(idx)
    F = pd.Series(12.0, index=idx); A = pd.Series(10.0, index=idx); U = pd.Series(2.0, index=idx)
    seg = {"S": "lisansli_serbest"}
    r = d.dsg_saatlik({"S": F}, {"S": A}, ptf, smf, yon="acik", segmentler=seg, esik_oran=0.05, uecm={"S": U})
    u = r["uyeler"]["S"]
    assert float(u["ph"].iloc[0]) == 14.0 and float(u["edm"].iloc[0]) == pytest.approx(-4.0)
    assert float(u["grup_payi"].iloc[0]) == pytest.approx(-0.7) and float(u["bireysel"].iloc[0]) == pytest.approx(-3.3)
    assert r["ph_kaynak"]["S"].startswith("max(NAM, NSM)") and r["uyarilar"] == []
    # UEÇM yok → eski PH = max(A, F) = 12 ve uyarı
    r0 = d.dsg_saatlik({"S": F}, {"S": A}, ptf, smf, yon="acik", segmentler=seg, esik_oran=0.05)
    assert float(r0["uyeler"]["S"]["ph"].iloc[0]) == 12.0 and float(r0["uyeler"]["S"]["grup_payi"].iloc[0]) == pytest.approx(-0.6)
    assert any("UEÇM" in x and "S" in x for x in r0["uyarilar"]) and r0["ph_kaynak"]["S"].startswith("max(A, F)")


# ---------------------------------------------------------------- ÖR-3 / PK-02
def test_or3_sifir_payda_hesaplanamadi_esik_asimi_uyede():
    idx = _idx("2026-11-10", 1); ptf, smf = _f(idx)
    prog = {"S1": pd.Series(5.0, index=idx), "S2": pd.Series(3.0, index=idx)}; ger = {a: pd.Series(0.0, index=idx) for a in prog}
    seg = {a: "lisansli_serbest" for a in prog}
    r = d.dsg_saatlik(prog, ger, ptf, smf, yon="acik", segmentler=seg, esik_oran=0.05, dagitim_anahtari="uretim")
    sa = r["saatlik"]
    assert float(sa["grup_edm"].iloc[0]) == pytest.approx(-0.4)                                        # 0,05·5 + 0,05·3 grupta
    assert sum(float(v["bireysel"].iloc[0]) for v in r["uyeler"].values()) == pytest.approx(-7.6)       # eşik aşımı üyelerde
    assert sa["dagitim_durumu"].iloc[0] == "hesaplanamadi" and float(sa["dagitilamayan"].iloc[0]) == pytest.approx(float(sa["edt_grup"].iloc[0])) != 0.0
    for v in r["uyeler"].values():   # pay «—», dağıtılan NaN; üyenin DSG içi tutarı yalnız eşik aşımı (yerinde kalır)
        assert np.isnan(v["pay"].iloc[0]) and np.isnan(v["dagitilan"].iloc[0]) and float(v["edt_dsg"].iloc[0]) == pytest.approx(float(v["edt_bireysel"].iloc[0])) != 0.0
    assert any("PK-02" in x for x in r["uyarilar"])
    # sapma anahtarıyla aynı veri dağıtılır (|grup payı| 0,25 / 0,15) → Σ üye = grup
    r2 = d.dsg_saatlik(prog, ger, ptf, smf, yon="acik", segmentler=seg, esik_oran=0.05, dagitim_anahtari="sapma")
    paylar = {a: float(v["pay"].iloc[0]) for a, v in r2["uyeler"].items()}
    assert paylar["S1"] == pytest.approx(0.25 / 0.4) and paylar["S2"] == pytest.approx(0.15 / 0.4) and r2["saatlik"]["dagitim_durumu"].iloc[0] == "ok"
    assert sum(float(v["edt_dsg"].iloc[0]) for v in r2["uyeler"].values()) == pytest.approx(float(r2["saatlik"]["edt_dsg"].iloc[0]))
    # servis sarmalayıcısı: dağıtılamayan ayrı, üye durumu
    dfs = {a: pd.DataFrame({"ts_utc": idx, "gercek_kw": 0.0, "kgup_kw": float(prog[a].iloc[0]) * 1000}) for a in prog}
    fiyat = pd.DataFrame({"ptf": 2500.0, "smf": 2800.0, "yon": "acik", "kaynak": "epias"}, index=idx)
    o = ds.dsg_hesapla_df(dfs, fiyat, segmentler=seg, dagitim_anahtari="uretim")
    assert o["dagitim_hesaplanamayan_saat"] == 1 and o["dagitilamayan_tl"] == o["edt_grup_tl"] != 0
    assert all(v["dagitim_durumu"] == "hesaplanamadi" and v["pay_pct"] is None for v in o["uyeler"].values())
    assert sum(v["edt_dsg_tl"] for v in o["uyeler"].values()) + o["dagitilamayan_tl"] == pytest.approx(o["edt_dsg_tl"], abs=2)   # Σ üye + dağıtılamayan = grup


def test_pk02_grup_tutari_sifir_pay_yok_dagitilan_sifir():
    idx = _idx("2026-11-10", 1); ptf, smf = _f(idx)
    prog = {"S1": pd.Series(5.0, index=idx), "S2": pd.Series(3.0, index=idx)}
    r = d.dsg_saatlik(prog, {a: s.copy() for a, s in prog.items()}, ptf, smf, yon="acik", segmentler={a: "lisansli_serbest" for a in prog}, esik_oran=0.05)
    sa = r["saatlik"]
    assert sa["dagitim_durumu"].iloc[0] == "pay_yok" and float(sa["dagitilamayan"].iloc[0]) == 0.0
    for v in r["uyeler"].values():
        assert np.isnan(v["pay"].iloc[0]) and float(v["edt_dsg"].iloc[0]) == 0.0 and float(v["netlesme_farki"].iloc[0]) == 0.0


# ---------------------------------------------------------------- ÖR-2b / PK-01 + B9 (servis: katilimci_birlestir → dsg_hesapla_df)
def test_or2b_ayni_katilimcinin_iki_santrali_abs_e_orani_ve_kupst_uevcb():
    idx = _idx("2026-11-10", 1)
    fiyat = pd.DataFrame({"ptf": 2500.0, "smf": 2700.0, "yon": "acik", "kaynak": "epias"}, index=idx)
    kodlar = {"S1": "KAT-1", "S2": "KAT-1"}; seg = {"S1": "lisansli_serbest", "S2": "lisansli_serbest"}

    def _kos(a1, a2, ariza):
        dfs = {"S1": pd.DataFrame({"ts_utc": idx, "gercek_kw": a1 * 1000, "kgup_kw": 20000.0}), "S2": pd.DataFrame({"ts_utc": idx, "gercek_kw": a2 * 1000, "kgup_kw": 20000.0})}
        kb = ds.katilimci_birlestir(dfs, kodlar, {}, seg, ariza, {})
        (yeni,) = kb["ad_haritasi"]
        o = ds.dsg_hesapla_df(kb["programlar"], fiyat, segmentler=kb["segmentler"], ariza_sayilari=kb["ariza"], luy_istisnalar=kb["luy"], pozisyonlar=kb["pozisyonlar"], dagitim_anahtari="sapma")
        return kb, yeni, o["uyeler"][yeni]

    # 02 ÖR-2b birebir: f 20/20, a 22/18,5 → e_p 0,5 ≤ 0,05·40,5 → tamamı grupta; S1 0,286 / S2 0,214
    kb, yeni, u = _kos(22.0, 18.5, {"S1": 0, "S2": 35})
    assert [b["ad"] for b in kb["uevcb"][yeni]] == ["S1", "S2"] and kb["uevcb"][yeni][1]["ariza"] == 35
    assert u["sapma_mwh"] == pytest.approx(0.5) and u["grup_payi_mwh"] == pytest.approx(0.5)
    assert u["santraller"]["S1"]["grup_payi_mwh"] == pytest.approx(0.5 * 2.0 / 3.5, abs=1e-3) and u["santraller"]["S2"]["grup_payi_mwh"] == pytest.approx(0.5 * 1.5 / 3.5, abs=1e-3)
    assert u["santraller"]["S1"]["sapma_mwh"] == pytest.approx(2.0) and u["santraller"]["S2"]["sapma_mwh"] == pytest.approx(1.5)
    assert set(u["kupst_uevcb"]) == {"S1", "S2"}
    # KÜPST UEVÇB bazında (B9): sapmalar tolerans üstü (23,5 / 17,5 → UDÜPS 3,5 ve 2,5) — bileşen KÜPST'ü = santralin tek başına KÜPST'ü; S2 arıza 35 ≥ 30 → n 0,08
    kb, yeni, u = _kos(23.5, 17.5, {"S1": 0, "S2": 35})
    assert u["kupst_tl"] == pytest.approx(sum(u["kupst_uevcb"].values()), abs=1.0) and u["kupst_tl"] > 0
    for ad, a, n_ariza in (("S1", 23.5, 0), ("S2", 17.5, 35)):
        tek = d.saatlik(pd.Series(20.0, index=idx), pd.Series(a, index=idx), fiyat["ptf"], fiyat["smf"], yon="acik", segment="lisansli_serbest", ariza_sayisi=n_ariza)["kupst"].sum()
        assert u["kupst_uevcb"][ad] == pytest.approx(float(tek), abs=1.0) and tek > 0
    assert u["santraller"]["S1"]["grup_payi_mwh"] == pytest.approx(1.0 * 3.5 / 6.0, abs=1e-3)   # e_p = 1,0 grupta; abs(e) 3,5 / 2,5


# ---------------------------------------------------------------- Katsayilar geçersiz kılması DSG yolunda
def test_katsayilar_gecersiz_kilma_dsg_yolunda_etkili():
    idx = _idx("2026-11-10"); ptf, smf = _f(idx)
    h = idx.tz_convert(TZ).hour.values
    prog = pd.Series(10.0 * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None), index=idx); ger = prog * 1.3
    seg = {"S1": "lisansli_serbest", "S2": "lisansli_serbest"}
    r0 = d.dsg_saatlik({"S1": prog, "S2": prog}, {"S1": ger, "S2": ger}, ptf, smf, yon="acik", segmentler=seg)
    r1 = d.dsg_saatlik({"S1": prog, "S2": prog}, {"S1": ger, "S2": ger}, ptf, smf, yon="acik", segmentler=seg, katsayilar={"S1": d.Katsayilar(kupst_n=0.0)})
    assert float(r0["uyeler"]["S1"]["kupst"].sum()) > 0 and float(r1["uyeler"]["S1"]["kupst"].sum()) == 0.0
    assert float(r1["uyeler"]["S2"]["kupst"].sum()) == pytest.approx(float(r0["uyeler"]["S2"]["kupst"].sum()))
    assert float(r1["saatlik"]["kupst_uye"].sum()) == pytest.approx(float(r0["uyeler"]["S2"]["kupst"].sum()))


# ---------------------------------------------------------------- KÜPST 14029 / 14907 dönem ayrımı (R-22) — kural tablosu ve DSG üyesi
def test_kupst_14029_14907_donem_ayrimi():
    idx = pd.date_range(pd.Timestamp("2026-10-31", tz=TZ), periods=48, freq="h").tz_convert("UTC")
    prm = kr.parametre_cercevesi(idx, "lisansli_serbest", 0, False)
    ekim = idx.tz_convert(TZ).month == 10
    assert not prm["net_sapma"].values[ekim].any() and prm["net_sapma"].values[~ekim].all()
    assert all("14029" in s for s in prm["surum"].values[ekim]) and all("14907" in s for s in prm["surum"].values[~ekim])
    # DSG üyesinde: Ekim saatleri brüt (UEÇM etkisiz), Kasım saatleri net (UEÇM düşülür) — tek santral yoluyla birebir
    ptf, smf = _f(idx); h = idx.tz_convert(TZ).hour.values
    prog = pd.Series(10.0 * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None), index=idx); ger = prog * 1.25; U = pd.Series(np.where(prog > 0, 0.6, 0.0), index=idx)
    r = d.dsg_saatlik({"S": prog, "S2": prog * 0.9}, {"S": ger, "S2": prog * 0.95}, ptf, smf, yon="acik", segmentler={"S": "lisansli_serbest", "S2": "lisansli_serbest"}, uecm={"S": U})
    tek_net = d.saatlik(prog, ger, ptf, smf, yon="acik", segment="lisansli_serbest", uecm_mwh=U)["kupst"]
    tek_brut = d.saatlik(prog, ger, ptf, smf, yon="acik", segment="lisansli_serbest")["kupst"]
    k = r["uyeler"]["S"]["kupst"]
    assert np.allclose(k.values, tek_net.values, atol=1e-6)
    assert np.allclose(k.values[ekim], tek_brut.values[ekim], atol=1e-6) and float(np.abs(k.values[~ekim] - tek_brut.values[~ekim]).sum()) > 0
