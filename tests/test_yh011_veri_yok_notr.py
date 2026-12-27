"""YH-011 asgari (27.12.2026; kapsamlı ürün denetimi G1-B03, G2-B01, G8-B10) — nötr «bugün ölçüm yok» durumu için sunucunun iki EK alanı. SAF.

Sorun: son geçerli ölçüm 20 saat eskiyken ve bugün hiç ölçüm yokken üst şerit «veri akışı sağlıklı» diyordu (kural: 48 saat sabit eşik).
Asgari kapsam (sahip onayı): eşik, kodlar, alarm ve hizmet sağlığı DEĞİŞMEZ. Sunucu yalnız iki olgu ekler; hükmü ekran verir:
  • tazelik yanıtında `bugun_olcum`: son geçerli ölçüm piyasa gününde (TSİ) bugüne mi ait;
  • özetin ölçüm kaynağında `kaynak_ritim`: kaynağın olağan geliş ritmi (bilinmiyorsa alan yok)."""
from __future__ import annotations

import inspect

import pandas as pd
import pytest

from pvquant.services import kalite_sozlugu as ks
from pvquant.services import olcum_uygunluk_service as ou

SIMDI = pd.Timestamp("2026-12-27T14:30:00Z")   # 17:30 TSİ


@pytest.mark.parametrize("son,kod,bugun", [
    ("2026-12-27T13:00:00Z", "taze", True),      # 16:00 TSİ bugün
    ("2026-12-26T21:00:00Z", "taze", True),      # 27.12 00:00 TSİ: günün ilk saati bugündür
    ("2026-12-26T20:00:00Z", "taze", False),     # 26.12 23:00 TSİ: dün (denetimdeki durum — 18 saat önce, «sağlıklı» deniyordu)
    ("2026-12-25T15:00:00Z", "taze", False),     # 47,5 saat: eşik içinde ama bugün değil
    ("2026-12-25T14:00:00Z", "gecikmis", False),  # 48,5 saat: eşik aşıldı (kod ve etiket eskisi gibi)
])
def test_bugun_olcum_piyasa_gunune_gore(son, kod, bugun):
    d = ks.tazelik_durumu(son, SIMDI)
    assert d["kod"] == kod and d["bugun_olcum"] is bugun
    assert d["etiket"] == ("veri güncel" if kod == "taze" else "son ölçüm 2 gün önce"), "sunucunun kodu ve etiketi değişmedi"


def test_esik_kodlar_ve_eski_alanlar_ayni():
    from pvquant import zaman
    assert ks.GUN_TZ is zaman.PIYASA_TZ, "gün sınırının saat dilimi tek tanımdan (ayrı yazım yok)"
    assert ks.TAZELIK_ESIK_SAAT == 48.0 and set(ks.TAZELIK_KODLARI) == {"taze", "gecikmis", "gelecek", "eksik"}
    d = ks.tazelik_durumu("2026-12-26T20:00:00Z", SIMDI)
    assert d == {"kod": "taze", "nitelik": "olculmus", "etiket": "veri güncel", "yas_saat": 18.5, "bugun_olcum": False}
    # ölçüm yok ve gelecek tarihli ölçüm: alan yok (ekran bu durumları zaten ayrı söyler)
    assert "bugun_olcum" not in ks.tazelik_durumu(None, SIMDI) and "bugun_olcum" not in ks.tazelik_durumu(pd.NaT, SIMDI)
    assert "bugun_olcum" not in ks.tazelik_durumu("2026-12-27T15:00:00Z", SIMDI) and "bugun_olcum" not in ks.tazelik_durumu(None, SIMDI, ileri_tarihli=3)
    # ileri tarihli satır sayısı eskisi gibi eklenir
    assert ks.tazelik_durumu("2026-12-27T13:00:00Z", SIMDI, ileri_tarihli=2) == {"kod": "taze", "nitelik": "olculmus", "etiket": "veri güncel", "yas_saat": 1.5,
                                                                                 "ileri_tarihli_saat": 2, "bugun_olcum": True}
    # gün sınırı TSİ'dir (UTC değil): 26.12 21:30Z = 27.12 00:30 TSİ; UTC'ye göre dün olurdu
    gece = pd.Timestamp("2026-12-26T22:00:00Z")   # 27.12 01:00 TSİ
    assert ks.tazelik_durumu("2026-12-26T21:30:00Z", gece)["bugun_olcum"] is True
    assert ks.tazelik_durumu("2026-12-26T20:30:00Z", gece)["bugun_olcum"] is False   # 26.12 23:30 TSİ: yarım saat önce ama dün


def test_kaynak_ritmi_yalniz_bilinen_kaynakta():
    assert ou.olcum_ritmi("epias") == "EPİAŞ Şeffaflık verisi günde bir kez, gece alınır"
    assert ou.olcum_ritmi("sayac") == "sayaç dosyası yüklendikçe güncellenir"
    for kod in ("scada", "karisik", "yok", None, "bilinmeyen"):
        assert ou.olcum_ritmi(kod) is None, "tesis ölçümü canlı da dosya da olabilir: ritim uydurulmaz"
    # özetin kaynağı: bilinen üçlü + (varsa) ritim; öteki yanıtların üçlüsü değişmez
    assert ou.ritimli_kaynak_bilgisi("epias", 0, 0, True) == {**ou.kaynak_bilgisi("epias", 0, 0, True), "kaynak_ritim": "EPİAŞ Şeffaflık verisi günde bir kez, gece alınır"}
    assert ou.ritimli_kaynak_bilgisi("scada", 0, 0, True) == ou.kaynak_bilgisi("scada", 0, 0, True) == {"kaynak_kod": "scada", "kaynak_ad": "SCADA", "kaynak_etiket": "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)"}
    assert set(ou.kaynak_bilgisi("epias", 0, 0, True)) == {"kaynak_kod", "kaynak_ad", "kaynak_etiket"}
    assert ou.ritimli_kaynak_bilgisi("yok", 0, 0, False)["kaynak_kod"] == "yok"


def test_ritim_notu_isin_takvimiyle_uyumlu_ve_ozet_ucunda():
    """«günde bir kez, gece» iddiası worker takviminden: gece_epias_uretim günde bir kez, UTC 00:18'de (03:18 TSİ)."""
    import apps.api.main as api_main
    import apps.worker.main as worker_main
    from pvquant.config import Settings
    kaynak = inspect.getsource(worker_main)
    assert 'sch.add_job(_logla("gece_epias_uretim", gece_epias_uretim), "cron", hour=cfg.worker_hour_skill, minute=18)' in kaynak
    assert Settings.model_fields["worker_hour_skill"].default == 0
    assert "ritimli_kaynak_bilgisi(" in inspect.getsource(api_main._olcum_kaynagi)
    # asgari kapsam: hizmet sağlığı sözlüğü ve alarm eşiği bu pakette değişmez
    from pvquant.services import durum_sozlugu as ds
    assert ds.ESIK["olcum_dikkat_saat"] == 48.0 and ds.ETIKET[ds.Durum.SAGLIKLI][0] == "Sağlıklı"
