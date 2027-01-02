"""Ingestion katmanı — çekirdek veri yapıları.

Akışın her aşaması bu yapılar üzerinden konuşur:

    ham dosya → FileFormat (algılama) → ColumnMapping (eşleme)
             → TransformSpec (dönüştürme) → QualityReport (doğrulama)
             → IngestionResult (SCADAData + rapor + şablon)

Tasarım ilkesi: hiçbir aşama sessiz karar vermez. Her otomatik tespit
bu yapılarda kayda geçer, kullanıcıya gösterilir ve onaydan sonra
uygulanır. Şüpheli satırlar silinmez, bayraklanır.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional

import pandas as pd


class RowFlag(str, Enum):
    """Satır düzeyi kalite bayrakları. VALID dışındakiler eğitime girmez."""

    VALID = "valid"
    NEGATIVE_POWER = "negative_power"        # güç < 0
    NIGHT_PRODUCTION = "night_production"    # gece saatinde üretim > 0 (tz hatası işareti!)
    OVER_CAPACITY = "over_capacity"          # kurulu gücün belirgin üstünde
    FROZEN_VALUE = "frozen_value"            # aynı değer saatlerce tekrar (iletişim arızası)
    DUPLICATE_TIME = "duplicate_time"        # tekrarlanan timestamp
    DST_AMBIGUOUS = "dst_ambiguous"          # yaz saati geçişinde belirsiz/eksik saat
    UNPARSEABLE = "unparseable"              # sayıya/tarihe çevrilemedi
    DAILY_SUMMARY = "gunluk_ozet"            # v2.367: kaynak adımı ≥1 gün — saatlik karneye girmez
    PARTIAL_HOUR = "partial_hour"            # v2.573 (Faz 1 F1-B): saatin 45 dakikasından azı ölçülü — geçerli üretim serisine girmez
    EKSIK = "eksik"                          # v2.598 (Faz 4 F4-C): kaynakta o saat için satır yok (boş saat) — 'unparseable' değil
    SIFIR_GUNDUZ = "sifir_gunduz"            # v2.598: gündüz, ışınım var (>200 W/m²), güç 0 — beklenmeyen sıfır üretim (şüpheli)


@dataclass
class FileFormat:
    """Aşama 1 çıktısı: dosyanın fiziksel formatı.

    Tüm alanlar otomatik tespit edilir ama kullanıcı/şablon override
    edebilir. `confidence` alanları UI'da 'emin değilim, kontrol et'
    uyarısı göstermek içindir.
    """

    encoding: str = "utf-8"
    delimiter: str = ","
    decimal: str = "."
    header_row: int = 0            # 0-tabanlı; FusionSolar'da 3-5 olabilir
    sheet_name: Optional[str] = None  # Excel ise
    n_preview_rows: int = 0
    confidence: float = 1.0        # 0-1; sezgisellerin kendine güveni

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ColumnMapping:
    """Aşama 2 çıktısı: dosya kolonları → kanonik alanlar.

    Kanonik alanlar SCADAData ile birebir aynıdır. `power_unit` ve
    `energy_column` ayrımı Aşama 3'te dönüşümü belirler.
    """

    timestamp: str
    power: Optional[str] = None       # anlık güç kolonu (varsa)
    energy: Optional[str] = None      # aralık enerjisi kolonu (varsa)
    poa_irradiance: Optional[str] = None
    temp_ambient: Optional[str] = None
    temp_module: Optional[str] = None
    wind_speed: Optional[str] = None
    ghi: Optional[str] = None         # saha GHI ölçümü (hibrit kalibrasyonda altın değerinde)

    #: Otomatik önerinin alan bazında güveni: {"power": 0.95, ...}
    confidence: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def has_power_source(self) -> bool:
        return self.power is not None or self.energy is not None


@dataclass
class TransformSpec:
    """Aşama 3 çıktısı: uygulanacak dönüşümler.

    Attributes:
        source_timezone: Dosyadaki zamanların dilimi (IANA). "UTC" veya
            santralin yerel dilimi. None ise kullanıcıya sorulmalıdır.
        power_unit: "kW" | "MW" | "W". Otomatik tespit kurulu güce göre.
        timestep_minutes: Kaynak verinin zaman adımı.
        energy_to_power: Enerji kolonundan güç türetildi mi?
        energy_cumulative: Kaynak enerji kolonu kümülatif (ömür) sayaç
            mıydı? True ise diff alınarak aralık enerjisine çevrildi
            (SolarEdge Etotal, Enphase whLifetime deseni).
        duplicate_policy: Zaman damgası başına birden çok satır (cihaz/
            invertör bazlı dosya) nasıl birleştirildi: "error" (varsayılan —
            sessiz karar yok, kullanıcıya sorulur), "sum" (güç/enerji toplanır,
            ölçümler ortalanır = santral toplamı), "mean" (hepsi ortalanır).
        rows_per_timestamp: Kaynakta zaman damgası başına ortalama satır.
            1.0 = santral düzeyi; 22.0 = 22 invertörlü dosya.
        source_timestep_minutes: KAYNAK verinin adımı. `timestep_minutes`
            saatliğe indirgeme sonrası ÇIKTI adımıdır (60'a ezilir); kaynak
            adımı burada korunur.
    """

    source_timezone: Optional[str] = None
    power_unit: str = "kW"
    #: v2.371: birim nereden bilindi — "ad" (kolon adı), "oran" (tepe/kapasite
    #: sezgisi) ya da "varsayilan". Oran sezgisi karneye uyarı düşürür.
    power_unit_source: str = "varsayilan"
    #: v2.375 (bulgu 25): ENERJİ birimi de tespit edilir — 'production_mwh'
    #: adındaki kolon kWh sanılıp koca santrali 1000× küçültüyordu.
    energy_unit: str = "kWh"
    energy_unit_source: str = "varsayilan"
    # --- isinim birim karari (B1): W/m2'ye nasil normalize edildi? ---
    irradiance_unit: Optional[str] = None          # "kWh/m2"|"Wh/m2"|"W/m2"
    irradiance_unit_source: Optional[str] = None   # "ad"|"icerik"|"varsayilan"
    timestep_minutes: int = 60
    energy_to_power: bool = False
    energy_cumulative: bool = False
    # --- 20 Eyl 2026: cihaz bazlı satırlar (Bulgu 1) ve kaynak adımı (Bulgu 2) ---
    duplicate_policy: str = "error"                # "error"|"sum"|"mean"
    rows_per_timestamp: float = 1.0
    # --- v2.599 (Faz 4 F4-D zaman sözleşmesi): kaynak damgasının anlamı ve uygulanan düzeltme ---
    kaynak_damga_tipi: str = "aralik_basi"         # "aralik_basi"|"aralik_sonu"|"anlik" — kaynağın konvansiyonu (çıktı daima aralık başı)
    damga_duzeltme: str | None = None              # "saat-1" (hour-ending 1–24), "adim_geri" (aralık sonu → başı), "24:00→ertesi gün" …
    dst_yok_saat_satiri: int = 0                   # yaz saati ileri alınırken var olmayan yerel saate düşen (seriye alınmayan) satır sayısı
    # --- Paket 5 (D06-01, D06-05): damganın kendi dilim eki ve zamanı okunamayan satırlar ---
    zamani_okunamayan_satir: int = 0               # zamanı tarih/saat olarak çözülemediği için seriye alınamayan satır sayısı
    dilim_ekli_satir: int = 0                      # damgası kendi saat dilimini taşıyan (Z, +03:00) satır: dosya dilimi seçimi yerine ek kullanıldı
    dilimsiz_satir: int = 0                        # eki olmayan satır: dosya/santral saat dilimiyle çözüldü
    ileri_tarihli_satir: int = 0                   # Paket 6 (F-15): ölçüm zamanı yükleme anından ileride olan (seriye alınmayan) satır sayısı
    source_timestep_minutes: Optional[int] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class QualityReport:
    """Aşama 4 çıktısı: kullanıcıya gösterilecek kalite karnesi.

    Satır sayıları bayrak bazında tutulur; `flags` serisi satır düzeyi
    detayı taşır (index = timestamp).
    """

    n_rows_read: int = 0
    n_rows_valid: int = 0
    flag_counts: dict[str, int] = field(default_factory=dict)
    gap_hours: int = 0
    gap_periods: list[tuple[str, str]] = field(default_factory=list)  # (başlangıç, bitiş) ISO
    coverage_start: Optional[str] = None
    coverage_end: Optional[str] = None
    warnings: list[str] = field(default_factory=list)

    @property
    def valid_fraction(self) -> float:
        return self.n_rows_valid / self.n_rows_read if self.n_rows_read else 0.0

    def to_dict(self) -> dict:
        return asdict(self)

    def summary_tr(self) -> str:
        """Kullanıcıya gösterilecek tek paragraflık Türkçe özet."""
        parts = [
            f"{self.n_rows_read:,} satır okundu, {self.n_rows_valid:,} geçerli "
            f"(%{100 * self.valid_fraction:.1f})."
        ]
        if self.gap_hours:
            parts.append(f"{self.gap_hours} saatlik boşluk var.")
        for flag, n in sorted(self.flag_counts.items(), key=lambda kv: -kv[1]):
            if flag != RowFlag.VALID.value and n > 0:
                label = {
                    "negative_power": "negatif güç",
                    "night_production": "gece üretimi (saat dilimi hatası olabilir!)",
                    "gunluk_ozet": "günlük özet — aylık toplamlara girer, saatlik karneye girmez",
                    "over_capacity": "kapasite üstü değer",
                    "frozen_value": "donmuş değer (iletişim arızası olabilir)",
                    "duplicate_time": "tekrarlanan zaman damgası",
                    "dst_ambiguous": "yaz saati geçişi belirsizliği",
                    "unparseable": "okunamayan satır",
                    "partial_hour": "kısmi saat (45 dakikadan az ölçüm)",
                    "eksik": "boş saat (kaynakta kayıt yok)",
                    "sifir_gunduz": "gündüz ışınım varken sıfır üretim (şüpheli)",
                }.get(flag, flag)
                parts.append(f"{n} satır: {label}.")
        parts.extend(self.warnings)
        return " ".join(parts)


@dataclass
class IngestionResult:
    """Nihai çıktı: normalize veri + tüm karar izleri.

    Attributes:
        data: Saatlik, UTC, kanonik kolonlu DataFrame. Kolonlar:
            power_kw (zorunlu) + varsa energy_kwh, poa_global, t_air,
            t_module, wind_speed, ghi + flag (RowFlag değeri).
        file_format / mapping / transform: Uygulanan kararların kaydı;
            şablon olarak saklanır, denetim izi (audit trail) sağlar.
        report: Kalite karnesi.
    """

    data: pd.DataFrame
    file_format: FileFormat
    mapping: ColumnMapping
    transform: TransformSpec
    report: QualityReport

    def to_clean_frame(self) -> pd.DataFrame:
        """Yalnızca VALID satırları, flag kolonu olmadan döner.

        Kalibrasyon ve hibrit eğitimi bu frame'i kullanır; models_v2
        HistoricalData.data doğrudan bunu kabul eder (timestamp kolonu
        reset_index ile eklenir).
        """
        clean = self.data[self.data["flag"] == RowFlag.VALID.value].drop(columns=["flag"])
        clean = clean.rename_axis("timestamp")   # index adı kaynaktan miras kalabilir
        return clean.reset_index()

    def to_template(self) -> dict:
        """Bu ingestion'ın kararlarını yeniden kullanılabilir şablon yapar."""
        return {
            "file_format": self.file_format.to_dict(),
            "mapping": self.mapping.to_dict(),
            "transform": self.transform.to_dict(),
        }