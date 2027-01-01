"""M5 (P6-20261222-V2) — 1.1.2027 sonrası enerji dengesizlik tutarı (EDT) için İKİ FORMÜL ADAYININ yalıtılmış karşılaştırması.

BU MODÜL ÜRETİM YOLUNDA DEĞİLDİR. `kural()`, `birim_fiyatlar()`, `saatlik()`, servisler, zamanlanmış işler ve API bu modülü
içe aktarmaz (tests/test_edt_2027_karsilastirma.py kaynak ağacında denetler). Hiçbir ortam değişkeni, santral ayarı ya da
tarih bu modülü varsayılan hesap yapmaz; modül yalnız standart kütüphaneyi kullanır, ayar/veritabanı/ağ okumaz.

Adaylar (ikisi de TEYİTSİZ; hiçbiri 2027 için «doğrulandı» değildir):
  edt_2026_devam — 2026 formülü 2027'de de sürer:
      P(−) = maks(NPTF; SMF_N) ≥ AFL ise AFL × 1,05 × (1+k); değilse maks(V; NPTF; SMF_N) × (1+k)
      P(+) = min(NPTF; SMF_P) < V ise −B × (1+l); değilse min(NPTF; SMF_P) × (1−l)
  edt_2027_metin — taban/tavan dalları okunmaz:
      P(−) = maks(NPTF; SMF_N) × (1+k)        P(+) = min(NPTF; SMF_P) × (1−l)
k ve l sistem yönüne bağlıdır (Karar 14030; 2027'de sürdüğü bir YORUMDUR). İşaret: artı = alacak, eksi = borç.
Sistem yönü ya da fiyat eksikse saat HESAPLANMAZ, eksik listesine girer; 0 yazılmaz.
İki aday arasındaki fark yalnız «fark»tır; olumlu ya da olumsuz bir sonuç olarak adlandırılmaz."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Iterable, Mapping

ADAY_DEVAM = "edt_2026_devam"
ADAY_METIN = "edt_2027_metin"
ADAYLAR = (ADAY_DEVAM, ADAY_METIN)
DURUM = "kurum teyidi bekliyor"
YONLER = ("acik", "fazla", "dengede")
NOT_FARK = "İki teyitsiz formül adayının farkıdır; olumlu ya da olumsuz bir sonuç olarak adlandırılmaz. Hiçbir aday kesin sonuç olarak kullanılamaz."


@dataclass(frozen=True)
class Parametreler:
    """Karşılaştırma girdisi olan sabitler (çağıran değiştirebilir; ortamdan ya da ayardan OKUNMAZ)."""
    V: Decimal = Decimal("100")        # taban fiyat (yalnız edt_2026_devam okur)
    B: Decimal = Decimal("100")        # pozitif dengesizlik taban bedeli (yalnız edt_2026_devam okur)
    AFL: Decimal = Decimal("7500")     # azami fiyat limiti, 1.1.2027'den GÖP (Karar 15201; yalnız edt_2026_devam okur)
    k_acik: Decimal = Decimal("0.06"); l_acik: Decimal = Decimal("0.03")
    k_fazla: Decimal = Decimal("0.03"); l_fazla: Decimal = Decimal("0.06")
    k_dengede: Decimal = Decimal("0.03"); l_dengede: Decimal = Decimal("0.03")

    def kl(self, yon: str) -> tuple[Decimal, Decimal]:
        return getattr(self, f"k_{yon}"), getattr(self, f"l_{yon}")


def _d(v: Any) -> Decimal | None:
    """Sayıyı Decimal'e çevirir; yok/NaN/sonsuz → None (0 UYDURULMAZ)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        d = v if isinstance(v, Decimal) else Decimal(str(v))
    except Exception:
        return None
    return d if d.is_finite() else None


def _tl(d: Decimal) -> float:
    return float(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def birim_fiyatlar(aday: str, nptf: Decimal, smf_n: Decimal, smf_p: Decimal, yon: str, prm: Parametreler) -> tuple[Decimal, Decimal]:
    """(P(−), P(+)) TL/MWh — adayın formülüyle. Girdiler doğrulanmış (yön geçerli, fiyatlar sonlu) kabul edilir."""
    if aday not in ADAYLAR:
        raise ValueError(f"bilinmeyen aday: {aday!r}")
    k, l = prm.kl(yon)
    ust = max(nptf, smf_n); alt = min(nptf, smf_p)
    if aday == ADAY_METIN:
        return ust * (1 + k), alt * (1 - l)
    p_neg = prm.AFL * Decimal("1.05") * (1 + k) if ust >= prm.AFL else max(prm.V, ust) * (1 + k)
    p_poz = -prm.B * (1 + l) if alt < prm.V else alt * (1 - l)
    return p_neg, p_poz


def _tutar(edm: Decimal, p_neg: Decimal, p_poz: Decimal) -> Decimal:
    """EDM < 0 (eksik üretim/fazla çekiş): borç = EDM × P(−); EDM > 0: EDM × P(+) (P(+) eksi ise borç); EDM = 0: 0."""
    if edm < 0:
        return edm * p_neg
    if edm > 0:
        return edm * p_poz
    return Decimal("0")


def _eksik_nedeni(s: Mapping[str, Any]) -> tuple[str | None, dict]:
    yon = s.get("yon")
    edm = _d(s.get("edm", s.get("edm_mwh"))); nptf = _d(s.get("nptf"))
    ortak = _d(s.get("smf"))
    smf_n = _d(s.get("smf_n")) if s.get("smf_n") is not None else ortak
    smf_p = _d(s.get("smf_p")) if s.get("smf_p") is not None else ortak
    if yon not in YONLER:
        return "sistem yönü yok", {}
    if edm is None:
        return "dengesizlik miktarı yok", {}
    if nptf is None or smf_n is None or smf_p is None:
        return "fiyat yok", {}
    return None, {"edm": edm, "nptf": nptf, "smf_n": smf_n, "smf_p": smf_p, "yon": yon}


def karsilastir(saatler: Iterable[Mapping[str, Any]], *, parametreler: Parametreler | None = None) -> dict:
    """İki adayı aynı saatlerde hesaplar. saat: {id, edm (MWh; artı = fazla), nptf, smf ya da smf_n+smf_p, yon}.
    Dönüş: durum «kurum teyidi bekliyor», kesin False; adayların alacak/borç/net toplamı (borç artı sayı), saatlik iki sonuç ve fark,
    ayrışan saatler, hesaplanamayan (eksik) saatler. Eksik saat toplamlara girmez ve 0 sayılmaz."""
    prm = parametreler or Parametreler()
    saatlik: list[dict] = []; eksik: list[dict] = []
    top = {a: {"alacak": Decimal("0"), "borc": Decimal("0")} for a in ADAYLAR}
    for i, s in enumerate(saatler):
        kimlik = s.get("id", i)
        neden, g = _eksik_nedeni(s)
        if neden:
            eksik.append({"id": kimlik, "neden": neden})
            continue
        sonuc = {}
        for a in ADAYLAR:
            p_neg, p_poz = birim_fiyatlar(a, g["nptf"], g["smf_n"], g["smf_p"], g["yon"], prm)
            t = _tutar(g["edm"], p_neg, p_poz)
            sonuc[a] = t
            top[a]["alacak" if t > 0 else "borc"] += abs(t)
        fark = sonuc[ADAY_METIN] - sonuc[ADAY_DEVAM]
        saatlik.append({"id": kimlik, "edm_mwh": float(g["edm"]), "yon": g["yon"],
                        ADAY_DEVAM + "_tl": _tl(sonuc[ADAY_DEVAM]), ADAY_METIN + "_tl": _tl(sonuc[ADAY_METIN]),
                        "fark_tl": _tl(fark), "ayrisir": _tl(fark) != 0.0})
    adaylar = {a: {"alacak_tl": _tl(top[a]["alacak"]), "borc_tl": _tl(top[a]["borc"]), "net_tl": _tl(top[a]["alacak"] - top[a]["borc"]),
                   "durum": DURUM, "kesin": False} for a in ADAYLAR}
    ayrisan = [x["id"] for x in saatlik if x["ayrisir"]]
    return {"durum": DURUM, "kesin": False, "kesin_aday": None, "adaylar": adaylar, "saatlik": saatlik,
            "fark_net_tl": _tl((top[ADAY_METIN]["alacak"] - top[ADAY_METIN]["borc"]) - (top[ADAY_DEVAM]["alacak"] - top[ADAY_DEVAM]["borc"])),
            "fark_tanimi": f"{ADAY_METIN} − {ADAY_DEVAM}", "fark_notu": NOT_FARK,
            "ayrisan_saat": len(ayrisan), "ayrisan": ayrisan, "hesaplanan_saat": len(saatlik),
            "eksik_saat": len(eksik), "eksik": eksik}
