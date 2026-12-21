"""T5-F — Türkiye Meteoroloji Atlası: paketlenmiş v1.0.1'in denetimi ve V1.1 DEĞERLENDİRME aracı (deney yolu; yayın yok, terfi yok).

Ne yapar:
  • `denetim()`            — v1.0.1 için sürüm, dosya özeti, şema, PVQuant değişmezleri, 7 bölge × 3 bileşen, kaynak erişimi (açık tam metin /
                             yalnız özet), atıf doğrulaması ve literatür kısıtlarının makinece okunur dökümü.
  • `surum_farki()`        — iki atlas sürümünün SATIR düzeyinde farkı (v1.1 dosyası verilirse).
  • `aday_semasi()`        — v1.1 dosyası YOKSA: boş aday şeması + açık eksikler + hücre başına kanıt gereksinimi. Sayı/sınıf UYDURULMAZ.
  • `degerlendir()`        — bölge × bileşen: «degerlendirilebilir» | «kanit_yetersiz» | «celiskili» + gerekçe. Literatür (öneri matrisi) ile
                             ÖLÇÜLEN bölgesel sonuç (T5-E `bolgesel_tur` çıktısı; verilirse) AYRI kaynaklar olarak taşınır, birleştirilmez.
  • `guvenli_donus_denetimi()` — yedi bölge, bilinmeyen konum, desteklenmeyen kaynak, bozuk şema ve kanıt eksikliğinde otomatik plana dönüş.

Ne YAPMAZ: yeni atlas yayını, otomatik kaynak seçimi, `ATLAS_SURUM` yükseltmesi, paket dosyası yazımı. Paketlenmiş sürüm 1.0.1 kalır."""
from __future__ import annotations

import copy
import hashlib
import json
import logging
from importlib import resources
from pathlib import Path

from pvquant.io import meteo_motoru as mm
from pvquant.services import atlas_service as at
from pvquant.services import kanit_service as ks

ADAY_SURUM = "1.1.0-aday"
DURUMLAR = ("degerlendirilebilir", "kanit_yetersiz", "celiskili")
DURUM_TANIMI = {
    "degerlendirilebilir": "Literatür sınıfı ORTA/YÜKSEK (kullanılabilir kaynakla) ya da ölçülen bölgesel sonuç yeni santrale genellemeyi korudu; "
                           "iki kaynak birbiriyle çelişmiyor. Değerlendirilebilir olmak yayın ya da kaynak değişikliği anlamına GELMEZ.",
    "kanit_yetersiz": "Literatür sınıfı DÜŞÜK/YETERSİZ ve ölçülen bölgesel sonuç yok ya da eşikleri sağlamıyor. Otomatik zincir korunur.",
    "celiskili": "Ölçülen bölgesel sonuç santraller arasında zıt, ya da literatürün desteklediği kaynak ölçümde korunmadı / ölçüm başka kaynağı gösterdi.",
}
TEMSIL_KONUM = {"Marmara": (41.0, 29.0), "Ege": (38.4, 27.1), "Akdeniz": (36.9, 30.7), "İç Anadolu": (39.9, 32.9), "Karadeniz": (41.0, 39.7),
                "Doğu Anadolu": (39.9, 41.3), "Güneydoğu Anadolu": (37.1, 38.8)}
_KIYAS_ALANLARI = ("guven", "en_iyi_veri_seti", "oneri_turu", "bagimsiz_kanit_sayisi", "pvquant_baslangic_kaynagi", "onerilen_urun_surum", "ozet_bagimli",
                   "pvquant_destek", "alternatif_veri_seti")
_GUVEN_SIRA = {"INSUFFICIENT": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3}


def _paket_dosyasi(ad: str) -> bytes:
    return (resources.files("pvquant.veri.meteo_atlas") / ad).read_bytes()


def _ozet(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def v1_1_bul(dizin: str | Path | None = None) -> list[str]:
    """Paket dizininde (ya da verilen dizinde) v1.1 öneri matrisi dosyalarını arar. Bulamazsa [] — «varmış gibi» davranılmaz."""
    kok = Path(dizin) if dizin else Path(str(resources.files("pvquant.veri.meteo_atlas")))
    return sorted(p.name for p in kok.glob("oneri_matrisi_v1.1*.json"))


def sema_ve_degismez(veri: dict, sema: dict | None = None, *, surum_kontrol: bool = True) -> dict:
    """Bir atlas sözlüğünü şemayla ve PVQuant değişmezleriyle doğrular; hata fırlatmaz, sonucu döner (fail-closed kararını görünür kılar)."""
    import jsonschema
    out = {"sema_gecerli": False, "sema_hatasi": None, "degismez_gecerli": False, "degismez_hatasi": None}
    sema = sema if sema is not None else json.loads(_paket_dosyasi(at.SEMA_DOSYASI))
    try:
        jsonschema.validate(veri, sema)
        out["sema_gecerli"] = True
    except Exception as e:   # noqa: BLE001 — her tür şema hatası «geçersiz» sayılır
        out["sema_hatasi"] = f"{type(e).__name__}: {str(getattr(e, 'message', e))[:200]}"
        return out
    try:
        d = veri if surum_kontrol else {**veri, "surum": at.ATLAS_SURUM}
        at._degismezler(d)
        out["degismez_gecerli"] = True
    except Exception as e:   # noqa: BLE001
        out["degismez_hatasi"] = f"{type(e).__name__}: {str(e)[:200]}"
    return out


def _hucre(e: dict, plan: dict, kaynaklar: dict) -> dict:
    """Tek değerlendirme satırının literatür dökümü (yalnız dosyadaki alanlardan; yorum eklenmez)."""
    b = at.PARAMETRE_BILESEN[e["parametre"]]
    liste = e.get("bagimsiz_kanit_listesi") or []
    atiflar = [kaynaklar.get(k.get("kanit_id")) or {} for k in (e.get("kaynaklar") or [])]
    erisim: dict[str, int] = {}
    for a in atiflar:
        erisim[a.get("erisim") or "bilinmiyor"] = erisim.get(a.get("erisim") or "bilinmiyor", 0) + 1
    surumler = list(e.get("sinanan_urun_surumleri") or [])
    plan_deger = plan.get(e["parametre"])
    return {"kimlik": e["kimlik"], "bolge": e.get("bolge_adi") or e["bolge"], "bolge_slug": e["bolge"], "bilesen": b, "parametre": e["parametre"],
            "guven": e["guven"], "oneri_turu": e.get("oneri_turu"), "en_iyi_veri_seti": e.get("en_iyi_veri_seti"),
            "plan": (mm.OTOMATIK if plan_deger == "otomatik_zincir" else plan_deger), "pvquant_destek": e.get("pvquant_destek"),
            "bagimsiz_kanit_sayisi": int(e.get("bagimsiz_kanit_sayisi") or 0), "kanit_duzeyleri": sorted({k.get("duzey") for k in liste if k.get("duzey")}),
            "ozet_bagimli": bool(e.get("ozet_bagimli")), "surum_belirsiz_kayit": sum(1 for s in surumler if "belirtilmemiş" in str(s)),
            "sinanan_urun_surumu": len(surumler), "onerilen_urun_surum": e.get("onerilen_urun_surum"),
            "kaynak_sayisi": len(atiflar), "kaynak_erisimi": dict(sorted(erisim.items())),
            "atif_dogrulanmayan": sum(1 for a in atiflar if a.get("atif_dogrulama") not in ("DOGRULANDI", "DOGRULANDI_NOTLU")),
            "kisit_sayisi": len(e.get("kisitlar") or []), "celiski_notu_sayisi": len(e.get("celiskiler") or []),
            "sinif_degisti": bool(e.get("sinif_degisti")), "onceki_sinif": e.get("guven_v100")}


def denetim(veri: dict | None = None, *, ham: bytes | None = None) -> dict:
    """Paketlenmiş atlasın (ya da verilen sözlüğün) denetimi. Paket yolunda dosya özetleri `SHA256SUMS` ile karşılaştırılır."""
    paket = veri is None
    if paket:
        ham = _paket_dosyasi(at.VERI_DOSYASI)
        veri = json.loads(ham)
    dg = sema_ve_degismez(veri)
    out = {"kaynak": "paket" if paket else "verilen_sozluk", "beklenen_surum": at.ATLAS_SURUM, "surum": veri.get("surum"), "onceki_surum": veri.get("onceki_surum"),
           "tarih": veri.get("tarih"), "sha256": (_ozet(ham) if ham is not None else None), **dg, "gecerli": bool(dg["sema_gecerli"] and dg["degismez_gecerli"]),
           "dosya_ozetleri": None, "hucreler": [], "ozet": None, "kaynak_kaydi": None, "v1_1_dosyalari": v1_1_bul() if paket else None}
    if paket:
        beklenen = {}
        for satir in _paket_dosyasi("SHA256SUMS").decode().splitlines():
            if satir.strip():
                h, ad = satir.split(None, 1)
                beklenen[ad.strip()] = h
        gercek = {ad: _ozet(_paket_dosyasi(ad)) for ad in beklenen}
        out["dosya_ozetleri"] = {"beklenen": beklenen, "gercek": gercek, "tutarli": beklenen == gercek}
        y = at.yukle()
        out["servis"] = {"yuklendi": "veri" in y, "surum": y.get("surum"), "sha256": y.get("sha256"), "hata": y.get("hata")}
    if not dg["sema_gecerli"]:
        out["guvenli_donus"] = "atlas doğrulanamadı → literatür katmanı kapalı, otomatik zincir korunur"
        return out
    kaynaklar = {k["kanit_id"]: k for k in veri.get("kaynaklar", [])}
    planlar = {p["bolge"]: p for p in veri.get("kaynak_planlari", [])}
    out["hucreler"] = [_hucre(e, planlar.get(e["bolge"], {}), kaynaklar) for e in veri.get("degerlendirmeler", [])]
    sinif: dict[str, int] = {}
    for h in out["hucreler"]:
        sinif[h["guven"]] = sinif.get(h["guven"], 0) + 1
    erisim: dict[str, int] = {}
    dogrulama: dict[str, int] = {}
    for k in kaynaklar.values():
        erisim[k.get("erisim") or "bilinmiyor"] = erisim.get(k.get("erisim") or "bilinmiyor", 0) + 1
        dogrulama[k.get("atif_dogrulama") or "bilinmiyor"] = dogrulama.get(k.get("atif_dogrulama") or "bilinmiyor", 0) + 1
    out["ozet"] = {"hucre": len(out["hucreler"]), "bolge": len({h["bolge_slug"] for h in out["hucreler"]}), "bilesen": sorted({h["bilesen"] for h in out["hucreler"]}),
                   "sinif_dagilimi": dict(sorted(sinif.items())), "otomatik_disi_plan": sorted(h["kimlik"] for h in out["hucreler"] if h["plan"] != mm.OTOMATIK),
                   "ozet_bagimli_hucre": sorted(h["kimlik"] for h in out["hucreler"] if h["ozet_bagimli"]),
                   "bagimsiz_kaniti_olmayan_hucre": sorted(h["kimlik"] for h in out["hucreler"] if h["bagimsiz_kanit_sayisi"] == 0),
                   "dosyadaki_ozetle_tutarli": (veri.get("ozet") or {}).get("sinif_dagilimi") in (None, {k: sinif.get(k, 0) for k in _GUVEN_SIRA})}
    out["kaynak_kaydi"] = {"kaynak": len(kaynaklar), "erisim": dict(sorted(erisim.items())), "atif_dogrulama": dict(sorted(dogrulama.items())),
                           "otomatik_zincir_uyumlu": {at.PARAMETRE_BILESEN[p]: list(v) for p, v in (veri.get("otomatik_zincir") or {}).items()}
                                                     == {b: list(v) for b, v in mm.OTOMATIK_SIRA.items()},
                           "danisma": veri.get("danisma")}
    return out


def surum_farki(eski: dict, yeni: dict) -> dict:
    """SAF: iki atlas sözlüğünün satır düzeyinde farkı (kimlik = bölge.parametre). Yeni sürüm şema + değişmez denetiminden de geçirilir
    (sürüm numarası dışında); geçmezse `yeni_gecerli=False` ve fark yine de listelenir — geçersiz dosya yayınlanabilir sayılmaz."""
    e_d = {x["kimlik"]: x for x in eski.get("degerlendirmeler", [])}
    y_d = {x["kimlik"]: x for x in yeni.get("degerlendirmeler", [])}
    satirlar = []
    for k in sorted(set(e_d) & set(y_d)):
        a, b = e_d[k], y_d[k]
        for alan in _KIYAS_ALANLARI:
            if a.get(alan) != b.get(alan):
                satirlar.append({"kimlik": k, "alan": alan, "eski": a.get(alan), "yeni": b.get(alan)})
        ka = {x.get("kanit_id") for x in (a.get("kaynaklar") or [])}
        kb = {x.get("kanit_id") for x in (b.get("kaynaklar") or [])}
        if ka != kb:
            satirlar.append({"kimlik": k, "alan": "kaynaklar", "eski": sorted(ka - kb), "yeni": sorted(kb - ka)})
        for alan in ("kisitlar", "celiskiler", "sinanan_urun_surumleri"):
            if (a.get(alan) or []) != (b.get(alan) or []):
                satirlar.append({"kimlik": k, "alan": alan, "eski": len(a.get(alan) or []), "yeni": len(b.get(alan) or [])})
    ep = {p["bolge"]: p for p in eski.get("kaynak_planlari", [])}
    yp = {p["bolge"]: p for p in yeni.get("kaynak_planlari", [])}
    plan_farki = [{"bolge": bl, "parametre": p, "eski": (ep.get(bl) or {}).get(p), "yeni": (yp.get(bl) or {}).get(p)}
                  for bl in sorted(set(ep) | set(yp)) for p in at.PARAMETRE_BILESEN if (ep.get(bl) or {}).get(p) != (yp.get(bl) or {}).get(p)]
    ek = {k["kanit_id"] for k in eski.get("kaynaklar", [])}
    yk = {k["kanit_id"] for k in yeni.get("kaynaklar", [])}
    sinif = [s for s in satirlar if s["alan"] == "guven"]
    dg = sema_ve_degismez(yeni, surum_kontrol=False)
    return {"eski_surum": eski.get("surum"), "yeni_surum": yeni.get("surum"), "eklenen_hucre": sorted(set(y_d) - set(e_d)), "silinen_hucre": sorted(set(e_d) - set(y_d)),
            "degisen_satir": satirlar, "degisen_hucre": sorted({s["kimlik"] for s in satirlar}), "plan_farki": plan_farki,
            "eklenen_kaynak": sorted(yk - ek), "silinen_kaynak": sorted(ek - yk),
            "sinif_yukselen": sorted(s["kimlik"] for s in sinif if _GUVEN_SIRA.get(s["yeni"], -1) > _GUVEN_SIRA.get(s["eski"], -1)),
            "sinif_dusen": sorted(s["kimlik"] for s in sinif if _GUVEN_SIRA.get(s["yeni"], -1) < _GUVEN_SIRA.get(s["eski"], -1)),
            "otomatik_zincir_degisti": eski.get("otomatik_zincir") != yeni.get("otomatik_zincir"),
            "yeni_gecerli": bool(dg["sema_gecerli"] and dg["degismez_gecerli"]), "yeni_dogrulama": dg,
            "yayin": "yok — fark raporu; paketlenmiş sürüm ve ATLAS_SURUM değişmez"}


def _gereksinim(h: dict) -> list[str]:
    """Bir hücrenin v1.1'de sınıf/plan değişikliği için AÇIK kanıt gereksinimi (atlasın kendi sınıf tanımlarından: §5, §12 R7/R9)."""
    g = []
    if h["bagimsiz_kanit_sayisi"] == 0:
        g.append("bölge içinde PVQuant kaynağını yer ölçümüne karşı doğrudan sınayan bağımsız kanıt (E1/E2) yok")
    elif "E1" not in h["kanit_duzeyleri"]:
        g.append("kalite kontrollü yer ölçümüyle doğrudan doğrulama (E1) yok; ORTA için en az bir E1 ya da aynı yönde iki bağımsız E2 gerekir")
    if h["guven"] != "HIGH" and h["bagimsiz_kanit_sayisi"] < 2:
        g.append("YÜKSEK sınıf için aynı yönde en az iki bağımsız E1 gerekir")
    if h["surum_belirsiz_kayit"]:
        g.append(f"{h['surum_belirsiz_kayit']} sınanan ürün kaydında sürüm belirtilmemiş (sürüm uyumu doğrulanmalı)")
    if h["ozet_bagimli"]:
        g.append("değerlendirme yalnız özetine erişilen kaynağa bağımlı (tam metin gerekli)")
    if h["atif_dogrulanmayan"]:
        g.append(f"{h['atif_dogrulanmayan']} kaynağın atfı tam doğrulanmamış")
    if h["celiski_notu_sayisi"]:
        g.append(f"{h['celiski_notu_sayisi']} çelişki notu çözülmeli ya da sınıf gerekçesinde korunmalı")
    g.append("ölçülen bölgesel sonuç: kuruluş içi en az dört santral, doğrulama + dokunulmamış son dilim + bir santrali dışarıda tutma (T5-E)")
    return g


def aday_semasi(d: dict | None = None) -> dict:
    """v1.1 dosyası YOKKEN üretilen BOŞ aday iskeleti: 21 hücre kimliği, doldurulacak alanlar None, hücre başına kanıt gereksinimi.
    Yayınlanamaz: şema ve değişmez denetiminden bilerek GEÇMEZ (sürüm aday, sınıflar boş) — servis bunu yüklerse katman kapanır."""
    d = d or denetim()
    hucreler = [{"kimlik": h["kimlik"], "bolge": h["bolge_slug"], "parametre": h["parametre"], "en_iyi_veri_seti": None, "onerilen_urun_surum": None,
                 "oneri_turu": None, "guven": None, "bagimsiz_kanit_sayisi": None, "bagimsiz_kanit_listesi": [], "kaynaklar": [], "kisitlar": [],
                 "pvquant_baslangic_kaynagi": None, "otomatik_plan_degisti": False,
                 "v1_0_1": {"guven": h["guven"], "plan": h["plan"], "bagimsiz_kanit_sayisi": h["bagimsiz_kanit_sayisi"]},
                 "gerekli_kanit": _gereksinim(h)} for h in d["hucreler"]]
    return {"sema": "pvquant.meteo_atlas.oneri_matrisi", "surum": ADAY_SURUM, "onceki_surum": d.get("surum"), "durum": "BOŞ ADAY — v1.1 verisi yok",
            "yayinlanabilir": False, "v1_1_dosyasi_var": False, "degerlendirmeler": hucreler,
            "kaynak_planlari": [{"bolge": s, **{p: None for p in at.PARAMETRE_BILESEN}} for s in at.BOLGE_SLUG.values()],
            "acik_eksikler": {"bagimsiz_kaniti_olmayan_hucre": d["ozet"]["bagimsiz_kaniti_olmayan_hucre"], "ozet_bagimli_hucre": d["ozet"]["ozet_bagimli_hucre"],
                              "dusuk_ya_da_yetersiz_hucre": sorted(h["kimlik"] for h in d["hucreler"] if h["guven"] in ("LOW", "INSUFFICIENT")),
                              "yalniz_ozet_erisilen_kaynak": d["kaynak_kaydi"]["erisim"].get("yalniz_ozet", 0),
                              "tam_dogrulanmayan_atif": sum(v for k, v in d["kaynak_kaydi"]["atif_dogrulama"].items() if k not in ("DOGRULANDI", "DOGRULANDI_NOTLU")),
                              "olculen_bolgesel_sonuc": "bu pakette ham bölgesel deney verisi yok; ölçülen sonuç ayrı kaynaktır ve yeniden koşulmadan sayılmaz"},
            "not": "Bu iskelet veri DEĞİLDİR. Hücreler yalnız yeni, belgelenmiş kanıtla doldurulur; sınıf yükseltmesi atlasın metodoloji kurallarıyla yapılır."}


def _olculen_hucre(olculen_tur: dict | None, bolge: str, bilesen: str) -> dict | None:
    """T5-E `bolgesel_tur` çıktısından (verilirse) bölge × bileşen ölçülen sonucu; yoksa None (eksikten sonuç üretilmez)."""
    if not olculen_tur:
        return None
    b = ((olculen_tur.get("bolgeler") or {}).get(bolge) or {}).get("bilesenler") or {}
    r = b.get(bilesen)
    if not r:
        return None
    adaylar = ((r.get("oneri") or {}).get("adaylar")) or {}
    return {"kaynak": "olculen_bolgesel_sonuc", "kanit_turu": r.get("kanit_turu"), "durum": r.get("durum"), "aday": r.get("aday"),
            "santral": ((olculen_tur.get("bolgeler") or {}).get(bolge) or {}).get("santral"),
            "aday_redleri": {k: v.get("red_sebebi") for k, v in adaylar.items() if v.get("red_sebebi")},
            "celiskili_adaylar": sorted(k for k, v in (r.get("celiski") or {}).items() if v.get("celiskili")),
            "veri_turu": ((olculen_tur.get("kunye") or {}).get("veri_turu"))}


def degerlendir(olculen_tur: dict | None = None, *, kullanilabilir: dict[str, bool] | None = None, v1_1: dict | None = None, denetim_sonucu: dict | None = None) -> dict:
    """V1.1 değerlendirmesi: bölge × bileşen durum + gerekçe. `olculen_tur` (T5-E çıktısı) verilirse AYRI alanda taşınır.
    `v1_1` sözlüğü verilirse satır farkı çıkarılır; verilmezse boş aday şeması + açık eksikler döner (gerçek v1.1 varmış gibi davranılmaz)."""
    d = denetim_sonucu or denetim()
    out = {"atlas_surum": d.get("surum"), "paket_surumu": at.ATLAS_SURUM, "atlas_gecerli": d["gecerli"], "durum_tanimlari": DURUM_TANIMI,
           "kaynak_ayrimi": {"literatur": "paketlenmiş öneri matrisi (yayınlanmış çalışmalar)", "olculen": "kuruluş içi bölgesel deney sonucu (T5-E); verilmediyse yok"},
           "hucreler": [], "yayin": "yok", "otomatik_kaynak_secimi": "yok", "surum_yukseltme": "yok", "v1_1": None}
    if not d["gecerli"]:
        out["guvenli_donus"] = "atlas doğrulanamadı → tüm hücreler kanıt yetersiz, otomatik zincir korunur"
    for h in d.get("hucreler", []):
        olc = _olculen_hucre(olculen_tur, h["bolge"], h["bilesen"])
        lit_oneri = h["plan"] if (h["guven"] in at.ONERI_VEREN_SINIFLAR and h["plan"] != mm.OTOMATIK) else None
        kullanilir = lit_oneri is None or kullanilabilir is None or bool(kullanilabilir.get(lit_oneri, True))
        durum, gerekce = "kanit_yetersiz", []
        if not d["gecerli"]:
            gerekce.append("atlas doğrulanamadı")
        else:
            lit_yeter = lit_oneri is not None and kullanilir
            olc_yeter = bool(olc and olc["durum"] == "gozlem_genelleme_korundu")
            celiski = []
            if olc and olc["durum"] == "celiskili":
                celiski.append(f"ölçülen sonuç santraller arasında zıt ({', '.join(olc['celiskili_adaylar']) or 'aday'})")
            if olc and lit_oneri and olc["durum"] == "gozlem_genelleme_korunmadi" and olc.get("aday") == lit_oneri:
                celiski.append(f"literatürün desteklediği {lit_oneri}, dışarıda bırakılan santrallerde korunmadı")
            if olc and lit_oneri and olc["aday_redleri"].get(lit_oneri) == "holdout'ta iyileşme korunmadı":
                celiski.append(f"literatürün desteklediği {lit_oneri}, ölçümde dokunulmamış son dilimde korunmadı")
            if olc and lit_oneri and lit_oneri in olc["celiskili_adaylar"] and not celiski:
                celiski.append(f"literatürün desteklediği {lit_oneri} ölçümde santraller arasında zıt sonuç verdi")
            if olc_yeter and lit_oneri and olc.get("aday") and olc["aday"] != lit_oneri:
                celiski.append(f"literatür {lit_oneri} derken ölçülen sonuç {olc['aday']} gösteriyor")
            if celiski:
                durum, gerekce = "celiskili", celiski
            elif lit_yeter or olc_yeter:
                durum = "degerlendirilebilir"
                if lit_yeter:
                    gerekce.append(f"literatür sınıfı {at.GUVEN_ETIKETI.get(h['guven'], h['guven'])} ({h['bagimsiz_kanit_sayisi']} bağımsız kanıt, düzey {'/'.join(h['kanit_duzeyleri']) or '—'})")
                if olc_yeter:
                    gerekce.append(f"ölçülen bölgesel sonuç yeni santrale genellemeyi korudu ({olc['aday']}; veri türü {olc.get('veri_turu') or 'belirtilmemiş'})")
                if h["celiski_notu_sayisi"] and lit_yeter:
                    gerekce.append(f"literatürde {h['celiski_notu_sayisi']} çelişki notu var (sınıf gerekçesinde korunuyor)")
            else:
                if h["guven"] not in at.ONERI_VEREN_SINIFLAR:
                    gerekce.append(f"literatür sınıfı {at.GUVEN_ETIKETI.get(h['guven'], h['guven'])} ({h['bagimsiz_kanit_sayisi']} bağımsız kanıt)")
                elif lit_oneri is None:
                    gerekce.append("literatür sınıfı yeterli ama desteklenen PVQuant kaynağı yok")
                elif not kullanilir:
                    gerekce.append(f"literatürün desteklediği {lit_oneri} bu ortamda kullanılamıyor")
                gerekce.append("ölçülen bölgesel sonuç yok" if olc is None else f"ölçülen bölgesel sonuç eşikleri sağlamıyor ({olc['durum']})")
        out["hucreler"].append({"kimlik": h["kimlik"], "bolge": h["bolge"], "bilesen": h["bilesen"], "durum": durum, "gerekce": gerekce,
                                "guvenli_plan": mm.OTOMATIK if durum != "degerlendirilebilir" or lit_oneri is None else lit_oneri,
                                "literatur": {"kaynak": "literatur", "guven": h["guven"], "plan": h["plan"], "oneri": lit_oneri, "kullanilabilir": kullanilir,
                                              "bagimsiz_kanit_sayisi": h["bagimsiz_kanit_sayisi"], "kanit_duzeyleri": h["kanit_duzeyleri"],
                                              "ozet_bagimli": h["ozet_bagimli"], "celiski_notu_sayisi": h["celiski_notu_sayisi"], "kisit_sayisi": h["kisit_sayisi"],
                                              "kaynak_erisimi": h["kaynak_erisimi"]},
                                "olculen": olc, "v1_1_icin_gereken": _gereksinim(h)})
    say: dict[str, int] = {}
    for h in out["hucreler"]:
        say[h["durum"]] = say.get(h["durum"], 0) + 1
    out["ozet"] = {k: say.get(k, 0) for k in DURUMLAR}
    if v1_1 is not None:
        out["v1_1"] = {"dosya_var": True, "fark": surum_farki(json.loads(_paket_dosyasi(at.VERI_DOSYASI)), v1_1)}
    else:
        out["v1_1"] = {"dosya_var": False, "aranan": "oneri_matrisi_v1.1*.json", "bulunan": d.get("v1_1_dosyalari") or [],
                       "aday_semasi": aday_semasi(d) if d["gecerli"] else None,
                       "not": "v1.1 veri dosyası yok: fark çıkarılmadı; boş aday şeması ve kanıt gereksinimleri üretildi"}
    return out


class _GeciciAtlas:
    """Denetim sırasında servis yükleyicisini verilen baytlarla besler ve çıkışta AYNEN geri alır (önbellek dahil). Yalnız deney yolu."""
    def __init__(self, veri_bayt: bytes):
        self.veri = veri_bayt

    def __enter__(self):
        self._asil = at._oku
        self._duzey = at.log.level
        at.log.setLevel(logging.ERROR)             # beklenen doğrulama hatası günlüğü (tüm dosya dökümü) denetim çıktısını boğmasın
        at._oku = lambda ad: self.veri if ad == at.VERI_DOSYASI else self._asil(ad)
        at.yukle.cache_clear()
        return self

    def __exit__(self, *a):
        at._oku = self._asil
        at.log.setLevel(self._duzey)
        at.yukle.cache_clear()
        return False


def _hepsi_otomatik(r: dict) -> bool:
    return r.get("otomatik_plan_degisti") is False and all(v == mm.OTOMATIK for v in (r.get("kaynak_plani") or {}).values()) and len(r.get("kaynak_plani") or {}) == 3


def guvenli_donus_denetimi() -> dict:
    """Servisin (atlas_service.oneri) güvenli dönüş davranışını uçtan uca dener; her kontrol {ad, gecti, kanit}. Servis kodu değişmez."""
    ham = _paket_dosyasi(at.VERI_DOSYASI)
    veri = json.loads(ham)
    k = []
    # 1) yedi bölge: plan yalnız otomatik ya da kayıtlı kaynak; DÜŞÜK/YETERSİZ → otomatik; otomatik plan değişmedi
    for bolge, (lat, lon) in TEMSIL_KONUM.items():
        r = at.oneri({"lat": lat, "lon": lon})
        ok = (ks.bolge_bul(lat, lon) == bolge and r["bolge"] == bolge and r["otomatik_plan_degisti"] is False and r["yuklendi"] is True
              and all(v["onerilen"] in (mm.OTOMATIK, *mm.KAYIT) for v in r["bilesenler"].values())
              and all(v["onerilen"] == mm.OTOMATIK for v in r["bilesenler"].values() if v["guven"] not in at.ONERI_VEREN_SINIFLAR))
        k.append({"ad": f"bolge:{bolge}", "gecti": bool(ok), "kanit": {"plan": r["kaynak_plani"], "guven": {b: v["guven"] for b, v in r["bilesenler"].items()}}})
    # 2) bilinmeyen konum
    for ad, konum in (("turkiye_disi", {"lat": 48.0, "lon": 11.0}), ("konum_yok", {"lat": None, "lon": None})):
        r = at.oneri(konum)
        k.append({"ad": f"bilinmeyen_konum:{ad}", "gecti": _hepsi_otomatik(r) and r["bolge"] is None, "kanit": {"plan": r["kaynak_plani"], "sebep": r.get("hata")}})
    # 3) desteklenmeyen / kullanılamayan kaynak
    r = at.oneri({"lat": TEMSIL_KONUM["Ege"][0], "lon": TEMSIL_KONUM["Ege"][1]}, kullanilabilir={x: False for x in mm.KAYIT})
    k.append({"ad": "kullanilamayan_kaynak", "gecti": _hepsi_otomatik(r) and any(v["kaynak_eksik"] for v in r["bilesenler"].values()),
              "kanit": {"plan": r["kaynak_plani"], "kaynak_eksik": {b: v["kaynak_eksik"] for b, v in r["bilesenler"].items()}}})
    desteksiz = copy.deepcopy(veri)
    for e in desteksiz["degerlendirmeler"]:
        if e["guven"] in at.ONERI_VEREN_SINIFLAR:
            e["pvquant_destek"] = False
    with _GeciciAtlas(json.dumps(desteksiz).encode()):
        r = at.oneri({"lat": TEMSIL_KONUM["Ege"][0], "lon": TEMSIL_KONUM["Ege"][1]})
    k.append({"ad": "desteklenmeyen_kaynak", "gecti": _hepsi_otomatik(r), "kanit": {"plan": r["kaynak_plani"], "sebep": {b: v["sebep"] for b, v in r["bilesenler"].items()}}})
    # 4) bozuk şema / bozuk değişmez → katman kapalı
    bozuklar = {"gecersiz_json": b"{bozuk", "eksik_alan": json.dumps({x: y for x, y in veri.items() if x != "kaynak_planlari"}).encode(),
                "surum_uyusmuyor": json.dumps({**veri, "surum": "1.1.0"}).encode(),
                "aday_semasi_yuklenirse": json.dumps(aday_semasi(), ensure_ascii=False).encode()}
    kanitsiz = copy.deepcopy(veri)
    for e in kanitsiz["degerlendirmeler"]:
        if e["guven"] in at.ONERI_VEREN_SINIFLAR:
            e["guven"] = "INSUFFICIENT"            # kanıt düştü ama plan satırı hâlâ kaynak gösteriyor → K-1 değişmezi kapatmalı
    bozuklar["kanit_eksik_plan_duruyor"] = json.dumps(kanitsiz).encode()
    for ad, bayt in bozuklar.items():
        with _GeciciAtlas(bayt):
            dr = at.durum()
            r = at.oneri({"lat": TEMSIL_KONUM["Ege"][0], "lon": TEMSIL_KONUM["Ege"][1]})
        k.append({"ad": f"bozuk:{ad}", "gecti": dr["yuklendi"] is False and _hepsi_otomatik(r) and r["yuklendi"] is False,
                  "kanit": {"hata": (dr.get("hata") or "")[:160], "plan": r["kaynak_plani"]}})
    # 5) kanıt eksikliği — TUTARLI dosya (ORTA hücrelerin kanıtı DÜŞÜK'e iner, plan satırı da otomatiğe döner): katman açık, plan otomatik
    tutarli = copy.deepcopy(veri)
    for e in tutarli["degerlendirmeler"]:
        if e["guven"] in at.ONERI_VEREN_SINIFLAR:
            e["guven"] = "LOW"
            e["pvquant_baslangic_kaynagi"] = "otomatik_zincir"
    for p in tutarli["kaynak_planlari"]:
        for prm in at.PARAMETRE_BILESEN:
            p[prm] = "otomatik_zincir"
    with _GeciciAtlas(json.dumps(tutarli).encode()):
        dr = at.durum()
        r = at.oneri({"lat": TEMSIL_KONUM["Ege"][0], "lon": TEMSIL_KONUM["Ege"][1]})
    k.append({"ad": "kanit_eksikligi", "gecti": dr["yuklendi"] is True and _hepsi_otomatik(r) and all(v["sebep"] == at.DUSUK_SEBEP for v in r["bilesenler"].values()),
              "kanit": {"yuklendi": dr["yuklendi"], "hata": dr.get("hata"), "plan": r["kaynak_plani"], "sebep": {b: v["sebep"] for b, v in r["bilesenler"].items()}}})
    # çıkışta servis gerçek paketi yeniden yüklüyor mu
    son = at.durum()
    k.append({"ad": "servis_geri_yuklendi", "gecti": son["yuklendi"] is True and son["sha256"] == _ozet(ham) and son["surum"] == at.ATLAS_SURUM, "kanit": {"surum": son["surum"]}})
    return {"kontroller": k, "gecen": sum(1 for x in k if x["gecti"]), "toplam": len(k), "hepsi_gecti": all(x["gecti"] for x in k)}
