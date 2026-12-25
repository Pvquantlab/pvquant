"""P6 V2 — 6.9 DSG uzlaştırma belgesi (SAF çekirdek). Kullanıcının yüklediği belge AYRIŞTIRILIR, doğrulanır ve sürümlenir; PVQuant hesabının ya da sözleşme
dağılımının ÜZERİNE YAZILMAZ. Üç tutar ayrı tutulur: belgedeki tutar, sistemde hesaplanan tutar, sözleşmeyle dağıtılan tutar. Fark yönü adıyla yazılır
(belge − hesap). Aynı dönem, kapsam, birim ve kural sicili yoksa kıyas YAPILMAZ. Grup toplamından üye payı ÜRETİLMEZ. Bilinmeyen sütun ve kalem kaybolmaz:
saklanır, inceleme listesinde gösterilir, hesaba katılmaz, onay ister. Belirsiz sayı («1.234») tahmin edilmez.

İşaret: borç −, alacak + (tutar sütunu büyüklüktür; yön ayrı). Gerçek resmî örnek ve kurum kabulü YOKTUR: sütun eşleme bir ADAYDIR, resmî uyumluluk gerçek
örnekle sınanacaktır. Kaynak türü beyandır; doğrulanmışlık sağlamaz."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from pvquant.ext.turkiye import takvim

SURUM = "p6-belge-1"
AZAMI_BAYT = 2 * 1024 * 1024
AZAMI_SATIR = 5000
AZAMI_ACIK_BAYT = 25 * 1024 * 1024      # XLSX bir ZIP'tir: açılmış toplam boyut ve dosya sayısı sınırı (toplu yüklemedeki ile aynı)
AZAMI_ZIP_DOSYA = 2000
KALEMLER = {"GRUP_EDT": "Grup enerji dengesizlik tutarı", "BIREYSEL_EDT": "Bireysel enerji dengesizlik tutarı", "KUPST": "Kesinleşmiş üretim planından sapma tutarı",
            "GDDK": "Geçmişe dönük düzeltme kalemi", "PIU": "Piyasa işletim ücreti"}
TOPLAM_KODLARI = ("TOPLAM", "BELGE_TOPLAMI", "GENEL_TOPLAM")
BELGE_TURLERI = ("grup_toplami", "uye_detayi", "epys_uye_detayi", "fatura_kalemi")
BELGE_TURU_AD = {"grup_toplami": "Grup toplamı", "uye_detayi": "Üye detayı", "epys_uye_detayi": "EPYS üye detayı", "fatura_kalemi": "Fatura kalemi"}
KAYNAK_TURLERI = ("epys_disa_aktarim", "kurum_bildirimi", "elle_hazirlanan", "diger")
KAYNAK_AD = {"epys_disa_aktarim": "EPYS dışa aktarımı (beyan)", "kurum_bildirimi": "Kurum bildirimi (beyan)", "elle_hazirlanan": "Elle hazırlanan tablo", "diger": "Diğer"}
ROLLER = ("grup", "donem", "versiyon_donemi", "revizyon", "kalem", "yon", "tutar", "kesinti", "net", "organizasyon", "organizasyon_kodu", "satir_turu")
_IPUCU = {"grup": ("grup", "dsg"), "versiyon_donemi": ("versiyon",), "donem": ("donem", "period", "fatura_d"), "revizyon": ("revizyon", "revision"),
          "kalem": ("kalem", "item", "aciklama"), "yon": ("yon", "borc_alacak", "b/a"), "kesinti": ("kesinti", "mahsup"), "net": ("net",),
          "tutar": ("tutar", "amount", "bedel"), "organizasyon_kodu": ("organizasyon_kod", "katilimci_kod", "eic", "organizasyon_id"),
          "organizasyon": ("organizasyon", "katilimci", "uye", "sirket"), "satir_turu": ("satir_tur", "tur")}
_DONEM = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
KURUS = Decimal("0.01")
ETIKET_BELGE = "Yüklenen belgedeki tutar"
ETIKET_HESAP = "Sistemde hesaplanan tutar"
ETIKET_SOZLESME = "Sözleşmeyle dağıtılan tutar"


class BelgeHatasi(ValueError):
    """Dosya ya da girdi hatası (API 422)."""


class BelirsizSayi(ValueError):
    """Sayının ondalık biçimi belirsiz; kullanıcı onaylamadan çözülmez."""


def _sade(s: str) -> str:
    return str(s).strip().lower().translate(str.maketrans("çğıöşüâîİ", "cgiosuaii")).replace(" ", "_")


def tl(d: Decimal | None) -> str | None:
    """Decimal → kuruş hassasiyetli metin («-1005.01»). JSON'da para METİN olarak taşınır (kayan nokta yok)."""
    return None if d is None else str(d.quantize(KURUS, rounding=ROUND_HALF_UP))


def tr_tl(d) -> str:
    """Türkçe para metni: -1005.01 → «−1.005,01»."""
    if d is None:
        return "—"
    q = Decimal(str(d)).quantize(KURUS, rounding=ROUND_HALF_UP)
    tam, kesir = f"{abs(q):.2f}".split(".")
    grup = ""
    while len(tam) > 3:
        grup = "." + tam[-3:] + grup; tam = tam[:-3]
    return ("−" if q < 0 else "") + tam + grup + "," + kesir


def sayi_coz(metin, ondalik: str | None = None) -> Decimal:
    """Türkçe ya da nokta ondalıklı sayı. İki ayırıcı da varsa SONUNCUSU ondalıktır («1.005,01», «1,005.01»). Tek ayırıcının ardında tam üç hane varsa
    («1.234», «1,234») biçim BELİRSİZDİR: `ondalik` («,» ya da «.») verilmeden çözülmez. Parantez ve eksi işareti eksi sayıdır."""
    t = str(metin if metin is not None else "").strip().replace("−", "-").replace(" ", "").replace("\u00a0", "").replace("TL", "").replace("₺", "")
    eksi = False
    if t.startswith("(") and t.endswith(")"):
        eksi, t = True, t[1:-1]
    if t.startswith("-"):
        eksi, t = not eksi, t[1:]
    elif t.startswith("+"):
        t = t[1:]
    if not t or not re.fullmatch(r"\d[\d.,]*", t):
        raise BelgeHatasi(f"sayı okunamadı: «{str(metin)[:30]}»")
    nokta, virgul = t.count("."), t.count(",")
    if nokta and virgul:
        ond = "," if t.rfind(",") > t.rfind(".") else "."
    elif nokta + virgul == 0:
        ond = None
    else:
        a = "." if nokta else ","
        adet = nokta or virgul
        son = t.rsplit(a, 1)[1]
        if adet > 1:
            if not all(len(p) == 3 for p in t.split(a)[1:]):
                raise BelgeHatasi(f"sayı okunamadı: «{str(metin)[:30]}»")
            ond = "," if a == "." else "."          # yinelenen ayırıcı binliktir
        elif len(son) == 3:
            if ondalik not in (",", "."):
                raise BelirsizSayi(f"«{str(metin)[:30]}» binlik mi ondalık mı belli değil")
            ond = ondalik
        else:
            ond = a
    binlik = {",": ".", ".": ",", None: ""}[ond]
    if binlik:
        parcalar = t.split(ond)[0].split(binlik) if ond else t.split(binlik)
        if len(parcalar) > 1 and (not 1 <= len(parcalar[0]) <= 3 or not all(len(p) == 3 for p in parcalar[1:])):
            raise BelgeHatasi(f"sayı okunamadı: «{str(metin)[:30]}»")
        t = t.replace(binlik, "")
    if ond:
        t = t.replace(ond, ".")
    try:
        d = Decimal(t)
    except InvalidOperation:
        raise BelgeHatasi(f"sayı okunamadı: «{str(metin)[:30]}»") from None
    return -d if eksi else d


def yon_coz(v: str) -> str | None:
    s = _sade(v)
    if s in ("borc", "b", "debit", "borclu"):
        return "borc"
    if s in ("alacak", "a", "credit", "alacakli"):
        return "alacak"
    return None


def donem_dogrula(v: str, ad: str = "dönem") -> str:
    t = str(v or "").strip()
    if not _DONEM.fullmatch(t):
        raise BelgeHatasi(f"{ad} YYYY-AA biçiminde olmalı")
    return t


def bildirim_takvimi(donem: str) -> dict:
    """Uzlaştırma bildirim günleri: ön bildirim izleyen ayın 11'i (metinde tatil kayması YOK), nihai bildirim izleyen ayın 15'i; tatile gelirse izleyen ilk iş günü."""
    d = donem_dogrula(donem)
    y, a = int(d[:4]), int(d[5:7])
    y2, a2 = (y + 1, 1) if a == 12 else (y, a + 1)
    nihai = date(y2, a2, 15); kaydirilmis = takvim.is_gununa_kaydir(nihai)
    return {"donem": d, "on_bildirim": date(y2, a2, 11).isoformat(), "on_bildirim_notu": "Ön bildirim günü için metinde tatil kayması yok.",
            "nihai": kaydirilmis.isoformat(), "nihai_kaydi": kaydirilmis != nihai,
            "nihai_notu": (f"Ayın 15'i ({nihai.strftime('%d.%m.%Y')}) iş günü değil; izleyen ilk iş günü." if kaydirilmis != nihai else None)}


def net_denetimi(brut, kesinti, belge_net) -> dict:
    """Net = brüt − kesinti. Belgedeki net ile hesaplanan net uyuşmuyorsa UYARI üretilir; belge değeri DEĞİŞTİRİLMEZ."""
    hesap = (Decimal(str(brut)) - Decimal(str(kesinti))).quantize(KURUS, rounding=ROUND_HALF_UP)
    belge = Decimal(str(belge_net)).quantize(KURUS, rounding=ROUND_HALF_UP)
    return {"hesaplanan_net": tl(hesap), "belge_net": tl(belge), "uyusuyor": hesap == belge, "fark": tl(belge - hesap),
            "uyari": None if hesap == belge else f"Belgedeki net tutar ({tr_tl(belge)}) brüt − kesinti ({tr_tl(hesap)}) ile uyuşmuyor; belge değeri değiştirilmedi."}


def belge_oku(icerik: bytes, dosya_adi: str | None = None) -> dict:
    """CSV (`;` ya da `,`) ya da XLSX. Bütün hücreler METİN. Sütun eşleme ÖNERİLİR (aday); kullanıcı değiştirebilir. Hiçbir şey yazmaz."""
    if not icerik:
        raise BelgeHatasi("Dosya boş.")
    if len(icerik) > AZAMI_BAYT:
        raise BelgeHatasi(f"Dosya en çok {AZAMI_BAYT // (1024 * 1024)} MB olabilir.")
    if icerik[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(icerik)) as z:
                uyeler = z.infolist()
                if sum(i.file_size for i in uyeler) > AZAMI_ACIK_BAYT or len(uyeler) > AZAMI_ZIP_DOSYA:
                    raise BelgeHatasi("Excel dosyasının açılmış içeriği sınırı aşıyor.")
        except zipfile.BadZipFile:
            raise BelgeHatasi("Excel dosyası okunamadı.") from None
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(icerik), read_only=True, data_only=True)
        except Exception:   # noqa: BLE001 — bozuk dosya tek iletiyle reddedilir
            raise BelgeHatasi("Excel dosyası okunamadı.") from None
        try:
            if not wb.worksheets:
                raise BelgeHatasi("Excel dosyası okunamadı.")
            tablo = [[("" if c is None else str(c).strip()) for c in r] for r in wb.worksheets[0].iter_rows(values_only=True, max_row=AZAMI_SATIR + 5)]
        finally:
            wb.close()
        bicim = "xlsx"
    else:
        try:
            metin = icerik.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise BelgeHatasi("Dosya UTF-8 değil; CSV'yi UTF-8 olarak kaydedin ya da XLSX yükleyin.") from None
        if "\x00" in metin:
            raise BelgeHatasi("Dosya metin değil.")
        ilk = metin.split("\n", 1)[0]
        ayrac = ";" if ilk.count(";") >= ilk.count(",") and ilk.count(";") > 0 else ","
        tablo = [[(h or "").strip() for h in r] for r in csv.reader(io.StringIO(metin), delimiter=ayrac)]
        bicim = "csv"
    tablo = [r for r in tablo if any(h != "" for h in r)]
    if len(tablo) < 2:
        raise BelgeHatasi("Dosyada veri satırı yok.")
    if len(tablo) - 1 > AZAMI_SATIR:
        raise BelgeHatasi(f"En çok {AZAMI_SATIR} satır okunur.")
    baslik = tablo[0]
    if len(set(baslik)) != len(baslik) or any(h == "" for h in baslik):
        raise BelgeHatasi("Başlık satırında boş ya da yinelenen sütun adı var.")
    sade = [_sade(h) for h in baslik]
    esleme: dict[str, str] = {}; kullanilan: set[int] = set()
    for rol in ("versiyon_donemi", "organizasyon_kodu", "satir_turu", "grup", "donem", "revizyon", "kalem", "yon", "kesinti", "net", "tutar", "organizasyon"):
        for i, h in enumerate(sade):
            if i in kullanilan:
                continue
            if any(h == ip or h.startswith(ip) or (len(ip) > 3 and ip in h) for ip in _IPUCU[rol]):
                esleme[rol] = baslik[i]; kullanilan.add(i); break
    return {"bicim": bicim, "basliklar": baslik, "satirlar": [(r + [""] * len(baslik))[:len(baslik)] for r in tablo[1:]], "esleme_onerisi": esleme,
            "sha256": hashlib.sha256(icerik).hexdigest(), "dosya_adi": (dosya_adi or "")[:200]}


def belge_dogrula(okuma: dict, fatura_donemi: str, grup_kodu: str, uyeler: list[dict], kaynak_turu: str = "diger", versiyon_donemi: str | None = None,
                  revizyon: str | None = None, esleme: dict | None = None, kalem_esleme: dict | None = None, ondalik: str | None = None) -> dict:
    """Önizleme doğrulaması (SAF). `uyeler`: [{"kod", "ad"}] — eşleme KODLA; ad yalnız tek üyede geçiyorsa kabul edilir (aynı adlı kuruluş adla eşlenmez).
    Hatalı belge onaylanamaz. Bilinmeyen kalem hata DEĞİLDİR: saklanır, hesaba katılmaz, onay ister."""
    fd = donem_dogrula(fatura_donemi, "fatura dönemi")
    if kaynak_turu not in KAYNAK_TURLERI:
        raise BelgeHatasi("kaynak türü " + ", ".join(KAYNAK_TURLERI) + " içinden olmalı")
    if ondalik not in (None, "", ",", "."):
        raise BelgeHatasi("ondalık ayırıcı «,» ya da «.» olmalı")
    ondalik = ondalik or None
    baslik = okuma["basliklar"]
    es = dict(okuma["esleme_onerisi"]); es.update({k: v for k, v in (esleme or {}).items() if v})
    for rol, ad in es.items():
        if rol not in ROLLER or ad not in baslik:
            raise BelgeHatasi(f"Sütun eşleme geçersiz: {rol} → {ad}")
    if len(set(es.values())) != len(es):
        raise BelgeHatasi("Aynı sütun iki role eşlenemez.")
    kes = {str(k).strip(): str(v).strip() for k, v in (kalem_esleme or {}).items()}
    for k, v in kes.items():
        if v not in KALEMLER:
            raise BelgeHatasi(f"Kalem eşleme geçersiz: {k} → {v}")
    hatalar: list[dict] = []; uyarilar: list[str] = []
    for zorunlu in ("kalem", "tutar"):
        if zorunlu not in es:
            hatalar.append({"satir": None, "kod": "esleme_eksik", "metin": f"«{zorunlu}» sütunu eşlenmedi."})
    ix = {rol: baslik.index(ad) for rol, ad in es.items()}
    eslenmeyen = [h for h in baslik if h not in es.values()]

    def hucre(r, rol):
        i = ix.get(rol)
        return r[i].strip() if i is not None else ""

    kod_uye = {str(u["kod"]).strip(): u for u in uyeler if u.get("kod")}
    ad_uye: dict[str, list[dict]] = {}
    for u in uyeler:
        ad_uye.setdefault(_sade(u["ad"]), []).append(u)
    vd_param = donem_dogrula(versiyon_donemi, "versiyon dönemi") if versiyon_donemi else None
    satirlar: list[dict] = []; vdler: set[str] = set(); revler: set[str] = set(); belge_toplami: Decimal | None = None; belirsiz = 0
    for no, r in enumerate(okuma["satirlar"], start=1):
        if "kalem" not in ix or "tutar" not in ix:
            break
        g = hucre(r, "grup")
        if "grup" in ix and g != grup_kodu:
            hatalar.append({"satir": no, "kod": "yanlis_grup", "metin": f"Satır «{g or 'boş'}» grubuna ait; bu portföyün DSG kodu «{grup_kodu}»."})
            continue
        d = hucre(r, "donem")
        if "donem" in ix and d != fd:
            hatalar.append({"satir": no, "kod": "yanlis_ay", "metin": f"Satır «{d or 'boş'}» dönemine ait; seçilen fatura dönemi {fd}."})
            continue
        vd = hucre(r, "versiyon_donemi") if "versiyon_donemi" in ix else (vd_param or fd)
        if not _DONEM.fullmatch(vd):
            hatalar.append({"satir": no, "kod": "donem_bicimi", "metin": "Versiyon dönemi YYYY-AA biçiminde olmalı."})
            continue
        if vd < fd:
            hatalar.append({"satir": no, "kod": "ters_donem", "metin": f"Versiyon dönemi ({vd}) fatura döneminden ({fd}) önce olamaz."})
            continue
        vdler.add(vd)
        if "revizyon" in ix:
            revler.add(hucre(r, "revizyon"))
        ham_kalem = hucre(r, "kalem")
        if not ham_kalem:
            hatalar.append({"satir": no, "kod": "kalem_bos", "metin": "Kalem kodu boş."})
            continue
        try:
            tutar = sayi_coz(hucre(r, "tutar"), ondalik)
            kesinti = sayi_coz(hucre(r, "kesinti"), ondalik) if ("kesinti" in ix and hucre(r, "kesinti")) else None
            net = sayi_coz(hucre(r, "net"), ondalik) if ("net" in ix and hucre(r, "net")) else None
        except BelirsizSayi as e:
            belirsiz += 1
            hatalar.append({"satir": no, "kod": "belirsiz_sayi", "metin": f"{e}; ondalık ayırıcıyı onaylayın."})
            continue
        except BelgeHatasi as e:
            hatalar.append({"satir": no, "kod": "sayi", "metin": str(e)})
            continue
        if "yon" in ix:
            yon = yon_coz(hucre(r, "yon"))
            if yon is None:
                hatalar.append({"satir": no, "kod": "yon", "metin": f"Yön «{hucre(r, 'yon')[:20]}» okunamadı; borç ya da alacak olmalı."})
                continue
            if tutar < 0:
                hatalar.append({"satir": no, "kod": "isaret_yon_celiskisi", "metin": "Yön sütunu varken tutar işaretsiz yazılmalı; eksi tutar ile yön birlikte belirsizdir."})
                continue
        else:
            yon = "borc" if tutar < 0 else "alacak"
            tutar = abs(tutar)
        isaretli = -tutar if yon == "borc" else tutar
        if ham_kalem.upper() in TOPLAM_KODLARI:
            belge_toplami = isaretli
            continue
        kalem = kes.get(ham_kalem) or (ham_kalem if ham_kalem in KALEMLER else None)
        cati = _sade(hucre(r, "satir_turu")) in ("cati", "cati_uevcb", "roof") if "satir_turu" in ix else False
        okod = hucre(r, "organizasyon_kodu"); oad = hucre(r, "organizasyon")
        uye = None
        if okod or oad:
            if okod:
                uye = kod_uye.get(okod)
                if uye is None:
                    hatalar.append({"satir": no, "kod": "uye_eslenemedi", "metin": f"Organizasyon kodu «{okod}» bu grubun dönem üyeleri arasında yok."})
                    continue
            else:
                adaylar = ad_uye.get(_sade(oad), [])
                if len(adaylar) != 1:
                    hatalar.append({"satir": no, "kod": "uye_eslenemedi",
                                    "metin": (f"«{oad}» adı {len(adaylar)} üyede geçiyor; adla eşleme yapılmaz, organizasyon kodu gerekir." if len(adaylar) > 1
                                              else f"«{oad}» bu grubun dönem üyeleri arasında yok.")})
                    continue
                uye = adaylar[0]
        satir = {"no": no, "kalem": kalem, "kalem_ham": ham_kalem, "bilinen": kalem is not None, "yon": yon, "tutar": tl(tutar), "isaretli": tl(isaretli),
                 "uye_kodu": (uye or {}).get("kod"), "uye_adi": (uye or {}).get("ad"), "uye_plant_id": (uye or {}).get("plant_id"), "cati": cati,
                 "diger": {h: r[baslik.index(h)] for h in eslenmeyen if r[baslik.index(h)] != ""}}
        if net is not None:
            nd = net_denetimi(tutar, kesinti or Decimal(0), net)
            satir["kesinti"] = tl(kesinti or Decimal(0)); satir["net"] = nd["belge_net"]
            if not nd["uyusuyor"]:
                uyarilar.append(f"Satır {no}: {nd['uyari']}")
        satirlar.append(satir)
    if belirsiz:
        uyarilar.append(f"{belirsiz} satırda sayı biçimi belirsiz; ondalık ayırıcı onaylanmadan çözülmez.")
    if len(vdler) > 1:
        hatalar.append({"satir": None, "kod": "karisik_versiyon", "metin": "Dosyada birden çok versiyon dönemi var; her versiyon ayrı belge olarak yüklenir."})
    if len(revler) > 1:
        hatalar.append({"satir": None, "kod": "karisik_revizyon", "metin": "Dosyada birden çok revizyon var; her revizyon ayrı belge olarak yüklenir."})
    vd = next(iter(vdler)) if len(vdler) == 1 else (vd_param or fd)
    rev = (next(iter(revler)) if len(revler) == 1 else None) or (str(revizyon).strip() if revizyon not in (None, "") else None)
    sayilan = [s for s in satirlar if not s["cati"]]
    uye_satiri = [s for s in sayilan if s["uye_kodu"] or s["uye_adi"]]
    belge_turu = "uye_detayi" if uye_satiri else "grup_toplami"
    if kaynak_turu == "epys_disa_aktarim" and uye_satiri:
        belge_turu = "epys_uye_detayi"

    def top(sec):
        return sum((Decimal(s["isaretli"]) for s in sayilan if sec(s)), Decimal(0))
    kalem_top = {k: tl(top(lambda s, k=k: s["kalem"] == k)) for k in KALEMLER if any(s["kalem"] == k for s in sayilan)}
    bilinmeyen = [s for s in sayilan if not s["bilinen"]]
    grup_edt = top(lambda s: s["kalem"] == "GRUP_EDT" and not s["uye_kodu"] and not s["uye_adi"]) if any(s["kalem"] == "GRUP_EDT" and not s["uye_kodu"] and not s["uye_adi"]
                                                                                                    for s in sayilan) else None
    tum = top(lambda s: True)
    if belge_toplami is not None and belge_toplami != tum:
        uyarilar.append(f"Belgedeki toplam satırı ({tr_tl(belge_toplami)}) satırların toplamıyla ({tr_tl(tum)}) uyuşmuyor; belge değeri değiştirilmedi.")
    if any(s["cati"] for s in satirlar):
        uyarilar.append(f"{sum(1 for s in satirlar if s['cati'])} çatı UEVÇB satırı toplama eklenmedi; anlamı bilinmediği için işaretlendi.")
    if eslenmeyen:
        uyarilar.append("Eşlenmeyen sütunlar saklandı, hesaba katılmadı: " + ", ".join(eslenmeyen) + ".")
    if bilinmeyen:
        uyarilar.append(f"{len(bilinmeyen)} bilinmeyen kalem saklandı ve inceleme listesine alındı; kıyasa katılmaz, onayınız gerekir.")
    if belge_turu == "grup_toplami":
        uyarilar.append("Belge üye kırılımı içermiyor; grup toplamından üye payı üretilmez.")
    if vd != fd:
        uyarilar.append(f"Düzeltme belgesi: formül ve eşik {fd} dönemine, nakit etkisi {vd} dönemine aittir.")
    uye_top: dict[str, dict] = {}
    for s in uye_satiri:
        u = uye_top.setdefault(s["uye_kodu"] or s["uye_adi"], {"uye_kodu": s["uye_kodu"], "uye_adi": s["uye_adi"], "uye_plant_id": s["uye_plant_id"], "kalemler": {}, "net": Decimal(0)})
        u["kalemler"][s["kalem"] or s["kalem_ham"]] = tl(Decimal(u["kalemler"].get(s["kalem"] or s["kalem_ham"], "0")) + Decimal(s["isaretli"]))
        u["net"] += Decimal(s["isaretli"])
    icerik = {"surum": SURUM, "grup": grup_kodu, "fatura_donemi": fd, "versiyon_donemi": vd, "kural_donemi": fd, "nakit_donemi": vd, "revizyon": rev, "belge_turu": belge_turu,
              "kaynak_turu": kaynak_turu, "birim": "TL", "isaret": "borç −, alacak +", "satirlar": satirlar,
              "toplamlar": {"grup_edt_tl": tl(grup_edt), "kalemler": kalem_top, "bilinen_net_tl": tl(top(lambda s: s["bilinen"])), "bilinmeyen_tl": tl(top(lambda s: not s["bilinen"])),
                            "tum_kalemler_net_tl": tl(tum), "belge_toplam_satiri_tl": tl(belge_toplami)},
              "uye_kirilimi": bool(uye_satiri), "uye_tutarlari": [{**{k: v for k, v in u.items() if k != "net"}, "belgedeki_net_tl": tl(u["net"])} for u in uye_top.values()],
              "bilinmeyen_kalemler": sorted({s["kalem_ham"] for s in bilinmeyen}), "bilinmeyen_sutunlar": eslenmeyen,
              "inceleme_listesi": [{"no": s["no"], "kalem_ham": s["kalem_ham"], "yon": s["yon"], "tutar": s["tutar"], "neden": "çatı UEVÇB satırı" if s["cati"] else "bilinmeyen kalem"}
                                   for s in satirlar if s["cati"] or not s["bilinen"]]}
    if not satirlar and not hatalar:
        hatalar.append({"satir": None, "kod": "bos", "metin": "Dosyada geçerli satır yok."})
    kapsam = hashlib.sha256(json.dumps({"sha": okuma["sha256"], "fd": fd, "grup": grup_kodu, "esleme": es, "kalem": kes, "ondalik": ondalik, "vd": vd_param, "rev": revizyon,
                                        "kaynak": kaynak_turu, "uyeler": sorted(str(u.get("kod") or u["ad"]) for u in uyeler)}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {"durum": "gecerli" if not hatalar else "hatali", "etiket": ETIKET_BELGE, "dosya": {"ad": okuma["dosya_adi"], "sha256": okuma["sha256"], "bicim": okuma["bicim"]},
            "basliklar": baslik, "esleme": es, "kalem_esleme": kes, "hatalar": hatalar, "uyarilar": uyarilar, "icerik": icerik,
            "onay_gerekli": (["bilinmeyen_kalem"] if bilinmeyen else []) + (["bilinmeyen_sutun"] if eslenmeyen else []), "satir_sayisi": len(okuma["satirlar"]),
            "kapsam_ozeti": kapsam, "takvim": bildirim_takvimi(fd), "kaynak_notu": "Kaynak türü kullanıcı beyanıdır; belgenin kurumca doğrulandığı anlamına gelmez.",
            "sablon_notu": "Sütun eşleme bir adaydır; resmî biçimle uyumu gerçek örnekle sınanmadı."}


def kiyas(icerik: dict, hesap: dict | None, kural_sicili_sha: str | None = None, on_hesap_etiketi: str | None = None) -> dict:
    """Belgedeki grup EDT ↔ sistemde hesaplanan grup EDT. Fark = BELGE − HESAP. Aynı dönem, kapsam (grup), birim ve kural sicili yoksa kıyaslanamaz.
    Belge üye kırılımı içermiyorsa üye düzeyinde kıyas ÜRETİLMEZ. Belgedeki üye tutarı ayrı alanda kalır; hesabı ya da sözleşme payını değiştirmez."""
    ust = {"belgedeki": {"etiket": ETIKET_BELGE, "grup_edt_tl": icerik["toplamlar"]["grup_edt_tl"], "bilinmeyen_tl": icerik["toplamlar"]["bilinmeyen_tl"],
                         "tum_kalemler_net_tl": icerik["toplamlar"]["tum_kalemler_net_tl"]},
           "hesaplanan": {"etiket": ETIKET_HESAP, "grup_edt_tl": None}, "sozlesmeyle_dagitilan": {"etiket": ETIKET_SOZLESME, "tutar_tl": None, "not": "Üye dağılım belgelerinden okunur; bu kıyasta kullanılmaz."},
           "fark_tanimi": "belge − hesap", "uye_kirilimi": icerik["uye_kirilimi"],
           "uye_notu": None if icerik["uye_kirilimi"] else "Belge üye kırılımı içermiyor; üye düzeyinde resmî kıyas üretilmez.", "uye_kiyasi": None}
    nedenler = []
    if hesap is None:
        nedenler.append("bu dönem için sistemde hesap kaydı yok")
    else:
        if hesap.get("donem") != icerik["kural_donemi"]:
            nedenler.append(f"dönem farklı (belge {icerik['kural_donemi']}, hesap {hesap.get('donem')})")
        if (hesap.get("grup") or None) != icerik["grup"]:
            nedenler.append("kapsam farklı (hesap kaydı başka gruba ait ya da grup kodu yok)")
        if hesap.get("birim") != icerik["birim"]:
            nedenler.append("birim farklı")
        if not hesap.get("kural_sicili_sha") or (kural_sicili_sha and hesap["kural_sicili_sha"] != kural_sicili_sha):
            nedenler.append("kural sicili farklı ya da hesap kaydında kural kimliği yok")
        if hesap.get("grup_edt_tl") is None:
            nedenler.append("hesap kaydında grup tutarı yok")
    if icerik["toplamlar"]["grup_edt_tl"] is None:
        nedenler.append("belgede grup EDT kalemi yok")
    if nedenler:
        return {**ust, "durum": "kiyaslanamaz", "nedenler": nedenler}
    h = Decimal(str(hesap["grup_edt_tl"])).quantize(KURUS, rounding=ROUND_HALF_UP); b = Decimal(icerik["toplamlar"]["grup_edt_tl"])
    fark = b - h
    yon = "fark yok" if fark == 0 else (f"belge, hesaptan {tr_tl(abs(fark))} TL daha borçlu" if fark < 0 else f"belge, hesaptan {tr_tl(fark)} TL daha alacaklı")
    ust["hesaplanan"] = {"etiket": ETIKET_HESAP, "grup_edt_tl": tl(h), "kayit_id": hesap.get("kayit_id"), "hesap_zamani": hesap.get("hesap_zamani"), "kaynak": hesap.get("kaynak"),
                         "on_hesap": on_hesap_etiketi}
    out = {**ust, "durum": "ok", "belge_eksi_hesap_tl": tl(fark), "fark_yonu": yon, "k1": on_hesap_etiketi,
           "not": ("Hesaplanan tutar ön hesaptır; fark kesin sayılmaz. " if on_hesap_etiketi else "") + "Bilinmeyen kalemler farka katılmadı."}
    if icerik["uye_kirilimi"] and hesap.get("uyeler"):
        uk = []
        for u in icerik["uye_tutarlari"]:
            hu = hesap["uyeler"].get(str(u.get("uye_plant_id") or u.get("uye_kodu")))
            uk.append({"uye_kodu": u["uye_kodu"], "uye_adi": u["uye_adi"], "belgedeki_net_tl": u["belgedeki_net_tl"], "hesaplanan_net_tl": tl(Decimal(str(hu))) if hu is not None else None,
                       "belge_eksi_hesap_tl": tl(Decimal(u["belgedeki_net_tl"]) - Decimal(str(hu))) if hu is not None else None})
        out["uye_kiyasi"] = uk
    return out
