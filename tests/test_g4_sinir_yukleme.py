"""G4-P5 (26.11.2026) — SCADA dosya yüklemesinde ölçüm sınırı (scada_hourly.sinir): açık parametre yazılır; boşsa santral künyesi
beyanı (santral_kunye.olcum_siniri) kullanılır; o da yoksa NULL; yeni yüklemede boş sınır eski değeri SİLMEZ; geçersiz değer ValueError.
Gerçek test DB (pvq-test-db)."""
import uuid

import pandas as pd
import pytest
from sqlalchemy import text

from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.io.ingestion.pipeline import ingest_file
from pvquant.services import ingest_service as ig


@pytest.fixture
def santral():
    t, p = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name) VALUES(:i, 'T-sinir')"), {"i": t})
    with tenant_baglami(t) as s:
        s.execute(text("INSERT INTO plants(id, tenant_id, name, lat, lon, tz, capacity_kwp) VALUES(:p, :t, 'P-sinir', 38.4, 34.6, 'Europe/Istanbul', 1000)"), {"p": p, "t": t})
    yield {"id": p, "tenant_id": t}
    with bakim_baglami() as s:   # santral_kunye: pvq_api yalnız SELECT, pvq_app INSERT/UPDATE → temizlik DB sahibiyle (bakım bağlamı)
        s.execute(text("DELETE FROM santral_kunye WHERE plant_id=CAST(:p AS uuid)"), {"p": p})
    with sistem_baglami() as s:
        for tbl in ("scada_hourly", "ingestion_batches"):
            s.execute(text(f"DELETE FROM {tbl} WHERE plant_id=:p"), {"p": p})
        s.execute(text("DELETE FROM plants WHERE id=:p"), {"p": p})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": t})


def _res(tmp_path, bas="2026-03-01", saat=48):
    idx = pd.date_range(bas, periods=saat, freq="1h", tz="UTC")
    df = pd.DataFrame({"timestamp": idx.strftime("%Y-%m-%d %H:%M:%S"), "power_kw": [0.0 if h.hour < 6 or h.hour > 18 else 600.0 for h in idx]})
    yol = tmp_path / "scada.csv"
    df.to_csv(yol, index=False)
    return ingest_file(yol, capacity_kwp=1000.0, latitude=38.4, longitude=34.6, source_timezone="UTC")


def _sinirlar(p):
    with sistem_baglami() as s:
        return s.execute(text("SELECT coalesce(sinir,'<null>'), count(*) FROM scada_hourly WHERE plant_id=:p GROUP BY 1 ORDER BY 1"), {"p": p}).all()


def test_acik_sinir_yazilir_ve_bos_sinir_eskisini_silmez(santral, tmp_path):
    res = _res(tmp_path)
    out = ig.yukle_ve_kaydet(santral["tenant_id"], santral["id"], "a.csv", capacity_kwp=1000.0, latitude=38.4, longitude=34.6,
                             source_timezone="UTC", hazir_sonuc=res, sinir="plant_gross_ac")
    assert out["sinir"] == "plant_gross_ac" and out["n_satir"] == 48
    assert _sinirlar(santral["id"]) == [("plant_gross_ac", 48)]
    out2 = ig.yukle_ve_kaydet(santral["tenant_id"], santral["id"], "b.csv", capacity_kwp=1000.0, latitude=38.4, longitude=34.6,
                              source_timezone="UTC", hazir_sonuc=res)            # sınır verilmedi, künye yok → None; COALESCE eskisini korur
    assert out2["sinir"] is None and _sinirlar(santral["id"]) == [("plant_gross_ac", 48)]


def test_kunye_beyani_varsayilan_ve_gecersiz_deger(santral, tmp_path):
    with bakim_baglami() as s:   # beyan satırı DB sahibiyle yazılır (üretimde santral_kunye_service pvq_app ile yazar)
        s.execute(text("INSERT INTO santral_kunye(plant_id, tenant_id, gecerli_bas, olcum_siniri) VALUES(CAST(:p AS uuid), CAST(:t AS uuid), '2026-01-01', 'pcc_net')"),
                  {"p": santral["id"], "t": santral["tenant_id"]})
    res = _res(tmp_path, bas="2026-04-01", saat=24)
    out = ig.yukle_ve_kaydet(santral["tenant_id"], santral["id"], "c.csv", capacity_kwp=1000.0, latitude=38.4, longitude=34.6,
                             source_timezone="UTC", hazir_sonuc=res)
    assert out["sinir"] == "pcc_net" and _sinirlar(santral["id"]) == [("pcc_net", 24)]
    with pytest.raises(ValueError, match="sinir"):
        ig.yukle_ve_kaydet(santral["tenant_id"], santral["id"], "d.csv", capacity_kwp=1000.0, latitude=38.4, longitude=34.6,
                           source_timezone="UTC", hazir_sonuc=res, sinir="brut")
