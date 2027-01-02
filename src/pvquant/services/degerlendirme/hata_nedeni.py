"""T5-C — G4-P4 tahmin hatasının NEDENLERİ (izole analiz; SAF: DB/ağ/yazma yok).

Kaynak: kapalı PR #33 (g4-wmape-tani, 99af353f) `retrospektif_kalibrasyon.hata_ayristir`. O araçtan taşınan parçalar: berraklık
kuşakları (KT_KUSAKLARI), parlak saatte performans çöküşü ölçütü (PR_COKME, ölçülmüş POA > 300 W/m²), zaman hizası varyantları fikri ve
«ölçülmüş POA yalnız tanı referansıdır» ilkesi. Taşınmayan: basit sabit-η vekil modeli — yerine AYNI SABİT ÜRÜN MODELİ (`forecast_7day`,
verilen PlantSpec) iki kez oynatılır: (1) tahmini ışınımla, (2) varsa ölçülmüş panel düzlemi ışınımıyla (`measured_poa`). Eski sayılar
yeni ölçüm olarak kullanılmaz.

Ayrışım TOPLAMSALDIR (saatlik, kWh; hata = tahmin − gerçekleşen, T5'in tek işareti):
    toplam = ışınım (T_nwp − T_poa) + kesinti/kısıntı (T_poa − G, kanıtlı saatler) + santral·kalan (T_poa − G, öteki saatler)
             + ayrıştırılamayan (ölçülmüş POA'sı olmayan saatlerin tamamı)
Her saat tek kovaya düşer; bileşenler kalanla birlikte asıl farkı verir (bekçi testte eşitlik). Etkiler birbirine bağımlıdır: bağımsız
yüzdeler gibi sunulmaz; yalnız kWh ve saat-bazlı mutlak katkı payı verilir.

Kanıtsız kök neden atanmaz: ölçülmüş POA yoksa neden «belirsiz» kalır. Otomatik veri kaydırma, yeniden eğitim ya da alarm YOKTUR;
zaman kayması yalnız raporlanır (ayrışım kaydırılmamış veriyle yapılır)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.services.degerlendirme.ortak import oran_pct, sayi
from pvquant.services.karne_kurali import GUNDUZ_ORAN
from pvquant.zaman import PIYASA_TZ

KT_KUSAKLARI = ((0.0, 0.3, "bulutlu"), (0.3, 0.6, "parcali"), (0.6, 0.85, "az_bulutlu"), (0.85, 1.6, "berrak"))   # PR #33 ile aynı
PR_COKME = 0.5                 # PR #33: ölçülmüş POA parlakken gerçekleşen / (aynı model, ölçülmüş POA) < 0,5 → kesinti/kısıntı/kar/gölge saati
PARLAK_POA_WM2 = 300.0         # PR #33 ile aynı
GECIKMELER = (-2, -1, 0, 1, 2)
KAYMA_ASGARI_SAAT = 48         # zaman kayması hükmü için asgari gündüz saati (tanı ölçütü; kabul eşiği değil)
KAYMA_ASGARI_IYILESME = 0.5    # en iyi gecikmenin WMAPE'si, kaydırılmamışın yarısından küçükse «kanıt var»
POA_ASGARI_KAPSAMA = 0.5       # gündüz saatlerinin en az yarısında ölçülmüş POA yoksa genel hüküm «belirsiz»
BILESENLER = ("isinim", "kesinti_kisinti", "santral_kalan", "ayristirilamayan")
GECERLI_BAYRAK = "valid"


def tekrar_oynat(meteo, spec, olculmus_poa: pd.Series | None = None) -> dict:
    """Aynı sabit model (verilen `spec`; uydurma/eğitim YOK) iki kez: tahmini ışınımla ve ölçülmüş POA ile. Döner {nwp, poa, poa_model, meta}."""
    from pvquant.pipeline.forecast import forecast_7day
    r1 = forecast_7day(meteo, spec)
    out = {"nwp": r1.hourly["p_ac_kw"].astype(float), "poa_model": r1.hourly[_poa_kolonu(r1.hourly)].astype(float), "poa": None, "meta": None}
    if olculmus_poa is not None and pd.Series(olculmus_poa).notna().any():
        r2 = forecast_7day(meteo, spec, measured_poa=pd.Series(olculmus_poa).astype(float))
        out["poa"], out["meta"] = r2.hourly["p_ac_kw"].astype(float), (r2.meta or {}).get("measured_poa")
    return out


def _poa_kolonu(h: pd.DataFrame) -> str:
    for ad in ("poa_global", "poa"):
        if ad in h.columns:
            return ad
    raise KeyError("tahmin çerçevesinde POA sütunu yok")


def _wmape(p: pd.Series, g: pd.Series):
    k = p.notna() & g.notna()
    return oran_pct((p[k] - g[k]).abs().sum(), g[k].sum()) if k.any() else None


def zaman_kaymasi(olcum: pd.Series, referans: pd.Series, esik_kw: float) -> dict:
    """Ölçüm serisini saat kaydırarak referansla WMAPE: en iyi gecikme 0 değilse ve belirgin iyileşme varsa «kanıt var». `gecikme_saat` > 0:
    ölçüm damgaları referansa göre o kadar saat GEÇ (ölçümü geri almak uyumu artırıyor). Veri KAYDIRILMAZ; yalnız raporlanır."""
    o, r = pd.to_numeric(olcum, errors="coerce").astype(float), pd.to_numeric(referans, errors="coerce").astype(float)
    sonuc = {}
    for g in GECIKMELER:
        kaymis = o.shift(-g)
        m = kaymis.notna() & r.notna() & ((kaymis > esik_kw) | (r > esik_kw))
        sonuc[g] = {"n": int(m.sum()), "wmape_pct": _wmape(r[m], kaymis[m]) if m.any() else None}
    sifir = sonuc[0]["wmape_pct"]
    aday = {g: v["wmape_pct"] for g, v in sonuc.items() if v["wmape_pct"] is not None}
    en_iyi = min(aday, key=lambda g: (aday[g], abs(g))) if aday else 0
    kanit = bool(en_iyi != 0 and sifir not in (None, 0.0) and sonuc[en_iyi]["n"] >= KAYMA_ASGARI_SAAT and aday[en_iyi] <= KAYMA_ASGARI_IYILESME * sifir)
    return {"gecikmeler": {f"{g:+d}": v for g, v in sonuc.items()}, "en_iyi_gecikme_saat": int(en_iyi), "kanit": "var" if kanit else "yok",
            "gecikme_saat": int(en_iyi) if kanit else 0,
            "not": "kaydırma uygulanmadı; ayrışım özgün damgalarla yapıldı" if kanit else "anlamlı zaman kayması kanıtı yok"}


def _grupla(df: pd.DataFrame, anahtar: pd.Series) -> dict:
    out = {}
    for k, g in df.groupby(anahtar):
        out[str(k)] = {"saat": len(g), "gercek_kwh": float(g["gercek"].sum()), "toplam_hata_kwh": float(g["toplam"].sum()),
                       **{b + "_kwh": float(g[b].sum()) for b in BILESENLER}, "wmape_pct": oran_pct(g["toplam"].abs().sum(), g["gercek"].sum())}
    return out


def hata_nedenleri(olcum: pd.DataFrame, meteo, spec, *, kapasite_kwp: float, tz: str = PIYASA_TZ, aralik_dk: int = 60, kunye: dict | None = None) -> dict:
    """`olcum`: UTC saat indeksli çerçeve — power_kw (zorunlu), poa_wm2 (ölçülmüş panel düzlemi ışınımı; isteğe bağlı), flag (kalite bayrağı;
    isteğe bağlı), kesinti (bool; olay kaydından gelen kesinti/kısıntı işareti; isteğe bağlı). `meteo`: tahmin anındaki MeteoData (aynı indeks).
    Döner: bileşenler (kWh), saatlik/aylık/berraklık kırılımı, zaman hizası, kanıt düzeyli nedenler. Hiçbir şey yazmaz, kaydırmaz, eğitmez."""
    o = olcum.copy()
    if not isinstance(o.index, pd.DatetimeIndex):
        o.index = pd.to_datetime(o.index, utc=True)
    o.index = o.index.tz_localize("UTC") if o.index.tz is None else o.index.tz_convert("UTC")
    poa_olc = pd.to_numeric(o["poa_wm2"], errors="coerce").astype(float) if "poa_wm2" in o.columns else pd.Series(np.nan, index=o.index)
    t = tekrar_oynat(meteo, spec, poa_olc if poa_olc.notna().any() else None)
    idx = o.index.intersection(t["nwp"].index)
    g = pd.to_numeric(o["power_kw"], errors="coerce").astype(float).reindex(idx)
    bayrak = o["flag"].reindex(idx).fillna(GECERLI_BAYRAK).astype(str) if "flag" in o.columns else pd.Series(GECERLI_BAYRAK, index=idx)
    olay = o["kesinti"].reindex(idx).fillna(False).astype(bool) if "kesinti" in o.columns else pd.Series(False, index=idx)
    t_nwp = t["nwp"].reindex(idx)
    poa_olc = poa_olc.reindex(idx)
    sensor_reddi = bool(t["meta"] and "YOK SAYILDI" in str(t["meta"]))
    poa_var = poa_olc.notna() & (t["poa"] is not None) & (not sensor_reddi)
    t_poa = (t["poa"].reindex(idx) if t["poa"] is not None else pd.Series(np.nan, index=idx)).where(poa_var)
    esik = GUNDUZ_ORAN * float(kapasite_kwp)
    olcum_var = g.notna()
    kalite_disi = olcum_var & (bayrak != GECERLI_BAYRAK) & ~olay
    aktif = olcum_var & ~kalite_disi & ((g > esik) | (t_nwp > esik) | (t_poa.fillna(0.0) > esik))     # gündüz: ölçüm YA DA tahmin eşiğin üstünde (kesinti saatleri düşmesin)
    kat = aralik_dk / 60.0
    toplam = ((t_nwp - g) * kat).where(aktif)
    isinim = ((t_nwp - t_poa) * kat).where(aktif & poa_var)
    santral = ((t_poa - g) * kat).where(aktif & poa_var)
    pr = (g / t_poa.where(t_poa > 0)).where(poa_var)
    cokme = aktif & poa_var & (((poa_olc > PARLAK_POA_WM2) & (pr < PR_COKME)) | olay)
    df = pd.DataFrame({"gercek": (g * kat).where(aktif), "toplam": toplam, "isinim": isinim.fillna(0.0).where(aktif),
                       "kesinti_kisinti": santral.where(cokme).fillna(0.0).where(aktif), "santral_kalan": santral.where(~cokme).fillna(0.0).where(aktif),
                       "ayristirilamayan": toplam.where(aktif & ~poa_var).fillna(0.0).where(aktif)}).loc[aktif.values]
    n = len(df)
    bil = {b: float(df[b].sum()) for b in BILESENLER} if n else dict.fromkeys(BILESENLER, 0.0)
    toplam_kwh = float(df["toplam"].sum()) if n else 0.0
    mutlak = {b: float(df[b].abs().sum()) for b in BILESENLER} if n else dict.fromkeys(BILESENLER, 0.0)
    mt = sum(mutlak.values())
    yerel = df.index.tz_convert(tz) if n else df.index
    # berraklık: ölçülmüş POA varsa ölçülenin, yoksa tahmini ışınımın açık-gök modeline oranı
    kt_kaynak, kt = "yok", pd.Series(np.nan, index=df.index)
    try:
        import pvlib
        cs = pvlib.location.Location(float(spec.latitude), float(spec.longitude)).get_clearsky(df.index + pd.Timedelta(minutes=30), model="ineichen")["ghi"]
        cs.index = df.index
        ghi = pd.to_numeric(meteo.ghi, errors="coerce").reindex(df.index)
        kt_tahmin = (ghi / cs.where(cs > 20)).clip(0, 1.6)
        if poa_var.reindex(df.index).any():
            oran = (poa_olc.reindex(df.index) / t["poa_model"].reindex(df.index).where(t["poa_model"].reindex(df.index) > 20))
            kt, kt_kaynak = (kt_tahmin * oran).clip(0, 1.6).where(poa_var.reindex(df.index), kt_tahmin), "olculmus_poa"
        else:
            kt, kt_kaynak = kt_tahmin, "tahmini_isinim"
    except Exception:   # açık-gök hesabı yapılamazsa kırılım boş kalır (uydurma yok)
        pass
    kusak = pd.Series("bilinmiyor", index=df.index, dtype=object)
    for alt, ust, ad in KT_KUSAKLARI:
        kusak[(kt > alt) & (kt <= ust)] = ad
    # zaman hizası: (a) üretim ölçümü ↔ aynı model/ölçülmüş POA (yoksa tahmini ışınım), (b) ölçülmüş POA ↔ model POA (ışınım tarafı)
    ref_guc = t_poa.where(poa_var, t_nwp)
    kayma_guc = zaman_kaymasi(g.where(~kalite_disi), ref_guc, esik)
    kayma_isinim = (zaman_kaymasi(poa_olc, t["poa_model"].reindex(idx), 20.0) if poa_var.any() else {"kanit": "belirsiz", "gecikme_saat": 0, "not": "ölçülmüş POA yok"})
    # nedenler (kanıt düzeyi ile)
    gunduz_n = int(aktif.sum())
    poa_kapsama = (float((aktif & poa_var).sum()) / gunduz_n) if gunduz_n else 0.0
    yeterli_poa = poa_kapsama >= POA_ASGARI_KAPSAMA
    gercek_kwh = float(df["gercek"].sum()) if n else 0.0

    def _neden(ad, kwh, kanit, gerekce, saat=None):
        return {"neden": ad, "hata_kwh": sayi(kwh), "gercege_orani_pct": oran_pct(kwh, gercek_kwh), "kanit": kanit, "gerekce": gerekce, "saat": saat}
    nedenler = [
        _neden("isinim_ve_hava_tahmini", bil["isinim"] if yeterli_poa else None, "var" if yeterli_poa else "belirsiz",
               "aynı model tahmini ışınım ve ölçülmüş POA ile oynatıldı; fark ışınım girdisinden" if yeterli_poa else
               ("ölçülmüş POA sensör akıl kontrolünden geçmedi (motor yok saydı)" if sensor_reddi else "ölçülmüş POA yok ya da kapsaması yetersiz — ışınım payı ayrılamaz"),
               int((aktif & poa_var).sum())),
        _neden("kesinti_kisinti", bil["kesinti_kisinti"], "var" if int(cokme.sum()) else "yok",
               f"parlak saatte (ölçülmüş POA > {PARLAK_POA_WM2:g} W/m²) üretim/model oranı < {PR_COKME:g} ya da olay kaydı işaretli" if int(cokme.sum()) else "çöküş saati ya da olay işareti yok",
               int(cokme.sum())),
        _neden("santral_kayiplari_kalan", bil["santral_kalan"] if yeterli_poa else None, "var" if yeterli_poa else "belirsiz",
               "ölçülmüş POA ile aynı model − gerçekleşen (kesinti saatleri hariç): kirlenme, kalibrasyon sapması, modellenmeyen kayıp ve açıklanamayan kalan birlikte"
               if yeterli_poa else "ölçülmüş POA olmadan santral tarafı ışınım hatasından ayrılamaz", int((aktif & poa_var & ~cokme).sum())),
        _neden("olcum_kalitesi", None, "var" if int(kalite_disi.sum()) else "yok",
               "geçerli olmayan kalite bayraklı saatler ayrışıma alınmadı (sayı aşağıda); bu saatlerin hatası hiçbir nedene yazılmadı", int(kalite_disi.sum())),
        _neden("zaman_kaymasi", None, kayma_guc["kanit"], (f"üretim ölçümü referansa göre {kayma_guc['gecikme_saat']:+d} saat kaymış görünüyor; " if kayma_guc["kanit"] == "var" else "") + kayma_guc["not"]),
        _neden("ayristirilamayan", bil["ayristirilamayan"], "belirsiz" if abs(bil["ayristirilamayan"]) > 0 else "yok",
               "ölçülmüş POA'sı olmayan saatlerin hatası; neden atanmadı", int((aktif & ~poa_var).sum())),
    ]
    if not n:
        baskin, hukum = None, "değerlendirilecek gündüz saati yok"
    elif kayma_guc["kanit"] == "var":
        baskin, hukum = "zaman_kaymasi", "önce zaman damgası uyumu doğrulanmalı; kayma düzeltilmeden bileşen payları güvenilir değildir"
    elif not yeterli_poa:
        baskin, hukum = None, "neden belirsiz: ölçülmüş panel düzlemi ışınımı olmadan ışınım ve santral payı ayrılamaz"
    else:
        aday = {"isinim_ve_hava_tahmini": mutlak["isinim"], "kesinti_kisinti": mutlak["kesinti_kisinti"], "santral_kayiplari_kalan": mutlak["santral_kalan"]}
        buyuk = max(aday, key=lambda k: aday[k])
        anlamli = gercek_kwh > 0 and aday[buyuk] / gercek_kwh * 100.0 >= 1.0
        baskin = buyuk if anlamli else None
        hukum = (f"en büyük mutlak katkı: {buyuk}" if anlamli else "belirgin hata nedeni yok (bileşenlerin her biri gerçekleşenin %1'inin altında)")
    return {
        "kunye": kunye, "isaret": "hata = tahmin − gerçekleşen (kWh); pozitif = fazla tahmin",
        "saat": {"gunduz": gunduz_n, "olcum_eksik": int((~olcum_var).sum()), "kalite_disi": int(kalite_disi.sum()), "olculmus_poa_var": int((aktif & poa_var).sum()),
                 "olculmus_poa_kapsama_pct": poa_kapsama * 100.0, "kesinti_kisinti": int(cokme.sum())},
        "gercek_kwh": gercek_kwh, "toplam_hata_kwh": toplam_kwh, "wmape_pct": oran_pct(float(df["toplam"].abs().sum()) if n else 0.0, gercek_kwh),
        "sapma_pct": oran_pct(toplam_kwh, gercek_kwh),
        "bilesenler_kwh": bil, "toplamsal_kontrol_kwh": toplam_kwh - sum(bil.values()),
        "mutlak_katki": {"kwh": mutlak, "pay_pct": {b: (mutlak[b] / mt * 100.0 if mt > 0 else None) for b in BILESENLER},
                         "not": "saat bazlı mutlak katkı payı; etkiler bağımsız değildir, işaretli bileşenler bilesenler_kwh içindedir"},
        "saatlik": _grupla(df, pd.Series(yerel.hour, index=df.index)) if n else {}, "aylik": _grupla(df, pd.Series(yerel.strftime("%Y-%m"), index=df.index)) if n else {},
        "berraklik": {"kaynak": kt_kaynak, "kusaklar": _grupla(df, kusak) if n else {}},
        "zaman_hizasi": {"uretim_olcumu": kayma_guc, "isinim": kayma_isinim},
        "olculmus_poa": {"durum": "motor_yok_saydi" if sensor_reddi else ("var" if poa_var.any() else "yok"), "motor_notu": t["meta"]},
        "nedenler": nedenler, "baskin_neden": baskin, "hukum": hukum,
        "yan_etki": "yok — veri kaydırılmadı, model yeniden eğitilmedi, alarm üretilmedi, kayıt yazılmadı",
    }
