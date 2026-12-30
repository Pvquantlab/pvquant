"""İzleyici kopyaları — karma uçlarda finansal tutarın (TL) yanıttan düşülmesi (karar R4, 29.12.2026; takip: kalan izleyici TL yüzeyleri).

Karma uç: teknik veriyle birlikte tutar da taşıyan, bu yüzden izleyiciye KAPATILAMAYAN uç (ekran onsuz çalışmaz). Kural `/genel-bakis`
(genel_bakis_service.tl_gizle) ile aynıdır:

- Önbelleğe her zaman TAM gövde yazılır ve oradan tam gövde okunur; düşüm önbellekten SONRA, rota içinde yapılır.
- Buradaki her işlev YENİ sözlük döndürür; girdi (önbellekteki, bütün rollerce paylaşılan gövde) DEĞİŞMEZ.
- Yalnız tutar alanları düşer (TL, TL/MWh, TL'den türeyen karşılaştırma); kWh / MWh, oran, saat, tarih ve nitelik etiketleri kalır.
- Düşülen kopya `tl_gizli: True` taşır; istemci tutarın yerine neden cümlesini bununla değil rolle (lib/rol.tlGorur) çizer, işaret sınama ve
  dış tüketici içindir.

Kimin TL gördüğü burada KARAR VERİLMEZ: tek kaynak `pvquant.yetki` (API'de `deps.tl_gorur`). Hesap yok, veritabanı yok."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

TL_GIZLI = "tl_gizli"


def _sozluk(v: Any) -> bool:
    return isinstance(v, dict)


def _bosalt(d: dict, *alanlar: str) -> dict:
    """`d`nin kopyası; verilen alanlardan VAR OLANLAR None olur (olmayan alan eklenmez: yanıt biçimi genişlemez)."""
    return {**d, **{a: None for a in alanlar if a in d}}


def kayip_ayrisimi(govde: Any) -> Any:
    """`/kayip-ayrisimi` — nedene göre kayıp: saat ve kWh kalır; satır ve toplam TL karşılığı düşer. Fiyat bilgisi (tarife türü etiketi) tutar
    taşımaz ama yalnız TL karşılığını açıklar: o da düşer."""
    if not _sozluk(govde):
        return govde
    y = _bosalt(govde, "toplam_kayip_tl", "fiyat", "fiyatsiz_saat")
    if isinstance(govde.get("satirlar"), list):
        y["satirlar"] = [_bosalt(s, "kayip_tl") if _sozluk(s) else s for s in govde["satirlar"]]
    return {**y, TL_GIZLI: True}


def kullanilabilirlik(govde: Any) -> Any:
    """`/kullanilabilirlik` — teknik oranlar ve sözleşme açığının puan / kWh karşılığı kalır; açığın TL karşılığı ve birim fiyat düşer."""
    if not _sozluk(govde):
        return govde
    y = dict(govde)
    if _sozluk(govde.get("sozlesme")):
        y["sozlesme"] = _bosalt(govde["sozlesme"], "acik_tl", "fiyat_tl_mwh", "fiyat_kaynak")
    return {**y, TL_GIZLI: True}


def kirlenme(govde: Any) -> Any:
    """`/kirlenme` — kirlenme göstergesi ve kayıp tahmininin kWh / yüzde karşılığı kalır; kaybın TL karşılığı ve temizlik maliyeti
    karşılaştırması (maliyet, «karşılıyor mu», geri ödeme günü — üçü de TL'den türer) düşer."""
    if not _sozluk(govde):
        return govde
    y = dict(govde)
    if _sozluk(govde.get("kayip")):
        y["kayip"] = _bosalt(govde["kayip"], "son30_kayip_tl", "temizlik", "temizlik_neden")
    return {**y, TL_GIZLI: True}


def sayac(govde: Any) -> Any:
    """`/sayac` — veri gelişi, eksik saat, SCADA ↔ sayaç farkı ve SCADA durumu kalır; Karar 14909 varsayımsal bedel tutarları (kalem, toplam,
    askı toplamları) ve dayandıkları aylık sistem kullanım bedeli (gösterge ve ayar alanı) düşer. Kalemin hangi madde olduğu ve katı kalır."""
    if not _sozluk(govde):
        return govde
    y = dict(govde)
    sc = govde.get("scada")
    if _sozluk(sc):
        s2 = _bosalt(sc, "bedel_tl_ay", "toplam_tl", "toplam_aski_tl", "toplam_aski_disi_tl")
        if isinstance(sc.get("kalemler"), list):
            s2["kalemler"] = [_bosalt(k, "tutar_tl") if _sozluk(k) else k for k in sc["kalemler"]]
        y["scada"] = s2
    if _sozluk(govde.get("ayar")):
        y["ayar"] = _bosalt(govde["ayar"], "sistem_kullanim_bedeli_tl_ay")
    return {**y, TL_GIZLI: True}


def gelir_blogu(govde: Any) -> Any:
    """`/bankable` ve `/p-degerleri` — yıllık beklenti ve P-değerleri (kWh) kalır; `gelir` bloğu (tarife TL/MWh, P50 / P90 gelir TL) düşer.
    İKİSİ de düşmelidir: Aylık'taki gelir cümlesi önce `/p-degerleri` yanıtını, yoksa `/bankable` kaydını okur (çapraz denetim EK-1)."""
    if not _sozluk(govde):
        return govde
    return {**{k: v for k, v in govde.items() if k != "gelir"}, TL_GIZLI: True}


TARIFE_ACIK_ALANLAR = ("tip", "rejim", "tesis_tipi", "yerli_katki", "baz_yili")   # tutar taşımayan yapılandırma: tür, YEKDEM rejimi / tesis türü, yerli katkı VAR MI, eskalasyon baz yılı


def tarife(govde: Any) -> Any:
    """`/tarife` — izleyici tarifenin TÜRÜNÜ ve tutar taşımayan yapılandırmasını (`TARIFE_ACIK_ALANLAR`) görür; fiyatları, primleri, kuru,
    katsayıları ve eskalasyon oranını görmez. Açık liste: tarifeye yeni bir alan eklenirse izleyiciye KENDİLİĞİNDEN açılmaz. Tarife tanımlı
    değilse yanıt aynıdır (`tarife: None`)."""
    if not _sozluk(govde):
        return govde
    t = govde.get("tarife")
    return {**govde, "tarife": ({k: t[k] for k in TARIFE_ACIK_ALANLAR if k in t} if _sozluk(t) else None), TL_GIZLI: True}


# ---- portföy (F2 / F3 uçları): tutarlar gövdede iç içe ve çok sayıda; ad kuralıyla düşülür ----
# Tutar anahtarı = adı «_tl» ya da «_tl_mwh» ile biten HER anahtar + adı kuralı tutmayan tutar taşıyıcıları (aşağıdaki küme). Değer None olur,
# anahtar kalır (yanıt biçimi aynı). Yeni bir tutar alanı «_tl» ile adlandırıldıkça kendiliğinden kapsanır.
PORTFOY_TUTAR_ANAHTARLARI = frozenset({
    "tl",                # kpi.dengesizlik.tl
    "h_disi_uye",        # bakislar.saat_kumesi.h_disi_uye {üye: TL}
    "kupst_uevcb",       # uye_detay{}.kupst_uevcb {UEVÇB: TL}
    "santral_tl",        # {santral: TL}
    "tutarlar", "kesin_tutarlar",   # on_hesap.{tutarlar, kesin_tutarlar}
    "oran_tl_mwh", "aralik_tl",     # maruziyet.{oran_tl_mwh, aralik_tl} (ikincisi kurala da uyar; açıkça)
    "kazanc_pct",        # netleşme kazancının TL oranı
    "params_json",       # üye santralın ayarları: tarife fiyatı ve öteki tutarlı ayarlar buradan okunur
})
_PORTFOY_OGE_LISTELERI = ("eylemler", "oneriler")   # öğe listeleri: tutarı METNİNDE taşıyan öğe listeden çıkar
_PORTFOY_TUTARLI_OGE_KODLARI = ("maruziyet",)       # «… tahmini uzlaştırma etkisi yaklaşık X … Y TL» (ext/platform/portfoy_oneri)
PORTFOY_TAMAMI_TUTAR_KAYIT_TURLERI = ("finans", "kapanis")   # sonuç arşivinde gövdesinin tamamı tutar olan kayıt türleri


def _portfoy_tutar_anahtari(k: Any) -> bool:
    return isinstance(k, str) and (k.endswith("_tl") or k.endswith("_tl_mwh") or k in PORTFOY_TUTAR_ANAHTARLARI)


def _portfoy(obj: Any, ust: Any = None) -> Any:
    if isinstance(obj, list):
        return [_portfoy(x, ust) for x in obj if not (ust in _PORTFOY_OGE_LISTELERI and _sozluk(x) and x.get("kod") in _PORTFOY_TUTARLI_OGE_KODLARI)]
    if _sozluk(obj):
        return {k: (None if _portfoy_tutar_anahtari(k) else _portfoy(v, k)) for k, v in obj.items()}
    return obj


def portfoy(govde: Any) -> Any:
    """Portföy uçlarının izleyici kopyası: her derinlikte tutar anahtarlarının değeri None; `eylemler` / `oneriler` listesinden tutarı metninde
    taşıyan öğe çıkar. Program, sapma, üretim, MWh, saat, eşik, pay yüzdesi, kural ve nitelik alanları aynen. Girdi değişmez."""
    y = _portfoy(govde)
    return {**y, TL_GIZLI: True} if _sozluk(y) else y


def portfoy_program(govde: Any) -> Any:
    """`/portfoyler/{id}/program` — senaryoların beklenen maliyeti ve yayılımı düşer; maliyet SIRALAMASI (`tercih`) ve yön duyarlılığı
    (`duyarlilik`) da tutardan türediği için boşalır. Senaryo listesi ve santral programları (MWh) kalır: KGÜP taslağı bunlardan açılır."""
    y = portfoy(govde)
    return _bosalt(y, "tercih", "duyarlilik") if _sozluk(y) else y


def portfoy_gecmis_kaydi(govde: Any) -> Any:
    """`/portfoyler/{id}/gecmis/{kayit}` — sonuç arşivi: gövdesinin tamamı tutar olan türlerde (`finans`, `kapanis`) `sonuc` boşalır; kaydın
    kimliği (tür, dönem, hesap zamanı) kalır. Öteki türlerde `portfoy` kuralı."""
    if _sozluk(govde) and govde.get("tur") in PORTFOY_TAMAMI_TUTAR_KAYIT_TURLERI:
        return {**_portfoy({k: v for k, v in govde.items() if k != "sonuc"}), "sonuc": None, TL_GIZLI: True}
    return portfoy(govde)


def eak(govde: Any) -> Any:
    """`/eak` (işletme ayarları; Santralim formunu ön doldurur) — bir temizlik işleminin bedeli (`temizlik_maliyeti_tl`) yanıttan ÇIKAR; EAK,
    KÜPST ayarları, sözleşme eşiği, bütçe (kWh), referans PR ve son temizlik TARİHİ aynen (çapraz denetim O-1: `/kirlenme` karşılaştırması
    kapanmışken aynı tutar bu uçtan okunuyordu)."""
    if not _sozluk(govde):
        return govde
    return {**{k: v for k, v in govde.items() if k != "temizlik_maliyeti_tl"}, TL_GIZLI: True}


def uygula(tl_gorur: bool, govde: Any, dusur: Callable[[Any], Any]) -> Any:
    """Rota yardımcısı: TL gören role gövde AYNEN (önbellekteki nesne), görmeyene `dusur`un kopyası."""
    return govde if tl_gorur else dusur(govde)
