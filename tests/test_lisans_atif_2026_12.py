"""16.12.2026 lisans turu (FABLE_HANDOFF §30): atıf cümleleri, doğrulama kayıtları, SoDa erişim notu ve ham seri kuralı."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from pvquant.ext.kaynak import atif
from pvquant.services import kaynak_service as ks

KOK = Path(__file__).resolve().parents[1]


def test_lisans_dogrulama_dort_kaynak_kayitli():
    for k in ("cams", "pvgis", "era5", "era5_land", "nasa_power"):
        tarih, notu = atif.LISANS_DOGRULAMA[k]
        assert tarih == "2026-12-16" and len(notu) > 40
    assert "SoDa" in atif.LISANS_DOGRULAMA["cams"][1] and "md.2" in atif.LISANS_DOGRULAMA["cams"][1]
    assert "SoDa" in atif.ERISIM["cams"] and "SoDa" in atif.KAYNAKLAR["cams"].not_


def test_bildirimler_yalniz_kullanilan_icin_ve_copernicus_reddi():
    t = dt.date(2026, 12, 16)
    b = atif.bildirimler(["ecmwf", "cams", "nasa_power"], tarih=t)
    assert "Contains modified Copernicus Atmosphere Monitoring Service information 2026" in b
    assert any(x.startswith("NASA POWER Project, Hourly 2.x API; erişim tarihi 2026-12-16") for x in b)
    assert atif.COPERNICUS_REDDI in b and not any("Climate Change" in x for x in b)   # era5 yoksa C3S cümlesi yok
    assert atif.bildirimler(["ecmwf", "icon", "gfs"]) == []                           # Copernicus/NASA yoksa boş
    k = atif.kunye(["cams", "era5"], tarih=t)
    assert "erişim: pvlib.iotools.get_cams → SoDa" in k and "Climate Change Service information 2026" in k and atif.COPERNICUS_REDDI in k


def test_ham_seri_kurali_yalniz_cams_ve_turev_serbest():
    assert atif.disa_aktarim_denetimi(["cams"]) and "SoDa md.2" in atif.disa_aktarim_denetimi(["cams"])[0]
    assert atif.disa_aktarim_denetimi(["pvgis", "era5", "nasa_power", "ecmwf"]) == []
    assert atif.uyumluluk_denetimi(["cams", "pvgis", "era5", "nasa_power"]) == []        # ticari kullanım dört kaynakta açık


def test_musteri_api_ham_uydu_reanaliz_serisi_vermez():
    """Statik sözleşme: API katmanı ham CAMS/uydu/reanaliz serisi üreten modülleri çağırmaz (SoDa md.2)."""
    api = KOK.joinpath("apps/api/main.py").read_text(encoding="utf-8")
    for yasak in ("arsiv_isinim", "uydu_isinim", "get_cams", "mcclear", "ext.kaynak.era5", "nasa_power_saatlik"):
        assert yasak not in api, yasak


def test_rapor_kunye_satiri_bildirim_tasir(monkeypatch):
    monkeypatch.setattr(ks, "kullanilan_kaynaklar", lambda: ["ecmwf", "cams", "epias"])
    s = ks.rapor_kunye_satiri()
    assert "Copernicus Atmosphere Monitoring Service information" in s and atif.COPERNICUS_REDDI in s and "EPİAŞ" not in s
