"""17.12.2026 (FABLE_HANDOFF §46) — kalibrasyon/tahmin kayıp tutarlılığı ve izleyici kar kayması.
Kök nedenler (Tur 1c §45): `_align_meteo_to_scada` yağış/kar/künyeyi düşürüyordu → kalibrasyon içindeki forecast_7day kirlenme/kar çarpanını
görmüyordu (η kayıpsız uyduruluyor, tahmin kayıplı → saf aşağı kaydırma); kar modeli izleyicide sabit plant.tilt=0 alıyordu (kayma yok)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.io.meteo import MeteoData
from pvquant.pipeline import forecast as fc
from pvquant.pipeline.forecast import PlantSpec, forecast_7day
from pvquant.pipeline.utils import _align_meteo_to_scada, _birikim_hizala


def _idx(n, freq="h", bas="2026-01-10"):
    return pd.date_range(bas, periods=n, freq=freq, tz="UTC")


def _meteo(n_gun=12, yagis=True, kar=False, kunye=True):
    idx = _idx(24 * n_gun)
    g = np.clip(np.sin((np.asarray(idx.hour) - 5) / 12 * np.pi), 0, None)
    pr = pd.Series(0.0, index=idx); pr.iloc[24 * 8: 24 * 8 + 3] = 5.0          # 9. gün 15 mm (temizler)
    sn = pd.Series(0.0, index=idx); sn.iloc[24 * 2 + 3: 24 * 2 + 6] = 2.0      # 3. gün 6 cm (≥1 cm/sa tetik)
    return MeteoData(ghi=pd.Series(600 * g, index=idx), temp_air=pd.Series(4.0 + 8 * g, index=idx), wind_speed_10m=pd.Series(2.0, index=idx),
                     relative_humidity=None, cloud_cover=None, latitude=37.87, longitude=32.49, timezone="UTC",
                     precipitation=pr if yagis else None, snowfall=sn if kar else None, kaynak="cams", nwp_model="CAMS+ERA5",
                     kunye={"surum": "M1", "yagis_kar": {"durum": "aktif"}} if kunye else None)


def _spec(**k):
    k.setdefault("tilt", 25.0)
    return PlantSpec(p_nom_kwp=1000.0, latitude=37.87, longitude=32.49, azimuth=180.0, **k)


# ---------------------------------------------------------------- hizalama ----------------------------------------------------------------
def test_birikim_hizala_ozdes_ve_eksik_damga():
    idx = _idx(6); s = pd.Series([0.0, 2.0, np.nan, 1.0, 0.0, 4.0], index=idx)
    h = _birikim_hizala(s, idx)
    pd.testing.assert_series_equal(h, s, check_names=False)                                 # özdeş: sıfırlar sıfır, NaN NaN
    assert np.isnan(_birikim_hizala(s, _idx(8)).iloc[-1])                                    # kaynak dışı damga NaN (uç tekrarı yok)


def test_birikim_hizala_oransal_dagitim_kutle_ve_sizinti_yok():
    """1 sa → 15 dk: saatlik [2,3,1,4] mm → her çeyrek v/4; toplam 10 mm korunur; kütle kaynak aralığı (t−1h, t] içinde kalır; NaN saat → 4 NaN çeyrek."""
    src = pd.Series([2.0, 3.0, 1.0, 4.0, np.nan, 0.0], index=_idx(6, bas="2026-01-10 01:00"))            # damga aralığı bitirir: 01:00 → (00:00, 01:00]
    tgt = pd.date_range("2026-01-10 00:00", "2026-01-10 06:00", freq="15min", tz="UTC")
    h = _birikim_hizala(src, tgt)
    assert np.isnan(h.loc["2026-01-10 00:00"])                                               # 00:00 damgası (23:00, 00:00] aralığı → kaynak yok
    ceyrek = h.loc["2026-01-10 00:15":"2026-01-10 01:00"]
    assert list(ceyrek.round(6)) == [0.5] * 4                                                 # 2 mm → 4 × 0,5 (ileriye/geriye sızmaz)
    assert h.loc["2026-01-10 01:15":"2026-01-10 04:00"].sum() == pytest.approx(8.0) and h.loc["2026-01-10 00:15":"2026-01-10 04:00"].sum() == pytest.approx(10.0)
    assert h.loc["2026-01-10 04:15":"2026-01-10 05:00"].isna().all()                          # NaN saat → eksik, sıfır değil
    assert (h.loc["2026-01-10 05:15":"2026-01-10 06:00"] == 0.0).all()                        # geçerli sıfır
    assert h.notna().sum() == 20                                                              # 5 geçerli saat × 4


def test_birikim_hizala_aralik_toplami_ve_nan_katilik():
    """15 dk → 1 sa: (T−1h, T] toplamı; pencerede NaN → NaN; kaynak olmayan pencere NaN."""
    src = pd.Series([0.5, 0.5, 1.0, 0.0, 0.0, np.nan, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0], index=pd.date_range("2026-01-10 00:15", periods=12, freq="15min", tz="UTC"))
    tgt = pd.date_range("2026-01-10 00:00", periods=5, freq="h", tz="UTC")
    h = _birikim_hizala(src, tgt)
    assert np.isnan(h.iloc[0]) and h.iloc[1] == pytest.approx(2.0) and np.isnan(h.iloc[2]) and h.iloc[3] == pytest.approx(4.0) and np.isnan(h.iloc[4])
    assert src.dropna().sum() == pytest.approx(6.0)                                           # toplam: 2 + (eksik) + 4


def test_align_meteo_yagis_kar_kunye_korunur_ve_surekli_seriler_eski_gibi():
    md = _meteo(kar=True)
    tgt = pd.date_range(md.ghi.index[0], md.ghi.index[-1], freq="15min", tz="UTC")
    a = _align_meteo_to_scada(md, tgt)
    assert a.precipitation is not None and a.snowfall is not None and len(a.precipitation) == len(tgt)
    assert a.precipitation.sum() == pytest.approx(md.precipitation.iloc[1:].sum()) and a.snowfall.sum() == pytest.approx(md.snowfall.iloc[1:].sum())  # ilk damga aralığı hedef dışında
    assert a.kunye["yagis_kar"] == {"durum": "aktif"} and a.kunye["hizalama"]["birikim"] == "oransal_dagitim" and a.kaynak == "cams"
    assert a.ghi.loc[md.ghi.index[50]] == pytest.approx(md.ghi.iloc[50])                        # sürekli seriler: tam saatte eski değer (interpolasyon davranışı değişmedi)
    b = _align_meteo_to_scada(_meteo(yagis=False, kunye=False), md.ghi.index)
    assert b.precipitation is None and b.snowfall is None and b.kunye is None                   # eksik girdi eksik kalır


# ------------------------------------------------- kalibrasyon ↔ tahmin tutarlılığı -------------------------------------------------
def test_kalibrasyon_yolundaki_meteo_ile_tahmin_birebir_ve_carpan_tek_uygulanir():
    md = _meteo()
    spec = _spec(soiling_model="kimber", soiling_gunluk_kayip=0.01)
    acik = forecast_7day(md, spec).hourly["p_ac_kw"]
    kapali = forecast_7day(md, _spec()).hourly["p_ac_kw"]
    hizali = _align_meteo_to_scada(md, md.ghi.index)                                            # kalibrasyonun gördüğü çerçeve (aynı adım)
    acik_h = forecast_7day(hizali, spec).hourly["p_ac_kw"]
    pd.testing.assert_series_equal(acik, acik_h, check_names=False)                            # eğitim fiziği = tahmin fiziği
    # çarpan birebir Kimber: tahmin oranı = (1 − kayıp) → kare değil (tek uygulama)
    import pvlib
    kayip = pvlib.soiling.kimber(md.precipitation, cleaning_threshold=6.0, soiling_loss_rate=0.01, grace_period=0, max_soiling=0.30, initial_soiling=0.0, rain_accum_period=24)
    m = kapali > 50
    oran = (acik[m] / kapali[m]); bekl = (1 - kayip[m]).clip(0.7, 1.0)
    assert np.allclose(oran.values, bekl.values, atol=0.02), (oran.describe(), bekl.describe())
    assert oran.iloc[-24:].mean() > 0.9 and oran.loc[md.ghi.index[24 * 7 + 12]] < 0.95             # yağmur sonrası temizlenmiş, öncesinde kirli


def test_kalibrasyon_eta_kayip_modeliyle_degisir(monkeypatch):
    """Sentetik SCADA = kayıplı fizik × 1,0. Kayıp açık kalibrasyon η≈ nötr; kayıp kapalı kalibrasyon η'yi aşağı çekmek zorunda kalır.
    (Tur 1c'de η A=B=C=D idi: kalibrasyon kayıp girdisini görmüyordu.)"""
    from pvquant.io.scada import SCADAData
    from pvquant.pipeline.calibration import calibrate_from_scada
    md = _meteo(n_gun=12)
    spec_k = _spec(soiling_model="kimber", soiling_gunluk_kayip=0.02, soiling_baslangic=0.1)
    gercek = forecast_7day(md, spec_k).hourly["p_ac_kw"]
    scada = SCADAData(power_kw=gercek, energy_kwh=None, poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None, plant_name="t", timestep_minutes=60)
    cr_k = calibrate_from_scada(scada=scada, historical_meteo=md, plant=spec_k, fit_bg=False, fit_eta_bos=True, clean_outliers=False, threshold_kw=10.0)
    cr_0 = calibrate_from_scada(scada=scada, historical_meteo=md, plant=_spec(), fit_bg=False, fit_eta_bos=True, clean_outliers=False, threshold_kw=10.0)
    assert abs(cr_k.eta_bos - spec_k.eta_bos) < 0.01, cr_k.eta_bos                            # kayıp görüldü → η nötr
    assert cr_0.eta_bos < cr_k.eta_bos - 0.03, (cr_0.eta_bos, cr_k.eta_bos)                    # kayıp görülmedi → η kaybı telafi eder


# ------------------------------------------------------- izleyici kar kayması -------------------------------------------------------
def _poa(idx, g):
    s = pd.Series(g, index=idx, name="poa_global")
    return fc.irradiance.POAComponents(global_=s, beam=s * 0.7, sky_diffuse=s * 0.25, ground_diffuse=s * 0.05, aoi=pd.Series(30.0, index=idx))


def test_izleyici_kar_saatlik_egimle_kayar_sabit_sifir_egimle_kalici():
    md = _meteo(n_gun=6, kar=True)
    idx = md.ghi.index; poa = _poa(idx, md.ghi.values)
    izleyici = _spec(izleyici="tek_eksen", tilt=0.0, kar_model="nrel")
    sabit0 = fc._apply_kirlenme(poa, izleyici, md).global_                                     # eski davranış: eğim 0 → kayma yok
    egim = pd.Series(np.where(md.ghi.values > 0, 45.0, np.nan), index=idx)                    # gündüz 45°, gece NaN → 0 doldurulur
    kayar = fc._apply_kirlenme(poa, izleyici, md, surface_tilt=egim).global_
    gun = poa.global_ > 100
    son_gun = gun & (idx >= idx[24 * 5])
    assert (sabit0[son_gun] < poa.global_[son_gun] * 0.5).all()                                 # kalıcı örtü
    assert np.allclose(kayar[son_gun].values, poa.global_[son_gun].values)                      # 3 gün sonra temizlenmiş
    assert (kayar[gun & (idx >= idx[24 * 2 + 6]) & (idx < idx[24 * 2 + 12])] < poa.global_[gun & (idx >= idx[24 * 2 + 6]) & (idx < idx[24 * 2 + 12])]).any()   # olay günü kayıp var
    sabit25 = fc._apply_kirlenme(poa, _spec(kar_model="nrel"), md).global_                      # sabit eğim: davranış değişmedi (surface_tilt None → plant.tilt)
    assert (sabit25[son_gun] <= poa.global_[son_gun] + 1e-9).all() and sabit25[gun].sum() > sabit0[gun].sum()


def test_forecast_izleyicide_kar_modeline_saatlik_egim_gecer(monkeypatch):
    from pvquant.ext.tahmin import kirlenme as kr
    alinan = {}
    def sahte(kar, poa, temp, tilt, **k):
        alinan["tilt"] = tilt; return pd.DataFrame({"tam_ortu": False, "ortu_orani": 0.0, "kayip_orani": 0.0}, index=poa.index)
    monkeypatch.setattr(kr, "kar_ortusu", sahte)
    md = _meteo(n_gun=3, kar=True)
    forecast_7day(md, _spec(izleyici="tek_eksen", tilt=0.0, kar_model="nrel"))
    assert isinstance(alinan["tilt"], pd.Series) and alinan["tilt"].notna().all() and alinan["tilt"].max() > 10 and (alinan["tilt"] >= 0).all()
    forecast_7day(md, _spec(kar_model="nrel"))
    assert alinan["tilt"] == 25.0                                                               # sabit eğim korunur


# --------------------------------------------------- eksik girdi / kapalı davranış ---------------------------------------------------
def test_eksik_girdi_ve_kapali_modeller_degismez():
    md_yok = _meteo(yagis=False, kunye=False)
    spec = _spec(soiling_model="kimber", kar_model="nrel")
    poa = _poa(md_yok.ghi.index, md_yok.ghi.values)
    assert np.allclose(fc._apply_kirlenme(poa, spec, md_yok).global_, poa.global_)              # istenen ama girdisi yok → pasif
    md = _meteo(kar=True)
    kapali_g = forecast_7day(md, _spec()).hourly["p_ac_kw"]; kapali_y = forecast_7day(_meteo(yagis=False, kar=False), _spec()).hourly["p_ac_kw"]
    pd.testing.assert_series_equal(kapali_g, kapali_y, check_names=False)                        # modeller kapalı: yağış/kar varlığı sonucu değiştirmez
    a = _align_meteo_to_scada(md, md.ghi.index)
    pd.testing.assert_series_equal(forecast_7day(a, _spec()).hourly["p_ac_kw"], kapali_g, check_names=False)
