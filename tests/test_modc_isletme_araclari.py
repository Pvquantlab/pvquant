"""M2–M4 (07.12.2026) işletme araçları — SAF testler (DB/ağ yok): bekçi ön hükmü `on_karar`, aktivasyon aracı `--kuru`/`durum` yolları,
kalibrasyon aracının kuru koşu hükmü, uyarı kanalı aracının maskeleme/kuru durumu. Çekirdek bekçi davranışı test_mod_c_aktivasyon_bekcisi'nde."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from pvquant.services import mod_c_bekcisi as mb

KOK = Path(__file__).resolve().parents[1]


def _yukle(ad: str):
    yol = KOK / "scripts" / f"{ad}.py"
    spec = importlib.util.spec_from_file_location(ad, yol)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_on_karar_zinciri_bekci_ile_ayni_sirada():
    kapali = {"etkin": False, "onayli": frozenset()}
    acik = {"etkin": True, "onayli": frozenset()}
    acik_listeli = {"etkin": True, "onayli": frozenset({"abcd1234abcd1234"})}
    onay = {"durum": "acik", "artefakt_sha16": "abcd1234abcd1234"}
    assert mb.on_karar(acik, "abcd1234abcd1234", onay, artefakt_var=False) == ("B", mb.GERI_DUSUS_YOK)
    assert mb.on_karar(kapali, "abcd1234abcd1234", onay) == ("B", mb.GERI_DUSUS_KAPALI)
    assert mb.on_karar(acik, None, onay) == ("B", mb.GERI_DUSUS_ONAYSIZ)          # v2676 öncesi kayıt: sha16 yok → onaysız
    assert mb.on_karar(acik, "abcd1234abcd1234", None) == ("B", mb.GERI_DUSUS_SANTRAL_ONAYSIZ)
    assert mb.on_karar(acik, "abcd1234abcd1234", {"durum": "kapali", "artefakt_sha16": "abcd1234abcd1234"}) == ("B", mb.GERI_DUSUS_SANTRAL_ONAYSIZ)
    assert mb.on_karar(acik, "ffff0000ffff0000", onay) == ("B", mb.GERI_DUSUS_ONAYSIZ)   # şampiyon değişti, onay eski artefakta
    assert mb.on_karar(acik_listeli, "ffff0000ffff0000", {"durum": "acik", "artefakt_sha16": "ffff0000ffff0000"}) == ("B", mb.GERI_DUSUS_ONAYSIZ)
    assert mb.on_karar(acik_listeli, "ABCD1234ABCD1234", onay) == ("C", None)        # büyük/küçük harf duyarsız
    assert mb.on_karar(acik, "abcd1234abcd1234", onay) == ("C", None)


def test_aktivasyon_araci_kuru_yazmaz(monkeypatch, capsys):
    m = _yukle("mod_c_aktivasyon")
    import pvquant.services.mod_c_aktivasyon_service as ms

    def patlat(*a, **k):
        raise AssertionError("kuru koşuda yazılmamalı")
    monkeypatch.setattr(ms, "onay_yaz", patlat)
    monkeypatch.setattr(ms, "sampiyonu_geri_al", patlat)
    monkeypatch.setattr(sys, "argv", ["x", "--tenant", "t", "--plant", "p", "ac", "--ml-model", "m", "--onaylayan", "ürün sahibi", "--kuru"])
    assert m.main() == 0
    c = json.loads(capsys.readouterr().out)
    assert c["kuru"] is True and c["eylem"] == "ac" and c["ml_model"] == "m"


def test_aktivasyon_araci_durum_bekci_on_hukmu(monkeypatch, capsys):
    m = _yukle("mod_c_aktivasyon")
    sahte = {"bayraklar": {"mod_c_musteri": False}, "bekci_on_hukmu": {"mode": "B", "geri_dusus": "mod_c_kapali"}, "golge_hazirlik": {"hazir": False}}
    monkeypatch.setattr(m, "durum", lambda t, p: sahte)
    monkeypatch.setattr(sys, "argv", ["x", "--tenant", "t", "--plant", "p", "durum"])
    assert m.main() == 0
    c = json.loads(capsys.readouterr().out)
    assert c["bekci_on_hukmu"]["geri_dusus"] == "mod_c_kapali" and c["golge_hazirlik"]["hazir"] is False


def test_kalibrasyon_araci_kuru_hukum(monkeypatch):
    m = _yukle("kalibrasyon_kos")
    from pvquant.services import calib_service, ingest_service
    from pvquant.services import mod_c_aktivasyon_service as ms
    monkeypatch.setattr(ingest_service, "veri_ozeti", lambda t, p: {"son_ts": "2026-12-06T20:00:00+00:00", "valid_saat": 1416})
    monkeypatch.setattr(calib_service, "kalibrasyon_bayat_mi", lambda ts: (False, "son ölçüm 1 gün önce"))
    monkeypatch.setattr(calib_service, "kalibrasyon_ozeti", lambda t, p: {"mode": "C"})
    monkeypatch.setattr(ms, "artefaktlar", lambda t, p: [{"active": True, "artefakt_sha16": None, "onay_durumu": "eski"}])
    monkeypatch.setattr(calib_service, "kalibre_et", lambda *a, **k: (_ for _ in ()).throw(AssertionError("kuru koşuda kalibre_et çağrılmamalı")))
    plant = {"id": "p", "tenant_id": "t", "name": "Deneme", "capacity_kwp": 1000, "panel_tech": "monofacial"}
    u = m.uygunluk(plant)
    assert u["panel_tech"]["spec"] == "mono" and u["panel_tech"]["bilinen"] is True
    assert u["hukum"].startswith("uygun") and u["veri"]["bayat"] is False
    monkeypatch.setattr(calib_service, "kalibrasyon_bayat_mi", lambda ts: (True, "son ölçüm 40 gün önce (>30)"))
    assert m.uygunluk(plant)["hukum"].startswith("UYGUN DEĞİL: veri bayat")


def test_kalibrasyon_araci_yaz_bayat_atlar_ve_yoksayilabilir(monkeypatch):
    m = _yukle("kalibrasyon_kos")
    from pvquant.services import calib_service, ingest_service
    monkeypatch.setattr(ingest_service, "veri_ozeti", lambda t, p: {"son_ts": None, "valid_saat": 0})
    monkeypatch.setattr(calib_service, "kalibrasyon_bayat_mi", lambda ts: (True, "hiç ölçüm yok"))
    cagri = []
    monkeypatch.setattr(calib_service, "kalibre_et", lambda t, pl, hibrit=False, **k: (cagri.append(hibrit) or {"mode": "C", "calibration_id": "c1", "gate": {"gecti": True, "holdout_wmape": 20.6, "iyilesme_pct": 10.4}}))
    plant = {"id": "p", "tenant_id": "t", "name": "Deneme"}
    assert m.kos(plant, bayat_yoksay=False)["durum"] == "atlandi" and cagri == []
    r = m.kos(plant, bayat_yoksay=True)
    assert r["durum"] == "ok" and r["mode"] == "C" and r["hibrit_gecti"] is True and cagri == [True] and r["bayat_yoksayildi"] is True


def test_uyari_kanali_araci_kuru_ve_maske(monkeypatch):
    m = _yukle("uyari_kanali_test")
    from pvquant.services import posta_service
    monkeypatch.setattr(posta_service, "yapilandirildi", lambda: False)
    monkeypatch.setenv("PVQ_ALARM_TO", "operasyon@ornek.com")
    monkeypatch.delenv("PVQ_SMTP_HOST", raising=False)
    d = m.durum()
    assert d["smtp_yapilandirildi"] is False and d["alici"] == "op***@ornek.com"
    assert m.maskele("") == "(tanımsız)" and m.maskele("a@b.c") == "***@b.c"
    gonderildi = []
    monkeypatch.setattr(posta_service, "gonder", lambda kime, konu, govde: gonderildi.append((kime, konu)) or True)
    assert m.gonder()["durum"] == "atlandi" and gonderildi == []     # SMTP yapılandırılmamış → gönderim yok


def test_kalibrasyon_araci_mod_b_kapi_reddini_gosterir(monkeypatch):
    """07.12 canlı dersi: kalibre_et 'atlandi' döndüğünde kapı sebebi çıktıda görünmeli (yoksa işletmen kör)."""
    m = _yukle("kalibrasyon_kos")
    from pvquant.services import calib_service, ingest_service
    monkeypatch.setattr(ingest_service, "veri_ozeti", lambda t, p: {"son_ts": "2026-12-06", "valid_saat": 16544})
    monkeypatch.setattr(calib_service, "kalibrasyon_bayat_mi", lambda ts: (False, "taze"))
    kayit = {"gecti": False, "sebep": "holdout WMAPE %24.9 > önceki aktif %20.7 + 3 pt", "onceki_aktif_holdout_wmape_pct": 20.7}
    monkeypatch.setattr(calib_service, "kalibre_et", lambda t, pl, hibrit=False, **k: {"mode": "atlandi", "kapi": kayit["sebep"], "kapi_kaydi": kayit,
                                                                                   "calibration_id": None, "gate": {"gecti": True, "holdout_wmape": 24.2, "iyilesme_pct": 29.2}})
    r = m.kos({"id": "p", "tenant_id": "t", "name": "Deneme"}, bayat_yoksay=False)
    assert r["durum"] == "atlandi" and r["mod_b_kapisi"] == kayit["sebep"] and r["mod_b_kapi_kaydi"]["onceki_aktif_holdout_wmape_pct"] == 20.7
    assert r["hibrit_gecti"] is True and r["calibration_id"] == "None"
