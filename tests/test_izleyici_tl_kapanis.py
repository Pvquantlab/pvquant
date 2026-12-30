"""Kalan izleyici TL yüzeyleri (karar R4 takibi, 29.12.2026): karma uçlar izleyiciye 403 DÖNMEZ — tutar alanları kopyadan düşer.

Rapor Faz 0 (PR #172) ana finans, uzlaştırma, mutabakat ve rapor yüzeylerini kapattı; «bilinen sınır» listesinde kalan yüzeyler burada:
beş karma tek-santral uç (`/kayip-ayrisimi`, `/bankable`, `/kullanilabilirlik`, `/kirlenme`, `/sayac`), çapraz denetim EK-1 (`/p-degerleri`),
`/yekdem`, tarife okuma ve portföy tutar uçları.

Kurallar: (1) önbelleğe TAM gövde yazılır, düşüm önbellekten SONRA kopya üzerinde; izleyici isteğinden sonra Editör / Yönetici tam tutar alır.
(2) Teknik veri (kWh, oran, saat) izleyicide sağlam. (3) Tek rol kaynağı `pvquant.yetki`; boş ya da bilinmeyen rol kapalı. Veritabanı gerekmez."""
import copy
import inspect
import json

import pytest
from fastapi.testclient import TestClient

from apps.api import main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.services import tl_dusum

PLANT = "11111111-1111-1111-1111-111111111111"
SATIR = {"id": PLANT, "name": "Örnek GES", "capacity_kwp": 1000.0, "ac_limit_kw": 800.0, "tz": "Europe/Istanbul", "lat": 37.77, "lon": 33.57, "params_json": {}}

# Her gövdede tutarlar AYIRT EDİCİ sayılardır (…7711 ile biter): yanıt metninde aranır; teknik değerler başka sayılardır.
KAYIP = {"durum": "ok", "mumkun_saat": 310, "veri_saat": 300, "uretim_kwh": 91234.5, "beklenen_kwh": 98765.4, "epi": 0.9237,
         "satirlar": [{"neden": "ariza", "etiket": "Arıza", "kaynak": "olay kaydı", "kpi_disi": False, "saat": 12, "kayip_kwh": 4321.0, "kayip_tl": 1237711.0, "not": ""},
                      {"neden": "kirpma", "etiket": "Kırpma", "kaynak": "otomatik", "kpi_disi": True, "saat": 5, "kayip_kwh": None, "kayip_tl": None, "not": "kWh hesaplanmaz"}],
         "toplam_kayip_kwh": 4321.0, "toplam_kayip_tl": 4567711.0, "fiyatsiz_saat": 3,
         "fiyat": {"kaynak": "tarife", "tip": "sabit", "senaryo_saat": 0, "etiket": "sabit tarife"}, "olay_saat": 17, "son_olcum": "2026-12-28", "not": "Beklenen üretim…"}
KULLAN = {"durum": "ok", "A_t": 0.9712, "A_e": 0.9655, "ariza_saat": 9, "veri_orani": 0.98, "beklenen_kwh": 98765.4,
          "sozlesme": {"esik": 0.99, "A_gercek": 0.9712, "acik_puan": 0.0188, "acik_kwh": 1856.8, "acik_tl": 5197711.0, "fiyat_tl_mwh": 27997711.5, "fiyat_kaynak": "sabit tarife", "not": "kıyas tabanıdır"}}
KIRLENME = {"durum": "ok", "son_olcum": "2026-12-28", "age_7g": 0.961, "pr_acik_7g": 0.812, "age_egim_pct_ay": -1.2, "acik_gun": 41, "yorum": {"kod": "modul"},
            "kayip": {"durum": "ok", "nitelik": "tahmin", "gecerlilik": "anlamli", "referans_pr": 0.84, "son7_gunluk_kayip_pct": 2.31, "son30_kayip_kwh": 6543.2, "son30_kayip_tl": 1837711.0,
                      "son30_gun": 30, "pencere_kayip_kwh": 9876.5, "temizlik": {"maliyet_tl": 257711.0, "son30_karsilar": True, "geri_odeme_gun": 41.0}, "temizlik_neden": None, "not": "…"}}
SAYAC = {"bugun": "2026-12-29", "pencere_gun": 30, "segment": "lisanssiz_dagitim",
         "ayar": {"sayac_turu": "endeks_15dk", "scada_durum": "kopuk", "scada_kopukluk_baslangic": "2026-11-20", "scada_uyari_tarihi": None, "uzaktan_acma_var": True, "sistem_kullanim_bedeli_tl_ay": 127711.0},
         "gelis": {"durum": "tam", "eksik_saat": 4}, "fark": {"gunler": [{"gun": "2026-12-28", "fark_kwh": 12.5}]},
         "scada": {"yukumlu": True, "esik_kw": 100, "kurulu_kw": 800.0, "anlasma": "dagitim", "durum": "kopuk", "kopukluk_gun": 39, "bedel_tl_ay": 127711.0,
                   "kalemler": [{"kod": "kopukluk", "etiket": "SCADA kopukluğu — m.16(1)(g)", "kat": 2.0, "birim": "aylık bedelin iki katı / ay", "tutar_tl": 2557711.0, "aski": "kapsamda"}],
                   "uygulanmayan": [], "toplam_tl": 2557711.0, "toplam_aski_tl": 2557711.0, "toplam_aski_disi_tl": 337711.0, "tutar_niteligi": "varsayimsal", "aski_gecti": False}}
BANKABLE = {"p50_kwh": 24300000.0, "N_yil": 10, "bir_yil": {"p90": 22368000.0}, "n_yil": {"p90": 22796000.0}, "sigma_toplam": 0.062, "hesap_zamani": "2026-12-01T03:10", "donem": "2005–2023",
            "gelir": {"tip": "sabit", "fiyat_tl_mwh": 28007711.0, "p50_tl": 680407711.0, "p90_1yil_tl": 626307711.0, "p90_nyil_tl": 638207711.0, "not": None}}
PDEGER = {"durum": "ok", "bugun": "2026-12-29", "p50_kwh": 24300000.0, "n_yil": 3, "ilk_yil": 2024, "tek_yil": {"p50": 24057000.0, "p90": 22144000.0}, "omur_ortalamasi": {"p90": 22190000.0},
          "kiyas": {"yillar": []}, "gelir": {"tip": "sabit", "fiyat_tl_mwh": 28007711.0, "n_yil": 3, "not": None, "p50_tl": 673597711.0, "p90_1yil_tl": 620037711.0, "p90_omur_ortalamasi_tl": 621327711.0}}

# (yol, servis modülü, işlev, gövde, önbellekli mi, [izleyicide None olan yollar], [izleyicide yok olan anahtarlar], [izleyicide AYNEN kalan yollar])
KARMA = [
    ("kayip-ayrisimi", "kayip_ayrisimi_service", "hesapla", KAYIP, True, ["toplam_kayip_tl", "fiyat", "fiyatsiz_saat", "satirlar.0.kayip_tl"], [],
     ["epi", "uretim_kwh", "beklenen_kwh", "toplam_kayip_kwh", "satirlar.0.kayip_kwh", "satirlar.0.saat", "satirlar.0.etiket", "satirlar.1", "olay_saat", "mumkun_saat"]),
    ("kullanilabilirlik", "kullanilabilirlik_service", "hesapla", KULLAN, True, ["sozlesme.acik_tl", "sozlesme.fiyat_tl_mwh", "sozlesme.fiyat_kaynak"], [],
     ["A_t", "A_e", "ariza_saat", "veri_orani", "sozlesme.esik", "sozlesme.acik_puan", "sozlesme.acik_kwh", "sozlesme.A_gercek"]),
    ("kirlenme", "kirlenme_service", "ozet", KIRLENME, True, ["kayip.son30_kayip_tl", "kayip.temizlik", "kayip.temizlik_neden"], [],
     ["age_7g", "pr_acik_7g", "age_egim_pct_ay", "yorum", "kayip.son30_kayip_kwh", "kayip.son7_gunluk_kayip_pct", "kayip.referans_pr", "kayip.nitelik", "kayip.pencere_kayip_kwh"]),
    ("sayac", "sayac_service", "ozet", SAYAC, True,
     ["scada.bedel_tl_ay", "scada.toplam_tl", "scada.toplam_aski_tl", "scada.toplam_aski_disi_tl", "scada.kalemler.0.tutar_tl", "ayar.sistem_kullanim_bedeli_tl_ay"], [],
     ["gelis", "fark", "segment", "scada.durum", "scada.kopukluk_gun", "scada.kalemler.0.etiket", "scada.kalemler.0.kat", "scada.kalemler.0.aski", "scada.tutar_niteligi", "ayar.sayac_turu", "ayar.scada_durum"]),
    ("bankable", "bankable_service", "getir", BANKABLE, False, [], ["gelir"], ["p50_kwh", "bir_yil", "n_yil", "N_yil", "sigma_toplam", "hesap_zamani"]),
    ("p-degerleri", "pdeger_service", "hesapla", PDEGER, True, [], ["gelir"], ["p50_kwh", "tek_yil", "omur_ortalamasi", "n_yil", "kiyas", "durum"]),
]
DUSUM = {"kayip-ayrisimi": tl_dusum.kayip_ayrisimi, "kullanilabilirlik": tl_dusum.kullanilabilirlik, "kirlenme": tl_dusum.kirlenme, "sayac": tl_dusum.sayac,
         "bankable": tl_dusum.gelir_blogu, "p-degerleri": tl_dusum.gelir_blogu}


def _al(govde, yol: str):
    for p in yol.split("."):
        govde = govde[int(p)] if isinstance(govde, list) else govde[p]
    return govde


def _tutar_yok(yanit) -> bool:
    return "7711" not in json.dumps(yanit, ensure_ascii=False)


@pytest.fixture()
def onbellekli(monkeypatch, tmp_path):
    """Yanıt önbelleği AÇIK (bellek + dosya katmanı), damga sabit. `rol(...)` isteği yapan kullanıcının rolünü değiştirir; `sayac` üretimleri sayar."""
    from pvquant.services import damga_service, plant_service, yanit_isitici, yanit_onbellegi
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK", "1")
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path))
    yanit_onbellegi.temizle(); yanit_isitici._SON_ETAG.clear()
    monkeypatch.setattr(damga_service, "hesapla", lambda t, p: {"son_kosu": "2026-12-29T12:52:00"})
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(SATIR))
    durum = {"rol": "viewer", "uretim": {}}
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": durum["rol"], "exp": 0}

    def _servis(modul: str, islev: str, govde: dict):
        """Servis işlevi `govde`nin AYNI nesnesini döndürür (kayıt / paylaşılan nesne gibi) ve çağrıyı sayar."""
        import importlib
        m = importlib.import_module(f"pvquant.services.{modul}")
        monkeypatch.setattr(m, islev, lambda *a, **k: durum["uretim"].__setitem__(modul, durum["uretim"].get(modul, 0) + 1) or govde)
    yield TestClient(api_main.app), durum, _servis
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
    yanit_onbellegi.ucustakileri_bekle(); yanit_onbellegi.temizle(); yanit_isitici._SON_ETAG.clear()


# ---------------------------------------------------------------- beş karma uç + EK-1: izleyici → yönetici → editör, önbellek AÇIK
@pytest.mark.parametrize("yol,modul,islev,ornek,onbellek,bos,yok,ayni", KARMA, ids=[k[0] for k in KARMA])
def test_karma_uc_izleyicide_tutar_yok_teknik_veri_saglam_onbellek_bozulmaz(onbellekli, yol, modul, islev, ornek, onbellek, bos, yok, ayni):
    c, durum, servis = onbellekli
    govde = copy.deepcopy(ornek); once = copy.deepcopy(govde)
    servis(modul, islev, govde)
    al = lambda: c.get(f"/v1/plants/{PLANT}/{yol}")   # noqa: E731

    durum["rol"] = "viewer"                                       # İLK istek izleyiciden: önbelleği izleyici doldurur
    y = al(); assert y.status_code == 200, "karma uç izleyiciye 403 dönmez (ekran onsuz çalışmaz)"
    v = y.json()
    assert v["tl_gizli"] is True and _tutar_yok(v), f"izleyici yanıtında tutar kaldı: {yol}"
    for p in bos:
        assert _al(v, p) is None, (yol, p)
    for a in yok:
        assert a not in v, (yol, a)
    for p in ayni:
        assert _al(v, p) == _al(once, p), ("teknik veri izleyicide aynen", yol, p)
    assert set(v) - {"tl_gizli"} == set(once) - set(yok), "yanıt biçimi: düşülen blok dışında alan eklenmez / eksilmez"

    for rol in ("admin", "editor"):                               # izleyiciden SONRA: aynı önbellek kaydından TAM tutar
        durum["rol"] = rol
        tam = al().json()
        assert tam == once and "tl_gizli" not in tam, (yol, rol, "izleyici isteği ortak kaydı bozmadı")
        assert not _tutar_yok(tam)
    durum["rol"] = "viewer"
    assert _tutar_yok(al().json())                                # yönetici tam yanıt aldıktan sonra da izleyici kopyası tutarsız
    for rol in ("", "operator", "VIEWER", None):                  # tek rol kaynağı: boş / bilinmeyen rol de görmez
        durum["rol"] = rol
        assert _tutar_yok(al().json()), (yol, rol)
    assert govde == once, "servisin döndürdüğü nesne (önbellekteki / kayıttaki gövde) yerinde değişmedi"
    if onbellek:
        assert durum["uretim"][modul] == 1, "bütün yanıtlar TEK üretimden: önbellek anahtarı role bağlı değil, düşüm önbellekten sonra"


def test_dusum_islevleri_kopya_doner_eksik_alan_eklemez():
    for ad, ornek in (("kayip-ayrisimi", KAYIP), ("kullanilabilirlik", KULLAN), ("kirlenme", KIRLENME), ("sayac", SAYAC), ("bankable", BANKABLE), ("p-degerleri", PDEGER)):
        f = DUSUM[ad]; g = copy.deepcopy(ornek); once = copy.deepcopy(g)
        y = f(g)
        assert g == once and y is not g and _tutar_yok(y) and y["tl_gizli"] is True, ad
        assert f(y) == y, f"düşüm tekrarlanabilir: {ad}"
        for bos in (None, [], "metin", 3):                        # beklenmeyen gövde aynen
            assert f(bos) is bos or f(bos) == bos
    # hesaplanamayan / yetersiz yanıtta olmayan alan EKLENMEZ (yanıt biçimi genişlemez)
    assert tl_dusum.kayip_ayrisimi({"durum": "yetersiz", "not": "ölçüm yok"}) == {"durum": "yetersiz", "not": "ölçüm yok", "tl_gizli": True}
    assert tl_dusum.kullanilabilirlik({"durum": "ok", "A_t": 0.9, "sozlesme": None}) == {"durum": "ok", "A_t": 0.9, "sozlesme": None, "tl_gizli": True}
    assert tl_dusum.kirlenme({"durum": "ok", "kayip": {"durum": "yetersiz", "aciklama": "x"}}) == {"durum": "ok", "kayip": {"durum": "yetersiz", "aciklama": "x"}, "tl_gizli": True}
    assert tl_dusum.sayac({"segment": "lisansli", "scada": None, "ayar": {"sayac_turu": None}}) == {"segment": "lisansli", "scada": None, "ayar": {"sayac_turu": None}, "tl_gizli": True}
    assert tl_dusum.gelir_blogu({"p50_kwh": 1.0}) == {"p50_kwh": 1.0, "tl_gizli": True}
    # uygula: TL gören role AYNI nesne (kopya maliyeti yok), görmeyene kopya
    g = {"gelir": {"p50_tl": 1.0}, "p50_kwh": 2.0}
    assert tl_dusum.uygula(True, g, tl_dusum.gelir_blogu) is g and tl_dusum.uygula(False, g, tl_dusum.gelir_blogu) == {"p50_kwh": 2.0, "tl_gizli": True}


def test_karma_uclar_dusumu_onbellekten_sonra_ve_tek_rol_kaynagindan_yapar():
    """Sıra ve kaynak bekçisi: rota önce önbelleği okur, sonra `tl_dusum.uygula(tl_gorur(claims), …)`; üretici (ısıtıcının da çağırdığı) düşüm yapmaz."""
    ucs = {"sayac_ozet": "sayac", "kullanilabilirlik_uc": "kullanilabilirlik", "kayip_ayrisimi_uc": "kayip_ayrisimi", "kirlenme_uc": "kirlenme", "p_degerleri_uc": "gelir_blogu"}
    for ad, dusur in ucs.items():
        k = inspect.getsource(getattr(api_main, ad))
        assert k.count("yanit_onbellegi.getir(") == 1 and k.count(f"_tl_dusum.uygula(tl_gorur(claims), govde, _tl_dusum.{dusur})") == 1, ad
        assert k.index("yanit_onbellegi.getir(") < k.index("_tl_dusum.uygula("), ad
        assert "tl_dusum" not in inspect.getsource(getattr(api_main, f"_{ad}_uret")), f"üretici tam gövde üretir: {ad}"
    assert "_tl_dusum.uygula(tl_gorur(claims), r, _tl_dusum.gelir_blogu)" in inspect.getsource(api_main.bankable)
    # tek rol kaynağı: düşüm modülü rol bilmez; kapı `deps.tl_gorur` → `pvquant.yetki`
    k = inspect.getsource(tl_dusum)
    assert "viewer" not in k and "TL_ROLLERI" not in k and "claims" not in k
    from apps.api import deps
    assert "tl_rolu(claims.get(\"role\"))" in inspect.getsource(deps.tl_gorur)


# ---------------------------------------------------------------- özü tutar olan uçlar: izleyiciye 403 (hesap hiç koşmaz)
@pytest.fixture()
def istemci(monkeypatch):
    from pvquant.services import plant_service
    monkeypatch.setattr(plant_service, "getir", lambda t, p: dict(SATIR, params_json={"tarife": dict(TARIFE)}))
    monkeypatch.setattr(api_main.yanit_onbellegi, "getir_kiraci", lambda t, anahtar, uret, **k: uret())

    def _rol(rol):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": rol, "exp": 0}
        return TestClient(api_main.app)
    yield _rol
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


TARIFE = {"tip": "yekdem", "rejim": "7189", "tesis_tipi": "gunes", "yerli_katki": True, "baz_yili": 2027, "tl_mwh": 28007711.0, "prim_oran": 0.057711, "sabit_ek_tl_mwh": 17711.0,
          "usd_cent_kwh": 13.37711, "kur_tl_usd": 42.57711, "yerli_katki_usd_cent": 0.87711, "gunduz_tl_mwh": 27711.0, "puant_tl_mwh": 37711.0, "gece_tl_mwh": 17711.5, "eskalasyon_yillik": 0.127711}


def test_ozu_tutar_olan_uclar_izleyiciye_403_hesap_kosmaz(istemci, monkeypatch):
    from apps.api.deps import TL_KAPALI
    from pvquant.services import dengesizlik_service, yekdem_service
    cagri = []
    monkeypatch.setattr(dengesizlik_service, "dsg_ozet", lambda t, **k: cagri.append("dsg") or {"n_saat": 24, "net_tl": 1237711.0, "uyeler": {}})
    monkeypatch.setattr(dengesizlik_service, "portfoy_kupst_ozet", lambda t, **k: cagri.append("kupst") or {"kupst_toplam_tl": 4567711.0, "uevcbler": []})
    monkeypatch.setattr(dengesizlik_service, "dsg_uye_csv", lambda o: "uye;edt_dsg_tl\nA;1237711\n")
    monkeypatch.setattr(yekdem_service, "ozet", lambda t, plant, gun=90: cagri.append("yekdem") or {"rejim": "7189", "fiyat": {"toplam_tl_mwh": 5557711.0}})
    monkeypatch.setattr(api_main._denetim, "kaydet", lambda *a, **k: cagri.append("denetim"))
    yollar = ["/v1/portfoy/dsg", "/v1/portfoy/dsg.csv", "/v1/portfoy/kupst", f"/v1/plants/{PLANT}/yekdem"]
    for rol in ("viewer", "", "operator", None):                  # izleyici + boş / bilinmeyen rol
        c = istemci(rol)
        for yol in yollar:
            y = c.get(yol)
            assert y.status_code == 403 and y.json()["detail"] == TL_KAPALI, (rol, yol, y.status_code)
    assert cagri == [], "kapalı uçta hesap ve denetim kaydı HİÇ koşmaz"
    for rol in ("editor", "admin"):
        c = istemci(rol)
        for yol in yollar:
            y = c.get(yol)
            assert y.status_code == 200 and "7711" in y.text, (rol, yol)
    assert cagri.count("dsg") == 4 and cagri.count("kupst") == 2 and cagri.count("yekdem") == 2 and cagri.count("denetim") == 2   # denetim: yalnız CSV indirmesi
    for ad in ("portfoy_dsg", "portfoy_dsg_csv", "portfoy_kupst", "yekdem_ozet"):
        assert "claims=Depends(tl_yetkisi())" in inspect.getsource(getattr(api_main, ad)), ad


def test_tarife_izleyicide_tur_acik_fiyat_kapali_kayit_degismez(istemci):
    v = istemci("viewer").get(f"/v1/plants/{PLANT}/tarife")
    assert v.status_code == 200, "tarife ucu izleyiciye 403 dönmez: Santral ayarları tarifenin türünü gösterir"
    assert v.json() == {"tarife": {"tip": "yekdem", "rejim": "7189", "tesis_tipi": "gunes", "yerli_katki": True, "baz_yili": 2027}, "tl_gizli": True} and _tutar_yok(v.json())
    for rol in ("editor", "admin"):
        assert istemci(rol).get(f"/v1/plants/{PLANT}/tarife").json() == {"tarife": TARIFE}
    for rol in ("", "operator"):
        assert _tutar_yok(istemci(rol).get(f"/v1/plants/{PLANT}/tarife").json())
    # açık liste: tarifeye eklenen yeni alan izleyiciye kendiliğinden açılmaz; tarife yoksa yanıt aynı
    assert tl_dusum.tarife({"tarife": {"tip": "sabit", "tl_mwh": 1.0, "yeni_alan_tl": 2.0, "yeni_katsayi": 3.0}}) == {"tarife": {"tip": "sabit"}, "tl_gizli": True}
    assert tl_dusum.tarife({"tarife": None}) == {"tarife": None, "tl_gizli": True}
    assert tl_dusum.TARIFE_ACIK_ALANLAR == ("tip", "rejim", "tesis_tipi", "yerli_katki", "baz_yili")


# ---------------------------------------------------------------- portföy: iç içe tutarlar ad kuralıyla düşer
PF_GENEL = {
    "durum": "ok", "portfoy_id": "pf1", "tur": "dsg",
    "kpi": {"kurulu_mw": 313.5, "santral": 3, "yarin": {"mwh": 812.4}, "sapma": {"mwh": -12.3, "pct": -1.5}, "dengesizlik": {"tl": 1237711.0, "tek_basina_tl": 2237711.0, "santral_toplami_tl": 3237711.0, "nitelik": "tahmini"}},
    "finans": {"gorunum": "nakit", "kismi": False, "kapsam": {"saat": 24, "santral": 3}, "satis": {"kod": "satis_geliri", "ad": "Satış geliri", "tutar_tl": 9007711.0, "nitelik": "tahmini"},
               "kalemler": [{"kod": "satis_geliri", "ad": "Satış geliri", "tutar_tl": 9007711.0, "toplanir": True}, {"kod": "dengesizlik", "ad": "Dengesizlik", "tutar_tl": -1237711.0, "toplanir": True}],
               "net": {"tutar_tl": 7777711.0, "nitelik": "tahmini", "etiket": "net"}, "toplam": {"tutar_tl": 8887711.0, "nitelik": "tahmini"},
               "rejimler": {"yekdem": {"tutar_tl": 4447711.0, "santral": 2}}, "toplama_girmeyen": ["GES C"],
               "bakislar": {"tek_basina_H_tl": 117711.0, "kural_H_tl": 127711.0, "netlesme_farki_H_tl": 137711.0, "h_disi_tek_basina_tl": 147711.0, "portfoy_dengesizlik_tl": 157711.0,
                            "saat_kumesi": {"h_saat": 24, "h_disi_saat": 0, "h_disi_uye": {"GES A": 167711.0}}},
               "on_hesap": {"durum": "on_hesap", "etiket": "2027 ön hesap", "tutarlar": {"edt": 177711.0}, "kesin_tutarlar": {"edt": 187711.0}, "santral_tutar_tl": {"GES A": 197711.0}}},
    "uretim": {"program_mwh": 812.4, "gerceklesen_mwh": 800.1, "sapma_mwh": -12.3, "saat": 24}, "gunluk": [{"gun": "2026-09-10", "program_mwh": 812.4}],
    "santraller": [{"plant_id": "p1", "ad": "GES A", "uyelik_durumu": "aktif", "program_mwh": 400.0, "sapma_mwh": -6.0, "tek_basina_tl": 207711.0, "net_tl": 217711.0, "pay_pct": 49.2}],
    "eylemler": [{"kod": "pencere", "duzey": "eylem", "metin": "Bildirim penceresi açık."},
                 {"kod": "maruziyet", "duzey": "bilgi", "metin": "Beklenen 12 MWh sapmanın tahmini uzlaştırma etkisi yaklaşık 227711 … 237711 TL", "dayanak": {"aralik_tl": {"p25": 227711.0}, "oran_tl_mwh": {"p50": 247711.0}}}],
    "on_hesap": {"durum": "on_hesap", "tutarlar": {"edt": 177711.0}, "kesin_tutarlar": None},
    "meta": {"surum": "t", "finans_meta": {"hesap_durumu": "tam", "on_hesap": {"tutarlar": {"edt": 177711.0}}, "kupst_toplam_tl": 257711.0}, "sapma_meta": {"saat": 24}}}


def test_portfoy_dusumu_her_derinlikte_tutari_bosaltir_teknik_veriyi_korur():
    once = copy.deepcopy(PF_GENEL)
    y = tl_dusum.portfoy(PF_GENEL)
    assert once == PF_GENEL and y is not PF_GENEL and _tutar_yok(y) and y["tl_gizli"] is True
    # teknik alanlar aynen
    assert y["kpi"]["kurulu_mw"] == 313.5 and y["kpi"]["yarin"] == {"mwh": 812.4} and y["kpi"]["sapma"] == {"mwh": -12.3, "pct": -1.5} and y["uretim"] == once["uretim"] and y["gunluk"] == once["gunluk"]
    assert y["kpi"]["dengesizlik"] == {"tl": None, "tek_basina_tl": None, "santral_toplami_tl": None, "nitelik": "tahmini"}
    assert y["santraller"] == [{"plant_id": "p1", "ad": "GES A", "uyelik_durumu": "aktif", "program_mwh": 400.0, "sapma_mwh": -6.0, "tek_basina_tl": None, "net_tl": None, "pay_pct": 49.2}]
    f = y["finans"]
    assert f["kapsam"] == {"saat": 24, "santral": 3} and f["kismi"] is False and f["toplama_girmeyen"] == ["GES C"] and f["gorunum"] == "nakit"
    assert [k["ad"] for k in f["kalemler"]] == ["Satış geliri", "Dengesizlik"] and all(k["tutar_tl"] is None for k in f["kalemler"]) and f["net"] == {"tutar_tl": None, "nitelik": "tahmini", "etiket": "net"}
    assert f["rejimler"] == {"yekdem": {"tutar_tl": None, "santral": 2}} and f["bakislar"]["saat_kumesi"] == {"h_saat": 24, "h_disi_saat": 0, "h_disi_uye": None}
    assert f["on_hesap"] == {"durum": "on_hesap", "etiket": "2027 ön hesap", "tutarlar": None, "kesin_tutarlar": None, "santral_tutar_tl": None}
    assert y["eylemler"] == [{"kod": "pencere", "duzey": "eylem", "metin": "Bildirim penceresi açık."}], "tutarı METNİNDE taşıyan eylem listeden çıkar"
    assert y["meta"]["finans_meta"] == {"hesap_durumu": "tam", "on_hesap": {"tutarlar": None}, "kupst_toplam_tl": None} and y["meta"]["sapma_meta"] == {"saat": 24}
    assert set(y) - {"tl_gizli"} == set(once), "anahtar kümesi aynı (yanıt biçimi değişmez)"
    # ad kuralı: «_tl» / «_tl_mwh» son eki + adı kurala uymayan taşıyıcılar; piyasa fiyatı (ptf) ve pay yüzdesi tutar değildir
    d = tl_dusum.portfoy({"a_tl": 1.7711, "ucret_tl_mwh": 2.7711, "tl": 3.7711, "santral_tl": {"A": 4.7711}, "kupst_uevcb": {"U1": 5.7711}, "kazanc_pct": 6.7711, "params_json": {"tarife": {"tl_mwh": 7.7711}},
                          "maruziyet": {"oran_tl_mwh": {"p50": 8.7711}, "saat": 3}, "saatlik": [{"saat": "10:00", "ptf": 2500.0, "mwh": 1.5}], "pay_pct": 40.0, "tutar": "metin değil sayı değil", "atl": 9.0,
                          "oneriler": [{"kod": "maruziyet", "metin": "… 17711 TL"}, {"kod": "revizyon", "metin": "09:00 saatini revize edin"}]})
    assert d == {"a_tl": None, "ucret_tl_mwh": None, "tl": None, "santral_tl": None, "kupst_uevcb": None, "kazanc_pct": None, "params_json": None, "maruziyet": {"oran_tl_mwh": None, "saat": 3},
                 "saatlik": [{"saat": "10:00", "ptf": 2500.0, "mwh": 1.5}], "pay_pct": 40.0, "tutar": "metin değil sayı değil", "atl": 9.0, "oneriler": [{"kod": "revizyon", "metin": "09:00 saatini revize edin"}], "tl_gizli": True}
    assert tl_dusum.portfoy([{"x_tl": 1.0}]) == [{"x_tl": None}] and tl_dusum.portfoy(None) is None
    # üye ayarları: /portfoyler/{id} ve /uyeler yanıtındaki params_json (tarife fiyatı) izleyicide boş
    u = tl_dusum.portfoy({"uyeler": [{"plant_id": "p1", "ad": "GES A", "kapasite_kwp": 1000.0, "params_json": {"tarife": dict(TARIFE)}}]})
    assert u == {"uyeler": [{"plant_id": "p1", "ad": "GES A", "kapasite_kwp": 1000.0, "params_json": None}], "tl_gizli": True}
    # program: maliyet sıralaması ve yön duyarlılığı da boş; senaryo listesi ve santral programı (MWh) kalır
    pr = tl_dusum.portfoy_program(PF_PROGRAM)
    assert _tutar_yok(pr) and pr["tercih"] is None and pr["duyarlilik"] is None and pr["secenek_programlari"] == PF_PROGRAM["secenek_programlari"] and pr["beklenti"] == PF_PROGRAM["beklenti"]
    assert pr["senaryolar"] == [{"kod": "taslak", "ad": "Taslak", "beklenen_tl": None, "p10_tl": None, "p50_tl": None, "p90_tl": None, "kayip_tl": None, "kupst_tl": None, "netlesme_farki_tl": None,
                                 "santral": [{"ad": "GES A", "plant_id": "p1", "taslak_mwh": 400.0, "senaryo_mwh": 400.0, "degisen_saat": 0, "kupst_tl": None}]}]
    assert tl_dusum.portfoy_program({"durum": "tahmin_yok", "senaryolar": None, "tercih": None}) == {"durum": "tahmin_yok", "senaryolar": None, "tercih": None, "tl_gizli": True}
    # sonuç arşivi: tamamı tutar olan türlerde `sonuc` boş, kimlik kalır; öteki türlerde ad kuralı
    for tur in ("finans", "kapanis"):
        k = tl_dusum.portfoy_gecmis_kaydi({"id": "k1", "tur": tur, "donem_kodu": "2026-09", "sonuc": {"toplam": {"gelir": 9997711.0}, "santraller": [{"gelir": 17711.0}]}, "meta": {"on_hesap": {"tutarlar": {"x": 27711.0}}, "uyelik_anlik": [1]}})
        assert k == {"id": "k1", "tur": tur, "donem_kodu": "2026-09", "sonuc": None, "meta": {"on_hesap": {"tutarlar": None}, "uyelik_anlik": [1]}, "tl_gizli": True}
    k = tl_dusum.portfoy_gecmis_kaydi({"id": "k2", "tur": "dsg", "sonuc": {"durum": "ok", "dsg": {"edt_dsg_tl": 37711.0, "sapma_mwh": 4.2}}, "meta": {}})
    assert k == {"id": "k2", "tur": "dsg", "sonuc": {"durum": "ok", "dsg": {"edt_dsg_tl": None, "sapma_mwh": 4.2}}, "meta": {}, "tl_gizli": True}


PF_PROGRAM = {"durum": "ok", "gun": "2026-09-12", "tz": "Europe/Istanbul", "kural": "program", "kesim": "2026-09-11T15:30", "beklenti": {"bagimsiz_mwh": 812.4, "naif_mwh": 800.0}, "rho": 0.31,
              "guven": {"acik": True, "neden": None}, "saatlik": [{"saat": "10:00", "mwh": 55.2, "ptf": 2500.0}], "senaryo_saatleri": ["10:00", "11:00"],
              "senaryolar": [{"kod": "taslak", "ad": "Taslak", "beklenen_tl": 317711.0, "p10_tl": 327711.0, "p50_tl": 337711.0, "p90_tl": 347711.0, "kayip_tl": 357711.0, "kupst_tl": 367711.0, "netlesme_farki_tl": 377711.0,
                              "santral": [{"ad": "GES A", "plant_id": "p1", "taslak_mwh": 400.0, "senaryo_mwh": 400.0, "degisen_saat": 0, "kupst_tl": 387711.0}]}],
              "tercih": {"en_dusuk": "taslak", "guclu": False, "fark_tl": 397711.0, "yayilim_tl": 407711.0, "metin": "Seçenekler arasındaki fark küçük."},
              "duyarlilik": {"bagimsiz_tl": 417711.0, "alternatif_tl": 427711.0, "fark_tl": 437711.0}, "secenek_programlari": {"taslak": {"GES A": [200.0, 200.0]}}, "meta": {"spread": 0.12}}
PF_NETLESME = {"durum": "ok", "portfoy_id": "pf1", "tur": "dsg", "kural_durumu": "gecerli", "bakislar": dict(PF_GENEL["finans"]["bakislar"]), "saat_kumesi": {"h_saat": 24, "h_disi_uye": {"GES A": 447711.0}},
               "kaynak": {"asim_tl": 457711.0, "grup_tl": 467711.0, "kupst_tl": 477711.0, "dagitilamayan_tl": 0.7711, "esik_mwh": 2.0, "karsit_mwh": 1.4, "uyarilar": []},
               "dagilim": {"dagitilamayan_tl": 0.7711, "uyeler": [{"ad": "GES A", "pay_pct": 50.0, "tek_basina_tl": 487711.0, "dagitilan_tl": 497711.0, "fark_tl": 507711.0, "kupst_tl": 517711.0, "ucret_tl": 527711.0}]},
               "uye_detay": {"GES A": {"sapma_mwh": 4.2, "kupst_uevcb": {"U1": 537711.0}}}, "on_hesap": None, "meta": {"on_hesap": None}}
PF_DSG = {"durum": "ok", "dsg": {"edt_tek_tl": 547711.0, "edt_dsg_tl": 557711.0, "sapma_net_mwh": 3.3}, "perspektifler": {"sozlesmesel": {"etiket": "Sözleşmeye dayalı dağılım", "toplam": {"toplam_tl": 567711.0}}}, "uyeler": [{"ad": "GES A", "sapma_mwh": 4.2}]}


@pytest.fixture()
def pf(onbellekli, monkeypatch):
    """Portföy uçları: önbellek AÇIK, portföy damgası sabit, kapı ve servisler taklit (üretim sayılır)."""
    from pvquant.services import portfoy_alan_service as pa
    from pvquant.services import portfoy_dsg_service as sd
    from pvquant.services import portfoy_program_service as pps
    from pvquant.services import portfoy_varlik_service as pv
    from pvquant.services import yanit_onbellegi
    c, durum, _servis = onbellekli
    say = durum["uretim"]
    monkeypatch.setattr(yanit_onbellegi, "_portfoy_etag", lambda t, p: "pf-e1")
    monkeypatch.setattr(api_main, "_pf_kapi", lambda claims, portfoy_id: {"id": portfoy_id})
    arti = lambda ad, govde: (say.__setitem__(ad, say.get(ad, 0) + 1) or govde)   # noqa: E731
    monkeypatch.setattr(pa, "genel", lambda t, p, donem, gorunum, gun, claims, parca=None: arti("genel", PF_GENEL))
    monkeypatch.setattr(pa, "netlesme", lambda t, p, donem, anahtar, gun, claims: arti("netlesme", PF_NETLESME))
    monkeypatch.setattr(sd, "donem", lambda t, p, donem, ur, gun, anahtar=None: arti("dsg", PF_DSG))
    monkeypatch.setattr(pps, "hazirla", lambda t, p, hedef, simdi: arti("program", PF_PROGRAM))
    monkeypatch.setattr(pv, "portfoy", lambda t, p, tarih=None: arti("portfoy", {"id": p, "ad": "DSG-1", "tur": "dsg", "uyeler": [{"plant_id": "p1", "ad": "GES A", "params_json": {"tarife": dict(TARIFE)}}]}))
    monkeypatch.setattr(pv, "uyeler", lambda t, p, tarih=None, *a, **k: arti("uyeler", [{"plant_id": "p1", "ad": "GES A", "kapasite_kwp": 1000.0, "params_json": {"tarife": dict(TARIFE)}}]))
    monkeypatch.setattr(pv, "sonuc_gecmisi", lambda t, p, tur, donem, n: arti("gecmis", [{"id": "k1", "tur": "finans", "donem_kodu": "2026-09", "meta_json": {"on_hesap": {"tutarlar": {"edt": 177711.0}}, "uyelik_anlik": [1]}}]))
    return c, durum


PFID = "22222222-2222-4222-8222-222222222222"
PF_UCLAR = [("genel", "genel", PF_GENEL, False), ("netlesme", "netlesme", PF_NETLESME, False), ("dsg", "dsg", PF_DSG, False), ("program?hedef=yarin&simdi=2026-09-11T10:00:00%2B03:00", "program", PF_PROGRAM, True)]


@pytest.mark.parametrize("yol,ad,ornek,ortak_onbellek", PF_UCLAR, ids=[u[1] for u in PF_UCLAR])
def test_portfoy_uclari_izleyicide_tutar_yok_yonetici_tam_onbellek_bozulmaz(pf, yol, ad, ornek, ortak_onbellek):
    c, durum = pf
    once = copy.deepcopy(ornek)
    al = lambda: c.get(f"/v1/portfoyler/{PFID}/{yol}")   # noqa: E731
    durum["rol"] = "viewer"
    y = al(); assert y.status_code == 200, (ad, y.text[:200])
    v = y.json()
    assert v["tl_gizli"] is True and _tutar_yok(v) and set(v) - {"tl_gizli"} == set(once), ad
    for rol in ("admin", "editor"):
        durum["rol"] = rol
        tam = al().json()
        assert tam == once and not _tutar_yok(tam), (ad, rol, "izleyiciden sonra tam tutar")
    durum["rol"] = "viewer"
    assert al().json() == v                                       # yöneticiden sonra da aynı izleyici kopyası
    for rol in ("", "operator"):
        durum["rol"] = rol
        assert _tutar_yok(al().json()), (ad, rol)
    assert ornek == once, "servisin döndürdüğü / önbellekteki nesne yerinde değişmedi"
    if ortak_onbellek:                                            # sınıfsız anahtar: izleyici ve yönetici AYNI kaydı okur
        assert durum["uretim"][ad] == 1
    else:                                                         # görünürlük sınıfı anahtarda: sınıf başına tek üretim (izleyici · Editör/Yönetici · bilinmeyen rol), istek sayısı kadar değil
        assert durum["uretim"][ad] <= 3


def test_portfoy_santral_programi_izleyicide_calisir_ve_tutar_tasimaz(pf):
    c, durum = pf
    durum["rol"] = "viewer"
    y = c.get(f"/v1/portfoyler/{PFID}/senaryo/taslak/santral-programi?hedef=yarin&simdi=2026-09-11T10:00:00%2B03:00")
    assert y.status_code == 200 and y.json()["durum"] == "ok" and y.json()["santraller"][0]["toplam_mwh"] == 400.0 and _tutar_yok(y.json())
    assert "_portfoy_alan_program_govde(portfoy_id, hedef, simdi, claims)" in inspect.getsource(api_main.portfoy_senaryo_santral_programi)   # tam gövdeden okur


def test_portfoy_uyeler_ve_gecmis_izleyicide_ayar_ve_tutar_tasimaz(pf):
    c, durum = pf
    for yol in (f"/v1/portfoyler/{PFID}", f"/v1/portfoyler/{PFID}/uyeler", f"/v1/portfoyler/{PFID}/gecmis"):
        durum["rol"] = "viewer"
        v = c.get(yol); assert v.status_code == 200 and _tutar_yok(v.json()) and v.json()["tl_gizli"] is True, yol
        durum["rol"] = "admin"
        a = c.get(yol); assert a.status_code == 200 and not _tutar_yok(a.json()) and "tl_gizli" not in a.json(), yol
    durum["rol"] = "viewer"
    assert c.get(f"/v1/portfoyler/{PFID}/uyeler").json()["uyeler"] == [{"plant_id": "p1", "ad": "GES A", "kapasite_kwp": 1000.0, "params_json": None}]
    # her portföy okuma ucu izleyici kopyasından geçer; yazma ve TL'siz uçlar dışarıda
    for ad in ("portfoy_getir", "portfoy_uyeler", "portfoy_dsg_perspektif", "portfoy_revizyon", "portfoy_gecmis", "portfoy_gecmis_kayit", "portfoy_alan_genel", "portfoy_alan_program", "portfoy_alan_netlesme"):
        assert inspect.getsource(getattr(api_main, ad)).count("_pf_tl(claims, ") == 1, ad
    assert "_tl_dusum.portfoy_gecmis_kaydi" in inspect.getsource(api_main.portfoy_gecmis_kayit) and "_tl_dusum.portfoy_program" in inspect.getsource(api_main.portfoy_alan_program)
    assert "obj if tl_gorur(claims) else" in inspect.getsource(api_main._pf_tl)


# ---------------------------------------------------------------- çapraz denetim O-1: /eak (işletme ayarları) temizlik maliyeti
def test_eak_izleyicide_temizlik_maliyeti_yok_editor_ve_yoneticide_var(monkeypatch):
    from pvquant.services import dengesizlik_service, kgup_service, plant_service
    ayar = {"eak_kw": 750.0, "kupst_n": 3, "kullanilabilirlik_sozlesme": 0.99, "butce_kwh_yil": 1650000.0, "pr_referans": 0.84, "temizlik_maliyeti_tl": 457711.0, "son_temizlik_tarihi": "2026-10-12"}
    kayit = dict(SATIR, params_json=ayar)   # servis her istekte AYNI satırı / AYNI ayar sözlüğünü döndürür (süreç içi önbellek gibi)
    monkeypatch.setattr(plant_service, "getir", lambda t, p: kayit)
    monkeypatch.setattr(kgup_service, "eak_etkin", lambda row, gun: {"kw": 750.0, "kaynak": "ayar"})
    monkeypatch.setattr(dengesizlik_service, "pozisyon_ayari", lambda pj: {"tur": "uretim"})
    durum = {"rol": "viewer"}
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": durum["rol"], "exp": 0}
    try:
        c = TestClient(api_main.app)
        al = lambda: c.get(f"/v1/plants/{PLANT}/eak")   # noqa: E731
        y = al(); assert y.status_code == 200, "ayar okuma ucu izleyiciye 403 dönmez (form onunla açılır)"
        v = y.json()
        assert "temizlik_maliyeti_tl" not in v and v["tl_gizli"] is True and _tutar_yok(v)
        assert (v["eak_kw"], v["kupst_n"], v["kullanilabilirlik_sozlesme"], v["butce_kwh_yil"], v["pr_referans"], v["son_temizlik_tarihi"]) == (750.0, 3, 0.99, 1650000.0, 0.84, "2026-10-12")
        for rol in ("editor", "admin"):                                   # izleyiciden SONRA: tam yanıt
            durum["rol"] = rol
            tam = al().json()
            assert tam["temizlik_maliyeti_tl"] == 457711.0 and "tl_gizli" not in tam and set(tam) == set(v) - {"tl_gizli"} | {"temizlik_maliyeti_tl"}
        for rol in ("viewer", "", "operator", None):
            durum["rol"] = rol
            assert "temizlik_maliyeti_tl" not in al().json(), rol
        assert ayar["temizlik_maliyeti_tl"] == 457711.0, "kayıtlı ayar değişmedi"
    finally:
        api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
    assert "_tl_dusum.uygula(tl_gorur(claims), _eak_yaniti(row, pj), _tl_dusum.eak)" in inspect.getsource(api_main.eak_oku)
    assert tl_dusum.eak({"eak_kw": 1.0}) == {"eak_kw": 1.0, "tl_gizli": True} and tl_dusum.eak(None) is None
