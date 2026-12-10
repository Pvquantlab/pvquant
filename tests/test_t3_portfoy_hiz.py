"""T3 (08.12.2026): Portföy Genel bakış soğuk açılış — kapanış kaydı kuralı, istek içi tekilleme, kaynak etiketi. SAF (DB yok)."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _pf_isi_ortam(monkeypatch, kapanis_var: bool):
    import apps.worker.main as w
    from pvquant.services import portfoy_dsg_service as sd
    from pvquant.services import portfoy_finans_service as pfs
    from pvquant.services import portfoy_sapma_service as sp
    from pvquant.services import portfoy_tahmin_service as pt
    from pvquant.services import portfoy_varlik_service as pv
    yazilan = []
    monkeypatch.setattr(pt, "kapsama", lambda *a, **k: {"durum": "veri_yok"})
    monkeypatch.setattr(sp, "donem", lambda *a, **k: {"durum": "veri_yok"})
    monkeypatch.setattr(sd, "donem", lambda *a, **k: {"durum": "veri_yok"})
    def _donem(tid, pid, kod, **k):
        return {"durum": "ok", "toplam": {"tutar_tl": 1234.5, "nitelik": "x"}, "donem": {"bas": "b", "bit": "e"}, "meta": {"hesap_durumu": "kismi"}}
    monkeypatch.setattr(pfs, "donem", _donem)
    monkeypatch.setattr(pv, "son_sonuc", lambda tid, pid, tur, kod, azami_yas_saat=None: ({"id": "k"} if kapanis_var else None))
    monkeypatch.setattr(pt, "saatlik", lambda *a, **k: {"durum": "veri_yok"})            # kapanış sonrası adımlar (tahmin/revizyon arşivi) DB'siz
    monkeypatch.setattr(pv, "uyelik_anlik", lambda *a, **k: {})
    from pvquant.services import portfoy_revizyon_service as rv
    monkeypatch.setattr(rv, "hazirla", lambda *a, **k: {"durum": "veri_yok"})
    monkeypatch.setattr(pv, "sonuc_kaydet", lambda tid, pid, tur, donem, sonuc, meta, neden=None: yazilan.append((tur, donem["kod"], meta.get("kapanis"))) or "id")
    return w, yazilan


def test_kapanis_kaydi_ayin_ilk_uc_gunune_bagli_degil(monkeypatch):
    """08.12 bulgusu: eski kural yalnız ayın 1–3'ünde kapanış yazıyordu; kaçırılırsa Genel bakış kapanmış ayı her soğuk açılışta anında hesaplıyordu."""
    w, yazilan = _pf_isi_ortam(monkeypatch, kapanis_var=False)
    w._portfoy_isi("t", {"id": "p", "ad": "P", "tur": "toplayici"}, dt.date(2026, 12, 8))     # ayın 8'i
    assert ("kapanis", "2026-11", True) in [(t, k, m) for t, k, m in yazilan]
    w2, yazilan2 = _pf_isi_ortam(monkeypatch, kapanis_var=True)                               # kayıt varsa dokunulmaz (idempotent)
    w2._portfoy_isi("t", {"id": "p", "ad": "P", "tur": "toplayici"}, dt.date(2026, 12, 8))
    assert not any(t == "kapanis" for t, _, _ in yazilan2)


def test_kapanis_hesaplanamadi_ise_yazilmaz(monkeypatch):
    w, yazilan = _pf_isi_ortam(monkeypatch, kapanis_var=False)
    from pvquant.services import portfoy_finans_service as pfs
    monkeypatch.setattr(pfs, "donem", lambda *a, **k: {"durum": "ok", "toplam": {"tutar_tl": None}, "donem": {"bas": "b", "bit": "e"}, "meta": {"hesap_durumu": "hesaplanamadi"}})
    w._portfoy_isi("t", {"id": "p", "ad": "P", "tur": "toplayici"}, dt.date(2026, 12, 8))
    assert not any(t == "kapanis" for t, _, _ in yazilan)                                      # uydurma kapanış yok


def test_istek_icinde_tahmin_sec_ve_artik_gecmisi_tekil(monkeypatch):
    from pvquant.services import bagimsiz_dogrulama_service as bd
    from pvquant.services import istek_onbellegi as _io
    from pvquant.services import portfoy_tahmin_service as pt
    ix = pd.date_range("2026-11-01", periods=48, freq="h", tz="UTC")
    df = pd.DataFrame({"ts_utc": ix, "run_at": ix[0] - pd.Timedelta(hours=6), "run_id": "r1", "p50_kw": 100.0, "p10_kw": 80.0, "p90_kw": 120.0, "etiket": "yayin", "model": "m", "meteo_source": "s", "physics_kw": 90.0})
    okuma = []
    monkeypatch.setattr(bd, "tahmin_oku", _io.tekille("tahmin_oku", lambda t, p, bas, bit: (str(t), str(p), str(bas), str(bit)))(lambda t, p, bas, bit: (okuma.append(p) or (df.copy(), {}))))
    monkeypatch.setattr(bd, "kosu_sec", lambda tahmin, kural, tz, simulasyon=False: tahmin.assign(ufuk_s=1))
    monkeypatch.setattr(bd, "gecmis_olcum_oku", lambda t, p, bas, bit, geriye_gun=0: pd.Series(90.0, index=ix))
    plant = {"id": "p1", "name": "A", "capacity_kwp": 1000.0, "tz": "Europe/Istanbul"}
    bas, bit = ix[0].to_pydatetime(), ix[-1].to_pydatetime()
    with _io.kapsam():
        pt.tahmin_sec("t", plant, bas, bit, "gun_oncesi")
        pt.tahmin_sec("t", plant, bas, bit, "gun_oncesi")   # aynı anahtar → tek okuma
        pt.tahmin_sec("t", plant, bas, bit, "program")                                                           # farklı kural → ayrı seçim ama okuma tekil
        A1, _ = pt.artik_gecmisi("t", [plant], bas, bit, "gun_oncesi")
        A2, _ = pt.artik_gecmisi("t", [plant], bas, bit, "gun_oncesi")
    assert okuma == ["p1"] and A1.equals(A2) and _io.SAYAC["pt.artik_gecmisi:isabet"] >= 1 and _io.SAYAC["pt.tahmin_sec:isabet"] >= 1
    okuma.clear()
    pt.tahmin_sec("t", plant, bas, bit, "gun_oncesi")
    pt.tahmin_sec("t", plant, bas, bit, "gun_oncesi")           # kapsam dışı → tekilleme yok (eski davranış)
    assert okuma == ["p1", "p1"]


def test_genel_kaynak_etiketi_kapanis(monkeypatch):
    from pvquant.services import portfoy_alan_service as pa
    monkeypatch.setattr(pa.pv, "portfoy", lambda t, p, tarih: {"ad": "P", "tur": "toplayici", "uyeler": []})
    fin = {"durum": "ok", "kayitli": True, "toplam": {"tutar_tl": 10.0, "nitelik": "senaryo"}, "net": {"tutar_tl": 10.0}, "bilesenler": [], "meta": {"hesap_durumu": "kismi"}}
    monkeypatch.setattr(pa.pfs, "donem", lambda *a, **k: dict(fin))
    monkeypatch.setattr(pa.sp, "donem", lambda *a, **k: {"durum": "veri_yok"})
    monkeypatch.setattr(pa.kr, "kural", lambda d: SimpleNamespace(belirsiz_2027=False))
    monkeypatch.setattr(pa, "_yarin", lambda *a, **k: {"p50": None})
    monkeypatch.setattr(pa, "_eylemler", lambda *a, **k: ([], None))
    r = pa.genel("t", "p", None, "nakit", dt.date(2026, 12, 8))
    assert r["finans"]["kaynak"] == "kapanis"
    fin["kayitli"] = False
    assert pa.genel("t", "p", None, "nakit", dt.date(2026, 12, 8))["finans"]["kaynak"] == "donem"
