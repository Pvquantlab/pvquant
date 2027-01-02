"""Sıra 06 (01.01.2027) — KVKK arka ucu: göç v2696, kişisel veri dışa aktarma, anonimleştirme, `denetim_izi` maskeleme, aydınlatma onayı,
başvuru silme / saklama, başarısız girişte kayıtsız adres özeti, paylaşımda firma adı ifşasının kapanması.

DB'li testler (PVQ_DB_URL test DB; CI düzeni pvq_api rolü, temizlik PVQ_BAKIM_DB_URL sahibiyle). Her test kendi iki kiracısını kurar ve siler.
Koşu: PVQ_DB_URL=<test DB> PVQ_BAKIM_DB_URL=<sahip> PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/test_kvkk_sira06.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
import apps.api.yonetim as api_yonetim
from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.services import auth_service as au
from pvquant.services import (
    basvuru_service,
    denetim_service,
    kvkk_metin,
    kvkk_service,
    platform_service,
)
from pvquant.services import paylasim_service as pay


def _db_var() -> bool:
    try:
        with sistem_baglami() as s:
            s.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


db = pytest.mark.skipif(not _db_var(), reason="test DB yok (PVQ_DB_URL)")
SINAMA_METNI = "Sınama aydınlatma metni — yalnız test içindir; gerçek metin değildir."


def _baslik(uid: str, tid: str, rol: str, sv: int = 0, **ek) -> dict:
    g = {"sub": uid, "tenant_id": tid, "role": rol, "sv": sv, "exp": dt.datetime.now(dt.UTC) + dt.timedelta(hours=1), **ek}
    return {"Authorization": "Bearer " + jwt.encode(g, au._sir(), algorithm="HS256")}


def _platform_baslik(monkeypatch, rol: str = "sahip", email: str = "personel@pvq.test") -> dict:
    sub = str(uuid.uuid4())
    monkeypatch.setattr(platform_service, "oturum_durumu", lambda s: {"aktif": True, "sv": 0, "rol": rol, "email": email, "totp_aktif": True})
    g = {"sub": sub, "kapsam": "platform", "sv": 0, "exp": dt.datetime.now(dt.UTC) + dt.timedelta(hours=1)}
    return {"Authorization": "Bearer " + jwt.encode(g, au._sir(), algorithm="HS256")}


def _bir(sql: str, **p):
    with sistem_baglami() as s:
        return s.execute(text(sql), p).first()


def _izler(tenant_id: str, eylem: str | None = None) -> list:
    with sistem_baglami() as s:
        return s.execute(text(
            "SELECT id, kapsam, aktor_id, aktor_eposta, eylem, nesne_tur, nesne_id, ayrinti, ip, zaman FROM denetim_izi "
            "WHERE tenant_id = CAST(:t AS uuid) AND (CAST(:e AS text) IS NULL OR eylem = :e) ORDER BY id"), {"t": tenant_id, "e": eylem}).mappings().all()


@pytest.fixture
def k(monkeypatch):
    """İki kiracı: A (yönetici, üye [editör; adresi `+` ve `.` taşır], izleyici, bir santral) ve B (tek yönetici, bir santral)."""
    monkeypatch.setenv("PVQ_JWT_SECRET", "sira06-test-sirri-0123456789abcdef")
    monkeypatch.delenv("PVQ_KVKK_ONAY_ZORUNLU", raising=False)
    monkeypatch.setattr(api_main, "paylasimli_sinir", lambda *a, **kw: None)
    monkeypatch.setattr(api_yonetim, "paylasimli_sinir", lambda *a, **kw: None)
    au.oturum_onbellegi_dusur()
    kvkk_service.onay_onbellegi_dusur()
    iz = uuid.uuid4().hex[:8]
    o = {"iz": iz, "a": str(uuid.uuid4()), "b": str(uuid.uuid4()), "yon": str(uuid.uuid4()), "uye": str(uuid.uuid4()), "izl": str(uuid.uuid4()),
         "byon": str(uuid.uuid4()), "pa": str(uuid.uuid4()), "pb": str(uuid.uuid4()),
         "yon_e": f"yon-{iz}@ornek.invalid", "uye_e": f"ad.soyad+etiket{iz}@ornek.invalid", "izl_e": f"izl-{iz}@ornek.invalid",
         "byon_e": f"byon-{iz}@ornek.invalid", "b_firma": f"SIRA06GIZLI{iz}-firma", "a_firma": f"sira06-A-{iz}"}
    pj = {"alarm_alicilar": [o["uye_e"].upper(), f"baska-{iz}@ornek.invalid"], "baska_ayar": 7,
          "rapor_gonderim": {"aktif": True, "gun": 5, "alicilar": [o["uye_e"], f"rapor-{iz}@ornek.invalid"]}}
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name) VALUES(:a, :an), (:b, :bn)"), {"a": o["a"], "an": o["a_firma"], "b": o["b"], "bn": o["b_firma"]})
        for uid, tid, e, rol in ((o["yon"], o["a"], o["yon_e"], "admin"), (o["uye"], o["a"], o["uye_e"], "editor"),
                                 (o["izl"], o["a"], o["izl_e"], "viewer"), (o["byon"], o["b"], o["byon_e"], "admin")):
            s.execute(text("INSERT INTO users(id, tenant_id, email, pw_hash, role) VALUES(:u, :t, :e, :h, :r)"),
                      {"u": uid, "t": tid, "e": e, "h": f"HASHGIZLI{iz}", "r": rol})
        for pid, tid, ad, j in ((o["pa"], o["a"], f"sira06-A-santral-{iz}", pj), (o["pb"], o["b"], f"SIRA06GIZLI{iz}-santral", {})):
            s.execute(text("INSERT INTO plants(id, tenant_id, name, lat, lon, tz, capacity_kwp, params_json) "
                           "VALUES(:p, :t, :n, 37.9, 32.5, 'Europe/Istanbul', 1000, CAST(:j AS jsonb))"),
                      {"p": pid, "t": tid, "n": ad, "j": json.dumps(j)})
    yield o
    au.oturum_onbellegi_dusur()
    kvkk_service.onay_onbellegi_dusur()
    ab = {"a": o["a"], "b": o["b"], "e": f"%{iz}%"}
    with bakim_baglami() as s:   # denetim_izi ve kvkk_onay yalnız ekleme: temizlik sahip bağlamında
        s.execute(text("DELETE FROM denetim_izi WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid)) OR aktor_eposta LIKE :e OR ayrinti::text LIKE :e"), ab)
        s.execute(text("DELETE FROM kvkk_onay WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), ab)
        s.execute(text("DELETE FROM paylasim_denetim WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), ab)
    with sistem_baglami() as s:
        s.execute(text("DELETE FROM paylasimlar WHERE kaynak_tenant IN (CAST(:a AS uuid), CAST(:b AS uuid))"), ab)
        for tablo in ("kurtarma_kodlari", "parola_sifirlama", "user_groups"):
            s.execute(text(f"DELETE FROM {tablo} WHERE user_id IN (SELECT id FROM users WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid)))"), ab)
        s.execute(text("DELETE FROM plant_groups WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), ab)
        s.execute(text("DELETE FROM vitrin_basvurulari WHERE eposta LIKE :e OR santral_adi LIKE :e"), ab)
        s.execute(text("DELETE FROM plants WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), ab)
        s.execute(text("DELETE FROM users WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), ab)
        s.execute(text("DELETE FROM tenants WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), ab)


def _kisisel_iz_kur(o) -> dict:
    """Üyenin sırları, izleri, paylaşımı, onayı ve grup üyeliği: dışa aktarma ve anonimleştirme testlerinin ortak verisi."""
    iz = o["iz"]
    with sistem_baglami() as s:
        s.execute(text("UPDATE users SET totp_secret = :x, totp_aktif = true, last_login = now() WHERE id = :u"), {"x": f"TOTPGIZLI{iz}", "u": o["uye"]})
        s.execute(text("INSERT INTO kurtarma_kodlari(user_id, kod_hash) VALUES(:u, :h)"), {"u": o["uye"], "h": f"KURTARMAGIZLI{iz}"})
        s.execute(text("INSERT INTO parola_sifirlama(user_id, token_hash, expires_at) VALUES(:u, :h, now() + interval '1 hour')"),
                  {"u": o["uye"], "h": f"SIFIRLAMAGIZLI{iz}"})
        gid = s.execute(text("INSERT INTO plant_groups(tenant_id, name) VALUES(:t, :n) RETURNING id"), {"t": o["a"], "n": f"grup-{iz}"}).scalar()
        s.execute(text("INSERT INTO user_groups(user_id, group_id) VALUES(:u, :g)"), {"u": o["uye"], "g": gid})
        s.execute(text("INSERT INTO vitrin_basvurulari(eposta, santral_adi, kaynak) VALUES(:e, :n, 'talep')"), {"e": o["uye_e"], "n": f"talep-{iz}"})
        s.execute(text("INSERT INTO paylasimlar(kaynak_tenant, hedef_tenant, plant_id, izinler, olusturan) "
                       "VALUES(:a, :b, :p, CAST(:i AS jsonb), :u)"), {"a": o["a"], "b": o["b"], "p": o["pa"], "i": json.dumps(["tahmin:oku"]), "u": o["uye"]})
        s.execute(text("INSERT INTO paylasim_denetim(tenant_id, kullanici, kullanici_tenant, eylem, plant_id, sonuc, not_) "
                       "VALUES(:a, :u, :a, 'paylas', :p, 'izin', '→ [tahmin:oku]')"), {"a": o["a"], "u": o["uye"], "p": o["pa"]})
    with tenant_baglami(o["a"]) as s:
        s.execute(text("INSERT INTO kvkk_onay(tenant_id, user_id, metin_surumu, metin_sha256, ip) VALUES(:t, :u, 'v0.9-sinama', :h, '203.0.113.9')"),
                  {"t": o["a"], "u": o["uye"], "h": "a" * 64})
    kaydet = denetim_service.kaydet
    assert kaydet("musteri", "santral_guncelle", aktor_id=o["uye"], aktor_eposta=o["uye_e"], tenant_id=o["a"], nesne_tur="plant", nesne_id=o["pa"],
                  ayrinti={"alan": "kapasite"}, ip="203.0.113.7")
    assert kaydet("musteri", "takim_ekle", aktor_id=o["yon"], tenant_id=o["a"], nesne_tur="user", nesne_id=o["uye"],
                  ayrinti={"email": o["uye_e"], "rol": "editor", "not": f"Büyük harf: {o['uye_e'].upper()}"}, ip="203.0.113.8")
    assert kaydet("musteri", "takim_ekle", aktor_id=o["yon"], tenant_id=o["a"], nesne_tur="user", nesne_id=o["izl"],   # benzer ama BAŞKA adresler: maskelenmemeli
                  ayrinti={"email": "x" + o["uye_e"], "diger": o["uye_e"] + ".tr", "sahip": o["izl_e"]})
    assert kaydet("musteri", "giris_basarisiz", aktor_eposta=o["uye_e"], tenant_id=o["a"], ayrinti={"ikinci_adim_denendi": False}, ip="198.51.100.4")
    assert kaydet("musteri", "paylasim_ekle", aktor_id=o["byon"], tenant_id=o["b"], nesne_tur="paylasim", ayrinti={"hedef_eposta": o["uye_e"]})
    return {"grup": str(gid)}


# ====================================================================================================== göç: tablo + işlev yetkileri
@db
def test_goc_kvkk_onay_yalniz_ekleme_ve_maskeleme_islevi_yetkileri():
    with sistem_baglami() as s:
        assert s.execute(text("SELECT version_num FROM alembic_version")).scalar() == "v2696_kvkk_sira06"
        rls = s.execute(text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = 'kvkk_onay'")).first()
        assert tuple(rls) == (True, True)
        for rol in ("pvq_app", "pvq_api"):
            yetki = {y: s.execute(text("SELECT has_table_privilege(:r, 'kvkk_onay', :y)"), {"r": rol, "y": y}).scalar()
                     for y in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")}
            assert yetki == {"SELECT": True, "INSERT": True, "UPDATE": False, "DELETE": False, "TRUNCATE": False}, (rol, yetki)
        f = s.execute(text("SELECT prosecdef, proconfig FROM pg_proc WHERE proname = 'kvkk_kisi_maskele'")).first()
        assert f.prosecdef is True and "search_path=public" in (f.proconfig or [])
        imza = "kvkk_kisi_maskele(uuid, text, uuid)"                       # 02.01.2027 (O1): üçüncü bağımsız değişken = kiracı süzgeci
        assert s.execute(text("SELECT count(*) FROM pg_proc WHERE proname = 'kvkk_kisi_maskele'")).scalar() == 1   # eski imza kalmadı
        assert s.execute(text("SELECT has_function_privilege('pvq_api', :f, 'EXECUTE')"), {"f": imza}).scalar() is True
        assert s.execute(text("SELECT has_function_privilege('pvq_app', :f, 'EXECUTE')"), {"f": imza}).scalar() is False
        assert s.execute(text("SELECT has_function_privilege('public', :f, 'EXECUTE')"), {"f": imza}).scalar() is False
        for rol in ("pvq_app", "pvq_api"):   # denetim izi uygulama rolleriyle hâlâ değiştirilemez: maskelemenin TEK yolu işlevdir
            assert s.execute(text("SELECT has_table_privilege(:r, 'denetim_izi', 'UPDATE')"), {"r": rol}).scalar() is False


@db
def test_kvkk_onay_rls_kiraci_yalitimi_ve_degistirilemezlik(k):
    ekle = "INSERT INTO kvkk_onay(tenant_id, user_id, metin_surumu, metin_sha256) VALUES(:t, :u, 'v0.9-sinama', :h)"
    with tenant_baglami(k["a"]) as s:
        s.execute(text(ekle), {"t": k["a"], "u": k["yon"], "h": "b" * 64})
    with tenant_baglami(k["b"]) as s:
        s.execute(text(ekle), {"t": k["b"], "u": k["byon"], "h": "c" * 64})
    with tenant_baglami(k["a"]) as s:
        gorunen = {str(r.user_id) for r in s.execute(text("SELECT user_id FROM kvkk_onay"))}
    assert gorunen == {k["yon"]}                                     # A bağlamı B'nin onayını görmez
    with pytest.raises(Exception, match="row-level security"):       # A bağlamı B adına onay yazamaz
        with tenant_baglami(k["a"]) as s:
            s.execute(text(ekle), {"t": k["b"], "u": k["byon"], "h": "d" * 64})
    for baglam in (lambda: tenant_baglami(k["a"]), sistem_baglami):   # iki uygulama rolü de satırı değiştiremez / silemez
        for sql in ("UPDATE kvkk_onay SET metin_sha256 = :h WHERE user_id = :u", "DELETE FROM kvkk_onay WHERE user_id = :u AND :h <> ''"):
            with pytest.raises(Exception, match="permission denied"):
                with baglam() as s:
                    s.execute(text(sql), {"u": k["yon"], "h": "e" * 64})
    with pytest.raises(Exception, match="kvkk_onay_tek"):            # kullanıcı × tür × sürüm başına tek satır
        with tenant_baglami(k["a"]) as s:
            s.execute(text(ekle), {"t": k["a"], "u": k["yon"], "h": "b" * 64})
    with pytest.raises(Exception, match="check constraint"):         # özet 64 onaltılık hane olmalı
        with tenant_baglami(k["a"]) as s:
            s.execute(text(ekle.replace("v0.9-sinama", "v0.9-baska")), {"t": k["a"], "u": k["yon"], "h": "kisa"})


# ====================================================================================================== aydınlatma onayı
@db
def test_onay_metin_yayimlanmadan_kayit_alinmaz_ve_kapi_uygulanmaz(k, monkeypatch):
    """Metin sicilde yokken: durum «yayımlanmadı», onay 409 (uydurma metne onay alınmaz), bayrak açılsa da hiçbir akış kesilmez."""
    monkeypatch.setattr(kvkk_metin, "METINLER", {})
    c = TestClient(api_main.app)
    h = _baslik(k["yon"], k["a"], "admin")
    d = c.get("/v1/kvkk/onay-durumu", headers=h).json()
    assert d["guncel_surum"] == "v1.0-2027-01" and d["tur"] == "aydinlatma"
    assert d["metin_yayimlandi"] is False and d["metin_sha256"] is None and d["onaylandi"] is False and d["zorunlu"] is False and d["onay_gerekli"] is False
    y = c.post("/v1/kvkk/onay", headers=h, json={"metin_surumu": "v1.0-2027-01", "metin_sha256": "0" * 64})
    assert y.status_code == 409 and "yayımlanmadı" in y.json()["detail"]
    monkeypatch.setenv("PVQ_KVKK_ONAY_ZORUNLU", "1")
    assert kvkk_metin.bayrak_acik() is True and kvkk_metin.zorunlu() is False
    assert c.get("/v1/takim", headers=h).status_code == 200
    assert _bir("SELECT count(*) FROM kvkk_onay WHERE tenant_id = :t", t=k["a"])[0] == 0


@db
def test_onay_kaydi_surum_ozet_zaman_ip(k, monkeypatch):
    monkeypatch.setattr(kvkk_metin, "METINLER", {kvkk_metin.GUNCEL_SURUM: SINAMA_METNI})
    ozet = hashlib.sha256(SINAMA_METNI.encode("utf-8")).hexdigest()
    c = TestClient(api_main.app)
    h = _baslik(k["uye"], k["a"], "editor")
    d = c.get("/v1/kvkk/onay-durumu", headers=h, params={"metin": 1}).json()
    assert d["metin_yayimlandi"] is True and d["metin_sha256"] == ozet and d["metin"] == SINAMA_METNI and d["onaylandi"] is False
    assert "metin" not in c.get("/v1/kvkk/onay-durumu", headers=h).json()
    assert c.post("/v1/kvkk/onay", headers=h, json={"metin_surumu": kvkk_metin.GUNCEL_SURUM, "metin_sha256": "f" * 64}).status_code == 409   # yanlış özet
    assert c.post("/v1/kvkk/onay", headers=h, json={"metin_surumu": "v0.1-eski", "metin_sha256": ozet}).status_code == 409                   # eski sürüm
    assert c.post("/v1/kvkk/onay", headers=h, json={}).status_code == 422
    y = c.post("/v1/kvkk/onay", headers=h, json={"metin_surumu": kvkk_metin.GUNCEL_SURUM, "metin_sha256": ozet.upper()})
    assert y.status_code == 201 and y.json()["yeni"] is True and y.json()["sha256"] == ozet
    y2 = c.post("/v1/kvkk/onay", headers=h, json={"metin_surumu": kvkk_metin.GUNCEL_SURUM, "metin_sha256": ozet})
    assert y2.status_code == 200 and y2.json()["yeni"] is False and y2.json()["zaman"] == y.json()["zaman"]   # ilk kayıt geçerli; ikinci satır yok
    with sistem_baglami() as s:
        rows = s.execute(text("SELECT tenant_id, user_id, metin_turu, metin_surumu, metin_sha256, zaman, ip FROM kvkk_onay WHERE user_id = :u"),
                         {"u": k["uye"]}).mappings().all()
    assert len(rows) == 1
    r = rows[0]
    assert (str(r["tenant_id"]), r["metin_turu"], r["metin_surumu"], r["metin_sha256"]) == (k["a"], "aydinlatma", "v1.0-2027-01", ozet)
    assert r["zaman"] is not None and r["ip"] == "testclient"
    d = c.get("/v1/kvkk/onay-durumu", headers=h).json()
    assert d["onaylandi"] is True and d["onay_zamani"] == y.json()["zaman"] and d["onay_gerekli"] is False
    izler = _izler(k["a"], "kvkk_onay")
    assert len(izler) == 1 and str(izler[0]["aktor_id"]) == k["uye"] and izler[0]["ayrinti"] == {"tur": "aydinlatma", "surum": "v1.0-2027-01", "sha256": ozet}
    assert izler[0]["ip"] is None and izler[0]["aktor_eposta"] is None
    # başka kiracının kullanıcısı için sahte onay: jeton kiracısı ≠ kullanıcı kiracısı → kayıt açılmaz
    assert kvkk_service.onay_kaydet(k["b"], k["uye"], kvkk_metin.GUNCEL_SURUM, ozet) is None
    assert _bir("SELECT count(*) FROM kvkk_onay WHERE tenant_id = :t", t=k["b"])[0] == 0


@db
def test_onay_zorunlulugu_yalniz_bayrak_acikken(k, monkeypatch):
    monkeypatch.setattr(kvkk_metin, "METINLER", {kvkk_metin.GUNCEL_SURUM: SINAMA_METNI})
    ozet = hashlib.sha256(SINAMA_METNI.encode("utf-8")).hexdigest()
    c = TestClient(api_main.app)
    yon, izl = _baslik(k["yon"], k["a"], "admin"), _baslik(k["izl"], k["a"], "viewer")
    assert c.get("/v1/takim", headers=yon).status_code == 200 and c.get("/v1/plants", headers=izl).status_code == 200   # bayrak kapalı: mevcut akış aynen
    assert c.get("/v1/kvkk/onay-durumu", headers=yon).json()["zorunlu"] is False
    monkeypatch.setenv("PVQ_KVKK_ONAY_ZORUNLU", "true")
    y = c.get("/v1/takim", headers=yon)
    assert y.status_code == 403 and y.json()["detail"]["kod"] == "kvkk_onay_gerekli" and y.json()["detail"]["surum"] == "v1.0-2027-01"
    assert c.get("/v1/plants", headers=izl).status_code == 403
    d = c.get("/v1/kvkk/onay-durumu", headers=yon).json()                         # onay uçları ve kendi verisi kapının dışında
    assert d["zorunlu"] is True and d["onay_gerekli"] is True
    assert c.get("/v1/kvkk/disa-aktar", headers=yon).status_code == 200
    assert c.post("/v1/kvkk/onay", headers=yon, json={"metin_surumu": kvkk_metin.GUNCEL_SURUM, "metin_sha256": ozet}).status_code == 201
    assert c.get("/v1/takim", headers=yon).status_code == 200                      # onaydan sonra açılır
    assert c.get("/v1/plants", headers=izl).status_code == 403                     # onay kişiseldir: izleyici hâlâ onaysız
    # görüntüleme (temsil) oturumu kullanıcı değildir: kapıya tabi değil, onay veremez, kişisel veri paketini açamaz
    monkeypatch.setattr(platform_service, "oturum_durumu", lambda s: {"aktif": True, "sv": 0, "rol": "sahip", "email": "x", "totp_aktif": True})
    monkeypatch.setattr(platform_service, "kiraci_durumu", lambda t: "active")
    temsil = _baslik(str(uuid.uuid4()), k["a"], "viewer", temsil="p1")
    assert c.get("/v1/plants", headers=temsil).status_code == 200
    assert c.get("/v1/kvkk/onay-durumu", headers=temsil).json()["onay_gerekli"] is False
    assert c.post("/v1/kvkk/onay", headers=temsil, json={"metin_surumu": kvkk_metin.GUNCEL_SURUM, "metin_sha256": ozet}).status_code == 403
    assert c.get("/v1/kvkk/disa-aktar", headers=temsil).status_code == 403


# ====================================================================================================== dışa aktarma
@db
def test_disa_aktar_kendi_verisi_ve_haric_tutulanlar(k):
    _kisisel_iz_kur(k)
    c = TestClient(api_main.app)
    y = c.get("/v1/kvkk/disa-aktar", headers=_baslik(k["uye"], k["a"], "editor"))
    assert y.status_code == 200 and y.headers["cache-control"] == "no-store"
    j, govde = y.json(), y.text
    assert j["hesap"] == {**j["hesap"], "id": k["uye"], "eposta": k["uye_e"], "rol": "editor", "aktif": True, "iki_adim_acik": True, "kurulus": k["a_firma"]}
    assert j["hesap"]["son_giris"] and j["hesap"]["olusturma"]
    assert sorted((x["santral_id"], x["liste"]) for x in j["alici_listeleri"]) == [(k["pa"], "alarm"), (k["pa"], "rapor")]
    kayit = j["denetim_izleri"]["kayitlar"]
    assert j["denetim_izleri"]["toplam"] == 1 and j["denetim_izleri"]["kesildi"] is False
    assert [(x["eylem"], x["nesne_tur"], x["nesne_id"], x["ip"]) for x in kayit] == [("santral_guncelle", "plant", k["pa"], "203.0.113.7")]
    assert [set(x) for x in j["giris_denemeleri"]] == [{"zaman", "eylem"}] and j["giris_denemeleri"][0]["eylem"] == "giris_basarisiz"
    assert len(j["paylasimlar"]) == 1 and j["paylasimlar"][0]["santral_id"] == k["pa"] and j["paylasimlar"][0]["izinler"] == ["tahmin:oku"]
    assert [x["eylem"] for x in j["paylasim_islemleri"]] == ["paylas"]
    assert [(x["surum"], x["ip"]) for x in j["onay_kayitlari"]["aydinlatma"]] == [("v0.9-sinama", "203.0.113.9")]
    # KESİN HARİÇ: sırlar / özetler, başka kullanıcılar, başka kiracı, deneme yapanın IP'si, üretim verisi anahtarları
    for gizli in (f"HASHGIZLI{k['iz']}", f"TOTPGIZLI{k['iz']}", f"KURTARMAGIZLI{k['iz']}", f"SIFIRLAMAGIZLI{k['iz']}", k["yon_e"], k["izl_e"], k["byon_e"],
                  k["b_firma"], k["b"], k["byon"], "198.51.100.4", "203.0.113.8", "pw_hash", "totp_secret", "kod_hash", "token_hash"):
        assert gizli not in govde, gizli
    assert set(j) == {"meta", "hesap", "denetim_izleri", "giris_denemeleri", "alici_listeleri", "paylasimlar", "paylasim_islemleri", "onay_kayitlari"}
    assert "parola özeti" in j["meta"]["haric"] and "santral üretim verisi" in j["meta"]["haric"]
    iz = _izler(k["a"], "kvkk_disa_aktar")
    assert len(iz) == 1 and str(iz[0]["aktor_id"]) == k["uye"] and iz[0]["nesne_id"] == k["uye"] and iz[0]["ayrinti"] == {"kendi": True}


@db
def test_disa_aktar_yonetici_kiraci_ici_ve_kiraci_disi(k):
    _kisisel_iz_kur(k)
    c = TestClient(api_main.app)
    yon, izl, byon = _baslik(k["yon"], k["a"], "admin"), _baslik(k["izl"], k["a"], "viewer"), _baslik(k["byon"], k["b"], "admin")
    y = c.get("/v1/kvkk/disa-aktar", headers=yon, params={"kullanici_id": k["uye"]})               # yönetici: kiracı içi başka kullanıcı
    assert y.status_code == 200 and y.json()["hesap"]["id"] == k["uye"] and k["yon_e"] not in y.text
    assert _izler(k["a"], "kvkk_disa_aktar")[-1]["ayrinti"] == {"kendi": False}
    assert c.get("/v1/kvkk/disa-aktar", headers=izl, params={"kullanici_id": k["uye"]}).status_code == 403   # yönetici olmayan başkasını alamaz
    assert c.get("/v1/kvkk/disa-aktar", headers=izl).json()["hesap"]["eposta"] == k["izl_e"]                    # ama kendisininkini alır
    for hedef in (k["byon"], str(uuid.uuid4()), "kimlik-degil"):                                   # başka kiracı / yok / biçimsiz → 404, veri yok
        y = c.get("/v1/kvkk/disa-aktar", headers=yon, params={"kullanici_id": hedef})
        assert y.status_code == 404 and k["byon_e"] not in y.text
    y = c.get("/v1/kvkk/disa-aktar", headers=byon, params={"kullanici_id": k["uye"]})             # B yöneticisi A'nın kullanıcısını alamaz
    assert y.status_code == 404 and k["uye_e"] not in y.text
    assert c.get("/v1/kvkk/disa-aktar").status_code in (401, 422)


# ====================================================================================================== anonimleştirme
@db
def test_anonimlestir_kimlik_silinir_kayitlar_korunur(k):
    _kisisel_iz_kur(k)
    once = {r["id"]: r for r in _izler(k["a"])}
    uye_jeton = _baslik(k["uye"], k["a"], "editor")
    c = TestClient(api_main.app)
    assert c.get("/v1/plants", headers=uye_jeton).status_code == 200
    y = c.post(f"/v1/takim/{k['uye']}/anonimlestir", headers=_baslik(k["yon"], k["a"], "admin"))
    assert y.status_code == 200, y.text
    j = y.json()
    assert j["id"] == k["uye"] and j["tamam"] is True and k["uye_e"] not in y.text
    assert j["maskelenen"] == {**j["maskelenen"], "kurtarma_kodu": 1, "sifirlama_jetonu": 1, "grup_uyeligi": 1, "alici_listesi_santral": 1}
    assert "basvuru" not in j["maskelenen"]                           # O1: müşteri ucu başvuru kaydına dokunmaz; anahtar yanıtta hiç yok
    maske = f"silindi-{k['uye']}@anonim.invalid"
    # 1) hesap satırı: kimlik durur, kişi gider
    u = _bir("SELECT email, pw_hash, totp_secret, totp_zarf, totp_aktif, totp_son_adim, aktif, oturum_surumu, last_login, role, tenant_id FROM users WHERE id = :u", u=k["uye"])
    assert u.email == maske and u.pw_hash != f"HASHGIZLI{k['iz']}" and u.pw_hash.startswith("$2")
    assert (u.totp_secret, u.totp_zarf, u.totp_aktif, u.totp_son_adim, u.aktif, u.oturum_surumu, u.last_login) == (None, None, False, None, False, 1, None)
    assert u.role == "editor" and str(u.tenant_id) == k["a"]
    # 2) kurtarma kodları, sıfırlama jetonları, grup üyelikleri
    for tablo in ("kurtarma_kodlari", "parola_sifirlama", "user_groups"):
        assert _bir(f"SELECT count(*) FROM {tablo} WHERE user_id = :u", u=k["uye"])[0] == 0, tablo
    # 3) alarm / rapor alıcı listeleri: yalnız bu adres çıkar (büyük/küçük harf duyarsız); öteki alıcılar ve ayarlar aynen
    pj = _bir("SELECT params_json FROM plants WHERE id = :p", p=k["pa"])[0]
    assert pj["alarm_alicilar"] == [f"baska-{k['iz']}@ornek.invalid"] and pj["baska_ayar"] == 7
    assert pj["rapor_gonderim"] == {"aktif": True, "gun": 5, "alicilar": [f"rapor-{k['iz']}@ornek.invalid"]}
    # 4) denetim izi: satırlar DURUR (zaman, eylem, nesne, aktor_id); e-posta, IP ve ayrıntıdaki adres gider
    sonra = {r["id"]: r for r in _izler(k["a"])}
    assert set(once) <= set(sonra)
    for i, e in once.items():
        s_ = sonra[i]
        assert (s_["zaman"], s_["eylem"], s_["nesne_tur"], s_["nesne_id"], s_["aktor_id"], s_["kapsam"]) == (
            e["zaman"], e["eylem"], e["nesne_tur"], e["nesne_id"], e["aktor_id"], e["kapsam"])
    kendi = [r for r in sonra.values() if str(r["aktor_id"]) == k["uye"]]
    assert kendi and all(r["aktor_eposta"] is None and r["ip"] is None for r in kendi)
    deneme = [r for r in sonra.values() if r["eylem"] == "giris_basarisiz"]
    assert len(deneme) == 1 and deneme[0]["aktor_eposta"] is None and deneme[0]["ip"] is None
    ekle = [r for r in sonra.values() if r["eylem"] == "takim_ekle"]
    assert ekle[0]["ayrinti"] == {"email": "<anonim>", "rol": "editor", "not": "Büyük harf: <anonim>"}
    assert ekle[0]["ip"] == "203.0.113.8"                                                             # yöneticinin kendi IP'si yöneticinin verisidir: dokunulmaz
    assert ekle[1]["ayrinti"] == {"email": "x" + k["uye_e"], "diger": k["uye_e"] + ".tr", "sahip": k["izl_e"]}   # benzer ama başka adresler aynen
    assert _izler(k["b"], "paylasim_ekle")[0]["ayrinti"] == {"hedef_eposta": k["uye_e"]}               # O1: başka kiracının izi müşteri ucundan DEĞİŞMEZ
    kalan = _bir("SELECT count(*) FROM denetim_izi d WHERE tenant_id = :t AND lower(coalesce(aktor_eposta, '')) = :e", t=k["a"], e=k["uye_e"])[0]
    assert kalan == 0
    # 5) onay kaydı: satır durur, IP gider; başvuru kaydı (platform verisi) müşteri ucundan DEĞİŞMEZ (O1); paylaşım (operasyonel kayıt) durur
    assert tuple(_bir("SELECT metin_surumu, ip FROM kvkk_onay WHERE user_id = :u", u=k["uye"])) == ("v0.9-sinama", None)
    assert _bir("SELECT eposta FROM vitrin_basvurulari WHERE santral_adi = :n", n=f"talep-{k['iz']}")[0] == k["uye_e"]
    assert _bir("SELECT count(*) FROM paylasimlar WHERE olusturan = :u", u=k["uye"])[0] == 1
    # 6) işlemin kendi izi: e-posta ve IP yok
    iz = _izler(k["a"], "kullanici_anonimlestir")
    assert len(iz) == 1 and str(iz[0]["aktor_id"]) == k["yon"] and iz[0]["nesne_id"] == k["uye"] and iz[0]["aktor_eposta"] is None and iz[0]["ip"] is None
    assert k["uye_e"] not in json.dumps(iz[0]["ayrinti"]) and "@" not in json.dumps(iz[0]["ayrinti"])
    assert "basvuru" not in iz[0]["ayrinti"]["maskelenen"]
    # 7) açık oturum düşer; eski adresle giriş yok; hesap geri açılamaz; ikinci kez anonimleştirilemez
    assert c.get("/v1/plants", headers=uye_jeton).status_code == 401
    assert au.giris(k["uye_e"], "herhangi-bir-parola") is None and au.eposta_kiracisi(k["uye_e"]) is None
    yon = _baslik(k["yon"], k["a"], "admin")
    assert c.put(f"/v1/takim/{k['uye']}", headers=yon, json={"aktif": True}).status_code == 422
    assert c.post(f"/v1/takim/{k['uye']}/anonimlestir", headers=yon).status_code == 422
    assert _bir("SELECT aktif FROM users WHERE id = :u", u=k["uye"])[0] is False
    # 8) takım listesinde hesap pasif ve maskeli; dışa aktarım artık adresi vermez
    uye = next(x for x in c.get("/v1/takim", headers=yon).json()["uyeler"] if x["id"] == k["uye"])
    assert uye["email"] == maske and uye["aktif"] is False
    assert k["uye_e"] not in c.get("/v1/kvkk/disa-aktar", headers=yon, params={"kullanici_id": k["uye"]}).text


@db
def test_son_etkin_yonetici_anonimlestirilemez_ve_kiraci_siniri(k):
    c = TestClient(api_main.app)
    yon, byon = _baslik(k["yon"], k["a"], "admin"), _baslik(k["byon"], k["b"], "admin")
    y = c.post(f"/v1/takim/{k['byon']}/anonimlestir", headers=byon)                       # B'nin tek yöneticisi kendini anonimleştiremez
    assert y.status_code == 422 and "son etkin yönetici" in y.json()["detail"]
    assert c.post(f"/v1/takim/{k['yon']}/anonimlestir", headers=yon).status_code == 422   # A'nın tek yöneticisi de
    assert c.post(f"/v1/takim/{k['byon']}/anonimlestir", headers=yon).status_code == 404  # A yöneticisi B'nin kullanıcısına dokunamaz
    assert c.post("/v1/takim/kimlik-degil/anonimlestir", headers=yon).status_code == 404
    for rol, uid in (("editor", k["uye"]), ("viewer", k["izl"])):                         # yönetici olmayan anonimleştiremez (kendini de)
        assert c.post(f"/v1/takim/{uid}/anonimlestir", headers=_baslik(uid, k["a"], rol)).status_code == 403
    for uid, e in ((k["yon"], k["yon_e"]), (k["byon"], k["byon_e"]), (k["uye"], k["uye_e"])):
        assert tuple(_bir("SELECT email, aktif FROM users WHERE id = :u", u=uid)) == (e, True)
    assert _izler(k["a"], "kullanici_anonimlestir") == [] and _izler(k["b"], "kullanici_anonimlestir") == []
    # ikinci bir yönetici varken yönetici anonimleştirilebilir; kalan tek yönetici yine korunur
    with sistem_baglami() as s:
        s.execute(text("UPDATE users SET role = 'admin' WHERE id = :u"), {"u": k["uye"]})
    au.oturum_onbellegi_dusur()
    assert c.post(f"/v1/takim/{k['yon']}/anonimlestir", headers=_baslik(k["uye"], k["a"], "admin")).status_code == 200
    assert c.post(f"/v1/takim/{k['uye']}/anonimlestir", headers=_baslik(k["uye"], k["a"], "admin")).status_code == 422


@db
def test_maskeleme_islevi_ic_kapisi(k):
    """İşlev yalnız ZATEN anonimleştirilmiş kullanıcı için çalışır; uygulama kodu yanlış kimlik verse bile etkin kullanıcının izi maskelenemez."""
    _kisisel_iz_kur(k)
    with pytest.raises(Exception, match="anonimlestirilmemis"):
        with sistem_baglami() as s:
            s.execute(text("SELECT kvkk_kisi_maskele(CAST(:u AS uuid), :e)"), {"u": k["uye"], "e": k["uye_e"]})
    with pytest.raises(Exception, match="permission denied"):        # kiracı bağlamı (pvq_app) işlevi hiç çağıramaz
        with tenant_baglami(k["a"]) as s:
            s.execute(text("SELECT kvkk_kisi_maskele(CAST(:u AS uuid), :e)"), {"u": k["uye"], "e": k["uye_e"]})
    kendi = [r for r in _izler(k["a"]) if str(r["aktor_id"]) == k["uye"]]
    assert kendi and all(r["aktor_eposta"] == k["uye_e"] and r["ip"] == "203.0.113.7" for r in kendi)
    assert _izler(k["a"], "takim_ekle")[0]["ayrinti"]["email"] == k["uye_e"]
    with sistem_baglami() as s:   # bilinmeyen kullanıcı da reddedilir; boş kimlik 0 döner
        assert s.execute(text("SELECT kvkk_kisi_maskele(NULL, 'x@y.z')")).scalar() == 0
    with pytest.raises(Exception, match="anonimlestirilmemis"):
        with sistem_baglami() as s:
            s.execute(text("SELECT kvkk_kisi_maskele(CAST(:u AS uuid), 'x@y.z')"), {"u": str(uuid.uuid4())})


# ====================================================================================================== O1: kiracı dışına yazma
def _kiraci_disi_iz_kur(k) -> dict:
    """Denetim bulgusu O1 (02.01.2027) senaryosu. Hiçbir kiracıda kayıtlı OLMAYAN bir adres: B kiracısının izinde geçer (ayrıntıda ve
    aktörsüz giriş denemesinde), kiracısız eski bir giriş denemesinde düz yazılıdır ve bir başvuru kaydı vardır. A'nın yöneticisi bu
    adresi GERÇEK uçla (`POST /v1/takim`) ekibine ekler."""
    adres = f"kurban.kisi+{k['iz']}@ornek.invalid"
    kaydet = denetim_service.kaydet
    assert kaydet("musteri", "paylasim_ekle", aktor_id=k["byon"], tenant_id=k["b"], nesne_tur="paylasim",
                  ayrinti={"hedef_eposta": adres, "not": f"Yazışma: {adres.upper()}"}, ip="203.0.113.21")
    assert kaydet("musteri", "giris_basarisiz", aktor_eposta=adres, tenant_id=k["b"], ayrinti={"ikinci_adim_denendi": False}, ip="198.51.100.21")
    assert kaydet("musteri", "giris_basarisiz", aktor_eposta=adres, ayrinti={"sinama": f"sira06-{k['iz']}"}, ip="198.51.100.22")   # kiracısız (eski) satır
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO vitrin_basvurulari(eposta, santral_adi, kaynak) VALUES(:e, :n, 'talep')"), {"e": adres, "n": f"kurban-{k['iz']}"})
    c = TestClient(api_main.app)
    y = c.post("/v1/takim", headers=_baslik(k["yon"], k["a"], "admin"), json={"email": adres, "rol": "viewer"})
    assert y.status_code == 201, y.text
    return {"adres": adres, "uid": y.json()["id"], "maske": f"silindi-{y.json()['id']}@anonim.invalid"}


def _kiraci_disi_durum(k, adres: str) -> dict:
    """Adresin A'nın izinde, B'nin izinde, kiracısız satırda ve başvuru kaydında bugünkü görünümü."""
    b_pay = _izler(k["b"], "paylasim_ekle")
    b_giris = _izler(k["b"], "giris_basarisiz")
    assert len(b_pay) == 1 and len(b_giris) == 1
    with sistem_baglami() as s:
        kiracisiz = s.execute(text("SELECT aktor_eposta, ip, ayrinti FROM denetim_izi WHERE tenant_id IS NULL AND eylem = 'giris_basarisiz' "
                                   "AND ayrinti->>'sinama' = :m"), {"m": f"sira06-{k['iz']}"}).mappings().all()
        a_kalan = s.execute(text("SELECT count(*) FROM denetim_izi WHERE tenant_id = CAST(:t AS uuid) AND "
                                 "(position(:e in lower(ayrinti::text)) > 0 OR lower(coalesce(aktor_eposta, '')) = :e)"), {"t": k["a"], "e": adres}).scalar()
        basvuru = s.execute(text("SELECT eposta FROM vitrin_basvurulari WHERE santral_adi = :n"), {"n": f"kurban-{k['iz']}"}).scalar()
    assert len(kiracisiz) == 1
    return {"b_ayrinti": b_pay[0]["ayrinti"], "b_pay_ip": b_pay[0]["ip"], "b_giris": (b_giris[0]["aktor_eposta"], b_giris[0]["ip"]),
            "kiracisiz": (kiracisiz[0]["aktor_eposta"], kiracisiz[0]["ip"]), "a_kalan": a_kalan, "basvuru": basvuru}


@db
def test_o1_musteri_ucu_kiraci_disina_yazmaz(k):
    """A yöneticisi, B'nin izinde geçen ve başvurusu bulunan bir adresi ekibine ekleyip anonimleştirir: B'nin izi, kiracısız satır ve
    başvuru kaydı DEĞİŞMEZ; yalnız A'nın izi maskelenir."""
    o = _kiraci_disi_iz_kur(k)
    adres = o["adres"]
    once = _kiraci_disi_durum(k, adres)
    assert once["a_kalan"] == 1 and once["basvuru"] == adres            # A'nın izinde adres: takim_ekle ayrıntısı
    c = TestClient(api_main.app)
    yon = _baslik(k["yon"], k["a"], "admin")
    y = c.post(f"/v1/takim/{o['uid']}/anonimlestir", headers=yon)
    assert y.status_code == 200, y.text
    m = y.json()["maskelenen"]
    assert "basvuru" not in m and m["denetim_izi"] == 1 and adres not in y.text   # yalnız A'daki tek satır (takim_ekle ayrıntısı)
    assert _bir("SELECT email FROM users WHERE id = :u", u=o["uid"])[0] == o["maske"]
    sonra = _kiraci_disi_durum(k, adres)
    assert sonra["a_kalan"] == 0                                        # A'nın izi maskelendi
    assert [r["ayrinti"] for r in _izler(k["a"], "takim_ekle")] == [{"email": "<anonim>", "rol": "viewer"}]
    for alan in ("b_ayrinti", "b_pay_ip", "b_giris", "kiracisiz", "basvuru"):     # kiracının DIŞI: bayt bayt aynı
        assert sonra[alan] == once[alan], alan
    assert sonra["b_ayrinti"] == {"hedef_eposta": adres, "not": f"Yazışma: {adres.upper()}"}
    assert sonra["b_giris"] == (adres, "198.51.100.21") and sonra["kiracisiz"] == (adres, "198.51.100.22") and sonra["basvuru"] == adres
    iz = _izler(k["a"], "kullanici_anonimlestir")
    assert len(iz) == 1 and iz[0]["ayrinti"] == {"maskelenen": m} and "basvuru" not in iz[0]["ayrinti"]["maskelenen"]
    # işlev, kullanıcının kiracısı olmayan bir kiracı kimliğiyle çağrılamaz (uygulama kodu yanlış kiracı verse bile B'ye yazılmaz)
    with pytest.raises(Exception, match="bu kiracida degil"):
        with sistem_baglami() as s:
            s.execute(text("SELECT kvkk_kisi_maskele(CAST(:u AS uuid), :e, CAST(:k AS uuid))"), {"u": o["uid"], "e": adres, "k": k["b"]})
    assert _kiraci_disi_durum(k, adres) == sonra


@db
def test_o1_platform_ucu_kiraci_disini_da_maskeler(k, monkeypatch):
    """Aynı senaryo platform ucundan (sahip + yeniden doğrulama): B'nin izi, kiracısız giriş denemesi ve başvuru kaydı da maskelenir."""
    o = _kiraci_disi_iz_kur(k)
    adres = o["adres"]
    once = _kiraci_disi_durum(k, adres)
    monkeypatch.setattr(platform_service, "yeniden_dogrula", lambda sub, sifre, kod: sifre == "dogru-parola" and kod == "123456")
    sahip = _platform_baslik(monkeypatch, "sahip", f"personel-{k['iz']}@pvq.test")
    c = TestClient(api_main.app)
    y = c.post(f"/v1/yonetim/kullanicilar/{o['uid']}/anonimlestir", headers=sahip, json={"sifre": "dogru-parola", "kod": "123456"})
    assert y.status_code == 200 and adres not in y.text, y.text
    m = y.json()["maskelenen"]
    assert m["basvuru"] == 1 and m["denetim_izi"] == 4                   # A ayrıntı 1 + B ayrıntı 1 + aktörsüz giriş denemesi 2 (B'de ve kiracısız)
    sonra = _kiraci_disi_durum(k, adres)
    assert sonra["a_kalan"] == 0
    assert sonra["b_ayrinti"] == {"hedef_eposta": "<anonim>", "not": "Yazışma: <anonim>"}
    assert sonra["b_pay_ip"] == once["b_pay_ip"] == "203.0.113.21"       # B yöneticisinin kendi IP'si B yöneticisinin verisidir: dokunulmaz
    assert sonra["b_giris"] == (None, None) and sonra["kiracisiz"] == (None, None)
    assert sonra["basvuru"] == o["maske"]
    assert _bir("SELECT count(*) FROM denetim_izi WHERE position(:e in lower(coalesce(aktor_eposta, '') || ayrinti::text)) > 0", e=adres)[0] == 0


def test_alici_listesinden_cikarma_saf_islev():
    f = kvkk_service._alicidan_cikar
    pj = {"alarm_alicilar": ["A@x.io", "b@x.io", 5], "rapor_gonderim": {"aktif": True, "alicilar": ["a@X.io"], "gun": 3}, "baska": 1}
    assert f(pj, "a@x.io") == {"alarm_alicilar": ["b@x.io", 5], "rapor_gonderim": {"aktif": True, "alicilar": [], "gun": 3}}
    assert f(pj, "yok@x.io") == {} and f({}, "a@x.io") == {} and f({"alarm_alicilar": "a@x.io", "rapor_gonderim": []}, "a@x.io") == {}
    assert au.anonim_eposta("u1") == "silindi-u1@anonim.invalid" and au.anonim_mi("u1", "silindi-u1@anonim.invalid") and not au.anonim_mi("u1", "a@b.c")


# ====================================================================================================== platform uçları
@db
def test_platform_anonimlestir_ve_basvuru_sil(k, monkeypatch):
    _kisisel_iz_kur(k)
    c = TestClient(api_main.app)
    personel = f"personel-{k['iz']}@pvq.test"
    monkeypatch.setattr(platform_service, "yeniden_dogrula", lambda sub, sifre, kod: sifre == "dogru-parola" and kod == "123456")
    dogrula = {"sifre": "dogru-parola", "kod": "123456"}
    operator = _platform_baslik(monkeypatch, "operator", personel)
    assert c.post(f"/v1/yonetim/kullanicilar/{k['uye']}/anonimlestir", headers=operator, json=dogrula).status_code == 403   # yalnız sahip
    sahip = _platform_baslik(monkeypatch, "sahip", personel)
    for govde in ({}, {"sifre": "dogru-parola"}, {"sifre": "yanlis", "kod": "123456"}):                       # parola + TOTP yeniden doğrulaması şart
        assert c.post(f"/v1/yonetim/kullanicilar/{k['uye']}/anonimlestir", headers=sahip, json=govde).status_code == 403
    assert _bir("SELECT email FROM users WHERE id = :u", u=k["uye"])[0] == k["uye_e"]
    assert c.post(f"/v1/yonetim/kullanicilar/{k['byon']}/anonimlestir", headers=sahip, json=dogrula).status_code == 422     # son etkin yönetici kuralı platformda da
    assert c.post(f"/v1/yonetim/kullanicilar/{uuid.uuid4()}/anonimlestir", headers=sahip, json=dogrula).status_code == 404
    assert c.post("/v1/yonetim/kullanicilar/kimlik-degil/anonimlestir", headers=sahip, json=dogrula).status_code == 422
    assert c.post(f"/v1/yonetim/kullanicilar/{k['uye']}/anonimlestir", headers=_baslik(k["yon"], k["a"], "admin"), json=dogrula).status_code == 403   # müşteri jetonu
    y = c.post(f"/v1/yonetim/kullanicilar/{k['uye']}/anonimlestir", headers=sahip, json=dogrula)
    assert y.status_code == 200 and k["uye_e"] not in y.text
    assert _bir("SELECT email FROM users WHERE id = :u", u=k["uye"])[0] == f"silindi-{k['uye']}@anonim.invalid"
    iz = [r for r in _izler(k["a"], "kullanici_anonimlestir") if r["kapsam"] == "platform"]
    assert len(iz) == 1 and iz[0]["aktor_eposta"] == personel and iz[0]["nesne_id"] == k["uye"]       # personelin adresi (işlemi yapan) durur
    assert k["uye_e"] not in json.dumps(iz[0]["ayrinti"])                                              # anonimleştirilen kişinin adresi yok
    assert c.put(f"/v1/yonetim/kullanicilar/{k['uye']}", headers=sahip, json={"aktif": True}).status_code == 422   # platform da geri açamaz
    # başvuru silme
    bid = str(_bir("INSERT INTO vitrin_basvurulari(eposta, santral_adi) VALUES(:e, :n) RETURNING id", e=f"basvuran-{k['iz']}@ornek.invalid", n=f"sil-{k['iz']}")[0])
    assert c.delete(f"/v1/yonetim/basvurular/{bid}", headers=_baslik(k["yon"], k["a"], "admin")).status_code == 403
    assert c.delete(f"/v1/yonetim/basvurular/{bid}", headers=operator).status_code == 200              # operatör de silebilir (okundu ile aynı kapı)
    assert _bir("SELECT count(*) FROM vitrin_basvurulari WHERE id = :i", i=bid)[0] == 0
    assert c.delete(f"/v1/yonetim/basvurular/{bid}", headers=operator).status_code == 404
    assert c.delete("/v1/yonetim/basvurular/kimlik-degil", headers=operator).status_code == 422
    with sistem_baglami() as s:
        siz = s.execute(text("SELECT aktor_eposta, nesne_id, ayrinti FROM denetim_izi WHERE eylem = 'basvuru_sil' AND nesne_id = :i"), {"i": bid}).mappings().all()
    assert len(siz) == 1 and siz[0]["aktor_eposta"] == personel and siz[0]["ayrinti"] == {}            # başvuranın adresi ize yazılmaz


@db
def test_basvuru_saklama_temizligi(k):
    iz = k["iz"]
    with sistem_baglami() as s:
        for ad, ay in (("eski", 13), ("sinirda", 11), ("yeni", 0)):
            s.execute(text("INSERT INTO vitrin_basvurulari(eposta, santral_adi, created_at) VALUES(:e, :n, now() - make_interval(months => :ay))"),
                      {"e": f"{ad}-{iz}@ornek.invalid", "n": f"saklama-{iz}", "ay": ay})

    def kalan() -> list[str]:
        with sistem_baglami() as s:
            return sorted(r.eposta.split("-")[0] for r in s.execute(text("SELECT eposta FROM vitrin_basvurulari WHERE santral_adi = :n"), {"n": f"saklama-{iz}"}))
    assert basvuru_service.temizle(0) == 0 and basvuru_service.temizle(-3) == 0 and kalan() == ["eski", "sinirda", "yeni"]   # 0 → dokunmaz
    assert basvuru_service.temizle(12) >= 1 and kalan() == ["sinirda", "yeni"]                                              # 12 ay: yalnız eski gider
    assert basvuru_service.temizle() == 0 and kalan() == ["sinirda", "yeni"]                                                # varsayılan ayar (12) ile yinelenebilir
    assert basvuru_service.sil(str(uuid.uuid4())) is False


def test_saklama_varsayilanlari_ve_aylik_is(monkeypatch):
    """Varsayılanlar: denetim izi 24 ay (eskiden 0 = süresiz), başvuru 12 ay; ikisi de ortam değişkeniyle değişir. Aylık iş başvuru temizliğini
    de koşturur ve sildiyse kendi izini bırakır (adres yazmadan)."""
    from pvquant.config import Settings
    assert Settings.model_fields["denetim_saklama_ay"].default == 24 and Settings.model_fields["basvuru_saklama_ay"].default == 12
    monkeypatch.setenv("PVQUANT_DENETIM_SAKLAMA_AY", "36")
    monkeypatch.setenv("PVQUANT_BASVURU_SAKLAMA_AY", "0")
    s = Settings(_env_file=None)
    assert s.denetim_saklama_ay == 36 and s.basvuru_saklama_ay == 0
    import apps.worker.main as isci
    from pvquant.services import kullanim_service
    izler = []
    monkeypatch.setattr(denetim_service, "temizle", lambda: 0)
    monkeypatch.setattr(kullanim_service, "pencere_temizle", lambda: 0)
    monkeypatch.setattr(basvuru_service, "temizle", lambda: 4)
    monkeypatch.setattr(denetim_service, "kaydet", lambda *a, **kw: izler.append((a, kw)) or True)
    assert isci.denetim_temizlik().endswith("başvuru: 4")
    assert [a for a, _ in izler] == [("platform", "basvuru_temizlik")] and izler[0][1]["ayrinti"]["silinen"] == 4 and "@" not in str(izler)
    izler.clear()
    monkeypatch.setattr(basvuru_service, "temizle", lambda: 0)
    assert isci.denetim_temizlik().endswith("başvuru: 0") and izler == []
    for e in ("kullanici_anonimlestir", "kvkk_disa_aktar", "kvkk_onay"):
        assert e in denetim_service.EYLEMLER_MUSTERI
    for e in ("kullanici_anonimlestir", "basvuru_sil", "basvuru_temizlik"):
        assert e in denetim_service.EYLEMLER_PLATFORM


# ====================================================================================================== başarısız girişte kayıtsız adres
def test_eposta_ozeti_anahtarli_ve_geri_donusumsuz(monkeypatch):
    monkeypatch.setenv("PVQ_JWT_SECRET", "sira06-test-sirri-0123456789abcdef")
    o = denetim_service.eposta_ozeti
    assert o("Yok@Ornek.Invalid ") == o("yok@ornek.invalid") and o("yok@ornek.invalid") != o("yok2@ornek.invalid")
    assert o("yok@ornek.invalid").startswith("kayitsiz:") and len(o("yok@ornek.invalid")) == len("kayitsiz:") + 16 and "@" not in o("yok@ornek.invalid")
    assert o("yok@ornek.invalid") != "kayitsiz:" + hashlib.sha256(b"yok@ornek.invalid").hexdigest()[:16]   # anahtarsız özet değil (sözlükle geri çıkarılamasın)
    ilk = o("yok@ornek.invalid")
    monkeypatch.setenv("PVQ_JWT_SECRET", "baska-bir-sir-0123456789abcdef-xyz")
    assert o("yok@ornek.invalid") != ilk
    assert denetim_service.iz_epostasi(" Kayitli@Ornek.Invalid", True) == "kayitli@ornek.invalid"
    assert denetim_service.iz_epostasi("yok@ornek.invalid", False).startswith("kayitsiz:")


@db
def test_basarisiz_giriste_kayitsiz_adres_duz_yazilmaz(k):
    from passlib.hash import bcrypt
    c = TestClient(api_main.app)
    yok = f"Yok-{k['iz']}@ornek.invalid"
    with sistem_baglami() as s:   # kayıtlı hesap gerçek bir parola özeti taşısın (giriş yolu bcrypt doğrular)
        s.execute(text("UPDATE users SET pw_hash = :h WHERE id = :u"), {"h": bcrypt.hash("dogru-parola-123"), "u": k["uye"]})
    api_main.limiter.enabled = False
    try:
        for _ in range(2):
            assert c.post("/v1/auth/login", json={"email": yok, "sifre": "yanlis-parola"}).status_code == 401
        assert c.post("/v1/auth/login", json={"email": k["uye_e"].upper(), "sifre": "yanlis-parola"}).status_code == 401
        assert c.post("/v1/yonetim/giris", json={"email": yok, "sifre": "yanlis-parola-1234"}).status_code == 401
    finally:
        api_main.limiter.enabled = True
    ozet = denetim_service.eposta_ozeti(yok)
    try:
        with sistem_baglami() as s:
            duz = s.execute(text("SELECT count(*) FROM denetim_izi WHERE lower(coalesce(aktor_eposta, '') || ayrinti::text) LIKE :e"),
                            {"e": f"%{yok.lower()}%"}).scalar()
            rows = s.execute(text("SELECT kapsam, tenant_id, ip FROM denetim_izi WHERE eylem = 'giris_basarisiz' AND aktor_eposta = :o ORDER BY id"),
                             {"o": ozet}).mappings().all()
        assert duz == 0                                                                    # adres hiçbir yerde düz yazılmadı
        assert [r["kapsam"] for r in rows] == ["musteri", "musteri", "platform"] and all(r["tenant_id"] is None for r in rows)   # aynı adres → aynı özet
        kayitli = [r for r in _izler(k["a"], "giris_basarisiz")]
        assert len(kayitli) == 1 and kayitli[0]["aktor_eposta"] == k["uye_e"]              # kayıtlı hesabın izi değişmedi (sahibinin verisi)
    finally:
        with bakim_baglami() as s:
            s.execute(text("DELETE FROM denetim_izi WHERE aktor_eposta = :o"), {"o": ozet})


# ====================================================================================================== paylaşım: firma adı ifşası
def test_paylasim_eslesmeyen_adreste_tek_jenerik_ret(monkeypatch):
    monkeypatch.setattr(pay, "hedef_bul", lambda e: None)
    with pytest.raises(ValueError) as yok:
        pay.paylas("t1", "u1", {"id": "p"}, "yok@b.c", ["tahmin:oku"], None, None)
    monkeypatch.setattr(pay, "hedef_bul", lambda e: {"tenant_id": "t1"})
    with pytest.raises(ValueError) as kendi:
        pay.paylas("t1", "u1", {"id": "p"}, "ben@b.c", ["tahmin:oku"], None, None)
    assert str(yok.value) == str(kendi.value) == pay.ESLESMEDI                 # «kayıtlı değil» ile «kendi kuruluşunuz» ayrışmaz
    assert "bulunamadı" not in pay.ESLESMEDI and "kendi" not in pay.ESLESMEDI


@db
def test_paylasim_karsi_kurulusun_adi_paylasana_verilmez(k):
    assert pay.hedef_bul(k["byon_e"]) == {"tenant_id": k["b"]}                 # yalnız kiracı kimliği; ad okunmaz
    r = pay.paylas(k["a"], k["yon"], {"id": k["pa"]}, k["byon_e"].upper(), ["tahmin:oku"], None, None)
    assert r["hedef_kurulus"] == pay.KARSI_TARAF_ETIKETI and k["b_firma"] not in str(r)
    with sistem_baglami() as s:   # v2696 öncesinden kalma not (karşı kuruluş adıyla): okurken ad düşer
        s.execute(text("INSERT INTO paylasim_denetim(tenant_id, kullanici, kullanici_tenant, eylem, plant_id, sonuc, not_) "
                       "VALUES(:a, :u, :a, 'paylas', :p, 'izin', :n)"), {"a": k["a"], "u": k["yon"], "p": k["pa"], "n": f"→ {k['b_firma']} ['karne:oku']"})
    a_liste, a_denetim = pay.listele(k["a"]), pay.denetim(k["a"])
    assert k["b_firma"] not in json.dumps(a_liste, ensure_ascii=False) and k["b_firma"] not in json.dumps(a_denetim, ensure_ascii=False)
    assert [x["karsi_kurulus"] for x in a_liste["verilenler"]] == [pay.KARSI_TARAF_ETIKETI]
    assert sorted(x["not"] for x in a_denetim if x["eylem"] == "paylas") == ["→ ['karne:oku']", "→ ['tahmin:oku']"]
    assert [x["karsi_kurulus"] for x in pay.listele(k["b"])["alinanlar"]] == [k["a_firma"]]   # alan taraf, kendisine paylaşanın adını görür
    for eposta in (f"yok-{k['iz']}@ornek.invalid", k["uye_e"]):                               # kayıtsız adres ve kendi kuruluşu: aynı jenerik ret
        with pytest.raises(ValueError) as e:
            pay.paylas(k["a"], k["yon"], {"id": k["pa"]}, eposta, ["tahmin:oku"], None, None)
        assert str(e.value) == pay.ESLESMEDI
    # uç: yanıt ve denetim izi firma adı taşımaz; ret gövdesi jenerik
    c = TestClient(api_main.app)
    yon = _baslik(k["yon"], k["a"], "admin")
    y = c.get("/v1/paylasimlar", headers=yon)
    assert y.status_code == 200 and k["b_firma"] not in y.text and k["b"] not in y.text
    api_main.app.dependency_overrides[api_main.gecerli_kullanici] = lambda: {"sub": k["yon"], "tenant_id": k["a"], "role": "admin", "exp": 0}
    try:
        ret = c.post("/v1/paylasimlar", json={"plant_id": k["pa"], "hedef_eposta": f"yok-{k['iz']}@ornek.invalid", "izinler": ["tahmin:oku"]})
        if ret.status_code != 403:   # abonelik kapısı (paylaşım modülü) bu kiracıda kapalıysa uç 403 döner; ret metni servis testinde sabit
            assert ret.status_code == 422 and ret.json()["detail"] == pay.ESLESMEDI and k["b_firma"] not in ret.text
    finally:
        api_main.app.dependency_overrides.clear()
