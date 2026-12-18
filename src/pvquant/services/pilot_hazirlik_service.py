"""Pilot alım sertleştirme (17.12.2026, FABLE_HANDOFF §50–§51) — gerçek müşteri santrali için iki YALNIZ-RAPOR denetim:
A) Künye tamlığı: panel tipi / bifasiyal / izleyici / AC sınırı / ölçüm sınırı / devreye alma tarihi — her alan için durum
   ∈ {dogrulandi, beyan, varsayilan, eksik}: dogrulandi = müşteri/operatör açık onayı (params_json.kunye_onay) ya da tarihli künyede
   belgeli/doğrulanmış; beyan = kayıtta değer var ama onay yok (API varsayılanı «bifacial» ile elle seçim ayırt EDİLEMEZ → beyan);
   varsayilan = değer yok, model varsayılanla çalışıyor (izleyici→sabit, eğim/azimut→20°/180°); eksik = değer yok ve varsayılan da yok.
   Mevcut santral davranışı değişmez; yalnız görünürlük + kabul listesi satırı.
B) Devreye alma rampası / kapasite basamağı (T2 eki): aylık «günlük tepe gücün kapasiteye oranı» (P95) ile şüpheli devreye alma
   (düşükten yükseğe tek yönlü tırmanış) ve kalıcı basamak (ardışık aylar arası ≥%35 sıçrama) imzası; kanıt + güven + önerilen
   kalibrasyon penceresi başlangıcı. Mevsimsel değişim: günlük TEPE gücün oranı Türkiye enlemlerinde mevsimle sınırlı değişir (kış tepe
   ≳ yaz tepenin ~%65'i); eşikler (%50 rampa, %35 basamak) bunun üstünde seçildi ve yalnız kış→ilkbahar tırmanışı «düşük» güvenle
   işaretlenir. Yetersiz veri (<3 ay ya da ayda <15 gün) açıkça söylenir. YALNIZ TAVSİYE: veri kırpılmaz, dışlanmaz, kalibrasyon
   değişmez (Viranşehir dersi §42: kademeli devreye alma 2025 kalibrasyonu geçersiz kılmıştı)."""
from __future__ import annotations

from datetime import date, datetime

import numpy as np
import pandas as pd

from pvquant.services.plant_spec_service import params_json

SURUM = "2026-12-17"
ALANLAR = ("panel_tipi", "bifasiyal", "izleyici", "ac_siniri_kw", "olcum_siniri", "devreye_alma_tarihi")   # durumlar: DURUMLAR (§52)
ETIKET = {"panel_tipi": "Panel tipi", "bifasiyal": "Bifasiyal (çift yüzlü)", "izleyici": "İzleyici (takip sistemi)", "ac_siniri_kw": "AC sınırı",
          "olcum_siniri": "Ölçüm sınırı", "devreye_alma_tarihi": "Devreye alma tarihi"}
MIN_AY, MIN_GUN_AY = 3, 15
RAMPA_ORAN, BASAMAK_ORAN, KARARLI_ORAN = 0.50, 0.35, 0.85
KIS_ILKBAHAR = {11, 12, 1, 2, 3, 4}


# ------------------------------------------------------------------ A) künye tamlığı (SAF) ------------------------------------------------------------------
PANEL_TIPLERI = ("monofacial", "bifacial")
IZLEYICILER = ("sabit", "tek_eksen")
DURUMLAR = ("dogrulandi", "eski", "beyan", "varsayilan", "eksik")


def _normalize(ad: str, v):
    """Onay değeri ile etkin değer aynı biçimde karşılaştırılır (sayı → float, metin → kırpılmış küçük harf, bool → bool, tarih → ISO)."""
    if v is None or v == "":
        return None
    if ad == "bifasiyal":
        return bool(v) if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "evet", "bifacial")
    if ad == "ac_siniri_kw":
        return round(float(v), 3)
    if ad == "devreye_alma_tarihi":
        return date.fromisoformat(str(v)[:10]).isoformat()
    return str(v).strip().lower()


def _devreye_alan(plant: dict, kunye: dict | None, tarihce: list[dict] | None = None) -> dict:
    """v2694 (§53): tarihli künye → eski P3a alanı (isletmeye_giris) → ara anahtar; çelişki görünür; tarih uydurulmaz. §54: belge alan bazında.
    §63: müşteri yüzü metinleri insan dilinde; teknik kaynak ayrı alanda (`teknik_kaynak`) korunur."""
    from pvquant.services.santral_kunye_service import devreye_alma
    d = devreye_alma(plant, kunye, tarihce)
    not_ = "Kalibrasyon penceresi bu tarihten önce başlamamalı (öneri; veri otomatik kırpılmaz). Devreye alma taraması bağımsız kanıt verir."
    if d.get("not"):
        not_ = d["not"] + ". " + not_
    return {"deger": d["deger"], "kaynak": d["kaynak"], "teknik_kaynak": d.get("teknik_kaynak"), "belgeli": d["belgeli"], "varsayilan": None, "not": not_, "celiski": d.get("celiski")}


OLCUM_ETIKET = {"inverter_ac": "evirici AC çıkışı", "plant_gross_ac": "santral brüt AC", "pcc_net": "bağlantı noktası net", "settlement": "uzlaştırma sayacı"}
PANEL_ETIKET = {"monofacial": "tek yüzlü", "bifacial": "çift yüzlü"}
IZLEYICI_ETIKET = {"sabit": "sabit eğim", "tek_eksen": "tek eksenli izleyici"}
DEGER_ETIKET = {**OLCUM_ETIKET, **PANEL_ETIKET, **IZLEYICI_ETIKET, True: "evet", False: "hayır"}


def _etiket(v) -> str:
    """§63: müşteri metninde değer kodunun insan dili karşılığı (kod API alanında korunur)."""
    try:
        return DEGER_ETIKET.get(v, str(v)) if not isinstance(v, (dict, list)) else str(v)
    except TypeError:
        return str(v)


def etkin_degerler(plant: dict, kunye: dict | None, tarihce: list[dict] | None = None) -> dict:
    """Her alanın ETKİN değeri + kaynağı + bağımsız belgeli doğrulama bayrağı. Tarihli künye (santral_kunye) plants kolonunun ÖNÜNDEDİR.
    §54: belge bayrağı ALAN BAZINDA (santral_kunye_service.alan_belgeli; tarihçe verilmezse satır düzeyi) — yalnız devreye alma tarihi ekleyen
    «beyan» sürüm, önceki belgeli AC / ölçüm sınırını düşürmez."""
    from pvquant.services.santral_kunye_service import alan_belgeli
    pj = params_json(plant); kunye = kunye or {}
    pt = plant.get("panel_tech")
    pt_kaynak = pj.get("panel_tech_kaynak")   # 17.12 §52: «beyan» (istemci gönderdi) | «varsayilan» (eski API varsayılanı) | None (eski kayıt, bilinmiyor)
    out = {
        "panel_tipi": {"deger": pt, "deger_etiketi": PANEL_ETIKET.get(pt or ""), "kaynak": "Santral ayarları", "teknik_kaynak": "plants.panel_tech", "belgeli": False, "varsayilan": None,
                       "not": ("Kayıt sırasında seçilmemiş olabilir (eski kayıt); doğru panel tipini seçip onaylayın" if (pt and pt_kaynak is None)
                               else "Kayıt sırasında seçilmedi, varsayılan yazıldı; doğru panel tipini seçip onaylayın" if pt_kaynak == "varsayilan" else "Kayıt sırasında beyan edildi")},
        "bifasiyal": {"deger": (None if pt is None else pt == "bifacial"), "kaynak": "Panel tipinden türetilir", "teknik_kaynak": "panel_tech == bifacial", "belgeli": False, "varsayilan": None,
                      "not": "Çift yüzlü kazanç yalnız çift yüzlü panelde hesaplanır; panel tipi değişirse bu onay yenilenir"},
        "izleyici": {"deger": pj.get("izleyici"), "deger_etiketi": IZLEYICI_ETIKET.get(pj.get("izleyici") or "sabit"), "kaynak": "Santral ayarları", "teknik_kaynak": "params_json.izleyici", "belgeli": False, "varsayilan": "sabit",
                     "not": "Belirtilmediğinde sabit eğim varsayılır; onay için gerçek değeri seçin"},
        "ac_siniri_kw": {"deger": (kunye.get("ac_kw") if kunye.get("ac_kw") is not None else plant.get("ac_limit_kw")),
                         "kaynak": ("Tarihli santral bilgileri" if kunye.get("ac_kw") is not None else "Santral ayarları"),
                         "teknik_kaynak": ("santral_kunye.ac_kw" if kunye.get("ac_kw") is not None else "plants.ac_limit_kw"),
                         "belgeli": alan_belgeli("ac_kw", kunye, tarihce), "varsayilan": None, "not": "Kırpma ve AC aşımı taraması bu değere dayanır; tarihli santral bilgilerinden değiştirilir"},
        "olcum_siniri": {"deger": kunye.get("olcum_siniri") or pj.get("olcum_siniri"), "kaynak": "Tarihli santral bilgileri", "teknik_kaynak": "santral_kunye.olcum_siniri",
                         "belgeli": alan_belgeli("olcum_siniri", kunye, tarihce), "varsayilan": None,
                         "not": "Ölçümün hangi noktada alındığı (" + ", ".join(OLCUM_ETIKET.values()) + "); karne ve finansal etki buna göre okunur",
                         "deger_etiketi": OLCUM_ETIKET.get(kunye.get("olcum_siniri") or pj.get("olcum_siniri") or "")},
        "devreye_alma_tarihi": _devreye_alan(plant, kunye, tarihce),
    }
    return out


def kunye_tamlik(plant: dict, kunye: dict | None = None, tarihce: list[dict] | None = None) -> dict:
    """SAF. Durum kuralları (17.12 §52 — onay bütünlüğü):
      dogrulandi : bağımsız belgeli doğrulama (tarihli künye belgeli/doğrulandı) YA DA değerli onay (kunye_onay[alan].deger) == etkin değer (normalize)
      eski       : değerli onay var ama etkin değer değişmiş (bağımlı alan dâhil: panel tipi değişince bifasiyal onayı da eskir)
      beyan      : değer var, geçerli onay yok (eski kayıt onayı değer kanıtı taşımıyorsa da beyan — sessizce doğrulanmaz)
      varsayilan : değer yok, model varsayılanla çalışıyor (izleyici → sabit)
      eksik      : değer yok ve varsayılan yok
    Null/eksik değer hiçbir zaman doğrulanmış sayılmaz."""
    pj = params_json(plant)
    onay = dict(pj.get("kunye_onay") or {})
    etkin = etkin_degerler(plant, kunye, tarihce)
    alanlar = {}
    for ad, e in etkin.items():
        deger = e["deger"]; o = onay.get(ad) or {}
        kayit = {"etiket": ETIKET[ad], "deger": deger, "durum": None, "kaynak": e["kaynak"], "teknik_kaynak": e.get("teknik_kaynak"), "not": e["not"], "onay": None,
                 "deger_etiketi": e.get("deger_etiketi"), "celiski": e.get("celiski")}
        if o.get("onay"):
            kayit["onay"] = {"kim": o.get("kim"), "zaman": o.get("zaman"), "deger": o.get("deger", None), "degerli": "deger" in o}
        if e["belgeli"]:
            kayit["durum"] = "dogrulandi"; kayit["kaynak"] = f"{e['kaynak']} — belgeli/doğrulanmış kayıt"
        elif deger is None:
            if e["varsayilan"] is not None:
                kayit["durum"] = "varsayilan"; kayit["deger"] = e["varsayilan"]; kayit["varsayilan_mi"] = True
            else:
                kayit["durum"] = "eksik"
            if o.get("onay"):
                kayit["not"] = (kayit["not"] or "") + ". Önceki onay değer içermediğinden geçerli sayılmaz"
        elif o.get("onay") and "deger" in o and o.get("deger") is not None:
            try:
                ayni = _normalize(ad, o["deger"]) == _normalize(ad, deger)
            except (TypeError, ValueError):
                ayni = False
            if ayni:
                kayit["durum"] = "dogrulandi"; kayit["kaynak"] = f"{e['kaynak']} — onaylandı ({(o.get('zaman') or '')[:10] or 'tarih yok'})"; kayit["onaylayan"] = o.get("kim")
            else:
                kayit["durum"] = "eski"; kayit["not"] = f"Onaylanan değer «{_etiket(o['deger'])}» ile kayıtlı değer «{_etiket(deger)}» farklı; onay yenilenmeli"
        elif o.get("onay"):
            kayit["durum"] = "beyan"; kayit["not"] = "Önceki onay değer içermiyor; yeniden onay gerekir"
        else:
            kayit["durum"] = "beyan"
        alanlar[ad] = kayit
    sayim = {d: sum(1 for a in alanlar.values() if a["durum"] == d) for d in DURUMLAR}
    kabul = all(a["durum"] == "dogrulandi" for a in alanlar.values())
    return {"surum": SURUM, "alanlar": alanlar, "sayim": sayim, "kabul": kabul,
            "kabul_satiri": ("☑ santral bilgileri tam ve onaylı" if kabul else
                             f"☐ santral bilgileri: {sayim['eksik']} eksik, {sayim['varsayilan']} varsayılan, {sayim['beyan']} onaysız beyan, {sayim['eski']} eskimiş onay"),
            "yazilabilir": {"panel_tipi": list(PANEL_TIPLERI), "izleyici": list(IZLEYICILER), "devreye_alma_tarihi": "ISO tarih → tarihli santral bilgisi (santral_kunye) sürümü"},
            "not": "Yalnız bilgi; santral davranışı değişmez. Onay alan bazında ve girilen değere bağlıdır"}


# ------------------------------------------------------- B) devreye alma rampası / kapasite basamağı (SAF) -------------------------------------------------------
def devreye_alma_rampasi(power_kw: pd.Series, kapasite_kw: float, *, tz: str | None = None) -> dict:
    """SAF. power_kw saatlik (UTC ya da tz'li). Aylık oran = P95(günlük tepe) / kapasite. Yalnız tavsiye."""
    p = pd.to_numeric(power_kw, errors="coerce").dropna()
    out = {"surum": SURUM, "durum": "yetersiz_veri", "guven": None, "kanit": {}, "onerilen_pencere_bas": None, "mesaj": None,
           "not": "Yalnız öneri: veri kırpılmadı, dışlanmadı, kalibrasyon değişmedi; işletmeci teyidi gerekir"}
    if p.empty or not kapasite_kw or kapasite_kw <= 0:
        out["mesaj"] = "Ölçüm yok ya da kapasite tanımsız"; return out
    idx = p.index if p.index.tz is not None else p.index.tz_localize("UTC")
    if tz:
        idx = idx.tz_convert(tz)
    p = pd.Series(p.values, index=idx)
    gun = p.groupby(p.index.date).max()
    gun.index = pd.to_datetime(gun.index)
    ay = gun.groupby(gun.index.to_period("M"))
    tablo = pd.DataFrame({"gun": ay.size(), "tepe_p95_kw": ay.quantile(0.95)})
    tablo = tablo[tablo["gun"] >= MIN_GUN_AY]
    tablo["oran"] = (tablo["tepe_p95_kw"] / float(kapasite_kw)).round(3)
    out["kanit"]["aylik"] = {str(k): {"gun": int(v["gun"]), "tepe_p95_kw": round(float(v["tepe_p95_kw"]), 1), "oran": float(v["oran"])} for k, v in tablo.iterrows()}
    if len(tablo) < MIN_AY:
        out["mesaj"] = f"Yeterli ölçüm yok: {len(tablo)} ay (en az {MIN_GUN_AY} günlü), hüküm için {MIN_AY} ay gerekir"; return out
    oran = tablo["oran"].values; aylar = [k for k in tablo.index]
    ref = float(np.median(oran[-3:]))                                   # kararlı referans: son 3 ay medyanı
    out["kanit"]["referans_oran"] = round(ref, 3)
    # rampa: ilk ay(lar) referansın yarısının altında ve ilk kararlı aya kadar artan
    kararli_i = next((i for i, o in enumerate(oran) if o >= KARARLI_ORAN * ref), None)
    rampa = kararli_i is not None and kararli_i >= 1 and oran[0] < RAMPA_ORAN * ref and all(oran[i] <= oran[i + 1] + 0.05 for i in range(kararli_i))
    # basamak: ardışık aylar arası ≥%35 değişim ve yeni düzeyin en az 2 ay sürmesi
    basamaklar = []
    for i in range(1, len(oran)):
        onceki = oran[i - 1]
        if onceki > 0 and abs(oran[i] - onceki) / onceki >= BASAMAK_ORAN:
            sonraki = oran[i:i + 2]
            if len(sonraki) >= 2 and all(abs(s - oran[i]) / max(oran[i], 1e-9) < BASAMAK_ORAN for s in sonraki):
                basamaklar.append({"ay": str(aylar[i]), "onceki_oran": float(onceki), "yeni_oran": float(oran[i]), "yon": "artis" if oran[i] > onceki else "azalis"})
    out["kanit"]["basamaklar"] = basamaklar
    if rampa:
        rampa_aylari = [a.month for a in aylar[:kararli_i + 1]]
        kis = all(m in KIS_ILKBAHAR for m in rampa_aylari)
        buyukluk = 1 - oran[0] / ref
        guven = "dusuk" if kis else ("yuksek" if (kararli_i >= 2 and buyukluk >= 0.6) else "orta")
        bas = aylar[kararli_i].to_timestamp().date()
        out.update(durum="rampa", guven=guven, onerilen_pencere_bas=bas.isoformat(),
                   mesaj=f"ilk ay oranı {oran[0]:.2f} → kararlı {ref:.2f}: {kararli_i} ayda tırmanış (şüpheli kademeli devreye alma); "
                         f"kalibrasyon penceresi {bas.isoformat()} sonrası önerilir" + (" — kış→ilkbahar tırmanışı mevsimsel olabilir, güven düşük" if kis else ""))
        out["kanit"].update(rampa_ay=kararli_i, ilk_oran=float(oran[0]), buyukluk=round(float(buyukluk), 3), kis_ilkbahar=kis)
    elif basamaklar:
        son = basamaklar[-1]
        bas = pd.Period(son["ay"]).to_timestamp().date()
        out.update(durum="basamak", guven=("orta" if len(basamaklar) == 1 else "dusuk"), onerilen_pencere_bas=bas.isoformat(),
                   mesaj=f"{len(basamaklar)} kalıcı basamak (son: {son['ay']} {son['yon']} {son['onceki_oran']:.2f}→{son['yeni_oran']:.2f}); "
                         f"kapasite değişikliği/kısmi devre dışı olabilir — teyit gerekir; pencere {bas.isoformat()} sonrası önerilir")
    else:
        out.update(durum="temiz", guven="orta" if len(tablo) < 6 else "yuksek", mesaj=f"{len(tablo)} ayda rampa/basamak imzası yok (referans oran {ref:.2f})")
    return out


# ------------------------------------------------------------------- DB sargısı (yalnız okur) -------------------------------------------------------------------
def degerlendir(tenant_id, plant: dict) -> dict:
    from pvquant.services import santral_kunye_service as sk
    from pvquant.services.ingest_service import scada_oku
    try:
        kunye = sk.guncel(tenant_id, plant["id"]); tarihce = sk.tarihce(tenant_id, plant["id"])
    except Exception as e:   # noqa: BLE001 — künye tablosu yoksa/erişilemezse tamlık yine hesaplanır
        kunye = None; tarihce = None; kunye_hata = f"{type(e).__name__}"
    else:
        kunye_hata = None
    tam = kunye_tamlik(plant, kunye, tarihce)
    if kunye_hata:
        tam["not"] += f"; tarihli künye okunamadı ({kunye_hata})"
    try:
        df = scada_oku(tenant_id, plant["id"])
        p = df["power_kw"] if df is not None and not df.empty else pd.Series(dtype=float)
        kap = float(plant.get("ac_limit_kw") or plant.get("capacity_kwp") or 0)
        rampa = devreye_alma_rampasi(p, kap, tz=plant.get("tz"))
        rampa["kapasite_kaynagi"] = "AC sınırı" if plant.get("ac_limit_kw") else "Kurulu DC güç (AC sınırı tanımlı değil)"
    except Exception as e:   # noqa: BLE001
        rampa = {"surum": SURUM, "durum": "hata", "mesaj": "Ölçüm bu kez okunamadı"}
    return {"surum": SURUM, "kunye": tam, "rampa": rampa, "zaman": datetime.utcnow().isoformat(timespec="seconds") + "Z"}


def onayla(tenant_id, plant: dict, *, alanlar: list[str], aktor: str | None, degerler: dict | None = None) -> dict:
    """Alan bazında, DEĞERE BAĞLI onay (17.12 §52). Sıra: (1) izin verilen değerler yazılır — panel_tipi → plant_service.guncelle (denetim izi),
    izleyici / devreye_alma_tarihi → params_json; (2) etkin değerler yeniden okunur; (3) her onaylanan alan için etkin değer None ya da
    varsayılan ise REDDEDİLİR (eksik/varsayılan onaylanamaz); (4) kunye_onay[alan] = {onay, deger (normalize), kim, zaman}. Bağımlı alan:
    panel_tipi onayı bifasiyal onayını da yazar (türetilmiş değerle). AC sınırı / ölçüm sınırı değeri burada yazılmaz (tarihli künye)."""
    from pvquant.services import plant_service
    from pvquant.services import santral_kunye_service as sk
    kotu = [a for a in alanlar if a not in ALANLAR]
    if kotu:
        raise ValueError(f"bilinmeyen alan: {kotu}")
    yaz_pj, yaz_plant, yaz_kunye = {}, {}, {}
    for k, v in (degerler or {}).items():
        if k == "devreye_alma_tarihi":
            yaz_kunye[k] = date.fromisoformat(str(v)).isoformat()   # v2694: tarihli künyeye (santral_kunye) yazılır; isletmeye_giris çift yazım
        elif k == "izleyici":
            if v not in IZLEYICILER:
                raise ValueError("izleyici sabit|tek_eksen")
            yaz_pj[k] = v
        elif k == "panel_tipi":
            if v not in PANEL_TIPLERI:
                raise ValueError("panel_tipi monofacial|bifacial")
            yaz_plant["panel_tech"] = v; yaz_pj["panel_tech_kaynak"] = "beyan"
        else:
            raise ValueError(f"bu uçtan yazılamaz: {k}")
    if yaz_plant:
        plant_service.guncelle(tenant_id, plant["id"], aktor_id=aktor, **yaz_plant)
    if yaz_pj:
        plant_service.params_birlestir(tenant_id, plant["id"], **yaz_pj)
    if yaz_kunye:
        if sk.guncel(tenant_id, plant["id"]) is None:
            sk.ilk_surum(tenant_id, plant["id"], dc_kwp=plant.get("capacity_kwp"), ac_kw=plant.get("ac_limit_kw"), aktor_id=aktor)
        eski_pj = params_json(plant)
        tasima = str(eski_pj.get("isletmeye_giris") or "")[:10] == yaz_kunye["devreye_alma_tarihi"]
        sk.yeni_surum(tenant_id, plant["id"], gecerli_bas=date.today(), aktor_id=aktor, kaynak="beyan", dogrulama="beyan",
                      notlar=("pilot hazırlığı onayı: eski alandan (isletmeye_giris) açık onayla tarihli kayda taşındı" if tasima else "pilot hazırlığı onayı: devreye alma tarihi"),
                      **yaz_kunye)   # §54: otomatik geri dolum YOK — yalnız yetkili kullanıcının açık onayıyla; önceki sürüm tarihçede kalır
    guncel = plant_service.getir(tenant_id, plant["id"]) or plant
    try:
        kunye = sk.guncel(tenant_id, plant["id"])
    except Exception:   # noqa: BLE001
        kunye = None
    try:
        tarihce_son = sk.tarihce(tenant_id, plant["id"]) if yaz_kunye or kunye else None
    except Exception:   # noqa: BLE001
        tarihce_son = None
    etkin = etkin_degerler(dict(guncel), kunye, tarihce_son)
    pj = params_json(guncel)
    onay = dict(pj.get("kunye_onay") or {})
    z = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    hedef = set(alanlar) | ({"bifasiyal"} if "panel_tipi" in alanlar else set())
    for a in hedef:
        deger = etkin[a]["deger"]
        if deger is None:
            raise ValueError(f"{a}: değer yok — eksik/varsayılan alan onaylanamaz; önce gerçek değeri girin")
        onay[a] = {"onay": True, "deger": _normalize(a, deger), "kim": aktor, "zaman": z}
    return plant_service.params_birlestir(tenant_id, plant["id"], kunye_onay=onay)
