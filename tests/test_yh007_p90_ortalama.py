"""YH-007 (kapsamlı ürün denetimi G4-B01, E09) — «Güvenli (P90), 10 yıl ortalaması» kart ve tabloda AYNI sayı. SAF: ağ ve veritabanı yok.

Sorun: Aylık beklenti ekranında kart 500.603 MWh, aynı ekrandaki tablo 489.450 MWh gösteriyordu. Kart `bankable_service` kaydından
(bozunmasız P50, yuvarlanmamış σ), tablo `pdeger_service`ten (yıl yıl bozunmuş P50'lerin ortalaması, saklanan 4 ondalıklı σ) geliyordu.

Kural: ekrandaki bütün P-değerleri TEK saf işlevden (`pdeger_service.p_degerleri` / `sigma_n` / `yil_yil_seri`). Kart tablonun «ömür
ortalaması» satırını okur. Bankable kaydı `bir_yil` ve `n_yil` alanlarını aynı işlevden, SAKLADIĞI yuvarlı σ ile, bozunma 0 ile üretir:
kayıt kendi içinde tutarlıdır ve P-değeri servisi onu birebir yeniden üretir. Alan adları değişmez."""
from __future__ import annotations

import inspect

import pandas as pd
import pytest

from pvquant.ext.standart.belirsizlik_butcesi import Z
from pvquant.services import bankable_service as bs
from pvquant.services import pdeger_service as pdg

YILLIK = pd.Series([7000, 7200, 6800, 7100, 6900, 7300, 7000], index=range(2017, 2024), dtype=float)


def test_ortak_islevler():
    assert pdg.p_degerleri(10_000_000, 0.06) == {"p50": 10_000_000.0, "p75": round(10_000_000 * (1 - 0.6745 * 0.06), 0), "p90": round(10_000_000 * (1 - 1.2816 * 0.06), 0),
                                                 "p95": round(10_000_000 * (1 - 1.6449 * 0.06), 0), "p99": round(10_000_000 * (1 - 2.3263 * 0.06), 0)}
    assert list(pdg.p_degerleri(1.0, 0.1)) == [f"p{q}" for q in Z]
    # N yıl ortalamasında yalnız yıllar arası bileşen √N ile küçülür
    assert pdg.sigma_n(0.06, 0.04, 10) == pytest.approx((0.06 ** 2 - 0.04 ** 2 + 0.04 ** 2 / 10) ** 0.5)
    assert pdg.sigma_n(0.06, 0.04, 1) == pytest.approx(0.06) and pdg.sigma_n(0.06, 0.0, 10) == pytest.approx(0.06)
    assert pdg.sigma_n(0.03, 0.04, 10) == pytest.approx((0.04 ** 2 / 10) ** 0.5), "yuvarlamadan doğan eksi fark 0 sayılır"


def test_kart_degeri_tablonun_omur_ortalamasi_satiri():
    """Kabul kriteri: kartın okuduğu alan tablonun «ömür ortalaması» satırıdır; bozunma yıl yıl satırların ortalamasından gelir."""
    s = pdg.yil_yil_seri(500_000_000, 0.0612, 0.5, 10, 2024, sigma_yillar_arasi=0.0331)
    ort = s["omur_ortalamasi"]
    assert ort["bicim"] == "ömür ortalaması" and ort["n_yil"] == 10
    p50_ort = sum(r["p50"] for r in s["satirlar"]) / 10
    assert ort["p50"] == round(p50_ort, 0) and ort["p90"] == round(p50_ort * (1 - 1.2816 * pdg.sigma_n(0.0612, 0.0331, 10)), 0)
    # bozunmanın etkisi: on yılda ortalama çarpan ≈ 0,978 (denetimdeki 500.603 ↔ 489.450 farkının kaynağı)
    hariç = s["omur_ortalamasi_bozunmasiz"]
    assert hariç["bicim"] == "ömür ortalaması (bozunma hariç)" and hariç["n_yil"] == 10
    assert ort["p90"] / hariç["p90"] == pytest.approx(sum(0.995 ** n for n in range(10)) / 10, abs=1e-6)
    assert ort["p90"] < hariç["p90"]
    # bozunma 0 ise iki satır aynı sayı
    sifir = pdg.yil_yil_seri(500_000_000, 0.0612, 0.0, 10, 2024, sigma_yillar_arasi=0.0331)
    assert {k: sifir["omur_ortalamasi"][k] for k in ("p50", "p75", "p90", "p95", "p99")} == {k: sifir["omur_ortalamasi_bozunmasiz"][k] for k in ("p50", "p75", "p90", "p95", "p99")}
    # tek yıl (bozunma hariç) = 1. yıl satırı
    assert {k: s["tek_yil"][k] for k in ("p50", "p90", "p99")} == {k: s["satirlar"][0][k] for k in ("p50", "p90", "p99")} and s["tek_yil"]["bicim"] == "tek yıl (bozunma hariç)"
    assert s["bozunma_yuzde_yil"] == 0.5


def test_bankable_kaydi_ayni_islevden_ve_p_degeri_servisi_onu_birebir_uretir():
    """Bankable `bir_yil` / `n_yil` = aynı işlevin bozunmasız sonucu, kaydın kendi (yuvarlı) alanlarıyla."""
    r = bs.butce_uygula(YILLIK, 4.0)
    s1, ya, n = r["sigma_toplam"], r["bilesenler"]["yillar_arasi"], r["N_yil"]
    assert r["bir_yil"] == pdg.p_degerleri(r["p50_kwh"], s1)
    assert r["n_yil"] == pdg.p_degerleri(r["p50_kwh"], pdg.sigma_n(s1, ya, n))
    seri = pdg.yil_yil_seri(r["p50_kwh"], s1, 0.0, n, None, sigma_yillar_arasi=ya)     # P-değeri servisinin kayıttan okuduğu alanlarla, bozunma 0
    kantil = lambda d_: {k: d_[k] for k in ("p50", "p75", "p90", "p95", "p99")}   # noqa: E731
    assert kantil(seri["tek_yil"]) == r["bir_yil"] == kantil(seri["satirlar"][0])
    assert kantil(seri["omur_ortalamasi_bozunmasiz"]) == r["n_yil"] == kantil(seri["omur_ortalamasi"])
    # alan adları ve biçim aynı (geriye dönük uyumluluk)
    assert list(r["bir_yil"]) == list(r["n_yil"]) == ["p50", "p75", "p90", "p95", "p99"] and r["N_yil"] == 10
    assert r["p50_kwh"] == 7043 and r["n_yil"]["p90"] > r["bir_yil"]["p90"]
    # yuvarlı σ ile üretmenin etkisi en çok %0,006 (eski değer: yuvarlanmamış σ ile)
    b = bs.bb.butce_kur(float(YILLIK.mean()), YILLIK, 10, False, 0.0)
    for q in (75, 90, 95, 99):
        assert abs(r["bir_yil"][f"p{q}"] - b.p(q)) / b.p(q) < 2e-4 and abs(r["n_yil"][f"p{q}"] - b.p(q, True)) / b.p(q, True) < 2e-4
    k = bs.butce_uygula(YILLIK, 4.0, olcumle_kalibre=True, degradasyon_sigma_yil=0.004)
    assert k["n_yil"] == pdg.p_degerleri(k["p50_kwh"], pdg.sigma_n(k["sigma_toplam"], k["bilesenler"]["yillar_arasi"], k["N_yil"]))
    assert "p_degerleri(" in inspect.getsource(bs.butce_uygula) and "sigma_n(" in inspect.getsource(bs.butce_uygula)
    assert "b.p(q" not in inspect.getsource(bs.butce_uygula), "bankable kendi formülüyle P-değeri üretmez"


def _hesapla(monkeypatch, bk, bozunma=None, giris="2024-03-01", bugun=None):
    from datetime import date

    from pvquant.services import saglik_service
    monkeypatch.setattr(bs, "getir", lambda plant: bk)
    monkeypatch.setattr(saglik_service, "saglik", lambda t, p: {"bozunma_yuzde_yil": bozunma, "bozunma_ga": ([-1.1, -0.1] if bozunma else None)})
    monkeypatch.setattr(pdg, "_yillik_uretim", lambda t, p: pd.DataFrame({"yil": [], "kwh": [], "saat": []}))
    monkeypatch.setattr(pdg, "_aylik_pay", lambda t, p: None)
    return pdg.hesapla("t", {"id": "x", "params_json": ({"isletmeye_giris": giris} if giris else {})}, bugun=bugun or date(2026, 12, 27))


def test_p_degeri_yaniti_kartlarin_okudugu_alanlari_tasir(monkeypatch):
    bk = {"durum": "ok", **bs.butce_uygula(YILLIK * 70_000, 280_000.0), "gelir": {"tip": "sabit", "fiyat_tl_mwh": 2800.0, "p50_tl": 1.0, "p90_1yil_tl": 1.0, "p90_nyil_tl": 1.0}}
    r = _hesapla(monkeypatch, bk)
    assert r["durum"] == "ok" and r["n_yil"] == 10 and r["bozunma_yuzde_yil"] == 0.5 and r["bozunma_kaynak"].startswith("varsayılan")
    # kart = tablo satırı (aynı alan); bozunmasız değer bankable kaydıyla aynı sayı
    assert r["omur_ortalamasi"]["p90"] == round(sum(x["p50"] for x in r["satirlar"]) / 10 * (1 - 1.2816 * pdg.sigma_n(bk["sigma_toplam"], bk["bilesenler"]["yillar_arasi"], 10)), 0)
    assert {k: r["omur_ortalamasi_bozunmasiz"][k] for k in bk["n_yil"]} == bk["n_yil"]
    assert {k: r["tek_yil"][k] for k in bk["bir_yil"]} == bk["bir_yil"]
    # gelir: tarife fiyatı bankable kaydından; P90 ömür ortalaması bozunma dâhil sayıdan
    g = r["gelir"]
    assert g["tip"] == "sabit" and g["fiyat_tl_mwh"] == 2800.0 and g["n_yil"] == 10
    assert g["p50_tl"] == round(r["tek_yil"]["p50"] / 1000 * 2800.0, 0) and g["p90_1yil_tl"] == round(r["tek_yil"]["p90"] / 1000 * 2800.0, 0)
    assert g["p90_omur_ortalamasi_tl"] == round(r["omur_ortalamasi"]["p90"] / 1000 * 2800.0, 0) < g["p90_1yil_tl"] * 1.05
    assert "Finans raporu için bağımsız doğrulama gerekir." in r["not"], "korunan beyan"
    # ölçülmüş bozunma kartta kaynağıyla yazılır
    olc = _hesapla(monkeypatch, bk, bozunma=-0.6)
    assert olc["bozunma_yuzde_yil"] == 0.6 and olc["bozunma_kaynak"].startswith("ölçüm") and olc["omur_ortalamasi"]["p90"] < r["omur_ortalamasi"]["p90"]
    # tarife yoksa gelir alanı yok
    assert "gelir" not in _hesapla(monkeypatch, {k: v for k, v in bk.items() if k != "gelir"})


def test_omur_yili_ondan_fazlaysa_kart_ve_tablo_ayni_n(monkeypatch):
    """Santral 10 yıldan eskiyse tablo «Ömür ortalaması (N yıl)» der; kart aynı N'yi okur. Bozunmasız değer de aynı N ile."""
    bk = {"durum": "ok", **bs.butce_uygula(YILLIK * 70_000, 280_000.0)}
    r = _hesapla(monkeypatch, bk, giris="2013-01-01")
    assert r["n_yil"] == 14 and r["omur_ortalamasi"]["n_yil"] == 14 == r["omur_ortalamasi_bozunmasiz"]["n_yil"]
    assert r["omur_ortalamasi_bozunmasiz"]["p90"] == pdg.p_degerleri(bk["p50_kwh"], pdg.sigma_n(bk["sigma_toplam"], bk["bilesenler"]["yillar_arasi"], 14))["p90"]
    assert r["omur_ortalamasi_bozunmasiz"]["p90"] != bk["n_yil"]["p90"], "bankable kaydı 10 yıl içindir; kart 14 yılı okur"
