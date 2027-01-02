"""Paket 3 (F-10, F-24) — TimescaleDB testleri (gerçek SQL: program_df LEFT JOIN, bildirilen_serisi, fe.girdiler, öneri tamamlama, kayıt, dışa aktarma, API).

F-10 bölümü KANIT/D06_12/12_Birlestirme/F10_DB_kaniti/test_d03_f10_kgup_db_duzeltilmis_kurulum.py dosyasından alındı (kurulum aynen).
Yama öncesi kodda (bd8a37a4 + 01–14): arşiv boş ve arşiv kısmi durumları ile eski yol KIRMIZI (3 başarısız, 1 geçti); yamadan sonra 4 yeşil.
Fiyat tablosu ortak (kiracısız) olduğundan fiyatlar monkeypatch ile verilir. Tüm veri sentetiktir; her test kendi kiracısını kurar ve siler.

Beklenen (elle): açık 0,5 MWh × 2200 × 1,06 = 1166 TL/saat → 6 saat −6.996 TL; KÜPST 198 TL. Bu sayılar yalnız bu örneğe aittir.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from sqlalchemy import text

from pvquant.db import bakim_baglami, sistem_baglami
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe
from pvquant.services import kgup_arsiv_service as ka
from pvquant.services import piyasa_service

TZ = "Europe/Istanbul"
OLCUM_KW = [1000.0, 2000.0, 3000.0, 3000.0, 2000.0, 1000.0]
BILDIRIM_MWH = [1.5, 2.5, 3.5, 3.5, 2.5, 1.5]
SAAT_TSI = [9, 10, 11, 12, 13, 14]          # 06–11 UTC
EDT_TAM, KUPST_TAM = -6996.00, 198.00


def _gun():
    """Teslim günü: bugünden 3 gün önce (bildirilen_serisi CURRENT_DATE'e göre pencere açar; sabit tarih zamanla pencere dışına düşer)."""
    return (datetime.now(timezone.utc).astimezone(tz=__import__("zoneinfo").ZoneInfo(TZ)).date() - timedelta(days=3))


def _kgup_csv() -> bytes:
    """TPYS biçimi: «Saat,Miktar», saat HH:00, virgül ayraç, nokta ondalık (ext/turkiye/kgup.Sablon varsayılanı). 24 satır; bildirim yalnız 09–14 TSİ dolu."""
    satir = ["Saat,Miktar"]
    for h in range(24):
        v = BILDIRIM_MWH[SAAT_TSI.index(h)] if h in SAAT_TSI else 0
        satir.append(f"{h:02d}:00,{v}")
    return ("\n".join(satir) + "\n").encode("utf-8")


def _kur(arsiv_saatleri: list[int]):
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4()); gun = _gun()
    pj = '{"segment": "lisansli_serbest"}'
    with sistem_baglami() as s:
        s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'd03-f10', 'active')"), {"t": tid})
        s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, ac_limit_kw, lat, lon, tz, params_json) "
                       "VALUES(:p, :t, 'D03 GES', 5000, 4500, 37.0, 32.0, :tz, CAST(:pj AS jsonb))"), {"p": pid, "t": tid, "tz": TZ, "pj": pj})
        for h, kw in zip(SAAT_TSI, OLCUM_KW):
            ts = pd.Timestamp(f"{gun} {h:02d}:00", tz=TZ).tz_convert("UTC").to_pydatetime()
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                      {"t": tid, "p": pid, "ts": ts, "kw": kw})
        if arsiv_saatleri:   # bir gün önce 03:00 UTC koşusu (15:30 TSİ kesiminden önce → program kuralına uygun)
            ra = pd.Timestamp(f"{gun - timedelta(days=1)} 03:00", tz="UTC")   # D03 kabul notu: teslim gununden bir gun once 03:00 UTC dogrudan
            rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) "
                                 "VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"), {"t": tid, "p": pid, "ra": ra.to_pydatetime()}).scalar()
            for h in arsiv_saatleri:
                ts = pd.Timestamp(f"{gun} {h:02d}:00", tz=TZ).tz_convert("UTC").to_pydatetime()
                kw = BILDIRIM_MWH[SAAT_TSI.index(h)] * 1000.0
                s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :kw, :kw, :kw)"),
                          {"t": tid, "r": rid, "p": pid, "ts": ts, "kw": kw})
    ka.kaydet(tid, pid, {"gun": gun.isoformat(), "toplam_mwh": sum(BILDIRIM_MWH), "dosya_adi": "KGUP.csv"}, kaynak="musteri", dosya=_kgup_csv())
    plant = {"id": pid, "name": "D03 GES", "capacity_kwp": 5000.0, "lat": 37.0, "lon": 32.0, "tz": TZ, "params_json": {"segment": "lisansli_serbest"}, "archived": False}
    return tid, plant, gun


def _sil(tid, pid):
    with bakim_baglami() as s:
        for t in ("finansal_etki_sonuc", "kgup_surum", "forecast_values", "forecast_runs", "scada_hourly"):
            s.execute(text(f"DELETE FROM {t} WHERE tenant_id=:t"), {"t": tid})
        s.execute(text("DELETE FROM plants WHERE id=:p"), {"p": pid}); s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})


@pytest.fixture()
def sabit_fiyat(monkeypatch):
    def _f(index, itibariyle=None):
        idx = pd.DatetimeIndex(index)
        return pd.DataFrame({"ptf": 2000.0, "smf": 2200.0, "yon": "acik", "kaynak": "epias"}, index=idx)
    monkeypatch.setattr(piyasa_service, "fiyatlar", _f)


def _hesap(tid, plant, gun):
    g = fe.girdiler(tid, plant, fe.donem(plant, gun.isoformat()))
    u = fe.uretim_ozeti(tid, plant, None, girdi=g)
    pv, fo = fe.saatlik(g)
    uz = fe.uzlastirma_bilesenleri_saf(g["donem"], g["izgara"], pv, fo, ds.segment_bilgisi(plant["params_json"]), g["kat"], g["luy_istisna"])
    edt = next(b for b in uz["bilesenler"] if b["kod"] == "dengesizlik"); kupst = next(b for b in uz["bilesenler"] if b["kod"] == "kupst")
    return g, u, pv, edt, kupst


@pytest.mark.parametrize("arsiv_saatleri, ad", [([], "arsiv_bos"), ([9, 10], "arsiv_kismi"), (SAAT_TSI, "arsiv_tam")])
def test_db_f10_bildirilen_kgup_varken_edt_kapsami_oneriye_bagli_degil(arsiv_saatleri, ad, sabit_fiyat):
    tid, plant, gun = _kur(arsiv_saatleri)
    try:
        # ön koşul: sorgular beklenen girdiyi veriyor mu (testin kendisi yanlış kurulmuşsa burada durur)
        df = ds.program_df(tid, plant["id"], 30)
        assert len(df) == 6 and int(df["kgup_kw"].notna().sum()) == len(arsiv_saatleri), "program_df: öneri sayısı kurulan arşivle uyuşmuyor"
        bil = ds.bildirilen_serisi(tid, plant["id"], plant["params_json"], 30)
        assert len(bil) == 24 and float(bil.sum()) == pytest.approx(sum(BILDIRIM_MWH)), "bildirilen_serisi müşteri dosyasını okumadı"
        g, u, pv, edt, kupst = _hesap(tid, plant, gun)
        assert u["planlanan"]["bildirilen_saat"] == 24 and u["sapma"]["ortak_saat"] == 6
        # kabul
        assert edt["tutar_tl"] is not None, f"[{ad}] EDT boş: {edt['notlar']}"
        assert edt["kapsam_saat"] == 6, f"[{ad}] EDT {edt['kapsam_saat']} saatte hesaplandı; bildirim ve ölçüm 6 saatte var"
        assert edt["tutar_tl"] == pytest.approx(EDT_TAM, abs=0.01)
        assert kupst["tutar_tl"] == pytest.approx(-KUPST_TAM, abs=0.01)
    finally:
        _sil(tid, plant["id"])


def test_db_f10_eski_yol_dokum_girdisi(sabit_fiyat):
    """ds._girdiler yolu (saatlik döküm / simülasyon): arşiv tamamlama yok; bildirim yeterli olmalı. [bd8a37a4'te KIRMIZI beklenir]"""
    tid, plant, gun = _kur([])
    try:
        g = ds._girdiler(tid, plant, 30)
        pv, _, _, _ = ds.saatlik_hesap(g["df"], g["fiyat"], g["kat"], g["segment"], g["ariza_sayisi"], g["luy_istisna"], g["bildirilen_mwh"], g["pozisyon"])
        assert pv is not None and len(pv) == 6
        assert float(pv["edt_net"].sum()) == pytest.approx(EDT_TAM, abs=0.01) and float(pv["kupst"].sum()) == pytest.approx(KUPST_TAM, abs=0.01)
    finally:
        _sil(tid, plant["id"])


# ====================================================================================================================== F-24 (DB, kayıt, dışa aktarma, API)
def _yonlu_fiyat(monkeypatch, yonler):
    """yonler: 6 saatlik (09–14 TSİ) sistem yönü listesi; None = o saatte yön verisi yok. Dönemin diğer saatleri «acik»."""
    def _f(index, itibariyle=None):
        idx = pd.DatetimeIndex(index)
        yon = pd.Series("acik", index=idx, dtype=object)
        for ts in idx:
            h = ts.tz_convert(TZ).hour
            if h in SAAT_TSI:
                yon.loc[ts] = yonler[SAAT_TSI.index(h)]
        return pd.DataFrame({"ptf": 2000.0, "smf": 2200.0, "yon": yon.values, "kaynak": "epias"}, index=idx)
    monkeypatch.setattr(piyasa_service, "fiyatlar", _f)


def _kalem(liste, kod):
    return next(b for b in liste if b["kod"] == kod)


@pytest.mark.parametrize("yonler, ad, edt_tl, kapsam", [(["acik"] * 6, "tam", EDT_TAM, 6), (["acik", "acik", None, "acik", "acik", "acik"], "kismi", 5 * -1166.0, 5),
                                                       ([None] * 6, "eksik", None, 0)])
def test_db_f24_ozet_kayit_disa_aktarma_ve_api_ayni_kapsami_soyler(yonler, ad, edt_tl, kapsam, monkeypatch):
    """Tam (6/6), kısmi (5/6) ve eksik (0/6) EDT: ozet → kaydet → son → şablon raporu → JSON → Excel → API aynı tutarı, aynı kapsamı ve aynı kısmi
    işaretini verir. Arşiv (öneri) BOŞ kurulur: F-10 ile kesişim — bildirim tek başına yeterlidir."""
    import json
    from io import BytesIO

    from fastapi.testclient import TestClient
    from openpyxl import load_workbook
    from test_reporting import _sentetik_calibration, _sentetik_forecast

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    from pvquant.reporting import build_excel, build_json, from_results
    from pvquant.services import sablon_rapor_service as srs

    _yonlu_fiyat(monkeypatch, yonler)
    tid, plant, gun = _kur([])
    plant["params_json"] = {"segment": "lisansli_serbest", "tarife": {"tip": "ptf", "prim_oran": 0.0, "sabit_ek_tl_mwh": 0.0}}
    try:
        cikis: dict = {}
        o = fe.ozet(tid, plant, gun.isoformat(), girdi_cikisi=cikis)
        nakit = o["mercekler"]["nakit"]; edt = _kalem(nakit["bilesenler"], "dengesizlik"); kupst = _kalem(nakit["bilesenler"], "kupst"); gelir = _kalem(nakit["bilesenler"], "satis_geliri")
        # --- hesap
        assert o["uretim"]["sapma"]["ortak_saat"] == 6 and o["meta"]["fiyat"]["kapsam"]["edt_gereken"] == 6 and o["meta"]["fiyat"]["kapsam"]["edt_hesaplanan"] == kapsam
        assert edt["kapsam_saat"] == kapsam and edt["gereken_saat"] == 6 and edt["kismi"] is (ad == "kismi")
        assert (edt["tutar_tl"] is None) if edt_tl is None else edt["tutar_tl"] == pytest.approx(edt_tl, abs=0.01)
        assert kupst["tutar_tl"] == pytest.approx(-KUPST_TAM, abs=0.01) and kupst["kismi"] is False, "KÜPST üç durumda da 6 saatte hesaplanır"
        assert gelir["tutar_tl"] == pytest.approx(sum(BILDIRIM_MWH) * 2000.0, abs=0.01), "pozisyon × PTF geliri üç durumda da korunur"
        top = o["toplam"]
        assert top["kismi"] == (["dengesizlik"] if ad == "kismi" else []) and top["eksik"] == (["dengesizlik"] if ad == "eksik" else [])
        assert top["nitelik"] == ("hesaplanan" if ad == "tam" else "senaryo"), "kapsam eksikse gelir dahil toplam kesin sunulmaz"
        assert o["meta"]["hesap_durumu"] == "kismi"   # günün 24 saatinin 6'sı ölçülü: dönem düzeyinde zaten «kismi» (kalem düzeyi yukarıda ayrıca sınanır)
        # --- kayıt: yalnız ekleme; kayıtlı sonuç aynı alanları taşır
        sid = fe.kaydet(tid, o, plant["id"], girdi=cikis.get("g"))
        k = fe.son(tid, plant["id"], gun.isoformat(), plant=plant)
        assert k is not None and k["id"] == sid and k["kayitli"] is True
        k_edt = _kalem(k["mercekler"]["nakit"]["bilesenler"], "dengesizlik")
        assert (k_edt["tutar_tl"], k_edt["kapsam_saat"], k_edt["gereken_saat"], k_edt["kismi"]) == (edt["tutar_tl"], kapsam, 6, ad == "kismi")
        assert k["toplam"]["kismi"] == top["kismi"] and k["toplam"]["eksik"] == top["eksik"] and k["toplam"]["tutar_tl"] == top["tutar_tl"]
        assert _kalem(k["bilesenler"], "dengesizlik")["tutar_tl"] == edt["tutar_tl"]
        # --- dışa aktarma: şablon raporu (HTML/Markdown), JSON, Excel
        r = srs.finansal_etki(tid, plant, sonuc=o); md = r.markdown()
        assert ("kısmi: dengesizlik" in md) is (ad == "kismi") and ("hesaplanan, kısmi" in md) is (ad == "kismi")
        if ad == "eksik":
            assert "eksik: dengesizlik" in md
        ctx = from_results(_sentetik_forecast(), _sentetik_calibration(), plant_name="Test"); ctx.finansal = o
        fi = json.loads(build_json(ctx))["financial_impact"]
        j_edt = next(c for c in fi["components"] if c["code"] == "dengesizlik" and c["included_in_total"])
        assert j_edt["net_tl"] == edt["tutar_tl"] and j_edt["coverage_hours"] == kapsam and j_edt["required_hours"] == 6 and j_edt["partial"] is (ad == "kismi")
        assert j_edt["missing_hours"]["yon_eksik"] == 6 - kapsam and fi["total_partial"] == top["kismi"] and fi["total_missing"] == top["eksik"] and fi["total_net_tl"] == top["tutar_tl"]
        ws = load_workbook(BytesIO(build_excel(ctx)))["Financial-Impact"]
        satir = next(i for i in range(1, 80) if ws.cell(i, 2).value == "dengesizlik" and ws.cell(i, 7).value == "evet")
        baslik = next(i for i in range(1, 80) if ws.cell(i, 1).value == "bilesen")
        assert [ws.cell(baslik, j).value for j in (12, 13)] == ["gereken_saat", "kismi"]
        assert ws.cell(satir, 3).value == (None if edt_tl is None else pytest.approx(edt_tl, abs=0.01)), "hesaplanamayan EDT Excel'de BOŞ hücredir (0 değil)"
        assert ws.cell(satir, 8).value == kapsam and ws.cell(satir, 12).value == 6 and ws.cell(satir, 13).value == ("evet" if ad == "kismi" else "hayır")
        hucre = {ws.cell(i, 1).value: ws.cell(i, 2).value for i in range(1, 80)}
        assert (hucre["kismi"] or "") == ", ".join(top["kismi"]) and (hucre["eksik"] or "") == ", ".join(top["eksik"])
        # --- API: müşteri ucu aynı yanıtı verir
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": tid, "role": "editor", "exp": 0}   # Rapor Faz 0 (R4): finansal tutar uçları Editör / Yönetici ister
        try:
            y = TestClient(api_main.app).get(f"/v1/plants/{plant['id']}/finansal-etki?donem={gun.isoformat()}")
            assert y.status_code == 200, f"API {y.status_code}: {y.text[:200]}"
            a_edt = _kalem(y.json()["mercekler"]["nakit"]["bilesenler"], "dengesizlik")
            assert (a_edt["tutar_tl"], a_edt["kapsam_saat"], a_edt["gereken_saat"], a_edt["kismi"]) == (edt["tutar_tl"], kapsam, 6, ad == "kismi")
            assert y.json()["toplam"]["kismi"] == top["kismi"] and y.json()["toplam"]["eksik"] == top["eksik"] and y.json()["toplam"]["tutar_tl"] == top["tutar_tl"]
        finally:
            api_main.app.dependency_overrides.clear()
    finally:
        with bakim_baglami() as s:
            s.execute(text("DELETE FROM finansal_etki_girdi WHERE tenant_id=:t"), {"t": tid})
        _sil(tid, plant["id"])
