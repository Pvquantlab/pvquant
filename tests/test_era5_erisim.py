"""08.12.2026: ERA5 istemcisinin sınırlı istek alt kümesi (1 gün, 3 değişken) ve jeton gizliliği — ağa gitmez (sahte cdsapi)."""
from __future__ import annotations

import sys
import types


def _sahte_cdsapi(kayit: dict):
    mod = types.ModuleType("cdsapi")

    class Client:
        def __init__(self, url=None, key=None, quiet=False, **k):
            kayit["url"], kayit["key"] = url, key

        def retrieve(self, dataset, istek, hedef):
            kayit["dataset"], kayit["istek"], kayit["hedef"] = dataset, istek, hedef
            open(hedef, "wb").close()
    mod.Client = Client
    return mod


def test_indir_sinirli_alt_kume_ve_anahtar(tmp_path, monkeypatch):
    from pvquant.ext.kaynak import era5
    kayit: dict = {}
    monkeypatch.setitem(sys.modules, "cdsapi", _sahte_cdsapi(kayit))
    hedef = tmp_path / "e.nc"
    era5.indir(hedef, 37.7, 33.5, 2025, 2025, url="https://cds.climate.copernicus.eu/api", key="GIZLI-JETON",
               degiskenler=("2m_temperature", "10m_u_component_of_wind", "10m_v_component_of_wind"), aylar=[6], gunler=[15])
    assert kayit["dataset"] == "reanalysis-era5-single-levels"
    assert kayit["url"].endswith("/api") and kayit["key"] == "GIZLI-JETON"
    i = kayit["istek"]
    assert i["variable"] == ["2m_temperature", "10m_u_component_of_wind", "10m_v_component_of_wind"]
    assert i["year"] == ["2025"] and i["month"] == ["06"] and i["day"] == ["15"] and len(i["time"]) == 24
    assert i["area"] == [37.95, 33.25, 37.45, 33.75]
    assert hedef.exists()


def test_indir_varsayilan_tum_yil(tmp_path, monkeypatch):
    from pvquant.ext.kaynak import era5
    kayit: dict = {}
    monkeypatch.setitem(sys.modules, "cdsapi", _sahte_cdsapi(kayit))
    era5.indir(tmp_path / "y.nc", 37.7, 33.5, 2024, 2024)
    i = kayit["istek"]
    assert kayit["url"] is None and kayit["key"] is None   # ~/.cdsapirc yolu
    assert len(i["variable"]) == 5 and len(i["month"]) == 12 and len(i["day"]) == 31


def test_erisim_kontrol_jeton_siralamasi_ve_gizleme(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path
    yol = Path(__file__).resolve().parent.parent / "scripts" / "era5_erisim_kontrol.py"
    spec = importlib.util.spec_from_file_location("era5_erisim_kontrol", yol)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.delenv("PVQUANT_CDS_KEY", raising=False)
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))
    assert m.jeton_bul() == (None, "yok")
    (tmp_path / ".cdsapirc").write_text("url: https://cds.climate.copernicus.eu/api\nkey: RC-JETON\n")
    assert m.jeton_bul() == ("RC-JETON", "dosya:~/.cdsapirc")
    d = tmp_path / ".config" / "pvquant"
    d.mkdir(parents=True)
    (d / "cds_key").write_text("DOSYA-JETON\n")
    assert m.jeton_bul()[0] == "DOSYA-JETON"
    monkeypatch.setenv("PVQUANT_CDS_KEY", "ENV-JETON")
    assert m.jeton_bul() == ("ENV-JETON", "env:PVQUANT_CDS_KEY")
    assert m.gizle("401 Unauthorized key=ENV-JETON", "ENV-JETON") == "401 Unauthorized key=<jeton>"
