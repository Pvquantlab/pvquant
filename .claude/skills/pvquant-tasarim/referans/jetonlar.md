# Jetonlar — iki yüz, tek sözleşme

Kaynak dosyalar (gerçek değerler HER ZAMAN oradan okunur, burası harita):
- Panel: `web/src/index.css` (`:root` + koyu yüz blokları) — **Faz 2'den (25.12.2026) beri müşteri paneli RAPOR DİLİNDE** (aşağıda
  «Rapor dili»): `--font` = `--display` = IBM Plex Sans, `--mono` (IBM Plex Mono — YALNIZ kod/anahtar/kimlik), `--chart-*` uzayı.
  Gövde düzeyinde `tabular-nums`. Giriş ekranları (platform giriş kapısı dâhil) ve vitrin gövdesi aynı dosyadaki iki `:where()` bloğuyla
  Faz 2 öncesi değerleri okur (Inter Variable, 8 / 12 / 999 köşe, eski palet). **26.12.2026: platform kabuğu (`/yonetim`, oturum açıldıktan
  sonra) müşteri paneliyle AYNI jetonları okur** (rapor dili; platforma özgü jeton yoktur, kimlik işareti `--mercan` + `--vurgu` / `--vurgu-ustu`).
- Vitrin: `web/src/features/vitrin/vitrin.css` — `--vt-*` uzayı. Kök blok (satır 1–60) tarihsel;
  13.10.2026 «JUA KATMANI» tipografi ve zemin sistemini verir (mürekkep #0B0E15, gövde #404551, koyu zemin #0B0E15,
  tek aile Inter Tight; kaynak envanter: Desktop/jua/jua-tasarim-envanteri.md).
  **24.12.2026'dan beri dosyanın SONUNDAKİ «MKT01 KATMANI» kazanır (ürün sahibi kararı, aşağıda «Vitrin üç renk»).**
- **Vitrin koyu terminal tuvali (31.12.2026):** `--vt-t-zemin` #0E1826 (düz zemin; iki duraklı eski zemin kalktı) · `--vt-t-cam`
  rgba(248, 250, 252, .1) · `--vt-t-yazi` #F1F5F9 · `--vt-t-soluk` #A3B4C8 · `--vt-t-gercek` #FBBF24 · `--vt-t-tahmin` #38BDF8 ·
  `--vt-t-fazla` #34D399 · `--vt-t-eksik` #FB7185 · `--vt-t-sinir` #94A3B8 · `--vt-t-gok` #FDE047 (yalnız açık gökyüzü yayı ve imi; veri
  rengi değildir). Değerler `grafikler/cizim.ts` içindeki `THEMES.dark` ile aynıdır (bekçi: `web/test/vitrin/tasarim.test.ts`).
  Koyu zemin kalibrasyonu (31.12.2026, ikinci tur): gerçekleşen #F59E0B → #FBBF24, soluk yazı #94A3B8 → #A3B4C8; çizicide yalnız
  gerçekleşenin öncü noktası açık kehribar #FDE68A, şerit kenarı ve program düğümü açık mavi #7DD3FC (ayrı jeton değil, palet anahtarı).
  **12 px tabanının tek istisnası:** tuvalin İÇİNDEKİ yazılar referansla birebirdir — eksen 500 / 11 px, haplar ve EAK rozeti 600 /
  10,5 px (IBM Plex Sans). Şerit, gösterge ve dipnot (DOM) 12 px ve üstündedir; tuvalde başka boyut kullanılmaz (aynı bekçi).

## Rapor dili — müşteri panelinin jeton katmanı (Faz 2, 25.12.2026; ürün sahibi kararı)

Kaynak: onaylı «Veri ve Saha Bağlantısı» tasarımı (Solargis'in sakin rapor dili: nötr zemin, ince çizgi, lacivert mürekkep). Müşteri
panelinin 18 sayfası bu değerlerden çizilir; **bu bölüm aşağıdaki eski bölümlerin müşteri paneli için geçerli güncel hâlidir** (eski
bölümler platform ve giriş yüzünün değerlerini ve rol ayrımının gerekçesini belgeler). Bekçi: `web/test/panel/faz2-tasarim-sistemi.test.ts`.

| Rol | Jeton | Açık | Koyu | Kural |
|---|---|---|---|---|
| Zemin · kart · yan menü | `--zemin` · `--kart` · `--yan` | #F4F5F7 · #FFFFFF · #FFFFFF | #0E1826 · #16253B · #16253B | kart ayrımını gölge değil ince çizgi taşır (kart/zemin açık 1,09 · koyu 1,16) |
| Opak dolgu | `--dolgu` · `--dolgu-hafif` | #EDEFF1 · #F4F5F7 | #20324C · #1B2B43 | tablo başlığı, nötr etiket, üzerine gelince; saydam tint gerekiyorsa `--yuzey` / `--yuzey2` |
| Mürekkep | `--metin` · `--ikincil` · `--soluk` | #000000 · #555555 · #656565 | #F4F5F7 · #D0D5DB · #A5ADBA | üçü de HER yüzeyde ≥ 4,5 : 1 (zemin + yüzey2 dahil) |
| Üçüncül mürekkep | `--silik` | #767676 | #A5ADBA | YALNIZ kart yüzeyinde (yer tutucu, üçüncül not): açık zeminde 4,17 kalır |
| Çizgi | `--kenar-guclu` · `--kenar` · `--kenar-hafif` | #AAAAAA · #D0D5DB · #E6E6E6 | #4B5B75 · #364863 · #2A3A54 | güçlü: tablo kuralı, sekme ve özet şeridi · kenar: kart · hafif: kart içi ayraç |
| Kontrol sınırı | `--kenar-kontrol` | #777777 | #7C8BA4 | girdi, seçim, onay kutusu: kartta 4,48 / 4,47 (≥ 3 : 1) |
| Vurgu (eylem, seçim) | `--vurgu` · `--vurgu-ustu` · `--vurgu-2` | #16253B · #FFFFFF · #364863 | #F4F5F7 · #16253B · #D0D5DB | birincil düğme dolgusu / üstündeki metin / üzerine gelince; etkin sekme çizgisi `--odak` |
| Bağlantı | `--vurgu-metin` · `--baglanti-ustu` | #364863 · #000000 | #DCE8FF · #FFFFFF | altı çizili; üzerine gelince koyulaşır |
| Odak | `--odak` · `--halka` | #16253B · rgba(22,37,59,.22) | #BED2FA · rgba(190,210,250,.30) | 2 px halka; vurgulanan kartta 3 px yumuşak halka |
| Etkin olmayan | `--pasif-metin` · `--pasif-zemin` · `--pasif-kenar` | #6E6E6E · #F4F5F7 · #D0D5DB | #8D9AB1 · #1B2B43 · #2F4160 | soluk ama okunur (≥ 4,5 : 1); üzerine gelince değişmez |
| Başarı · uyarı | `--basari-*` · `--uyari-amber-*` | #166534 / #E8F3EC · #8A5206 / #FBF0DC | #7BD9A3 / %14 · #E3B06A / %16 | durum etiketi; grafik amberiyle AYRI (aşağıda) |
| Hata | `--hata` | #CC0000 | #FF9A9A | YALNIZ gerçek hata ve doğrulama uyarısı |
| İnce iz · şerit | `--iz` · `--bant` / `--bant-kenar` | #D0D5DB · #F4F5F7 / #D0D5DB | #4B5B75 · #20324C / #4B5B75 | ilerleme çubuğunun boş kısmı · kart içi ekleme şeridi |
| Yükseltilmiş yüzey | `--menu-*`, `--golge-menu`, `--golge-kutu` | beyaz, gölgesiz, 1 px güçlü çerçeve | #20324C, gölgesiz | 26.12.2026: gölge yok (`--golge-*` = `none`); yükseltilmiş yüzeyi çerçeve ayırır |

- **Yazı tipi:** IBM Plex Sans 400 / 500 / 600 / 700 (`--font` = `--display`; yığında Inter yedek). Dosyalar `web/src/shell/panelStil.ts`
  tembel parçasında, panel kabuğuyla iner (kabuk yazılar için en çok 1,2 sn bekler). `Kabuk.tsx` giriş demetinde olduğu için içe aktarım
  oraya KONMAZ. Eski kurallardaki 450 / 550 / 650 ağırlıkları 400 / 600 / 700 çizilir. 16.11.2026 «tek aile Inter» kararı müşteri panelinde
  bu kararla değişti; «tek aile» ilkesi sürüyor (başlık, gövde, tablo, KPI aynı aile; mono yalnız kod).
- **Rapor ölçeği** (TEK ölçek, 26.12.2026; kural: PDF pt × 1,556, taban 12 px): `--tr-baslik` 22 · `--tr-bolum` 17 · `--tr-etiket` 14 · `--tr-govde` 14 ·
  `--tr-ikincil` 13 · `--tr-tablo` 12,5 · `--tr-kunye` 12 · `--tr-mikro` 12 (büyük harfli mikro etiket) · `--tr-sayi` 28 (özet bandı sayısı). Eski `--t-*`
  adları aynı değerleri taşır (`--t-baslik` 22, `--t-bolum` 17, `--t-govde` 14, `--t-ikincil` 13, `--t-tablo` 12,5, `--t-buyuk` 28, `--t-kpi-birincil` 34);
  ayrı «taşınmamış sayfa» ölçeği kalmadı. **12 px altında metin yok.**
- **Köşe (26.12.2026, PDF'in keskin geometrisi):** kap `--rk` 0 px (kart, rapor yaprağı, tablo, menü, pencere, çekmece); kontrol `--r` = `--r-hap` 2 px
  (düğme, girdi, parçalı seçim); `--r-etiket` 2 px (durum etiketi dikdörtgendir, hap değil). Çubuk ve ilerleme izi köşesizdir. Gerçek daireler (nokta,
  avatar, radyo imi) jeton kullanmaz.
- **Sabit yüzler:** giriş ekranları (`.giris`: müşteri girişi, parola yenileme, platform giriş kapısı ve zorunlu iki adım kurulumu) ve vitrin
  (`.vt`) için `:root:where(:has(.giris), :has(.vt))` ve koyu eşi, Faz 2'de değeri değişen HER jetonun eski değerini taşır; `:where()` ek
  özgüllük vermez, platform giriş kapısının kendi blokları (`:root[data-yuz="platform"]:has(.giris)`) eskisi gibi üstüne yazar. Panel jetonunun
  değeri değişirse eski değer bu bloğa ve testteki `ESKI_ACIK` / `ESKI_KOYU` tablosuna eklenir. Platform kabuğu 26.12.2026'da bu bloktan çıktı.
- **Stil dosyası kuralı:** `web/src/ui/ui.css` ve yeniden tasarlanan ekran CSS'leri jeton TANIMLAMAZ; ham renk, gradyan, cam ve jeton dışı
  gölge içermez; kullandığı her jeton `index.css`'te tanımlıdır. Yeni ekranın CSS'i testteki `RAPOR_STILLERI` listesine eklenir.
- **Bilinen kalanlar (26.12.2026):** giriş ekranları (platform giriş kapısı dâhil) ve vitrin bu standardın DIŞINDA, Faz 2 öncesi değerlerde sabittir.
  Müşteri panelinde ve platform kabuğunda eski kobalt / lacivert vurgu, hap köşe, gölge ve 12 px altı punto kalmadı (bekçiler:
  `solargis-pdf-standardi.test.ts`, `platform-solargis.test.ts`).

## Solargis PDF standardı (26.12.2026; ürün sahibi kararı) — ölçülen değerler ve yeni jetonlar

Kaynak ölçüm ve gerekçeler: [solargis-pdf.md](solargis-pdf.md). Bu bölüm «Rapor dili» tablosunu tamamlar; bekçi `web/test/panel/solargis-pdf-standardi.test.ts`.

| Rol | Jeton | Açık | Koyu | Kural |
|---|---|---|---|---|
| Tablo başlık dolgusu | `--tablo-bas` | #EEEEEE | #20324C | her tablonun başlık satırı; ara toplam satırı `--dolgu` |
| Koyu taban kuralı | `--kural` | #333333 | #A5ADBA | grafiğin y = 0 çizgisi, güçlü alt kural |
| Mercan (PVOUT) | `--mercan` · `--mercan-metin` | #E44848 · #C93232 | #E44848 · #E69494 | grafik dolgusu PDF değerinde; METİNDE `--mercan-metin` (≥ 4,5 : 1) |
| Tahmin (GHI mavisi) | `--chart-p50-future` · `--chart-p50-past` · `--chart-p50-strong` | #517FDB · #668DDF · #3562C4 | #517FDB · #4D74C6 · #8FB0F2 | «mavi = tahmin»; güçlü ton metin ve vurgulu çizgi |
| Gerçekleşen (amber) | `--chart-actual` | #C27803 | #FFB32D | «amber = yalnız gerçekleşen»; açıkta 3 : 1 için koyu ton, koyuda PDF amberi |
| Belirsizlik bandı | `--chart-band-future` · `--chart-band2-future` | rgba(223,226,231,.8) · rgba(208,213,219,.8) | rgba(165,173,186,.20) · rgba(165,173,186,.36) | PDF p01–p99 / p10–p90 soğuk grileri; dış bant açık, iç bant koyu |
| Izgara · taban · eksen | `--chart-grid` · `--chart-baseline` · `--chart-axis-text` | #E6E6E6 · #333333 · #333333 | #2A3A54 · #A5ADBA · #D0D5DB | yalnız yatay kıl ızgara; eksen çizgisi ve çentik yok |
| Sınır · şimdi | `--chart-limit` · `--chart-now` | #4B5B75 · #16253B | #A5ADBA · #F4F5F7 | PDF arduvaz ailesi |
| Uzun dönem beklenen üretim | `--ch-cubuk` | #E44848 | #E44848 | PVOUT mercanı (PDF Şekil 7.3); bugünkü ekranlarda bu rolde seri yok (karar 26.12.2026: ölçülen üretim amber kalır) |
| Çubuk vurguları | `--cubuk-vurgu` · `--ch-dusuk` · `--cubuk-notr` | #16253B · #909090 · #000000 | #8D9AB1 · #62718C · #8D9AB1 | «son ay» · «en düşük ay» · nötr dolu çubuk (Finansal etki nakit köprüsü). Koyu zeminde parlak beyaz çubuk yok: orta / koyu kayrak, kartta ≥ 3 : 1 |
| Seri paleti | `--seri-pvout` · `--seri-ghi` · `--seri-dni` · `--seri-dif` · `--seri-gti` · `--seri-optimum` · `--seri-kirpma` · `--seri-gece` | #E44848 · #517FDB · #F9824A · #66D4CC · #71BF39 · #58AC27 · #FFB32D · #A5ADBA | aynı | PDF grafik renkleri birebir; koyu kartta hepsi ≥ 3 : 1 |
| Isı tablosu rampası | `--isi-1` … `--isi-5` · `--isi-metin` | #BCCEC1 · #FDE19C · #FFBE8C · #F2906D · #E7695D · #000000 | aynı | PDF Tablo 7.3 / 7.5; hücre metni siyah (≥ 6,5 : 1) |
| Finans rolleri | `--fem-plan` · `--fem-plan-bant` · `--fem-olculen` · `--fem-resmi` | #3562C4 · #BED2FA · #9A5C07 · #166534 | #8FB0F2 · #28406B · #FFB32D · #7BD9A3 | kobalt kalktı: plan = tahmin mavisinin metin tonu, bant PDF soluk mavisi |
| Kritik | `--kritik` = `--uyari` = `--uyari-metin` · `--uyari-zemin` | #CC0000 · #FBEAEA | #FF9A9A · #3A2A3A | PDF hata kırmızısı; kritik etiket sakin tonda (zemin + mürekkep + 1 px çerçeve) |

- **Eski ortak sınıflar:** `web/src/shell/rapor.css` `.kart`, `.kpi`, `.ozet`, `table.veri`, `.rozet`, `.cip`, `.dugme`, `.girdi`, `.sekme`, `.kunye` ve kabuk
  sınıflarını panel kabuğunda (müşteri ve platform) rapor diline çevirir. Kapsam `:where(.kabuk)`: iki kabuk aynı kuralları okur; giriş ve vitrin
  kabuğun dışındadır. Platforma özgü yerleşim `features/yonetim/platform.css` (`:root[data-yuz="platform"] .kabuk` kapsamı, yükleme sırasından bağımsız).
- **PDF'ten bilinçli sapmalar** (12 px tabanı, açık yüzde gerçekleşen amberi, mercan metin tonu, kontrol sınırı ve 2 px kontrol köşesi):
  [solargis-pdf.md](solargis-pdf.md) «6. PDF'ten bilinçli sapmalar».

## Veri renk sözleşmesi (İHLAL EDİLEMEZ)

- **26.12.2026 (Solargis PDF standardı):** müşteri panelinde tahmin mavisi PDF'in GHI mavisi **#517FDB**, bantlar soğuk gri, koyu yüzde gerçekleşen amberi
  PDF amberi #FFB32D'dir (yukarıdaki «Solargis PDF standardı» tablosu). Anlam sözleşmesi DEĞİŞMEDİ; aşağıdaki eski değerler platform ve vitrinde geçerlidir.
- **Mavi #2D6FB5 = tahmin.** Panel: `--chart-p50-*`, bantlar mavi alfa türevleri.
  Vitrin: `--vt-veri-tahmin`. Geçmişte kalan tahmin saatleri AYNI ailenin soluk tonu (23.10.2026, altıncı tur):
  `--chart-p50-past` açık #5F8BC0 (3,5:1 beyaz) / koyu #5E8DBF (4,9:1 kart); bant kenarı da bu ton. Lejant örneği
  çizimle aynı kalınlık/çizgi türü — çizilmeyen kesikli lejantta gösterilmez.
- **Grafik amberi = YALNIZ gerçekleşen üretim** (`--chart-actual` / `--vt-veri-gerceklesen`; grafik paleti değişmez).
  **07.12.2026 (Aşama 2.9 B, ürün sahibi kabulü — sınırlı güncelleme):** durum UYARISI için AYRI bir «uyarı amberi» jeton çifti tanımlanır;
  grafik amberiyle paylaşılmaz, birbirinin zeminine taşınmaz: uyarı rozeti zemin/metin açık #FBF0DC / #8A5206, koyu #2A2416 / #E3B06A
  (önerilen adlar `--uyari-amber-zemin` / `--uyari-amber-metin`; 07.12 itibarıyla Genel bakış önizleme katmanında, index.css'e ayrı yetkiyle işlenir).
  Kırmızı yalnız KRİTİK (dolu rozet; açık #B3452B + beyaz, koyu #E9846A + #090D16); `--uyari`/`--vt-uyari` #B8421F ailesi kritik/tehlike için kalır.
  Eylem/eksik satırı ve telemetri gecikme metni uyarı amberi mürekkebini okur; eksik/doğrulanmamış veri nötr kalır.
- **İKİ-AMBER KARARI (Mühür A, 05.10.2026):** panel `--chart-actual: #E8940A`, vitrin
  `--vt-veri-gerceklesen: #C27803`. Bu BİLİNÇLİ: amberin tonu zemine göre seçilir —
  koyu/lacivert panel zemininde #E8940A kontrast için, beyaz vitrin zemininde #C27803
  (daha koyu, AA metin-komşuluğu) kullanılır. Kural: «amber tek ANLAM, zemine göre iki ton»;
  üçüncü bir amber tonu icat edilmez, iki ton birbirinin zeminine taşınmaz.
- **Grafik katmanı jetonları (29–30.11.2026, grafik-p0-tahmin):** `--chart-gece` (gece şeridi; açık rgba(11,14,21,.045) / koyu rgba(255,255,255,.05) — ızgaradan soluk, veri rengi değil). `--chart-actual` ÖLÇÜLDÜ: #E8940A beyaz kartta 2,42:1 (<3:1) → açık yüz #C27803 (3,51:1), koyu yüz #E8940A (7,11:1) — iki-amber kararının panel uygulaması, anlam aynı. Grafik katmanında (`web/src/grafik/`) hex/rgb literal YASAK; bekçi `web/test/grafik/jeton.test.ts` (jeton varlığı + kontrast). **30.11 görsel partisi:** bant alfaları yükseltildi (açık dış .14→.20, iç .28→.42; koyu .18→.26, .34→.48), gün sınırı .16→.26, gece .045→.07 / .09 — «soluk/çamur» bulgusu; 15g görünümü günlük ENERJİ çubuğu (kWh/MWh) + P10–P90 bıyığı; grafik kromu `.tahmin-grafigi .tg-*` sınıfları (KPI şeridi, lejant+araç çubuğu, not). **30.11 yeniden tasarım (referans temelli, A/B):** `--chart-p50-strong` (gelecek P50 güçlü mürekkep; açık #1B4F8F 7,0:1, koyu #9CC7F2), `--chart-gun-cift` (çift gün zebra, Yön B), `--chart-gece-raf` (eksen üstü gece rafı, Yön B), `--t-kpi-grafik` 24 px; gün adı ikinci eksende («30 Kas Pzt»), saat ekseni 00:00 yazmaz; AC etiketi kutulu; yön seçimi `?yon=A|B` / `localStorage.pvq_grafik_yon` (karar sonrası tek yön kalır, diğeri silinir).
- **Eylem (vitrin):** 24.12.2026'dan beri lacivert `--vt-eylem: var(--vt-lacivert)` (#0B1B3C; koyu zeminde odak ve ok
  `--vt-gece-eylem: var(--vt-gok)`). Ahududu #B11F47 KALKTI (odak halkası, atlama bağlantısı, etkin sekme çizgisi dahil).
  Kural aynı: eylem rengi yalnız düğme/bağlantı/odak; dekor ve grafikte yasak. R24 h1 vurgusu artık `--vt-gok-koyu`.

## Vitrin üç renk (MKT01, 24.12.2026 — ürün sahibi kararı; `vitrin.css` sonu «MKT01 KATMANI»)

Palet kilitli: **koyu lacivert + gök mavisi + amber**, zeminler nötr (beyaz / buz / koyu). Yeni renk icat edilmedi:
| Jeton | Değer | Kaynağı | Kullanım |
|---|---|---|---|
| `--vt-lacivert` / `--vt-lacivert-acik` | #0B1B3C / #12305F | `--vt-ust-murekkep` ve üst çubuk CTA hover tonu | birincil düğme (açık zemin), eylem/odak |
| `--vt-gok` | #8FD3FF | `--vt-jua-gok` | koyu zeminde vurgu, bağlantı oku, odak |
| `--vt-gok-koyu` | #1B4F8F | panel `--chart-p50-strong` (açık) | açık zeminde h1 vurgusu (büyük başlık) |
| `--vt-buz` | #EEF3FA | 15.10 «Dört adım» zemini | `--vt-bant` (krem #FEF0E6 KALKTI); kenarlar nötr gri #D9DDE4 / #C3CAD6 |
- **Amber sözleşmesi değişmedi:** üçüncü palet rengi amber yalnız gerçekleşen üretimdir; vurgu, düğme ya da süs olarak kullanılmaz.
- **Kalkanlar (geri gelmez):** lavanta #AA85FF, camgöbeği #0AB8DC, `--vt-jua-hale` (düğme halesi) ve `--vt-jua-metin` (gradyan
  metin) `none`; koyu zemin radyal ışıkları yalnız gök mavisi (.13 / .09). Giriş ekranının (`index.css .giris-marka`) ışıkları aynı değerlerde.
- **Ölçek (MKT01 v3):** bölüm başlığı en çok 54 px, hero başlığı en çok 62 px, bölüm dolgusu 108 px, içerik kartı yarıçapı 14 px. Vitrinde bundan büyük başlık ya da daha yuvarlak kart yazılmaz (emsaller «Sakin ölçek»); panel jetonları etkilenmez.
- **Düğme sistemi tek:** açık zeminde düz lacivert (`.vt-dugme--dolu`), koyu zeminde düz beyaz + lacivert yazı (`.vt-dugme--gece`),
  ikincil `.vt-dugme--cizgi` lacivert çerçeve; hover yalnız zemin tonu, bulanık gölge/hale YOK. Bekçi: `web/test/vitrin/mkt01.test.ts`.

**T2 (19.12.2026):** koyu `--soluk` #8C95A8 → **#9AA3B5** — kart-içi yüzeyde (`--yuzey` = kart + %7 beyaz; KPI/ölçüt grubu zemini) 13,5 px soluk metin 4,44:1 (< 4,5) ölçüldü; yeni değer kart 6,5 · yüzey 5,3 · yüzey2 4,6; `--ikincil` 8,9 ile üç kademe korunur. Açık tema değişmedi.

## Renk rolleri (07.12.2026, Paket 1 — referans tasarım d91301a; `web/src/index.css :root` ve `[data-tema="koyu"]`)

> **Faz 2 (25.12.2026):** rol ayrımı aynen geçerli; müşteri panelindeki DEĞERLER yukarıdaki «Rapor dili» tablosundadır (ör. etkileşim rengi
> kobalt #1E40AF yerine rapor laciverti #16253B). Aşağıdaki onaltılık değerler platform ve giriş yüzünde sürer.

Beş rol, beş ayrı jeton ailesi; bir rolün jetonu başka role verilmez:
| Rol | Jetonlar | Açık | Koyu | Kullanım |
|---|---|---|---|---|
| **Marka** | `--marka`, `--marka-acik`, `--marka-koyu`, `--marka-zemin` | #0E7C5A … | #3FB489 … | YALNIZ logo / güneş işareti / giriş yüzü markası. Seçim, odak, başarı ANLAMI TAŞIMAZ (eski kullanımlar 07.12'de taşındı). |
| **Etkileşim / seçim** | `--vurgu`, `--vurgu-metin`, `--vurgu-zemin`, `--vurgu-r` | #1E40AF / #1E40AF / rgba(30,64,175,.08) | #7FA6FF / #9DBBFF / rgba(127,166,255,.12) | bağlantı (`.plat-baglanti`), etkin menü (`--yan-aktif` = `--vurgu-zemin`), tema segmenti seçili, palet seçili satır, `accent-color`, odak halkaları (`:focus-visible`), kart numarası, girdi odak sınırı. Platform yüzü istisnası: `--vurgu*` := `--plat-vurgu*` (lacivert/mavi kalır). |
| **Başarı** | `--basari-zemin`, `--basari-metin`, `--basari` (nokta) | #E8F3EC / #166534 / #15803D | rgba(123,217,163,.12) / #7BD9A3 / — | `.rozet-ok`, `.kpi-delta.iyi`, «kopyalandı» onayı, `.ayar-durum.ok`. |
| **Uyarı (dikkat)** | `--uyari-amber-zemin`, `--uyari-amber-metin`, `--uyari-amber` (nokta/çizgi) | #FBF0DC / #8A5206 / #B86F05 | #2A2416 / #E3B06A / #E3B06A | `.rozet-uyari`, `.rozet-dikkat`, `.plat-rozet-sari`, `.kunye-uyari` (eylem/eksik satırı), `.meta-uyari` (telemetri gecikmesi), `.not-listesi.uyari`, `.tg-bayat`. Grafik amberiyle (`--amber`, `--chart-actual`) AYRI; birbirinin yerine kullanılmaz. |
| **Kritik / tehlike** | `--kritik`, `--kritik-metin`; `--uyari`, `--uyari-metin`, `--uyari-zemin` | #B3452B / #FFFFFF; #B3452B | #E9846A / #090D16; #E9846A | `.rozet-kritik` (dolu), `.dugme-tehlike`, `.giris-hata`, zil `.nokta-badge`. Sayfada kırmızı yalnız bu rol. |

Mürekkep ve yüzey (metin B · zemin C · kart C · kenar C · yan C): `--metin` #111827 / #F2F4F8 · `--ikincil` #3B4458 / #B7BFCF · `--soluk` #5F6982 / #8C95A8 · `--yan-metin` = ikincil ·
`--zemin` #EAEEF5 / #090D16 · `--kart` #FFFFFF / #1A1F2E · `--kenar` #D2D9E6 / #2F3749 · `--yan` #F3F5FA / #0F1420 (yan menü + üst çubuk + telemetri tek yüzey) ·
`--yuzey` rgba(17,24,39,.05) / rgba(255,255,255,.07) (nötr tint tabanı = metin mürekkebi; çip, nötr rozet, kbd, avatar aynı taban). Ölçümler: `07_GORSEL_KANITLAR/tasarim/*_2-*.md`.
Nötr/eksik/doğrulanmamış veri renk taşımaz (`--yuzey` + `--ikincil` + `--kenar`). Platform yüzü mürekkep/zemin jetonları ve açık «Ara yol» teması değişmedi.

## Tipografi rolleri

> **Faz 2 (25.12.2026):** müşteri panelinde aile IBM Plex Sans, köşe 3 px (hap yok). Aşağıdaki «Panel» sütunu platform ve giriş yüzü
> ile henüz taşınmamış kuralların ölçülerini belgeler; yeni ekranlar «Rapor dili» ölçeğini kullanır.

| Rol | Panel | Vitrin |
|---|---|---|
| Display/başlık | `--display` = **Inter Variable** (16.11.2026 TEK AİLE — sayısal tipografi raporu; Inter Tight panelden çıktı, optik boyut ekseni ≥28 px'te sıkı çizimi verir): h1 28/600 −.02em · h2 20/600 · kart h3 15/600 −.01em (`.kart-bas h3`, cümle düzeni, büyük harf YOK) · giriş hero 64/500 −.03em | Inter Tight **300** (−0,035em, satır 0,96; h2 −0,028em/1,02) |
| Gövde | Inter (`--font`) 14/1,55 · ikincil 13 · tablo 13,5 (optik boyut ekseni küçük puntoda kalır) | Inter Tight 400 (16/24 taban; giriş 19/1,5; hero 22/1,45) |
| Etiket/düğme | Inter Tight 500: eyebrow `.etiket-ust` 12px +.10em büyük harf · nav 14,5 · düğme 13,5 · çip/rozet 12 · sekme 13; düğme/çip/sekme/segment **hap 999** (`--r-hap`) | Inter Tight 500 (eyebrow 12px +0,14em büyük harf; hap düğme 999px) |
| VERİ/eksen/künye | **16.11 TEK AİLE:** tablo gövdesi, eksen, zaman damgası, künye sayısı, KPI (`.kpi-dg` / `.ozet .dg` / `.sayi-buyuk` 500 32/28 px −.02em) hepsi Inter Variable + `tabular-nums` (`body` düzeyinde). `.mono` sınıfı VERİ rolüdür (gövde ailesi, tabular; ad tarihsel). IBM Plex Mono yalnız kod/anahtar/kimlik: `.kimlik` (hash, sürüm anahtarı, SHA özeti — künyede `.kunye-sayi` DEĞİL), `.kod`, `.cip-kod`, `.kod-duz`, `.plat-anahtar`, `.girdi.mono`, `kbd`, `.plat-ayrinti__cip`. ECharts canvas'ta tabular yok; eksen orantılı Inter (referans normu). Gerekçe: 61 referansın hiçbiri veri için ayrı aile kullanmıyor; Plex rakamı aynı puntoda Inter'den %3,7 kısa, üç kesim üç rakam çizimi veriyordu | **Vitrin istisnası (13.10, kullanıcı kararı):** Inter Tight + `tabular-nums` (300 büyük sayı, 400/500 künye); Plex Mono vitrinde kullanılmaz |

- Etikette `text-transform: uppercase` birimleri bozar (kWp→KWP) — birim taşıyan metne asla.
- Türkçe büyük harf: `lang="tr"` şart; JS `/i` bayrağı İ'yi KATLAMAZ (regex'te sınıf kullan).

## Yüzey kuralları

- Panel çift yüz (22.10.2026 tek tasarım sistemi, `docs/PANEL-TASARIM-2026-10-22.md`): koyu yüz vitrinin
  gecesi — zemin **#0B0E15** (= `--vt-gece`), kart **#14161D** OPAK (zemin + %3,5 beyaz; cam/doku KALKTI, geri
  gelmez), kenar beyaz .12, metin #FFFFFF / ikincil #D2D5DC / soluk #A3A9B4. Açık yüz nötr gri — zemin **#E8EAEE**
  (kart/zemin 1,20 ≥ 1,15 hedefi), kart beyaz, kenar #D9DBE1, mürekkep vitrinin merdiveni #0B0E15 / #404551 / #5B6270
  (vitrinin #6B7280'i 13 px'te zeminde 4,3 kalıyordu). D1 laciverti (#0B1424) ve E2 mavi-gri kâğıdı (#E3E9F2) TARİHSEL.
  Dördüncü tur (23.10, `docs/PANEL-TUR4-2026-10-23.md`): üst çubuk `.ust` ve `.telemetri` zemini `--yan` (yan menüyle
  tek çerçeve); künye `dl.kunye` kolonları minmax(170px, 34%) / 1fr, `.kunye-sayi` mono 14.
  Üçüncü tur (22.10 gece, `docs/PANEL-TUR3-2026-10-22.md`): tip ölçeği gövde 15 · ikincil 13,5 · etiket 12,5 · kart 16 ·
  bölüm 21 · sayfa 28 · KPI 32 · nav 15,5 · tablo 14 · düğme 14/34 px · girdi 14/36 px; grafik eksen/lejant 12–13,5 px;
  `.icerik` 1840 px; yan menü 248; KOYU üç kademe zemin #0B0E15 / yan #10131B / kart #181B23, kenar .14, yüzey .07.
  İkinci denetim (22.10 akşam, `docs/PANEL-DENETIM-2026-10-22.md`): açık yan menü `--yan` #F2F3F5 (zeminden bir ton
  açık); ızgara koyu `--chart-grid` .14 / `--izgara` .11, açık .13 / .12; açık `--ch-dusuk` #7F8B9A (≥3:1 grafik nesnesi);
  kontroller: `.dugme` ≥32 px, sekme/segment 30 px; açıklama paragrafı `p.soluk` 13,5 px.
  Tema üçlüsü oto|açık|koyu (`pvq_tema`).
- **Platform yüzü /yonetim açık teması «Ara yol» (27.10.2026 gece, `docs/tasarim/yonetim-acik-tema-2026-10-27/RAPOR.md`):** kullanıcı
  5 aday arasından önce Claude Ivory'yi seçti (v2.499), sonra claude.ai'nin güncel Chrome yüzünün saf beyaz olduğunu ölçünce «beyaz his +
  nefes» ara yolunu istedi. `:root[data-yuz="platform"][data-tema="acik"]`: zemin **#F7F7F8** / yan #FBFBFC / kart #FFFFFF, kenar #D9D9DE,
  nötr mürekkep #0A0A0A / #3F3F42 / #66666B (Mac masaüstü uygulaması örneklemesi), vurgu laciverti #3D6BCB (mürekkep) / #2A52A8 (tint üstü
  metin 6,2:1). BİLİNÇLİ SAPMA: kart/zemin 1,07 (< 1,15) — ayrımı kenar (1,41) taşır. Platformda tema ikilisi açık|koyu (`pvq_platform_tema`,
  açık varsayılan; «Oto» yok). Koyu yüz jetonları değişmedi. Claude'un terakotası KULLANILMAZ (kart üstünde 3,7:1, uyarı ailesine yakın).
- Vitrin (13.10 jua katmanı): üç zemin — beyaz / krem #FEF0E6 / koyu #0B0E15; hero = zemin → video →
  dikey perde (`--vt-jua-perde`, mobil ayrı) → içerik. Koyu yüzeylerde pembe/camgöbeği radyal ışık
  (`--vt-jua-isik`, opaklık .35). Gren ve fotoğraf zeminleri KALKTI. Üst çubuk yüzen cam hap
  (`--vt-cam-*`; anti-slop istisnası, kullanıcı kararı). Marka ışıkları 13.10'da `--vt-jua-gok/lavanta/camgobegi` idi;
  **24.12.2026 (MKT01): yalnız gök mavisi kaldı**, düğme halesi ve gradyan metin kalktı (yukarıda «Vitrin üç renk»). **Şeftali #FABD8F alınmadı** —
  amber sözleşmesi. Gölge ölçeği `--vt-golge-*` yalnız yükselme anlamında (menü/pencere).
- Köşe ölçeği: vitrin `--vt-r-xs..l/tam` (jua katmanı: r-m 24, r-l 28; altbilgi üst köşe 50; düğme 999); panel (22.10)
  `--r` 8 kontrol/girdi · `--rk` 12 kart/KPI · `--r-hap` 999 düğme/çip/sekme/segment/arama · pencere (palet, zil) 16;
  yeni köşe değeri icat edilmez. **Faz 2 (25.12.2026): müşteri panelinde `--r` = `--rk` = `--r-hap` = 3 px, etiket 2 px, pencere `--rk`;
  8 / 12 / 999 platform ve giriş yüzünde sürer.**
- Panel yerleşimi (22.10): yan menü 236 px; `.icerik` max 1600 px, ana sütunda ORTALANIR (margin auto), dolgu 28/36,
  mobil 16; ızgara oluğu 16; kart dolgusu 20/22; satır içi `minmax(Npx, 1fr)` daima `minmax(min(Npx, 100%), 1fr)`.
- **Boşluk ritmi C (07.12.2026 Paket 4, referans d91301a):** `.icerik` 24/32/64 (≤900: 16/16/56) · sayfa başlığı altı 18 (alt metin üstü 4) · kart dolgusu 16/20 ·
  kart başlığı altı 12 / ayraç dolgusu 10 / alt metin 2 · künye satırı 7/0, sütun aralığı 16, etiket sütunu minmax(150px, min(30 %, 240px)) · not 1 ·
  açıklama 10 · dip ve tanım listesi 10/8 · risk listesi öğe arası 6. Yalnız Genel bakış: `.ızgara-genel` aralık 12 + `align-items: stretch` (satırdaki
  kartlar eşit boy), ızgara → KGÜP kartı 12. Dar pencere kuralları (≤1100 tek sütun, ≤560 künye tek sütun) değişmedi.
- Boşluk ritmi 4/8 px; süre `--vt-sure*` (120/200/320 ms), reduced-motion her animasyonu keser.

## Hizmet durumu rozetleri (12.11.2026, Faz 5 F5-B)

Durum kodu uçtan (`durum_sozlugu.py`), sözcük ve sınıf `web/src/lib/durum.ts` `HIZMET_DURUMU`: sağlıklı `.rozet-ok`, dikkat `.rozet-uyari`,
**kritik `.rozet-uyari.rozet-kritik`** (dolu: zemin `--kritik`, metin `--kritik-metin`; Paket 1 07.12 — önce `--uyari` + `--kart`),
veri bekleniyor / doğrulanamadı / uygulanmıyor `.rozet-notr`. Yanıp sönme yok. **07.12.2026 (Aşama 2.9 B):** dikkat `.rozet-uyari` = uyarı amberi (yukarıdaki ayrı jeton çifti; önce `--uyari` ailesinin tint'iydi), kritik = kırmızı dolu, sağlıklı = düşük doygunluk yeşil (#E8F3EC / #166534, koyu %12 / #7BD9A3 — marka yeşilinden ayrık), nötr = yüzey + kenar. Grafik amberi durum rengi DEĞİLDİR.

## Kontrol sınırı jetonu (15.11.2026, açık tema bağımsız denetimi)

**Faz 2 (25.12.2026): müşteri panelinde açık #777777 (kart 4,48 · zemin 4,11), koyu #7C8BA4 (kart 4,47); aşağıdaki değerler platform ve giriş yüzünde.**
`--kenar-kontrol` yalnız ETKİLEŞİMLİ kontrol sınırı içindir (girdi, seçici, metin alanı, dosya düğmesi): açık #7A808C (beyaz 3,97 · zemin 3,29 ·
yan 3,57), koyu rgba(255,255,255,.38) (kart 3,58), platform açık #7A7A80 (4,27) — WCAG 1.4.11 ≥3:1. Kart/tablo ayırıcıları `--kenar`'da
kalır (ince çizgi dili). Placeholder `--soluk` tam opak (6,1:1). Arayüzde 12 px altı METİN yok (`.rozet-kucuk` 12, `.kpi-delta` 12,
`.yan-ozet .et` 12; ikon glifi/avatar baş harfi istisna). Gösterge SVG metinleri viewBox birimiyle ölçeklenir: 160 birimlik viewBox 118 px
çizildiğinde 11 birim ≈ 8 px'tir — değer 24, birim 16 birim.

## Jeton-dışı değer yasağı

Bileşen kodunda ham hex/px (jeton karşılığı varken) inceleme kapısına takılır;
`betikler/tarama.mjs` computed-style taramasında set-dışı değerleri raporlar.
- **Üst çubuk «Buz cam» (15.10.2026, kullanıcı B seçti; C «derin gök» iki sekmede denendi, «daha az göz yoruyor» ile B):** `--vt-ust-buz: rgba(255,255,255,.80)` + blur(24px) saturate(160%), `--vt-ust-murekkep: #0B1B3C` (yazı/CTA/açılır panel/çekmece), hap 64 px, `--vt-ust-y` 96/88. Siyah hap (#0F131B) kalktı; amber/eylem rengine dokunmaz.

## Katlama (12.11.2026, Faz 5 F5-E)

`.katla` (parcalar.Katla): özet satırı `.aciklama` ile aynı ok dili (6 px çevrilen köşe, `--ikincil`, hover `--metin`, odak `--marka` çerçeve); `.katla-ad` bölünmez, not `.soluk` 12,5 px alt satıra iner;
gövde renk/boyut ALMAZ (içinde form ve tablo var). Kart düzeyi `.ayar-gelismis`: başlık ayar adı dizgisi (`--display` 14 px 600 `--metin`), üstten 12 px, içindeki ilk `.ayar` 10 px. Yeni renk yok.

## Tip ölçeği — rol jetonları (07.12.2026 Paket 2, referans tasarım d91301a; önceki birlik aşağıda)

Aile değişmedi: Inter Variable (`--font` = `--display`), mono yalnız kod/anahtar/kimlik/kbd (`--mono` IBM Plex Mono), PDF/JsonOnizleme Arial bilinçli. Yeni aile ya da alternatif yok.
| Rol | Jeton / seçici | Punto | Ağırlık | Satır / harf aralığı |
|---|---|---|---|---|
| Sayfa başlığı | `h1` (`--t-baslik`, `--w-baslik`) | 28 | 650 | 1,10 / −0,022em |
| Sayfa alt metni | `.sayfa-bas p` (`--t-sayfa-alt`) | 14,5 | 400 | satır içi 1,5 (K-6, P3'te CSS'e) |
| Kart başlığı | `.kart-bas h3` (`--t-kart-baslik`, `--w-baslik`) | 17 | 650 | 1,25 / −0,012em |
| Kart alt metni | `.kart-alt` (`--t-ikincil`) | 13,5 | 400 | 1,40 |
| Künye etiketi | `.kunye dt` (`--t-kunye-etiket`, `--w-etiket`) | 14 | 450 | 1,45 / +0,005em |
| Künye değeri | `.kunye dd` (`--t-govde`, `--w-govde`) | 15 | 500 | 1,45 |
| Künye sayısı | `.kunye-sayi` (`--t-kunye-sayi`, `--w-sayi`) | 16 | 550 | 1,35 / 0 (tabular) |
| Not · açıklama · dip | `.kunye-not`, `.aciklama`, `.kunye-dip` (`--t-not`) | 13 | 400 | 1,45 / 1,50 |
| Risk başlığı (bağlantı) | `.risk-baslik` | 14 | 500 | 1,40 |
| Rozet | `.rozet` | 12,5 (küçük 12) | 500 | 1,30 / +0,01em |
| Yan menü öğesi | `.nav-btn` (`--t-nav`) | 15 | 500 (etkin 600) | 1,30 |
| Yan özet değeri | `.yan-ozet .dg` | 16 | 500 | 1,20 |
| Telemetri | `.telemetri` (`--t-telemetri`, `--w-etiket`) | 12,5 | 450 | 1,40 / +0,005em |
| Üst çubuk santral adı · küçük düğme | `.ust b` · `.dugme.kucuk` | 13,5 · 13 | 600 · 500 | — |
Ağırlık merdiveni 400 / 450 / 500 / 550 / 600 / 650 (Inter Variable gerçek kesimleri); `b, strong` 600 korunur. `--t-kart` (16) diğer kart içi başlıklarda (zil, FEM ayrıntı, portföy bölüm) kalır — Paket 3 uyum konusu.

## Tip ölçeği (16.11.2026 tipografi birliği)

| Jeton | Değer | Rol |
|---|---|---|
| `--t-baslik` | 28 px | sayfa başlığı (Inter Variable 600) |
| `--t-bolum` | 21 px | bölüm başlığı |
| `--t-kart` | 16 px | kart başlığı |
| `--t-govde` | 15 px | gövde metni, künye satırı |
| `--t-tablo` | 14 px | `table.veri` tabanı |
| `--t-veri` | 14 px | (16.11: kullanımdan kalktı — `.kunye-sayi` gövde puntosu; jeton geriye dönük duruyor) |
| `--t-ikincil` | 13,5 px | **ikincil metnin tek boyu**: dipnot, not, açıklama, form notu, tanım listesi, lejant |
| `--t-kod` | 13 px | kod/anahtar/kimlik — PANELDEKİ TEK mono bağlam (`.kod`, `.cip-kod`, `.girdi.mono`), küçük düğme metni |
| `--t-tablo-dar` | 13 px | yoğun tablo (`table.veri.dar`) |
| `--t-etiket` | 12,5 px | eyebrow / büyük harfli etiket |
| `--t-kucuk` | 12 px | küçük rozet, meta |

Kural: bileşenlerde satır içi sayısal `fontSize` yazılmaz; jeton kullanılır (16.11'de 364 satır içi punto bu jetonlara çevrildi: 254 ikincil, 52 tablo, 18 düğme, kalanı etiket/küçük/kod). ECharts seçenek nesneleri (sayı ister) kural dışı. Ağırlık merdiveni 400 / 500 / 600; 700 kullanılmaz.

## K2 Teal grafik jetonları (01.12.2026, `web/src/grafik/k2/k2.css`, YALNIZ `.k2` kapsamı)
Direktif: `~/Desktop/PVQuant-Grafik-Arastirma-Opus/09_NIHAI_KARAR/FABLE_UYGULAMA_DIREKTIFI.md` §3 (ölçülmüş, değiştirilmez). Genel `--chart-*` jetonları
DEĞİŞMEDİ; K2 kendi `--c-*` rollerini `.k2` kökünde tanımlar: tahmin ailesi petrol teal (`--c-p50` #0B5260, `--c-bant` #2A8B96 @ .225/.225 OCF),
ölçülen koyu bakır (`--c-olculen` #9A3D12), nötr merdiven (#0E1A1D … #E7ECED). Koyu yüz: rol eşlemesi (`[data-tema="koyu"] .k2`: yüzey #181B23,
P50 #8FD3DE, bant #3FA3AF, ölçülen #F0905B) — ölçüm `web/test/grafik/k2/koyu-olcum.md` (27 GEÇ / 0 KAL). Punto: 16/20/13/12(11)/14, tek aile
`--font`. Yeni K2 jetonu `olc.mjs` ile ölçülmeden eklenmez. Mavi=tahmin/amber=gerçekleşen sözleşmesi K2'de teal=tahmin/bakır=ölçülen olarak sürer
(ölçülen hâlâ sıcak ton, tahmin hâlâ soğuk; eylem rengi grafikte yok).
- **F2/F3 Finansal Etki Merkezi (02.12.2026):** `--t-kpi-birincil` 40 px — sayfanın tek karar KPI'sı (`.kpi.birincil`, ızgarada iki sütun; ≤700 px tek sütun ve `--t-buyuk`). Risk çubukları ve şelale yalnız mürekkep jetonları (`--metin` alfa, bıyık `--uyari`); veri rengi değildir (mavi = tahmin, amber = gerçekleşen korunur).
- **Faz 2 UX Finansal Etki Merkezi (02.12.2026):** FEM jetonları `--fem-plan` #1E40AF/#60A5FA (program/tahmin), `--fem-plan-bant`, `--fem-olculen` #B45309/#F59E0B (YALNIZ ölçülen üretim), `--fem-resmi` #166534/#86EFAC + `--fem-resmi-zemin` (resmî/EPİAŞ kaynaklı), `--t-fem-baslik` 22 px (masaüstü sayfa başlığı). İSTİSNA: `.fem` kapsamında odak halkası ve aktif sekme çizgisi kobalt (`--fem-plan`), genel eylem rengi değil — gerekçe 02_NIHAI_TASARIM_KARARLARI §odak; kapsam dışına taşınmaz.
- **Faz 3 tur 2 P7 — Portföy sayfası (04.12.2026):** `pf-` sınıfları (`web/src/index.css`, «Faz 3 tur 2 P7 Portföy» bloğu) YALNIZ mevcut jetonlarla kuruldu — FEM/Nordic Grid jetonları aynen (`--fem-plan` program/tahmin, `--fem-plan-bant` aralık, `--fem-olculen` YALNIZ gerçekleşen, `--fem-resmi(-zemin)` doğrulandı/resmî), maliyet ve bugün çizgisi `--uyari-metin`, mürekkep merdiveni; yeni ham renk/px/jeton YOK (KPI 28 px = `--t-baslik`, kahraman 40 px = `--t-kpi-birincil`, başlık 22 px = `--t-fem-baslik`). İSTİSNA GENİŞLEDİ (03 §7 K-6 seçenek A): kobalt odak halkası ve aktif sekme çizgisi (`--fem-plan`) `.pf` kapsamında da geçerli; kapsam dışına taşınmaz. Grafikler saf SVG, renk yalnız `pf-svg-*`/`pf-plan-*`/`pf-olculen-*` jeton sınıflarından; bekçi `web/test/panel/portfoy-tasarim.test.ts` (hex/rgb literal 0).

## UI01 (24.12.2026) — Genel bakış yerleşim notu (yeni jeton YOK)

- Yeni renk, köşe, gölge ya da yazı boyutu eklenmedi; `.gb-` bloğu yalnız mevcut jetonları okur (test: `ui01-genel-bakis.test.ts` «jeton disiplini»).
- `--ic-kenar` bir renk/ölçü jetonu değil, hiza değişkenidir: ana sütunda (`.kabuk > main`) hesaplanır, `.ust` ve `.telemetri` yatay dolgusunu
  içeriğin kenarına eşitler. Varsayılan `max(32px, (ana sütun − 1840) / 2 + 32px)`; Genel bakışta `max(32px, (ana sütun − 1440) / 2)`.
- Genel bakış içerik genişliği 1440 px (`.icerik:has(.gb)` 1504 = 1440 + 2 × 32); öbür sayfaların 1840 sınırı ve ≤900 px 16/16/56 kuralı aynen.
- Yönetici şeridi değeri `--t-baslik` (28) / 500 / tabular; çapa ve alt satır `--t-not` (13) `--ikincil`; dipnot (`.gb-dip`) `--t-not` `--ikincil`
  (açık temada soluk değil). Satır içi durum noktası 7 px: `--basari` / `--uyari-amber` / `--kritik` / `--soluk`.
- Saat çubuğu: iz `--chart-p50-strong` %30 (tahmin), dolgu `--chart-actual` (ölçülen saat) — amber sözleşmesi (yalnız gerçekleşen) korunur.

### UI01 v2 (24.12.2026) — mikro tipografi ve yoğunluk (yeni jeton YOK)

- İki uçlu satır (`.gb .kunye`): etiket `--t-kunye-etiket` (14) / 500 / `--metin`; not `--t-not` (13) / 400 / `--ikincil`; değer `.kunye-sayi`
  (`--t-kunye-sayi` 16 / `--w-sayi`), sağa yaslı, tabular; değer altı (`.gb-deger-alt`) `--t-not`. Satır dolgusu 9 px, sütun aralığı 20 px.
- Adım şeridi (`.gb-adim`): düğüm 9 px — `--basari` / `--uyari-amber` / `--kritik`; nötr adım 1,5 px `--soluk` halka. Bağlantı ve ayraç 1 px `--izgara`.
  Adım adı ve durum sözcüğü `--t-kunye-etiket` / 500 (`--metin`; nötr durumda `--ikincil`).
- Üst yoğunluk (yalnız Genel bakış): başlık → şerit 12 px (`.sayfa-bas:has(+ .gb)`; ortak 18 px aynen), şerit hücresi 11/12 px dolgu; şerit → kart ve
  kart → kart 12 px. Sayfa başlığının üst konumu değişmez (sayfalar arası geçişte başlık yerinde kalır).
- Sol özet kutusu (`.yan-ozet`, ölçüm: yan menü iç genişliği 208 px, kaydırma çubuğuyla): oran `.88fr / 1.12fr`, değer 15 px, birim 12 px (taban),
  etiket 12 px / `.06em`, dolgu 8/7 px. Sağ pay: «PORTFÖY» 10,3 px · «KURULU GÜÇ» 9,5 px · «5 santral» 20,3 px · «328,7 MWp» = «1.250 MWp» 20,4 px;
  «128 santral» (70,8 px) 72 px'e sığar. `.78fr / 1.22fr` aynı ölçülerle hesaplandı: sol kutu içi 62 px'e iner, «PORTFÖY» (61,7 px) kenara dayanır, «128 santral» kesilir.
- Portföy KGÜP tablosu (`.gb-kgup`): `table-layout: fixed`, sütunlar %24 / %38 / %20 / %18, son sütun sağa yaslı; satır üstü `--yuzey`.
- İskelet gerçek yapıyla aynı bileşen ve sınıflardan kurulur (satır boyu elle ayarlanmaz). Ölçüm (1600 px, veriye bağlı ekler çıkarılmış yanıt):
  iskelet ↔ gerçek kart farkı ≤ 0,6 px, yerleşim kayması kaydı yok. Uyarı şeridi ve portföy cümlesi veriye bağlıdır; iskelet onları bilemez.

## Vitrin — Solargis katmanı (29.12.2026, dal `f2-vitrin-solargis`)

Vitrinin (`.vt`, ana sayfa + `/yontem`) tek görsel kaynağı `~/Desktop/pazarlama solargis` kareleridir; bu bölüm yukarıdaki eski vitrin
jetonlarının (Ufuk, jua, MKT01) yerini alır. Değerler `web/src/features/vitrin/vitrin.css` başındadır; bekçi `web/test/vitrin/tasarim.test.ts`.

- Zemin `--vt-beyaz #FFFFFF` / bant, kart, üst çubuk ve altbilgi `--vt-bej #F5F3ED`; mürekkep `--vt-murekkep #16243B` (beyazda 15,6:1, bejde 14,0:1);
  ikincil metin `--vt-ikincil #3D4A60`; çizgi `--vt-cizgi #E0DDD1`, altbilgi çizgisi `--vt-cizgi-koyu #CCCED0`. Koyu yüzey, cam ve bulanıklık yok.
- Aile tek: IBM Plex Sans 400 / 500 / 600 / 700 (yerel: `font/plex-sans.css`, latin + Türkçe alt küme). Ölçek 56 / 48 / 32 / 28 / 20 / 18 px başlık,
  20 / 18 / 16 / 15 px gövde; 12 px altı metin yok.
- Ölçü: kap 1168 px, üst çubuk 66 px, alt gezinme 52 px, bölüm dolgusu 104 px, kart 32 px dolgu / 6 px köşe, ızgara aralığı 30 px,
  görsel 568 + 96 + metin 440 (+ 64 iç pay). Kırılımlar 1215 / 1023 / 767 / 479 px.
- **Bilerek istisna (ürün sahibi kararı):** vitrinde vurgu rengi güneş turuncusu `--vt-turuncu #B8420B` (başlık vurgusu, rakam, ikon, onay imi,
  metin bağı) — «eylem rengi yalnız düğme/bağlantı/odak» kuralı vitrinde bu katman için gevşetildi. Birincil düğme mürekkeptir (referansın mercanı
  `#E44847` panelde hata okunur; kullanılmaz). Grafik sözleşmesi DEĞİŞMEZ: mavi `--vt-tahmin #1F5FAE` = tahmin, amber `--vt-gercek #C27803` = YALNIZ
  gerçekleşen üretim; turuncu grafikte veri rengi olarak kullanılmaz (testle zorlanır).
