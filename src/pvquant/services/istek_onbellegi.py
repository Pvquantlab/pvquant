"""İstek kapsamlı tekilleme (07.12.2026, Faz 3 İ-6).

Bir portföy alanı isteği (Genel bakış / Netleşme / Risk ve program / Üyelik) aynı santralin aynı pencereli tahmin arşivini ve FEM girdi
paketini 2–4 kez okuyordu (profil: `tahmin_oku` 18 çağrı / 10 benzersiz, `finansal_etki_service.girdiler` 6 / 2, `dengesizlik_service._girdiler`
12 / 4). Bu modül YALNIZ açık bir `kapsam()` içinde, aynı anahtarla (kiracı + santral + pencere + seçenekler) yapılan tekrar okumaları
belleğe alır; kapsam dışında hiçbir şey önbelleklenmez. Kapsam ContextVar'dadır: istek/iş parçacığı başına ayrı, istek bitince silinir →
istekler arası taşıma, bayatlama ya da kiracılar arası paylaşım olmaz. Değerler kopya olarak verilir (DataFrame/Series `.copy()`), çağıran
değiştirse de önbellek bozulmaz. Hesap/formül değişmez; yalnız aynı isteğin aynı okuması tekrarlanmaz."""
from __future__ import annotations

import functools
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
