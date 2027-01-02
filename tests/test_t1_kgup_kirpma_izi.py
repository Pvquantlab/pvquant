"""P6 V2 T1 — tek santral KGÜP/EAK kırpma izi (TT-101…TT-104). Sentetik girdi; veritabanı yok.

Kural: çekirdeğin kurulu güce ve EAK'ye kırptığı her saat `kirpmalar` listesinde görünür (saat, tahminin ilk değeri, uygulanan sınır, neden);
tablo, KGUP.csv, EAK.csv baytları ve mevcut alanlar tabandakiyle AYNIDIR (özetler görev paketindeki taban dosyasından sabitlenmiştir)."""
import hashlib
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from pvquant.ext.turkiye import kgup as kg
from pvquant.services import kgup_service, toplayici_service as ts

GUN = "2026-12-20"
SAAT = pd.date_range(pd.Timestamp(GUN, tz="Europe/Istanbul"), periods=24, freq="h")
P = pd.Series([0.0] * 7 + [1, 3, 5, 6, 7, 8, 7, 6, 5, 3, 1] + [0.0] * 6, index=SAAT)
BOS = pd.Series(10.0, index=SAAT); BOS.iloc[12] = float("nan")
P12 = P.copy(); P12.iloc[12] = 12.0
# görev paketi teknik/dogrulama/kgup_taban_TABAN.txt (taban 130d573): (KGUP.csv özeti, EAK.csv özeti)
TABAN = {"EAK 10": ("e7506d0bfbf47a59", "760305d69f971b2c"), "EAK verilmedi": ("e7506d0bfbf47a59", "760305d69f971b2c"),
         "EAK 12:00 bos": ("e7506d0bfbf47a59", "760305d69f971b2c"), "EAK 7": ("6e1070817d9a075e", "fc0e1ccd75433c91"),
         "program 12": ("7facb60edb4efdb4", "760305d69f971b2c")}
ORNEKLER = (("EAK 10", P, 10.0), ("EAK verilmedi", P, None), ("EAK 12:00 bos", P, BOS), ("EAK 7", P, 7.0), ("program 12", P12, 10.0))


def _oz(metin: str) -> str:
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()[:16]


# ---- TT-101, TT-102: çekirdek -------------------------------------------------------------------------------------------
def test_tt101_program_8_eak_7_saat_12_izde():
    s = kg.program_uret(P, GUN, "SENTETIK-A", 10.0, eak_mw=7.0)
    assert s.kirpmalar == [{"saat": 12, "ham_mw": 8.0, "sinir_mw": 7.0, "neden": "eak"}]
    assert s.tablo.iloc[12]["kgup_mwh"] == 7.0 and s.tablo.iloc[12]["eak_mw"] == 7.0   # yazılan değer tabandaki gibi
    assert s.tablo.iloc[11]["kgup_mwh"] == 7.0 and all(k["saat"] != 11 for k in s.kirpmalar)   # sınıra eşit saat kırpma değildir


def test_tt102_program_12_kurulu_guc_10():
    s = kg.program_uret(P12, GUN, "SENTETIK-A", 10.0, eak_mw=10.0)
    assert s.kirpmalar == [{"saat": 12, "ham_mw": 12.0, "sinir_mw": 10.0, "neden": "kurulu_guc"}]
    assert s.tablo.iloc[12]["kgup_mwh"] == 10.0


def test_iki_sinira_takilan_saat_iki_kayit_ve_ham_deger_ilk_tahmin():
    s = kg.program_uret(P12, GUN, "SENTETIK-A", 10.0, eak_mw=7.0)
    on_iki = [k for k in s.kirpmalar if k["saat"] == 12]
    assert on_iki == [{"saat": 12, "ham_mw": 12.0, "sinir_mw": 10.0, "neden": "kurulu_guc"}, {"saat": 12, "ham_mw": 12.0, "sinir_mw": 7.0, "neden": "eak"}]
    assert s.tablo.iloc[12]["kgup_mwh"] == 7.0


def test_negatif_tahmin_ve_bakim_saati_izde_eak_seri_ve_bosluk():
    eksi = P.copy(); eksi.iloc[3] = -0.5
    s = kg.program_uret(eksi, GUN, "S", 10.0, bakim_saatleri=[10])
    assert {"saat": 3, "ham_mw": -0.5, "sinir_mw": 0.0, "neden": "negatif"} in s.kirpmalar
    assert {"saat": 10, "ham_mw": 6.0, "sinir_mw": 0.0, "neden": "bakim"} in s.kirpmalar and len(s.kirpmalar) == 2
    assert kg.program_uret(P, GUN, "S", 10.0, bakim_saatleri=[2]).kirpmalar == []          # zaten 0 olan saat kırpma değildir
    seri = pd.Series(10.0, index=SAAT); seri.iloc[12] = 7.5; seri.iloc[9] = 4.0
    s2 = kg.program_uret(P, GUN, "S", 10.0, eak_mw=seri)
    assert s2.kirpmalar == [{"saat": 9, "ham_mw": 5.0, "sinir_mw": 4.0, "neden": "eak"}, {"saat": 12, "ham_mw": 8.0, "sinir_mw": 7.5, "neden": "eak"}]
    assert kg.program_uret(P, GUN, "S", 10.0, eak_mw=BOS).kirpmalar == []                  # boş EAK saati tabandaki gibi kurulu güçle dolar: kırpma yok
    assert kg.program_uret(P, GUN, "S", 10.0).kirpmalar == [] and kg.program_uret(P, GUN, "S", 10.0, eak_mw=8.0).kirpmalar == []


def test_eksik_saat_kirpma_degildir_ve_dataclass_eski_kurulusla_uyumlu():
    eksik = P.drop(P.index[[5, 6]])
    s = kg.program_uret(eksik, GUN, "S", 10.0, eak_mw=7.0)
    assert s.eksik_saatler == [5, 6] and [k["saat"] for k in s.kirpmalar] == [12]
    eski = kg.KgupSonucu(s.tablo, [], [], [])                 # dört konumlu kuruluş (taban imzası) çalışır; yeni alan sonda ve varsayılanı boş
    assert eski.kirpmalar == [] and eski.gece_saatleri == [] and s.gece_saatleri == []   # 01.01.2027: gece alanı da sonda, varsayılanı boş
    assert [f for f in kg.KgupSonucu.__dataclass_fields__] == ["tablo", "sicrama_saatleri", "uyarilar", "eksik_saatler", "kirpmalar", "gece_saatleri"]
    # gece kuralı kırpma izine girmez: eksik saatler (program 0 dolduruldu) gece sayılsa da iz aynı, program aynı; EAK yalnız o saatlerde 0
    g = kg.program_uret(eksik, GUN, "S", 10.0, eak_mw=7.0, gece_saatleri=[0, 5, 6, 12, 23])
    assert g.kirpmalar == s.kirpmalar and g.eksik_saatler == [5, 6] and g.gece_saatleri == [0, 5, 6, 23]          # 12:00 programlı → gece sayılmaz
    assert g.tablo["kgup_mwh"].tolist() == s.tablo["kgup_mwh"].tolist() and g.tablo["eak_mw"].tolist() == [0.0] + [7.0] * 4 + [0.0, 0.0] + [7.0] * 16 + [0.0]
    assert set(kg.KIRPMA_NEDENLERI) == {"negatif", "kurulu_guc", "bakim", "eak"}


# ---- TT-103: tabandaki beş örnek — tablo, uyarı, doğrulama ve dosya özetleri aynı ----------------------------------------
@pytest.mark.parametrize("ad,seri,eak", ORNEKLER, ids=[o[0] for o in ORNEKLER])
def test_tt103_csv_ozetleri_tabanla_ayni(ad, seri, eak):
    s = kg.program_uret(seri, GUN, "SENTETIK-A", 10.0, eak_mw=eak)
    assert (_oz(kg.csv_metni(s.tablo)), _oz(kg.eak_csv_metni(s.tablo, 10.0))) == TABAN[ad]
    assert s.uyarilar == [] and kg.dogrula(s, 10.0) == [] and list(s.tablo.columns) == ["tarih", "saat", "uevcb", "kgup_mwh", "eak_mw"]


def test_tt103_eak_csv_satiri_tabandaki_gibi():
    s = kg.program_uret(P, GUN, "SENTETIK-A", 12.0, eak_mw=10.0)
    assert kg.eak_csv_metni(s.tablo, 12.0).splitlines()[13] == "12,10,,2,,,," and kg.eak_csv_metni(s.tablo, 10.0).splitlines()[13] == "12,10,,,,,,"


# ---- servis: uret() yalnız ek alan taşır ---------------------------------------------------------------------------------
def _servis(monkeypatch, seri=P, olay=None, **plant_ek):
    df = pd.DataFrame({"ts_utc": seri.index.tz_convert("UTC"), "kw": seri.values * 1000.0})
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: (df, {"run_id": "r1", "run_at": "2026-12-19T09:00:00+00:00", "mode": "A", "kesim": "x"}))
    from pvquant.services import olay_service
    monkeypatch.setattr(olay_service, "saatlik_etki", lambda t, pl, g: {"saatler": olay or {}, "taban_kw": 0.0})
    plant = {"id": "33333333-3333-3333-3333-333333333333", "capacity_kwp": 10000.0, "uevcb": "SENTETIK-A", "params_json": {"segment": "lisansli_serbest"}}
    for k, v in plant_ek.items():
        if k == "params_json":
            plant["params_json"] = {**plant["params_json"], **v}
        else:
            plant[k] = v
    return kgup_service.uret("t", plant, date(2026, 12, 20))


def test_tt101_servis_ciktisinda_iz_ve_dosya_tabanla_ayni(monkeypatch):
    r = _servis(monkeypatch, params_json={"eak_kw": 7000})
    assert r["kirpmalar"] == [{"saat": 12, "ham_mw": 8.0, "sinir_mw": 7.0, "neden": "eak", "neden_etiket": "EAK", "kirpilan_mw": 1.0, "sinir_kaynagi": "eak_alani"}]
    assert "1 saatte" in r["kirpma_notu"] and "EAK: saat 12" in r["kirpma_notu"]
    assert r["sha256"][:16] == TABAN["EAK 7"][0] and r["eak_sha256"][:16] == TABAN["EAK 7"][1]
    assert r["satirlar"][12] == {"saat": 12, "kgup_mwh": 7.0, "eak_mw": 7.0, "eak_mwh": 7.0} and r["toplam_mwh"] == 51.0
    assert r["eak"] == {"eak_mw": 7.0, "kaynak": "eak_alani"}
    assert not any("sınır" in u or "kırp" in u for u in r["uyarilar"])   # T1 mevcut uyarı listesine satır eklemez


def test_tt102_servis_kurulu_guc_ve_iz_bos_ornek(monkeypatch):
    r = _servis(monkeypatch, seri=P12, ac_limit_kw=10000.0)
    assert r["kirpmalar"] == [{"saat": 12, "ham_mw": 12.0, "sinir_mw": 10.0, "neden": "kurulu_guc", "neden_etiket": "kurulu güç", "kirpilan_mw": 2.0, "sinir_kaynagi": None}]
    assert r["sha256"][:16] == TABAN["program 12"][0] and "kurulu güç: saat 12" in r["kirpma_notu"]
    r0 = _servis(monkeypatch, ac_limit_kw=10000.0)
    assert r0["kirpmalar"] == [] and r0["kirpma_notu"] is None and r0["sha256"][:16] == TABAN["EAK 10"][0] and r0["eak_sha256"][:16] == TABAN["EAK 10"][1]


def test_olayin_dusurdugu_eak_izde_kaynagiyla(monkeypatch):
    r = _servis(monkeypatch, olay={12: {"toplam_kw": 2000.0, "gerekce": {"dissal": 2000.0}}}, params_json={"eak_kw": 9000})
    assert r["eak"]["kaynak"] == "eak_alani+olay"
    assert r["kirpmalar"] == [{"saat": 12, "ham_mw": 8.0, "sinir_mw": 7.0, "neden": "eak", "neden_etiket": "EAK", "kirpilan_mw": 1.0, "sinir_kaynagi": "eak_alani+olay"}]
    assert r["satirlar"][12]["kgup_mwh"] == 7.0


def test_kirpma_notu_saat_araliklari_ve_iki_neden():
    iz = kgup_service.kirpma_izi([{"saat": 11, "ham_mw": 12, "sinir_mw": 10, "neden": "kurulu_guc"}, {"saat": 11, "ham_mw": 12, "sinir_mw": 7, "neden": "eak"},
                                  {"saat": 12, "ham_mw": 8, "sinir_mw": 7, "neden": "eak"}, {"saat": 13, "ham_mw": 8, "sinir_mw": 7, "neden": "eak"},
                                  {"saat": 3, "ham_mw": -0.5, "sinir_mw": 0, "neden": "negatif"}], "gecici")
    not_ = kgup_service.kirpma_notu(iz)
    assert "Program 4 saatte" in not_ and "kurulu güç: saat 11" in not_ and "EAK: saat 11–13" in not_ and "sıfırın altındaki tahmin: saat 3" in not_
    assert iz[4]["kirpilan_mw"] == 0.5 and iz[1]["sinir_kaynagi"] == "gecici" and iz[0]["sinir_kaynagi"] is None
    assert kgup_service.kirpma_izi([], None) == [] and kgup_service.kirpma_izi(None) == []


# ---- TT-104: toplayıcı tablosu -------------------------------------------------------------------------------------------
def _df():
    ix = pd.date_range("2026-09-06 21:00", periods=30, freq="h", tz="UTC")     # İstanbul 7 Eyl 00:00'dan
    cs = np.clip(3000 * np.sin(np.pi * (ix.tz_convert("Europe/Istanbul").hour - 5) / 14), 0, None)
    return pd.DataFrame({"p50_kw": cs, "p10_kw": cs * 0.9, "p90_kw": cs * 1.1}, index=ix)


def test_tt104_toplayici_p90_eak_ustunde_degerler_ayni_kirpma_listede():
    t = ts.tablo_uret(_df(), date(2026, 9, 7), "UEVCB1", 3.1, 37.87, 32.49, 60)
    iz = t.attrs["kirpmalar"]
    assert iz and {k["kantil"] for k in iz} == {"P90"} and all(k["neden"] == "eak" and k["sinir_mw"] == 3.1 and k["ham_mw"] > 3.1 for k in iz)
    assert t["P90_MW"].max() == 3.1 and t["P50_MW"].max() < 3.1 and list(t.columns) == ["Tarih", "Saat", "UEVCB", "P10_MW", "P50_MW", "P90_MW", "EAK_MW"]
    assert sorted(k["saat"] for k in iz) == [int(h) for h in t.loc[(t["P90_MW"] == 3.1), "Saat"]]   # kırpılan satırlar = tavana oturan satırlar
    # değerler tabandaki formülle aynı (kırpma + üç hane)
    x = _df(); x = x[(x.index >= pd.Timestamp("2026-09-07", tz="Europe/Istanbul")) & (x.index < pd.Timestamp("2026-09-08", tz="Europe/Istanbul"))]
    for kol, kaynak in (("P10_MW", "p10_kw"), ("P50_MW", "p50_kw"), ("P90_MW", "p90_kw")):
        assert np.array_equal(t[kol].values, (x[kaynak] / 1000.0).clip(upper=3.1).round(3).values)
    dusuk = ts.tablo_uret(_df(), date(2026, 9, 7), "UEVCB1", 2.5, 37.87, 32.49, 60).attrs["kirpmalar"]
    assert {k["kantil"] for k in dusuk} == {"P10", "P50", "P90"} and ts.tablo_uret(_df(), date(2026, 9, 7), "U", 3.6, 37.87, 32.49, 60).attrs["kirpmalar"] == []


def test_tt104_15_dakikada_ceyrek_ve_dosya_icerigi_izden_bagimsiz():
    q = ts.tablo_uret(_df(), date(2026, 9, 7), "UEVCB1", 2.5, 37.87, 32.49, 15)
    iz = q.attrs["kirpmalar"]
    assert iz and all(k["ceyrek"] in (0, 15, 30, 45) for k in iz) and len(q) == 96
    t = ts.tablo_uret(_df(), date(2026, 9, 7), "UEVCB1", 3.1, 37.87, 32.49, 60)
    csv = ts.dosya(t, "csv")[0].decode("utf-8-sig")
    assert csv.splitlines()[0] == "Tarih;Saat;UEVCB;P10_MW;P50_MW;P90_MW;EAK_MW" and "kirp" not in csv and "ham" not in csv
    assert "kirp" not in ts.dosya(t, "json")[0].decode("utf-8")
    assert list(ts.eslesme_uygula(t, {"P50_MW": "Forecast"}).columns)[4] == "Forecast"


def test_tt104_toplayici_servisi_ve_api_basligi(monkeypatch):
    df = _df().reset_index().rename(columns={"index": "ts_utc"})
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: (df, {"run_id": "r1"}))
    plant = {"id": "44444444-4444-4444-4444-444444444444", "capacity_kwp": 4514.0, "ac_limit_kw": 3100.0, "lat": 37.87, "lon": 32.49, "params_json": {"uevcb": "UEVCB1"}}
    r = ts.uret("t", plant, date(2026, 9, 7), "csv", 60)
    assert r["kirpmalar"] and {k["kantil"] for k in r["kirpmalar"]} == {"P90"} and r["eak"] == {"eak_mw": 3.1, "kaynak": "ac_tavani"}
    tablo = ts.tablo_uret(df.set_index("ts_utc"), date(2026, 9, 7), "UEVCB1", 3.1, 37.87, 32.49, 60)
    assert r["icerik"] == ts.dosya(tablo, "csv")[0]                                     # dosya baytları izden etkilenmez
    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    from pvquant.services import plant_service
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(plant))
    try:
        y = TestClient(api_main.app).get("/v1/plants/p1/toplayici?gun=2026-09-07&fmt=csv&adim=60")
        assert y.status_code == 200 and y.headers["X-PVQ-Kirpma"] == str(len(r["kirpmalar"])) and y.headers["X-PVQ-Not"] == "toplayici sablonu" and y.content == r["icerik"]
        plant["ac_limit_kw"] = 3600.0
        assert TestClient(api_main.app).get("/v1/plants/p1/toplayici?gun=2026-09-07&fmt=csv&adim=60").headers["X-PVQ-Kirpma"] == "0"
    finally:
        api_main.app.dependency_overrides.clear()
