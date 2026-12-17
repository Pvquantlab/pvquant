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
ALANLAR = ("panel_tipi", "bifasiyal", "izleyici", "ac_siniri_kw", "olcum_siniri", "devreye_alma_tarihi")
ETIKET = {"panel_tipi": "Panel tipi", "bifasiyal": "Bifasiyal (çift yüzlü)", "izleyici": "İzleyici (takip sistemi)", "ac_siniri_kw": "AC sınırı",
          "olcum_siniri": "Ölçüm sınırı", "devreye_alma_tarihi": "Devreye alma tarihi"}
MIN_AY, MIN_GUN_AY = 3, 15
RAMPA_ORAN, BASAMAK_ORAN, KARARLI_ORAN = 0.50, 0.35, 0.85
KIS_ILKBAHAR = {11, 12, 1, 2, 3, 4}


# ------------------------------------------------------------------ A) künye tamlığı (SAF) ------------------------------------------------------------------
def kunye_tamlik(plant: dict, kunye: dict | None = None) -> dict:
    """SAF. `plant` = plants satırı (dict), `kunye` = santral_kunye.guncel() (None olabilir)."""
    pj = params_json(plant)
    onay = dict(pj.get("kunye_onay") or {})
    kunye = kunye or {}
    k_dogru = str(kunye.get("dogrulama") or "") in ("belgeli", "dogrulandi")

    def alan(ad, deger, *, varsayilan=None, kaynak=None, kunye_onayli=False, not_=None):
        if ad in onay and onay[ad].get("onay"):
            durum = "dogrulandi"; kaynak = kaynak or "müşteri/operatör onayı"
        elif kunye_onayli and deger is not None:
            durum = "dogrulandi"; kaynak = kaynak or f"tarihli santral bilgileri ({kunye.get('dogrulama')})"
        elif deger is not None:
            durum = "beyan"
        elif varsayilan is not None:
            durum = "varsayilan"; deger = varsayilan
        else:
            durum = "eksik"
        return {"etiket": ETIKET[ad], "deger": deger, "durum": durum, "kaynak": kaynak, "not": not_}

    pt = plant.get("panel_tech")
    alanlar = {
        "panel_tipi": alan("panel_tipi", pt, kaynak="plants.panel_tech", not_="API varsayılanı «bifacial» ile elle seçim ayırt edilemez; onay gerekir"),
        "bifasiyal": alan("bifasiyal", (None if pt is None else (pt == "bifacial")), kaynak="panel tipinden türetilir",
                          not_="bifasiyal kazanç (BG) yalnız bifasiyalde uydurulur (§43)"),
        "izleyici": alan("izleyici", pj.get("izleyici"), varsayilan="sabit", kaynak="params_json.izleyici",
                         not_=("izleyicide eğim/azimut saatlik türetilir" if pj.get("izleyici") == "tek_eksen" else "yokken sabit eğim varsayılır")),
        "ac_siniri_kw": alan("ac_siniri_kw", (kunye.get("ac_kw") if kunye.get("ac_kw") is not None else plant.get("ac_limit_kw")),
                             kaynak=("santral_kunye.ac_kw" if kunye.get("ac_kw") is not None else "plants.ac_limit_kw"), kunye_onayli=k_dogru and kunye.get("ac_kw") is not None,
                             not_="kırpma (clipping) ve AC aşımı taraması buna dayanır"),
        "olcum_siniri": alan("olcum_siniri", kunye.get("olcum_siniri") or pj.get("olcum_siniri"), kaynak="santral_kunye.olcum_siniri",
                             kunye_onayli=k_dogru and bool(kunye.get("olcum_siniri")), not_="inverter_ac | plant_gross_ac | pcc_net | settlement — karne ve FEM buna göre okunur"),
        "devreye_alma_tarihi": alan("devreye_alma_tarihi", pj.get("devreye_alma_tarihi"), kaynak="params_json.devreye_alma_tarihi",
                                    not_="kalibrasyon penceresi bu tarihten önce başlamamalı; rampa taraması (B) bağımsız kanıt verir"),
    }
    sayim = {d: sum(1 for a in alanlar.values() if a["durum"] == d) for d in ("dogrulandi", "beyan", "varsayilan", "eksik")}
    kabul = sayim["eksik"] == 0 and sayim["varsayilan"] == 0 and sayim["beyan"] == 0
    return {"surum": SURUM, "alanlar": alanlar, "sayim": sayim, "kabul": kabul,
            "kabul_satiri": ("☑ santral bilgileri tam ve onaylı" if kabul else f"☐ santral bilgileri: {sayim['eksik']} eksik, {sayim['varsayilan']} varsayılan, {sayim['beyan']} onaysız beyan"),
            "not": "yalnız görünürlük; santral davranışı değişmez. Onay: PUT /v1/plants/{id}/pilot-hazirlik/onay"}


# ------------------------------------------------------- B) devreye alma rampası / kapasite basamağı (SAF) -------------------------------------------------------
def devreye_alma_rampasi(power_kw: pd.Series, kapasite_kw: float, *, tz: str | None = None) -> dict:
    """SAF. power_kw saatlik (UTC ya da tz'li). Aylık oran = P95(günlük tepe) / kapasite. Yalnız tavsiye."""
    p = pd.to_numeric(power_kw, errors="coerce").dropna()
    out = {"surum": SURUM, "durum": "yetersiz_veri", "guven": None, "kanit": {}, "onerilen_pencere_bas": None, "mesaj": None,
           "not": "yalnız tavsiye: veri kırpılmadı/dışlanmadı, kalibrasyon değişmedi; kaynak (işletmeci/EPDK devreye alma) teyidi gerekir"}
    if p.empty or not kapasite_kw or kapasite_kw <= 0:
        out["mesaj"] = "ölçüm yok ya da kapasite tanımsız"; return out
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
        out["mesaj"] = f"{len(tablo)} ay (≥{MIN_GUN_AY} günlü) < {MIN_AY}: rampa/basamak hükmü verilemez"; return out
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
        kunye = sk.guncel(tenant_id, plant["id"])
    except Exception as e:   # noqa: BLE001 — künye tablosu yoksa/erişilemezse tamlık yine hesaplanır
        kunye = None; kunye_hata = f"{type(e).__name__}"
    else:
        kunye_hata = None
    tam = kunye_tamlik(plant, kunye)
    if kunye_hata:
        tam["not"] += f"; tarihli künye okunamadı ({kunye_hata})"
    try:
        df = scada_oku(tenant_id, plant["id"])
        p = df["power_kw"] if df is not None and not df.empty else pd.Series(dtype=float)
        kap = float(plant.get("ac_limit_kw") or plant.get("capacity_kwp") or 0)
        rampa = devreye_alma_rampasi(p, kap, tz=plant.get("tz"))
        rampa["kapasite_kaynagi"] = "ac_limit_kw" if plant.get("ac_limit_kw") else "capacity_kwp (AC sınırı yok; oran DC'ye göre)"
    except Exception as e:   # noqa: BLE001
        rampa = {"surum": SURUM, "durum": "hata", "mesaj": f"ölçüm okunamadı: {type(e).__name__}"}
    return {"surum": SURUM, "kunye": tam, "rampa": rampa, "zaman": datetime.utcnow().isoformat(timespec="seconds") + "Z"}


def onayla(tenant_id, plant: dict, *, alanlar: list[str], aktor: str | None, degerler: dict | None = None) -> dict:
    """Açık onay: params_json.kunye_onay[alan] = {onay, kim, zaman}; isteğe bağlı değer yazımı yalnız devreye_alma_tarihi (ISO tarih) ve
    izleyici ('sabit'|'tek_eksen'). Başka alan değeri burada DEĞİŞTİRİLMEZ (AC/ölçüm sınırı tarihli künyeden; panel tipi santral ayarından)."""
    from pvquant.services import plant_service
    kotu = [a for a in alanlar if a not in ALANLAR]
    if kotu:
        raise ValueError(f"bilinmeyen alan: {kotu}")
    yaz = {}
    for k, v in (degerler or {}).items():
        if k == "devreye_alma_tarihi":
            yaz[k] = date.fromisoformat(str(v)).isoformat()
        elif k == "izleyici":
            if v not in ("sabit", "tek_eksen"):
                raise ValueError("izleyici sabit|tek_eksen")
            yaz[k] = v
        else:
            raise ValueError(f"bu uçtan yazılamaz: {k}")
    pj = params_json(plant)
    onay = dict(pj.get("kunye_onay") or {})
    z = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    for a in alanlar:
        onay[a] = {"onay": True, "kim": aktor, "zaman": z}
    return plant_service.params_birlestir(tenant_id, plant["id"], kunye_onay=onay, **yaz)
