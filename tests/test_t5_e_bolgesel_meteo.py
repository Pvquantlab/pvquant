"""T5-E — bölgesel meteoroloji: tekrarlanabilir kaynak planı kıyası, yeni santrale genelleme (birini dışarıda tut), plan/kaynak durumu,
çelişki görünürlüğü ve kuruluş sınırı. `kanit_service.ESIK` ve `oneri_hesapla` AYNEN kullanılır; eşik gevşetilmez."""
from __future__ import annotations

import copy
import json

import pytest

from pvquant.io import meteo_motoru as mm
from pvquant.services import kanit_service as ks
from pvquant.services.degerlendirme import bolgesel_meteo as bm
from pvquant.services.degerlendirme import sentetik as sn

ESIK_ONCE = copy.deepcopy(ks.ESIK)


def _satir(santral: str, deney: str, bilesen: str, kaynak: str, wmape: float, *, holdout: float | None = 20.0, n: int = 300, kap: float = 1.0,
           created: str = "2026-08-01", kabul: bool = True, mevsim: str = "yaz") -> dict:
    plan = {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik", bilesen: kaynak}
    kaynaklar = {"ghi": "nwp-arsiv", "temp": "nwp-arsiv", "wind": "nwp-arsiv"}
    if kaynak != "otomatik":
        kaynaklar[bilesen] = kaynak
    return {"santral_h": santral, "deney_id": deney, "created_at": created, "mevsim": mevsim, "bolge": "İç Anadolu", "plan": plan, "kaynaklar": kaynaklar,
            "dogrulama_bas": "2026-06-27T00:00:00+00:00", "dogrulama_bit": "2026-07-21T00:00:00+00:00",
            "kapsama": {"ghi": kap, "temp": kap, "wind": kap}, "dogrulama": {"n": n, "wmape_pct": wmape},
            "holdout": (None if holdout is None else {"n": n, "wmape_pct": holdout}), "kabul": {"gecti": kabul}, "n_dogrulama": n}


def _santraller(ciftler, *, bilesen="ghi", aday="nasa_power", **kw) -> list[dict]:
    """ciftler: [(doğrulama farkı, holdout farkı | None)] — santral başına bir deney; otomatik 12,0 / 20,0 tabanlı."""
    rows = []
    for i, (df, hf) in enumerate(ciftler):
        s = f"s{i:02d}" + "0" * 29
        rows.append(_satir(s, f"d{i}", bilesen, "otomatik", 12.0, **kw))
        rows.append(_satir(s, f"d{i}", bilesen, aday, 12.0 - df, holdout=(None if hf is None else 20.0 - hf), **kw))
    return rows


# ---- senaryolar: iki santral, aynı santral tekrarları, üç santral, zıt sonuç, yetersiz kapsama, eksik son sınama ---------------------
def test_iki_farkli_santral_kanit_yetersiz_ve_genelleme_olculemez():
    r = bm.bolge_sonucu(_santraller([(3.0, 2.0), (3.0, 2.0)]), "ghi")
    assert r["durum"] == "kanit_yetersiz" and r["aday"] is None and r["oneri"]["n_santral"] == 2
    assert r["birini_disarida_tut"]["genelleme"] == "olculemedi" and "en az 4 santral" in r["birini_disarida_tut"]["neden"]
    assert r["ustunluk_iddiasi"] is False and r["otomatik_zincir_degisir"] is False


def test_ayni_santralden_tekrarlar_guveni_sisirmez():
    rows = []
    for i in range(5):                                           # AYNI santralin beş deneyi: hepsi aday lehine
        rows += [_satir("ayni" + "0" * 28, f"t{i}", "ghi", "otomatik", 12.0, created=f"2026-08-0{i + 1}"),
                 _satir("ayni" + "0" * 28, f"t{i}", "ghi", "nasa_power", 8.0, holdout=15.0, created=f"2026-08-0{i + 1}")]
    r = bm.bolge_sonucu(rows, "ghi")
    assert r["durum"] == "kanit_yetersiz" and r["oneri"]["n_santral"] == 1 and r["oneri"]["adaylar"]["nasa_power"]["n_deney"] == 1
    assert r["birini_disarida_tut"]["n_santral"] == 1 and r["birini_disarida_tut"]["genelleme"] == "olculemedi"


def test_uc_farkli_santral_esik_saglanir_ama_genelleme_olculemedi_diye_isaretlenir():
    r = bm.bolge_sonucu(_santraller([(3.0, 2.0)] * 3), "ghi")
    assert r["oneri"]["durum"] == "oneri" and r["durum"] == "gozlem_genelleme_olculemedi" and r["aday"] == "nasa_power"
    assert r["birini_disarida_tut"]["n_olculen"] == 0 and r["ustunluk_iddiasi"] is False
    assert [k["durum"] for k in r["birini_disarida_tut"]["katlar"]] == ["oneri_yok"] * 3      # dışarıda 1 → kalan 2 < 3: öneri çıkmaz, başarı sayılmaz


def test_dort_santral_disarida_birakilan_santralde_de_korunursa_genelleme_korundu():
    r = bm.bolge_sonucu(_santraller([(3.0, 2.0), (2.0, 1.0), (4.0, 0.5), (3.0, 3.0)]), "ghi")
    l = r["birini_disarida_tut"]
    assert r["durum"] == "gozlem_genelleme_korundu" and l["n_olculen"] == 4 and l["n_korunan"] == 4 and l["tutarlilik"] == 1.0
    assert l["medyan_holdout_fark_pt"] == 1.5 and [k["holdout_fark_pt"] for k in l["katlar"]] == [2.0, 1.0, 0.5, 3.0]
    assert r["ustunluk_iddiasi"] is False and r["otomatik_zincir_degisir"] is False             # korunsa bile terfi/üstünlük yok


def test_tum_ornekte_esik_gecer_ama_disarida_birakilan_santralde_korunmazsa_ustunluk_verilmez():
    """8 santral: 6'sında son dilim korunuyor, 2'sinde bozuluyor (tutarlılık 0,75 → oneri_hesapla «öneri» der). Bozulan santral dışarıda
    bırakılınca kalan 7 öneri verir ve dışarıdakinde ÖLÇÜLEN fark negatiftir; korunan santral dışarıda kalınca kalanlar eşiği tutmaz."""
    rows = _santraller([(3.0, 2.0)] * 6 + [(3.0, -4.0)] * 2)
    r = bm.bolge_sonucu(rows, "ghi")
    l = r["birini_disarida_tut"]
    assert r["oneri"]["durum"] == "oneri" and r["durum"] == "gozlem_genelleme_korunmadi"
    assert l["n_olculen"] == 2 and l["n_korunan"] == 0 and l["medyan_holdout_fark_pt"] == -4.0 and l["n_onerili_kat"] == 2
    assert [k["durum"] for k in l["katlar"]].count("oneri_yok") == 6


def test_zit_sonuc_celiskili_olarak_gorunur():
    r = bm.bolge_sonucu(_santraller([(3.0, 2.0), (3.5, 2.0), (-3.0, -2.0), (-2.5, -2.0)]), "ghi")
    c = r["celiski"]["nasa_power"]
    assert r["durum"] == "celiskili" and r["aday"] is None and c["celiskili"] is True and len(c["iyi"]) == 2 and len(c["kotu"]) == 2
    assert r["oneri"]["adaylar"]["nasa_power"]["tutarlilik"] == 0.5 and r["oneri"]["durum"] == "kanit_yetersiz"


def test_yetersiz_kapsama_ve_az_ornek_kanit_uretmez():
    r = bm.bolge_sonucu(_santraller([(3.0, 2.0)] * 4, kap=0.5), "ghi")
    assert r["durum"] == "kanit_yetersiz" and r["oneri"]["adaylar"] == {}
    r2 = bm.bolge_sonucu(_santraller([(3.0, 2.0)] * 4, n=ks.ESIK["asgari_n_dogrulama"] - 1), "ghi")
    assert r2["durum"] == "kanit_yetersiz" and r2["oneri"]["adaylar"] == {} and r2["celiski"]["nasa_power"]["santral_farklari_pt"] == {}


def test_eksik_son_sinama_kapali_kalir():
    r = bm.bolge_sonucu(_santraller([(3.0, None)] * 4), "ghi")
    a = r["oneri"]["adaylar"]["nasa_power"]
    assert r["durum"] == "kanit_yetersiz" and a["dogrulama_yeterli"] is True and a["holdout_yeterli"] is False and a["red_sebebi"] == "holdout kanıtı eksik"
    assert r["birini_disarida_tut"]["n_olculen"] == 0


def test_son_sinama_diliminde_bozulma_varsa_ustunluk_yok():
    r = bm.bolge_sonucu(_santraller([(3.0, -2.0)] * 4), "ghi")
    assert r["durum"] == "kanit_yetersiz" and r["oneri"]["adaylar"]["nasa_power"]["red_sebebi"] == "holdout'ta iyileşme korunmadı"


def test_tek_mevsim_notu_ve_esikler_degismedi():
    r = bm.bolge_sonucu(_santraller([(3.0, 2.0)] * 4), "ghi")
    assert r["mevsimler"] == ["yaz"] and "genellenemez" in r["mevsim_notu"]
    assert ks.ESIK == ESIK_ONCE and ks.KIRACILAR_ARASI is False


# ---- plan durumu: eksik bileşen, kaynak gecikmesi, varsayılana dönüş nedeni --------------------------------------------------------
def _kayit(plan, kaynaklar, kapsama, denenen=None, uygulandi=True, neden=None):
    return {"plan": {"ghi": "otomatik", "temp": "otomatik", "wind": "otomatik", **plan}, "uygulandi": uygulandi, "neden": neden, "kaynaklar": kaynaklar,
            "kapsama": kapsama, "meteo": {"kunye": {"bilesenler": {b: {"denenen": (denenen or {}).get(b, [])} for b in mm.BILESENLER}}}}


def test_plan_durumu_varsayilana_donus_nedeni_gecikme_ve_eksik_bilesen():
    d = bm.plan_durumu(_kayit({}, {"ghi": "cams", "temp": "era5-cds", "wind": "era5-cds"}, {"ghi": 0.97, "temp": 0.6, "wind": None},
                              denenen={"ghi": ["nwp_arsiv:kapsama 0.0", "cams"]}))
    g, t, w = d["bilesenler"]["ghi"], d["bilesenler"]["temp"], d["bilesenler"]["wind"]
    assert g["varsayilana_donus"] is True and "nwp_arsiv" in g["donus_nedeni"] and "cams" in g["donus_nedeni"] and "kapsama 0.0" in g["donus_nedeni"]
    assert g["gecikme_gun"] == mm.KAYIT["cams"].gecikme_gun == 2 and g["isletme_aninda"].startswith("tarihsel kaynak")
    assert t["gecikme_gun"] == mm.KAYIT["era5"].gecikme_gun and t["eksik"] is True and "0.60 < 0.9" in t["eksik_nedeni"]
    assert w["eksik"] is True and w["eksik_nedeni"] == "kapsama bilinmiyor"                    # bilinmeyen kapsama «tam» sayılmaz


def test_plan_durumu_servis_kaynagi_ve_uygulanamayan_elle_plan():
    d = bm.plan_durumu(_kayit({}, {"ghi": "nwp-arsiv", "temp": "nwp-arsiv", "wind": "nwp-arsiv"}, {"ghi": 1.0, "temp": 1.0, "wind": 1.0}))
    assert all(not v["varsayilana_donus"] and not v["eksik"] and v["gecikme_gun"] == 0 for v in d["bilesenler"].values())
    assert d["bilesenler"]["ghi"]["isletme_aninda"].startswith("işletme anındaki tahminde kullanılan")
    u = bm.plan_durumu(_kayit({"temp": "era5_land"}, None, None, uygulandi=False, neden="meteo alınamadı: RuntimeError: CDS anahtarı yok"))
    assert u["uygulandi"] is False and "plan uygulanamadı" in u["bilesenler"]["temp"]["donus_nedeni"] and u["bilesenler"]["ghi"]["donus_nedeni"] is None
    assert u["bilesenler"]["temp"]["kullanilan"] is None                                       # sessizce başka kaynağa geçilmedi
    y = bm.plan_durumu(_kayit({"temp": "era5"}, {"ghi": "nwp-arsiv", "temp": "nasa-power", "wind": "nwp-arsiv"}, {"ghi": 1.0, "temp": 1.0, "wind": 1.0}))
    assert y["bilesenler"]["temp"]["varsayilana_donus"] is True and "era5 yerine nasa-power" in y["bilesenler"]["temp"]["donus_nedeni"]


# ---- gerçek motorla çevrimdışı tur (uydurma + fizik zinciri gerçek; hava ve ölçüm sentetik) ------------------------------------------
@pytest.fixture(scope="module")
def tur():
    return bm.bolgesel_tur("sentetik-kurulus", sn.bolgesel_girdiler(4), kunye={"veri_turu": "sentetik"})


def test_gercek_motorla_tur_aday_kaynak_ayni_saatlerde_olculur(tur):
    assert tur["kanit_turu"] == "tarihsel_kaynak_degerlendirmesi" and "hava tahmini" in tur["uyari"] and tur["kiracilar_arasi"] is False
    assert list(tur["bolgeler"]) == ["İç Anadolu"] and tur["bolgeler"]["İç Anadolu"]["santral"] == 4
    for s in tur["santraller"]:
        oto, aday, era5, erisimsiz = s["planlar"]
        assert oto["uygulandi"] and aday["uygulandi"] and era5["uygulandi"] and not erisimsiz["uygulandi"]
        assert oto["dogrulama"]["n"] == aday["dogrulama"]["n"] == era5["dogrulama"]["n"] == s["ortak_saat"]["dogrulama"] >= ks.ESIK["asgari_n_dogrulama"]
        assert aday["dogrulama"]["wmape_pct"] < oto["dogrulama"]["wmape_pct"] - 1.0 and aday["kabul"]["gecti"] is True
        assert s["plan_durumu"][3]["bilesenler"]["temp"]["donus_nedeni"].startswith("plan uygulanamadı")
        k = s["kirilim"]
        assert set(k) == {0, 1, 2} and sum(v["n"] for v in k[0]["saat_kovasi"].values()) == s["ortak_saat"]["dogrulama"] == sum(v["n"] for v in k[0]["ay"].values())
        assert s["dilimler"]["egitim"]["bit"] == s["dilimler"]["dogrulama"]["bas"] and s["dilimler"]["dogrulama"]["bit"] == s["dilimler"]["holdout"]["bas"]
    g = tur["bolgeler"]["İç Anadolu"]["bilesenler"]
    assert g["ghi"]["durum"] == "gozlem_genelleme_korundu" and g["ghi"]["aday"] == "nasa_power" and g["ghi"]["birini_disarida_tut"]["n_olculen"] == 4
    assert g["temp"]["durum"] == "kanit_yetersiz" and g["temp"]["aday"] is None      # 1 °C'lik fark eşik altı: kazanan üretilmez
    assert g["wind"]["durum"] == "kanit_yetersiz" and g["wind"]["oneri"]["adaylar"] == {}


def test_tur_belirleyici_ve_yazmaz(tur):
    ikinci = bm.bolgesel_tur("sentetik-kurulus", sn.bolgesel_girdiler(4), kunye={"veri_turu": "sentetik"})
    assert json.dumps(tur, sort_keys=True, default=str) == json.dumps(ikinci, sort_keys=True, default=str)
    assert "yok" in tur["yazma"] and ks.ESIK == ESIK_ONCE and tur["esik"] == ESIK_ONCE


def test_gercek_motorla_son_dilimde_bozulan_aday_reddedilir():
    """Aday kaynak eğitim ve doğrulamada daha iyi, dokunulmamış son dilimde bozuk → doğrulama yeterli, holdout reddi; üstünlük yok."""
    t = bm.bolgesel_tur("sentetik-kurulus", sn.bolgesel_girdiler(4, aday_son_dilim_sigma=0.45), planlar=[{}, {"ghi": "nasa_power"}], bilesenler=("ghi",))
    r = t["bolgeler"]["İç Anadolu"]["bilesenler"]["ghi"]
    a = r["oneri"]["adaylar"]["nasa_power"]
    assert a["dogrulama_yeterli"] is True and a["holdout_yeterli"] is False and a["holdout_medyan_fark_pt"] < 0
    assert r["durum"] == "kanit_yetersiz" and r["aday"] is None and a["red_sebebi"] == "holdout'ta iyileşme korunmadı"


def test_baska_kurulusun_santrali_tura_alinmaz():
    g = sn.bolgesel_girdiler(3)
    g[2]["plant"]["tenant_id"] = "baska-kurulus"
    with pytest.raises(ValueError, match="kiracılar arası"):
        bm.bolgesel_tur("sentetik-kurulus", g)
    with pytest.raises(ValueError, match="bu kuruluşa ait değil"):
        bm.santral_kiyasi("sentetik-kurulus", g[2]["plant"], g[2]["scada"], g[2]["meteo_getir"])


def test_bolge_disi_konum_ve_yetersiz_olcum_kazanan_uretmez():
    g = sn.bolgesel_girdiler(1, konumlar=[(48.0, 11.0)])        # Türkiye kutularının dışı
    t = bm.bolgesel_tur("sentetik-kurulus", g, planlar=[{}, {"ghi": "nasa_power"}])
    assert list(t["bolgeler"]) == ["bolge_disi"] and all(v["durum"] == "kanit_yetersiz" and v["aday"] is None for v in t["bolgeler"]["bolge_disi"]["bilesenler"].values())
    kisa = sn.bolgesel_girdiler(1, gun=5)
    t2 = bm.bolgesel_tur("sentetik-kurulus", kisa, planlar=[{}, {"ghi": "nasa_power"}])
    assert "yetersiz ölçüm" in t2["santraller"][0]["hata"] and t2["satir_sayisi"] == 0 and t2["bolgeler"]["İç Anadolu"]["bilesenler"]["ghi"]["durum"] == "kanit_yetersiz"
