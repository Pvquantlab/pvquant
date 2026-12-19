"""K3 (18.12.2026, §70 F3b/F3c) — rapor şablonu: referans adları (ham_fizik dâhil) ve iki ölçü (yüzde puanı ↔ göreli). SAF, DB yok."""
import math

from pvquant.services import sablon_rapor_service as srs
from pvquant.services.bagimsiz_dogrulama_service import referanslar  # noqa: F401  (anahtar kaynağı; yalnız içe aktarılabilirlik)


def test_referans_adlari_backend_anahtarlariyla_birebir_ve_ayri():
    adlar = [srs.referans_adi(k) for k in ("fizik", "ham_fizik", "persistans", "cliper")]
    assert len(set(adlar)) == 4 and "Kalibrasyonsuz" in srs.referans_adi("ham_fizik") and "Son ölçümlere" in srs.referans_adi("persistans")
    assert srs.referans_adi("bilinmeyen") == "Tanımsız referans (bilinmeyen)"


def test_kiyas_kayit_degerleri_goreli_ve_puan_ayri():
    k = srs.referans_kiyasi(31.1, 29.8, 4.3)
    assert k["hukum"] == "goreli_iyilesme" and math.isclose(k["puan"], 1.3) and k["puan_metin"] == "+1,3 yüzde puanı" and k["goreli_metin"] == "göreli iyileşme %4,3"
    k2 = srs.referans_kiyasi(24.1, 25.8, -7.0)
    assert k2["hukum"] == "goreli_kotulesme" and k2["puan_metin"] == "−1,7 yüzde puanı" and k2["goreli_metin"] == "göreli kötüleşme %7,0" and k2["hukum_metin"] == "referans daha iyi"
    assert srs.referans_kiyasi(31.1, 29.8)["goreli_metin"] == "göreli iyileşme %4,2"   # API yoksa türetilir


def test_kiyas_kenar_durumlari():
    assert srs.referans_kiyasi(20.0, 20.0)["hukum"] == "degisim_yok"
    sifir = srs.referans_kiyasi(0, 3.2); assert sifir["goreli_pct"] is None and sifir["puan_metin"] == "−3,2 yüzde puanı" and "hesaplanamadı" in sifir["goreli_metin"]
    assert srs.referans_kiyasi(12.5, 0)["goreli_metin"] == "göreli iyileşme %100,0"
    for r, m in ((None, 10), (10, None), (float("nan"), 10), (10, float("inf")), (-1, 10), ("x", 10)):
        assert srs.referans_kiyasi(r, m)["hukum"] == "hesaplanamadi"
    assert srs.referans_kiyasi(20.04, 20.0)["hukum"] == "degisim_yok" and srs.referans_kiyasi(20.06, 20.0)["puan_metin"] == "+0,1 yüzde puanı"


def test_rapor_anlatisi_ham_fizik_atlanmaz_ve_puan_yazmaz():
    sonuc = {"metrik": {"n_saat": 100, "n_gun": 30, "wmape": 25.8, "picp80": 82.0, "nmbe": 2.3},
             "referans": {"fizik": {"n_saat": 100, "wmape": 24.1, "model_wmape_ayni_saatler": 25.8, "beceri_pct": -7.0, "sonuc": "referans daha iyi"},
                          "ham_fizik": {"n_saat": 60, "wmape": 51.5, "model_wmape_ayni_saatler": 44.2, "beceri_pct": 14.2, "sonuc": "model daha iyi"},
                          "persistans": {"n_saat": 90, "wmape": 43.3, "model_wmape_ayni_saatler": 24.8, "beceri_pct": 42.7, "sonuc": "model daha iyi"},
                          "cliper": {"n_saat": 0, "wmape": None, "beceri_pct": None, "sonuc": None, "tanim": "hesaplanamadı: geçmiş ölçüm yok"}},
             "butunluk": {"olcum": {"kapsama_pct": 95.0}, "gece": {"n_saat": 0, "tahmin_pozitif_saat": 0, "tahmin_kwh": 0, "gercek_pozitif_saat": 0}}, "kesit": {}}
    g, z = srs.guclu_zayif(sonuc)
    metin = " ".join(g + z)
    assert "Kalibrasyonsuz fiziksel model" in metin and "+7,3 yüzde puanı" in metin and "göreli iyileşme %14,2" in metin
    assert "−1,7 yüzde puanı" in metin and "göreli kötüleşme %7,0" in metin
    assert " puan (" not in metin
