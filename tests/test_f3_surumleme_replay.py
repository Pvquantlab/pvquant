"""F3 (02.12.2026) — girdi paketi gidiş-dönüşü (saf), replay (DB: uyusuyor / yeniden_uretilemez / kayit_yok), sayaç revizyon günlüğü (yalnız ekleme),
ölçüm kaynağı etiketi (SCADA ↔ EPİAŞ çelişkisi), sicil dönem süzgeci, risk ucu kapısı (tahmin yoksa kalibre değil)."""
from __future__ import annotations

import uuid

import pytest
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import text
from test_portfoy_dsg_db_v2591 import dsg as _dsg

from pvquant.db import bakim_baglami, tenant_baglami
from pvquant.ext.platform import finans as fn
from pvquant.ext.turkiye.dengesizlik import Katsayilar
from pvquant.services import finansal_etki_service as fe
from pvquant.services import finansal_risk_service as fr
from pvquant.services import sayac_service

dsg = _dsg
BUGUN = date(2026, 9, 11)


def _sahte_girdi() -> dict:
    donem = fe.donem({"tz": "Europe/Istanbul"}, "2026-09-10", BUGUN)
    izgara = fn.saat_kumesi(donem)
    df = pd.DataFrame({"gercek_kw": np.linspace(0, 900, len(izgara)), "kgup_kw": np.linspace(0, 1000, len(izgara)), "naif_kw": np.nan, "uretim_kaynak": "scada",
                       "cekis_kw": np.nan, "program_tamamlanan": False}, index=izgara)
    df.loc[izgara[3], "gercek_kw"] = np.nan
    fiyat = pd.DataFrame({"ptf": 2650.0, "smf": 2700.0, "yon": "acik", "kaynak": "senaryo"}, index=izgara)
    return {"donem": donem, "izgara": izgara, "df": df, "bildirilen": pd.Series(1.0, index=izgara), "fiyat": fiyat, "pozisyon": {"kaynak": "program", "sabit_mwh": None},
            "uretim": "scada", "segment": "lisansli_serbest", "pj": {"segment": "lisansli_serbest"}, "kat": Katsayilar(kupst_n=None, kupst_tolerans=None, kupst_kgup_yukumlu=True),
            "ariza_sayisi": 0, "luy_istisna": False, "pencere_gun": 30, "itibariyle": None, "olcum_kunye": {"tablo": "scada_hourly", "saat": 23}, "program_sec": pd.DataFrame({"run_id": ["a", "b"]}),
            "program_sec_hata": None}


def test_girdi_paketi_gidis_donus_bit_bit():
    g = _sahte_girdi()
    pk = fe.girdi_paketi(g)
    g2 = fe.paket_cozumle(pk, {"tz": "Europe/Istanbul"})
    assert g2["df"].index.equals(g["izgara"]) and g2["df"]["gercek_kw"].isna().sum() == 1
    assert np.allclose(g2["df"]["kgup_kw"].values, g["df"]["kgup_kw"].values) and (g2["df"]["uretim_kaynak"] == "scada").all()
    assert g2["fiyat"]["ptf"].iloc[0] == 2650.0 and g2["fiyat"]["yon"].iloc[0] == "acik" and g2["kat"] == g["kat"]
    assert list(g2["program_sec"]["run_id"]) == ["a", "b"] and g2["donem"]["bas"] == g["donem"]["bas"]
    assert fe._seri_sha16(g2["df"]["gercek_kw"]) == fe._seri_sha16(g["df"]["gercek_kw"])


def test_db_replay_uyusuyor_ve_paketsiz_kayit(dsg):
    tid, tid2, _pid, _tp, _pl = dsg
    with tenant_baglami(tid) as s:
        plants = [dict(r._mapping) for r in s.execute(text("SELECT id, name, capacity_kwp, tz, lat, lon, params_json, archived FROM plants ORDER BY name"))]
    p0 = plants[0]; gc: dict = {}
    o = fe.ozet(tid, p0, "2026-09-10", bugun=BUGUN, girdi_cikisi=gc)
    assert "g" in gc and o["uretim"]["gerceklesen"]["kaynak_kod"] in ("scada", "epias", "sayac", "karisik", "yok")
    sid = fe.kaydet(tid, o, p0["id"], girdi=gc["g"])
    assert fe.girdi_paketi_var(tid, sid) is True
    kay = fe.son(tid, str(p0["id"]), "2026-09-10", plant=p0, azami_yas_saat=1e9)   # kayıtlı sonuç F0/F4a alanlarını ve dönem künyesini taşır
    assert kay and kay["kayitli"] and kay.get("mercekler") and kay.get("basabas") is not None and kay["donem"].get("etiket")
    r = fe.replay(tid, p0, sid)
    assert r["durum"] == "uyusuyor" and r["girdi_ayni"] is True and r["farklar"] == [], r
    # paketsiz kayıt (eski): yeniden üretilemez, canlıdan uydurulmaz
    sid2 = fe.kaydet(tid, o, p0["id"])
    assert fe.replay(tid, p0, sid2)["durum"] == "yeniden_uretilemez"
    assert fe.replay(tid, p0, str(uuid.uuid4()))["durum"] == "kayit_yok"
    # ikinci kiracı göremez (RLS): kayıt yok
    assert fe.replay(tid2, p0, sid)["durum"] == "kayit_yok"
    # mutabakat izi
    from pvquant.services import mutabakat_service as ms
    assert ms.fem_izi(tid, p0, date(2026, 9, 1))["durum"] == "anlik_hesap"   # ay kaydı yokken iz uydurulmaz
    ga: dict = {}; oa = fe.ozet(tid, p0, "2026-09", bugun=BUGUN, girdi_cikisi=ga); fe.kaydet(tid, oa, p0["id"], girdi=ga["g"])
    iz = ms.fem_izi(tid, p0, date(2026, 9, 1))
    assert iz["durum"] == "kayitli" and iz["paket_var"] is True and iz["girdi_sha16"]


def test_db_portfoy_hafif_satir_ayni_toplam_ve_kaydedilmez(dsg):
    """Portföy satırı hafif hesapla (düşüklük/maruziyet yok) aynı toplamı verir; hafif sonuç kaydedilmez."""
    tid, _tid2, _pid, _tp, _pl = dsg
    with tenant_baglami(tid) as s:
        plants = [dict(r._mapping) for r in s.execute(text("SELECT id, name, capacity_kwp, tz, lat, lon, params_json, archived FROM plants ORDER BY name"))]
    p0 = plants[0]
    tam = fe.ozet(tid, p0, "2026-09-10", bugun=BUGUN); haf = fe.ozet(tid, p0, "2026-09-10", bugun=BUGUN, hafif=True)
    assert haf["toplam"]["tutar_tl"] == tam["toplam"]["tutar_tl"] and haf["meta"]["hafif"] is True and haf["oneriler"] == [] and haf["dusukluk"]["bilesenler"] == []
    assert haf["mercekler"]["nakit"]["toplam"]["tutar_tl"] == tam["mercekler"]["nakit"]["toplam"]["tutar_tl"]
    with pytest.raises(ValueError):
        fe.kaydet(tid, haf, p0["id"])
    pf = fe.portfoy(tid, plants, "2026-09-10", bugun=BUGUN, taze=True)
    assert pf["toplam"]["tutar_tl"] is not None and all(not s_.get("hata") for s_ in pf["santraller"])


def test_db_sayac_revizyon_yalniz_ekleme(dsg):
    tid, tid2, _pid, _tp, _pl = dsg
    with tenant_baglami(tid) as s:
        p = dict(s.execute(text("SELECT id, name, tz, params_json FROM plants ORDER BY name LIMIT 1")).mappings().first())
    try:
        _sayac_senaryo(tid, tid2, p)
    finally:   # sayaç tabloları ortak fikstürün temizlik listesinde değil (FK plants → sayac_saatlik)
        with bakim_baglami() as s:
            for t in ("sayac_revizyon", "sayac_saatlik", "sayac_yukleme"):
                s.execute(text(f"DELETE FROM {t} WHERE plant_id = CAST(:p AS uuid)"), {"p": str(p["id"])})


def _sayac_senaryo(tid, tid2, p):
    csv1 = b"tarih;saat;veris_kwh\n2026-09-05;00:00;10\n2026-09-05;01:00;12\n"
    csv2 = b"tarih;saat;veris_kwh\n2026-09-05;00:00;11\n2026-09-05;01:00;12\n"
    y1 = sayac_service.kaydet(tid, p, csv1, "s1.csv", "osos"); y2 = sayac_service.kaydet(tid, p, csv2, "s2.csv", "osos")
    assert y1["n_saat"] == 2 and y2["n_saat"] == 2 and not sayac_service.REVIZYON_HATA
    r = sayac_service.revizyonlar(tid, str(p["id"]))
    assert r["durum"] == "ok" and r["satir"] == 4 and r["saat"] == 2 and len(r["yuklemeler"]) == 2
    assert any(x["surum"] == 2 for x in r["cok_surumlu_saat"])
    with tenant_baglami(tid) as s:   # güncel görünüm: son değer; günlük: ikisi de duruyor
        v = s.execute(text("SELECT veris_kwh FROM sayac_saatlik WHERE plant_id = CAST(:p AS uuid) ORDER BY ts_utc LIMIT 1"), {"p": str(p["id"])}).scalar()
        n = s.execute(text("SELECT count(*) FROM sayac_revizyon WHERE plant_id = CAST(:p AS uuid)"), {"p": str(p["id"])}).scalar()
    assert v == 11.0 and n == 4
    assert sayac_service.revizyonlar(tid2, str(p["id"]))["satir"] == 0   # RLS


def test_db_risk_ucu_kapisi_ve_sekil(dsg):
    tid, tid2, _pid, _tp, _pl = dsg
    with tenant_baglami(tid) as s:
        p = dict(s.execute(text("SELECT id, name, capacity_kwp, tz, lat, lon, params_json FROM plants ORDER BY name LIMIT 1")).mappings().first())
    r = fr.risk(tid, p, gun_ileri=2, bugun=BUGUN, n_senaryo=50)
    assert r["nitelik"] == "senaryo" and r["ufuk"]["gun"] == 2 and len(r["gunler"]) == 2 and r["kesim"]["dayanak"]
    assert set(v["kod"] for v in r["varsayimlar"]) >= {"yon", "smf", "ptf", "bant", "kupst"}
    assert isinstance(r["kalibre"], bool) and ("picp80" in r["kapi"])
    if not r["kalibre"]:   # kapı geçilmediyse beklenen maliyet YOK (uydurulmaz)
        assert all(g["beklenen_tl"] is None for g in r["gunler"]) and (r["kgup_senaryolari"] is None or r["kgup_senaryolari"]["durum"] == "kalibre_degil")
    for g in r["gunler"]:
        assert g["program_kaynak"] in ("bildirilen", "karisik", "son_tahmin", "yok")


def test_kural_sicili_donem_suzgeci_sekli():
    from pvquant.ext.turkiye import kural_sicili as _ks
    t = _ks.tablo()
    ekim = [k for k in t if str(k.get("yururluk_bas") or "") <= "2026-10-31" and (not k.get("yururluk_bit") or str(k["yururluk_bit"]) >= "2026-10-01")]
    assert 0 < len(ekim) < len(t)
