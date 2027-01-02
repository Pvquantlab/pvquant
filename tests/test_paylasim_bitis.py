"""K8.1 (19.12.2026, §78 P1): paylaşım bitiş tarihi SUNUCU tarafında doğrulanır — geçmiş/geçersiz tarih 422, DB'ye (hedef_bul dâhil) dokunmadan.
Sözleşme değişmedi: None/"" süresiz; bitiş günü dâhil; piyasa günü Europe/Istanbul; mevcut paylaşımlar/iptal etkilenmez."""
import datetime as dt

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
import pvquant.db as db
from apps.api import deps
from apps.api.deps import gecerli_kullanici
from pvquant.services import paylasim_service as ps
from pvquant.zaman import PIYASA_TZ

BUGUN = dt.date(2026, 12, 19)


def test_sinirlar_saf():
    # süresiz korunur
    assert ps.bitis_dogrula(None, BUGUN) is None and ps.bitis_dogrula("", BUGUN) is None and ps.bitis_dogrula("  ", BUGUN) is None
    # bugün (o gün dâhil), yarın, ileri
    assert ps.bitis_dogrula("2026-12-19", BUGUN) == "2026-12-19"
    assert ps.bitis_dogrula("2026-12-20", BUGUN) == "2026-12-20"
    assert ps.bitis_dogrula(" 2027-06-30 ", BUGUN) == "2027-06-30"
    # dün
    with pytest.raises(ValueError, match="geçmişte kalamaz"):
        ps.bitis_dogrula("2026-12-18", BUGUN)
    # ay sınırı
    assert ps.bitis_dogrula("2026-12-01", dt.date(2026, 12, 1)) == "2026-12-01"
    with pytest.raises(ValueError, match="geçmişte"):
        ps.bitis_dogrula("2026-11-30", dt.date(2026, 12, 1))
    # yıl sınırı
    assert ps.bitis_dogrula("2027-01-01", dt.date(2026, 12, 31)) == "2027-01-01"
    with pytest.raises(ValueError, match="geçmişte"):
        ps.bitis_dogrula("2026-12-31", dt.date(2027, 1, 1))
    # geçersiz biçim / takvimde olmayan gün
    for b in ["2026-13-45", "2026-02-30", "31.12.2026", "2026/12/31", "20261231", "yarın", "2026-12-3", "2026-12-19T00:00"]:
        with pytest.raises(ValueError, match="geçersiz"):
            ps.bitis_dogrula(b, BUGUN)


def test_gece_yarisi_piyasa_gunu(monkeypatch):
    """Sınır piyasa gününe göre: UTC 21:30 = İstanbul ertesi gün 00:30 → dünkü tarih artık geçmiştir."""
    assert pd.Timestamp("2026-12-19T21:30:00Z").tz_convert(PIYASA_TZ).date() == dt.date(2026, 12, 20)
    monkeypatch.setattr(ps, "_bugun_piyasa", lambda: pd.Timestamp("2026-12-19T21:30:00Z").tz_convert(PIYASA_TZ).date())
    with pytest.raises(ValueError, match="2026-12-20"):
        ps.bitis_dogrula("2026-12-19")
    assert ps.bitis_dogrula("2026-12-20") == "2026-12-20"
    monkeypatch.setattr(ps, "_bugun_piyasa", lambda: pd.Timestamp("2026-12-19T20:59:00Z").tz_convert(PIYASA_TZ).date())   # İstanbul 23:59
    assert ps.bitis_dogrula("2026-12-19") == "2026-12-19"


def test_sira_gecersiz_tarih_db_ye_dokunmaz(monkeypatch):
    cagri = []
    monkeypatch.setattr(ps, "hedef_bul", lambda e: (cagri.append("hedef_bul"), {"tenant_id": "t-hedef", "kurulus": "Karşı"})[1])
    monkeypatch.setattr(db, "tenant_baglami", lambda t: (cagri.append("db"), (_ for _ in ()).throw(RuntimeError("DB-YAZMA")))[1])
    monkeypatch.setattr(ps, "_bugun_piyasa", lambda: BUGUN)
    with pytest.raises(ValueError, match="geçmişte"):
        ps.paylas("t", "u", {"id": "p"}, "a@karsi.test", ["tahmin:oku"], "2026-12-18", None)
    with pytest.raises(ValueError, match="geçersiz"):
        ps.paylas("t", "u", {"id": "p"}, "a@karsi.test", ["tahmin:oku"], "31.12.2026", None)
    assert cagri == []   # ne kimlik eşleme ne DB
    # geçerli tarih ve süresiz: önceki akış birebir (hedef_bul → DB yazma noktası)
    for b in ["2026-12-19", "2026-12-20", None, ""]:
        cagri.clear()
        with pytest.raises(RuntimeError, match="DB-YAZMA"):
            ps.paylas("t", "u", {"id": "p"}, "a@karsi.test", ["tahmin:oku"], b, None)
        assert cagri == ["hedef_bul", "db"]


def test_api_422_turkce_ve_kayit_yok(monkeypatch):
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "admin", "exp": 0}
    try:
        monkeypatch.setattr(deps, "abonelik_kapisi_uygula", lambda *a, **k: None)   # modül kapısı DB'siz
        monkeypatch.setattr(api_main.plant_service, "getir", lambda t, p: {"id": p})
        monkeypatch.setattr(ps, "hedef_bul", lambda e: pytest.fail("hedef_bul çağrılmamalı"))
        monkeypatch.setattr(db, "tenant_baglami", lambda t: pytest.fail("DB'ye yazılmamalı"))
        monkeypatch.setattr(ps, "_bugun_piyasa", lambda: BUGUN)
        c = TestClient(api_main.app)
        govde = {"plant_id": "p", "hedef_eposta": "a@karsi.test", "izinler": ["tahmin:oku"]}
        r = c.post("/v1/paylasimlar", json={**govde, "bitis": "2026-12-18"})
        assert r.status_code == 422 and "geçmişte kalamaz" in r.json()["detail"] and "2026-12-19" in r.json()["detail"]
        r = c.post("/v1/paylasimlar", json={**govde, "bitis": "31.12.2026"})
        assert r.status_code == 422 and "YYYY-AA-GG" in r.json()["detail"]
        r = c.post("/v1/paylasimlar", json={**govde, "bitis": "2026-02-30"})
        assert r.status_code == 422 and "takvimde olmayan" in r.json()["detail"]
    finally:
        api_main.app.dependency_overrides.clear()
