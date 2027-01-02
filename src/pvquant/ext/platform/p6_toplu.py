"""P6 V2 — 6.5 toplu santral ve üyelik yükleme: SAF okuma, sütun eşleme ve satır doğrulama (DB'siz).

İlkeler: kodlar METİNDİR (baştaki sıfır korunur); adla otomatik birleştirme yoktur (santral yalnız açık eşleme, PVQuant kimliği ya da birebir UEVÇB
koduyla bağlanır); belirsiz satır sessizce atlanmaz (her satır «geçerli» ya da nedenleriyle «hatalı»dır); sayısal eksi değer sayı olarak kalır;
hücre formülü kabul edilmez. Dosya boyutu, satır, sütun ve XLSX açılmış içerik sınırları okumadan ÖNCE denetlenir."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import uuid
import zipfile
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

ZORUNLU = ("kurulus", "portfoy", "katilimci", "santral", "uevcb", "ac_mw", "baslangic", "bitis_haric")
SECIMLI = ("enlem", "boylam", "santral_adi", "dc_kwp")
ALANLAR = ZORUNLU + SECIMLI
KOD_ALANLARI = ("kurulus", "katilimci", "santral", "uevcb")
ALAN_AD = {"kurulus": "Kuruluş kodu", "portfoy": "Portföy", "katilimci": "Piyasa katılımcısı kodu", "santral": "Santral kodu ya da PVQuant kimliği", "uevcb": "UEVÇB kodu",
           "ac_mw": "Kurulu güç (MW, AC)", "baslangic": "Üyelik başlangıcı (YYYY-AA-GG)", "bitis_haric": "Üyelik bitişi (YYYY-AA-GG, bu gün dâhil değil)",
           "enlem": "Enlem (yalnız yeni santral kaydı için)", "boylam": "Boylam (yalnız yeni santral kaydı için)", "santral_adi": "Santral adı (yalnız yeni santral kaydı için)",
           "dc_kwp": "Kurulu güç (kWp, DC; yalnız yeni santral kaydı için)"}
ES_AD = {"kurulus": ("kurulus", "kuruluş", "kurulus_kodu", "organizasyon"), "portfoy": ("portfoy", "portföy"), "katilimci": ("katilimci", "katılımcı", "katilimci_kodu"),
         "santral": ("santral", "santral_kodu", "tesis", "plant_id"), "uevcb": ("uevcb", "uevçb", "uevcb_kodu"), "ac_mw": ("ac_mw", "kurulu_guc_mw", "guc_mw"),
         "baslangic": ("baslangic", "başlangıç", "gecerli_bas"), "bitis_haric": ("bitis_haric", "bitiş_hariç", "gecerli_bit", "bitis"),
         "enlem": ("enlem", "lat"), "boylam": ("boylam", "lon"), "santral_adi": ("santral_adi", "santral_adı", "ad"), "dc_kwp": ("dc_kwp", "kurulu_guc_kwp")}
AZAMI_BAYT = 2 * 1024 * 1024
AZAMI_SATIR = 5000
AZAMI_SUTUN = 40
AZAMI_ACIK_BAYT = 25 * 1024 * 1024
AZAMI_HUCRE = 300
UZLASTIRMA_TURLERI = ("dsg", "toplayici")


class DosyaHatasi(ValueError):
    """Dosya okunamadı ya da sınır aşıldı (API 422/413)."""


def sablon_csv() -> str:
    """Örnek şablon: başlık + iki kurgusal satır. Kod sütunları metindir; tarih YYYY-AA-GG; ondalık nokta ya da virgül."""
    return ("kurulus,portfoy,katilimci,santral,uevcb,ac_mw,baslangic,bitis_haric,enlem,boylam,santral_adi,dc_kwp\n"
            "K01,ORNEK-PORTFOY,KA,S01,001,1.00,2027-01-01,2027-03-01,,,,\n"
            "K01,ORNEK-PORTFOY,KB,S02,002,0.80,2027-01-01,2027-03-01,,,,\n")


def _formul_mu(v: str) -> bool:
    """Hücre formül gibi mi? `=` ve `@` her zaman; `+`/`-` yalnız sayı DEĞİLSE (eksi sayı sayıdır, metne çevrilmez)."""
    t = v.strip()
    if not t:
        return False
    if t[0] in "=@":
        return True
    if t[0] in "+-":
        return sayi_coz(t) is None
    return False


def sayi_coz(v) -> Decimal | None:
    """«1.00», «1,00», «-0.60», «−0,60» → Decimal; binlik ayırıcılı ya da belirsiz biçim → None (tahmin edilmez)."""
    t = str(v if v is not None else "").strip().replace("−", "-").replace(" ", "")
    if not re.fullmatch(r"[+-]?\d+([.,]\d+)?", t):
        return None
    try:
        return Decimal(t.replace(",", "."))
    except InvalidOperation:
        return None


def dosya_oku(icerik: bytes, dosya_adi: str | None = None) -> dict:
    """CSV (UTF-8; ayırıcı `,` ya da `;`) ya da XLSX. Bütün hücreler METİN olarak döner. Döner {basliklar, satirlar, bicim, sha256, hucre_hatalari}.
    `hucre_hatalari`: {(satır_no, sütun_indeksi): ileti} — formül hücresi, sayı biçimli kod hücresi."""
    if not icerik:
        raise DosyaHatasi("Dosya boş.")
    if len(icerik) > AZAMI_BAYT:
        raise DosyaHatasi(f"Dosya en çok {AZAMI_BAYT // (1024 * 1024)} MB olabilir.")
    sha = hashlib.sha256(icerik).hexdigest()
    hatalar: dict[tuple[int, int], str] = {}
    if icerik[:2] == b"PK":
        tablo = _xlsx_oku(icerik, hatalar); bicim = "xlsx"
    else:
        try:
            metin = icerik.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise DosyaHatasi("Dosya UTF-8 değil; CSV'yi UTF-8 olarak kaydedin ya da XLSX yükleyin.") from None
        if "\x00" in metin:
            raise DosyaHatasi("Dosya metin değil.")
        ilk = metin.split("\n", 1)[0]
        ayirici = ";" if ilk.count(";") > ilk.count(",") else ","
        tablo = [[(h or "").strip() for h in r] for r in csv.reader(io.StringIO(metin), delimiter=ayirici)]
        bicim = "csv"
    tablo = [r for r in tablo if any(h != "" for h in r)]
    if not tablo:
        raise DosyaHatasi("Dosyada başlık satırı yok.")
    basliklar = tablo[0]; satirlar = tablo[1:]
    if len(basliklar) > AZAMI_SUTUN:
        raise DosyaHatasi(f"En çok {AZAMI_SUTUN} sütun okunur.")
    if len(satirlar) > AZAMI_SATIR:
        raise DosyaHatasi(f"En çok {AZAMI_SATIR} satır okunur; dosyayı bölün.")
    if not satirlar:
        raise DosyaHatasi("Dosyada veri satırı yok.")
    n = len(basliklar)
    duz = []
    for i, r in enumerate(satirlar, start=1):
        r = (r + [""] * n)[:n] if len(r) <= n else r[:n]
        for j, h in enumerate(r):
            if len(h) > AZAMI_HUCRE:
                hatalar[(i, j)] = f"hücre {AZAMI_HUCRE} karakteri aşıyor"
                r[j] = h[:AZAMI_HUCRE]
            elif _formul_mu(h) and (i, j) not in hatalar:
                hatalar[(i, j)] = "hücre formül gibi başlıyor; formül kabul edilmez, değeri düz metin ya da sayı olarak yazın"
        duz.append(r)
    return {"basliklar": basliklar, "satirlar": duz, "bicim": bicim, "sha256": sha, "hucre_hatalari": hatalar, "dosya_adi": (dosya_adi or "")[:200] or None}


def _xlsx_oku(icerik: bytes, hatalar: dict) -> list[list[str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(icerik)) as z:
            if sum(i.file_size for i in z.infolist()) > AZAMI_ACIK_BAYT or len(z.infolist()) > 2000:
                raise DosyaHatasi("XLSX açılmış içeriği sınırı aşıyor.")
    except zipfile.BadZipFile:
        raise DosyaHatasi("XLSX dosyası okunamadı.") from None
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(icerik), read_only=True, data_only=False)
    except Exception:   # noqa: BLE001 — bozuk dosya
        raise DosyaHatasi("XLSX dosyası okunamadı.") from None
    ws = wb.worksheets[0]
    tablo: list[list[str]] = []
    for i, satir in enumerate(ws.iter_rows()):
        if i > AZAMI_SATIR + 1:
            raise DosyaHatasi(f"En çok {AZAMI_SATIR} satır okunur; dosyayı bölün.")
        r = []
        for j, c in enumerate(satir[:AZAMI_SUTUN + 1]):
            v = c.value
            if v is None:
                r.append("")
            elif getattr(c, "data_type", "") == "f" or (isinstance(v, str) and v.startswith("=")):
                hatalar[(i, j)] = "hücre formül içeriyor; formül kabul edilmez, değeri yazın"
                r.append("")
            elif isinstance(v, bool):
                r.append("1" if v else "0")
            elif isinstance(v, (int, float)):
                r.append("#SAYI#" + (str(int(v)) if float(v).is_integer() else repr(float(v))))   # kod sütununda sayı: baştaki sıfır kaybolmuş olabilir
            elif hasattr(v, "isoformat"):
                r.append(v.date().isoformat() if hasattr(v, "date") else v.isoformat())
            else:
                r.append(str(v).strip())
        tablo.append(r)
    wb.close()
    return tablo


def _norm(b: str) -> str:
    return re.sub(r"\s+", "_", (b or "").strip().lower())


def esleme_kur(basliklar: list[str], esleme: dict | None = None) -> dict:
    """Sütun eşleme: açık `esleme` {alan: dosya başlığı} önce; kalanlar bilinen başlık adlarından. Aynı sütun iki alana, aynı alan iki sütuna bağlanamaz."""
    nb = [_norm(b) for b in basliklar]
    sonuc: dict[str, int] = {}; hatalar: list[str] = []
    for alan, baslik in (esleme or {}).items():
        if alan not in ALANLAR:
            hatalar.append(f"bilinmeyen alan: {alan}")
            continue
        if _norm(baslik) not in nb:
            hatalar.append(f"«{baslik}» sütunu dosyada yok")
            continue
        if nb.count(_norm(baslik)) > 1:
            hatalar.append(f"«{baslik}» başlığı dosyada birden çok kez geçiyor")
            continue
        sonuc[alan] = nb.index(_norm(baslik))
    for alan in ALANLAR:
        if alan in sonuc:
            continue
        aday = [i for i, b in enumerate(nb) if b in ES_AD[alan] and i not in sonuc.values()]
        if len(aday) == 1:
            sonuc[alan] = aday[0]
        elif len(aday) > 1:
            hatalar.append(f"«{ALAN_AD[alan]}» için birden çok sütun bulundu; eşlemeyi seçin")
    if len(set(sonuc.values())) != len(sonuc):
        hatalar.append("aynı sütun birden çok alana eşlenmiş")
    eksik = [a for a in ZORUNLU if a not in sonuc]
    taninmayan = [basliklar[i] for i in range(len(basliklar)) if i not in sonuc.values()]
    return {"esleme": {a: basliklar[i] for a, i in sonuc.items()}, "indeks": sonuc, "eksik": eksik, "eksik_adlari": [ALAN_AD[a] for a in eksik],
            "taninmayan": taninmayan, "hatalar": hatalar, "tamam": not eksik and not hatalar}


def _gun(v: str) -> date | None:
    try:
        return date.fromisoformat((v or "").strip())
    except ValueError:
        return None


def satirlari_cozumle(okuma: dict, es: dict) -> list[dict]:
    """Ham tablo → satır sözlükleri {no, ham{alan: metin}, hatalar[], uyarilar[]}. Kod hücresi sayı biçimliyse hata (baştaki sıfır kaybı)."""
    out = []
    ind = es["indeks"]
    for no, r in enumerate(okuma["satirlar"], start=1):
        ham, hatalar = {}, []
        for alan, j in ind.items():
            v = r[j] if j < len(r) else ""
            if (no, j) in okuma["hucre_hatalari"]:
                hatalar.append(f"{ALAN_AD[alan]}: {okuma['hucre_hatalari'][(no, j)]}")
            if v.startswith("#SAYI#"):
                v = v[6:]
                if alan in KOD_ALANLARI:
                    hatalar.append(f"{ALAN_AD[alan]}: hücre sayı olarak biçimlenmiş; baştaki sıfırlar kaybolmuş olabilir, hücreyi metin yapın")
            ham[alan] = v
        out.append({"no": no, "ham": ham, "hatalar": hatalar, "uyarilar": []})
    return out


def _cakisir(b1: date, e1: date | None, b2: date, e2: date | None) -> bool:
    s1 = e1 or date.max; s2 = e2 or date.max
    return b1 < s2 and b2 < s1


def dogrula(satirlar: list[dict], baglam: dict) -> list[dict]:
    """Satır doğrulama (saf). baglam: portfoy{id, ad, tur, gecerli_bas, gecerli_bit}, kuruluslar[{id, ad, tur, epias_kodu}], santraller[{id, ad, uevcb,
    katilimci, mw}], santral_esleme{kod: plant_id}, yeni_kayit{kod,…}, uyelikler[{plant_id, gecerli_bas, gecerli_bit}] (bu portföyde etkin olanlar).
    Her satıra: durum (gecerli|hatali), islem (uyelik | yeni_santral_ve_uyelik), plant_id, kurulus_id, eslesme (acik|kimlik|uevcb|yeni|yok), degerler."""
    pf = baglam["portfoy"]; tur = pf["tur"]
    kur_kod = {}
    for k in baglam.get("kuruluslar", []):
        if k.get("epias_kodu"):
            kur_kod.setdefault(str(k["epias_kodu"]), []).append(k)
        kur_kod.setdefault(str(k["id"]), []).append(k)
    santral_id = {str(p["id"]): p for p in baglam.get("santraller", [])}
    uevcb_ind: dict[str, list[dict]] = {}
    for p in baglam.get("santraller", []):
        if p.get("uevcb"):
            uevcb_ind.setdefault(str(p["uevcb"]), []).append(p)
    esleme = {str(k): str(v) for k, v in (baglam.get("santral_esleme") or {}).items()}
    yeni = {str(x) for x in (baglam.get("yeni_kayit") or [])}
    gorulen: list[tuple[str, date, date | None, int]] = []
    for s in satirlar:
        h = s["ham"]; hatalar = s["hatalar"]; uyarilar = s["uyarilar"]
        s.update({"plant_id": None, "kurulus_id": None, "eslesme": "yok", "islem": None, "degerler": {}})
        for alan in ZORUNLU:
            if not (h.get(alan) or "").strip():
                hatalar.append(f"{ALAN_AD[alan]} boş")
        # portföy: satır seçili portföye ait olmalı
        if h.get("portfoy") and h["portfoy"] != pf["ad"]:
            hatalar.append(f"satır başka portföye ait («{h['portfoy']}»); bu yükleme «{pf['ad']}» içindir")
        # kuruluş: yalnız kod ya da kimlikle; adla eşleme yok
        if h.get("kurulus"):
            adaylar = kur_kod.get(h["kurulus"], [])
            if len(adaylar) == 1:
                s["kurulus_id"] = str(adaylar[0]["id"])
                if tur == "dsg" and adaylar[0].get("tur") == "toplayici":
                    hatalar.append("toplayıcı kuruluş DSG üyesi ya da tarafı olamaz")
            elif len(adaylar) > 1:
                hatalar.append(f"«{h['kurulus']}» kodu birden çok kuruluş kaydında var; kayıtları düzeltin")
            else:
                hatalar.append(f"kuruluş kimliği bilinmiyor: «{h['kurulus']}» (ad ile eşleme yapılmaz; önce kuruluşu kodu ile tanımlayın)")
        # tarihler
        b = _gun(h.get("baslangic", "")); e = _gun(h.get("bitis_haric", ""))
        if h.get("baslangic") and b is None:
            hatalar.append("başlangıç YYYY-AA-GG biçiminde değil")
        if h.get("bitis_haric") and e is None:
            hatalar.append("bitiş YYYY-AA-GG biçiminde değil")
        if b and e and e <= b:
            hatalar.append("bitiş, başlangıçtan sonra olmalı (bitiş günü dâhil değildir)")
        if tur in UZLASTIRMA_TURLERI and ((b and b.day != 1) or (e and e.day != 1)):
            hatalar.append("DSG ve toplayıcı üyeliği ayın 1'inde başlar ve biter")
        # güç: sayı; eksi değer sayı olarak okunur ve reddedilir (metne çevrilmez)
        mw = sayi_coz(h.get("ac_mw", ""))
        if h.get("ac_mw") and mw is None:
            hatalar.append("kurulu güç sayı değil (ör. 1.00 ya da 1,00); binlik ayırıcı kullanmayın")
        elif mw is not None and mw <= 0:
            hatalar.append(f"kurulu güç sıfırdan büyük olmalı (okunan değer {mw})")
        # santral: açık eşleme → PVQuant kimliği → birebir UEVÇB kodu → açıkça istenen yeni kayıt
        kod = h.get("santral", "")
        pl = None
        if kod in esleme:
            pl = santral_id.get(esleme[kod])
            if pl is None:
                hatalar.append("eşlenen santral kaydı kuruluşunuzda yok")
            else:
                s["eslesme"] = "acik"
        elif _uuid_mu(kod) and kod.lower() in santral_id:
            pl = santral_id[kod.lower()]; s["eslesme"] = "kimlik"
        elif h.get("uevcb") and len(uevcb_ind.get(h["uevcb"], [])) == 1:
            pl = uevcb_ind[h["uevcb"]][0]; s["eslesme"] = "uevcb"
        elif h.get("uevcb") and len(uevcb_ind.get(h["uevcb"], [])) > 1:
            hatalar.append(f"«{h['uevcb']}» UEVÇB kodu birden çok santral kaydında var; hangi kayda bağlanacağını eşlemede seçin")
        elif kod and kod in yeni:
            la, lo = sayi_coz(h.get("enlem", "")), sayi_coz(h.get("boylam", ""))
            if la is None or lo is None or not (-90 <= la <= 90) or not (-180 <= lo <= 180):
                hatalar.append("yeni santral kaydı için enlem ve boylam gerekli")
            elif not (h.get("santral_adi") or "").strip():
                hatalar.append("yeni santral kaydı için santral adı gerekli")
            elif (sayi_coz(h.get("dc_kwp", "")) or Decimal(0)) <= 0:
                hatalar.append("yeni santral kaydı için kurulu güç (kWp, DC) gerekli; AC değerinden türetilmez")
            else:
                s["eslesme"] = "yeni"
        elif kod:
            hatalar.append(f"«{kod}» için santral kaydı bulunamadı; mevcut bir kayda eşleyin ya da yeni kayıt açmayı açıkça seçin (ad ile birleştirme yapılmaz)")
        if pl is not None:
            s["plant_id"] = str(pl["id"])
            if pl.get("uevcb") and h.get("uevcb") and str(pl["uevcb"]) != h["uevcb"]:
                hatalar.append(f"UEVÇB kodu santral kaydındakinden farklı (kayıt «{pl['uevcb']}», dosya «{h['uevcb']}»)")
            if pl.get("katilimci") and h.get("katilimci") and str(pl["katilimci"]) != h["katilimci"]:
                hatalar.append(f"katılımcı kodu santral kaydındakinden farklı (kayıt «{pl['katilimci']}», dosya «{h['katilimci']}»)")
            elif not pl.get("katilimci") and h.get("katilimci"):
                uyarilar.append("santral kaydında katılımcı kodu yok; katılımcı tutarlılığı denetlenemez")
            if mw is not None and mw > 0 and pl.get("mw") and abs(float(mw) - float(pl["mw"])) > 0.01 * max(float(pl["mw"]), 1e-9):
                uyarilar.append(f"kurulu güç santral kaydından farklı (kayıt {float(pl['mw']):g} MW, dosya {mw} MW); kayıt değiştirilmez")
            for u in baglam.get("uyelikler", []):
                if str(u["plant_id"]) == str(pl["id"]) and b and _cakisir(b, e, u["gecerli_bas"], u.get("gecerli_bit")):
                    hatalar.append("santralin bu portföyde çakışan bir üyeliği zaten var")
                    break
        # dosya içi tekrar: aynı santral (kayıt ya da kod) + çakışan dönem
        anahtar = s["plant_id"] or (f"kod:{kod}" if kod else None)
        if anahtar and b:
            for a2, b2, e2, no2 in gorulen:
                if a2 == anahtar and _cakisir(b, e, b2, e2):
                    hatalar.append(f"aynı santral ve dönem dosyada tekrar ediyor (satır {no2})")
                    break
            gorulen.append((anahtar, b, e, s["no"]))
        s["degerler"] = {"baslangic": b.isoformat() if b else None, "bitis_haric": e.isoformat() if e else None, "ac_mw": (str(mw) if mw is not None else None),
                         "uevcb": h.get("uevcb") or None, "katilimci": h.get("katilimci") or None, "kurulus": h.get("kurulus") or None, "santral": kod or None,
                         "enlem": h.get("enlem") or None, "boylam": h.get("boylam") or None, "santral_adi": (h.get("santral_adi") or "").strip() or None,
                         "dc_kwp": h.get("dc_kwp") or None}
    if tur == "dsg":
        _dsg_sirket_bazi(satirlar, baglam)
    for s in satirlar:
        s["durum"] = "hatali" if s["hatalar"] else "gecerli"
        s["islem"] = None if s["hatalar"] else ("yeni_santral_ve_uyelik" if s["eslesme"] == "yeni" else "uyelik")
    return satirlar


def _dsg_sirket_bazi(satirlar: list[dict], baglam: dict) -> None:
    """DSG üyeliği şirket (piyasa katılımcısı) bazındadır: katılımcının kuruluştaki bütün santralleri aynı dönemle dosyada ya da zaten üye olmalı."""
    uye = {str(u["plant_id"]) for u in baglam.get("uyelikler", [])}
    kat: dict[str, set[str]] = {}
    for p in baglam.get("santraller", []):
        if p.get("katilimci"):
            kat.setdefault(str(p["katilimci"]), set()).add(str(p["id"]))
    dosyada: dict[str, set[str]] = {}
    for s in satirlar:
        k = s["ham"].get("katilimci")
        if k and s.get("plant_id"):
            dosyada.setdefault(k, set()).add(s["plant_id"])
    for s in satirlar:
        k = s["ham"].get("katilimci")
        if not k or k not in kat:
            continue
        eksik = kat[k] - dosyada.get(k, set()) - uye
        if eksik:
            s["hatalar"].append(f"DSG üyeliği şirket bazındadır: «{k}» katılımcısının {len(kat[k])} santralinden {len(eksik)} tanesi dosyada ya da portföyde yok")


def _uuid_mu(v: str) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


def ozet(satirlar: list[dict]) -> dict:
    g = [s for s in satirlar if s["durum"] == "gecerli"]
    return {"satir": len(satirlar), "gecerli": len(g), "hatali": len(satirlar) - len(g), "hata_satirlari": [s["no"] for s in satirlar if s["durum"] == "hatali"],
            "yeni_santral": sum(1 for s in g if s["islem"] == "yeni_santral_ve_uyelik"), "uyari": sum(len(s["uyarilar"]) for s in satirlar),
            "yazilabilir": bool(satirlar) and len(g) == len(satirlar)}


def _guvenli_hucre(v) -> str:
    """Dışa aktarımda formül enjeksiyonuna karşı: `=`, `@` ve sayı olmayan `+`/`-` ile başlayan metnin başına tek tırnak. Eksi SAYI olduğu gibi kalır."""
    t = "" if v is None else str(v)
    return "'" + t if _formul_mu(t) else t


def duzeltme_csv(okuma: dict, satirlar: list[dict]) -> str:
    """Düzeltme dosyası: özgün sütunlar + `satir_no`, `durum`, `hata`, `uyari`. Kullanıcı hatalı satırları düzeltip aynı şablonla yeniden yükler
    (ek sütunlar yüklemede yok sayılır)."""
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(list(okuma["basliklar"]) + ["satir_no", "durum", "hata", "uyari"])
    by = {s["no"]: s for s in satirlar}
    for no, r in enumerate(okuma["satirlar"], start=1):
        s = by.get(no, {"durum": "", "hatalar": [], "uyarilar": []})
        w.writerow([_guvenli_hucre(h[6:] if h.startswith("#SAYI#") else h) for h in r] + [no, s["durum"], " | ".join(s["hatalar"]), " | ".join(s["uyarilar"])])
    return f.getvalue()


def kapsam_ozeti(dosya_sha256: str, portfoy_id: str, esleme: dict, santral_esleme: dict | None, yeni_kayit, veri_surumu: str) -> str:
    """Onayda yeniden hesaplanır: dosya, portföy, sütun/santral eşleme, yeni kayıt seçimi ya da veri sürümü değiştiyse eski önizleme geçersizdir."""
    g = json.dumps({"d": dosya_sha256, "p": str(portfoy_id), "e": dict(sorted((esleme or {}).items())), "s": dict(sorted((santral_esleme or {}).items())),
                    "y": sorted(str(x) for x in (yeni_kayit or [])), "v": veri_surumu}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(g.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------------ geçerlilik tarihi önerileri (bilgi; hüküm değildir)
def _ay_sonu(g: date) -> date:
    return (g.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _sonraki_ay_basi(g: date, n: int = 1) -> date:
    y, m = g.year, g.month + n
    while m > 12:
        y += 1; m -= 12
    return date(y, m, 1)


def gecerlilik_onerisi(tesis: str, basvuru: date) -> dict:
    """Başvuru gününe göre üyeliğin geçerli olacağı ay başı (BİLGİ; kurum sistemi belirler).
    tesis = lisansli: son gün ayın son gününden iki gün öncesi (DUY m.32/C(1)); sonrası izleyen ikinci dönem ve «tahmini».
    tesis = lisanssiz: ilk 20 gündeki başvuru izleyen, sonrası ikinci dönem (DUY m.32/C(2)).
    tesis = dsg: ay içi son gün kaynaklarda yazmıyor → hüküm verilmez; ayın son günündeki başvuruda EPYS'teki son saat kontrol edilir."""
    if tesis == "lisansli":
        son = _ay_sonu(basvuru) - timedelta(days=2)
        if basvuru <= son:
            return {"gecerli_bas": _sonraki_ay_basi(basvuru).isoformat(), "kesinlik": "kural", "son_gun": son.isoformat(), "not": "Son başvuru günü, ayın son gününden iki gün öncesidir."}
        return {"gecerli_bas": _sonraki_ay_basi(basvuru, 2).isoformat(), "kesinlik": "tahmini", "son_gun": son.isoformat(),
                "not": "Başvuru son günden sonra; tarih tahminidir, kurum sistemindeki sonucu kontrol edin."}
    if tesis == "lisanssiz":
        if basvuru.day <= 20:
            return {"gecerli_bas": _sonraki_ay_basi(basvuru).isoformat(), "kesinlik": "kural", "son_gun": basvuru.replace(day=20).isoformat(), "not": "İlk 20 gündeki başvuru izleyen dönemde geçerlidir."}
        return {"gecerli_bas": _sonraki_ay_basi(basvuru, 2).isoformat(), "kesinlik": "kural", "son_gun": basvuru.replace(day=20).isoformat(), "not": "20'sinden sonraki başvuru ikinci dönemde geçerlidir."}
    if tesis == "dsg":
        son_gun = basvuru == _ay_sonu(basvuru)
        return {"gecerli_bas": _sonraki_ay_basi(basvuru).isoformat(), "kesinlik": "belirsiz" if son_gun else "kural", "son_gun": None,
                "not": ("Ayın son günündeki başvuru için PVQuant kabul ya da ret hükmü vermez; EPYS'teki son saati kontrol edin." if son_gun
                        else "DSG katılımı izleyen fatura döneminde işler; ay içi son gün kaynaklarda yazmıyor.")}
    raise ValueError("tesis: lisansli | lisanssiz | dsg")


TOPLULUK_SINIR = {"lisansli": {"azami_birim": 30, "asgari_mw": 10.0, "azami_mw": 500.0, "tek_tesis_mw": 100.0},
                  "lisanssiz": {"azami_birim": 100, "asgari_mw": 10.0, "azami_mw": 200.0, "tek_tesis_mw": None}}


def topluluk_denetimi(tur: str, birim_mw: list[float]) -> list[str]:
    """DGP topluluğu sınırları (TEİAŞ kriterleri, 20.11.2025). Sınır değerleri geçer; dışı ve tek birimli topluluk UYARIDIR (engel değil)."""
    s = TOPLULUK_SINIR[tur]; uy = []
    n = len(birim_mw); top = round(sum(birim_mw), 6)
    if n > s["azami_birim"]:
        uy.append(f"{n} birim, en çok {s['azami_birim']} birim sınırını aşıyor")
    if n == 1:
        uy.append("tek birimli topluluk; topluluk oluşturma koşulunu kurumdan doğrulayın")
    if top < s["asgari_mw"]:
        uy.append(f"toplam {top:g} MW, en az {s['asgari_mw']:g} MW sınırının altında")
    if top > s["azami_mw"]:
        uy.append(f"toplam {top:g} MW, en çok {s['azami_mw']:g} MW sınırını aşıyor")
    if s["tek_tesis_mw"] is not None and any(m > s["tek_tesis_mw"] for m in birim_mw):
        uy.append(f"tesis başına en çok {s['tek_tesis_mw']:g} MW sınırı aşılıyor")
    return uy
