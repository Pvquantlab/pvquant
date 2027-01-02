"""PORTFÖY GENEL BAKIŞ HIZ ÖLÇÜMÜ (T3, 08.12.2026) — SALT OKUNUR. Bir kiracının portföyleri için `portfoy_alan_service.genel` süresi
(istek kapsamlı tekilleme açık), isteğe bağlı yanıt önbelleği yolu (soğuk üretim ↔ isabet) ve sabit «bugün» ile JSON çıktı (eşdeğerlik kıyası).
Kullanım: PYTHONPATH=src PVQ_DB_URL=<yerel> python scripts/portfoy_hiz_olc.py --tenant <uuid> [--bugun 2026-12-08] [--onbellek] [--cikti dizin]
Ölçüm yöntemi 08 §13.9 ile aynı (süreç içi, önbelleksiz API); her portföy ayrı süreçte koşturulmak istenirse --portfoy ile tek tek çağrılır."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--tenant", required=True)
    p.add_argument("--portfoy", default=None, help="tek portföy kimliği (yoksa kiracının tüm portföyleri)")
    p.add_argument("--bugun", default=None)
    p.add_argument("--onbellek", action="store_true", help="yanıt önbelleği yolunu da ölç (PVQ_YANIT_ONBELLEK=1 gerektirir)")
    p.add_argument("--cikti", default=None, help="JSON çıktı dizini (eşdeğerlik kıyası için)")
    a = p.parse_args()
    os.environ.setdefault("PVQ_ISTEK_ONBELLEK", "1")
    from pvquant.services import portfoy_alan_service as pa
    from pvquant.services import portfoy_varlik_service as pv
    bugun = dt.date.fromisoformat(a.bugun) if a.bugun else dt.date.today()
    pfs = [{"id": a.portfoy, "ad": a.portfoy[:8], "tur": "?"}] if a.portfoy else pv.portfoyler(a.tenant, tarih=bugun)
    for pf in pfs:
        t0 = time.perf_counter()
        r = pa.genel(a.tenant, str(pf["id"]), None, "nakit", bugun)
        sure = time.perf_counter() - t0
        sat = {"portfoy": pf["ad"], "tur": pf["tur"], "sure_sn": round(sure, 2), "durum": r.get("durum"), "donem": (r.get("donem") or {}).get("kod"),
               "finans_kaynak": (r.get("finans") or {}).get("kaynak"), "finans_durumu": r.get("finans_durumu")}
        if a.onbellek:
            from pvquant.services import yanit_onbellegi as yo
            key = f"portfoy/genel?donem=None&gorunum=nakit&bugun={bugun.isoformat()}|s1:f1"
            t0 = time.perf_counter()
            yo.getir_portfoy(a.tenant, str(pf["id"]), key, lambda: r, bayat_olur=False)
            sat["onbellek_yaz_sn"] = round(time.perf_counter() - t0, 3)
            t0 = time.perf_counter()
            yo.getir_portfoy(a.tenant, str(pf["id"]), key, lambda: None, bayat_olur=False)
            sat["onbellek_isabet_sn"] = round(time.perf_counter() - t0, 3)
        if a.cikti:
            Path(a.cikti).mkdir(parents=True, exist_ok=True)
            (Path(a.cikti) / f"genel_{str(pf['id'])[:8]}_{bugun.isoformat()}.json").write_text(json.dumps(r, ensure_ascii=False, default=str, indent=0), encoding="utf-8")
        print(json.dumps(sat, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
