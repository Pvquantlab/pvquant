"""Faz 3 tur 2 P5 — PORTFÖY PROGRAM SERVİSİ (03 §4.4 madde 5–6, §4.6 `GET /v1/portfoyler/{id}/program`, `.../senaryo/{kod}/santral-programi`).

Kesim durumu (`kgup.teslim_durumu` + kural tablosu kesimi), taslak (bildirilen KGÜP › program kuralı P50 — KGÜP sürüm arşivi bu sürümde yok, F-06),
portföy bandı PROGRAM kuralıyla (ZR-12) ve o kuralın sınavı, FD-13 kapısı (TL yalnız üç koşul birlikte: aynı kural ve ufuk, saatlik sınav ≥ 30 gün ve %70–90,
günlük toplam sınavı ≥ 30 gün ve %70–90; eksik koşul neden metninde adlandırılır), dört program seçeneği (`portfoy_senaryo`), PTF kaynağı («PTF tahmini»
etiketi), yön ⟂ üretim hatası varsayımının duyarlılığı (meta). Otomatik işlem YOK (FD-15): hiçbir şey bildirilmez, yazılmaz; senaryo yalnız KGÜP sayfasının
taslağı ya da toplayıcı dosyası olarak açılır. Sıfır uydurulmaz (FD-16): eksik tahmin/fiyat → «—» + neden."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from pvquant.ext.platform import finans as fn
from pvquant.ext.platform import portfoy_senaryo as ps
from pvquant.ext.platform import risk_motoru as rm
from pvquant.services import istek_onbellegi as _io
from pvquant.ext.tahmin import portfoy_belirsizlik as pb
from pvquant.ext.turkiye import kgup as kg
from pvquant.ext.turkiye import kurallar as kr
from pvquant.services import dengesizlik_service as ds
from pvquant.services import piyasa_service
from pvquant.services import portfoy_revizyon_service as rv
from pvquant.services import portfoy_tahmin_service as pt
from pvquant.services import portfoy_varlik_service as pv

SURUM = "2026-12-04"
KURAL = "program"          # ZR-12 / FD-12: risk ve senaryo bandı program kesimi öncesi tahminle
UFUK_GUN = 1               # FD-13(a): sınav ufku 1 gün ileri; 2–3 gün için ayrı sınav yok → TL yok
HEDEFLER = ("yarin", "bugun")
GECMIS_GUN = 60
N_SENARYO = 600
TUR_MOTOR = {"dsg": "dsg", "toplayici": "toplayici", "analitik": "analitik"}
KOSUL_AD = {"kural_ufuk": "aynı yayın kuralı ve ufuk", "saatlik": "saatlik aralık sınavı", "gunluk": "günlük toplam aralık sınavı"}
NOT_KARAR = "Karar desteğidir; PVQuant KGÜP bildirmez, teklif vermez, EPİAŞ/TPYS'ye yazmaz. Seçenek yalnız KGÜP sayfasında taslak ya da toplayıcı dosyası olarak açılır."
NOT_FARK = "Seçenekler arasındaki fark senaryo farkıdır, kazanç vaadi değildir."


def _r(v, n=3):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else round(float(v), n)


# ---------------------------------------------------------------- FD-13 kapısı (saf)
def kapi(kural: str, ufuk_gun: int, sinav: dict | None, sinav_kurali: str | None, sinav_ufuk: int | None, gunluk: dict | None,
         min_gun: int = pb.DOGRULAMA_GUN, aralik: tuple[float, float] = pb.PICP_ARALIK) -> dict:
    """FD-13: TL gösterim koşulu. Döner {acik, kosul{kural_ufuk, saatlik, gunluk}, neden, sinav_saatlik{pct, gun}, sinav_gunluk{pct, gun}}.
    Neden metni kalan (sağlanmayan) koşulları adlandırır (AT-41)."""
    def _gecer(m):
        return bool(m) and m.get("picp80") is not None and int(m.get("n_gun") or 0) >= min_gun and aralik[0] <= float(m["picp80"]) <= aralik[1]
    kural_ufuk = bool(sinav) and sinav_kurali == kural and (sinav_ufuk or UFUK_GUN) == ufuk_gun and ufuk_gun <= UFUK_GUN
    saatlik = kural_ufuk and _gecer(sinav)
    gunluk_ok = kural_ufuk and _gecer(gunluk)
    nedenler = []
    if not kural_ufuk:
        if not sinav:
            nedenler.append(f"{KOSUL_AD['kural_ufuk']}: «{pt.KURAL_AD.get(kural, kural)}» kuralı için kapsama sınavı yok")
        elif sinav_kurali != kural:
            nedenler.append(f"{KOSUL_AD['kural_ufuk']}: sınav «{pt.KURAL_AD.get(sinav_kurali, sinav_kurali)}» bandına ait, bant «{pt.KURAL_AD.get(kural, kural)}»")
        else:
            nedenler.append(f"{KOSUL_AD['kural_ufuk']}: {ufuk_gun}. gün ufku için ayrı sınav yok (sınav ufku {sinav_ufuk or UFUK_GUN} gün)")
    else:
        for ad, m in (("saatlik", sinav), ("gunluk", gunluk)):
            if _gecer(m):
                continue
            if not m or m.get("picp80") is None:
                nedenler.append(f"{KOSUL_AD[ad]} yok")
            elif int(m.get("n_gun") or 0) < min_gun:
                nedenler.append(f"{KOSUL_AD[ad]} {int(m['n_gun'])} gün, en az {min_gun} gün gerekir")
            else:
                nedenler.append(f"{KOSUL_AD[ad]} %{str(round(float(m['picp80']), 1)).replace('.', ',')}, kabul bandı dışında (%{aralik[0]:.0f}–%{aralik[1]:.0f})")
    acik = kural_ufuk and saatlik and gunluk_ok
    return {"acik": bool(acik), "kosul": {"kural_ufuk": bool(kural_ufuk), "saatlik": bool(saatlik), "gunluk": bool(gunluk_ok)},
            "neden": None if acik else "; ".join(nedenler),
            "sinav_saatlik": {"pct": (sinav or {}).get("picp80"), "gun": (sinav or {}).get("n_gun")} if sinav else None,
            "sinav_gunluk": {"pct": (gunluk or {}).get("picp80"), "gun": (gunluk or {}).get("n_gun")} if gunluk else None,
            "kural": kural, "ufuk_gun": ufuk_gun, "esik": {"min_gun": min_gun, "picp_aralik": list(aralik)}}


# ---------------------------------------------------------------- yardımcılar
def _an(simdi) -> pd.Timestamp:
    t = pd.Timestamp(simdi) if simdi is not None else pd.Timestamp.now(tz="UTC")
    return t.tz_convert(fn.IST_AD) if t.tz is not None else t.tz_localize(fn.IST_AD)


def _kesim(gun: date, tz: str, t: pd.Timestamp) -> dict:
    (h, m), dayanak = kr.kgup_kesim(gun)
    son = pd.Timestamp(gun - timedelta(days=1), tz=tz).replace(hour=h, minute=m)
    gecti = t.tz_convert(tz) >= son
    td = kg.teslim_durumu(t)
    gi = rv.gun_ici_penceresi(t) if gecti else None
    return {"son": son.isoformat(timespec="minutes"), "kalan_dk": (0 if gecti else int((son - t.tz_convert(tz)) / pd.Timedelta(minutes=1))), "gecti": bool(gecti),
            "dayanak": dayanak, "teslim_penceresi": td, "gun_ici": gi, "hedef_gun": gun.isoformat()}


def _ptf_kaynagi(fiyat: pd.DataFrame) -> tuple[pd.Series, pd.Series, dict]:
    ptf = pd.to_numeric(fiyat["ptf"], errors="coerce"); kaynak = fiyat["kaynak"].fillna("senaryo").astype(str) if "kaynak" in fiyat else pd.Series("senaryo", index=fiyat.index)
    tahmin = ~kaynak.isin(["epias", "epias_gop"])
    oz = rv.fiyat_ozeti(fiyat)
    oz["ptf_tahmin_saat"] = int(tahmin.sum())
    oz["etiket"] = ("EPİAŞ gün öncesi PTF" if oz["ptf_tahmin_saat"] == 0 else "PTF tahmini (gün öncesi piyasası yayımlanmadı; senaryo fiyatı)" if oz["epias_saat"] == 0
                    else f"karışık: {oz['ptf_tahmin_saat']} saat PTF tahmini")
    return ptf, tahmin, oz


def _hazirla_cekirdek(tenant_id, portfoy_id, hedef: str, t: pd.Timestamp, n_senaryo: int, tohum: int) -> dict:
    bugun = t.date(); gun = bugun + timedelta(days=1) if hedef == "yarin" else bugun
    plants = pt.santraller(tenant_id, portfoy_id, gun)
    if not plants:
        return {"durum": "uye_yok", "santral": 0, "hedef": hedef, "gun": gun.isoformat()}
    p_bilgi = pv.portfoy(tenant_id, portfoy_id, gun)
    tur = p_bilgi["tur"]; motor = TUR_MOTOR.get(tur, "analitik")
    tz = pt._portfoy_tz(plants)
    bas, bit = pt._utc(gun, tz), pt._utc(gun + timedelta(days=1), tz)
    if hedef == "bugun":
        bas = max(bas, t.tz_convert("UTC").floor("h").to_pydatetime())
    izgara = pd.date_range(bas, bit, freq="h", inclusive="left", tz="UTC")
    if len(izgara) == 0:
        return {"durum": "saat_yok", "santral": len(plants), "hedef": hedef, "gun": gun.isoformat(), "not": "Pencerede kalan saat yok."}
    kesim = _kesim(gun, tz, t)
    # santral bantları (program kuralı) ve taslak
    kant, taslak, taslak_kaynak, tahmin_yok, kaps, katilimci, segment, kat, ariza, luy = {}, {}, {}, [], {}, {}, {}, {}, {}, {}
    for p in plants:
        ad = p["name"]; pj = ds._pj(p.get("params_json")); sb = ds.segment_bilgisi(pj)
        tdf, _ = pt.tahmin_sec(tenant_id, p, bas, bit, KURAL)
        if tdf is None or tdf.empty:
            tahmin_yok.append(ad); continue
        q = tdf.reindex(izgara) / 1000.0
        if q["p50"].isna().all():
            tahmin_yok.append(ad); continue
        kant[ad] = {"p10": q["p10"].to_numpy(float), "p50": q["p50"].to_numpy(float), "p90": q["p90"].to_numpy(float)}
        try:
            bil = ds.bildirilen_serisi(tenant_id, p["id"], pj, 2).reindex(izgara).astype(float)
        except Exception:   # noqa: BLE001
            bil = pd.Series(np.nan, index=izgara)
        taslak[ad] = bil.where(bil.notna(), q["p50"]).to_numpy(float)
        taslak_kaynak[ad] = {"bildirilen_saat": int(bil.notna().sum()), "p50_saat": int(bil.isna().sum() - q["p50"].isna().sum()), "kaynak": "bildirilen" if bil.notna().all() else ("karisik" if bil.notna().any() else "program_p50")}
        kaps[ad] = float(p.get("capacity_kwp") or 0.0) / 1000.0
        katilimci[ad] = sb.get("piyasa_katilimcisi") or ad
        segment[ad] = sb.get("segment"); kat[ad] = ds.katsayilar(pj); ariza[ad] = int(pj.get("ariza_sayisi") or 0); luy[ad] = bool(pj.get("luy_istisna"))
    out = {"durum": "ok", "portfoy_id": str(portfoy_id), "portfoy": {"ad": p_bilgi["ad"], "tur": tur}, "hedef": hedef, "gun": gun.isoformat(), "tz": tz, "kural": KURAL,
           "kural_ad": pt.KURAL_AD[KURAL], "santral": len(plants), "tahmin_yok": tahmin_yok, "kesim": kesim, "motor": motor, "n_senaryo": n_senaryo, "tohum": tohum}
    if not kant:
        return {**out, "durum": "tahmin_yok", "not": "Program kuralıyla yayımlanmış tahmin yok; beklenti ve senaryo hesaplanamadı."}
    # ρ (gün öncesi artıklarından, yerel gün) ve portföy bandı
    A, _ = pt.artik_gecmisi(tenant_id, plants, pt._utc(bugun - timedelta(days=GECMIS_GUN), tz), pt._utc(bugun, tz), "gun_oncesi")
    A = A.reindex(columns=list(kant)) if not A.empty else None
    ko = pb.korelasyon(A, tz=tz)
    h = pb.hizala({ad: pd.DataFrame({k: v for k, v in kant[ad].items()}, index=izgara) * 1000.0 for ad in kant})
    bant = pb.saatlik_bant(h, ko["rho"], {ad: kaps[ad] * 1000.0 for ad in kant}).reindex(izgara) / 1000.0
    # fiyat ve yön
    fiyat = piyasa_service.fiyatlar(izgara)
    ptf, ptf_tahmin, fiyat_oz = _ptf_kaynagi(fiyat)
    from pvquant.services import finansal_risk_service as frs
    gy = frs.gecmis_yon_ve_yayilim(tenant_id, plants[0])
    # sınav (program kuralı) ve kapı
    ks = pt.son_kapsama(tenant_id, portfoy_id, kural=KURAL)
    sinav = (ks or {}).get("metrik"); gunluk_sinav = ((ks or {}).get("meta") or {}).get("gunluk_sinav")
    k = kapi(KURAL, UFUK_GUN, sinav, ((ks or {}).get("meta") or {}).get("secim_kurali") or (KURAL if ks else None), ((ks or {}).get("meta") or {}).get("ufuk_gun"), gunluk_sinav)
    taslak_top = np.nansum(np.stack([taslak[a] for a in kant]), axis=0)
    rho_ort = None
    if ko.get("rho") is not None and len(kant) > 1:
        R = ko["rho"].to_numpy(float); rho_ort = float(R[np.triu_indices(len(R), 1)].mean())
    out.update({
        "beklenti": {"p50_mwh": _r(bant["p50"].sum(min_count=1)), "taslak_mwh": _r(float(np.nansum(taslak_top))), "fark_mwh": _r(float(bant["p50"].sum(min_count=1) - np.nansum(taslak_top))),
                     "araliklar_mwh": {"bagimsiz": {"p10": _r(bant["p10_bagimsiz"].sum(min_count=1)), "p90": _r(bant["p90_bagimsiz"].sum(min_count=1))},
                                       "bagimlilikli": {"p10": _r(bant["p10"].sum(min_count=1)), "p90": _r(bant["p90"].sum(min_count=1))},
                                       "naif": {"p10": _r(bant["p10_naif"].sum(min_count=1)), "p90": _r(bant["p90_naif"].sum(min_count=1))}},
                     "not": "Günlük aralıklar saatlik uçların toplamıdır (sınır); günlük TL aralığı yalnız kapı açıkken senaryodan verilir."},
        "guven": {"kural": KURAL, "kural_ad": pt.KURAL_AD[KURAL], "ufuk_gun": UFUK_GUN, "sinav_saatlik": k["sinav_saatlik"], "sinav_gunluk": k["sinav_gunluk"], "ort_rho": _r(rho_ort),
                  "rho_durum": ko["durum"], "rho_n_gun": ko["n_gun"], "kosul": k["kosul"], "acik": k["acik"], "neden": k["neden"], "nominal_not": pb.NOMINAL_NOT,
                  "sinav_zamani": (ks or {}).get("hesap_zamani")},
        "saatlik": [{"saat": ts.isoformat(timespec="minutes"), "p50": _r(r.p50), "p10": _r(r.p10), "p90": _r(r.p90), "taslak": _r(taslak_top[i]),
                     "ptf": _r(ptf.iloc[i], 2), "ptf_tahmin": bool(ptf_tahmin.iloc[i])} for i, (ts, r) in enumerate(bant.iterrows())],
        "taslak_kaynak": taslak_kaynak, "fiyat": fiyat_oz, "rho": {"santraller": list(kant), "matris": (ko["rho"].round(3).to_numpy().tolist() if ko.get("rho") is not None else None), "yontem": ko["yontem"]},
        "senaryolar": None, "tercih": None, "duyarlilik": None,
        "meta": {"surum": SURUM, "taslak": "bildirilen KGÜP › program kuralı P50 (KGÜP sürüm arşivi bu sürümde yok — F-06)", "karar": NOT_KARAR, "fark": NOT_FARK,
                 "uyelik_anlik": pv.uyelik_anlik(tenant_id, portfoy_id, gun), "yon": {"kaynak": gy["yon_kaynak"], "gun": gy["yon_gun"]}, "spread": gy["spread"], "spread_kaynak": gy["spread_kaynak"]}})
    if not k["acik"]:
        out["meta"]["tl_yok_nedeni"] = k["neden"]
        return out
    # senaryo motoru (yalnız kapı açıkken TL)
    bant_var = ~np.isnan(np.stack([kant[a]["p50"] for a in kant])).any(axis=0) & ptf.notna().to_numpy()
    if not bant_var.any():
        out["meta"]["tl_yok_nedeni"] = "bant ya da fiyat olan saat yok"; return out
    izg = izgara[bant_var]; H = int(bant_var.sum()); gi = np.zeros(H, dtype=int)
    kant_s = {a: {kk: v[bant_var] for kk, v in kant[a].items()} for a in kant}
    taslak_s = {a: taslak[a][bant_var] for a in kant}
    sen = ps.senaryo_uret(kant_s, ko["rho"], n=n_senaryo, tohum=tohum, ust_sinir={a: kaps[a] for a in kant if kaps[a] > 0}, gun_idx=gi)
    yon = rm.yon_senaryolari(frs._yon_tablosu(gy["yon_olasilik"], izg), gi, n_senaryo, seed=tohum + 1)
    fc = {a: rm.fiyat_cercevesi(izg, ptf, gy["spread"], kat[a], segment[a], ariza[a], luy[a], smf=None) for a in kant}
    esik = kr.parametre_cercevesi(izg)["dsg_esik"].astype(float).to_numpy() if motor == "dsg" else None
    girdi = ps.TurGirdisi(fc=fc, yon=yon, esik=esik, katilimci=(katilimci if motor == "dsg" else None))
    secenekler = ps.secenekler_kur(kant_s, taslak_s, {a: kaps[a] for a in kant if kaps[a] > 0})
    degerler = ps.secenekleri_degerlendir(motor, sen["senaryolar"], secenekler, girdi)
    pid_ad = {p["name"]: str(p["id"]) for p in plants}
    for d_ in degerler:   # FEM işareti: maliyet → eksi (santral öder)
        for kk in ("beklenen_tl", "p10_tl", "p90_tl", "p50_tl", "kayip_tl", "kupst_tl", "netlesme_farki_tl"):
            d_[kk] = round(-float(d_[kk]), 2)
        d_["p10_tl"], d_["p90_tl"] = d_["p90_tl"], d_["p10_tl"]   # maliyet kantili → tutar kantili ters sıra
        for s_ in d_["santral"]:
            s_["plant_id"] = pid_ad.get(s_["ad"]); s_["kupst_tl"] = round(-float(s_["kupst_tl"]), 2)
    terc = ps.tercih([{**d_, "beklenen_tl": -d_["beklenen_tl"], "p10_tl": -d_["p90_tl"], "p90_tl": -d_["p10_tl"]} for d_ in degerler])   # tercih maliyet (artı) dilinde
    # yön ⟂ üretim hatası duyarlılığı: geçmiş P(yön | portföy sapma işareti) varsa alternatif yön dizisiyle fark (meta)
    duyar = None
    try:
        pvs = [x for x in (ds.saatlik_pv(tenant_id, p, gun=30) for p in plants) if x is not None and not x.empty]
        if pvs:
            birles = pd.concat(pvs); sap = birles.groupby(birles.index)["sapma"].sum(); yn = birles.groupby(birles.index)["yon"].first()
            kos = ps.kosullu_yon_olasiligi(sap, yn)
            if kos:
                toplam_sapma = sen["toplam"] - np.sum(np.stack([taslak_s[a] for a in kant]), axis=0)[None, :]
                yon_alt = ps.yon_kosullu(toplam_sapma, kos, tohum=tohum + 2)
                dy = ps.yon_duyarlilik(motor, sen["senaryolar"], secenekler["taslak"], girdi, yon_alt)
                duyar = {**dy, "not": "Üretim hatası ⟂ sistem yönü varsayımı; alternatif: yön geçmiş P(yön | sapma işareti) ile çekildi. Fark bilgi amaçlı; TL seçenekleri bağımsız varsayımla.",
                         "kosullu_olasilik": {str(k_): [round(float(x), 3) for x in v] for k_, v in kos.items()}}
    except Exception as ex:   # noqa: BLE001 — duyarlılık bilgi amaçlı; hesaplanamazsa nedeni yazılır
        duyar = {"hata": f"{type(ex).__name__}: {ex}"}
    out.update({"senaryolar": degerler, "tercih": terc, "duyarlilik": duyar, "secenek_programlari": {kod: {a: [_r(x) for x in prog[a]] for a in prog} for kod, prog in secenekler.items()},
                "senaryo_saatleri": [ts.isoformat(timespec="minutes") for ts in izg], "senaryo_meta": {k_: v for k_, v in sen["meta"].items()}})
    return out


@_io.kapsamli   # 07.12 İ-6
def hazirla(tenant_id, portfoy_id, hedef: str = "yarin", simdi=None, n_senaryo: int = N_SENARYO, tohum: int = 0) -> dict:
    """Program alanı yanıtı (03 §4.6 /program). JSON'a yazılabilir (yanıt önbelleği). Hiçbir şey yazmaz."""
    if hedef not in HEDEFLER:
        raise ValueError("hedef " + "|".join(HEDEFLER))
    t = _an(simdi)
    out = _hazirla_cekirdek(tenant_id, portfoy_id, hedef, t, n_senaryo, tohum)
    # K-1 (M4b): TL senaryosu GÖSTERİLİYORSA (kapı zaten açık) ve hedef gün 2027 teslim günüyse durum eklenir — tutarlar ve kapı koşulu aynı;
    # kapı kapalıyken (senaryolar None) hiçbir şey eklenmez: etiket yeni gösterim/erişim sağlamaz.
    if out.get("senaryolar") and out.get("gun"):
        from pvquant.ext.turkiye import on_hesap as _oh
        g_ = date.fromisoformat(str(out["gun"])[:10])
        if _oh.gun_on_hesap_mi(g_):
            out["on_hesap"] = _oh.durum(g_, g_)
    return out


def santral_programi(h: dict, kod: str) -> dict:
    """SAF: `hazirla` çıktısından seçeneğin santral bazında saatlik programı (KGÜP sayfasının taslak olarak açacağı biçim; MWh). YAZMAZ."""
    if h.get("durum") != "ok" or not h.get("senaryolar"):
        return {"durum": "yok", "neden": h.get("meta", {}).get("tl_yok_nedeni") or h.get("not") or "senaryo yok", "kod": kod}
    progs = (h.get("secenek_programlari") or {}).get(kod)
    if progs is None:
        raise ValueError("kod " + "|".join(h.get("secenek_programlari") or {}))
    sec = next((s for s in h["senaryolar"] if s["kod"] == kod), None)
    pid = {s["ad"]: s.get("plant_id") for s in (sec or {}).get("santral", [])}
    saatler = h.get("senaryo_saatleri") or []
    return {"durum": "ok", "kod": kod, "ad": (sec or {}).get("ad"), "gun": h["gun"], "tz": h["tz"], "yazma": "hayır — taslak; bildirim yalnız KGÜP sayfasında kullanıcı eliyle",
            "santraller": [{"ad": a, "plant_id": pid.get(a), "toplam_mwh": _r(float(np.nansum([x for x in v if x is not None]))),
                            "saatlik": [{"saat": s, "mwh": x} for s, x in zip(saatler, v, strict=False)]} for a, v in progs.items()],
            "meta": {"surum": SURUM, "karar": NOT_KARAR}}
