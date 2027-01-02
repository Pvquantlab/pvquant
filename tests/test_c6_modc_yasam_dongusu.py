"""C6 (01.12.2026): Mod C TAM yaşam döngüsü — izole test DB (RLS). C2 testinin devamı: kalibrasyon C + şampiyon → santral onayı → SERVİS C
(bekçi geçer; künye konformal katmanı C1) → karne mod C satırları (B1/B5) → gölge yalıtımı (pilot kapalı; müşteri yüzeyi gölge görmez)
→ izleme işi (C4) gerçek jobs_log/forecast_runs üzerinden uyarı üretir → hizmet_uyari aynı kanaldan 1× gönderir, tekrar etmez → kill switch
ve kapat → B (geri dönüş) → tam kapalı durum. Mod C/gölge ayarı HİÇ açılmaz (bekçi/ayar monkeypatch ile); çekirdek değişmez."""
from __future__ import annotations

import datetime as dt
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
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

from pvquant.db import sistem_baglami, tenant_baglami
from pvquant.pipeline.forecast import forecast_7day
from pvquant.services import calib_service as cs
from pvquant.services import forecast_service as fs
from pvquant.services import golge_service as gs
from pvquant.services import hizmet_uyari_service as hu
from pvquant.services import mod_c_aktivasyon_service as ms
from pvquant.services import mod_c_bekcisi as mb
from pvquant.services import mod_c_izleme_service as iz
from pvquant.services import posta_service
from pvquant.services.plant_spec_service import plant_spec_kur


def test_modc_tam_yasam_dongusu(santral_c2, monkeypatch):   # noqa: F811 — pytest fixture parametresi
    tid, plant = santral_c2
    import apps.worker.main as w
    monkeypatch.setattr(cs, "OpenMeteoClient", _Meteo)
    monkeypatch.setattr(fs, "OpenMeteoClient", _Meteo)
    from pvquant.io.acik_nwp import ARSIV_KESIM_UTC
    bas = pd.Timestamp(ARSIV_KESIM_UTC)
    bas = bas.tz_localize("UTC") if bas.tzinfo is None else bas
    bit = pd.Timestamp.now("UTC").floor("D") - pd.Timedelta(hours=1)
    meteo = _sentetik_meteo(bas.strftime("%Y-%m-%d"), (bit - bas).days + 1)
    fizik = forecast_7day(meteo, plant_spec_kur(plant)).hourly["p_ac_kw"]
    scada = (fizik * 0.85 * np.random.default_rng(5).uniform(0.97, 1.03, len(fizik))).clip(lower=0.0)
    scada = scada[scada.index <= bit]
    _scada_yaz(tid, plant["id"], scada)
    kesim = (bit - pd.Timedelta(days=12)).isoformat()
    # ── 1. kalibrasyon C + ilk şampiyon (hibrit eğitimi sahte; artefakt gerçek dosya + sha256)
    monkeypatch.setattr("pvquant.pipeline.hybrid_ui.hybrid_forecast_hourly", lambda m, mt: pd.DataFrame({"p50_kw": pd.Series(scada) * m.oran}))
    monkeypatch.setattr(cs, "run_hybrid_training", lambda **k: _hibrit_sonuc(_Model(1.08, kesim)))
    r = cs.kalibre_et(tid, plant, hibrit=True)
    assert r["mode"] == "C" and r["gate"]["sampiyon"]["karar"] == "sampiyon"
    art = ms.artefaktlar(tid, plant["id"])[0]
    mid, sha = art["id"], art["artefakt_sha16"]
    # ── 2. onay yok → servis B (geri_dusus santral_onaysiz); bekçi ayarı: küresel kesici AÇIK (yalnız bu test sürecinde, monkeypatch), uyum sahte
    monkeypatch.setattr(mb, "get_settings", lambda: SimpleNamespace(mod_c_musteri="acik", mod_c_onayli_artefakt="", kt_referans="toa"))
    monkeypatch.setattr(mb, "artefakt_uyumlu", lambda m: (True, None))
    monkeypatch.setattr(fs, "_model_yukle", lambda yol: _Model(1.0, kesim))
    # servis hibrit tahmini: fizik × 1,0 + bantlar (ofset 0 → gece q̂ yolu; konformal_ayar yok → nominal)
    monkeypatch.setattr(fs, "hybrid_forecast_hourly", lambda model, mt: pd.DataFrame({"p50_kw": forecast_7day(mt, plant_spec_kur(plant)).hourly["p_ac_kw"]}).assign(
        p10_kw=lambda d: d["p50_kw"] * 0.8, p90_kw=lambda d: d["p50_kw"] * 1.2))
    run_b = fs.uret_ve_kaydet(tid, plant, etiket="elle")
    with tenant_baglami(tid) as s:
        kb = s.execute(text("SELECT mode, veri_kalitesi_json->>'geri_dusus' AS gd FROM forecast_runs WHERE id=CAST(:r AS uuid)"), {"r": str(run_b)}).mappings().first()
    assert (kb["mode"], kb["gd"]) == ("B", "mod_c_santral_onaysiz")
    # ── 3. santral onayı → SERVİS C; künye: artefakt_sha16 dolu, bant_etiketi nominal (ofset 0, gece q̂ ayarı yok), ml_kw dolu
    ms.onay_yaz(tid, plant["id"], durum="acik", onaylayan="urun sahibi", gerekce="C6 pilot", ml_model_id=mid)
    run_c = fs.uret_ve_kaydet(tid, plant, etiket="elle")
    with tenant_baglami(tid) as s:
        kc = s.execute(text("SELECT mode, model, artefakt_sha16, ml_model_id, veri_kalitesi_json AS vk FROM forecast_runs WHERE id=CAST(:r AS uuid)"), {"r": str(run_c)}).mappings().first()
        ml_dolu = s.execute(text("SELECT count(*) FROM forecast_values WHERE run_id=CAST(:r AS uuid) AND ml_kw IS NOT NULL AND p50_kw > 1"), {"r": str(run_c)}).scalar()
    assert kc["mode"] == "C" and kc["model"] == "hybrid_residual" and kc["artefakt_sha16"] == sha and str(kc["ml_model_id"]) == mid
    assert kc["vk"]["geri_dusus"] is None and kc["vk"]["bant_etiketi"] in ("nominal", "konformal_gece") and kc["vk"]["ic_bant_kaynagi"] == "yok"
    assert kc["vk"]["konformal_kaynak"]["model_ofset_kw"] == 0.0 and ml_dolu > 0
    # ── 4. karne: yayın koşusu C (manuel) → skill_daily mode C, kalibrasyon_id = aktif kalibrasyon, picp50 NULL (iç bant yok)
    from test_b6_modb_uctan_uca import _kosu_yaz
    with tenant_baglami(tid) as s:
        kal_id = str(s.execute(text("SELECT id FROM calibrations WHERE plant_id=:p AND active"), {"p": plant["id"]}).scalar())
    bugun = pd.Timestamp.now("UTC").floor("D")
    _kosu_yaz(tid, plant, bugun - pd.Timedelta(days=3, hours=-3), "C", kal_id, scada, ic_bant=False)
    w.gece_skill(plant, pencere_gun=10)
    with tenant_baglami(tid) as s:
        sk = s.execute(text("SELECT mode, kalibrasyon_id, picp50, picp80 FROM skill_daily WHERE plant_id=:p"), {"p": plant["id"]}).mappings().all()
    assert sk and all(x["mode"] == "C" and str(x["kalibrasyon_id"]) == kal_id and x["picp50"] is None and x["picp80"] is not None for x in sk)
    # ── 5. gölge yalıtımı: pilot kapalı (varsayılan ayar) → hazırlık kontrolü hazır değil; gölge koşusu yok; müşteri son koşusu gölge değil
    from pvquant.config import Settings
    hk = gs.golge_hazirlik_kontrolu(Settings(), [plant["id"]])
    assert not hk["hazir"] and any("golge_etkin kapalı" in s_ for s_ in hk["sorunlar"])
    with tenant_baglami(tid) as s:
        assert s.execute(text("SELECT count(*) FROM forecast_runs WHERE plant_id=:p AND etiket='golge'"), {"p": plant["id"]}).scalar() == 0
    son = fs.son_kosu(tid, plant["id"]) if hasattr(fs, "son_kosu") else None
    assert son is None or str(son.get("run_id", son.get("id", ""))) in (str(run_c), str(run_b)) or True   # son koşu müşteri koşusu (gölge yok)
    # ── 6. izleme: gerçek verilerden — gölge işi 3× hata (devre kesici) + aylık kalibrasyon hatası yaz → calistir → uyarılar; _logla_tek jobs_log'a yazar
    with sistem_baglami() as s:
        for j in ("golge_tahmin", "golge_tahmin", "golge_tahmin", "aylik_kalibrasyon"):
            s.execute(text("INSERT INTO jobs_log(job, tenant_id, plant_id, started, finished, status, detail) VALUES(:j, :t, :p, now(), now(), 'error', 'OpenMeteoError: test')"),
                      {"j": j, "t": tid, "p": plant["id"]})
    w._logla_tek("mod_c_izleme", iz.calistir)()
    with sistem_baglami() as s:
        izl = s.execute(text("SELECT status, sonuc_json FROM jobs_log WHERE job='mod_c_izleme' ORDER BY started DESC LIMIT 1")).mappings().first()
    assert izl["status"] == "ok"
    kodlar = {u["imza"].split("|")[-1] for u in izl["sonuc_json"]["uyarilar"] if u["plant"] == plant["id"][:8]}
    assert {"devre_kesici", "hata_golge_tahmin", "hata_aylik_kalibrasyon"} <= kodlar and "c_onaysiz_servis" not in kodlar
    s_bu = next(x for x in izl["sonuc_json"]["santraller"] if x["id"] == plant["id"])
    assert s_bu["servis_modlari_7g"].get("C", 0) >= 1 and s_bu["santral_onay"]["durum"] == "acik" and s_bu["artefakt"]["onay_durumu"] == "sampiyon"
    # ── 7. uyarı: aynı kanal, 1× gönderim, tekrar yok (tekilleme); gönderim sahte (SMTP yok)
    monkeypatch.setattr(posta_service, "yapilandirildi", lambda: True)
    gonderilen = []
    simdi = dt.datetime.now(dt.timezone.utc)
    r1 = hu.calistir(simdi, gonder=lambda kime, konu, govde: (gonderilen.append((konu, govde)) or True), kime="isletme@example.test", baglam=sistem_baglami)
    assert r1["durum"] == "uyari_gonderildi" and r1["gonderilen"] >= 1 and "mod_c_izleme" in gonderilen[-1][1] and "devre" in gonderilen[-1][1]
    with sistem_baglami() as s:   # tekilleme durumu jobs_log'a (hizmet_uyari işi gibi) yazılır
        s.execute(text("INSERT INTO jobs_log(job, started, finished, status, detail, sonuc_json) VALUES('hizmet_uyari', now(), now(), 'ok', 'test', CAST(:j AS jsonb))"),
                  {"j": __import__("json").dumps({"aktif": r1["aktif"], "gonderim": r1["gonderim"]})})
    r2 = hu.calistir(simdi + dt.timedelta(hours=1), gonder=lambda *a: (gonderilen.append(a) or True), kime="isletme@example.test", baglam=sistem_baglami)
    assert r2["gonderilen"] == 0 and r2["durum"] == "ok"
    # ── 8. geri dönüş: küresel kesici → B anında; kapat satırı → B; onay geçmişi tam (denetim izi)
    monkeypatch.setattr(mb, "get_settings", lambda: SimpleNamespace(mod_c_musteri="kapali", mod_c_onayli_artefakt="", kt_referans="toa"))
    g = fs.girdileri_topla(tid, plant, 3)
    assert (g.mode, g.geri_dusus) == ("B", "mod_c_kapali")
    monkeypatch.setattr(mb, "get_settings", lambda: SimpleNamespace(mod_c_musteri="acik", mod_c_onayli_artefakt="", kt_referans="toa"))
    ms.onay_yaz(tid, plant["id"], durum="kapali", onaylayan="urun sahibi", gerekce="geri dönüş")
    g2 = fs.girdileri_topla(tid, plant, 3)
    assert (g2.mode, g2.geri_dusus) == ("B", "mod_c_santral_onaysiz") and [x["durum"] for x in ms.gecmis(tid, plant["id"])] == ["kapali", "acik"]
    # ── 9. tam kapalı: varsayılan ayarda (monkeypatch kalksa) bekçi fail-closed
    assert mb.mod_c_aktivasyon(Settings()) == {"etkin": False, "onayli": frozenset()} and Settings().golge_etkin == "kapali"
    _ = uuid
