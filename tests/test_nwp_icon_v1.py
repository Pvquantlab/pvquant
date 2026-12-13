"""10.12.2026 — ICON-EU DWD v1 düzeni + doğal ızgara adaptörü (16_ §12). Çevrimdışı: httpx ve cfgrib taklit; gerçek dosya
doğrulaması 03Z koşusuyla ayrıca yapıldı (Karapınar hücresi 1,4 km). Kapsam: adlandırma, 404 sayımı, ızgara önbelleği, en yakın
hücre + boylam, alan dışı kapısı, ızgara uyumsuzluğu, geçersiz değer, zaman damgası, künye/katkı, boş tazeleme teşhisi, yedek."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.kaynak import nwp_icon as ni
from pvquant.io import acik_nwp

KOSU = pd.Timestamp("2026-12-10 03:00", tz="UTC")
KARAPINAR = (37.769, 33.574)


@pytest.fixture(autouse=True)
def _temiz():
    ni.izgara_unut()
    yield
    ni.izgara_unut()


class _Yanit:
    def __init__(self, code, content=b""):
        self.status_code, self.content = code, content

    def raise_for_status(self):
        if self.status_code >= 400 and self.status_code != 404:
            raise RuntimeError(f"HTTP {self.status_code}")


class _Istemci:
    """URL → durum kodu; istekler sayılır."""
    var: set = set()
    istekler: list = []

    def __init__(self, *a, **k): pass
    def __enter__(self): return self
    def __exit__(self, *a): pass

    def get(self, url):
        _Istemci.istekler.append(url)
        return _Yanit(200, b"GRIB-taklit") if url in _Istemci.var else _Yanit(404)


@pytest.fixture
def istemci(monkeypatch):
    _Istemci.var, _Istemci.istekler = set(), []
    monkeypatch.setattr(ni.httpx, "Client", _Istemci)
    return _Istemci


def test_url_ve_dosya_adi():
    assert ni.dosya_url("ASWDIR_S", KOSU, 3) == "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/ASWDIR_S/r/2026-12-10T03%3A00/s/PT003H00M.grib2"
    assert ni.yerel_ad("CLCT", 81) == "PT081H00M_CLCT.grib2" and ni.ADIMLAR[:3] == [0, 1, 2] and ni.ADIMLAR[-1] == 120 and 79 not in ni.ADIMLAR
    assert ni.son_kosu(pd.Timestamp("2026-12-10 09:30", tz="UTC")) == pd.Timestamp("2026-12-10 03:00", tz="UTC")
    # 12.12.2026 DWD v1 dizin listesi: 00Z/06Z PT000–PT120 saatlik (ADIMLAR alt kümesi mevcut), 21Z PT000–PT051
    assert ni.beklenen_adimlar(pd.Timestamp("2026-12-12 00:00", tz="UTC")) == ni.ADIMLAR and max(ni.ADIMLAR) == 120
    assert ni.beklenen_adimlar(pd.Timestamp("2026-12-11 21:00", tz="UTC")) == list(range(52))
    assert ni.beklenen_adimlar(pd.Timestamp("2026-12-10 03:00", tz="UTC")) == ni.ARA_ADIMLAR


def test_ara_kosu_sahte_eksik_uretmez_ve_tam_bayragi(tmp_path, istemci):
    k21 = pd.Timestamp("2026-12-11 21:00", tz="UTC")
    istemci.var = {ni.dosya_url("CLCT", k21, a) for a in range(52)}
    r = ni.indir(tmp_path, k21, paramlar={"clct": "CLCT"})
    assert r.istek == 52 and r.toplam_eksik == 0 and r.tam and "ICON 2026-12-11T21:00:00+00:00: tam" in r.ozet()   # 52–120 istenmez
    istemci.var.discard(ni.dosya_url("CLCT", k21, 51))
    r2 = ni.indir(tmp_path / "b", k21, paramlar={"clct": "CLCT"})
    assert not r2.tam and r2.eksik == {"CLCT": 1} and ": EKSİK," in r2.ozet()                                         # eksik tam sayılmaz


def test_indir_404_sayilir_sessiz_gecilmez(tmp_path, istemci):
    istemci.var = {ni.dosya_url("ASWDIR_S", KOSU, 0), ni.dosya_url("ASWDIR_S", KOSU, 1), ni.dosya_url("T_2M", KOSU, 0)}
    r = ni.indir(tmp_path, KOSU, adimlar=[0, 1, 2], paramlar={"aswdir_s": "ASWDIR_S", "t_2m": "T_2M"})
    assert r.dizin == tmp_path / "icon_eu_2026121003" and len(r.dosyalar) == 3 and r.istek == 6
    assert r.eksik == {"ASWDIR_S": 1, "T_2M": 2} and r.toplam_eksik == 3 and "eksik ASWDIR_S 1, T_2M 2" in r.ozet()
    r2 = ni.indir(tmp_path, KOSU, adimlar=[0, 1, 2], paramlar={"aswdir_s": "ASWDIR_S", "t_2m": "T_2M"})   # var olan dosya yeniden istenmez
    assert r2.istek == 3 and len(r2.dosyalar) == 3
    istemci.var = set()
    r3 = ni.indir(tmp_path / "bos", KOSU, adimlar=[0], paramlar={"clct": "CLCT"})
    assert r3.dosyalar == [] and r3.toplam_eksik == 1          # hepsi 404 → boş dizin, rapor dolu, istisna yok


def _izgara():
    lat = np.array([37.0, 37.5, 38.0, 37.78, 36.5, 39.0, 70.7]); lon = np.array([33.0, 33.5, 34.0, 33.58, 33.3, 35.0, -25.4])
    return lat, lon


def test_izgara_onbellek_bir_kez_indirir(tmp_path, monkeypatch, istemci):
    lat, lon = _izgara()
    istemci.var = {ni.dosya_url("CLAT", KOSU, 0), ni.dosya_url("CLON", KOSU, 0)}
    okuma = {"n": 0}

    def grib(yol):
        okuma["n"] += 1
        return (lat if "CLAT" in yol.name else lon), KOSU, KOSU
    monkeypatch.setattr(ni, "_grib_oku", grib)
    clat, clon = ni.izgara_yukle(tmp_path, KOSU)
    assert clat.size == 7 and (tmp_path / ni.IZGARA_DOSYA).exists() and len(istemci.istekler) == 2 and okuma["n"] == 2
    assert not list((tmp_path / "icon-eu-izgara-indirme").glob("*"))       # geçici dosyalar silindi
    ni.izgara_yukle(tmp_path); assert len(istemci.istekler) == 2            # süreç önbelleği
    ni._IZGARA.clear(); ni.izgara_yukle(tmp_path); assert len(istemci.istekler) == 2 and okuma["n"] == 2   # npz'den, indirme yok
    (tmp_path / "icon_eu_2026120100").mkdir()
    sil = acik_nwp.eski_temizle(tmp_path, tut=0)                               # eski-koşu temizliği ızgara önbelleğine dokunmaz
    assert sil == ["icon_eu_2026120100"] and (tmp_path / ni.IZGARA_DOSYA).exists()
    ni.izgara_unut(tmp_path); assert not (tmp_path / ni.IZGARA_DOSYA).exists()


def test_izgara_indirilemezse_hata(tmp_path, istemci):
    with pytest.raises(RuntimeError, match="ızgarası alınamadı"):
        ni.izgara_yukle(tmp_path, KOSU)


def test_en_yakin_hucre_boylam_ve_alan_disi():
    lat, lon = _izgara()
    i, km = ni.en_yakin_hucre(lat, lon, *KARAPINAR)
    assert i == 3 and km < 2.0
    assert ni.en_yakin_hucre(lat, lon, 37.769, 33.574 + 360.0)[0] == 3     # 0..360 boylam → aynı hücre
    i2, km2 = ni.en_yakin_hucre(lat, lon, 39.74, -105.177)                # Colorado: en yakın kenar hücresi ama ALAN DIŞI
    assert i2 == 6 and km2 > 5000 and km2 > ni.ALAN_DISI_KM


def _serili_grib(monkeypatch, lat, degerler: dict[str, np.ndarray], tv_kaydir=None):
    """Dizindeki PTxxx_{PARAM}.grib2 dosyalarını taklit okur: değer dizisi parametreye göre; geçerlilik = koşu + adım."""
    def grib(yol):
        adim = int(yol.name[2:5]); param = yol.name.split("_", 1)[1][:-6]
        v = degerler[param]
        tv = KOSU + pd.Timedelta(hours=adim)
        if tv_kaydir and adim in tv_kaydir:
            tv = tv_kaydir[adim]
        return v, KOSU, tv
    monkeypatch.setattr(ni, "_grib_oku", grib)


def _dizin_kur(tmp_path, adimlar):
    kd = tmp_path / "icon_eu_2026121003"; kd.mkdir()
    for p in ni.PARAMLAR.values():
        for a in adimlar:
            (kd / ni.yerel_ad(p, a)).write_bytes(b"x")
    return kd


def test_seriler_oku_zaman_alan_disi_gecersiz_ve_uyumsuz(tmp_path, monkeypatch):
    lat, lon = _izgara()
    np.savez_compressed(tmp_path / ni.IZGARA_DOSYA, clat=lat, clon=lon, kosu=str(KOSU))
    kd = _dizin_kur(tmp_path, [0, 1, 2])
    deger = {p: np.arange(7, dtype=float) + k for k, p in enumerate(ni.PARAMLAR.values())}
    deger["CLCT"] = deger["CLCT"].copy(); deger["CLCT"][3] = np.nan                    # Karapınar hücresinde geçersiz bulut
    _serili_grib(monkeypatch, lat, deger, tv_kaydir={2: KOSU - pd.Timedelta(hours=1)})  # 2. adım bozuk damga
    ser, kosu = ni.seriler_oku(kd, [KARAPINAR, (39.74, -105.177)])
    k = ser[KARAPINAR]
    assert kosu == KOSU and sorted(k["aswdir_s"]) == [KOSU, KOSU + pd.Timedelta(hours=1)]   # bozuk damgalı adım alınmadı
    assert k["aswdir_s"][KOSU] == 3.0 and k["t_2m"][KOSU] == 5.0 and k["clct"] == {}         # NaN atlandı
    assert all(v == {} for v in ser[(39.74, -105.177)].values())                          # alan dışı: veri yok, uydurma yok
    deger["T_2M"] = np.arange(5, dtype=float)                                             # hücre sayısı ızgarayla uyuşmuyor
    with pytest.raises(ni.IzgaraUyumsuz):
        ni.seriler_oku(kd, [KARAPINAR])


def test_icon_noktalar_dogal_izgara_ve_bos_dizin(tmp_path, monkeypatch):
    lat, lon = _izgara()
    np.savez_compressed(tmp_path / ni.IZGARA_DOSYA, clat=lat, clon=lon, kosu=str(KOSU))
    adimlar = list(range(0, 7))
    kd = _dizin_kur(tmp_path, adimlar)
    # ortalama ışınım koşu başından sabit 200 (aralık = 200), difüz 50, sıcaklık 280 K, rüzgar 3/4, bulut 20
    deger = {"ASWDIR_S": np.full(7, 200.0), "ASWDIFD_S": np.full(7, 50.0), "T_2M": np.full(7, 280.0), "U_10M": np.full(7, 3.0),
             "V_10M": np.full(7, 4.0), "CLCT": np.full(7, 20.0)}
    _serili_grib(monkeypatch, lat, deger)
    out = acik_nwp.icon_noktalar(kd, [KARAPINAR, (39.74, -105.177)])
    assert set(out) == {KARAPINAR} and len(out[KARAPINAR]) == 6                           # alan dışı nokta çıktı DEĞİL
    df = out[KARAPINAR]
    assert abs(df["temp_air"].iloc[0] - 6.85) < 1e-6 and abs(df["wind_speed_10m"].iloc[0] - 5.0) < 1e-6 and df["cloud_cover"].iloc[0] == 20.0
    assert (df["ghi"] >= 0).all() and df.index[0] == KOSU
    bos = tmp_path / "icon_eu_2026121009"; bos.mkdir()
    assert acik_nwp.icon_noktalar(bos, [KARAPINAR]) == {}                                 # boş dizin → {} (hata yok)


@pytest.fixture
def gece(monkeypatch, tmp_path):
    """kosu_cek_ve_arsivle / gun_ici_tazele için dış dünya taklidi; ICON varlığı `durum['icon']` ile seçilir."""
    durum = {"icon": True, "arsiv": [], "kunye": []}
    e_kosu, i_kosu = pd.Timestamp("2026-12-09 12:00", tz="UTC"), pd.Timestamp("2026-12-09 21:00", tz="UTC")
    ix = pd.date_range("2026-12-09 12:00", periods=15 * 24, freq="h", tz="UTC")
    edf = pd.DataFrame({"ghi": 300.0, "dni": 0.0, "dhi": 0.0, "temp_air": 10.0, "wind_speed_10m": 2.0, "cloud_cover": 0.0,
                        "precipitation": 0.0, "relative_humidity": 50.0}, index=ix)
    idf = edf.loc[ix[9:9 + 5 * 24]].copy()
    monkeypatch.setattr(acik_nwp, "ecmwf_indir", lambda dizin=None, kosu=None: (tmp_path / "e.grib2", e_kosu))
    monkeypatch.setattr(acik_nwp, "ecmwf_noktalar", lambda dosya, noktalar: {n: edf for n in noktalar})
    rapor = ni.IndirmeRaporu(tmp_path / "icon_eu_2026120921", i_kosu, [], {"ASWDIR_S": 120}, 120)
    monkeypatch.setattr(acik_nwp, "icon_indir", lambda dizin=None, kosu=None: (tmp_path / "icon_eu_2026120921", i_kosu, rapor))
    monkeypatch.setattr(acik_nwp, "icon_noktalar", lambda kd, noktalar: ({n: idf for n in noktalar} if durum["icon"] else {}))
    monkeypatch.setattr(acik_nwp, "_arsive_yaz", lambda satirlar: (durum["arsiv"].extend(satirlar), len(satirlar))[1])
    monkeypatch.setattr(acik_nwp, "_kunye_yaz", lambda k: (durum["kunye"].extend(k), len(k))[1])
    monkeypatch.setattr(acik_nwp, "_arsivden_son_kosu_df", lambda lat, lon: (edf, e_kosu))
    monkeypatch.setattr(acik_nwp, "eski_temizle", lambda dizin, tut: [])
    monkeypatch.setattr(acik_nwp, "get_settings", lambda: type("S", (), {"nwp_kosu_tut": 2})())
    return durum, tmp_path, e_kosu, i_kosu


def test_gece_kunye_icon_yalniz_katki_varsa(gece):
    durum, dizin, e_kosu, i_kosu = gece
    r = acik_nwp.kosu_cek_ve_arsivle([KARAPINAR], dizin, gefs=False)
    assert r["icon"] == i_kosu.isoformat() and r["kosu"] == i_kosu.isoformat() and r["modeller"] == 2 and r["hata"] == []
    assert json.loads(durum["kunye"][0]["b"]) == {"ECMWF IFS": e_kosu.isoformat(), "ICON-EU": i_kosu.isoformat()}
    durum["icon"] = False; durum["kunye"].clear(); durum["arsiv"].clear()
    r2 = acik_nwp.kosu_cek_ve_arsivle([KARAPINAR], dizin, gefs=False)
    assert r2["icon"] is None and r2["kosu"] == e_kosu.isoformat() and r2["modeller"] == 1 and r2["satir"] > 0   # ECMWF'ye düşüş sürer
    assert json.loads(durum["kunye"][0]["b"]) == {"ECMWF IFS": e_kosu.isoformat()}                           # künyede ICON YOK
    assert any(h.startswith("icon eksik:") and "eksik ASWDIR_S 120" in h for h in r2["hata"]) and "icon_indirme" in r2


def test_gun_ici_tazele_bos_tazeleme_basari_degil(gece):
    durum, dizin, e_kosu, i_kosu = gece
    r = acik_nwp.gun_ici_tazele([KARAPINAR], dizin)
    assert r["durum"] == "ok" and r["satir"] > 0 and r["icon"] == i_kosu.isoformat() and durum["arsiv"][0]["z"] == i_kosu.to_pydatetime()
    durum["icon"] = False; durum["arsiv"].clear()
    r2 = acik_nwp.gun_ici_tazele([KARAPINAR], dizin)
    assert r2["durum"] == "yazilmadi" and r2["satir"] == 0 and r2["icon"] is None and durum["arsiv"] == []
    assert any(h.startswith("ICON eksik:") and "arşiv tazelenmedi" in h for h in r2["hata"])


def test_gun_ici_tazele_izgara_uyumsuzlugu_teshis(gece, monkeypatch):
    durum, dizin, *_ = gece

    def patlak(kd, noktalar):
        raise ni.IzgaraUyumsuz("veri 5 hücre, ızgara 7")
    monkeypatch.setattr(acik_nwp, "icon_noktalar", patlak)
    r = acik_nwp.gun_ici_tazele([KARAPINAR], dizin)
    assert r["durum"] == "yazilmadi" and r["satir"] == 0 and any("IzgaraUyumsuz" in h for h in r["hata"]) and durum["arsiv"] == []


def test_worker_eksik_kaynak_detayi():
    src = Path("apps/worker/main.py").read_text()
    # Faz 9 P9 (v2683): gece_meteo metin yerine sonuç sözlüğü döner — eksik ICON `icon_eksik` alanında sorgulanabilir
    assert '"icon_eksik": not rapor.get("icon")' in src and "gun_ici_tazele UYARI (arşiv tazelenmedi)" in src
