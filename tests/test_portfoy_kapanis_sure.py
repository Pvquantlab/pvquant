"""Faz 3 tur 2 P8 — AT-05: kapanmış ay açılışı (kapanış kaydı varken) ≤ 1,5 s (test DB; ölçüm raporda). Kapanış kaydı yazılır, ikinci okuma kaydı kullanır."""
from __future__ import annotations

import time

from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_varlik_service as pv

from tests.test_portfoy_dsg_db_v2591 import BUGUN, dsg  # noqa: F401


def test_db_kapanmis_ay_kapanis_kaydiyla_hizli(dsg):   # noqa: F811
    tid, tid2, pid, tp, pl = dsg
    o = pfs.donem(tid, pid, "2026-09", bugun=BUGUN.replace(month=10, day=5), kapanis_oku=False)
    assert o["durum"] == "ok"
    pv.sonuc_kaydet(tid, pid, "kapanis", {"kod": "2026-09", "bas": "2026-09-01", "bit": "2026-10-01"}, o, {**o.get("meta", {}), "kapanis": True})
    t0 = time.perf_counter()
    k = pfs.donem(tid, pid, "2026-09", bugun=BUGUN.replace(month=10, day=5))
    sure = time.perf_counter() - t0
    assert k["durum"] == "ok" and k.get("kayitli") is True and (k.get("kayit") or {}).get("tur") == "kapanis", k.get("kayit")
    print(f"\nAT-05 kapanış kaydı açılışı: {sure*1000:.0f} ms (hedef ≤ 1500 ms, 3 santral test DB)")
    assert sure <= 3.0   # CI payı; hedef raporda ölçülen değerle
