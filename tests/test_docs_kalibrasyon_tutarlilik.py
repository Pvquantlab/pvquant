"""K7 (19.12.2026) — belge tutarlılığı pini: müşteri alım kılavuzundaki kalibrasyon eşikleri yürütülen kodla (calib_service) birebir; «Mod B ≥500» tekrar edilmez."""
import re
from pathlib import Path

from pvquant.services import calib_service as cs

KILAVUZ = Path(__file__).resolve().parents[1] / "docs" / "MUSTERI-ALIM-KILAVUZU.md"


def _metin() -> str:
    return KILAVUZ.read_text(encoding="utf-8")


def test_mod_b_ile_500_ayni_cumlede_gecmez():
    """500 saat Mod C eğitim asgarisidir; Mod B kapısıyla aynı cümlede yalnız «eski metin … 500» tarih notunda bulunabilir."""
    for i, satir in enumerate(_metin().splitlines(), 1):
        if "eski" in satir.lower():   # tarih/düzeltme notları eski ifadeyi alıntılar
            continue
        bolum = satir.split("Mod C")[0]   # Mod C bağlamındaki 500 (eğitim asgarisi) meşru
        if "Mod B" in bolum and re.search(r"[≥>]\s*\**\s*500", bolum):
            raise AssertionError(f"satır {i}: Mod B kapısı 500 saatle yazılmış: {satir[:120]}")


def test_esikler_kodla_birebir():
    t = _metin()
    assert f"≥ **{cs.MOD_B_ASGARI_SAAT}** temizlenmiş gündüz saati" in t
    assert f"≥ {cs.MOD_B_HOLDOUT_ASGARI_SAAT} sa" in t or f"≥ **{cs.MOD_B_HOLDOUT_ASGARI_SAAT} sa**" in t
    assert f"{cs.MOD_B_HOLDOUT_ASGARI_GUN} takvim günü" in t
    assert f"WMAPE ≤ **{int(cs.MOD_B_HOLDOUT_WMAPE_TAVAN_PCT)}**" in t and f"≤ **{int(cs.MOD_B_SAPMA_TAVAN_PCT)}**" in t
    assert f"{int(cs.MOD_B_CHALLENGER_TOLERANS_PT)} pt" in t
    assert f"> {cs.KALIBRASYON_TAZELIK_GUN} gün" in t or f"{cs.KALIBRASYON_TAZELIK_GUN} günden eskiyse" in t


def test_kontrol_listesi_ve_matris_var():
    t = _metin()
    assert "Mod B kapısı için ≥100 temizlenmiş gündüz saati" in t
    assert "## 9. Kalibrasyon uygunluğu" in t and "KULLANILMAYAN AYAR" in t and "min_valid_hours_calibration" in t
    assert "Müşteriye anlatım" in t and "Sabit bir doğruluk artışı vaat edilmez" in t
