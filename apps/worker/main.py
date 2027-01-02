"""PVQuant worker — dort is: sabah tahmini, gece skill, aylik kalibrasyon, alarm."""
from __future__ import annotations

import datetime as dt
import json as _json
import os as _os
import traceback

import pandas as pd
from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import text

from pvquant.db import sistem_baglami, tenant_baglami
from pvquant.gozlem import sentry_baslat as _sentry_baslat
from pvquant.services import (
    calib_service,
    forecast_service,
    golge_service,  # Faz 1 gölge motoru (28.11.2026; varsayılan kapalı)
    hizmet_uyari_service,  # v2.670 adayı: servis hatası uyarısı
    mod_c_izleme_service,  # C4: Mod C / gölge izleme
    plant_service,
)
from pvquant.services import kalite_sozlugu as _ks  # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.services.alarm_service import KGUP_KONTROL_UTC  # 01.01.2027: saat tek kaynaktan
from pvquant.services.alarm_service import hatirlatma_avans as alarm_avans
from pvquant.services.alarm_service import hatirlatma_teminat as alarm_teminat
from pvquant.services.alarm_service import iletisim_kontrol as alarm_iletisim  # v2.519 (P7a)
from pvquant.services.alarm_service import kgup_kontrol as alarm_kgup_kontrol
from pvquant.services.alarm_service import kgup_revizyon_kontrol as alarm_kgup_revizyon
from pvquant.services.alarm_service import ptf_kontrol as alarm_ptf
from pvquant.services.alarm_service import tara as alarm_tara
from pvquant.services.karne_kurali import yayin_kosu_sql as _yayin_sql  # v2.597 (F4-B)
from pvquant.services.santral_kunye_service import guc_tanimlari as _guc_tanimlari  # v2.599 (F4-E)
from pvquant.zaman import PIYASA_TZ

_sentry_baslat()   # G1 (22.11): sır sızdırmaz tek Sentry başlatıcısı; DSN boşsa/sdk yoksa sessiz geçer



def _guc_dc(plant) -> float:
    """v2.599: karne gündüz maskesi paydası tek kaynaktan (DC)."""
    return float(_guc_tanimlari(plant)["dc_kwp"])

def _tum_santraller():
    with sistem_baglami() as s:
        return [dict(r._mapping) for r in s.execute(text(
            "SELECT p.*, p.tenant_id FROM plants p JOIN tenants t "
            "ON t.id=p.tenant_id WHERE t.status='active' AND NOT p.archived"))]


ATLANDI_IMZALARI = ("atlandı", "atlandi", "kimlik_yok", "kimlik tanımlı değil", "yazılan 0", "yazilan 0")
ATLANDI_DURUMLARI = frozenset({"atlandi", "atlandı", "kimlik_yok"})
SONUC_YOK_NEDEN = "sonuc_yok"


def _sonuc_yok():
    """Faz 9 P9 (F9-F02, 13.12.2026): iş hiç sonuç bildirmediyse (None/boş) boş «ok» YAZILMAZ — jobs_log'a yapılı 'atlandi'
    (neden=sonuc_yok) düşer. Sözleşme: _logla/_logla_tek ile sarılan her iş sonuç sözlüğü (durum ok|atlandi + kanıt) ya da
    metin döner; tests/test_faz9_p3p4p9.py bunu statik olarak (AST) zorlar. 'atlandi' tazeliği bozmaz, hata sayılmaz, hizmet
    sağlığında DİKKAT görünür — iş yapıp da None dönen eski bir yol kalmışsa görünür olur, yeşil maskelenmez."""
    r = {"durum": "atlandi", "neden": SONUC_YOK_NEDEN, "mesaj": "iş sonuç bildirmedi — sonuç sözlüğü dönmeli (Faz 9 P9)"}
    return "atlandi", r["mesaj"], _json.dumps(r)


def _is_durumu(sonuc, det: str) -> str:
    """Faz 1 G1 (22.11.2026, Ü-1 / bulgu Y-1): iş hiç veri yazmadan «atlandı»ysa (kimlik yok, veri yok) status 'ok' değil
    'atlandi' yazılır; tazelik («iş koştu mu») atlanan işi de sayar (isler_service), hizmet sağlığı ise DİKKAT gösterir —
    14→22.11 arasında 9 gün veri gelmemesine rağmen her gösterge yeşildi. error yine yalnız gerçek istisnalar.
    Kural: yapılı sonuçta durum ∈ ATLANDI_DURUMLARI; metin sonuçta ';' ile ayrılan HER parça atlandı imzası taşıyorsa."""
    if isinstance(sonuc, dict):
        return "atlandi" if str(sonuc.get("durum", "")).lower() in ATLANDI_DURUMLARI else "ok"
    if isinstance(sonuc, str) and sonuc.strip():
        import re as _re
        parcalar = [p.strip().lower() for p in sonuc.split(";") if p.strip()]
        def _atlanmis(p: str) -> bool:   # QA İ-4: «atlandı» geçse de sayı yazılmışsa (n=12, yazılan 24) veri üretmiştir
            return any(i in p for i in ATLANDI_IMZALARI) and not _re.search(r"(n=|yaz[ıi]lan )\s*[1-9]", p)
        return "atlandi" if parcalar and all(_atlanmis(p) for p in parcalar) else "ok"
    return "ok"


def _logla(job, fn):
    """Her isi jobs_log'a yazan sarmal — 'dun gece ne oldu' cevabi.
    v2.359: is metni DONDUREBILIR — "yetersiz veri, atlandi" gibi beklenen
    durumlar artik status=ok + detail olarak yazilir; error yalniz GERCEK
    istisnalara kalir (yeni santralin ilk geceleri kirmizi dusmesin)."""
    def ic():
        for plant in _tum_santraller():
            bas = dt.datetime.now(dt.timezone.utc)
            durum, det = "ok", ""
            sonuc_json = None
            try:
                sonuc = fn(plant)
                if sonuc:
                    det = str(sonuc)
                    durum = _is_durumu(sonuc, det)   # G1 (Ü-1): atlanan iş 'atlandi'
                    if isinstance(sonuc, dict):   # v2.598 (F4-C): yapılı sonuç — veri yolu durumu regex yerine bunu okur
                        sonuc_json = _json.dumps(sonuc, default=str)
                else:
                    durum, det, sonuc_json = _sonuc_yok()   # Faz 9 P9: boş «ok» yok
            except Exception as e:
                durum, det = "error", f"{type(e).__name__}: {e}"
                traceback.print_exc()
            with sistem_baglami() as s:
                s.execute(text(
                    "INSERT INTO jobs_log(job,tenant_id,plant_id,started,"
                    " finished,status,detail,sonuc_json) VALUES(:j,:t,:p,:b,now(),:s,:d,CAST(:sj AS jsonb))"),
                    {"j": job, "t": plant["tenant_id"], "p": plant["id"],
                     "b": bas, "s": durum, "d": det[:500], "sj": sonuc_json})
    return ic


def sabah_tahmin(plant):
    kosu_id = forecast_service.uret_ve_kaydet(plant["tenant_id"], plant)
    # v2.264: koşu kaydedildikten SONRA webhook (tahmin.yeni); alıcı hatası koşuyu düşürmez
    from pvquant.services import webhook_service
    webhook_service.sabah_sonrasi(plant, str(kosu_id) if kosu_id else None)
    # Faz 9 P9: koşu kaydı kanıtı (önceden None → jobs_log boş «ok», 150/150 canlı satır)
    return {"durum": "ok" if kosu_id else "atlandi", "kosu_id": str(kosu_id) if kosu_id else None, "etiket": "sabah"}


def golge_tahmin(plant):
    """Faz 1 gölge motoru: santral başına gölge turu (bkz. golge_service.golge_motoru_calistir); sonuç sözlüğü jobs_log'a."""
    return golge_service.golge_motoru_calistir(plant)


def sabah_tahmin_ve_golge():
    """08.12.2026 (gölge zamanlama düzeltmesi, D5 bulgusu): yayın koşusu (sabah_tahmin) → aynı tetikte HEMEN ARDINDAN gölge turu,
    yalnız golge_etkin=acik iken (bayrak koşu anında okunur; kapalıyken jobs_log'a satır düşmez). Daha önce yalnız tam_tur() içindeydi,
    zamanlayıcıda yoktu → gölge pilotu hiç koşmadı. TEK cron işi: ayrı tetik/çift koşu yok. _logla santral başına hatayı yutar (bir
    santralin yayın hatası gölgeyi durdurmaz); gölge motoru yayın koşusu yoksa 'atlandi', aynı NWP yayını için ikinci satır yazmaz
    (golge_tekrar_var). Müşteri koşusu (etiket 'yayin') hiçbir biçimde değişmez."""
    _logla("sabah_tahmin", sabah_tahmin)()
    if golge_service.golge_ayarlari()["etkin"]:
        _logla("golge_tahmin", golge_tahmin)()
    _logla_tek("portfoy_yayin_ara", portfoy_yayin_ara)()   # 14.12 P-B: yayın damgasıyla portföy yarın/eylem ara kayıtları (Genel bakış ek parçası)


def gun_ici_tahmin_ve_portfoy():
    """14.12 P-B: gün içi koşusu (09:30/15:30 UTC) → portföy yarın/eylem ara kayıtları yeni yayın damgasıyla yenilenir (aynı cron slotu, tek iş)."""
    _logla("gun_ici_tahmin", gun_ici_tahmin)()
    _logla_tek("portfoy_yayin_ara", portfoy_yayin_ara)()


def portfoy_yayin_ara(bugun=None):
    """14.12 P-B: kiracı × portföy için `portfoy_alan_service.yayin_sonrasi_ara_yaz` — yarın beklentisi (kural=program) ve eylemler, yayın damgasıyla.
    Okuyucu yalnız damga eşleşirse kullanır; hesaplanamayan yazılmaz. Sonuç sözlüğü (P9)."""
    from zoneinfo import ZoneInfo

    from pvquant.services import portfoy_alan_service as pa
    from pvquant.services import portfoy_varlik_service as pv
    bugun = bugun or dt.datetime.now(ZoneInfo(PIYASA_TZ)).date()
    with sistem_baglami() as s:
        kiracilar = [str(r[0]) for r in s.execute(text("SELECT id FROM tenants WHERE status = 'active'"))]
    yazilan, atlanan, hatali = 0, 0, []
    for tid in kiracilar:
        try:
            portfoyler = pv.portfoyler(tid, tarih=bugun)
        except Exception as e:   # noqa: BLE001
            hatali.append(f"{tid[:8]} liste {type(e).__name__}"); continue
        for pf in portfoyler:
            try:
                r = pa.yayin_sonrasi_ara_yaz(tid, str(pf["id"]), bugun)
                if r.get("tahmin") == "yazıldı" or r.get("revizyon") == "yazıldı":
                    yazilan += 1
                else:
                    atlanan += 1
            except Exception as e:   # noqa: BLE001 — bir portföy diğerlerini düşürmez
                hatali.append(f"{pf.get('ad', '?')[:20]} {type(e).__name__}")
    durum = "ok" if yazilan else "atlandi"
    return {"durum": durum, "yazilan": yazilan, "atlanan": atlanan, "hatali": hatali[:5], "gun": bugun.isoformat()}


def kova_etiketle(ufuk_s: "pd.Series") -> "pd.Series":
    """v2.70: ufuk saatini kovaya esle — 16g ufkuyla dorduncu kova dogdu.
    Eski '72+' kovasi 168 saatlik ufukta fiilen 72-168 idi; 16g kosulari
    baslayinca 3-7g ile 7-15g ayni kovada bulaniklasirdi. Simdi:
    (0,24] / (24,72] / (72,168] / (168,999]. Kova-bazli konformal ayarin
    (defter madde b) hakem verisi 168+ kovasinda birikecek."""
    from pvquant.services.karne_kurali import (
        kova_etiketle as _ke,  # v2.568: tek kural (metin etiket; yeni kovalar eklenebilir)
    )
    return _ke(ufuk_s)


def referans_becerisi(g: "pd.DataFrame", kolon: str) -> tuple[float | None, float | None]:
    """T-03 (SAF). Bir gün+kova grubunda `kolon` referansı (naif | cliper) için (referans WMAPE %, beceri %).
    Ortak saat = ölçüm (power_kw), model (p50_kw) ve referansın üçü de dolu olan saat. İkisi de YALNIZ ortak saatlerde hesaplanır:
      referans WMAPE = Σ|referans − ölçüm| / Σ ölçüm × 100;  model WMAPE(ortak) = Σ|p50 − ölçüm| / Σ ölçüm × 100;
      beceri = 100 × (1 − model WMAPE(ortak) / referans WMAPE).
    Ortak saat < 3 ya da ortak ölçüm toplamı ≤ 0 → (None, None). Referans hatasız (WMAPE 0) → (0.0, None): oran tanımsızdır."""
    if kolon not in g:
        return None, None
    o = g.dropna(subset=[kolon, "power_kw", "p50_kw"])
    if len(o) < 3:
        return None, None
    payda = float(o.power_kw.sum())
    if payda <= 0:
        return None, None
    ref_w = float(abs(o[kolon] - o.power_kw).sum() / payda * 100)
    if ref_w <= 0:
        return ref_w, None
    model_w = float(abs(o.p50_kw - o.power_kw).sum() / payda * 100)
    return ref_w, float(100 * (1 - model_w / ref_w))


def kova_skorlari(df: "pd.DataFrame", capacity_kwp: float, tid, pid) -> list[dict]:
    """v2.247 — gun+kova skorlarinin SAF hesabi (DB'siz, birim-testli). df kolonlari:
    gun, kova, power_kw, p50_kw, naif (NaN olabilir). Mevcut tanimlar AYNEN korunur
    (mape = gunluk WMAPE %, rmse kW, naif WMAPE %, skill %); yanina Solar Forecast
    Arbiter sozlugu eklenir: nmae/nrmse/nmbe = kapasiteye normalize yuzde
    (pvquant.ext.standart.sfa_metrik — Yang 2020 konsensusu). Kapasite <= 0 ise
    normalize kolonlar None (tire ilkesi: uydurma payda yok)."""
    from pvquant.ext.standart import sfa_metrik as _sfa
    satirlar = []
    for (gun, kova), g in df.groupby(["gun", "kova"], observed=True):
        if len(g) < 3:
            continue
        toplam = float(g.power_kw.sum())
        if toplam <= 0:
            continue
        mape = float(abs(g.p50_kw - g.power_kw).sum() / toplam * 100)  # WMAPE
        rmse = float(((g.p50_kw - g.power_kw) ** 2).mean() ** 0.5)
        # T-03: beceri puanı model ile referansı AYNI saatlerde karşılaştırır — ölçüm, model ve ilgili referansın üçünün de geçerli olduğu
        # ortak saatler (naif ve CLIPER için ayrı ayrı). Eskiden pay modelin TÜM saatlerdeki WMAPE'si, payda referansın yalnız kendi dolu
        # saatlerindeki WMAPE'siydi; referansı eksik saatlerdeki model hatası beceriyi haksız düşürüyor ya da yükseltiyordu.
        # Genel WMAPE (mape) tüm geçerli saatlerde KALIR. Ortak saat < 3, ortak ölçüm toplamı 0 ya da referans hatasız (WMAPE 0) ise beceri
        # tanımsızdır → None (sayı uydurulmaz).
        nm, skill = referans_becerisi(g, "naif")
        # v2.279 (Tablo 3.2 satır 6): Yang 2019 referansı — iklimsel + akıllı persistans optimal konveks birleşimi
        cliper_w, skill_c = referans_becerisi(g, "cliper") if "cliper" in g else (None, None)
        nmae = nrmse = nmbe = None
        if capacity_kwp and capacity_kwp > 0:
            obs, fx = g.power_kw, g.p50_kw
            nmae = _sfa.nmae(obs, fx, capacity_kwp)
            nrmse = _sfa.nrmse(obs, fx, capacity_kwp)
            nmbe = _sfa.nmbe(obs, fx, capacity_kwp)
        # v2.248 (Dalga 1.3): P10-P90 bandinin sinavi — yalniz bant dolu saatlerde
        # (p10/p90 NULL olan eski kosular atlanir; <3 saat ise None = '—').
        ol = olasiliksal_skorlar(g, capacity_kwp)
        # v2.95 (sartname S4): naif olcumdur, saklanir — turetme donemi bitti.
        satirlar.append({"t": tid, "p": pid, "g": gun, "k": str(kova),
                         "m": mape, "r": rmse, "s": skill, "n": nm,
                         "na": nmae, "nr": nrmse, "nb": nmbe, "cw": cliper_w, "sc": skill_c, **ol})
    return satirlar


_OL_BOS = {"q10": None, "q50": None, "q90": None, "cr": None, "pc": None, "k10": None, "k90": None, "bn": None, "pc50": None, "icn": None}


def ic_bant_skoru(g: "pd.DataFrame") -> dict:
    """B5 (SAF): PICP50 = P(y ∈ [p25, p75]) ve giren saat sayısı; p25/p75 kolonu yok ya da <3 dolu saat → None (iç bant yok; Mod A/B model
    bandında NULL'dur, uydurulmaz)."""
    if "p25_kw" not in g or "p75_kw" not in g:
        return {"pc50": None, "icn": None}
    d = g.dropna(subset=["p25_kw", "p75_kw", "power_kw"])
    if len(d) < 3:
        return {"pc50": None, "icn": int(len(d))}
    from pvquant.ext.tahmin import dogrulama as _dg
    return {"pc50": _dg.picp(d.power_kw.astype(float), d.p25_kw.astype(float), d.p75_kw.astype(float)), "icn": int(len(d))}


def mod_kunyesi_ekle(satirlar: list[dict], df: "pd.DataFrame") -> list[dict]:
    """B1 (v2674, 01.12): her gün×kova skoruna o saatleri üreten koşuların servis modu ve kalibrasyon kaydı eklenir (SAF, DB'siz).
    Tek mod → `md` o harf, `kid` tek kalibrasyon kaydı (yoksa None); birden çok mod/kalibrasyon → `mk=True`, `md`/`kid` None
    (karışım gizlenmez, baskın mod uydurulmaz). df'te `mode` kolonu yoksa hepsi None (eski kayıt anlamı: bilinmiyor)."""
    if "mode" not in df.columns:
        return [{**r, "md": None, "kid": None, "mk": False} for r in satirlar]
    g = df.groupby(["gun", "kova"], observed=True)
    harita = {}
    for (gun, kova), x in g:
        modlar = sorted({str(m) for m in x["mode"].dropna().unique()})
        kids = sorted({str(k) for k in x["kalibrasyon_id"].dropna().unique()}) if "kalibrasyon_id" in x.columns else []
        karisik = len(modlar) > 1 or len(kids) > 1
        harita[(gun, str(kova))] = {"md": (modlar[0] if len(modlar) == 1 else None), "kid": (kids[0] if (len(kids) == 1 and not karisik) else None), "mk": bool(karisik)}
    return [{**r, **harita.get((r["g"], r["k"]), {"md": None, "kid": None, "mk": False})} for r in satirlar]


def olasiliksal_skorlar(g: "pd.DataFrame", capacity_kwp: float) -> dict:
    """v2.248 — gun+kova icin kantil sinavi (pvquant.ext.tahmin.dogrulama):
    pinball P10/P50/P90 (kW), CRPS (kW, kantillerden), PICP80 (P10<=y<=P90 orani),
    kapsama_p10/p90 (P(y<=q) — reliability uclari), bant_n (ort. genislik/kapasite).
    p10/p90 kolonu yok ya da <3 dolu saat ise hepsi None."""
    ic = ic_bant_skoru(g)   # B5: iç bant bağımsız (dış bant yokken de hesaplanabilir; pratikte ikisi birlikte)
    if "p10_kw" not in g or "p90_kw" not in g:
        return dict(_OL_BOS, **ic)
    d = g.dropna(subset=["p10_kw", "p90_kw"])
    if len(d) < 3:
        return dict(_OL_BOS, **ic)
    from pvquant.ext.tahmin import dogrulama as _dg
    y = d.power_kw.astype(float); q = pd.DataFrame({"p10": d.p10_kw, "p50": d.p50_kw, "p90": d.p90_kw}, index=d.index).astype(float)
    kaps = _dg.reliability(y, q).set_index("tau")["gozlenen"]
    return {"q10": _dg.pinball(y, q.p10, 0.1), "q50": _dg.pinball(y, q.p50, 0.5), "q90": _dg.pinball(y, q.p90, 0.9),
            "cr": _dg.crps_kantillerden(y, q), "pc": _dg.picp(y, q.p10, q.p90),
            "k10": float(kaps.loc[0.1]), "k90": float(kaps.loc[0.9]),
            "bn": (_dg.bant_genisligi(q.p10, q.p90, capacity_kwp) if capacity_kwp and capacity_kwp > 0 else None), **ic}


PERSISTANS_AZAMI_GUN = 16   # G2-B3: naif kaynagi en cok 15 gun geriden (ufuk 15 gun) + 1 gun pay


def persistans_kaynak_ts(ts_utc: "pd.Series", run_at: "pd.Series") -> "pd.Series":
    """G2-B3 (Faz 1 G2B-01) — bilgi-tutarli persistans kaynagi (SAF). Hedef saat t ve yayin ani r icin
    k = floor((t - r) / 24 s) + 1 (en az 1), kaynak = t - 24k saat: yayin anindan ONCE gozlenmis son ayni saat.
    Eski kural (t - 24 s) ufuk > 24 s olan hedeflerde yayin aninda henuz gozlenmemis saati kullaniyordu
    (24-72 / 72-168 / 168+ kovalarinin tamami, program kovasinin ogleden sonrasi). k = 1 iken (0-24, gun_ici)
    kaynak eski kuralla birebir aynidir. Bagimsiz dogrulama motorunun `persistans()` tanimiyla ayni."""
    t = pd.to_datetime(ts_utc, utc=True)
    r = pd.to_datetime(run_at, utc=True)
    k = (((t - r).dt.total_seconds() // 86400.0).astype(int) + 1).clip(lower=1)
    return t - pd.to_timedelta(k * 24, unit="h")


def akilli_persistans(df: "pd.DataFrame", act: "pd.Series", lat, lon, clip: float) -> "pd.Series":
    """G2-B3 — akilli persistans referansi (SAF, DB yok). df: ts_utc, run_at (UTC); act: ts_utc indeksli olcum (kW).
    Formul v2.55 ile ayni: kaynak saat olcumu x cs(t) / cs(kaynak), oran [1/clip, clip] kelepceli;
    cs(kaynak) <= 5 W/m2 (gece) ya da olcum yoksa NaN (sayi uydurulmaz). Yalnizca kaynak saat kurali degisti."""
    import pvlib as _pvlib
    t = pd.to_datetime(df.ts_utc, utc=True)
    kaynak = persistans_kaynak_ts(df.ts_utc, df.run_at)
    ham = kaynak.map(act)
    ts = pd.DatetimeIndex(sorted(set(t) | set(kaynak)))
    cs = _pvlib.location.Location(float(lat), float(lon), tz="UTC").get_clearsky(ts, model="haurwitz").ghi
    cs_t = t.map(cs)
    cs_d = kaynak.map(cs)
    naif = ham * (cs_t / cs_d).clip(1.0 / clip, clip)
    naif[(cs_d <= 5.0) | ham.isna()] = float("nan")
    return naif


CLIPER_GECMIS_GUN = 400   # G2-B1a: CLIPER icin olcum gecmisi (bagimsiz motor `gecmis_olcum_oku` ile ayni: 400 gun)


def karne_cliper(df: "pd.DataFrame", gecmis: "pd.Series", donem_bas, lat, lon) -> "pd.Series":
    """G2-B1a (Faz 1 G2B-02) — karne CLIPER referansi = bagimsiz dogrulama motorunun `cliper()` tanimi (SAF, DB yok).
    df: ts_utc, run_at (UTC); gecmis: ts_utc indeksli olcum (kW); donem_bas: skor penceresinin basi. Iklimsel (ay x saat,
    >= 20 gun) ve tek agirlik (30 gun egitim, k=1 persistans vs iklim) YALNIZ donem_bas oncesi gecmisten; persistans
    bilgi-tutarli (t - 24k). Yetersiz gecmiste NaN (sayi uydurulmaz). Doner: df ile hizali Series."""
    from pvquant.services import bagimsiz_dogrulama_service as _bd
    if df is None or df.empty:
        return pd.Series(dtype=float)
    e = df[["ts_utc", "run_at"]].copy()
    db = pd.Timestamp(donem_bas)
    db = db.tz_localize("UTC") if db.tzinfo is None else db.tz_convert("UTC")
    g = gecmis.copy()
    g.index = pd.to_datetime(g.index, utc=True)
    g = g[(g.index >= db - pd.Timedelta(days=CLIPER_GECMIS_GUN)) & (g.index < db)]   # QA I-8: kesit donem_bas'a bagli -> deterministik
    seri, _bilgi = _bd.cliper(e, g, db, lat, lon, iklimsel_yedek=True)   # G2-B1b: genç santralde kayan 30 g saat-bazlı iklimsel yedek (yalnız karne)
    return pd.Series(pd.to_numeric(seri, errors="coerce").values, index=df.index, dtype=float)


def karne_cliper_kosu_bazli(df: "pd.DataFrame", gecmis: "pd.Series", lat, lon) -> "pd.Series":
    """G2-B1a (QA I-1) — her kosu icin donem_bas = run_at: iklimsel ve agirlik yalniz YAYIN ANINDAN once bilinen gecmisten.
    Sonuc deterministiktir (hangi gece hesaplandigina bagli degil; yeniden hesap ayni degeri verir) ve tahminin bilgi
    kumesiyle tutarlidir (uzun ufuklu kosunun referansi, kosudan sonra gelen gunleri gormez)."""
    out = pd.Series(float("nan"), index=df.index, dtype=float)
    if df is None or df.empty or "run_at" not in df:
        return out
    for run_at, idx in df.groupby("run_at").groups.items():
        out.loc[idx] = karne_cliper(df.loc[idx], gecmis, pd.Timestamp(run_at), lat, lon).values
    return out


def gece_skill(plant, pencere_gun: int = 10):
    """Yeni gerceklesmeleri gecmis kosularla esle, gun+kova skoru yaz.
    v2.16 P1: mape = gunluk WMAPE = sum(|p50-gercek|)/sum(gercek)*100
    (saat-basi MAPE omuz saatlerinde sisiyordu; WMAPE dengesizlik
    maliyetiyle orantili dogru tanim). Naif referans da ayni tanimla."""
    tid, pid = plant["tenant_id"], plant["id"]
    with tenant_baglami(tid) as s:
        df = pd.read_sql(text(
            "SELECT f.ts_utc, f.p50_kw, f.p10_kw, f.p90_kw, f.p25_kw, f.p75_kw, r.run_at, s.power_kw, "   # B5 (v2675): iç bant → PICP50
            " r.model, r.meteo_source, COALESCE(r.etiket, r.meteo_ozet_json->>'etiket') AS etiket, r.mode, r.kalibrasyon_id "   # B1 (v2674): mod kırılımı
            "FROM forecast_values f "
            "JOIN forecast_runs r ON r.id=f.run_id "
            "JOIN scada_hourly s ON s.plant_id=f.plant_id AND s.ts_utc=f.ts_utc"
            f" AND {_ks.sql_kosulu('karne', 's')} "
            "WHERE f.plant_id=:p AND f.ts_utc >= now()-(:g * INTERVAL '1 day')"),
            s.connection(), params={"p": pid, "g": pencere_gun},
            parse_dates=["ts_utc", "run_at"])
    if df.empty:
        return {"durum": "atlandi", "neden": "eşleşen tahmin/gerçekleşen yok", "pencere_gun": pencere_gun}   # Faz 9 P9
    # v2.568 (Faz 0 TK-05/06/09): karne kuralı tek yerde — geriye bakışlı koşular dışarıda, gün içi revizyon ayrı kovada,
    # ana kovalarda saat başına en erken koşu, «program» kovası D-1 KGÜP kesimi öncesi son koşu (karne_kurali.py)
    from pvquant.services import karne_kurali as _kk
    df = _kk.karne_satirlari(df)
    if df.empty:
        return {"durum": "atlandi", "neden": "karne kuralı satır bırakmadı", "pencere_gun": pencere_gun}   # Faz 9 P9
    df["gun"] = df.ts_utc.dt.date
    gunduz = _kk.gunduz_maskesi(df.power_kw, _guc_dc(plant))   # v2.599: payda tek kaynaktan (DC)
    df = df[gunduz]
    if df.empty:
        return {"durum": "atlandi", "neden": "gündüz satırı yok", "pencere_gun": pencere_gun}   # Faz 9 P9
    # v2.55: AKILLI persistans (Kutu 14) — iki duzeltme birden:
    # (1) zaman-bazli dun-ayni-saat: eski shift(24) POZISYONELdi ve gunduz
    #     filtresinden sonra ~2 gun kayiyordu (hizalama hatasi).
    # (2) berrak-gok orani: dun bulutlu / bugun acik farki citaya islenir;
    #     duz 'dun=bugun' citasi puani sisiriyordu (kitap Kutu 14 tuzagi).
    from pvquant.config import get_settings as _gs
    _clip = _gs().skill_naive_ratio_clip
    # v2.130: naif kaynagi pencere+1 gun — kayan pencerenin ilk tam gununun
    # D-1'i cerceve disinda kaliyor, naif NaN'laniyor ve upsert onceki iyi
    # skoru NULL'la eziyordu (skill_daily'de 2-4 Agu yaralari; her kosu
    # sinir gununu yaralar, pencere kayinca yara kalici olur). Gerceklesme
    # artik scada_hourly'den BIR GUN geriden okunur; skor penceresi (df)
    # DEGISMEZ, yalniz naifin referans verisi tamamlanir. Yan kazanc: naif,
    # 'o saatte tahmin satiri da var' ortuk sartindan kurtulur.
    # G2-B3 (Faz 1 G2B-01): naif kaynagi artik yayin anina gore secilir (t - 24k saat; bkz. persistans_kaynak_ts),
    # bu yuzden olcum penceresi en uzun ufuk (15 gun) kadar geriye uzar. Skor penceresi (df) DEGISMEZ.
    with tenant_baglami(tid) as s:
        _act = pd.read_sql(text(
            "SELECT ts_utc, power_kw FROM scada_hourly "
            f"WHERE plant_id=:p AND {_ks.sql_kosulu('karne')} "
            "AND ts_utc >= now()-((:g + :e) * INTERVAL '1 day')"),
            s.connection(), params={"p": pid, "g": pencere_gun, "e": PERSISTANS_AZAMI_GUN},
            parse_dates=["ts_utc"]).drop_duplicates("ts_utc") \
            .set_index("ts_utc").power_kw
    df["naif"] = akilli_persistans(df, _act, plant["lat"], plant["lon"], _clip)
    # v2.279: CLIPER referansı (Yang 2019) — iklimsel (ay×saat) ile persistansın optimal konveks birleşimi. Yetersizse NaN → tire.
    # G2-B1a (Faz 1 G2B-02): tanim artik bagimsiz dogrulama motoruyla AYNI (`bagimsiz_dogrulama_service.cliper`):
    # iklimsel ve tek agirlik (30 gun egitim, bilgi-tutarli persistans) yalniz KOSU ANI (run_at) ONCESI gecmisten
    # (orneklem disi, gelecek yok; QA I-1: koşu bazli cipa → deterministik, gece sayisindan bagimsiz). Eski blok agirligi
    # skorlanan satirlarda ogreniyor ve iklimsele hedef/gelecek gunleri katiyordu; 11 gunluk pencerede hic hesaplanamiyordu.
    try:
        _simdi = pd.Timestamp.now(tz="UTC")
        with tenant_baglami(tid) as s:
            _gecmis = pd.read_sql(text(
                "SELECT ts_utc, power_kw FROM scada_hourly "
                f"WHERE plant_id=:p AND {_ks.sql_kosulu('karne')} "
                "AND ts_utc >= :a AND ts_utc < :b ORDER BY ts_utc"),
                s.connection(), params={"p": pid, "a": _simdi - pd.Timedelta(days=pencere_gun + 16 + CLIPER_GECMIS_GUN), "b": _simdi},
                parse_dates=["ts_utc"]).drop_duplicates("ts_utc").set_index("ts_utc").power_kw
        df["cliper"] = karne_cliper_kosu_bazli(df, _gecmis, plant["lat"], plant["lon"]).values
    except Exception as _e:   # noqa: BLE001 — referans hesabı skoru düşürmez
        print("cliper atlandı:", type(_e).__name__, _e)
    satirlar = kova_skorlari(df, float(plant["capacity_kwp"]), tid, pid)  # v2.247
    if not satirlar:
        return {"durum": "atlandi", "neden": "kova skoru üretilmedi", "pencere_gun": pencere_gun}   # Faz 9 P9
    satirlar = mod_kunyesi_ekle(satirlar, df)   # B1 (v2674): skor satırına servis modu / kalibrasyon kaydı (karışıksa işaretli)
    with tenant_baglami(tid) as s:
        s.execute(text(
            "INSERT INTO skill_daily(tenant_id,plant_id,date,horizon_bucket,"
            " mape,rmse,skill_vs_naive,naive_wmape,nmae,nrmse,nmbe,"
            " pinball_p10,pinball_p50,pinball_p90,crps,picp80,kapsama_p10,kapsama_p90,bant_n,cliper_wmape,skill_vs_cliper,hesap_zamani,"
            " mode,kalibrasyon_id,mod_karisik,picp50,ic_bant_n)"
            " VALUES(:t,:p,:g,:k,:m,:r,:s,:n,:na,:nr,:nb,:q10,:q50,:q90,:cr,:pc,:k10,:k90,:bn,:cw,:sc,now(),:md,CAST(:kid AS uuid),:mk,:pc50,:icn) "
            "ON CONFLICT (plant_id,date,horizon_bucket) DO UPDATE SET "
            " hesap_zamani=now(), yeniden_hesap_sayisi=skill_daily.yeniden_hesap_sayisi+1,"   # v2.597 (F4-B): «yeniden hesaplandı» bayrağı
            " mape=EXCLUDED.mape, rmse=EXCLUDED.rmse,"
            " skill_vs_naive=EXCLUDED.skill_vs_naive,"
            " naive_wmape=EXCLUDED.naive_wmape,"
            " nmae=EXCLUDED.nmae, nrmse=EXCLUDED.nrmse, nmbe=EXCLUDED.nmbe,"
            " pinball_p10=EXCLUDED.pinball_p10, pinball_p50=EXCLUDED.pinball_p50,"
            " pinball_p90=EXCLUDED.pinball_p90, crps=EXCLUDED.crps, picp80=EXCLUDED.picp80,"
            " kapsama_p10=EXCLUDED.kapsama_p10, kapsama_p90=EXCLUDED.kapsama_p90,"
            " bant_n=EXCLUDED.bant_n, cliper_wmape=EXCLUDED.cliper_wmape, skill_vs_cliper=EXCLUDED.skill_vs_cliper,"
            " mode=EXCLUDED.mode, kalibrasyon_id=EXCLUDED.kalibrasyon_id, mod_karisik=EXCLUDED.mod_karisik,"   # B1 (v2674)
            " picp50=EXCLUDED.picp50, ic_bant_n=EXCLUDED.ic_bant_n"), satirlar)   # B5 (v2675)
    # Faz 9 P9: yazılan skor satırı kanıtı
    return {"durum": "ok", "satir": len(satirlar), "gun": sorted({str(r.get("g")) for r in satirlar if r.get("g") is not None}), "pencere_gun": pencere_gun}


def gece_ufuk_sigma(plant, pencere_gun: int = 60):
    """v2.279 — ufukla büyüyen belirsizlik: geçmiş artıklardan kova başına σ(h) (params_json.ufuk_sigma)."""
    from pvquant.services import ufuk_service
    r = ufuk_service.gece_ufuk_sigma(plant["tenant_id"], plant, gun=pencere_gun)
    if r:
        print("gece_ufuk_sigma:", plant.get("name"), {k: r["sigma_kw"][k] for k in list(r["sigma_kw"])[:3]}, "…", r["n"], "saat")
        return {"durum": "ok", "n_saat": int(r["n"]), "kova": len(r["sigma_kw"]), "pencere_gun": pencere_gun}   # Faz 9 P9
    return {"durum": "atlandi", "neden": "yetersiz artık geçmişi — σ(h) değişmedi", "pencere_gun": pencere_gun}
def gece_kural_sicili(_plant=None):
    """v2.600 (F4-F): mevzuat kural sicilinin anlık görüntüsü — sha16 yeni ise kural_sicili_anlik'e satır; sonuç jobs_log.sonuc_json'da."""
    from pvquant.services import kural_sicili_service
    return kural_sicili_service.gece_kural_sicili()


def gece_abonelik(_plant=None):
    """v2.609 (Faz 6 F6-C): abonelik durumlarını tarihlerden türetir (sona_eriyor / yenileme_bekliyor / sona_erdi); küresel, yalnız sözcük (uyarı kipi)."""
    from pvquant.db import platform_baglami
    from pvquant.services import abonelik_service
    with platform_baglami("gece_abonelik") as s:
        sonuc = abonelik_service.gece_turet(s)
        sonuc["kota_asimi"] = abonelik_service.kota_asimi_izi(s)   # Faz 0 P0-07 (20.11): durağan kota aşımı gün başına bir denetim izi
        return sonuc


def gece_meteo(_plant=None):
    """v2.268 (Dalga 0) — açık NWP koşularını (ECMWF IFS + ICON-EU) indirip TÜM santrallerin noktalarını
    meteo_arsiv'e yazar; günde bir kez (gece_piyasa kalıbı). sabah_tahmin arşivden okur — API'ye çıkmaz."""
    from pvquant.config import get_settings as _gs
    if _gs().meteo_kaynak != "acik":
        return {"durum": "atlandi", "neden": "meteo kaynağı açık NWP değil"}   # Faz 9 P9: boş «ok» yok (canlı 63/63 boş ok idi)
    import datetime as _dt
    bugun = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")
    if getattr(gece_meteo, "_son", None) == bugun:
        return {"durum": "atlandi", "neden": "bugün zaten çekildi", "gun": bugun}
    from pvquant.io import acik_nwp
    noktalar = [(float(p["lat"]), float(p["lon"])) for p in _tum_santraller()]
    if not noktalar:
        return {"durum": "atlandi", "neden": "etkin santral yok"}
    rapor = acik_nwp.kosu_cek_ve_arsivle(noktalar, gefs=True)   # v2.273: üyeler de
    print("gece_meteo:", rapor)
    gece_meteo._son = bugun
    # 10.12.2026: eksik kaynak jobs_log'a düşsün (ICON v1 geçişi 7 gün fark edilmedi: iş «ok», ICON sessizce yoktu)
    # Faz 9 P9 (13.12): metin yerine sonuç sözlüğü — `icon_eksik` ve `hata` alanları sorgulanabilir (sonuc_json)
    return {"durum": "ok", "kosu": rapor.get("kosu"), "satir": rapor.get("satir"), "modeller": rapor.get("modeller"),
            "icon": rapor.get("icon") or None, "icon_eksik": not rapor.get("icon"), "hata": list(rapor.get("hata") or [])}


def gun_ici_tahmin(plant):
    """v2.276 (Dalga 5) — gün içi güncelleme: ICON-EU taze koşusu (ECMWF omurgası arşivden) → tüm santraller için yeni koşu.
    GİP revizyonu (kapanış+30 dk) için. 09:30 UTC (12:30 TSİ) koşusu 15:30 kesiminden ÖNCE bittiği için ertesi günün KGÜP kaynağıdır
    (kgup_service.kaynak_kosu_df: kesim öncesi son koşu); 15:30 UTC koşusu ise gün içi revizyon içindir."""
    from pvquant.config import get_settings as _gs
    if _gs().meteo_kaynak != "acik" or not _gs().gun_ici_guncelleme:
        return {"durum": "atlandi", "neden": "gün içi güncelleme kapalı ya da meteo kaynağı açık NWP değil"}   # Faz 9 P9
    import datetime as _dt

    from pvquant.io import acik_nwp
    damga = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H")
    tazeleme = None
    if getattr(gun_ici_tahmin, "_son", None) != damga:   # ICON tazeleme saatte bir, santral döngüsünde tek sefer
        noktalar = [(float(p["lat"]), float(p["lon"])) for p in _tum_santraller()]
        rp = acik_nwp.gun_ici_tazele(noktalar)
        print(("gun_ici_tazele:" if rp.get("durum") == "ok" else "gun_ici_tazele UYARI (arşiv tazelenmedi):"), rp)   # 10.12: boş tazeleme «başarı» değil
        gun_ici_tahmin._son = damga
        tazeleme = rp.get("durum")
    kosu_id = forecast_service.uret_ve_kaydet(plant["tenant_id"], plant, etiket="gun_ici")
    # Faz 9 P9: koşu kaydı kanıtı; tazeleme yalnız bu santralde yapıldıysa dolu (saatte bir)
    return {"durum": "ok" if kosu_id else "atlandi", "kosu_id": str(kosu_id) if kosu_id else None, "etiket": "gun_ici", "icon_tazeleme": tazeleme}


def gece_epias_uretim(plant):
    """v2.278 — SCADA yüklenmeyen lisanslı santralda EPİAŞ gerçek zamanlı üretimi gerçekleşen olarak yazar (kimlik/eşleme yoksa atlar)."""
    from pvquant.services import epias_uretim_service
    r = epias_uretim_service.yukle(plant["tenant_id"], plant, gun=7)
    if r.get("durum") != "atlandi":
        print("gece_epias_uretim:", plant.get("name"), r)
    return r   # 08.11 inceleme (faz 3): sonuç jobs_log.detail'e düşer → Veri kaynakları kartı «çekiş hatası» ile «yeni kayıt yok»u ayırır


def gun_oncesi_ptf(_plant=None):
    """29.10 (v2.505): GÖP sonuçlandıktan sonra (11:35 UTC = 14:35 TSİ) bugün+yarın PTF (kaynak epias_gop); kimlik yoksa atlar."""
    from pvquant.services import piyasa_service
    r = piyasa_service.gun_oncesi_ptf()
    return f"{r.get('durum')}; yazılan {r.get('yazilan', 0)}" + (f"; yarın {r['yarin_saat']} saat" if r.get("yarin_saat") is not None else "")


def gece_kur(_plant=None):
    """v2.520 (P5a): TCMB gösterge döviz alış kuru (13:05 UTC = 16:05 TSİ; bülten iş günü 15:30'da) + son 10 günün eksik iş günleri.
    Hafta sonu/tatilde yeni bülten yoktur (today.xml son iş gününü döner) — hata değil. Cetvel I YEKDEM fiyatı bu kurla TL'ye çevrilir."""
    from pvquant.services import kur_service
    return kur_service.gunluk()


def gece_piyasa(_plant=None):
    """v2.258 — EPİAŞ fiyatları (tenant'sız, günde bir kez yeter; _logla santral döngüsünden çağırır,
    ikinci santralde tekrar çekmemek için 'bugün çekildi' bayrağı)."""
    import datetime as _dt

    from pvquant.services import piyasa_service
    bugun = _dt.date.today().isoformat()
    if getattr(gece_piyasa, "_son", None) == bugun:
        return {"durum": "atlandi", "neden": "bugün zaten çekildi", "gun": bugun}   # Faz 9 P9
    r = piyasa_service.gece_piyasa(gun=3)
    gece_piyasa._son = bugun
    return {**r, "durum": "atlandi" if r.get("durum") in ATLANDI_DURUMLARI else "ok", "piyasa_durum": r.get("durum")}   # {durum, yazilan}


def gece_bagimsiz_dogrulama(plant, gun: int = 30):
    """v2.574 (Faz 1 F1-C): bağımsız doğrulama — son 30 tam yerel gün, «program» ve «gün öncesi» kuralları; sonuç yalnız-ekleme
    tablosuna. Mevcut gece karnesi (gece_skill/skill_daily) DOKUNULMAZ; iki ölçüm yan yana. Yetersiz veri → atlanır (uydurulmaz)."""
    from pvquant.services import bagimsiz_dogrulama_service as bd
    out = []
    for kural in ("program", "gun_oncesi"):
        s = bd.hesapla(plant["tenant_id"], plant, gun=gun, kural=kural)
        n = s["metrik"]["n_saat"]
        if n < bd.ASGARI_SAAT:
            out.append(f"{kural}: yetersiz veri ({n} saat), atlandı"); continue
        bd.kaydet(plant["tenant_id"], s, plant["id"])
        out.append(f"{kural}: n={n} wmape={s['metrik']['wmape']}")
    return "; ".join(out)


def gece_finansal_etki(plant):
    """v2.583 (Faz 2 F2-E): Finansal Etki Merkezi — dün (gün) ve ay başından bugüne (ay) için birleşik özet; sonuç yalnız-ekleme tablosuna
    (finansal_etki_sonuc). Senaryo hesabı yazılmaz; ölçümü olmayan dönem atlanır (uydurulmaz). Uzlaştırma, tarife ve mutabakat servisleri DOKUNULMAZ."""
    from zoneinfo import ZoneInfo

    from pvquant.ext.platform import finans as fn
    from pvquant.services import finansal_etki_service as fe
    tz = plant.get("tz") or PIYASA_TZ
    bugun = dt.datetime.now(ZoneInfo(tz)).date()
    out = []
    for kod in ((bugun - dt.timedelta(days=1)).isoformat(), fn.donem_kodu(bugun, "ay")):
        gc: dict = {}   # F3 (02.12.2026): hesabın girdi paketi (yeniden üretim için kayıtla birlikte saklanır)
        o = fe.ozet(plant["tenant_id"], plant, kod, bugun=bugun, girdi_cikisi=gc)
        if not o["uretim"]["gerceklesen"]["saat"]:
            out.append(f"{kod}: ölçüm yok, atlandı"); continue
        ayni = fe.ayni_girdili_kayit(plant["tenant_id"], plant, o)   # v2.601 (F4-G): aynı girdi → aynı sonuç; yeni satır yazılmaz
        if ayni:
            out.append(f"{kod}: girdi değişmedi, kayıt {ayni[:8]} geçerli"); continue
        fe.kaydet(plant["tenant_id"], o, plant["id"], girdi=gc.get("g"))
        out.append(f"{kod}: toplam={o['toplam']['tutar_tl']} ({o['toplam']['nitelik']}; {o['meta']['hesap_durumu']})")
    return "; ".join(out)


def _portfoy_isi(tid: str, pf: dict, bugun) -> list[str]:
    """Faz 3 tur 2 P1/P3 (ZR-10, F-05, Y-13): BİR portföyün gece hesabı. İstisna yukarı fırlatılır (gece_portfoy portföy başına jobs_log satırını `error` yazar)."""
    from pvquant.ext.platform import finans as fn
    from pvquant.services import portfoy_dsg_service as sd
    from pvquant.services import portfoy_finans_service as pfs
    from pvquant.services import portfoy_revizyon_service as rv
    from pvquant.services import portfoy_sapma_service as sp
    from pvquant.services import portfoy_tahmin_service as pt
    from pvquant.services import portfoy_varlik_service as pv
    pid = pf["id"]; parca = []
    k = pt.kapsama(tid, pid, gun=pt.KAPSAMA_GUN, bugun=bugun)
    if k.get("durum") == "ok" and k["metrik"]["n_saat"]:
        pt.kapsama_kaydet(tid, pid, k); parca.append(f"kapsama {k['metrik']['durum']} picp={k['metrik']['picp80']}")
    else:
        parca.append("kapsama: veri yok, atlandı")
    try:   # P4 (T-02): program kuralının kendi sınavı (etiket sınanan banda ait)
        kp = pt.kapsama(tid, pid, gun=pt.KAPSAMA_GUN, bugun=bugun, kural="program")
        if kp.get("durum") == "ok" and kp["metrik"]["n_saat"]:
            pt.kapsama_kaydet(tid, pid, kp); parca.append(f"kapsama(program) {kp['metrik']['durum']}")
    except TypeError:   # eski imza (kural parametresi yok) — P4 öncesi
        pass
    donemler = [(bugun - dt.timedelta(days=1)).isoformat(), fn.donem_kodu(bugun, "ay")]
    # 14.12 P-A (portföy soğuk açılış): önceki ayın KAPANIŞ kaydı henüz yoksa (hesap durumu eksik) o ay için de her gece `finans` (ARA) kaydı yazılır —
    # Genel bakış kapanış yerine TAZE ara kaydı okur (kesin değil, etiketli); formül/eşik aynı (`pfs.donem(kapanis_oku=False)`). Kapanış oluşunca durur.
    onceki = fn.donem_kodu((bugun.replace(day=1) - dt.timedelta(days=1)), "ay")
    kapanis_var = pv.son_sonuc(tid, pid, "kapanis", onceki, azami_yas_saat=None) is not None
    donemler.append(onceki)   # sapma (ara) kaydı her gece; finans (ara) yalnız kapanış yokken (aşağıda)
    hesaplar: dict[str, tuple[dict, dict | None]] = {}
    for kod in donemler:
        o = sp.donem(tid, pid, kod, bugun=bugun, kayit_oku=False)   # P-A: gece işi daima hesaplar (ara kaydı okumaz)
        if o.get("durum") == "ok" and o["ozet"]["gerceklesen"]["saat"]:
            pv.sonuc_kaydet(tid, pid, "sapma", {"kod": kod, "bas": o["donem"]["bas"], "bit": o["donem"]["bit"]}, o, {**o["meta"], "kapsama": o["kapsama"]})
            parca.append(f"sapma {kod}: {o['ozet']['program_sapma']['mwh']} MWh")
        else:
            parca.append(f"sapma {kod}: ölçüm yok, atlandı")
        if kod == onceki and kapanis_var:   # P-A: kapanış varsa önceki ayın finansı kapanıştan servis edilir — yeniden hesaplanmaz
            continue
        d = None
        if pf["tur"] == "dsg":   # v2.601 (F4-G): DSG dönemi BİR kez hesaplanır; finans satırı aynı sonucu kullanır
            d = sd.donem(tid, pid, kod, bugun=bugun)
            if d.get("durum") == "ok" and d["dsg"].get("n_saat"):
                pv.sonuc_kaydet(tid, pid, "dsg", {"kod": kod, "bas": d["donem"]["bas"], "bit": d["donem"]["bit"]}, d, d["meta"])
                parca.append(f"dsg {kod}: {d['perspektifler']['ozet']['etiket']}")
            else:
                parca.append(f"dsg {kod}: {d.get('durum') or 'veri yok'}, atlandı")
        f = pfs.donem(tid, pid, kod, bugun=bugun, dsg_sonuc=d, kapanis_oku=False)
        hesaplar[kod] = (f, d)   # P-A: kapanış denemesi aynı hesabı yeniden yapmaz
        if f.get("durum") == "ok" and f["toplam"]["tutar_tl"] is not None:
            pv.sonuc_kaydet(tid, pid, "finans", {"kod": kod, "bas": f["donem"]["bas"], "bit": f["donem"]["bit"]}, f, f["meta"])
            parca.append(f"finans {kod}: {f['toplam']['tutar_tl']} TL ({f['toplam']['nitelik']}; {f['meta']['hesap_durumu']})")
        else:
            parca.append(f"finans {kod}: hesaplanamadı, atlandı")
    # P1 (F-05, E-07): önceki ayın KAPANIŞ kaydı — FEM gece kaydı bitince (hesap durumu tam/kismi), bir kez (revizyon ayrı yol).
    # 08.12.2026 (T3): «yalnız ayın ilk 3 günü» kısıtı KALDIRILDI — ilk 3 gün kaçırılırsa (iş hatası, portföy ayın 4'ünde kuruldu, dağıtım) kapanmış ay
    # için kayıt HİÇ oluşmuyor ve Genel bakış o ayın FEM'ini her soğuk açılışta anında hesaplıyordu (yerel ölçüm 5–12 s). Kayıt yoksa her gece denenir;
    # varsa dokunulmaz (idempotent). Hesap yolu, eşikler ve sonuç aynı (`pfs.donem(kapanis_oku=False)`).
    if True:
        if not kapanis_var:
            if onceki in hesaplar:   # P-A: döngüde hesaplandı (ara kaydı yazıldı) — aynı sonuç kapanış adayı
                fk, d_on = hesaplar[onceki]
            else:
                d_on = sd.donem(tid, pid, onceki, bugun=bugun) if pf["tur"] == "dsg" else None
                fk = pfs.donem(tid, pid, onceki, bugun=bugun, dsg_sonuc=d_on, kapanis_oku=False)
            from pvquant.ext.turkiye import on_hesap as _oh
            if fk.get("durum") == "ok" and _oh.kesin_engeli(fk):   # K-1 (M4b): 2027 saati içeren ayın sonucu ön hesaptır — kapanış (kesin kayıt) yazılmaz; ara kayıt etiketiyle servis edilir
                parca.append(f"kapanis {onceki}: yazılmadı ({_oh.ETIKET})")
            elif fk.get("durum") == "ok" and fk["toplam"]["tutar_tl"] is not None and fk["meta"].get("hesap_durumu") in ("tam", "kismi"):
                pv.sonuc_kaydet(tid, pid, "kapanis", {"kod": onceki, "bas": fk["donem"]["bas"], "bit": fk["donem"]["bit"]}, fk, {**fk["meta"], "kapanis": True})
                parca.append(f"kapanis {onceki}: {fk['toplam']['tutar_tl']} TL ({fk['meta']['hesap_durumu']})")
            else:
                parca.append(f"kapanis {onceki}: hazır değil ({(fk.get('meta') or {}).get('hesap_durumu') or fk.get('durum')}), atlandı")
    t = pt.saatlik(tid, pid, kural="son", bugun=bugun)
    if t.get("durum") == "ok" and t["pencere"]["n_saat"]:
        pv.sonuc_kaydet(tid, pid, "tahmin", {"kod": bugun.isoformat(), "bas": bugun.isoformat(), "bit": (bugun + dt.timedelta(days=2)).isoformat()}, t,
                        {"uyelik_anlik": pv.uyelik_anlik(tid, pid, bugun), "kural": t["kural"], "belirsizlik": t["belirsizlik"]["durum"], "yontem": t["yontem"]})
        parca.append(f"tahmin {t['pencere']['n_saat']} sa ({t['belirsizlik']['durum']})")
    else:
        parca.append("tahmin: koşu yok, atlandı")
    # P3 (Y-13, ZR-16): karar anında gösterilen revizyon önerileri ve ileri risk arşivlenir (yalnız ekleme)
    try:
        hz = rv.hazirla(tid, pid, "yarin", None)
        if hz.get("durum") == "ok":
            on = rv.oneriler_hazirdan(hz, None)
            pv.sonuc_kaydet(tid, pid, "revizyon", {"kod": on.get("gun") or bugun.isoformat(), "bas": on.get("gun") or bugun.isoformat(), "bit": on.get("gun") or bugun.isoformat()},
                            on, {"uyelik_anlik": pv.uyelik_anlik(tid, pid, bugun), "hedef": "yarin"})
            parca.append(f"revizyon {len(on.get('oneriler') or [])} öneri")
            if hz.get("risk"):
                pv.sonuc_kaydet(tid, pid, "risk", {"kod": on.get("gun") or bugun.isoformat(), "bas": on.get("gun") or bugun.isoformat(), "bit": on.get("gun") or bugun.isoformat()},
                                hz["risk"], {"uyelik_anlik": pv.uyelik_anlik(tid, pid, bugun), "kural": hz.get("kural")})
    except Exception as e:   # noqa: BLE001 — arşiv kaydı hesabı düşürmez; günlüğe
        parca.append(f"revizyon arşivi: {type(e).__name__}")
    return parca


def gece_portfoy(bugun=None):
    """v2.593 (Faz 3 F3-F) → Faz 3 tur 2 P1/P3: portföy gece hesabı — KÜRESEL iş (kiracı × bugün geçerli portföy). Portföy başına ayrı `jobs_log` satırı
    (job `gece_portfoy_portfoy`, plant_id NULL, detail portföy kimliği); bir portföyün istisnası o satırı `error` yapar ve iş sonunda RuntimeError ile
    toplam satırı da `error` olur (hizmet uyarısı tetiklenir; ZR-10). Veri olmayan dönem atlanır (uydurulmaz). Santral tahmini, uzlaştırma ve FEM DOKUNULMAZ."""
    from zoneinfo import ZoneInfo

    from pvquant.services import portfoy_varlik_service as pv
    bugun = bugun or dt.datetime.now(ZoneInfo(PIYASA_TZ)).date()
    with sistem_baglami() as s:
        kiracilar = [str(r[0]) for r in s.execute(text("SELECT id FROM tenants WHERE status = 'active'"))]
    out = []; hatali = []
    for tid in kiracilar:
        try:
            portfoyler = pv.portfoyler(tid, tarih=bugun)
        except Exception as e:   # noqa: BLE001 — bir kiracının listesi okunamazsa diğerleri sürer
            out.append(f"{tid[:8]}: liste hatası {type(e).__name__}"); hatali.append(f"{tid[:8]} liste"); continue
        for pf in portfoyler:
            bas = dt.datetime.now(dt.timezone.utc); durum = "ok"
            try:
                parca = _portfoy_isi(tid, pf, bugun)
                det = f"{pf['ad']} ({str(pf['id'])[:8]}): " + "; ".join(parca)
                if all(("atlandı" in p or "atlandi" in p) for p in parca):
                    durum = "atlandi"
            except Exception as e:   # noqa: BLE001 — bir portföyün hatası diğerlerini düşürmez; satırı error, günlüğe tam iz
                traceback.print_exc()
                durum = "error"; det = f"{pf['ad']} ({str(pf['id'])[:8]}): HATA {type(e).__name__}: {e}"; hatali.append(pf["ad"])
            with sistem_baglami() as s:
                s.execute(text("INSERT INTO jobs_log(job, tenant_id, plant_id, started, finished, status, detail, sonuc_json) "
                               "VALUES('gece_portfoy_portfoy', CAST(:t AS uuid), NULL, :b, now(), :s, :d, CAST(:sj AS jsonb))"),
                          {"t": tid, "b": bas, "s": durum, "d": det[:500], "sj": _json.dumps({"portfoy_id": str(pf["id"]), "ad": pf["ad"], "durum": durum})})
            out.append(det)
    if hatali:
        raise RuntimeError(f"{len(hatali)} portföy hatalı: {', '.join(hatali[:5])} | " + " | ".join(out)[:400])
    return " | ".join(out) if out else "portföy yok"


def gece_hijyen(plant, pencere_gun: int = 10):
    """v2.254 — gece skill'den ÖNCE: son 10 günün kırpma/kısıntı bayrakları yeniden değerlendirilir
    (kısıntı flag='kisinti' → karne ve kalibrasyon dışı; kırpma yalnız kalibrasyon dışı)."""
    from pvquant.services import hijyen_service
    r = hijyen_service.gece_hijyen(plant["tenant_id"], plant, gun=pencere_gun)
    return {"durum": "ok", "pencere_gun": pencere_gun, **r}   # Faz 9 P9: {saat, kirpma, kisinti, geri_alinan}


def gece_konformal(plant, pencere_gun: int = 60):
    """v2.252 — gece skill'den sonra: son 60 günün HAM bandı + gerçekleşenden q̂ (CQR) öğren,
    konformal_ayar'a yaz; sabah tahmini bu ayarla servis bandını düzeltir. Yalnız Mod C
    (kantil üreten) santraller; yetersiz veri → eski ayar kalır, log 'yetersiz'."""
    from pvquant.services import konformal_service
    ayar = konformal_service.q_hat_hesapla(plant["tenant_id"], plant, gun=pencere_gun)
    if ayar is None:
        # v2.359: bu HATA değil — taze santralda bant/gerçekleşen geçmişi yoktur
        # (24 Eyl canlı: yeni santralin ilk gecesi kart kırmızı düştü). Docstring
        # zaten "yetersiz veri → eski ayar kalır" diyordu; kod artık uyuyor.
        return "yetersiz gündüz/bant verisi — ayar değişmedi (taze santralda beklenen)"
    return {"durum": "ok", "pencere_gun": pencere_gun, "ayar": ayar}   # Faz 9 P9: yazılan q̂ kanıtı


def gunluk_toplam(df, tz, gun):
    """v2.205 — saatlik kosu cercevesinden TEK yerel gunun kWh toplamlari.
    Saf fonksiyon (DB'siz, birim-testli). Kurallar:
    - <20 saat kapsama -> None (kismi gunle beklenti YAZILMAZ, uydurma yok)
    - p50_kwh her zaman; p10/p90_kwh ANCAK gunun tum saatlerinde doluysa
      (kismi bant toplami yaniltir — tire ilkesinin toplam hali)
    df: ts_utc indexli p50_kw/p10_kw/p90_kw cercevesi (saatlik kW ~ kWh)."""
    d0 = pd.Timestamp(gun).tz_localize(tz)
    d1 = d0 + pd.Timedelta(days=1)
    ix = pd.DatetimeIndex(df.index)
    if ix.tz is None:          # v2.264: boş/naive okuma (parse_dates boş sonuçta naive döner) → UTC varsay, patlama
        ix = ix.tz_localize("UTC")
    ix = ix.tz_convert(tz)
    win = df[(ix >= d0) & (ix < d1)]
    if len(win) < 20:
        return None
    out = {"p50_kwh": float(win["p50_kw"].sum()), "saat_sayisi": int(len(win))}
    for k in ("p10", "p90"):
        col = win[f"{k}_kw"]
        out[f"{k}_kwh"] = float(col.sum()) if col.notna().all() else None
    return out


def gunluk_beklenti(plant, geriye_gun: int = 120):
    """v2.205 — GUNLUK BEKLENTI ARSIVI: her kapanmis yerel gun icin, GUN
    BASLAMADAN verilmis en taze kosunun toplamlari forecast_daily'ye yazilir.
    ON CONFLICT DO NOTHING: 'gecmis sonuc degistirilmez; yenisi eklenir' —
    bir kez yazilan beklenti sabittir (kiyasin hakemi oynak olamaz)."""
    tid, pid = plant["tenant_id"], plant["id"]
    tz = plant.get("tz") or "UTC"
    bugun = pd.Timestamp.now(tz).date()   # santral yerel bugunu
    yazilan = 0   # Faz 9 P9
    with tenant_baglami(tid) as s:
        var = {r.gun for r in s.execute(text(
            "SELECT gun FROM forecast_daily WHERE plant_id=:p "
            "AND gun >= :g0"), {"p": pid,
            "g0": bugun - dt.timedelta(days=geriye_gun)})}
        for i in range(1, geriye_gun + 1):
            gun = bugun - dt.timedelta(days=i)
            if gun in var:
                continue
            d0_utc = pd.Timestamp(gun).tz_localize(tz).tz_convert("UTC")
            run = s.execute(text(
                "SELECT id FROM forecast_runs WHERE plant_id=:p "
                "AND run_at < :d0 "
                "AND EXISTS (SELECT 1 FROM forecast_values v"
                "  WHERE v.run_id = forecast_runs.id) "
                f"AND {_yayin_sql('forecast_runs')} "   # v2.597: geriye bakışlı koşu günlük beklentiye girmez
                "ORDER BY run_at DESC LIMIT 1"),
                {"p": pid, "d0": d0_utc}).first()
            if not run:
                continue
            df = pd.read_sql(text(
                "SELECT ts_utc,p50_kw,p10_kw,p90_kw FROM forecast_values "
                "WHERE run_id=:r AND ts_utc >= :a AND ts_utc < :b "
                "ORDER BY ts_utc"), s.connection(),
                params={"r": run.id, "a": d0_utc,
                        "b": d0_utc + pd.Timedelta(days=1)},
                index_col="ts_utc", parse_dates=["ts_utc"])
            t = gunluk_toplam(df, tz, gun)
            if t is None:
                continue
            s.execute(text(
                "INSERT INTO forecast_daily(tenant_id,plant_id,gun,"
                " p50_kwh,p10_kwh,p90_kwh,run_id,saat_sayisi)"
                " VALUES(:t,:p,:g,:p50,:p10,:p90,:r,:n)"
                " ON CONFLICT (plant_id,gun) DO NOTHING"),
                {"t": tid, "p": pid, "g": gun, "p50": t["p50_kwh"],
                 "p10": t["p10_kwh"], "p90": t["p90_kwh"],
                 "r": run.id, "n": t["saat_sayisi"]})
            yazilan += 1
    # Faz 9 P9: arşiv güncelse yazılan 0 olabilir — mevcut satır varsa iş «ok» (koşu yoksa 'atlandi')
    return {"durum": "ok" if (yazilan or var) else "atlandi", "yazilan": yazilan, "mevcut": len(var), "geriye_gun": geriye_gun}


def error_matrix_hesapla(d24, gun_sayisi=30, saatler=range(6, 20)):
    """v2.185 (K-F): saat×gün gün-öncesi |hata| matrisi [MW] — B5 fotoğrafının
    kardeş alanı. d24: dedup'lu 0-24 eşleşmeleri (kolonlar: gun, saat, p50_kw,
    power_kw). Son gun_sayisi takvim günü × saatler; eşleşmesiz hücre None
    (uydurma 0 yok). Saf fonksiyon — DB'siz birim-testli."""
    if d24 is None or len(d24) == 0:
        return None
    gunler = sorted(pd.unique(d24["gun"]))[-gun_sayisi:]
    h = d24[d24["gun"].isin(gunler)].copy()
    h["mae"] = (h["p50_kw"] - h["power_kw"]).abs() / 1000.0
    piv = h.pivot_table(index="saat", columns="gun", values="mae", aggfunc="mean")
    mtx = [[(round(float(piv.loc[s, g]), 2)
             if s in piv.index and g in piv.columns and pd.notna(piv.loc[s, g])
             else None) for g in gunler] for s in saatler]
    if not any(v is not None for r in mtx for v in r):
        return None
    return {"days": [str(g) for g in gunler],
            "hours": list(saatler), "mae_mw": mtx}


def karne_kapsama_hesapla(gecerli_ts, tz, bugun=None, gun=30,
                          bas=None, son=None):
    """C-3b (v2.152, s08 kuralı 2): son `gun` takvim günü (dünle biter,
    v2.140 çapa kuralı) için gün içi kapsama yüzdesi. Gün içi = yerel
    [bas, son] saat aralığı (varsayılan config: 06–19, B5 mae penceresiyle
    aynı 14 saat — mevsimsel gündoğumu oynaklığı yerine sabit, belirlenimci
    payda). Saf fonksiyon: DB'siz test edilir (üreticiden beslenen fikstür).
    → {'YYYY-AA-GG': yüzde_int}; verisiz gün 0 (yokluk gizlenmez)."""
    from pvquant.config import get_settings
    ayar = get_settings()
    bas = ayar.karne_gunduz_bas if bas is None else bas
    son = ayar.karne_gunduz_son if son is None else son
    payda = son - bas + 1
    bugun = bugun or dt.datetime.now(dt.timezone.utc).date()
    ts = pd.DatetimeIndex(gecerli_ts)
    if ts.tz is None:
        ts = ts.tz_localize("UTC")
    yerel = ts.tz_convert(tz)
    yerel = yerel[(yerel.hour >= bas) & (yerel.hour <= son)]
    sayim = pd.Series(1, index=yerel).groupby(
        [yerel.date, yerel.hour]).first().groupby(level=0).sum()
    out = {}
    for g in range(gun, 0, -1):
        t = bugun - dt.timedelta(days=g)
        n = int(sayim.get(t, 0))
        out[str(t)] = int(round(min(n, payda) / payda * 100))
    return out


def rapor_alanlari(plant, pencere_gun: int = 120):
    """v2.103 (E.3-a, B1+B5 — karar 9 Agu): rapor fotograflari report_stats'a.
    Tek uretici worker; servis yalniz OKUR (v2.96 ilkesi). Pencere 120 gun =
    skill_gecmisi(gun=120) ile AYNI (uc yuzey ayni sayiyi soyler).
    B1 uninterrupted_days: DUNDEN geriye ilk olculmemis gune kadar (v2.142)
    kesintisiz gun sayisi (servis karneden TURETMEZ — B1 karari, 8 Agu).
    B5 error_dist: s08 sozlugu — prof_mw[15] (yerel 05-19 medyan gercek MW),
    mae24/mae72[14] (yerel 06-19 saatlik MAE MW), mu/sd/ndays (F-A MWh/gun,
    >=8 gunduz saati eslesen gunler; %60 kapsama esiginin vekili)."""
    import json as _json
    tid, pid = plant["tenant_id"], plant["id"]
    # --- B1 ---
    with tenant_baglami(tid) as s:
        gunler = [r.date for r in s.execute(text(
            "SELECT DISTINCT date FROM skill_daily WHERE plant_id=:p "
            "AND horizon_bucket='0-24' ORDER BY date DESC LIMIT 400"),
            {"p": pid})]
    # v2.142: capa DUN'dur, son-veri-gunu degil. Eski hali gunler[0]'a
    # (skill_daily'deki son gune) capa atiyordu; SCADA kesilince sayac orada
    # DONUYORDU (canli D18 avi: kuyruk t=0 iken kart 46 diyordu). Sartname:
    # "bugunden geriye ilk olculmemis gune kadar" — dun olculmemisse 0.
    kesintisiz = 0
    beklenen = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
    for g in gunler:
        if g != beklenen:
            break
        kesintisiz += 1
        beklenen = beklenen - dt.timedelta(days=1)
    # --- C-3b (v2.152): karne_kapsama — gün içi geçerli saat oranı, son 30
    # takvim günü. Kaynak scada_hourly flag='valid' TEK BAŞINA (tahmin
    # eşleşmesinden bağımsız: kapsama SCADA'nın malı, forecast'ın değil).
    with tenant_baglami(tid) as s:
        _kts = pd.read_sql(text(
            "SELECT ts_utc FROM scada_hourly WHERE plant_id=:p "
            f"AND {_ks.sql_kosulu('karne')} AND ts_utc >= now()-INTERVAL '31 days'"),
            s.connection(), params={"p": pid}, parse_dates=["ts_utc"]).ts_utc
    kapsama = karne_kapsama_hesapla(_kts, plant["tz"])
    # --- B5 ---
    with tenant_baglami(tid) as s:
        df = pd.read_sql(text(
            "SELECT f.ts_utc, f.p50_kw, r.run_at, sc.power_kw, "
            " r.model, r.meteo_source, COALESCE(r.etiket, r.meteo_ozet_json->>'etiket') AS etiket "
            "FROM forecast_values f "
            "JOIN forecast_runs r ON r.id=f.run_id "
            "JOIN scada_hourly sc ON sc.plant_id=f.plant_id "
            f" AND sc.ts_utc=f.ts_utc AND {_ks.sql_kosulu('karne', 'sc')} "
            "WHERE f.plant_id=:p AND f.ts_utc >= now()-(:g * INTERVAL '1 day')"),
            s.connection(), params={"p": pid, "g": pencere_gun},
            parse_dates=["ts_utc", "run_at"])
    foto = None
    if not df.empty:
        df["ts_utc"] = pd.to_datetime(df.ts_utc, utc=True)
        df["run_at"] = pd.to_datetime(df.run_at, utc=True)
        from pvquant.services import (
            karne_kurali as _kk,  # v2.568: karneyle aynı seçim (önceden en kısa ufuk tutuluyordu — iyimser)
        )
        df = _kk.ana_kovalar(_kk.karne_secimi(df))
        if df.empty:
            df = pd.DataFrame(columns=["ts_utc", "p50_kw", "run_at", "power_kw", "ufuk_s", "kova"])
        yerel = pd.to_datetime(df.ts_utc, utc=True).dt.tz_convert(plant["tz"])
        df["saat"], df["gun"] = yerel.dt.hour, yerel.dt.date
        d24 = df[(df.kova == "0-24")]
        d24g = d24[_kk.gunduz_maskesi(d24.power_kw, _guc_dc(plant))]
        if len(d24g) > 0:
            med = d24g.groupby("saat").power_kw.median()
            prof = [round(float(med.get(h, 0.0)) / 1000, 1) for h in range(5, 20)]
            m24 = df[df.kova == "0-24"].groupby("saat").apply(
                lambda g: float(abs(g.p50_kw - g.power_kw).mean()), include_groups=False)
            m72 = df[df.kova == "24-72"].groupby("saat").apply(
                lambda g: float(abs(g.p50_kw - g.power_kw).mean()), include_groups=False)
            mae24 = [round(float(m24.get(h, 0.0)) / 1000, 2) for h in range(6, 20)]
            mae72 = [round(float(m72.get(h, 0.0)) / 1000, 2) for h in range(6, 20)]
            sapma = d24g.groupby("gun").filter(lambda g: len(g) >= 8)
            gs = sapma.groupby("gun").apply(
                lambda g: float((g.p50_kw - g.power_kw).sum()) / 1000,
                include_groups=False)
            if len(gs) >= 2:
                foto = {"prof_mw": prof, "mae24": mae24, "mae72": mae72,
                        "mu": round(float(gs.mean()), 1),
                        "sd": round(float(gs.std(ddof=1)), 1),
                        "ndays": int(len(gs))}
                # v2.185 (K-F): matris fotoğrafın kardeş alanı — d24'ün
                # kendisinden (aynı dedup, aynı valid-join); yoksa alan yok,
                # rapor koşullu davranır (Şekil 8.3 basılmaz).
                _mtx = error_matrix_hesapla(d24)
                if _mtx:
                    foto["error_matrix"] = _mtx
    with tenant_baglami(tid) as s:
        for k, v in [("uninterrupted_days", {"value": int(kesintisiz)}),
                     ("error_dist", foto),
                     ("karne_kapsama", {"days": kapsama})]:
            if v is None:
                continue
            s.execute(text(
                "INSERT INTO report_stats(tenant_id,plant_id,key,value_json,"
                " updated_at) VALUES(:t,:p,:k,CAST(:v AS jsonb),now()) "
                "ON CONFLICT (plant_id,key) DO UPDATE SET "
                " value_json=EXCLUDED.value_json, updated_at=now()"),
                {"t": tid, "p": pid, "k": k, "v": _json.dumps(v)})
    # Faz 9 P9: yazılan alan kanıtı
    return {"durum": "ok", "alanlar": ["uninterrupted_days", "karne_kapsama"] + (["error_dist"] if foto is not None else []),
            "kesintisiz_gun": int(kesintisiz), "error_dist": foto is not None}


def rapor_gonderimi(plant):
    """v2.525 (raporlama): zamanlanmış dönem raporu — her gün bakar; aktif, günü gelmiş ve bu ay için henüz gönderilmemiş santrala önceki ayın raporunu e-postalar."""
    import json as _j

    from pvquant.services import aylik_rapor_service
    pj = plant.get("params_json") or {}
    pj = _j.loads(pj) if isinstance(pj, str) else pj
    bugun = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
    if not aylik_rapor_service.gonderilmeli_mi(pj, bugun):
        return "atlandı (aktif değil, günü gelmedi ya da gönderildi)"
    # Rapor Faz 0 (c): `bugun` yalnız hangi ayın raporlanacağını seçer; `canli=True` → finansal özet panelle aynı hesap anından (gece kaydı)
    r = aylik_rapor_service.gonder(plant["tenant_id"], {**plant, "params_json": pj}, None, bugun, canli=True)
    return f"{r['donem']}: {r['durum']} ({r['alici']} alıcı)"


def aylik_kalibrasyon(plant):
    # v2.380 (bulgu 31): bayat veriyle cron kalibrasyonu koşmaz — mevcut ayar
    # korunur, sebep günlüğe. Elle (panel) kalibrasyon bu eşiğe takılmaz.
    from pvquant.services import ingest_service
    oz = ingest_service.veri_ozeti(plant["tenant_id"], plant["id"])
    bayat, neden = calib_service.kalibrasyon_bayat_mi(oz.get("son_ts"))
    if bayat:
        print(f"aylik_kalibrasyon atlandı: {plant.get('name')} — {neden}; mevcut ayar korunur")
        # 26.11: None dönüş jobs_log'a boş 'ok' yazıyordu (01.11: Golden/Edikli iki boş ok) → yapılı 'atlandi' + neden (G1 sınıflaması)
        return {"durum": "atlandi", "mesaj": f"kalibrasyon atlandı: {neden}; mevcut ayar korunur", "mode": None, "neden": neden,
                "hibrit_hata": None, "hibrit_gecti": False}
    r = calib_service.tercihli_kalibre_et(plant["tenant_id"], plant, hibrit=True)   # M6 (16.12): kayıtlı müşteri tercihi varsa onunla
    if not isinstance(r, dict):
        return None
    # 26.11: yapılı sonuç → jobs_log.sonuc_json (Sistem sağlığı / veri yolu regex yerine bunu okur); hibrit altyapı hatası
    # (gate.hata) metinde ve JSON'da AÇIKÇA görünür — Mod B'ye düşüş sessiz kalmaz. İş durumu semantiği aynı: 'atlandi' yalnız
    # Mod B kapısı düştüğünde; hibrit hatası tek başına 'error' yapılmaz (mevcut ayar korunur, model davranışı değişmez).
    g = r.get("gate") or {}
    hib = (f"hibrit DENENEMEDİ: {r.get('hibrit_hata')}" if r.get("hibrit_hata")
           else ("hibrit kapıyı geçti" if g.get("gecti") else (f"hibrit kapıyı geçmedi: {g.get('sebep')}" if g.get("denendi") else "hibrit denenmedi")))
    art = r.get("artefakt") or {}   # 07.12 ayrışma: aday artefakt (active=false) Mod B kapısı düşse de şampiyona bağlı yazılabilir
    art_txt = (f"; artefakt {art.get('onay_durumu')} s{art.get('surum')} sha {art.get('artefakt_sha16')} (bağ {str(art.get('kalibrasyon_id'))[:8]}, {art.get('kalibrasyon_kaynak')})"
               if art.get("ml_model_id") else (f"; artefakt yazılamadı: {art.get('hata')}" if art.get("durum") == "error" else ""))
    if r.get("mode") == "atlandi":   # G2-C1 (C2-8): kör B yazılmadı — jobs_log 'atlandi' (G1 sınıflaması)
        return {"durum": "atlandi", "mesaj": f"kalibrasyon atlandı (Mod B kapısı): {r.get('kapi')}; mevcut ayar korunur; {hib}{art_txt}",
                "mode": "atlandi", "kapi": r.get("kapi"), "hibrit_hata": r.get("hibrit_hata"), "hibrit_gecti": bool(g.get("gecti")), "artefakt": art or None}
    return {"durum": "ok", "mesaj": f"kalibrasyon {r.get('mode')} yazıldı; {hib}{art_txt}", "mode": r.get("mode"), "calibration_id": r.get("calibration_id"),
            "hibrit_hata": r.get("hibrit_hata"), "hibrit_gecti": bool(g.get("gecti")), "eta_bos": r.get("eta_bos"), "artefakt": art or None}


YENIDEN_DENEME_PENCERE_SAAT = 48   # B3: yalnız son 48 saatteki başarısız aylık kalibrasyon yeniden denenir (tek sefer)


def yeniden_deneme_karari(son_aylik, son_deneme, simdi, pencere_saat: int = YENIDEN_DENEME_PENCERE_SAAT) -> tuple[bool, str]:
    """B3 (SAF). Sınırlı yeniden deneme kararı: son aylık kalibrasyon işi 'error' ∧ son `pencere_saat` içinde ∧ o hatadan sonra yeniden
    deneme yapılmamış → (True, neden). Hata yoksa, hata eskiyse ya da bir kez denenmişse → (False, neden). Sınır: başarısız koşu başına
    EN FAZLA 1 deneme (iş ayda bir, kalibrasyon gününün ertesi günü koşar; ikinci başarısızlık jobs_log'da 'error' kalır → hizmet_uyari).
    son_aylik: (status, started) ya da None; son_deneme: started ya da None."""
    if not son_aylik or son_aylik[0] != "error":
        return False, "son aylık kalibrasyon başarısız değil"
    bas = son_aylik[1]
    if bas is None:
        return False, "son aylık kalibrasyonun zamanı yok"
    bas = bas if getattr(bas, "tzinfo", None) else bas.replace(tzinfo=dt.timezone.utc)
    if simdi - bas > dt.timedelta(hours=pencere_saat):
        return False, f"son başarısız aylık kalibrasyon {pencere_saat} saatten eski"
    if son_deneme is not None:
        d = son_deneme if getattr(son_deneme, "tzinfo", None) else son_deneme.replace(tzinfo=dt.timezone.utc)
        if d >= bas:
            return False, "bu başarısızlık için yeniden deneme zaten yapıldı (sınır 1)"
    return True, f"son aylık kalibrasyon başarısız ({bas.isoformat()}); tek yeniden deneme"


def kalibrasyon_yeniden_deneme(plant, simdi=None):
    """B3: aylık kalibrasyonun ertesi günü koşar; yalnız başarısız (status='error', ör. OpenMeteoError/NWP arşivi) santralda aylik_kalibrasyon'u
    BİR kez daha dener. Başarı → yeni kalibrasyon kaydı (kalibrasyon yaşı sinyali HEALTHY'ye döner); yine hata → bu iş 'error' (hizmet_uyari
    e-postası, Sistem sağlığı FAILED). Gerek yoksa yapılı 'atlandi' (boş ok yok)."""
    simdi = simdi or dt.datetime.now(dt.timezone.utc)
    with sistem_baglami() as s:
        son = s.execute(text("SELECT status, started FROM jobs_log WHERE job = 'aylik_kalibrasyon' AND plant_id = :p ORDER BY started DESC LIMIT 1"),
                        {"p": plant["id"]}).first()
        den = s.execute(text("SELECT started FROM jobs_log WHERE job = 'kalibrasyon_yeniden_deneme' AND plant_id = :p AND status <> 'atlandi' "
                             "ORDER BY started DESC LIMIT 1"), {"p": plant["id"]}).scalar()
    gerekli, neden = yeniden_deneme_karari((son.status, son.started) if son else None, den, simdi)
    if not gerekli:
        return {"durum": "atlandi", "mesaj": f"yeniden deneme gerekmedi: {neden}", "neden": neden, "mode": None}
    r = aylik_kalibrasyon(plant)   # istisna → 'error' (sınır: bu iş ayda bir koşar, ikinci deneme yok)
    if isinstance(r, dict):
        r = dict(r, yeniden_deneme=True, mesaj=f"yeniden deneme: {r.get('mesaj')}")
    return r


def haftalik_golge_raporu(plant):
    """C3: haftada bir santral başına gölge kanıt özeti — son 7 günde gölge koşusu yoksa yapılı 'atlandi' (boş ok yok); varsa
    golge_degerlendir (aynı gerçekleşen, aynı maske) → haftalik_golge_ozeti → jobs_log.sonuc_json. Kabul kararı vermez; müşteri yüzeyine çıkmaz."""
    bit = dt.datetime.now(dt.timezone.utc)
    bas = bit - dt.timedelta(days=7)
    with tenant_baglami(plant["tenant_id"]) as s:
        n = s.execute(text("SELECT count(*) FROM forecast_runs WHERE plant_id = :p AND etiket = 'golge' AND run_at >= :a"), {"p": plant["id"], "a": bas}).scalar()
    if not n:
        return {"durum": "atlandi", "mesaj": "gölge koşusu yok (pilot kapalı ya da santral listede değil)", "bas": bas.isoformat(), "bit": bit.isoformat()}
    satirlar = golge_service.golge_degerlendir(plant["tenant_id"], plant, bas, bit)
    r = golge_service.haftalik_golge_ozeti(satirlar, bas.isoformat(), bit.isoformat())
    r["mesaj"] = f"gölge haftalık kanıt: {len(satirlar)} satır, kova {r.get('kova')}"
    return r


def aylik_bankable(plant):
    """v2.278 — ayda bir: PVGIS-SARAH3 19 yıl × fizik → bankable P50/P90 + belirsizlik bütçesi (params_json.bankable).
    v2.283: modül davranışı (güç matrisi) da aynı işte tazelenir."""
    from pvquant.services import bankable_service, guc_matrisi_service
    r = bankable_service.hesapla(plant["tenant_id"], plant)
    print("aylik_bankable:", plant.get("name"), r.get("durum"), r.get("p50_kwh"))
    g = {}
    try:
        g = guc_matrisi_service.hesapla(plant["tenant_id"], plant)
        print("aylik_guc_matrisi:", plant.get("name"), g.get("durum"), g.get("cser"))
    except Exception as e:   # noqa: BLE001 — matris hesabı bankable'ı düşürmez
        print("aylik_guc_matrisi atlandı:", type(e).__name__, e)
        g = {"durum": "hata", "hata": f"{type(e).__name__}: {e}"[:200]}
    return {"durum": "ok", "bankable": r.get("durum"), "p50_kwh": r.get("p50_kwh"), "guc_matrisi": g.get("durum")}   # Faz 9 P9


def iklim_yakalama(plant):
    """v2.359 — yeni santral aylık iklim beklentisi için AYIN 1'İNİ BEKLEMEZ:
    beklentisi hiç olmayan santral ilk gece turunda hesaplanır (24 Eyl canlı
    bulgusu: taze santralda Aylık beklenti sayfası bir aya dek boş kalıyordu).
    Aylık cron tazeleme görevini aynen korur; bu yalnız İLK doldurmadır."""
    from pvquant.services import iklim_service
    if not iklim_service.iklim_oku(plant["tenant_id"], plant["id"]).empty:
        return "beklenti zaten var — atlandı"
    return aylik_iklim(plant)   # Faz 9 P9


def aylik_iklim(plant):
    """v2.77-C: iklim beklentisi ayda bir tazelenir (KUTU-2 hesaplayan yol).
    Arsiv probu olcumu: 20 yil tek cagri ~3 sn — santral basina ucuz."""
    from pvquant.services import iklim_service
    t, b = iklim_service.iklim_hesapla(plant["lat"], plant["lon"],
                                       tz=plant.get("tz"), egim=plant.get("tilt"), azimut=plant.get("azimuth"))   # v2.542: düzlem-içi beklenti
    n_ay = iklim_service.iklim_kaydet(plant["tenant_id"], plant["id"], b)
    n_yil = iklim_service.iklim_yil_kaydet(plant["tenant_id"], plant["id"], t)  # v2.78-A
    return {"durum": "ok" if (n_ay or n_yil) else "atlandi", "beklenti_satir": int(n_ay or 0), "yil_satir": int(n_yil or 0)}   # Faz 9 P9


def tam_tur():
    """v2.56 sırası — aylık kalibrasyon BİLEREK hariç (durum değiştiren ağır iş;
    takvimin/kullanıcının işi). --once ve açılış yakalaması (v2.336) ortak kullanır."""
    _logla_tek("gece_meteo", gece_meteo)()                  # v2.268 (Dalga 0): NWP arşivi önce
    _logla_tek("gece_piyasa", gece_piyasa)()                # v2.258 (kimlik yoksa atlar)
    _logla_tek("gece_kural_sicili", gece_kural_sicili)()    # v2.600 (F4-F)
    _logla_tek("gece_abonelik", gece_abonelik)()            # v2.609 (F6-C)
    _logla("gece_epias_uretim", gece_epias_uretim)()    # v2.278 (kimlik/eşleme yoksa atlar)
    _logla("gece_hijyen", gece_hijyen)()                # v2.254 (skill'den once)
    _logla("gece_skill", gece_skill)()
    _logla("gece_ufuk_sigma", gece_ufuk_sigma)()        # v2.279 (konformaldan önce)
    _logla("gece_konformal", gece_konformal)()          # v2.252
    _logla("gunluk_beklenti", gunluk_beklenti)()        # v2.205
    _logla("iklim_yakalama", iklim_yakalama)()          # v2.359 (yalnız beklentisi olmayan santral)
    _logla("rapor_alanlari", rapor_alanlari)()          # v2.103 (B1+B5)
    # Faz 1 gölge motoru (28.11.2026): varsayılan KAPALI — golge_etkin=acik değilse ne koşar ne jobs_log satırı düşer.
    # Açıkken yayın koşusundan SONRA, aynı NWP yayınıyla A/B/C gölge koşuları etiket='golge' (müşteri yüzeyleri dışlar).
    sabah_tahmin_ve_golge()   # 08.12: zamanlayıcıyla aynı sarmal (yayın → gölge)
    _logla("alarm", alarm_tara)()


def _logla_tek(job, fn):
    """v2.336 — _logla'nın tek koşumluk kardeşi: santral döngüsü YOK, iş bir kez
    koşar ve jobs_log'a tenant'sız tek satır düşer (acilis_yakalama gibi küresel
    işler için — _logla ile sarılsaydı santral sayısı kadar tur atardı)."""
    def ic():
        bas = dt.datetime.now(dt.timezone.utc)
        durum, det = "ok", ""
        sonuc_json = None
        try:
            r = fn()
            if isinstance(r, str) and r.strip():   # 29.10: temizlik işleri sonucunu (silinen sayısı) döner — detail'e yazılsın
                det = r
                durum = _is_durumu(r, det)   # G1 (Ü-1): atlanan iş 'atlandi' (gun_oncesi_ptf «kimlik_yok; yazılan 0» gibi)
            elif isinstance(r, dict) and r:   # v2.600 (F4-F): yapılı sonuç (gece_kural_sicili) — _logla ile aynı sözleşme
                det = str(r)
                sonuc_json = _json.dumps(r, default=str)
                durum = _is_durumu(r, det)
            else:
                durum, det, sonuc_json = _sonuc_yok()   # Faz 9 P9: None/boş → yapılı 'atlandi', boş «ok» yok
        except Exception as e:
            durum, det = "error", f"{type(e).__name__}: {e}"
            traceback.print_exc()
        with sistem_baglami() as s:
            s.execute(text(
                "INSERT INTO jobs_log(job,tenant_id,plant_id,started,"
                " finished,status,detail,sonuc_json) VALUES(:j,NULL,NULL,:b,now(),:s,:d,CAST(:sj AS jsonb))"),
                {"j": job, "b": bas, "s": durum, "d": det[:500], "sj": sonuc_json})
    return ic


def _logla_tek_sessiz(job, fn):
    """v2.546 — _logla_tek'in sessiz kardeşi: iş None dönerse günlüğe satır DÜŞMEZ (5 dk aralıklı örnekleme, uygun santral yokken günlüğü doldurmasın);
    metin dönerse ya da hata olursa tek satır yazılır."""
    def ic():
        bas = dt.datetime.now(dt.timezone.utc)
        durum, det = "ok", ""
        try:
            r = fn()
            if r is None:
                return
            det = str(r)
        except Exception as e:
            durum, det = "error", f"{type(e).__name__}: {e}"
            traceback.print_exc()
        with sistem_baglami() as s:
            s.execute(text("INSERT INTO jobs_log(job,tenant_id,plant_id,started, finished,status,detail) VALUES(:j,NULL,NULL,:b,now(),:s,:d)"),
                      {"j": job, "b": bas, "s": durum, "d": det[:500]})
    return ic


def bulut_cekis():
    """v2.557 (Aşama 3, K2): FusionSolar düzenli çekiş — yalnız sahibin şifreli kimlik kaydedip çekişi açtığı santrallar; hesap başına tek giriş,
    günlük kota sayaçlı; ham tabloya, birim doğrulanmışsa gölge görünüme. Kayıt yoksa None → günlüğe satır düşmez."""
    from pvquant.services import bulut_cekis_service
    return bulut_cekis_service.tur()


def itme_klasoru():
    """v2.553 (S3): PVQ_ITME_DIZIN/<santral>/gelen/ altındaki üretim dosyalarını (SFTP ile itilen CSV/XLSX) dosya alım hattından geçirir; islenen/ ya da hatali/
    altına taşır. Dizin tanımlı değilse ya da dosya yoksa None → günlüğe satır düşmez."""
    from pvquant.services import itme_service
    return itme_service.klasor_tara(itme_service.itme_dizini(), _tum_santraller())


def canli_ornekleme():
    """v2.546 (P4b-2): Modbus TCP / SunSpec düzenli örnekleme + saatlik toplama — yalnız sahibin «düzenli veri çekişini başlat» dediği santrallarda;
    yalnız okuma (FC3). Uygun santral yoksa None → günlüğe satır düşmez."""
    from pvquant.services import canli_ornekleme_service
    return canli_ornekleme_service.tur(_tum_santraller())


def acilis_yakalama():
    """v2.336 — tazelik yakalaması: işçi gece kapalıysa cron'lar hiç koşmaz ve
    tahmin/karne sessizce eskir (31 Ağu ve 10 Eyl'de yaşandı). Açılışta gece
    grubunun son BAŞARILI izi 30 saatten eskiyse tam tur BİR KEZ koşar; tazeyse
    dokunulmaz. Zamanlayıcının işi olarak koşar: uzun NWP indirmesi diğer
    cron'ları bloklamaz.
    Tazelik ölçütü status='ok' ister: hatayla düşen tek bir gece_meteo (bu geliştirme
    ortamında NWP ağ hatası olağan) grubu 'taze' göstermemeli — yoksa asıl bayat
    işler (sabah_tahmin, karne) yakalanmadan maskelenir (17 Eyl'de ölçüldü).
    v2.339: ölçüt İŞ BAZINA indi (isler_service.bayat_isler) — "grubun biri koştu"
    demek yetmiyordu: 18 Eyl'de gece_skill koştuğu için grup taze sayıldı ve
    sabah_tahmin'in 10 gündür koşmadığı gözden kaçtı."""
    from pvquant.config import get_settings as _gs
    from pvquant.services.isler_service import bayat_isler, kacan_isler_db
    cfg = _gs()
    # v2.536 (04.11 canlı bulgusu): 30 saat ölçütü dağıtımla kesilen gece turunu görmedi (v2.532, 05:03 TSİ: gece_meteo ve sabah_tahmin
    # kesildi, dünkü koşular «taze» sayıldı). Ek ölçüt: bugünkü cron slotu geçmiş ve o slottan sonra başarılı koşu yoksa iş KAÇMIŞTIR.
    slotlar = {"gece_meteo": ((cfg.worker_hour_forecast - 1) % 24, 0), "sabah_tahmin": (cfg.worker_hour_forecast, 0),
               "gece_skill": (cfg.worker_hour_skill, 30), "gunluk_beklenti": (cfg.worker_hour_skill, 40)}
    bayat = bayat_isler(30); kacan = [k for k in kacan_isler_db(slotlar) if k not in bayat]
    if not bayat and not kacan:
        print("[yakalama] üretici gece işleri taze — tur gerekmiyor")
        return {"durum": "atlandi", "neden": "üretici gece işleri taze — tur gerekmiyor", "bayat": [], "kacan": []}   # Faz 9 P9
    print(f"[yakalama] bayat iş(ler): {', '.join(bayat) or '—'}; slotu kaçan: {', '.join(kacan) or '—'} — tam tur başlıyor")
    tam_tur()
    return {"durum": "ok", "tur": "tam", "bayat": list(bayat), "kacan": list(kacan)}   # Faz 9 P9: tur koşuldu kanıtı


def acilis_yedek():
    """v2.339 — YEDEĞİN yakalaması. Gece yedeği 01:15 UTC'ye (04:15 İstanbul)
    kurulu; bu kurulumda makine o saatte kapalı olduğundan cron hiç ateşlemiyordu
    (kanıt: aynı ölü bölgedeki sabah_tahmin 10 gün koşmadı). Yani "otomatik yedek"
    fiilen yedeksizlikti. Açılışta son BAŞARILI yedek 24 saatten eskiyse bir yedek
    alınır; her yeniden başlatmada tekrar almaz."""
    with sistem_baglami() as s:
        son = s.execute(text("SELECT max(started) FROM jobs_log "
                             "WHERE job = 'gece_yedek' AND status = 'ok'")).scalar()
    if son is not None and (dt.datetime.now(dt.timezone.utc) - son) < dt.timedelta(hours=24):
        print(f"[yedek] son yedek taze ({son:%d.%m %H:%M} UTC) — gerekmiyor")
        return {"durum": "atlandi", "neden": "son yedek taze (<24 sa)", "son_yedek": son.isoformat()}   # Faz 9 P9
    print("[yedek] son 24 saatte yedek yok — açılışta alınıyor")
    return gece_yedek()   # P-2a: doğrulama sözlüğü acilis_yedek satırına da yazılsın


def denetim_temizlik():
    """26.10 denetim D6 — denetim izi saklama: PVQUANT_DENETIM_SAKLAMA_AY > 0 ise giriş/giriş_basarisiz/kiraci_goruntule satırlarının
    N aydan eskisi silinir; yazma eylemleri kalıcı. Ayar 0 hiçbir şey silmez (varsayılan 24 ay — Sıra 06, 01.01.2027); sonuç jobs_log
    detail'e yazılır. Sıra 06: aynı aylık iş vitrin başvurularının saklama temizliğini de koşturur (PVQUANT_BASVURU_SAKLAMA_AY, varsayılan
    12; 0 → dokunmaz) ve silme kendi izini bırakır (`basvuru_temizlik`: yalnız sayı ve saklama ayı; adres yazılmaz)."""
    from pvquant.config import get_settings
    from pvquant.services import basvuru_service, denetim_service, kullanim_service
    n = denetim_service.temizle()
    if n:   # v2.602 (F4-H): silme yalnız DB sahibi bağlamında ve kendi izini bırakır (politika: TEMIZLENEN_EYLEMLER, saklama ayı)
        denetim_service.kaydet("platform", "denetim_temizlik", nesne_tur="denetim_izi",
                               ayrinti={"silinen": int(n), "saklama_ay": int(get_settings().denetim_saklama_ay or 0), "eylemler": list(denetim_service.TEMIZLENEN_EYLEMLER)})
    hp = kullanim_service.pencere_temizle()   # 26.10 denetim-3: eski hız pencereleri (IP/anahtar başına kalıcı satır birikmesin)
    bs = basvuru_service.temizle()   # Sıra 06: eski vitrin başvuruları (e-posta taşır; süresiz saklanmaz)
    if bs:
        denetim_service.kaydet("platform", "basvuru_temizlik", nesne_tur="basvuru",
                               ayrinti={"silinen": int(bs), "saklama_ay": int(get_settings().basvuru_saklama_ay or 0)})
    return (f"silinen: {n}" if n else "ayar 0 ya da silinecek satır yok") + f"; hız penceresi: {hp}; başvuru: {bs}"


def kgup_arsiv_temizlik():
    """29.10 F-06 saklama — KGÜP sürüm arşivinde teslim günü PVQUANT_KGUP_SAKLAMA_AY (varsayılan 24, taban 15) aydan eski satırlar
    aylık silinir; ayar 0 hiçbir şey silmez. Sonuç jobs_log detail'e yazılır."""
    from pvquant.config import get_settings
    from pvquant.services import kgup_arsiv_service
    ay = int(get_settings().kgup_saklama_ay or 0)
    n = kgup_arsiv_service.temizle()
    return f"saklama {max(ay, kgup_arsiv_service.SAKLAMA_TABAN_AY)} ay; silinen: {n}" if ay > 0 else "ayar 0 — silme yok"


def gece_yedek():
    """v2.337 — gece veritabanı yedeği: scripts/yedek.sh'in birebir işi (pg_dump
    → gzip, en yeni N tutulur) ama artık ZAMANLAYICIYA bağlı ve jobs_log'da
    görünür. Dış değerlendirme turunun 5. bulgusu: betik vardı, hiçbir cron
    onu çağırmıyordu. pg_dump çıktısı Python gzip'inden akıtılır (kabuk yok,
    sabit bellek); dosya boşsa hata verir (sessiz boş yedek yalanı olmaz).
    PVQ_YEDEK_KAPALI ile kapatılabilir."""
    import glob
    import gzip
    import subprocess

    from sqlalchemy.engine import make_url

    from pvquant.config import get_settings
    cfg = get_settings()
    if _os.environ.get("PVQ_YEDEK_KAPALI"):
        print("[yedek] kapalı (PVQ_YEDEK_KAPALI)")
        return {"durum": "atlandi", "neden": "PVQ_YEDEK_KAPALI"}   # Faz 9 P9: kapalı yedek «ok» değil
    _os.makedirs(cfg.yedek_dizin, exist_ok=True)
    # 25.10 v2.488: pg_dump yönetici rolüyle (pvquant) — uygulama rolü pvq_api timescale kataloglarını dökemez
    url = make_url(_os.environ.get("PVQ_DB_ADMIN_URL") or _os.environ["PVQ_DB_URL"])
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M")
    hedef = _os.path.join(cfg.yedek_dizin, f"pvq_{ts}.sql.gz")
    ortam = {**_os.environ, "PGPASSWORD": url.password or ""}
    with gzip.open(hedef, "wb") as f:
        p = subprocess.Popen(
            ["pg_dump", "-h", url.host or "db", "-p", str(url.port or 5432),
             "-U", url.username or "pvquant", "-d", url.database or "pvquant"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ortam)
        for parca in iter(lambda: p.stdout.read(65536), b""):
            f.write(parca)
        hata = p.stderr.read()
        p.wait()
    if p.returncode != 0:
        _os.remove(hedef)                       # yarım dosya bırakma
        raise RuntimeError(f"pg_dump {p.returncode}: {hata.decode(errors='replace')[:200]}")
    boyut = _os.path.getsize(hedef)
    if boyut < 100:                             # boş/bozuk yedek yalanı olmasın
        _os.remove(hedef)
        raise RuntimeError("yedek dosyası boş")
    _os.chmod(hedef, 0o600)                     # P-2a/R-C (25.11): yedek dünyaya okunur (644) kalmasın
    tumu = sorted(glob.glob(_os.path.join(cfg.yedek_dizin, "pvq_*.sql.gz")), reverse=True)
    for eski in tumu[cfg.yedek_sayisi:]:        # en yeni N kalır, gerisi silinir
        _os.remove(eski)
    # P-2a (25.11): yazılan gzip baştan sona açılır + sha256; dizindeki elle dump / rol yedeğinin yaşı ve manifesti → sonuc_json
    # (sistem_service.yedek_dogrulama bunu okur; «doğrulanamadı» yerine gerçek sinyal). Doğrulama hatası yedeği başarısız yapmaz: kayıt düşer.
    from pvquant.services import yedek_dogrulama as _yd
    dg = _yd.ozet(cfg.yedek_dizin, hedef)
    print(f"[yedek] OK: {hedef} ({boyut} bayt), {min(len(tumu), cfg.yedek_sayisi)} yedek tutuluyor; gzip {'açıldı' if dg['gz_ok'] else 'AÇILAMADI'}, "
          f"sha256 {dg['sha256'][:12]}…")
    return {"dosya": _os.path.basename(hedef), "boyut": int(boyut), "tutulan": int(min(len(tumu), cfg.yedek_sayisi)), "dogrulama": dg}


if __name__ == "__main__":
    import sys

    from pvquant.config import get_settings
    cfg = get_settings()
    if "--once" in sys.argv:
        print("PVQuant worker --once: tam tur basliyor…")
        tam_tur()
        print("Tam tur bitti — kanit jobs_log'da.")
        raise SystemExit(0)
    sch = BlockingScheduler(timezone="UTC", job_defaults=dict(coalesce=True, misfire_grace_time=3600, max_instances=1))
    sch.add_job(_logla_tek("gece_meteo", gece_meteo), "cron",   # v2.268: tahminden 1 saat önce; 25.10 O5: küresel iş TEK satır
                hour=(cfg.worker_hour_forecast - 1) % 24, minute=0)
    sch.add_job(sabah_tahmin_ve_golge, "cron", hour=cfg.worker_hour_forecast, minute=0, id="sabah_tahmin")   # 08.12: yayın → gölge (bayrak açıksa) tek işte
    if cfg.gun_ici_guncelleme:                                              # v2.276: gün içi koşular (ICON taze)
        sch.add_job(gun_ici_tahmin_ve_portfoy, "cron", hour=cfg.gun_ici_saatler, minute=30, id="gun_ici_tahmin")   # P-B: gün içi → portföy ara kaydı aynı işte
    sch.add_job(_logla_tek("gece_piyasa", gece_piyasa), "cron", hour=cfg.worker_hour_skill, minute=15)   # v2.258; 25.10 O5: tek satır
    sch.add_job(_logla_tek("gece_abonelik", gece_abonelik), "cron", hour=cfg.worker_hour_skill, minute=12)   # v2.609 (F6-C): abonelik durumları (03:12 TSİ)
    sch.add_job(_logla_tek("gece_kural_sicili", gece_kural_sicili), "cron", hour=cfg.worker_hour_skill, minute=8)   # v2.600 (F4-F): sicil anlık görüntüsü (sha yeni ise), FEM'den önce
    sch.add_job(_logla_tek("gun_oncesi_ptf", gun_oncesi_ptf), "cron", hour=11, minute=35)   # 29.10 v2.505: GÖP sonrası yarının PTF'si (14:35 TSİ)
    sch.add_job(_logla_tek("gece_kur", gece_kur), "cron", hour=13, minute=5)   # 01.11 v2.520 (P5a): TCMB kuru 16:05 TSİ (bülten 15:30)
    sch.add_job(_logla("gece_epias_uretim", gece_epias_uretim), "cron", hour=cfg.worker_hour_skill, minute=18)   # v2.278
    sch.add_job(_logla("gece_hijyen", gece_hijyen), "cron", hour=cfg.worker_hour_skill, minute=20)   # v2.254
    sch.add_job(_logla("gece_skill", gece_skill), "cron", hour=cfg.worker_hour_skill, minute=30)
    sch.add_job(_logla("gece_ufuk_sigma", gece_ufuk_sigma),              # v2.279
                "cron", hour=cfg.worker_hour_skill, minute=33)
    sch.add_job(_logla("gece_konformal", gece_konformal),                # v2.252
                "cron", hour=cfg.worker_hour_skill, minute=35)
    sch.add_job(_logla("gunluk_beklenti", gunluk_beklenti),              # v2.205
                "cron", hour=cfg.worker_hour_skill, minute=40)
    sch.add_job(_logla("rapor_alanlari", rapor_alanlari),                # v2.103 (B1+B5)
                "cron", hour=cfg.worker_hour_skill, minute=45)
    sch.add_job(_logla("gece_bagimsiz_dogrulama", gece_bagimsiz_dogrulama),   # v2.574 (Faz 1 F1-C): karneden sonra, yalnız ekleme
                "cron", hour=cfg.worker_hour_skill, minute=50)
    sch.add_job(_logla("gece_finansal_etki", gece_finansal_etki),   # v2.583 (Faz 2 F2-E): 03:55 TSİ, bağımsız doğrulamadan sonra; yalnız ekleme
                "cron", hour=cfg.worker_hour_skill, minute=55)
    sch.add_job(_logla_tek("gece_portfoy", gece_portfoy),   # v2.593 (Faz 3 F3-F): 04:05 TSİ, finansal etkiden sonra; küresel (kiracı × portföy), yalnız ekleme
                "cron", hour=(cfg.worker_hour_skill + 1) % 24, minute=5)
    sch.add_job(_logla("alarm", alarm_tara), "cron", hour=cfg.worker_hour_alarm, minute=0)
    # 29.10: KGÜP gecikti kuralı 15:35 TSİ'de (kapanıştan sonra) koşuyordu. 01.01.2027: 12:00 UTC = 15:00 TSİ (Türkiye UTC+3 sabit) — bildirim saati
    # 15:30'da kapanmadan 30 dk önce; gün öncesi PTF (14:35), düşük fiyat (14:40) ve avans (14:45) işlerinden sonra, :10 / :50 / :55 işleriyle çakışmaz
    sch.add_job(_logla("kgup_teslim_kontrol", alarm_kgup_kontrol), "cron", hour=KGUP_KONTROL_UTC[0], minute=KGUP_KONTROL_UTC[1])
    sch.add_job(_logla("kgup_revizyon_kontrol", alarm_kgup_revizyon), "cron", hour="4-15", minute=10)   # 30.10 v2.507 (F-10): gündüz saat başı +10 (07:10–18:10 TSİ)
    # 01.11 v2.519 (P7a): kural bazlı sıklık — iletişim kesintisi her saat (:50), teminat 07:15 UTC (10:15 TSİ) ve avans 11:45 UTC (14:45 TSİ)
    # iş günü hatırlatmaları, PTF düşük saat 11:40 UTC (gün öncesi PTF işinden 5 dk sonra); takvim son tarihleri gece alarm taramasında
    sch.add_job(_logla("iletisim_kontrol", alarm_iletisim), "cron", minute=50)
    # v2.670 adayı (28.11.2026): servis hatası uyarısı — jobs_log error → PVQ_ALARM_TO e-posta (mevcut kanal; tekilleme 6 sa; düzelme mektubu)
    # D13-D adayı (20.12.2026): PVQ_UYARI_KILIT açıkken tur danışma kilidi altında koşar (iki çalışan aynı mektubu göndermesin); kapalıyken sarmal etkisizdir
    sch.add_job(hizmet_uyari_service.tekil(_logla_tek("hizmet_uyari", hizmet_uyari_service.calistir)), "cron", minute=55)
    sch.add_job(_logla("teminat_hatirlatma", alarm_teminat), "cron", hour=7, minute=15)
    sch.add_job(_logla("ptf_kontrol", alarm_ptf), "cron", hour=11, minute=40)
    sch.add_job(_logla("avans_hatirlatma", alarm_avans), "cron", hour=11, minute=45)
    sch.add_job(_logla("rapor_gonderimi", rapor_gonderimi), "cron", hour=5, minute=10)   # v2.525: 08:10 TSİ; ayın gönderim gününde önceki ayın raporu
    sch.add_job(_logla("aylik_kalibrasyon", aylik_kalibrasyon),
                "cron", day=cfg.worker_day_calibration, hour=cfg.worker_hour_calibration, minute=0)
    sch.add_job(_logla("kalibrasyon_yeniden_deneme", kalibrasyon_yeniden_deneme),   # B3: ertesi gün tek yeniden deneme (yalnız 'error' olan santral)
                "cron", day=cfg.worker_day_calibration + 1, hour=cfg.worker_hour_calibration, minute=15)
    sch.add_job(_logla_tek("mod_c_izleme", mod_c_izleme_service.calistir), "cron", hour=6, minute=45)   # C4: günlük Mod C/gölge izleme (uyarılar → hizmet_uyari)
    sch.add_job(_logla("haftalik_golge_raporu", haftalik_golge_raporu), "cron", day_of_week="mon", hour=6, minute=20)   # C3: haftalık gölge kanıt özeti
    sch.add_job(_logla("aylik_iklim", aylik_iklim),                      # v2.77-C
                "cron", day=cfg.worker_day_calibration, hour=cfg.worker_hour_calibration, minute=30)
    sch.add_job(_logla("aylik_bankable", aylik_bankable),                # v2.278
                "cron", day=cfg.worker_day_calibration, hour=(cfg.worker_hour_calibration + 1) % 24, minute=0)
    sch.add_job(_logla_tek("denetim_temizlik", denetim_temizlik),        # 26.10 denetim D6: aylık saklama (ayar 0 → dokunmaz)
                "cron", day=cfg.worker_day_calibration, hour=(cfg.worker_hour_calibration + 2) % 24, minute=0)
    sch.add_job(_logla_tek("kgup_arsiv_temizlik", kgup_arsiv_temizlik),  # 29.10 F-06: KGÜP arşivi saklama (varsayılan 24 ay, taban 15; 0 → dokunmaz)
                "cron", day=cfg.worker_day_calibration, hour=(cfg.worker_hour_calibration + 2) % 24, minute=20)
    sch.add_job(_logla_tek("gece_yedek", gece_yedek),                    # v2.337: gece veritabanı yedeği
                "cron", hour=cfg.yedek_saat, minute=15)
    sch.add_job(_logla_tek("acilis_yakalama", acilis_yakalama), "date",  # v2.336: tazelik yakalaması
                run_date=dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=20))
    sch.add_job(_logla_tek("acilis_yedek", acilis_yedek), "date",        # v2.339: yedek yakalaması
                run_date=dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=45))
    # 25.10 Faz 3: zamanlayıcı NABZI — sistem_nabiz'e tek satır UPSERT, her NABIZ_ARALIK_DK dakikada. jobs_log'a
    # yazılmaz (müşterinin «gece işleri» listesine sızardı). Nabız «zamanlayıcı ayakta» demektir; işler ayrı izlenir.
    from pvquant.services.sistem_service import NABIZ_ARALIK_DK, nabiz_yaz
    _baslatma = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    def _nabiz():
        nabiz_yaz("worker", {"baslatma": _baslatma, "is_sayisi": len(sch.get_jobs()), "aralik_dk": NABIZ_ARALIK_DK})
    sch.add_job(_logla_tek_sessiz("canli_ornekleme", canli_ornekleme), "interval", minutes=5, id="canli_ornekleme")   # v2.546 (P4b-2): yalnız ornekleme_acik santrallar
    sch.add_job(_logla_tek_sessiz("itme_klasoru", itme_klasoru), "interval", minutes=10, id="itme_klasoru")
    sch.add_job(_logla_tek_sessiz("bulut_cekis", bulut_cekis), "interval", minutes=60, id="bulut_cekis")   # v2.557 (K2): saatte 1 çağrı/hesap; yerel 01:xx'te dün de   # v2.553 (S3): itme klasörü (PVQ_ITME_DIZIN)
    sch.add_job(_nabiz, "interval", minutes=NABIZ_ARALIK_DK, id="nabiz")
    _nabiz()                                                             # açılışta ilk nabız: tablo boş kalmaz
    print(f"PVQuant worker basladi (UTC cron: {cfg.worker_hour_skill:02d}:30 skill /"
          f" {cfg.worker_hour_forecast:02d}:00 tahmin / {cfg.worker_hour_alarm:02d}:00 alarm /"
          f" ay-{cfg.worker_day_calibration} {cfg.worker_hour_calibration:02d}:00 kal. /"
          f" gölge: {'acik' if golge_service.golge_ayarlari()['etkin'] else 'kapali'} (yayın ardından))")
    sch.start()
