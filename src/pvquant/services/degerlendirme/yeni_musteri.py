"""T5-D — yeni müşteri kalibrasyonu ADAY akışı (deney yolu; etkin kayıt YAZMAZ).

Santral ilk tanımlandığında (ölçüm yok) ve veri biriktikçe yeniden çalıştırılabilen değerlendirme: künye ve veri denetimi → kullanılabilir
saat/gün → açık sorunlar → önerilen mod + neden → eksik kanıt → sonraki adım. Aday uydurma ürünün KENDİ yollarıyla ölçülür
(`calibrate_from_scada`, `calib_service._kronolojik_holdout`, `calib_service.mod_b_kapisi`); eşikler ve kapı değişmez, burada yeni kabul
eşiği tanımlanmaz. Çıktı öneridir: `calibrations`, `ml_models`, ayar ya da bayrak yazılmaz; aktivasyon yoktur.

Kurallar: ölçümsüz yeni santralde parametreler yeterliyse Mod A başlangıcı; gerçek veri biriktikçe MEVCUT Mod B kalite kapısıyla aday
uyarlama; yeterli temiz saatte C gölge DEĞERLENDİRMESİNE uygunluk (C önerilmez — gölge ve aktivasyon ayrı kararlardır). Yalnız gün sayısı
mod yükseltmez: kapı saat/holdout/sapma üzerinden işler. Var olan iyi model zayıf adayla değiştirilmez (challenger toleransı kapının
kendisindedir). Bölge bilgisi başka müşterinin katsayısını aktarmak için KULLANILMAZ: girdi yalnız bu santralin künyesi ve ölçümüdür."""
from __future__ import annotations

import hashlib
import json
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from pvquant.services.degerlendirme.ortak import sayi
from pvquant.services.karne_kurali import GUNDUZ_ORAN

MOD_C_ASGARI_TEMIZ_SAAT = 500      # models_v2/hybrid_residual.calibrate içindeki `min_hours = 500` ile aynı (bekçi testte kaynak pini)
GECERLI_BAYRAK = "valid"
# Veri denetimi ölçütleri (tanı; kabul eşiği değildir — yalnız «açık sorun» üretir)
KAPASITE_ASIM_ORAN = 1.3           # ölçülen tepe / kurulu güç bunun üstündeyse kapasite ya da birim hatalı
BIRIM_W_ORAN = (300.0, 3000.0)     # tepe/kapasite bu aralıktaysa veri W olabilir (kW beklenir)
BIRIM_MW_ORAN = (0.0003, 0.003)    # tepe/kapasite bu aralıktaysa veri MW olabilir
DUSUK_TEPE_ORAN = 0.25             # ≥ DUSUK_TEPE_ASGARI_GUN gün içinde tepe/kapasite bunun altındaysa kapasite fazla girilmiş olabilir
DUSUK_TEPE_ASGARI_GUN = 14
CIHAZ_DEGISIM_ORAN = 0.25          # günlük (ölçüm/model) oranının iki dönem medyanı arasındaki göreli fark
CIHAZ_DEGISIM_ASGARI_GUN = 7       # her iki yanda en az bu kadar değerlendirilebilir gün


def _pj(plant: dict) -> dict:
    v = plant.get("params_json") or {}
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            v = {}
    return v if isinstance(v, dict) else {}


def _sorun(kod: str, duzey: str, mesaj: str, **kanit) -> dict:
    return {"kod": kod, "duzey": duzey, "mesaj": mesaj, "kanit": kanit or None}


def kunye_denetimi(plant: dict) -> list[dict]:
    """Zorunlu santral bilgileri: kapasite, konum, saat dilimi, eğim/yön, izleyici tipi, ölçüm sınırı. Eksik zorunlu bilgi «engel»dir ve
    kullanıcıya bildirilir; varsayılanla çalışan alan «uyarı»dır (sessiz kabul yok)."""
    s: list[dict] = []
    kap = sayi(plant.get("capacity_kwp"))
    if kap is None or kap <= 0:
        s.append(_sorun("kapasite_eksik", "engel", "Kurulu güç (kWp) tanımlı değil ya da geçersiz"))
    lat, lon = sayi(plant.get("lat")), sayi(plant.get("lon"))
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        s.append(_sorun("konum_eksik", "engel", "Enlem/boylam tanımlı değil ya da geçersiz"))
    try:
        ZoneInfo(str(plant.get("tz") or ""))
    except Exception:
        s.append(_sorun("saat_dilimi_eksik", "engel", "Santral saat dilimi (IANA adı) tanımlı değil ya da geçersiz", deger=plant.get("tz")))
    pj = _pj(plant)
    izleyici = pj.get("izleyici")
    if izleyici not in (None, "sabit", "tek_eksen"):
        s.append(_sorun("izleyici_gecersiz", "engel", "İzleyici tipi tanınmıyor (sabit | tek_eksen)", deger=izleyici))
    elif izleyici is None:
        s.append(_sorun("izleyici_varsayilan", "uyari", "İzleyici tipi girilmemiş; model sabit eğim varsayımıyla çalışır"))
    tilt, az = sayi(plant.get("tilt")), sayi(plant.get("azimuth"))
    if izleyici != "tek_eksen" and (tilt is None or not 0 <= tilt <= 90):
        s.append(_sorun("egim_eksik", "engel", "Panel eğimi tanımlı değil ya da 0–90° dışında", deger=plant.get("tilt")))
    if az is None or not 0 <= az <= 360:
        s.append(_sorun("yon_eksik", "engel", "Panel yönü (azimut) tanımlı değil ya da 0–360° dışında", deger=plant.get("azimuth")))
    if not pj.get("olcum_siniri"):
        s.append(_sorun("olcum_siniri_eksik", "uyari", "Ölçüm sınırı (evirici AC / santral brüt / bağlantı noktası / uzlaştırma sayacı) girilmemiş; "
                        "ölçüm ile tahminin aynı noktayı temsil ettiği doğrulanamaz"))
    return s


def olcum_denetimi(olcum: pd.DataFrame | None, kapasite_kwp: float | None) -> tuple[pd.DataFrame, dict, list[dict]]:
    """Ölçüm çerçevesi (UTC indeks; power_kw, isteğe bağlı flag/poa_wm2) → (temiz çerçeve, özet, sorunlar). Yinelenen damga: aynı değerliler
    tekilleştirilir, çelişkililer ATILIR (hangisinin doğru olduğu bilinemez). Eksik saat sıfır sayılmaz."""
    sorun: list[dict] = []
    bos = pd.DataFrame(columns=["power_kw"], index=pd.DatetimeIndex([], tz="UTC"))
    ozet = {"satir": 0, "ilk": None, "son": None, "takvim_gunu": 0, "aralik_dk": None, "beklenen_saat": 0, "eksik_saat": 0, "en_uzun_bosluk_saat": 0,
            "yinelenen_satir": 0, "celiskili_damga": 0, "gecerli_saat": 0, "gunduz_saat": 0, "gunduz_gun": 0, "tepe_kw": None, "tepe_kapasite_orani": None}
    if olcum is None or len(olcum) == 0 or "power_kw" not in olcum.columns:
        return bos, ozet, sorun
    d = olcum.copy()
    if not isinstance(d.index, pd.DatetimeIndex):
        d.index = pd.to_datetime(d.index, utc=True)
    d.index = d.index.tz_localize("UTC") if d.index.tz is None else d.index.tz_convert("UTC")
    d = d.sort_index(kind="mergesort")
    d["power_kw"] = pd.to_numeric(d["power_kw"], errors="coerce").astype(float)
    ozet["satir"] = len(d)
    yinelenen = d.index.duplicated(keep=False)
    if yinelenen.any():
        g = d.loc[yinelenen, "power_kw"].groupby(level=0)
        celiskili = g.transform(lambda s: (s.max() - s.min()) > 1e-9 or (s.isna().any() and s.notna().any())).astype(bool)
        cel_damga = d.index[yinelenen][celiskili.values].unique()
        ozet["yinelenen_satir"], ozet["celiskili_damga"] = int(yinelenen.sum()), len(cel_damga)
        d = d[~d.index.isin(cel_damga)]
        d = d[~d.index.duplicated(keep="first")]
        sorun.append(_sorun("yinelenen_veri", "uyari", f"{ozet['yinelenen_satir']} yinelenen satır: aynı değerliler tekilleştirildi, "
                            f"{ozet['celiskili_damga']} çelişkili damga değerlendirmeden çıkarıldı", celiskili_damga=ozet["celiskili_damga"]))
    if d.empty:
        return bos, ozet, sorun
    adim = pd.Series(d.index).diff().dropna()
    aralik = float(adim.median().total_seconds() / 60.0) if len(adim) else None
    ozet.update(ilk=d.index.min().isoformat(), son=d.index.max().isoformat(), aralik_dk=aralik,
                takvim_gunu=int((d.index.max() - d.index.min()).total_seconds() // 86400) + 1)
    if aralik is not None and abs(aralik - 60.0) > 1e-6:
        sorun.append(_sorun("aralik_saatlik_degil", "engel", f"Ölçüm aralığı {aralik:g} dakika; değerlendirme saatlik (60 dk) veriyle yapılır — yükleme yolundan saatliğe çevrilmeli",
                            aralik_dk=aralik))
    beklenen = pd.date_range(d.index.min().floor("h"), d.index.max().floor("h"), freq="h")
    eksik = beklenen.difference(d.index.floor("h"))
    ozet["beklenen_saat"], ozet["eksik_saat"] = len(beklenen), len(eksik)
    if len(adim):
        ozet["en_uzun_bosluk_saat"] = int(max(adim.max().total_seconds() // 3600 - 1, 0))
    if len(eksik) and len(eksik) / len(beklenen) > 0.05:
        sorun.append(_sorun("veri_boslugu", "uyari", f"{len(eksik)} saat eksik (beklenenin %{len(eksik) / len(beklenen) * 100:.0f}'i); en uzun boşluk {ozet['en_uzun_bosluk_saat']} saat. "
                            "Eksik saat sıfır sayılmaz", eksik_saat=len(eksik), en_uzun_bosluk_saat=ozet["en_uzun_bosluk_saat"]))
    bayrak = d["flag"].fillna(GECERLI_BAYRAK).astype(str) if "flag" in d.columns else pd.Series(GECERLI_BAYRAK, index=d.index)
    gecerli = d["power_kw"].notna() & (bayrak == GECERLI_BAYRAK)
    kap = sayi(kapasite_kwp)
    gunduz = gecerli & (d["power_kw"] > GUNDUZ_ORAN * kap) if kap else gecerli & False
    ozet["gecerli_saat"], ozet["gunduz_saat"] = int(gecerli.sum()), int(gunduz.sum())
    ozet["gunduz_gun"] = int(pd.Index(d.index[gunduz.values].date).nunique()) if gunduz.any() else 0
    tepe = float(d.loc[gecerli, "power_kw"].quantile(0.999)) if gecerli.any() else None
    ozet["tepe_kw"] = tepe
    if kap and tepe is not None and tepe > 0:
        oran = tepe / kap
        ozet["tepe_kapasite_orani"] = oran
        gun_n = int(pd.Index(d.index[gecerli.values].date).nunique())
        if BIRIM_W_ORAN[0] <= oran <= BIRIM_W_ORAN[1]:
            sorun.append(_sorun("birim_hatasi", "engel", f"Ölçülen tepe kurulu gücün {oran:.0f} katı: veri W olabilir (kW bekleniyor)", tepe_kw=tepe, oran=oran))
        elif BIRIM_MW_ORAN[0] <= oran <= BIRIM_MW_ORAN[1]:
            sorun.append(_sorun("birim_hatasi", "engel", f"Ölçülen tepe kurulu gücün binde {oran * 1000:.1f}'i: veri MW olabilir (kW bekleniyor)", tepe_kw=tepe, oran=oran))
        elif oran > KAPASITE_ASIM_ORAN:
            sorun.append(_sorun("kapasite_hatali", "engel", f"Ölçülen tepe ({tepe:.0f} kW) kurulu gücün %{oran * 100:.0f}'i: kurulu güç eksik girilmiş ya da birim hatalı",
                                tepe_kw=tepe, oran=oran))
        elif oran < DUSUK_TEPE_ORAN and gun_n >= DUSUK_TEPE_ASGARI_GUN:
            sorun.append(_sorun("kapasite_hatali", "engel", f"{gun_n} günde ölçülen tepe kurulu gücün yalnız %{oran * 100:.0f}'i: kurulu güç fazla girilmiş, kısmi devrede ya da birim hatalı",
                                tepe_kw=tepe, oran=oran, gun=gun_n))
    return d.loc[gecerli.values], ozet, sorun


def cihaz_degisimi(olcum_kw: pd.Series, model_kw: pd.Series, kapasite_kwp: float) -> dict:
    """Günlük (ölçüm / aynı model) enerji oranında kalıcı düzey değişimi: hava etkisi modelle arındırılır. Yalnız şüphe üretir; veri kırpılmaz."""
    ortak = olcum_kw.index.intersection(model_kw.index)
    o, m = olcum_kw.reindex(ortak), model_kw.reindex(ortak)
    gun_o, gun_m = o.groupby(ortak.date).sum(min_count=6), m.groupby(ortak.date).sum()
    oran = (gun_o / gun_m.where(gun_m > 0.5 * float(kapasite_kwp))).dropna()     # yeterli güneşli günler
    out = {"durum": "yok", "gun": len(oran), "tarih": None, "onceki_oran": None, "sonraki_oran": None}
    k = CIHAZ_DEGISIM_ASGARI_GUN
    if len(oran) < 2 * k:
        out["durum"] = "yetersiz_veri"
        return out
    v = oran.values
    en = None   # (maliyet, i, onceki medyan, sonraki medyan): iki dönemin kendi medyanından mutlak sapma toplamını en aza indiren kesim
    for i in range(k, len(v) - k + 1):
        a, b = float(np.median(v[:i])), float(np.median(v[i:]))
        maliyet = float(np.abs(v[:i] - a).sum() + np.abs(v[i:] - b).sum())
        if en is None or maliyet < en[0] - 1e-12:
            en = (maliyet, i, a, b)
    if en is not None:
        _m, i, a, b = en
        fark = abs(b - a) / max(abs(a), 1e-9)
        yayilim = float(np.median(np.abs(v[:i] - a)) + np.median(np.abs(v[i:] - b)))
        if fark >= CIHAZ_DEGISIM_ORAN and abs(b - a) > 3.0 * max(yayilim, 1e-9):     # düzey farkı iki dönemin iç oynaklığından belirgin büyük
            out.update(durum="suphe", tarih=str(oran.index[i]), onceki_oran=a, sonraki_oran=b, goreli_fark=fark)
    return out


def _parmak_izi(nesne) -> str:
    return hashlib.sha256(json.dumps(nesne, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def aday_degerlendir(plant: dict, olcum: pd.DataFrame | None, meteo=None, *, mevcut: dict | None = None, kunye: dict | None = None) -> dict:
    """Aday akışının tek çağrısı (SAF: DB/ağ yok; `meteo` ölçüm dönemini kapsayan MeteoData, ölçüm yoksa gerekmez).
    `mevcut`: santralin etkin kalibrasyonu varsa {"mode", "holdout_wmape_pct", "kalibrasyon_id"} — zayıf aday onu değiştiremez.
    Döner: kullanilabilir, sorunlar, onerilen_mod (A | B | None), neden, aday (geçici uydurma ölçümü), c_golge, eksik_kanit, sonraki_adim."""
    from pvquant.services import calib_service as cs
    sorunlar = kunye_denetimi(plant)
    kap = sayi(plant.get("capacity_kwp"))
    temiz, ozet, veri_sorun = olcum_denetimi(olcum, kap)
    sorunlar += veri_sorun
    mevcut_mod = (mevcut or {}).get("mode")
    out = {"kunye": kunye, "kullanilabilir": {"saat": ozet["gunduz_saat"], "gun": ozet["gunduz_gun"], "gecerli_saat": ozet["gecerli_saat"], "takvim_gunu": ozet["takvim_gunu"]},
           "olcum": ozet, "sorunlar": sorunlar, "mevcut": mevcut or None, "onerilen_mod": None, "neden": None, "aday": None,
           "c_golge": {"uygun": False, "neden": "aday Mod B kalibrasyonu yok"}, "eksik_kanit": [], "sonraki_adim": None,
           "yazma": "yok — etkin kalibrasyon, model ve ayar değişmez; sonuç öneridir",
           "bolge_katsayisi_aktarimi": "yok — yalnız bu santralin künyesi ve ölçümü kullanıldı"}
    engeller = [s for s in sorunlar if s["duzey"] == "engel"]
    kunye_engeli = [s for s in engeller if s["kod"] in ("kapasite_eksik", "konum_eksik", "saat_dilimi_eksik", "izleyici_gecersiz", "egim_eksik", "yon_eksik")]
    if kunye_engeli:
        out.update(onerilen_mod=mevcut_mod, neden="zorunlu santral bilgisi eksik: " + "; ".join(s["mesaj"] for s in kunye_engeli),
                   eksik_kanit=[s["kod"] for s in kunye_engeli], sonraki_adim="Eksik santral bilgilerini tamamlayın; tamamlanınca değerlendirme yeniden çalıştırılır")
        return out
    if ozet["gunduz_saat"] == 0 and not [s for s in engeller if s["kod"] in ("birim_hatasi", "kapasite_hatali", "aralik_saatlik_degil")]:
        out.update(onerilen_mod=mevcut_mod or "A", neden="ölçüm yok; santral parametreleri fizik modeliyle (Mod A) başlamaya yeterli",
                   eksik_kanit=["gerçek üretim ölçümü"],
                   sonraki_adim=f"Saatlik üretim ölçümü biriktirin; Mod B adayı mevcut kapıyla değerlendirilir (≥ {cs.MOD_B_ASGARI_SAAT} temiz gündüz saati, "
                                f"örneklem dışı dilim ≥ {cs.MOD_B_HOLDOUT_ASGARI_SAAT} saat ve ≥ {cs.MOD_B_HOLDOUT_ASGARI_GUN} gün)")
        return out
    if engeller:
        out.update(onerilen_mod=mevcut_mod or "A", neden="ölçüm verisi aday uydurmaya uygun değil: " + "; ".join(s["mesaj"] for s in engeller),
                   eksik_kanit=[s["kod"] for s in engeller], sonraki_adim="Veri sorununu giderin (birim, kurulu güç ya da aralık); ölçüm bu hâliyle kalibrasyona alınmaz")
        return out
    if meteo is None:
        out.update(onerilen_mod=mevcut_mod or "A", neden="ölçüm dönemi için meteoroloji verisi verilmedi; aday uydurma yapılamadı", eksik_kanit=["ölçüm dönemi meteorolojisi"],
                   sonraki_adim="Ölçüm dönemini kapsayan meteoroloji serisiyle yeniden çalıştırın")
        return out
    # ---- geçici aday uydurma (ürün yollarıyla; kayıt yok) ----
    from pvquant.io.scada import SCADAData
    from pvquant.pipeline.calibration import calibrate_from_scada
    from pvquant.pipeline.forecast import forecast_7day
    spec = cs._plant_spec(plant)
    pw = temiz["power_kw"].astype(float)
    poa = temiz["poa_wm2"].astype(float) if "poa_wm2" in temiz.columns and temiz["poa_wm2"].notna().any() else None
    scada = SCADAData(power_kw=pw, energy_kwh=None, poa_irradiance=poa, temp_ambient=None, temp_module=None, wind_speed=None,
                      plant_name=str(plant.get("name") or "aday"), timestep_minutes=60)
    try:
        model_kw = forecast_7day(meteo, spec).hourly["p_ac_kw"].astype(float)
        cd = cihaz_degisimi(pw, model_kw, kap)
    except Exception as e:   # tanı yardımcı; akışı düşürmez
        cd = {"durum": "hesaplanamadi", "hata": type(e).__name__}
    if cd.get("durum") == "suphe":
        sorunlar.append(_sorun("cihaz_degisimi_suphesi", "uyari", f"{cd['tarih']} civarında ölçüm/model oranı {cd['onceki_oran']:.2f} → {cd['sonraki_oran']:.2f}: "
                               "cihaz, kapasite ya da ölçüm noktası değişmiş olabilir; teyit edilmeden aday kalibrasyon önerilmez", **cd))
    aday = {"uyduruldu": False, "eta_bos": None, "bg": None, "temiz_gunduz_saat": None, "sapma_pct": None, "holdout": None, "kapi": None, "parmak_izi": None}
    out["aday"] = aday
    out["cihaz_degisimi"] = cd
    try:
        cr = calibrate_from_scada(scada=scada, historical_meteo=meteo, plant=spec, fit_bg=True, fit_eta_bos=True, clean_outliers=True)
    except ValueError as e:
        out.update(onerilen_mod=mevcut_mod or "A", neden=f"Mod B adayı uydurulamadı: {str(e)[:200]}", eksik_kanit=["yeterli temiz gündüz ölçümü"],
                   sonraki_adim="Ölçüm biriktikçe yeniden değerlendirin; o zamana dek mevcut mod korunur")
        aday["kapi"] = {"gecti": False, "sebep": f"uydurma yapılamadı: {str(e)[:200]}"}
        return out
    holdout = cs._kronolojik_holdout(scada, meteo, spec)
    sapma = getattr(cr.validation_after, "total_deviation_pct", None)
    onceki = (mevcut or {}).get("holdout_wmape_pct") if mevcut_mod in ("B", "C") else None
    ok, kapi_neden = cs.mod_b_kapisi(cr.n_valid_hours, holdout.get("wmape_holdout_pct"), sapma, onceki_holdout_wmape_pct=onceki, eta_bos=cr.eta_bos,
                                     holdout_saat=holdout.get("holdout_saat"), holdout_gun=cs.holdout_gun_sayisi(holdout))
    aday.update(uyduruldu=True, eta_bos=sayi(cr.eta_bos), bg=sayi(cr.bg), temiz_gunduz_saat=int(cr.n_valid_hours or 0), sapma_pct=sayi(sapma),
                holdout={k: holdout.get(k) for k in ("wmape_holdout_pct", "holdout_saat", "holdout_egitim_saat", "holdout_bas", "holdout_bit", "holdout_not", "poa_kaynagi")},
                kapi={"gecti": bool(ok), "sebep": kapi_neden, "kural": "calib_service.mod_b_kapisi (eşikler değişmedi)"})
    aday["parmak_izi"] = _parmak_izi({"eta_bos": aday["eta_bos"], "bg": aday["bg"], "n": aday["temiz_gunduz_saat"], "sapma": aday["sapma_pct"],
                                      "holdout": aday["holdout"]["wmape_holdout_pct"], "holdout_bas": aday["holdout"]["holdout_bas"]})
    supheli = cd.get("durum") == "suphe"
    if ok and not supheli:
        out.update(onerilen_mod="B", neden=f"Mod B adayı mevcut kalite kapısını geçti ({kapi_neden}); örneklem dışı WMAPE %{holdout['wmape_holdout_pct']:.1f}"
                   + (f", etkin kalibrasyon %{float(onceki):.1f}" if onceki is not None else ""),
                   sonraki_adim="Aday yalnız ölçüldü. Kalibrasyonun kaydı ve kullanımı ayrı yetkili adımdır (kalibrasyon çalıştırma); bu değerlendirme kayıt yazmaz")
    else:
        neden = ("cihaz değişimi şüphesi teyit edilmeden aday önerilmez" if (ok and supheli) else f"Mod B adayı kapıdan geçmedi: {kapi_neden}")
        out.update(onerilen_mod=mevcut_mod or "A", neden=neden + ("; etkin kalibrasyon korunur" if mevcut_mod in ("B", "C") else "; fizik modeli (Mod A) sürer"),
                   sonraki_adim="Ölçüm biriktikçe ya da sorun giderilince yeniden değerlendirin")
        out["eksik_kanit"].append("kapıyı geçen Mod B adayı")
    b_var = (ok and not supheli) or mevcut_mod in ("B", "C")
    n_temiz = int(cr.n_valid_hours or 0)
    if b_var and n_temiz >= MOD_C_ASGARI_TEMIZ_SAAT:
        out["c_golge"] = {"uygun": True, "temiz_gunduz_saat": n_temiz, "asgari": MOD_C_ASGARI_TEMIZ_SAAT,
                          "neden": "temiz gündüz saati hibrit eğitim asgarisini karşılıyor; C yalnız GÖLGE değerlendirmesine adaydır (müşteriye sunum ayrı onay ve aktivasyon ister)"}
    else:
        out["c_golge"] = {"uygun": False, "temiz_gunduz_saat": n_temiz, "asgari": MOD_C_ASGARI_TEMIZ_SAAT,
                          "neden": ("Mod B kalibrasyonu yok" if not b_var else f"temiz gündüz saati {n_temiz} < {MOD_C_ASGARI_TEMIZ_SAAT}")}
        out["eksik_kanit"].append("C gölge değerlendirmesi için yeterli temiz saat ve Mod B kalibrasyonu")
    out["eksik_kanit"].append("gerçek saha kanıtı (ileriye dönük gözlem); bu değerlendirme geçmişe dönük ölçümdür")
    return out


def artan_pencere(plant: dict, olcum: pd.DataFrame, meteo, kesim_gunleri=(7, 14, 30, 90), ileri_gun: int = 7, *, mevcut: dict | None = None) -> list[dict]:
    """Artan zaman pencereli doğrulama: her kesimde YALNIZ kesimden önceki ölçümle değerlendirme + (aday uydurulduysa) kesimden sonraki
    `ileri_gun` günün tahmini ve hatası. Kesimden sonraki ölçümler o kesimin parametre/önerisine giremez (bekçi testte kanıt)."""
    from pvquant.pipeline.forecast import forecast_7day
    from pvquant.services import calib_service as cs
    d = olcum.copy()
    d.index = pd.to_datetime(d.index, utc=True)
    ilk = d.index.min().floor("D")
    out = []
    for gun in kesim_gunleri:
        kesim = ilk + pd.Timedelta(days=int(gun))
        r = aday_degerlendir(plant, d[d.index < kesim] if gun > 0 else None, meteo, mevcut=mevcut)
        satir = {"gun": int(gun), "kesim": kesim.isoformat(), "onerilen_mod": r["onerilen_mod"], "neden": r["neden"], "kullanilabilir": r["kullanilabilir"],
                 "aday_parmak_izi": (r["aday"] or {}).get("parmak_izi"), "kapi": (r["aday"] or {}).get("kapi"), "c_golge_uygun": r["c_golge"]["uygun"], "ileri": None}
        a = r.get("aday") or {}
        ileri = d[(d.index >= kesim) & (d.index < kesim + pd.Timedelta(days=ileri_gun))]["power_kw"].astype(float).dropna()
        if len(ileri):
            spec = cs._plant_spec(plant)
            if a.get("uyduruldu") and r["onerilen_mod"] == "B":
                import dataclasses
                spec = dataclasses.replace(spec, eta_bos=a["eta_bos"], **({"bifacial_gain_geometric": a["bg"]} if a.get("bg") is not None else {}))
            tahmin = forecast_7day(meteo, spec).hourly["p_ac_kw"].reindex(ileri.index).astype(float)
            m = ileri > GUNDUZ_ORAN * float(plant["capacity_kwp"])
            satir["ileri"] = {"saat": int(m.sum()), "mod": r["onerilen_mod"] or "A",
                              "wmape_pct": (float((tahmin[m] - ileri[m]).abs().sum() / ileri[m].sum() * 100.0) if m.any() and ileri[m].sum() > 0 else None),
                              "tahmin_parmak_izi": _parmak_izi([round(float(x), 6) for x in tahmin.fillna(-1.0).values])}
        out.append(satir)
    return out


def santral_degerlendir(tenant_id, plant: dict, meteo_getir, *, veri_turu: str = "gecmise_donuk") -> dict:
    """DB (salt okunur): santralin saatlik ölçümü ve etkin kalibrasyonu okunur, aday akışı çalıştırılır. Yazma YOK (bekçi DB testinde parmak izi).
    `meteo_getir(plant, index)` çağıran verir (deney yolunda ağ çağrısı burada yapılmaz)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import calib_service as cs
    from pvquant.services.degerlendirme.ortak import kunye as _kunye
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text("SELECT ts_utc, power_kw, poa_wm2, flag FROM scada_hourly WHERE plant_id=:p ORDER BY ts_utc"), s.connection(),
                         params={"p": plant["id"]}, parse_dates=["ts_utc"])
    mevcut = None
    ak = cs.aktif_kalibrasyon(tenant_id, plant["id"])
    if ak is not None:
        ak = dict(ak._mapping) if hasattr(ak, "_mapping") else dict(ak)
        mevcut = {"mode": ak.get("mode"), "kalibrasyon_id": str(ak.get("id")) if ak.get("id") else None, "holdout_wmape_pct": cs.onceki_aktif_holdout(tenant_id, plant["id"])}
    olcum = None
    md = None
    if not df.empty:
        df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
        olcum = df.set_index("ts_utc")
        md = meteo_getir(plant, olcum.index)
    k = _kunye(tenant_id=tenant_id, plant_id=plant["id"], veri_turu=veri_turu, hedef_bas=(olcum.index.min() if olcum is not None else None),
               hedef_bit=(olcum.index.max() if olcum is not None else None), saat_dilimi=plant.get("tz"), kaynak="scada_hourly + etkin kalibrasyon (salt okunur)",
               kalibrasyon_id=(mevcut or {}).get("kalibrasyon_id"))
    return aday_degerlendir(plant, olcum, md, mevcut=mevcut, kunye=k)
