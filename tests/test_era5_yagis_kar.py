"""17.12.2026 — ERA5-Land yağış/kar (Kimber kirlenme / NREL kar girdisi): de-akümülasyon, birim/yağmur–kar ayrımı, eksik girdi,
zaman hizası, künye görünürlüğü, modelin gerçekten etkinleşmesi ve kapalı davranışın değişmemesi (FABLE_HANDOFF §43–§44).
SÖZLEŞME: ARCO tp/sf zaten saatlik de-akümüle (PUG 536218894) → istemci fark almaz (çift de-akümülasyon regresyonu)."""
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


def test_arco_saatlik_oldugu_gibi_alinir_artan_azalan_ve_kutle():
    """SÖZLEŞME (PUG 536218894 Tablo 2/8; CDS «(de-accumulated)»): ARCO tp/sf zaten saatlik → fark ALINMAZ, ilk saat NaN YAPILMAZ.
    Saatlik yağmur [2,3,1,4] mm → [2,3,1,4] mm, toplam 10 mm (çift de-akümülasyon regresyonu: fcdf4cd fark alsaydı [NaN,1,0,3] çıkardı)."""
    idx = _idx(4, "2025-03-10 05:00")
    tp = pd.Series([0.002, 0.003, 0.001, 0.004], index=idx); sf = pd.Series(0.0, index=idx)
    df = el.yagmur_ve_kar(el.saatlik_miktar(tp), el.saatlik_miktar(sf))
    assert list(df["precipitation"].round(6)) == [2.0, 3.0, 1.0, 4.0] and df["precipitation"].sum() == pytest.approx(10.0)
    azalan = pd.Series([0.004, 0.003, 0.002, 0.001], index=idx)                       # azalan saatlik seri: fark alınsaydı negatif → 0 olurdu
    assert list(el.saatlik_miktar(azalan).round(6)) == [0.004, 0.003, 0.002, 0.001]
    gurultu = pd.Series([0.001, -1e-9, 0.0, np.nan], index=idx)                        # gürültü 0'a; geçerli sıfır 0; NaN NaN
    h = el.saatlik_miktar(gurultu)
    assert h.iloc[1] == 0.0 and h.iloc[2] == 0.0 and np.isnan(h.iloc[3]) and h.iloc[0] == 0.001


def test_gece_yarisi_ozel_durum_yok_ve_gunluk_toplam_korunur():
    """00 ve 01 UTC adımları da olduğu gibi: 24 saatlik seri (23:00→22:00 ertesi gün) toplamı birebir korunur; hiçbir saat atılmaz."""
    idx = _idx(26, "2025-01-01 23:00")                                                 # 23, 00, 01, … → gece yarısı içeride
    tp = pd.Series(np.full(26, 0.0005), index=idx)                                     # her saat 0,5 mm
    h = el.saatlik_miktar(tp)
    assert h.notna().all() and h.iloc[1] == pytest.approx(0.0005) and h.iloc[2] == pytest.approx(0.0005)   # 00 UTC ve 01 UTC
    assert (h * 1000).sum() == pytest.approx(13.0)


def test_yagmur_ve_kar_birim_ve_ayrim():
    """tp/sf m su eşdeğeri → yağmur mm/saat = tp − sf (≥0); kar cm/saat = sf_mm × ρ_su/ρ_kar / 10 (ρ_kar=100 ⇒ 1 mm = 1 cm); NaN korunur."""
    idx = _idx(4)
    tp = pd.Series([0.002, 0.001, 0.0005, np.nan], index=idx)     # 2, 1, 0,5 mm
    sf = pd.Series([0.0, 0.001, 0.001, 0.0], index=idx)           # 0, 1, 1 mm su eşdeğeri
    df = el.yagmur_ve_kar(tp, sf)
    assert list(df["precipitation"].round(6)[:3]) == [2.0, 0.0, 0.0]            # 0,5−1 < 0 → 0 (donmuş yağış yağmur değildir)
    assert list(df["snowfall"].round(6)[:3]) == [0.0, 1.0, 1.0] and np.isnan(df["precipitation"].iloc[3])
    assert el.KAR_YOGUNLUGU_KG_M3 == 100.0 and df["snowfall"].iloc[1] == pytest.approx(1.0 * el.SU_YOGUNLUGU_KG_M3 / el.KAR_YOGUNLUGU_KG_M3 / 10)
    # kütle korunumu (tp ≥ sf olan saatlerde): yağmur_mm + sf_mm_we == tp_mm
    sf_mm = (sf * 1000).iloc[:2]; assert (df["precipitation"].iloc[:2] + sf_mm).sum() == pytest.approx((tp * 1000).iloc[:2].sum())


def test_oku_yagis_kar_netcdf_saatlik_girdi_ve_eksik_degisken(tmp_path):
    idx = _idx(25)
    tp = np.full(25, 0.0005); tp[0] = 0.0012; tp[3] = np.nan                           # saatlik ARCO: 00 UTC 1,2 mm (olduğu gibi), 03 UTC eksik
    sf = np.full(25, 0.0002); sf[0] = 0.0
    _nc(tmp_path / "yk.nc", idx, tp=tp, sf=sf)
    df = el.oku_yagis_kar(tmp_path / "yk.nc")
    assert df.index.tz is not None and list(df.columns) == ["precipitation", "snowfall"]
    assert df.index[0] == idx[0] - pd.Timedelta(hours=1)                                     # §48: aralık sonu → başı, tek kaydırma (−1 sa)
    assert df["precipitation"].iloc[0] == pytest.approx(1.2, abs=1e-3) and df["snowfall"].iloc[0] == 0.0      # ilk saat NaN değil, fark yok
    assert df["precipitation"].iloc[5] == pytest.approx(0.3, abs=1e-3) and df["snowfall"].iloc[5] == pytest.approx(0.2, abs=1e-3)
    assert np.isnan(df["precipitation"].iloc[3]) and df["snowfall"].iloc[3] == pytest.approx(0.2, abs=1e-3)  # eksik tp → yağmur NaN, kar korunur
    assert df.attrs["isleme_surumu"] == "arco-saatlik-v3" and df.attrs["damga_sozlesmesi"] == "aralik_basi" and df.attrs["kaydirma_saat"] == -1.0
    assert "fark alınmadı" in df.attrs["varsayim"] and "ρ_kar=100" in df.attrs["varsayim"]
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
    assert cagri == [(("total_precipitation", "snowfall"), el.DATASET)] and (tmp_path / "era5land_yk2_37.7_33.5_2025-01-01_2025-01-02.nc").exists()
    (tmp_path / "era5land_yk_37.7_33.5_2025-02-01_2025-02-02.nc").write_bytes(b"v1")       # v1 adı: dokunulmaz ve kullanılmaz
    el.yagis_kar_serisi(37.7, 33.5, "2025-02-01", "2025-02-02", dizin=tmp_path, key="x", url="u")
    assert len(cagri) == 2                                                               # v1 dosyası varken de yeni indirme (v2 adı)
    el.yagis_kar_serisi(37.7, 33.5, "2025-01-01", "2025-01-02", dizin=tmp_path, key="x", url="u")
    assert len(cagri) == 2 and "precipitation" in df and df["snowfall"].max() == 0.0     # önbellek (aynı aralık ikinci kez indirilmez)


def _md(n=48):
    from pvquant.io.meteo import MeteoData
    idx = _idx(n)
    return MeteoData(ghi=pd.Series(300.0, index=idx), temp_air=pd.Series(10.0, index=idx), wind_speed_10m=pd.Series(2.0, index=idx), relative_humidity=None,
                     cloud_cover=None, latitude=37.7, longitude=33.5, timezone="UTC", kaynak="cams", nwp_model="CAMS", kunye={"surum": "M1", "bilesenler": {}})


def test_yagis_kar_ekle_istenmedi_anahtarsiz_ve_hata_gorunur(monkeypatch):
    md = _md()
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02")
    assert r.precipitation is None and r.kunye["yagis_kar"]["durum"] == "istenmedi" and r.kunye["yagis_kar"]["kirlenme"]["durum"] == "istenmedi"
    monkeypatch.setattr("pvquant.config.get_settings", lambda: SimpleNamespace(cds_key=None, cds_url="u"))
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02", kirlenme=True)
    assert r.precipitation is None and r.kunye["yagis_kar"]["durum"] == "girdi_yok" and "CDS" in r.kunye["yagis_kar"]["neden"]
    assert r.kunye["yagis_kar"]["kirlenme"]["durum"] == "girdi_yok" and r.kunye["yagis_kar"]["kar"]["durum"] == "istenmedi"
    monkeypatch.setattr("pvquant.config.get_settings", lambda: SimpleNamespace(cds_key="k", cds_url="u"))
    monkeypatch.setattr(el, "yagis_kar_serisi", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("CDS kuyruk")))
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02", kirlenme=True, kar=True)
    assert r.precipitation is None and r.kunye["yagis_kar"]["durum"] == "girdi_yok" and "CDS kuyruk" in r.kunye["yagis_kar"]["neden"]
    assert md.precipitation is None and "yagis_kar" not in md.kunye                      # girdi çerçevesi değişmedi (frozen)


def test_yagis_kar_ekle_hizalama_eksik_sifir_degil_model_basina_dogrulama(monkeypatch):
    md = _md(48)
    monkeypatch.setattr("pvquant.config.get_settings", lambda: SimpleNamespace(cds_key="k", cds_url="u"))
    monkeypatch.setattr("pvquant.io.arsiv_isinim._yedek_dizin", lambda ad: "/tmp/yok")
    idx = _idx(24)                                                                        # yalnız ilk gün → ikinci gün eksik
    df = pd.DataFrame({"precipitation": [0.0] * 23 + [3.0], "snowfall": [np.nan] * 24}, index=idx)   # kar girdisi tamamen eksik
    df.attrs.update(varsayim="v", isleme_surumu="arco-saatlik-v3", damga_sozlesmesi="aralik_basi", kar_yogunlugu_kg_m3=100.0)
    monkeypatch.setattr(el, "yagis_kar_serisi", lambda *a, **k: df)
    r = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02", kirlenme=True, kar=True)
    y = r.precipitation
    assert len(y) == 48 and y.iloc[23] == 3.0 and y.iloc[0] == 0.0 and np.isnan(y.iloc[30])   # geçerli sıfır korunur; 2. gün NaN (eksik ≠ sıfır)
    k = r.kunye["yagis_kar"]
    assert k["durum"] == "aktif" and k["aktif_modeller"] == ["kirlenme"] and k["kaynak"] == "era5_land" and k["isleme_surumu"] == "arco-saatlik-v3"
    assert k["damga_sozlesmesi"] == "aralik_basi" and k["kar_yogunlugu_kg_m3"] == 100.0 and k["tetik_esigi_cm_saat"] == 1.0
    assert k["kirlenme"] == {"istenen": True, "durum": "aktif", "kapsama": pytest.approx(0.5), "toplam": 3.0}
    assert k["kar"]["durum"] == "girdi_yok" and r.snowfall is None                        # kar istendi ama girdisi yok → seri eklenmez, künye söyler
    r2 = mm.yagis_kar_ekle(md, 37.7, 33.5, "2025-01-01", "2025-01-02", kar=True)          # yalnız kar istendi, yağmur var ama istenmedi
    assert r2.precipitation is None and r2.kunye["yagis_kar"]["durum"] == "girdi_yok" and r2.kunye["yagis_kar"]["kirlenme"]["durum"] == "istenmedi"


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
    monkeypatch.setattr(mm, "yagis_kar_ekle", lambda md, lat, lon, s, e, kirlenme=False, kar=False: cagri.append((kirlenme, kar)) or md)
    md = _md()
    for sm, km in (("none", "none"), ("kimber", "none"), ("none", "nrel")):
        monkeypatch.setattr(cs, "_plant_spec", lambda p, sm=sm, km=km: SimpleNamespace(soiling_model=sm, kar_model=km))
        cs._yagis_kar(md, {"lat": 37.7, "lon": 33.5}, "2025-01-01", "2025-01-02")
    assert cagri == [(False, False), (True, False), (False, True)]
    assert cs._yagis_kar(None, {}, "a", "b") is None                                      # None/künyesiz çerçeve dokunulmaz
