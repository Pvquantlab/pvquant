"""P6 V2 — 6.10 portföy sonuç önbelleği (süreç içi, sınırlı). Anahtar ZORUNLU olarak şu parçalara bağlıdır:
kuruluş, yetki kapsamı, üyelik özeti, zaman (dönem/gün), tam kural kimliği (`surum_tam`), sicil özeti (`sicil_sha16`), K-1 durumu ve veri sürümü.
Parçalardan biri eksik ya da boşsa kayıt NE yazılır NE okunur (eksik kimlikle sonuç kullanılmaz). Yalnız rol, anahtar için yetmez: `yetki` parçası rol +
erişim izni sürümlerini taşır; izin iptal edilince ya da daralınca sürüm artar, eski kayıt bir daha eşleşmez. Mevzuat paketinin (M4) koruması bu sürümde
yanıt önbelleği için ayrıca çalışır; burada aynı ilke anahtarın kendisine yazılmıştır.

Önbellek yetki DENETİMİNİN yerine geçmez: çağıran her okumada önce kapıdan geçer, sonra `getir` çağırır."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any, Callable

ZORUNLU = ("kurulus", "yetki", "uyelik", "zaman", "surum_tam", "sicil_sha16", "k1", "veri_surumu")
AZAMI_KAYIT = 256
VARSAYILAN_TTL_SN = 300.0
_KILIT = threading.Lock()
_DEPO: "OrderedDict[str, tuple[float, Any]]" = OrderedDict()
SAYAC = {"isabet": 0, "iska": 0, "atlandi": 0, "yazildi": 0}


def anahtar(uc: str, parcalar: dict) -> str | None:
    """Tam anahtar; zorunlu parçalardan biri eksik/boşsa None (önbellek kullanılmaz)."""
    for z in ZORUNLU:
        v = parcalar.get(z)
        if v is None or v == "" or v == [] or v == {}:
            return None
    govde = json.dumps({"uc": uc, **{k: parcalar[k] for k in sorted(parcalar)}}, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(govde.encode("utf-8")).hexdigest()


def getir(uc: str, parcalar: dict, uret: Callable[[], Any], ttl_sn: float = VARSAYILAN_TTL_SN, simdi: float | None = None) -> tuple[Any, str]:
    """(değer, kaynak): kaynak ∈ {"isabet", "iska", "atlandi"}. `atlandi` = anahtar kurulamadı; sonuç üretildi ama saklanmadı."""
    k = anahtar(uc, parcalar)
    if k is None:
        SAYAC["atlandi"] += 1
        return uret(), "atlandi"
    t = time.monotonic() if simdi is None else simdi
    with _KILIT:
        kayit = _DEPO.get(k)
        if kayit is not None and kayit[0] > t:
            _DEPO.move_to_end(k)
            SAYAC["isabet"] += 1
            return kayit[1], "isabet"
    deger = uret()
    with _KILIT:
        _DEPO[k] = (t + ttl_sn, deger)
        _DEPO.move_to_end(k)
        while len(_DEPO) > AZAMI_KAYIT:
            _DEPO.popitem(last=False)
        SAYAC["iska"] += 1; SAYAC["yazildi"] += 1
    return deger, "iska"


def temizle() -> None:
    with _KILIT:
        _DEPO.clear()
    for k in SAYAC:
        SAYAC[k] = 0


def boyut() -> int:
    with _KILIT:
        return len(_DEPO)
