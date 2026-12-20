#!/usr/bin/env python3
"""PVQuant Operasyon Ajanı — günlük raporun e-posta ŞABLONU (D13 paket B, 20.12.2026). Yalnız sunum; yalnız stdlib (sunucu Python 3.10);
ağ ve yapay zekâ çağrısı YOK. Bayrak: OPS_EPOSTA_SABLON=1 (varsayılan KAPALI; rapor.sh bayrak kapalıyken bu dosyayı hiç çağırmaz).

Girdi : `degerlendir.py gunluk` çıktısı ozet.json (deterministik bulgular) + isteğe bağlı yapay zekâ metni (ozet-ai.md).
Çıktı : <dizin>/konu.txt, govde.txt, govde.html (düz metin + HTML birlikte; multipart/alternative olarak gönderilir).

Sözleşme:
- Hüküm, bulgular ve bölüm durumları YALNIZ ozet.json'dan gelir. Şablon hiçbir kontrolü, eşiği, hükmü hesaplamaz ya da değiştirmez.
- Yapay zekâ metni yalnız ek yorumdur: eksik, kesik ya da denetim hükmüyle çelişkili olsa da hüküm ve bulgu satırları bayt bayt aynı kalır.
  Kesik metinde yarım cümle atılır; hükümle çelişen metin gösterilmez (yerine tek satır not düşer).
- Yetkili kayıt değişmez: rapor/<gün>-gunluk.md ve bulgu/<gün>/*.json sunucuda aynen durur (tam Markdown tablo, ham değerler, künye).
- Sürüm farkı (yayın dalı ≠ canlı sürüm) bir CI arızası olarak ADLANDIRILMAZ; bu rapor dağıtım başlatmaz.
- Tanınmayan kontrol gizlenmez: adıyla ve değeriyle yazılır. Eksik alan uydurulmaz.
- Çıkış kodu 0 = üç dosya yazıldı. Başka her kod = şablon ÜRETİLEMEDİ → çağıran (rapor.sh) eski biçimle TEK gönderim yapar.
"""
from __future__ import annotations

import argparse
import html as _html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

AYLAR = ("", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
TSI = timezone(timedelta(hours=3))
HUKUMLER = ("PASS", "BULGU", "FAIL")
BOLUMLER = ("d5", "golge", "ci", "kimlik")
BOLUM_AD = {"d5": "Sabah yayın kontrolü (D5)", "golge": "Gölge izleme", "ci": "CI ve sürüm", "kimlik": "Kimlik ve anahtarlar", "saglik": "Hizmet sağlığı"}
BOLUM_KISA = {"d5": "sabah yayın kontrolü", "golge": "gölge izleme", "ci": "CI ve sürüm bölümü", "kimlik": "kimlik bölümü", "saglik": "sağlık koşusu"}
HUKUM_AD = {"PASS": "geçti", "BULGU": "bulgu var", "FAIL": "hata", "YOK": "bugün koşmadı", "BILGI": "bilgi"}
AI_KESIK = "_(özet max_tokens sınırında kesildi)_"
KONU_ONEK = "[PVQuant OPS] Günlük rapor"   # eski konu «[PVQuant OPS] Günlük rapor <gün>: <HÜKÜM> (AI özeti …)» — önek, gün ve hüküm belirteci aynen korunur (posta filtreleri)
_REDAKSIYON = [   # degerlendir.py ile aynı üç desen; girdi zaten süzülmüş gelir, burada ikinci kattır
    (re.compile(r"sk-ant-[A-Za-z0-9_-]+"), "<anahtar>"),
    (re.compile(r"(?:https?|postgres(?:ql)?(?:\+psycopg)?)://[^\s\"']+"), "<url>"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<eposta>"),
]


class GirdiHatasi(ValueError):
    """ozet.json'dan geçerli bir hüküm okunamadı — şablon hüküm UYDURMAZ; çağıran eski biçime döner."""


def redakte(s) -> str:
    s = str(s)
    for r, y in _REDAKSIYON:
        s = r.sub(y, s)
    return s


def _gun(gun: str, yil: bool = True) -> str:
    try:
        y, a, g = [int(x) for x in str(gun).split("-")]
        return f"{g} {AYLAR[a]}" + (f" {y}" if yil else "")
    except (ValueError, IndexError):
        return redakte(gun)


def _saat_tsi(iso) -> str | None:
    try:
        z = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        z = z if z.tzinfo else z.replace(tzinfo=timezone.utc)
        return z.astimezone(TSI).strftime("%H.%M")
    except (TypeError, ValueError):
        return None


def _kisalt(s, n: int = 600) -> str:
    s = " ".join(redakte(s).split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _int(x) -> int:
    try:
        return int(x or 0)
    except (TypeError, ValueError):
        return 0


# ------------------------------------------------------------------ bulgu → insan cümlesi (deterministik tablo)
_GENEL_ISLEM = "Ayrıntı için sunucudaki günlük rapor kaydına bakın."
_BILINEN = {   # kontrol → (başlık, kısa ad, etki, önerilen işlem)
    "golge_pencere": ("Gölge izleme süresi doldu", "gölge izleme süresi doldu",
                      "Müşteri tahminleri değişmez. Mod C için karar bekleniyor.", "Mod C için ürün sahibi kararı gerekiyor. Otomatik aktivasyon yoktur."),
    "ci_son24_basarisiz": ("Son 24 saatte başarısız CI koşusu var", "başarısız CI koşusu",
                           "Canlı sistemi doğrudan etkilemez. İlgili değişiklik yayına alınmadan önce çözülmelidir.", "İlgili koşunun günlüğünü inceleyin."),
    "son_dagitim": ("Son dağıtım başarıyla tamamlanmadı", "son dağıtım tamamlanmadı",
                    "Canlıdaki sürüm beklenen sürüm olmayabilir.", "Dağıtım kaydını ve canlı sürümü karşılaştırın."),
    "son_dagitim_kaydi": ("Dağıtım kaydı ile canlı sürüm uyuşmuyor", "dağıtım kaydı uyuşmuyor",
                          "Kayıt dışı bir sürüm değişimi olmuş olabilir.", "Son dağıtımı kimin, ne zaman yaptığını dağıtım kaydından doğrulayın."),
    "github_api": ("GitHub bilgisi alınamadı", "GitHub bilgisi alınamadı",
                   "CI ve sürüm bölümü bugün eksik değerlendirildi.", "Erişim belirtecini ve ağ erişimini kontrol edin."),
    "api_son_hata": ("Yapay zekâ servisinde son çağrı hatası kayıtlı", "yapay zekâ çağrı hatası",
                     "Yalnız açıklama metnini etkiler. Kontroller bundan bağımsızdır.", "Ayrıntı sunucudaki kayıtta. Tekrarlarsa anahtar ve bütçe ayarını gözden geçirin."),
    "api_kullanim_ay": ("Yapay zekâ aylık bütçesi sınıra yaklaştı ya da aşıldı", "yapay zekâ bütçesi",
                        "Bütçe dolarsa açıklama metni üretilmez. Kontroller etkilenmez.", "Bütçe ayarını gözden geçirin."),
    "kimlik_kaydi": ("Kimlik kaydı okunamadı", "kimlik kaydı okunamadı",
                     "Kimlik bitiş tarihleri bugün izlenemedi.", "Kimlik kaydı dosyasını kontrol edin."),
    "yayin_kosusu": ("Sabah yayın koşusu bulunamadı", "sabah yayın koşusu yok",
                     "Müşteriler bugünün tahminini görmüyor olabilir.", "Tahmin işinin günlüğünü ve Hizmet sağlığı sayfasını inceleyin."),
    "worker_nabzi_dk": ("Arka plan işleyicisinden sinyal gecikti", "işleyici sinyali gecikti",
                        "Zamanlanmış işler çalışmıyor olabilir.", "İşleyici kapsayıcısının durumunu ve günlüğünü inceleyin."),
    "https": ("Site sağlık adresi beklenen yanıtı vermedi", "site yanıt vermedi",
              "Müşteri erişimi etkilenmiş olabilir.", "Siteyi ve vekil sunucu günlüğünü hemen kontrol edin."),
    "alembic": ("Veritabanı şema sürümü beklenenden farklı", "şema sürümü farklı",
                "Uygulama ile veritabanı uyumsuz olabilir.", "Beklenen şema sürümünü ve son dağıtımı karşılaştırın."),
    "bugun_golge_ab": ("Bugünün gölge koşusu eksik", "gölge koşusu eksik",
                       "Müşteri tahminleri etkilenmez. Gölge değerlendirmesinde bugün sayılmaz.", "Gölge tahmin işinin günlüğünü inceleyin."),
    "bugun_golge_c": ("Bugün Mod C gölge koşusu üretilmedi", "Mod C gölge koşusu yok",
                      "Müşteri tahminleri etkilenmez. Geçerli gölge günü sayısı bugün artmaz.", "Değerde yazan nedeni inceleyin."),
    "golge_c": ("Mod C gölge koşusu üretilmedi", "Mod C gölge koşusu yok",
                "Müşteri tahminleri etkilenmez. Geçerli gölge günü sayısı artmaz.", "Değerde yazan nedeni inceleyin."),
    "disk": ("Disk doluluğu sınırı aştı", "disk doluluğu", "Disk dolarsa veritabanı ve yedekler durabilir.", "Eski yedekleri ve günlükleri gözden geçirin."),
    "sertifika_gun": ("Site sertifikasının süresi azaldı", "sertifika süresi", "Süre dolarsa site güvenli bağlantı kuramaz.", "Sertifika yenilemesini kontrol edin."),
    "sql": ("Salt okunur veritabanı sorgusu çalışmadı", "veritabanı sorgusu çalışmadı", "İlgili bölüm bugün eksik değerlendirildi.", "Veritabanı kapsayıcısını ve salt okunur rolü kontrol edin."),
}


def _bulgu_cumle(bolum: str, x: dict) -> dict:
    """Bilinen kontroller için düz Türkçe başlık + etki + işlem. Bilinmeyen kontrol HİÇBİR ZAMAN gizlenmez (adıyla ve değeriyle yazılır)."""
    k, deger, beklenen = str(x.get("kontrol", "?")), str(x.get("deger", "")), str(x.get("beklenen", ""))
    if k == "yayin_dali_vs_sunucu":
        m = re.search(r"yayın dalı\s+(\S+)\s*/\s*sunucu\s+(\S+)", deger)
        return {"baslik": "Yayın dalı ile canlı sürüm farklı", "kisa": "yayın ve canlı sürüm farklı",
                "ayrinti": f"Yayın dalı {m.group(1)} · canlı sürüm {m.group(2)}" if m else _kisalt(deger),
                "etki": "Canlı sistem çalışmaya devam ediyor. Yayın dalındaki yeni değişiklikler henüz canlıda değil.",
                "islem": "Sürüm farkının planlı olup olmadığını yayın kaydından kontrol edin. Bu bir CI arızası değildir ve bu rapor dağıtım başlatmaz; dağıtım ayrı yetki ister."}
    if k.startswith("kimlik_") and k != "kimlik_kaydi":
        dolmus = x.get("hukum") == "FAIL"
        return {"baslik": f"Kimlik süresi {'doldu' if dolmus else 'azaldı'}: {_kisalt(k[7:], 40)}", "kisa": "kimlik süresi", "ayrinti": _kisalt(deger),
                "etki": "Süresi dolan kimlik, bağlı olduğu veri kaynağını ya da hizmeti durdurur." if dolmus else "Süre dolmadan yenilenmezse bağlı olduğu hizmet durur.",
                "islem": "Yenileme tarihini sağlayıcıdan teyit edin."}
    if k.startswith("konteyner_"):
        return {"baslik": f"Kapsayıcı çalışmıyor ya da sağlıksız: {_kisalt(k[10:], 30)}", "kisa": "kapsayıcı sağlıksız", "ayrinti": _kisalt(deger),
                "etki": "İlgili hizmet durmuş ya da kısıtlı çalışıyor olabilir.", "islem": "Kapsayıcının durumunu ve günlüğünü inceleyin."}
    if k.startswith("gunluk_hata_"):
        return {"baslik": f"Hizmet günlüğünde hata satırı var: {_kisalt(k[12:], 30)}", "kisa": "günlükte hata satırı", "ayrinti": _kisalt(f"{deger} satır" + (f" · beklenen {beklenen}" if beklenen else "")),
                "etki": "Tek başına kesinti göstermez. Tekrarlayan hata bir işin düştüğüne işaret edebilir.", "islem": "İlgili hizmetin günlüğünü inceleyin."}
    if k in _BILINEN:
        b, kisa, etki, islem = _BILINEN[k]
        return {"baslik": b, "kisa": kisa, "ayrinti": _kisalt(deger) if deger else "", "etki": etki, "islem": islem}
    return {"baslik": f"{BOLUM_AD.get(bolum, bolum)}: {_kisalt(k, 60)}", "kisa": _kisalt(k, 40),
            "ayrinti": _kisalt(f"Değer {deger}" + (f" · beklenen {beklenen}" if beklenen else "")),
            "etki": "Bu kontrol için hazır açıklama yok; etkisi bu rapordan okunamaz.", "islem": _GENEL_ISLEM}


# ------------------------------------------------------------------ yapay zekâ metni (yalnız yorum)
_HUKUM_ES = {"PASS": "PASS", "GEÇTİ": "PASS", "SORUN YOK": "PASS", "BULGU": "BULGU", "FAIL": "FAIL", "HATA": "FAIL", "KRİTİK": "FAIL", "BAŞARISIZ": "FAIL"}
_HUKUM_IDDIA = re.compile(r"genel\s+(?:durum|hüküm|sonuç)\w*\s*(?:[:=\-–—]|olarak)?\s*[\"'«“*_]*\s*(SORUN YOK|[A-Za-zÇĞİÖŞÜçğıöşü]+)", re.I)
_TEMIZ_IDDIA = re.compile(r"hiçbir sorun (?:yok|bulunm)|her şey yolunda|tüm kontroller (?:geçti|başarılı)|herhangi bir (?:sorun|bulgu) (?:yok|bulunm)", re.I)
_HATASIZ_IDDIA = re.compile(r"(?:hiçbir|herhangi bir) hata (?:yok|bulunm)", re.I)
_HATA_IDDIA = re.compile(r"\bFAIL\b|kritik hata|acil müdahale", re.I)


def _tr_ust(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def ai_celiski(metin: str, genel: str) -> bool:
    """Sezgisel çelişki denetimi (SINIRLI): metin genel hükmü AÇIKÇA farklı söylüyorsa True. Denetim hükmünü ETKİLEMEZ; yalnız yorum metninin
    gösterilip gösterilmeyeceğine karar verir. Yakalayamadığı çelişki olabilir; bu yüzden bölüm her zaman «yalnız yorumdur» notuyla basılır."""
    for m in _HUKUM_IDDIA.finditer(metin):
        iddia = _HUKUM_ES.get(_tr_ust(m.group(1))) or _HUKUM_ES.get(m.group(1).upper())
        if iddia and iddia != genel:
            return True
    if genel in ("FAIL", "BULGU") and _TEMIZ_IDDIA.search(metin):
        return True
    if genel == "FAIL" and _HATASIZ_IDDIA.search(metin):
        return True
    if genel == "PASS" and _HATA_IDDIA.search(metin):
        return True
    return False


def ai_temizle(md: str | None, genel: str | None = None) -> tuple[str | None, str]:
    """Yapay zekâ metnini e-postaya uygun düz paragraflara çevirir. Döner (metin|None, durum).
    durum: 'tam' | 'kisaltildi' (kesik son cümle atıldı) | 'yok' (kapalı/üretilemedi/boş) | 'atildi' (tam cümle kalmadı) |
    'celiskili' (metin denetim hükmünü farklı söylüyor → gösterilmez).
    Markdown işaretleri (#, *, _, `, |, >) ve künye satırı (model/token/$) metinden çıkarılır; künye yetkili kayıtta kalır."""
    if not md or not str(md).strip():
        return None, "yok"
    md = redakte(md)
    kesik = AI_KESIK in md
    satirlar = []
    for s in md.replace(AI_KESIK, "").splitlines():
        t = s.strip()
        if not t or t.startswith("## Yapay zekâ özeti") or t.startswith("_Yapay zekâ özeti ·"):
            continue
        if re.match(r"^_(Kapalı|Üretilemedi)\b", t):
            return None, "yok"
        if re.match(r"^\|?\s*:?-{2,}", t):          # tablo ayırıcı
            continue
        t = re.sub(r"^#{1,6}\s*", "", t)
        t = re.sub(r"^(?:[-*+•]|\d+[.)])\s+", "", t)
        t = re.sub(r"^>\s*", "", t)
        t = t.replace("|", " ")
        t = re.sub(r"(\*\*|__|\*|`|~~)", "", t)
        t = re.sub(r"(?<!\w)_(?=\S)|(?<=\S)_(?!\w)", "", t)
        t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
        t = " ".join(t.split())
        if t:
            satirlar.append(t)
    if not satirlar:
        return None, "yok"
    if genel and ai_celiski("\n".join(satirlar), genel):   # kırpmadan ÖNCE, metnin tamamında: çelişen metnin kalanı da gösterilmez
        return None, "celiskili"
    durum = "kisaltildi" if kesik else "tam"
    while satirlar and not re.search(r"[.!?…][\"'”’)]*$", satirlar[-1]):   # son satır tam cümleyle bitmiyor: yarım kısmı at
        durum = "kisaltildi"
        son = list(re.finditer(r"[.!?…][\"'”’)]*(?=\s)", satirlar[-1]))
        if son:
            satirlar[-1] = satirlar[-1][: son[-1].end()]
        else:
            satirlar.pop()
    if not satirlar:
        return None, "atildi"
    return "\n".join(satirlar), durum


# ------------------------------------------------------------------ model (yalnız ozet.json'dan)
def model(ozet: dict, ai_md: str | None = None) -> dict:
    if not isinstance(ozet, dict):
        raise GirdiHatasi("özet sözlük değil")
    genel = ozet.get("genel_hukum")
    if genel not in HUKUMLER:
        raise GirdiHatasi(f"genel_hukum okunamadı: {genel!r}")
    b = ozet.get("bolumler")
    if not isinstance(b, dict):
        raise GirdiHatasi("bolumler okunamadı")
    bulgular, bilgi = [], {}
    for ad in BOLUMLER:
        bol = b.get(ad) if isinstance(b.get(ad), dict) else {}
        for x in bol.get("pass_disi") or []:
            if not isinstance(x, dict):
                continue
            if x.get("hukum") in ("FAIL", "BULGU"):
                bulgular.append({**_bulgu_cumle(ad, x), "hukum": x["hukum"], "bolum": ad, "kontrol": x.get("kontrol")})
            elif x.get("hukum") == "BILGI":
                bilgi[str(x.get("kontrol"))] = str(x.get("deger", ""))
    sg = b.get("saglik") if isinstance(b.get("saglik"), dict) else {}
    kosu, fail = _int(sg.get("kosu")), _int(sg.get("fail"))
    son = sg.get("son_hukum")
    if fail:
        zaman = ""
        ilk, sonf = _saat_tsi(sg.get("ilk_fail")), _saat_tsi(sg.get("son_fail"))
        if ilk and sonf:
            zaman = f" İlk hatalı koşu {ilk}, son hatalı koşu {sonf} TSİ."
        bulgular.insert(0, {"baslik": f"Hizmet sağlığı: {kosu} koşunun {fail} tanesi hatalı", "kisa": "sağlık koşusu hatası",
                            "ayrinti": "Hatalı kontroller: " + _kisalt(", ".join(str(c) for c in (sg.get("fail_kontroller") or ["kayıtlı değil"])), 160)
                                       + f". Son koşu: {HUKUM_AD.get(son, redakte(son))}." + zaman,
                            "etki": "Son koşu da hatalı: müşteri erişimi ya da veri akışı şu anda etkilenmiş olabilir." if son == "FAIL"
                                    else "Gün içinde geçici bir kesinti yaşanmış olabilir. Son koşu hatasız.",
                            "islem": "Kritik sağlık mektubunu ve Hizmet sağlığı sayfasını inceleyin.", "hukum": "FAIL" if son == "FAIL" else "BULGU", "bolum": "saglik",
                            "kontrol": "saglik"})
    eksik = [ad for ad in BOLUMLER if not isinstance(b.get(ad), dict) or b[ad].get("hukum") == "YOK"] + (["saglik"] if not kosu else [])
    for ad in eksik:
        bulgular.append({"baslik": f"{BOLUM_AD[ad]} bugün koşmadı", "kisa": f"{BOLUM_KISA[ad]} koşmadı", "ayrinti": "Bu bölüm için bugün sonuç yok; geçti sayılmadı.",
                         "etki": "Bu bölümün bugünkü durumu bilinmiyor.", "islem": "Zamanlayıcıyı ve betik günlüğünü kontrol edin.", "hukum": "BULGU", "bolum": ad, "kontrol": f"{ad}_yok"})
    bulgular.sort(key=lambda x: x["hukum"] != "FAIL")
    if not kosu:
        saglik = "Bugün sağlık koşusu kaydı yok"
        saglik_ayr = "Sağlık koşuları: kayıt yok."
    elif fail:
        saglik = f"{kosu} sağlık koşusunun {fail} tanesinde hata var"
        saglik_ayr = f"Sağlık koşuları: {kosu} koşu, {fail} hatalı. Son koşu: {HUKUM_AD.get(son, redakte(son))}."
    else:
        saglik = f"{kosu} sağlık koşusunun hiçbirinde hata yok"
        saglik_ayr = f"Sağlık koşuları: {kosu} koşu, 0 hatalı. Son koşu: {HUKUM_AD.get(son, redakte(son))}."
    bolumler = []
    for ad in BOLUMLER:
        h = b[ad].get("hukum", "YOK") if isinstance(b.get(ad), dict) else "YOK"
        bolumler.append({"ad": BOLUM_AD[ad], "hukum": h if h in HUKUM_AD else "YOK", "durum": HUKUM_AD.get(h, redakte(h))})
    sh = "YOK" if not kosu else ("FAIL" if son == "FAIL" else ("BULGU" if fail else "PASS"))
    bolumler.append({"ad": BOLUM_AD["saglik"], "hukum": sh, "durum": HUKUM_AD[sh]})
    golge = None
    m = re.match(r"(\d+)/(\d+) gün \(kalan (\d+)\)", bilgi.get("golge_gun_gecerli", ""))
    if m:
        golge = {"gecen": int(m.group(1)), "toplam": int(m.group(2)), "kalan": int(m.group(3))}
    notlar = []
    ph = b.get("posta_hata.log")
    if isinstance(ph, list) and ph:
        notlar.append(f"Sunucuda posta gönderim hatası kaydı var (son {len(ph)} satır). Ayrıntı sunucudaki durum kaydında.")
        if any("KISMİ teslim" in str(x) for x in ph):   # D13.1-10: bu satırlar yalnız OPS_EPOSTA_TESLIM=1 iken yazılır
            notlar.append("Kayıtlara göre en az bir OPS e-postası alıcıların bir kısmına ulaşmadı; alıcı adreslerini kontrol edin.")
        if any("teslimi BELİRSİZ" in str(x) for x in ph):
            notlar.append("Kayıtlara göre en az bir OPS e-postasının teslimi doğrulanamadı; mektup yeniden gönderilmedi.")
    ai, ai_durum = ai_temizle(ai_md, genel)
    n = len(bulgular)
    hata_n = sum(1 for x in bulgular if x["hukum"] == "FAIL")
    if genel == "FAIL":
        rozet, hukum_cumle = "Hata var", f"Genel hüküm: FAIL (hata). {hata_n} hata, {n - hata_n} bulgu."
    elif genel == "BULGU":
        rozet, hukum_cumle = "İnceleme gerekiyor", f"Genel hüküm: BULGU. Hata yok; incelenecek {n} bulgu var."
    else:
        rozet, hukum_cumle = "Sorun yok", "Genel hüküm: PASS (geçti). Hata ve bulgu yok." if not n else f"Genel hüküm: PASS (geçti). Aşağıda {n} not var."
    return {"gun_iso": redakte(ozet.get("gun", "")), "gun": _gun(ozet.get("gun", "")), "genel": genel, "rozet": rozet, "hukum_cumle": hukum_cumle,
            "saglik": saglik, "saglik_ayrinti": saglik_ayr, "bulgular": bulgular, "bolumler": bolumler, "golge": golge, "notlar": notlar,
            "ai": ai, "ai_durum": ai_durum, "n": n, "hata_n": hata_n}


def konu(m: dict) -> str:
    """Eski filtreler çalışsın diye başlangıç aynen: «[PVQuant OPS] Günlük rapor <YYYY-AA-GG>: <PASS|BULGU|FAIL>». Ardından insan özeti gelir;
    eski sondaki «(AI özeti var/yok)» eki kaldırıldı (yapay zekâ durumu gövdede)."""
    bas = f"{KONU_ONEK} {m['gun_iso']}: {m['genel']}"
    if m["genel"] == "FAIL":
        ilk = next((x["kisa"] for x in m["bulgular"] if x["hukum"] == "FAIL"), "ayrıntı gövdede")
        ek = f"{m['hata_n']} hata" + (f", {m['n'] - m['hata_n']} bulgu" if m["n"] > m["hata_n"] else "") + f": {ilk}"
    elif m["n"]:
        ek = f"{m['n']} bulgu: {m['bulgular'][0]['kisa']}" + (f" ve {m['n'] - 1} diğer" if m["n"] > 1 else "")
    else:
        ek = "sorun yok"
    return " ".join(f"{bas} · {ek}".split())[:180]


_AI_NOT = {"tam": None, "kisaltildi": "Yapay zekâ açıklaması çıktı sınırında kesildi; yarım kalan bölüm çıkarıldı.",
           "yok": "Yapay zekâ açıklaması bugün üretilmedi.", "atildi": "Yapay zekâ açıklaması tamamlanamadığı için gösterilmiyor.",
           "celiskili": "Yapay zekâ açıklaması denetim hükmüyle çelişen bir ifade içerdiği için gösterilmiyor. Geçerli olan yukarıdaki denetim hükmüdür; metin sunucudaki kayıtta durur."}
_KAPANIS = ("Hüküm ve bulgular doğrudan kontrol kayıtlarından alınır; yapay zekâ açıklaması hükmü değiştirmez. Hiçbir düzeltme ya da dağıtım yapılmadı. "
            "Tam teknik kayıt sunucudaki günlük rapor dosyasındadır.")


def _golge_cumle(g: dict) -> str:
    return (f"{g['gecen']}/{g['toplam']} gün tamamlandı, {g['kalan']} gün kaldı. Bu bir aktivasyon değildir; "
            "süre dolduğunda Mod C için ayrıca karar gerekir.")


def duz_metin(m: dict) -> str:
    s = [f"PVQuant günlük operasyon raporu · {m['gun']}", "", "HÜKÜM", m["hukum_cumle"], "", "SAĞLIK KOŞULARI", m["saglik_ayrinti"]]
    if m["bulgular"]:
        s += ["", "BULGULAR VE ÖNERİLEN İŞLEM"]
        for i, x in enumerate(m["bulgular"], 1):
            s.append(f"{i}. [{'HATA' if x['hukum'] == 'FAIL' else 'BULGU'}] {x['baslik']}")
            if x.get("ayrinti"):
                s.append(f"   Durum: {x['ayrinti']}")
            s += [f"   Etki: {x['etki']}", f"   Önerilen işlem: {x['islem']}"]
    s += ["", "BÖLÜM DURUMLARI"] + [f"- {b['ad']}: {b['durum']}" for b in m["bolumler"]]
    if m["golge"]:
        s += ["", "GÖLGE İZLEME", _golge_cumle(m["golge"])]
    if m["notlar"]:
        s += ["", "NOTLAR"] + [f"- {x}" for x in m["notlar"]]
    if m["ai"]:
        s += ["", "YAPAY ZEKÂ AÇIKLAMASI (yalnız yorumdur; hüküm değildir)", m["ai"]]
    if _AI_NOT[m["ai_durum"]]:
        s += ["", _AI_NOT[m["ai_durum"]]]
    s += ["", _KAPANIS]
    return "\n".join(s) + "\n"


# Renkler panelin açık yüz rol jetonlarından (.claude/skills/pvquant-tasarim/referans/jetonlar.md «Renk rolleri»): başarı / uyarı (dikkat) /
# kritik (dolu) / nötr. Grafik amberi ve etkileşim mavisi KULLANILMAZ (bağlantı ve düğme yok). Ağırlık merdiveni 400/600.
_R = {"PASS": ("#E8F3EC", "#166534"), "BULGU": ("#FBF0DC", "#8A5206"), "FAIL": ("#B3452B", "#FFFFFF"), "YOK": ("#F3F5FA", "#3B4458")}
_METIN, _IKINCIL, _SOLUK, _ZEMIN, _KART, _KENAR, _YUZEY = "#111827", "#3B4458", "#5F6982", "#EAEEF5", "#FFFFFF", "#D2D9E6", "#F3F5FA"
_FONT = "Inter,Arial,Helvetica,sans-serif"
_SAR = "word-break:break-word;overflow-wrap:anywhere"
_P = f"margin:0 0 10px;color:{_IKINCIL};font-size:15px;line-height:1.55;{_SAR}"
_H2 = f"font-size:13px;line-height:1.4;color:{_SOLUK};margin:24px 0 10px;font-weight:600;letter-spacing:.04em;text-transform:uppercase"


def _rozet(metin: str, hukum: str, e) -> str:
    a, y = _R.get(hukum, _R["YOK"])
    return f'<span style="display:inline-block;padding:3px 9px;border-radius:4px;font-size:13px;line-height:1.4;background:{a};color:{y};font-weight:600">{e(metin)}</span>'


def html_govde(m: dict, baslik: str) -> str:
    e = _html.escape
    g = [f'<h2 style="{_H2}">Sağlık koşuları</h2><p style="{_P}">{e(m["saglik_ayrinti"])}</p>']
    if m["bulgular"]:
        g.append(f'<h2 style="{_H2}">Bulgular ve önerilen işlem</h2>')
        for x in m["bulgular"]:
            g.append(f'<table width="100%" role="presentation" cellspacing="0" cellpadding="0" style="background:{_YUZEY};border:1px solid {_KENAR};border-radius:6px;margin:0 0 10px;table-layout:fixed"><tr><td style="padding:14px 16px 6px">'
                     f'<p style="margin:0 0 8px">{_rozet("Hata" if x["hukum"] == "FAIL" else "Bulgu", x["hukum"], e)}</p>'
                     f'<p style="margin:0 0 8px;color:{_METIN};font-size:16px;font-weight:600;line-height:1.45;{_SAR}">{e(x["baslik"])}</p>'
                     + (f'<p style="{_P}"><span style="font-weight:600;color:{_METIN}">Durum:</span> {e(x["ayrinti"])}</p>' if x.get("ayrinti") else "")
                     + f'<p style="{_P}"><span style="font-weight:600;color:{_METIN}">Etki:</span> {e(x["etki"])}</p>'
                     f'<p style="{_P}"><span style="font-weight:600;color:{_METIN}">Önerilen işlem:</span> {e(x["islem"])}</p></td></tr></table>')
    g.append(f'<h2 style="{_H2}">Bölüm durumları</h2><table width="100%" role="presentation" cellspacing="0" cellpadding="0" style="table-layout:fixed">')
    for b in m["bolumler"]:
        g.append(f'<tr><td style="padding:7px 0;border-bottom:1px solid {_KENAR};font-size:15px;line-height:1.45;color:{_METIN};{_SAR}">{e(b["ad"])}</td>'
                 f'<td align="right" style="padding:7px 0;border-bottom:1px solid {_KENAR};width:132px">{_rozet(b["durum"], b["hukum"], e)}</td></tr>')
    g.append("</table>")
    if m["golge"]:
        g.append(f'<h2 style="{_H2}">Gölge izleme</h2><p style="{_P}">{e(_golge_cumle(m["golge"]))}</p>')
    if m["notlar"]:
        g.append(f'<h2 style="{_H2}">Notlar</h2>' + "".join(f'<p style="{_P}">{e(x)}</p>' for x in m["notlar"]))
    if m["ai"]:
        g.append(f'<h2 style="{_H2}">Yapay zekâ açıklaması</h2><p style="margin:0 0 8px;color:{_SOLUK};font-size:13px;line-height:1.5">Yalnız yorumdur; hüküm değildir.</p>')
        g += [f'<p style="{_P}">{e(p)}</p>' for p in m["ai"].split("\n")]
    alt = (e(_AI_NOT[m["ai_durum"]]) + "<br><br>" if _AI_NOT[m["ai_durum"]] else "") + e(_KAPANIS)
    return (
        '<!doctype html><html lang="tr"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{e(baslik)}</title></head><body style="margin:0;background:{_ZEMIN};padding:20px 10px;font-family:{_FONT}">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="width:100%;max-width:620px;margin:0 auto;background:{_KART};border:1px solid {_KENAR};border-radius:8px;font-family:{_FONT};color:{_METIN};table-layout:fixed">'
        f'<tr><td style="padding:18px 22px;border-bottom:1px solid {_KENAR}"><span style="font-size:18px;font-weight:600;color:{_METIN}">PVQuant</span>'
        f'<div style="color:{_SOLUK};font-size:13px;line-height:1.55;margin-top:4px">Günlük operasyon raporu · {e(m["gun"])}</div></td></tr>'
        '<tr><td style="padding:22px 22px 14px">'
        + _rozet(m["rozet"], m["genel"], e) +
        f'<h1 style="font-size:22px;line-height:1.3;margin:12px 0 8px;font-weight:600;color:{_METIN};{_SAR}">{e(m["hukum_cumle"])}</h1>'
        + "".join(g) + '</td></tr>'
        f'<tr><td style="border-top:1px solid {_KENAR};padding:16px 22px;font-size:13px;line-height:1.6;color:{_SOLUK};{_SAR}">{alt}</td></tr></table></body></html>')


def eposta(ozet: dict, ai_md: str | None = None) -> dict:
    m = model(ozet, ai_md)
    k = konu(m)
    e = {"konu": k, "metin": duz_metin(m), "html": html_govde(m, k), "model": m}
    # öz-denetim: hüküm belirteci üç çıktıda da var ve girdiyle aynı; değilse şablon üretilmedi sayılır (çağıran eski biçime döner)
    if f": {m['genel']}" not in e["konu"] or f"Genel hüküm: {m['genel']}" not in e["metin"] or _html.escape(f"Genel hüküm: {m['genel']}") not in e["html"]:
        raise GirdiHatasi("öz-denetim: hüküm çıktıya aynen yansımadı")
    return e


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ozet", required=True)
    p.add_argument("--ai")
    p.add_argument("--cikti", required=True, help="dizin: konu.txt, govde.txt, govde.html")
    a = p.parse_args()
    try:
        ai = Path(a.ai).read_text(encoding="utf-8", errors="replace") if a.ai and Path(a.ai).is_file() else None
        e = eposta(json.loads(Path(a.ozet).read_text(encoding="utf-8")), ai)
    except (GirdiHatasi, OSError, ValueError) as h:
        print(json.dumps({"durum": "uretilemedi", "neden": f"{type(h).__name__}: {redakte(h)}"[:200]}, ensure_ascii=False))
        return 2
    d = Path(a.cikti)
    d.mkdir(parents=True, exist_ok=True)
    gecici = [(d / ad, d / (ad + ".yeni"), icerik) for ad, icerik in (("konu.txt", e["konu"]), ("govde.txt", e["metin"]), ("govde.html", e["html"]))]
    for _, yeni, icerik in gecici:   # önce üçü de yazılır, sonra yer değiştirir: yarım kalmış çıktı «üretildi» sayılmasın
        yeni.write_text(icerik, encoding="utf-8")
    for hedef, yeni, _ in gecici:
        yeni.replace(hedef)
    print(json.dumps({"durum": "ok", "konu": e["konu"], "hukum": e["model"]["genel"], "bulgu": e["model"]["n"], "ai": e["model"]["ai_durum"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
