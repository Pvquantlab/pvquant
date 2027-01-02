"""13.12.2026 K-1 + K-3 (onboarding kalibrasyon mimarisi, yetki «K-1 + K-3 — APPROVED»): Santralim «Kalibrasyon penceresi» satırlarının
veri kaynağı `calib_service.pencere_durumu(_ozeti)` ve kılavuz düzeltmesi. Kalibrasyon mantığı/eşik/kapı DEĞİŞMEZ; bu testler yalnız
özet sözlüğünü (saf), API bağlamasını (kaynak pini) ve kılavuz metnini doğrular. DB gerekmez."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from pvquant.services import calib_service as cs

KOK = Path(__file__).resolve().parents[1]
PLANT = {"id": "p-k3", "tenant_id": "t-k3", "capacity_kwp": 1000.0, "name": "K3 GES"}


def _olcum(bas: str, gun: int, guc_kw: float) -> pd.DataFrame:
    """Saatlik ölçüm: gündüz (08–16 UTC) `guc_kw`, gece 0 — pencere_sec gündüz sayımı GUNDUZ_ORAN×kapasite üstünü sayar."""
    idx = pd.date_range(bas, periods=24 * gun, freq="h", tz="UTC")
    p = np.where((idx.hour >= 8) & (idx.hour < 17), guc_kw, 0.0)
    return pd.DataFrame({"power_kw": p}, index=idx)


def test_ozet_saf_orneklem_ilerlemesi_ve_iddia_yok():
    """Özet: n/asgari örneklem, yüzde 100'de kırpılır, metin uygunluk iddiası taşımaz; eşik calib_service.MOD_B_ASGARI_SAAT'ten okunur (100)."""
    assert cs.MOD_B_ASGARI_SAAT == 100   # G2-C1 (C2-8) — K-3 eşik değiştirmez, yalnız gösterir
    o = cs.pencere_durumu_ozeti({"sinif": "tarihsel", "kesim_utc": "2026-10-02 06:00:00+00:00", "kesim_oncesi_olcum": True,
                                 "n_gunduz_operasyonel": 37, "n_gunduz_toplam": 900})
    assert o["sinif_otomatik"] == "tarihsel" and o["n_gunduz_operasyonel"] == 37 and o["asgari_gunduz_saat"] == 100
    assert o["ilerleme_pct"] == 37 and o["orneklem_tamam"] is False and o["kesim_oncesi_olcum"] is True
    assert "uygunluk iddiası değildir" in o["not"] and "holdout" in o["not"]
    o2 = cs.pencere_durumu_ozeti({"sinif": "operasyonel", "n_gunduz_operasyonel": 612, "n_gunduz_toplam": 612})
    assert o2["ilerleme_pct"] == 100 and o2["orneklem_tamam"] is True
    o3 = cs.pencere_durumu_ozeti({})
    assert o3["n_gunduz_operasyonel"] == 0 and o3["ilerleme_pct"] == 0 and o3["sinif_otomatik"] is None


def test_pencere_durumu_yeni_musteri_tarihsel_ve_isletme_birikimi(monkeypatch):
    """Yalnız geçmiş veri getiren santral: kesim sonrası 0 gündüz saati → otomatik sınıf tarihsel, ilerleme 0/100.
    Kesim sonrası 20 gün ölçüm eklenince (9 gündüz saat × 20 = 180 ≥ 100) → operasyonel, örneklem tamam. Kapı mantığına dokunulmaz."""
    gecmis = _olcum("2026-06-01", 60, 600.0)                       # kesim (02.10.2026) öncesi
    monkeypatch.setattr(cs, "scada_oku", lambda tid, pid: gecmis)
    d = cs.pencere_durumu("t-k3", PLANT)
    assert d["sinif_otomatik"] == "tarihsel" and d["kesim_oncesi_olcum"] is True
    assert d["n_gunduz_operasyonel"] == 0 and d["ilerleme_pct"] == 0 and d["orneklem_tamam"] is False
    assert d["n_gunduz_toplam"] == 9 * 60
    birlesik = pd.concat([gecmis, _olcum("2026-11-01", 20, 600.0)])
    monkeypatch.setattr(cs, "scada_oku", lambda tid, pid: birlesik)
    d2 = cs.pencere_durumu("t-k3", PLANT)
    assert d2["sinif_otomatik"] == "operasyonel" and d2["n_gunduz_operasyonel"] == 180 and d2["orneklem_tamam"] is True and d2["ilerleme_pct"] == 100


def test_pencere_durumu_hata_uydurmaz(monkeypatch):
    """Ölçüm okunamazsa {'hata': …} — panel «—» gösterir; sayı uydurulmaz, istisna dışa sızmaz."""
    def _patla(tid, pid):
        raise RuntimeError("db yok")
    monkeypatch.setattr(cs, "scada_oku", _patla)
    d = cs.pencere_durumu("t-k3", PLANT)
    assert set(d) == {"hata"} and "RuntimeError" in d["hata"]


def test_api_her_iki_dalda_pencere_durumu_doner():
    """GET /v1/plants/{id}/kalibrasyon: aktif kayıt olsun (…k) olmasın (yok:true) `pencere_durumu` alanı döner — yeni müşteri ilk günden görür."""
    src = (KOK / "apps" / "api" / "main.py").read_text(encoding="utf-8")
    assert 'return {"yok": True, "mesaj": "aktif kalibrasyon yok", "pencere_durumu": pd_}' in src
    assert 'return {**k, "pencere_durumu": pd_}' in src
    assert "calib_service.pencere_durumu(claims[\"tenant_id\"], plant)" in src


def test_k1_kilavuz_kodla_uyumlu():
    """K-1: kılavuz Mod B (100 gündüz saati + holdout + tavan) ile Mod C/hibrit (500) eşiğini ayırır; eski «≥500 (Mod B kapısı)» ve
    «~2 ay Mod A zorunlu» ifadeleri yok; hibrit asgarisi kaynak koduyla aynı (hybrid_residual min_hours = 500)."""
    k = (KOK / "docs" / "MUSTERI-ALIM-KILAVUZU.md").read_text(encoding="utf-8")
    assert "≥ 500 temiz gündüz saati (Mod B kapısı)" not in k
    assert "kesim sonrası ≥500 temiz gündüz saati (~2 ay) birikmesi gerekir" not in k
    assert "≥ **100** temizlenmiş gündüz saati (`MOD_B_ASGARI_SAAT`)" in k and "≥ **500** temiz gündüz saati (eğitim asgarisi)" in k
    assert "Mod A → B geçişi ilk gün mümkündür" in k and "Asgari saat tek başına" in k
    h = (KOK / "src" / "pvquant" / "models_v2" / "hybrid_residual.py").read_text(encoding="utf-8")
    assert "min_hours = 500" in h
    kk = (KOK / "scripts" / "kalibrasyon_kos.py").read_text(encoding="utf-8")
    assert "≥500 temiz gündüz saati olunca operasyonel" not in kk and "calib_service.MOD_B_ASGARI_SAAT" in kk
