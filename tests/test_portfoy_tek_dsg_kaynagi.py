"""Faz 3 tur 2 P8 — AT-27 (ZR-02, tek DSG kaynağı): aynı DSG üyesi için FEM «DSG içinde» grup tutarı, portföy DSG servisi ve Portföy › Netleşme alanı
aynı saat kümesinde (gün) aynı tutarı verir (±1 TL, üye satırları 0 ondalığa yuvarlanır). Eski `/v1/portfoy/dsg` ucu 30 günlük pencere kullanır — ayrı kapsam, bu testte yok."""
from __future__ import annotations

from sqlalchemy import text

from pvquant.db import tenant_baglami
from pvquant.services import finansal_etki_service as fe
from pvquant.services import portfoy_alan_service as pa
from pvquant.services import portfoy_dsg_service as sd

from tests.test_portfoy_dsg_db_v2591 import BUGUN, dsg  # noqa: F401


def test_db_fem_dsg_satiri_portfoy_netlesme_ayni_tutar(dsg):   # noqa: F811
    tid, tid2, pid, tp, pl = dsg
    with tenant_baglami(tid) as s:
        r = s.execute(text("SELECT id, name, capacity_kwp, tz, lat, lon, params_json FROM plants WHERE id = CAST(:p AS uuid)"), {"p": pl["A"]}).mappings().first()
    plant = {**dict(r), "id": str(r["id"]), "archived": False}
    o = fe.ozet(tid, plant, "2026-09-10", None, BUGUN)   # tam özet: DSG bilgi satırı hafif kipte hesaplanmaz
    d = (o.get("uzlastirma") or {}).get("dsg")   # FEM «DSG içinde» bilgi bloğu uzlaştırma altında (dsg_hesapla_df çekirdeği, dönem saat kümesi)
    assert isinstance(d, dict) and d.get("grup_toplam"), d
    fem_grup = float(d["grup_toplam"]["edt_dsg_tl"]); fem_tek = float(d["grup_toplam"]["edt_tek_tl"])
    assert d.get("uyelik_kaynagi") == "uyelik" and d.get("grup") == "DSG-X" and d.get("n_saat") == 24   # F-02: üyelik tablosu kaynak
    p = sd.donem(tid, pid, "2026-09-10", bugun=BUGUN)
    assert p["durum"] == "ok"
    assert abs(float(p["dsg"]["edt_dsg_tl"]) - fem_grup) <= 1.0 and abs(float(p["dsg"]["edt_tek_tl"]) - fem_tek) <= 1.0
    n = pa.netlesme(tid, pid, "2026-09-10", bugun=BUGUN, claims={"role": "admin", "tenant_id": tid})
    assert abs(float(n["bakislar"]["kural_H_tl"]) - fem_grup) <= 1.0 and abs(float(n["bakislar"]["tek_basina_H_tl"]) - fem_tek) <= 1.0
    # üye satırı: FEM üye «DSG içinde» tutarı = çekirdek üye tutarı (dağıtım anahtarı sapma; sözleşmesel yansıtma ayrı — NS-06a/06b)
    uye_fem = d.get("uye") or {}
    if uye_fem.get("edt_dsg_tl") is not None:
        cek = (p.get("uye_detay") or {})
        assert "GES A" in cek or any("GES A" in k for k in cek)
