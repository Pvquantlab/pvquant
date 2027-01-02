"""Paket 5 (D06-01, D06-05, D11-01, D11-02, D06-02) — veri yükleme: saf testler (veritabanı yok). GERÇEK ayrıştırıcı (ingest_file / preview_file).

Kaynak: KANIT/D06_12/06_Olcum (Z03–Z07, T04–T05, Y02–Y04) ve 11_Ilk_Musteri (tarih/saat ayrı sütun, boş dosya). Yalnız sentetik veri.
Beklenenler bağımsız hesaplanır: zamanlar pandas ile ayrıca üretilir, toplamlar girdiden alınır; ürün çıktısından kopyalanmaz."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.io.ingestion.pipeline import MappingFailedError, ingest_file, preview_file
from pvquant.io.ingestion.transform import DuplicateTimestampsError, OlcumSatiriYokError, parse_timestamps
from pvquant.services import ingest_service
from pvquant.services import yanit_onbellegi as yo

KUNYE = dict(capacity_kwp=1000.0, latitude=37.87, longitude=32.49)
SAATLER_UTC = ["2026-06-30 07:00", "2026-06-30 08:00", "2026-06-30 09:00", "2026-06-30 10:00", "2026-06-30 11:00", "2026-06-30 12:00"]   # İstanbul 10:00–15:00
A = [100, 200, 0, 400, 300, 100]


def _yaz(tmp, ad, metin):
    y = tmp / ad
    y.write_text(metin, encoding="utf-8")
    return str(y)


def _oku(yol, tz="UTC", **kw):
    return ingest_file(yol, source_timezone=tz, **KUNYE, **kw)


def _damga(r):
    return [t.strftime("%Y-%m-%d %H:%M") for t in r.data.index]


def _guc(r):
    return [None if pd.isna(v) else float(v) for v in r.data["power_kw"]]


# ------------------------------------------------------------------ D06-01: saat dilimi ekli damga
@pytest.mark.parametrize("bicim", ["%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S+00:00", "%Y-%m-%d %H:%M:%S+0000", "yerel+03:00", "yerel-gun-once+03:00"])
@pytest.mark.parametrize("form_tz", ["UTC", "Europe/Istanbul"])
def test_dilim_ekli_damga_dogru_ana_oturur_form_secimi_ne_olursa_olsun(tmp_path, bicim, form_tz):
    """Z, +00:00 ve +03:00 ekli damga aynı mutlak saatlere oturur; formdaki dilim seçimi sonucu DEĞİŞTİRMEZ (ek önce gelir). Eski: TypeError."""
    def yaz(t):
        t = pd.Timestamp(t)
        if bicim == "yerel+03:00":
            return (t + pd.Timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S+03:00")
        if bicim == "yerel-gun-once+03:00":
            return (t + pd.Timedelta(hours=3)).strftime("%d.%m.%Y %H:%M+03:00")
        return t.strftime(bicim)
    r = _oku(_yaz(tmp_path, "z.csv", "ts_utc,power_kw\n" + "".join(f"{yaz(t)},{g}\n" for t, g in zip(SAATLER_UTC, A))), tz=form_tz)
    assert _damga(r) == SAATLER_UTC and _guc(r) == [float(x) for x in A] and str(r.data.index.tz) == "UTC"
    assert r.transform.dilim_ekli_satir == 6 and r.transform.dilimsiz_satir == 0 and r.report.warnings == []


def test_dilimsiz_satir_belgeli_santral_zamanini_kullanir_karisik_dosyada_her_satir_kendi_kuraliyla(tmp_path):
    """Karışık dosya: ekli satırlar damgadaki dilimle, eki olmayanlar dosya/santral dilimiyle (Europe/Istanbul) çözülür; durum karnede söylenir."""
    satir = ["2026-06-30T07:00:00Z,100", "2026-06-30 11:00,200", "2026-06-30T12:00:00+03:00,0", "2026-06-30 13:00,400", "2026-06-30T11:00:00+00:00,300", "2026-06-30 15:00,100"]
    r = _oku(_yaz(tmp_path, "k.csv", "ts_utc,power_kw\n" + "\n".join(satir) + "\n"), tz="Europe/Istanbul")
    assert _damga(r) == SAATLER_UTC and _guc(r) == [float(x) for x in A]
    assert r.transform.dilim_ekli_satir == 3 and r.transform.dilimsiz_satir == 3
    assert any("kendi saat dilimini taşıyor" in u and "Europe/Istanbul" in u for u in r.report.warnings)


def test_farkli_ekler_ayni_dosyada_ve_ikinci_kez_yerellestirme_yok():
    idx, dst = parse_timestamps(pd.Series(["2026-03-29T00:30:00Z", "2026-03-29T03:30:00+02:00", "2026-03-29T04:30:00+03:00", "2026-03-29 05:30"]), "Europe/Istanbul")
    beklenen = pd.DatetimeIndex(["2026-03-29 00:30", "2026-03-29 01:30", "2026-03-29 01:30", "2026-03-29 02:30"], tz="UTC")
    assert list(idx) == list(beklenen) and str(idx.tz) == "UTC" and not dst.any()


def test_yalin_damga_yolu_degismedi_utc_ve_yerel(tmp_path):
    """Eki olmayan dosyada eski davranış aynen: UTC seçilirse UTC, yerel seçilirse yerel → UTC (KANIT Z01)."""
    yerel = [(pd.Timestamp(t) + pd.Timedelta(hours=3)).strftime("%Y-%m-%d %H:%M") for t in SAATLER_UTC]
    a = _oku(_yaz(tmp_path, "u.csv", "ts_utc,power_kw\n" + "".join(f"{t},{g}\n" for t, g in zip(SAATLER_UTC, A))), tz="UTC")
    b = _oku(_yaz(tmp_path, "y.csv", "ts_utc,power_kw\n" + "".join(f"{t},{g}\n" for t, g in zip(yerel, A))), tz="Europe/Istanbul")
    assert _damga(a) == _damga(b) == SAATLER_UTC and a.transform.dilim_ekli_satir == 0 and a.transform.dilimsiz_satir == 6 and a.report.warnings == []


def test_tarih_sonundaki_eksi_iki_hane_dilim_eki_sanilmaz():
    idx, _ = parse_timestamps(pd.Series(["2026-06-30", "2026-07-01"]), "UTC")
    assert [t.strftime("%Y-%m-%d %H:%M") for t in idx] == ["2026-06-30 00:00", "2026-07-01 00:00"]


def test_onizleme_ve_kayit_ayni_dosyada_ayni_sonucu_verir_Z_ekli(tmp_path):
    """Eski: önizleme geçiyor, kayıt TypeError ile düşüyordu (KANIT Z04)."""
    y = _yaz(tmp_path, "z.csv", "ts_utc,power_kw\n" + "".join(f"{pd.Timestamp(t).strftime('%Y-%m-%dT%H:%M:%SZ')},{g}\n" for t, g in zip(SAATLER_UTC, A)))
    pv = preview_file(y)
    assert pv.mapping.timestamp == "ts_utc" and pv.mapping.power == "power_kw" and sum(_guc(_oku(y))) == 1100.0


# ------------------------------------------------------------------ D11-01: ayrı tarih ve saat sütunu
def _uc_gun(bas="2026-12-17"):
    ix = pd.date_range(bas, periods=72, freq="h", tz="Europe/Istanbul")
    s = ix.hour.values
    guc = np.round(600 * np.clip(np.sin(np.pi * (s - 8) / 9.0), 0, None) * ((s >= 9) & (s <= 16)), 1)
    return ix, guc


def test_tarih_ve_SS_DD_saat_sutunu_72_ornek_72_ayri_saat(tmp_path):
    """KANIT/11: «Tarih;Saat;Aktif Güç (kW)», 72 satır. Eski: «cihaz bazlı» freni; 'sum' ile günde TEK satır (3 satır, 3.402,8 kW kapasite üstü)."""
    ix, guc = _uc_gun()
    y = _yaz(tmp_path, "o.csv", "Tarih;Saat;Aktif Güç (kW)\n" + "".join(f"{t:%d.%m.%Y};{t:%H:%M};{str(v).replace('.', ',')}\n" for t, v in zip(ix, guc)))
    pv = preview_file(y)
    assert pv.mapping.timestamp == "timestamp" and any("birleştirildi" in n for n in pv.notes)
    r = _oku(y, tz="Europe/Istanbul")
    assert len(r.data) == 72 and r.data.index.is_unique and list(r.data.index) == list(ix.tz_convert("UTC"))
    assert r.report.n_rows_valid == 72 and r.transform.rows_per_timestamp == 1.0 and r.transform.source_timestep_minutes == 60
    assert float(r.data["power_kw"].sum()) == pytest.approx(float(guc.sum())) and float(r.data["power_kw"].max()) == pytest.approx(float(guc.max()))
    gunluk = r.data["power_kw"].groupby(r.data.index.tz_convert("Europe/Istanbul").date).sum()
    assert [round(float(v), 1) for v in gunluk] == [round(float(guc[i * 24:(i + 1) * 24].sum()), 1) for i in range(3)], "gün sınırları yerel takvimde aynı"


@pytest.mark.parametrize("baslik,yaz", [("date,hour,power_kw", lambda t: f"{t:%Y-%m-%d},{t.hour}"), ("Tarih,Saat (TSİ),power_kw", lambda t: f"{t:%d.%m.%Y},{t:%H:%M:%S}"),
                                        ("Tarih,Zaman,power_kw", lambda t: f"{t:%Y-%m-%d} 00:00:00,{t.hour:d}:{t.minute:02d}")])
def test_sayisal_ve_metin_saat_bicimleri_ayni_sonuc(tmp_path, baslik, yaz):
    ix, guc = _uc_gun()
    r = _oku(_yaz(tmp_path, "o.csv", baslik + "\n" + "".join(f"{yaz(t)},{v}\n" for t, v in zip(ix, guc))), tz="Europe/Istanbul")
    assert len(r.data) == 72 and list(r.data.index) == list(ix.tz_convert("UTC")) and float(r.data["power_kw"].sum()) == pytest.approx(float(guc.sum()))


@pytest.mark.parametrize("saat_yaz", [lambda h: str(h), lambda h: f"{h:02d}:00"])
def test_saat_sonu_etiketi_1_24_iki_bicimde_de_bir_saat_geri(tmp_path, saat_yaz):
    """1–24 (ya da 01:00–24:00), 0 yok → saat SONU etiketi: 24 = aynı günün 23:00–24:00 aralığı. Künyeye yazılır (v2.599 kuralı, iki biçimde aynı)."""
    deger = [0] * 10 + A + [0] * 8
    y = _yaz(tmp_path, "s.csv", "date,hour,power_kw\n" + "".join(f"2026-06-30,{saat_yaz(h)},{v}\n" for h, v in zip(range(1, 25), deger)))
    r = _oku(y, tz="Europe/Istanbul")
    assert r.transform.kaynak_damga_tipi == "aralik_sonu" and r.transform.damga_duzeltme == "saat-1" and len(r.data) == 24
    assert _damga(r)[0] == "2026-06-29 21:00" and _damga(r)[-1] == "2026-06-30 20:00"                       # 30 Haz 00:00–23:00 TSİ
    assert float(r.data.loc[pd.Timestamp("2026-06-30 10:00", tz="UTC"), "power_kw"]) == 400.0 and float(r.data["power_kw"].sum()) == 1100.0


@pytest.mark.parametrize("saat_yaz", [lambda h: str(h), lambda h: f"{h:02d}:00"])
def test_belirsiz_gun_sonu_tahmin_yurutulmez_aciklamali_durur(tmp_path, saat_yaz):
    """Aynı dosyada hem 24 hem ertesi günün 0'ı: ikisi aynı ana düşer. Eski: 24 aynı günün başına yığılır, «cihaz bazlı» denirdi."""
    sat = [f"2026-06-30,{saat_yaz(h)},10" for h in range(0, 25)] + [f"2026-07-01,{saat_yaz(h)},10" for h in range(0, 24)]
    y = _yaz(tmp_path, "b.csv", "date,hour,power_kw\n" + "\n".join(sat) + "\n")
    with pytest.raises(ValueError, match="gün sonu belirsiz") as e:
        _oku(y, tz="Europe/Istanbul")
    assert not isinstance(e.value, DuplicateTimestampsError) and "30.06.2026" in str(e.value)
    with pytest.raises(ValueError, match="gün sonu belirsiz"):
        preview_file(y)                                                                                    # önizleme aynı şeyi söyler


def test_dosya_sonundaki_tek_24_ertesi_gunun_sifiridir_cakisma_yoksa(tmp_path):
    """0–23 düzenli dosyanın son satırı 24:00 (kapanış damgası) ve ertesi gün satırı yok: 24 → ertesi gün 00:00 (tek sütunlu «…24:00» kuralı)."""
    sat = [f"2026-06-30,{h:02d}:00,10" for h in range(0, 24)] + ["2026-06-30,24:00,7"]
    r = _oku(_yaz(tmp_path, "s.csv", "date,hour,power_kw\n" + "\n".join(sat) + "\n"), tz="UTC")
    assert len(r.data) == 25 and r.data.index.is_unique and _damga(r)[-1] == "2026-07-01 00:00" and r.transform.kaynak_damga_tipi == "aralik_basi"


def test_saati_bos_satir_gece_yarisina_yazilmaz_sayilir(tmp_path):
    """Eski `fillna(0)`: saati boş satır sessizce 00:00'a yazılıyordu. Yeni: zamanı okunamayan satır olarak sayılır, seriye girmez."""
    sat = [f"2026-06-30,{h},{10 + h}" for h in range(0, 24)]
    sat[5] = "2026-06-30,,999"
    r = _oku(_yaz(tmp_path, "s.csv", "date,hour,power_kw\n" + "\n".join(sat) + "\n"), tz="UTC")
    assert len(r.data) == 23 and 999.0 not in set(r.data["power_kw"].dropna()) and float(r.data.iloc[0]["power_kw"]) == 10.0
    assert r.transform.zamani_okunamayan_satir == 1 and any("1 satırın zamanı" in u for u in r.report.warnings)


def test_okunamayan_saat_sutunu_gune_yigilmaz_aciklamali_durur(tmp_path):
    """Saat sütunu adından belli ama değerleri okunamıyor («9-10 arası»): eskiden satırlar tarihe yığılır, 'sum' ile günde tek satır kalırdı."""
    sat = [f"30.06.2026;{h}-{h + 1} arası;10" for h in range(0, 24)]
    y = _yaz(tmp_path, "s.csv", "Tarih;Saat;Aktif Güç (kW)\n" + "\n".join(sat) + "\n")
    for kw in ({}, {"duplicate_policy": "sum"}):
        with pytest.raises(ValueError, match="saat sütunu okunamadı") as e:
            _oku(y, tz="Europe/Istanbul", **kw)
        assert not isinstance(e.value, DuplicateTimestampsError) and "«Saat»" in str(e.value)


def test_on_bes_dakikalik_tarih_saat_dosyasi_saatlige_iner(tmp_path):
    q = pd.date_range("2026-06-30 10:00", periods=8, freq="15min")
    r = _oku(_yaz(tmp_path, "q.csv", "Tarih;Saat;Aktif Güç (kW)\n" + "".join(f"{t:%d.%m.%Y};{t:%H:%M};{v}\n" for t, v in zip(q, [400, 420, 380, 400, 300, 300, 300, 300]))), tz="UTC")
    assert _guc(r) == [400.0, 300.0] and list(r.data["kapsama_dk"]) == [60, 60] and r.transform.source_timestep_minutes == 15


def test_cihaz_bazli_gercek_dosyanin_kurallari_korunur(tmp_path):
    """Saat sütunu OLMAYAN, damga başına çok satırlı dosya hâlâ «cihaz bazlı» frenine gider; topla/ortala seçimi aynen çalışır."""
    sat = [f"{t},{inv},{g * pay}" for t, g in zip(SAATLER_UTC, A) for inv, pay in (("INV-1", 0.4), ("INV-2", 0.6))]
    y = _yaz(tmp_path, "c.csv", "timestamp,cihaz,power_kw\n" + "\n".join(sat) + "\n")
    with pytest.raises(DuplicateTimestampsError) as e:
        _oku(y)
    assert e.value.ratio == 2.0 and "cihaz/invertör bazlı" in str(e.value)
    assert _guc(_oku(y, duplicate_policy="sum")) == pytest.approx([float(x) for x in A]) and _guc(_oku(y, duplicate_policy="mean")) == pytest.approx([x / 2 for x in A])
    # tarih + saat + cihaz: birleştirme saatleri ayırır, cihaz satırları yine frene gider (günlük toplama çökmez)
    ix, guc = _uc_gun()
    sat2 = [f"{t:%d.%m.%Y};{t:%H:%M};{inv};{v * pay}" for t, v in zip(ix, guc) for inv, pay in (("A", 0.4), ("B", 0.6))]
    y2 = _yaz(tmp_path, "c2.csv", "Tarih;Saat;Cihaz;Aktif Güç (kW)\n" + "\n".join(sat2) + "\n")
    with pytest.raises(DuplicateTimestampsError) as e2:
        _oku(y2, tz="Europe/Istanbul")
    assert e2.value.timestamps == 72 and e2.value.ratio == 2.0
    r = _oku(y2, tz="Europe/Istanbul", duplicate_policy="sum")
    assert len(r.data) == 72 and float(r.data["power_kw"].sum()) == pytest.approx(float(guc.sum()))


def test_saat_gibi_adlandirilmis_ama_saat_olmayan_sutun_birlestirilmez(tmp_path):
    """«Saatlik Üretim (kWh)» (değerleri 0–24 arası olabilir) ya da «Çalışma Süresi» saat sütunu DEĞİLDİR: tarihle birleştirilmez."""
    from pvquant.io.ingestion.pipeline import _saat_adi_mi, _tarih_saat_birlestir
    assert [_saat_adi_mi(a) for a in ("Saat", "SAAT (TSİ)", "hour_ending", "Zaman", "Time", "Saatlik Üretim (kWh)", "Çalışma Süresi", "saat sayısı", "timestamp_local")] \
        == [True, True, True, True, True, False, False, False, False]
    df = pd.DataFrame({"Tarih": ["30.06.2026"] * 4, "Saatlik Üretim (kWh)": ["3", "12", "20", "7"], "Çalışma Süresi": ["00:45", "01:00", "00:30", "01:00"]})
    cikti = _tarih_saat_birlestir(df)
    assert list(cikti.columns) == list(df.columns) and "tarih_saat_birlesim" not in cikti.attrs and "tarih_saat_hata" not in cikti.attrs


def test_gunluk_ozet_dosyasi_eskisi_gibi_kabul_edilir(tmp_path):
    y = _yaz(tmp_path, "g.csv", "date,energy_kwh\n" + "".join(f"2026-06-{g:02d},{4000 + g}\n" for g in range(1, 11)))
    r = _oku(y, tz="Europe/Istanbul")
    assert len(r.data) == 10 and set(r.data["flag"]) == {"gunluk_ozet"}
    ingest_service.kullanilabilir_satir_denetle(r.data)                                                    # günlük özet kullanılabilir sayılır (aylık toplam)


# ------------------------------------------------------------------ D11-02, D06-05: boş / okunamayan
def test_yalniz_baslik_satiri_onizleme_ve_kayit_ayni_aciklama(tmp_path):
    y = _yaz(tmp_path, "b.csv", "zaman,guc\n")
    for cagri in (lambda: preview_file(y), lambda: _oku(y)):
        with pytest.raises(ValueError, match="yalnız başlık satırı var") as e:
            cagri()
        assert isinstance(e.value, OlcumSatiriYokError) and e.value.neden == "bos"


def test_bos_dosya_aciklamali_hata(tmp_path):
    y = _yaz(tmp_path, "bos.csv", "")
    for cagri in (lambda: preview_file(y), lambda: _oku(y)):
        with pytest.raises((ValueError, MappingFailedError)) as e:
            cagri()
        assert not isinstance(e.value, MappingFailedError) or e.value.columns == []                        # API bunu «dosya boş» 422'sine çevirir


def test_hicbir_zaman_okunamiyorsa_aciklamali_hata(tmp_path):
    """Otomatik eşleme böyle bir sütunu zaman saymaz (eşleme sihirbazına gider); kullanıcı sihirbazda o sütunu zaman diye seçerse
    eskiden boş seri üzerinde hata → 500. Yeni: açıklamalı hata, hangi sütun ve örnek değerle."""
    from pvquant.io.ingestion.contracts import ColumnMapping
    from pvquant.io.ingestion.detection import detect_file_format
    y = _yaz(tmp_path, "z.csv", "zaman,guc\n" + "".join(f"saat {i},{10 * i}\n" for i in range(1, 7)))
    with pytest.raises(MappingFailedError):
        _oku(y)
    with pytest.raises(OlcumSatiriYokError, match="hiçbir değer tarih ve saat olarak okunamadı") as e:
        _oku(y, file_format=detect_file_format(y), mapping=ColumnMapping(timestamp="zaman", power="guc"))
    assert e.value.neden == "zaman" and "«zaman»" in str(e.value) and "saat 1" in str(e.value)


def test_zamani_okunamayan_tek_satir_sayilir_ve_soylenir(tmp_path):
    """KANIT T04/T05 (D06-05): eskiden satır sayılmadan düşüyor, karne «5 satır okundu» diyordu."""
    y = _yaz(tmp_path, "g.csv", "ts_utc,power_kw\n2026-06-30 07:00,100\n2026-06-30 08:00,200\nbozuk tarih,999\n2026-06-30 10:00,400\n2026-06-30 11:00,300\n2026-06-30 12:00,100\n")
    r = _oku(y)
    assert len(r.data) == 5 and r.transform.zamani_okunamayan_satir == 1 and r.transform.dst_yok_saat_satiri == 0
    assert r.report.warnings == ["1 satırın zamanı tarih ve saat olarak okunamadı; bu satırlar alınmadı."]


def test_sifir_kullanilabilir_satir_yazilmadan_once_aciklamali_hata(tmp_path):
    """Dosya okunur ama hiçbir satır kullanılamaz (hepsi kapasite üstü): yazma öncesi denetim açıklamayla durur. Kısmi dosya kabul edilir."""
    y = _yaz(tmp_path, "k.csv", "ts_utc,power_kw\n" + "".join(f"{t},{5000 + i}\n" for i, t in enumerate(SAATLER_UTC)))
    r = _oku(y)
    assert r.report.n_rows_valid == 0 and set(r.data["flag"]) == {"over_capacity"}
    with pytest.raises(ingest_service.KullanilabilirSatirYokError, match="6 satırın hiçbiri kullanılabilir ölçüm değil") as e:
        ingest_service.kullanilabilir_satir_denetle(r.data)
    assert "kapasite üstü değer: 6" in str(e.value) and "Hiçbir şey kaydedilmedi" in str(e.value) and "birim" in str(e.value)
    kismi = _oku(_yaz(tmp_path, "p.csv", "ts_utc,power_kw\n2026-06-30 07:00,100\n2026-06-30 08:00,abc\n2026-06-30 10:00,-50\n2026-06-30 11:00,5000\n2026-06-30 12:00,100\n"))
    assert list(kismi.data["flag"]) == ["valid", "unparseable", "negative_power", "over_capacity", "valid"]
    ingest_service.kullanilabilir_satir_denetle(kismi.data)                                                # kısmi dosya: bugünkü güvenli politika aynen


def test_yukle_ve_kaydet_sifir_kullanilabilir_satirda_veritabanina_hic_dokunmaz(tmp_path, monkeypatch):
    y = _yaz(tmp_path, "k.csv", "ts_utc,power_kw\n" + "".join(f"{t},-{500 + i}\n" for i, t in enumerate(SAATLER_UTC)))
    r = _oku(y)

    def _dokunma(*a, **k):
        raise AssertionError("veritabanı oturumu açılmamalıydı")
    monkeypatch.setattr(ingest_service, "tenant_baglami", _dokunma)
    with pytest.raises(ValueError, match="negatif güç: 6"):
        ingest_service.yukle_ve_kaydet("k", "p", "k.csv", source_timezone="UTC", hazir_sonuc=r, **KUNYE)


# ------------------------------------------------------------------ D06-02: önbellek geçersizliği (sahte damga; gerçek önbellek kodu)
@pytest.fixture
def onbellek(tmp_path, monkeypatch):
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK", "1")
    monkeypatch.setenv("PVQ_YANIT_ONBELLEK_DIZIN", str(tmp_path / "onb"))
    yo.temizle()
    from pvquant.services import damga_service as ds
    durum = {"damga": {("k1", "s1"): 1, ("k2", "s2"): 1}, "okuma": {"k1": 0, "k2": 0}, "veri": {"k1": 1100.0, "k2": 500.0}}

    def hesapla(t, p):
        durum["okuma"][str(t)] += 1
        return {"son_scada": "2026-06-30T12:00:00", "son_scada_yukleme": durum["damga"][(str(t), str(p))]}
    monkeypatch.setattr(ds, "hesapla", hesapla)
    yield durum
    yo.temizle()


def test_gecersiz_kil_damga_hatirlamasini_ve_bayat_yaniti_yalniz_o_kurulus_icin_dusurur(onbellek):
    d = onbellek
    uret1 = lambda: {"toplam_kwh": d["veri"]["k1"]}   # noqa: E731
    uret2 = lambda: {"toplam_kwh": d["veri"]["k2"]}   # noqa: E731
    assert yo.getir("k1", "s1", "ozet", uret1) == {"toplam_kwh": 1100.0} and yo.getir("k2", "s2", "ozet", uret2) == {"toplam_kwh": 500.0}
    okuma = dict(d["okuma"])
    # ölçüm düzeltildi: veri ve damga (yükleme partisi) değişti; SON zaman damgası aynı
    d["veri"]["k1"] = 1150.0; d["damga"][("k1", "s1")] = 2
    # işaret yokken: 5 sn'lik hatırlama eski etag'i verir → eski yanıt (kusurun kendisi)
    assert yo.getir("k1", "s1", "ozet", uret1) == {"toplam_kwh": 1100.0} and d["okuma"] == okuma
    yo.gecersiz_kil("k1")
    bayrak = yo.istek_bayragi_kur()
    assert yo.getir("k1", "s1", "ozet", uret1) == {"toplam_kwh": 1150.0}, "bir sonraki okuma yeni değeri verir"
    assert bayrak["bayat"] is False, "eski «son bilinen» yanıt bayat diye sunulmadı; taze üretildi"
    assert d["okuma"]["k1"] == okuma["k1"] + 1 and d["okuma"]["k2"] == okuma["k2"], "başka kuruluşun damgası yeniden okunmadı"
    assert yo.getir("k2", "s2", "ozet", lambda: {"toplam_kwh": -1.0}) == {"toplam_kwh": 500.0}, "başka kuruluşun kaydı yerinde (toplu temizlik yok)"
    assert yo.getir("k1", "s1", "ozet", lambda: {"toplam_kwh": -1.0}) == {"toplam_kwh": 1150.0}, "yeni yanıt önbellekte; yeniden üretilmedi"


def test_isaret_baska_surecte_de_gorulur_paylasilan_dizin(onbellek):
    """Dört işçi = dört süreç: işaret dosyadır. Süreç içi kopya silinse de (başka işçi) hatırlama ve bayat katmanı düşer."""
    d = onbellek
    assert yo.getir("k1", "s1", "ozet", lambda: {"toplam_kwh": d["veri"]["k1"]}) == {"toplam_kwh": 1100.0}
    d["veri"]["k1"] = 1150.0; d["damga"][("k1", "s1")] = 2
    yo.gecersiz_kil("k1")
    yo._ISARET.clear(); yo._KAYIT.clear()                                                                  # «başka işçi»: süreç içi durum yok, dosyalar var
    bayrak = yo.istek_bayragi_kur()
    assert yo.getir("k1", "s1", "ozet", lambda: {"toplam_kwh": d["veri"]["k1"]}) == {"toplam_kwh": 1150.0} and bayrak["bayat"] is False


def test_damga_degismeden_isaret_tek_basina_gecerli_kaydi_dusurmez(onbellek):
    """Aynı kuruluşun verisi DEĞİŞMEYEN santrali: işaret damgayı yeniden okutur, etag aynı çıkar, kayıt isabet eder (yeniden üretim yok)."""
    d = onbellek
    assert yo.getir("k1", "s1", "ozet", lambda: {"toplam_kwh": 1100.0}) == {"toplam_kwh": 1100.0}
    yo.gecersiz_kil("k1")
    assert yo.getir("k1", "s1", "ozet", lambda: {"toplam_kwh": -1.0}) == {"toplam_kwh": 1100.0} and yo.SAYAC["iska"] == 1


def test_isaretten_once_baslayan_uretim_son_bilinen_dosyasina_yazilmaz(onbellek):
    """Üretim sürerken ölçüm yazılırsa sonuç eski veriyle hesaplanmış olabilir: «son bilinen» katmanına yazılmaz (yoksa yeni diye sunulurdu)."""
    d = onbellek

    def yavas():
        deger = {"toplam_kwh": d["veri"]["k1"]}                                                            # eski veri okundu
        d["veri"]["k1"] = 1150.0; d["damga"][("k1", "s1")] = 2; yo.gecersiz_kil("k1")                      # tam bu sırada yükleme bitti
        return deger
    assert yo.getir("k1", "s1", "ozet", yavas) == {"toplam_kwh": 1100.0}                                   # süren istek eskiyi görür (yarış; kabul)
    bayrak = yo.istek_bayragi_kur()
    assert yo.getir("k1", "s1", "ozet", lambda: {"toplam_kwh": d["veri"]["k1"]}) == {"toplam_kwh": 1150.0} and bayrak["bayat"] is False
