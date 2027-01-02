"""T4.5-Ek (21.12.2026, ürün sahibi kararı) — yeniden yükleme kararının üç ek kuralı, VERİTABANSIZ, yalnız sentetik veri.

1. Sayısal ama geçersiz kalite işareti taşıyan yeni ölçüm, kayıtlı GEÇERLİ ölçümü ezmez (satır gerekçesiyle reddedilir; kayıtlı gerçek sıfır da geçerlidir).
2. Güç değişir ve dosyada enerji değeri yoksa, kayıtlı enerji kaybolacağı için satır gerekçesiyle reddedilir (eski: enerji sessizce düşüyordu).
3. Önizleme ve kayıt aynı karar fonksiyonunu aynı girdiyle çağırır; açıklama metinleri yalnız kiple ayrılır.
Beklenenler girdiden elle hesaplanır."""
from __future__ import annotations

import inspect
import re

import pandas as pd
import pytest

from pvquant.io.ingestion.pipeline import ingest_file
from pvquant.services import ingest_service as isv

LAT, LON = 37.87, 32.49
T7, T8, T9 = (pd.Timestamp(f"2026-06-30 0{h}:00", tz="UTC") for h in (7, 8, 9))
# kapasite 1000 kWp / AC 1000 kW: 8. saatte 5000 kW = kapasite üstü (over_capacity) — sayısal ama geçersiz işaret
F_KAPASITE_USTU = "ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,5000,650\n2026-06-30T09:00:00Z,300,800\n"
# 8. saatte negatif güç (negative_power)
F_NEGATIF = "ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,-50,650\n2026-06-30T09:00:00Z,300,800\n"
C_REVIZE = "ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,250\n2026-06-30T09:00:00Z,300\n"
C_REVIZE_ENERJILI = "ts_utc,power_kw,energy_kwh\n2026-06-30T07:00:00Z,100,95\n2026-06-30T08:00:00Z,250,240\n2026-06-30T09:00:00Z,300,285\n"


def _oku(tmp_path, metin, ad="o.csv"):
    y = tmp_path / ad
    y.write_text(metin, encoding="utf-8")
    r = ingest_file(str(y), capacity_kwp=1000.0, latitude=LAT, longitude=LON, source_timezone="UTC", ac_limit_kw=1000.0)
    return isv._temiz_cerceve(r)


def _kayitli(guc=(100.0, 200.0, 300.0), isinim=(450.0, 650.0, 800.0), enerji=(None, None, None), flag=("valid", "valid", "valid")):
    return {t: {"ts_utc": t, "power_kw": g, "energy_kwh": e, "poa_wm2": i, "t_air": None, "t_module": None, "wind_ms": None, "flag": f,
                "kapsama_dk": 60, "kaynak": "scada_dosya"} for t, g, i, e, f in zip((T7, T8, T9), guc, isinim, enerji, flag)}


def _karar(tmp_path, metin, mevcut):
    yazilacak, karar = isv.yazim_karari(_oku(tmp_path, metin), mevcut, latitude=LAT, longitude=LON)
    return {pd.Timestamp(k["ts"]): k for k in yazilacak}, karar


# ------------------------------------------------------------------ 1. işaretli sayısal satır geçerli kaydı ezmez
@pytest.mark.parametrize("metin, isaret", [(F_KAPASITE_USTU, "over_capacity"), (F_NEGATIF, "negative_power")])
def test_isaretli_sayisal_satir_kayitli_gecerli_200_kw_i_ezmez(tmp_path, metin, isaret):
    df = _oku(tmp_path, metin)
    assert str(df.loc[T8, "flag"]) == isaret, "okuma hattı 8. saati işaretlemeli (sınama ön koşulu)"
    yaz, k = _karar(tmp_path, metin, _kayitli())
    assert T8 not in yaz, "kayıtlı geçerli 200 kW korunur: işaretli satır yazılmaz"
    assert k["reddedilen"] == 1 and k["ret_nedeni"] == {f"isaretli:{isaret}": 1}
    assert k["ornek"]["reddedilen"] == [{"ts_utc": "2026-06-30T08:00:00Z", "neden": f"isaretli:{isaret}", "korunan_guc_kw": 200.0, "korunan_isaret": "valid",
                                         "yeni_guc_kw": float(df.loc[T8, "power_kw"]), "yeni_isaret": isaret}]
    assert yaz[T7]["power_kw"] == 100.0 and yaz[T9]["power_kw"] == 300.0 and k["ayni"] == 2 and k["satir"] == 3
    assert any("kalite işareti" in m and "korun" in m for m in isv.karar_aciklamasi(k, uygulandi=False))


def test_kayitli_gecerli_sifir_da_korunur_isaretli_satir_sifiri_ezmez(tmp_path):
    yaz, k = _karar(tmp_path, F_KAPASITE_USTU, _kayitli(guc=(100.0, 0.0, 300.0)))
    assert T8 not in yaz and k["ret_nedeni"] == {"isaretli:over_capacity": 1} and k["ornek"]["reddedilen"][0]["korunan_guc_kw"] == 0.0


def test_isaretli_satir_kayitli_satir_da_isaretliyse_yazilir_ve_gecerli_sifir_gecerli_kaydi_guncelleyebilir(tmp_path):
    # kayıtlı satır da geçersiz işaretliyse korunacak geçerli ölçüm yoktur → yeni satır yazılır (eski davranış)
    yaz, k = _karar(tmp_path, F_KAPASITE_USTU, _kayitli(guc=(100.0, 7000.0, 300.0), flag=("valid", "over_capacity", "valid")))
    assert T8 in yaz and yaz[T8]["power_kw"] == 5000.0 and k["reddedilen"] == 0
    # geçerli (valid) bir gerçek sıfır, kayıtlı 200'ü düzeltebilir: geçerli → geçerli yazım kısıtlanmaz (dosyada ışınım yok → okuma hattı 'valid' der;
    # korunan ışınımla «gündüz sıfır» yeniden değerlendirmesi Duet kuralı gereği değeri yine yazar, yalnız işaretler)
    yaz, k = _karar(tmp_path, "ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,0\n2026-06-30T09:00:00Z,300\n", _kayitli())
    assert yaz[T8]["power_kw"] == 0.0 and k["reddedilen"] == 0 and yaz[T8]["flag"] == "sifir_gunduz"


def test_dosyada_gunduz_sifir_isaretli_satir_kayitli_gecerli_200_u_ezmez_kayit_yoksa_yazilir(tmp_path):
    # D_SIFIR (ışınım 650 ile tam sıfır) okuma hattında 'sifir_gunduz' (şüpheli) işaretlenir: kayıtlı geçerli 200 kW korunur
    D_SIFIR = "ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,0,650\n2026-06-30T09:00:00Z,300,800\n"
    yaz, k = _karar(tmp_path, D_SIFIR, _kayitli())
    assert T8 not in yaz and k["ret_nedeni"] == {"isaretli:sifir_gunduz": 1} and k["ornek"]["reddedilen"][0]["yeni_guc_kw"] == 0.0
    yaz, k = _karar(tmp_path, D_SIFIR, {})
    assert yaz[T8]["power_kw"] == 0.0 and yaz[T8]["flag"] == "sifir_gunduz" and k["eklenen"] == 3, "kayıt yoksa gerçek sıfır işaretiyle yazılır"


def test_kayitli_satir_yoksa_isaretli_satir_eklenir(tmp_path):
    yaz, k = _karar(tmp_path, F_KAPASITE_USTU, {})
    assert k["eklenen"] == 3 and yaz[T8]["flag"] == "over_capacity"


# ------------------------------------------------------------------ 2. güç değişir, enerji yok, kayıtlı enerji kaybolacak → ret
def test_guc_degisip_dosyada_enerji_yoksa_kayitli_enerji_dusecekse_satir_reddedilir(tmp_path):
    kayitli = _kayitli(enerji=(95.0, 190.0, 285.0))
    yaz, k = _karar(tmp_path, C_REVIZE, kayitli)
    assert T8 not in yaz, "250 kW yazılırsa 190 kWh kaybolurdu: satır reddedilir"
    assert k["reddedilen"] == 1 and k["ret_nedeni"] == {"enerji_dusecek": 1} and k["eski_enerji_birakilan"] == 0
    assert k["ornek"]["reddedilen"] == [{"ts_utc": "2026-06-30T08:00:00Z", "neden": "enerji_dusecek", "korunan_guc_kw": 200.0, "korunan_isaret": "valid",
                                         "korunan_enerji_kwh": 190.0, "yeni_guc_kw": 250.0}]
    assert yaz[T7]["energy_kwh"] == 95.0 and yaz[T9]["energy_kwh"] == 285.0 and k["ayni"] == 2
    assert any("enerji" in m and ("alınmayacak" in m) for m in isv.karar_aciklamasi(k, uygulandi=False))


def test_guc_degisir_ama_dosyada_enerji_varsa_satir_yazilir(tmp_path):
    yaz, k = _karar(tmp_path, C_REVIZE_ENERJILI, _kayitli(enerji=(95.0, 190.0, 285.0)))
    assert yaz[T8]["power_kw"] == 250.0 and yaz[T8]["energy_kwh"] == 240.0 and k["reddedilen"] == 0 and k["degisen"] == 1


def test_guc_degisir_kayitli_enerji_yoksa_kaybedilecek_enerji_yok_satir_yazilir(tmp_path):
    yaz, k = _karar(tmp_path, C_REVIZE, _kayitli())
    assert yaz[T8]["power_kw"] == 250.0 and yaz[T8]["energy_kwh"] is None and k["reddedilen"] == 0 and k["degisen"] == 1


# ------------------------------------------------------------------ 3. önizleme = kayıt
def test_onizleme_ve_kayit_ayni_karar_fonksiyonunu_ayni_girdiyle_cagirir():
    on = inspect.getsource(isv.yukleme_onizle); kay = inspect.getsource(isv.yukle_ve_kaydet)
    kalip = r"yazim_karari\(df, mevcut_satirlar\(s, plant_id, df\), latitude=latitude, longitude=longitude\)"
    assert re.search(kalip, on) and re.search(kalip, kay), "iki yol da aynı saf karar fonksiyonunu aynı argümanlarla çağırmalı"
    assert "kullanilabilir_satir_denetle(df)" in on and "kullanilabilir_satir_denetle(df)" in kay


def test_aciklama_onizleme_ve_kayitta_ayni_sayilari_yalniz_kip_farkiyla_tasir(tmp_path):
    _, k = _karar(tmp_path, C_REVIZE, _kayitli(enerji=(95.0, 190.0, 285.0)))
    on, kay = isv.karar_aciklamasi(k, uygulandi=False), isv.karar_aciklamasi(k, uygulandi=True)
    assert len(on) == len(kay)
    sayi = lambda s: re.findall(r"\d+", s)   # noqa: E731
    assert [sayi(a) for a in on] == [sayi(b) for b in kay], "sayılar birebir; yalnız fiil kipi değişir"
