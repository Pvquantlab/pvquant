"""Tarihsel sıcaklık/rüzgar yedeği (08.12.2026) — SAF: CAMS ışınımına sıcaklık tamamlama zinciri (NWP arşivi → ERA5 CDS → NASA POWER),
kapsama kapısı, kapalı mod, künye, önbellek, UTC/birim. Ağ yok; ışınım/eşik/formül değişmez."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd

from pvquant.io import arsiv_isinim as ai

IX = pd.date_range("2026-09-01", periods=24 * 7, freq="h", tz="UTC")


def _cams_df():
    return pd.DataFrame({"ghi": np.where((IX.hour >= 5) & (IX.hour <= 16), 600.0, 0.0), "dni": 0.0, "dhi": 0.0, "temp_air": np.nan, "wind_speed_10m": np.nan}, index=IX)


def _ayar(monkeypatch, **k):
    taban = {"tarihsel_sicaklik_yedegi": "otomatik", "cds_key": None, "cds_url": "https://cds.climate.copernicus.eu/api", "nwp_dizin": "var/nwp"}
    taban.update(k)
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(**taban))


def test_zincir_nwp_arsivi_yoksa_era5_sonra_nasa_ve_kunye(monkeypatch):
    _ayar(monkeypatch)
    from pvquant.io import acik_nwp
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)                     # kesim öncesi: kendi arşivi yok
    cagri = []
    monkeypatch.setattr(ai, "_era5_sicaklik", lambda la, lo, s, e: cagri.append("era5") or None)   # anahtar yok → None
    nasa = pd.DataFrame({"temp_air": 12.5, "wind_speed_10m": 3.0}, index=IX)
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda la, lo, s, e: cagri.append("nasa") or nasa)
    df = ai._sicaklik_tamamla(_cams_df(), 37.7, 33.5, "2026-09-01", "2026-09-07")
    assert cagri == ["era5", "nasa"] and df["temp_air"].notna().all() and df["wind_speed_10m"].iloc[0] == 3.0
    assert df.attrs["sicaklik_kaynagi"] == "nasa-power" and df.attrs["sicaklik_kapsama"] == 1.0
    assert (df["ghi"] == _cams_df()["ghi"]).all()                                                  # ışınım dokunulmaz


def test_era5_anahtar_varsa_once_era5(monkeypatch):
    _ayar(monkeypatch, cds_key="gizli")
    from pvquant.io import acik_nwp
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    era = pd.DataFrame({"temp_air": 20.0, "wind_speed_10m": 1.5}, index=IX)
    monkeypatch.setattr(ai, "_era5_sicaklik", lambda la, lo, s, e: era)
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: (_ for _ in ()).throw(AssertionError("NASA çağrılmamalı")))
    df = ai._sicaklik_tamamla(_cams_df(), 37.7, 33.5, "2026-09-01", "2026-09-07")
    assert df.attrs["sicaklik_kaynagi"] == "era5-cds" and df["temp_air"].iloc[0] == 20.0


def test_kapsama_dusukse_kaynak_sayilmaz_ve_kapali_mod(monkeypatch):
    _ayar(monkeypatch)
    from pvquant.io import acik_nwp
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: None)
    monkeypatch.setattr(ai, "_era5_sicaklik", lambda *a: None)
    yarim = pd.DataFrame({"temp_air": 10.0, "wind_speed_10m": 2.0}, index=IX[: len(IX) // 2])   # %50 kapsama < %80
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: yarim)
    df = ai._sicaklik_tamamla(_cams_df(), 37.7, 33.5, "2026-09-01", "2026-09-07")
    assert df.attrs["sicaklik_kaynagi"] == "yok" and df["temp_air"].isna().all()                  # yarım seri uydurma gibi kullanılmaz
    _ayar(monkeypatch, tarihsel_sicaklik_yedegi="kapali")
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: (_ for _ in ()).throw(AssertionError("kapalıyken çağrılmamalı")))
    df2 = ai._sicaklik_tamamla(_cams_df(), 37.7, 33.5, "2026-09-01", "2026-09-07")
    assert df2.attrs["sicaklik_kaynagi"] == "yok"


def test_nwp_arsivi_kismen_doldurur_kalan_nasa(monkeypatch):
    _ayar(monkeypatch)
    from pvquant.io import acik_nwp
    ars = SimpleNamespace(temp_air=pd.Series(5.0, index=IX[-24:]), wind_speed_10m=pd.Series(1.0, index=IX[-24:]))   # yalnız son gün
    monkeypatch.setattr(acik_nwp, "arsivden_gecmis", lambda *a, **k: ars)
    monkeypatch.setattr(ai, "_era5_sicaklik", lambda *a: None)
    monkeypatch.setattr(ai, "_nasa_sicaklik", lambda *a: pd.DataFrame({"temp_air": 9.0, "wind_speed_10m": 2.0}, index=IX))
    df = ai._sicaklik_tamamla(_cams_df(), 37.7, 33.5, "2026-09-01", "2026-09-07")
    assert df.attrs["sicaklik_kaynagi"] == "nwp-arsiv+nasa-power" and df["temp_air"].iloc[-1] == 5.0 and df["temp_air"].iloc[0] == 9.0


def test_nasa_sicaklik_onbellek_gecikme_ve_birim(tmp_path, monkeypatch):
    _ayar(monkeypatch, nwp_dizin=str(tmp_path))
    from pvquant.io import acik_nwp
    monkeypatch.setattr(acik_nwp, "get_settings", lambda: SimpleNamespace(nwp_dizin=str(tmp_path)))
    from pvquant.ext.kaynak import uydu_isinim
    istek = []
    def _nasa(lat, lon, bas, bit):
        istek.append((bas, bit))
        ix = pd.date_range(bas, pd.Timestamp(bit) + pd.Timedelta(hours=23), freq="h", tz="UTC")
        return SimpleNamespace(df=pd.DataFrame({"ghi": 0.0, "dni": 0.0, "dhi": 0.0, "temp_air": 15.0, "wind_speed_10m": 2.5, "cloud_cover": 0.0}, index=ix))
    monkeypatch.setattr(uydu_isinim, "nasa_power_saatlik", _nasa)
    bugun = pd.Timestamp.now().normalize()
    out = ai._nasa_sicaklik(37.7, 33.5, "2026-09-01", (bugun + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))   # bitiş bugün−7 g'ye çekilir
    assert istek and pd.Timestamp(istek[0][1]) == bugun - pd.Timedelta(days=ai.NASA_SICAKLIK_GECIKME_GUN)
    assert str(out.index.tz) == "UTC" and out["temp_air"].iloc[0] == 15.0 and out["wind_speed_10m"].iloc[0] == 2.5
    out2 = ai._nasa_sicaklik(37.7, 33.5, "2026-09-01", (bugun + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))   # önbellekten: ikinci istek yok
    assert len(istek) == 1 and len(out2) == len(out) and str(out2.index.tz) == "UTC"
    assert ai._nasa_sicaklik(37.7, 33.5, bugun.strftime("%Y-%m-%d"), bugun.strftime("%Y-%m-%d")) is None   # tamamen gecikme içinde → None


def test_era5_anahtar_yoksa_none_ve_cdsapi_cagrilmaz(monkeypatch):
    _ayar(monkeypatch, cds_key=None)
    from pvquant.ext.kaynak import era5
    monkeypatch.setattr(era5, "indir", lambda *a, **k: (_ for _ in ()).throw(AssertionError("anahtar yokken indirilmemeli")))
    assert ai._era5_sicaklik(37.7, 33.5, "2026-09-01", "2026-09-07") is None
