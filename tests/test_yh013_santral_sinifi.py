"""YH-013 (27.12.2026; kapsamlı ürün denetimi G1-B18, karar K5) — santral sınıfı işareti: tek sözlük, her yüzey aynı kaynaktan. SAF.

Sorun: ekrandaki bütün veriler deneme ya da kamu referans verisiyken «Kritik», «alacak / borç», «Uzlaştırma belgesi eksik» gerçek yükümlülük gibi
okunuyordu; sınıfı beyan edilmemiş santral hiçbir işaret taşımadan «operasyonel» sayılıyordu (canlıda beş santralin üçü beyansız).

Kural (sahip seçimleri 27.12.2026): sınıf ve işaret cümlesi yalnız `durum_sozlugu.santral_sinifi`'nden. Beyansız santral «SINIF GİRİLMEDİ» rozeti
taşır; alarm ve tazelik davranışı bugünkü gibi kalır (varsayılan operasyonel). Kamu referans ve sanal testte tek işaret cümlesi; «borç / Kritik»
sözcükleri değişmez. Hesap, toplam ve filtreler değişmez. Göç yok: `plants.params_json.santral_turu / veri_turu`."""
from __future__ import annotations

import inspect

from pvquant.services import durum_sozlugu as ds
from pvquant.services import plant_service, portfoy_service


def test_beyansiz_santral_rozet_tasir_davranis_ayni():
    for pj in (None, {}, {"segment": "lisansli"}, {"santral_turu": "bilinmeyen"}, "{}"):
        s = ds.santral_sinifi(pj)
        assert s["beyan_edildi"] is False and s["rozet"] == "SINIF GİRİLMEDİ" == ds.ROZET_BEYANSIZ
        assert s["isaret"] == ds.ISARET_BEYANSIZ and "Santralim" in s["isaret"] and "girilmedi" in s["isaret"]
        # davranış bugünkü gibi: varsayılan operasyonel / canlı, tazelik izlenir (alarm kuralı bunu okur)
        assert (s["santral_turu"], s["veri_turu"], s["tazelik_izlenir"]) == ("operasyonel", "canli", True)
        assert s["santral_turu_etiketi"].endswith("(tür beyan edilmedi — varsayılan)")


def test_beyanli_siniflar_rozet_ve_tek_isaret_cumlesi():
    op = ds.santral_sinifi({"santral_turu": "operasyonel", "veri_turu": "canli"})
    assert op["beyan_edildi"] is True and op["rozet"] is None and op["isaret"] is None, "beyanlı operasyonel santral işaret taşımaz"
    kr = ds.santral_sinifi({"santral_turu": "kamu_referans", "veri_turu": "tarihsel_arsiv"})
    assert kr["rozet"] == "KAMU REFERANS" and kr["isaret"] == "Kamu referans verisi: tutarlar ve uyarılar gerçek yükümlülük değildir" and kr["tazelik_izlenir"] is True
    st = ds.santral_sinifi({"santral_turu": "sanal_test", "veri_turu": "sentetik"})
    assert st["rozet"] == "SANAL TEST" and st["isaret"] == "Sanal test santralı: tutarlar ve uyarılar gerçek yükümlülük değildir" and st["tazelik_izlenir"] is False
    # eski tek alanlı beyan da beyandır
    eski = ds.santral_sinifi({"veri_sinifi": "demo"})
    assert eski["beyan_edildi"] is True and eski["rozet"] == "SANAL TEST" and eski["isaret"] == ds.ISARET["sanal_test"]
    assert ds.santral_sinifi({"veri_sinifi": "operasyonel"})["rozet"] is None
    # sözlük: her işaret cümlesi bir sınıfa bağlı; operasyonelin cümlesi yok
    assert set(ds.ISARET) == {"sanal_test", "kamu_referans"} and set(ds.ROZET) == set(ds.SANTRAL_TURLERI)


def test_sinif_ozeti_liste_ve_portfoy_icin_ayni_sozlukten():
    oz = ds.sinif_ozeti({"santral_turu": "kamu_referans"})
    assert oz == {"santral_turu": "kamu_referans", "santral_turu_etiketi": ds.SANTRAL_TURLERI["kamu_referans"], "rozet": "KAMU REFERANS",
                  "isaret": ds.ISARET["kamu_referans"], "beyan_edildi": True}
    assert ds.sinif_ozeti(None)["rozet"] == "SINIF GİRİLMEDİ" and ds.sinif_ozeti({"santral_turu": "operasyonel"})["rozet"] is None
    assert set(ds.sinif_ozeti({})) == {"santral_turu", "santral_turu_etiketi", "rozet", "isaret", "beyan_edildi"}, "özet params_json'un başka alanını taşımaz"


def test_santral_listesi_sinif_tasir_params_json_sizmaz(monkeypatch):
    class _S:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql):
            assert "params_json" in str(sql)
            class _R:
                def __init__(self, m): self._mapping = m
            return [_R({"id": "p1", "name": "A", "capacity_kwp": 1.0, "lat": 1, "lon": 1, "tz": "Europe/Istanbul", "tilt": None, "azimuth": None, "panel_tech": "monofacial",
                        "params_json": {"santral_turu": "kamu_referans", "bulut_kimlik": {"gizli": "x"}}}),
                    _R({"id": "p2", "name": "B", "capacity_kwp": 2.0, "lat": 1, "lon": 1, "tz": "Europe/Istanbul", "tilt": None, "azimuth": None, "panel_tech": "monofacial", "params_json": None})]
    monkeypatch.setattr(plant_service, "tenant_baglami", lambda t: _S())
    rows = plant_service.listele_sinifli("t")
    assert [r["sinif"]["rozet"] for r in rows] == ["KAMU REFERANS", "SINIF GİRİLMEDİ"]
    assert all("params_json" not in r for r in rows) and "gizli" not in repr(rows), "params_json istemciye sızmaz"
    assert set(rows[0]) == {"id", "name", "capacity_kwp", "lat", "lon", "tz", "tilt", "azimuth", "panel_tech", "sinif"}


def test_baglantilar_panel_listesi_ve_portfoy_satiri_dis_api_degismez():
    import apps.api.main as api_main
    assert "plant_service.listele_sinifli(" in inspect.getsource(api_main.plants), "panel santral listesi sınıf taşır"
    assert "listele_sinifli" not in inspect.getsource(plant_service.listele), "eski liste işlevi aynı (dış API ve işler bunu kullanır)"
    dis = inspect.getsource(api_main)
    assert dis.count("plant_service.listele_sinifli(") == 1, "sınıflı liste yalnız panel ucunda; dış API yanıtı değişmez"
    assert '"sinif": _ds.sinif_ozeti(' in inspect.getsource(portfoy_service.ozet)
    # alarm kuralı ve hizmet sağlığı aynı alanı okur: beyansız santral izlenmeye devam eder
    from pvquant.services import alarm_service
    assert '["tazelik_izlenir"]' in inspect.getsource(alarm_service)
