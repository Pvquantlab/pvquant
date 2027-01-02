"""10.11.2026 v2.568 (Faz 0 onay paketi 1: TK-05/06/12) — KARNE KURALI, tek yer.

Doğruluk karnesi (skill_daily), rapor hata dağılımı ve Doğruluk sayfası hesapları aynı eşleşmeyi aynı kuralla seçer:

1. Geriye bakışlı koşular karneye girmez: `forecast_runs.model='backtest'` ya da `meteo_source='open-meteo-arsiv'` (analiz
   meteosuyla geçmiş tarihli koşu; scripts/dev_skill_backtest.py). Yayımlandığı anda saklanmamış tahmin sınav sayılmaz.
2. Gün içi revizyon koşuları (`meteo_ozet_json.etiket='gun_ici'`, 09:30 ve 15:30 UTC) ana ufuk kovalarına (0-24 / 24-72 /
   72-168 / 168+) girmez; ayrı «gun_ici» kovasında sayılır (saat başına en son revizyon). Önceden ana kovaya karışıyor ve
   aynı saat birden çok satır sayıldığı için WMAPE iyimserleşiyordu (saf yeniden üretim: %20 → %11).
3. Ana kovalarda her (saat, kova) için EN ERKEN yayımlanan koşu (en uzun ufuk) tutulur: yöntem metni «gün başlamadan
   üretilir, sonradan düzeltme yapılmaz» der; en erken koşu bu cümleyi karşılar.
4. «program» kovası: teslim günü D için D-1 KGÜP kesimi (1.1.2025'ten 15:30, öncesinde 16:00, İstanbul) öncesi son
   koşunun D saatleri — uzlaştırma maliyetini belirleyen program doğruluğu (kgup_service.kaynak_kosu_df ile aynı kural).
5. Gündüz = gerçekleşen > GUNDUZ_ORAN × kurulu güç; tek sabit.
6. (v2.572, Faz 1 F1-A) Panelden elle tetiklenen koşular (`etiket='elle'`) ana ufuk kovalarına ve gün içi kovasına girmez: yayın
   saati rastgeledir, aynı saati gece koşusuyla çift sayardı. Program kovasında sayılır (kesim öncesi son koşu kuralı, kgup ile aynı).
   `meteo_source='sentetik_tohum'` (scripts/seed_sentetik.py) geriye bakışlı sayılır, hiçbir kovaya girmez.

Hepsi SAF; DB yok. Çekirdek tahmin matematiğine dokunmaz; yalnız hangi tahminin sınava girdiğini seçer.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from pvquant.zaman import PIYASA_TZ as _PIYASA_TZ

GUNDUZ_ORAN = 0.02
KOVA_SINIRLARI = [0, 24, 72, 168, 999]
KOVA_ETIKETLERI = ["0-24", "24-72", "72-168", "168+"]
ANA_KOVALAR = tuple(KOVA_ETIKETLERI)
KOVA_GUN_ICI = "gun_ici"
KOVA_PROGRAM = "program"
GERIYE_BAKISLI_MODEL = frozenset({"backtest"})
GERIYE_BAKISLI_METEO = frozenset({"open-meteo-arsiv", "sentetik_tohum"})
ETIKET_GUN_ICI = "gun_ici"
ETIKET_ELLE = "elle"
ETIKET_YAYIN = "yayin"                                        # v2.597: gece/program koşusu (eski NULL)
ETIKETLER = ("yayin", "gun_ici", "elle", "backtest", "simulasyon", "sentetik", "demo", "yeniden_kurma", "golge")   # forecast_runs.etiket CHECK (v2597 + göç v2667 'golge')
# Faz 1 G1 (22.11.2026): kova adları gerçek ufku söylemiyordu («0-24» = aynı gün 05:00 koşusu, ort. ufuk ≈ 8 sa; gün-öncesi değil).
# Doğruluk sayfası, dış API ve rapor bu sözlüğü okur; kova SEÇİMİ değişmez (yalnız açıklama). Üç WMAPE gösterimi farklı küme/kural/
# toplulaştırma kullanır ve eşitlenmez: karne = günlük WMAPE ortalaması; bağımsız motor = havuzlanmış saatlik toplam.
KOVA_ACIKLAMA = {
    "0-24":   {"ad": "aynı gün (05:00 TSİ tahmini)", "ufuk": "0-24 saat ileri; sabah tahmininin kendi günü (ortalama ufuk ≈ 8 saat)",   # noqa: RUF001 — Türkçe müşteri metni
               "secim": "her saat için en erken yayımlanan tahmin"},   # noqa: RUF001 — Türkçe müşteri metni
    "24-72":  {"ad": "1-3 gün sonrası", "ufuk": "24-72 saat ileri (ortalama ufuk ≈ 56 saat)", "secim": "her saat için en erken yayımlanan tahmin"},   # noqa: RUF001 — Türkçe müşteri metni
    "72-168": {"ad": "3-7 gün sonrası", "ufuk": "72-168 saat ileri", "secim": "her saat için en erken yayımlanan tahmin"},   # noqa: RUF001 — Türkçe müşteri metni
    "168+":   {"ad": "7 günden uzak", "ufuk": "168 saatten ileri", "secim": "her saat için en erken yayımlanan tahmin"},   # noqa: RUF001 — Türkçe müşteri metni
    "program": {"ad": "program (KGÜP kesimi öncesi)", "ufuk": "teslim günü D için bir gün önce 15:30 TSİ öncesi son tahmin (ortalama ufuk ≈ 23 saat)",
                "secim": "kesim öncesi son tahmin; kesim öncesi tahmin yoksa satır yok"},   # noqa: RUF001 — Türkçe müşteri metni
    "gun_ici": {"ad": "gün içi güncelleme", "ufuk": "12:30 ve 18:30 TSİ revizyonları, kalan saatler (ortalama ufuk ≈ 9 saat)",   # noqa: RUF001 — Türkçe müşteri metni
                "secim": "saat başına en son revizyon"},   # noqa: RUF001 — Türkçe müşteri metni
}
WMAPE_TANIM = {"karne": "günlük WMAPE değerlerinin ortalaması (oranların ortalaması; düşük üretimli günler ağır basar)",   # noqa: RUF001 — Türkçe müşteri metni
               "havuz": "havuzlanmış WMAPE: pencere boyunca Σ|tahmin - gerçek| / Σ gerçek (gündüz saatleri)"}   # noqa: RUF001 — Türkçe müşteri metni
GERIYE_BAKISLI_ETIKET = frozenset({"backtest", "simulasyon", "sentetik", "demo", "yeniden_kurma"})   # v2.597: yayımlanmış sayılmaz
# Faz 1 G3 (26.11.2026): GÖLGE koşu etiketi — Mod A/B/C paralel koşular müşteri son tahmini OLAMAZ; karne, bağımsız doğrulama,
# portföy, son koşu, yayımlanmış koşu ve koşu geçmişi seçimine GİRMEZ (yayin_kosu_sql + geriye_bakisli aynı kümeyi okur; backtest'i
# gösteren geçmiş/damga/kullanım sorguları golge_disi_sql ile yalnız gölgeyi dışlar). Depolama: göç v2667 CHECK sözlüğüne 'golge'
# ekler; göç uygulanmamış DB'de INSERT kısıta çarpar → koşu rollback (tek işlem). GERIYE_BAKISLI_ETIKET'e eklenmez: simülasyon
# eşlemesi gölgeyi yayına çevirmesin (bagimsiz_dogrulama.kosu_sec). Gölge yalnız golge_service.golge_arsivle ile yazılır; worker yok.
ETIKET_GOLGE = "golge"
DISLANAN_ETIKET = GERIYE_BAKISLI_ETIKET | frozenset({ETIKET_GOLGE})   # yayımlanmış sayılmayan etiketlerin TAM kümesi (SQL + df tek yer)
PIYASA_TZ = _PIYASA_TZ   # v2.599: tek tanım pvquant.zaman
KURAL_SURUMU = "2026-11-26"   # v2.597: etiket sözlüğü tek süzgeç; G3 (26.11): gölge koşu da yayımlanmış sayılmaz


def yayin_kosu_sql(alias: str = "r", elle_dahil: bool = True) -> str:
    """SQL parçası (v2.597, F4-B): «yayımlanmış koşu» süzgeci — TEK yer. Geriye bakışlı etiketler (backtest, simulasyon, sentetik,
    demo, yeniden_kurma) ve eski damgalar (model='backtest', meteo_source ∈ {open-meteo-arsiv, sentetik_tohum}) dışarıda kalır.
    `elle_dahil=False` panelden elle tetiklenen koşuyu da dışlar (karne ana kovaları; program/son koşu için elle sayılır).
    Parametre taşımaz (sabit sözlük); `WHERE ... AND {yayin_kosu_sql('r')}` biçiminde eklenir."""
    a = f"{alias}." if alias else ""
    etiketler = ", ".join(f"'{e}'" for e in sorted(DISLANAN_ETIKET | ({ETIKET_ELLE} if not elle_dahil else set())))   # G3: gölge dâhil
    modeller = ", ".join(f"'{m}'" for m in sorted(GERIYE_BAKISLI_MODEL))
    meteolar = ", ".join(f"'{m}'" for m in sorted(GERIYE_BAKISLI_METEO))
    return (f"(COALESCE({a}etiket, '{ETIKET_YAYIN}') NOT IN ({etiketler}) AND COALESCE({a}model, '') NOT IN ({modeller})"
            f" AND COALESCE({a}meteo_source, '') NOT IN ({meteolar}))")


def golge_disi_sql(alias: str = "r") -> str:
    """Faz 1 G3: yalnız GÖLGE koşuyu dışlayan SQL parçası — geriye bakışlı koşuları bilerek GÖSTEREN yüzeyler için (koşu geçmişi,
    damga/son koşu zamanı, kullanım sayacı). Eksik etiket 'yayin' sayılır (geriye uyum). Müşteri tahmin seçimi için `yayin_kosu_sql`."""
    a = f"{alias}." if alias else ""
    return f"COALESCE({a}etiket, '{ETIKET_YAYIN}') <> '{ETIKET_GOLGE}'"


def kova_etiketle(ufuk_s: pd.Series) -> pd.Series:
    """Ufuk saatini ana kovaya eşler: (0,24] / (24,72] / (72,168] / (168,999]. Metin döner (yeni kovalar eklenebilsin)."""
    return pd.cut(ufuk_s, KOVA_SINIRLARI, labels=KOVA_ETIKETLERI).astype(object)


def gunduz_maskesi(power_kw: pd.Series, capacity_kwp: float) -> pd.Series:
    return power_kw > GUNDUZ_ORAN * float(capacity_kwp)


def geriye_bakisli(df: pd.DataFrame) -> pd.Series:
    """Karneye girmeyecek koşular (model / meteo_source sütunu yoksa hiçbiri)."""
    m = pd.Series(False, index=df.index)
    if "model" in df:
        m |= df["model"].isin(GERIYE_BAKISLI_MODEL)
    if "meteo_source" in df:
        m |= df["meteo_source"].isin(GERIYE_BAKISLI_METEO)
    if "etiket" in df:   # v2.597: etiket sözlüğü (yayin_kosu_sql ile aynı küme); G3: gölge de dışarıda
        m |= df["etiket"].isin(DISLANAN_ETIKET)
    return m


def musteri_kosusu_mu(etiket: str | None, model: str | None = None, meteo_source: str | None = None) -> bool:
    """Faz 1 G3: tek koşunun müşteriye yayımlanmış sayılıp sayılmayacağı — `yayin_kosu_sql`/`geriye_bakisli` ile AYNI kural, tek kayıt
    için. Eksik etiket (None/boş) eski koşu demektir → 'yayin' sayılır (geriye uyum). 'golge' ve geriye bakışlı etiketler, model='backtest',
    arşiv/sentetik meteo → False."""
    e = etiket if etiket else ETIKET_YAYIN
    if e in DISLANAN_ETIKET:
        return False
    return (model or "") not in GERIYE_BAKISLI_MODEL and (meteo_source or "") not in GERIYE_BAKISLI_METEO


def karne_secimi(df: pd.DataFrame) -> pd.DataFrame:
    """Eşleşmiş satırlardan (ts_utc, run_at|ufuk_s, [model, meteo_source, etiket]) karne satırlarını seçer.
    Döner: aynı sütunlar + `ufuk_s`, `kova`; ana kovalarda (ts_utc, kova) başına tek satır (en erken koşu);
    gün içi koşular `kova='gun_ici'` ile saat başına tek satır (en son revizyon). Boş df boş döner."""
    if df is None or df.empty:
        return df.copy() if df is not None else pd.DataFrame()
    d = df.copy()
    d = d[~geriye_bakisli(d)]
    if "ufuk_s" not in d:
        d["ufuk_s"] = (pd.to_datetime(d["ts_utc"], utc=True) - pd.to_datetime(d["run_at"], utc=True)).dt.total_seconds() / 3600
    d = d[d["ufuk_s"] >= 0]
    if d.empty:
        d["kova"] = pd.Series(dtype=object)
        return d
    gun_ici = d["etiket"].eq(ETIKET_GUN_ICI) if "etiket" in d else pd.Series(False, index=d.index)
    elle = d["etiket"].eq(ETIKET_ELLE) if "etiket" in d else pd.Series(False, index=d.index)   # v2.572: ana/gün içi kovaya girmez
    ana = d[~gun_ici & ~elle].copy()
    ana["kova"] = kova_etiketle(ana["ufuk_s"])
    ana = ana.dropna(subset=["kova"])
    ana = ana.sort_values("ufuk_s", ascending=False).drop_duplicates(["ts_utc", "kova"], keep="first")   # en erken koşu
    rev = d[gun_ici].copy()
    if not rev.empty:
        rev["kova"] = KOVA_GUN_ICI
        rev = rev.sort_values("ufuk_s", ascending=True).drop_duplicates("ts_utc", keep="first")        # en son revizyon
    out = pd.concat([ana, rev], ignore_index=True) if not rev.empty else ana.reset_index(drop=True)
    return out.sort_values(["ts_utc", "kova"]).reset_index(drop=True)


def ana_kovalar(df: pd.DataFrame) -> pd.DataFrame:
    """Yalnız ana ufuk kovaları (gün içi ve program hariç)."""
    if df is None or df.empty or "kova" not in df:
        return df
    return df[df["kova"].isin(ANA_KOVALAR)]


def program_kesimi(gun: date) -> pd.Timestamp:
    """Teslim günü D için D-1 KGÜP kesim anı (İstanbul). v2.599: tek kaynak pvquant.zaman.program_kesimi."""
    from pvquant.zaman import program_kesimi as _pk
    return _pk(gun)


def program_kovasi(df: pd.DataFrame) -> pd.DataFrame:
    """Eşleşmiş satırlardan (ts_utc, run_at, …; geriye bakışlı ve gün içi dâhil olabilir) `kova='program'` satırları:
    her teslim günü (İstanbul) için kesim öncesi SON koşu, o günün saatleri. Gün içi 09:30 UTC koşusu kesimden önce
    bittiği için programa kaynak olabilir (kgup_service ile aynı). Kesim öncesi koşu yoksa o gün satırı yok (sayı uydurulmaz)."""
    if df is None or df.empty or "run_at" not in df:
        return pd.DataFrame(columns=list(df.columns) + ["ufuk_s", "kova"]) if df is not None else pd.DataFrame()
    d = df[~geriye_bakisli(df)].copy()
    d["ts_utc"] = pd.to_datetime(d["ts_utc"], utc=True)
    d["run_at"] = pd.to_datetime(d["run_at"], utc=True)
    d["_gun"] = d["ts_utc"].dt.tz_convert(PIYASA_TZ).dt.date
    parcalar = []
    for gun, g in d.groupby("_gun"):
        kesim = program_kesimi(gun)
        uygun = g[g["run_at"] <= kesim]
        if uygun.empty:
            continue
        son = uygun["run_at"].max()
        secim = uygun[uygun["run_at"] == son].copy()
        secim["ufuk_s"] = (secim["ts_utc"] - secim["run_at"]).dt.total_seconds() / 3600
        secim["kova"] = KOVA_PROGRAM
        parcalar.append(secim.drop_duplicates("ts_utc"))
    if not parcalar:
        return pd.DataFrame(columns=list(d.drop(columns=["_gun"]).columns) + ["ufuk_s", "kova"])
    return pd.concat(parcalar, ignore_index=True).drop(columns=["_gun"])


def karne_satirlari(df: pd.DataFrame) -> pd.DataFrame:
    """Karnenin tamamı: ana kovalar + gün içi + program (aynı saat farklı kovalarda bir kez)."""
    sec = karne_secimi(df)
    prog = program_kovasi(df)
    if prog is None or prog.empty:
        return sec
    return pd.concat([sec, prog[sec.columns.intersection(prog.columns)]], ignore_index=True)


# ------------------------------------------------------------------------------------------------ B03: dönem becerisinin TEK tanımı
BECERI_TANIM = ("1 − ort(günlük model WMAPE) / ort(günlük referans WMAPE); ikisi de ölçüm, model ve referansın birlikte geçerli olduğu saatlerde, "
                "beceri puanı olan günler")


def _sayi(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def gunluk_referans_wmape(mape, referans_wmape, beceri) -> float | None:
    """SAF. Günün referans WMAPE'si (%): SAKLANAN değer önceliklidir (ölçümdür). Kolonun olmadığı eski satırda özdeşlikten türetilir:
    beceri = 100 × (1 − WMAPE / referans) → referans = WMAPE / (1 − beceri / 100). Beceri ≥ 100 ya da girdiler eksikse None (sayı uydurulmaz)."""
    r = _sayi(referans_wmape)
    if r is not None:
        return r
    m, b = _sayi(mape), _sayi(beceri)
    if m is None or b is None or b >= 100:
        return None
    return m / (1 - b / 100.0)


def donem_becerisi_pct(gunler) -> float | None:
    """SAF — dönem (pencere) becerisinin TEK tanımı (T-03; bulgu D-2). `gunler`: (referans WMAPE %, günlük beceri %) çiftleri; None / NaN olabilir.

        dönem becerisi = 100 × (1 − ort(model WMAPE, ortak saatler) / ort(referans WMAPE))
        günün model WMAPE'si (ortak saatler) = referans WMAPE × (1 − günlük beceri / 100)

    Yalnız İKİSİ de dolu günler girer. Günlük beceri ORANLARININ ortalaması DEĞİLDİR: referansın neredeyse hatasız olduğu tek bir gün (ör. referans
    WMAPE %1,7 → günlük beceri −694) o ortalamayı tersine çevirir. Karne özeti, vitrin, Excel özeti, API ve rapor aynı işlevi ya da SQL karşılığını
    (`dogrulama_service._BECERI_SQL` + `donem_becerisi`) kullanır. Dolu gün yoksa ya da referans ortalaması ≤ 0 ise None. Yuvarlama çağırana aittir."""
    cift = [(r, b) for r, b in ((_sayi(x), _sayi(y)) for x, y in gunler) if r is not None and b is not None]
    if not cift:
        return None
    ref_ort = sum(r for r, _ in cift) / len(cift)
    if ref_ort <= 0:
        return None
    model_ort = sum(r * (1 - b / 100.0) for r, b in cift) / len(cift)
    return (1 - model_ort / ref_ort) * 100.0
