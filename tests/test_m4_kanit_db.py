"""M4 (09.12.2026) — DB: göç v2682 `meteo_deneyleri` (CI `alembic upgrade head`): kayıt, tekilleştirme, RLS kiracı yalıtımı, yalnız-ekleme tetikleyicisi,
anonim toplulaştırma yalnız rızalı satırlar. PVQ_DB_URL yoksa atlanır."""
from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.skipif(not os.environ.get("PVQ_DB_URL"), reason="DB yok (PVQ_DB_URL)")


def _rapor(temp_plan_wmape):
    return {"rapor": True, "pencere": {"sinif": "tarihsel"},
            "dilimler": {"egitim": {"bas": "2025-01-01T00:00:00+00:00", "bit": "2025-06-27T00:00:00+00:00", "saat": 4200},
                         "dogrulama": {"bas": "2025-06-27T00:00:00+00:00", "bit": "2025-08-24T00:00:00+00:00", "saat": 1400},
                         "holdout": {"bas": "2025-08-24T00:00:00+00:00", "bit": "2025-10-22T00:00:00+00:00", "saat": 1400}},
            "planlar": [{"plan": {"ghi": "otomatik", "temp": t, "wind": "otomatik"}, "uygulandi": True, "neden": None,
                         "kaynaklar": {"ghi": "cams", "temp": t if t != "otomatik" else "era5", "wind": "era5"}, "kapsama": {"ghi": 1.0, "temp": 1.0, "wind": 1.0},
                         "dogrulama": {"n": 300, "wmape_pct": w, "mae_kw": 1, "rmse_kw": 2, "mbe_kw": 0}, "holdout": {"n": 300, "wmape_pct": w + 1, "mae_kw": 1, "rmse_kw": 2, "mbe_kw": 0},
                         "kabul": {"gecti": True, "sebep": "kapı geçti"}, "egitim_saat": 2000, "sure_sn": 3} for t, w in temp_plan_wmape]}


@pytest.fixture()
def kiracilar():
    from pvquant.db import bakim_baglami, sistem_baglami
    ids = []
    with sistem_baglami() as s:
        for _ in range(2):
            tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
            s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'kanit-test', 'active')"), {"t": tid})
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) VALUES(:p, :t, 'Kanıt GES', 1000, 900, 37.77, 33.57, 'Europe/Istanbul', '{}')"), {"p": pid, "t": tid})
            ids.append((tid, {"id": pid, "tenant_id": tid, "name": "Kanıt GES", "lat": 37.77, "lon": 33.57, "params_json": {}}))
    yield ids
    with bakim_baglami() as s:
        for tid, plant in ids:
            s.execute(text("DELETE FROM meteo_deneyleri WHERE tenant_id=:t"), {"t": tid})
            s.execute(text("DELETE FROM plants WHERE id=:p"), {"p": plant["id"]})
            s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


def test_db_kayit_duplike_rls_ve_yalniz_ekleme(kiracilar):
    from pvquant.db import sistem_baglami, tenant_baglami
    from pvquant.services import kanit_service as ks
    (t1, p1), (t2, p2) = kiracilar
    r = ks.kayit_ekle(t1, p1, _rapor([("otomatik", 12.0), ("nasa_power", 10.5)]), deney_id="d1", onay_veren="u1@x", anonim_paylasim=True, yazilim_surumu="g-test")
    assert r["eklenen"] == 2 and r["atlanan_duplike"] == 0 and r["bolge"] == "İç Anadolu"
    r2 = ks.kayit_ekle(t1, p1, _rapor([("otomatik", 12.0), ("nasa_power", 10.5)]), deney_id="d1-tekrar", onay_veren="u1@x", anonim_paylasim=True, yazilim_surumu="g-test")
    assert r2["eklenen"] == 0 and r2["atlanan_duplike"] == 2   # aynı rapor özeti ikinci kez yazılmaz
    assert len(ks.kendi_kanitlari(t1, p1["id"])) == 2 and ks.kendi_kanitlari(t2, p2["id"]) == []
    with tenant_baglami(t2) as s:   # RLS: başka kiracı hiçbir satırı görmez
        assert s.execute(text("SELECT count(*) FROM meteo_deneyleri")).scalar() == 0
    with tenant_baglami(t1) as s:
        assert s.execute(text("SELECT count(*) FROM meteo_deneyleri")).scalar() == 2
        with pytest.raises(Exception, match="yalnız ekleme|permission denied"):   # kiracı rolünde UPDATE izni yok (GRANT yalnız SELECT/INSERT); izin olsa tetikleyici durdurur
            s.execute(text("UPDATE meteo_deneyleri SET anonim_paylasim=false WHERE tenant_id=:t"), {"t": t1})
    # anonim toplulaştırma: yalnız rızalı satırlar; kimlik yok (md5)
    ks.kayit_ekle(t2, p2, _rapor([("otomatik", 11.0), ("nasa_power", 9.0)]), deney_id="d2", onay_veren="u2@x", anonim_paylasim=False, yazilim_surumu="g-test")
    rows = ks._bolge_satirlari_oku("İç Anadolu")
    assert all("tenant_id" not in r and "plant_id" not in r for r in rows) and all(r["deney_id"] != "d2" for r in rows)
    assert any(r["deney_id"] == "d1" for r in rows)
    with sistem_baglami() as s:
        satir = s.execute(text("SELECT bolge, mevsim, pencere_sinif, n_dogrulama, onay_veren, yazilim_surumu FROM meteo_deneyleri WHERE deney_id='d1' LIMIT 1")).first()
    assert tuple(satir) == ("İç Anadolu", "yaz", "tarihsel", 300, "u1@x", "g-test")
