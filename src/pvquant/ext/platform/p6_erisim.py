"""P6 V2 — 6.8 toplayıcı ↔ santral sahibi erişim izni: SAF karar kuralları (DB'siz; servis ve testler aynı işlevi kullanır).

İlke: izin; kullanıcı rolü, alan kapsamı, geçerli üyelik, süre ve kaynak kuruluşun onayıyla KESİŞİR. Salt üyelik hak yaratmaz; salt onay da (üyelik bitmişse)
yetmez. Kuruluşlar arası erişim ayarı kapalıyken hiçbir izin okuma sağlamaz. Sözleşme, fatura ve diğer üyelerin verisi verilebilir alan DEĞİLDİR.
PVQuant izni ile kurum (EPYS/TPYS) kaydı iki ayrı durumdur; kurum şifresi hiçbir formda istenmez."""
from __future__ import annotations

import re
from datetime import date, timedelta

ALANLAR = ("olcum", "tahmin", "kunye")
ALAN_AD = {"olcum": "Gerçekleşen üretim (saatlik)", "tahmin": "Üretim tahmini (saatlik)", "kunye": "Santral bilgileri (kurulu güç, saat dilimi)"}
AZAMI_GUN = 366                     # tek izin en çok bir yıl; uzatma yeni taleptir (ürün kararı)
ROLLER = ("viewer", "editor", "admin")
DURUM_AD = {"bekliyor": "Onay bekliyor", "onaylandi": "Onaylandı", "reddedildi": "Reddedildi", "geri_cekildi": "Geri çekildi", "iptal": "İptal edildi",
            "suresi_doldu": "Süresi doldu", "henuz_baslamadi": "Henüz başlamadı"}
KURUM_KAYDI_AD = {"gorulmedi": "Kurum kaydı görülmedi", "beyan_edildi": "Kurum kaydı beyan edildi", "belge_goruldu": "Kurum kaydına ait belge görüldü"}
NEDEN = {
    "kuruluslar_arasi_kapali": "Kuruluşlar arası erişim bu kurulumda kapalı.",
    "izin_yok": "Bu santral için erişim izni yok.",
    "talep_bekliyor": "Talep, santral sahibinin onayını bekliyor; onaylanmadan veri okunamaz.",
    "reddedildi": "Talep santral sahibi tarafından reddedildi.",
    "geri_cekildi": "Talep geri çekildi.",
    "iptal": "İzin iptal edildi.",
    "henuz_baslamadi": "İznin başlangıç günü gelmedi.",
    "suresi_doldu": "İznin süresi doldu.",
    "kapsam_disi": "İstenen veri izin kapsamında değil.",
    "alan_tanimsiz": "Bu veri türü erişim izniyle verilemez.",
    "uyelik_yok": "Santralin bu portföyde geçerli üyeliği yok; üyelik olmadan izin okuma sağlamaz.",
    "taraf_degil": "Bu izin başka bir kuruluşa ait.",
    "rol_yetersiz": "Bu işlem için rolünüz yeterli değil.",
    "kaynak_santral_yok": "Onayda santral bağlanmamış.",
    "veri_araligi_disi": "İstenen tarih, santral sahibinin izin verdiği veri aralığının dışında.",
    "dis_anahtar": "Dış API anahtarı kuruluşlar arası erişim için kullanılamaz.",
}
# Yetki talep formunun alanları — kurum (EPYS/TPYS) şifresi, kullanıcı adı ya da e-imza İSTENMEZ (KT-804)
TALEP_ALANLARI = ("kaynak_eposta", "santral_tanimi", "amac", "alanlar", "gecerli_bas", "gecerli_bit", "hedef_plant_id")
_EPOSTA = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s.]{2,24}$")


class TalepHatasi(ValueError):
    """Talep doğrulama hatası (API 422)."""


def eposta_maske(eposta: str) -> str:
    """a***@alan.com — tam adres izin satırında saklanmaz."""
    e = (eposta or "").strip().lower()
    if not _EPOSTA.match(e):
        raise TalepHatasi("Santral sahibinin yöneticisine ait geçerli bir e-posta adresi yazın.")
    ad, alan = e.split("@", 1)
    return f"{ad[0]}***@{alan}"


def talep_dogrula(*, amac: str, alanlar, gecerli_bas, gecerli_bit, santral_tanimi: str, bugun: date) -> dict:
    a = (amac or "").strip(); st = (santral_tanimi or "").strip()
    if len(a) < 5 or len(a) > 300:
        raise TalepHatasi("Amacı 5–300 karakterle yazın; santral sahibi onay ekranında bunu görür.")
    if not st or len(st) > 200:
        raise TalepHatasi("Santrali tanımlayın (ad ya da tesis kodu; en çok 200 karakter).")
    al = sorted({str(x) for x in (alanlar or [])})
    if not al:
        raise TalepHatasi("En az bir veri alanı seçin.")
    if not set(al) <= set(ALANLAR):
        raise TalepHatasi(f"Verilebilir alanlar: {', '.join(ALANLAR)}. Sözleşme, fatura ve diğer üyelerin verisi erişim izniyle verilmez.")
    try:
        b = gecerli_bas if isinstance(gecerli_bas, date) else date.fromisoformat(str(gecerli_bas))
        e = gecerli_bit if isinstance(gecerli_bit, date) else date.fromisoformat(str(gecerli_bit))
    except (TypeError, ValueError):
        raise TalepHatasi("Başlangıç ve bitiş günü YYYY-AA-GG biçiminde olmalı; süresiz izin açılamaz.") from None
    if e <= b:
        raise TalepHatasi("Bitiş günü başlangıçtan sonra olmalı (bitiş günü dâhil değildir).")
    if e <= bugun:
        raise TalepHatasi("Bitiş günü geçmişte kalamaz.")
    if (e - b).days > AZAMI_GUN:
        raise TalepHatasi(f"Tek izin en çok {AZAMI_GUN} gün sürer; daha uzun süre için bitişte yeni talep açılır.")
    return {"amac": a, "santral_tanimi": st, "alanlar": al, "gecerli_bas": b, "gecerli_bit": e}


def etkin_durum(izin: dict | None, gun: date) -> str:
    """Saklanan durum + süre: `onaylandi` satırı gününe göre `henuz_baslamadi` / `suresi_doldu` okunur (ayrıca yazılmaz)."""
    if not izin:
        return "izin_yok"
    d = izin.get("durum")
    if d != "onaylandi":
        return str(d)
    b, e = _gun(izin.get("gecerli_bas")), _gun(izin.get("gecerli_bit"))
    if b is not None and gun < b:
        return "henuz_baslamadi"
    if e is not None and gun >= e:
        return "suresi_doldu"
    return "onaylandi"


def _gun(v) -> date | None:
    if v is None or v == "":
        return None
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def karar(izin: dict | None, *, alan: str, gun: date, kiraci: str, rol: str, kuruluslar_arasi: bool, uyelik_gecerli: bool,
          veri_bas: date | None = None, veri_bit: date | None = None, dis_anahtar: bool = False) -> dict:
    """Tek okuma/indirme/önbellek/teslim denetimi. Döner {"izin": bool, "neden": kod|None, "metin": ..., "veri_bas": gün|None, "veri_bit": gün|None}.
    Sıra sabittir; ilk tutmayan koşul nedeni belirler (denetim izine bu kod yazılır)."""
    def ret(kod: str) -> dict:
        return {"izin": False, "neden": kod, "metin": NEDEN[kod], "veri_bas": None, "veri_bit": None}
    if dis_anahtar:
        return ret("dis_anahtar")
    if not kuruluslar_arasi:
        return ret("kuruluslar_arasi_kapali")
    if not izin:
        return ret("izin_yok")
    if str(izin.get("tenant_id")) != str(kiraci):
        return ret("taraf_degil")          # veriyi yalnız talep eden (hedef) kuruluş okur; sahip kendi verisini bu yoldan okumaz
    if rol not in ROLLER:
        return ret("rol_yetersiz")
    if alan not in ALANLAR:
        return ret("alan_tanimsiz")
    d = etkin_durum(izin, gun)
    if d != "onaylandi":
        return ret({"bekliyor": "talep_bekliyor"}.get(d, d if d in NEDEN else "izin_yok"))
    if not izin.get("kaynak_plant_id") or not izin.get("kaynak_tenant_id"):
        return ret("kaynak_santral_yok")
    if alan not in (izin.get("alanlar") or []):
        return ret("kapsam_disi")
    if not uyelik_gecerli:
        return ret("uyelik_yok")
    # veri aralığı: [veri_bas, min(gecerli_bit, yarın+…)) — sahibin onayda seçtiği günden öncesi verilmez
    alt = _gun(izin.get("veri_bas")) or _gun(izin.get("gecerli_bas"))
    ust = _gun(izin.get("gecerli_bit"))
    vb = max(veri_bas, alt) if (veri_bas and alt) else (veri_bas or alt)
    ve = min(veri_bit, ust) if (veri_bit and ust) else (veri_bit or ust)
    if vb is not None and ve is not None and ve <= vb:
        return ret("veri_araligi_disi")
    return {"izin": True, "neden": None, "metin": None, "veri_bas": vb, "veri_bit": ve}


def taraf(izin: dict, kiraci: str) -> str | None:
    if str(izin.get("tenant_id")) == str(kiraci):
        return "hedef"
    if izin.get("kaynak_tenant_id") and str(izin.get("kaynak_tenant_id")) == str(kiraci):
        return "kaynak"
    return None


def islem_karari(izin: dict | None, *, islem: str, kiraci: str, rol: str) -> dict:
    """Durum değiştiren işlemlerin servis kapısı (DB tetikleyicisi aynı kuralı ikinci kez uygular).
    islem: onay | ret | geri_cek | iptal | daralt | kurum_kaydi"""
    def ret(kod: str, metin: str | None = None) -> dict:
        return {"izin": False, "neden": kod, "metin": metin or NEDEN.get(kod, kod)}
    if not izin:
        return ret("izin_yok")
    t = taraf(izin, kiraci)
    if t is None:
        return ret("taraf_degil")
    d = izin.get("durum")
    if islem in ("onay", "ret"):
        if t != "kaynak":
            return ret("taraf_degil", "Talebi yalnız santral sahibi kuruluş karara bağlar.")
        if rol != "admin":
            return ret("rol_yetersiz", "Erişim talebini yalnız santral sahibinin yöneticisi onaylar ya da reddeder.")
        if d != "bekliyor":
            return ret("durum", f"Bu talep karara bağlanamaz: {DURUM_AD.get(d, d)}.")
    elif islem == "geri_cek":
        if t != "hedef":
            return ret("taraf_degil", "Talebi yalnız talep eden kuruluş geri çeker.")
        if rol not in ("editor", "admin"):
            return ret("rol_yetersiz")
        if d != "bekliyor":
            return ret("durum", f"Yalnız bekleyen talep geri çekilir: {DURUM_AD.get(d, d)}.")
    elif islem == "iptal":
        if rol != "admin":
            return ret("rol_yetersiz", "İzni yalnız yönetici iptal eder.")
        if d != "onaylandi":
            return ret("durum", f"Yalnız onaylı izin iptal edilir: {DURUM_AD.get(d, d)}.")
    elif islem == "daralt":
        if t != "kaynak":
            return ret("taraf_degil", "Kapsamı yalnız santral sahibi kuruluş daraltır.")
        if rol != "admin":
            return ret("rol_yetersiz")
        if d not in ("bekliyor", "onaylandi"):
            return ret("durum", f"Kapanmış izin değiştirilemez: {DURUM_AD.get(d, d)}.")
    elif islem == "kurum_kaydi":
        if rol not in ("editor", "admin"):
            return ret("rol_yetersiz")
        if d not in ("bekliyor", "onaylandi"):
            return ret("durum", f"Kapanmış izin değiştirilemez: {DURUM_AD.get(d, d)}.")
    else:
        return ret("islem", "Bilinmeyen işlem.")
    return {"izin": True, "neden": None, "metin": None}


def gorunum(izin: dict, kiraci: str, gun: date) -> dict:
    """İzin satırının tarafa göre süzülmüş görünümü. Hedef taraf sahibin santral kimliğini (kaynak_plant_id) ve iç notunu GÖRMEZ; sahip, hedefin
    iç santral kaydını (hedef_plant_id) görmez. İki durum ayrı alanlardır: `durum` (PVQuant izni) ve `kurum_kaydi` (EPYS/TPYS kaydı beyanı)."""
    t = taraf(izin, kiraci)
    ed = etkin_durum(izin, gun)
    o = {"id": str(izin["id"]), "taraf": t, "durum": izin["durum"], "etkin_durum": ed, "durum_ad": DURUM_AD.get(ed, ed),
         "kurum_kaydi": izin.get("kurum_kaydi"), "kurum_kaydi_ad": KURUM_KAYDI_AD.get(izin.get("kurum_kaydi"), izin.get("kurum_kaydi")),
         "kurum_kaydi_notu": izin.get("kurum_kaydi_notu"),
         "amac": izin["amac"], "santral_tanimi": izin["santral_tanimi"], "alanlar": list(izin.get("alanlar") or []),
         "alan_adlari": [ALAN_AD.get(a, a) for a in (izin.get("alanlar") or [])],
         "gecerli_bas": str(izin["gecerli_bas"]), "gecerli_bit": str(izin["gecerli_bit"]), "veri_bas": (str(izin["veri_bas"]) if izin.get("veri_bas") else None),
         "hedef_kurulus_adi": izin.get("hedef_kurulus_adi"), "hedef_kurulus_kisa_kimlik": str(izin["tenant_id"])[:8], "hedef_portfoy_adi": izin.get("hedef_portfoy_adi"),
         "talep_zamani": _iso(izin.get("talep_zamani")), "karar_zamani": _iso(izin.get("karar_zamani")), "kapanma_zamani": _iso(izin.get("kapanma_zamani")),
         "surum": int(izin.get("surum") or 1),
         "not": "PVQuant izni yalnız PVQuant içindeki veri okumayı düzenler; EPYS ya da TPYS'teki yetki kaydının yerini tutmaz ve onu göstermez."}
    if t == "hedef":
        o["kaynak_iletisim_maske"] = izin.get("kaynak_iletisim_maske")
        o["hedef_portfoy_id"] = str(izin["hedef_portfoy_id"]); o["hedef_plant_id"] = (str(izin["hedef_plant_id"]) if izin.get("hedef_plant_id") else None)
        o["karar_notu"] = izin.get("karar_notu") if izin.get("durum") in ("reddedildi", "onaylandi") else None
    elif t == "kaynak":
        o["kaynak_plant_id"] = str(izin["kaynak_plant_id"]) if izin.get("kaynak_plant_id") else None
        o["karar_notu"] = izin.get("karar_notu")
    return o


def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else (str(v) if v else None)


def varsayilan_bitis(bas: date) -> date:
    return bas + timedelta(days=AZAMI_GUN)
