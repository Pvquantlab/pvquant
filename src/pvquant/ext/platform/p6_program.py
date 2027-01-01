"""P6 V2 — 6.2 portföy KGÜP/EAK (SAF çekirdek). Tek santral üretimi (`kgup.py`, `kgup_service.py`) DEĞİŞMEZ; bu modül onun ÖNÜNE denetim koyar.

Sıra (teknik/02 §6.2):
  1. EAK kaynağı kökü `kurulu_guc` ise («kurulu_guc+olay» dâhil) «EAK kaynağı eksik»: kurulu güç EAK yerine yazılmaz.
  2. Saatlik EAK boşsa kurulu güçle doldurulmaz; eksik saat listesine girer.
  3. KGÜP > EAK, ÜÇ HANEYE yuvarlandıktan sonra karşılaştırılır; ihlalde saat, KGÜP, EAK ve fark listelenir. Olayın düşürdüğü EAK aynı denetime girer.
  4. K-3 beklemede: yalnız engel. Kırpma seçeneği, otomatik kırpma, yeni revizyon YOK.
  5. EAK, AC sınırından büyükse uyarı; program güce göre kırpılmaz; AC sınırı yoksa «kapasite kaynağı DC güç».
  6. Eksik üye 0 sayılmaz: portföy toplamı tamamlanmış gösterilmez, kapsam yazılır.
  7. Koruma: denetimden geçen seri `program_uret`'e verilince çıktı üç haneye yuvarlanmış girdiyle AYNI olmalıdır; değilse dosya üretilmez.
  8. Gece kuralı (01.01.2027): üyenin gece saatlerinde (`gece_saatleri`; konumundan, kgup.gece_saatleri) saatlik EAK 0 yazılır — tek santral yoluyla aynı
     hesap, program değişmez; birim EAK'si üyelerin toplamı olduğundan üyeler ayrı ayrı sıfırlanır. TEİAŞ teyidi yok (kgup.EAK_GECE_NOTU).

Çıktı adları: kurum biçimindeki dosyalar UEVÇB başına ayrı dizinde `KGUP.csv` ve `EAK.csv` (mevcut `kgup.csv_baytlari` ve `kgup.eak_csv_metni` ile, bayt düzeyinde
tek santral dosyasıyla aynı biçim) ve «Resmî şablona uygun, TPYS kabulü denenmedi» etiketi; birleşik CSV/XLSX «PVQuant çalışma dosyası, TPYS'ye yüklenmez».
96 satır yalnız iç hazırlıktır (ortalama güç MW; enerji = MW × dakika / 60). Piyasa sistemine iletim yoktur; durum en çok «indirildi» olur."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from pvquant.ext.turkiye import kgup as kg
from pvquant.zaman import PIYASA_TZ  # tek tanım: pvquant.zaman (saat dilimi bekçisi, v2.599)

IST = ZoneInfo(PIYASA_TZ)
HANE = 3
ETIKET_KURUM = "Resmî şablona uygun, TPYS kabulü denenmedi"
ETIKET_CALISMA = "PVQuant çalışma dosyası, TPYS'ye yüklenmez"
ETIKET_CEYREK = "15 dakikalık iç hazırlık verisi; TPYS dosyası değildir"
ETIKET_TASLAK = "Taslak (hesaplanan); bildirilen program değildir"
ETIKET_BILDIRILEN = "Bildirilen (kullanıcının yüklediği dosyadan)"
DURUM_INDIRILDI = "indirildi"
YUKLEME_ADIMI = "TPYS'de önce UEVÇB'yi ve geçerlilik tarihini seçin, sonra o birimin CSV dosyasını yükleyin. Dosyanın hangi birime ve güne ait olduğu dosyadan okunamaz."
KABUL_KOKLER = ("gecici", "eak_alani", "ac_tavani")
KOK_AD = {"gecici": "geçici kısıt", "eak_alani": "EAK alanı", "ac_tavani": "AC sınırı", "kurulu_guc": "kurulu güç (EAK kaynağı sayılmaz)", "yok": "tanımsız"}
DOGRULANMIS = ("belgeli", "dogrulandi")
SURUM = "p6-program-1"
AZAMI_BAYT = 2 * 1024 * 1024
AZAMI_SATIR = 20000
AZAMI_ACIK_BAYT = 25 * 1024 * 1024      # XLSX bir ZIP'tir: açılmış toplam boyut ve dosya sayısı sınırı (toplu yüklemedeki ile aynı)
AZAMI_ZIP_DOSYA = 2000
COZUNURLUK = (60, 15)


class ProgramHatasi(ValueError):
    """Girdi ya da dosya hatası (API 422)."""


class ProgramEngeli(Exception):
    """Tamamlanmış çıktı verilemez (API 409)."""


# ------------------------------------------------------------------------------------------------ sayı yardımcıları
def yuv(v) -> float | None:
    """Üç haneye yuvarlama — `program_uret` ile aynı işlev (np.round); karşılaştırmalar yalnız bu değerlerle yapılır."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    r = float(np.round(f, HANE))
    return 0.0 if r == 0 else r


def tr(v, hane: int = HANE) -> str:
    """Türkçe sayı metni (ondalık virgül), sondaki sıfırlar atılır: 7.001 → «7,001», 7.0 → «7»."""
    if v is None:
        return "—"
    s = f"{float(v):.{hane}f}".rstrip("0").rstrip(".")
    return ("0" if s in ("", "-0") else s).replace(".", ",")


def enerji_mwh(mw: float, dakika: int) -> float:
    """Ortalama güç (MW) → enerji (MWh): MW × dakika / 60. 60 dk'da 80 MW = 80 MWh; 15 dk'da 80 MW = 20 MWh."""
    return float(mw) * float(dakika) / 60.0


def saat_araliklari(saatler: list[int]) -> str:
    """[10, 11, 12, 15] → «10:00–12:00, 15:00»."""
    s = sorted({int(h) for h in saatler}); out = []; i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and s[j + 1] == s[j] + 1:
            j += 1
        out.append(f"{s[i]:02d}:00" if i == j else f"{s[i]:02d}:00–{s[j]:02d}:00")
        i = j + 1
    return ", ".join(out)


def dizin_adi(tur: str, kod: str) -> str:
    """Birim dizini: kodun dosya adına uygun hâli; uygun olmayan karakter varsa çakışmayı önlemek için kısa özet eklenir. Baştaki sıfırlar korunur."""
    k = str(kod)
    sade = re.sub(r"[^A-Za-z0-9_-]", "_", k)
    if sade != k or not sade:
        sade = (sade or "birim") + "-" + hashlib.sha256(k.encode("utf-8")).hexdigest()[:6]
    return f"{tur}_{sade}"


# ------------------------------------------------------------------------------------------------ üye denetimi
def eak_kaynagi(u: dict) -> dict:
    """Üyenin EAK kaynağı: tek santral yolundaki ad (`gecici` | `eak_alani` | `ac_tavani` | `kurulu_guc`) ve olay varsa `+olay` eki. Kök, `+`dan önceki bölümdür."""
    b = dict(u.get("eak") or {})
    kaynak = str(b.get("kaynak") or "yok")
    if (u.get("olay") or {}) and "+olay" not in kaynak:
        kaynak += "+olay"
    kok = kaynak.split("+")[0]
    return {"kaynak": kaynak, "kok": kok, "kok_adi": KOK_AD.get(kok, kok), "gecerli": kok in KABUL_KOKLER, "taban_mw": yuv(b.get("eak_mw")), "olayli": "+olay" in kaynak,
            "bitis": b.get("bitis")}


def _eak_ham(u: dict, kaynak: dict, ham_k: list | None = None) -> list[float | None]:
    """Saatlik ham EAK (MW): açık saatlik seri verilmişse o (boş saat boş kalır); yoksa taban − olay düşümü. Geçersiz kaynakta hiçbir saat doldurulmaz.
    01.01.2027 — gece kuralı, tek santral yoluyla (kgup.program_uret) AYNI: `gece_saatleri` (kgup.gece_saatleri çıktısı) verilmişse o saatlerde EAK 0.
    Kural programı düşürmez: programı (üç haneye yuvarlanmış) 0'dan büyük saat gece sayılmaz; programı olmayan saate dokunulmaz (üye zaten eksiktir).
    Açık saatlik seri (`eak_saatlik_mw`) çağıranın beyanıdır, gece kuralı uygulanmaz. Anahtar yoksa ya da None ise gece ayrımı yapılmaz."""
    if not kaynak["gecerli"]:
        return [None] * 24
    acik = u.get("eak_saatlik_mw")
    if acik is not None:
        return [(None if (i >= len(acik) or acik[i] is None) else float(acik[i])) for i in range(24)]
    taban = (u.get("eak") or {}).get("eak_mw")
    if taban is None:
        return [None] * 24
    olay = {int(h): v for h, v in (u.get("olay") or {}).items()}
    seri: list[float | None] = [max(float(taban) - float((olay.get(h) or {}).get("toplam_mw") or 0.0), 0.0) for h in range(24)]
    for h in sorted({int(x) for x in (u.get("gece_saatleri") or []) if 0 <= int(x) <= 23}):
        kh = yuv(ham_k[h]) if ham_k is not None and h < len(ham_k) else None
        if kh is not None and kh <= 0:
            seri[h] = 0.0
    return seri


def uye_denetle(u: dict) -> dict:
    """Bir üyenin ham serisini `program_uret` ÖNCESİNDE denetler. Hiçbir değeri değiştirmez, kırpmaz, doldurmaz.
    Girdi: plant_id, ad, uevcb, uevcb_dogrulama, segment, kurulu_guc_mw, ac_mw, eak{eak_mw, kaynak}, olay{saat: {toplam_mw, gerekce}}, kgup_mw[24] (None = yok),
    isteğe bağlı eak_saatlik_mw[24], veri{tur, neden}, uyelik_onay, tpys (False ise santral adına kurum dosyası üretilmez), sorumlu, yon.
    01.01.2027: isteğe bağlı gece_saatleri — saatlik EAK kurulurken (_eak_ham) gece saatlerine 0 yazılır, program değişmez; anahtar var ve None ise
    (konum okunamadı) gece ayrımı yapılmaz ve üye uyarısına yazılır."""
    kap = float(u.get("kurulu_guc_mw") or 0.0); ac = u.get("ac_mw"); ac = float(ac) if ac not in (None, "") else None
    kaynak = eak_kaynagi(u)
    veri = dict(u.get("veri") or {"tur": "yerel", "neden": None})
    ham_k = list(u.get("kgup_mw") or [None] * 24); ham_k = (ham_k + [None] * 24)[:24]
    ham_e = _eak_ham(u, kaynak, ham_k)
    engeller: list[dict] = []; uyarilar: list[str] = []
    if "gece_saatleri" in u and u["gece_saatleri"] is None:   # 01.01.2027: geri düşüm görünür — gece saatleri ayrılamadı, EAK 24 saate yazıldı
        uyarilar.append(kg.EAK_GECE_KONUM_YOK_NOTU)
    uevcb = str(u["uevcb"]).strip() if u.get("uevcb") not in (None, "") else None
    ad = u.get("ad") or "?"

    if u.get("uyelik_onay") not in (None, "onaylandi"):
        engeller.append({"kod": "uyelik_onaysiz", "metin": "Üyelik onaylanmadı; onaylanmamış üyenin programı kurum biçiminde dosyaya girmez."})
    if uevcb is None:
        engeller.append({"kod": "kimlik_eksik", "metin": "UEVÇB kodu yok; program bir birime bağlanamıyor."})
    if str(u.get("yon") or "uretim") != "uretim":
        engeller.append({"kod": "yon_desteklenmiyor", "metin": "Tüketim birimi desteklenmiyor; yalnız üretim birimi için program üretilir."})
    if veri.get("tur") == "yok":
        engeller.append({"kod": "veri_yok", "metin": "Program verisi okunamadı: " + str(veri.get("neden") or "tahmin yok")})
        ham_k = [None] * 24
    if not kaynak["gecerli"]:
        engeller.append({"kod": "eak_kaynagi_eksik",
                         "metin": f"EAK kaynağı eksik: EAK alanı, geçici kısıt ve AC sınırı boş. Kurulu güç ({tr(kap)} MW) EAK yerine yazılmaz."})
    k = [yuv(x) for x in ham_k]; e = [yuv(x) for x in ham_e]
    eksik_k = [h for h in range(24) if k[h] is None]
    eksik_e = [h for h in range(24) if e[h] is None] if kaynak["gecerli"] else []
    if eksik_k and veri.get("tur") != "yok":
        engeller.append({"kod": "eksik_program", "saatler": eksik_k,
                         "metin": f"{saat_araliklari(eksik_k)} için program değeri yok; eksik saate 0 yazılmaz."})
    if eksik_e:
        engeller.append({"kod": "eksik_eak", "saatler": eksik_e,
                         "metin": f"{saat_araliklari(eksik_e)} için EAK değeri boş; boş saat kurulu güçle doldurulmaz."})
    negatif = [h for h in range(24) if k[h] is not None and k[h] < 0]
    if negatif:
        engeller.append({"kod": "isaret", "saatler": negatif, "metin": f"Üretim birimi için değer 0'dan küçük olamaz ({saat_araliklari(negatif)})."})
    ihlaller = [{"saat": h, "kgup_mw": k[h], "eak_mw": e[h], "fark_mw": yuv(k[h] - e[h])} for h in range(24) if k[h] is not None and e[h] is not None and k[h] > e[h]]
    if ihlaller:
        ilk = ihlaller[0]
        engeller.append({"kod": "kgup_eak_asimi", "saatler": [i["saat"] for i in ihlaller],
                         "metin": (f"KGÜP, EAK'nin üstünde ({len(ihlaller)} saat). İlk ihlal {ilk['saat']:02d}:00: KGÜP {tr(ilk['kgup_mw'])} MW, EAK {tr(ilk['eak_mw'])} MW, "
                                   f"fark {tr(ilk['fark_mw'])} MW. Değer kendiliğinden düşürülmez; programı ya da EAK kaydını düzeltin.")})
    kap_y = yuv(kap)
    asim = [h for h in range(24) if k[h] is not None and kap_y and k[h] > kap_y]
    if asim:
        engeller.append({"kod": "kapasite_asimi", "saatler": asim,
                         "metin": f"Program kurulu gücün ({tr(kap)} MW) üstünde ({saat_araliklari(asim)}). Program güce göre kırpılmaz."})
    if ac is not None:
        ust = [h for h in range(24) if e[h] is not None and e[h] > yuv(ac)]
        if ust:
            uyarilar.append(f"EAK, AC sınırının üstünde: EAK {tr(max(e[h] for h in ust))} MW, AC sınırı {tr(ac)} MW ({saat_araliklari(ust)}).")
        kapasite = {"kurulu_guc_mw": kap_y, "ac_mw": yuv(ac), "kaynak": "AC sınırı"}
    else:
        kapasite = {"kurulu_guc_mw": kap_y, "ac_mw": None, "kaynak": "DC güç"}
        uyarilar.append("Kapasite kaynağı DC güç: AC sınırı girilmemiş.")
    if uevcb is not None and u.get("uevcb_dogrulama") not in DOGRULANMIS:
        uyarilar.append("UEVÇB kodu beyana dayanıyor; santral bilgilerinde belgeyle doğrulanmadı.")
    if kaynak["olayli"]:
        n = len(u.get("olay") or {})
        uyarilar.append(f"Olay kaydı {n} saatte EAK'yi düşürüyor; denetim düşürülmüş EAK ile yapıldı.")
    tpys = u.get("tpys") is not False
    durum = "kapsam_disi" if not tpys else ("engelli" if engeller else "tamam")
    toplam = yuv(sum(x for x in k if x is not None)) if not eksik_k else None
    return {"plant_id": str(u.get("plant_id")), "ad": ad, "uevcb": uevcb, "uevcb_dogrulama": u.get("uevcb_dogrulama") or "yok", "segment": u.get("segment"),
            "durum": durum, "tpys": tpys, "sorumlu": u.get("sorumlu"),
            "saatler": [{"saat": h, "kgup_mw": k[h], "eak_mw": e[h]} for h in range(24)],
            "toplam_mwh": toplam, "kismi_toplam_mwh": yuv(sum(x for x in k if x is not None)) if any(x is not None for x in k) else None,
            "eksik_program_saatleri": eksik_k if veri.get("tur") != "yok" else list(range(24)), "eksik_eak_saatleri": eksik_e, "ihlaller": ihlaller,
            "engeller": engeller, "uyarilar": uyarilar, "eak": kaynak, "kapasite": kapasite, "veri": veri, "kosu": u.get("kosu"),
            "gerekce": {str(h): {g: yuv(mw) for g, mw in ((v or {}).get("gerekce") or {}).items()} for h, v in (u.get("olay") or {}).items()},
            "uyelik_onay": u.get("uyelik_onay")}


# ------------------------------------------------------------------------------------------------ koruma ve birimler
def koruma(saatler: list[dict], gun: date, uevcb: str, kurulu_guc_mw: float) -> dict:
    """Denetimden geçen seri mevcut `kgup.program_uret`'e verilir; çıktı üç haneye yuvarlanmış girdiyle aynı değilse dosya üretilmez (kırpma olmuş demektir)."""
    idx = kg.piyasa_gunu(gun.isoformat())
    k = pd.Series([float(s["kgup_mw"]) for s in saatler], index=idx); e = pd.Series([float(s["eak_mw"]) for s in saatler], index=idx)
    son = kg.program_uret(k, gun.isoformat(), uevcb, float(kurulu_guc_mw), eak_mw=e, kantil=None)
    farklar = []
    for i, r in enumerate(son.tablo.itertuples()):
        if abs(float(r.kgup_mwh) - saatler[i]["kgup_mw"]) > 1e-9 or abs(float(r.eak_mw) - saatler[i]["eak_mw"]) > 1e-9:
            farklar.append({"saat": int(r.saat), "girdi_kgup_mw": saatler[i]["kgup_mw"], "cikti_kgup_mw": float(r.kgup_mwh), "girdi_eak_mw": saatler[i]["eak_mw"],
                            "cikti_eak_mw": float(r.eak_mw)})
    return {"tamam": not farklar and not son.eksik_saatler and len(son.tablo) == 24, "farklar": farklar, "tablo": son.tablo, "sicrama_saatleri": son.sicrama_saatleri}


def eak_gerekce_denetimi(eak_csv: str, kurulu_guc_mw: float) -> list[str]:
    """EAK.csv satırlarında Miktar + iç tüketim + gerekçe sütunları kurulu güce eşit mi? Tutmuyorsa UYARI (engel değil)."""
    uy = []; sapan = []
    for r in csv.DictReader(io.StringIO(eak_csv.replace("\r\n", "\n"))):
        top = sum(float(r[c] or 0) for c in kg.EAK_KOLONLAR[1:])
        if abs(top - float(kurulu_guc_mw)) > 0.0015:
            sapan.append(int(r["Saat"]))
    if sapan:
        uy.append(f"EAK dosyasında EAK + iç tüketim + gerekçe toplamı kurulu güce ({tr(kurulu_guc_mw)} MW) eşit değil ({saat_araliklari(sapan)}); gerekçe sütunlarını denetleyin.")
    return uy


def _dosya(yol: str, ad: str, icerik: str, etiket: str) -> dict:
    b = icerik.encode("utf-8")
    return {"ad": ad, "yol": yol, "icerik": icerik, "sha256": hashlib.sha256(b).hexdigest(), "bayt": len(b), "etiket": etiket}


def _birim_dosyalari(dizin: str, tablo: pd.DataFrame, kurulu_guc_mw: float, gerekce_saat: dict | None) -> dict:
    kgup = kg.csv_baytlari(tablo, kg.Sablon()).decode("utf-8")          # resmî varsayılan şablon: «Saat,Miktar», HH:00, LF, BOM yok
    eak = kg.eak_csv_metni(tablo, float(kurulu_guc_mw), gerekce_saat=gerekce_saat or None)   # 8 sütun, saat 0–23, CRLF, BOM yok
    return {"kgup": _dosya(f"{dizin}/KGUP.csv", "KGUP.csv", kgup, ETIKET_KURUM), "eak": _dosya(f"{dizin}/EAK.csv", "EAK.csv", eak, ETIKET_KURUM)}


def birimleri_kur(uyeler: list[dict], gun: date) -> list[dict]:
    """Üyeleri UEVÇB koduna göre birimlere toplar (kod METİNDİR; «001» ≠ «1»). Aynı birime birden çok santral yalnız HEPSİNİN eşlemesi künyede doğrulanmışsa
    birleştirilir. Birim değeri = üyelerin dosyaya yazılacak (üç haneli) değerlerinin toplamı; birim EAK'si üyelerin EAK toplamı. Bir üyesi eksik birim tamamlanmaz."""
    kodlar: dict[str, list[dict]] = {}
    for u in uyeler:
        if u["durum"] == "kapsam_disi" or u["uevcb"] is None:
            continue
        kodlar.setdefault(u["uevcb"], []).append(u)
    birimler = []
    for kod in sorted(kodlar):
        uy = kodlar[kod]; engeller: list[dict] = []; uyarilar: list[str] = []
        eksik_uye = [x for x in uy if x["durum"] != "tamam"]
        if eksik_uye:
            engeller.append({"kod": "uye_eksik", "metin": f"{len(eksik_uye)} üyenin denetimi geçmedi: " + ", ".join(x["ad"] for x in eksik_uye) + "."})
        dogrulanmamis = [x for x in uy if x["uevcb_dogrulama"] not in DOGRULANMIS]
        if len(uy) > 1 and dogrulanmamis:
            engeller.append({"kod": "esleme_dogrulanmadi",
                             "metin": (f"{len(uy)} santral aynı UEVÇB koduna bağlı ama {len(dogrulanmamis)} santralin eşlemesi santral bilgilerinde doğrulanmadı; "
                                       "doğrulanmamış eşlemeyle birleştirme yapılmaz.")})
        kap = float(sum(x["kapasite"]["kurulu_guc_mw"] or 0.0 for x in uy))
        dizin = dizin_adi("UEVCB", kod)
        b = {"uevcb": kod, "tur": "birim", "dizin": dizin, "uyeler": [x["plant_id"] for x in uy], "uye_adlari": [x["ad"] for x in uy],
             "esleme": "tek santral" if len(uy) == 1 else "doğrulanmış birleşim", "kurulu_guc_mw": yuv(kap), "saatler": None, "toplam_mwh": None,
             "eak_mw_saat_toplami": None, "dosyalar": None, "engeller": engeller, "uyarilar": uyarilar, "sicrama_saatleri": []}
        if not engeller:
            saatler = [{"saat": h, "kgup_mw": yuv(sum(x["saatler"][h]["kgup_mw"] for x in uy)), "eak_mw": yuv(sum(x["saatler"][h]["eak_mw"] for x in uy))} for h in range(24)]
            kr_ = koruma(saatler, gun, kod, kap)
            if not kr_["tamam"]:
                engeller.append({"kod": "koruma", "saatler": [f["saat"] for f in kr_["farklar"]],
                                 "metin": "Koruma denetimi: üretim işlevinin çıktısı denetlenen girdiyle aynı değil; dosya üretilmedi."})
            else:
                gerekce: dict[int, dict] = {}
                for x in uy:
                    for h, g in (x.get("gerekce") or {}).items():
                        d = gerekce.setdefault(int(h), {})
                        for ad, mw in g.items():
                            d[ad] = d.get(ad, 0.0) + float(mw or 0.0)
                b["dosyalar"] = _birim_dosyalari(dizin, kr_["tablo"], kap, gerekce)
                b["saatler"] = saatler
                b["toplam_mwh"] = yuv(sum(s["kgup_mw"] for s in saatler)); b["eak_mw_saat_toplami"] = yuv(sum(s["eak_mw"] for s in saatler))
                b["sicrama_saatleri"] = kr_["sicrama_saatleri"]
                uyarilar.extend(eak_gerekce_denetimi(b["dosyalar"]["eak"]["icerik"], kap))
                if kr_["sicrama_saatleri"]:
                    uyarilar.append(f"Saatler arası değişim {kg.SICRAMA_ESIK_MWH:g} MWh ve üstü ({saat_araliklari(kr_['sicrama_saatleri'])}); 15 dakikalık satır bu çıktıda üretilmez.")
        b["durum"] = "engelli" if engeller else "tamam"
        birimler.append(b)
    return birimler


def topluluk_kur(birimler: list[dict], tanim: dict | None, gun: date) -> dict | None:
    """Topluluk birimi: değer ELLE GİRİLMEZ; alt birimlerin DOSYAYA YAZILAN (üç haneli) değerlerinin saatlik toplamıdır. Alt birimlerden biri eksikse topluluk
    dosyası üretilmez ve eksik alt birim sayısı yazılır. Sıra: önce alt birimler, sonra topluluk."""
    if not tanim:
        return None
    kod = str(tanim.get("kod") or "").strip()
    alt = [str(a).strip() for a in (tanim.get("alt") or []) if str(a).strip()]
    if not kod or not alt:
        raise ProgramHatasi("Topluluk için kod ve en az bir alt UEVÇB gerekli.")
    if len(set(alt)) != len(alt):
        raise ProgramHatasi("Topluluk tanımında aynı alt UEVÇB iki kez yazılmış.")
    if kod in alt:
        raise ProgramHatasi("Topluluk kodu kendi alt birimi olamaz.")
    harita = {b["uevcb"]: b for b in birimler}
    eksik = [a for a in alt if a not in harita or harita[a]["durum"] != "tamam"]
    dizin = dizin_adi("TOPLULUK", kod)
    t = {"uevcb": kod, "tur": "topluluk", "dizin": dizin, "alt": alt, "eksik_alt": eksik, "saatler": None, "toplam_mwh": None, "eak_mw_saat_toplami": None, "dosyalar": None,
         "engeller": [], "uyarilar": [], "not": "Topluluk değeri alt birim dosyalarına yazılan değerlerin toplamıdır; elle değiştirilemez. Yükleme sırası: önce alt birimler, sonra topluluk."}
    if eksik:
        t["engeller"].append({"kod": "alt_birim_eksik", "metin": f"Topluluk için {len(eksik)} alt UEVÇB'nin verisi eksik ({', '.join(eksik)}); topluluk dosyası üretilmedi."})
        t["durum"] = "engelli"
        return t
    kap = float(sum(harita[a]["kurulu_guc_mw"] or 0.0 for a in alt))
    saatler = [{"saat": h, "kgup_mw": yuv(sum(harita[a]["saatler"][h]["kgup_mw"] for a in alt)), "eak_mw": yuv(sum(harita[a]["saatler"][h]["eak_mw"] for a in alt))} for h in range(24)]
    kr_ = koruma(saatler, gun, kod, kap)
    if not kr_["tamam"]:
        t["engeller"].append({"kod": "koruma", "metin": "Koruma denetimi: üretim işlevinin çıktısı alt birim toplamıyla aynı değil; topluluk dosyası üretilmedi."})
        t["durum"] = "engelli"
        return t
    gerekce: dict[int, dict] = {}
    for a in alt:
        for r in csv.DictReader(io.StringIO(harita[a]["dosyalar"]["eak"]["icerik"].replace("\r\n", "\n"))):
            d = gerekce.setdefault(int(r["Saat"]), {})
            for ad in kg.EAK_GEREKCE:
                if r.get(ad):
                    d[ad] = d.get(ad, 0.0) + float(r[ad])
    t.update({"saatler": saatler, "toplam_mwh": yuv(sum(s["kgup_mw"] for s in saatler)), "eak_mw_saat_toplami": yuv(sum(s["eak_mw"] for s in saatler)),
              "kurulu_guc_mw": yuv(kap), "dosyalar": _birim_dosyalari(dizin, kr_["tablo"], kap, gerekce), "durum": "tamam"})
    return t


def uzlasma(uyeler: list[dict], birimler: list[dict]) -> dict:
    """Üye listesi ↔ santral toplamı ↔ birim toplamı ↔ portföy toplamı. Eksik üye varken portföy toplamı YAZILMAZ; yalnız kapsam ve «kısmi toplam» verilir."""
    kapsamdaki = [u for u in uyeler if u["durum"] != "kapsam_disi"]
    tamam = [u for u in kapsamdaki if u["durum"] == "tamam"]
    uye_top = yuv(sum(u["toplam_mwh"] for u in tamam)) if tamam else None
    tamam_birim = [b for b in birimler if b["durum"] == "tamam"]
    birim_top = yuv(sum(b["toplam_mwh"] for b in tamam_birim)) if tamam_birim else None
    tam = bool(kapsamdaki) and len(tamam) == len(kapsamdaki) and len(tamam_birim) == len(birimler) and bool(birimler)
    birimdeki = {p for b in tamam_birim for p in b["uyeler"]}
    birim_uye_top = yuv(sum(u["toplam_mwh"] for u in tamam if u["plant_id"] in birimdeki)) if tamam_birim else None
    fark = yuv(birim_top - birim_uye_top) if (birim_top is not None and birim_uye_top is not None) else None
    return {"uye_sayisi": len(kapsamdaki), "tamam_uye": len(tamam), "kapsam": f"{len(tamam)}/{len(kapsamdaki)}", "kapsam_disi_uye": len(uyeler) - len(kapsamdaki),
            "birim_sayisi": len(birimler), "tamam_birim": len(tamam_birim),
            "uye_toplami_mwh": uye_top if tam else None, "birim_toplami_mwh": birim_top if tam else None, "portfoy_toplami_mwh": birim_top if tam else None,
            "kismi_toplam_mwh": None if tam else uye_top,
            "kismi_not": None if tam else ("Eksik üye var; portföy toplamı tamamlanmış sayılmaz. Kısmi toplam yalnız denetimi geçen üyelerin toplamıdır; eksik üye 0 sayılmadı."
                                           if kapsamdaki else "Bu gün için kapsamda üye yok."),
            "birim_eksi_uye_mwh": fark, "tutarli": (fark is not None and abs(fark) < 0.0005) if tamam_birim else None}


def sonuc_kur(uye_girdileri: list[dict], gun: date, portfoy: dict | None = None, topluluk: dict | None = None, baglam: dict | None = None) -> dict:
    """Portföy KGÜP/EAK çalışma sonucu (JSON'a yazılabilir anlık görüntü). `durum`: tamam | kismi | engelli | bos."""
    uyeler = sorted((uye_denetle(u) for u in uye_girdileri), key=lambda x: (x["uevcb"] or "~", x["ad"], x["plant_id"]))
    birimler = birimleri_kur(uyeler, gun)
    top = topluluk_kur(birimler, topluluk, gun)
    uz = uzlasma(uyeler, birimler)
    kapsamdaki = [u for u in uyeler if u["durum"] != "kapsam_disi"]
    if not kapsamdaki:
        durum = "bos"
    elif uz["portfoy_toplami_mwh"] is not None and (top is None or top["durum"] == "tamam"):
        durum = "tamam"
    elif any(b["durum"] == "tamam" for b in birimler):
        durum = "kismi"
    else:
        durum = "engelli"
    eksikler = []
    for u in uyeler:
        for e in u["engeller"]:
            eksikler.append({"duzey": "uye", "uevcb": u["uevcb"], "ad": u["ad"], "plant_id": u["plant_id"], "kod": e["kod"], "metin": e["metin"], "saatler": e.get("saatler")})
        if u["durum"] == "kapsam_disi":
            eksikler.append({"duzey": "uye", "uevcb": u["uevcb"], "ad": u["ad"], "plant_id": u["plant_id"], "kod": "kapsam_disi",
                             "metin": "Santral adına TPYS dosyası üretilmez; bildirim sorumlusu: " + str(u.get("sorumlu") or "görevli tedarik şirketi ya da toplayıcı (adı girilmemiş)") + "."})
    for b in birimler + ([top] if top else []):
        for e in b["engeller"]:
            if e["kod"] != "uye_eksik":
                eksikler.append({"duzey": b["tur"], "uevcb": b["uevcb"], "ad": None, "plant_id": None, "kod": e["kod"], "metin": e["metin"], "saatler": e.get("saatler")})
    return {"surum": SURUM, "gun": gun.isoformat(), "saat_dilimi": PIYASA_TZ, "birim": "MW (saatlik ortalama güç); saatlik dilimde MWh ile aynı sayı", "durum": durum,
            "etiket": ETIKET_TASLAK, "portfoy": portfoy or {}, "uyeler": uyeler, "birimler": birimler, "topluluk": top, "uzlasma": uz, "eksikler": eksikler,
            "k3": {"durum": "beklemede", "not": "KGÜP, EAK'yi aşıyorsa çıktı yalnız engellenir. Değer kendiliğinden ya da düğmeyle düşürülmez; yeni revizyon oluşturulmaz."},
            "etiketler": {"kurum": ETIKET_KURUM, "calisma": ETIKET_CALISMA, "ceyrek": ETIKET_CEYREK}, "yukleme_adimi": YUKLEME_ADIMI,
            "iletim": "PVQuant piyasa sistemine dosya iletmez. Dosyayı kullanıcı kendi sisteminden yükler; durum en çok «indirildi» olur.", "baglam": baglam or {}}


# ------------------------------------------------------------------------------------------------ dışa aktarım
def _ust_bilgi(s: dict) -> list[str]:
    p = s.get("portfoy") or {}
    return [ETIKET_CALISMA, f"Portföy: {p.get('ad', '')}", f"Teslim günü (TSİ): {s['gun']}", "Birim: MW (saatlik ortalama güç); enerji MWh = MW × dakika / 60",
            f"Durum: {s['durum']}", f"Kapsam: {s['uzlasma']['kapsam']} üye", f"Kayıt sürümü: {(s.get('baglam') or {}).get('kayit_surumu', 'kaydedilmedi')}"]


def calisma_csv(s: dict) -> bytes:
    """Birleşik çalışma dosyası (CSV, UTF-8 BOM, `;`). İlk satırlar `#` ile başlayan etiket satırlarıdır; TPYS'ye yüklenmez. Eksik değer BOŞ hücredir, 0 değildir."""
    cikti = io.StringIO()
    for hat in _ust_bilgi(s):
        cikti.write("# " + hat + "\n")
    w = csv.writer(cikti, delimiter=";", lineterminator="\n")
    w.writerow(["uevcb", "santral", "saat_tsi", "kgup_mw", "eak_mw", "uye_durumu", "eak_kaynagi", "veri_kaynagi"])
    for u in s["uyeler"]:
        for r in u["saatler"]:
            w.writerow([u["uevcb"] or "", u["ad"], f"{r['saat']:02d}:00", "" if r["kgup_mw"] is None else tr(r["kgup_mw"]), "" if r["eak_mw"] is None else tr(r["eak_mw"]),
                        u["durum"], u["eak"]["kaynak"], (u.get("veri") or {}).get("tur", "")])
    return cikti.getvalue().encode("utf-8-sig")


def ceyrek_satirlari(s: dict) -> list[dict]:
    """15 dakikalık İÇ HAZIRLIK: her tamam üyenin her saati dört çeyreğe açılır; çeyrek değeri AYNI ortalama güçtür (MW), enerjisi MW × 15 / 60.
    Dört çeyreğin enerjisi saatlik enerjiye eşittir. Kurum dosyası DEĞİLDİR."""
    out = []
    for u in s["uyeler"]:
        if u["durum"] != "tamam":
            continue
        for r in u["saatler"]:
            for q in range(4):
                out.append({"uevcb": u["uevcb"], "santral": u["ad"], "baslangic_tsi": f"{s['gun']}T{r['saat']:02d}:{q * 15:02d}:00+03:00", "sure_dk": 15,
                            "kgup_mw": r["kgup_mw"], "eak_mw": r["eak_mw"], "kgup_mwh": enerji_mwh(r["kgup_mw"], 15)})
    return out


def ceyrek_csv(s: dict) -> bytes:
    cikti = io.StringIO()
    cikti.write("# " + ETIKET_CEYREK + "\n# " + ETIKET_CALISMA + "\n# Teslim günü (TSİ): " + s["gun"] + "\n# Çeyrek değeri ortalama güçtür (MW); enerji = MW × 15 / 60\n")
    w = csv.writer(cikti, delimiter=";", lineterminator="\n")
    w.writerow(["uevcb", "santral", "baslangic_tsi", "sure_dk", "kgup_mw", "eak_mw", "kgup_mwh"])
    for r in ceyrek_satirlari(s):
        w.writerow([r["uevcb"], r["santral"], r["baslangic_tsi"], r["sure_dk"], tr(r["kgup_mw"]), tr(r["eak_mw"]), tr(r["kgup_mwh"], 6)])
    return cikti.getvalue().encode("utf-8-sig")


def calisma_xlsx(s: dict) -> bytes:
    """Birleşik çalışma dosyası (XLSX): «Çalışma», «Birimler», «Eksikler» sayfaları. Gizli sayfa yok. Eksik değer boş hücredir."""
    import xlsxwriter
    tampon = io.BytesIO()
    wb = xlsxwriter.Workbook(tampon, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})   # metin hiçbir koşulda formül ya da bağlantıya çevrilmez
    wb.set_properties({"title": ETIKET_CALISMA, "created": datetime(2000, 1, 1)})
    kalin = wb.add_format({"bold": True}); sayi = wb.add_format({"num_format": "0.000"})
    ws = wb.add_worksheet("Çalışma")
    for i, hat in enumerate(_ust_bilgi(s)):
        ws.write_string(i, 0, hat, kalin if i == 0 else None)
    r0 = len(_ust_bilgi(s)) + 1
    for j, b in enumerate(["UEVÇB", "Santral", "Saat (TSİ)", "KGÜP (MW)", "EAK (MW)", "Üye durumu", "EAK kaynağı", "Veri kaynağı"]):
        ws.write_string(r0, j, b, kalin)
    i = r0 + 1
    for u in s["uyeler"]:
        for r in u["saatler"]:
            ws.write_string(i, 0, u["uevcb"] or ""); ws.write_string(i, 1, u["ad"]); ws.write_string(i, 2, f"{r['saat']:02d}:00")
            if r["kgup_mw"] is not None:
                ws.write_number(i, 3, r["kgup_mw"], sayi)
            if r["eak_mw"] is not None:
                ws.write_number(i, 4, r["eak_mw"], sayi)
            ws.write_string(i, 5, u["durum"]); ws.write_string(i, 6, u["eak"]["kaynak"]); ws.write_string(i, 7, (u.get("veri") or {}).get("tur", ""))
            i += 1
    ws.set_column(0, 1, 22); ws.set_column(2, 7, 16)
    wb2 = wb.add_worksheet("Birimler")
    for j, b in enumerate(["Birim", "Tür", "Durum", "Toplam (MWh)", "EAK MW·saat", "Üyeler", "Dosya etiketi"]):
        wb2.write_string(0, j, b, kalin)
    for i, b in enumerate(s["birimler"] + ([s["topluluk"]] if s.get("topluluk") else []), start=1):
        wb2.write_string(i, 0, b["uevcb"]); wb2.write_string(i, 1, b["tur"]); wb2.write_string(i, 2, b["durum"])
        if b["toplam_mwh"] is not None:
            wb2.write_number(i, 3, b["toplam_mwh"], sayi); wb2.write_number(i, 4, b["eak_mw_saat_toplami"], sayi)
        wb2.write_string(i, 5, ", ".join(b.get("uye_adlari") or b.get("alt") or [])); wb2.write_string(i, 6, ETIKET_KURUM if b["dosyalar"] else "dosya üretilmedi")
    wb2.set_column(0, 6, 24)
    ws3 = wb.add_worksheet("Eksikler")
    for j, b in enumerate(["Düzey", "UEVÇB", "Santral", "Konu", "Açıklama"]):
        ws3.write_string(0, j, b, kalin)
    for i, e in enumerate(s["eksikler"], start=1):
        ws3.write_string(i, 0, e["duzey"]); ws3.write_string(i, 1, e["uevcb"] or ""); ws3.write_string(i, 2, e["ad"] or ""); ws3.write_string(i, 3, e["kod"]); ws3.write_string(i, 4, e["metin"])
    ws3.set_column(0, 3, 20); ws3.set_column(4, 4, 110)
    wb.close()
    return tampon.getvalue()


def kontrol_listesi(s: dict, kismi: bool = False) -> str:
    """ZIP içindeki KONTROL.txt: dosyalar, özetleri, etiket, EAK kaynağı, yükleme adımı, üretilmeyenler."""
    p = s.get("portfoy") or {}
    h = ["PVQuant portföy KGÜP/EAK kontrol listesi", f"Portföy: {p.get('ad', '')}", f"Teslim günü (TSİ): {s['gun']}", f"Durum: {s['durum']}" + (" (KISMİ İNDİRME)" if kismi else ""),
         f"Kapsam: {s['uzlasma']['kapsam']} üye, {s['uzlasma']['tamam_birim']}/{s['uzlasma']['birim_sayisi']} birim", f"Etiket: {ETIKET_KURUM}", "Birim: MW (saatlik ortalama güç)", "",
         YUKLEME_ADIMI, s["iletim"], ""]
    if s["uzlasma"]["portfoy_toplami_mwh"] is not None:
        h.append(f"Portföy toplamı: {tr(s['uzlasma']['portfoy_toplami_mwh'])} MWh (birim dosyalarına yazılan değerlerin toplamı)")
    else:
        h.append("Portföy toplamı: TAMAMLANMADI. " + str(s["uzlasma"]["kismi_not"] or ""))
    h += ["", "DOSYALAR (yükleme sırasıyla: önce birimler, sonra topluluk)"]
    for b in s["birimler"] + ([s["topluluk"]] if s.get("topluluk") else []):
        if b["dosyalar"]:
            h.append(f"- {b['tur']} {b['uevcb']}: toplam {tr(b['toplam_mwh'])} MWh")
            for d in (b["dosyalar"]["kgup"], b["dosyalar"]["eak"]):
                h.append(f"    {d['yol']}  sha256 {d['sha256']}  {d['bayt']} bayt")
        else:
            h.append(f"- {b['tur']} {b['uevcb']}: DOSYA ÜRETİLMEDİ: " + " ".join(e["metin"] for e in b["engeller"]))
    h += ["", "ÜYELER VE EAK KAYNAĞI"]
    for u in s["uyeler"]:
        h.append(f"- {u['uevcb'] or '(UEVÇB yok)'} / {u['ad']}: {u['durum']}; EAK kaynağı {u['eak']['kaynak']} ({u['eak']['kok_adi']}); kapasite kaynağı {u['kapasite']['kaynak']}")
        for e in u["engeller"]:
            h.append(f"    engel: {e['metin']}")
        for w in u["uyarilar"]:
            h.append(f"    uyarı: {w}")
    return "\n".join(h) + "\n"


def zip_yaz(s: dict, kismi: bool = False) -> bytes:
    """Kurum biçimindeki dosyalar: her birim AYRI dizinde `KGUP.csv` ve `EAK.csv` + KONTROL.txt. Portföy tamam değilse ZIP verilmez; `kismi=True` açıkça istenirse
    yalnız tamamlanan birimlerin dosyaları ve neyin eksik olduğunu yazan kontrol listesi verilir. Topluluk dosyası alt birimler tam değilse hiçbir yolda üretilmez.
    Aynı anlık görüntü aynı baytları verir (sabit zaman damgası)."""
    if s["durum"] != "tamam" and not kismi:
        raise ProgramEngeli("Tamamlanmış çıktı verilemez: " + ("; ".join(e["metin"] for e in s["eksikler"][:3]) or "kapsam eksik"))
    hazir = [b for b in s["birimler"] if b["dosyalar"]]
    if s.get("topluluk") and s["topluluk"]["dosyalar"]:
        hazir.append(s["topluluk"])
    if not hazir:
        raise ProgramEngeli("Dosyası üretilebilen birim yok.")
    g = date.fromisoformat(s["gun"]); damga = (max(g.year, 1980), g.month, g.day, 0, 0, 0)
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        def yaz(yol: str, b: bytes):
            zi = zipfile.ZipInfo(yol, damga); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
            z.writestr(zi, b)
        for b in hazir:
            yaz(b["dosyalar"]["kgup"]["yol"], b["dosyalar"]["kgup"]["icerik"].encode("utf-8"))
            yaz(b["dosyalar"]["eak"]["yol"], b["dosyalar"]["eak"]["icerik"].encode("utf-8"))
        yaz("KONTROL.txt", kontrol_listesi(s, kismi=s["durum"] != "tamam").encode("utf-8"))
    return tampon.getvalue()


def ozet(s: dict) -> dict:
    """Liste görünümü için hafif özet (dosya içerikleri olmadan)."""
    return {"gun": s["gun"], "durum": s["durum"], "kapsam": s["uzlasma"]["kapsam"], "portfoy_toplami_mwh": s["uzlasma"]["portfoy_toplami_mwh"],
            "kismi_toplam_mwh": s["uzlasma"]["kismi_toplam_mwh"], "birim_sayisi": s["uzlasma"]["birim_sayisi"], "tamam_birim": s["uzlasma"]["tamam_birim"],
            "eksik_sayisi": len(s["eksikler"])}


def icerik_ozeti(s: dict) -> str:
    """Anlık görüntünün kimliği: aynı girdi aynı özeti verir (kayıt sürümü ve zaman alanları dışarıda)."""
    cekirdek = {k: s[k] for k in ("gun", "durum", "uyeler", "birimler", "topluluk", "uzlasma")}
    return hashlib.sha256(json.dumps(cekirdek, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------------ bildirilen programı içeri alma
BICIM_AD = {"pvquant": "PVQuant çalışma biçimi", "epys_listesi": "EPYS liste dışa aktarımı", "tpys_kgup": "TPYS KGUP.csv yükleme şablonu", "tpys_eak": "TPYS EAK.csv yükleme şablonu",
            "bilinmiyor": "tanınmayan biçim"}
ROLLER = ("uevcb", "santral", "baslangic", "tarih", "saat", "sure_dk", "kgup", "eak", "versiyon", "yon")
_IPUCU = {"uevcb": ("uevcb",), "santral": ("santral", "powerplant", "tesis"), "baslangic": ("baslangic", "start"), "tarih": ("tarih", "date"), "saat": ("saat", "hour"),
          "sure_dk": ("sure", "dakika", "duration"), "kgup": ("kgup", "dpp", "miktar", "program"), "eak": ("eak", "aic"), "versiyon": ("versiyon", "version"), "yon": ("yon", "tur")}


def _tablo_oku(icerik: bytes) -> tuple[list[str], list[list[str]], str]:
    if not icerik:
        raise ProgramHatasi("Dosya boş.")
    if len(icerik) > AZAMI_BAYT:
        raise ProgramHatasi(f"Dosya en çok {AZAMI_BAYT // (1024 * 1024)} MB olabilir.")
    if icerik[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(icerik)) as z:
                uyeler = z.infolist()
                if sum(i.file_size for i in uyeler) > AZAMI_ACIK_BAYT or len(uyeler) > AZAMI_ZIP_DOSYA:
                    raise ProgramHatasi("Excel dosyasının açılmış içeriği sınırı aşıyor.")
        except zipfile.BadZipFile:
            raise ProgramHatasi("Excel dosyası okunamadı.") from None
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(icerik), read_only=True, data_only=True)
        except Exception:   # noqa: BLE001 — bozuk dosya tek iletiyle reddedilir
            raise ProgramHatasi("Excel dosyası okunamadı.") from None
        try:
            if not wb.worksheets:
                raise ProgramHatasi("Excel dosyası okunamadı.")
            tablo = [[("" if c is None else str(c).strip()) for c in r] for r in wb.worksheets[0].iter_rows(values_only=True, max_row=AZAMI_SATIR + 5)]
        finally:
            wb.close()
        bicim = "xlsx"
    else:
        try:
            metin = icerik.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ProgramHatasi("Dosya UTF-8 değil; CSV'yi UTF-8 olarak kaydedin ya da XLSX yükleyin.") from None
        hatlar = [h for h in metin.splitlines() if h.strip() and not h.lstrip().startswith("#")]
        if not hatlar:
            raise ProgramHatasi("Dosyada başlık satırı yok.")
        ayrac = ";" if hatlar[0].count(";") > hatlar[0].count(",") else ","
        tablo = [[(h or "").strip() for h in r] for r in csv.reader(io.StringIO("\n".join(hatlar)), delimiter=ayrac)]
        bicim = "csv"
    tablo = [r for r in tablo if any(h != "" for h in r)]
    if len(tablo) < 2:
        raise ProgramHatasi("Dosyada veri satırı yok.")
    if len(tablo) - 1 > AZAMI_SATIR:
        raise ProgramHatasi(f"En çok {AZAMI_SATIR} satır okunur.")
    return tablo[0], tablo[1:], bicim


def bildirilen_oku(icerik: bytes, dosya_adi: str | None = None) -> dict:
    """Dosyayı okur, biçimini tanır ve sütun eşleme ÖNERİR (kullanıcı değiştirebilir). Kodlar METİN kalır. Hiçbir şey yazmaz."""
    baslik, satirlar, bicim = _tablo_oku(icerik)
    sade = [kg._sade(h) for h in baslik]
    if kg.eak_sablonu_mu(baslik):
        tur = "tpys_eak"
    elif kg.epys_disa_aktarim_mi(baslik):
        tur = "epys_listesi"
    elif {"uevcb", "baslangic_tsi", "sure_dk", "kgup_mw"} <= set(sade):
        tur = "pvquant"
    elif sade[:2] == ["saat", "miktar"] and len(baslik) == 2:
        tur = "tpys_kgup"
    else:
        tur = "bilinmiyor"
    esleme: dict[str, str] = {}
    if tur == "pvquant":
        esleme = {"uevcb": baslik[sade.index("uevcb")], "baslangic": baslik[sade.index("baslangic_tsi")], "sure_dk": baslik[sade.index("sure_dk")], "kgup": baslik[sade.index("kgup_mw")]}
        for rol, ad in (("santral", "santral"), ("eak", "eak_mw"), ("yon", "yon")):
            if ad in sade:
                esleme[rol] = baslik[sade.index(ad)]
    elif tur in ("tpys_kgup", "tpys_eak"):
        esleme = {"saat": baslik[0], ("kgup" if tur == "tpys_kgup" else "eak"): baslik[1]}
    else:
        kullanilan: set[int] = set()
        for rol in ("versiyon", "uevcb", "santral", "baslangic", "tarih", "saat", "sure_dk", "eak", "kgup", "yon"):
            for i, h in enumerate(sade):
                if i in kullanilan or not h:
                    continue
                if rol == "uevcb" and any(x in h for x in ("ad", "name", "isim")):
                    continue          # «UEVÇB Adı» kod değildir
                if any(ip in h for ip in _IPUCU[rol]):
                    esleme[rol] = baslik[i]; kullanilan.add(i); break
    return {"bicim": bicim, "tur": tur, "tur_adi": BICIM_AD[tur], "basliklar": baslik, "satirlar": satirlar, "esleme_onerisi": esleme,
            "sha256": hashlib.sha256(icerik).hexdigest(), "dosya_adi": (dosya_adi or "")[:200]}


def _sayi(v: str) -> float | None:
    t = str(v if v is not None else "").strip().replace("−", "-").replace(" ", "")
    if not re.fullmatch(r"[+-]?\d+([.,]\d+)?", t):
        return None
    return float(t.replace(",", "."))


def _an(v: str) -> tuple[datetime | None, bool]:
    """Zaman metni → (TSİ anı, saat dilimi yazılı mıydı). Biçimler: ISO 8601 (ofsetli ya da ofsetsiz), «GG.AA.YYYY SS:DD»."""
    t = str(v or "").strip()
    if not t:
        return None, False
    m = re.fullmatch(r"(\d{2})\.(\d{2})\.(\d{4})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?", t)
    try:
        if m:
            return datetime(int(m[3]), int(m[2]), int(m[1]), int(m[4] or 0), int(m[5] or 0), int(m[6] or 0), tzinfo=IST), False
        d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    if d.tzinfo is None:
        return d.replace(tzinfo=IST), False
    return d.astimezone(IST), True


def bildirilen_dogrula(okuma: dict, gun: date, birimler: dict[str, list[str]], esleme: dict | None = None, uevcb: str | None = None, birim: str | None = None,
                       versiyon: str | None = None) -> dict:
    """Önizleme doğrulaması (SAF; yazmaz). `birimler`: portföyün o günkü UEVÇB kodu → üye adları. Denetimler: biçim, birim onayı, saat sayısı (60 dk → 24, 15 dk → 96),
    gün sınırı (TSİ), yineleme, aynı adlı üye, bilinmeyen birim, işaret, Σ MW × saat. Eksik saat 0 sayılmaz. EPYS listesinde aynı birim ve günde en geç tarihli
    versiyon ÖNERİLİR; diğer versiyonlar kayıtta kalır."""
    tur = okuma["tur"]; baslik = okuma["basliklar"]
    hatalar: list[dict] = []; uyarilar: list[str] = []
    es = dict(okuma["esleme_onerisi"]); es.update({k: v for k, v in (esleme or {}).items() if v})
    for rol, ad in list(es.items()):
        if rol not in ROLLER or ad not in baslik:
            raise ProgramHatasi(f"Sütun eşleme geçersiz: {rol} → {ad}")
    birim_gerekli = tur in ("epys_listesi", "bilinmiyor")
    if birim not in (None, "", "mw", "mwh"):
        raise ProgramHatasi("birim mw ya da mwh olmalı")
    if tur == "epys_listesi":
        uyarilar.append("Bu dosya EPYS liste dışa aktarımına benziyor; TPYS yükleme dosyası değildir. Sütun eşlemeyi ve birimi onaylayın.")
    if tur in ("tpys_kgup", "tpys_eak"):
        uyarilar.append("Yükleme şablonunda birim ve gün bilgisi yoktur; dosya, seçtiğiniz UEVÇB ve teslim gününe bağlanır.")
        if not uevcb:
            hatalar.append({"satir": None, "kod": "uevcb_secilmedi", "metin": "Bu dosyada UEVÇB sütunu yok; hangi birime ait olduğunu seçin."})
    if "kgup" not in es and "eak" not in es:
        hatalar.append({"satir": None, "kod": "esleme_eksik", "metin": "Program (KGÜP) ya da EAK değer sütunu eşlenmedi."})
    if "baslangic" not in es and "saat" not in es:
        hatalar.append({"satir": None, "kod": "esleme_eksik", "metin": "Saat ya da başlangıç zamanı sütunu eşlenmedi."})
    if "uevcb" not in es and not uevcb and tur not in ("tpys_kgup", "tpys_eak"):
        hatalar.append({"satir": None, "kod": "esleme_eksik", "metin": "UEVÇB sütunu eşlenmedi; adla eşleme yapılmaz."})
    ix = {rol: baslik.index(ad) for rol, ad in es.items()}

    def hucre(r, rol):
        i = ix.get(rol)
        return r[i].strip() if i is not None and i < len(r) else ""

    g0 = datetime.combine(gun, datetime.min.time(), IST); g1 = g0 + timedelta(days=1)
    kayitlar: list[dict] = []; dilimsiz = 0
    for no, r in enumerate(okuma["satirlar"], start=1):
        kod = uevcb if (uevcb and "uevcb" not in ix) else hucre(r, "uevcb")
        ad = hucre(r, "santral")
        if not kod:
            hatalar.append({"satir": no, "kod": "uevcb_bos", "metin": "UEVÇB kodu boş." + (f" «{ad}» adıyla eşleme yapılmaz; aynı adlı üye olabilir." if ad else "")})
            continue
        if "baslangic" in ix:
            an, dilimli = _an(hucre(r, "baslangic"))
        else:
            sm = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?", hucre(r, "saat"))
            tar, _ = _an(hucre(r, "tarih")) if "tarih" in ix else (g0, True)
            an = None if (sm is None or tar is None or int(sm[1]) > 23 or int(sm[2] or 0) > 59) else tar.replace(hour=int(sm[1]), minute=int(sm[2] or 0))
            dilimli = True
        if an is None:
            hatalar.append({"satir": no, "kod": "zaman", "metin": "Saat ya da başlangıç zamanı okunamadı."})
            continue
        if not dilimli:
            dilimsiz += 1
        sure = 60
        if "sure_dk" in ix:
            sv = _sayi(hucre(r, "sure_dk"))
            if sv is None or int(sv) not in COZUNURLUK or sv != int(sv):
                hatalar.append({"satir": no, "kod": "sure", "metin": "Süre 60 ya da 15 dakika olmalı."})
                continue
            sure = int(sv)
        if not (g0 <= an < g1):
            hatalar.append({"satir": no, "kod": "gun_siniri", "metin": f"{an.strftime('%d.%m.%Y %H:%M')} (TSİ) teslim gününün ({gun.strftime('%d.%m.%Y')}) dışında."})
            continue
        if an.minute % sure != 0 or an.second != 0:
            hatalar.append({"satir": no, "kod": "zaman", "metin": "Başlangıç zamanı dönem sınırında değil."})
            continue
        yon = kg._sade(hucre(r, "yon")) if "yon" in ix else "uretim"
        if yon in ("tuketim", "consumption"):
            hatalar.append({"satir": no, "kod": "yon", "metin": "Tüketim birimi desteklenmiyor; satır reddedildi."})
            continue
        deger = {}
        for rol in ("kgup", "eak"):
            if rol not in ix:
                continue
            ham = hucre(r, rol)
            if ham == "":
                hatalar.append({"satir": no, "kod": "bos_deger", "metin": f"{rol.upper()} değeri boş; eksik değer 0 sayılmaz."})
                deger = None; break
            v = _sayi(ham)
            if v is None:
                hatalar.append({"satir": no, "kod": "sayi", "metin": f"{rol.upper()} değeri sayı değil: «{ham[:30]}»."})
                deger = None; break
            if v < 0:
                hatalar.append({"satir": no, "kod": "isaret", "metin": "Üretim birimi için değer 0'dan küçük olamaz."})
                deger = None; break
            deger[rol] = v
        if deger is None:
            continue
        kayitlar.append({"satir": no, "uevcb": kod, "santral": ad, "an": an, "sure_dk": sure, "versiyon": hucre(r, "versiyon") if "versiyon" in ix else "", **deger})
    if dilimsiz:
        uyarilar.append(f"{dilimsiz} satırda saat dilimi yazılmamış; Türkiye saati (TSİ) kabul edildi.")

    # versiyonlar: aynı birim için en geç tarihli versiyon önerilir; eskisi kayıtta kalır
    gruplar: dict[str, dict[str, list[dict]]] = {}
    for k in kayitlar:
        gruplar.setdefault(k["uevcb"], {}).setdefault(k["versiyon"], []).append(k)
    birim_sonuclari = []
    for kod in sorted(gruplar):
        vs = gruplar[kod]

        def v_sira(v):
            an, _ = _an(v)
            return (an or datetime.min.replace(tzinfo=IST), v)
        sirali = sorted(vs, key=v_sira)
        onerilen = sirali[-1]
        secilen = versiyon if (versiyon not in (None, "") and versiyon in vs) else onerilen
        if kod not in birimler:
            hatalar.append({"satir": vs[secilen][0]["satir"], "kod": "bilinmeyen_birim", "metin": f"UEVÇB «{kod}» bu portföyün {gun.strftime('%d.%m.%Y')} günü üyeleri arasında yok."})
        adlar = {k["santral"] for k in vs[secilen] if k["santral"]}
        satir = vs[secilen]
        coz = sorted({k["sure_dk"] for k in satir})
        b = {"uevcb": kod, "santral_adlari": sorted(adlar), "versiyonlar": [{"versiyon": v, "satir": len(vs[v])} for v in sirali], "onerilen_versiyon": onerilen,
             "secilen_versiyon": secilen, "cozunurluk_dk": coz, "saatlik": None, "ceyrek": None, "toplam_mwh": None, "eak_mw_saat_toplami": None, "ic_hazirlik": False}
        for sure in coz:
            parca = [k for k in satir if k["sure_dk"] == sure]
            anlar = [k["an"] for k in parca]
            yinelenen = sorted({a for a in anlar if anlar.count(a) > 1})
            if yinelenen:
                hatalar.append({"satir": next(k["satir"] for k in parca if k["an"] == yinelenen[0]), "kod": "yineleme",
                                "metin": f"UEVÇB «{kod}»: {len(yinelenen)} dönem birden çok kez yazılmış (ilk: {yinelenen[0].strftime('%H:%M')})."})
                continue
            beklenen = 24 * 60 // sure
            eksik = [g0 + timedelta(minutes=sure * i) for i in range(beklenen) if (g0 + timedelta(minutes=sure * i)) not in set(anlar)]
            if eksik:
                hatalar.append({"satir": None, "kod": "eksik_donem",
                                "metin": (f"UEVÇB «{kod}»: {beklenen} dönemden {len(eksik)} dönem eksik (ilk: {eksik[0].strftime('%H:%M')}); eksik dönem 0 sayılmaz.")})
                continue
            sirali_p = sorted(parca, key=lambda k: k["an"])
            dizi = [{"baslangic_tsi": k["an"].isoformat(timespec="minutes"), "kgup_mw": k.get("kgup"), "eak_mw": k.get("eak")} for k in sirali_p]
            if sure == 60:
                b["saatlik"] = dizi
            else:
                b["ceyrek"] = dizi; b["ic_hazirlik"] = True
        if len(sirali) > 1:   # seçilmeyen versiyonlar da kayıtta kalır (silinmez): dönem sırasıyla ham değerler
            b["diger_versiyonlar"] = {v: [{"baslangic_tsi": k["an"].isoformat(timespec="minutes"), "sure_dk": k["sure_dk"], "kgup_mw": k.get("kgup"), "eak_mw": k.get("eak")}
                                          for k in sorted(vs[v], key=lambda k: (k["sure_dk"], k["an"]))] for v in sirali if v != secilen}
        if b["saatlik"] is not None and b["saatlik"][0]["kgup_mw"] is not None:
            b["toplam_mwh"] = yuv(sum(enerji_mwh(x["kgup_mw"], 60) for x in b["saatlik"]))
        if b["ceyrek"] is not None and b["ceyrek"][0]["kgup_mw"] is not None:
            ct = yuv(sum(enerji_mwh(x["kgup_mw"], 15) for x in b["ceyrek"]))
            if b["toplam_mwh"] is not None and abs(ct - b["toplam_mwh"]) > 0.0005:
                hatalar.append({"satir": None, "kod": "enerji_esitligi",
                                "metin": f"UEVÇB «{kod}»: saatlik toplam {tr(b['toplam_mwh'])} MWh, 15 dakikalık toplam {tr(ct)} MWh; Σ MW × saat eşit değil."})
            b["ceyrek_toplam_mwh"] = ct
            if b["toplam_mwh"] is None:
                b["toplam_mwh"] = ct
        seri = b["saatlik"] or b["ceyrek"] or []
        if seri and seri[0]["eak_mw"] is not None:
            b["eak_mw_saat_toplami"] = yuv(sum(enerji_mwh(x["eak_mw"], 60 if b["saatlik"] else 15) for x in seri))
        if b["ic_hazirlik"]:
            uyarilar.append(f"UEVÇB «{kod}»: 15 dakikalık kayıt yalnız iç hazırlık verisidir; TPYS dosyası üretilmez.")
        if len(sirali) > 1:
            uyarilar.append(f"UEVÇB «{kod}»: {len(sirali)} versiyon var; en geç tarihli «{onerilen}» önerildi, diğerleri kayıtta kalır.")
        birim_sonuclari.append(b)
    # aynı adlı üye: adla eşleme yapılmaz; dosyadaki ad birden çok birimde geçiyorsa yalnız bilgi verilir
    ad_birim: dict[str, set[str]] = {}
    for b in birim_sonuclari:
        for a in b["santral_adlari"]:
            ad_birim.setdefault(a, set()).add(b["uevcb"])
    for a, ks in sorted(ad_birim.items()):
        if len(ks) > 1:
            uyarilar.append(f"«{a}» adı {len(ks)} ayrı birimde geçiyor ({', '.join(sorted(ks))}); eşleme adla değil UEVÇB koduyla yapıldı.")
    eksik_birim = sorted(set(birimler) - {b["uevcb"] for b in birim_sonuclari})
    if eksik_birim and birim_sonuclari:
        uyarilar.append(f"Portföyün {len(eksik_birim)} birimi bu dosyada yok ({', '.join(eksik_birim)}); bildirilen toplam bu birimler olmadan tamamlanmış sayılmaz.")
    if birim_gerekli and birim not in ("mw", "mwh"):
        hatalar.append({"satir": None, "kod": "birim_onayi", "metin": "Dosyada birim yazmıyor; değerlerin MW mı MWh mi olduğunu onaylayın."})
    if birim == "mwh" and any(b["ceyrek"] for b in birim_sonuclari):
        hatalar.append({"satir": None, "kod": "birim", "metin": "15 dakikalık kayıtlar ortalama güç (MW) olarak alınır; MWh birimiyle 15 dakikalık dosya içeri alınmaz."})
    if not birim_sonuclari and not hatalar:
        hatalar.append({"satir": None, "kod": "bos", "metin": "Dosyada geçerli satır yok."})
    gecerli = not hatalar
    toplam = yuv(sum(b["toplam_mwh"] for b in birim_sonuclari)) if gecerli and all(b["toplam_mwh"] is not None for b in birim_sonuclari) and birim_sonuclari else None
    eak_top = (yuv(sum(b["eak_mw_saat_toplami"] for b in birim_sonuclari))
               if gecerli and birim_sonuclari and all(b["eak_mw_saat_toplami"] is not None for b in birim_sonuclari) else None)
    icerik = {"gun": gun.isoformat(), "tur": tur, "birim": birim or ("mw" if not birim_gerekli else None), "birimler": birim_sonuclari, "toplam_mwh": toplam,
              "eak_mw_saat_toplami": eak_top, "eksik_birimler": eksik_birim, "tam_kapsam": gecerli and not eksik_birim}
    kapsam = hashlib.sha256(json.dumps({"sha": okuma["sha256"], "gun": gun.isoformat(), "esleme": es, "uevcb": uevcb, "birim": birim, "versiyon": versiyon,
                                        "birimler": sorted(birimler)}, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return {"durum": "gecerli" if gecerli else "hatali", "etiket": ETIKET_BILDIRILEN, "dosya": {"ad": okuma["dosya_adi"], "sha256": okuma["sha256"], "bicim": okuma["bicim"],
                                                                                              "tur": tur, "tur_adi": okuma["tur_adi"]},
            "basliklar": baslik, "esleme": es, "birim_onayi_gerekli": birim_gerekli, "satir_sayisi": len(okuma["satirlar"]), "gecerli_satir": len(kayitlar),
            "hatalar": hatalar, "uyarilar": uyarilar, "icerik": icerik, "kapsam_ozeti": kapsam, "saat_dilimi": PIYASA_TZ}


def karsilastir(calisma: dict | None, bildirilen: dict | None) -> dict:
    """Hesaplanan (çalışma kaydı) ile bildirilen program farkı, birim ve saat bazında: fark = bildirilen − hesaplanan (MW). Payda adıyla yazılır: hesaplanan günlük
    toplam (MWh). Bir taraf eksikse fark YAZILMAZ; 0 sayılmaz."""
    if not calisma or not bildirilen:
        return {"durum": "eksik", "neden": "Karşılaştırma için hem hesaplanan çalışma kaydı hem onaylanmış bildirilen program gerekir.", "birimler": []}
    hes = {b["uevcb"]: b for b in calisma.get("birimler") or [] if b.get("saatler")}
    out = []
    for b in bildirilen.get("birimler") or []:
        h = hes.get(b["uevcb"]); seri = b.get("saatlik")
        if h is None or not seri or seri[0].get("kgup_mw") is None:
            out.append({"uevcb": b["uevcb"], "durum": "eksik", "neden": "hesaplanan birim kaydı ya da saatlik bildirilen program yok"})
            continue
        farklar = [{"saat": i, "hesaplanan_mw": h["saatler"][i]["kgup_mw"], "bildirilen_mw": yuv(seri[i]["kgup_mw"]), "fark_mw": yuv(seri[i]["kgup_mw"] - h["saatler"][i]["kgup_mw"])}
                   for i in range(24)]
        mutlak = yuv(sum(abs(f["fark_mw"]) for f in farklar)); payda = h["toplam_mwh"]
        out.append({"uevcb": b["uevcb"], "durum": "ok", "hesaplanan_mwh": payda, "bildirilen_mwh": b["toplam_mwh"], "mutlak_fark_mwh": mutlak,
                    "fark_orani_pct": (round(100.0 * mutlak / payda, 2) if payda else None), "payda": "hesaplanan günlük toplam (MWh)",
                    "saatler": [f for f in farklar if f["fark_mw"] != 0]})
    tam = [x for x in out if x["durum"] == "ok"]
    return {"durum": "ok" if tam and len(tam) == len(out) else ("kismi" if tam else "eksik"), "birimler": out,
            "not": "Fark = bildirilen − hesaplanan. Hesaplanan değer taslaktır; bildirilen değer kullanıcının yüklediği dosyadan gelir."}
