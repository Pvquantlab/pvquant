"""YH-012 (kapsamlı ürün denetimi G6-B03, G6-B11) — kalibrasyon uyarı metinleri. Saf modül: DB, ağ ve pandas yok.

Kalibrasyon uyarıları kayda yazılır (`quality_json.warnings`) ve Kalibrasyon sayfasındaki «Kalibrasyon uyarısı» kutusunda aynen gösterilir.
YH-012 öncesi metinler ASCII'ye indirgenmiş Türkçeydi («MAPE %57.6 - kalibrasyon zayif … bulutlu donem?») ve iç kimlik taşıyordu (`eta_bos=`).

`pipeline/calibration.py` ÇEKİRDEK dosyadır ve bu işte DEĞİŞTİRİLMEZ (çekirdek sınırı: tests/test_b4_kimliklenebilirlik_poa_sapma.py);
uyarıları eski biçimde üretmeye devam eder. Düzeltme servis sınırındadır:

1) Kurucular — bugünkü metin: Türkçe karakter, virgüllü ondalık, işaret yüzde imlecinden önce (−%7,34), iç kimlik yerine sayfadaki ad
   («Sistem verim katsayısı»).
2) Çeviri — çekirdeğin ürettiği (ya da eski kayıtta duran) metin aynı kurucuyla yeniden yazılır (`uyarilari_cevir`): `calib_service`
   yeni sonucu kayda yazarken ve eski kaydı okurken çağırır. Göç ve veritabanı güncellemesi yoktur; sayı eski metinden okunur
   (uydurma yok); tanınmayan metin olduğu gibi kalır.

Bekçi: tests/test_kalibrasyon_uyari.py, tests/test_api_dil_turkce.py.
"""
from __future__ import annotations

import re
from collections.abc import Callable


def _sayi(x: float, ondalik: int) -> str:
    """Türkçe ondalık: virgül (bu uyarılardaki sayılar küçüktür; binlik ayraç gerekmez)."""
    return f"{x:.{ondalik}f}".replace(".", ",")


def _isaretli_yuzde(x: float, ondalik: int) -> str:
    """İşaret yüzde imlecinden önce (panel kuralı): +%6,20 / −%7,34."""
    return f"{'−' if x < 0 else '+'}%{_sayi(abs(x), ondalik)}"


def mape_zayif(mape_pct: float) -> str:
    return (f"Kalibrasyon uyum hatası (MAPE) %{_sayi(mape_pct, 1)}: kalibrasyon zayıf. Hava verisinde sistematik sapma olabilir "
            f"(bulutlu dönem?). Farklı bir dönem deneyebilirsiniz.")


def verim_ust_sinir(eta_bos: float) -> str:
    return (f"Sistem verim katsayısı {_sayi(eta_bos, 3)} ile üst sınıra dayandı. Model verinizi yakalamaya çalışıyor ama "
            f"fiziksel sınır aşıldı. Azimut ya da eğim yanlış olabilir ya da veri kalitesi düşük.")


def verim_alt_sinir(eta_bos: float) -> str:
    return (f"Sistem verim katsayısı {_sayi(eta_bos, 3)} ile alt sınıra dayandı. Panelinizde olağan dışı kayıp var "
            f"(kirlenme, arıza ya da DC/AC oranı?).")


def sapma_sifirlanamadi(sapma_pct: float) -> str:
    return f"Toplam sapma {_isaretli_yuzde(sapma_pct, 2)}: sıfırlanamadı. Kalibrasyon parametreleri yetersiz kaldı."


def az_ornek(n_saat: int) -> str:
    return f"Yalnız {int(n_saat)} geçerli saat kullanıldı (en az 100 önerilir). Daha uzun bir dönem verin."


def poa_kullanilmadi(poa_ort: float, ghi_ort: float) -> str:
    return (f"SCADA düzlem içi ışınım (POA) sensörü ölü ya da yanlış eşlenmiş görünüyor (gündüz ortalaması {_sayi(poa_ort, 1)} W/m², "
            f"yatay ışınım (GHI) {_sayi(ghi_ort, 1)} W/m²). POA kalibrasyonda kullanılmadı; Perez transpozisyonu esas alındı. "
            f"Yükleme ekranındaki sütun eşlemesini kontrol edin.")


_S = r"([+-]?\d+(?:\.\d+)?)"   # eski metindeki sayı (noktalı ondalık)
# `pipeline/calibration.py` (çekirdek) biçimleri → aynı sayıyla bugünkü kurucu. Kalıplar metnin BAŞINA çapalıdır; gövdenin kalanı aranmaz.
_ESKI: list[tuple[re.Pattern[str], Callable[[re.Match[str]], str]]] = [
    (re.compile(rf"^MAPE %{_S} - kalibrasyon zayif\."), lambda m: mape_zayif(float(m[1]))),
    (re.compile(rf"^eta_bos={_S} ust sinira dayandi\."), lambda m: verim_ust_sinir(float(m[1]))),
    (re.compile(rf"^eta_bos={_S} alt sinira dayandi\."), lambda m: verim_alt_sinir(float(m[1]))),
    (re.compile(rf"^Toplam sapma %{_S} - sifirlanamadi\."), lambda m: sapma_sifirlanamadi(float(m[1]))),
    (re.compile(r"^Sadece (\d+) gecerli saat kullanildi"), lambda m: az_ornek(int(m[1]))),
    (re.compile(rf"^SCADA POA sensoru olu/yanlis eslenmis gorunuyor \(gunduz ort {_S} W/m2, GHI {_S} W/m2\)"),
     lambda m: poa_kullanilmadi(float(m[1]), float(m[2]))),
]


def eski_uyariyi_cevir(metin: str) -> str:
    """Eski (ASCII'ye indirgenmiş) kalibrasyon uyarısını bugünkü metne çevirir; tanınmayan metin olduğu gibi döner."""
    for desen, kur in _ESKI:
        m = desen.match(metin)
        if m:
            return kur(m)
    return metin


def uyarilari_cevir(uyarilar: list | None) -> list:
    """Kayıttaki uyarı listesi → gösterim listesi: sıra ve uzunluk korunur; metin olmayan öğeye dokunulmaz."""
    return [eski_uyariyi_cevir(u) if isinstance(u, str) else u for u in (uyarilar or [])]
