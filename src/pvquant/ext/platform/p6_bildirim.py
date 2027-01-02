"""P6 V2 6.6 — portföy bildirim adayları (SAF). Kurallar ADAYDIR; yalnız sentetik test profilinde taranır (`PVQ_P6_SENTETIK_PROFIL=1`).

Dört kural:
  • program_farki — son bildirim anına iki saat kala (an tarihli ayardan okunur) bildirilen ile hesaplanan program farkı eşiği AŞARSA. Payda adıyla yazılır:
    hesaplanan günlük toplam (MWh). Payda 0 ya da taraflardan biri eksikse «değerlendirilemedi» denir; fark 0 SAYILMAZ, uyarı da üretilmez. Tam eşik aşım değildir.
  • uyelik_bitisi — üyelik ya da erişim izni bitişine `bitis_uyari_gun` (varsayılan 30) gün ve daha az kaldığında.
  • bant_statusu — daha önce doğrulanmış bant sınavı koşulu artık sağlanmıyorsa. Eksik sınav «eksik» diye, kabul bandı dışı kapsama «kapsama dışı» diye ayrılır;
    eksik sınav performans düşüşü kanıtı gibi SUNULMAZ.
  • dahili_bilgi — 1.1.2027'den itibaren üye santralin arıza/bakım olayı: 30 MW ve üstü → 60 dakikalık geri sayım; altı → «değerlendirme gerekli» notu.
    Karar kullanıcıdadır; PVQuant açıklama yapmaz, olayı kendiliğinden kapatmaz.
D13 izleme/uyarı yoluna dokunulmaz: bu modül ayrı tabloya (p6_bildirim) yazar, D13 tekilleme anahtarlarını okumaz ve değiştirmez."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from pvquant.ext.platform import p6_saatler as ps

KURALLAR = ("program_farki", "uyelik_bitisi", "bant_statusu", "dahili_bilgi")
KURAL_AD = {"program_farki": "Program farkı", "uyelik_bitisi": "Üyelik ya da izin bitişi", "bant_statusu": "Tahmin aralığı doğrulama durumu", "dahili_bilgi": "Dâhilî bilgi değerlendirmesi"}
HEDEF_ROL = {"program_farki": "editor", "uyelik_bitisi": "admin", "bant_statusu": "editor", "dahili_bilgi": "admin"}
ROL_SIRA = {"viewer": 0, "editor": 1, "admin": 2}
ONCE_SAAT = 2
PAYDA_ADI = "hesaplanan günlük toplam (MWh)"
DAHILI_TESIS_MW = 30.0
DAHILI_SURE_DK = 60
DAHILI_YURURLUK = date(2027, 1, 1)
DAHILI_TURLER = ("planli_bakim", "ariza", "acil_kesme", "sebeke_kesintisi", "hasar")
KARARLAR = {"aciklandi": "Kamuya açıklandı", "dahili_bilgi_degil": "Değerlendirildi: dâhilî bilgi sayılmadı", "degerlendiriliyor": "Değerlendirme sürüyor"}
ADAY_NOTU = "Aday kural: yalnız sentetik test profilinde etkindir; eşik ve zamanlama ürün kararı bekler."


class BildirimHatasi(ValueError):
    pass


def gorur(rol: str | None, hedef_rol: str) -> bool:
    """Bildirimi kimin göreceği: hedef rol ve üstü."""
    return ROL_SIRA.get(str(rol or ""), -1) >= ROL_SIRA.get(hedef_rol, 2)


def pencere(teslim_gunu: date, simdi: datetime, kayitlar: list[dict] | None = None, portfoy_id: str | None = None) -> dict:
    """«İki saat kala» penceresi: [son an − 2 saat, son an). Son an tarihli ayardan okunur (sabit saat yok)."""
    son = ps.son_saat(teslim_gunu, None, kayitlar, portfoy_id)
    an = datetime.fromisoformat(son["an_tsi"])
    bas = an - timedelta(hours=ONCE_SAAT)
    s = simdi.astimezone(ps.IST) if simdi.tzinfo is not None else simdi.replace(tzinfo=ps.IST)
    return {"teslim_gunu": teslim_gunu.isoformat(), "bas_tsi": bas.isoformat(timespec="minutes"), "son_an_tsi": son["an_tsi"], "son_an_utc": son["an_utc"], "son_saat": son["saat"],
            "profil": son["profil"], "kaynak": son["kaynak"], "varsayilan": son["varsayilan"], "icinde": bas <= s < an, "gecti": s >= an, "saat_dilimi": ps.PIYASA_TZ}


def hatirlaticilar(teslim_gunu: date, kayitlar: list[dict] | None = None, portfoy_id: str | None = None) -> dict:
    """Teslim günü için hatırlatma anları. GÖP ötelemesi YALNIZ GÖP hatırlatmasını kaydırır; KGÜP/EAK son anı ötelenmez."""
    p = pencere(teslim_gunu, datetime.combine(teslim_gunu, datetime.min.time(), ps.IST), kayitlar, portfoy_id)
    o = ps.gop_oteleme(teslim_gunu, kayitlar, portfoy_id)
    return {"kgup_eak": {"son_an_tsi": p["son_an_tsi"], "iki_saat_kala_tsi": p["bas_tsi"], "son_saat": p["son_saat"], "kaynak": p["kaynak"]},
            "gop": {"oteleme_dk": o["dakika"], "islem_gunu": o["islem_gunu"], "kaynak": o["kaynak"],
                    "not": (f"GÖP hatırlatmaları {o['dakika']} dakika ileri alındı; KGÜP/EAK son anı {p['son_saat']} olarak kaldı." if o["dakika"]
                            else "GÖP ötelemesi girilmedi; hatırlatmalar duyurulan olağan saatlerde.")}}


def _d(v) -> Decimal:
    return Decimal(str(v))


def fark_degerlendir(karsilastirma: dict | None, esik_pct) -> dict:
    """Portföy farkı = Σ|bildirilen − hesaplanan| (MWh) / Σ hesaplanan günlük toplam (MWh). Yalnız HER birimi karşılaştırılabilen kayıt değerlendirilir."""
    esik = _d(esik_pct)
    taban = {"esik_pct": float(esik), "payda_adi": PAYDA_ADI, "oran_pct": None, "mutlak_fark_mwh": None, "payda_mwh": None}
    k = karsilastirma or {}
    if k.get("durum") != "ok" or not k.get("birimler"):
        return {**taban, "durum": "degerlendirilemedi",
                "neden": k.get("neden") or "Bazı birimlerde hesaplanan kayıt ya da bildirilen program yok; fark hesaplanmadı (0 sayılmadı)."}
    mutlak = sum((_d(b["mutlak_fark_mwh"]) for b in k["birimler"]), Decimal(0))
    payda = sum((_d(b["hesaplanan_mwh"] or 0) for b in k["birimler"]), Decimal(0))
    if payda <= 0:
        return {**taban, "durum": "degerlendirilemedi", "mutlak_fark_mwh": float(mutlak), "payda_mwh": 0.0,
                "neden": f"Payda ({PAYDA_ADI}) 0: oran hesaplanamaz. Fark {float(mutlak):g} MWh olarak ayrıca yazıldı."}
    oran = Decimal(100) * mutlak / payda
    return {**taban, "durum": "asim" if Decimal(100) * mutlak > esik * payda else "esik_ici", "oran_pct": float(round(oran, 2)), "mutlak_fark_mwh": float(mutlak),
            "payda_mwh": float(payda), "neden": None}


def _gun(v) -> date | None:
    if v in (None, ""):
        return None
    return v if isinstance(v, date) and not isinstance(v, datetime) else date.fromisoformat(str(v)[:10])


def bitis_adaylari(uyelikler: list[dict], izinler: list[dict], bugun: date, gun_sayisi: int) -> list[dict]:
    """Bitişi [bugün, bugün + N] aralığında olan onaylı üyelikler ve etkin izinler. Bitişi olmayan ya da geçmiş kayıt aday değildir."""
    out = []
    for tur, liste in (("uyelik", uyelikler or []), ("izin", izinler or [])):
        for r in liste:
            bit = _gun(r.get("gecerli_bit"))
            if bit is None or bit < bugun or (bit - bugun).days > int(gun_sayisi):
                continue
            out.append({"tur": tur, "kimlik": str(r["id"]), "bitis": bit.isoformat(), "kalan_gun": (bit - bugun).days, "plant_id": str(r.get("plant_id") or r.get("hedef_plant_id") or "") or None})
    return sorted(out, key=lambda x: (x["bitis"], x["tur"], x["kimlik"]))


def bant_degerlendir(onceki_dogrulanmis: bool, kapi: dict | None, asgari_gun: int = 30) -> dict:
    """Statü kaybı: önceki sınav doğrulanmıştı, güncel koşul sağlanmıyor. Sınıf «eksik» (sınav yok, gün sayısı yetersiz, kural/ufuk eşleşmiyor) ya da
    «kapsama_disi» (kapsama kabul bandının dışında). Önceki doğrulanmış kayıt yoksa statü kaybı YOKTUR (hiç doğrulanmamış bant uyarı üretmez)."""
    k = kapi or {}
    if k.get("acik"):
        return {"durum": "dogrulanmis", "sinif": None, "metin": None}
    if not onceki_dogrulanmis:
        return {"durum": "dogrulanmamis", "sinif": None, "metin": None}
    eksik = not (k.get("kosul") or {}).get("kural_ufuk")
    for ad in ("sinav_saatlik", "sinav_gunluk"):
        m = k.get(ad)
        if not m or m.get("pct") is None or int(m.get("gun") or 0) < asgari_gun:
            eksik = True
    if eksik:
        return {"durum": "kayip", "sinif": "eksik",
                "metin": "Tahmin aralığı doğrulaması eksik: doğrulanmış durum sürdürülemedi. Bu, tahmin başarımının düştüğünü göstermez; doğrulama yeniden tamamlanınca durum yeniden değerlendirilir."}
    return {"durum": "kayip", "sinif": "kapsama_disi", "metin": "Aralık içinde kalan günlerin oranı kabul bandının dışına çıktı: doğrulanmış durum kalktı."}


def dahili_degerlendir(olay: dict, kurulu_guc_kw: float | None, simdi: datetime) -> dict | None:
    """Üye santral olayı için dâhilî bilgi adayı. 2027 öncesi başlayan ya da kapsam dışı türde olay → None.
    Etkilenen güç (boşsa kurulu güç) 30 MW ve üstü → «esik_ustu», son an = başlangıç + 60 dk; altı → «degerlendirme_gerekli» (geri sayım yok)."""
    if olay.get("tur") not in DAHILI_TURLER or olay.get("durum") == "iptal":
        return None
    bas = olay["baslangic"] if isinstance(olay["baslangic"], datetime) else datetime.fromisoformat(str(olay["baslangic"]))
    if bas.astimezone(ps.IST).date() < DAHILI_YURURLUK:
        return None
    kw = float(olay["etkilenen_kw"]) if olay.get("etkilenen_kw") else float(kurulu_guc_kw or 0)
    mw = kw / 1000.0
    if mw >= DAHILI_TESIS_MW:
        son = bas + timedelta(minutes=DAHILI_SURE_DK)
        return {"sinif": "esik_ustu", "etkilenen_mw": round(mw, 3), "esik_mw": DAHILI_TESIS_MW, "son_an_tsi": son.astimezone(ps.IST).isoformat(timespec="minutes"),
                "kalan_dk": int((son - simdi).total_seconds() // 60), "sure_dk": DAHILI_SURE_DK,
                "metin": "Tesis eşiği (30 MW) aşıldı: bilgi kamuya açıklanmadıysa açıklama süresi olay başlangıcından itibaren 60 dakikadır. Karar ve açıklama kullanıcıdadır."}
    return {"sinif": "degerlendirme_gerekli", "etkilenen_mw": round(mw, 3), "esik_mw": DAHILI_TESIS_MW, "son_an_tsi": None, "kalan_dk": None, "sure_dk": None,
            "metin": "Tesis eşiğinin (30 MW) altında: dâhilî bilgi tanımını sağlayıp sağlamadığı için değerlendirme gerekli. Olay kendiliğinden kapatılmaz."}


def anahtar(kural: str, portfoy_id: str, *parcalar) -> str:
    """Tekilleme anahtarı: aynı olay yeniden taranınca aynı satır güncellenir."""
    if kural not in KURALLAR:
        raise BildirimHatasi("bilinmeyen kural")
    return ":".join([kural, str(portfoy_id), *[str(p) for p in parcalar]])


def eposta_metni(kural: str, portfoy_adi: str, baslik: str) -> tuple[str, str]:
    """(konu, gövde). Dâhilî bilgi iletisinde güç, santral adı ve olay ayrıntısı YAZILMAZ; ayrıntı oturum açınca panelde görülür."""
    konu = f"PVQuant portföy bildirimi: {KURAL_AD[kural]}"
    if kural == "dahili_bilgi":
        govde = (f"«{portfoy_adi}» portföyünde değerlendirmenizi bekleyen bir olay var. Ayrıntı e-postada yer almaz; görmek için oturum açın: Portföyler > Bildirimler.\n"
                 "Karar ve gerekiyorsa açıklama sizdedir; PVQuant açıklama yapmaz.")
    else:
        govde = f"«{portfoy_adi}» portföyü: {baslik}\nAyrıntı ve kanıt için oturum açın: Portföyler > Bildirimler.\n{ADAY_NOTU}"
    return konu, govde
