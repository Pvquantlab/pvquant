"""P6 V2 — tarihli bildirim saatleri (6.2 ve 6.6 ortak; SAF). Son saatler koda gömülmez: geçerlilik tarihli ayardan okunur.

Varsayılanlar (ayar kaydı yoksa):
  • kgup_son_saat      — kural sicilinden (`kurallar.kgup_kesim`: 1.1.2025'ten 15:30, öncesinde 16:00); TPYS'ye kendisi giren katılımcı.
  • byt_son_saat       — 14:30; PYS'ye erişimi olmayan katılımcının BYTM'ye bildirimi (görev paketi A-12; yürürlük başlangıcı kaynakta ayrıca yazmıyor).
  • gun_ici_kapanis_dk — 30; son düzeltme anı = teslim − 30 dk (GİP kapanışı teslimden 60 dk önce + 30 dk; A-13).
  • gop_oteleme_dk     — 0; 1.1.2027'den itibaren en çok 105 (D-25). Öteleme GÖP hatırlatıcılarını kaydırır, KGÜP/EAK son saatini KAYDIRMAZ.
  • fark_esigi_pct     — 5; bitis_uyari_gun — 30; profil — tpys.
Ayar kayıtları yalnız eklenir; aynı ad için `gecerli_bas` ≤ gün olan en yeni kayıt geçerlidir (portföye özel kayıt kuruluş geneline üstün)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from pvquant.ext.turkiye import kurallar as kr
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

IST = ZoneInfo(PIYASA_TZ)
ADLAR = ("kgup_son_saat", "byt_son_saat", "gun_ici_kapanis_dk", "gop_oteleme_dk", "fark_esigi_pct", "bitis_uyari_gun", "profil")
PROFILLER = ("tpys", "bytm")
PROFIL_AD = {"tpys": "TPYS'ye kendisi bildiren", "bytm": "BYTM'ye bildiren (PYS erişimi yok)"}
GOP_OTELEME_AZAMI_DK = 105
GOP_OTELEME_BASLANGIC = date(2027, 1, 1)
SABIT = {"byt_son_saat": ("14:30", "ürün varsayılanı (DUY m.69; BYTM'ye bildirim)"), "gun_ici_kapanis_dk": ("30", "ürün varsayılanı (teslimden 30 dakika önce)"),
         "gop_oteleme_dk": ("0", "öteleme duyurusu girilmedi"), "fark_esigi_pct": ("5", "ürün varsayılanı"), "bitis_uyari_gun": ("30", "ürün varsayılanı"),
         "profil": ("tpys", "ürün varsayılanı")}


class AyarHatasi(ValueError):
    pass


def saat_coz(v: str) -> tuple[int, int]:
    try:
        s, d = str(v).strip().split(":")
        s, d = int(s), int(d)
    except (ValueError, AttributeError):
        raise AyarHatasi("saat SS:DD biçiminde olmalı") from None
    if not (0 <= s <= 23 and 0 <= d <= 59):
        raise AyarHatasi("saat 00:00–23:59 arasında olmalı")
    return s, d


def ayar_dogrula(ad: str, deger, gecerli_bas: date | None = None) -> str:
    """Ayar değerini doğrular ve saklanacak metni döndürür. Geçersizse AyarHatasi."""
    if ad not in ADLAR:
        raise AyarHatasi("ayar adı " + ", ".join(ADLAR) + " içinden olmalı")
    d = str(deger).strip()
    if ad in ("kgup_son_saat", "byt_son_saat"):
        s, dk = saat_coz(d)
        return f"{s:02d}:{dk:02d}"
    if ad == "profil":
        if d not in PROFILLER:
            raise AyarHatasi("profil tpys ya da bytm olmalı")
        return d
    try:
        n = float(d.replace(",", "."))
    except ValueError:
        raise AyarHatasi(f"{ad} sayı olmalı") from None
    if ad == "gop_oteleme_dk":
        if not (0 <= n <= GOP_OTELEME_AZAMI_DK) or n != int(n):
            raise AyarHatasi(f"GÖP ötelemesi 0–{GOP_OTELEME_AZAMI_DK} dakika arasında tam sayı olmalı")
        if n > 0 and gecerli_bas is not None and gecerli_bas < GOP_OTELEME_BASLANGIC:
            raise AyarHatasi("GÖP ötelemesi 1.1.2027'den önceki teslim günlerine girilemez")
        return str(int(n))
    if ad == "gun_ici_kapanis_dk":
        if not (0 <= n <= 240) or n != int(n):
            raise AyarHatasi("gün içi son an 0–240 dakika arasında tam sayı olmalı")
        return str(int(n))
    if ad == "fark_esigi_pct":
        if not (0 < n <= 100):
            raise AyarHatasi("fark eşiği 0'dan büyük, en çok 100 olmalı")
        return f"{n:g}"
    if not (1 <= n <= 365) or n != int(n):
        raise AyarHatasi("bitiş uyarı süresi 1–365 gün arasında tam sayı olmalı")
    return str(int(n))


def _gun(v) -> date:
    return v if isinstance(v, date) and not isinstance(v, datetime) else date.fromisoformat(str(v)[:10])


def ayar(ad: str, gun: date, kayitlar: list[dict] | None = None, portfoy_id: str | None = None) -> dict:
    """`gun` için geçerli ayar: {"ad", "deger", "gecerli_bas", "kaynak", "varsayilan"}. Portföye özel kayıt kuruluş geneline üstündür; aynı düzeyde en yeni
    `gecerli_bas`, eşitlikte en son eklenen kazanır."""
    uygun = [k for k in (kayitlar or []) if k.get("ad") == ad and _gun(k["gecerli_bas"]) <= gun
             and (k.get("portfoy_id") in (None, "") or portfoy_id is None or str(k.get("portfoy_id")) == str(portfoy_id))]
    if uygun:
        def sira(k):
            return (1 if k.get("portfoy_id") not in (None, "") else 0, _gun(k["gecerli_bas"]), str(k.get("olusturma_zamani") or ""))
        k = max(uygun, key=sira)
        return {"ad": ad, "deger": str(k["deger"]), "gecerli_bas": _gun(k["gecerli_bas"]).isoformat(), "kaynak": k.get("kaynak") or "ayar kaydı", "varsayilan": False}
    if ad == "kgup_son_saat":
        (s, dk), gerekce = kr.kgup_kesim(gun)
        return {"ad": ad, "deger": f"{s:02d}:{dk:02d}", "gecerli_bas": None, "kaynak": "kural sicili", "gerekce": gerekce, "varsayilan": True}
    d, kaynak = SABIT[ad]
    return {"ad": ad, "deger": d, "gecerli_bas": None, "kaynak": kaynak, "varsayilan": True}


def son_saat(teslim_gunu: date, profil: str | None = None, kayitlar: list[dict] | None = None, portfoy_id: str | None = None) -> dict:
    """Teslim günü D için D-1 son bildirim anı (TSİ). profil verilmezse tarihli `profil` ayarından okunur."""
    pr = profil or ayar("profil", teslim_gunu, kayitlar, portfoy_id)["deger"]
    if pr not in PROFILLER:
        raise AyarHatasi("profil tpys ya da bytm olmalı")
    a = ayar("kgup_son_saat" if pr == "tpys" else "byt_son_saat", teslim_gunu, kayitlar, portfoy_id)
    s, dk = saat_coz(a["deger"])
    an = datetime.combine(teslim_gunu - timedelta(days=1), datetime.min.time(), IST).replace(hour=s, minute=dk)
    return {"profil": pr, "profil_adi": PROFIL_AD[pr], "saat": a["deger"], "an_tsi": an.isoformat(timespec="minutes"), "an_utc": an.astimezone(ZoneInfo("UTC")).isoformat(timespec="minutes"),
            "teslim_gunu": teslim_gunu.isoformat(), "kaynak": a["kaynak"], "gecerli_bas": a["gecerli_bas"], "varsayilan": a["varsayilan"], "saat_dilimi": PIYASA_TZ}


def gun_ici_son_an(teslim: datetime, kayitlar: list[dict] | None = None, portfoy_id: str | None = None) -> dict:
    """Teslim saati için son düzeltme anı (TSİ): teslim − `gun_ici_kapanis_dk`."""
    t = teslim.astimezone(IST) if teslim.tzinfo is not None else teslim.replace(tzinfo=IST)
    a = ayar("gun_ici_kapanis_dk", t.date(), kayitlar, portfoy_id)
    son = t - timedelta(minutes=int(a["deger"]))
    return {"teslim_tsi": t.isoformat(timespec="minutes"), "son_an_tsi": son.isoformat(timespec="minutes"), "saat": son.strftime("%H:%M"), "dakika": int(a["deger"]),
            "kaynak": a["kaynak"], "gecerli_bas": a["gecerli_bas"], "varsayilan": a["varsayilan"]}


def gop_oteleme(teslim_gunu: date, kayitlar: list[dict] | None = None, portfoy_id: str | None = None) -> dict:
    """GÖP öteleme durumu. Öteleme günlük bir duyurudur: kayıt, GÖP işlem gününe (teslim gününden bir önceki gün) girilir ve yalnız o günü etkiler.
    Öteleme KGÜP/EAK son saatini değiştirmez; yalnız GÖP hatırlatıcıları kayar."""
    islem_gunu = teslim_gunu - timedelta(days=1)
    a = ayar("gop_oteleme_dk", islem_gunu, kayitlar, portfoy_id)
    dk = int(float(a["deger"])) if a["gecerli_bas"] == islem_gunu.isoformat() else 0
    return {"dakika": dk, "islem_gunu": islem_gunu.isoformat(), "kaynak": a["kaynak"] if dk else "öteleme duyurusu girilmedi", "azami_dk": GOP_OTELEME_AZAMI_DK,
            "not": (f"GÖP süreçleri {dk} dakika ötelendi; KGÜP/EAK son saati ötelenmedi." if dk else None)}
