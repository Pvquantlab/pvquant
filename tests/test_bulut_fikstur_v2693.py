"""17.12.2026 (§51, pilot alım sertleştirme C) — beş bulut bağlayıcının ayrıştırıcı sözleşmesi fikstürlerle: alan eşleme, zaman damgası (UTC),
birim dönüşümü, eksik/geçersiz değer, açık hata (sessiz yanlış yorum yok). Fikstür türü tests/fikstur/bulut/KUNYE.md: FusionSolar = arşiv belge
örneği; Solis/Sungrow/SolarEdge/Growatt = ŞEMA-TÜREVLİ SENTETİK. Bu testler gerçek hesap doğrulaması DEĞİLDİR; dış istek yapılmaz."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from pvquant.io.bulut import fusionsolar as fs, growatt as gw, solaredge as se, solis as so, sungrow as sg
from pvquant.io.bulut.temel import BulutHata

F = Path(__file__).parent / "fikstur" / "bulut"


def _yanit(govde, status=200, headers=None):
    def h(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=govde, headers=headers or {}) if not isinstance(govde, (bytes, str)) else httpx.Response(status, content=govde, headers=headers or {})
    return httpx.MockTransport(h)


def _oku(ad):
    return json.load(open(F / ad, encoding="utf-8"))


def test_kunye_dosyasi_turleri_durust():
    k = (F / "KUNYE.md").read_text(encoding="utf-8")
    assert "arşiv" in k and k.count("sentetik") >= 4 and "HAYIR" in k                      # gerçek hesapla doğrulanmadı: açıkça yazılı
    for ad in ("solis_stationDay_sentetik", "sungrow_minuteData_sentetik", "solaredge_energy_sentetik", "growatt_plantPower_sentetik"):
        assert "SENTETİK" in _oku(ad + ".json")["_kaynak"]


# ----------------------------------------------------------------- FusionSolar (arşiv belge örneği) -----------------------------------------------------------------
def test_fusionsolar_arsiv_alan_eslemesi_ve_utc():
    g = _oku("fusionsolar_getKpiStationHour.json")
    b = fs.FusionSolar(bolge="intl", transport=_yanit(g)); b._token = "x"
    out = b.saatlik_ham(["5D02E8B40AD342159AC8D8A2BCD4FAB5"], datetime(2017, 8, 4, tzinfo=timezone.utc))
    assert len(out) == len(g["data"]) and out[0]["ts_utc"].tzinfo is not None and out[0]["ts_utc"] == datetime.fromtimestamp(g["data"][0]["collectTime"] / 1000, tz=timezone.utc)
    assert out[0]["alanlar"]["enerji_kwh_belge"] == g["data"][0]["dataItemMap"]["inverter_power"]   # belgeye göre kWh; birim yorumu bulut_birim_service'te
    assert set(out[0]["alanlar"]) >= {"inverter_power", "ongrid_power", "theory_power", "radiation_intensity", "enerji_kwh_belge"}
    assert fs.FusionSolar.DURUM == "uygulandi_dogrulanmadi"                                       # gerçek hesap etiketi korunur


def test_fusionsolar_eksik_damga_atlanir_ve_hata_acik():
    g = _oku("fusionsolar_getKpiStationHour.json"); g2 = {**g, "data": [{**g["data"][0]}, {"stationCode": "X", "dataItemMap": {}}]}
    del g2["data"][1]["stationCode"]; g2["data"][1].pop("collectTime", None)
    b = fs.FusionSolar(bolge="intl", transport=_yanit(g2)); b._token = "x"
    out = b.saatlik_ham(["X"], datetime(2017, 8, 4, tzinfo=timezone.utc))
    assert len(out) == 1                                                                           # collectTime yok → satır atlandı, uydurulmadı
    b2 = fs.FusionSolar(bolge="intl", transport=_yanit({"success": False, "failCode": 305})); b2._token = "x"
    with pytest.raises(fs.FusionSolarHata):
        b2.saatlik_ham(["X"], datetime(2017, 8, 4, tzinfo=timezone.utc))
    b3 = fs.FusionSolar(bolge="intl", transport=_yanit(b"<html>", 200)); b3._token = "x"
    with pytest.raises(fs.FusionSolarHata, match="JSON"):
        b3.saatlik_ham(["X"], datetime(2017, 8, 4, tzinfo=timezone.utc))


# ------------------------------------------------------------------- Solis (şema-türevli sentetik) -------------------------------------------------------------------
def test_solis_sentetik_kumulatif_fark_guc_ortalamasi_eksik_ve_bozuk(monkeypatch):
    monkeypatch.setattr(so.time, "sleep", lambda *_: None)
    g = _oku("solis_stationDay_sentetik.json")
    b = so.Solis(transport=_yanit(g)); b.giris({"api_id": "k", "api_secret": "s"})
    out = b.saatlik_ham(["4242"], datetime(2025, 6, 15, tzinfo=timezone.utc))
    assert out and all(o["ts_utc"].tzinfo is not None for o in out)
    s10 = next(o for o in out if o["ts_utc"] == datetime(2025, 6, 15, 7, 0, tzinfo=timezone.utc))      # 10:00 TRT = 07:00Z
    assert s10["alanlar"]["n_nokta"] == 6 and s10["alanlar"]["guc_kw_ort"] is not None                 # 6 eksik güç noktası sayılmadı (None → atlandı)
    s12 = next(o for o in out if o["ts_utc"] == datetime(2025, 6, 15, 9, 0, tzinfo=timezone.utc))      # 12:00 TRT: sayaç fark'ı kWh (kümülatif farkı)
    assert s12["alanlar"]["enerji_kwh_belge"] is not None and abs(s12["alanlar"]["enerji_kwh_belge"] - s12["alanlar"]["guc_kw_ort"]) / s12["alanlar"]["guc_kw_ort"] < 0.15
    toplam = sum(o["alanlar"]["enerji_kwh_belge"] or 0 for o in out)
    assert 0 < toplam <= g["data"]["records"][-1]["produceEnergy"] + 1e-6                               # kütle: saatlik farklar günlük kümülatifi aşmaz
    b2 = so.Solis(transport=_yanit({"success": False, "code": "2601", "msg": "auth"})); b2.giris({"api_id": "k", "api_secret": "s"})
    with pytest.raises(BulutHata):
        b2.saatlik_ham(["4242"], datetime(2025, 6, 15, tzinfo=timezone.utc))
    with pytest.raises(BulutHata, match="yazma"):
        b2._post(next(iter(so.YASAK_YOLLAR)), {})                                                      # yalnız okur: yazma ucu reddedilir


# ------------------------------------------------------------------ Sungrow (şema-türevli sentetik) ------------------------------------------------------------------
def test_sungrow_sentetik_wh_to_kwh_ve_tire_eksik():
    g = _oku("sungrow_minuteData_sentetik.json")
    b = sg.Sungrow(bolge="eu", transport=_yanit(g)); b.giris({"appkey": "a", "access_key": "b", "access_token": "t"})
    out = b.saatlik_ham(["1001"], datetime(2025, 6, 15, tzinfo=timezone.utc))
    assert out and all(o["kimlik"] == "1001" and o["ts_utc"].tzinfo is not None for o in out)
    s11 = next(o for o in out if o["ts_utc"] == datetime(2025, 6, 15, 8, 0, tzinfo=timezone.utc))      # 11:00 TRT: güç "--" → ort None, enerji sayaçtan
    assert s11["alanlar"]["guc_w_ort"] is None and s11["alanlar"]["enerji_kwh_belge"] is not None
    s13 = next(o for o in out if o["ts_utc"] == datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc))
    assert 0.9 < s13["alanlar"]["enerji_kwh_belge"] / (s13["alanlar"]["guc_w_ort"] / 1000.0) < 1.1          # Wh→kWh ve W→kW tutarlı
    b2 = sg.Sungrow(bolge="eu", transport=_yanit({"result_code": "E00000", "result_msg": "x"})); b2.giris({"appkey": "a", "access_key": "b", "access_token": "t"})
    with pytest.raises(BulutHata):
        b2.saatlik_ham(["1001"], datetime(2025, 6, 15, tzinfo=timezone.utc))


# ----------------------------------------------------------------- SolarEdge (şema-türevli sentetik) -----------------------------------------------------------------
def test_solaredge_sentetik_degerler_eksik_korunur_ve_429_acik():
    g = _oku("solaredge_energy_sentetik.json")
    b = se.SolarEdge(transport=_yanit(g)); b.giris({"api_anahtari": "k"})
    out = b.saatlik_ham(["77"], datetime(2025, 6, 15, tzinfo=timezone.utc))
    assert len(out) == 24 and all(o["ts_utc"].tzinfo is not None for o in out)
    s13 = next(o for o in out if o["ts_utc"] == datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc))      # 13:00 TRT null → None (sıfır DEĞİL)
    assert s13["alanlar"]["enerji_kwh_belge"] is None and s13["alanlar"]["enerji_kwh"] is None
    assert sum(1 for o in out if o["alanlar"]["enerji_kwh_belge"] == 0.0) >= 8                        # gece geçerli sıfırlar korunur
    b2 = se.SolarEdge(transport=_yanit({}, 429, {"x-ratelimit-remaining-minute": "0", "retry-after": "30"})); b2.giris({"api_anahtari": "k"})
    with pytest.raises(BulutHata, match="429"):
        b2.saatlik_ham(["77"], datetime(2025, 6, 15, tzinfo=timezone.utc))


# ------------------------------------------------------------------ Growatt (şema-türevli sentetik) ------------------------------------------------------------------
def test_growatt_sentetik_saatlik_ortalama_ve_hata_kodu():
    g = _oku("growatt_plantPower_sentetik.json")
    b = gw.Growatt(bolge="intl", transport=_yanit(g)); b.giris({"token": "t"})
    out = b.saatlik_ham(["77"], datetime(2025, 6, 15, tzinfo=timezone.utc))
    assert out and all(o["ts_utc"].tzinfo is not None for o in out)
    s14 = next(o for o in out if o["ts_utc"] == datetime(2025, 6, 15, 11, 0, tzinfo=timezone.utc))      # 14:00 TRT: 2 eksik nokta → n_nokta 10
    assert s14["alanlar"]["n_nokta"] == 10 and s14["alanlar"]["guc_kw_ort"] > 0
    assert "enerji_kwh_belge" not in s14["alanlar"]                                                   # Growatt enerji sayaçı bu uçta yok — uydurulmaz
    b2 = gw.Growatt(bolge="intl", transport=_yanit({"error_code": 10011, "error_msg": "token"})); b2.giris({"token": "t"})
    with pytest.raises(BulutHata):
        b2.saatlik_ham(["77"], datetime(2025, 6, 15, tzinfo=timezone.utc))
