"""YH-009 (kapsamlı ürün denetimi G7-B28, E22) — «Program seçenekleri» yarının 24 saatine indirildi. SAF: ağ ve veritabanı yok.

Sorun: Yarının riski sayfasındaki kart «Aynı 24 saat» diyordu, ama seçeneklerin (ortanca program, kural kantili, en düşük maliyetli kantil,
bildirilen program) tutarı bütün ufkun (3 gün) toplamından okunuyordu; en düşük maliyetli kantil de ufuk toplamına göre seçiliyordu; bildirilen
seçenek, bildirim olmayan günlerde ortanca programla dolduruluyordu.

Kural: seçenekler AYNI senaryo kümesinin yalnız ufkun İLK gününe (yarın) ait saatlerinden hesaplanır. Ortanca programın tutarı «Yarın beklenen
maliyet» ile aynı sayıdır. Yarın hesap dışıysa başka günün sayısı gösterilmez. Üç günlük toplam (`donem`) değişmez.
Ortam ve yardımcılar tests/test_t46_a_yarinin_riski.py'den (gerçek servis ve gerçek senaryo motoru; yalnız okuma uçları ikame)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from test_t46_a_yarinin_riski import (  # noqa: F401 — `ortam` fikstürdür
    KAPI_ACIK,
    SANTRAL,
    _tam_girdi,
    hesapla,
    izgara,
    kosu,
    ortam,
    ucgen_kw,
)

from pvquant.ext.platform import risk_motoru as rm
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_risk_service as fr


def _motor(g, p_mw, gun: int):
    """Servisten bağımsız: aynı girdilerle motorun kendi çağrıları (bütün ufuk)."""
    gi = np.repeat(np.arange(gun), 24)
    kat = ds.katsayilar(SANTRAL["params_json"]); seg = ds.segment_bilgisi(SANTRAL["params_json"])["segment"]
    fc = rm.fiyat_cercevesi(g, pd.Series(2500.0, index=g), dict(rm.VARSAYILAN_SPREAD), kat, seg, 0, False, smf=None)
    sen = rm.senaryo_uret(p_mw * 0.5, p_mw, p_mw * 1.5, gi, n=400, seed=0, ust_sinir=2.0)
    yon = rm.yon_senaryolari(fr._yon_tablosu(None, g), gi, 400, seed=1)
    return gi, kat, seg, fc, sen, yon


def _yarin(g, p_mw, sen, yon, kat, seg):
    """Yarının 24 saati için motorun bağımsız çerçevesi (fiyat çerçevesi yalnız o saatlerle yeniden kurulur)."""
    g1 = g[:24]; fc1 = rm.fiyat_cercevesi(g1, pd.Series(2500.0, index=g1), dict(rm.VARSAYILAN_SPREAD), kat, seg, 0, False, smf=None)
    return g1, fc1, p_mw[:24], sen[:, :24], yon[:, :24], np.zeros(24, dtype=int)


def test_ortanca_programin_tutari_yarin_beklenen_maliyete_esit(ortam):  # noqa: F811
    _tam_girdi(ortam); ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2)
    ks, g0 = r["kgup_senaryolari"], r["gunler"][0]
    assert ks["durum"] == "ok" and ks["kapsam"] == {"tarih": "2026-12-22", "saat": 24}
    assert ks["p50"]["beklenen_tl"] == g0["beklenen_tl"], "kabul kriteri: «Ortanca (P50) programı» = «Yarın beklenen maliyet»"
    assert ks["p50"]["edt_kayip_tl"] == g0["edt_kayip_tl"] and ks["p50"]["kupst_tl"] == g0["kupst_tl"]
    # seçenek kantilleri maliyet kantilidir (adlar çevrilmez); gün satırındaki kantil FEM işaretinde ters sıradadır — aynı üç sayı
    assert ks["p50"]["kantil_tl"] == {"p10": g0["kantil_tl"]["p90"], "p50": g0["kantil_tl"]["p50"], "p90": g0["kantil_tl"]["p10"]}
    assert ks["p50"]["beklenen_tl"] != r["donem"]["beklenen_tl"], "iki günlük toplam artık seçenek tutarı değil"
    assert r["donem"]["beklenen_tl"] == round(r["gunler"][0]["beklenen_tl"] + r["gunler"][1]["beklenen_tl"], 2), "dönem toplamı değişmedi"


def test_uc_gunluk_ufukta_da_yalniz_yarin(ortam):  # noqa: F811
    g = izgara(3); p = ucgen_kw(g) * np.repeat([1.0, 0.8, 1.3], 24)
    ortam["tahmin"] = kosu(g, p); ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=3)
    ks = r["kgup_senaryolari"]
    assert r["ufuk"]["gun"] == 3 and ks["kapsam"] == {"tarih": "2026-12-22", "saat": 24}
    assert ks["p50"]["beklenen_tl"] == r["gunler"][0]["beklenen_tl"] and ks["bildirilen"] is None
    assert abs(r["donem"]["beklenen_tl"]) > abs(ks["p50"]["beklenen_tl"]) * 2, "üç günün toplamı ayrı alanda duruyor"
    assert ortam["senaryo_cagri"] == 1 + 3, "seçenekler TL senaryo kümesinden (bir kez üretilir); kalan üç çağrı günlük enerji aralığıdır (YH-006)"


def test_kantiller_yarinin_maliyetine_gore_secilir_ve_motorla_ayni(ortam):  # noqa: F811
    g, p_mw = _tam_girdi(ortam); ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2); ks = r["kgup_senaryolari"]
    _gi, kat, seg, _fc, sen, yon = _motor(g, p_mw, 2)
    g1, fc1, q50, sen1, yon1, gi1 = _yarin(g, p_mw, sen, yon, kat, seg)
    q10, q90 = q50 * 0.5, q50 * 1.5
    r50 = rm.degerlendir(q50, sen1, yon1, fc1, gi1)
    # en düşük maliyetli kantil: yarının senaryo toplamını en küçükleyen τ (ufuk toplamını değil)
    ts, rts = rm.tau_senaryo(q10, q50, q90, sen1, yon1, fc1, gi1, 2.0)
    assert ks["tau_senaryo"]["tau"] == ts and ks["tau_senaryo"]["beklenen_tl"] == round(-rts["donem"]["ortalama"], 2)
    assert ks["tau_senaryo"]["kantil_tl"] == {k: round(-rts["donem"][k], 2) for k in ("p10", "p50", "p90")}
    assert rts["donem"]["ortalama"] <= r50["donem"]["ortalama"] + 1e-9
    # kural kantili: saat başına τ*, yalnız yarının saatleri
    kt = rm.kural_tau(fc1, kat, list(g1.tz_convert("Europe/Istanbul").date))
    rkt = rm.degerlendir(rm.kantil_programi(kt, q10, q50, q90, 2.0), sen1, yon1, fc1, gi1)
    assert ks["tau_kural"]["tau_ort"] == round(float(kt.mean()), 3) and ks["tau_kural"]["beklenen_tl"] == round(-rkt["donem"]["ortalama"], 2)
    # fark aynı günün iki sayısından
    assert ks["fark"]["p50_eksi_tau_senaryo_tl"] == round(r50["donem"]["ortalama"] - rts["donem"]["ortalama"], 2)
    assert ks["fark"]["p50_eksi_tau_kural_tl"] == round(r50["donem"]["ortalama"] - rkt["donem"]["ortalama"], 2)
    assert ks["fark"]["not"].endswith("kazanç vaadi değildir. Artı = kantil programı daha düşük maliyetli."), "korunan not"
    assert ks["p50"]["beklenen_tl"] == round(-r50["donem"]["ortalama"], 2), "dilim hesabı ile gün satırı aynı sayı"


def test_bildirilen_secenek_yalniz_yarinin_bildirimi(ortam):  # noqa: F811
    g, p_mw = _tam_girdi(ortam); ortam["kapi"] = dict(KAPI_ACIK)   # bildirim: 1. günün 24 saati, P50'nin 0,9 katı
    r = hesapla(gun=2); ks = r["kgup_senaryolari"]
    _gi, kat, seg, _fc, sen, yon = _motor(g, p_mw, 2)
    _g1, fc1, q50, sen1, yon1, gi1 = _yarin(g, p_mw, sen, yon, kat, seg)
    rbil = rm.degerlendir(q50 * 0.9, sen1, yon1, fc1, gi1)
    assert ks["bildirilen"]["saat"] == 24 and ks["bildirilen"]["beklenen_tl"] == round(-rbil["donem"]["ortalama"], 2)
    # bildirim yalnız 2. gündeyse yarının seçeneği olarak gösterilmez (eskiden öteki günler P50 ile doldurulup «bildirilen» diye sunuluyordu)
    ortam["bildirilen"] = pd.Series(p_mw[24:] * 0.9, index=g[24:])
    r2 = hesapla(gun=2)
    assert r2["kgup_senaryolari"]["durum"] == "ok" and r2["kgup_senaryolari"]["bildirilen"] is None
    assert r2["gunler"][1]["program_kaynak"] == "bildirilen" and r2["gunler"][0]["program_kaynak"] == "son_tahmin"


def test_yarin_hesap_disiysa_baska_gunun_secenegi_gosterilmez(ortam):  # noqa: F811
    g = izgara(2)
    t = kosu(g, ucgen_kw(g)); t.loc[12, "p90_kw"] = np.nan   # yarının öğle saatinde üst sınır eksik → yarın hesap dışı, ertesi gün hesapta
    ortam["tahmin"] = t; ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2); ks = r["kgup_senaryolari"]
    assert r["gunler"][0]["beklenen_tl"] is None and r["gunler"][1]["beklenen_tl"] is not None
    assert ks["durum"] == "hesaplanamadi" and "yarın" in ks["neden"].lower() and "p50" not in ks and "kapsam" not in ks
    assert r["saatlik"] == [] and r["donem"]["beklenen_tl"] == r["gunler"][1]["beklenen_tl"], "saatlik döküm ve dönem toplamı eski kuralla"


def test_yarin_kismi_kapsamliysa_saat_sayisi_soylenir(ortam):  # noqa: F811
    g = izgara(2)
    t = kosu(g, ucgen_kw(g)); t = t.drop(index=[0, 1]).reset_index(drop=True)   # yarının ilk iki saati için tahmin yok
    ortam["tahmin"] = t; ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2); ks = r["kgup_senaryolari"]
    assert r["gunler"][0]["kapsam"] == "kismi" and r["gunler"][0]["dagilim_saat"] == 22
    assert ks["durum"] == "ok" and ks["kapsam"] == {"tarih": "2026-12-22", "saat": 22}
    assert ks["p50"]["beklenen_tl"] == r["gunler"][0]["beklenen_tl"]


def test_surum_damgasi_ve_alan_adlari(ortam):  # noqa: F811
    assert fr.SURUM == "f2-risk-1.1", "çıktının anlamı değişti: seçenekler ufuk toplamı değil yarın"
    _tam_girdi(ortam); ortam["kapi"] = dict(KAPI_ACIK)
    r = hesapla(gun=2); ks = r["kgup_senaryolari"]
    assert r["surum"] == "f2-risk-1.1"
    assert set(ks) == {"durum", "kapsam", "p50", "tau_kural", "tau_senaryo", "bildirilen", "fark"}, "yalnız `kapsam` eklendi; alan silinmedi"
    assert set(ks["p50"]) == {"etiket", "beklenen_tl", "kantil_tl", "edt_kayip_tl", "kupst_tl"}
    assert set(ks["tau_kural"]) == {"etiket", "tau_ort", "beklenen_tl", "kantil_tl"} and set(ks["tau_senaryo"]) == {"etiket", "tau", "beklenen_tl", "kantil_tl"}
    assert set(ks["bildirilen"]) == {"etiket", "beklenen_tl", "kantil_tl", "saat"}
    assert set(ks["fark"]) == {"p50_eksi_tau_senaryo_tl", "p50_eksi_tau_kural_tl", "etiket", "not"}
