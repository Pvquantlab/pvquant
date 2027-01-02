# M5 — Literatür danışma katmanı (Türkiye Meteoroloji Atlası) · teknik not (10.12.2026)

**Ne:** Santralim «Hava verisi kaynakları» kartında, bölgeye göre literatür temelli kaynak önerisi (ışınım / sıcaklık / rüzgar). Kaynak
seçim listelerinde bileşen başına **tam bir** seçenek «— Önerilen» etiketi alır; «Önerilen kaynakları seç» ve «Otomatik seçime dön»
yalnız **bekleyen** UI seçimini günceller (kayıt yok, kalibrasyon yok, dış istek yok; mevcut açık onay akışı aynen kalır).
Literatür kanıtı (atlas) ile santrale özgü ampirik kanıt (M4 `meteo_deneyleri`) **ayrı satırlarda** gösterilir; birleştirilmez, sıralanmaz.

**Değişmeyenler:** `meteo_motoru.KAYIT`, `OTOMATIK_SIRA`, `Plan` varsayılanı, kalibrasyon formülü/eşikleri/kabul kapıları, `kanit_service.ESIK`
ve `KIRACILAR_ARASI`, `/meteo/oneri` yanıtı, kalibrasyon künyesi (yazma yok), göç yok (DB v2682).

## Parçalar
| Katman | Dosya | Not |
|---|---|---|
| Veri | `src/pvquant/veri/meteo_atlas/oneri_matrisi_v1.0.1.json`, `literatur_oneri_semasi_v1.0.1.schema.json`, `SHA256SUMS` | atlas `13_NIHAI_SURUM_V1.0.1` birebir kopya; paket verisi (`pyproject` package-data) |
| Servis | `src/pvquant/services/atlas_service.py` | `yukle()` (jsonschema + PVQuant değişmezleri, `lru_cache`, **fail-closed**), `oneri(plant, kullanilabilir)` (M4 ile aynı `kanit_service.bolge_bul`) |
| API | `GET /v1/plants/{id}/meteo/literatur` (`apps/api/main.py`) | `gecerli_kullanici` (izleyici okur), kiracı santralı, kullanılabilirlik `/meteo/kaynaklar` ile aynı kaynaktan; POST yok |
| Web | `types.ts` `MeteoLiteratur`, `client.ts` `meteoLiteratur`, `lib/meteoPlan.ts` (`literaturPlani`, `onerilenMi`, `planEsitMi`, `literaturOzeti`, `literaturSatirlari`), `Santralim.tsx` | kart: Bölge · Literatür temelli öneri · Santrale özgü performans kanıtı · «Bilimsel dayanaklar ve sınırlamalar» (katlanır) |
| Testler | `tests/test_m5_literatur.py` (6), `web/test/meteoPlan.test.ts` (+3) | 21 hücre / 7 plan / 2-8-11 dağılım, K-1, kullanılamayan kaynak, bilinmeyen bölge, bozuk atlas, uç, M4 paritesi |

## Karar kuralları (`atlas_service._bilesen`)
1. LOW / INSUFFICIENT → «otomatik» (sebep: «Düşük kanıt düzeyi — …» / «Kanıt yetersiz — otomatik seçim önerilir»).
2. MEDIUM / HIGH → atlasın `en_iyi_veri_seti` KAYIT'ta, bileşeni veriyor ve ortamda kullanılabiliyorsa koşullu öneri; metin `oneri_turu` sözlüğünden (üstünlük iddiası yok).
3. Kaynak yok / yetenek yok / kullanılamıyor → «otomatik» + kısa sebep (`kaynak_eksik`).
4. Bölge yok (`bolge_bul` None) → «otomatik» (`hata` alanı açıklar).
5. Atlas doğrulanamadı → `yuklendi:false`, «otomatik»; UI «Literatür katmanı kullanılamıyor — otomatik seçim». Kalibrasyon/kaynak seçimi etkilenmez.
6. Kullanıcının bekleyen seçimi hiçbir yüklemede/santral değişiminde değiştirilmez (yalnız açık düğme).

## Atlas sürümünü güncelleme (tahmin mantığına dokunmadan)
1. Yeni atlas JSON + şemayı `src/pvquant/veri/meteo_atlas/` altına sürüm ekiyle koy; `SHA256SUMS`'ı yenile (`shasum -a 256 *.json > SHA256SUMS`).
2. `atlas_service.ATLAS_SURUM` sabitini yeni sürüme çek (dosya adları sabitten türetilir).
3. `pytest tests/test_m5_literatur.py` — değişmezler (21 hücre, 7 plan, otomatik zincir = `OTOMATIK_SIRA`, K-1, `otomatik_plan_degisti=false`, plan kaynakları KAYIT'ta ve bileşen yetenekli) ve beklenen dağılım testini yeni dağılıma göre güncelle (gerekçeyle).
4. Doğrulama başarısızsa katman kendiliğinden kapanır (fail-closed) — ürün çalışmaya devam eder; önce atlas düzeltilir.
5. UI'da atlas adı/sürümü/tarihi ve sağlama (ilk 12 hex) görünür; müşteri metinleri `oneri_turu` sözlüğü ve atlas `kisitlar/atiflar` alanlarından gelir; kod değişikliği gerekmez.

## Lisans / erişim notları (M5 yüzeyinde hukuki yorum gösterilmez)
- Atıf/lisans tek kaynağı `ext/kaynak/atif.py` (mevcut «Kaynak ve lisans» satırı). Atlasın lisans alanları UI'ya taşınmaz.
- CAMS erişimi kodda `pvlib.iotools.get_cams` (e-posta ile SoDa web servisi); `atif.py` ADS/CC BY 4.0 künyesi taşır → **erişim yolu (SoDa) koşulları çözülmemiş** (atlas LIS-14) — ürün sahibi kararı; M5 veri kullanımını değiştirmez.
- NASA POWER ticari kullanım yazılı teyidi **çözülmemiş** (atlas) — `atif.py` «Açık (NASA veri politikası)» yazar; ayrı ticarileştirme kararı.
