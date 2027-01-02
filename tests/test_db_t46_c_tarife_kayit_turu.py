"""T4.6 C (B6) — tarife baz yılının kaydetme / okuma / yeniden düzenleme turu. Gerçek TimescaleDB, gerçek HTTP uçları (yerel test istemcisi).

Ayar ekranının akışı birebir canlandırılır: ekran tarifeyi GET ile okur, okuduğu nesnenin TAMAMINI durumunda tutar, kullanıcı bir alanı değiştirir ve
nesnenin tamamını PUT ile geri yollar (web/src/features/santralim/Santralim.tsx: setTarife(t) → { ...tarife, [alan]: değer } → api.tarifeAyarla(plantId, tarife)).
Ekranda baz yılı için giriş kutusu yoktur; alan bu turda «gizli» taşınır. Sentetik tek kiracı; her test kendi kaydını kurar ve siler. Ağ yok.
"""
from __future__ import annotations

import json
import uuid

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.services import plant_service, tarife_service

TZ = "Europe/Istanbul"
YILLAR = ["2026-07-01T12:00:00+03:00", "2027-07-01T12:00:00+03:00", "2028-07-01T12:00:00+03:00"]


@pytest.fixture()
def ortam():
    tid, pid, eski_pid = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    eski_tarife = {"tip": "sabit", "tl_mwh": 1000.0, "eskalasyon_yillik": 0.1}   # baz alanı olmayan eski kayıt
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 't46-c', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, 'T46 C GES', 1000, 37.0, 32.0, :tz, CAST(:pj AS jsonb))"),
                  {"p": pid, "t": tid, "tz": TZ, "pj": json.dumps({"segment": "lisansli_serbest", "piyasa_katilimcisi": "K-C"})})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, 'T46 C ESKI GES', 1000, 37.0, 32.0, :tz, CAST(:pj AS jsonb))"),
                  {"p": eski_pid, "t": tid, "tz": TZ, "pj": json.dumps({"segment": "lisansli_serbest", "tarife": eski_tarife})})
    c = TestClient(api_main.app)

    def rol(r):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "00000000-0000-4000-8000-0000000000c1", "tenant_id": tid, "role": r, "exp": 0}
    rol("editor")
    yield {"tid": tid, "pid": pid, "eski_pid": eski_pid, "c": c, "rol": rol, "eski_tarife": eski_tarife}
    api_main.app.dependency_overrides.clear()
    with bakim_baglami() as s:
        for t in ("denetim_izi", "plants"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
        s.execute(text("DELETE FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": tid})


def _kayitli(tid, pid) -> dict | None:
    """Veritabanındaki ham kayıt (uçtan bağımsız)."""
    with tenant_baglami(tid) as s:
        pj = s.execute(text("SELECT params_json FROM plants WHERE id = CAST(:p AS uuid)"), {"p": pid}).scalar()
    return (pj or {}).get("tarife")


def _fiyatlar(t: dict) -> list[float]:
    idx = pd.DatetimeIndex([pd.Timestamp(z) for z in YILLAR]).tz_convert("UTC")
    return [round(float(v), 6) for v in tarife_service.yapi(t).fiyat(idx)]


def test_kaydet_oku_yeniden_duzenle_turu_baz_yilini_korur(ortam):
    c, pid, tid = ortam["c"], ortam["pid"], ortam["tid"]
    # 1) kaydet
    r = c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10, "baz_yili": 2027}})
    assert r.status_code == 200 and r.json()["tarife"] == {"tip": "sabit", "tl_mwh": 1000.0, "baz_yili": 2027, "eskalasyon_yillik": 0.1}
    assert _kayitli(tid, pid)["baz_yili"] == 2027 and isinstance(_kayitli(tid, pid)["baz_yili"], int)
    # 2) oku (ekranın yüklediği nesne)
    ekran = c.get(f"/v1/plants/{pid}/tarife").json()["tarife"]
    assert ekran["baz_yili"] == 2027 and _fiyatlar(ekran) == [1000.0, 1000.0, 1100.0]
    # 3) yeniden düzenle: kullanıcı yalnız fiyatı değiştirir; ekran nesnenin tamamını geri yollar (baz yılı gizli alan)
    r = c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {**ekran, "tl_mwh": 1200}})
    assert r.status_code == 200 and r.json()["tarife"]["baz_yili"] == 2027 and r.json()["tarife"]["tl_mwh"] == 1200.0
    assert _fiyatlar(c.get(f"/v1/plants/{pid}/tarife").json()["tarife"]) == [1200.0, 1200.0, 1320.0]
    # 4) tarife tipini değiştirip geri almak da yılı silmez (ekran durumu bütün alanları taşır)
    ekran = c.get(f"/v1/plants/{pid}/tarife").json()["tarife"]
    r = c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {**ekran, "tip": "cok_zamanli", "gunduz_tl_mwh": 1000, "puant_tl_mwh": 2000, "gece_tl_mwh": 500}})
    assert r.status_code == 200 and r.json()["tarife"]["baz_yili"] == 2027 and r.json()["tarife"]["tip"] == "cok_zamanli"
    # 5) viewer okuyabilir, yazamaz; kayıt aynı kalır
    ortam["rol"]("viewer")
    assert c.get(f"/v1/plants/{pid}/tarife").json()["tarife"]["baz_yili"] == 2027
    assert c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1, "baz_yili": 2030}}).status_code == 403
    assert _kayitli(tid, pid)["baz_yili"] == 2027


@pytest.mark.parametrize("ham", ["true", "false", '"2027"', "2027.0", "2027.5", "null", "1e999", "1999", "2101", "9999", "0", "-2027", "[2027]"])
def test_gecersiz_baz_yili_422_verir_ve_mevcut_ayari_bozmaz(ortam, ham):
    c, pid, tid = ortam["c"], ortam["pid"], ortam["tid"]
    assert c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10, "baz_yili": 2027}}).status_code == 200
    once = _kayitli(tid, pid)
    govde = '{"tarife": {"tip": "sabit", "tl_mwh": 1500, "eskalasyon_yillik": 0.2, "baz_yili": %s}}' % ham
    r = c.put(f"/v1/plants/{pid}/tarife", content=govde, headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "baz_yili" in r.text, (ham, r.status_code, r.text[:200])
    assert _kayitli(tid, pid) == once == {"tip": "sabit", "tl_mwh": 1000.0, "baz_yili": 2027, "eskalasyon_yillik": 0.1}   # fiyat ve oran da değişmedi


def test_eski_kayit_toplu_yazilmaz_ve_2026_bazi_surer(ortam):
    c, eski, tid = ortam["c"], ortam["eski_pid"], ortam["tid"]
    okunan = c.get(f"/v1/plants/{eski}/tarife").json()["tarife"]
    assert okunan == ortam["eski_tarife"] and "baz_yili" not in okunan          # okumak yıl eklemez
    assert _kayitli(tid, eski) == ortam["eski_tarife"]
    assert _fiyatlar(okunan) == [1000.0, 1100.0, 1210.0]                         # eski hesabın 2026 bazı
    assert tarife_service.artis_ozeti(okunan)["baz_yili_kaynak"] == "varsayim" and tarife_service.artis_ozeti(okunan)["baz_yili"] == 2026
    # ekrandan aynen yeniden kaydetmek de yıl UYDURMAZ (bugünün yılı seçilmez)
    r = c.put(f"/v1/plants/{eski}/tarife", json={"tarife": {**okunan, "tl_mwh": 1000}})
    assert r.status_code == 200 and "baz_yili" not in r.json()["tarife"] and "baz_yili" not in _kayitli(tid, eski)
    assert _fiyatlar(_kayitli(tid, eski)) == [1000.0, 1100.0, 1210.0]


def test_ilgisiz_ayar_duzenlemesi_baz_yilini_silmez(ortam):
    c, pid, tid = ortam["c"], ortam["pid"], ortam["tid"]
    assert c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10, "baz_yili": 2027}}).status_code == 200
    beklenen = {"tip": "sabit", "tl_mwh": 1000.0, "baz_yili": 2027, "eskalasyon_yillik": 0.1}
    # başka bir santral ayarı (sayaç ayarı ucu) ve doğrudan birleştirme: tarife nesnesi aynen kalır
    r = c.put(f"/v1/plants/{pid}/sayac-ayar", json={"uzlastirma_girdi": "sayac"})
    assert r.status_code == 200 and _kayitli(tid, pid) == beklenen
    plant_service.params_birlestir(tid, pid, luy_istisna=True)
    assert _kayitli(tid, pid) == beklenen
    with tenant_baglami(tid) as s:
        pj = s.execute(text("SELECT params_json FROM plants WHERE id = CAST(:p AS uuid)"), {"p": pid}).scalar()
    assert pj["uzlastirma_girdi"] == "sayac" and pj["luy_istisna"] is True and pj["piyasa_katilimcisi"] == "K-C"


def test_put_tam_degistirme_sozlesmesi_ve_kaldirma(ortam):
    """PUT tarife nesnesinin TAMAMINI değiştirir (null → kaldırır) — bu kısım korunur. RC8 ek düzeltme 1 (21.12.2026, sahip kararı):
    kayıtlı baz yılı VARKEN yılı taşımayan bir gövde yılı sessizce silip hesabı 2026 bazına çeviremez → açıklayıcı 422, kayıt değişmez.
    Yılı bilerek 2026 yapmak için istemci baz_yili=2026 gönderir. Kayıtlı yıl yoksa (ilk kayıt, eski kayıt, kaldırma sonrası) yılsız gövde 200'dür."""
    c, pid, tid, eski_pid = ortam["c"], ortam["pid"], ortam["tid"], ortam["eski_pid"]
    assert c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10, "baz_yili": 2027}}).status_code == 200
    assert _fiyatlar(_kayitli(tid, pid)) == [1000.0, 1000.0, 1100.0]
    # eski istemci: yıl alanını atlar → 422; kayıt, fiyatlar ve diğer alanlar değişmez (2028 hâlâ 1.100)
    r = c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1250, "eskalasyon_yillik": 0.10}})
    assert r.status_code == 422, r.text
    assert "baz_yili" in r.json()["detail"] and "2027" in r.json()["detail"] and "2026" in r.json()["detail"], "istemciye kayıtlı yıl ve bilerek 2026 seçeneği söylenir"
    k = _kayitli(tid, pid)
    assert k == {"tip": "sabit", "tl_mwh": 1000.0, "eskalasyon_yillik": 0.1, "baz_yili": 2027} and _fiyatlar(k) == [1000.0, 1000.0, 1100.0]
    # boş nesne ve null yıl korumayı aşamaz
    assert c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {}}).status_code == 422
    assert c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10, "baz_yili": None}}).status_code == 422
    assert _kayitli(tid, pid) == k
    # bilerek 2026: açık alanla kabul edilir, hesap 2026 bazına döner
    r = c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10, "baz_yili": 2026}})
    assert r.status_code == 200 and r.json()["tarife"]["baz_yili"] == 2026 and _fiyatlar(_kayitli(tid, pid)) == [1000.0, 1100.0, 1210.0]
    # açık kaldırma çalışır; kaldırma sonrası yılsız gövde yeniden 200 (kayıtlı yıl yok → 2026 varsayımı)
    assert c.put(f"/v1/plants/{pid}/tarife", json={"tarife": None}).json() == {"tarife": None} and _kayitli(tid, pid) is None
    r = c.put(f"/v1/plants/{pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1000, "eskalasyon_yillik": 0.10}})
    assert r.status_code == 200 and "baz_yili" not in r.json()["tarife"] and _fiyatlar(_kayitli(tid, pid)) == [1000.0, 1100.0, 1210.0]
    # eski kayıt (yıl alanı hiç yok): yılsız gövde 200, geçmiş kayda yıl yazılmaz
    r = c.put(f"/v1/plants/{eski_pid}/tarife", json={"tarife": {"tip": "sabit", "tl_mwh": 1100, "eskalasyon_yillik": 0.10}})
    assert r.status_code == 200 and "baz_yili" not in _kayitli(tid, eski_pid)
