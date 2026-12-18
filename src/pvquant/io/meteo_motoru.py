"""Adaptif Meteoroloji Motoru — M1 (08.12.2026; bkz. 13_ADAPTIF_METEOROLOJI_MIMARI_ONERISI.md).

Tarihsel (kalibrasyon) meteosu için TEK giriş: `getir(lat, lon, start, end, plan, asgari_kapsama)`.
- `KAYIT`: kaynak kaydı (yetenek matrisi ghi/temp/wind, grid, gecikme, hesap, atıf anahtarı). Lisans metni `ext.kaynak.atif.KAYNAKLAR`'da.
- `Plan`: bileşen başına kaynak ('otomatik' ya da KAYIT anahtarı). Varsayılan plan = bugünkü otomatik zincir, BİREBİR:
    ghi : nwp_arsiv → cams → pvgis (≤2023) → nasa_power (≥120 g gecikme)        (= eski arsiv_isinim.gecmis sırası ve kapıları)
    temp/wind: ghi kaynağı veriyorsa aynı kaynak; CAMS'ta `_sicaklik_tamamla` (nwp_arsiv → ayar: era5 → nasa_power; era5_land yalnız elle)
- Çözücü, mevcut adaptörleri AYNI modül özniteliklerinden çağırır (acik_nwp.arsivden_gecmis, arsiv_isinim.cams_df/pvgis_df/_sicaklik_tamamla,
  uydu_isinim.nasa_power_saatlik) → eski testler/yamalar ve davranış değişmez. Formül, eşik, kapı yok; bu modül yalnız KAYNAK seçer.
- Künye (yapısal, `MeteoData.kunye`): plan, bileşen başına kaynak/kapsama/denenenler, atıf anahtarları. Sayı uydurulmaz; kapsama kapısı
  geçmeyen kaynak seçilmez. Elle plan kapsamıyorsa None (fail-closed; çağıran dürüst hata verir).
M2+ (UI şeffaflık, --meteo-plan, deney çerçevesi, bölgesel kanıt) bu sözleşmenin üstüne gelir; burada uygulanmaz.
"""
from __future__ import annotations

import dataclasses

import pandas as pd

BILESENLER = ("ghi", "temp", "wind")
KOLON = {"ghi": "ghi", "temp": "temp_air", "wind": "wind_speed_10m"}
OTOMATIK = "otomatik"


@dataclasses.dataclass(frozen=True)
class Kaynak:
    ad: str
    atif: str | None                 # ext.kaynak.atif.KAYNAKLAR anahtarı (lisans/atıf); None = iç kaynak
    bilesenler: frozenset
    grid: str
    gecikme_gun: int | None
    hesap: str
    kapsama: str
    not_: str = ""


KAYIT: dict[str, Kaynak] = {
    "nwp_arsiv": Kaynak("Kendi NWP arşivi (servis meteosu)", None, frozenset(BILESENLER), "0,25° ECMWF / 0,0625° ICON", 0, "yok",
                        "ARSIV_KESIM_UTC (2026-10-02) →", "kesim öncesi satırlar hiç okunmaz; eğitim = servis"),
    "cams": Kaynak("CAMS Radiation (Copernicus)", "cams", frozenset({"ghi"}), "uydu ~5 km (Meteosat)", 2, "kayıtlı e-posta (PVQUANT_CAMS_EMAIL)",
                   "2004 →", "yalnız ışınım; sıcaklık/rüzgar tamamlanır"),
    "pvgis": Kaynak("PVGIS-SARAH3 (JRC)", "pvgis", frozenset(BILESENLER), "~5 km", None, "yok", "2005–2023", "yalnız 2023 sonuna kadar"),
    "nasa_power": Kaynak("NASA POWER (MERRA-2)", "nasa_power", frozenset(BILESENLER), "0,5°×0,625°; ışınım 1°", 7, "yok", "2001 →",
                         "ışınım kaba; ışınım için ≥120 g gecikme eşiği, sıcaklık için 7 g"),
    "era5": Kaynak("ERA5 (Copernicus CDS, nokta serisi)", "era5", frozenset({"temp", "wind"}), "0,25°", 5, "CDS anahtarı (PVQUANT_CDS_KEY)", "1940 →",
                   "M2: tek-seviye ARCO nokta zaman serisi (alan×yıl isteği CDS maliyet sınırına takılıyordu); nokta×aralık önbelleği"),
    "era5_land": Kaynak("ERA5-Land ARCO zaman serisi (Copernicus CDS)", "era5_land", frozenset({"temp", "wind"}), "0,1° kara", 5,
                        "CDS anahtarı (PVQUANT_CDS_KEY)", "1950 →", "M0: varsayılan KAPALI; yalnız elle plan ya da tarihsel_sicaklik_yedegi=era5_land"),
}
OTOMATIK_SIRA = {"ghi": ("nwp_arsiv", "cams", "pvgis", "nasa_power"), "temp": ("nwp_arsiv", "era5", "nasa_power"), "wind": ("nwp_arsiv", "era5", "nasa_power")}
# Elle sıcaklık/rüzgar kaynağı → arsiv_isinim yedek adaptörü adı (`_sicaklik_tamamla` adayları)
_YEDEK_ADI = {"era5": "era5-cds", "era5_land": "era5-land", "nasa_power": "nasa-power", "nwp_arsiv": "nwp-arsiv"}


@dataclasses.dataclass(frozen=True)
class Plan:
    ghi: str = OTOMATIK
    temp: str = OTOMATIK
    wind: str = OTOMATIK

    def dogrula(self) -> "Plan":
        for b in BILESENLER:
            k = getattr(self, b)
            if k == OTOMATIK:
                continue
            if k not in KAYIT:
                raise ValueError(f"bilinmeyen meteo kaynağı: {k!r} (seçenekler: otomatik, {', '.join(KAYIT)})")
            if b not in KAYIT[k].bilesenler:
                raise ValueError(f"{k} kaynağı {b} bileşenini vermez (verir: {sorted(KAYIT[k].bilesenler)})")
        if (self.temp != OTOMATIK) != (self.wind != OTOMATIK) and OTOMATIK in (self.temp, self.wind):
            pass   # biri elle biri otomatik olabilir; çözücü ayrı ele alır
        return self

    @property
    def otomatik_mi(self) -> bool:
        return self.ghi == OTOMATIK and self.temp == OTOMATIK and self.wind == OTOMATIK

    def sozluk(self) -> dict:
        return dataclasses.asdict(self)


def kayit_ozeti() -> list[dict]:
    """UI/CLI için kaynak kaydı (M2 şeffaflık yüzeyi bunu okur)."""
    return [{"anahtar": k, "ad": v.ad, "bilesenler": sorted(v.bilesenler), "grid": v.grid, "gecikme_gun": v.gecikme_gun, "hesap": v.hesap,
             "kapsama": v.kapsama, "atif": v.atif, "not": v.not_} for k, v in KAYIT.items()]


def _beklenen_saat(start: str, end: str) -> int:
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    return int((b - a) / pd.Timedelta(hours=1)) + 24


def _kapsama(s: pd.Series | None) -> float | None:
    if s is None or len(s) == 0:
        return None
    return round(float(pd.to_numeric(s, errors="coerce").notna().mean()), 3)


def _ghi_coz(lat: float, lon: float, start: str, end: str, plan: Plan, asgari: float, denenen: list):
    """Işınım kaynağı: ('md', MeteoData) tam çerçeve ya da ('df', DataFrame, kaynak_anahtarı, etiket_kaynak_id) ya da None.
    Otomatik sıra ve kapılar = eski `arsiv_isinim.gecmis` ile birebir."""
    from pvquant.io import acik_nwp
    from pvquant.io import arsiv_isinim as ai
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    beklenen = _beklenen_saat(start, end)
    sira = OTOMATIK_SIRA["ghi"] if plan.ghi == OTOMATIK else (plan.ghi,)
    for k in sira:
        if k == "nwp_arsiv":
            try:
                md = acik_nwp.arsivden_gecmis(lat, lon, start, end, asgari)
            except Exception:   # noqa: BLE001 — eski davranış: arşiv hatası sessizce sıradakine
                md = None
            if md is not None:
                denenen.append(f"{k}:ok")
                return ("md", md)
            denenen.append(f"{k}:yok")
        elif k == "cams":
            email = ai.get_settings().cams_email
            if not email:
                denenen.append("cams:e-posta_yok")
                continue
            try:
                df = ai.cams_df(lat, lon, start, end, email)
                if len(df.dropna(subset=["ghi"])) >= asgari * beklenen:
                    denenen.append("cams:ok")
                    return ("df", df, "cams", "cams")
                denenen.append("cams:kapsama_yetersiz")
            except Exception as e:   # noqa: BLE001
                print(f"[meteo][uyari] CAMS alınamadı: {type(e).__name__}: {e}")
                denenen.append(f"cams:hata:{type(e).__name__}")
        elif k == "pvgis":
            if b.year > ai.PVGIS_SON_YIL:
                denenen.append("pvgis:donem_disi")
                continue
            try:
                df = ai.pvgis_df(lat, lon, a.year, b.year).loc[str(a.date()):str(b.date())]
                if len(df) >= asgari * beklenen:
                    denenen.append("pvgis:ok")
                    return ("df", df, "pvgis", df.attrs.get("kaynak", "pvgis-sarah3"))
                denenen.append("pvgis:kapsama_yetersiz")
            except Exception as e:   # noqa: BLE001
                print(f"[meteo][uyari] PVGIS alınamadı: {type(e).__name__}: {e}")
                denenen.append(f"pvgis:hata:{type(e).__name__}")
        elif k == "nasa_power":
            if (pd.Timestamp.now() - b).days <= ai.NASA_GECIKME_GUN:
                denenen.append("nasa_power:gecikme_esigi")
                continue
            try:
                from pvquant.ext.kaynak import uydu_isinim
                df = uydu_isinim.nasa_power_saatlik(lat, lon, start, end).df
                if df["ghi"].notna().sum() >= asgari * beklenen:
                    denenen.append("nasa_power:ok")
                    return ("df", df, "nasa_power", "nasa-power")
                denenen.append("nasa_power:kapsama_yetersiz")
            except Exception as e:   # noqa: BLE001
                print(f"[meteo][uyari] NASA POWER alınamadı: {type(e).__name__}: {e}")
                denenen.append(f"nasa_power:hata:{type(e).__name__}")
    return None


def _elle_bilesen(df: pd.DataFrame, bilesen: str, kaynak: str, lat: float, lon: float, start: str, end: str, kunye: dict) -> bool:
    """Elle seçilen sıcaklık/rüzgar kaynağını çerçeveye yazar (bileşen bağımsız). Kapsama < eşik → False (fail-closed)."""
    from pvquant.io import arsiv_isinim as ai
    ek = ai.yedek_cerceve(_YEDEK_ADI[kaynak], lat, lon, start, end)
    kol = KOLON[bilesen]
    if ek is None or ek.empty or kol not in ek:
        kunye["bilesenler"][bilesen] = {"kaynak": kaynak, "kapsama": 0.0, "denenen": [f"{kaynak}:yok"]}
        return False
    ek.index = ek.index.tz_localize("UTC") if ek.index.tz is None else ek.index.tz_convert("UTC")
    seri = ek[kol].reindex(df.index)
    kaps = _kapsama(seri)
    if kaps is None or kaps < ai.SICAKLIK_ASGARI_KAPSAMA:
        kunye["bilesenler"][bilesen] = {"kaynak": kaynak, "kapsama": kaps, "denenen": [f"{kaynak}:kapsama_yetersiz"]}
        return False
    df[kol] = seri.astype(float)
    kunye["bilesenler"][bilesen] = {"kaynak": kaynak, "kapsama": kaps, "denenen": [f"{kaynak}:ok"]}
    return True


def getir(lat: float, lon: float, start: str, end: str, plan: Plan | None = None, asgari_kapsama: float = 0.9):
    """Kalibrasyon dönemi meteosu → MeteoData (kunye dolu) ya da None. plan=None/otomatik = eski `gecmis` birebir."""
    from pvquant.io import arsiv_isinim as ai
    plan = (plan or Plan()).dogrula()
    kunye: dict = {"surum": "M1", "plan": plan.sozluk(), "bilesenler": {}, "atif": []}
    denenen: list[str] = []
    secim = _ghi_coz(lat, lon, start, end, plan, asgari_kapsama, denenen)
    if secim is None:
        return None
    if secim[0] == "md":
        md = secim[1]
        ghi_k = "nwp_arsiv"
        if plan.temp == OTOMATIK and plan.wind == OTOMATIK:
            kunye["bilesenler"] = {b: {"kaynak": ghi_k, "kapsama": _kapsama(getattr(md, KOLON[b])), "denenen": list(denenen) if b == "ghi" else [f"{ghi_k}:ghi_ile"]}
                                   for b in BILESENLER}
            kunye["atif"] = []
            return dataclasses.replace(md, kunye=kunye)
        df = md.to_dataframe()
        kaynak_id, etiket = md.kaynak, md.nwp_model
    else:
        _, df, ghi_k, kaynak_id = secim
        df = df.copy()
        etiket = None
    kunye["bilesenler"]["ghi"] = {"kaynak": ghi_k, "kapsama": _kapsama(df["ghi"]), "denenen": denenen}
    if ghi_k == "cams":
        if plan.temp == OTOMATIK and plan.wind == OTOMATIK:
            df = ai._sicaklik_tamamla(df, lat, lon, start, end)   # eski yol birebir (nwp_arsiv → ayar zinciri)
            sk = df.attrs.get("sicaklik_kaynagi", "yok")
            kunye["bilesenler"]["temp"] = {"kaynak": sk, "kapsama": df.attrs.get("sicaklik_kapsama"), "denenen": [f"{sk}:tamamlama"]}
            kunye["bilesenler"]["wind"] = {"kaynak": sk, "kapsama": _kapsama(df["wind_speed_10m"]), "denenen": [f"{sk}:tamamlama"]}
            etiket = (f"CAMS Radiation (Copernicus) + sıcaklık/rüzgar: {sk} (kapsama {df.attrs.get('sicaklik_kapsama')})")
        else:
            # Elle: otomatik kalan bileşen için eski tamamlama (nwp_arsiv → ayar zinciri), elle bileşen için seçilen kaynak
            if OTOMATIK in (plan.temp, plan.wind):
                df = ai._sicaklik_tamamla(df, lat, lon, start, end)
                sk = df.attrs.get("sicaklik_kaynagi", "yok")
                for b in ("temp", "wind"):
                    if getattr(plan, b) == OTOMATIK:
                        kunye["bilesenler"][b] = {"kaynak": sk, "kapsama": _kapsama(df[KOLON[b]]), "denenen": [f"{sk}:tamamlama"]}
            else:
                df["temp_air"] = float("nan")
                df["wind_speed_10m"] = float("nan")
            for b in ("temp", "wind"):
                if getattr(plan, b) != OTOMATIK and not _elle_bilesen(df, b, getattr(plan, b), lat, lon, start, end, kunye):
                    print(f"[meteo][uyari] elle {b} kaynağı {getattr(plan, b)} kapsamıyor; plan uygulanamadı")
                    return None
            etiket = "CAMS Radiation (Copernicus) + sıcaklık: {t} / rüzgar: {w}".format(
                t=kunye["bilesenler"]["temp"]["kaynak"], w=kunye["bilesenler"]["wind"]["kaynak"])
    else:
        # pvgis / nasa_power / nwp_arsiv çerçevesi sıcaklık ve rüzgarı kendisi verir
        for b in ("temp", "wind"):
            if getattr(plan, b) == OTOMATIK:
                kunye["bilesenler"][b] = {"kaynak": ghi_k, "kapsama": _kapsama(df[KOLON[b]]), "denenen": [f"{ghi_k}:ghi_ile"]}
            elif not _elle_bilesen(df, b, getattr(plan, b), lat, lon, start, end, kunye):
                print(f"[meteo][uyari] elle {b} kaynağı {getattr(plan, b)} kapsamıyor; plan uygulanamadı")
                return None
        if etiket is None:
            etiket = {"pvgis": df.attrs.get("etiket", "PVGIS-SARAH3 (JRC)"), "nasa_power": "NASA POWER (1°, kaba)"}.get(ghi_k, ghi_k)
        if not plan.otomatik_mi:
            etiket += " + sıcaklık: {t} / rüzgar: {w}".format(t=kunye["bilesenler"]["temp"]["kaynak"], w=kunye["bilesenler"]["wind"]["kaynak"])
    kunye["atif"] = sorted({KAYIT[k].atif for k in {ghi_k, *[v["kaynak"] for v in kunye["bilesenler"].values() if v["kaynak"] in KAYIT]} if KAYIT[k].atif})
    return ai._md(df, lat, lon, kaynak_id, etiket, kunye=kunye)


# ---------------------------------------------------------------------------------------------------------------------------
# 17.12.2026 — isteğe bağlı yağış/kar zenginleştirmesi (Kimber kirlenme / NREL kar). GHI/sıcaklık/rüzgar seçimine DOKUNMAZ;
# yalnız santral künyesi soiling_model/kar_model istediğinde çağrılır. Model BAŞINA girdi doğrulanır: kirlenme → precipitation
# kapsaması, kar → snowfall kapsaması; girdisi olmayan model `girdi_yok` (sessizce pasif kalmaz, künyeden okunur), istenmeyen
# model `istenmedi`. Kaynak: ERA5-Land ARCO tp/sf (CDS anahtarı). Yalnız istenen ve girdisi olan modelin serisi çerçeveye eklenir.
def _model_kunye(istenen: bool, kaps: float | None, toplam: float | None) -> dict:
    if not istenen:
        return {"istenen": False, "durum": "istenmedi"}
    if not kaps:
        return {"istenen": True, "durum": "girdi_yok", "kapsama": kaps}
    return {"istenen": True, "durum": "aktif", "kapsama": kaps, "toplam": toplam}


def yagis_kar_ekle(md, lat: float, lon: float, start: str, end: str, *, kirlenme: bool = False, kar: bool = False):
    import dataclasses
    from pvquant.config import get_settings
    kunye = dict(md.kunye or {})
    if not (kirlenme or kar):
        kunye["yagis_kar"] = {"durum": "istenmedi", "kaynak": None, "kirlenme": _model_kunye(False, None, None), "kar": _model_kunye(False, None, None)}
        return dataclasses.replace(md, kunye=kunye)
    s = get_settings()

    def _yok(neden: str, kaynak=None):
        kunye["yagis_kar"] = {"durum": "girdi_yok", "kaynak": kaynak, "neden": neden[:160],
                              "kirlenme": _model_kunye(kirlenme, None, None), "kar": _model_kunye(kar, None, None)}
        return dataclasses.replace(md, kunye=kunye)
    if not getattr(s, "cds_key", None):
        return _yok("CDS anahtarı tanımlı değil (PVQUANT_CDS_KEY)")
    try:
        from pvquant.ext.kaynak import era5_land
        from pvquant.io import arsiv_isinim as ai
        df = era5_land.yagis_kar_serisi(lat, lon, start, end, dizin=ai._yedek_dizin("era5_land"), url=s.cds_url, key=s.cds_key)
    except Exception as e:   # noqa: BLE001 — erişim/ayrıştırma hatası: uydurma yok, görünür
        return _yok(f"{type(e).__name__}: {e}", kaynak="era5_land")
    idx = md.ghi.index
    yagis = df["precipitation"].reindex(idx)          # hizalama: eksik saat NaN kalır (sıfır değil); geçerli sıfır korunur
    karr = df["snowfall"].reindex(idx)
    kaps_y, kaps_k = _kapsama(yagis), _kapsama(karr)
    k_kir = _model_kunye(kirlenme, kaps_y, round(float(yagis.sum()), 1) if kaps_y else None)
    k_kar = _model_kunye(kar, kaps_k, round(float(karr.sum()), 1) if kaps_k else None)
    aktif = [ad for ad, k in (("kirlenme", k_kir), ("kar", k_kar)) if k["durum"] == "aktif"]
    from pvquant.ext.tahmin.kirlenme import TETIK_ESIGI_CM_SAAT
    kunye["yagis_kar"] = {"durum": ("aktif" if aktif else "girdi_yok"), "aktif_modeller": aktif, "kaynak": "era5_land",
                          "isleme_surumu": df.attrs.get("isleme_surumu"), "varsayim": df.attrs.get("varsayim"), "kirlenme": k_kir, "kar": k_kar,
                          # §48: sözleşme/parametre künyesi (değerler değişmez; tüketici ikinci kaydırma yapmaz, ρ/eşik izlenebilir)
                          "damga_sozlesmesi": df.attrs.get("damga_sozlesmesi"), "ham_damga": df.attrs.get("ham_damga"), "kaydirma_saat": df.attrs.get("kaydirma_saat"),
                          "kar_yogunlugu_kg_m3": df.attrs.get("kar_yogunlugu_kg_m3"), "tetik_esigi_cm_saat": TETIK_ESIGI_CM_SAAT}
    return dataclasses.replace(md, kunye=kunye,
                               precipitation=(yagis.astype(float) if k_kir["durum"] == "aktif" else md.precipitation),
                               snowfall=(karr.astype(float) if k_kar["durum"] == "aktif" else md.snowfall))
