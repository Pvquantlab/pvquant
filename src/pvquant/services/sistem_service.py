"""25.10 Faz 3 — SİSTEM İZLEME (platform): zamanlayıcı nabzı, kiracılar arası iş kayıtları (hata ayrıntısıyla),
santral envanteri ve tazelik özeti (gece turu, hava arşivi, piyasa fiyatı, yedek).

Salt okunur servis; tek yazan `nabiz_yaz` (worker, sistem bağlamı). Tahmin/kalibrasyon/hesap servislerine dokunmaz;
«gece turu taze mi» ölçütü isler_service.bayat_isler ile BİREBİR aynıdır (müşteri ve platform aynı hükmü görür).
Okumalar `platform_baglami(aktör)` ile: RLS dışı ama adlı. Müşteri `/v1/isler` sözleşmesi değişmez — orada hata
ayrıntısı bilerek yoktur (v2.282 ilkesi); platform ucu ayrıntıyı gösterir, çünkü günlüğe bakacak olan zaten personeldir."""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

from sqlalchemy import text

from pvquant.db import sistem_baglami, platform_baglami
from pvquant.services import kalite_sozlugu as _ks   # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.services.isler_service import ISIM_TR, URETEN_ISLER, bayat_isler

NABIZ_ARALIK_DK = 5       # worker nabız sıklığı
NABIZ_SESSIZ_DK = 15      # üç kaçırılmış nabız → «sessiz»
BAYAT_SAAT = 30           # isler_service ile aynı eşik
SCADA_BAYAT_SAAT = 48     # santral envanteri: geçerli SCADA bundan eskiyse sorun
KOSU_BAYAT_SAAT = 30      # santral envanteri: son tahmin koşusu bundan eskiyse sorun
METEO_BAYAT_SAAT = 36     # gece_meteo günlük: son indirme bundan eskiyse hava verisi bayat
PIYASA_BAYAT_SAAT = 36    # gece_piyasa günlük: son güncelleme bundan eskiyse piyasa verisi bayat
YEDEK_BAYAT_SAAT = 30
# Platform mini (27.12.2026): son yedek DENEMESİ = yedek almaya gerçekten girişilen son koşu. Her dağıtımda işçi yeniden başlayınca
# `acilis_yedek` «son yedek taze» diye ATLANIR (status = 'atlandi'); o satır deneme değildir. Eskiden son satır durum ayırmadan
# okunuyordu: atlanan kayıt «son deneme başarısız» (veritabanı DİKKAT) ve «yedek doğrulanamadı» gösteriyordu; yanlış pozitif.
# Gerçek hata (status = 'error') aynen yakalanır. `atlandi` sınıflaması G1 (Ü-1) ile aynı: atlanan iş hata değildir.
YEDEK_SON_DENEME_SQL = ("SELECT started, status, detail, sonuc_json FROM jobs_log WHERE job IN ('gece_yedek','acilis_yedek') "
                        "AND status <> 'atlandi' ORDER BY started DESC LIMIT 1")
KUNYE_ALANLARI = ("spec_json", "nwp_kosu_zamani", "nwp_bilesenler_json", "yazilim_surumu", "artefakt_sha16")   # G5-P2: koşu künyesi izlenebilirlik alanları     # gece_yedek günlük (+ açılış yakalaması 24 sa): son başarılı yedek bundan eskiyse bayat
# v2.516 (yönetim boşlukları #3): PLATFORM izleme listesi — uzlaştırma, piyasa ve bakım işleri; her işin kendi eşiği (saat) ve sıklığı.
# Müşteri hükmü (isler_service.URETEN_ISLER / bayat_isler) DEĞİŞMEZ: bu işler düşünce müşteri kartı değil platform kartı uyarır.
# (kod, eşik saat, sıklık, santral gerekir mi — _logla ile santral başına koşan işler 0 santralde iz bırakmaz)
IZLENEN_ISLER = (
    ("gun_ici_tahmin", 30, "gün içi", True),            # ayar (gun_ici_guncelleme) kapalıysa beklenmez
    ("kgup_revizyon_kontrol", 30, "gün içi", True),     # 07:10–18:10 TSİ saat başı
    ("kgup_teslim_kontrol", 36, "günlük", True),        # 15:00 TSİ (01.01.2027: bildirim saati 15:30'da kapanmadan önce; eski 15:35)
    ("iletisim_kontrol", 3, "gün içi", True),           # 01.11 v2.519 (P7a): her saat :50
    ("ptf_kontrol", 36, "günlük", True),                # 01.11 v2.519 (P7a): 14:40 TSİ
    ("teminat_hatirlatma", 36, "günlük", True),         # 01.11 v2.519 (P7a): 10:15 TSİ (hafta sonu da iz bırakır, kural içeride atlar)
    ("avans_hatirlatma", 36, "günlük", True),           # 01.11 v2.519 (P7a): 14:45 TSİ
    ("gun_oncesi_ptf", 36, "günlük", False),            # 14:35 TSİ; «henuz_yok» da başarılı koşudur
    ("gece_piyasa", 36, "günlük", False),
    ("gece_kur", 36, "günlük", False),                  # 01.11 v2.520 (P5a): 16:05 TSİ; hafta sonu da iz bırakır (yeni bülten yok)
    ("gece_epias_uretim", 36, "günlük", True),
    ("alarm", 36, "günlük", True),
    ("gece_hijyen", 36, "günlük", True),
    ("gece_ufuk_sigma", 36, "günlük", True),
    ("gece_konformal", 36, "günlük", True),
    ("rapor_alanlari", 36, "günlük", True),
    ("gece_bagimsiz_dogrulama", 36, "günlük", True),  # 10.11 v2.574 (Faz 1 F1-C): 03:50 TSİ; yetersiz veri «atlandı» da başarılı koşudur
    ("gece_kural_sicili", 36, "günlük", True),   # 12.11 v2.600 (Faz 4 F4-F): 03:08 TSİ; sha aynıysa «yeni: false» da başarılı koşudur
    ("gece_finansal_etki", 36, "günlük", True),  # 11.11 v2.583 (Faz 2 F2-E): 03:55 TSİ; ölçüm yok «atlandı» da başarılı koşudur
    ("gece_portfoy", 36, "günlük", False),  # 11.11 v2.593 (Faz 3 F3-F): 04:05 TSİ; küresel iş (portföy yok «portföy yok» da başarılı koşudur)
    ("aylik_kalibrasyon", 24 * 35, "aylık", True),      # 04.11 v2.531 (ENV-F06): üç aylık üretici iş izlenir; santral başına koşar
    ("aylik_iklim", 24 * 35, "aylık", True),
    ("aylik_bankable", 24 * 35, "aylık", True),
    ("kgup_arsiv_temizlik", 24 * 35, "aylık", False),   # ayın 1'i; hiç koşmamışsa «henüz koşmadı» (uyarı değil)
    ("denetim_temizlik", 24 * 35, "aylık", False),
)
_iso = lambda v: v.isoformat() if v else None  # noqa: E731


def nabiz_yaz(bilesen: str = "worker", ayrinti: dict | None = None) -> None:
    """Worker'dan çağrılır: bileşen başına tek satır UPSERT. Hata yutulur ve günlüğe yazılır — nabız, asıl işleri düşürmez."""
    try:
        with sistem_baglami() as s:
            s.execute(text("INSERT INTO sistem_nabiz(bilesen, zaman, ayrinti) VALUES (:b, now(), CAST(:a AS jsonb)) "
                           "ON CONFLICT (bilesen) DO UPDATE SET zaman = now(), ayrinti = EXCLUDED.ayrinti"),
                      {"b": bilesen, "a": json.dumps(ayrinti or {}, default=str)})
    except Exception as e:  # noqa: BLE001
        print(f"[nabiz] yazılamadı: {type(e).__name__}: {e}")


def _yas_dk(zaman, simdi) -> int | None:
    """Negatife düşmez: DB ile uygulama saati birkaç saniye kayarsa «-1 dk» yazmasın."""
    return None if zaman is None else max(0, int((simdi - zaman).total_seconds() // 60))


def _hiz_sayaci_durumu() -> dict | None:
    try:
        from pvquant.services import kullanim_service
        return kullanim_service.sayac_durumu()
    except Exception:   # noqa: BLE001 — özet bu yüzden düşmez
        return None


def ozet(aktor_id: str) -> dict:
    """Sistem sayfasının KPI'ları. Her alan ya gerçek değer ya None — hiçbir değer uydurulmaz."""
    simdi = dt.datetime.now(dt.timezone.utc)
    with platform_baglami(aktor_id) as s:
        nabiz = s.execute(text("SELECT zaman, ayrinti FROM sistem_nabiz WHERE bilesen = 'worker'")).mappings().first()
        son_ok = {r["job"]: r["son"] for r in s.execute(text(
            "SELECT job, max(started) AS son FROM jobs_log WHERE status IN ('ok', 'atlandi') AND job = ANY(:g) GROUP BY job"),
            {"g": list(URETEN_ISLER)}).mappings().all()}
        gece_son = s.execute(text("SELECT max(started) FROM jobs_log WHERE job = ANY(:g)"), {"g": list(URETEN_ISLER)}).scalar()
        # G5-P2 / F1 künye izlenebilirliği (25.11): son 7 gün YAYIN koşularında boş künye alanları (spec_json, nwp_kosu_zamani,
        # nwp_bilesenler_json, yazilim_surumu; artefakt_sha16 yalnız mode C). Faz 1 raporu: yazilim_surumu 649/753 NULL, artefakt 0/753.
        kunye = s.execute(text(
            "SELECT count(*) AS kosu, count(*) FILTER (WHERE spec_json IS NULL) AS spec_json, count(*) FILTER (WHERE nwp_kosu_zamani IS NULL) AS nwp_kosu_zamani, "
            "count(*) FILTER (WHERE nwp_bilesenler_json IS NULL) AS nwp_bilesenler_json, count(*) FILTER (WHERE yazilim_surumu IS NULL OR yazilim_surumu = '') AS yazilim_surumu, "
            "count(*) FILTER (WHERE mode = 'C' AND artefakt_sha16 IS NULL) AS artefakt_sha16 "
            "FROM forecast_runs WHERE run_at >= now() - interval '7 days' AND COALESCE(etiket, 'yayin') IN ('yayin', 'gun_ici') "
            "AND COALESCE(model, '') <> 'backtest'")).mappings().first()
        # G5-P4 (26.11): her etkin santralin SON yayın koşusu için yeniden kurulabilirlik ön koşulları (yeniden_kurma_service; salt okunur)
        son_kosular = s.execute(text(
            "SELECT DISTINCT ON (r.plant_id) r.id, r.tenant_id FROM forecast_runs r JOIN plants p ON p.id = r.plant_id "
            "WHERE NOT p.archived AND COALESCE(r.etiket, 'yayin') IN ('yayin', 'gun_ici') AND COALESCE(r.model, '') <> 'backtest' "
            "ORDER BY r.plant_id, r.run_at DESC")).mappings().all()
        # Tasarım A (26.11): etkin santrallerin aktif kalibrasyonu (mode, created_at) + son aylık kalibrasyon işi (status, started)
        kalib_satirlar = s.execute(text(
            "SELECT p.id AS plant_id, p.name, c.mode, c.created_at, j.status AS son_is_durum, j.started AS son_is_zaman "
            "FROM plants p LEFT JOIN calibrations c ON c.plant_id = p.id AND c.active "
            "LEFT JOIN LATERAL (SELECT status, started FROM jobs_log WHERE job = 'aylik_kalibrasyon' AND plant_id = p.id "
            "ORDER BY started DESC LIMIT 1) j ON true WHERE NOT p.archived ORDER BY p.name")).mappings().all()
        sayim = s.execute(text(
            "SELECT count(*) AS toplam, count(*) FILTER (WHERE status NOT IN ('ok', 'atlandi')) AS hata, count(*) FILTER (WHERE status = 'atlandi') AS atlandi, "   # G1 (Ü-1)
            "count(*) FILTER (WHERE status = 'ok' AND coalesce(detail, '') = '' AND sonuc_json IS NULL) AS bos_ok "   # Faz 0 P0-06 (20.11): çıktısız «ok» = başarı kanıtı değil
            "FROM jobs_log WHERE started >= now() - interval '24 hours'")).mappings().first()
        yedek_ok = s.execute(text("SELECT max(started) FROM jobs_log WHERE job IN ('gece_yedek','acilis_yedek') AND status = 'ok'")).scalar()
        yedek_son = s.execute(text(YEDEK_SON_DENEME_SQL)).mappings().first()   # P-2a (25.11): sonuc_json['dogrulama'] → yedek doğrulaması sinyali
        piyasa = s.execute(text(
            "SELECT max(ts_utc) AS son_ts, max(guncelleme) AS son_guncelleme, count(*) AS satir FROM piyasa_fiyat")).mappings().first()
        # v2.516 (#4): yön kapsamı ve gün öncesi PTF — 29.10'da yön 0 saatti, kart «güncel»di; artık yön ayrı sınanır
        piyasa_ek = s.execute(text(
            "SELECT max(ts_utc) FILTER (WHERE yon IS NOT NULL AND kaynak = 'epias') AS yon_son, "
            "count(yon) FILTER (WHERE kaynak = 'epias' AND ts_utc >= now() - interval '7 days') AS yon_saat_7g, "
            "count(*) FILTER (WHERE kaynak = 'epias' AND ts_utc >= now() - interval '7 days') AS saat_7g, "
            "max(ts_utc) FILTER (WHERE kaynak = 'epias_gop') AS gop_son FROM piyasa_fiyat")).mappings().first()
        # v2.516 (#3): izlenen işlerin son başarılı koşusu
        izlenen_son = {r["job"]: r["son"] for r in s.execute(text(
            "SELECT job, max(started) AS son FROM jobs_log WHERE status IN ('ok', 'atlandi') AND job = ANY(:g) GROUP BY job"),
            {"g": [k for k, *_ in IZLENEN_ISLER]}).mappings().all()}
        santral = s.execute(text(
            "SELECT count(*) FILTER (WHERE NOT archived) AS etkin, count(*) FILTER (WHERE archived) AS arsivli FROM plants")).mappings().first()
        db_boyut = s.execute(text("SELECT pg_database_size(current_database())")).scalar()
    try:
        from pvquant.io.acik_nwp import arsiv_durumu
        arsiv = arsiv_durumu()
    except Exception:  # noqa: BLE001 — arşiv tablosu boş/yok: sayfa yine açılır
        arsiv = {}
    bayat = bayat_isler(BAYAT_SAAT)
    nabiz_yas = _yas_dk(nabiz["zaman"], simdi) if nabiz else None

    def saat_yas(z) -> float | None:
        if z is None:
            return None
        if isinstance(z, str):
            z = dt.datetime.fromisoformat(z)
        return max(0.0, round((simdi - z).total_seconds() / 3600, 1))

    def bayat_mi(yas: float | None, esik: int) -> bool:
        return yas is None or yas > esik
    piyasa_yas, yedek_yas = saat_yas(piyasa["son_guncelleme"]), saat_yas(yedek_ok)
    izlenen = _izlenen(izlenen_son, simdi, int(santral["etkin"]))
    try:
        from pvquant.services.piyasa_service import kimlik_var
        kimlik: bool | None = bool(kimlik_var())
    except Exception:  # noqa: BLE001 — ayar okunamazsa hüküm verilmez
        kimlik = None
    yon_son, son_ts = piyasa_ek["yon_son"], piyasa["son_ts"]
    yon_bayat = yon_son is None or (son_ts is not None and (son_ts - yon_son) > dt.timedelta(hours=24))   # yön, fiyatın 1 günden fazla gerisindeyse eksik
    return {
        "zaman": simdi.isoformat(),
        "nabiz": {"durum": "yok" if nabiz is None else ("calisiyor" if nabiz_yas <= NABIZ_SESSIZ_DK else "sessiz"),
                  "son": _iso(nabiz["zaman"]) if nabiz else None, "yas_dk": nabiz_yas,
                  "ayrinti": (nabiz["ayrinti"] if isinstance(nabiz["ayrinti"], dict) else json.loads(nabiz["ayrinti"] or "{}")) if nabiz else {},
                  "aralik_dk": NABIZ_ARALIK_DK, "sessiz_dk": NABIZ_SESSIZ_DK},
        "gece_turu": {"taze": not bayat, "bayat_isler": [ISIM_TR.get(b, b) for b in bayat], "son": _iso(gece_son), "esik_saat": BAYAT_SAAT,
                      "uretici_isler": [{"kod": j, "is": ISIM_TR.get(j, j), "son_ok": _iso(son_ok.get(j))} for j in URETEN_ISLER]},
        "isler_24": {"toplam": int(sayim["toplam"]), "hata": int(sayim["hata"]), "atlandi": int(sayim["atlandi"] or 0), "bos_ok": int(sayim["bos_ok"] or 0)},   # Faz 0 P0-06; G1: atlanan ayrı
        "hiz_sayaci": _hiz_sayaci_durumu(),   # Faz 0 §24 #3 (21.11): paylaşımlı hız sayacı sağlığı (bu işçi süreci)
        "meteo": {"esik_saat": METEO_BAYAT_SAAT,
                  "kaynaklar": [{"kaynak": k, "son_indirme": v.get("son"), "nokta": v.get("nokta"), "satir": v.get("satir"),
                                 "ilk": v.get("ilk"), "son_ts": v.get("son_ts"), "yas_saat": saat_yas(v.get("son")),
                                 "bayat": bayat_mi(saat_yas(v.get("son")), METEO_BAYAT_SAAT)} for k, v in sorted(arsiv.items())]},
        "piyasa": {"son_ts": _iso(piyasa["son_ts"]), "son_guncelleme": _iso(piyasa["son_guncelleme"]), "satir": int(piyasa["satir"]),
                   "yas_saat": piyasa_yas, "esik_saat": PIYASA_BAYAT_SAAT, "bayat": bayat_mi(piyasa_yas, PIYASA_BAYAT_SAAT),
                   # v2.516 (#4)
                   "kimlik": kimlik, "yon_son": _iso(yon_son), "yon_saat_7g": int(piyasa_ek["yon_saat_7g"] or 0),
                   "saat_7g": int(piyasa_ek["saat_7g"] or 0), "yon_bayat": bool(yon_bayat), "gop_son": _iso(piyasa_ek["gop_son"])},
        "izlenen": izlenen,   # v2.516 (#3)
        "yedek": {"son_basarili": _iso(yedek_ok), "yas_saat": yedek_yas, "esik_saat": YEDEK_BAYAT_SAAT, "bayat": bayat_mi(yedek_yas, YEDEK_BAYAT_SAAT),
                  "son_deneme": None if yedek_son is None else {"zaman": _iso(yedek_son["started"]), "tamam": yedek_son["status"] == "ok",
                                                                "ayrinti": yedek_son["detail"] or None},
                  # P-2a: son BAŞARILI denemenin dosya düzeyi doğrulaması (eski işçi kaydında yok → None → «doğrulanamadı»)
                  "dogrulama": _yedek_dogrulama_al(yedek_son)},
        "db": {"boyut_bayt": int(db_boyut or 0)},
        "santral": {"etkin": int(santral["etkin"]), "arsivli": int(santral["arsivli"])},
        "kunye": {"pencere_gun": 7, "kosu": int(kunye["kosu"] or 0),
                  "eksik": {a: int(kunye[a] or 0) for a in KUNYE_ALANLARI}},   # G5-P2
        "yeniden_kurma": _yeniden_kurma_ozet(son_kosular),   # G5-P4
        "kalibrasyon": kalibrasyon_ozeti_kur(kalib_satirlar, simdi),   # Tasarım A (26.11): kalibrasyon yaşı sinyali (danışma)
        "golge": _golge_ozet(s, simdi),            # C3: gölge pilotu görünürlüğü (ayar + 7 g gölge koşusu + son gölge işi)
        "mod_c": _mod_c_izleme_ozet(s, simdi),     # C4: son mod_c_izleme koşusu (uyarılar; yoksa «koşmadı»)
    }


def _golge_ozet(s, simdi) -> dict:
    """C3: {etkin, santral_sayisi, kosu_7g, son_is{status, started}, ardisik_hata_max}; okunamazsa {hata}."""
    try:
        from pvquant.services.golge_service import golge_ayarlari
        a = golge_ayarlari()
        kosu = s.execute(text("SELECT count(*) FROM forecast_runs WHERE etiket = 'golge' AND run_at >= :a"), {"a": simdi - dt.timedelta(days=7)}).scalar()
        son = s.execute(text("SELECT status, started FROM jobs_log WHERE job = 'golge_tahmin' ORDER BY started DESC LIMIT 1")).mappings().first()
        rapor = s.execute(text("SELECT status, started FROM jobs_log WHERE job = 'haftalik_golge_raporu' ORDER BY started DESC LIMIT 1")).mappings().first()
        return {"etkin": a["etkin"], "santral_sayisi": len(a["santraller"]), "modlar": list(a["modlar"]), "kosu_7g": int(kosu or 0),
                "son_is": ({"status": son["status"], "started": son["started"].isoformat()} if son else None),
                "son_rapor": ({"status": rapor["status"], "started": rapor["started"].isoformat()} if rapor else None)}
    except Exception as e:   # tablo/ayar hatası görünür kalır
        return {"hata": f"{type(e).__name__}"}


def _mod_c_izleme_ozet(s, simdi) -> dict:
    try:
        r = s.execute(text("SELECT started, status, sonuc_json FROM jobs_log WHERE job = 'mod_c_izleme' ORDER BY started DESC LIMIT 1")).mappings().first()
        if r is None:
            return {"kosmadi": True}
        d = r["sonuc_json"] if isinstance(r["sonuc_json"], dict) else (json.loads(r["sonuc_json"]) if r["sonuc_json"] else {})
        uy = d.get("uyarilar") or []
        return {"kosmadi": False, "started": r["started"].isoformat(), "status": r["status"], "yas_saat": round((simdi - r["started"]).total_seconds() / 3600, 1),
                "uyari_sayisi": len(uy), "kritik": sum(1 for u in uy if u.get("seviye") == "kritik"), "dikkat": sum(1 for u in uy if u.get("seviye") == "dikkat"),
                "uyarilar": [{"imza": u.get("imza"), "seviye": u.get("seviye"), "metin": u.get("metin")} for u in uy[:12]],
                "santral_sayisi": d.get("santral_sayisi")}
    except Exception as e:
        return {"hata": f"{type(e).__name__}"}


def _golge_sinifla(g: dict, k, durum) -> dict:
    """C3: gölge kapalı → UYGULANMIYOR (dürüst; Aralık protokolü); açık ama 7 g koşu yok ya da son iş hata → DİKKAT; aksi SAĞLIKLI."""
    if "hata" in g:
        return k(durum.DOGRULANAMADI, f"gölge özeti okunamadı ({g['hata']})")
    if not g.get("etkin"):
        return k(durum.UYGULANMIYOR, "gölge pilotu kapalı (golge_etkin=kapali); müşteri servisi etkilenmez", **g)
    if g.get("kosu_7g", 0) == 0 or (g.get("son_is") or {}).get("status") == "error":
        return k(durum.DIKKAT, f"gölge açık ama 7 g'de {g.get('kosu_7g', 0)} koşu / son iş {((g.get('son_is') or {}).get('status'))}", **g)
    return k(durum.SAGLIKLI, f"gölge {g['santral_sayisi']} santral, 7 g {g['kosu_7g']} koşu ({', '.join(g['modlar'])})", **g)


def _mod_c_sinifla(m: dict, k, durum) -> dict:
    """C4: izleme koşmadı → DOĞRULANAMADI; > 30 sa eski → DİKKAT; kritik uyarı → KRİTİK; dikkat → DİKKAT; aksi SAĞLIKLI."""
    if "hata" in m:
        return k(durum.DOGRULANAMADI, f"Mod C izleme okunamadı ({m['hata']})")
    if m.get("kosmadi"):
        return k(durum.DOGRULANAMADI, "mod_c_izleme işi henüz koşmadı (günlük 06:45 UTC)")
    if m.get("yas_saat", 0) > 30:
        return k(durum.DIKKAT, f"Mod C izleme {m['yas_saat']} sa önce koştu (> 30 sa); sinyaller bayat", **m)
    if m.get("kritik", 0) > 0:
        return k(durum.KRITIK, f"Mod C: {m['kritik']} kritik uyarı — {m['uyarilar'][0]['metin'] if m.get('uyarilar') else ''}", **m)
    if m.get("dikkat", 0) > 0:
        return k(durum.DIKKAT, f"Mod C: {m['dikkat']} dikkat uyarısı — {m['uyarilar'][0]['metin'] if m.get('uyarilar') else ''}", **m)
    return k(durum.SAGLIKLI, f"Mod C izleme temiz ({m.get('santral_sayisi')} santral)", **m)


def kalibrasyon_yasi_gun(created_at, simdi: dt.datetime) -> int | None:
    """SAF. created_at (tz'li/tz'siz datetime ya da ISO metin) → gün; None/boş → None. tz'siz UTC varsayılır."""
    if created_at is None or created_at == "":
        return None
    z = pd.Timestamp(created_at)
    if z.tzinfo is None:
        z = z.tz_localize("UTC")
    return max(0, int((pd.Timestamp(simdi) - z).total_seconds() // 86400))


def kalibrasyon_durumu(mode, created_at, son_is_durum, son_is_zaman, simdi: dt.datetime, esik_gun: int) -> tuple[str, int | None]:
    """SAF. Santral başına durum kodu: NEVER_CALIBRATED (aktif kalibrasyon yok) · FAILED (son aylık iş 'error' ve aktif kalibrasyondan
    SONRA) · STALE (yaş > esik_gun) · HEALTHY. FAILED, STALE'den önce gelir (yeni başarısızlık eski parametrelerin bayatlığından önemli).
    Döner (durum, yas_gun). Tahmin/mod/parametreye DOKUNMAZ — yalnız sınıflama."""
    yas = kalibrasyon_yasi_gun(created_at, simdi)
    if mode is None or yas is None:
        return "NEVER_CALIBRATED", None
    if son_is_durum == "error":
        iz = pd.Timestamp(son_is_zaman) if son_is_zaman is not None else None
        if iz is not None and iz.tzinfo is None:
            iz = iz.tz_localize("UTC")
        ca = pd.Timestamp(created_at)
        if ca.tzinfo is None:
            ca = ca.tz_localize("UTC")
        if iz is None or iz > ca:
            return "FAILED", yas
    if yas > esik_gun:
        return "STALE", yas
    return "HEALTHY", yas


KALIBRASYON_YAS_UYARI_GUN = 90   # B3: STALE (>60 g) üstüne ikinci eşik — iki aylık iş art arda yenileyememiş; yalnız sinyal, bant/parametre değişmez


def kalibrasyon_ozeti_kur(satirlar, simdi: dt.datetime) -> dict:
    """ozet() alt sözlüğü: {esik_gun, uyari_gun, santraller[{ad, mode, yas_gun, durum, yas_uyari, son_is_durum}], sayim{durum: n}}."""
    from pvquant.services.calib_service import KALIBRASYON_TAZELIK_GUN
    out, sayim = [], {"NEVER_CALIBRATED": 0, "FAILED": 0, "STALE": 0, "HEALTHY": 0}
    for r in satirlar:
        d, yas = kalibrasyon_durumu(r["mode"], r["created_at"], r["son_is_durum"], r["son_is_zaman"], simdi, KALIBRASYON_TAZELIK_GUN)
        sayim[d] += 1
        out.append({"ad": r["name"], "mode": r["mode"], "yas_gun": yas, "durum": d, "son_is_durum": r["son_is_durum"],
                    "yas_uyari": bool(yas is not None and yas > KALIBRASYON_YAS_UYARI_GUN),   # B3
                    "son_is_zaman": _iso(r["son_is_zaman"]) if r["son_is_zaman"] is not None and not isinstance(r["son_is_zaman"], str) else r["son_is_zaman"]})
    return {"esik_gun": KALIBRASYON_TAZELIK_GUN, "uyari_gun": KALIBRASYON_YAS_UYARI_GUN, "santraller": out, "sayim": sayim}


def _yeniden_kurma_ozet(son_kosular) -> dict:
    """G5-P4 (26.11): etkin santrallerin son yayın koşuları yeniden_kurma_service.kurulabilirlik ile sayılır (kurulabilir / kısmi / kurulamaz).
    Her eksik adıyla (ilk 4 ayrı neden) listelenir; okuma çökerse koşu sayısı 0 → «doğrulanamadı» (sayı uydurulmaz)."""
    from pvquant.services import yeniden_kurma_service as yk
    out = {"kosu": 0, "kurulabilir": 0, "kismi": 0, "kurulamaz": 0, "nedenler": []}
    nedenler: list[str] = []
    for r in son_kosular:
        try:
            h = yk.kurulabilirlik(r["tenant_id"], r["id"])
        except Exception:  # bir santralin künyesi okunamazsa sayım o santral olmadan sürer, sayfa açılır
            h = None
        if h is None:
            continue
        out["kosu"] += 1
        out[h["durum"]] += 1
        for n in (h.get("eksik") or []) + (h.get("kismi") or []):
            if n not in nedenler:
                nedenler.append(n)
    out["nedenler"] = nedenler[:4]
    return out


def _izlenen(son_ok: dict, simdi: dt.datetime, etkin_santral: int) -> dict:
    """v2.516 (#3): IZLENEN_ISLER için durum kodu — ok / esik_asimi / henuz_yok (aylık iş hiç koşmadı) / beklenmiyor (ayar kapalı ya da santral yok).
    Kodlar görünen sözcük değildir (panel sözlükten «güncel/eski» yazar).
    `bayat` listesi platform kartının hükmüne girer; müşteri hükmüne girmez."""
    try:
        from pvquant.config import get_settings
        gun_ici_acik = bool(get_settings().gun_ici_guncelleme)
    except Exception:  # noqa: BLE001
        gun_ici_acik = True
    isler_, bayat = [], []
    for kod, esik, siklik, santral_gerek in IZLENEN_ISLER:
        son = son_ok.get(kod)
        if isinstance(son, str):
            son = dt.datetime.fromisoformat(son)
        yas = None if son is None else max(0.0, round((simdi - son).total_seconds() / 3600, 1))
        not_ = None
        if kod == "gun_ici_tahmin" and not gun_ici_acik:
            durum, not_ = "beklenmiyor", "gün içi güncelleme ayarı kapalı"
        elif santral_gerek and etkin_santral == 0:
            durum, not_ = "beklenmiyor", "etkin santral yok; iş santral başına koşar"
        elif son is None:
            durum = "henuz_yok" if siklik == "aylık" else "esik_asimi"
        else:
            durum = "esik_asimi" if yas > esik else "ok"
        if durum == "esik_asimi":
            bayat.append(ISIM_TR.get(kod, kod))
        isler_.append({"kod": kod, "is": ISIM_TR.get(kod, kod), "siklik": siklik, "esik_saat": esik, "son_ok": _iso(son),
                       "yas_saat": yas, "durum": durum, "not": not_})
    return {"isler": isler_, "bayat": bayat}


def alarmlar(aktor_id: str) -> dict:
    """v2.516 (#5): müşteriler arası AÇIK alarm özeti — tanım müşteri panelindekiyle aynı (okunmamış ve 7 günden yeni; damga_service).
    Kural etiketi arka uçtan (alarm_service.KURAL_ETIKET); panel ham kod göstermez."""
    from pvquant.services.alarm_service import KURAL_ETIKET
    with platform_baglami(aktor_id) as s:
        rows = s.execute(text(
            "SELECT rule, count(*) AS n, count(DISTINCT tenant_id) AS musteri FROM alerts "
            "WHERE acked_by IS NULL AND created_at >= now() - interval '7 days' GROUP BY rule ORDER BY n DESC, rule")).mappings().all()
        top = s.execute(text(
            "SELECT count(*) AS n, count(DISTINCT tenant_id) AS musteri, count(DISTINCT plant_id) AS santral, min(created_at) AS en_eski "
            "FROM alerts WHERE acked_by IS NULL AND created_at >= now() - interval '7 days'")).mappings().first()
    return {"acik": int(top["n"] or 0), "musteri": int(top["musteri"] or 0), "santral": int(top["santral"] or 0),
            "en_eski": _iso(top["en_eski"]), "pencere_gun": 7,
            "kurallar": [{"kural": r["rule"], "etiket": KURAL_ETIKET.get(r["rule"], r["rule"]), "adet": int(r["n"]), "musteri": int(r["musteri"])}
                         for r in rows]}


def isler(aktor_id: str, *, saat: int = 48, yalniz_hata: bool = False, job: str | None = None,
          tenant_id: str | None = None, limit: int = 200, plant_id: str | None = None) -> dict:
    """Kiracılar arası iş kayıtları, hata ayrıntısı (jobs_log.detail) DAHİL. Kiracı ve santral adı birleştirilir;
    silinmiş santral/kiracı için ad None kalır (satır yine görünür)."""
    kosul, p = ["j.started >= now() - (:h * interval '1 hour')"], {"h": max(1, min(int(saat), 24 * 30)), "n": max(1, min(int(limit), 1000))}
    if yalniz_hata:
        kosul.append("j.status NOT IN ('ok', 'atlandi')")   # Faz 9 P9: atlanan iş hata değil (G1 sınıflaması ile aynı)
    if job:
        kosul.append("j.job = :j"); p["j"] = job
    if tenant_id:
        kosul.append("j.tenant_id = CAST(:t AS uuid)"); p["t"] = str(tenant_id)
    if plant_id:   # 26.10 D2: envanterden «son hata» tıklaması
        kosul.append("j.plant_id = CAST(:pl AS uuid)"); p["pl"] = str(plant_id)
    with platform_baglami(aktor_id) as s:
        rows = s.execute(text(
            "SELECT j.id, j.job, j.tenant_id, t.name AS kiraci, j.plant_id, p.name AS santral, j.started, j.finished, j.status, j.detail "
            "FROM jobs_log j LEFT JOIN tenants t ON t.id = j.tenant_id LEFT JOIN plants p ON p.id = j.plant_id "
            f"WHERE {' AND '.join(kosul)} ORDER BY j.started DESC LIMIT :n"), p).mappings().all()
    cikti = []
    for r in rows:
        sure = None if r["finished"] is None else round((r["finished"] - r["started"]).total_seconds(), 1)
        cikti.append({"id": str(r["id"]), "kod": r["job"], "is": ISIM_TR.get(r["job"], r["job"]),
                      "tenant_id": str(r["tenant_id"]) if r["tenant_id"] else None, "kiraci": r["kiraci"],
                      "plant_id": str(r["plant_id"]) if r["plant_id"] else None, "santral": r["santral"],
                      "zaman": _iso(r["started"]), "sure_sn": sure, "tamam": r["status"] == "ok", "durum": r["status"],
                      "ayrinti": r["detail"] or None})
    return {"isler": cikti, "pencere_saat": p["h"], "is_turleri": [{"kod": k, "is": v} for k, v in ISIM_TR.items()]}


BILGI_BAYRAKLARI = ("sanal_test", "veri_tarihsel_arsiv", "veri_sentetik", "veri_yok")   # Faz 0 P0-01 (21.11): sorun değil, bilgi


def sorun_bayraklari(sb: dict, son_scada, son_kosu, kiraci_durum: str | None, simdi: dt.datetime) -> list[str]:
    """SAF. Platform santral listesinin bayrakları. Faz 0 (21.11, kullanıcı onayı): sanal test santralında (`santral_turu=sanal_test`)
    `segment_yok`/`scada_yok`/`scada_bayat` üretilmez — canlı ölçüm ve piyasa kaydı beklenmez; yerine bilgi bayrağı `sanal_test`.
    Veri türü (`veri_turu` ≠ canli) ayrı bilgi bayrağıdır (santral türüyle karıştırılmaz). Operasyonel santral bayrakları DEĞİŞMEZ;
    tahmin koşusu bayrakları (`kosu_*`) her türde korunur (sanal test santralları da gece tahmin alır)."""
    sorunlar: list[str] = []
    sanal = sb.get("santral_turu") == "sanal_test"
    if sanal:
        sorunlar.append("sanal_test")
    vt = sb.get("veri_turu")
    if vt and vt != "canli":
        sorunlar.append(f"veri_{vt}")
    if not sanal:
        if sb["segment"] is None:
            sorunlar.append("segment_yok")   # v2.515: segment seçilmeden KÜPST/DSG hesaplanamaz, KGÜP yükümlülüğü bilinmez
        if son_scada is None:
            sorunlar.append("scada_yok")
        elif (simdi - son_scada) > dt.timedelta(hours=SCADA_BAYAT_SAAT):
            sorunlar.append("scada_bayat")
    if son_kosu is None:
        sorunlar.append("kosu_yok")
    elif (simdi - son_kosu) > dt.timedelta(hours=KOSU_BAYAT_SAAT):
        sorunlar.append("kosu_bayat")
    if kiraci_durum != "active":
        sorunlar.append("kiraci_askida")
    return sorunlar


def santraller(aktor_id: str, *, sorunlu: bool = False) -> dict:
    """Tüm kiracıların etkin santralleri: son geçerli SCADA, son tahmin koşusu, son iş hatası; sorun bayrakları eşiklerle.
    `sorunlu=True` yalnız en az bir bayrağı olanları döndürür."""
    simdi = dt.datetime.now(dt.timezone.utc)
    with platform_baglami(aktor_id) as s:
        rows = s.execute(text(
            "SELECT p.id, p.name, p.capacity_kwp, p.tz, p.created_at, p.params_json, t.id AS tenant_id, t.name AS kiraci, t.status AS kiraci_durum, "
            f"(SELECT max(ts_utc) FILTER (WHERE ts_utc <= now()) FROM scada_hourly sh WHERE sh.plant_id = p.id AND {_ks.sql_kosulu('tazelik', 'sh')}) AS son_scada, "
            "(SELECT max(run_at) FROM forecast_runs r WHERE r.plant_id = p.id) AS son_kosu, "
            "(SELECT max(started) FROM jobs_log j WHERE j.plant_id = p.id AND j.status NOT IN ('ok', 'atlandi')) AS son_hata "   # Faz 9 P9
            "FROM plants p JOIN tenants t ON t.id = p.tenant_id WHERE NOT p.archived ORDER BY t.name, p.name")).mappings().all()
        # v2.515 (yönetim boşlukları #1): yarının (İstanbul) teslim günü için KGÜP arşivi — öneri sürümü, bildirilen, EAK. kgup_surum'u platform
        # bağlamı pvq_api ile okur (v2488: BYPASSRLS + varsayılan ayrıcalıklar; göç gerekmez); dosya baytı değil, yalnız sayaçlar.
        yarin = s.execute(text("SELECT (now() AT TIME ZONE 'Europe/Istanbul')::date + 1")).scalar()
        arsiv = {}
        for a in s.execute(text(
                "SELECT plant_id, kaynak, max(surum) AS surum, max(olusturma) AS son FROM kgup_surum WHERE teslim_gunu = :g GROUP BY plant_id, kaynak"),
                {"g": yarin}).mappings().all():
            arsiv.setdefault(str(a["plant_id"]), {})[a["kaynak"]] = {"surum": int(a["surum"]), "son": _iso(a["son"])}
    from pvquant.services.dengesizlik_service import segment_bilgisi
    cikti = []
    for r in rows:
        sb = segment_bilgisi(r["params_json"])
        sorunlar = sorun_bayraklari(sb, r["son_scada"], r["son_kosu"], r["kiraci_durum"], simdi)
        if sorunlu and not [x for x in sorunlar if x not in BILGI_BAYRAKLARI]:   # Faz 0 (21.11): bilgi bayrakları «sorunlu» süzgecine girmez
            continue
        ar = arsiv.get(str(r["id"]), {})
        cikti.append({"id": str(r["id"]), "ad": r["name"], "kapasite_kwp": float(r["capacity_kwp"] or 0), "tz": r["tz"],
                      "olusturma": _iso(r["created_at"]), "tenant_id": str(r["tenant_id"]), "kiraci": r["kiraci"],
                      "kiraci_durum": r["kiraci_durum"], "son_scada": _iso(r["son_scada"]), "son_kosu": _iso(r["son_kosu"]),
                      "son_hata": _iso(r["son_hata"]), "sorunlar": sorunlar,
                      "segment": sb["segment"], "uevcb": sb.get("uevcb"), "kgup_yukumlu": sb["kgup_yukumlu"],   # v2.515
                      "kgup_yarin": {"gun": yarin.isoformat(), "oneri_surum": (ar.get("pvquant") or {}).get("surum"),
                                     "bildirilen": "musteri" in ar, "eak": "eak" in ar}})
    return {"santraller": cikti, "esik": {"scada_saat": SCADA_BAYAT_SAAT, "kosu_saat": KOSU_BAYAT_SAAT}, "toplam": len(rows), "yarin": yarin.isoformat()}


# ======================================================================================================================
# v2.608 (Faz 5 F5-D) — SİSTEM SAĞLIĞI: ozet()'in ham sinyalleri hizmet durumu sözlüğüyle (durum_sozlugu) sınıflanır. ozet() DEĞİŞMEZ.
# Altı bileşen: zamanlayıcı, gece işleri, hava verisi (meteoroloji), EPİAŞ, veritabanı (bağlantı + yedek + yedek doğrulaması), sunucu
# (API + hata günlüğü + 24 sa iş hataları). Sinyali olmayan şey yeşil olmaz: yedek doğrulaması ve API hata günlüğü «doğrulanamadı».
# Dört zaman ayrımı EPİAŞ'ta: son bağlantı (iş), son veri alımı (piyasa_fiyat.guncelleme), en yeni kayıt (ts_utc), kullanılabilirlik (yön).
# ======================================================================================================================
NABIZ_KRITIK_DK = 60   # bir saattir nabız yoksa zamanlayıcı düşmüş sayılır (sessiz = 15 dk)


def _son_is(s, job: str) -> dict | None:
    r = s.execute(text("SELECT started, status, detail FROM jobs_log WHERE job = :j ORDER BY started DESC LIMIT 1"), {"j": job}).mappings().first()
    return None if r is None else {"zaman": _iso(r["started"]), "tamam": r["status"] == "ok", "ayrinti": (r["detail"] or "")[:160] or None}


def _yedek_dogrulama_al(yedek_son) -> dict | None:
    """jobs_log.sonuc_json (jsonb → dict ya da metin) içinden 'dogrulama'; yalnız status ok satırdan; yoksa None."""
    if yedek_son is None or yedek_son["status"] != "ok":
        return None
    sj = yedek_son.get("sonuc_json") if hasattr(yedek_son, "get") else None
    if isinstance(sj, str):
        try:
            sj = json.loads(sj)
        except ValueError:
            return None
    return sj.get("dogrulama") if isinstance(sj, dict) and isinstance(sj.get("dogrulama"), dict) else None


def _yedek_dogrulama_sinifla(dg: dict | None, son_basarili, k, durum) -> dict:
    """P-2a (25.11): dosya düzeyi doğrulama sinyali. Kayıt yoksa «doğrulanamadı» (eski işçi); gzip açılamadıysa KRİTİK; elle dump/rol
    manifesti uyumsuzsa DİKKAT; aksi SAĞLIKLI. pg_restore sınaması yapılmadığı her durumda yazılır (sayı uydurulmaz, iddia şişirilmez)."""
    if son_basarili is None or not dg:
        return k(durum.DOGRULANAMADI, "son yedekte doğrulama kaydı yok; geri yükleme sınaması yapılmıyor, dosyanın açılabilirliği sınanmadı")
    ek = {"dogrulama": dg}
    if not dg.get("gz_ok"):
        return k(durum.KRITIK, f"son yedek dosyası açılamadı ({dg.get('hata') or 'gzip boş'}); yedek kullanılamaz sayılır", **ek)
    uyumsuz = [ad for ad, ok in (("elle dump", dg.get("dump_sha_ok")), ("rol yedeği", dg.get("rol_sha_ok"))) if ok is False]
    dis = "; ".join(f"{ad} {dg.get(k2)} sa önce" for ad, k2 in (("elle dump", "dump_yas_saat"), ("rol yedeği", "rol_yas_saat")) if dg.get(k2) is not None)
    if uyumsuz:
        return k(durum.DIKKAT, f"{', '.join(uyumsuz)} sha256 manifestle uyuşmuyor; gece yedeği açıldı", **ek)
    sha = str(dg.get("sha256") or "")[:12]
    return k(durum.SAGLIKLI, f"gece yedeği baştan sona açıldı ({int(dg.get('acilan_bayt') or 0) // 1_000_000} MB), sha256 {sha}…"
             + (f"; {dis}" if dis else "") + "; pg_restore sınaması yapılmadı", **ek)


def _kunye_sinifla(kn: dict, k, durum) -> dict:
    """G5-P2 (25.11): son N gün yayın koşularında künye alanı boşluğu. Koşu yok → doğrulanamadı; boş alan yok → sağlıklı; var → dikkat
    (hangi alan, kaç koşu). Künye eksikliği tahmini bozmaz ama run_id → sürüm/girdi izlenebilirliğini kırar (Faz 1 raporu satır 49)."""
    kosu = int(kn.get("kosu") or 0)
    if kosu == 0:
        return k(durum.DOGRULANAMADI, f"son {kn.get('pencere_gun', 7)} günde yayın koşusu yok; künye doluluğu ölçülemedi", kosu=0, eksik={})
    eksik = {a: int(n) for a, n in (kn.get("eksik") or {}).items() if int(n or 0) > 0}
    if not eksik:
        return k(durum.SAGLIKLI, f"son {kn.get('pencere_gun', 7)} günde {kosu} yayın koşusu, künye alanları dolu", kosu=kosu, eksik={})
    liste = ", ".join(f"{a} {n}/{kosu}" for a, n in sorted(eksik.items(), key=lambda x: -x[1]))
    return k(durum.DIKKAT, f"son {kn.get('pencere_gun', 7)} günde {kosu} yayın koşusunda boş künye alanı: {liste} (izlenebilirlik eksik)", kosu=kosu, eksik=eksik)


def _yeniden_kurma_sinifla(yk: dict, k, durum) -> dict:
    """G5-P4 (26.11): etkin santrallerin son yayın koşusu yeniden kurulabilir mi (ön koşul sayımı; yeniden üretme yapılmaz). Koşu yok →
    doğrulanamadı; hepsi kurulabilir → sağlıklı; kurulamaz ya da kısmi varsa → dikkat (hangi girdi eksik). Eksiklik tahmini bozmaz,
    «aynı değeri yeniden üretebilirim» iddiasını kırar (Faz 1 G5)."""
    kosu = int(yk.get("kosu") or 0)
    sayi = {a: int(yk.get(a) or 0) for a in ("kurulabilir", "kismi", "kurulamaz")}
    if kosu == 0:
        return k(durum.DOGRULANAMADI, "etkin santral için yayın koşusu yok; yeniden kurulabilirlik ölçülemedi", kosu=0, **sayi)
    if sayi["kurulamaz"] == 0 and sayi["kismi"] == 0:
        return k(durum.SAGLIKLI, f"{kosu} santralin son yayın koşusu künye ve arşivden yeniden kurulabilir", kosu=kosu, **sayi)
    parca = [f"{sayi['kurulamaz']} kurulamaz" if sayi["kurulamaz"] else "", f"{sayi['kismi']} kısmi" if sayi["kismi"] else ""]
    neden = "; ".join(yk.get("nedenler") or [])
    return k(durum.DIKKAT, f"{kosu} santralin son yayın koşusundan {', '.join(x for x in parca if x)}" + (f": {neden}" if neden else ""),
             kosu=kosu, **sayi)


def _kalibrasyon_sinifla(kb: dict, k, durum) -> dict:
    """Tasarım A (26.11): DANIŞMA sinyali — hiç kalibrasyonlu santral yok → doğrulanamadı («kalibrasyonlu mod yok; tahmin Mod A»);
    FAILED/STALE varsa → dikkat (hangi santral, kaç gün); hepsi HEALTHY → sağlıklı. Tahmin sürer; parametre/mod değişmez."""
    s = kb.get("sayim") or {}
    san = kb.get("santraller") or []
    esik = kb.get("esik_gun", 60)
    kalibreli = [x for x in san if x["durum"] != "NEVER_CALIBRATED"]
    if not kalibreli:
        return k(durum.DOGRULANAMADI, f"{len(san)} etkin santralde aktif kalibrasyon yok (tahmin kalibrasyonsuz Mod A); kalibrasyon yaşı ölçülemedi",
                 esik_gun=esik, sayim=s, santraller=san)
    sorunlu = [x for x in san if x["durum"] in ("FAILED", "STALE")]
    if sorunlu:
        uy = kb.get("uyari_gun", KALIBRASYON_YAS_UYARI_GUN)
        parca = ", ".join(f"{x['ad']} ({'son aylık kalibrasyon HATA' if x['durum'] == 'FAILED' else 'bayat'}, {x['yas_gun']} g"
                          f"{f' > {uy} g UYARI' if x.get('yas_uyari') else ''}, Mod {x['mode']})" for x in sorunlu)   # B3: 90 g ikinci eşik
        return k(durum.DIKKAT, f"kalibrasyon sorunu: {parca}; parametreler {esik} günden eski ya da yenilenemedi — tahmin mevcut parametrelerle sürüyor",
                 esik_gun=esik, sayim=s, santraller=san)
    return k(durum.SAGLIKLI, f"{len(kalibreli)} kalibrasyonlu santralda parametreler taze (≤{esik} g); {s.get('NEVER_CALIBRATED', 0)} santral Mod A",
             esik_gun=esik, sayim=s, santraller=san)


def sinifla(o: dict, son_isler: dict[str, dict | None], simdi: dt.datetime) -> dict:
    """SAF: ozet() çıktısı + {iş: son koşu} → altı bileşenin durumu (durum_sozlugu kodları). Test edilebilir; DB yok, saat parametre."""
    from pvquant.services import durum_sozlugu as ds
    D = ds.Durum

    def k(durum, neden, **ek):
        return {"durum": durum.value, "etiket": ds.etiket(durum), "neden": neden, **ek}
    # --- zamanlayıcı (nabız)
    nb = o["nabiz"]
    if nb["durum"] == "yok":
        zam = k(D.DOGRULANAMADI, "işçi henüz nabız yazmadı (eski imaj ya da kapalı)", son=nb["son"], yas_dk=nb["yas_dk"])
    elif nb["yas_dk"] is not None and nb["yas_dk"] > NABIZ_KRITIK_DK:
        zam = k(D.KRITIK, f"son nabız {int(nb['yas_dk'] // 60)} saat önce; zamanlayıcı durmuş olabilir", son=nb["son"], yas_dk=nb["yas_dk"])
    elif nb["durum"] == "sessiz":
        zam = k(D.DIKKAT, f"son nabız {nb['yas_dk']} dk önce (beklenen her {nb['aralik_dk']} dk)", son=nb["son"], yas_dk=nb["yas_dk"])
    else:
        zam = k(D.SAGLIKLI, f"nabız {nb['yas_dk']} dk önce", son=nb["son"], yas_dk=nb["yas_dk"])
    # --- gece işleri (üretici + izlenen)
    gt = o["gece_turu"]; iz = o.get("izlenen") or {"bayat": [], "isler": []}
    if not gt["taze"]:
        gece = k(D.KRITIK, f"{gt['esik_saat']} saattir koşmayan üretici iş: {', '.join(gt['bayat_isler'])}", bayat=gt["bayat_isler"], son=gt["son"])
    elif iz["bayat"]:
        gece = k(D.DIKKAT, f"eşiğini aşan izlenen iş: {', '.join(iz['bayat'])}", bayat=iz["bayat"], son=gt["son"])
    else:
        gece = k(D.SAGLIKLI, "üretici ve izlenen işler eşik içinde", bayat=[], son=gt["son"])
    gece["uretici_isler"] = gt["uretici_isler"]
    gece["is_hatasi_24"] = o["isler_24"]["hata"]
    # --- hava verisi: indirme işi ≠ arşivdeki en yeni koşu
    me = o["meteo"]; kay = me["kaynaklar"]
    son_indirme = max((x["son_indirme"] for x in kay if x["son_indirme"]), default=None)
    en_yeni_kosu = max((x["son_ts"] for x in kay if x.get("son_ts")), default=None)
    if not kay:
        hava = k(D.DOGRULANAMADI, "hava verisi arşivi boş; indirme sinyali yok")
    elif any(x["bayat"] for x in kay):
        hava = k(D.DIKKAT, "eski kaynak: " + ", ".join(f"{x['kaynak']} ({'hiç' if x['yas_saat'] is None else str(int(x['yas_saat'])) + ' saat'})" for x in kay if x["bayat"]))
    else:
        hava = k(D.SAGLIKLI, f"{len(kay)} kaynak güncel")
    hava.update({"son_indirme": son_indirme, "en_yeni_kosu": en_yeni_kosu, "kaynak_sayisi": len(kay), "esik_saat": me["esik_saat"],
                 "son_is": son_isler.get("gece_meteo")})
    # --- EPİAŞ: kimlik, son istek (iş), son veri alımı (guncelleme), en yeni kayıt (ts_utc), kullanılabilirlik (yön)
    pz = o["piyasa"]
    son_is = son_isler.get("gece_piyasa")
    nedenler = []
    if pz["kimlik"] is False:
        ep = k(D.DIKKAT, "EPİAŞ kimliği tanımlı değil: fiyat ve yön çekilemez, uzlaştırma senaryo fiyatıyla hesaplanır")
    elif pz["kimlik"] is None:
        ep = k(D.DOGRULANAMADI, "EPİAŞ kimlik ayarı okunamadı")
    else:
        if son_is is not None and not son_is["tamam"]:
            nedenler.append("son istek hatayla bitti")
        if pz["bayat"]:
            nedenler.append(f"son veri alımı {'yok' if pz['yas_saat'] is None else str(int(pz['yas_saat'])) + ' saat önce'} (eşik {pz['esik_saat']} sa)")
        # gerçekleşen fiyat (en yeni kayıt) tanımı gereği alımdan en az bir gün geridedir; «bağlantı var, yeni kayıt yok» hükmü alım eşiği ve yön üzerinden verilir
        if pz["yon_bayat"]:
            nedenler.append("sistem yönü eksik ya da fiyatın bir günden fazla gerisinde")
        ep = k(D.DIKKAT, "; ".join(nedenler)) if nedenler else k(D.SAGLIKLI, "kimlik var, son istek başarılı, fiyat ve yön güncel")
    ep.update({"kimlik": pz["kimlik"], "son_baglanti": son_is, "son_veri_alimi": pz["son_guncelleme"], "en_yeni_kayit": pz["son_ts"], "yon_son": pz["yon_son"],
               "yon_saat_7g": pz["yon_saat_7g"], "gop_son": pz["gop_son"], "epias_uretim": son_isler.get("gece_epias_uretim")})
    # --- veritabanı: bağlantı (bu özet sorgulandı), yedek, yedek doğrulaması (sinyal yok)
    yd = o["yedek"]
    if yd["son_basarili"] is None:
        yedek = k(D.KRITIK, "hiç başarılı yedek yok")
    elif yd["yas_saat"] is not None and yd["yas_saat"] > 3 * yd["esik_saat"]:
        yedek = k(D.KRITIK, f"son başarılı yedek {int(yd['yas_saat'] // 24)} gün önce")
    elif yd["bayat"] or (yd["son_deneme"] and not yd["son_deneme"]["tamam"]):
        yedek = k(D.DIKKAT, ("son deneme başarısız: " + (yd["son_deneme"]["ayrinti"] or "ayrıntı yok")) if (yd["son_deneme"] and not yd["son_deneme"]["tamam"]) else f"son başarılı yedek {int(yd['yas_saat'])} saat önce (eşik {yd['esik_saat']} sa)")
    else:
        yedek = k(D.SAGLIKLI, f"son başarılı yedek {int(yd['yas_saat'])} saat önce")
    yedek.update({"son_basarili": yd["son_basarili"], "son_deneme": yd["son_deneme"], "esik_saat": yd["esik_saat"]})
    db = {"baglanti": k(D.SAGLIKLI, "özet sorguları yanıt verdi", boyut_bayt=o["db"]["boyut_bayt"]), "yedek": yedek,
          "yedek_dogrulama": _yedek_dogrulama_sinifla(yd.get("dogrulama"), yd["son_basarili"], k, D)}
    # Faz 0 §24 #3 (21.11): paylaşımlı hız sayacı (hiz_pencere) — bu işçi sürecinin gördüğü durum; arızada süreç içi yedek sayaç devrededir
    hs = o.get("hiz_sayaci")
    if hs is not None:
        if hs["saglikli"]:
            db["hiz_sayaci"] = k(D.SAGLIKLI, ("hız sayacı DB'ye yazıyor" if hs["son_basari"] else "hız sayacında hata görülmedi (henüz istek yok)") + " (yanıtı üreten işçi)",
                                 hata_sayisi=hs["hata_sayisi"], son_hata=hs["son_hata"], son_basari=hs["son_basari"])
        else:
            db["hiz_sayaci"] = k(D.DIKKAT, f"hız sayacı DB'ye yazamıyor ({hs['son_hata_turu']}); süreç içi yedek sayaç devrede (yanıtı üreten işçi) — "
                                 "sayım işçi başına, hesap tavanı işçi sayısı kadar gevşer; sunucu günlüğünde [hiz] uyarıları",
                                 hata_sayisi=hs["hata_sayisi"], son_hata=hs["son_hata"], son_basari=hs["son_basari"])
    kn = o.get("kunye")   # G5-P2: koşu künyesi doluluğu (izlenebilirlik: run_id → sürüm/girdi/spec); ozet'te yoksa sinyal yok
    if kn is not None:
        db["kunye"] = _kunye_sinifla(kn, k, D)
    yk = o.get("yeniden_kurma")   # G5-P4: son yayın koşusu yeniden kurulabilirliği; ozet'te yoksa sinyal yok
    if yk is not None:
        db["yeniden_kurma"] = _yeniden_kurma_sinifla(yk, k, D)
    kb = o.get("kalibrasyon")   # Tasarım A: kalibrasyon yaşı/başarısızlık (danışma); ozet'te yoksa sinyal yok
    if kb is not None:
        db["kalibrasyon"] = _kalibrasyon_sinifla(kb, k, D)
    if o.get("golge") is not None:    # C3
        db["golge"] = _golge_sinifla(o["golge"], k, D)
    if o.get("mod_c") is not None:    # C4
        db["mod_c"] = _mod_c_sinifla(o["mod_c"], k, D)
    db_genel = ds.en_kotu([v["durum"] for kk, v in db.items() if kk in ("baglanti", "yedek", "yedek_dogrulama", "hiz_sayaci", "kunye", "yeniden_kurma", "kalibrasyon")]
                          + [db[x]["durum"] for x in ("golge", "mod_c") if x in db and db[x]["durum"] not in (D.UYGULANMIYOR, D.DOGRULANAMADI)])   # C3/C4: kapalı/koşmamış sinyal genel hükmü düşürmez
    db_neden = (db["hiz_sayaci"]["neden"] if hs is not None and not hs["saglikli"]
                else db["yedek"]["neden"] if db["yedek"]["durum"] != "saglikli" else db["yedek_dogrulama"]["neden"])
    db = {**k(db_genel, db_neden), **db}
    # --- sunucu: API (bu yanıt üretildi), hata günlüğü (yok), 24 sa iş hataları
    h24 = o["isler_24"]
    sunucu = {"api": k(D.SAGLIKLI, "bu yanıt API tarafından üretildi; ayrı dış yoklama yok"),
              "hata_gunlugu": k(D.DOGRULANAMADI, "uygulama ve API hata günlüğü panele bağlı değil; sunucu günlüğüne bakılır"),
              "is_hatalari": (k(D.DIKKAT, f"son 24 saatte {h24['hata']} başarısız iş ({h24['toplam']} kayıt)") if h24["hata"] > 0
                              else k(D.DOGRULANAMADI, f"son 24 saatte {h24['toplam']} iş, istisna yok; {h24.get('bos_ok', 0)} iş çıktı yazmadan bitti (boş «ok»: başarı doğrulanamaz — Faz 0 P0-06)") if h24.get("bos_ok", 0) > 0
                              else k(D.SAGLIKLI, f"son 24 saatte {h24['toplam']} iş, hata yok"))}
    sunucu = {**k(ds.en_kotu([sunucu["api"]["durum"], sunucu["hata_gunlugu"]["durum"], sunucu["is_hatalari"]["durum"]]),
                  sunucu["is_hatalari"]["neden"] if (h24["hata"] > 0 or h24.get("bos_ok", 0) > 0) else sunucu["hata_gunlugu"]["neden"]), **sunucu}   # inceleme: boş «ok» nedeni özete çıkar
    bil = {"zamanlayici": zam, "gece_isleri": gece, "hava": hava, "epias": ep, "veritabani": db, "sunucu": sunucu}
    genel = ds.en_kotu([b["durum"] for b in bil.values()])
    return {"durum": genel.value, "etiket": ds.etiket(genel), "sayim": ds.sayim([b["durum"] for b in bil.values()]), "bilesenler": bil,
            "sozluk_surumu": ds.SOZLUK_SURUMU, "esik": {"nabiz_sessiz_dk": NABIZ_SESSIZ_DK, "nabiz_kritik_dk": NABIZ_KRITIK_DK, "gece_saat": BAYAT_SAAT,
                                                       "meteo_saat": METEO_BAYAT_SAAT, "piyasa_saat": PIYASA_BAYAT_SAAT, "yedek_saat": YEDEK_BAYAT_SAAT}}


def sistem_sagligi(aktor_id: str) -> dict:
    """Platform ucu: ozet() (ham) + sinifla() (hüküm) + iş süreleri (platform geneli, 7 gün). Müşteri hizmet sağlığı ayrı uçtadır; burada karıştırılmaz."""
    from pvquant.services.isler_service import sureler
    o = ozet(aktor_id)
    with platform_baglami(aktor_id) as s:
        son_isler = {j: _son_is(s, j) for j in ("gece_meteo", "gece_piyasa", "gece_epias_uretim")}
    simdi = dt.datetime.fromisoformat(o["zaman"])
    return {"zaman": o["zaman"], **sinifla(o, son_isler, simdi), "sureler": sureler(None, gun=7, hepsi=True)[:12], "ham": o,
            "not": "Teknik sağlık: altyapı sinyalleri. Müşteriye kullanılabilir sonuç üretilip üretilmediği ayrı hesaptır (Müşteri hizmet sağlığı)."}
