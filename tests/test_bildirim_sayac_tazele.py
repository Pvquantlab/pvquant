"""Bildirim saati sayacı önbellekte donmaz (29.12.2026 canlı ekran kontrolü bulgusu).

Bulgu: Genel bakış gövdesi yanıt önbelleğinde (damga + 15 dk, bayat-önce) saklanırken «bildirim saati açık, N dk kaldı» sayacı ve 15:30
eşiğine bağlı durum / eylem cümlesi üretildiği andaki hâliyle donuyordu (15:09'da «34 dk kaldı»; 15:30'dan sonra ~15 dk «açık»). KGÜP sayfasının
adım hattı aynı yanıtı okuduğu için o da bayattı.

Kural: `/genel-bakis` ucu önbellekten dönen gövdenin KOPYASINDA «Yarın programı» kartını o anki bildirim penceresiyle yeniden kurar. Hüküm
yeniden YAZILMAZ: `durum_sozlugu.kgup_durumu` ve `genel_bakis_service.program_zinciri` saklanan girdilerle yeniden çağrılır; sonuç, aynı anda
sıfırdan üretilen gövdeyle birebir aynıdır. Önbellekteki ortak nesne değişmez (izleyici tutar düşümüyle aynı kural). Veritabanı gerekmez."""
import copy
import datetime as dt
import inspect
import itertools
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

from apps.api import main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.ext.turkiye import kgup
from pvquant.services import durum_sozlugu as ds
from pvquant.services import genel_bakis_service as gb

IST = ZoneInfo("Europe/Istanbul")
KOSU = "2026-12-29T09:52:45+00:00"
BEYAN = "2026-12-29T11:40:00+00:00"
SAATLER = ("13:30", "14:00", "14:56", "15:09", "15:30", "15:31", "16:45")   # erken · açık (sınır dâhil) · geçti


def _an(saat: str, gun: int = 29) -> dt.datetime:
    s, d = saat.split(":")
    return dt.datetime(2026, 12, gun, int(s), int(d), tzinfo=IST)


def _pencere(an: dt.datetime) -> dict:
    return kgup.teslim_durumu(pd.Timestamp(an))


def _govde(an: dt.datetime, *, surum=None, bildirilen=None, yukumlu=True, kosu=KOSU) -> dict:
    """`genel_bakis_service.ozet` gövdesinin pencereye bağlı kısmı, GERÇEK kurucularla (sözlük + program zinciri + kart), verilen anda üretilmiş.
    Saklandığı biçimde (JSON kodlanmış) döner."""
    kgd = ds.kgup_durumu(yukumlu, kosu, surum, bildirilen, _pencere(an), eksik=(["uevcb"] if yukumlu else []))
    kg, eylem = gb.program_zinciri({"boyutlar": {"kgup": kgd}})
    kartlar = {
        "bugun": gb._kart("saglikli", "bugünün ölçümü henüz gelmedi", beklenen_kwh=276000.0),
        "yarin": gb._kart(kg["durum"], kg["neden"], etiket=(gb.PROGRAM_HAZIR_ETIKET if kg["durum"] == "saglikli" else None), beklenen_kwh=544384.0, program=kg,
                          donem="2026-12-30", kapsam="seçili santral", program_mwh=544.384, program_kosu=KOSU, eylem=eylem, baglanti="kgup"),
        "riskler": gb._kart("dikkat", "Uzlaştırma belgesi eksik", liste=[{"kod": "mutabakat"}], adet=1),
        "finans": gb._kart("dikkat", "Aralık 2026 kısmi hesap", son_sonuc={"donem_kodu": "2026-12", "tutar_tl": 28540019.0, "alacak_tl": 1.0, "borc_tl": 2.0, "maruziyet": {"p50": -3794000.0}},
                           epias=None, hesaplanamiyor=None, not_="Tahmini tutarlar…"),
    }
    genel = ds.en_kotu([k["durum"] for k in kartlar.values()])
    return jsonable_encoder({"zaman": "2026-12-29T11:56:00+00:00", "santral": {"id": "p1"}, "bugun_gun": "2026-12-29", "yarin_gun": "2026-12-30", **kartlar,
                             "genel": {"durum": genel.value, "etiket": ds.etiket(genel), "eylem_gereken": [k for k, v in kartlar.items() if v["durum"] in ("kritik", "dikkat")]},
                             "sozluk_surumu": ds.SOZLUK_SURUMU})


SENARYOLAR = [dict(surum=s, bildirilen=b, yukumlu=y, kosu=k) for s, b, y, k in [
    (None, None, True, KOSU),      # canlıdaki Karapınar: tahmin var, dosya indirilmedi, beyan yok
    (2, None, True, KOSU),         # dosya indirildi, beyan yok
    (None, BEYAN, True, KOSU),     # beyan yüklü, dosya indirilmedi (#171-2)
    (3, BEYAN, True, KOSU),        # ikisi de tamam
    (None, None, True, None),      # kesim öncesi tahmin yok
    (None, None, None, KOSU),      # segment seçilmedi (canlıdaki Kıvanç 2 / Format Lab)
    (None, None, False, KOSU),     # program yükümlülüğü yok
]]


# ---------------------------------------------------------------- sözlük: saklanan hüküm yeni pencereyle, kural tekrar yazılmadan
def test_sozluk_saklanan_hukmu_yeni_pencereyle_kurar_yeniden_uretimle_ayni():
    for sn, (a, b) in itertools.product(SENARYOLAR, itertools.product(SAATLER, SAATLER)):
        arg = (sn["yukumlu"], sn["kosu"], sn["surum"], sn["bildirilen"])
        ek = ["uevcb"] if sn["yukumlu"] else []
        saklanan = jsonable_encoder(ds.kgup_durumu(*arg, _pencere(_an(a)), eksik=list(ek)))
        once = copy.deepcopy(saklanan)
        taze = ds.kgup_pencere_tazele(saklanan, _pencere(_an(b)))
        assert taze == jsonable_encoder(ds.kgup_durumu(*arg, _pencere(_an(b)), eksik=list(ek))), (sn, a, b)
        assert saklanan == once, "girdi değişmez (önbellekteki ortak nesne)"
        assert taze is not saklanan and taze["pencere"] is not saklanan["pencere"]
    # Genel bakışın yeniden adlandırdığı beyan etiketi («Müşteri beyanı var») girdide olsa da hüküm aynı kurulur
    kg, _ = gb.program_zinciri({"boyutlar": {"kgup": ds.kgup_durumu(True, KOSU, 2, BEYAN, _pencere(_an("14:56")), eksik=["uevcb"])}})
    assert kg["adimlar"]["bildirim"]["etiket"] == gb.BEYAN_ETIKET
    assert ds.kgup_pencere_tazele(kg, _pencere(_an("15:31"))) == ds.kgup_durumu(True, KOSU, 2, BEYAN, _pencere(_an("15:31")), eksik=["uevcb"])
    # kural tek yerde: tazeleme `kgup_durumu`nu çağırır, adım durumlarını kendisi yazmaz
    kaynak = inspect.getsource(ds.kgup_pencere_tazele)
    assert "kgup_durumu(" in kaynak and "Durum.KRITIK" not in kaynak and "teslim saati geçti" not in kaynak


# ---------------------------------------------------------------- gövde: tazelenen kopya = aynı anda sıfırdan üretilen gövde
def test_tazelenen_govde_ayni_anda_uretilenle_birebir_ayni_ve_girdi_degismez():
    for sn, (a, b) in itertools.product(SENARYOLAR, itertools.product(SAATLER, SAATLER)):
        saklanan = _govde(_an(a), **sn)
        once = copy.deepcopy(saklanan)
        taze = gb.pencere_tazele(saklanan, simdi=_an(b))
        assert taze == _govde(_an(b), **sn), (sn, a, b)
        assert saklanan == once, ("önbellekteki ortak gövde değişmez", sn, a, b)
        if _pencere(_an(a)) != _pencere(_an(b)):
            assert taze is not saklanan and taze["yarin"] is not saklanan["yarin"] and taze["yarin"]["program"] is not saklanan["yarin"]["program"]
            assert taze["finans"] is saklanan["finans"] and taze["riskler"] is saklanan["riskler"]      # pencereye bağlı olmayan kartlara dokunulmaz


def test_canli_bulgu_sayac_ilerler_ve_1530_gecince_durum_ve_eylem_degisir():
    saklanan = _govde(_an("14:56"))                                      # canlıda görülen gövde: «34 dk kaldı»
    y = saklanan["yarin"]
    assert y["program"]["pencere"] == {"hedef_gun": "2026-12-30", "durum": "pencere_acik", "dakika_kaldi": 34, "teyit_saati": "17:00:00"}
    assert (y["durum"], y["eylem"]) == ("veri_bekleniyor", gb.EYLEM_INDIR) and "yarin" not in saklanan["genel"]["eylem_gereken"]

    y = gb.pencere_tazele(saklanan, simdi=_an("15:09"))["yarin"]         # ekran kontrolünün yapıldığı an: 34 değil 21
    assert y["program"]["pencere"]["dakika_kaldi"] == 21 and y["program"]["pencere"]["durum"] == "pencere_acik"
    assert (y["durum"], y["neden"], y["eylem"]) == ("veri_bekleniyor", "bildirim beyanı yok", gb.EYLEM_INDIR)        # saat geçmedi: hüküm aynı

    g = gb.pencere_tazele(saklanan, simdi=_an("15:31"))                  # 15:30 geçti: «açık, N dk kaldı» KALMAZ
    y = g["yarin"]
    assert y["program"]["pencere"]["durum"] == "gecikti" and y["program"]["pencere"]["dakika_kaldi"] == 0
    a = y["program"]["adimlar"]
    assert (a["bildirim"]["durum"], a["bildirim"]["neden"]) == ("kritik", "bildirim beyanı yok ve teslim saati geçti")
    assert (a["hazirlik"]["durum"], a["tahmin"]["durum"], a["kabul"]["durum"]) == ("dikkat", "saglikli", "dogrulanamadi")
    assert (y["durum"], y["etiket"], y["neden"]) == ("kritik", ds.etiket(ds.Durum.KRITIK), "bildirim beyanı yok ve teslim saati geçti")
    assert y["eylem"] == gb.EYLEM_SAAT_GECTI and y["eylem"].startswith("bildirim saati geçti")
    assert g["genel"]["durum"] == "kritik" and g["genel"]["eylem_gereken"] == ["yarin", "riskler", "finans"]
    assert (y["program_mwh"], y["donem"], y["program"]["eksik"]) == (544.384, "2026-12-30", ["uevcb", "bildirim_beyani"])   # sayı ve eksikler aynen

    # beyan yüklüyse 15:30 sonrası etiket «Müşteri beyanı var» kalır; eylem kıyas için indirmeye döner
    y = gb.pencere_tazele(_govde(_an("14:56"), bildirilen=BEYAN), simdi=_an("15:31"))["yarin"]
    assert y["program"]["adimlar"]["bildirim"]["etiket"] == gb.BEYAN_ETIKET and y["eylem"] == gb.EYLEM_KIYAS_ICIN_INDIR
    # 14:00'te pencere açılınca «henüz açılmadı» da kalmaz; dosya indirilmişse beyan istenmeye başlar
    erken = _govde(_an("13:30"), surum=2)
    assert erken["yarin"]["eylem"] is None and erken["yarin"]["program"]["pencere"]["durum"] == "erken"
    assert gb.pencere_tazele(erken, simdi=_an("14:00"))["yarin"]["eylem"] == gb.EYLEM_BEYAN


def test_tazeleme_gerekmiyorsa_ya_da_gun_donduyse_govde_aynen_doner():
    saklanan = _govde(_an("14:56"))
    assert gb.pencere_tazele(saklanan, simdi=_an("14:56")) is saklanan                     # aynı dakika: kopya bile çıkmaz
    # teslim günü değiştiyse (gece yarısı) gövdenin TAMAMI eskidir; pencere tek başına yeni güne taşınmaz (kart eski günü anlatır)
    assert _pencere(_an("00:10", gun=30))["hedef_gun"] == "2026-12-31"
    assert gb.pencere_tazele(saklanan, simdi=_an("00:10", gun=30)) is saklanan
    # program taşımayan / pencere taşımayan / beklenmeyen gövde aynen
    for g in ({"yarin": {"program_mwh": 2.0}}, {"yarin": {"program": {"durum": "dikkat", "pencere": {}}}}, {"finans": {}}, {}, None, []):
        assert gb.pencere_tazele(g, simdi=_an("15:31")) is g
    # saat verilmezse şimdiki zaman: çağrı düşmez, biçim aynı
    simdi = gb.pencere_tazele(saklanan)
    assert set(simdi["yarin"]["program"]["pencere"]) == {"hedef_gun", "durum", "dakika_kaldi", "teyit_saati"}


def test_izleyici_tutar_dusumu_ile_birlikte():
    saklanan = _govde(_an("14:56"))
    once = copy.deepcopy(saklanan)
    v = gb.tl_gizle(gb.pencere_tazele(saklanan, simdi=_an("15:31")))
    assert v["yarin"]["program"]["pencere"]["durum"] == "gecikti" and v["yarin"]["eylem"] == gb.EYLEM_SAAT_GECTI
    assert v["finans"]["tl_gizli"] is True and v["finans"]["son_sonuc"]["tutar_tl"] is None and v["finans"]["not_"] == gb.TL_GIZLI_NOTU
    assert saklanan == once and saklanan["finans"]["son_sonuc"]["tutar_tl"] == 28540019.0


# ---------------------------------------------------------------- uç: önbellek AÇIKKEN zaman ilerler, üretim bir kez
@pytest.fixture()
def onbellekli(monkeypatch, tmp_path):
    """Yanıt önbelleği AÇIK (bellek + dosya katmanı), damga sabit. Gövde 14:56'da BİR kez üretilir; uç «şimdi»yi `saat`ten okur."""
    from pvquant.services import damga_service, plant_service, yanit_isitici, yanit_onbellegi
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK", "1")
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path))
    yanit_onbellegi.temizle(); yanit_isitici._SON_ETAG.clear()
    monkeypatch.setattr(damga_service, "hesapla", lambda t, p: {"son_kosu": "2026-12-29T12:52:00"})
    monkeypatch.setattr(plant_service, "getir", lambda t, p: {"id": p, "name": "GES", "capacity_kwp": 1000.0, "ac_limit_kw": None, "params_json": {}})
    monkeypatch.setattr(yanit_isitici, "gunler", lambda: {"bugun": "2026-12-29", "yarin": "2026-12-30"})
    monkeypatch.setattr(api_main, "_kgup_dosyasi_uret", lambda plant_id, gun, kantil, fmt, claims: {"gun": gun, "kantil": kantil, "toplam_mwh": 544.384, "kosu": {"run_at": KOSU}, "satirlar": [], "eak": None})
    durum = {"saat": _an("14:56"), "uretim": 0, "rol": "editor"}

    def _ozet(t, plant, simdi=None, program_onizleme=None):
        durum["uretim"] += 1
        return _govde(durum["saat"])
    monkeypatch.setattr(gb, "ozet", _ozet)
    asil = gb.pencere_tazele
    monkeypatch.setattr(gb, "pencere_tazele", lambda govde, simdi=None: asil(govde, simdi=durum["saat"]))      # ucun «şimdi»si
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u1", "tenant_id": "t", "role": durum["rol"], "exp": 0}
    yield TestClient(api_main.app), durum
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
    yanit_onbellegi.ucustakileri_bekle(); yanit_onbellegi.temizle(); yanit_isitici._SON_ETAG.clear()


def test_uc_onbellek_acikken_sayac_ilerler_1530_gecisi_gorulur_uretim_tek(onbellekli):
    c, durum = onbellekli
    al = lambda: c.get("/v1/plants/p1/genel-bakis").json()   # noqa: E731

    g = al()
    assert g["yarin"]["program"]["pencere"]["dakika_kaldi"] == 34 and durum["uretim"] == 1
    durum["saat"] = _an("15:09")
    g = al()
    assert g["yarin"]["program"]["pencere"] == {"hedef_gun": "2026-12-30", "durum": "pencere_acik", "dakika_kaldi": 21, "teyit_saati": "17:00:00"}
    assert g["yarin"]["eylem"] == gb.EYLEM_INDIR and g["yarin"]["program_mwh"] == 544.384
    durum["saat"] = _an("15:31")
    g = al()
    assert g["yarin"]["program"]["pencere"]["durum"] == "gecikti" and g["yarin"]["durum"] == "kritik" and g["yarin"]["eylem"] == gb.EYLEM_SAAT_GECTI
    assert g["yarin"]["program"]["adimlar"]["bildirim"]["neden"] == "bildirim beyanı yok ve teslim saati geçti" and g["genel"]["durum"] == "kritik"
    assert g["finans"]["son_sonuc"]["tutar_tl"] == 28540019.0
    assert durum["uretim"] == 1, "gövde yeniden ÜRETİLMEDİ: üç yanıt da aynı önbellek kaydından (15 dk TTL içinde)"

    # izleyici aynı kaydı okur: taze pencere + tutarsız kopya; sonra Editör yine tutarı görür (ortak kayıt bozulmadı)
    durum["rol"] = "viewer"
    v = al()
    assert v["yarin"]["program"]["pencere"]["durum"] == "gecikti" and v["finans"]["tl_gizli"] is True and v["finans"]["son_sonuc"]["tutar_tl"] is None
    durum["rol"] = "editor"
    assert al()["finans"]["son_sonuc"]["tutar_tl"] == 28540019.0
    # saklanan kayıt 14:56'daki hâliyle duruyor: saat geri alınınca aynı kayıttan yine «34 dk»
    durum["saat"] = _an("14:56")
    g = al()
    assert g["yarin"]["program"]["pencere"]["dakika_kaldi"] == 34 and g["yarin"]["durum"] == "veri_bekleniyor" and g == _govde(_an("14:56"))
    assert durum["uretim"] == 1


def test_uc_tazelemeyi_onbellekten_sonra_ve_tutar_dusumunden_once_yapar():
    kaynak = inspect.getsource(api_main.genel_bakis)
    assert kaynak.count("pencere_tazele(") == 1 and kaynak.count("yanit_onbellegi.getir(") == 1
    assert kaynak.index("yanit_onbellegi.getir(") < kaynak.index("tl_gizle(") and kaynak.index("pencere_tazele(") < kaynak.index("tl_gizle(")
    # üretici (ısıtıcının da çağırdığı) tazeleme yapmaz: saklanan gövde üretildiği andaki pencereyi taşır, her okuma kendi anını yazar
    assert "pencere_tazele" not in inspect.getsource(api_main._genel_bakis_uret)
