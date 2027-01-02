"""Sıra 06 (01.01.2027) — KVKK aydınlatma metni sicili: sürüm kodu ve metnin SHA-256 özeti TEK yerde.

Onay kaydı (`kvkk_onay`) bir «bilgilendirildim» kaydıdır, açık rıza değildir. Kaydın kanıt değeri, kullanıcıya gösterilen metnin
özetinin SUNUCUDA bilinmesine bağlıdır; bu yüzden özet istemciden alınmaz, buradaki metinden hesaplanır.

METİN DEPODA YOK: hukuk onayından geçen aydınlatma metni dış girdidir ve bu modüle `METINLER[<sürüm>] = "<metin>"` olarak eklenir.
Sürümün metni eklenene kadar o sürüm YAYIMLANMAMIŞ sayılır: onay kaydı alınmaz (uç 409 döner) ve onay zorunluluğu uygulanmaz
(`PVQ_KVKK_ONAY_ZORUNLU` açık olsa bile) — var olmayan bir metne onay yazılmaz, kimse dışarıda kalmaz.

Yeni sürüm: `GUNCEL_SURUM` değiştirilir ve metni eklenir; eski sürümlerin metni ve kayıtları silinmez (özet yeniden doğrulanabilsin).
"""
from __future__ import annotations

import hashlib
import os

METIN_TURU = "aydinlatma"
GUNCEL_SURUM = "v1.0-2027-01"   # ilk sürüm kodu (ürün sahibi kararı, 01.01.2027)

# sürüm → metin (UTF-8, olduğu gibi). Boş: metin henüz yayımlanmadı.
METINLER: dict[str, str] = {}

_ACIK = frozenset({"1", "true", "evet", "acik", "açık", "on", "yes"})


def ozet(metin: str) -> str:
    """SAF: metnin SHA-256 özeti (UTF-8 baytları üzerinden, küçük harf onaltılık)."""
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def metin(surum: str | None = None) -> str | None:
    m = METINLER.get(surum or GUNCEL_SURUM)
    return m if isinstance(m, str) and m.strip() else None


def guncel() -> dict:
    """{tur, surum, yayimlandi, sha256}; metin yoksa `yayimlandi` False ve `sha256` None."""
    m = metin()
    return {"tur": METIN_TURU, "surum": GUNCEL_SURUM, "yayimlandi": m is not None, "sha256": ozet(m) if m is not None else None}


def bayrak_acik() -> bool:
    """`PVQ_KVKK_ONAY_ZORUNLU` (varsayılan kapalı). Her çağrıda ortamdan okunur; tanımsız, boş ya da tanınmayan değer KAPALI demektir."""
    return (os.environ.get("PVQ_KVKK_ONAY_ZORUNLU") or "").strip().lower() in _ACIK


def zorunlu() -> bool:
    """Onay zorunluluğu YALNIZ bayrak açık VE güncel sürümün metni yayımlanmışsa uygulanır."""
    return bayrak_acik() and guncel()["yayimlandi"]
