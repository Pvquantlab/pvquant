"""10.12.2026 NWP yaşı düzeltmesi — gece koşusunda GEFS kontrol üyesi ÖNCE, deterministik arşiv + künye HEMEN, 30 üye SONRA.
Kanıt: gece_meteo 01:00 UTC'de başlıyor, GEFS üyeleri yüzünden 03:12–05:52'de bitiyordu; arşiv yazımı en sonda olduğundan 02:00 yayını
hep bir önceki koşuyu (29 s) kullanıyordu. Harman bileşimi (ECMWF + ICON + GFS kontrol) ve kaynak seçimi DEĞİŞMEZ; yalnız sıra."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pvquant.io import acik_nwp

LAT, LON = 37.769, 33.574
NOKTA = (LAT, LON)


def _df(bas: str, saat: int, ghi: float = 300.0) -> pd.DataFrame:
    ix = pd.date_range(bas, periods=saat, freq="h", tz="UTC")
    return pd.DataFrame({"ghi": ghi, "dni": 0.0, "dhi": 0.0, "temp_air": 10.0, "wind_speed_10m": 2.0, "cloud_cover": 0.0,
                         "precipitation": 0.0, "relative_humidity": 50.0}, index=ix)


@pytest.fixture
def sahne(monkeypatch, tmp_path):
    """Dış dünya (ECMWF, ICON, NOMADS, DB) taklit; olaylar sırayla kaydedilir."""
    olay: list[tuple] = []
    e_kosu, i_kosu, g_kosu = pd.Timestamp("2026-12-09 12:00", tz="UTC"), pd.Timestamp("2026-12-09 21:00", tz="UTC"), pd.Timestamp("2026-12-09 18:00", tz="UTC")
    monkeypatch.setattr(acik_nwp, "ecmwf_indir", lambda dizin=None, kosu=None: (olay.append(("ecmwf",)), (tmp_path / "e.grib2", e_kosu))[1])
    monkeypatch.setattr(acik_nwp, "ecmwf_noktalar", lambda dosya, noktalar: {n: _df("2026-12-09 12:00", 15 * 24) for n in noktalar})
    from pvquant.ext.kaynak.nwp_icon import IndirmeRaporu   # RC: #88 v1 adaptörü icon_indir üçlü döner
    monkeypatch.setattr(acik_nwp, "icon_indir", lambda dizin=None, kosu=None: (olay.append(("icon",)), (tmp_path / "icon", i_kosu, IndirmeRaporu(tmp_path / "icon", i_kosu)))[1])
    monkeypatch.setattr(acik_nwp, "icon_noktalar", lambda kd, noktalar: {n: _df("2026-12-09 21:00", 5 * 24, 320.0) for n in noktalar})

    def gefs_indir(lat, lon, dizin=None, kosu=None, uyeler=None, adimlar=None):
        olay.append(("gefs_indir", tuple(uyeler) if uyeler else "hepsi", kosu))
        return tmp_path / "gefs", (kosu or g_kosu)
    monkeypatch.setattr(acik_nwp, "gefs_indir", gefs_indir)
    monkeypatch.setattr(acik_nwp, "gefs_uye_noktalar", lambda kd, lat, lon, uyeler=None: (olay.append(("uye_oku", tuple(uyeler) if uyeler else "hepsi")),
                                                                                           {0: _df("2026-12-09 18:00", 10 * 24, 310.0)})[1])

    def gefs_cek(lat, lon, dizin=None, kosu=None):
        olay.append(("gefs_uyeler", kosu))
        return {"kosu": (kosu or g_kosu).isoformat(), "uye": 31, "satir": 31 * 240, "kontrol": _df("2026-12-09 18:00", 10 * 24)}
    monkeypatch.setattr(acik_nwp, "gefs_cek_ve_arsivle", gefs_cek)
    monkeypatch.setattr(acik_nwp, "_arsive_yaz", lambda satirlar: (olay.append(("arsiv", len(satirlar))), len(satirlar))[1])
    kunye: list = []
    monkeypatch.setattr(acik_nwp, "_kunye_yaz", lambda k: (olay.append(("kunye",)), kunye.extend(k), len(k))[2])
    monkeypatch.setattr(acik_nwp, "eski_temizle", lambda dizin, tut: olay.append(("temizle",)))
    monkeypatch.setattr(acik_nwp, "get_settings", lambda: type("S", (), {"nwp_kosu_tut": 2})())
    return olay, kunye, tmp_path, (e_kosu, i_kosu, g_kosu)


def test_arsiv_ve_kunye_uyelerden_once_yazilir(sahne):
    olay, kunye, dizin, (e_kosu, i_kosu, g_kosu) = sahne
    r = acik_nwp.kosu_cek_ve_arsivle([NOKTA], dizin, gefs=True)
    adlar = [o[0] for o in olay]
    assert adlar.index("arsiv") < adlar.index("gefs_uyeler") and adlar.index("kunye") < adlar.index("gefs_uyeler")   # deterministik arşiv ÖNCE
    assert adlar[-1] == "temizle" and adlar.count("gefs_uyeler") == 1
    kontrol = [o for o in olay if o[0] == "gefs_indir"]
    assert kontrol == [("gefs_indir", (0,), None)]                       # yalnız kontrol üyesi indirildi (üyeler ayrı yolda)
    assert ("uye_oku", (0,)) in olay
    assert [o for o in olay if o[0] == "gefs_uyeler"][0][1] == g_kosu    # üyeler kontrolle AYNI koşuyu kullanır
    import json
    b = json.loads(kunye[0]["b"])
    assert b == {"ECMWF IFS": e_kosu.isoformat(), "ICON-EU": i_kosu.isoformat(), "GFS": g_kosu.isoformat()}   # harman bileşimi aynı
    assert r["kosu"] == i_kosu.isoformat() and r["satir"] > 0 and r["modeller"] == 3 and r["arsiv_yazildi"] and r["hata"] == []
    assert r["gefs"][f"{LAT},{LON}"]["kontrol"] is True and r["gefs"][f"{LAT},{LON}"]["uye"] == 31


def test_uye_indirmesi_duserse_arsiv_zaten_yazilmistir(sahne, monkeypatch):
    olay, kunye, dizin, _ = sahne

    def patlak(lat, lon, dizin=None, kosu=None):
        olay.append(("gefs_uyeler", kosu)); raise RuntimeError("NOMADS 503")
    monkeypatch.setattr(acik_nwp, "gefs_cek_ve_arsivle", patlak)
    r = acik_nwp.kosu_cek_ve_arsivle([NOKTA], dizin, gefs=True)
    assert [o[0] for o in olay].index("arsiv") < [o[0] for o in olay].index("gefs_uyeler")
    assert r["satir"] > 0 and len(kunye) == 1 and any("gefs üyeler" in h and "503" in h for h in r["hata"])
    assert r["modeller"] == 3                                             # kontrol üyesi alındığı için harman üç modelli kaldı


def test_kontrol_duserse_harman_iki_modelli_ve_uyeler_yine_denenir(sahne, monkeypatch):
    olay, kunye, dizin, (e_kosu, i_kosu, _) = sahne

    def patlak(lat, lon, dizin=None, kosu=None, uyeler=None, adimlar=None):
        olay.append(("gefs_indir", tuple(uyeler) if uyeler else "hepsi", kosu)); raise TimeoutError("NOMADS zaman aşımı")
    monkeypatch.setattr(acik_nwp, "gefs_indir", patlak)
    r = acik_nwp.kosu_cek_ve_arsivle([NOKTA], dizin, gefs=True)
    import json
    assert json.loads(kunye[0]["b"]) == {"ECMWF IFS": e_kosu.isoformat(), "ICON-EU": i_kosu.isoformat()}   # GFS yoksa künyede de yok (uydurma yok)
    assert r["modeller"] == 2 and r["satir"] > 0 and any("gefs kontrol" in h for h in r["hata"])
    assert ("gefs_uyeler", None) in olay                                 # üyeler yine denenir (koşu bilinmiyor → NOMADS son koşusu)


def test_gefs_kapaliyken_davranis_aynen(sahne):
    olay, kunye, dizin, (e_kosu, i_kosu, _) = sahne
    r = acik_nwp.kosu_cek_ve_arsivle([NOKTA], dizin, gefs=False)
    assert [o[0] for o in olay] == ["ecmwf", "icon", "arsiv", "kunye", "temizle"] and "gefs" not in r and r["modeller"] == 2


def test_idempotent_kontrol_dosyasi_yeniden_indirilmez(tmp_path, monkeypatch):
    """gefs_indir var olan üye dosyalarını atlar (ext.nwp_gfs.indir `exists` kapısı); kontrol-önce adımı sonrası üye turu kontrolü tekrar çekmez."""
    from pvquant.ext.kaynak import nwp_gfs
    cagri: list = []
    monkeypatch.setattr(nwp_gfs, "indir", lambda kd, la, lo, kosu=None, adimlar=None, uye=None, timeout=60.0: cagri.append(uye))
    monkeypatch.setattr(nwp_gfs, "son_kosu", lambda: pd.Timestamp("2026-12-09 18:00", tz="UTC"))
    import time as _t
    monkeypatch.setattr(_t, "sleep", lambda s: None)
    kd, kosu = acik_nwp.gefs_indir(LAT, LON, tmp_path, uyeler=[0])
    assert cagri == [0] and kosu == pd.Timestamp("2026-12-09 18:00", tz="UTC") and kd.name == "gefs_2026120918_37.769_33.574"
    kd2, kosu2 = acik_nwp.gefs_indir(LAT, LON, tmp_path, kosu=kosu)
    assert kd2 == kd and kosu2 == kosu and cagri == [0] + list(range(0, 31))   # üye turu aynı koşu/dizin; 0 dosyası diskte olsaydı ext katmanı atlardı


def test_uye_okuma_secimi():
    """gefs_uye_noktalar(uyeler=[0]) yalnız kontrolü arar; dosya yoksa boş döner (eksik üye alınmaz kuralı aynen)."""
    assert acik_nwp.gefs_uye_noktalar(Path("/nonexistent"), LAT, LON, uyeler=[0]) == {}
    assert np.isfinite(acik_nwp.GEFS_ISTEK_ARASI_SN) and acik_nwp.GEFS_UYELER[0] == 0
