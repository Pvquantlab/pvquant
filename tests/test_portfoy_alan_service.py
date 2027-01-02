"""Faz 3 tur 2 P6 — alan servisi (DB): genel/netleşme/üyelik tek yanıtta; görünürlük sınıfı ve sözleşme süzgeci (Y-01); analitik türde bakislar null;
hazırlık listesi; FEM sorumlu karşılaştırma gölge raporu yazmaz; önbellek anahtarı sınıfa göre ayrışır."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text

from pvquant.db import tenant_baglami
from pvquant.services import finansal_etki_service as fe
from pvquant.services import portfoy_alan_service as pa
from pvquant.services import portfoy_varlik_service as pv
from pvquant.services import yanit_onbellegi as yo

from tests.test_portfoy_dsg_db_v2591 import BUGUN, dsg  # noqa: F401 — DSG-X (A, B, C) + toplayıcı portföyü, ölçüm/tahmin/fiyat

ADMIN = {"sub": "00000000-0000-4000-8000-0000000000c1", "tenant_id": None, "role": "admin"}
VIEWER = {"sub": "00000000-0000-4000-8000-0000000000c2", "tenant_id": None, "role": "viewer"}


def test_gorunurluk_sinifi_ve_sozlesme_suzgeci():
    assert pa.gorunurluk_sinifi(ADMIN) == "s1:f1" and pa.gorunurluk_sinifi(VIEWER) == "s0:f1" and pa.gorunurluk_sinifi(None) == "s0:f1"
    z = {"id": "z", "tur": "dsg_uyelik", "parametreler_json": {"paylar": {"x": 1.0}}, "belge_sha256": "abc", "notlar": "gizli", "dogrulama": "dogrulandi", "dagilim_etiketi": "e", "onay_durumu": "onaylandi"}
    v = pa.sozlesme_suz(z, False)
    assert "parametreler_json" not in v and "belge_sha256" not in v and "notlar" not in v and v["dogrulama"] == "dogrulandi" and v["dagilim_etiketi"] == "e"
    assert pa.sozlesme_suz(z, True) is z and pa.sozlesme_suz(None, False) is None


def test_hazirlik_listesi_saf():
    uy = [{"santral": "A", "onay_durumu": "onaylandi", "katilimci_kodu": "K1", "uevcb": "U1", "kaynak": "beyan", "gecerli_bas": date(2026, 1, 1), "gecerli_bit": None},
          {"santral": "B", "onay_durumu": "bekliyor", "katilimci_kodu": None, "uevcb": "U2", "kaynak": "beyan", "gecerli_bas": date(2026, 3, 15), "gecerli_bit": None}]
    soz = [{"dogrulama": "dogrulandi", "belge_adi": "s.pdf", "onay_durumu": "bekliyor", "dagitim_yontemi": "sabit_pay", "dengesizlik_sorumlusu": None}]
    h = {x["kod"]: x for x in pa.hazirlik(uy, soz, "dsg")}
    assert h["uyelik_onayli"]["durum"] == "eksik" and "B" in h["uyelik_onayli"]["aciklama"]
    assert h["sozlesme_dogrulandi"]["durum"] == "tamam" and h["sozlesme_onayli"]["durum"] == "eksik" and h["katilimci_kodu"]["durum"] == "eksik" and h["uevcb"]["durum"] == "tamam"
    assert h["dagitim_anahtari"]["durum"] == "tamam" and h["sorumlu"]["durum"] == "eksik" and h["ay_basi"]["durum"] == "eksik" and "B" in h["ay_basi"]["aciklama"]
    assert all(x["durum"] == "uygulanmaz" for x in pa.hazirlik(uy, soz, "analitik"))


def test_db_genel_netlesme_uyelik(dsg):   # noqa: F811
    tid, tid2, pid, tp, pl = dsg
    admin = {**ADMIN, "tenant_id": tid}; viewer = {**VIEWER, "tenant_id": tid}
    g = pa.genel(tid, pid, "2026-09-10", bugun=BUGUN, claims=admin)
    assert g["durum"] == "ok" and g["portfoy"]["tur"] == "dsg" and g["kpi"]["santral"] == 3 and g["kpi"]["kurulu_mw"] == pytest.approx(2.4, abs=0.01)
    assert g["finans_durumu"] == "ok" and g["finans"]["gorunum"] == "nakit" and g["finans"]["net"]["tutar_tl"] is not None and g["finans"]["kural_durumu"] == "gecerli"
    assert g["kpi"]["dengesizlik"]["etiket"] == "DSG içinde" and g["kpi"]["dengesizlik"]["tl"] is not None and g["kpi"]["dengesizlik"]["tek_basina_tl"] is not None
    assert len(g["santraller"]) == 3 and all(s["uyelik_durumu"] == "onaylandi" for s in g["santraller"]) and len(g["eylemler"]) <= 3
    assert g["uretim"]["program_mwh"] is not None and g["gunluk"] and "yarin" in g["kpi"] and g["kpi"]["yarin"]["dogrulama"] in ("sinanmadi", "yetersiz_veri", "dogrulandi", "dogrulanmadi", None)
    with pytest.raises(ValueError):
        pa.genel(tid, pid, "2026-09-10", gorunum="x", bugun=BUGUN)
    # netleşme: DSG → bakışlar dolu, dağılım sözleşme anahtarıyla (sabit_pay, onaylı); viewer sözleşme ayrıntısını görmez
    n = pa.netlesme(tid, pid, "2026-09-10", bugun=BUGUN, claims=admin)
    assert n["durum"] == "ok" and n["tur"] == "dsg" and n["bakislar"]["portfoy_dengesizlik_tl"] is not None and n["saat_kumesi"]["h_saat"] == 24
    assert n["dagilim"]["anahtar"] == "sabit_pay" and n["dagilim"]["sozlesme_anahtari"] == "sabit_pay" and len(n["dagilim"]["uyeler"]) == 3 and all(u["plant_id"] for u in n["dagilim"]["uyeler"])
    assert n["sozlesme"] is not None and n["sozlesme"]["dagitim_yontemi"] == "sabit_pay" and n["sozlesme"]["belge_adi"] and n["kurallar"][0]["esik"] == 0.05 and n["kural_durumu"] == "gecerli"
    nv = pa.netlesme(tid, pid, "2026-09-10", bugun=BUGUN, claims=viewer)
    assert nv["sozlesme"] is not None and "belge_adi" not in nv["sozlesme"] and "dagitim_yontemi" not in nv["sozlesme"] and nv["meta"]["gorunurluk"] == "s0:f1" and nv["bakislar"] == n["bakislar"]
    # analitik/toplayıcı: toplayıcı portföyünde üye yok → uye_yok; analitik türde bakislar null
    t = pa.netlesme(tid, tp, "2026-09-10", bugun=BUGUN, claims=admin)
    assert t["tur"] == "toplayici" and t["durum"] in ("uye_yok", "ok")
    oid = pv.portfoy_ekle(tid, "Analitik-P6", "ozel", "2026-01-01")
    a = pa.netlesme(tid, oid, "2026-09-10", bugun=BUGUN, claims=admin)
    assert a["durum"] == "ok" and a["bakislar"] is None and a["dagilim"] is None and "Analitik" in a["aciklama"] and a["mutabakat"]["durum"] == "uygulanmaz"
    # üyelik alanı: parçalar, hazırlık, geçmiş; viewer sözleşmeyi süzülmüş görür
    u = pa.uyelik(tid, pid, bugun=BUGUN, claims=admin)
    assert u["durum"] == "ok" and len(u["uyelikler"]) == 3 and all(x["parcalar"] and x["etkin"] for x in u["uyelikler"])
    hz = {x["kod"]: x["durum"] for x in u["hazirlik"]}
    assert hz["uyelik_onayli"] == "tamam" and hz["sozlesme_onayli"] == "tamam" and hz["dagitim_anahtari"] == "tamam" and hz["ay_basi"] == "tamam"   # C devir kaynaklı (gün serbest)
    assert u["sozlesme"]["onay_durumu"] == "onaylandi" and "parametreler_json" in u["sozlesme"] and u["gecmis"] and any(e["eylem"] == "uyelik_ekle" for e in u["gecmis"])
    uv = pa.uyelik(tid, pid, bugun=BUGUN, claims=viewer)
    assert "parametreler_json" not in uv["sozlesme"] and uv["sozlesmeler"] is None and uv["sozlesme_gorunur"] is False
    # izolasyon
    assert pa.genel(tid2, pid, "2026-09-10", bugun=BUGUN)["durum"] == "portfoy_yok" and pa.uyelik(tid2, pid, bugun=BUGUN)["durum"] == "portfoy_yok"


def test_db_sorumlu_karsilastirma_yazmaz(dsg):   # noqa: F811
    tid, tid2, pid, tp, pl = dsg
    with tenant_baglami(tid) as s:
        once = s.execute(text("SELECT count(*) FROM finansal_etki_sonuc")).scalar()
    r = fe.sorumlu_karsilastirma(tid, "2026-09-10", bugun=BUGUN, azami_hesap=2)
    assert r["bayrak"] == "beyan" and r["santral"] >= 3 and r["yazma"].startswith("hayır") and r["hesaplanan"] <= 2
    assert all({"plant_id", "beyan", "uyelik_onceligi", "fark"} <= set(x) for x in r["satirlar"])
    with tenant_baglami(tid) as s:
        assert s.execute(text("SELECT count(*) FROM finansal_etki_sonuc")).scalar() == once and s.execute(text("SELECT fem_sorumlu_kaynagi FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": tid}).scalar() == "beyan"


def test_onbellek_anahtari_sinifa_gore_ayrisir(dsg, monkeypatch):   # noqa: F811
    tid, tid2, pid, tp, pl = dsg
    monkeypatch.setattr(yo, "etkin", lambda: True)
    monkeypatch.setattr(yo, "_portfoy_etag", lambda t, p: "sabit")
    yo._LRU.clear() if hasattr(yo, "_LRU") else None
    say = {"n": 0}
    def uret():
        say["n"] += 1; return {"n": say["n"]}
    a = yo.getir_portfoy(tid, pid, "alan/test", uret, sinif="s1:f1"); b = yo.getir_portfoy(tid, pid, "alan/test", uret, sinif="s0:f1"); c = yo.getir_portfoy(tid, pid, "alan/test", uret, sinif="s1:f1")
    assert a != b and a == c   # farklı sınıf → farklı üretim; aynı sınıf → isabet


# ---- 06.12.2026 görsel kabul düzeltmeleri (K-1 NaN, K-2 tek başına = dengesizlik kalemi, K-3 mutlak pay)
def test_k1_nan_json_guvenli():
    import json, math
    assert pa._r(float("nan")) is None and pa._r(float("inf")) is None and pa._r(1.23456) == 1.23 and pa._r(None) is None
    g = pa._gunluk({"tz": "Europe/Istanbul", "saatlik": [{"ts": "2026-11-01T05:00:00+00:00", "program_mwh": 1.0, "gercek_mwh": float("nan"), "program_sapma_mwh": float("nan"), "tam": False},
                                                         {"ts": "2026-11-01T06:00:00+00:00", "program_mwh": 2.0, "gercek_mwh": float("nan"), "program_sapma_mwh": float("nan"), "tam": False}]})
    assert g == [{"gun": "2026-11-01", "program_mwh": 3.0, "gerceklesen_mwh": None, "sapma_mwh": None, "saat": 2, "eksik": True}]
    json.dumps(g, allow_nan=False)   # ölçümsüz gün → null; NaN sızmaz (toplayıcı Genel bakış 500'ü)


def test_db_k2_k3_santral_satiri(dsg):   # noqa: F811
    import json
    from pvquant.services import portfoy_finans_service as pfs
    tid, tid2, pid, tp, pl = dsg
    g = pa.genel(tid, pid, "2026-09-10", bugun=BUGUN, claims=ADMIN | {"tenant_id": tid})
    json.dumps(g, allow_nan=False, default=str)
    f = pfs.donem(tid, pid, "2026-09-10", bugun=BUGUN)   # genel ile aynı dönem kodu (gün)
    fem = {x["plant_id"]: x for x in f["santraller"]}
    for s in g["santraller"]:
        assert "pay_pct" in s and "net_tl" in s
        if s["tek_basina_tl"] is not None:   # «tek başına» = FEM dengesizlik kalemi; net etki (satış dâhil) ayrı
            assert s["tek_basina_tl"] == fem[s["plant_id"]]["dengesizlik"]["tutar_tl"] and s["net_tl"] == fem[s["plant_id"]]["toplam"]["tutar_tl"]
            assert s["net_tl"] != s["tek_basina_tl"]
    m = [s["pay_pct"] for s in g["santraller"] if s["pay_pct"] is not None]
    assert m and sum(m) == pytest.approx(100.0, abs=0.5)   # işaretli katkıların toplamı %100 (K-3: «sapmaya katkı» terimi)
    d = g["kpi"]["dengesizlik"]
    assert d["santral_toplami_tl"] == pytest.approx(sum(s["tek_basina_tl"] for s in g["santraller"] if s["tek_basina_tl"] is not None), abs=0.02) and d["santral_toplami_kismi"] is False
