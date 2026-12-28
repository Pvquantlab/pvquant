"""YH-033 (28.12.2026): rol kapıları — sunucu tarafı.

Sahip kararı: ekip listesi izleyiciye kapalı (KVKK; salt okunur dahi açılmaz). `/v1/kullanicilar` izleyiciye 403 döner; alarm kayıtlarında
okuyan / atanan kişinin e-postası izleyiciye «ekip üyesi» olarak gider. Yetki kuralları gevşemez. Portföy uçlarındaki ham rol kodlu üç
403 iletisi rolün ekrandaki adıyla yazılır. Veritabanı gerekmez (servis çağrıları taklit edilir).
"""
import inspect
import re

import pytest
from fastapi.testclient import TestClient

from apps.api import main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import alarm_service

EKIP = [{"id": "u1", "email": "ayse@ornek.com", "rol": "admin"}, {"id": "u2", "email": "mehmet@ornek.com", "rol": "viewer"}]
ALARMLAR = [
    {"id": "a1", "kural": "veri_gelmedi", "siddet": "warning", "mesaj": "m", "zaman": "2026-12-28T04:00:00+00:00", "okundu": True, "okuyan": "ayse@ornek.com",
     "okunma": "2026-12-28T05:00:00+00:00", "atanan_id": "u2", "atanan": "mehmet@ornek.com"},
    {"id": "a2", "kural": "veri_gelmedi", "siddet": "warning", "mesaj": "m", "zaman": "2026-12-27T04:00:00+00:00", "okundu": False, "okuyan": None,
     "okunma": None, "atanan_id": None, "atanan": None}]


@pytest.fixture()
def istemci(monkeypatch):
    monkeypatch.setattr(alarm_service, "kullanicilar", lambda t: EKIP)
    monkeypatch.setattr(alarm_service, "listele", lambda t, p, n=20: [dict(a) for a in ALARMLAR])

    def _rol(rol, **ek):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": rol, "exp": 0, **ek}
        return TestClient(api_main.app)
    yield _rol
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


def test_ekip_listesi_izleyiciye_kapali_editor_ve_yoneticiye_acik(istemci):
    r = istemci("viewer").get("/v1/kullanicilar")
    assert r.status_code == 403 and r.json()["detail"] == "ekip listesi için Editör ya da Yönetici rolü gerekir"
    assert "ornek.com" not in r.text
    for rol in ("editor", "admin"):
        y = istemci(rol).get("/v1/kullanicilar")
        assert y.status_code == 200 and [u["email"] for u in y.json()] == ["ayse@ornek.com", "mehmet@ornek.com"]
    # platformun görüntüleme oturumu izleyici rolündedir: ekip listesini o da göremez; rolü olmayan jeton da
    assert istemci("viewer", temsil=True).get("/v1/kullanicilar").status_code == 403
    assert istemci(None).get("/v1/kullanicilar").status_code == 403


def test_alarm_kayitlarinda_kisi_izleyiciye_ekip_uyesi_olarak_gider(istemci):
    v = istemci("viewer").get("/v1/plants/p1/alarmlar")
    assert v.status_code == 200 and "ornek.com" not in v.text
    a1, a2 = v.json()
    assert a1["okundu"] is True and a1["okuyan"] == "ekip üyesi" and a1["atanan"] == "ekip üyesi" and a1["atanan_id"] is None
    assert a1["okunma"] == "2026-12-28T05:00:00+00:00" and a1["mesaj"] == "m"   # olgular ve içerik aynı
    assert a2["okuyan"] is None and a2["atanan"] is None and a2["atanan_id"] is None   # kişi yoksa uydurulmaz
    for rol in ("editor", "admin"):
        e1 = istemci(rol).get("/v1/plants/p1/alarmlar").json()[0]
        assert e1["okuyan"] == "ayse@ornek.com" and e1["atanan"] == "mehmet@ornek.com" and e1["atanan_id"] == "u2"


def test_kisileri_gizle_girdiyi_degistirmez_ve_kimligi_tek_basina_da_gizler():
    girdi = [dict(a) for a in ALARMLAR] + [{"id": "a3", "okundu": False, "okuyan": None, "atanan_id": "u9", "atanan": None}]
    cikti = alarm_service.kisileri_gizle(girdi)
    assert girdi[0]["okuyan"] == "ayse@ornek.com" and girdi[0]["atanan_id"] == "u2"
    assert cikti[2]["atanan"] == "ekip üyesi" and cikti[2]["atanan_id"] is None   # e-posta boş olsa da atanmış olduğu bilgisi kalır, kimlik gitmez
    assert alarm_service.EKIP_UYESI == "ekip üyesi" and alarm_service.EKIP_ROLLERI == ("editor", "admin")
    assert alarm_service.ekibi_gorur("admin") and alarm_service.ekibi_gorur("editor")
    assert not alarm_service.ekibi_gorur("viewer") and not alarm_service.ekibi_gorur(None) and not alarm_service.ekibi_gorur("")


def test_ham_rol_kodlu_403_iletisi_kalmadi_ve_yetki_kurallari_gevsemedi():
    kaynak = inspect.getsource(api_main)
    iletiler = re.findall(r'HTTPException\(403, "([^"]*)"', kaynak)
    for m in iletiler:
        assert not re.search(r"\b(admin|editor|viewer)\b", m), m
    assert kaynak.count('HTTPException(403, "onay ve ret için Yönetici rolü gerekir")') == 2
    assert 'HTTPException(403, "anında yeniden hesap için Editör ya da Yönetici rolü gerekir")' in kaynak
    # kararın koşulu aynı: onay ve ret yalnız yönetici; anında yeniden hesap editör ya da yönetici
    assert kaynak.count('if p.karar in ("onaylandi", "reddedildi") and claims.get("role") != "admin":') == 2
    assert 'if claims.get("role") not in ("editor", "admin"):' in kaynak
    # dış API'nin alarm ucu aynı (anahtarla çalışan entegrasyon; bu PR dokunmaz)
    assert "rows = alarm_service.listele(anahtar[\"tenant_id\"], plant_id, max(1, min(int(n), 200)))" in kaynak


def test_rapor_gonderimi_alici_adresleri_izleyiciye_gizli_sayi_acik(istemci, monkeypatch):
    from pvquant.services import aylik_rapor_service
    satir = {"id": "p1", "name": "GES", "capacity_kwp": 1000.0, "params_json": {}}
    monkeypatch.setattr(api_main.plant_service, "getir", lambda t, p: dict(satir))
    monkeypatch.setattr(aylik_rapor_service, "gonderim_ayari", lambda pj: {"aktif": True, "gun": 3, "alicilar": ["mali@ornek.com", "muhasebe@ornek.com"],
                                                                         "son_gonderim": "2026-12-03T05:10:00+00:00", "son_durum": "gonderildi", "son_donem": "2026-11"})
    monkeypatch.setattr(alarm_service, "alicilar", lambda row: ["ops@ornek.com"])
    v = istemci("viewer").get("/v1/plants/p1/rapor-gonderim")
    assert v.status_code == 200 and "ornek.com" not in v.text
    g = v.json()
    assert g["alicilar"] == [] and g["varsayilan_alicilar"] == [] and g["alicilar_gizli"] is True
    assert g["alici_sayisi"] == 2 and g["varsayilan_alici_sayisi"] == 1
    assert g["aktif"] is True and g["gun"] == 3 and g["son_durum"] == "gonderildi" and g["son_donem"] == "2026-11" and "posta_yapilandirildi" in g   # öteki alanlar aynı
    for rol in ("editor", "admin"):
        e = istemci(rol).get("/v1/plants/p1/rapor-gonderim").json()
        assert e["alicilar"] == ["mali@ornek.com", "muhasebe@ornek.com"] and e["varsayilan_alicilar"] == ["ops@ornek.com"]
        assert "alicilar_gizli" not in e and "alici_sayisi" not in e   # editör ve yöneticide yanıt eskisiyle aynı


def test_alicilari_gizle_alan_adlarini_ve_turlerini_korur():
    girdi = {"aktif": False, "gun": 5, "alicilar": ["a@ornek.com"], "varsayilan_alicilar": [], "posta_yapilandirildi": False}
    c = alarm_service.alicilari_gizle(girdi)
    assert girdi["alicilar"] == ["a@ornek.com"]                      # girdi değişmez
    assert set(girdi) <= set(c) and isinstance(c["alicilar"], list) and isinstance(c["varsayilan_alicilar"], list)
    assert c["alici_sayisi"] == 1 and c["varsayilan_alici_sayisi"] == 0 and c["alicilar_gizli"] is True
    yok = alarm_service.alicilari_gizle({"aktif": False})
    assert yok == {"aktif": False, "alicilar_gizli": True}   # yanıtta olmayan alan eklenmez


def test_alarm_kurallari_alici_adresleri_izleyiciye_gizli(istemci, monkeypatch):
    satir = {"id": "p1", "name": "GES", "capacity_kwp": 1000.0, "params_json": {"alarm_alicilar": ["sahip@ornek.com", "saha@ornek.com"]}}
    monkeypatch.setattr(api_main.plant_service, "getir", lambda t, p: dict(satir))
    v = istemci("viewer").get("/v1/plants/p1/alarm-kurallari")
    assert v.status_code == 200 and "ornek.com" not in v.text
    d = v.json()
    assert d["alicilar"] == [] and d["alici_sayisi"] == 2 and d["alicilar_gizli"] is True and "varsayilan_alicilar" not in d
    tam = istemci("admin").get("/v1/plants/p1/alarm-kurallari").json()
    assert tam["alicilar"] == ["sahip@ornek.com", "saha@ornek.com"] and "alicilar_gizli" not in tam
    for alan in ("secili", "secilebilir", "esik", "etiket", "varsayilan", "ortam_alicisi"):   # kurallar ve eşikler izleyicide de aynı
        assert d[alan] == tam[alan], alan

