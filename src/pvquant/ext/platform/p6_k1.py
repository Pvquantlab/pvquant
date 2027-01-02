"""P6 V2 — K-1 ve kural kimliği yardımcıları (yeni portföy yüzeyleri için). SAF.

K-1 (kullanıcı kararı, 22.12.2026): formülü teyitsiz 2027 enerji dengesizlik tutarı yalnız gösterime izin verilen yerde «Ön hesap — kurum teyidi bekliyor»
etiketiyle gösterilir; kesin toplam, kapanış, rapor toplamı, fatura, kesin üye payı ve uyarı eşiği olarak kullanılmaz.

Bu modül formül SEÇMEZ, hesap YAPMAZ ve mevzuat paketinin (M) kodunu kopyalamaz: hangi teslim gününün teyitsiz olduğunu kural motorunun `belirsiz_2027`
bayrağından okur (tabanda da var). M uygulanmışsa DSG eşiği sicilden %4,9 gelir; uygulanmamışsa 2027 için tabandaki %5 yalnız «%5 varsayımı» diye adlandırılır.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd

from pvquant.ext.turkiye import kurallar as kr
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

ETIKET = "Ön hesap — kurum teyidi bekliyor"
DURUM = "on_hesap"
KOD = "edt_2027_teyitsiz"
SURUM = "k1-p6-1"
KULLANIM_NOTU = ("Ön hesap: 1.1.2027 sonrası teslim saatlerinde dengesizlik formülü için kurum teyidi bekleniyor. "
                 "Kesin toplam, kapanış, rapor toplamı, fatura, kesin üye payı ve uyarı eşiği olarak kullanılmaz.")
ESIK_VARSAYIM = "%5 varsayımı"


def teslim_gunu(an) -> date:
    """Teslim saatinin YEREL piyasa günü (Europe/Istanbul). Kural UTC günüyle seçilmez (KT-101)."""
    if isinstance(an, datetime) or isinstance(an, pd.Timestamp):
        t = pd.Timestamp(an)
        t = t.tz_localize(PIYASA_TZ) if t.tzinfo is None else t.tz_convert(PIYASA_TZ)
        return t.date()
    if isinstance(an, date):
        return an
    return date.fromisoformat(str(an)[:10])


def gun_on_hesap_mi(gun) -> bool:
    return bool(kr.kural(teslim_gunu(gun)).belirsiz_2027)


def donem_durumu(bas: date, bit_haric: date) -> dict | None:
    """[bas, bit) içinde formülü teyitsiz teslim günü varsa makinece okunur durum; yoksa None. Yalnız ilgili alt dönem işaretlenir."""
    if bit_haric <= bas:
        return None
    g = bas; ilk = None
    while g < bit_haric:
        if gun_on_hesap_mi(g):
            ilk = g
            break
        g += timedelta(days=1)
    if ilk is None:
        return None
    son = bit_haric - timedelta(days=1)
    while son > ilk and not gun_on_hesap_mi(son):
        son -= timedelta(days=1)
    return {"durum": DURUM, "kod": KOD, "etiket": ETIKET, "surum": SURUM, "kesin_kullanim": False, "donem": {"bas": ilk.isoformat(), "bit": son.isoformat()},
            "kullanim_notu": KULLANIM_NOTU}


def kural_kimligi(gun) -> dict:
    """Sonuç ve önbellek kimliği için: teslim gününe göre seçilen kuralın tam sürümü ve sicil özeti (KT-101, 6.10)."""
    k = kr.kural(teslim_gunu(gun))
    return {"gun": teslim_gunu(gun).isoformat(), "surum": k.surum, "surum_tam": k.surum_tam, "sicil_sha16": k.sicil_sha16, "belirsiz_2027": bool(k.belirsiz_2027),
            "dsg_esik": k.dsg_esik, "dsg_esik_etiketi": dsg_esik_etiketi(gun)}


def dsg_esik_etiketi(gun) -> str:
    """DSG üye eşiğinin görünen adı. Teyitsiz dönemde sicil hâlâ %5 diyorsa (mevzuat paketi uygulanmamış taban) yalnız «%5 varsayımı»."""
    k = kr.kural(teslim_gunu(gun))
    if k.dsg_esik is None:
        return "eşik yok"
    if k.belirsiz_2027 and abs(k.dsg_esik - 0.05) < 1e-12:
        return ESIK_VARSAYIM
    pct = round(k.dsg_esik * 100, 4)
    return "%" + (f"{pct:g}".replace(".", ","))


def k1_durumu_ozet(bas: date, bit_haric: date) -> str:
    """Önbellek anahtarında kullanılan kısa K-1 durumu."""
    d = donem_durumu(bas, bit_haric)
    return "kesin" if d is None else f"{DURUM}:{d['donem']['bas']}:{d['donem']['bit']}"


RED_KIMLIK_YOK = "kimlik_yok"
RED_SICIL_ESKI = "sicil_eski"
RED_METNI = {RED_KIMLIK_YOK: "kayıt kural sicili kimliği taşımıyor", RED_SICIL_ESKI: "kayıt başka bir kural sicili sürümüyle hesaplanmış"}


def kayit_kimligi_reddi(meta: dict | None, bas: date, bit_haric: date) -> str | None:
    """6.10 / PT-1001 (portföy yüzeyleri): 2027 kuralından etkilenen dönemde (formülü teyitsiz teslim günü içeren) SAKLANMIŞ bir sonucun kural sicili özeti bugünkü
    sicille aynı değilse ya da hiç yoksa kayıt kullanılmaz. Döner: None → kullanılabilir; aksi hâlde ret kodu. 2027 öncesi dönemlerde denetim yoktur (eski davranış).
    Mevzuat paketinin (M4) koruması mevcut ara kayıt yollarını ayrıca korur; bu işlev yalnız P6'nın yeni yüzeylerinin okuduğu kayıtlar içindir ve M kodunu kopyalamaz."""
    d = donem_durumu(bas, bit_haric)
    if d is None:
        return None
    sha = (meta or {}).get("kural_sicili_sha")
    if not sha:
        return RED_KIMLIK_YOK
    return None if sha == kr.kural(date.fromisoformat(d["donem"]["bas"])).sicil_sha16 else RED_SICIL_ESKI
