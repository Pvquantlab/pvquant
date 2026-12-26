"""T5 — ORTAK VERİ SEÇİMİ (tek yer; SAF). A (model kıyası), B (maliyet), H (bant) ve I (yönetim ekranı) aynı seçimi buradan alır.

Sorun (RC8 gözlemi): `golge_service.golge_degerlendir_df` aynı hedef saat için birden çok koşu satırı geldiğinde `aggfunc="first"` /
`drop_duplicates` ile SATIR SIRASINA göre birini tutar; aynı veri başa ya da sona eklenince WMAPE %10,0 ↔ %15,71 olur. O işlev başka
bir amaca (haftalık gölge özeti) hizmet eder ve DEĞİŞTİRİLMEZ; burada seçim değerlendirmeden ÖNCE ve belirleyici yapılır.

Kimlik: gerçekleşen mod (`forecast_runs.mode`; C talebi B'ye düştüyse B'dir) × NWP yayını (`nwp_kosu_zamani` = döngü) × hedef UTC saati ×
santral × ufuk kovası. «Yayın» bir KANALDIR (müşteri koşusu), model değildir; gölge A/B/C gerçekleşen modeldir. Kanallar karışmaz:
golge · yayin · gun_ici · elle · geriye_donuk (backtest/simülasyon/sentetik — hiçbir ana seçime girmez).

Üç kural, birbirine karışmaz ve çıktıda adıyla raporlanır:
  ana_karne  — karne kovaları (0-24 / 24-72 / 72-168 / 168+, sağ kapalı; karne_kurali ile aynı); saat×kova başına EN ERKEN döngü.
  golge_kova — gölge kıyas kovaları (00-24 / 24-48, sol kapalı; golge_service ile aynı); saat×kova başına EN ERKEN döngü.
  program    — teslim günü (İstanbul) için D-1 KGÜP kesiminden (pvquant.zaman.program_kesimi) önceki SON döngü.
Döngü seçimi mod varlığına ve gerçekleşen ölçüme BAKMAZ (aynı bilgi kesimi; gelecek ölçümü seçime giremez): bir saatte seçilen döngüde
bir mod yoksa o mod o saatte YOKTUR — daha geç döngünün tahminiyle doldurulmaz.

Aynı (saat, kova, döngü, mod) için birden çok satır: sıra anahtarı (düşüşsüz önce, run_at, run_id) ile tek satır; değerler farklıysa
`celiskili` işaretlenir ve kıyasa girmez. NWP yayını bilinmeyen satırlar ana seçime girmez; `nwp_kanitsiz` olarak ayrı döner."""
from __future__ import annotations

import numpy as np
import pandas as pd

from pvquant.services import karne_kurali as kk
from pvquant.services.degerlendirme.ortak import utc_damga
from pvquant.zaman import PIYASA_TZ, program_kesimi

KURALLAR = ("ana_karne", "golge_kova", "program")
KURAL_ACIKLAMA = {
    "ana_karne": "karne kovası başına hedef saat için en erken uygun döngü (NWP yayını); gün içi/elle/geriye dönük koşular dışarıda",
    "golge_kova": "gölge kıyas kovası (00-24 / 24-48 saat) başına hedef saat için en erken uygun döngü",
    "program": "teslim günü için bir gün önceki KGÜP kesiminden önce yayımlanmış son döngü",
}
MODLAR = ("A", "B", "C")
KANALLAR = ("golge", "yayin", "gun_ici", "elle", "geriye_donuk")
GOLGE_KOVALAR = ((0.0, 24.0, "00-24"), (24.0, 48.0, "24-48"))   # golge_service.GOLGE_KOVALAR ile aynı (bekçi testte eşitlik)
KOVA_PROGRAM = kk.KOVA_PROGRAM
TOLERANS_KW = 1e-9
ZORUNLU = ("ts_utc", "run_at", "mode", "p50_kw")
SECIM_KOLONLARI = ["ts_utc", "kova", "dongu", "mode", "run_id", "run_at", "ufuk_saat", "p50_kw", "p10_kw", "p90_kw", "gercek_kw",
                   "tekrar", "celiskili", "dusus", "gercek_celiskili"]


def kanal_etiketle(df: pd.DataFrame) -> pd.Series:
    """Satır kanalı — karne_kurali sözlüğüyle AYNI küme (tek sözlük): geriye dönük damga her şeyin önünde gelir."""
    e = df["etiket"].fillna(kk.ETIKET_YAYIN).replace("", kk.ETIKET_YAYIN).astype(str)
    geri = e.isin(kk.GERIYE_BAKISLI_ETIKET) | df["model"].fillna("").isin(kk.GERIYE_BAKISLI_MODEL) | df["meteo_source"].fillna("").isin(kk.GERIYE_BAKISLI_METEO)
    kanal = pd.Series("yayin", index=df.index, dtype=object)
    kanal[e.eq(kk.ETIKET_GOLGE)] = "golge"
    kanal[e.eq(kk.ETIKET_GUN_ICI)] = "gun_ici"
    kanal[e.eq(kk.ETIKET_ELLE)] = "elle"
    kanal[geri] = "geriye_donuk"
    return kanal


def hazirla(df: pd.DataFrame, tenant_id=None, plant_id=None) -> tuple[pd.DataFrame, dict]:
    """Ham eşleşmiş satırları sözleşmeye getirir ve KAPSAMI zorlar: başka kuruluş/santral satırı asla karışmaz (sayılır, atılır).
    Kapsam verilmemişse girdide tek (kuruluş, santral) bulunmalıdır; aksi ValueError (sessiz birleştirme yok)."""
    eksik = [k for k in ZORUNLU if df is None or k not in df.columns]
    if eksik:
        raise ValueError("seçim girdisinde eksik sütun: " + ", ".join(eksik))
    d = df.copy().reset_index(drop=True)   # girdi indeksi (yinelenen etiketler dâhil) seçimi etkilemez
    for ad, varsayilan in (("tenant_id", None), ("plant_id", None), ("etiket", kk.ETIKET_YAYIN), ("model", ""), ("meteo_source", ""),
                           ("nwp_kosu_zamani", pd.NaT), ("geri_dusus", None), ("mod_istenen", None), ("p10_kw", np.nan), ("p90_kw", np.nan),
                           ("gercek_kw", np.nan)):
        if ad not in d.columns:
            d[ad] = varsayilan
    if "run_id" not in d.columns:
        d["run_id"] = d["run_at"].astype(str) + "|" + d["mode"].astype(str)
    d["ts_utc"], d["run_at"] = utc_damga(d["ts_utc"]), utc_damga(d["run_at"])
    d["dongu"] = pd.to_datetime(d["nwp_kosu_zamani"], utc=True, errors="coerce")
    d["mode"] = d["mode"].astype(str).str.strip().str.upper()
    d["run_id"] = d["run_id"].astype(str)
    for ad in ("p50_kw", "p10_kw", "p90_kw", "gercek_kw"):
        d[ad] = pd.to_numeric(d[ad], errors="coerce").astype(float)
    rapor = {"girdi_satir": len(d), "dislanan": {}}
    t, p = d["tenant_id"].astype(str), d["plant_id"].astype(str)
    if tenant_id is None and plant_id is None:
        if len(set(zip(t, p))) > 1:
            raise ValueError("seçim tek kapsamda yapılır: girdide birden çok kuruluş/santral var (tenant_id ve plant_id verin)")
    else:
        yabanci_k = (t != str(tenant_id)) if tenant_id is not None else pd.Series(False, index=d.index)
        yabanci_s = ((p != str(plant_id)) if plant_id is not None else pd.Series(False, index=d.index)) & ~yabanci_k
        rapor["dislanan"]["baska_kurulus"] = int(yabanci_k.sum())
        rapor["dislanan"]["baska_santral"] = int(yabanci_s.sum())
        d = d[~(yabanci_k | yabanci_s)]
    d["ufuk_saat"] = (d["ts_utc"] - d["run_at"]).dt.total_seconds() / 3600.0
    d["_kanal"] = kanal_etiketle(d) if len(d) else pd.Series(dtype=object)
    dusus = d["geri_dusus"].notna() & d["geri_dusus"].astype(str).str.strip().ne("") & d["geri_dusus"].astype(str).ne("None")
    istek_c = d["mod_istenen"].astype(str).str.upper().eq("C") & d["mode"].ne("C")
    d["dusus"] = (dusus | istek_c).values
    rapor["kanal_satir"] = {k: int((d["_kanal"] == k).sum()) for k in KANALLAR}
    rapor["c_talebi_b_dususu_satir"] = int((d["dusus"] & d["mode"].eq("B")).sum())
    return d, rapor


def _kovala(k: pd.DataFrame, kural: str, rapor: dict) -> pd.DataFrame:
    if kural == "ana_karne":
        k = k.assign(kova=kk.kova_etiketle(k["ufuk_saat"]))
        rapor["dislanan"]["kova_disi"] = int(k["kova"].isna().sum())
        return k.dropna(subset=["kova"])
    if kural == "golge_kova":
        kova = pd.Series(None, index=k.index, dtype=object)
        for alt, ust, ad in GOLGE_KOVALAR:
            kova[(k["ufuk_saat"] >= alt) & (k["ufuk_saat"] < ust)] = ad
        k = k.assign(kova=kova)
        rapor["dislanan"]["kova_disi"] = int(k["kova"].isna().sum())
        return k.dropna(subset=["kova"])
    gun = k["ts_utc"].dt.tz_convert(PIYASA_TZ).dt.date
    kesim = gun.map({g: program_kesimi(g).tz_convert("UTC") for g in sorted(set(gun))})
    gec = k["run_at"] > pd.to_datetime(kesim, utc=True)
    rapor["dislanan"]["kesimden_sonra"] = int(gec.sum())
    return k[~gec].assign(kova=KOVA_PROGRAM, _gun=gun[~gec])


def kosu_sec(df: pd.DataFrame, kural: str = "ana_karne", *, kanal: str = "golge", tenant_id=None, plant_id=None,
             modlar: tuple = MODLAR) -> tuple[pd.DataFrame, dict]:
    """Belirleyici koşu seçimi. Döner (secim, rapor): `secim` (saat, kova, mod) başına TEK satır (SECIM_KOLONLARI), girdinin satır
    sırasından bağımsız; `rapor` kuralı, kanalı, dışlanan satırları sebepleriyle, tekrar/çelişki ve NWP'si kanıtsız satırları taşır."""
    if kural not in KURALLAR:
        raise ValueError("kural " + "|".join(KURALLAR))
    if kanal not in KANALLAR:
        raise ValueError("kanal " + "|".join(KANALLAR))
    d, rapor = hazirla(df, tenant_id, plant_id)
    rapor.update(kural=kural, kural_aciklamasi=KURAL_ACIKLAMA[kural], kanal=kanal, modlar=list(modlar),
                 dongu_tanimi="NWP yayın zamanı (forecast_runs.nwp_kosu_zamani); aynı döngünün modları aynı bilgi kesimini paylaşır")
    rapor["dislanan"]["baska_kanal"] = int((d["_kanal"] != kanal).sum())
    k = d[d["_kanal"] == kanal]
    rapor["dislanan"]["mod_disi"] = int((~k["mode"].isin(modlar)).sum())
    k = k[k["mode"].isin(modlar)]
    rapor["dislanan"]["hedef_yayindan_once"] = int((k["ufuk_saat"] < 0).sum())
    k = k[k["ufuk_saat"] >= 0]
    kanitsiz = k[k["dongu"].isna()]
    rapor["nwp_kanitsiz"] = {"satir": len(kanitsiz), "saat": int(kanitsiz["ts_utc"].nunique()), "modlar": sorted(kanitsiz["mode"].unique().tolist()),
                             "not": "NWP yayını kanıtlanamayan satırlar ana kıyasa girmez; ayrı incelenir (kosu_sec_nwp_kanitsiz)"}
    k = k[k["dongu"].notna()]
    if not k.empty:
        k = _kovala(k, kural, rapor)
    if k.empty:
        rapor.update(secilen_satir=0, tekrar_grubu=0, celiskili=[], gercek_celiskili_saat=[], eksik_mod_saat={})
        return pd.DataFrame(columns=SECIM_KOLONLARI), rapor
    if kural == "program":
        son = k.sort_values(["_gun", "run_at", "dongu"]).groupby("_gun")["dongu"].transform("last").reindex(k.index)
        k = k[k["dongu"] == son].drop(columns=["_gun"])
    else:
        k = k[k["dongu"] == k.groupby(["ts_utc", "kova"])["dongu"].transform("min")]
    k = k.sort_values(["ts_utc", "kova", "mode", "dusus", "run_at", "run_id"], kind="mergesort")
    g = k.groupby(["ts_utc", "kova", "mode"], sort=False)
    say = g["p50_kw"].transform("size")
    fark = np.zeros(len(k), dtype=bool)
    for ad in ("p50_kw", "p10_kw", "p90_kw"):
        acik = g[ad].transform("max") - g[ad].transform("min")
        karisik = g[ad].transform(lambda s: s.isna().any() and s.notna().any())
        fark |= (acik.fillna(0.0).values > TOLERANS_KW) | karisik.values.astype(bool)
    k = k.assign(tekrar=(say > 1).values, celiskili=((say > 1).values & fark))
    # gerçekleşen çelişkisi: aynı hedef saatte satırların gerçekleşeni farklıysa o saat hiçbir kıyasa girmez
    gg = k.groupby("ts_utc")["gercek_kw"]
    g_cel = ((gg.transform("max") - gg.transform("min")).fillna(0.0) > TOLERANS_KW) | gg.transform(lambda s: s.isna().any() and s.notna().any()).astype(bool)
    k = k.assign(gercek_celiskili=g_cel.values)
    sec = k.groupby(["ts_utc", "kova", "mode"], sort=False).head(1).reset_index(drop=True)
    cel = sec[sec["celiskili"]]
    rapor["secilen_satir"] = len(sec)
    rapor["tekrar_grubu"] = int(sec["tekrar"].sum())
    rapor["celiskili"] = [{"ts_utc": r.ts_utc.isoformat(), "kova": r.kova, "mod": r.mode} for r in cel.itertuples()]
    rapor["gercek_celiskili_saat"] = sorted({t.isoformat() for t in sec.loc[sec["gercek_celiskili"], "ts_utc"]})
    saat_kova = sec.groupby(["ts_utc", "kova"])["mode"].agg(set)
    rapor["eksik_mod_saat"] = {m: int(sum(1 for s in saat_kova if m not in s)) for m in modlar}
    return sec[SECIM_KOLONLARI].sort_values(["kova", "ts_utc", "mode"], kind="mergesort").reset_index(drop=True), rapor


def kosu_sec_nwp_kanitsiz(df: pd.DataFrame, kural: str = "ana_karne", **kw) -> tuple[pd.DataFrame, dict]:
    """NWP yayını bilinmeyen satırların AYRI incelenmesi: döngü yerine koşu anı (saat başına yuvarlanmış run_at) kullanılır. Sonuç ana
    kıyasla birleştirilmez; aynı bilgi kesimi kanıtlanamadığı için yalnız tanı amaçlıdır."""
    d = df.copy()
    if "nwp_kosu_zamani" not in d.columns:
        d["nwp_kosu_zamani"] = pd.NaT
    bilinmeyen = pd.to_datetime(d["nwp_kosu_zamani"], utc=True, errors="coerce").isna()
    d = d[bilinmeyen].copy()
    d["nwp_kosu_zamani"] = utc_damga(d["run_at"]).dt.floor("h")
    sec, rapor = kosu_sec(d, kural, **kw)
    rapor["uyari"] = "döngü koşu anından türetildi (NWP yayını kanıtsız); ana kıyas değildir"
    return sec, rapor
