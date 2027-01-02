"""T4.5-Ek (21.12.2026) — yeniden yükleme ek kuralları, GERÇEK API + TimescaleDB; yalnız sentetik veri. Düzenek `test_db_t45_b_scada_tekrar_yukleme`.

1. Sayısal ama geçersiz işaretli (kapasite üstü) satır kayıtlı geçerli ölçümü ezmez: DB'de 200 kW kalır; önizleme ve kayıt aynı kararı verir.
2. Güç değişir, dosyada enerji yok, kayıtlı enerji var → satır reddedilir; DB'deki güç ve enerji aynen kalır.
3. Gerçek sıfır geçerli ölçümdür: enerji kolonlu dosyadan yazılan geçerli 0 kW, sonraki işaretli satırla ezilmez."""
from __future__ import annotations

import pytest

from test_db_t45_b_scada_tekrar_yukleme import A_ILK, T7, T8, T9, _onizle_sonra_yukle, _say, ortam  # noqa: F401 — fixture içe aktarımı

F_KAPASITE_USTU = b"ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,5000,650\n2026-06-30T09:00:00Z,300,800\n"
A_ENERJILI = b"ts_utc,power_kw,energy_kwh,poa_wm2\n2026-06-30T07:00:00Z,100,95,450\n2026-06-30T08:00:00Z,200,190,650\n2026-06-30T09:00:00Z,300,285,800\n"
C_REVIZE = b"ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,250\n2026-06-30T09:00:00Z,300\n"
A_SIFIR_ENERJILI = b"ts_utc,power_kw,energy_kwh\n2026-06-30T07:00:00Z,100,95\n2026-06-30T08:00:00Z,0,0\n2026-06-30T09:00:00Z,300,285\n"


@pytest.mark.usefixtures("ortam")
def test_db_isaretli_satir_kayitli_gecerli_olcumu_ezmez_onizleme_kayitla_ayni(ortam):
    o = ortam
    o.yukle(A_ILK)
    once = o.satirlar()
    assert once.loc[T8, "power_kw"] == 200.0 and once.loc[T8, "flag"] == "valid"
    pv = o.onizle(F_KAPASITE_USTU)
    assert pv["karar"]["ret_nedeni"] == {"isaretli:over_capacity": 1} and pv["karar"]["reddedilen"] == 1
    _onizle_sonra_yukle(o, F_KAPASITE_USTU)
    sonra = o.satirlar()
    assert sonra.loc[T8, "power_kw"] == 200.0 and sonra.loc[T8, "flag"] == "valid" and sonra.loc[T8, "poa_wm2"] == 650.0, "işaretli 5000 kW yazılmadı; kayıtlı satır olduğu gibi"
    assert sonra.loc[T7, "power_kw"] == 100.0 and sonra.loc[T9, "power_kw"] == 300.0
    assert o.haziran_mwh() == pytest.approx(0.6, abs=1e-6), "aylık toplam 100+200+300 kWh"


@pytest.mark.usefixtures("ortam")
def test_db_guc_degisip_enerji_yoksa_satir_reddedilir_kayitli_enerji_korunur(ortam):
    o = ortam
    o.yukle(A_ENERJILI)
    once = o.satirlar()
    assert once.loc[T8, "energy_kwh"] == 190.0
    pv = o.onizle(C_REVIZE)
    assert pv["karar"]["ret_nedeni"] == {"enerji_dusecek": 1} and pv["karar"]["eski_enerji_birakilan"] == 0
    assert any("enerji" in m for m in pv["karar"]["aciklama"])
    _onizle_sonra_yukle(o, C_REVIZE)
    sonra = o.satirlar()
    assert sonra.loc[T8, "power_kw"] == 200.0 and sonra.loc[T8, "energy_kwh"] == 190.0, "250 kW yazılmadı; 190 kWh korundu"
    assert sonra.loc[T7, "energy_kwh"] == 95.0 and sonra.loc[T9, "energy_kwh"] == 285.0, "güç aynı: enerji taşındı"


@pytest.mark.usefixtures("ortam")
def test_db_gecerli_gercek_sifir_korunur(ortam):
    o = ortam
    o.yukle(A_SIFIR_ENERJILI)   # ışınım sütunu yok → 08:00 geçerli (valid) gerçek sıfır olarak kaydedilir
    once = o.satirlar()
    assert once.loc[T8, "power_kw"] == 0.0 and once.loc[T8, "flag"] == "valid"
    y = o.yukle(F_KAPASITE_USTU)
    assert y["karar"]["ret_nedeni"] == {"isaretli:over_capacity": 1}
    sonra = o.satirlar()
    assert sonra.loc[T8, "power_kw"] == 0.0 and sonra.loc[T8, "flag"] == "valid", "geçerli gerçek sıfır işaretli satırla ezilmez"
