"""17.12.2026 (FABLE_HANDOFF §48) — ERA5-Land tp/sf damgası aralık SONU → PVQuant aralık BAŞI (tek kaydırma), `_birikim_hizala` aynı sözleşme
(1 sa / 15 dk / 5 dk), gün/yıl sınırı kapsamı, eksik aralık, kütle korunumu, künye (sözleşme/ρ/eşik), kapalı model davranışı değişmez."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.kaynak import era5_land as el
from pvquant.ext.tahmin import kirlenme as kr
from pvquant.io import meteo_motoru as mm
from pvquant.io.meteo import MeteoData
from pvquant.pipeline.forecast import PlantSpec, forecast_7day
from pvquant.pipeline.utils import _align_meteo_to_scada, _birikim_hizala
from tests.test_era5_land import _nc


def test_oku_yil_siniri_tek_kaydirma_ve_kutle(tmp_path):
    """Ham damgalar 2025-01-01 00:00 … 2025-01-02 00:00 (aralık sonu) → çıktı 2024-12-31 23:00 … 2025-01-01 23:00 (aralık başı); kütle aynı; NaN korunur."""
    idx = pd.date_range("2025-01-01 00:00", periods=25, freq="h", tz="UTC")
    tp = np.full(25, 0.001); tp[0] = 0.0024; tp[7] = np.nan; sf = np.zeros(25)
    _nc(tmp_path / "yil.nc", idx, tp=tp, sf=sf)
    df = el.oku_yagis_kar(tmp_path / "yil.nc")
    assert df.index[0] == pd.Timestamp("2024-12-31 23:00", tz="UTC") and df.index[-1] == pd.Timestamp("2025-01-01 23:00", tz="UTC")
    assert df["precipitation"].iloc[0] == pytest.approx(2.4, abs=1e-3)                        # 01.01 00 UTC damgalı (31.12 23–24) toplamı → 31.12 23:00
    assert np.isnan(df["precipitation"].iloc[7]) and df["precipitation"].sum() == pytest.approx(np.nansum(tp) * 1000, abs=1e-3)
    assert df.attrs["damga_sozlesmesi"] == "aralik_basi" and df.attrs["ham_damga"] == "aralik_sonu" and df.attrs["kaydirma_saat"] == -1.0
    assert df.attrs["kar_yogunlugu_kg_m3"] == 100.0 and df.attrs["isleme_surumu"] == "arco-saatlik-v3"
    assert df.index.tz is not None and str(df.index.tz) == "UTC"


def test_yagis_kar_serisi_tarih_siniri_kapsami(tmp_path, monkeypatch):
    """İstek a..b; aralık başı etiketiyle çıktı a 00:00'dan başlar, b 22:00'de biter (b 23:00 ertesi günün 00 UTC damgasını gerektirir) — kayıp değil, kapsam sınırı."""
    def sahte_indir(hedef, lat, lon, start, end, degiskenler=el.DEGISKENLER, url=None, key=None, dataset=el.DATASET):
        idx = pd.date_range(f"{start} 00:00", f"{end} 23:00", freq="h", tz="UTC")
        _nc(hedef, idx, tp=np.full(len(idx), 0.001), sf=np.zeros(len(idx))); return hedef
    monkeypatch.setattr(el, "indir", sahte_indir)
    df = el.yagis_kar_serisi(37.7, 33.5, "2025-01-01", "2025-01-02", dizin=tmp_path, key="x", url="u")
    assert df.index[0] == pd.Timestamp("2025-01-01 00:00", tz="UTC") and df.index[-1] == pd.Timestamp("2025-01-02 22:00", tz="UTC")
    assert len(df) == 47 and np.allclose(df["precipitation"].values, 1.0)
    assert (tmp_path / "era5land_yk2_37.7_33.5_2025-01-01_2025-01-02.nc").exists()            # ham önbellek adı aynı (ham sözleşme değişmedi)


def test_ikinci_kaydirma_yok_motor_kunyesi(monkeypatch):
    """yagis_kar_ekle seriyi olduğu gibi hizalar (kaydırmaz) ve sözleşme/ρ/eşik künyesini taşır."""
    idx = pd.date_range("2025-02-01", periods=48, freq="h", tz="UTC")
    md = MeteoData(ghi=pd.Series(300.0, index=idx), temp_air=pd.Series(1.0, index=idx), wind_speed_10m=pd.Series(2.0, index=idx), relative_humidity=None,
                   cloud_cover=None, latitude=37.7, longitude=33.5, timezone="UTC", kaynak="cams", nwp_model="CAMS", kunye={"bilesenler": {}})
    df = pd.DataFrame({"precipitation": 0.0, "snowfall": 0.0}, index=idx); df.loc[idx[10], "precipitation"] = 3.0; df.loc[idx[20], "snowfall"] = 1.5
    df.attrs.update(isleme_surumu="arco-saatlik-v3", damga_sozlesmesi="aralik_basi", ham_damga="aralik_sonu", kaydirma_saat=-1.0, kar_yogunlugu_kg_m3=100.0, varsayim="v")
    monkeypatch.setattr("pvquant.config.get_settings", lambda: __import__("types").SimpleNamespace(cds_key="k", cds_url="u"))
    monkeypatch.setattr("pvquant.io.arsiv_isinim._yedek_dizin", lambda ad: "/tmp/yok")
    monkeypatch.setattr(el, "yagis_kar_serisi", lambda *a, **k: df)
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-02-01", "2025-02-02", kirlenme=True, kar=True)
    assert r.precipitation.loc[idx[10]] == 3.0 and r.snowfall.loc[idx[20]] == 1.5 and r.precipitation.loc[idx[9]] == 0.0   # kaydırılmadı
    k = r.kunye["yagis_kar"]
    assert k["damga_sozlesmesi"] == "aralik_basi" and k["ham_damga"] == "aralik_sonu" and k["kaydirma_saat"] == -1.0
    assert k["kar_yogunlugu_kg_m3"] == 100.0 and k["tetik_esigi_cm_saat"] == kr.TETIK_ESIGI_CM_SAAT == 1.0 and el.KAR_YOGUNLUGU_KG_M3 == 100.0


@pytest.mark.parametrize("hedef_freq,kat", [("15min", 4), ("5min", 12)])
def test_birikim_hizala_alt_saatlik_dagitim_ve_gece_yarisi(hedef_freq, kat):
    """Saatlik (aralık başı) → 15 dk / 5 dk: her alt adım v/kat, kendi saatinde; gece yarısı ve yıl sınırı adımı da aynı kural; kütle korunur."""
    src = pd.Series([1.2, 0.0, 2.4, np.nan, 0.6], index=pd.date_range("2025-12-31 22:00", periods=5, freq="h", tz="UTC"))
    tgt = pd.date_range("2025-12-31 22:00", "2026-01-01 02:55", freq=hedef_freq, tz="UTC")
    h = _birikim_hizala(src, tgt)
    assert np.allclose(h.loc["2025-12-31 22:00":"2025-12-31 22:59"].values, 1.2 / kat) and (h.loc["2025-12-31 23:00":"2025-12-31 23:59"] == 0.0).all()
    assert np.allclose(h.loc["2026-01-01 00:00":"2026-01-01 00:59"].values, 2.4 / kat)      # gece yarısı / yıl sınırı: 00:00 damgası [00, 01) kendi saatinde
    assert h.loc["2026-01-01 01:00":"2026-01-01 01:59"].isna().all()                        # eksik saat → NaN alt adımlar
    assert np.allclose(h.loc["2026-01-01 02:00":"2026-01-01 02:59"].values, 0.6 / kat)
    assert h.sum() == pytest.approx(4.2) and h.notna().sum() == 4 * kat


def test_birikim_hizala_5dk_den_saatlige_toplam_ve_eksik():
    src = pd.Series(0.1, index=pd.date_range("2025-06-01 00:00", periods=36, freq="5min", tz="UTC")); src.iloc[15] = np.nan
    tgt = pd.date_range("2025-06-01 00:00", periods=4, freq="h", tz="UTC")
    h = _birikim_hizala(src, tgt)
    assert h.iloc[0] == pytest.approx(1.2) and np.isnan(h.iloc[1]) and h.iloc[2] == pytest.approx(1.2) and np.isnan(h.iloc[3])   # [T, T+1h); NaN'lı pencere NaN; kaynak yok NaN


def test_align_sozlesme_kunyeye_yazilir_ve_kapali_model_birebir():
    idx = pd.date_range("2026-01-10", periods=24 * 6, freq="h", tz="UTC")
    g = np.clip(np.sin((np.asarray(idx.hour) - 5) / 12 * np.pi), 0, None)
    pr = pd.Series(0.0, index=idx); pr.iloc[30:33] = 4.0
    md = MeteoData(ghi=pd.Series(600 * g, index=idx), temp_air=pd.Series(5.0, index=idx), wind_speed_10m=pd.Series(2.0, index=idx), relative_humidity=None,
                   cloud_cover=None, latitude=37.87, longitude=32.49, timezone="UTC", precipitation=pr, snowfall=pr * 0.0,
                   kunye={"yagis_kar": {"damga_sozlesmesi": "aralik_basi"}})
    tgt = pd.date_range(idx[0], idx[-1], freq="15min", tz="UTC")
    a = _align_meteo_to_scada(md, tgt)
    assert a.kunye["yagis_kar"]["damga_sozlesmesi"] == "aralik_basi" and a.kunye["hizalama"]["birikim"] == "oransal_dagitim"
    assert a.precipitation.loc[idx[30]:idx[30] + pd.Timedelta(minutes=45)].sum() == pytest.approx(4.0)
    spec = PlantSpec(p_nom_kwp=1000.0, latitude=37.87, longitude=32.49, tilt=25.0, azimuth=180.0)       # modeller kapalı
    kapali = forecast_7day(md, spec).hourly["p_ac_kw"]
    md_yok = MeteoData(**{**md.__dict__, "precipitation": None, "snowfall": None, "kunye": None})
    pd.testing.assert_series_equal(kapali, forecast_7day(md_yok, spec).hourly["p_ac_kw"], check_names=False)
