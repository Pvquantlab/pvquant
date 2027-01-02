"""M ortak regresyon (P6-20261222-V2, DB) — geçmiş dönem uyumluluğu ve sicil anlık görüntüsü (MT-602, GU-03, GU-04, GU-05).

MT-602: tabandaki sicil özeti (`5d38266c1be520fa`) satırı yazılı veritabanında yeni sürüm YENİ satır ekler; eski satır değişmez.
GU-04: kapanmış Kasım 2026 kaydı açılır — revizyon sayısı ve içerik özeti aynı, kesin okunur.
GU-05: Ekim 2026 dönemini kapsayan düzeltme 2027-02'de işlenir — eşik 0,05 ve Ekim 2026 kuralı; ön hesap değildir; eski revizyon değişmez.
GU-03 (`kural_surumu_tam` alanı boş kayıt okunur, değişmez): tests/test_db_m4_kimlik.py::test_db_mt403_eski_null_kayit_okunur_ve_degismez.
Sentetik iki üyeli DSG (tests/test_db_m2_esik_ekrana.py fikstürü); müşteri verisi yok."""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import text
from test_db_m2_esik_ekrana import KAPS, TZ, _profil, dsg_yil_siniri  # noqa: F401

from pvquant.db import bakim_baglami, sistem_baglami, tenant_baglami
from pvquant.ext.turkiye import kural_sicili as ks
from pvquant.ext.turkiye import kurallar as kr
from pvquant.ext.turkiye import on_hesap as oh
from pvquant.services import kural_sicili_service as kss
from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_varlik_service as pv

TABAN_SHA = "5d38266c1be520fa"; TABAN_SURUM = "2026-11-12"


def _ozet_sql(s, tablo, kosul, prm):
    return s.execute(text(f"SELECT count(*), md5(string_agg(md5(CAST(t AS text)), ',' ORDER BY CAST(t AS text))) FROM {tablo} t WHERE {kosul}"), prm).one()


def test_db_mt602_eski_sicil_satiri_degismez_yeni_surum_yeni_satir():
    assert ks.sicil_sha16() != TABAN_SHA and ks.SURUM != TABAN_SURUM                                       # MT-601: sürüm ve özet değişti
    with sistem_baglami() as s:
        vardi = s.execute(text("SELECT id FROM kural_sicili_anlik WHERE sha16 = :s"), {"s": TABAN_SHA}).scalar()
        if not vardi:   # tabanın gece işinin yazdığı satır (sentetik içerik: yalnız kimlik alanları anlamlı)
            s.execute(text("INSERT INTO kural_sicili_anlik(sha16, sicil_surumu, kayit_sayisi, sicil_json, yazilim_surumu) VALUES(:s, :sv, 71, CAST('[]' AS jsonb), 'taban-sentetik')"),
                      {"s": TABAN_SHA, "sv": TABAN_SURUM})
    try:
        with sistem_baglami() as s:
            once = _ozet_sql(s, "kural_sicili_anlik", "sha16 = :s", {"s": TABAN_SHA})
            yeni_vardi = s.execute(text("SELECT id FROM kural_sicili_anlik WHERE sha16 = :s"), {"s": ks.sicil_sha16()}).scalar()
        r = kss.anlik_kaydet()
        assert r["sha16"] == ks.sicil_sha16() and r["yeni"] is (not yeni_vardi)
        g = kss.anlik_getir(r["sha16"])
        assert g["sicil_surumu"] == ks.SURUM and g["kayit_sayisi"] == len(ks.SICIL)
        with sistem_baglami() as s:
            sonra = _ozet_sql(s, "kural_sicili_anlik", "sha16 = :s", {"s": TABAN_SHA})
            idler = [x[0] for x in s.execute(text("SELECT sha16 FROM kural_sicili_anlik WHERE sha16 IN (:a, :b)"), {"a": TABAN_SHA, "b": r["sha16"]})]
        assert tuple(once) == tuple(sonra) and once[0] == 1                                                 # eski satır: adet ve içerik özeti aynı
        assert sorted(idler) == sorted([TABAN_SHA, r["sha16"]])                                              # iki satır yan yana
        assert kss.anlik_kaydet()["yeni"] is False                                                           # idempotent
    finally:
        if not vardi:
            with bakim_baglami() as s:
                s.execute(text("DELETE FROM kural_sicili_anlik WHERE sha16 = :s AND yazilim_surumu = 'taban-sentetik'"), {"s": TABAN_SHA})


def _taban_bicimli(kod, bas, bit, tutar):
    """M öncesi (taban) biçiminde kapanış sonucu: tam kimlik ve K-1 damgası YOK."""
    sonuc = {"donem": {"kod": kod, "bas": bas, "bit": bit, "tur": "ay"}, "toplam": {"tutar_tl": tutar, "nitelik": "hesaplanan"}, "durum": "ok",
             "meta": {"kural_surumu": "edt-2026-V100-edta_ayrik+kupst-14907", "kural_sicili_sha": TABAN_SHA, "kapanis": True}}
    return sonuc, dict(sonuc["meta"])


def _kapanis_ozeti(tid, pid, kod):
    with tenant_baglami(tid) as s:
        return tuple(_ozet_sql(s, "portfoy_sonuc", "portfoy_id = CAST(:p AS uuid) AND tur = 'kapanis' AND donem_kodu = :k", {"p": pid, "k": kod}))


def test_db_gu04_kapanmis_kasim_2026_kaydi_acilir_revizyon_ve_icerik_ayni(dsg_yil_siniri):
    tid, pid, tp, pl = dsg_yil_siniri
    sonuc, meta = _taban_bicimli("2026-11", "2026-11-01", "2026-12-01", 111.11)
    kid = pv.sonuc_kaydet(tid, pid, "kapanis", {"kod": "2026-11", "bas": "2026-11-01", "bit": "2026-12-01"}, sonuc, meta)
    once = _kapanis_ozeti(tid, pid, "2026-11")
    k = pfs.kapanis_kaydi(tid, pid, "2026-11")
    assert k["kayitli"] is True and k["kesin"] is True and k["kayit"]["id"] == kid and k["kayit"]["revizyon_no"] == 1          # kesin ve tek revizyon
    assert k["toplam"] == sonuc["toplam"] and "on_hesap" not in k and k["meta"] == sonuc["meta"]                              # içerik aynen; K-1 alanı eklenmez
    f = pfs.donem(tid, pid, "2026-11", bugun=date(2027, 1, 4))
    assert f["kayitli"] is True and f["kesin"] is True and f["toplam"]["tutar_tl"] == 111.11 and not f.get("on_hesap")          # dönem okuması kapanışı kullanır
    r = pv.son_sonuc(tid, pid, "kapanis", "2026-11", azami_yas_saat=None)
    assert r["id"] == kid and r["meta_json"].get("kural_surumu_tam") is None                                                   # GU-03: boş alan hata vermez
    assert _kapanis_ozeti(tid, pid, "2026-11") == once and once[0] == 1                                                        # revizyon sayısı ve içerik özeti aynı


def _ekim_verisi(tid, pl):
    idx = pd.date_range(pd.Timestamp("2026-10-05", tz=TZ), pd.Timestamp("2026-10-08", tz=TZ), freq="h", inclusive="left").tz_convert("UTC")
    rng = np.random.default_rng(20261005)
    with sistem_baglami() as s:
        for ad, pid in pl.items():
            kap = KAPS[ad]; p50 = _profil(kap, idx); carpan = {"A": 1.12, "B": 0.90}[ad]
            y = np.clip(p50 * carpan + rng.normal(0, 0.02 * kap, len(idx)) * (p50 > 0), 0, None)
            s.execute(text("INSERT INTO scada_hourly(tenant_id, plant_id, ts_utc, power_kw, energy_kwh, flag, kapsama_dk) VALUES(:t, :p, :ts, :kw, :kw, 'valid', 60)"),
                      [{"t": tid, "p": pid, "ts": t.to_pydatetime(), "kw": float(v)} for t, v in zip(idx, y, strict=True)])
            for g in pd.DatetimeIndex(idx.tz_convert(TZ).normalize().unique()):
                ra = (g - pd.Timedelta(days=1)).tz_convert("UTC").normalize() + pd.Timedelta(hours=10)
                rid = s.execute(text("INSERT INTO forecast_runs(tenant_id, plant_id, run_at, mode, model, meteo_source, meteo_ozet_json) VALUES(CAST(:t AS uuid), :p, :ra, 'B', 'barhdadi_bennis', 'acik-nwp', '{}') RETURNING id"),
                                {"t": tid, "p": pid, "ra": ra.to_pydatetime()}).scalar()
                m = (idx >= g.tz_convert("UTC")) & (idx < (g + pd.Timedelta(days=1)).tz_convert("UTC"))
                s.execute(text("INSERT INTO forecast_values(tenant_id, run_id, plant_id, ts_utc, p50_kw, p10_kw, p90_kw) VALUES(:t, :r, :p, :ts, :p50, :p10, :p90)"),
                          [{"t": tid, "r": rid, "p": pid, "ts": t.to_pydatetime(), "p50": float(a), "p10": float(a * 0.8), "p90": float(min(a * 1.2, kap))} for t, a in zip(idx[m], p50[m], strict=True)])


def test_db_gu05_ekim_2026_duzeltmesi_2027_subatta_islenir_esik_ve_formul_ekim_2026(dsg_yil_siniri):
    """Fatura dönemi 2026-10, versiyon (işlem) dönemi 2027-02: kural teslim gününe göre — eşik 0,05, Ekim 2026 formülü; ön hesap DEĞİL."""
    tid, pid, tp, pl = dsg_yil_siniri
    _ekim_verisi(tid, pl)
    sonuc, meta = _taban_bicimli("2026-10", "2026-10-01", "2026-11-01", 222.22)
    kid = pv.sonuc_kaydet(tid, pid, "kapanis", {"kod": "2026-10", "bas": "2026-10-01", "bit": "2026-11-01"}, sonuc, meta)
    with tenant_baglami(tid) as s:
        eski = s.execute(text("SELECT md5(CAST(sonuc_json AS text) || CAST(meta_json AS text)) FROM portfoy_sonuc WHERE id = CAST(:i AS uuid)"), {"i": kid}).scalar()
    islem_gunu = date(2027, 2, 10)
    out = pv.gecmis_duzeltme_uygula(tid, pid, ["2026-10"], "sentetik sayaç düzeltmesi", hesapla=lambda t, p, k: pfs.donem(t, p, k, bugun=islem_gunu, kapanis_oku=False))
    assert len(out) == 1 and out[0]["donem_kodu"] == "2026-10" and out[0].get("durum") != "on_hesap", out                      # K-1 engeli 2026 dönemine UYGULANMAZ
    r = pv.son_sonuc(tid, pid, "kapanis", "2026-10", azami_yas_saat=None)
    assert r["revizyon_no"] == 2 and r["onceki_id"] == kid and r["id"] != kid                                                  # yeni revizyon; eskisi yerinde
    yeni = r["sonuc_json"]
    ekim = kr.kural(date(2026, 10, 6), "lisansli_serbest")
    assert ekim.dsg_esik == 0.05 and not ekim.kupst.net_sapma and ekim.surum_tam.endswith("+dsg5")
    duz = json.dumps(yeni, ensure_ascii=False)
    assert yeni.get("on_hesap") is None and oh.kesin_engeli(yeni) is None and "dsg4_9" not in duz and "15046" not in duz       # 2027 kuralı/kararı karışmadı
    tam = (yeni.get("meta") or {}).get("kural_surumu_tam")
    parcalar = tam.split(" | ")
    assert ekim.surum_tam in parcalar and ekim.surum_tam.startswith("edt-2026-V150-edta_net+kupst-14029")                       # Ekim 2026 formülü (V 150, EDTA net, KÜPST 14029)
    assert all(x.startswith("edt-2026-V150-edta_net+") and x.endswith("+dsg5") for x in parcalar), tam                         # bütün kimlikler Ekim 2026 ve eşik %5
    assert (((yeni.get("dsg") or {}).get("kural") or {}).get("esik", 0.05)) == 0.05
    with tenant_baglami(tid) as s:
        assert s.execute(text("SELECT md5(CAST(sonuc_json AS text) || CAST(meta_json AS text)) FROM portfoy_sonuc WHERE id = CAST(:i AS uuid)"), {"i": kid}).scalar() == eski
        assert s.execute(text("SELECT count(*) FROM portfoy_sonuc WHERE portfoy_id = CAST(:p AS uuid) AND tur = 'kapanis' AND donem_kodu = '2026-10'"), {"p": pid}).scalar() == 2
