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


def tekille(ad: str, anahtar: Callable[..., tuple]) -> Callable:
    """Salt okuma fonksiyonunu kapsam içinde anahtara göre tekiller. `anahtar(*args, **kwargs)` → hash'lenebilir demet (kiracı ve santral dâhil)."""
    def dec(f: Callable) -> Callable:
        @functools.wraps(f)
        def w(*a, **k):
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
