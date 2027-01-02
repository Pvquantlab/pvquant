"""M2 (P6-20261222-V2) — genel DSG üye eşiği teslim saati TSİ 01.01.2027'den %4,9 (Karar 15046); 2026 %5 ve öncesi aynen (MT-201…MT-207, MT-210, MT-211).

Girdiler SENTETİK; sayılar görev paketinin bağımsız betiğiyle (beklenen_hesapla.py) üretilmiş `tests/data/p6v2_mevzuat_vektorler.json` dosyasından.
Tolerans: 0,01 TL ve 0,000001 MWh. DB/ağ yok. Gerçek servis yanıtı ve ekran: tests/test_db_m2_esik_ekrana.py + web/test/panel/m2-dsg-esik.test.ts."""
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import kunye
from pvquant.ext.turkiye import kural_sicili as ks
from pvquant.ext.turkiye import kurallar as kr
from pvquant.services import dengesizlik_service as ds

V = json.loads((Path(__file__).parent / "data/p6v2_mevzuat_vektorler.json").read_text(encoding="utf-8"))
O = V["dsg_ortak"]
TL, MWH = 0.01, 1e-6


def _saat(*yerel):
    return pd.DatetimeIndex([pd.Timestamp(x, tz="Europe/Istanbul") for x in yerel]).tz_convert("UTC")


def _dsg(ornek: dict, idx, **ek):
    prog = {a: pd.Series(float(O["program"]), index=idx) for a in ornek["gerceklesen"]}
    ger = {a: pd.Series(float(g), index=idx) for a, g in ornek["gerceklesen"].items()}
    return d.dsg_saatlik(prog, ger, pd.Series(float(O["nptf"]), index=idx), pd.Series(float(O["smf"]), index=idx), yon=O["yon"],
                         segmentler={a: "lisansli_serbest" for a in prog}, dagitim_anahtari=O["dagitim"], **ek)


def _ornek(kod):
    return next(x for x in V["dsg"] if x["id"] == kod)


def test_mt201_esik_gune_gore():
    assert kr.kural(date(2026, 12, 31)).dsg_esik == 0.05 and kr.kural(date(2027, 1, 1)).dsg_esik == 0.049
    assert kr.kural(date(2025, 12, 31)).dsg_esik == 0.10 and kr.kural(date(2024, 12, 31)).dsg_esik is None
    assert kr.kural(date(2030, 6, 1)).dsg_esik == 0.049   # bitiş tarihi yok
    k26, k27 = kr.kural(date(2026, 12, 31), "lisansli_serbest"), kr.kural(date(2027, 1, 1), "lisansli_serbest")
    assert k26.surum_tam == "edt-2026-V100-edta_ayrik+kupst-14907+afl4500+dsg5"
    assert k27.surum_tam == "edt-2026-V100-edta_ayrik+kupst-14907+afl7500+dsg4_9"
    assert k26.surum == k27.surum   # eski alan oranı taşımaz
    assert "13869" in k26.dsg_dayanak and "15046" in k27.dsg_dayanak and "33451" in k27.dsg_dayanak
    assert "VARSAYILDI" not in k27.dsg_dayanak and "yorum" in k27.dsg_dayanak   # oran doğrulandı; yorum olan grupta sayılan pay
    assert k27.belirsiz_2027 is True and k26.belirsiz_2027 is False   # formül belirsizliği sürer (eşikten ayrı)


def test_mt202_secim_istanbul_gunune_gore_utc_gunune_gore_degil():
    idx = pd.DatetimeIndex(["2026-12-31 20:00", "2026-12-31 21:00"], tz="UTC")   # TSİ 31.12 23:00 ve 01.01 00:00 — ikisi de aynı UTC gününde
    prm = kr.parametre_cercevesi(idx, "lisansli_serbest")
    assert list(prm["dsg_esik"]) == [0.05, 0.049]
    assert list(prm["surum_tam"]) == ["edt-2026-V100-edta_ayrik+kupst-14907+afl4500+dsg5", "edt-2026-V100-edta_ayrik+kupst-14907+afl7500+dsg4_9"]
    assert list(prm["belirsiz_2027"]) == [False, True]
    r = _dsg(_ornek("D1"), idx)
    assert list(r["saatlik"]["esik"]) == [0.05, 0.049]


@pytest.mark.parametrize("kod", ["D1", "D2", "D3", "D4"])
@pytest.mark.parametrize("gun, esik", [("2026-12-31 12:00", "0.05"), ("2027-01-01 12:00", "0.049")])
def test_mt203_204_205_vektorler(kod, gun, esik):
    v = _ornek(kod); w = v[esik]
    r = _dsg(v, _saat(gun)); sa = r["saatlik"].iloc[0]
    assert sa["esik"] == float(esik)
    for a in v["gerceklesen"]:
        u = r["uyeler"][a].iloc[0]
        assert u["grup_payi"] == pytest.approx(w["grup"][a], abs=MWH), (kod, esik, a)
        assert u["bireysel"] == pytest.approx(w["bireysel"][a], abs=MWH), (kod, esik, a)
        assert u["edt_dsg"] == pytest.approx(w["uye"][a], abs=TL), (kod, esik, a)
    for alan, anahtar in (("edt_grup", "edt_grup"), ("edt_bireysel", "edt_bireysel"), ("edt_dsg", "edt_dsg"), ("edt_tek", "edt_tek"), ("netlesme_farki", "netlesme_farki")):
        assert sa[alan] == pytest.approx(w[anahtar], abs=TL), (kod, esik, alan)


def test_mt204_sapma_tam_4_9_tamami_grupta():
    r = _dsg(_ornek("D3"), _saat("2027-01-01 12:00"))
    assert r["uyeler"]["A"].iloc[0]["bireysel"] == pytest.approx(0.0, abs=MWH) and r["uyeler"]["A"].iloc[0]["grup_payi"] == pytest.approx(-4.9, abs=MWH)


def test_mt205_sapma_tam_5_2026_grupta_2027_bolunur():
    v = _ornek("D4")
    a26 = _dsg(v, _saat("2026-12-31 12:00"))["uyeler"]["A"].iloc[0]; r27 = _dsg(v, _saat("2027-01-01 12:00")); a27 = r27["uyeler"]["A"].iloc[0]
    assert a26["grup_payi"] == pytest.approx(-5.0, abs=MWH) and a26["bireysel"] == pytest.approx(0.0, abs=MWH)
    assert a27["grup_payi"] == pytest.approx(-4.9, abs=MWH) and a27["bireysel"] == pytest.approx(-0.1, abs=MWH)
    assert r27["saatlik"].iloc[0]["edt_bireysel"] == pytest.approx(-254.40, abs=TL)
    # toplam aynı kalır, kalemler değişir: yalnız toplamı sınayan test bu hatayı kaçırır
    assert r27["saatlik"].iloc[0]["edt_dsg"] == pytest.approx(-12720.00, abs=TL)


def test_mt206_yil_siniri_iki_saat():
    Y = V["dsg_yil_siniri"]
    r = _dsg(_ornek("D1"), _saat("2026-12-31 23:00", "2027-01-01 00:00")); sa = r["saatlik"]
    assert float(sa["edt_dsg"].sum()) == pytest.approx(Y["edt_dsg"], abs=TL) == pytest.approx(-3684.40, abs=TL)
    assert float(sa["edt_tek"].sum()) == pytest.approx(Y["edt_tek"], abs=TL)
    assert float(sa["netlesme_farki"].sum()) == pytest.approx(Y["netlesme_farki"], abs=TL) == pytest.approx(5979.60, abs=TL)


def test_mt207_dilimler_oran_ve_kaynak_ayni_saate_ait():
    idx = pd.date_range(pd.Timestamp("2026-12-28", tz="Europe/Istanbul"), pd.Timestamp("2027-01-04", tz="Europe/Istanbul"), freq="h", inclusive="left").tz_convert("UTC")
    r = _dsg(_ornek("D1"), idx)
    dl = r["esik_dilimleri"]
    assert [(x["bas"], x["bit"], x["esik"], x["saat"]) for x in dl] == [("2026-12-28", "2026-12-31", 0.05, 96), ("2027-01-01", "2027-01-03", 0.049, 72)]
    assert "13869" in dl[0]["kaynak"] and "15046" not in dl[0]["kaynak"] and "15046" in dl[1]["kaynak"] and "13869" not in dl[1]["kaynak"]
    assert "15046" in r["esik_kaynak"]   # `esik` (son saat) ile aynı saate ait — eskiden ilk saatten (2026 kararı) geliyordu
    # servis çıktısı: esik son saatin değeri, kaynak aynı saatten, dilimler taşınır
    prog = {a: pd.DataFrame({"ts_utc": idx, "gercek_kw": float(g) * 1000.0, "kgup_kw": 100000.0}) for a, g in _ornek("D1")["gerceklesen"].items()}
    fiyat = pd.DataFrame({"ptf": 2000.0, "smf": 2400.0, "yon": "acik", "kaynak": "epias"}, index=idx)
    o = ds.dsg_hesapla_df(prog, fiyat, segmentler={a: "lisansli_serbest" for a in prog})
    assert o["esik"] == 0.049 and "15046" in o["esik_kaynak"] and [x["esik"] for x in o["esik_dilimleri"]] == [0.05, 0.049]
    assert o["edt_dsg_tl"] == pytest.approx(96 * -1812.00 + 72 * -1872.40, abs=1.0)   # her dilim kendi eşiğiyle
    c = ds._esik_cumlesi(o["esik"], o["esik_dilimleri"])
    assert "28.12.2026–31.12.2026: %5" in c and "01.01.2027–03.01.2027: %4,9" in c
    # tek dilimli dönem: eski alanlar aynı, dilim listesi tek öğe
    t = ds.dsg_hesapla_df({a: df[df["ts_utc"] < pd.Timestamp("2026-12-31 21:00", tz="UTC")] for a, df in prog.items()}, fiyat, segmentler={a: "lisansli_serbest" for a in prog})
    assert t["esik"] == 0.05 and "13869" in t["esik_kaynak"] and len(t["esik_dilimleri"]) == 1 and t["esik_dilimleri"][0]["esik"] == 0.05
    assert ds._esik_cumlesi(t["esik"], t["esik_dilimleri"]) == ds._esik_cumlesi(0.05)


def test_esik_cumlesi_yuvarlamaz_ve_eski_metinle_ayni():
    eski = lambda e: f"Her santralin sapmasının eşik oranı kadarı, %{e * 100:.0f} × PH, DSG içinde netleşir; aşan kısmın tutarı mevzuat gereği DST'ye ayrıca yansıtılır; üyeye aktarımı sözleşmeye bağlıdır. "   # noqa: E731 — taban metni
    assert ds._esik_cumlesi(0.10) == eski(0.10) and ds._esik_cumlesi(0.05) == eski(0.05)   # %10 ve %5 bayt düzeyinde aynı
    assert "%4,9 × PH" in ds._esik_cumlesi(0.049) and "%5" not in ds._esik_cumlesi(0.049) and "%5,0" not in ds._esik_cumlesi(0.05)
    assert "üye eşiği yoktur" in ds._esik_cumlesi(None)


def test_esik_disaridan_verilirse_kaynak_parametre():
    r = _dsg(_ornek("D1"), _saat("2027-01-01 12:00"), esik_oran=0.2)
    assert r["esik_kaynak"] == "parametre" and r["esik_dilimleri"] == [{"bas": "2027-01-01", "bit": "2027-01-01", "esik": 0.2, "kaynak": "parametre", "saat": 1}]
    t = _dsg(_ornek("D1"), _saat("2027-01-01 12:00"), esik_oran=float("nan"))   # toplayıcı: eşik uygulanmaz
    assert t["esik_dilimleri"][0]["esik"] is None and t["uyeler"]["A"].iloc[0]["bireysel"] == 0.0


def test_mt210_kunye_ve_sicil_kaydi():
    assert "KARAR_15046" in kunye.KUNYE and "33451" in kunye.kunye("KARAR_15046") and "%4,9" in kunye.kunye("KARAR_15046")
    env = json.loads((Path(__file__).parent / "data/kunye_envanteri.json").read_text(encoding="utf-8"))
    assert env["33451"] == "05.12.2026"
    k = next(x for x in ks.SICIL if x.surum == "dsg-4_9")
    assert (k.kural_id, k.deger, k.yururluk_bas, k.yururluk_bit, k.kunye_ad, k.yayim_rg, k.dogrulama, k.degisiklik) == ("dsg.esik", 0.049, date(2027, 1, 1), None, "KARAR_15046", "05.12.2026-33451", "yorum", "dsg-5")
    assert not [x for x in ks.SICIL if x.surum == "dsg-5-2027-varsayim"]
    assert "KARAR_15046" in kr.DAYANAK_KUNYELERI.replace("Karar 15046", "KARAR_15046") and "Karar 15046" in d.DAYANAK_KUNYELERI
    from pvquant.services import kaynak_service
    assert any("15046" in x["kunye"] for x in kaynak_service.MEVZUAT)
    assert "DSG" not in ks.BELIRSIZ_2027_GEREKCE.split("Bu belirsizlik")[0] and "22.12.2026" in ks.BELIRSIZ_2027_GEREKCE   # eşik artık belirsiz sayılmaz


def test_onceki_kayitlar_bayt_duzeyinde_ayni():
    """01.01.2026 öncesi ve 2026 DSG kayıtları değişmedi (teknik/02 §3.3)."""
    kay = {k.surum: k for k in ks.kayitlar("dsg.esik")}
    assert set(kay) == {"dsg-esik-yok", "dsg-10", "dsg-5", "dsg-4_9"}
    assert kay["dsg-5"].gerekce == "Karar 13869 (RG 18.10.2025-33051), 1.1.2026'dan %5 (grupta sayılan payın %5 alınması yorum)"
    assert (kay["dsg-5"].yururluk_bas, kay["dsg-5"].yururluk_bit, kay["dsg-5"].deger, kay["dsg-5"].dogrulama) == (date(2026, 1, 1), date(2027, 1, 1), 0.05, "yorum")
    assert kay["dsg-10"].gerekce == "DUY m.111(5), RG 17.12.2024-32755 Md.24 (%10; yürürlük 1.1.2025)"


def test_mt601_sicil_surumu_ve_ozeti_degisti():
    assert ks.SURUM != "2026-11-12" and ks.sicil_sha16() != "5d38266c1be520fa" and len(ks.sicil_sha16()) == 16
    assert len(ks.kayitlar("dsg.esik")) == 4   # DSG kayıt sayısı aynı: bir kayıt yerine bir kayıt


def test_mt211_dsg_uye_csv_basligi_tek_dilimde_ayni():
    ozet = {"grup": "G1", "pencere_gun": 30, "dagitim_etiket": "sapma payına göre", "esik": 0.05, "kural_surumu": "edt-2026-V100-edta_ayrik+kupst-yok",
            "esik_dilimleri": [{"bas": "2026-12-01", "bit": "2026-12-30", "esik": 0.05, "kaynak": "x", "saat": 720}],
            "uyeler": {"A": {"edt_tek_tl": -10.0, "edt_bireysel_tl": 0.0, "edt_dsg_tl": -8.0, "netlesme_farki_tl": 2.0, "kupst_tl": 1.0, "pay_pct": 100.0, "sapma_mwh": 1.0, "grup_payi_mwh": 1.0}}}
    yeni = ds.dsg_uye_csv(ozet)
    eski_baslik = ("\ufeff# PVQuant DSG üye dağılımı; DSG grubu: G1; son 30 gün; dağıtım anahtarı: sapma payına göre; üye eşiği 0.05; "
                   "kural edt-2026-V100-edta_ayrik+kupst-yok; yeniden hesap, EPİAŞ uzlaştırma sonucu değildir; eksi EDT = üye öder\n")
    assert yeni.startswith(eski_baslik)   # 2026 dönemi: bayt düzeyinde tabandaki başlık
    assert ds.dsg_uye_csv({k: v for k, v in ozet.items() if k != "esik_dilimleri"}) == yeni   # alan yoksa (eski kayıt) da aynı
    assert "üye eşiği yok (1.1.2025 öncesi);" in ds.dsg_uye_csv({**ozet, "esik": None, "esik_dilimleri": []})
    iki = ds.dsg_uye_csv({**ozet, "esik": 0.049, "esik_dilimleri": [{"bas": "2026-12-28", "bit": "2026-12-31", "esik": 0.05, "kaynak": "a", "saat": 96},
                                                                    {"bas": "2027-01-01", "bit": "2027-01-03", "esik": 0.049, "kaynak": "b", "saat": 72}]})
    assert "üye eşiği 0.05 (2026-12-28–2026-12-31), 0.049 (2027-01-01–2027-01-03);" in iki.splitlines()[0]
    assert iki.splitlines()[1:] == yeni.splitlines()[1:]


def test_toplayiciya_dsg_esigi_uygulanmaz():
    """Toplayıcı portföyü eşiksiz (DUY m.110(6)): 2027'de de bütün sapma tek birimde; %4,9 uygulanmaz."""
    idx = _saat("2027-01-01 12:00")
    r = _dsg(_ornek("D1"), idx, esik_oran=float("nan"))
    assert pd.isna(r["saatlik"].iloc[0]["esik"]) and r["saatlik"].iloc[0]["edt_bireysel"] == 0.0
    assert r["uyeler"]["A"].iloc[0]["grup_payi"] == pytest.approx(-8.0) and r["uyeler"]["B"].iloc[0]["grup_payi"] == pytest.approx(8.0)
