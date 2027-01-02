"""B1 (v2674, 01.12.2026) — Mod B paket B1: ham fizik referansı (Mod A eşdeğeri), karne mod/kalibrasyon kırılımı, A/B eşleşmiş kıyas.
Çekirdek formül değişmez; yalnız yeni kolon/alanlar ve kırılımlar. Veri uydurulmaz: kalibrasyon yoksa ham = kalibre fizik, mod yoksa boş."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from pvquant.io.meteo import MeteoData
from pvquant.services import bagimsiz_dogrulama_service as bd
from pvquant.services import ensemble_service as es
from pvquant.services import forecast_service as fs
from pvquant.services import olcum_uygunluk_service as ou

PLANT = {"id": "b1-ges", "name": "B1 GES", "capacity_kwp": 1000.0, "ac_limit_kw": 900.0, "lat": 37.9, "lon": 32.5,
         "tz": "Europe/Istanbul", "tilt": 25.0, "azimuth": 180.0, "panel_tech": "mono", "params_json": {}}


def _meteo(gun: int = 2) -> MeteoData:
    ix = pd.date_range("2026-06-21", periods=gun * 24, freq="h", tz="UTC")
    saat = np.arange(len(ix)) % 24
    ghi = np.clip(900.0 * np.sin(np.pi * (saat - 3.5) / 13.0), 0, None)
    temp = 18.0 + 10.0 * np.sin(np.pi * (saat - 6) / 12.0)
    return MeteoData(ghi=pd.Series(ghi, index=ix), temp_air=pd.Series(temp, index=ix), wind_speed_10m=pd.Series(2.5, index=ix),
                     relative_humidity=pd.Series(50.0, index=ix), cloud_cover=pd.Series(20.0, index=ix),
                     latitude=PLANT["lat"], longitude=PLANT["lon"], timezone="UTC", kaynak="acik-nwp", nwp_model="b1-test",
                     kosu_zamani=pd.Timestamp("2026-06-20 18:00", tz="UTC"))


@pytest.fixture()
def bant_yok(monkeypatch):
    monkeypatch.setattr(es, "bant_hesapla", lambda plant, spec, meteo, h, uyeler: (None, {"kaynak": "model", "not": "test"}))


def test_ham_fizik_kalibrasyonla_ayri_kalibrasyonsuz_esit(bant_yok):
    simdi = pd.Timestamp("2026-06-21 00:00", tz="UTC")
    b = fs.tahmin_uret(PLANT, _meteo(), fs.TahminGirdisi(mode="B", kalibrasyon_id="k1", kalibrasyon_params={"eta_bos": 0.80, "bg": 0.10}), simdi=simdi)
    a = fs.tahmin_uret(PLANT, _meteo(), fs.TahminGirdisi(mode="A"), simdi=simdi)
    assert "ham_fizik_kw" in b.h.columns and b.ham_fizik_ayri is True and a.ham_fizik_ayri is False
    gunduz = b.h["physics_kw"] > 1.0
    # kalibre fizik (η 0,80) < ham fizik (η varsayılan) — ham referans kalibrasyondan bağımsız
    assert float(b.h.loc[gunduz, "ham_fizik_kw"].sum()) > float(b.h.loc[gunduz, "physics_kw"].sum())
    # ham fizik = Mod A koşusunun fiziği (aynı meteo, aynı santral) ve Mod A'da ham ≡ kalibre fizik
    pd.testing.assert_series_equal(b.h["ham_fizik_kw"], a.h["physics_kw"], check_names=False, rtol=1e-9)
    pd.testing.assert_series_equal(a.h["ham_fizik_kw"], a.h["physics_kw"], check_names=False)
    # physics_kw anlamı değişmedi: p50 ile aynı (katman öncesi, A/B'de)
    pd.testing.assert_series_equal(b.h["physics_kw"], b.h["p50_kw"], check_names=False)


def _sentetik(gun: int = 30):
    rng = np.random.default_rng(7)
    bas_g, bit_g = date(2026, 9, 1), date(2026, 10, 1)
    iz = ou.saat_izgarasi(pd.Timestamp(bas_g, tz="Europe/Istanbul").tz_convert("UTC"), pd.Timestamp(bit_g, tz="Europe/Istanbul").tz_convert("UTC"))
    saat = iz.tz_convert("Europe/Istanbul").hour
    y = pd.Series(np.clip(np.sin(np.pi * (saat - 5) / 14), 0, None) * 800 * rng.uniform(0.5, 1.0, size=len(iz)), index=iz)
    olcum = pd.DataFrame({"power_kw": y.values, "energy_kwh": y.values, "flag": "valid", "kirpma": False, "kapsama_dk": 60}, index=iz)
    saatler = ou.siniflandir(iz, olcum, {})
    rows = []
    for g in pd.date_range(bas_g - pd.Timedelta(days=1), bit_g, freq="D"):
        ra = pd.Timestamp(g, tz="UTC") + pd.Timedelta(hours=3)
        mod = "A" if g.day < 16 else "B"
        for t in pd.date_range(ra.floor("h") + pd.Timedelta(hours=1), ra.floor("h") + pd.Timedelta(hours=48), freq="h"):
            yt = float(y.get(t, 0.0))
            p50 = max(0.0, yt * (1.05 + rng.normal(0, 0.05)))
            rows.append({"ts_utc": t, "run_at": ra, "run_id": f"r{g.date()}", "p50_kw": p50, "p10_kw": p50 * 0.8, "p90_kw": p50 * 1.25,
                         "physics_kw": p50, "ham_fizik_kw": (max(0.0, yt * 1.30) if mod == "B" else p50), "model": "barhdadi_bennis", "meteo_source": "acik-nwp", "etiket": "yayin"})
    tahmin = pd.DataFrame(rows)
    kosular = tahmin.drop_duplicates("run_id")[["run_id", "run_at", "model", "meteo_source", "etiket"]].copy()
    kosular["mode"] = ["A" if pd.Timestamp(r).day < 16 else "B" for r in kosular["run_at"]]
    kosular["kalibrasyon_id"] = [None if m == "A" else "k1" for m in kosular["mode"]]
    kosular["yazilim_surumu"] = "v-test"
    kosular["nwp_kosu_zamani"] = pd.NaT
    return tahmin, saatler, y, kosular, bas_g, bit_g


def test_dogrulama_mod_kirilimi_ve_ham_fizik_ab():
    tahmin, saatler, _y, kosular, bas_g, bit_g = _sentetik()
    s = bd.hesapla_saf(tahmin, saatler, ou.dokum(saatler), PLANT, bas_g, bit_g, "program", "scada", None, kosular)
    ref = s["referans"]
    assert ref["fizik"]["wmape"] is not None and ref["ham_fizik"]["wmape"] is not None
    assert ref["ham_fizik"]["wmape"] > ref["fizik"]["wmape"] and ref["ham_fizik"]["beceri_pct"] > 0 and ref["ham_fizik"]["sonuc"] == "model daha iyi"
    assert ref["ham_fizik"]["kova"] and ref["ham_fizik"]["kova"][0]["kova"] == "program" and ref["ham_fizik"]["kova"][0]["beceri_pct"] > 0
    mod = {m["kesit"]: m for m in s["kesit"]["mod"]}
    assert set(mod) == {"A", "B"} and mod["B"]["kalibrasyon_id"] == ["k1"] and mod["A"]["kalibrasyon_id"] == []
    assert mod["A"]["n_saat"] + mod["B"]["n_saat"] == s["metrik"]["n_saat"]
    # eski koşu: ham fizik yok → referans yazılmaz (uydurma yok); kosular modsuz → kesit boş
    t2 = tahmin.drop(columns=["ham_fizik_kw"])
    s2 = bd.hesapla_saf(t2, saatler, ou.dokum(saatler), PLANT, bas_g, bit_g, "program", "scada", None, kosular.drop(columns=["mode"]))
    assert "ham_fizik" not in s2["referans"] and s2["kesit"]["mod"] == []


def test_skill_mod_kunyesi_ekle():
    from apps.worker.main import mod_kunyesi_ekle
    df = pd.DataFrame({"gun": [date(2026, 12, 1)] * 4 + [date(2026, 12, 2)] * 2, "kova": ["0-24"] * 2 + ["gun_ici"] * 2 + ["0-24"] * 2,
                       "mode": ["B", "B", "A", "B", "A", "A"], "kalibrasyon_id": ["k1", "k1", None, "k1", None, None]})
    satirlar = [{"t": "t", "p": "p", "g": date(2026, 12, 1), "k": "0-24"}, {"t": "t", "p": "p", "g": date(2026, 12, 1), "k": "gun_ici"},
                {"t": "t", "p": "p", "g": date(2026, 12, 2), "k": "0-24"}, {"t": "t", "p": "p", "g": date(2026, 12, 3), "k": "0-24"}]
    out = mod_kunyesi_ekle(satirlar, df)
    assert out[0]["md"] == "B" and out[0]["kid"] == "k1" and out[0]["mk"] is False
    assert out[1]["md"] is None and out[1]["kid"] is None and out[1]["mk"] is True      # A+B karışık → gizlenmez
    assert out[2]["md"] == "A" and out[2]["kid"] is None and out[2]["mk"] is False
    assert out[3]["md"] is None and out[3]["mk"] is False                               # eşleşme yok → bilinmiyor
    eski = mod_kunyesi_ekle(satirlar[:1], df.drop(columns=["mode"]))
    assert eski[0]["md"] is None and eski[0]["mk"] is False
