"""Paket 6 (F-14, F-15, F-12) — GERÇEK API + TimescaleDB: ileri tarihli satır son geçerli ölçümü değiştirmez; yükleme önizlemesi ile kayıt aynı
açıklamayı verir; hiç geçerli satır yoksa 422 ve sıfır yazım; süren dönemde gelecek eksik sayılmaz. Yalnız sentetik veri.

Kaynak: KANIT/D03/04_Tazelik.csv, KANIT/D06_12/06_Olcum/ek_testler. Zamanlar veritabanı saatine (now) göre kurulur; beklenenler elle hesaplanır."""
from __future__ import annotations

import uuid

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami
from pvquant.io.ingestion.transform import ileri_tarihli_metni
from pvquant.services import alarm_service, olcum_uygunluk_service as ou, portfoy_service

TZ = "Europe/Istanbul"


@pytest.fixture
def ortam():
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'p8-f15', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                       "VALUES(:p, :t, 'Güncellik GES', 1000, 1000, 37.87, 32.49, :tz, '{}'::jsonb)"), {"p": pid, "t": tid, "tz": TZ})
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": "admin", "exp": 0}
    try:
        yield tid, pid, TestClient(api_main.app, raise_server_exceptions=False)
    finally:
        api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
        with bakim_baglami() as s:
            for tablo in ("scada_hourly", "ingestion_batches", "plants"):
                s.execute(text(f"DELETE FROM {tablo} WHERE tenant_id=:t"), {"t": tid})
            s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


def _yaz(tid, pid, zamanlar, kw=500.0):
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk, kaynak) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60, 'canli')"),
                  [{"t": tid, "p": pid, "ts": pd.Timestamp(z).to_pydatetime(), "kw": kw} for z in zamanlar])


def _satir(pid):
    with sistem_baglami() as s:
        return [r[0] for r in s.execute(text("SELECT ts_utc FROM scada_hourly WHERE plant_id=:p ORDER BY 1"), {"p": pid})]


def test_db_tek_ileri_tarihli_satir_duran_veri_akisini_taze_gostermez(ortam):
    """60 saat önce duran akış + başka bir yazıcıdan gelmiş tek ileri tarihli satır (3 gün ileride). Eski: son ölçüm = ileri satır, kod «taze»,
    yaş negatif; iletişim kesintisi kuralı da akışı sağlıklı sanıyordu. Yeni: son geçerli ölçüm 60 saat önceki satır; kod «gecikmis»."""
    tid, pid, c = ortam
    simdi = pd.Timestamp.now(tz="UTC").floor("h")
    son_gercek = simdi - pd.Timedelta(hours=60)
    _yaz(tid, pid, [son_gercek - pd.Timedelta(hours=h) for h in range(0, 6)] + [simdi + pd.Timedelta(hours=72)])
    y = c.get(f"/v1/plants/{pid}/summary")
    assert y.status_code == 200, y.text[:300]
    sg = y.json()["saglik"]
    assert pd.Timestamp(sg["son_scada"]) == son_gercek, "son geçerli ölçüm ileri tarihli satır değil"
    vd = sg["veri_durumu"]
    assert vd["kod"] == "gecikmis" and vd["etiket"] == "son ölçüm 2 gün önce" and 60.0 <= vd["yas_saat"] < 61.1 and vd["ileri_tarihli_saat"] == 1
    # portföy satırı aynı sözlükten
    pf = portfoy_service.ozet(tid)
    satir = next(x for x in pf["santraller"] if x["id"] == pid)
    assert pd.Timestamp(satir["son_olcum"]) == son_gercek and satir["veri_durumu"]["kod"] == "gecikmis" and satir["veri_durumu"]["ileri_tarihli_saat"] == 1
    # iletişim kesintisi ölçütü (eşik DEĞİŞMEDİ): ileri tarihli satır duran akışı gizlemez
    with sistem_baglami() as s:
        saat = s.execute(text("SELECT EXTRACT(EPOCH FROM (now() - max(ts_utc) FILTER (WHERE ts_utc <= now())))/3600 FROM scada_hourly WHERE plant_id=:p"), {"p": pid}).scalar()
    assert 60.0 <= float(saat) < 61.1 and "FILTER (WHERE ts_utc <= now())" in __import__("inspect").getsource(alarm_service)


def test_db_yalniz_ileri_tarihli_satir_varsa_olcum_yok_degil_taze_hic_degil(ortam):
    tid, pid, c = ortam
    simdi = pd.Timestamp.now(tz="UTC").floor("h")
    _yaz(tid, pid, [simdi + pd.Timedelta(hours=h) for h in (24, 25)])
    sg = c.get(f"/v1/plants/{pid}/summary").json()["saglik"]
    assert sg["son_scada"] is None and sg["veri_durumu"] == {"kod": "gelecek", "nitelik": "supheli", "etiket": "ölçüm zamanı gelecekte", "yas_saat": None, "ileri_tarihli_saat": 2}


def _dosya(zamanlar):
    return ("ts_utc,power_kw\n" + "".join(f"{pd.Timestamp(z).strftime('%Y-%m-%d %H:%M')},{500 + i}\n" for i, z in enumerate(zamanlar))).encode()


def _gunduz_saatleri(n, gun_once=1):
    """Dünün yerel 10:00'ından başlayan n gündüz saati (UTC)."""
    bas = (pd.Timestamp.now(tz=TZ).normalize() - pd.Timedelta(days=gun_once) + pd.Timedelta(hours=10)).tz_convert("UTC")
    return [bas + pd.Timedelta(hours=h) for h in range(n)]


def test_db_kismi_dosya_onizleme_ve_kayit_ayni_cumle_ileri_satir_yazilmaz(ortam):
    """Dört geçmiş + üç ileri tarihli satır. Kısmi dosya politikası aynı: dosya kabul edilir; ileri tarihli satırlar yazılmaz ve iki uçta da aynı
    cümleyle söylenir. Yüklemeden sonra son geçerli ölçüm geçmişteki son satırdır; tazelik ondan hesaplanır."""
    tid, pid, c = ortam
    gecmis = _gunduz_saatleri(4)
    ileri = [pd.Timestamp.now(tz="UTC").floor("h") + pd.Timedelta(days=3, hours=h) for h in range(3)]
    govde = _dosya(gecmis + ileri)
    pv = c.post(f"/v1/plants/{pid}/scada/preview", files={"dosya": ("o.csv", govde, "text/csv")})
    assert pv.status_code == 200 and ileri_tarihli_metni(3) in pv.json()["notes"], pv.text[:300]
    y = c.post(f"/v1/plants/{pid}/scada", files={"dosya": ("o.csv", govde, "text/csv")}, data={"source_timezone": "UTC"})
    assert y.status_code == 200, y.text[:300]
    assert y.json()["report"]["warnings"] == [ileri_tarihli_metni(3)] and y.json()["transform"]["ileri_tarihli_satir"] == 3 and y.json()["n_satir"] == 4
    assert _satir(pid) == [g.to_pydatetime() for g in gecmis], "yalnız geçmiş satırlar yazıldı"
    sg = c.get(f"/v1/plants/{pid}/summary").json()["saglik"]
    assert pd.Timestamp(sg["son_scada"]) == gecmis[-1] and sg["veri_durumu"]["kod"] == "taze" and "ileri_tarihli_saat" not in sg["veri_durumu"]


def test_db_hic_gecerli_satir_yoksa_422_ve_yazim_yok_iki_ucta_ayni(ortam):
    tid, pid, c = ortam
    ileri = [pd.Timestamp.now(tz="UTC").floor("h") + pd.Timedelta(days=2, hours=h) for h in range(4)]
    govde = _dosya(ileri)
    for uc, alan in (("scada/preview", {}), ("scada", {"source_timezone": "UTC"})):
        y = c.post(f"/v1/plants/{pid}/{uc}", files={"dosya": ("i.csv", govde, "text/csv")}, data=alan)
        assert y.status_code == 422 and y.json()["detail"] == ileri_tarihli_metni(4, tumu=True), (uc, y.text[:300])
    with sistem_baglami() as s:
        assert s.execute(text("SELECT count(*) FROM ingestion_batches WHERE plant_id=:p"), {"p": pid}).scalar() == 0
    assert _satir(pid) == []


def test_db_suren_gunde_gelecek_saatler_eksik_sayilmaz(ortam):
    """F-12, gerçek tablo: bugünün (yerel) tamamlanmış bütün saatleri ölçülü. Eski döküm kalan saatleri «eksik» sayar, kapsama gün içinde düşük
    görünürdü. Yeni: ölçülen = beklenen, kalan saatler «henüz beklenmiyor»; kapalı gün (dün) için sayım değişmez."""
    tid, pid, c = ortam
    simdi = pd.Timestamp.now(tz="UTC")
    gun_bas = pd.Timestamp.now(tz=TZ).normalize().tz_convert("UTC")
    tamam = int((simdi - gun_bas).total_seconds() // 3600)                                               # bugün tamamlanan saat sayısı
    dun = [gun_bas - pd.Timedelta(hours=h) for h in range(1, 25)]
    _yaz(tid, pid, dun[:20] + [gun_bas + pd.Timedelta(hours=h) for h in range(tamam)])
    plant = {"id": pid, "tz": TZ}
    _, bugun = ou.saat_durumlari(tid, plant, gun_bas.to_pydatetime(), (gun_bas + pd.Timedelta(days=1)).to_pydatetime(), simdi=simdi.to_pydatetime())
    assert (bugun["donem_saat"], bugun["beklenen_saat"], bugun["olculdu_saat"], bugun["bekleniyor_saat"]) == (24, tamam, tamam, 24 - tamam)
    assert bugun["dislanan"] == {} and (bugun["kapsama_pct"] == 100.0 if tamam else bugun["kapsama_pct"] is None)
    _, dunku = ou.saat_durumlari(tid, plant, (gun_bas - pd.Timedelta(days=1)).to_pydatetime(), gun_bas.to_pydatetime(), simdi=simdi.to_pydatetime())
    assert (dunku["donem_saat"], dunku["beklenen_saat"], dunku["olculdu_saat"], dunku["bekleniyor_saat"], dunku["dislanan"]) == (24, 24, 20, 0, {"eksik": 4})
    _, ayrimsiz = ou.saat_durumlari(tid, plant, gun_bas.to_pydatetime(), (gun_bas + pd.Timedelta(days=1)).to_pydatetime(), ayir=False)
    assert ayrimsiz["beklenen_saat"] == 24 and ayrimsiz["bekleniyor_saat"] == 0, "ayrımsız çağrı eski sayımı verir (geçmiş tarihli yeniden hesap)"
