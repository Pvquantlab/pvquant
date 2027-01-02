"""Uzlaştırma kalemleri simülatörü — EDT (DUY m.110(1)-(2)) ve KÜPST (m.110(3)-(6)); kural TARİHE göre (kurallar.py, F-01).

Saatlik (uzlaştırma dönemi u = saat, m.91(1) değişmedi; 15 dakikaya geçen yalnız DGP «ç» alt dönemi (m.91(2), Geçici 40: 1.1.2028'den önce
başlatılmaz) — o zaman SMF_N/SMF_P çeyrek SMF'lerin max/min'i olur; 2026'da saat içinde tek SMF var, SMF_N = SMF_P = saatlik SMF — çıkarım, metinde açık hüküm yok):
  EDM = gerçekleşen − piyasa pozisyonu (pozisyon verilmezse KGÜP; MWh).
  2025 rejimi (≤31.12.2025): P(−) = max(PTF, SMF)·(1+k); P(+) = min(PTF, SMF)·(1−l); k = l = 0,03.
  2026 rejimi (≥1.1.2026): P(−) = max(V, PTF, SMF_N)·(1+k_yön); max(PTF, SMF_N) = AFL ise P(−) = AFL·1,05·(1+k_yön) [AFL dalı].
                           P(+) = min(PTF, SMF_P)·(1−l_yön); min(PTF, SMF_P) < V ise P(+) = −B·(1+l_yön) [B dalı: fazla üretim BORÇ].
                           k/l sistem yönüne göre (Karar 14030); yön verisi yoksa hesap «yon_eksik» durumuyla DURUR — yön SMF>PTF'den çıkarılmaz.
  EDT(−) = |EDM⁻|·P(−) (katılımcı öder, pozitif yazılır); EDT(+) = EDM⁺·P(+) (katılımcı alır; negatifse öder).
  Programa göre kayıp (karne dili, C §2.2) = eksikte |EDM|·(P(−) − PTF), fazlada EDM·(PTF − P(+)) → «dengesizlik_maliyeti».
  Referans (kusursuz program) geliri = gerçekleşen·PTF; gerçekleşen gelir = pozisyon·PTF + EDT(+) − EDT(−).
KÜPST: UDÜPS = |UEVM − BUDÜP| (≤31.10.2026) ya da |(UEVM − UEÇM) − BUDÜP| (1.11.2026'dan, Karar 14907); KÜPSM = max(0, UDÜPS − m·BUDÜP);
  KÜPST = KÜPSM·max(taban 750; nihai PTF; SMF)·n — payda toleransı aşan MWh (KÜPSM). m/n segment, tarih ve aylık arıza sayısına göre (kurallar.py).
  BUDÜP verilmezse KGÜP (varsayım: talimat ve SRDM/SFHM yok → KGÜP = KUDÜP; talimatlı saatte tolerans tabanı eksik kalır — v2.537 DK-189).
  m/n doğrulanamıyorsa (segment seçilmemiş, 2025 iletime bağlı lisanssız) KÜPST NaN + durum «kupst_hesaplanamaz» — 0 YAZILMAZ.
Aylık (m.110(1)): 2025 tek net EDT; 1.1–18.10.2026 EDTA = max(ΣEDT(+);0), EDTB = ΣEDT(−) − min(ΣEDT(+);0);
  19.10.2026'dan dönem bazında (B borcu alacakla netleşmez): EDTA = Σ max(EDT(+);0), EDTB = ΣEDT(−) − Σ min(EDT(+);0).
EDT ve KÜPST hiçbir yerde tek sayı olarak sunulmaz; toplam yalnız «uzlaştırma kalemleri toplamı» (toplam_maliyet = kayıp + KÜPST).
DSG (dsg_saatlik): üye PH = max(UEVM, satış); eşik tarihe göre (%10 → %5 → 1.1.2027'den %4,9); eşik altı grup içinde netleşir, aşan bireysel EDT DST faturasına girer
  (üyeye aktarımı sözleşmesel); KÜPST üye bazında toplanır, netleşmez (DUY m.110(3)-(4)). v2.537 DK-255: docstring güncel davranışa çekildi.
Teminat: son 3 ayın en yüksek aylık EDT(−) × risk katsayısı — sadeleştirilmiş gösterge, Teminat U&E ile doğrulanmadı.
Kıyas: iki program (ör. referans vs PVQuant) → aylık kalem farkı (kolon adı 'kurtarilan_tl' API sözleşmesidir; ekranda «referansa göre fark»).
"""
from __future__ import annotations

from pvquant.zaman import PIYASA_TZ

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from pvquant.ext.turkiye import kurallar as kr
# v2.535 dayanak künyeleri [DUY, KARAR_13025, KARAR_14029, KARAR_14030, KARAR_14907, KARAR_14911, KARAR_13869, KARAR_15046, AFL_UE, TUE, TOPLAYICI, YAZ_SAATI] — bu dosyadaki madde atıflarının birincil yayımı (RG tarih-sayı, karar no); metin kunye.py sicilinden üretildi,
# tests/test_kunye_bekcisi.py sicille eş tutar (kaynak: 03.11.2026 doğrulama arşivi 03_Kaynak_Envanteri).
DAYANAK_KUNYELERI = (
    'DUY: Elektrik Piyasası Dengeleme ve Uzlaştırma Yönetmeliği, RG 14.04.2009-27200; değişiklikler RG 28.03.2015-29309, 30.10.2016-29873, 18.01.2018-30305, 09.08.2019-30857, 02.02.2020-31027, 19.11.2022-32018, 19.12.2023-32404, 17.12.2024-32755, 21.01.2025-32789, 29.12.2025-33122, 19.10.2026-33405, 21.10.2026-33407, 05.12.2026-33451; '
    'Karar 13025: EPDK Kurul Kararı 13025 (KÜPST 2025), RG 17.12.2024-32755; '
    'Karar 14029: EPDK Kurul Kararı 14029 (KÜPST 2026), RG 29.12.2025-33122; '
    'Karar 14030: EPDK Kurul Kararı 14030 (yöne bağlı k/l, 1.1.2026), RG 29.12.2025-33122; '
    'Karar 14907: EPDK Kurul Kararı 14907 (KÜPST, 1.11.2026 çıkarım), RG 19.10.2026-33405; '
    'Karar 14911: EPDK Kurul Kararı 14911 (DUY m.110 V = 100 TL/MWh), RG 19.10.2026-33405; '
    'Karar 13869: EPDK Kurul Kararı 13869 (DSG üye dengesizlik oranı %5), RG 18.10.2025-33051; '
    "Karar 15046: EPDK Kurul Kararı 15046 (19.11.2026; DSG üye dengesizlik oranı %4,9, 1.1.2027'den), RG 05.12.2026-33451; "
    "AFL U&E: GÖP ve DGP'de Asgari ve Azami Fiyat Limitlerinin Belirlenmesine İlişkin Usul ve Esaslar, Karar 5629-16, RG 21.06.2015-29393; Karar 6851 RG 06.01.2017-29940; Karar 14459 RG 03.04.2026-33213; Karar 15201 RG 31.12.2026-33477; "
    'Teminat U&E: Teminat Usul ve Esasları, Karar 6282-3, RG 28.05.2016-29725; son değişiklik Karar 14954, RG 21.10.2026-33407; '
    'Toplayıcılık Yön.: Elektrik Piyasasında Toplayıcılık Faaliyeti Yönetmeliği, RG 17.12.2024-32755; değişiklik RG 29.12.2025-33122; '
    'BKK 2016/9154: Bütün Yurtta Yaz Saati Uygulanması Hakkında Karar (2016/9154), RG 08.09.2016-29825 — yıl boyu UTC+3; 697 sayılı Kanun RG 02.01.1926-260'
)


@dataclass
class Katsayilar:
    """Santral bazında KÜPST GEÇERSİZ KILMA (params_json.kupst_n / kupst_tolerans). None → kural tablosu (kurallar.py).
    k/l artık burada değil: sistem yönüne ve tarihe göre kural tablosundan gelir."""
    kupst_n: float | None = None
    kupst_tolerans: float | None = None
    kupst_kgup_yukumlu: bool = True


def _hizala(*seriler: pd.Series) -> pd.DatetimeIndex:
    idx = seriler[0].dropna().index
    for s in seriler[1:]:
        idx = idx.intersection(s.dropna().index)
    return idx


def _yon_serisi(yon, idx: pd.DatetimeIndex) -> pd.Series:
    if yon is None:
        return pd.Series([None] * len(idx), index=idx, dtype=object)
    if isinstance(yon, str):
        return pd.Series([kr.yon_normalize(yon)] * len(idx), index=idx, dtype=object)
    return pd.Series([kr.yon_normalize(v) for v in yon.reindex(idx)], index=idx, dtype=object)


def birim_fiyatlar(ptf: pd.Series, smf: pd.Series, yon, *, smf_n: pd.Series | None = None, smf_p: pd.Series | None = None,
                   segment: str | None = None, karsi_olgu: str | None = None) -> pd.DataFrame:
    """SAF. Saat başına P(−), P(+), dal etiketleri, k/l ve kural sürümü. yon: Series|str|None ('acik'|'fazla'|'dengede')."""
    idx = pd.DatetimeIndex(ptf.index)
    P = ptf.astype(float); S = smf.astype(float).reindex(idx)
    SN = (smf_n.astype(float).reindex(idx) if smf_n is not None else S).fillna(S)
    SP = (smf_p.astype(float).reindex(idx) if smf_p is not None else S).fillna(S)
    prm = kr.parametre_cercevesi(idx, segment, karsi_olgu=karsi_olgu)
    y = _yon_serisi(yon, idx)
    eski = prm["rejim"].eq("2025").values
    # k/l: 2025 sabit 0,03; 2026 yöne göre; yön yoksa NaN
    k = np.where(eski, 0.03, np.nan).astype(float); l = k.copy()
    for yn in kr.YONLER:
        m = (~eski) & (y.values == yn)
        k[m] = prm.loc[m, f"k_{yn}"].values; l[m] = prm.loc[m, f"l_{yn}"].values
    V = prm["V"].values.astype(float); B = prm["B"].values.astype(float); AFL = prm["AFL"].values.astype(float)
    mx = np.maximum(P.values, SN.values); mn = np.minimum(P.values, SP.values)
    # P(−)
    p_neg = np.where(eski, mx * (1 + k), np.maximum(V, mx) * (1 + k))
    afl_dal = (~eski) & np.isfinite(AFL) & (mx >= AFL)
    p_neg = np.where(afl_dal, AFL * 1.05 * (1 + k), p_neg)
    dal_neg = np.where(eski, "2025", np.where(afl_dal, "AFL", np.where(mx < V, "V", "normal")))
    # P(+)
    b_dal = (~eski) & (mn < V)
    p_poz = np.where(eski, mn * (1 - l), np.where(b_dal, -B * (1 + l), mn * (1 - l)))
    dal_poz = np.where(eski, "2025", np.where(b_dal, "B", "normal"))
    yon_eksik = (~eski) & pd.isna(y.values)
    p_neg = np.where(yon_eksik, np.nan, p_neg); p_poz = np.where(yon_eksik, np.nan, p_poz)
    return pd.DataFrame({"ptf": P, "smf": S, "smf_n": SN, "smf_p": SP, "yon": y.values, "k": k, "l": l,
                         "p_neg": p_neg, "p_poz": p_poz, "dal_neg": dal_neg, "dal_poz": dal_poz,
                         "rejim": prm["rejim"].values, "kural_surumu": prm["surum"].values, "V": V, "B": B, "AFL": AFL,
                         "yon_eksik": yon_eksik, "belirsiz_2027": prm["belirsiz_2027"].values}, index=idx)


def saatlik(kgup_mwh: pd.Series, gerceklesen_mwh: pd.Series, ptf: pd.Series, smf: pd.Series, kat: Katsayilar | None = None, *,
            yon=None, segment: str | None = None, ariza_sayisi: int = 0, smf_n: pd.Series | None = None, smf_p: pd.Series | None = None,
            pozisyon_mwh: pd.Series | None = None, budup_mwh: pd.Series | None = None, uecm_mwh: pd.Series | None = None,
            portfoy: bool = False, karsi_olgu: str | None = None, luy_istisna: bool = False) -> pd.DataFrame:
    """Saatlik uzlaştırma kalemleri. Girdiler MWh; index saat dilimli (UTC önerilir) — kural teslim gününe (İstanbul) göre seçilir.
    yon: sistem yönü (Series/str; 'acik'|'fazla'|'dengede' ya da EPİAŞ metni). 2026 saatlerinde yön yoksa EDT NaN ve durum 'yon_eksik'."""
    kat = kat or Katsayilar()
    idx = _hizala(kgup_mwh, gerceklesen_mwh, ptf, smf)
    K, G, P, S = (x.loc[idx].astype(float) for x in (kgup_mwh, gerceklesen_mwh, ptf, smf))
    poz_ser = pozisyon_mwh.reindex(idx).astype(float).fillna(K) if pozisyon_mwh is not None else K
    f = birim_fiyatlar(P, S, yon, smf_n=smf_n, smf_p=smf_p, segment=segment, karsi_olgu=karsi_olgu)
    edm = G - poz_ser
    poz, neg = edm.clip(lower=0), (-edm).clip(lower=0)
    edt_poz = poz * f["p_poz"]            # katılımcı alır (negatifse öder)
    edt_neg = neg * f["p_neg"]            # katılımcı öder
    program_gelir = poz_ser * P
    gerceklesen_gelir = program_gelir + edt_poz - edt_neg
    referans_gelir = G * P
    kayip = referans_gelir - gerceklesen_gelir      # = poz·(PTF − P(+)) + neg·(P(−) − PTF)
    # --- KÜPST ---
    prm = kr.parametre_cercevesi(idx, segment, ariza_sayisi, portfoy, karsi_olgu=karsi_olgu, luy_istisna=luy_istisna)
    m = prm["m"].values.astype(float); n = prm["n"].values.astype(float)
    if kat.kupst_tolerans is not None:
        m = np.full(len(idx), float(kat.kupst_tolerans))
    if kat.kupst_n is not None:
        n = np.full(len(idx), float(kat.kupst_n))
    budup = budup_mwh.reindex(idx).astype(float).fillna(K) if budup_mwh is not None else K
    uecm = uecm_mwh.reindex(idx).astype(float).fillna(0.0) if uecm_mwh is not None else pd.Series(0.0, index=idx)
    net = prm["net_sapma"].values
    udups = np.where(net, np.abs((G.values - uecm.values) - budup.values), np.abs(G.values - budup.values))
    kupsm = np.clip(udups - m * budup.values, 0.0, None)
    kupst = kupsm * np.maximum.reduce([prm["taban"].values.astype(float), P.values, S.values]) * n
    if not kat.kupst_kgup_yukumlu:
        kupst = np.zeros(len(idx)); n = np.zeros(len(idx))
    kupst_yok = np.isnan(n) | np.isnan(m)
    durum = np.where(f["yon_eksik"].values, "yon_eksik", np.where(kupst_yok, "kupst_hesaplanamaz", "ok"))
    kupst_s = pd.Series(kupst, index=idx)
    toplam = kayip + kupst_s
    return pd.DataFrame({"kgup": K, "gerceklesen": G, "pozisyon": poz_ser, "sapma": edm, "ptf": P, "smf": S,
                         "yon": f["yon"], "k": f["k"], "l": f["l"], "p_neg": f["p_neg"], "p_poz": f["p_poz"],
                         "dal": np.where(edm.values < 0, f["dal_neg"].values, np.where(edm.values > 0, f["dal_poz"].values, "")),
                         "edt_neg": edt_neg, "edt_poz": edt_poz, "edt_net": edt_poz - edt_neg,
                         "pozitif_gelir": edt_poz, "negatif_gider": edt_neg,          # eski kolon adları (API/rapor uyumu)
                         "referans_gelir": referans_gelir, "gerceklesen_gelir": gerceklesen_gelir,
                         "dengesizlik_maliyeti": kayip, "kupsm": kupsm, "kupst_m": m, "kupst_n": n, "kupst": kupst_s,
                         "toplam_maliyet": toplam, "kural_surumu": prm["surum"].values, "kural_surumu_tam": prm["surum_tam"].values, "rejim": f["rejim"], "durum": durum,   # YB-1 (15.11.2026): etiket KÜPST çerçevesinden — LÜY istisnası / portföy koşulunu taşır; fiyat çerçevesi (f) bayrağı bilmez
                         "belirsiz_2027": f["belirsiz_2027"], "net_sapma": net, "uecm": uecm.values})   # v2.532: net sapma bayrağı ve UEÇM (MWh)


def _toplama(grup: pd.DataFrame) -> tuple[float, float]:
    """m.110(1) aylık toplama; saat satırının toplama kuralına göre (ay içinde iki kural karışabilir: Ekim 2026)."""
    edta = edtb = 0.0
    for kural_adi, g in grup.groupby("toplama_kurali", sort=False):
        poz, neg = g["edt_poz"].fillna(0.0), g["edt_neg"].fillna(0.0)
        if kural_adi == "edta_ayrik":
            edta += float(poz.clip(lower=0).sum()); edtb += float(neg.sum() - poz.clip(upper=0).sum())
        elif kural_adi == "edta_net":
            edta += float(max(poz.sum(), 0.0)); edtb += float(neg.sum() - min(poz.sum(), 0.0))
        else:   # 2025: tek net EDT_f
            netto = float(poz.sum() - neg.sum()); edta += max(netto, 0.0); edtb += max(-netto, 0.0)
    return edta, edtb


def aylik_karne(saatlik_df: pd.DataFrame, tz: str = PIYASA_TZ) -> pd.DataFrame:
    """Piyasa ayı İstanbul saatiyle: UTC index önce yerel saate çevrilir (1 Temmuz 00:00 IST = 30 Haziran 21:00 UTC).
    EDTA/EDTB (m.110(1)) ayrı; kayıp (dengesizlik_maliyeti) ve KÜPST ayrı; toplam_maliyet = kayıp + KÜPST."""
    df = saatlik_df.copy(); df.index = df.index.tz_convert(tz)
    if "toplama_kurali" not in df:
        yerel_gun = pd.Series(df.index.date, index=df.index)
        df["toplama_kurali"] = [kr.edt_kurali(g).toplama for g in yerel_gun]
    a = df.resample("ME").agg({"gerceklesen": "sum", "sapma": lambda x: x.abs().sum(), "referans_gelir": "sum",
                               "dengesizlik_maliyeti": "sum", "kupst": "sum", "toplam_maliyet": "sum",
                               "edt_neg": "sum", "edt_poz": "sum"})
    top = df.groupby(pd.Grouper(freq="ME")).apply(_toplama) if len(df) else pd.Series(dtype=object)
    a["edta"] = [t[0] for t in top.reindex(a.index)] if len(a) else []
    a["edtb"] = [t[1] for t in top.reindex(a.index)] if len(a) else []
    sayim = df.groupby(pd.Grouper(freq="ME"))["durum"] if "durum" in df else None
    a["hesaplanamayan_saat"] = sayim.apply(lambda s: int((s != "ok").sum())).reindex(a.index).fillna(0).astype(int) if sayim is not None else 0
    a["kural_surumu"] = df.groupby(pd.Grouper(freq="ME"))["kural_surumu"].agg(lambda s: " | ".join(sorted(set(s)))).reindex(a.index) if "kural_surumu" in df else ""
    a["sapma_orani"] = a["sapma"] / a["gerceklesen"].replace(0, np.nan)
    a["maliyet_gelir_orani"] = a["toplam_maliyet"] / a["referans_gelir"].replace(0, np.nan)
    a["tl_per_mwh"] = a["toplam_maliyet"] / a["gerceklesen"].replace(0, np.nan)
    return a


def kiyas(kgup_a: pd.Series, kgup_b: pd.Series, gerceklesen: pd.Series, ptf: pd.Series, smf: pd.Series,
          kat: Katsayilar | None = None, ad_a: str = "referans", ad_b: str = "pvquant", **ek) -> pd.DataFrame:
    """İki program (ör. referans «dün aynı saat» vs PVQuant P50) → aylık kalem toplamı ve FARK ('kurtarilan_tl' sütun adı sözleşmedir;
    anlamı «a programına göre b programının farkı»; vaat değil, varsayımsal kıyastır; panel ve API'de anlamı «referansa göre fark, varsayımsal» — v2.537 DK-019)."""
    A = aylik_karne(saatlik(kgup_a, gerceklesen, ptf, smf, kat, **ek)); B = aylik_karne(saatlik(kgup_b, gerceklesen, ptf, smf, kat, **ek))
    out = pd.DataFrame({f"{ad_a}_tl": A["toplam_maliyet"], f"{ad_b}_tl": B["toplam_maliyet"]})
    out["kurtarilan_tl"] = out[f"{ad_a}_tl"] - out[f"{ad_b}_tl"]
    out["kurtarilan_oran"] = out["kurtarilan_tl"] / out[f"{ad_a}_tl"].replace(0, np.nan)
    return out


def dsg_netlestir(programlar: dict[str, pd.Series], gerceklesenler: dict[str, pd.Series]) -> tuple[pd.Series, pd.Series]:
    """Eski gösterge: saatlik KGÜP ve gerçekleşen toplamları (eşiksiz). Yürürlükteki hesap için dsg_saatlik() kullanılır."""
    K = pd.concat(programlar.values(), axis=1).sum(axis=1); G = pd.concat(gerceklesenler.values(), axis=1).sum(axis=1)
    return K, G


def _esik_dilimleri(idx: pd.DatetimeIndex, esik: pd.Series, sabit_kaynak: str | None = None) -> list[dict]:
    """M2 (P6-20261222-V2) — SAF. Dönemdeki DSG üye eşiği dilimleri: ardışık saatlerde eşik aynı kaldıkça tek dilim. Her dilim
    {bas, bit (İstanbul takvim günü, ikisi de DAHİL), esik (None → eşik yok), kaynak (o dilimin kendi saatinden dayanak), saat}.
    Seçim teslim saatinin İstanbul gününe göredir (UTC gününe göre değil). `sabit_kaynak` ("parametre") verilirse eşik dışarıdan gelmiştir."""
    if idx is None or len(idx) == 0:
        return []
    yerel = idx.tz_convert(kr.IST) if idx.tz is not None else idx.tz_localize("UTC").tz_convert(kr.IST)
    out: list[dict] = []
    for ts, gun, e in zip(idx, yerel.date, esik.values):
        deger = None if pd.isna(e) else float(e)
        if out and out[-1]["esik"] == deger:
            out[-1]["bit"] = gun.isoformat(); out[-1]["saat"] += 1
            continue
        out.append({"bas": gun.isoformat(), "bit": gun.isoformat(), "esik": deger,
                    "kaynak": sabit_kaynak if sabit_kaynak is not None else kr.kural(ts).dsg_dayanak, "saat": 1})
    return out


DAGITIM_ANAHTARLARI = ("sapma", "esit", "uretim")   # 29.10: grubun EDT'sinin üyelere paylaşımı — sözleşmesel parametre
DAGITIM_ETIKET = {"sapma": "sapma payına göre", "esit": "eşit", "uretim": "üretime göre"}


def _dsg_surum_tam(surum_tam: pd.Series, esik: pd.Series) -> list[str]:
    """M4 (P6-20261222-V2): saatlik TAM kural kimliği — sicilin o saatteki `surum_tam`ının (EDT+KÜPST+AFL) DSG parçası hesapta UYGULANAN eşikle yeniden yazılır.
    Eşik sicilden geldiyse sonuç `Kural.surum_tam` ile aynıdır; dışarıdan verildiyse (ör. toplayıcı: eşik yok → `dsg-yok`) kimlik gerçekte uygulanan değeri taşır."""
    onbellek: dict[tuple[str, str], str] = {}
    out = []
    for s, e in zip(surum_tam.astype(str).values, esik.values):
        et = kr.dsg_etiketi(None if pd.isna(e) else float(e))
        a = (s, et)
        if a not in onbellek:
            onbellek[a] = s.rsplit("+", 1)[0] + "+" + et
        out.append(onbellek[a])
    return out


def dsg_saatlik(programlar: dict[str, pd.Series], gerceklesenler: dict[str, pd.Series], ptf: pd.Series, smf: pd.Series, *,
                yon=None, segmentler: dict[str, str | None] | None = None, pozisyonlar: dict[str, pd.Series] | None = None,
                esik_oran: float | None = None, ariza_sayilari: dict[str, int] | None = None,
                luy_istisnalar: dict[str, bool] | None = None,
                dagitim_anahtari: str = "sapma", uecm: dict[str, pd.Series] | None = None,
                katsayilar: dict[str, "Katsayilar | None"] | None = None, uevcb: dict[str, list[dict]] | None = None) -> dict:
    """F-08 (v2.502) — DSG netleşmesi, DUY m.111(3)-(5) + Karar 13869: her üye için PH = max(NAM, NSM) (PK-03; UEÇM yoksa saf satıcı GES: max(A, F));
    üyenin |EDM|'sinin esik × PH kadarı grupta netleşir, aşan kısım üyenin kendi P(−)/P(+)'sıyla bireysel kalır; grubun net EDM'si
    grup fiyatıyla (aynı saatlik birim fiyat). Eşik tarihe göre kural tablosundan (%10 → %5 → 1.1.2027'den %4,9, Karar 15046 — grupta sayılan payın oran × PH alınması yorumdur; 2027'de belirsiz olan dengesizlik FORMÜLÜDÜR, oran değil) ya da esik_oran.
    M2 (22.12.2026): `esik_kaynak` eşik alanıyla AYNI saate (son saat) aittir; dönem birden çok eşik içeriyorsa `esik_dilimleri` her dilimi (İstanbul günü aralığı, oran, kaynak) ayrı verir.
    KÜPST üye UEVÇB'si bazında (segment/tarih/arıza) hesaplanır ve TOPLANIR, netleşmez (DUY m.110(3)-(4); m.110(6) yalnız toplayıcı portföyü). Eşiği aşan bireysel EDT DST faturasına girer,
    üyeye aktarımı sözleşmeseldir. Dengesizlik taşımayan
    segmentteki üye (dağıtım lisanssız, öz tüketim) portföye GİRMEZ, 'disi' listesinde döner. Toplayıcı DSG'de yer alamaz (DUY m.20(4)); iletime bağlı lisanssız v2.539'dan portföy dışı (EDT GTŞ/toplayıcı portföyünde, DSG üyeliği doğrulanmadı.
    Üyelere dağıtım (29.10): grubun EDT'si üyelere `dagitim_anahtari` ile paylaştırılır — "sapma" (saatlik |grup payı| oranı; varsayılan),
    "esit" (1/n), "uretim" (saatlik gerçekleşen üretim oranı). Anahtar SÖZLEŞMESELDİR (DSG sözleşmesi belirler), mevzuat sabitlemez.
    Üye: edt_dsg = edt_bireysel + pay × edt_grup; netlesme_farki = edt_dsg − edt_tek; Σ üye + dağıtılamayan = grup.

    Faz 3 tur 2 (04.12.2026):
    * PK-02 — anahtar paydası 0 olan saatte EŞİT PAYA DÜŞÜŞ YOK: pay NaN; grup tutarı 0 ise dağıtılan 0 («pay yok»), değilse o saatin grup tutarı
      `dagitilamayan` sütununa yazılır («hesaplanamadı»); üyenin `edt_dsg`si o saatte yalnız bireysel kalanı (eşik aşımı) taşır, dağıtılan 0 sayılır
      (Σ üye edt_dsg + dağıtılamayan = grup edt_dsg); `pay` NaN ve `dagitim_durumu` = hesaplanamadi ile işaretlenir. Eşik aşımı her durumda üyede.
    * PK-03 / B10 — `uecm[ad]` (MWh, iç tüketim/çekiş) verilen üyede EDM = (A − UEÇM) − F ve PH = max(NAM, NSM) = max(A, UEÇM + F)
      (TAM/TSM verisi yok: NAM ≈ UEVM, NSM ≈ UEÇM + F; yaklaşım `ph_kaynak` ile yazılır); KÜPST çağrısına `uecm_mwh` geçer (Karar 14907 net sapma, 1.11.2026'dan).
      UEÇM verilmeyen üyeler `uyarilar` içinde listelenir («iç tüketim verisi yok; PH = max(A, F) varsayıldı»).
    * B9 / KB-03 — `uevcb[ad]` = aynı katılımcının (birleşik üyenin) UEVÇB bileşenleri: [{ad, program, gerceklesen, segment, ariza_sayisi, luy_istisna, uecm, kat}];
      KÜPST her bileşen için ayrı `saatlik()` ile hesaplanır ve TOPLANIR (birleşik seriden değil). Dengesizlik oranı/EDM katılımcı bazında kalır.
      Üyenin `kupst_uevcb` {bileşen ad: Series} döner; PK-01/ÖR-2b için `bilesen_edm` {ad: Series}.
    * `katsayilar[ad]` — üye başına `Katsayilar` (santral ayarı kupst_n / kupst_tolerans geçersiz kılması) KÜPST çağrısına geçer.
    Dönüş: {"saatlik": DataFrame (edt_tek, edt_dsg, edt_grup, edt_bireysel, netlesme_farki, kayip_tek, kayip_dsg, kupst_uye, esik, kural_surumu, kural_surumu_tam, durum, dagitilamayan, dagitim_durumu),
            "uyeler": {ad: DataFrame (…, uretim, pay, edt_dsg, netlesme_farki)}, "disi": [ad…], "esik_kaynak": str, "dagitim_anahtari": str, "uyarilar": [..], "ph_kaynak": {ad: str},
            "kupst_uevcb": {ad: {bileşen: Series}}, "bilesen_edm": {ad: {bileşen: Series}}}."""
    if dagitim_anahtari not in DAGITIM_ANAHTARLARI:
        raise ValueError(f"dagitim_anahtari {'|'.join(DAGITIM_ANAHTARLARI)}")
    segmentler = segmentler or {}; uecm = uecm or {}; katsayilar = katsayilar or {}; uevcb = uevcb or {}
    disi = [ad for ad in programlar if segmentler.get(ad) in ("lisanssiz_dagitim", "oz_tuketim_saatlik", "lisanssiz_iletim")]   # v2.539 (DK-653/785): iletime bağlı lisanssız da portföy dışı
    uyeler = [ad for ad in programlar if ad not in disi]
    idx = None
    for ad in uyeler:
        i = _hizala(programlar[ad], gerceklesenler[ad], ptf, smf)
        idx = i if idx is None else idx.intersection(i)
    if idx is None or len(idx) == 0:
        return {"saatlik": pd.DataFrame(), "uyeler": {}, "disi": disi, "esik_kaynak": "", "esik_dilimleri": [], "uyarilar": [], "ph_kaynak": {}, "kupst_uevcb": {}, "bilesen_edm": {}}
    P = ptf.loc[idx].astype(float); S = smf.loc[idx].astype(float)
    f = birim_fiyatlar(P, S, yon)
    prm = kr.parametre_cercevesi(idx)
    esik = pd.Series(esik_oran, index=idx, dtype=float) if esik_oran is not None else prm["dsg_esik"].astype(float)
    # M2 (P6-20261222-V2): kaynak, `esik` alanını okuyanların kullandığı saatle (SON saat) aynı saatten — eskiden ilk saatten alınıyordu:
    # yıl sınırını geçen dönemde %4,9 yanında 2026 kararı yazıyordu. Tek dilimli dönemde iki saat aynı kaydı verir (çıktı değişmez).
    esik_kaynak = "parametre" if esik_oran is not None else kr.kural(idx[-1]).dsg_dayanak
    esik_dilimleri = _esik_dilimleri(idx, esik, None if esik_oran is None else "parametre")
    grup_edm = pd.Series(0.0, index=idx); birey_edt = pd.Series(0.0, index=idx); tek_edt = pd.Series(0.0, index=idx)
    kayip_tek = pd.Series(0.0, index=idx); kayip_birey = pd.Series(0.0, index=idx); kupst_top = pd.Series(0.0, index=idx)
    kupst_eksik = pd.Series(False, index=idx); detay = {}; ph_kaynak = {}; uecm_yok = []; kupst_uevcb = {}; bilesen_edm = {}

    def _kupst(prog, A_, seg, ariza, luy, U_, kat_):
        return saatlik(prog, A_, P, S, kat_, yon=yon, segment=seg, ariza_sayisi=int(ariza or 0), luy_istisna=bool(luy),
                       uecm_mwh=(U_ if U_ is not None else None), budup_mwh=prog)["kupst"].reindex(idx)

    for ad in uyeler:
        F = (pozisyonlar or {}).get(ad, programlar[ad]).reindex(idx).astype(float).fillna(programlar[ad].reindex(idx).astype(float))
        A = gerceklesenler[ad].loc[idx].astype(float)
        U = uecm.get(ad)
        if U is not None:
            U = U.reindex(idx).astype(float).fillna(0.0)
            edm = (A - U) - F                                                   # DUY m.111(3): (UEVM − UEÇM) − (TSM − TAM); TAM = 0 varsayımı
            ph = pd.concat([A, U + F], axis=1).max(axis=1)                      # PK-03: max(NAM, NSM), NAM ≈ UEVM, NSM ≈ UEÇM + F (TAM/TSM yok)
            ph_kaynak[ad] = "max(NAM, NSM); NAM ≈ UEVM, NSM ≈ UEÇM + F (TAM/TSM verisi yok, yaklaşım)"
        else:
            edm = A - F
            ph = pd.concat([A, F], axis=1).max(axis=1)
            ph_kaynak[ad] = "max(A, F) (iç tüketim verisi yok)"; uecm_yok.append(ad)
        grup = edm.clip(lower=-esik * ph, upper=esik * ph).where(esik.notna(), edm); birey = edm - grup   # eşik yok (1.1.2025 öncesi) → tamamı grupta netleşir
        # tek başına (netleşme olmasaydı) ve bireysel kalan kısım — aynı saatlik birim fiyatlarla
        tek = edm.clip(lower=0) * f["p_poz"] - (-edm).clip(lower=0) * f["p_neg"]
        br = birey.clip(lower=0) * f["p_poz"] - (-birey).clip(lower=0) * f["p_neg"]
        k_tek = edm.clip(lower=0) * (P - f["p_poz"]) + (-edm).clip(lower=0) * (f["p_neg"] - P)
        k_br = birey.clip(lower=0) * (P - f["p_poz"]) + (-birey).clip(lower=0) * (f["p_neg"] - P)
        # KÜPST: UEVÇB bazında (B9/KB-03) — bileşen listesi varsa her bileşen ayrı, yoksa üyenin kendi serisi; UEÇM ve katsayı geçersiz kılma taşınır (B10)
        bilesenler = uevcb.get(ad)
        if bilesenler:
            parcalar = {}; edmler = {}
            for b in bilesenler:
                bp = b["program"].reindex(idx).astype(float); ba = b["gerceklesen"].reindex(idx).astype(float)
                bu = b.get("uecm"); bu = bu.reindex(idx).astype(float).fillna(0.0) if bu is not None else None
                parcalar[b["ad"]] = _kupst(bp, ba, b.get("segment", segmentler.get(ad)), b.get("ariza_sayisi", 0), b.get("luy_istisna", False), bu, b.get("kat"))
                edmler[b["ad"]] = (ba - (bu if bu is not None else 0.0)) - bp
            kupst_uye = pd.concat(parcalar.values(), axis=1).sum(axis=1, min_count=len(parcalar))   # bir bileşen NaN → saat NaN (hesaplanamaz)
            kupst_uevcb[ad] = parcalar; bilesen_edm[ad] = edmler
        else:
            kupst_uye = _kupst(programlar[ad].loc[idx], A, segmentler.get(ad), (ariza_sayilari or {}).get(ad, 0), (luy_istisnalar or {}).get(ad, False), U, katsayilar.get(ad))
        detay[ad] = pd.DataFrame({"edm": edm, "ph": ph, "grup_payi": grup, "bireysel": birey, "edt_tek": tek, "edt_bireysel": br, "kupst": kupst_uye, "uretim": A})
        grup_edm += grup; birey_edt += br; tek_edt += tek; kayip_tek += k_tek; kayip_birey += k_br
        kupst_top += kupst_uye.fillna(0.0); kupst_eksik |= kupst_uye.isna()
    grup_edt = grup_edm.clip(lower=0) * f["p_poz"] - (-grup_edm).clip(lower=0) * f["p_neg"]
    # üyelere dağıtım: anahtar sütunu (|grup payı| / üretim / 1) saatlik normalize; PK-02: toplam 0 → pay NaN (eşit paya düşüş yok)
    agirlik = {ad: (detay[ad]["grup_payi"].abs() if dagitim_anahtari == "sapma" else detay[ad]["uretim"].clip(lower=0) if dagitim_anahtari == "uretim"
                    else pd.Series(1.0, index=idx)) for ad in uyeler}
    toplam_agirlik = sum(agirlik.values())
    payda_var = toplam_agirlik > 0
    dagitilamayan = grup_edt.where(~payda_var & (grup_edt != 0), 0.0)
    dagitim_durumu = np.where(payda_var, "ok", np.where(grup_edt == 0, "pay_yok", "hesaplanamadi"))
    for ad in uyeler:
        pay = (agirlik[ad] / toplam_agirlik.where(payda_var)).astype(float)                    # payda 0 → NaN
        dagitilan = (pay * grup_edt).where(payda_var, pd.Series(np.where(grup_edt == 0, 0.0, np.nan), index=idx))
        detay[ad]["pay"] = pay
        detay[ad]["dagitilan"] = dagitilan                                                        # NaN = o saatte dağıtılamadı (PK-02)
        detay[ad]["edt_dsg"] = detay[ad]["edt_bireysel"] + dagitilan.fillna(0.0)                  # eşik aşımı üyede; dağıtılamayan grup tutarı ayrı satırda
        detay[ad]["netlesme_farki"] = detay[ad]["edt_dsg"] - detay[ad]["edt_tek"]
    kayip_grup = grup_edm.clip(lower=0) * (P - f["p_poz"]) + (-grup_edm).clip(lower=0) * (f["p_neg"] - P)
    out = pd.DataFrame({"ptf": P, "smf": S, "yon": f["yon"], "p_neg": f["p_neg"], "p_poz": f["p_poz"], "esik": esik,
                        "grup_edm": grup_edm, "edt_grup": grup_edt, "edt_bireysel": birey_edt, "edt_dsg": grup_edt + birey_edt,
                        "edt_tek": tek_edt, "netlesme_farki": (grup_edt + birey_edt) - tek_edt,
                        "kayip_tek": kayip_tek, "kayip_dsg": kayip_grup + kayip_birey,
                        "kupst_uye": kupst_top.where(~kupst_eksik, np.nan), "kural_surumu": f["kural_surumu"],
                        "kural_surumu_tam": _dsg_surum_tam(prm["surum_tam"], esik),   # M4: DSG parçası UYGULANAN eşikten (dışarıdan verilen dâhil; eşik yok → dsg-yok)
                        "durum": np.where(f["yon_eksik"].values, "yon_eksik", np.where(kupst_eksik.values, "kupst_hesaplanamaz", "ok")),
                        "dagitilamayan": dagitilamayan, "dagitim_durumu": dagitim_durumu,
                        "belirsiz_2027": f["belirsiz_2027"]})   # K-1 (M4b): dengesizlik formülü teyitsiz saat (birim fiyat çerçevesinden; tutarlar aynı)
    uyarilar = []
    if uecm_yok:
        uyarilar.append("İç tüketim (UEÇM) verisi yok; PH = max(A, F) varsayıldı: " + ", ".join(uecm_yok))
    if (dagitim_durumu == "hesaplanamadi").any():
        uyarilar.append(f"{int((dagitim_durumu == 'hesaplanamadi').sum())} saatte dağıtım anahtarının paydası 0; grup tutarı üyelere dağıtılamadı (PK-02), ayrı satırda")
    return {"saatlik": out, "uyeler": detay, "disi": disi, "esik_kaynak": esik_kaynak, "esik_dilimleri": esik_dilimleri, "dagitim_anahtari": dagitim_anahtari, "uyarilar": uyarilar,
            "ph_kaynak": ph_kaynak, "kupst_uevcb": kupst_uevcb, "bilesen_edm": bilesen_edm}


# ---------------------------------------------------------------- toplayıcı/GTŞ portföyü: KÜPST UEVÇB bazında (04 #14, v2.511) -------
PORTFOY_ANAHTARLARI = ("sapma", "uretim", "kurulu", "esit")
PORTFOY_ANAHTAR_ETIKET = {"sapma": "sapma payına göre", "uretim": "üretim payına göre", "kurulu": "kurulu güç payına göre", "esit": "eşit"}
PORTFOY_ETIKET = "Santrallere dağılım mevzuatta tanımsız; sözleşmeye bağlıdır (Toplayıcılık Yön. Md.4(1)(j)); seçilen anahtar bir hak doğurmaz"
UEVCB_TANIMSIZ = "UEVÇB kodu girilmedi (tek birim varsayıldı)"


def portfoy_kupst_saatlik(programlar: dict[str, pd.Series], gerceklesenler: dict[str, pd.Series], ptf: pd.Series, smf: pd.Series, *,
                          uevcb: dict[str, str] | None = None, kurulu_guc: dict[str, float] | None = None,
                          dagitim_anahtari: str = "sapma") -> dict:
    """Dağıtıma bağlı lisanssız santraller: KÜPST santralde değil GTŞ/toplayıcı UEVÇB'sinde (GTŞ: DUY m.69(11) + m.110(3); toplayıcı: m.110(6)(b)(3); RG 19.10.2026-33405);
    üreticiye yansıtma m.132/Ç(18) ile olasıdır.
    UEVÇB başına program ve gerçekleşen TOPLANIR; sapma BRÜT (Karar 14907 Md.1(3): sadece üretim miktarı); KÜPSM = max(|ΣG − ΣK| − m·ΣK, 0),
    KÜPST = KÜPSM·max(750, PTF, SMF)·n; m/n kural tablosundan (`kupst_kurali(…, portfoy=True)`: 14907 0,25 / 0,01 1.11.2026'dan; öncesi
    belirsiz → NaN, durum 'kupst_hesaplanamaz'). Üyelere dağılım `dagitim_anahtari` (sapma: |G_i − K_i| payı; uretim: G_i payı; kurulu:
    kurulu güç payı; esit) — mevzuatta anahtar YOK (31.10.2026 araştırması bulgular/14.md §14.4), sözleşmeseldir; Σ üye = UEVÇB.
    uevcb: santral → UEVÇB kodu (boş/None → UEVCB_TANIMSIZ grubu). Dönüş: {"uevcbler": {kod: {"saatlik": df, "uyeler": {ad: df},
    "kural_dayanak": str}}, "dagitim_anahtari", "etiket"}."""
    if dagitim_anahtari not in PORTFOY_ANAHTARLARI:
        raise ValueError(f"dagitim_anahtari {'|'.join(PORTFOY_ANAHTARLARI)}")
    uevcb = uevcb or {}; kurulu_guc = kurulu_guc or {}
    gruplar: dict[str, list[str]] = {}
    for ad in programlar:
        kod = (uevcb.get(ad) or "").strip() or UEVCB_TANIMSIZ
        gruplar.setdefault(kod, []).append(ad)
    out: dict[str, dict] = {}
    for kod, uyeler in gruplar.items():
        idx = None
        for ad in uyeler:
            i = _hizala(programlar[ad], gerceklesenler[ad], ptf, smf)
            idx = i if idx is None else idx.intersection(i)
        if idx is None or len(idx) == 0:
            out[kod] = {"saatlik": pd.DataFrame(), "uyeler": {}, "kural_dayanak": ""}
            continue
        P = ptf.loc[idx].astype(float); S = smf.loc[idx].astype(float)
        K = {ad: programlar[ad].loc[idx].astype(float) for ad in uyeler}
        G = {ad: gerceklesenler[ad].loc[idx].astype(float) for ad in uyeler}
        K_top = sum(K.values()); G_top = sum(G.values())
        prm = kr.parametre_cercevesi(idx, "lisanssiz_dagitim", 0, True)
        m = prm["m"].astype(float); n = prm["n"].astype(float); taban = prm["taban"].astype(float)
        udups = (G_top - K_top).abs()
        kupsm = (udups - m * K_top).clip(lower=0.0)
        kupst = kupsm * np.maximum.reduce([taban.values, P.values, S.values]) * n
        kupst = pd.Series(np.asarray(kupst, dtype=float), index=idx)
        hesaplanamaz = n.isna() | m.isna()
        kupst = kupst.where(~hesaplanamaz, np.nan)
        agirlik = {ad: ((G[ad] - K[ad]).abs() if dagitim_anahtari == "sapma" else G[ad].clip(lower=0) if dagitim_anahtari == "uretim"
                        else pd.Series(float(kurulu_guc.get(ad, 0.0) or 0.0), index=idx) if dagitim_anahtari == "kurulu"
                        else pd.Series(1.0, index=idx)) for ad in uyeler}
        toplam_agirlik = sum(agirlik.values()); n_uye = len(uyeler)
        detay = {}
        for ad in uyeler:
            pay = (agirlik[ad] / toplam_agirlik).where(toplam_agirlik > 0, 1.0 / n_uye)
            detay[ad] = pd.DataFrame({"kgup": K[ad], "gerceklesen": G[ad], "sapma": G[ad] - K[ad], "pay": pay, "kupst": pay * kupst})
        g = kr.kural(idx[0], "lisanssiz_dagitim", portfoy=True)
        out[kod] = {"saatlik": pd.DataFrame({"kgup": K_top, "gerceklesen": G_top, "udups": udups, "kupsm": kupsm, "kupst": kupst,
                                             "m": m, "n": n, "taban": taban, "ptf": P, "smf": S, "kural_surumu": prm["surum"],
                                             "durum": np.where(hesaplanamaz.values, "kupst_hesaplanamaz", "ok")}),
                    "uyeler": detay, "kural_dayanak": g.kupst.dayanak,
                    "kural": {"m": g.kupst.m, "n": g.kupst.n, "surum": g.kupst.surum, "taban": g.kupst.taban, "yururluk": _kupst_yururluk(g.kupst.surum)}}   # v2.600 (F4-F)
    return {"uevcbler": out, "dagitim_anahtari": dagitim_anahtari, "etiket": PORTFOY_ETIKET + " — " + PORTFOY_ANAHTAR_ETIKET[dagitim_anahtari]}


def teminat(saatlik_df: pd.DataFrame, risk_katsayisi: float = 1.0, ay: int = 3) -> float:
    """Son `ay` ayın en yüksek aylık EDT(−) × risk katsayısı — SADELEŞTİRİLMİŞ GÖSTERGE (Teminat Hesaplama Yöntemi m.7 ile birebir değil; servis katmanı
    teminat_gostergesi SMF'yi düz aylık ortalamayla alır, Yöntem ağırlıklı ortalama ister — 03.11.2026 doğrulama DK-537).
    risk_katsayisi varsayılanı 1,0 KAYNAKSIZDIR (DK-528): birincil metindeki tek değer Teminat Usul ve Esasları Geçici m.1 başlangıç değeri 1,5; güncel
    değer bulunamadı. Servis katmanı varsayılan kullanmaz (katsayı girilmezse tutar None)."""
    a = saatlik_df["edt_neg"].resample("ME").sum().tail(ay)
    return float(a.max() * risk_katsayisi) if len(a) else 0.0


def senaryo_spread(ptf: pd.Series, spread_oran: float = 0.2, yon_olasilik: float = 0.5, seed: int = 0) -> pd.Series:
    """SMF senaryosu: PTF·(1 ± spread) — sistem yönü rastgele (enerji açığı ↑, fazlası ↓). Gerçek SMF yoksa."""
    rng = np.random.default_rng(seed)
    yon = np.where(rng.uniform(size=len(ptf)) < yon_olasilik, 1.0, -1.0)
    return (ptf * (1 + yon * spread_oran)).clip(lower=0)


def optimal_teklif_kantili(ptf: float, smf_beklenen_acik: float, smf_beklenen_fazla: float, kat: Katsayilar | None = None,
                           tarih: date | None = None) -> float:
    """Gazeteci-çocuk (newsvendor) kuralı: KGÜP için en iyi kantil τ* = c_fazla / (c_eksik + c_fazla).
    c_eksik = eksik üretimin birim maliyeti (açık yönde P(−) − PTF), c_fazla = fazla üretimin birim maliyeti (fazla yönde PTF − P(+));
    birim fiyatlar o günün kuralıyla (kurallar.py; tarih verilmezse bugün)."""
    t = tarih or pd.Timestamp.now(tz=kr.IST).date()
    r = kr.edt_kurali(t)
    if r.rejim == "2025":
        c_eksik = max(ptf, smf_beklenen_acik) * 1.03 - ptf
        c_fazla = ptf - min(ptf, smf_beklenen_fazla) * 0.97
    else:
        mx = max(r.V or 0.0, ptf, smf_beklenen_acik)
        p_neg = (r.AFL * 1.05 if r.AFL and max(ptf, smf_beklenen_acik) >= r.AFL else mx) * (1 + r.k["acik"])
        mn = min(ptf, smf_beklenen_fazla)
        p_poz = (-(r.B or 0.0) * (1 + r.l["fazla"])) if mn < (r.V or 0.0) else mn * (1 - r.l["fazla"])
        c_eksik = p_neg - ptf; c_fazla = ptf - p_poz
    if c_eksik + c_fazla <= 0:
        return 0.5
    return float(np.clip(c_fazla / (c_eksik + c_fazla), 0.05, 0.95))


def _kupst_yururluk(surum: str) -> str | None:
    """v2.600 (F4-F): KÜPST kural sürümünün yürürlük başlangıcı (ISO) — kural sicilinden; ekran «… 'dan» ekini buradan basar."""
    from pvquant.ext.turkiye import kural_sicili as _ks
    for k in _ks.kayitlar("kupst"):
        if k.surum == surum:
            return None if k.yururluk_bas <= _ks.BASLANGIC else k.yururluk_bas.isoformat()   # kapsam başı sentineli tarih değildir
    return None
