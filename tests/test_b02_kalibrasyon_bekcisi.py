"""B02 — kalibrasyon bütünlük bekçisi. Veriler SENTETİKTİR.

`calibrations` satırında iki ayrı kapı vardır: Mod B KABUL kapısı `quality_json.kapi.gecti`, hibrit (Mod C) kapısı `gate_json.gecti`.
Sınanan kilitler: (1) kabul kapısını geçtiği kayıtlı olmayan kalibrasyon aktif yazılmaz; (2) hibrit kapısını geçmemiş kayıt mode 'C' damgalanmaz;
(3) kabul kapısı açıkça false olan aktif satır servis edilmez ve UI okumasına gelmez.
Ayrıca SABİTLENEN olağan durum: hibrit adayı reddedilmiş (gate_json.gecti=false) ya da hiç denenmemiş (gate_json boş) Mod B kalibrasyonu geçerlidir ve SERVİS EDİLİR."""
from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

KOK = Path(__file__).resolve().parents[1]


def _bekci():
    """Geç içe aktarım: bekçi modülü olmayan (düzeltmesiz) ağaçta veritabanı testleri yine DAVRANIŞLA sınanır; yalnız modüle dayanan testler modül yokluğundan düşer."""
    from pvquant.services import kalibrasyon_bekcisi
    return kalibrasyon_bekcisi


# ------------------------------------------------------------------------------------------------ saf
def test_iki_kapi_ayri_okunur():
    kb = _bekci()
    assert kb.kabul_kapisi({"kapi": {"gecti": True}}) is True and kb.kabul_kapisi({"kapi": {"gecti": False, "sebep": "tavan"}}) is False
    assert kb.kabul_kapisi('{"kapi": {"gecti": false}}') is False                                   # metin olarak gelen JSON
    for eski in (None, {}, {"mape_pct": 7.1}, {"kapi": None}, {"kapi": {}}, {"kapi": {"gecti": "evet"}}, "bozuk json", 5):
        assert kb.kabul_kapisi(eski) is None                                                         # kapı kaydı yok / okunamıyor: bilinmiyor (uydurulmaz)
    assert kb.hibrit_kapisi_gecti({"denendi": True, "gecti": True}) is True
    for g in (None, {}, {"denendi": True, "gecti": False}, {"denendi": False}, {"gecti": "true"}, {"gecti": 1}, "x"):
        assert kb.hibrit_kapisi_gecti(g) is False                                                   # yalnız açıkça true geçer


def test_aktiflestirme_kilidi_yalniz_kabul_kapisi_gectiyse_izin_verir():
    kb = _bekci()
    kb.aktiflestirme_kilidi({"gecti": True, "sebep": None})                                         # istisna yok
    for kotu in ({"gecti": False, "sebep": "örneklem dışı hata tavanın üstünde"}, {"sebep": "x"}, {}, None, {"gecti": "true"}, {"gecti": 1}):
        with pytest.raises(kb.KalibrasyonBekciHatasi, match="kabul kapısını geçtiği kayıtlı değil"):
            kb.aktiflestirme_kilidi(kotu)
    with pytest.raises(kb.KalibrasyonBekciHatasi, match="tavanın üstünde"):                          # kapının kendi gerekçesi iletide taşınır
        kb.aktiflestirme_kilidi({"gecti": False, "sebep": "örneklem dışı hata tavanın üstünde"})


def test_mod_c_damga_kilidi_yalniz_hibrit_kapisi_gectiyse_izin_verir():
    kb = _bekci()
    kb.mod_c_damga_kilidi({"denendi": True, "gecti": True, "hata": False})
    for kotu in ({"denendi": True, "gecti": False}, {"denendi": False, "gecti": False}, {}, None):
        with pytest.raises(kb.KalibrasyonBekciHatasi, match="hibrit kapısını geçtiği kayıtlı değil"):
            kb.mod_c_damga_kilidi(kotu)


def test_servis_kurali_sql_ile_saf_karsiligi_ayni_ve_eski_kayit_okunur():
    kb = _bekci()
    assert kb.SERVIS_KOSULU_SQL == "COALESCE(quality_json->'kapi'->>'gecti', 'true') <> 'false'"
    assert kb.servis_edilebilir({"kapi": {"gecti": True}}) and kb.servis_edilebilir({}) and kb.servis_edilebilir(None) and kb.servis_edilebilir({"mape_pct": 5})
    assert not kb.servis_edilebilir({"kapi": {"gecti": False}}) and not kb.servis_edilebilir({"kapi": {"gecti": "false"}})


def test_kilitler_servis_koduna_bagli():
    cs = (KOK / "src" / "pvquant" / "services" / "calib_service.py").read_text(encoding="utf-8")
    fs = (KOK / "src" / "pvquant" / "services" / "forecast_service.py").read_text(encoding="utf-8")
    i = cs.index("_kb.aktiflestirme_kilidi(kapi_kaydi)")
    assert i < cs.index('"UPDATE calibrations SET active=false WHERE plant_id=:p"')                   # önceki aktif kayıt pasife alınmadan ÖNCE
    assert cs.index("_kb.mod_c_damga_kilidi(gate)") < cs.index("_bayt = pickle.dumps(hyb.model)")    # artefakt yazılmadan ÖNCE
    assert cs.count("AND active AND {_kb.SERVIS_KOSULU_SQL}") == 1 and fs.count("AND active AND {_kb.SERVIS_KOSULU_SQL}") == 1


def test_artefakt_yazimi_hibrit_kapisi_gecmemisse_hicbir_sey_yazmadan_reddeder(monkeypatch):
    from pvquant.services import calib_service as cs

    def yasak(*a, **kw):
        raise AssertionError("kilit veritabanına ulaşılmadan önce durdurmalıydı")
    monkeypatch.setattr(cs, "tenant_baglami", yasak)
    monkeypatch.setattr(cs.pickle, "dumps", yasak)
    servis = {"kalibrasyon_id": str(uuid.uuid4()), "eta_bos": 0.85, "bg": 0.0, "kaynak": "yeni"}
    for gate in ({"denendi": True, "gecti": False, "hata": False}, None):
        with pytest.raises(RuntimeError, match="mode 'C' damgalanmadı"):
            cs._artefakt_yaz("t", {"id": "p"}, object(), object(), gate, servis, None, None, kalibrasyon_mode_c=True)


# ------------------------------------------------------------------------------------------------ gerçek ürün yolu (veritabanı)
@pytest.fixture()
def santraller():
    """Bir kuruluş, dört santral; her birinde TEK aktif Mod B kalibrasyonu, kapı kayıtları farklı."""
    from pvquant.db import bakim_baglami, sistem_baglami
    tid = str(uuid.uuid4())
    durumlar = {
        "hibrit_reddedildi": ({"kapi": {"gecti": True, "sebep": None}}, {"denendi": True, "gecti": False, "hata": False, "sebep": "iyileşme eşiğin altında"}),
        "hibrit_denenmedi": ({"kapi": {"gecti": True, "sebep": None}}, None),
        "eski_kayit": ({"mape_pct": 6.4}, None),                                             # kapı kaydı sonradan eklendi; eski satır taşımaz
        "kabul_gecmedi": ({"kapi": {"gecti": False, "sebep": "örneklem dışı hata tavanın üstünde"}}, None),
    }
    out = {}
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'b02-bekci-test', 'active')"), {"t": tid})
        for ad, (q, g) in durumlar.items():
            pid = str(uuid.uuid4())
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                           "VALUES(:p, :t, :ad, 1200, 1000, 37.0, 32.0, 'Europe/Istanbul', '{}')"), {"p": pid, "t": tid, "ad": f"B02 {ad}"})
            cid = s.execute(text("INSERT INTO calibrations(tenant_id, plant_id, mode, params_json, quality_json, gate_json, active) "
                                 "VALUES(:t, :p, 'B', '{\"eta_bos\": 0.85, \"bg\": 0.0}', CAST(:q AS jsonb), CAST(:g AS jsonb), true) RETURNING id"),
                            {"t": tid, "p": pid, "q": json.dumps(q), "g": (json.dumps(g) if g is not None else None)}).scalar()
            out[ad] = ({"id": pid, "tenant_id": tid, "name": f"B02 {ad}", "capacity_kwp": 1200.0, "ac_limit_kw": 1000.0, "lat": 37.0, "lon": 32.0,
                        "tz": "Europe/Istanbul", "params_json": {}}, str(cid))
    yield tid, out
    with bakim_baglami() as s:
        for t in ("forecast_values", "forecast_runs", "calibrations", "plants"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


def test_db_hibrit_adayi_reddedilmis_mod_b_kalibrasyonu_gecerlidir_ve_servis_edilir(santraller):
    """OLAĞAN durum: active ∧ gate_json.gecti=false (ya da gate_json boş). Bekçi bunu ENGELLEMEZ."""
    from pvquant.services import calib_service as cs
    from pvquant.services import forecast_service as fs
    tid, st = santraller
    for ad in ("hibrit_reddedildi", "hibrit_denenmedi", "eski_kayit"):
        plant, cid = st[ad]
        g = fs.girdileri_topla(tid, plant, 3)
        assert g.mode == "B" and str(g.kalibrasyon_id) == cid and g.kalibrasyon_params["eta_bos"] == 0.85, ad
        r = cs.aktif_kalibrasyon(tid, plant["id"])
        assert r is not None and str(r.id) == cid and cs._servis_kalibrasyonu(tid, plant["id"])["kalibrasyon_id"] == cid, ad
    assert cs.aktif_kalibrasyon(tid, st["hibrit_reddedildi"][0]["id"]).gate_json["gecti"] is False       # kapı kaydı değişmeden duruyor


def test_db_kabul_kapisini_gecmemis_aktif_satir_servis_edilmez_ve_gizlenmez(santraller, caplog):
    from pvquant.db import tenant_baglami
    from pvquant.services import calib_service as cs
    from pvquant.services import forecast_service as fs
    tid, st = santraller
    plant, cid = st["kabul_gecmedi"]
    with tenant_baglami(tid) as s:                                                            # ön koşul: satır veritabanında aktif işaretli duruyor
        assert s.execute(text("SELECT active FROM calibrations WHERE id = CAST(:c AS uuid)"), {"c": cid}).scalar() is True
    with caplog.at_level(logging.WARNING):
        g = fs.girdileri_topla(tid, plant, 3)
    assert g.mode == "A" and g.kalibrasyon_id is None and g.kalibrasyon_params is None           # kalibrasyonsuz yola düşüldü; geçmemiş parametreler kullanılmadı
    assert any("kalibrasyon bekçisi" in m and "servis edilmedi" in m for m in caplog.messages)   # sessiz değil
    assert cs.aktif_kalibrasyon(tid, plant["id"]) is None and cs.kalibrasyon_ozeti(tid, plant["id"]) is None and cs._servis_kalibrasyonu(tid, plant["id"]) is None
    with tenant_baglami(tid) as s:                                                            # bekçi satırı DEĞİŞTİRMEZ (yalnız servis kararı); düzeltme insan işidir
        assert s.execute(text("SELECT active FROM calibrations WHERE id = CAST(:c AS uuid)"), {"c": cid}).scalar() is True


def test_db_sql_kosulu_saf_kuralla_ayni_satirlari_secer(santraller):
    from pvquant.db import tenant_baglami
    kb = _bekci()
    tid, st = santraller
    with tenant_baglami(tid) as s:
        rows = s.execute(text(f"SELECT id::text AS id, quality_json, ({kb.SERVIS_KOSULU_SQL}) AS gecer FROM calibrations WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid}).fetchall()
    assert len(rows) == 4 and sum(1 for r in rows if r.gecer) == 3
    for r in rows:
        assert bool(r.gecer) == kb.servis_edilebilir(r.quality_json)
