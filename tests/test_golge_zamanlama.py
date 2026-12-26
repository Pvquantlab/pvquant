"""08.12.2026 — gölge zamanlama düzeltmesi: yayın koşusu ardından gölge turu tek tetikte; bayrak kapalıyken yok; hata yalıtımı (DB'siz)."""
from __future__ import annotations

import contextlib

from apps.worker import main as wm


def _kayitci(kayit: list):
    def _logla(job, fn):
        def ic():
            kayit.append((job, fn))
        return ic
    return _logla


def test_bayrak_acik_sira_yayin_sonra_golge(monkeypatch):
    kayit: list = []
    monkeypatch.setattr(wm, "_logla", _kayitci(kayit))
    monkeypatch.setattr(wm, "_logla_tek", _kayitci(kayit))   # 14.12 P-B: yayın → gölge → portföy ara kaydı (küresel, _logla_tek)
    monkeypatch.setattr(wm.golge_service, "golge_ayarlari", lambda ayar=None: {"etkin": True})
    wm.sabah_tahmin_ve_golge()
    assert [j for j, _ in kayit] == ["sabah_tahmin", "golge_tahmin", "portfoy_yayin_ara"]
    assert kayit[0][1] is wm.sabah_tahmin and kayit[1][1] is wm.golge_tahmin and kayit[2][1] is wm.portfoy_yayin_ara


def test_bayrak_kapali_golge_yok(monkeypatch):
    kayit: list = []
    monkeypatch.setattr(wm, "_logla", _kayitci(kayit))
    monkeypatch.setattr(wm, "_logla_tek", _kayitci(kayit))
    monkeypatch.setattr(wm.golge_service, "golge_ayarlari", lambda ayar=None: {"etkin": False})
    wm.sabah_tahmin_ve_golge()
    assert [j for j, _ in kayit] == ["sabah_tahmin", "portfoy_yayin_ara"]   # gölge kapalı; portföy ara kaydı yayından bağımsız sürer


def test_hata_yalitimi_gercek_logla(monkeypatch):
    """Gerçek _logla ile: bir santralin yayın hatası ne diğer santrali ne gölgeyi durdurur; jobs_log satırları doğru; istisna dışa sızmaz."""
    santraller = [{"id": "p1", "tenant_id": "t"}, {"id": "p2", "tenant_id": "t"}]
    satirlar: list[dict] = []

    class _S:
        def execute(self, _sql, params):
            satirlar.append(dict(params))

    @contextlib.contextmanager
    def _baglam():
        yield _S()
    monkeypatch.setattr(wm, "_tum_santraller", lambda: santraller)
    monkeypatch.setattr(wm, "sistem_baglami", _baglam)
    monkeypatch.setattr(wm.golge_service, "golge_ayarlari", lambda ayar=None: {"etkin": True})
    golge_cagri: list = []

    def _sabah(plant):
        if plant["id"] == "p1":
            raise RuntimeError("NWP yok")
        return {"durum": "ok", "kosu_id": "k2"}   # Faz 9 P9: iş sonuç sözlüğü döner (None artık 'atlandi' yazar)
    monkeypatch.setattr(wm, "sabah_tahmin", _sabah)
    monkeypatch.setattr(wm, "golge_tahmin", lambda plant: golge_cagri.append(plant["id"]) or {"durum": "ok", "modlar": {}})
    monkeypatch.setattr(wm, "traceback", type("T", (), {"print_exc": staticmethod(lambda: None)}))
    monkeypatch.setattr(wm, "_logla_tek", lambda job, fn: (lambda: None))   # 14.12 P-B: küresel portföy ara kaydı bu testin konusu değil
    wm.sabah_tahmin_ve_golge()
    assert golge_cagri == ["p1", "p2"]
    ozet = [(r["j"], r["p"], r["s"]) for r in satirlar]
    assert ozet == [("sabah_tahmin", "p1", "error"), ("sabah_tahmin", "p2", "ok"), ("golge_tahmin", "p1", "ok"), ("golge_tahmin", "p2", "ok")]


def test_tam_tur_ayni_sarmali_kullanir():
    import inspect
    kaynak = inspect.getsource(wm.tam_tur)
    assert "sabah_tahmin_ve_golge()" in kaynak and 'golge_tahmin)()' not in kaynak


def test_zamanlayici_kaydi_kaynakta():
    """Zamanlayıcı bloğu __main__ altında (çalıştırılamaz); kayıt satırı kaynakta tek ve sarmalı kullanıyor, ayrı golge işi yok."""
    import pathlib
    src = pathlib.Path(wm.__file__).read_text()
    blok = src[src.index('if __name__ == "__main__":'):]
    assert blok.count('sch.add_job(sabah_tahmin_ve_golge, "cron", hour=cfg.worker_hour_forecast, minute=0') == 1
    assert "golge_tahmin" not in blok.replace("sabah_tahmin_ve_golge", "")
