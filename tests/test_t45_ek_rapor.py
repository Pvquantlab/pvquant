"""T4.5-Ek (21.12.2026, ürün sahibi kararı) — rapor karşılaştırması, VERİTABANSIZ.

• Kısmi gün tam gün gibi değerlendirilmez: bir günün karşılaştırmaya girmesi için o günün GÜNDÜZ saatlerinin tamamı geçerli ölçülmüş olmalıdır
  (güneş yüksekliği > 0 olan saat başları; gece saatleri eksikse gün yine tamdır — gece üretim yoktur). Kısmi günler sayılır ve ayrı gösterilir.
• Karşılaştırılan «Üretim» ve «Beklenen» toplamları yalnız ortak (ve tam) günlerden; bütün dönem toplamları ayrı alanda durur."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import rapor_sablon as rs
from pvquant.services import aylik_rapor_service as ar

TZ, LAT, LON = "Europe/Istanbul", 37.87, 32.49   # Konya: Haziran sonu güneş ~04:40–19:20 yerel → gündüz saat başları 05..18 (14 saat)


def _saatler(gun: date, saatler) -> list[pd.Timestamp]:
    return [pd.Timestamp(f"{gun} {h:02d}:00", tz=TZ).tz_convert("UTC") for h in saatler]


def test_gun_kapsami_gunduz_saatlerinin_tamami_olculmusse_tam_gece_eksigi_gunu_kismi_yapmaz():
    g1, g2, g3 = date(2026, 6, 29), date(2026, 6, 30), date(2026, 7, 1)
    ts = _saatler(g1, range(24)) + _saatler(g2, range(4, 21)) + _saatler(g3, range(0, 15))   # g1 tam 24; g2 yalnız 04–20 (gece yok); g3 15'ten sonrası eksik
    k = ar.gun_kapsami(ts, g1, date(2026, 7, 2), TZ, LAT, LON)
    k = k.set_index("gun")
    assert set(k.columns) >= {"gunduz_saat", "gunduz_olculen", "saat", "tam"}
    assert k.loc[g1, "tam"] and k.loc[g1, "saat"] == 24 and k.loc[g1, "gunduz_olculen"] == k.loc[g1, "gunduz_saat"] > 0
    assert k.loc[g2, "tam"], "gece saatleri yok ama gündüz saatlerinin tamamı var: tam gün"
    assert not k.loc[g3, "tam"] and k.loc[g3, "gunduz_olculen"] < k.loc[g3, "gunduz_saat"], "öğleden sonra eksik: kısmi gün"
    assert k.loc[date(2026, 7, 1), "saat"] == 15
    assert 12 <= int(k.loc[g1, "gunduz_saat"]) <= 16, "Konya'da Haziran sonu gündüz saat başı sayısı 14 civarı"


def test_gun_kapsami_konum_yoksa_gun_saatinin_tamami_esas_alinir():
    g1 = date(2026, 6, 30)
    ts = _saatler(g1, range(4, 21))
    k = ar.gun_kapsami(ts, g1, date(2026, 7, 1), TZ, None, None).set_index("gun")
    assert not k.loc[g1, "tam"] and k.loc[g1, "gunduz_saat"] == 24, "konum bilinmiyorsa gündüz ayrımı yapılamaz: tam gün = bütün saatler"
    assert ar.gun_kapsami(_saatler(g1, range(24)), g1, date(2026, 7, 1), TZ, None, None).set_index("gun").loc[g1, "tam"]


def test_karsilastirma_ozeti_yalniz_tam_ve_ortak_gunlerden_toplar_kismi_ve_tek_tarafli_ayri_sayilir():
    df = pd.DataFrame({"gun": [date(2026, 11, d) for d in (1, 2, 3, 4, 5)],
                       "kwh": [90.0, 180.0, None, 100.0, 50.0], "p50_kwh": [100.0, 200.0, 400.0, None, 300.0],
                       "saat": [24, 24, 0, 24, 6], "tam": [True, True, False, True, False]})
    k = ar.karsilastirma_ozeti(df)
    assert k == {"uretim_kwh": 270.0, "beklenen_kwh": 300.0, "ortak_gun": 2, "kismi_gun": 1, "yalniz_beklenen_gun": 1, "yalniz_uretim_gun": 1,
                 "sapma_pct": -10.0}, "5 Kasım kısmi (6 saat): karşılaştırmaya girmez, sayılır; 3/4 Kasım tek taraflı"


def test_karsilastirma_ozeti_ortak_gun_yoksa_sapma_ve_toplamlar_bos():
    df = pd.DataFrame({"gun": [date(2026, 11, 1)], "kwh": [50.0], "p50_kwh": [300.0], "saat": [6], "tam": [False]})
    k = ar.karsilastirma_ozeti(df)
    assert k["ortak_gun"] == 0 and k["kismi_gun"] == 1 and k["sapma_pct"] is None and k["uretim_kwh"] is None and k["beklenen_kwh"] is None


def test_sablon_kismi_gun_sayisi_kapsam_tablosunda_ve_ozette_gosterilir():
    b = pd.Series([100.0, 200.0], index=pd.DatetimeIndex(["2026-11-01", "2026-11-02"]).tz_localize(TZ))
    g = pd.Series([90.0, 180.0], index=b.index)
    r, _ = rs.beklenen_gerceklesen(b, g, santral="S", donem="d", tz=TZ, kismi_gun=3)
    kapsam = dict(r.bolumler)["Kapsam"]
    assert int(kapsam.loc["Kısmi gün (gündüz ölçümü eksik; karşılaştırma dışı)", "Sayı"]) == 3 and r.ozet["kismi_gun"] == 3
    assert "Kısmi gün" in dict(r.bolumler)["Kapsam notu"] or "kısmi" in dict(r.bolumler)["Kapsam notu"].lower()
    r0, _ = rs.beklenen_gerceklesen(b, g, santral="S", donem="d", tz=TZ)
    assert "kismi_gun" not in r0.ozet and "Kısmi gün (gündüz ölçümü eksik; karşılaştırma dışı)" not in dict(r0.bolumler)["Kapsam"].index, \
        "parametre verilmezse eski çıktı bayt bayt aynı (Duet D pinleri)"
