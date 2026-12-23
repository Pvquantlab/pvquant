"""P6 V2 T3 — EAK.csv eksik kapasite gerekçesinde esas güç DC yerine AC/MWe ve EAK alanının AC sınırını aşmaması (TT-301, TT-302).

Karar K-5 ve kurum teyidi (T-08) bekliyor: ayar (PVQ_KGUP_AC_ESASI) varsayılan KAPALI ve kapalıyken bütün çıktılar tabandaki gibidir.
İki durum da sınanır. Sentetik girdi; veritabanı yok."""
import hashlib
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.ext.turkiye import kgup as kg
from pvquant.services import kgup_service, santral_kunye_service as sk, toplayici_service as ts

GUN = date(2026, 12, 20)
SAAT = pd.date_range(pd.Timestamp("2026-12-20", tz="Europe/Istanbul"), periods=24, freq="h")
P = pd.Series([0.0] * 7 + [1, 3, 5, 6, 7, 8, 7, 6, 5, 3, 1] + [0.0] * 6, index=SAAT)
AYAR = "PVQ_KGUP_AC_ESASI"
PLANT = "66666666-6666-6666-6666-666666666666"


def _plant(**ek):
    p = {"id": PLANT, "capacity_kwp": 12000.0, "ac_limit_kw": 10000.0, "uevcb": "SENTETIK-A", "params_json": {"segment": "lisansli_serbest"}}
    for k, v in ek.items():
        if k == "params_json":
            p["params_json"] = {**p["params_json"], **v}
        else:
            p[k] = v
    return p


@pytest.fixture()
def kaynak(monkeypatch):
    monkeypatch.delenv(AYAR, raising=False); monkeypatch.delenv("PVQ_KGUP_EAK_KAYNAK_ENGELI", raising=False)
    df = pd.DataFrame({"ts_utc": P.index.tz_convert("UTC"), "kw": P.values * 1000.0})
    df3 = pd.DataFrame({"ts_utc": P.index.tz_convert("UTC"), "p50_kw": P.values * 1000.0, "p10_kw": P.values * 900.0, "p90_kw": P.values * 1100.0})
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: ((df3 if tum_kantiller else df), {"run_id": "r1"}))
    from pvquant.services import olay_service
    durum = {"olay": {}}
    monkeypatch.setattr(olay_service, "saatlik_etki", lambda t, pl, g: {"saatler": durum["olay"], "taban_kw": 0.0})
    return durum


def _satir(metin: str, saat: int) -> str:
    return metin.splitlines()[saat + 1]


# ---- ayar ----------------------------------------------------------------------------------------------------------------
def test_ayar_varsayilan_kapali_ve_yalniz_1_acar(monkeypatch):
    monkeypatch.delenv(AYAR, raising=False)
    assert sk.AC_ESASI_AYARI == AYAR and sk.ac_esasi_acik() is False
    for deger in ("0", "", "true", "acik", "2"):
        monkeypatch.setenv(AYAR, deger); assert sk.ac_esasi_acik() is False, deger
    monkeypatch.setenv(AYAR, "1"); assert sk.ac_esasi_acik() is True


# ---- TT-301: DC 12, AC 10, EAK 10 ------------------------------------------------------------------------------------------
def test_tt301_karar_kapaliyken_tabandaki_2_mw(kaynak):
    r = kgup_service.uret("t", _plant(params_json={"eak_kw": 10000}), GUN)
    assert _satir(r["eak_csv"], 12) == "12,10,,2,,,," and _satir(r["eak_csv"], 0) == "0,10,,2,,,,"          # taban: kurulu güç 12 − EAK 10
    assert r["eak_esas_guc"] == {"mw": 12.0, "kaynak": "dc_kurulu_guc", "ac_esasi": False} and r["eak"] == {"eak_mw": 10.0, "kaynak": "eak_alani"}
    assert r["uyarilar"] == []
    taban = kg.program_uret(P, GUN.isoformat(), "SENTETIK-A", 12.0, eak_mw=10.0)                             # tabandaki çağrı: esas = DC
    assert r["eak_csv"] == kg.eak_csv_metni(taban.tablo, 12.0) and r["csv"] == kg.csv_metni(taban.tablo)


def test_tt301_karar_acikken_kaynak_yetersizligi_bos(kaynak, monkeypatch):
    kapali = kgup_service.uret("t", _plant(params_json={"eak_kw": 10000}), GUN)
    monkeypatch.setenv(AYAR, "1")
    r = kgup_service.uret("t", _plant(params_json={"eak_kw": 10000}), GUN)
    assert all(h.split(",")[3] == "" for h in r["eak_csv"].splitlines()[1:]) and _satir(r["eak_csv"], 12) == "12,10,,,,,,"
    assert r["eak_esas_guc"] == {"mw": 10.0, "kaynak": "ac_tavani", "ac_esasi": True} and r["uyarilar"] == []
    assert r["csv"] == kapali["csv"] and r["sha256"] == kapali["sha256"] and r["satirlar"] == kapali["satirlar"]   # KGÜP dosyası ve program iki durumda aynı
    assert r["eak_sha256"] != kapali["eak_sha256"] and r["eak_sha256"] == hashlib.sha256(r["eak_csv"].encode("utf-8")).hexdigest()


def test_tt301_acikken_eak_ac_altindaysa_fark_ac_ye_gore(kaynak, monkeypatch):
    monkeypatch.setenv(AYAR, "1")
    r = kgup_service.uret("t", _plant(params_json={"eak_kw": 7000}), GUN)
    assert _satir(r["eak_csv"], 12) == "12,7,,3,,,,"                                # AC 10 − EAK 7 (kapalıyken DC 12 − 7 = 5)
    monkeypatch.setenv(AYAR, "0")
    assert _satir(kgup_service.uret("t", _plant(params_json={"eak_kw": 7000}), GUN)["eak_csv"], 12) == "12,7,,5,,,,"


def test_tt301_acikken_olay_gerekcesi_ac_esasina_gore_paylasir(kaynak, monkeypatch):
    kaynak["olay"] = {12: {"toplam_kw": 2000.0, "gerekce": {"dissal": 2000.0}}}
    kapali = kgup_service.uret("t", _plant(params_json={"eak_kw": 10000}), GUN)
    assert _satir(kapali["eak_csv"], 12) == "12,8,,2,,,2,"                           # taban: DC 12 − EAK 8 = 4 → olay 2 dışsal + 2 kaynak yetersizliği
    monkeypatch.setenv(AYAR, "1")
    acik = kgup_service.uret("t", _plant(params_json={"eak_kw": 10000}), GUN)
    assert _satir(acik["eak_csv"], 12) == "12,8,,,,,2," and acik["eak"]["kaynak"] == "eak_alani+olay"   # AC 10 − EAK 8 = 2 → tamamı olay gerekçesinde


def test_acikken_ac_siniri_yoksa_esas_dc_ve_not_gorunur(kaynak, monkeypatch):
    monkeypatch.setenv(AYAR, "1")
    r = kgup_service.uret("t", _plant(ac_limit_kw=None, params_json={"eak_kw": 10000}), GUN)
    assert r["eak_esas_guc"] == {"mw": 12.0, "kaynak": "dc_kurulu_guc", "ac_esasi": True} and _satir(r["eak_csv"], 12) == "12,10,,2,,,,"
    assert r["uyarilar"] == ["AC sınırı tanımlı değil; EAK dosyasındaki eksik kapasite kurulu DC güce göre hesaplandı (kapasite kaynağı DC güç)."]


# ---- TT-302: AC 10, EAK alanı 11 -------------------------------------------------------------------------------------------
def test_tt302_karar_kapaliyken_11_acikken_10_ve_gorunur_neden(kaynak, monkeypatch):
    p = _plant(params_json={"eak_kw": 11000})
    kapali = kgup_service.uret("t", p, GUN)
    assert kapali["eak"] == {"eak_mw": 11.0, "kaynak": "eak_alani"} and kapali["satirlar"][12]["eak_mw"] == 11.0 and kapali["uyarilar"] == []
    assert _satir(kapali["eak_csv"], 12) == "12,11,,1,,,,"
    monkeypatch.setenv(AYAR, "1")
    acik = kgup_service.uret("t", p, GUN)
    assert acik["eak"] == {"eak_mw": 10.0, "kaynak": "eak_alani", "sinirlandi": {"istenen_mw": 11.0, "sinir_mw": 10.0, "neden": "ac_tavani"}}
    assert acik["satirlar"][12]["eak_mw"] == 10.0 and _satir(acik["eak_csv"], 12) == "12,10,,,,,,"
    assert acik["uyarilar"] == ["EAK alanı (11 MW) AC sınırının (10 MW) üstünde; EAK 10 MW ile sınırlandı (AC esası)."]
    assert acik["csv"] == kapali["csv"]                                              # program 8 MW iki sınırın da altında: KGÜP dosyası aynı


def test_tt302_guc_tanimlari_iki_durum_ve_acik_parametre(monkeypatch):
    monkeypatch.delenv(AYAR, raising=False)
    p = {"capacity_kwp": 12000, "ac_limit_kw": 10000, "params_json": {"eak_kw": 11000}}
    kapali = sk.guc_tanimlari(p, GUN)
    assert kapali["eak"] == {"eak_mw": 11.0, "kaynak": "eak_alani"} and kapali["ihracat_siniri_kw"] == 11000.0 and kapali["eak_kw"] == 11000.0
    acik = sk.guc_tanimlari(p, GUN, ac_esasi=True)
    assert acik["eak"]["eak_mw"] == 10.0 and acik["eak"]["sinirlandi"] == {"istenen_mw": 11.0, "sinir_mw": 10.0, "neden": "ac_tavani"}
    assert acik["ihracat_siniri_kw"] == 10000.0 and acik["eak_kw"] == 10000.0 and acik["kaynaklar"]["eak"] == "eak_alani"
    monkeypatch.setenv(AYAR, "1")
    assert sk.guc_tanimlari(p, GUN) == acik and sk.guc_tanimlari(p, GUN, ac_esasi=False) == kapali        # açık parametre ayarı ezer
    assert kgup_service.eak_etkin(p, GUN) == acik["eak"]


@pytest.mark.parametrize("ek,beklenen", [
    ({}, {"eak_mw": 12.0, "kaynak": "kurulu_guc"}),                                                          # yalnız DC
    ({"ac_limit_kw": 10000}, {"eak_mw": 10.0, "kaynak": "ac_tavani"}),
    ({"ac_limit_kw": 10000, "params_json": {"eak_kw": 7000}}, {"eak_mw": 7.0, "kaynak": "eak_alani"}),         # AC altında: sınırlama yok
    ({"ac_limit_kw": 10000, "params_json": {"eak_kw": 10000}}, {"eak_mw": 10.0, "kaynak": "eak_alani"}),       # AC'ye eşit: sınırlama yok
    ({"params_json": {"eak_kw": 13000}}, {"eak_mw": 12.0, "kaynak": "eak_alani"}),                             # AC yok: tabandaki DC sınırı
    ({"ac_limit_kw": 14000, "params_json": {"eak_kw": 13000}}, {"eak_mw": 12.0, "kaynak": "eak_alani"}),       # AC > DC: DC bağlar (taban)
    ({"ac_limit_kw": 10000, "params_json": {"eak_kw": 9000, "eak_gecici": {"kw": 11000, "bitis": "2027-01-31"}}}, {"eak_mw": 10.0, "kaynak": "gecici", "bitis": "2027-01-31"}),
])
def test_sinirlamanin_gerekmedigi_durumlarda_iki_ayar_ayni_cikti(ek, beklenen):
    p = {"capacity_kwp": 12000, **ek}
    assert sk.guc_tanimlari(p, GUN, ac_esasi=False)["eak"] == beklenen and sk.guc_tanimlari(p, GUN, ac_esasi=True) == sk.guc_tanimlari(p, GUN, ac_esasi=False)


def test_kunye_degerleriyle_de_ayni_kural():
    p = {"capacity_kwp": 5000}
    kunye = {"dc_kwp": 12000, "ac_kw": 10000, "eak_kw": 11000}
    assert sk.guc_tanimlari(p, GUN, kunye, ac_esasi=False)["eak"] == {"eak_mw": 11.0, "kaynak": "eak_alani"}
    assert sk.guc_tanimlari(p, GUN, kunye, ac_esasi=True)["eak"]["sinirlandi"]["sinir_mw"] == 10.0


def test_varsayilan_durumda_taban_ciktilari(monkeypatch):
    """teknik/dogrulama/kgup_taban_TABAN.txt: ayar verilmediğinde guc_tanimlari ve EAK.csv tabandaki gibi."""
    monkeypatch.delenv(AYAR, raising=False)
    g = lambda **p: sk.guc_tanimlari({"capacity_kwp": 12000, **p}, GUN)["eak"]   # noqa: E731
    assert g() == {"eak_mw": 12.0, "kaynak": "kurulu_guc"} and g(ac_limit_kw=10000) == {"eak_mw": 10.0, "kaynak": "ac_tavani"}
    assert g(ac_limit_kw=10000, params_json={"eak_kw": 7000}) == {"eak_mw": 7.0, "kaynak": "eak_alani"}
    assert g(ac_limit_kw=10000, params_json={"eak_kw": 11000}) == {"eak_mw": 11.0, "kaynak": "eak_alani"}
    s = kg.program_uret(P, GUN.isoformat(), "SENTETIK-A", 12.0, eak_mw=10.0)
    assert kg.eak_csv_metni(s.tablo, 12.0).splitlines()[13] == "12,10,,2,,,," and kg.eak_csv_metni(s.tablo, 10.0).splitlines()[13] == "12,10,,,,,,"


# ---- toplayıcı ve API ------------------------------------------------------------------------------------------------------
def test_toplayici_eak_kolonu_karara_gore(kaynak, monkeypatch):
    p = _plant(lat=37.87, lon=32.49, params_json={"eak_kw": 11000, "uevcb": "SENTETIK-A"})
    kapali = ts.uret("t", p, GUN, "csv", 60)
    assert kapali["eak"]["eak_mw"] == 11.0 and ";11,0" in kapali["icerik"].decode("utf-8-sig").splitlines()[1]
    monkeypatch.setenv(AYAR, "1")
    acik = ts.uret("t", p, GUN, "csv", 60)
    assert acik["eak"]["eak_mw"] == 10.0 and acik["eak"]["sinirlandi"]["neden"] == "ac_tavani" and ";10,0" in acik["icerik"].decode("utf-8-sig").splitlines()[1]


def test_api_eak_dosyasi_iki_durum(kaynak, monkeypatch):
    from pvquant.services import kgup_arsiv_service, plant_service
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: _plant(params_json={"eak_kw": 10000, "uevcb": "SENTETIK-A"}))
    monkeypatch.setattr(kgup_arsiv_service, "kaydet", lambda t, p, r, indiren=None, kaynak="pvquant": {"id": "s", "surum": 1, "sha256": hashlib.sha256(kgup_arsiv_service.baytlar(r)).hexdigest(), "yeni": True})
    monkeypatch.setattr(api_main._denetim, "kaydet", lambda *a, **k: None)
    try:
        c = TestClient(api_main.app)
        kapali = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=eak"); kgup_kapali = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=csv")
        j = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=json").json()
        assert kapali.status_code == 200 and kapali.text.splitlines()[13] == "12,10,,2,,,," and j["eak_esas_guc"] == {"mw": 12.0, "kaynak": "dc_kurulu_guc", "ac_esasi": False}
        monkeypatch.setenv(AYAR, "1")
        acik = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=eak"); j2 = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=json").json()
        assert acik.text.splitlines()[13] == "12,10,,,,,," and j2["eak_esas_guc"] == {"mw": 10.0, "kaynak": "ac_tavani", "ac_esasi": True}
        assert c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=csv").content == kgup_kapali.content
    finally:
        api_main.app.dependency_overrides.clear()
