"""T5-H — gerçek TimescaleDB: yayımlanmış koşuların HAM ve SERVİS bandı ölçümle okunur; kalibrasyon ham banttan öğrenilir; hiçbir tablo
(konformal_ayar, forecast_values, forecast_runs) değişmez; başka kuruluşun bandı görünmez."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t5_db_yardimci import iki_kurulus, kosu_yaz, olcum_yaz, tablo_parmak_izi  # noqa: F401 — fixture

from pvquant.db import sistem_baglami
from pvquant.services.degerlendirme import belirsizlik as bl
from pvquant.services.degerlendirme import sentetik as sn

TABLOLAR = ("konformal_ayar", "konformal_ayar_gecmis", "forecast_runs", "forecast_values", "scada_hourly")


def _yaz(tid: str, pid: str, satirlar: pd.DataFrame, servis_carpani: float) -> None:
    """Sentetik bant satırlarını koşu başına arşive yazar: servis bandı = ham bandın `servis_carpani` ile genişletilmişi (ham ayrı kolonda)."""
    d = satirlar.copy()
    d["run_id"] = d["run_at"].dt.strftime("k-%Y%m%d")
    d["mode"], d["etiket"], d["nwp_kosu_zamani"] = "B", "yayin", d["run_at"]
    d["p50_kw"], d["p10_ham_kw"], d["p90_ham_kw"] = d["p50"], d["p10"], d["p90"]
    d["p10_kw"] = (d["p50"] - (d["p50"] - d["p10"]) * servis_carpani).clip(lower=0.0)
    d["p90_kw"] = d["p50"] + (d["p90"] - d["p50"]) * servis_carpani
    kosu_yaz(tid, pid, d)
    olcum_yaz(tid, pid, d.drop_duplicates("ts_utc").set_index("ts_utc")["power_kw"])


def test_db_ham_ve_servis_bandi_ayri_okunur_ve_hicbir_sey_yazilmaz(iki_kurulus):   # noqa: F811
    (t1, p1), (t2, p2) = iki_kurulus["K1"], iki_kurulus["K2"]
    s = sn.bant_satirlari(gun=45, ufuk_gun=(0,), seyrek_saat_baslangic_gun=999)
    _yaz(t1, p1["id"], s, servis_carpani=1.5)
    _yaz(t2, p2["id"], sn.bant_satirlari(gun=45, ufuk_gun=(0,), seyrek_saat_baslangic_gun=999, tohum=5), servis_carpani=0.5)
    with sistem_baglami() as c:                                              # kayıtlı bir servis ayarı: değerlendirme ona dokunmamalı
        c.execute(text("INSERT INTO konformal_ayar(tenant_id, plant_id, alpha, grup, q_hat_json, n, pencere_gun, hesap_zamani) "
                       "VALUES(:t, :p, 0.2, 'saat', '{\"_genel\": 12.5}', 500, 60, now())"), {"t": t1, "p": p1["id"]})
    once = {t: tablo_parmak_izi(t, TABLOLAR) for t in (t1, t2)}
    r = bl.santral_belirsizlik(t1, p1, "2026-04-01", "2026-05-20", veri_turu="sentetik")
    assert {t: tablo_parmak_izi(t, TABLOLAR) for t in (t1, t2)} == once, "değerlendirme hiçbir tabloya yazmamalı"
    with sistem_baglami() as c:
        assert c.execute(text("SELECT q_hat_json->>'_genel' FROM konformal_ayar WHERE plant_id=:p"), {"p": p1["id"]}).scalar() == "12.5"
    y = r["yontemler"]
    assert set(y) == {"ham", "mevcut", "aday", "aday_oransal", "servis_kayitli"} and len({v["n"] for v in y.values()}) == 1
    assert r["veri"]["satir"] == 45 * 12 and r["veri"]["olcum_eksik"] == 0 and r["ortak"]["n"] >= bl.MIN_TOPLAM
    assert y["servis_kayitli"]["genislik_kw"] == y["ham"]["genislik_kw"] * 1.5 or abs(y["servis_kayitli"]["genislik_kw"] / y["ham"]["genislik_kw"] - 1.5) < 0.02
    assert y["mevcut"]["genislik_kw"] < y["ham"]["genislik_kw"] < y["servis_kayitli"]["genislik_kw"]      # ayar HAM banttan öğrenildi (servisten değil): yakın ufukta daraltır
    assert r["kunye"]["kapsam"] == {"kurulus": t1, "santral": p1["id"]} and r["kunye"]["veri_turu"] == "sentetik" and "salt okunur" in r["kunye"]["kaynak"]
    # ---- kuruluş yalıtımı: K2 bağlamıyla K1 santrali → bant görünmez; K2 kendi (dar servisli) bandını görür
    capraz = bl.santral_belirsizlik(t2, p1, "2026-04-01", "2026-05-20")
    assert capraz["karar"]["sonuc"] == "belirsiz" and capraz["ortak"]["n"] == 0
    r2 = bl.santral_belirsizlik(t2, p2, "2026-04-01", "2026-05-20")
    assert r2["yontemler"]["servis_kayitli"]["genislik_kw"] < r2["yontemler"]["ham"]["genislik_kw"] and r2["yontemler"]["ham"]["genislik_kw"] != y["ham"]["genislik_kw"]


def test_db_yayimlanmamis_kosu_ve_gecersiz_olcum_bant_kumesine_girmez(iki_kurulus):   # noqa: F811
    t1, p1 = iki_kurulus["K1"]
    s = sn.bant_satirlari(gun=40, ufuk_gun=(0,), seyrek_saat_baslangic_gun=999)
    _yaz(t1, p1["id"], s, servis_carpani=1.0)
    tam = bl.santral_belirsizlik(t1, p1, "2026-04-01", "2026-05-15")
    golge = s[s["ts_utc"] >= pd.Timestamp("2026-05-01", tz="UTC")].copy()                     # aynı saatlere YAYIMLANMAMIŞ (gölge) koşular
    golge["run_id"] = golge["run_at"].dt.strftime("g-%Y%m%d")
    golge["mode"], golge["etiket"], golge["nwp_kosu_zamani"] = "C", "golge", golge["run_at"]
    golge["p50_kw"], golge["p10_kw"], golge["p90_kw"] = golge["p50"], 0.0, 1000.0
    kosu_yaz(t1, p1["id"], golge)
    sonra = bl.santral_belirsizlik(t1, p1, "2026-04-01", "2026-05-15")
    assert sonra["veri"]["satir"] == tam["veri"]["satir"] and sonra["yontemler"] == tam["yontemler"]      # gölge koşu servis bandı ölçümüne karışmadı
    olcum_yaz(t1, p1["id"], s.drop_duplicates("ts_utc").set_index("ts_utc")["power_kw"].iloc[-60:], flag="kisinti")   # kısıntı: ölçüm var ama karne/konformal dışı (kalite_sozlugu)
    az = bl.santral_belirsizlik(t1, p1, "2026-04-01", "2026-05-15")
    assert az["veri"]["satir"] == tam["veri"]["satir"] - 60                                   # kalite süzgeci ürünle aynı: geçersiz ölçüm satır üretmez
