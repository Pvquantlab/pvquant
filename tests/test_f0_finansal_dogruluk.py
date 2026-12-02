"""Faz 2 F0 (02.12.2026) — finansal doğruluk: K1 çift sayım (nakit C1 / performans C2 mercekleri + finans.toplam bekçisi), K2 tek fark işareti,
K3 EDTA/EDTB kalemi, K4 naif sınır / eksik saat, K7 segment uyarısı, C8 santral-saat kapsaması. Kabul senaryoları AT-01, 02, 03, 05, 07, 09, 10, 18 +
sıfır dengesizlik ve eksik veri. Hesap motoru (dengesizlik.saatlik, aylik_karne, kural sicili) DEĞİŞMEZ; yalnız derleme katmanı."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import portfoy_finans as pf
from pvquant.ext.turkiye import dengesizlik as d
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe
from pvquant.services import mutabakat_service as ms

IZ = pd.date_range("2026-11-10 06:00", periods=12, freq="h", tz="UTC")   # Kasım 2026 teslim: V100 / 14907 kuralı
PTF = 2500.0


def _pv(gercek_mwh: float, kgup_mwh: float = 10.0, yon: str = "acik", segment: str = "lisansli_serbest", yon_yok: bool = False):
    df = pd.DataFrame({"ts_utc": IZ, "gercek_kw": gercek_mwh * 1000.0, "kgup_kw": kgup_mwh * 1000.0, "naif_kw": np.nan, "uretim_kaynak": "scada", "cekis_kw": np.nan})
    fiyat = pd.DataFrame({"ptf": PTF, "smf": 2400.0, "yon": (None if yon_yok else yon), "kaynak": "epias"}, index=IZ)
    pv, fo, _, _ = ds.saatlik_hesap(df, fiyat, d.Katsayilar(), segment)
    return pv, fo


def _bilesenler(pv, fo, segment="lisansli_serbest"):
    """EDT (m.110(1) aylık karne) ve KÜPST bileşenleri — uzlastirma_bilesenleri_saf ile aynı kaynaktan (test burada sade kurar)."""
    a = d.aylik_karne(pv, tz=fn.IST_AD)
    edta, edtb = float(a["edta"].sum()), float(a["edtb"].sum())
    edt = fn.Bilesen(fe.KOD_EDT, "Enerji dengesizlik tutarı", tutar_tl=round(edta - edtb, 2), alacak_tl=round(edta, 2), borc_tl=round(edtb, 2),
                     nitelik=fn.Nitelik.HESAPLANAN, kapsam_saat=int(pv["edt_net"].notna().sum()), beklenen_saat=len(IZ), taban="edt_brut")
    kupst = fn.Bilesen(fe.KOD_KUPST, "KGÜP sapma tutarı (KÜPST)", tutar_tl=fn.fem_isareti("dengesizlik.kupst_tl", float(pv["kupst"].sum(skipna=True))),
                       nitelik=fn.Nitelik.HESAPLANAN, kapsam_saat=int(pv["kupst"].notna().sum()), beklenen_saat=len(IZ))
    gelir_uevm = fn.Bilesen(fe.KOD_GELIR, "Enerji satışı", tutar_tl=float((pv["gerceklesen"] * pv["ptf"]).sum()), nitelik=fn.Nitelik.SENARYO, taban="uevm_ptf")
    return edt, kupst, gelir_uevm


def _mercek(gercek, **k):
    pv, fo = _pv(gercek, **k)
    edt, kupst, gelir_uevm = _bilesenler(pv, fo)
    sor = fe.dengesizlik_sorumlusu({}, "ptf", "lisansli_serbest", True)
    return pv, fe.mercekler_saf(pv, gelir_uevm, edt, kupst, "ptf", sor, IZ)


# ───────────────────────────────────────────── K1 — AT-01 / AT-02 / AT-03 / sıfır
def test_at01_acik_nakit_c1_ve_performans_c2_ayni_toplam():
    pv, mk = _mercek(8.0)                                       # K=10, G=8 → 2 MWh açık/saat, yön açık
    nakit, perf = mk["nakit"]["toplam"]["tutar_tl"], mk["performans"]["toplam"]["tutar_tl"]
    edt_tl = float(pv["edt_net"].sum())
    kupst_tl = float(pv["kupst"].sum())
    assert nakit == pytest.approx(10.0 * PTF * 12 + edt_tl - kupst_tl, abs=0.02)          # pozisyon×PTF + EDT(+) − EDT(−) − KÜPST
    assert edt_tl < 0 and perf == pytest.approx(nakit, abs=0.02)                            # C1 ≡ C2 (kimlik); fark 0
    eski = 8.0 * PTF * 12 + edt_tl - kupst_tl                                               # K1 hatası: UEVM×PTF + brüt EDT
    assert nakit - eski == pytest.approx(2.0 * PTF * 12, abs=0.02)                          # hata = EDM × PTF (açıkta toplam düşük çıkıyordu)
    gelir = mk["nakit"]["bilesenler"][0]
    assert gelir.kod == fe.KOD_GELIR and gelir.taban == "pozisyon_ptf" and gelir.tutar_tl == pytest.approx(10.0 * PTF * 12)
    assert mk["gelir_uevm"].toplanir is False and mk["kayip"].toplanir is False              # bilgi satırları
    assert mk["kayip"].tutar_tl == pytest.approx(-float(pv["dengesizlik_maliyeti"].sum()), abs=0.02)   # kayıp = poz·(PTF−P+) + neg·(P−−PTF), FEM işaretinde eksi


def test_at02_fazla_p_plus_dali_sicilden():
    pv, mk = _mercek(12.0, yon="fazla")                        # G=12 → 2 MWh fazla, sistem fazla → P(+) = PTF·(1−l) − V/B dalı sicilden
    assert (pv["dal"] != "").all() and (pv["p_poz"] < PTF).all()
    assert mk["nakit"]["toplam"]["tutar_tl"] == pytest.approx(10.0 * PTF * 12 + float(pv["edt_poz"].sum()) - float(pv["kupst"].sum()), abs=0.02)
    assert mk["performans"]["toplam"]["tutar_tl"] == pytest.approx(mk["nakit"]["toplam"]["tutar_tl"], abs=0.02)


def test_sifir_dengesizlik():
    pv, mk = _mercek(10.0)
    assert float(pv["edt_net"].abs().sum()) == 0.0 and float(pv["kupst"].sum()) == 0.0 and float(pv["dengesizlik_maliyeti"].abs().sum()) == 0.0
    assert mk["nakit"]["toplam"]["tutar_tl"] == pytest.approx(10.0 * PTF * 12) == pytest.approx(mk["performans"]["toplam"]["tutar_tl"])


def test_at03_bekci_gelir_uevm_ile_brut_edt_ayni_toplama_giremez():
    g = fn.Bilesen("satis_geliri", "g", 1000.0, nitelik=fn.Nitelik.HESAPLANAN, taban="uevm_ptf")
    e = fn.Bilesen("dengesizlik", "e", -100.0, nitelik=fn.Nitelik.HESAPLANAN, taban="edt_brut")
    with pytest.raises(ValueError, match="çift sayım"):
        fn.toplam([g, e])
    p = fn.Bilesen("satis_geliri", "g", 1000.0, nitelik=fn.Nitelik.HESAPLANAN, taban="pozisyon_ptf")
    k = fn.Bilesen("dengesizlik_kaybi", "k", -50.0, nitelik=fn.Nitelik.HESAPLANAN, taban="kayip")
    with pytest.raises(ValueError, match="çift sayım"):
        fn.toplam([p, k])
    assert fn.toplam([p, e])["tutar_tl"] == 900.0 and fn.toplam([g, k])["tutar_tl"] == 950.0   # geçerli çiftler
    t = fn.Bilesen("satis_geliri", "g", 1000.0, nitelik=fn.Nitelik.SOZLESME_TAHMINI, taban="uevm_tarife")
    assert fn.toplam([t, e])["tutar_tl"] == 900.0                                                  # tarife rejimi: UEVM×tarife + EDT izinli (sorumlu parametresi)
    assert fn.Bilesen("x", "x", 1.0, nitelik="hesaplanan").sozluk()["taban"] is None                # eski satırlar: taban yok


# ───────────────────────────────────────────── AT-05 — yön yok
def test_at05_yon_yoksa_edt_nan_kayip_nan_kismi():
    pv, fo = _pv(8.0, yon_yok=True)
    assert (pv["durum"] == "yon_eksik").all() and pv["edt_net"].isna().all() and pv["dengesizlik_maliyeti"].isna().all()
    assert fo["yon_eksik_saat"] == 12
    edt, kupst, gelir_uevm = _bilesenler(pv, fo)
    mk = fe.mercekler_saf(pv, gelir_uevm, edt, kupst, "ptf", fe.dengesizlik_sorumlusu({}, "ptf", "lisansli_serbest", True), IZ)
    assert mk["kayip"].kapsam_saat == 0 and any("sistem yönü" in n for n in mk["kayip"].notlar)
    assert fe.hesap_durumu({"gerceklesen": {"saat": 12, "beklenen_saat": 12}}, fo, None) == "kismi"


# ───────────────────────────────────────────── rejim / sorumlu / AT-18
def test_rejim_ve_dengesizlik_sorumlusu():
    assert fe.rejim(None, "lisansli_serbest") == "ptf" and fe.rejim({"tip": "ptf"}, None) == "ptf"
    assert fe.rejim({"tip": "yekdem"}, "lisansli_yekdem") == "yekdem" and fe.rejim({"tip": "cok_zamanli"}, None) == "ppa"
    assert fe.rejim({"tip": "sabit"}, "lisanssiz_dagitim") == "lisanssiz"
    assert fe.dengesizlik_sorumlusu({}, "ptf", "lisansli_serbest", True)["sorumlu"] == "santral"
    assert fe.dengesizlik_sorumlusu({}, "yekdem", "lisansli_yekdem", True) == {"sorumlu": "beyan_yok", "kaynak": "beyan yok — santral varsayımıyla senaryo", "dogrulandi": False}
    assert fe.dengesizlik_sorumlusu({"dengesizlik_sorumlusu": "karsi_taraf"}, "yekdem", "lisansli_yekdem", True)["sorumlu"] == "karsi_taraf"
    assert fe.dengesizlik_sorumlusu({}, "lisanssiz", "lisanssiz_dagitim", False)["sorumlu"] == "karsi_taraf"


def test_tarife_rejimi_nakit_sorumluya_bagli_ve_senaryo_etiketi():
    pv, fo = _pv(8.0, segment="lisansli_yekdem")
    edt, kupst, _ = _bilesenler(pv, fo)
    g = fn.Bilesen(fe.KOD_GELIR, "Enerji satışı", tutar_tl=50000.0, nitelik=fn.Nitelik.SOZLESME_TAHMINI, taban="uevm_tarife")
    mk = fe.mercekler_saf(pv, g, edt, kupst, "yekdem", fe.dengesizlik_sorumlusu({}, "yekdem", "lisansli_yekdem", True), IZ, {"tip": "yekdem"})
    e2 = mk["nakit"]["bilesenler"][1]
    assert e2.toplanir and e2.nitelik == fn.Nitelik.SENARYO and any("doğrulanmadı" in n for n in e2.notlar)        # beyan yok → santral varsayımı senaryo
    assert mk["nakit"]["toplam"]["tutar_tl"] == pytest.approx(50000.0 + edt.tutar_tl + kupst.tutar_tl, abs=0.02) and mk["nakit"]["toplam"]["nitelik"] == "senaryo"
    mk2 = fe.mercekler_saf(pv, g, edt, kupst, "yekdem", {"sorumlu": "karsi_taraf", "kaynak": "beyan", "dogrulandi": False}, IZ, {"tip": "yekdem"})
    assert mk2["nakit"]["bilesenler"][1].toplanir is False and mk2["nakit"]["toplam"]["tutar_tl"] == pytest.approx(50000.0 + kupst.tutar_tl, abs=0.02)
    assert mk["performans"]["bilesenler"][1].nitelik == fn.Nitelik.SENARYO                                           # tarife rejiminde performans bilgi


def test_at18_uyarilar_segment_ve_sorumlu():
    u = fe.uyarilar_saf(None, {"sorumlu": "beyan_yok"}, "ptf", None)
    assert [x["kod"] for x in u] == ["segment_beyan_yok"] and "segment" in u[0]["metin"].lower()
    u2 = fe.uyarilar_saf("lisansli_yekdem", {"sorumlu": "beyan_yok"}, "yekdem", True)
    assert [x["kod"] for x in u2] == ["dengesizlik_sorumlusu_beyan_yok"] and "doğrulanmadı" in u2[0]["metin"]
    assert fe.uyarilar_saf("lisansli_serbest", {"sorumlu": "santral"}, "ptf", True) == []
    assert fe.uyarilar_saf("lisanssiz_dagitim", {"sorumlu": "karsi_taraf"}, "lisanssiz", False) == []


# ───────────────────────────────────────────── AT-07 — santral-saat kapsaması, rejim alt toplamları
def test_at07_portfoy_kapsama_santral_saat():
    sat = [{"ad": "A", "kapsam_saat": 720, "beklenen_saat": 720, "rejim": "ptf", "toplam": {"tutar_tl": 1000.0, "nitelik": "hesaplanan"}, "uyarilar": []},
           {"ad": "B", "kapsam_saat": 718, "beklenen_saat": 720, "rejim": "ptf", "toplam": {"tutar_tl": 500.0, "nitelik": "senaryo"}, "uyarilar": [{"kod": "segment_beyan_yok", "metin": "x"}]},
           {"ad": "C", "kapsam_saat": 720, "beklenen_saat": 720, "rejim": "yekdem", "toplam": {"tutar_tl": 300.0, "nitelik": "sozlesme_tahmini"}, "uyarilar": []},
           {"ad": "D", "hata": "X"}, {"ad": "E", "kapsam_saat": 0, "beklenen_saat": 720, "rejim": "ptf", "toplam": {"tutar_tl": None, "nitelik": "eksik"}, "uyarilar": []}]
    k = fe.portfoy_kapsama_saf(sat)
    assert k["santral_saat_kapsam"] == 2158 and k["santral_saat_beklenen"] == 2880 and k["santral_saat_kapsama_pct"] == pytest.approx(74.93)
    assert k["saat_tamlik"] == {"tam_santral": 2, "kismi_santral": ["B", "E"], "etiket": "kismi"}
    assert k["rejim_alt_toplam"]["ptf"] == {"tutar_tl": 1500.0, "santral": 2, "nitelik": "senaryo"} and k["rejim_alt_toplam"]["yekdem"]["tutar_tl"] == 300.0
    assert k["uyarilar"] == [{"santral": "B", "kod": "segment_beyan_yok", "metin": "x"}]
    k2 = fe.portfoy_kapsama_saf(sat[:1] + sat[2:3])
    assert k2["saat_tamlik"]["etiket"] == "tam" and k2["santral_saat_kapsama_pct"] == 100.0


# ───────────────────────────────────────────── AT-09 — tek fark işareti
def test_at09_fark_isareti_fem_ve_portfoy_ayni():
    oz = {"S1": {"bilesenler": [{"kod": "dengesizlik", "tutar_tl": 1000.0, "nitelik": "hesaplanan", "toplanir": True},
                               {"kod": "dengesizlik_resmi", "tutar_tl": 1050.0, "nitelik": "resmi", "toplanir": False},
                               {"kod": "satis_geliri", "tutar_tl": 0.0, "nitelik": "hesaplanan", "toplanir": True},
                               {"kod": "kupst", "tutar_tl": 0.0, "nitelik": "hesaplanan", "toplanir": True}],
                 "toplam": {"tutar_tl": 1000.0, "nitelik": "hesaplanan"}, "uretim": {}, "meta": {}, "donem": {}}}
    r = pf.birlestir(oz)
    rf = next(b for b in r["bilesenler"] if b["kod"] == "resmi_fark")
    assert rf["tutar_tl"] == -50.0                                                                   # hesaplanan − resmî
    sat = [{"kod": "imbalance", "bildirim_alacak_tl": 1050.0, "bildirim_borc_tl": 0.0, "durum": "uyumlu"}]
    f = fe.resmi_kiyas_saf({"satirlar": sat, "bildirim": {"surum_etiket": "test", "zaman": "2026-12-02"}}, {"tur": "ay", "saat": 720}, 1000.0, None)
    assert f["fark"]["dengesizlik"] == -50.0 and f["fark_etiket"].startswith("hesaplanan − resmî")                   # aynı işaret


# ───────────────────────────────────────────── AT-10 — EDTA/EDTB kalemi (K3)
def test_at10_mutabakat_edta_edtb_m110():
    pv, _ = _pv(8.0)
    pv2 = pv.copy()
    pv2.loc[pv2.index[:6], "edt_poz"] = 500.0   # ilk 6 saat pozitif EDT → edta_ayrik: EDTA = Σmax(EDT+,0), EDTB = ΣEDT− − Σmin(EDT+,0)
    pv2["edt_net"] = pv2["edt_poz"] - pv2["edt_neg"]
    a = d.aylik_karne(pv2, tz=fn.IST_AD)
    edta, edtb = float(a["edta"].sum()), float(a["edtb"].sum())
    saat_al, saat_bo = float(pv2["edt_poz"].sum()), float(pv2["edt_neg"].sum())
    ozet = {"aylar": [{"ay": "2026-11", "edta_tl": round(edta, 0), "edtb_tl": round(edtb, 0)}]}
    al, bo, nt = ms.edta_edtb_kalemi(ozet, "2026-11", saat_al, saat_bo)
    assert (al, bo) == (round(edta, 0), round(edtb, 0)) and "m.110(1)" in nt and abs((al - bo) - (saat_al - saat_bo)) <= 1.0   # net korunur
    al2, bo2, nt2 = ms.edta_edtb_kalemi({"aylar": []}, "2026-11", saat_al, saat_bo)
    assert (al2, bo2) == (saat_al, saat_bo) and "aylık karne satırı yok" in nt2
    al3, bo3, nt3 = ms.edta_edtb_kalemi({"aylar": [{"ay": "2026-11", "edta_tl": 999999.0, "edtb_tl": 0.0}]}, "2026-11", saat_al, saat_bo)
    assert (al3, bo3) == (saat_al, saat_bo) and "uyuşmadı" in nt3                                                  # tutarsız karne → saatlik, uydurma yok


# ───────────────────────────────────────────── K4 — naif sınır etiketi, eksik saat
def test_k4_naif_sinir_ve_eksik_saat():
    import inspect

    from pvquant.ext.platform import portfoy_sapma as psx
    from pvquant.ext.tahmin import portfoy_belirsizlik as pb
    assert '"etiket": "naif_sinir"' in inspect.getsource(psx)
    idx = pd.date_range("2026-11-01", periods=24, freq="h", tz="UTC")
    a = pd.DataFrame({"p50": 1.0, "p10": 0.5, "p90": 1.5}, index=idx)
    b = pd.DataFrame({"p50": 1.0, "p10": 0.5, "p90": 1.5}, index=idx[:20])            # 4 saat eksik
    c = pd.DataFrame({"p50": 1.0, "p10": 0.5, "p90": 1.5}, index=idx.append(pd.date_range("2026-11-02", periods=3, freq="h", tz="UTC")))   # 3 fazla saat
    a2 = pd.concat([a, a.iloc[:5]])                                                  # yinelenen 5 damga (eski sayım bunları «kesişim dışı» sayıyordu)
    h = pb.hizala({"A": a2, "B": b, "C": c})
    assert len(h["idx"]) == 20                                                        # kesişim = B'nin 20 saati
    assert h["eksik_saat"] == {"A": 4, "B": 0, "C": 7}                                # kesişim dışı saat; yinelenenler sayılmaz


def test_at17_basabas_birim_maliyet_senaryo_ve_eksikte_none():
    """F4a: birim maliyet = |kayıp| / gerçekleşen MWh, nitelik senaryo; kayıp eksikse ya da üretim yoksa None (0 uydurulmaz)."""
    k = fn.Bilesen("dengesizlik_kaybi", "Dengesizlik kaybı (referansa göre)", tutar_tl=-47900.0, nitelik=fn.Nitelik.HESAPLANAN, kaynak="x", kapsam_saat=712, beklenen_saat=744, toplanir=False)
    b = fe.basabas_saf(k, {"mwh": 1198.2})
    assert b["kayip_mwh_basina_tl"] == pytest.approx(39.98, abs=0.01) and b["nitelik"] == "senaryo" and b["kapsam_saat"] == 712
    assert fe.basabas_saf(k, {"mwh": None})["kayip_mwh_basina_tl"] is None
    assert fe.basabas_saf(k, {"mwh": 0.0})["kayip_mwh_basina_tl"] is None
    e = fn.Bilesen.eksik("dengesizlik_kaybi", "Dengesizlik kaybı (referansa göre)", "yok", toplanir=False)
    assert fe.basabas_saf(e, {"mwh": 1198.2})["kayip_mwh_basina_tl"] is None
    assert "senaryo" in fe.basabas_saf(k, {"mwh": 1198.2})["not"]
