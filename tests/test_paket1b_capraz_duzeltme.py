"""Paket 1b (28.12.2026): #167 + #168 bağımsız çapraz denetiminin sunucu bulguları.

(b) KGÜP sürüm geçmişinde dosyayı indiren kişinin e-postası izleyiciye «ekip üyesi». (c) Portföy değişiklik geçmişinde kişi izleyiciye
«ekip üyesi», kullanıcı kimliği boş. (d) İzleyici KGÜP / EAK dosyasını indirebilir ama arşive sürüm kaydı yazılmaz. (e) Alarm «okundu»
Editör / Yönetici işidir. Editör ve yöneticide hepsi eskisi gibi. Veritabanı gerekmez (servis çağrıları taklit edilir).
"""
import inspect

import pytest
from fastapi.testclient import TestClient

from apps.api import main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import (
    alarm_service,
    kgup_arsiv_service,
    kgup_service,
    plant_service,
    portfoy_alan_service,
)

SURUMLER = [{"surum": 2, "gun": "2026-12-29", "sha256": "ab" * 32, "dosya_adi": "KGUP.csv", "olusturma": "2026-12-28T12:00:00+00:00", "indiren": "ayse@ornek.com", "bayt": 900, "kaynak": "pvquant"},
            {"surum": 1, "gun": "2026-12-29", "sha256": "cd" * 32, "dosya_adi": "KGUP.csv", "olusturma": "2026-12-28T09:00:00+00:00", "indiren": None, "bayt": 900, "kaynak": "pvquant"}]
URETIM = {"csv": "Saat;Miktar\r\n0;1,0\r\n", "bom": False, "dosya_adi": "KGUP_2026-12-29.csv", "sha256": "ef" * 32, "eak_csv": "Saat,Miktar\r\n0,9\r\n",
          "eak_dosya_adi": "EAK_2026-12-29.csv", "eak_sha256": "01" * 32, "kantil": "p50", "toplam_mwh": 1.0, "sablon": {}}


@pytest.fixture()
def ortam(monkeypatch):
    kayit = {"arsiv": [], "denetim": [], "okundu": []}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {"id": p, "name": "GES", "capacity_kwp": 1000.0, "ac_limit_kw": None, "params_json": {}})
    monkeypatch.setattr(kgup_arsiv_service, "listele", lambda t, p, g=None, n=30: [dict(s) for s in SURUMLER])
    monkeypatch.setattr(kgup_service, "uret", lambda t, plant, g, kantil: dict(URETIM))
    monkeypatch.setattr(kgup_arsiv_service, "kaydet", lambda t, p, r, indiren=None, kaynak="pvquant", dosya=None: kayit["arsiv"].append((kaynak, indiren)) or {"id": "k1", "surum": 3, "sha256": r["sha256"], "yeni": True})
    monkeypatch.setattr(api_main._denetim, "kaydet", lambda *a, **k: kayit["denetim"].append((a[1], k.get("ayrinti"))))
    monkeypatch.setattr(alarm_service, "okundu", lambda t, p, a, u: kayit["okundu"].append((a, u)) or True)

    def _rol(rol, **ek):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": rol, "exp": 0, **ek}
        return TestClient(api_main.app)
    yield _rol, kayit
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


def test_kgup_surum_gecmisinde_indiren_izleyiciye_ekip_uyesi(ortam):
    rol, _ = ortam
    v = rol("viewer").get("/v1/plants/p1/kgup/surumler")
    assert v.status_code == 200 and "ornek.com" not in v.text
    s = v.json()["surumler"]
    assert s[0]["indiren"] == "ekip üyesi" and s[1]["indiren"] is None   # kişi yoksa (dış API) uydurulmaz
    assert s[0]["surum"] == 2 and s[0]["sha256"] == "ab" * 32 and s[0]["olusturma"] == "2026-12-28T12:00:00+00:00"   # öteki alanlar aynı
    for r in ("editor", "admin"):
        assert rol(r).get("/v1/plants/p1/kgup/surumler").json()["surumler"][0]["indiren"] == "ayse@ornek.com"
    girdi = [dict(x) for x in SURUMLER]
    kgup_arsiv_service.indireni_gizle(girdi)
    assert girdi[0]["indiren"] == "ayse@ornek.com"   # girdi değişmez


def test_portfoy_gecmisinde_kisi_izleyiciye_ekip_uyesi():
    gecmis = [{"id": 2, "zaman": "2026-12-28T10:00:00", "eylem": "uyelik_ekle", "nesne_tur": "uyelik", "nesne_id": "x", "aktor_id": "u9", "aktor_eposta": "ayse@ornek.com", "ayrinti": {"a": 1}},
              {"id": 1, "zaman": "2026-12-27T10:00:00", "eylem": "gece_isi", "nesne_tur": "portfoy", "nesne_id": "p", "aktor_id": None, "aktor_eposta": None, "ayrinti": None},
              {"id": 0, "zaman": "2026-12-26T10:00:00", "eylem": "uyelik_karar", "nesne_tur": "uyelik", "nesne_id": "x", "aktor_id": "u7", "aktor_eposta": None, "ayrinti": None}]
    c = portfoy_alan_service.gecmis_kisileri_gizle(gecmis)
    assert c[0]["aktor_eposta"] == "ekip üyesi" and c[0]["aktor_id"] is None and c[0]["eylem"] == "uyelik_ekle" and c[0]["ayrinti"] == {"a": 1}
    assert c[1]["aktor_eposta"] is None and c[1]["aktor_id"] is None                       # sistem kaydı: kişi uydurulmaz
    assert c[2]["aktor_eposta"] == "ekip üyesi" and c[2]["aktor_id"] is None               # e-posta boş, kimlik varsa da kişi gizli
    assert gecmis[0]["aktor_eposta"] == "ayse@ornek.com" and gecmis[0]["aktor_id"] == "u9"   # girdi değişmez
    # sözleşmeyi görmeyen rol (izleyici) kişiyi de görmez; editör ve yönetici (SOZLESME_ROLLERI) eskisi gibi
    kaynak = inspect.getsource(portfoy_alan_service)
    assert '"gecmis": _gecmis(tenant_id, ids) if gorur else gecmis_kisileri_gizle(_gecmis(tenant_id, ids))' in kaynak
    assert portfoy_alan_service.SOZLESME_ROLLERI == ("editor", "admin")


def test_izleyici_kgup_ve_eak_dosyasini_indirir_ama_arsive_surum_yazilmaz(ortam):
    rol, kayit = ortam
    v = rol("viewer").get("/v1/plants/p1/kgup?fmt=csv&gun=2026-12-29")
    assert v.status_code == 200 and v.content == URETIM["csv"].encode("utf-8") and "KGUP_2026-12-29.csv" in v.headers["Content-Disposition"]
    assert "X-PVQ-Surum" not in v.headers and kayit["arsiv"] == []
    e = rol("viewer").get("/v1/plants/p1/kgup?fmt=eak&gun=2026-12-29")
    assert e.status_code == 200 and e.content == URETIM["eak_csv"].encode("utf-8") and "X-PVQ-Surum" not in e.headers and kayit["arsiv"] == []
    # denetim izi yine yazılır: kim, neyi indirdi; sürüm açılmadığı açıkça yazılı
    assert [d[0] for d in kayit["denetim"]] == ["kgup_indir", "eak_indir"]
    assert all(d[1]["surum"] is None and d[1]["yeni_surum"] is False and d[1]["arsivlenmedi"] == "izleyici" for d in kayit["denetim"])
    # editör ve yönetici: eskisi gibi arşive yazılır, sürüm başlığı döner
    for r in ("editor", "admin"):
        kayit["arsiv"].clear()
        y = rol(r).get("/v1/plants/p1/kgup?fmt=csv&gun=2026-12-29")
        assert y.status_code == 200 and y.headers["X-PVQ-Surum"] == "3" and kayit["arsiv"] == [("pvquant", "u1")]
        y2 = rol(r).get("/v1/plants/p1/kgup?fmt=eak&gun=2026-12-29")
        assert y2.status_code == 200 and y2.headers["X-PVQ-Surum"] == "3" and kayit["arsiv"][-1] == ("eak", "u1")
    # platformun görüntüleme oturumu: CSV eskisi gibi 403 (Faz 9 F9-E05)
    assert rol("viewer", temsil="p1").get("/v1/plants/p1/kgup?fmt=csv&gun=2026-12-29").status_code == 403
    # dış API yolu değişmedi: anahtarla indirme arşive yazar (varsayılan arsivle=True)
    assert inspect.signature(api_main._kgup_yaniti).parameters["arsivle"].default is True
    kaynak = inspect.getsource(api_main)
    assert 'r = _kgup_yaniti(anahtar["tenant_id"], plant_id, gun, kantil, fmt)' in kaynak


def test_alarm_okundu_editor_ve_yoneticiye_acik_izleyiciye_kapali(ortam):
    rol, kayit = ortam
    v = rol("viewer").post("/v1/plants/p1/alarmlar/a1/okundu")
    assert v.status_code == 403 and v.json()["detail"] == "bu işlem için Editör ya da Yönetici rolü gerekir" and kayit["okundu"] == []
    assert rol("viewer", temsil="p1").post("/v1/plants/p1/alarmlar/a1/okundu").status_code == 403
    for r in ("editor", "admin"):
        assert rol(r).post("/v1/plants/p1/alarmlar/a1/okundu").json() == {"okundu": True}
    assert kayit["okundu"] == [("a1", "u1"), ("a1", "u1")]
