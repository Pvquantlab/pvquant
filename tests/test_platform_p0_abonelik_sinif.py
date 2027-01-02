"""P0 (26.12.2026, Platform Yönetim denetimi 49 B1–B3) — DB'siz saf kurallar:
Müşteriler listesinde ABONELİK durumu (`_abonelik_ozeti`: kiraci_abonelik satırı → durum_turet; satır yoksa tenants'tan sanal kayıt),
kiracı detayı santral satırında santral/veri türü (`_sinif`: beyan yoksa varsayılan + beyan_edildi=False) ve künye özeti (`_kunye`)."""
import datetime as dt
from decimal import Decimal

from pvquant.services import platform_service as ps
from pvquant.services import yetki_service as ys


def _satir(**k):
    taban = {"plan": "pilot", "status": "active", "created_at": dt.datetime(2026, 9, 22, tzinfo=dt.timezone.utc),
             "abonelik_plan": None, "abonelik_kayit": None, "abonelik_bitis": None, "abonelik_pilot_bitis": None}
    taban.update(k)
    return taban


def test_abonelik_ozeti_pilot_suresi_gecmis_sona_erdi():
    # canlı durum 26.12.2026: pilot_bitis 21.11.2026, tenants.status=active → liste «etkin» derken abonelik «Sona erdi»
    r = _satir(abonelik_plan="pilot", abonelik_kayit="pilot", abonelik_pilot_bitis=dt.date(2026, 11, 21))
    o = ps._abonelik_ozeti(r, dt.date(2026, 12, 26))
    assert o == {"abonelik_durum": "sona_erdi", "abonelik_etiketi": ys.DURUM_ETIKET["sona_erdi"], "abonelik_bitis": "2026-11-21"}


def test_abonelik_ozeti_pilot_sure_icinde():
    r = _satir(abonelik_plan="pilot", abonelik_kayit="pilot", abonelik_pilot_bitis=dt.date(2027, 2, 1))
    o = ps._abonelik_ozeti(r, dt.date(2026, 12, 26))
    assert o["abonelik_durum"] == "pilot" and o["abonelik_etiketi"] == "Pilot" and o["abonelik_bitis"] == "2027-02-01"


def test_abonelik_ozeti_satir_yok_tenants_tan_turetilir():
    # kiraci_abonelik satırı yok: varsayılan kayıt = oluşturma + PILOT_GUN; yetki_service ile aynı kural
    r = _satir(created_at=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
    o = ps._abonelik_ozeti(r, dt.date(2026, 12, 26))
    assert o["abonelik_durum"] == "pilot" and o["abonelik_bitis"] == (dt.date(2026, 12, 1) + dt.timedelta(days=ys.PILOT_GUN)).isoformat()
    r2 = _satir(created_at=dt.datetime(2026, 9, 1, tzinfo=dt.timezone.utc))
    assert ps._abonelik_ozeti(r2, dt.date(2026, 12, 26))["abonelik_durum"] == "sona_erdi"


def test_abonelik_ozeti_askida_ve_standart_bitis():
    r = _satir(status="suspended", abonelik_plan="standart", abonelik_kayit="aktif", abonelik_bitis=dt.date(2027, 6, 30))
    assert ps._abonelik_ozeti(r, dt.date(2026, 12, 26))["abonelik_durum"] == "askida"
    r = _satir(abonelik_plan="standart", abonelik_kayit="aktif", abonelik_bitis=dt.date(2027, 1, 10))
    o = ps._abonelik_ozeti(r, dt.date(2026, 12, 26))
    assert o["abonelik_durum"] == "sona_eriyor" and o["abonelik_bitis"] == "2027-01-10"
    r = _satir(abonelik_plan="standart", abonelik_kayit="aktif", abonelik_bitis=None)
    o = ps._abonelik_ozeti(r, dt.date(2026, 12, 26))
    assert o["abonelik_durum"] == "aktif" and o["abonelik_bitis"] is None


def test_sinif_beyansiz_varsayilan_ve_beyanli():
    # Format Lab / PVDAQ Golden 33 canlı hâli: params_json'da tür yok → varsayılan operasyonel/canlı, beyan_edildi False, tazelik izlenir
    c = ps._sinif({"bankable": {}})
    assert c["santral_turu"] == "operasyonel" and c["veri_turu"] == "canli" and c["beyan_edildi"] is False and c["tazelik_izlenir"] is True
    assert "beyan edilmedi" in c["santral_turu_etiketi"]
    c = ps._sinif({"santral_turu": "sanal_test", "veri_turu": "tarihsel_arsiv"})
    assert c["santral_turu"] == "sanal_test" and c["veri_turu"] == "tarihsel_arsiv" and c["beyan_edildi"] is True and c["tazelik_izlenir"] is False
    c = ps._sinif({"santral_turu": "kamu_referans", "veri_turu": "canli"})
    assert c["tazelik_izlenir"] is True and c["beyan_edildi"] is True
    assert set(c) == {"santral_turu", "veri_turu", "santral_turu_etiketi", "veri_turu_etiketi", "tazelik_izlenir", "beyan_edildi"}
    assert ps._sinif(None)["beyan_edildi"] is False and ps._sinif("{}")["santral_turu"] == "operasyonel"


def test_kunye_ozeti_yok_ve_var():
    yok = {"kunye_gecerli_bas": None, "kunye_ac_kw": None, "kunye_dc_kwp": None, "kunye_lisans": None, "kunye_devreye_alma": None,
           "kunye_dogrulama": None, "kunye_kaynak": None}
    assert ps._kunye(yok) is None
    var = {"kunye_gecerli_bas": dt.date(2026, 11, 20), "kunye_ac_kw": Decimal("200000"), "kunye_dc_kwp": Decimal("260000"), "kunye_lisans": "lisansli",
           "kunye_devreye_alma": dt.date(2021, 6, 1), "kunye_dogrulama": "beyan", "kunye_kaynak": "beyan"}
    k = ps._kunye(var)
    assert k == {"ac_kw": 200000.0, "dc_kwp": 260000.0, "lisans_durumu": "lisansli", "devreye_alma_tarihi": "2021-06-01", "dogrulama": "beyan",
                 "kaynak": "beyan", "gecerli_bas": "2026-11-20"}
