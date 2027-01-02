"""Paket 3 (F-10, F-24) — finansal kapsam. SAF ve servis düzeyi (veritabanı yok); TimescaleDB testleri tests/test_db_p8_f10_f24_finans.py içinde.

Beklenenler ürün çıktısından değil, elle hesaptan yazıldı (altı saatlik sentetik örnek, 1 Aralık 2026 09:00–14:00 İstanbul):
  ölçüm 1,0 / 2,0 / 3,0 / 3,0 / 2,0 / 1,0 MWh; bildirilen KGÜP 1,5 / 2,5 / 3,5 / 3,5 / 2,5 / 1,5 MWh → her saat 0,5 MWh açık.
  PTF 2000, SMF 2200, sistem yönü açık (enerji açığı). P(−) = max(PTF, SMF) × 1,06 = 2332 TL/MWh → saat başına 1166 TL borç → 6 saat −6.996,00 TL.
  KÜPST: (0,5 − 0,08 × program) × max(750, 2000, 2200) × 0,05 → 41,80 / 33,00 / 24,20 / 24,20 / 33,00 / 41,80 → 198,00 TL.
Bu sayılar YALNIZ bu örneğe aittir; başka veri kümelerine sabitlenmez.

F-10: geçerli bildirilen KGÜP (0 MWh dahil) önceliklidir; bildirim yoksa öneriye dönülür; öneri eksik diye bildirimli saat düşmez;
      ölçüm yokluğu ile iki program kaynağının yokluğu ayrı sayılır.
F-24: yön, fiyat ve ölçüm eksikliği ayrı sayılır; EDT 5/6 saatte hesaplanırsa «kısmi», 0/6'da BOŞ (0,00 değil); gerçek sıfır korunur;
      kapsam eksikse toplam kesin sunulmaz; satış ve KÜPST kalemleri korunur; saat kümeleri zorla eşitlenmez. Ticari formül değişmez."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import portfoy_finans as pf
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe

IDX = pd.date_range("2026-12-01 06:00", periods=6, freq="h", tz="UTC")
DONEM = {"tur": "ozel", "bas": date(2026, 12, 1), "bit": date(2026, 12, 2), "tz": "Europe/Istanbul", "saat": 6, "kod": "sentetik"}
OLCUM_KW = [1000.0, 2000.0, 3000.0, 3000.0, 2000.0, 1000.0]
BILDIRIM = [1.5, 2.5, 3.5, 3.5, 2.5, 1.5]
EDT_TAM, KUPST_TAM = -6996.00, 198.00
PJ = {"segment": "lisansli_serbest", "tarife": {"tip": "ptf", "prim_oran": 0.0, "sabit_ek_tl_mwh": 0.0}}
YOK = float("nan")


def _df(olcum=OLCUM_KW, oneri=None):
    oneri = [b * 1000.0 for b in BILDIRIM] if oneri is None else oneri
    return pd.DataFrame({"ts_utc": IDX, "gercek_kw": np.array(olcum, float), "kgup_kw": np.array(oneri, float), "naif_kw": np.nan})


def _fiyat(ptf=2000.0, smf=2200.0, yon="acik"):
    liste = lambda v: v if isinstance(v, list) else [v] * 6   # noqa: E731
    return pd.DataFrame({"ptf": pd.array(liste(ptf), dtype="float64"), "smf": pd.array(liste(smf), dtype="float64"), "yon": liste(yon), "kaynak": "epias"}, index=IDX)


def _bil(deger=BILDIRIM):
    return None if deger is None else pd.Series(deger, index=IDX, dtype=float)


def _saf(df, fiyat, bil):
    seg = ds.segment_bilgisi(PJ)
    return ds.saatlik_hesap(df, fiyat, ds.katsayilar(PJ), seg["segment"], 0, False, bil, ds.pozisyon_ayari(PJ))


def _zincir(df, fiyat, bil, pj=PJ):
    """Ürünün saf zinciri, ozet() ile aynı sırada: fe.saatlik → satis_geliri_saf → uzlastirma_bilesenleri_saf → mercekler_saf."""
    seg = ds.segment_bilgisi(pj); kat = ds.katsayilar(pj)
    g = {"df": df.set_index("ts_utc"), "fiyat": fiyat, "kat": kat, "segment": seg["segment"], "ariza_sayisi": 0, "luy_istisna": False, "bildirilen": bil,
         "pozisyon": ds.pozisyon_ayari(pj)}
    pv, fo = fe.saatlik(g)
    ge = fe.satis_geliri_saf(DONEM, IDX, df.set_index("ts_utc")["gercek_kw"], pj["tarife"], fiyat, None, seg["segment"], None)
    uz = fe.uzlastirma_bilesenleri_saf(DONEM, IDX, pv, fo, seg, kat, False, None, {})
    alan = ("kod", "ad", "tutar_tl", "alacak_tl", "borc_tl", "nitelik", "kaynak", "kapsam_saat", "beklenen_saat", "kural_surumu", "dayanak", "toplanir", "notlar", "taban")
    gelir = fn.Bilesen(**{k: v for k, v in ge["bilesenler"][0].items() if k in alan})
    nes = {b.kod: b for b in uz["_nesneler"]}
    rej = fe.rejim(pj["tarife"], seg["segment"]); sor = fe.dengesizlik_sorumlusu(pj, rej, seg["segment"], uz.get("santral_tasir"))
    mk = fe.mercekler_saf(pv, gelir, nes[fe.KOD_EDT], nes[fe.KOD_KUPST], rej, sor, IDX, pj["tarife"], None)
    kalem = lambda mercek, kod: next(b.sozluk() for b in mk[mercek]["bilesenler"] if b.kod == kod)   # noqa: E731
    return {"pv": pv, "fo": fo, "uz": uz, "mk": mk, "edt": nes[fe.KOD_EDT].sozluk(), "kupst": nes[fe.KOD_KUPST].sozluk(), "kalem": kalem,
            "nakit": mk["nakit"]["toplam"], "performans": mk["performans"]["toplam"]}


# ================================================================================================================ F-10
@pytest.mark.parametrize("eksik_oneri", [0, 2, 6])
def test_f10_saf_bildirim_varken_oneri_eksikligi_saat_dusurmez(eksik_oneri):
    """0, 2 ve 6 eksik öneride EDT −6.996 TL ve KÜPST 198 TL DEĞİŞMEZ; program kaynağı her saatte «bildirilen»."""
    oneri = [YOK] * eksik_oneri + [b * 1000.0 for b in BILDIRIM[eksik_oneri:]]
    pv, fo, x, _ = _saf(_df(oneri=oneri), _fiyat(), _bil())
    assert pv is not None and len(pv) == 6 and len(x) == 6
    assert float(pv["edt_net"].sum()) == pytest.approx(EDT_TAM, abs=0.01) and float(pv["kupst"].sum()) == pytest.approx(KUPST_TAM, abs=0.01)
    assert set(pv["program_kaynak"]) == {"bildirilen"} and list(pv["kgup"].round(3)) == BILDIRIM
    assert int(pv["oneri"].isna().sum()) == eksik_oneri, "öneri yalnız bilgi sütunudur; eksikse boş kalır, bildirimle doldurulmaz"


def test_f10_sifir_bildirim_gecerli_beyandir_ve_oneriden_onceliklidir():
    pv, _, _, _ = _saf(_df(oneri=[YOK, YOK, 3500.0, 3500.0, 2500.0, 1500.0]), _fiyat(), _bil([0.0] * 6))
    assert list(pv["kgup"]) == [0.0] * 6 and set(pv["program_kaynak"]) == {"bildirilen"} and (pv["sapma"] > 0).all()


def test_f10_bildirim_yoksa_oneriye_donulur_saat_bazinda():
    """Bildirim yalnız ilk üç saatte: o saatlerde bildirim, kalanında öneri; ikisi de olmayan saat hesaba girmez."""
    bil = pd.Series([1.5, 2.5, 3.5, YOK, YOK, YOK], index=IDX, dtype=float)
    pv, _, _, _ = _saf(_df(oneri=[YOK, 9999.0, YOK, 3500.0, YOK, 1500.0]), _fiyat(), bil)
    assert list(pv.index) == [IDX[0], IDX[1], IDX[2], IDX[3], IDX[5]]
    assert list(pv["program_kaynak"]) == ["bildirilen", "bildirilen", "bildirilen", "oneri", "oneri"]
    assert list(pv["kgup"].round(3)) == [1.5, 2.5, 3.5, 3.5, 1.5], "bildirimli saatte öneri (9,999 MWh) kullanılmaz"


def test_f10_bildirim_serisi_hic_yokken_eski_davranis_oneri():
    pv, _, _, _ = _saf(_df(oneri=[1500.0, YOK, 3500.0, 3500.0, 2500.0, 1500.0]), _fiyat(), None)
    assert len(pv) == 5 and IDX[1] not in pv.index and set(pv["program_kaynak"]) == {"oneri"}
    pv2, _, _, _ = _saf(_df(oneri=[YOK] * 6), _fiyat(), None)
    assert pv2 is None, "bildirim de öneri de yok: sonuç BOŞ (0 TL değil)"


def test_f10_olcum_yoklugu_ile_program_yoklugu_ayri_sayilir():
    """Saat 0: ölçüm yok (program var). Saat 1: program yok (ölçüm var; bildirim de öneri de yok). Saat 2: ikisi de yok. Kalan üç saat tam."""
    df = _df(olcum=[YOK, 2000.0, YOK, 3000.0, 2000.0, 1000.0], oneri=[1500.0, YOK, YOK, YOK, YOK, YOK])
    bil = pd.Series([YOK, YOK, YOK, 3.5, 2.5, 1.5], index=IDX, dtype=float)
    pv, _, _, _ = _saf(df, _fiyat(), bil)
    k = ds.kapsam_sayimi(df, _fiyat(), bil, pv)
    assert k == {"saat": 6, "olcum_yok": 1, "program_yok": 1, "olcum_ve_program_yok": 1, "fiyat_yok": 0, "yon_eksik": 0, "yon_eksik_sifir_sapma": 0,
                 "edt_gereken": 3, "edt_hesaplanan": 3}
    assert ds.kapsam_metni(k) == "1 saatte ölçüm yok; 1 saatte program yok (bildirilen KGÜP ve öneri birlikte eksik); 1 saatte ölçüm de program da yok."
    r = _zincir(df, _fiyat(), bil)
    assert r["edt"]["kapsam_saat"] == 3 and r["edt"]["gereken_saat"] == 3 and r["edt"]["kismi"] is False, "ölçümü ya da programı olmayan saat «kısmi» yapmaz; ayrı sayılır"
    assert r["edt"]["eksik_saat"] == {"olcum_yok": 1, "program_yok": 1, "olcum_ve_program_yok": 1, "fiyat_yok": 0, "yon_eksik": 0}
    assert any(n.startswith("Nedene göre: 1 saatte ölçüm yok; 1 saatte program yok") for n in r["edt"]["notlar"])


def test_f10_hic_olcum_yok_ve_hic_program_yok_notlari_ayrilir():
    yalniz_program = _zincir(_df(olcum=[YOK] * 6), _fiyat(), _bil())
    assert yalniz_program["edt"]["tutar_tl"] is None and yalniz_program["edt"]["notlar"][:2] == ["Program ve ölçüm birlikte olan saat yok.", "6 saatte ölçüm yok."]
    yalniz_olcum = _zincir(_df(oneri=[YOK] * 6), _fiyat(), None)
    assert yalniz_olcum["edt"]["tutar_tl"] is None
    assert yalniz_olcum["edt"]["notlar"][:2] == ["Program ve ölçüm birlikte olan saat yok.", "6 saatte program yok (bildirilen KGÜP ve öneri birlikte eksik)."]
    assert yalniz_olcum["kupst"]["tutar_tl"] is None and yalniz_olcum["nakit"]["tutar_tl"] is None


@pytest.mark.parametrize("eksik_oneri", [0, 2, 6])
def test_f10_servis_zinciri_musteri_bilesenleri(eksik_oneri):
    oneri = [YOK] * eksik_oneri + [b * 1000.0 for b in BILDIRIM[eksik_oneri:]]
    r = _zincir(_df(oneri=oneri), _fiyat(), _bil())
    assert r["edt"]["tutar_tl"] == pytest.approx(EDT_TAM, abs=0.01) and r["edt"]["kapsam_saat"] == 6 and r["edt"]["kismi"] is False
    assert r["kupst"]["tutar_tl"] == pytest.approx(-KUPST_TAM, abs=0.01), "KÜPST santral aleyhine (eksi) yazılır"
    assert r["fo"]["kapsam"]["edt_gereken"] == 6 and r["fo"]["kapsam"]["edt_hesaplanan"] == 6
    assert r["nakit"]["nitelik"] == "hesaplanan" and r["nakit"]["eksik"] == [] and r["nakit"]["kismi"] == []


# ================================================================================================================ F-24
def test_f24_tam_kapsam_degismez():
    r = _zincir(_df(), _fiyat(), _bil())
    gelir = sum(b * 2000.0 for b in BILDIRIM)   # pozisyon × PTF = 30.000 TL
    assert r["nakit"]["tutar_tl"] == pytest.approx(gelir + EDT_TAM - KUPST_TAM, abs=0.01) and r["nakit"]["kismi"] == [] and r["nakit"]["nitelik"] == "hesaplanan"
    assert r["performans"]["tutar_tl"] == pytest.approx(r["nakit"]["tutar_tl"], abs=0.01), "tam kapsamda PTF kimliği: iki mercek aynı toplam"
    assert any("ikisi aynı toplamdır" in n for n in r["mk"]["notlar"])


def test_f24_bes_altida_edt_kismi_toplam_kesin_degil_satis_ve_kupst_korunur():
    """Bir saatte sistem yönü yok: EDT 5 saatte (−5.830 TL), «kısmi»; KÜPST 6 saatte (198 TL) ve pozisyon geliri 6 saatte (30.000 TL) KORUNUR."""
    r = _zincir(_df(), _fiyat(yon=["acik", "acik", None, "acik", "acik", "acik"]), _bil())
    assert r["edt"]["tutar_tl"] == pytest.approx(5 * -1166.0, abs=0.01) and r["edt"]["kapsam_saat"] == 5 and r["edt"]["gereken_saat"] == 6
    assert r["edt"]["kismi"] is True and r["edt"]["eksik_saat"]["yon_eksik"] == 1 and r["edt"]["nitelik"] == "hesaplanan"
    assert r["edt"]["notlar"][0] == "Kısmi: tutar, ölçümü ve programı olan 6 saatin 5 saatinde hesaplandı; kalan 1 saatin tutarı bu toplamda yok."
    assert r["kupst"]["tutar_tl"] == pytest.approx(-KUPST_TAM, abs=0.01) and r["kupst"]["kapsam_saat"] == 6 and r["kupst"]["kismi"] is False, "KÜPST yönden bağımsız"
    gelir = r["kalem"]("nakit", "satis_geliri")
    assert gelir["tutar_tl"] == pytest.approx(30000.0, abs=0.01) and gelir["kapsam_saat"] == 6 and gelir["kismi"] is False, "saat kümeleri zorla eşitlenmez"
    assert r["nakit"]["tutar_tl"] == pytest.approx(30000.0 - 5830.0 - 198.0, abs=0.01)
    assert r["nakit"]["kismi"] == ["dengesizlik"] and r["nakit"]["eksik"] == [] and r["nakit"]["nitelik"] == "senaryo", "gelir dahil toplam kesin sunulmaz"
    assert r["performans"]["kismi"] == ["dengesizlik_kaybi"] and r["performans"]["nitelik"] == "senaryo"
    assert not any("ikisi aynı toplamdır" in n for n in r["mk"]["notlar"]) and any("iki mercek ayrışır" in n for n in r["mk"]["notlar"])
    assert r["fo"]["kapsam"]["yon_eksik"] == 1 and r["fo"]["kapsam"]["edt_hesaplanan"] == 5 and r["fo"]["kapsam"]["fiyat_yok"] == 0


def test_f24_sifir_altida_hesaplanamayan_edt_bos_gosterilir_sifir_degil():
    r = _zincir(_df(), _fiyat(yon=None), _bil())
    assert r["edt"]["tutar_tl"] is None and r["edt"]["alacak_tl"] is None and r["edt"]["borc_tl"] is None and r["edt"]["nitelik"] == "eksik"
    assert r["edt"]["kapsam_saat"] == 0 and r["edt"]["gereken_saat"] == 6 and r["edt"]["kismi"] is False
    assert r["edt"]["notlar"][0] == "Enerji dengesizlik tutarı hesaplanamadı: 6 saatte sistem yönü yok."
    assert r["kupst"]["tutar_tl"] == pytest.approx(-KUPST_TAM, abs=0.01) and r["kalem"]("nakit", "satis_geliri")["tutar_tl"] == pytest.approx(30000.0, abs=0.01)
    assert r["nakit"]["eksik"] == ["dengesizlik"] and r["nakit"]["nitelik"] == "senaryo" and r["nakit"]["tutar_tl"] == pytest.approx(30000.0 - 198.0, abs=0.01)
    kayip = r["kalem"]("performans", "dengesizlik_kaybi")
    assert kayip["tutar_tl"] is None and kayip["nitelik"] == "eksik" and r["performans"]["eksik"] == ["dengesizlik_kaybi"]


def test_f24_gercek_sifir_korunur():
    """Ölçüm = program, yön VAR: EDT gerçekten 0,00 TL'dir; boş gösterilmez, kısmi sayılmaz."""
    r = _zincir(_df(olcum=[b * 1000.0 for b in BILDIRIM]), _fiyat(yon="dengede"), _bil())
    assert r["edt"]["tutar_tl"] == 0.0 and r["edt"]["nitelik"] == "hesaplanan" and r["edt"]["kapsam_saat"] == 6 and r["edt"]["kismi"] is False
    assert r["kupst"]["tutar_tl"] == 0.0 and r["nakit"]["kismi"] == [] and r["nakit"]["eksik"] == [] and r["nakit"]["tutar_tl"] == pytest.approx(30000.0, abs=0.01)


def test_f24_sifir_sapmada_yon_yururlukteki_cekirdek_kuraliyla_gereklidir():
    """Mevcut kural doğrulaması: dengesizlik.saatlik yönü olmayan saati sapma 0 MWh olsa da «yon_eksik» sayar ve EDT'yi boş bırakır (0 × boş fiyat).
    Bu paket kuralı DEĞİŞTİRMEZ: sıfır sapmalı, yönü eksik saat hesaplanmış sayılmaz; yalnız ayrıca sayılır (yon_eksik_sifir_sapma)."""
    r = _zincir(_df(olcum=[b * 1000.0 for b in BILDIRIM]), _fiyat(yon=["dengede", None, "dengede", "dengede", "dengede", "dengede"]), _bil())
    assert r["pv"].loc[IDX[1], "durum"] == "yon_eksik" and float(r["pv"].loc[IDX[1], "sapma"]) == 0.0 and pd.isna(r["pv"].loc[IDX[1], "edt_net"])
    assert r["fo"]["kapsam"]["yon_eksik"] == 1 and r["fo"]["kapsam"]["yon_eksik_sifir_sapma"] == 1 and r["fo"]["kapsam"]["edt_hesaplanan"] == 5
    assert r["edt"]["tutar_tl"] == 0.0 and r["edt"]["kapsam_saat"] == 5 and r["edt"]["kismi"] is True
    tum = _zincir(_df(olcum=[b * 1000.0 for b in BILDIRIM]), _fiyat(yon=None), _bil())
    assert tum["edt"]["tutar_tl"] is None and tum["fo"]["kapsam"]["yon_eksik_sifir_sapma"] == 6


def test_f24_fiyat_eksikligi_yonden_ayri_sayilir_ve_uc_kalemi_kismi_yapar():
    """Bir saatte PTF/SMF yok: o saat EDT, KÜPST ve pozisyon gelirinin hiçbirine girmez (fiyatsız saat 0 sayılmaz); üçü de 5/6 «kısmi»."""
    fiyatsiz = [2000.0, 2000.0, YOK, 2000.0, 2000.0, 2000.0]
    r = _zincir(_df(), _fiyat(ptf=fiyatsiz, smf=[2200.0, 2200.0, YOK, 2200.0, 2200.0, 2200.0]), _bil())
    assert IDX[2] not in r["pv"].index and r["fo"]["kapsam"]["fiyat_yok"] == 1 and r["fo"]["kapsam"]["yon_eksik"] == 0 and r["fo"]["kapsam"]["edt_gereken"] == 6
    assert r["edt"]["kapsam_saat"] == 5 and r["edt"]["kismi"] is True and r["edt"]["eksik_saat"]["fiyat_yok"] == 1 and r["edt"]["eksik_saat"]["yon_eksik"] == 0
    assert r["edt"]["tutar_tl"] == pytest.approx(5 * -1166.0, abs=0.01)
    assert r["kupst"]["kismi"] is True and r["kupst"]["kapsam_saat"] == 5 and r["kupst"]["tutar_tl"] == pytest.approx(-(KUPST_TAM - 24.20), abs=0.01)
    gelir = r["kalem"]("nakit", "satis_geliri")
    assert gelir["kismi"] is True and gelir["kapsam_saat"] == 5 and gelir["tutar_tl"] == pytest.approx(30000.0 - 3.5 * 2000.0, abs=0.01)
    assert r["nakit"]["kismi"] == ["satis_geliri", "dengesizlik", "kupst"] and r["nakit"]["nitelik"] == "senaryo"
    assert any("Nedene göre: 1 saatte fiyat yok." == n for n in r["edt"]["notlar"])


def test_f24_olcum_eksikligi_kismi_yapmaz_ayri_sayilir():
    r = _zincir(_df(olcum=[1000.0, 2000.0, YOK, 3000.0, 2000.0, 1000.0]), _fiyat(), _bil())
    assert r["edt"]["kapsam_saat"] == 5 and r["edt"]["gereken_saat"] == 5 and r["edt"]["kismi"] is False and r["edt"]["eksik_saat"]["olcum_yok"] == 1
    assert r["edt"]["tutar_tl"] == pytest.approx(5 * -1166.0, abs=0.01) and r["nakit"]["kismi"] == []
    assert any(n == "Nedene göre: 1 saatte ölçüm yok." for n in r["edt"]["notlar"])


def test_f24_f10_kesisimi_oneri_eksik_ve_yon_eksik_birlikte():
    """Öneri iki saatte yok (F-10) VE başka bir saatte yön yok (F-24): bildirimli altı saatin tümü hesaba girer; yalnız yönü eksik saat EDT dışında."""
    r = _zincir(_df(oneri=[YOK, YOK, 3500.0, 3500.0, 2500.0, 1500.0]), _fiyat(yon=["acik", "acik", "acik", None, "acik", "acik"]), _bil())
    assert len(r["pv"]) == 6 and r["edt"]["kapsam_saat"] == 5 and r["edt"]["gereken_saat"] == 6 and r["edt"]["kismi"] is True
    assert r["edt"]["tutar_tl"] == pytest.approx(5 * -1166.0, abs=0.01) and r["kupst"]["tutar_tl"] == pytest.approx(-KUPST_TAM, abs=0.01)
    assert r["edt"]["eksik_saat"] == {"olcum_yok": 0, "program_yok": 0, "olcum_ve_program_yok": 0, "fiyat_yok": 0, "yon_eksik": 1}


def test_f24_toplam_kismi_kalemle_kesin_sunulmaz_eski_cagri_uyumlu():
    a = fn.Bilesen("satis_geliri", "Gelir", tutar_tl=100.0, nitelik=fn.Nitelik.HESAPLANAN)
    b = fn.Bilesen("dengesizlik", "EDT", tutar_tl=-10.0, nitelik=fn.Nitelik.HESAPLANAN, kapsam_saat=5, gereken_saat=6, kismi=True)
    t = fn.toplam([a, b])
    assert t["tutar_tl"] == 90.0 and t["kismi"] == ["dengesizlik"] and t["nitelik"] == "senaryo" and t["eksik"] == []
    assert fn.toplam([a])["kismi"] == [] and fn.toplam([a])["nitelik"] == "hesaplanan"
    bilgi = fn.Bilesen("dengesizlik", "EDT", tutar_tl=-10.0, nitelik=fn.Nitelik.HESAPLANAN, kismi=True, toplanir=False)
    assert fn.toplam([a, bilgi])["kismi"] == [] and fn.toplam([a, bilgi])["nitelik"] == "hesaplanan", "toplama girmeyen kısmi kalem toplamı etkilemez"
    s = b.sozluk()
    assert s["kismi"] is True and s["gereken_saat"] == 6 and s["eksik_saat"] is None and a.sozluk()["kismi"] is False


def test_f24_eski_cagiran_kapsam_ozeti_olmadan_da_calisir():
    """uzlastirma_bilesenleri_saf'ı fiyat özetinde «kapsam» olmadan çağıran eski yol: kısmi/boş kuralı pv'den türetilir (fiyatı eksik saat bilinmez)."""
    seg = ds.segment_bilgisi(PJ); kat = ds.katsayilar(PJ)
    pv, fo, _, _ = _saf(_df(), _fiyat(yon=["acik", None, "acik", "acik", "acik", "acik"]), _bil())
    uz = fe.uzlastirma_bilesenleri_saf(DONEM, IDX, pv, fo, seg, kat, False, None, {})
    edt = next(b for b in uz["bilesenler"] if b["kod"] == "dengesizlik")
    assert "kapsam" not in fo and edt["kapsam_saat"] == 5 and edt["gereken_saat"] == 6 and edt["kismi"] is True
    assert not any(n.startswith("Nedene göre") for n in edt["notlar"])


def test_f24_portfoy_toplami_kismi_santrali_tasir():
    r = _zincir(_df(), _fiyat(yon=["acik", "acik", None, "acik", "acik", "acik"]), _bil())
    tam = _zincir(_df(), _fiyat(), _bil())
    ozet = lambda z: {"cikti": "1.2", "meta": {"cikti_surumu": "1.2"}, "mercekler": {"nakit": {"bilesenler": [b.sozluk() for b in z["mk"]["nakit"]["bilesenler"]]}}}   # noqa: E731
    b = pf._topla({"A GES": ozet(r), "B GES": ozet(tam)}, "dengesizlik", "Enerji dengesizlik tutarı", True)
    assert b.kismi is True and b.tutar_tl == pytest.approx(-5830.0 + EDT_TAM, abs=0.01) and any("A GES" in n and "kısmidir" in n for n in b.notlar)
    assert pf._topla({"B GES": ozet(tam)}, "dengesizlik", "Enerji dengesizlik tutarı", True).kismi is False
