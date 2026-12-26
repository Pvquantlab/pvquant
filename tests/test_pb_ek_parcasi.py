"""14.12.2026 P-B (yetki «P-B portfolio performance optimization — APPROVED»): Genel bakış EK parçası (yarın beklentisi + eylemler) yayın sonrası
yazılan `portfoy_sonuc` kayıtlarından okunur — yalnız `yayin_damgasi` (üyelerin en son tahmin koşusu) birebir eşleşir ve kayıt ≤30 sa tazeyse;
aksi hâlde canlı hesap (güvenli geri dönüş). Aynı fonksiyonların (pt.saatlik kural=program, rv.oneriler) saklanmış çıktısı; sayı uydurulmaz.
Yayın (02:00 UTC) ve gün içi (09:30/15:30 UTC) koşularının ardından `portfoy_yayin_ara` kayıtları yeniler. DB gerekmez."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from pvquant.services import portfoy_alan_service as pa
from pvquant.services import portfoy_varlik_service as pv

KOK = Path(__file__).resolve().parents[1]
T, P = "t", "22222222-2222-2222-2222-222222222222"
BUGUN = dt.date(2026, 12, 8)
DAMGA = "2026-12-08T02:00:16+00:00"
SAATLIK = {"durum": "ok", "kural": "program", "pencere": {"n_saat": 48}, "gunluk": [{"gun": "2026-12-09", "p50_mwh": 991.3, "p10_mwh": 800.0, "p90_mwh": 1100.0}],
           "belirsizlik": {"durum": "dogrulandi", "durum_ad": "Doğrulandı"}}
ONERILER = {"durum": "ok", "gun": "2026-12-09", "oneriler": [{"kod": "b", "tur": "bilgi"}, {"kod": "y", "tur": "eylem"}, {"kod": "o", "tur": "oneri"}, {"kod": "b2", "tur": "bilgi"}]}


def _kayit(sonuc, damga=DAMGA, meta_ek=None):
    return {"id": "k", "hesap_zamani": dt.datetime(2026, 12, 8, 2, 5, tzinfo=dt.timezone.utc), "revizyon_no": 1, "sonuc_json": sonuc, "meta_json": {"yayin_damgasi": damga, **(meta_ek or {})}}


def test_ara_kayit_yalniz_damga_eslesir_ve_taze(monkeypatch):
    sorgu = {}
    def _son(tid, pid, tur, kod, azami_yas_saat=36.0):
        sorgu.update(tur=tur, kod=kod, yas=azami_yas_saat); return _kayit(SAATLIK)
    monkeypatch.setattr(pv, "son_sonuc", _son)
    assert pa._ara_kayit(T, P, "tahmin", "2026-12-08|program", DAMGA) == SAATLIK
    assert sorgu == {"tur": "tahmin", "kod": "2026-12-08|program", "yas": 30.0}
    assert pa._ara_kayit(T, P, "tahmin", "2026-12-08|program", "2026-12-08T09:30:00+00:00") is None   # yeni yayın → kayıt kullanılmaz
    assert pa._ara_kayit(T, P, "tahmin", "2026-12-08|program", None) is None                          # damga hesaplanamadı → canlı
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: _kayit({"durum": "uye_yok"}))
    assert pa._ara_kayit(T, P, "tahmin", "x", DAMGA) is None                                          # ok olmayan kayıt servis edilmez
    monkeypatch.setattr(pv, "son_sonuc", lambda *a, **k: None)
    assert pa._ara_kayit(T, P, "tahmin", "x", DAMGA) is None


def test_yarin_ve_eylemler_ara_kayittan_yoksa_canli(monkeypatch):
    canli: list[str] = []
    monkeypatch.setattr(pa.pt, "saatlik", lambda *a, **k: canli.append("saatlik") or SAATLIK)
    import pvquant.services.portfoy_revizyon_service as rv
    monkeypatch.setattr(rv, "oneriler", lambda *a, **k: canli.append("oneriler") or ONERILER)
    def _son(tid, pid, tur, kod, azami_yas_saat=36.0):
        return _kayit(SAATLIK) if (tur, kod) == ("tahmin", "2026-12-08|program") else (_kayit(ONERILER) if (tur, kod) == ("revizyon", "2026-12-08|yarin") else None)
    monkeypatch.setattr(pv, "son_sonuc", _son)
    y = pa._yarin(T, P, BUGUN, DAMGA)
    assert y["p50"] == 991.3 and y["p10"] == 800.0 and y["dogrulama"] == "dogrulandi" and y["kaynak"] == "ara_kayit" and y["kural"] == "program"
    e, notu = pa._eylemler(T, P, BUGUN, DAMGA)
    assert [x["kod"] for x in e] == ["y", "o", "b"] and notu is None and canli == []     # YAPILACAK › ÖNERİ › BİLGİ, en çok 3; canlı hesap yok
    # damga farklı → canlı hesap, aynı sayılar, kaynak canli
    y2 = pa._yarin(T, P, BUGUN, "başka")
    e2, _ = pa._eylemler(T, P, BUGUN, "başka")
    assert y2["p50"] == 991.3 and y2["kaynak"] == "canli" and [x["kod"] for x in e2] == ["y", "o", "b"] and canli == ["saatlik", "oneriler"]


def test_genel_ek_ve_tam_damgayi_bir_kez_hesaplar(monkeypatch):
    sayac = {"damga": 0}
    monkeypatch.setattr(pa, "yayin_damgasi", lambda t, p, b: sayac.__setitem__("damga", sayac["damga"] + 1) or DAMGA)
    monkeypatch.setattr(pv, "portfoy", lambda t, p, g: {"ad": "DEMO", "tur": "ozel", "uyeler": []})
    monkeypatch.setattr(pa.pfs, "donem", lambda *a, **k: {"durum": "yok"})
    monkeypatch.setattr(pa.sp, "donem", lambda *a, **k: {"durum": "yok"})
    monkeypatch.setattr(pa, "_yarin", lambda t, p, b, damga=None: {"p50": 1.0, "damga_geldi": damga})
    monkeypatch.setattr(pa, "_eylemler", lambda t, p, b=None, damga=None: ([{"kod": "x", "damga_geldi": damga}], None))
    e = pa.genel(T, P, None, "nakit", BUGUN, parca="ek")
    assert sayac["damga"] == 1 and e["kpi"]["yarin"]["damga_geldi"] == DAMGA and e["eylemler"][0]["damga_geldi"] == DAMGA and e["meta"]["yayin_damgasi"] == DAMGA
    pa.genel(T, P, None, "nakit", BUGUN)              # tam: damga bir kez
    assert sayac["damga"] == 2
    h = pa.genel(T, P, None, "nakit", BUGUN, parca="hafif")   # hafif: damga sorgusu yok
    assert sayac["damga"] == 2 and h["kpi"]["yarin"]["bekliyor"] is True


def test_yayin_sonrasi_ara_yaz_damgali_kayit_ve_atlama(monkeypatch):
    yazilan = []
    monkeypatch.setattr(pa, "yayin_damgasi", lambda t, p, b: DAMGA)
    monkeypatch.setattr(pa.pt, "saatlik", lambda *a, **k: SAATLIK)
    import pvquant.services.portfoy_revizyon_service as rv
    monkeypatch.setattr(rv, "oneriler", lambda *a, **k: ONERILER)
    monkeypatch.setattr(pv, "uyelik_anlik", lambda *a, **k: {"n": 2})
    monkeypatch.setattr(pv, "sonuc_kaydet", lambda t, p, tur, donem, sonuc, meta, neden=None: yazilan.append((tur, donem["kod"], meta["yayin_damgasi"], meta["kaynak"])) or "id")
    r = pa.yayin_sonrasi_ara_yaz(T, P, BUGUN)
    assert r == {"damga": DAMGA, "tahmin": "yazıldı", "revizyon": "yazıldı"}
    assert yazilan == [("tahmin", "2026-12-08|program", DAMGA, "yayin_sonrasi"), ("revizyon", "2026-12-08|yarin", DAMGA, "yayin_sonrasi")]
    yazilan.clear()
    monkeypatch.setattr(pa.pt, "saatlik", lambda *a, **k: {"durum": "ok", "pencere": {"n_saat": 0}})   # tahmin saati yok → yazılmaz (uydurma yok)
    monkeypatch.setattr(rv, "oneriler", lambda *a, **k: {"durum": "yok", "not": "üye yok"})
    r2 = pa.yayin_sonrasi_ara_yaz(T, P, BUGUN)
    assert yazilan == [] and r2["tahmin"].startswith("atlandı") and r2["revizyon"] == "atlandı: üye yok"
    monkeypatch.setattr(pa, "yayin_damgasi", lambda t, p, b: None)
    assert pa.yayin_sonrasi_ara_yaz(T, P, BUGUN)["not"] == "yayın koşusu yok"


def test_worker_portfoy_yayin_ara_sonuc_sozlugu_ve_zamanlayici(monkeypatch):
    import apps.worker.main as wm

    class _S:
        def execute(self, *_a, **_k):
            return [("t1",), ("t2",)]
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(wm, "sistem_baglami", lambda: _S())
    monkeypatch.setattr(pv, "portfoyler", lambda tid, tarih=None: [{"id": "p1", "ad": "A"}, {"id": "p2", "ad": "B"}] if tid == "t1" else [])
    monkeypatch.setattr(pa, "yayin_sonrasi_ara_yaz", lambda t, p, b: {"tahmin": "yazıldı", "revizyon": "atlandı: x"} if p == "p1" else {"tahmin": "atlandı", "revizyon": "atlandı"})
    r = wm.portfoy_yayin_ara(bugun=BUGUN)
    assert r == {"durum": "ok", "yazilan": 1, "atlanan": 1, "hatali": [], "gun": "2026-12-08"}
    src = (KOK / "apps" / "worker" / "main.py").read_text(encoding="utf-8")
    assert '_logla_tek("portfoy_yayin_ara", portfoy_yayin_ara)()' in src.split("def gun_ici_tahmin_ve_portfoy")[0].split("def sabah_tahmin_ve_golge")[1]   # yayın → gölge → portföy ara
    assert 'sch.add_job(gun_ici_tahmin_ve_portfoy, "cron", hour=cfg.gun_ici_saatler, minute=30, id="gun_ici_tahmin")' in src
    assert 'sch.add_job(_logla("gun_ici_tahmin", gun_ici_tahmin)' not in src
