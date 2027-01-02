"""P6 V2 testlerinin ortak kurulumu (test dosyası değildir). v2695 göçü ana zincirdedir (26.12.2026): test veritabanına varsayılan `alembic.ini` ile `upgrade head` uygulanır.
Bütün veriler SENTETİKTİR (kurgusal kuruluş, kullanıcı ve santral)."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

KOK = Path(__file__).resolve().parents[1]
TZ = "Europe/Istanbul"
P6_TABLOLAR = ("p6_webhook_teslim", "p6_webhook_abonelik", "p6_bildirim", "p6_bildirim_ayar", "p6_uye_belgesi", "p6_belge", "p6_program_kaydi", "p6_aktarim",
               "p6_erisim_denetim", "p6_erisim_izni")
_SEMA = {"hazir": False}


def sema_kur() -> None:
    """v2695 göçünü (ana zincir) test veritabanına uygular; zaten kuruluysa dokunmaz. Sahip (bakım) bağlantısıyla, ayrı süreçte."""
    if _SEMA["hazir"]:
        return
    from pvquant.db import bakim_baglami
    with bakim_baglami() as s:
        var = s.execute(text("SELECT to_regclass('p6_erisim_izni') IS NOT NULL AND to_regclass('p6_webhook_teslim') IS NOT NULL")).scalar()
    if not var:
        ortam = {**os.environ, "PVQ_DB_URL": os.environ["PVQ_BAKIM_DB_URL"], "PYTHONPATH": f"{KOK / 'src'}{os.pathsep}{KOK}"}
        r = subprocess.run([sys.executable, "-m", "alembic", "-c", str(KOK / "alembic.ini"), "upgrade", "head"], cwd=str(KOK), env=ortam,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
    _SEMA["hazir"] = True


def uygulama() -> FastAPI:
    """P6 uçlarını taşıyan küçük uygulama (ana uygulamada P6 varsayılan kapalıdır; uç envanteri testleri bundan etkilenmez)."""
    from apps.api import p6
    app = FastAPI()
    app.include_router(p6.router_kur())
    return app


class Istemci:
    """Belirli kuruluş + rol + kullanıcıyla istek atar; her istekte kimliği yeniden kurar (dependency_overrides süreç genelidir)."""
    def __init__(self, app: FastAPI, tenant: str, rol: str, sub: str | None = None):
        self.app, self.tenant, self.rol, self.sub = app, str(tenant), rol, sub or str(uuid.uuid4())
        self.c = TestClient(app)

    def _kur(self):
        from apps.api.deps import gecerli_kullanici
        self.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": self.sub, "tenant_id": self.tenant, "role": self.rol, "exp": 0}

    def get(self, url, **kw):
        self._kur(); return self.c.get(url, **kw)

    def post(self, url, **kw):
        self._kur(); return self.c.post(url, **kw)

    def put(self, url, **kw):
        self._kur(); return self.c.put(url, **kw)

    def delete(self, url, **kw):
        self._kur(); return self.c.delete(url, **kw)

    @property
    def aktor(self) -> dict:
        return {"sub": self.sub, "role": self.rol, "tenant_id": self.tenant}


def _profil(kap: float, idx: pd.DatetimeIndex) -> np.ndarray:
    h = idx.tz_convert(TZ).hour.values
    return 0.85 * kap * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None) * ((h >= 6) & (h <= 18))


def veri_yaz(s, tid: str, pid: str, kap: float, ilk_gun: date, son_gun_haric: date, olcum_son_haric: date | None = None, tohum: int = 1, carpan: float = 1.0,
             atla_saat: set | None = None) -> None:
    """Sentetik saatlik ölçüm + gün öncesi tahmin (her yerel gün için bir önceki gün 10:00 UTC yayını). `olcum_son_haric` sonrası ölçüm yazılmaz."""
    idx = pd.date_range(pd.Timestamp(ilk_gun, tz=TZ), pd.Timestamp(son_gun_haric, tz=TZ), freq="h", inclusive="left").tz_convert("UTC")
    rng = np.random.default_rng(tohum)
    p50 = _profil(kap, idx)
    y = np.clip(p50 * carpan + rng.normal(0, 0.04 * kap, len(idx)) * (p50 > 0), 0, None)
    olcum_son = pd.Timestamp(olcum_son_haric or son_gun_haric, tz=TZ)
    satir = [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "kw": float(v)} for t, v in zip(idx, y, strict=True)
             if t < olcum_son and not (atla_saat and t in atla_saat)]
    if satir:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"), satir)
    for g in pd.DatetimeIndex(idx.tz_convert(TZ).normalize().unique()):
        ra = (g - pd.Timedelta(days=1)).tz_convert("UTC").normalize() + pd.Timedelta(hours=10)
        rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) "
                             "VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"), {"t": tid, "p": pid, "ra": ra.to_pydatetime()}).scalar()
        m = (idx >= g.tz_convert("UTC")) & (idx < (g + pd.Timedelta(days=1)).tz_convert("UTC"))
        s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :p50, :p10, :p90)"),
                  [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "p50": float(a), "p10": float(a * 0.8), "p90": float(min(a * 1.2, kap))}
                   for t, a in zip(idx[m], p50[m], strict=True)])


def veri_yaz_toplu(s, tid: str, tohum: int, ilk: date, olcum_son: date, tahmin_son: date) -> dict:
    """Kuruluşun BÜTÜN santralleri için sunucu tarafında üretilen sentetik seriler (6.10 ölçek ölçümü; belirleyici: tohum + santral kimliği + saat özetinden).
    Gece 0'dır (gerçek sıfır), eksik saat yoktur. Yalnız TEST veritabanında kullanılır."""
    from sqlalchemy import text
    prm = {"t": tid, "ilk": ilk, "os": olcum_son, "ts": tahmin_son, "tohum": str(tohum)}
    profil = ("greatest(0.0, 0.85 * p.capacity_kwp * sin((extract(hour FROM g.ts AT TIME ZONE 'Europe/Istanbul') - 6) / 12.0 * pi())) "
              "* (CASE WHEN extract(hour FROM g.ts AT TIME ZONE 'Europe/Istanbul') BETWEEN 6 AND 18 THEN 1 ELSE 0 END)")
    # gün ortak bileşeni (hava) + santrale özgü bileşen: üyeler arasında gerçekçi, tam olmayan bir bağımlılık
    gurultu = ("(1.0 + 0.10 * sin(hashtext(:tohum || to_char(g.ts AT TIME ZONE 'Europe/Istanbul', 'YYYYMMDD'))::float8) "
               "+ 0.05 * sin(hashtext(:tohum || p.id::text || g.ts::text)::float8))")
    n_o = s.execute(text(
        "INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) "
        f"SELECT p.tenant_id, p.id, g.ts, x.v, x.v, 'valid', 60 FROM plants p CROSS JOIN generate_series((CAST(:ilk AS date))::timestamp AT TIME ZONE 'Europe/Istanbul', "
        "((CAST(:os AS date))::timestamp AT TIME ZONE 'Europe/Istanbul') - interval '1 hour', interval '1 hour') AS g(ts) "
        f"CROSS JOIN LATERAL (SELECT greatest(0.0, {profil} * {gurultu}) AS v) x WHERE p.tenant_id = CAST(:t AS uuid)"), prm).rowcount
    s.execute(text(
        "INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) "
        "SELECT p.tenant_id, p.id, ((d.gun - 1)::timestamp AT TIME ZONE 'UTC') + interval '10 hours', 'B', 'barhdadi_bennis', 'acik-nwp', '{}' FROM plants p "
        "CROSS JOIN (SELECT generate_series(CAST(:ilk AS date), CAST(:ts AS date) - 1, interval '1 day')::date AS gun) d WHERE p.tenant_id = CAST(:t AS uuid)"), prm)
    n_t = s.execute(text(
        "INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) "
        f"SELECT p.tenant_id, r.id, p.id, g.ts, y.v, y.v * 0.8, least(y.v * 1.2, p.capacity_kwp) FROM plants p JOIN forecast_runs r ON r.plant_id = p.id "
        "CROSS JOIN LATERAL generate_series(((r.run_at::date + 1)::timestamp AT TIME ZONE 'Europe/Istanbul'), "
        "((r.run_at::date + 2)::timestamp AT TIME ZONE 'Europe/Istanbul') - interval '1 hour', interval '1 hour') AS g(ts) "
        f"CROSS JOIN LATERAL (SELECT {profil} AS v) y WHERE p.tenant_id = CAST(:t AS uuid)"), prm).rowcount
    return {"olcum_satiri": int(n_o), "tahmin_satiri": int(n_t)}


def kurulus_kur(s, ad: str, kullanicilar: dict[str, str]) -> dict:
    """Kuruluş + kullanıcılar ({etiket: rol}). Döner {"tid", "kullanici": {etiket: id}, "eposta": {etiket: adres}}."""
    tid = str(uuid.uuid4())
    s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, :n, 'active')"), {"t": tid, "n": ad})
    kul, ep = {}, {}
    for etiket, rol in kullanicilar.items():
        uid = str(uuid.uuid4()); adres = f"{etiket}.{tid[:8]}@ornek-sentetik.invalid"
        s.execute(text("INSERT INTO users(id, tenant_id, email, pw_hash, role) VALUES(:i, :t, :e, 'x', :r)"), {"i": uid, "t": tid, "e": adres, "r": rol})
        kul[etiket] = uid; ep[etiket] = adres
    return {"tid": tid, "ad": ad, "kullanici": kul, "eposta": ep}


def santral_kur(s, tid: str, ad: str, kap_kwp: float, params: dict | None = None, ac_kw: float | None = None) -> str:
    import json
    pid = str(uuid.uuid4())
    s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) VALUES(:p, :t, :ad, :kap, :ac, 37.0, 32.0, :tz, CAST(:pj AS jsonb))"),
              {"p": pid, "t": tid, "ad": ad, "kap": kap_kwp, "ac": ac_kw, "tz": TZ, "pj": json.dumps(params or {"segment": "lisansli_serbest"})})
    return pid


def temizle(tidler: list[str]) -> None:
    """Sentetik kuruluşların bütün satırlarını bakım bağlamında siler (yalnız test veritabanı)."""
    from pvquant.db import bakim_baglami
    with bakim_baglami() as s:
        prm = {"t": tidler}
        s.execute(text("DELETE FROM p6_erisim_denetim WHERE tenant_id = ANY(CAST(:t AS uuid[])) OR kaynak_tenant_id = ANY(CAST(:t AS uuid[])) OR hedef_tenant_id = ANY(CAST(:t AS uuid[]))"), prm)
        s.execute(text("DELETE FROM p6_erisim_izni WHERE tenant_id = ANY(CAST(:t AS uuid[])) OR kaynak_tenant_id = ANY(CAST(:t AS uuid[]))"), prm)
        for t in ("p6_webhook_teslim", "p6_webhook_abonelik", "p6_bildirim", "p6_bildirim_ayar", "p6_uye_belgesi", "p6_belge", "p6_program_kaydi", "p6_aktarim",
                  "webhooks", "dogrulama_sonuc", "finansal_etki_sonuc", "portfoy_sonuc", "ticari_sozlesme", "portfoy_uyelik", "dsg_grubu", "toplayici_kapsami", "portfoy",
                  "kurulus", "denetim_izi", "forecast_values", "forecast_runs", "scada_hourly", "santral_kunye", "olay", "plants", "users"):
            if s.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": t}).scalar():
                s.execute(text(f"DELETE FROM {t} WHERE tenant_id = ANY(CAST(:t AS uuid[]))"), prm)
        s.execute(text("DELETE FROM tenants WHERE id = ANY(CAST(:t AS uuid[]))"), prm)
