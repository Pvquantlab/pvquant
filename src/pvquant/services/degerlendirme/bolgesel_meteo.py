"""T5-E — Bölgesel meteoroloji: tekrarlanabilir, çevrimdışı KAYNAK PLANI kıyası (deney yolu; kayıt yazmaz, kaynak terfisi yoktur).

Kurulu parçaları yeniden kullanır, yenisini icat etmez:
  • plan kıyası      : `deney_service.karsilastir` (aynı ölçüm penceresi, eğitim %60 → kaynak-seçim doğrulaması %20 → dokunulmamış son %20;
                        ortak saatler; gerçek uydurma + gerçek fizik zinciri; `mod_b_kapisi`)
  • kanıt satırı     : `kanit_service.satirlar_hazirla` (yazmadan) → `kanit_service.oneri_hesapla` (`ESIK` AYNEN; santral başına en yeni deney;
                        holdout kabul kapısı)
  • plan/kaynak kaydı: `io.meteo_motoru` (KAYIT, OTOMATIK_SIRA, Plan)

Bu modülün EKLEDİĞİ (tabanda yoktu):
  1. `bolgesel_tur` — bir kuruluşun santralleri için tek çağrıda plan kıyası → bölge × bileşen sonucu (el ile tur yerine tekrar koşulabilir).
  2. `birini_disarida_tut` — bir santral TAMAMEN dışarıda bırakılıp öneri kalanlardan çıkarılır, dışarıdaki santralin dokunulmamış son
     diliminde ölçülür (yeni santrale genelleme). Kat sayısı yetmiyorsa «ölçülemedi» (başarı sayılmaz).
  3. `plan_durumu` — bileşen bazında istenen/kullanılan kaynak, kapsama, denenen zincir, kaynak gecikmesi, varsayılana dönüş nedeni.
  4. Mevsim ve gün-içi saat kırılımı (ortak doğrulama saatlerinde) ve bölgesel ÇELİŞKİ görünürlüğü.
  5. Kuruluş sınırı: başka kuruluşun santrali verilirse REDDEDİLİR (kiracılar arası birleştirme kapalı kalır; `KIRACILAR_ARASI` değişmez).

Sonuç dili: «gözlem» ya da «kanıt yetersiz». Bu bir TARİHSEL KAYNAK değerlendirmesidir; işletme anındaki hava tahmini (NWP yayını) başarısı
DEĞİLDİR — her çıktıda `kanit_turu` ve `uyari` alanı bunu söyler. Otomatik varsayılan zincir hiçbir durumda değişmez."""
from __future__ import annotations

import hashlib
import statistics

import pandas as pd

from pvquant.io import meteo_motoru as mm
from pvquant.services import deney_service as ds
from pvquant.services import kanit_service as ks
from pvquant.services.degerlendirme import DENEY_SURUMU

KANIT_TURU = "tarihsel_kaynak_degerlendirmesi"
UYARI = ("Tarihsel kaynak değerlendirmesidir: geçmiş dönemin meteoroloji kaynağı kıyaslanır. İşletme anındaki hava tahmini (NWP yayını) "
         "başarısını göstermez ve otomatik kaynak zincirini değiştirmez.")
VARSAYILAN_PLANLAR = ({}, {"ghi": "nasa_power"}, {"temp": "era5"}, {"temp": "nasa_power"})   # ≤ deney_service.AZAMI_PLAN; ilk = otomatik
SAAT_KOVALARI = (("sabah", 0, 10), ("ogle", 10, 14), ("ikindi", 14, 24))                      # santralin YEREL saati, [bas, bit)


def _santral_h(plant_id) -> str:
    return hashlib.md5(str(plant_id).encode()).hexdigest()   # noqa: S324 — kanit_service ile aynı kimliksiz anahtar (md5(plant_id::text))


def _esad(k):
    return ks.KAYNAK_ESADI.get(k, k)


def plan_durumu(kayit: dict) -> dict:
    """SAF: `deney_service.karsilastir` plan kaydından bileşen bazında durum. Eksik bileşen, gecikme ve varsayılana dönüş NEDENİ görünür.
    `varsayilana_donus`: otomatik bileşende zincirin İLK kaynağı kullanılamadı ve sıradaki kullanıldıysa True (neden = denenen zincir)."""
    plan = kayit.get("plan") or {}
    kaynaklar = kayit.get("kaynaklar") or {}
    kapsama = kayit.get("kapsama") or {}
    bil = ((kayit.get("meteo") or {}).get("kunye") or {}).get("bilesenler") or {}
    out = {"uygulandi": bool(kayit.get("uygulandi")), "neden": kayit.get("neden"), "bilesenler": {}}
    for b in mm.BILESENLER:
        istenen = plan.get(b, mm.OTOMATIK)
        kul = kaynaklar.get(b)
        kul_n = _esad(kul) if kul else None
        kayitli = mm.KAYIT.get(kul_n) if kul_n else None
        kap = kapsama.get(b)
        d = {"istenen": istenen, "kullanilan": kul, "kapsama": kap, "denenen": list((bil.get(b) or {}).get("denenen") or []),
             "gecikme_gun": (kayitli.gecikme_gun if kayitli else None), "kaynak_kapsami": (kayitli.kapsama if kayitli else None),
             "eksik": bool(kayit.get("uygulandi")) and (kap is None or float(kap) < ks.ESIK["asgari_kapsama"]),
             "varsayilana_donus": False, "donus_nedeni": None,
             "isletme_aninda": ("işletme anındaki tahminde kullanılan kaynak (servis meteosu)" if kul_n == "nwp_arsiv"
                                else "tarihsel kaynak; işletme anındaki tahminde kullanılmaz" if kul_n else None)}
        if not kayit.get("uygulandi"):
            d["donus_nedeni"] = f"plan uygulanamadı: {kayit.get('neden')}" if istenen != mm.OTOMATIK else None
        elif istenen == mm.OTOMATIK and kul_n and kul_n != mm.OTOMATIK_SIRA[b][0]:
            d["varsayilana_donus"] = True
            d["donus_nedeni"] = (f"otomatik zincirin ilk kaynağı ({mm.OTOMATIK_SIRA[b][0]}) bu dönemi kapsamadı; kullanılan: {kul}"
                                 + (f" (denenen: {', '.join(map(str, d['denenen']))})" if d["denenen"] else ""))
        elif istenen != mm.OTOMATIK and kul_n and kul_n != _esad(istenen):
            d["varsayilana_donus"] = True
            d["donus_nedeni"] = f"istenen kaynak {istenen} yerine {kul} kullanıldı"
        if d["eksik"]:
            d["eksik_nedeni"] = "kapsama bilinmiyor" if kap is None else f"kapsama {float(kap):.2f} < {ks.ESIK['asgari_kapsama']}"
        out["bilesenler"][b] = d
    return out


def _kirilim(tahminler: dict[int, pd.Series], pw: pd.Series, k1, k2, tz: str) -> dict:
    """Ortak doğrulama saatlerinde plan başına gün-içi saat kovası ve ay kırılımı (deney_service._metrikler ile; aynı eşik)."""
    if not tahminler:
        return {}
    ortak = None
    for p in tahminler.values():
        ix = p.dropna().index
        ortak = ix if ortak is None else ortak.intersection(ix)
    g = pw[(pw.index >= k1) & (pw.index < k2)]
    g = g[g.index.isin(ortak)]
    g = g[g > ds.ESIK_KW]
    yerel = g.index.tz_convert(tz)
    out: dict = {}
    for i, p in tahminler.items():
        saat = {ad: ds._metrikler(p, g[(yerel.hour >= a) & (yerel.hour < b)]) for ad, a, b in SAAT_KOVALARI}
        ay = {str(k): ds._metrikler(p, g[yerel.strftime("%Y-%m") == k]) for k in sorted(set(yerel.strftime("%Y-%m")))}
        out[i] = {"saat_kovasi": saat, "ay": ay}
    return out


def santral_kiyasi(tenant_id, plant: dict, scada, meteo_getir, planlar=None, *, deney_id: str | None = None, olusturma: str | None = None,
                   uydur=None) -> dict:
    """Bir santral için plan kıyası (çevrimdışı; `scada` ve `meteo_getir` çağırandan). Gerçek uydurma ve fizik zinciri çalışır.
    Döner: {rapor, plan_durumu[], kirilim{i: …}, satirlar[] (kanıt satırı biçimi; YAZILMAZ)}."""
    if str(plant.get("tenant_id")) != str(tenant_id):
        raise ValueError("santral bu kuruluşa ait değil — kiracılar arası veri birleştirme kapalıdır")
    planlar = list(planlar if planlar is not None else VARSAYILAN_PLANLAR)
    sayac = {"i": -1}
    tahminler: dict[int, pd.Series] = {}
    asil_uydur = uydur or ds._varsayilan_uydur

    def _getir(p, idx, **kw):
        sayac["i"] += 1
        return meteo_getir(p, idx, **kw)

    def _uydur(scada_e, md, spec, scada_tum):
        cr, pred = asil_uydur(scada_e, md, spec, scada_tum)
        tahminler[sayac["i"]] = pd.to_numeric(pd.Series(pred), errors="coerce")
        return cr, pred

    rapor = ds.karsilastir(tenant_id, plant, planlar, scada=scada, pb={"sinif": "t5-cevrimdisi"}, meteo_getir=_getir, uydur=_uydur)
    rapor["sure_sn"] = None                                      # belirleyici çıktı: süre ölçümü raporda tutulmaz
    for p in rapor.get("planlar", []):
        p["sure_sn"] = None
    did = deney_id or ("t5-" + hashlib.sha256(f"{plant['id']}|{(rapor.get('dilimler') or {}).get('dogrulama')}".encode()).hexdigest()[:12])
    satirlar = ks.satirlar_hazirla(tenant_id, plant, rapor, deney_id=did, onay_veren="t5-deney (kayıt yok)", anonim_paylasim=False,
                                   yazilim_surumu=DENEY_SURUMU)
    for r in satirlar:
        r["id"] = hashlib.sha256(f"{did}|{r['rapor_sha256']}".encode()).hexdigest()[:32]   # uuid4 yerine belirleyici kimlik
        r["santral_h"] = _santral_h(plant["id"])
        r["created_at"] = olusturma or (rapor.get("dilimler") or {}).get("holdout", {}).get("bit")
    kirilim = {}
    if rapor.get("dilimler") and tahminler:
        pw = scada.power_kw.dropna().sort_index()
        k1, k2 = ds._dilimler(pw)
        kirilim = _kirilim(tahminler, pw, k1, k2, plant.get("tz") or "UTC")
    return {"santral": str(plant["id"]), "santral_h": _santral_h(plant["id"]), "bolge": ks.bolge_bul(plant.get("lat"), plant.get("lon")),
            "deney_id": did, "rapor": rapor, "plan_durumu": [plan_durumu(p) for p in rapor.get("planlar", [])], "kirilim": kirilim,
            "satirlar": satirlar}


def _en_yeni(satirlar: list[dict], santral_h: str) -> list[dict]:
    rows = [r for r in satirlar if r["santral_h"] == santral_h]
    if not rows:
        return []
    son = max(rows, key=lambda r: str(r.get("created_at")))["deney_id"]
    return [r for r in rows if r["deney_id"] == son]


def _cift(rows: list[dict], bilesen: str, aday: str, dilim: str) -> float | None:
    """Bir santralin en yeni deneyinde (otomatik − aday) WMAPE farkı, puan; biri eksikse None (eksikten fark üretilmez)."""
    oto = next((r for r in rows if (r["plan"] or {}).get(bilesen) == "otomatik" and (r.get(dilim) or {}).get("wmape_pct") is not None), None)
    ad = next((r for r in rows if (r["plan"] or {}).get(bilesen) == aday and (r.get(dilim) or {}).get("wmape_pct") is not None), None)
    if oto is None or ad is None:
        return None
    if min((oto[dilim].get("n") or 0), (ad[dilim].get("n") or 0)) < ks.ESIK["asgari_n_dogrulama"]:
        return None
    return float(oto[dilim]["wmape_pct"]) - float(ad[dilim]["wmape_pct"])


def birini_disarida_tut(satirlar: list[dict], bilesen: str, esik: dict | None = None) -> dict:
    """SAF: her santral sırayla TAMAMEN dışarıda bırakılır; öneri kalan santrallerden `oneri_hesapla` ile (aynı eşikler) çıkarılır ve
    dışarıdaki santralin dokunulmamış son diliminde (holdout) ölçülür. Öneri çıkmayan ya da ölçülemeyen kat BAŞARI sayılmaz.
    `genelleme`: 'korundu' | 'korunmadi' | 'olculemedi' — korunma ölçütü mevcut holdout kabul eşikleridir (yeni eşik yok)."""
    e = {**ks.ESIK, **(esik or {})}
    santraller = sorted({r["santral_h"] for r in satirlar})
    katlar = []
    for s in santraller:
        kalan = [r for r in satirlar if r["santral_h"] != s]
        o = ks.oneri_hesapla(kalan, bilesen, esik)
        kat = {"disarida": s[:8], "kalan_santral": o["n_santral"], "oneri": (o.get("aday") if o["durum"] == "oneri" else None),
               "dogrulama_fark_pt": None, "holdout_fark_pt": None, "durum": "oneri_yok"}
        if kat["oneri"]:
            rows = _en_yeni(satirlar, s)
            d, h = _cift(rows, bilesen, kat["oneri"], "dogrulama"), _cift(rows, bilesen, kat["oneri"], "holdout")
            kat.update(dogrulama_fark_pt=(round(d, 2) if d is not None else None), holdout_fark_pt=(round(h, 2) if h is not None else None),
                       durum=("olculdu" if h is not None else "disaridaki_santralde_olcum_yok"))
        katlar.append(kat)
    olculen = [k["holdout_fark_pt"] for k in katlar if k["holdout_fark_pt"] is not None]
    oz = {"bilesen": bilesen, "n_santral": len(santraller), "n_kat": len(katlar), "n_onerili_kat": sum(1 for k in katlar if k["oneri"]),
          "n_olculen": len(olculen), "n_korunan": sum(1 for f in olculen if f >= e["holdout_asgari_fark_pt"]),
          "medyan_holdout_fark_pt": (round(statistics.median(olculen), 2) if olculen else None), "katlar": katlar,
          "asgari_santral": e["asgari_santral"] + 1, "genelleme": "olculemedi", "neden": None}
    if len(santraller) < e["asgari_santral"] + 1:
        oz["neden"] = (f"{len(santraller)} santral var; bir santral dışarıda bırakılınca kalanlar asgari {e['asgari_santral']} santral eşiğini "
                       f"karşılamıyor (en az {e['asgari_santral'] + 1} santral gerekir)")
    elif not olculen:
        oz["neden"] = "hiçbir katta kalan santrallerden öneri çıkmadı ya da dışarıdaki santralde son dilim ölçümü yok"
    else:
        tutar = oz["n_korunan"] / len(olculen)
        ok = (statistics.median(olculen) >= e["holdout_asgari_fark_pt"] and tutar >= e["holdout_asgari_tutarlilik"]
              and len(olculen) >= e["asgari_santral"])
        oz["genelleme"] = "korundu" if ok else "korunmadi"
        oz["tutarlilik"] = round(tutar, 2)
        oz["neden"] = (None if ok else ("ölçülen kat sayısı asgari santral eşiğinin altında" if len(olculen) < e["asgari_santral"]
                                        else "dışarıda bırakılan santrallerde son dilimde iyileşme korunmadı"))
    return oz


def _celiski(satirlar: list[dict], bilesen: str) -> dict:
    """Bölgesel çelişki: aynı aday kaynak bir santralde en az eşik kadar İYİ, başka santralde en az eşik kadar KÖTÜ ise görünür kılınır."""
    out = {}
    adaylar = sorted({(r["plan"] or {}).get(bilesen) for r in satirlar} - {None, "otomatik"})
    for a in adaylar:
        farklar = {}
        for s in sorted({r["santral_h"] for r in satirlar}):
            f = _cift(_en_yeni(satirlar, s), bilesen, a, "dogrulama")
            if f is not None:
                farklar[s[:8]] = round(f, 2)
        iyi = [s for s, f in farklar.items() if f >= ks.ESIK["asgari_fark_pt"]]
        kotu = [s for s, f in farklar.items() if f <= -ks.ESIK["asgari_fark_pt"]]
        out[a] = {"santral_farklari_pt": farklar, "iyi": iyi, "kotu": kotu, "celiskili": bool(iyi and kotu)}
    return out


def bolge_sonucu(satirlar: list[dict], bilesen: str, esik: dict | None = None) -> dict:
    """SAF: bir bölgenin kanıt satırlarından sonuç. `durum`:
      'kanit_yetersiz'               — `oneri_hesapla` eşikleri sağlanmadı (varsayılan zincir)
      'celiskili'                    — aday bazı santrallerde belirgin iyi, bazılarında belirgin kötü
      'gozlem_genelleme_olculemedi'  — eşikler sağlandı ama yeni santrale genelleme ölçülemedi (santral sayısı yetmiyor)
      'gozlem_genelleme_korunmadi'   — eşikler sağlandı, dışarıda bırakılan santrallerde korunmadı → üstünlük yok
      'gozlem_genelleme_korundu'     — eşikler + holdout + birini-dışarıda-tut birlikte sağlandı (yine de gözlem; terfi yok)"""
    o = ks.oneri_hesapla(satirlar, bilesen, esik)
    lopo = birini_disarida_tut(satirlar, bilesen, esik)
    cel = _celiski(satirlar, bilesen)
    mevsimler = sorted({r.get("mevsim") for r in satirlar if r.get("mevsim")})
    durum = "kanit_yetersiz"
    if o["durum"] == "oneri":
        durum = {"korundu": "gozlem_genelleme_korundu", "korunmadi": "gozlem_genelleme_korunmadi"}.get(lopo["genelleme"], "gozlem_genelleme_olculemedi")
    elif any(v["celiskili"] for v in cel.values()):
        durum = "celiskili"
    return {"bilesen": bilesen, "durum": durum, "aday": o.get("aday") if o["durum"] == "oneri" else None,
            "ustunluk_iddiasi": False, "otomatik_zincir_degisir": False, "kanit_turu": KANIT_TURU, "uyari": UYARI,
            "oneri": o, "birini_disarida_tut": lopo, "celiski": cel, "mevsimler": mevsimler,
            "mevsim_notu": ("tek mevsimde ölçüldü; diğer mevsimlere genellenemez" if len(mevsimler) == 1 else None)}


def bolgesel_tur(tenant_id, girdiler: list[dict], planlar=None, bilesenler=mm.BILESENLER, *, esik: dict | None = None, kunye: dict | None = None) -> dict:
    """Bir KURULUŞUN santralleri için tekrarlanabilir bölgesel tur. `girdiler`: [{"plant", "scada", "meteo_getir", "deney_id"?, "olusturma"?}].
    Aynı santral birden çok kez verilebilir (tekrar deney): öneride santral başına EN YENİ deney sayılır (güven şişmez).
    Başka kuruluşun santrali → ValueError (birleştirme yok). Hiçbir tabloya yazılmaz."""
    for g in girdiler:
        if str(g["plant"].get("tenant_id")) != str(tenant_id):
            raise ValueError("santral bu kuruluşa ait değil — kiracılar arası veri birleştirme kapalıdır")
    kiyaslar = [santral_kiyasi(tenant_id, g["plant"], g["scada"], g["meteo_getir"], planlar, deney_id=g.get("deney_id"), olusturma=g.get("olusturma"))
                for g in girdiler]
    satirlar = [r for k in kiyaslar for r in k["satirlar"]]
    bolgeler: dict = {}
    for b in sorted({k["bolge"] or "bolge_disi" for k in kiyaslar}):
        rows = [r for r in satirlar if (r.get("bolge") or "bolge_disi") == b]
        if b == "bolge_disi":
            bolgeler[b] = {"santral": len({k["santral_h"] for k in kiyaslar if k["bolge"] is None}), "not": "konum bölge kutularının dışında; öneri üretilmez",
                           "bilesenler": {x: {"bilesen": x, "durum": "kanit_yetersiz", "aday": None, "ustunluk_iddiasi": False,
                                              "otomatik_zincir_degisir": False, "kanit_turu": KANIT_TURU, "uyari": UYARI} for x in bilesenler}}
            continue
        bolgeler[b] = {"santral": len({r["santral_h"] for r in rows}), "deney": len({r["deney_id"] for r in rows}),
                       "bilesenler": {x: bolge_sonucu(rows, x, esik) for x in bilesenler}}
    return {"kunye": kunye, "kanit_turu": KANIT_TURU, "uyari": UYARI, "esik": {**ks.ESIK, **(esik or {})}, "esik_kaynagi": "kanit_service.ESIK (değişmedi)",
            "kiracilar_arasi": bool(ks.KIRACILAR_ARASI), "yazma": "yok — kanıt tablosuna kayıt, kaynak terfisi ve otomatik zincir değişikliği yapılmaz",
            "planlar": [ds.cs.meteo_plani(p or {}).sozluk() for p in (planlar if planlar is not None else VARSAYILAN_PLANLAR)],
            "santraller": [{k2: k[k2] for k2 in ("santral", "santral_h", "bolge", "deney_id", "plan_durumu", "kirilim")}
                           | {"dilimler": k["rapor"].get("dilimler"), "hata": k["rapor"].get("hata"), "ortak_saat": k["rapor"].get("ortak_saat"),
                              "planlar": [{a: p.get(a) for a in ("plan", "uygulandi", "neden", "kaynaklar", "kapsama", "eta_bos", "bg", "egitim_saat",
                                                                  "sapma_pct", "kabul", "dogrulama", "holdout", "kendi_holdout")} for p in k["rapor"].get("planlar", [])]}
                           for k in kiyaslar],
            "bolgeler": bolgeler, "satir_sayisi": len(satirlar)}
