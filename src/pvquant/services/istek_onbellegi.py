"""İstek kapsamlı tekilleme (07.12.2026, Faz 3 İ-6).

Bir portföy alanı isteği (Genel bakış / Netleşme / Risk ve program / Üyelik) aynı santralin aynı pencereli tahmin arşivini ve FEM girdi
paketini 2–4 kez okuyordu (profil: `tahmin_oku` 18 çağrı / 10 benzersiz, `finansal_etki_service.girdiler` 6 / 2, `dengesizlik_service._girdiler`
12 / 4). Bu modül YALNIZ açık bir `kapsam()` içinde, aynı anahtarla (kiracı + santral + pencere + seçenekler) yapılan tekrar okumaları
belleğe alır; kapsam dışında hiçbir şey önbelleklenmez. Kapsam ContextVar'dadır: istek/iş parçacığı başına ayrı, istek bitince silinir →
istekler arası taşıma, bayatlama ya da kiracılar arası paylaşım olmaz. Değerler kopya olarak verilir (DataFrame/Series `.copy()`), çağıran
değiştirse de önbellek bozulmaz. Hesap/formül değişmez; yalnız aynı isteğin aynı okuması tekrarlanmaz."""
from __future__ import annotations

import functools
import logging
import os
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable

import pandas as pd

_KAPSAM: ContextVar[dict | None] = ContextVar("pvq_istek_onbellegi", default=None)
# Paket 8 (D10): ORTAK katman — bir portföy isteğinde santraldan BAĞIMSIZ okumalar (piyasa fiyatı, kiracı bayrağı) santral başına yinelenmesin.
# `ortak_kapsam()` açıkken `tekille(..., ortak=True)` girdileri burada tutulur; santral kapsamı (`kapsam()`) kapansa da istek bitene kadar yaşar.
# Santrala özgü çerçeveler bu katmana GİRMEZ: santral kapsamı kapanınca bırakılır (100 santralde bellek birikmez).
_ORTAK: ContextVar[dict | None] = ContextVar("pvq_istek_onbellegi_ortak", default=None)
SAYAC: Counter = Counter()   # ölçüm/tanı: {"<ad>:oku", "<ad>:isabet"} — davranışı etkilemez
_log = logging.getLogger(__name__)


@contextmanager
def kapsam():
    """Tekilleme kapsamı; iç içe açılırsa dıştaki kapsam sahiptir (iç çıkışta silinmez)."""
    if _KAPSAM.get() is not None or os.environ.get("PVQ_ISTEK_ONBELLEK", "1") == "0":   # PVQ_ISTEK_ONBELLEK=0: işletme kapatma anahtarı (tekilleme yok, davranış eski)
        yield
        return
    tok = _KAPSAM.set({})
    try:
        yield
    finally:
        _KAPSAM.reset(tok)


@contextmanager
def ortak_kapsam():
    """İstek geneli katman (yalnız `ortak=True` tekillemeler). İç içe açılırsa dıştaki sahiptir. Kapatma anahtarı `kapsam()` ile aynı."""
    if _ORTAK.get() is not None or os.environ.get("PVQ_ISTEK_ONBELLEK", "1") == "0":
        yield
        return
    tok = _ORTAK.set({})
    try:
        yield
    finally:
        _ORTAK.reset(tok)


@contextmanager
def yeni_kapsam():
    """Paket 8 (D10): ÖNCEKİ kapsamdan bağımsız, taze bir santral kapsamı (dıştaki kapsam açık olsa da). Portföy satırı başına açılır:
    satır bitince santrala özgü girdiler bırakılır. Kapatma anahtarı açıkken tekilleme yapılmaz."""
    if os.environ.get("PVQ_ISTEK_ONBELLEK", "1") == "0":
        yield
        return
    tok = _KAPSAM.set({})
    try:
        yield
    finally:
        _KAPSAM.reset(tok)


def kapsamli(f: Callable) -> Callable:
    """Servis giriş noktası: gövde boyunca `kapsam()` açık."""
    @functools.wraps(f)
    def w(*a, **k):
        with kapsam():
            return f(*a, **k)
    return w


def etkin() -> bool:
    return _KAPSAM.get() is not None


def _kopya(v: Any) -> Any:
    if isinstance(v, (pd.DataFrame, pd.Series, pd.Index)):
        return v.copy()
    if isinstance(v, tuple):
        return tuple(_kopya(x) for x in v)
    if isinstance(v, list):
        return [_kopya(x) for x in v]
    if isinstance(v, dict):
        return {k: _kopya(x) for k, x in v.items()}
    return v


def cerceve_ozeti(v: Any) -> Any:
    """Paket 8 (D10): tekilleme anahtarı için içerik özeti — DataFrame/Series/Index içeriği (değerler + dizin + sütun adları) sha1; None → None;
    diğer değerler `repr`. İki çağrının EŞDEĞER olduğunu (aynı içerikli girdi) saptamak içindir; nesne kimliğine bakılmaz."""
    import hashlib
    if v is None:
        return None
    if isinstance(v, (pd.DataFrame, pd.Series)):
        h = hashlib.sha1(pd.util.hash_pandas_object(v, index=True).values.tobytes())
        h.update(repr(list(v.columns) if isinstance(v, pd.DataFrame) else v.name).encode())
        h.update(repr(v.shape).encode())
        return h.hexdigest()
    if isinstance(v, pd.Index):
        return hashlib.sha1(pd.util.hash_pandas_object(v).values.tobytes()).hexdigest()
    return repr(v)


def tekille(ad: str, anahtar: Callable[..., tuple], ortak: bool = False) -> Callable:
    """Salt okuma fonksiyonunu kapsam içinde anahtara göre tekiller. `anahtar(*args, **kwargs)` → hash'lenebilir demet (kiracı ve santral dâhil).
    `ortak=True` (Paket 8): santraldan bağımsız okuma — `ortak_kapsam()` açıksa girdisi orada tutulur (santral kapsamları arasında paylaşılır);
    açık değilse olağan kapsamda. Anahtar yine kiracıyı (kiracıya bağlı okumada) içermek ZORUNDADIR."""
    def dec(f: Callable) -> Callable:
        @functools.wraps(f)
        def w(*a, **k):
            c = (_ORTAK.get() if ortak else None)
            if c is None:
                c = _KAPSAM.get()
            if c is None:
                return f(*a, **k)
            key = (ad, *anahtar(*a, **k))
            if key in c:
                SAYAC[f"{ad}:isabet"] += 1
                return _kopya(c[key])
            r = f(*a, **k)
            SAYAC[f"{ad}:oku"] += 1
            c[key] = _kopya(r)
            return r
        w.__wrapped__ = f   # type: ignore[attr-defined]
        return w
    return dec


# ---------------- Paket 8 (D10): toplu ön okuma (portföy isteği) ----------------
# Portföy finans isteği başında BÜTÜN santraller için tek sorguyla okunan küçük gerçekler (son geçerli ölçüm saati; santralın hiç satırı olmayan
# seyrek tablolar). Yalnız ORTAK katmanda, anahtarı kiracıyla tutulur; istek bitince silinir. Okuyan fonksiyonlar `tabloda_yok()` True ise
# sorguyu atlayıp KENDİ «satır yok» sonucunu üretir (aynı RLS bağlamında o santralın o tabloda görünür satırı yoktur → süzgeçli her sorgu boş döner).
# Ön okuma yoksa (tekil istek, kapatma anahtarı, okuma hatası) her fonksiyon eskisi gibi kendi sorgusunu yapar.
def on_okuma_yaz(tenant_id, satirlar: dict) -> None:
    c = _ORTAK.get()
    if c is not None:
        c[("on_okuma", str(tenant_id))] = satirlar


def on_okuma_satiri(tenant_id, plant_id) -> dict | None:
    """Santralın ön okuma satırı ({alan: değer}) ya da None (ön okuma yok / santral kapsam dışı)."""
    c = _ORTAK.get()
    v = c.get(("on_okuma", str(tenant_id))) if c is not None else None
    return v.get(str(plant_id)) if v else None


def tabloda_yok(tablo: str, tenant_id, plant_id) -> bool:
    """True → istek başındaki toplu okumada bu santralın `tablo`da görünür satırı YOKTU (kesin bilgi). False → bilinmiyor ya da satır var: sorgu yapılır."""
    v = on_okuma_satiri(tenant_id, plant_id)
    if v is not None and v.get(tablo) is False:
        SAYAC[f"on_okuma.{tablo}:atlandi"] += 1
        return True
    return False


def kapsam_sozlugu() -> dict | None:
    """Açık santral/istek kapsamının sözlüğü (yoksa None) — anahtarını kendisi yöneten okuyucular için (ör. üst küme penceresi yeniden kullanımı)."""
    return _KAPSAM.get()


# ---------------- F2_01 (24.12.2026): portföy toplu sorgu — santral başına yinelenen okumalar TEK ifadede ----------------
# Sorun (ölçüm, sentetik 10 / 50 / 100 santral): Portföy Genel bakış her santral için aynı ~50 sorguyu ayrı ayrı çalıştırıyordu (N+1): tahmin
# arşivi (dört pencere), ölçüm, olay, program, sayaç, bildirim … Sorgu adedi santral sayısıyla doğrusal büyüyordu.
# Çözüm: istek başında santral kümesi bildirilir (`toplu_kapsam`). Okuyan fonksiyon KENDİ sorgu metnini ve parametrelerini `toplu_satirlar` /
# `toplu_cerceve`ye verir; ilk çağrıda aynı sorgu bütün santraller için tek ifadede çalıştırılır:
#     SELECT pl.id, q.* FROM unnest(:idler) AS pl(id) CROSS JOIN LATERAL ( <okuyanın sorgusu, :p yerine pl.id> ) AS q
# LATERAL alt sorgu her santral için AYNI metinle değerlendirilir: süzgeç, sıralama, LIMIT, DISTINCT ON ve toplama (satırsız santralda da tek
# satır) santral başına birebir aynıdır; yalnız gidiş-dönüş ve oturum kurulumu (SET LOCAL ROLE + RLS bağlamı) bire iner. Aynı kiracı bağlamında
# (RLS) çalışır: görünürlük değişmez. Sonuç santral başına ayrılır; sonraki santraller bellekten okur.
# Çerçeve okumaları pandas'ın `read_sql`inin kendi dönüştürücüsüyle (`_wrap_result`) santral başına kurulur → tek santral okumasıyla aynı
# sütun türleri (bir santralın bütün değerleri NULL olan sütunu, başka santralın dolu sütunundan tür devralmaz).
# Güvenlik ağı: kapsam yoksa, santral kapsamda değilse, toplu ifade hata verirse ya da kapatma anahtarı (`PVQ_TOPLU_SORGU=0`) açıksa fonksiyonlar
# `None` döner ve okuyan ESKİ yolundan (kendi tek santral sorgusu) devam eder. Hesap, formül ve çıktı değişmez.
# F2_05 (25.12.2026): satır SIRASI varsayılmaz. İlk sürüm LATERAL çıktısının santral santral bitişik geldiğini varsayıyordu; alt sorguda ORDER BY /
# LIMIT / toplama yoksa (tahmin koşu künyesi) PostgreSQL LATERAL'i düz birleştirmeye çevirip Hash Join + sıralı tarama seçebiliyor, satırlar
# tablonun fiziksel sırasıyla (canlıda gece gece: santraller dönüşümlü) geliyor, okuma hata verip SESSİZCE eski yola düşüyordu (10 santralde 120
# yerine 240–294 sorgu). Artık satırlar kimliğe göre sözlükte gruplanır (`_kimlige_gore_grupla`): plan ne olursa olsun sonuç aynıdır. Kimlik içi
# sıra geliş sırasıdır: ORDER BY'lı alt sorgu düzleştirilemez, santral başına kendi sırasıyla değerlendirilir; ORDER BY'sız sorguda sıra tek santral
# sorgusunda da tanımsızdır. Eski yola her düşüş uyarı olarak günlüğe yazılır (sayaç: `toplu:hata`).
import re as _re

_TOPLU_ANAHTAR = ("pvq_toplu_sorgu",)   # toplu kapsam, açık istek kapsamının (`kapsam()`) sözlüğünde yaşar: istek kapsamı kapanınca kendiliğinden silinir
_TOPLU_HATA = object()          # bu anahtarın toplu okuması başarısız oldu: yeniden denenmez, okuyanlar eski yoldan gider
TOPLU_AKIS_SATIR = 4000         # çerçeve okumalarında sunucu taraflı imleç dilimi (bütün santrallerin satırı aynı anda belleğe alınmaz)
TOPLU_TAMPON_SATIR = 100_000    # F2_05: kimliğe göre gruplanmak üzere bellekte bekleyen ham satır üst sınırı (dolunca tamamlanan kimlikler kurulup bırakılır)


def _toplu_baglam() -> dict | None:
    c = _KAPSAM.get()
    return c.get(_TOPLU_ANAHTAR) if c is not None else None


def toplu_bildir(tenant_id, plant_idler) -> bool:
    """Açık istek kapsamına santral kümesini bildirir: bundan sonra bu kümedeki santraller için yapılan okumalar toplu çalışır. İstek kapsamı
    kapanınca kendiliğinden biter (ayrı kapanış yok). Etkisiz olduğu durumlar: açık kapsam yok, tek santral (kazanç yok), kapatma anahtarı
    (`PVQ_TOPLU_SORGU=0`), zaten bildirilmiş küme (ilk bildirim sahiptir). Dönüş: toplu kapsam bu çağrıyla açıldı mı."""
    c = _KAPSAM.get()
    idler = list(dict.fromkeys(str(x) for x in (plant_idler or []) if x))
    if c is None or _TOPLU_ANAHTAR in c or len(idler) < 2 or os.environ.get("PVQ_TOPLU_SORGU", "1") == "0":
        return False
    c[_TOPLU_ANAHTAR] = {"tenant": str(tenant_id), "idler": idler, "kume": frozenset(idler), "veri": {}}
    return True


@contextmanager
def toplu_kapsam(tenant_id, plant_idler):
    """İstek kapsamı + santral kümesi bildirimi tek adımda (giriş noktası `kapsamli` olmayan çağıranlar ve testler için)."""
    with kapsam():
        toplu_bildir(tenant_id, plant_idler)
        yield


def toplu_etkin(tenant_id, plant_id) -> bool:
    c = _toplu_baglam()
    return c is not None and c["tenant"] == str(tenant_id) and str(plant_id) in c["kume"]


class _Satir(tuple):
    """Toplu sorgudan gelen satır: SQLAlchemy `Row` gibi okunur (konum, ad, `_mapping`). Alt sınıf sorgu başına kurulur (`_alanlar`)."""
    __slots__ = ()
    _alanlar: tuple = ()

    def __getattr__(self, ad):
        try:
            return self[self._alanlar.index(ad)]
        except ValueError:
            raise AttributeError(ad) from None

    @property
    def _mapping(self) -> dict:
        return dict(zip(self._alanlar, self, strict=True))


def _toplu_ifade(sql: str, sutun: str, tur: str) -> str:
    ic, adet = _re.subn(rf"(?<![:\w]):{sutun}\b", "pl.id", sql)
    if adet == 0:
        raise ValueError(f"toplu sorgu: :{sutun} parametresi sorguda yok")
    return f"SELECT CAST(pl.id AS text) AS pvq_toplu_kimlik, q.* FROM unnest(CAST(:pvq_toplu_idler AS {tur}[])) AS pl(id) CROSS JOIN LATERAL ({ic}) AS q"


def _hata_ozeti(ex: BaseException) -> str:
    """Günlük için tek satırlık hata özeti: tür + iletinin ilk 300 karakteri (satır sonları boşluğa çevrilir)."""
    return f"{type(ex).__name__}: {' '.join(str(ex).split())[:300]}"


def _kimlige_gore_grupla(akis, kur, tampon: int) -> dict:
    """`(kimlik, satır)` akışını kimliğe göre gruplar: {kimlik: kur(satırlar)}. Sıra varsayımı yok — kimlikler bitişik de gelse dönüşümlü de gelse
    sonuç aynıdır; kimlik içi sıra geliş sırası, kimliklerin sırası ilk görülme sırasıdır.
    Bellek: bekleyen ham satır `tampon`a ulaşınca, kimlik değişiminde o ana dek biriken öbür kimlikler kurulur ve ham satırları bırakılır (büyük ve
    bitişik akışta — ORDER BY'lı çerçeve okumaları — bütün santrallerin ham satırı aynı anda bellekte durmaz). Bırakılmış bir kimlik sonradan
    yeniden gelirse eksik sonuç üretilmez: hata verilir (çağıran eski yola düşer ve uyarı yazar)."""
    out: dict = {}
    ham: dict = {}
    bekleyen, simdiki = 0, None
    for kimlik, satir in akis:
        if kimlik != simdiki:
            if bekleyen >= tampon:
                for k in [k for k in ham if k != kimlik]:
                    out[k] = kur(ham.pop(k))
                bekleyen = len(ham.get(kimlik, ()))
            if kimlik in out:
                raise RuntimeError(f"toplu sorgu: {tampon} satırlık tamponu aşan akışta satırlar kimliğe göre bitişik değil")
            simdiki = kimlik
        ham.setdefault(kimlik, []).append(satir)
        bekleyen += 1
    for k in list(ham):
        out[k] = kur(ham.pop(k))
    return out


def _toplu_yukle(c: dict, sql: str, prm: dict, sutun: str, idler: list[str], tur: str, kur) -> dict:
    """Tek ifade; satırlar kimliğe göre gruplanır (`_kimlige_gore_grupla`: satır sırası varsayılmaz). `kur(sutunlar, satirlar)` → kimliğin
    saklanacak değeri (satır listesi ya da çerçeve)."""
    from sqlalchemy import text

    from pvquant.db import tenant_baglami
    ifade = text(_toplu_ifade(sql, sutun, tur)).execution_options(stream_results=True, yield_per=TOPLU_AKIS_SATIR)
    with tenant_baglami(c["tenant"]) as s:
        res = s.execute(ifade, {**{k: v for k, v in prm.items() if k != sutun}, "pvq_toplu_idler": idler})
        sutunlar = list(res.keys())[1:]
        out = _kimlige_gore_grupla(((r[0], tuple(r)[1:]) for r in res), lambda satirlar: kur(sutunlar, satirlar), TOPLU_TAMPON_SATIR)
    for i in idler:                      # satırı olmayan kimlik: boş sonuç (tek santral sorgusunun boş dönüşüyle aynı)
        if i not in out:
            out[i] = kur(sutunlar, [])
    SAYAC["toplu:oku"] += 1
    return out


def _toplu(ad: str, tenant_id, kimlik, sql: str, prm: dict, sutun: str, idler, tur: str, ek: tuple, kur):
    c = _toplu_baglam()
    if c is None or c["tenant"] != str(tenant_id):
        return None
    kimlik = str(kimlik)
    kume = c["idler"] if idler is None else list(dict.fromkeys(str(x) for x in idler))
    if kimlik not in (c["kume"] if idler is None else set(kume)):
        return None
    try:
        anahtar = (ad, sql, sutun, ek, tuple(sorted((k, repr(v)) for k, v in prm.items() if k != sutun)), None if idler is None else tuple(kume))
    except Exception as ex:   # noqa: BLE001 — anahtarlanamayan parametre: eski yol
        _log.warning("toplu okuma eski yola düştü: %s (anahtar kurulamadı): %s", ad, _hata_ozeti(ex))
        return None
    kayit = c["veri"].get(anahtar)
    if kayit is None:
        try:
            kayit = _toplu_yukle(c, sql, prm, sutun, kume, tur, kur)
        except Exception as ex:   # noqa: BLE001 — toplu okuma bir hızlandırmadır; okunamazsa hesap eski yoldan yapılır
            kayit = _TOPLU_HATA
            SAYAC["toplu:hata"] += 1
            # F2_05: düşüş sessiz kalmaz. Anahtar başına bir kez (aynı istekte yeniden denenmez); sonuç eski yoldan aynen hesaplanır, kaybolan hızdır.
            _log.warning("toplu okuma eski yola düştü: %s (%d kimlik): %s", ad, len(kume), _hata_ozeti(ex))
        c["veri"][anahtar] = kayit
    if kayit is _TOPLU_HATA:
        return None
    SAYAC[f"toplu.{ad}:isabet"] += 1
    return kayit[kimlik]


def toplu_satirlar(ad: str, tenant_id, kimlik, sql: str, prm: dict, sutun: str = "p", idler=None, tur: str = "uuid") -> list | None:
    """Okuyanın tek santral sorgusunun (`sql`, `prm`; kimlik parametresi `:sutun`) bu kimlik için satırları — ya da `None` (toplu kapsam yok /
    kimlik kapsam dışı / toplu okuma başarısız): çağıran o zaman kendi sorgusunu çalıştırır. Satırlar `Row` gibi okunur. `idler` verilirse toplu
    ifade santral kümesi yerine o kimlik listesi üzerinde çalışır (ikinci aşama okumaları: yükleme kimliği gibi)."""
    def kur(sutunlar, satirlar):
        sinif = type("Satir", (_Satir,), {"__slots__": (), "_alanlar": tuple(sutunlar)})
        return [sinif(r) for r in satirlar]
    v = _toplu(ad, tenant_id, kimlik, sql, prm, sutun, idler, tur, (), kur)
    return None if v is None else list(v)


@functools.lru_cache(maxsize=1)
def _cerceve_donusturucu():
    """pandas'ın `read_sql` dönüştürücüsü; bu pandas sürümünde yoksa `None` — toplu çerçeve kurulmaz, okuyanlar eski yoldan sürer. Süreç başına
    bir kez çözülür; yokluğu bir kez uyarı olarak yazılır (F2_05: her çerçeve okuması aynı nedenle sessizce düşmesin)."""
    try:
        from pandas.io.sql import _wrap_result
    except Exception as ex:   # noqa: BLE001 — pandas iç dönüştürücüsü yoksa toplu çerçeve kurulmaz (eski yol)
        _log.warning("toplu çerçeve okumaları eski yola düşüyor (pandas dönüştürücüsü yok): %s", _hata_ozeti(ex))
        return None
    return _wrap_result


def toplu_cerceve(ad: str, tenant_id, kimlik, sql: str, prm: dict, parse_dates=None, index_col=None, sutun: str = "p", idler=None, tur: str = "uuid"):
    """`pd.read_sql(text(sql), baglanti, params=prm, parse_dates=…, index_col=…)` ile AYNI çerçeve (kimlik başına, pandas'ın kendi dönüştürücüsüyle)
    — ya da `None` (bkz. `toplu_satirlar`). Dönen çerçeve kopyadır."""
    _wrap_result = _cerceve_donusturucu()
    if _wrap_result is None:
        return None

    def kur(sutunlar, satirlar):
        return _wrap_result(satirlar, sutunlar, index_col=index_col, coerce_float=True, parse_dates=parse_dates)
    v = _toplu(ad, tenant_id, kimlik, sql, prm, sutun, idler, tur, (repr(parse_dates), repr(index_col)), kur)
    return None if v is None else v.copy()


def toplu_tum(ad: str, tenant_id, sql: str, prm: dict, sutun: str = "p") -> dict | None:
    """Santral kümesi üzerinde yüklenmiş bir toplu okumanın BÜTÜN kimliklerdeki sonucu ({kimlik: satırlar}) — yüklenmediyse `None`. İkinci aşama
    okumaları (birinci aşamanın döndürdüğü yükleme kimlikleri) için: bütün santrallerin ikinci aşaması da tek ifadede okunabilsin."""
    c = _toplu_baglam()
    if c is None or c["tenant"] != str(tenant_id):
        return None
    try:
        anahtar = (ad, sql, sutun, (), tuple(sorted((k, repr(v)) for k, v in prm.items() if k != sutun)), None)
    except Exception as ex:   # noqa: BLE001 — anahtarlanamayan parametre: eski yol
        _log.warning("toplu okuma eski yola düştü: %s (anahtar kurulamadı): %s", ad, _hata_ozeti(ex))
        return None
    kayit = c["veri"].get(anahtar)
    return None if kayit is None or kayit is _TOPLU_HATA else kayit


def toplu_kimlikler(tenant_id) -> list[str] | None:
    c = _toplu_baglam()
    return list(c["idler"]) if c is not None and c["tenant"] == str(tenant_id) else None
