"""T5 — SENTETİK girdiler (belirleyici; tohum sabit). Kabul örneklerini üretim sözleşmesine eşler ve A–H tek komutlu
değerlendirmesinin sabit girdilerini üretir. Hiçbiri müşteri verisi değildir; sonuçlar hesap doğruluğunu gösterir, saha başarısını değil."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from pvquant.zaman import PIYASA_TZ

TOHUM = 20261221
KABUL_DONGU_ASLI = "2026-12-11T06:00:00Z"    # üç modun ortak döngüsü (aynı NWP yayını)
KABUL_DONGU_GEC = "2026-12-11T12:00:00Z"     # aynı hedefin daha geç koşusu = ayrı NWP yayını


def kabul_dizini() -> Path:
    """Depodaki kabul örnekleri (tests/data/t5/kabul). Paket kurulu ama depo yoksa çağıran yolu kendisi verir."""
    return Path(__file__).resolve().parents[4] / "tests" / "data" / "t5" / "kabul"


def kabul_satirlari(dizin=None, ek: bool = False) -> pd.DataFrame:
    """01_ortak_saat.csv (ek=True ise 02_ek_satirlar.csv) → seçim sözleşmesi. Eşleme OKU.md'de; değerlere dokunulmaz."""
    d = Path(dizin) if dizin is not None else kabul_dizini()
    df = pd.read_csv(d / ("02_ek_satirlar.csv" if ek else "01_ortak_saat.csv"))
    out = pd.DataFrame({"tenant_id": df["tenant"], "plant_id": df["plant"], "ts_utc": pd.to_datetime(df["ts_utc"], utc=True),
                        "run_at": pd.to_datetime(df["run_at"], utc=True), "run_id": df["run_id"], "mode": df["mode"],
                        "etiket": df["etiket"].where(df["etiket"] != "backtest", "yayin"),
                        "model": np.where(df["etiket"] == "backtest", "backtest", np.where(df["mode"] == "C", "hybrid_residual", "barhdadi_bennis")),
                        "meteo_source": "acik-nwp",
                        "nwp_kosu_zamani": pd.to_datetime(np.where(df["run_id"].astype(str).str.startswith("gec"), KABUL_DONGU_GEC, KABUL_DONGU_ASLI), utc=True),
                        "geri_dusus": None, "p50_kw": df["p50_kw"], "p10_kw": df["p10_kw"], "p90_kw": df["p90_kw"], "gercek_kw": df["gercek_kw"]})
    out.attrs["kapasite_kwp"] = float(df["capacity_kwp"].iloc[0])
    return out


# ---------------------------------------------------------------- sentetik santral / hava / üretim (C–H ve tek komut)
def santral(kapasite_kwp: float = 1000.0, *, lat: float = 37.9, lon: float = 32.5, ad: str = "Sentetik GES", **ek) -> dict:
    """Sentetik santral satırı (plants tablosu biçiminde). Koordinat İç Anadolu kutusunda; gerçek bir tesisi temsil etmez."""
    p = {"id": "sentetik-ges", "tenant_id": "sentetik-kurulus", "name": ad, "capacity_kwp": float(kapasite_kwp), "ac_limit_kw": float(kapasite_kwp) * 0.9,
         "lat": float(lat), "lon": float(lon), "tz": PIYASA_TZ, "tilt": 25.0, "azimuth": 180.0, "panel_tech": "monofacial", "params_json": {}}
    p.update(ek)
    return p


def plant_spec(plant: dict, kalibrasyon: dict | None = None):
    """Ürünün TEK PlantSpec kurucusu (plant_spec_service.plant_spec_kur) — deneyler de aynı kurucuyu kullanır."""
    from pvquant.services.plant_spec_service import plant_spec_kur
    return plant_spec_kur(plant, kalibrasyon)


def meteo(bas: str, gun: int, *, lat: float = 37.9, lon: float = 32.5, tohum: int = TOHUM, bulutlu_gun_orani: float = 0.35, kosu_zamani=None,
          yagis: pd.Series | None = None, kar: pd.Series | None = None, sicaklik_kaydir: float = 0.0):
    """Belirleyici sentetik MeteoData: açık-gök GHI (pvlib Ineichen, aralık ortası) × günlük berraklık (bulutlu günler 0,25–0,6) × saatlik
    küçük oynaklık. Sıcaklık mevsim + gün içi. Ağ yok."""
    import pvlib

    from pvquant.io.meteo import MeteoData
    ix = pd.date_range(bas, periods=gun * 24, freq="h", tz="UTC")
    rng = np.random.default_rng(tohum)
    cs = pvlib.location.Location(lat, lon).get_clearsky(ix + pd.Timedelta(minutes=30), model="ineichen")["ghi"].values
    gunluk = np.where(rng.random(gun) < bulutlu_gun_orani, rng.uniform(0.25, 0.6, gun), rng.uniform(0.9, 1.0, gun))
    kt = np.repeat(gunluk, 24) * rng.uniform(0.95, 1.05, len(ix))
    saat = (ix.hour + lon / 15.0) % 24
    gun_no = ix.day_of_year.values
    temp = 12.0 + 12.0 * np.sin(2 * np.pi * (gun_no - 110) / 365.0) + 6.0 * np.sin(np.pi * (saat - 8) / 12.0) + sicaklik_kaydir
    return MeteoData(ghi=pd.Series(np.clip(cs * kt, 0, None), index=ix), temp_air=pd.Series(temp, index=ix), wind_speed_10m=pd.Series(3.0, index=ix),
                     relative_humidity=pd.Series(50.0, index=ix), cloud_cover=pd.Series(np.clip((1 - kt) * 100, 0, 100), index=ix),
                     latitude=lat, longitude=lon, timezone="UTC", precipitation=yagis, snowfall=kar, kaynak="sentetik", nwp_model="sentetik",
                     kosu_zamani=(pd.Timestamp(kosu_zamani) if kosu_zamani is not None else None))


def meteo_kopya(md, **degisen):
    """MeteoData kopyası; verilen alanlar değişir (ör. ghi=...)."""
    import dataclasses
    return dataclasses.replace(md, **degisen)


def model_ciktisi(md, spec, olculmus_poa: pd.Series | None = None) -> pd.DataFrame:
    """Ürün fizik zinciri (forecast_7day) saatlik çıktısı — sentetik «gerçek» üretim ve POA bununla kurulur."""
    from pvquant.pipeline.forecast import forecast_7day
    return forecast_7day(md, spec, measured_poa=olculmus_poa).hourly


# ---------------------------------------------------------------------------------------------------------------------------
# T5-E — bölgesel meteoroloji senaryoları: «gerçek» hava → ölçüm; kaynak planları = gerçeğin HATALI kopyaları (günlük GHI hatası,
# saatlik sıcaklık hatası). Sabit çarpan hatası kalibrasyonda verime gömülür; bu yüzden kaynak farkı rastgele günlük hatayla kurulur.
def scada_uret(plant: dict, md, *, eta_bos: float = 0.85, gurultu: float = 0.02, tohum: int = 1):
    """Sentetik ölçüm (SCADAData): ürün fizik zinciri × küçük saatlik ölçüm gürültüsü; tepe kurulu güçle sınırlı."""
    from pvquant.io.scada import SCADAData
    p = model_ciktisi(md, plant_spec(plant, {"eta_bos": eta_bos}))["p_ac_kw"].astype(float)
    p = (p * np.exp(np.random.default_rng(tohum).normal(0.0, gurultu, len(p)))).clip(lower=0.0, upper=float(plant.get("ac_limit_kw") or plant["capacity_kwp"]))
    return SCADAData(power_kw=p, energy_kwh=None, poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None,
                     plant_name=str(plant.get("name") or "sentetik"), timestep_minutes=60)


def kaynak_meteo(md, *, ghi_sigma: float = 0.0, temp_sigma: float = 0.0, tohum: int = 1, son_dilim_ghi_sigma: float | None = None, son_oran: float = 0.2,
                 kaynaklar: dict | None = None, kapsama: dict | None = None, denenen: dict | None = None, plan: dict | None = None):
    """Gerçek havadan bir «kaynak» türetir: gün başına lognormal GHI hatası (σ = ghi_sigma), saatlik sıcaklık hatası (σ = temp_sigma °C).
    `son_dilim_ghi_sigma` verilirse serinin son `son_oran` kısmında GHI hatası o σ ile kurulur (son sınama diliminde bozulma senaryosu).
    Künye `meteo_motoru` biçiminde ({plan, bilesenler{ghi,temp,wind: kaynak/kapsama/denenen}})."""
    ix = md.ghi.index
    rng = np.random.default_rng(tohum)
    gun = pd.Index(ix.floor("D"))
    tekil = gun.unique()
    sig = np.full(len(tekil), float(ghi_sigma))
    if son_dilim_ghi_sigma is not None:
        sig[int(len(tekil) * (1 - son_oran)):] = float(son_dilim_ghi_sigma)
    carpan = pd.Series(np.exp(rng.normal(0.0, 1.0, len(tekil)) * sig), index=tekil).reindex(gun).values
    ghi = pd.Series(np.clip(md.ghi.values * carpan, 0, None), index=ix)
    temp = pd.Series(md.temp_air.values + rng.normal(0.0, 1.0, len(ix)) * float(temp_sigma), index=ix)
    k = {"ghi": "nwp_arsiv", "temp": "nwp_arsiv", "wind": "nwp_arsiv", **(kaynaklar or {})}
    kap = {"ghi": 1.0, "temp": 1.0, "wind": 1.0, **(kapsama or {})}
    kunye = {"surum": "M1", "plan": {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik", **(plan or {})},
             "bilesenler": {b: {"kaynak": k[b], "kapsama": kap[b], "denenen": list((denenen or {}).get(b, [k[b]]))} for b in ("ghi", "temp", "wind")}, "atif": []}
    return meteo_kopya(md, ghi=ghi, temp_air=temp, kunye=kunye, kaynak="sentetik-" + k["ghi"], nwp_model="sentetik")


def meteo_getirici(md, ayarlar: dict):
    """`deney_service.karsilastir` için enjekte edilen getirici. `ayarlar`: plan anahtarı → `kaynak_meteo` argümanları ya da {"hata": "..."}.
    Plan anahtarı: 'otomatik' ya da 'ghi=nasa_power', 'temp=era5' … (otomatik olmayan bileşenler, alfabetik, virgülle)."""
    def _anahtar(plan: dict | None) -> str:
        d = {b: v for b, v in sorted((plan or {}).items()) if v != "otomatik"}
        return ",".join(f"{b}={v}" for b, v in d.items()) or "otomatik"

    def getir(plant, idx, meteo_plan=None):
        a = dict(ayarlar.get(_anahtar(meteo_plan)) or {"hata": "bu plan için kaynak tanımlı değil"})
        if a.get("hata"):
            raise RuntimeError(a["hata"])
        elle = {b: v for b, v in (meteo_plan or {}).items() if v != "otomatik"}
        a.setdefault("kaynaklar", {})
        a["kaynaklar"] = {**elle, **a["kaynaklar"]}
        return kaynak_meteo(md, plan=elle, **a)
    return getir


def bolgesel_girdiler(n_santral: int = 4, *, tenant_id: str = "sentetik-kurulus", bas: str = "2026-04-01", gun: int = 120, aday_ghi_sigma: float = 0.03,
                      oto_ghi_sigma: float = 0.12, aday_son_dilim_sigma: float | None = None, konumlar=None, tohum: int = TOHUM) -> list[dict]:
    """Aynı kuruluşun `n_santral` sentetik santrali (varsayılan İç Anadolu kutusunda, birbirine yakın). Otomatik zincirin GHI'si günlük
    σ=`oto_ghi_sigma` hatalı; aday `ghi=nasa_power` kaynağı σ=`aday_ghi_sigma` (aday_son_dilim_sigma verilirse son dilimde o kadar bozuk).
    `temp=era5` saatlik 1 °C hatalı (fark ölçülemeyecek kadar küçük), `temp=nasa_power` planı kaynak erişimi yok diye uygulanamaz."""
    konumlar = konumlar or [(37.9 + 0.15 * i, 32.5 + 0.2 * i) for i in range(n_santral)]
    out = []
    for i, (lat, lon) in enumerate(konumlar):
        plant = santral(1000.0 + 100.0 * i, lat=lat, lon=lon, ad=f"Sentetik GES {i + 1}", id=f"sentetik-ges-{i + 1}", tenant_id=tenant_id)
        md = meteo(bas, gun, lat=lat, lon=lon, tohum=tohum + i)
        ayar = {"otomatik": {"ghi_sigma": oto_ghi_sigma, "tohum": tohum + 100 + i},
                "ghi=nasa_power": {"ghi_sigma": aday_ghi_sigma, "son_dilim_ghi_sigma": aday_son_dilim_sigma, "tohum": tohum + 200 + i,
                                   "kaynaklar": {"ghi": "nasa-power", "temp": "nasa-power", "wind": "nasa-power"}},
                "temp=era5": {"ghi_sigma": oto_ghi_sigma, "temp_sigma": 1.0, "tohum": tohum + 100 + i, "kaynaklar": {"temp": "era5-cds"}},
                "temp=nasa_power": {"hata": "kaynak erişimi yok (sentetik senaryo)"}}
        out.append({"plant": plant, "scada": scada_uret(plant, md, tohum=tohum + 300 + i), "meteo_getir": meteo_getirici(md, ayar),
                    "deney_id": f"t5-e-{i + 1}", "olusturma": "2026-08-01T00:00:00+00:00"})
    return out


# ---------------------------------------------------------------------------------------------------------------------------
# T5-G — kar ve kirlenme senaryosu: kuru dönem + temizleyen yağış + iki kar olayı. «Gerçek» üretim, seçilen kayıp modelleri AÇIK motorla
# kurulur (gercek=("kimber","nrel")) ya da kayıpsız (gercek=("none","none")); değerlendirme bunu bilmeden dört senaryoyu ölçer.
def kar_kirlenme_girdileri(*, bas: str = "2026-01-05", gun: int = 60, lat: float = 39.9, lon: float = 41.3, gercek: tuple[str, str] = ("kimber", "nrel"),
                           gunluk_kayip: float = 0.004, eta_bos: float = 0.85, gurultu: float = 0.02, tohum: int = TOHUM, kar_olaylari=((5, 20, 6, 2.0), (35, 18, 5, 3.0)),
                           yagis_olaylari=((26, 9, 4, 3.0), (51, 10, 2, 1.0))) -> dict:
    """`kar_olaylari` / `yagis_olaylari`: (gün no, başlangıç saati UTC, süre saat, şiddet [cm/sa | mm/sa]). Varsayılan: 25 gün kuru → 12 mm
    yağış (temizler) → 24 gün kuru → 2 mm (temizlemez); 5. ve 35. günlerde kar. Döner: {plant, spec, meteo, olcum_kw, gercek}."""
    import dataclasses
    ix = pd.date_range(bas, periods=gun * 24, freq="h", tz="UTC")
    yagis = pd.Series(0.0, index=ix)
    kar = pd.Series(0.0, index=ix)
    for seri, olaylar in ((kar, kar_olaylari), (yagis, yagis_olaylari)):
        for g_no, saat, sure, siddet in olaylar:
            if g_no < gun:
                b = g_no * 24 + saat
                seri.iloc[b:b + sure] = float(siddet)
    md = meteo(bas, gun, lat=lat, lon=lon, tohum=tohum, yagis=yagis, kar=kar)
    plant = santral(1000.0, lat=lat, lon=lon, ad="Sentetik Kar/Kirlenme GES", id="sentetik-ges-kar")
    spec = dataclasses.replace(plant_spec(plant, {"eta_bos": eta_bos}), soiling_gunluk_kayip=gunluk_kayip)
    gercek_spec = dataclasses.replace(spec, soiling_model=gercek[0], kar_model=gercek[1])
    p = model_ciktisi(md, gercek_spec)["p_ac_kw"].astype(float)
    olcum = (p * np.exp(np.random.default_rng(tohum + 7).normal(0.0, gurultu, len(p)))).clip(lower=0.0, upper=float(plant["ac_limit_kw"]))
    return {"plant": plant, "spec": spec, "meteo": md, "olcum_kw": olcum, "gercek": {"soiling_model": gercek[0], "kar_model": gercek[1]}}


# ---------------------------------------------------------------------------------------------------------------------------
# T5-H — belirsizlik senaryosu: her gün bir koşu (00:00 UTC), üç ufuk kovası. Gerçek hata yakın ufukta küçük, uzak ufukta büyük; ham bant
# her ufukta aynı genişlikte (yakında fazla geniş, uzakta dar). Şafak/akşam saatleri (03 ve 16 UTC) yalnız dönemin sonunda görünür ve dar
# bantlıdır → öğrenme penceresinde örneği azdır (genel düzeltmeye düşer).
def bant_satirlari(gun: int = 100, *, kapasite_kwp: float = 1000.0, bas: str = "2026-04-01", tohum: int = TOHUM, ham_sigma: float = 0.14,
                   gercek_sigma=(0.06, 0.12, 0.20), seyrek_saat_baslangic_gun: int = 75, ufuk_gun=(0, 1, 2)) -> pd.DataFrame:
    """Kolonlar: ts_utc, power_kw, p10, p50, p90 (HAM), ufuk_saat, run_at. Belirleyici (tohum)."""
    rng = np.random.default_rng(tohum)
    z = 1.2815515655446004
    gunler = pd.date_range(bas, periods=gun, freq="D", tz="UTC")
    kt = np.where(rng.random(gun) < 0.3, rng.uniform(0.35, 0.7, gun), rng.uniform(0.9, 1.0, gun))
    rows = []
    for g, g0 in enumerate(gunler):
        saatler = list(range(4, 16)) + ([3, 16] if g >= seyrek_saat_baslangic_gun else [])
        for h in sorted(saatler):
            sekil = np.sin(np.pi * (h - 3.5) / 13.0) if 4 <= h <= 15 else 0.06
            temel = kapasite_kwp * 0.9 * sekil * kt[g]
            ts = g0 + pd.Timedelta(hours=h)
            for k, ug in enumerate(ufuk_gun):
                if g - ug < 0:
                    continue
                p50 = temel * float(np.exp(rng.normal(0.0, 0.02)))
                y = float(np.clip(p50 * (1.0 + rng.normal(0.0, gercek_sigma[k])), 0.0, kapasite_kwp))
                rows.append({"ts_utc": ts, "power_kw": y, "p10": max(0.0, p50 * (1 - z * ham_sigma)), "p50": p50, "p90": min(kapasite_kwp, p50 * (1 + z * ham_sigma)),
                             "ufuk_saat": float(ug * 24 + h), "run_at": g0 - pd.Timedelta(days=ug)})
    return pd.DataFrame(rows)
