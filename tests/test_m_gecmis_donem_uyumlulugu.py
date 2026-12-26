"""M ortak regresyon (P6-20261222-V2) — geçmiş dönem uyumluluğu, saf kısım (GU-02, GU-05, GU-07).

GU-02: 2025, 2026 ve 2026/11 örnek dönemlerinde EDT, KÜPST ve DSG tutarları TABANLA kuruşu kuruşuna aynı. Beklenen özetler bu dosyanın
`_ozetler()` işlevi TABAN ağacında (130d573) çalıştırılarak üretildi (aynı dosya tabana kopyalanıp koşulduğunda da geçer — teslim kanıtı).
GU-05: kural teslim gününe göre seçilir; düzeltmenin işlendiği tarih (sistem saati 2027-02) Ekim 2026 hesabını değiştirmez.
GU-07: saatlik çerçevelerde tabandaki sütunların adı ve türü aynı; M yalnız yeni sütun ekler. Veri sentetik ve tohumludur; DB/ağ yok."""
from __future__ import annotations

import hashlib
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import kurallar as kr

TZ = "Europe/Istanbul"
DONEMLER = {"2025": "2025-06-09", "2026": "2026-06-08", "2026-11": "2026-11-09", "2026-10": "2026-10-05"}
YON = np.array(["acik", "fazla", "dengede"])

# Taban (130d573) ağacında üretildi: PYTHONPATH=src python -c "import test_m_gecmis_donem_uyumlulugu as t; t.yaz()"
BEKLENEN = json.loads("""{"2025": {"dsg": {"sha": "3540f6153e4f2364", "toplam": {"dagitilamayan": 0.0, "edt_bireysel": -17709.26, "edt_dsg": -39567.13, "edt_grup": -21857.87, "edt_tek": -51451.45, "esik": 16.8, "grup_edm": -6.26, "kayip_dsg": 8326.42, "kayip_tek": 20210.74, "kupst_uye": 1222.96, "netlesme_farki": 11884.31, "p_neg": 406051.56, "p_poz": 332528.2, "ptf": 367766.45, "smf": 369270.95}}, "tek": {"sha": "21a3ff276a074764", "toplam": {"belirsiz_2027": 0.0, "dengesizlik_maliyeti": 9112.29, "edt_neg": 99373.04, "edt_net": -93251.88, "edt_poz": 6121.16, "gerceklesen": 389.07, "gerceklesen_gelir": 919343.79, "k": 5.04, "kgup": 425.36, "kupsm": 9.84, "kupst": 694.23, "kupst_m": 16.8, "kupst_n": 5.04, "l": 5.04, "negatif_gider": 99373.04, "net_sapma": 0.0, "p_neg": 406051.56, "p_poz": 332528.2, "pozisyon": 425.36, "pozitif_gelir": 6121.16, "ptf": 367766.45, "referans_gelir": 928456.07, "sapma": -36.29, "smf": 369270.95, "toplam_maliyet": 9806.51, "uecm": 0.0}}, "uye": {"sha": "4b125e1648cf64f9", "toplam": {"A.bireysel": -7.29, "A.dagitilan": -16854.29, "A.edm": -36.29, "A.edt_bireysel": -19508.14, "A.edt_dsg": -36362.43, "A.edt_tek": -93251.88, "A.grup_payi": -29.0, "A.kupst": 694.23, "A.netlesme_farki": 56889.45, "A.pay": 34.49, "A.ph": 428.34, "A.uretim": 389.07, "B.bireysel": 1.38, "B.dagitilan": 94.4, "B.edm": 24.64, "B.edt_bireysel": 734.31, "B.edt_dsg": 828.71, "B.edt_tek": 44807.01, "B.grup_payi": 23.26, "B.kupst": 352.77, "B.netlesme_farki": -43978.3, "B.pay": 27.45, "B.ph": 453.05, "B.uretim": 450.0, "C.bireysel": 0.05, "C.dagitilan": -5097.99, "C.edm": -0.48, "C.edt_bireysel": 1064.57, "C.edt_dsg": -4033.42, "C.edt_tek": -3006.58, "C.grup_payi": -0.53, "C.kupst": 175.96, "C.netlesme_farki": -1026.84, "C.pay": 21.05, "C.ph": 435.68, "C.uretim": 424.88}}}, "2026": {"dsg": {"sha": "f7400f690259bc33", "toplam": {"dagitilamayan": 0.0, "edt_bireysel": -31520.97, "edt_dsg": -39332.0, "edt_grup": -7811.03, "edt_tek": -48192.41, "esik": 8.4, "grup_edm": -0.16, "kayip_dsg": 16383.75, "kayip_tek": 25244.16, "kupst_uye": 3543.31, "netlesme_farki": 8860.41, "p_neg": 430002.83, "p_poz": 339746.5, "ptf": 388354.55, "smf": 377401.92}}, "tek": {"sha": "dac5cdd605a28d38", "toplam": {"belirsiz_2027": 0.0, "dengesizlik_maliyeti": 11417.97, "edt_neg": 112762.74, "edt_net": -103699.37, "edt_poz": 9063.37, "gerceklesen": 388.32, "gerceklesen_gelir": 961850.09, "k": 6.87, "kgup": 425.36, "kupsm": 15.63, "kupst": 2163.82, "kupst_m": 13.44, "kupst_n": 8.4, "l": 6.69, "negatif_gider": 112762.74, "net_sapma": 0.0, "p_neg": 430002.83, "p_poz": 339746.5, "pozisyon": 425.36, "pozitif_gelir": 9063.37, "ptf": 388354.55, "referans_gelir": 973268.07, "sapma": -37.04, "smf": 377401.92, "toplam_maliyet": 13581.79, "uecm": 0.0}}, "uye": {"sha": "61066bf566022f07", "toplam": {"A.bireysel": -19.96, "A.dagitilan": -6039.3, "A.edm": -37.04, "A.edt_bireysel": -56845.85, "A.edt_dsg": -62885.15, "A.edt_tek": -103699.37, "A.grup_payi": -17.08, "A.kupst": 2163.82, "A.netlesme_farki": 40814.22, "A.pay": 30.95, "A.ph": 429.03, "A.uretim": 388.32, "B.bireysel": 11.21, "B.dagitilan": 111.66, "B.edm": 26.33, "B.edt_bireysel": 22974.21, "B.edt_dsg": 23085.87, "B.edt_tek": 54258.37, "B.grup_payi": 15.12, "B.kupst": 932.55, "B.netlesme_farki": -31172.51, "B.pay": 27.05, "B.ph": 453.65, "B.uretim": 451.69, "C.bireysel": 1.72, "C.dagitilan": -1883.39, "C.edm": 3.53, "C.edt_bireysel": 2350.67, "C.edt_dsg": 467.28, "C.edt_tek": 1248.59, "C.grup_payi": 1.8, "C.kupst": 446.94, "C.netlesme_farki": -781.3, "C.pay": 24.0, "C.ph": 437.97, "C.uretim": 428.89}}}, "2026-10": {"dsg": {"sha": "fb1e79b0b56729f1", "toplam": {"dagitilamayan": 0.0, "edt_bireysel": -21464.08, "edt_dsg": -33370.27, "edt_grup": -11906.2, "edt_tek": -42395.89, "esik": 8.4, "grup_edm": -3.75, "kayip_dsg": 16096.16, "kayip_tek": 25121.78, "kupst_uye": 3089.39, "netlesme_farki": 9025.62, "p_neg": 441919.13, "p_poz": 356874.08, "ptf": 395300.81, "smf": 400558.06}}, "tek": {"sha": "c5a96c67806c8a8c", "toplam": {"belirsiz_2027": 0.0, "dengesizlik_maliyeti": 12656.26, "edt_neg": 98839.11, "edt_net": -94311.49, "edt_poz": 4527.62, "gerceklesen": 388.47, "gerceklesen_gelir": 915490.14, "k": 6.75, "kgup": 425.36, "kupsm": 12.25, "kupst": 1466.39, "kupst_m": 13.44, "kupst_n": 8.4, "l": 6.72, "negatif_gider": 98839.11, "net_sapma": 0.0, "p_neg": 441919.13, "p_poz": 356874.08, "pozisyon": 425.36, "pozitif_gelir": 4527.62, "ptf": 395300.81, "referans_gelir": 928146.4, "sapma": -36.89, "smf": 400558.06, "toplam_maliyet": 14122.65, "uecm": 0.0}}, "uye": {"sha": "095971a4658b6638", "toplam": {"A.bireysel": -19.36, "A.dagitilan": -6987.82, "A.edm": -36.89, "A.edt_bireysel": -47511.29, "A.edt_dsg": -54499.12, "A.edt_tek": -94311.49, "A.grup_payi": -17.53, "A.kupst": 1466.39, "A.netlesme_farki": 39812.38, "A.pay": 30.74, "A.ph": 426.95, "A.uretim": 388.47, "B.bireysel": 11.84, "B.dagitilan": -494.7, "B.edm": 26.47, "B.edt_bireysel": 24255.28, "B.edt_dsg": 23760.58, "B.edt_tek": 56396.29, "B.grup_payi": 14.63, "B.kupst": 983.75, "B.netlesme_farki": -32635.71, "B.pay": 27.84, "B.ph": 454.03, "B.uretim": 451.83, "C.bireysel": 0.6, "C.dagitilan": -4423.68, "C.edm": -0.25, "C.edt_bireysel": 1791.94, "C.edt_dsg": -2631.74, "C.edt_tek": -4480.69, "C.grup_payi": -0.86, "C.kupst": 639.26, "C.netlesme_farki": 1848.95, "C.pay": 24.42, "C.ph": 436.27, "C.uretim": 425.11}}}, "2026-11": {"dsg": {"sha": "3e5fc64cd27563fa", "toplam": {"dagitilamayan": 0.0, "edt_bireysel": -35777.93, "edt_dsg": -42196.28, "edt_grup": -6418.34, "edt_tek": -51553.88, "esik": 8.4, "grup_edm": 0.59, "kayip_dsg": 13696.04, "kayip_tek": 23053.64, "kupst_uye": 3387.56, "netlesme_farki": 9357.6, "p_neg": 448797.82, "p_poz": 362723.47, "ptf": 405476.34, "smf": 401150.26}}, "tek": {"sha": "9ee3cbe46d9381d6", "toplam": {"belirsiz_2027": 0.0, "dengesizlik_maliyeti": 9891.16, "edt_neg": 117963.75, "edt_net": -110586.68, "edt_poz": 7377.07, "gerceklesen": 388.75, "gerceklesen_gelir": 1098148.94, "k": 6.84, "kgup": 425.36, "kupsm": 14.53, "kupst": 1949.11, "kupst_m": 13.44, "kupst_n": 8.4, "l": 6.69, "negatif_gider": 117963.75, "net_sapma": 168.0, "p_neg": 448797.82, "p_poz": 362723.47, "pozisyon": 425.36, "pozitif_gelir": 7377.07, "ptf": 405476.34, "referans_gelir": 1108040.1, "sapma": -36.62, "smf": 401150.26, "toplam_maliyet": 11840.27, "uecm": 0.0}}, "uye": {"sha": "90a618a1118524ba", "toplam": {"A.bireysel": -19.79, "A.dagitilan": -3317.86, "A.edm": -36.62, "A.edt_bireysel": -56839.05, "A.edt_dsg": -60156.91, "A.edt_tek": -110586.68, "A.grup_payi": -16.82, "A.kupst": 1949.11, "A.netlesme_farki": 50429.77, "A.pay": 30.5, "A.ph": 428.26, "A.uretim": 388.75, "B.bireysel": 8.5, "B.dagitilan": -337.85, "B.edm": 22.76, "B.edt_bireysel": 19039.16, "B.edt_dsg": 18701.3, "B.edt_tek": 53802.02, "B.grup_payi": 14.26, "B.kupst": 1072.74, "B.netlesme_farki": -35100.71, "B.pay": 28.46, "B.ph": 452.34, "B.uretim": 448.12, "C.bireysel": 2.38, "C.dagitilan": -2762.63, "C.edm": 5.53, "C.edt_bireysel": 2021.96, "C.edt_dsg": -740.67, "C.edt_tek": 5230.78, "C.grup_payi": 3.15, "C.kupst": 365.71, "C.netlesme_farki": -5971.45, "C.pay": 24.04, "C.ph": 438.46, "C.uretim": 430.89}}}}""")
TABAN_SUTUNLARI = json.loads("""{"tek": {"kgup": "float64", "gerceklesen": "float64", "pozisyon": "float64", "sapma": "float64", "ptf": "float64", "smf": "float64", "yon": "str", "k": "float64", "l": "float64", "p_neg": "float64", "p_poz": "float64", "dal": "str", "edt_neg": "float64", "edt_poz": "float64", "edt_net": "float64", "pozitif_gelir": "float64", "negatif_gider": "float64", "referans_gelir": "float64", "gerceklesen_gelir": "float64", "dengesizlik_maliyeti": "float64", "kupsm": "float64", "kupst_m": "float64", "kupst_n": "float64", "kupst": "float64", "toplam_maliyet": "float64", "kural_surumu": "str", "rejim": "str", "durum": "str", "belirsiz_2027": "bool", "net_sapma": "bool", "uecm": "float64"}, "dsg": {"ptf": "float64", "smf": "float64", "yon": "str", "p_neg": "float64", "p_poz": "float64", "esik": "float64", "grup_edm": "float64", "edt_grup": "float64", "edt_bireysel": "float64", "edt_dsg": "float64", "edt_tek": "float64", "netlesme_farki": "float64", "kayip_tek": "float64", "kayip_dsg": "float64", "kupst_uye": "float64", "kural_surumu": "str", "durum": "str", "dagitilamayan": "float64", "dagitim_durumu": "str"}, "uye": {"edm": "float64", "ph": "float64", "grup_payi": "float64", "bireysel": "float64", "edt_tek": "float64", "edt_bireysel": "float64", "kupst": "float64", "uretim": "float64", "pay": "float64", "dagitilan": "float64", "edt_dsg": "float64", "netlesme_farki": "float64"}}""")


def _girdi(bas: str, tohum: int):
    idx = pd.date_range(pd.Timestamp(bas, tz=TZ), periods=24 * 7, freq="h").tz_convert("UTC")
    rng = np.random.default_rng(tohum)
    h = idx.tz_convert(TZ).hour.values
    gunes = np.clip(np.sin((h - 6) / 12 * np.pi), 0, None)
    kgup = pd.Series(np.round(8.0 * gunes, 3), index=idx)
    ger = {ad: pd.Series(np.round(np.clip(8.0 * gunes * c + rng.normal(0, 0.35, len(idx)) * (gunes > 0), 0, None), 3), index=idx)
           for ad, c in (("A", 0.91), ("B", 1.07), ("C", 1.00))}
    ptf = pd.Series(np.round(rng.uniform(0, 4500, len(idx)), 2), index=idx)
    ptf.iloc[::17] = 4500.0; ptf.iloc[5::23] = 30.0           # tavan ve taban dallarını da gezdir
    smf = pd.Series(np.round(np.clip(ptf.values + rng.normal(0, 400, len(idx)), 0, 4500), 2), index=idx)
    yon = pd.Series(YON[rng.integers(0, 3, len(idx))], index=idx)
    return idx, kgup, ger, ptf, smf, yon


def _sayisal_ozet(df: pd.DataFrame) -> dict:
    """Sayısal sütunların kuruşa yuvarlanmış toplamı + bütün hücrelerin özeti (NaN ayrı sayılır)."""
    say = df.select_dtypes(include=[np.number, bool]).astype(float)
    yuv = say.round(2)
    govde = "\n".join(f"{c}|" + ",".join("nan" if v != v else f"{v:.2f}" for v in yuv[c].values) for c in sorted(yuv.columns))
    return {"sha": hashlib.sha256(govde.encode()).hexdigest()[:16], "toplam": {c: round(float(np.nansum(say[c].values)), 2) for c in sorted(say.columns)}}


def _tek(bas, tohum, sutunlar=None):
    idx, kgup, ger, ptf, smf, yon = _girdi(bas, tohum)
    f = d.saatlik(kgup, ger["A"], ptf, smf, yon=yon, segment="lisansli_serbest")
    return f if sutunlar is None else f[sutunlar]


def _dsg_ham(bas, tohum):
    idx, kgup, ger, ptf, smf, yon = _girdi(bas, tohum)
    return d.dsg_saatlik({a: kgup for a in ger}, ger, ptf, smf, yon=yon, segmentler={a: "lisansli_serbest" for a in ger}, dagitim_anahtari="sapma")


def _dsg(bas, tohum, sutunlar=None):
    f = _dsg_ham(bas, tohum)["saatlik"]
    return f if sutunlar is None else f[sutunlar]


def _uye(bas, tohum, sutunlar=None):
    """Üye çerçeveleri (A, B, C) tek çerçevede, sütunlar `A.edm` biçiminde."""
    u = _dsg_ham(bas, tohum)["uyeler"]
    return pd.concat({a: (f if sutunlar is None else f[sutunlar]) for a, f in sorted(u.items())}, axis=1).pipe(lambda x: x.set_axis([f"{a}.{c}" for a, c in x.columns], axis=1))


URETICI = {"tek": _tek, "dsg": _dsg, "uye": _uye}


def _ozetler(sutunlar=None) -> dict:
    return {ad: {tur: _sayisal_ozet(ur(bas, 100 + i, None if sutunlar is None else sutunlar[tur])) for tur, ur in URETICI.items()}
            for i, (ad, bas) in enumerate(DONEMLER.items())}


def _sutunlar() -> dict:
    u = _dsg_ham(DONEMLER["2026"], 101)["uyeler"]["A"]
    return {"tek": {c: str(t) for c, t in _tek(DONEMLER["2026"], 101).dtypes.items()}, "dsg": {c: str(t) for c, t in _dsg(DONEMLER["2026"], 101).dtypes.items()},
            "uye": {c: str(t) for c, t in u.dtypes.items()}}


def yaz():   # yalnız taban ağacında beklenenleri üretmek için (test değil)
    s = _sutunlar()
    print("SUTUNLAR=" + json.dumps(s, ensure_ascii=False))
    print("BEKLENEN=" + json.dumps(_ozetler({k: list(v) for k, v in s.items()}), ensure_ascii=False, sort_keys=True))


@pytest.mark.parametrize("donem", list(DONEMLER))
def test_gu02_ornek_donem_tutarlari_tabanla_kurusu_kurusuna_ayni(donem):
    s = {k: list(v) for k, v in TABAN_SUTUNLARI.items()}
    i = list(DONEMLER).index(donem)
    for tur, ur in URETICI.items():
        o = _sayisal_ozet(ur(DONEMLER[donem], 100 + i, s[tur]))
        assert o["toplam"] == BEKLENEN[donem][tur]["toplam"], (donem, tur)
        assert o["sha"] == BEKLENEN[donem][tur]["sha"], (donem, tur)
    assert abs(BEKLENEN[donem]["tek"]["toplam"]["edt_net"]) > 1000 and BEKLENEN[donem]["dsg"]["toplam"]                 # boş karşılaştırma değil


def test_gu07_saatlik_cercevelerde_eski_sutunlarin_adi_ve_turu_ayni_yalniz_yeni_sutun_eklenir():
    simdi = _sutunlar()
    for tur in ("tek", "dsg", "uye"):
        for sutun, tip in TABAN_SUTUNLARI[tur].items():
            assert sutun in simdi[tur], f"{tur}: tabandaki sütun kayboldu: {sutun}"
            assert simdi[tur][sutun] == tip, f"{tur}.{sutun}: tür {tip} → {simdi[tur][sutun]}"
        assert [c for c in simdi[tur] if c in TABAN_SUTUNLARI[tur]] == list(TABAN_SUTUNLARI[tur]), f"{tur}: eski sütunların birbirine göre sırası değişti"
        yeni = set(simdi[tur]) - set(TABAN_SUTUNLARI[tur])
        assert yeni <= {"kural_surumu_tam", "belirsiz_2027"}, f"{tur}: beklenmeyen yeni sütun {yeni}"


def test_gu05_ekim_2026_kurali_islem_tarihinden_bagimsiz(monkeypatch):
    """Fatura dönemi 2026-10, versiyon (düzeltmenin işlendiği) dönem 2027-02: eşik 0,05 ve Ekim 2026 formülü."""
    onceki = _sayisal_ozet(_dsg(DONEMLER["2026-10"], 103, list(TABAN_SUTUNLARI["dsg"])))
    k = kr.kural(date(2026, 10, 15), "lisansli_serbest")
    assert k.dsg_esik == 0.05 and k.surum_tam.endswith("+dsg5") and k.edt.rejim == "2026" and not k.kupst.net_sapma        # Ekim 2026: net sapma 1.11.2026'da başlar
    assert kr.kural(date(2026, 11, 1), "lisansli_serbest").kupst.net_sapma

    import datetime as _dt

    class _Sahte2027(_dt.date):
        @classmethod
        def today(cls):
            return cls(2027, 2, 10)

    class _SahteAn(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 2, 10, 9, 0, tzinfo=tz)

        @classmethod
        def utcnow(cls):
            return cls(2027, 2, 10, 6, 0)
    for mod in (kr, d):
        for ad, sahte in (("date", _Sahte2027), ("datetime", _SahteAn)):
            if hasattr(mod, ad):
                monkeypatch.setattr(mod, ad, sahte)
    f = _dsg(DONEMLER["2026-10"], 103)
    assert set(np.unique(f["esik"].dropna().values)) == {0.05}
    assert _sayisal_ozet(f[list(TABAN_SUTUNLARI["dsg"])]) == onceki == BEKLENEN["2026-10"]["dsg"]
    assert _sayisal_ozet(_uye(DONEMLER["2026-10"], 103, list(TABAN_SUTUNLARI["uye"]))) == BEKLENEN["2026-10"]["uye"]
    k2 = kr.kural(_dt.date(2026, 10, 15), "lisansli_serbest")
    assert k2.surum_tam == k.surum_tam and k2.dsg_esik == 0.05
