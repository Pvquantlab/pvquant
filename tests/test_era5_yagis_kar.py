"""17.12.2026 — ERA5-Land yağış/kar (Kimber kirlenme / NREL kar girdisi): de-akümülasyon, birim/yağmur–kar ayrımı, eksik girdi,
zaman hizası, künye görünürlüğü, modelin gerçekten etkinleşmesi ve kapalı davranışın değişmemesi (FABLE_HANDOFF §43)."""
from __future__ import annotations

import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.kaynak import era5_land as el
from pvquant.io import meteo_motoru as mm
from tests.test_era5_land import _nc


def _idx(n=48, bas="2025-01-01 00:00"):
    return pd.date_range(bas, periods=n, freq="h", tz="UTC")


def test_de_akumule_gunluk_birikim_ve_01utc_kurali():
    """00 UTC adımı = önceki günün 24 s toplamı; 01 UTC = ham; diğerleri fark; ilk adım (00 UTC, fark yok) NaN; gürültü 0'a kırpılır."""
    idx = _idx(27)                                   # 00 UTC … ertesi gün 02 UTC
    ham = np.zeros(27); ham[1:24] = np.cumsum([0.001] * 23)       # gün 1: her saat 1 mm birikim (01→23 UTC)
    ham[24] = 0.0238                                 # 00 UTC (gün 2 adımı) = gün 1 toplamı 24 mm → 23→00 saati 0,8 mm (0,0238−0,023)
    ham[25], ham[26] = 0.002, 0.0019999             # 01 UTC ham 2 mm; 02 UTC fark −0,0000001 → 0 (kırpma)
    s = pd.Series(ham, index=idx)
    h = el.de_akumule(s)
    assert np.isnan(h.iloc[0]) and h.iloc[1] == pytest.approx(0.001) and h.iloc[5] == pytest.approx(0.001)
    assert h.iloc[24] == pytest.approx(0.0008) and h.iloc[25] == pytest.approx(0.002) and h.iloc[26] == 0.0


def test_yagmur_ve_kar_birim_ve_ayrim():
    """tp/sf m su eşdeğeri → yağmur mm/saat = tp − sf (≥0); kar cm/saat = sf_mm × ρ_su/ρ_kar / 10 (ρ_kar=100 ⇒ 1 mm = 1 cm); NaN korunur."""
    idx = _idx(4)
    tp = pd.Series([0.002, 0.001, 0.0005, np.nan], index=idx)     # 2, 1, 0,5 mm
    sf = pd.Series([0.0, 0.001, 0.001, 0.0], index=idx)           # 0, 1, 1 mm su eşdeğeri
    df = el.yagmur_ve_kar(tp, sf)
    assert list(df["precipitation"].round(6)[:3]) == [2.0, 0.0, 0.0]            # 0,5−1 < 0 → 0 (donmuş yağış yağmur değildir)
    assert list(df["snowfall"].round(6)[:3]) == [0.0, 1.0, 1.0] and np.isnan(df["precipitation"].iloc[3])
    assert el.KAR_YOGUNLUGU_KG_M3 == 100.0 and df["snowfall"].iloc[1] == pytest.approx(1.0 * el.SU_YOGUNLUGU_KG_M3 / el.KAR_YOGUNLUGU_KG_M3 / 10)


def test_oku_yagis_kar_netcdf_ve_eksik_degisken(tmp_path):
    idx = _idx(25)
    tp = np.concatenate([[0.0], np.cumsum([0.0005] * 23), [0.0115]]); sf = np.concatenate([[0.0], np.cumsum([0.0002] * 23), [0.0046]])
    _nc(tmp_path / "yk.nc", idx, tp=tp, sf=sf)
    df = el.oku_yagis_kar(tmp_path / "yk.nc")
    assert df.index.tz is not None and list(df.columns) == ["precipitation", "snowfall"]
    assert df["precipitation"].iloc[5] == pytest.approx(0.3) and df["snowfall"].iloc[5] == pytest.approx(0.2)   # 0,5 mm tp − 0,2 mm sf; 0,2 mm → 0,2 cm
    assert "ρ_kar=100" in df.attrs["varsayim"] and df.attrs["kaynak"] == "era5_land"
    _nc(tmp_path / "eksik.nc", idx, tp=tp)
    with pytest.raises(ValueError, match="sf"):
        el.oku_yagis_kar(tmp_path / "eksik.nc")


def test_yagis_kar_serisi_ayri_onbellek_anahtari_ve_istek(tmp_path, monkeypatch):
    cagri = []
    def sahte_indir(hedef, lat, lon, start, end, degiskenler=el.DEGISKENLER, url=None, key=None, dataset=el.DATASET):
        cagri.append((degiskenler, dataset)); idx = _idx(25)
        _nc(hedef, idx, tp=np.linspace(0, 0.024, 25), sf=np.zeros(25)); return hedef
    monkeypatch.setattr(el, "indir", sahte_indir)
    df = el.yagis_kar_serisi(37.7, 33.5, "2025-01-01", "2025-01-02", dizin=tmp_path, key="x", url="u")
    assert cagri == [(("total_precipitation", "snowfall"), el.DATASET)] and (tmp_path / "era5land_yk_37.7_33.5_2025-01-01_2025-01-02.nc").exists()
    el.yagis_kar_serisi(37.7, 33.5, "2025-01-01", "2025-01-02", dizin=tmp_path, key="x", url="u")
    assert len(cagri) == 1 and "precipitation" in df and df["snowfall"].max() == 0.0     # önbellek; sıcaklık önbelleğiyle çakışmaz


def _md(n=48):
    from pvquant.io.meteo import MeteoData
    idx = _idx(n)
    return MeteoData(ghi=pd.Series(300.0, index=idx), temp_air=pd.Series(10.0, index=idx), wind_speed_10m=pd.Series(2.0, index=idx), relative_humidity=None,
                     cloud_cover=None, latitude=37.7, longitude=33.5, timezone="UTC", kaynak="cams", nwp_model="CAMS", kunye={"surum": "M1", "bilesenler": {}})


def test_yagis_kar_ekle_istenmedi_anahtarsiz_ve_hata_gorunur(monkeypatch):
    md = _md()
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02", istenen=False)
    assert r.precipitation is None and r.kunye["yagis_kar"] == {"istenen": False, "durum": "istenmedi", "kaynak": None}
    monkeypatch.setattr("pvquant.config.get_settings", lambda: SimpleNamespace(cds_key=None, cds_url="u"))
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02")
    assert r.precipitation is None and r.kunye["yagis_kar"]["durum"] == "girdi_yok" and "CDS" in r.kunye["yagis_kar"]["neden"]
    monkeypatch.setattr("pvquant.config.get_settings", lambda: SimpleNamespace(cds_key="k", cds_url="u"))
    monkeypatch.setattr(el, "yagis_kar_serisi", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("CDS kuyruk")))
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02")
    assert r.precipitation is None and r.kunye["yagis_kar"]["durum"] == "girdi_yok" and "CDS kuyruk" in r.kunye["yagis_kar"]["neden"]
    assert md.precipitation is None and "yagis_kar" not in md.kunye                      # girdi çerçevesi değişmedi (frozen)


def test_yagis_kar_ekle_hizalama_eksik_sifir_degil_ve_kunye(monkeypatch):
    md = _md(48)
    monkeypatch.setattr("pvquant.config.get_settings", lambda: SimpleNamespace(cds_key="k", cds_url="u"))
    monkeypatch.setattr("pvquant.io.arsiv_isinim._yedek_dizin", lambda ad: "/tmp/yok")
    idx = _idx(24)                                                                        # yalnız ilk gün → ikinci gün eksik
    df = pd.DataFrame({"precipitation": [0.0] * 23 + [3.0], "snowfall": [0.0] * 24}, index=idx); df.attrs["varsayim"] = "v"
    monkeypatch.setattr(el, "yagis_kar_serisi", lambda *a, **k: df)
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02")
    y = r.precipitation
    assert len(y) == 48 and y.iloc[23] == 3.0 and y.iloc[0] == 0.0 and np.isnan(y.iloc[30])   # 2. gün NaN (eksik ≠ sıfır)
    k = r.kunye["yagis_kar"]
    assert k["durum"] == "aktif" and k["kaynak"] == "era5_land" and k["kapsama_yagis"] == pytest.approx(0.5) and k["yagis_toplam_mm"] == 3.0 and k["varsayim"] == "v"


def _poa(idx):
    from pvquant.pipeline import forecast as fc
    g = pd.Series(500.0, index=idx, name="poa_global")
    return fc, fc.irradiance.POAComponents(global_=g, beam=g * 0.7, sky_diffuse=g * 0.25, ground_diffuse=g * 0.05, aoi=pd.Series(30.0, index=idx))


def test_model_etkinlesme_ve_kapali_davranis_degismez():
    idx = _idx(24 * 20)
    fc, poa = _poa(idx)
    kapali = SimpleNamespace(soiling_model="none", kar_model="none", soiling_temizleme_mm=6.0, soiling_gunluk_kayip=0.0015, soiling_baslangic=0.0, tilt=25.0)
    acik = SimpleNamespace(soiling_model="kimber", kar_model="nrel", soiling_temizleme_mm=6.0, soiling_gunluk_kayip=0.01, soiling_baslangic=0.0, tilt=25.0)
    kuru = SimpleNamespace(precipitation=pd.Series(0.0, index=idx), snowfall=pd.Series(0.0, index=idx), temp_air=pd.Series(10.0, index=idx))
    yok = SimpleNamespace(precipitation=None, snowfall=None, temp_air=pd.Series(10.0, index=idx))
    assert np.allclose(fc._apply_kirlenme(poa, kapali, kuru).global_, poa.global_)        # modeller kapalı → birebir aynı
    assert np.allclose(fc._apply_kirlenme(poa, acik, yok).global_, poa.global_)           # istendi ama girdi yok → pasif (künye girdi_yok bunu söyler)
    y = fc._apply_kirlenme(poa, acik, kuru).global_
    assert y.iloc[-1] < poa.global_.iloc[-1] * 0.9 and y.iloc[-1] >= poa.global_.iloc[-1] * 0.7   # 20 kuru gün × %1 → birikimli kirlenme, 0,7 tabanı
    karli = SimpleNamespace(precipitation=pd.Series(0.0, index=idx), snowfall=pd.Series([5.0] * 24 + [0.0] * (len(idx) - 24), index=idx), temp_air=pd.Series(-3.0, index=idx))
    k = fc._apply_kirlenme(poa, SimpleNamespace(soiling_model="none", kar_model="nrel", soiling_temizleme_mm=6.0, soiling_gunluk_kayip=0.0015, soiling_baslangic=0.0, tilt=25.0), karli).global_
    assert k.iloc[5] < poa.global_.iloc[5]                                               # kar örtüsü ilk gün POA'yı düşürür


def test_calib_meteo_kancasi_spec_e_gore(monkeypatch):
    from pvquant.services import calib_service as cs
    cagri = []
    monkeypatch.setattr(mm, "yagis_kar_ekle", lambda md, lat, lon, s, e, istenen=True: cagri.append(istenen) or md)
    md = _md()
    monkeypatch.setattr(cs, "_plant_spec", lambda p: SimpleNamespace(soiling_model="none", kar_model="none"))
    cs._yagis_kar(md, {"lat": 37.7, "lon": 33.5}, "2025-01-01", "2025-01-02")
    monkeypatch.setattr(cs, "_plant_spec", lambda p: SimpleNamespace(soiling_model="kimber", kar_model="none"))
    cs._yagis_kar(md, {"lat": 37.7, "lon": 33.5}, "2025-01-01", "2025-01-02")
    assert cagri == [False, True]
    assert cs._yagis_kar(None, {}, "a", "b") is None                                      # None/künyesiz çerçeve dokunulmaz
