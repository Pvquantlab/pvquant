"""v2.580 (Faz 2 F2-B, Stage 3A) — Finansal Etki Merkezi: üretim ve program özeti + satış geliri.

FORMÜL YOK. Bu servis var olan servislerin çıktılarını AYNI saat kümesi (finans.saat_kumesi) üzerinden derler:
- program: dengesizlik_service ile aynı kural — bildirilen KGÜP (kgup_surum, kaynak=musteri) varsa o, yoksa PVQuant önerisi
  (bir gün önce 15:30'dan önceki son tahmin, P50); `program_serisi` saatlik_hesap'ın kuralını kullanır, testle eş tutulur;
- gerçekleşen: SCADA brüt (plant_gross_ac) ya da santral ayarına göre sayaç net (pcc_net) — dengesizlik_service.program_df(uretim);
  ölçüm kapsamı ve dışlama dökümü olcum_uygunluk_service'ten; eksik saat 0 SAYILMAZ (NaN);
- satış geliri: tarife_service.gelir_df GERÇEKLEŞEN üretimle (tahmin raporundaki P50 geliri değil); tarife yoksa PTF ile «senaryo»;
  resmî karşılık yalnız ay döneminde ve yalnız lisanslı YEKDEM santralında EPİAŞ bildiriminin YEK kalemiyle (mutabakat_service.bildirim)
  yan yana gösterilir, toplama girmez.
İşaret ve nitelik: pvquant.ext.platform.finans (artı = santral lehine; resmî › hesaplanan › sözleşme tahmini › senaryo › eksik).
Dürüstlük: tutarlar fatura ya da EPİAŞ uzlaştırma sonucu değildir; her satır kaynağını, kapsamını ve niteliğini taşır.
"""
from __future__ import annotations

import contextlib
import math
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from pvquant.ext.platform import finans as fn
from pvquant.services import ayar_damgasi as _ad  # v2.602 (F4-H)
from pvquant.services import dengesizlik_service as ds
from pvquant.services import kalite_sozlugu as _ks  # v2.598 (F4-C): flag süzgeci tek sözlükten
from pvquant.ext.turkiye import on_hesap as _oh  # K-1 (M4b): ön hesap sunum ve kullanım kuralı
from pvquant.services import kural_sicili_service as _kss  # v2.600 (F4-F): sonuç meta damgası
from pvquant.services.karne_kurali import (
    yayin_kosu_sql as _yayin_sql,  # v2.597 (F4-B): yayımlanmış koşu süzgeci
)

SURUM = "2026-12-02"   # F0 (K1): nakit/performans mercekleri
KOD_GELIR = "satis_geliri"
KOD_GELIR_UEVM = "satis_geliri_uevm"       # F0: referans gelir (UEVM × fiyat) — PTF rejiminde bilgi satırı (nakit merceğinde toplanmaz)
KOD_KAYIP = "dengesizlik_kaybi"            # F0 (C2): referansa göre kayıp = UEVM×PTF − (pozisyon×PTF + EDT)
REJIMLER = ("ptf", "yekdem", "sabit", "ppa", "lisanssiz")
KOD_GELIR_RESMI = "satis_geliri_resmi"
TARIFE_ETIKET = {"sabit": "sabit fiyat", "ptf": "PTF endeksli", "cok_zamanli": "çok zamanlı", "yekdem": "YEKDEM"}
PROGRAM_ETIKET = {"bildirilen": "bildirilen KGÜP", "oneri": "PVQuant önerisi", "karisik": "bildirilen KGÜP ve PVQuant önerisi", "yok": "program yok"}
DENGEDE_PCT = 0.5   # |sapma| / program bu yüzdenin altındaysa «dengede» etiketi (yalnız etiket; hesap değil)
NOT_GELIR = ("Satış geliri santral ayarlarındaki tarifeyle gerçekleşen üretimin çarpımıdır; fatura ya da EPİAŞ uzlaştırma sonucu değildir. "
             "Uzlaştırma kalemleri (dengesizlik, KGÜP sapma tutarı) bu tutara dâhil değildir.")
NOT_TARIFE_YOK = "Santral ayarlarında satış tarifesi girilmediğinden gelir piyasa fiyatı (PTF) varsayımıyla hesaplandı; senaryo niteliğindedir."
NOT_RESMI_AY = "Resmî karşılık aylık EPİAŞ bildiriminden alınır; gün, hafta, çeyrek ve yıl dönemlerinde yalnız PVQuant hesabı gösterilir (ay dönemini seçin)."
NOT_BILDIRIM_YOK = "Bu dönem için EPİAŞ bildirimi yüklenmedi; Mutabakat sayfasından yüklendiğinde hesaplanan tutar ile bildirilen tutar karşılaştırılır."
NOT_RESMI_SERBEST = "Serbest satışta (ikili anlaşma / GÖP) enerji satış tutarı EPİAŞ uzlaştırma bildiriminin bir kalemiyle birebir eşleşmez; resmî karşılaştırma yapılmaz."


def _tz(plant: dict) -> str:
    return plant.get("tz") or fn.IST_AD


def donem(plant: dict, kod: str | None, bugun: date | None = None) -> dict:
    """Dönem kodu → finans.donem_cozumle (santral yerel günü)."""
    return fn.donem_cozumle(kod, bugun, tz=_tz(plant))


# ---------------- pencere ----------------
def pencere_gun(donem: dict, son_olcum_utc: datetime | None, simdi_utc: datetime | None = None) -> int:
    """dengesizlik_service.program_df penceresi son geçerli SCADA saatinden geriye `gun` gün, bildirilen_serisi bugünden geriye `gun` gün sayar;
    ikisi de dönemin başını kapsasın diye gün sayısı en geç olan referanstan dönemin başına kadar (+2 pay)."""
    simdi = simdi_utc or datetime.now(timezone.utc)
    ref = max([t for t in (son_olcum_utc, simdi) if t is not None])
    return max(1, math.ceil((ref - donem["bas_utc"]).total_seconds() / 86400) + 2)


def son_olcum_zamani(tenant_id, plant_id) -> datetime | None:
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import istek_onbellegi as io_
    on = io_.on_okuma_satiri(tenant_id, plant_id)   # Paket 8 (D10): portföy isteğinde bütün santrallerin son ölçüm saati tek sorguyla okunur
    if on is not None and "son_olcum" in on:
        z = on["son_olcum"]
    else:
        sql = f"SELECT max(ts_utc) FROM scada_hourly WHERE plant_id = :p AND {_ks.sql_kosulu('uzlastirma')}"
        rows = io_.toplu_satirlar("fe.son_olcum_zamani", tenant_id, plant_id, sql, {"p": plant_id})   # F2_01: portföy isteğinde tek ifade
        if rows is not None:
            z = rows[0][0] if rows else None
        else:
            with tenant_baglami(tenant_id) as s:
                z = s.execute(text(sql), {"p": plant_id}).scalar()
    return z.astimezone(timezone.utc) if z is not None else None


def toplu_on_okuma(tenant_id, plants: list[dict], donem_kodu: str | None = None) -> bool:
    """Paket 8 (D10): portföy finans isteği başında BÜTÜN santraller için TEK sorgu — santral başına son geçerli ölçüm saati ve «bu santralın şu
    tabloda hiç satırı var mı» bilgisi (olay, müşteri KGÜP'ü, EPİAŞ bildirimi, saatlik uzlaştırma detayı, sayaç, dönemin kayıtlı finans sonucu).
    Aynı kiracı bağlamında (RLS) okunur: yalnız bu kuruluşun görebildiği satırlar sayılır. Sonuç istek geneli katmanda tutulur; satırı olmayan
    santralda ilgili okuma sorgusu atlanır ve fonksiyon kendi «satır yok» sonucunu verir. Hata olursa (ör. göç öncesi şema) ön okuma YAPILMAZ,
    her okuma eskisi gibi kendi sorgusunu çalıştırır. Ortak katman kapalıysa (kapatma anahtarı) etkisizdir. Dönüş: ön okuma yazıldı mı."""
    import os

    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import istek_onbellegi as io_
    if os.environ.get("PVQ_TOPLU_ON_OKUMA", "1") == "0" or not plants:
        return False
    kod = str(donem_kodu).strip().upper() if donem_kodu else None
    try:
        with tenant_baglami(tenant_id) as s:
            rows = s.execute(text(
                "SELECT CAST(p.id AS text) AS pid, "
                f"(SELECT max(ts_utc) FROM scada_hourly s WHERE s.plant_id = p.id AND {_ks.sql_kosulu('uzlastirma', 's')}) AS son_olcum, "
                "EXISTS (SELECT 1 FROM olay o WHERE o.plant_id = p.id) AS olay, "
                "EXISTS (SELECT 1 FROM kgup_surum k WHERE k.plant_id = p.id AND k.kaynak = 'musteri') AS kgup_musteri, "
                "EXISTS (SELECT 1 FROM uzlastirma_bildirimi b WHERE b.plant_id = p.id) AS uzl_bildirim, "
                "EXISTS (SELECT 1 FROM uzlastirma_saatlik u WHERE u.plant_id = p.id) AS uzl_saatlik, "
                "EXISTS (SELECT 1 FROM sayac_saatlik y WHERE y.plant_id = p.id) AS sayac, "
                "EXISTS (SELECT 1 FROM finansal_etki_sonuc f WHERE f.plant_id = p.id AND f.donem_kodu = :k) AS fe_sonuc "
                "FROM unnest(CAST(:ids AS uuid[])) AS p(id)"), {"ids": [str(p["id"]) for p in plants], "k": kod or ""}).mappings().all()
    except Exception:   # noqa: BLE001 — ön okuma bir hızlandırmadır; okunamazsa hesap eski yoldan yapılır
        return False
    io_.on_okuma_yaz(tenant_id, {r["pid"]: {"son_olcum": r["son_olcum"], "olay": bool(r["olay"]), "kgup_musteri": bool(r["kgup_musteri"]),
                                            "uzl_bildirim": bool(r["uzl_bildirim"]), "uzl_saatlik": bool(r["uzl_saatlik"]), "sayac": bool(r["sayac"]),
                                            **({"fe_sonuc:" + kod: bool(r["fe_sonuc"])} if kod else {})} for r in rows})
    return True


from pvquant.services import istek_onbellegi as _io


def _okuma_istegi(f):
    """Paket 8 (D10): salt okuma hesabı — gövde boyunca istek kapsamı (aynı okuma ve eşdeğer saatlik hesap bir kez) ve TEK kiracı okuma oturumu
    (`db.okuma_kapsami`; RLS bağlamı her işlem başında yeniden kurulur). Hesap, formül ve çıktı değişmez; yalnız tekrar azalır.
    İlk konumsal argüman kiracı kimliğidir. Dıştan açık bir kapsam varsa o sahiptir (iç içe yeni oturum açılmaz)."""
    import functools

    from pvquant.db import okuma_kapsami

    @functools.wraps(f)
    def w(tenant_id, *a, **k):
        with _io.kapsam(), okuma_kapsami(tenant_id):
            return f(tenant_id, *a, **k)
    return w


@_io.tekille("fe.girdiler", lambda tenant_id, plant, donem, uretim=None, itibariyle=None: (str(tenant_id), str(plant.get("id")), str(donem.get("kod")), str(donem.get("bas_utc")), str(donem.get("bit_utc")), uretim, str(itibariyle)))   # 07.12 İ-6
def girdiler(tenant_id, plant: dict, donem: dict, uretim: str | None = None, itibariyle: datetime | None = None) -> dict:
    """Dönemin tek girdi kümesi: dengesizlik_service._girdiler ile aynı program/gerçekleşen/fiyat/bildirilen/pozisyon, dönemin saat kümesine kırpılmış.
    df: ts_utc indeksli, izgaraya yeniden dizilmiş (ölçüm olmayan saat NaN).
    v2.601 (F4-G): `itibariyle` → fiyat o andaki sürümden (piyasa_fiyat_surum; M6); ölçüm künyesi (saat, son geliş) girdi referansı için okunur."""
    izgara = fn.saat_kumesi(donem)
    gun = pencere_gun(donem, son_olcum_zamani(tenant_id, plant["id"]))
    g = ds._girdiler(tenant_id, plant, gun, uretim)   # aynı paketin girdi paketleyicisi; formül yok
    df = g["df"]
    if df is not None and not df.empty:
        df = df.set_index("ts_utc").sort_index()
        df = df[~df.index.duplicated(keep="last")].reindex(izgara)
    else:
        df = pd.DataFrame(index=izgara, columns=["gercek_kw", "kgup_kw", "naif_kw", "uretim_kaynak", "cekis_kw"])
    sec, sec_hata = _program_secimi(tenant_id, plant, izgara)   # v2.601: Faz 1 program kuralı seçimi BİR kez okunur (öneri tamamlama + girdi referansı)
    df = _oneri_tamamla(tenant_id, plant, df, izgara, sec)
    bil = g["bildirilen_mwh"]
    bil = bil.reindex(izgara).astype(float) if bil is not None and len(bil) else None
    from pvquant.services import piyasa_service
    fiyat = piyasa_service.fiyatlar(izgara, itibariyle=itibariyle) if itibariyle else piyasa_service.fiyatlar(izgara)   # dönemin bütün saatleri (ölçüm saatleriyle sınırlı _girdiler çerçevesi yerine); eksik saat «senaryo» kaynaklı
    return {"donem": donem, "izgara": izgara, "df": df, "bildirilen": bil, "fiyat": fiyat, "pozisyon": g["pozisyon"], "uretim": g["uretim"],
            "segment": g["segment"], "pj": g["pj"], "kat": g["kat"], "ariza_sayisi": g["ariza_sayisi"], "luy_istisna": g["luy_istisna"], "pencere_gun": gun,
            "itibariyle": itibariyle, "olcum_kunye": _olcum_kunyesi(tenant_id, plant["id"], izgara, g["uretim"]), "program_sec": sec, "program_sec_hata": sec_hata}


def _program_secimi(tenant_id, plant: dict, izgara: pd.DatetimeIndex) -> tuple[pd.DataFrame | None, str | None]:
    """Faz 1 program kuralı seçicisi (bagimsiz_dogrulama_service.kosu_sec 'program': bir gün önce 15:30 kesimi, geriye bakışlı/elle koşu dışı) —
    dönemin seçilen koşu satırları; arşiv okunamazsa (None, hata adı). Hesap değişmez; yalnız okuma."""
    if len(izgara) == 0:
        return None, None
    from pvquant.services import bagimsiz_dogrulama_service as bd
    try:
        tahmin, _ = bd.tahmin_oku(tenant_id, plant["id"], izgara[0].to_pydatetime(), (izgara[-1] + pd.Timedelta(hours=1)).to_pydatetime())
        sec = bd.kosu_sec(tahmin, "program", _tz(plant))
    except Exception as ex:
        return None, f"{type(ex).__name__}"
    return (None if sec is None or sec.empty else sec), None


def _olcum_kunyesi(tenant_id, plant_id, izgara: pd.DatetimeIndex, uretim: str | None = None) -> dict:
    """v2.601 (F4-G): dönemdeki ölçüm satırlarının künyesi — SCADA: uzlaştırmaya uygun satır sayısı, son geliş (alinma_zamani; partisiz NULL), kaynak kümesi;
    sayaç girdisinde (`uretim='sayac'`) ayrıca sayaç satırı sayısı ve son geliş (saatlik seri sayaçtan kurulur; SCADA satırı saat kümesini verir)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    if len(izgara) == 0:
        return {"tablo": "scada_hourly", "saat": 0, "son_alinma": None, "kaynaklar": [], "sayac": None}
    prm = {"p": plant_id, "a": izgara[0].to_pydatetime(), "b": izgara[-1].to_pydatetime()}
    from pvquant.services import istek_onbellegi as io_
    sql_scada = (f"SELECT count(*), max(alinma_zamani), array_agg(DISTINCT COALESCE(kaynak, 'bilinmiyor')) FROM scada_hourly "
                 f"WHERE plant_id = :p AND ts_utc >= :a AND ts_utc <= :b AND {_ks.sql_kosulu('uzlastirma')}")
    sql_sayac = "SELECT count(*), max(guncelleme), array_agg(DISTINCT kaynak) FROM sayac_saatlik WHERE plant_id = :p AND ts_utc >= :a AND ts_utc <= :b"
    # F2_01: portföy isteğinde künye sayımları bütün santraller için tek ifadede (toplama sorgusu santral başına her zaman tek satır döner)
    t_scada = io_.toplu_satirlar("fe.olcum_kunyesi.scada", tenant_id, plant_id, sql_scada, prm)
    t_sayac = io_.toplu_satirlar("fe.olcum_kunyesi.sayac", tenant_id, plant_id, sql_sayac, prm) if (uretim == "sayac" and t_scada) else None
    sayac = None
    if t_scada and (uretim != "sayac" or t_sayac):
        r = t_scada[0]
        if uretim == "sayac":
            q = t_sayac[0]
            sayac = {"saat": int(q[0] or 0), "son_alinma": (q[1].isoformat(timespec="seconds") if q and q[1] else None), "kaynaklar": sorted(q[2] or [])}
    else:
        with tenant_baglami(tenant_id) as s:
            r = s.execute(text(sql_scada), prm).first()
            if uretim == "sayac":   # sayaç satırı: son geliş = guncelleme (yükleme/çekim zamanı), kaynak kümesi (osos/mass/epys/elle)
                q = s.execute(text(sql_sayac), prm).first()
                sayac = {"saat": int(q[0] or 0), "son_alinma": (q[1].isoformat(timespec="seconds") if q and q[1] else None), "kaynaklar": sorted(q[2] or [])}
    return {"tablo": "scada_hourly", "saat": int(r[0] or 0), "son_alinma": (r[1].isoformat(timespec="seconds") if r and r[1] else None),
            "kaynaklar": sorted(r[2] or []), "sayac": sayac}


def _seri_sha16(seri) -> str:
    """Saatlik serinin içerik damgası (saat → 1e-6 yuvarlanmış değer; NaN «null»)."""
    import hashlib
    if seri is None or len(seri) == 0:
        return hashlib.sha256(b"[]").hexdigest()[:16]
    satirlar = [(pd.Timestamp(t).isoformat(), (None if pd.isna(v) else round(float(v), 6))) for t, v in seri.sort_index().items()]
    return hashlib.sha256(repr(satirlar).encode("utf-8")).hexdigest()[:16]


def _sozluk_sha16(nesne) -> str:
    import hashlib
    import json
    return hashlib.sha256(json.dumps(nesne, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:16]


def girdi_referanslari(tenant_id, plant: dict, g: dict, u: dict, fo: dict) -> dict:
    """v2.601 (F4-G): sonucun HANGİ girdilerle hesaplandığı — yeniden üretim ve «değişti mi?» için. Formül yok; yalnız damga ve künye.
    program.kosular: Faz 1 program kuralı seçicisinin (bagimsiz_dogrulama_service.kosu_sec 'program') dönemde seçtiği koşu kimlikleri (okunamazsa boş + not)."""
    from pvquant.services import piyasa_service
    df = g["df"]
    prog, _ = program_serisi(df, g["bildirilen"], g["izgara"])
    gercek = pd.to_numeric(df["gercek_kw"], errors="coerce") if "gercek_kw" in df.columns else pd.Series(np.nan, index=g["izgara"])
    sec = g.get("program_sec"); kosu_notu = f"koşu listesi okunamadı: {g['program_sec_hata']}" if g.get("program_sec_hata") else None
    kosular = sorted({str(x) for x in sec["run_id"].dropna().unique()}) if sec is not None and "run_id" in sec.columns else []
    fiyat_sha = piyasa_service.fiyat_sha16(g["fiyat"])
    ayar = {"tarife": (g["pj"] or {}).get("tarife"), "segment": g["segment"], "kat": g["kat"], "pozisyon": g["pozisyon"], "luy_istisna": g["luy_istisna"],
            "ariza_sayisi": g["ariza_sayisi"], "uretim": g["uretim"]}
    ref = {"olcum": {**g.get("olcum_kunye", {}), "sha16": _seri_sha16(gercek), "sinir": u["gerceklesen"].get("sinir")},
           "program": {"sha16": _seri_sha16(prog), "kaynak": u["planlanan"].get("kaynak"), "bildirilen_saat": u["planlanan"].get("bildirilen_saat"),
                       "oneri_saat": u["planlanan"].get("oneri_saat"), "tamamlanan_saat": u["planlanan"].get("tamamlanan_saat"), "kosular": kosular, "not": kosu_notu},
           "fiyat": {"sha16": fiyat_sha, "itibariyle": (g["itibariyle"].isoformat(timespec="seconds") if g.get("itibariyle") else None),
                     "epias_saat": int(fo.get("epias_saat") or 0), "senaryo_saat": int(fo.get("senaryo_saat") or 0)},
           "ayar_sha16": _sozluk_sha16(ayar),
           "sozlukler": {"fem": SURUM, "finans": fn.SOZLUK_SURUMU, "kalite": _ks.SOZLUK_SURUMU, **_kss.meta_damgasi()}}   # fem: derleme sürümü (düzeltme sonrası sha değişir)
    ref["sha16"] = _sozluk_sha16({"olcum": ref["olcum"]["sha16"], "program": ref["program"]["sha16"], "fiyat": fiyat_sha, "ayar": ref["ayar_sha16"],
                                  "sozlukler": ref["sozlukler"], "donem": {k: str(v) for k, v in g["donem"].items() if k not in fn.DONEM_EK_ALANLAR}})   # T4.5-C: takvim ek alanları özete girmez (geçmiş kayıtların özeti değişmez)
    return ref


HESAP_DURUMLARI = ("tam", "kismi", "senaryo", "hesaplanamadi")
CIKTI_SURUMU = "1.2"   # sonuç JSON biçimi: 1.0 = v2.583 (Faz 2); 1.1 = v2.601 meta.girdi / hesap_durumu; 1.2 = F0 (02.12.2026) mercekler/rejim/uyarilar (K1)


def hesap_durumu(u: dict, fo: dict, senaryo: dict | None) -> str:
    """v2.601 (F4-G): tam = bütün beklenen saatler ölçülü ve EPİAŞ fiyatlı; kismi = ölçüm ya da fiyat eksik (senaryo saat / yön varsayımı);
    senaryo = pozisyon senaryosu ya da fiyatın tamamı senaryo; hesaplanamadi = ölçüm yok."""
    ger = u.get("gerceklesen") or {}
    # Paket 6 (F-12): hesap durumu DÖNEM takvimine göredir (değişmedi) — süren dönem, tamamlanan saatlerin hepsi ölçülü olsa da «kismi» kalır;
    # `beklenen_saat` artık yalnız tamamlanan saatleri sayar, bu yüzden burada dönem saati kullanılır (eski kayıtta alan yok → beklenen_saat).
    saat = int(ger.get("saat") or 0); beklenen = int(ger.get("donem_saat") or ger.get("beklenen_saat") or 0)
    sen = int(fo.get("senaryo_saat") or 0); ep = int(fo.get("epias_saat") or 0); yon_v = int(fo.get("yon_varsayilan_saat") or 0)
    yon_e = int(fo.get("yon_eksik_saat") or 0); hy = int(u.get("hesaplanamayan_saat") or 0)   # Faz 9 F9-D02 (Ç-21): yön eksik / hesaplanamayan saat «tam» değildir
    if saat == 0:
        return "hesaplanamadi"
    if senaryo or (sen > 0 and ep == 0):
        return "senaryo"
    if saat < beklenen or sen > 0 or yon_v > 0 or yon_e > 0 or hy > 0:
        return "kismi"
    return "tam"


def _oneri_tamamla(tenant_id, plant: dict, df: pd.DataFrame, izgara: pd.DatetimeIndex, sec: pd.DataFrame | None = None) -> pd.DataFrame:
    """program_df öneriyi yalnız geçerli SCADA satırı olan saatlere kurar; «planlanan üretim» ölçüme bağlı olmasın diye ölçümsüz saatlerin önerisi
    Faz 1 program kuralı seçicisinden (bagimsiz_dogrulama_service.kosu_sec 'program': bir gün önce 15:30 kesimi, geriye bakışlı/elle koşu dışı)
    tamamlanır ve `program_tamamlanan` sütunuyla işaretlenir. Hesap değişmez; yalnız eksik saatin programı okunur."""
    df = df.copy()
    df["program_tamamlanan"] = False
    eksik = df["kgup_kw"].isna() if "kgup_kw" in df.columns else pd.Series(True, index=izgara)
    if not eksik.any():
        return df
    if sec is None:
        sec, _ = _program_secimi(tenant_id, plant, izgara)   # doğrudan çağrıda (testler) seçim burada okunur
    if sec is None or sec.empty:
        return df
    p50 = pd.to_numeric(sec.set_index(pd.to_datetime(sec["ts_utc"], utc=True))["p50_kw"], errors="coerce")
    p50 = p50[~p50.index.duplicated(keep="last")].reindex(izgara)
    dolacak = eksik & p50.notna()
    if "kgup_kw" not in df.columns:
        df["kgup_kw"] = np.nan
    df.loc[dolacak, "kgup_kw"] = p50[dolacak].astype(float).values
    df.loc[dolacak, "program_tamamlanan"] = True
    return df


# ---------------- program ve üretim (saf) ----------------
def program_serisi(df: pd.DataFrame, bildirilen: pd.Series | None, izgara: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    """SAF. dengesizlik_service.saatlik_hesap ile AYNI kural: bildirilen KGÜP (MWh) varsa o, yoksa öneri (kgup_kw/1000). Döner (program_mwh, kaynak)."""
    oneri = pd.to_numeric(df["kgup_kw"], errors="coerce").reindex(izgara).astype(float) / 1000.0 if "kgup_kw" in df.columns else pd.Series(np.nan, index=izgara)
    if bildirilen is not None and len(bildirilen):
        b = bildirilen.reindex(izgara).astype(float)
        prog = b.where(b.notna(), oneri)
        kaynak = pd.Series(np.where(b.notna(), "bildirilen", np.where(oneri.notna(), "oneri", None)), index=izgara, dtype=object)
    else:
        prog = oneri; kaynak = pd.Series(np.where(oneri.notna(), "oneri", None), index=izgara, dtype=object)
    return prog, kaynak


def _mwh(s: pd.Series) -> float | None:
    v = pd.to_numeric(s, errors="coerce")
    return None if v.notna().sum() == 0 else round(float(v.sum()), 3)


def uretim_ozeti_saf(donem: dict, izgara: pd.DatetimeIndex, df: pd.DataFrame, bildirilen: pd.Series | None, uretim_secim: str = "scada",
                     olcum_dokum: dict | None = None, kapasite_kwp: float | None = None, simdi=None) -> dict:
    """SAF. Planlanan (program), gerçekleşen, gün öncesi tahmin, sapma — hepsi aynı saat kümesinden. Sapma yalnız program ve ölçüm birlikte olan
    (ortak) saatlerde: gerçek − program (artı = fazla üretim; EDM işaretiyle aynı). Eksik saat 0 sayılmaz."""
    prog, kaynak = program_serisi(df, bildirilen, izgara)
    ger_kw = pd.to_numeric(df["gercek_kw"], errors="coerce").reindex(izgara).astype(float) if "gercek_kw" in df.columns else pd.Series(np.nan, index=izgara)
    ger = ger_kw / 1000.0
    # Paket 6 (F-12/F-15): dönem takvimi ↔ tamamlanmış ölçüm saati. `simdi` verilirse (süren dönem) saatin başı şimdiden ilerideyse o saatteki
    # değer ölçüm sayılmaz (NaN); henüz tamamlanmamış ölçümsüz saat «eksik» değil «henüz beklenmiyor»dur. Program ve tahmin serilerine DOKUNULMAZ
    # (gelecek program saati programdır; ölçümle karıştırılmaz). `simdi=None` → ayrım yok (kapalı dönem, eski davranış).
    bekleniyor = pd.Series(False, index=izgara); n_ileri = 0
    if simdi is not None and len(izgara):
        _t = pd.Timestamp(simdi); _t = _t.tz_localize("UTC") if _t.tzinfo is None else _t.tz_convert("UTC")
        _ileride = pd.Series(izgara > _t, index=izgara)
        n_ileri = int((_ileride & ger.notna()).sum())
        ger = ger.where(~_ileride)
        bekleniyor = ger.isna() & pd.Series((izgara + pd.Timedelta(hours=1)) > _t, index=izgara)
    n_bekleniyor = int(bekleniyor.sum()); n_beklenen = int(len(izgara) - n_bekleniyor)
    oneri = pd.to_numeric(df["kgup_kw"], errors="coerce").reindex(izgara).astype(float) / 1000.0 if "kgup_kw" in df.columns else pd.Series(np.nan, index=izgara)
    ortak = prog.notna() & ger.notna()
    n_bil, n_on = int((kaynak == "bildirilen").sum()), int((kaynak == "oneri").sum())
    tamamlanan = int(df["program_tamamlanan"].reindex(izgara).fillna(False).astype(bool).sum()) if "program_tamamlanan" in df.columns else 0
    prog_etiket = "yok" if (n_bil + n_on) == 0 else "bildirilen" if n_on == 0 else "oneri" if n_bil == 0 else "karisik"
    uk = df["uretim_kaynak"].reindex(izgara) if "uretim_kaynak" in df.columns else pd.Series(None, index=izgara, dtype=object)
    uk = uk.where(ger.notna(), None)
    sinir_kod, sinir_etiket = fn_sinir(uretim_secim, uk)
    if uretim_secim != "sayac" and olcum_dokum and olcum_dokum.get("veri_kaynagi") == "epias":   # G1 (C-3/D-8): EPİAŞ satırları «SCADA» değildir
        from pvquant.services import olcum_uygunluk_service as _ou
        sinir_kod, sinir_etiket = _ou.SINIR["epias"]
    # F3 kabul düzeltmesi (02.12.2026): gerçekleşen serinin FİİLİ kaynağı — santral ayarı («SCADA ölçümü») ile karıştırılmaz; künye ve veri kaynağı paneli bunu basar
    say = {str(k): int(v) for k, v in uk.dropna().value_counts().items()}
    sayac_saat = sum(v for k, v in say.items() if str(k).startswith("sayac")); scada_saat = sum(v for k, v in say.items() if not str(k).startswith("sayac"))
    if sayac_saat and scada_saat:
        kaynak_kod = "karisik"; kaynak_etiket = f"sayaç dosyası ({sayac_saat} saat) + {'EPİAŞ Şeffaflık' if (olcum_dokum or {}).get('veri_kaynagi') == 'epias' else 'SCADA'} ({scada_saat} saat)"
    elif sayac_saat:
        kaynak_kod = "sayac"; kaynak_etiket = "sayaç dosyası (yüklenen; uzlaştırmaya esas UEVM ile aynı olduğu doğrulanmaz)"
    elif (olcum_dokum or {}).get("veri_kaynagi") == "epias":
        kaynak_kod = "epias"; kaynak_etiket = "EPİAŞ Şeffaflık gerçekleşen üretim (kamuya açık; uzlaştırmaya esas; SCADA değil)"
    elif ger.notna().any():
        kaynak_kod = "scada"; kaynak_etiket = "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)"
    else:
        kaynak_kod = "yok"; kaynak_etiket = "ölçüm yok"
    sapma = None; pct = None; yon = None
    if ortak.any():
        p_o, g_o = float(prog[ortak].sum()), float(ger[ortak].sum())
        sapma = round(g_o - p_o, 3)
        pct = round(100.0 * (g_o - p_o) / p_o, 2) if p_o > 1e-9 else None
        yon = None if pct is None else ("dengede" if abs(pct) < DENGEDE_PCT else "fazla" if pct > 0 else "eksik")
    tahmin_sapma = None
    ortak_t = oneri.notna() & ger.notna()
    if ortak_t.any():
        tahmin_sapma = round(float(ger[ortak_t].sum() - oneri[ortak_t].sum()), 3)
    out = {"donem": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in donem.items()},
           "planlanan": {"mwh": _mwh(prog), "saat": int(prog.notna().sum()), "kaynak": prog_etiket, "kaynak_etiket": PROGRAM_ETIKET[prog_etiket],
                         "bildirilen_saat": n_bil, "oneri_saat": n_on, "yok_saat": int(len(izgara) - n_bil - n_on), "tamamlanan_saat": tamamlanan},
           "gerceklesen": {"mwh": _mwh(ger), "saat": int(ger.notna().sum()), "beklenen_saat": n_beklenen, "donem_saat": int(len(izgara)),
                           "bekleniyor_saat": n_bekleniyor, "ileri_tarihli_saat": n_ileri, "secim": uretim_secim,
                           "secim_etiket": ds.URETIM_SECENEKLERI.get(uretim_secim, uretim_secim), "sinir": sinir_kod, "sinir_etiket": sinir_etiket,
                           "kaynak_kod": kaynak_kod, "kaynak_etiket": kaynak_etiket, "ayar_etiketi": ds.URETIM_SECENEKLERI.get(uretim_secim, uretim_secim),   # F3: fiilî kaynak ↔ santral ayarı
                           "kaynak_saat": {str(k): int(v) for k, v in uk.dropna().value_counts().items()}, "kapsama": olcum_dokum},
           "tahmin": {"mwh": _mwh(oneri), "saat": int(oneri.notna().sum()), "etiket": "gün öncesi tahmin (P50)"},
           "sapma": {"mwh": sapma, "pct": pct, "yon": yon, "ortak_saat": int(ortak.sum()), "etiket": "gerçekleşen − program (artı = fazla üretim)",
                     "tahmine_gore_mwh": tahmin_sapma, "tahmin_ortak_saat": int(ortak_t.sum()),
                     # K8.4 (19.12.2026): farkın GERÇEK saat kümesi sunucudan — web türetmez. ortak = program ∧ ölçüm; ölçüm NaN = eksik (0 değil);
                     # ölçülen 0 kW ölçümdür (ortak kümeye girer). Toplamlar yalnız ilgili saatlerde; küme boşsa None (uydurma yok).
                     "ortak_program_mwh": _mwh(prog[ortak]), "ortak_olculen_mwh": _mwh(ger[ortak]),
                     "olcumsuz_program_mwh": _mwh(prog[prog.notna() & ger.isna()]), "programsiz_olculen_mwh": _mwh(ger[ger.notna() & prog.isna()]),
                     "saat_kumesi": {"ortak": int(ortak.sum()), "planlanan": int(prog.notna().sum()), "olculen": int(ger.notna().sum()),
                                     "program_olcumsuz": int((prog.notna() & ger.isna()).sum()), "olculen_programsiz": int((ger.notna() & prog.isna()).sum()),
                                     "izgara": int(len(izgara))}},
           "kapasite_kwp": kapasite_kwp, "surum": SURUM, "sozluk_surumu": fn.SOZLUK_SURUMU, "notlar": []}
    if ortak.sum() < ger.notna().sum():
        out["notlar"].append(f"Sapma {int(ortak.sum())} ortak saatte hesaplandı; {int(ger.notna().sum() - ortak.sum())} ölçüm saatinde program yok.")
    if ger.notna().sum() < n_beklenen:
        out["notlar"].append(f"{int(n_beklenen - ger.notna().sum())} saatte ölçüm yok; bu saatler 0 sayılmadı, toplamlara girmedi.")
    if n_bekleniyor:
        out["notlar"].append(f"Dönemin {n_bekleniyor} saati henüz tamamlanmadı; bu saatler eksik sayılmadı.")
    if n_ileri:
        out["notlar"].append(f"{n_ileri} saatte ölçüm zamanı gelecekte; bu satırlar ölçüm sayılmadı.")
    if n_bil and n_on:
        out["notlar"].append(f"Program {n_bil} saatte bildirilen KGÜP, {n_on} saatte PVQuant önerisinden kuruldu.")
    if tamamlanan:
        out["notlar"].append(f"{tamamlanan} ölçümsüz saatin programı tahmin arşivinden aynı kesim kuralıyla (bir gün önce 15:30) okundu.")
    return out


def fn_sinir(uretim_secim: str, uretim_kaynak: pd.Series) -> tuple[str, str]:
    """Ölçüm sınırı etiketi: sayaç seçili ve sayaç saati varsa bağlantı noktası net; yoksa tesis brüt AC (SCADA). Karışıksa ikisi de yazılır."""
    from pvquant.services import olcum_uygunluk_service as ou
    sayac = int(uretim_kaynak.isin(["sayac_olculmus", "sayac_tahmini"]).sum()) if uretim_kaynak is not None else 0
    scada = int((uretim_kaynak == "scada").sum()) if uretim_kaynak is not None else 0
    if uretim_secim == "sayac" and sayac and not scada:
        return ou.SINIR["sayac"]
    if uretim_secim == "sayac" and sayac and scada:
        return "karisik", f"{ou.SINIR['sayac'][1]} ({sayac} saat) ve {ou.SINIR['scada'][1]} ({scada} saat)"
    return ou.SINIR["scada"]


def uretim_ozeti(tenant_id, plant: dict, donem_kodu: str | None, uretim: str | None = None, bugun: date | None = None, girdi: dict | None = None) -> dict:
    """DB: dönem için üretim ve program özeti (girdi verilirse yeniden okumaz)."""
    from pvquant.services import olcum_uygunluk_service as ou
    g = girdi or girdiler(tenant_id, plant, donem(plant, donem_kodu, bugun), uretim)
    kaynak = "sayac" if g["uretim"] == "sayac" else "scada"
    try:
        _, dok = ou.saat_durumlari(tenant_id, plant, g["donem"]["bas_utc"], g["donem"]["bit_utc"], kaynak, **({} if bugun is None else {"ayir": False}))
    except Exception:   # ölçüm uygunluğu okunamazsa özet kapsamasız iner (sayı uydurulmaz)
        dok = None
    # Paket 6 (F-12): şimdiki an yalnız GERÇEK zamanda çalışırken kullanılır; `bugun` verilmişse (sınama / geçmiş tarihli yeniden hesap) saat içi
    # an bilinmez → ayrım yapılmaz. Ölçüm dökümü (dok) aynı kuralı izler ki iki sayım çelişmesin.
    simdi = datetime.now(timezone.utc) if bugun is None else None
    out = uretim_ozeti_saf(g["donem"], g["izgara"], g["df"], g["bildirilen"], g["uretim"], dok, plant.get("capacity_kwp"), simdi=simdi)
    out["plant_id"] = str(plant["id"]); out["santral"] = plant.get("name"); out["segment"] = g["segment"]; out["pencere_gun"] = g["pencere_gun"]
    return out


# ---------------- F0 (K1): rejim, dengesizlik sorumlusu, mercekler ----------------
def rejim(tarife: dict | None, segment: str | None) -> str:
    """SAF. Gelir tabanı rejimi (C3): lisanssız segment → lisanssiz; tarife tipi yekdem/sabit → aynı ad; cok_zamanli → ppa; ptf ya da tarife yok → ptf."""
    if segment and str(segment).startswith("lisanssiz"):
        return "lisanssiz"
    tip = (tarife or {}).get("tip")
    return {"yekdem": "yekdem", "sabit": "sabit", "cok_zamanli": "ppa", "ptf": "ptf"}.get(tip, "ptf")


def dengesizlik_sorumlusu(pj: dict | None, rej: str, segment: str | None, santral_tasir) -> dict:
    """SAF. Dengesizlik tutarını kim taşır? Piyasa katılımcısı PTF rejimi → santral (DUY m.110; lisanslı). YEKDEM / sabit / PPA / lisanssız →
    sözleşme ya da mevzuat PARAMETRESİ: params_json.dengesizlik_sorumlusu ∈ {santral, karsi_taraf}; beyan yoksa VARSAYILMAZ → «beyan_yok»
    (hesap santral varsayımıyla senaryo olarak sürer, uyarı yazılır). Segment tablosu «santral taşımaz» diyorsa (toplayıcı/GTŞ) → karsi_taraf."""
    if santral_tasir is False:
        return {"sorumlu": "karsi_taraf", "kaynak": "segment tablosu", "dogrulandi": True}
    if rej == "ptf" and segment and not str(segment).startswith("lisanssiz"):
        return {"sorumlu": "santral", "kaynak": "piyasa katılımcısı (PTF rejimi, DUY m.110)", "dogrulandi": True}
    beyan = str((pj or {}).get("dengesizlik_sorumlusu") or "").strip().lower()
    if beyan in ("santral", "karsi_taraf"):
        return {"sorumlu": beyan, "kaynak": "santral ayarı (beyan)", "dogrulandi": False}
    return {"sorumlu": "beyan_yok", "kaynak": "beyan yok — santral varsayımıyla senaryo", "dogrulandi": False}


def sozlesme_sorumlusu(tenant_id, plant: dict, tarih: date) -> dict | None:
    """Faz 3 tur 2 (03 §4.8 öncelik tablosu): o tarihte doğrulanmış sözleşme (santral→santral, dsg→santral, toplayici/gts→karsi_taraf) → yoksa ONAYLI
    DSG/toplayıcı üyeliği (DSG → santral, toplayıcı → karsi_taraf; nitelik «sözleşme tahmini») → yoksa None (beyan yolu sürer). Yalnız okur."""
    from pvquant.services import portfoy_varlik_service as _pv
    try:
        for z in _pv.sozlesmeler(tenant_id, plant_id=plant["id"], tarih=tarih):
            if z.get("dogrulama") == "dogrulandi" and z.get("onay_durumu", "onaylandi") == "onaylandi" and z.get("dengesizlik_sorumlusu"):
                e = {"santral": "santral", "dsg": "santral", "toplayici": "karsi_taraf", "gts": "karsi_taraf"}[z["dengesizlik_sorumlusu"]]
                return {"sorumlu": e, "kaynak": f"doğrulanmış sözleşme ({z['dengesizlik_sorumlusu']})", "dogrulandi": True, "nitelik": "hesaplanan"}
        for u in _pv.santralin_portfoyleri(tenant_id, plant["id"], tarih):
            if u.get("tur") in ("dsg", "toplayici") and u.get("onay_durumu", "bekliyor") == "onaylandi":
                return {"sorumlu": "santral" if u["tur"] == "dsg" else "karsi_taraf", "kaynak": f"onaylı {u['tur']} üyeliği (sözleşme yok)", "dogrulandi": False, "nitelik": "sozlesme_tahmini"}
    except Exception:   # noqa: BLE001 — portföy katmanı okunamazsa beyan yolu
        return None
    return None


@_io.tekille("fe.fem_sorumlu_kaynagi", lambda tenant_id: (str(tenant_id),), ortak=True)   # Paket 8 (D10): kiracı bayrağı santral başına yeniden okunmaz (anahtar kiracı)
def fem_sorumlu_kaynagi(tenant_id) -> str:
    """Kiracı bayrağı `tenants.fem_sorumlu_kaynagi` (beyan | uyelik); okunamazsa beyan (DK-1 varsayılanı)."""
    from sqlalchemy import text as _t

    from pvquant.db import sistem_baglami as _sb
    try:
        with _sb() as s:
            v = s.execute(_t("SELECT fem_sorumlu_kaynagi FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": str(tenant_id)}).scalar()
        return v if v in ("beyan", "uyelik") else "beyan"
    except Exception:   # noqa: BLE001 — sütun yoksa (göç öncesi) beyan
        return "beyan"


def sorumlu_kaynagi_uygula(tenant_id, plant: dict, g: dict, sorumlu: dict, bayrak: str | None = None) -> dict:
    """F-07: bayrak «beyan» (varsayılan) → `sorumlu` aynen (canlı davranış birebir). «uyelik» → sözleşme/üyelik önceliği varsa onu, yoksa aynen.
    Segment tablosunun «santral taşımaz» hükmü (toplayıcı/GTŞ segmenti) her durumda korunur."""
    bayrak = bayrak or fem_sorumlu_kaynagi(tenant_id)
    if bayrak != "uyelik" or sorumlu.get("kaynak") == "segment tablosu":
        return sorumlu
    try:
        bit = g["donem"]["bit"]; tarih = (bit - timedelta(days=1)) if isinstance(bit, date) else date.today()
    except Exception:   # noqa: BLE001
        tarih = date.today()
    oncelik = sozlesme_sorumlusu(tenant_id, plant, tarih)
    return {**oncelik, "bayrak": "uyelik", "beyan": sorumlu} if oncelik else {**sorumlu, "bayrak": "uyelik"}


def sorumlu_karsilastirma(tenant_id, donem_kodu: str | None = None, bugun: date | None = None, azami_hesap: int = 20) -> dict:
    """Faz 3 tur 2 P6 (ZR-25, 03 §4.8) — GÖLGE RAPOR, yalnız yönetici, YAZMAZ: her santral için beyan yolu sorumlusu ↔ sözleşme/onaylı üyelik önceliği
    (bayrak «uyelik» olsaydı). Farklı olanlarda iki bayrakla hafif özet hesaplanır ve nakit toplamları yan yana verilir (en çok `azami_hesap` santral;
    kalanı yalnız sorumlu farkı). Kiracı bayrağı değiştirilmez; canlı FEM tutarına dokunmaz."""
    from pvquant.db import tenant_baglami as _tb
    from sqlalchemy import text as _t
    bugun = bugun or date.today()
    with _tb(tenant_id) as s:
        plants = [dict(r._mapping) for r in s.execute(_t("SELECT id, name, capacity_kwp, tz, lat, lon, params_json FROM plants WHERE NOT archived ORDER BY name"))]
    dn = fn.donem_cozumle(donem_kodu, bugun, tz=fn.IST_AD)
    tarih = min(dn["bit"] - timedelta(days=1), bugun)
    bayrak = fem_sorumlu_kaynagi(tenant_id)
    satirlar = []; hesap = 0
    for p in plants:
        pj = p.get("params_json") or {}
        from pvquant.services.dengesizlik_service import segment_bilgisi as _sb
        sb = _sb(pj)
        rej = rejim(pj.get("tarife"), sb.get("segment"))
        beyan = dengesizlik_sorumlusu(pj, rej, sb.get("segment"), sb.get("santral_tasir"))
        oncelik = sozlesme_sorumlusu(tenant_id, p, tarih)
        fark = bool(oncelik) and oncelik.get("sorumlu") != beyan.get("sorumlu") and beyan.get("kaynak") != "segment tablosu"
        satir = {"plant_id": str(p["id"]), "ad": p["name"], "rejim": rej, "beyan": beyan, "uyelik_onceligi": oncelik, "fark": fark, "nakit": None}
        if fark and hesap < azami_hesap:
            try:
                plant = {**p, "id": str(p["id"]), "archived": False}
                a = ozet(tenant_id, plant, dn["kod"], None, bugun, hafif=True, sorumlu_bayragi="beyan")
                b = ozet(tenant_id, plant, dn["kod"], None, bugun, hafif=True, sorumlu_bayragi="uyelik")
                na = ((a.get("mercekler") or {}).get("nakit") or {}).get("toplam") or a.get("toplam") or {}
                nb = ((b.get("mercekler") or {}).get("nakit") or {}).get("toplam") or b.get("toplam") or {}
                satir["nakit"] = {"beyan_tl": na.get("tutar_tl"), "uyelik_tl": nb.get("tutar_tl"),
                                  "fark_tl": (round(float(nb["tutar_tl"]) - float(na["tutar_tl"]), 2) if na.get("tutar_tl") is not None and nb.get("tutar_tl") is not None else None),
                                  "sorumlu_beyan": ((a.get("mercekler") or {}).get("dengesizlik_sorumlusu") or {}).get("sorumlu"),
                                  "sorumlu_uyelik": ((b.get("mercekler") or {}).get("dengesizlik_sorumlusu") or {}).get("sorumlu")}
                hesap += 1
            except Exception as ex:   # noqa: BLE001 — bir santralin hesabı rapora engel değil
                satir["nakit"] = {"hata": f"{type(ex).__name__}: {ex}"}
        satirlar.append(satir)
    farkli = [x for x in satirlar if x["fark"]]
    return {"donem": {"kod": dn["kod"], "bas": dn["bas"].isoformat(), "bit": dn["bit"].isoformat()}, "bayrak": bayrak, "santral": len(satirlar), "farkli": len(farkli),
            "hesaplanan": hesap, "satirlar": satirlar, "yazma": "hayır — gölge rapor; kiracı bayrağı ve kayıtlı sonuçlar değişmez",
            "not": ("Kiracı bayrağı «beyan»: canlı FEM bugünkü gibi hesaplar; «uyelik» bayrağına geçiş ayrı karar ve yetki ister." if bayrak == "beyan" else
                    "Kiracı bayrağı «uyelik»: FEM sözleşme/onaylı üyelik önceliğini uygular; sütun beyan yolunu gösterir.")}


def mercekler_saf(pv: pd.DataFrame | None, gelir_uevm: fn.Bilesen, edt: fn.Bilesen, kupst: fn.Bilesen, rej: str, sorumlu: dict, izgara: pd.DatetimeIndex,
                  tarife: dict | None = None, plant: dict | None = None, senaryo_fiyat: bool = False) -> dict:
    """SAF (F0, K1). İki mercek, aynı saatlik çekirdekten (dengesizlik.saatlik):
    - nakit (C1): pozisyon × fiyat + EDT(+) − EDT(−) − KÜPST — EPYS kalemleriyle birebir; PTF rejiminde gelir satırı pozisyon × PTF olur
      (UEVM × PTF bilgi satırı), tarife rejimlerinde gelir UEVM × tarife kalır (tarife PTF'den bağımsız; EDT ayrı kalemdir) ve sorumlu beyanına bağlıdır.
    - performans (C2): UEVM × PTF (referans) − kayıp − KÜPST; kayıp = dengesizlik.saatlik «dengesizlik_maliyeti». Gelir(UEVM×PTF) ile brüt EDT
      asla aynı listede değildir (finans.toplam bekçisi). PTF rejiminde iki mercek aynı toplamı verir (kimlik).
    Döner {nakit: {bilesenler, toplam}, performans: {...}, varsayilan: 'nakit', gelir_nakit: Bilesen, kayip: Bilesen, gelir_uevm: Bilesen}."""
    n = len(izgara)
    bos = pv is None or pv.empty
    nit_poz = fn.Nitelik.SENARYO if senaryo_fiyat else fn.Nitelik.HESAPLANAN
    # pozisyon geliri
    if bos:
        gelir_poz = fn.Bilesen.eksik(KOD_GELIR, "Enerji satışı (pozisyon × PTF)", "Program ve ölçüm birlikte olan saat yok.", kaynak="pozisyon × PTF")
        kayip = fn.Bilesen.eksik(KOD_KAYIP, "Dengesizlik kaybı (referansa göre)", "Program ve ölçüm birlikte olan saat yok.", kaynak="dengesizlik.saatlik", toplanir=False)
    else:
        m = pv["durum"].eq("ok") | pv["durum"].eq("kupst_hesaplanamaz")   # yön eksik saat EDT NaN → kayıp NaN; pozisyon geliri yine hesaplanır
        poz_gelir = float((pv["pozisyon"] * pv["ptf"]).sum(skipna=True))
        gelir_poz = fn.Bilesen(KOD_GELIR, "Enerji satışı (pozisyon × PTF)", tutar_tl=fn.fem_isareti("dengesizlik.pozisyon_gelir_tl", poz_gelir), nitelik=nit_poz,
                               kaynak="pozisyon (program) × PTF — GÖP satışı; dengesizlik ayrı kalem (nakit merceği, C1)", kapsam_saat=int(pv["ptf"].notna().sum()),
                               beklenen_saat=n, taban="pozisyon_ptf")
        k_ser = pd.to_numeric(pv["dengesizlik_maliyeti"], errors="coerce")
        # F-24: hiçbir saatte kayıp belirlenemiyorsa 0,00 değil BOŞ (EDT ile aynı kural)
        k_kapsam = int(k_ser.notna().sum()); k_yon = int((~m).sum())
        if k_kapsam == 0:
            k_on = int(pv["on_hesap"].sum()) if "on_hesap" in pv.columns else 0   # K-1: 2027 saatlerinin kaybı ön hesaptır, bu satıra girmez
            kayip = fn.Bilesen.eksik(KOD_KAYIP, "Dengesizlik kaybı (referansa göre)",
                                     (f"Kesin kayıp yok: dönemin {k_on} saati 2027 teslim saatidir ({_oh.ETIKET})." if k_on and not k_yon
                                      else f"Kayıp hesaplanamadı: {k_yon} saatte sistem yönü yok."), kaynak="dengesizlik.saatlik", toplanir=False)
            kayip.kapsam_saat = 0; kayip.beklenen_saat = n; kayip.taban = "kayip"
        else:
            kayip = fn.Bilesen(KOD_KAYIP, "Dengesizlik kaybı (referansa göre)", tutar_tl=fn.fem_isareti("dengesizlik.kayip_tl", float(k_ser.sum(skipna=True))),
                               nitelik=(edt.nitelik if edt.nitelik != fn.Nitelik.EKSIK else nit_poz),
                               kaynak="UEVM×PTF − (pozisyon×PTF + EDT) = poz·(PTF − P(+)) + neg·(P(−) − PTF) (dengesizlik.saatlik)", kapsam_saat=k_kapsam,
                               beklenen_saat=n, kural_surumu=edt.kural_surumu, taban="kayip", toplanir=False,
                               notlar=["Performans merceği (C2): referans gelir UEVM × PTF'den düşülür; brüt EDT ile aynı toplama girmez."])
            if k_yon:
                kayip.notlar.append(f"{k_yon} saatte sistem yönü olmadığından kayıp hesaplanamadı.")
            if "on_hesap" in pv.columns and bool(pv["on_hesap"].any()):   # K-1
                kayip.notlar.append(f"2027 teslim saatlerinin ({int(pv['on_hesap'].sum())} saat) kaybı bu satırda yok ({_oh.ETIKET}).")
        gereken = edt.gereken_saat if edt.gereken_saat is not None else len(pv)
        kayip.gereken_saat = gereken; kayip.eksik_saat = (dict(edt.eksik_saat) if edt.eksik_saat else None)
        if 0 < k_kapsam < gereken:
            kayip.kismi = True
        gelir_poz.gereken_saat = gereken
        if 0 < int(gelir_poz.kapsam_saat or 0) < gereken:   # fiyatı eksik saat: pozisyon geliri de o saatte yok
            gelir_poz.kismi = True
            gelir_poz.notlar.append(f"Kısmi: gelir, ölçümü ve programı olan {gereken} saatin {gelir_poz.kapsam_saat} saatinde hesaplandı (kalan saatlerde fiyat yok).")
    # UEVM × PTF referans geliri (bilgi)
    ref = fn.Bilesen(KOD_GELIR_UEVM, "Referans gelir (UEVM × PTF)", tutar_tl=None, nitelik=fn.Nitelik.EKSIK, kaynak="UEVM × PTF", toplanir=False, taban="uevm_ptf")
    if not bos:
        r = float(pd.to_numeric(pv["referans_gelir"], errors="coerce").sum(skipna=True))
        ref = fn.Bilesen(KOD_GELIR_UEVM, "Referans gelir (UEVM × PTF)", tutar_tl=round(r, 2), nitelik=nit_poz, kaynak="gerçekleşen (UEVM) × PTF — performans merceği referansı",
                         kapsam_saat=int(pv["ptf"].notna().sum()), beklenen_saat=n, toplanir=False, taban="uevm_ptf")
    def _kopya(b: fn.Bilesen, toplanir: bool, kod: str | None = None) -> fn.Bilesen:
        return fn.Bilesen(kod or b.kod, b.ad, b.tutar_tl, b.alacak_tl, b.borc_tl, b.nitelik, b.kaynak, b.kapsam_saat, b.beklenen_saat, b.kural_surumu, b.dayanak,
                          toplanir, list(b.notlar), b.taban, b.gereken_saat, b.kismi, (dict(b.eksik_saat) if b.eksik_saat else None))
    sorumlu_santral = sorumlu["sorumlu"] in ("santral", "beyan_yok")
    notlar = []
    if rej == "ptf":
        nakit = [gelir_poz, edt, kupst]
        perf = [_kopya(ref, True), _kopya(kayip, True), kupst]
        # F-24: kimlik yalnız EDT'nin gereken saatlerin tümünde hesaplandığı dönemde tutar; yönü eksik saatte pozisyon geliri vardır, EDT ve kayıp yoktur
        if not bos and (edt.kismi or edt.nitelik == fn.Nitelik.EKSIK):
            notlar.append("PTF rejimi: nakit = pozisyon×PTF + EDT − KÜPST (C1); performans = UEVM×PTF − kayıp − KÜPST (C2). Bu dönemde dengesizlik tutarı "
                          "bütün saatlerde hesaplanamadığından iki mercek ayrışır; toplamlar kesin değildir.")
        else:
            notlar.append("PTF rejimi: nakit = pozisyon×PTF + EDT − KÜPST (C1); performans = UEVM×PTF − kayıp − KÜPST (C2); ikisi aynı toplamdır.")
    else:
        g = _kopya(gelir_uevm, True)
        if not sorumlu_santral:
            e2 = _kopya(edt, False); e2.notlar.append("Dengesizlik tutarını karşı taraf taşır (beyan/segment); santral nakdine girmez.")
            k2 = _kopya(kupst, kupst.toplanir)
            nakit = [g, e2, k2]
        else:
            e2 = _kopya(edt, edt.toplanir)
            if sorumlu["sorumlu"] == "beyan_yok" and e2.nitelik != fn.Nitelik.EKSIK:
                e2.nitelik = fn.Nitelik.SENARYO
                e2.notlar.append("Dengesizlik sorumlusu beyan edilmedi; santral varsayımıyla senaryo (doğrulanmadı). Santral ayarlarında dengesizlik sorumlusunu beyan edin.")
            nakit = [g, e2, kupst]
        pk = _kopya(kayip, True); pk.nitelik = fn.Nitelik.SENARYO
        pk.notlar.append(f"{rej} rejiminde performans merceği piyasa fiyatı (PTF) referansıyla hesaplanır; tarife geliriyle karşılaştırılamaz — bilgi.")
        perf = [_kopya(ref, True), pk, kupst]
        notlar.append(f"{rej} rejimi: nakit = UEVM×tarife + EDT (sorumlu: {sorumlu['sorumlu']}) − KÜPST; performans merceği PTF referanslı bilgi görünümüdür.")
    return {"nakit": {"bilesenler": nakit, "toplam": fn.toplam(nakit), "etiket": "nakit (C1): pozisyon × fiyat + EDT(+) − EDT(−) − KÜPST"},
            "performans": {"bilesenler": perf, "toplam": fn.toplam(perf), "etiket": "performans (C2): referans gelir (UEVM × PTF) − dengesizlik kaybı − KÜPST"},
            "varsayilan": "nakit", "rejim": rej, "dengesizlik_sorumlusu": sorumlu, "notlar": notlar,
            "gelir_nakit": (gelir_poz if rej == "ptf" else gelir_uevm), "kayip": kayip, "gelir_uevm": ref}


def basabas_saf(kayip: fn.Bilesen, gerceklesen: dict) -> dict:
    """F4a (02.12.2026): başabaş girdisi — santralın bu dönemdeki referansa göre kaybının gerçekleşen MWh başına değeri, «senaryo» niteliğiyle.
    Yeni formül değil: kayıp satırı (C2) ve gerçekleşen üretim zaten hesaplanmış; yalnız oran. Kayıp ya da üretim yoksa None (0 değil).
    Abonelik bedeli sunucuda tutulmaz; başabaş hesabı (gerekli kayıp azalması = bedel; MWh karşılığı yaklaşık = bedel / birim) arayüzde, girdiyle yapılır."""
    mwh = gerceklesen.get("mwh") if isinstance(gerceklesen, dict) else None
    k = kayip.tutar_tl if kayip is not None and kayip.nitelik != fn.Nitelik.EKSIK else None
    birim = None
    if k is not None and mwh is not None and float(mwh) > 0 and not (isinstance(k, float) and np.isnan(k)):
        birim = round(abs(float(k)) / float(mwh), 2)
    return {"kayip_mwh_basina_tl": birim, "kayip_tl": None if k is None else round(float(k), 2), "gerceklesen_mwh": mwh,
            "kapsam_saat": getattr(kayip, "kapsam_saat", None), "beklenen_saat": getattr(kayip, "beklenen_saat", None), "nitelik": fn.Nitelik.SENARYO.value,
            "kaynak": "dengesizlik.saatlik kayıp (C2) / gerçekleşen üretim",
            "not": ("Birim maliyet varsayılanı: bu dönemde referansa göre dengesizlik kaybının gerçekleşen MWh başına değeri; senaryodur, "
                    "model katkısı kanıtı değildir." if birim is not None else "Bu dönemde kayıp ya da gerçekleşen üretim olmadığından birim maliyet varsayılanı yok.")}


def uyarilar_saf(segment: str | None, sorumlu: dict, rej: str, tasir) -> list[dict]:
    """SAF (F0, K7/AT-18). Kullanıcıya açık uyarılar: segment beyan edilmemiş; dengesizlik sorumlusu beyan edilmemiş (tarife rejimleri)."""
    out = []
    if not segment:
        out.append({"kod": "segment_beyan_yok", "seviye": "uyari", "metin": "Piyasa segmenti beyan edilmedi: dengesizlik tutarı senaryo niteliğinde, KÜPST hesaplanmadı. "
                                                                   "Santralim › Santral ayarları'ndan segmenti beyan edin."})
    if rej != "ptf" and sorumlu.get("sorumlu") == "beyan_yok" and tasir is not False:
        out.append({"kod": "dengesizlik_sorumlusu_beyan_yok", "seviye": "uyari",
                    "metin": f"{rej} rejiminde dengesizlik tutarını kimin taşıdığı beyan edilmedi; santral varsayımıyla senaryo hesaplandı (doğrulanmadı). "
                             "Santral ayarlarında dengesizlik sorumlusunu (santral ya da karşı taraf) beyan edin."})
    return out


# ---------------- satış geliri ----------------
def satis_geliri_saf(donem: dict, izgara: pd.DatetimeIndex, uretim_kwh: pd.Series, tarife: dict | None, fiyat: pd.DataFrame, plant: dict | None,
                     segment: str | None, bildirim: dict | None) -> dict:
    """SAF (YEKDEM tarifesi hariç — o yol yekdem_service üzerinden fiyat tablosunu okur). Gerçekleşen üretim × tarife; tarife yoksa PTF ile senaryo.
    Resmî karşılık: ay dönemi + lisanslı YEKDEM + bildirimde YEK kalemi → yan yana (toplama girmez)."""
    u = pd.to_numeric(uretim_kwh, errors="coerce").reindex(izgara).astype(float)
    olcum = u.notna()
    ptf = pd.to_numeric(fiyat["ptf"], errors="coerce").reindex(izgara).astype(float) if fiyat is not None and "ptf" in fiyat else pd.Series(np.nan, index=izgara)
    kaynak = fiyat["kaynak"].reindex(izgara).astype(object) if fiyat is not None and "kaynak" in fiyat else pd.Series("yok", index=izgara)
    senaryo_saat = int((olcum & (kaynak == "senaryo")).sum()); epias_saat = int((olcum & kaynak.astype(str).str.startswith("epias")).sum())
    notlar: list[str] = [NOT_GELIR]
    tip = (tarife or {}).get("tip")
    if not olcum.any():
        b = fn.Bilesen.eksik(KOD_GELIR, "Enerji satışı", "Dönemde ölçüm yok.", kaynak="gerçekleşen üretim × tarife")
        gelir = pd.Series(np.nan, index=izgara); nitelik = fn.Nitelik.EKSIK
    elif tarife is None or tip not in TARIFE_ETIKET:
        gelir = (u / 1000.0) * ptf
        nitelik = fn.Nitelik.SENARYO; notlar.append(NOT_TARIFE_YOK)
        b = fn.Bilesen(KOD_GELIR, "Enerji satışı", tutar_tl=fn.fem_isareti("tarife.gelir_tl", float(gelir[olcum].sum())), nitelik=nitelik,
                       kaynak="gerçekleşen üretim × PTF (tarife girilmedi)", kapsam_saat=int(gelir.notna().sum()), beklenen_saat=len(izgara), taban="uevm_ptf")
    else:
        from pvquant.services import tarife_service
        gd = tarife_service.gelir_df(u[olcum], tarife, ptf=ptf[olcum] if tip == "ptf" else None, plant=plant if tip == "yekdem" else None)
        gelir = pd.to_numeric(gd["gelir_tl"], errors="coerce").reindex(izgara).astype(float)
        fiyat_yok = int((olcum & gelir.isna()).sum())
        if tip == "ptf" and senaryo_saat:
            nitelik = fn.Nitelik.SENARYO
            notlar.append(f"PTF endeksli tarifede {senaryo_saat} saat EPİAŞ fiyatı olmadığından senaryo fiyatı kullanıldı; tutar senaryo niteliğindedir.")
        else:
            nitelik = fn.Nitelik.SOZLESME_TAHMINI
        if fiyat_yok:
            notlar.append(f"{fiyat_yok} ölçüm saatinde tarife fiyatı yok (YEKDEM ilanı/kur eksik ya da destek süresi dışı); bu saatler gelire girmedi.")
        artis = tarife_service.artis_ozeti(tarife)   # T4.6 (B6): yıllık artış ve baz yılı (kayıtlı değilse 2026 varsayımı) gelirin yanında açık yazılır
        if artis:
            notlar.append(artis["etiket"])
        top = float(gelir.sum(skipna=True)) if gelir.notna().any() else None
        b = fn.Bilesen(KOD_GELIR, "Enerji satışı", tutar_tl=(fn.fem_isareti("tarife.gelir_tl", top) if top is not None else None), nitelik=nitelik,
                       kaynak=f"gerçekleşen üretim × tarife ({TARIFE_ETIKET[tip]})", kapsam_saat=int(gelir.notna().sum()), beklenen_saat=len(izgara),
                       taban=("uevm_ptf" if tip == "ptf" else "uevm_tarife"))
    mwh = float(u[olcum].sum() / 1000.0) if olcum.any() else None
    ort = fn.tl_per_mwh(b.tutar_tl, (float(u[gelir.notna()].sum() / 1000.0) if olcum.any() and gelir.notna().any() else None))
    bilesenler = [b]
    resmi = None; fark = None
    if donem["tur"] != "ay":
        notlar.append(NOT_RESMI_AY)
    elif segment == "lisansli_yekdem":
        if bildirim is None:
            notlar.append(NOT_BILDIRIM_YOK)
        else:
            res = [k for k in bildirim.get("kalemler", []) if k.get("kod") == "res"]
            if res:
                net = sum(fn.bildirim_isareti(k["tutar_tl"], k["yon"]) or 0.0 for k in res)
                r = fn.Bilesen(KOD_GELIR_RESMI, "YEK alacağı (EPİAŞ bildirimi)", tutar_tl=net, nitelik=fn.Nitelik.RESMI, toplanir=False,
                               kaynak=f"{bildirim.get('surum_etiket', 'bildirim')}, {bildirim.get('zaman', '')}".strip(", "),
                               kapsam_saat=donem.get("saat"), beklenen_saat=donem.get("saat"),
                               notlar=["Bildirimin YEK kalemi; PVQuant'ın tarifeyle hesapladığı satış tutarıyla yan yana gösterilir, toplama girmez."])
                bilesenler.append(r); resmi = r.sozluk()
                if b.tutar_tl is not None:
                    fark = round(b.tutar_tl - net, 2)
            else:
                notlar.append("Yüklü EPİAŞ bildiriminde YEK kalemi bulunamadı; resmî karşılaştırma yapılmadı.")
    else:
        notlar.append(NOT_RESMI_SERBEST)
    return {"bilesenler": [x.sozluk() for x in bilesenler], "toplam": fn.toplam(bilesenler),
            "tarife": {"tip": tip, "etiket": TARIFE_ETIKET.get(tip, "tarife yok"), "ortalama_fiyat_tl_mwh": (round(ort, 2) if ort is not None else None)},
            "uretim_mwh": (round(mwh, 3) if mwh is not None else None), "fiyat": {"epias_saat": epias_saat, "senaryo_saat": senaryo_saat},
            "resmi": resmi, "fark_tl": fark, "fark_etiket": "hesaplanan − resmî (artı = PVQuant hesabı yüksek)" if fark is not None else None,
            "surum": SURUM, "sozluk_surumu": fn.SOZLUK_SURUMU, "notlar": notlar}


def satis_geliri(tenant_id, plant: dict, donem_kodu: str | None, uretim: str | None = None, bugun: date | None = None, girdi: dict | None = None) -> dict:
    """DB: dönem için satış geliri (girdi verilirse yeniden okumaz). Ay döneminde EPİAŞ bildirimi okunur."""
    from pvquant.services import tarife_service
    g = girdi or girdiler(tenant_id, plant, donem(plant, donem_kodu, bugun), uretim)
    bil = None
    if g["donem"]["tur"] == "ay":
        from pvquant.services import mutabakat_service
        try:
            bil = mutabakat_service.bildirim(tenant_id, plant["id"], g["donem"]["bas"])
        except Exception:   # bildirim tablosu okunamazsa resmî karşılık yok sayılır (not düşülür)
            bil = None
    u = pd.to_numeric(g["df"]["gercek_kw"], errors="coerce") if "gercek_kw" in g["df"].columns else pd.Series(np.nan, index=g["izgara"])
    out = satis_geliri_saf(g["donem"], g["izgara"], u, tarife_service.tarife_getir(plant), g["fiyat"], plant, g["segment"], bil)
    out["plant_id"] = str(plant["id"]); out["donem"] = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in g["donem"].items()}
    return out


# ======================================================================================================================
# F2-C (v2.581) — uzlaştırma bileşenleri: EDT, KÜPST, segment kapısı, DSG (dönem), resmî eşleme (mutabakat), göstergeler
# ======================================================================================================================
KOD_EDT = "dengesizlik"
KOD_KUPST = "kupst"
KOD_DSG = "dsg"
KOD_EDT_RESMI = "dengesizlik_resmi"
KOD_KUPST_RESMI = "kupst_resmi"
KOD_TEMINAT = "teminat"
KOD_M236 = "yekdem_disi"
MUTABAKAT_DURUM = {"uyumlu": "uyumlu", "fark": "fark var", "senaryo": "senaryo hesabı", "hesap_yok": "hesaplanamadı", "bildirimde_yok": "bildirimde yok",
                   "hesaplanamaz": "yalnız bildirim"}
NOT_UZLASTIRMA = ("Enerji dengesizlik tutarı ve KGÜP sapma tutarı PVQuant'ın EPİAŞ saatlik fiyatı ve sistem yönüyle yeniden hesabıdır; "
                  "EPİAŞ uzlaştırma sonucu değildir. İşaret: artı santral lehine (alacak), eksi aleyhine (borç).")
NOT_DSG = ("DSG içindeki tutar tek başına dengesizlik tutarının yerine geçer, onunla toplanmaz; üyelik ve dağıtım anahtarı sözleşme verisi "
           "olmadığından senaryo niteliğindedir.")
NOT_SEGMENT_YOK = "Piyasa segmenti seçilmedi; dengesizlik tutarı lisanslı güneş varsayımıyla hesaplandı, KÜPST hesaplanmadı (Santralim › Santral ayarları)."   # v2.641: Doğruluk/dengesizlik ile tek politika
NOT_B4 = ("Mutabakat sayfasındaki fark saatlik alacak/borç toplamıyla hesaplanır; burada 19.10.2026'dan geçerli EDTA/EDTB ayrık toplama kuralı "
          "kullanıldığından alacak ve borç dağılımı farklı olabilir, net tutar aynıdır. Toplam satırındaki alacak ve borç, bileşen satırlarının toplamıdır.")


def _tr_sayi(x, d: int = 0) -> str:
    """G4-8 (UAT 21.11, U-20): müşteri yüzüne giden not metinlerinde Türkçe sayı biçimi (binlik nokta, ondalık virgül); sayı değilse «—»."""
    if isinstance(x, bool):
        return "—"
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "—"
    if v != v or v in (float("inf"), float("-inf")):
        return "—"
    if abs(v) < 0.5 * 10 ** (-d):
        v = 0.0   # «-0,0» basılmasın
    return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def saatlik(g: dict):
    """Dönem girdilerinden saatlik uzlaştırma çerçevesi (dengesizlik_service.saatlik_hesap — Doğruluk, döküm ve Mutabakat ile aynı çekirdek)."""
    df = g["df"].rename_axis("ts_utc").reset_index()
    pv, fo, _, _ = ds.saatlik_hesap(df, g["fiyat"], g["kat"], g["segment"], g["ariza_sayisi"], g["luy_istisna"], g["bildirilen"], g["pozisyon"])
    # K-1 (M4b): 2027 teslim saatlerinin EDT'si ÖN HESAPTIR — kesin hesaba (toplam, mercekler, göstergeler) girmez. Saatlik çerçeve KÖKTE ayrılır:
    # o saatlerde EDT'den türeyen sütunlar `<ad>_on_hesap`a taşınır, asıl sütun NaN kalır (0 değil); aşağıdaki bütün FEM hesapları aynı çerçeveyi kullanır.
    # Sayısal yöntem değişmez (aynı çekirdek, aynı saatlik tutar); 2027 saati yoksa çerçeve AYNEN döner. Doğruluk/Mutabakat çekirdeği (ds.saatlik_hesap) değişmedi.
    pv, on = _oh.ayir(pv)
    fo = dict(fo or {"epias_saat": 0, "senaryo_saat": 0, "yon_varsayilan_saat": 0, "yon_eksik_saat": 0})
    fo["kapsam"] = ds.kapsam_sayimi(df, g["fiyat"], g["bildirilen"], pv)   # F-10 / F-24: saatler nedene göre AYRI sayılır (ölçüm, program, fiyat, yön); formül yok
    if on:
        fo["kapsam"]["on_hesap"] = int(on.get("hesaplanan_saat") or 0)   # ön hesabı yapılmış (EDT'si kesin toplama girmeyen) saat
        fo["on_hesap"] = on
    return pv, fo


def kupst_uygulanir(segment: str | None) -> bool:
    """Segment tablosu (ext/turkiye/segment.KURALLAR.kupst); segment seçilmemişse lisanslı güneş varsayımı (dsg_ozet ile aynı)."""
    from pvquant.ext.turkiye import segment as sg
    if not segment:
        return True
    try:
        return bool(sg.KURALLAR.loc[sg.Segment(segment), "kupst"])
    except (KeyError, ValueError):
        return True


def dayanaklar(donem: dict, segment: str | None, luy_istisna: bool = False) -> dict:
    """Dönemin son gününde yürürlükteki kuralın dayanak metinleri (kurallar.kural)."""
    from pvquant.ext.turkiye import kurallar as kr
    try:
        r = kr.kural(donem["bit"] - timedelta(days=1), segment, luy_istisna=luy_istisna)
        return {"edt": r.edt.dayanak, "kupst": r.kupst.dayanak, "surum": r.surum}
    except Exception:   # kural tablosu dışı tarih/segment → dayanak yok
        return {"edt": None, "kupst": None, "surum": None}


def _on_hesap_bileseni(pv: pd.DataFrame, donem: dict, n: int, dy: dict, fo: dict) -> tuple[fn.Bilesen, dict]:
    """K-1 (M4b). Ayrılmış saatlik çerçeveden (`_oh.ayir`) 2027 saatlerinin EDT'si: AYNI yöntem (EDTA/EDTB: aylik_karne'nin m.110(1) toplama kuralı), yalnız
    ön hesap saatlerinde. Bileşen TOPLANMAZ ve niteliği en çok «senaryo»dur; tutarın yanında etiket (ad) ve makinece okunur durum (`on_hesap`) taşınır.
    Hiçbir 2027 saatinde EDT belirlenemediyse (ör. sistem yönü yok) tutar BOŞ kalır (0 yazılmaz)."""
    from pvquant.ext.turkiye import dengesizlik as d
    m = pv["on_hesap"].astype(bool)
    x = pv.loc[m.values].copy()
    for s in _oh.EDT_SUTUNLARI:
        if s + _oh.ON_EK in x.columns:
            x[s] = x[s + _oh.ON_EK]
    kapsam = int(x["edt_net"].notna().sum()); n_on = int(len(x))
    ks = " | ".join(sorted(set(x["kural_surumu"].astype(str))))
    ilk, son = _oh._aralik(x.index, donem.get("tz") or fn.IST_AD)
    kayip = float(pd.to_numeric(x["dengesizlik_maliyeti"], errors="coerce").sum(skipna=True)) if kapsam else None
    if kapsam == 0:
        b = fn.Bilesen.eksik(_oh.KOD_BILESEN, _oh.AD_BILESEN, f"2027 teslim saatlerinde ({n_on} saat) ön hesap yapılamadı (sistem yönü ya da fiyat yok); tutar verilmez.",
                             kaynak="PVQuant ön hesabı", toplanir=False)
        b.kapsam_saat = 0; b.beklenen_saat = n; b.kural_surumu = ks; b.dayanak = dy.get("edt")
        tutar = alacak = borc = None
    else:
        a = d.aylik_karne(x, tz=donem.get("tz") or fn.IST_AD)
        edta, edtb = float(a["edta"].sum()), float(a["edtb"].sum())
        tutar, alacak, borc = round(edta - edtb, 2), round(edta, 2), round(edtb, 2)
        b = fn.Bilesen(_oh.KOD_BILESEN, _oh.AD_BILESEN, tutar_tl=tutar, alacak_tl=alacak, borc_tl=borc, nitelik=fn.Nitelik.SENARYO,
                       kaynak="PVQuant ön hesabı (2026 formülü, 2027 teslim saatleri)", kapsam_saat=kapsam, beklenen_saat=n, kural_surumu=ks, dayanak=dy.get("edt"),
                       toplanir=False, notlar=[_oh.NOT_KULLANIM])
        if kapsam < n_on:
            b.kismi = True
            b.notlar.append(f"Kısmi: ön hesap {n_on} saatin {kapsam} saatinde yapıldı; kalan saatlerde sistem yönü ya da fiyat yok.")
        if fo.get("senaryo_saat") or fo.get("yon_varsayilan_saat"):
            b.notlar.append("Senaryo fiyatı / varsayılan sistem yönü kullanılan saatler içerir.")
    b.gereken_saat = n_on
    durum = _oh.durum(ilk, son, n_on, hesaplanan_saat=kapsam, bilesen=_oh.KOD_BILESEN, tutar_tl=tutar, alacak_tl=alacak, borc_tl=borc,
                      kayip_tl=(round(kayip, 2) if kayip is not None else None), kural_surumu=ks)
    return b, durum


def uzlastirma_bilesenleri_saf(donem: dict, izgara: pd.DatetimeIndex, pv: pd.DataFrame | None, fiyat_ozeti: dict, seg: dict, kat, luy_istisna: bool,
                               dsg: dict | None = None, dayanak: dict | None = None) -> dict:
    """SAF. EDT (EDTA/EDTB: ext/turkiye/dengesizlik.aylik_karne'nin m.110(1) toplama kuralı, İstanbul ayı), KÜPST, segment kapısı, DSG yerine-koyma satırı.
    Çift sayım: toplama yalnız dengesizlik + kupst girer; DSG, göstergeler ve santralın taşımadığı kalemler toplanir=False."""
    from pvquant.ext.turkiye import dengesizlik as d
    n = len(izgara); fo = fiyat_ozeti or {}; dy = dayanak or {}
    senaryo = bool(fo.get("senaryo_saat") or fo.get("yon_varsayilan_saat"))
    nit = fn.Nitelik.SENARYO if senaryo else fn.Nitelik.HESAPLANAN
    tasir = seg.get("santral_tasir"); segment = seg.get("segment")
    bos = pv is None or pv.empty
    notlar = [NOT_UZLASTIRMA]
    # F-10 / F-24: saat sayımı nedene göre ayrık (fe.saatlik → fiyat_ozeti["kapsam"]); eski çağıranlarda yoksa pv'den türetilir (fiyatı eksik saat bilinmez)
    kp = fo.get("kapsam") or ds.kapsam_sayimi(None if bos else pv.rename(columns={"gerceklesen": "gercek_kw", "kgup": "kgup_kw"}).rename_axis("ts_utc").reset_index(),
                                              None if bos else pv[["ptf", "smf"]], None, None if bos else pv)
    gereken = int(kp.get("edt_gereken") or 0)   # ölçüm ve program birlikte olan saat (özetin «ortak saat»i)
    eksik_saat = {k: int(kp.get(k) or 0) for k in ("olcum_yok", "program_yok", "olcum_ve_program_yok", "fiyat_yok", "yon_eksik")}
    dokum = ds.kapsam_metni(kp)
    # --- EDT
    if bos:
        edt = fn.Bilesen.eksik(KOD_EDT, "Enerji dengesizlik tutarı", "Program ve ölçüm birlikte olan saat yok.", kaynak="PVQuant yeniden hesabı")
        if dokum and fo.get("kapsam"):
            edt.notlar.append(dokum)   # F-10: ölçüm yokluğu ile iki program kaynağının (bildirim ve öneri) yokluğu ayrı yazılır
    else:
        a = d.aylik_karne(pv, tz=donem.get("tz") or fn.IST_AD)
        edta, edtb = float(a["edta"].sum()), float(a["edtb"].sum())
        # F-24: yönü olmayan saat, sapması 0 MWh olsa da yürürlükteki çekirdek kuralıyla HESAPLANMAMIŞ sayılır (kural değiştirilmedi; bkz. ds.kapsam_sayimi)
        kapsam = int(pv["edt_net"].notna().sum()); yon_eksik = int((pv["durum"] == "yon_eksik").sum())
        ks = " | ".join(sorted(set(pv["kural_surumu"].astype(str))))
        n_on = int(pv["on_hesap"].sum()) if "on_hesap" in pv.columns else 0   # K-1: 2027 teslim saati (EDT'si ön hesap; bu satıra girmez)
        if kapsam == 0:   # F-24: gereken saatlerin HİÇBİRİNDE EDT belirlenemedi → 0,00 TL değil BOŞ (gerçek sıfır ile hesaplanamayan ayrılır)
            edt = fn.Bilesen.eksik(KOD_EDT, "Enerji dengesizlik tutarı",
                                   (f"Kesin enerji dengesizlik tutarı yok: dönemin {n_on} saati 2027 teslim saatidir; tutar ön hesap olarak ayrı satırda "
                                    f"({_oh.ETIKET})." + (f" Ayrıca: {dokum}" if dokum and (yon_eksik or any(v for k_, v in eksik_saat.items() if k_ != "yon_eksik")) else "")) if n_on
                                   else f"Enerji dengesizlik tutarı hesaplanamadı: {dokum or 'gerekli girdi yok.'}", kaynak="PVQuant yeniden hesabı")
            edt.kapsam_saat = 0; edt.beklenen_saat = n; edt.kural_surumu = ks; edt.dayanak = dy.get("edt"); edt.taban = "edt_brut"
        else:
            edt = fn.Bilesen(KOD_EDT, "Enerji dengesizlik tutarı", tutar_tl=round(edta - edtb, 2), alacak_tl=round(edta, 2), borc_tl=round(edtb, 2), nitelik=nit,
                             kaynak="PVQuant yeniden hesabı (Doğruluk ve Mutabakat ile aynı saatlik hesap)", kapsam_saat=kapsam, beklenen_saat=n,
                             kural_surumu=ks, dayanak=dy.get("edt"), taban="edt_brut")
        edt.gereken_saat = gereken; edt.eksik_saat = eksik_saat
        if 0 < kapsam < gereken:
            edt.kismi = True
            edt.notlar.append(f"Kısmi: tutar, ölçümü ve programı olan {gereken} saatin {kapsam} saatinde hesaplandı; kalan {gereken - kapsam} saatin tutarı bu toplamda yok.")
        if yon_eksik:
            edt.notlar.append(f"{yon_eksik} saatte sistem yönü verisi olmadığından tutar hesaplanamadı.")
        if senaryo and kapsam:
            edt.notlar.append(f"{int(fo.get('senaryo_saat') or 0)} saatte senaryo fiyatı kullanıldı, sistem yönü dengede varsayıldı; tutar senaryo niteliğindedir.")
        if n_on:   # K-1: 2027 saatleri bu satırda YOK (ön hesap ayrı, toplanmayan satırda) — satır ve toplam kesinleşmez
            edt.kismi = bool(kapsam); edt.eksik_saat = {**eksik_saat, "on_hesap": n_on}
            if kapsam:
                edt.notlar.append(f"2027 teslim saatlerinin ({n_on} saat) enerji dengesizlik tutarı bu satırda yok; ön hesap olarak ayrı satırda ({_oh.ETIKET}).")
        elif kapsam and "belirsiz_2027" in pv.columns and bool(pv["belirsiz_2027"].any()):   # ayrılmamış çerçeve (eski çağıran): not korunur
            edt.notlar.append("2027 saatlerinde dengesizlik formülü belirsiz (kurum teyidi bekleniyor); 2026 formülü uygulandı.")
        if kapsam and kapsam + n_on < n:   # K-1: ön hesap saatleri ayrı notta; burada yalnız verisi eksik saatler
            edt.notlar.append(f"{n - kapsam - n_on} saat hesaba girmedi (ölçüm, program ya da fiyat yok).")
            if dokum and fo.get("kapsam"):
                edt.notlar.append("Nedene göre: " + dokum)   # F-24: yön, fiyat, ölçüm ve program eksikliği ayrı sayılır
    if tasir is False:
        edt.toplanir = False
        edt.notlar.append(f"Bu segmentte enerji dengesizlik tutarını {seg.get('dengesizlik_sahibi') or 'toplayıcı/GTŞ'} taşır; santral hesabına girmez, bilgi amaçlıdır.")
    elif segment is None:   # Faz 0 P0-03 (20.11): lisanslı VARSAYIMIYLA hesaplanan tutar «hesaplanan» değil SENARYO (toplam en_zayif ile senaryo olur)
        if not bos:   # inceleme: veri yokken bileşen «eksik» kalır, senaryo yazılmaz
            edt.nitelik = fn.Nitelik.SENARYO
        edt.notlar.append(NOT_SEGMENT_YOK)
    # --- KÜPST
    if not segment:   # v2.641 (Santralim denetimi Parti 2): dengesizlik sayfası «segment seçilmedi, hesaplanmadı» derken burada lisanslı varsayılıp hesaplanıyordu (None ve boş dize)
        k = fn.Bilesen.eksik(KOD_KUPST, "KGÜP sapma tutarı (KÜPST)", "Piyasa segmenti seçilmedi; KÜPST hesaplanmadı (Santralim › Santral ayarları).", kaynak="segment seçilmedi", toplanir=False)
    elif not kupst_uygulanir(segment):
        k = fn.Bilesen.eksik(KOD_KUPST, "KGÜP sapma tutarı (KÜPST)", "Bu segmentte KGÜP yükümlülüğü ve KÜPST uygulanmaz.", kaynak="segment tablosu", toplanir=False)
    elif bos:
        k = fn.Bilesen.eksik(KOD_KUPST, "KGÜP sapma tutarı (KÜPST)", "Program ve ölçüm birlikte olan saat yok.", kaynak="PVQuant yeniden hesabı")
        if dokum and fo.get("kapsam"):
            k.notlar.append(dokum)
    elif pv["kupst"].notna().sum() == 0:
        k = fn.Bilesen.eksik(KOD_KUPST, "KGÜP sapma tutarı (KÜPST)", "KÜPST katsayısı bu segment ve tarih için kural tablosunda doğrulanamadı; tutar verilmez.",
                             kaynak="kural tablosu")
    else:
        top = float(pv["kupst"].sum(skipna=True))
        gecersiz = bool(kat is not None and (getattr(kat, "kupst_n", None) is not None or getattr(kat, "kupst_tolerans", None) is not None))
        k = fn.Bilesen(KOD_KUPST, "KGÜP sapma tutarı (KÜPST)", tutar_tl=fn.fem_isareti("dengesizlik.kupst_tl", top), nitelik=nit,
                       kaynak=("santral ayarı (katsayı geçersiz kılma)" if gecersiz else "kural tablosu"), kapsam_saat=int(pv["kupst"].notna().sum()), beklenen_saat=n,
                       kural_surumu=" | ".join(sorted(set(pv["kural_surumu"].astype(str)))), dayanak=dy.get("kupst"))
        if luy_istisna:   # T-29 (AK-0248): not yalnız istisnanın uygulandığı saatler için (Karar 14907 Md.5, 1.11.2026'dan)
            # YB-1 (15.11.2026): saatlik etiket artık KÜPST çerçevesinden gelir ve istisnayı «luy-istisna» ile taşır (dengesizlik.saatlik)
            ist_saat = int(pv["kural_surumu"].astype(str).str.contains("luy-istisna").sum())
            if ist_saat and ist_saat >= int(pv["kupst"].notna().sum()):
                k.notlar.append("LÜY istisnası beyan edildi: KGÜP sapma tutarı 0.")
            else:   # öz inceleme (15.11): dayanak adı sabit yazılmaz — kalan saatlerin kuralı etiketten (segment bağımsız; bayrak lisanslıda da açılabilir)
                kalan = " | ".join(sorted({s for s in pv["kural_surumu"].astype(str) if "luy-istisna" not in s}))
                if ist_saat:
                    k.notlar.append(f"LÜY istisnası {ist_saat} saatte uygulandı (Karar 14907 Md.5, 1.11.2026'dan); kalan saatlerde yürürlükteki KÜPST katsayısı ({kalan}).")
                else:
                    k.notlar.append(f"LÜY istisnası beyan edildi; bu dönemde uygulanabilir saat yok (Karar 14907 Md.5 1.11.2026'dan, iletime bağlı lisanssız) — tutar yürürlükteki katsayıyla ({kalan}).")
        hy = int((pv["durum"] == "kupst_hesaplanamaz").sum())
        if hy:
            k.notlar.append(f"{hy} saatte KÜPST katsayısı olmadığından hesaplanamadı.")
        # F-24: KÜPST sistem yönünden BAĞIMSIZDIR (yönü eksik saatte de hesaplanır); yalnız fiyatı ya da katsayısı eksik saat kısmi yapar
        k.gereken_saat = gereken; k.eksik_saat = {"fiyat_yok": eksik_saat["fiyat_yok"], "katsayi_yok": hy}
        if 0 < int(k.kapsam_saat or 0) < gereken:
            k.kismi = True
            k.notlar.append(f"Kısmi: tutar, ölçümü ve programı olan {gereken} saatin {k.kapsam_saat} saatinde hesaplandı.")
    if tasir is False and k.toplanir:
        k.toplanir = False
        k.notlar.append("Bu segmentte KGÜP sapma tutarını toplayıcı/GTŞ portföyü taşır; santral hesabına girmez, bilgi amaçlıdır.")
    bil = [edt, k]
    # --- K-1 (M4b): 2027 saatlerinin EDT'si — ÖN HESAP bileşeni (toplanmaz; etiket adında, durum makinece okunur)
    on_hesap = None
    if not bos and "on_hesap" in pv.columns and bool(pv["on_hesap"].any()):
        on_b, on_hesap = _on_hesap_bileseni(pv, donem, n, dy, fo)
        if tasir is False:
            on_b.notlar.append(f"Bu segmentte enerji dengesizlik tutarını {seg.get('dengesizlik_sahibi') or 'toplayıcı/GTŞ'} taşır; bilgi amaçlıdır.")
        bil.append(on_b)
        notlar.append(_oh.NOT_TOPLAM)
    # --- DSG (yerine koyma görünümü)
    if dsg and dsg.get("uye"):
        u = dsg["uye"]
        on_dsg = dsg.get("on_hesap")   # K-1 (M4b): 2027 saati içeren dönemde üye payı etiketli ve kesin değil (satır zaten toplanmaz)
        b = fn.Bilesen(KOD_DSG, "DSG içinde enerji dengesizlik tutarı" + (f" ({_oh.ETIKET})" if on_dsg else ""), tutar_tl=fn.fem_isareti("dsg.edt_dsg_tl", u.get("edt_dsg_tl")), nitelik=fn.Nitelik.SENARYO,
                       toplanir=False, kaynak=f"DSG «{dsg.get('grup')}», {dsg.get('santral')} üye, dağıtım: {dsg.get('dagitim_etiket')}",
                       kapsam_saat=dsg.get("n_saat"), beklenen_saat=n, notlar=[NOT_DSG] + ([_oh.NOT_KULLANIM] if on_dsg else []))
        if u.get("edt_tek_tl") is not None and u.get("netlesme_farki_tl") is not None:
            b.notlar.append(f"Tek başına {u['edt_tek_tl']:,.0f} TL; netleşme farkı {u['netlesme_farki_tl']:+,.0f} TL (artı = lehte, varsayımsal); "
                            f"üye payı %{u.get('pay_pct')}.".replace(",", "X").replace(".", ",").replace("X", "."))
        if dsg.get("esik") is not None:
            b.notlar.append(f"Üye eşiği {ds.kr.esik_yuzde_metni(dsg['esik'])} (PH = max(A, F)).")   # M2: yuvarlamasız (%4,9)
        bil.append(b)
    elif dsg and dsg.get("neden"):
        notlar.append(dsg["neden"])
    toplam = fn.toplam(bil)
    return {"bilesenler": [x.sozluk() for x in bil], "toplam": toplam, "fiyat": fo,
            "hesaplanamayan_saat": (0 if bos else int((pv["durum"] != "ok").sum())), "kural_surumu": (None if bos else " | ".join(sorted(set(pv["kural_surumu"].astype(str))))),
            # M4 (P6-20261222-V2): TAM kimlik — hesaba giren saatlerin farklı `surum_tam` değerleri (sıralı, « | »); sütunu olmayan eski çağıran → None (ekran yedeği sürer)
            "kural_surumu_tam": (None if bos or "kural_surumu_tam" not in pv.columns else " | ".join(sorted(set(pv["kural_surumu_tam"].astype(str))))),
            "on_hesap": on_hesap,   # K-1 (M4b): makinece okunur ön hesap durumu (yoksa None)
            "segment": segment, "santral_tasir": tasir, "notlar": notlar, "_nesneler": bil}


# ---------------- DSG (dönem) ----------------
@_io.tekille("fe.arsivsiz_santraller", lambda tenant_id: (str(tenant_id),))
def _arsivsiz_santraller(tenant_id) -> list[dict]:
    """Kuruluşun arşivlenmemiş santralleri (ad sırasıyla). İstek kapsamında tekil: aynı istekte liste değişmez; kapsam dışında her çağrı okur (eski davranış)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        return [dict(r._mapping) for r in s.execute(text("SELECT id, name, params_json FROM plants WHERE NOT archived ORDER BY name"))]


def _dsg_uyesi_mi(tenant_id, plant: dict, g: dict) -> bool:
    """Faz 3 tur 2 (F-02 / ZR-02): dönemin son gününde etkin (onaylı ya da bekleyen) DSG üyeliği var mı — beyan `dsg_kodu` olmasa da DSG satırı hesaplanır."""
    try:
        from pvquant.services import portfoy_varlik_service as _pv
        bit = g["donem"]["bit"]; tarih = (bit - timedelta(days=1)) if isinstance(bit, date) else date.today()
        return str(plant["id"]) in {str(k) for k in _pv.dsg_uyelik_kodlari(tenant_id, tarih)}
    except Exception:   # noqa: BLE001 — portföy katmanı okunamazsa beyan yolu
        return False


def _dsg_donem(tenant_id, plant: dict, g: dict, anahtar: str = "sapma") -> dict | None:
    """Santralın DSG grubunu (dengesizlik_service.dsg_gruplari) dönemin saat kümesinde hesaplar (dsg_hesapla_df, saf çekirdek); dsg_ozet'in
    orkestrasyonu dönem dilimiyle yinelenir, formül yok. Dönüş: {grup, santral, n_saat, dagitim_etiket, esik, uye} ya da {neden}."""
    from pvquant.ext.turkiye import dengesizlik as d
    seg = ds.segment_bilgisi(plant.get("params_json"))
    if anahtar not in d.DAGITIM_ANAHTARLARI:
        anahtar = "sapma"
    # Faz 3 tur 2 P1 (F-02, ZR-02): DSG üyeliğinin TEK kaynağı tarihli üyelik tablosu (dönemin son günü); beyan (params_json.dsg_kodu) yalnız geçiş yedeği
    try:
        from pvquant.services import portfoy_varlik_service as _pv
        uyelikler = _pv.dsg_uyelik_kodlari(tenant_id, g["donem"]["bit"] - timedelta(days=1) if isinstance(g.get("donem", {}).get("bit"), date) else None)
    except Exception:   # noqa: BLE001 — üyelik tablosu okunamazsa beyana düşülür (göç öncesi ortam)
        uyelikler = {}
    if not uyelikler.get(str(plant["id"])) and not seg.get("dsg_kodu"):
        return {"neden": "DSG üyeliği yok (Portföy › Üyelik ve sözleşmeler) ve DSG kodu beyan edilmedi; DSG içi hesap yapılmadı."}
    santraller = _arsivsiz_santraller(tenant_id)   # F2_01: kuruluşun santral listesi istek başına bir kez okunur (DSG üyesi her santralde yineleniyordu)
    gr = ds.dsg_gruplari(santraller, uyelikler)
    ad = plant.get("name"); grup = next((k for k, v in gr["gruplar"].items() if ad in v), None)
    if grup is None:
        return {"neden": "Santral DSG hesabının dışında: " + (gr["disi_nedenleri"].get(ad) or "grup bulunamadı") + "."}
    uyeler = [p for p in santraller if p["name"] in gr["gruplar"][grup]]
    gun, izgara = g["pencere_gun"], g["izgara"]
    programlar, pozisyonlar, segmentler, ariza, luy, kodlar = {}, {}, {}, {}, {}, {}
    for p in uyeler:
        pj_p = ds._pj(p.get("params_json")); pid = str(p["id"])
        uretim_p = g["uretim"] if pid == str(plant["id"]) else ds.uretim_secimi(pj_p)   # T4.6 (B3): santralin kendisi bu hesabın üretim seçimiyle, diğer üyeler kendi ayarıyla
        df, _ = ds.program_bildirilenle(tenant_id, pid, pj_p, ds.program_df(tenant_id, pid, gun, uretim_p), gun)
        if df is not None and not df.empty:
            df = df[pd.DatetimeIndex(pd.to_datetime(df["ts_utc"], utc=True)).isin(izgara)]
        programlar[p["name"]] = df; pozisyonlar[p["name"]] = ds._pozisyon_serisi(pj_p, df)
        sb = ds.segment_bilgisi(p.get("params_json")); segmentler[p["name"]] = sb["segment"]; kodlar[p["name"]] = sb.get("piyasa_katilimcisi") or ""
        ariza[p["name"]] = ds._ariza(tenant_id, p); luy[p["name"]] = bool(pj_p.get("luy_istisna"))
    kb = ds.katilimci_birlestir(programlar, kodlar, pozisyonlar, segmentler, ariza, luy)
    r = ds.dsg_hesapla_df(kb["programlar"], g["fiyat"], segmentler=kb["segmentler"], ariza_sayilari=kb["ariza"], dagitim_anahtari=anahtar,
                          luy_istisnalar=kb["luy"], pozisyonlar=kb["pozisyonlar"])
    anah = next((k for k, v in (kb.get("ad_haritasi") or {}).items() if ad in v), ad)
    uye = (r.get("uyeler") or {}).get(anah)
    if not uye:
        return {"neden": "DSG içi hesap için ortak saat yetersiz ya da santral dengesizlik taşımıyor (" + str(r.get("not") or "üye yok") + ")."}
    return {"grup": grup, "santral": r.get("santral"), "n_saat": r.get("n_saat"), "dagitim_anahtari": anahtar, "dagitim_etiket": d.DAGITIM_ETIKET[anahtar],
            "esik": r.get("esik"), "uye": uye, "uyelik_kaynagi": gr.get("kaynaklar", {}).get(ad), "uyelik_dogrulama": gr.get("uyelik_dogrulama", {}).get(ad),
            "on_hesap": r.get("on_hesap"),   # K-1 (M4b): dönem 2027 saati içeriyorsa üye payı ön hesaptır
            "grup_toplam": {k: r.get(k) for k in ("ayri_tl", "net_tl", "kazanc_tl", "edt_tek_tl", "edt_dsg_tl", "netlesme_farki_tl", "kupst_uye_tl")},
            "not": "Tek başına ve DSG içi tutarlar grubun ortak saat kümesinde; ayrıntı Portföy › Netleşme ve maliyet."}


# ---------------- resmî eşleme (mutabakat) ----------------
def resmi_kiyas_saf(m: dict | None, donem: dict, edt_tutar_tl: float | None, kupst_tutar_tl: float | None) -> dict:
    """SAF. mutabakat_service.mutabakat çıktısından dengesizlik ve KÜPST için resmî satırlar (toplama girmez) ve FEM farkı (hesaplanan − resmî)."""
    if donem.get("tur") != "ay":
        return {"bilesenler": [], "fark": {}, "durum": None, "not": NOT_RESMI_AY, "_nesneler": []}
    if not m or not m.get("bildirim"):
        return {"bilesenler": [], "fark": {}, "durum": None, "not": NOT_BILDIRIM_YOK, "_nesneler": []}
    bil = m["bildirim"]; satirlar = {s["kod"]: s for s in m.get("satirlar", [])}
    kaynak = f"{bil.get('surum_etiket', 'bildirim')}, {bil.get('zaman', '')}".strip(", ")
    out = []; fark = {}; durum = {}
    for kod, kod_resmi, ad, hes in ((KOD_EDT, KOD_EDT_RESMI, "Enerji dengesizlik tutarı (EPİAŞ bildirimi)", edt_tutar_tl),
                                    (KOD_KUPST, KOD_KUPST_RESMI, "KGÜP sapma tutarı (EPİAŞ bildirimi)", kupst_tutar_tl)):
        s = satirlar.get("imbalance" if kod == KOD_EDT else "kupst")
        if not s or (s.get("bildirim_alacak_tl") is None and s.get("bildirim_borc_tl") is None):
            durum[kod] = "bildirimde_yok"; continue
        al, bo = float(s.get("bildirim_alacak_tl") or 0.0), float(s.get("bildirim_borc_tl") or 0.0)
        b = fn.Bilesen(kod_resmi, ad, tutar_tl=round(al - bo, 2), alacak_tl=round(al, 2), borc_tl=round(bo, 2), nitelik=fn.Nitelik.RESMI, toplanir=False, kaynak=kaynak,
                       kapsam_saat=donem.get("saat"), beklenen_saat=donem.get("saat"),
                       notlar=[f"Mutabakat durumu: {MUTABAKAT_DURUM.get(s.get('durum'), s.get('durum'))}" + (f" · {s['dogrulama']}" if s.get("dogrulama") else "") + "."])
        if s.get("fark_tl") is not None:
            b.notlar.append(f"Mutabakat sayfasındaki fark (PVQuant − bildirim): {s['fark_tl']:+,.2f} TL.".replace(",", "X").replace(".", ",").replace("X", "."))
        out.append(b); durum[kod] = s.get("durum")
        if hes is not None:
            fark[kod] = round(hes - (al - bo), 2)
            if kod == KOD_EDT and s.get("fark_tl") is not None and abs(fark[kod] - float(s["fark_tl"])) > 1.0:
                b.notlar.append(NOT_B4)
    g = m.get("guvenilirlik") or {}
    sd = m.get("saatlik_detay") or {}
    return {"bilesenler": [x.sozluk() for x in out], "fark": fark, "fark_etiket": "hesaplanan − resmî (artı = PVQuant hesabı daha lehte)", "durum": durum,
            "guvenilirlik": {"durum": g.get("durum"), "etiket": g.get("etiket")}, "bildirim": {k: bil.get(k) for k in ("surum", "surum_etiket", "zaman", "surum_kaynagi")},
            "saatlik_detay": ({"yuklu": sd.get("yuklu"), "ortak_saat": sd.get("ortak_saat"), "toplam": sd.get("toplam")} if sd else None),
            "eylem": m.get("eylem"), "not": None, "_nesneler": out}


# ---------------- göstergeler ----------------
def gostergeler(tenant_id, plant: dict, g: dict, pv: pd.DataFrame | None) -> dict:
    """Toplama GİRMEYEN göstergeler: dengesizlik teminatı (dengesizlik_service.teminat_gostergesi; ≥120 günlük pencere), YEKDEM m.23(6) (yekdem_service)."""
    out = []; pj = g["pj"]
    try:
        pv_t = ds.saatlik_pv(tenant_id, plant, gun=max(int(g.get("pencere_gun") or 0), 120))
        t = ds.teminat_gostergesi(pv_t, ds._risk_katsayisi(pj))
        if t.get("tutar_tl") is not None:
            b = fn.Bilesen(KOD_TEMINAT, "Dengesizlik teminatı (gösterge)", tutar_tl=fn.fem_isareti("dengesizlik.teminat_tl", t["tutar_tl"]), nitelik=fn.Nitelik.SENARYO,
                           toplanir=False, kaynak="EPİAŞ teminat tanımıyla yaklaşık hesap", notlar=[t.get("formul") or "", "Teminat maliyet değil, bağlanan tutardır; EPYS ve Takasbank esastır."])
        else:
            b = fn.Bilesen.eksik(KOD_TEMINAT, "Dengesizlik teminatı (gösterge)", "Risk katsayısı girilmedi ya da yeterli ay yok; tutar verilmez.", kaynak="EPİAŞ teminat tanımı", toplanir=False)
        out.append(b)
    except Exception:   # gösterge okunamazsa satır eklenmez (uydurulmaz)
        pass
    try:
        if pv is not None and not pv.empty and g.get("segment") == "lisansli_yekdem" and (pj.get("tarife") or {}).get("tip") == "yekdem":
            from pvquant.services import yekdem_service
            ek = yekdem_service.dokum_ek(pj, pv); oz = yekdem_service.m23_6_ozeti(pv, ek, int(g["donem"].get("gun") or 0))
            b = fn.Bilesen(KOD_M236, "YEKDEM dışı üretim farkı (m.23(6))", tutar_tl=fn.fem_isareti("yekdem.yekdem_disi_tl", oz.get("yekdem_disi_tl")), nitelik=fn.Nitelik.SENARYO,
                           toplanir=False, kaynak="yekdem_service m.23(6) işareti (belirsiz)", kapsam_saat=oz.get("kapsam_saat"), beklenen_saat=len(g["izgara"]),
                           notlar=[f"{oz.get('saat')} saat işaretli; {oz.get('yekdem_disi_mwh')} MWh.", "Uygulama belirsiz: saatlik mi, hangi KGÜP sürümü; alternatif okuma (KGÜP = 0) ayrıca."])
            out.append(b)
    except Exception:
        pass
    return {"bilesenler": [x.sozluk() for x in out], "_nesneler": out}


# ---------------- DB üst düzey ----------------
def uzlastirma(tenant_id, plant: dict, donem_kodu: str | None, uretim: str | None = None, bugun: date | None = None, girdi: dict | None = None,
               dsg_anahtari: str = "sapma") -> dict:
    """Dönemin uzlaştırma bileşenleri + resmî eşleme + göstergeler (tek girdi kümesi)."""
    g = girdi or girdiler(tenant_id, plant, donem(plant, donem_kodu, bugun), uretim)
    pv, fo = saatlik(g)
    seg = ds.segment_bilgisi(plant.get("params_json"))
    try:
        dsg = _dsg_donem(tenant_id, plant, g, dsg_anahtari) if (seg.get("dsg_kodu") or _dsg_uyesi_mi(tenant_id, plant, g)) else {"neden": None}   # F-02: üyelik tablosu da kaynak (beyan kodu şart değil)
    except Exception:   # DSG hesabı okunamazsa satır eklenmez
        dsg = {"neden": "DSG içi hesap yapılamadı (üye verisi okunamadı)."}
    out = uzlastirma_bilesenleri_saf(g["donem"], g["izgara"], pv, fo, seg, g["kat"], g["luy_istisna"], dsg, dayanaklar(g["donem"], seg.get("segment"), g["luy_istisna"]))
    m = None
    if g["donem"]["tur"] == "ay":
        from pvquant.services import mutabakat_service
        try:
            m = mutabakat_service.mutabakat(tenant_id, plant, g["donem"]["bas"], None, bugun, g["uretim"])
        except Exception:
            m = None
    edt = next((b for b in out["_nesneler"] if b.kod == KOD_EDT), None); kp = next((b for b in out["_nesneler"] if b.kod == KOD_KUPST), None)
    out["resmi"] = resmi_kiyas_saf(m, g["donem"], edt.tutar_tl if edt else None, kp.tutar_tl if kp else None)
    out["gostergeler"] = gostergeler(tenant_id, plant, g, pv)
    out["dsg"] = ({k: v for k, v in dsg.items() if k != "uye"} | {"uye": dsg.get("uye")}) if dsg else None
    out["donem"] = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in g["donem"].items()}
    out["plant_id"] = str(plant["id"]); out["uretim"] = g["uretim"]
    return out


# ======================================================================================================================
# F2-D (v2.582) — üretim düşüklüğü (gelir kaybı tahmini) ve ileriye dönük maruziyet (senaryo)
# ======================================================================================================================
KOD_DUSUKLUK = "uretim_dusuklugu"
KOD_SOZLESME = "sozlesme_acigi"
KOD_MARUZIYET = "ileri_maruziyet"
DUSUKLUK_SINIFLARI = (("kisinti_bakim", "Kısıntı, talimat ve planlı bakım", ("talimat", "planli_bakim", "kisinti")),
                      ("fiziksel", "Fiziksel kayıp (arıza, şebeke, kırpma)", ("ariza_kaydi", "ariza_otomatik", "sebeke", "kirpma")),
                      ("olcum", "Ölçüm yok", ("veri_yok",)),
                      ("aciklanmayan", "Açıklanmayan sapma (tahmin belirsizliği dâhil)", ("aciklanmayan",)))
NOT_DUSUKLUK = ("Üretim düşüklüğü, hava tahmini girdili fizik beklentisi ile gerçekleşen arasındaki farkın neden sınıflarıdır; TL karşılığı satış fiyatıyla "
                "gelir kaybı tahminidir, fatura ya da uzlaştırma kalemi değildir ve dengesizlik satırıyla toplanmaz (aynı saatlerin farklı tabanı).")
NOT_TAHMIN_HATASI = "Program ile gerçekleşen arasındaki fark tahmin hatasıdır; mali karşılığı enerji dengesizlik satırındadır, burada ikinci kez sayılmaz."
NOT_MARUZIYET = ("İleriye dönük maruziyet senaryodur: gelecek günlerin programı × son dönemde planlanan MWh başına gerçekleşen net uzlaştırma tutarının "
                 "dağılımı (çeyrekler). Fiyat, sistem yönü ve sapma geleceği bilinmez; bin TL'ye yuvarlanır, vaat değildir.")
MARUZIYET_ASGARI_GUN = 7


def _kayip_girdi(tenant_id, plant_id, bas: datetime, bit: datetime) -> pd.DataFrame:
    """[bas, bit) için kayıp ayrışımı girdisi (kayip_ayrisimi_service.hesapla ile aynı seçim: 0–24 saat öncülü fizik beklentisi, en yeni koşu;
    SCADA valid/kisinti; satırı olmayan saat NaN). Yalnız pencere dönem sınırlıdır."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text(
            "SELECT f.ts_utc, f.physics_kw AS beklenen_kw, s.power_kw, s.flag, s.kirpma FROM forecast_values f JOIN forecast_runs r ON r.id=f.run_id "
            f"LEFT JOIN scada_hourly s ON s.plant_id=f.plant_id AND s.ts_utc=f.ts_utc AND {_ks.sql_kosulu('kayip', 's')} "
            "WHERE f.plant_id=:p AND f.ts_utc - r.run_at BETWEEN INTERVAL '0 hour' AND INTERVAL '24 hour' "
            f"AND {_yayin_sql('r')} "
            "AND f.ts_utc >= :a AND f.ts_utc < :b ORDER BY f.ts_utc, r.run_at DESC"),
            s.connection(), params={"p": plant_id, "a": bas, "b": bit}, parse_dates=["ts_utc"])
    if df.empty:
        return df
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    return df.drop_duplicates("ts_utc", keep="first")


def dusukluk_saf(donem: dict, izgara: pd.DatetimeIndex, pv: pd.DataFrame | None, kayip: dict | None, kayip_fiyat: dict | None,
                 sozlesme: dict | None, dogrulama: dict | None) -> dict:
    """SAF. Sınıflandırma: tahmin hatası (program − gerçek; mali karşılığı EDT satırında), kısıntı/bakım, fiziksel kayıp, ölçüm yok, açıklanmayan;
    sözleşme açığı ayrı. Bileşenler toplanmaz (gösterge)."""
    n = len(izgara); notlar = [NOT_DUSUKLUK, NOT_TAHMIN_HATASI]
    # --- tahmin hatası (program sapması)
    th = {"n_saat": 0, "eksik_mwh": None, "fazla_mwh": None, "net_mwh": None, "program": None, "wmape": None, "etiket": "program ile gerçekleşen farkı"}
    if pv is not None and not pv.empty:
        sap = pv["gerceklesen"].astype(float) - pv["kgup"].astype(float)
        bil = int((pv["program_kaynak"].astype(str) == "bildirilen").sum()) if "program_kaynak" in pv.columns else 0
        th.update({"n_saat": int(sap.notna().sum()), "eksik_mwh": round(float((-sap).clip(lower=0).sum()), 3), "fazla_mwh": round(float(sap.clip(lower=0).sum()), 3),
                   "net_mwh": round(float(sap.sum()), 3), "program": ("bağlayıcı program (bildirilen KGÜP)" if bil == len(pv) else "PVQuant önerisi" if bil == 0 else "bildirilen KGÜP ve öneri karışık")})
    if dogrulama and dogrulama.get("metrikler"):
        m = dogrulama["metrikler"]
        th["wmape"] = m.get("wmape"); th["dogrulama_n_saat"] = m.get("n_saat"); th["dogrulama_kural"] = dogrulama.get("kural")
    # --- kayıp ayrışımı sınıfları
    siniflar = []; k_durum = (kayip or {}).get("durum")
    satir = {s["neden"]: s for s in (kayip or {}).get("satirlar", [])} if k_durum == "ok" else {}
    for kod, ad, nedenler in DUSUKLUK_SINIFLARI:
        rows = [satir[x] for x in nedenler if x in satir]
        kwh = [r["kayip_kwh"] for r in rows if r.get("kayip_kwh") is not None]; tl = [r["kayip_tl"] for r in rows if r.get("kayip_tl") is not None]
        siniflar.append({"kod": kod, "ad": ad, "saat": int(sum(r["saat"] for r in rows)), "kayip_kwh": (round(float(sum(kwh)), 1) if kwh else None),
                         "kayip_tl": (round(float(sum(tl)), 0) if tl else None), "nedenler": [{k: r.get(k) for k in ("neden", "etiket", "saat", "kayip_kwh", "kayip_tl", "kpi_disi", "not")} for r in rows]})
    kf = kayip_fiyat or {}
    if k_durum != "ok":
        b = fn.Bilesen.eksik(KOD_DUSUKLUK, "Üretim düşüklüğü (gelir kaybı tahmini)", ("Dönemde üretim mümkün saat yetersiz." if k_durum == "yetersiz" else "Beklenen üretim verisi yok."),
                             kaynak="kayıp ayrışımı", toplanir=False)
    else:
        top = kayip.get("toplam_kayip_tl")
        if kf.get("kaynak") == "tarife" and not kf.get("senaryo_saat"):
            nit = fn.Nitelik.SOZLESME_TAHMINI
        elif kf.get("kaynak") in ("tarife", "ptf"):
            nit = fn.Nitelik.SENARYO
        else:
            nit = fn.Nitelik.EKSIK
        b = fn.Bilesen(KOD_DUSUKLUK, "Üretim düşüklüğü (gelir kaybı tahmini)", tutar_tl=(fn.fem_isareti("kayip.toplam_kayip_tl", top) if (top is not None and nit != fn.Nitelik.EKSIK) else None),
                       nitelik=nit, toplanir=False, kaynak=f"kayıp ayrışımı × {kf.get('etiket') or 'fiyat yok'}", kapsam_saat=kayip.get("veri_saat"), beklenen_saat=n,
                       notlar=[f"Nedeni bilinen kayıp {_tr_sayi(kayip.get('toplam_kayip_kwh'), 1)} kWh; EPI {('%' + _tr_sayi(float(kayip['epi']) * 100, 1)) if kayip.get('epi') is not None else '—'}."])   # G4-8: Türkçe biçim
        if kayip.get("fiyatsiz_saat"):
            b.notlar.append(f"{kayip['fiyatsiz_saat']} saatte fiyat olmadığından TL karşılığı eksik.")
    # --- sözleşme açığı
    if sozlesme and sozlesme.get("acik_kwh") is not None:
        s_b = fn.Bilesen(KOD_SOZLESME, "Kullanılabilirlik sözleşme açığı (kıyas tabanı)", tutar_tl=(fn.fem_isareti("kullanilabilirlik.acik_tl", sozlesme.get("acik_tl")) if sozlesme.get("acik_tl") is not None else None),
                         nitelik=(fn.Nitelik.SOZLESME_TAHMINI if sozlesme.get("acik_tl") is not None else fn.Nitelik.EKSIK), toplanir=False,
                         kaynak=f"eşik %{sozlesme['esik'] * 100:.0f}, fiyat: {sozlesme.get('fiyat_kaynak') or 'yok'}",
                         notlar=[f"Açık {sozlesme.get('acik_puan', 0) * 100:.1f} puan ≈ {sozlesme.get('acik_kwh')} kWh.", sozlesme.get("not") or ""])
    else:
        s_b = fn.Bilesen.eksik(KOD_SOZLESME, "Kullanılabilirlik sözleşme açığı (kıyas tabanı)", "Sözleşme eşiği girilmedi ya da kullanılabilirlik hesaplanamadı.",
                               kaynak="santral ayarı", toplanir=False)
    bil = [b, s_b]
    return {"tahmin_hatasi": th, "siniflar": siniflar, "kayip": ({k: kayip.get(k) for k in ("durum", "mumkun_saat", "veri_saat", "epi", "toplam_kayip_kwh", "toplam_kayip_tl", "fiyatsiz_saat")} if kayip else None),
            "fiyat": kf, "sozlesme": sozlesme, "bilesenler": [x.sozluk() for x in bil], "notlar": notlar, "_nesneler": bil}


def uretim_dusuklugu(tenant_id, plant: dict, donem_kodu: str | None, uretim: str | None = None, bugun: date | None = None, girdi: dict | None = None,
                     pv: pd.DataFrame | None = None) -> dict:
    """DB: dönem için üretim düşüklüğü (kayip_ayrisimi_service saf çekirdeği, olay haritası, satış fiyatı), kullanılabilirlik sözleşme açığı
    (kullanilabilirlik_service saf çekirdeği + istisna saatleri + sozlesme_acigi), bağımsız doğrulama WMAPE (program kuralı, aynı dönem)."""
    from pvquant.services import bagimsiz_dogrulama_service as bd
    from pvquant.services import kayip_ayrisimi_service as ka
    from pvquant.services import kullanilabilirlik_service as ku
    from pvquant.services import olay_service
    g = girdi or girdiler(tenant_id, plant, donem(plant, donem_kodu, bugun), uretim)
    if pv is None:
        pv, _ = saatlik(g)
    dn = g["donem"]; bas, bit = dn["bas_utc"], dn["bit_utc"]
    kayip = None; kf = None; sozlesme = None; dogrulama = None
    try:
        df = _kayip_girdi(tenant_id, plant["id"], bas, bit)
        if df.empty:
            kayip = {"durum": "veri_yok"}
        else:
            try:
                olaylar = olay_service.aralik(tenant_id, plant["id"], bas, bit, list(ka.TUR_NEDEN))
            except Exception:
                olaylar = []
            neden = ka.olay_saat_haritasi(olaylar, bas, bit)
            idx = pd.DatetimeIndex(df["ts_utc"])
            try:
                fiyat, kf = ka._fiyat_serisi(plant, idx)
            except Exception:
                fiyat, kf = None, {"kaynak": "yok", "tip": None, "senaryo_saat": 0, "etiket": "fiyat alınamadı"}
            kayip = ka.hesapla_df(df, float(plant.get("capacity_kwp") or 0.0), neden, fiyat)
            try:   # kullanılabilirlik: istisna saatleri (planlı bakım, talimat, acil kesme, şebeke) arıza sayılmaz — kullanilabilirlik_service.hesapla ile aynı yaklaşım
                ist = olay_service.istisna_saatleri(tenant_id, plant["id"], bas, bit)
                dk = df.copy()
                if ist:
                    dk.loc[dk["ts_utc"].isin(list(ist)), "flag"] = "kisinti"
                ko = ku.hesapla_df(dk, float(plant.get("capacity_kwp") or 0.0))
                sozlesme = ku.sozlesme_acigi(plant, ko)
            except Exception:
                sozlesme = None
    except Exception:
        kayip = None
    try:
        dogrulama = bd.hesapla(tenant_id, plant, gun=int(dn["gun"]), kural="program", kaynak=("sayac" if g["uretim"] == "sayac" else "scada"), bugun=dn["bit"])
    except Exception:
        dogrulama = None
    out = dusukluk_saf(dn, g["izgara"], pv, kayip, kf, sozlesme, dogrulama)
    out["donem"] = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dn.items()}; out["plant_id"] = str(plant["id"])
    return out


# ---------------- ileriye dönük maruziyet ----------------
def maruziyet_saf(program_ileri: pd.Series, kaynak: pd.Series | None, gecmis_pv: pd.DataFrame | None, tz: str = fn.IST_AD) -> dict:
    """SAF. program_ileri: gelecek saatlerin programı (MWh, UTC indeks). gecmis_pv: saatlik_hesap çıktısı (kgup, edt_net, kupst).
    Günlük oran r_d = Σ(edt_net − kupst)_d / Σkgup_d (FEM işareti, planlanan MWh başına); çeyrekler × Σprogram → aralık. Veri azsa eksik."""
    out = {"program_mwh": None, "saat": 0, "kaynak": {}, "gecmis_gun": 0, "oran_tl_mwh": None, "aralik_tl": None, "nitelik": fn.Nitelik.EKSIK.value, "notlar": [NOT_MARUZIYET]}
    p = pd.to_numeric(program_ileri, errors="coerce") if program_ileri is not None else pd.Series(dtype=float)
    p = p.dropna()
    if p.empty:
        out["notlar"].append("Gelecek günler için program ya da tahmin yok."); b = fn.Bilesen.eksik(KOD_MARUZIYET, "İleriye dönük maruziyet (senaryo)", "Gelecek günler için program yok.", toplanir=False)
        out["bilesenler"] = [b.sozluk()]; out["_nesneler"] = [b]; return out
    out["program_mwh"] = round(float(p.sum()), 3); out["saat"] = len(p)
    if kaynak is not None:
        out["kaynak"] = {str(k): int(v) for k, v in kaynak.reindex(p.index).dropna().value_counts().items()}
    if gecmis_pv is None or gecmis_pv.empty:
        out["notlar"].append("Son dönem uzlaştırma hesabı yok."); b = fn.Bilesen.eksik(KOD_MARUZIYET, "İleriye dönük maruziyet (senaryo)", "Son dönem uzlaştırma hesabı yok.", toplanir=False)
        out["bilesenler"] = [b.sozluk()]; out["_nesneler"] = [b]; return out
    x = gecmis_pv.copy(); x.index = x.index.tz_convert(tz)
    net = x["edt_net"].astype(float) - x["kupst"].astype(float).fillna(0.0)
    g = pd.DataFrame({"net": net, "kgup": x["kgup"].astype(float)}).groupby(x.index.date).sum()
    g = g[g["kgup"] > 1e-6]
    out["gecmis_gun"] = len(g)
    if len(g) < MARUZIYET_ASGARI_GUN:
        out["notlar"].append(f"Son dönemde yalnız {len(g)} gün var; en az {MARUZIYET_ASGARI_GUN} gün gerekir.")
        b = fn.Bilesen.eksik(KOD_MARUZIYET, "İleriye dönük maruziyet (senaryo)", "Son dönem günü yetersiz.", toplanir=False)
        out["bilesenler"] = [b.sozluk()]; out["_nesneler"] = [b]; return out
    r = (g["net"] / g["kgup"])
    q = {"p25": float(r.quantile(0.25)), "p50": float(r.quantile(0.50)), "p75": float(r.quantile(0.75))}
    out["oran_tl_mwh"] = {k: round(v, 2) for k, v in q.items()}
    top = float(p.sum())
    out["aralik_tl"] = {k: fn.bin_tl(v * top) for k, v in q.items()}
    out["nitelik"] = fn.Nitelik.SENARYO.value
    b = fn.Bilesen(KOD_MARUZIYET, "İleriye dönük maruziyet (senaryo)", tutar_tl=out["aralik_tl"]["p50"], nitelik=fn.Nitelik.SENARYO, toplanir=False,
                   kaynak=f"gelecek {len(p)} saat programı × son {len(g)} günün planlanan MWh başına net uzlaştırma oranı", kapsam_saat=len(p), beklenen_saat=len(p),
                   notlar=[f"Aralık (çeyrekler): {out['aralik_tl']['p25']:,.0f} … {out['aralik_tl']['p75']:,.0f} TL.".replace(",", "."), NOT_MARUZIYET])
    out["bilesenler"] = [b.sozluk()]; out["_nesneler"] = [b]
    return out


def ileri_maruziyet(tenant_id, plant: dict, bugun: date | None = None, gun_ileri: int = 7, gecmis_gun: int = 30) -> dict:
    """DB: yarından başlayan `gun_ileri` günün programı (bildirilen KGÜP varsa, yoksa en son tahmin P50) × son `gecmis_gun` günün oranı."""
    from pvquant.services import bagimsiz_dogrulama_service as bd
    tz = _tz(plant); b = bugun or datetime.now(ZoneInfo(tz)).date()
    bas_g = b + timedelta(days=1); bit_g = bas_g + timedelta(days=gun_ileri)
    bas, bit = fn.yerel_gun_baslangici_utc(bas_g, tz), fn.yerel_gun_baslangici_utc(bit_g, tz)
    izgara = pd.date_range(bas, bit, freq="h", inclusive="left", tz="UTC")
    pj = ds._pj(plant.get("params_json"))
    try:
        bil = ds.bildirilen_serisi(tenant_id, plant["id"], pj, 1).reindex(izgara).astype(float)
    except Exception:
        bil = pd.Series(np.nan, index=izgara)
    try:
        tahmin, _ = bd.tahmin_oku(tenant_id, plant["id"], bas, bit)
        if tahmin is not None and not tahmin.empty:
            t = tahmin.copy(); t["ts_utc"] = pd.to_datetime(t["ts_utc"], utc=True); t["run_at"] = pd.to_datetime(t["run_at"], utc=True)
            son = t.sort_values(["ts_utc", "run_at"]).groupby("ts_utc").tail(1).set_index("ts_utc")["p50_kw"].astype(float) / 1000.0
            tah = son.reindex(izgara)
        else:
            tah = pd.Series(np.nan, index=izgara)
    except Exception:
        tah = pd.Series(np.nan, index=izgara)
    program = bil.where(bil.notna(), tah)
    kaynak = pd.Series(np.where(bil.notna(), "bildirilen", np.where(tah.notna(), "son_tahmin", None)), index=izgara, dtype=object)
    try:
        gecmis = ds.saatlik_pv(tenant_id, plant, gun=gecmis_gun)
    except Exception:
        gecmis = None
    out = maruziyet_saf(program, kaynak, gecmis, tz)
    out["ufuk"] = {"bas": bas_g.isoformat(), "bit": bit_g.isoformat(), "gun": gun_ileri, "gecmis_gun_pencere": gecmis_gun}
    out["plant_id"] = str(plant["id"])
    return out
# ======================================================================================================================
# F2-E (v2.583) — birleşik özet + meta, senaryo kipi, kayıt (yalnız ekleme), son/geçmiş, portföy
# ======================================================================================================================
POZISYON_SECENEKLERI = ("program", "uretim", "sabit")
PARALEL_SANTRAL = 1   # portföy satırları için iş parçacığı (0/1 = sıralı). ÖLÇÜM (02.12.2026, yerel 4 satır): sıralı 8,65 s, 4 iş parçacığı 7,77 s — hesap GIL'e bağlı
#                      (pandas), kazanç ~%10; DB havuzuna ek yük değmez → varsayılan sıralı, yol korunur. Asıl hız kayıtlı gece sonucu (0,01 s): kapanan ayın kapanış
#                      anlık görüntüsü (gece işine «önceki ay» kaydı) Aralık protokolü sonrası ayrı karar; API yanıt önbelleği (damga + TTL) tekrar istekleri karşılar.
AZAMI_YAS_SAAT = 36.0


def _tarife_ozeti(pj: dict) -> dict | None:
    import hashlib
    import json
    t = (pj or {}).get("tarife")
    if not t:
        return None
    h = hashlib.sha256(json.dumps(t, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
    return {"tip": t.get("tip"), "sha": h}


def _on_hesap_ozeti(durum: dict | None, toplam: dict, mk: dict) -> dict | None:
    """K-1 (M4b): FEM özetinin üst düzey ön hesap durumu — uzlaştırma durumuna toplamla ilişkisi eklenir. `toplam_haric_tl` = kesin hesaba giren toplam
    (ön hesap YOK); `toplam_dahil_tl` = türetilmiş, kesin OLMAYAN gösterim tutarı (yalnız EDT nakit merceğinde toplanıyorsa; aksi hâlde None)."""
    if not durum:
        return None
    edt_toplanir = any(b.kod == KOD_EDT and b.toplanir for b in mk["nakit"]["bilesenler"])
    t, o = toplam.get("tutar_tl"), durum.get("tutar_tl")
    dahil = round(float(t) + float(o), 2) if (edt_toplanir and t is not None and o is not None) else None
    return {**durum, "toplam_haric_tl": t, "toplam_dahil_tl": dahil, "toplam_notu": _oh.NOT_TOPLAM}


def son_etiketli(tenant_id, plant_id, donem_kodu: str, uretim: str | None = None, **ek) -> dict | None:
    """K-1 (ON-06): `son()` + önbellekten ETİKETSİZ teyitsiz tutar dönmez — 2027 teslim günü içeren ama K-1 damgası (`meta.k1`) taşımayan kayıtlı sonuç
    kullanılmaz (None → çağıran yeniden hesaplar). `son()` değişmedi; kayıt silinmez/yeniden yazılmaz. 2027 öncesi dönemlerde `son()` ile aynıdır."""
    o = son(tenant_id, plant_id, donem_kodu, uretim, **ek)
    return None if _oh.etiketsiz_2027_kaydi(o) else o


@_okuma_istegi
def ozet(tenant_id, plant: dict, donem_kodu: str | None, uretim: str | None = None, bugun: date | None = None, pozisyon: dict | None = None,
         itibariyle: datetime | None = None, girdi: dict | None = None, girdi_cikisi: dict | None = None, hafif: bool = False,
         sorumlu_bayragi: str | None = None) -> dict:
    """Üretim özeti + satış geliri + uzlaştırma bileşenleri + resmî eşleme + göstergeler + üretim düşüklüğü + ileri maruziyet, tek girdi okumasıyla;
    birleşik toplam (çift sayım bekçisi: yalnız satış geliri, dengesizlik ve KÜPST toplanır) ve yeniden üretim metası.
    `pozisyon` ({kaynak: program|uretim|sabit, sabit_mwh}) verilirse SENARYO: santral ayarı yerine bu pozisyonla hesaplanır, meta.senaryo dolar, kaydedilmez."""
    from pvquant.surum import yazilim_surumu
    if girdi is None:   # Paket 8 (D10): özet, dönem penceresinden sonra ≥120 günlük teminat penceresini de okur (gostergeler) → ilk okuma üst küme
        ds.program_penceresi_ipucu(tenant_id, plant["id"], 120)
    g = girdi if girdi is not None else girdiler(tenant_id, plant, donem(plant, donem_kodu, bugun), uretim, itibariyle)   # F3: replay paketten
    if girdi_cikisi is not None:
        girdi_cikisi["g"] = g
    senaryo = None
    if pozisyon:
        k = pozisyon.get("kaynak") if pozisyon.get("kaynak") in POZISYON_SECENEKLERI else "program"
        sabit = float(pozisyon["sabit_mwh"]) if k == "sabit" and pozisyon.get("sabit_mwh") is not None else None
        g["pozisyon"] = {"kaynak": k, "sabit_mwh": sabit}
        senaryo = {"pozisyon": g["pozisyon"], "etiket": {"program": "satış programa eşit", "uretim": "üretildiği kadar satış", "sabit": f"sabit {sabit} MWh/saat"}[k],
                   "not": "Senaryo hesabı: santral ayarındaki pozisyon yerine seçilen pozisyonla; kaydedilmez, resmî değerlerin yerine geçmez."}
    u = uretim_ozeti(tenant_id, plant, None, bugun=bugun, girdi=g)   # Paket 6 (F-12): sabit «bugün» ile çağrıda şimdiki an ayrımı yapılmaz
    ge = satis_geliri(tenant_id, plant, None, girdi=g)
    uz = uzlastirma(tenant_id, plant, None, girdi=g)
    pv, fo = saatlik(g)
    if hafif:   # portföy satırı (02.12 kabul, demo ölçümü: ozet 4,1 s → düşüklük 1,2 s + maruziyet 0,4 s toplama girmez) — yalnız toplama giren kalemler; KAYDEDİLMEZ
        du = {"bilesenler": [], "_nesneler": [], "nitelik": fn.Nitelik.EKSIK.value, "not": "portföy satırı: üretim düşüklüğü hesaplanmadı (toplama girmez)"}
        ma = {"bilesenler": [], "_nesneler": [], "nitelik": fn.Nitelik.EKSIK.value, "not": "portföy satırı: ileri maruziyet hesaplanmadı (toplama girmez)"}
    else:
        du = uretim_dusuklugu(tenant_id, plant, None, girdi=g, pv=pv)
        ma = ileri_maruziyet(tenant_id, plant, bugun=bugun)
    gelir_nesne = fn.Bilesen(**{k: v for k, v in ge["bilesenler"][0].items() if k in ("kod", "ad", "tutar_tl", "alacak_tl", "borc_tl", "nitelik", "kaynak", "kapsam_saat",
                                                                                     "beklenen_saat", "kural_surumu", "dayanak", "toplanir", "notlar", "taban")})
    uz_nesne = {b.kod: b for b in uz["_nesneler"]}
    if senaryo:
        for b in [gelir_nesne] + uz["_nesneler"]:
            if b.kod in (KOD_EDT, KOD_KUPST, KOD_DSG) and b.nitelik != fn.Nitelik.EKSIK:
                b.nitelik = fn.Nitelik.SENARYO; b.notlar.append(senaryo["not"])
    # F0 (K1): mercekler — gelir(UEVM×PTF) + brüt EDT çift sayımı kaldırıldı; varsayılan toplam NAKİT merceği (C1)
    rej = rejim(g["pj"].get("tarife"), g["segment"])
    sorumlu = dengesizlik_sorumlusu(g["pj"], rej, g["segment"], uz.get("santral_tasir"))
    sorumlu = sorumlu_kaynagi_uygula(tenant_id, plant, g, sorumlu, sorumlu_bayragi)   # Faz 3 tur 2 (F-07, ZR-25): yalnız kiracı bayrağı «uyelik» iken sözleşme/üyelik önceliği; varsayılan «beyan» birebir; `sorumlu_bayragi` gölge rapor için zorlama (kaydedilmez)
    mk = mercekler_saf(pv, gelir_nesne, uz_nesne[KOD_EDT], uz_nesne[KOD_KUPST], rej, sorumlu, g["izgara"], g["pj"].get("tarife"), plant,
                       senaryo_fiyat=bool(fo.get("senaryo_saat") or fo.get("yon_varsayilan_saat")))
    gelir_varsayilan = mk["nakit"]["bilesenler"][0]           # PTF rejiminde pozisyon×PTF; tarife rejiminde UEVM×tarife
    bilgi = [mk["gelir_uevm"], mk["kayip"]] if rej == "ptf" else [mk["kayip"]]
    hepsi = list(mk["nakit"]["bilesenler"]) + [b for b in bilgi if b.kod not in {x.kod for x in mk["nakit"]["bilesenler"]}] + \
            [b for b in uz["_nesneler"] if b.kod not in (KOD_EDT, KOD_KUPST)] + uz["resmi"]["_nesneler"] + uz["gostergeler"]["_nesneler"] + du["_nesneler"] + ma["_nesneler"]
    if rej == "ptf":   # UEVM × tarife/PTF satış satırı artık bilgi olarak referans gelirdir; eski gelir nesnesi listede ayrıca durmaz (aynı kod)
        ge["mercek_notu"] = "PTF rejiminde nakit merceği geliri pozisyon × PTF'dir; bu bölümdeki gerçekleşen × PTF tutarı performans merceğinin referans geliridir."
    toplam = fn.toplam(hepsi)
    assert abs(float(toplam["tutar_tl"] or 0) - float(mk["nakit"]["toplam"]["tutar_tl"] or 0)) < 0.01 or toplam["tutar_tl"] is None   # varsayılan toplam = nakit merceği
    # K-1 (M4b): ön hesap TOPLAMA GİRMEZ; toplam «ön hesap hariç» diye işaretlenir (eksik toplam tam gibi sunulmaz). Türetilen «ön hesap dâhil» tutar yalnız
    # gösterim içindir, kesin değildir ve yalnız santralin dengesizliği kendi taşıdığı (EDT'nin toplandığı) durumda verilir.
    on_hesap = _on_hesap_ozeti(uz.get("on_hesap"), toplam, mk)
    if on_hesap:
        toplam["on_hesap_haric"] = True
        for mer in ("nakit", "performans"):
            mk[mer]["toplam"]["on_hesap_haric"] = True
    uyarilar = uyarilar_saf(g["segment"], sorumlu, rej, uz.get("santral_tasir"))
    del gelir_varsayilan
    for x in (uz, uz["resmi"], uz["gostergeler"], du, ma):
        x.pop("_nesneler", None)
    meta = {"hesap_zamani": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sozluk_surumu": fn.SOZLUK_SURUMU, "surum": SURUM, "yazilim_surumu": yazilim_surumu(),
            "donem": u["donem"], "uretim_girdisi": g["uretim"], "pencere_gun": g["pencere_gun"], "segment": g["segment"], "luy_istisna": g["luy_istisna"],
            "pozisyon": g["pozisyon"], "kural_surumu": uz.get("kural_surumu"), "fiyat": fo, "program_kaynak": {k: u["planlanan"].get(k) for k in ("kaynak", "bildirilen_saat", "oneri_saat", "tamamlanan_saat")},
            "uretim_kaynak": u["gerceklesen"].get("kaynak_saat"), "tarife": _tarife_ozeti(g["pj"]), "bildirim": (uz.get("resmi") or {}).get("bildirim"),
            "yekdem_rejim": ((g["pj"].get("tarife") or {}).get("rejim") if (g["pj"].get("tarife") or {}).get("tip") == "yekdem" else None),
            "senaryo": senaryo, "isaret": fn.ISARET_KURALI,
            **_kss.meta_damgasi(), "kural_surumu_tam": uz.get("kural_surumu_tam"),   # v2.600 (F4-F): hangi kural kümesiyle hesaplandı
            "cikti_surumu": CIKTI_SURUMU, "hesap_durumu": hesap_durumu(u, fo, senaryo),   # v2.601 (F4-G). K-1: ön hesap bu alanı DEĞİŞTİRMEZ (ölçüm/fiyat kapsamıdır); kesin olmama `on_hesap`, `toplam.on_hesap_haric` ve toplam niteliğiyle taşınır
            "k1": _oh.SURUM, "on_hesap": on_hesap,   # K-1 (M4b): sunum sözleşmesi damgası + makinece okunur durum (yoksa None)
            "ayar_sha": _ad.ayar_sha16(g["pj"])}   # v2.602 (F4-H): santral ayar damgası — ayar değişikliği izi ile eşlenir («etkilenen hesaplar»)
    meta["girdi"] = girdi_referanslari(tenant_id, plant, g, u, fo)   # v2.601 (F4-G): girdi referansları + bileşik sha (deterministik: aynı girdi → aynı sha ve aynı sonuç)
    meta["fiyat"] = {**fo, "sha16": meta["girdi"]["fiyat"]["sha16"], "itibariyle": meta["girdi"]["fiyat"]["itibariyle"]}
    meta["rejim"] = rej; meta["dengesizlik_sorumlusu"] = sorumlu   # F0
    out = {"donem": u["donem"], "uretim": u, "gelir": ge, "uzlastirma": uz, "dusukluk": du, "maruziyet": ma, "bilesenler": [b.sozluk() for b in hepsi], "toplam": toplam,
           "toplam_etiket": ("nakit merceği (C1): pozisyon × fiyat + EDT(+) − EDT(−) − KÜPST (net; resmî satırlar, DSG, referans gelir, kayıp, göstergeler, "
                             "üretim düşüklüğü ve maruziyet toplama girmez)"),
           "mercekler": {k: {"bilesenler": [b.sozluk() for b in mk[k]["bilesenler"]], "toplam": mk[k]["toplam"], "etiket": mk[k]["etiket"]} for k in ("nakit", "performans")}
                        | {"varsayilan": mk["varsayilan"], "rejim": rej, "dengesizlik_sorumlusu": sorumlu, "notlar": mk["notlar"]},   # F0 (K1)
           "uyarilar": uyarilar,   # F0 (K7)
           "on_hesap": on_hesap,   # K-1 (M4b): 2027 saatlerinin EDT'si ön hesap — etiket, formül dayanağı, dönem, tutar; kesin kullanım yok
           "basabas": basabas_saf(mk["kayip"], u["gerceklesen"]),   # F4a: birim maliyet varsayılanı (senaryo)
           "meta": meta, "kayitli": False, "surum": SURUM, "sozluk_surumu": fn.SOZLUK_SURUMU}
    if hafif:
        meta["hafif"] = True; out["oneriler"] = []
    else:
        out["oneriler"] = oneriler(out)   # F2-F (Stage 5): veriye dayalı karar desteği; rapor (F2-G) aynı listeyi kullanır
    return out


def senaryo(tenant_id, plant: dict, donem_kodu: str | None, pozisyon_kaynagi: str = "program", sabit_mwh: float | None = None, uretim: str | None = None,
            bugun: date | None = None) -> dict:
    """Pozisyon senaryosu (program | uretim | sabit MWh/saat); kaydedilmez."""
    return ozet(tenant_id, plant, donem_kodu, uretim, bugun, pozisyon={"kaynak": pozisyon_kaynagi, "sabit_mwh": sabit_mwh})


def _kaydet_satir(s, tenant_id, sonuc: dict, plant_id, m: dict) -> str:
    import json

    from sqlalchemy import text
    d = sonuc["donem"]
    return str(s.execute(text(
        "INSERT INTO finansal_etki_sonuc(tenant_id, plant_id, donem_tur, donem_kodu, donem_bas, donem_bit, uretim_girdisi, sozluk_surumu, uretim_json, gelir_json, "
        "uzlastirma_json, dusukluk_json, maruziyet_json, toplam_json, meta_json) VALUES(CAST(:t AS uuid), CAST(:p AS uuid), :tur, :kod, :a, :b, :ug, :sv, "
        "CAST(:u AS jsonb), CAST(:g AS jsonb), CAST(:z AS jsonb), CAST(:du AS jsonb), CAST(:ma AS jsonb), CAST(:to AS jsonb), CAST(:me AS jsonb)) RETURNING id"),
        {"t": tenant_id, "p": plant_id, "tur": d["tur"], "kod": d["kod"], "a": d["bas"], "b": d["bit"], "ug": m.get("uretim_girdisi") or "scada", "sv": m["sozluk_surumu"],
         "u": json.dumps(sonuc["uretim"], default=str), "g": json.dumps(sonuc["gelir"], default=str), "z": json.dumps(sonuc["uzlastirma"], default=str),
         "du": json.dumps(sonuc.get("dusukluk"), default=str), "ma": json.dumps(sonuc.get("maruziyet"), default=str), "to": json.dumps(sonuc["toplam"], default=str),
         "me": json.dumps(m, default=str)}).scalar())


def kaydet(tenant_id, sonuc: dict, plant_id, girdi: dict | None = None) -> str:
    """YALNIZ EKLEME. Senaryo sonucu (meta.senaryo) KAYDEDİLMEZ. F3 (02.12.2026): `girdi` (ozet girdi_cikisi["g"]) verilirse girdi paketi
    finansal_etki_girdi'ye aynı işlemde (savepoint) yazılır; paket yazılamazsa (göç yok) sonuç kaydı korunur, paket_var False kalır."""
    import json

    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    m = dict(sonuc["meta"])
    if m.get("senaryo"):
        raise ValueError("senaryo hesabı kaydedilmez (pozisyon geçersiz kılma; resmî değerlerin yerine geçmez)")
    if m.get("hafif"):
        raise ValueError("hafif (portföy satırı) hesabı kaydedilmez; düşüklük ve maruziyet eksik")
    m["oneriler"] = sonuc.get("oneriler")   # F2-F: öneriler kayıtla birlikte saklanır (meta_json)
    for k in ("mercekler", "uyarilar", "basabas", "toplam_etiket"):   # F0/F4a alanları da kayıtla taşınır (kabul bulgusu 02.12: kayıtlı sonuç «eski hesap» görünüyordu); K-1 durumu meta.on_hesap ile
        if k in sonuc:
            m[k] = sonuc[k]
    with tenant_baglami(tenant_id) as s:
        sid = _kaydet_satir(s, tenant_id, sonuc, plant_id, m)
        if girdi is not None:
            try:
                with s.begin_nested():
                    s.execute(text("INSERT INTO finansal_etki_girdi(sonuc_id, tenant_id, plant_id, sha16, paket_json) "
                                   "VALUES (CAST(:id AS uuid), CAST(:t AS uuid), CAST(:p AS uuid), :sha, CAST(:pk AS jsonb))"),
                              {"id": sid, "t": tenant_id, "p": plant_id, "sha": ((m.get("girdi") or {}).get("sha16") or ""), "pk": json.dumps(girdi_paketi(girdi), default=str)})
            except Exception as ex:
                PAKET_HATA.append(type(ex).__name__)
        return sid


PAKET_HATA: list[str] = []


# ======================================================================================================================
# F3 (02.12.2026) — girdi paketi ve yeniden üretim (replay): kayıtlı sonuç, kaydedildiği serilerden BİT BİT yeniden kurulur; paket yoksa
# «yeniden üretilemez» (canlı tablolardan yeniden okuyup «aynı» demek yok). Formül yok; yalnız serileştirme.
# ======================================================================================================================
def _seri_kayit(seri: pd.Series | None) -> dict | None:
    if seri is None:
        return None
    return {pd.Timestamp(t).isoformat(): (None if pd.isna(v) else (float(v) if isinstance(v, (int, float, np.floating, np.integer)) else v)) for t, v in seri.items()}


def _seri_cozumle(d: dict | None, izgara: pd.DatetimeIndex, sayisal: bool = True) -> pd.Series | None:
    if d is None:
        return None
    ser = pd.Series({pd.Timestamp(k): v for k, v in d.items()})
    ser.index = pd.DatetimeIndex(ser.index); ser.index = ser.index.tz_localize("UTC") if ser.index.tz is None else ser.index.tz_convert("UTC")
    ser = ser.reindex(izgara)
    return pd.to_numeric(ser, errors="coerce").astype(float) if sayisal else ser.astype(object).where(ser.notna(), None)


def girdi_paketi(g: dict) -> dict:
    """ozet() girdi sözlüğü → JSON paketi (df kolonları seri seri; fiyat; bildirilen; ayar). Katsayılar dataclass → sözlük."""
    from dataclasses import asdict
    df = g["df"]; izgara = g["izgara"]
    sayisal = {"gercek_kw", "kgup_kw", "naif_kw", "cekis_kw"}
    kolonlar = {}
    for c in df.columns:
        ser = df[c]
        kolonlar[c] = _seri_kayit(pd.to_numeric(ser, errors="coerce") if c in sayisal else ser)
    sec = g.get("program_sec")
    kosular = sorted({str(x) for x in sec["run_id"].dropna().unique()}) if sec is not None and "run_id" in sec.columns else []
    return {"surum": "f3-paket-1.0", "donem": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in g["donem"].items()},
            "izgara": {"bas": izgara[0].isoformat() if len(izgara) else None, "bit": izgara[-1].isoformat() if len(izgara) else None, "n": len(izgara)},
            "df": kolonlar, "bildirilen": _seri_kayit(g.get("bildirilen")),
            "fiyat": {c: _seri_kayit(g["fiyat"][c]) for c in g["fiyat"].columns},
            "ayar": {"pozisyon": g.get("pozisyon"), "uretim": g.get("uretim"), "segment": g.get("segment"), "pj": g.get("pj"), "kat": asdict(g["kat"]) if g.get("kat") is not None else None,
                     "ariza_sayisi": g.get("ariza_sayisi"), "luy_istisna": g.get("luy_istisna"), "pencere_gun": g.get("pencere_gun"),
                     "itibariyle": (g["itibariyle"].isoformat() if g.get("itibariyle") else None), "olcum_kunye": g.get("olcum_kunye"), "kosular": kosular,
                     "program_sec_hata": g.get("program_sec_hata")}}


def paket_cozumle(paket: dict, plant: dict) -> dict:
    """JSON paketi → ozet(girdi=…) sözlüğü. Dönem tarihleri date; izgara dönemden (fn.saat_kumesi) — paketteki saat sayısıyla doğrulanır."""
    from datetime import date as _date
    d = dict(paket["donem"])
    for k, v in list(d.items()):   # ISO metin → date/datetime (girdi damgası str(v) ile üretilir; biçim birebir korunur)
        if isinstance(v, str) and len(v) == 10 and v[4] == "-" and v[7] == "-":
            d[k] = _date.fromisoformat(v)
        elif isinstance(v, str) and len(v) >= 19 and v[4] == "-" and v[10] == "T":
            with contextlib.suppress(ValueError):
                d[k] = datetime.fromisoformat(v)
    izgara = fn.saat_kumesi(d)
    if int(paket.get("izgara", {}).get("n") or 0) != len(izgara):
        raise ValueError("paket saat kümesi dönemle uyuşmuyor")
    sayisal = {"gercek_kw", "kgup_kw", "naif_kw", "cekis_kw"}
    df = pd.DataFrame({c: _seri_cozumle(v, izgara, c in sayisal) for c, v in paket["df"].items()}, index=izgara)
    if "program_tamamlanan" in df.columns:
        df["program_tamamlanan"] = df["program_tamamlanan"].map(lambda x: bool(x) if x is not None else False)
    fiyat = pd.DataFrame({c: _seri_cozumle(v, izgara, c in ("ptf", "smf")) for c, v in paket["fiyat"].items()}, index=izgara)
    a = paket["ayar"]
    from pvquant.ext.turkiye.dengesizlik import Katsayilar
    kat = Katsayilar(**a["kat"]) if a.get("kat") else Katsayilar()
    sec = pd.DataFrame({"run_id": a.get("kosular") or []}) if a.get("kosular") else None
    return {"donem": d, "izgara": izgara, "df": df, "bildirilen": _seri_cozumle(paket.get("bildirilen"), izgara), "fiyat": fiyat, "pozisyon": a.get("pozisyon"),
            "uretim": a.get("uretim"), "segment": a.get("segment"), "pj": a.get("pj") or {}, "kat": kat, "ariza_sayisi": int(a.get("ariza_sayisi") or 0),
            "luy_istisna": bool(a.get("luy_istisna")), "pencere_gun": a.get("pencere_gun"), "itibariyle": (datetime.fromisoformat(a["itibariyle"]) if a.get("itibariyle") else None),
            "olcum_kunye": a.get("olcum_kunye") or {}, "program_sec": sec, "program_sec_hata": a.get("program_sec_hata")}


def girdi_paketi_var(tenant_id, sonuc_id) -> bool:
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    if not sonuc_id:
        return False
    try:
        with tenant_baglami(tenant_id) as s:
            return bool(s.execute(text("SELECT 1 FROM finansal_etki_girdi WHERE sonuc_id = CAST(:id AS uuid)"), {"id": str(sonuc_id)}).first())
    except Exception:
        return False


def replay(tenant_id, plant: dict, sonuc_id: str) -> dict:
    """Kayıtlı sonucu girdi paketinden yeniden kurar ve kayıtlı toplamla karşılaştırır. Kaydetmez. Durumlar:
    uyusuyor (toplam ve girdi damgası aynı) | farkli (sayı değişti → yazılım/sözlük farkı; farklar listelenir) | yeniden_uretilemez (paket yok) | kayit_yok."""
    import json

    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    with tenant_baglami(tenant_id) as s:
        r = s.execute(text("SELECT id, donem_kodu, toplam_json, meta_json, uzlastirma_json, gelir_json FROM finansal_etki_sonuc WHERE id = CAST(:id AS uuid) AND plant_id = CAST(:p AS uuid)"),
                      {"id": str(sonuc_id), "p": str(plant["id"])}).mappings().first()
        if r is None:
            return {"durum": "kayit_yok", "sonuc_id": str(sonuc_id)}
        try:
            pk = s.execute(text("SELECT paket_json, sha16, olusturma FROM finansal_etki_girdi WHERE sonuc_id = CAST(:id AS uuid)"), {"id": str(sonuc_id)}).mappings().first()
        except Exception:
            pk = None
    kay_toplam = (r["toplam_json"] or {}).get("tutar_tl"); kay_meta = r["meta_json"] or {}; kay_sha = (kay_meta.get("girdi") or {}).get("sha16")
    if pk is None:
        return {"durum": "yeniden_uretilemez", "sonuc_id": str(r["id"]), "neden": "girdi paketi yok (kayıt F3 öncesi ya da göç uygulanmamış); canlı tablolardan yeniden hesap «aynı» sayılmaz",
                "kayitli": {"toplam_tl": kay_toplam, "girdi_sha16": kay_sha, "yazilim_surumu": kay_meta.get("yazilim_surumu"), "cikti_surumu": kay_meta.get("cikti_surumu")}}
    paket = pk["paket_json"] if isinstance(pk["paket_json"], dict) else json.loads(pk["paket_json"])
    try:
        g = paket_cozumle(paket, plant)
        yeni = ozet(tenant_id, plant, r["donem_kodu"], girdi=g)
    except Exception as ex:
        return {"durum": "hata", "sonuc_id": str(r["id"]), "hata": f"{type(ex).__name__}: {str(ex)[:160]}"}
    yeni_toplam = (yeni.get("toplam") or {}).get("tutar_tl"); yeni_sha = ((yeni.get("meta") or {}).get("girdi") or {}).get("sha16")
    farklar = []
    if (kay_toplam is None) != (yeni_toplam is None) or (kay_toplam is not None and abs(float(kay_toplam) - float(yeni_toplam)) > 0.01):
        farklar.append({"alan": "toplam.tutar_tl", "kayitli": kay_toplam, "yeniden": yeni_toplam})
    for grup, kayitli_liste, yeni_liste in (("gelir", (r["gelir_json"] or {}).get("bilesenler") or [], (yeni.get("gelir") or {}).get("bilesenler") or []),
                                            ("uzlastirma", (r["uzlastirma_json"] or {}).get("bilesenler") or [], (yeni.get("uzlastirma") or {}).get("bilesenler") or [])):
        kb = {b["kod"]: b.get("tutar_tl") for b in kayitli_liste}; yb = {b["kod"]: b.get("tutar_tl") for b in yeni_liste}   # aynı grup, aynı kod (ptf rejiminde «satis_geliri» kodu iki listede farklı anlam taşır)
        for kod, v in kb.items():
            w = yb.get(kod)
            if (v is None) != (w is None) or (v is not None and w is not None and abs(float(v) - float(w)) > 0.01):
                farklar.append({"alan": f"{grup}.{kod}", "kayitli": v, "yeniden": w})
    girdi_ayni = (kay_sha == yeni_sha)
    durum = "uyusuyor" if not farklar and girdi_ayni else "farkli"
    return {"durum": durum, "sonuc_id": str(r["id"]), "girdi_ayni": girdi_ayni, "farklar": farklar, "paket_sha16": pk["sha16"], "paket_zamani": pk["olusturma"].isoformat(),
            "kayitli": {"toplam_tl": kay_toplam, "girdi_sha16": kay_sha, "yazilim_surumu": kay_meta.get("yazilim_surumu"), "cikti_surumu": kay_meta.get("cikti_surumu"), "sozlukler": (kay_meta.get("girdi") or {}).get("sozlukler")},
            "yeniden": {"toplam_tl": yeni_toplam, "girdi_sha16": yeni_sha, "yazilim_surumu": (yeni.get("meta") or {}).get("yazilim_surumu"), "cikti_surumu": (yeni.get("meta") or {}).get("cikti_surumu")},
            "not": ("Aynı girdi paketinden aynı sonuç: kayıt bit bit yeniden üretildi." if durum == "uyusuyor" else
                    "Aynı girdiden farklı sonuç: yazılım ya da sözlük sürümü değişmiş (kayıt eski sürüm damgasını taşır); kayıt değiştirilmez.")}


def _kayitli_bilesenler(r) -> list[dict]:
    """Kayıtlı satırdan birleşik bileşen listesi (ozet() ile aynı sıra: gelir, uzlaştırma, resmî, göstergeler, düşüklük, maruziyet)."""
    ge, uz, du, ma = r["gelir_json"] or {}, r["uzlastirma_json"] or {}, r["dusukluk_json"] or {}, r["maruziyet_json"] or {}
    return list(ge.get("bilesenler") or []) + list(uz.get("bilesenler") or []) + list((uz.get("resmi") or {}).get("bilesenler") or []) \
        + list((uz.get("gostergeler") or {}).get("bilesenler") or []) + list(du.get("bilesenler") or []) + list(ma.get("bilesenler") or [])


def _satir_sonuc(r) -> dict:
    d_tam = (r["uretim_json"] or {}).get("donem") if isinstance(r["uretim_json"], dict) else None   # F3 kabul (02.12.2026): kayıtlı sonuçta dönem künyesi (etiket, gün, saat, tz) uretim_json'dan — eksikse sayfa düşüyordu
    return {"id": str(r["id"]), "hesap_zamani": r["hesap_zamani"].isoformat(timespec="seconds"), "donem": {**(d_tam or {}), "tur": r["donem_tur"], "kod": r["donem_kodu"], "bas": r["donem_bas"].isoformat(), "bit": r["donem_bit"].isoformat()},
            "uretim_girdisi": r["uretim_girdisi"], "sozluk_surumu": r["sozluk_surumu"], "uretim": r["uretim_json"], "gelir": r["gelir_json"], "uzlastirma": r["uzlastirma_json"],
            "dusukluk": r["dusukluk_json"], "maruziyet": r["maruziyet_json"], "toplam": r["toplam_json"], "meta": r["meta_json"], "kayitli": True,
            "oneriler": (r["meta_json"] or {}).get("oneriler") or [], "bilesenler": _kayitli_bilesenler(r),
            **{k: (r["meta_json"] or {}).get(k) for k in ("mercekler", "uyarilar", "basabas", "toplam_etiket", "on_hesap") if (r["meta_json"] or {}).get(k) is not None}}   # F0/F4a alanları kayıttan; K-1: on_hesap durumu meta'dan üst düzeye


def etkin_uretim(plant: dict | None, uretim: str | None) -> str | None:
    """v2.587 (inceleme bulgusu 2): üretim girdisi verilmediyse santral ayarı (uzlastirma_girdi) geçerli girdidir; kayıt araması buna göre süzülür."""
    if uretim in ("scada", "sayac"):
        return uretim
    return ds.uretim_secimi(plant.get("params_json")) if plant else None


def son(tenant_id, plant_id, donem_kodu: str, uretim: str | None = None, azami_yas_saat: float = AZAMI_YAS_SAAT, donem_bit: date | None = None,
        plant: dict | None = None) -> dict | None:
    """Aynı dönem kodu için en son kayıtlı sonuç; bayatsa None.
    v2.587 (inceleme bulguları 1–2): `donem_bit` verilirse kaydın dönem sonu onunla eşleşmeli — süren ayda dünkü kısmi kayıt bugünkü görünüm için kullanılmaz;
    `uretim` verilmezse ve `plant` verildiyse santral ayarındaki girdiyle süzülür (sayaç girdisiyle kaydedilmiş satır SCADA görünümünde dönmez)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    kod = str(donem_kodu).strip().upper()
    ur = etkin_uretim(plant, uretim)
    kosul = "AND uretim_girdisi = :u " if ur else ""
    kosul += "AND donem_bit = :b " if donem_bit is not None else ""
    prm = {"p": plant_id, "k": kod, **({"u": ur} if ur else {}), **({"b": donem_bit} if donem_bit is not None else {})}
    if _io.tabloda_yok("fe_sonuc:" + kod, tenant_id, plant_id):   # Paket 8 (D10): toplu ön okuma — santralın bu dönem kodunda hiç kayıtlı sonucu yok
        return None
    sql = "SELECT * FROM finansal_etki_sonuc WHERE plant_id = CAST(:p AS uuid) AND donem_kodu = :k " + kosul + "ORDER BY hesap_zamani DESC LIMIT 1"
    rows = _io.toplu_satirlar("fe.son", tenant_id, plant_id, sql, prm)   # F2_01: portföy isteğinde bütün santrallerin kayıtlı sonucu tek ifadede
    if rows is not None:
        r = rows[0]._mapping if rows else None
    else:
        with tenant_baglami(tenant_id) as s:
            r = s.execute(text(sql), prm).mappings().first()
    if r is None or (datetime.now(timezone.utc) - r["hesap_zamani"]).total_seconds() > azami_yas_saat * 3600:
        return None
    return _satir_sonuc(r)


def ayni_girdili_kayit(tenant_id, plant: dict, sonuc: dict, uretim: str | None = None) -> str | None:
    """v2.601 (F4-G, tekrar edilmeyen hesap): aynı dönem sonu ve üretim girdisiyle kayıtlı SON sonucun girdi sha'sı bu sonuçla aynıysa o kaydın id'si;
    yoksa None. Deterministik hesap: aynı girdi → aynı sonuç; gece işi yeni satır yazmaz."""
    bit = date.fromisoformat(sonuc["donem"]["bit"]) if isinstance(sonuc["donem"].get("bit"), str) else sonuc["donem"].get("bit")
    o = son_etiketli(tenant_id, str(plant["id"]), sonuc["donem"]["kod"], uretim, azami_yas_saat=10 ** 6, donem_bit=bit, plant=plant)   # K-1: etiketsiz 2027 kaydı «aynı» sayılmaz → yenisi yazılır
    sha = ((sonuc.get("meta") or {}).get("girdi") or {}).get("sha16")
    if o is None or not sha:
        return None
    return o["id"] if ((o.get("meta") or {}).get("girdi") or {}).get("sha16") == sha else None


def gecmis(tenant_id, plant_id, donem_kodu: str, n: int = 20) -> list[dict]:
    """Dönemin kayıtlı sürümleri (en yeni önce): hesap zamanı, toplam, nitelik, üretim girdisi, meta özeti (varsayımların geçmişi)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    kod = str(donem_kodu).strip().upper()
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, hesap_zamani, donem_tur, donem_kodu, donem_bas, donem_bit, uretim_girdisi, sozluk_surumu, toplam_json, meta_json FROM finansal_etki_sonuc "
                              "WHERE plant_id = CAST(:p AS uuid) AND donem_kodu = :k ORDER BY hesap_zamani DESC LIMIT :n"), {"p": plant_id, "k": kod, "n": int(n)}).mappings().all()
    out = []
    for r in rows:
        m = r["meta_json"] or {}
        out.append({"id": str(r["id"]), "hesap_zamani": r["hesap_zamani"].isoformat(timespec="seconds"), "donem_kodu": r["donem_kodu"], "donem_bit": r["donem_bit"].isoformat(),
                    "uretim_girdisi": r["uretim_girdisi"], "sozluk_surumu": r["sozluk_surumu"], "toplam": r["toplam_json"],
                    "varsayimlar": {k: m.get(k) for k in ("kural_surumu", "fiyat", "program_kaynak", "tarife", "bildirim", "pozisyon", "yazilim_surumu", "pencere_gun")},
                    "hesap_durumu": m.get("hesap_durumu"), "cikti_surumu": m.get("cikti_surumu"), "girdi_sha16": (m.get("girdi") or {}).get("sha16")})   # v2.601
    return out


def portfoy(tenant_id, plants: list[dict], donem_kodu: str | None, uretim: str | None = None, bugun: date | None = None, taze: bool = False) -> dict:
    """Portföy: santral başına özet satırı (planlanan, gerçekleşen, sapma, satış geliri, EDT, KÜPST, toplam ve nitelik; segment kapısı) + toplamlar.
    Toplam yalnız toplanabilen satırlardan (eksik olmayan); nitelik en zayıf. Bir santralın hatası portföyü düşürmez, satıra yazılır.
    v2.594 (F3-G): santral sonucu gece kaydından (≤36 sa) gelir, yoksa ya da taze=True anında; MWh toplamları toplanan santral kümesiyle tutarlı (B13), bütün santraller `tum_santral`."""
    satirlar = []; tl = []; nit = []; plan = []; ger = []; plan_tum = []; ger_tum = []

    def _satir(p: dict) -> dict:   # F2/F3 kabul (02.12.2026): santral başına hesap bağımsızdır; ThreadPool ile paralel (canlı portföy ~10 s → ~1 santral süresi)
        try:
            o = None
            if donem_kodu and not taze:   # v2.594 (F3-G; inceleme bulgusu 7): gece kaydı varsa (≤36 sa, dönem sonu ve santral girdisiyle eşleşen) yeniden hesaplanmaz
                try:
                    o = son_etiketli(tenant_id, str(p["id"]), donem_kodu, uretim, donem_bit=donem(p, donem_kodu, bugun)["bit"], plant=p)   # K-1 (ON-06)
                except Exception:
                    o = None
            if o is None:
                o = ozet(tenant_id, p, donem_kodu, uretim, bugun, hafif=True)   # satır yalnız toplama giren kalemleri kullanır
            kod = {b["kod"]: b for b in o["bilesenler"]}
            satir = {"plant_id": str(p["id"]), "ad": p.get("name"), "segment": o["meta"].get("segment"), "santral_tasir": o["uzlastirma"].get("santral_tasir"), "kayitli": bool(o.get("kayitli")),
                     "rejim": (o["meta"].get("rejim") or rejim(((o.get("meta") or {}).get("tarife") or {}) if isinstance((o.get("meta") or {}).get("tarife"), dict) else None, o["meta"].get("segment"))),
                     "kapsam_saat": (o["uretim"]["gerceklesen"].get("saat")), "beklenen_saat": (o["uretim"]["gerceklesen"].get("beklenen_saat")),
                     "uyarilar": o.get("uyarilar") or [],   # F0: rejim, santral-saat kapsamı, uyarılar
                     "planlanan_mwh": o["uretim"]["planlanan"]["mwh"], "gerceklesen_mwh": o["uretim"]["gerceklesen"]["mwh"], "sapma_mwh": o["uretim"]["sapma"]["mwh"],
                     "sapma_pct": o["uretim"]["sapma"]["pct"], "kapsama_pct": ((o["uretim"]["gerceklesen"].get("kapsama") or {}).get("kapsama_pct")),
                     "gelir": {k: kod[KOD_GELIR].get(k) for k in ("tutar_tl", "nitelik")} if KOD_GELIR in kod else None,
                     "dengesizlik": {k: kod[KOD_EDT].get(k) for k in ("tutar_tl", "nitelik", "toplanir")} if KOD_EDT in kod else None,
                     "kupst": {k: kod[KOD_KUPST].get(k) for k in ("tutar_tl", "nitelik", "toplanir")} if KOD_KUPST in kod else None,
                     "toplam": {k: o["toplam"].get(k) for k in ("tutar_tl", "nitelik", "giren", "eksik")}, "donem": o["donem"]}
            return satir
        except Exception as ex:   # bir santralın hatası portföyü düşürmez
            return {"plant_id": str(p["id"]), "ad": p.get("name"), "hata": f"{type(ex).__name__}: {ex}"}

    # Paket 8 (D10): ölçüm — 100 santralde 8.003 sorgu (santral başına 80): 44'ü oturum kurulumu, kalanında aynı okumalar santral içinde
    # yineleniyor ve santraldan bağımsız okumalar (fiyat, kiracı bayrağı) her santralde yeniden yapılıyordu. Satır başına TEK okuma oturumu ve
    # taze bir istek kapsamı açılır (santrala özgü girdiler satır bitince bırakılır; bellek birikmez); santraldan bağımsız okumalar ortak katmanda
    # istek boyunca bir kez yapılır. Satırların sırası, içeriği ve hata yalıtımı (bir santralın hatası portföyü düşürmez) aynıdır.
    from pvquant.db import okuma_kapsami

    def _satir_kapsamli(p: dict) -> dict:
        try:
            with _io.yeni_kapsam(), okuma_kapsami(tenant_id):
                return _satir(p)
        except Exception as ex:   # kapsamın kapanışındaki hata da yalnız o satıra yazılır
            return {"plant_id": str(p["id"]), "ad": p.get("name"), "hata": f"{type(ex).__name__}: {ex}"}

    with _io.ortak_kapsam():
        toplu_on_okuma(tenant_id, plants, donem_kodu)   # santral başına tekrarlanan küçük okumalar yerine tek sorgu; başarısızsa eski yol
        if len(plants) > 1 and PARALEL_SANTRAL > 1:
            import contextvars
            from concurrent.futures import ThreadPoolExecutor
            ilk = [_satir_kapsamli(plants[0])]   # ilk satır sırayla: ortak okumalar bir kez yapılıp paylaşılır
            baglamlar = [contextvars.copy_context() for _ in plants[1:]]   # ortak katman iş parçacıklarına taşınır; oturum ve santral kapsamı iş parçacığına özgü
            with ThreadPoolExecutor(max_workers=min(PARALEL_SANTRAL, len(plants))) as ex_:
                satirlar = ilk + list(ex_.map(lambda bp: bp[0].run(_satir_kapsamli, bp[1]), zip(baglamlar, plants[1:])))
        else:
            satirlar = [_satir_kapsamli(p) for p in plants]
    for satir in satirlar:
        if satir.get("hata"):
            continue
        if True:
            if satir["planlanan_mwh"] is not None:
                plan_tum.append(float(satir["planlanan_mwh"]))
            if satir["gerceklesen_mwh"] is not None:
                ger_tum.append(float(satir["gerceklesen_mwh"]))
            if satir["toplam"]["tutar_tl"] is not None:   # v2.594 (B13): MWh toplamları toplama giren santral kümesiyle tutarlı; bütün santraller ayrı alanda
                tl.append(float(satir["toplam"]["tutar_tl"])); nit.append(satir["toplam"]["nitelik"])
                if satir["planlanan_mwh"] is not None:
                    plan.append(float(satir["planlanan_mwh"]))
                if satir["gerceklesen_mwh"] is not None:
                    ger.append(float(satir["gerceklesen_mwh"]))
    top_nit = fn.en_zayif(*nit) if nit else fn.Nitelik.EKSIK
    eksik = [s["ad"] for s in satirlar if s.get("hata") or (s.get("toplam") or {}).get("tutar_tl") is None]
    kapsama = portfoy_kapsama_saf(satirlar)   # F0 (C8): santral-saat kapsamı, rejim alt toplamları, uyarılar
    return {"donem_kodu": donem_kodu, "santraller": satirlar, **kapsama,
            "toplam": {"tutar_tl": (round(sum(tl), 2) if tl else None), "nitelik": top_nit.value, "nitelik_ad": fn.NITELIK_AD[top_nit],
            "santral_sayisi": len(satirlar), "toplanan_santral": len(tl), "toplama_girmeyen": eksik, "planlanan_mwh": (round(sum(plan), 3) if plan else None),
            "gerceklesen_mwh": (round(sum(ger), 3) if ger else None), "isaret": fn.ISARET_KURALI,
            "tum_santral": {"planlanan_mwh": (round(sum(plan_tum), 3) if plan_tum else None), "gerceklesen_mwh": (round(sum(ger_tum), 3) if ger_tum else None)}},   # v2.594 (B13)
            "not": "Santral toplamları aynı dönem ve aynı sözlükle; eksik nitelikli santral toplama girmez. Resmî satırlar, DSG ve göstergeler santral özetinde de toplama girmez.",
            "surum": SURUM, "sozluk_surumu": fn.SOZLUK_SURUMU}


# ======================================================================================================================
# F2-F (v2.584) — karar desteği: veriye dayalı öneriler (Stage 5). Her öneri {bilgi | öneri | eylem}; eylem var olan bir sayfaya gider.
# PVQuant piyasaya teklif vermez, santralı işletmez; öneriler yalnız gözleme dayanır.
# ======================================================================================================================
ONERI_TUR_AD = {"bilgi": "bilgi", "oneri": "öneri", "eylem": "eylem"}
SAPMA_BUYUK_PCT = 10.0
SAPMA_ORTA_PCT = 5.0
KAPSAMA_ESIK_PCT = 90.0


def portfoy_kapsama_saf(satirlar: list[dict]) -> dict:
    """SAF (F0, C8/AT-07). Kapsama santral-saat ile: Σ kapsam_saat / Σ beklenen_saat; saat tamlığı = beklenenin tamamı ölçülü santral sayısı; eksik 0 sayılmaz.
    Rejim alt toplamları (ptf, yekdem, sabit, ppa, lisanssiz): yalnız toplama giren santrallar; nitelik en zayıf. Uyarılar santral bazında taşınır."""
    kap = sum(int(s["kapsam_saat"]) for s in satirlar if not s.get("hata") and s.get("kapsam_saat") is not None)
    bek = sum(int(s["beklenen_saat"]) for s in satirlar if not s.get("hata") and s.get("beklenen_saat") is not None)
    tam = sum(1 for s in satirlar if not s.get("hata") and s.get("kapsam_saat") is not None and s.get("beklenen_saat") and int(s["kapsam_saat"]) >= int(s["beklenen_saat"]))
    kismi = [s["ad"] for s in satirlar if not s.get("hata") and s.get("kapsam_saat") is not None and s.get("beklenen_saat") and int(s["kapsam_saat"]) < int(s["beklenen_saat"])]
    rej: dict[str, dict] = {}
    for s in satirlar:
        if s.get("hata") or (s.get("toplam") or {}).get("tutar_tl") is None:
            continue
        r = s.get("rejim") or "ptf"
        e = rej.setdefault(r, {"tutar_tl": 0.0, "santral": 0, "nitelik": None})
        e["tutar_tl"] = round(e["tutar_tl"] + float(s["toplam"]["tutar_tl"]), 2); e["santral"] += 1
        e["nitelik"] = fn.en_zayif(e["nitelik"], s["toplam"].get("nitelik")).value if e["nitelik"] else s["toplam"].get("nitelik")
    uy = [{"santral": s.get("ad"), **u} for s in satirlar for u in (s.get("uyarilar") or [])]
    return {"santral_saat_kapsam": kap, "santral_saat_beklenen": bek, "santral_saat_kapsama_pct": (round(100.0 * kap / bek, 2) if bek else None),
            "saat_tamlik": {"tam_santral": tam, "kismi_santral": kismi, "etiket": ("tam" if bek and kap >= bek else ("kismi" if kap else "yok"))},
            "rejim_alt_toplam": rej, "uyarilar": uy,
            "kapsama_notu": "Kapsama santral-saat ile ölçülür (Σ ölçümlü saat / Σ beklenen saat); eksik saat 0 sayılmaz; kısmi santrallar listelenir. Rejimler karşılaştırılamaz."}


def _tr1(x) -> str:
    return f"{float(x):.1f}".replace(".", ",")


def oneriler(o: dict) -> list[dict]:
    """SAF. Birleşik özetten (ozet) dayanaklı öneriler. Sıra: en çok eyleme çağıran önce."""
    out: list[dict] = []

    def ekle(kod, tur, metin, sayfa=None, dayanak=None):
        out.append({"kod": kod, "tur": tur, "tur_ad": ONERI_TUR_AD[tur], "metin": metin, "sayfa": sayfa, "dayanak": dayanak})

    u = o.get("uretim") or {}; ge = o.get("gelir") or {}; uz = o.get("uzlastirma") or {}; du = o.get("dusukluk") or {}; ma = o.get("maruziyet") or {}
    d = o.get("donem") or {}; meta = o.get("meta") or {}
    sap = u.get("sapma") or {}; pct = sap.get("pct")
    if pct is not None and abs(pct) >= SAPMA_BUYUK_PCT:
        ekle("sapma_buyuk", "eylem", f"Üretim programınız ile gerçekleşen üretim arasındaki fark %{_tr1(abs(pct))} ({'eksik' if pct < 0 else 'fazla'} üretim). "
             "Güncel tahmini Tahminler, gün içi program düzeltme önerisini KGÜP sayfasında kontrol edin.", "kgup",   # F5-A: revizyon önerisi KGÜP sayfasında
             f"sapma {sap.get('mwh')} MWh, {sap.get('ortak_saat')} ortak saat".replace(".", ","))
    elif pct is not None and abs(pct) >= SAPMA_ORTA_PCT:
        ekle("sapma_orta", "oneri", f"Program ile gerçekleşen arasındaki fark %{_tr1(abs(pct))}; eğilim sürerse program düzeltmesini değerlendirin.", "kgup",
             f"sapma {sap.get('mwh')} MWh".replace(".", ","))
    f = uz.get("fiyat") or {}; sen = int(f.get("senaryo_saat") or 0)
    if sen:
        ekle("piyasa_verisi_eksik", "eylem", f"Bu dönemdeki mali etki, eksik piyasa verisi nedeniyle kesinleştirilemedi: {sen} saatte senaryo fiyatı kullanıldı. "
             "EPİAŞ piyasa verisi bağlantısını Ayarlar sayfasından kontrol edin.", "kurulus", f"{sen} senaryo saati, {int(f.get('epias_saat') or 0)} EPİAŞ saati")
    r = uz.get("resmi") or {}
    if d.get("tur") == "ay" and r.get("not") == NOT_BILDIRIM_YOK:
        ekle("bildirim_yok", "eylem", "Resmî uzlaştırma bildirimi yüklendiğinde hesaplanan tutar ile bildirilen tutar karşılaştırılabilir; EPYS'den indirdiğiniz dosyayı "
             "Mutabakat sayfasına yükleyin.", "mutabakat")
    elif r.get("durum") and any(v == "fark" for v in (r.get("durum") or {}).values()):
        ekle("mutabakat_fark", "oneri", "EPİAŞ bildirimi ile PVQuant hesabı arasında fark var; Mutabakat sayfasında saatlik detayla nedenini ayrıştırın.", "mutabakat",
             f"fark {r.get('fark')}")
    elif d.get("tur") != "ay":
        ekle("resmi_ay", "bilgi", NOT_RESMI_AY)
    gb = (ge.get("bilesenler") or [{}])[0]
    if (ge.get("tarife") or {}).get("tip") is None and gb.get("nitelik") == "senaryo":
        ekle("tarife_yok", "eylem", "Satış tarifesi girilmediğinden gelir piyasa fiyatı varsayımıyla hesaplandı; Santral ayarlarından satış tarifesini girin.", "santralim")
    g = u.get("gerceklesen") or {}; kap = (g.get("kapsama") or {}).get("kapsama_pct")
    if kap is not None and kap < KAPSAMA_ESIK_PCT:
        ekle("olcum_eksik", "eylem", f"Dönemin ölçüm kapsaması %{kap:.0f}; ölçümsüz saatler hesaba girmedi ve güvenilirliği düşürüyor. Eksik günleri Veri yükleme sayfasından tamamlayın.",
             "veri", f"{g.get('saat')} / {g.get('beklenen_saat')} saat")
    p = u.get("planlanan") or {}
    if p.get("kaynak") == "oneri" and (p.get("saat") or 0) > 0:
        ekle("bildirilen_yok", "bilgi", "Bildirilen KGÜP yüklü olmadığından program PVQuant önerisidir; TPYS'ye bildirdiğiniz dosyayı KGÜP sayfasından yüklerseniz hesap fiilî programla yapılır.", "kgup")
    kb = next((b for b in (uz.get("bilesenler") or []) if b.get("kod") == KOD_KUPST), None)
    if kb and kb.get("nitelik") == "eksik" and kb.get("toplanir"):
        ekle("kupst_katsayi", "bilgi", "KGÜP sapma tutarı için katsayı doğrulanamadığından tutar verilmedi; toplam senaryo niteliğindedir (Hakkında sayfasındaki kural tablosu).", "hakkinda")
    sin = {s.get("kod"): s for s in (du.get("siniflar") or [])}
    if sin and (sin.get("aciklanmayan", {}).get("saat") or 0) > 0 and not (sin.get("kisinti_bakim", {}).get("saat") or 0) and not (sin.get("fiziksel", {}).get("saat") or 0):
        ekle("olay_kaydi", "oneri", "Üretim düşüklüğünün tamamı açıklanmayan sapma olarak kaldı; bakım, arıza ve talimat saatlerini Olay kaydına girerseniz nedenler ayrışır.", "olaylar",
             f"{sin['aciklanmayan'].get('saat')} saat açıklanmayan")
    sz = next((b for b in (du.get("bilesenler") or []) if b.get("kod") == KOD_SOZLESME), None)
    if sz and sz.get("nitelik") == "eksik":
        ekle("sozlesme_esigi", "bilgi", "Kullanılabilirlik sözleşme eşiği girilmediğinden sözleşme açığı hesaplanmadı; O&M sözleşmenizdeki eşiği Santral ayarlarına girebilirsiniz.", "santralim")
    if ma.get("nitelik") == "senaryo" and ma.get("aralik_tl"):
        a = ma["aralik_tl"]; uf = ma.get("ufuk") or {}
        ekle("maruziyet", "bilgi", f"Gelecek {uf.get('gun', 7)} günün programı için tahmini net uzlaştırma aralığı {a.get('p25'):,.0f} … {a.get('p75'):,.0f} TL (senaryo). "
             "Program düzeltmesi bu aralığı değiştirebilir; gerçekleşen tutar piyasa fiyatına ve sapmaya bağlıdır.".replace(",", "."), "tahminler")
    dsg = uz.get("dsg") or {}
    if meta.get("segment") in ("lisansli_serbest", "lisansli_yekdem") and uz.get("santral_tasir") and not dsg.get("uye") and not dsg.get("neden"):
        ekle("dsg_kodu", "bilgi", "DSG üyeliği kayıtlı olmadığından DSG içi netleşme hesaplanmadı; Dengeden Sorumlu Grup üyeliğiniz varsa Portföy › Üyelik ve sözleşmeler'den kaydedin.", "portfoyler")
    return out
