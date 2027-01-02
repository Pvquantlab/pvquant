"""M + T bağımsız denetim bulguları (23.12.2026) — küçük düzeltmelerin testleri. Sentetik girdi; veritabanı ve ağ yok.

1. Fatura raporu (M4b, K-1): ön hesaplı ayın dengesizlik tutarı BOŞ (None / NaN) ise rapor yine üretilir; tutar yerine açık bir ifade yazılır (0 yazılmaz).
2. Gelecek günlerin riski (M4b, K-1): gün satırlarının gerçek anahtarı `tarih`tir; 2027 teslim günleri satır bazında işaretlenir (eski `gun` anahtarı da okunur).
3. Saatlik detay kıyası (M4b, K-1): 2027 ayında makinece okunur ön hesap durumu ve ay sonu hesabı (yalnız test; davranış değişmedi).
4. Tek santral KGÜP/EAK (T2, T3): saklanmış önizlemede uyarı alanı olmasa da engelleme ayarı EAK kaynağından denetlenir; AC esası açıkken esas güç
   kurulu DC gücü aşmaz. İki ayar da varsayılan KAPALIDIR; kapalıyken çıktılar aynıdır."""
from __future__ import annotations

import inspect
import json
from contextlib import contextmanager
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import apps.api.main as api_main
from apps.api.deps import gecerli_kullanici
from pvquant.ext.turkiye import on_hesap as oh
from pvquant.services import bagimsiz_dogrulama_service as bd
from pvquant.services import dengesizlik_service as ds
from pvquant.services import finansal_risk_service as frs
from pvquant.services import kgup_service
from pvquant.services import piyasa_service
from pvquant.services import saatlik_detay_service as sd
from pvquant.services import sablon_rapor_service as srs
from pvquant.services import tarife_service

TZ = "Europe/Istanbul"
ETIKET = "Ön hesap — kurum teyidi bekliyor"
TENANT = "00000000-0000-4000-8000-0000000000e1"
PLANT = "00000000-0000-4000-8000-0000000000e2"
AYAR_ENGEL = "PVQ_KGUP_EAK_KAYNAK_ENGELI"
AYAR_AC = "PVQ_KGUP_AC_ESASI"


# ---- 1. fatura raporu: ön hesaplı ayda tutar boş olabilir ---------------------------------------------------------------------
@pytest.fixture()
def fatura_ortami(monkeypatch):
    """`fatura()` okuma uçları ikame edilir (ölçüm, tarife, simülasyon); rapor üretimi gerçektir. `ayar["aylar"]` test içinde verilir."""
    import pvquant.db as db
    ayar = {"aylar": []}
    idx = pd.date_range("2027-01-01", periods=48, freq="h", tz=TZ).tz_convert("UTC")

    @contextmanager
    def _baglam(_tenant):
        class _Oturum:
            def connection(self):
                return None
        yield _Oturum()

    monkeypatch.setattr(db, "tenant_baglami", _baglam)
    monkeypatch.setattr(pd, "read_sql", lambda *a, **k: pd.DataFrame({"power_kw": 1000.0}, index=pd.DatetimeIndex(idx, name="ts_utc")))
    monkeypatch.setattr(tarife_service, "tarife_getir", lambda plant: {"tip": "sabit"})
    monkeypatch.setattr(tarife_service, "gelir_df", lambda seri, t, ptf=None, plant=None: pd.DataFrame(
        {"uretim_mwh": seri.values / 1000.0, "gelir_tl": seri.values * 2.5, "fiyat_tl_mwh": 2500.0}, index=seri.index))
    monkeypatch.setattr(ds, "simulasyon", lambda *a, **k: {"aylar": list(ayar["aylar"])})
    return ayar


def _fatura(ayar, ay="2027-01"):
    return srs.fatura(TENANT, {"id": PLANT, "name": "Sentetik GES", "tz": TZ, "capacity_kwp": 1000.0, "params_json": {}}, ay)


@pytest.mark.parametrize("bos", [None, float("nan"), np.nan])
def test_fatura_on_hesapli_ayda_tutar_bossa_rapor_uretilir_ve_tutar_uydurulmaz(fatura_ortami, bos):
    fatura_ortami["aylar"] = [{"ay": "2027-01", "pvquant_tl": bos, "on_hesap": True, "on_hesap_etiket": ETIKET, "on_hesap_saat": 48}]
    f = _fatura(fatura_ortami)                                                    # düzeltmeden önce: TypeError (float(None)) → uçta 500
    bolum = dict(f.bolumler)
    assert ETIKET in bolum, "ön hesap bölümü yazılmadı"
    metin = bolum[ETIKET]
    assert "tutar hesaplanamadı" in metin and "KATILMADI" in metin and oh.NOT_KULLANIM in metin
    assert "None" not in metin and "nan" not in metin.lower() and "0 TL" not in metin   # boş değer 0'a ya da ham metne dönmez
    assert "Dengesizlik (−)" not in set(bolum["Kalemler"]["Kalem"])                  # ön hesap kalemlere girmez (K-1)


def test_fatura_on_hesapli_ayda_tutar_varsa_eskisi_gibi_yazilir(fatura_ortami):
    fatura_ortami["aylar"] = [{"ay": "2027-01", "pvquant_tl": 4321.0, "on_hesap": True, "on_hesap_etiket": ETIKET, "on_hesap_saat": 48}]
    metin = dict(_fatura(fatura_ortami).bolumler)[ETIKET]
    assert srs._tl(4321.0) in metin and "tutar hesaplanamadı" not in metin and "KATILMADI" in metin


def test_fatura_on_hesapsiz_ayda_bolum_yok_ve_kalem_eskisi_gibi(fatura_ortami):
    fatura_ortami["aylar"] = [{"ay": "2027-01", "pvquant_tl": 1234.0}]              # işaret yok (ör. teyit sonrası): kalem faturaya girer
    bolum = dict(_fatura(fatura_ortami).bolumler)
    assert ETIKET not in bolum and "Dengesizlik (−)" in set(bolum["Kalemler"]["Kalem"])
    fatura_ortami["aylar"] = [{"ay": "2027-01", "pvquant_tl": None}]                # işaretsiz ve boş: tabandaki davranış (kalem yok, hata yok)
    bolum = dict(_fatura(fatura_ortami).bolumler)
    assert ETIKET not in bolum and "Dengesizlik (−)" not in set(bolum["Kalemler"]["Kalem"])


# ---- 2. gelecek günlerin riski: gün satırı anahtarı `tarih` -------------------------------------------------------------------
@pytest.fixture()
def risk_ortami(monkeypatch):
    """Okuma uçları ikame edilir; `risk` ve `_risk_hesap` gerçektir (tests/test_t46_a_yarinin_riski.py kalıbı)."""
    ayar = {"tahmin": pd.DataFrame()}
    monkeypatch.setattr(bd, "tahmin_oku", lambda _t, _p, _a, _b: (ayar["tahmin"], pd.DataFrame()))
    monkeypatch.setattr(piyasa_service, "fiyatlar", lambda idx, itibariyle=None: pd.DataFrame({"ptf": 2500.0, "smf": np.nan, "yon": None, "kaynak": "senaryo"}, index=idx))
    monkeypatch.setattr(ds, "bildirilen_serisi", lambda _t, _p, _pj=None, _gun=90: pd.Series(dtype=float))
    monkeypatch.setattr(ds, "_ariza", lambda *_a, **_k: 0)
    monkeypatch.setattr(ds, "saatlik_pv", lambda *_a, **_k: None)
    monkeypatch.setattr(frs, "kapsama_kapisi", lambda *_a, **_k: {"gecti": False, "durum": "dogrulanmadi", "neden": "sentetik", "picp80": 55.0, "n_gun": 30, "pencere_gun": 45})
    return ayar


def _risk(bugun: date, gun: int = 3) -> dict:
    santral = {"id": PLANT, "name": "Sentetik GES", "tz": TZ, "capacity_kwp": 2000.0, "params_json": {"segment": "lisansli_serbest"}}
    r = frs.risk(TENANT, santral, gun_ileri=gun, bugun=bugun, simdi=datetime(bugun.year, bugun.month, bugun.day, 10, 0, tzinfo=ZoneInfo(TZ)))
    json.dumps(r, allow_nan=False)
    return r


def _kosu(bugun: date, gun: int) -> pd.DataFrame:
    bas = pd.Timestamp(bugun, tz=TZ) + pd.Timedelta(days=1)
    idx = pd.date_range(bas.tz_convert("UTC"), (bas + pd.Timedelta(days=gun)).tz_convert("UTC"), freq="h", inclusive="left")
    return pd.DataFrame({"ts_utc": idx, "run_id": "r1", "run_at": idx[0] - pd.Timedelta(hours=10), "p50_kw": 500.0, "p10_kw": 250.0, "p90_kw": 750.0,
                         "model": "barhdadi_bennis", "meteo_source": "acik-nwp", "etiket": "yayin"})


def test_risk_gercek_ciktida_2027_gun_satirlari_isaretlenir(risk_ortami):
    risk_ortami["tahmin"] = _kosu(date(2026, 12, 30), 3)
    r = _risk(date(2026, 12, 30))                                                  # ufuk: 31.12.2026, 01.01.2027, 02.01.2027
    g = r["gunler"]
    assert [x["tarih"] for x in g] == ["2026-12-31", "2027-01-01", "2027-01-02"] and all("gun" not in x for x in g)   # gerçek anahtar `tarih`
    assert "on_hesap" not in g[0] and "on_hesap_etiket" not in g[0]                 # 2026 günü işaretsiz
    assert g[1].get("on_hesap") is True and g[1].get("on_hesap_etiket") == ETIKET   # düzeltmeden önce: işaret YOK (`gun` aranıyordu)
    assert g[2].get("on_hesap") is True and g[2].get("on_hesap_etiket") == ETIKET
    d = r["on_hesap"]
    assert d["durum"] == "on_hesap" and d["kesin_kullanim"] is False and d["donem"] == {"bas": "2027-01-01", "bit": "2027-01-02"}
    assert any(ETIKET in n for n in r["notlar"])


def test_risk_2026_ufkunda_cikti_isaretsiz(risk_ortami):
    risk_ortami["tahmin"] = _kosu(date(2026, 12, 20), 3)
    r = _risk(date(2026, 12, 20))
    assert "on_hesap" not in r and all("on_hesap" not in x for x in r["gunler"]) and [x["tarih"] for x in r["gunler"]] == ["2026-12-21", "2026-12-22", "2026-12-23"]


@pytest.mark.parametrize("bugun,gun", [(date(2026, 12, 28), 3), (date(2026, 12, 29), 2), (date(2026, 12, 30), 1)])
def test_risk_ufku_31_aralikta_biten_cikti_isaretlenmez(risk_ortami, bugun, gun):
    """`ufuk.bit` hariç uçtur: son günü 31.12.2026 olan ufuk 2027 teslim günü İÇERMEZ. Düzeltmeden önce bitişe bir gün ekleniyor, bu çıktılar da işaretleniyordu."""
    risk_ortami["tahmin"] = _kosu(bugun, gun)
    r = _risk(bugun, gun)
    assert r["ufuk"]["bit"] == "2027-01-01" and r["gunler"][-1]["tarih"] == "2026-12-31" and len(r["gunler"]) == gun
    assert "on_hesap" not in r and all("on_hesap" not in x for x in r["gunler"]) and not any(ETIKET in n for n in r["notlar"])


def test_risk_ufku_tumuyle_2027_ise_donem_ufkun_kendisidir(risk_ortami):
    risk_ortami["tahmin"] = _kosu(date(2027, 1, 4), 2)
    r = _risk(date(2027, 1, 4), 2)                                                 # ufuk: 05.01 ve 06.01.2027 (bit 07.01 hariç)
    assert r["on_hesap"]["donem"] == {"bas": "2027-01-05", "bit": "2027-01-06"} and [x.get("on_hesap") for x in r["gunler"]] == [True, True]


def test_k1_isaretle_iki_anahtari_da_okur_ve_bozuk_satirda_durmaz():
    ham = {"ufuk": {"bas": "2026-12-31", "bit": "2027-01-03", "gun": 3},
           "gunler": [{"tarih": "2026-12-31"}, {"tarih": "2027-01-01"}, {"gun": "2027-01-02"}, {"tarih": None, "gun": None}, {"tarih": "bozuk"}, {}]}
    o = frs._k1_isaretle(ham)
    assert [bool(x.get("on_hesap")) for x in o["gunler"]] == [False, True, True, False, False, False]
    assert o["gunler"][1]["on_hesap_etiket"] == ETIKET and o["gunler"][2]["on_hesap_etiket"] == ETIKET
    # yazan ve okuyan taraf aynı anahtarı kullanır: `_risk_hesap` gün satırını `tarih` ile kurar, `_k1_isaretle` önce onu okur
    assert '"tarih": g.isoformat()' in inspect.getsource(frs._risk_hesap) and 'g.get("tarih")' in inspect.getsource(frs._k1_isaretle)


# ---- 3. saatlik detay kıyası: 2027 ayında ön hesap durumu ---------------------------------------------------------------------
@pytest.fixture()
def kiyas_ortami(monkeypatch):
    """`oku` (yüklenen saatlik detay) ve `_pv_df` (PVQuant dökümü) ikame edilir; `kiyas` gerçektir. Her ay için 48 ortak saat üretilir."""
    def _idx(donem: date) -> pd.DatetimeIndex:
        return pd.DatetimeIndex(pd.date_range(pd.Timestamp(donem.replace(day=2), tz=TZ), periods=48, freq="h").tz_convert("UTC"), name="ts_utc")

    def _oku(_t, _p, donem):
        df = pd.DataFrame(np.nan, index=_idx(donem), columns=sd.ALANLAR)
        df["ptf"] = 2000.0; df["smf"] = 2100.0; df["uevm_mwh"] = 2.0; df["budup_mwh"] = 1.8; df["edt_poz_tl"] = 0.0; df["edt_neg_tl"] = 380.0; df["kupst_tl"] = 12.5
        return df, [{"kaynak_ekran": "detay", "saat": 48}]

    def _pv(_t, _plant, donem, _bugun, _uretim):
        x = pd.DataFrame({"program_mwh": 1.8, "program_kaynak": "bildirilen", "gerceklesen_mwh": 2.0, "sapma_mwh": 0.2, "yon": "fazla", "ptf_tl_mwh": 2000.0, "smf_tl_mwh": 2100.0,
                          "edt_borc_tl": 380.0, "edt_alacak_tl": 0.0, "kupst_tl": 12.5, "durum": "ok"}, index=_idx(donem))
        x.attrs["uretim"] = "scada"
        return x

    monkeypatch.setattr(sd, "oku", _oku)
    monkeypatch.setattr(sd, "_pv_df", _pv)


@pytest.mark.parametrize("donem,bas,bit", [(date(2027, 1, 1), "2027-01-01", "2027-01-31"), (date(2027, 2, 15), "2027-02-01", "2027-02-28"),
                                           (date(2027, 12, 31), "2027-12-01", "2027-12-31"), (date(2028, 2, 1), "2028-02-01", "2028-02-29")])
def test_kiyas_2027_ayinda_on_hesap_durumu_ve_ay_sonu(kiyas_ortami, donem, bas, bit):
    k = sd.kiyas(TENANT, {"id": PLANT, "params_json": {}}, donem, bugun=date(2028, 3, 1))
    assert k["ortak_saat"] == 48 and k["toplam"]["edt_net_pvquant_tl"] == -48 * 380.0   # tutarlar değişmez (yalnız işaret)
    d = k["on_hesap"]
    assert d["durum"] == "on_hesap" and d["kod"] == "edt_2027_teyitsiz" and d["etiket"] == ETIKET and d["kesin_kullanim"] is False
    assert d["donem"] == {"bas": bas, "bit": bit} and d["saat"] == 48               # ay sonu: bir sonraki ayın ilk gününden bir gün önce (28, 29, 31 günlük aylar)
    assert k["not"].startswith(sd.NOT) and k["not"].endswith(oh.NOT_GOSTERIM)
    json.dumps(k, allow_nan=False)


def test_kiyas_2026_ayinda_on_hesap_anahtari_ve_notu_yok(kiyas_ortami):
    k = sd.kiyas(TENANT, {"id": PLANT, "params_json": {}}, date(2026, 12, 1), bugun=date(2027, 1, 5))
    assert k["ortak_saat"] == 48 and "on_hesap" not in k and k["not"] == sd.NOT


# ---- 4a. saklanmış önizleme: uyarı alanı olmasa da engelleme EAK kaynağından denetlenir -----------------------------------------
@pytest.fixture()
def istemci(monkeypatch):
    monkeypatch.delenv(AYAR_ENGEL, raising=False); monkeypatch.delenv(AYAR_AC, raising=False)
    api_main.app.dependency_overrides[gecerli_kullanici] = lambda: {"sub": "u", "tenant_id": "t", "role": "editor", "exp": 0}
    yield TestClient(api_main.app)
    api_main.app.dependency_overrides.clear()


def _saklanan(kaynak: str | None) -> dict:
    """T2 öncesi sürümün sakladığı önizleme: `eak_kaynak_uyarisi` alanı YOK; EAK bilgisi var (ya da hiç yok)."""
    g = {"gun": "2026-12-20", "kantil": "p50", "uyarilar": [], "satirlar": []}
    if kaynak is not None:
        g["eak"] = {"eak_mw": 12.0, "kaynak": kaynak}
    return g


@pytest.mark.parametrize("kaynak,acikken", [("kurulu_guc", 422), ("kurulu_guc+olay", 422), ("eak_alani", 200), ("ac_tavani", 200), ("gecici", 200), (None, 200)])
def test_api_uyari_alani_olmayan_saklanmis_onizleme_engelleme_acikken(istemci, monkeypatch, kaynak, acikken):
    monkeypatch.setattr(api_main.yanit_onbellegi, "getir", lambda *a, **k: _saklanan(kaynak))
    yol = f"/v1/plants/{PLANT}/kgup?gun=2026-12-20&fmt=json"
    y = istemci.get(yol)
    assert y.status_code == 200 and "teslim" in y.json()                           # ayar kapalı (varsayılan): saklanan gövde eskisi gibi döner
    monkeypatch.setenv(AYAR_ENGEL, "1")
    y = istemci.get(yol)                                                           # düzeltmeden önce: uyarı alanı yoksa denetim atlanıyor, 200 dönüyordu
    assert y.status_code == acikken, (kaynak, y.status_code)
    if acikken == 422:
        assert y.json()["detail"].startswith("EAK kaynağı eksik: 20.12.2026")


# ---- 4b. AC esası açıkken esas güç kurulu DC gücü aşmaz -------------------------------------------------------------------------
GUN = date(2026, 12, 20)
P = pd.Series([0.0] * 7 + [1, 3, 5, 6, 7, 8, 7, 6, 5, 3, 1] + [0.0] * 6, index=pd.date_range(pd.Timestamp("2026-12-20", tz=TZ), periods=24, freq="h"))


@pytest.fixture()
def kgup_kaynagi(monkeypatch):
    from pvquant.services import olay_service
    monkeypatch.delenv(AYAR_AC, raising=False); monkeypatch.delenv(AYAR_ENGEL, raising=False)
    df = pd.DataFrame({"ts_utc": P.index.tz_convert("UTC"), "kw": P.values * 1000.0})
    monkeypatch.setattr(kgup_service, "kaynak_kosu_df", lambda t, p, g, k="p50", tum_kantiller=False: (df, {"run_id": "r1"}))
    monkeypatch.setattr(olay_service, "saatlik_etki", lambda t, pl, g: {"saatler": {}, "taban_kw": 0.0})


def _plant(ac_kw):
    return {"id": PLANT, "capacity_kwp": 12000.0, "ac_limit_kw": ac_kw, "uevcb": "SENTETIK-A", "params_json": {"segment": "lisansli_serbest", "eak_kw": 10000}}


# 01.01.2027: bu sentetik santralde konum yok → EAK gece kuralı geri düşümde (EAK 24 saate yazılır) ve uyarı listesinin sonuna bunu söyleyen satır girer
KONUM_YOK = kgup_service.kg.EAK_GECE_KONUM_YOK_NOTU


def test_ac_esasi_acikken_ac_dc_den_buyukse_esas_guc_dc_ve_neden_gorunur(kgup_kaynagi, monkeypatch):
    kapali = kgup_service.uret("t", _plant(15000.0), GUN)
    assert kapali["eak_esas_guc"] == {"mw": 12.0, "kaynak": "dc_kurulu_guc", "ac_esasi": False} and kapali["uyarilar"] == [KONUM_YOK]
    monkeypatch.setenv(AYAR_AC, "1")
    acik = kgup_service.uret("t", _plant(15000.0), GUN)                             # düzeltmeden önce: esas güç 15 MW (kurulu DC 12 MW'ın üstünde)
    assert acik["eak_esas_guc"] == {"mw": 12.0, "kaynak": "dc_kurulu_guc", "ac_esasi": True}
    assert acik["eak_csv"] == kapali["eak_csv"] and acik["csv"] == kapali["csv"]    # AC > DC iken karar açık olsa da dosyalar kapalı durumla aynı
    assert acik["uyarilar"] == ["AC sınırı (15 MW) kurulu DC gücün (12 MW) üstünde; EAK dosyasındaki eksik kapasite kurulu DC güce göre hesaplandı (kapasite kaynağı DC güç).", KONUM_YOK]


@pytest.mark.parametrize("ac_kw,mw,kaynak", [(12000.0, 12.0, "ac_tavani"), (10000.0, 10.0, "ac_tavani"), (11999.0, 11.999, "ac_tavani")])
def test_ac_esasi_acikken_ac_dc_yi_asmiyorsa_davranis_ayni(kgup_kaynagi, monkeypatch, ac_kw, mw, kaynak):
    monkeypatch.setenv(AYAR_AC, "1")
    r = kgup_service.uret("t", _plant(ac_kw), GUN)
    assert r["eak_esas_guc"] == {"mw": mw, "kaynak": kaynak, "ac_esasi": True} and r["uyarilar"] == [KONUM_YOK]


def test_ac_esasi_acikken_ac_tanimsizsa_tabandaki_not(kgup_kaynagi, monkeypatch):
    monkeypatch.setenv(AYAR_AC, "1")
    r = kgup_service.uret("t", _plant(None), GUN)
    assert r["eak_esas_guc"] == {"mw": 12.0, "kaynak": "dc_kurulu_guc", "ac_esasi": True}
    assert r["uyarilar"] == ["AC sınırı tanımlı değil; EAK dosyasındaki eksik kapasite kurulu DC güce göre hesaplandı (kapasite kaynağı DC güç).", KONUM_YOK]
