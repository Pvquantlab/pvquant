"""T5-I (DB + HTTP) — Mod C yönetim ekranının uçları: gerçek TimescaleDB, gerçek RLS (bağlantı rolü pvq_api), uygulamanın kendi test istemcisi.
İki SENTETİK kuruluş; kullanıcılar sentetik oturum kimlikleridir (kullanıcı oluşturma / rol yükseltme yok). Ağ yok (fiyat kaynağı sabitlenir).

K1: 30 tamamlanmış günün hepsinde A/B/C gölge tahmini + ölçüm, etkin kalibrasyon, etkin model, açık santral onayı.
K2: aynı ADLI ayrı santral; 29 gün (bir günün ölçümü yok), model/onay/kalibrasyon yok.
Sınananlar: yetki (yönetici ↔ editör / izleyici / görüntüleme oturumu / oturumsuz), kuruluş sınırı (404, sızıntı yok), yazma ucu yokluğu,
okumanın hiçbir tabloyu değiştirmemesi, 29/30 gün sınırı, yinelenen gün, genel anahtar kapalı/açık, B'ye dönüş provası, gizli alan sızıntısı."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t5_db_yardimci import iki_kurulus, kosu_yaz, olcum_yaz, tablo_parmak_izi  # noqa: E402, F401 — fixture

import apps.api.main as api_main  # noqa: E402
from apps.api.deps import gecerli_kullanici  # noqa: E402
from pvquant.db import bakim_baglami  # noqa: E402
from pvquant.services import mod_c_bekcisi as mb  # noqa: E402
from pvquant.services import piyasa_service  # noqa: E402

TZ = "Europe/Istanbul"
CARPAN = {"A": 1.20, "B": 1.10, "C": 1.04}
SHA16 = "5a5a5a5a5a5a5a5a"
GIZLI_YOL = "/srv/pvquant/gizli-artefakt/t5i-model.pkl"
ONAYLAYAN, GEREKCE = "t5i-gizli-onaylayan", "t5i-gizli-ic-not"
UCLAR = ("yonetim", "on-kontrol", "donus-provasi")
PARMAK_TABLOLARI = ("calibrations", "ml_models", "mod_c_aktivasyon", "konformal_ayar", "forecast_runs", "forecast_values", "scada_hourly", "jobs_log")


def _fiyat(index, *a, **k) -> pd.DataFrame:
    idx = pd.DatetimeIndex(index)
    cift = idx.hour % 2 == 0
    return pd.DataFrame({"ptf": 3000.0, "smf": np.where(cift, 3500.0, 2500.0), "yon": np.where(cift, "acik", "fazla"), "kaynak": "epias"}, index=idx)


class _Ayar:
    """Yalnız TEST içinde ayar nesnesi (ortam / .env / gerçek bayrak değişmez)."""
    def __init__(self, musteri="kapali", golge="kapali"):
        self.mod_c_musteri, self.mod_c_golge, self.mod_c_onayli_artefakt, self.golge_santraller = musteri, golge, "", ""


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    monkeypatch.setattr(piyasa_service, "fiyatlar", _fiyat)
    yield
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)


class _Oturum:
    def __init__(self, tid, rol, temsil=False):
        self.claims = {"sub": str(uuid.uuid4()), "tenant_id": tid, "role": rol, "exp": 0, **({"temsil": True} if temsil else {})}
        self.c = TestClient(api_main.app)

    def _kur(self):
        api_main.app.dependency_overrides[gecerli_kullanici] = lambda: self.claims

    def get(self, pid, uc="yonetim"):
        self._kur()
        return self.c.get(f"/v1/plants/{pid}/mod-c/{uc}")

    def istek(self, yontem, pid, uc):
        self._kur()
        return self.c.request(yontem, f"/v1/plants/{pid}/mod-c/{uc}", json={"durum": "acik"})


def _gunler(n_geri: int = 33) -> list[pd.Timestamp]:
    """Yerel gün başlangıçları: bugün dahil geriye doğru (pencere kenarı test sırasında gece yarısını geçse de veri yeter)."""
    bugun = pd.Timestamp.now(tz=TZ).normalize()
    return [bugun - pd.Timedelta(days=i) for i in range(n_geri, -1, -1)]


def _profil(gun: pd.Timestamp) -> pd.Series:
    idx = pd.date_range(gun, periods=24, freq="h").tz_convert("UTC")
    h = idx.tz_convert(TZ).hour.values
    return pd.Series(np.round(700.0 * np.clip(np.sin((h - 6) / 12 * np.pi), 0, None), 1), index=idx)


def _kosular(gunler, modlar="ABC", ek: float = 0.0, sonek: str = "") -> pd.DataFrame:
    """Her teslim günü için iki döngü: bir gün önce 06:00 UTC (program kesiminden önce → finansal kıyas) ve 21:00 UTC (0–24 saat kovası).
    Mod C aralığı her altıncı gündüz saatinde gerçekleşeni dışarıda bırakır (kapsama %80 civarı); A ve B aralıkları dar/geniş sabittir."""
    out = []
    for g in gunler:
        p = _profil(g)
        p = p[p > 0]
        sira = np.arange(len(p))
        for ad, saat, dongu in (("erken", 6, 0), ("gece", 21, 18)):
            onceki = (g - pd.Timedelta(days=1)).tz_convert("UTC").normalize()
            if g.tz_convert("UTC").normalize() != onceki:      # yerel gün başı UTC'de bir önceki takvim günüdür (UTC+3): 21:00 UTC = yerel 00:00
                onceki = g.tz_convert("UTC").normalize()
            run_at, nwp = onceki + pd.Timedelta(hours=saat) - (pd.Timedelta(days=1) if ad == "erken" and saat > 12 else pd.Timedelta(0)), onceki + pd.Timedelta(hours=dongu)
            for m in modlar:
                p50 = p.values * CARPAN[m] + ek
                yari = {"A": 0.05, "B": 0.25, "C": 0.10}[m] * p.values
                if m == "C":
                    yari = np.where(sira % 6 == 0, 0.01 * p.values, yari)      # 0,04·p hata > 0,01·p → o saat aralık dışında (11 gündüz saatinin 2'si)
                out.append(pd.DataFrame({"ts_utc": p.index, "run_at": run_at, "run_id": f"{g.date()}-{ad}-{m}{sonek}", "mode": m, "etiket": "golge",
                                         "model": "hybrid_residual" if m == "C" else "barhdadi_bennis", "meteo_source": "acik-nwp", "nwp_kosu_zamani": nwp,
                                         "geri_dusus": None, "p50_kw": p50, "p10_kw": p50 - yari, "p90_kw": p50 + yari}))
    return pd.concat(out, ignore_index=True)


def _yayin(gun: pd.Timestamp, dusus: str | None) -> pd.DataFrame:
    """Müşteriye sunulan (yayın kanalı) son koşu: Mod B, isteğe bağlı geri dönüş gerekçesiyle."""
    p = _profil(gun)
    simdi = pd.Timestamp.now(tz="UTC").floor("h") - pd.Timedelta(hours=2)
    return pd.DataFrame({"ts_utc": p.index, "run_at": simdi, "run_id": "yayin-B", "mode": "B", "etiket": "yayin", "model": "barhdadi_bennis", "meteo_source": "acik-nwp",
                         "nwp_kosu_zamani": simdi - pd.Timedelta(hours=3), "geri_dusus": dusus, "p50_kw": p.values * 1.1, "p10_kw": p.values * 0.9, "p90_kw": p.values * 1.3})


def _olcum(tid, pid, gunler, atla=()):
    simdi = pd.Timestamp.now(tz="UTC")
    s = pd.concat([_profil(g) for g in gunler if g.date().isoformat() not in atla])
    olcum_yaz(tid, pid, s[s.index <= simdi])


def _model_ve_onay(tid, pid, *, bagli=True, onay="acik", yas_gun=0) -> str:
    """Etkin kalibrasyon + etkin model kaydı (+ onay). Yalnız test kurulumu; bakım bağlamı. Kalibrasyon kimliğini döner."""
    with bakim_baglami() as s:
        cid = str(s.execute(text("INSERT INTO calibrations(tenant_id, plant_id, mode, params_json, active) VALUES(:t, :p, 'B', '{\"eta_bos\": 0.85}', true) RETURNING id"),
                            {"t": tid, "p": pid}).scalar())
        bag = cid if bagli else str(uuid.uuid4())
        mid = str(s.execute(text(
            "INSERT INTO ml_models(tenant_id, plant_id, artifact_path, training_report_json, active, artefakt_sha16, artefakt_sha256, surum, onay_durumu, holdout_json, created_at) "
            "VALUES(:t, :p, :y, CAST(:r AS jsonb), true, :s16, :s256, 3, 'sampiyon', CAST(:h AS jsonb), now() - make_interval(days => :g)) RETURNING id"),
            {"t": tid, "p": pid, "y": GIZLI_YOL, "r": json.dumps({"kalibrasyon_baglami": {"kalibrasyon_id": bag}, "ham_dokum": "t5i-gizli-egitim-raporu"}),
             "s16": SHA16, "s256": SHA16 * 4, "h": json.dumps({"ham_dokum": "t5i-gizli-holdout"}), "g": int(yas_gun)}).scalar())
        if onay:
            s.execute(text("INSERT INTO mod_c_aktivasyon(tenant_id, plant_id, ml_model_id, artefakt_sha16, durum, onaylayan, gerekce) VALUES(:t, :p, :m, :s, :d, :o, :g)"),
                      {"t": tid, "p": pid, "m": mid, "s": SHA16, "d": onay, "o": ONAYLAYAN, "g": GEREKCE})
    return cid


def _kur(k, *, k1_model=True):
    (t1, p1), (t2, p2) = k["K1"], k["K2"]
    gunler = _gunler()
    kosu_yaz(t1, p1["id"], _kosular(gunler))
    kosu_yaz(t1, p1["id"], _yayin(gunler[-1], mb.GERI_DUSUS_KAPALI))
    _olcum(t1, p1["id"], gunler)
    if k1_model:
        _model_ve_onay(t1, p1["id"])
    eksik = (gunler[-1] - pd.Timedelta(days=12)).date().isoformat()        # pencerenin ortasında bir gün: K2'de ölçümü yok
    kosu_yaz(t2, p2["id"], _kosular(gunler))
    _olcum(t2, p2["id"], gunler, atla=(eksik,))
    return t1, p1, t2, p2, eksik


def _adim(d, kod):
    return next(a for a in d["on_kontrol"]["adimlar"] if a["kod"] == kod)


# ---- yetki ve kuruluş sınırı ----------------------------------------------------------------------------------------------------------------
def test_yalniz_yonetici_gorur_ve_baska_kurulusun_santrali_yok_gibidir(iki_kurulus):   # noqa: F811
    t1, p1, t2, p2, _ = _kur(iki_kurulus)
    yon1, yon2 = _Oturum(t1, "admin"), _Oturum(t2, "admin")
    for uc in UCLAR:
        assert yon1.get(p1["id"], uc).status_code == 200 and yon2.get(p2["id"], uc).status_code == 200
        for rol in ("editor", "viewer"):
            r = _Oturum(t1, rol).get(p1["id"], uc)
            assert r.status_code == 403 and set(r.json()) == {"detail"}, (rol, uc)
        r = _Oturum(t1, "admin", temsil=True).get(p1["id"], uc)                     # görüntüleme (temsil) oturumu yönetici rolünde olsa da kapalı
        assert r.status_code == 403
        # kuruluş sınırı: iki yönde de 404; yanıtta öbür kuruluşun santral kimliği, adı ya da sayısı yok
        for ot, pid, yabanci in ((yon1, p2["id"], t2), (yon2, p1["id"], t1)):
            r = ot.get(pid, uc)
            assert r.status_code == 404 and r.json() == {"detail": "santral bulunamadı"} and yabanci not in r.text
        assert yon1.get(str(uuid.uuid4()), uc).status_code == 404                    # hiç olmayan santral ile yabancı santral AYNI yanıt
        assert yon1.get("santral-degil", uc).status_code == 422
    # yetkisiz görünümde veri yok: 403 gövdesi yalnız neden metni
    r = _Oturum(t1, "viewer").get(p1["id"])
    assert "kanit" not in r.text and p1["id"] not in r.text and "gecerli_gun" not in r.text
    # oturumsuz istek (kimlik bağımlılığı gerçek): 401/403, veri yok
    api_main.app.dependency_overrides.pop(gecerli_kullanici, None)
    r = TestClient(api_main.app).get(f"/v1/plants/{p1['id']}/mod-c/yonetim")
    assert r.status_code in (401, 403, 422) and "kanit" not in r.text and p1["id"] not in r.text
    # iki kuruluşun yanıtı yalnız kendi kaydından: aynı adlı santral, ayrı kimlik, ayrı sayılar
    d1, d2 = yon1.get(p1["id"]).json(), yon2.get(p2["id"]).json()
    assert d1["santral"]["id"] == p1["id"] and d2["santral"]["id"] == p2["id"]
    assert p2["id"] not in json.dumps(d1) and p1["id"] not in json.dumps(d2) and t2 not in json.dumps(d1) and t1 not in json.dumps(d2)
    assert d1["model"]["var"] is True and d2["model"]["var"] is False


def test_yazma_ucu_yok_ve_okuma_hicbir_kaydi_degistirmez(iki_kurulus):   # noqa: F811
    t1, p1, t2, p2, _ = _kur(iki_kurulus)
    from apps.api.mod_c_yonetim import mod_c_yonetim as yonlendirici
    assert len(yonlendirici.routes) == 3 and all(set(r.methods) <= {"GET", "HEAD"} for r in yonlendirici.routes), "Mod C yönetim uçları yalnız okuma olmalı"
    sema = {yol: set(v) for yol, v in api_main.app.openapi()["paths"].items() if "mod-c" in yol}          # uygulamanın TÜM yüzeyi: mod-c altında yazma yöntemi yok
    assert sema == {f"/v1/plants/{{plant_id}}/mod-c/{uc}": {"get"} for uc in UCLAR}
    yon = _Oturum(t1, "admin")
    once1, once2 = tablo_parmak_izi(t1, PARMAK_TABLOLARI), tablo_parmak_izi(t2, PARMAK_TABLOLARI)
    for uc in UCLAR:
        for yontem in ("POST", "PUT", "PATCH", "DELETE"):
            assert yon.istek(yontem, p1["id"], uc).status_code == 405, (yontem, uc)
        assert yon.get(p1["id"], uc).status_code == 200
    for yol in ("mod-c/aktivasyon", "mod-c/onay", "mod-c/bayrak", "mod-c"):
        yon._kur()
        assert yon.c.post(f"/v1/plants/{p1['id']}/{yol}", json={"durum": "acik"}).status_code in (404, 405)
    assert tablo_parmak_izi(t1, PARMAK_TABLOLARI) == once1 and tablo_parmak_izi(t2, PARMAK_TABLOLARI) == once2, "okuma hiçbir tabloyu değiştirmemeli"
    with bakim_baglami() as s:
        assert s.execute(text("SELECT count(*) FROM denetim_izi WHERE tenant_id IN (:a, :b)"), {"a": t1, "b": t2}).scalar() == 0


# ---- 30 gün tam / 29 gün eksik --------------------------------------------------------------------------------------------------------------
def test_otuz_gun_tam_kanitta_on_kosullar_karsilanir_ama_izin_yoktur(iki_kurulus, monkeypatch):   # noqa: F811
    t1, p1, t2, p2, eksik = _kur(iki_kurulus)
    monkeypatch.setattr(mb, "get_settings", lambda: _Ayar(musteri="acik", golge="acik"))      # yalnız test süreci; ortam ve kayıt değişmez
    d = _Oturum(t1, "admin").get(p1["id"]).json()
    ok = d["on_kontrol"]
    assert d["kanit"]["gecerli_gun"] == 30 and d["kanit"]["eksik_gunler"] == [] and d["kanit"]["pencere"]["gun"] == 30 and d["kanit"]["uc_mod_var"] is True
    assert [a["durum"] for a in ok["adimlar"]] == ["gecti"] * 8 and ok["sonuc"] == "on_kosullar_tamam"
    assert ok["izin"] is False and d["aktivasyon"]["izin"] is False and d["aktivasyon"]["bu_ekrandan"] is False and d["salt_okunur"] is True
    assert d["bekci_on_hukmu"]["mod"] == "C" and d["sunulan"]["mod"] == "B"                    # ön hüküm ≠ fiilen sunulan
    assert d["sunulan"]["geri_donus"] == {"kod": mb.GERI_DUSUS_KAPALI, "metin": "Mod C genel anahtarı kapalı"} and d["geri_donus_gerekcesi"]["kod"] == mb.GERI_DUSUS_KAPALI
    # ölçümler: aynı ortak saat kümesinde üç mod; sayılar test verisinin çarpanlarından
    k = d["metrikler"]["kovalar"]["00-24"]
    assert k["durum"] == "var" and k["gun"] == 30
    for m, c in CARPAN.items():
        assert k["mod"][m]["wmape_pct"] == pytest.approx((c - 1) * 100, abs=0.05) and k["mod"][m]["sapma_pct"] == pytest.approx((c - 1) * 100, abs=0.05)
    assert k["bant"]["mod"]["A"]["picp80_pct"] == pytest.approx(0.0) and k["bant"]["mod"]["B"]["picp80_pct"] == pytest.approx(100.0)
    assert 75.0 <= k["bant"]["mod"]["C"]["picp80_pct"] <= 85.0
    # finansal fark: aynı saatlerde üç modelin maliyeti; hatası küçük olan ucuz (C < B < A)
    f = d["maliyet"]
    assert f["durum"] == "var" and f["gun"] >= 29 and f["mod_tl"]["C"] < f["mod_tl"]["B"] < f["mod_tl"]["A"]
    assert f["fark_tl"]["B-C"] == pytest.approx(f["mod_tl"]["B"] - f["mod_tl"]["C"]) and f["fark_tl"]["B-A"] < 0 < f["fark_tl"]["B-C"]   # T5-Ek2: B − aday
    assert d["model"]["etkin"] is True and d["model"]["guncel"] is True and d["model"]["kimlik"] == SHA16[:8] and d["model"]["surum"] == 3
    assert d["kalibrasyon"] == {"etkin_var": True, "bag_uyumlu": True} and d["santral_onayi"]["durum"] == "acik" and d["santral_onayi"]["model_eslesiyor"] is True
    assert d["veri"]["son_olcum"] is not None and d["golge"]["durum"] == "var" and d["golge"]["modlar"] == ["A", "B", "C"]
    # gizli alanlar hiçbir derinlikte yok: dosya yolu, tam özet, onaylayan, gerekçe, ham dökümler
    ham = json.dumps(d, ensure_ascii=False)
    for yasak in (GIZLI_YOL, "gizli-artefakt", ".pkl", SHA16, ONAYLAYAN, GEREKCE, "t5i-gizli", "artifact_path", "training_report", "holdout", "Traceback"):
        assert yasak not in ham, yasak
    assert "Aktivasyon: bu ekrandan yapılamaz" in d["ozet_metni"] and "30 / 30" in d["ozet_metni"]
    # K2: 29 gün (bir günün ölçümü yok), model / onay / kalibrasyon yok → açık engeller; eksik gün başarı sayılmaz
    d2 = _Oturum(t2, "admin").get(p2["id"]).json()
    assert d2["kanit"]["gecerli_gun"] == 29 and d2["kanit"]["eksik_gunler"] == [eksik]
    assert _adim(d2, "kanit_gun")["durum"] == "kaldi" and _adim(d2, "kanit_gun")["deger"] == "29 / 30" and _adim(d2, "eksik_gozlem")["durum"] == "kaldi"
    assert _adim(d2, "metrik")["durum"] == "gecti"                                             # ölçüt iyi olsa da gün eksik → engel sürer
    assert {"kanit_gun", "eksik_gozlem", "model", "santral_onayi", "kalibrasyon_bagi"} <= set(d2["on_kontrol"]["kalan"]) and d2["on_kontrol"]["sonuc"] == "engel_var"
    assert d2["bekci_on_hukmu"]["mod"] == "B" and d2["sunulan"]["durum"] == "yok" and d2["sunulan"]["mod"] is None
    assert {e["kod"] for e in d2["engeller"]} == set(d2["on_kontrol"]["kalan"]) | set(d2["on_kontrol"]["bilinmeyen"])


def test_genel_anahtar_kapaliyken_her_sey_tamam_olsa_da_b_ve_on_kontrol_ucu(iki_kurulus):   # noqa: F811
    t1, p1, _t2, _p2, _ = _kur(iki_kurulus)
    yon = _Oturum(t1, "admin")
    r = yon.get(p1["id"], "on-kontrol")                                                        # varsayılan ayar: genel anahtar KAPALI
    assert r.headers.get("cache-control") == "no-store"
    d = r.json()
    assert set(d) == {"surum", "salt_okunur", "zaman", "santral", "on_kontrol", "engeller", "bekci_on_hukmu", "aktivasyon"}
    ok = d["on_kontrol"]
    assert ok["kalan"] == ["genel_anahtar"] and ok["sonuc"] == "engel_var" and ok["izin"] is False
    assert d["bekci_on_hukmu"]["mod"] == "B" and d["bekci_on_hukmu"]["geri_donus"]["kod"] == mb.GERI_DUSUS_KAPALI
    assert [e["kod"] for e in d["engeller"]] == ["genel_anahtar"] and "bu ekrandan değiştirilemez" in d["engeller"][0]["metin"]


def test_b_ye_donus_provasi_yazmadan_dort_yolu_gosterir(iki_kurulus, monkeypatch):   # noqa: F811
    t1, p1, _t2, _p2, _ = _kur(iki_kurulus)
    monkeypatch.setattr(mb, "get_settings", lambda: _Ayar(musteri="acik"))
    once = tablo_parmak_izi(t1, PARMAK_TABLOLARI)
    d = _Oturum(t1, "admin").get(p1["id"], "donus-provasi").json()
    pr = d["donus_provasi"]
    assert pr["prova"] is True and pr["yazma"] == "yok" and pr["simdiki_on_hukum"] == "C" and pr["simdi_sunulan"] == "B"
    assert [y["kod"] for y in pr["yollar"]] == ["santral_onayi_kapat", "genel_anahtar_kapat", "kalibrasyon_degisirse", "model_kaydi_yoksa"]
    assert pr["hepsi_b_ye_doner"] is True and all(y["sonuc_modu"] == "B" and y["geri_donus"]["metin"] for y in pr["yollar"])
    assert {y["kod"]: y["geri_donus"]["kod"] for y in pr["yollar"]} == {
        "santral_onayi_kapat": mb.GERI_DUSUS_SANTRAL_ONAYSIZ, "genel_anahtar_kapat": mb.GERI_DUSUS_KAPALI,
        "kalibrasyon_degisirse": mb.GERI_DUSUS_KALIBRASYON_UYUMSUZ, "model_kaydi_yoksa": mb.GERI_DUSUS_YOK}
    assert pr["b_hazir"]["durum"] is True and tablo_parmak_izi(t1, PARMAK_TABLOLARI) == once


# ---- yinelenen gün, eski model, yanlış bağ ---------------------------------------------------------------------------------------------------
def test_yinelenen_gun_bir_kez_sayilir_celiskili_kayit_engel_olur(iki_kurulus):   # noqa: F811
    t1, p1, _t2, _p2, _ = _kur(iki_kurulus)
    gunler = _gunler()
    kosu_yaz(t1, p1["id"], _kosular(gunler[-6:-3], sonek="-yine"))                             # aynı döngü, aynı değerler: yinelenen
    yon = _Oturum(t1, "admin")
    d = yon.get(p1["id"]).json()
    assert d["kanit"]["gecerli_gun"] == 30 and d["kanit"]["yinelenen"]["tekrar_grubu"] > 0 and d["kanit"]["yinelenen"]["celiskili_saat"] == 0
    assert _adim(d, "yinelenen_gun")["durum"] == "gecti"
    kosu_yaz(t1, p1["id"], _kosular(gunler[-9:-8], modlar="C", ek=35.0, sonek="-celiski"))     # aynı döngü, FARKLI değer: çelişkili → o gün C yok
    d = yon.get(p1["id"]).json()
    assert d["kanit"]["yinelenen"]["celiskili_saat"] > 0 and _adim(d, "yinelenen_gun")["durum"] == "kaldi"
    assert d["kanit"]["gecerli_gun"] == 29 and gunler[-9].date().isoformat() in d["kanit"]["eksik_gunler"]


def test_eski_model_ve_yanlis_kalibrasyon_bagi_engeldir(iki_kurulus, monkeypatch):   # noqa: F811
    (t1, p1), (t2, p2) = iki_kurulus["K1"], iki_kurulus["K2"]
    monkeypatch.setattr(mb, "get_settings", lambda: _Ayar(musteri="acik"))
    _model_ve_onay(t1, p1["id"], yas_gun=120)                                                  # 90 günden eski
    _model_ve_onay(t2, p2["id"], bagli=False, onay="kapali")                                   # model başka kalibrasyona bağlı; onay kapalı
    d1, d2 = _Oturum(t1, "admin").get(p1["id"]).json(), _Oturum(t2, "admin").get(p2["id"]).json()
    assert _adim(d1, "model")["durum"] == "kaldi" and d1["model"]["guncel"] is False and d1["model"]["yas_gun"] >= 120
    assert d1["kanit"]["gecerli_gun"] == 0 and _adim(d1, "kanit_gun")["durum"] == "kaldi" and _adim(d1, "metrik")["durum"] == "bilinmiyor"
    assert d1["metrikler"]["durum"] == "yok" and d1["maliyet"]["durum"] == "yok" and d1["golge"]["durum"] == "yok" and d1["veri"]["son_olcum"] is None
    assert _adim(d2, "kalibrasyon_bagi")["durum"] == "kaldi" and d2["kalibrasyon"] == {"etkin_var": True, "bag_uyumlu": False}
    assert _adim(d2, "santral_onayi")["durum"] == "kaldi" and d2["santral_onayi"]["durum"] == "kapali"
    assert d2["bekci_on_hukmu"]["mod"] == "B" and d2["on_kontrol"]["izin"] is False
