"""Faz 9 güvenlik/sözleşme paketi — P3 (RLS: users/tenants/kullanim_sayac), P4 (12 yalnız-ekleme tabloda REVOKE + kgup_surum_temizle),
P9 (iş sonucu sözleşmesi: boş «ok» yok). Göç v2683_faz9_guvenlik, 13.12.2026.

Kaynak: ~/Desktop/PVQuant_Faz9_Uygulama_ve_Dogrulama/06 §2.2 (F9-E01/E02), 07 (F9-F02), 10 (P3/P4/P9 satırları).
DB testleri CI'da (pvq_api rolü + bakım DSN) koşar; yerelde DB yoksa atlanır. P9 sözleşme testleri DB'siz."""
from __future__ import annotations

import ast
import json
import os
import uuid
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]

P4_TABLOLAR = ["uzlastirma_bildirimi", "uzlastirma_saatlik", "kgup_surum", "dogrulama_sonuc", "finansal_etki_sonuc", "portfoy_sonuc",
               "report_log", "paylasim_denetim", "canli_ornek", "sayac_yukleme", "kaynak_saatlik", "edge_alim"]
P3_TABLOLAR = {"users": "tenant_id", "tenants": "id", "kullanim_sayac": "tenant_id"}


def _db_var() -> bool:
    try:
        from sqlalchemy import text

        from pvquant.db import sistem_baglami
        with sistem_baglami() as s:
            s.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


db = pytest.mark.skipif(not _db_var(), reason="test DB yok (CI'da koşar)")


# ----------------------------------------------------------------------------------------------------------------------------- P3
@pytest.fixture
def iki_kiraci_p3():
    """A ve B kiracısı, her birinde bir kullanıcı ve bir kullanım sayacı satırı (sistem bağlamı, pvq_api BYPASSRLS)."""
    from sqlalchemy import text

    from pvquant.db import bakim_baglami, sistem_baglami
    iz = uuid.uuid4().hex[:8]
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    ua, ub = str(uuid.uuid4()), str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name) VALUES(:a, :an), (:b, :bn)"), {"a": a, "an": f"p3-A-{iz}", "b": b, "bn": f"p3-B-{iz}"})
        s.execute(text("INSERT INTO users(id, tenant_id, email, pw_hash, role) VALUES(:u, :t, :e, 'x', 'admin')"),
                  {"u": ua, "t": a, "e": f"p3a-{iz}@ornek.invalid"})
        s.execute(text("INSERT INTO users(id, tenant_id, email, pw_hash, role) VALUES(:u, :t, :e, 'x', 'viewer')"),
                  {"u": ub, "t": b, "e": f"p3b-{iz}@ornek.invalid"})
        s.execute(text("INSERT INTO kullanim_sayac(tenant_id, gun, tur, adet) VALUES (CAST(:a AS uuid), CURRENT_DATE, 'p3_test', 1), "
                       "(CAST(:b AS uuid), CURRENT_DATE, 'p3_test', 7)"), {"a": a, "b": b})
    yield {"a": a, "b": b, "ua": ua, "ub": ub}
    for ctx in (bakim_baglami, sistem_baglami):
        try:
            with ctx() as s:
                s.execute(text("DELETE FROM kullanim_sayac WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": a, "b": b})
                s.execute(text("DELETE FROM users WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": a, "b": b})
                s.execute(text("DELETE FROM tenants WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": a, "b": b})
            break
        except Exception:   # ikinci bağlamla dener
            continue


@db
def test_p3_politikalar_ve_force_rls():
    """users/tenants/kullanim_sayac: RLS açık, FORCE açık, p_<tablo> politikası var ve kiracı sütununu kullanır."""
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        for tablo, sutun in P3_TABLOLAR.items():
            r = s.execute(text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = to_regclass(:t)"), {"t": tablo}).first()
            assert r is not None and bool(r.relrowsecurity) and bool(r.relforcerowsecurity), f"{tablo}: RLS/FORCE kapalı"
            pol = s.execute(text("SELECT qual, with_check FROM pg_policies WHERE tablename = :t AND policyname = :p"),
                            {"t": tablo, "p": f"p_{tablo}"}).first()
            assert pol is not None, f"p_{tablo} politikası yok"
            assert sutun in (pol.qual or "") and "app.tenant_id" in (pol.qual or "") and "app.tenant_id" in (pol.with_check or "")


@db
def test_p3_kiraci_yalitimi_ve_mesru_erisim(iki_kiraci_p3):
    """A bağlamında (pvq_app + app.tenant_id=A): B'nin kullanıcı/kiracı/sayaç satırı görünmez ve değiştirilemez; A kendi satırlarını
    okur, günceller ve yazar (meşru yollar bozulmaz: alarm_service kullanıcı listesi, yetki_service sayaç/kiracı okumaları)."""
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from pvquant.db import tenant_baglami
    k = iki_kiraci_p3
    with tenant_baglami(k["a"]) as s:
        # yalıtım (F9-E01 kapanışı)
        assert s.execute(text("SELECT count(*) FROM users WHERE tenant_id = CAST(:b AS uuid)"), {"b": k["b"]}).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM tenants WHERE id = CAST(:b AS uuid)"), {"b": k["b"]}).scalar() == 0
        assert s.execute(text("SELECT count(*) FROM kullanim_sayac WHERE tenant_id = CAST(:b AS uuid)"), {"b": k["b"]}).scalar() == 0
        assert s.execute(text("SELECT coalesce(sum(adet), 0) FROM kullanim_sayac WHERE tur = 'p3_test'")).scalar() == 1   # yalnız A'nın 1'i
        assert s.execute(text("UPDATE users SET role = role WHERE id = CAST(:u AS uuid)"), {"u": k["ub"]}).rowcount == 0
        assert s.execute(text("UPDATE tenants SET name = name WHERE id = CAST(:b AS uuid)"), {"b": k["b"]}).rowcount == 0
        # meşru erişim (aynı kiracı)
        assert s.execute(text("SELECT count(*) FROM users WHERE tenant_id = CAST(:a AS uuid)"), {"a": k["a"]}).scalar() == 1
        assert s.execute(text("SELECT name FROM tenants WHERE id = CAST(:a AS uuid)"), {"a": k["a"]}).scalar().startswith("p3-A-")
        assert s.execute(text("UPDATE users SET role = role WHERE id = CAST(:u AS uuid)"), {"u": k["ua"]}).rowcount == 1
        s.execute(text("INSERT INTO kullanim_sayac(tenant_id, gun, tur, adet) VALUES (CAST(:a AS uuid), CURRENT_DATE - 1, 'p3_test', 2)"), {"a": k["a"]})
    # A bağlamından B adına yazmak WITH CHECK ile reddedilir
    with pytest.raises(DBAPIError):
        with tenant_baglami(k["a"]) as s:
            s.execute(text("INSERT INTO kullanim_sayac(tenant_id, gun, tur, adet) VALUES (CAST(:b AS uuid), CURRENT_DATE - 2, 'p3_test', 9)"), {"b": k["b"]})
    with pytest.raises(DBAPIError):
        with tenant_baglami(k["a"]) as s:
            s.execute(text("INSERT INTO users(tenant_id, email, pw_hash, role) VALUES (CAST(:b AS uuid), :e, 'x', 'viewer')"),
                      {"b": k["b"], "e": f"sizinti-{uuid.uuid4().hex[:6]}@ornek.invalid"})


@db
def test_p3_sistem_baglami_kiracilar_arasi_okur(iki_kiraci_p3):
    """Giriş/platform/paylaşım yolları (sistem bağlamı, pvq_api BYPASSRLS) iki kiracıyı da görmeye devam eder — davranış değişmez."""
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    k = iki_kiraci_p3
    with sistem_baglami() as s:
        assert s.execute(text("SELECT count(*) FROM tenants WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": k["a"], "b": k["b"]}).scalar() == 2
        assert s.execute(text("SELECT count(*) FROM users WHERE tenant_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"), {"a": k["a"], "b": k["b"]}).scalar() == 2


# ----------------------------------------------------------------------------------------------------------------------------- P4
@db
def test_p4_yalniz_ekleme_tablolarinda_update_delete_yok():
    """F9-E02'nin 12 tablosu: pvq_api ve pvq_app için UPDATE/DELETE yok; SELECT/INSERT (pvq_api) durur."""
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        for t in P4_TABLOLAR:
            assert s.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": t}).scalar(), f"{t} yok"
            for rol in ("pvq_api", "pvq_app"):
                for yetki in ("UPDATE", "DELETE"):
                    assert s.execute(text(f"SELECT has_table_privilege('{rol}', :t, '{yetki}')"), {"t": t}).scalar() is False, f"{rol} {yetki} {t} AÇIK"
            for yetki in ("SELECT", "INSERT"):
                assert s.execute(text(f"SELECT has_table_privilege('pvq_api', :t, '{yetki}')"), {"t": t}).scalar() is True, f"pvq_api {yetki} {t} eksik"


@db
def test_p4_kgup_surum_temizle_fonksiyonu():
    """Saklama silmesinin tek izinli yolu: SECURITY DEFINER kgup_surum_temizle(ay); pvq_api EXECUTE alır, PUBLIC almaz; ay<=0 dokunmaz;
    taban 15 ay fonksiyonun içinde (ay=3 → 15). Uygulama rolüyle doğrudan DELETE reddedilir (CI: pvq_api)."""
    from sqlalchemy import text

    from pvquant.db import sistem_baglami
    with sistem_baglami() as s:
        r = s.execute(text("SELECT p.prosecdef, has_function_privilege('pvq_api', p.oid, 'EXECUTE') AS api, "
                           "has_function_privilege('pvq_app', p.oid, 'EXECUTE') AS app FROM pg_proc p WHERE p.proname = 'kgup_surum_temizle'")).first()
        assert r is not None and bool(r.prosecdef) and bool(r.api) and not bool(r.app)
        assert s.execute(text("SELECT kgup_surum_temizle(0)")).scalar() == 0
        assert s.execute(text("SELECT kgup_surum_temizle(NULL)")).scalar() == 0
        assert s.execute(text("SELECT kgup_surum_temizle(3)")).scalar() >= 0   # taban 15 → yalnız 15+ ay eski silinir (test DB'de yoktur)
    if "pvq_api" in os.environ.get("PVQ_DB_URL", ""):
        from sqlalchemy.exc import DBAPIError
        with pytest.raises(DBAPIError) as e:
            with sistem_baglami() as s:
                s.execute(text("DELETE FROM kgup_surum WHERE false"))
        assert "permission denied" in str(e.value).lower()


# ----------------------------------------------------------------------------------------------------------------------------- P9
def _is_fonksiyonlari():
    """apps/worker/main.py içinde _logla(...)/_logla_tek(...) ile sarılan iş fonksiyonları → (ad, FunctionDef, kaynak)."""
    import importlib
    import inspect

    kaynak = (KOK / "apps" / "worker" / "main.py").read_text(encoding="utf-8")
    agac = ast.parse(kaynak)
    yerel = {n.name: n for n in ast.walk(agac) if isinstance(n, ast.FunctionDef)}
    takma = {}   # worker'daki ad → (modül, gerçek ad)
    for n in ast.walk(agac):
        if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("pvquant."):
            for a in n.names:
                takma[a.asname or a.name] = (n.module, a.name)
    isler = []
    for n in ast.walk(agac):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("_logla", "_logla_tek") and len(n.args) >= 2:
            arg = n.args[1]
            if isinstance(arg, ast.Name):
                if arg.id in yerel:
                    isler.append((arg.id, yerel[arg.id], "apps/worker/main.py"))
                elif arg.id in takma:
                    mod, gercek = takma[arg.id]
                    src = inspect.getsource(importlib.import_module(mod))
                    fd = {f.name: f for f in ast.walk(ast.parse(src)) if isinstance(f, ast.FunctionDef)}[gercek]
                    isler.append((f"{mod}.{gercek}", fd, mod))
            elif isinstance(arg, ast.Attribute) and isinstance(arg.value, ast.Name):   # hizmet_uyari_service.calistir gibi
                m, g = takma.get(arg.value.id, (None, arg.value.id))   # `from pvquant.services import X` → modül pvquant.services.X
                mod = f"{m}.{g}" if m else f"pvquant.services.{g}"
                src = inspect.getsource(importlib.import_module(mod))
                fd = {f.name: f for f in ast.walk(ast.parse(src)) if isinstance(f, ast.FunctionDef)}[arg.attr]
                isler.append((f"{mod}.{arg.attr}", fd, mod))
    return isler


def _biter(govde: list) -> bool:
    """Gövde her yolda Return/Raise ile biter mi (With/If/Try/For-else içine iner); örtük None dönüşü yoktur."""
    if not govde:
        return False
    son = govde[-1]
    if isinstance(son, (ast.Return, ast.Raise)):
        return True
    if isinstance(son, ast.With):
        return _biter(son.body)
    if isinstance(son, ast.If):
        return bool(son.orelse) and _biter(son.body) and _biter(son.orelse)
    if isinstance(son, ast.Try):
        return _biter(son.body) and all(_biter(h.body) for h in son.handlers) and (not son.orelse or _biter(son.orelse))
    return False


def test_p9_sozlesme_statik_her_is_sonuc_doner():
    """F9-F02 sözleşmesi (statik): _logla/_logla_tek ile sarılan HER iş her yolda değerli `return` ile biter; çıplak `return` yok.
    Böylece jobs_log'a boş «ok» düşüremez; None kalırsa _sonuc_yok 'atlandi' yazar (dinamik emniyet)."""
    isler = _is_fonksiyonlari()
    assert len(isler) >= 25, [a for a, _, _ in isler]
    sorunlar = []
    for ad, fd, _ in isler:
        for n in ast.walk(fd):
            if isinstance(n, ast.Return) and n.value is None:
                sorunlar.append(f"{ad}: çıplak return (satır {n.lineno})")
        if not _biter(fd.body):
            sorunlar.append(f"{ad}: gövde return ile bitmiyor (örtük None)")
    assert sorunlar == [], sorunlar


class _SahteOturum:
    def __init__(self, kayit):
        self.kayit = kayit

    def execute(self, stmt, params=None):
        self.kayit.append(params or {})

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_p9_logla_tek_none_ve_bos_sonuc_atlandi(monkeypatch):
    """_logla_tek: None / boş sözlük / boş metin → status 'atlandi', sonuc_json {durum: atlandi, neden: sonuc_yok}; dolu sonuç 'ok'."""
    import apps.worker.main as w
    kayit = []
    monkeypatch.setattr(w, "sistem_baglami", lambda: _SahteOturum(kayit))
    w._logla_tek("t_none", lambda: None)()
    w._logla_tek("t_bos_dict", lambda: {})()
    w._logla_tek("t_bos_str", lambda: "   ")()
    w._logla_tek("t_dolu", lambda: {"durum": "ok", "n": 3})()
    w._logla_tek("t_hata", lambda: (_ for _ in ()).throw(RuntimeError("p9 sentetik")))()
    r = {k["j"]: k for k in kayit}
    for j in ("t_none", "t_bos_dict", "t_bos_str"):
        assert r[j]["s"] == "atlandi" and "sonuç bildirmedi" in r[j]["d"]
        assert json.loads(r[j]["sj"]) == {"durum": "atlandi", "neden": w.SONUC_YOK_NEDEN, "mesaj": r[j]["d"]}
    assert r["t_dolu"]["s"] == "ok" and json.loads(r["t_dolu"]["sj"])["n"] == 3
    assert r["t_hata"]["s"] == "error" and "p9 sentetik" in r["t_hata"]["d"]


def test_p9_logla_santral_dongusu_none_atlandi(monkeypatch):
    """_logla (santral başına): None dönen iş 'atlandi' + sonuc_yok; sözlük dönen 'ok' ve sonuc_json dolu."""
    import apps.worker.main as w
    kayit = []
    monkeypatch.setattr(w, "sistem_baglami", lambda: _SahteOturum(kayit))
    santral = {"id": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4()), "name": "P9"}
    monkeypatch.setattr(w, "_tum_santraller", lambda: [santral])
    w._logla("p9_none", lambda p: None)()
    w._logla("p9_dolu", lambda p: {"durum": "ok", "kosu_id": "k"})()
    r = {k["j"]: k for k in kayit}
    assert r["p9_none"]["s"] == "atlandi" and json.loads(r["p9_none"]["sj"])["neden"] == "sonuc_yok" and r["p9_none"]["p"] == santral["id"]
    assert r["p9_dolu"]["s"] == "ok" and json.loads(r["p9_dolu"]["sj"])["kosu_id"] == "k"


def test_p9_gece_meteo_kapali_kaynak_atlandi(monkeypatch):
    import apps.worker.main as w
    import pvquant.config as cfg
    monkeypatch.setattr(cfg, "get_settings", lambda: type("S", (), {"meteo_kaynak": "openmeteo"})())
    r = w.gece_meteo()
    assert r == {"durum": "atlandi", "neden": "meteo kaynağı açık NWP değil"}


def test_p9_gece_yedek_kapali_atlandi(monkeypatch, tmp_path):
    import apps.worker.main as w
    monkeypatch.setenv("PVQ_YEDEK_KAPALI", "1")
    r = w.gece_yedek()
    assert r["durum"] == "atlandi" and r["neden"] == "PVQ_YEDEK_KAPALI"
    assert list(tmp_path.glob("pvq_*.sql.gz")) == []


def test_p9_acilis_yakalama_sozluk(monkeypatch):
    """Taze → 'atlandi' (tur yok); bayat → 'ok' + bayat listesi (tam_tur bir kez)."""
    import apps.worker.main as w
    from pvquant.services import isler_service as js
    kosulan = []
    monkeypatch.setattr(w, "tam_tur", lambda: kosulan.append(1))
    monkeypatch.setattr(js, "bayat_isler", lambda saat=30, tenant_id=None: [])
    monkeypatch.setattr(js, "kacan_isler_db", lambda slotlar, simdi=None: [])
    r = w.acilis_yakalama()
    assert r["durum"] == "atlandi" and kosulan == []
    monkeypatch.setattr(js, "bayat_isler", lambda saat=30, tenant_id=None: ["sabah_tahmin"])
    r = w.acilis_yakalama()
    assert r == {"durum": "ok", "tur": "tam", "bayat": ["sabah_tahmin"], "kacan": []} and kosulan == [1]


def test_p9_alarm_isleri_kural_secili_degilse_atlandi():
    """alarm_service: kural seçili değilken DB'ye dokunmadan yapılı 'atlandi' döner (önceden None → boş «ok»)."""
    from pvquant.services import alarm_service as a
    santral = {"id": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4()), "name": "P9", "params_json": {}}
    assert a.kgup_kontrol(santral)["durum"] == "atlandi"
    assert a.kgup_revizyon_kontrol(santral)["durum"] == "atlandi"
    assert a.iletisim_kontrol(santral) == {"durum": "atlandi", "neden": "kural seçili değil", "kural": "iletisim_kesintisi"}
    assert a.ptf_kontrol(santral)["kural"] == "ptf_dusuk_saat"
    assert a.hatirlatma_teminat(santral)["durum"] == "atlandi" and a.hatirlatma_avans(santral)["kural"] == "avans_hatirlatma"


def test_p9_hata_sayimi_atlandiyi_hata_saymaz():
    """sistem_service: «yalnız hata» süzgeci ve son_hata alt sorgusu 'atlandi'yi hata saymaz (G1 sınıflamasıyla aynı)."""
    kaynak = (KOK / "src" / "pvquant" / "services" / "sistem_service.py").read_text(encoding="utf-8")
    assert "j.status <> 'ok'" not in kaynak
    assert kaynak.count("j.status NOT IN ('ok', 'atlandi')") == 2


def test_v2683_gocu_kapsam():
    """Göç dosyası: 3 RLS tablosu, 12 yalnız-ekleme tablosu, SECURITY DEFINER fonksiyon, geri dönüş; BEKLENEN_ALEMBIC örnek conf ile uyumlu."""
    g = (KOK / "alembic" / "versions" / "v2683_faz9_guvenlik.py").read_text(encoding="utf-8")
    assert 'down_revision = "v2682_meteo_deneyleri"' in g and 'revision = "v2683_faz9_guvenlik"' in g
    for t in P3_TABLOLAR:
        assert f'("{t}", ' in g
    for t in P4_TABLOLAR:
        assert f'"{t}"' in g
    assert "SECURITY DEFINER" in g and "kgup_surum_temizle" in g and "IF ay < 15 THEN ay := 15" in g
    assert "def downgrade" in g and "DISABLE ROW LEVEL SECURITY" in g and "GRANT UPDATE, DELETE ON" in g
    conf = (KOK / "ops" / "ops.env.ornek").read_text(encoding="utf-8")
    assert "BEKLENEN_ALEMBIC=v2683_faz9_guvenlik" in conf
