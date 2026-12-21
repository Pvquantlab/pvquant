"""T4.6 C (B6) — sözleşme baz yılı (tarife.baz_yili) — veritabanısız testler: doğrulama, fiyat yapısı, gün sınırı (İstanbul), finansal etki notu.

Elle hesap: 1.000 TL/MWh, yıllık 0,10. Baz 2027 → 2026: 1.000 (artış yok), 2027: 1.000, 2028: 1.100. Baz alanı yok (eski kayıt; baz 2026 kalır) →
2026: 1.000, 2027: 1.100, 2028: 1.210. Yıl, İstanbul takvim yılıdır: 31.12.2026 23:59:59 TSİ = 20:59:59 UTC hâlâ 2026; 21:00:00 UTC 2027'dir.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import tarife as tf
from pvquant.services import finansal_etki_service as fe
from pvquant.services import tarife_service as ts

SABIT = {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10}
# 03_Kontroller/tarife.csv — zaman_utc, baz_2027_tl_mwh, baz_alani_yok_tl_mwh
TARIFE_CSV = [("2026-12-31T20:59:59Z", 1000.0, 1000.0), ("2026-12-31T21:00:00Z", 1000.0, 1100.0), ("2027-12-31T21:00:00Z", 1100.0, 1210.0)]


def _fiyat(t: dict, zamanlar: list[str]) -> list[float]:
    idx = pd.DatetimeIndex([pd.Timestamp(z) for z in zamanlar]).tz_convert("UTC")
    return [round(float(v), 6) for v in ts.yapi(t).fiyat(idx)]


# ---------------------------------------------------------------- doğrulama ----
def test_dogrula_baz_yilini_korur_ve_yoksa_eklemez():
    assert ts.dogrula({**SABIT, "baz_yili": 2027}) == {"tip": "sabit", "tl_mwh": 1000.0, "baz_yili": 2027, "eskalasyon_yillik": 0.10}
    eski = ts.dogrula(SABIT)
    assert eski == {"tip": "sabit", "tl_mwh": 1000.0, "eskalasyon_yillik": 0.10} and "baz_yili" not in eski   # eski kayda yıl yazılmaz, bugünün yılı seçilmez
    assert isinstance(ts.dogrula({**SABIT, "baz_yili": 2027})["baz_yili"], int)
    # oran 0 iken de alan korunur (fiyata etkisi yoktur); alt ve üst sınır dâhil
    assert ts.dogrula({"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0, "baz_yili": 2027})["baz_yili"] == 2027
    assert ts.dogrula({**SABIT, "baz_yili": ts.BAZ_YILI_ALT})["baz_yili"] == ts.BAZ_YILI_ALT and ts.dogrula({**SABIT, "baz_yili": ts.BAZ_YILI_UST})["baz_yili"] == ts.BAZ_YILI_UST
    assert ts.VARSAYILAN_BAZ_YILI == 2026


@pytest.mark.parametrize("deger", [True, False, "2027", "", "iki bin yirmi yedi", 2027.0, 2027.5, None, float("inf"), float("-inf"), float("nan"), [2027], {"yil": 2027},
                                   0, -2027, 27, 999, 1000, 1677, 1999, 2101, 2263, 9999, 10000, 10 ** 400])
def test_dogrula_gecersiz_baz_yilini_reddeder(deger):
    with pytest.raises(ValueError, match="baz_yili"):
        ts.dogrula({**SABIT, "baz_yili": deger})
    with pytest.raises(ValueError, match="baz_yili"):   # oran 0 olsa da geçersiz değer sessizce kabul edilmez
        ts.dogrula({"tip": "sabit", "tl_mwh": 1000, "baz_yili": deger})


def test_json_govdesinden_gelen_degerler():
    """HTTP gövdesi JSON'dur: 2027 tam sayı; 2027.0 kesirli gösterim, "2027" metin, true mantıksal, null boş, 1e999 sonsuz."""
    assert ts.dogrula(json.loads('{"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.1, "baz_yili": 2027}'))["baz_yili"] == 2027
    for ham in ("2027.0", '"2027"', "true", "null", "1e999", "2.027e3", "-Infinity", "NaN"):
        with pytest.raises(ValueError, match="baz_yili"):
            ts.dogrula(json.loads('{"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.1, "baz_yili": %s}' % ham))


def test_dort_basamak_sarti_tek_basina_yetmez_tasma():
    """Aday yama 1000–9999 arasını kabul ediyordu. Baz 1000, oran 1,0 (izinli üst sınır) → çarpan 2^1026: kayan noktada sonsuz. Aralık bunu dışarıda tutar;
    izinli en kötü durumda (en eski baz, en yüksek oran, sistemin gösterebildiği en geç yıl) çarpan sonludur."""
    with np.errstate(over="ignore"):
        tasan = tf.Eskalasyon(1.0, 1000).carpan(pd.DatetimeIndex(["2026-06-01T00:00:00Z"]))
    assert math.isinf(float(tasan.iloc[0]))
    with pytest.raises(ValueError, match="baz_yili"):
        ts.dogrula({"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 1.0, "baz_yili": 1000})
    son = (pd.Timestamp.max - pd.Timedelta(days=1)).tz_localize("UTC").floor("h")   # sistemin gösterebildiği son gün (yerel saate çevrilebilir)
    en_kotu = ts.yapi({"tip": "sabit", "tl_mwh": 99999, "eskalasyon_yillik": 1.0, "baz_yili": ts.BAZ_YILI_ALT}).fiyat(pd.DatetimeIndex([son]))
    assert math.isfinite(float(en_kotu.iloc[0])) and son.year - ts.BAZ_YILI_ALT < 1000
    assert pd.Timestamp.min.year < ts.BAZ_YILI_ALT and ts.BAZ_YILI_UST < pd.Timestamp.max.year   # sistemin tarih aralığının içinde


def test_gecersiz_giris_mevcut_ayari_bozmaz():
    mevcut = ts.dogrula({**SABIT, "baz_yili": 2027}); kopya = dict(mevcut)
    istek = {**mevcut, "baz_yili": "2028"}
    with pytest.raises(ValueError):
        ts.dogrula(istek)
    assert mevcut == kopya and istek["baz_yili"] == "2028"   # doğrulama girdiyi değiştirmez; çağıran kayıt yapmadan hata alır


# ---------------------------------------------------------------- fiyat yapısı ----
def test_elle_ornek_baz_2027_ve_baz_alani_yok():
    yillar = ["2026-07-01T12:00:00+03:00", "2027-07-01T12:00:00+03:00", "2028-07-01T12:00:00+03:00"]
    assert _fiyat({**SABIT, "baz_yili": 2027}, yillar) == [1000.0, 1000.0, 1100.0]
    assert _fiyat(SABIT, yillar) == [1000.0, 1100.0, 1210.0]                       # eski kayıt: 2026 bazı korunur
    assert _fiyat({**SABIT, "baz_yili": 2026}, yillar) == [1000.0, 1100.0, 1210.0]  # açıkça 2026 = alan yokken ki davranış


@pytest.mark.parametrize("zaman, baz_2027, baz_yok", TARIFE_CSV)
def test_tarife_csv_gun_siniri_istanbul(zaman, baz_2027, baz_yok):
    assert _fiyat({**SABIT, "baz_yili": 2027}, [zaman]) == [baz_2027]
    assert _fiyat(SABIT, [zaman]) == [baz_yok]


def test_oran_sifir_ve_oransiz_tarifede_baz_yili_fiyati_degistirmez():
    yillar = ["2026-07-01T12:00:00+03:00", "2029-07-01T12:00:00+03:00"]
    for t in ({"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0, "baz_yili": 2027}, {"tip": "sabit", "tl_mwh": 1000, "baz_yili": 2027},
              {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.0}, {"tip": "sabit", "tl_mwh": 1000}):
        assert _fiyat(t, yillar) == [1000.0, 1000.0] and ts.yapi(t).eskalasyon is None, t


def test_eski_tarife_turleri_ve_yekdem_korunur():
    # çok zamanlı: gündüz 06–17 / puant 17–22 / gece 22–06 (İstanbul); baz 2027 → 2028'de × 1,10
    cz = {"tip": "cok_zamanli", "gunduz_tl_mwh": 1000, "puant_tl_mwh": 2000, "gece_tl_mwh": 500, "eskalasyon_yillik": 0.10}
    saatler = ["2028-03-01T10:00:00+03:00", "2028-03-01T18:00:00+03:00", "2028-03-01T23:00:00+03:00"]
    assert ts.dogrula({**cz, "baz_yili": 2027}) == {"tip": "cok_zamanli", "gunduz_tl_mwh": 1000.0, "puant_tl_mwh": 2000.0, "gece_tl_mwh": 500.0, "baz_yili": 2027, "eskalasyon_yillik": 0.10}
    assert _fiyat({**cz, "baz_yili": 2027}, saatler) == [1100.0, 2200.0, 550.0] and _fiyat(cz, saatler) == [1210.0, 2420.0, 605.0]
    # PTF endeksli: PTF × (1 + prim) + ek, sonra artış
    ptf = {"tip": "ptf", "prim_oran": 0.05, "sabit_ek_tl_mwh": 10, "eskalasyon_yillik": 0.10}
    idx = pd.DatetimeIndex([pd.Timestamp("2028-03-01T10:00:00+03:00")]).tz_convert("UTC")
    p = pd.Series([2000.0], index=idx)
    assert float(ts.yapi({**ptf, "baz_yili": 2027}).fiyat(idx, ptf=p).iloc[0]) == pytest.approx((2000 * 1.05 + 10) * 1.10)
    assert float(ts.yapi(ptf).fiyat(idx, ptf=p).iloc[0]) == pytest.approx((2000 * 1.05 + 10) * 1.21)
    # YEKDEM: doğrulama çıktısı baz alanı verilmedikçe aynı; ¢ × kur yedek dalı aynı
    yek = {"tip": "yekdem", "usd_cent_kwh": 13.3, "kur_tl_usd": 40}
    assert ts.dogrula(yek) == {"tip": "yekdem", "rejim": "otomatik", "tesis_tipi": "gunes", "usd_cent_kwh": 13.3, "kur_tl_usd": 40.0, "yerli_katki": False, "eskalasyon_yillik": 0.0}
    assert _fiyat(yek, ["2028-03-01T10:00:00+03:00"]) == [pytest.approx(13.3 * 10 * 40)]
    assert ts.dogrula({**yek, "baz_yili": 2027})["baz_yili"] == 2027
    # mevcut sınırlar aynı
    for bozuk in ({"tip": "sabit", "tl_mwh": 0}, {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 1.5}, {"tip": "bilinmeyen"}, {"tip": "ptf", "prim_oran": 2}):
        with pytest.raises(ValueError):
            ts.dogrula(bozuk)


def test_kayitli_bozuk_baz_yili_sessizce_2026_sayilmaz():
    """Doğrulamadan geçmeden kayda girmiş bozuk değer (ör. elle düzenleme): fiyat üretilmez, açık hata — yanlış bazla sessiz hesap yok."""
    for bozuk in ("2027", 2027.5, True, None, 1000):
        with pytest.raises(ValueError, match="baz_yili"):
            ts.yapi({**SABIT, "baz_yili": bozuk})
    assert ts.yapi({"tip": "sabit", "tl_mwh": 1000, "baz_yili": "2027"}).eskalasyon is None   # oran yokken alan okunmaz (eski kayıtlar etkilenmez)


def test_gelir_df_uctan_uca():
    idx = pd.DatetimeIndex([pd.Timestamp(z) for z, _, _ in TARIFE_CSV]).tz_convert("UTC").floor("h")   # 20:00Z (2026), 21:00Z (2027), 21:00Z (2028 başı)
    u = pd.Series([2000.0, 2000.0, 2000.0], index=idx)   # 2 MWh/saat
    assert list(ts.gelir_df(u, {**SABIT, "baz_yili": 2027})["gelir_tl"].round(6)) == [2000.0, 2000.0, 2200.0]
    assert list(ts.gelir_df(u, SABIT)["gelir_tl"].round(6)) == [2000.0, 2200.0, 2420.0]


# ---------------------------------------------------------------- varsayımın görünürlüğü ----
def test_artis_ozeti_varsayimi_acik_soyler():
    assert ts.artis_ozeti(None) is None and ts.artis_ozeti({"tip": "sabit", "tl_mwh": 1000}) is None and ts.artis_ozeti({"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0, "baz_yili": 2027}) is None
    a = ts.artis_ozeti({**SABIT, "baz_yili": 2027})
    assert (a["yillik_oran"], a["baz_yili"], a["baz_yili_kaynak"]) == (0.10, 2027, "kayit") and "baz yılı 2027" in a["etiket"] and "%10" in a["etiket"]
    b = ts.artis_ozeti(SABIT)
    assert (b["yillik_oran"], b["baz_yili"], b["baz_yili_kaynak"]) == (0.10, 2026, "varsayim")
    assert "kayıtlı değil" in b["etiket"] and "2026" in b["etiket"]
    assert "%2,5" in ts.artis_ozeti({"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.025})["etiket"]   # ondalık virgül


def _gelir(tarife, gun="2028-03-01"):
    dn = fn.donem_cozumle(gun, pd.Timestamp("2028-06-01").date(), tz="Europe/Istanbul")
    izgara = fn.saat_kumesi(dn)
    u = pd.Series(1000.0, index=izgara)   # 1 MWh/saat
    fiyat = pd.DataFrame({"ptf": 2000.0, "smf": 2000.0, "yon": "dengede", "kaynak": "epias"}, index=izgara)
    return fe.satis_geliri_saf(dn, izgara, u, tarife, fiyat, {"id": "p", "tz": "Europe/Istanbul"}, "lisansli_serbest", None)


def test_finansal_etki_geliri_baz_yilini_kullanir_ve_varsayimi_not_eder():
    g27 = _gelir({**SABIT, "baz_yili": 2027}); g_yok = _gelir(SABIT); g_duz = _gelir({"tip": "sabit", "tl_mwh": 1000})
    assert g27["toplam"]["tutar_tl"] == pytest.approx(24 * 1100.0) and g_yok["toplam"]["tutar_tl"] == pytest.approx(24 * 1210.0) and g_duz["toplam"]["tutar_tl"] == pytest.approx(24 * 1000.0)
    n27 = " ".join(g27["notlar"]); n_yok = " ".join(g_yok["notlar"]); n_duz = " ".join(g_duz["notlar"])
    assert "baz yılı 2027" in n27 and "kayıtlı değil" not in n27
    assert "kayıtlı değil" in n_yok and "2026" in n_yok
    assert "artış" not in n_duz and "baz yılı" not in n_duz   # oransız tarifede ek not yok (eski çıktı aynı)
    assert g_duz["notlar"] == [n for n in g27["notlar"] if "baz yılı" not in n]


# ---------------------------------------------------------------- RC8 ek düzeltme 1: kayıtlı baz yılı sessizce silinmez ----
@pytest.mark.parametrize("yeni", [SABIT, {}, {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.0}])
def test_baz_yili_koru_kayitli_yil_varken_yilsiz_govde_reddedilir(yeni):
    """Kayıtlı 2027 varken yıl alanını taşımayan gövde (eski istemci, boş nesne, oransız tarife) reddedilir; mesaj kayıtlı yılı ve bilerek 2026 seçeneğini söyler."""
    with pytest.raises(ValueError) as e:
        ts.baz_yili_koru(yeni, {**SABIT, "baz_yili": 2027})
    m = str(e.value)
    assert "baz_yili" in m and "2027" in m and "2026" in m and "null" in m


@pytest.mark.parametrize("yeni", [{**SABIT, "baz_yili": 2027}, {**SABIT, "baz_yili": 2026}, {**SABIT, "baz_yili": 2030}, None])
def test_baz_yili_koru_yil_tasiyan_govde_ve_kaldirma_gecer(yeni):
    ts.baz_yili_koru(yeni, {**SABIT, "baz_yili": 2027})   # istisna yok


@pytest.mark.parametrize("kayitli", [None, SABIT, {"tip": "ptf", "prim_oran": 0.1, "eskalasyon_yillik": 0.0}])
def test_baz_yili_koru_kayitli_yil_yoksa_serbest(kayitli):
    ts.baz_yili_koru(SABIT, kayitli); ts.baz_yili_koru({}, kayitli); ts.baz_yili_koru(None, kayitli)
