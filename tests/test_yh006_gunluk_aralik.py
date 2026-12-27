"""YH-006 (kapsamlı ürün denetimi G2-B28, V2-Y01; E08, E22) — günlük olası aralık TEK hesap yolundan. SAF: ağ ve veritabanı yok.

Sorun: aynı gün için üç yüzey üç ayrı sayı veriyordu. Tahminler (web) ve Paylaşım saatlik P10 / P90'ları topluyordu (214,6–977,5 MWh);
Yarının riski senaryo gün toplamının kantilini alıyordu (269,3–802,3 MWh) — üstelik bütün ufuk için tek seferde çekilen kümeden, yani aynı
günün aralığı ufkun kaç gün olduğuna göre değişiyordu.

Kural: `services.gunluk_aralik.gunluk_olasi_araliklar` (ürün zinciri modülü) — her gün kendi saatlerinden, sabit tohumla. Tahmin ucu (`gun_kapsami[].aralik_*`),
Paylaşım (`gunler[].aralik_*`) ve Yarının riski (`gunler[].bant_mwh`) bu işlevi kullanır. Maliyet senaryoları ve TL tutarları değişmez.
Ortam ve yardımcılar tests/test_t46_a_yarinin_riski.py'den."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from test_t46_a_yarinin_riski import (  # noqa: F401 — `ortam` fikstürdür
    KAPI_ACIK,
    SANTRAL,
    TENANT,
    TZ,
    hesapla,
    izgara,
    kosu,
    ortam,
    ucgen_kw,
)

from pvquant.ext.platform import risk_motoru as rm
from pvquant.services import finansal_risk_service as fr
from pvquant.services import gunluk_aralik as bz
from pvquant.services import portfoy_service

KAP = float(SANTRAL["capacity_kwp"])   # 2000 kWp
GUNLER = [date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)]


def _cerceve(gun: int = 3, carpan=(1.0, 0.8, 1.3)):
    """`gun` günlük koşu çerçevesi (kW; P10 = 0,5·P50, P90 = 1,5·P50): tahmin ucu, paylaşım ve riskin okuduğu aynı satırlar."""
    g = izgara(gun); p = ucgen_kw(g) * np.repeat(list(carpan)[:gun], 24)
    t = kosu(g, p)
    return g, p, t, t.set_index("ts_utc")[["p50_kw", "p10_kw", "p90_kw"]]


def test_ortak_islev_gun_kendi_saatlerinden_ve_ufuktan_bagimsiz():
    _g, p, _t, df = _cerceve(3)
    uc = bz.gunluk_olasi_araliklar(df, TZ, KAP)
    assert list(uc) == GUNLER and all(v["saat"] == 24 for v in uc.values())
    for i, gun in enumerate(GUNLER):   # her gün, yalnız o günün saatleriyle yapılan çağrıyla AYNI sayı
        s = slice(i * 24, (i + 1) * 24)
        tek = bz.gunluk_enerji_araligi(p[s] * 0.5, p[s], p[s] * 1.5, tavan_kw=KAP)
        assert (uc[gun]["p10_kwh"], uc[gun]["p50_kwh"], uc[gun]["p90_kwh"]) == (tek["p10_kwh"], tek["p50_kwh"], tek["p90_kwh"])
        assert tek["yontem"] == "senaryo_toplami" and tek["n_senaryo"] == 400
        sen = rm.senaryo_uret(p[s] * 0.5, p[s], p[s] * 1.5, np.zeros(24, dtype=int), n=400, seed=0, ust_sinir=KAP)   # bağımsız: motorun kendi çağrısı
        np.testing.assert_allclose([uc[gun]["p10_kwh"], uc[gun]["p90_kwh"]], np.quantile(sen.sum(axis=1), [0.1, 0.9]), rtol=0, atol=1e-9)
    # ufuktan bağımsız: tek günlük, üç günlük ve satır sırası karışık çerçevede yarının aralığı aynı
    assert bz.gunluk_olasi_araliklar(df.iloc[:24], TZ, KAP)[GUNLER[0]] == uc[GUNLER[0]]
    assert bz.gunluk_olasi_araliklar(df.iloc[::-1], TZ, KAP) == uc, "satır sırası sonucu değiştirmez"
    # saatlik kantillerin toplamı günlük aralık DEĞİLDİR (eski Tahminler / Paylaşım yöntemi aralığı şişiriyordu)
    saatlik = (float(p[:24].sum() * 0.5), float(p[:24].sum() * 1.5))
    assert uc[GUNLER[0]]["p10_kwh"] > saatlik[0] and uc[GUNLER[0]]["p90_kwh"] < saatlik[1]
    assert uc[GUNLER[0]]["p10_kwh"] <= uc[GUNLER[0]]["p50_kwh"] <= uc[GUNLER[0]]["p90_kwh"]


def test_ucu_eksik_gunde_aralik_yok_p50siz_saat_gune_katilmaz():
    _g, _p, _t, df = _cerceve(3)
    eksik = df.copy(); eksik.iloc[12, eksik.columns.get_loc("p90_kw")] = np.nan      # yarının öğle saatinde üst sınır yok
    a = bz.gunluk_olasi_araliklar(eksik, TZ, KAP)
    assert GUNLER[0] not in a and GUNLER[1] in a, "bir saatte uç eksikse o gün için aralık verilmez (eksik uç 0 sayılmaz)"
    kismi = df.drop(index=df.index[[0, 1]])                                           # yarının ilk iki saati koşuda yok
    k = bz.gunluk_olasi_araliklar(kismi, TZ, KAP)[GUNLER[0]]
    assert k["saat"] == 22
    p50_yok = df.copy(); p50_yok.iloc[3, :] = np.nan                                  # bir saatin hiçbir kantili yok → o saat güne katılmaz
    assert bz.gunluk_olasi_araliklar(p50_yok, TZ, KAP)[GUNLER[0]]["saat"] == 23
    assert bz.gunluk_olasi_araliklar(None, TZ, KAP) == {} and bz.gunluk_olasi_araliklar(df.iloc[:0], TZ, KAP) == {}
    assert bz.gunluk_olasi_araliklar(df[["p10_kw", "p90_kw"]], TZ, KAP) == {}
    # tavan: kurulu güç senaryo değerini sınırlar; tavan verilmezse üst uç daha yüksek çıkabilir, asla daha düşük çıkmaz
    assert bz.gunluk_olasi_araliklar(df, TZ, None)[GUNLER[2]]["p90_kwh"] >= bz.gunluk_olasi_araliklar(df, TZ, KAP)[GUNLER[2]]["p90_kwh"]


def test_tahminler_yarinin_riski_ve_paylasim_ayni_gun_icin_ayni_aralik(ortam, monkeypatch):  # noqa: F811
    """Kabul kriteri: aynı koşu ve aynı gün için üç yüzey aynı günlük aralığı verir."""
    _g, _p, t, df = _cerceve(3)
    ortak = bz.gunluk_olasi_araliklar(df, TZ, KAP)

    # 1) Tahminler: tahmin ucunun gün kapsamı listesi
    from apps.api import main as api
    from pvquant.services import plant_service
    monkeypatch.setattr(plant_service, "getir", lambda _t, _p: {"tz": TZ, "lat": 37.72, "lon": 33.55, "capacity_kwp": KAP})
    tahminler = {k["gun"]: k for k in api._forecast_gun_kapsami(TENANT, SANTRAL["id"], df, df)}

    # 2) Yarının riski
    ortam["tahmin"] = t; ortam["kapi"] = dict(KAPI_ACIK)
    risk = {g["tarih"]: g for g in hesapla(gun=3)["gunler"]}

    # 3) Paylaşım (karşı kuruluşa giden özet)
    from pvquant.services import forecast_service, paylasim_service
    monkeypatch.setattr(paylasim_service, "_gecerli_paylasim", lambda *_a, **_k: {"kaynak_tenant": TENANT, "plant_id": SANTRAL["id"], "takma_ad": None, "santral": "T46-A",
                                                                                 "tz": TZ, "capacity_kwp": KAP, "santral_lat": 37.72, "santral_lon": 33.55})
    monkeypatch.setattr(forecast_service, "son_kosu", lambda _t, _p: df)
    paylasim = {g["gun"]: g for g in paylasim_service.paylasilan_tahmin("hedef", "p1")["gunler"]}

    for gun in GUNLER:
        iso = gun.isoformat(); o = ortak[gun]
        assert (tahminler[iso]["aralik_p10_kwh"], tahminler[iso]["aralik_p90_kwh"]) == (o["p10_kwh"], o["p90_kwh"]), "Tahminler"
        assert (paylasim[iso]["aralik_p10_kwh"], paylasim[iso]["aralik_p90_kwh"]) == (o["p10_kwh"], o["p90_kwh"]), "Paylaşım"
        assert (risk[iso]["bant_mwh"]["p10"], risk[iso]["bant_mwh"]["p90"]) == (o["p10_kwh"] / 1000.0, o["p90_kwh"] / 1000.0), "Yarının riski"
        assert risk[iso]["bant_kaynak"] == "senaryo" and risk[iso]["bant_mwh"]["p50"] == o["p50_kwh"] / 1000.0
        # ekran MWh gösterir: aynı sayı (kWh / 1000), yuvarlama farkı yok
        assert tahminler[iso]["aralik_p10_kwh"] / 1000.0 == risk[iso]["bant_mwh"]["p10"] == paylasim[iso]["aralik_p10_kwh"] / 1000.0
        assert tahminler[iso]["p50_kwh"] == paylasim[iso]["p50_kwh"], "P50 toplamı eskisi gibi iki yüzeyde aynı"
        # geriye dönük uyumluluk: paylaşımın eski alanları (saatlik kantil toplamı) yerinde ve yeni aralıktan geniş
        assert paylasim[iso]["p10_kwh"] < paylasim[iso]["aralik_p10_kwh"] and paylasim[iso]["p90_kwh"] > paylasim[iso]["aralik_p90_kwh"]
    assert set(paylasim[GUNLER[0].isoformat()]) == {"gun", "p50_kwh", "p10_kwh", "p90_kwh", "aralik_p10_kwh", "aralik_p90_kwh", "kismi"}


def test_yarinin_riski_araligi_ufka_bagli_degil_tl_tutarlari_ayni_kumeden(ortam):  # noqa: F811
    g, p, t, _df = _cerceve(3)
    ortam["tahmin"] = t; ortam["kapi"] = dict(KAPI_ACIK)
    bir, uc = hesapla(gun=1), hesapla(gun=3)
    assert bir["gunler"][0]["bant_mwh"] == uc["gunler"][0]["bant_mwh"], "yarının aralığı 1 günlük ve 3 günlük ufukta aynı (eskiden farklıydı)"
    # TL tutarları değişmedi: bütün ufuk için tek seferde çekilen senaryo kümesinden, motorun bağımsız hesabıyla aynı
    from pvquant.services import dengesizlik_service as ds
    p_mw = p / 1000.0; gi = np.repeat([0, 1, 2], 24)
    kat = ds.katsayilar(SANTRAL["params_json"]); seg = ds.segment_bilgisi(SANTRAL["params_json"])["segment"]
    fc = rm.fiyat_cercevesi(g, pd.Series(2500.0, index=g), dict(rm.VARSAYILAN_SPREAD), kat, seg, 0, False, smf=None)
    sen = rm.senaryo_uret(p_mw * 0.5, p_mw, p_mw * 1.5, gi, n=400, seed=0, ust_sinir=KAP / 1000.0)
    yon = rm.yon_senaryolari(fr._yon_tablosu(None, g), gi, 400, seed=1)
    ref = rm.degerlendir(p_mw, sen, yon, fc, gi)
    for i, gun in enumerate(uc["gunler"]):
        assert gun["beklenen_tl"] == round(-ref["gunler"][i]["ortalama"], 2)
        assert gun["kantil_tl"] == {"p10": round(-ref["gunler"][i]["p90"], 2), "p50": round(-ref["gunler"][i]["p50"], 2), "p90": round(-ref["gunler"][i]["p10"], 2)}
    assert uc["donem"]["beklenen_tl"] == round(-ref["donem"]["ortalama"], 2)
    # Enerji aralığı artık TL kümesinin gün dilimi değil: yöntem ve dağılım aynı, rastgele çekiliş farklı. 400 senaryoda alt ucun (P10)
    # örnekleme oynaklığı yaklaşık %5, üst ucun (P90) %2'dir (40 tohumla ölçüldü); bu örnekte fark alt uçta %0,2 / %7,2 / %11,2.
    # Sınır 4 standart sapma: iki sayı aynı dağılımın iki örneklemidir, başka bir yöntem değil.
    for q, sinir in ((0.1, 0.20), (0.9, 0.08)):
        eski = [float(np.quantile(sen[:, gi == i].sum(axis=1), q)) for i in range(3)]
        yeni = [x["bant_mwh"]["p10" if q == 0.1 else "p90"] for x in uc["gunler"]]
        assert all(abs(a - b) / b < sinir for a, b in zip(yeni, eski, strict=True)), (q, yeni, eski)
    assert uc["gunler"][0]["bant_mwh"] != {k: float(np.quantile(sen[:, gi == 0].sum(axis=1), v)) for k, v in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))}, \
        "çok günlü ufukta aralık TL kümesinin gün diliminden okunmuyor"


def test_gunluk_toplamlar_varsayilan_cagrida_alan_eklemez_dis_sozlesme_degismez():
    """Dış bildirim (webhook) ve portföy özeti `gunluk_toplamlar`ı varsayılan çağırır: yeni alanlar o yanıtlara sızmaz."""
    _g, _p, _t, df = _cerceve(2)
    eski = portfoy_service.gunluk_toplamlar(df, TZ, lat=37.72, lon=33.55)
    assert all(set(v) == {"p50_kwh", "p10_kwh", "p90_kwh", "saat", "kapsam", "kismi", "gecerli_gunduz_saat", "beklenen_gunduz_saat"} for v in eski.values())
    yeni = portfoy_service.gunluk_toplamlar(df, TZ, lat=37.72, lon=33.55, aralik=True, tavan_kw=KAP)
    assert list(yeni) == list(eski)
    for gun, v in yeni.items():
        assert {a: v[a] for a in eski[gun]} == eski[gun], "mevcut alanlar aynen"
        o = bz.gunluk_olasi_araliklar(df, TZ, KAP)[date.fromisoformat(gun)]
        assert (v["aralik_p10_kwh"], v["aralik_p90_kwh"]) == (o["p10_kwh"], o["p90_kwh"])
    import inspect

    from pvquant.services import webhook_service
    assert "aralik=True" not in inspect.getsource(webhook_service) and "aralik=True" not in inspect.getsource(portfoy_service.ozet)
    # ucu eksik günde aralık alanları boş (None), gün yine yazılır
    eksik = df.copy(); eksik.iloc[12, eksik.columns.get_loc("p10_kw")] = np.nan
    e = portfoy_service.gunluk_toplamlar(eksik, TZ, lat=37.72, lon=33.55, aralik=True, tavan_kw=KAP)["2026-12-22"]
    assert e["aralik_p10_kwh"] is None and e["aralik_p90_kwh"] is None and e["p10_kwh"] is None and e["p50_kwh"] is not None


def test_ortak_islev_urun_zincirinde_deney_yolundaki_esiyle_ayni_sayi():
    """Sınır (tests/test_t5_deney_yolu_siniri.py): ürün zinciri `services/degerlendirme` paketini içe aktaramaz. Ortak işlev bu yüzden ürün
    tarafındadır (`services/gunluk_aralik.py`); deney tarafındaki `belirsizlik.gunluk_enerji_araligi` aynı formüldür — iki işlev aynı sayıyı verir."""
    import ast
    from pathlib import Path

    from pvquant.services.degerlendirme import belirsizlik as deney

    _g, p, _t, _df = _cerceve(1)
    for tavan in (KAP, None, 900.0):
        assert bz.gunluk_enerji_araligi(p * 0.5, p, p * 1.5, tavan_kw=tavan) == deney.gunluk_enerji_araligi(p * 0.5, p, p * 1.5, tavan_kw=tavan)
    assert bz.N_SENARYO == deney.N_SENARYO == fr.N_SENARYO == 400 and bz.TOHUM == 0
    kok = Path(__file__).resolve().parents[1]
    for yol in ("src/pvquant/services/gunluk_aralik.py", "src/pvquant/services/finansal_risk_service.py", "src/pvquant/services/portfoy_service.py",
                "src/pvquant/services/paylasim_service.py", "apps/api/main.py"):
        agac = ast.parse((kok / yol).read_text(encoding="utf-8"))
        moduller = {d.module for d in ast.walk(agac) if isinstance(d, ast.ImportFrom) and d.module} | {a.name for d in ast.walk(agac) if isinstance(d, ast.Import) for a in d.names}
        assert not any(m.startswith("pvquant.services.degerlendirme") for m in moduller), f"{yol}: deney yolu içe aktarılmış"
