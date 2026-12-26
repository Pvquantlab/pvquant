"""v2694 (17.12.2026, §53) — devreye alma tarihi tarihli santral bilgisinde: doğrulama, öncelik/çelişki, eski alan uyumu (isletmeye_giris),
pilot hazırlık + değere bağlı onay entegrasyonu, göç dosyası sözleşmesi; DB testi (CI) sürüm tarihçesi ve çift yazım."""
from __future__ import annotations

import re
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from pvquant.services import pilot_hazirlik_service as ph, santral_kunye_service as sk


def test_dogrulama_tarih_kurallari():
    assert sk._dogrula({"devreye_alma_tarihi": "2025-03-01"}) == {"devreye_alma_tarihi": date(2025, 3, 1)}
    assert sk._dogrula({"devreye_alma_tarihi": date(2024, 6, 15)}) == {"devreye_alma_tarihi": date(2024, 6, 15)}
    assert sk._dogrula({"devreye_alma_tarihi": ""}) == {"devreye_alma_tarihi": None}
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        sk._dogrula({"devreye_alma_tarihi": "01.03.2025"})
    with pytest.raises(ValueError, match="gelecekte"):
        sk._dogrula({"devreye_alma_tarihi": (date.today() + timedelta(days=1)).isoformat()})
    with pytest.raises(ValueError, match="öncesi"):
        sk._dogrula({"devreye_alma_tarihi": "1985-01-01"})
    assert "devreye_alma_tarihi" in sk.ALANLAR and sk.PARAMS_ANAHTARI["devreye_alma_tarihi"] == "isletmeye_giris"      # eski P3a alanına çift yazım


def test_satir_tarih_iso():
    r = {"id": 1, "plant_id": "p", "tenant_id": "t", "gecerli_bas": date(2000, 1, 1), "gecerli_bit": None, "devreye_alma_tarihi": date(2025, 3, 1), "olusturan": None, "olusturma": None,
         **{k: None for k in sk.SAYISAL}}
    d = sk._satir(r); assert d["devreye_alma_tarihi"] == "2025-03-01" and d["gecerli_bas"] == "2000-01-01"


def test_oncelik_ve_celiski_deterministik():
    plant = {"params_json": {"isletmeye_giris": "2025-03-01", "devreye_alma_tarihi": "2025-02-01"}}
    d = sk.devreye_alma(plant, {"devreye_alma_tarihi": "2025-04-01", "dogrulama": "belgeli", "gecerli_bas": "2025-12-17"})
    assert d["deger"] == "2025-04-01" and d["belgeli"] is True and d["teknik_kaynak"] == "santral_kunye.devreye_alma_tarihi" and d["kaynak"] == "Tarihli santral bilgileri" and set(d["celiski"]) == {"işletmeye giriş kaydı 2025-03-01", "önceki kayıt 2025-02-01"}
    assert d["gecerli_bas"] == "2025-12-17" and "tarihli santral bilgisi geçerli" in d["not"]                                       # sürüm geçerliliği ≠ devreye alma
    e = sk.devreye_alma(plant, {"devreye_alma_tarihi": None, "dogrulama": "beyan"})
    assert e["deger"] == "2025-03-01" and e["teknik_kaynak"] == "params_json.isletmeye_giris" and "İşletmeye giriş" in e["kaynak"] and e["celiski"] == ["önceki kayıt 2025-02-01"] and e["belgeli"] is False
    f = sk.devreye_alma({"params_json": {"devreye_alma_tarihi": "2025-02-01"}}, None); assert f["deger"] == "2025-02-01" and f["teknik_kaynak"] == "params_json.devreye_alma_tarihi" and "Önceki kayıt" in f["kaynak"]
    g = sk.devreye_alma({"params_json": {}}, {"devreye_alma_tarihi": None}); assert g["deger"] is None and "varsayılmaz" in g["not"]
    h = sk.devreye_alma({"params_json": {"isletmeye_giris": "bozuk"}}, None); assert h["deger"] is None                      # bozuk eski değer uydurulmaz
    ayni = sk.devreye_alma({"params_json": {"isletmeye_giris": "2025-04-01"}}, {"devreye_alma_tarihi": date(2025, 4, 1)}); assert ayni["celiski"] is None


def _plant(**k):
    p = {"id": "p1", "name": "T", "capacity_kwp": 1000.0, "lat": 37.7, "lon": 33.5, "tz": "Europe/Istanbul", "tilt": None, "azimuth": None, "panel_tech": "bifacial", "ac_limit_kw": None, "params_json": {}}
    p.update(k); return p


def test_pilot_hazirlik_devreye_alma_tarihli_belgeli_ve_degere_bagli_onay():
    kunye = {"ac_kw": None, "olcum_siniri": None, "dogrulama": "belgeli", "devreye_alma_tarihi": "2025-03-01", "gecerli_bas": "2025-12-17"}
    a = ph.kunye_tamlik(_plant(params_json={"isletmeye_giris": "2025-02-01"}), kunye)["alanlar"]["devreye_alma_tarihi"]
    assert a["durum"] == "dogrulandi" and a["deger"] == "2025-03-01" and "Farklı tarih" in a["not"] and "Tarihli" in a["kaynak"] and a["teknik_kaynak"] == "santral_kunye.devreye_alma_tarihi"   # belge kazanır, çelişki görünür
    b = ph.kunye_tamlik(_plant(params_json={"isletmeye_giris": "2025-02-01", "kunye_onay": {"devreye_alma_tarihi": {"onay": True, "deger": "2025-02-01"}}}), None)["alanlar"]["devreye_alma_tarihi"]
    assert b["durum"] == "dogrulandi" and b["teknik_kaynak"] == "params_json.isletmeye_giris"                                                  # eski alan + değerli onay
    c = ph.kunye_tamlik(_plant(params_json={"isletmeye_giris": "2025-02-01", "kunye_onay": {"devreye_alma_tarihi": {"onay": True, "deger": "2025-02-01"}}}),
                        {"devreye_alma_tarihi": "2025-03-01", "dogrulama": "beyan"})["alanlar"]["devreye_alma_tarihi"]
    assert c["durum"] == "eski" and c["deger"] == "2025-03-01"                                                               # tarihli kayıt değişti → onay eskidi
    d = ph.kunye_tamlik(_plant(), None)["alanlar"]["devreye_alma_tarihi"]; assert d["durum"] == "eksik" and "varsayılmaz" in d["not"]


def test_onayla_devreye_alma_tarihli_kunyeye_yazar(monkeypatch):
    from pvquant.services import plant_service
    cagri = {}
    durum = {"plant": _plant(), "kunye": None}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(durum["plant"]))
    monkeypatch.setattr(plant_service, "params_birlestir", lambda t, p, **k: (durum["plant"]["params_json"].update(k), durum["plant"]["params_json"])[1])
    monkeypatch.setattr(sk, "guncel", lambda t, p: durum["kunye"])
    monkeypatch.setattr(sk, "ilk_surum", lambda t, p, **k: cagri.setdefault("ilk", k) or 1)
    def yeni_surum(t, p, *, gecerli_bas, aktor_id=None, kaynak="beyan", dogrulama="beyan", belge_adi=None, notlar=None, **alanlar):
        cagri["yeni"] = {"gecerli_bas": gecerli_bas, "kaynak": kaynak, "dogrulama": dogrulama, **alanlar}
        durum["kunye"] = {"devreye_alma_tarihi": alanlar["devreye_alma_tarihi"], "dogrulama": dogrulama, "gecerli_bas": str(gecerli_bas)}
        durum["plant"]["params_json"]["isletmeye_giris"] = alanlar["devreye_alma_tarihi"]     # servisin çift yazımı
        return durum["kunye"]
    monkeypatch.setattr(sk, "yeni_surum", yeni_surum)
    pj = ph.onayla("t", durum["plant"], alanlar=["devreye_alma_tarihi"], aktor="u", degerler={"devreye_alma_tarihi": "2025-03-01"})
    assert cagri["ilk"]["dc_kwp"] == 1000.0 and cagri["yeni"]["devreye_alma_tarihi"] == "2025-03-01" and cagri["yeni"]["gecerli_bas"] == date.today()   # sürüm bugün başlar, devreye alma 2025-03-01
    assert "devreye_alma_tarihi" not in {k for k in durum["plant"]["params_json"] if k != "kunye_onay"} or durum["plant"]["params_json"].get("devreye_alma_tarihi") is None
    assert pj["kunye_onay"]["devreye_alma_tarihi"]["deger"] == "2025-03-01"
    assert ph.kunye_tamlik(durum["plant"], durum["kunye"])["alanlar"]["devreye_alma_tarihi"]["durum"] == "dogrulandi"


def test_goc_dosyasi_sozlesmesi_ve_api_modeli():
    y = Path("alembic/versions/v2694_santral_kunye_devreye_alma.py").read_text(encoding="utf-8")
    assert re.search(r'^revision = "v2694_santral_kunye_devreye_alma"', y, re.M) and re.search(r'^down_revision = "v2683_faz9_guvenlik"', y, re.M)
    assert "ADD COLUMN IF NOT EXISTS devreye_alma_tarihi DATE" in y and "DROP COLUMN IF EXISTS devreye_alma_tarihi" in y and "Geri dolum YOK" in y
    import apps.api.main as api_main
    assert "devreye_alma_tarihi" in api_main.KunyeIstek.model_fields                                                       # POST /v1/plants/{id}/kunye alanı kabul eder


# ───────────────────────────────────────────── DB (CI) ─────────────────────────────────────────────
@pytest.fixture()
def kiraci():
    from pvquant.db import bakim_baglami, sistem_baglami
    tid = str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'devreye-test', 'active')"), {"t": tid})
    yield tid
    with bakim_baglami() as s:
        s.execute(text("DELETE FROM denetim_izi WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
        s.execute(text("DELETE FROM santral_kunye WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
        s.execute(text("DELETE FROM plants WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid}); s.execute(text("DELETE FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": tid})


def test_db_surum_tarihcesi_ve_cift_yazim(kiraci):
    from pvquant.services import plant_service
    pid = plant_service.olustur(kiraci, name="DA", lat=37.7, lon=33.5, tz="Europe/Istanbul", capacity_kwp=1000.0, panel_tech="monofacial")
    sk.ilk_surum(kiraci, pid, dc_kwp=1000.0)
    g = sk.yeni_surum(kiraci, pid, gecerli_bas=date.today(), devreye_alma_tarihi="2025-03-01")
    assert g["devreye_alma_tarihi"] == "2025-03-01" and g["dc_kwp"] == 1000.0                                           # önceki alanlar taşındı
    plant = plant_service.getir(kiraci, pid); assert (plant["params_json"] or {}).get("isletmeye_giris") == "2025-03-01"  # eski alana çift yazım
    t = sk.tarihce(kiraci, pid); assert len(t) >= 2 and any(r["devreye_alma_tarihi"] is None for r in t) and any(r["devreye_alma_tarihi"] == "2025-03-01" for r in t)   # tarihçe korunur
    assert sk.devreye_alma(plant, sk.guncel(kiraci, pid))["deger"] == "2025-03-01"
    with pytest.raises(ValueError, match="gelecekte"):
        sk.yeni_surum(kiraci, pid, gecerli_bas=date.today(), devreye_alma_tarihi=(date.today() + timedelta(days=3)).isoformat())
