"""10.12.2026 M5 — Literatür danışma katmanı (Türkiye Meteoroloji Atlası v1.0.1).

SALT-OKUNUR ve FAIL-CLOSED: paketlenmiş, sürümlü atlas JSON'u şemayla ve PVQuant değişmezleriyle doğrulanır; doğrulanamazsa
katman kapanır (`yuklendi=False`), kaynak seçimi/kalibrasyon/otomatik zincir ETKİLENMEZ. Hiçbir plan yazılmaz, hiçbir kayıt
oluşturulmaz. Literatür kanıtı M4 ampirik kanıtından (meteo_deneyleri) AYRI tutulur; aynı yanıtta birleştirilmez.

Karar kuralları (ürün sahibi, 10.12.2026):
  1. LOW / INSUFFICIENT → «otomatik» önerilir.
  2. MEDIUM → atlasın desteklediği veri seti KAYIT'ta varsa, bileşeni veriyorsa ve ortamda kullanılabiliyorsa koşullu literatür önerisi.
  3. Önerilen kaynak yok/kullanılamıyor → «otomatik» + kısa sebep.
  4. Bölge belirsiz → «otomatik».
  5. Atlas geçersiz → katman kapalı, «otomatik».
Üstünlük iddiası üretilmez; metinler atlasın kendi nitelik ve kısıt alanlarından gelir.
"""
from __future__ import annotations

import functools
import hashlib
import json
import logging
from importlib import resources

from pvquant.io import meteo_motoru as mm
from pvquant.services import kanit_service

log = logging.getLogger("pvquant.atlas")

ATLAS_SURUM = "1.0.1"
VERI_DOSYASI = f"oneri_matrisi_v{ATLAS_SURUM}.json"
SEMA_DOSYASI = f"literatur_oneri_semasi_v{ATLAS_SURUM}.schema.json"
BOLGE_SLUG = {"Marmara": "marmara", "Ege": "ege", "Akdeniz": "akdeniz", "İç Anadolu": "ic_anadolu", "Karadeniz": "karadeniz",
              "Doğu Anadolu": "dogu_anadolu", "Güneydoğu Anadolu": "guneydogu_anadolu"}
PARAMETRE_BILESEN = {"ghi": "ghi", "t2m": "temp", "ws10": "wind"}
BILESEN_PARAMETRE = {v: k for k, v in PARAMETRE_BILESEN.items()}
GUVEN_ETIKETI = {"HIGH": "Yüksek", "MEDIUM": "Orta", "LOW": "Düşük", "INSUFFICIENT": "Yetersiz"}
ONERI_VEREN_SINIFLAR = ("HIGH", "MEDIUM")
OTOMATIK = mm.OTOMATIK
ACIKLAMA = ("Literatür temelli öneriler, mevcut akademik çalışmaların bölgesel bulgularına dayanır. Santrale özgü üretim performansında "
            "üstünlük garantisi vermez ve aktif kaynak planını kendiliğinden değiştirmez.")
YETERSIZ_SEBEP = "Kanıt yetersiz — otomatik seçim önerilir"
DUSUK_SEBEP = "Düşük kanıt düzeyi — otomatik seçim önerilir"
ONERI_TURU_METNI = {
    "karsilastirmali": "Bölge içinde aynı çalışmada, aynı referansla başka bir ürüne karşı daha iyi bulundu; PVQuant kaynakları arasında üstünlük kanıtı değildir.",
    "en_iyi_dogrulanmis": "Bölgede yer ölçümüyle doğrudan doğrulanmış en güçlü kaynak; öteki kaynaklara üstünlüğü kanıtlanmadı.",
    "dolayli": "Yalnız dolaylı ya da sürüm uyumsuz kanıt.",
    "yok": "Desteklenen öneri yok; otomatik kaynak zinciri korunur.",
}


class AtlasDogrulamaError(ValueError):
    """Atlas dosyası şemaya ya da PVQuant değişmezlerine uymuyor (fail-closed sebebi)."""


def _oku(ad: str) -> bytes:
    return (resources.files("pvquant.veri.meteo_atlas") / ad).read_bytes()


def _degismezler(d: dict) -> None:
    """Şema dışı, PVQuant'a özgü değişmezler. Bozulma = katman kapanır (bilerek katı)."""
    if d.get("surum") != ATLAS_SURUM:
        raise AtlasDogrulamaError(f"atlas sürümü {d.get('surum')!r} ≠ beklenen {ATLAS_SURUM}")
    degs = d["degerlendirmeler"]
    if len(degs) != 21:
        raise AtlasDogrulamaError(f"21 değerlendirme bekleniyor, {len(degs)} var")
    kimlikler = {(e["bolge"], e["parametre"]) for e in degs}
    beklenen = {(s, p) for s in BOLGE_SLUG.values() for p in PARAMETRE_BILESEN}
    if kimlikler != beklenen:
        raise AtlasDogrulamaError(f"bölge×parametre kümesi beklenenden farklı: eksik {sorted(beklenen - kimlikler)} fazla {sorted(kimlikler - beklenen)}")
    planlar = {p["bolge"]: p for p in d["kaynak_planlari"]}
    if set(planlar) != set(BOLGE_SLUG.values()):
        raise AtlasDogrulamaError("7 bölge planı bekleniyor")
    zincir = {PARAMETRE_BILESEN[p]: tuple(v) for p, v in d["otomatik_zincir"].items()}
    if zincir != {b: tuple(v) for b, v in mm.OTOMATIK_SIRA.items()}:
        raise AtlasDogrulamaError("atlas otomatik_zincir PVQuant OTOMATIK_SIRA ile aynı değil")
    if not d.get("danisma", {}).get("otomatik_plan_degistirmez") or d["danisma"].get("otomatik_kaynak_terfisi") is not False:
        raise AtlasDogrulamaError("danışma niteliği alanları (otomatik plan korunur / terfi yok) doğrulanamadı")
    for e in degs:
        plan_deger = planlar[e["bolge"]][e["parametre"]]
        if e["guven"] not in ONERI_VEREN_SINIFLAR and plan_deger != "otomatik_zincir":
            raise AtlasDogrulamaError(f"K-1: {e['kimlik']} {e['guven']} ama plan {plan_deger!r}")
        if plan_deger not in ("otomatik_zincir", *mm.KAYIT):
            raise AtlasDogrulamaError(f"{e['kimlik']}: plan kaynağı {plan_deger!r} PVQuant kaydında yok")
        if plan_deger != "otomatik_zincir" and PARAMETRE_BILESEN[e["parametre"]] not in mm.KAYIT[plan_deger].bilesenler:
            raise AtlasDogrulamaError(f"{e['kimlik']}: {plan_deger} bu bileşeni vermez")
        if plan_deger != "otomatik_zincir" and e.get("en_iyi_veri_seti") != plan_deger:
            raise AtlasDogrulamaError(f"{e['kimlik']}: plan {plan_deger} ile en_iyi_veri_seti {e.get('en_iyi_veri_seti')!r} uyuşmuyor")
        if e.get("pvquant_baslangic_kaynagi", plan_deger) != plan_deger:
            raise AtlasDogrulamaError(f"{e['kimlik']}: pvquant_baslangic_kaynagi ile kaynak_planlari uyuşmuyor")
        if e.get("otomatik_plan_degisti", False) is not False:
            raise AtlasDogrulamaError(f"{e['kimlik']}: otomatik_plan_degisti false olmalı")


@functools.lru_cache(maxsize=1)
def yukle() -> dict:
    """Atlas + şema → doğrulanmış sözlük {'veri','sha256','sema_sha256','surum','tarih'}; hata → {'hata': metin} (fail-closed, önbellekli)."""
    try:
        import jsonschema
        ham, sema_ham = _oku(VERI_DOSYASI), _oku(SEMA_DOSYASI)
        veri, sema = json.loads(ham), json.loads(sema_ham)
        jsonschema.validate(veri, sema)
        _degismezler(veri)
        return {"veri": veri, "sha256": hashlib.sha256(ham).hexdigest(), "sema_sha256": hashlib.sha256(sema_ham).hexdigest(),
                "surum": veri["surum"], "tarih": veri.get("tarih")}
    except Exception as e:   # fail-closed: sebep yanıta kısa, günlüğe tam
        log.warning("meteo atlası yüklenemedi (katman kapalı): %s", e)
        return {"hata": f"{type(e).__name__}: {str(e)[:160]}"}


def durum() -> dict:
    y = yukle()
    return {"yuklendi": "veri" in y, "surum": y.get("surum", ATLAS_SURUM), "tarih": y.get("tarih"), "sha256": y.get("sha256"), "hata": y.get("hata")}


def _atif(kaynak: dict) -> dict:
    yazarlar = kaynak.get("yazarlar") or []
    return {"kanit_id": kaynak.get("kanit_id"), "baslik": kaynak.get("baslik"), "yazarlar": yazarlar[:3] + (["vd."] if len(yazarlar) > 3 else []),
            "yil": kaynak.get("yil"), "doi": kaynak.get("doi"), "url": kaynak.get("url"), "erisim": kaynak.get("erisim"),
            "atif_dogrulama": kaynak.get("atif_dogrulama")}


def _bilesen(e: dict, kullanilabilir: dict[str, bool] | None, atlas_kaynaklar: dict[str, dict]) -> dict:
    """Tek değerlendirme → bileşen yanıtı (karar kuralları 1–3)."""
    b = PARAMETRE_BILESEN[e["parametre"]]
    guven = e["guven"]
    aday = e.get("en_iyi_veri_seti")
    onerilen, sebep, kaynak_eksik = OTOMATIK, YETERSIZ_SEBEP if guven == "INSUFFICIENT" else DUSUK_SEBEP, None
    if guven in ONERI_VEREN_SINIFLAR and aday:
        k = mm.KAYIT.get(aday)
        if k is None or not e.get("pvquant_destek", False):
            sebep = f"Literatürde desteklenen ürün ({aday}) PVQuant kaynak kaydında yok — otomatik seçim önerilir"
        elif b not in k.bilesenler:
            sebep = f"{k.ad} bu veriyi vermez — otomatik seçim önerilir"
        elif kullanilabilir is not None and not kullanilabilir.get(aday, True):
            sebep, kaynak_eksik = f"Literatürün desteklediği kaynak ({k.ad}) bu ortamda kullanılamıyor — otomatik seçim önerilir", aday
        else:
            onerilen = aday
            sebep = ONERI_TURU_METNI.get(e.get("oneri_turu") or "yok", ONERI_TURU_METNI["yok"])
    elif guven in ONERI_VEREN_SINIFLAR:
        sebep = "Literatürde desteklenen ürün belirtilmemiş — otomatik seçim önerilir"
    atiflar = [_atif(atlas_kaynaklar[k["kanit_id"]]) for k in (e.get("bagimsiz_kanit_listesi") or []) if k.get("kanit_id") in atlas_kaynaklar]
    return {
        "bilesen": b, "parametre": e["parametre"], "degerlendirme": e["kimlik"],
        "onerilen": onerilen, "onerilen_ad": mm.KAYIT[onerilen].ad if onerilen in mm.KAYIT else "Otomatik seçim",
        "oneri_turu": e.get("oneri_turu") or "yok", "kanit_kaynagi": "literatur",
        "guven": guven, "guven_etiketi": GUVEN_ETIKETI.get(guven, guven), "n_bagimsiz_kanit": int(e.get("bagimsiz_kanit_sayisi") or 0),
        "sinanan_urun_surumleri": list(e.get("sinanan_urun_surumleri") or [])[:4], "onerilen_urun_surum": e.get("onerilen_urun_surum"),
        "sebep": sebep, "kullanilabilir": None if kullanilabilir is None or onerilen == OTOMATIK else bool(kullanilabilir.get(onerilen, True)),
        "kaynak_eksik": kaynak_eksik, "kisitlar": list(e.get("kisitlar") or [])[:4], "celiskiler": list(e.get("celiskiler") or [])[:3],
        "ozet_bagimli": bool(e.get("ozet_bagimli")), "atiflar": atiflar,
    }


def _kapali(bolge: str | None, sebep: str, y: dict | None = None) -> dict:
    return {"katman": "literatur", "otomatik_plan_degisti": False, "yuklendi": False, "atlas_surum": (y or {}).get("surum", ATLAS_SURUM),
            "atlas_tarih": (y or {}).get("tarih"), "atlas_sha256": (y or {}).get("sha256"), "bolge": bolge, "bolge_slug": BOLGE_SLUG.get(bolge or ""),
            "bolge_notu": "bölge koordinat kutularıyla yaklaşık belirlenir", "hata": sebep, "aciklama": ACIKLAMA,
            "bilesenler": {b: {"bilesen": b, "parametre": BILESEN_PARAMETRE[b], "degerlendirme": None, "onerilen": OTOMATIK, "onerilen_ad": "Otomatik seçim",
                               "oneri_turu": "yok", "kanit_kaynagi": "literatur", "guven": None, "guven_etiketi": None, "n_bagimsiz_kanit": 0,
                               "sinanan_urun_surumleri": [], "onerilen_urun_surum": None, "sebep": sebep, "kullanilabilir": None, "kaynak_eksik": None,
                               "kisitlar": [], "celiskiler": [], "ozet_bagimli": False, "atiflar": []} for b in mm.BILESENLER},
            "kaynak_plani": {b: OTOMATIK for b in mm.BILESENLER}}


def oneri(plant: dict, kullanilabilir: dict[str, bool] | None = None) -> dict:
    """Santralın (M4 ile AYNI çözücü: kanit_service.bolge_bul) bölgesi için literatür önerisi. Yazma yok. Bölge/atlas yoksa «otomatik»."""
    y = yukle()
    bolge = kanit_service.bolge_bul(plant.get("lat"), plant.get("lon"))
    if "veri" not in y:
        return _kapali(bolge, "Literatür katmanı doğrulanamadı; otomatik seçim korunur", y)
    if not bolge:
        return _kapali(bolge, "Bölge belirlenemedi — otomatik seçim önerilir", y) | {"yuklendi": True}
    d = y["veri"]
    slug = BOLGE_SLUG[bolge]
    atlas_kaynaklar = {k["kanit_id"]: k for k in d.get("kaynaklar", [])}
    bilesenler = {}
    for e in d["degerlendirmeler"]:
        if e["bolge"] == slug:
            r = _bilesen(e, kullanilabilir, atlas_kaynaklar)
            bilesenler[r["bilesen"]] = r
    bolge_notlari = sorted({x for e in d["degerlendirmeler"] if e["bolge"] == slug for x in (e.get("kisitlar") or []) if "sınır" in x.lower() and ("Dalaman" in x or "Fethiye" in x or "sınır istasyon" in x.lower())})[:1]
    return {
        "katman": "literatur", "otomatik_plan_degisti": False, "yuklendi": True, "atlas_surum": y["surum"], "atlas_tarih": y["tarih"], "atlas_sha256": y["sha256"],
        "atlas_adi": f"Türkiye Meteoroloji Atlası v{y['surum']}", "bolge": bolge, "bolge_slug": slug,
        "bolge_notu": "bölge koordinat kutularıyla yaklaşık belirlenir; sınır illerinde yanılabilir",
        "bolge_sinirlamasi": bolge_notlari[0] if bolge_notlari else None,
        "nitelik": d.get("nitelik"), "aciklama": ACIKLAMA, "hata": None,
        "bilesenler": {b: bilesenler[b] for b in mm.BILESENLER},
        "kaynak_plani": {b: bilesenler[b]["onerilen"] for b in mm.BILESENLER},
    }
