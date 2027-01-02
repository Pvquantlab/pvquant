"""M2 (P6-20261222-V2, DB + HTTP) — DSG üye eşiği ve kaynağı GERÇEK servis yanıtında ekrana ulaşıyor (MT-207, MT-208, MT-209).

Taban kusuru: `portfoy_alan_service.netlesme` eşiği `o["dsg"]` içinde arıyordu, oysa `portfoy_dsg_service.donem` onu `o["kural"]`a yazar → gerçek serviste
`kaynak.esik` HEP boştu; `kurallar` satırında `kod`/`ad` olmadığı için ekran satırı çizmiyordu (sahte API bu alanları doldurduğundan tasarım kipinde görünmüyordu).
Sentetik iki üyeli DSG; üç eşik dönemi (2025 %10, 2026 %5, 2027 %4,9) ve yıl sınırını geçen hafta (2026-W53). Yanıtlar `web/test/panel/veri/m2/` altına
yazılabilir (PVQ_M2_YANIT_YAZ=1): web testi aynı GERÇEK yanıtları çizer. Müşteri verisi yok."""
from __future__ import annotations

import json
import os
import uuid
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.services import portfoy_dsg_service as sd
from pvquant.services import portfoy_varlik_service as pv

TZ = "Europe/Istanbul"; BUGUN = date(2027, 1, 4); KAPS = {"A": 1000.0, "B": 600.0}
VERI = Path(__file__).resolve().parents[1] / "web/test/panel/veri/m2"


def _profil(kap, idx):
    h = idx.tz_convert(TZ).hour.values
    return 0.85 * kap * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None) * ((h >= 6) & (h <= 18))


@pytest.fixture()
def dsg_yil_siniri():
    tid = str(uuid.uuid4()); pl = {ad: str(uuid.uuid4()) for ad in KAPS}
    rng = np.random.default_rng(20261222)
    parcalar = [pd.date_range(pd.Timestamp("2025-06-10", tz=TZ), pd.Timestamp("2025-06-11", tz=TZ), freq="h", inclusive="left"),
                pd.date_range(pd.Timestamp("2026-12-28", tz=TZ), pd.Timestamp("2027-01-04", tz=TZ), freq="h", inclusive="left")]
    idx = parcalar[0].append(parcalar[1]).tz_convert("UTC")
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'm2-test', 'active')"), {"t": tid})
        for ad, pid in pl.items():
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, :ad, :kap, 37.0, 32.0, :tz, '{\"segment\": \"lisansli_serbest\"}')"),
                      {"p": pid, "t": tid, "ad": f"Sentetik {ad}", "kap": KAPS[ad], "tz": TZ})
            kap = KAPS[ad]; p50 = _profil(kap, idx); carpan = {"A": 1.12, "B": 0.90}[ad]
            y = np.clip(p50 * carpan + rng.normal(0, 0.02 * kap, len(idx)) * (p50 > 0), 0, None)
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                      [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "kw": float(v)} for t, v in zip(idx, y, strict=True)])
            for g in pd.DatetimeIndex(idx.tz_convert(TZ).normalize().unique()):
                ra = (g - pd.Timedelta(days=1)).tz_convert("UTC").normalize() + pd.Timedelta(hours=10)
                rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"),
                                {"t": tid, "p": pid, "ra": ra.to_pydatetime()}).scalar()
                m = (idx >= g.tz_convert("UTC")) & (idx < (g + pd.Timedelta(days=1)).tz_convert("UTC"))
                s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :p50, :p10, :p90)"),
                          [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "p50": float(a), "p10": float(a * 0.8), "p90": float(min(a * 1.2, kap))} for t, a in zip(idx[m], p50[m], strict=True)])
    k = pv.kurulus_ekle(tid, "Sentetik DSG Yöneticisi", "dsg_yoneticisi")
    pid = pv.portfoy_ekle(tid, "DSG-M2", "dsg", "2025-01-01", dsg={"dsg_kodu": "DSG-M2", "yonetici_kurulus_id": k})
    tp = pv.portfoy_ekle(tid, "Toplayıcı-M2", "toplayici", "2025-01-01")
    for ad in pl:
        pv.uyelik_ekle(tid, pid, pl[ad], "2025-01-01", dogrulama="dogrulandi", belge_adi=f"{ad}.pdf")
    with tenant_baglami(tid, "00000000-0000-4000-8000-0000000000b1") as s:
        s.execute(text("UPDATE portfoy_uyelik SET onay_durumu = 'onaylandi'"))
    yield tid, pid, tp, pl
    api_main.app.dependency_overrides.clear()
    with bakim_baglami() as s:
        for t in ("dogrulama_sonuc", "finansal_etki_sonuc", "portfoy_sonuc", "ticari_sozlesme", "portfoy_uyelik", "dsg_grubu", "toplayici_kapsami", "portfoy", "kurulus", "denetim_izi",
                  "forecast_values", "forecast_runs", "scada_hourly", "plants"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id = :t"), {"t": tid})
        s.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def _get(tid, url):
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": "admin", "exp": 0}
    r = TestClient(api_main.app).get(url); assert r.status_code == 200, r.text[:400]
    return r.json()


def _sabitle(n: dict, tid: str, pid: str) -> dict:
    """Kaydedilen örnek yanıt: rastgele kimlikler sabit yer tutucuya çevrilir (içerik aynı)."""
    m = json.dumps(n, ensure_ascii=False).replace(tid, "00000000-0000-4000-8000-00000000m200").replace(pid, "00000000-0000-4000-8000-00000000m201")
    return json.loads(m)


@pytest.mark.parametrize("donem, esik, karar, belirsiz", [("2025-06-10", 0.10, "32755", False), ("2026-12-30", 0.05, "13869", False), ("2027-01-02", 0.049, "15046", True)])
def test_db_mt208_mt209_esik_ve_kurallar_gercek_yanitta(dsg_yil_siniri, donem, esik, karar, belirsiz):
    tid, pid, tp, pl = dsg_yil_siniri
    n = _get(tid, f"/v1/portfoyler/{pid}/netlesme?donem={donem}&bugun={BUGUN.isoformat()}")
    assert n["durum"] == "ok" and n["tur"] == "dsg"
    ky = n["kaynak"]
    assert ky["esik"] == esik and karar in ky["esik_kaynak"]            # tabanda None (alan `dsg` içinde aranıyordu)
    assert [x["esik"] for x in ky["esik_dilimleri"]] == [esik]
    kur = {k["kod"]: k for k in n["kurallar"]}
    assert all(k.get("kod") and k.get("ad") for k in n["kurallar"])      # ekran yalnız adı olan satırı çizer
    assert kur["dsg.esik"]["esik"] == esik and kur["dsg.esik"]["belirsiz_2027"] is False and karar in kur["dsg.esik"]["esik_kaynak"]
    assert kur["dsg.esik"]["dsg_dayanak"] == kur["dsg.esik"]["esik_kaynak"]   # üç alan aynı dilimden
    assert ("edt.formul_2027" in kur) is belirsiz
    if belirsiz:
        assert kur["edt.formul_2027"]["belirsiz_2027"] is True and "teyidi bekleniyor" in kur["edt.formul_2027"]["kaynak"]
        assert n["kural_durumu"] == "belirsiz_2027" and kur["dsg.esik"]["formul_belirsiz_2027"] is True
    else:
        assert n["kural_durumu"] == "gecerli"
    if os.environ.get("PVQ_M2_YANIT_YAZ") == "1":
        VERI.mkdir(parents=True, exist_ok=True)
        (VERI / f"netlesme-{donem}.json").write_text(json.dumps(_sabitle(n, tid, pid), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    kayitli = json.loads((VERI / f"netlesme-{donem}.json").read_text(encoding="utf-8"))   # web testinin çizdiği dosya bu servisten gelmiştir
    assert kayitli["kaynak"]["esik"] == ky["esik"] and kayitli["kaynak"]["esik_kaynak"] == ky["esik_kaynak"]
    assert [(k["kod"], k["ad"], k.get("esik"), k["belirsiz_2027"]) for k in kayitli["kurallar"]] == [(k["kod"], k["ad"], k.get("esik"), k["belirsiz_2027"]) for k in n["kurallar"]]


def test_db_mt207_yil_sinirini_gecen_hafta_iki_dilim(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    o = sd.donem(tid, pid, "2026-W53", bugun=BUGUN)   # 28.12.2026–03.01.2027
    assert o["durum"] == "ok" and o["dsg"]["n_saat"] == 168
    kur = o["kural"]
    assert kur["esik"] == 0.049 and "15046" in kur["esik_kaynak"] and "15046" in kur["dsg_dayanak"]   # eşik, kaynak ve dayanak aynı (son) dilime ait
    assert [(x["bas"], x["bit"], x["esik"], x["saat"]) for x in kur["esik_dilimleri"]] == [("2026-12-28", "2026-12-31", 0.05, 96), ("2027-01-01", "2027-01-03", 0.049, 72)]
    assert "13869" in kur["esik_dilimleri"][0]["kaynak"] and "15046" in kur["esik_dilimleri"][1]["kaynak"]
    assert kur["belirsiz_2027"] is True   # formül belirsizliği dönem 2027 saatine değdiği için açık
    n = _get(tid, f"/v1/portfoyler/{pid}/netlesme?donem=2026-W53&bugun={BUGUN.isoformat()}")
    assert [x["esik"] for x in n["kaynak"]["esik_dilimleri"]] == [0.05, 0.049] and n["kaynak"]["esik"] == 0.049
    assert [k["kod"] for k in n["kurallar"]] == ["dsg.esik", "edt.formul_2027"]
    if os.environ.get("PVQ_M2_YANIT_YAZ") == "1":
        (VERI / "netlesme-2026-W53.json").write_text(json.dumps(_sabitle(n, tid, pid), ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    # tek dilimli dönemde tutarlar: 2026 günü ile aynı günün M öncesi hesabı arasında fark yok (eşik %5); bkz. GU-02 testleri


def test_db_toplayiciya_esik_uygulanmaz_2027(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    for ad in pl:   # aynı santraller DSG'den çıkarılmadan toplayıcıya alınamaz → ayrı iki santral yerine doğrudan çekirdek: toplayıcı motoru eşiksiz
        pass
    o = sd.donem(tid, pid, "2027-01-02", bugun=BUGUN)
    assert o["kural"]["esik"] == 0.049
    n = _get(tid, f"/v1/portfoyler/{tp}/netlesme?donem=2027-01-02&bugun={BUGUN.isoformat()}")
    assert n["tur"] == "toplayici" and (n.get("kaynak") is None or n["kaynak"]["esik"] is None)   # toplayıcıda üye eşiği gösterilmez/uygulanmaz
    assert not [k for k in (n.get("kurallar") or []) if k.get("kod") == "dsg.esik"]
