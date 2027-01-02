"""Paket 7 (T-02, T-10, F-06) — GERÇEK API + TimescaleDB: özet, tahmin ucu, genel bakış ve portföy eksik gündüzü AYNI
yardımcıyla ayırt eder. Yalnız sentetik veri; koşu satırları doğrudan arşive yazılır (boş saat = satır yok).

Kurgu (santral zaman dilimi İstanbul; «bugün» veritabanı saatinden): koşu bugünün 00:00'ından başlar, 4 tam gün + 3 gece saati.
  - bugün      : tam
  - yarın      : gündüz satırı YOK, gece satırları 0 kW (KANIT/D05 M04)        → veri yok
  - +2 gün     : öğlen 1 saat satır yok (M07)                                    → kısmi
  - +3 gün     : gerçek sıfır üretim (bütün saatler 0 kW, M09)                   → tam, 0 kWh
  - +4 gün     : yalnız 3 gece saati (ufuk kuyruğu)                              → listede yok
Gündüz maskesi ürünün güneş konumu zincirinden bağımsız formülle kurulur."""
from __future__ import annotations

import datetime as dt
import math
import uuid

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami
from pvquant.services import genel_bakis_service, plant_service, portfoy_service, yanit_onbellegi

TZ, LAT, LON = "Europe/Istanbul", 37.87, 32.49


def _cos_zenit(ts_utc: pd.Timestamp) -> float:
    n = ts_utc.day_of_year
    g = 2 * math.pi * (n - 1) / 365.0
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
           - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eot = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    ha = math.radians((ts_utc.hour * 60 + ts_utc.minute + eot + 4 * LON) / 4.0 - 180.0)
    la = math.radians(LAT)
    return math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha)


def _gunduz(t: pd.Timestamp) -> bool:
    """Saat ortasında güneş ufkun belirgin üstünde (sınır saatleri kurguya alınmaz: iki formül farklı sınıflayabilir)."""
    return _cos_zenit(t + pd.Timedelta(minutes=30)) > 0.03


def _sinirda(t: pd.Timestamp) -> bool:
    return abs(_cos_zenit(t + pd.Timedelta(minutes=30))) <= 0.03


def _kosu_yaz(tid, pid, satirlar: dict):
    rid = str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO forecast_runs(id, tenant_id, plant_id, run_at, mode, model, meteo_source) VALUES(:r, :t, :p, now(), 'A', 'barhdadi_bennis', 'sentetik-test')"),
                  {"r": rid, "t": tid, "p": pid})
        s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :v, :a, :b)"),
                  [{"t": tid, "r": rid, "p": pid, "ts": ts.to_pydatetime(), "v": v, "a": v * 0.8, "b": v * 1.2} for ts, v in satirlar.items()])
    return rid


def _kurgu(bugun: dt.date, eksik: bool = True, kw: float = 400.0) -> tuple[dict, dict]:
    """{ts_utc: kW} ve gün başına beklenen (bağımsız) sayım."""
    bas = pd.Timestamp(bugun).tz_localize(TZ).tz_convert("UTC")
    idx = pd.date_range(bas, periods=4 * 24 + 3, freq="h")
    satirlar, sayim = {}, {}
    for t in idx:
        g = (t.tz_convert(TZ).date() - bugun).days
        gd, sinir = _gunduz(t), _sinirda(t)
        s = sayim.setdefault(g, {"gunduz": 0, "yazilan_gunduz": 0, "toplam": 0.0, "satir": 0})
        v = kw if (gd or sinir) else 0.0
        if sinir:
            v = 0.0     # sınır saati her gün 0 kW satırıyla VAR: gündüz sayılsa da sayılmasa da kapsamı değiştirmez
        if eksik and g == 1 and (gd or sinir):
            s["gunduz"] += 1 if gd else 0
            continue                                            # yarın: gündüz satırı yok (sınır saati de yok)
        if eksik and g == 2 and t.tz_convert(TZ).hour == 12:
            s["gunduz"] += 1
            continue                                            # +2: öğlen saati yok
        if g == 3:
            v = 0.0                                             # +3: gerçek sıfır gün
        satirlar[t] = v
        s["satir"] += 1
        s["toplam"] += v
        if gd:
            s["gunduz"] += 1
            s["yazilan_gunduz"] += 1
    return satirlar, sayim


@pytest.fixture
def ortam():
    tid = str(uuid.uuid4())
    pidler = [str(uuid.uuid4()), str(uuid.uuid4())]
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'p8-t02', 'active')"), {"t": tid})
        for i, pid in enumerate(pidler):
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                           "VALUES(:p, :t, :ad, 1000, 1000, :la, :lo, :tz, '{}'::jsonb)"), {"p": pid, "t": tid, "ad": f"Kapsam GES {i + 1}", "la": LAT, "lo": LON, "tz": TZ})
        bugun = s.execute(text("SELECT (now() AT TIME ZONE :tz)::date"), {"tz": TZ}).scalar()
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": "admin", "exp": 0}
    yanit_onbellegi.temizle()
    try:
        yield tid, pidler, TestClient(api_main.app, raise_server_exceptions=False), bugun
    finally:
        api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
        yanit_onbellegi.temizle()
        with bakim_baglami() as s:
            for tablo in ("forecast_values", "forecast_runs", "plants"):
                s.execute(text(f"DELETE FROM {tablo} WHERE tenant_id=:t"), {"t": tid})
            s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


def test_db_ozet_eksik_gunduzu_sifir_gostermez_ve_gunu_listeden_dusurmez(ortam):
    tid, (pid, _), c, bugun = ortam
    satirlar, sayim = _kurgu(bugun)
    _kosu_yaz(tid, pid, satirlar)
    y = c.get(f"/v1/plants/{pid}/summary")
    assert y.status_code == 200, y.text[:300]
    o = y.json()
    # bugün tam: sayı var olan satırların toplamı (eski hesapla aynı)
    assert o["bugun_kwh"] == pytest.approx(sayim[0]["toplam"], abs=0.001) and o["bugun_kapsam"]["kapsam"] == "tam" and o["bugun_kapsam"]["aciklama"] == ""
    # yarın: gece 0 kW satırları var, gündüz yok → BOŞ ve açıklamalı (eskiden 0.0)
    assert o["yarin_kwh"] is None
    yk = o["yarin_kapsam"]
    assert (yk["kapsam"], yk["neden"], yk["gecerli_gunduz_saat"]) == ("veri_yok", "eksik", 0) and yk["aciklama"] == "gündüz saatleri için tahmin yok (hava verisi eksik)"
    assert yk["beklenen_gunduz_saat"] >= sayim[1]["gunduz"] and yk["saat"] == sayim[1]["satir"] > 0
    # yedi günlük liste: 4 gün; eksik gün yerinde ve boş, kısmi gün işaretli, gerçek sıfır gün 0; ufuk kuyruğu yok
    gunler, gk_ = o["gunler"], o["gunler_kapsam"]
    assert [g["etiket"] for g in gunler][:2] == ["BUGÜN", "YARIN"] and len(gunler) == len(gk_) == 4
    assert all(set(g) == {"etiket", "mwh"} for g in gunler), "gunler satırının biçimi değişmedi; kapsam ayrı dizide"
    assert gunler[1]["mwh"] is None and gk_[1]["kapsam"] == "veri_yok"
    k2 = gk_[2]
    assert k2["kapsam"] == "kismi" and k2["beklenen_gunduz_saat"] - k2["gecerli_gunduz_saat"] == 1 and k2["aciklama"] == f"kısmi: {k2['gecerli_gunduz_saat']}/{k2['beklenen_gunduz_saat']} gündüz saati"
    assert gunler[2]["mwh"] == pytest.approx(sayim[2]["toplam"] / 1000.0, abs=0.001)
    assert gunler[3]["mwh"] == 0.0 and gk_[3]["kapsam"] == "tam"
    assert o["hafta_kapsam"] == {"gun": 4, "tam": 2, "kismi": 1, "veri_yok": 1}
    assert o["hafta_mwh"] == pytest.approx((sayim[0]["toplam"] + sayim[2]["toplam"]) / 1000.0, abs=0.001)
    assert o["anlati"] is None or "yarın" not in o["anlati"].lower()


def test_db_tam_kosuda_ozet_sayilari_eski_hesapla_ayni(ortam):
    tid, (pid, _), c, bugun = ortam
    satirlar, sayim = _kurgu(bugun, eksik=False)
    _kosu_yaz(tid, pid, satirlar)
    o = c.get(f"/v1/plants/{pid}/summary").json()
    assert o["bugun_kwh"] == pytest.approx(sayim[0]["toplam"], abs=0.001) and o["yarin_kwh"] == pytest.approx(sayim[1]["toplam"], abs=0.001)
    assert o["bugun_kapsam"]["kapsam"] == o["yarin_kapsam"]["kapsam"] == "tam"
    # gerçek sıfır gün (+3) artık listede 0 olarak durur; öbür günler eski toplamlarıyla
    assert [g["mwh"] for g in o["gunler"]] == [pytest.approx(sayim[i]["toplam"] / 1000.0, abs=0.001) for i in range(4)]
    assert o["hafta_kapsam"] == {"gun": 4, "tam": 4, "kismi": 0, "veri_yok": 0}


def test_db_tahmin_ucu_gun_kapsamini_ayni_yardimcidan_verir(ortam):
    tid, (pid, _), c, bugun = ortam
    satirlar, sayim = _kurgu(bugun)
    _kosu_yaz(tid, pid, satirlar)
    y = c.get(f"/v1/plants/{pid}/forecast?hours=384")
    assert y.status_code == 200, y.text[:300]
    f = y.json()
    assert f["hours"] == len(satirlar)
    gk = {g["gun"]: g for g in f["gun_kapsami"]}
    gun = lambda i: (bugun + dt.timedelta(days=i)).isoformat()   # noqa: E731
    assert list(gk) == [gun(i) for i in range(5)], "satırsız gündüz günü ve ufuk kuyruğu dâhil pencerenin bütün günleri"
    assert (gk[gun(0)]["kapsam"], gk[gun(1)]["kapsam"], gk[gun(2)]["kapsam"], gk[gun(3)]["kapsam"]) == ("tam", "veri_yok", "kismi", "tam")
    assert gk[gun(1)]["p50_kwh"] is None and gk[gun(3)]["p50_kwh"] == 0.0 and gk[gun(2)]["p50_kwh"] == pytest.approx(sayim[2]["toplam"], abs=0.1)
    assert (gk[gun(4)]["kapsam"], gk[gun(4)]["neden"]) == ("veri_yok", "ufuk")
    # özet ile aynı sözlük (tek yardımcı)
    o = c.get(f"/v1/plants/{pid}/summary").json()
    for alan in ("kapsam", "gecerli_gunduz_saat", "beklenen_gunduz_saat", "neden", "aciklama"):
        assert o["yarin_kapsam"][alan] == gk[gun(1)][alan] and o["gunler_kapsam"][2][alan] == gk[gun(2)][alan]
    # pencere kesimi (hours) eksik saat sayılmaz: kapsam koşunun tamamından
    f24 = c.get(f"/v1/plants/{pid}/forecast?hours=30").json()
    assert f24["gun_kapsami"][0]["kapsam"] == "tam"


def test_db_genel_bakis_karti_eksik_gunduzde_bos_ve_aciklamali(ortam):
    tid, (pid, _), c, bugun = ortam
    satirlar, sayim = _kurgu(bugun)
    _kosu_yaz(tid, pid, satirlar)
    plant = plant_service.getir(tid, pid)
    g = genel_bakis_service.ozet(tid, plant)
    yarin = g["yarin"]
    assert yarin["beklenen_kwh"] is None and yarin["beklenen_saat"] == sayim[1]["satir"]
    assert yarin["beklenen_kapsam"]["kapsam"] == "veri_yok" and yarin["beklenen_kapsam"]["neden"] == "eksik"
    b = g["bugun"]
    assert b["beklenen_kwh"] == pytest.approx(sayim[0]["toplam"], abs=0.1) and b["beklenen_kapsam"] is None


def test_db_portfoy_bir_santral_eksikken_toplam_tam_gosterilmez(ortam):
    tid, (p1, p2), c, bugun = ortam
    eksikli, s1 = _kurgu(bugun)
    tam, s2 = _kurgu(bugun, eksik=False, kw=300.0)
    _kosu_yaz(tid, p1, eksikli)
    _kosu_yaz(tid, p2, tam)
    pf = portfoy_service.ozet(tid)
    satir = {r["id"]: r for r in pf["santraller"]}
    # bugün: iki santral de tam → toplam sayı ve «tam»
    assert satir[p1]["bugun_kapsam"]["kapsam"] == satir[p2]["bugun_kapsam"]["kapsam"] == "tam"
    assert pf["toplam"]["bugun_kwh"] == pytest.approx(s1[0]["toplam"] + s2[0]["toplam"], abs=0.2) and pf["toplam"]["bugun_kapsam"] == "tam"
    # yarın: 1. santralın gündüzü yok → satır boş, toplam boş (kalan santralın sayısı toplam diye yazılmaz)
    assert satir[p1]["yarin_kwh"] is None and satir[p1]["yarin_kapsam"] is None
    assert satir[p2]["yarin_kwh"] == pytest.approx(s2[1]["toplam"], abs=0.1)
    assert pf["toplam"]["yarin_kwh"] is None and pf["toplam"]["yarin_kapsam"] is None


def test_db_portfoy_kismi_santral_toplami_kismi_isaretler(ortam, monkeypatch):
    """«Yarın» kısmi olsun diye kurgu bir gün kaydırılır: 1. santralın yarını öğlen 1 saat eksik."""
    tid, (p1, p2), c, bugun = ortam
    eksikli, s1 = _kurgu(bugun - dt.timedelta(days=1))
    tam, s2 = _kurgu(bugun - dt.timedelta(days=1), eksik=False, kw=300.0)
    _kosu_yaz(tid, p1, eksikli)
    _kosu_yaz(tid, p2, tam)
    pf = portfoy_service.ozet(tid)
    satir = {r["id"]: r for r in pf["santraller"]}
    yk = satir[p1]["yarin_kapsam"]
    assert yk["kapsam"] == "kismi" and yk["beklenen_gunduz_saat"] - yk["gecerli_gunduz_saat"] == 1
    assert satir[p1]["yarin_kwh"] == pytest.approx(s1[2]["toplam"], abs=0.1)
    assert pf["toplam"]["yarin_kwh"] == pytest.approx(s1[2]["toplam"] + s2[2]["toplam"], abs=0.2)
    assert pf["toplam"]["yarin_kapsam"] == "kismi" and pf["toplam"]["yarin_kismi_santral"] == 1
    # bugün (kurgunun «yarın»ı): 1. santralın gündüzü yok → toplam boş
    assert satir[p1]["bugun_kwh"] is None and pf["toplam"]["bugun_kwh"] is None and pf["toplam"]["bugun_kapsam"] is None
    y = c.get("/v1/portfoy")
    assert y.status_code == 200 and y.json()["toplam"]["yarin_kapsam"] == "kismi"
