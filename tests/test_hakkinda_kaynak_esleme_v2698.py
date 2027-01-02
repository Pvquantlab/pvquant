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
    yil_once = dt.date.today().year   # üretim: atif.bildirimler(tarih=None) → date.today() (sürecin yerel saati); aynı saatten okunur, yıl sabitlenmez
    h = ks.hakkinda()
    yillar = {yil_once, dt.date.today().year}   # çağrı yılbaşı gece yarısına denk gelirse iki yıl da geçerli
    kimlikler = [r["kimlik"] for r in h["kaynaklar"]]
    assert "era5" in kimlikler and "nasa_power" in kimlikler and "era5_land" not in kimlikler and "epias" in kimlikler
    assert any(f"Climate Change Service information {y}" in x for y in yillar for x in h["bildirimler"]) and any(x.startswith("NASA POWER Project") for x in h["bildirimler"])
    assert any("atıf listesine eşlenemedi" in u for u in h["uyarilar"]) and not any("bilinmeyen-kod" in u for u in h["uyarilar"])   # ham kod müşteriye yok
    assert ks.kaynak_kullanimi()["eslenmemis"] == ["bilinmeyen-kod"] and ks.kaynak_kullanimi()["db_hatasi"] is False
    assert "ERA5" in ks.rapor_kunye_satiri() and "Climate Change" in ks.rapor_kunye_satiri()


def test_format_lab_senaryosu_copernicus_yok(monkeypatch):
    """§62: kalibrasyon yok, arşiv yalnız açık NWP → Copernicus cümlesi ve CAMS/ERA5 satırı yok (tasarım gereği)."""
    _db(monkeypatch, arsiv=["acik-nwp"], meteo_kaynak=[], bilesenler=[])
    monkeypatch.setattr(__import__("pvquant.io.acik_nwp", fromlist=["x"]), "arsiv_durumu", lambda: {})
    h = ks.hakkinda()
    assert not any("Copernicus" in x for x in h["bildirimler"]) and not any(r["kimlik"] in ("cams", "era5", "era5_land") for r in h["kaynaklar"])
    assert not any("eşlenemedi" in u or "okunamadı" in u for u in h["uyarilar"])


def test_db_hatasi_sessiz_degil_ve_teknik_detay_sizmaz(monkeypatch):
    """§65: DB okunamazsa liste yapılandırılmış kaynaklara düşer (test/örnek kip), Hakkında bunu müşteri diliyle söyler; hata sınıfı/DSN yok."""
    import pvquant.db as db
    class Patlak:
        def __enter__(self): raise RuntimeError("postgresql://gizli:parola@10.0.0.1/db baglanti hatasi")
        def __exit__(self, *a): return False
    monkeypatch.setattr(db, "sistem_baglami", lambda: Patlak())
    monkeypatch.setattr(__import__("pvquant.io.acik_nwp", fromlist=["x"]), "arsiv_durumu", lambda: {})
    k = ks.kaynak_kullanimi()
    assert k["db_hatasi"] is True and k["kaynaklar"] == ["ecmwf", "icon", "gfs", "pvgis"] and k["eslenmemis"] == []
    h = ks.hakkinda()
    assert any("Kaynak kullanım kayıtları şu anda okunamadı" in u for u in h["uyarilar"])
    assert not any("gizli" in u or "parola" in u or "RuntimeError" in u or "10.0.0.1" in u for u in h["uyarilar"])
    assert [r["kimlik"] for r in h["kaynaklar"]] == ["ecmwf", "icon", "gfs", "pvgis"]


def test_cagri_bazli_sonuc_paylasilan_durum_yok(monkeypatch):
    """§65: iki ardışık çağrı (eşlenmemiş kodlu → temiz) birbirini etkilemez; modül düzeyi durum yok."""
    import pvquant.db as db
    assert not hasattr(ks, "_ESLENMEMIS_KODLAR")
    monkeypatch.setattr(db, "sistem_baglami", lambda: _Oturum(arsiv=["acik-nwp", "x-kod"], meteo_kaynak=[], bilesenler=[]))
    assert ks.kaynak_kullanimi()["eslenmemis"] == ["x-kod"]
    monkeypatch.setattr(db, "sistem_baglami", lambda: _Oturum(arsiv=["acik-nwp"], meteo_kaynak=[], bilesenler=[]))
    assert ks.kaynak_kullanimi()["eslenmemis"] == []


# ───────────────────────────────────────────── gerçek DB (CI) ─────────────────────────────────────────────
def test_db_bilesen_kaynak_sorgusu_jsonb_varyantlari():
    """§65: `_db_kaynak_kodlari` gerçek PostgreSQL'de — quality_json'da meteo yok / meteo NULL / bilesenler nesne değil (dize, dizi) /
    geçerli (ghi cams, temp+wind era5) / geçerli (era5_land) kayıtları: yalnız nesne bilesenler okunur; ERA5 ve ERA5-Land gerçek kullanımı
    atıf listesine ve C3S bildirimine düşer. Test kiracısı/santrali yaratılır ve silinir; üretim erişimi yok."""
    import json as _json
    import uuid
    from sqlalchemy import text
    from pvquant.db import bakim_baglami, sistem_baglami
    tid, pid = str(uuid.uuid4()), str(uuid.uuid4())
    kayitlar = [
        {"mape_pct": 1.0},                                                                   # meteo yok
        {"meteo": None, "meteo_kaynak": "cams"},                                             # meteo NULL
        {"meteo": {"kunye": {"bilesenler": "era5"}}},                                        # nesne değil (dize) → okunmaz
        {"meteo": {"kunye": {"bilesenler": ["era5"]}}},                                      # nesne değil (dizi) → okunmaz
        {"meteo": {"kunye": {"bilesenler": {"ghi": {"kaynak": "cams"}, "temp": {"kaynak": "era5"}, "wind": {"kaynak": "era5"}}}}, "meteo_kaynak": "cams"},
        {"meteo": {"kunye": {"bilesenler": {"ghi": {"kaynak": "pvgis"}, "temp": {"kaynak": "era5_land"}, "wind": {"kaynak": None}}}}},
    ]
    try:
        with sistem_baglami() as s:
            s.execute(text("INSERT INTO tenants(id, name, status) VALUES(:t, 'kaynak-esleme-test', 'active')"), {"t": tid})
            s.execute(text("INSERT INTO plants(id, tenant_id, name, capacity_kwp, lat, lon, tz, params_json) VALUES(:p, :t, 'Eşleme GES', 100, 37.0, 32.0, 'Europe/Istanbul', '{}')"), {"p": pid, "t": tid})
            for q in kayitlar:
                s.execute(text("INSERT INTO calibrations(tenant_id, plant_id, mode, params_json, quality_json, active, created_at) VALUES(:t, :p, 'B', '{}', CAST(:q AS jsonb), false, now())"),
                          {"t": tid, "p": pid, "q": _json.dumps(q)})
        kodlar, _ = ks._db_kaynak_kodlari()
        assert {"cams", "era5", "era5_land", "pvgis"} <= set(kodlar)
        assert "['era5']" not in kodlar and '"era5"' not in kodlar   # dize/dizi bilesenler okunmadı
        k = ks.kaynak_kullanimi()
        assert k["db_hatasi"] is False and "era5" in k["kaynaklar"] and "era5_land" in k["kaynaklar"] and "cams" in k["kaynaklar"] and "pvgis" in k["kaynaklar"]
        b = atif.bildirimler(k["kaynaklar"], tarih=dt.date(2026, 12, 18))
        assert any("Climate Change Service" in x for x in b) and any("Atmosphere Monitoring" in x for x in b) and atif.COPERNICUS_REDDI in b
        h = ks.hakkinda()
        assert {"era5", "era5_land"} <= {r["kimlik"] for r in h["kaynaklar"]} and not any("okunamadı" in u for u in h["uyarilar"])
    finally:
        with bakim_baglami() as s:
            s.execute(text("DELETE FROM calibrations WHERE tenant_id=:t"), {"t": tid})
            s.execute(text("DELETE FROM plants WHERE id=:p"), {"p": pid}); s.execute(text("DELETE FROM tenants WHERE id=:t"), {"t": tid})
