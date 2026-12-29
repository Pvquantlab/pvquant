"""Rapor Faz 0 (29.12.2026): iki bozuk PDF'in kapatılması (karar R1), izleyiciye tek TL kapısı (karar R4), panel ↔ e-posta eşitliği,
dönem raporu ve Excel doğruluk yamaları, PDF kitaplığı sürüm sabitlemesi. Veritabanı gerekmez (servis çağrıları taklit edilir).
Dayanak: ~/Desktop/PVQuant_Yeni_Rapor_Mimarisi_Arastirmasi.md §0 ve §5 «Faz 0»."""
import pytest
from fastapi.testclient import TestClient

from apps.api import main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import plant_service, report_service

PLANT = "11111111-1111-1111-1111-111111111111"
SATIR = {"id": PLANT, "name": "Örnek GES", "capacity_kwp": 1000.0, "ac_limit_kw": 800.0, "tz": "Europe/Istanbul", "lat": 37.77, "lon": 33.57, "params_json": {}}


@pytest.fixture()
def istemci(monkeypatch):
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(SATIR))

    def _rol(rol, **ek):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": rol, "exp": 0, **ek}
        return TestClient(api_main.app)
    yield _rol
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


# ---------------------------------------------------------------- (a) R1: iki PDF ucu kapalı
def test_r1_iki_pdf_ucu_kapali_excel_ve_json_acik(istemci, monkeypatch):
    cagri = []
    monkeypatch.setattr(report_service, "uret", lambda t, row, fmt, **k: cagri.append(fmt) or (b"icerik", f"PVQuant_x.{fmt}", None))
    for rol in ("viewer", "editor", "admin"):
        c = istemci(rol)
        for fmt in ("pdf", "pdf16"):
            r = c.get(f"/v1/plants/{PLANT}/report?fmt={fmt}")
            assert r.status_code == 410, (rol, fmt, r.status_code)
            assert r.json()["detail"] == api_main.RAPOR_PDF_KAPALI == "Bu PDF raporu kullanımdan kaldırıldı. Dönem raporunu ya da Excel dosyasını kullanın."
    assert cagri == [], "kapalı biçim için rapor üretimi HİÇ çağrılmaz (bozuk içerik hiçbir yoldan çıkmaz)"
    c = istemci("editor")
    for fmt in ("xlsx", "json"):
        r = c.get(f"/v1/plants/{PLANT}/report?fmt={fmt}")
        assert r.status_code == 200 and r.content == b"icerik", (fmt, r.status_code)
    assert cagri == ["xlsx", "json"]
    assert c.get(f"/v1/plants/{PLANT}/report?fmt=docx").status_code == 422          # bilinmeyen biçim eskisi gibi 422
    assert api_main._RAPOR_KAPALI == {"pdf", "pdf16"}
