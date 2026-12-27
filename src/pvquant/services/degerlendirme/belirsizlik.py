"""T5-H — Belirsizlik kalibrasyonu: ham, mevcut (servis) ve ADAY P10/P50/P90 bantlarının AYNI ileri zaman dilimlerinde kıyası (deney yolu).

Üründe olan (yeniden yazılmadı, çağrılır): `konformal_service` — q̂ HAM banttan öğrenilir (`q_hat_hesapla_df`), satır başına seçilir
(`q_dizisi`), servis bandı `uygula_df` kuralıyla kurulur; günlük enerji aralığı RC8'in SENARYO TOPLAMI yöntemidir (`risk_motoru.senaryo_uret`
→ gün toplamı → kantil; saatlik kantiller toplanmaz).

Bu modülün eklediği:
  • `ileri_degerlendir` — genişleyen ileri dilimler: her dilimde ayar YALNIZ o dilimden önceki ölçümle öğrenilir, sonraki `adim_gun` günde
    sınanır. Ortak geçerli saatlerde PICP80, ortalama genişlik, n, kantil kaybı, aralık skoru; saat / ufuk / mevsim kırılımı; günlük enerji.
  • İki ADAY kalibrasyon (`aday_ayar` / `aday_uygula`) — ufuk kovası × saat, örnek sayısına göre geri düşüş: saat grubu < MIN_GRUP → kova
    geneli → genel düzeltme; toplam < MIN_TOPLAM → AYAR ÜRETİLMEZ. Ek parametre yoktur (son dilimde ayar yapılacak düğme bırakılmadı):
      «aday» (mutlak, kW): ürünle aynı skor; negatif (daraltan) düzeltme yalnız satırın KENDİ grubunda öğrenildiyse uygulanır — mevcut kuralda
              dar bantlı saat, başka saatlerin kW cinsinden negatif q̂'siyle P50'ye çökebiliyor;
      «aday_oransal»: skor ham bant genişliğine bölünür, düzeltme genişlikle ölçeklenir; q̂ ≥ −0,5 (bant orta noktayı geçemez).
  • Kenar durumları: eksik bant, tek taraflı sınır, ters sıralama, sabit seri, aşırı geniş/dar bant, gerçek sıfır, fiziksel sınır, az veri —
    her biri sayılır ve görünür; çıktı sonlu ve sıralıdır (P10 ≤ P50 ≤ P90, 0 ≤ P10, P90 ≤ tavan).

Değişmeyenler: P50, geçmiş yayın, `konformal_ayar` tablosu ve servis edilen bant. Aday yalnız ÖLÇÜLÜR; benimsenmesi ayrı karardır.
Karar dili: daha geniş bantla gelen kapsama artışı tek başına iyileşme SAYILMAZ (aralık skoru birlikte iyileşmeli)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.ext.platform import risk_motoru as rm
from pvquant.services import konformal_service as ks
from pvquant.services.degerlendirme.ortak import bant_metrikleri, sayi
from pvquant.zaman import PIYASA_TZ

ALPHA, MIN_TOPLAM, MIN_GRUP, KOVALAR = ks.ALPHA, ks.MIN_TOPLAM, ks.MIN_GRUP, ks.KOVALAR
PENCERE_GUN = 60                 # gece işinin öğrenme penceresi (konformal_service.q_hat_hesapla varsayılanı)
ADIM_GUN = 7
HEDEF_PICP = (1.0 - ALPHA) * 100.0
N_SENARYO = 400                  # finansal_risk_service.N_SENARYO ile aynı
MEVSIM = {12: "kis", 1: "kis", 2: "kis", 3: "ilkbahar", 4: "ilkbahar", 5: "ilkbahar", 6: "yaz", 7: "yaz", 8: "yaz", 9: "sonbahar", 10: "sonbahar", 11: "sonbahar"}


def _kova(u: float) -> str | None:
    for ad, u0, u1 in KOVALAR:
        if u0 <= u < u1:
            return ad
    return None


def _kantil(s: np.ndarray, alpha: float) -> float:
    n = len(s)
    return float(np.quantile(s, min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)))


def hazirla(df: pd.DataFrame, capacity_kwp: float, tavan_kw: float | None = None) -> tuple[pd.DataFrame, dict]:
    """SAF: satırları ortak sözleşmeye çeker ve kenar durumlarını SAYAR. Kolonlar: ts_utc, power_kw, p10, p50, p90 (HAM), ufuk_saat;
    isteğe bağlı p10_servis, p90_servis (kayıtlı servis bandı), run_at. Aynı (ts_utc, ufuk_saat) satırı bir kez sayılır (UTC ile tekilleştirme)."""
    kol = ["ts_utc", "power_kw", "p10", "p50", "p90", "ufuk_saat"]
    eksik = [k for k in kol if k not in (df.columns if df is not None else [])]
    if df is None or eksik:
        raise ValueError(f"belirsizlik: eksik kolon {eksik}")
    d = df.copy()
    d["ts_utc"] = pd.to_datetime(d["ts_utc"], utc=True)
    for k in ("power_kw", "p10", "p50", "p90", "ufuk_saat", "p10_servis", "p90_servis"):
        if k in d.columns:
            d[k] = pd.to_numeric(d[k], errors="coerce")
    tavan = float(tavan_kw if tavan_kw else capacity_kwp)
    n0 = len(d)
    d = d[d["ufuk_saat"].notna() & (d["ufuk_saat"] >= 0)]
    d["kova"] = d["ufuk_saat"].map(_kova)
    ufuk_disi = int(d["kova"].isna().sum())
    d = d[d["kova"].notna()].sort_values(["ts_utc", "ufuk_saat"])
    yinelenen = int(d.duplicated(["ts_utc", "ufuk_saat"]).sum())
    d = d.drop_duplicates(["ts_utc", "ufuk_saat"], keep="first").reset_index(drop=True)
    sonsuz = ~np.isfinite(d[["p10", "p50", "p90"]].astype(float)).all(axis=1) & d[["p10", "p50", "p90"]].notna().all(axis=1)
    d.loc[sonsuz, ["p10", "p90"]] = np.nan                                     # sonsuz değer bant sayılmaz
    b10, b90 = d["p10"].notna(), d["p90"].notna()
    rapor = {"satir": n0, "ufuk_disi": ufuk_disi + (n0 - len(df[pd.to_numeric(df["ufuk_saat"], errors="coerce") >= 0])), "yinelenen": yinelenen,
             "olcum_eksik": int(d["power_kw"].isna().sum()), "eksik_bant": int((~b10 & ~b90).sum()), "tek_tarafli": int((b10 ^ b90).sum()),
             "p50_eksik": int((d["p50"].isna() & b10 & b90).sum()), "ters_sira": int((d["p10"] > d["p90"]).sum()),
             "p50_bant_disi": int(((d["p50"] < d[["p10", "p90"]].min(axis=1)) | (d["p50"] > d[["p10", "p90"]].max(axis=1))).sum()),
             "sabit_bant": int(((d["p90"] - d["p10"]).abs() < 1e-9).sum()), "negatif_alt": int((d["p10"] < 0).sum()),
             "tavan_ustu": int((d["p90"] > tavan + 1e-9).sum()), "sonsuz": int(sonsuz.sum()),
             "gercek_sifir": int(((d["power_kw"] == 0) & b10 & b90).sum()), "tavan_kw": tavan}
    d["bant_var"] = b10 & b90
    d["saat"] = d["ts_utc"].dt.hour
    return d, rapor


# ---- MEVCUT (ürün) yöntemi: öğrenme ve uygulama ürün işlevleriyle ----------------------------------------------------------------------
def mevcut_ayar(egitim: pd.DataFrame, capacity_kwp: float, alpha: float = ALPHA, min_toplam: int = MIN_TOPLAM) -> dict | None:
    return ks.q_hat_hesapla_df(egitim[["ts_utc", "power_kw", "p10", "p90", "ufuk_saat"]], capacity_kwp, alpha=alpha, min_toplam=min_toplam)


def mevcut_uygula(d: pd.DataFrame, ayar: dict | None, tavan_kw: float) -> tuple[pd.Series, pd.Series]:
    """`konformal_service.uygula_df` ile AYNI kural, satır başına ufukla (q̂ seçimi `q_dizisi`). Ayar yoksa ham = servis."""
    p10, p50, p90 = d["p10"].astype(float), d["p50"].astype(float), d["p90"].astype(float)
    if not ayar or not ayar.get("q_hat"):
        return p10.copy(), p90.copy()
    qs = ks.q_dizisi(ayar, d["saat"].values, d["ufuk_saat"].values if ayar.get("grup") == "saat_ufuk" else None)
    y10 = (p10 - qs).clip(lower=0.0)
    y90 = (p90 + qs).clip(upper=float(tavan_kw)) if tavan_kw else (p90 + qs)
    y10 = np.minimum(y10, p50)
    y90 = np.maximum(y90, p50)
    return pd.Series(y10, index=d.index).where(p10.notna()), pd.Series(y90, index=d.index).where(p90.notna())


# ---- ADAY yöntemler ---------------------------------------------------------------------------------------------------------------------
ADAY_SKORLARI = ("mutlak", "oransal")


def _aday_skor(d: pd.DataFrame, skor: str) -> pd.Series:
    """Uyumsuzluk skoru. 'mutlak': ürünle aynı (kW). 'oransal': aynı skor ham bant genişliğine bölünür (genişliği sıfır satır skorsuzdur)."""
    lo, hi = d[["p10", "p90"]].min(axis=1), d[["p10", "p90"]].max(axis=1)      # ters sıralı ham bant öğrenmede sıralanır
    s_ = pd.concat([lo - d["power_kw"], d["power_kw"] - hi], axis=1).max(axis=1).astype(float)
    if skor == "oransal":
        w = (hi - lo).astype(float)
        s_ = (s_ / w).where(w > 1e-9)
    return s_


def aday_ayar(egitim: pd.DataFrame, capacity_kwp: float, alpha: float = ALPHA, min_toplam: int = MIN_TOPLAM, min_grup: int = MIN_GRUP,
              skor: str = "mutlak") -> dict | None:
    """SAF: ham banttan öğrenir (aynı yüzdelik kuralı; gündüz eşiği ürünle aynı). Toplam < min_toplam → None (AYAR ÜRETİLMEZ).
    Döner: {"grup":"saat_ufuk_n","skor":…,"genel":q,"n":N,"kovalar":{kova:{"n":n,"genel":q|None,"saat":{"h":{"q":q,"n":n}}}}}."""
    from pvquant.services.karne_kurali import gunduz_maskesi
    if skor not in ADAY_SKORLARI:
        raise ValueError("skor " + "|".join(ADAY_SKORLARI))
    d = egitim.dropna(subset=["power_kw", "p10", "p90"])
    d = d[gunduz_maskesi(d["power_kw"], capacity_kwp)]
    sk = _aday_skor(d, skor).dropna()
    d = d.loc[sk.index]
    if len(d) < min_toplam:
        return None
    hane = 3 if skor == "mutlak" else 6
    out = {"alpha": alpha, "grup": "saat_ufuk_n", "skor": skor, "genel": round(_kantil(sk.values, alpha), hane), "n": int(len(d)), "min_grup": min_grup, "kovalar": {}}
    for ad, _u0, _u1 in KOVALAR:
        m = d["kova"] == ad
        n_k = int(m.sum())
        k = {"n": n_k, "genel": (round(_kantil(sk[m].values, alpha), hane) if n_k >= min_grup else None), "saat": {}}
        for h, sg in sk[m].groupby(d.loc[m, "saat"]):
            if len(sg) >= min_grup:
                k["saat"][str(int(h))] = {"q": round(_kantil(sg.values, alpha), hane), "n": int(len(sg))}
        out["kovalar"][ad] = k
    return out


def aday_q(ayar: dict, saatler, kovalar) -> tuple[np.ndarray, np.ndarray]:
    """Satır başına (q̂, düzey). Düzey: 'saat_kova' (kendi grubu) | 'kova' (kova geneli) | 'genel' (genel düzeltme)."""
    q, duzey = [], []
    for h, kv in zip(saatler, kovalar, strict=True):
        k = (ayar["kovalar"].get(kv) or {})
        s_ = (k.get("saat") or {}).get(str(int(h)))
        if s_ is not None:
            q.append(float(s_["q"])); duzey.append("saat_kova")
        elif k.get("genel") is not None:
            q.append(float(k["genel"])); duzey.append("kova")
        else:
            q.append(float(ayar["genel"])); duzey.append("genel")
    return np.array(q, dtype=float), np.array(duzey, dtype=object)


def aday_uygula(d: pd.DataFrame, ayar: dict | None, tavan_kw: float) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Aday bandı kurar: (p10, p90, düzey). Ayar yoksa (sıralanmış) ham döner, düzey 'ayar_yok'.
    'mutlak': pozitif q̂ her düzeyde genişletir; negatif q̂ YALNIZ satırın kendi grubunda ('saat_kova') öğrenildiyse daraltır — başka saatlerin
              kW cinsinden negatif düzeltmesi dar bantlı saate giydirilmez (mevcut kuralda bant P50'ye çöküyordu).
    'oransal': düzeltme = q̂ × ham genişlik (her iki uca); q̂ ≥ −0,5 ile sınırlıdır (bant orta noktanın ötesine geçemez), her düzeyde uygulanır.
    Çıktı (bant varsa): sonlu, 0 ≤ p10 ≤ p50 ≤ p90 ≤ tavan. P50'ye dokunulmaz."""
    p10h, p50, p90h = d["p10"].astype(float), d["p50"].astype(float), d["p90"].astype(float)
    lo, hi = np.minimum(p10h, p90h), np.maximum(p10h, p90h)                     # ters sıralı ham bant sıralanır (değer uydurulmaz)
    tavan = float(tavan_kw)
    if not ayar:
        y10, y90, duzey = lo.clip(lower=0.0), hi.clip(upper=tavan), np.array(["ayar_yok"] * len(d), dtype=object)
    else:
        q, duzey = aday_q(ayar, d["saat"].values, d["kova"].values)
        if ayar.get("skor") == "oransal":
            w = (hi - lo)
            duz = np.maximum(q, -0.5) * w
            y10, y90 = (lo - duz).clip(lower=0.0), (hi + duz).clip(upper=tavan)
        else:
            q_et = np.where((q >= 0) | (duzey == "saat_kova"), q, 0.0)
            y10, y90 = (lo - q_et).clip(lower=0.0), (hi + q_et).clip(upper=tavan)
    y10 = np.where(p50.notna(), np.minimum(y10, p50.clip(lower=0.0, upper=tavan)), y10)      # sıralama: p10 ≤ p50 ≤ p90
    y90 = np.where(p50.notna(), np.maximum(y90, p50.clip(lower=0.0, upper=tavan)), y90)
    y90 = np.maximum(y90, y10)
    return (pd.Series(y10, index=d.index).where(d["bant_var"]), pd.Series(y90, index=d.index).where(d["bant_var"]), pd.Series(duzey, index=d.index))


# ---- günlük enerji aralığı: RC8 senaryo toplamı yöntemi -----------------------------------------------------------------------------------
def gunluk_enerji_araligi(p10, p50, p90, tavan_kw: float | None = None, n: int = N_SENARYO, seed: int = 0, aralik_dk: int = 60) -> dict:
    """Bir günün saatlik bandından günlük enerji aralığı (kWh): senaryolar üretilir, her senaryoda saatler TOPLANIR, sonra kantil alınır
    (`finansal_risk_service` T4.6 A2 ile aynı çağrı). Saatlik P10/P90'ların toplamı DEĞİLDİR."""
    q10, q50, q90 = (np.asarray(x, dtype=float) for x in (p10, p50, p90))
    sen = rm.senaryo_uret(q10, q50, q90, np.zeros(len(q50), dtype=int), n=n, seed=seed, ust_sinir=tavan_kw)
    alt, orta, ust = (float(v) * aralik_dk / 60.0 for v in np.quantile(sen.sum(axis=1), [0.10, 0.50, 0.90]))
    return {"p10_kwh": alt, "p50_kwh": orta, "p90_kwh": ust, "yontem": "senaryo_toplami", "n_senaryo": n}


def gunluk_olasi_araliklar(df: pd.DataFrame | None, tz: str, tavan_kw: float | None = None) -> dict:
    """YH-006 (27.12.2026; kapsamlı ürün denetimi G2-B28, V2-Y01): bir koşunun saatlik bandından YEREL GÜN başına günlük olası aralık (kWh) —
    Tahminler, Yarının riski ve Paylaşım için TEK hesap yolu. {gun (date): {p10_kwh, p50_kwh, p90_kwh, saat}}.

    Eskiden üç yüzey üç ayrı yoldan gidiyordu: Tahminler (web) ve Paylaşım saatlik P10 / P90'ları TOPLUYOR (günlük aralık değildir: saatlerin
    tam bağımlı olduğunu varsayar, aralığı şişirir), Yarının riski senaryo gün toplamının kantilini alıyordu — ama ufkun TAMAMI için tek seferde
    çekilen senaryo kümesinden, yani aynı günün aralığı ufkun kaç gün olduğuna göre değişiyordu.
    Burada her gün KENDİ saatlerinden, sabit tohumla (`gunluk_enerji_araligi`: 400 senaryo, tohum 0) hesaplanır: sonuç ufuktan, çağıran yüzeyden
    ve öteki günlerden bağımsızdır; aynı girdi her yerde aynı sayıyı verir.

    Kural (Yarının riski'nin T4.6 A3 kuralı): günün P50'si olan HER saatinde P10 ve P90 da sonluysa aralık verilir; bir saatte uç eksikse o gün
    için aralık YOKTUR (eksik uç 0 sayılmaz, saatlik toplam günlük aralık diye sunulmaz). P50'si olmayan saat güne katılmaz (kısmi gün: var
    olan saatlerden; `saat` kaç saatin girdiğini söyler). `tavan_kw`: kurulu güç (kWp); senaryo değeri bunu aşamaz. Değerler yuvarlanmaz."""
    if df is None or len(df) == 0 or "p50_kw" not in df:
        return {}
    ix = pd.DatetimeIndex(df.index)
    ix = ix.tz_localize("UTC") if ix.tz is None else ix.tz_convert("UTC")
    sira = np.argsort(ix.asi8, kind="stable"); ix = ix[sira]
    kol = lambda ad: (pd.to_numeric(df[ad], errors="coerce").to_numpy(float)[sira] if ad in df else np.full(len(ix), np.nan))   # noqa: E731
    p10, p50, p90 = kol("p10_kw"), kol("p50_kw"), kol("p90_kw")
    gun = np.asarray(ix.tz_convert(tz).date)
    tavan = float(tavan_kw) if (tavan_kw is not None and np.isfinite(float(tavan_kw)) and float(tavan_kw) > 0) else None
    out: dict = {}
    for g in sorted(set(gun)):
        m = (gun == g) & np.isfinite(p50)
        if not m.any() or not (np.isfinite(p10[m]).all() and np.isfinite(p90[m]).all()):
            continue
        a = gunluk_enerji_araligi(p10[m], p50[m], p90[m], tavan_kw=tavan)
        out[g] = {"p10_kwh": a["p10_kwh"], "p50_kwh": a["p50_kwh"], "p90_kwh": a["p90_kwh"], "saat": int(m.sum())}
    return out


def _kirilim(d: pd.DataFrame, yontemler: dict[str, tuple[pd.Series, pd.Series]], anahtar: pd.Series, min_grup: int) -> dict:
    out = {}
    for g in sorted(set(anahtar.dropna())):
        m = anahtar == g
        satir = {"n": int(m.sum()), "az_veri": bool(int(m.sum()) < min_grup)}
        for ad, (lo, hi) in yontemler.items():
            b = bant_metrikleri(d.loc[m, "power_kw"], lo[m], hi[m], d.loc[m, "p50"] if d.loc[m, "p50"].notna().all() else None)
            satir[ad] = {"picp80_pct": sayi(b["picp80_pct"]), "genislik_kw": sayi(b["genislik_kw"]), "aralik_skoru_kw": sayi(b["aralik_skoru_kw"])}
        out[str(g)] = satir
    return out


def _karar(m: dict, a: dict, n: int, ayarli_dilim: int, min_toplam: int) -> dict:
    """Aday ↔ mevcut. Daha geniş bantla gelen kapsama yakınlaşması, aralık skoru iyileşmiyorsa iyileşme SAYILMAZ."""
    if ayarli_dilim == 0 or n < min_toplam:
        return {"sonuc": "belirsiz", "neden": (f"ortak geçerli saat {n} < {min_toplam}" if n < min_toplam else "hiçbir ileri dilimde ayar öğrenilemedi (az veri)")}
    d_kapsama = abs(a["picp80_pct"] - HEDEF_PICP) - abs(m["picp80_pct"] - HEDEF_PICP)      # < 0: aday hedefe daha yakın
    d_skor = a["aralik_skoru_kw"] - m["aralik_skoru_kw"]                                  # < 0: aday daha iyi
    d_gen = a["genislik_kw"] - m["genislik_kw"]
    pay = 0.01 * abs(m["aralik_skoru_kw"])                                                 # sunum payı (%1); karar eşiği ya da ürün ayarı değildir
    out = {"kapsama_hatasi_fark_pt": sayi(d_kapsama), "aralik_skoru_fark_kw": sayi(d_skor), "genislik_fark_kw": sayi(d_gen), "sunum_payi_kw": sayi(pay)}
    if d_skor < -pay and d_kapsama <= 1.0:
        out.update(sonuc="aday_daha_iyi", neden="aralık skoru düştü ve kapsama hedeften uzaklaşmadı")
    elif d_kapsama < 0 and d_gen > 0 and d_skor >= -pay:
        out.update(sonuc="yalniz_genisleme", neden="kapsama hedefe yaklaştı ama bant genişledi ve aralık skoru iyileşmedi: iyileşme sayılmaz")
    elif d_skor > pay:
        out.update(sonuc="aday_daha_kotu", neden="aralık skoru yükseldi")
    else:
        out.update(sonuc="fark_yok", neden="aralık skoru farkı sunum payının içinde")
    return out


def ileri_degerlendir(df: pd.DataFrame, capacity_kwp: float, *, tz: str = PIYASA_TZ, tavan_kw: float | None = None, pencere_gun: int = PENCERE_GUN,
                      adim_gun: int = ADIM_GUN, alpha: float = ALPHA, min_toplam: int = MIN_TOPLAM, min_grup: int = MIN_GRUP, kunye: dict | None = None) -> dict:
    """Ham / mevcut / aday (ve kayıtlıysa servis) bantları AYNI ileri dilimlerde ve ORTAK geçerli saatlerde ölçer. Her dilimde ayar yalnız
    dilim başından ÖNCEKİ `pencere_gun` günün ölçümüyle öğrenilir; dilimin kendisi öğrenmeye girmez. Hiçbir şey yazılmaz."""
    d, hz = hazirla(df, capacity_kwp, tavan_kw)
    tavan = hz["tavan_kw"]
    out = {"kunye": kunye, "hedef_picp_pct": HEDEF_PICP, "parametreler": {"alpha": alpha, "min_toplam": min_toplam, "min_grup": min_grup, "pencere_gun": pencere_gun,
                                                                       "adim_gun": adim_gun, "kaynak": "konformal_service sabitleri (aday yöntemlerin ek parametresi yoktur)"},
           "veri": hz, "dilimler": [], "ortak": None, "yontemler": {}, "kirilim": {}, "gunluk_enerji": None, "karar": None,
           "degismeyen": "P50, geçmiş yayın, konformal_ayar ve servis bandı değişmez; aday yalnız ölçülür", "birimler": {"guc": "kW", "enerji": "kWh"}}
    if d.empty or d["power_kw"].notna().sum() == 0:
        out["karar"] = {"sonuc": "belirsiz", "neden": "ölçümle eşleşen bant satırı yok"}
        return out
    gun0, gun1 = d["ts_utc"].min().floor("D"), d["ts_utc"].max().floor("D")
    m10 = pd.Series(np.nan, index=d.index); m90 = m10.copy(); a10 = m10.copy(); a90 = m10.copy(); o10 = m10.copy(); o90 = m10.copy()
    duzey = pd.Series(None, index=d.index, dtype=object); duzey_o = duzey.copy(); dilim_no = pd.Series(-1, index=d.index)
    t0 = gun0 + pd.Timedelta(days=adim_gun)
    i = 0
    while t0 <= gun1:
        t1 = t0 + pd.Timedelta(days=adim_gun)
        egitim = d[(d["ts_utc"] < t0) & (d["ts_utc"] >= t0 - pd.Timedelta(days=pencere_gun))]
        sinama = d[(d["ts_utc"] >= t0) & (d["ts_utc"] < t1)]
        am, aa = mevcut_ayar(egitim, capacity_kwp, alpha, min_toplam), aday_ayar(egitim, capacity_kwp, alpha, min_toplam, min_grup)
        ao = aday_ayar(egitim, capacity_kwp, alpha, min_toplam, min_grup, skor="oransal")
        if len(sinama):
            x10, x90 = mevcut_uygula(sinama, am, tavan)
            y10, y90, dz = aday_uygula(sinama, aa, tavan)
            z10, z90, dzo = aday_uygula(sinama, ao, tavan)
            m10.loc[sinama.index], m90.loc[sinama.index], a10.loc[sinama.index], a90.loc[sinama.index] = x10, x90, y10, y90
            o10.loc[sinama.index], o90.loc[sinama.index] = z10, z90
            duzey.loc[sinama.index], duzey_o.loc[sinama.index] = dz, dzo
            dilim_no.loc[sinama.index] = i
        out["dilimler"].append({"no": i, "egitim": {"bas": max(gun0, t0 - pd.Timedelta(days=pencere_gun)).isoformat(), "bit": t0.isoformat(), "satir": int(len(egitim))},
                                "sinama": {"bas": t0.isoformat(), "bit": t1.isoformat(), "satir": int(len(sinama))},
                                "mevcut_ayar": (None if am is None else {"grup": am["grup"], "n": am["n"], "ort_q": am.get("ort_q")}),
                                "aday_ayar": (None if aa is None else {"grup": aa["grup"], "n": aa["n"], "genel": aa["genel"]}),
                                "aday_oransal_ayar": (None if ao is None else {"grup": ao["grup"], "n": ao["n"], "genel": ao["genel"]}),
                                "ayar_uretildi": bool(am is not None and aa is not None and ao is not None)})
        t0, i = t1, i + 1
    ayarli = {x["no"] for x in out["dilimler"] if x["ayar_uretildi"]}
    yontem = {"ham": (d["p10"].astype(float), d["p90"].astype(float)), "mevcut": (m10, m90), "aday": (a10, a90), "aday_oransal": (o10, o90)}
    if "p10_servis" in d.columns and "p90_servis" in d.columns and d["p10_servis"].notna().any():
        yontem["servis_kayitli"] = (d["p10_servis"].astype(float), d["p90_servis"].astype(float))
    ortak = d["power_kw"].notna() & dilim_no.isin(ayarli)
    for lo, hi in yontem.values():
        ortak &= lo.notna() & hi.notna()
    out["ortak"] = {"n": int(ortak.sum()), "tanim": "ölçümü olan, ayar öğrenilmiş ileri dilimlerde, tüm yöntemlerin iki ucu da dolu saatler",
                    "dislanan": {"olcum_eksik": int((d["power_kw"].isna() & (dilim_no >= 0)).sum()), "ayar_ogrenilemeyen_dilim": int(((dilim_no >= 0) & ~dilim_no.isin(ayarli)).sum()),
                                 "ilk_dilim_oncesi": int((dilim_no < 0).sum()), "bant_eksik_ya_da_tek_tarafli": int((dilim_no.isin(ayarli) & d["power_kw"].notna() & ~ortak).sum())},
                    "ayarli_dilim": len(ayarli), "toplam_dilim": len(out["dilimler"]), "gercek_sifir": int((ortak & (d["power_kw"] == 0)).sum())}
    if int(ortak.sum()) == 0:
        out["karar"] = _karar({}, {}, 0, len(ayarli), min_toplam)
        return out
    o = d[ortak]
    p50_tam = o["p50"] if o["p50"].notna().all() else None
    for ad, (lo, hi) in yontem.items():
        b = bant_metrikleri(o["power_kw"], lo[ortak], hi[ortak], p50_tam, alpha)
        son10, son90 = lo[ortak], hi[ortak]
        out["yontemler"][ad] = {"n": b["n_bant"], "picp80_pct": sayi(b["picp80_pct"]), "kapsama_hatasi_pt": sayi(b["picp80_pct"] - HEDEF_PICP), "genislik_kw": sayi(b["genislik_kw"]),
                                "kantil_kaybi_kw": sayi(b["kantil_kaybi_kw"]), "aralik_skoru_kw": sayi(b["aralik_skoru_kw"]), "ters_sira": b["ters_sira"],
                                "sifir_genislik": int(((son90 - son10).abs() < 1e-9).sum()), "negatif_alt": int((son10 < 0).sum()), "tavan_ustu": int((son90 > tavan + 1e-9).sum()),
                                "p50_bant_disi": (None if p50_tam is None else int(((o["p50"] < son10 - 1e-9) | (o["p50"] > son90 + 1e-9)).sum())),
                                "sonlu": bool(np.isfinite(son10).all() and np.isfinite(son90).all())}
    out["yontemler"]["aday"]["duzey_dagilimi"] = {str(k): int(v) for k, v in duzey[ortak].value_counts().sort_index().items()}
    out["yontemler"]["aday_oransal"]["duzey_dagilimi"] = {str(k): int(v) for k, v in duzey_o[ortak].value_counts().sort_index().items()}
    ysec = {ad: (lo[ortak], hi[ortak]) for ad, (lo, hi) in yontem.items()}
    yerel = o["ts_utc"].dt.tz_convert(tz)
    out["kirilim"] = {"saat_yerel": _kirilim(o, ysec, yerel.dt.hour, min_grup), "ufuk": _kirilim(o, ysec, o["kova"], min_grup),
                      "mevsim": _kirilim(o, ysec, yerel.dt.month.map(MEVSIM), min_grup)}
    # ---- günlük enerji (senaryo toplamı): (koşu günü, yerel gün) başına; P50 tam olan gruplar ----
    kosu = (o["ts_utc"] - pd.to_timedelta(o["ufuk_saat"], unit="h")).dt.floor("D") if "run_at" not in o.columns else pd.to_datetime(o["run_at"], utc=True)
    grp = pd.DataFrame({"kosu": kosu.dt.strftime("%Y-%m-%dT%H:%M").to_numpy(), "gun": yerel.dt.strftime("%Y-%m-%d").to_numpy()}, index=o.index)
    gunluk = {ad: {"n_gun": 0, "kapsanan": 0, "genislik_kwh": []} for ad in ysec}
    for _anahtar, ix in grp.groupby(["kosu", "gun"]).groups.items():
        if len(ix) < 6 or o.loc[ix, "p50"].isna().any():
            continue
        gercek = float(o.loc[ix, "power_kw"].sum())
        for ad, (lo, hi) in ysec.items():
            r = gunluk_enerji_araligi(lo.loc[ix].values, o.loc[ix, "p50"].values, hi.loc[ix].values, tavan)
            gunluk[ad]["n_gun"] += 1
            gunluk[ad]["kapsanan"] += int(r["p10_kwh"] <= gercek <= r["p90_kwh"])
            gunluk[ad]["genislik_kwh"].append(r["p90_kwh"] - r["p10_kwh"])
    out["gunluk_enerji"] = {"yontem": "senaryo_toplami (risk_motoru.senaryo_uret; saatlik kantiller toplanmaz)", "n_senaryo": N_SENARYO,
                            "yontemler": {ad: {"n_gun": v["n_gun"], "picp80_pct": sayi(v["kapsanan"] / v["n_gun"] * 100.0 if v["n_gun"] else None),
                                               "ortalama_genislik_kwh": sayi(float(np.mean(v["genislik_kwh"])) if v["genislik_kwh"] else None)} for ad, v in gunluk.items()}}
    out["karar"] = _karar(out["yontemler"]["mevcut"], out["yontemler"]["aday"], int(ortak.sum()), len(ayarli), min_toplam)
    out["karar"]["aday_oransal"] = _karar(out["yontemler"]["mevcut"], out["yontemler"]["aday_oransal"], int(ortak.sum()), len(ayarli), min_toplam)
    out["karar"]["not"] = "Ölçümdür; servis ayarını değiştirmez. Adayın benimsenmesi ayrı karardır (gerçek saha verisiyle ileriye dönük doğrulama gerekir)."
    return out


YUKLE_SQL = (
    "SELECT f.ts_utc, s.power_kw, f.p50_kw AS p50, COALESCE(f.p10_ham_kw, f.p10_kw) AS p10, COALESCE(f.p90_ham_kw, f.p90_kw) AS p90, "
    "f.p10_kw AS p10_servis, f.p90_kw AS p90_servis, r.run_at, EXTRACT(EPOCH FROM (f.ts_utc - r.run_at)) / 3600.0 AS ufuk_saat "
    "FROM forecast_values f JOIN forecast_runs r ON r.id=f.run_id "
    "JOIN scada_hourly s ON s.plant_id=f.plant_id AND s.ts_utc=f.ts_utc AND {kalite} "
    "WHERE f.plant_id=:p AND f.ts_utc >= :bas AND f.ts_utc < :bit AND {yayin} "
    "AND f.ts_utc - r.run_at BETWEEN INTERVAL '0 hour' AND INTERVAL '168 hour' ORDER BY f.ts_utc, r.run_at")


def santral_belirsizlik(tenant_id, plant: dict, bas, bit, *, veri_turu: str = "gecmise_donuk") -> dict:
    """DB (salt okunur): yayımlanmış koşuların ham ve servis bandı + ölçüm → `ileri_degerlendir`. Süzgeçler ürünle aynı
    (`kalite_sozlugu` karne koşulu, `karne_kurali.yayin_kosu_sql`). `konformal_ayar` ve `forecast_values` değişmez."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    from pvquant.services import kalite_sozlugu as kz
    from pvquant.services.degerlendirme.ortak import kunye as _kunye
    from pvquant.services.karne_kurali import yayin_kosu_sql
    with tenant_baglami(tenant_id) as s:
        df = pd.read_sql(text(YUKLE_SQL.format(kalite=kz.sql_kosulu("karne", "s"), yayin=yayin_kosu_sql("r"))), s.connection(),
                         params={"p": plant["id"], "bas": pd.Timestamp(bas).to_pydatetime(), "bit": pd.Timestamp(bit).to_pydatetime()}, parse_dates=["ts_utc", "run_at"])
    k = _kunye(tenant_id=tenant_id, plant_id=plant["id"], veri_turu=veri_turu, hedef_bas=bas, hedef_bit=bit, saat_dilimi=plant.get("tz"),
               kaynak="forecast_values (ham + servis bandı) + scada_hourly, yayımlanmış koşular (salt okunur)")
    if df.empty:
        return {"kunye": k, "karar": {"sonuc": "belirsiz", "neden": "bu dönemde ölçümle eşleşen yayımlanmış bant yok"}, "ortak": {"n": 0}, "yontemler": {}}
    ac = float(plant.get("ac_limit_kw") or 0.0)
    return ileri_degerlendir(df, float(plant["capacity_kwp"]), tz=plant.get("tz") or PIYASA_TZ, tavan_kw=(ac if ac > 0 else None), kunye=k)
