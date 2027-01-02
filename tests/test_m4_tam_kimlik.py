"""M4 (P6-20261222-V2) — tam kural kimliği gerçek sonuçlara taşınır (MT-401, MT-402, MT-404; saf, DB gerekmez).

`dengesizlik.saatlik()` ve `dsg_saatlik()` saatlik `kural_surumu_tam` sütunu üretir; `uzlastirma_bilesenleri_saf()` ve `dsg_hesapla_df()` hesaba giren
saatlerin FARKLI değerlerini sıralı ve « | » ile döndürür. Eşik dışarıdan verildiyse kimlik UYGULANAN değerden (toplayıcı: eşik yok → `dsg-yok`).
Var olan `kural_surumu` alanı ve bütün tutarlar aynen kalır. Veri sentetiktir."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from pvquant.ext.turkiye import dengesizlik as d
from pvquant.ext.turkiye import kurallar as kr
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_etki_service as fe

TZ = "Europe/Istanbul"
TAM_2026 = "edt-2026-V100-edta_ayrik+kupst-14907+afl4500+dsg5"
TAM_2027 = "edt-2026-V100-edta_ayrik+kupst-14907+afl7500+dsg4_9"


def _idx(bas: str, gun: int) -> pd.DatetimeIndex:
    return pd.date_range(pd.Timestamp(bas, tz=TZ), periods=24 * gun, freq="h").tz_convert("UTC")


def _seri(idx, carpan=1.0, taban=10.0):
    h = np.arange(len(idx)) % 24
    k = pd.Series(taban + (h % 5), index=idx, dtype=float)
    g = pd.Series((taban + (h % 5)) * carpan + ((h % 3) - 1) * 0.4, index=idx, dtype=float)
    return k, g


def _fiyat(idx):
    return pd.DataFrame({"ptf": 2500.0, "smf": 2650.0, "yon": "acik", "kaynak": "epias"}, index=idx)


def _df(idx, carpan=1.0):
    k, g = _seri(idx, carpan)
    return pd.DataFrame({"ts_utc": idx, "gercek_kw": g.values * 1000.0, "kgup_kw": k.values * 1000.0, "naif_kw": np.nan})


def _uz(idx, bit: date, pv=None):
    if pv is None:
        pv, fo, _, _ = ds.saatlik_hesap(_df(idx, 0.93), _fiyat(idx), d.Katsayilar(), "lisansli_serbest", 0, False, None, None)
    else:
        fo = {"epias_saat": len(idx), "senaryo_saat": 0, "yon_varsayilan_saat": 0, "yon_eksik_saat": 0}
    return pv, fe.uzlastirma_bilesenleri_saf({"bit": bit, "tz": TZ}, idx, pv, fo, {"segment": "lisansli_serbest", "santral_tasir": True}, d.Katsayilar(), False)


# ------------------------------------------------------------------------------------------------------------ saatlik sütun
@pytest.mark.parametrize("gun", ["2025-06-10", "2026-03-15", "2026-12-31", "2027-01-01"])
def test_saatlik_sutun_kural_surum_tam_ile_ayni(gun):
    idx = _idx(gun, 1); k, g = _seri(idx, 0.95)
    s = d.saatlik(k, g, _fiyat(idx)["ptf"], _fiyat(idx)["smf"], yon=_fiyat(idx)["yon"], segment="lisansli_serbest")
    beklenen = kr.kural(date.fromisoformat(gun), "lisansli_serbest").surum_tam
    assert set(s["kural_surumu_tam"]) == {beklenen}
    assert set(s["kural_surumu"]) == {kr.kural(date.fromisoformat(gun), "lisansli_serbest").surum}   # eski alan aynen
    assert beklenen.startswith(next(iter(set(s["kural_surumu"]))) + "+afl")                         # tam kimlik = eski kimlik + AFL + DSG


def test_saatlik_sutun_istisna_ve_karsi_olguyu_tasir():
    idx = _idx("2026-12-10", 1); k, g = _seri(idx, 0.95); f = _fiyat(idx)
    s = d.saatlik(k, g, f["ptf"], f["smf"], yon=f["yon"], segment="lisanssiz_iletim", luy_istisna=True)
    assert all("luy-istisna" in x and x.endswith("+dsg5") for x in s["kural_surumu_tam"])
    idx25 = _idx("2025-06-10", 1); k, g = _seri(idx25, 0.95); f = _fiyat(idx25)
    ko = d.saatlik(k, g, f["ptf"], f["smf"], yon=f["yon"], segment="lisansli_serbest", karsi_olgu="2026")
    assert all("karsi-olgu" in x and x.endswith("+dsg10") for x in ko["kural_surumu_tam"])


# ------------------------------------------------------------------------------------------------------------ MT-401
def test_mt401_tek_santral_2026_tam_kimlik_dolu_tutarlar_ayni():
    idx = _idx("2026-12-01", 3)
    pv, uz = _uz(idx, date(2026, 12, 4))
    assert uz["kural_surumu_tam"] == TAM_2026
    assert uz["kural_surumu"] == "edt-2026-V100-edta_ayrik+kupst-14907"            # eski alan aynen
    # tutarlar sütundan bağımsız: sütunu olmayan (eski çağıran) çerçeveyle aynı bileşenler, yalnız kimlik None
    _, eski = _uz(idx, date(2026, 12, 4), pv=pv.drop(columns=["kural_surumu_tam"]))
    assert eski["kural_surumu_tam"] is None
    assert [(b["kod"], b["tutar_tl"], b["alacak_tl"], b["borc_tl"], b["kural_surumu"]) for b in eski["bilesenler"]] == \
           [(b["kod"], b["tutar_tl"], b["alacak_tl"], b["borc_tl"], b["kural_surumu"]) for b in uz["bilesenler"]]
    assert eski["toplam"] == uz["toplam"]


def test_mt401_yil_sinirini_gecen_donemde_iki_kimlik_sirali():
    idx = _idx("2026-12-31", 2)
    _, uz = _uz(idx, date(2027, 1, 2))
    assert uz["kural_surumu_tam"] == f"{TAM_2026} | {TAM_2027}" and uz["kural_surumu_tam"].split(" | ") == sorted([TAM_2026, TAM_2027])
    assert uz["kural_surumu"] == "edt-2026-V100-edta_ayrik+kupst-14907"            # tek değer: eski kimlik eşik oranını taşımaz


def test_mt401_veri_yoksa_kimlik_uydurulmaz():
    idx = _idx("2026-12-01", 1)
    uz = fe.uzlastirma_bilesenleri_saf({"bit": date(2026, 12, 2), "tz": TZ}, idx, None, {}, {"segment": "lisansli_serbest", "santral_tasir": True}, d.Katsayilar(), False)
    assert uz["kural_surumu_tam"] is None and uz["kural_surumu"] is None


# ------------------------------------------------------------------------------------------------------------ MT-402 / MT-404
def _dsg(idx, **ek):
    return ds.dsg_hesapla_df({"A": _df(idx, 1.10), "B": _df(idx, 0.88)}, _fiyat(idx), segmentler={"A": "lisansli_serbest", "B": "lisansli_serbest"}, **ek)


def test_mt402_dsg_yil_siniri_iki_oran_kimlikte():
    r = _dsg(_idx("2026-12-30", 4))
    parca = r["kural_surumu_tam"].split(" | ")
    assert len(parca) == 2 and parca == sorted(parca)
    assert parca[0].endswith("+afl4500+dsg5") and parca[1].endswith("+afl7500+dsg4_9")   # 1.1.2027'de iki parça birden değişir (Karar 15201, 15046)
    assert r["kural_surumu"] == "edt-2026-V100-edta_ayrik+kupst-yok"                # eski alan aynen (fiyat çerçevesinden; eşik oranını taşımaz)
    assert [x["esik"] for x in r["esik_dilimleri"]] == [0.05, 0.049]


@pytest.mark.parametrize("gun, son", [("2025-06-10", "+dsg10"), ("2026-12-30", "+dsg5"), ("2027-01-02", "+dsg4_9")])
def test_mt402_tek_dilimde_tek_kimlik(gun, son):
    r = _dsg(_idx(gun, 1))
    assert " | " not in r["kural_surumu_tam"] and r["kural_surumu_tam"].endswith(son)


def test_mt404_esik_disaridan_verilirse_kimlik_uygulanan_degerden():
    idx = _idx("2027-01-02", 1)
    top = _dsg(idx, esik_oran=float("nan"))                                           # toplayıcı: üye eşiği yok
    assert top["kural_surumu_tam"].endswith("+dsg-yok") and top["esik"] is None and "dsg4_9" not in top["kural_surumu_tam"]
    ozel = _dsg(idx, esik_oran=0.07)
    assert ozel["kural_surumu_tam"].endswith("+dsg7") and ozel["esik_kaynak"] == "parametre"
    sicil = _dsg(idx)
    assert sicil["kural_surumu_tam"].endswith("+dsg4_9")
    assert top["kural_surumu"] == ozel["kural_surumu"] == sicil["kural_surumu"]       # eski alan eşikten bağımsız, aynen


def test_mt404_saatlik_dsg_sutunu_uygulanan_esikle_tutarli():
    idx = _idx("2026-12-31", 2)
    k1, g1 = _seri(idx, 1.1); k2, g2 = _seri(idx, 0.9); f = _fiyat(idx)
    r = d.dsg_saatlik({"A": k1, "B": k2}, {"A": g1, "B": g2}, f["ptf"], f["smf"], yon=f["yon"])
    sa = r["saatlik"]
    for e, t in zip(sa["esik"], sa["kural_surumu_tam"]):
        assert t.endswith("+" + kr.dsg_etiketi(float(e)))
    assert list(sa.columns).count("kural_surumu_tam") == 1 and "kural_surumu" in sa.columns


# ------------------------------------------------------------------------------------------------------------ MT-403 (ekran yedeği)
def test_mt403_ekran_dolu_alani_gosterir_null_ise_eski_kimlige_duser():
    """Kod değişmedi: Mutabakat sekmesi önce tam kimliği, alan null ise (eski kayıt) `kural_surumu` yedeğini yazar. Görsel doğrulama değildir (kaynak denetimi)."""
    from pathlib import Path
    tsx = (Path(__file__).resolve().parents[1] / "web/src/features/sayfalar/finans/MutabakatSekmesi.tsx").read_text(encoding="utf-8")
    assert tsx.count("m.kural_surumu_tam ?? uz.kural_surumu") == 3
    assert "kural_surumu_tam?: string | null" in (Path(__file__).resolve().parents[1] / "web/src/api/types.ts").read_text(encoding="utf-8")
