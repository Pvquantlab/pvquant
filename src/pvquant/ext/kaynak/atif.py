"""Kaynak atfı — Gizlilik Anayasası istisnası (v2.245) uyarınca künye üretimi.

Atıf yalnız üç yerde görünür: panel "Hakkında › Veri kaynakları ve lisanslar",
rapor künye sayfası, README. Bu modül o metni tek biçimde üretir; kaynak
listesi GERÇEK kullanımı yansıtmalıdır (kullanılmayan kaynağa atıf yapılmaz).
"""
from __future__ import annotations

from .ortak import KaynakBilgisi

KAYNAKLAR: dict[str, KaynakBilgisi] = {
    "ecmwf": KaynakBilgisi("ECMWF Open Data (IFS / AIFS)", "ECMWF", "CC BY 4.0",
        "https://creativecommons.org/licenses/by/4.0/", "https://www.ecmwf.int/en/forecasts/datasets/open-data", True,
        "0.25°, 15 gün; ssrd/2t/10u/10v/tcc; ENS 50+1 üye; yalnız son ~2–3 gün koşu tutulur"),
    "icon": KaynakBilgisi("ICON-EU (DWD Open Data)", "Deutscher Wetterdienst", "CC BY 4.0",
        "https://www.dwd.de/EN/service/legal_notice/legal_notice.html", "https://opendata.dwd.de/weather/nwp/", True,
        "0.0625° (~7 km), +120 s, 8 koşu/gün; aswdir_s/aswdifd_s; alan 23,5°B–45°D, Türkiye içinde"),
    "gfs": KaynakBilgisi("GFS / GEFS (NOAA NCEP)", "NOAA / NWS", "Kamu malı (public domain)",
        "https://www.weather.gov/disclaimer", "https://nomads.ncep.noaa.gov/", True,
        "0.25°, 16 gün; DSWRF/TMP/UGRD/VGRD/TCDC; GEFS 30+1 üye"),
    "cams": KaynakBilgisi("CAMS Solar Radiation Time-Series", "Copernicus / ECMWF", "CC BY 4.0",
        "https://ads.atmosphere.copernicus.eu/", "https://ads.atmosphere.copernicus.eu/datasets/cams-solar-radiation-timeseries", True,
        "2004→, 1 dk–1 saat; GHI/BHI/DHI/BNI + açık gök; Meteosat alanı (Türkiye dâhil); ~2 gün gecikme. Erişim: SoDa (bkz. ERISIM)"),
    "pvgis": KaynakBilgisi("PVGIS v5.3 (SARAH-3, ERA5)", "Avrupa Komisyonu JRC", "CC BY 4.0",
        "https://commission.europa.eu/legal-notice_en", "https://re.jrc.ec.europa.eu/pvg_tools/en/", True,
        "SARAH-3 2005–2023 saatlik; TMY; 30 çağrı/sn/IP"),
    "era5": KaynakBilgisi("ERA5 (Copernicus CDS)", "Copernicus / ECMWF", "CC BY 4.0 (Copernicus lisansı)",
        "https://cds.climate.copernicus.eu/", "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels", True,
        "1940→, 0.25°, saatlik; ssrd/t2m/u10/v10/tcc; ~5 gün gecikme"),
    "era5_land": KaynakBilgisi("ERA5-Land zaman serisi (Copernicus CDS, ARCO)", "Copernicus / ECMWF", "CC BY 4.0 (Copernicus lisansı)",
        "https://cds.climate.copernicus.eu/", "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-timeseries", True,
        "1950→, 0.1° kara, saatlik nokta serisi; t2m/u10/v10; ~5 gün gecikme; 08.12.2026 M0: varsayılan kapalı (elle plan / tarihsel_sicaklik_yedegi=era5_land)"),
    "nasa_power": KaynakBilgisi("NASA POWER", "NASA LaRC", "Açık (NASA veri politikası)",
        "https://power.larc.nasa.gov/docs/services/", "https://power.larc.nasa.gov/", True,
        "2001→ saatlik; 1° ışınım (kaba); ABD federal verisi; atıf (sürüm + erişim tarihi) ve yayın/yeniden dağıtım bildirimi RİCA edilir"),
    "epias": KaynakBilgisi("EPİAŞ Şeffaflık Platformu", "EPİAŞ", "Kullanım şartları (kayıtlı erişim)",
        "https://seffaflik.epias.com.tr/", "https://seffaflik.epias.com.tr/electricity-service/technical/tr/index.html", True,
        "PTF/SMF/KGÜP/gerçek zamanlı üretim/dengesizlik; TGT kimlik; CAS limitleri"),
    "open_meteo": KaynakBilgisi("Open-Meteo", "Open-Meteo", "CC BY 4.0 (veri); ücretsiz katman ticari ✗",
        "https://open-meteo.com/en/terms", "https://open-meteo.com/", False,
        "KULLANILMIYOR: varsayılan kaynak açık NWP (meteo_kaynak=acik); ücretsiz katman ticari kurulumda açılırsa şartlar ihlal edilir"),
}

# v2.535 (Hakkında doğrulama turu): lisans sayfası son ne zaman, hangi metinle doğrulandı. Yalnız bu oturumda GERÇEKTEN
# okunan sayfalar yazılır; okunmayan kaynak burada yoktur (ekranda «—»). Tarih ISO; not ekranda lisansın altında görünür.
LISANS_DOGRULAMA: dict[str, tuple[str, str]] = {
    "ecmwf": ("2026-11-04", "ECMWF açık veri sayfası: CC BY 4.0 + ECMWF Terms of Use; 0,25° ürün kullanılır (0,1° ürün 20.10.2026'dan var, kullanılmaz)"),
    "icon": ("2026-11-04", "DWD yasal bildirim sayfası: açık mekânsal veri CC BY 4.0, kaynak gösterimi şart"),
    "gfs": ("2026-11-04", "NOAA/NWS sorumluluk reddi sayfası: ABD federal verisi kamu malı, atıf tavsiye edilir"),
    # 16.12.2026 lisans turu (FABLE_HANDOFF §30): sağlayıcı metinleri tarayıcıdan okundu; hukuki yorum değil, metin özeti.
    "cams": ("2026-12-16", "CC BY 4.0 eşdeğeri — ECMWF «Licence to Use Copernicus Products» md.4 ücretsiz/dünya çapında/her yasal amaç, md.5 atıf + sorumluluk reddi; "
                           "SoDa «License Agreement for free products» v2 md.1 ticari kullanım dâhil, md.2 ham/yeniden kurulabilir seri üçüncü tarafa "
                           "yazılı izinsiz verilmez, md.10 kimlik kişisel; SoDa CAMS-data-license v2: CC-BY"),
    "pvgis": ("2026-12-16", "CC BY 4.0 — JRC PVGIS + Avrupa Komisyonu yasal bildirim: yeniden kullanım kararı 2011/833/EU → CC BY 4.0 (kaynak gösterimi şart)"),
    "era5": ("2026-12-16", "CC BY 4.0 eşdeğeri — ECMWF «Licence to Use Copernicus Products» (C3S): md.4 her yasal amaç; md.5 «Generated using / Contains modified Copernicus "
                           "Climate Change Service information [Yıl]» + EC/ECMWF sorumlu değildir"),
    "era5_land": ("2026-12-16", "CC BY 4.0 eşdeğeri — ERA5 ile aynı Copernicus lisansı (C3S)"),
    "nasa_power": ("2026-12-16", "Açık veri — NASA POWER Referencing Guide: servis adı + sürüm (Hourly 2.x) + erişim tarihi; yayın ve yeniden dağıtım bildirimi rica "
                                 "(şart değil); ABD federal verisi, kullanım kısıtı yok"),
}

# 16.12.2026 — gerçek erişim yolu (künye ürün sayfasını gösterir; erişim farklı olabilir). Müşteri yüzeyinde Hakkında'da görünür.
ERISIM: dict[str, str] = {
    "cams": "pvlib.iotools.get_cams → SoDa WPS (www.soda-is.com; kayıtlı e-posta, 500 istek/gün). Veri ADS'teki ürünle aynı (CC-BY).",
    "pvgis": "pvlib.iotools.get_pvgis_hourly → JRC PVGIS API (kayıt istemez, 30 çağrı/sn/IP).",
    "era5": "cdsapi → Copernicus CDS (anahtar; nokta serisi).",
    "era5_land": "cdsapi → Copernicus CDS ARCO nokta serisi (anahtar).",
    "nasa_power": "POWER API hourly/point (anahtar istemez).",
}

# 16.12.2026 — lisans metninin istediği bildirim cümleleri (Copernicus md.5.1.2 «modified» biçimi: PVQuant veriyi işler) + sorumluluk reddi.
ATIF_BILDIRIMI: dict[str, str] = {
    "cams": "Contains modified Copernicus Atmosphere Monitoring Service information {yil}",
    "era5": "Contains modified Copernicus Climate Change Service information {yil}",
    "era5_land": "Contains modified Copernicus Climate Change Service information {yil}",
    "nasa_power": "NASA POWER Project, Hourly 2.x API; erişim tarihi {tarih}",
}
COPERNICUS_REDDI = "Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains."

# 16.12.2026 — SoDa ücretsiz servis lisansı md.2: ham ya da sayısal değerleri «doğru biçimde yeniden kurulabilir» seri üçüncü tarafa
# (müşteri API/panel/rapor/dışa aktarım) VERİLMEZ. PVQuant bu kaynakları yalnız kalibrasyonda kullanır; türev çıktılar (η, tahmin, metrik) serbesttir.
HAM_SERI_DISA_VERILMEZ: frozenset[str] = frozenset({"cams"})


def bildirimler(kullanilan: list[str], tarih=None) -> list[str]:
    """16.12.2026 (SAF). Lisans metinlerinin istediği bildirim cümleleri — yalnız gerçekten kullanılan kaynaklar için; Copernicus
    kaynaklarında tek sorumluluk reddi eklenir. `tarih` None → bugün (NASA «erişim tarihi»; sürüm metni Hourly 2.x)."""
    import datetime as _dt
    t = tarih or _dt.date.today()
    yil = t.year if hasattr(t, "year") else _dt.date.today().year
    out = [ATIF_BILDIRIMI[k].format(yil=yil, tarih=t.isoformat() if hasattr(t, "isoformat") else str(t)) for k in kullanilan if k in ATIF_BILDIRIMI]
    if any(k in ("cams", "era5", "era5_land") for k in kullanilan):
        out.append(COPERNICUS_REDDI)
    return out


def kunye(kullanilan: list[str], urun: str = "PVQuant", tarih=None) -> str:
    """Künye metni (TR). Lisansın üç şartı: kaynak adı, lisans + bağlantı, 'işlenmiştir' notu.
    16.12.2026: + sağlayıcı bildirim cümleleri (Copernicus md.5 / NASA sürüm+tarih) ve gerçek erişim yolu (SoDa)."""
    satirlar = []
    for k in kullanilan:
        b = KAYNAKLAR[k]
        er = f"; erişim: {ERISIM[k]}" if k in ERISIM else ""
        satirlar.append(f"• {b.ad} — {b.kurum}; lisans: {b.lisans} ({b.lisans_url}){er}")
    govde = "\n".join(satirlar)
    bild = "\n".join(bildirimler(kullanilan, tarih))
    return (
        "Veri kaynakları ve lisanslar\n"
        f"{govde}\n"
        + (f"{bild}\n" if bild else "")
        + f"Veriler {urun} tarafından indirilmiş, birleştirilmiş ve işlenmiştir; kaynak kurumlar bu ürünü "
        "desteklemez ve sonuçlardan sorumlu değildir. Ham veriler ilgili kurumların şartlarıyla erişilebilir."
    )


def readme_bolumu(kullanilan: list[str]) -> str:
    """README 'Veri kaynakları' bölümü (Markdown)."""
    satirlar = ["## Veri kaynakları", ""]
    for k in kullanilan:
        b = KAYNAKLAR[k]
        satirlar.append(f"- **{b.ad}** — {b.kurum} · [{b.lisans}]({b.lisans_url}) · [veri]({b.veri_url}) · {b.not_}")
    satirlar += ["", "Veriler PVQuant tarafından işlenmiştir; kaynak kurumlar bu ürünü desteklemez."]
    return "\n".join(satirlar)


def uyumluluk_denetimi(kullanilan: list[str]) -> list[str]:
    """Ticari kullanıma kapalı kaynak varsa uyarı listesi döner (boş = temiz)."""
    return [f"{KAYNAKLAR[k].ad}: ticari kullanım izni yok — {KAYNAKLAR[k].not_}"
            for k in kullanilan if not KAYNAKLAR[k].ticari_kullanim]


def disa_aktarim_denetimi(kaynaklar: list[str]) -> list[str]:
    """16.12.2026 (SAF). Müşteri yüzeyine (API/panel/rapor/dışa aktarım) HAM seri olarak çıkması lisansla yasak kaynaklar → ihlal listesi.
    Boş liste = serbest. Türev çıktılar (kalibrasyon parametresi, tahmin, metrik) kapsam dışıdır."""
    return [f"{KAYNAKLAR[k].ad}: ham/yeniden kurulabilir seri üçüncü tarafa verilemez (SoDa md.2)"
            for k in kaynaklar if k in HAM_SERI_DISA_VERILMEZ]
