"""T4.5-B (D06-03, D06-04) — yeniden yükleme kararı, VERİTABANSIZ. Yalnız sentetik veri.

Kural: dosyadaki boş, okunamayan ya da dosyada hiç bulunmayan alan kayıtlı geçerli değeri silemez; gerçek sıfır bir ölçümdür.
Beklenenler girdiden elle hesaplanır; ürün çıktısından kopyalanmaz. Okuma hattı gerçek `ingest_file` ile çalışır."""
from __future__ import annotations

import pandas as pd
import pytest

from pvquant.io.ingestion.pipeline import ingest_file
from pvquant.services import ingest_service as isv

LAT, LON = 37.87, 32.49
T7, T8, T9 = (pd.Timestamp(f"2026-06-30 0{h}:00", tz="UTC") for h in (7, 8, 9))
A_ILK = "ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,200,650\n2026-06-30T09:00:00Z,300,800\n"
B_BOS = "ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,,650\n2026-06-30T09:00:00Z,300,800\n"
C_REVIZE = "ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,250\n2026-06-30T09:00:00Z,300\n"
D_SIFIR = "ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,0,650\n2026-06-30T09:00:00Z,300,800\n"
E_BOZUK = "ts_utc,power_kw,poa_wm2\n2026-06-30T07:00:00Z,100,450\n2026-06-30T08:00:00Z,gecersiz,650\n2026-06-30T09:00:00Z,300,800\n"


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


# ------------------------------------------------------------------ D06-04: boş hücre «eksik», bozuk metin «okunamayan»
def test_bos_guc_hucresi_eksik_bozuk_metin_okunamayan_ikisi_de_sifir_degil(tmp_path):
    """Eski: saatlik dosyada ikisi de `unparseable` («okunamayan») alırdı; kullanıcı bilerek boş bıraktığı hücreyi bozuk sanardı."""
    b, e = _oku(tmp_path, B_BOS), _oku(tmp_path, E_BOZUK, "e.csv")
    assert list(b["flag"]) == ["valid", "eksik", "valid"] and list(e["flag"]) == ["valid", "unparseable", "valid"]
    assert pd.isna(b.loc[T8, "power_kw"]) and pd.isna(e.loc[T8, "power_kw"]), "boş ve bozuk değer 0'a dönmez"
    assert list(b.loc[[T7, T9], "power_kw"]) == [100.0, 300.0] and list(e.loc[[T7, T9], "power_kw"]) == [100.0, 300.0], "komşu saatler bozulmadı"


def test_alt_saatlik_dosyada_tum_hucreleri_bos_saat_eksik_bir_hucresi_bozuk_saat_okunamayan(tmp_path):
    satir = ["ts_utc,power_kw"]
    for dk in (0, 15, 30, 45):
        satir += [f"2026-06-30T07:{dk:02d}:00Z,100", f"2026-06-30T08:{dk:02d}:00Z,", f"2026-06-30T09:{dk:02d}:00Z,{'bozuk' if dk == 0 else ''}",
                  f"2026-06-30T10:{dk:02d}:00Z,300"]
    df = _oku(tmp_path, "\n".join(satir) + "\n")
    assert list(df["flag"]) == ["valid", "eksik", "unparseable", "valid"]
    assert df["power_kw"].isna().tolist() == [False, True, True, False]


# ------------------------------------------------------------------ kabul tablosu A–E (01_KABUL.md), kayıtlı durum A
def test_ilk_yukleme_hepsi_eklenir_toplam_600(tmp_path):
    yaz, k = _karar(tmp_path, A_ILK, {})
    assert (k["satir"], k["yazilan"], k["eklenen"], k["degisen"], k["ayni"], k["korunan"], k["reddedilen"]) == (3, 3, 3, 0, 0, 0, 0)
    assert sum(v["power_kw"] for v in yaz.values()) == 600.0 and yaz[T8]["poa_wm2"] == 650.0


@pytest.mark.parametrize("metin,neden", [(B_BOS, "guc_bos"), (E_BOZUK, "guc_okunamadi")])
def test_B_ve_E_bos_ya_da_bozuk_guc_kayitli_200_kw_i_ezmez_satir_nedeniyle_reddedilir(tmp_path, metin, neden):
    yaz, k = _karar(tmp_path, metin, _kayitli())
    assert T8 not in yaz, "riskli satır yazılacaklar arasında yok: kayıtlı satırın tamamı (güç, bayrak, kaynak, parti) olduğu gibi kalır"
    assert (k["eklenen"], k["degisen"], k["ayni"], k["reddedilen"], k["yazilan"]) == (0, 0, 2, 1, 2)
    assert k["ret_nedeni"] == {neden: 1}
    assert k["ornek"]["reddedilen"] == [{"ts_utc": "2026-06-30T08:00:00Z", "neden": neden, "korunan_guc_kw": 200.0, "korunan_isaret": "valid"}]
    assert yaz[T7]["power_kw"] == 100.0 and yaz[T9]["power_kw"] == 300.0, "geçersiz satır komşu saatleri bozmadı"
    for uygulandi, soz in ((False, "alınmayacak"), (True, "alınmadı")):
        metinler = isv.karar_aciklamasi(k, uygulandi=uygulandi)
        assert any(isv.RET_NEDENI[neden] in m and soz in m and "2026-06-30T08:00:00Z" in m for m in metinler), metinler


def test_C_isinim_sutunu_olmayan_revizyon_gucu_gunceller_kayitli_isinimi_korur_ikinci_yukleme_net_degisiklik_yapmaz(tmp_path):
    yaz, k = _karar(tmp_path, C_REVIZE, _kayitli())
    assert [yaz[t]["power_kw"] for t in (T7, T8, T9)] == [100.0, 250.0, 300.0] and sum(v["power_kw"] for v in yaz.values()) == 650.0
    assert [yaz[t]["poa_wm2"] for t in (T7, T8, T9)] == [450.0, 650.0, 800.0], "dosyada olmayan ışınım kayıtlı değerle korundu"
    assert (k["eklenen"], k["degisen"], k["ayni"], k["korunan"], k["reddedilen"]) == (0, 1, 2, 3, 0) and k["korunan_alan"] == {"poa_wm2": 3}
    assert k["ornek"]["degisen"] == [{"ts_utc": "2026-06-30T08:00:00Z", "alanlar": {"power_kw": [200.0, 250.0]}}]
    # ikinci yükleme: kayıtlı durum artık ilk yüklemenin sonucu
    yaz2, k2 = _karar(tmp_path, C_REVIZE, _kayitli(guc=(100.0, 250.0, 300.0)))
    assert (k2["eklenen"], k2["degisen"], k2["ayni"], k2["reddedilen"]) == (0, 0, 3, 0) and k2["ornek"]["degisen"] == []
    assert [yaz2[t]["poa_wm2"] for t in (T7, T8, T9)] == [450.0, 650.0, 800.0]


def test_D_gercek_sifir_olcumdur_yazilir_ham_enerji_400(tmp_path):
    # T4.5-Ek (21.12.2026, ürün sahibi kararı): ışınım 650 W/m² iken tam sıfır okuma hattında 'sifir_gunduz' (ŞÜPHELİ) işaretlenir; şüpheli
    # işaretli yeni satır kayıtlı GEÇERLİ 200 kW'ı ezmez (reddedilir). Kayıt yoksa ya da kayıt geçerli değilse değer 0 olarak, işaretiyle saklanır.
    yaz, k = _karar(tmp_path, D_SIFIR, _kayitli())
    assert T8 not in yaz and (k["degisen"], k["ayni"], k["reddedilen"]) == (0, 2, 1) and k["ret_nedeni"] == {"isaretli:sifir_gunduz": 1}
    yaz, k = _karar(tmp_path, D_SIFIR, {})
    assert yaz[T8]["power_kw"] == 0.0 and yaz[T8]["power_kw"] is not None and sum(v["power_kw"] for v in yaz.values()) == 400.0 and k["eklenen"] == 3
    assert yaz[T8]["flag"] == "sifir_gunduz", "kalite kuralı değişmedi: ışınım 650 W/m² iken tam sıfır şüpheli işaretlenir, değer yine 0 olarak saklanır"


# ------------------------------------------------------------------ tutarlılık: enerji çifti, bayrak, kısıntı, kaynak
def test_enerji_gucle_cifttir_guc_ayniysa_korunur_guc_degistiyse_tasinmaz_ve_sayilir(tmp_path):
    kayitli = _kayitli(enerji=(95.0, 190.0, 285.0))
    ayni_guc = "ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,200\n2026-06-30T09:00:00Z,300\n"
    yaz, k = _karar(tmp_path, ayni_guc, kayitli)
    assert [yaz[t]["energy_kwh"] for t in (T7, T8, T9)] == [95.0, 190.0, 285.0] and k["korunan_alan"] == {"energy_kwh": 3, "poa_wm2": 3}
    assert (k["degisen"], k["ayni"], k["eski_enerji_birakilan"]) == (0, 3, 0)
    yaz, k = _karar(tmp_path, C_REVIZE, kayitli)
    # T4.5-Ek (21.12.2026, ürün sahibi kararı): 190 kWh, 250 kW ile tutarsız olurdu ve kaybolurdu → satır REDDEDİLİR (eskiden enerji sessizce düşüyordu)
    assert T8 not in yaz and k["reddedilen"] == 1 and k["ret_nedeni"] == {"enerji_dusecek": 1} and k["eski_enerji_birakilan"] == 0
    assert yaz[T7]["energy_kwh"] == 95.0 and yaz[T9]["energy_kwh"] == 285.0 and k["ornek"]["degisen"] == []
    assert any("enerji" in m and "alınmadı" in m for m in isv.karar_aciklamasi(k, uygulandi=True))


def test_korunan_isinimla_sifir_guc_bayragi_yeniden_degerlendirilir(tmp_path):
    """Eski (D06-03, R05): ışınımsız yeniden yükleme hem ışınımı siliyor hem şüpheli sıfırı «geçerli»ye çeviriyordu."""
    isinimsiz_sifir = "ts_utc,power_kw\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,0\n2026-06-30T09:00:00Z,300\n"
    assert list(_oku(tmp_path, isinimsiz_sifir)["flag"]) == ["valid", "valid", "valid"], "dosyanın kendi içinde ışınım yok: kural koşmaz"
    yaz, k = _karar(tmp_path, isinimsiz_sifir, _kayitli(guc=(100.0, 0.0, 300.0), flag=("valid", "sifir_gunduz", "valid")))
    assert yaz[T8]["poa_wm2"] == 650.0 and yaz[T8]["flag"] == "sifir_gunduz" and k["isaret_yeniden_degerlendirilen"] == 1
    assert (k["degisen"], k["ayni"]) == (0, 3), "bayrak ile korunan ışınım tutarlı: net değişiklik yok"
    # ışınım eşiğin altındaysa (150 W/m²) sıfır şüpheli sayılmaz
    yaz, k = _karar(tmp_path, isinimsiz_sifir, _kayitli(guc=(100.0, 0.0, 300.0), isinim=(450.0, 150.0, 800.0)))
    assert yaz[T8]["flag"] == "valid" and k["isaret_yeniden_degerlendirilen"] == 0


def test_kisinti_isareti_yeni_gecerli_satirla_silinmez_ve_degisiklik_sayilmaz(tmp_path):
    yaz, k = _karar(tmp_path, A_ILK, _kayitli(flag=("valid", "kisinti", "valid")))
    assert yaz[T8]["flag"] == "kisinti" and (k["degisen"], k["ayni"]) == (0, 3)


def test_kayitli_gucu_olmayan_saate_bos_guc_yazilabilir_kaybedilecek_olcum_yok(tmp_path):
    yaz, k = _karar(tmp_path, B_BOS, _kayitli(guc=(100.0, None, 300.0), flag=("valid", "unparseable", "valid")))
    assert T8 in yaz and yaz[T8]["power_kw"] is None and yaz[T8]["flag"] == "eksik" and k["reddedilen"] == 0
    assert k["ornek"]["degisen"] == [{"ts_utc": "2026-06-30T08:00:00Z", "alanlar": {"flag": ["unparseable", "eksik"], "kapsama_dk": [60, None]}}]


def test_siniflar_birbirini_dislar_toplami_dosyadaki_saat_sayisidir(tmp_path):
    karisik = ("ts_utc,power_kw\n2026-06-30T06:00:00Z,50\n2026-06-30T07:00:00Z,100\n2026-06-30T08:00:00Z,\n2026-06-30T09:00:00Z,310\n"
               "2026-06-30T10:00:00Z,abc\n")
    _, k = _karar(tmp_path, karisik, _kayitli())
    assert (k["satir"], k["eklenen"], k["degisen"], k["ayni"], k["reddedilen"], k["yazilan"]) == (5, 2, 1, 1, 1, 4)
    assert k["eklenen"] + k["degisen"] + k["ayni"] + k["reddedilen"] == k["satir"] and k["yazilan"] == k["satir"] - k["reddedilen"]
    assert k["korunan"] == 2 and k["korunan"] <= k["degisen"] + k["ayni"]


def test_ornek_listeleri_sinirlidir_sayimlar_tamdir(tmp_path):
    saatler = pd.date_range("2026-06-01 00:00", periods=72, freq="1h", tz="UTC")
    mevcut = {t: {"ts_utc": t, "power_kw": 10.0, "energy_kwh": None, "poa_wm2": None, "t_air": None, "t_module": None, "wind_ms": None,
                  "flag": "valid", "kapsama_dk": 60, "kaynak": "scada_dosya"} for t in saatler}
    df = pd.DataFrame({"power_kw": [float("nan")] * 30 + [20.0] * 42, "flag": ["eksik"] * 30 + ["valid"] * 42, "kapsama_dk": [float("nan")] * 30 + [60.0] * 42},
                      index=saatler)
    yaz, k = isv.yazim_karari(df, mevcut)
    assert (k["reddedilen"], k["degisen"], len(yaz)) == (30, 42, 42)
    assert len(k["ornek"]["reddedilen"]) == isv.KARAR_ORNEK_SINIRI == len(k["ornek"]["degisen"])
