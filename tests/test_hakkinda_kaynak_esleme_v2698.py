"""§64 (18.12.2026) — Hakkında kaynak eşlemesi: ERA5/ERA5-Land (sıcaklık-rüzgar bileşeni) gerçekten kullanılınca atıf listesine ve
Copernicus C3S bildirimine düşer; kullanılmayınca düşmez. CAMS/NASA/mevcut kaynaklar korunur; eşlenmemiş kod uyarıya düşer."""
from __future__ import annotations

import datetime as dt

import pytest

from pvquant.ext.kaynak import atif
from pvquant.services import kaynak_service as ks


def test_kodlardan_kaynaklar_era5_varyantlari_ve_birlesik_kod():
    k, e = ks.kodlardan_kaynaklar(["acik-nwp", "cams", "era5", "era5-cds", "era5_land", "era5-land", "nasa_power", "nasa-power", "pvgis", "nwp_arsiv", "yok", None, ""])
    assert set(k) == {"ecmwf", "icon", "cams", "era5", "era5_land", "nasa_power", "pvgis"} and e == []
    k2, e2 = ks.kodlardan_kaynaklar(["era5+nasa_power", "bilinmeyen-kaynak"])
    assert set(k2) == {"era5", "nasa_power"} and e2 == ["bilinmeyen-kaynak"]
    for kod in ks.ESLEME.values():
        assert all(x in atif.KAYNAKLAR for x in kod)   # her eşleme gerçek atıf anahtarına çözülür


class _Oturum:
    def __init__(self, arsiv, meteo_kaynak, bilesenler, epias=False):
        self.arsiv, self.meteo_kaynak, self.bilesenler, self.epias = arsiv, meteo_kaynak, bilesenler, epias
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def execute(self, q, *a, **k):
        s = str(q)
        class R(list):
            def first(self_inner): return self_inner[0] if self_inner else None
        if "FROM meteo_arsiv" in s: return R([(x,) for x in self.arsiv])
        if "jsonb_each" in s: return R([(x,) for x in self.bilesenler])
        if "meteo_kaynak" in s: return R([(x,) for x in self.meteo_kaynak])
        if "piyasa_fiyat" in s or "ingestion_batches" in s: return R([(1,)] if self.epias else [])
        raise AssertionError(s)


def _db(monkeypatch, **k):
    import pvquant.db as db
    monkeypatch.setattr(db, "sistem_baglami", lambda: _Oturum(**k))


@pytest.mark.parametrize("bilesenler, beklenen_era5, beklenen_land", [
    (["cams", "era5", "era5"], True, False),            # tarihsel kalibrasyon: ışınım CAMS, sıcaklık/rüzgar ERA5
    (["cams", "era5_land", "era5_land"], False, True),  # ERA5-Land ARCO
    (["cams", "nwp_arsiv", "nwp_arsiv"], False, False), # kendi arşivi — Copernicus C3S yok
    ([], False, False),                                 # kalibrasyon yok (Format Lab §62)
])
def test_kullanilan_kaynaklar_era5_yalniz_gercek_kullanimda(monkeypatch, bilesenler, beklenen_era5, beklenen_land):
    _db(monkeypatch, arsiv=["acik-nwp"], meteo_kaynak=["cams"] if bilesenler else [], bilesenler=bilesenler)
    k = ks.kullanilan_kaynaklar()
    assert ("era5" in k) is beklenen_era5 and ("era5_land" in k) is beklenen_land
    assert {"ecmwf", "icon", "gfs", "pvgis"} <= set(k) and ("cams" in k) is bool(bilesenler)   # mevcut kaynaklar korunur
    b = atif.bildirimler(k, tarih=dt.date(2026, 12, 18))
    assert any("Climate Change Service" in x for x in b) is (beklenen_era5 or beklenen_land)
    assert any("Atmosphere Monitoring" in x for x in b) is bool(bilesenler)
    assert (atif.COPERNICUS_REDDI in b) is bool(bilesenler)
    assert k == sorted(set(k), key=list(atif.KAYNAKLAR).index)


def test_hakkinda_satirlari_ve_bildirimler_yalniz_kullanilan(monkeypatch):
    _db(monkeypatch, arsiv=["acik-nwp", "bilinmeyen-kod"], meteo_kaynak=["cams"], bilesenler=["cams", "era5+nasa_power", "era5"], epias=True)
    monkeypatch.setattr(ks.acik_nwp if hasattr(ks, "acik_nwp") else __import__("pvquant.io.acik_nwp", fromlist=["x"]), "arsiv_durumu", lambda: {})
    h = ks.hakkinda()
    kimlikler = [r["kimlik"] for r in h["kaynaklar"]]
    assert "era5" in kimlikler and "nasa_power" in kimlikler and "era5_land" not in kimlikler and "epias" in kimlikler
    assert any("Climate Change Service information 2026" in x for x in h["bildirimler"]) and any(x.startswith("NASA POWER Project") for x in h["bildirimler"])
    assert any("Eşlenmemiş kaynak kodu" in u and "bilinmeyen-kod" in u for u in h["uyarilar"])
    assert "ERA5" in ks.rapor_kunye_satiri() and "Climate Change" in ks.rapor_kunye_satiri()


def test_format_lab_senaryosu_copernicus_yok(monkeypatch):
    """§62: kalibrasyon yok, arşiv yalnız açık NWP → Copernicus cümlesi ve CAMS/ERA5 satırı yok (tasarım gereği)."""
    _db(monkeypatch, arsiv=["acik-nwp"], meteo_kaynak=[], bilesenler=[])
    monkeypatch.setattr(__import__("pvquant.io.acik_nwp", fromlist=["x"]), "arsiv_durumu", lambda: {})
    h = ks.hakkinda()
    assert not any("Copernicus" in x for x in h["bildirimler"]) and not any(r["kimlik"] in ("cams", "era5", "era5_land") for r in h["kaynaklar"])
    assert not any("Eşlenmemiş" in u for u in h["uyarilar"])
