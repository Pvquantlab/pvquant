"""C7 (07.12.2026): Mod B / Mod C kalibrasyon akışı AYRIŞMASI — saf kurallar + izole test DB (RLS).
Hükümler: (1) Mod B kabul kapısı ÖNCE; geçerse kalibrasyon hibritten bağımsız ve önce yazılır, düşerse hiçbir kalibrasyon kaydı yok;
(2) hibrit aday SERVİS EDİLEN kalibrasyona bağlı eğitilir (η_BoS/BG sabit, yeniden uydurulmaz) — challenger reddedilse de şampiyon tabanı;
(3) C kapısı/champion-challenger eşikleri değişmez; uygun aday `active=false` + 'aday', bağ (kalibrasyon kimliği, η/BG, sha) değişmez kayıtta;
(4) terfi yalnız onay_yaz(acik): bağ ∧ sha ∧ durum yeniden doğrulanır; Mod B şampiyonu değişince eski artefakt OTOMATİK reddedilir
    (onay → ValueError, servis bekçisi → hibrit_kalibrasyon_uyumsuz); (5) servis kalibrasyonu yoksa fail-closed; (6) idempotent kayıt;
(7) Mod B kaydı hibrit eğitim/kayıt hatasından etkilenmez. Çekirdek denklemler, LightGBM ve eşikler DEĞİŞMEZ."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_c2_artefakt_yonetisimi import (  # noqa: F401
    _hibrit_sonuc,
    _Meteo,
    _Model,
    _scada_yaz,
    santral_c2,
)
from test_kosu_kunyesi_v2572 import _sentetik_meteo

from pvquant.db import tenant_baglami
from pvquant.pipeline.forecast import forecast_7day
from pvquant.services import calib_service as cs
from pvquant.services import forecast_service as fs
from pvquant.services import mod_c_aktivasyon_service as ms
from pvquant.services import mod_c_bekcisi as mb
from pvquant.services.plant_spec_service import plant_spec_kur


# ───────────────────────────────────────────── saf: bekçi bağı, aday farkındalığı, terfi denetimi
def test_kalibrasyon_bagi_ve_on_karar():
    assert mb.kalibrasyon_bagi_uyumlu("k1", "k1") and mb.kalibrasyon_bagi_uyumlu(None, None) and mb.kalibrasyon_bagi_uyumlu("x", None)   # denetim istenmedi
    assert not mb.kalibrasyon_bagi_uyumlu(None, "k1") and not mb.kalibrasyon_bagi_uyumlu("k0", "k1")                                   # bağ yok / şampiyon değişti
    akt = {"etkin": True, "onayli": frozenset()}
    onay = {"durum": "acik", "artefakt_sha16": "abc"}
    assert mb.on_karar(akt, "abc", onay, bagli_kalibrasyon_id="k1", aktif_kalibrasyon_id="k1") == ("C", None)
    assert mb.on_karar(akt, "abc", onay, bagli_kalibrasyon_id="k0", aktif_kalibrasyon_id="k1") == ("B", "hibrit_kalibrasyon_uyumsuz")
    assert mb.on_karar(akt, "abc", onay, bagli_kalibrasyon_id=None, aktif_kalibrasyon_id="k1") == ("B", "hibrit_kalibrasyon_uyumsuz")
    assert mb.on_karar({"etkin": False, "onayli": frozenset()}, "abc", onay, bagli_kalibrasyon_id="k0", aktif_kalibrasyon_id="k1") == ("B", "mod_c_kapali")


def test_bekci_aday_farkindaligi_ve_bag(tmp_path):
    yol = tmp_path / "hyb.pkl"
    yol.write_bytes(b"artefakt")
    sha = fs._artefakt_sha16(str(yol))
    yuklendi = []
    def _yukle(y):
        yuklendi.append(y)
        return object()
    acik = {"etkin": True, "onayli": frozenset()}
    # aktif artefakt yok, aday var: künye «santral onaysız» (artefakt yok DEĞİL); kesici kapalıysa «kapalı»; pickle hiç açılmaz
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k1", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, None, acik, yukle=_yukle, sha16=fs._artefakt_sha16, santral_onay=None, aday_var=True)
    assert (g.mode, g.geri_dusus) == ("B", "mod_c_santral_onaysiz")
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k1", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, None, {"etkin": False, "onayli": frozenset()}, yukle=_yukle, sha16=fs._artefakt_sha16, santral_onay=None, aday_var=True)
    assert (g.mode, g.geri_dusus) == ("B", "mod_c_kapali")
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k1", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, None, acik, yukle=_yukle, sha16=fs._artefakt_sha16, santral_onay=None, aday_var=False)
    assert (g.mode, g.geri_dusus) == ("B", "hibrit_artefakt_yok")                     # eski davranış korunur
    # onaylı artefakt ama bağ ≠ aktif kalibrasyon → uyumsuz, pickle açılmaz; bağ eşit → yüklenir
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k1", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, str(yol), acik, yukle=_yukle, sha16=fs._artefakt_sha16, santral_onay={"durum": "acik", "artefakt_sha16": sha},
                        bagli_kalibrasyon_id="k0", aktif_kalibrasyon_id="k1")
    assert (g.mode, g.geri_dusus, yuklendi) == ("B", "hibrit_kalibrasyon_uyumsuz", [])
    g = fs.TahminGirdisi(mode="C", kalibrasyon_id="k1", kalibrasyon_params={})
    mb.ml_artefakti_sec(g, str(yol), acik, yukle=_yukle, sha16=fs._artefakt_sha16, santral_onay={"durum": "acik", "artefakt_sha16": sha},
                        bagli_kalibrasyon_id="k1", aktif_kalibrasyon_id="k1")
    assert yuklendi == [str(yol)] and g.geri_dusus in (None, "hibrit_artefakt_uyumsuz")   # bağ geçti → yükleme/kod uyumu aşaması


def test_terfi_denetimi_saf(tmp_path):
    yol = tmp_path / "a.pkl"
    yol.write_bytes(b"xyz")
    sha256 = hashlib.sha256(b"xyz").hexdigest()
    m = {"artefakt_sha16": sha256[:16], "artefakt_sha256": sha256, "artifact_path": str(yol), "onay_durumu": "aday", "bagli_kalibrasyon_id": "k1"}
    assert ms.artefakt_uyum_denetimi(m, "k1") == (True, None)
    assert ms.artefakt_uyum_denetimi({**m, "onay_durumu": "reddedildi"}, "k1")[1].startswith("onay_durumu='reddedildi' terfi edilemez")
    assert "uyumsuz" in ms.artefakt_uyum_denetimi({**m, "bagli_kalibrasyon_id": "k0"}, "k1")[1]
    assert "uyumsuz" in ms.artefakt_uyum_denetimi({**m, "bagli_kalibrasyon_id": None}, "k1")[1]
    assert "fail-closed" in ms.artefakt_uyum_denetimi(m, None)[1]                                   # servis kalibrasyonu yok
    assert "sha256" in ms.artefakt_uyum_denetimi({**m, "artefakt_sha256": "0" * 64}, "k1")[1]        # dosya kayıtla uyuşmuyor
    assert "sha256" in ms.artefakt_uyum_denetimi({**m, "artifact_path": str(tmp_path / "yok.pkl")}, "k1")[1]
    assert "eski artefakt" in ms.artefakt_uyum_denetimi({**m, "artefakt_sha16": None}, "k1")[1]


def test_aylik_is_mesaji_artefakti_gosterir(monkeypatch):
    import apps.worker.main as w
    from pvquant.services import ingest_service
    monkeypatch.setattr(ingest_service, "veri_ozeti", lambda t, p: {"son_ts": None})
    monkeypatch.setattr(w.calib_service, "kalibrasyon_bayat_mi", lambda ts: (False, ""))
    art = {"ml_model_id": "m2", "onay_durumu": "aday", "surum": 2, "artefakt_sha16": "abcdef0123456789", "kalibrasyon_id": "11112222-0000", "kalibrasyon_kaynak": "sampiyon"}
    monkeypatch.setattr(w.calib_service, "kalibre_et", lambda t, p, hibrit=True: {"mode": "atlandi", "kapi": "challenger holdout %25.3 > önceki aktif %20.7 + 3 pt",
                                                                                   "gate": {"denendi": True, "gecti": True, "hata": False}, "hibrit_hata": None, "artefakt": art})
    s = w.aylik_kalibrasyon({"tenant_id": "t", "id": "p", "name": "P"})
    assert s["durum"] == "atlandi" and s["artefakt"] == art and "artefakt aday s2 sha abcdef0123456789 (bağ 11112222, sampiyon)" in s["mesaj"]


# ───────────────────────────────────────────── gerçek hibrit: sabit fizik (η_BoS/BG yeniden uydurulmaz)
def test_hibrit_sabit_fizik_servis_kalibrasyonuna_baglanir():
    pytest.importorskip("lightgbm")
    from test_modc_bilimsel_denetim import _profil, _veri

    from pvquant.models_v2 import hybrid_residual as hr
    from pvquant.models_v2.contracts import HistoricalData
    _, hist = _veri(gun=45)
    serbest = hr.HybridResidualModel(_profil())
    p_serbest = serbest.calibrate(HistoricalData(plant_id="DENETIM_C", data=hist))
    sabit = hr.HybridResidualModel(_profil())
    bag = {"eta_bos": 0.80, "bg": 0.25, "kalibrasyon_id": "kal-1"}
    p_sabit = sabit.calibrate(HistoricalData(plant_id="DENETIM_C", data=hist), sabit_fizik=bag)
    assert serbest.kalibrasyon_baglami is None and sabit.kalibrasyon_baglami == bag
    assert p_sabit.parameters["eta_bos"] == pytest.approx(0.80) and p_sabit.parameters["bifacial_gain_geometric"] == pytest.approx(0.25)
    assert sabit._base._plant_spec.eta_bos == pytest.approx(0.80) and sabit._base._plant_spec.bifacial_gain_geometric == pytest.approx(0.25)
    assert p_serbest.parameters["eta_bos"] != pytest.approx(0.80)          # serbest uydurma farklı değer bulur (eski davranış korunur)
    assert sabit._booster is not None and sabit._training_report.get("wmape_pct_hybrid_holdout") is not None   # rezidüel öğrenildi, holdout ölçüldü


# ───────────────────────────────────────────── DB: tam ayrışma döngüsü
def test_db_ayrisma_dongusu(santral_c2, monkeypatch):   # noqa: F811 — pytest fixture parametresi
    tid, plant = santral_c2
    monkeypatch.setattr(cs, "OpenMeteoClient", _Meteo)
    monkeypatch.setattr(fs, "OpenMeteoClient", _Meteo)
    from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
    bas = pd.Timestamp(ARSIV_KESIM_UTC)
    bas = bas.tz_localize("UTC") if bas.tzinfo is None else bas
    bit = pd.Timestamp.now("UTC").floor("D") - pd.Timedelta(hours=1)
    meteo = _sentetik_meteo(bas.strftime("%Y-%m-%d"), (bit - bas).days + 1)
    fizik = forecast_7day(meteo, plant_spec_kur(plant)).hourly["p_ac_kw"]
    scada = (fizik * 0.85 * np.random.default_rng(11).uniform(0.97, 1.03, len(fizik))).clip(lower=0.0)
    scada = scada[scada.index <= bit]
    _scada_yaz(tid, plant["id"], scada)
    kesim = (bit - pd.Timedelta(days=12)).isoformat()
    monkeypatch.setattr("pvquant.pipeline.hybrid_ui.hybrid_forecast_hourly", lambda m, mt: pd.DataFrame({"p50_kw": pd.Series(scada) * m.oran}))
    egitim = []
    adaylar = iter([_Model(1.10, kesim), _Model(1.05, kesim), _Model(1.30, kesim)])
    monkeypatch.setattr(cs, "run_hybrid_training", lambda **k: (egitim.append(k.get("sabit_fizik")) or _hibrit_sonuc(next(adaylar))))

    def _girdi():
        g = fs.girdileri_topla(tid, plant, 3)
        return g.mode, g.geri_dusus
    monkeypatch.setattr(mb, "get_settings", lambda: SimpleNamespace(mod_c_musteri="acik", mod_c_onayli_artefakt="", kt_referans="toa"))
    monkeypatch.setattr(mb, "artefakt_uyumlu", lambda m: (True, None))
    monkeypatch.setattr(fs, "_model_yukle", lambda yol: _Model(1.0, kesim))

    def _kal():
        with tenant_baglami(tid) as s:
            return s.execute(text("SELECT id, mode, active, params_json FROM calibrations WHERE plant_id=:p ORDER BY created_at"), {"p": plant["id"]}).mappings().all()
    # ── 1. Mod B kabul + C aday: kalibrasyon cal1 (mode C), aday cal1'e bağlı, eğitim yeni uydurmanın η/BG'siyle sabitlendi; terfi → C
    r1 = cs.kalibre_et(tid, plant, hibrit=True)
    cal1 = str(r1["calibration_id"])
    k = _kal()
    assert r1["mode"] == "C" and len(k) == 1 and k[0]["mode"] == "C" and k[0]["active"]
    assert egitim[-1] == {"eta_bos": float(k[0]["params_json"]["eta_bos"]), "bg": float(k[0]["params_json"]["bg"]), "kalibrasyon_id": cal1}
    m1 = r1["artefakt"]["ml_model_id"]
    assert r1["artefakt"]["onay_durumu"] == "aday" and _girdi() == ("B", "mod_c_santral_onaysiz")
    ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", gerekce="C7", ml_model_id=m1)
    assert _girdi() == ("C", None)
    # ── 2. Mod B challenger REDDİ (önceki aktif holdout «%0,01» gibi davranır): kalibrasyon yazılmaz (cal1 kalır), hibrit ŞAMPİYON cal1'e bağlı
    #      eğitilir (sabit_fizik = cal1 η/BG), C kapısı + champion/challenger (1,05 vs 1,10 → 5 ≤ 10+3) → 'aday' kaynak 'sampiyon'; servis C sürer
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: 0.01)
    r2 = cs.kalibre_et(tid, plant, hibrit=True)
    assert r2["mode"] == "atlandi" and "challenger" in r2["kapi"] and r2["calibration_id"] is None and len(_kal()) == 1
    assert egitim[-1] == {"eta_bos": float(k[0]["params_json"]["eta_bos"]), "bg": float(k[0]["params_json"]["bg"]), "kalibrasyon_id": cal1}
    a2 = r2["artefakt"]
    assert a2["onay_durumu"] == "aday" and a2["kalibrasyon_id"] == cal1 and a2["kalibrasyon_kaynak"] == "sampiyon" and a2["karar"] == "sampiyon"
    assert r2["gate"]["gecti"] and r2["gate"]["kalibrasyon_baglami"]["kaynak"] == "sampiyon" and r2["gate"]["sampiyon"]["sampiyon_kaynak"] == "esdeger_dilim"
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    assert [a["onay_durumu"] for a in arts] == ["sampiyon", "aday"] and [a["active"] for a in arts] == [True, False] and _girdi() == ("C", None)
    # ── 3. Mod B reddi + C reddi (1,30: 30 > 10+3) → 'reddedildi', kalibrasyon yine yok, şampiyon korunur
    r3 = cs.kalibre_et(tid, plant, hibrit=True)
    assert r3["mode"] == "atlandi" and r3["artefakt"]["onay_durumu"] == "reddedildi" and r3["artefakt"]["kalibrasyon_id"] == cal1 and len(_kal()) == 1
    # ── 4. şampiyona bağlı adayın terfisi: bağ = aktif cal1 → geçerli; m1 emekli; servis yeni artefaktla C
    ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", gerekce="C7", ml_model_id=a2["ml_model_id"])
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    assert [a["onay_durumu"] for a in arts] == ["emekli", "sampiyon", "reddedildi"] and [a["active"] for a in arts] == [False, True, False]
    assert _girdi() == ("C", None) and ms.son_onay(tid, plant["id"])["artefakt_sha16"] == a2["artefakt_sha16"]
    # ── 5. Mod B kaydı hibrit hatasından BAĞIMSIZ: kapı geçer (monkeypatch kalkar), hibrit altyapı hatası (ok=False) → cal2 yazılır (mode B),
    #      hibrit_hata görünür, artefakt yok; şampiyon m2 cal1'e bağlı → servis OTOMATİK B: hibrit_kalibrasyon_uyumsuz; m2'ye yeniden onay → ValueError
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: None)
    monkeypatch.setattr(cs, "run_hybrid_training", lambda **k: SimpleNamespace(ok=False, error="ValidationError: PanelSpec", improvement_pct=None,
                                                                                holdout_mape_pct=None, physics_mape_pct=None, holdout_wmape_pct=None, physics_wmape_pct=None))
    r4 = cs.kalibre_et(tid, plant, hibrit=True)
    k = _kal()
    assert r4["mode"] == "B" and r4["hibrit_hata"].startswith("ValidationError") and r4["artefakt"] is None and r4["gate"]["hata"] is True
    assert len(k) == 2 and [x["active"] for x in k] == [False, True] and k[1]["mode"] == "B" and str(k[1]["id"]) == str(r4["calibration_id"])
    assert _girdi() == ("B", "hibrit_kalibrasyon_uyumsuz")
    with pytest.raises(ValueError, match="uyumsuz"):
        ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", ml_model_id=a2["ml_model_id"])
    # ── 6. artefakt KAYDI hatası Mod B kaydını geri almaz: cal3 yazılır, mode 'B' kalır, hata görünür
    monkeypatch.setattr(cs, "run_hybrid_training", lambda **k: _hibrit_sonuc(_Model(1.02, kesim)))
    def _patla(*a, **kw):
        raise RuntimeError("disk dolu")
    monkeypatch.setattr(cs, "_artefakt_yaz", _patla)
    r5 = cs.kalibre_et(tid, plant, hibrit=True)
    k = _kal()
    assert r5["mode"] == "B" and r5["artefakt"]["durum"] == "error" and "disk dolu" in r5["artefakt"]["hata"] and len(k) == 3 and k[2]["mode"] == "B" and k[2]["active"]
    assert r5["gate"]["gecti"] is True
    # ── 7. servis kalibrasyonu yok + Mod B reddi → fail-closed: hibrit eğitilmez (yeni santral taklidi: aktif kalibrasyonlar pasif)
    monkeypatch.undo()
    monkeypatch.setattr(cs, "OpenMeteoClient", _Meteo)
    with tenant_baglami(tid) as s:
        s.execute(text("UPDATE calibrations SET active=false WHERE plant_id=:p"), {"p": plant["id"]})
    monkeypatch.setattr(cs, "onceki_aktif_holdout", lambda t, p: 0.01)
    egitim2 = []
    monkeypatch.setattr(cs, "run_hybrid_training", lambda **kk: (egitim2.append(1) or _hibrit_sonuc(_Model(1.0, kesim))))
    r6 = cs.kalibre_et(tid, plant, hibrit=True)
    assert r6["mode"] == "atlandi" and r6["gate"]["denendi"] is False and "fail-closed" in r6["gate"]["sebep"] and r6["artefakt"] is None and egitim2 == []
    # ── 8. gölge C artefakt seçimi (07.12): ortam onaylı sha listesindeki aday|şampiyon seçilir (onay beklerken gölgede değerlendirilebilir);
    #      reddedilen seçilmez → aktif şampiyona düşer; liste boş → aktif şampiyon; bağ bilgisi taşınır
    from pvquant.services import golge_service as gs
    arts = sorted(ms.artefaktlar(tid, plant["id"]), key=lambda a: a["surum"])
    sampiyon, red = next(a for a in arts if a["active"]), next(a for a in arts if a["onay_durumu"] == "reddedildi")
    sec = gs._golge_artefakt(tid, plant["id"], frozenset({sampiyon["artefakt_sha16"].upper()}))
    assert str(sec["id"]) == sampiyon["id"] and sec["kaynak"] == "onayli_sha" and sec["bagli"] == cal1 and Path(sec["yol"]).exists()
    sec_red = gs._golge_artefakt(tid, plant["id"], frozenset({red["artefakt_sha16"]}))
    assert str(sec_red["id"]) == sampiyon["id"] and sec_red["kaynak"] == "aktif"
    assert str(gs._golge_artefakt(tid, plant["id"], frozenset())["id"]) == sampiyon["id"]
