"""T5 (21.12.2026) — tahmin motoru DEĞERLENDİRME / DENEY yolu.

Bu paket yalnız ölçer ve kıyaslar: model adayları, kalibrasyon denemeleri, kaynak planı ve kayıp modeli senaryoları burada, üretim
tahmin zincirinin DIŞINDA çalışır. Hiçbir modül `forecast_values`, `calibrations`, `ml_models`, `konformal_ayar`, `mod_c_aktivasyon`
ya da ayar/bayrak yazmaz; worker işi ve takvim kancası yoktur. Üretim yolu (`forecast_service`, `apps.worker`, tahmin uçları) bu
paketi içe aktarmaz (bekçi: tests/test_t5_deney_yolu_siniri.py). Çekirdek (pipeline/models/ext.tahmin) değişmez; deneyler çekirdeğin
mevcut arayüzlerini (`forecast_7day`, `calibrate_from_scada`, `konformal_service.*`, `dengesizlik_service.saatlik_hesap`) çağırır.

Paketler: secim (ortak veri seçimi, TEK yer) · model_kiyas (A) · maliyet_kiyas (B) · hata_nedeni (C) · yeni_musteri (D) ·
bolgesel_meteo (E) · atlas (F) · kar_kirlenme (G) · belirsizlik (H). Tek komut: `python scripts/t5_degerlendir.py`.
Sonuçlar ölçümdür; kabul, üstünlük, kesin kazanım ya da aktivasyon kararı değildir."""
DENEY_SURUMU = "t5-2026-12-21"
