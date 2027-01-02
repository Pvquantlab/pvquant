"""P6 V2 T2 — EAK kaynağı kurulu güçse görünür uyarı; engelleme ayrı ayar arkasında ve varsayılan KAPALI (TT-201, TT-202; karar K-4 bekliyor).

Ayar kapalıyken dosya tabandaki gibi üretilir (özetler görev paketindeki taban dosyasından); açıkken dosya üretilmez, neden «EAK kaynağı eksik».
`guc_tanimlari` çıktısı değişmez. Sentetik girdi; veritabanı yok."""
import hashlib
from datetime import date

import numpy as np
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
TABAN_EAK10 = ("e7506d0bfbf47a59", "760305d69f971b2c")     # teknik/dogrulama/kgup_taban_TABAN.txt: kurulu güç 10, EAK 10
AYAR = "PVQ_KGUP_EAK_KAYNAK_ENGELI"
PLANT = "55555555-5555-5555-5555-555555555555"


def _plant(**ek):
    p = {"id": PLANT, "capacity_kwp": 10000.0, "uevcb": "SENTETIK-A", "params_json": {"segment": "lisansli_serbest"}}
    for k, v in ek.items():
        if k == "params_json":
            p["params_json"] = {**p["params_json"], **v}
        else:
            p[k] = v
    return p


@pytest.fixture()
def kaynak(monkeypatch):
    monkeypatch.delenv(AYAR, raising=False)
    df = pd.DataFrame({"ts_utc": P.index.tz_convert("UTC"), "kw": P.values * 1000.0})
    df3 = pd.DataFrame({"ts_utc": P.index.tz_convert("UTC"), "p50_kw": P.values * 1000.0, "p10_kw": P.values * 900.0, "p25_kw": P.values * 950.0,
                        "p75_kw": P.values * 1050.0, "p90_kw": P.values * 1100.0})
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: ((df3 if tum_kantiller else df), {"run_id": "r1", "run_at": "2026-12-19T09:00:00+00:00", "mode": "A", "kesim": "x"}))
    from pvquant.services import olay_service
    durum = {"olay": {}}
    monkeypatch.setattr(olay_service, "saatlik_etki", lambda t, pl, g: {"saatler": durum["olay"], "taban_kw": 0.0})
    return durum


def _oz(b) -> str:
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()[:16]


# ---- saf yardımcılar -----------------------------------------------------------------------------------------------------
def test_kaynak_koku_ve_eksik_tanimi():
    assert [sk.eak_kaynak_koku(k) for k in ("kurulu_guc", "kurulu_guc+olay", "eak_alani+olay", "gecici", "ac_tavani", None, "")] == ["kurulu_guc", "kurulu_guc", "eak_alani", "gecici", "ac_tavani", "", ""]
    assert sk.eak_kaynagi_eksik_mi("kurulu_guc") and sk.eak_kaynagi_eksik_mi("kurulu_guc+olay")
    for kabul in ("gecici", "eak_alani", "ac_tavani", "eak_alani+olay", "gecici+olay", "ac_tavani+olay"):
        assert not sk.eak_kaynagi_eksik_mi(kabul), kabul
    assert not sk.eak_kaynagi_eksik_mi(None)   # bilinmeyen/boş kaynak «kurulu güç» sayılmaz; uyarı yalnız kanıtlı kökte


def test_ayar_varsayilan_kapali_ve_yalniz_1_acar(monkeypatch):
    monkeypatch.delenv(AYAR, raising=False)
    assert sk.EAK_KAYNAK_ENGELI_AYARI == AYAR and sk.eak_kaynak_engeli_acik() is False
    for deger in ("0", "", "true", "evet", "2", " 1"):
        monkeypatch.setenv(AYAR, deger); assert sk.eak_kaynak_engeli_acik() is False, deger
    monkeypatch.setenv(AYAR, "1"); assert sk.eak_kaynak_engeli_acik() is True


def test_guc_tanimlari_ciktisi_tabandaki_gibi(monkeypatch):
    """teknik/dogrulama/kgup_taban_TABAN.txt son dört satır; ayarın iki durumunda da aynı (T2 bu çıktıya dokunmaz)."""
    for deger in (None, "1"):
        monkeypatch.delenv(AYAR, raising=False) if deger is None else monkeypatch.setenv(AYAR, deger)
        g = lambda **p: sk.guc_tanimlari({"capacity_kwp": 12000, **p}, GUN)["eak"]   # noqa: E731
        assert g() == {"eak_mw": 12.0, "kaynak": "kurulu_guc"} and g(ac_limit_kw=10000) == {"eak_mw": 10.0, "kaynak": "ac_tavani"}
        assert g(ac_limit_kw=10000, params_json={"eak_kw": 7000}) == {"eak_mw": 7.0, "kaynak": "eak_alani"}
        assert g(ac_limit_kw=10000, params_json={"eak_kw": 11000}) == {"eak_mw": 11.0, "kaynak": "eak_alani"}
        tam = sk.guc_tanimlari({"capacity_kwp": 12000}, GUN)
        assert sorted(tam) == ["ac_kw", "dc_kwp", "eak", "eak_kw", "gun", "ihracat_siniri_kw", "kaynaklar"]


# ---- TT-201: uyarı görünür, dosya tabandaki gibi --------------------------------------------------------------------------
def test_tt201_kurulu_guc_uyari_gorunur_dosya_tabanla_ayni(kaynak):
    r = kgup_service.uret("t", _plant(), GUN)
    assert "hata" not in r and r["eak"] == {"eak_mw": 10.0, "kaynak": "kurulu_guc"}
    u = r["eak_kaynak_uyarisi"]
    assert u["kod"] == "eak_kaynagi_kurulu_guc" and u["kaynak"] == "kurulu_guc" and u["engelleme"] is False
    assert u["metin"].startswith("EAK kaynağı eksik:") and "kurulu güçten (10 MW) türetildi" in u["metin"] and "Program sınırları" in u["metin"]
    # mevcut uyarı listesinde görünür. 01.01.2027: sentetik santralde konum yok → gece kuralı geri düşümde, bunu söyleyen satır listenin sonunda
    assert r["uyarilar"] == [u["metin"], kg.EAK_GECE_KONUM_YOK_NOTU]
    assert r["eak_gece"] == {"uygulandi": False, "saatler": [], "programli_saatler": [], "neden": "konum_yok", "not": kg.EAK_GECE_KONUM_YOK_NOTU}
    assert (r["sha256"][:16], r["eak_sha256"][:16]) == TABAN_EAK10         # dosyalar tabandaki gibi
    assert len(r["satirlar"]) == 24 and r["satirlar"][12] == {"saat": 12, "kgup_mwh": 8.0, "eak_mw": 10.0, "eak_mwh": 10.0}


def test_tt201_kurulu_guc_arti_olay_uyari_gorunur_dosya_olay_dusumuyle(kaynak):
    kaynak["olay"] = {12: {"toplam_kw": 2000.0, "gerekce": {"dissal": 2000.0}}}
    r = kgup_service.uret("t", _plant(), GUN)
    assert r["eak"]["kaynak"] == "kurulu_guc+olay" and r["eak_kaynak_uyarisi"]["kaynak"] == "kurulu_guc+olay" and r["eak_kaynak_uyarisi"]["engelleme"] is False
    assert r["uyarilar"] == [r["eak_kaynak_uyarisi"]["metin"], kg.EAK_GECE_KONUM_YOK_NOTU]
    # dosya = tabandaki hesap: aynı girdiyle çekirdeğin ürettiği baytlar
    eak_seri = pd.Series([10.0] * 12 + [8.0] + [10.0] * 11, index=SAAT)
    beklenen = kg.program_uret(P, GUN.isoformat(), "SENTETIK-A", 10.0, eak_mw=eak_seri)
    assert r["csv"] == kg.csv_metni(beklenen.tablo) and r["eak_csv"] == kg.eak_csv_metni(beklenen.tablo, 10.0, gerekce_saat={12: {"dissal": 2.0}})
    assert r["eak_csv"].splitlines()[13] == "12,8,,,,,2,"                  # olay gerekçesi kendi sütununda


@pytest.mark.parametrize("ek,beklenen_kaynak", [({"ac_limit_kw": 10000.0}, "ac_tavani"), ({"params_json": {"eak_kw": 9000}}, "eak_alani"),
                                                 ({"params_json": {"eak_gecici": {"kw": 9000, "bitis": "2027-01-31"}}}, "gecici")])
def test_kabul_edilen_kaynaklarda_uyari_yok(kaynak, ek, beklenen_kaynak):
    r = kgup_service.uret("t", _plant(**ek), GUN)
    assert r["eak"]["kaynak"] == beklenen_kaynak and r["eak_kaynak_uyarisi"] is None and r["uyarilar"] == [kg.EAK_GECE_KONUM_YOK_NOTU]   # yalnız konum notu
    kaynak["olay"] = {12: {"toplam_kw": 1000.0, "gerekce": {"dissal": 1000.0}}}
    r2 = kgup_service.uret("t", _plant(**ek), GUN)
    assert r2["eak"]["kaynak"] == beklenen_kaynak + "+olay" and r2["eak_kaynak_uyarisi"] is None and r2["uyarilar"] == [kg.EAK_GECE_KONUM_YOK_NOTU]
    # 01.01.2027 — konumu olan santralde konum notu yok; gece saatlerinde EAK 0, olayın düşürdüğü gündüz saati ve günün EAK bilgisi aynı
    r3 = kgup_service.uret("t", _plant(lat=37.87, lon=32.49, **ek), GUN)
    assert r3["uyarilar"] == [] and r3["eak_gece"]["uygulandi"] is True and r3["eak"] == r2["eak"] and r3["csv"] == r2["csv"]
    assert [x["eak_mw"] for x in r3["satirlar"]] == [0.0] * 7 + [x["eak_mw"] for x in r2["satirlar"]][7:18] + [0.0] * 6


# ---- TT-202: engelleme açık -----------------------------------------------------------------------------------------------
def test_tt202_engelleme_acik_dosya_uretilmez(kaynak, monkeypatch):
    monkeypatch.setenv(AYAR, "1")
    for olay in ({}, {12: {"toplam_kw": 2000.0, "gerekce": {"dissal": 2000.0}}}):
        kaynak["olay"] = olay
        r = kgup_service.uret("t", _plant(), GUN)
        assert r["kod"] == 422 and r["neden"] == "eak_kaynagi_eksik" and r["hata"].startswith("EAK kaynağı eksik: 20.12.2026 dosyası üretilmedi.")
        assert "csv" not in r and "eak_csv" not in r and "satirlar" not in r and "sha256" not in r
        assert r["eak_kaynak_uyarisi"]["engelleme"] is True and r["eak"]["kaynak"].startswith("kurulu_guc") and r["kosu"]["run_id"] == "r1"
    kaynak["olay"] = {}
    acik = kgup_service.uret("t", _plant(ac_limit_kw=10000.0), GUN)          # kabul edilen kaynak: ayar açıkken de dosya üretilir
    assert "hata" not in acik and (acik["sha256"][:16], acik["eak_sha256"][:16]) == TABAN_EAK10 and acik["eak_kaynak_uyarisi"] is None


def test_tt202_ayar_kapaninca_ayni_girdi_yeniden_dosya_uretir(kaynak, monkeypatch):
    monkeypatch.setenv(AYAR, "1"); assert kgup_service.uret("t", _plant(), GUN)["kod"] == 422
    monkeypatch.setenv(AYAR, "0"); r = kgup_service.uret("t", _plant(), GUN)
    assert (r["sha256"][:16], r["eak_sha256"][:16]) == TABAN_EAK10 and r["eak_kaynak_uyarisi"]["engelleme"] is False


def test_kosu_yok_ve_eksik_saat_hatalari_oncelik_sirasi(kaynak, monkeypatch):
    """Koşu yoksa 409 (tabandaki gibi); ayar açık ve kaynak eksikse EAK engeli eksik saat denetiminden önce gelir (iki neden birlikteyken ilk düzeltilecek olan)."""
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: (pd.DataFrame(columns=["ts_utc", "kw"]), None))
    monkeypatch.setenv(AYAR, "1")
    assert kgup_service.uret("t", _plant(), GUN)["kod"] == 409
    eksik = P.drop(P.index[[5]]); df = pd.DataFrame({"ts_utc": eksik.index.tz_convert("UTC"), "kw": eksik.values * 1000.0})
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: (df, {"run_id": "r1"}))
    assert kgup_service.uret("t", _plant(), GUN)["neden"] == "eak_kaynagi_eksik"
    monkeypatch.setenv(AYAR, "0")
    r = kgup_service.uret("t", _plant(), GUN)
    assert r["kod"] == 422 and r["eksik_saatler"] == [5] and "neden" not in r     # ayar kapalı: tabandaki eksik saat yanıtı


# ---- API: iki durum -------------------------------------------------------------------------------------------------------
@pytest.fixture()
def istemci(kaynak, monkeypatch):
    from pvquant.services import kgup_arsiv_service, plant_service
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    depo = {"plant": _plant(lat=37.87, lon=32.49), "arsiv": 0}
    depo["plant"]["params_json"]["uevcb"] = "SENTETIK-A"
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(depo["plant"]))

    def _kaydet(t, p, r, indiren=None, kaynak="pvquant"):
        depo["arsiv"] += 1
        return {"id": "s", "surum": 1, "sha256": hashlib.sha256(kgup_arsiv_service.baytlar(r)).hexdigest(), "yeni": True}
    monkeypatch.setattr(kgup_arsiv_service, "kaydet", _kaydet)
    monkeypatch.setattr(api_main._denetim, "kaydet", lambda *a, **k: None)
    yield TestClient(api_main.app), depo
    api_main.app.dependency_overrides.clear()


def test_api_ayar_kapali_dosyalar_iner_onizleme_uyariyi_tasir(istemci):
    c, depo = istemci
    j = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=json").json()
    assert j["eak_kaynak_uyarisi"]["kod"] == "eak_kaynagi_kurulu_guc" and j["uyarilar"] == [j["eak_kaynak_uyarisi"]["metin"]] and "csv" not in j
    k = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=csv"); e = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=eak")
    assert k.status_code == 200 and e.status_code == 200 and _oz(k.content) == TABAN_EAK10[0] and depo["arsiv"] == 2          # KGÜP dosyası tabandaki gibi
    # 01.01.2027 — bu santralin konumu var (37,87 K; 32,49 D): EAK dosyasında gece saatleri 0, kurulu gücün tamamı kaynak yetersizliği; gündüz tabandaki gibi.
    # 20.12'de gün doğumu 08:01, batımı 17:33: 07:00 saati astronomik gece ama programı 1 MW → EAK korunur (program EAK'yi aşamaz kuralı bozulmaz)
    satir = e.content.decode("utf-8").split("\r\n")
    assert satir[1:8] == [f"{h},0,,10,,,," for h in range(7)] and satir[19:25] == [f"{h},0,,10,,,," for h in range(18, 24)]
    assert satir[8:19] == [f"{h},10,,,,,," for h in range(7, 18)] and _oz(e.content) != TABAN_EAK10[1] and satir[25] == "" and len(satir) == 26
    g = j["eak_gece"]
    assert g == {"uygulandi": True, "saatler": [0, 1, 2, 3, 4, 5, 6, 18, 19, 20, 21, 22, 23], "programli_saatler": [7], "neden": None, "not": kg.EAK_GECE_NOTU}
    assert "TEİAŞ teyidi yok" in g["not"] and "ürün varsayılanı" in g["not"]                       # kurum teyidi alınana kadar not yanıtta durur
    assert [x["eak_mw"] for x in j["satirlar"]] == [0.0] * 7 + [10.0] * 11 + [0.0] * 6 and j["eak"] == {"eak_mw": 10.0, "kaynak": "kurulu_guc"}   # önizleme = dosya; günün EAK'si aynı


def test_api_ayar_acik_422_ve_arsive_yazilmaz(istemci, monkeypatch):
    c, depo = istemci
    monkeypatch.setenv(AYAR, "1")
    for fmt in ("json", "csv", "eak"):
        y = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt={fmt}")
        assert y.status_code == 422 and y.json()["detail"].startswith("EAK kaynağı eksik:"), fmt
    assert depo["arsiv"] == 0
    depo["plant"]["ac_limit_kw"] = 10000.0
    assert c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=csv").status_code == 200 and depo["arsiv"] == 1


def test_api_ayardan_once_saklanan_onizleme_ayar_acilinca_donmez(istemci, monkeypatch):
    c, _ = istemci
    eski = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=json").json()
    monkeypatch.setattr(api_main.yanit_onbellegi, "getir", lambda *a, **k: dict(eski))     # ara kayıt eski gövdeyi döndürüyor
    assert c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=json").status_code == 200    # ayar kapalı: saklanan gövde geçerli
    monkeypatch.setenv(AYAR, "1")
    y = c.get(f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=json")
    assert y.status_code == 422 and y.json()["detail"].startswith("EAK kaynağı eksik: 20.12.2026")


def test_toplayici_uyari_basligi_ve_engel(istemci, monkeypatch):
    c, depo = istemci
    y = c.get(f"/v1/plants/{PLANT}/toplayici?gun=2026-12-20&fmt=csv&adim=60")
    assert y.status_code == 200 and y.headers["X-PVQ-EAK-Uyari"] == "eak_kaynagi_kurulu_guc" and y.headers["X-PVQ-Kirpma"] == "0"
    r = ts.uret("t", depo["plant"], GUN, "csv", 60)
    assert r["eak_kaynak_uyarisi"]["engelleme"] is False and r["icerik"] == y.content
    monkeypatch.setenv(AYAR, "1")
    y2 = c.get(f"/v1/plants/{PLANT}/toplayici?gun=2026-12-20&fmt=csv&adim=60")
    assert y2.status_code == 422 and y2.json()["detail"].startswith("EAK kaynağı eksik:") and ts.uret("t", depo["plant"], GUN, "csv", 60)["neden"] == "eak_kaynagi_eksik"
    depo["plant"]["ac_limit_kw"] = 10000.0
    y3 = c.get(f"/v1/plants/{PLANT}/toplayici?gun=2026-12-20&fmt=csv&adim=60")
    assert y3.status_code == 200 and "X-PVQ-EAK-Uyari" not in y3.headers and y3.content == y.content     # EAK 10 MW iki durumda da aynı: dosya baytları aynı


def test_toplayici_kosu_yok_hatasi_tabandaki_gibi_409(istemci, monkeypatch):
    c, _ = istemci
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: (pd.DataFrame(), None))
    assert c.get(f"/v1/plants/{PLANT}/toplayici?gun=2026-12-20&fmt=csv&adim=60").status_code == 409
