"""Faz 3 tur 2 P6 — alan uçları API (AT-18, AT-26, AT-33, AT-34, AT-35, AT-40, AT-43, AT-44): şema üst alanları, rol süzgeci (viewer sözleşme ayrıntısı yok),
404/422 (UUID değil, bilinmeyen gorunum/hedef/anahtar), analitik dalı (bakislar null), program kapısı kapalı → senaryolar null + neden, santral-programı yazmaz,
önbellek isabeti sınıfa göre (viewer ↔ admin ayrı), taze=1 viewer 403, gölge rapor yalnız yönetici."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import portfoy_varlik_service as pv
from pvquant.services import yanit_onbellegi as yo

from tests.test_portfoy_dsg_db_v2591 import BUGUN, dsg  # noqa: F401


class _Rol:
    """dependency_overrides süreç genelidir: her istekte rolü yeniden kurar (aksi hâlde son kurulan rol bütün istemcilere yansır)."""
    def __init__(self, tid, rol):
        self.tid, self.rol, self.c = tid, rol, TestClient(api_main.app)

    def get(self, url):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": str(uuid.uuid4()), "tenant_id": self.tid, "role": self.rol, "exp": 0}
        return self.c.get(url)


def _rol(tid, rol):
    return _Rol(tid, rol)


def test_db_alan_uclari(dsg, monkeypatch):   # noqa: F811
    tid, tid2, pid, tp, pl = dsg
    try:
        v = _rol(tid, "viewer"); a = _rol(tid, "admin")
        # genel: şema üst alanları, viewer okur
        r = v.get(f"/v1/portfoyler/{pid}/genel?donem=2026-09-10&bugun=2026-09-11"); assert r.status_code == 200, r.text[:300]
        g = r.json()
        assert {"kpi", "finans", "uretim", "gunluk", "santraller", "eylemler", "meta", "kural_durumu"} <= set(g) and g["kpi"]["santral"] == 3 and len(g["eylemler"]) <= 3
        assert g["finans"]["gorunum"] == "nakit" and {"kurulu_mw", "yarin", "sapma", "dengesizlik"} <= set(g["kpi"]) and all({"plant_id", "ad", "uyelik_durumu"} <= set(s) for s in g["santraller"])
        assert v.get(f"/v1/portfoyler/{pid}/genel?gorunum=x").status_code == 422 and v.get(f"/v1/portfoyler/{pid}/genel?gorunum=performans&donem=2026-09-10&bugun=2026-09-11").json()["finans"]["gorunum"] == "performans"
        assert v.get("/v1/portfoyler/abc/genel").status_code == 422 and v.get(f"/v1/portfoyler/{uuid.uuid4()}/genel").status_code == 404
        # netleşme: DSG bakışları; viewer sözleşme ayrıntısı görmez, admin görür; analitik → bakislar null
        rn = v.get(f"/v1/portfoyler/{pid}/netlesme?donem=2026-09-10&bugun=2026-09-11"); assert rn.status_code == 200, rn.text[:300]
        n = rn.json()
        # R4 (kalan izleyici TL yüzeyleri): izleyicide bakışların TUTARI boş, saat kümesi ve kural durumu aynen
        assert n["tur"] == "dsg" and n["tl_gizli"] is True and n["bakislar"]["portfoy_dengesizlik_tl"] is None and n["saat_kumesi"]["h_saat"] == 24 and n["kural_durumu"] == "gecerli"
        assert "parametreler" not in rn.text and "belge_sha256" not in rn.text and "belge_adi" not in (n.get("sozlesme") or {}) and n["dagilim"]["uyeler"]
        na = a.get(f"/v1/portfoyler/{pid}/netlesme?donem=2026-09-10&bugun=2026-09-11").json()
        assert na["sozlesme"]["dagitim_yontemi"] == "sabit_pay" and na["sozlesme"]["belge_adi"] and "tl_gizli" not in na
        assert na["bakislar"]["portfoy_dengesizlik_tl"] is not None and set(na["bakislar"]) == set(n["bakislar"])   # yönetici tutarı görür; alan kümesi aynı
        assert v.get(f"/v1/portfoyler/{pid}/netlesme?anahtar=yok").status_code == 422
        oid = pv.portfoy_ekle(tid, "Analitik-API", "ozel", "2026-01-01")
        ra = v.get(f"/v1/portfoyler/{oid}/netlesme?donem=2026-09-10&bugun=2026-09-11").json()
        assert ra["durum"] == "ok" and ra["bakislar"] is None and "Analitik" in ra["aciklama"]
        # üyelik: parçalar + hazırlık + geçmiş; viewer sözleşme yok
        ru = v.get(f"/v1/portfoyler/{pid}/uyelik?bugun=2026-09-11"); assert ru.status_code == 200
        u = ru.json()
        assert len(u["uyelikler"]) == 3 and u["hazirlik"] and u["gecmis"] and u["sozlesme_gorunur"] is False and "parametreler_json" not in ru.text and "belge_sha256" not in ru.text
        ua = a.get(f"/v1/portfoyler/{pid}/uyelik?bugun=2026-09-11").json()
        assert ua["sozlesme_gorunur"] is True and ua["sozlesme"]["parametreler_json"]["paylar"]
        # program: kapı kapalı (program kuralı sınavı yok) → senaryolar null + neden; santral-programı «yok»; hedef 422
        rp = v.get(f"/v1/portfoyler/{pid}/program?hedef=yarin&simdi=2026-09-11T10:00:00%2B03:00"); assert rp.status_code == 200, rp.text[:300]
        p = rp.json()
        assert p["durum"] in ("ok", "tahmin_yok") and p["kural"] == "program" and "kesim" in p   # fixture'da yarın için program kuralı koşusu yok → tahmin_yok (0 uydurulmaz)
        if p["durum"] == "ok":
            assert p["senaryolar"] is None and p["guven"]["acik"] is False and "kapsama sınavı yok" in p["guven"]["neden"] and {"beklenti", "saatlik", "rho"} <= set(p)
        assert v.get(f"/v1/portfoyler/{pid}/program?hedef=x").status_code == 422
        sp = v.get(f"/v1/portfoyler/{pid}/senaryo/taslak/santral-programi?hedef=yarin&simdi=2026-09-11T10:00:00%2B03:00").json()
        assert sp["durum"] == "yok" and sp["neden"]
        # taze=1 viewer 403, admin geçer (oran sınırı içinde)
        assert v.get(f"/v1/portfoyler/{pid}/kapsama?taze=1&bugun=2026-09-11").status_code == 403
        assert a.get(f"/v1/portfoyler/{pid}/kapsama?taze=1&bugun=2026-09-11&gun=30").status_code == 200
        assert a.get(f"/v1/portfoyler/{pid}/kapsama?kural=son").status_code == 422
        # gölge rapor: yalnız yönetici
        assert v.get("/v1/finansal-etki/sorumlu-karsilastirma?donem=2026-09-10").status_code == 403
        rg = a.get("/v1/finansal-etki/sorumlu-karsilastirma?donem=2026-09-10&azami_hesap=1"); assert rg.status_code == 200 and rg.json()["yazma"].startswith("hayır")
        # önbellek: viewer ile admin yanıtı ayrı sınıfta (aynı anahtar, farklı görünürlük)
        monkeypatch.setattr(yo, "etkin", lambda: True)
        r1 = v.get(f"/v1/portfoyler/{pid}/netlesme?donem=2026-09-10&bugun=2026-09-11").json(); r2 = a.get(f"/v1/portfoyler/{pid}/netlesme?donem=2026-09-10&bugun=2026-09-11").json()
        assert "belge_adi" not in (r1.get("sozlesme") or {}) and r2["sozlesme"].get("belge_adi")
        # izolasyon
        assert _rol(tid2, "admin").get(f"/v1/portfoyler/{pid}/genel").status_code == 404
    finally:
        api_main.app.dependency_overrides.clear()
