"""§54 (17.12.2026) — tarihli santral bilgisi bütünlüğü: alan bazında belge durumu (yalnız devreye alma ekleyen «beyan» sürüm önceki belgeli AC /
ölçüm sınırını düşürmez), eski devreye alma tarihinin açık onayla tarihli kayda taşınması (otomatik yok, tarihçe korunur), DB testi (CI)."""
from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import text

from pvquant.services import pilot_hazirlik_service as ph, santral_kunye_service as sk

V1 = {"id": 1, "gecerli_bas": "2000-01-01", "dc_kwp": 1000.0, "ac_kw": 800.0, "olcum_siniri": "settlement", "devreye_alma_tarihi": None, "dogrulama": "belgeli", "belge_adi": "bağlantı anlaşması.pdf"}
V2 = {"id": 2, "gecerli_bas": "2025-12-17", "dc_kwp": 1000.0, "ac_kw": 800.0, "olcum_siniri": "settlement", "devreye_alma_tarihi": "2025-03-01", "dogrulama": "beyan", "belge_adi": None}


def _plant(**k):
    p = {"id": "p1", "name": "T", "capacity_kwp": 1000.0, "lat": 37.7, "lon": 33.5, "tz": "Europe/Istanbul", "tilt": None, "azimuth": None, "panel_tech": "bifacial", "ac_limit_kw": 790.0, "params_json": {}}
    p.update(k); return p


def test_alan_belgeleri_degeri_degistiren_surumun_dogrulamasi():
    b = sk.alan_belgeleri([V2, V1])                                                           # tarihce() sırası yeniden eskiye
    assert b["ac_kw"]["dogrulama"] == "belgeli" and b["ac_kw"]["kunye_id"] == 1 and b["olcum_siniri"]["dogrulama"] == "belgeli"
    assert b["devreye_alma_tarihi"]["dogrulama"] == "beyan" and b["devreye_alma_tarihi"]["kunye_id"] == 2
    assert sk.alan_belgeli("ac_kw", V2, [V2, V1]) is True and sk.alan_belgeli("devreye_alma_tarihi", V2, [V2, V1]) is False
    assert sk.alan_belgeli("ac_kw", V2, None) is False                                        # tarihçe yoksa satır düzeyi (yeni sürüm beyan) — eski davranış
    V3 = {**V2, "id": 3, "gecerli_bas": "2025-12-18", "ac_kw": 850.0}                        # AC değeri beyan sürümde değişti → belge düşer
    assert sk.alan_belgeli("ac_kw", V3, [V3, V2, V1]) is False and sk.alan_belgeli("olcum_siniri", V3, [V3, V2, V1]) is True
    assert sk.alan_belgeleri(None) == {} and sk.alan_belgeleri([]) == {}
    # CI bulgusu: ilk sürüm (kayit/beyan) aynı AC değerini taşırken SONRAKİ belgeli sürüm aynı değeri yeniden beyan eder → belgeli (değer değişmedi)
    V0 = {"id": 0, "gecerli_bas": "2000-01-01", "dc_kwp": 1000.0, "ac_kw": 800.0, "olcum_siniri": None, "devreye_alma_tarihi": None, "dogrulama": "beyan", "belge_adi": None}
    V1b = {**V1, "gecerli_bas": "2025-01-01"}
    b2 = sk.alan_belgeleri([V2, V1b, V0]); assert b2["ac_kw"]["dogrulama"] == "belgeli" and b2["ac_kw"]["kunye_id"] == 1 and b2["dc_kwp"]["dogrulama"] == "belgeli"
    assert sk.alan_belgeli("ac_kw", V2, [V2, V1b, V0]) is True


def test_madde3_tarih_only_surum_belgeli_ac_ve_olcum_sinirini_korur():
    t = ph.kunye_tamlik(_plant(), V2, [V2, V1])["alanlar"]
    assert t["ac_siniri_kw"]["durum"] == "dogrulandi" and t["ac_siniri_kw"]["deger"] == 800.0 and "belgeli" in t["ac_siniri_kw"]["kaynak"]
    assert t["olcum_siniri"]["durum"] == "dogrulandi"
    assert t["devreye_alma_tarihi"]["durum"] == "beyan" and t["devreye_alma_tarihi"]["deger"] == "2025-03-01"      # tarih kendisi belgeli değil
    eski = ph.kunye_tamlik(_plant(), V2)["alanlar"]                                           # regresyon: tarihçesiz (satır düzeyi) AC beyan'a düşerdi
    assert eski["ac_siniri_kw"]["durum"] == "beyan"
    d = sk.devreye_alma(_plant(), V2, [V2, V1]); assert d["belgeli"] is False
    d2 = sk.devreye_alma(_plant(), {**V2, "dogrulama": "belgeli"}, [{**V2, "dogrulama": "belgeli"}, V1]); assert d2["belgeli"] is True


def test_eski_tarih_acik_onayla_tasinir_otomatik_degil(monkeypatch):
    from pvquant.services import plant_service
    durum = {"plant": _plant(params_json={"isletmeye_giris": "2025-03-01"}), "kunye": None, "tarihce": []}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(durum["plant"]))
    monkeypatch.setattr(plant_service, "params_birlestir", lambda t, p, **k: (durum["plant"]["params_json"].update(k), durum["plant"]["params_json"])[1])
    monkeypatch.setattr(sk, "guncel", lambda t, p: durum["kunye"]); monkeypatch.setattr(sk, "tarihce", lambda t, p: list(durum["tarihce"]))
    monkeypatch.setattr(sk, "ilk_surum", lambda t, p, **k: durum["tarihce"].append({"id": 1, "gecerli_bas": "2000-01-01", "dogrulama": "beyan", "dc_kwp": k.get("dc_kwp")}) or 1)
    yazilan = {}
    def yeni_surum(t, p, *, gecerli_bas, aktor_id=None, kaynak="beyan", dogrulama="beyan", belge_adi=None, notlar=None, **alanlar):
        yazilan.update(notlar=notlar, **alanlar)
        durum["kunye"] = {"id": 2, "gecerli_bas": str(gecerli_bas), "devreye_alma_tarihi": alanlar["devreye_alma_tarihi"], "dogrulama": dogrulama}
        durum["tarihce"].insert(0, durum["kunye"]); return durum["kunye"]
    monkeypatch.setattr(sk, "yeni_surum", yeni_surum)
    # okuma: eski alan kaynaklı, onaysız → beyan; otomatik taşıma YOK
    once = ph.kunye_tamlik(durum["plant"], None, [])["alanlar"]["devreye_alma_tarihi"]
    assert once["durum"] == "beyan" and once["teknik_kaynak"] == "params_json.isletmeye_giris" and durum["kunye"] is None
    # açık onay (değer eski alandan) → yeni_surum + taşıma notu; tarihçe 2 sürüm
    ph.onayla("t", durum["plant"], alanlar=["devreye_alma_tarihi"], aktor="u", degerler={"devreye_alma_tarihi": "2025-03-01"})
    assert yazilan["devreye_alma_tarihi"] == "2025-03-01" and "eski alandan" in yazilan["notlar"] and len(durum["tarihce"]) == 2
    sonra = ph.kunye_tamlik(durum["plant"], durum["kunye"], durum["tarihce"])["alanlar"]["devreye_alma_tarihi"]
    assert sonra["durum"] == "dogrulandi" and sonra["teknik_kaynak"] == "santral_kunye.devreye_alma_tarihi"


def test_goc_geri_alma_belgesi_duzeltildi():
    y = open("alembic/versions/v2694_santral_kunye_devreye_alma.py", encoding="utf-8").read()
    assert "SÜTUN KALIR" in y and "YIKICIDIR" in y and "TARİHÇESİ kaybolur" in y and "dökümü alınıp" in y


# ───────────────────────────────────────────── DB (CI) ─────────────────────────────────────────────
@pytest.fixture()
def kiraci():
    from pvquant.db import bakim_baglami, sistem_baglami
    tid = str(uuid.uuid4())
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'sbk-test', 'active')"), {"t": tid})
    yield tid
    with bakim_baglami() as s:
        s.execute(text("DELETE FROM denetim_izi WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
        s.execute(text("DELETE FROM santral_kunye WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
        s.execute(text("DELETE FROM plants WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid}); s.execute(text("DELETE FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": tid})


def test_db_belgeli_ac_tarih_only_surumle_korunur_ve_tarihce(kiraci):
    from pvquant.services import plant_service
    pid = plant_service.olustur(kiraci, name="SBK", lat=37.7, lon=33.5, tz="Europe/Istanbul", capacity_kwp=1000.0, panel_tech="monofacial", ac_limit_kw=800.0)
    sk.ilk_surum(kiraci, pid, dc_kwp=1000.0, ac_kw=800.0)
    sk.yeni_surum(kiraci, pid, gecerli_bas=date(2025, 1, 1), kaynak="belge", dogrulama="belgeli", belge_adi="baglanti.pdf", ac_kw=800.0, olcum_siniri="settlement")
    sk.yeni_surum(kiraci, pid, gecerli_bas=date.today(), devreye_alma_tarihi="2025-03-01")   # tarih-only, beyan
    plant = plant_service.getir(kiraci, pid); g = sk.guncel(kiraci, pid); t = sk.tarihce(kiraci, pid)
    assert len(t) == 3 and g["dogrulama"] == "beyan" and g["devreye_alma_tarihi"] == "2025-03-01" and g["ac_kw"] == 800.0
    a = ph.kunye_tamlik(dict(plant), g, t)["alanlar"]
    assert a["ac_siniri_kw"]["durum"] == "dogrulandi" and a["olcum_siniri"]["durum"] == "dogrulandi" and a["devreye_alma_tarihi"]["durum"] == "beyan"
    assert ph.degerlendir(kiraci, dict(plant))["kunye"]["alanlar"]["ac_siniri_kw"]["durum"] == "dogrulandi"
