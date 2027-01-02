"""Paket 7 (T-02, T-10, F-06) — yerel günün TAHMİN KAPSAMI: tek ortak yardımcı.

Sorun: günlük toplam, var olan satırların toplamıdır; eksik gündüz saati toplamda görünmez. Gece saatlerinin 0 kW satırı
varken gündüzü hiç olmayan gün «0 kWh» okunur ve gerçek sıfır üretim günüyle ayırt edilemez. Ayrımı yapan tek ölçü
geçerli gündüz saati sayısıdır.

Kural (özet, portföy, genel bakış, rapor, dış bildirim ve tahmin ucu AYNI işlevi kullanır):
  - Gündüz saati = saat ORTASINDA güneş merkezi geometrik ufkun üstünde olan saat. Güneş konumu ürünün var olan
    hesabıdır (`ext.kaynak.ortak.gunes_konumu`, saat ortası); gün, santralın zaman dilimindeki takvim günüdür.
  - Geçerli saat = koşuda satırı olan ve değeri boş olmayan saat (arşive boş değer yazılmaz; eksik saat satırsızdır).
  - tam      : beklenen gündüz saatlerinin hepsi geçerli → toplam sayıdır; değerler sıfırsa 0 kWh gerçek değerdir.
  - kismi    : bir bölümü geçerli → toplam yalnız var olan saatlerin toplamıdır, geçerli/beklenen sayısıyla birlikte sunulur.
  - veri_yok : hiçbir gündüz saati geçerli değil → toplam BOŞ (None); gece satırlarının 0'ı sonuç sayılmaz.
  - neden    : «ufuk» = eksik gündüz saatlerinin hepsi koşunun ilk satırından önce ya da son satırından sonra (koşu o
               saatleri hiç kapsamıyor: öngörü ufku tam takvim günü değildir); «eksik» = koşunun kapsadığı aralıkta boşluk.
Koordinat yoksa gündüz belirlenemez; o zaman günün BÜTÜN takvim saatleri beklenir (en sıkı okuma; eksik gizlenmez).
Eşik seçilmez: sınıflar sayımın kendisidir. Saf işlev; veritabanı, ağ ve saat okumaz.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

TAM, KISMI, VERI_YOK = "tam", "kismi", "veri_yok"
NEDEN_EKSIK, NEDEN_UFUK = "eksik", "ufuk"


@dataclass(frozen=True)
class GunKapsami:
    gun: str                       # yerel gün (ISO)
    kapsam: str                    # tam | kismi | veri_yok
    gecerli_gunduz_saat: int
    beklenen_gunduz_saat: int
    saat: int                      # günün geçerli satır sayısı (gece dâhil)
    takvim_saat: int               # günün takvim uzunluğu (23 / 24 / 25)
    toplam_kwh: float | None       # veri_yok → None; aksi hâlde var olan saatlerin toplamı (yuvarlanmaz)
    neden: str | None              # tam → None; eksik | ufuk

    @property
    def tam(self) -> bool:
        return self.kapsam == TAM

    @property
    def tam_takvim_gunu(self) -> bool:
        """Günün BÜTÜN takvim saatleri geçerli (rapor kuralı: kısmi uç gün bir gün değildir)."""
        return self.saat == self.takvim_saat

    @property
    def aciklama(self) -> str:
        """Müşteri diliyle tek satır; tam günde boş."""
        if self.kapsam == TAM:
            return ""
        oran = f"{self.gecerli_gunduz_saat}/{self.beklenen_gunduz_saat}"
        if self.kapsam == KISMI:
            return (f"tahmin günün {oran} gündüz saatini kapsıyor" if self.neden == NEDEN_UFUK
                    else f"kısmi: {oran} gündüz saati")
        return ("tahmin bu günü kapsamıyor" if self.neden == NEDEN_UFUK
                else "gündüz saatleri için tahmin yok (hava verisi eksik)")

    def sozluk(self) -> dict:
        return {"gun": self.gun, "kapsam": self.kapsam, "gecerli_gunduz_saat": self.gecerli_gunduz_saat,
                "beklenen_gunduz_saat": self.beklenen_gunduz_saat, "saat": self.saat, "takvim_saat": self.takvim_saat,
                "neden": self.neden, "aciklama": self.aciklama}


def _sayi(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


@lru_cache(maxsize=512)
def _gun_saatleri(tz: str, ilk: dt.date, son: dt.date, lat: float | None, lon: float | None) -> dict:
    """{gün: (takvim saatleri [UTC ns], gündüz saatleri [UTC ns])} — aralığın bütün günleri için TEK güneş konumu çağrısı."""
    bas = pd.Timestamp(ilk).tz_localize(tz, ambiguous=False, nonexistent="shift_forward")
    bit = (pd.Timestamp(son) + pd.Timedelta(days=1)).tz_localize(tz, ambiguous=False, nonexistent="shift_forward")
    ix = pd.date_range(bas.tz_convert("UTC"), bit.tz_convert("UTC"), freq="h", inclusive="left")
    if lat is None or lon is None:
        gunduz = [True] * len(ix)
    else:
        from pvquant.ext.kaynak.ortak import gunes_konumu
        gunduz = list(gunes_konumu(ix, lat, lon)["elevation"].values > 0.0)
    ns = ix.as_unit("ns").asi8
    yerel = ix.tz_convert(tz).date
    out: dict = {}
    for n, g, gd in zip(ns, yerel, gunduz):
        t, d = out.setdefault(g, ([], []))
        t.append(int(n))
        if gd:
            d.append(int(n))
    for g, (t, d) in out.items():
        out[g] = (tuple(t), tuple(d) if d else tuple(t))   # kutup gecesi: gündüz yok → takvim saatleri beklenir
    return out


def _utc_dizin(index) -> pd.DatetimeIndex:
    ix = pd.DatetimeIndex(index)
    return ix.tz_localize("UTC") if ix.tz is None else ix.tz_convert("UTC")


def gun_kapsami(df: pd.DataFrame | None, tz: str, lat=None, lon=None, kolon: str = "p50_kw",
                gunler=None) -> dict[dt.date, GunKapsami]:
    """Saatlik koşu çerçevesi (UTC dizinli; `kolon` kW) → {yerel gün: GunKapsami}.
    Koşunun ilk ve son satırı arasındaki BÜTÜN yerel günler döner (hiç satırı olmayan ara gün kaybolmaz); `gunler`
    verilirse o günler de eklenir (koşunun kapsamadığı gün: veri_yok / ufuk)."""
    lat, lon = _sayi(lat), _sayi(lon)
    lat = None if lat is None or lon is None else round(lat, 4)
    lon = None if lat is None else round(lon, 4)
    istenen = sorted({pd.Timestamp(g).date() for g in (gunler or [])})
    seri = None
    if df is not None and len(df) and kolon in df.columns:
        seri = pd.Series(pd.to_numeric(df[kolon], errors="coerce").values, index=_utc_dizin(df.index))
        seri = seri[seri.notna()]
        seri = seri[~seri.index.duplicated(keep="last")].sort_index()
    if seri is None or not len(seri):
        if not istenen:
            return {}
        saatler = _gun_saatleri(tz, istenen[0], istenen[-1], lat, lon)
        return {g: GunKapsami(g.isoformat(), VERI_YOK, 0, len(saatler[g][1]), 0, len(saatler[g][0]), None, NEDEN_UFUK) for g in istenen}
    ns = seri.index.as_unit("ns").asi8
    var = set(int(n) for n in ns)
    ilk_ns, son_ns = int(ns[0]), int(ns[-1])
    yerel = seri.index.tz_convert(tz).date
    grup = seri.groupby(yerel)
    toplamlar, sayilar = grup.sum(), grup.size()          # toplam = günün var olan BÜTÜN satırları (gece dâhil; tam günde eski toplamla aynı)
    ilk_gun, son_gun = yerel[0], yerel[-1]
    saatler = _gun_saatleri(tz, min([ilk_gun] + istenen), max([son_gun] + istenen), lat, lon)
    hedef = set(istenen) | {g for g in saatler if ilk_gun <= g <= son_gun}
    out: dict[dt.date, GunKapsami] = {}
    for g in sorted(hedef):
        takvim, gunduz = saatler[g]
        gecerli = sum(1 for n in gunduz if n in var)
        n_satir = int(sayilar.get(g, 0))
        if gecerli == len(gunduz):
            kapsam, neden = TAM, None
        else:
            kapsam = KISMI if gecerli else VERI_YOK
            ufukta_eksik = any(n not in var and ilk_ns <= n <= son_ns for n in gunduz)
            neden = NEDEN_EKSIK if ufukta_eksik else NEDEN_UFUK
        toplam = None if kapsam == VERI_YOK else float(toplamlar.get(g, 0.0))
        out[g] = GunKapsami(g.isoformat(), kapsam, gecerli, len(gunduz), n_satir, len(takvim), toplam, neden)
    return out


def ortak_kapsam(index, tz: str, koordinatlar) -> dict[dt.date, GunKapsami]:
    """Birden çok santralın ORTAK saat kümesinin (portföy tahmini: bütün üyelerde satırı olan saatler) gün kapsamı.
    Her üye kendi koordinatıyla sayılır; günün kapsamı üyelerin EN KÖTÜSÜDÜR (bir üyede bile gündüz saati eksikse gün tam değildir).
    `koordinatlar`: (lat, lon) çiftleri; boşsa gündüz belirlenemez ve bütün takvim saatleri beklenir. Toplam taşınmaz (None değil 0.0 anlamsızdır):
    dönen kayıtların `toplam_kwh` alanı kullanılmaz."""
    ix = _utc_dizin(index) if index is not None else pd.DatetimeIndex([], tz="UTC")
    if not len(ix):
        return {}
    df = pd.DataFrame({"_": 1.0}, index=ix)
    sira = {VERI_YOK: 0, KISMI: 1, TAM: 2}
    out: dict[dt.date, GunKapsami] = {}
    for lat, lon in (list(koordinatlar) or [(None, None)]):
        for g, k in gun_kapsami(df, tz, lat, lon, kolon="_").items():
            e = out.get(g)
            if e is None or (sira[k.kapsam], k.gecerli_gunduz_saat - k.beklenen_gunduz_saat) < (sira[e.kapsam], e.gecerli_gunduz_saat - e.beklenen_gunduz_saat):
                out[g] = k
    return out


def kapsam_ozeti(kapsamlar) -> dict:
    """Bir gün kümesinin sayımı: {gun, tam, kismi, veri_yok}. Toplamın «tam» sunulup sunulamayacağını söyler."""
    k = list(kapsamlar)
    return {"gun": len(k), "tam": sum(1 for x in k if x.kapsam == TAM), "kismi": sum(1 for x in k if x.kapsam == KISMI),
            "veri_yok": sum(1 for x in k if x.kapsam == VERI_YOK)}


def birlesik_kapsam(durumlar) -> str | None:
    """Birden çok santralın aynı gün kapsamı → toplamın kapsamı: biri bile yoksa None (toplam yazılmaz),
    biri kısmi ise «kismi», hepsi tam ise «tam». Boş küme → None."""
    d = list(durumlar)
    if not d or any(x is None or x == VERI_YOK for x in d):
        return None
    return KISMI if any(x == KISMI for x in d) else TAM
