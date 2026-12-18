"""Mod C M4 — uyarı kanalı testi (07.12.2026). `posta_service` yapılandırmasını okur; varsayılan KURU (gönderim yok, yalnız durum).
`--gonder` ile PVQ_ALARM_TO alıcısına tek test e-postası yollar (üretimde ayrı yetki ister; izleme/devre kesici uyarılarının gerçekten
ulaştığını kanıtlamak için). Sır/parola yazdırılmaz; alıcı adresi maskelenir."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os


def maskele(adres: str) -> str:
    if not adres or "@" not in adres:
        return "(tanımsız)" if not adres else "***"
    ad, alan = adres.split("@", 1)
    return (ad[:2] + "***@" + alan) if len(ad) > 2 else "***@" + alan


def durum() -> dict:
    from pvquant.services import posta_service
    return {"smtp_yapilandirildi": bool(posta_service.yapilandirildi()), "smtp_host_var": bool(os.environ.get("PVQ_SMTP_HOST")),
            "alici": maskele(os.environ.get("PVQ_ALARM_TO", "")), "tls": os.environ.get("PVQ_SMTP_TLS", "(varsayılan)")}


def gonder() -> dict:
    from pvquant.services import posta_service
    kime = (os.environ.get("PVQ_ALARM_TO") or "").strip()
    if not kime or not posta_service.yapilandirildi():
        return {"durum": "atlandi", "neden": "PVQ_ALARM_TO ya da PVQ_SMTP_HOST tanımsız"}
    simdi = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    ok = posta_service.gonder(kime, "[PVQuant] uyarı kanalı testi", f"Bu bir test iletisidir ({simdi} UTC). Mod C izleme/devre kesici uyarıları bu kanala düşer. Yanıt gerekmez.")
    return {"durum": "ok" if ok else "error", "alici": maskele(kime), "zaman": simdi}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--gonder", action="store_true", help="tek test e-postası gönder (varsayılan: yalnız durum)")
    a = p.parse_args()
    s = gonder() if a.gonder else {"durum": "kuru", **durum()}
    print(json.dumps(s, ensure_ascii=False, indent=2))
    return 0 if s.get("durum") != "error" else 1


if __name__ == "__main__":
    raise SystemExit(main())
