"""Aşama 3 — Dönüştürme: ham kolonlardan kanonik saatlik UTC frame'e.

Beş klasik tuzağı burada çözüyoruz:

  (a) Saat dilimi: dosyadaki zaman yerelse UTC'ye çevrilir. Yaz saati
      (DST) geçişlerinde ileri alınan saat 'yok' (nonexistent), geri
      alınan saat 'çift' (ambiguous) olur — bunlar NaT yapılıp
      bayraklanır, sessizce tahmin edilmez.
  (b) Birim: kW/MW/W tespiti kurulu güce oranla yapılır.
  (c) Güç mü enerji mi: yalnız enerji varsa güç türetilir
      (P[kW] = E[kWh] / adım_saat). İkisi de varsa güç esas alınır.
  (d) Çözünürlük: sub-saatlik veri saatliğe indirgenir — güç ORTALAMA,
      enerji TOPLAM ile (karıştırmak 4x/12x hataya yol açar).
  (e) Kümülatif ömür sayacı: SolarEdge Etotal, Enphase whLifetime gibi
      kolonlar ARALIK enerjisi değil TOPLAM üretimdir — monoton artan
      sayaç olarak tespit edilip diff() alınır. Yakalanmasa güç 
      hesabı sessizce yüzlerce kat yanlış çıkar.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .contracts import ColumnMapping, TransformSpec

#: Kurulu güce oranla birim tespiti eşikleri.
#: max/kapasite < bu → değerler MW olmalı (4.5 MW santralden max "4.4" gelirse).
_MW_RATIO_MAX = 0.005
#: max/kapasite > bu → değerler W olmalı (max "4.400.000" gelirse).
_W_RATIO_MIN = 200.0

#: Kümülatif tespiti: seri örnekleminin bu kadarı monoton artıyorsa
#: kolonu ömür sayacı say. NaN ve geri sayım (sayaç sıfırlama)
#: durumlarına karşı tolerans.
_CUMULATIVE_MONOTONE_FRACTION = 0.90


class DuplicateTimestampsError(ValueError):
    """v2.363 — cihaz/invertör bazlı dosya freni, TİPLİ.

    v2.356 freni düz ValueError'dı; API onu yakalamayıp 500'e çeviriyordu ve
    kusursuz Türkçe mesaj müşteriye hiç ulaşmıyordu (25 Eyl canlı, Kaggle 22
    invertör dosyası). Alanlar API'nin yapılandırılmış 422'sini ve panelin
    "Topla / Ortala" seçimini besler; ValueError mirası eski except'leri kırmaz."""

    def __init__(self, *, rows: int, timestamps: int, ratio: float,
                 identical: bool = False):
        self.rows, self.timestamps, self.ratio = rows, timestamps, ratio
        # v2.373 (E6): mükerrerler birebir KOPYA ise (Edikli GES: 1 Ocak
        # blokları iki kez) 'sum' önerisi değerleri 2 katına çıkarır —
        # doğru öneri 'mean'. Cihaz bazlı dosyada ise 'sum' doğrudur.
        self.identical = identical
        if identical:
            mesaj = (f"Zaman damgası başına {ratio:.1f} satır var ({rows} satır, "
                     f"{timestamps} damga) ve mükerrer satırlar birebir KOPYA "
                     "görünüyor. Sessizce birleştirilmez — kopyalar için doğru "
                     "seçim duplicate_policy='mean'; 'sum' değerleri katlar.")
        else:
            mesaj = (f"Zaman damgası başına {ratio:.1f} satır var ({rows} satır, "
                     f"{timestamps} zaman damgası): dosya cihaz/invertör bazlı "
                     "görünüyor. Sessizce birleştirilmez — santral toplamı için "
                     "duplicate_policy='sum', ortalama için 'mean' verin.")
        super().__init__(mesaj)


class OlcumSatiriYokError(ValueError):
    """Paket 5 (D11-02): dosyadan tek bir ölçüm satırı çıkmıyor — dosya boş, yalnız başlık var ya da hiçbir satırın zamanı okunamadı.
    ValueError'dır: API 422 ve insan diliyle açıklama döner, hiçbir satır yazılmaz. `neden`: «bos» | «zaman»."""

    def __init__(self, neden: str, mesaj: str):
        self.neden = neden
        super().__init__(mesaj)


def ileri_tarihli_metni(n: int, tumu: bool = False) -> str:
    """Paket 6 (F-15): önizleme, kayıt ve ret AYNI cümleyi kullanır."""
    if tumu:
        return (f"Dosyadaki {n} satırın tamamının ölçüm zamanı gelecekte; ölçüm olarak alınamaz. Hiçbir şey kaydedilmedi. "
                "Dosya tahmin ya da program içeriyor olabilir; saat dilimi ve tarih biçimi seçimini de kontrol edin.")
    return (f"{n} satırın ölçüm zamanı gelecekte; bu satırlar ölçüm olarak alınmadı. "
            "Dosya tahmin ya da program satırı içeriyor olabilir; saat dilimi ve tarih biçimi seçimini de kontrol edin.")


# Paket 5 (D06-01): damganın KENDİ saat dilimi eki — «…T07:00:00Z», «…10:00+03:00», «…10:00 +0300». Ekin önünde saat:dakika aranır;
# böylece yalın tarihin sonundaki «-30» (2026-06-30) ek sanılmaz.
_DILIM_EKI = re.compile(r"\d{1,2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?\s*(?:[Zz]|[+-]\d{2}(?::?\d{2})?)$")


def _dilimli_coz(s: pd.Series) -> pd.Series:
    """Dilim eki taşıyan damgalar → UTC an. Ek, dosya saat dilimi seçiminden ÖNCE gelir (damga kendi anını söyler); ikinci kez
    yerelleştirme yapılmaz. Önce ISO, sonra gün-önce (TR/EU) denenir; daha çok satırı çözen kazanır (yalın yol ile aynı kural)."""
    try:
        iso = pd.to_datetime(s, format="ISO8601", errors="coerce", utc=True)
    except (ValueError, TypeError):
        iso = pd.to_datetime(s, errors="coerce", utc=True, dayfirst=False, format="mixed")
    try:
        eu = pd.to_datetime(s, errors="coerce", utc=True, dayfirst=True, format="mixed")
    except (ValueError, TypeError):
        eu = iso
    return iso if iso.notna().sum() >= eu.notna().sum() else eu


_YIRMI_DORT = re.compile(r"^(?P<tarih>\d{4}-\d{2}-\d{2}|\d{1,2}[./]\d{1,2}[./]\d{4})[ T]24:00(?::00)?$")


def _yirmi_dort_sifirla(s: pd.Series) -> pd.Series:
    """'…24:00' → ertesi gün '…00:00' (metin düzeyinde; biçim korunur)."""
    m = s.str.match(_YIRMI_DORT)
    if not m.any():
        return s
    out = s.copy()
    for i in s.index[m.fillna(False)]:
        g = _YIRMI_DORT.match(s[i]).group("tarih")
        try:
            t = pd.to_datetime(g, dayfirst=("-" not in g), errors="raise") + pd.Timedelta(days=1)
        except (ValueError, TypeError):
            continue
        out[i] = t.strftime("%Y-%m-%d") + " 00:00"
    return out


def _parse_datetime_robust(raw: pd.Series) -> pd.Series:
    """Tarih parse stratejisi: önce ISO, sonra gün-önce (TR/EU).

    dayfirst=True'yu ISO tarihlere körlemesine uygulamak tehlikelidir
    (pandas 'mixed' modda ay/günü karıştırabilir). Bu yüzden iki aday
    ayrı denenir ve daha çok satırı çözen kazanır; eşitlikte ISO
    tercih edilir (uluslararası dosyalarda daha yaygın).
    """
    s = raw.astype(str).str.strip()
    # Paket 5 (D06-01): dilim ekli ve eksiz satır KARIŞIK ise pandas tek seride çözemez (ValueError: Mixed timezones) — eşleme
    # adımının «bu sütun zaman mı» ölçümü bu yüzden düşüyordu. Karışıkta iki küme ayrı çözülür; dönen seri yalnız ÇÖZÜLEBİLİRLİK
    # içindir (ekli satırlar UTC'ye çevrilip dilimsiz yazılır). Gerçek dönüşüm parse_timestamps'tedir (her satır kendi kuralıyla).
    ekli = s.str.contains(_DILIM_EKI).fillna(False)
    if ekli.any() and not ekli.all():
        out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[us]")
        out[ekli] = pd.DatetimeIndex(_dilimli_coz(s[ekli])).tz_localize(None).as_unit("us")
        out[~ekli] = pd.DatetimeIndex(_parse_datetime_robust(s[~ekli])).as_unit("us")
        return out
    # v2.599 (F4-D): «24:00» damgası (OSOS/sayaç ve bazı SCADA dışa aktarımları) = ertesi gün 00:00 — sayaç yoluyla (sayac_service._zaman) aynı kural
    s = _yirmi_dort_sifirla(s)
    try:
        iso = pd.to_datetime(s, format="ISO8601", errors="coerce")
    except (ValueError, TypeError):
        iso = pd.to_datetime(s, errors="coerce", dayfirst=False, format="mixed")
    eu = pd.to_datetime(s, errors="coerce", dayfirst=True, format="mixed")
    return iso if iso.notna().sum() >= eu.notna().sum() else eu


def parse_timestamps(
    raw: pd.Series,
    source_timezone: str,
) -> tuple[pd.DatetimeIndex, pd.Series]:
    """Zaman kolonunu tz-aware UTC index'e çevirir.

    Returns:
        (utc_index, dst_flag): dst_flag=True olan satırlar DST geçişinde
        belirsiz/yok saatlerdir; doğrulamada DST_AMBIGUOUS bayrağı alır.
    """
    # Paket 5 (D06-01): damga kendi dilim ekini taşıyorsa (Z, +03:00) o satır DOĞRUDAN UTC ana çevrilir — eskiden tz bilgili seri
    # ikinci kez tz_localize ediliyor, TypeError yükleme ucundan 500 olarak çıkıyordu (ürünün kendi dışa aktarımı dâhil). Eki olmayan
    # satırlar bugünkü yoldan, dosya/santral saat dilimiyle çözülür; karışık dosyada her satır kendi kuralına göre.
    metin = raw.astype(str).str.strip()
    ekli = metin.str.contains(_DILIM_EKI).fillna(False).to_numpy(dtype=bool)
    if ekli.any():
        import numpy as np
        dst = pd.Series(False, index=range(len(metin)))
        parcalar = [pd.Series(pd.DatetimeIndex(_dilimli_coz(metin[ekli])).as_unit("us"), index=np.flatnonzero(ekli))]
        if (~ekli).any():
            yalin_idx, yalin_dst = _yalin_coz(raw[~ekli], source_timezone)
            parcalar.append(pd.Series(pd.DatetimeIndex(yalin_idx).as_unit("us"), index=np.flatnonzero(~ekli)))
            dst.iloc[np.flatnonzero(~ekli)] = yalin_dst.to_numpy(dtype=bool)
        return pd.DatetimeIndex(pd.concat(parcalar).sort_index()), dst
    return _yalin_coz(raw, source_timezone)


def _yalin_coz(raw: pd.Series, source_timezone: str) -> tuple[pd.DatetimeIndex, pd.Series]:
    """Dilim eki OLMAYAN damgalar: dosyanın (formda seçilen, yoksa santral kaydındaki) saat dilimiyle UTC'ye çevrilir."""
    parsed = _parse_datetime_robust(raw)
    if source_timezone.upper() == "UTC":
        idx = pd.DatetimeIndex(parsed).tz_localize("UTC")
        return idx, pd.Series(False, index=range(len(idx)))

    # Yerel → UTC. v2.598 (Faz 4 F4-C, bulgu M4): DST geçişindeki satır DÜŞMEZ, BAYRAKLANIR. Önce sıkı yerelleştirme ile
    # belirsiz/yok saatler bulunur (bayrak); sonra aynı satırlar yumuşak kuralla zamana oturtulur: yok saat ileri kaydırılır
    # (saat ileri alınırken 02:30 → 03:30), çift saat sırayla çözülür (infer), çözülemezse standart saat varsayılır. Varsayım
    # sessiz değildir: satır DST_AMBIGUOUS bayrağıyla saatlik seriye girmez.
    # Yok saat (ileri alma, 02:00→03:00 arası): tek bir UTC karşılığı yoktur; kaydırılırsa komşu saatle MÜKERRER olur. Düşer ve sayılır
    # (TransformSpec.dst_yok_saat_satiri → karne uyarısı). Belirsiz saat (geri alma, iki 02:00): sırayla çözülür, çözülemezse standart saat;
    # satır kalır, DST_AMBIGUOUS bayrağı alır.
    sik = pd.DatetimeIndex(parsed).tz_localize(source_timezone, ambiguous="NaT", nonexistent="NaT")
    dst_flag = pd.Series(sik.isna() & parsed.notna().values, index=range(len(sik)))
    if not dst_flag.any():
        return sik.tz_convert("UTC"), dst_flag
    try:
        localized = pd.DatetimeIndex(parsed).tz_localize(source_timezone, ambiguous="infer", nonexistent="NaT")
    except Exception:   # noqa: BLE001 — sıra çıkarılamıyorsa (tekrarsız/karışık) standart saat varsayımı; satır yine bayraklı
        localized = pd.DatetimeIndex(parsed).tz_localize(source_timezone, ambiguous=False, nonexistent="NaT")
    return localized.tz_convert("UTC"), dst_flag


def coerce_numeric(series: pd.Series, decimal: str) -> pd.Series:
    """Metin sayıları güvenle float'a çevirir (binlik ayraç dahil).

    '1.234,56' (TR) → 1234.56 ; '1,234.56' (EN) → 1234.56
    Çevrilemeyen → NaN (doğrulamada UNPARSEABLE bayrağı).
    """
    s = series.astype(str).str.strip()
    if decimal == ",":
        s = s.str.replace(".", "", regex=False)      # binlik noktaları at
        s = s.str.replace(",", ".", regex=False)     # ondalık virgül → nokta
    else:
        s = s.str.replace(",", "", regex=False)      # binlik virgülleri at
    return pd.to_numeric(s, errors="coerce")


def detect_power_unit(power: pd.Series, capacity_kwp: float,
                      column_name: str = "", return_source: bool = False):
    """Güç birimini tespit eder: önce kolon adı, sonra büyüklük oranı.

    Kolon adında açık birim varsa ("(MW)") o kazanır; yoksa serinin
    tepe değeri kurulu güçle oranlanır.
    """
    def _don(unit, kaynak):
        return (unit, kaynak) if return_source else unit

    name = column_name.lower()
    if "mw" in name and "kw" not in name:
        return _don("MW", "ad")
    if "(w)" in name or "[w]" in name or re.search(r"\bw\b", name):
        return _don("W", "ad")
    if "kw" in name:
        return _don("kW", "ad")

    peak = float(power.dropna().quantile(0.999)) if power.notna().any() else 0.0
    if capacity_kwp <= 0 or peak <= 0:
        return _don("kW", "varsayilan")
    ratio = peak / capacity_kwp
    if ratio < _MW_RATIO_MAX:
        return _don("MW", "oran")
    if ratio > _W_RATIO_MIN:
        return _don("W", "oran")
    return _don("kW", "oran")


_UNIT_FACTORS = {"kW": 1.0, "MW": 1000.0, "W": 0.001}


def _enerji_birim(seri: pd.Series, capacity_kwp: float, kolon_adi, spec) -> float:
    """v2.375 (bulgu 25, EPİAŞ 2579 ön-sınavı): 'production_mwh' adındaki kolon
    kWh sanılıp 630 günlük 205 MW'lık santrali 1000× küçültüyordu — enerji
    tarafında birim tespiti HİÇ yoktu. Saatlik enerji (kWh) sayıca güçle (kW)
    aynı ölçekte olduğundan detect_power_unit mantığı birebir uyar: ad 'mwh'
    diyorsa MWh (×1000), Wh ölçeğiyse ÷1000; ad yoksa tepe/kapasite oranı.
    Kümülatif sayaçta çarpan fark'tan önce/sonra aynıdır (doğrusal)."""
    sayisal = pd.to_numeric(seri, errors="coerce")
    # Oran sezgisi KÜMÜLATİF sayaçta mutlak değere bakamaz (SMA 'Total yield'
    # 7.541 kWh ÷ 4 kWp = 1885 → W sanılıp bölünüyordu): ölçek FARK üzerinden.
    if _is_cumulative_energy(sayisal, str(kolon_adi or "")):
        olcum = sayisal.diff().clip(lower=0)
    else:
        olcum = sayisal
    birim, kaynak = detect_power_unit(
        olcum, capacity_kwp, str(kolon_adi or ""), return_source=True)
    spec.energy_unit = {"kW": "kWh", "MW": "MWh", "W": "Wh"}[birim]
    spec.energy_unit_source = kaynak
    return _UNIT_FACTORS[birim]


def detect_timestep_minutes(index: pd.DatetimeIndex) -> int:
    """Zaman adımı: ardışık farkların medyanı (io/scada.py ile aynı mantık)."""
    if len(index) < 2:
        return 60
    diffs = index.to_series().diff().dropna()
    return max(int(diffs.median().total_seconds() / 60), 1)


def _is_cumulative_energy(series: pd.Series, column_name: str = "") -> bool:
    """Enerji kolonu monoton artan bir ömür sayacı mı?

    İki güçlü sinyal:
      - İsim: 'total', 'lifetime', 'cumulative', 'etotal', 'wh_lifetime'
      - İçerik: değerlerin >90%'ı önceki satırdan büyük/eşit

    İçerik sinyali baskındır; isim yalnızca sınır durumları çözer
    (%88-92 aralığında).
    """
    name = column_name.lower()
    name_hits = any(k in name for k in (
        "total", "lifetime", "cumulative", "etotal", "e_total",
        "whlifetime", "wh_lifetime", "e-total",
    ))

    values = pd.to_numeric(series, errors="coerce").dropna()
    if len(values) < 20:
        return name_hits

    diffs = values.diff().dropna()
    if len(diffs) == 0:
        return name_hits

    monotone_frac = float((diffs >= 0).mean())
    if monotone_frac >= _CUMULATIVE_MONOTONE_FRACTION + 0.02:
        return True
    if monotone_frac < _CUMULATIVE_MONOTONE_FRACTION - 0.02:
        return False
    # Sınır: isim ipucu karar verir
    return name_hits


def energy_to_power_kw(energy_kwh_per_interval: pd.Series,
                       step_minutes: int) -> pd.Series:
    """Aralık enerjisinden aralık ortalama gücünü türetir.

    P[kW] = E[kWh] / (adım_saat)
    Örn 15 dk için: P = E / 0.25 = 4 × E.
    """
    hours = step_minutes / 60.0
    return energy_kwh_per_interval / hours


_IRR_KWH_P99_MAX = 3.0  # gunduz p99 bunun altindaysa kWh/m2 suphesi (W/m2 icin imkansiz dusuk)


def normalize_irradiance_wm2(
    s: pd.Series, column_name: str, step_minutes: int
) -> tuple[pd.Series, str, str]:
    """Isinim serisini W/m2'ye normalize eder.

    Vendor exportlari isinimi uc birimde verir ve W/m2 disindakiler
    1000x olcek hatasi yaratir (yasandi: 'Toplam Isima (kWh/m2)' kolonu
    0.5 girdi, fizik olu sensor sandi).

    Oncelik sirasi:
      1. Kolon ADINDAKI birim: kWh/m2 -> x(1000/saat), Wh/m2 -> x(1/saat),
         W/m2 -> oldugu gibi.
      2. Ad birimsizse ICERIK sezgiseli: p99 < 3 ise kWh/m2 varsayilir
         (saatlik kWh/m2 fiziksel tavani ~1.4; W/m2 gunduzu yuzlerdedir).
      3. Hicbiri degilse W/m2 varsayilir.

    Returns:
        (seri_wm2, birim_etiketi, karar_kaynagi)  kaynak: 'ad'|'icerik'|'varsayilan'
    """
    name = (column_name or "").lower().replace(" ", "").replace("²", "2")
    hours = step_minutes / 60.0
    if "kwh/m" in name:
        return s * (1000.0 / hours), "kWh/m2", "ad"
    if "wh/m" in name:  # kwh yukarida yakalandi; bu saf Wh
        return s * (1.0 / hours), "Wh/m2", "ad"
    if "w/m" in name:
        return s, "W/m2", "ad"
    vals = pd.to_numeric(s, errors="coerce").dropna()
    if len(vals) >= 24:
        p99 = float(vals.quantile(0.99))
        if 0.0 < p99 < _IRR_KWH_P99_MAX:
            return s * (1000.0 / hours), "kWh/m2", "icerik"
    return s, "W/m2", "varsayilan"


#: Zaman damgası başına birden çok satır için izin verilen politikalar.
DUPLICATE_POLICIES = ("error", "sum", "mean")


def _collapse_duplicate_timestamps(
    raw: pd.DataFrame, dst_series: pd.Series, policy: str
) -> tuple[pd.DataFrame, pd.Series]:
    """Aynı zaman damgasındaki satırları tek satıra indirger.

    "sum": güç ve enerji TOPLANIR (cihaz → santral), ölçümler ortalanır.
    "mean": hepsi ortalanır (eski örtük davranış; artık yalnız açıkça).
    Tamamı NaN olan bir zaman damgası NaN kalır (min_count=1) — 0 uydurulmaz.
    """
    if policy == "sum":
        sum_cols = [c for c in ("power_raw", "energy_raw") if c in raw.columns]
        mean_cols = [c for c in raw.columns if c not in sum_cols]
        parts = []
        if sum_cols:
            parts.append(raw[sum_cols].groupby(level=0).sum(min_count=1))
        if mean_cols:
            parts.append(raw[mean_cols].groupby(level=0).mean())
        raw = pd.concat(parts, axis=1)[list(raw.columns)]
    else:  # "mean"
        raw = raw.groupby(level=0).mean()
    return raw, dst_series.groupby(level=0).max()


def transform_to_canonical(
    df: pd.DataFrame,
    mapping: ColumnMapping,
    capacity_kwp: float,
    source_timezone: str,
    decimal: str = ".",
    duplicate_policy: str = "error",
    damga_tipi: str = "aralik_basi",
    simdi=None,
) -> tuple[pd.DataFrame, TransformSpec, pd.Series]:
    """Eşlenmiş ham frame'i kanonik saatlik UTC frame'e dönüştürür.

    Kanonik kolonlar: power_kw (+ opsiyonel energy_kwh, poa_global,
    t_air, t_module, wind_speed, ghi). Index: saatlik, UTC, tz-aware.

    Args:
        duplicate_policy: Zaman damgası başına birden çok satır varsa
            (cihaz/invertör bazlı dosya) ne yapılacağı. "error" (varsayılan):
            durur ve kullanıcıya sorar — hiçbir aşama sessiz karar vermez.
            "sum": güç/enerji toplanır (santral toplamı). "mean": ortalanır.

    Returns:
        (canonical_df, TransformSpec, dst_flag_hourly)

    Raises:
        ValueError: duplicate_policy="error" iken çift zaman damgası varsa.

    Not: Bu fonksiyon satır SİLMEZ; çevrilemeyenler NaN kalır ve
    doğrulama aşaması bayraklar. Tek istisna zamanı çözülemeyen
    satırlardır (index'siz satır var olamaz).

    Sıra ÖNEMLİDİR (20 Eyl 2026, Bulgu 1): cihaz satırları önce santral
    serisine birleştirilir, birim ve kümülatif tespiti ONDAN SONRA yapılır.
    Eskiden 22 invertörlü bir dosya resample'da sessizce ORTALANIYOR,
    santral 23x küçük çıkıyor, iç içe geçmiş sayaçlar kümülatif tespitini
    bozuyor ve tepe/kapasite oranı birimi yanlış seçtiriyordu — sıfır uyarıyla.
    """
    if duplicate_policy not in DUPLICATE_POLICIES:
        raise ValueError(
            f"duplicate_policy {duplicate_policy!r} tanınmıyor; "
            f"seçenekler: {DUPLICATE_POLICIES}"
        )

    if len(df) == 0:   # Paket 5 (D11-02): yalnız başlık satırı — eskiden aşağıda IndexError/KeyError → 500
        raise OlcumSatiriYokError("bos", "Dosyada ölçüm satırı yok: yalnız başlık satırı var. Ölçüm satırlarını içeren dosyayı yükleyin.")
    utc_index, dst_flag = parse_timestamps(df[mapping.timestamp], source_timezone)
    if not utc_index.notna().any():
        _ornek = next((str(v).strip() for v in df[mapping.timestamp] if str(v).strip() and str(v).strip().lower() != "nan"), "")
        raise OlcumSatiriYokError("zaman", (
            f"Zaman sütunundaki («{mapping.timestamp}») hiçbir değer tarih ve saat olarak okunamadı"
            + (f" (örnek: «{_ornek[:40]}»)" if _ornek else "")
            + ". Sütun eşlemesini ve tarih biçimini kontrol edin (örnek: 2026-06-30 14:00 ya da 30.06.2026 14:00)."))
    # v2.599 (F4-D): kaynak damgası aralık SONU ise bir adım geri alınır — arşivde her satır aralık başıdır; künyeye kaynağın konvansiyonu yazılır
    from pvquant.zaman import DAMGA_TIPLERI, saat_damgasi_araliga
    if damga_tipi not in DAMGA_TIPLERI:
        raise ValueError(f"damga_tipi {damga_tipi!r} tanımsız (izinli: {', '.join(DAMGA_TIPLERI)})")
    if damga_tipi == "aralik_sonu" and df.attrs.get("damga_duzeltme") != "saat-1":   # v2.607: hour-ending dosya pipeline'da zaten saat−1 çevrildi; ikinci kaydırma yok
        _adim = detect_timestep_minutes(pd.DatetimeIndex(utc_index.dropna().unique()).sort_values())
        utc_index = saat_damgasi_araliga(utc_index, "aralik_sonu", _adim)
    # Paket 6 (F-15): ölçüm zamanı yükleme anından İLERİDE olan satır ölçüm olamaz (tahmin/program satırı ya da yanlış saat dilimi/tarih
    # biçimi). Aralık başına çevrildikten SONRA kıyaslanır (saat sonu etiketli kaynakta bir adım geri alınmış hâli). İçinde bulunulan saat
    # (başı ≤ şimdi) ileri tarihli DEĞİLDİR. Bu satırlar seriye alınmaz, sayılır ve karnede söylenir; hiçbiri kalmazsa yükleme durur.
    _simdi = pd.Timestamp(simdi) if simdi is not None else pd.Timestamp.now(tz="UTC")
    _simdi = _simdi.tz_localize("UTC") if _simdi.tzinfo is None else _simdi.tz_convert("UTC")
    _ileri = utc_index.notna() & (utc_index > _simdi)
    n_ileri = int(_ileri.sum())
    if n_ileri:
        if n_ileri == int(utc_index.notna().sum()):
            raise OlcumSatiriYokError("gelecek", ileri_tarihli_metni(n_ileri, tumu=True))
        utc_index = utc_index.where(~_ileri)
    opt_map = {
        "poa_global": mapping.poa_irradiance,
        "t_air": mapping.temp_ambient,
        "t_module": mapping.temp_module,
        "wind_speed": mapping.wind_speed,
        "ghi": mapping.ghi,
    }
    spec = TransformSpec(source_timezone=source_timezone,
                         duplicate_policy=duplicate_policy,
                         kaynak_damga_tipi=(df.attrs.get("kaynak_damga_tipi") or damga_tipi),
                         damga_duzeltme=(df.attrs.get("damga_duzeltme") or ("adim_geri" if damga_tipi == "aralik_sonu" else None)))

    # --- 1. Ham sayısal seriler: henüz birim/kümülatif kararı YOK ---
    raw = pd.DataFrame(index=utc_index)
    if mapping.power is not None:
        raw["power_raw"] = coerce_numeric(df[mapping.power], decimal).values
    if mapping.energy is not None:
        raw["energy_raw"] = coerce_numeric(df[mapping.energy], decimal).values
    for canon, src in opt_map.items():
        if src is not None:
            raw[canon] = coerce_numeric(df[src], decimal).values
    # T4.5-B (D06-04): ölçüm hücresi BOŞ mu, yoksa dolu ama sayıya çevrilemiyor mu — ikisi de NaN olur ama aynı şey değildir. Boş hücre
    # «o saat için veri yok» (eksik), bozuk metin «okunamayan değer»dir. Güç sütunu varsa ona, yoksa enerji sütununa bakılır.
    _olcum_kol = mapping.power if mapping.power is not None else mapping.energy
    if _olcum_kol is not None:
        _ham = df[_olcum_kol]
        raw["_olcum_dolu"] = (~(_ham.isna() | _ham.astype(str).str.strip().eq(""))).astype(float).values
    dst_series = pd.Series(dst_flag.values, index=utc_index)

    # Zamanı çözülemeyen satırlar index'lenemez → düş (rapora yazılır); v2.599: DST yok-saat satırları ayrıca sayılır
    valid_time = raw.index.notna()
    spec.dst_yok_saat_satiri = int((dst_series.values & ~valid_time).sum())
    spec.ileri_tarihli_satir = n_ileri
    spec.zamani_okunamayan_satir = int((~valid_time).sum()) - spec.dst_yok_saat_satiri - n_ileri   # Paket 5 (D06-05): düşen satır sayılır, karnede söylenir
    _metin = df[mapping.timestamp].astype(str).str.strip()
    spec.dilim_ekli_satir = int(_metin.str.contains(_DILIM_EKI).fillna(False).sum())
    spec.dilimsiz_satir = int((~_metin.str.contains(_DILIM_EKI).fillna(False) & _metin.ne("") & _metin.str.lower().ne("nan")).sum())
    raw = raw[valid_time].sort_index(kind="stable")
    dst_series = dst_series[valid_time].sort_index(kind="stable")

    # --- 2. Zaman damgası başına birden çok satır? (cihaz/invertör bazlı) ---
    n_rows, n_ts = len(raw), raw.index.nunique()
    spec.rows_per_timestamp = round(n_rows / n_ts, 3) if n_ts else 1.0
    if n_rows > n_ts:
        if duplicate_policy == "error":
            # v2.363: tipli hata — API 422 + panel "Topla/Ortala" seçimi bu
            # alanlardan beslenir. v2.373: mükerrerler birebir kopya mı ölçülür
            # (yalnız mükerrer damgalar üzerinde, ucuz) — öneri ona göre değişir.
            cift = raw.index.duplicated(keep=False)
            kopya = bool(cift.any() and raw[cift].drop(columns=["_olcum_dolu"], errors="ignore").groupby(level=0).nunique().max().max() <= 1)   # T4.5-B: yardımcı sütun kopya ölçümüne girmez
            raise DuplicateTimestampsError(
                rows=n_rows, timestamps=n_ts, ratio=spec.rows_per_timestamp,
                identical=kopya)
        raw, dst_series = _collapse_duplicate_timestamps(raw, dst_series, duplicate_policy)

    # --- 3. Güç kaynağı: artık SANTRAL düzeyinde seri ---
    work = pd.DataFrame(index=raw.index)
    if "power_raw" in raw.columns:
        unit, birim_kaynak = detect_power_unit(
            raw["power_raw"], capacity_kwp, mapping.power, return_source=True)
        work["power_kw"] = raw["power_raw"] * _UNIT_FACTORS[unit]
        spec.power_unit = unit
        spec.power_unit_source = birim_kaynak
        if "energy_raw" in raw.columns:
            e_raw = raw["energy_raw"] * _enerji_birim(raw["energy_raw"],
                                                      capacity_kwp, mapping.energy, spec)
            # Kümülatif tespiti güç varken de kayda geçer (denetim izi)
            if _is_cumulative_energy(e_raw, mapping.energy):
                spec.energy_cumulative = True
                work["energy_kwh"] = e_raw.diff().clip(lower=0)
            else:
                work["energy_kwh"] = e_raw
    else:
        # Yalnız enerji var: kümülatif mi kontrol et
        energy_raw = raw["energy_raw"] * _enerji_birim(raw["energy_raw"],
                                                       capacity_kwp, mapping.energy, spec)
        if _is_cumulative_energy(energy_raw, mapping.energy):
            spec.energy_cumulative = True
            interval_energy = energy_raw.diff().clip(lower=0)   # ömür sayacı → aralık
        else:
            interval_energy = energy_raw
        work["energy_kwh"] = interval_energy
        step_min = detect_timestep_minutes(raw.index)
        work["power_kw"] = energy_to_power_kw(interval_energy, step_min)
        spec.energy_to_power = True
        spec.power_unit = "kW"

    for canon in opt_map:
        if canon in raw.columns:
            s = raw[canon]
            # --- 14 Tem 2026: isinim birim normalizasyonu (B1) ---
            if canon in ("poa_global", "ghi"):
                _step_irr = detect_timestep_minutes(raw.index)
                s, _iu, _isrc = normalize_irradiance_wm2(s, mapping.poa_irradiance
                                                         if canon == "poa_global" else mapping.ghi,
                                                         _step_irr)
                if canon == "poa_global":
                    spec.irradiance_unit = _iu
                    spec.irradiance_unit_source = _isrc
            work[canon] = s

    # --- 4. Saatliğe indirgeme — KAYNAK adımı kaybolmasın (Bulgu 2) ---
    source_step = detect_timestep_minutes(work.index)
    spec.source_timestep_minutes = source_step
    spec.timestep_minutes = source_step
    if source_step < 60:
        # v2.573 (Faz 1 F1-B): saatin kaç dakikası ölçümle kaplı — örnek sayısı × kaynak adımı (en çok 60). Önceden 4 dilimden
        # 1'i olan saat de 'valid' kalıyor, hiç örneği olmayan saatte enerji 0 yazılıyordu (toplam min_count'suz); ikisi de
        # ölçülmüş gibi görünüyordu. Şimdi kapsama kayda geçer, boş saatin enerjisi NaN kalır (validate → v2.598'den beri 'eksik').
        n_ornek = work["power_kw"].resample("1h").count()
        n_satir = work["power_kw"].resample("1h").size()   # v2.598: NaN dâhil kaynak satırı sayısı — boş saat (0) ↔ okunamayan (>0) ayrımı
        e_ornek = work["energy_kwh"].resample("1h").count() if "energy_kwh" in work.columns else None
        agg = {c: "mean" for c in work.columns}
        if "energy_kwh" in work.columns:
            agg["energy_kwh"] = "sum"           # enerji TOPLANIR
        work = work.resample("1h").agg(agg)     # güç/ölçümler ORTALANIR
        if e_ornek is not None:
            work.loc[e_ornek.reindex(work.index).fillna(0) == 0, "energy_kwh"] = float("nan")   # boş saat 0 değil, bilinmiyor
        work["kapsama_dk"] = (n_ornek.reindex(work.index).fillna(0) * source_step).clip(upper=60).where(n_ornek.reindex(work.index).fillna(0) > 0)
        if "_olcum_dolu" in raw.columns:   # T4.5-B (D06-04): yalnız ölçüm hücresi DOLU kaynak satırları sayılır — hepsi boş hücreli saat «eksik»tir
            n_satir = (raw["_olcum_dolu"] > 0).astype(int).resample("1h").sum()
        work["n_kaynak_satir"] = n_satir.reindex(work.index).fillna(0).astype(int)
        dst_series = dst_series.resample("1h").max().fillna(False)
        spec.timestep_minutes = 60
    elif source_step < 1440:
        work["kapsama_dk"] = work["power_kw"].notna().map({True: 60.0, False: float("nan")})   # saatlik kaynak: satır varsa tam saat
        if "_olcum_dolu" in raw.columns:   # T4.5-B (D06-04): saatlik kaynakta boş güç hücresi «eksik», bozuk metin «okunamayan» (önceden ikisi de okunamayan)
            work["n_kaynak_satir"] = (raw["_olcum_dolu"].reindex(work.index).fillna(0) > 0).astype(int)
    # günlük özet (≥1440 dk): kapsama tanımsız, kolon yok

    return work, spec, dst_series.astype(bool)