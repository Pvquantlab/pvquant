"""T5-F — Atlas v1.0.1 denetimi ve V1.1 değerlendirme aracı. Paketlenmiş sürüm 1.0.1 KALIR; v1.1 dosyası yokken «varmış gibi» davranılmaz.
Öneri matrisi (literatür) ile ölçülen bölgesel sonuç ayrı kaynaklardır; güvenli dönüş her bozuk durumda otomatik plandır."""
from __future__ import annotations

import copy
import hashlib
import json
from importlib import resources

import pytest

from pvquant.io import meteo_motoru as mm
from pvquant.services import atlas_service as at
from pvquant.services.degerlendirme import atlas as ta

HAM = (resources.files("pvquant.veri.meteo_atlas") / at.VERI_DOSYASI).read_bytes()
VERI = json.loads(HAM)


@pytest.fixture(autouse=True)
def _temiz_onbellek():
    at.yukle.cache_clear()
    yield
    at.yukle.cache_clear()


def _olculen(bolge: str, bilesen: str, durum: str, aday=None, red=None, celiskili=()):
    """T5-E `bolgesel_tur` çıktısının F'nin okuduğu kesiti."""
    adaylar = {a: {"red_sebebi": r} for a, r in (red or {}).items()}
    return {"kunye": {"veri_turu": "sentetik"},
            "bolgeler": {bolge: {"santral": 4, "bilesenler": {bilesen: {"durum": durum, "aday": aday, "kanit_turu": "tarihsel_kaynak_degerlendirmesi",
                                                                      "oneri": {"adaylar": adaylar}, "celiski": {a: {"celiskili": True} for a in celiskili}}}}}}


# ---- v1.0.1 denetimi -----------------------------------------------------------------------------------------------------------
def test_denetim_surum_sema_bolge_bilesen_ve_dosya_ozeti():
    d = ta.denetim()
    assert d["surum"] == d["beklenen_surum"] == at.ATLAS_SURUM == "1.0.1" and d["onceki_surum"] == "1.0.0" and d["gecerli"] is True
    assert d["sha256"] == hashlib.sha256(HAM).hexdigest() == d["servis"]["sha256"] and d["dosya_ozetleri"]["tutarli"] is True and len(d["dosya_ozetleri"]["beklenen"]) == 2
    assert d["ozet"]["hucre"] == 21 and d["ozet"]["bolge"] == 7 and d["ozet"]["bilesen"] == ["ghi", "temp", "wind"]
    assert d["ozet"]["sinif_dagilimi"] == {"INSUFFICIENT": 11, "LOW": 8, "MEDIUM": 2} and d["ozet"]["dosyadaki_ozetle_tutarli"] is True
    assert d["ozet"]["otomatik_disi_plan"] == ["ege.t2m", "ege.ws10"]
    assert d["kaynak_kaydi"]["kaynak"] == 51 and d["kaynak_kaydi"]["erisim"] == {"acik_tam_metin": 34, "yalniz_ozet": 17}
    assert sum(d["kaynak_kaydi"]["atif_dogrulama"].values()) == 51 and d["kaynak_kaydi"]["otomatik_zincir_uyumlu"] is True
    assert d["v1_1_dosyalari"] == []                                                         # pakette v1.1 YOK


def test_denetim_hucre_dokumu_yalniz_dosyadaki_alanlardan():
    h = {x["kimlik"]: x for x in ta.denetim()["hucreler"]}
    e = h["ege.t2m"]
    assert e["guven"] == "MEDIUM" and e["plan"] == "era5" and e["bagimsiz_kanit_sayisi"] == 2 and e["kanit_duzeyleri"] == ["E1", "E2"] and e["celiski_notu_sayisi"] == 4
    m = h["marmara.ghi"]
    assert m["guven"] == "INSUFFICIENT" and m["plan"] == "otomatik" and m["bagimsiz_kanit_sayisi"] == 0 and m["surum_belirsiz_kayit"] >= 1
    for x in h.values():                                                                     # K-1: DÜŞÜK/YETERSİZ hücre otomatik zincirde
        assert x["guven"] in at.ONERI_VEREN_SINIFLAR or x["plan"] == "otomatik"
        assert sum(x["kaynak_erisimi"].values()) == x["kaynak_sayisi"]


def test_denetim_bozuk_sozlukte_gecersiz_der_ve_guvenli_donusu_soyler():
    bozuk = {k: v for k, v in VERI.items() if k != "degerlendirmeler"}
    d = ta.denetim(bozuk)
    assert d["gecerli"] is False and d["sema_gecerli"] is False and "degerlendirmeler" in d["sema_hatasi"] and d["hucreler"] == [] and "otomatik zincir" in d["guvenli_donus"]
    yirmi = copy.deepcopy(VERI)
    yirmi["surum"] = "1.1.0"
    d2 = ta.denetim(yirmi)
    assert d2["gecerli"] is False                                                             # sürüm numarasını elle değiştirmek v1.1 yapmaz


# ---- V1.1: dosya yokken boş aday şeması; dosya varken satır düzeyinde fark ---------------------------------------------------------
def test_v1_1_dosyasi_yokken_bos_aday_semasi_ve_acik_eksikler():
    r = ta.degerlendir()
    v = r["v1_1"]
    assert v["dosya_var"] is False and v["bulunan"] == [] and "fark çıkarılmadı" in v["not"] and r["surum_yukseltme"] == "yok" and r["yayin"] == "yok"
    a = v["aday_semasi"]
    assert a["surum"] == "1.1.0-aday" and a["yayinlanabilir"] is False and a["v1_1_dosyasi_var"] is False and len(a["degerlendirmeler"]) == 21
    for h in a["degerlendirmeler"]:                                                          # hiçbir hücreye sınıf/kaynak/sayı UYDURULMADI
        assert h["guven"] is None and h["en_iyi_veri_seti"] is None and h["bagimsiz_kanit_sayisi"] is None and h["bagimsiz_kanit_listesi"] == [] and h["gerekli_kanit"]
    assert all(p[x] is None for p in a["kaynak_planlari"] for x in ("ghi", "t2m", "ws10")) and len(a["kaynak_planlari"]) == 7
    e = a["acik_eksikler"]
    assert len(e["bagimsiz_kaniti_olmayan_hucre"]) == 9 and len(e["dusuk_ya_da_yetersiz_hucre"]) == 19 and e["yalniz_ozet_erisilen_kaynak"] == 17
    assert ta.sema_ve_degismez(a)["sema_gecerli"] is False                                    # iskelet şemadan GEÇMEZ: yanlışlıkla yayınlanamaz


def test_v1_1_dosyasi_verilirse_satir_duzeyinde_fark():
    yeni = copy.deepcopy(VERI)
    yeni["surum"] = "1.1.0"
    m = next(e for e in yeni["degerlendirmeler"] if e["kimlik"] == "marmara.t2m")
    m["guven"] = "MEDIUM"; m["pvquant_baslangic_kaynagi"] = "era5"; m["bagimsiz_kanit_sayisi"] = 2
    next(p for p in yeni["kaynak_planlari"] if p["bolge"] == "marmara")["t2m"] = "era5"
    g = next(e for e in yeni["degerlendirmeler"] if e["kimlik"] == "ege.ws10")
    g["guven"] = "LOW"; g["pvquant_baslangic_kaynagi"] = "otomatik_zincir"
    next(p for p in yeni["kaynak_planlari"] if p["bolge"] == "ege")["ws10"] = "otomatik_zincir"
    yeni["kaynaklar"].append({**yeni["kaynaklar"][0], "kanit_id": "yeni2027"})
    f = ta.surum_farki(VERI, yeni)
    assert f["eski_surum"] == "1.0.1" and f["yeni_surum"] == "1.1.0" and f["degisen_hucre"] == ["ege.ws10", "marmara.t2m"]
    assert {"kimlik": "marmara.t2m", "alan": "guven", "eski": "LOW", "yeni": "MEDIUM"} in f["degisen_satir"]
    assert {"kimlik": "marmara.t2m", "alan": "bagimsiz_kanit_sayisi", "eski": 1, "yeni": 2} in f["degisen_satir"]
    assert f["sinif_yukselen"] == ["marmara.t2m"] and f["sinif_dusen"] == ["ege.ws10"] and f["eklenen_kaynak"] == ["yeni2027"] and f["silinen_kaynak"] == []
    assert {"bolge": "marmara", "parametre": "t2m", "eski": "otomatik_zincir", "yeni": "era5"} in f["plan_farki"] and len(f["plan_farki"]) == 2
    assert f["yeni_dogrulama"]["sema_gecerli"] is False and f["yeni_gecerli"] is False and "ATLAS_SURUM değişmez" in f["yayin"]   # v1.0.1 şeması sürümü sabitler
    r = ta.degerlendir(v1_1=yeni)
    assert r["v1_1"]["dosya_var"] is True and r["v1_1"]["fark"]["degisen_hucre"] == ["ege.ws10", "marmara.t2m"] and at.ATLAS_SURUM == "1.0.1"
    assert ta.surum_farki(VERI, VERI)["degisen_satir"] == [] and ta.surum_farki(VERI, VERI)["plan_farki"] == []


def test_fark_gecersiz_yeni_surumu_isaretler():
    kotu = copy.deepcopy(VERI)
    next(e for e in kotu["degerlendirmeler"] if e["kimlik"] == "marmara.ghi")["pvquant_baslangic_kaynagi"] = "cams"   # YETERSİZ hücreye kaynak
    f = ta.surum_farki(VERI, kotu)
    assert f["yeni_gecerli"] is False and f["degisen_hucre"] == ["marmara.ghi"]


# ---- bölge × bileşen: değerlendirilebilir | kanıt yetersiz | çelişkili -------------------------------------------------------------
def test_degerlendirme_literatur_tek_basina():
    r = ta.degerlendir()
    h = {x["kimlik"]: x for x in r["hucreler"]}
    assert r["ozet"] == {"degerlendirilebilir": 2, "kanit_yetersiz": 19, "celiskili": 0} and len(h) == 21 and set(r["durum_tanimlari"]) == set(ta.DURUMLAR)
    assert h["ege.t2m"]["durum"] == "degerlendirilebilir" and h["ege.t2m"]["guvenli_plan"] == "era5" and h["ege.t2m"]["olculen"] is None
    assert h["marmara.ghi"]["durum"] == "kanit_yetersiz" and h["marmara.ghi"]["guvenli_plan"] == "otomatik"
    assert "ölçülen bölgesel sonuç yok" in h["marmara.ghi"]["gerekce"] and h["marmara.ghi"]["literatur"]["kaynak"] == "literatur"
    assert all(x["gerekce"] and x["v1_1_icin_gereken"] for x in h.values())


def test_olculen_sonuc_ayri_kaynak_olarak_tasinir_ve_literaturle_birlesmez():
    r = ta.degerlendir(_olculen("İç Anadolu", "ghi", "gozlem_genelleme_korundu", aday="nasa_power"))
    h = {x["kimlik"]: x for x in r["hucreler"]}["ic_anadolu.ghi"]
    assert h["durum"] == "degerlendirilebilir" and h["olculen"]["kaynak"] == "olculen_bolgesel_sonuc" and h["olculen"]["aday"] == "nasa_power"
    assert h["literatur"]["guven"] == "INSUFFICIENT" and h["literatur"]["oneri"] is None        # literatür sınıfı ölçümle YÜKSELMEDİ
    assert h["guvenli_plan"] == "otomatik"                                                     # ölçülen gözlem planı değiştirmez
    assert "sentetik" in h["gerekce"][0]
    y = ta.degerlendir(_olculen("İç Anadolu", "ghi", "gozlem_genelleme_olculemedi", aday="nasa_power"))
    hy = {x["kimlik"]: x for x in y["hucreler"]}["ic_anadolu.ghi"]
    assert hy["durum"] == "kanit_yetersiz" and "eşikleri sağlamıyor" in hy["gerekce"][-1]


def test_bolgesel_celiski_gorunur():
    zit = ta.degerlendir(_olculen("İç Anadolu", "ghi", "celiskili", celiskili=("nasa_power",)))
    h = {x["kimlik"]: x for x in zit["hucreler"]}["ic_anadolu.ghi"]
    assert h["durum"] == "celiskili" and "zıt" in h["gerekce"][0] and h["guvenli_plan"] == "otomatik" and zit["ozet"]["celiskili"] == 1
    red = ta.degerlendir(_olculen("Ege", "temp", "kanit_yetersiz", red={"era5": "holdout'ta iyileşme korunmadı"}))
    he = {x["kimlik"]: x for x in red["hucreler"]}["ege.t2m"]
    assert he["durum"] == "celiskili" and "son dilimde korunmadı" in he["gerekce"][0] and he["guvenli_plan"] == "otomatik"
    baska = ta.degerlendir(_olculen("Ege", "temp", "gozlem_genelleme_korundu", aday="nasa_power"))
    hb = {x["kimlik"]: x for x in baska["hucreler"]}["ege.t2m"]
    assert hb["durum"] == "celiskili" and "literatür era5 derken ölçülen sonuç nasa_power" in hb["gerekce"][0]
    uyum = ta.degerlendir(_olculen("Ege", "temp", "gozlem_genelleme_korundu", aday="era5"))
    assert {x["kimlik"]: x for x in uyum["hucreler"]}["ege.t2m"]["durum"] == "degerlendirilebilir"


def test_kullanilamayan_kaynak_ve_gecersiz_atlas_kanit_yetersiz_ve_otomatik():
    r = ta.degerlendir(kullanilabilir={"era5": False})
    h = {x["kimlik"]: x for x in r["hucreler"]}["ege.t2m"]
    assert h["durum"] == "kanit_yetersiz" and h["guvenli_plan"] == "otomatik" and "kullanılamıyor" in h["gerekce"][0]
    g = ta.degerlendir(denetim_sonucu=ta.denetim({k: v for k, v in VERI.items() if k != "kaynak_planlari"}))
    assert g["atlas_gecerli"] is False and g["hucreler"] == [] and "otomatik zincir" in g["guvenli_donus"] and g["v1_1"]["aday_semasi"] is None


# ---- güvenli dönüş: yedi bölge, bilinmeyen konum, desteklenmeyen kaynak, bozuk şema, kanıt eksikliği -----------------------------------
def test_guvenli_donus_denetimi_tum_kontroller_ve_servis_degismeden_kalir():
    once = at.durum()
    g = ta.guvenli_donus_denetimi()
    adlar = [k["ad"] for k in g["kontroller"]]
    assert g["hepsi_gecti"] is True and g["gecen"] == g["toplam"] == len(adlar) == 18, [k for k in g["kontroller"] if not k["gecti"]]
    assert sum(1 for a in adlar if a.startswith("bolge:")) == 7 and sum(1 for a in adlar if a.startswith("bozuk:")) == 5
    assert {"bilinmeyen_konum:turkiye_disi", "bilinmeyen_konum:konum_yok", "kullanilamayan_kaynak", "desteklenmeyen_kaynak", "kanit_eksikligi", "servis_geri_yuklendi"} <= set(adlar)
    assert at.durum() == once and at.durum()["yuklendi"] is True and at.ATLAS_SURUM == "1.0.1"   # denetim servisi kalıcı değiştirmedi
    assert at.oneri({"lat": 38.4, "lon": 27.1})["kaynak_plani"] == {"ghi": "otomatik", "temp": "era5", "wind": "era5"}


def test_arac_paket_dosyasina_yazmaz_ve_plan_kaydini_degistirmez():
    kayit_once, sira_once = dict(mm.KAYIT), copy.deepcopy(mm.OTOMATIK_SIRA)
    ta.degerlendir(); ta.guvenli_donus_denetimi(); ta.aday_semasi()
    assert (resources.files("pvquant.veri.meteo_atlas") / at.VERI_DOSYASI).read_bytes() == HAM
    assert sorted(p.name for p in resources.files("pvquant.veri.meteo_atlas").iterdir() if p.name.endswith(".json")) == [at.SEMA_DOSYASI, at.VERI_DOSYASI]
    assert dict(mm.KAYIT) == kayit_once and mm.OTOMATIK_SIRA == sira_once
