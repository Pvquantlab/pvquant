"""T5-G — Kar ve kirlenme modelleri: mevcut Kimber / HSU (kirlenme) ve NREL (kar) uygulamalarının AYNI saatlerde senaryo kıyası (deney yolu).

Üründe olan (yeniden yazılmadı): `ext.tahmin.kirlenme` (soiling_kimber, soiling_hsu, kar_ortusu) ve motorun TEK uygulama noktası
`pipeline.forecast._apply_kirlenme` (çarpan yalnız POA'ya, bir kez). Bu modül onları ÇAĞIRIR:

  • `girdi_denetimi`          — modele göre girdi doğrulaması: yağış (mm/sa), taze kar (cm/sa), sıcaklık, eğim, parçacık (µg/m³), kapsama,
                                 birim şüphesi, temizleme/yağış takvimi (temizleyen gün sayısı, en uzun kuru dönem), parametre aralıkları.
  • `senaryo_kiyasi`          — kapalı referans | yalnız kar | yalnız kirlenme | birlikte: gerçek motorla aynı hava, aynı santral, aynı saat.
                                 SABİT kalibrasyon (yalnız etki ayrılır). kWh farkı, WMAPE, sapma, ay kırılımı, çift çarpan kontrolü.
  • `yeniden_uyarlama_deneyi` — AYRI deney: verim yalnız eğitim döneminde senaryo başına yeniden uyarlanır; verimin kaybı telafi edip
                                 etmediği, kelepçeye dayanma ve DOKUNULMAMIŞ sınama dönemindeki sonuç.

Dürüstlük kuralları: girdisi olmayan ya da kapsaması yetersiz model «belirsiz»dir — motor eksik girdide terimi atlar ve çıktı kapalı
referansla aynı olur; bu «temiz panel» ya da «fark yok» kanıtı DEĞİLDİR, fark alanı boş bırakılır. Gözlem yetersizse sonuç «belirsiz».
Model aktivasyonu yoktur: santral künyesindeki `soiling_model` / `kar_model` ve hiçbir bayrak değişmez; sonuç öneri bile değildir, ölçümdür."""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from pvquant.services.degerlendirme.ortak import nokta_metrikleri, sayi
from pvquant.zaman import PIYASA_TZ

SENARYOLAR = (("kapali", "none", "none"), ("yalniz_kar", "none", "nrel"), ("yalniz_kirlenme", "kimber", "none"), ("birlikte", "kimber", "nrel"))
ASGARI_KAPSAMA = 0.9            # meteo_motoru.getir varsayılan asgari kapsamasıyla aynı
YAGIS_AZAMI_MM_SAAT = 150.0     # üstü birim şüphesi (mm/sa)
KAR_AZAMI_CM_SAAT = 30.0        # üstü birim şüphesi (cm/sa taze kar)
PM_AZAMI_UG_M3 = 2000.0
KIMBER_TAVAN = 0.30             # motorun Kimber çağrısındaki max_soiling (çarpan tabanı 0,70)
GUNDUZ_POA_WM2 = 1.0
ESIK_KW = 1.0


def _asgari_gunduz_saat() -> int:
    from pvquant.services import calib_service as cs
    return int(cs.MOD_B_HOLDOUT_ASGARI_SAAT)


def _kapsama(s: pd.Series | None, idx: pd.DatetimeIndex) -> float | None:
    if s is None or len(idx) == 0:
        return None
    return round(float(pd.to_numeric(s.reindex(idx), errors="coerce").notna().mean()), 4)


def _seri_denetimi(s: pd.Series | None, idx, *, ad: str, birim: str, azami: float, kucuk_birim_ipucu: str | None = None, asgari: float = 0.0) -> dict:
    out = {"girdi": ad, "birim": birim, "durum": "gecerli", "kapsama": _kapsama(s, idx), "neden": None, "eksik_saat": None, "en_buyuk": None, "toplam": None}
    if s is None:
        out.update(durum="girdi_yok", neden=f"{ad} serisi yok")
        return out
    v = pd.to_numeric(s.reindex(idx), errors="coerce")
    out["eksik_saat"] = int(v.isna().sum())
    if v.notna().sum() == 0:
        out.update(durum="girdi_yok", neden=f"{ad} serisi tümüyle boş")
        return out
    out["en_buyuk"], out["toplam"] = sayi(v.max()), sayi(v.sum())
    if (v.dropna() < asgari).any():
        out.update(durum="gecersiz", neden=(f"{ad} negatif değer içeriyor ({int((v < 0).sum())} saat)" if asgari == 0.0
                                            else f"{ad} {asgari:g} {birim} altında değer içeriyor ({int((v < asgari).sum())} saat): birim hatası olabilir"))
    elif float(v.max()) > azami:
        out.update(durum="birim_supheli", neden=f"{ad} en büyük değeri {float(v.max()):.1f} {birim} > {azami:g}: birim hatası olabilir")
    elif kucuk_birim_ipucu and float(v.max()) > 0 and float(v.max()) < 0.05:
        out.update(durum="birim_supheli", neden=f"{ad} en büyük değeri {float(v.max()):.4f} {birim}: {kucuk_birim_ipucu}")
    elif out["kapsama"] < ASGARI_KAPSAMA:
        out.update(durum="kapsama_yetersiz", neden=f"{ad} kapsaması {out['kapsama']:.2f} < {ASGARI_KAPSAMA} ({out['eksik_saat']} saat eksik); eksik saat «yağış/kar yok» sayılamaz")
    return out


def _takvim(yagis: pd.Series, esik_mm: float) -> dict:
    """Temizleme/yağış takvimi: günlük toplamı eşiği aşan (Kimber'in temizlik saydığı) günler ve en uzun kuru dönem."""
    g = pd.to_numeric(yagis, errors="coerce").resample("D").sum(min_count=1)
    temiz = g[g >= esik_mm]
    kuru, en_uzun = 0, 0
    for v in g.values:
        kuru = 0 if (v == v and v >= esik_mm) else kuru + 1
        en_uzun = max(en_uzun, kuru)
    return {"gun": int(len(g)), "temizleyen_yagis_gunu": int(len(temiz)), "temizleyen_gunler": [d.strftime("%Y-%m-%d") for d in temiz.index[:10]],
            "en_uzun_kuru_donem_gun": int(en_uzun), "esik_mm": float(esik_mm),
            "elle_temizlik": "üründe modele verilmiyor — temizlik yalnız yağışla tanınır; elle yıkama takvimi varsa sonuç bunu yansıtmaz"}


def girdi_denetimi(meteo, spec, *, pm2_5: pd.Series | None = None, pm10: pd.Series | None = None) -> dict:
    """SAF: her model için girdilerin modele uygunluğu. `durum`: gecerli | girdi_yok | kapsama_yetersiz | birim_supheli | gecersiz.
    Yalnız 'gecerli' modelin senaryosu ölçülür; ötekiler «belirsiz» kalır (motor o terimi atlasa da sonuç «temiz panel» sayılmaz)."""
    idx = meteo.ghi.index
    yagis = _seri_denetimi(getattr(meteo, "precipitation", None), idx, ad="yağış", birim="mm/sa", azami=YAGIS_AZAMI_MM_SAAT,
                           kucuk_birim_ipucu="metre cinsinden olabilir (mm bekleniyor)")
    kar = _seri_denetimi(getattr(meteo, "snowfall", None), idx, ad="taze kar", birim="cm/sa", azami=KAR_AZAMI_CM_SAAT)
    sic = _seri_denetimi(meteo.temp_air, idx, ad="hava sıcaklığı", birim="°C", azami=60.0, asgari=-60.0)   # Kelvin girilirse (≈273) azami aşılır
    egim = sayi(getattr(spec, "tilt", None))
    izleyici = getattr(spec, "izleyici", "sabit") == "tek_eksen"
    egim_ok = izleyici or (egim is not None and 0.0 <= egim <= 90.0)
    par = {"soiling_gunluk_kayip": sayi(spec.soiling_gunluk_kayip), "soiling_temizleme_mm": sayi(spec.soiling_temizleme_mm), "soiling_baslangic": sayi(spec.soiling_baslangic)}
    par_sorun = []
    if not (0.0 < par["soiling_gunluk_kayip"] <= 0.01):
        par_sorun.append(f"günlük kayıp {par['soiling_gunluk_kayip']} (0–0,01 aralığı dışında)")
    if not par["soiling_temizleme_mm"] > 0:
        par_sorun.append("temizleme eşiği pozitif olmalı")
    if not (0.0 <= par["soiling_baslangic"] <= KIMBER_TAVAN):
        par_sorun.append(f"başlangıç birikimi {par['soiling_baslangic']} (0–{KIMBER_TAVAN} dışında; motor kırpar)")
    kirlenme = {"model": "kimber", "durum": yagis["durum"], "neden": yagis["neden"], "yagis": yagis, "parametreler": par,
                "takvim": (_takvim(meteo.precipitation.reindex(idx), par["soiling_temizleme_mm"]) if yagis["durum"] == "gecerli" else None),
                "tavan": KIMBER_TAVAN, "egim": "Kimber eğimi kullanmaz"}
    if kirlenme["durum"] == "gecerli" and par_sorun:
        kirlenme.update(durum="gecersiz", neden="; ".join(par_sorun))
    karm = {"model": "nrel", "durum": kar["durum"], "neden": kar["neden"], "kar": kar, "sicaklik": sic, "egim_derece": egim, "izleyici": izleyici,
            "kar_gunu": (int((pd.to_numeric(meteo.snowfall.reindex(idx), errors="coerce").resample("D").sum() > 0).sum()) if kar["durum"] == "gecerli" else None),
            "uyari": None}
    if karm["durum"] == "gecerli" and sic["durum"] != "gecerli":
        karm.update(durum=sic["durum"], neden=f"kar modeli sıcaklık ister: {sic['neden']}")
    elif karm["durum"] == "gecerli" and not egim_ok:
        karm.update(durum="gecersiz", neden=f"eğim {egim} derece (0–90 dışında)")
    elif karm["durum"] == "gecerli" and not izleyici and egim == 0.0:
        karm["uyari"] = "eğim 0°: modelde kayma olmaz, örtü yeni girdi gelmeden kalkmaz"
    hsu = {"model": "hsu", "durum": "girdi_yok", "neden": "parçacık (PM2.5 / PM10) ölçümü verilmedi", "urun_baglantisi": "yok — motor yalnız Kimber'i uygular; HSU yalnız bu deneyde ölçülür"}
    if pm2_5 is not None or pm10 is not None:
        p25 = _seri_denetimi(pm2_5, idx, ad="PM2.5", birim="µg/m³", azami=PM_AZAMI_UG_M3)
        p10 = _seri_denetimi(pm10, idx, ad="PM10", birim="µg/m³", azami=PM_AZAMI_UG_M3)
        kotu = next((x for x in (p25, p10, yagis) if x["durum"] != "gecerli"), None)
        hsu.update(pm2_5=p25, pm10=p10, durum=("gecerli" if kotu is None else kotu["durum"]), neden=(None if kotu is None else kotu["neden"]))
        if hsu["durum"] == "gecerli" and not (egim is not None and 0.0 <= egim <= 90.0):
            hsu.update(durum="gecersiz", neden=f"HSU sabit yüzey eğimi ister; eğim {egim}")
        elif hsu["durum"] == "gecerli" and float(pd.to_numeric(pm10.reindex(idx), errors="coerce").mean()) < float(pd.to_numeric(pm2_5.reindex(idx), errors="coerce").mean()):
            hsu.update(durum="gecersiz", neden="PM10 ortalaması PM2.5'ten küçük (PM10, PM2.5'i kapsar): seriler yer değiştirmiş ya da birim hatalı olabilir")
    return {"kirlenme": kirlenme, "kar": karm, "hsu": hsu}


def _kos(meteo, spec, soiling: str, kar: str, olculmus_poa=None) -> pd.DataFrame:
    from pvquant.pipeline.forecast import forecast_7day
    return forecast_7day(meteo, dataclasses.replace(spec, soiling_model=soiling, kar_model=kar), measured_poa=olculmus_poa).hourly


def _beklenen_kimber(meteo, spec, idx) -> pd.Series:
    """Bağımsız yeniden hesap (motorun çağrısıyla aynı pvlib argümanları): çarpan = 1 − kayıp, [0,70; 1]."""
    import pvlib
    y = meteo.precipitation.reindex(idx).fillna(0.0).astype(float)
    k = pvlib.soiling.kimber(y, cleaning_threshold=spec.soiling_temizleme_mm, soiling_loss_rate=spec.soiling_gunluk_kayip, grace_period=0,
                             max_soiling=KIMBER_TAVAN, initial_soiling=float(np.clip(spec.soiling_baslangic, 0, KIMBER_TAVAN)), rain_accum_period=24)
    return (1.0 - k.reindex(idx).fillna(0.0)).clip(0.7, 1.0)


def _gerekenler(ad: str) -> tuple[str, ...]:
    return {"kapali": (), "yalniz_kar": ("kar",), "yalniz_kirlenme": ("kirlenme",), "birlikte": ("kirlenme", "kar"), "hsu_kirlenme": ("hsu",)}[ad]


def _olcum_metrikleri(olcum: pd.Series | None, tahmin: pd.Series, gunduz: pd.Series, kapasite: float, aralik_dk: int) -> dict | None:
    if olcum is None:
        return None
    g = pd.to_numeric(olcum, errors="coerce").reindex(tahmin.index)
    m = g.notna() & tahmin.notna() & gunduz.reindex(tahmin.index).fillna(False)
    if int(m.sum()) == 0:
        return {"n": 0}
    return nokta_metrikleri(g[m], tahmin[m], kapasite, aralik_dk)


def senaryo_kiyasi(meteo, spec, olcum_kw: pd.Series | None = None, *, kapasite_kwp: float, tz: str = PIYASA_TZ, aralik_dk: int = 60,
                   pm2_5: pd.Series | None = None, pm10: pd.Series | None = None, kunye: dict | None = None) -> dict:
    """Dört senaryo (+ parçacık verilirse HSU) AYNI saatlerde, SABİT kalibrasyonla. `olcum_kw` verilirse ortak geçerli gündüz saatlerinde
    WMAPE ve sapma (tahmin − gerçekleşen). Eksik/geçersiz girdili senaryo «belirsiz»: fark alanları None (sıfır değil)."""
    g = girdi_denetimi(meteo, spec, pm2_5=pm2_5, pm10=pm10)
    saat = aralik_dk / 60.0
    cikti = {ad: _kos(meteo, spec, s, k) for ad, s, k in SENARYOLAR}
    ref = cikti["kapali"]
    idx = ref.index
    poa0 = ref["poa_global"].astype(float)
    gunduz = poa0 > GUNDUZ_POA_WM2
    carpan = {ad: (cikti[ad]["poa_global"].astype(float) / poa0).where(gunduz) for ad in cikti}
    # ---- çift çarpan kontrolü (yalnız girdisi geçerli modeller için anlamlı) ----
    kontrol = {"birlikte_esittir_kar_carpi_kirlenme": None, "kirlenme_bagimsiz_hesapla": None, "kar_bagimsiz_hesapla": None, "tek_uygulama": None, "tolerans": 1e-6}
    if g["kirlenme"]["durum"] == "gecerli":
        kontrol["kirlenme_bagimsiz_hesapla"] = sayi((carpan["yalniz_kirlenme"] - _beklenen_kimber(meteo, spec, idx)).abs().max())
    if g["kar"]["durum"] == "gecerli":
        from pvquant.ext.tahmin import kirlenme as kr
        kar_s = meteo.snowfall.reindex(idx).fillna(0.0).astype(float)
        bekl = pd.Series(1.0, index=idx)
        if (kar_s > 0).any():
            # motorla aynı girdi: kirlenmesiz POA, sabit eğim (izleyicide motor saatlik eğim geçirir; bağımsız hesap o durumda atlanır)
            if getattr(spec, "izleyici", "sabit") != "tek_eksen":
                bekl = 1.0 - kr.kar_ortusu(kar_s, poa0, meteo.temp_air.reindex(idx), spec.tilt)["kayip_orani"].reindex(idx).fillna(0.0).clip(0, 1)
                kontrol["kar_bagimsiz_hesapla"] = sayi((carpan["yalniz_kar"] - bekl).abs().max())
        else:
            kontrol["kar_bagimsiz_hesapla"] = sayi((carpan["yalniz_kar"] - 1.0).abs().max())
    if g["kirlenme"]["durum"] == "gecerli" and g["kar"]["durum"] == "gecerli":
        kontrol["birlikte_esittir_kar_carpi_kirlenme"] = sayi((carpan["birlikte"] - carpan["yalniz_kar"] * carpan["yalniz_kirlenme"]).abs().max())
    olculen = [v for k, v in kontrol.items() if k not in ("tek_uygulama", "tolerans") and v is not None]
    kontrol["tek_uygulama"] = (None if not olculen else bool(max(olculen) <= 1e-6))
    # ---- HSU (üründe bağlı değil): oran bir kez, ölçülmüş-POA girişinden gerçek zincirle ----
    hsu_cikti = None
    if g["hsu"]["durum"] == "gecerli":
        from pvquant.ext.tahmin import kirlenme as kr
        oran = kr.soiling_hsu(meteo.precipitation.reindex(idx).astype(float), pm2_5.reindex(idx).astype(float), pm10.reindex(idx).astype(float), float(spec.tilt))
        oran = pd.Series(oran, index=idx).clip(0, 1)
        hsu_ref = _kos(meteo, spec, "none", "none", olculmus_poa=poa0)
        hsu_cikti = {"ref": hsu_ref, "hsu": _kos(meteo, spec, "none", "none", olculmus_poa=poa0 * oran), "oran": oran}
    asgari = _asgari_gunduz_saat()
    yerel_ay = idx.tz_convert(tz).strftime("%Y-%m")
    p_ref = ref["p_ac_kw"].astype(float)
    m_ref = _olcum_metrikleri(olcum_kw, p_ref, gunduz, kapasite_kwp, aralik_dk)
    senaryolar: dict = {}

    def _satir(ad: str, p: pd.Series, p0: pd.Series, m0: dict | None, carp: pd.Series | None, ek: dict | None = None) -> dict:
        gerek = _gerekenler(ad)
        kotu = [x for x in gerek if g[x]["durum"] != "gecerli"]
        s = {"durum": "olculdu", "neden": None, "gereken_girdi": list(gerek), "n_gunduz": int(gunduz.sum()), "kwh": sayi(p.sum() * saat), "kwh_fark": None,
             "kwh_fark_pct": None, "ortalama_carpan": None, "en_dusuk_carpan": None, "tabana_dayanan_saat": None, "olcum": None, "wmape_fark_pt": None,
             "sapma_fark_pt": None, "ay": {}, "mevsimsel_bozulma": [], **(ek or {})}
        if kotu:
            s.update(durum="belirsiz", kwh=None, neden="; ".join(f"{x}: {g[x]['durum']} — {g[x]['neden']}" for x in kotu),
                     not_="motor eksik girdide bu terimi atlar; çıktının kapalı referansla aynı olması «temiz panel» ya da «fark yok» anlamına gelmez")
            return s
        if int(gunduz.sum()) < asgari:
            s.update(durum="belirsiz", neden=f"gündüz saati {int(gunduz.sum())} < {asgari}: gözlem yetersiz")
        fark = float((p - p0).sum() * saat)
        s.update(kwh_fark=sayi(fark), kwh_fark_pct=sayi(fark / float(p0.sum() * saat) * 100.0 if float(p0.sum()) > 0 else None))
        if carp is not None:
            s.update(ortalama_carpan=sayi(carp[gunduz].mean()), en_dusuk_carpan=sayi(carp[gunduz].min()),
                     tabana_dayanan_saat=int((carp[gunduz] <= 0.7 + 1e-9).sum()) if "kirlenme" in gerek and "kar" not in gerek else None)
        m = _olcum_metrikleri(olcum_kw, p, gunduz, kapasite_kwp, aralik_dk)
        s["olcum"] = m
        if m is not None and m0 is not None:
            if (m.get("n") or 0) < asgari:
                s.update(durum="belirsiz", neden=f"ölçümle ortak gündüz saati {m.get('n') or 0} < {asgari}: gözlem yetersiz")
            elif ad != "kapali" and m.get("wmape_pct") is not None and m0.get("wmape_pct") is not None:
                s.update(wmape_fark_pt=sayi(m["wmape_pct"] - m0["wmape_pct"]), sapma_fark_pt=sayi(abs(m["sapma_pct"]) - abs(m0["sapma_pct"])))
        for ay in sorted(set(yerel_ay)):
            ma = pd.Series(yerel_ay == ay, index=idx)
            satir = {"kwh": sayi(p[ma].sum() * saat), "kwh_fark": sayi((p[ma] - p0[ma]).sum() * saat), "wmape_pct": None, "sapma_pct": None, "n": None}
            if olcum_kw is not None:
                mm_ = _olcum_metrikleri(olcum_kw[olcum_kw.index.isin(idx[ma.values])], p[ma], gunduz[ma], kapasite_kwp, aralik_dk)
                mm0 = _olcum_metrikleri(olcum_kw[olcum_kw.index.isin(idx[ma.values])], p0[ma], gunduz[ma], kapasite_kwp, aralik_dk)
                if mm_ and (mm_.get("n") or 0) >= 1:
                    satir.update(wmape_pct=mm_.get("wmape_pct"), sapma_pct=mm_.get("sapma_pct"), n=mm_.get("n"))
                    if ad != "kapali" and mm0 and mm0.get("wmape_pct") is not None and mm_.get("wmape_pct") is not None and (mm_.get("n") or 0) >= asgari \
                            and mm_["wmape_pct"] > mm0["wmape_pct"]:
                        s["mevsimsel_bozulma"].append({"ay": ay, "wmape_fark_pt": sayi(mm_["wmape_pct"] - mm0["wmape_pct"]), "n": mm_["n"]})
            s["ay"][ay] = satir
        return s

    for ad, _s, _k in SENARYOLAR:
        senaryolar[ad] = _satir(ad, cikti[ad]["p_ac_kw"].astype(float), p_ref, m_ref, (None if ad == "kapali" else carpan[ad]))
    if hsu_cikti is not None:
        p_h0 = hsu_cikti["ref"]["p_ac_kw"].astype(float)
        senaryolar["hsu_kirlenme"] = _satir("hsu_kirlenme", hsu_cikti["hsu"]["p_ac_kw"].astype(float), p_h0,
                                            _olcum_metrikleri(olcum_kw, p_h0, gunduz, kapasite_kwp, aralik_dk), hsu_cikti["oran"].where(gunduz),
                                            {"referans": "ölçülmüş-POA girişinden kapalı koşu (oran 1)", "urun_baglantisi": "yok"})
    elif pm2_5 is not None or pm10 is not None:
        senaryolar["hsu_kirlenme"] = {"durum": "belirsiz", "neden": f"hsu: {g['hsu']['durum']} — {g['hsu']['neden']}", "kwh": None, "kwh_fark": None,
                                      "gereken_girdi": ["hsu"], "urun_baglantisi": "yok"}
    gece = ~gunduz
    return {"kunye": kunye, "kalibrasyon": "sabit — tüm senaryolar aynı santral parametreleriyle", "birimler": {"guc": "kW", "enerji": "kWh", "yagis": "mm/sa", "kar": "cm/sa taze kar",
                                                                                                             "parcacik": "µg/m³", "fark": "senaryo − kapalı referans"},
            "saat": {"toplam": int(len(idx)), "gunduz": int(gunduz.sum()), "gece": int(gece.sum()),
                     "gece_cikti_sifir": bool(all(float(cikti[a]["p_ac_kw"][gece].abs().max() or 0.0) <= 1e-9 for a in cikti)) if gece.any() else None},
            "girdi": g, "cift_carpan_kontrolu": kontrol, "senaryolar": senaryolar, "olcum_var": olcum_kw is not None,
            "aktivasyon": "kapalı — soiling_model / kar_model ve bayraklar değişmez; bu çıktı ölçümdür, etkinleştirme önerisi değildir"}


def yeniden_uyarlama_deneyi(meteo, spec, olcum_kw: pd.Series, *, kapasite_kwp: float, egitim_orani: float = 0.6, tz: str = PIYASA_TZ,
                            aralik_dk: int = 60, kunye: dict | None = None) -> dict:
    """AYRI deney: verim (η) YALNIZ eğitim döneminde, senaryo başına yeniden uyarlanır (ürünün `calibrate_from_scada` yoluyla); sınama dönemi
    dokunulmamıştır. Soru: kayıp modeli açılınca verim kaybı ne kadar telafi ediyor (η yükseliyor mu), kelepçeye dayanıyor mu ve ayrılmış
    veride sonuç iyileşiyor mu, kötüleşiyor mu? `telafi_orani` ≈ 1: model kaybı kadar η artışı (model, verimin zaten taşıdığı payı yeniden
    dağıtıyor); ≈ 0: η değişmedi."""
    from pvquant.io.scada import SCADAData
    from pvquant.pipeline.calibration import calibrate_from_scada
    from pvquant.pipeline.forecast import forecast_7day
    from pvquant.services import calib_service as cs
    g = girdi_denetimi(meteo, spec)
    olc = pd.to_numeric(olcum_kw, errors="coerce").sort_index()
    idx = meteo.ghi.index
    kesim = idx[int(len(idx) * float(egitim_orani))]
    egitim = olc[olc.index < kesim]
    scada_e = SCADAData(power_kw=egitim, energy_kwh=None, poa_irradiance=None, temp_ambient=None, temp_module=None, wind_speed=None,
                        plant_name="t5-g", timestep_minutes=aralik_dk)
    lo, hi = cs.ETA_BOS_KELEPCE
    asgari = _asgari_gunduz_saat()
    out = {"kunye": kunye, "dilimler": {"egitim": {"bas": idx.min().isoformat(), "bit": kesim.isoformat(), "olcum_saat": int(egitim.notna().sum())},
                                        "sinama": {"bas": kesim.isoformat(), "bit": idx.max().isoformat(), "olcum_saat": int(olc[olc.index >= kesim].notna().sum())}},
           "eta_kelepce": [lo, hi], "senaryolar": {}, "not": "verim yalnız eğitim döneminde uyarlandı; sınama dönemi seçime ve uyarlamaya girmedi",
           "aktivasyon": "kapalı — deney sonucu ayar değiştirmez"}
    uyarli: dict[str, object] = {}
    for ad, s, k in SENARYOLAR:
        gerek = _gerekenler(ad)
        kotu = [x for x in gerek if g[x]["durum"] != "gecerli"]
        if kotu:
            out["senaryolar"][ad] = {"durum": "belirsiz", "neden": "; ".join(f"{x}: {g[x]['durum']} — {g[x]['neden']}" for x in kotu)}
            continue
        sp = dataclasses.replace(spec, soiling_model=s, kar_model=k)
        try:
            cr = calibrate_from_scada(scada=scada_e, historical_meteo=meteo, plant=sp, fit_bg=True, fit_eta_bos=True, clean_outliers=True, threshold_kw=ESIK_KW)
        except ValueError as e:
            out["senaryolar"][ad] = {"durum": "belirsiz", "neden": f"eğitim döneminde uyarlama yapılamadı: {str(e)[:160]}"}
            continue
        uyarli[ad] = cr
    if "kapali" not in uyarli:
        out["hata"] = "kapalı referans uyarlanamadı; deney ölçülemedi"
        return out
    cr0 = uyarli["kapali"]
    p0_tum = forecast_7day(meteo, cr0.plant).hourly
    gunduz = p0_tum["poa_global"].astype(float) > GUNDUZ_POA_WM2
    sinama_m = pd.Series(idx >= kesim, index=idx)
    egitim_m = ~sinama_m

    def _olc(p: pd.Series, maske: pd.Series) -> dict | None:
        return _olcum_metrikleri(olc[olc.index.isin(idx[maske.values])], p[maske], gunduz[maske], kapasite_kwp, aralik_dk)

    m0 = _olc(p0_tum["p_ac_kw"].astype(float), sinama_m)
    for ad, s, k in SENARYOLAR:
        if ad not in uyarli:
            continue
        cr = uyarli[ad]
        p_uyarli = forecast_7day(meteo, cr.plant).hourly["p_ac_kw"].astype(float)
        p_sabit = forecast_7day(meteo, dataclasses.replace(cr0.plant, soiling_model=s, kar_model=k)).hourly["p_ac_kw"].astype(float)
        e0 = float(p0_tum["p_ac_kw"][egitim_m].sum())
        kayip = (1.0 - float(p_sabit[egitim_m].sum()) / e0) if e0 > 0 else None            # eğitim döneminde modelin öngördüğü enerji kaybı
        eta, eta0 = float(cr.eta_bos), float(cr0.eta_bos)
        beklenen = (1.0 / (1.0 - kayip) - 1.0) if kayip not in (None, 1.0) else None
        telafi = ((eta / eta0 - 1.0) / beklenen) if beklenen and abs(beklenen) > 1e-9 else None
        ms, mu = _olc(p_sabit, sinama_m), _olc(p_uyarli, sinama_m)
        n = (mu or {}).get("n") or 0
        satir = {"durum": "olculdu" if n >= asgari else "belirsiz", "neden": (None if n >= asgari else f"sınama döneminde ortak gündüz saati {n} < {asgari}: gözlem yetersiz"),
                 "eta_bos": sayi(eta), "eta_degisim_pct": sayi((eta / eta0 - 1.0) * 100.0), "egitim_model_kaybi_pct": sayi(kayip * 100.0 if kayip is not None else None),
                 "telafi_orani": sayi(telafi), "sinira_dayandi": bool(eta <= lo + 1e-6 or eta >= hi - 1e-6), "egitim_temiz_saat": int(cr.n_valid_hours or 0),
                 "sinama": {"sabit_kalibrasyon": ms, "yeniden_uyarlanmis": mu, "kapali_referans": m0},
                 "sinama_wmape_fark_pt": None, "ayrilmis_veride": None}
        if ad != "kapali" and n >= asgari and mu and m0 and mu.get("wmape_pct") is not None and m0.get("wmape_pct") is not None:
            f = float(mu["wmape_pct"]) - float(m0["wmape_pct"])
            satir.update(sinama_wmape_fark_pt=sayi(f), ayrilmis_veride=("kotulesti" if f > 0 else "iyilesti" if f < 0 else "degismedi"))
        out["senaryolar"][ad] = satir
    return out
