"""10.12.2026 düzeltmesi — mod_c_izleme kıyaslamalı bozulma için örneklem kuralı (Karapınar bulgusu: A→B geçişinde 30 g taban n=1 kaldı,
+36,3 pt «bozulma» tek güne kıyastı). Kural: n7 ≥ 3 ve n30 ≥ 10 FARKLI geçerli gün, aynı servis modu, kesişmeyen pencereler; aksi hâlde
«Ölçülemedi — yetersiz örneklem». Mutlak WMAPE/PICP80/işletme uyarıları ve eşikler (BOZULMA_PT, kapsama hedefleri) DEĞİŞMEZ."""
from __future__ import annotations

import datetime as dt

from pvquant.services import mod_c_izleme_service as iz

SIMDI = dt.datetime(2026, 12, 10, 6, 45, tzinfo=dt.timezone.utc)
P = "55555555-5555-4555-8555-555555555555"
SANTRAL = [{"id": P, "name": "Karapınar", "kalib_mode": "C"}]
KOSULAR = [{"plant_id": P, "mode": "B", "geri_dusus": "mod_c_kapali", "run_at": SIMDI}] * 7


def _s(gunler, mape, mode="B", picp80=0.8, ic_bant_n=None):
    return [{"plant_id": P, "date": (SIMDI - dt.timedelta(days=g)).date(), "mode": mode, "mape": mape, "picp80": picp80, "picp50": None,
             "ic_bant_n": ic_bant_n} for g in gunler]


def _kos(skill):
    r = iz.hesapla(SIMDI, SANTRAL, KOSULAR, {}, {}, skill, [], {}, hata_sinir=3)
    s = r["santraller"][0]
    return s, {u["imza"].split("|")[-1]: u for u in r["uyarilar"]}


def test_karapinar_10_12_taban_n1_olculemedi():
    """Canlı bulgu birebir: 7 g (03–09.12) mod B 58,0; taban mod B yalnız 02.12 (21,7); öncesi mod A. Eski kod +36,3 pt uyarı veriyordu."""
    skill = _s(range(1, 8), 58.0) + _s([8], 21.7) + _s(range(9, 17), 30.0, mode="A")
    s, u = _kos(skill)
    assert s["wmape_7g"] == 58.0 and s["wmape_30g"] == 21.7          # mutlak değerler korunur
    assert s["bozulma_pt"] is None and s["bozulma_durum"] == "olculemedi"
    o = s["bozulma_orneklem"]
    assert o["n7"] == 7 and o["n30"] == 1 and o["mod"] == "B" and o["yeterli"] is False and o["ortusme_gun"] == 0
    assert o["kisa_aralik"] == "03.12–09.12" and o["uzun_aralik"] == "02.12–02.12"
    assert o["not"].startswith("Ölçülemedi — yetersiz örneklem") and "n30=1 < 10" in o["not"]
    assert "bozulma" not in u


def test_taban_n9_yetersiz_n10_yeterli():
    kisa = _s(range(1, 8), 40.0)
    s9, u9 = _kos(kisa + _s(range(8, 17), 20.0))          # 9 taban günü
    assert s9["bozulma_durum"] == "olculemedi" and s9["bozulma_orneklem"]["n30"] == 9 and "bozulma" not in u9
    s10, u10 = _kos(kisa + _s(range(8, 18), 20.0))        # 10 taban günü → kıyas yapılır
    assert s10["bozulma_orneklem"]["n30"] == 10 and s10["bozulma_orneklem"]["yeterli"] is True
    assert s10["bozulma_durum"] == "bozulma" and abs(s10["bozulma_pt"] - 20.0) < 1e-9
    assert "n7=7" in u10["bozulma"]["metin"] and "n30=10" in u10["bozulma"]["metin"] and "03.12–09.12" in u10["bozulma"]["metin"]


def test_gercek_bozulma_yakalanir_ve_normal_sessiz():
    """Yeterli örneklemle +5 pt üstü hâlâ uyarı (gerçek bozulma tespiti korunur); altı sessiz."""
    taban = _s(range(8, 38), 20.0)                        # 30 gün
    s, u = _kos(_s(range(1, 8), 26.0) + taban)
    assert s["bozulma_durum"] == "bozulma" and "bozulma" in u and u["bozulma"]["seviye"] == "dikkat"
    s2, u2 = _kos(_s(range(1, 8), 24.0) + taban)
    assert s2["bozulma_durum"] == "normal" and abs(s2["bozulma_pt"] - 4.0) < 1e-9 and "bozulma" not in u2


def test_kisa_pencere_yetersiz_ve_farkli_gun_sayilir():
    """n7 < 3 → ölçülemedi; aynı güne iki satır (yeniden hesap) tek gün sayılır ve gün ortalaması alınır."""
    s, u = _kos(_s([1, 2], 60.0) + _s(range(8, 38), 20.0))
    assert s["bozulma_durum"] == "olculemedi" and "n7=2 < 3" in s["bozulma_orneklem"]["not"] and "bozulma" not in u
    cift = _s([1, 1, 2, 3], 60.0)                          # 1. gün iki satır
    cift[0]["mape"] = 80.0
    s2, _ = _kos(cift + _s(range(8, 38), 20.0))
    assert s2["bozulma_orneklem"]["n7"] == 3 and abs(s2["wmape_7g"] - (70.0 + 60.0 + 60.0) / 3) < 1e-9


def test_pencereler_kesismez_ve_mod_ayrimi():
    """Sınır günü (kisa_bas) yalnız kısa pencerede sayılır; taban yalnız baskın servis moduyla kurulur."""
    kisa_bas = (SIMDI - dt.timedelta(days=iz.PENCERE_KISA_GUN)).date()
    skill = _s(range(0, 8), 30.0) + _s(range(8, 38), 20.0)
    s, _ = _kos(skill)
    o = s["bozulma_orneklem"]
    assert o["ortusme_gun"] == 0 and o["n7"] == 8 and o["n30"] == 30
    assert kisa_bas == (SIMDI - dt.timedelta(days=7)).date() and o["kisa_aralik"].startswith("03.12")
    karisik = _s(range(1, 8), 30.0) + _s(range(8, 20), 20.0, mode="A") + _s(range(20, 38), 20.0)   # taban B yalnız 18 gün
    s2, _ = _kos(karisik)
    assert s2["bozulma_orneklem"]["n30"] == 18 and s2["bozulma_orneklem"]["mod"] == "B"


def test_mutlak_uyarilar_ve_picp_orneklemi_degismez():
    """Kapsama/artefakt/C-servis uyarıları örneklem kuralından bağımsız; PICP80 eşiği aynı, yalnız n ve belirsizlik eklenir."""
    skill = _s(range(1, 8), 58.0, picp80=0.73, ic_bant_n=7) + _s([8], 21.7)       # 7 × 7 sa = 49 sa
    art = {P: {"created_at": SIMDI - dt.timedelta(days=120), "onay_durumu": "aday", "sha16": "x"}}
    r = iz.hesapla(SIMDI, SANTRAL, KOSULAR, art, {}, skill, [], {}, hata_sinir=3)
    s = r["santraller"][0]
    u = {x["imza"].split("|")[-1]: x for x in r["uyarilar"]}
    assert sorted(u) == ["artefakt_yasi", "c_servis_edilmiyor", "kapsama"]
    assert s["kapsama"]["picp80_durum"] == "dar" and s["picp80_orneklem"] == {"n_gun": 7, "n_saat": 49, "belirsizlik_pt": 5.7}
    assert "n=49 sa/7 g, ±5.7 pt" in u["kapsama"]["metin"] and "(hedef 75–85" in u["kapsama"]["metin"]
    r2 = iz.hesapla(SIMDI, SANTRAL, KOSULAR, {}, {}, _s(range(1, 8), 58.0, picp80=0.73), [], {}, hata_sinir=3)   # saat sayısı bilinmiyor
    o2 = r2["santraller"][0]["picp80_orneklem"]
    assert o2 == {"n_gun": 7, "n_saat": None, "belirsizlik_pt": None} and "saat sayısı bilinmiyor" in r2["uyarilar"][0]["metin"]
    assert iz.BOZULMA_PT == 5.0 and iz.TABAN_ASGARI_GUN == 10 and iz.KISA_ASGARI_GUN == 3
