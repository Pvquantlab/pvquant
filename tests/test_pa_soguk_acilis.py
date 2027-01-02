"""14.12.2026 P-A (portföy soğuk açılış; yetki «P-A portfolio performance package — APPROVED»):
(a) gece işinin yazdığı TAZE `finans`/`sapma` kayıtları Genel bakışta ARA kayıt olarak okunur — kesin DEĞİL (`kesin=False`, `ara=True`, not),
    bayat (>30 sa) kayıt okunmaz, kapanış tek kesin kaynaktır; gece işi (kayit_oku=False) daima hesaplar;
(b) Genel bakış iki aşamalı: `parca=hafif` ağır canlı hesapları (yarın, eylemler) okumaz ve yerine «yükleniyor» koyar; `parca=ek` yalnız o ikisini döner.
FEM formülü, eşikler ve sapma hesabı değişmez (aynı fonksiyonlar, önceden hesaplanmış sonuç). DB gerekmez."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from types import SimpleNamespace

import pytest

from pvquant.services import portfoy_alan_service as pa
from pvquant.services import portfoy_finans_service as pfs
from pvquant.services import portfoy_sapma_service as sp
from pvquant.services import portfoy_varlik_service as pv

KOK = Path(__file__).resolve().parents[1]
T, P = "t", "11111111-1111-1111-1111-111111111111"


def _kayit(tur, durum="ok", **ek):
    return {"id": "k1", "hesap_zamani": dt.datetime(2026, 12, 8, 1, 5, tzinfo=dt.timezone.utc), "revizyon_no": 1, "neden": None,
            "sonuc_json": {"durum": durum, "toplam": {"tutar_tl": 100.0, "nitelik": "senaryo"}, "meta": {"gorunum": "santraller"}, **ek}}


class _Sentinel(Exception):
    """Anında hesap yoluna girildi (okuma yolu atlanmadı)."""


# ------------------------------------------------------------------------------------------------------------ (a) finans ara kaydı
def test_finans_ara_kaydi_etiketleri_ve_bayat_okunmaz(monkeypatch):
    sorgu = {}
    def _son(tid, pid, tur, kod, azami_yas_saat=36.0):
        sorgu.update(tur=tur, kod=kod, yas=azami_yas_saat)
        return _kayit("finans") if azami_yas_saat == pfs.ARA_KAYIT_AZAMI_YAS_SAAT else None
    monkeypatch.setattr(pv, "son_sonuc", _son)
    a = pfs.ara_kaydi(T, P, "2026-11")
    assert sorgu == {"tur": "finans", "kod": "2026-11", "yas": 30.0}   # yalnız 30 saatten taze gece kaydı
    assert a["kayitli"] is True and a["ara"] is True and a["kesin"] is False and "kesinleşmemiş" in a["ara_not"]
    assert a["kayit"]["tur"] == "finans" and a["toplam"]["tutar_tl"] == 100.0
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _kayit("finans", durum="uye_yok"))
    assert pfs.ara_kaydi(T, P, "2026-11") is None   # ok olmayan kayıt servis edilmez
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: None)
    assert pfs.ara_kaydi(T, P, "2026-11") is None


def test_kapanis_kaydi_kesin_ara_degil(monkeypatch):
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _kayit("kapanis"))
    k = pfs.kapanis_kaydi(T, P, "2026-11")
    assert k["kesin"] is True and k["kayitli"] is True and not k.get("ara") and k["kayit"]["tur"] == "kapanis"


def test_pfs_donem_kapanis_once_sonra_ara_sonra_hesap(monkeypatch):
    """Kapanış varsa o (kesin); yoksa taze ara kaydı; o da yoksa ya da taze=True / kapanis_oku=False ise anında hesap yolu."""
    monkeypatch.setattr(pv, "portfoy", lambda t, p, g: {"ad": "x", "tur": "ozel", "uyeler": []})
    monkeypatch.setattr(pfs.pt, "santraller", lambda *a, **k: (_ for _ in ()).throw(_Sentinel()))
    bugun = dt.date(2026, 12, 8)
    monkeypatch.setattr(pfs, "kapanis_kaydi", lambda t, p, kod: {"durum": "ok", "kesin": True, "kayitli": True, "meta": {"gorunum": "santraller"}, "kod": kod})
    monkeypatch.setattr(pfs, "ara_kaydi", lambda t, p, kod: {"durum": "ok", "ara": True, "kesin": False, "meta": {"gorunum": "santraller"}})
    assert pfs.donem(T, P, "2026-11", bugun=bugun)["kesin"] is True                     # kapanış önce
    monkeypatch.setattr(pfs, "kapanis_kaydi", lambda t, p, kod: None)
    r = pfs.donem(T, P, "2026-11", bugun=bugun)
    assert r["ara"] is True and r["kesin"] is False                                     # kapanış yok → ara
    assert pfs.donem(T, P, "2026-12", bugun=bugun)["ara"] is True                       # süren ay: kapanış aranmaz, ara okunur
    with pytest.raises(_Sentinel):
        pfs.donem(T, P, "2026-11", bugun=bugun, taze=True)                              # taze → kayıt yok, hesap
    with pytest.raises(_Sentinel):
        pfs.donem(T, P, "2026-11", bugun=bugun, kapanis_oku=False)                      # gece işi yolu → daima hesap
    monkeypatch.setattr(pfs, "ara_kaydi", lambda t, p, kod: None)
    with pytest.raises(_Sentinel):
        pfs.donem(T, P, "2026-11", bugun=bugun)                                         # kayıt yok → hesap (sayı uydurulmaz)
    monkeypatch.setattr(pfs, "ara_kaydi", lambda t, p, kod: {"durum": "ok", "ara": True, "kesin": False, "meta": {"gorunum": "kalemler"}})
    with pytest.raises(_Sentinel):
        pfs.donem(T, P, "2026-11", bugun=bugun)                                         # görünüm farklı → kayıt kullanılmaz


# ------------------------------------------------------------------------------------------------------------ (a) sapma ara kaydı
def test_sapma_ara_kaydi_okunur_gece_isi_hesaplar(monkeypatch):
    monkeypatch.setattr(sp.pt, "santraller", lambda *a, **k: (_ for _ in ()).throw(_Sentinel()))
    monkeypatch.setattr(pv, "son_sonuc", lambda t, p, tur, kod, azami_yas_saat=36.0: _kayit("sapma", ozet={"program": {"mwh": 1.0}}) if (tur, azami_yas_saat) == ("sapma", 30.0) else None)
    bugun = dt.date(2026, 12, 8)
    r = sp.donem(T, P, "2026-11", bugun=bugun)
    assert r["ara"] is True and r["kesin"] is False and r["kayit"]["tur"] == "sapma" and "kesinleşmez" in r["ara_not"]
    with pytest.raises(_Sentinel):
        sp.donem(T, P, "2026-11", bugun=bugun, kayit_oku=False)                         # gece işi
    with pytest.raises(_Sentinel):
        sp.donem(T, P, "2026-11", uretim="olculen", bugun=bugun)                        # varsayılan dışı üretim girdisi → kayıt kullanılmaz
    with pytest.raises(_Sentinel):
        sp.donem(T, P, "2026-11", bugun=bugun, tarih=dt.date(2026, 11, 15))              # üyelik tarihi verildi → kayıt kullanılmaz


# ------------------------------------------------------------------------------------------------------------ (b) iki aşamalı Genel bakış
def _genel_kur(monkeypatch, cagri):
    monkeypatch.setattr(pv, "portfoy", lambda t, p, g: {"ad": "DEMO", "tur": "ozel", "uyeler": []})
    monkeypatch.setattr(pa.pfs, "donem", lambda *a, **k: {"durum": "ok", "ara": True, "kesin": False, "kayitli": True, "ara_not": "gece", "toplam": {"tutar_tl": 5.0, "nitelik": "senaryo"},
                                                          "net": {"tutar_tl": 5.0, "nitelik": "senaryo"}, "bilesenler": [], "meta": {"hesap_durumu": "kismi"},
                                                          "kayit": {"hesap_zamani": dt.datetime(2026, 12, 8, 1, 5, tzinfo=dt.timezone.utc)}})
    monkeypatch.setattr(pa.sp, "donem", lambda *a, **k: {"durum": "yok"})
    monkeypatch.setattr(pa, "_yarin", lambda *a, **k: cagri.append("yarin") or {"p50": 9.0, "p10": 8.0, "p90": 10.0, "dogrulama": None, "neden": None})
    monkeypatch.setattr(pa, "_eylemler", lambda *a, **k: cagri.append("eylemler") or ([{"kod": "x"}], None))


def test_genel_hafif_agir_hesaplari_okumaz_ek_yalniz_onlari_doner(monkeypatch):
    cagri: list[str] = []
    _genel_kur(monkeypatch, cagri)
    bugun = dt.date(2026, 12, 8)
    h = pa.genel(T, P, None, "nakit", bugun, parca="hafif")
    assert cagri == [] and h["kpi"]["yarin"]["bekliyor"] is True and h["kpi"]["yarin"]["neden"] == "yükleniyor"
    assert h["eylemler"] == [] and h["eylem_notu"] == "Öneriler ayrı yükleniyor" and h["meta"]["parca"] == "hafif"
    assert h["finans"]["kaynak"] == "ara_kayit" and h["finans"]["kesin"] is False and h["finans"]["hesap_zamani"].startswith("2026-12-08T01:05") and h["finans"]["ara_not"] == "gece"
    assert h["sapma_kaynak"] == "donem"
    e = pa.genel(T, P, None, "nakit", bugun, parca="ek")
    assert cagri == ["eylemler", "yarin"] and e["kpi"] == {"yarin": {"p50": 9.0, "p10": 8.0, "p90": 10.0, "dogrulama": None, "neden": None}}
    assert e["eylemler"] == [{"kod": "x"}] and e["meta"]["parca"] == "ek" and "finans" not in e
    cagri.clear()
    tam = pa.genel(T, P, None, "nakit", bugun)
    assert sorted(cagri) == ["eylemler", "yarin"] and tam["kpi"]["yarin"]["p50"] == 9.0 and tam["meta"]["parca"] is None   # tam yanıt değişmedi
    with pytest.raises(ValueError):
        pa.genel(T, P, None, "nakit", bugun, parca="yok")


def test_kaynak_etiketi_kapanis_kesin_donem_kesin_degil(monkeypatch):
    cagri: list[str] = []
    _genel_kur(monkeypatch, cagri)
    bugun = dt.date(2026, 12, 8)
    monkeypatch.setattr(pa.pfs, "donem", lambda *a, **k: {"durum": "ok", "kayitli": True, "kesin": True, "toplam": {"tutar_tl": 5.0, "nitelik": "senaryo"}, "net": {}, "bilesenler": [], "meta": {}})
    f = pa.genel(T, P, None, "nakit", bugun, parca="hafif")["finans"]
    assert f["kaynak"] == "kapanis" and f["kesin"] is True
    monkeypatch.setattr(pa.pfs, "donem", lambda *a, **k: {"durum": "ok", "toplam": {"tutar_tl": 5.0, "nitelik": "senaryo"}, "net": {}, "bilesenler": [], "meta": {}})
    f2 = pa.genel(T, P, None, "nakit", bugun, parca="hafif")["finans"]
    assert f2["kaynak"] == "donem" and f2["kesin"] is False and f2["hesap_zamani"] is None


# ------------------------------------------------------------------------------------------------------------ gece işi + API + web pinleri
def test_gece_isi_api_ve_web_pinleri():
    w = (KOK / "apps" / "worker" / "main.py").read_text(encoding="utf-8")
    assert "donemler.append(onceki)" in w and "kapanis_var = pv.son_sonuc(tid, pid, \"kapanis\", onceki, azami_yas_saat=None) is not None" in w
    assert "o = sp.donem(tid, pid, kod, bugun=bugun, kayit_oku=False)" in w and "if kod == onceki and kapanis_var:" in w
    assert "fk, d_on = hesaplar[onceki]" in w   # kapanış denemesi aynı hesabı yeniden yapmaz
    a = (KOK / "apps" / "api" / "main.py").read_text(encoding="utf-8")
    assert 'parca: str | None = None, claims=Depends(gecerli_kullanici)):' in a and '(f"&parca={parca}" if parca else "")' in a
    assert 'for rol in ("admin", "viewer") for parca in ("hafif", "ek")}' in a   # ısıtıcı iki parçayı da ısıtır
    c = (KOK / "web" / "src" / "api" / "client.ts").read_text(encoding="utf-8")
    assert "portfoyGenelHafif" in c and "portfoyGenelEk" in c
    g = (KOK / "web" / "src" / "features" / "sayfalar" / "portfoy" / "GenelBakis.tsx").read_text(encoding="utf-8")
    assert "gece hesabından (ara, kesinleşmedi)" in g and "kapanış kaydından (kesin)" in g and "Öneriler yükleniyor" in g
    p = (KOK / "web" / "src" / "features" / "sayfalar" / "Portfoyler.tsx").read_text(encoding="utf-8")
    assert "api.portfoyGenelHafif(secili, kod)" in p and "api.portfoyGenelEk(secili, kod)" in p
