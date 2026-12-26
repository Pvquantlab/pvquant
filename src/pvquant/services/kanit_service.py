"""Adaptif Meteoroloji M4 (09.12.2026) — kalıcı meteoroloji KANIT TABANI ve kanıta dayalı bölgesel öneri.

İlkeler: (1) kayıt yalnız AÇIK onayla (kullanıcı «Sonucu kanıt tabanına ekle»); (2) kiracı yalıtımı (RLS; kendi satırları), kiracılar arası
toplulaştırma YALNIZ `anonim_paylasim=true` satırlarla ve kimliksiz (yalnız sayı/metrik); (3) izlenebilirlik: her satır deney kimliği,
rapor özeti (sha256), yazılım sürümü, onay veren; (4) tekrar deneyler güveni şişirmez: öneride santral başına EN YENİ deney sayılır,
aynı rapor özeti ikinci kez yazılmaz; (5) öneri kaynak-SEÇİM doğrulaması (%20 dilim) metriklerinden türetilir, nihai holdout bağımsız kalır;
(6) üstünlük iddiası yok: eşikler muhafazakâr, sağlanmazsa «Kanıt yetersiz — varsayılan kaynak zinciri».
Bölge: Türkiye'nin 7 coğrafi bölgesi, koordinat kutularıyla YAKLAŞIK (il sınırı verisi yok; künye açıkça «yaklaşık» der)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import statistics
import uuid

from sqlalchemy import text

from pvquant.db import sistem_baglami, tenant_baglami

# --- muhafazakâr kanıt eşikleri (belgelenmiş; gevşetme ayrı karar) ---------------------------------------------------
ESIK = {
    "asgari_santral": 3,          # farklı santral (aynı santralın tekrar deneyleri 1 sayılır: en yeni)
    "asgari_deney": 3,            # santral başına en yeni deney → fiilen asgari_santral ile aynı; ileride farklı pencere ayrımı için ayrı tutulur
    "asgari_kapsama": 0.9,        # karşılaştırılan bileşenin kapsaması (her iki planda)
    "asgari_n_dogrulama": 72,     # kaynak-seçim doğrulama diliminde ortak eşik-üstü saat
    "asgari_fark_pt": 1.0,        # medyan WMAPE iyileşmesi (puan) — aday ↔ otomatik, aynı deney içinde eşleştirilmiş
    "asgari_tutarlilik": 0.75,    # deneylerin bu oranında aday daha iyi olmalı
    "azami_pencere_fark_gun": 120, # karşılaştırılabilir doğrulama penceresi uzunluğu farkı (deneyler arası)
    # 17.12.2026 (Tur 1b bulgusu, FABLE_HANDOFF §40): bağımsız HOLDOUT kabul kapısı — aday yalnız doğrulama dilimiyle SEÇİLİR; dokunulmamış son dilim
    # yalnız KABUL içindir (ayar/seçim seti değil). Doğrulamadaki iyileşme holdout'ta da korunmalı; holdout kanıtı eksikse kapalı (fail-closed).
    "holdout_asgari_fark_pt": 0.0,    # medyan (otomatik − aday) holdout WMAPE farkı ≥ 0 (kötüleşme yok)
    "holdout_asgari_tutarlilik": 0.75 # santrallerin bu oranında holdout farkı ≥ 0
}
BOLGELER = ("Marmara", "Ege", "Akdeniz", "İç Anadolu", "Karadeniz", "Doğu Anadolu", "Güneydoğu Anadolu")
VARSAYILAN_MESAJ = "Kanıt yetersiz — varsayılan kaynak zinciri"
# 17.12: meteo_motoru künyesindeki kaynak adları ile plan anahtarları arasındaki takma adlar (web/src/lib/meteoPlan.ts KAYNAK_ESADI ile aynı)
KAYNAK_ESADI = {"era5-cds": "era5", "era5-land": "era5_land", "nasa-power": "nasa_power", "pvgis-sarah3": "pvgis", "nwp-arsiv": "nwp_arsiv", "acik-nwp": "nwp_arsiv"}
# 09.12 dağıtım kararı: rıza GERİ ÇEKME henüz desteklenmediği (kayıt yalnız ekleme) için kiracılar arası toplulaştırma KAPALI — öneri yalnız kiracının
# KENDİ kanıtlarından hesaplanır. Rızalı satırlar yazılmaya devam eder (ileride geri çekme kaydıyla açılabilir). Açmak = kod değişikliği + ayrı yetki.
KIRACILAR_ARASI = False


def bolge_bul(lat: float, lon: float) -> str | None:
    """YAKLAŞIK bölge (koordinat kutuları; sınır illerinde yanılabilir — künyede «yaklaşık»). Türkiye dışı → None."""
    if lat is None or lon is None or not (35.8 <= lat <= 42.2 and 25.6 <= lon <= 44.9):
        return None
    if lat >= 40.6 and lon <= 36.0:
        return "Marmara" if lon <= 31.5 else "Karadeniz"
    if lat >= 39.6 and lon <= 29.8:
        return "Marmara"
    if lat >= 40.0 and 36.0 < lon <= 42.0:
        return "Karadeniz"
    if lon >= 42.0 or (lon >= 39.5 and lat >= 38.5) or (lon >= 37.6 and lat > 38.0):
        return "Doğu Anadolu"
    if lat <= 38.0 and lon >= 36.6:
        return "Güneydoğu Anadolu"
    if lon <= 29.3 and lat < 40.6:
        return "Ege"
    if lat <= 37.6 and 29.3 < lon <= 36.6:
        return "Akdeniz"
    if lat < 39.3 and 29.3 < lon <= 30.8:
        return "Ege"
    return "İç Anadolu"


def mevsim_bul(bas, bit) -> str:
    """Doğrulama penceresinin ORTA ayına göre: Ara–Şub kış, Mar–May ilkbahar, Haz–Ağu yaz, Eyl–Kas sonbahar."""
    b, e = dt.datetime.fromisoformat(str(bas)), dt.datetime.fromisoformat(str(bit))
    orta = (b + (e - b) / 2).month
    return {12: "kış", 1: "kış", 2: "kış", 3: "ilkbahar", 4: "ilkbahar", 5: "ilkbahar", 6: "yaz", 7: "yaz", 8: "yaz"}.get(orta, "sonbahar")


def rapor_ozeti(plant_id, dilimler: dict, plan: dict, dogrulama: dict | None) -> str:
    """Tekilleştirme anahtarı: santral + doğrulama penceresi + plan + doğrulama metrikleri (aynı rapor ikinci kez yazılmaz)."""
    g = json.dumps({"p": str(plant_id), "d": (dilimler or {}).get("dogrulama"), "plan": plan, "m": dogrulama}, sort_keys=True, default=str)
    return hashlib.sha256(g.encode()).hexdigest()


def satirlar_hazirla(tenant_id, plant: dict, rapor: dict, *, deney_id: str, onay_veren: str, anonim_paylasim: bool, yazilim_surumu: str) -> list[dict]:
    """SAF: deney raporundan (uygulanan planlar) kanıt satırları. Kayıt yazmaz."""
    if not rapor or rapor.get("hata") or not rapor.get("dilimler"):
        return []
    d = rapor["dilimler"]
    out = []
    for p in rapor.get("planlar", []):
        if not p.get("uygulandi"):
            continue
        out.append({
            "id": str(uuid.uuid4()), "tenant_id": str(tenant_id), "plant_id": str(plant["id"]), "deney_id": deney_id,
            "rapor_sha256": rapor_ozeti(plant["id"], d, p["plan"], p.get("dogrulama")),
            "bolge": bolge_bul(plant.get("lat"), plant.get("lon")), "il": (plant.get("params_json") or {}).get("il") if isinstance(plant.get("params_json"), dict) else None,
            "lat": plant.get("lat"), "lon": plant.get("lon"), "rakim_m": (plant.get("params_json") or {}).get("rakim_m") if isinstance(plant.get("params_json"), dict) else None,
            "mevsim": mevsim_bul(d["dogrulama"]["bas"], d["dogrulama"]["bit"]),
            "pencere_bas": d["egitim"]["bas"], "pencere_bit": d["holdout"]["bit"], "dogrulama_bas": d["dogrulama"]["bas"], "dogrulama_bit": d["dogrulama"]["bit"],
            "pencere_sinif": (rapor.get("pencere") or {}).get("sinif"),
            "plan": p["plan"], "kaynaklar": p.get("kaynaklar"), "kapsama": p.get("kapsama"),
            "dogrulama": p.get("dogrulama"), "holdout": p.get("holdout"), "kabul": p.get("kabul"),
            "egitim_saat": p.get("egitim_saat"), "n_dogrulama": (p.get("dogrulama") or {}).get("n"),
            "yazilim_surumu": yazilim_surumu, "onay_veren": onay_veren, "anonim_paylasim": bool(anonim_paylasim),
        })
    return out


def kayit_ekle(tenant_id, plant: dict, rapor: dict, *, deney_id: str, onay_veren: str, anonim_paylasim: bool, yazilim_surumu: str) -> dict:
    """Açık onayla kanıt yazar (kiracı bağlamı, RLS). Aynı rapor özeti varsa atlanır (idempotent)."""
    satirlar = satirlar_hazirla(tenant_id, plant, rapor, deney_id=deney_id, onay_veren=onay_veren, anonim_paylasim=anonim_paylasim, yazilim_surumu=yazilim_surumu)
    eklenen, atlanan = 0, 0
    with tenant_baglami(tenant_id) as s:
        for r in satirlar:
            var = s.execute(text("SELECT 1 FROM meteo_deneyleri WHERE plant_id=:p AND rapor_sha256=:h"), {"p": r["plant_id"], "h": r["rapor_sha256"]}).first()
            if var:
                atlanan += 1
                continue
            s.execute(text(
                "INSERT INTO meteo_deneyleri(id, tenant_id, plant_id, deney_id, rapor_sha256, bolge, il, lat, lon, rakim_m, mevsim, pencere_bas, pencere_bit,"
                " dogrulama_bas, dogrulama_bit, pencere_sinif, plan, kaynaklar, kapsama, dogrulama, holdout, kabul, egitim_saat, n_dogrulama, yazilim_surumu,"
                " onay_veren, anonim_paylasim) VALUES (:id, :tenant_id, :plant_id, :deney_id, :rapor_sha256, :bolge, :il, :lat, :lon, :rakim_m, :mevsim,"
                " :pencere_bas, :pencere_bit, :dogrulama_bas, :dogrulama_bit, :pencere_sinif, CAST(:plan AS jsonb), CAST(:kaynaklar AS jsonb), CAST(:kapsama AS jsonb),"
                " CAST(:dogrulama AS jsonb), CAST(:holdout AS jsonb), CAST(:kabul AS jsonb), :egitim_saat, :n_dogrulama, :yazilim_surumu, :onay_veren, :anonim_paylasim)"),
                {**r, "plan": json.dumps(r["plan"]), "kaynaklar": json.dumps(r["kaynaklar"]), "kapsama": json.dumps(r["kapsama"]), "dogrulama": json.dumps(r["dogrulama"]),
                 "holdout": json.dumps(r["holdout"]), "kabul": json.dumps(r["kabul"])})
            eklenen += 1
    return {"eklenen": eklenen, "atlanan_duplike": atlanan, "bolge": satirlar[0]["bolge"] if satirlar else None, "deney_id": deney_id}


def kendi_kanitlari(tenant_id, plant_id) -> list[dict]:
    """Kiracının kendi satırları (izlenebilirlik)."""
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT id, deney_id, created_at, bolge, mevsim, dogrulama_bas, dogrulama_bit, plan, kaynaklar, kapsama, dogrulama, kabul, n_dogrulama, anonim_paylasim,"
                              " yazilim_surumu FROM meteo_deneyleri WHERE plant_id=:p ORDER BY created_at DESC LIMIT 50"), {"p": str(plant_id)}).mappings().all()
    return [dict(r) for r in rows]


def _bolge_satirlari_oku(bolge: str) -> list[dict]:
    """Kiracılar arası: yalnız anonim paylaşıma açık satırlar; kimlik alanları okunmaz (plant_id yalnız tekilleştirme için hash'lenir)."""
    with sistem_baglami() as s:
        rows = s.execute(text("SELECT md5(plant_id::text) AS santral_h, deney_id, created_at, mevsim, dogrulama_bas, dogrulama_bit, plan, kaynaklar, kapsama, dogrulama, holdout, kabul, n_dogrulama"
                              " FROM meteo_deneyleri WHERE bolge=:b AND anonim_paylasim ORDER BY created_at DESC"), {"b": bolge}).mappings().all()
    return [dict(r) for r in rows]


def oneri_hesapla(satirlar: list[dict], bilesen: str = "temp", esik: dict | None = None) -> dict:
    """SAF: kanıt satırlarından (bir bölge) öneri. Her deney içinde 'otomatik' plan (plan[bilesen]=='otomatik') ile aday kaynak planları
    EŞLEŞTİRİLİR: fark = otomatik WMAPE − aday WMAPE (doğrulama dilimi, puan). Santral başına EN YENİ deney (tekrar şişirmez).
    Eşikler sağlanmazsa durum 'kanit_yetersiz'. Hiçbir sıralama/üstünlük metni üretilmez; yalnız sayı + n + tutarlılık."""
    e = {**ESIK, **(esik or {})}
    # santral başına en yeni deney
    en_yeni: dict[str, str] = {}
    for r in sorted(satirlar, key=lambda x: str(x.get("created_at")), reverse=True):
        en_yeni.setdefault(r["santral_h"], r["deney_id"])
    secili = [r for r in satirlar if en_yeni.get(r["santral_h"]) == r["deney_id"]]
    deneyler: dict[str, list[dict]] = {}
    for r in secili:
        deneyler.setdefault(r["deney_id"], []).append(r)
    # pencere karşılaştırılabilirliği: doğrulama uzunlukları
    def _gun(r):
        try:
            return (dt.datetime.fromisoformat(str(r["dogrulama_bit"])) - dt.datetime.fromisoformat(str(r["dogrulama_bas"]))).days
        except Exception:   # noqa: BLE001
            return None
    def _reddedildi(r) -> bool:
        k = r.get("kabul")
        return isinstance(k, dict) and k.get("gecti") is False
    def _kaynaklar_normal(r) -> dict | None:
        """Fiilen kullanılan kaynak kümesi, takma adlar birleştirilmiş (era5-cds ≡ era5 …): duplike plan tespiti için."""
        k = r.get("kaynaklar")
        return {b: KAYNAK_ESADI.get(v, v) for b, v in k.items()} if isinstance(k, dict) and k else None
    adaylar: dict[str, list[tuple[float, str]]] = {}
    holdout_ciftler: dict[str, list[tuple[float, str]]] = {}   # 17.12: yalnız KABUL için; seçimde kullanılmaz
    gunler = []
    dislanan = {"reddedilen_santral": 0, "reddedilen_plan": 0, "duplike_plan": 0, "holdout_eksik": 0}
    uygun_santraller: set[str] = set()
    for did, rows in deneyler.items():
        oto = next((r for r in rows if (r["plan"] or {}).get(bilesen) == "otomatik" and (r.get("dogrulama") or {}).get("wmape_pct") is not None), None)
        if oto is None:
            continue
        if _reddedildi(oto):            # 17.12: otomatik planı Mod B kapısından geçmeyen santral kanıta girmez (paydalar dâhil)
            dislanan["reddedilen_santral"] += 1
            continue
        uygun_santraller.add(oto["santral_h"])
        g = _gun(oto)
        if g is not None:
            gunler.append(g)
        for r in rows:
            k = (r["plan"] or {}).get(bilesen)
            if k in (None, "otomatik"):
                continue
            if _reddedildi(r):
                dislanan["reddedilen_plan"] += 1
                continue
            if _kaynaklar_normal(r) is not None and _kaynaklar_normal(r) == _kaynaklar_normal(oto):   # 17.12: fiilen aynı kaynak kümesi → sahte kanıt üretmez
                dislanan["duplike_plan"] += 1
                continue
            m, mo = r.get("dogrulama") or {}, oto.get("dogrulama") or {}
            kap, kapo = (r.get("kapsama") or {}).get(bilesen), (oto.get("kapsama") or {}).get(bilesen)
            if m.get("wmape_pct") is None or (m.get("n") or 0) < e["asgari_n_dogrulama"] or (mo.get("n") or 0) < e["asgari_n_dogrulama"]:
                continue
            if kap is None or kapo is None or kap < e["asgari_kapsama"] or kapo < e["asgari_kapsama"]:
                continue
            adaylar.setdefault(k, []).append((float(mo["wmape_pct"]) - float(m["wmape_pct"]), r["santral_h"]))
            h, ho = r.get("holdout") or {}, oto.get("holdout") or {}
            if h.get("wmape_pct") is not None and ho.get("wmape_pct") is not None and (h.get("n") or 0) >= e["asgari_n_dogrulama"] and (ho.get("n") or 0) >= e["asgari_n_dogrulama"]:
                holdout_ciftler.setdefault(k, []).append((float(ho["wmape_pct"]) - float(h["wmape_pct"]), r["santral_h"]))
            else:
                dislanan["holdout_eksik"] += 1
    out = {"durum": "kanit_yetersiz", "mesaj": VARSAYILAN_MESAJ, "bilesen": bilesen, "n_deney": len(deneyler), "n_santral": len(uygun_santraller),
           "n_santral_toplam": len(en_yeni), "dislanan": dislanan, "esik": e, "adaylar": {}}
    if gunler and (max(gunler) - min(gunler)) > e["azami_pencere_fark_gun"]:
        out["not"] = "doğrulama pencereleri karşılaştırılabilir uzunlukta değil"
    for k, ciftler in adaylar.items():
        santral_sayisi = len({s for _, s in ciftler})
        farklar = [f for f, _ in ciftler]
        tutar = sum(1 for f in farklar if f > 0) / len(farklar)
        med = statistics.median(farklar)
        dogrulama_yeterli = bool(santral_sayisi >= e["asgari_santral"] and len(farklar) >= e["asgari_deney"] and med >= e["asgari_fark_pt"] and tutar >= e["asgari_tutarlilik"]
                                 and "not" not in out)
        # 17.12: bağımsız holdout KABULÜ — kapalı varsayılan (holdout kanıtı yoksa/eksikse yeterli olamaz)
        hc = holdout_ciftler.get(k, [])
        h_santral = len({s for _, s in hc}); h_farklar = [f for f, _ in hc]
        h_med = (statistics.median(h_farklar) if h_farklar else None)
        h_tutar = (sum(1 for f in h_farklar if f >= 0) / len(h_farklar) if h_farklar else None)
        holdout_yeterli = bool(h_farklar and h_santral >= e["asgari_santral"] and h_med >= e["holdout_asgari_fark_pt"] and h_tutar >= e["holdout_asgari_tutarlilik"])
        red = None
        if dogrulama_yeterli and not holdout_yeterli:
            red = ("holdout kanıtı eksik" if not h_farklar or h_santral < e["asgari_santral"] else "holdout'ta iyileşme korunmadı")
        out["adaylar"][k] = {"n_santral": santral_sayisi, "n_deney": len(farklar), "medyan_fark_pt": round(med, 2), "tutarlilik": round(tutar, 2),
                             "dogrulama_yeterli": dogrulama_yeterli,
                             "holdout_n_santral": h_santral, "holdout_medyan_fark_pt": (round(h_med, 2) if h_med is not None else None),
                             "holdout_tutarlilik": (round(h_tutar, 2) if h_tutar is not None else None), "holdout_yeterli": holdout_yeterli,
                             "red_sebebi": red, "yeterli": bool(dogrulama_yeterli and holdout_yeterli)}
    yeterli = [k for k, v in out["adaylar"].items() if v["yeterli"]]
    if yeterli:
        k = max(yeterli, key=lambda x: out["adaylar"][x]["medyan_fark_pt"])   # seçim yalnız doğrulama dilimiyle; holdout yalnız kabul
        v = out["adaylar"][k]
        out.update(durum="oneri", aday=k, mesaj=(f"Bu bölgede {v['n_santral']} santral / {v['n_deney']} deneyde {bilesen} kaynağı «{k}», otomatik seçime göre kaynak-seçim "
                                                 f"doğrulamasında medyan {v['medyan_fark_pt']:.1f} puan daha düşük WMAPE verdi (tutarlılık %{v['tutarlilik']*100:.0f}); "
                                                 f"dokunulmamış holdout bunu korudu (medyan {v['holdout_medyan_fark_pt']:+.1f} puan, tutarlılık %{v['holdout_tutarlilik']*100:.0f}). "
                                                 "Bu bir gözlemdir, üstünlük iddiası değildir; otomatik varsayılan değişmez."))
    return out


def _kiraci_bolge_satirlari_oku(tenant_id, bolge: str) -> list[dict]:
    """Kiracının kendi satırları (RLS), bölgeye göre; `oneri_hesapla` şekliyle (santral kimliği md5)."""
    with tenant_baglami(tenant_id) as s:
        rows = s.execute(text("SELECT md5(plant_id::text) AS santral_h, deney_id, created_at, mevsim, dogrulama_bas, dogrulama_bit, plan, kaynaklar, kapsama, dogrulama, holdout, kabul, n_dogrulama"
                              " FROM meteo_deneyleri WHERE bolge=:b ORDER BY created_at DESC"), {"b": bolge}).mappings().all()
    return [dict(r) for r in rows]


def oneri(plant: dict, bilesen: str = "temp", tenant_id=None) -> dict:
    """Santralın (yaklaşık) bölgesi için öneri. KIRACILAR_ARASI=False iken yalnız kiracının kendi kanıtları (rıza geri çekme desteklenene kadar);
    True iken anonim paylaşılan satırlar. Bölge yoksa kanıt yetersiz."""
    b = bolge_bul(plant.get("lat"), plant.get("lon"))
    kapsam = "anonim paylaşıma açık kanıtlar (kiracılar arası, kimliksiz)" if KIRACILAR_ARASI else "yalnız bu hesabın kanıtları (kiracılar arası toplulaştırma, rıza geri çekme desteklenene kadar kapalı)"
    if not b:
        return {"durum": "kanit_yetersiz", "mesaj": VARSAYILAN_MESAJ, "bolge": None, "bilesen": bilesen, "n_deney": 0, "n_santral": 0, "adaylar": {}, "esik": ESIK, "kapsam": kapsam}
    satirlar = _bolge_satirlari_oku(b) if KIRACILAR_ARASI else (_kiraci_bolge_satirlari_oku(tenant_id, b) if tenant_id else [])
    r = oneri_hesapla(satirlar, bilesen)
    r["bolge"] = b
    r["bolge_notu"] = "bölge koordinat kutularıyla yaklaşık belirlenir"
    r["kapsam"] = kapsam
    return r
