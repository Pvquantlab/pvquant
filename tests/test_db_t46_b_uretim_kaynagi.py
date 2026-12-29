"""T4.6 B (B3) — üretim kaynağının tutarlılığı. Gerçek TimescaleDB, gerçek okuma yolu (PROGRAM_DF_SQL, sayac_oku), gerçek hesap çekirdekleri.

Soru: santral ayarı «uzlaştırma girdisi = sayaç» iken döküm (dokum/_girdiler) sayaçla, simülasyon / DSG özeti / UEVÇB KÜPST özeti / finansal etkinin
DSG satırı hangi üretimle hesaplıyor? Beklenen: her santral KENDİ ayarıyla (uretim_secimi); açık seçim (dokum(..., uretim=...)) önceliğini korur.

Kurulum (sentetik, tek kiracı, sabit takvim 18–21 Aralık 2026 İstanbul; her test çalışması kendi kiracısını kurar ve siler):
- A GES, B GES: lisanslı serbest, aynı DSG beyanı; U1 GES, U2 GES: dağıtıma bağlı lisanssız, aynı UEVÇB. Her çiftte BİR santral sayaç ayarlı;
  hangisi olduğu `sira` ile değişir (sayaç ayarlı santral ada göre ilk ↔ son) — iki sırada da aynı beklentiler.
- 03_Kontroller/uretim.csv örneği sayaç ayarlı santrallerde birebir: 21.12 10:00/11:00/12:00 SCADA 100/200/300 kW; sayaç 0 kWh (ölçülmüş), satır yok,
  250 kWh (tahmini). SCADA toplamı 600, sayaç modunda 0 + 200 + 250 = 450 kWh.
- Ayrıca: veriş değeri boş sayaç satırı (SCADA kalır), SCADA'sı olmayan saatte sayaç satırı (saat eklenmez), gece çekişi (UEÇM).
Beklenen sonuçlar ürünün okuma yolundan DEĞİL, fikstür serilerinden kurulan bağımsız çerçeveden ve saf çekirdeklerden (hesapla_df, dsg_hesapla_df,
portfoy_kupst_saatlik) üretilir. Fiyat tablosu ortak (kiracısız) olduğundan fiyat monkeypatch ile sabitlenir. Ağ yok.
"""
from __future__ import annotations

import json
import uuid
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.ext.turkiye import dengesizlik as d
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe
from pvquant.services import istek_onbellegi as io_
from pvquant.services import piyasa_service

TZ = "Europe/Istanbul"
IZGARA = pd.date_range(pd.Timestamp("2026-12-18", tz=TZ), pd.Timestamp("2026-12-22", tz=TZ), freq="h", inclusive="left").tz_convert("UTC")   # 96 saat


def _ts(gun: str, saat: int) -> pd.Timestamp:
    return pd.Timestamp(f"{gun} {saat:02d}:00", tz=TZ).tz_convert("UTC")


UC_SAAT = [_ts("2026-12-21", 10), _ts("2026-12-21", 11), _ts("2026-12-21", 12)]   # uretim.csv
UC_SCADA = [100.0, 200.0, 300.0]
BOS_VERIS = _ts("2026-12-19", 13)       # sayaç satırı var, veriş değeri boş → SCADA kalır
SCADA_YOK = _ts("2026-12-19", 9)        # hiçbir santralde SCADA satırı yok; sayaç ayarlı santralde sayaç satırı VAR → saat eklenmez
CEKIS_SAAT = [_ts("2026-12-20", 2), _ts("2026-12-20", 3)]   # gece: veriş 0, çekiş 5 kWh
SAYAC_CARPAN = 0.4                      # sayaç verişi = SCADA × 0,4 (kaynak farkı sonuçta açıkça görünsün)
TANIM = [   # ad, segment, SCADA çarpanı (programa göre), katılımcı kodu
    ("A GES", "lisansli_serbest", 1.10, "K-A"), ("B GES", "lisansli_serbest", 0.90, "K-B"),
    ("U1 GES", "lisanssiz_dagitim", 1.05, None), ("U2 GES", "lisanssiz_dagitim", 0.95, None)]


def _p50_kw(idx) -> np.ndarray:
    h = idx.tz_convert(TZ).hour.values
    return 850.0 * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None)


def _fiyat(index, *a, **k) -> pd.DataFrame:
    """Sabit, saat paritesine bağlı fiyat: çift UTC saatinde açık (SMF 2200), tekte fazla (SMF 1800); PTF 2000."""
    idx = pd.DatetimeIndex(index)
    cift = (idx.hour % 2 == 0)
    return pd.DataFrame({"ptf": 2000.0, "smf": np.where(cift, 2200.0, 1800.0), "yon": np.where(cift, "acik", "fazla"), "kaynak": "epias"}, index=idx)


def _kur(sira: str) -> dict:
    tid = str(uuid.uuid4()); santraller = {}
    sayac_adlari = {"A GES", "U1 GES"} if sira == "sayac_ilk" else {"B GES", "U2 GES"}
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 't46-b', 'active')"), {"t": tid})
        for ad, seg, carpan, kod in TANIM:
            pid = str(uuid.uuid4()); sayacli = ad in sayac_adlari
            pj = {"segment": seg}
            if sayacli:
                pj["uzlastirma_girdi"] = "sayac"
            if kod:
                pj["piyasa_katilimcisi"] = kod; pj["dsg_kodu"] = "DSG-T46"
            if seg == "lisanssiz_dagitim":
                pj["uevcb"] = "UEVCB-T46"
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, :ad, 1000, 37.0, 32.0, :tz, CAST(:pj AS jsonb))"),
                      {"p": pid, "t": tid, "ad": ad, "tz": TZ, "pj": json.dumps(pj)})
            p50 = pd.Series(_p50_kw(IZGARA), index=IZGARA)
            scada = p50 * carpan
            for t, v in zip(UC_SAAT, UC_SCADA, strict=True):
                scada[t] = v
            scada = scada.drop(SCADA_YOK)
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                      [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "kw": float(v)} for t, v in scada.items()])
            for g in pd.DatetimeIndex(IZGARA.tz_convert(TZ).normalize().unique()):   # her teslim günü için bir gün önce 10:00 TSİ koşusu (15:30 kesiminden önce)
                ra = (g - pd.Timedelta(days=1) + pd.Timedelta(hours=10)).tz_convert("UTC")
                rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) "
                                     "VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"), {"t": tid, "p": pid, "ra": ra.to_pydatetime()}).scalar()
                m = (IZGARA >= g.tz_convert("UTC")) & (IZGARA < (g + pd.Timedelta(days=1)).tz_convert("UTC"))
                s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :a, :b, :c)"),
                          [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "a": float(a), "b": float(a * 0.8), "c": float(a * 1.2)} for t, a in p50[m].items()])
            sayac = None
            if sayacli:
                sayac = pd.DataFrame({"veris": (p50 * carpan * SAYAC_CARPAN), "cekis": np.nan, "nitelik": "olculmus"}, index=IZGARA).astype({"nitelik": object})
                sayac.loc[UC_SAAT[0], ["veris", "nitelik"]] = [0.0, "olculmus"]          # gerçek sıfır ölçüm
                sayac = sayac.drop(UC_SAAT[1])                                            # sayaç satırı yok
                sayac.loc[UC_SAAT[2], ["veris", "nitelik"]] = [250.0, "tahmini"]
                sayac.loc[BOS_VERIS, ["veris", "nitelik"]] = [np.nan, "yok"]
                sayac.loc[SCADA_YOK, "veris"] = 123.0
                for t in CEKIS_SAAT:
                    sayac.loc[t, ["veris", "cekis"]] = [0.0, 5.0]
                s.execute(text("INSERT INTO sayac_saatlik(tenant_id, plant_id, ts_utc, kaynak, veris_kwh, cekis_kwh, nitelik) VALUES(:t, :p, :ts, 'osos', :v, :c, :n)"),
                          [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "v": (None if pd.isna(r.veris) else float(r.veris)),
                            "c": (None if pd.isna(r.cekis) else float(r.cekis)), "n": r.nitelik} for t, r in sayac.iterrows()])
            santraller[ad] = {"id": pid, "ad": ad, "segment": seg, "sayacli": sayacli, "pj": pj, "p50": p50, "scada": scada, "sayac": sayac,
                              "satir": {"id": pid, "name": ad, "capacity_kwp": 1000.0, "tz": TZ, "params_json": pj}}
    return {"tid": tid, "sira": sira, "pl": santraller}


def _sil(tid: str) -> None:
    api_main.app.dependency_overrides.clear()
    with bakim_baglami() as s:
        for t in ("sayac_revizyon", "sayac_saatlik", "sayac_yukleme", "denetim_izi", "forecast_values", "forecast_runs", "scada_hourly", "plants"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id = CAST(:t AS uuid)"), {"t": tid})
        s.execute(text("DELETE FROM tenants WHERE id = CAST(:t AS uuid)"), {"t": tid})


@pytest.fixture(scope="module", params=["sayac_ilk", "sayac_son"])
def ortam(request):
    o = _kur(request.param)
    yield o
    _sil(o["tid"])


@pytest.fixture(autouse=True)
def _sabit_fiyat(monkeypatch):
    monkeypatch.setattr(piyasa_service, "fiyatlar", _fiyat)


def _beklenen_df(p: dict, uretim: str) -> pd.DataFrame:
    """Fikstür serilerinden bağımsız program çerçevesi (ürünün program_df'i çağrılmaz): SCADA saat kümesi; sayaç modunda veriş değeri DOLU saatlerde sayaç."""
    scada = p["scada"]; ts = scada.index
    df = pd.DataFrame({"ts_utc": ts, "gercek_kw": scada.values.astype(float), "kgup_kw": p["p50"].reindex(ts).values.astype(float),
                       "naif_kw": scada.reindex(ts - pd.Timedelta(hours=24)).values.astype(float), "uretim_kaynak": "scada", "cekis_kw": np.nan})
    if uretim == "sayac" and p["sayac"] is not None:
        sy = p["sayac"].reindex(ts); var = sy["veris"].notna().values
        df.loc[var, "gercek_kw"] = sy["veris"].values[var].astype(float)
        df.loc[var, "uretim_kaynak"] = np.where(sy["nitelik"].values[var] == "tahmini", "sayac_tahmini", "sayac_olculmus")
        df.loc[var, "cekis_kw"] = sy["cekis"].values[var].astype(float)
    return df


def _secim(p: dict) -> str:
    return "sayac" if p["sayacli"] else "scada"


def _mwh(df: pd.DataFrame) -> float:
    return float(df["gercek_kw"].sum()) / 1000.0


def _cift(ortam, a: str, b: str):
    """(sayaç ayarlı, SCADA ayarlı) santral — çiftin hangisi sayaçlı ise."""
    pa, pb = ortam["pl"][a], ortam["pl"][b]
    return (pa, pb) if pa["sayacli"] else (pb, pa)


def _aylar_esit(a: list, b: list) -> None:
    assert json.loads(json.dumps(a, default=str)) == json.loads(json.dumps(b, default=str))


# ---------------------------------------------------------------- program_df: uretim.csv ve saat kümesi (gerçek DB) ----
def test_program_df_uc_saat_ornegi_ve_saat_kumesi(ortam):
    sayacli, _ = _cift(ortam, "A GES", "B GES")
    sc = ds.program_df(ortam["tid"], sayacli["id"], 30, "scada").set_index("ts_utc")
    sy = ds.program_df(ortam["tid"], sayacli["id"], 30, "sayac").set_index("ts_utc")
    assert list(sc.loc[UC_SAAT, "gercek_kw"]) == [100.0, 200.0, 300.0] and sc.loc[UC_SAAT, "gercek_kw"].sum() == 600.0
    assert list(sy.loc[UC_SAAT, "gercek_kw"]) == [0.0, 200.0, 250.0] and sy.loc[UC_SAAT, "gercek_kw"].sum() == 450.0
    assert list(sy.loc[UC_SAAT, "uretim_kaynak"]) == ["sayac_olculmus", "scada", "sayac_tahmini"]
    assert set(sc["uretim_kaynak"]) == {"scada"}
    # veriş değeri boş sayaç satırı: SCADA kalır, sayısal sıfıra dönmez
    assert sy.loc[BOS_VERIS, "uretim_kaynak"] == "scada" and sy.loc[BOS_VERIS, "gercek_kw"] == pytest.approx(float(sayacli["scada"][BOS_VERIS])) and sy.loc[BOS_VERIS, "gercek_kw"] > 0
    # SCADA'sı olmayan saat sayaçla eklenmez; saat kümesi iki modda aynı
    assert SCADA_YOK not in sy.index and list(sy.index) == list(sc.index) == list(sayacli["scada"].index) and len(sy) == 95
    # çekiş yalnız sayaç modunda ve yalnız sayaç satırından
    assert list(sy.loc[CEKIS_SAAT, "cekis_kw"]) == [5.0, 5.0] and int(sy["cekis_kw"].notna().sum()) == 2 and sc["cekis_kw"].isna().all()
    b = _beklenen_df(sayacli, "sayac").set_index("ts_utc")
    for kol in ("gercek_kw", "kgup_kw", "naif_kw", "cekis_kw"):
        np.testing.assert_allclose(sy[kol].astype(float).values, b[kol].astype(float).values, rtol=0, atol=1e-9, equal_nan=True)
    assert list(sy["uretim_kaynak"]) == list(b["uretim_kaynak"])


# ---------------------------------------------------------------- simülasyon ----
def _sim_referans(p: dict, uretim: str) -> dict:
    df = _beklenen_df(p, uretim)
    return ds.hesapla_df(df, _fiyat(pd.DatetimeIndex(df["ts_utc"])), ds.katsayilar(p["pj"]), segment=p["segment"], ariza_sayisi=0, luy_istisna=False,
                         bildirilen_mwh=pd.Series(dtype=float), pozisyon=ds.pozisyon_ayari(p["pj"]), risk_katsayisi=None)


SIM_TOPLAM = ("pvquant_tl", "kupst_tl", "dengesizlik_tl", "edt_neg_tl", "edt_poz_tl", "edta_tl", "edtb_tl")


def test_simulasyon_sayac_ayarli_santralde_sayacla_hesaplar(ortam):
    sayacli, _ = _cift(ortam, "A GES", "B GES")
    sim = ds.simulasyon(ortam["tid"], sayacli["satir"], gun=30)
    ref = _sim_referans(sayacli, "sayac"); ref_scada = _sim_referans(sayacli, "scada")
    beklenen_mwh = _mwh(_beklenen_df(sayacli, "sayac")); scada_mwh = _mwh(_beklenen_df(sayacli, "scada"))
    assert scada_mwh - beklenen_mwh > 5.0                                   # iki kaynak bu fikstürde açıkça ayrışır
    assert sum(a["uretim_mwh"] for a in sim["aylar"]) == pytest.approx(beklenen_mwh, abs=0.06)
    _aylar_esit(sim["aylar"], ref["aylar"])
    assert {k: sim["toplam"][k] for k in SIM_TOPLAM} == {k: ref["toplam"][k] for k in SIM_TOPLAM}
    assert {k: sim["toplam"][k] for k in SIM_TOPLAM} != {k: ref_scada["toplam"][k] for k in SIM_TOPLAM}
    # döküm ile aynı girdi, aynı özet (dokum ve _girdiler zaten santral ayarını okuyordu)
    _, oz = ds.dokum(ortam["tid"], sayacli["satir"], gun=30)
    _aylar_esit(sim["aylar"], oz["aylar"])
    assert {k: sim["toplam"][k] for k in SIM_TOPLAM} == {k: oz["toplam"][k] for k in SIM_TOPLAM}
    # kaynak künyesi: 95 saat = 92 ölçülmüş + 1 tahmini + 2 SCADA (sayaç satırı olmayan saat, veriş değeri boş saat) → sayım dökümle aynı
    assert sim["uretim_kaynak"] == oz["uretim_kaynak"]
    assert sim["uretim_kaynak"]["secim"] == "sayac" and sim["uretim_kaynak"]["sayac_tahmini_saat"] == 1 and sim["uretim_kaynak"]["scada_saat"] == 2
    assert sim["uretim_kaynak"]["sayac_olculmus_saat"] == 92
    # çekiş (UEÇM) korunur: sayaç satırından iki saat
    assert sim["program"]["uecm_saat"] == oz["program"]["uecm_saat"] == 2


def test_simulasyon_scada_ayarli_santral_degismez(ortam):
    _, scadali = _cift(ortam, "A GES", "B GES")
    sim = ds.simulasyon(ortam["tid"], scadali["satir"], gun=30)
    ref = _sim_referans(scadali, "scada")
    _aylar_esit(sim["aylar"], ref["aylar"])
    assert {k: sim["toplam"][k] for k in SIM_TOPLAM} == {k: ref["toplam"][k] for k in SIM_TOPLAM}
    assert sum(a["uretim_mwh"] for a in sim["aylar"]) == pytest.approx(_mwh(_beklenen_df(scadali, "scada")), abs=0.06)
    assert sim["program"]["uecm_saat"] == 0
    assert sim.get("uretim_kaynak", {"secim": "scada"})["secim"] == "scada"


def test_acik_secim_onceligi_korunur(ortam):
    """dokum/_girdiler: açık `uretim` santral ayarını ezer (mevcut davranış). Geçersiz açık değer santral ayarına düşer."""
    sayacli, scadali = _cift(ortam, "A GES", "B GES")
    _, oz_s = ds.dokum(ortam["tid"], sayacli["satir"], gun=30, uretim="scada")
    assert oz_s["uretim_kaynak"]["secim"] == "scada" and sum(a["uretim_mwh"] for a in oz_s["aylar"]) == pytest.approx(_mwh(_beklenen_df(sayacli, "scada")), abs=0.06)
    _, oz_y = ds.dokum(ortam["tid"], scadali["satir"], gun=30, uretim="sayac")   # sayaç satırı olmayan santralde açık «sayaç»: bütün saatler SCADA, sıfır uydurulmaz
    assert oz_y["uretim_kaynak"]["secim"] == "sayac" and oz_y["uretim_kaynak"]["scada_saat"] == 95 and oz_y["uretim_kaynak"]["sayac_olculmus_saat"] == 0
    assert sum(a["uretim_mwh"] for a in oz_y["aylar"]) == pytest.approx(_mwh(_beklenen_df(scadali, "scada")), abs=0.06)
    g = ds._girdiler(ortam["tid"], sayacli["satir"], 30, "gecersiz")
    assert g["uretim"] == "sayac"
    assert ds.uretim_secimi({"uzlastirma_girdi": "baska"}) == "scada" and ds.uretim_secimi({}) == "scada" and ds.uretim_secimi(None) == "scada"


# ---------------------------------------------------------------- DSG özeti: nihai dağıtım ----
def _dsg_referans(ortam, mod) -> dict:
    """mod(p) → o santralin üretim kaynağı. Saf çekirdek (katilimci_birlestir + dsg_hesapla_df) bağımsız çerçevelerle."""
    pl = [ortam["pl"]["A GES"], ortam["pl"]["B GES"]]
    programlar = {p["ad"]: _beklenen_df(p, mod(p)) for p in pl}
    idx = pd.DatetimeIndex([], tz="UTC")
    for df in programlar.values():
        idx = idx.union(pd.DatetimeIndex(df["ts_utc"]))
    kb = ds.katilimci_birlestir(programlar, {p["ad"]: p["pj"]["piyasa_katilimcisi"] for p in pl}, {p["ad"]: None for p in pl},
                                {p["ad"]: p["segment"] for p in pl}, {p["ad"]: 0 for p in pl}, {p["ad"]: False for p in pl})
    return ds.dsg_hesapla_df(kb["programlar"], _fiyat(idx), segmentler=kb["segmentler"], ariza_sayilari=kb["ariza"], dagitim_anahtari="sapma",
                             luy_istisnalar=kb["luy"], pozisyonlar=kb["pozisyonlar"])


DSG_ALAN = ("santral", "n_saat", "ayri_tl", "net_tl", "kazanc_tl", "edt_tek_tl", "edt_dsg_tl", "edt_grup_tl", "edt_bireysel_tl", "netlesme_farki_tl", "kupst_uye_tl",
            "uretim_mwh", "sapma_net_mwh", "sapma_ayri_mwh", "santral_tl", "uyeler")


def test_dsg_ozet_karma_kaynakta_her_santral_kendi_kaynagiyla(ortam):
    sayacli, scadali = _cift(ortam, "A GES", "B GES")
    o = ds.dsg_ozet(ortam["tid"], gun=30)
    ref = _dsg_referans(ortam, _secim); ref_hep_scada = _dsg_referans(ortam, lambda p: "scada")
    assert o["grup"] == "DSG-T46" and o["santral"] == 2 and o["n_saat"] == 95
    beklenen = _mwh(_beklenen_df(sayacli, "sayac")) + _mwh(_beklenen_df(scadali, "scada"))
    assert o["uretim_mwh"] == pytest.approx(beklenen, abs=0.06)             # fiilî uzlaştırma girdisi: sayaçlı üye sayaçtan, diğeri SCADA'dan
    for k in DSG_ALAN:                                                      # nihai dağıtım: üye payları, EDT, KÜPST, netleşme
        assert json.loads(json.dumps(o[k], default=str)) == json.loads(json.dumps(ref[k], default=str)), k
    assert o["uyeler"] != ref_hep_scada["uyeler"] and o["uretim_mwh"] != ref_hep_scada["uretim_mwh"]
    # program künyesi: hangi üyenin hangi kaynakla girdiği görünür
    ps = o["program"]["santral"]
    assert ps[sayacli["ad"]]["uretim"] == "sayac" and ps[sayacli["ad"]]["sayac_saat"] == 93   # 95 saat − sayaç satırı olmayan saat − veriş değeri boş saat
    assert ps[scadali["ad"]]["uretim"] == "scada" and ps[scadali["ad"]]["sayac_saat"] == 0


# ---------------------------------------------------------------- UEVÇB KÜPST özeti ----
def _kupst_referans(ortam, mod) -> dict:
    pl = [ortam["pl"]["U1 GES"], ortam["pl"]["U2 GES"]]
    K, G = {}, {}
    idx = pd.DatetimeIndex([], tz="UTC")
    for p in pl:
        x = _beklenen_df(p, mod(p)).dropna(subset=["gercek_kw", "kgup_kw"]).set_index("ts_utc")
        K[p["ad"]] = x["kgup_kw"].astype(float) / 1000.0; G[p["ad"]] = x["gercek_kw"].astype(float) / 1000.0
        idx = idx.union(x.index)
    f = _fiyat(idx)
    r = d.portfoy_kupst_saatlik(K, G, f["ptf"].astype(float), f["smf"].astype(float), uevcb={p["ad"]: "UEVCB-T46" for p in pl},
                                kurulu_guc={p["ad"]: 1.0 for p in pl}, dagitim_anahtari="sapma")
    g = r["uevcbler"]["UEVCB-T46"]; sa = g["saatlik"]; ok = sa["durum"].eq("ok")
    return {"kupst_tl": round(float(sa.loc[ok, "kupst"].sum()), 0), "uretim_mwh": round(float(sa["gerceklesen"].sum()), 1),
            "uyeler": {ad: {"kupst_tl": round(float(v.loc[ok, "kupst"].sum()), 0), "uretim_mwh": round(float(v["gerceklesen"].sum()), 1),
                            "sapma_mwh": round(float(v["sapma"].abs().sum()), 1)} for ad, v in g["uyeler"].items()}}


def test_portfoy_kupst_karma_kaynakta_her_santral_kendi_kaynagiyla(ortam):
    sayacli, scadali = _cift(ortam, "U1 GES", "U2 GES")
    o = ds.portfoy_kupst_ozet(ortam["tid"], gun=30)
    ref = _kupst_referans(ortam, _secim); ref_hep_scada = _kupst_referans(ortam, lambda p: "scada")
    assert o["santral"] == 2 and len(o["uevcbler"]) == 1
    u = o["uevcbler"][0]
    assert u["kod"] == "UEVCB-T46" and u["n_saat"] == 95
    assert u["uretim_mwh"] == ref["uretim_mwh"] == pytest.approx(_mwh(_beklenen_df(sayacli, "sayac")) + _mwh(_beklenen_df(scadali, "scada")), abs=0.06)
    assert u["kupst_tl"] == ref["kupst_tl"] and o["kupst_toplam_tl"] == ref["kupst_tl"]
    for ad, v in ref["uyeler"].items():
        assert {k: u["uyeler"][ad][k] for k in v} == v, ad
    # bu fikstürde kaynak sonucu değiştirir: sayaçla birim toleransı daha fazla saatte aşılır (hepsi SCADA 50 TL; sayaçla sıraya göre 113 ya da 85 TL)
    assert ref_hep_scada["kupst_tl"] == 50.0 and ref["kupst_tl"] == {"sayac_ilk": 113.0, "sayac_son": 85.0}[ortam["sira"]] and u["uretim_mwh"] != ref_hep_scada["uretim_mwh"]
    ps = o["program"]["santral"]
    assert ps[sayacli["ad"]]["uretim"] == "sayac" and ps[sayacli["ad"]]["sayac_saat"] == 93 and ps[scadali["ad"]]["uretim"] == "scada"


# ---------------------------------------------------------------- finansal etkinin DSG satırı ----
def test_finansal_etki_dsg_satiri_dsg_ozetiyle_ayni_kaynak(ortam):
    """Santralin finansal etki sayfasındaki DSG satırı (fe._dsg_donem) grup üyelerini okurken aynı kuralı kullanır: santralin kendisi bu hesabın
    üretim seçimiyle (g["uretim"]), diğer üyeler kendi ayarlarıyla. Aksi halde DSG ekranı ile finans ekranı aynı grubu farklı üretimle hesaplar."""
    for ad in ("A GES", "B GES"):
        p = ortam["pl"][ad]
        dn = fe.donem(p["satir"], "2026-12", bugun=date(2026, 12, 31))
        g = fe.girdiler(ortam["tid"], p["satir"], dn)
        assert g["uretim"] == _secim(p)
        r = fe._dsg_donem(ortam["tid"], p["satir"], g)
        ref = _dsg_referans(ortam, _secim)
        assert "neden" not in r and r["grup"] == "DSG-T46" and r["n_saat"] == 95
        assert json.loads(json.dumps(r["uye"], default=str)) == json.loads(json.dumps(ref["uyeler"][ad], default=str)), ad
        assert r["grup_toplam"]["edt_dsg_tl"] == ref["edt_dsg_tl"] and r["grup_toplam"]["kupst_uye_tl"] == ref["kupst_uye_tl"]
    # açık seçim önceliği: sayaç ayarlı santral için bu hesapta «scada» istenirse santralin kendisi SCADA, diğer üye kendi ayarıyla
    sayacli, _ = _cift(ortam, "A GES", "B GES")
    g = fe.girdiler(ortam["tid"], sayacli["satir"], fe.donem(sayacli["satir"], "2026-12", bugun=date(2026, 12, 31)), "scada")
    r = fe._dsg_donem(ortam["tid"], sayacli["satir"], g)
    ref = _dsg_referans(ortam, lambda p: "scada")
    assert json.loads(json.dumps(r["uye"], default=str)) == json.loads(json.dumps(ref["uyeler"][sayacli["ad"]], default=str))


# ---------------------------------------------------------------- çağrı sırası ve istek önbelleği (D10) ----
@pytest.mark.parametrize("ters", [False, True])
def test_cagri_sirasi_ve_istek_onbellegi_kaynaklari_karistirmaz(ortam, ters):
    sayacli, scadali = _cift(ortam, "A GES", "B GES")
    tid = ortam["tid"]
    sim0 = ds.simulasyon(tid, sayacli["satir"], gun=30); dsg0 = ds.dsg_ozet(tid, gun=30)
    _, dk_scada0 = ds.dokum(tid, sayacli["satir"], gun=30, uretim="scada"); _, dk0 = ds.dokum(tid, sayacli["satir"], gun=30)
    adimlar = [("scada_df", lambda: ds.program_df(tid, sayacli["id"], 30, "scada")), ("sayac_df", lambda: ds.program_df(tid, sayacli["id"], 30, "sayac")),
               ("dk_scada", lambda: ds.dokum(tid, sayacli["satir"], gun=30, uretim="scada")[1]), ("sim", lambda: ds.simulasyon(tid, sayacli["satir"], gun=30)),
               ("dsg", lambda: ds.dsg_ozet(tid, gun=30)), ("dk", lambda: ds.dokum(tid, sayacli["satir"], gun=30)[1]),
               ("sim_diger", lambda: ds.simulasyon(tid, scadali["satir"], gun=30))]
    if ters:
        adimlar = adimlar[::-1]
    with io_.kapsam():   # tek istek kapsamı: program_df anahtarı üretim kaynağını taşır; iki kaynak birbirinin sonucunu almaz
        s = {ad: f() for ad, f in adimlar}
        s2 = {ad: f() for ad, f in adimlar}   # aynı kapsamda ikinci tur (isabet) da aynı
    for tur in (s, s2):
        assert tur["scada_df"]["gercek_kw"].sum() == pytest.approx(_mwh(_beklenen_df(sayacli, "scada")) * 1000.0)
        assert tur["sayac_df"]["gercek_kw"].sum() == pytest.approx(_mwh(_beklenen_df(sayacli, "sayac")) * 1000.0)
        _aylar_esit(tur["sim"]["aylar"], sim0["aylar"]); _aylar_esit(tur["dk_scada"]["aylar"], dk_scada0["aylar"]); _aylar_esit(tur["dk"]["aylar"], dk0["aylar"])
        assert tur["dsg"]["uyeler"] == dsg0["uyeler"] and tur["dsg"]["uretim_mwh"] == dsg0["uretim_mwh"]
        _aylar_esit(tur["sim_diger"]["aylar"], _sim_referans(scadali, "scada")["aylar"])


# ---------------------------------------------------------------- KGÜP önceliği ----
def test_bildirilen_kgup_onceligi_iki_kaynakta_korunur(ortam, monkeypatch):
    """Müşterinin bildirdiği KGÜP (varsa) önerinin önündedir; üretim kaynağı seçimi programı değiştirmez. Bildirim okuması CURRENT_DATE'e bağlı
    olduğundan (sabit takvimle çakışmasın diye) seri burada verilir; program_bildirilenle ve çekirdek gerçektir."""
    sayacli, scadali = _cift(ortam, "A GES", "B GES")
    gun_idx = pd.date_range(pd.Timestamp("2026-12-20", tz=TZ), periods=24, freq="h").tz_convert("UTC")
    bil = pd.Series(0.30, index=gun_idx)

    def _bil(tenant_id, plant_id, params_json=None, gun=90):
        return bil.copy() if str(plant_id) == sayacli["id"] else pd.Series(dtype=float)
    monkeypatch.setattr(ds, "bildirilen_serisi", _bil)
    sim = ds.simulasyon(ortam["tid"], sayacli["satir"], gun=30)
    assert sim["program"]["bildirilen_saat"] == 24 and sim["program"]["oneri_saat"] == 95 - 24
    df = _beklenen_df(sayacli, "sayac")
    ref = ds.hesapla_df(df, _fiyat(pd.DatetimeIndex(df["ts_utc"])), ds.katsayilar(sayacli["pj"]), segment=sayacli["segment"], ariza_sayisi=0, luy_istisna=False,
                        bildirilen_mwh=bil, pozisyon=ds.pozisyon_ayari(sayacli["pj"]), risk_katsayisi=None)
    _aylar_esit(sim["aylar"], ref["aylar"])
    o = ds.dsg_ozet(ortam["tid"], gun=30)
    ps = o["program"]["santral"]
    assert ps[sayacli["ad"]]["bildirilen_saat"] == 24 and ps[sayacli["ad"]]["oneri_saat"] == 71 and ps[scadali["ad"]]["bildirilen_saat"] == 0
    assert o["program"]["bildirilen_saat"] == 24
    # DSG programı: bildirilen saatlerde 0,30 MWh, gerçekleşen sayaçtan → referans çekirdekle aynı üye sonucu
    prog = {}
    for p in (ortam["pl"]["A GES"], ortam["pl"]["B GES"]):
        x = _beklenen_df(p, _secim(p))
        if p is sayacli:
            m = pd.DatetimeIndex(x["ts_utc"]).isin(gun_idx); x.loc[m, "kgup_kw"] = 300.0
        prog[p["ad"]] = x
    idx = pd.DatetimeIndex(prog["A GES"]["ts_utc"]).union(pd.DatetimeIndex(prog["B GES"]["ts_utc"]))
    kb = ds.katilimci_birlestir(prog, {"A GES": "K-A", "B GES": "K-B"}, {"A GES": None, "B GES": None}, {"A GES": "lisansli_serbest", "B GES": "lisansli_serbest"},
                                {"A GES": 0, "B GES": 0}, {"A GES": False, "B GES": False})
    ref_dsg = ds.dsg_hesapla_df(kb["programlar"], _fiyat(idx), segmentler=kb["segmentler"], ariza_sayilari=kb["ariza"], dagitim_anahtari="sapma",
                                luy_istisnalar=kb["luy"], pozisyonlar=kb["pozisyonlar"])
    assert json.loads(json.dumps(o["uyeler"], default=str)) == json.loads(json.dumps(ref_dsg["uyeler"], default=str))


# ---------------------------------------------------------------- yeni ölçüm yazılmaz ----
def _tablo_ozeti(tid: str) -> dict:
    with tenant_baglami(tid) as s:
        return {t: tuple(s.execute(text(f"SELECT count(*), coalesce(md5(string_agg({kol}, '|' ORDER BY plant_id, ts_utc)), '') FROM {t}")).one())
                for t, kol in (("scada_hourly", "plant_id::text || ts_utc::text || power_kw::text || flag"),
                               ("sayac_saatlik", "plant_id::text || ts_utc::text || kaynak || coalesce(veris_kwh::text, 'NULL') || coalesce(cekis_kwh::text, 'NULL') || nitelik"))} | {
            t: int(s.execute(text(f"SELECT count(*) FROM {t}")).scalar()) for t in ("sayac_revizyon", "sayac_yukleme", "forecast_runs", "forecast_values")}


def test_hesap_yollari_olcum_yazmaz(ortam):
    once = _tablo_ozeti(ortam["tid"])
    for p in ortam["pl"].values():
        ds.simulasyon(ortam["tid"], p["satir"], gun=30); ds.dokum(ortam["tid"], p["satir"], gun=30)
    ds.dsg_ozet(ortam["tid"], gun=30); ds.portfoy_kupst_ozet(ortam["tid"], gun=30)
    assert _tablo_ozeti(ortam["tid"]) == once
    assert once["scada_hourly"][0] == 4 * 95 and once["sayac_saatlik"][0] == 2 * 95 and once["sayac_revizyon"] == 0


# ---------------------------------------------------------------- HTTP uçları ----
def test_http_uclari_ayni_sonucu_verir(ortam):
    sayacli, _ = _cift(ortam, "A GES", "B GES")
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "00000000-0000-4000-8000-0000000000b1", "tenant_id": ortam["tid"], "role": "editor", "exp": 0}   # Rapor Faz 0 (R4): tutar uçları Editör / Yönetici ister
    try:
        with TestClient(api_main.app) as c:
            r1 = c.get(f"/v1/plants/{sayacli['id']}/dengesizlik", params={"gun": 30}); r2 = c.get("/v1/portfoy/dsg", params={"gun": 30}); r3 = c.get("/v1/portfoy/kupst", params={"gun": 30})
    finally:
        api_main.app.dependency_overrides.clear()
    assert (r1.status_code, r2.status_code, r3.status_code) == (200, 200, 200)
    for r in (r1, r2, r3):   # katı JSON
        json.loads(r.text, parse_constant=lambda c: (_ for _ in ()).throw(AssertionError(c)))
    ref = _sim_referans(sayacli, "sayac")
    assert sum(a["uretim_mwh"] for a in r1.json()["aylar"]) == pytest.approx(sum(a["uretim_mwh"] for a in ref["aylar"]))
    assert r1.json()["toplam"]["dengesizlik_tl"] == ref["toplam"]["dengesizlik_tl"] and r1.json()["uretim_kaynak"]["secim"] == "sayac"
    assert r2.json()["uretim_mwh"] == _dsg_referans(ortam, _secim)["uretim_mwh"] and r2.json()["net_tl"] == _dsg_referans(ortam, _secim)["net_tl"]
    assert r3.json()["kupst_toplam_tl"] == _kupst_referans(ortam, _secim)["kupst_tl"]


# ---------------------------------------------------------------- iki kaynak da yokken uydurma yok ----
@pytest.fixture()
def eksik_ortam():
    """Üç sayaç ayarlı lisanslı santral: X hiç verisiz; Y yalnız sayaç satırı (SCADA yok); Z yalnız SCADA (sayaç satırı yok)."""
    tid = str(uuid.uuid4()); pl = {}
    idx = IZGARA[24:72]; p50 = pd.Series(_p50_kw(idx), index=idx)
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 't46-b-eksik', 'active')"), {"t": tid})
        for ad in ("X GES", "Y GES", "Z GES"):
            pid = str(uuid.uuid4()); pj = {"segment": "lisansli_serbest", "uzlastirma_girdi": "sayac"}
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, :ad, 1000, 37.0, 32.0, :tz, CAST(:pj AS jsonb))"),
                      {"p": pid, "t": tid, "ad": ad, "tz": TZ, "pj": json.dumps(pj)})
            if ad == "Y GES":
                s.execute(text("INSERT INTO sayac_saatlik(tenant_id, plant_id, ts_utc, kaynak, veris_kwh, nitelik) VALUES(:t, :p, :ts, 'osos', :v, 'olculmus')"),
                          [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "v": float(v)} for t, v in p50.items()])
            if ad == "Z GES":
                s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                          [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "kw": float(v)} for t, v in p50.items()])
                for g in pd.DatetimeIndex(idx.tz_convert(TZ).normalize().unique()):
                    ra = (g - pd.Timedelta(days=1) + pd.Timedelta(hours=10)).tz_convert("UTC")
                    rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) "
                                         "VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"), {"t": tid, "p": pid, "ra": ra.to_pydatetime()}).scalar()
                    m = (idx >= g.tz_convert("UTC")) & (idx < (g + pd.Timedelta(days=1)).tz_convert("UTC"))
                    s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :a, :a, :a)"),
                              [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "a": float(a * 0.9)} for t, a in p50[m].items()])
            pl[ad] = {"id": pid, "satir": {"id": pid, "name": ad, "capacity_kwp": 1000.0, "tz": TZ, "params_json": pj}}
    yield {"tid": tid, "pl": pl, "p50": p50}
    _sil(tid)


def test_iki_kaynak_da_yokken_olcum_uydurulmaz(eksik_ortam):
    tid, pl = eksik_ortam["tid"], eksik_ortam["pl"]
    for ad in ("X GES", "Y GES"):   # SCADA yok → saat kümesi boş; sayaç tek başına saat üretmez (mevcut kural), sıfırlı sonuç da üretilmez
        df = ds.program_df(tid, pl[ad]["id"], 30, "sayac")
        assert df.empty, ad
        sim = ds.simulasyon(tid, pl[ad]["satir"], gun=30)
        assert sim["gun_sayisi"] == 0 and sim["aylar"] == [] and not sim["toplam"], ad
        assert sim["uretim_kaynak"] == {"secim": "sayac", "etiket": ds.URETIM_SECENEKLERI["sayac"], "sayac_olculmus_saat": 0, "sayac_tahmini_saat": 0, "scada_saat": 0}
    z = ds.simulasyon(tid, pl["Z GES"]["satir"], gun=30)   # sayaç ayarlı ama sayaç satırı yok → bütün saatler SCADA; hiçbir saat sıfıra dönmez
    assert sum(a["uretim_mwh"] for a in z["aylar"]) == pytest.approx(float(eksik_ortam["p50"].sum()) / 1000.0, abs=0.06)
    assert z["uretim_kaynak"]["scada_saat"] == 48 and z["uretim_kaynak"]["sayac_olculmus_saat"] == 0 and z["uretim_kaynak"]["sayac_tahmini_saat"] == 0
    o = ds.dsg_ozet(tid, gun=30)
    assert o["santral"] == 1 and o["uretim_mwh"] == pytest.approx(float(eksik_ortam["p50"].sum()) / 1000.0, abs=0.06)   # yalnız Z; X ve Y için üretim uydurulmaz
    ps = o["program"]["santral"]
    assert ps["X GES"] == {"bildirilen_saat": 0, "oneri_saat": 0, "uretim": "sayac", "sayac_saat": 0}
    assert ps["Y GES"] == {"bildirilen_saat": 0, "oneri_saat": 0, "uretim": "sayac", "sayac_saat": 0}
    assert ps["Z GES"]["uretim"] == "sayac" and ps["Z GES"]["sayac_saat"] == 0 and ps["Z GES"]["oneri_saat"] == 48
