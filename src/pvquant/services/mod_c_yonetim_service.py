"""T5-I (21.12.2026) — Mod C yönetim ekranının SALT OKUNUR servis katmanı.

Tek iş: bir santral için «müşteriye fiilen ne sunuluyor, gölgede ne çalışıyor, kanıt ne durumda, hangi engeller açık» sorusunu mevcut
kayıtlardan ve mevcut karar işlevlerinden derlemek. Hiçbir tabloya YAZMAZ; bayrak, onay kaydı, model ya da ayar DEĞİŞTİRMEZ; yazma ucu yoktur.

Üç ayrı şey ayrı tutulur (birbirinin yerine geçmez):
  1. ÖN KONTROL        — bu modülün `on_kontrol` listesi: kanıt, metrik, model güncelliği, onay kaydı, kalibrasyon bağı, genel anahtar.
  2. ÇALIŞMA ZAMANI    — `mod_c_bekcisi.on_karar` ön hükmü gösterilir; nihai karar her tahminde `ml_artefakti_sec`'te verilir (dosya yükleme ve
                          kod uyumu yalnız orada denetlenir — ön kontrol bunu GARANTİ ETMEZ).
  3. KULLANICI ONAYI   — sahibin açık kararı: `mod_c_aktivasyon` kaydı (bu ekrandan yazılamaz) ve genel anahtar (ortam ayarı).
30 farklı gün eşleşmiş gözlem tek başına izin DEĞİLDİR; `izin` alanı bu serviste her zaman False'tur.

Kıyas sayıları deney yolundan (`services.degerlendirme`: ortak koşu seçimi, ortak saat kümesi) gelir; eşikler `golge_service.GOLGE_ESIKLER`
(değişmedi). Dosya yolu, sır ve ham model dökümü çıktıya GİRMEZ (artefakt yolu hiç okunmaz; kimlik yalnız kısa özet)."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import text

from pvquant.services import mod_c_aktivasyon_service as ms
from pvquant.services import mod_c_bekcisi as mb
from pvquant.zaman import PIYASA_TZ

SURUM = "t5-i-1"
PENCERE_GUN = 30                # golge_meta_service.GOLGE_META_PENCERE_GUN ile aynı protokol penceresi
KANIT_KOVASI = "00-24"          # gölge kıyas kovası (golge_service.GOLGE_KOVALAR ilk kova)
YAYIN_ESKI_SAAT = 36            # web modEtiketi.TAZE_SAAT ile aynı
MODLAR = ("A", "B", "C")
GERI_DONUS_METNI = {
    mb.GERI_DUSUS_KAPALI: "Mod C genel anahtarı kapalı",
    mb.GERI_DUSUS_YOK: "Kullanılabilir hibrit model kaydı yok",
    mb.GERI_DUSUS_ONAYSIZ: "Santral onayı bu model sürümüne ait değil",
    mb.GERI_DUSUS_UYUMSUZ: "Hibrit model yazılım sürümüyle uyumsuz",
    mb.GERI_DUSUS_SANTRAL_ONAYSIZ: "Bu santral için açık onay kaydı yok",
    mb.GERI_DUSUS_KALIBRASYON_UYUMSUZ: "Hibrit model etkin kalibrasyona bağlı değil",
    "hibrit_basarisiz": "Hibrit model tahmin üretemedi",
}
MALIYET_UYARISI = ("Varsayımsal karşılaştırmadır: her modun tahmini program olsaydı hesaplanan dengesizlik maliyeti. "
                   "Resmî uzlaştırma ya da fatura değildir.")
AKTIVASYON_NOTU = ("Bu ekran yalnız gösterir. Mod C'nin müşteriye sunulması sahibin ayrı ve açık kararıdır; 30 gün gözlem tek başına izin "
                   "vermez. Buradan onay kaydı yazılamaz, anahtar değiştirilemez, otomatik geçiş yoktur.")


def _iso(t) -> str | None:
    if t is None:
        return None
    t = pd.Timestamp(t)
    return (t.tz_convert("UTC") if t.tzinfo else t.tz_localize("UTC")).isoformat()


def _sayi(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def _yz(v, hane: int = 1, isaret: bool = False) -> str:
    """Yüzde yazımı (panel kuralı): «%» önek, işaret ondan önce, ondalık virgül — «−%8,4», «+%2,1», «%80»."""
    n = round(abs(float(v)), hane)
    on = "\u2212" if v < 0 and n != 0 else "+" if isaret and v > 0 and n != 0 else ""
    return f"{on}%{n:.{hane}f}".replace(".", ",")


def _tl(v) -> str:
    n = round(abs(float(v)))
    return ("\u2212" if v < 0 and n else "+" if v > 0 and n else "") + f"{n:,}".replace(",", ".") + " TL"


def geri_donus_metni(kod: str | None) -> str | None:
    """Geri dönüş (B'ye düşüş) kodunun ekran metni; bilinmeyen kod uydurulmaz, olduğu gibi adlandırılır."""
    if not kod:
        return None
    return GERI_DONUS_METNI.get(str(kod), "Kayıtlı geri dönüş nedeni: " + str(kod).replace("_", " "))


def kanit_penceresi(simdi, tz: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Kanıt penceresi: santralin yerel takvimiyle TAMAMLANMIŞ son 30 gün — [bugün 00:00 − 30 gün, bugün 00:00). İçinde bulunulan (yarım)
    gün pencereye girmez; yoksa her sabah «bugün eksik» görünürdü."""
    # T5-Ek3 (21.12.2026, bağımsız inceleme): sınırlar YEREL takvimde seçilir ve ayrı ayrı UTC'ye çevrilir. Eski «bugün 00:00 − 720 saat»
    # yaz saati geçen bölgelerde yanlış sınır veriyordu (Europe/Berlin 10 Nisan → 10 Mart 23:00, 31 takvim günü; 10 Kasım → 11 Ekim 01:00).
    # Başlangıç dâhil, bitiş (bugün 00:00) hariç: önceki günün son saati ve bugünün ilk saati dışarıda kalır.
    bit_yerel = pd.Timestamp(simdi).tz_convert(tz).normalize()
    bas_yerel = (bit_yerel.tz_localize(None) - pd.Timedelta(days=PENCERE_GUN)).tz_localize(tz)
    return bas_yerel.tz_convert("UTC"), bit_yerel.tz_convert("UTC")


# ---- SAF: derlenmiş girdiden durum ---------------------------------------------------------------------------------------------------------
def _kanit(g: dict) -> dict:
    bas, bit = pd.Timestamp(g["pencere"]["bas"]), pd.Timestamp(g["pencere"]["bit"])
    tz = g["plant"].get("tz") or PIYASA_TZ
    takvim = [d.date().isoformat() for d in pd.date_range(bas.tz_convert(tz).normalize(), (bit - pd.Timedelta(seconds=1)).tz_convert(tz).normalize(), freq="D")]
    # T5-Ek3: yalnız pencere içindeki farklı yerel günler sayılır (bugünün tarihi ve pencere öncesi gün dışarıda; tekrar ikinci kez sayılmaz)
    gunler = sorted(set(g.get("eslesmis_gunler") or []) & set(takvim))
    kiyas = g.get("kiyas") or {}
    kova = ((kiyas.get("kovalar") or {}).get(KANIT_KOVASI) or {})
    uclu = kova.get("uclu") or {}
    secim = kiyas.get("secim") or {}
    eksik_mod = [m for m in MODLAR if m not in (kova.get("mevcut_modlar") or [])]
    out = {"pencere": {"bas": _iso(bas), "bit": _iso(bit), "gun": len(takvim), "takvim": f"santral yerel günü ({tz}); başlangıç dâhil, bitiş hariç"},
           "kova": KANIT_KOVASI, "asgari_gun": PENCERE_GUN,
           "gecerli_gun": len(gunler), "eksik_gunler": [d for d in takvim if d not in gunler], "eslesmis_saat": (uclu.get("n") if uclu.get("durum") != "yok" else 0),
           "yinelenen": {"tekrar_grubu": int(secim.get("tekrar_grubu") or 0), "celiskili_saat": len(secim.get("celiskili") or []),
                         "olcum_celiskili_saat": len(secim.get("gercek_celiskili_saat") or []), "not": "yinelenen satır günü ikinci kez saymaz"},
           "uc_mod_var": not eksik_mod, "eksik_mod": eksik_mod, "durum": "var" if gunler else "yok", "neden": None}
    if g.get("kiyas_hata"):
        out.update(durum="hesaplanamadi", neden="Karşılaştırma hesaplanamadı")
    elif not kiyas.get("kovalar"):
        out["neden"] = "Bu dönemde paralel tahmin kaydı yok"
    elif eksik_mod:
        out["neden"] = "Paralel tahminde " + ", ".join(f"Mod {m}" for m in eksik_mod) + " tahmini yok; iki modun sonucu üç mod sonucu sayılmaz"
    elif not gunler:
        out["neden"] = "Üç modun da tahmini ve ölçümü olan gündüz saati yok"
    return out


def _metrikler(g: dict) -> dict:
    kiyas = g.get("kiyas") or {}
    if g.get("kiyas_hata"):
        return {"durum": "hesaplanamadi", "neden": "Karşılaştırma hesaplanamadı", "kovalar": {}}
    out = {"durum": "yok", "neden": None, "kovalar": {}, "uyari": "Ölçümdür; üstünlük, kabul ya da aktivasyon kararı değildir.",
           "birimler": {"wmape": "%", "sapma": "% (tahmin − gerçekleşen)", "bant_genisligi": "kW", "kapsama": "%"}}
    for ad, blok in sorted((kiyas.get("kovalar") or {}).items()):
        u = blok.get("uclu") or {}
        if u.get("durum") == "yok" or not u.get("n"):
            out["kovalar"][ad] = {"durum": "yok", "neden": "Üç modun ortak ölçülmüş gündüz saati yok; iki modun sonucu üç mod sonucu sayılmaz", "mevcut_modlar": blok.get("mevcut_modlar") or []}
            continue
        bant = (u.get("bant") or {})
        out["kovalar"][ad] = {"durum": "var", "n": u["n"], "gun": u.get("gun"), "kapsam_pct": _sayi(u.get("kapsam_pct")),
                              "mod": {m: {"wmape_pct": _sayi(v.get("wmape_pct")), "sapma_pct": _sayi(v.get("sapma_pct")), "nmae_pct": _sayi(v.get("nmae_pct")),
                                          "fark_pt": _sayi(v.get("fark_pt"))} for m, v in (u.get("mod") or {}).items()},
                              "bant": {"n": int(bant.get("n_bant") or 0),
                                       "mod": {m: {"picp80_pct": _sayi(v.get("picp80_pct")), "genislik_kw": _sayi(v.get("genislik_kw"))} for m, v in (bant.get("mod") or {}).items()}}}
        out["durum"] = "var"
    if out["durum"] == "yok":
        out["neden"] = "Üç modun ortak ölçülmüş saati yok"
    return out


def _maliyet(g: dict) -> dict:
    m = g.get("maliyet")
    if g.get("maliyet_hata") or m is None:
        return {"durum": "hesaplanamadi" if g.get("maliyet_hata") else "yok", "neden": ("Dengesizlik maliyeti karşılaştırması hesaplanamadı" if g.get("maliyet_hata") else "Dengesizlik maliyeti karşılaştırması için veri yok")}
    u = m.get("uclu") or {}
    if u.get("durum") == "yok" or not u.get("saat"):
        return {"durum": "yok", "neden": "Üç modun ortak, fiyatı ve kuralı bilinen saati yok", "uyari": MALIYET_UYARISI}
    tl = {k: _sayi((v or {}).get("tl")) for k, v in (u.get("mod") or {}).items()}
    # T5-Ek2 (21.12.2026, bağımsız inceleme): tek işaret kuralı — motorun referans farkı (B − aday; artı = adayın varsayımsal maliyeti B'den
    # DÜŞÜK). Eski «aday − B» anahtarları (A-B, C-B) kaldırıldı; ters anlamla yeniden kullanılmaz. Eksik tutar None kalır (0 ile karışmaz).
    def _fark(a):
        v = _sayi(((u.get("mod") or {}).get(a) or {}).get("fark_tl"))
        if v is None and tl.get(a) is not None and tl.get("B") is not None:
            v = tl["B"] - tl[a]
        return v
    fark = {f"B-{a}": _fark(a) for a in ("A", "C")}
    return {"durum": "var", "saat": u.get("saat"), "gun": u.get("gun"), "gun_takvimi": f"piyasa günü ({PIYASA_TZ})", "mod_tl": tl, "fark_tl": fark,
            "fark_tanimi": "B − aday", "birim": "TL (dengesizlik maliyeti farkı, Mod B eksi aday; artı = aday B'den ucuz)",
            "kupst": m.get("kupst"), "uyari": MALIYET_UYARISI, "karar": (m.get("karar") or {}).get("durum")}


def _model(g: dict, simdi: pd.Timestamp) -> dict:
    art = g.get("artefaktlar") or []
    aktif = next((x for x in art if x.get("active")), None)
    bekleyen = [x for x in art if x.get("onay_durumu") == "aday"]
    sec = aktif or (bekleyen[0] if bekleyen else None)
    if sec is None:
        return {"var": False, "etkin": False, "bekleyen_aday": 0, "neden": "Hibrit model kaydı yok"}
    yas = None
    if sec.get("created_at"):
        yas = max(0, int((simdi - pd.Timestamp(sec["created_at"]).tz_convert("UTC")).total_seconds() // 86400))
    from pvquant.services.mod_c_izleme_service import ARTEFAKT_YAS_UYARI_GUN
    return {"var": True, "etkin": aktif is not None, "surum": sec.get("surum"), "kimlik": (str(sec.get("artefakt_sha16") or "")[:8] or None),
            "olusturma": _iso(sec.get("created_at")), "yas_gun": yas, "yas_siniri_gun": ARTEFAKT_YAS_UYARI_GUN,
            "guncel": (None if yas is None else yas <= ARTEFAKT_YAS_UYARI_GUN), "onay_durumu": sec.get("onay_durumu"), "bekleyen_aday": len(bekleyen),
            "bagli_kalibrasyon_var": bool(sec.get("kalibrasyon_id")), "_sha16": sec.get("artefakt_sha16"), "_kalibrasyon_id": sec.get("kalibrasyon_id"), "_aktif": aktif is not None}


def durum_saf(g: dict) -> dict:
    """SAF: `girdi_topla` çıktısından ekran durumu. İç alanlar (_ ile başlayan) dışarı verilmez; dosya yolu / sır / ham döküm yoktur."""
    simdi = pd.Timestamp(g["simdi"]).tz_convert("UTC")
    p = g["plant"]
    yayin = g.get("yayin")
    sunulan = {"mod": None, "kosu_zamani": None, "durum": "yok", "geri_donus": None}
    if yayin and yayin.get("run_at") is not None:
        yas = (simdi - pd.Timestamp(yayin["run_at"]).tz_convert("UTC")).total_seconds() / 3600.0
        sunulan = {"mod": (yayin.get("mode") if yayin.get("mode") in MODLAR else None), "kosu_zamani": _iso(yayin["run_at"]),
                   "durum": "eski" if yas > YAYIN_ESKI_SAAT else "var", "yas_saat": round(yas, 1),
                   "geri_donus": ({"kod": yayin["geri_dusus"], "metin": geri_donus_metni(yayin["geri_dusus"])} if yayin.get("geri_dusus") else None)}
    gm = g.get("golge_meta") or {}
    golge = {"durum": gm.get("durum") or "yok", "son_kosu": gm.get("son_kosu"), "modlar": list(gm.get("modlar") or []),
             "pencere_gun": (gm.get("pencere") or {}).get("gun"), "listede": gm.get("listede")}
    model = _model(g, simdi)
    akt = g.get("aktivasyon") or {"etkin": False, "onayli": frozenset()}
    onay = g.get("son_onay")
    kal_id = g.get("aktif_kalibrasyon_id")
    bag = None if not model["var"] else (bool(kal_id) and mb.kalibrasyon_bagi_uyumlu(model.get("_kalibrasyon_id"), kal_id) and bool(model.get("_kalibrasyon_id")))
    mod, neden = mb.on_karar(akt, model.get("_sha16") if model.get("_aktif") else None, onay, artefakt_var=bool(model.get("_aktif")),
                             bagli_kalibrasyon_id=model.get("_kalibrasyon_id"), aktif_kalibrasyon_id=kal_id)
    if mod == "C" and not kal_id:
        mod, neden = "B", mb.GERI_DUSUS_KALIBRASYON_UYUMSUZ          # etkin Mod B kalibrasyonu yoksa C sunulamaz (fail-closed; mod_c_aktivasyon_service ile aynı kural)
    onay_durum = "yok" if not onay else ("acik" if str(onay.get("durum", "")).lower() == "acik" else "kapali")
    onay_eslesme = None
    if onay_durum == "acik" and model["var"]:
        onay_eslesme = bool(model.get("_sha16")) and str(onay.get("artefakt_sha16") or "").lower() == str(model.get("_sha16") or "").lower()
    out = {
        "surum": SURUM, "salt_okunur": True, "zaman": _iso(simdi),
        "santral": {"id": str(p["id"]), "ad": p.get("name"), "kurulu_guc_kwp": _sayi(p.get("capacity_kwp")), "saat_dilimi": p.get("tz")},
        "sunulan": sunulan, "golge": golge,
        "veri": {"son_olcum": _iso(g.get("son_olcum")), "son_basarili_golge": golge["son_kosu"]},
        "kanit": _kanit(g), "metrikler": _metrikler(g), "maliyet": _maliyet(g),
        "model": {k: v for k, v in model.items() if not k.startswith("_")},
        "kalibrasyon": {"etkin_var": bool(kal_id), "bag_uyumlu": bag},
        "anahtarlar": {"mod_c_musteri": bool(akt.get("etkin")), "mod_c_golge": bool((g.get("golge_aktivasyon") or {}).get("etkin")),
                       "onayli_liste_dolu": bool(akt.get("onayli"))},
        "santral_onayi": {"durum": onay_durum, "tarih": (onay or {}).get("created_at"), "model_eslesiyor": onay_eslesme},
        "bekci_on_hukmu": {"mod": mod, "geri_donus": ({"kod": neden, "metin": geri_donus_metni(neden)} if neden else None),
                           "not": "Ön hükümdür: model dosyasının yüklenmesi ve yazılımla uyumu yalnız tahmin anında denetlenir."},
        "aktivasyon": {"bu_ekrandan": False, "izin": False, "not": AKTIVASYON_NOTU},
    }
    out["on_kontrol"] = on_kontrol_saf(out, g.get("esikler") or {})
    out["engeller"] = [{"kod": a["kod"], "tur": a["tur"], "metin": a["aciklama"]} for a in out["on_kontrol"]["adimlar"] if a["durum"] != "gecti"]
    out["geri_donus_gerekcesi"] = (sunulan["geri_donus"] or out["bekci_on_hukmu"]["geri_donus"])
    return out


def _adim(kod: str, tur: str, ad: str, durum: str, deger: str | None, aciklama: str) -> dict:
    return {"kod": kod, "tur": tur, "ad": ad, "durum": durum, "deger": deger, "aciklama": aciklama}


def on_kontrol_saf(d: dict, esikler: dict) -> dict:
    """SAF: aktivasyon ÖN kontrolü — sekiz adım, her biri gecti | kaldi | bilinmiyor. Tümü geçse bile `izin` False: ön kontrol, çalışma zamanı
    kararı ve kullanıcı onayı ayrı şeylerdir. Eksik veri «geçti» sayılmaz (bilinmiyor)."""
    k, a = d["kanit"], []
    n, asgari = k["gecerli_gun"], k["asgari_gun"]
    a.append(_adim("kanit_gun", "kanit", "Eşleşmiş gözlem günü", ("bilinmiyor" if k["durum"] == "hesaplanamadi" else "gecti" if n >= asgari else "kaldi"), f"{n} / {asgari}",
                   (k["neden"] or (f"Üç modun da ölçülmüş olduğu {n} farklı gün var; en az {asgari} gün gerekir." if n < asgari
                                   else f"{n} farklı gün eşleşti. Bu şart tek başına izin vermez."))))
    eksik = len(k["eksik_gunler"])
    a.append(_adim("eksik_gozlem", "kanit", "Eksik gözlem günü", ("bilinmiyor" if k["durum"] == "hesaplanamadi" else "gecti" if eksik == 0 else "kaldi"),
                   f"{eksik} gün", ("Son 30 günün her gününde eşleşmiş gözlem var." if eksik == 0 else
                                    f"Son {k['pencere']['gun']} günün {eksik} gününde üç modun ortak ölçülmüş saati yok; eksik gün başarı sayılmaz.")))
    yin = k["yinelenen"]
    cel = yin["celiskili_saat"] + yin["olcum_celiskili_saat"]
    a.append(_adim("yinelenen_gun", "kanit", "Yinelenen ve çelişkili kayıt", ("bilinmiyor" if k["durum"] == "hesaplanamadi" else "gecti" if cel == 0 else "kaldi"),
                   f"{yin['tekrar_grubu']} yinelenen, {cel} çelişkili",
                   ("Yinelenen kayıt bir kez sayıldı; çelişen kayıt yok." if cel == 0 else f"{cel} saatte aynı tahmin ya da ölçüm için çelişen kayıt var; bu saatler karşılaştırmaya girmedi.")))
    # metrik: mevcut gölge eşikleri (golge_service.GOLGE_ESIKLER) — C'nin üç mod ortak saatlerindeki sonucu
    kova = (d["metrikler"].get("kovalar") or {}).get(KANIT_KOVASI) or {}
    c = (kova.get("mod") or {}).get("C") or {}
    cb = ((kova.get("bant") or {}).get("mod") or {}).get("C") or {}
    w, s, pc = c.get("wmape_pct"), c.get("sapma_pct"), cb.get("picp80_pct")
    if not esikler or w is None or s is None:
        a.append(_adim("metrik", "metrik", "Mod C ölçütleri", "bilinmiyor", None, "Mod C için üç mod ortak saatlerinde ölçülmüş sonuç yok; ölçülmemiş sonuç başarı sayılmaz."))
    else:
        kalan = []
        if w > esikler["wmape_tavan"]:
            kalan.append(f"hata {_yz(w)}, sınır {_yz(esikler['wmape_tavan'], 0)}")
        if abs(s) > esikler["sapma_tavan"]:
            kalan.append(f"sapma {_yz(s, 1, True)}, sınır ±{_yz(esikler['sapma_tavan'], 0)}")
        if pc is None:
            kalan.append("iyimser–kötümser aralığın kapsaması ölçülemedi")
        elif not (esikler["picp80_alt"] <= pc <= esikler["picp80_ust"]):
            kalan.append(f"aralık içinde kalan {_yz(pc, 0)}, hedef {_yz(esikler['picp80_alt'], 0)}–{_yz(esikler['picp80_ust'], 0)}")
        a.append(_adim("metrik", "metrik", "Mod C ölçütleri", "kaldi" if kalan else "gecti", f"hata {_yz(w)} · sapma {_yz(s, 1, True)}" + (f" · aralık içinde {_yz(pc, 0)}" if pc is not None else ""),
                       ("Mod C mevcut değerlendirme eşiklerinin içinde." if not kalan else "Mod C eşik dışında: " + "; ".join(kalan) + ".")))
    m = d["model"]
    if not m["var"] or not m.get("etkin"):
        a.append(_adim("model", "model", "Hibrit model", "kaldi", None, (m.get("neden") or ("Onay bekleyen model var; etkin model yok." if m.get("bekleyen_aday") else "Etkin hibrit model yok."))))
    elif m.get("guncel") is False:
        a.append(_adim("model", "model", "Hibrit model", "kaldi", f"{m['yas_gun']} gün", f"Etkin model {m['yas_gun']} günlük; {m['yas_siniri_gun']} günden eski model güncel sayılmaz."))
    else:
        a.append(_adim("model", "model", "Hibrit model", "gecti" if m.get("guncel") else "bilinmiyor", (f"{m['yas_gun']} gün" if m.get("yas_gun") is not None else None),
                       "Etkin model güncel. Dosyanın yüklenmesi ve yazılımla uyumu tahmin anında ayrıca denetlenir."))
    o = d["santral_onayi"]
    if o["durum"] != "acik":
        a.append(_adim("santral_onayi", "onay", "Santral onayı", "kaldi", ("kayıt yok" if o["durum"] == "yok" else "kapalı"),
                       "Bu santral için açık onay kaydı yok. Onay sahibin ayrı adımıdır; bu ekrandan verilemez."))
    elif o["model_eslesiyor"] is not True:
        a.append(_adim("santral_onayi", "onay", "Santral onayı", "kaldi", "başka modele ait", "Açık onay kaydı şu anki model sürümüne ait değil; model değişince onay yeniden gerekir."))
    else:
        a.append(_adim("santral_onayi", "onay", "Santral onayı", "gecti", "açık", "Bu model sürümü için açık onay kaydı var."))
    kb = d["kalibrasyon"]
    if not kb["etkin_var"]:
        a.append(_adim("kalibrasyon_bagi", "kalibrasyon", "Kalibrasyon bağı", "kaldi", None, "Etkin kalibrasyon yok; hibrit model sunulamaz."))
    elif kb["bag_uyumlu"] is not True:
        a.append(_adim("kalibrasyon_bagi", "kalibrasyon", "Kalibrasyon bağı", "kaldi" if m["var"] else "bilinmiyor", None,
                       ("Hibrit model şu an etkin olan kalibrasyonla eğitilmemiş; kalibrasyon değiştiyse model yeniden eğitilmelidir." if m["var"] else "Model olmadığı için bağ denetlenemedi.")))
    else:
        a.append(_adim("kalibrasyon_bagi", "kalibrasyon", "Kalibrasyon bağı", "gecti", None, "Hibrit model etkin kalibrasyona bağlı."))
    an = d["anahtarlar"]["mod_c_musteri"]
    a.append(_adim("genel_anahtar", "anahtar", "Genel anahtar", "gecti" if an else "kaldi", "açık" if an else "kapalı",
                   ("Mod C genel anahtarı açık." if an else "Mod C genel anahtarı kapalı; kapalıyken hiçbir santralde Mod C sunulmaz. Anahtar bu ekrandan değiştirilemez.")))
    kalan = [x["kod"] for x in a if x["durum"] == "kaldi"]
    bilinmeyen = [x["kod"] for x in a if x["durum"] == "bilinmiyor"]
    return {"adimlar": a, "sonuc": ("engel_var" if kalan else "belirsiz" if bilinmeyen else "on_kosullar_tamam"), "kalan": kalan, "bilinmeyen": bilinmeyen,
            "izin": False, "yazma": "yok",
            "ayrim": {"on_kontrol": "Bu liste: kayıtlardan okunan ön şartlar.",
                      "calisma_zamani": "Her tahminde ayrıca verilen karar; model dosyası ve yazılım uyumu yalnız orada denetlenir.",
                      "kullanici_onayi": "Sahibin açık kararı: santral onay kaydı ve genel anahtar. Bu ekrandan verilemez."},
            "not": ("Ön şartların tümü karşılansa da bu ekran aktivasyon yapmaz; 30 gün gözlem tek başına izin değildir." if not kalan and not bilinmeyen
                    else "Açık engeller giderilmeden Mod C sunulmaz.")}


def donus_provasi_saf(d: dict, g: dict) -> dict:
    """SAF: «B'ye dönüş provası» — hiçbir kayıt yazılmadan, mevcut karar işlevi (`mod_c_bekcisi.on_karar`) varsayımsal girdilerle çağrılır.
    Her yol için: o adım atılsaydı bir sonraki tahminde hangi mod sunulurdu ve hangi gerekçe kaydedilirdi."""
    akt = g.get("aktivasyon") or {"etkin": False, "onayli": frozenset()}
    m = _model(g, pd.Timestamp(g["simdi"]).tz_convert("UTC"))
    sha = m.get("_sha16") if m.get("_aktif") else None
    kal = g.get("aktif_kalibrasyon_id")
    onay = g.get("son_onay")
    ortak = {"artefakt_var": bool(m.get("_aktif")), "bagli_kalibrasyon_id": m.get("_kalibrasyon_id"), "aktif_kalibrasyon_id": kal}

    def _yol(kod: str, ad: str, aciklama: str, *, aktivasyon=akt, onay_=onay, **degisen) -> dict:
        mod, neden = mb.on_karar(aktivasyon, sha, onay_, **{**ortak, **degisen})
        return {"kod": kod, "ad": ad, "aciklama": aciklama, "sonuc_modu": mod, "geri_donus": ({"kod": neden, "metin": geri_donus_metni(neden)} if neden else None),
                "b_ye_doner": mod == "B"}
    yollar = [
        _yol("santral_onayi_kapat", "Santral onayını kapatma", "Santral için «kapalı» onay kaydı eklenirse (yalnız ekleme; eski kayıtlar durur).",
             onay_={"durum": "kapali", "artefakt_sha16": None}),
        _yol("genel_anahtar_kapat", "Genel anahtarı kapatma", "Mod C genel anahtarı kapatılırsa (bütün santraller).", aktivasyon={**akt, "etkin": False}),
        _yol("kalibrasyon_degisirse", "Kalibrasyon değişirse", "Etkin kalibrasyon değişir ve hibrit model eskisine bağlı kalırsa.", aktif_kalibrasyon_id="baska-kalibrasyon"),
        _yol("model_kaydi_yoksa", "Model kaydı kullanılamazsa", "Etkin hibrit model kaydı yoksa ya da okunamazsa.", artefakt_var=False),
    ]
    simdiki = d["bekci_on_hukmu"]["mod"]
    b_hazir = bool(kal) or (d["sunulan"]["mod"] in ("A", "B"))
    return {"prova": True, "yazma": "yok", "simdiki_on_hukum": simdiki, "simdi_sunulan": d["sunulan"]["mod"], "yollar": yollar,
            "hepsi_b_ye_doner": all(y["b_ye_doner"] for y in yollar),
            "b_hazir": {"durum": b_hazir, "etkin_kalibrasyon_var": bool(kal),
                        "aciklama": ("Dönülecek kalibre model hazır: etkin kalibrasyon var." if kal else
                                     "Etkin kalibrasyon yok: dönüşte kalibrasyonsuz fizik modeli (Mod A) sunulur." if not b_hazir else "Etkin kalibrasyon yok; sunulan mod kalibrasyonsuz.")},
            "not": "Provadır: hiçbir kayıt yazılmadı, hiçbir anahtar değişmedi. Gerçek geri dönüş sahibin ayrı adımıdır ve bir sonraki tahminde etkili olur."}


def ozet_metni(d: dict) -> str:
    """Değerlendirme özeti (düz metin; kopyalanabilir). Yalnız ekrandaki alanlardan kurulur; sır, yol, ham döküm içermez."""
    k, ok = d["kanit"], d["on_kontrol"]
    s = [f"Mod C değerlendirme özeti: {d['santral'].get('ad') or d['santral']['id']}", f"Okuma zamanı (UTC): {d['zaman'][:16].replace('T', ' ')}",
         f"Sunulan mod: {d['sunulan']['mod'] or ('tahmin kaydı yok' if d['sunulan']['durum'] == 'yok' else 'bilinmiyor')}" + (f" ({d['sunulan']['geri_donus']['metin']})" if d["sunulan"].get("geri_donus") else ""),
         f"Paralel tahminde çalışan modlar: {', '.join(d['golge']['modlar']) or 'yok'}", f"Eşleşmiş gözlem günü: {k['gecerli_gun']} / {k['asgari_gun']} (eksik {len(k['eksik_gunler'])} gün)"]
    kova = (d["metrikler"].get("kovalar") or {}).get(KANIT_KOVASI) or {}
    for mod in MODLAR:
        v = (kova.get("mod") or {}).get(mod)
        if v and v.get("wmape_pct") is not None:
            s.append(f"Mod {mod}: hata {_yz(v['wmape_pct'])}, sapma {_yz(v['sapma_pct'], 1, True)}")
    if d["maliyet"].get("durum") == "var" and d["maliyet"]["fark_tl"].get("B-C") is not None:   # T5-Ek2: motorla aynı yön
        s.append(f"Dengesizlik maliyeti farkı (Mod B eksi Mod C; artı = C ucuz): {_tl(d['maliyet']['fark_tl']['B-C'])}, {d['maliyet']['saat']} ortak saat (varsayımsal)")
    s.append("Ön kontrol: " + {"engel_var": "açık engel var", "belirsiz": "ölçülemeyen adım var", "on_kosullar_tamam": "ön şartlar karşılandı"}[ok["sonuc"]])
    s += [f"- {a['ad']}: {({'gecti': 'karşılandı', 'kaldi': 'karşılanmadı', 'bilinmiyor': 'ölçülemedi'})[a['durum']]}" + (f" ({a['deger']})" if a["deger"] else "") for a in ok["adimlar"]]
    s.append("Aktivasyon: bu ekrandan yapılamaz; 30 gün gözlem tek başına izin vermez.")
    return "\n".join(s)


# ---- DB (salt okunur, kiracı bağlamı) -------------------------------------------------------------------------------------------------------
def girdi_topla(tenant_id, plant: dict, simdi=None, ayar=None) -> dict:
    """Kayıtlardan girdi derler. YALNIZ SELECT; kiracı bağlamında (RLS). Kıyas/maliyet hesabı düşerse durum «hesaplanamadı» olur, ekran düşmez."""
    import logging

    from pvquant.db import tenant_baglami
    from pvquant.services import golge_meta_service
    from pvquant.services.karne_kurali import yayin_kosu_sql
    simdi = pd.Timestamp.now(tz="UTC") if simdi is None else pd.Timestamp(simdi).tz_convert("UTC")
    bas, bit = kanit_penceresi(simdi, plant.get("tz") or PIYASA_TZ)
    pid = str(plant["id"])
    with tenant_baglami(tenant_id) as s:
        y = s.execute(text("SELECT r.run_at, r.mode, r.meteo_ozet_json->>'geri_dusus' AS geri_dusus FROM forecast_runs r WHERE r.plant_id=:p AND r.run_at <= :t "
                           f"AND {yayin_kosu_sql('r')} ORDER BY r.run_at DESC LIMIT 1"), {"p": pid, "t": simdi.to_pydatetime()}).mappings().first()
        son_olcum = s.execute(text("SELECT max(ts_utc) FROM scada_hourly WHERE plant_id=:p AND ts_utc <= :t"), {"p": pid, "t": simdi.to_pydatetime()}).scalar()
    g = {"simdi": simdi, "plant": plant, "pencere": {"bas": bas, "bit": bit}, "yayin": (dict(y) if y else None), "son_olcum": son_olcum,
         "golge_meta": golge_meta_service.golge_meta(tenant_id, pid, simdi, ayar), "artefaktlar": ms.artefaktlar(tenant_id, pid), "son_onay": ms.son_onay(tenant_id, pid),
         "aktif_kalibrasyon_id": ms.aktif_kalibrasyon_id(tenant_id, pid), "aktivasyon": mb.mod_c_aktivasyon(ayar), "golge_aktivasyon": mb.golge_aktivasyon(ayar),
         "kiyas": None, "kiyas_hata": None, "eslesmis_gunler": [], "maliyet": None, "maliyet_hata": None}
    from pvquant.services.golge_service import GOLGE_ESIKLER   # yalnız eşik sabitleri (değişmez); gölge motoru çağrılmaz
    g["esikler"] = dict(GOLGE_ESIKLER)
    log = logging.getLogger("pvquant.mod_c_yonetim")
    try:
        from pvquant.services.degerlendirme import model_kiyas as mk
        from pvquant.services.degerlendirme import secim as sc
        from pvquant.zaman import santral_tz
        ham = mk.yukle(tenant_id, pid, bas, bit)
        sec, rapor = sc.kosu_sec(ham, "golge_kova", kanal="golge", tenant_id=tenant_id, plant_id=pid)
        tz = santral_tz(plant)
        g["kiyas"] = mk.kiyasla(sec, float(plant["capacity_kwp"]), tz=tz, secim_raporu=rapor)
        g["eslesmis_gunler"] = mk.eslesmis_gunler(sec, float(plant["capacity_kwp"]), KANIT_KOVASI, tz=tz)
    except Exception as e:   # noqa: BLE001 — ekran düşmez; neden günlüğe, ekrana yalnız «hesaplanamadı»
        log.warning("mod c yönetim: kıyas hesaplanamadı: %s", type(e).__name__)
        g["kiyas_hata"] = type(e).__name__
    try:
        from pvquant.services.degerlendirme import maliyet_kiyas as mc
        g["maliyet"] = {k: v for k, v in mc.maliyet_kiyas(tenant_id, plant, bas, bit).items() if k != "saatlik_tl"}
    except Exception as e:   # noqa: BLE001
        log.warning("mod c yönetim: finansal kıyas hesaplanamadı: %s", type(e).__name__)
        g["maliyet_hata"] = type(e).__name__
    return g


def yonetim_durumu(tenant_id, plant: dict, simdi=None, ayar=None) -> dict:
    """DB (salt okunur): ekranın tek yanıtı — durum + ön kontrol + B'ye dönüş provası + değerlendirme özeti."""
    g = girdi_topla(tenant_id, plant, simdi, ayar)
    d = durum_saf(g)
    d["donus_provasi"] = donus_provasi_saf(d, g)
    d["ozet_metni"] = ozet_metni(d)
    return d
