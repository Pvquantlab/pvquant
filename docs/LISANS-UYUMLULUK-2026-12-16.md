# Hava verisi lisans uyumluluğu — 16.12.2026 (ürün sahibi kararı; FABLE_HANDOFF §30)

| Kaynak | Erişim | Ticari SaaS | Şart |
|---|---|---|---|
| CAMS solar radiation time-series (+McClear) | `pvlib.iotools.get_cams` → SoDa WPS (kayıtlı e-posta, 500 istek/gün) | Copernicus Lisansı md.4 ✓; SoDa ücretsiz servis md.1 ✓ | **SoDa md.2:** ham/yeniden kurulabilir seri üçüncü tarafa verilmez → `atif.HAM_SERI_DISA_VERILMEZ`, API statik testi; Copernicus md.5 bildirimi + reddi künyede |
| PVGIS v5.3 SARAH-3 | `get_pvgis_hourly` (JRC) | CC BY 4.0 ✓ | kaynak + lisans bağlantısı |
| ERA5 / ERA5-Land | `cdsapi` (CDS anahtarı) | Copernicus Lisansı ✓ | C3S bildirimi + reddi künyede |
| NASA POWER | hourly/point API | ABD federal, kısıt yok ✓ | sürüm (Hourly 2.x) + erişim tarihi künyede; yayın/yeniden dağıtım bildirimi rica (dış iletişim ayrı karar) |

Kaynak sırası (`OTOMATIK_SIRA`), CAMS ve kalibrasyon davranışı **değişmedi**. Doğrulama kayıtları: `atif.LISANS_DOGRULAMA` (2026-12-16). Künye/rapor/Hakkında bildirim cümlelerini `atif.bildirimler` üretir.
İsteğe bağlı sonraki adım: CAMS'ı ADS'ten doğrudan çekmek (SoDa md.2 ve istek sınırı tamamen kalkar; ADS anahtarı + lisans kabulü ürün sahibi hesabında).
