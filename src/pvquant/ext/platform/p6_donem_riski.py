"""P6 V2 — 6.1 çoklu santral DÖNEM riski: hafta ve gerçek takvim ayı için ardışık gün bloklarıyla yeniden örnekleme ADAYI, geçmişten ileri sınav ve
üç bağımlılık sonucu (tahmini, tam bağımlı, bağımsız). SAF (DB'siz). Mevcut P50 toplamı, saatlik/günlük bant ve korelasyon çekirdeği
(`ext/tahmin/portfoy_belirsizlik`) DEĞİŞMEZ; bu modül yalnız onu çağırır ve yanına dönem düzeyini ekler.

Adlandırma: buradaki risk hesabı bir ÜRÜN YÖNTEMİDİR; mevzuat kuralı değildir (KT-103).
Sınav ayrımı: saatlik, günlük ve dönem sınavları ayrı sonuçlardır; biri diğerinin yerine sayılmaz. Geçmişi yetersiz dönem «doğrulandı» sayılmaz.
Eksik tarih üzerinden blok kurulmaz: blok yalnız takvimde ARDIŞIK ve hepsi dolu günlerden oluşur."""
from __future__ import annotations

import calendar
import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

from pvquant.ext.tahmin import portfoy_belirsizlik as pb

YONTEM_SURUMU = "p6-donem-1"
YONTEM_ETIKETI = "Ürün yöntemi (mevzuat kuralı değildir)"
REPS = 2000
MIN_EGITIM_GUN = 28          # bir dönemin bandı için o dönemden ÖNCE en az bu kadar günlük artık (eksik gün sayılmaz)
MIN_BLOK = 10                # en az bu kadar ardışık, eksiksiz blok yoksa band kurulmaz
DOGRULAMA_DONEM = 12         # «doğrulandı» için en az sınanmış dönem sayısı (ürün kararı)
PICP_ARALIK = pb.PICP_ARALIK
AZAMI_BLOK = 7
DONEMLER = ("hafta", "ay")
SONUC_AD = {"tahmini": "Tahmini bağımlılık (geçmiş ortak günlerden)", "tam_bagimli": "Tam bağımlı (ihtiyatlı üst sınır)", "bagimsiz": "Bağımsız (alt sınır)"}


def _gunluk(seri: pd.Series | None) -> pd.Series:
    """Günlük seri → indeks `date`, artan; NaN günler düşer (eksik gün 0 değildir)."""
    if seri is None or len(seri) == 0:
        return pd.Series(dtype=float)
    s = pd.Series(seri).dropna().astype(float)
    s.index = [g if isinstance(g, date) and not isinstance(g, pd.Timestamp) else pd.Timestamp(g).date() for g in s.index]
    return s[~pd.Index(s.index).duplicated()].sort_index()


def ardisik_bloklar(gunluk_artik: pd.Series, blok: int) -> np.ndarray:
    """Takvimde ardışık ve HEPSİ dolu `blok` günlük pencereler (kayan). Aradaki eksik gün bloğu böler; eksik tarih üzerinden blok kurulmaz.
    Döner (n_blok, blok) dizisi."""
    s = _gunluk(gunluk_artik)
    if blok < 1 or len(s) < blok:
        return np.empty((0, max(blok, 1)))
    gunler = list(s.index); v = s.values
    out = []
    for i in range(0, len(s) - blok + 1):
        if (gunler[i + blok - 1] - gunler[i]).days == blok - 1:
            out.append(v[i:i + blok])
    return np.array(out) if out else np.empty((0, blok))


def blok_uzunlugu(gunluk_artik: pd.Series, azami: int = AZAMI_BLOK) -> dict:
    """Blok uzunluğu ve GEREKÇESİ: günlük artığın 1 gün gecikmeli öz ilişkisinden (yalnız ardışık gün çiftleri). Zayıf bağımlılıkta (|ρ₁| < 0,1) blok 1 gündür
    (tekil günlerle aynı); aksi hâlde AR(1) için kayan blok kuralı b = (3n/2)^(1/3) · (2ρ/(1−ρ²))^(2/3), 1…`azami` gün arasına kırpılır."""
    s = _gunluk(gunluk_artik)
    cift = ardisik_bloklar(s, 2)
    if len(cift) < 8:
        return {"blok": 1, "rho1": None, "n_gun": int(len(s)), "n_cift": int(len(cift)), "gerekce": "Ardışık gün çifti yetersiz (8'den az); blok 1 gün alındı, bağımlılık ölçülemedi."}
    a, b = cift[:, 0], cift[:, 1]
    if np.std(a) == 0 or np.std(b) == 0:
        rho = 0.0
    else:
        rho = float(np.corrcoef(a, b)[0, 1])
    n = len(s)
    if abs(rho) < 0.1:
        blok, neden = 1, "ardışık günler arasında ölçülebilir bağımlılık yok"
    else:
        r = min(abs(rho), 0.95)
        ham = (1.5 * n) ** (1 / 3) * (2 * r / (1 - r * r)) ** (2 / 3)
        blok = int(min(max(round(ham), 2), azami)); neden = f"1 gün gecikmeli öz ilişki {rho:+.2f}"
    return {"blok": blok, "rho1": round(rho, 3), "n_gun": int(n), "n_cift": int(len(cift)),
            "gerekce": f"Blok {blok} gün: {neden} (kural: b = (3n/2)^(1/3)·(2ρ/(1−ρ²))^(2/3), 1–{azami} gün; n = {n})."}


def blok_bootstrap(gunluk_artik: pd.Series, n_gun: int, blok: int, reps: int = REPS, tohum: int = 0, min_blok: int = MIN_BLOK) -> dict:
    """Dönem artık toplamının dağılımı: ⌈n_gun/blok⌉ ardışık blok yerine koyarak çekilir, uç uca eklenir, n_gun güne kırpılır, toplanır.
    Döner {durum: ok|yetersiz_veri, q10_kwh, q90_kwh, n_blok, …}. Yetersiz veride sayı UYDURULMAZ (q10/q90 None) ve neden yazılır."""
    s = _gunluk(gunluk_artik)
    B = ardisik_bloklar(s, blok)
    ust = {"n_gun": int(n_gun), "blok": int(blok), "ornek_gun": int(len(s)), "n_blok": int(len(B)), "reps": int(reps), "tohum": int(tohum),
           "yontem": f"ardışık {blok} günlük bloklarla yeniden örnekleme (günlük portföy artıkları)"}
    if n_gun < 1 or blok < 1:
        return {**ust, "durum": "yetersiz_veri", "q10_kwh": None, "q90_kwh": None, "neden": "dönem ya da blok uzunluğu geçersiz"}
    if len(B) < min_blok:
        return {**ust, "durum": "yetersiz_veri", "q10_kwh": None, "q90_kwh": None,
                "neden": f"ardışık ve eksiksiz {blok} günlük blok sayısı {len(B)}; en az {min_blok} gerekir (eksik günler blok kurmaz)"}
    rng = np.random.default_rng(tohum)
    k = math.ceil(n_gun / blok)
    sec = rng.integers(0, len(B), size=(reps, k))
    top = B[sec].reshape(reps, k * blok)[:, :n_gun].sum(axis=1)
    return {**ust, "durum": "ok", "q10_kwh": float(np.quantile(top, 0.10)), "q90_kwh": float(np.quantile(top, 0.90)), "ortanca_kwh": float(np.quantile(top, 0.50)), "neden": None,
            "_ornek": top}


def donem_araligi(tur: str, icindeki_gun: date) -> tuple[date, date, str]:
    """(bas, bit_haric, kod): hafta = ISO haftası (pazartesi–pazar); ay = GERÇEK takvim ayı (28/29/30/31 gün; 30 gün varsayılmaz)."""
    if tur == "hafta":
        b = icindeki_gun - timedelta(days=icindeki_gun.weekday())
        y, h, _ = b.isocalendar()
        return b, b + timedelta(days=7), f"{y}-W{h:02d}"
    if tur == "ay":
        b = icindeki_gun.replace(day=1)
        return b, b + timedelta(days=calendar.monthrange(b.year, b.month)[1]), f"{b.year}-{b.month:02d}"
    raise ValueError("dönem: hafta | ay")


def _donemler(tur: str, ilk: date, son: date) -> list[tuple[date, date, str]]:
    out, g = [], ilk
    while g <= son:
        b, e, kod = donem_araligi(tur, g)
        if b >= ilk and e - timedelta(days=1) <= son:
            out.append((b, e, kod))
        g = e
    return out


def donem_sinavi(gunluk: pd.DataFrame, tur: str, blok: int | None = None, reps: int = REPS, tohum: int = 0, min_egitim_gun: int = MIN_EGITIM_GUN,
                 dogrulama_donem: int = DOGRULAMA_DONEM) -> dict:
    """GEÇMİŞTEN İLERİ dönem sınavı. `gunluk`: indeks gün; kolonlar `y_mwh`, `p50_mwh` (günlük portföy toplamı; eksik gün NaN/yok).
    Her tam dönem (bütün günleri dolu) için band YALNIZ o dönemin başlangıcından ÖNCEKİ günlük artıklardan kurulur (artık = p50 − y, kWh),
    dönemin gerçek gün sayısıyla; sonra gerçekleşen dönem toplamı bandla karşılaştırılır. Aynı girdide ESKİ yöntem (tekil günlerin bağımsız çekimi,
    `portfoy_belirsizlik.donem_bandi`) de sınanır — kazanç iddiası yalnız bu yan yana sonuçtan okunur.
    Döner: yeni/eski için n_donem, picp80, alt/üst ihlal, ortalama bant genişliği, aralık skoru; satırlar; durum (yetersiz_veri | dogrulandi | dogrulanmadi)."""
    if tur not in DONEMLER:
        raise ValueError("dönem: hafta | ay")
    bos = {"tur": tur, "n_donem": 0, "atlanan": [], "satirlar": [], "durum": "yetersiz_veri", "durum_ad": pb.DURUM_AD["yetersiz_veri"], "hedef_picp": 80.0,
           "kabul_araligi": list(PICP_ARALIK), "esik": {"min_egitim_gun": min_egitim_gun, "dogrulama_donem": dogrulama_donem}, "sinav_turu": f"donem_{tur}",
           "yeni": None, "eski": None, "kiyas": None, "not": "Dönem sınavı saatlik ve günlük sınavdan ayrıdır; biri diğerinin yerine sayılmaz."}
    if gunluk is None or len(gunluk) == 0:
        return {**bos, "neden": "günlük geçmiş yok"}
    d = gunluk[["y_mwh", "p50_mwh"]].dropna().astype(float).copy()
    d.index = [g if isinstance(g, date) and not isinstance(g, pd.Timestamp) else pd.Timestamp(g).date() for g in d.index]
    d = d[~pd.Index(d.index).duplicated()].sort_index()
    if d.empty:
        return {**bos, "neden": "günlük geçmiş yok"}
    artik = (d["p50_mwh"] - d["y_mwh"]) * 1000.0
    satirlar, atlanan = [], []
    for b, e, kod in _donemler(tur, d.index[0], d.index[-1]):
        n = (e - b).days
        gunler = [b + timedelta(days=i) for i in range(n)]
        if not all(g in d.index for g in gunler):
            atlanan.append({"donem": kod, "neden": "dönemde eksik gün var"})
            continue
        egitim = artik[artik.index < b]
        if len(egitim) < min_egitim_gun:
            atlanan.append({"donem": kod, "neden": f"öncesinde {len(egitim)} gün geçmiş; en az {min_egitim_gun} gerekir"})
            continue
        bl = blok or blok_uzunlugu(egitim)["blok"]
        yeni = blok_bootstrap(egitim, n, bl, reps, tohum)
        eski = pb.donem_bandi(egitim, n, reps=reps, seed=tohum, min_gun=min_egitim_gun)
        if yeni["durum"] != "ok" or eski is None:
            atlanan.append({"donem": kod, "neden": yeni.get("neden") or "eski yöntem için yeterli gün yok"})
            continue
        y = float(d.loc[gunler, "y_mwh"].sum()); p50 = float(d.loc[gunler, "p50_mwh"].sum())
        satir = {"donem": kod, "bas": b.isoformat(), "bit": e.isoformat(), "gun": n, "egitim_gun": int(len(egitim)), "blok": bl, "y_mwh": round(y, 3), "p50_mwh": round(p50, 3)}
        for ad, q10, q90 in (("yeni", yeni["q10_kwh"], yeni["q90_kwh"]), ("eski", eski["q10_kwh"], eski["q90_kwh"])):
            lo, hi = p50 - q90 / 1000.0, p50 - q10 / 1000.0
            satir[f"{ad}_p10_mwh"] = round(lo, 3); satir[f"{ad}_p90_mwh"] = round(hi, 3)
            satir[f"{ad}_icinde"] = bool(lo <= y <= hi)
        satirlar.append(satir)
    if not satirlar:
        return {**bos, "atlanan": atlanan, "neden": "sınanabilir tam dönem yok"}
    df = pd.DataFrame(satirlar)

    def ozet(ad: str) -> dict:
        y, lo, hi = df["y_mwh"], df[f"{ad}_p10_mwh"], df[f"{ad}_p90_mwh"]
        ort_p50 = float(df["p50_mwh"].mean())
        return {"picp80": round(float(((y >= lo) & (y <= hi)).mean()) * 100, 1), "alt_ihlal": round(float((y < lo).mean()) * 100, 1), "ust_ihlal": round(float((y > hi).mean()) * 100, 1),
                "bant_genisligi_mwh": round(float((hi - lo).mean()), 3), "bant_genisligi_oran": (round(float((hi - lo).mean()) / ort_p50 * 100, 1) if ort_p50 > 0 else None),
                "aralik_skoru_mwh": round(float(pb.aralik_skoru(y, lo, hi, 0.2)), 3)}
    yeni_o, eski_o = ozet("yeni"), ozet("eski")
    n = int(len(df))
    durum = "yetersiz_veri" if n < dogrulama_donem else ("dogrulandi" if PICP_ARALIK[0] <= yeni_o["picp80"] <= PICP_ARALIK[1] else "dogrulanmadi")
    kiyas = {"picp80_fark": round(yeni_o["picp80"] - eski_o["picp80"], 1), "bant_genisligi_fark_mwh": round(yeni_o["bant_genisligi_mwh"] - eski_o["bant_genisligi_mwh"], 3),
             "aralik_skoru_fark_mwh": round(yeni_o["aralik_skoru_mwh"] - eski_o["aralik_skoru_mwh"], 3),
             "yorum": ("Aynı girdide iki yöntem yan yana; aralık skoru küçük olan daha iyidir. " +
                       ("Sınanan dönem sayısı az olduğu için fark kazanç iddiası olarak okunmaz." if n < dogrulama_donem else "Fark, bu geçmişe özgüdür; genelleme yapılmaz."))}
    return {**bos, "n_donem": n, "atlanan": atlanan, "satirlar": satirlar, "durum": durum, "durum_ad": pb.DURUM_AD[durum], "yeni": yeni_o, "eski": eski_o, "kiyas": kiyas,
            "neden": (f"{n} dönem sınandı; «doğrulandı» için en az {dogrulama_donem} gerekir" if durum == "yetersiz_veri" else None), "reps": reps, "tohum": tohum}


def monte_carlo_duyarliligi(gunluk_artik: pd.Series, n_gun: int, blok: int, reps: int = REPS, tohumlar=(0, 1, 2, 3, 4)) -> dict:
    """Monte Carlo duyarlılığı: aynı girdi, farklı tohumlar ve iki örnek sayısı. q10/q90'ın tohumlar arası yayılımı (kWh ve bant genişliğine oranı)."""
    sonuc = []
    for r in (max(200, reps // 4), reps):
        qs = [blok_bootstrap(gunluk_artik, n_gun, blok, r, t) for t in tohumlar]
        if any(q["durum"] != "ok" for q in qs):
            return {"durum": "yetersiz_veri", "satirlar": []}
        q10 = np.array([q["q10_kwh"] for q in qs]); q90 = np.array([q["q90_kwh"] for q in qs])
        gen = float(np.mean(q90 - q10))
        sonuc.append({"reps": int(r), "tohum_sayisi": len(list(tohumlar)), "q10_yayilim_kwh": round(float(q10.max() - q10.min()), 1), "q90_yayilim_kwh": round(float(q90.max() - q90.min()), 1),
                      "yayilim_bant_orani_pct": (round(max(float(q10.max() - q10.min()), float(q90.max() - q90.min())) / gen * 100, 2) if gen > 0 else None)})
    return {"durum": "ok", "satirlar": sonuc, "not": "Yayılım, bant genişliğine göre küçükse örnek sayısı yeterlidir; büyükse örnek sayısını artırın."}


def korelasyon_ozeti(uye_gunluk_artik: pd.DataFrame | None, min_gun: int = pb.MIN_GUN) -> dict:
    """Üyeler arası günlük artık korelasyonu — YALNIZ bütün üyelerin dolu olduğu ORTAK günlerden (ikili ortak örneklem ve bölgesel önsel varsayılan DEĞİL).
    Matris düzenlemesi (PSD izdüşümü) ve tekillik görünür alanlardır; yetersiz ortak günde matris verilmez (uydurulmaz)."""
    from pvquant.ext.platform import portfoy_senaryo as ps
    if uye_gunluk_artik is None or uye_gunluk_artik.shape[1] == 0:
        return {"durum": "yetersiz_veri", "n_ortak_gun": 0, "uye": 0, "rho": None, "neden": "üye yok", "psd_izdusum": False, "tekil": False, "en_kucuk_ozdeger": None}
    adlar = list(uye_gunluk_artik.columns)
    E = uye_gunluk_artik.dropna()
    n = int(len(E))
    if len(adlar) == 1:
        return {"durum": "tek_uye", "n_ortak_gun": n, "uye": 1, "rho": {adlar[0]: {adlar[0]: 1.0}}, "neden": "tek üyede üç sonuç aynıdır", "psd_izdusum": False, "tekil": False,
                "en_kucuk_ozdeger": 1.0}
    if n < min_gun:
        return {"durum": "yetersiz_veri", "n_ortak_gun": n, "uye": len(adlar), "rho": None, "psd_izdusum": False, "tekil": False, "en_kucuk_ozdeger": None,
                "neden": f"bütün üyelerin dolu olduğu ortak gün {n}; en az {min_gun} gerekir. Tahmini bağımlılık sonucu verilmez; tam bağımlı ve bağımsız sonuçlar ayrıca gösterilir."}
    std = E.std(axis=0)
    sabit = [a for a in adlar if not np.isfinite(std[a]) or std[a] == 0]
    R = E.corr().fillna(0.0).values.copy()
    np.fill_diagonal(R, 1.0)
    Rm, meta = ps.rho_hazirla(pd.DataFrame(R, index=adlar, columns=adlar), adlar)
    return {"durum": "ok", "n_ortak_gun": n, "uye": len(adlar), "rho": {a: {b: round(float(Rm[i, j]), 3) for j, b in enumerate(adlar)} for i, a in enumerate(adlar)},
            "psd_izdusum": bool(meta.get("psd_izdusum")), "tekil": bool(meta.get("tekil")), "en_kucuk_ozdeger": round(float(meta.get("en_kucuk_ozdeger")), 6),
            "ayrisim": meta.get("yontem"), "sabit_uyeler": sabit,
            "neden": ("Örnek matris pozitif yarı tanımlı değildi; en yakın geçerli matrise düzenlendi." if meta.get("psd_izdusum") else
                      ("Matris tekil (üyeler tam bağımlı ya da sabit); özdeğer ayrışımı kullanıldı." if meta.get("tekil") else None)),
            "yontem": "Pearson korelasyonu, günlük artıklar, yalnız ortak günler"}


def uc_sonuc(uye_gunluk_artik: pd.DataFrame, n_gun: int, blok: int | None = None, reps: int = REPS, tohum: int = 0, eksik_uyeler: list[str] | None = None) -> dict:
    """Dönem artık bandı üç bağımlılık varsayımıyla (kWh; artık = tahmin − gerçek):
      tahmini      — ortak günlerde üyelerin artıkları TOPLANIR ve toplam seri bloklarla örneklenir (üyeler arası gerçekleşen bağımlılık korunur);
      tam_bagimli  — her üyenin kendi bandı ayrı kurulur, kantiller toplanır (birlikte hareket; en geniş);
      bagimsiz     — her üye ayrı tohumla örneklenir, örnekler toplanır (birbirinden bağımsız; en dar).
    Eksik üye varsa (geçmişi ya da tahmini yok) HİÇBİR sonuç «tam portföy» diye verilmez: `kapsam` üye sayısını ve eksikleri taşır, eksik üye 0 sayılmaz."""
    eksik = list(eksik_uyeler or [])
    adlar = list(uye_gunluk_artik.columns) if uye_gunluk_artik is not None else []
    kapsam = {"hesaba_giren": len(adlar), "eksik": len(eksik), "eksik_uyeler": eksik, "tam": not eksik and bool(adlar)}
    bos = {a: {"ad": SONUC_AD[a], "durum": "yetersiz_veri", "q10_kwh": None, "q90_kwh": None, "neden": None} for a in SONUC_AD}
    if not adlar:
        for a in bos:
            bos[a]["neden"] = "hesaba giren üye yok"
        return {"sonuclar": bos, "kapsam": kapsam, "blok": None, "yontem_etiketi": YONTEM_ETIKETI}
    ortak = uye_gunluk_artik.dropna()
    toplam = ortak.sum(axis=1)
    bl = blok or blok_uzunlugu(toplam)["blok"]
    t = blok_bootstrap(toplam, n_gun, bl, reps, tohum)
    out = {"tahmini": {"ad": SONUC_AD["tahmini"], "durum": t["durum"], "q10_kwh": t["q10_kwh"], "q90_kwh": t["q90_kwh"], "neden": t.get("neden"),
                       "n_blok": t["n_blok"], "ornek_gun": t["ornek_gun"]}}
    tekil = [blok_bootstrap(uye_gunluk_artik[a], n_gun, bl, reps, tohum + 1000 * (i + 1)) for i, a in enumerate(adlar)]
    ayni = [blok_bootstrap(uye_gunluk_artik[a], n_gun, bl, reps, tohum) for a in adlar]
    if any(x["durum"] != "ok" for x in tekil):
        neden = "; ".join(f"{a}: {x.get('neden')}" for a, x in zip(adlar, tekil, strict=True) if x["durum"] != "ok")
        out["tam_bagimli"] = {"ad": SONUC_AD["tam_bagimli"], "durum": "yetersiz_veri", "q10_kwh": None, "q90_kwh": None, "neden": neden}
        out["bagimsiz"] = {"ad": SONUC_AD["bagimsiz"], "durum": "yetersiz_veri", "q10_kwh": None, "q90_kwh": None, "neden": neden}
    else:
        out["tam_bagimli"] = {"ad": SONUC_AD["tam_bagimli"], "durum": "ok", "q10_kwh": float(sum(x["q10_kwh"] for x in ayni)), "q90_kwh": float(sum(x["q90_kwh"] for x in ayni)), "neden": None}
        top = np.sum([x["_ornek"] for x in tekil], axis=0)
        out["bagimsiz"] = {"ad": SONUC_AD["bagimsiz"], "durum": "ok", "q10_kwh": float(np.quantile(top, 0.10)), "q90_kwh": float(np.quantile(top, 0.90)), "neden": None}
    return {"sonuclar": out, "kapsam": kapsam, "blok": bl, "yontem_etiketi": YONTEM_ETIKETI}


def bant(p50_mwh: float | None, sonuc: dict) -> dict:
    """Dönem merkez beklentisi + artık kantilleri → P10/P90 (MWh). Merkez ya da kantil yoksa değer None (0 yazılmaz). P10 ≥ 0'a kırpılır."""
    if p50_mwh is None or sonuc.get("q10_kwh") is None or sonuc.get("q90_kwh") is None:
        return {"p50_mwh": (round(p50_mwh, 3) if p50_mwh is not None else None), "p10_mwh": None, "p90_mwh": None, "bant_mwh": None}
    lo = max(p50_mwh - sonuc["q90_kwh"] / 1000.0, 0.0); hi = p50_mwh - sonuc["q10_kwh"] / 1000.0
    lo, hi = min(lo, p50_mwh), max(hi, p50_mwh)
    return {"p50_mwh": round(p50_mwh, 3), "p10_mwh": round(lo, 3), "p90_mwh": round(hi, 3), "bant_mwh": round(hi - lo, 3)}
