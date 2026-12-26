# Solargis Evaluate PDF adli çıkarımı — müşteri panelinin kaynak ölçütü (26.12.2026, ürün sahibi kararı)

Müşteri panelinin yazı tipi, paleti, tablo dili ve grafik dili aşağıdaki üç PDF'ten **ölçülerek** alınmıştır; tahmin yoktur.
Yalnız tasarım dili alınır: Solargis logosu, adı ve metinleri panele taşınmaz. Değerlerin jeton karşılığı
[jetonlar.md](jetonlar.md) «Solargis PDF standardı» bölümünde, bekçisi `web/test/panel/solargis-pdf-standardi.test.ts` dosyasındadır.

## Kaynak

`~/Desktop/SGEvaluate_42074TighedouineMarrMA_AdnPnhNzPU_PV_Report_en/`

| Dosya | Sayfa | Üretici | Bu belgede |
|---|---|---|---|
| `…_PV_Report_en.pdf` | 31 (A4) | puppeteer + pdf-lib | «Rapor» |
| `…_PV_Summary_en.pdf` | 11 (A4) | puppeteer + pdf-lib | «Ek I» |
| `…_PV_Layout_en.pdf` | 1 (A3) | QGIS 3.40 + pdf-lib | «Ek II» |

Yöntem: `pdffonts` (gömülü yazı tipleri), PyMuPDF 1.26 `get_text("dict")` (her metin parçasının ailesi, puntosu, rengi) ve
`get_drawings()` (her vektör yolun dolgu ve çizgi rengi, kalınlığı, türü). Sayfalar 110 dpi'de görsele çevrilip gözle doğrulandı.
PDF tarayıcıdan basıldığı için 1 pt = 1,333 CSS px (0,75 pt çizgi = 1 px).

## 1. Yazı tipi

| Bulgu | Değer |
|---|---|
| Gömülü aile (Rapor, Ek I) | **IBM Plex Sans**: Regular (400), Medium (500), SemiBold (600), Bold (700) |
| Gömülü aile (Ek II) | IBM Plex Sans (Regular, Italic, Bold) + IBM Plex Sans Condensed (Light, Regular, Medium: yalnız harita üstü etiket) |
| Gömülü olmayan | Helvetica: yalnız pdf-lib'in bastığı alt bilgi («Report ID … © 2026 Solargis», sayfa no). Tasarım ailesi değil |
| Tek seferlik | OpenSans-Regular: Rapor s. 10'da tek bir «ﬃ» bağı (yedek glif). Tasarım ailesi değil |
| Lisans | SIL OFL 1.1: açık kaynak, ikiz gerekmez |
| Web karşılığı | `@fontsource/ibm-plex-sans` 400 / 500 / 600 / 700 (latin + latin-ext: ğ Ğ ı İ ş Ş ₺ var), kendi sunucumuzdan, `shell/panelStil.ts` tembel parçasında |

Faz 2'de (25.12.2026) seçilen aile ölçümle doğrulandı: değişiklik gerekmedi. Condensed kesim panelde kullanılmaz (harita yok).

## 2. Tipografi ölçeği

| PDF rolü | PDF | CSS px (×1,333) | Panel jetonu (×1,556, taban 12 px) |
|---|---|---|---|
| Kapak başlığı | Bold 22 pt | 29,3 | `--t-kpi-birincil` 34 (sayfanın tek karar sayısı) |
| Kapak alt satırı, üst etiket | Regular / Bold 16 pt | 21,3 | `--t-buyuk` 28 (özet bandı sayısı; onaylı Genel bakış iskeleti) |
| Bölüm başlığı («4 Solar resource») | Bold 14 pt | 18,7 | `--tr-baslik` = `--t-baslik` 22 |
| Alt bölüm («7.2 Monthly…») | Bold 11 pt | 14,7 | `--tr-bolum` = `--t-bolum` = `--t-kart-baslik` 17 |
| Gövde, «Notes:» satırı | Regular 9 pt | 12 | `--tr-govde` = `--t-govde` 14 |
| Tablo / şekil etiketi («Table 7.2» + başlık) | Bold 9 pt + Regular 9 pt | 12 | `--tr-etiket` 14 (numara 700, başlık 400) |
| Tablo hücresi, eksen, lejant | Regular 6 pt (toplam satırı SemiBold 6 pt) | 8 | `--tr-tablo` = `--t-tablo` 12,5 (taban) |
| Üst bilgi, kapak mikro etiketi | Bold / Regular 7 pt, büyük harf + aralık | 9,3 | `--tr-mikro` 12 (taban) |
| Ek I başlığı | Medium 18 pt / Medium 10 pt | 24 / 13,3 | aynı ölçek |

Kural: **panel px = PDF pt × 1,556** (gövde 9 pt → 14 px), okunurluk için **12 px tabanı**. Harf aralığı 0; yalnız büyük harfli mikro
etikette aralık. Sayılar eşit genişlikte (`tabular-nums`) ve sağa hizalı.

## 3. Renk — açık yüz (PDF'ten birebir)

| Rol | PDF değeri | Nerede ölçüldü | Jeton |
|---|---|---|---|
| Rapor kâğıdı | `#FFFFFF` | sayfa zemini | `--kart` |
| Çalışma zemini, şekil şeridi | `#F4F5F7` | Şekil 7.1 başlık şeridi | `--zemin`, `--dolgu-hafif` |
| Tablo başlık dolgusu | `#EEEEEE` | her tablonun başlık satırı (13,5 pt yüksek) | `--tablo-bas` |
| Ara toplam / grup satırı dolgusu | `#EDEFF1` | Tablo 7.1–7.5 ortalama ve toplam satırları | `--dolgu` |
| Birincil mürekkep | `#000000` | gövde, başlık, tablo | `--metin` |
| İkincil mürekkep | `#555555` | şekil içi ikincil etiket | `--ikincil` |
| Soluk mürekkep | `#656565` | Ek II koordinat ve kaynak notu | `--soluk` |
| Tablo satır kuralı | `#AAAAAA`, 0,75 pt (1 px) | her tablo satırının altı | `--kenar-guclu` |
| Kapak ayracı | `#A5ADBA`, 0,75 pt | kapak yatay çizgileri | `--seri-gece` (aynı ton) |
| Soğuk gri çizgi | `#D0D5DB` | p10–p90 bandı | `--kenar` |
| Kıl ızgara | `#E6E6E6`, 0,75 pt | grafiklerin yatay ızgarası | `--kenar-hafif`, `--chart-grid` |
| Koyu taban kuralı | `#333333`, 0,75 pt | grafiklerin y = 0 çizgisi | `--kural`, `--chart-baseline` |
| Arduvaz (koyu) | `#16253B` | ortalama çizgisi 1,5 pt, min/maks bıyığı 0,75 pt | `--vurgu`, `--seri-ref` |
| Arduvaz (orta) | `#364863` | performans oranı çizgisi | `--vurgu-2` |
| Arduvaz (açık) | `#4B5B75` | kayıp diyagramı okları 1 pt | `--chart-limit` |
| Mercan (PVOUT, kapak üst etiketi) | `#E44848` | PVOUT çubuk ve çizgileri; bandı `#E69494` %80 | `--mercan`, `--seri-pvout` |
| GHI mavisi | `#517FDB` | Şekil 4.1 sol | `--seri-ghi`, `--chart-p50-future` (tahmin) |
| DNI turuncusu | `#F9824A` | Şekil 4.1 sağ | `--seri-dni` |
| DIF / D2G turkuazı | `#66D4CC` | Şekil 4.2 sol | `--seri-dif` |
| GTI yeşili | `#71BF39`; bandı `#B8DF9C` %80 | Şekil 4.2 sağ, 4.3 | `--seri-gti` |
| En uygun çalışma yeşili | `#58AC27` | Şekil 7.9 | `--seri-optimum` |
| Kırpma amberi | `#FFB32D` | Şekil 7.9 «Self clipping» | `--seri-kirpma`, koyu yüzde `--chart-actual` |
| Gece dilimi grisi | `#A5ADBA` | Şekil 7.9 «Night slots» | `--seri-gece` |
| Belirsizlik p01–p99 / p10–p90 | `#DFE2E7` / `#D0D5DB`, %80 | Şekil 7.6 | `--chart-band-future` / `--chart-band2-future` |
| Hata | `#CC0000` | Şekil 2.3 kırmızı etiket | `--hata` |
| Isı tablosu rampası | `#BCCEC1` → `#FDE19C` → `#FFBE8C` → `#F2906D` → `#E7695D` | Tablo 7.3, 7.5 | `--isi-1` … `--isi-5` |

## 4. Geometri

| Kural | Ölçüm |
|---|---|
| Köşe | Bütün tablo, çubuk ve şerit yolları `re` (dikdörtgen): **yarıçap 0**. Eğri yalnız gerçek dairede (lejant noktası, veri imi) |
| Gölge, gradyan, cam | Yok (tek gradyan Solargis logosu; panele alınmaz) |
| Tablo | Yalnız yatay kural; dikey çizgi yok. Başlık satırı dolgulu; sayılar sağa hizalı; ilk sütun sola. Satır kuralı her satırın altında 1 px |
| Tablo etiketi | «Table 7.2» kalın + başlık normal, tablonun ÜSTÜNDE; not («Notes: …») tablonun ALTINDA, gövde puntosunda, kutusuz |
| Parametre tablosu (Ek I) | İki sütun (ad · değer), başlıksız, her satırın altında 1 px kural |
| Ek II veri paneli | Grup başlığı `#EEEEEE` şerit üstünde kalın; satırlar `#E5E5E5` kıl çizgi; lejant altta, kare örnek + ad |
| Grafik ızgarası | Yalnız yatay, `#E6E6E6` 1 px; dikey ızgara yok; x ekseni tabanı `#333333` 1 px; eksen çizgisi ve çentik yok |
| Çubuk | Düz dolgu, köşesiz; min/maks bıyığı `#16253B` 1 px; yığında dilimler arası 1 px beyaz ayraç |
| Çizgi | Seri 1 px (küçük çoğul) ya da 2 px (vurgulu); ortalama 2 px arduvaz; veri imi 4 px daire |
| Lejant | Grafiğin ALTINDA, ortalı, yatay; örnek 8 px kare (çubuk), kısa çizgi (çizgi) ya da daire (yığın) |
| Birim | Y ekseninde köşeli ayraçla, dikey: `[kWh/kWp]` |

## 5. Koyu yüz (türetilmiş eş palet)

PDF'in koyu sürümü yoktur. Koyu yüz, PDF'in kendi arduvaz ailesinden kurulur: yüzeyler `#0E1826` (zemin) · `#16253B` (kart, PDF arduvazı) ·
`#20324C` (dolgu, tablo başlığı); mürekkep `#F4F5F7` · `#D0D5DB` · `#A5ADBA` (üçü de PDF tonu); çizgiler `#4B5B75` · `#364863` · `#2A3A54`;
koyu taban kuralının eşi `#A5ADBA`. Seri renkleri PDF'teki değerleriyle AYNEN kullanılır: koyu kartta hepsi ≥ 3 : 1
(mercan 3,91 · GHI mavisi 3,97 · turuncu 6,11 · yeşil 6,77 · amber 8,62). Belirsizlik bantları `#A5ADBA`'nın %20 ve %36 saydam katmanı.
Metin eşikleri ≥ 4,5 : 1, kontrol ve işaret eşikleri ≥ 3 : 1 (`web/test/panel/faz2-tasarim-sistemi.test.ts` ve `test/grafik/jeton.test.ts`).

## 6. PDF'ten bilinçli sapmalar (erişilebilirlik ve ürün sözleşmesi)

| Konu | PDF | Panel | Neden |
|---|---|---|---|
| En küçük punto | 6 pt (8 px) | 12 px | ekranda okunurluk; ürün kuralı «12 px altında metin yok» |
| Gerçekleşen üretim rengi (açık yüz) | amber `#FFB32D` beyazda 1,79 : 1 | `#C27803` (3,51 : 1) | «amber = yalnız gerçekleşen» sözleşmesi + grafik nesnesi ≥ 3 : 1; koyu yüzde PDF amberi birebir |
| Mercan metin | `#E44848` beyazda 3,95 : 1 | metinde `--mercan-metin` `#C93232` (5,27) | metin ≥ 4,5 : 1; grafik dolgusunda PDF değeri birebir |
| Kontrol sınırı | PDF'te kontrol yok | `#777777` (4,48 : 1) | girdi ve seçim sınırı ≥ 3 : 1 |
| Kontrol köşesi | 0 | düğme, girdi, etiket, **açılır menü ve panel 2 px** (26.12 sahip kararı: OS hapı değil, keskin ama köşesiz de değil); kart, tablo 0 | etkileşimli öğe ayırt edilsin; 0–2 px keskin geometri |
| Tahmin serisi | PVOUT mercanı | GHI mavisi `#517FDB` | «mavi = tahmin» sözleşmesi; mercan uzun dönem beklenen üretimde (Aylık beklenti) |
