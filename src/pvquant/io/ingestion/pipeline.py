"""Ingestion orkestrasyonu: iki fazlı akış (preview → commit).

UI sihirbazının arka ucu tam olarak bu iki fonksiyondur:

  preview_file(path, plant)
      → algılama + eşleme önerisi + ilk satırların önizlemesi.
        HİÇBİR ŞEY kaydedilmez; kullanıcıya onay ekranı beslenir.
        Otomatik eşleme başarısız olursa MappingFailedError fırlatır
        (kolonlar + örnek satırlar ile) → UI manuel eşleme kurar.

  ingest_file(path, plant, ... onaylanmış kararlar ...)
      → dönüştürme + doğrulama + IngestionResult.
        Sonuç kullanıcıya kalite karnesiyle gösterilir; kullanıcı
        onaylarsa result.to_clean_frame() kalibrasyona gider ve
        result.to_template() şablon olarak saklanır.

Self-healing prensibi (Fable 5, Temmuz 2026):
  İlk format tespiti eşlemeyi çalıştırmazsa pipeline pes etmez —
  başlık satırlarını 0-10 arası ve CSV'de alternatif ayraçları
  tarayıp eşlemeyi başarılı kılan varyantı bulur. "Doğru başlık,
  eşlemeyi çalıştıran satırdır" en güçlü sinyaldir.

Hiçbir şey tutmazsa MappingFailedError fırlatılır — ölü uç yerine
yapılandırılmış istisna, UI kırmızı kutu yerine manuel eşleme kurar.

MappingFailedError'da initial_fmt ile okunmuş kolonlar dönülür
(son denenen değil), çünkü detection'ın ilk çıkarımı en makul olan;
manuel eşleme kullanıcının anlayabileceği gerçek kolon adlarını
göstermeli.
"""
from __future__ import annotations


from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import re

import pandas as pd

from .contracts import (
    ColumnMapping, FileFormat, IngestionResult, TransformSpec,
)
from .detection import DELIMITER_CANDIDATES, _ad_disi_satir_mi, detect_file_format
from .mapping import suggest_mapping
from .templates import TemplateStore
from .transform import (
    OlcumSatiriYokError,  # Paket 5 (D11-02): boş dosya hatası buradan da dışa açılır
    ileri_tarihli_metni,
    parse_timestamps,
    transform_to_canonical,
)
from .validate import validate


class MappingFailedError(Exception):
    """Otomatik kolon eşleme başarısız oldu.

    UI bunu yakalayıp manuel eşleme ekranı kurar. Ham hata metni
    yerine yapılandırılmış bilgi taşır:

    Attributes:
        columns: Dosyada bulunan tüm kolonlar (initial detection'a göre)
        sample_rows: İlk ~10 satır (kullanıcıya gösterilecek)
        file_format: Denenmiş initial format (kullanıcı düzeltebilir)
        original_error: Sözlük eşlemesinin ham ValueError'ı
    """

    def __init__(
        self,
        columns: list[str],
        sample_rows: pd.DataFrame,
        file_format: FileFormat,
        original_error: Exception,
    ):
        self.columns = columns
        self.sample_rows = sample_rows
        self.file_format = file_format
        self.original_error = original_error
        super().__init__(
            f"Otomatik kolon eşleme başarısız. Kolonlar: {columns}. "
            f"Manuel eşleme gerekli."
        )


@dataclass
class IngestionPreview:
    """Onay ekranını besleyen paket."""

    file_format: FileFormat
    mapping: ColumnMapping
    unmapped_columns: list[str]
    sample_rows: pd.DataFrame          # ilk ~10 satır, ham haliyle
    matched_template: Optional[str] = None
    notes: list[str] = field(default_factory=list)


_TARIH_YALIN = re.compile(r"^\s*(?P<tarih>\d{1,4}[-/.]\d{1,2}[-/.]\d{2,4})(?:[ T]00:00(?::00(?:\.0+)?)?)?\s*$")
_SAAT_ADLARI = {"hour", "saat", "hr", "he", "hour ending", "hour_ending"}
# Paket 5 (D11-01): saat sütunu «09:00» / «9:00:00» biçiminde de gelir (Türkçe dışa aktarımların yaygın biçimi: Tarih;Saat;Aktif Güç).
_SAAT_DAKIKA = re.compile(r"^(?P<saat>\d{1,2}):(?P<dakika>\d{2})(?::(?P<saniye>\d{2})(?:\.0+)?)?$")
_SAAT_METIN_ADLARI = {"time", "zaman", "local time", "yerel saat", "saat dilimi"}   # yalnız SS:DD metniyle kabul (sayıyla değil)


def _saat_adi(ad) -> str:
    """Sütun adının yalın hâli: küçük harf, alt çizgi → boşluk, parantez/köşeli ek atılır («Saat (TSİ)» → «saat»)."""
    return re.sub(r"\s*[\(\[].*$", "", str(ad).strip().lower().replace("i̇", "i").replace("_", " ")).strip()


def _saat_adi_mi(ad) -> bool:
    """Sütun adı gün içi saati mi anlatıyor? Ad şartı bilerek TAM eşleşmedir: «Saatlik Üretim» gibi adlar ve değerleri 0–24 arası ya da
    SS:DD olan başka sütunlar (çalışma süresi, cihaz numarası) saat sayılmaz."""
    a = _saat_adi(ad)
    return a in {x.replace("_", " ") for x in _SAAT_ADLARI} or a in _SAAT_METIN_ADLARI


def _tarih_saat_birlestir(df: pd.DataFrame) -> pd.DataFrame:
    """v2.374 (E7a, veri avcısı teslimi): `date,hour,production` deseni —
    Türk santral dosyalarının yaygın biçimi (Kıvanç 2, Edikli). Otomatik
    eşleme yalnız `date`'i alıyor, `hour` eşlenmiyordu → günün 24 saati tek
    damgaya yığılıyor, 'sum' seçilirse saatlik seri GÜNLÜK TOPLAMA dönüşüyordu.
    Salt-tarih kolonu + saat kolonu birlikte görülünce burada
    (tek boğaz: her okuma yolu) `timestamp` olarak birleştirilir; parçalar
    `…__tarih` / `…__saat` diye yeniden adlanır — izleri örnek satırlarda ve
    eşlenmeyenler listesinde görünür, sessiz değildir.

    Paket 5 (D11-01): saat sütunu sayı (0–23, 1–24) ya da SS:DD[:SS] metni olabilir. Kurallar:
      * 1–24 (ya da 01:00–24:00), 0 yok → saat SONU etiketi: aralık başına çevrilir (saat−1), künyeye yazılır (v2.599 kuralı, iki biçimde aynı).
      * 24 ile birlikte 0 da varsa 24 = ERTESİ günün 00:00'ı (tek sütunlu «…24:00» kuralıyla aynı; eski `mod(24)` aynı günün başına
        yığıyordu). O an zaten ayrı bir satırsa gün sonu BELİRSİZDİR: tahmin yürütülmez, yükleme açıklamayla durur.
      * Saati boş/okunamayan satır 00:00'a yazılmaz (eski `fillna(0)`); zamanı okunamayan satır olarak sayılır ve seriye alınmaz.
      * Saat sütunu adından belli ama değerleri okunamıyorsa ve aynı tarihte birden çok satır varsa satırlar güne YIĞILMAZ: yükleme durur.
    Karar `df.attrs` içinde taşınır; hata burada atılmaz (biçim varyantı taraması bu işlevi defalarca çağırır), `ingest_file` ve
    `preview_file` seçilen varyantta `tarih_saat_denetle` ile aynı kuralı uygular."""
    if "timestamp" in (str(c).strip().lower() for c in df.columns):
        return df
    tarih_kolonu = saat_kolonu = saat_turu = okunamayan = None
    for c in df.columns:
        ornek = df[c].dropna().astype(str).str.strip().head(30)
        if len(ornek) < 3:
            continue
        if tarih_kolonu is None and ornek.str.match(_TARIH_YALIN).mean() >= 0.9:
            tarih_kolonu = c
            continue
        if saat_kolonu is None and _saat_adi_mi(c):
            say = pd.to_numeric(ornek, errors="coerce")
            if _saat_adi(c) not in _SAAT_METIN_ADLARI and say.notna().mean() >= 0.9 and say.between(0, 24).all():
                saat_kolonu, saat_turu = c, "sayi"
            elif ornek.str.match(_SAAT_DAKIKA).mean() >= 0.9:
                saat_kolonu, saat_turu = c, "saat_dakika"
            elif okunamayan is None:
                okunamayan = c
    if tarih_kolonu is None:
        return df
    if saat_kolonu is None:
        if okunamayan is not None and df[tarih_kolonu].astype(str).str.strip().duplicated().any():
            _orn = next((str(v).strip() for v in df[okunamayan].dropna()), "")
            df.attrs["tarih_saat_hata"] = (tarih_kolonu, (
                f"Tarih («{tarih_kolonu}») ve saat («{okunamayan}») ayrı sütunlarda, ama saat sütunu okunamadı"
                + (f" (örnek: «{_orn[:20]}»)" if _orn else "")
                + ". Satırlar güne yığılmasın diye yükleme durduruldu. Saatleri 0–23, 1–24 ya da 09:00 biçiminde verin "
                  "ya da tarih ile saati tek sütunda birleştirin."))
        return df
    from .transform import _parse_datetime_robust
    df = df.copy()
    tarih = _parse_datetime_robust(df[tarih_kolonu].astype(str).str.strip().str.extract(_TARIH_YALIN)["tarih"].fillna("")).dt.normalize()
    ham = df[saat_kolonu].astype(str).str.strip()
    if saat_turu == "sayi":
        say = pd.to_numeric(df[saat_kolonu], errors="coerce")
        dakika = pd.Series(0.0, index=df.index)
        saniye = pd.Series(0.0, index=df.index)
        say = say.where(say == say.round())                       # 9,5 gibi kesirli saat tahminle yuvarlanmaz: okunamayan
    else:
        p = ham.str.extract(_SAAT_DAKIKA)
        say, dakika, saniye = (pd.to_numeric(p[k], errors="coerce") for k in ("saat", "dakika", "saniye"))
        saniye = saniye.fillna(0.0)
    gecerli = tarih.notna() & say.between(0, 24) & dakika.between(0, 59) & saniye.between(0, 59) & ~((say == 24) & ((dakika > 0) | (saniye > 0)))
    tam_saat = bool(gecerli.any() and (dakika[gecerli] == 0).all() and (saniye[gecerli] == 0).all())
    # v2.599 (F4-D): saat kolonu 1–24 ise HOUR-ENDING (aralık sonu) dosyasıdır — 24 aynı günün 00:00'ı değil, 23:00–24:00 aralığıdır.
    # Eski `mod(24)` 24'ü günün başına yığıyordu. Aralık başına çevrilir (saat−1), künyeye 'aralik_sonu' + 'saat-1' yazılır.
    hour_ending = bool(tam_saat and say[gecerli].min() >= 1 and say[gecerli].max() == 24)
    if hour_ending:
        say = say - 1
        df.attrs["kaynak_damga_tipi"] = "aralik_sonu"; df.attrs["damga_duzeltme"] = "saat-1"
    elif tam_saat and say[gecerli].min() >= 1 and say[gecerli].max() == 23:
        # v2.607: 0 da 24 de yok — 1–23 hour-ending mi (24 satırı eksik), 0 satırı eksik 0 tabanlı mı belirsiz; kaydırılmaz, raporda söylenir
        df.attrs["saat_kolonu_uyari"] = ("Saat kolonu 1–23 arası: dosyanın saat tabanı belirsiz (0 ve 24 satırı yok). 0 tabanlı sayıldı; "
                                        "kaynak aralık sonu (hour-ending) ise 'aralık sonu' damga tipiyle yeniden yükleyin.")
    elif gecerli.any() and (say[gecerli] == 24).any():
        # 24 ile 0 aynı dosyada: 24 → ertesi gün 00:00. O an zaten ayrı satırsa hangisinin doğru olduğu dosyadan bilinemez.
        ertesi = set((tarih[gecerli & (say == 24)] + pd.Timedelta(days=1)).tolist())
        sifir = set(tarih[gecerli & (say == 0) & (dakika == 0) & (saniye == 0)].tolist())
        if ertesi & sifir:
            _g = min(ertesi & sifir) - pd.Timedelta(days=1)
            df.attrs["tarih_saat_hata"] = ("timestamp", (
                f"Saat sütununda («{saat_kolonu}») gün sonu belirsiz: {_g:%d.%m.%Y} günü hem 24:00 satırı hem de ertesi günün 00:00 satırı var; "
                "ikisi aynı ana düşüyor. Dosyayı 00–23 (saat başı) ya da 01–24 (saat sonu) düzeninde verin."))
    an = tarih + pd.to_timedelta(say.where(gecerli, 0), unit="h") + pd.to_timedelta(dakika.where(gecerli, 0), unit="m") \
        + pd.to_timedelta(saniye.where(gecerli, 0), unit="s")
    bicim = "%Y-%m-%d %H:%M" if (saniye.where(gecerli, 0) == 0).all() else "%Y-%m-%d %H:%M:%S"
    birlesik = an.dt.strftime(bicim).where(gecerli, "")           # saati/tarihi okunamayan satır: zaman yok (00:00 uydurulmaz)
    df = df.rename(columns={tarih_kolonu: f"{tarih_kolonu}__tarih",
                            saat_kolonu: f"{saat_kolonu}__saat"})
    df.insert(0, "timestamp", birlesik)
    df.attrs["tarih_saat_birlesim"] = (str(tarih_kolonu), str(saat_kolonu))
    return df


def tarih_saat_denetle(raw: pd.DataFrame, zaman_kolonu: str | None) -> None:
    """Paket 5 (D11-01): ayrı tarih/saat sütunları güvenle birleştirilemediyse (belirsiz gün sonu, okunamayan saat sütunu) ve zaman
    olarak o sütun kullanılacaksa açıklamalı ValueError (API 422, sıfır yazım). Önizleme ve kayıt AYNI denetimi çağırır."""
    hata = raw.attrs.get("tarih_saat_hata")
    if hata and (zaman_kolonu is None or str(zaman_kolonu) == str(hata[0])):
        raise ValueError(hata[1])


def _read_raw(path: Path, fmt: FileFormat) -> pd.DataFrame:
    """Formata göre ham DataFrame okur (dönüşümsüz, her şey string)."""
    if path.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(path, sheet_name=fmt.sheet_name or 0,
                           header=fmt.header_row, dtype=str)
    else:
        df = pd.read_csv(
            path, encoding=fmt.encoding, delimiter=fmt.delimiter,
            header=fmt.header_row, dtype=str, skip_blank_lines=True,
        )
    return _tarih_saat_birlestir(df)


def _try_mapping_variants(
    path: Path,
    initial_fmt: FileFormat,
) -> tuple[FileFormat, pd.DataFrame, ColumnMapping, list[str], list[str]]:
    """Self-healing: eşlemeyi başarılı kılan format varyantını bulur.

    Strateji:
      1. Önce initial_fmt ile dene
      2. Excel için: header_row 0-10 arası tara
      3. CSV için: header_row 0-10 × delimiter (,;\t) arası tara
      4. En yüksek isim güveni skorlu eşlemeyi seçen varyant kazanır

    Returns:
        (uygun format, ham df, mapping, unmapped kolonlar, denemenoteları)

    Raises:
        MappingFailedError: hiçbir varyant eşlemeyi çalıştıramazsa
            (initial_fmt ile okunmuş df/kolonlarla — en makul olan)
    """
    is_excel = path.suffix.lower() in (".xlsx", ".xls")
    notes: list[str] = []
    best: Optional[tuple[float, FileFormat, pd.DataFrame, ColumnMapping, list[str]]] = None
    last_error: Optional[Exception] = None

    # İlk okuma - initial_fmt ile. Bu MappingFailedError'da kullanılacak
    # (son denenen varyant genellikle saçma olur — yanlış ayraç, çok
    # yüksek header_row. İlk deneme en makul olandır).
    initial_df: Optional[pd.DataFrame] = None
    try:
        initial_df = _read_raw(path, initial_fmt)
        initial_df.columns = [str(c).strip() for c in initial_df.columns]
    except Exception as e:
        last_error = e

    # Varyant seti oluştur (initial önce)
    variants: list[FileFormat] = [initial_fmt]
    for hr in range(0, 11):
        if is_excel:
            v = FileFormat(
                encoding=initial_fmt.encoding,
                delimiter=initial_fmt.delimiter,
                decimal=initial_fmt.decimal,
                header_row=hr,
                sheet_name=initial_fmt.sheet_name,
                confidence=max(initial_fmt.confidence - 0.1, 0.3),
            )
            if v.header_row != initial_fmt.header_row:
                variants.append(v)
        else:
            for delim in DELIMITER_CANDIDATES:
                v = FileFormat(
                    encoding=initial_fmt.encoding,
                    delimiter=delim,
                    decimal=initial_fmt.decimal,
                    header_row=hr,
                    confidence=max(initial_fmt.confidence - 0.1, 0.3),
                )
                if (v.header_row, v.delimiter) != (
                    initial_fmt.header_row, initial_fmt.delimiter
                ):
                    variants.append(v)

    for i, fmt in enumerate(variants):
        # İlk varyant için initial_df'i yeniden okumaya gerek yok
        if i == 0 and initial_df is not None:
            df = initial_df
        else:
            try:
                df = _read_raw(path, fmt)
                df.columns = [str(c).strip() for c in df.columns]
            except Exception as e:
                last_error = e
                continue
        # v2.366: birim/kanal-tipi satırı BAŞLIK DEĞİLDİR — 'kWh;kWh' başlıklı
        # varyant 'kwh' birebir eşleşmesiyle ad satırını isim güveninde
        # yenebiliyordu (SMA Sunny Explorer, T6 canlı). Böyle varyant elenir.
        if _ad_disi_satir_mi([str(c).strip().lower() for c in df.columns]):
            continue

        try:
            mapping, unmapped = suggest_mapping(df)
        except ValueError as e:
            last_error = e
            continue

        # Skor: eşlenen alanların ortalama güveni + kolon bonusu
        if mapping.confidence:
            score = (
                sum(mapping.confidence.values()) / len(mapping.confidence)
                + 0.05 * len(mapping.confidence)
            )
        else:
            score = 0.0

        if best is None or score > best[0]:
            best = (score, fmt, df, mapping, unmapped)
            if i > 0:
                notes.append(
                    f"Otomatik format düzeltme: başlık satırı "
                    f"{fmt.header_row + 1}"
                    + (f", ayraç {repr(fmt.delimiter)}" if not is_excel else "")
                )
            # Erken çıkış: çok güçlü eşleme
            if score >= 1.10:
                break

    if best is None:
        # Hiçbir varyant eşleme kuramadı → MappingFailedError.
        # BURADA: initial_df kullan (son denenen değil), çünkü initial
        # detection'ın en makul çıkarımıdır. Kullanıcı UI'da doğru
        # kolonları göreceği için manuel eşleme çalışabilir.
        if initial_df is not None:
            sample = initial_df.head(10)
            columns = list(map(str, initial_df.columns))
        else:
            sample = pd.DataFrame()
            columns = []
        raise MappingFailedError(
            columns=columns,
            sample_rows=sample,
            file_format=initial_fmt,
            original_error=last_error or ValueError("Bilinmeyen eşleme hatası"),
        )

    _, fmt, df, mapping, unmapped = best
    return fmt, df, mapping, unmapped, notes


def _ileri_tarihli_say(raw: pd.DataFrame, zaman_kolonu: str | None, source_timezone: str | None, simdi=None) -> tuple[int, int]:
    """Paket 6 (F-15): önizleme için (ileri tarihli satır, zamanı okunan satır). Kayıt yolundaki kıyasın aynısı (aralık başı varsayımıyla);
    dilim bilinmiyorsa ya da zaman çözülemezse (0, 0) — önizleme bu yüzden düşmez, asıl denetim kayıttadır."""
    if not source_timezone or not zaman_kolonu or zaman_kolonu not in raw.columns or len(raw) == 0:
        return 0, 0
    try:
        idx, _ = parse_timestamps(raw[zaman_kolonu], source_timezone)
    except Exception:   # noqa: BLE001
        return 0, 0
    s = pd.Timestamp(simdi) if simdi is not None else pd.Timestamp.now(tz="UTC")
    s = s.tz_localize("UTC") if s.tzinfo is None else s.tz_convert("UTC")
    return int((idx.notna() & (idx > s)).sum()), int(idx.notna().sum())


def preview_file(
    path: str | Path,
    template_store: TemplateStore | None = None,
    source_timezone: str | None = None,
    simdi=None,
) -> IngestionPreview:
    """Faz 1: algıla, eşle, öner — kaydetme.

    Şablon deposu verildiyse önce şablon eşleşmesi denenir; bulunan
    şablon otomatik algılamayı ezer (ama yine kullanıcı onayına gider).

    Şablon yoksa self-healing devreye girer (bkz. _try_mapping_variants).

    Raises:
        MappingFailedError: otomatik eşleme kurulamazsa
            (UI manuel eşleme ekranı kurmalı)
    """
    path = Path(path)
    fmt = detect_file_format(path)

    # 1) Şablon eşleşmesi
    if template_store is not None:
        try:
            raw_first = _read_raw(path, fmt)
            raw_first.columns = [str(c).strip() for c in raw_first.columns]
            hit = template_store.find_matching(list(raw_first.columns))
        except Exception:
            hit = None
        if hit is not None:
            matched_name, tpl = hit
            fmt, mapping, _ = TemplateStore.parse(tpl)
            raw = _read_raw(path, fmt)
            raw.columns = [str(c).strip() for c in raw.columns]
            return IngestionPreview(
                file_format=fmt, mapping=mapping, unmapped_columns=[],
                sample_rows=raw.head(10), matched_template=matched_name,
                notes=[f"'{matched_name}' şablonu otomatik eşleşti."],
            )

    # 2) Self-healing eşleme (MappingFailedError yükseltebilir)
    fmt, raw, mapping, unmapped, variant_notes = _try_mapping_variants(path, fmt)
    # Paket 5 (D11-02, D11-01): önizleme ile kayıt aynı şeyi söyler — yalnız başlık satırı olan dosya ve güvenle birleştirilemeyen
    # tarih/saat sütunları onay ekranına geçip kayıtta düşmez; burada, aynı açıklamayla durur.
    if len(raw) == 0:
        raise OlcumSatiriYokError("bos", "Dosyada ölçüm satırı yok: yalnız başlık satırı var. Ölçüm satırlarını içeren dosyayı yükleyin.")
    tarih_saat_denetle(raw, mapping.timestamp)

    # Paket 6 (F-15): ileri tarihli satır önizlemede de kayıttaki cümleyle söylenir (dilim verildiyse: API santral dilimini önerir)
    n_ileri, n_zaman = _ileri_tarihli_say(raw, mapping.timestamp, source_timezone, simdi)
    if n_ileri and n_ileri == n_zaman:
        raise OlcumSatiriYokError("gelecek", ileri_tarihli_metni(n_ileri, tumu=True))

    notes = list(variant_notes)
    if n_ileri:
        notes.append(ileri_tarihli_metni(n_ileri))
    if raw.attrs.get("tarih_saat_birlesim"):
        _t, _s = raw.attrs["tarih_saat_birlesim"]
        notes.append(f"Tarih («{_t}») ve saat («{_s}») sütunları tek zaman damgasında birleştirildi.")
    if fmt.confidence < 0.7 and not variant_notes:
        notes.append(
            "Format algılama güveni düşük — ayraç/başlık satırını kontrol edin."
        )
    low_conf = [f for f, c in mapping.confidence.items() if c < 0.6]
    if low_conf:
        notes.append(
            f"Düşük güvenli eşlemeler: {', '.join(low_conf)} — onaylayın."
        )

    return IngestionPreview(
        file_format=fmt, mapping=mapping, unmapped_columns=unmapped,
        sample_rows=raw.head(10), notes=notes,
    )


def ingest_file(
    path: str | Path,
    capacity_kwp: float,
    latitude: float,
    longitude: float,
    source_timezone: str,
    file_format: FileFormat | None = None,
    mapping: ColumnMapping | None = None,
    duplicate_policy: str = "error",
    ac_limit_kw: float | None = None,
    damga_tipi: str = "aralik_basi",
    simdi=None,
) -> IngestionResult:
    """Faz 2: onaylanmış kararlarla dönüştür + doğrula.

    Args:
        path: Ham dosya.
        capacity_kwp: DC kurulu güç (birim tespiti + kapasite kuralı).
        latitude, longitude: gece üretimi kuralı için.
        source_timezone: Dosyadaki zamanların dilimi (IANA, örn.
            "Europe/Istanbul" veya "UTC"). Sihirbazda kullanıcı seçer;
            varsayılan olarak santralin dilimi önerilir.
        file_format, mapping: Preview'dan gelen (gerekirse kullanıcı
            tarafından düzeltilmiş) kararlar. None ise otomatik
            (self-healing dahil).
        duplicate_policy: Zaman damgası başına birden çok satır varsa
            (invertör bazlı dosya): "error" durur ve sorar (varsayılan),
            "sum" santral toplamı, "mean" ortalama. Bkz. transform.
        ac_limit_kw: İnverter AC tavanı (santral kaydından, varsa) —
            donmuş-değer kuralının kırpma muafiyeti için (v2.376).

    Returns:
        IngestionResult — data, karar izleri ve kalite karnesi.

    Raises:
        MappingFailedError: file_format/mapping None ve otomatik
            eşleme kurulamazsa
        ValueError: çift zaman damgası varken duplicate_policy="error" ise
    """
    path = Path(path)

    if file_format is None or mapping is None:
        initial = detect_file_format(path)
        fmt, raw, auto_mapping, _, _ = _try_mapping_variants(path, initial)
        fmt = file_format or fmt
        mapping = mapping or auto_mapping
    else:
        fmt = file_format
        raw = _read_raw(path, fmt)
        raw.columns = [str(c).strip() for c in raw.columns]

    tarih_saat_denetle(raw, mapping.timestamp)   # Paket 5 (D11-01)
    canonical, spec, dst_flags = transform_to_canonical(
        raw, mapping,
        capacity_kwp=capacity_kwp,
        source_timezone=source_timezone,
        decimal=fmt.decimal,
        duplicate_policy=duplicate_policy,
        damga_tipi=damga_tipi,   # v2.599 (F4-D): kaynak damgası aralık sonu ise aralık başına çevrilir
        simdi=simdi,             # Paket 6 (F-15): ileri tarihli satır ölçüm değildir (None = şu an)
    )
    flagged, report = validate(
        canonical,
        capacity_kwp=capacity_kwp,
        latitude=latitude,
        longitude=longitude,
        dst_flags=dst_flags,
        source_timestep_minutes=spec.source_timestep_minutes,   # v2.367
        ac_limit_kw=ac_limit_kw,                                # v2.376
    )
    if raw.attrs.get("saat_kolonu_uyari"):   # v2.607: belirsiz saat tabanı sessiz kalmaz
        report.warnings.append(str(raw.attrs["saat_kolonu_uyari"]))
    if spec.ileri_tarihli_satir:   # Paket 6 (F-15)
        report.warnings.append(ileri_tarihli_metni(spec.ileri_tarihli_satir))
    if spec.zamani_okunamayan_satir:   # Paket 5 (D06-05): zamanı okunamayan satır sayılmadan düşmez
        report.warnings.append(
            f"{spec.zamani_okunamayan_satir} satırın zamanı tarih ve saat olarak okunamadı; bu satırlar alınmadı.")
    if spec.dilim_ekli_satir and spec.dilimsiz_satir:   # Paket 5 (D06-01): karışık dosya sessiz kalmaz
        report.warnings.append(
            f"{spec.dilim_ekli_satir} satırın zaman damgası kendi saat dilimini taşıyor (Z ya da +03:00 eki), {spec.dilimsiz_satir} satırınki taşımıyor. "
            f"Ekli satırlarda damgadaki dilim, diğerlerinde {source_timezone} kullanıldı.")
    if spec.dst_yok_saat_satiri:   # v2.599 (F4-D): yaz saati ileri alınırken var olmayan saat — tek UTC karşılığı yok, sessizce değil raporla düşer
        report.warnings.append(
            f"{spec.dst_yok_saat_satiri} satır yaz saati geçişinde var olmayan yerel saate düşüyor (ileri alma); bu satırların UTC karşılığı yok, "
            "seriye alınmadı. Dosya saat dilimi yanlış seçilmiş olabilir (kaynak sabit standart saat kullanıyorsa dilimi 'Etc/GMT-1' gibi seçin)."
        )
    # v2.371 (bulgu 21, T9 canlı): birim ORAN sezgisiyle çevrildiyse SESSİZ
    # kalmaz — kobayın şişkin kapasitesi ~2 kW'lik değerleri MW sanıp 1000×
    # çarptırdı, 319 satır 'kapasite üstü' oldu ve karne sebebini söylemedi.
    if spec.power_unit != "kW" and spec.power_unit_source == "oran":
        report.warnings.append(
            f"Güç değerleri {spec.power_unit} varsayılıp kW'a çevrildi — bu, "
            "tepe/kapasite ORANINDAN çıkarımdır (kolon adında birim yok). "
            "Birim ya da kurulu güç girişini doğrulayın.")
    # v2.375: enerji için aynı dürüstlük
    if spec.energy_unit != "kWh" and spec.energy_unit_source == "oran":
        report.warnings.append(
            f"Enerji değerleri {spec.energy_unit} varsayılıp kWh'e çevrildi — "
            "orandan çıkarım; birim ya da kurulu güç girişini doğrulayın.")
    # Cihaz bazlı satırlar birleştirildiyse bu SESSİZ kalmamalı: kullanıcı
    # santral serisinin nasıl kurulduğunu karnede görmeli (Bulgu 1).
    if spec.rows_per_timestamp > 1.0:
        report.warnings.append(
            f"Zaman damgası başına {spec.rows_per_timestamp:.1f} satır bulundu "
            f"(cihaz/invertör bazlı dosya); satırlar '{spec.duplicate_policy}' "
            "politikasıyla santral serisine birleştirildi."
        )
    return IngestionResult(
        data=flagged, file_format=fmt, mapping=mapping,
        transform=spec, report=report,
    )