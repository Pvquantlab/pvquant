"""v2.270 — Dalga 0: veri kaynakları ve lisans künyesi (Gizlilik Anayasası v2.245 istisnası).

Atıf yalnız üç yerde görünür: panel "Hakkında › Veri kaynakları ve lisanslar", rapor künye sayfası, README.
Liste GERÇEK kullanımı yansıtır: meteo ayarı, arşivde görülen kaynaklar, kalibrasyonların kaydettiği geçmiş
kaynağı, piyasa fiyatının kaynağı. Kullanılmayan kaynağa atıf yapılmaz; ticari kullanıma kapalı kaynak varsa uyarı.
"""
from __future__ import annotations

import logging

from pvquant.config import get_settings
from pvquant.ext.kaynak import atif
from pvquant.ext.turkiye import kunye as _kunye   # v2.535: mevzuat listesi künyeli

_log = logging.getLogger(__name__)

# Panel için okunur açıklama (ext not_ alanı README/teknik künye içindir; UI'da parametre adı geçmez)
ACIKLAMA = {
    "ecmwf": "Küresel sayısal hava tahmini; 0,25° ızgara, 15 gün ufuk, günde 2 güncelleme.",
    "icon": "Avrupa bölgesel modeli; ~7 km ızgara, 5 gün ufuk, günde 8 güncelleme; Türkiye alan içinde.",
    "gfs": "Küresel model (NOAA); 0,25° ızgara, 16 gün ufuk.",
    "cams": "Uydu türevli ışınım serisi; ~2 gün gecikme — kalibrasyon geçmişi.",
    "pvgis": "Uydu türevli ışınım arşivi 2005–2023 — iklim zarfı ve kalibrasyon geçmişi.",
    "era5": "Yeniden analiz arşivi; 0,25°, saatlik — kalibrasyon geçmişinde sıcaklık/rüzgar.",
    "era5_land": "Kara yüzeyi yeniden analizi; 0,1°, saatlik — kalibrasyon geçmişinde sıcaklık/rüzgar; yağış/kar girdisi (modeller kapalı).",
    "nasa_power": "Kaba (1°) ışınım arşivi; yalnız eski dönem ve kıyas.",
    "epias": "Piyasa fiyatları (PTF/SMF) — dengesizlik hesabı.",
    "open_meteo": "Ücretsiz katman; ticari kullanıma kapalı.",
}
ARSIV_ETIKET = {"acik-nwp": "Açık NWP harmanı (ECMWF IFS + ICON-EU + GFS)", "gefs": "GEFS üyeleri (31)"}

# Kaynak KODU (meteo attrs.kaynak / kalibrasyon quality_json.meteo_kaynak / meteo künyesi bileşen kaynağı / meteo_arsiv.kaynak) → atıf anahtarı.
# 18.12.2026 (§64): ERA5 ve ERA5-Land yalnız sıcaklık/rüzgar bileşeni olarak kullanılır (meteo_motoru anahtarları «era5»/«era5_land»;
# yedek dizin adları «era5-cds»/«era5-land»); eşleme eksik olduğundan Hakkında'ya ve lisans bildirimlerine düşmüyordu. Kendi arşivi
# («nwp_arsiv», «acik-nwp») ayar listesinde zaten var; «yok»/boş → kaynak yok. "+" ile birleşik kodlar (sıcaklık tamamlama) ayrı ayrı çözülür.
ESLEME = {"acik-nwp": ["ecmwf", "icon"], "nwp_arsiv": [], "nwp-arsiv": [], "cams": ["cams"], "pvgis-sarah3": ["pvgis"], "pvgis": ["pvgis"],
          "nasa-power": ["nasa_power"], "nasa_power": ["nasa_power"], "era5": ["era5"], "era5-cds": ["era5"], "era5_land": ["era5_land"],
          "era5-land": ["era5_land"], "open-meteo": ["open_meteo"], "open_meteo": ["open_meteo"], "epias": ["epias"], "yok": [], "": []}


def kodlardan_kaynaklar(kodlar) -> tuple[list[str], list[str]]:
    """Kaynak kodlarını atıf anahtarlarına çözer: (anahtarlar, eşlenmemiş kodlar). «a+b» birleşik kodlar ayrılır; None/boş atlanır.
    Saf işlev — DB'siz test edilir."""
    out: list[str] = []; eslenmemis: list[str] = []
    for kod in kodlar:
        if not kod:
            continue
        for parca in str(kod).split("+"):
            parca = parca.strip()
            if parca in ESLEME:
                out += ESLEME[parca]
            elif parca:
                eslenmemis.append(parca)
    return out, eslenmemis


def _db_kaynak_kodlari() -> tuple[list[str], bool]:
    """DB'den gerçek kullanım kodları: meteo_arsiv.kaynak, kalibrasyon quality_json.meteo_kaynak (ışınım kaynağı) ve
    18.12.2026 (§64) meteo künyesi bileşen kaynakları (quality_json.meteo.kunye.bilesenler.*.kaynak — ERA5/ERA5-Land sıcaklık-rüzgar
    buradan görünür). Dönüş: (kodlar, epias kullanıldı mı). DB yoksa yükseltir (çağıran yutar)."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    kodlar: list[str] = []
    with sistem_baglami() as s:
        kodlar += [ad for (ad,) in s.execute(text("SELECT DISTINCT kaynak FROM meteo_arsiv"))]
        kodlar += [q for (q,) in s.execute(text("SELECT DISTINCT quality_json->>'meteo_kaynak' FROM calibrations WHERE quality_json ? 'meteo_kaynak'"))]
        kodlar += [b for (b,) in s.execute(text(
            "SELECT DISTINCT b.value->>'kaynak' FROM calibrations c, jsonb_each(c.quality_json->'meteo'->'kunye'->'bilesenler') b "
            "WHERE jsonb_typeof(c.quality_json->'meteo'->'kunye'->'bilesenler') = 'object'"))]
        epias = bool(s.execute(text("SELECT 1 FROM piyasa_fiyat WHERE kaynak='epias' LIMIT 1")).first() or
                     s.execute(text("SELECT 1 FROM ingestion_batches WHERE filename='epias_realtime' LIMIT 1")).first())
    return kodlar, epias


def kaynak_kullanimi() -> dict:
    """Çağrı bazlı sonuç (paylaşılan modül durumu yok — eşzamanlı istekler birbirini etkilemez):
    {"kaynaklar": [atıf anahtarları], "eslenmemis": [ham kodlar — yalnız sunucu tarafı/günlük], "db_hatasi": bool}.
    DB okunamazsa liste yapılandırılmış kaynaklara düşer ve `db_hatasi` True olur (sessiz eksik liste yok: Hakkında bunu müşteri
    diliyle söyler; teknik hata yalnız sunucu günlüğüne). Test/örnek kip (DB yok) aynı yoldan geçer."""
    cfg = get_settings()
    k: list[str] = ["ecmwf", "icon", "gfs", "pvgis"] if cfg.meteo_kaynak == "acik" else ["open_meteo"]
    eslenmemis: list[str] = []; db_hatasi = False
    try:
        kodlar, epias = _db_kaynak_kodlari()
        anahtarlar, eslenmemis = kodlardan_kaynaklar(kodlar)
        k += anahtarlar
        if epias:
            k.append("epias")
    except Exception as e:   # noqa: BLE001 — DB yoksa (test/örnek kip) ya da sorgu hatası: ayar listesi + görünür bayrak
        db_hatasi = True
        _log.warning("kaynak kullanım sorgusu okunamadı (%s); liste yapılandırılmış kaynaklara düştü", type(e).__name__)
    if eslenmemis:
        _log.warning("atıf listesine eşlenmemiş kaynak kodu: %s", ", ".join(sorted(set(eslenmemis))))
    sira = list(atif.KAYNAKLAR)
    return {"kaynaklar": sorted(set(x for x in k if x in atif.KAYNAKLAR), key=sira.index),
            "eslenmemis": sorted(set(eslenmemis)), "db_hatasi": db_hatasi}


def kullanilan_kaynaklar() -> list[str]:
    """Mevcut API: yalnız atıf anahtarları (rapor künyesi, Hakkında)."""
    return kaynak_kullanimi()["kaynaklar"]



# v2.295 — Tablo 3.4 "yasal metin kütüphanesi": madde referansları tek yerde, panelde görünür. v2.535: her satırda birincil künye (kunye.py sicili;
# 03.11.2026 doğrulama arşivi 03_Kaynak_Envanteri ile eş) — Hakkında sayfası arşivle aynı kaynakları anar.
# Katsayılar burada YAZILMAZ (sabitlenmesin) — kod parametriktir, burası yalnız dayanağı gösterir.
MEVZUAT = [
    {"ad": "Depolama Faaliyetleri Yönetmeliği ve DUY depolama hükümleri", "kapsam": "depolama ünitesi beyanı · emre amadelik eşiği %85/%80 (DUY m.81/A) · 30 MW dengeleme birimi eşiği (DUY m.22) · ayrı UEVÇB (DUY m.21(8)) · EK-1 konfigürasyonları",
     "kunye": _kunye.kunye("DEPOLAMA_YON"), "not": "Hazırlık katmanı (v2.543): eşikler mevzuat metninden; emre amadelik ölçüm yöntemi ve 15 dakikalık geçiş tarihi belirsiz etiketli. Oran hesabı ve hibrit akış ayrımı ilk depolamalı müşteriyle."},   # v2.543 (P9)
    {"ad": "DUY — Dengeleme ve Uzlaştırma Yönetmeliği", "kapsam": "KGÜP bildirimi (m.69, 69/A) · dengesizlik fiyatlandırması (m.110–111) · uzlaştırma ve fatura takvimi (m.132–133)",
     "kunye": _kunye.kunye("DUY"), "not": "Pozitif/negatif dengesizlik katsayıları (k/l), V ve fiyat sınırları kural tablosundan (kural motoru) gelir; santral ayarından değişmez."},
    {"ad": "DUY geçici m.40", "kapsam": "15 dakikalık uzlaştırma dönemi", "kunye": "RG 21.01.2025-32789 Md.19; 15 dakikalık DGP en erken 1.1.2028 (RG 05.12.2026-33451 Md.5, Geçici m.40)",
     "not": "15 dakikalık DGP 1.1.2028 tarihinden önce başlatılmaz; bu tarih başlangıç ilanı değildir, fiilî başlangıç duyurulmadı. 15 dakikalık çıktı saatlik tahminin profille bölünmesidir."},
    {"ad": "KÜPST — Kurul kararları", "kapsam": "KGÜP bildirmekle yükümlü birimlerde ayrı sapma kalemi",
     "kunye": _kunye.kunye("KARAR_13025") + " · " + _kunye.kunye("KARAR_14029") + " · " + _kunye.kunye("KARAR_14907"),
     "not": "Katsayı (n) ve tolerans santral ayarından geçersiz kılınabilir (Doğruluk'ta etiketlenir); yalnız yükümlü segmentlerde işler."},
    {"ad": "Dengesizlik katsayıları ve fiyat sınırları — Kurul kararları", "kapsam": "k/l (yöne bağlı), V tabanı, azami fiyat limiti, DSG üye oranı",
     "kunye": _kunye.kunye("KARAR_14030") + " · " + _kunye.kunye("KARAR_14911") + " · " + _kunye.kunye("KARAR_13869") + " · " + _kunye.kunye("KARAR_15046") + " · " + _kunye.kunye("AFL_UE"),
     "not": "Değerler kural tablosunda tarihe göre seçilir (Hakkında › Kural tablosu)."},
    {"ad": "LÜY — Lisanssız Üretim Yönetmeliği", "kapsam": "Dağıtım bağlı lisanssız üretici", "kunye": _kunye.kunye("LUY"),
     "not": "Dengesizlik sorumluluğu görevli tedarik şirketi ya da toplayıcı portföyündedir; segment seçimi bu kuralları uygular."},
    {"ad": "YEKDEM — 5346 sayılı Kanun, YEK Yönetmeliği, Cumhurbaşkanı kararları", "kapsam": "Fiyat rejimi (Cetvel I / 7189), destek süreleri, m.23(6)",
     "kunye": _kunye.kunye("5346") + " · " + _kunye.kunye("YEK_YON") + " · " + _kunye.kunye("CK7189") + " · " + _kunye.kunye("CK2949") + " · " + _kunye.kunye("KARAR_5905"),
     "not": "YEK fiyatı Cetvel I'de günün TCMB kuruyla, 7189'da aylık EPİAŞ ilanıyla; süreler takvimde."},
    {"ad": "Lisans Yönetmeliği ve 6446 sayılı Kanun", "kapsam": "Lisans bedeli taksitleri, ilerleme raporu, bildirim yükümlülükleri, idari yaptırım",
     "kunye": _kunye.kunye("LISANS") + " · " + _kunye.kunye("6446"), "not": "Takvim sayfasındaki uyum adımları; yaptırım tutarı yazılmaz (yıllık tebliğ)."},
    {"ad": "Ölçüm Sistemleri Yönetmeliği ve sayaç usul-esasları", "kapsam": "Sayaç verisinin geliş süresi, OSOS/MASS kaynakları",
     "kunye": _kunye.kunye("OLCUM") + " · " + _kunye.kunye("OSOS_UE") + " · " + _kunye.kunye("KARAR_13995"), "not": "Sayaç sayfasındaki geliş beklentisi ve eksik sayaç alarmı."},
    {"ad": "Teminat Usul ve Esasları", "kapsam": "Dengesizlik teminatı göstergesi", "kunye": _kunye.kunye("TUE"),
     "not": "Risk katsayısının güncel değeri kamuya açık kaynakta yok; Santral ayarlarından girilir."},
    {"ad": "Şeffaflık Platformu veri listesi", "kapsam": "Piyasa fiyatı ve gerçekleşen üretim akışı", "kunye": _kunye.kunye("KARAR_14968") + " · " + _kunye.kunye("SEFFAFLIK"),
     "not": "1.1.2027'den yeni veri listesi; bugünkü akış Karar 10711 kalemleriyle."},
    {"ad": "Piyasa takvimi", "kapsam": "Günlük program akışı", "kunye": "DUY m.69(1), (4) · " + _kunye.kunye("GIP_KAPI") + " · " + _kunye.kunye("TPYS"),
     "not": "Program bildirimi 14:00–15:30 · sistem işletmecisi teyidi 17:00 · gün içi revizyon kapı kapanışı + 30 dk."},
    {"ad": "Resmî tatil ve saat dilimi", "kapsam": "İş günü sayımı, saat etiketleri", "kunye": _kunye.kunye("2429") + " · " + _kunye.kunye("YAZ_SAATI"),
     "not": "Dinî bayramlar Diyanet takvimine göre; Türkiye yıl boyu UTC+3."},
    {"ad": "IEC 61724-1 · IEC 61853 · ISO 15927-4 · ASTM E2848", "kapsam": "PR, güç matrisi, tipik yıl, kapasite testi", "kunye": "uluslararası standartlar (sürüm: IEC 61724-1:2021, IEC 61853-1:2011, ISO 15927-4:2005, ASTM E2848-13)",
     "not": "Sağlık ve rapor hesapları bu standartların tanımlarını izler."},
    {"ad": "Solar Forecast Arbiter metrik sözlüğü", "kapsam": "Karne metrikleri (nMAE, nRMSE, beceri, bant sınavı)", "kunye": "solarforecastarbiter.org — açık metrik tanımları",
     "not": "Doğruluk sayfasındaki tüm ölçüler bu ortak sözlükle hesaplanır — kıyas elma-elma olsun diye."},
]

# v2.535: Hakkında «Meteoroloji arşivi» kartında gösterilen iş — gece_meteo = NWP indirme/arşivleme (tahminden 1 saat önce,
# apps/worker/main.py; GEFS üyeleri de aynı işin içinde). Arşivdeki «son koşu» model başlangıç saatidir (meteo_arsiv.kosu_zamani);
# indirmenin ne zaman denendiği ve başarılı olup olmadığı yalnız jobs_log'dan okunur — ikisi ekranda ayrı gösterilir.
IZLENEN_ARSIV_ISLERI = {"gece_meteo": "Gece hava tahmini indirme ve arşivleme"}


def is_tazeligi(isler: dict[str, str] | None = None) -> dict:
    """{job: {ad, son_basarili, son_deneme, son_durum, son_ayrinti}} — jobs_log'dan (tenant'sız küresel satırlar). Hiçbir değer uydurulmaz:
    kayıt yoksa alanlar None kalır."""
    from sqlalchemy import text
    from pvquant.db import sistem_baglami
    isler = isler or IZLENEN_ARSIV_ISLERI
    out = {j: {"ad": ad, "son_basarili": None, "son_deneme": None, "son_durum": None, "son_ayrinti": None} for j, ad in isler.items()}
    with sistem_baglami() as s:
        for r in s.execute(text("SELECT job, max(started) AS son FROM jobs_log WHERE status = 'ok' AND job = ANY(:g) GROUP BY job"),
                           {"g": list(isler)}).mappings():
            out[r["job"]]["son_basarili"] = r["son"].isoformat() if r["son"] is not None else None
        for r in s.execute(text("SELECT DISTINCT ON (job) job, started, status, detail FROM jobs_log WHERE job = ANY(:g) "
                                "ORDER BY job, started DESC"), {"g": list(isler)}).mappings():
            out[r["job"]].update(son_deneme=r["started"].isoformat() if r["started"] is not None else None,
                                 son_durum=r["status"], son_ayrinti=(r["detail"] or "")[:200] or None)
    return out


def hakkinda() -> dict:
    from pvquant.io import acik_nwp
    kullanim = kaynak_kullanimi(); kull = kullanim["kaynaklar"]
    try:
        arsiv = acik_nwp.arsiv_durumu()
    except Exception:   # noqa: BLE001
        arsiv = {}
    try:
        isler = is_tazeligi()
    except Exception:   # noqa: BLE001
        isler = {}
    return {
        "urun": "PVQuant", "meteo_kaynak": get_settings().meteo_kaynak,
        "kaynaklar": [{"kimlik": k, "ad": atif.KAYNAKLAR[k].ad, "kurum": atif.KAYNAKLAR[k].kurum, "lisans": atif.KAYNAKLAR[k].lisans,
                       "lisans_url": atif.KAYNAKLAR[k].lisans_url, "veri_url": atif.KAYNAKLAR[k].veri_url,
                       "not": ACIKLAMA.get(k, atif.KAYNAKLAR[k].not_),
                       # v2.535: lisans sayfasının son doğrulama tarihi ve notu (yalnız gerçekten okunan sayfalar; yoksa None)
                       "lisans_dogrulama": (atif.LISANS_DOGRULAMA[k][0] if k in atif.LISANS_DOGRULAMA else None),
                       "lisans_notu": (atif.LISANS_DOGRULAMA[k][1] if k in atif.LISANS_DOGRULAMA else None),
                       # 16.12.2026 lisans turu: gerçek erişim yolu (CAMS → SoDa) ve ham seri dışa verilmez işareti
                       "erisim": atif.ERISIM.get(k), "ham_seri_disa_verilmez": k in atif.HAM_SERI_DISA_VERILMEZ}
                      for k in kull],
        "kunye": atif.kunye(kull),
        # 18.12.2026 (§65): müşteri diliyle, ham kod ve teknik hata olmadan; ayrıntı sunucu günlüğünde
        "uyarilar": atif.uyumluluk_denetimi(kull)
                    + (["Kaynak kullanım kayıtları şu anda okunamadı; liste yalnız yapılandırılmış kaynakları gösterir."] if kullanim["db_hatasi"] else [])
                    + ([f"{len(kullanim['eslenmemis'])} kaynak kaydı atıf listesine eşlenemedi; inceleme için kaydedildi."] if kullanim["eslenmemis"] else []),
        "bildirimler": atif.bildirimler(kull),   # 16.12.2026: Copernicus md.5 cümleleri + reddi, NASA sürüm/erişim tarihi
        "arsiv": {ARSIV_ETIKET.get(k, k): v for k, v in arsiv.items()},
        "isler": isler,   # v2.535: indirme işinin son başarılı koşusu / son denemesi (arşivdeki model koşu saatinden ayrı)
        "mevzuat": MEVZUAT,
        "yontem": "Veriler PVQuant tarafından indirilmiş, birleştirilmiş ve işlenmiştir; kaynak kurumlar bu ürünü desteklemez ve sonuçlardan sorumlu değildir.",
    }


def rapor_kunye_satiri(gerceklesme: str = "santral SCADA'sı") -> str:
    """Rapor künye sayfası için tek satır (PDF/HTML): kaynak adları + lisans. `gerceklesme` (Duet D-1, 29.12.2026): gerçekleşen üretimin kaynağı;
    dönem raporu ölçümün fiilî kaynağını verir (aylik_rapor_service.kunye_gerceklesme). Parametresiz çağrı eski metni aynen üretir."""
    kull = [k for k in kullanilan_kaynaklar() if k != "epias"]
    bild = " ".join(atif.bildirimler(kull))   # 16.12.2026: rapor künyesinde de lisans bildirimleri
    return "Hava verisi: " + " · ".join(f"{atif.KAYNAKLAR[k].ad} ({atif.KAYNAKLAR[k].lisans})" for k in kull) + \
        f" · Gerçekleşme: {gerceklesme} · Fizik modeli: pvlib. Veriler PVQuant tarafından işlenmiştir; kaynaklar bu ürünü desteklemez." + \
        (f" {bild}" if bild else "")
