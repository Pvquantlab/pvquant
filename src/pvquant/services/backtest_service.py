"""v2.253 — Dalga 2.8a: konformal katmanın rolling-origin (kayan başlangıç) geriye dönük sınavı.

Her başlangıç t0 için: q̂ yalnız t0'dan ÖNCEKİ günlerden öğrenilir, sonraki test_gun güne uygulanır;
ham ve kalibre bandın PICP'si ve normalize genişliği raporlanır. Sızıntı yok (test günleri öğrenmeye girmez).
Cevapladığı soru: 'gece öğrenilen düzeltme ertesi haftaya taşınıyor mu?' — kalibre PICP hedef 0,80'e ham'dan
daha yakınsa katman işe yarıyor demektir. Model çekirdeğine dokunmaz.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.services.konformal_service import q_hat_hesapla_df, uygula_df
from pvquant.services.karne_kurali import gunduz_maskesi as _gm   # v2.568: tek gündüz eşiği

HEDEF = 0.80


def _picp(y, lo, hi):
    ok = y.notna() & lo.notna() & hi.notna()
    return float(((y >= lo) & (y <= hi))[ok].mean()) if ok.any() else np.nan


def konformal_backtest_df(df: pd.DataFrame, capacity_kwp: float, egitim_gun: int = 21, test_gun: int = 7, adim_gun: int = 7,
                          alpha: float = 0.2) -> pd.DataFrame:
    """SAF. df: ts_utc, power_kw, p50, p10, p90 (ham). Satır/başlangıç: n_test, picp_ham, picp_kal, bant_ham_n, bant_kal_n, q_ort."""
    bos = pd.DataFrame(columns=["baslangic", "n_test", "picp_ham", "picp_kal", "bant_ham_n", "bant_kal_n", "q_ort"])
    if df is None or df.empty:
        return bos
    d = df.dropna(subset=["power_kw", "p10", "p90"]).copy()
    d["ts_utc"] = pd.to_datetime(d["ts_utc"], utc=True); d = d.sort_values("ts_utc")
    d = d[_gm(d.power_kw, capacity_kwp)]   # v2.568: tek gündüz eşiği
    if d.empty:
        return bos
    gun0 = d.ts_utc.min().normalize(); son = d.ts_utc.max()
    satir = []; t0 = gun0 + pd.Timedelta(days=egitim_gun)
    while t0 + pd.Timedelta(days=test_gun) <= son + pd.Timedelta(hours=1):
        eg = d[d.ts_utc < t0]; te = d[(d.ts_utc >= t0) & (d.ts_utc < t0 + pd.Timedelta(days=test_gun))]
        ayar = q_hat_hesapla_df(eg, capacity_kwp, alpha=alpha)
        if ayar is not None and len(te) >= 12:
            h = pd.DataFrame({"p50_kw": te.p50.values if "p50" in te else ((te.p10 + te.p90) / 2).values,
                              "p10_kw": te.p10.values, "p90_kw": te.p90.values}, index=pd.DatetimeIndex(te.ts_utc))
            y = uygula_df(h, ayar, tavan_kw=capacity_kwp)
            ger = pd.Series(te.power_kw.values, index=h.index)
            satir.append({"baslangic": t0.date().isoformat(), "n_test": int(len(te)),
                          "picp_ham": _picp(ger, h.p10_kw, h.p90_kw), "picp_kal": _picp(ger, y.p10_kw, y.p90_kw),
                          "bant_ham_n": float((h.p90_kw - h.p10_kw).mean() / capacity_kwp),
                          "bant_kal_n": float((y.p90_kw - y.p10_kw).mean() / capacity_kwp), "q_ort": ayar["ort_q"]})
        t0 += pd.Timedelta(days=adim_gun)
    return pd.DataFrame(satir) if satir else bos


def ozet(bt: pd.DataFrame) -> dict:
    if bt.empty:
        return {"pencere": 0, "picp_ham_ort": None, "picp_kal_ort": None, "hedef": HEDEF, "hukum": "yetersiz"}
    ham, kal = float(bt.picp_ham.mean()), float(bt.picp_kal.mean())
    yakin = abs(kal - HEDEF) < abs(ham - HEDEF)
    return {"pencere": int(len(bt)), "picp_ham_ort": round(ham, 3), "picp_kal_ort": round(kal, 3), "hedef": HEDEF,
            "hukum": "kalibrasyon hedefe yaklaştırıyor" if yakin else "kalibrasyon hedefe yaklaştırmıyor"}


def konformal_backtest(tenant_id, plant: dict, gun: int = 90) -> dict:
    from pvquant.services.konformal_service import gecmis_band_df
    df = gecmis_band_df(tenant_id, plant["id"], gun)
    bt = konformal_backtest_df(df, float(plant["capacity_kwp"]))
    return {**ozet(bt), "satirlar": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()} for r in bt.to_dict("records")]}


# ---------------- v2.297: ufuk kovası sınavı ----------------
def ufuk_kova_sinavi_df(df: pd.DataFrame, capacity_kwp: float, egitim_gun: int = 30, test_gun: int = 7,
                        adim_gun: int = 7, alpha: float = 0.2) -> dict:
    """SAF. df: ts_utc, power_kw, p50, p10, p90, ufuk_saat (ham bant, 0–168 s).
    Kayan başlangıçla üç bandı kıyaslar: HAM · TEK q̂ (yalnız 0–24'ten öğrenilen eski düzen, her ufka aynı)
    · KOVA q̂ (v2.296). Cevap: kova boyutu uzak ufkun kapsamasını hedefe (0,80) yaklaştırıyor mu?"""
    from pvquant.services.konformal_service import KOVALAR, q_dizisi
    bos = {"pencere": 0, "kovalar": [], "hukum": "yetersiz"}
    if df is None or df.empty or "ufuk_saat" not in df.columns:
        return bos
    d = df.dropna(subset=["power_kw", "p10", "p90"]).copy()
    d["ts_utc"] = pd.to_datetime(d["ts_utc"], utc=True); d = d.sort_values("ts_utc")
    d = d[_gm(d.power_kw, capacity_kwp)]   # v2.568: tek gündüz eşiği
    if d.empty:
        return bos
    gun0 = d.ts_utc.min().normalize(); son = d.ts_utc.max()
    top: dict = {ad: {"n": 0, "ham": [], "tek": [], "kova": [], "bant_kova": []} for ad, _, _ in KOVALAR}
    pencere = 0
    t0 = gun0 + pd.Timedelta(days=egitim_gun)
    while t0 + pd.Timedelta(days=test_gun) <= son + pd.Timedelta(hours=1):
        eg = d[d.ts_utc < t0]; te = d[(d.ts_utc >= t0) & (d.ts_utc < t0 + pd.Timedelta(days=test_gun))]
        a_kova = q_hat_hesapla_df(eg, capacity_kwp, alpha=alpha)
        a_tek = q_hat_hesapla_df(eg[eg.ufuk_saat < 24.0].drop(columns=["ufuk_saat"]), capacity_kwp, alpha=alpha)
        t0 += pd.Timedelta(days=adim_gun)
        if a_kova is None or a_tek is None or a_kova.get("grup") != "saat_ufuk" or len(te) < 24:
            continue
        pencere += 1
        saat = pd.DatetimeIndex(te.ts_utc).hour
        q_k = q_dizisi(a_kova, saat, te.ufuk_saat.values)
        q_t = q_dizisi(a_tek, saat)
        for ad, u0, u1 in KOVALAR:
            m = (te.ufuk_saat.values >= u0) & (te.ufuk_saat.values < u1)
            if m.sum() < 12:
                continue
            y = te.power_kw.values[m]; lo = te.p10.values[m]; hi = te.p90.values[m]
            icinde = lambda l, h: float(((y >= l) & (y <= h)).mean())
            lo_t = np.clip(lo - q_t[m], 0, None); hi_t = np.clip(hi + q_t[m], None, capacity_kwp)
            lo_k = np.clip(lo - q_k[m], 0, None); hi_k = np.clip(hi + q_k[m], None, capacity_kwp)
            top[ad]["n"] += int(m.sum())
            top[ad]["ham"].append(icinde(lo, hi)); top[ad]["tek"].append(icinde(lo_t, hi_t))
            top[ad]["kova"].append(icinde(lo_k, hi_k))
            top[ad]["bant_kova"].append(float((hi_k - lo_k).mean() / capacity_kwp))
    kovalar = []
    for ad, _, _ in KOVALAR:
        v = top[ad]
        if not v["ham"]:
            continue
        kovalar.append({"kova": ad, "n": v["n"],
                        "picp_ham": round(float(np.mean(v["ham"])), 3),
                        "picp_tek": round(float(np.mean(v["tek"])), 3),
                        "picp_kova": round(float(np.mean(v["kova"])), 3),
                        "bant_kova_n": round(float(np.mean(v["bant_kova"])), 3)})
    if not kovalar:
        return bos
    uzak = [k for k in kovalar if k["kova"] != "0-24"]
    if uzak:
        yaklasan = sum(1 for k in uzak if abs(k["picp_kova"] - HEDEF) <= abs(k["picp_tek"] - HEDEF))
        hukum = ("kova boyutu uzak ufku hedefe yaklaştırıyor" if yaklasan == len(uzak)
                 else "kova boyutu uzak ufukta karışık" if yaklasan else "kova boyutu uzak ufku yaklaştırmıyor")
    else:
        hukum = "uzak ufuk örneği yok"
    return {"pencere": pencere, "kovalar": kovalar, "hedef": HEDEF, "hukum": hukum}


def ufuk_kova_sinavi(tenant_id, plant: dict, gun: int = 90) -> dict:
    from pvquant.services.konformal_service import gecmis_band_df
    df = gecmis_band_df(tenant_id, plant["id"], gun, ufuk_ust_saat=168)
    return ufuk_kova_sinavi_df(df, float(plant["capacity_kwp"]))


# ---------------- v2.503 (F-07): uzlaştırma kalemleri geri testi — 12 ay, yürürlükteki kural + karşı-olgu sütunları ----------------
DUYARLILIK_SEVIYELERI = (5.0, 8.0, 12.0, 15.0, 20.0)   # C iş kolu T1 seviyeleri (WMAPE %)


def wmape_pct(program_mw: pd.Series, gercek_mw: pd.Series) -> float | None:
    """Pencere WMAPE'si: Σ|program − gerçek| / Σ gerçek × 100 (saatlik, tüm saatler)."""
    g = gercek_mw.astype(float); top = float(g.sum())
    return (float((program_mw.astype(float) - g).abs().sum()) / top * 100.0) if top > 0 else None


def wmape_duyarlilik_df(df: pd.DataFrame, fiyat: pd.DataFrame, segment: str | None = None, ariza_sayisi: int = 0,
                        seviyeler=DUYARLILIK_SEVIYELERI, kurulu_guc_mw: float | None = None, luy_istisna: bool = False) -> dict | None:
    """v2.508 (04 #2) — SAF, VARSAYIMSAL: santralin kendi hata deseni ölçeklenerek «tahmin hatası şu WMAPE seviyesinde olsaydı» uzlaştırma
    kalemleri. Hedef w için program_w = gerçek − (gerçek − program) × (w / WMAPE_gerçek); 0 ile kurulu güç arasına kırpılır (kırpma elde
    edilen WMAPE'yi hedeften biraz saptırabilir; «wmape_elde» ayrıca verilir). C iş kolunun tohumlu AR(1)+Laplace üretecinden farkı: burada
    rastgele çekim yok, santralin gerçek hata örüntüsü korunur. Gerçek WMAPE 0 ya da üretim 0 ise None."""
    from pvquant.ext.turkiye import dengesizlik as d
    from pvquant.services.dengesizlik_service import _yon_ve_kaynak, _r0
    if df is None or df.empty:
        return None
    x = df.dropna(subset=["gercek_kw", "kgup_kw"]).copy().set_index("ts_utc")
    if x.empty:
        return None
    f = fiyat.reindex(x.index); yon, _ = _yon_ve_kaynak(f)
    ger = x["gercek_kw"].astype(float) / 1000.0; kg = x["kgup_kw"].astype(float) / 1000.0
    ptf = f["ptf"].astype(float); smf = f["smf"].astype(float)
    w0 = wmape_pct(kg, ger)
    if not w0:
        return None
    hata = ger - kg; uretim = float(ger.sum()); satirlar = []
    for w in list(seviyeler) + [round(w0, 2)]:
        gercek_satir = (w == round(w0, 2))
        prog = kg.copy() if gercek_satir else (ger - hata * (w / w0))   # gerçek seviye: program aynen (ölçek 1, yuvarlama sapması yok)
        prog = prog.clip(lower=0.0)
        if kurulu_guc_mw:
            prog = prog.clip(upper=kurulu_guc_mw)
        r = d.saatlik(prog, ger, ptf, smf, yon=yon, segment=segment, ariza_sayisi=ariza_sayisi, luy_istisna=luy_istisna)
        eksik = float(((-r["sapma"]).clip(lower=0) * (r["p_neg"] - r["ptf"])).sum()); fazla = float((r["sapma"].clip(lower=0) * (r["ptf"] - r["p_poz"])).sum())
        kup_ok = r["kupst"].notna().all(); kup = float(r["kupst"].sum()) if kup_ok else None
        toplam = (float(r["dengesizlik_maliyeti"].sum()) + kup) if kup is not None else None
        satirlar.append({"wmape_hedef": float(w), "wmape_elde": round(wmape_pct(prog, ger) or 0.0, 2), "gercek": gercek_satir,
                         "eksik_tl": _r0(eksik), "fazla_tl": _r0(fazla), "kupst_tl": (_r0(kup) if kup is not None else None),
                         "toplam_tl": (_r0(toplam) if toplam is not None else None),
                         "tl_per_mwh": (round(toplam / uretim, 1) if (toplam is not None and uretim > 0) else None)})
    satirlar.sort(key=lambda r: r["wmape_hedef"])
    return {"yontem": "santralin kendi hata deseni hedef WMAPE'ye ölçeklendi; 0 ile kurulu güç arasına kırpıldı; rastgele üretim yok",
            "wmape_gercek": round(w0, 2), "seviyeler": satirlar, "uretim_mwh": round(uretim, 1),
            "not": "Varsayımsal duyarlılık: aynı fiyat ve yön geçmişinde tahmin hatası farklı olsaydı uzlaştırma kalemleri ne olurdu. Gelecek için öngörü ya da taahhüt değildir."}


def maliyet_geri_test_df(df: pd.DataFrame, fiyat: pd.DataFrame, segment: str | None = None, ariza_sayisi: int = 0, kurulu_guc_mw: float | None = None,
                         luy_istisna: bool = False) -> dict:
    """SAF. df: ts_utc, gercek_kw, kgup_kw (D-1 15:30 öncesi koşunun P50'si), naif_kw. fiyat: ptf/smf/yon/kaynak.
    Aylık (C T4 biçimi): üretim, sapma, eksik/fazla kayıp, KÜPST, toplam, referans programa göre fark; karşı-olgu sütunları
    «2026 kuralı tüm döneme» ve «2026 + V = 100» (C iş kolu tanımı: EDT formülü + KÜPST 2026 katsayıları). Mekanizma kırılımı (C T5):
    sistem açık/fazla saatleri, B dalı, AFL dalı, V tabanı, düşük fiyat saatleri, senaryo saat sayısı. Başlık: geçmiş verinin
    VARSAYIMSAL yeniden hesabı — EPİAŞ uzlaştırma sonucu değildir."""
    from pvquant.ext.turkiye import dengesizlik as d
    from pvquant.services.dengesizlik_service import _yon_ve_kaynak, _r0, IST
    bos = {"gun_sayisi": 0, "aylar": [], "toplam": None, "mekanizma": None, "baslik": "Geçmiş verinin varsayımsal yeniden hesabı; EPİAŞ uzlaştırma sonucu değildir."}
    if df is None or df.empty:
        return bos
    x = df.dropna(subset=["gercek_kw", "kgup_kw"]).copy().set_index("ts_utc")
    if x.empty:
        return bos
    f = fiyat.reindex(x.index); yon, fiyat_ozeti = _yon_ve_kaynak(f)
    ger = x["gercek_kw"].astype(float) / 1000.0; kg = x["kgup_kw"].astype(float) / 1000.0
    ptf = f["ptf"].astype(float); smf = f["smf"].astype(float)
    ortak = dict(yon=yon, segment=segment, ariza_sayisi=ariza_sayisi, luy_istisna=luy_istisna)
    yur = d.saatlik(kg, ger, ptf, smf, **ortak)
    ko26 = d.saatlik(kg, ger, ptf, smf, karsi_olgu="2026", **ortak)
    kov = d.saatlik(kg, ger, ptf, smf, karsi_olgu="2026_V100", **ortak)
    naif_var = x["naif_kw"].notna()
    naif = d.saatlik(x.loc[naif_var, "naif_kw"].astype(float) / 1000.0, ger[naif_var], ptf[naif_var], smf[naif_var], yon=yon[naif_var], segment=segment, ariza_sayisi=ariza_sayisi, luy_istisna=luy_istisna) if naif_var.sum() >= 24 else None
    eksik = ((-yur["sapma"]).clip(lower=0) * (yur["p_neg"] - yur["ptf"]))
    fazla = (yur["sapma"].clip(lower=0) * (yur["ptf"] - yur["p_poz"]))
    yerel = yur.index.tz_convert(IST)
    ay = pd.Series(yerel.strftime("%Y-%m"), index=yur.index)
    def top(s): return s.sum(min_count=1)
    from pvquant.ext.turkiye import on_hesap as _oh
    on_m = _oh.maske(yur); on_durum = _oh.cerceve_durumu(yur)
    aylar = []
    for a, g in yur.groupby(ay):
        i = g.index
        kup = g["kupst"]; toplam = (g["dengesizlik_maliyeti"] + kup)
        aylar.append({"ay": a, "gun": int(pd.Series(i.tz_convert(IST).date).nunique()), "uretim_mwh": round(float(g["gerceklesen"].sum()), 1),
                      "sapma_mwh": round(float(g["sapma"].abs().sum()), 1),
                      "eksik_tl": _r0(top(eksik.loc[i])), "fazla_tl": _r0(top(fazla.loc[i])), "kupst_tl": _r0(top(kup)) if kup.notna().all() else None,
                      "toplam_tl": _r0(top(toplam)) if kup.notna().all() else None,
                      "karsi_2026_tl": _r0(top(ko26.loc[i, "dengesizlik_maliyeti"] + ko26.loc[i, "kupst"])) if ko26.loc[i, "kupst"].notna().all() else None,
                      "karsi_v100_tl": _r0(top(kov.loc[i, "dengesizlik_maliyeti"] + kov.loc[i, "kupst"])) if kov.loc[i, "kupst"].notna().all() else None,
                      "referans_tl": (_r0(top(naif.loc[naif.index.intersection(i), "toplam_maliyet"])) if naif is not None else None),
                      "hesaplanamayan_saat": int((g["durum"] != "ok").sum()), "kural_surumu": " | ".join(sorted(set(g["kural_surumu"])))})
        if bool(on_m.loc[i].any()):   # K-1 (M4b): 2027 teslim saati içeren ay ön hesaptır (tutarlar aynı; yalnız işaret)
            aylar[-1]["on_hesap"] = True; aylar[-1]["on_hesap_etiket"] = _oh.ETIKET; aylar[-1]["on_hesap_saat"] = int(on_m.loc[i].sum())
    kup_ok = yur["kupst"].notna().all()
    toplam = {"eksik_tl": _r0(top(eksik)), "fazla_tl": _r0(top(fazla)), "kupst_tl": _r0(top(yur["kupst"])) if kup_ok else None,
              "toplam_tl": _r0(top(yur["dengesizlik_maliyeti"] + yur["kupst"])) if kup_ok else None,
              "karsi_2026_tl": _r0(top(ko26["dengesizlik_maliyeti"] + ko26["kupst"])) if ko26["kupst"].notna().all() else None,
              "karsi_v100_tl": _r0(top(kov["dengesizlik_maliyeti"] + kov["kupst"])) if kov["kupst"].notna().all() else None,
              "referans_tl": (_r0(top(naif["toplam_maliyet"])) if naif is not None else None),
              "uretim_mwh": round(float(yur["gerceklesen"].sum()), 1), "referans_gelir_tl": _r0(top(yur["referans_gelir"]))}
    if toplam["toplam_tl"] is not None and toplam["uretim_mwh"]:
        toplam["tl_per_mwh"] = round(toplam["toplam_tl"] / toplam["uretim_mwh"], 1)
    if toplam["toplam_tl"] is not None and toplam["referans_tl"] is not None:
        toplam["referans_fark_tl"] = _r0(toplam["referans_tl"] - toplam["toplam_tl"])
    dal = yur["dal"]
    mekanizma = {"saat": int(len(yur)), "acik_saat": int((yur["yon"] == "acik").sum()), "fazla_saat": int((yur["yon"] == "fazla").sum()),
                 "dengede_saat": int((yur["yon"] == "dengede").sum()), "b_dali_saat": int((dal == "B").sum()), "afl_dali_saat": int((dal == "AFL").sum()),
                 "v_tabani_saat": int((dal == "V").sum()), "b_dali_tl": _r0(top(fazla[dal == "B"])), "afl_dali_tl": _r0(top(eksik[dal == "AFL"])),
                 "senaryo_saat": fiyat_ozeti["senaryo_saat"], "yon_varsayilan_saat": fiyat_ozeti["yon_varsayilan_saat"], "yon_eksik_saat": fiyat_ozeti["yon_eksik_saat"],
                 "hesaplanamayan_saat": int((yur["durum"] != "ok").sum())}
    duyarlilik = wmape_duyarlilik_df(df, fiyat, segment=segment, ariza_sayisi=ariza_sayisi, kurulu_guc_mw=kurulu_guc_mw, luy_istisna=luy_istisna)   # v2.508 (04 #2)
    return {"gun_sayisi": int(pd.Series(yur.index.tz_convert(IST).date).nunique()), "aylar": aylar, "toplam": toplam, "mekanizma": mekanizma,
            "duyarlilik": duyarlilik,
            "kural_surumu": " | ".join(sorted(set(yur["kural_surumu"]))), "fiyat": fiyat_ozeti,
            **({"on_hesap": on_durum} if on_durum else {}),
            "baslik": "Geçmiş verinin varsayımsal yeniden hesabı (yürürlükteki kural saat bazında); EPİAŞ uzlaştırma sonucu değildir."
                      + (f" Senaryo fiyatı kullanılan saat: {fiyat_ozeti['senaryo_saat']}." if fiyat_ozeti["senaryo_saat"] else "")
                      + (f" {_oh.NOT_GOSTERIM}" if on_durum else "")}


def maliyet_geri_test(tenant_id, plant: dict, gun: int = 365) -> dict:
    """F-07: son `gun` günün programı (D-1 15:30 öncesi koşu) ↔ gerçekleşen, yürürlükteki kural + karşı-olgu; referans = dün aynı saat."""
    from pvquant.services import dengesizlik_service as dz, piyasa_service
    df = dz.program_df(tenant_id, plant["id"], gun)
    idx = pd.DatetimeIndex(df["ts_utc"]) if not df.empty else pd.DatetimeIndex([], tz="UTC")
    fiyat = piyasa_service.fiyatlar(idx)
    seg = dz.segment_bilgisi(plant.get("params_json")); pj = dz._pj(plant.get("params_json"))
    out = maliyet_geri_test_df(df, fiyat, segment=seg["segment"], ariza_sayisi=int(pj.get("ariza_sayisi_ay") or 0),
                               kurulu_guc_mw=(float(plant.get("capacity_kwp") or 0) / 1000.0) or None, luy_istisna=bool(pj.get("luy_istisna")))
    out["pencere_gun"] = gun; out["segment"] = seg
    return out
