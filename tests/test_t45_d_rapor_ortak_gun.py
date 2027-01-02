"""T4.5-D (D08-02, D08-04) — rapor doğruluğu, veritabanı gerektirmeyen kısım.

«Beklenen – gerçekleşen» karşılaştırması yalnız iki değerin de bulunduğu günlerden hesaplanır; tek taraflı günler ayrı sayılır; eksik veri sıfır
sayılmaz, gerçek sıfır korunur; ortak gün yoksa ya da payda sıfırsa oran uydurulmaz. Excel üretici boş fizik değerinde düşmez: boş değer boş hücre,
gerçek sıfır sayısal 0. Başvuru tablosu görev paketindeki `03_Sentetik/Rapor_ortak_gun.csv` ile aynıdır (dört gün; yükleme ucuna gönderilmez).
"""
from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from pvquant.ext.platform import rapor_sablon as rs
from pvquant.reporting import build_excel, from_results

TZ = "Europe/Istanbul"
Y = float("nan")
# yerel_gun, beklenen_kwh, gerceklesen_kwh — başvuru tablosu
BASVURU = [("2026-11-01", 100.0, 90.0), ("2026-11-02", 200.0, 180.0), ("2026-11-03", 400.0, None), ("2026-11-04", None, 100.0)]


def _seri(d: dict) -> pd.Series:
    return pd.Series(list(d.values()), index=pd.DatetimeIndex(list(d.keys())).tz_localize(TZ), dtype=float)


def _basvuru(ilk_gun_gercek: float | None = None, bos_satirli: bool = False):
    """bos_satirli=False: eksik taraf seride HİÇ yok. True: gün seride var, değeri boş (NaN) — iki gösterim aynı sonucu vermelidir."""
    bek, ger = {}, {}
    for gun, b, g in BASVURU:
        if g is not None and gun == "2026-11-01" and ilk_gun_gercek is not None:
            g = ilk_gun_gercek
        if b is not None or bos_satirli:
            bek[gun] = Y if b is None else b
        if g is not None or bos_satirli:
            ger[gun] = Y if g is None else g
    return _seri(bek), _seri(ger)


@pytest.mark.parametrize("bos_satirli", [False, True])
def test_basvuru_tablosu_ortak_iki_gun_300_270_eksi30_eksi10(bos_satirli):
    r, ay = rs.beklenen_gerceklesen(*_basvuru(bos_satirli=bos_satirli), santral="Sentetik GES", donem="deneme", tz=TZ)
    t = ay.loc["Toplam"]
    assert t["Beklenen (kWh)"] == 300.0 and t["Gerçekleşen (kWh)"] == 270.0 and t["Fark (kWh)"] == -30.0
    assert t["Fark (%)"] == pytest.approx(-10.0) and int(t["Ortak gün"]) == 2
    assert list(ay.index) == ["2026-11", "Toplam"] and int(ay.loc["2026-11", "Ortak gün"]) == 2
    # tek taraflı günler ayrı sayılır: 3 Kasım yalnız beklenen, 4 Kasım yalnız gerçekleşen
    assert r.ozet["ortak"] == 2 and r.ozet["yalniz_beklenen"] == 1 and r.ozet["yalniz_gerceklesen"] == 1 and r.ozet["ortakta_sifir_gerceklesen"] == 0
    assert r.ozet["beklenen_kwh"] == 300.0 and r.ozet["gerceklesen_kwh"] == 270.0 and r.ozet["fark_kwh"] == -30.0 and r.ozet["fark_pct"] == pytest.approx(-10.0)
    kapsam = dict(r.bolumler)["Kapsam"]
    assert kapsam["Sayı"].tolist() == [2, 1, 1, 0]


def test_ilk_ortak_gunde_gercek_sifir_korunur_180_eksi120_eksi40():
    r, ay = rs.beklenen_gerceklesen(*_basvuru(ilk_gun_gercek=0.0), tz=TZ)
    t = ay.loc["Toplam"]
    assert t["Beklenen (kWh)"] == 300.0 and t["Gerçekleşen (kWh)"] == 180.0 and t["Fark (kWh)"] == -120.0 and t["Fark (%)"] == pytest.approx(-40.0)
    assert int(t["Ortak gün"]) == 2, "sıfır ölçülen gün ortak gündür; satır düşürülmez"
    assert r.ozet["ortakta_sifir_gerceklesen"] == 1 and r.ozet["yalniz_beklenen"] == 1 and r.ozet["yalniz_gerceklesen"] == 1


def test_eksik_veri_sifir_sayilmaz():
    """Tabandaki kusur: boş değerli gün sıfır sayılıyor, toplam 700 / 370 ve fark −%47,1 çıkıyordu."""
    r, ay = rs.beklenen_gerceklesen(*_basvuru(bos_satirli=True), tz=TZ)
    assert ay.loc["Toplam", "Beklenen (kWh)"] == 300.0 and ay.loc["Toplam", "Gerçekleşen (kWh)"] == 270.0
    assert ay.loc["Toplam", "Fark (%)"] == pytest.approx(-10.0)


def test_ortak_gun_yoksa_oran_uydurulmaz_tek_tarafli_gunler_gosterilir():
    r, ay = rs.beklenen_gerceklesen(_seri({"2026-11-03": 400.0}), _seri({"2026-11-04": 100.0}), tz=TZ)
    assert ay.empty and "Toplam" not in ay.index
    assert r.ozet == {"ortak": 0, "yalniz_beklenen": 1, "yalniz_gerceklesen": 1, "ortakta_sifir_gerceklesen": 0, "beklenen_kwh": None,
                      "gerceklesen_kwh": None, "fark_kwh": None, "fark_pct": None, "birim": "gün"}
    md, ht = r.markdown(), r.html()
    assert "hesaplanmadı" in md and "hesaplanmadı" in ht
    assert dict(r.bolumler)["Kapsam"]["Sayı"].tolist() == [0, 1, 1, 0]
    for cikti in (md, ht):
        assert "nan" not in cikti.lower() and "inf" not in cikti.lower() and "0.00" not in cikti, "olmayan toplam sıfır diye basılmaz"


def test_payda_sifirsa_oran_hesaplanmaz_sonsuz_yazilmaz():
    r, ay = rs.beklenen_gerceklesen(_seri({"2026-11-01": 0.0, "2026-11-02": 0.0}), _seri({"2026-11-01": 90.0, "2026-11-02": 180.0}), tz=TZ)
    t = ay.loc["Toplam"]
    assert t["Beklenen (kWh)"] == 0.0 and t["Gerçekleşen (kWh)"] == 270.0 and t["Fark (kWh)"] == 270.0, "toplamlar gerçek değerlerdir"
    assert pd.isna(t["Fark (%)"]) and pd.isna(ay.loc["2026-11", "Fark (%)"]) and r.ozet["fark_pct"] is None
    assert np.isfinite(ay[["Beklenen (kWh)", "Gerçekleşen (kWh)", "Fark (kWh)"]].to_numpy()).all()
    md, ht = r.markdown(), r.html()
    for cikti in (md, ht):
        assert "inf" not in cikti.lower() and "nan" not in cikti.lower() and "—" in cikti
    assert "oran hesaplanmaz" in md and "En zayıf aylar" not in md, "oranı hesaplanamayan ay «en zayıf» diye sıralanmaz"


def test_gercek_sifir_gun_ile_payda_sifir_ayridir():
    """Beklenen 100, gerçekleşen 0 → fark −%100 (hesaplanır). Beklenen 0, gerçekleşen 0 → oran yok. İkisi aynı çıktıya düşmez."""
    _, a1 = rs.beklenen_gerceklesen(_seri({"2026-11-01": 100.0}), _seri({"2026-11-01": 0.0}), tz=TZ)
    _, a2 = rs.beklenen_gerceklesen(_seri({"2026-11-01": 0.0}), _seri({"2026-11-01": 0.0}), tz=TZ)
    assert a1.loc["Toplam", "Fark (%)"] == pytest.approx(-100.0) and a1.loc["Toplam", "Gerçekleşen (kWh)"] == 0.0
    assert pd.isna(a2.loc["Toplam", "Fark (%)"]) and a2.loc["Toplam", "Fark (kWh)"] == 0.0


def test_ortak_gunu_olmayan_aya_sifir_satiri_uydurulmaz():
    """Tabandaki kusur: Ekim ve Aralık arasında kalan Kasım için 0 / 0 / 0 satırı üretiliyor ve «en zayıf aylar»a giriyordu."""
    r, ay = rs.beklenen_gerceklesen(_seri({"2026-10-31": 100.0, "2026-11-15": 400.0, "2026-12-01": 200.0}), _seri({"2026-10-31": 90.0, "2026-12-01": 180.0}), tz=TZ)
    assert list(ay.index) == ["2026-10", "2026-12", "Toplam"]
    assert ay.loc["Toplam", "Beklenen (kWh)"] == 300.0 and ay.loc["Toplam", "Gerçekleşen (kWh)"] == 270.0 and r.ozet["yalniz_beklenen"] == 1
    assert "2026-11" not in r.markdown()


def test_markdown_ve_html_ayni_sayilari_ve_kapsami_tasir():
    r, _ = rs.beklenen_gerceklesen(*_basvuru(), santral="Sentetik GES", donem="deneme", tz=TZ)
    md, ht = r.markdown(), r.html()
    for cikti in (md, ht):
        for parca in ("300.00", "270.00", "-30.00", "-10.00", "Ortak gün", "Yalnız beklentisi olan gün (ölçüm yok)", "Yalnız ölçümü olan gün (beklenti yok)",
                      "Eksik ölçüm sıfır sayılmaz"):
            assert parca in cikti, parca
    ad = [a for a, _ in r.bolumler]
    assert ad[:3] == ["Aylık", "Kapsam", "Kapsam notu"]


def test_saatlik_seride_eski_davranis_korunur():
    """Kurucu günlük olmayan seriyle de çağrılıyor (mevcut örnek ve test): tam örtüşen seride sonuç aynıdır."""
    ix = pd.date_range("2026-07-01", periods=72, freq="h", tz="UTC")
    b = pd.Series(1000.0, index=ix); g = pd.Series(950.0, index=ix)
    r, ay = rs.beklenen_gerceklesen(b, g, santral="S1", birim="saat")
    assert ay.loc["Toplam", "Fark (%)"] == pytest.approx(-5.0) and int(ay.loc["Toplam", "Ortak saat"]) == 72 and r.ozet["yalniz_beklenen"] == 0


def test_oteki_sablonlarin_bos_hucre_gorunumu_degismez():
    """`Rapor.bos` yalnız bu şablonda verilir; verilmeyen raporlar (fatura vb.) eski çıktıyı aynen üretir."""
    df = pd.DataFrame({"Kalem": ["a", "b"], "Miktar (MWh)": [1.5, Y]})
    eski = rs.Rapor("x", "d", "s", [("T", df)])
    assert eski.bos is None and eski.markdown() == "\n".join(["# x", "**Santral:** s  ·  **Dönem:** d", "", "## T", df.to_markdown(floatfmt=".2f"), ""])
    assert eski.html().count("NaN") == 1
    yeni = rs.Rapor("x", "d", "s", [("T", df)], bos="—")
    assert "nan" not in yeni.markdown().lower() and "NaN" not in yeni.html() and "—" in yeni.markdown() and "1.50" in yeni.markdown()


# ----------------------------------------------------------------------------------------------------------------- Excel (D08-04)
def test_sayi_ya_da_bos():
    from pvquant.reporting.excel import _sayi_ya_da_bos
    assert _sayi_ya_da_bos(None) is None and _sayi_ya_da_bos(Y) is None and _sayi_ya_da_bos(float("inf")) is None and _sayi_ya_da_bos("x") is None
    assert _sayi_ya_da_bos(pd.NA) is None and _sayi_ya_da_bos(np.float64("nan")) is None
    assert _sayi_ya_da_bos(0) == 0.0 and _sayi_ya_da_bos(0.0) == 0.0 and _sayi_ya_da_bos(np.float64(12.5)) == 12.5 and _sayi_ya_da_bos(-3) == -3.0
    assert isinstance(_sayi_ya_da_bos(0), float)


def _sentetik_forecast(saat=168):
    idx = pd.date_range("2026-07-14 00:00", periods=saat, freq="1h", tz="UTC")
    saat_ici = idx.tz_convert(TZ).hour.values
    gunes = np.clip(np.sin((saat_ici - 5) / 14 * np.pi), 0, None)
    p_ac = gunes * 3800.0
    hourly = pd.DataFrame({"poa": gunes * 1050, "temp_cell": 25 + 25 * gunes, "p_dc_kw": p_ac * 1.03, "p_ac_kw": p_ac, "energy_kwh": p_ac}, index=idx)
    plant = SimpleNamespace(p_nom_kwp=4514.0, latitude=37.87, longitude=32.49, tilt=30.0, azimuth=180.0)
    return SimpleNamespace(hourly=hourly, plant=plant, meta={"power_model": "barhdadi_bennis", "meteo_source": "open-meteo"})


def test_excel_bos_fizik_degeri_bos_hucre_gercek_sifir_sayisal_sifir():
    fr = _sentetik_forecast()
    h = fr.hourly
    bos_saat = [10, 11, 12, 30]                       # ilk gün öğle saatleri + ikinci gün bir saat: fizik değeri yok
    h.iloc[bos_saat, h.columns.get_loc("p_dc_kw")] = np.nan
    h.iloc[10, h.columns.get_loc("poa")] = np.nan
    h.iloc[11, h.columns.get_loc("temp_cell")] = np.nan
    ctx = from_results(fr, None, plant_name="Test")
    veri = build_excel(ctx)                           # tabanda: TypeError (NAN/INF not supported in write_number) → API'de HTTP 500
    ws = load_workbook(BytesIO(veri))["Saatlik"]      # indirilen dosya yeniden açılır
    assert ws.max_row == 1 + len(ctx.hourly)
    dc = [ws.cell(row=i + 2, column=5).value for i in range(len(ctx.hourly))]
    kaynak = ctx.hourly["p_dc_kw"].tolist()
    for i, (hucre, deger) in enumerate(zip(dc, kaynak)):
        if deger != deger:
            assert hucre is None, f"satır {i}: boş değer boş hücre olmalı"
        else:
            assert isinstance(hucre, (int, float)) and hucre == pytest.approx(deger), f"satır {i}"
    assert [i for i, v in enumerate(dc) if v is None] == bos_saat
    gece = [i for i, v in enumerate(kaynak) if v == 0.0]
    assert len(gece) > 20 and all(dc[i] == 0 and dc[i] is not None for i in gece), "gerçek sıfır sayısal 0 olarak kalır"
    assert ws.cell(row=12, column=3).value is None and ws.cell(row=13, column=4).value is None, "boş POA ve boş hücre sıcaklığı boş hücre"
    assert ws.cell(row=12, column=4).value is not None and ws.cell(row=13, column=3).value is not None, "aynı satırın dolu alanları yazılır"
    # öbür kolonlar ve toplam değişmez: AC güç kolonu kaynağıyla aynı
    ac = [ws.cell(row=i + 2, column=6).value for i in range(len(ctx.hourly))]
    assert ac == pytest.approx(ctx.hourly["p50_kw"].tolist()) and sum(ac) == pytest.approx(float(ctx.hourly["p50_kw"].sum()))


def test_excel_gunluk_ozette_bos_gun_sifira_cevrilmez():
    fr = _sentetik_forecast()
    h = fr.hourly
    ilk_gun = h.index.tz_convert(TZ).date == h.index.tz_convert(TZ).date[30]     # tam bir yerel günün bütün saatleri
    h.loc[ilk_gun, "poa"] = np.nan; h.loc[ilk_gun, "temp_cell"] = np.nan
    ctx = from_results(fr, None, plant_name="Test")
    ws = load_workbook(BytesIO(build_excel(ctx)))["Daily-Summary"]
    satirlar = {ws.cell(row=i, column=1).value.date(): (ws.cell(row=i, column=6).value, ws.cell(row=i, column=7).value) for i in range(2, ws.max_row + 1)}
    bos = [g for g, (t, p) in satirlar.items() if t is None and p is None]
    dolu = [g for g, (t, p) in satirlar.items() if t is not None and p is not None]
    assert len(bos) >= 1 and len(dolu) >= 4, satirlar
    assert all(p > 0 for g, (t, p) in satirlar.items() if p is not None), "ölçüsü olmayan günün POA toplamı 0 diye yazılmaz"
