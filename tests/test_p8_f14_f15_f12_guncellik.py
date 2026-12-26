"""Paket 6 (F-14, F-15, F-12) — ölçüm güncelliği ve dönem kapsamı: saf testler (veritabanı yok), SABİT saatle.

Kaynak: KANIT/D03/04_Tazelik.csv (yaş −5 … 80 saat) ve KANIT/D06_12/06_Olcum/ek_testler/test_d0612_f12_f15.py. Yalnız sentetik veri.
Eşik DEĞİŞMEZ: 48 saat (kalite_sozlugu.TAZELIK_ESIK_SAAT). Beklenenler elle yazılmıştır; ürün çıktısından kopyalanmaz."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pvquant.io.ingestion.pipeline import ingest_file, preview_file
from pvquant.io.ingestion.transform import OlcumSatiriYokError, ileri_tarihli_metni
from pvquant.services import finansal_etki_service as fe
from pvquant.services import kalite_sozlugu as ks
from pvquant.services import olcum_uygunluk_service as ou

SIMDI = pd.Timestamp("2026-12-19 12:00:00", tz="UTC")
KUNYE = dict(capacity_kwp=1000.0, latitude=37.87, longitude=32.49)


def _t(saat: float = 0.0, saniye: float = 0.0):
    return ks.tazelik_durumu(SIMDI - pd.Timedelta(hours=saat) - pd.Timedelta(seconds=saniye), SIMDI)


# ------------------------------------------------------------------ F-14 / F-15: sunucu sözlüğü
def test_esik_48_saat_degismedi_ve_sozluk_yalniz_tazeyi_saglikli_sayar():
    assert ks.TAZELIK_ESIK_SAAT == 48.0
    s = ks.sozluk()
    assert s["tazelik_esik_saat"] == 48.0 and set(s["tazelik_kodlari"]) == {"taze", "gecikmis", "gelecek", "eksik"}
    assert [k for k, v in s["tazelik_kodlari"].items() if v["saglikli"]] == ["taze"]
    assert s["tazelik_kodlari"]["gelecek"]["etiket"] == "ölçüm zamanı gelecekte"


@pytest.mark.parametrize("yas,kod,etiket", [(-5, "gelecek", "ölçüm zamanı gelecekte"), (0, "taze", "veri güncel"), (1, "taze", "veri güncel"), (31, "taze", "veri güncel"),
                                            (48, "taze", "veri güncel"), (49, "gecikmis", "son ölçüm 2 gün önce"), (80, "gecikmis", "son ölçüm 3 gün önce")])
def test_sabit_saatle_yas_tablosu(yas, kod, etiket):
    d = _t(yas)
    assert (d["kod"], d["etiket"], d["yas_saat"]) == (kod, etiket, float(yas))
    assert d["nitelik"] == {"gelecek": "supheli", "taze": "olculmus", "gecikmis": "gecikmis"}[kod]


def test_tam_sinirin_iki_yani_yuvarlamadan_once_kiyaslanir():
    """Eski: yaş bir ondalığa yuvarlandıktan SONRA kıyaslanıyordu — 48 saat 3 dakika «48,0» olup taze kalıyordu."""
    assert _t(48, -1)["kod"] == "taze" and _t(48, 0)["kod"] == "taze"                                    # 47:59:59 ve tam 48:00:00
    bir_saniye = _t(48, 1)
    assert bir_saniye["kod"] == "gecikmis" and bir_saniye["yas_saat"] == 48.0 and bir_saniye["etiket"] == "son ölçüm 2 gün önce"
    assert _t(48, 180)["kod"] == "gecikmis"                                                               # 48 saat 3 dakika (eski: taze)


def test_gelecekte_olup_yasi_sifira_yuvarlanan_olcum_yakalanir():
    """F-15: −2 dakika 0,0 saate yuvarlanır; karar yuvarlamadan önce verilir. Tam şimdi ve bir saniye önce tazedir."""
    for saniye in (1, 120, 179):
        d = _t(0, -saniye)
        assert d["kod"] == "gelecek" and d["etiket"] == "ölçüm zamanı gelecekte" and d["yas_saat"] == 0.0 and str(d["yas_saat"]) == "0.0", (saniye, d)
    assert _t(0, 0)["kod"] == "taze" and _t(0, 1)["kod"] == "taze"
    assert ks.tazelik_durumu(SIMDI + pd.Timedelta(hours=72), SIMDI)["kod"] == "gelecek"                  # KANIT ek test beklentisi (eski: taze)


def test_ileri_tarihli_satir_gecerli_son_olcumu_degistirmez():
    """Çağıran son ölçümü «şimdiden ileride olmayan en yeni satır» olarak okur (son_olcum_sql) ve ileri tarihli satır sayısını ayrıca verir."""
    assert ks.son_olcum_sql() == "max(ts_utc) FILTER (WHERE ts_utc <= now())" and ks.son_olcum_sql("sh") == "max(sh.ts_utc) FILTER (WHERE sh.ts_utc <= now())"
    assert ks.ileri_tarihli_sql() == "count(*) FILTER (WHERE ts_utc > now())"
    d = ks.tazelik_durumu(SIMDI - pd.Timedelta(hours=60), SIMDI, ileri_tarihli=1)                        # 60 saat önce duran akış + 1 ileri tarihli satır
    assert d["kod"] == "gecikmis" and d["yas_saat"] == 60.0 and d["ileri_tarihli_saat"] == 1
    yalniz_ileri = ks.tazelik_durumu(None, SIMDI, ileri_tarihli=4)
    assert yalniz_ileri == {"kod": "gelecek", "nitelik": "supheli", "etiket": "ölçüm zamanı gelecekte", "yas_saat": None, "ileri_tarihli_saat": 4}
    assert ks.tazelik_durumu(None, SIMDI) == {"kod": "eksik", "nitelik": "eksik", "etiket": "ölçüm yok", "yas_saat": None}
    assert ks.tazelik_durumu(pd.NaT, SIMDI)["kod"] == "eksik" and "ileri_tarihli_saat" not in _t(1)


# ------------------------------------------------------------------ F-15: yükleme
def _dosya(tmp_path, zamanlar, ad="o.csv", baslik="ts_utc,power_kw"):
    y = tmp_path / ad
    y.write_text(baslik + "\n" + "".join(f"{t},{500 + i}\n" for i, t in enumerate(zamanlar)), encoding="utf-8")
    return str(y)


def _z(*saat_farki):
    return [(SIMDI.floor("h") + pd.Timedelta(hours=h)).strftime("%Y-%m-%d %H:%M") for h in saat_farki]


def test_yuklemede_ileri_tarihli_satir_olcum_olarak_alinmaz_onizleme_ayni_cumleyi_soyler(tmp_path):
    """KANIT ek test: eskiden üç gün ilerideki satırlar 'valid' kabul ediliyordu. Dört geçmiş + üç ileri tarihli satır: kısmi dosya kabul edilir,
    ileri tarihliler seriye girmez; önizleme ve kayıt AYNI cümleyle açıklar. İçinde bulunulan saat (başı = şimdi) ileri tarihli değildir."""
    y = _dosya(tmp_path, _z(-3, -2, -1, 0, 1, 2, 72))
    r = ingest_file(y, source_timezone="UTC", simdi=SIMDI, **KUNYE)
    assert [t.strftime("%Y-%m-%d %H:%M") for t in r.data.index] == _z(-3, -2, -1, 0) and r.data.index.max() <= SIMDI
    assert r.transform.ileri_tarihli_satir == 3 and r.transform.zamani_okunamayan_satir == 0
    cumle = "3 satırın ölçüm zamanı gelecekte; bu satırlar ölçüm olarak alınmadı."
    assert ileri_tarihli_metni(3).startswith(cumle) and r.report.warnings == [ileri_tarihli_metni(3)]
    pv = preview_file(y, source_timezone="UTC", simdi=SIMDI)
    assert ileri_tarihli_metni(3) in pv.notes
    assert ks.tazelik_durumu(r.data.index.max(), SIMDI)["kod"] == "taze"                                 # son ölçüm = içinde bulunulan saat; ileri satır onu değiştirmedi


def test_hic_gecerli_satir_yoksa_onizleme_ve_kayit_ayni_aciklamayla_durur(tmp_path):
    y = _dosya(tmp_path, _z(1, 2, 3, 26))
    for cagri in (lambda: ingest_file(y, source_timezone="UTC", simdi=SIMDI, **KUNYE), lambda: preview_file(y, source_timezone="UTC", simdi=SIMDI)):
        with pytest.raises(OlcumSatiriYokError, match="4 satırın tamamının ölçüm zamanı gelecekte") as e:
            cagri()
        assert e.value.neden == "gelecek" and "Hiçbir şey kaydedilmedi" in str(e.value) and isinstance(e.value, ValueError)


def test_yanlis_saat_dilimi_secimi_ileri_tarih_uyarisiyla_gorunur(tmp_path):
    """Yerel (UTC+3) saatli dosya «UTC» seçilerek yüklenirse son üç saat geleceğe düşer: artık sessiz değil."""
    yerel = [(SIMDI.floor("h") + pd.Timedelta(hours=3 + h)).strftime("%Y-%m-%d %H:%M") for h in (-5, -4, -3, -2, -1, 0)]
    dogru = ingest_file(_dosya(tmp_path, yerel), source_timezone="Europe/Istanbul", simdi=SIMDI, **KUNYE)
    assert len(dogru.data) == 6 and dogru.transform.ileri_tarihli_satir == 0 and dogru.report.warnings == []
    yanlis = ingest_file(_dosya(tmp_path, yerel, ad="y.csv"), source_timezone="UTC", simdi=SIMDI, **KUNYE)
    assert len(yanlis.data) == 3 and yanlis.transform.ileri_tarihli_satir == 3 and any("saat dilimi" in u for u in yanlis.report.warnings)


def test_saat_sonu_etiketli_dosyada_kiyas_aralik_basina_cevrildikten_sonra(tmp_path):
    """Kaynak saat SONU etiketliyse «şimdi + 1 saat» etiketi içinde bulunulan saattir (başı = şimdi): ileri tarihli sayılmaz."""
    y = _dosya(tmp_path, _z(-2, -1, 0, 1))
    r = ingest_file(y, source_timezone="UTC", simdi=SIMDI, damga_tipi="aralik_sonu", **KUNYE)
    assert [t.strftime("%Y-%m-%d %H:%M") for t in r.data.index] == _z(-3, -2, -1, 0) and r.transform.ileri_tarihli_satir == 0


# ------------------------------------------------------------------ F-12: dönem takvimi ↔ tamamlanmış saat
def _gun(bas="2026-06-30 00:00", tz="UTC", saat=24):
    return pd.date_range(pd.Timestamp(bas, tz=tz).tz_convert("UTC"), periods=saat, freq="h", name="ts_utc")


def _olcum(saatler, deger=100.0):
    return pd.DataFrame({"power_kw": deger, "energy_kwh": deger, "flag": "valid", "kirpma": False, "kapsama_dk": 60}, index=saatler)


def test_tam_alti_gecmis_saatin_altisi_doluysa_6_6_ve_18_henuz_beklenmeyen():
    gun = _gun()
    s = ou.siniflandir(gun, _olcum(gun[:6]), None, simdi=gun[6])                                          # şimdi = 06:00: altı saat tamamlandı
    d = ou.dokum(s)
    assert (d["olculdu_saat"], d["beklenen_saat"], d["bekleniyor_saat"], d["donem_saat"], d["kapsama_pct"]) == (6, 6, 18, 24, 100.0)
    assert d["dislanan"] == {} and d["ileri_tarihli_saat"] == 0, "gelecek eksik sayılmaz"
    assert s["durum"].value_counts().to_dict() == {"bekleniyor": 18, "olculdu": 6} and s.loc[s["durum"] == "bekleniyor", "kwh"].isna().all()


def test_KANIT_kurgusu_gun_ici_alti_saat_yuklu_eksik_ile_bekleniyor_ayrilir():
    """KANIT ek test kurgusu: 07–12 UTC yüklü. Eski döküm: beklenen 24, kapsama %25, 18 saat «eksik». Yeni (şimdi = 13:00): geçmişteki yedi
    ölçümsüz saat eksik, 11 saat henüz beklenmiyor."""
    gun = _gun(); olc = _olcum(gun[7:13])
    eski = ou.dokum(ou.siniflandir(gun, olc, None))                                                       # simdi verilmezse ayrım yok (kapalı dönem hesabı)
    assert (eski["beklenen_saat"], eski["olculdu_saat"], eski["kapsama_pct"], eski["dislanan"], eski["bekleniyor_saat"]) == (24, 6, 25.0, {"eksik": 18}, 0)
    yeni = ou.dokum(ou.siniflandir(gun, olc, None, simdi=gun[13]))
    assert (yeni["beklenen_saat"], yeni["olculdu_saat"], yeni["bekleniyor_saat"], yeni["dislanan"]) == (13, 6, 11, {"eksik": 7})
    assert yeni["kapsama_pct"] == round(6 / 13 * 100, 1)


def test_saat_basi_sozlesmesi_saat_ancak_sonu_gecince_tamamlanir_gece_yarisi():
    """Damga aralık BAŞIDIR: 23:00 saati 24:00'te tamamlanır. Gece yarısından bir saniye önce son saat hâlâ bekleniyor; tam gece yarısı gün kapanır."""
    gun = _gun(); olc = _olcum(gun[:23])
    once = ou.dokum(ou.siniflandir(gun, olc, None, simdi=gun[-1] + pd.Timedelta(minutes=59, seconds=59)))
    assert (once["beklenen_saat"], once["bekleniyor_saat"], once["olculdu_saat"]) == (23, 1, 23)
    tam = ou.dokum(ou.siniflandir(gun, olc, None, simdi=gun[-1] + pd.Timedelta(hours=1)))
    assert (tam["beklenen_saat"], tam["bekleniyor_saat"], tam["dislanan"]) == (24, 0, {"eksik": 1})
    assert list(ou.tamamlanan_saatler(gun[:3], gun[2])) == [True, True, False] and list(ou.tamamlanan_saatler(gun[:3], gun[2] + pd.Timedelta(hours=1))) == [True, True, True]
    # içinde bulunulan saatin satırı varsa (kısmi yükleme) ölçüm sayılır ve beklenen kümeye girer: ölçülen hiçbir zaman beklenenden büyük olmaz
    suren = ou.dokum(ou.siniflandir(gun, _olcum(gun[:7]), None, simdi=gun[6] + pd.Timedelta(minutes=20)))
    assert (suren["olculdu_saat"], suren["beklenen_saat"], suren["bekleniyor_saat"]) == (7, 7, 17)


def test_santral_zaman_dilimi_yerel_gunun_alti_saati():
    """Yerel gün (Europe/Istanbul) 21:00 UTC'de başlar; yerel 06:00'da altı saat tamamlanmıştır."""
    gun = _gun("2026-12-19 00:00", tz="Europe/Istanbul")
    assert gun[0] == pd.Timestamp("2026-12-18 21:00", tz="UTC")
    d = ou.dokum(ou.siniflandir(gun, _olcum(gun[:6]), None, simdi=pd.Timestamp("2026-12-19 06:00", tz="Europe/Istanbul")))
    assert (d["olculdu_saat"], d["beklenen_saat"], d["bekleniyor_saat"]) == (6, 6, 18)


def test_kapali_ay_degismez_suren_ayin_son_gunu_yalniz_kalan_saatleri_ayirir():
    kasim = _gun("2026-11-01 00:00", tz="Europe/Istanbul", saat=720)
    olc = _olcum(kasim[:700])
    kapali = ou.dokum(ou.siniflandir(kasim, olc, None, simdi=pd.Timestamp("2026-12-19 12:00", tz="UTC")))
    ayrimsiz = ou.dokum(ou.siniflandir(kasim, olc, None))
    assert {k: v for k, v in kapali.items()} == {k: v for k, v in ayrimsiz.items()} and kapali["beklenen_saat"] == 720 and kapali["dislanan"] == {"eksik": 20}
    # süren ay: 1–19 Aralık penceresi (bugün dâhil, 456 saat); şimdi 19 Aralık 15:00 TSİ → bugünün dokuz saati bekleniyor
    aralik = _gun("2026-12-01 00:00", tz="Europe/Istanbul", saat=19 * 24)
    simdi = pd.Timestamp("2026-12-19 15:00", tz="Europe/Istanbul")
    d = ou.dokum(ou.siniflandir(aralik, _olcum(aralik[: 18 * 24 + 15]), None, simdi=simdi))
    assert (d["donem_saat"], d["beklenen_saat"], d["olculdu_saat"], d["bekleniyor_saat"], d["kapsama_pct"], d["dislanan"]) == (456, 447, 447, 9, 100.0, {})


def test_olcumu_olmayan_gecmis_gun_eksiktir_bekleniyor_degil():
    gun = _gun("2026-12-10 00:00", tz="Europe/Istanbul")
    d = ou.dokum(ou.siniflandir(gun, None, None, simdi=pd.Timestamp("2026-12-19 12:00", tz="UTC")))
    assert (d["beklenen_saat"], d["olculdu_saat"], d["bekleniyor_saat"], d["kapsama_pct"], d["dislanan"]) == (24, 0, 0, 0.0, {"eksik": 24})
    bugun_bos = ou.dokum(ou.siniflandir(gun, None, None, simdi=gun[0]))                                   # gün yeni başladı: hiçbir saat beklenmiyor
    assert (bugun_bos["beklenen_saat"], bugun_bos["bekleniyor_saat"], bugun_bos["kapsama_pct"], bugun_bos["dislanan"]) == (0, 24, None, {})


def test_ileri_tarihli_satir_olcum_sayilmaz_ayri_nedenle_dislanir():
    gun = _gun(); olc = _olcum(gun[[0, 1, 2, 20]])                                                        # 20:00 satırı: şimdi 03:00 iken ileri tarihli
    s = ou.siniflandir(gun, olc, None, simdi=gun[3])
    d = ou.dokum(s)
    assert (d["olculdu_saat"], d["beklenen_saat"], d["bekleniyor_saat"], d["ileri_tarihli_saat"], d["dislanan"]) == (3, 3, 21, 1, {"olcum_zamani_gelecekte": 1})
    satir = s[s["ts_utc"] == gun[20]].iloc[0]
    assert satir["neden"] == "olcum_zamani_gelecekte" and satir["durum"] == "dislandi" and pd.isna(satir["kwh"])
    assert ks.uygunluk_nitelik("olcum_zamani_gelecekte") == ks.Nitelik.SUPHELI and ks.uygunluk_nitelik("bekleniyor") == ks.Nitelik.GECIKMIS


def _ozet(simdi, olculen_saat=6, ileri=()):
    """Bugünün 24 saati (dönem bugüne kırpılı); program bütün gün dolu, ölçüm ilk N saat (+ istenirse ileri tarihli satırlar)."""
    gun = _gun("2026-12-19 00:00", tz="Europe/Istanbul")
    ger = pd.Series(np.nan, index=gun); ger.iloc[:olculen_saat] = 500.0
    for i in ileri:
        ger.iloc[i] = 900.0
    df = pd.DataFrame({"gercek_kw": ger, "kgup_kw": 480.0}, index=gun)
    donem = {"kod": "2026-12-19", "tur": "gun", "bas": pd.Timestamp("2026-12-19").date(), "bit": pd.Timestamp("2026-12-20").date()}
    return fe.uretim_ozeti_saf(donem, gun, df, None, "scada", None, 1000.0, simdi=simdi), gun


def test_uretim_ozeti_gelecegi_eksik_saymaz_ve_programi_olcumle_karistirmaz():
    simdi = pd.Timestamp("2026-12-19 06:00", tz="Europe/Istanbul")
    o, gun = _ozet(simdi)
    g = o["gerceklesen"]
    assert (g["saat"], g["beklenen_saat"], g["bekleniyor_saat"], g["donem_saat"], g["ileri_tarihli_saat"]) == (6, 6, 18, 24, 0)
    assert o["planlanan"]["saat"] == 24 and o["planlanan"]["mwh"] == pytest.approx(24 * 0.48), "gelecek program saatleri programdır; dokunulmaz"
    assert o["sapma"]["ortak_saat"] == 6 and o["sapma"]["mwh"] == pytest.approx(6 * 0.02, abs=1e-6)
    assert "Dönemin 18 saati henüz tamamlanmadı; bu saatler eksik sayılmadı." in o["notlar"] and not any("saatte ölçüm yok" in n for n in o["notlar"])
    # eski davranış (simdi yok): 18 saat «ölçüm yok»
    eski, _ = _ozet(None)
    assert eski["gerceklesen"]["beklenen_saat"] == 24 and eski["gerceklesen"]["bekleniyor_saat"] == 0 and any(n.startswith("18 saatte ölçüm yok") for n in eski["notlar"])


def test_uretim_ozeti_ileri_tarihli_olcumu_saymaz():
    simdi = pd.Timestamp("2026-12-19 06:00", tz="Europe/Istanbul")
    o, _ = _ozet(simdi, olculen_saat=6, ileri=(15, 16))
    g = o["gerceklesen"]
    assert (g["saat"], g["beklenen_saat"], g["bekleniyor_saat"], g["ileri_tarihli_saat"]) == (6, 6, 18, 2) and g["mwh"] == pytest.approx(3.0)
    assert "2 saatte ölçüm zamanı gelecekte; bu satırlar ölçüm sayılmadı." in o["notlar"] and o["sapma"]["ortak_saat"] == 6
    gecmis_eksik, _ = _ozet(simdi, olculen_saat=4)
    assert (gecmis_eksik["gerceklesen"]["saat"], gecmis_eksik["gerceklesen"]["beklenen_saat"]) == (4, 6) and any(n.startswith("2 saatte ölçüm yok") for n in gecmis_eksik["notlar"])


def test_hesap_durumu_donem_takvimine_gore_kalir_suren_donem_tam_sayilmaz():
    """F-12 yalnız «eksik» sayımını düzeltir; hesap durumu sözlüğü (tam | kismi | …) değişmez: süren günde tamamlanan altı saatin altısı ölçülü
    olsa da dönem bitmediği için durum «kismi»dir. Kapalı dönemde (bekleyen saat yok) eskisi gibi «tam»."""
    o, _ = _ozet(pd.Timestamp("2026-12-19 06:00", tz="Europe/Istanbul"))
    fo = {"senaryo_saat": 0, "epias_saat": 6, "yon_varsayilan_saat": 0, "yon_eksik_saat": 0}
    assert fe.hesap_durumu(o, fo, None) == "kismi"
    kapali, _ = _ozet(pd.Timestamp("2026-12-20 00:00", tz="Europe/Istanbul"), olculen_saat=24)
    assert kapali["gerceklesen"]["bekleniyor_saat"] == 0 and fe.hesap_durumu(kapali, {**fo, "epias_saat": 24}, None) == "tam"
    assert fe.hesap_durumu({"gerceklesen": {"saat": 24, "beklenen_saat": 24}}, {**fo, "epias_saat": 24}, None) == "tam", "eski kayıt (donem_saat alanı yok)"
