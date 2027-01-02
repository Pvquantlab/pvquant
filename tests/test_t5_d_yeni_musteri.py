"""T5-D — yeni müşteri kalibrasyonu aday akışı (SAF; sentetik). «Gerçek» üretim, bilinen η_BoS = 0,85 ile ürün fizik zincirinden kurulur
(+ %3 belirleyici gürültü); aday akışı yalnız künyeyi (kalibrasyonsuz) ve ölçümü görür. 0 / 7 / 14 / 30 / 90 gün ve daha uzun tarihçe test girdileridir."""
from __future__ import annotations

import ast
import inspect
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pvquant.services import calib_service as cs
from pvquant.services.degerlendirme import sentetik as sn
from pvquant.services.degerlendirme import yeni_musteri as ym

PLANT = sn.santral(1000.0, params_json={"izleyici": "sabit", "olcum_siniri": "inverter_ac"})
HAVA = sn.meteo("2026-04-01", 150)
ETA_GERCEK = 0.85


def _uretim(carpan: float = 1.0, gurultu: float = 0.03, tohum: int = 7) -> pd.Series:
    p = sn.model_ciktisi(HAVA, sn.plant_spec(PLANT, {"eta_bos": ETA_GERCEK}))["p_ac_kw"].astype(float)
    rng = np.random.default_rng(tohum)
    return (p * carpan * np.exp(rng.normal(0.0, gurultu, len(p)))).clip(lower=0.0)


URETIM = _uretim()


def _olcum(gun: int, seri: pd.Series = URETIM) -> pd.DataFrame | None:
    return None if gun == 0 else pd.DataFrame({"power_kw": seri.iloc[: gun * 24]})


@pytest.fixture(scope="module")
def sonuclar():
    return {g: ym.aday_degerlendir(PLANT, _olcum(g), HAVA if g else None) for g in (0, 7, 14, 30, 90, 150)}


def test_olcumsuz_yeni_santral_parametreler_yeterliyse_mod_a_ile_baslar(sonuclar):
    r = sonuclar[0]
    assert r["onerilen_mod"] == "A" and r["kullanilabilir"] == {"saat": 0, "gun": 0, "gecerli_saat": 0, "takvim_gunu": 0}
    assert r["eksik_kanit"] == ["gerçek üretim ölçümü"] and "Mod B adayı mevcut kapıyla" in r["sonraki_adim"] and r["aday"] is None
    assert not [s for s in r["sorunlar"] if s["duzey"] == "engel"] and r["yazma"].startswith("yok")


@pytest.mark.parametrize("gun", [7, 14, 30])
def test_kisa_tarihcede_mod_yukseltilmez_neden_ve_sonraki_adim_verilir(sonuclar, gun):
    r = sonuclar[gun]
    assert r["onerilen_mod"] == "A" and r["kullanilabilir"]["gun"] == gun and r["kullanilabilir"]["saat"] > 0
    assert r["aday"]["kapi"]["gecti"] is False and r["neden"] and r["sonraki_adim"]
    assert r["c_golge"]["uygun"] is False


def test_doksan_gunde_aday_mod_b_mevcut_kapidan_gecer_ve_parametreyi_geri_bulur(sonuclar):
    r = sonuclar[90]
    a = r["aday"]
    assert r["onerilen_mod"] == "B" and a["kapi"] == {"gecti": True, "sebep": "kapı geçti", "kural": "calib_service.mod_b_kapisi (eşikler değişmedi)"}
    assert a["eta_bos"] == pytest.approx(ETA_GERCEK, abs=0.02) and a["temiz_gunduz_saat"] >= cs.MOD_B_ASGARI_SAAT
    assert a["holdout"]["wmape_holdout_pct"] < 10 and a["holdout"]["holdout_saat"] >= cs.MOD_B_HOLDOUT_ASGARI_SAAT
    assert "kayıt yazmaz" in r["sonraki_adim"]


def test_uzun_tarihcede_c_yalniz_golge_degerlendirmesine_aday_mod_c_onerilmez(sonuclar):
    r = sonuclar[150]
    assert r["onerilen_mod"] == "B" and r["c_golge"]["uygun"] is True and r["c_golge"]["temiz_gunduz_saat"] >= ym.MOD_C_ASGARI_TEMIZ_SAAT
    assert "GÖLGE" in r["c_golge"]["neden"] and "ayrı onay" in r["c_golge"]["neden"]
    assert all(s[g]["onerilen_mod"] != "C" for s in (sonuclar,) for g in s)
    assert "min_hours = 500" in Path(inspect.getsourcefile(__import__("pvquant.models_v2.hybrid_residual", fromlist=["x"]))).read_text(encoding="utf-8")


def test_yalniz_gun_sayisi_mod_yukseltmez_dusuk_gunesli_saat():
    o = _olcum(90)
    bayrak = pd.Series("valid", index=o.index)
    gunduz = o.index[o["power_kw"] > 20.0]
    bayrak.loc[gunduz[60:]] = "kisinti"                     # 90 takvim günü var ama yalnız 60 geçerli gündüz saati
    r = ym.aday_degerlendir(PLANT, o.assign(flag=bayrak), HAVA)
    assert r["kullanilabilir"]["takvim_gunu"] == 90 and r["kullanilabilir"]["saat"] == 60 < cs.MOD_B_ASGARI_SAAT
    assert r["onerilen_mod"] == "A" and r["aday"]["kapi"]["gecti"] is False


def test_yinelenen_veri_ayni_degerse_sonuc_ayni_celiskiliyse_cikarilir(sonuclar):
    o = _olcum(90)
    kopya = pd.concat([o, o.iloc[100:160]])
    r = ym.aday_degerlendir(PLANT, kopya, HAVA)
    assert r["olcum"]["yinelenen_satir"] == 120 and r["olcum"]["celiskili_damga"] == 0
    assert r["aday"]["parmak_izi"] == sonuclar[90]["aday"]["parmak_izi"], "aynı değerli yinelenen satır sonucu değiştirmemeli"
    bozuk = o.iloc[100:160].copy()
    bozuk["power_kw"] = bozuk["power_kw"] + 400.0
    r2 = ym.aday_degerlendir(PLANT, pd.concat([bozuk, o]), HAVA)
    assert r2["olcum"]["celiskili_damga"] == 60 and any(s["kod"] == "yinelenen_veri" for s in r2["sorunlar"])
    assert r2["olcum"]["gecerli_saat"] == 90 * 24 - 60       # çelişkili saatler ne sıfır ne «doğru» sayıldı


def test_cihaz_degisimi_suphesinde_aday_onerilmez():
    seri = URETIM.copy()
    seri.iloc[45 * 24:] = seri.iloc[45 * 24:] * 0.55         # 45. günden sonra üretim düzeyi kalıcı düşüyor
    r = ym.aday_degerlendir(PLANT, _olcum(90, seri), HAVA)
    cd = r["cihaz_degisimi"]
    assert cd["durum"] == "suphe" and cd["tarih"] == "2026-05-16" and cd["sonraki_oran"] < cd["onceki_oran"]
    assert any(s["kod"] == "cihaz_degisimi_suphesi" for s in r["sorunlar"]) and r["onerilen_mod"] == "A"
    assert "teyit" in r["neden"] or "kapıdan geçmedi" in r["neden"]
    assert ym.aday_degerlendir(PLANT, _olcum(90), HAVA)["cihaz_degisimi"]["durum"] == "yok"


@pytest.mark.parametrize("degisim,kod", [({"capacity_kwp": 300.0}, "kapasite_hatali"), ({"capacity_kwp": 6000.0}, "kapasite_hatali")])
def test_hatali_kapasite_engeldir_aday_uydurulmaz(degisim, kod):
    r = ym.aday_degerlendir({**PLANT, **degisim}, _olcum(90), HAVA)
    assert [s["kod"] for s in r["sorunlar"] if s["duzey"] == "engel"] == [kod] and r["aday"] is None and r["onerilen_mod"] == "A"
    assert "kalibrasyona alınmaz" in r["sonraki_adim"]


@pytest.mark.parametrize("carpan,metin", [(1000.0, "W olabilir"), (0.001, "MW olabilir")])
def test_birim_hatasi_yakalanir(carpan, metin):
    r = ym.aday_degerlendir(PLANT, _olcum(30, URETIM * carpan), HAVA)
    s = [x for x in r["sorunlar"] if x["kod"] == "birim_hatasi"]
    assert len(s) == 1 and metin in s[0]["mesaj"] and r["aday"] is None


@pytest.mark.parametrize("degisim,kod", [({"capacity_kwp": None}, "kapasite_eksik"), ({"tz": None}, "saat_dilimi_eksik"), ({"tz": "Mars/Olympus"}, "saat_dilimi_eksik"),
                                         ({"tilt": None}, "egim_eksik"), ({"azimuth": 400.0}, "yon_eksik"), ({"lat": None}, "konum_eksik"),
                                         ({"params_json": {"izleyici": "cift_eksen"}}, "izleyici_gecersiz")])
def test_eksik_zorunlu_bilgi_kullaniciya_bildirilir(degisim, kod):
    r = ym.aday_degerlendir({**PLANT, **degisim}, _olcum(90), HAVA)
    assert kod in r["eksik_kanit"] and r["onerilen_mod"] is None and "tamamlayın" in r["sonraki_adim"]
    assert next(s for s in r["sorunlar"] if s["kod"] == kod)["duzey"] == "engel"


def test_varsayilanla_calisan_alanlar_uyaridir_olcum_siniri_ve_izleyici():
    r = ym.aday_degerlendir({**PLANT, "params_json": {}}, None)
    kodlar = {s["kod"]: s["duzey"] for s in r["sorunlar"]}
    assert kodlar == {"izleyici_varsayilan": "uyari", "olcum_siniri_eksik": "uyari"} and r["onerilen_mod"] == "A"
    tek = ym.aday_degerlendir({**PLANT, "tilt": None, "params_json": {"izleyici": "tek_eksen", "olcum_siniri": "pcc_net"}}, None)
    assert tek["onerilen_mod"] == "A" and not tek["sorunlar"]      # izleyicide sabit eğim zorunlu değil


def test_var_olan_iyi_model_zayif_adayla_degistirilmez():
    gurultulu = _uretim(gurultu=0.25, tohum=11)
    mevcut = {"mode": "B", "kalibrasyon_id": "mevcut-kal", "holdout_wmape_pct": 2.0}
    r = ym.aday_degerlendir(PLANT, _olcum(90, gurultulu), HAVA, mevcut=mevcut)
    assert r["aday"]["kapi"]["gecti"] is False and "challenger" in r["aday"]["kapi"]["sebep"]
    assert r["onerilen_mod"] == "B" and "etkin kalibrasyon korunur" in r["neden"] and r["mevcut"] == mevcut
    serbest = ym.aday_degerlendir(PLANT, _olcum(90, gurultulu), HAVA)           # etkin kalibrasyon yokken aynı aday mutlak tavanla değerlendirilir
    assert serbest["aday"]["holdout"]["wmape_holdout_pct"] > 2.0 + cs.MOD_B_CHALLENGER_TOLERANS_PT


def test_artan_pencerede_gelecek_olcumleri_gecmis_parametre_ve_tahmini_degistirmez():
    o = _olcum(120)
    temel = ym.artan_pencere(PLANT, o, HAVA, kesim_gunleri=(0, 7, 14, 30, 90))
    assert [s["onerilen_mod"] for s in temel] == ["A", "A", "A", "A", "B"]
    assert temel[-1]["ileri"]["wmape_pct"] < temel[-2]["ileri"]["wmape_pct"], "kalibre aday ileri dilimde kalibrasyonsuz fizikten iyi olmalı (sentetikte)"
    gelecek = o.copy()
    gelecek.loc[gelecek.index >= gelecek.index.min() + pd.Timedelta(days=30), "power_kw"] *= 3.0     # 30. günden SONRAKİ ölçümler değişti
    yeni = ym.artan_pencere(PLANT, gelecek, HAVA, kesim_gunleri=(0, 7, 14, 30, 90))
    for i in range(4):                                         # 0, 7, 14, 30. gün kesimleri: öneri, aday parametresi ve ileri TAHMİN aynı
        assert yeni[i]["onerilen_mod"] == temel[i]["onerilen_mod"] and yeni[i]["aday_parmak_izi"] == temel[i]["aday_parmak_izi"]
        assert (yeni[i]["ileri"] or {}).get("tahmin_parmak_izi") == (temel[i]["ileri"] or {}).get("tahmin_parmak_izi")
    assert yeni[4]["aday_parmak_izi"] != temel[4]["aday_parmak_izi"]     # 90. gün kesimi değişen veriyi görür (denetim duyarlı)
    assert yeni[3]["ileri"]["wmape_pct"] != temel[3]["ileri"]["wmape_pct"]   # hata ölçümü gerçekleşenle değişir; tahmin değişmez


def test_bolge_bilgisi_katsayi_aktarimi_icin_kullanilmaz():
    agac = ast.parse(Path(inspect.getsourcefile(ym)).read_text(encoding="utf-8"))
    iceri = {(n.module or "") for n in ast.walk(agac) if isinstance(n, ast.ImportFrom)} | {a.name for n in ast.walk(agac) if isinstance(n, ast.Import) for a in n.names}
    assert not any(k in m for m in iceri for k in ("kanit_service", "atlas_service", "bolgesel_meteo")), "aday akışı bölgesel kanıt/atlas okumamalı"
    uzak = ym.aday_degerlendir({**PLANT, "lat": 41.0, "lon": 29.0}, None)           # başka bölge: yalnız künye denetlenir, katsayı gelmez
    assert uzak["onerilen_mod"] == "A" and uzak["aday"] is None and "yalnız bu santralin" in uzak["bolge_katsayisi_aktarimi"]


def test_aralik_saatlik_degilse_ve_bosluk_varsa_bildirilir():
    ceyrek = pd.DataFrame({"power_kw": 100.0}, index=pd.date_range("2026-04-01", periods=400, freq="15min", tz="UTC"))
    r = ym.aday_degerlendir(PLANT, ceyrek, HAVA)
    assert any(s["kod"] == "aralik_saatlik_degil" and s["duzey"] == "engel" for s in r["sorunlar"]) and r["aday"] is None
    o = _olcum(30)
    delik = o.drop(o.index[200:400])
    r2 = ym.aday_degerlendir(PLANT, delik, HAVA)
    assert r2["olcum"]["eksik_saat"] == 200 and r2["olcum"]["en_uzun_bosluk_saat"] == 200 and any(s["kod"] == "veri_boslugu" for s in r2["sorunlar"])
