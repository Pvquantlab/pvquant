"""Kalibrasyon: DB'den oku -> mevcut motoru cagir -> DB'ye yaz.
Zeyilname v1.6: quality_json 4 alanli sozlesme (mape_pct/mape_before_pct/
deviation_pct/deviation_before_pct + warnings)."""
from __future__ import annotations
import hashlib
import json, pickle, pathlib
import pandas as pd
from sqlalchemy import text
from pvquant.db import tenant_baglami
from pvquant.services.ingest_service import scada_oku
from pvquant.io.scada import SCADAData
from pvquant.io.meteo import OpenMeteoClient, OpenMeteoError
from pvquant.pipeline.calibration import calibrate_from_scada
from pvquant.pipeline.kalibrasyon_uyari import uyarilari_cevir   # YH-012: çekirdeğin ASCII uyarıları kayda ve ekrana Türkçe gider
from pvquant.services.plant_spec_service import params_json, plant_spec_kur
from pvquant.pipeline.forecast import PlantSpec
from pvquant.pipeline.hybrid_ui import run_hybrid_training, session_ozeti
from pvquant.services.plant_spec_service import egim_azimut

ARTIFACT_DIR = pathlib.Path("var/artifacts")
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)



def _kalibrasyon_izgarasi(df: pd.DataFrame, plant: dict) -> pd.DataFrame:
    """scada_oku ciktisini kalibrasyon motorunun istedigi kesintisiz
    saatlik izgaraya oturtur. Mantik frontend/veri_yukleme.py
    _kopru_scadadata_ve_gec'ten TASINDI (Faz 1 saha-kanitli) —
    yeniden yazilmadi. UI kopyasi Anayasa Adim 3'te silinecek."""
    if not isinstance(df.index, pd.DatetimeIndex) or len(df) <= 1:
        return df
    full_range = pd.date_range(
        start=df.index.min(),
        end=df.index.max(),
        freq="1h",
        tz=df.index.tz,
    )
    df = df.reindex(full_range)
    df.index.name = "timestamp"
    # Gece saatlerinde NaN power_kw -> 0 doldur (gercekte uretim yok)
    # Gunduz NaN'lari NaN kalir (backend duser). Boylece index tam kalir
    # ama gunduzun tam satirlari kesintisiz olur -> %90+ tutarlilik.
    try:
        import pvlib
        solpos = pvlib.solarposition.get_solarposition(
            df.index, plant["lat"], plant["lon"],
        )
        is_night = solpos["apparent_elevation"] < -3.0
        night_nan_mask = is_night.values & df["power_kw"].isna().values
        df.loc[night_nan_mask, "power_kw"] = 0.0
    except Exception:
        # pvlib yoksa fallback: tum NaN'lari 0 yap (daha az temiz ama calisir)
        df["power_kw"] = df["power_kw"].fillna(0.0)
    return df


#: G2-C1 (C2-1, 24.11.2026): kalibrasyon penceresi, kendi NWP arşivinin başladığı kesimden (`acik_nwp.ARSIV_KESIM_UTC`) önceye
#: uzanmaz. Eskiden `scada_oku` tarih süzgeçsizdi: Karapınar'ın 31.12.2024'ten gelen 15.120 satırı meteo kapsamasını %4,5'e
#: düşürüyor, kalibrasyon hiç geçmiyordu. Ölçüm silinmez; yalnız bu uydurmanın penceresi kesilir (karne/uzlaştırma dokunulmaz).
MOD_B_ASGARI_SAAT = 100          # G2-C1 (C2-8): temizlenmiş GÜNDÜZ saat sayısı (motorun 100 saat eşiğiyle aynı; gece 0'ları saymaz)
MOD_B_SAPMA_TAVAN_PCT = 30.0     # G2-C1 (C2-8): uydurma sonrası |toplam sapma| bunu aşarsa «kör B» — kayıt yazılmaz
# B2 (v2.674 adayı, 01.12.2026) — kabul kapısı genişletmesi; gerekçe: Mod B denetimi (34/100) kapıda holdout tavanı ve champion/challenger yoktu.
MOD_B_HOLDOUT_WMAPE_TAVAN_PCT = 35.0   # = config.gate_mape_ceiling (mevcut mutlak tavan); Kıvanç 01.12 holdout 34,2 sınırda, Kasım işletme 24–26
MOD_B_CHALLENGER_TOLERANS_PT = 3.0     # yeni holdout ≤ önceki aktif holdout + 3 pt (= gate_min_improvement_pct simetriği); önceki yoksa serbest
MOD_B_HOLDOUT_ASGARI_SAAT = 72         # holdout en az 72 saat (calib_service HOLDOUT asgarisiyle aynı)
MOD_B_HOLDOUT_ASGARI_GUN = 10          # holdout en az 10 takvim günü (tek iki günlük hava rejimine kalibre olmasın)
ETA_BOS_KELEPCE = (0.70, 0.99)         # calibration.py fit kelepçesi; η kelepçeye dayanırsa parametre kimliklenmemiştir → ret


def kalibrasyon_penceresi(df: pd.DataFrame, kesim: pd.Timestamp | None = None) -> pd.DataFrame:
    """SAF (G2-C1). Ölçüm çerçevesini `kesim`'den (varsayılan: NWP arşiv başlangıcı) itibaren keser; kesim öncesi satır yoksa
    aynen döner. Index tz'siz ise UTC varsayılır."""
    if df is None or len(df) == 0 or not isinstance(df.index, pd.DatetimeIndex):
        return df
    if kesim is None:
        from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
        kesim = ARSIV_KESIM_UTC
    kesim = pd.Timestamp(kesim)
    kesim = kesim.tz_localize("UTC") if kesim.tzinfo is None else kesim.tz_convert("UTC")
    idx = df.index if df.index.tz is not None else df.index.tz_localize("UTC")
    return df.loc[idx >= kesim]


def mod_b_kapisi(n_valid_hours, holdout_wmape_pct, deviation_pct, onceki_holdout_wmape_pct=None, eta_bos=None,
                 holdout_saat=None, holdout_gun=None) -> tuple[bool, str]:
    """SAF (G2-C1, C2-8 + B2). Mod B kalite kapısı: (1) temizlenmiş gündüz saati ≥ MOD_B_ASGARI_SAAT, (2) örneklem dışı holdout metriği
    hesaplanabilmiş (yoksa iddia kanıtsız), (3) uydurma sonrası |toplam sapma| ≤ MOD_B_SAPMA_TAVAN_PCT,
    B2: (4) holdout WMAPE ≤ MOD_B_HOLDOUT_WMAPE_TAVAN_PCT, (5) holdout süresi ≥ 72 sa ∧ ≥ 10 gün (verildiyse), (6) η_BoS kelepçeye
    dayanmaz (verildiyse), (7) champion/challenger: yeni holdout ≤ önceki aktif holdout + MOD_B_CHALLENGER_TOLERANS_PT (önceki verildiyse).
    Format Lab vakası (8 saat, sapma −%98,6 ile Mod B yazıldı) ilk üçünde de düşer. Döner (geçti, neden)."""
    try:
        n = int(n_valid_hours or 0)
    except (TypeError, ValueError):
        n = 0
    if n < MOD_B_ASGARI_SAAT:
        return False, f"temiz gündüz saati {n} < {MOD_B_ASGARI_SAAT}"
    if holdout_wmape_pct is None or holdout_wmape_pct != holdout_wmape_pct:
        return False, "örneklem dışı holdout metriği hesaplanamadı"
    try:
        sap = abs(float(deviation_pct))
    except (TypeError, ValueError):
        return False, "uydurma sonrası sapma hesaplanamadı"
    if sap > MOD_B_SAPMA_TAVAN_PCT:
        return False, f"uydurma sonrası sapma %{sap:.1f} > %{MOD_B_SAPMA_TAVAN_PCT:.0f}"
    hw = float(holdout_wmape_pct)
    if hw > MOD_B_HOLDOUT_WMAPE_TAVAN_PCT:
        return False, f"holdout WMAPE %{hw:.1f} > %{MOD_B_HOLDOUT_WMAPE_TAVAN_PCT:.0f} tavanı"
    if holdout_saat is not None and int(holdout_saat) < MOD_B_HOLDOUT_ASGARI_SAAT:
        return False, f"holdout {int(holdout_saat)} sa < {MOD_B_HOLDOUT_ASGARI_SAAT} sa"
    if holdout_gun is not None and float(holdout_gun) < MOD_B_HOLDOUT_ASGARI_GUN:
        return False, f"holdout {float(holdout_gun):.1f} gün < {MOD_B_HOLDOUT_ASGARI_GUN} gün"
    if eta_bos is not None:
        e = float(eta_bos)
        lo, hi = ETA_BOS_KELEPCE
        if e <= lo + 1e-6 or e >= hi - 1e-6:
            return False, f"η_BoS {e:.3f} kelepçeye dayanıyor ({lo:.2f}–{hi:.2f}); parametre kimliklenmedi"
    if onceki_holdout_wmape_pct is not None and onceki_holdout_wmape_pct == onceki_holdout_wmape_pct:
        o = float(onceki_holdout_wmape_pct)
        if hw > o + MOD_B_CHALLENGER_TOLERANS_PT:
            return False, f"challenger holdout %{hw:.1f} > önceki aktif %{o:.1f} + {MOD_B_CHALLENGER_TOLERANS_PT:g} pt"
    return True, "kapı geçti"


SAMPIYON_TOLERANS_PT = 3.0   # C2: aday holdout WMAPE ≤ şampiyon + 3 pt (B2 challenger toleransıyla aynı; eşik değil, kıyas payı)


def sampiyon_karari(aday_wmape, sampiyon_wmape, *, sampiyon_var: bool, tolerans_pt: float = SAMPIYON_TOLERANS_PT) -> tuple[str, str]:
    """C2 (SAF). Champion/challenger: şampiyon yoksa aday şampiyon; aday skorlanamadıysa reddedilir (kanıtsız artefakt servis edilmez);
    şampiyon skorlanamadıysa (artefakt yüklenemez ∧ kayıtlı metrik yok) aday şampiyon olur (şampiyon zaten servis edemez);
    aday ≤ şampiyon + tolerans → şampiyon; aksi reddedildi (şampiyon korunur). Döner (karar, neden)."""
    if not sampiyon_var:
        return "sampiyon", "ilk artefakt (şampiyon yok)"
    if aday_wmape is None or aday_wmape != aday_wmape:
        return "reddedildi", "aday holdout skoru hesaplanamadı"
    if sampiyon_wmape is None or sampiyon_wmape != sampiyon_wmape:
        return "sampiyon", "şampiyon skorlanamadı (artefakt yüklenemez, kayıtlı metrik yok) — aday devralır"
    if float(aday_wmape) <= float(sampiyon_wmape) + tolerans_pt:
        return "sampiyon", f"aday %{float(aday_wmape):.2f} ≤ şampiyon %{float(sampiyon_wmape):.2f} + {tolerans_pt:g} pt"
    return "reddedildi", f"aday %{float(aday_wmape):.2f} > şampiyon %{float(sampiyon_wmape):.2f} + {tolerans_pt:g} pt — şampiyon korunur"


def sampiyon_holdout_wmape(model, meteo, scada, kesim_holdout, threshold_kw: float = 1.0) -> float | None:
    """C2: bir hibrit artefaktı adayın HOLDOUT diliminde (kesim_holdout'tan sonra) ölçümle skorlar — aday ve şampiyon için AYNI fonksiyon,
    aynı saatler, aynı eşik = eşdeğer doğrulama verisi. Model/meteo/ölçüm yoksa ya da ortak gündüz saati < 24 → None (uydurma yok)."""
    if model is None or kesim_holdout is None:
        return None
    try:
        from pvquant.pipeline.hybrid_ui import hybrid_forecast_hourly
        hh = hybrid_forecast_hourly(model, meteo)
        if hh is None or "p50_kw" not in hh:
            return None
        pred = pd.to_numeric(hh["p50_kw"], errors="coerce")
        y = pd.Series(scada.power_kw).dropna()
        kesim = pd.Timestamp(kesim_holdout)
        kesim = kesim.tz_localize("UTC") if kesim.tzinfo is None else kesim.tz_convert("UTC")
        y = y[y.index >= kesim]
        ortak = pred.index.intersection(y.index)
        if len(ortak) == 0:
            return None
        yy, pp = y.loc[ortak].astype(float), pred.loc[ortak].astype(float)
        m = (yy > threshold_kw) & pp.notna()
        if int(m.sum()) < 24 or float(yy[m].sum()) <= 0:
            return None
        return float((pp[m] - yy[m]).abs().sum() / yy[m].sum() * 100.0)
    except Exception:   # skorlama yardımcı; kalibrasyonu düşürmez → None = «bilinmiyor»
        return None


def _artefakt_yukle(yol):
    """C2: şampiyon artefaktını kıyas için yükler (yalnız kalibrasyon işi; servis yolu bekçi üzerinden ayrı). Yoksa/bozuksa None."""
    try:
        with open(yol, "rb") as f:
            return pickle.load(f)
    except Exception:
        return None


def onceki_aktif_holdout(tenant_id, plant_id) -> float | None:
    """B2: santralın aktif kalibrasyon kaydının örneklem dışı holdout WMAPE'si (champion); yoksa/eski kayıtta yoksa None (serbest geçiş)."""
    try:
        with tenant_baglami(tenant_id) as s:
            r = s.execute(text("SELECT quality_json FROM calibrations WHERE plant_id=:p AND active LIMIT 1"), {"p": plant_id}).first()
        q = (r.quality_json if r is not None else None) or {}
        v = q.get("wmape_holdout_pct") if isinstance(q, dict) else None
        return float(v) if v is not None else None
    except Exception:   # champion okunamazsa kapı serbest kalır (eski davranış)
        return None


def holdout_gun_sayisi(holdout: dict | None) -> float | None:
    """B2 (saf): holdout_bas/holdout_bit ISO → takvim günü (kesirli); alan yoksa None."""
    try:
        a, b = holdout.get("holdout_bas"), holdout.get("holdout_bit")   # type: ignore[union-attr]
        if not a or not b:
            return None
        return float((pd.Timestamp(b) - pd.Timestamp(a)).total_seconds() / 86400.0)
    except Exception:
        return None


_PANEL_TEKNOLOJISI = {"monofacial": "mono", "mono": "mono", "bifacial": "bifacial", "thin_film": "thin_film", "thinfilm": "thin_film"}


def panel_teknolojisi_bilgi(panel_tech) -> tuple[str, bool]:
    """SAF (G4-P0, 26.11.2026). (teknoloji, beyan_edildi). Beyansız/bilinmeyen panel → **mono** (bifacial kazancı YOK): eski varsayılan
    `bifacial`, beyanı olmayan santrala sessizce BF 0,7 kazancı yüklüyordu (araştırma havuzu PANEL_SOZLUGU_NOTU §2: pvlib/CEC/Sandia/
    PVGIS sözlükleri bilinmeyeni bifacial saymaz; Golden 33 «Unknown», CdTe ince film). Bilinmeyen = kazanç iddiası yok."""
    anahtar = str(panel_tech or "").strip().lower()
    if anahtar in _PANEL_TEKNOLOJISI:
        return _PANEL_TEKNOLOJISI[anahtar], True
    return "mono", False


def panel_teknolojisi(panel_tech) -> str:
    """SAF (G2-C1, C2-2; G4-P0). `plants.panel_tech` sözlüğü (`monofacial`/`bifacial`) → `PanelSpec.technology` Literal (`mono`/…).
    Bilinmeyen/boş → `mono` (G4-P0: beyansız santrala bifacial kazancı yüklenmez). Eskiden `monofacial` doğrudan geçiyor, Pydantic
    ValidationError hibrit eğitimi sessizce düşürüyordu (Golden 33, Format Lab, Kıvanç)."""
    return panel_teknolojisi_bilgi(panel_tech)[0]


PENCERELER = ("otomatik", "operasyonel", "tarihsel")


def pencere_sec(df: pd.DataFrame, plant: dict, pencere: str = "otomatik") -> tuple[pd.DataFrame, dict]:
    """SAF (08.12.2026, tarihsel kalibrasyon). Ölçüm çerçevesinden kalibrasyon penceresini ve sınıfını seçer:
    - `operasyonel`: NWP arşiv kesiminden (acik_nwp.ARSIV_KESIM_UTC) itibaren — kendi NWP'siyle, servisle aynı kaynak (G2-C1; eski davranış).
    - `tarihsel`: TÜM ölçüm (kesim öncesi dâhil) — meteo, geri dönüş zincirinden (CAMS / PVGIS / NASA POWER; kesim öncesi KENDİ arşivi hiçbir
      zaman okunmaz, `arsivden_gecmis` SQL'i `kosu_zamani >= kesim` ile dışlar). Yalnız geçmiş veri getiren yeni müşteri için.
    - `otomatik`: kesim sonrası temizlenmiş GÜNDÜZ saati < MOD_B_ASGARI_SAAT ve kesim öncesi ölçüm varsa `tarihsel`, aksi `operasyonel`.
    Kapı, eşik ve formül değişmez; yalnız hangi ölçüm aralığı ve hangi meteo kaynağıyla uydurulduğu (`bilgi`) künyeye yazılır."""
    if pencere not in PENCERELER:
        raise ValueError("pencere " + "|".join(PENCERELER))
    from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
    from pvquant.services.karne_kurali import GUNDUZ_ORAN
    kap = float(plant.get("capacity_kwp") or 0.0)
    bos = df is None or len(df) == 0 or not isinstance(df.index, pd.DatetimeIndex)
    op = kalibrasyon_penceresi(df) if not bos else df
    def _gunduz(x):
        if x is None or len(x) == 0 or "power_kw" not in x.columns:
            return 0
        return int((x["power_kw"].astype(float) > GUNDUZ_ORAN * kap).sum())
    n_op, n_top = _gunduz(op), _gunduz(df)
    idx = df.index if not bos else None
    kesim_oncesi = bool(idx is not None and (idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")).min() < ARSIV_KESIM_UTC)
    sinif = pencere
    if pencere == "otomatik":
        sinif = "tarihsel" if (n_op < MOD_B_ASGARI_SAAT and kesim_oncesi) else "operasyonel"
    elif pencere == "tarihsel" and not kesim_oncesi:
        sinif = "operasyonel"   # kesim öncesi ölçüm yoksa tarihsel pencere operasyonelle aynıdır
    sec = df if sinif == "tarihsel" else op
    bilgi = {"sinif": sinif, "istenen": pencere, "kesim_utc": str(ARSIV_KESIM_UTC), "kesim_oncesi_olcum": kesim_oncesi,
             "n_gunduz_operasyonel": n_op, "n_gunduz_toplam": n_top,
             "bas": (str(sec.index.min()) if sec is not None and len(sec) else None), "bit": (str(sec.index.max()) if sec is not None and len(sec) else None)}
    return sec, bilgi


def pencere_durumu_ozeti(bilgi: dict) -> dict:
    """SAF (13.12.2026 K-3). `pencere_sec` bilgisini panelin «Kalibrasyon penceresi» satırlarına çevirir: otomatik sınıf, işletme dönemi
    (kesim sonrası) temiz gündüz saati ve Mod B ASGARİ örneklemi (MOD_B_ASGARI_SAAT). İlerleme yalnız ÖRNEKLEM ilerlemesidir — Mod B kaydı
    ayrıca holdout (≥72 sa / ≥10 gün) ve tavan kapılarına bağlıdır; bu sözlük uygunluk/doğruluk iddiası taşımaz. Eşik/kapı değişmez."""
    n_op = int(bilgi.get("n_gunduz_operasyonel") or 0)
    asgari = int(MOD_B_ASGARI_SAAT)
    return {"sinif_otomatik": bilgi.get("sinif"), "kesim_utc": bilgi.get("kesim_utc"), "kesim_oncesi_olcum": bool(bilgi.get("kesim_oncesi_olcum")),
            "n_gunduz_operasyonel": n_op, "n_gunduz_toplam": int(bilgi.get("n_gunduz_toplam") or 0), "asgari_gunduz_saat": asgari,
            "orneklem_tamam": n_op >= asgari, "ilerleme_pct": int(min(100, round(100.0 * n_op / asgari))) if asgari else None,
            "not": "asgari örneklem; Mod B kaydı ayrıca holdout (≥72 sa / ≥10 gün) ve tavan kapılarına bağlıdır — uygunluk iddiası değildir"}


def pencere_durumu(tenant_id, plant: dict) -> dict:
    """13.12.2026 K-3: santralın ölçümünden (scada_oku) otomatik pencere seçimi ve işletme dönemi örneklem ilerlemesi; salt okunur,
    hesaplanamazsa {'hata': …} (panel «—» gösterir, uydurma yok)."""
    try:
        _, bilgi = pencere_sec(scada_oku(tenant_id, plant["id"]), plant, "otomatik")
        return pencere_durumu_ozeti(bilgi)
    except Exception as e:   # noqa: BLE001 — bilgi amaçlı; kalibrasyon özetini düşürmez
        return {"hata": f"{type(e).__name__}: {e}"[:160]}


def _scada_data(tenant_id, plant, *, kirpma_dondur: bool = False, pencere: str = "operasyonel"):
    df, pb = pencere_sec(scada_oku(tenant_id, plant["id"]), plant, pencere)   # G2-C1: operasyonel pencere arşiv kesiminden başlar; tarihsel = tüm ölçüm
    # v2.254 (Dalga 3.9): AC tavanında kırpılmış saatler kalibrasyona GİRMEZ — tavanlı güç DC fiziğini
    # yansıtmaz, eta_bos/BG uydurmasını aşağı çeker. Ölçüm silinmez; yalnız bu uydurmada NaN (gündüz NaN
    # → motor düşer). Karne bu saatleri saymaya devam eder (tahmin de tavanı modellemeli).
    kirpma_pw = None
    if "kirpma" in df.columns:
        m = df["kirpma"].fillna(False).astype(bool)
        kirpma_pw = df.loc[m, "power_kw"].dropna().copy()   # B4: kırpılmış saatlerin ölçümü holdout KIYASI için saklanır (uydurmaya girmez)
        df.loc[m, "power_kw"] = float("nan")
    df = _kalibrasyon_izgarasi(df, plant)
    def _o(k):
        return df[k] if k in df.columns and df[k].notna().any() else None
    scada = SCADAData(
        power_kw=df["power_kw"], energy_kwh=_o("energy_kwh"),
        poa_irradiance=_o("poa_wm2"), temp_ambient=_o("t_air"),
        temp_module=_o("t_module"), wind_speed=_o("wind_ms"),
        plant_name=plant["name"], timestep_minutes=60,
    )
    return (scada, kirpma_pw, pb) if kirpma_dondur else scada


def onceki_aktif_meteo_kaynagi(tenant_id, plant_id) -> dict | None:
    """08.12 tarihsel kalibrasyon: aktif (şampiyon) kalibrasyonun meteo kaynağı ve pencere sınıfı (quality_json); okunamazsa None."""
    try:
        with tenant_baglami(tenant_id) as s:
            r = s.execute(text("SELECT quality_json FROM calibrations WHERE plant_id=:p AND active LIMIT 1"), {"p": plant_id}).first()
        q = (r.quality_json if r is not None else None) or {}
        if not isinstance(q, dict) or not q:
            return None
        return {"meteo_kaynak": q.get("meteo_kaynak"), "sinif": (q.get("pencere") or {}).get("sinif", "operasyonel")}
    except Exception:
        return None


def onceki_aktif_parametreler(tenant_id, plant_id) -> dict | None:
    """13.12.2026 K-2: aktif (şampiyon) kalibrasyonun fizik parametreleri (params_json.eta_bos, .bg) — ortak holdout'ta yeniden skorlamak için;
    okunamazsa/eksikse None (kıyas yapılamaz → devir doğrulanamaz)."""
    try:
        with tenant_baglami(tenant_id) as s:
            r = s.execute(text("SELECT params_json FROM calibrations WHERE plant_id=:p AND active LIMIT 1"), {"p": plant_id}).first()
        pj = (r.params_json if r is not None else None) or {}
        if not isinstance(pj, dict) or pj.get("eta_bos") is None or pj.get("bg") is None:
            return None
        return {"eta_bos": float(pj["eta_bos"]), "bg": float(pj["bg"])}
    except Exception:
        return None


def _meteo(plant, df_index, meteo_plan: dict | None = None):
    """Kalibrasyon dönemi meteosu. 08.12 M2: `meteo_plan` ({ghi,temp,wind}: 'otomatik' | kaynak anahtarı) verilirse ve otomatik değilse
    `meteo_motoru.getir` doğrudan çağrılır (bileşen bağımsız elle seçim; seçilen kaynak kapsamıyorsa None → OpenMeteoError, sessiz ikame YOK).
    Plan yok/otomatik → eski yol (get_historical → gecmis → motor otomatik, birebir)."""
    start = df_index.min().strftime("%Y-%m-%d")
    end = df_index.max().strftime("%Y-%m-%d")
    plan = meteo_plani(meteo_plan)
    if plan is not None and not plan.otomatik_mi:
        from pvquant.io import meteo_motoru
        md = meteo_motoru.getir(plant["lat"], plant["lon"], start, end, plan=plan)
        if md is None:
            raise OpenMeteoError(f"elle seçilen meteo kaynakları {start}..{end} dönemini kapsamıyor (plan {plan.sozluk()}); başka kaynak konmadı")
        return _yagis_kar(md, plant, start, end)
    md = OpenMeteoClient().get_historical(
        latitude=plant["lat"], longitude=plant["lon"],
        start_date=start, end_date=end,
    )
    return _yagis_kar(md, plant, start, end)


def _yagis_kar(md, plant, start: str, end: str):
    """17.12.2026: santral künyesi kirlenme (Kimber) ya da kar (NREL) modeli istiyorsa ERA5-Land yağış/kar serileri eklenir; istemiyorsa
    künye «istenmedi». Kaynak seçimi/çekirdek değişmez; girdi yoksa model pasif kalır ve künye bunu söyler (girdi_yok)."""
    if md is None or getattr(md, "kunye", None) is None:
        return md
    try:
        spec = _plant_spec(plant)
        kirlenme = getattr(spec, "soiling_model", "none") == "kimber"
        kar = getattr(spec, "kar_model", "none") == "nrel"
    except Exception:   # noqa: BLE001
        kirlenme = kar = False
    from pvquant.io import meteo_motoru
    return meteo_motoru.yagis_kar_ekle(md, plant["lat"], plant["lon"], start, end, kirlenme=kirlenme, kar=kar)


def meteo_plani(meteo_plan):
    """SAF (M2): sözlük/None/Plan → doğrulanmış `meteo_motoru.Plan` ya da None (plan yok). Bilinmeyen kaynak/bileşen → ValueError (sunucu tarafı doğrulama)."""
    if meteo_plan is None:
        return None
    from pvquant.io.meteo_motoru import Plan
    if isinstance(meteo_plan, Plan):
        return meteo_plan.dogrula()
    izinli = {"ghi", "temp", "wind"}
    fazla = set(meteo_plan) - izinli
    if fazla:
        raise ValueError(f"meteo planında bilinmeyen alan: {sorted(fazla)} (izinli: ghi, temp, wind)")
    return Plan(**{k: (v or "otomatik") for k, v in meteo_plan.items()}).dogrula()


# --- M6 (16.12.2026) Adaptif Meteoroloji: KALICI müşteri tercihi -------------------------------------------------------------
# M2 planı yalnız tek koşu için gönderiliyordu; sayfa yenilenince ve aylık otomatik kalibrasyonda tercih kayboluyordu. Tercih
# plants.params_json["meteo_tercih"] altında saklanır: {"plan": {ghi,temp,wind} | None (= otomatik), "pencere": otomatik|operasyonel|
# tarihsel, "guncelleme": ISO, "guncelleyen": kullanıcı}. Çekirdek/eşik/kaynak sırası DEĞİŞMEZ: tercih yalnız kalibre_et'e geçen plan/pencere.
METEO_TERCIH_ANAHTAR = "meteo_tercih"
PENCERELER = ("otomatik", "operasyonel", "tarihsel")


def meteo_tercihi_oku(plant: dict | None) -> dict | None:
    """SAF. params_json'daki kayıtlı tercihi doğrulayıp döner; yoksa/bozuksa None (= otomatik; sessiz ikame değil, çağıran künyeye yazar)."""
    pj = (plant or {}).get("params_json") if isinstance(plant, dict) else None
    t = pj.get(METEO_TERCIH_ANAHTAR) if isinstance(pj, dict) else None
    if not isinstance(t, dict):
        return None
    plan = t.get("plan")
    try:
        p = meteo_plani(plan) if plan else None
    except ValueError:
        return None
    pencere = t.get("pencere") or "otomatik"
    if pencere not in PENCERELER:
        return None
    sozluk = p.sozluk() if p is not None else None
    if sozluk and all(v == "otomatik" for v in sozluk.values()):
        sozluk = None
    return {"plan": sozluk, "pencere": pencere, "guncelleme": t.get("guncelleme"), "guncelleyen": t.get("guncelleyen")}


def meteo_tercihi_yaz(tenant_id, plant_id: str, plan: dict | None, pencere: str = "otomatik", *, aktor_id=None) -> dict:
    """Tercihi doğrulayıp params_json'a yazar (plan None ve pencere otomatik → kayıt silinir = otomatiğe dön). ValueError → çağıran 422."""
    import datetime as _dt
    from pvquant.services import plant_service as _ps
    if pencere not in PENCERELER:
        raise ValueError(f"pencere geçersiz: {pencere!r} (izinli: {', '.join(PENCERELER)})")
    p = meteo_plani(plan) if plan else None
    sozluk = p.sozluk() if p is not None and not p.otomatik_mi else None
    if sozluk is None and pencere == "otomatik":
        _ps.params_birlestir(tenant_id, plant_id, **{METEO_TERCIH_ANAHTAR: None})
        return {"plan": None, "pencere": "otomatik", "guncelleme": None, "guncelleyen": None}
    kayit = {"plan": sozluk, "pencere": pencere, "guncelleme": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), "guncelleyen": aktor_id}
    _ps.params_birlestir(tenant_id, plant_id, **{METEO_TERCIH_ANAHTAR: kayit})
    return kayit


def tercihli_kalibre_et(tenant_id, plant: dict, hibrit: bool = False, **kw) -> dict:
    """Otomatik/aylık kalibrasyon: kayıtlı müşteri tercihi varsa onunla, yoksa otomatik zincirle `kalibre_et`. Sonuca
    `meteo_tercih_kaynagi` ('kayitli' | 'otomatik') eklenir — şeffaflık: istenen/kullanılan künyesi zaten kalibre_et'te."""
    t = meteo_tercihi_oku(plant)
    if t is None:
        r = kalibre_et(tenant_id, plant, hibrit, **kw)                       # tercih yok → çağrı imzası BİREBİR eski (sahte/kapalı kalibre_et'ler bozulmaz)
    else:
        r = kalibre_et(tenant_id, plant, hibrit, pencere=t["pencere"], meteo_plan=t["plan"], **kw)
    if isinstance(r, dict):
        r["meteo_tercih_kaynagi"] = "kayitli" if t else "otomatik"
        r["meteo_tercih"] = t
    return r


def _plant_spec(plant) -> PlantSpec:
    """Geriye uyumlu ad (v2.597): tek kaynak `plant_spec_service.plant_spec_kur`; kalibrasyonsuz spec."""
    return plant_spec_kur(plant)


def _pj(plant) -> dict:
    """Geriye uyumlu ad (v2.597): `plant_spec_service.params_json`."""
    return params_json(plant)


def fizik_terimleri(tenant_id, plant_id) -> dict:
    """v2.255 — UI sözlüğü: IAM/spektral (santral) + kt referansı (ayar)."""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    from pvquant.config import get_settings
    with tenant_baglami(tenant_id) as s:
        pj = s.execute(text("SELECT params_json FROM plants WHERE id=:p"), {"p": plant_id}).scalar()
    pj = _pj({"params_json": pj})
    return {"iam": pj.get("iam_model") or "none", "spektral": pj.get("spectral_model") or "none",
            "kirlenme": pj.get("soiling_model") or "none", "kar": pj.get("kar_model") or "none",
            "kt_referans": get_settings().kt_referans}


def _pencere_gun(index) -> int | None:
    """v2.175: kalibrasyon penceresi (takvim günü) — kalibrasyonun GERÇEKTEN
    kullandığı ızgaranın ucundan uca aralığı. Gömülü 120 değil, iddia değil,
    ÖLÇÜM: rapor kontratındaki calibration.window_days bunu taşır; s09
    altyazısının ', N gün' iddiası ve D5'in tavan denetimi (saat ≤ gün×14)
    bu ölçüme dayanır. Boş/tekil indekste None — uydurma pencere yok
    (dürüst-eksiklik: iddia yoksa kart pencereyi söylemez, D5 uyarır)."""
    try:
        if index is None or len(index) < 2:
            return None
        return int((index.max() - index.min()).days) + 1
    except (TypeError, AttributeError, ValueError):
        return None


#: v2.380 (bulgu 31): AYLIK (cron) kalibrasyonun tazelik eşiği — son ölçüm
#: bundan eskiyse yeniden kalibrasyon koşmaz, MEVCUT ayar korunur. 1 Eki
#: canlı: 639 gündür veri gelmeyen kobay ay-başı cron'uyla Mod B'ye geçip
#: %98,6 sapmalı karne üretti. Sapma katmanının 3 günlük tazelik bekçisi
#: vardı (v2.274), kalibrasyonun HİÇ yoktu. Panelden ELLE kalibrasyon bu
#: eşiğe takılmaz — kullanıcı elindeki veriyle bilinçli kalibre edebilir.
KALIBRASYON_TAZELIK_GUN = 60


def kalibrasyon_bayat_mi(son_ts, simdi=None) -> tuple[bool, str]:
    """SAF: cron kalibrasyonu için tazelik hükmü. (bayat_mi, neden) döner."""
    if son_ts is None:
        return True, "hiç ölçüm yok"
    simdi = simdi or pd.Timestamp.now(tz="UTC")
    son = pd.Timestamp(son_ts)
    if son.tzinfo is None:
        son = son.tz_localize("UTC")
    yas = (simdi - son).days
    if yas > KALIBRASYON_TAZELIK_GUN:
        return True, f"son ölçüm {yas} gün önce (>{KALIBRASYON_TAZELIK_GUN})"
    return False, f"son ölçüm {yas} gün önce"


HOLDOUT_PAY = 0.2            # Faz 0 P0-04 (karar C4-1, 21.11): zaman sırasıyla son %20 holdout
HOLDOUT_ASGARI_SAAT = 72     # holdout diliminde bundan az geçerli saat varsa metrik yazılmaz (sayı uydurulmaz)


def _kronolojik_holdout(scada, meteo, plant_spec, *, threshold_kw: float = 1.0, pay: float = HOLDOUT_PAY, asgari_saat: int = HOLDOUT_ASGARI_SAAT,
                        temizle: bool = True, kirpma_pw=None, sampiyon_params: dict | None = None, ortak_kesim=None) -> dict:
    """Faz 0 P0-04 (karar C4-1, 21.11.2026). ÜRETİM PARAMETRELERİNE DOKUNMAZ: pencere zaman sırasıyla (1−pay)/pay bölünür, ilk dilimle
    İKİNCİ (atılacak) bir uydurma yapılır, son dilimde `validate` koşulur. Dönen MAPE/WMAPE örneklem dışıdır; `kalibre_et`'in tüm
    pencereyle uydurduğu η_BoS/BG değişmez (bu fonksiyon girdilerini değiştirmez, çıktısı yalnız quality_json'a yazılır).
    Yetersiz veri / hata → metrik None + `holdout_not` (kalibrasyon düşmez)."""
    import time
    from pvquant.io.scada import SCADAData
    from pvquant.pipeline.forecast import forecast_7day
    from pvquant.validation.metrics import validate
    t0 = time.perf_counter()
    bos = {"mape_holdout_pct": None, "wmape_holdout_pct": None, "holdout_saat": None, "holdout_egitim_saat": None,
           "holdout_bas": None, "holdout_bit": None, "holdout_pay": pay, "holdout_sure_sn": None}
    pw = scada.power_kw.dropna().sort_index()
    if len(pw) < 2 * asgari_saat:
        return {**bos, "holdout_not": f"holdout için yetersiz ölçüm ({len(pw)} saat < {2 * asgari_saat})"}
    kesim = pw.index[int(len(pw) * (1.0 - pay))]
    def _dilim(s, egitim: bool):
        if s is None:
            return None
        return s[s.index < kesim] if egitim else s[s.index >= kesim]
    # QA C4-6: eğitim ızgarası NaN'lı ORİJİNAL seriden kesilir (dropna ızgarayı deler, zaman adımı denetimi düşer); pw yalnız kesim/holdout gerçeği için
    scada_e = SCADAData(power_kw=_dilim(scada.power_kw, True), energy_kwh=_dilim(scada.energy_kwh, True), poa_irradiance=_dilim(scada.poa_irradiance, True),
                        temp_ambient=_dilim(scada.temp_ambient, True), temp_module=_dilim(scada.temp_module, True), wind_speed=_dilim(scada.wind_speed, True),
                        plant_name=scada.plant_name, timestep_minutes=scada.timestep_minutes)
    try:
        cr_e = calibrate_from_scada(scada=scada_e, historical_meteo=meteo, plant=plant_spec, fit_bg=True, fit_eta_bos=True, clean_outliers=temizle,   # üretimle aynı bayraklar
                                    threshold_kw=threshold_kw)
    except ValueError as e:   # «Yetersiz veri» gibi beklenen durumlar
        return {**bos, "holdout_not": f"eğitim dilimi uydurulamadı: {e}"}
    pred = forecast_7day(meteo, cr_e.plant, measured_poa=scada.poa_irradiance).hourly["p_ac_kw"]
    gercek = _dilim(pw, False)
    ortak = pred.index.intersection(gercek.index)
    if len(ortak) < asgari_saat:
        return {**bos, "holdout_not": f"holdout diliminde ortak saat yetersiz ({len(ortak)} < {asgari_saat})"}
    rep = validate(pred.loc[ortak], gercek.loc[ortak], threshold=threshold_kw)
    if int(rep.n_samples) < asgari_saat:   # eşik üstü (gündüz) geçerli saat sayısı; gece saatleri metrik tabanına girmez
        return {**bos, "holdout_not": f"holdout diliminde geçerli saat yetersiz ({int(rep.n_samples)} < {asgari_saat})"}
    wm = getattr(rep, "wmape_pct", None)
    wm = None if wm is None or wm != wm else float(wm)   # NaN → None
    out = {"mape_holdout_pct": float(rep.mape_pct), "wmape_holdout_pct": wm, "holdout_saat": int(rep.n_samples), "holdout_egitim_saat": int(cr_e.n_valid_hours),
           "holdout_bas": kesim.isoformat(), "holdout_bit": gercek.index.max().isoformat(), "holdout_pay": pay,
           "holdout_sure_sn": round(time.perf_counter() - t0, 2), "holdout_not": None}
    # B4 (POA tutarlılığı): eğitim/holdout ÖLÇÜLEN POA ile, servis NWP (Perez) POA ile koşar. Aynı holdout diliminde servis yolunun
    # metriği de ölçülür (uydurma değişmez; yalnız ikinci tahmin). POA ölçümü yoksa iki yol aynıdır.
    poa_var = scada.poa_irradiance is not None and bool(pd.Series(scada.poa_irradiance).notna().any())
    out["poa_kaynagi"] = "olculen" if poa_var else "nwp_perez"
    if poa_var:
        try:
            pred_s = forecast_7day(meteo, cr_e.plant).hourly["p_ac_kw"]
            rep_s = validate(pred_s.loc[ortak], gercek.loc[ortak], threshold=threshold_kw)
            ws = getattr(rep_s, "wmape_pct", None)
            out["wmape_holdout_nwp_poa_pct"] = None if ws is None or ws != ws else float(ws)
        except Exception as e:   # ölçüm yardımcı
            out["wmape_holdout_nwp_poa_pct"] = None
            out["poa_not"] = f"servis POA holdout hesaplanamadı: {type(e).__name__}"
    else:
        out["wmape_holdout_nwp_poa_pct"] = wm
    # B4 (kırpma): AC tavanında kırpılmış saatler uydurmaya girmez; holdout'ta tavanla KIYAS için geri eklenir (tahmin tavanı modelliyorsa
    # metrik yakın kalır; ac_limit_kw tanımsızsa tahmin tavanı bilemez → uyarı).
    # 13.12.2026 K-2 (devir kıyası): şampiyon parametreleri verildiyse aday (eğitim dilimi uydurması, cr_e) ve şampiyon AYNI holdout satırlarında,
    # AYNI meteoyla ve yalnız KESİM SONRASI (kendi NWP arşivi; sızıntısız) dilimde skorlanır — kaynak/pencere farklı olsa da kıyas elma/elma.
    # Üretim parametreleri (cr) değişmez; eşik/tolerans burada uygulanmaz (yalnız ölçüm), karar kalibre_et'te MOD_B_CHALLENGER_TOLERANS_PT ile.
    if sampiyon_params is not None:
        out["ortak_holdout"] = _ortak_holdout_skoru(pred, gercek, ortak, meteo, plant_spec, scada, sampiyon_params, ortak_kesim, threshold_kw, asgari_saat)
    out["holdout_kirpma_saat"] = 0
    out["wmape_holdout_kirpma_dahil_pct"] = None
    if kirpma_pw is not None and len(kirpma_pw):
        kp = pd.Series(kirpma_pw).dropna()
        kp = kp[kp.index >= kesim]
        kp = kp[~kp.index.isin(gercek.index)]
        ortak_k = pred.index.intersection(kp.index)
        out["holdout_kirpma_saat"] = len(ortak_k)
        if len(ortak_k):
            g2 = pd.concat([gercek.loc[ortak], kp.loc[ortak_k]]).sort_index()
            rep_k = validate(pred.loc[g2.index], g2, threshold=threshold_kw)
            wk = getattr(rep_k, "wmape_pct", None)
            out["wmape_holdout_kirpma_dahil_pct"] = None if wk is None or wk != wk else float(wk)
            if getattr(plant_spec, "p_ac_clip_kw", None) is None:
                out["kirpma_uyari"] = (f"AC tavanı (ac_limit_kw) tanımsız; holdout'ta {len(ortak_k)} kırpılmış saat var — tahmin tavanı modelleyemez, "
                                       "tavan saatlerinde fazla tahmin beklenir")
    return out


def _ortak_holdout_skoru(pred_aday, gercek, ortak, meteo, plant_spec, scada, sampiyon_params: dict, ortak_kesim, threshold_kw: float, asgari_saat: int) -> dict:
    """13.12.2026 K-2 (SAF). Adayın holdout tahmini (`pred_aday`, eğitim dilimi uydurması) ile şampiyonun (eta_bos/bg) AYNI meteo ve AYNI
    gerçekleşen satırlarında, `ortak_kesim` (varsayılan NWP arşiv kesimi) SONRASI dilimde WMAPE'si. Dilim < asgari_saat → skor yok + sebep
    (sayı uydurulmaz). Şampiyon kendi eğitim dönemiyle örtüşen saatlerde avantajlı olabilir (örneklem içi) — kıyas bu yüzden adaya karşı
    MUHAFAZAKÂRDIR: yanlış pozitif devir üretmez."""
    from dataclasses import replace as _rep
    from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
    from pvquant.pipeline.forecast import forecast_7day
    from pvquant.validation.metrics import validate
    kesim = pd.Timestamp(ARSIV_KESIM_UTC if ortak_kesim is None else ortak_kesim)
    kesim = kesim.tz_localize("UTC") if kesim.tzinfo is None else kesim.tz_convert("UTC")
    bos = {"aday_wmape_pct": None, "sampiyon_wmape_pct": None, "saat": 0, "bas": None, "bit": None, "kesim_utc": kesim.isoformat(),
           "sampiyon_eta_bos": sampiyon_params.get("eta_bos"), "sampiyon_bg": sampiyon_params.get("bg"), "not": None}
    try:
        ix = pd.DatetimeIndex(ortak)
        ix_pc = ix[ix >= kesim]
        if len(ix_pc) < asgari_saat:
            return {**bos, "saat": int(len(ix_pc)), "not": f"ortak kesim-sonrası holdout yetersiz ({len(ix_pc)} saat < {asgari_saat})"}
        spec_s = _rep(plant_spec, eta_bos=float(sampiyon_params["eta_bos"]), bifacial_gain_geometric=float(sampiyon_params["bg"]))
        pred_s = forecast_7day(meteo, spec_s, measured_poa=scada.poa_irradiance).hourly["p_ac_kw"]
        g = gercek.loc[ix_pc]
        rep_a = validate(pred_aday.loc[ix_pc], g, threshold=threshold_kw)
        rep_s = validate(pred_s.loc[ix_pc], g, threshold=threshold_kw)
        if int(rep_a.n_samples) < asgari_saat or int(rep_s.n_samples) < asgari_saat:
            return {**bos, "saat": int(min(rep_a.n_samples, rep_s.n_samples)), "not": f"ortak dilimde geçerli (gündüz) saat yetersiz (< {asgari_saat})"}
        def _f(v):
            return None if v is None or v != v else float(v)
        return {**bos, "aday_wmape_pct": _f(getattr(rep_a, "wmape_pct", None)), "sampiyon_wmape_pct": _f(getattr(rep_s, "wmape_pct", None)),
                "saat": int(rep_a.n_samples), "bas": ix_pc.min().isoformat(), "bit": ix_pc.max().isoformat()}
    except Exception as e:   # ölçüm yardımcı; kalibrasyonu düşürmez, ama devir DOĞRULANAMAMIŞ sayılır
        return {**bos, "not": f"ortak holdout hesaplanamadı: {type(e).__name__}: {e}"[:200]}


def kimliklenebilirlik_kunyesi(plant_spec, poa_kaynagi: str, kirpma_saat: int, ac_limit_kw) -> tuple[dict, list[str]]:
    """B4 (SAF). Parametre kimliklenebilirliği ve POA tutarlılığı KÜNYESİ (uydurma davranışı değişmez; çekirdek sınırı: η/BG ardışık uydurma
    kapsamı yalnız ayrı onayla değişir). Döner (kunye, uyarılar)."""
    bif = bool(getattr(plant_spec, "is_bifacial", False))
    k = {"eta_bos_uyduruldu": True, "bg_uyduruldu": bif, "bg_sabit": not bif,
         "not": ("η_BoS ve BG ardışık uyduruldu; arka yüz ışınım ölçümü olmadan BG, η ile tam ayrışmaz (kimliklenebilirlik sınırlı)" if bif
                 else "monofacial: yalnız η_BoS uyduruldu (tek parametre, kimliklenebilir)"),
         "poa_kaynagi": poa_kaynagi, "servis_poa": "nwp_perez", "poa_uyumsuz": poa_kaynagi == "olculen",
         "ac_limit_kw": ac_limit_kw, "kirpma_saat_holdout": kirpma_saat or 0}
    uy = []
    if k["poa_uyumsuz"]:
        uy.append("POA: kalibrasyon ölçülen POA ile, servis NWP (Perez) POA ile koşar — holdout'ta iki yol ayrı ölçüldü (wmape_holdout_nwp_poa_pct)")
    if bif:
        uy.append("bifacial: BG ve η_BoS birlikte uyduruldu; BG'nin ayrı kimliklenmesi için arka yüz ölçümü yok")
    if ac_limit_kw is None and (kirpma_saat or 0) > 0:
        uy.append("ac_limit_kw tanımsız ama kırpılmış saat var — AC tavanı santral kaydına girilmeli")
    return k, uy


def _servis_kalibrasyonu(tenant_id, plant_id) -> dict | None:
    """07.12.2026 (B/C ayrışması): Mod B kapısı düştüğünde hibritin fizik tabanı = ŞU AN servis edilen (aktif) kalibrasyon.
    Yoksa ya da η_BoS/BG okunamıyorsa None → çağıran fail-closed davranır (hibrit EĞİTİLMEZ, artefakt yazılmaz)."""
    r = aktif_kalibrasyon(tenant_id, plant_id)
    if r is None:
        return None
    pj = r.params_json if isinstance(r.params_json, dict) else (json.loads(r.params_json) if r.params_json else {})
    if pj.get("eta_bos") is None or pj.get("bg") is None:
        return None
    return {"kalibrasyon_id": str(r.id), "eta_bos": float(pj["eta_bos"]), "bg": float(pj["bg"]), "mode": r.mode,
            "created_at": (r.created_at.isoformat() if getattr(r, "created_at", None) else None), "kaynak": "sampiyon"}


def _hibrit_degerlendir(plant: dict, scada, meteo, servis: dict):
    """Hibrit eğitimi + mevcut C kabul kapısı (mutlak WMAPE tavanı + asgari göreli iyileşme; eşikler ayardan, DEĞİŞMEZ).
    07.12 ayrışma: eğitim `sabit_fizik` ile servis edilen Mod B kalibrasyonunun η_BoS/BG'sine bağlanır (fizik yeniden uydurulmaz) —
    aday, müşteriye servis edilen fiziğin rezidüelini öğrenir; Mod B challenger reddedilmiş olsa bile şampiyon tabanı kullanılır.
    Döner (gate, hyb|None, res); eğitim istisnası run_hybrid_training içinde yutulur → gate.hata=True (kapı reddi değil)."""
    res = run_hybrid_training(
        scada=scada, historical_meteo=meteo,
        plant_ctx={
            "capacity_kwp": plant["capacity_kwp"],
            "latitude": plant["lat"], "longitude": plant["lon"],
            "timezone": plant["tz"],
            "tilt": egim_azimut(plant)[0],
            "azimuth": egim_azimut(plant)[1],
            "panel_technology": panel_teknolojisi(plant.get("panel_tech")),   # G2-C1 (C2-2): monofacial → mono
            # B-1 v2.27: AC tavanı kaynağı → PlantProfile ailesi
            "ac_limit_kw": plant.get("ac_limit_kw"),
        },
        plant_name=plant["name"],
        sabit_fizik={"eta_bos": servis["eta_bos"], "bg": servis["bg"], "kalibrasyon_id": servis["kalibrasyon_id"]},
    )
    # v2.40: kapi cift kosullu — GORELI iyilesme YETMEZ, MUTLAK taban sart.
    # %35 ustu holdout MAPE "kullanilabilir model" degildir; kapi kapali
    # kalir, sistem Mod B'de durur ve sebep karneye yazilir.
    from pvquant.config import get_settings as _gs
    _cfg = _gs()
    HIBRIT_MUTLAK_TAVAN = _cfg.gate_mape_ceiling          # v2.53: ayardan
    HIBRIT_MUTLAK_TAVAN_WMAPE = _cfg.gate_wmape_ceiling   # v2.53: ayardan
    _w = getattr(res, "holdout_wmape_pct", None)
    _pw_bloklu = None
    _sd = None
    if _cfg.secim_dogrulama == "mevsim_bloklu":   # 26.11: kapı holdout'u zaman sıralı mevsim blokları (eşikler aynı); başarısızsa eski yola düşer
        try:
            from pvquant.services import secim_dogrulama as _sdm
            _m_b, _m_c = _sdm.uretim_degerlendiriciler(scada, meteo, _plant_spec(plant), plant_ctx={
                "capacity_kwp": plant["capacity_kwp"], "latitude": plant["lat"], "longitude": plant["lon"], "timezone": plant["tz"],
                "tilt": egim_azimut(plant)[0], "azimuth": egim_azimut(plant)[1],   # sıfır değer tuzağı: tek yardımcı (test_plant_spec_sifir_degerler)
                "panel_technology": panel_teknolojisi(plant.get("panel_tech")), "ac_limit_kw": plant.get("ac_limit_kw")},
                plant_name=plant["name"], threshold_kw=1.0)
            _sd = _sdm.degerlendir(scada.power_kw.index, scada.power_kw, _m_b, _m_c, esik_kw=1.0)
        except Exception as e:  # doğrulama yardımcı; kalibrasyonu düşürmez, eski yol kalır
            _sd = {"hata": f"{type(e).__name__}: {e}"[:200]}
        if _sd and _sd.get("C") is not None:
            _w = _sd["C"]["wmape"]
            _pw_bloklu = _sd["B"]["wmape"]
    _wtxt = f"{_w:.1f}" if _w is not None else "yok"
    _taban_ok = ((_w <= HIBRIT_MUTLAK_TAVAN_WMAPE) if _w is not None
                 else (res.holdout_mape_pct is not None
                       and res.holdout_mape_pct <= HIBRIT_MUTLAK_TAVAN))
    # v2.51-C: goreli esik de WMAPE diline tasinir. Ayrisma vakasi #1
    # kaniti: ayni holdout'ta MAPE-iyilesmesi %-43 derken WMAPE
    # hibriti 0,23p onde gormustu — kapi karari yanlis dilden geliyordu.
    _pw = _pw_bloklu if _pw_bloklu is not None else getattr(res, "physics_wmape_pct", None)
    _w_iyi = (float((_pw - _w) / _pw * 100.0)
              if (_w is not None and _pw is not None and _pw > 0) else None)
    _iyi_etkin = _w_iyi if _w_iyi is not None else res.improvement_pct
    _iyi_dil = "WMAPE" if _w_iyi is not None else "MAPE (yedek yol)"
    _ortak = {
        "iyilesme_pct": res.improvement_pct,
        "wmape_iyilesme_pct": _w_iyi,
        "holdout_mape": res.holdout_mape_pct,
        "fizik_mape": res.physics_mape_pct,
        "holdout_wmape": _w,
        "fizik_wmape": getattr(res, "physics_wmape_pct", None),
        "kapsama_p10_p90": getattr(res, "coverage_p10_p90_pct", None),
        "bant_ort_kw": getattr(res, "band_width_mean_kw", None),
        "bant_pct": getattr(res, "band_width_pct_of_p50", None),
        "secim_dogrulama": _sd,   # 26.11: None = eski son %20 yolu
        "kalibrasyon_baglami": {"kalibrasyon_id": servis["kalibrasyon_id"], "kaynak": servis["kaynak"],
                                "eta_bos": servis["eta_bos"], "bg": servis["bg"]},   # 07.12: hangi fiziğe bağlı eğitildi
    }
    if (res.ok and _iyi_etkin is not None
            and _iyi_etkin >= _cfg.gate_min_improvement_pct
            and _taban_ok):
        gate = {"denendi": True, "gecti": True, "hata": False, **_ortak}   # 26.11: hata=True yalnız hibrit eğitimi İSTİSNA ile düşünce (kapı reddi değil)
        return gate, res, res
    gate = {
        "denendi": True, "gecti": False,
        # 26.11 (MODEL_BC_MEVCUT_DURUM §0): run_hybrid_training istisnayı yutup ok=False döndüğünde bu, kapı reddi DEĞİL
        # altyapı/veri hatasıdır (ör. PanelSpec ValidationError 01.10'da Mod C'yi 2 ay sessizce engelledi). Ayrı bayrak +
        # sebep öneki ile görünür kılınır; model davranışı aynı (Mod B'de kalınır), kayıt dürüst.
        "hata": (not res.ok),
        **_ortak,
        "sebep": ((f"hibrit DENENEMEDİ (altyapı/veri hatası, kapı reddi değil): {res.error}" if res.error else None)
                  or (f"holdout WMAPE %{_wtxt} > "
                      f"%{HIBRIT_MUTLAK_TAVAN_WMAPE:.0f} tavanı (WMAPE)"
                      if not _taban_ok
                      else (f"iyilesme %{_iyi_etkin:.1f} < "
                            f"{_cfg.gate_min_improvement_pct:g} ({_iyi_dil})"
                            if _iyi_etkin is not None
                            else "iyilesme hesaplanamadi"))),
    }
    return gate, None, res


def _artefakt_yaz(tenant_id, plant: dict, hyb, res, gate: dict | None, servis: dict, scada, meteo, *, kalibrasyon_mode_c: bool) -> dict:
    """07.12.2026 (B/C ayrışması) — aday artefaktın YÖNETİŞİMLİ kaydı, tek işlem, kalibrasyon kaydından BAĞIMSIZ:
    - champion/challenger kıyası (eşdeğer holdout dilimi, aynı fonksiyon; tolerans DEĞİŞMEZ): geçti → `onay_durumu='aday'`, geçmedi → 'reddedildi'
    - HER DURUMDA `active=false`: şampiyon DEĞİŞMEZ, terfi yalnız `mod_c_aktivasyon_service.onay_yaz(durum='acik')` ile (bağ yeniden doğrulanır)
    - bağ: `training_report_json.kalibrasyon_baglami` (değişmez tetikleyici kapsamında) = eğitimde sabitlenen Mod B kalibrasyonu (id, η_BoS, BG)
    - idempotent: aynı sha256 aynı kalibrasyona zaten kayıtlıysa dosya/satır yazılmaz
    - `kalibrasyon_mode_c`: servis kalibrasyonu bu koşuda yazılan yeni kayıtsa ve hibrit kapıyı geçtiyse mode 'C' aynı işlemde damgalanır."""
    if kalibrasyon_mode_c:   # B02: mode 'C' damgası yalnız hibrit kapısı açıkça geçtiyse; aksi hâlde artefakt da yazılmaz (çağıran hatayı görünür kaydeder)
        from pvquant.services import kalibrasyon_bekcisi as _kb
        _kb.mod_c_damga_kilidi(gate)
    _bayt = pickle.dumps(hyb.model)
    _sha256 = hashlib.sha256(_bayt).hexdigest()
    _kesim = ((getattr(hyb.model, "_bolme", None) or {}).get("kesim_holdout"))
    bag = {"kalibrasyon_id": servis["kalibrasyon_id"], "eta_bos": servis["eta_bos"], "bg": servis["bg"], "kaynak": servis["kaynak"],
           "kalibrasyon_created_at": servis.get("created_at"), "model_baglami": (getattr(hyb.model, "kalibrasyon_baglami", None) or None)}
    with tenant_baglami(tenant_id) as s:
        mevcut = s.execute(text(
            "SELECT id, surum, onay_durumu, artefakt_sha16 FROM ml_models WHERE plant_id=:p AND artefakt_sha256=:s "
            "AND training_report_json->'kalibrasyon_baglami'->>'kalibrasyon_id' = :k ORDER BY created_at DESC LIMIT 1"),
            {"p": plant["id"], "s": _sha256, "k": servis["kalibrasyon_id"]}).mappings().first()
        if mevcut is not None:
            return {"ml_model_id": str(mevcut["id"]), "artefakt_sha16": mevcut["artefakt_sha16"], "surum": mevcut["surum"],
                    "onay_durumu": mevcut["onay_durumu"], "karar": None, "neden": "idempotent: aynı artefakt (sha256) bu kalibrasyona zaten kayıtlı",
                    "kalibrasyon_id": servis["kalibrasyon_id"], "kalibrasyon_kaynak": servis["kaynak"], "idempotent": True}
        yol = ARTIFACT_DIR / f"hyb_{plant['id']}_{servis['kalibrasyon_id']}_{_sha256[:16]}.pkl"
        if not yol.exists():
            with open(yol, "wb") as f:
                f.write(_bayt)
        # C2 (01.12.2026): aday ve mevcut şampiyon AYNI holdout diliminde (adayın kronolojik holdout kesimi) aynı fonksiyonla skorlanır.
        _samp = s.execute(text("SELECT id, artifact_path, holdout_json, artefakt_sha16, surum FROM ml_models WHERE plant_id=:p AND active "
                               "ORDER BY created_at DESC LIMIT 1"), {"p": plant["id"]}).mappings().first()
        _aday_skor = sampiyon_holdout_wmape(hyb.model, meteo, scada, _kesim)
        _samp_skor, _samp_kaynak = None, None
        if _samp is not None:
            _samp_model = _artefakt_yukle(_samp["artifact_path"])
            _samp_skor = sampiyon_holdout_wmape(_samp_model, meteo, scada, _kesim) if _samp_model is not None else None
            _samp_kaynak = "esdeger_dilim" if _samp_skor is not None else None
            if _samp_skor is None and isinstance(_samp["holdout_json"], dict):
                _samp_skor, _samp_kaynak = _samp["holdout_json"].get("holdout_wmape_pct"), "kayitli_metrik"
        karar, k_neden = sampiyon_karari(_aday_skor if _aday_skor is not None else getattr(res, "holdout_wmape_pct", None), _samp_skor,
                                         sampiyon_var=_samp is not None)
        _surum = int(s.execute(text("SELECT COALESCE(max(surum), 0) + 1 FROM ml_models WHERE plant_id=:p"), {"p": plant["id"]}).scalar() or 1)
        _holdout = {**session_ozeti(hyb), "kesim_holdout": _kesim, "bolme": (getattr(hyb.model, "_bolme", None) or None),
                    "aday_esdeger_wmape_pct": _aday_skor}
        _kiyas = {"karar": karar, "neden": k_neden, "aday_wmape_pct": _aday_skor, "sampiyon_wmape_pct": _samp_skor,
                  "sampiyon_kaynak": _samp_kaynak, "sampiyon_id": (str(_samp["id"]) if _samp is not None else None),
                  "tolerans_pt": SAMPIYON_TOLERANS_PT, "kalibrasyon_id": servis["kalibrasyon_id"]}
        onay = "aday" if karar == "sampiyon" else "reddedildi"   # 07.12: 'aday' = onay bekliyor; terfi onay_yaz'da
        rid = s.execute(text(
            "INSERT INTO ml_models(tenant_id,plant_id,artifact_path,training_report_json,active,artefakt_sha16,artefakt_sha256,surum,"
            " onay_durumu,holdout_json,kiyas_json,red_neden) VALUES(:t,:p,:y,CAST(:r AS jsonb),false,:s16,:s256,:su,:od,CAST(:h AS jsonb),"
            " CAST(:k AS jsonb),:rn) RETURNING id"),
            {"t": tenant_id, "p": plant["id"], "y": str(yol), "r": json.dumps({**session_ozeti(hyb), "kalibrasyon_baglami": bag}, default=str),
             "s16": _sha256[:16], "s256": _sha256, "su": _surum, "od": onay, "h": json.dumps(_holdout, default=str),
             "k": json.dumps(_kiyas, default=str), "rn": (k_neden if karar == "reddedildi" else None)}).scalar()
        if kalibrasyon_mode_c:
            s.execute(text("UPDATE calibrations SET mode='C' WHERE id=CAST(:k AS uuid) AND plant_id=:p"),
                      {"k": servis["kalibrasyon_id"], "p": plant["id"]})
    if gate is not None:
        gate["sampiyon"] = _kiyas
    return {"ml_model_id": str(rid), "artefakt_sha16": _sha256[:16], "surum": _surum, "onay_durumu": onay, "karar": karar, "neden": k_neden,
            "kalibrasyon_id": servis["kalibrasyon_id"], "kalibrasyon_kaynak": servis["kaynak"], "idempotent": False, "yol": str(yol),
            "not": "active=false; servis için onay_yaz(durum='acik') gerekir (bağ + sha yeniden doğrulanır)"}


def kalibre_et(tenant_id, plant: dict, hibrit: bool = False, *, pencere: str = "otomatik", meteo_getir=None, meteo_plan: dict | None = None) -> dict:
    """Mod B kalibrasyonu (+ isteğe bağlı Mod C adayı). 07.12.2026 (B/C ayrışması) akış sırası:
    1) fizik uydurması + kronolojik holdout → Mod B kabul kapısı ÖNCE; geçerse kalibrasyon TEK işlemde yazılır (hibritten bağımsız ve önce),
       düşerse HİÇBİR kalibrasyon kaydı yazılmaz (mevcut şampiyon korunur);
    2) hibrit (istenirse) servis EDİLEN kalibrasyona bağlı eğitilir: yeni kayıt geçtiyse o, düştüyse mevcut aktif şampiyon; servis kalibrasyonu
       yoksa fail-closed (hibrit eğitilmez);
    3) C kapısı (eşikler değişmez) + champion/challenger → artefakt `active=false` ('aday' | 'reddedildi'), bağ kaydıyla; terfi yalnız onay_yaz.
    Dönüş: mode ∈ {B, C, atlandi}; 'C' = bu koşuda yazılan kalibrasyon için hibrit kapıyı geçti (mode damgası aynı işlemde); 'atlandi' = Mod B
    kapısı düştü (kalibrasyon yazılmadı) — `artefakt` yine dolu olabilir (şampiyona bağlı aday)."""
    import time as _time
    # 08.12.2026 (tarihsel kalibrasyon): pencere seçimi otomatik|operasyonel|tarihsel (pencere_sec); tarihsel pencerede meteo geri dönüş
    # zincirinden gelmezse (OpenMeteoError: CAMS e-postası yok / kapsama yok) operasyonel pencereye düşülür — sessiz değil, sebep künyede.
    # 08.12 M2: `meteo_plan` (elle kaynak seçimi) sunucu tarafında doğrulanır (ValueError → çağıran 422); elle planda operasyonel pencereye
    # DÜŞÜLMEZ (sessiz ikame yok): kaynak kapsamıyorsa 'atlandi' + sebep, kayıt yok.
    _plan = meteo_plani(meteo_plan)
    _plan_elle = _plan is not None and not _plan.otomatik_mi
    _plan_sozluk = _plan.sozluk() if _plan is not None else {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik"}
    secim, tarihsel_hata, pb = pencere, None, {"sinif": "operasyonel"}
    for _deneme in range(2):
        _r = _scada_data(tenant_id, plant, kirpma_dondur=True, pencere=secim)   # B4: kırpılmış saatler holdout kıyası için ayrı (eski/mock dönüş: yalnız SCADAData)
        if isinstance(_r, tuple):
            scada, kirpma_pw = _r[0], _r[1]
            pb = dict(_r[2]) if len(_r) > 2 and isinstance(_r[2], dict) else {"sinif": "operasyonel"}
        else:
            scada, kirpma_pw, pb = _r, None, {"sinif": "operasyonel"}
        # 08.12.2026 (T1 prova bulgusu): kalibrasyon penceresi BOŞSA eskiden `_meteo` NaT.strftime ile çöküyordu. Fail-closed ve açık sebep: kayıt yok,
        # mevcut kalibrasyon korunur. Kesim öncesi ölçüm yalnız `tarihsel` pencerede ve dış meteo kaynağıyla kullanılır.
        _gecerli = scada.power_kw.dropna() if scada is not None and scada.power_kw is not None else pd.Series(dtype=float)
        if len(_gecerli) == 0:
            from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
            neden = (f"kalibrasyon penceresinde ölçüm yok: NWP arşiv kesimi ({ARSIV_KESIM_UTC:%Y-%m-%d %H:%M} UTC) sonrası 0 geçerli saat"
                     + (f"; tarihsel pencere denendi, meteo yok: {tarihsel_hata}" if tarihsel_hata else " — kesim öncesi veri için tarihsel pencere (CAMS e-postası) gerekir"))
            return {"mode": "atlandi", "kapi": neden, "kapi_kaydi": {"gecti": False, "sebep": neden, "pencere_saat": 0, "kesim_utc": str(ARSIV_KESIM_UTC)},
                    "calibration_id": None, "gate": None, "eta_bos": None, "bg": None, "n_valid_hours": 0, "warnings": [], "holdout": None,
                    "hibrit_hata": None, "artefakt": None, "pencere": pb, "tarihsel_hata": tarihsel_hata}
        try:
            meteo = (meteo_getir(plant, scada.power_kw.index) if meteo_getir is not None
                     else (_meteo(plant, scada.power_kw.index, meteo_plan=_plan) if _plan is not None else _meteo(plant, scada.power_kw.index)))   # plan yoksa eski imza (yamalar)
            break
        except OpenMeteoError as e:
            if _plan_elle:   # M2: elle plan → ikame yok, kayıt yok, sebep açık
                neden = f"elle seçilen meteo kaynakları uygulanamadı: {e}"[:400]
                return {"mode": "atlandi", "kapi": neden, "kapi_kaydi": {"gecti": False, "sebep": neden, "pencere": pb}, "calibration_id": None, "gate": None,
                        "eta_bos": None, "bg": None, "n_valid_hours": 0, "warnings": [], "holdout": None, "hibrit_hata": None, "artefakt": None, "pencere": pb,
                        "tarihsel_hata": None, "meteo": {"plan": _plan_sozluk, "kunye": None, "uygulandi": False, "neden": neden}}
            if pb.get("sinif") == "tarihsel" and _deneme == 0:
                tarihsel_hata = f"{type(e).__name__}: {e}"[:300]
                secim = "operasyonel"
                continue
            raise
    pb["meteo_kaynak"] = getattr(meteo, "kaynak", None)
    pb["nwp_model"] = getattr(meteo, "nwp_model", None)
    if tarihsel_hata:
        pb["tarihsel_denendi_hata"] = tarihsel_hata
    # M2: yapısal meteo künyesi (plan istenen + motorun gerçekleştirdiği); eski MeteoData'da (operasyonel yol / mock) kunye None kalır
    meteo_kunye = {"plan": _plan_sozluk, "kunye": getattr(meteo, "kunye", None), "uygulandi": True,
                   "kaynak": getattr(meteo, "kaynak", None), "etiket": getattr(meteo, "nwp_model", None)}
    pencere_gun = _pencere_gun(scada.power_kw.index)   # v2.175: ölçülü pencere
    _t0 = _time.perf_counter()
    cr = calibrate_from_scada(
        scada=scada, historical_meteo=meteo, plant=_plant_spec(plant),
        fit_bg=True, fit_eta_bos=True, clean_outliers=True,
    )
    _uretim_sure = round(_time.perf_counter() - _t0, 2)
    # B2 champion + 08.12 kaynak/sınıf + 13.12 K-2 şampiyon parametreleri — holdout'tan ÖNCE okunur (ortak holdout kıyası için)
    _onceki = onceki_aktif_holdout(tenant_id, plant["id"])   # B2: champion
    _onceki_k = onceki_aktif_meteo_kaynagi(tenant_id, plant["id"]) if _onceki is not None else None
    _kaynak_farkli = bool(_onceki is not None and _onceki_k and (_onceki_k.get("meteo_kaynak") != pb.get("meteo_kaynak") or _onceki_k.get("sinif") != pb.get("sinif")))
    _sampiyon_params = onceki_aktif_parametreler(tenant_id, plant["id"]) if _kaynak_farkli else None
    try:   # Faz 0 P0-04 (C4-1): örneklem dışı ölçüm — üretim uydurması (cr) yukarıda tamamlandı, buradan etkilenmez
        holdout = _kronolojik_holdout(scada, meteo, _plant_spec(plant), kirpma_pw=kirpma_pw, sampiyon_params=_sampiyon_params)
    except Exception as e:   # ölçüm yardımcı; kalibrasyonu düşürmez
        holdout = {"mape_holdout_pct": None, "wmape_holdout_pct": None, "holdout_saat": None, "holdout_egitim_saat": None, "holdout_bas": None,
                   "holdout_bit": None, "holdout_pay": HOLDOUT_PAY, "holdout_sure_sn": None, "holdout_not": f"hesaplanamadı: {type(e).__name__}"}
    kimlik, kimlik_uyari = kimliklenebilirlik_kunyesi(_plant_spec(plant), holdout.get("poa_kaynagi", "nwp_perez"),
                                                      holdout.get("holdout_kirpma_saat", 0), plant.get("ac_limit_kw"))   # B4
    sonuc = {
        "mode": "B", "eta_bos": cr.eta_bos, "bg": cr.bg,
        "warnings": uyarilari_cevir(list(cr.warnings or [])) + kimlik_uyari + ([holdout["kirpma_uyari"]] if holdout.get("kirpma_uyari") else []),
        "n_valid_hours": cr.n_valid_hours, "meteo": None,   # M2: aşağıda doldurulur
    }
    # ── 1. G2-C1 (C2-8) / B2: Mod B kalite kapısı ÖNCE — düşerse HİÇBİR kalibrasyon kaydı yazılmaz (mevcut aktif kalibrasyon korunur), sebep döner.
    # 08.12 tarihsel kalibrasyon: kayıtlı holdout'lar yalnız AYNI meteo kaynağı ve pencere sınıfı arasında kıyaslanır (CAMS şampiyon ↔ kendi-NWP aday
    # elma/armut). 13.12 K-2 (devir kıyası): kaynak/sınıf FARKLIYSA kıyas atlanmaz — aday ve şampiyon AYNI kesim-sonrası holdout satırlarında, aynı
    # meteoyla yeniden skorlanır (ortak_holdout) ve AYNI toleransla (MOD_B_CHALLENGER_TOLERANS_PT) karşılaştırılır; skor üretilemediyse devir
    # DOĞRULANAMAMIŞ sayılır ve kayıt yazılmaz (mevcut şampiyon korunur). Tavan, sapma, holdout süresi kapıları her durumda aynen; eşik gevşetilmez.
    challenger_notu, kiyas_turu, oh = None, ("kayitli_holdout" if _onceki is not None else "yok"), None
    kaynak_farki = None
    if _kaynak_farkli:
        kaynak_farki = {"onceki": {"sinif": _onceki_k.get("sinif"), "meteo_kaynak": _onceki_k.get("meteo_kaynak")},
                        "aday": {"sinif": pb.get("sinif"), "meteo_kaynak": pb.get("meteo_kaynak")}}
        oh = holdout.get("ortak_holdout") if isinstance(holdout, dict) else None
        _onceki = None   # kayıtlı holdout'lar karşılaştırılamaz; kıyas aşağıda ortak dilimde
        kiyas_turu = "ortak_holdout"
    kapi_ok, kapi_neden = mod_b_kapisi(cr.n_valid_hours, holdout.get("wmape_holdout_pct"), getattr(cr.validation_after, "total_deviation_pct", None),
                                       onceki_holdout_wmape_pct=_onceki, eta_bos=cr.eta_bos, holdout_saat=holdout.get("holdout_saat"),
                                       holdout_gun=holdout_gun_sayisi(holdout))
    if kapi_ok and _kaynak_farkli:   # K-2: diğer kapılar geçtiyse devir kıyası (son kapı sırası B2 ile aynı: challenger en son)
        if oh and oh.get("aday_wmape_pct") is not None and oh.get("sampiyon_wmape_pct") is not None:
            a, sm = float(oh["aday_wmape_pct"]), float(oh["sampiyon_wmape_pct"])
            challenger_notu = (f"devir kıyası (ortak kesim-sonrası holdout, {int(oh.get('saat') or 0)} saat): aday %{a:.1f} vs şampiyon %{sm:.1f} "
                               f"[{kaynak_farki['onceki']['sinif']}/{kaynak_farki['onceki']['meteo_kaynak']} → {kaynak_farki['aday']['sinif']}/{kaynak_farki['aday']['meteo_kaynak']}]")
            if a > sm + MOD_B_CHALLENGER_TOLERANS_PT:
                kapi_ok, kapi_neden = False, f"challenger (ortak holdout) %{a:.1f} > şampiyon %{sm:.1f} + {MOD_B_CHALLENGER_TOLERANS_PT:g} pt — devir reddedildi, şampiyon korunur"
        else:
            sebep = (oh or {}).get("not") or "şampiyon parametreleri okunamadı"
            challenger_notu = f"devir doğrulanamadı: {sebep}"
            kapi_ok, kapi_neden = False, f"devir doğrulanamadı (farklı kaynak/pencere, ortak holdout skoru yok): {sebep} — kayıt yazılmadı, şampiyon korunur"
    sonuc["meteo"] = meteo_kunye
    kapi_kaydi = {"gecti": kapi_ok, "sebep": kapi_neden, "onceki_aktif_holdout_wmape_pct": _onceki,
                  "tavan_pct": MOD_B_HOLDOUT_WMAPE_TAVAN_PCT, "challenger_tolerans_pt": MOD_B_CHALLENGER_TOLERANS_PT,
                  "challenger_notu": challenger_notu, "pencere": pb,
                  "kiyas_turu": kiyas_turu, "ortak_holdout": oh, "kaynak_farki": kaynak_farki}   # 13.12 K-2
    gate, hyb, res, artefakt = None, None, None, None
    if not kapi_ok:
        atl = {"mode": "atlandi", "kapi": kapi_neden, "kapi_kaydi": kapi_kaydi, "calibration_id": None, "gate": None, "eta_bos": cr.eta_bos, "bg": cr.bg,
               "n_valid_hours": cr.n_valid_hours, "warnings": uyarilari_cevir(list(cr.warnings or [])), "holdout": holdout, "hibrit_hata": None, "artefakt": None, "pencere": pb,
               "meteo": meteo_kunye}
        if not hibrit:
            return atl
        # 07.12 ayrışma: challenger reddi Mod C adayını engellemez — aday, ŞAMPİYON (servis edilen) kalibrasyona bağlı eğitilir; şampiyon yoksa fail-closed.
        servis = _servis_kalibrasyonu(tenant_id, plant["id"])
        if servis is None:
            atl["gate"] = {"denendi": False, "gecti": False, "hata": False,
                           "sebep": "servis kalibrasyonu yok (Mod B kapısı düştü, aktif şampiyon yok) — fail-closed: hibrit eğitilmedi"}
            return atl
        gate, hyb, res = _hibrit_degerlendir(plant, scada, meteo, servis)
        atl["gate"] = gate
        if gate.get("hata"):
            atl["hibrit_hata"] = res.error   # 26.11: çağıran (aylık iş) günlüğe/sonuc_json'a yazar; sessiz düşüş yok
        if hyb is not None:
            try:
                atl["artefakt"] = _artefakt_yaz(tenant_id, plant, hyb, res, gate, servis, scada, meteo, kalibrasyon_mode_c=False)
            except Exception as e:   # artefakt kaydı hatası kalibrasyon durumunu değiştirmez; gizlenmez
                atl["artefakt"] = {"durum": "error", "hata": f"{type(e).__name__}: {e}"[:300]}
        return atl
    # ── 2. Mod B kapısı geçti → kalibrasyon kaydı TEK işlemde, hibritten BAĞIMSIZ ve ÖNCE (mode 'B'; hibrit geçerse 'C' artefakt işleminde damgalanır)
    from pvquant.surum import yazilim_surumu as _ys   # Faz 0 P0-04 (20.11): kalite kaydına sürüm ve değerlendirme sınıfı damgası
    from pvquant.services import kalibrasyon_bekcisi as _kb
    _kb.aktiflestirme_kilidi(kapi_kaydi)   # B02: önceki aktif kayıt pasife alınmadan ÖNCE; kabul kapısı kaydı gecti=true değilse hiçbir şey yazılmaz
    with tenant_baglami(tenant_id) as s:
        s.execute(text(
            "UPDATE calibrations SET active=false WHERE plant_id=:p"),
            {"p": plant["id"]})
        cal_id = s.execute(text(
            "INSERT INTO calibrations(tenant_id,plant_id,mode,params_json,"
            " quality_json,gate_json,n_valid_hours,active) "
            "VALUES(:t,:p,:m,:pa,:q,:g,:n,true) RETURNING id"),
            {"t": tenant_id, "p": plant["id"], "m": "B",
             "pa": json.dumps({"eta_bos": cr.eta_bos, "bg": cr.bg}),
             "q": json.dumps({
                 "kapi":                kapi_kaydi,   # B2: kabul kapısı kaydı (champion/challenger, tavan)
                 "pencere":             pb,           # 08.12: pencere sınıfı (operasyonel|tarihsel), meteo kaynağı, kesim, gündüz saat sayıları
                 "meteo":               meteo_kunye,  # 08.12 M2: yapısal meteo künyesi {plan istenen, kunye (bileşen kaynak/kapsama/denenen/atıf), kaynak, etiket}
                 "kimliklenebilirlik":  kimlik,       # B4: η/BG uydurma kapsamı, POA kaynağı/uyumu, kırpma
                 "meteo_kaynak":        getattr(meteo, "kaynak", "open-meteo"),   # v2.269: künye gerçek kullanımı okur
                 "degerlendirme":       ("orneklem_ici+holdout" if holdout.get("mape_holdout_pct") is not None else "orneklem_ici"),   # Faz 0 P0-04: mape/wmape uydurma dönemiyle AYNI saatlerde; *_holdout_* son %20 örneklem dışı (C4-1)
                 "yazilim_surumu":      _ys(),
                 "kalibrasyon_sure_sn": _uretim_sure,
                 **holdout,
                 "mape_pct":            getattr(cr.validation_after,  "mape_pct", None),
                 "mape_before_pct":     getattr(cr.validation_before, "mape_pct", None),
                 "wmape_pct":           getattr(cr.validation_after,  "wmape_pct", None),
                 "wmape_before_pct":    getattr(cr.validation_before, "wmape_pct", None),
                 "deviation_pct":       getattr(cr.validation_after,  "total_deviation_pct", None),
                 "deviation_before_pct":getattr(cr.validation_before, "total_deviation_pct", None),
                 "warnings": sonuc["warnings"],
                 # v2.175: kök iş kapanışı — report_service:127 bu alanı
                 # okuyordu, pipeline yazmıyordu; artık ölçümden yazılıyor.
                 "window_days": pencere_gun,
             }, default=str),
             "g": None,
             "n": cr.n_valid_hours}).scalar()
    sonuc["calibration_id"] = str(cal_id)
    sonuc["pencere"] = pb
    sonuc["challenger_notu"] = challenger_notu
    if hibrit:
        servis = {"kalibrasyon_id": str(cal_id), "eta_bos": float(cr.eta_bos), "bg": float(cr.bg), "mode": "B", "created_at": None, "kaynak": "yeni"}
        gate, hyb, res = _hibrit_degerlendir(plant, scada, meteo, servis)
        if gate.get("hata"):
            sonuc["hibrit_hata"] = res.error   # 26.11: çağıran (aylık iş) günlüğe/sonuc_json'a yazar; sessiz düşüş yok
        with tenant_baglami(tenant_id) as s:   # kapı kaydı bilgi amaçlı (UI/rapor okur); kalibrasyonun kendisi değişmez
            s.execute(text("UPDATE calibrations SET gate_json=CAST(:g AS jsonb) WHERE id=CAST(:k AS uuid)"), {"g": json.dumps(gate, default=str), "k": str(cal_id)})
        if hyb is not None:
            try:
                artefakt = _artefakt_yaz(tenant_id, plant, hyb, res, gate, servis, scada, meteo, kalibrasyon_mode_c=True)
                sonuc["mode"] = "C"   # bu koşuda yazılan kalibrasyon için hibrit kapıyı geçti; aday artefakt kayıtlı (active=false)
            except Exception as e:   # artefakt kaydı hatası Mod B kaydını geri almaz; mode B kalır, hata görünür
                artefakt = {"durum": "error", "hata": f"{type(e).__name__}: {e}"[:300]}
    sonuc["gate"] = gate
    sonuc["artefakt"] = artefakt
    # Faz 1 Mod C bekçisi (27.11.2026): ml_models(active=true) «onaylı şampiyon» demektir (07.12: terfi yalnız onay_yaz ile), MÜŞTERİ servisi
    # ayrıca ayar + santral onayı + kalibrasyon bağı ister — karar forecast_service.girdileri_topla'da (mod_c_bekcisi). Günlüğe açık yazılır.
    from pvquant.services.mod_c_bekcisi import mod_c_aktivasyon
    _akt = mod_c_aktivasyon()
    sonuc["musteri_aktivasyon"] = {"mod_c_musteri": ("acik" if _akt["etkin"] else "kapali"), "onayli_artefakt_sayisi": len(_akt["onayli"]),
                                   "not": "aylık kalibrasyon müşteri aktivasyonu vermez; C servis için ayar + artefakt sha onayı gerekir"}
    return sonuc


def aktif_kalibrasyon(tenant_id, plant_id):
    """UI'nin tek kalibrasyon okuması. Yoksa None."""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    from pvquant.services import kalibrasyon_bekcisi as _kb
    with tenant_baglami(tenant_id) as s:
        return s.execute(text(
            "SELECT id, mode, params_json, quality_json, gate_json,"
            " n_valid_hours, created_at FROM calibrations "
            f"WHERE plant_id=:p AND active AND {_kb.SERVIS_KOSULU_SQL} "   # B02: kabul kapısı açıkça false olan aktif satır okunmaz
            "ORDER BY created_at DESC LIMIT 1"),
            {"p": plant_id}).first()

def kalibrasyon_ozeti(tenant_id, plant_id):
    """v2.122 — aktif kaydin UI sozlesmesi (JSON-donusur sozluk).
    UYDURMA YOK: kayit ne tasiyorsa o; uyarilar dahil (eski ASCII metin ayni sayiyla Turkce yazilir, YH-012). Yoksa None."""
    r = aktif_kalibrasyon(tenant_id, plant_id)
    if r is None:
        return None
    q = r.quality_json or {}
    pj = r.params_json or {}
    return {
        "mode": r.mode,
        "fizik_terimleri": fizik_terimleri(tenant_id, plant_id),   # v2.255
        "eta_bos": pj.get("eta_bos"), "bg": pj.get("bg"),
        "gecerli_saat": r.n_valid_hours,
        "tarih": r.created_at.isoformat() if r.created_at else None,
        "mape_once": q.get("mape_before_pct"), "mape_sonra": q.get("mape_pct"),
        "wmape_once": q.get("wmape_before_pct"), "wmape_sonra": q.get("wmape_pct"),
        "sapma_once": q.get("deviation_before_pct"), "sapma_sonra": q.get("deviation_pct"),
        # Faz 0 P0-04 (C4-1): örneklem dışı ölçüm (eski kayıtlarda yok → None; UI «—» ve not)
        "degerlendirme": q.get("degerlendirme"), "mape_holdout": q.get("mape_holdout_pct"), "wmape_holdout": q.get("wmape_holdout_pct"),
        "holdout_saat": q.get("holdout_saat"), "holdout_bas": q.get("holdout_bas"), "holdout_bit": q.get("holdout_bit"), "holdout_not": q.get("holdout_not"),
        "uyarilar": uyarilari_cevir(q.get("warnings")),   # YH-012: eski kayıttaki ASCII'ye indirgenmiş uyarı okunurken çevrilir (kayıt değişmez)
        # 08.12 M2: meteo künyesi (plan istenen + gerçekleşen kaynaklar/kapsama/geri dönüş/atıf) ve dönem sınıfı; eski kayıtlarda yok → None
        "meteo": q.get("meteo"), "pencere": q.get("pencere"),
    }


def kalibrasyon_gecmisi(tenant_id, plant_id):
    """Mod gecmisi icin tum kayitlar (eski->yeni)."""
    from sqlalchemy import text
    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        return s.execute(text(
            "SELECT created_at, mode, gate_json FROM calibrations "
            "WHERE plant_id=:p ORDER BY created_at"),
            {"p": plant_id}).fetchall()
