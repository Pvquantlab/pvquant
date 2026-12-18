"""Faz 3 tur 2 P5 — portföy program servisi: FD-13 kapısı (AT-41 a–f: TL yok + kalan koşulu adlandıran neden), santral programı taslağı (yazmaz),
koşullu yön duyarlılığı yardımcıları, DB: program kuralı sınavı yokken kapı kapalı → senaryo yok; sınav yazılınca kural/ufuk koşulu açılır."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.platform import portfoy_senaryo as ps
from pvquant.services import portfoy_program_service as pps
from pvquant.services import portfoy_tahmin_service as pt

from tests.test_portfoy_tahmin_v2589 import BUGUN, portfoy  # noqa: F401 — DB fixture (üyeler, program kuralı koşuları, SCADA)


def _m(pct, gun):
    return {"picp80": pct, "n_gun": gun}


def test_at41_kapi_kosullari_ve_neden_metni():
    # (a) kural «son» → kural/ufuk koşulu düşer
    k = pps.kapi("son", 1, _m(80.0, 45), "gun_oncesi", 1, _m(80.0, 45))
    assert k["acik"] is False and k["kosul"] == {"kural_ufuk": False, "saatlik": False, "gunluk": False} and "aynı yayın kuralı ve ufuk" in k["neden"]
    # (b) saatlik %92 → kabul bandı dışında; neden kalan koşulu adlandırır
    k = pps.kapi("program", 1, _m(92.0, 45), "program", 1, _m(80.0, 45))
    assert k["acik"] is False and k["kosul"]["kural_ufuk"] and not k["kosul"]["saatlik"] and k["kosul"]["gunluk"] and "saatlik aralık sınavı %92,0, kabul bandı dışında" in k["neden"]
    # (c) günlük 28 gün → en az 30
    k = pps.kapi("program", 1, _m(80.0, 45), "program", 1, _m(80.0, 28))
    assert k["acik"] is False and k["kosul"]["saatlik"] and not k["kosul"]["gunluk"] and "günlük toplam aralık sınavı 28 gün, en az 30 gün" in k["neden"]
    # (d) saatlik %80 + günlük %65 → günlük bant dışında
    k = pps.kapi("program", 1, _m(80.0, 45), "program", 1, _m(65.0, 45))
    assert k["acik"] is False and "günlük toplam aralık sınavı %65,0, kabul bandı dışında" in k["neden"] and "saatlik" not in k["neden"]
    # (e) 2. gün ufku için sınav yok
    k = pps.kapi("program", 2, _m(80.0, 45), "program", 1, _m(80.0, 45))
    assert k["acik"] is False and "2. gün ufku için ayrı sınav yok" in k["neden"]
    # (f) üçü de geçer → TL görünür
    k = pps.kapi("program", 1, _m(80.0, 45), "program", 1, _m(78.0, 40))
    assert k["acik"] is True and k["neden"] is None and k["kosul"] == {"kural_ufuk": True, "saatlik": True, "gunluk": True}
    # sınav hiç yok
    k = pps.kapi("program", 1, None, None, None, None)
    assert k["acik"] is False and "kapsama sınavı yok" in k["neden"] and k["sinav_saatlik"] is None
    # günlük sınav yok (saatlik geçer)
    k = pps.kapi("program", 1, _m(80.0, 45), "program", 1, None)
    assert k["acik"] is False and k["neden"] == "günlük toplam aralık sınavı yok"


def test_santral_programi_taslak_yazmaz_ve_kod_denetimi():
    h = {"durum": "ok", "gun": "2026-12-05", "tz": "Europe/Istanbul", "senaryo_saatleri": ["2026-12-04T21:00+00:00", "2026-12-04T22:00+00:00"],
         "secenek_programlari": {"taslak": {"A": [1.0, 2.0], "B": [0.5, None]}, "ortanca": {"A": [1.2, 2.1], "B": [0.6, 0.7]}},
         "senaryolar": [{"kod": "taslak", "ad": "Mevcut taslak", "santral": [{"ad": "A", "plant_id": "pa"}, {"ad": "B", "plant_id": "pb"}]},
                        {"kod": "ortanca", "ad": "Ortanca", "santral": [{"ad": "A", "plant_id": "pa"}, {"ad": "B", "plant_id": "pb"}]}]}
    r = pps.santral_programi(h, "ortanca")
    assert r["durum"] == "ok" and r["yazma"].startswith("hayır") and [s["plant_id"] for s in r["santraller"]] == ["pa", "pb"]
    assert r["santraller"][0]["toplam_mwh"] == pytest.approx(3.3) and r["santraller"][0]["saatlik"][1] == {"saat": "2026-12-04T22:00+00:00", "mwh": 2.1}
    assert pps.santral_programi(h, "taslak")["santraller"][1]["toplam_mwh"] == pytest.approx(0.5)   # None (eksik) 0 sayılmaz, toplama girmez
    with pytest.raises(ValueError):
        pps.santral_programi(h, "yok")
    kapali = pps.santral_programi({"durum": "ok", "senaryolar": None, "meta": {"tl_yok_nedeni": "saatlik aralık sınavı yok"}}, "taslak")
    assert kapali["durum"] == "yok" and "saatlik" in kapali["neden"]


def test_kosullu_yon_yardimcilari():
    idx = pd.date_range("2026-11-01", periods=24 * 10, freq="h", tz="UTC")
    rng = np.random.default_rng(0)
    sap = pd.Series(rng.normal(0, 1, len(idx)), index=idx)
    yon = pd.Series(np.where(sap > 0, rng.choice(["fazla", "acik"], len(idx), p=[0.7, 0.3]), rng.choice(["acik", "fazla"], len(idx), p=[0.7, 0.3])), index=idx)
    kos = ps.kosullu_yon_olasiligi(sap, yon)
    assert kos is not None and set(kos) == {1, -1} and kos[1][1] > kos[1][0] and kos[-1][0] > kos[-1][1]   # artı sapmada «fazla», eksi sapmada «açık» baskın
    assert ps.kosullu_yon_olasiligi(sap.iloc[:20], yon.iloc[:20]) is None
    y = ps.yon_kosullu(rng.normal(0, 1, (50, 24)), kos, tohum=3)
    assert y.shape == (50, 24) and set(np.unique(y)) <= {0, 1, 2}
    y2 = ps.yon_kosullu(rng.normal(0, 1, (50, 24)), kos, tohum=3)
    assert y2.shape == (50, 24)


def test_db_program_alani_kapi_kapali_sonra_sinav_yazilir(portfoy):   # noqa: F811
    tid, tid2, pid, pl = portfoy
    simdi = pd.Timestamp(BUGUN, tz="Europe/Istanbul") + pd.Timedelta(hours=10)   # 10:00 → kesim (D-1 15:30) geçmedi
    h = pps.hazirla(tid, pid, "yarin", simdi=simdi, n_senaryo=50)
    assert h["durum"] == "ok", h   # fixture: program kesimi öncesi («son» koşusu 07:00 TSİ bugün) yarın için program kuralını karşılar
    if True:
        assert h["kural"] == "program" and h["kesim"]["gecti"] is False and h["kesim"]["kalan_dk"] > 0
        assert h["senaryolar"] is None and h["guven"]["acik"] is False and "kapsama sınavı yok" in h["guven"]["neden"] and h["meta"]["tl_yok_nedeni"]
        assert set(h["beklenti"]["araliklar_mwh"]) == {"bagimsiz", "bagimlilikli", "naif"} and all("ptf_tahmin" in r for r in h["saatlik"])
        assert pps.santral_programi(h, "taslak")["durum"] == "yok"
        # program kuralı sınavı yazılır → kural/ufuk koşulu açılır (saatlik/günlük sonuç veriye bağlı; TL yalnız üçü geçerse)
        k = pt.kapsama(tid, pid, gun=45, bugun=BUGUN, kural="program")
        assert k["durum"] == "ok" and k["kural"] == "portfoy_program" and k["secim_kurali"] == "program"
        if True:
            pt.kapsama_kaydet(tid, pid, k)
            assert pt.son_kapsama(tid, pid, kural="program")["meta"]["secim_kurali"] == "program" and pt.son_kapsama(tid, pid, kural="gun_oncesi") is None
            h2 = pps.hazirla(tid, pid, "yarin", simdi=simdi, n_senaryo=50)
            assert h2["guven"]["kosul"]["kural_ufuk"] is True and h2["guven"]["sinav_saatlik"]["gun"] == k["metrik"]["n_gun"]
            if h2["guven"]["acik"]:
                assert len(h2["senaryolar"]) == 4 and {s["kod"] for s in h2["senaryolar"]} == {"taslak", "sapanlar", "ortanca", "temkinli"}
                assert "kazanç vaadi değildir" in h2["tercih"]["metin"] and pps.santral_programi(h2, "ortanca")["durum"] == "ok"
            else:
                assert h2["senaryolar"] is None and h2["guven"]["neden"]
    # izolasyon: başka kiracı üye görmez
    assert pps.hazirla(tid2, pid, "yarin", simdi=simdi)["durum"] == "uye_yok"
    with pytest.raises(ValueError):
        pps.hazirla(tid, pid, "haftaya")
