"""YH-012 (kapsamlı ürün denetimi G6-B03, G6-B11) — kalibrasyon uyarı metinleri: Türkçe karakter, virgüllü ondalık, iç kimlik yerine
sayfadaki ad («Sistem verim katsayısı»); eski kayıtlardaki ASCII'ye indirgenmiş metin okuma anında aynı metne çevrilir (göç ve yazım yok)."""
from __future__ import annotations

import re

import pytest

from pvquant.pipeline import kalibrasyon_uyari as ku

TURKCE = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
NOKTALI_ONDALIK = re.compile(r"\d\.\d")
IC_KIMLIK = re.compile(r"eta_bos|\bbias\b|\bmeteo\b|\boutlier\b|W/m2\b")


def test_bes_kalite_uyarisi_turkce_ve_virgullu():
    assert ku.mape_zayif(57.6) == ("Kalibrasyon uyum hatası (MAPE) %57,6: kalibrasyon zayıf. Hava verisinde sistematik sapma olabilir "
                                   "(bulutlu dönem?). Farklı bir dönem deneyebilirsiniz.")
    assert ku.verim_ust_sinir(0.9912) == ("Sistem verim katsayısı 0,991 ile üst sınıra dayandı. Model verinizi yakalamaya çalışıyor ama "
                                          "fiziksel sınır aşıldı. Azimut ya da eğim yanlış olabilir ya da veri kalitesi düşük.")
    assert ku.verim_alt_sinir(0.652) == ("Sistem verim katsayısı 0,652 ile alt sınıra dayandı. Panelinizde olağan dışı kayıp var "
                                         "(kirlenme, arıza ya da DC/AC oranı?).")
    assert ku.sapma_sifirlanamadi(6.2) == "Toplam sapma +%6,20: sıfırlanamadı. Kalibrasyon parametreleri yetersiz kaldı."
    assert ku.sapma_sifirlanamadi(-7.345) == "Toplam sapma −%7,34: sıfırlanamadı. Kalibrasyon parametreleri yetersiz kaldı."   # işaret yüzde imlecinden önce
    assert ku.az_ornek(84) == "Yalnız 84 geçerli saat kullanıldı (en az 100 önerilir). Daha uzun bir dönem verin."


def test_poa_uyarisi_turkce_ve_virgullu():
    m = ku.poa_kullanilmadi(12.34, 480.0)
    assert m == ("SCADA düzlem içi ışınım (POA) sensörü ölü ya da yanlış eşlenmiş görünüyor (gündüz ortalaması 12,3 W/m², yatay ışınım (GHI) "
                 "480,0 W/m²). POA kalibrasyonda kullanılmadı; Perez transpozisyonu esas alındı. Yükleme ekranındaki sütun eşlemesini kontrol edin.")


@pytest.mark.parametrize("metin", [
    ku.mape_zayif(57.6), ku.verim_ust_sinir(0.991), ku.verim_alt_sinir(0.652), ku.sapma_sifirlanamadi(6.2), ku.sapma_sifirlanamadi(-6.2),
    ku.az_ornek(84), ku.poa_kullanilmadi(12.3, 480.0)])
def test_her_uyari_turkce_karakterli_virgullu_ve_ic_kimliksiz(metin):
    assert TURKCE.search(metin), metin
    assert not NOKTALI_ONDALIK.search(metin), f"noktalı ondalık: {metin}"
    assert not IC_KIMLIK.search(metin), f"iç kimlik / jargon: {metin}"


# Eski kayıtlarda (quality_json.warnings) duran metinler — pipeline/calibration.py'nin YH-012 öncesi ürettiği biçimler, birebir
ESKI = {
    "MAPE %57.6 - kalibrasyon zayif. Muhtemelen meteo verinizde bias var (bulutlu donem?). Farkli bir donem deneyebilirsiniz.": ku.mape_zayif(57.6),
    ("eta_bos=0.991 ust sinira dayandi. Model verinizi yakalamaya calisiyor ama fiziksel limit asildi. "
     "Azimuth/tilt yanlis olabilir veya veri kalitesi dusuk."): ku.verim_ust_sinir(0.991),
    "eta_bos=0.652 alt sinira dayandi. Panelinizde olagandisi kayip var (kirlilik, ariza, dc/ac orani?).": ku.verim_alt_sinir(0.652),
    "Toplam sapma %+6.20 - sifirlanamadi. Kalibrasyon parametreleri yetersiz kaldi.": ku.sapma_sifirlanamadi(6.2),
    "Toplam sapma %-7.34 - sifirlanamadi. Kalibrasyon parametreleri yetersiz kaldi.": ku.sapma_sifirlanamadi(-7.34),
    "Sadece 84 gecerli saat kullanildi (min 100 onerilir). Daha uzun bir donem verin.": ku.az_ornek(84),
    ("SCADA POA sensoru olu/yanlis eslenmis gorunuyor (gunduz ort 12.3 W/m2, GHI 480.0 W/m2). POA kalibrasyonda KULLANILMADI; "
     "Perez transpozisyonu esas alindi. Yukleme ekranindaki kolon eslemesini kontrol edin."): ku.poa_kullanilmadi(12.3, 480.0),
}


@pytest.mark.parametrize("eski,yeni", list(ESKI.items()))
def test_eski_kayittaki_ascii_uyari_okuma_aninda_cevrilir(eski, yeni):
    assert ku.eski_uyariyi_cevir(eski) == yeni


def test_denetimdeki_ornek_e14():
    """E14 «Kalibrasyon uyarısı» kutusu: «MAPE %57.6 - kalibrasyon zayif … bulutlu donem?» → Türkçe karakterli ve «%57,6»."""
    eski = "MAPE %57.6 - kalibrasyon zayif. Muhtemelen meteo verinizde bias var (bulutlu donem?). Farkli bir donem deneyebilirsiniz."
    yeni = ku.uyarilari_cevir([eski])
    assert len(yeni) == 1 and "%57,6" in yeni[0] and "kalibrasyon zayıf" in yeni[0] and "bulutlu dönem" in yeni[0]
    assert "zayif" not in yeni[0] and "donem" not in yeni[0]


def test_taninmayan_ya_da_yeni_metin_oldugu_gibi_kalir():
    """Uydurma yok: tanınmayan metin değiştirilmez; yeni (Türkçe) metin ikinci kez çevrilmez; liste sırası ve uzunluğu korunur."""
    bilinmeyen = "AC tavanı (ac_limit_kw) tanımsız; holdout'ta 12 kırpılmış saat var"
    yeni = ku.mape_zayif(41.0)
    assert ku.eski_uyariyi_cevir(bilinmeyen) == bilinmeyen
    assert ku.eski_uyariyi_cevir(yeni) == yeni
    assert ku.uyarilari_cevir([bilinmeyen, next(iter(ESKI)), yeni]) == [bilinmeyen, ku.mape_zayif(57.6), yeni]
    assert ku.uyarilari_cevir([]) == [] and ku.uyarilari_cevir(None) == []
    assert ku.uyarilari_cevir(["x", 5, None]) == ["x", 5, None], "metin olmayan öğeye dokunulmaz"


def test_cekirdegin_urettigi_her_uyari_taninir():
    """pipeline/calibration.py ÇEKİRDEK dosyadır ve değiştirilmez (tests/test_b4_…::test_cekirdek_uydurma_dosyasi_degismedi); uyarıları
    ASCII'ye indirgenmiş üretmeye devam eder. Bu test çekirdeğin `_warnings` listesine eklediği HER şablonu örnek sayılarla kurar ve çevirinin
    onu tanıdığını sınar: çekirdeğe yeni bir uyarı eklenirse (ya da metni değişirse) burada kırmızı olur, çeviri eklenmeden ekrana ASCII sızmaz."""
    import ast
    from pathlib import Path

    kaynak = Path(ku.__file__).with_name("calibration.py").read_text(encoding="utf-8")
    ortam = {"_mape_after": 57.6, "_eta_bos_final": 0.991, "_dev_after": 6.2, "_n_samples": 84, "_poa_ort": 12.3, "_ghi_ort": 480.0}
    sablonlar = []
    for n in ast.walk(ast.parse(kaynak)):
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_poa_uyarisi" for t in n.targets):
            sablonlar.append(n.value)
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "append"
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "_warnings" and not isinstance(n.args[0], ast.Name)):
            sablonlar.append(n.args[0])
    assert len(sablonlar) == 6, "POA uyarısı + beş kalite uyarısı"
    for dugum in sablonlar:
        eski = eval(compile(ast.Expression(dugum), "<calibration.py>", "eval"), {}, dict(ortam))
        yeni = ku.eski_uyariyi_cevir(eski)
        assert yeni != eski, f"çeviri tanımadı: {eski}"
        assert TURKCE.search(yeni) and not NOKTALI_ONDALIK.search(yeni) and not IC_KIMLIK.search(yeni), yeni


def test_servis_uyarilari_yazarken_ve_okurken_cevirir():
    """calib_service: yeni kalibrasyonun uyarıları kayda çevrilmiş yazılır (iki sonuç yolu); eski kayıt okunurken çevrilir."""
    import inspect

    from pvquant.services import calib_service as cs

    kaynak = inspect.getsource(cs)
    assert kaynak.count("uyarilari_cevir(list(cr.warnings or []))") == 2, "kapıdan geçen ve atlanan sonuç"
    assert "list(cr.warnings or []) +" not in kaynak.replace("uyarilari_cevir(list(cr.warnings or [])) +", ""), "çevrilmemiş yazım kalmadı"
    assert '"uyarilar": uyarilari_cevir(q.get("warnings")),' in inspect.getsource(cs.kalibrasyon_ozeti), "kayıt okunurken çevrilir"
