"""F2 (02.12.2026) — Finansal risk ucu: gelecek günler için senaryo tabanlı beklenen EDT + KÜPST, gün/dönem kantilleri, KGÜP kantil senaryoları.

Girdiler var olan okumalardan: tahmin bandı (bagimsiz_dogrulama_service.tahmin_oku), bildirilen KGÜP (dengesizlik_service.bildirilen_serisi),
fiyat (piyasa_service.fiyatlar: D-1 PTF varsa kaynak epias_gop, yoksa senaryo), geçmiş yön/yayılım (dengesizlik_service.saatlik_pv),
katsayı/segment (dengesizlik_service). Hesap risk_motoru'nda (saf). PICP kapısı: son 30 günün bant kapsaması (portfoy_belirsizlik.kapsama_sinavi)
«dogrulandi» değilse beklenen maliyet DÖNMEZ (kalibre değil); program, bant ve varsayımlar yine döner. Sonuç kaydedilmez; nitelik «senaryo».
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from pvquant.ext.platform import risk_motoru as rm
from pvquant.ext.tahmin import portfoy_belirsizlik as pb
from pvquant.ext.turkiye import kurallar as kr
from pvquant.services import dengesizlik_service as ds
from pvquant.zaman import PIYASA_TZ

SURUM = "f2-risk-1.1"   # YH-009 (27.12.2026): `kgup_senaryolari` ufuk toplamından değil yarının saatlerinden; `kapsam` alanı eklendi
N_SENARYO = 400
GECMIS_GUN = 30
YON_ASGARI_GUN = 14
KAPI_GUN = 45   # kapı penceresi: son 45 gün içinde ≥ 30 değerlendirilebilir gün (tek eksik gün kapıyı kapatmasın; PICP eşiği değişmez)


def _tz(plant: dict) -> str:
    return plant.get("tz") or PIYASA_TZ


def _son_kosu_bandi(tahmin: pd.DataFrame, izgara: pd.DatetimeIndex) -> tuple[pd.DataFrame, dict | None]:
    """Yayımlanmış (geriye bakışlı olmayan) koşular içinde her saat için en yeni koşunun P10/P50/P90'ı (kW)."""
    from pvquant.services import karne_kurali as kk
    bos = pd.DataFrame(index=izgara, columns=["p10_kw", "p50_kw", "p90_kw"], dtype=float)
    if tahmin is None or tahmin.empty:
        return bos, None
    # T4.6 A1 (T-09): önce yayımlanma kuralı (karne ve bağımsız doğrulamayla AYNI süzgeç: gölge, geriye bakışlı etiket, backtest modeli,
    # arşiv/sentetik meteo dışarıda; NULL/yayin/elle/gun_ici içeride), sonra saat başına en yeni koşu. Girdi çerçevesi değiştirilmez.
    t = tahmin.loc[~kk.geriye_bakisli(tahmin)].copy()
    if t.empty:
        return bos, None
    t["ts_utc"] = pd.to_datetime(t["ts_utc"], utc=True); t["run_at"] = pd.to_datetime(t["run_at"], utc=True)
    son = t.sort_values(["ts_utc", "run_at"]).groupby("ts_utc").tail(1).set_index("ts_utc")
    son = son[son.index.isin(izgara)]   # künye, bandı oluşturan satırlardan (aynı uygun seçim)
    if son.empty:
        return bos, None
    b = son[["p10_kw", "p50_kw", "p90_kw"]].astype(float).reindex(izgara)
    r = son.sort_values("run_at").iloc[-1]
    return b, {"run_id": str(r.get("run_id")), "run_at": r["run_at"].isoformat(), "model": str(r.get("model")), "mode": str(r.get("mode")) if "mode" in son.columns else None}


def kapsama_kapisi(tenant_id, plant: dict, bugun: date, gun: int = KAPI_GUN) -> dict:
    """PICP80 kapısı: son `gun` günün program kuralı koşusu (D-1 15:30) bandı ↔ ölçüm. Okuma yolu Doğruluk sayfasıyla aynı; kapı yalnız «dogrulandi» ile geçer."""
    from pvquant.services import bagimsiz_dogrulama_service as bd
    tz = _tz(plant)
    bas, bit, _, _ = bd.donem(plant, gun, bugun)
    try:
        tahmin, _ = bd.tahmin_oku(tenant_id, plant["id"], bas, bit)
        sec = bd.kosu_sec(tahmin, "program", tz)
        y = bd.gecmis_olcum_oku(tenant_id, plant["id"], bas, bit, geriye_gun=0)
    except Exception as ex:
        m = pb.kapsama_sinavi(pd.DataFrame(), float(plant.get("capacity_kwp") or 1.0), tz=tz)
        return {**m, "gecti": False, "neden": f"bant kapsaması okunamadı: {type(ex).__name__}", "pencere_gun": gun}
    if sec is None or sec.empty or y is None or y.empty:
        m = pb.kapsama_sinavi(pd.DataFrame(), float(plant.get("capacity_kwp") or 1.0), tz=tz)
        return {**m, "gecti": False, "neden": "son dönemde program koşusu ya da ölçüm yok", "pencere_gun": gun}
    s = sec.copy(); s["ts_utc"] = pd.to_datetime(s["ts_utc"], utc=True); s = s.drop_duplicates("ts_utc").set_index("ts_utc")
    yy = y.copy(); yy.index = pd.to_datetime(yy.index, utc=True)
    e = pd.DataFrame({"y": yy.reindex(s.index), "p50": s["p50_kw"].astype(float), "p10": s["p10_kw"].astype(float), "p90": s["p90_kw"].astype(float)})
    m = pb.kapsama_sinavi(e, float(plant.get("capacity_kwp") or 0.0), tz=tz)
    m["gecti"] = m.get("durum") == "dogrulandi"; m["pencere_gun"] = gun
    m["neden"] = None if m["gecti"] else ("bant kapsaması kabul aralığında değil" if m.get("durum") == "dogrulanmadi" else "yeterli gün yok")
    return m


def gecmis_yon_ve_yayilim(tenant_id, plant: dict, gun: int = GECMIS_GUN) -> dict:
    """Son `gun` günün EPİAŞ yönü (saat başına olasılık, İstanbul saati) ve |SMF/PTF − 1| ortancası (yöne göre). Yetersizse varsayılan + etiket."""
    try:
        pv = ds.saatlik_pv(tenant_id, plant, gun=gun)
    except Exception:
        pv = None
    out = {"yon_olasilik": None, "yon_kaynak": "varsayilan", "yon_gun": 0, "spread": dict(rm.VARSAYILAN_SPREAD), "spread_kaynak": "varsayilan"}
    if pv is None or pv.empty or "yon" not in pv.columns:
        return out
    x = pv[pv["yon"].isin(list(rm.YONLER))].copy()
    if x.empty:
        return out
    idx = pd.DatetimeIndex(x.index)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    saat = idx.tz_convert(PIYASA_TZ).hour; gunler = pd.Series(idx.tz_convert(PIYASA_TZ).date).nunique()
    out["yon_gun"] = int(gunler)
    if gunler >= YON_ASGARI_GUN:
        tab = pd.crosstab(saat, x["yon"].values, normalize="index")
        for yn in rm.YONLER:
            if yn not in tab.columns:
                tab[yn] = 0.0
        out["yon_olasilik"] = tab[list(rm.YONLER)].reindex(range(24)).fillna(1.0 / 3).round(4); out["yon_kaynak"] = "gecmis"
    oran = (pd.to_numeric(x["smf"], errors="coerce") / pd.to_numeric(x["ptf"], errors="coerce").replace(0, np.nan)) - 1.0
    a = oran[x["yon"].values == "acik"].dropna(); f = (-oran[x["yon"].values == "fazla"]).dropna()
    if len(a) >= 24 and len(f) >= 24:
        out["spread"] = {"acik": float(np.clip(a.median(), 0.0, 1.0)), "fazla": float(np.clip(f.median(), 0.0, 1.0))}; out["spread_kaynak"] = "gecmis"
    return out


def _yon_tablosu(olasilik: pd.DataFrame | None, izgara: pd.DatetimeIndex) -> pd.DataFrame:
    saat = izgara.tz_convert(PIYASA_TZ).hour
    if olasilik is None:
        return pd.DataFrame({k: v for k, v in rm.VARSAYILAN_YON.items()}, index=izgara)
    t = olasilik.reindex(saat).reset_index(drop=True); t.index = izgara
    return t[list(rm.YONLER)].astype(float)


def _k1_isaretle(out: dict) -> dict:
    """K-1 (M4b): ufuk 2027 teslim günü içeriyorsa beklenen dengesizlik tutarı ÖN HESAPTIR — makinece okunur durum, gün satırlarında işaret ve not eklenir.
    Tutarlar ve senaryo yöntemi değişmez (çıktı zaten «senaryo» niteliğindedir); 2027 günü yoksa çıktı AYNEN döner (anahtar eklenmez)."""
    from pvquant.ext.turkiye import on_hesap as _oh
    try:
        bas = date.fromisoformat(out["ufuk"]["bas"]); bit = date.fromisoformat(out["ufuk"]["bit"])
    except (KeyError, TypeError, ValueError):
        return out
    # Bağımsız denetim düzeltmesi (23.12.2026): `ufuk.bit` HARİÇ uçtur (`_risk_hesap`: bit = bas + gün sayısı). Eskiden bir gün eklenip dâhil sayılıyordu:
    # ufku 31.12.2026'da biten çıktı 2027 günü içermediği hâlde işaretleniyor, dönem bitişi de bir gün fazla yazılıyordu.
    d_on = _oh.donem_durumu(bas, bit)
    if not d_on:
        return out
    out["on_hesap"] = d_on
    for g in out.get("gunler") or []:
        try:
            # Bağımsız denetim (23.12.2026): gün satırının anahtarı `tarih`tir (`_risk_hesap`); eski `gun` anahtarı da okunur
            if _oh.gun_on_hesap_mi(date.fromisoformat(str(g.get("tarih") or g.get("gun"))[:10])):
                g["on_hesap"] = True; g["on_hesap_etiket"] = _oh.ETIKET
        except ValueError:
            continue
    out.setdefault("notlar", []).append(f"{_oh.ETIKET}: {d_on['donem']['bas']}–{d_on['donem']['bit']} teslim günlerinin beklenen dengesizlik tutarı 2026 formülüyle hesaplandı; "
                                        "kesin toplam, uyarı eşiği ya da otomatik işlem için kullanılmaz.")
    return out


def risk(tenant_id, plant: dict, gun_ileri: int = 3, bugun: date | None = None, n_senaryo: int = N_SENARYO, seed: int = 0, simdi: datetime | None = None) -> dict:
    """Gelecek günlerin senaryo tabanlı beklenen maliyeti (`_risk_hesap`) + K-1 işareti (`_k1_isaretle`)."""
    return _k1_isaretle(_risk_hesap(tenant_id, plant, gun_ileri, bugun, n_senaryo, seed, simdi))


def _risk_hesap(tenant_id, plant: dict, gun_ileri: int = 3, bugun: date | None = None, n_senaryo: int = N_SENARYO, seed: int = 0, simdi: datetime | None = None) -> dict:
    from pvquant.services import bagimsiz_dogrulama_service as bd
    from pvquant.services import piyasa_service
    tz = _tz(plant); simdi = simdi or datetime.now(ZoneInfo(tz)); b = bugun or simdi.date()
    gun_ileri = int(max(1, min(7, gun_ileri)))
    bas_g = b + timedelta(days=1); bit_g = bas_g + timedelta(days=gun_ileri)
    bas = pd.Timestamp(bas_g, tz=tz).tz_convert("UTC"); bit = pd.Timestamp(bit_g, tz=tz).tz_convert("UTC")
    izgara = pd.date_range(bas, bit, freq="h", inclusive="left", tz="UTC")
    gun_yerel = pd.Series(izgara.tz_convert(tz).date, index=izgara)
    gun_listesi = sorted(gun_yerel.unique()); gun_idx = np.array([gun_listesi.index(g) for g in gun_yerel.values])
    pj = ds._pj(plant.get("params_json")); seg = ds.segment_bilgisi(plant.get("params_json"))["segment"]; kat = ds.katsayilar(plant.get("params_json"))
    try:
        ariza = ds._ariza(tenant_id, plant)
    except Exception:
        ariza = 0
    # tahmin bandı
    try:
        tahmin, _ = bd.tahmin_oku(tenant_id, plant["id"], bas.to_pydatetime(), bit.to_pydatetime())
        bant, kosu = _son_kosu_bandi(tahmin, izgara)
    except Exception as ex:   # T4.6 A3: okuma hatası → boş bant + boş künye (eski satır demet atıyor, ikinci bir TypeError üretiyordu)
        bant, kosu = _son_kosu_bandi(None, izgara); bant_hata = type(ex).__name__
    else:
        bant_hata = None
    p10 = (bant["p10_kw"] / 1000.0).to_numpy(float); p50 = (bant["p50_kw"] / 1000.0).to_numpy(float); p90 = (bant["p90_kw"] / 1000.0).to_numpy(float)
    bant_var = np.isfinite(p50)                                  # nokta tahmini (P50) olan saat
    dag_var = bant_var & np.isfinite(p10) & np.isfinite(p90)     # T4.6 A3: dağılımı (üç kantil) tam olan saat
    # bildirilen KGÜP (varsa)
    try:
        bil = ds.bildirilen_serisi(tenant_id, plant["id"], pj, 1).reindex(izgara).astype(float)
        bil = bil.where(np.isfinite(bil.to_numpy(float)))        # sonlu olmayan bildirim eksik sayılır (JSON'a sızmaz)
    except Exception:
        bil = pd.Series(np.nan, index=izgara)
    # fiyat (D-1 PTF epias_gop ya da senaryo; SMF geleceğe yok → yayılım senaryosu)
    try:
        fiyat = piyasa_service.fiyatlar(izgara); fiyat_hata = None
    except Exception as ex:   # T4.6 A3: fiyat okunamazsa ham istisna yok; enerji bandı döner, TL dönmez
        fiyat = pd.DataFrame({"ptf": np.nan, "smf": np.nan, "kaynak": None}, index=izgara); fiyat_hata = type(ex).__name__
    ptf = pd.to_numeric(fiyat["ptf"], errors="coerce").reindex(izgara); smf = pd.to_numeric(fiyat["smf"], errors="coerce").reindex(izgara)
    kaynak_saat = {} if fiyat_hata else {str(k): int(v) for k, v in fiyat["kaynak"].fillna("senaryo").value_counts().items()}
    gy = gecmis_yon_ve_yayilim(tenant_id, plant)
    kapi = kapsama_kapisi(tenant_id, plant, b)
    kesim = _kesim(bas_g, tz, simdi)
    varsayimlar = [
        {"kod": "yon", "metin": (f"Sistem yönü: son {gy['yon_gun']} günün saat başına EPİAŞ yön sıklığı") if gy["yon_kaynak"] == "gecmis" else
                 "Sistem yönü: açık/fazla eşit olasılık (geçmiş yön verisi yetersiz); yön sapma işaretinden türetilmez"},
        {"kod": "smf", "metin": (f"SMF senaryosu: PTF·(1 ± yayılım); yayılım son {gy['yon_gun']} günün ortancası (açık {gy['spread']['acik'] * 100:+.0f}%, fazla {-gy['spread']['fazla'] * 100:+.0f}%)")
                 if gy["spread_kaynak"] == "gecmis" else f"SMF senaryosu: PTF·(1 ± %{int(rm.VARSAYILAN_SPREAD['acik'] * 100)}) varsayılan yayılım"},
        {"kod": "ptf", "metin": "PTF: gün öncesi piyasası yayımlanmışsa EPİAŞ D-1 PTF (epias_gop), yoksa EPDK yıllık ortalama senaryo fiyatı"},
        {"kod": "bant", "metin": f"Gerçekleşen üretim senaryoları tahmin bandının (P10/P50/P90) kantil fonksiyonundan, gün içi ρ={rm.VARSAYILAN_RHO:.1f} korelasyonlu kopulayla; saatlik kantiller toplanmaz"},
        {"kod": "kupst", "metin": "KÜPST: yürürlükteki m/n ve taban (kural sicili); BUDÜP = program, UEÇM = 0 (SCADA varsayımı)"},
    ]
    out = {"plant_id": str(plant["id"]), "surum": SURUM, "nitelik": "senaryo", "ufuk": {"bas": bas_g.isoformat(), "bit": bit_g.isoformat(), "gun": gun_ileri},
           "kapi": kapi, "kalibre": bool(kapi.get("gecti")), "kosu": kosu, "bant_hata": bant_hata, "fiyat_hata": fiyat_hata,
           "fiyat": {"kaynak_saat": kaynak_saat, "spread": gy["spread"], "spread_kaynak": gy["spread_kaynak"]},
           "yon": {"kaynak": gy["yon_kaynak"], "gun": gy["yon_gun"]}, "kesim": kesim, "varsayimlar": varsayimlar, "n_senaryo": n_senaryo, "seed": seed, "kural_surumu": None,
           "gunler": [], "saatlik": [], "kgup_senaryolari": None, "notlar": [
               "Senaryo hesabıdır; EPİAŞ uzlaştırma sonucu ya da vaat değildir. Eksi tutar santralin ödeyeceği beklenen maliyettir (artı = lehte).",
               "Bildirim yalnız KGÜP sayfasında yapılır; bu sekme program önermez, maliyet dağılımını gösterir."]}
    # T4.6 A2–A4: gün satırı. program_kaynak YALNIZ o günün saatlerinden (eski ifade bütün ufka bakıyor, çok günlü ufukta «bildirilen» hiç
    # dönmüyordu). bant_mwh artık saatlik kantillerin toplamı DEĞİL: aşağıda senaryo gün toplamlarının kantiliyle doldurulur; dağılımı eksik
    # günde uçlar boş kalır (np.nansum'ın ürettiği sahte 0,0 yok), nokta tahmini (Σ saatlik P50) `nokta_mwh` ve `bant_mwh.p50` içinde korunur.
    # kapsam: tam | kismi (bazı saatlerde tahmin yok; hesap olan saatlerde) | sinir_eksik (P50 var, P10/P90 eksik; bant ve TL yok) | yok.
    gunler = []; hesap_disi = np.zeros(len(izgara), dtype=bool); bil_var = bil.notna().to_numpy()
    for g in gun_listesi:
        m = (gun_yerel.values == g)
        n_saat, n_bant, n_dag, n_bil = int(m.sum()), int((m & bant_var).sum()), int((m & dag_var).sum()), int((m & bil_var).sum())
        nokta = float(p50[m & bant_var].sum()) if n_bant else None
        kapsam = "yok" if n_bant == 0 else ("sinir_eksik" if n_dag < n_bant else ("tam" if n_bant == n_saat else "kismi"))
        if kapsam == "sinir_eksik":
            hesap_disi |= m
        gunler.append({"tarih": g.isoformat(), "program_mwh": (float(bil.to_numpy(float)[m & bil_var].sum()) if n_bil else None),
                       "program_kaynak": ("bildirilen" if n_bil == n_saat else "karisik" if n_bil else ("son_tahmin" if n_bant else "yok")),
                       "bildirilen_saat": n_bil, "nokta_mwh": nokta,
                       "bant_mwh": {"p10": None, "p50": (nokta if kapsam == "sinir_eksik" else None), "p90": None},
                       "bant_kaynak": ("nokta" if kapsam == "sinir_eksik" else None),
                       "saat": n_saat, "bant_saat": n_bant, "dagilim_saat": n_dag, "kapsam": kapsam,
                       "beklenen_tl": None, "kantil_tl": None, "edt_kayip_tl": None, "kupst_tl": None})
    out["gunler"] = gunler
    # hesap yalnız dağılımı tam saatlerde; eksik saat 0 sayılmaz; ucu eksik günün hiçbir saati dağılıma girmez (bozuk dağılımdan bant/TL türetilmez)
    sec = dag_var & ~hesap_disi
    out["kapsam"] = {"saat": int(len(izgara)), "bant_saat": int(bant_var.sum()), "dagilim_saat": int(dag_var.sum()), "hesap_saat": int(sec.sum()),
                     "hesap_gun": int(len(set(gun_idx[sec]))), "durum": ("yok" if not sec.any() else ("tam" if sec.all() else "kismi"))}
    if not bant_var.any():
        out["notlar"].append("Gelecek günler için yayımlanmış tahmin bandı yok; dağılım hesaplanamadı.")
        return _json_temiz(out)
    if hesap_disi.any():
        out["notlar"].append("Bazı günlerde tahminin alt/üst sınırı (P10/P90) eksik; o günler için enerji aralığı ve maliyet hesaplanmadı, yalnız nokta tahmini gösterilir.")
    if not sec.any():
        return _json_temiz(out)
    izg = izgara[sec]; gi = gun_idx[sec]; gi = np.array([sorted(set(gi)).index(x) for x in gi]); gun_sec = [gun_listesi[i] for i in sorted(set(gun_idx[sec]))]
    q10, q50, q90 = p10[sec], p50[sec], p90[sec]
    kap = float(plant.get("capacity_kwp") or 0.0) / 1000.0 or None
    sen = rm.senaryo_uret(q10, q50, q90, gi, n=n_senaryo, seed=seed, ust_sinir=kap)   # TL senaryo kümesi: bütün TL tutarları bu TEK kümeden (değişmedi)
    # T4.6 A2 (T-08): günlük enerji bandı = her senaryoda o yerel günün saatleri toplanır, sonra senaryolar arasında doğrusal P10/P50/P90.
    # YH-006 (27.12.2026): yöntem aynı, ama aralık ufuktan bağımsız ORTAK işlevden gelir (her gün kendi saatlerinden, sabit tohum): Tahminler ve
    # Paylaşım aynı gün için aynı sayıyı gösterir. Eskiden TL kümesinin gün dilimi kullanılıyordu; küme bütün ufuk için tek seferde çekildiğinden
    # aynı günün aralığı ufkun kaç gün olduğuna göre değişiyordu (gun_ileri 3 ile 7 farklı sayı veriyordu).
    from pvquant.services.degerlendirme import belirsizlik as _bz
    aralik = _bz.gunluk_olasi_araliklar(bant, tz, plant.get("capacity_kwp"))
    for g in gun_sec:
        a = aralik.get(g)
        if a is None:
            continue
        j = next(k for k, x in enumerate(gunler) if x["tarih"] == g.isoformat())
        gunler[j]["bant_mwh"] = {"p10": a["p10_kwh"] / 1000.0, "p50": a["p50_kwh"] / 1000.0, "p90": a["p90_kwh"] / 1000.0}; gunler[j]["bant_kaynak"] = "senaryo"
    # T4.6 A3: fiyat okunamadıysa ya da hesaba giren bir saatin PTF'si yoksa TL türetilmez (enerji bandı yukarıda kaldı)
    ptf_eksik = int((~np.isfinite(ptf.reindex(izg).to_numpy(float))).sum())
    if fiyat_hata or ptf_eksik:
        neden = "fiyat okunamadı" if fiyat_hata else f"fiyat eksik ({ptf_eksik} saat)"
        out["notlar"].append(f"Maliyet hesaplanamadı: {neden}; program ve enerji aralığı bilgi amaçlıdır.")
        out["kgup_senaryolari"] = {"durum": "hesaplanamadi", "neden": neden}
        return _json_temiz(out)
    fc = rm.fiyat_cercevesi(izg, ptf, gy["spread"], kat, seg, ariza, bool(pj.get("luy_istisna")), smf=smf if smf.reindex(izg).notna().all() else None)
    out["kural_surumu"] = " | ".join(fc.kural_surumu)
    yon = rm.yon_senaryolari(_yon_tablosu(gy["yon_olasilik"], izg), gi, n_senaryo, seed=seed + 1)
    r50 = rm.degerlendir(q50, sen, yon, fc, gi)
    bil_sec = bil.reindex(izg)

    def _tl(v):   # FEM işareti: maliyet → eksi (santral öder)
        return None if v is None else round(-float(v), 2)
    if not out["kalibre"]:
        out["notlar"].append(f"Bant kalibrasyon kapısı geçilmedi ({kapi.get('neden') or kapi.get('durum')}); beklenen maliyet ve kantiller gösterilmez, program ve bant bilgi amaçlıdır.")
        out["kgup_senaryolari"] = {"durum": "kalibre_degil", "neden": kapi.get("neden")}
        return _json_temiz(out)
    for i, g in enumerate(gun_sec):
        j = next(k for k, x in enumerate(gunler) if x["tarih"] == g.isoformat()); rg = r50["gunler"][i]
        gunler[j].update({"beklenen_tl": _tl(rg["ortalama"]), "kantil_tl": {"p10": _tl(rg["p90"]), "p50": _tl(rg["p50"]), "p90": _tl(rg["p10"])},   # maliyet kantili → FEM işaretinde ters sıra
                          "edt_kayip_tl": _tl(rg["edt_kayip_tl"]), "kupst_tl": _tl(rg["kupst_tl"])})
    ilk = np.asarray(gun_yerel.values[sec] == gun_listesi[0])   # T4.6 A4: saatlik döküm yalnız ufkun İLK günü (yarın); o gün hesap dışıysa başka gün gösterilmez
    out["saatlik"] = [{"zaman": izg[k].tz_convert(tz).isoformat(), "program_mwh": round(float(q50[k]), 3), "p10_mwh": round(float(q10[k]), 3), "p90_mwh": round(float(q90[k]), 3),
                       "bildirilen_mwh": (None if pd.isna(bil_sec.iloc[k]) else round(float(bil_sec.iloc[k]), 3)),
                       "beklenen_tl": _tl(r50["saatlik_beklenen_tl"][k]), "p90_tl": _tl(r50["saatlik_p90_tl"][k]), "kupst_tl": _tl(r50["saatlik_kupst_tl"][k]), "kayip_tl": _tl(r50["saatlik_kayip_tl"][k]),
                       "ptf": round(float(fc.ptf[k]), 2), "fiyat_kaynak": str(fiyat["kaynak"].reindex(izg).iloc[k] or "senaryo")} for k in range(len(izg)) if ilk[k]]
    # YH-009: program seçenekleri de yalnız yarının saatlerinden (aynı senaryo kümesi); yarın hesap dışıysa başka günün sayısı gösterilmez
    out["kgup_senaryolari"] = (_yarin_secenekleri(ilk, gun_listesi[0], izg, tz, q10, q50, q90, sen, yon, fc, kat, kap, bil_sec, r50["gunler"][0], _tl) if ilk.any()
                               else {"durum": "hesaplanamadi", "neden": "Yarın için tahmin aralığı eksik; program seçenekleri hesaplanmadı."})
    out["donem"] = {"beklenen_tl": _tl(r50["donem"]["ortalama"]), "kantil_tl": {"p10": _tl(r50["donem"]["p90"]), "p50": _tl(r50["donem"]["p50"]), "p90": _tl(r50["donem"]["p10"])}}
    return _json_temiz(out)


def _fc_dilim(fc, maske: np.ndarray):
    """Fiyat çerçevesinin saat dilimi (aynı sayılar, yeniden hesap yok). Risk motoru değişmez; dilim burada alınır."""
    from dataclasses import replace
    return replace(fc, idx=fc.idx[maske], ptf=fc.ptf[maske], smf_yon=fc.smf_yon[maske], p_neg=fc.p_neg[maske], p_poz=fc.p_poz[maske], m=fc.m[maske], n=fc.n[maske],
                   taban=fc.taban[maske], yon_eksik=(None if fc.yon_eksik is None else fc.yon_eksik[maske]))


def _yarin_secenekleri(ilk: np.ndarray, gun: date, izg: pd.DatetimeIndex, tz: str, q10, q50, q90, sen, yon, fc, kat, kap, bil_sec: pd.Series, g50: dict, _tl) -> dict:
    """YH-009 (27.12.2026; kapsamlı ürün denetimi G7-B28): «Program seçenekleri» ufkun İLK gününün (yarın) saatlerinden — KGÜP yarın için verilir.
    Eskiden dört seçenek ve fark `degerlendir(...)["donem"]`den, yani bütün ufkun (3 gün) toplamından okunuyordu: kart «Aynı 24 saat» derken üç günün
    tutarını gösteriyor, en düşük maliyetli kantil ufuk toplamına göre seçiliyor, bildirilen seçenek bildirim olmayan günlerde P50 ile dolduruluyordu.
    Senaryo kümesi AYNIDIR (yeni küme üretilmez): senaryo, yön ve fiyat çerçevesi yarının sütunlarına dilimlenir.
    Ortanca programın sayıları gün satırıyla aynı kaynaktandır (`g50` = bütün ufuk değerlendirmesinin yarın satırı) → «Yarın beklenen maliyet»e eşit.
    Kantil adları maliyet kantilidir (çevrilmez; eski biçim). `kapsam` hangi günün kaç saatinin hesaba girdiğini söyler."""
    fc1 = _fc_dilim(fc, ilk); gi1 = np.zeros(int(ilk.sum()), dtype=int)
    a10, a50, a90 = q10[ilk], q50[ilk], q90[ilk]; sen1 = sen[:, ilk]; yon1 = yon[:, ilk]
    kt = rm.kural_tau(fc1, kat, list(izg[ilk].tz_convert(tz).date))
    rkt = rm.degerlendir(rm.kantil_programi(kt, a10, a50, a90, kap), sen1, yon1, fc1, gi1)
    ts, rts = rm.tau_senaryo(a10, a50, a90, sen1, yon1, fc1, gi1, kap)   # τ yarının beklenen maliyetini en küçükler
    bil1 = bil_sec.to_numpy(float)[ilk]; bil_var = np.isfinite(bil1)
    rbil = rm.degerlendir(np.where(bil_var, bil1, a50), sen1, yon1, fc1, gi1) if bil_var.any() else None
    kantil = lambda d_: {k: _tl(d_[k]) for k in ("p10", "p50", "p90")}   # noqa: E731
    return {"durum": "ok", "kapsam": {"tarih": gun.isoformat(), "saat": int(ilk.sum())},
            "p50": {"etiket": "P50 programı", "beklenen_tl": _tl(g50["ortalama"]), "kantil_tl": kantil(g50), "edt_kayip_tl": _tl(g50["edt_kayip_tl"]), "kupst_tl": _tl(g50["kupst_tl"])},
            "tau_kural": {"etiket": "kural τ* (KÜPST'siz, yöne ve teslim gününe bağlı)", "tau_ort": round(float(kt.mean()), 3), "beklenen_tl": _tl(rkt["donem"]["ortalama"]),
                          "kantil_tl": kantil(rkt["donem"])},
            "tau_senaryo": {"etiket": "KÜPST'lü kantil (senaryo taraması)", "tau": ts, "beklenen_tl": _tl(rts["donem"]["ortalama"]), "kantil_tl": kantil(rts["donem"])},
            "bildirilen": ({"etiket": "bildirilen KGÜP", "beklenen_tl": _tl(rbil["donem"]["ortalama"]), "kantil_tl": kantil(rbil["donem"]), "saat": int(bil_var.sum())} if rbil else None),
            "fark": {"p50_eksi_tau_senaryo_tl": round(float(g50["ortalama"] - rts["donem"]["ortalama"]), 2),
                     "p50_eksi_tau_kural_tl": round(float(g50["ortalama"] - rkt["donem"]["ortalama"]), 2),
                     "etiket": "senaryo farkı", "not": "Aynı senaryo kümesinde iki programın beklenen maliyet farkı; kazanç vaadi değildir. Artı = kantil programı daha düşük maliyetli."}}


def _json_temiz(x):
    """T4.6 A3: yanıtta sonlu olmayan sayı (NaN / ±Infinity) kalmaz — boş (None) olur; katı JSON'a çevrilebilir. Sonlu değerlere dokunmaz."""
    if isinstance(x, dict):
        return {k: _json_temiz(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_temiz(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    return x


def _kesim(teslim_gunu: date, tz: str, simdi: datetime) -> dict:
    """D-1 son KGÜP bildirim kesimi (kural tablosu: kgup_kesim) — ilk teslim günü için; geçmişse bir sonraki günün kesimi de verilir."""
    (h, m), dayanak = kr.kgup_kesim(teslim_gunu)
    zaman = datetime.combine(teslim_gunu - timedelta(days=1), datetime.min.time(), tzinfo=ZoneInfo(tz)).replace(hour=h, minute=m)
    gecti = simdi.astimezone(ZoneInfo(tz)) >= zaman
    sonraki = zaman + timedelta(days=1)
    return {"teslim_gunu": teslim_gunu.isoformat(), "zaman": zaman.isoformat(), "gecti": gecti, "sonraki_zaman": sonraki.isoformat(), "dayanak": dayanak}
