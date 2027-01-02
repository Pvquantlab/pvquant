"""T5-B — F4b finansal model kıyası (SAF; DB yok). Maliyet MEVCUT ürün motorundan (dengesizlik_service.saatlik_hesap) gelir; beklenen
sayılar bu dosyada kural metninden ELLE (bağımsız formülle) hesaplanır, motorun çıktısından kopyalanmaz. Tüm veri sentetiktir."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.services.degerlendirme import maliyet_kiyas as mq
from pvquant.services.degerlendirme import sentetik as sn

SEG = "lisansli_serbest"
# Aralık 2026 kuralı (elle; kurallar tablosundan bağımsız yazıldı): yöne göre k / l, V = 100, KÜPST toleransı 0,08, katsayı 0,05, taban 750
K = {"acik": 0.06, "fazla": 0.03, "dengede": 0.03}
L = {"acik": 0.03, "fazla": 0.06, "dengede": 0.03}


def _elle(program_kw, gercek_kw, ptf, smf, yon, uecm_mwh=0.0) -> tuple[float, float]:
    """Tek saat: (EDT kaybı, KÜPST) TL — DUY m.110 fiyatları + Karar 14907 KÜPST (net sapma)."""
    kg, g = program_kw / 1000.0, gercek_kw / 1000.0
    p_neg = max(100.0, max(ptf, smf)) * (1 + K[yon])
    p_poz = min(ptf, smf) * (1 - L[yon])
    sapma = g - kg
    kayip = max(sapma, 0.0) * (ptf - p_poz) + max(-sapma, 0.0) * (p_neg - ptf)
    kupsm = max(abs((g - uecm_mwh) - kg) - 0.08 * kg, 0.0)
    return kayip, kupsm * max(750.0, ptf, smf) * 0.05


def _fiyat(idx, yon=None, smf=None) -> pd.DataFrame:
    yon = yon if yon is not None else np.where(idx.hour % 2 == 0, "acik", "fazla")
    smf = smf if smf is not None else np.where(np.asarray(yon) == "acik", 3500.0, 2500.0)
    return pd.DataFrame({"ptf": 3000.0, "smf": smf, "yon": yon, "kaynak": "epias"}, index=idx)


IDX = pd.date_range("2026-12-12T04:00Z", periods=10, freq="h")           # 04–13 UTC: gece + gündüz
GERCEK = pd.Series([0, 0, 0, 100, 200, 300, 400, 20, 0, 0], index=IDX, dtype=float)
PROG = {"A": pd.Series([0, 0, 0, 90, 180, 360, 440, 20, 0, 0], index=IDX, dtype=float),
        "B": pd.Series([0, 0, 0, 100, 220, 270, 400, 10, 0, 0], index=IDX, dtype=float),
        "C": pd.Series([0, 0, 0, 110, 200, 310, 380, 15, 0, 0], index=IDX, dtype=float)}


def _hesap(programlar=None, gercek=GERCEK, fiyat=None, **kw):
    return mq.program_maliyetleri(programlar or PROG, gercek, fiyat if fiyat is not None else _fiyat(gercek.index), kat=d.Katsayilar(), segment=SEG, **kw)


def test_toplama_katmani_kabul_verisi_120_90_90_ve_ikili_220_170():
    t = pd.read_csv(sn.kabul_dizini() / "05_maliyet_toplama.csv", parse_dates=["ts_utc"]).set_index("ts_utc")
    t.columns = ["A", "B", "C"]
    r = mq.maliyet_topla(t)
    u = r["uclu"]
    assert u["saat"] == 3 and {m: u["mod"][m]["tl"] for m in "ABC"} == {"A": 120.0, "B": 90.0, "C": 90.0}
    assert u["mod"]["A"]["fark_tl"] == -30.0 and u["mod"]["C"]["fark_tl"] == 0.0 and u["mod"]["B"]["fark_tl"] is None
    ab = r["ikili"]["A-B"]
    assert ab["tur"] == "ikili" and ab["saat"] == 4 and (ab["mod"]["A"]["tl"], ab["mod"]["B"]["tl"]) == (220.0, 170.0)
    assert ab["mod"]["A"]["fark_tl"] == -50.0
    # sıfırlar geçerlidir: 08 UTC'de A ve C 0 TL → saat ortak kümede kalır
    assert t.loc["2026-12-12T08:00Z", "A"] == 0 and pd.Timestamp("2026-12-12T08:00Z") in t.dropna().index
    # satır sırası sonucu değiştirmez
    assert mq.maliyet_topla(t.iloc[::-1])["uclu"]["mod"] == u["mod"]
    assert "B maliyeti − aday maliyeti" in r["fark_tanimi"]


def test_ayni_programda_fark_sifir_motor_bir_kez_ve_ayni_girdilerle():
    ayni = {m: PROG["B"] for m in "ABC"}
    u = _hesap(ayni)["uclu"]
    assert u["saat"] == len(IDX) and u["mod"]["A"]["fark_tl"] == 0.0 and u["mod"]["C"]["fark_tl"] == 0.0
    assert u["mod"]["A"]["tl"] == u["mod"]["B"]["tl"] == u["mod"]["C"]["tl"]


def test_farkli_programda_motor_elle_hesapla_ayni_edt_ve_kupst_ayri_bir_kez():
    r = _hesap()
    u = r["uclu"]
    f = _fiyat(IDX)
    for m in "ABC":
        edt = kupst = 0.0
        for ts in IDX:
            e, k = _elle(PROG[m][ts], GERCEK[ts], 3000.0, float(f.loc[ts, "smf"]), str(f.loc[ts, "yon"]))
            edt += e
            kupst += k
        assert u["mod"][m]["edt_tl"] == pytest.approx(edt, abs=1e-9), m
        assert u["mod"][m]["kupst_tl"] == pytest.approx(kupst, abs=1e-9), m
        assert u["mod"][m]["tl"] == pytest.approx(edt + kupst, abs=1e-9), "toplam = EDT kaybı + KÜPST, bir kez"
        assert r["saatlik_tl"][m].sum() == pytest.approx(edt + kupst, abs=1e-9)
    assert u["mod"]["A"]["fark_tl"] == pytest.approx(u["mod"]["B"]["tl"] - u["mod"]["A"]["tl"])
    # birim: karşılaştırılabilir MWh = ortak saatlerin gerçekleşeni (kW·saat / 1000); TL/MWh uygun paydada
    assert u["karsilastirilabilir_mwh"] == pytest.approx(1.02) and u["mod"]["B"]["tl_mwh"] == pytest.approx(u["mod"]["B"]["tl"] / 1.02)
    assert r["kupst"] == "uygulanir" and "Resmî uzlaştırma" in r["uyari"] and "kesin kazanım değildir" in r["uyari"]


def test_gece_ve_gercek_sifir_finansal_kumede_kalir_gunduz_filtresi_tasinmaz():
    r = _hesap()
    assert r["uclu"]["saat"] == 10                                   # 04–06 ve 12–13 UTC (gerçek 0, program 0) dâhil
    gece = r["saatlik_tl"].loc[["2026-12-12T04:00Z", "2026-12-12T12:00Z"]]
    assert (gece == 0.0).all().all() and gece.notna().all().all()    # geçerli sıfır: 0 TL, boş değil
    # 11 UTC: gerçek 20 kW (A paketinde gündüz dışı) burada hesaba girer — B 10 kW program → sapma +0,01 MWh
    e, k = _elle(10.0, 20.0, 3000.0, 2500.0, "fazla")
    assert r["saatlik_tl"].loc["2026-12-12T11:00Z", "B"] == pytest.approx(e + k) and e + k > 0


def test_bildirilen_kgup_model_senaryosuna_karismaz_ayri_referanstir_sifir_gecerli():
    bild = pd.Series([0.0, 0.0, 0.0, 0.5], index=IDX[[0, 1, 5, 6]])    # kısmi KGÜP (MWh): 09 UTC'de 0 MWh bildirimi geçerli
    yalin, bildirimli = _hesap(), _hesap(bildirilen_mwh=bild)
    assert bildirimli["uclu"]["mod"] == yalin["uclu"]["mod"], "bildirilen program üç modele verilseydi yapay eşitlik doğardı"
    b = bildirimli["bildirilen_referans"]
    assert b["saat"] == 4 and b["sifir_bildirim_saat"] == 3 and yalin["bildirilen_referans"] is None
    beklenen = sum(sum(_elle(bild[ts] * 1000.0, GERCEK[ts], 3000.0, float(_fiyat(IDX).loc[ts, "smf"]), str(_fiyat(IDX).loc[ts, "yon"]))) for ts in bild.index)
    assert b["tl"] == pytest.approx(beklenen, abs=1e-9) and b["ortak_saat_modellerle"] == 4
    assert set(b["ortak_saatte_tl"]) == {"bildirilen", "A", "B", "C"}


def test_eksik_veri_sebepleriyle_ayrilir_sifir_ya_da_kazanan_uretilmez():
    f = _fiyat(IDX).astype({"yon": object})
    f.loc[IDX[4], "ptf"] = np.nan          # eksik fiyat
    f.loc[IDX[5], "yon"] = None            # eksik sistem yönü
    prog = {m: s.copy() for m, s in PROG.items()}
    prog["C"].loc[IDX[6]] = np.nan         # C'nin programı yok
    g = GERCEK.copy()
    g.loc[IDX[7]] = np.nan                 # ölçüm yok
    r = _hesap(prog, g, f)
    assert r["dislanan"]["A"] == {"olcum_eksik": 1, "program_eksik": 0, "fiyat_eksik": 1, "yon_eksik": 1, "kural_bilinmiyor": 0}
    assert r["dislanan"]["C"]["program_eksik"] == 1
    assert r["uclu"]["saat"] == 6 and r["ikili"]["A-B"]["saat"] == 7
    assert r["saatlik_tl"].loc[IDX[[4, 5, 7]]].isna().all().all()
    hic = {**PROG, "C": pd.Series(np.nan, index=IDX)}
    r2 = _hesap(hic)
    assert r2["uclu"]["durum"] == "yok" and r2["ikili"]["A-C"]["durum"] == "yok" and r2["ikili"]["A-B"]["saat"] == 10


def test_kurali_olmayan_yil_onceki_yilla_doldurulmaz():
    idx = pd.date_range("2026-12-31T19:00Z", periods=6, freq="h")     # 31.12 22:00 TSİ → 01.01.2027 03:00 TSİ
    g = pd.Series(100.0, index=idx)
    prog = {"A": pd.Series(90.0, index=idx), "B": pd.Series(110.0, index=idx), "C": pd.Series(100.0, index=idx)}
    r = _hesap(prog, g, _fiyat(idx))
    assert r["uclu"]["saat"] == 2                                     # yalnız 2026 saatleri (19 ve 20 UTC)
    assert all(r["dislanan"][m]["kural_bilinmiyor"] == 4 for m in "ABC")
    assert r["saatlik_tl"].iloc[2:].isna().all().all()


def test_segmentsiz_santralde_kupst_hesaplanamaz_kiyas_bos_kalir_uydurulmaz():
    r = mq.program_maliyetleri(PROG, GERCEK, _fiyat(IDX), kat=d.Katsayilar(), segment=None)
    assert r["uclu"]["durum"] == "yok" and all(r["dislanan"][m]["kural_bilinmiyor"] == 10 for m in "ABC")
    dag = mq.program_maliyetleri(PROG, GERCEK, _fiyat(IDX), kat=d.Katsayilar(), segment="lisanssiz_dagitim")
    assert dag["uclu"]["saat"] == 10 and all(dag["uclu"]["mod"][m]["kupst_tl"] == 0.0 for m in "ABC")


def test_dogrulugu_daha_iyi_modelin_maliyeti_daha_yuksek_olabilir_motorla():
    """Sistem AÇIK yönde iken eksik üretim (program > gerçek) pahalıdır: P(−) − PTF = 710 TL/MWh; fazla üretim PTF − P(+) = 90 TL/MWh.
    C her saatte 20 kW FAZLA tahmin eder (|hata| küçük), B 50 kW EKSİK tahmin eder (|hata| büyük) → C daha doğru ama daha pahalı."""
    idx = pd.date_range("2026-12-12T07:00Z", periods=4, freq="h")
    g = pd.Series(300.0, index=idx)
    prog = {"A": g + 100.0, "B": g - 50.0, "C": g + 20.0}
    r = _hesap(prog, g, _fiyat(idx, yon=np.array(["acik"] * 4)))
    u = r["uclu"]
    assert u["mod"]["C"]["wmape_pct"] < u["mod"]["B"]["wmape_pct"]          # doğruluk: C daha iyi
    assert u["mod"]["C"]["tl"] > u["mod"]["B"]["tl"] and u["mod"]["C"]["fark_tl"] < 0   # maliyet: C daha yüksek (fark negatif)
    e_c, k_c = _elle(320.0, 300.0, 3000.0, 3500.0, "acik")
    e_b, k_b = _elle(250.0, 300.0, 3000.0, 3500.0, "acik")
    assert u["mod"]["C"]["tl"] == pytest.approx(4 * (e_c + k_c)) and u["mod"]["B"]["tl"] == pytest.approx(4 * (e_b + k_b))
    assert (e_c, e_b) == (pytest.approx(0.02 * 710.0), pytest.approx(0.05 * 90.0))


def test_cekis_ve_pozisyon_ucune_de_ayni_verilir_yalniz_program_degisir():
    cekis = pd.Series(5.0, index=IDX[[3, 4]])        # sayaç saatlerinde çekiş (UEÇM) — karışık kaynak örneği
    r = _hesap(cekis_kw=cekis)
    f = _fiyat(IDX)
    for m in "ABC":
        beklenen = sum(sum(_elle(PROG[m][ts], GERCEK[ts], 3000.0, float(f.loc[ts, "smf"]), str(f.loc[ts, "yon"]), uecm_mwh=(0.005 if ts in cekis.index else 0.0)))
                       for ts in IDX)
        assert r["uclu"]["mod"][m]["tl"] == pytest.approx(beklenen, abs=1e-9), m
    uretim_poz = _hesap(pozisyon={"kaynak": "uretim", "sabit_mwh": None})["uclu"]
    assert all(uretim_poz["mod"][m]["edt_tl"] == pytest.approx(0.0) for m in "ABC")   # pozisyon = üretim → EDT sapması yok; KÜPST programa göre kalır
    assert uretim_poz["mod"]["A"]["kupst_tl"] > 0


def test_otuz_gunden_az_eslesmis_gozlemde_karar_beklemede():
    k = _hesap()["karar"]   # T5-Ek1: karar üçlü günü sayar; «kapsam» ve «ikili_gun» alanları eklendi, not genişledi
    assert (k["durum"], k["eslesmis_gun"], k["asgari_gun"], k["kapsam"]) == ("beklemede", 1, 30, "uclu") and "30 günden azsa karar beklemede kalır" in k["not"]
    idx = pd.date_range("2026-11-01T00:00Z", periods=24 * 31, freq="h")
    g = pd.Series(np.clip(np.sin((idx.hour - 4) / 10 * np.pi), 0, None) * 500.0, index=idx)
    r = _hesap({"A": g * 1.1, "B": g * 0.97, "C": g * 1.02}, g, _fiyat(idx))
    assert r["karar"]["durum"] == "degerlendirilebilir" and r["karar"]["eslesmis_gun"] >= 30 and r["uclu"]["gun"] >= 30


def test_sunum_json_uyumlu_ve_ham_sayilari_korur():
    import json
    r = _hesap()
    s = mq.sunum(r)
    json.dumps(s)
    assert len(s["saatlik_tl"]) == 10 and s["saatlik_tl"][0]["ts_utc"] == "2026-12-12T04:00:00+00:00"
    assert sum(x["A"] for x in s["saatlik_tl"]) == pytest.approx(r["uclu"]["mod"]["A"]["tl"])
