"""T5-C — G4-P4 tahmin hatasının nedenleri (SAF; sentetik). «Gerçek» üretim ürün fizik zinciriyle bilinen bir hava serisinden kurulur;
tahmin, bilinen bir bozulma eklenmiş hava serisiyle AYNI sabit modelden gelir. Her senaryoda beklenen neden önceden bilinir."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.services.degerlendirme import hata_nedeni as hn
from pvquant.services.degerlendirme import sentetik as sn

PLANT = sn.santral(1000.0)
SPEC = sn.plant_spec(PLANT, {"eta_bos": 0.9})
GERCEK_HAVA = sn.meteo("2026-05-01", 30)
TEMIZ = sn.model_ciktisi(GERCEK_HAVA, SPEC)
POA = TEMIZ[hn._poa_kolonu(TEMIZ)]
GUC = TEMIZ["p_ac_kw"]


def _olcum(guc=GUC, poa=POA, **ek) -> pd.DataFrame:
    d = {"power_kw": guc}
    if poa is not None:
        d["poa_wm2"] = poa
    return pd.DataFrame({**d, **ek})


def _calistir(olcum, hava=GERCEK_HAVA):
    return hn.hata_nedenleri(olcum, hava, SPEC, kapasite_kwp=1000.0)


def _toplamsal(r):
    assert abs(r["toplamsal_kontrol_kwh"]) < 1e-6, "bileşenler kalanla birlikte asıl farkı vermeli"
    assert sum(r["bilesenler_kwh"].values()) == pytest.approx(r["toplam_hata_kwh"], abs=1e-6)
    for kirilim in (r["saatlik"], r["aylik"], r["berraklik"]["kusaklar"]):
        assert sum(v["toplam_hata_kwh"] for v in kirilim.values()) == pytest.approx(r["toplam_hata_kwh"], abs=1e-6)
        assert sum(v["saat"] for v in kirilim.values()) == r["saat"]["gunduz"]


def test_temiz_kontrol_belirgin_neden_yok():
    r = _calistir(_olcum())
    _toplamsal(r)
    assert abs(r["toplam_hata_kwh"]) < 1e-6 and r["baskin_neden"] is None and "belirgin hata nedeni yok" in r["hukum"]
    assert r["zaman_hizasi"]["uretim_olcumu"]["kanit"] == "yok" and r["saat"]["kesinti_kisinti"] == 0
    assert r["yan_etki"].startswith("yok")


def test_bilinen_isinim_hatasi_isinim_bilesenine_yazilir():
    ghi = GERCEK_HAVA.ghi.copy()
    bulutlu = GERCEK_HAVA.cloud_cover > 40
    ghi[bulutlu] = ghi[bulutlu] * 1.5                      # hava tahmini bulutlu saatleri %50 fazla görüyor
    r = _calistir(_olcum(), sn.meteo_kopya(GERCEK_HAVA, ghi=ghi))
    _toplamsal(r)
    b = r["bilesenler_kwh"]
    assert r["toplam_hata_kwh"] > 1000 and b["isinim"] == pytest.approx(r["toplam_hata_kwh"], rel=1e-6)
    assert abs(b["santral_kalan"]) < 1e-6 and b["kesinti_kisinti"] == 0 and b["ayristirilamayan"] == 0
    assert r["baskin_neden"] == "isinim_ve_hava_tahmini"
    k = r["berraklik"]["kusaklar"]
    assert r["berraklik"]["kaynak"] == "olculmus_poa" and abs(k["berrak"]["isinim_kwh"]) < 1e-6 < k["bulutlu"]["isinim_kwh"] + k["parcali"]["isinim_kwh"]


def test_uretim_dususu_santral_tarafina_yazilir_isinima_degil():
    r = _calistir(_olcum(guc=GUC * 0.85))                  # santral %15 düşük üretiyor (ışınım doğru)
    _toplamsal(r)
    b = r["bilesenler_kwh"]
    assert abs(b["isinim"]) < 1e-6 and b["santral_kalan"] == pytest.approx(float(GUC.sum()) * 0.15, rel=0.01)
    assert r["baskin_neden"] == "santral_kayiplari_kalan" and r["sapma_pct"] == pytest.approx(15.0 / 0.85, rel=0.01)
    assert "açıklanamayan kalan" in next(n for n in r["nedenler"] if n["neden"] == "santral_kayiplari_kalan")["gerekce"]


def test_kesinti_ve_kisinti_saatleri_ayri_kovaya_duser():
    guc = GUC.copy()
    parlak = POA[POA > 600].index[:12]
    guc.loc[parlak] = 0.0                                  # 12 parlak saatte üretim yok (kesinti)
    r = _calistir(_olcum(guc=guc))
    _toplamsal(r)
    assert r["saat"]["kesinti_kisinti"] == 12
    assert r["bilesenler_kwh"]["kesinti_kisinti"] == pytest.approx(float(GUC.loc[parlak].sum()), rel=1e-6)
    assert abs(r["bilesenler_kwh"]["santral_kalan"]) < 1e-6 and r["baskin_neden"] == "kesinti_kisinti"
    # olay kaydı işareti (kısıntı %30): oran 0,5'in üstünde kalsa da kanıtlı saat kesinti/kısıntı kovasına gider
    kis = POA[POA > 600].index[20:26]
    guc2 = GUC.copy()
    guc2.loc[kis] = guc2.loc[kis] * 0.7
    r2 = _calistir(_olcum(guc=guc2, kesinti=pd.Series(GUC.index.isin(kis), index=GUC.index)))
    _toplamsal(r2)
    assert r2["saat"]["kesinti_kisinti"] == 6 and r2["bilesenler_kwh"]["kesinti_kisinti"] == pytest.approx(float(GUC.loc[kis].sum()) * 0.3, rel=1e-6)


def test_bir_saat_kayma_raporlanir_veri_kaydirilmaz():
    kaymis = GUC.shift(1)                                  # ölçüm damgaları bir saat geç
    olcum = _olcum(guc=kaymis)
    once = olcum.copy()
    r = _calistir(olcum)
    _toplamsal(r)
    z = r["zaman_hizasi"]["uretim_olcumu"]
    assert z["kanit"] == "var" and z["gecikme_saat"] == 1 and z["gecikmeler"]["+1"]["wmape_pct"] == pytest.approx(0.0, abs=1e-6)
    assert r["baskin_neden"] == "zaman_kaymasi" and "kayma düzeltilmeden" in r["hukum"]
    assert r["zaman_hizasi"]["isinim"]["kanit"] == "yok"   # ışınım ölçümü yerinde; kayan üretim damgası
    pd.testing.assert_frame_equal(olcum, once)             # girdi değişmedi (otomatik kaydırma yok)
    assert "kaydırılmadı" in r["yan_etki"]


def test_eksik_sensor_neden_belirsiz_kalir_kok_neden_atanmaz():
    ghi = GERCEK_HAVA.ghi * 1.2
    r = _calistir(_olcum(poa=None), sn.meteo_kopya(GERCEK_HAVA, ghi=ghi))
    _toplamsal(r)
    assert r["olculmus_poa"]["durum"] == "yok" and r["baskin_neden"] is None and "neden belirsiz" in r["hukum"]
    assert r["bilesenler_kwh"]["ayristirilamayan"] == pytest.approx(r["toplam_hata_kwh"]) and r["bilesenler_kwh"]["isinim"] == 0
    kanit = {n["neden"]: n["kanit"] for n in r["nedenler"]}
    assert kanit["isinim_ve_hava_tahmini"] == "belirsiz" and kanit["santral_kayiplari_kalan"] == "belirsiz"
    assert next(n for n in r["nedenler"] if n["neden"] == "isinim_ve_hava_tahmini")["hata_kwh"] is None
    # kısmi sensör: ilk 10 günde POA var, sonra yok → kapsama < %50 → genel hüküm yine belirsiz, var olan saatler ayrışır
    poa = POA.copy()
    poa.iloc[10 * 24:] = np.nan
    r2 = _calistir(_olcum(poa=poa), sn.meteo_kopya(GERCEK_HAVA, ghi=ghi))
    _toplamsal(r2)
    assert r2["saat"]["olculmus_poa_kapsama_pct"] < 50 and r2["baskin_neden"] is None
    assert r2["bilesenler_kwh"]["isinim"] > 0 and r2["bilesenler_kwh"]["ayristirilamayan"] > 0


def test_kalite_disi_ve_eksik_olcum_hicbir_nedene_yazilmaz():
    bayrak = pd.Series("valid", index=GUC.index)
    kotu = POA[POA > 500].index[:8]
    bayrak.loc[kotu] = "frozen_value"
    guc = GUC.copy()
    guc.loc[kotu] = 5.0
    eksik = POA[POA > 500].index[30:35]
    guc.loc[eksik] = np.nan
    r = _calistir(_olcum(guc=guc, flag=bayrak))
    _toplamsal(r)
    assert r["saat"]["kalite_disi"] == 8 and r["saat"]["olcum_eksik"] == 5 and abs(r["toplam_hata_kwh"]) < 1e-6
    assert next(n for n in r["nedenler"] if n["neden"] == "olcum_kalitesi")["kanit"] == "var"


def test_bagimli_etkiler_yuzde_olarak_toplanmaz_karma_senaryo_toplamsal():
    ghi = GERCEK_HAVA.ghi * 1.25                           # ışınım fazla tahmin (+) …
    r = _calistir(_olcum(guc=GUC * 1.1), sn.meteo_kopya(GERCEK_HAVA, ghi=ghi))   # … santral ise beklenenden FAZLA üretiyor (−): etkiler birbirini götürür
    _toplamsal(r)
    b = r["bilesenler_kwh"]
    assert b["isinim"] > 0 > b["santral_kalan"] and abs(r["toplam_hata_kwh"]) < b["isinim"]
    assert sum(v for v in r["mutlak_katki"]["pay_pct"].values() if v is not None) == pytest.approx(100.0)
    assert "bağımsız değildir" in r["mutlak_katki"]["not"]
    assert not any("pay" in k or "yuzde" in k for k in b)   # işaretli bileşenlerde yüzde alanı yok


def test_olu_sensor_motorun_akil_kontrolunden_gecmezse_belirsiz():
    r = _calistir(_olcum(poa=POA * 0.05))                  # ölü/yanlış eşlenmiş POA sensörü
    _toplamsal(r)
    assert r["olculmus_poa"]["durum"] == "motor_yok_saydi" and r["baskin_neden"] is None
    assert "akıl kontrolünden geçmedi" in next(n for n in r["nedenler"] if n["neden"] == "isinim_ve_hava_tahmini")["gerekce"]


def test_pr33_sabitleri_tasindi_ve_sabit_model_degismedi():
    assert hn.KT_KUSAKLARI == ((0.0, 0.3, "bulutlu"), (0.3, 0.6, "parcali"), (0.6, 0.85, "az_bulutlu"), (0.85, 1.6, "berrak")) and hn.PR_COKME == 0.5
    onceki = (SPEC.eta_bos, SPEC.p_nom_kwp)
    t = hn.tekrar_oynat(GERCEK_HAVA, SPEC, POA)
    assert (SPEC.eta_bos, SPEC.p_nom_kwp) == onceki and t["poa"] is not None
    pd.testing.assert_series_equal(t["nwp"], GUC.astype(float), check_names=False)   # aynı model, aynı hava → aynı tahmin (yeniden uydurma yok)
