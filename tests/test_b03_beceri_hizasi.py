"""B03 — `skill_vs_naive` / persistans becerisi: dönem (pencere) becerisinin TEK tanımı ve yüzeylerin hizası. Veritabanı yok; veriler SENTETİKTİR.

Günlük satır (skill_daily) tanımı DEĞİŞMEDİ: beceri = 100 × (1 − model WMAPE / referans WMAPE), ortak saatlerde.
Uyuşmazlık DÖNEM toplamındaydı: karne özeti, vitrin, Excel özeti ve API'nin naif becerisi «dönem ortalamalarının oranı»nı kullanırken rapordaki
«basit referansa üstünlük» ve API'deki sıkı referans (CLIPER) becerisi «günlük oranların ortalaması»nı kullanıyordu. İkisi aynı veriden farklı,
referansın neredeyse hatasız olduğu günde ters işaretli sayı verir."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

KOK = Path(__file__).resolve().parents[1]
PLANT = "22222222-2222-2222-2222-222222222222"

# D-2 vakasının sentetik eşi: ikinci günde referans neredeyse hatasız (WMAPE %1,7) → günlük beceri −694
GUNLER = [(30.0, 60.0), (1.7, -694.0), (25.0, 40.0)]
MODEL_ORTAK = [30.0 * 0.40, 1.7 * 7.94, 25.0 * 0.60]                           # referans × (1 − beceri/100) = 12,0 / 13,498 / 15,0
DONEM = (1 - (sum(MODEL_ORTAK) / 3) / (sum(r for r, _ in GUNLER) / 3)) * 100    # +28,575
GUN_ORT = sum(b for _, b in GUNLER) / 3                                         # −198,0


def _kk():
    from pvquant.services import karne_kurali
    return karne_kurali


def test_tek_tanim_donem_ortalamalarinin_orani_gunluk_oranlarin_ortalamasi_degil():
    kk = _kk()
    assert kk.donem_becerisi_pct(GUNLER) == pytest.approx(DONEM) and DONEM == pytest.approx(28.575, abs=0.001)
    assert GUN_ORT == pytest.approx(-198.0) and kk.donem_becerisi_pct(GUNLER) > 0 > GUN_ORT                 # eski ortalama aynı veriden TERS işaret veriyordu
    assert kk.donem_becerisi_pct([(20.0, 25.0)]) == pytest.approx(25.0)                                      # tek günde günlük beceriyle aynı
    assert kk.donem_becerisi_pct(reversed(GUNLER)) == pytest.approx(DONEM)                                   # sıradan bağımsız
    # yalnız İKİSİ de dolu günler girer; boş / NaN / metin satır iki ortalamaya da girmez
    kirli = GUNLER + [(None, 50.0), (12.0, None), (float("nan"), 10.0), (9.0, float("nan")), ("x", 1.0), (pd.NA, 5.0)]
    assert kk.donem_becerisi_pct(kirli) == pytest.approx(DONEM)
    for tanimsiz in ([], [(None, None)], [(0.0, 10.0)], [(0.0, 0.0), (0.0, 50.0)], [(float("inf"), 10.0)]):
        assert kk.donem_becerisi_pct(tanimsiz) is None                                                       # sayı uydurulmaz
    assert "ort(günlük model WMAPE) / ort(günlük referans WMAPE)" in kk.BECERI_TANIM


def test_sql_karsiligi_ile_ayni_sayi():
    """Karne özeti ve vitrin aynı tanımı SQL toplamıyla uygular (`_BECERI_SQL` + `donem_becerisi`); iki yol aynı sayıyı vermelidir."""
    from pvquant.services import dogrulama_service as dgs
    kk = _kk()
    model_ort = sum(r * (1 - b / 100.0) for r, b in GUNLER) / len(GUNLER); ref_ort = sum(r for r, _ in GUNLER) / len(GUNLER)
    assert dgs.donem_becerisi(model_ort, ref_ort) == round(kk.donem_becerisi_pct(GUNLER), 0) == 29.0
    assert "avg({ref} * (1 - {skill} / 100.0))" in dgs._BECERI_SQL and "avg({ref})" in dgs._BECERI_SQL


def test_eski_satirda_referans_wmape_ozdeslikten_turetilir_saklanan_onceliklidir():
    kk = _kk()
    assert kk.gunluk_referans_wmape(8.2, 11.9, 31.0) == 11.9                                                 # saklanan değer (ölçüm) öncelikli; türetme 11,884 olurdu
    assert kk.gunluk_referans_wmape(7.4, None, 27.0) == pytest.approx(7.4 / 0.73)
    assert kk.gunluk_referans_wmape(7.4, float("nan"), 27.0) == pytest.approx(7.4 / 0.73)
    for eksik in ((None, None, 27.0), (7.4, None, None), (7.4, None, 100.0), (7.4, None, 140.0)):
        assert kk.gunluk_referans_wmape(*eksik) is None


def _karne(gunler=GUNLER, mape=None):
    t = pd.date_range("2026-12-01", periods=len(gunler), freq="D")
    return pd.DataFrame({"date": t, "horizon_bucket": "0-24", "mape": mape or [r * (1 - b / 100.0) for r, b in gunler],
                         "naive_wmape": [r for r, _ in gunler], "skill_vs_naive": [b for _, b in gunler]})


def test_rapor_basit_referansa_ustunluk_ayni_tanimla():
    from pvquant.services import report_html_service as rh
    k = _karne()
    assert rh._donem_becerisi_tam(k) == 29 and int(round(float(k.skill_vs_naive.dropna().mean()))) == -198     # eski rapor sayısı −198 olurdu
    # referans WMAPE'si saklanmamış eski satırlar: özdeşlikten türetilir, sonuç aynı
    eski = _karne(); eski["naive_wmape"] = None
    assert rh._donem_becerisi_tam(eski) == 29
    assert rh._donem_becerisi_tam(_karne([(20.0, 25.0), (None, None)], mape=[15.0, 9.0])) == 25                # becerisi olmayan gün girmez
    with pytest.raises(rh.RaporVerisiEksik, match="accuracy.skill"):                                          # hiç beceri yoksa sayı uydurulmaz
        rh._donem_becerisi_tam(_karne([(None, None), (None, None)], mape=[9.0, 8.0]))
    kaynak = (KOK / "src" / "pvquant" / "services" / "report_html_service.py").read_text(encoding="utf-8")
    assert '"skill": _donem_becerisi_tam(g24)' in kaynak and "skill_vs_naive.dropna().mean()" not in kaynak


def test_rapor_sozlesmesi_ozeti_ayni_tanimla_eski_ortalama_ayri_anahtarda():
    from pvquant.reporting.contracts import ReportContext
    alanlar = {f for f in getattr(ReportContext, "__dataclass_fields__", {})}
    ctx = ReportContext.__new__(ReportContext)
    for f in alanlar:
        object.__setattr__(ctx, f, None)
    object.__setattr__(ctx, "karne", _karne())
    o = ctx.karne_ozet("0-24")
    assert o["skill_ort"] == pytest.approx(DONEM) and o["skill_gun_ort"] == pytest.approx(GUN_ORT) and o["gun"] == 3


@pytest.fixture()
def istemci(monkeypatch):
    from fastapi.testclient import TestClient

    import apps.api.main as api_main
    from apps.api.deps import gecerli_kullanici
    from pvquant.services import forecast_service as fs
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "viewer", "exp": 0}
    k = _karne()
    k["cliper_wmape"] = [20.0, 1.0, 18.0, ][: len(k)]
    k["skill_vs_cliper"] = [40.0, -1100.0, 20.0][: len(k)]
    monkeypatch.setattr(fs, "skill_gecmisi", lambda t, p, gun=120: k.copy())
    yield TestClient(api_main.app)
    api_main.app.dependency_overrides.clear()


def test_api_naif_ve_siki_referans_becerisi_ayni_tanimla(istemci):
    g = istemci.get(f"/v1/plants/{PLANT}/skill?bucket=0-24").json()
    assert g["naife_ustunluk_pct"] == pytest.approx(DONEM, abs=0.001) and g["naife_ustunluk_gun_ort_pct"] == pytest.approx(GUN_ORT, abs=0.001)
    # sıkı referans: model ortak = 20×0,60 + 1×12 + 18×0,80 = 12 / 12 / 14,4 → 1 − 12,8/13 = +1,538; günlük oranların ortalaması −346,667
    cliper_donem = (1 - ((12.0 + 12.0 + 14.4) / 3) / ((20.0 + 1.0 + 18.0) / 3)) * 100
    assert g["cliper_ustunluk_pct"] == pytest.approx(cliper_donem, abs=0.001) and g["cliper_ustunluk_pct"] > 0
    assert g["cliper_ustunluk_gun_ort_pct"] == pytest.approx((40.0 - 1100.0 + 20.0) / 3, abs=0.001)             # eski gösterim gizlenmedi, ayrı alanda
    assert g["cliper_wmape_ort"] == pytest.approx(13.0) and "ort(günlük model WMAPE)" in g["beceri_yontem"]


def test_gunluk_satirin_tanimi_degismedi():
    """Saklanan günlük beceri (skill_daily.skill_vs_naive) aynı formülle üretilir; B03 yalnız dönem toplamını hizalar."""
    import sys
    sys.path.insert(0, str(KOK))
    from apps.worker.main import referans_becerisi
    g = pd.DataFrame({"power_kw": [100.0, 200.0, 300.0, 400.0], "p50_kw": [110.0, 190.0, 330.0, 380.0], "naif": [150.0, 150.0, 360.0, None]})
    ref_w, beceri = referans_becerisi(g, "naif")                                   # ortak saat: ilk üç (naif dolu)
    assert ref_w == pytest.approx((50 + 50 + 60) / 600 * 100) and beceri == pytest.approx(100 * (1 - (10 + 10 + 30) / (50 + 50 + 60)))
