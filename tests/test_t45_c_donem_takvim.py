"""T4.5-C (F-02, F-12, D09-02 sunucu tarafı) — dönem çözümü: takvim sonu, «sürüyor mu» ve tamamlanan saat AYRI olgulardır. VERİTABANSIZ.

Beklenenler elle, takvimden yazılmıştır (ürün çıktısından kopyalanmaz). Santral dilimi açıkça verilir; sürecin TZ değişkeni sonucu etkilemez."""
from __future__ import annotations

import os
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from pvquant.ext.platform import finans as fn
from pvquant.services import paylasim_service as ps

IST = "Europe/Istanbul"
ESKI_ALANLAR = {"tur", "kod", "bas", "bit", "bas_utc", "bit_utc", "etiket", "kirpildi", "gun", "saat", "tz"}   # T4.5 öncesi sözlük (taban 6caa704f)


def _utc(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc)


# ------------------------------------------------------------------ F-02 kabul: dönemin son gününde «süren»
def test_aralik_2026_30_ve_31_aralikta_suren_1_ocakta_degil():
    """Eski (taban): 31 Aralık'ta etiket «Aralık 2026» — «süren» yok; oysa dönem 31 Aralık sonuna kadar sürer."""
    a30 = fn.donem_cozumle("2026-12", date(2026, 12, 30), tz=IST)
    a31 = fn.donem_cozumle("2026-12", date(2026, 12, 31), tz=IST)
    o1 = fn.donem_cozumle("2026-12", date(2027, 1, 1), tz=IST)
    assert a30["etiket"] == "Aralık 2026 (süren dönem, bugüne kadar)" and a30["suruyor"] is True and a30["kirpildi"] is True
    assert a31["etiket"] == "Aralık 2026 (süren dönem, bugüne kadar)" and a31["suruyor"] is True, "son gün: gün bitmeden dönem kapanmaz"
    assert a31["kirpildi"] is False and a31["bit"] == date(2027, 1, 1), "kirpildi eski anlamında: son günde pencere zaten takvim sonudur"
    assert o1["etiket"] == "Aralık 2026" and o1["suruyor"] is False and o1["kirpildi"] is False


def test_takvim_sonu_pencere_ve_tam_takvim_saati_ayri_alanlarda_744_tek_basina_hata_degil():
    a30 = fn.donem_cozumle("2026-12", date(2026, 12, 30), tz=IST)
    assert (a30["bit"], a30["gun"], a30["saat"]) == (date(2026, 12, 31), 30, 720), "pencere: bugün dâhil"
    assert (a30["takvim_bit"], a30["takvim_gun"], a30["takvim_saat"]) == (date(2027, 1, 1), 31, 744), "takvim: tam ay"
    a31 = fn.donem_cozumle("2026-12", date(2026, 12, 31), tz=IST)
    assert a31["saat"] == a31["takvim_saat"] == 744 and a31["suruyor"], "son gün: pencere = takvim = 744 saat, dönem yine de sürüyor"
    kapali = fn.donem_cozumle("2026-11", date(2026, 12, 31), tz=IST)
    assert (kapali["saat"], kapali["takvim_saat"], kapali["suruyor"], kapali["kirpildi"]) == (720, 720, False, False)


@pytest.mark.parametrize("kod,son_gun,ertesi,etiket_kok", [
    ("2026-W53", date(2027, 1, 3), date(2027, 1, 4), "2026 53. hafta (28 Aralık – 3 Ocak)"),      # ISO haftası yıl değişimini aşar
    ("2026-Q4", date(2026, 12, 31), date(2027, 1, 1), "2026 4. çeyrek"),
    ("2026", date(2026, 12, 31), date(2027, 1, 1), "2026 yılı"),
    ("2028-02", date(2028, 2, 29), date(2028, 3, 1), "Şubat 2028"),                               # artık gün
    ("2027-02", date(2027, 2, 28), date(2027, 3, 1), "Şubat 2027"),
])
def test_son_gun_suren_ertesi_gun_kapali_hafta_ceyrek_yil_artik_gun(kod, son_gun, ertesi, etiket_kok):
    s = fn.donem_cozumle(kod, son_gun, tz=IST)
    e = fn.donem_cozumle(kod, ertesi, tz=IST)
    assert s["suruyor"] is True and s["kirpildi"] is False and s["etiket"] == etiket_kok + " (süren dönem, bugüne kadar)"
    assert e["suruyor"] is False and e["etiket"] == etiket_kok
    assert s["bit"] == s["takvim_bit"] == ertesi and s["saat"] == s["takvim_saat"]
    onceki = fn.donem_cozumle(kod, son_gun - timedelta(days=1), tz=IST)
    assert onceki["kirpildi"] is True and onceki["suruyor"] is True and onceki["saat"] == s["saat"] - 24


def test_gun_kodu_bugunse_suren_gun_dunse_kapali():
    b = fn.donem_cozumle("2026-12-31", date(2026, 12, 31), tz=IST)
    d = fn.donem_cozumle("2026-12-30", date(2026, 12, 31), tz=IST)
    assert b["etiket"] == "31 Aralık 2026 (süren gün)" and b["suruyor"] and not b["kirpildi"] and b["saat"] == 24
    assert d["etiket"] == "30 Aralık 2026" and not d["suruyor"]


def test_artik_yil_ve_gecersiz_gun():
    assert fn.donem_cozumle("2028-02-29", date(2028, 3, 5), tz=IST)["saat"] == 24
    assert fn.donem_cozumle("2028-02", date(2028, 3, 5), tz=IST)["takvim_saat"] == 29 * 24
    assert fn.donem_cozumle("2027-02", date(2027, 3, 5), tz=IST)["takvim_saat"] == 28 * 24
    for kod in ("2027-02-29", "2026-02-30", "2026-04-31"):
        with pytest.raises(ValueError):
            fn.donem_cozumle(kod, date(2028, 3, 5), tz=IST)


# ------------------------------------------------------------------ yabancı santral: yerel kural ve 23/25 saatlik günler
def test_yabanci_santral_yerel_kurali_korur_23_ve_25_saatlik_gunler():
    kisa = fn.donem_cozumle("2026-03-29", date(2026, 4, 5), tz="Europe/Berlin")
    uzun = fn.donem_cozumle("2026-10-25", date(2026, 11, 5), tz="Europe/Berlin")
    assert (kisa["saat"], uzun["saat"]) == (23, 25) and (kisa["takvim_saat"], uzun["takvim_saat"]) == (23, 25)
    assert kisa["bas_utc"] == _utc(2026, 3, 28, 23) and kisa["bit_utc"] == _utc(2026, 3, 29, 22)
    assert fn.donem_cozumle("2026-03", date(2026, 4, 5), tz="Europe/Berlin")["saat"] == 743
    assert fn.donem_cozumle("2026-10", date(2026, 11, 5), tz="Europe/Berlin")["saat"] == 745
    assert fn.donem_cozumle("2026-03", date(2026, 4, 5), tz=IST)["saat"] == 744, "İstanbul'da yaz saati yok"
    ny = fn.donem_cozumle("2026-03-08", date(2026, 3, 20), tz="America/New_York")
    assert ny["saat"] == 23 and fn.donem_cozumle("2026-11-01", date(2026, 11, 20), tz="America/New_York")["saat"] == 25


def test_bugun_santralin_diliminden_gelir_sunucu_surecinin_dilimi_sonucu_degistirmez(monkeypatch):
    """31 Ara 2026 21:30 UTC: İstanbul ve Tokyo santralinde gün 1 Ocak (Aralık kapandı); New York santralinde hâlâ 31 Aralık (Aralık sürüyor)."""
    an = _utc(2026, 12, 31, 21, 30)

    class _Saat(datetime):
        @classmethod
        def now(cls, tz=None):
            return an.astimezone(tz) if tz else an.replace(tzinfo=None)
    monkeypatch.setattr(fn, "datetime", _Saat)
    eski = os.environ.get("TZ")
    try:
        for surec in ("Europe/Istanbul", "UTC", "Asia/Tokyo", "America/New_York"):
            os.environ["TZ"] = surec
            time.tzset()
            ist = fn.donem_cozumle("2026-12", tz=IST)
            ny = fn.donem_cozumle("2026-12", tz="America/New_York")
            tok = fn.donem_cozumle("2026-12", tz="Asia/Tokyo")
            assert (ist["suruyor"], ist["etiket"]) == (False, "Aralık 2026"), surec
            assert (tok["suruyor"], tok["kirpildi"]) == (False, False), surec
            assert (ny["suruyor"], ny["kirpildi"], ny["saat"]) == (True, False, 744) and "süren dönem" in ny["etiket"], surec
            assert fn.donem_cozumle(None, tz=IST)["kod"] == "2026-12" and fn.donem_cozumle(None, tz="America/New_York")["kod"] == "2026-11", "varsayılan: son tam ay"
            with pytest.raises(ValueError, match="gelecek dönem"):
                fn.donem_cozumle("2027-01", tz="America/New_York")
            assert fn.donem_cozumle("2027-01", tz=IST)["suruyor"] is True
    finally:
        if eski is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = eski
        time.tzset()


# ------------------------------------------------------------------ F-12: hesap anı ve tamamlanan saat
def test_tamamlanan_saat_hesap_anina_kadar_gelecek_saat_eksik_degil():
    d = fn.donem_cozumle("2026-12", date(2026, 12, 31), tz=IST)                       # pencere 744 saat (tam takvim)
    an = datetime(2026, 12, 31, 10, 30, tzinfo=timezone(timedelta(hours=3)))          # hesap anı: son gün 10:30 TSİ
    t = fn.tamamlanan_saat(d, an)
    assert t == 30 * 24 + 10 == 730 and d["saat"] - t == 14, "744 saatin 730'u tamamlandı; 14 saat henüz yaşanmadı (eksik ölçüm değil)"
    assert fn.tamamlanan_saat(d, _utc(2026, 12, 31, 21)) == 744 and fn.tamamlanan_saat(d, _utc(2027, 1, 5)) == 744, "dönem bitince hepsi"
    assert fn.tamamlanan_saat(d, _utc(2026, 11, 30, 20, 59)) == 0 and fn.tamamlanan_saat(d, _utc(2026, 11, 30, 21, 59)) == 0
    assert fn.tamamlanan_saat(d, _utc(2026, 11, 30, 22)) == 1, "saat damgası aralık başıdır: 00:00–01:00 saati 01:00'de tamamlanır"
    assert fn.tamamlanan_saat(d, datetime(2026, 12, 31, 7, 30)) == 730, "naif an UTC sayılır"
    kirpik = fn.donem_cozumle("2026-12", date(2026, 12, 19), tz=IST)                 # pencere 19 gün = 456 saat
    assert kirpik["saat"] == 456 and fn.tamamlanan_saat(kirpik, datetime(2026, 12, 19, 12, tzinfo=timezone(timedelta(hours=3)))) == 18 * 24 + 12
    berlin = fn.donem_cozumle("2026-03-29", date(2026, 3, 29), tz="Europe/Berlin")   # 23 saatlik gün
    assert fn.tamamlanan_saat(berlin, _utc(2026, 3, 29, 12)) == 13 and fn.tamamlanan_saat(berlin, _utc(2026, 3, 30)) == 23


def test_hesap_ani_donem_sozlugunde_yoktur_ayni_gun_icinde_sozluk_degismez():
    """Dönem sözlüğü kayıtlı hesapların girdi özetine girer; her çağrıda değişen an ya da tamamlanan saat içinde OLAMAZ."""
    d = fn.donem_cozumle("2026-12", date(2026, 12, 31), tz=IST)
    assert not any("an" == k or "tamamlanan" in k or "hesap" in k for k in d), sorted(d)
    assert d == fn.donem_cozumle("2026-12", date(2026, 12, 31), tz=IST)


# ------------------------------------------------------------------ geçmiş tutar yeniden yazılmaz: kayıtlı girdi özeti değişmez
def test_takvim_ek_alanlari_girdi_ozetinin_disinda_gecmis_donemin_ozet_sozlugu_tabandakiyle_ayni():
    d = fn.donem_cozumle("2026-10", date(2026, 12, 21), tz=IST)
    assert set(d) - set(fn.DONEM_EK_ALANLAR) == ESKI_ALANLAR and set(fn.DONEM_EK_ALANLAR) <= set(d)
    ozet = {k: str(v) for k, v in d.items() if k not in fn.DONEM_EK_ALANLAR}          # finansal_etki_service ref["sha16"] girdisiyle aynı kural
    assert ozet == {"tur": "ay", "kod": "2026-10", "bas": "2026-10-01", "bit": "2026-11-01", "bas_utc": "2026-09-30 21:00:00+00:00",
                    "bit_utc": "2026-10-31 21:00:00+00:00", "etiket": "Ekim 2026", "kirpildi": "False", "gun": "31", "saat": "744", "tz": IST}
    import inspect

    from pvquant.services import finansal_etki_service as fe
    assert 'for k, v in g["donem"].items() if k not in fn.DONEM_EK_ALANLAR' in inspect.getsource(fe), "özet hesabı ek alanları dışarıda tutar"


# ------------------------------------------------------------------ D09-02 (sunucu): paylaşım bitişi — ZATEN GEÇİYOR, kabul kaydı
def test_paylasim_bitisi_2027_02_29_reddedilir_2028_02_29_gecerli_gun_siniri_iki_yonde():
    b = date(2026, 12, 21)
    assert ps.bitis_dogrula("2028-02-29", b) == "2028-02-29" and ps.bitis_dogrula("", b) is None and ps.bitis_dogrula(None, b) is None
    for kotu in ("2027-02-29", "2026-02-30", "2027-13-01", "2027-2-9", "29.02.2028"):
        with pytest.raises(ValueError, match="bitiş tarihi geçersiz"):
            ps.bitis_dogrula(kotu, b)
    assert ps.bitis_dogrula("2026-12-21", b) == "2026-12-21", "bugün geçerli (o gün dâhil)"
    with pytest.raises(ValueError, match="geçmişte kalamaz"):
        ps.bitis_dogrula("2026-12-20", b)


def test_paylasim_bugunu_piyasa_gunudur_21_utc_de_doner(monkeypatch):
    import pandas as pd
    gercek = pd.Timestamp.now
    for an, beklenen in ((pd.Timestamp("2026-12-31T20:59:59Z"), date(2026, 12, 31)), (pd.Timestamp("2026-12-31T21:00:00Z"), date(2027, 1, 1))):
        monkeypatch.setattr(pd.Timestamp, "now", classmethod(lambda cls, tz=None, _a=an: _a.tz_convert(tz) if tz else _a.tz_localize(None)))
        try:
            assert ps._bugun_piyasa() == beklenen
            if beklenen == date(2027, 1, 1):
                with pytest.raises(ValueError, match="geçmişte kalamaz"):
                    ps.bitis_dogrula("2026-12-31")
                assert ps.bitis_dogrula("2027-01-01") == "2027-01-01"
            else:
                assert ps.bitis_dogrula("2026-12-31") == "2026-12-31"
        finally:
            monkeypatch.setattr(pd.Timestamp, "now", gercek)
