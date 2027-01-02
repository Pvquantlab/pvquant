"""M3 (09.12.2026) — deney iş kaydı: API sürecinde arka plan iş parçacığı, kiracıya bağlı, ilerleme + iptal, sınırlar.
Kiracı başına 1 çalışan iş, süreç başına en çok 2; biten işler 1 saat tutulur. Worker'a dokunmaz (müşteri tahminleri etkilenmez).
Yalnız rapor üretir (deney_service.karsilastir); DB'ye yazmaz."""
from __future__ import annotations

import threading
import time
import traceback
import uuid

KIRACI_AZAMI = 1
SUREC_AZAMI = 2
TTL_SN = 3600
_isler: dict[str, dict] = {}
_kilit = threading.Lock()


class SinirAsimiError(Exception):
    pass


def _temizle(simdi: float) -> None:
    for k in [k for k, v in _isler.items() if v["durum"] in ("bitti", "hata", "iptal") and simdi - v["bitis"] > TTL_SN]:
        _isler.pop(k, None)


def baslat(tenant_id, plant: dict, planlar, pencere: str = "otomatik", calistir=None) -> dict:
    """İşi başlatır; {"deney_id", "durum"} döner. Sınır aşımı → SinirAsimiError. `calistir` test için enjekte edilir."""
    from pvquant.services import deney_service
    simdi = time.time()
    with _kilit:
        _temizle(simdi)
        calisan = [v for v in _isler.values() if v["durum"] == "calisiyor"]
        if len(calisan) >= SUREC_AZAMI:
            raise SinirAsimiError("şu anda başka karşılaştırmalar çalışıyor; biraz sonra yeniden deneyin")
        if any(v["tenant_id"] == str(tenant_id) for v in calisan):
            raise SinirAsimiError("bu hesapta çalışan bir karşılaştırma var; bitmesini bekleyin ya da iptal edin")
        did = uuid.uuid4().hex[:12]
        kayit = {"deney_id": did, "tenant_id": str(tenant_id), "plant_id": str(plant["id"]), "durum": "calisiyor", "ilerleme": {"adim": 0, "toplam": len(planlar or [1]), "mesaj": "başlıyor"},
                 "sonuc": None, "hata": None, "iptal": False, "baslangic": simdi, "bitis": None}
        _isler[did] = kayit

    def _ilerleme(adim, toplam, mesaj):
        kayit["ilerleme"] = {"adim": adim, "toplam": toplam, "mesaj": mesaj}

    def _govde():
        try:
            fn = calistir or deney_service.karsilastir
            kayit["sonuc"] = fn(tenant_id, plant, planlar, pencere=pencere, ilerleme=_ilerleme, iptal=lambda: kayit["iptal"])
            kayit["durum"] = "iptal" if kayit["iptal"] else "bitti"
        except Exception as e:   # noqa: BLE001 — iş hatası kayda; süreç düşmez
            kayit["hata"] = f"{type(e).__name__}: {e}"[:300]
            kayit["durum"] = "hata"
            traceback.print_exc()
        finally:
            kayit["bitis"] = time.time()
    threading.Thread(target=_govde, name=f"deney-{did}", daemon=True).start()
    return {"deney_id": did, "durum": "calisiyor"}


def durum(tenant_id, deney_id: str) -> dict | None:
    """Kiracı dışı iş görünmez (None)."""
    k = _isler.get(deney_id)
    if k is None or k["tenant_id"] != str(tenant_id):
        return None
    return {"deney_id": k["deney_id"], "plant_id": k["plant_id"], "durum": k["durum"], "ilerleme": k["ilerleme"], "sonuc": k["sonuc"], "hata": k["hata"],
            "sure_sn": round((k["bitis"] or time.time()) - k["baslangic"], 1)}


def iptal(tenant_id, deney_id: str) -> bool:
    k = _isler.get(deney_id)
    if k is None or k["tenant_id"] != str(tenant_id):
        return False
    k["iptal"] = True
    return True
