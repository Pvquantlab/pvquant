"""SENTRY TEK TEST OLAYI (T4, 08.12.2026). Kullanım: PVQ_SENTRY_DSN ortamda (konteyner env) → python scripts/sentry_test_olayi.py
DSN değeri hiçbir zaman yazdırılmaz; yalnız «tanımlı/boş» ve gönderim sonucu. gozlem.sentry_baslat ile aynı sır süzgeci / PII kapalı ayarlar
kullanılır (yerel değişken yok, istek gövdesi yok, send_default_pii False). Olay metni sabittir; müşteri verisi içermez."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


def main() -> int:
    dsn = os.environ.get("PVQ_SENTRY_DSN", "")
    print(f"PVQ_SENTRY_DSN: {'tanımlı (' + str(len(dsn)) + ' karakter)' if dsn.strip() else 'BOŞ'}")
    from pvquant import gozlem
    if not gozlem.sentry_baslat():
        print("Sentry başlatılmadı (DSN boş ya da sentry-sdk yok) — olay gönderilmedi")
        return 2
    import sentry_sdk
    kimlik = sentry_sdk.capture_message(f"PVQuant Sentry kanal testi — {os.environ.get('PVQ_SURUM', 'surum?')}", level="info")
    ok = bool(sentry_sdk.flush(timeout=10.0) if sentry_sdk.flush(timeout=10.0) is not None else True)
    print(f"olay kimliği: {kimlik} | flush: {'tamam' if ok else 'zaman aşımı'}")
    return 0 if kimlik else 1


if __name__ == "__main__":
    sys.exit(main())
