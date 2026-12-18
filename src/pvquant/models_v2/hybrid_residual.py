"""
PVQuant - HybridResidualModel
=============================

Fizik + ML hibrit model: Barhdadi-Bennis fizik zincirinin üstüne
LightGBM rezidüel düzeltme katmanı.

Mantık:

.. code::

    P_final = P_physics + f_ML(features)

    where  f_ML  ≈  E[ P_actual - P_physics | saat, mevsim, POA, T_cell, kt, ... ]

Fizik modeli (BarhdadiBennisModel) üretimin ~%85-90'ını açıklar;
LightGBM yalnızca fizik modelinin *sistematik* hatalarını öğrenir:
saat-bağımlı bias, bulutlu/açık gün farkı, mevsimsel kirlenme,
Open-Meteo GHI sapmaları vb.

İki yollu yaşam döngüsü (PVModel Protocol):

  - Mod A (Pure Forecast): ML katmanı yok → saf fizik tahmini döner.
    (SCADA olmadan rezidüel öğrenilemez; model degrade olur, hata vermez.)
  - Mod B (Calibrated): calibrate() önce fizik parametrelerini fit eder
    (η_BoS, BG — mevcut calibrate_from_scada), sonra rezidüelleri
    zaman-bazlı split ile LightGBM'e öğretir.

Kritik tasarım kararları:

  1. **Zaman-bazlı üç-yollu split** (Faz 1 K1–K3, 28.11.2026): eğitim
     (fizik parametreleri + LGBM) | doğrulama (erken durdurma + konformal q̂)
     | holdout (yalnız rapor/kapı; hiçbir seçimde kullanılmaz) = 64/16/20,
     kronolojik. Rastgele split ve «seçim yapılan kümede rapor» sızıntıdır.
  2. **Curtailment/arıza filtresi**: Yüksek ışınımda üretimin fizik
     tahmininin çok altında kaldığı saatler eğitimden çıkarılır; model
     "santral bazen sebepsiz düşer" örüntüsünü öğrenmemelidir.
  3. **Gece kilidi**: POA < eşik iken çıktı her zaman 0'dır; ML katmanı
     gece saatlerine hiç dokunmaz.
  4. **Fiziksel sınırlar**: Nihai tahmin [0, AC clip] aralığına kırpılır.
  5. **Olasılıksal çıktı**: confidence_intervals=True ise P10/P50/P90
     quantile regresyon modelleri de eğitilir/kullanılır.

Bağımlılık: lightgbm (opsiyonel — yüklü değilse import anında değil,
kalibrasyon anında açıklayıcı hata verilir).

Kullanım:

    >>> from pvquant.models_v2.hybrid_residual import HybridResidualModel
    >>> model = HybridResidualModel(plant)
    >>> params = model.calibrate(historical)      # fizik fit + LGBM eğitimi
    >>> result = model.predict(forecast_input, config)
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from .contracts import (
    PlantProfile,
    ForecastInput,
    OperationConfig,
    HistoricalData,
    ForecastResult,
    ForecastSummary,
    ConfidenceIntervals,
    CalibrationParams,
    ModelMetadata,
)
from .registry import ModelRegistry
from .barhdadi_bennis import BarhdadiBennisModel


# ---------------------------------------------------------------------------
# Sabitler
# ---------------------------------------------------------------------------

#: Gece/alacakaranlık eşiği — bu POA'nın (W/m²) altında çıktı daima 0.
NIGHT_POA_THRESHOLD_W = 5.0

#: Curtailment filtresi: POA bu eşiğin üstündeyken...
CURTAILMENT_POA_MIN_W = 300.0
#: ...gerçek üretim fizik tahmininin bu oranının altındaysa saat elenir.
CURTAILMENT_RATIO = 0.15

#: Kronolojik bölme: holdout = son (1 − TRAIN_FRACTION); doğrulama = eğitim payının son VALIDATION_FRACTION'ı (→ 64/16/20).
TRAIN_FRACTION = 0.80
VALIDATION_FRACTION = 0.20

#: LGBM eğitiminde kullanılan feature kolonları (sıra önemli).
FEATURE_COLUMNS = [
    "p_physics_kw",     # fizik modelinin tahmini — en güçlü feature
    "poa_global",       # W/m²
    "t_cell",           # °C
    "ghi",              # W/m²
    "kt",               # açıklık endeksi (0-1.2)
    "zenith",           # derece
    "azimuth_sin",      # güneş azimutu (döngüsel)
    "azimuth_cos",
    "hour_sin",         # yerel saat (döngüsel)
    "hour_cos",
    "doy_sin",          # yıl günü (döngüsel — mevsimsellik)
    "doy_cos",
    "wind_speed",       # m/s (10m)
]


class LightGBMNotInstalledError(RuntimeError):
    """lightgbm paketi eksikse kalibrasyonda fırlatılır."""


def _import_lgbm():
    try:
        import lightgbm as lgb
        return lgb
    except ImportError as exc:  # pragma: no cover
        raise LightGBMNotInstalledError(
            "HybridResidualModel kalibrasyonu için lightgbm gerekli. "
            "Kurulum: pip install lightgbm"
        ) from exc


# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------

def build_features(
    physics_hourly: pd.DataFrame,
    latitude: float,
    longitude: float,
    altitude_m: float,
    local_tz: str,
) -> pd.DataFrame:
    """Fizik pipeline'ının saatlik çıktısından ML feature matrisi üretir.

    Hem kalibrasyonda (geçmiş) hem tahminde (gelecek) aynı fonksiyon
    kullanılır — train/serve tutarlılığı böyle garanti edilir.

    Args:
        physics_hourly: forecast_7day() çıktısındaki `hourly` DataFrame.
            Gerekli kolonlar: ghi, poa_global, temp_cell, wind_speed_10m,
            p_ac_kw. Index: tz-aware DatetimeIndex (UTC veya yerel).
        latitude, longitude, altitude_m: Saha konumu (solar pozisyon için).
        local_tz: IANA saat dilimi — saat feature'ı yerel saatte anlamlıdır
            (öğle piki her mevsim ~12-13'te olmalı).

    Returns:
        FEATURE_COLUMNS kolonlarını içeren DataFrame, physics_hourly ile
        aynı index'te.
    """
    from pvquant.models import irradiance

    times = physics_hourly.index
    solpos = irradiance.solar_position(
        times=times, latitude=latitude, longitude=longitude, altitude=altitude_m
    )
    dni_extra = __import__("pvlib").irradiance.get_extra_radiation(times)

    # Açıklık endeksi kt = GHI / (I0 · cos(zenith)); gece → 0.
    cos_z = np.cos(np.radians(solpos["zenith"])).clip(lower=0.0)
    ghi_clear_top = (dni_extra * cos_z).clip(lower=1.0)  # bölme güvenliği
    # v2.255 (★): kt_referans='ineichen' → payda açık gök GHI (Ineichen, pvlib Linke tablosu); atmosferik
    # zayıflama çıkarıldığından kt, bulutluluğu daha temiz ölçer (rezidüele temiz hedef). Varsayılan 'toa'
    # eski davranış; ayar eğitim ve serviste aynı olmalı (config.kt_referans notu).
    try:
        from pvquant.config import get_settings as _gs
        _kt_ref = _gs().kt_referans
    except Exception:  # pragma: no cover
        _kt_ref = "toa"
    if _kt_ref == "ineichen":
        import pvlib as _pvlib
        _cs = _pvlib.location.Location(latitude, longitude, altitude=altitude_m, tz="UTC").get_clearsky(times, model="ineichen")
        ghi_clear_top = _cs["ghi"].reindex(times).clip(lower=1.0)
    kt = (physics_hourly["ghi"] / ghi_clear_top).clip(0.0, 1.2)
    kt = kt.where(cos_z > 0.01, 0.0)

    # Yerel saat (döngüsel kodlama — 23 ile 0 komşudur)
    local_times = times.tz_convert(local_tz) if times.tz is not None else times
    hour = local_times.hour + local_times.minute / 60.0
    doy = local_times.dayofyear

    az_rad = np.radians(solpos["azimuth"])

    features = pd.DataFrame(
        {
            "p_physics_kw": physics_hourly["p_ac_kw"].astype(float),
            "poa_global": physics_hourly["poa_global"].astype(float),
            "t_cell": physics_hourly["temp_cell"].astype(float),
            "ghi": physics_hourly["ghi"].astype(float),
            "kt": kt.astype(float),
            "zenith": solpos["zenith"].astype(float),
            "azimuth_sin": np.sin(az_rad),
            "azimuth_cos": np.cos(az_rad),
            "hour_sin": np.sin(2 * np.pi * hour / 24.0),
            "hour_cos": np.cos(2 * np.pi * hour / 24.0),
            "doy_sin": np.sin(2 * np.pi * doy / 365.25),
            "doy_cos": np.cos(2 * np.pi * doy / 365.25),
            "wind_speed": physics_hourly["wind_speed_10m"].astype(float),
        },
        index=times,
    )
    return features[FEATURE_COLUMNS]


def filter_training_hours(
    features: pd.DataFrame,
    actual_kw: pd.Series,
    p_physics_kw: pd.Series,
) -> pd.Index:
    """Eğitime girecek 'temiz' saatlerin index'ini döner.

    Elenenler:
      - NaN içeren satırlar,
      - gece saatleri (POA < NIGHT_POA_THRESHOLD_W),
      - muhtemel curtailment/arıza: POA yüksekken üretim fizik tahmininin
        CURTAILMENT_RATIO katından az.

    Not: Bu kaba bir sezgisel filtredir. Şebeke operatöründen gelen resmi
    kısıtlama kayıtları varsa onları kullanmak her zaman daha doğrudur.
    """
    df = features.copy()
    df["actual"] = actual_kw
    df["p_phys"] = p_physics_kw
    df = df.dropna()

    daylight = df["poa_global"] >= NIGHT_POA_THRESHOLD_W
    curtailed = (df["poa_global"] > CURTAILMENT_POA_MIN_W) & (
        df["actual"] < CURTAILMENT_RATIO * df["p_phys"].clip(lower=0.001)
    )
    keep = daylight & ~curtailed
    return df.index[keep]


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

class HybridResidualModel:
    """Fizik (Barhdadi-Bennis) + LightGBM rezidüel hibrit modeli.

    PVModel Protocol uyumlu. Fizik katmanı olarak içeride bir
    BarhdadiBennisModel sarmalar; ML katmanı yalnızca rezidüeli öğrenir.
    """

    MODEL_NAME = "hybrid_residual"
    MODEL_VERSION = "0.1.0"

    #: LightGBM hiperparametreleri — saatlik PV rezidüeli için makul,
    #: agresif olmayan varsayılanlar. Aşırı öğrenmeye karşı sığ ağaçlar.
    LGBM_PARAMS: dict = {
        "objective": "regression",
        "n_estimators": 600,
        "learning_rate": 0.03,
        "num_leaves": 31,
        "max_depth": 6,
        "min_child_samples": 30,
        "subsample": 0.9,
        "subsample_freq": 1,
        "colsample_bytree": 0.9,
        "reg_lambda": 1.0,
        "random_state": 42,  # v2.60: karne tekrarlanabilirligi (subsample zari sabitlenir)
        "verbose": -1,
    }

    def __init__(self, plant: PlantProfile) -> None:
        # Uygunluk kontrolü ve fizik katmanı — BarhdadiBennisModel'e devredilir
        # (mono/bifacial dışını zaten reddeder).
        self.plant_profile = plant
        self._base = BarhdadiBennisModel(plant)
        self._booster = None          # nokta tahmin modeli (L2)
        self._quantile_boosters: dict[float, object] = {}  # {0.1: m, 0.5: m, 0.9: m}
        self._calibrated = False
        self._last_calibration_date: Optional[datetime] = None
        self._training_report: dict[str, float] = {}
        self._conformal_offset_kw: Optional[float] = None  # v2.57-B
        # Faz 1 K4 (28.11.2026): eğitimde kullanılan `kt_referans` ayarı artefakta yazılır; servis ayarı farklıysa
        # mod_c_bekcisi artefaktı uyumsuz sayar (sessiz özellik kayması yerine Mod B'ye açık düşüş). Denklem değişmez.
        self.kt_referans: Optional[str] = None
        self._bolme: Optional[dict] = None   # Faz 1 K1–K3: kronolojik kesimler (künye)
        # 07.12.2026 (B/C ayrışması): eğitimde η_BoS/BG servis edilen Mod B kalibrasyonundan SABİTLENDİYSE burada tutulur
        # ({eta_bos, bg, kalibrasyon_id}); None = eski davranış (fizik yeniden uydurulur). Künye/bekçi bağ denetimi bunu okur.
        self.kalibrasyon_baglami: Optional[dict] = None

    # ------------------------------------------------------------------
    # Protocol: predict
    # ------------------------------------------------------------------

    def predict(
        self,
        forecast_input: ForecastInput,
        config: OperationConfig,
    ) -> ForecastResult:
        """Üretim tahmini. Mod'a göre saf fizik veya fizik+ML döner.

        operation_mode="calibrated" istendiğinde hem fizik parametreleri
        hem ML katmanı hazır olmalıdır; aksi halde RuntimeError.
        operation_mode="pure_forecast" ise ML katmanı bilinçli olarak
        atlanır (fizik tahmini, literatür katsayılarıyla).
        """
        if config.operation_mode == "calibrated" and not self._calibrated:
            raise RuntimeError(
                "operation_mode='calibrated' istendi ama HybridResidualModel "
                "henüz calibrate() ile öğretilmedi."
            )

        # 1) Fizik tahmini (base modelin tüm doğrulama/bias mantığı dahil)
        base_result = self._base.predict(forecast_input, config)

        # Pure forecast modunda ML katmanı yok → base sonucu yeniden etiketle
        if config.operation_mode == "pure_forecast" or self._booster is None:
            base_result = base_result.model_copy(
                update={
                    "model_name": self.MODEL_NAME,
                    "model_version": self.MODEL_VERSION,
                }
            )
            return base_result

        # 2) Fizik pipeline'ının ham saatlik çıktısını feature'a çevirmek için
        #    base timeseries'i yeniden indexle. (base.predict timeseries'i
        #    timestamp_utc kolonu ile döner.)
        ts = base_result.timeseries.set_index(
            pd.to_datetime(base_result.timeseries["timestamp_utc"])
        )
        # build_features'ın beklediği kolon adlarına eşle. ghi/rüzgar
        # forecast_input'tan gelir (fizik timeseries'inde yoklar).
        meteo_df = forecast_input.data.copy()
        if "timestamp" in meteo_df.columns:
            meteo_df = meteo_df.set_index(pd.to_datetime(meteo_df["timestamp"]))
        meteo_df = meteo_df.reindex(ts.index)

        physics_hourly = pd.DataFrame(
            {
                "ghi": meteo_df["ghi"].astype(float),
                "poa_global": ts["poa_global"].astype(float),
                "temp_cell": ts["t_cell"].astype(float),
                "wind_speed_10m": meteo_df["wind_speed"].astype(float),
                "p_ac_kw": ts["ac_power_kw"].astype(float),
            },
            index=ts.index,
        )

        features = build_features(
            physics_hourly,
            latitude=self.plant_profile.location.latitude,
            longitude=self.plant_profile.location.longitude,
            altitude_m=self.plant_profile.location.elevation_m,
            local_tz=self.plant_profile.location.timezone,
        )

        # 3) Rezidüel tahmini + fiziksel sınırlar
        residual_pred = pd.Series(
            self._booster.predict(features[FEATURE_COLUMNS]),
            index=features.index,
        )
        p_final = self._apply_constraints(
            physics_hourly["p_ac_kw"] + residual_pred, physics_hourly["poa_global"]
        )

        # 4) Timeseries'i güncelle (fizik kolonları korunur, AC güncellenir)
        out_ts = base_result.timeseries.copy()
        out_ts["ac_power_physics_kw"] = out_ts["ac_power_kw"]
        out_ts["ac_power_kw"] = p_final.values
        out_ts["ml_residual_kw"] = residual_pred.values

        # 5) Özet ve (istenirse) güven aralıkları
        energy_total = float(p_final.sum())
        summary = ForecastSummary(
            total_energy_kwh=energy_total,
            peak_power_kw=float(p_final.max()),
            average_capacity_factor=(
                energy_total
                / (self.plant_profile.dc_capacity_kwp * max(len(p_final), 1))
            ),
            forecast_window_start=base_result.summary.forecast_window_start,
            forecast_window_end=base_result.summary.forecast_window_end,
        )

        confidence = None
        if config.confidence_intervals and self._quantile_boosters:
            totals = {}
            _qser = {}  # v2.58: saatlik kuantil serileri
            for q, booster in self._quantile_boosters.items():
                res_q = pd.Series(
                    booster.predict(features[FEATURE_COLUMNS]), index=features.index
                )
                p_q = self._apply_constraints(
                    physics_hourly["p_ac_kw"] + res_q, physics_hourly["poa_global"]
                )
                totals[q] = float(p_q.sum())
                _qser[q] = p_q
            # v2.58: saatlik durust bant — kuantil serileri timeseries'e
            # yazilir; sum() ile atilan bilgi artik tasinir. 0.1/0.9 gecisme
            # guvenligi v2.57'deki gibi min/max ile. Adlandirma: p10 = 0.10
            # kantili (DUSUK senaryo); raporlama koprusu ayni dili konusur.
            if 0.1 in _qser and 0.9 in _qser:
                _lo = np.minimum(_qser[0.1], _qser[0.9])
                _hi = np.maximum(_qser[0.1], _qser[0.9])
                # v2.58-B: kuantil gecismesi #2 — bant merkez tahmini (p_final)
                # kucaklamali; 0.1 boosteri ile L2 nokta modeli bagimsiz,
                # bazi saatlerde p10 > p50 cikabiliyor (test kaniti).
                _lo = np.minimum(_lo, p_final)
                _hi = np.maximum(_hi, p_final)
                # v2.57-B: konformal ofset + kisitlar (gece=0, AC clip)
                _ofs = float(self._conformal_offset_kw or 0.0)
                if _ofs != 0.0:
                    _poa_all = physics_hourly["poa_global"]
                    _lo = self._apply_constraints(_lo - _ofs, _poa_all)
                    _hi = self._apply_constraints(_hi + _ofs, _poa_all)
                    # v2.58-C: kuantil gecismesi #3 — NEGATIF ofset (daraltma)
                    # kucaklamayi bozabiliyor: omuz saatlerinde (POA>=esik,
                    # uretim kucuk) bant 2|ofset|'ten darsa _lo merkezi asar.
                    # 16g kosusu yakaladi (137/384 satir). Ilac: yeniden kucakla.
                    _lo = np.minimum(_lo, p_final)
                    _hi = np.maximum(_hi, p_final)
                out_ts["ac_power_p10_kw"] = _lo.values
                out_ts["ac_power_p90_kw"] = _hi.values
                # v2.177: plato doyma bayrağı — p10/p50/p90 DEĞİŞMEZ.
                out_ts["ac_power_band_sature"] = self.bant_sature_maskesi(
                    _hi, self._base._plant_spec.p_ac_clip_kw).values
            if 0.5 in _qser:
                out_ts["ac_power_p50q_kw"] = _qser[0.5].values
            confidence = ConfidenceIntervals(
                p10_total_kwh=totals.get(0.1, energy_total),
                p50_total_kwh=totals.get(0.5, energy_total),
                p90_total_kwh=totals.get(0.9, energy_total),
                method="quantile_regression",
            )

        debug = None
        if config.include_debug_info:
            debug = dict(base_result.debug_info or {})
            debug.update(
                {
                    "ml_layer": "lightgbm_residual",
                    "ml_features": FEATURE_COLUMNS,
                    "training_report": self._training_report,
                }
            )

        return ForecastResult(
            plant_id=self.plant_profile.plant_id,
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            operation_mode=config.operation_mode,
            weather_source=forecast_input.source,
            timeseries=out_ts,
            summary=summary,
            debug_info=debug,
            confidence=confidence,
        )

    # ------------------------------------------------------------------
    # Protocol: calibrate
    # ------------------------------------------------------------------

    def calibrate(self, historical: HistoricalData, sabit_fizik: Optional[dict] = None) -> CalibrationParams:
        """İki aşamalı kalibrasyon: (1) fizik fit, (2) rezidüel LGBM.

        Aşama 1 mevcut calibrate_from_scada akışını (η_BoS, BG, POA-bin
        bias) BarhdadiBennisModel üzerinden aynen çalıştırır — fizik
        modeli önce kendi elinden geleni yapmalı ki ML'e kalan rezidüel
        küçük ve öğrenilebilir olsun.

        Aşama 2, kalibre fizik tahmini ile gerçek üretim arasındaki farkı
        kronolojik split ile LightGBM'e öğretir ve holdout metriklerini
        (fizik-vs-hibrit) rapora yazar.

        HistoricalData.data beklenen kolonlar:
          - timestamp, power_kw (zorunlu)
          - ghi, t_air, wind_speed (varsa Open-Meteo çağrısı atlanır —
            saha meteo istasyonu verisi tercih sebebidir)
          - poa_global, t_module (opsiyonel; fizik bias fit'inde kullanılır)

        14 Temmuz 2026: poa_global kolonu meteo_df'e taşınır ki holdout
        fizik tahmini de olculen POA'yı kullansın (BarhdadiBennisModel.predict
        forecast_input.data içindeki poa_global'ı forecast_7day'e geçirir).
        """
        lgb = _import_lgbm()
        from pvquant.io.meteo import MeteoData
        from pvquant.io.scada import SCADAData
        from pvquant.pipeline.calibration import calibrate_from_scada

        df = historical.data.copy()
        if "timestamp" in df.columns:
            df = df.set_index(pd.to_datetime(df["timestamp"]))
        df = df.sort_index()
        if "power_kw" not in df.columns:
            raise ValueError("HistoricalData.data 'power_kw' kolonu içermelidir")

        # ---------- Kronolojik üç-yollu bölme (Faz 1 K1–K3) ----------
        # Zaman ekseninde geçerli ölçüm sırasına göre: eğitim | doğrulama | holdout. Fizik parametreleri (K1) ve LGBM
        # yalnız eğitim dilimiyle; erken durdurma (K2) ve konformal q̂ (K3) doğrulama dilimiyle; holdout DOKUNULMAZ.
        _pw_gecerli = df["power_kw"].dropna().sort_index()
        if len(_pw_gecerli) < 3:
            raise ValueError("Kronolojik bölme için yetersiz ölçüm")
        kesim_holdout = _pw_gecerli.index[int(len(_pw_gecerli) * TRAIN_FRACTION)]
        kesim_dogrulama = _pw_gecerli.index[int(len(_pw_gecerli) * TRAIN_FRACTION * (1.0 - VALIDATION_FRACTION))]
        df_egitim = df[df.index < kesim_dogrulama]
        self._bolme = {"yontem": "kronolojik_uc_yollu", "kesim_dogrulama": kesim_dogrulama.isoformat(),
                       "kesim_holdout": kesim_holdout.isoformat(), "fizik_uydurma_dilimi": "egitim"}

        # ---------- Meteo: sahadan mı, Open-Meteo'dan mı? ----------
        # SCADA'da ghi/t_air/wind_speed varsa saha ölçümü tercih edilir:
        # hem daha doğrudur hem dış API bağımlılığını kaldırır.
        meteo_cols = {"ghi", "t_air", "wind_speed"}
        loc = self.plant_profile.location
        if meteo_cols.issubset(df.columns):
            hist_meteo = MeteoData(
                ghi=df["ghi"].astype(float),
                temp_air=df["t_air"].astype(float),
                wind_speed_10m=df["wind_speed"].astype(float),
                relative_humidity=None,
                cloud_cover=None,
                latitude=loc.latitude,
                longitude=loc.longitude,
                timezone=loc.timezone,
            )
            # 14 Temmuz: poa_global SCADA'da varsa meteo_df'e taşı ki
            # fizik holdout tahmini de olculen POA'yı kullansın.
            _cols = list(meteo_cols)
            if "poa_global" in df.columns:
                _cols.append("poa_global")
            meteo_df = df[_cols].copy()
            meteo_source = "scada"
        else:
            from pvquant.io.meteo import OpenMeteoClient

            client = OpenMeteoClient()
            hist_meteo = client.get_historical(
                latitude=loc.latitude,
                longitude=loc.longitude,
                start_date=df.index.min().strftime("%Y-%m-%d"),
                end_date=df.index.max().strftime("%Y-%m-%d"),
                timezone=loc.timezone,
            )
            meteo_df = pd.DataFrame(
                {
                    "ghi": hist_meteo.ghi,
                    "t_air": hist_meteo.temp_air,
                    "wind_speed": hist_meteo.wind_speed_10m,
                }
            )
            # 14 Temmuz: Open-Meteo dalında da olculen POA varsa SCADA
            # CSV'sinden ekle (hist_meteo'da yok, orasi Open-Meteo).
            if "poa_global" in df.columns:
                meteo_df["poa_global"] = df["poa_global"].reindex(meteo_df.index)
            meteo_source = "open_meteo"

        # ---------- Aşama 1: fizik kalibrasyonu ----------
        # Base modelin calibrate()'i her zaman Open-Meteo'ya gider; burada
        # aynı akışı (POA bias fit + η_BoS/BG fit) elimizdeki meteo ile
        # doğrudan çalıştırıyoruz — tek veri kaynağı, tek fetch.
        if "poa_global" in df.columns:
            bias_bins, bias_corrections = self._base._fit_ghi_bias(
                scada_poa=df_egitim["poa_global"].astype(float),   # K1: yalnız eğitim dilimi
                meteo=hist_meteo,
            )
            self.plant_profile.ghi_bias_bins = bias_bins
            self.plant_profile.ghi_bias_corrections = bias_corrections
            self._base.plant_profile.ghi_bias_bins = bias_bins
            self._base.plant_profile.ghi_bias_corrections = bias_corrections

        scada_obj = SCADAData(   # K1: fizik uydurması yalnız eğitim dilimini görür (doğrulama + holdout dışarıda)
            power_kw=df_egitim["power_kw"].astype(float),
            energy_kwh=None,
            poa_irradiance=(
                df_egitim["poa_global"].astype(float) if "poa_global" in df.columns else None
            ),
            temp_ambient=(
                df_egitim["t_air"].astype(float) if "t_air" in df.columns else None
            ),
            temp_module=(
                df_egitim["t_module"].astype(float) if "t_module" in df.columns else None
            ),
            wind_speed=(
                df_egitim["wind_speed"].astype(float) if "wind_speed" in df.columns else None
            ),
            plant_name=self.plant_profile.name,
            timestep_minutes=60,
        )
        # 07.12.2026 (B/C ayrışması): `sabit_fizik={"eta_bos","bg",...}` verildiyse fizik parametreleri YENİDEN UYDURULMAZ — servis edilen
        # Mod B kalibrasyonunun η_BoS/BG değerleri plant spec'e yazılır ve fit_* kapatılır (calibrate_from_scada bu değerleri aynen taşır,
        # doğrulama metriklerini yine hesaplar). Böylece rezidüel modeli, müşteriye servis edilen fiziğin rezidüelini öğrenir; şampiyon
        # değişince artefakt bağı kopar (bekçi B'ye düşer). Denklemler, LightGBM ve eşikler değişmez.
        _sabit = dict(sabit_fizik or {})
        if _sabit:
            from pvquant.pipeline.calibration import _clone_plant
            self._base._plant_spec = _clone_plant(self._base._plant_spec, eta_bos=float(_sabit["eta_bos"]),
                                                  bifacial_gain_geometric=float(_sabit["bg"]))
        self.kalibrasyon_baglami = (dict(_sabit) or None)
        cal_result = calibrate_from_scada(
            scada=scada_obj,
            historical_meteo=hist_meteo,
            plant=self._base._plant_spec,
            fit_bg=not _sabit,
            fit_eta_bos=not _sabit,
            ghi_bias_bins=self.plant_profile.ghi_bias_bins,
            ghi_bias_corrections=self.plant_profile.ghi_bias_corrections,
        )
        self._base._plant_spec = cal_result.plant
        self._base._calibrated = True
        base_params = CalibrationParams(
            plant_id=self.plant_profile.plant_id,
            model_name=self.MODEL_NAME,
            fitted_at=datetime.now(timezone.utc),
            valid_hours_used=int(cal_result.n_valid_hours),
            parameters={
                "bifacial_gain_geometric": float(cal_result.bg),
                "eta_bos": float(cal_result.eta_bos),
                "albedo": float(cal_result.plant.albedo),
                "gamma_pdc": float(cal_result.plant.effective_gamma),
            },
            quality_metrics={
                "mape_pct_physics_before": float(
                    cal_result.validation_before.mape_pct
                ),
                "mape_pct_physics_after": float(
                    cal_result.validation_after.mape_pct
                ),
                "total_deviation_pct_after": float(
                    cal_result.validation_after.total_deviation_pct
                ),
            },
        )

        # ---------- Kalibre fizik tahmini (geçmiş dönem) ----------
        forecast_input = ForecastInput(
            source="scada" if meteo_source == "scada" else "open_meteo",
            resolution_minutes=60,
            data=meteo_df.reset_index().rename(columns={"index": "timestamp"}),
        )
        physics_result = self._base.predict(
            forecast_input,
            OperationConfig(operation_mode="calibrated", include_debug_info=False),
        )
        p_ts = physics_result.timeseries.set_index(
            pd.to_datetime(physics_result.timeseries["timestamp_utc"])
        )

        physics_hourly = pd.DataFrame(
            {
                "ghi": meteo_df["ghi"].reindex(p_ts.index).astype(float),
                "poa_global": p_ts["poa_global"].astype(float),
                "temp_cell": p_ts["t_cell"].astype(float),
                "wind_speed_10m": meteo_df["wind_speed"].reindex(p_ts.index).astype(float),
                "p_ac_kw": p_ts["ac_power_kw"].astype(float),
            },
            index=p_ts.index,
        )

        # ---------- Feature + hedef ----------
        features = build_features(
            physics_hourly,
            latitude=self.plant_profile.location.latitude,
            longitude=self.plant_profile.location.longitude,
            altitude_m=self.plant_profile.location.elevation_m,
            local_tz=self.plant_profile.location.timezone,
        )
        actual = df["power_kw"].astype(float).reindex(features.index)
        residual = actual - physics_hourly["p_ac_kw"]

        clean_idx = filter_training_hours(
            features, actual, physics_hourly["p_ac_kw"]
        )
        X = features.loc[clean_idx, FEATURE_COLUMNS]
        y = residual.loc[clean_idx]

        min_hours = 500
        if len(X) < min_hours:
            raise ValueError(
                f"Rezidüel eğitimi için yetersiz temiz gündüz saati: "
                f"{len(X)} (minimum {min_hours}). Daha uzun SCADA dönemi gerekli."
            )

        # ---------- Kronolojik üç-yollu split (zaman kesimleri yukarıda) ----------
        _m_tr = X.index < kesim_dogrulama
        _m_va = (X.index >= kesim_dogrulama) & (X.index < kesim_holdout)
        _m_te = X.index >= kesim_holdout
        X_tr, y_tr = X[_m_tr], y[_m_tr]
        X_va, y_va = X[_m_va], y[_m_va]      # yalnız erken durdurma + konformal q̂
        X_te = X[_m_te]                      # yalnız rapor/kapı (dokunulmaz); hedefi `actual` üzerinden okunur
        if len(X_tr) < 100 or len(X_va) < 24 or len(X_te) < 24:
            raise ValueError(
                f"Kronolojik bölme dilimleri yetersiz: eğitim {len(X_tr)} / doğrulama {len(X_va)} / "
                f"holdout {len(X_te)} temiz saat"
            )

        # ---------- Nokta modeli (L2) ----------
        self._booster = lgb.LGBMRegressor(**self.LGBM_PARAMS)
        self._booster.fit(
            X_tr,
            y_tr,
            eval_set=[(X_va, y_va)],
            callbacks=[lgb.early_stopping(50, verbose=False)],
        )

        # ---------- Quantile modelleri (P10/P50/P90) ----------
        self._quantile_boosters = {}
        for q in (0.1, 0.5, 0.9):
            q_params = dict(self.LGBM_PARAMS)
            q_params.update({"objective": "quantile", "alpha": q})
            booster_q = lgb.LGBMRegressor(**q_params)
            booster_q.fit(
                X_tr,
                y_tr,
                eval_set=[(X_va, y_va)],
                callbacks=[lgb.early_stopping(50, verbose=False)],
            )
            self._quantile_boosters[q] = booster_q

        # ---------- K3: konformal q̂ YALNIZ doğrulama diliminden ----------
        from pvquant.config import get_settings as _qgs
        _hedef = float(_qgs().quantile_coverage_target_pct) / 100.0
        _b10 = self._quantile_boosters.get(0.1)
        _b90 = self._quantile_boosters.get(0.9)

        def _bant(x_d: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series]:
            """Üretimle birebir ham bant: physics + res_q, kısıtlar, geçişme güvenliği, merkezi kucaklama (v2.58-B)."""
            _pp = physics_hourly["p_ac_kw"].loc[x_d.index]
            _poa = physics_hourly["poa_global"].loc[x_d.index]
            _p50 = self._apply_constraints(_pp + pd.Series(self._booster.predict(x_d), index=x_d.index), _poa)
            _l = self._apply_constraints(_pp + pd.Series(_b10.predict(x_d), index=x_d.index), _poa)
            _h = self._apply_constraints(_pp + pd.Series(_b90.predict(x_d), index=x_d.index), _poa)
            _lo = np.minimum(np.minimum(_l, _h), _p50)
            _hi = np.maximum(np.maximum(_l, _h), _p50)
            return _p50, pd.Series(np.asarray(_lo), index=x_d.index), pd.Series(np.asarray(_hi), index=x_d.index)

        self._conformal_offset_kw = 0.0
        if _b10 is not None and _b90 is not None and len(X_va) > 0:
            _, _lo_va, _hi_va = _bant(X_va)
            _act_va = actual.loc[X_va.index]
            _skor_va = np.maximum(_lo_va - _act_va, _act_va - _hi_va)
            self._conformal_offset_kw = float(np.quantile(np.asarray(_skor_va, dtype=float), _hedef))

        # ---------- Dürüst holdout raporu: fizik vs hibrit (holdout hiçbir seçimde kullanılmadı) ----------
        p_phys_te = physics_hourly["p_ac_kw"].loc[X_te.index]
        actual_te = actual.loc[X_te.index]
        p_hyb_te = self._apply_constraints(
            p_phys_te + pd.Series(self._booster.predict(X_te), index=X_te.index),
            physics_hourly["poa_global"].loc[X_te.index],
        )

        def _mape(pred: pd.Series, act: pd.Series) -> float:
            mask = act > 1.0
            if mask.sum() == 0:
                return float("nan")
            return float(
                np.mean(np.abs(pred[mask] - act[mask]) / act[mask]) * 100
            )

        def _rmse(pred: pd.Series, act: pd.Series) -> float:
            return float(np.sqrt(np.mean((pred - act) ** 2)))

        def _wmape(pred: pd.Series, act: pd.Series) -> float:
            # v2.51-B: agirlikli MAPE = sum|hata|/sum(gercek); maskesiz —
            # tan saatleri dogal agirligiyla dahil, payda sismesi yok.
            s = float(act.sum())
            if s <= 0:
                return float("nan")
            return float(np.abs(pred - act).sum() / s * 100)

        # ---------- Kuantil karnesi: gündüz-koşullu kapsama, HOLDOUT'ta; q̂ doğrulamadan geldi (bağımsız PICP) ----------
        _cov = _cov_raw = _bw_mean = _bw_pct = float("nan")
        if _b10 is not None and _b90 is not None and len(X_te) > 0:
            _, _lo, _hi = _bant(X_te)
            _cov_raw = float(((actual_te >= _lo) & (actual_te <= _hi)).mean() * 100)
            _q_hat = float(self._conformal_offset_kw or 0.0)
            _lo = (_lo - _q_hat).clip(lower=0.0)
            _hi = _hi + _q_hat
            _cov = float(((actual_te >= _lo) & (actual_te <= _hi)).mean() * 100)
            _bw_mean = float((_hi - _lo).mean())
            _s50 = float(p_hyb_te.sum())
            if _s50 > 0:
                _bw_pct = float((_hi - _lo).sum() / _s50 * 100)

        report = {
            "holdout_hours": float(len(X_te)),
            "validation_hours": float(len(X_va)),
            "train_hours": float(len(X_tr)),
            "mape_pct_physics_holdout": _mape(p_phys_te, actual_te),
            "mape_pct_hybrid_holdout": _mape(p_hyb_te, actual_te),
            "wmape_pct_physics_holdout": _wmape(p_phys_te, actual_te),
            "wmape_pct_hybrid_holdout": _wmape(p_hyb_te, actual_te),
            "rmse_kw_physics_holdout": _rmse(p_phys_te, actual_te),
            "rmse_kw_hybrid_holdout": _rmse(p_hyb_te, actual_te),
            "best_iteration": float(self._booster.best_iteration_ or 0),
            "coverage_p10_p90_holdout_pct": _cov,
            "coverage_p10_p90_raw_pct": _cov_raw,
            "conformal_offset_kw": float(self._conformal_offset_kw or 0.0),
            "band_width_mean_kw": _bw_mean,
            "band_width_pct_of_p50": _bw_pct,
        }
        report["mape_improvement_pct"] = (
            report["mape_pct_physics_holdout"] - report["mape_pct_hybrid_holdout"]
        )
        self._training_report = report

        # Faz 1 K4: build_features'ın okuduğu ayarla aynı kaynaktan; artefakt künyesi (raporda da görünür)
        try:
            from pvquant.config import get_settings as _kt_gs
            self.kt_referans = str(getattr(_kt_gs(), "kt_referans", "toa") or "toa")
        except Exception:  # pragma: no cover — ayar katmanı yoksa build_features de 'toa' kullanır
            self.kt_referans = "toa"

        self._calibrated = True
        self._last_calibration_date = datetime.now(timezone.utc)

        # Fizik parametreleri + ML raporu tek CalibrationParams'ta
        quality = dict(base_params.quality_metrics)
        quality.update(report)

        return CalibrationParams(
            plant_id=self.plant_profile.plant_id,
            model_name=self.MODEL_NAME,
            fitted_at=self._last_calibration_date,
            valid_hours_used=int(len(X)),
            parameters=dict(base_params.parameters),
            quality_metrics=quality,
        )

    # ------------------------------------------------------------------
    # Protocol: get_metadata
    # ------------------------------------------------------------------

    def get_metadata(self) -> ModelMetadata:
        base_meta = self._base.get_metadata()
        return ModelMetadata(
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            description=(
                "Hibrit model: Barhdadi-Bennis fizik zinciri + LightGBM "
                "rezidüel düzeltme. Fizik parametreleri calibrate_from_scada "
                "ile, ML katmanı kronolojik split + curtailment filtresi ile "
                "eğitilir. P10/P50/P90 quantile çıktısı destekler."
            ),
            suitable_for=["bifacial", "mono"],
            calibrated=self._calibrated,
            last_calibration_date=self._last_calibration_date,
            current_parameters=base_meta.current_parameters,
        )

    # ------------------------------------------------------------------
    # Kalıcılık (Protocol dışı yardımcılar)
    # ------------------------------------------------------------------

    def save_ml_layer(self, directory: str | Path) -> None:
        """Eğitilmiş LGBM modellerini diske yazar (joblib)."""
        import joblib

        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "booster": self._booster,
                "quantile_boosters": self._quantile_boosters,
                "training_report": self._training_report,
                "conformal_offset_kw": self._conformal_offset_kw,
                "feature_columns": FEATURE_COLUMNS,
                "model_version": self.MODEL_VERSION,
                "kt_referans": self.kt_referans,   # Faz 1 K4
                "bolme": getattr(self, "_bolme", None),   # Faz 1 K1–K3 künyesi
            },
            d / f"{self.plant_profile.plant_id}_{self.MODEL_NAME}.joblib",
        )

    def load_ml_layer(self, directory: str | Path) -> bool:
        """Diskten ML katmanını yükler. Bulunduysa True döner.

        Dikkat: Fizik parametreleri ayrı saklanır (JsonCalibrationStorage);
        bu yalnızca ML katmanını yükler. Fizik parametreleri de yüklenmeden
        'calibrated' modda tutarlı tahmin alınamaz.
        """
        import joblib

        path = (
            Path(directory)
            / f"{self.plant_profile.plant_id}_{self.MODEL_NAME}.joblib"
        )
        if not path.exists():
            return False
        payload = joblib.load(path)
        if payload.get("feature_columns") != FEATURE_COLUMNS:
            raise ValueError(
                "Kaydedilmiş model farklı bir feature setiyle eğitilmiş; "
                "yeniden kalibrasyon gerekli."
            )
        self._booster = payload["booster"]
        self._quantile_boosters = payload["quantile_boosters"]
        self._training_report = payload.get("training_report", {})
        self._conformal_offset_kw = payload.get("conformal_offset_kw")
        self.kt_referans = payload.get("kt_referans")   # Faz 1 K4 (eski yük: None → bekçi serbest)
        return True

    # ------------------------------------------------------------------
    # İç yardımcılar
    # ------------------------------------------------------------------

    @staticmethod
    def bant_sature_maskesi(hi: pd.Series, clip_kw) -> pd.Series:
        """v2.177 (plato dürüstlüğü, kullanıcı kararı 23 Ağu: YALNIZ bayrak):
        bandın üstünün AC tavanına DAYALI olduğu saatleri işaretler.
        Tanım: son _hi ≥ tavan (göreli 1e-9 payla). Ham (kırpılmamış)
        değeri yeniden kurmak yerine gözlenebilir koşul seçildi: üst,
        tavana tam oturmuşsa oradaki 'kesinlik' görüntüsü model güveni
        değil fiziksel sınırdır — kırpmayla mı geldi, tesadüfen mi eşit
        (ölçü-sıfır), anlam aynıdır. SAYILAR DEĞİŞMEZ; bu maske yalnız
        gerçeği görünür kılar (s05/K3 'platoda bant yutuluyor' kökü).
        clip_kw None ise tavan yok → hiçbir saat işaretlenmez."""
        if clip_kw is None:
            return pd.Series(False, index=hi.index)
        return hi >= float(clip_kw) * (1.0 - 1e-9)

    def _apply_constraints(
        self, p_kw: pd.Series, poa_global: pd.Series
    ) -> pd.Series:
        """Fiziksel sınırları uygular: gece=0, alt=0, üst=AC clip."""
        clip_kw = self._base._plant_spec.p_ac_clip_kw
        p = p_kw.clip(lower=0.0)
        if clip_kw is not None:
            p = p.clip(upper=float(clip_kw))
        return p.where(poa_global >= NIGHT_POA_THRESHOLD_W, 0.0)


ModelRegistry.register(HybridResidualModel.MODEL_NAME, HybridResidualModel)