"""Faz 3 tur 2 P5 (04.12.2026) — PORTFÖY SENARYO MOTORU (saf; DB/ağ yok; yeni para formülü yok).

Santral risk motorunun (`risk_motoru`: kantil fonksiyonu, yön senaryoları, fiyat çerçevesi, saatlik maliyet aritmetiği) çok santralli genişletmesi:
1. Senaryo: Gauss kopula — santraller arası bağımlılık ρ (büzülmüş korelasyon; PSD değilse en yakın PSD izdüşümü, tekilse özdeğer ayrışımı; ikisi de
   meta'da bayraklı), gün içi saatler arası bağımlılık santral risk motoruyla aynı (√ρ_saat·Z_gün + √(1−ρ_saat)·ε). Santral marjinali parçalı doğrusal
   kantil eşlemesi (P10/P50/P90 + kuyruk, [0, AC sınırı]). N = 400–1000, sabit tohum (yeniden üretilebilir).
2. Her senaryoda türün kuralı: analitik = Σ santral maliyeti; DSG = katılımcı eşiğiyle netleşme (grupta netleşen kısım grup fiyatıyla, aşan kısım üyede;
   KÜPST UEVÇB bazında, netleşmez; DUY m.110/111 — `dengesizlik.dsg_saatlik` ile aynı aritmetik); toplayıcı = portföy net sapması tek birimde (R-42 yorum),
   KÜPST münferit (KB-05; topluluk bilgisi verilirse KB-04).
3. Çıktı: seçenek başına beklenen maliyet, %10/%90, santral bazında program farkı ve değişen saat sayısı; seçenekler arası fark ve
   «güçlü tercih yok» (FD-14: fark < yayılımın %10'u). Maliyet artı = portföy aleyhine (kayıp + KÜPST); senaryo farkı kazanç vaadi değildir.
Sınır (meta): gauss kopula kuyruk bağımlılığını küçük gösterebilir; üretim hatası ⟂ sistem yönü varsayımı (duyarlılık `yon_duyarlilik`)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from pvquant.ext.platform import risk_motoru as rm

SURUM = "2026-12-04"
TURLER = ("analitik", "dsg", "toplayici")
SECENEK_AD = {"taslak": "Mevcut taslak", "sapanlar": "Yalnız sapan santraller", "ortanca": "Tüm santrallerde ortanca", "temkinli": "Kural tabanlı temkinli"}   # 06.12 İ-2: «P45» iç terimi müşteri yüzeyinden kalktı (kantil 0,45 değişmedi)
GUCLU_TERCIH_ORAN = 0.10
SAPAN_ESIK = 0.05


# ---------------------------------------------------------------- korelasyon: PSD izdüşümü ve güvenli ayrışım (FD-11, ÖR-7)
def psd_izdusum(R: np.ndarray, esik: float = -1e-10) -> tuple[np.ndarray, bool, float]:
    """En yakın PSD izdüşümü: özdeğer kırpma (≥ 0) + birim köşegene ölçekleme (Higham'ın tek adımlı yaklaşımı; ÖR-7 ile sınanmış).
    Döner (R_psd, bayrak, en_kucuk_ozdeger). Simetrik girdi varsayılır; simetrikleştirilir."""
    R = np.asarray(R, dtype=float)
    R = 0.5 * (R + R.T)
    lam, V = np.linalg.eigh(R)
    en_kucuk = float(lam.min()) if lam.size else 0.0
    if en_kucuk >= esik:
        return R, False, en_kucuk
    lam_k = np.clip(lam, 0.0, None)
    P = (V * lam_k) @ V.T
    d = np.sqrt(np.clip(np.diag(P), 1e-18, None))
    P = P / np.outer(d, d)
    P = 0.5 * (P + P.T); np.fill_diagonal(P, 1.0)
    return P, True, en_kucuk


def guvenli_ayrisim(R: np.ndarray) -> tuple[np.ndarray, str]:
    """L öyle ki L·Lᵀ = R: Cholesky; tekilse (özdeğer ≈ 0) özdeğer ayrışımı V·√Λ (Cholesky hatası yok). Döner (L, yöntem)."""
    R = np.asarray(R, dtype=float)
    try:
        return np.linalg.cholesky(R), "cholesky"
    except np.linalg.LinAlgError:
        lam, V = np.linalg.eigh(0.5 * (R + R.T))
        # 06.12.2026: özvektör işareti LAPACK'a bağlıdır (macOS Accelerate −v, Linux OpenBLAS +v; dejenere uzayda keyfi). L·Lᵀ = R her iki
        # işaretle sağlanır, ancak z = ε·Lᵀ örneklemi işarete göre değişir → «aynı tohum → bit bit aynı» yalnız platform içinde geçerli olurdu.
        # Kural: her sütunun en büyük mutlak bileşeni pozitif → L platformdan bağımsız (CI Linux ↔ yerel macOS aynı senaryo).
        isaret = np.sign(V[np.argmax(np.abs(V), axis=0), np.arange(V.shape[1])]); isaret[isaret == 0] = 1.0
        return (V * isaret) * np.sqrt(np.clip(lam, 0.0, None)), "ozdeger"


def rho_hazirla(rho, adlar: list[str]) -> tuple[np.ndarray, dict]:
    """ρ (DataFrame ya da dizi ya da None) → (N×N) matris + meta {psd_izdusum, tekil, yontem, en_kucuk_ozdeger}. None → ρ = 1 (ihtiyatlı; FD-11)."""
    n = len(adlar)
    if rho is None:
        R = np.ones((n, n)); meta = {"kaynak": "yetersiz veri: ρ = 1 (tam bağımlı, ihtiyatlı)"}
    elif isinstance(rho, pd.DataFrame):
        R = rho.reindex(index=adlar, columns=adlar).to_numpy(dtype=float); meta = {"kaynak": "büzülmüş korelasyon"}
        R = np.where(np.isfinite(R), R, 1.0)
    else:
        R = np.asarray(rho, dtype=float); meta = {"kaynak": "verilen"}
    R = np.clip(R, -1.0, 1.0); np.fill_diagonal(R, 1.0)
    Rp, bayrak, en_kucuk = psd_izdusum(R)
    L, yontem = guvenli_ayrisim(Rp)
    meta.update({"psd_izdusum": bool(bayrak), "en_kucuk_ozdeger": round(en_kucuk, 6), "tekil": yontem == "ozdeger", "ayrisim": yontem})
    return Rp, {**meta, "_L": L}


# ---------------------------------------------------------------- senaryo üretimi
def senaryo_uret(santral_kantilleri: dict[str, dict], rho, n: int = 600, tohum: int = 0, ust_sinir: dict[str, float] | None = None,
                 gun_idx: np.ndarray | None = None, rho_saat: float = rm.VARSAYILAN_RHO) -> dict:
    """santral_kantilleri[ad] = {p10, p50, p90} (H,) kW ya da MWh (birim korunur). Döner {senaryolar: {ad: (n, H)}, toplam: (n, H), rho, meta}.
    Aynı tohum → bit bit aynı. Gün içi bağımlılık santral risk motoruyla aynı; santraller arası L ile."""
    adlar = list(santral_kantilleri)
    if not adlar:
        return {"senaryolar": {}, "toplam": np.zeros((n, 0)), "rho": np.zeros((0, 0)), "meta": {"santral": 0}}
    H = len(np.asarray(santral_kantilleri[adlar[0]]["p50"]))
    gun_idx = np.zeros(H, dtype=int) if gun_idx is None else np.asarray(gun_idx, dtype=int)
    n_gun = int(gun_idx.max()) + 1 if H else 0
    R, meta = rho_hazirla(rho, adlar); L = meta.pop("_L"); N = len(adlar)
    rng = np.random.default_rng(tohum)
    g = rng.standard_normal((n, n_gun, N)) @ L.T          # gün etkeni, santraller arası bağımlı
    e = rng.standard_normal((n, H, N)) @ L.T              # saat etkeni, santraller arası bağımlı
    z = np.sqrt(rho_saat) * g[:, gun_idx, :] + np.sqrt(1.0 - rho_saat) * e
    u = rm._phi(z)
    sen = {}
    for j, ad in enumerate(adlar):
        k = santral_kantilleri[ad]
        sen[ad] = rm.kantil_fonksiyonu(u[:, :, j], np.asarray(k["p10"], float), np.asarray(k["p50"], float), np.asarray(k["p90"], float), (ust_sinir or {}).get(ad))
    toplam = np.sum(np.stack([sen[a] for a in adlar], axis=0), axis=0)
    return {"senaryolar": sen, "toplam": toplam, "rho": R, "meta": {**meta, "santral": N, "n": int(n), "tohum": int(tohum), "rho_saat": float(rho_saat), "surum": SURUM,
                                                                      "sinir": "gauss kopula kuyruk bağımlılığını küçük gösterebilir; üretim hatası ⟂ sistem yönü varsayımı"}}


# ---------------------------------------------------------------- türe göre maliyet (L2 kuralı her senaryoda)
@dataclass
class TurGirdisi:
    """Kural girdileri: fc santral başına fiyat çerçevesi (aynı idx), yon (n, H) yön kodu, esik (H,) DSG eşiği (None → eşik yok: tamamı grupta),
    katilimci {ad: kod} (aynı katılımcının santralleri eşik için birleşir), uecm {ad: (H,)} (PK-03 NSM için; yoksa 0), topluluk {ad: kod} (KB-04)."""
    fc: dict[str, rm.SaatlikFiyatCercevesi]
    yon: np.ndarray
    esik: np.ndarray | None = None
    katilimci: dict[str, str] | None = None
    uecm: dict[str, np.ndarray] | None = None
    topluluk: dict[str, str] | None = None


def _grup_kaybi(edm: np.ndarray, fc: rm.SaatlikFiyatCercevesi, yon: np.ndarray) -> np.ndarray:
    """Bir sapma dizisinin (n, H) PTF'ye göre kaybı (artı = maliyet) — `risk_motoru.saatlik_maliyet` aritmetiği."""
    h = np.arange(edm.shape[1]); p_poz = fc.p_poz[h, yon]; p_neg = fc.p_neg[h, yon]
    poz = np.clip(edm, 0.0, None); neg = np.clip(-edm, 0.0, None)
    return poz * (fc.ptf[None, :] - p_poz) + neg * (p_neg - fc.ptf[None, :])


def tur_maliyeti(tur: str, senaryolar: dict[str, np.ndarray], program: dict[str, np.ndarray], girdi: TurGirdisi) -> dict:
    """Her senaryo için toplam maliyet (n,) ve santral/katılımcı kalemleri. Birimler MWh ve TL/MWh (fc).
    analitik: Σ santral (kayıp + KÜPST). dsg: PH_p = max(NAM, NSM) katılımcı bazında (saf üretici: max(ΣA, ΣF)); grupta netleşen = clip(EDM_p, ±eşik·PH_p),
    grup net EDM grup fiyatıyla; aşan kısım üyede; KÜPST santral (UEVÇB) bazında ayrı ve netleşmez. toplayici: net EDM tek birimde; KÜPST santral bazında
    (topluluk verilirse topluluk birimi: KB-04)."""
    if tur not in TURLER:
        raise ValueError("tur " + "|".join(TURLER))
    adlar = list(program)
    n, H = next(iter(senaryolar.values())).shape
    yon = girdi.yon
    kupst = np.zeros((n, H)); kayip_tek = np.zeros((n, H)); detay = {}
    edm = {ad: senaryolar[ad] - np.asarray(program[ad], float)[None, :] for ad in adlar}
    # KÜPST: UEVÇB (santral) bazında; topluluk verilirse aynı topluluktaki santraller tek birim (KB-04)
    gruplar: dict[str, list[str]] = {}
    for ad in adlar:
        gruplar.setdefault((girdi.topluluk or {}).get(ad) or f"__{ad}", []).append(ad)
    for kod, uyeler in gruplar.items():
        fc = girdi.fc[uyeler[0]]
        prog = np.sum([np.asarray(program[a], float) for a in uyeler], axis=0)
        ger = np.sum([senaryolar[a] for a in uyeler], axis=0)
        if girdi.uecm:
            ger = ger - np.sum([np.asarray((girdi.uecm or {}).get(a, np.zeros(H)), float) for a in uyeler], axis=0)[None, :]   # net sapma (Karar 14907, lisanslı)
        c = rm.saatlik_maliyet(prog, ger, yon, fc)
        kupst += c["kupst"]
        for a in uyeler:
            detay[a] = {"kupst_tl": float(c["kupst"].sum(axis=1).mean()) / len(uyeler)}
    for ad in adlar:
        kayip_tek += _grup_kaybi(edm[ad], girdi.fc[ad], yon)
        detay[ad]["kayip_tek_tl"] = float(_grup_kaybi(edm[ad], girdi.fc[ad], yon).sum(axis=1).mean())
    if tur == "analitik":
        toplam = kayip_tek + kupst
        return {"toplam": toplam.sum(axis=1), "kayip": kayip_tek.sum(axis=1), "kupst": kupst.sum(axis=1), "detay": detay, "netlesme_farki": np.zeros(n)}
    if tur == "toplayici":
        net = np.sum([edm[a] for a in adlar], axis=0)
        kayip_net = _grup_kaybi(net, girdi.fc[adlar[0]], yon)
        toplam = kayip_net + kupst
        return {"toplam": toplam.sum(axis=1), "kayip": kayip_net.sum(axis=1), "kupst": kupst.sum(axis=1), "detay": detay,
                "netlesme_farki": (kayip_net - kayip_tek).sum(axis=1)}
    # DSG: katılımcı bazında eşik
    kat: dict[str, list[str]] = {}
    for ad in adlar:
        kat.setdefault((girdi.katilimci or {}).get(ad) or ad, []).append(ad)
    grup_edm = np.zeros((n, H)); kayip_birey = np.zeros((n, H))
    for kod, uyeler in kat.items():
        A = np.sum([senaryolar[a] for a in uyeler], axis=0); F = np.sum([np.asarray(program[a], float) for a in uyeler], axis=0)[None, :]
        uecm_p = np.sum([np.asarray((girdi.uecm or {}).get(a, np.zeros(H)), float) for a in uyeler], axis=0)[None, :] if girdi.uecm else 0.0
        nam = A; nsm = uecm_p + F          # TSM/TAM yoksa NSM ≈ UEÇM + F (PK-03 ürün kuralı)
        ph = np.maximum(nam, nsm)
        e_p = (A - uecm_p) - F
        if girdi.esik is None:
            w = e_p
        else:
            t = np.asarray(girdi.esik, float)[None, :] * ph
            t = np.where(np.isnan(t), np.abs(e_p), t)
            w = np.clip(e_p, -t, t)
        grup_edm += w
        kayip_birey += _grup_kaybi(e_p - w, girdi.fc[uyeler[0]], yon)
    kayip_grup = _grup_kaybi(grup_edm, girdi.fc[adlar[0]], yon)
    toplam = kayip_grup + kayip_birey + kupst
    return {"toplam": toplam.sum(axis=1), "kayip": (kayip_grup + kayip_birey).sum(axis=1), "kupst": kupst.sum(axis=1), "detay": detay,
            "grup": kayip_grup.sum(axis=1), "bireysel": kayip_birey.sum(axis=1), "netlesme_farki": ((kayip_grup + kayip_birey) - kayip_tek).sum(axis=1)}


# ---------------------------------------------------------------- program seçenekleri ve değerlendirme
def secenekler_kur(santral_kantilleri: dict[str, dict], taslak: dict[str, np.ndarray] | None, ust_sinir: dict[str, float] | None = None,
                   sapan_esik: float = SAPAN_ESIK) -> dict[str, dict[str, np.ndarray]]:
    """Dört seçenek (03 §4.4 madde 6): taslak (KGÜP arşivi/bildirilen; yoksa P50), yalnız sapan santraller (|P50 − taslak| > %5 → P50), tüm santrallerde ortanca,
    kural tabanlı temkinli (P45). Programlar MWh; AC sınırı kırpılır."""
    out: dict[str, dict[str, np.ndarray]] = {"taslak": {}, "sapanlar": {}, "ortanca": {}, "temkinli": {}}
    for ad, k in santral_kantilleri.items():
        p10, p50, p90 = (np.asarray(k[x], float) for x in ("p10", "p50", "p90"))
        us = (ust_sinir or {}).get(ad)
        t = np.asarray(taslak[ad], float) if taslak and taslak.get(ad) is not None else p50.copy()
        t = np.where(np.isfinite(t), t, p50)
        out["taslak"][ad] = t
        sap = np.abs(p50 - t) > sapan_esik * np.maximum(np.abs(t), 1e-9)
        out["sapanlar"][ad] = np.where(sap, p50, t)
        out["ortanca"][ad] = p50.copy()
        out["temkinli"][ad] = rm.kantil_programi(0.45, p10, p50, p90, us)
    return out


def _kantiller(x: np.ndarray) -> dict:
    return {"beklenen_tl": float(np.mean(x)), "p10_tl": float(np.quantile(x, 0.10)), "p90_tl": float(np.quantile(x, 0.90)), "p50_tl": float(np.quantile(x, 0.50))}


def secenekleri_degerlendir(tur: str, senaryolar: dict[str, np.ndarray], secenekler: dict[str, dict[str, np.ndarray]], girdi: TurGirdisi,
                            taslak_kodu: str = "taslak") -> list[dict]:
    """Her seçenek için maliyet dağılımı (artı = maliyet) + santral bazında taslak/senaryo MWh ve değişen saat sayısı."""
    out = []
    taslak = secenekler.get(taslak_kodu) or {}
    for kod, prog in secenekler.items():
        m = tur_maliyeti(tur, senaryolar, prog, girdi)
        santral = []
        for ad, p in prog.items():
            t = taslak.get(ad, p)
            santral.append({"ad": ad, "taslak_mwh": round(float(np.nansum(t)), 3), "senaryo_mwh": round(float(np.nansum(p)), 3),
                            "degisen_saat": int(np.sum(np.abs(np.asarray(p) - np.asarray(t)) > 1e-9)), "kupst_tl": round(m["detay"][ad]["kupst_tl"], 2)})
        out.append({"kod": kod, "ad": SECENEK_AD.get(kod, kod), **{k: round(v, 2) for k, v in _kantiller(m["toplam"]).items()},
                    "kayip_tl": round(float(np.mean(m["kayip"])), 2), "kupst_tl": round(float(np.mean(m["kupst"])), 2),
                    "netlesme_farki_tl": round(float(np.mean(m["netlesme_farki"])), 2), "santral": santral})
    return out


def tercih(secenekler: list[dict], oran: float = GUCLU_TERCIH_ORAN) -> dict:
    """FD-14: en düşük beklenen maliyetli seçenek; ikinci ile fark o seçeneğin %10–%90 yayılımının `oran` katından küçükse «güçlü tercih yok»."""
    if not secenekler:
        return {"en_dusuk": None, "guclu": False, "fark_tl": None, "yayilim_tl": None, "metin": "Seçenek yok."}
    sirali = sorted(secenekler, key=lambda s: s["beklenen_tl"])
    en = sirali[0]; yay = max(float(en["p90_tl"] - en["p10_tl"]), 0.0)
    fark = float(sirali[1]["beklenen_tl"] - en["beklenen_tl"]) if len(sirali) > 1 else 0.0
    guclu = len(sirali) > 1 and fark >= oran * yay and yay > 0
    return {"en_dusuk": en["kod"], "guclu": bool(guclu), "fark_tl": round(fark, 2), "yayilim_tl": round(yay, 2),
            "metin": ("Seçenekler arasındaki fark senaryo yayılımına göre küçük; güçlü tercih yok. Fark senaryo farkıdır, kazanç vaadi değildir." if not guclu
                      else f"«{en['ad']}» seçeneği beklenen maliyeti en düşük veriyor; fark senaryo farkıdır, kazanç vaadi değildir.")}


def yon_duyarlilik(tur: str, senaryolar: dict[str, np.ndarray], program: dict[str, np.ndarray], girdi: TurGirdisi, yon_alt: np.ndarray) -> dict:
    """Üretim hatası ⟂ sistem yönü varsayımı için duyarlılık: aynı senaryolar, alternatif yön dizisi (ör. geçmiş ortak dağılımdan). Farkı meta'ya yazmak için."""
    a = tur_maliyeti(tur, senaryolar, program, girdi)
    g2 = TurGirdisi(girdi.fc, yon_alt, girdi.esik, girdi.katilimci, girdi.uecm, girdi.topluluk)
    b = tur_maliyeti(tur, senaryolar, program, g2)
    return {"bagimsiz_tl": round(float(np.mean(a["toplam"])), 2), "alternatif_tl": round(float(np.mean(b["toplam"])), 2), "fark_tl": round(float(np.mean(b["toplam"]) - np.mean(a["toplam"])), 2)}


# ---------------------------------------------------------------- yön ⟂ üretim hatası varsayımının duyarlılığı (geçmiş ortak dağılım)
def kosullu_yon_olasiligi(sapma_mwh: pd.Series, yon: pd.Series) -> dict[int, np.ndarray] | None:
    """Geçmiş saatlerden P(yön | portföy sapma işareti): {+1: [acik, fazla, dengede], −1: [...]} (0 sapma işareti düşer). Her işaret için ≥ 30 saat yoksa None."""
    s = pd.to_numeric(sapma_mwh, errors="coerce"); y = yon.reindex(s.index).astype(object)
    out = {}
    for isaret in (1, -1):
        m = (np.sign(s) == isaret) & y.isin(list(rm.YONLER))
        if int(m.sum()) < 30:
            return None
        say = y[m].value_counts()
        out[isaret] = np.array([float(say.get(k, 0)) for k in rm.YONLER]) / float(m.sum())
    return out


def yon_kosullu(sapma: np.ndarray, kosullu: dict[int, np.ndarray], tohum: int = 1) -> np.ndarray:
    """Alternatif yön dizisi (n, H): her senaryo-saatte yön, o saatteki portföy sapmasının işaretine koşullu geçmiş sıklıkla çekilir (ρ_saat yok; duyarlılık içindir).
    Sapma 0 ise +1 tablosu."""
    rng = np.random.default_rng(tohum)
    u = rng.random(sapma.shape)
    isaret = np.where(np.sign(sapma) < 0, -1, 1)
    c_poz = np.cumsum(kosullu[1]); c_neg = np.cumsum(kosullu[-1])
    yon_p = (u[:, :, None] > c_poz[None, None, :]).sum(axis=2); yon_n = (u[:, :, None] > c_neg[None, None, :]).sum(axis=2)
    return np.where(isaret > 0, yon_p, yon_n).clip(0, 2)
