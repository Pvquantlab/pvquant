"""T4.6 A — Yarın için enerji ve finansal risk (A1–A5), SAF: gerçek servis ve gerçek senaryo motoru; yalnız okuma uçları ikame edilir.

A1 (T-09): saat başına en yeni koşu, yayımlanma kuralından (karne_kurali.geriye_bakisli) SONRA seçilir — gölge, geriye bakışlı etiket,
            eski backtest modeli, arşiv/sentetik meteo dışarıda; NULL/yayin/elle/gun_ici içeride. Bant ve künye aynı seçimden.
A2 (T-08): günlük bant_mwh = senaryolarda GÜN TOPLAMLARININ kantili (saatlik kantillerin toplamı değil).
            YH-006 (27.12.2026): aralık ufuktan bağımsız ortak işlevden gelir (`gunluk_aralik.gunluk_olasi_araliklar`: her gün kendi saatlerinden,
            400 senaryo, tohum 0) — Tahminler ve Paylaşım ile aynı sayı. TL tutarları yine bütün ufuk için BİR kez üretilen kümeden.
            Senaryo üreticisi çağrı sayısı = 1 (TL kümesi) + aralığı hesaplanan gün sayısı.
A3:        okuma hatası ham istisna/tuple hatası/sahte sıfır üretmez; geçerli sıfır ≠ eksik saat; ucu eksik dağılımdan bant ya da TL türetilmez;
            JSON içinde NaN/Infinity yok.
A4:        program kaynağı yalnız o günün saatlerinden; orta gün eksikse sonraki gün kaymaz; yerel gün sınırı; 23/25 saatlik gün.
A5:        kapı geçse de geçmese de enerji bandı aynı; kapı geçmezse TL yok; geçerse eksiksiz girdide TL motorun bağımsız hesabıyla aynı.
Zaman, santral ve hesap kimlikleri sabittir; ağ ve veritabanı yoktur.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import risk_motoru as rm
from pvquant.services import bagimsiz_dogrulama_service as bd
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_risk_service as fr
from pvquant.services import piyasa_service

TZ = "Europe/Istanbul"
BUGUN = date(2026, 12, 21)
SIMDI = datetime(2026, 12, 21, 10, 0, tzinfo=ZoneInfo(TZ))
TENANT = "00000000-0000-4000-8000-00000000a046"
SANTRAL = {"id": "00000000-0000-4000-8000-00000000b046", "name": "T46-A", "tz": TZ, "capacity_kwp": 2000.0, "params_json": {"segment": "lisansli_serbest"}}
KAPI_ACIK = {"gecti": True, "durum": "dogrulandi", "neden": None, "picp80": 80.0, "n_gun": 30, "pencere_gun": 45}
KAPI_KAPALI = {"gecti": False, "durum": "dogrulanmadi", "neden": "bant kapsaması kabul aralığında değil", "picp80": 55.0, "n_gun": 30, "pencere_gun": 45}


def izgara(gun: int = 1, bugun: date = BUGUN, tz: str = TZ) -> pd.DatetimeIndex:
    bas = pd.Timestamp(bugun, tz=tz) + pd.Timedelta(days=1)
    return pd.date_range(bas.tz_convert("UTC"), (pd.Timestamp(bugun + pd.Timedelta(days=1 + gun), tz=tz)).tz_convert("UTC"), freq="h", inclusive="left")


def kosu(idx, p50_kw, *, run_id="r1", saat_once=10, etiket="yayin", model="barhdadi_bennis", meteo="acik-nwp", p10_kw=None, p90_kw=None) -> pd.DataFrame:
    p50 = np.broadcast_to(np.asarray(p50_kw, dtype=float), (len(idx),)).copy()
    p10 = p50 * 0.5 if p10_kw is None else np.broadcast_to(np.asarray(p10_kw, dtype=float), (len(idx),)).copy()
    p90 = p50 * 1.5 if p90_kw is None else np.broadcast_to(np.asarray(p90_kw, dtype=float), (len(idx),)).copy()
    return pd.DataFrame({"ts_utc": idx, "run_id": run_id, "run_at": idx[0] - pd.Timedelta(hours=saat_once), "p50_kw": p50, "p10_kw": p10, "p90_kw": p90,
                         "model": model, "meteo_source": meteo, "etiket": etiket})


def ucgen_kw(idx, tz: str = TZ) -> np.ndarray:
    """03_Kontroller senaryosu: yerel saat h için max(0, 1 − |h − 12| / 5) MW."""
    h = idx.tz_convert(tz).hour.values
    return np.maximum(0.0, 1.0 - np.abs(h - 12) / 5.0) * 1000.0


@pytest.fixture()
def ortam(monkeypatch):
    """Okuma uçlarını ikame eder; `ayar` sözlüğü test içinde değiştirilir. Hesap (risk, risk_motoru, karne_kurali) gerçektir."""
    ayar = {"tahmin": pd.DataFrame(), "bildirilen": pd.Series(dtype=float), "fiyat": None, "kapi": dict(KAPI_KAPALI), "senaryo_cagri": 0}

    def tahmin_oku(_t, _p, _a, _b):
        if isinstance(ayar["tahmin"], Exception):
            raise ayar["tahmin"]
        return ayar["tahmin"], pd.DataFrame()

    def fiyatlar(idx, itibariyle=None):
        if isinstance(ayar["fiyat"], Exception):
            raise ayar["fiyat"]
        f = pd.DataFrame({"ptf": 2500.0, "smf": np.nan, "yon": None, "kaynak": "senaryo"}, index=idx)
        if ayar["fiyat"] is not None:
            f = ayar["fiyat"](f)
        return f

    def bildirilen(_t, _p, _pj=None, _gun=90):
        if isinstance(ayar["bildirilen"], Exception):
            raise ayar["bildirilen"]
        return ayar["bildirilen"]

    asil_senaryo = rm.senaryo_uret

    def senaryo_say(*a, **k):
        ayar["senaryo_cagri"] += 1
        return (ayar.get("senaryo") or asil_senaryo)(*a, **k)

    monkeypatch.setattr(bd, "tahmin_oku", tahmin_oku)
    monkeypatch.setattr(piyasa_service, "fiyatlar", fiyatlar)
    monkeypatch.setattr(ds, "bildirilen_serisi", bildirilen)
    monkeypatch.setattr(ds, "_ariza", lambda *_a, **_k: 0)
    monkeypatch.setattr(ds, "saatlik_pv", lambda *_a, **_k: None)
    monkeypatch.setattr(fr, "kapsama_kapisi", lambda *_a, **_k: dict(ayar["kapi"]))
    monkeypatch.setattr(rm, "senaryo_uret", senaryo_say)
    return ayar


def hesapla(gun: int = 1, santral: dict | None = None, bugun: date = BUGUN, simdi: datetime = SIMDI, **kw) -> dict:
    r = fr.risk(TENANT, santral or SANTRAL, gun_ileri=gun, bugun=bugun, simdi=simdi, **kw)
    json.dumps(r, allow_nan=False)   # A3: her yanıt katı JSON'a çevrilebilmeli (NaN/Infinity yok)
    return r


# ---------------------------------------------------------------- A1 · T-09 yayımlanma kuralı
def test_a1_golge_daha_yeni_olsa_da_secilmez_bant_ve_kunye_ayni_kosudan():
    g = izgara()
    t = pd.concat([kosu(g, 100.0, run_id="yayin-eski", saat_once=20), kosu(g, 900.0, run_id="golge-yeni", saat_once=2, etiket="golge")], ignore_index=True)
    once = t.copy(deep=True)
    bant, kunye = fr._son_kosu_bandi(t, g)
    assert kunye is not None and kunye["run_id"] == "yayin-eski"
    assert bant["p50_kw"].eq(100.0).all() and bant["p10_kw"].eq(50.0).all() and bant["p90_kw"].eq(150.0).all()
    pd.testing.assert_frame_equal(t, once)   # girdi (gölge arşivi dâhil) değişmez


@pytest.mark.parametrize("alan,deger", [("etiket", "golge"), ("etiket", "backtest"), ("etiket", "simulasyon"), ("etiket", "sentetik"), ("etiket", "demo"),
                                        ("etiket", "yeniden_kurma"), ("model", "backtest"), ("meteo", "open-meteo-arsiv"), ("meteo", "sentetik_tohum")])
def test_a1_uygun_olmayan_kosu_turleri_dislanir(alan, deger):
    g = izgara()
    t = pd.concat([kosu(g, 100.0, run_id="uygun", saat_once=20), kosu(g, 900.0, run_id="uygunsuz", saat_once=2, **{alan: deger})], ignore_index=True)
    bant, kunye = fr._son_kosu_bandi(t, g)
    assert kunye["run_id"] == "uygun" and bant["p50_kw"].eq(100.0).all(), (alan, deger)


@pytest.mark.parametrize("etiket", [None, "yayin", "elle", "gun_ici"])
def test_a1_uygun_etiketler_korunur_ve_en_yeni_kazanir(etiket):
    g = izgara()
    t = pd.concat([kosu(g, 100.0, run_id="eski", saat_once=20), kosu(g, 300.0, run_id="yeni", saat_once=2, etiket=etiket)], ignore_index=True)
    bant, kunye = fr._son_kosu_bandi(t, g)
    assert kunye["run_id"] == "yeni" and bant["p50_kw"].eq(300.0).all(), etiket


def test_a1_yalniz_golge_varsa_bos_kunye_ve_olculemeyen_bant(ortam):
    g = izgara()
    bant, kunye = fr._son_kosu_bandi(kosu(g, 500.0, etiket="golge"), g)
    assert kunye is None and bant.isna().all().all() and list(bant.index) == list(g)
    ortam["tahmin"] = kosu(g, 500.0, etiket="golge"); ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla()
    g0 = r["gunler"][0]
    assert r["kosu"] is None and r["bant_hata"] is None
    assert g0["bant_mwh"] == {"p10": None, "p50": None, "p90": None} and g0["bant_saat"] == 0 and g0["program_kaynak"] == "yok"
    assert g0["beklenen_tl"] is None and g0["kantil_tl"] is None and r["saatlik"] == [] and "donem" not in r
    assert any("yayımlanmış tahmin bandı yok" in n for n in r["notlar"])


def test_a1_kunye_bandi_olusturan_secimden_gelir():
    """En yeni UYGUN koşu künyedir; daha yeni uygunsuz koşu künyeye de banda da giremez (ikisi aynı seçimden)."""
    g = izgara()
    yeni_kismi = kosu(g[12:], 300.0, run_id="uygun-yeni", saat_once=1)
    t = pd.concat([kosu(g, 100.0, run_id="uygun-eski", saat_once=30), yeni_kismi,
                   kosu(g, 900.0, run_id="arsiv-en-yeni", saat_once=-0.5, meteo="open-meteo-arsiv")], ignore_index=True)
    bant, kunye = fr._son_kosu_bandi(t, g)
    assert kunye["run_id"] == "uygun-yeni"
    assert bant["p50_kw"].iloc[:12].eq(100.0).all() and bant["p50_kw"].iloc[12:].eq(300.0).all()


def test_a1_risk_ciktisi_golgeyi_ve_arsivi_gormez(ortam):
    g = izgara()
    p = ucgen_kw(g)
    ortam["tahmin"] = pd.concat([kosu(g, p, run_id="yayin", saat_once=20), kosu(g, p * 1.9, run_id="golge", saat_once=3, etiket="golge"),
                                 kosu(g, p * 1.7, run_id="arsiv", saat_once=2, meteo="open-meteo-arsiv")], ignore_index=True)
    yalniz = dict(hesapla()); kunye = yalniz["kosu"]
    ortam["tahmin"] = kosu(g, p, run_id="yayin", saat_once=20)
    temiz = hesapla()
    assert kunye["run_id"] == "yayin" and yalniz["gunler"] == temiz["gunler"]


# ---------------------------------------------------------------- A2 · T-08 günlük enerji bandı
def test_a2_elle_ornek_gunluk_toplamlarin_kantili(ortam):
    """Dört senaryo, iki saat: (0,4), (1,3), (3,1), (4,0) MWh → her günlük toplam 4 → P10 = P50 = P90 = 4.
    Saatlik kantilleri toplamak 0,6 / 4 / 7,4 verir (yanlış).
    YH-006: günlük aralık ortak işlevden, kW biriminde hesaplanır (ikame üretici kW döndürür: 4 MWh = 4.000 kWh)."""
    g = izgara()
    sabit = np.array([[0.0, 4.0], [1.0, 3.0], [3.0, 1.0], [4.0, 0.0]])
    ortam["senaryo"] = lambda *a, **k: sabit.copy() * 1000.0
    ortam["tahmin"] = kosu(g[10:12], 2000.0, p10_kw=300.0, p90_kw=3700.0)
    r = hesapla(n_senaryo=4)
    g0 = r["gunler"][0]
    assert g0["bant_mwh"] == {"p10": 4.0, "p50": 4.0, "p90": 4.0}
    yanlis = [float(np.quantile(sabit, q, axis=0).sum()) for q in (0.1, 0.5, 0.9)]
    assert yanlis == pytest.approx([0.6, 4.0, 7.4]) and g0["bant_mwh"]["p10"] != pytest.approx(yanlis[0])
    assert g0["saat"] == 24 and g0["bant_saat"] == 2 and g0["kapsam"] == "kismi"   # iki saatlik örnek: eksik kapsam görünür
    assert ortam["senaryo_cagri"] == 2   # YH-006: TL kümesi bir kez + günlük aralık (tek gün) bir kez


def test_a2_yirmi_dort_saatlik_senaryo_varsayilan_400_tohum_0_rho_05(ortam):
    assert fr.N_SENARYO == 400 and rm.VARSAYILAN_RHO == 0.5
    g = izgara()
    p_mw = ucgen_kw(g) / 1000.0
    ortam["tahmin"] = kosu(g, p_mw * 1000.0)
    r = hesapla()
    assert r["n_senaryo"] == 400 and r["seed"] == 0 and ortam["senaryo_cagri"] == 2   # YH-006: TL kümesi + günlük aralık (tek gün)
    sen = rm.senaryo_uret(p_mw * 0.5, p_mw, p_mw * 1.5, np.zeros(24, dtype=int), n=400, seed=0, ust_sinir=2.0)   # bağımsız: aynı üretici, ayrı NumPy toplamı
    beklenen = np.quantile(sen.sum(axis=1), [0.1, 0.5, 0.9])
    bulunan = [r["gunler"][0]["bant_mwh"][k] for k in ("p10", "p50", "p90")]
    np.testing.assert_allclose(bulunan, beklenen, rtol=0, atol=1e-9)
    np.testing.assert_allclose(bulunan, [2.81525427, 4.95641858, 6.80731198], rtol=0, atol=1e-6)   # 05_Kanit/OKU.md hedefi
    saatlik_toplam = [float(p_mw.sum() * k) for k in (0.5, 1.0, 1.5)]   # eski (yanlış) yöntem: 2,5 / 5 / 7,5
    assert saatlik_toplam == pytest.approx([2.5, 5.0, 7.5]) and bulunan[0] > saatlik_toplam[0] and bulunan[2] < saatlik_toplam[2]
    assert r["gunler"][0]["nokta_mwh"] == pytest.approx(5.0) and r["gunler"][0]["kapsam"] == "tam"   # program (nokta) ayrı alanda


def test_a2_cok_gunlu_ufukta_her_gun_kendi_saatlerinden(ortam):
    g = izgara(3)
    p_mw = ucgen_kw(g) / 1000.0 * np.repeat([1.0, 0.5, 1.5], 24)
    ortam["tahmin"] = kosu(g, p_mw * 1000.0)
    r = hesapla(gun=3)
    assert ortam["senaryo_cagri"] == 1 + 3   # YH-006: TL kümesi bütün ufuk için bir kez; günlük aralık her gün kendi saatlerinden (ortak işlev)
    for i, gun in enumerate(r["gunler"]):
        s = slice(i * 24, (i + 1) * 24)   # bağımsız: o günün saatleriyle motorun kendi çağrısı (ufuktan bağımsız; tek günlük ufukla aynı sayı)
        sen = rm.senaryo_uret(p_mw[s] * 0.5, p_mw[s], p_mw[s] * 1.5, np.zeros(24, dtype=int), n=400, seed=0, ust_sinir=2.0)
        np.testing.assert_allclose([gun["bant_mwh"][k] for k in ("p10", "p50", "p90")], np.quantile(sen.sum(axis=1), [0.1, 0.5, 0.9]), atol=1e-9)
        assert gun["bant_mwh"]["p10"] <= gun["bant_mwh"]["p50"] <= gun["bant_mwh"]["p90"]


# ---------------------------------------------------------------- A3 · erişilemeyen hesap, sıfır / eksik, eksik uç, JSON
def test_a3_tahmin_okunamazsa_ham_istisna_ve_sahte_sifir_yok(ortam):
    ortam["tahmin"] = RuntimeError("gizli-baglanti-ayrintisi")
    r = hesapla(gun=2)
    assert r["bant_hata"] == "RuntimeError" and "gizli-baglanti-ayrintisi" not in json.dumps(r, ensure_ascii=False)
    assert r["kosu"] is None and r["saatlik"] == [] and r["kgup_senaryolari"] is None
    for g in r["gunler"]:
        assert g["bant_mwh"] == {"p10": None, "p50": None, "p90": None} and g["nokta_mwh"] is None and g["beklenen_tl"] is None and g["kapsam"] == "yok"


def test_a3_fiyat_okunamazsa_enerji_bandi_doner_tl_donmez(ortam):
    g = izgara()
    ortam["tahmin"] = kosu(g, ucgen_kw(g)); ortam["kapi"] = dict(KAPI_ACIK)
    referans = hesapla()["gunler"][0]["bant_mwh"]
    ortam["fiyat"] = ConnectionError("gizli-fiyat-ayrintisi")
    r = hesapla()
    assert r["fiyat_hata"] == "ConnectionError" and "gizli-fiyat-ayrintisi" not in json.dumps(r, ensure_ascii=False)
    assert r["gunler"][0]["bant_mwh"] == referans and r["gunler"][0]["beklenen_tl"] is None and r["gunler"][0]["kantil_tl"] is None
    assert r["kgup_senaryolari"]["durum"] == "hesaplanamadi" and "donem" not in r and r["saatlik"] == []


def test_a3_gecerli_sifir_ile_eksik_saat_ayrilir(ortam):
    g = izgara(2)
    ortam["tahmin"] = kosu(g[:24], 0.0)   # 1. gün: tümü sıfır (geçerli); 2. gün: hiç tahmin yok (eksik)
    r = hesapla(gun=2)
    a, b = r["gunler"]
    assert a["bant_mwh"] == {"p10": 0.0, "p50": 0.0, "p90": 0.0} and a["nokta_mwh"] == 0.0 and a["bant_saat"] == 24 and a["kapsam"] == "tam"
    assert b["bant_mwh"] == {"p10": None, "p50": None, "p90": None} and b["nokta_mwh"] is None and b["bant_saat"] == 0 and b["kapsam"] == "yok"


@pytest.mark.parametrize("eksik", ["p10_kw", "p90_kw"])
def test_a3_p50_varken_uc_eksikse_bant_ve_tl_turetilmez_nokta_korunur(ortam, eksik):
    g = izgara()
    t = kosu(g, ucgen_kw(g)); t[eksik] = np.nan
    ortam["tahmin"] = t; ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla()
    g0 = r["gunler"][0]
    assert g0["bant_mwh"]["p10"] is None and g0["bant_mwh"]["p90"] is None            # sahte 0,0 yok
    assert g0["bant_mwh"]["p50"] == pytest.approx(5.0) and g0["nokta_mwh"] == pytest.approx(5.0) and g0["bant_kaynak"] == "nokta"
    assert g0["kapsam"] == "sinir_eksik" and g0["bant_saat"] == 24 and g0["dagilim_saat"] == 0
    assert g0["beklenen_tl"] is None and g0["kantil_tl"] is None and r["saatlik"] == [] and "donem" not in r
    assert r["kgup_senaryolari"] is None or r["kgup_senaryolari"]["durum"] != "ok"
    assert any("P10/P90" in n for n in r["notlar"])


def test_a3_tek_saatte_uc_eksikse_o_gun_hesap_disi_diger_gun_hesaplanir(ortam):
    g = izgara(2)
    t = kosu(g, ucgen_kw(g)); t.loc[12, "p90_kw"] = np.nan   # 1. günün öğle saati
    ortam["tahmin"] = t; ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2)
    a, b = r["gunler"]
    assert a["kapsam"] == "sinir_eksik" and a["dagilim_saat"] == 23 and a["bant_mwh"]["p10"] is None and a["beklenen_tl"] is None and a["kantil_tl"] is None
    assert b["kapsam"] == "tam" and b["bant_mwh"]["p10"] is not None and b["beklenen_tl"] is not None and b["kantil_tl"]["p10"] is not None
    assert r["kapsam"]["hesap_gun"] == 1 and r["kapsam"]["hesap_saat"] == 24 and r["kapsam"]["durum"] == "kismi"
    assert r["saatlik"] == []   # saatlik döküm yalnız yarına aittir; yarın hesap dışıysa başka günün saatleri gösterilmez
    assert r["donem"]["beklenen_tl"] == b["beklenen_tl"]   # dönem yalnız hesaba giren günü toplar; kapsam alanı bunu söyler


def test_a3_sonsuz_ve_nan_degerler_json_a_sizmaz(ortam):
    g = izgara(2)
    t = kosu(g, ucgen_kw(g))
    t.loc[5, "p50_kw"] = np.inf; t.loc[6, "p10_kw"] = -np.inf; t.loc[30, "p90_kw"] = np.nan
    ortam["tahmin"] = t; ortam["kapi"] = dict(KAPI_ACIK)
    ortam["bildirilen"] = pd.Series([np.inf, np.nan, 1.0], index=g[:3])
    metin = json.dumps(hesapla(gun=2), allow_nan=False)
    assert "NaN" not in metin and "Infinity" not in metin


def test_a3_fiyati_eksik_saat_varsa_tl_turetilmez(ortam):
    g = izgara()
    ortam["tahmin"] = kosu(g, ucgen_kw(g)); ortam["kapi"] = dict(KAPI_ACIK)

    def ptf_delik(f):
        f.loc[f.index[12], "ptf"] = np.nan
        return f
    ortam["fiyat"] = ptf_delik
    r = hesapla()
    assert r["gunler"][0]["bant_mwh"]["p50"] is not None and r["gunler"][0]["beklenen_tl"] is None
    assert r["kgup_senaryolari"]["durum"] == "hesaplanamadi" and "fiyat" in r["kgup_senaryolari"]["neden"]


# ---------------------------------------------------------------- A4 · kaynak etiketi, gün sınırı, eksik orta gün, 23/25 saat
def test_a4_program_kaynagi_yalniz_o_gunun_saatlerinden(ortam):
    g = izgara(4)
    bant = kosu(g[:72], 400.0)                                         # 4. günde tahmin de yok
    ortam["tahmin"] = bant
    ortam["bildirilen"] = pd.concat([pd.Series(0.0, index=g[:24]),    # 1. gün: tam bildirim, tümü sıfır (geçerli)
                                     pd.Series(0.25, index=g[24:30])])  # 2. gün: 6 saat bildirim
    r = hesapla(gun=4)
    a, b, c, d = r["gunler"]
    assert (a["program_kaynak"], a["program_mwh"], a["bildirilen_saat"]) == ("bildirilen", 0.0, 24)
    assert (b["program_kaynak"], b["bildirilen_saat"]) == ("karisik", 6) and b["program_mwh"] == pytest.approx(1.5)
    assert (c["program_kaynak"], c["program_mwh"], c["bildirilen_saat"]) == ("son_tahmin", None, 0)
    assert (d["program_kaynak"], d["program_mwh"], d["bant_saat"]) == ("yok", None, 0)


def test_a4_tek_gunluk_ufukta_tam_bildirim(ortam):
    g = izgara()
    ortam["tahmin"] = kosu(g, 400.0); ortam["bildirilen"] = pd.Series(0.3, index=g)
    g0 = hesapla()["gunler"][0]
    assert g0["program_kaynak"] == "bildirilen" and g0["program_mwh"] == pytest.approx(7.2)


def test_a4_orta_gun_tumuyle_eksikse_sonraki_gun_kaymaz(ortam):
    g = izgara(3)
    ortam["tahmin"] = pd.concat([kosu(g[:24], 100.0, run_id="g1"), kosu(g[48:], 300.0, run_id="g3", saat_once=5)], ignore_index=True)
    ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=3)
    a, b, c = r["gunler"]
    assert [x["tarih"] for x in (a, b, c)] == ["2026-12-22", "2026-12-23", "2026-12-24"]
    assert b["bant_mwh"] == {"p10": None, "p50": None, "p90": None} and b["beklenen_tl"] is None and b["kantil_tl"] is None and b["kapsam"] == "yok"
    assert a["nokta_mwh"] == pytest.approx(2.4) and c["nokta_mwh"] == pytest.approx(7.2)
    assert c["bant_mwh"]["p50"] > a["bant_mwh"]["p50"] * 2 and c["beklenen_tl"] is not None and a["beklenen_tl"] is not None
    assert abs(c["beklenen_tl"]) > abs(a["beklenen_tl"])   # büyük günün maliyeti 3. günün satırında (2. güne kaymadı)
    assert {s["zaman"][:10] for s in r["saatlik"]} == {"2026-12-22"} and len(r["saatlik"]) == 24


def test_a4_ilk_gun_eksikse_saatlik_dokum_baska_gunden_doldurulmaz(ortam):
    g = izgara(2)
    ortam["tahmin"] = kosu(g[24:], 300.0); ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2)
    assert r["gunler"][0]["kapsam"] == "yok" and r["gunler"][1]["beklenen_tl"] is not None
    assert r["saatlik"] == []


def test_a4_yerel_gun_siniri_istanbul(ortam):
    g = izgara(2)
    assert g[0] == pd.Timestamp("2026-12-21T21:00:00Z") and g[24] == pd.Timestamp("2026-12-22T21:00:00Z")
    kw = np.zeros(48); kw[23] = 1000.0; kw[24] = 1500.0     # 22 Aralık 23:00 ve 23 Aralık 00:00 (İstanbul)
    ortam["tahmin"] = kosu(g, kw, p10_kw=kw, p90_kw=kw)
    a, b = hesapla(gun=2)["gunler"]
    assert (a["tarih"], a["nokta_mwh"]) == ("2026-12-22", pytest.approx(1.0)) and (b["tarih"], b["nokta_mwh"]) == ("2026-12-23", pytest.approx(1.5))
    assert a["bant_mwh"]["p50"] == pytest.approx(1.0, abs=1e-9) and b["bant_mwh"]["p50"] == pytest.approx(1.5, abs=1e-9)


@pytest.mark.parametrize("bugun,saat", [(date(2027, 3, 27), 23), (date(2027, 10, 30), 25)])
def test_a4_yirmi_uc_ve_yirmi_bes_saatlik_gunler(ortam, bugun, saat):
    tz = "Europe/Berlin"
    santral = {**SANTRAL, "tz": tz}
    g = izgara(2, bugun=bugun, tz=tz)
    assert len(g) == saat + 24
    ortam["tahmin"] = kosu(g, 500.0); ortam["bildirilen"] = pd.Series(0.5, index=g[:saat]); ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2, santral=santral, bugun=bugun, simdi=datetime(bugun.year, bugun.month, bugun.day, 10, 0, tzinfo=ZoneInfo(tz)))
    a, b = r["gunler"]
    assert (a["saat"], a["bant_saat"], a["kapsam"], a["program_kaynak"]) == (saat, saat, "tam", "bildirilen")
    assert a["nokta_mwh"] == pytest.approx(0.5 * saat) and a["program_mwh"] == pytest.approx(0.5 * saat)
    assert (b["saat"], b["program_kaynak"]) == (24, "son_tahmin") and len(r["saatlik"]) == saat


# ---------------------------------------------------------------- A5 · kalibrasyon kapısı ve TL
def _tam_girdi(ortam):
    g = izgara(2)
    p = ucgen_kw(g) * np.repeat([1.0, 0.8], 24)
    ortam["tahmin"] = kosu(g, p)
    ortam["bildirilen"] = pd.Series(p[:24] / 1000.0 * 0.9, index=g[:24])
    return g, p / 1000.0


def test_a5_kapi_gecse_de_gecmese_de_enerji_bandi_ayni_kapali_kapida_tl_yok(ortam):
    _tam_girdi(ortam)
    ortam["kapi"] = dict(KAPI_KAPALI); kapali = hesapla(gun=2)
    ortam["kapi"] = dict(KAPI_ACIK); acik = hesapla(gun=2)
    for k, a in zip(kapali["gunler"], acik["gunler"], strict=True):
        for alan in ("tarih", "bant_mwh", "nokta_mwh", "program_mwh", "program_kaynak", "saat", "bant_saat", "kapsam"):
            assert k[alan] == a[alan], alan
        assert k["beklenen_tl"] is None and k["kantil_tl"] is None and k["edt_kayip_tl"] is None and k["kupst_tl"] is None
        assert a["beklenen_tl"] is not None and set(a["kantil_tl"]) == {"p10", "p50", "p90"}
    assert kapali["kalibre"] is False and kapali["kgup_senaryolari"]["durum"] == "kalibre_degil" and "donem" not in kapali and kapali["saatlik"] == []
    assert acik["kalibre"] is True and acik["kgup_senaryolari"]["durum"] == "ok" and acik["donem"]["beklenen_tl"] is not None


def test_a5_kapi_acikken_eksiksiz_girdide_tl_motorun_bagimsiz_hesabiyla_ayni(ortam):
    g, p_mw = _tam_girdi(ortam)
    ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2)
    gi = np.repeat([0, 1], 24)
    kat = ds.katsayilar(SANTRAL["params_json"]); seg = ds.segment_bilgisi(SANTRAL["params_json"])["segment"]
    ptf = pd.Series(2500.0, index=g)
    fc = rm.fiyat_cercevesi(g, ptf, dict(rm.VARSAYILAN_SPREAD), kat, seg, 0, False, smf=None)
    sen = rm.senaryo_uret(p_mw * 0.5, p_mw, p_mw * 1.5, gi, n=400, seed=0, ust_sinir=2.0)
    yon = rm.yon_senaryolari(fr._yon_tablosu(None, g), gi, 400, seed=1)
    ref = rm.degerlendir(p_mw, sen, yon, fc, gi)
    for i, gun in enumerate(r["gunler"]):
        assert gun["beklenen_tl"] == round(-ref["gunler"][i]["ortalama"], 2)
        assert gun["kantil_tl"] == {"p10": round(-ref["gunler"][i]["p90"], 2), "p50": round(-ref["gunler"][i]["p50"], 2), "p90": round(-ref["gunler"][i]["p10"], 2)}
        assert gun["edt_kayip_tl"] == round(-ref["gunler"][i]["edt_kayip_tl"], 2) and gun["kupst_tl"] == round(-ref["gunler"][i]["kupst_tl"], 2)
        assert gun["beklenen_tl"] <= 0   # FEM işareti: maliyet eksi
    assert r["donem"]["beklenen_tl"] == round(-ref["donem"]["ortalama"], 2)
    assert len(r["saatlik"]) == 24 and r["saatlik"][12]["program_mwh"] == round(float(p_mw[12]), 3)
    assert r["kgup_senaryolari"]["bildirilen"]["saat"] == 24 and r["kapsam"] == {"saat": 48, "bant_saat": 48, "dagilim_saat": 48, "hesap_saat": 48, "hesap_gun": 2, "durum": "tam"}
    # birimler: MWh alanları MW·saat toplamı, TL alanları iki ondalık
    assert r["gunler"][0]["nokta_mwh"] == pytest.approx(5.0) and r["gunler"][0]["program_mwh"] == pytest.approx(4.5)
