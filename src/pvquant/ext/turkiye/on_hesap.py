"""K-1 (P6-20261222-V2, M4b) — «Ön hesap — kurum teyidi bekliyor»: teyitsiz 2027 enerji dengesizlik tutarının (EDT) SUNUM ve KULLANIM kuralı. SAF.

Karar (kullanıcı, 22.12.2026): 1.1.2027 sonrası teslim saatlerinde dengesizlik FORMÜLÜ teyitsizdir (bkz. `kurallar.BELIRSIZ_2027_GEREKCE`); bu saatlerde
mevcut sayısal yöntem (2026 formülü) korunur ama sonuç yalnız ÖN HESAPTIR:
  • gösterime zaten uygun yüzeylerde tutarın yanında `ETIKET` yazılır; API ve yapılandırılmış çıktıda makinece okunur durum, formül dayanağı ve dönem bulunur;
  • kesin toplam, kapanış, rapor toplamı, fatura, kesin üye payı ve uyarı eşiği olarak KULLANILMAZ; türetilen tutar da kesinleşmez;
  • etiket yeni erişim sağlamaz; engelli TL görünümü açılmaz; eksik değer 0 yapılmaz.
Bu modül formül SEÇMEZ ve hesap YAPMAZ: hangi saatin ön hesap olduğunu kural motorunun `belirsiz_2027` bayrağından okur (tek doğruluk kaynağı; DSG eşiği ayrı
kuraldır ve teyitlidir — Karar 15046). İki formül adayının karşılaştırması üretimden ayrık, yalıtılmış bir modüldedir (M5); buradan çağrılmaz ve adı burada anılmaz."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from pvquant.ext.turkiye import kurallar as kr

ETIKET = "Ön hesap — kurum teyidi bekliyor"
DURUM = "on_hesap"                       # makinece okunur durum değeri
KOD = "edt_2027_teyitsiz"                # durumun nedeni (tek neden: 2027 dengesizlik formülü teyitsiz)
SURUM = "k1-1"                           # K-1 sunum sözleşmesinin sürümü — sonuç meta'sında `k1`; bu damgayı taşımayan 2027 kaydı etiketsiz sayılır
KOD_BILESEN = "dengesizlik_on_hesap"     # FEM'de 2027 saatlerinin EDT'sini taşıyan, TOPLANMAYAN bileşenin kodu
AD_BILESEN = f"Enerji dengesizlik tutarı, 2027 saatleri ({ETIKET})"
NOT_KULLANIM = ("Ön hesap: 1.1.2027 sonrası saatlerde dengesizlik formülü için kurum teyidi bekleniyor; tutar 2026 formülüyle hesaplandı. "
                "Kesin toplam, kapanış, rapor toplamı, fatura, kesin üye payı ve uyarı eşiği olarak kullanılmaz.")
NOT_TOPLAM = "Toplam, 2027 saatlerinin enerji dengesizlik tutarını içermez (ön hesap; kurum teyidi bekliyor) — bu toplam kesin değildir."
# Saatlik çerçevede (dengesizlik.saatlik çıktısı) EDT formülünden TÜREYEN sütunlar: ön hesap saatinde kesin hesaba girmez
EDT_SUTUNLARI = ("edt_neg", "edt_poz", "edt_net", "pozitif_gelir", "negatif_gider", "gerceklesen_gelir", "dengesizlik_maliyeti", "toplam_maliyet")
ON_EK = "_on_hesap"                      # ayrılan sütunların eki (ör. `edt_net_on_hesap`)


def gun_on_hesap_mi(gun: date) -> bool:
    """Teslim günü için dengesizlik formülü teyitsiz mi (kural motoru bayrağı)."""
    return bool(kr.kural(gun).belirsiz_2027)


def formul_dayanagi(gun: date) -> str:
    """Ön hesapta UYGULANAN formülün dayanağı (kural motorunun o gün için döndürdüğü EDT dayanağı) + teyit durumu."""
    return f"2026 dengesizlik formülü 2027 saatlerine uygulandı (kurum teyidi bekleniyor). Uygulanan formülün dayanağı: {kr.kural(gun).edt.dayanak}"


def donem_araligi(bas: date, bit_haric: date) -> tuple[date, date] | None:
    """[bas, bit) dönemi içinde formülü teyitsiz İLK ve SON teslim günü (ikisi de dâhil); yoksa None. Yalnız ilgili alt dönem işaretlenir (ON-04)."""
    if bit_haric <= bas:
        return None
    ilk = None; g = bas
    while g < bit_haric:
        if gun_on_hesap_mi(g):
            ilk = g; break
        g += timedelta(days=1)
    if ilk is None:
        return None
    son = bit_haric - timedelta(days=1)
    while son > ilk and not gun_on_hesap_mi(son):
        son -= timedelta(days=1)
    return ilk, son


def durum(ilk: date, son: date, saat: int | None = None, **ek) -> dict:
    """Makinece okunur ön hesap durumu. `donem.bas`/`donem.bit` teslim günleridir (ikisi de DÂHİL). `ek`: yüzeye özgü alanlar (tutarlar vb.)."""
    return {"durum": DURUM, "kod": KOD, "etiket": ETIKET, "surum": SURUM, "kesin_kullanim": False, "belirsiz_2027": True,
            "formul_dayanagi": formul_dayanagi(ilk), "donem": {"bas": ilk.isoformat(), "bit": son.isoformat()}, "saat": (int(saat) if saat is not None else None),
            "kullanim_notu": NOT_KULLANIM, **ek}


def donem_durumu(bas: date, bit_haric: date, saat: int | None = None, **ek) -> dict | None:
    a = donem_araligi(bas, bit_haric)
    return durum(a[0], a[1], saat, **ek) if a else None


def maske(pv: pd.DataFrame | None) -> pd.Series:
    """Saatlik çerçevede ön hesap saatleri (kural motorunun `belirsiz_2027` sütunu). Sütun yoksa ya da çerçeve boşsa hepsi False."""
    if pv is None or len(pv) == 0 or "belirsiz_2027" not in pv.columns:
        return pd.Series(False, index=(pv.index if pv is not None else None), dtype=bool)
    return pv["belirsiz_2027"].fillna(False).astype(bool)


def cerceve_durumu(pv: pd.DataFrame | None, **ek) -> dict | None:
    """Saatlik çerçevede 2027 teslim saati varsa makinece okunur durum (dönem = o saatlerin ilk/son günü; saat ve teyitli saat sayısı); yoksa None."""
    m = maske(pv)
    if pv is None or len(pv) == 0 or not bool(m.any()):
        return None
    ilk, son = _aralik(pd.DatetimeIndex(pv.index[m.values]))
    return durum(ilk, son, int(m.sum()), kesin_saat=int((~m).sum()), **ek)


NOT_GOSTERIM = (f"Dönem 2027 teslim saati içeriyor: bu saatlerin enerji dengesizlik tutarları «{ETIKET}» niteliğindedir (2026 formülüyle); "
                "kesin hesaba, kapanışa, rapor toplamına ve faturaya girmez.")


def _aralik(idx: pd.DatetimeIndex, tz: str = kr.IST) -> tuple[date, date]:
    yerel = idx.tz_convert(tz) if idx.tz is not None else idx.tz_localize("UTC").tz_convert(tz)
    return yerel.min().date(), yerel.max().date()


def ayir(pv: pd.DataFrame | None) -> tuple[pd.DataFrame | None, dict | None]:
    """Saatlik çerçeveyi KESİN hesap için ayırır. Ön hesap saatlerinde EDT'den türeyen sütunlar (`EDT_SUTUNLARI`) `<ad>_on_hesap` sütununa taşınır ve asıl
    sütunda NaN bırakılır (0 DEĞİL): çağıran bu saatleri «hesaba girmedi» sayar — toplam kısmi/eksik olur, kesinleşmez. KÜPST, fiyat, miktar ve `durum`
    sütunlarına dokunulmaz (KÜPST bu kararın konusu değildir). `on_hesap` (bool) sütunu eklenir. Ön hesap saati yoksa çerçeve AYNEN döner (kopya yok), durum None.
    Döner: (çerçeve, durum sözlüğü | None) — durumda saat sayısı, alt dönem ve ön hesap EDT tutarları (ham toplam; EDTA/EDTB ayrımını çağıran yapar)."""
    m = maske(pv)
    if pv is None or not bool(m.any()):
        return pv, None
    x = pv.copy()
    for s in EDT_SUTUNLARI:
        if s in x.columns:
            x[s + ON_EK] = x[s].where(m)
            x[s] = x[s].where(~m)
    x["on_hesap"] = m.values
    hesapli = m & pv["edt_net"].notna() if "edt_net" in pv.columns else m
    ilk, son = _aralik(pv.index[m.values])
    return x, durum(ilk, son, int(m.sum()), hesaplanan_saat=int(hesapli.sum()))


def kesin_engeli(sonuc: dict | None) -> str | None:
    """Sonuç ön hesap taşıyorsa KESİN kullanımı (kapanış, kesin pay, rapor toplamı, uyarı eşiği) engelleyen neden metni; taşımıyorsa None.
    Sunucu tarafı kapı: çağıran kesin yazma/kullanma öncesi bunu sorar; doğrudan istek de aynı kapıdan geçer."""
    if not isinstance(sonuc, dict):
        return None
    d = sonuc.get("on_hesap") or (sonuc.get("meta") or {}).get("on_hesap")
    if isinstance(d, dict) and d.get("durum") == DURUM:
        dn = d.get("donem") or {}
        return f"{ETIKET}: {dn.get('bas')}–{dn.get('bit')} teslim günlerinin enerji dengesizlik tutarı teyitsiz formülle hesaplandı; kesin kayıt/kullanım yapılmaz."
    return None


def etiketsiz_2027_kaydi(sonuc: dict | None) -> bool:
    """Kayıtlı (önbellekten okunan) sonuç 2027 teslim günü içeriyor ama K-1 damgası taşımıyor mu — öyleyse etiketsiz teyitsiz tutar içerebilir; SERVİS EDİLMEZ
    (ON-06: çağıran yeniden hesaplar). Dönemi okunamayan ya da 2027 öncesi biten kayıt etkilenmez."""
    if not isinstance(sonuc, dict):
        return False
    dn = sonuc.get("donem") or {}
    try:
        bas = date.fromisoformat(str(dn.get("bas"))[:10]); bit = date.fromisoformat(str(dn.get("bit"))[:10])
    except ValueError:
        return False
    if donem_araligi(bas, bit) is None:
        return False
    return (sonuc.get("meta") or {}).get("k1") != SURUM
