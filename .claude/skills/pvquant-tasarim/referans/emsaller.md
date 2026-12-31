# Emsaller dizini — «yeni kalıp icat etmeden önce buraya bak»

Her satır: kalıp → dosya → kritik kural. Yeni mühürde yeni kalıp çıkarsa buraya satır eklenir.

## Vitrin

| Kalıp | Dosya | Kritik kural |
|---|---|---|
| Panel kesiti (kart yerine tek-yüzey hücreler) | `vitrin/TurkiyePiyasasi.tsx` + `.vt-kesit` | 1 px gap=çizgi; hücreler eylemsiz (R21); etiket durum noktası; künye tabana yaslı |
| Kart veri diyagramları (anlam taşıyan mini-SVG) | `vitrin/KartCizimleri.tsx` | amber YALNIZ sapma+alarm (test pini); kılavuz+eksen tiki dili; sembol ikon yasak |
| Hero eylem sütunu + TL bağı | `vitrin/Hero.tsx` | dar ekranda çift-DOM tek görünür; mikro metin düğme altında |
| Canlı gök + crosshair'li referans eğrisi | `vitrin/ReferansEgri.tsx`, `gunesSaati.ts` | NOAA hesabı TRT gün sırası düzeltmeli; crosshair getComputedTextLength kıstırma; touch kalıcı |
| Disiplin bandı + dürüst dipnot | `vitrin/DisiplinBandi.tsx` | «iki test takımının toplamı, aşağı yuvarlanmış» — otomasyon İDDİA EDİLMEZ; sup aria-hidden + .vt-srgizli. **31.12.2026:** sayım kaydı (tarih, kaynak, sayım kuralı) ana sayfadaki rakam bandından `/yontem#yt-sayim`'e taşındı (`Yontem.tsx`, «Aralık ve kayıt disiplini»); bant ve kayıt `rakamlar.ts`'in aynı sabitlerini okur |
| Bölüm çubuğu (şerit-içi scroll) | `vitrin/BolumCubugu.tsx` + `bolumler.ts` | sayfa zıplatmaz (yalnız şerit scrollLeft, scroll-margin:0); IO küme + belge sırası sonuncu. **31.12.2026 akıllı bölüm şeridi:** tepede GİZLİ; ilk bölüm geçilince üst çubuk `inert` ile yukarı çekilir, şerit en tepede 54 px açılır (aşağıda «Akıllı bölüm şeridi») |
| PNG levha (12.10; MKT01 v2'de korundu) | `vitrin/Levha.tsx` + `vitrin/varlik/*.png` (14 dosya), `vitrin.css` `.vt-levha--resim`, `.vt-kesit__cizim--resim`, `.vt-sahne--resim`, `--lv-olcek` | dosyaya dokunulmaz (2000×2000, bayt bayt); görsel ağırlık yalnız CSS ölçeğiyle dengelenir; yükleme `Levha` üzerinden (hero posteri inene dek `src` yok; `/yontem#para`'da sahne levhası hero rolünde, 5 sn zaman aşımı); iş kartı tepsisinde açık `calc(100% - 24px)` (WebKit); `aria-hidden` |
| Görselsiz rozetli kesit (MKT01 v2, 24.12.2026) | `vitrin/ToplayiciDsg.tsx` (`#portfoy`), `vitrin.css` `.vt-portfoy__*` | panel kesiti yüzeyi (tek yüzey, 1 px çizgi, üç hücre tek yeti); bölüm başı iki sütun (v3): solda başlık + giriş, sağda onay imli çıktı listesi (`.vt-portfoy-ust`, `.vt-portfoy-cikti__*`; liste yalnız sayfada zaten yazılı kalemleri sayar, ≤ 1080 px tek sütun); hücre sırası: rozet + üst etiket → h3 → gövde → tabanda çipler; çizim yuvası YOK; hücrede bağlantı YOK (R21); rozet ikonu mevcut kümeden (`baglanti`, `portfoy`, `rapor`); dikey ritim hücre dolgusu + üç sabit aralık, ≤ 720 px'te sıkışır; otomatik gönderim / resmî fatura / portföy bildirimi sınırları metinde ve testte; bölümde dolu düğme yok (çizgi düğme) |
| Sakin ölçek (MKT01 v3, 24.12.2026) | `vitrin.css` sonu «MKT01 v3» alt bloğu | bölüm başlığı tavanı 54 px (`clamp(34px, 3.4vw, 54px)`; Jua'nın 80–88 px afiş ölçeği vitrin için KALKTI), hero başlığı ≥ 768 px'te `clamp(40px, 3.75vw, 62px)` (1600 px'te dört satır), bölüm dolgusu 108 px (≥ 768 px; mobil 80 px aynı); içerik kartı yarıçapı 14 px (iç tepsi 8 px); «Dört adım» kartında gölge yerine 1 px kenar; levha tepsisi 16/9, `/yontem#para` çizimi 220 px (geniş hücre sütun yüksekliğini korur). Ezmeler bölüme özgüdür: tabandaki levha kurallarına (10/8, `--lv-olcek`, `calc(100% - 24px)`) dokunulmaz |
| Başvuru formu 2×2 (MKT01) | `vitrin/Basvuru.tsx`, `basvuruAlan.ts` | dört alan, masaüstü 2×2, ≤ 767 px tek sütun; düğme ilk sütunla hizalı; rol sözlüğü sunucuyla aynı (python test pini); ölçek alanı `olcekCoz` ile uydurmadan çözülür; uç geriye uyumlu |
| Dar açılır menü (MKT01) | `vitrin/UstCubuk.tsx` `.vt-mega--dar` | iki sütunlu panel 800 px, hapın ortasında, tam CSS pikselinde (`round()`); «Ürün» tam genişlik kalır |
| Eylem sözlüğü ve tarihli rakamlar (MKT01) | `vitrin/eylem.ts`, `vitrin/rakamlar.ts` | çağrı adı tek kaynaktan (uzun/kısa); band sayıları tek kaynaktan, tarihli; alarm ve sicil adetleri `tests/test_mkt01_vitrin_rakamlari.py` ile koda bağlı |
| Dört adım zinciri + ayna tablosu | `vitrin/DortAdim.tsx` | ok'lar GRID HÜCRESİ (::after kart overflow'una kırpılır!); ayna role=table, ✓ alt-metinsiz |
| İş ızgarası (4 masa, fayda kalıbı) | `vitrin/IsIzgarasi.tsx` | rakamlı vaat/müşteri iması yasak (test); künye dl/dt/dd |
| Scroll-reveal (R25) | `.vt [data-canlan]` + Ö10 dersi | gizleme YALNIZ keyframe `from` + fill:backwards; sınıf ilk render'da; print animation:none |
| Benekli/grenli SVG dili | `vitrin/varlik/`, feTurbulence tarifi | rasterşiz; bellek: svg-benek-dither-tekniği (13.10'dan beri vitrin zemininde KULLANILMIYOR; rozet/çizimde sürer) |
| Rozet ikon ailesi + menü kutusu | `vitrin/Rozet.tsx`, `vitrin.css` `.vt .vt-mega .vt-rz` | 24 birim, 2 birim çizgi; yatay çizgi ve tepeler tam birimde (24 px'te keskin); genişlik ≤ 20 birim; ortak uçtan çıkan iki eğri kısa/uzun kolla ayrılır (eğrilik farkı) — teğet ayrılış kılcal yarık + «çizme» bırakır (v2.455); merkez çizginin eğrilik yarıçapı her yerde ≥ yarı çizgi kalınlığı (1 birim), yoksa çizginin iç kenarı kırılır (v2.456); kutu 44/r10/zemin .08, kenar her DPR'de 1 CSS px — .5 px kıl çizgi motorlar arası tutarsız (Firefox'ta görünmez, Chrome 3×'te bulanık); en keskin = dik/yatay tam birim çizgi — eğik eğri/büyük yay 2×'te gri ara piksel/beyaz %20+ (Portföy %5): «net değil» şikâyetinde önce bu oranı ölç; veri ikonu Lucide grafik dili (r2 L eksen + çubuk; v2.457 aralık çubukları) |
| Jua katmanı: hero üç katman + cam hap + 300'lük başlık | `vitrin.css` sonu «JUA KATMANI», `Hero.tsx`, envanter `Desktop/jua/jua-tasarim-envanteri.md` | katman dosyanın SONUNDA kalır (sonraki cila ondan önce yazılmaz); perde dizeleri masaüstü/mobil ayrı; h1 vurgusu italik gradyan = R24'ün yeni biçimi; bölüm çubuğu top:0 + padding-top:--vt-ust-y |

## Panel

| Kalıp | Dosya | Kritik kural |
|---|---|---|
| Hero tahmin grafiği (utility-grade) | `sayfalar/ProductionForecastChart.tsx` (ESKİ, A/B) → **`grafik/bilesen/TahminGrafigi.tsx` + `grafik/kurucu/tahminOption.ts`** (29–30.11.2026 pilot) | D2 tek-kaynak pencere; D3 now-noktası; V1 dar bant (sıfıra demirli dağ YASAK); V2 AC limiti düz kesik; YENİ: renk yalnız jeton (bekçi testi), tek tooltip şablonu (aralık başlığı, Δ/%), gece + ölçüm-boşluğu şeritleri, saat bazında bant maskesi + sıra doğrulama, yayın künyesi, aria cümlesi + decal + Tablo görünümü, MW/kW sabit birim, ince eksen merdiveni; geri dönüş `grafik/bilesen/secici.tsx` GRAFIK_V2 |
| İmza bant motifi | `lib/BandImza.tsx` + `pdf.py _imza_bandi` | AYNI kontrol noktaları iki ortamda; renkler var(--chart-*) |
| İnce EChart sarmalayıcı | `lib/EChart.tsx` | sözleşme grafik-tema.md'de; tema fabrikaları `grafik/tema.ts`'te (30.11.2026: `temaKur`, `eksenYazisi`, `eksenAdi`, `izgaraCizgisi`, `tabanCizgisi`, `tooltipKutusu`) |
| KPI/çip dili | `santralim/*`, Kpi bileşeni | uyari tonu amber DEĞİL; değer nowrap; tire disiplini (`?? 0` yasak) |
| Ayar/form dili | `index.css .ayar/.girdi` | etikette uppercase yok (birim bozulur) |
| Tablo oluğu | `table.veri` | `th+th/td+td{padding-left}` — oluk ilk sütun dolgusuyla OLMAZ (v2.309) |
| Üç kipli tema | `Kabuk` temaKipi oto\|acik\|koyu | pvq_tema localStorage; oto varsayılan |
| Renk rolleri ayrımı (07.12.2026, Paket 1, referans d91301a) | `index.css :root` `--vurgu*`, `--basari-*`, `--kritik*`, `--uyari-amber-*`; jetonlar.md «Renk rolleri» | Marka yeşili yalnız logo; seçim/odak/bağlantı kobalt `--vurgu`; başarı/uyarı/kritik ayrı aileler; `.telemetri { --uyari: var(--uyari-amber) }` kapsamlı değişken; platform yüzü `--vurgu*` := `--plat-vurgu*` |
| Palet/modal kalıbı | Kabuk ⌘K + YeniSantral | kart örtünün ÇOCUĞU + stopPropagation (v2.308 dersi: kardeş çizim örtü altında kalır) |
| Portföy yönetimi sayfası (v2.595, Faz 3 F3-H) | `sayfalar/Portfoyler.tsx` | santral seçimsiz sayfa (App'te `SantralYok` kapısı dışında); üst künye satırı + 4 KPI (değer + çapa + rozet); üç perspektif `dl.kunye` (kart içinde Kpi kutusu YOK); dar karttaki tablo ≤4 sütun, birim dipnotta; etiketler yalnız arka uç sözlüğünden (doğrulandı/doğrulanmadı, sözleşmeye dayalı/varsayımsal); düzenleme formları `details` içinde, sözleşme yalnız admin; sahte API `portfoyRotasi` |
| Aşamalı açılım (v2.608, Faz 5 F5-E) | `sayfalar/parcalar.tsx Katla` | yerleşik details; kart başlığı + çip HER ZAMAN görünür, yalnız gövde/gelişmiş alanlar katlanır; `acik` yalnız dış sinyalle (vadesi geçen sensör, hava verisinde KAYMA) AÇAR, kullanıcının kapattığını geri açmaz, sinyal sönünce kapatmaz; boş/yükleniyor durumu KATLANMAZ (çağıran yalnız içerik varken sarar); alanlar DOM'da, aynı Kaydet; iş kritik/sık değişen alan katlanmaz (segment, UEVÇB, DSG, tarife, EAK, bütçe, temizlik); bekçi `test/panel/acilim.test.ts` |
| Kota rozeti (v2.609, Faz 6 F6-B/D) | `sayfalar/parcalar.tsx KotaRozet` (platform `ortak.tsx` yeniden dışa aktarır) | hüküm ve sözcük UÇTAN (`yetki_service.kota_durumu`: sınırsız / ölçülmüyor / sağlıklı / dikkat ≥%80 / dolu =%100 «sınıra ulaşıldı» / aşıldı >%100), arayüz oran HESAPLAMAZ; sınırsız «n / ∞» soluk, ölçülmüyor «—», dikkat ve dolu amber, aşıldı uyarı; sözleşme ezmesi «*» (başlıkta açıklama); uyarı kipinde kısıt yok. Eski `LimitRozet` yalnız kota hükmü taşımayan satırlarda (toplam, günlük kırılım) |
| Aboneliğiniz kartı + kapalı özellik notu (v2.609, Faz 6 F6-D) | `sayfalar/Abonelik.tsx AboneliginizKarti / ModulNotu`, `lib/abonelik.ts` | plan/durum/tarih/kota/özellik tek uçtan (`/v1/abonelik`), arayüz hesap yapmaz; durum rozeti `HizmetDurumu` eşlemesiyle; fiyat/ödeme/satın alma düğmesi YOK (talep → platform Başvurular, posta yok); talep formu `Katla` içinde, yalnız yazma yetkisi; kapalı özellik notu `form-not` tek satır, dâhilse çizilmez, uyarı kipinde sayfa çalışır («bilgi amaçlı»), zorla kipinde «kısıtlı» (kapı F6-E); hook bileşen dosyasının dışında (`lib/`) — oxlint fast-refresh tabanı; dil: «koşul» yasak (dil bekçisi), «şart» |
| Kart içinde KPI (15.11.2026, açık tema denetimi) | `index.css .kart .kpi` | kartın İÇİNDEKİ KPI ikinci çerçeve çizmez: yüzey dolgusu, kenarsız, değer 28 px (rubrik 5); sınıfsız `<a>` `.icerik a:not([class])` mürekkep + alt çizgi — bağlantı rengi icat edilmez; özet şeridi `.ozet` ≤1100 px'te gösterge hücresi tam satır |
| Dönem kodu etiketi (15.11.2026, Genel bakış turu) | `lib/donem.ts donemEtiket` | `2026-09 / 2026-Q3 / 2026 / 2026-W37 / 2026-09-14` müşteri yüzeyinde ham görünmez → «Eylül 2026», «2026 3. çeyrek», «2026 yılı», «2026, 37. hafta», «14 Eylül 2026»; tanınmayan biçim olduğu gibi döner. Sayfa içinde yerel kopya yazılmaz (Digerleri'ninki buraya taşındı). |
| Kart başlığı altındaki liste (15.11.2026, Genel bakış turu) | `index.css .tanim-listesi.risk-listesi` | `.kart-bas` zaten ayraç çizer; başlığın hemen altına gelen `.tanim-listesi` kendi üst çizgisini ve 90ch sınırını bırakır (emsal `.uc-listesi .tanim-listesi`). Kart dipnotu satır içi stil değil `.aciklama`; kart içi kuruluş özeti `.kunye-dip`. Künye satır rengi için `.kunye dd.kunye-uyari` (tek sınıf `.kunye dd`'ye yenilir). Zaman damgası `zamanTr` iki haneli gün/ay. 2×2 kart ızgarası `align-items: stretch` (satırdaki kartların alt kenarı hizalı). |
| Kart rozeti sözcüğü (15.11.2026, Genel bakış turu) | `genel_bakis_service._kart(etiket=…)` | Durum kodu ve renk `durum_sozlugu`'ndan; kart düzeyindeki SÖZCÜK kartın gerçekten doğruladığı şeyi söyler: «Program hazır» (+ nötr küçük rozet «TPYS kabulü doğrulanamadı»), «Tahmini hesap tam/kısmi», «Senaryo hesabı». Sorun varken sözlük sözcüğü («Dikkat gerekiyor») kalır. Sözcük arayüzde uydurulmaz, uçtan gelir; arayüz yalnız uçtaki adım kayıtlarını birleştirir. Resmî belge satırında doğrulanmayan durum nötr küçük rozetle tutarın yanında («uzlaştırma doğrulanmadı»). |
| Yönetici şeridi (24.12.2026, UI01 Genel bakış) | `features/genel/GenelBakis.tsx` `Olcut` + `index.css .gb-ozet / .gb-olcut` | Sayfa başı dört ölçüt TEK yüzeyde, 1 px `--izgara` ayraçla (eş boyutlu dört kart DEĞİL). Hücre: etiket · değer (`--t-baslik` 28, tabular, birim ayrı kesim) · çapa/dönem · alt satır; satırlar alt ızgarayla hizalı. Değerler /genel-bakis uç alanlarıdır, arayüz hesap yapmaz. **v2:** şeritte yazılan değer kartta YİNELENMEZ (beklenen üretim, yarın beklenen, aylık net tutar yalnız şeritte); kalkan satırın notu kartın alt başlığına taşınır (`kalemler(dönem, nitelik)`) — değer bir kez, niteliği kayıpsız. ≤1100 px 2×2, ≤560 px tek sütun. Uçta saatlik seri yoksa eğri ÇİZİLMEZ — saat sayılarının çubuğu (`.gb-saat`, mavi tahmin / amber ölçülen) yeter. |
| Kart ayağı oklu bağlantı (24.12.2026, UI01) | `GenelBakis.tsx` `OkBag` + `.gb-ayak / .gb-ok` | «Ayrıntı» künye satırı + küçük düğme yerine kartın dibinde ince ayraç altında metin bağlantısı («Saatlik grafiği aç →»); ok içerik değil süs, CSS ile (`.gb-ok::after`). Kart sütun akışı (`.gb-kart`), ayak `margin-top: auto` → yan yana kartlarda aynı hizada. **v2:** dipnot (`.gb-dip`) da dibe iner; dipnot + katlanan açıklama + ayak bir aradadır. Eylem rengi yalnız burada (`--vurgu-metin`). |
| Satır içi durum: nokta + sözcük (24.12.2026, UI01) | `GenelBakis.tsx` `Durum` + `.gb-durum` | Kartta TEK hap başlıktaki rozettir; künye/liste satırlarındaki durum hap değil nokta + sözcüktür (sözcük ve ton `lib/durum hizmetDurumu`). Eksik + eylem iki satır yerine tek `.gb-uyari` şeridi (uyarı amberi ailesi, sol şerit/kenarlık yok). **v2:** şeritte metnin esas boyu kendi tek satırıdır — düğmelerle sığarsa aynı satır, sığmazsa düğmeler metnin ALTINA iner (metin daralıp son sözcüğü yetim bırakmaz); saran metin `text-wrap: balance`. |
| İki uçlu satır — defter düzeni (24.12.2026, UI01 v2) | `GenelBakis.tsx` `Satir` + `index.css .gb .kunye / .gb-deger / .gb-not` | Yalnız `.gb` kapsamı (ortak `.kunye` aynen). Solda etiket (`--metin` 500) ve hemen altında TEK yardımcı not (`--t-not` `--ikincil`); sağda sağa yaslı değer (`.kunye-sayi`, tabular) ve altında durum ya da kırılım (`.gb-deger-alt`, alt alta). Etiket sütunu esner, değer sütunu içeriği kadardır (`minmax(0,1fr) fit-content(62%)`): etiket ile değer arasında boş koridor kalmaz, rakamlar sağ kenarda tek dikey sütunda okunur. Not ikinci `<dd>`'dir (okuma sırası etiket → değer → not). ≤560 px alt alta. Değer altını tek satıra dizme: sağ sütun genişleyip soldaki notu ortasından böldürür (ölçüldü). |
| Süreç şeridi — adım listesi (24.12.2026, UI01 v2) | `GenelBakis.tsx` `ol.gb-adimlar` + `index.css .gb-adim*` | Sıralı iş akışı (KGÜP: tahmin → program dosyası → bildirim beyanı → TPYS kabulü) düz etiket/değer satırı değil `<ol>`: solda 9 px düğüm (durum tonu jetondan; bekleyen/nötr adım içi boş halka — renk tek sinyal değil), düğümler 1 px `--izgara` çizgisiyle bağlı; ortada adım adı + tek teknik not; sağda sağa yaslı kısa durum sözcüğü (her zaman yazılır). Adım, durum ve not uçtan; arayüz sıra ya da eşik üretmez. Şerit kartın boş yüksekliğini adımlara paylaştırır (`flex: 1`): yan yana kartta dipnotun üstünde boş bant kalmaz; adım boyuna üst sınır KONMAZ (uzun not taşar). Yatay ayraç metin sütunundan başlar, dikey hattı kesmez. |
| Kalem dizisi ve yetim sözcük (24.12.2026, UI01 v2) | `GenelBakis.tsx` `kalemler / bolunmez` + `text-wrap: balance` | «A · B · C» biçimindeki kısa kalemlerde kalem içi boşluklar ve ayracın önündeki boşluk bölünmez boşluktur: satır yalnız ayraçtan SONRA kırılır («… 24» / «saat», «borç» / «231.700 TL» ya da satır başında «·» olmaz). Tutar ile «TL» arası da bölünmez. Saran kısa metinlerde (not, alt başlık, uyarı) `text-wrap: balance` — tek sözcüklük son satır kalmaz. Uçtan gelen serbest cümleye bölünmez boşluk UYGULANMAZ (dar sütunda taşar). |
| Kart başlığı ↔ liste sözlüğü (24.12.2026, UI01; 15.11 «Program hazır» satırını GÜNCELLER) | `GenelBakis.tsx programOzeti` ↔ `portfoy/KgupHazirlik.tsx` | Seçili santral kartının rozeti ile «Portföy KGÜP durumu» tablosu aynı sözcükle başlar: «Tahmin hazır · KGÜP eksik / dosya hazır / beyan yüklendi». Tabloda «tahmin hazır» sütun adıyla («Tahmin (15:30 öncesi)») ve dipnotla bağlanır; beyan ≠ TPYS kabulü görünür dipnotta. Renk uçtaki durum kodundan; sözcük adım durumlarından, eşik yok. |
| Durum şeridi tek satır + ortak kenar (24.12.2026, UI01) | `shell/Kabuk.tsx` telemetri + `index.css --ic-kenar` | Şerit: solda veri tazeliği, sağda «son kontrol»; kalibrasyon üçlüsü tek kalem (öbürleri ipucunda). «Son kontrol» görünür yüzeyde bir kez (sayfa çipinde yinelenmez). Üst çubuk, şerit ve içerik aynı sol-sağ kenarda: `--ic-kenar` ana sütunda hesaplanır. Sol özet kutusu portföy bağlamıdır (santral sayısı + listedeki güçlerin toplamı); seçili santral gücü sayfa çipinde. **v2:** kutu oranı ölçülen dengeye çekildi (.88 / 1.12, değer 15 px, etiket aralığı .06em): iki etiketin ve iki değerin sağ payı eşit; ayrıntı `jetonlar.md`. |
| Kurulu güç birimi (24.12.2026, UI01) | `lib/bicim.ts gucOlcekli` | ≥ 1.000 kWp → MWp (dört anlamlı basamak: <100 iki, <1.000 bir ondalık, üstü tam sayı; sondaki sıfır yok), altı kWp; değer ve birim ayrı kesim. Alan DC tepe gücü olduğundan «MW» yazılmaz (AC sınırı ayrı alan, kW). |
| Tanım listesi çizgisi (15.11.2026, Portföy turu) | `index.css .tanim-listesi` | Üst çizgi kart genişliğinde; 90ch okunurluk sınırı `li` üzerinde. Yöntem adı (bottom-up/MinT) müşteri yüzeyinde yazılmaz: cip «santral toplamı / birlikte düzeltilmiş toplam», not müşteri dilinde (sunucu `not`). Finans nitelik rozeti sözlüğü `lib/durum FINANS_NITELIK` (tek kaynak). Başlık sağında birden çok cip taşıyan kart: `dugme-sira kart-arac` sarmalayıcı, fragment değil. |
| Yan menü bölüm başlığı (16.11.2026) | `index.css .yan-etiket` | Eyebrow: Inter Tight 12 px / 600 / .09em / büyük harf / `--ikincil` (yan zeminde açık 8,6:1, koyu 12,6:1); etkin grup `--metin`. Öge 15,5 / 500 / ikincil — hiyerarşi boyutla kurulur, başlık ögeyi ezmez. Gruplar arası 14 px. KPI kutusu etiketleri (`.yan-ozet .et`) aynı mürekkep (`--ikincil`) ama 500 ağırlık: aynı sözcük iki tonda durmasın, değer etiketi rolü ağırlıkla ayrılsın. |
| Denetim izi eylemi (16.11.2026) | `lib/sozluk eylemAdi` + `Kurulus.tsx` | Müşteri ve platform denetim izi aynı sözlük: Türkçe eylem adı sans, kod yanında küçük mono (`.kod-duz`); sözlükte olmayan kod `.cip-kod` ile olduğu gibi. Zaman damgası mono (veri), kapsam/kim sans. |
| Uzun süren kart hesabı (16.11.2026) | `Portfoy.tsx` finans kartı | İskelet 12 sn'den uzun kalmaz; süre aşılınca «hesaplanıyor, santral sayısına göre bir dakikayı bulabilir» notu; yanıt gelince tablo. Boş kutu bırakılmaz. |
| **Rapor dili ekranı (Faz 1–2, 25.12.2026)** | `features/santralim/VeriSaha.tsx` + `veriSaha.css` + `web/src/ui/*` | kök `ui vs`; özet şeridi → numaralı kartlar → «Tablo N.M» etiketli tablolar; bileşenler `src/ui`'den, ekran CSS'i yalnız yerleşim; durum ve API çağrısı kapsayıcıda (`Santralim.tsx`), sunum dosyası stil içe aktarmaz |
| **Rapor yaprağı ekranı (Solargis PDF standardı, 26.12.2026)** | `features/genel/GenelBakis.tsx` + `genelBakis.css` + `web/src/ui/Rapor.tsx`, `Ozet.tsx`, `AdimHatti.tsx` | kök `ui gbr gb` (`gb` yalnız kabuk hizası için); özet bandı (28 px sayı, 3 px durum çizgisi) → tam genişlik bölümler (tipografik başlık + güçlü üst kural) → yatay kurallı tablo → kutusuz dipnot ve oklu bağlantı. 2 × 2 kart ızgarası YOK (iki kez reddedildi). Eski sayfalar `shell/rapor.css` katmanıyla aynı dile çevrilir |
| Açılır liste (yerel `<select>` yerine) | `ui/Acilir.tsx` + `ui/acilirHesap.ts` | yalnız-seçim birleşik kutusu; klavye ve yerleşim mantığı saf ve Node'da sınanır; menü sayfa gövdesinde, yer yoksa yukarı açılır; düğme görünür alandan çıkınca kapanır |
| Açıklama kutusu (ⓘ) | `ui/Bilgi.tsx` | uzun açıklama sayfayı doldurmaz; kutu gövdeye bağlı, koyu temada gölgesiz (dolgu + belirgin kenar) |
| Panel stil katmanı (tembel yazı tipi + ortak stil) | `shell/panelStil.ts` + `App.tsx panelYazilari` | `Kabuk.tsx` giriş demetinde: panelin yazı tipi ve `ui.css` ayrı tembel parçada, kabukla birlikte iner (1,2 sn tavan); vitrin ve giriş yüklemez; sıra: ortak stil önce, ekran stili sonra |
| Yüz sabitleme (bir yüzü yeniden boyarken ötekileri dondurma) | `index.css` `:root:where(:has(.giris), :has(.vt))` + koyu eşi | değeri değişen her jetonun eski değeri; `:where()` ile sıfır ek özgüllük (eski bloğun basamaktaki yeri korunur); bekçi testte dondurulmuş tablo. 26.12.2026: platform kabuğu bloktan çıkarıldı (seçiciden `[data-yuz="platform"]` silindi); giriş kapısı `.giris` olduğu için kendiliğinden sabit kaldı |
| Platform rapor dili (ikinci kabuğu aynı standarda alma, 26.12.2026) | `shell/rapor.css` kapsamı `:where(.kabuk)` + `features/yonetim/platform.css` + `platformStil.ts` + `bant.tsx` | ortak katman yinelenmez: kapsam iki kabuğu birden alır; ikinci kabuğa özgü kurallar gerçek özgüllüklü önekle (`:root[data-yuz="platform"] .kabuk`) ayrı dosyada ve yükleme sırasından bağımsız; stil parçası oturum açıldıktan sonra istenir (giriş kapısı indirmez); eski platform kuralları `index.css`'te yalnız giriş kapısına daraltılır (`:has(.giris)`); kimlik işareti kabukta (mercan kural + dolu bant); kanıt: derlenmiş çıktıda dış yüz kareleri önce / sonra piksel kıyası + ağ isteği taraması |
| Geçiş kanıtı (yeniden boyama / taşıma) | derlenmiş çıktıda önce / sonra taraması: 18 sayfa × 2 tema × 4 genişlik + panel dışı yüzler | önce/sonra: yatay taşma, konsol hatası, kontrast çiftleri, 12 px altı metin, hesaplanmış stil dökümü; sınıf taşımasında çizilen DOM ve statik çizim «yalnız sınıf adı» eşliği |

## Süreç emsalleri

- Metin seçimi: blok başına 5 kurumsal-anlaşılır seçenek sun, kullanıcı seçer (v2.392).
- Tasarım adımı: 3 aday + gerçek içerikli önizleme → kullanıcı seçer → uygula (v2.304-307).
- Bulut teslimi devralma: DEVIR.md + temiz patch kalıbı (v2.393).
- **Üst çubuk hapı rengi/yüksekliği (15.10.2026):** üç seçenek (lacivert cam / buz cam / derin gök) panoda sunuldu; kullanıcı önce C, sonra iki sekmede yan yana görüp B «buz cam»ı seçti. Yükseklik sayfa taramasıyla (hero düğmesi 56, başlık 92) 64 px. Açılır panel ve çekmece hapın CTA rengiyle aynı aile — hap açık, panel siyah bırakılmaz. Kararsızlıkta iki varyantı iki portta yan yana açmak işe yaradı.
- **İkon rötuşu «formu koru, kaliteyi yükselt» (17.10.2026, v2.455):** göz kararı değil ölçü — en kalın yer, kılcal yarık boyu, mürekkep ağırlık merkezi (aile ile kıyas); parametre taraması → «ayak temizliği ↔ özgün forma sapma» Pareto ön yüzü; 1×/2×/3× piksel büyüteci + canlı menü kırpması; sonda tek önce/sonra panosu. Çok motorlu sınama (v2.456): Chrome CDP, WebKit = Playwright önbelleği, Firefox = stok uygulama + puppeteer-core WebDriver BiDi (setViewport deviceScaleFactor); Firefox --screenshot devPixelsPerPx'i yok sayar. Kutu (çerçeve) aileye ortak: yalnız ölçüyle haklı değişiklik, o da tüm kutulara.
- **Bulut turu teslim kalıbı (20–21.10.2026, PR #7/#9/#10/#11):** bulutta ssh ve bellek yok → iş = dal + rapor
  (`perf/RAPOR-FABLE5.md`, `docs/ICERIK-TURKIYE-…`, `docs/SON-KONTROL-…`) + PR; dağıtım ve defter/bellek adımı yerel
  oturumdan. Bulut kredi düşümü ortamdan okunamaz — raporda «doğrulanamadı» yazılır, uydurulmaz. Replika (`perf/replika`,
  Caddy sabit sürüm) ile 4 motor × görünüm × hat matrisi; «sonra» ölçümü kod değişmese de ikinci bağımsız kontrol sayılır.
- **Metin denetimi dört ölçüt (21.10.2026):** (a) Türkiye piyasası uyumu, (b) santral sahibi ilk okuyuşta anlar mı,
  (c) kurumsal ton (edebî fiil, boş sıfat yok), (d) tutarlılık (bölüm adı değişince göndermeler de). Yalnız metin
  düğümü değişir; yapı/CSS/test pini korunur; yeni ifade var / eski ifade yok DOM yoklaması 3 motor × 3 görünüm.
- **Taban imaj sabitleme (20.10.2026, 158d3e1):** `caddy:2` yüzen etiketi 2.10.1–2.10.2'de precompressed → 206 veriyordu;
  `Dockerfile.web` 2.11.7'ye sabit. Güncelleme = changelog + replika sınaması, bilinçli tek satır.
- **Yavaş hat kararı günlük tazelenir (21.10.2026, #11):** `heroHazir.ts` kayıttaki 7 günlük «yavaş hat» kararı günde bir
  yeniden ölçülür — tek yanlış ölçüm videoyu 7 gün kapatmasın.
- **Performans turu — panel geçişleri (24.10.2026, yerelde):** `docs/PANEL-TUR7-2026-10-23.md` §10. Ölçüm:
  `betikler/gecis-olcum.mjs` (örnek kip üretim derlemesi, CDP; ilk/tekrar/akış/hızlı ardışık/heap/konsol) + `profil.mjs`
  (CDP Profiler). Dersler: döngü içinde `new Intl.DateTimeFormat/NumberFormat` kurma → `src/lib/bicim.ts` önbelleği
  (Santralim 4× CPU 179→40 ms); tembel parçaları panel açılınca boş zamanda ön-yükle (ilk ziyaret ~200→~40 ms);
  grafikleri görünür olunca başlat (`EChart` IO); boyutlu iskelet; tema `data-tema`'yı index.html'de ilk boyamadan
  önce (yalnız jetonlu). Ölçüm tuzakları: `.env.local` üretim derlemesine sızar (park et); python http.server'da
  örnek kip `undefined/v1/...` 404'leri; aynı sayfaya «geçiş» h1 değişmediğinden zaman aşımı sayar (betik atlar);
  4× CPU'da ±10 ms gürültü.
- **Yedinci tur — bilgi ayırıcı standardı (23.10.2026, toplu commit bekliyor):** `docs/PANEL-TUR7-2026-10-23.md`. Orta nokta
  «·» bilgi ayırıcısı olarak kalktı (panel 164 + vitrin 29 satır): metaveri dizileri `Meta` (`src/lib/Meta.tsx`, ince
  dikey ayraç — ayraç dilimin solunda mutlak, kap −19 px kenar + `clip-path: inset(0)` ile satır başındaki ayraç
  görünmez), iki sayı `Kpi.ikinci`, düzyazı virgül/noktalı virgül/parantez, uyarılar `ul.not-listesi`, künye notu blok
  satır, «son yükleme» → «son veri» (alan = son ölçüm damgası). Dersler: `.meta > span { nowrap }` dar ekranda uzun dilimi
  taşırır → ≤560 px ve künye satırlarında `white-space: normal`; `table.veri.sayisal` nowrap dar kartta kırpar → tablo
  `.grafik-kaydir` içinde; vitrin dizgilerinde no-break boşluk (U+00A0) düz metin eşleşmesini bozar, `repr()` ile bak;
  JSX dizi öğesi `Meta`'ya verilirken `key` ver (oxlint jsx-key). Cümle başı tire de yasak (bkz. bilesen-dili).
  Sekizinci tur ekleri (23.10, yerelde): uzun çizgi ad+işlem ayırıcısı yasak → `ul.islem-listesi` (santral arşivi),
  `Kart` «Başlık — açıklama» dizgisini `.kart-alt` ile tipografik böler; API uçları `.cip-kod` çipleri; `Meta` kırpma
  hatası `inset(0)` → `inset(0 0 0 19px)` (ölçüm: kap 755 / ilk dilim 774 / ayraç 764 px — ayraç kabın içindeydi).
- **Altıncı tur — santral bilgileri, Kalibrasyon, Tahminler (23.10.2026):** `docs/PANEL-TUR6-2026-10-23.md`. Eksik
  satır = durum sözcüğü + neden (`.kunye-durum` + `.kunye-not`); boş durum `.bos-durum` (kutu yok); uzun teknik not
  `<details class="aciklama">` (metin aynen); geçmiş P50 soluk mavi (`--chart-p50-past`), **lejant örneği çizimle aynı**
  (kesikli yalnız kesikli çizilen); grafik kromu tek şerit; KGÜP `.program-ozet` + `.dugme-grubu`; sentetik sonuç
  «model hesabı · ölçüm değil» rozeti. Ders: örnek verinin tarihi geçmişte → `SAHTE_ZAMAN` ile çek; aynı tablonun ayrık
  alt kümeleri (geçerli/şüpheli saat) etiketle ayrılır, toplam türetilmez.
- **Beşinci tur — Portföy yönetim formları (23.10.2026):** `docs/PANEL-TUR5-2026-10-23.md`. `.form-izgara` kalıbı
  (etiket üstte, 36 px kontrol, onay grubu/düğme hizalı), paylaşım formu yarım sütundan kartın altına tam satıra,
  Hesap/ekip `.alt-bolum` ayraçları, «Pasifleştir» `.dugme-tehlike`, santral tablosu sans tabular + «N gün eski»
  rozeti + klavye odağı. Ders: örnek kipte boş listeler (santral tablosu, ekip) yerelde görülemez — kaynak + canlı
  teyit; JSX yorumu `{cond && ( ... )}` parantezinin içine değil üstüne.
- **Dördüncü tur — künye kartı ve mono disiplini (23.10.2026):** `docs/PANEL-TUR4-2026-10-23.md`. Santral bilgileri
  tablosu → `dl.kunye` (etiket/değer kolonları, değer sola; mono yalnız sayı/tarih/kimlik; durum cümleleri gövde
  ailesi). Veri yükleme: karar/form kartları 1240 px, veri tabloları tam genişlik — tek kural. Üst çubuk + telemetri
  `--yan` yüzeyinde (çerçeve). QA betikleri artık KALICI: `betikler/kare.mjs` (5 genişlik tam sayfa kare + taşma),
  `betikler/pngfark.mjs` (bağımlılıksız piksel kıyası), `betikler/denetim.mjs` (hesaplanmış punto/kontrast/düğme
  yüksekliği, iki tema) — scratchpad iki turda silindi, bir daha yazılmaz. Kullanım başlıkları dosyaların içinde.
- **Üçüncü tur — ölçek bir kademe (22.10.2026 gece):** `docs/PANEL-TUR3-2026-10-22.md`. Ders: 2560 px ekran
  görüntüsünde 14 px gövde «küçük» görünür ve kullanıcı bunu üç brief'te yineledi — ölçüm «standart» dese de fiziksel
  ekran büyüklüğü karar verdirir; gövde 15, tablo 14, eksen 12–13 px. Satır içi boyutlar betikle (grafik satırları ayrı
  tablo: axisLabel/nameTextStyle/textStyle). Koyu temada üç kademe yüzey (zemin/yan/kart 1,04/1,12) «tonlar yakın»
  bulgusunu çözer. Boş grafik yerine koşullu kompakt boş durum (veri yokluğu gizlenmeden).
- **İki tema ölçümlü denetim (22.10.2026 akşam):** rapor `docs/PANEL-DENETIM-2026-10-22.md`. Yöntem: ham CDP
  `denetim.mjs` — her görünür metin düğümü için hesaplanmış aile/punto/ağırlık, yarı saydam katmanları harmanlayan etkin
  zemin ve WCAG kontrast; düğme/girdi yükseklikleri; grafik jetonlarının kart üstü kontrastı; iki temada aynı düğüm
  kümesi → punto histogramı birebir = ölçüler temadan bağımsız kanıtı. Ekran görüntüsünde «küçük» görünen yazı CSS
  değeriyle doğrulanır (2560 px kare yarıya iner). Vitrin bozulmadı kanıtı: `git stash` ile değişikliksiz kare + piksel
  kıyası. Tuzak: scratchpad bir sonraki kullanıcı turunda silinebiliyor — betikleri (kare/pngfark/denetim) yeniden
  yazmak gerekti; kalıcı gerekiyorsa `.claude/skills/pvquant-tasarim/betikler/` altına alınmalı.
- **Tek tasarım sistemi — panel vitrinin kesimine geçti (22.10.2026):** rapor `docs/PANEL-TASARIM-2026-10-22.md`. Vitrinin
  jua katmanı tek doğruluk kaynağı alındı (Inter Tight, mürekkep #0B0E15, gece #0B0E15, hap düğme/çip, 12 px kart köşesi);
  panel gövde/tabloda Inter Variable + Plex Mono'yu korudu, KPI sayıları Inter Tight'a geçti (jetonlar.md istisnası).
  Kart başlıkları mono büyük harf 11 px'ten Inter Tight 15/600 cümle düzenine; satır içi tip ölçeği betikle bir kademe
  (9→10 … 13,5→14; 240 değer, 12 dosya). Yöntem: (1) değişiklik ÖNCESİ 5 genişlik × 11 sayfa tam sayfa kare (ham CDP,
  `kare.mjs`), (2) jetonlar + bileşen CSS, (3) satır içi boyutlar tek betikle (`boyut.py`, kuru koşu→yaz), (4) SONRA aynı
  kareler + vitrin/yöntem piksel kıyası (`pngfark.mjs`, bağımlılıksız PNG çözücü) — /yontem 4 genişlikte BİREBİR, vitrin
  375'te birebir, 1440'ta yalnız canlı animasyon bölgesi çekimden çekime oynar (iki «sonra» çekimi de aynı kutuda ayrışır).
  Dersler: `.soluk` sınıfı 60+ yerde kullanılıp hiç tanımlanmamıştı; `minmax(340px,1fr)` dolgu 4 px artınca 375'te taştı →
  `min(Npx,100%)`; `.env.local` örnek kipi bozar — scratchpad'e park edip sonunda geri koy; fontlar.test/hiz.test
  Space Grotesk'i pinliyordu (sunum testi, güncellendi). web-design-guidelines denetiminden mobil girdi 16 px +
  `touch-action: manipulation` çıktı.
- **Panel dili = piyasa dili (22.10.2026, v2.462):** anti-slop 7'nin panel karşılığı. Standart `docs/PANEL-DIL-2026-10-22.md` §2
  (26 terim; «koşu»→tahmin, «naif»→referans tahmin, «bant»→tahmin aralığı, «zarf»→aralık, «D‑1»→bir gün önce, «AC tavanı»→
  AC sınırı, «künye»→santral bilgileri). Yöntem: tüm eski→yeni çiftleri tek betikte, her eski metin dosyada tam bir kez
  bulunmak zorunda (sessiz yanlış eşleşme yok); aynı liste raporun eki. Bekçi `web/test/panel/dil.test.ts` (yorum ve
  tanımlayıcı kapsam dışı; «naif» gibi ASCII tanımlayıcılar için desen daraltılır). API'den gelen görünür metinler
  (`isler_service.ISIM_TR`, `alarm_service.KURAL_ETIKET`, servis «not» cümleleri) sunum katmanında ÇEVRİLMEZ, raporlanır.
  Yerel doğrulama: `.env.local` kenara → örnek kip (API'siz) ile 9 sayfa, `scrollWidth>clientWidth` taraması.
- **Üç motor turu — Firefox/WebKit (24.10.2026, yerelde):** `docs/PANEL-TUR7-2026-10-23.md` §11; betik
  `betikler/motor-test.mjs` (Playwright; `PW_DIR=<scratch>/pw` ile paket, tarayıcılar ms-playwright önbelleği).
  Dersler: (1) esnek öğeye `display:inline` verme — WebKit bloklaşan kutuyu geniş ölçüp içini dar sarar (telemetri
  dilimi 122 px'te iki satır); inline-flex + `white-space:normal` üç motorda aynı. (2) ECharts `graphic` metni eksen
  sütununa sığmalı: 12 px mono «AC 3.560» ≈ 62 px > 52 px dar pay → pay 60 + 11 px; sağ uca taşımak bant tepesine biner.
  (3) Tembel (IO) grafik kaydırmasız tam sayfa karede boş kalır — kareden önce sona kaydır. (4) Firefox 4190 (sieve)
  portunu yasaklar («Navigation interrupted by another navigation» = uygulama değil port); python http.server Firefox'ta
  belge vermez → `vite preview` + 4273. (5) Vitrin yüklenirken ikinci gezinme WebKit'te iptal edilen tembel import'tan
  «React #306» düşürür — jetonu init-script ile ver, tek gezinme. (6) WebKit'te `requestIdleCallback` yok → yedek şart.
- **Portföy geçişi kök neden turu (24.10.2026, yerelde, commit bekliyor):** `docs/PANEL-TUR7-2026-10-23.md` §12. Dersler:
  (1) «tek kapı» (allSettled) yalnız tüm uçlar hızlıysa doğru — canlıda DSG 1 s, tahmin 500: kritik içerik kendi
  isteğiyle, yan kartlar boyutlu yer tutucuyla. (2) `getir` hatayı belleğe almaz → 500 dönen uç her girişte yeniden gider;
  kısa «başarısız oldu» hafızası (15 sn) + dürüst «sunucu hatası» metni. (3) Çocuk effect'leri ebeveynden önce koşar:
  kritik istekleri `useState` başlatıcısında başlat. (4) Dönüşte bayat-önce (`bellektenOku`) + «güncelleniyor» çipi;
  60 sn tazelik ve hesap sınırı aynı. (5) Vurgu acil, içerik geçiş. (6) Canlı sunucu süresi: konteynerde servis
  fonksiyonunu zamanla (`docker compose exec api python -`), sonra sahte API'ye taşı (`betikler/sahte-api.mjs`) ve gerçek
  tıklamayla ölç (`betikler/portfoy-olcum.mjs`); Chrome eklentisi/canlı giriş yoksa tek dürüst yol bu. (7) «Henüz tahmin
  yok» ile sunucu hatası aynı metinse arayüz yalan söyler — hata ayrı dal.
- **Açık tema geçiş turu (24.10.2026, sekizinci tur):** `docs/PANEL-TUR8-2026-10-24.md`. Dersler: (1) «Tema yavaş»
  şikâyeti veri kapısıydı — oto kipte açık yüzlü sayfalar (Doğruluk/Kalibrasyon/Aylık) tek kapıda bekliyordu; önce tema
  CSS'i değil bekleme biçimi ölçülür (`betikler/panel-gecis-olcum.mjs` + `sahte-api-panel.mjs`, gecikmeler VARSAYIM).
  (2) Portföy kalıbı artık ortak: `bellekten.*` (client) + `YerTutucu` (parcalar) + «hesaplanıyor» (yolda) / «alınamadı»
  (başarısız) ayrımı; yeni veri sayfası bu kalıpla açılır, allSettled kapısı test tarafından yasak (`test/panel/gecis.test.ts`).
  (3) Tema gözlemcisi yalnız `data-tema` — `.tema-gecisi` sınıfı tetik değildir. (4) Grafik girdileri (`forecast/actual/plant/
  features`) her zaman hafızalı/sabit referans; inline map yeni option kurdurur. (5) Taze yanıt bayatla aynıysa eski
  referans korunur (`ayniysaEskisi`) — grafik ikinci kez çizilmez. (6) Ölçüm tuzağı: `startTransition` eski sayfayı ekranda
  tutar; «içerik» ölçütü yeni sayfanın h1'i görünmeden sayılmaz. (7) Yer tutucu yüksekliği oturmuş kartla eşlenir
  (`perf/analiz/acik-tema/kart-yukseklik.mjs`); 4× CPU'da kademeli yerleşme «tam» süresini uzatabilir, raporda saklanmaz.
- **Faz 0 güvenlik tabanı mührü (24.10.2026, v2.479):** `docs/FAZ0-GUVENLIK-2026-10-24.md`. Dersler: (1) Caddyfile tek dosya
  bind-mount (`./Caddyfile:/etc/caddy/Caddyfile:ro`): `git pull` dosyayı yeni inode ile yazar, konteyner ESKİ içeriği görür;
  `caddy reload` «config is unchanged» der → Caddyfile değişen her mühürde `docker compose up -d --force-recreate caddy`.
  (2) RLS testinde reddedilen INSERT oturumu iptal eder: `pytest.raises` `tenant_baglami` bloğunun DIŞINDA (commit patlar);
  `text()` içinde `'{"v":1}'` literal'i `:1` bağ parametresi sanılır → `CAST(:v AS jsonb)`. (3) DB'li testleri CI'ya bırakma:
  yerelde `docker run timescale/timescaledb:latest-pg16` + `PVQ_DB_URL` + `alembic upgrade head` ile 6 dk'da aynı koşul.
  (4) Sürüm numarası çakışması: push reddedilince `git pull --rebase`, uzaktaki numara doluysa yeniden numaralandır (migration
  adı dahil). (5) `docker compose up -d` imaj değişse de bazen web/worker'ı yeniden oluşturmaz → konteyner imaj kimliğini
  imajla kıyasla, gerekirse `--force-recreate`.
- **Faz 1 platform kimliği API'si (24.10.2026, biriktirildi):** `docs/FAZ1-PLATFORM-2026-10-24.md`. Dersler: (1) ikinci yüz
  = ikinci KAPSAM (jeton iddiası `kapsam`), ayrı tablo, ayrı bağımlılık; `gecerli_kullanici` öteki kapsamı 403'ler — tek
  yönlü değil, iki yönlü ret. (2) Yönlendirici ayrı dosyada (`apps/api/yonetim.py`) + limiter ayrı modülde (`hiz.py`),
  dairesel import yok. (3) Denetim izi kendi işleminde ve asla ana işi düşürmez; sır (geçici parola, düz anahtar, davet
  bağlantısı) asla ayrıntıya yazılmaz — test bunu doğrular. (4) Davet = rastgele parola + mevcut parola_sifirlama akışı
  (72 sa); posta kapalıysa bağlantı bir kez yanıtta. (5) DB'li uçtan uca test etiketle temizlenir (uuid parçası e-posta/ad
  içinde) — paralel koşulara dayanır. (6) Yerelde CI koşulu: timescale konteyneri + alembic upgrade head + tam takım ~5,5 dk.
- **Platform yüzü /yonetim (25.10.2026, biriktirildi):** `docs/FAZ2-YONETIM-PANELI-2026-10-25.md`. Kalıp: ikinci yüz = aynı
  kabuk ızgarası + sınıfları, AYRI bileşen (müşteri Kabuk'u dokunulmaz), `data-yuz` ile vurgu jetonu değişir (nötr lacivert),
  yüz kökte ayarlanır (giriş ekranı dahil — kabukta ayarlanınca giriş açık temada kalıyordu). Tek seferlik sırlar (davet
  bağlantısı, geçici parola) `.plat-tek-seferlik` + kopyala; denetim izine yazılmaz. Tablo tuzakları: 1 % genişlikli hücrede
  `.cip-kod` harf harf kırılır → nowrap; işlem düğmeleri `.dugme-sira` tek satır; `.grafik-kaydir` doğrudan tabloyu sararsa
  min-width tabloya. Playwright: önbellekteki Chromium sürümü paketle uyuşmazsa `channel: "chrome"` (kurulu Chrome) ile çalışır.
- **Platform açık teması (27.10.2026, biriktirildi):** ikinci yüz için aday paletler önce yalnız `data-palet` jeton blokları + localStorage
  önizleme anahtarı + üst çubukta geçici palet seçici olarak sunuldu (sahte API kareleri + ölçülmüş WCAG tablosu + gerçek veride tıklanabilir
  önizleme); karar verilince seçilen blok kalıcı yüz oldu, adaylar/anahtar/seçici silindi. Kalıp: «önce önizlenebilir aday, sonra kalıcı jeton».
- **Kart içi bölüm: başlık mı, kapsayıcı mı (10.11.2026, biriktirildi):** iki ayrı sınıf. `.alt-bolum` bölüm KAPSAYICISIDIR (üstte ince çizgi + boşluk;
  Ayarlar «Hesap ve ekip», yönetim sayfaları). `.kart-bolum` yalnız BAŞLIK satırıdır (12,5 px yarı kalın, altta çizgi; «Veri kaynakları» kartı).
  v2.547'de başlık stili `.alt-bolum` adıyla yazılmış, kapsayıcıyı ezmişti (kalın gövde metni, çift çizgi). Kalıp: yeni sınıf adı eklemeden önce
  `grep -n "\.ad\b" web/src/index.css`. Aynı kartta dar ekran taşması: ızgara `minmax(0, 1fr)`, esnek öğede `minWidth: 0`, rozette
  `whiteSpace: normal`, seçim ve dosya girdisinde `maxWidth: 100%`; kısa kanıt tablosu `table.veri.dar`, açıklama satırı en çok 90ch.
- **Kayıtlı kimlik ve hesap durumu (10.11.2026, biriktirildi):** kimlik kayıtlıyken kimlik alanları, bölge seçimi, saklama onayı ve sınama düğmeleri
  gösterilmez; kayıt satırındaki «Kimliği değiştir» düğmesi açar, «Değiştirmekten vazgeç» kapatır (onay kutusu hiçbir durumda önceden işaretlenmez).
  Tür düzeyindeki doğrulama etiketi («gerçek hesapla henüz doğrulanmadı») santralın kendi hesabında çekiş başarılıysa yerini hesap durumuna bırakır
  («bu hesapta çekiş başarılı; birim doğrulaması bekliyor»); birim ayrı bekleyen adımdır, «veri» rozeti birim doğrulanana kadar nötr kalır.
  Müşteri metninde «gölge görünüm» denmez: görünümün adı kartın adıdır, «kaynak kıyası».
- **Sayısal tipografi, tek aile (16.11.2026)** → `index.css` `--display`/`.mono`/`body tabular-nums`, `fontlar.test.ts`, `hiz.test.ts` → panelde rakam her bağlamda Inter Variable tabular; mono yalnız kod/anahtar; KPI 500 −.02em soluk birim; «%» önek, U+2212, birim boşluklu. Karar kaynağı: `~/Desktop/PVQuant_Sayisal_Tipografi_Raporu_2026-11-16/RAPOR.md` (§0a, §7). Üç aileye dönüş = `--display` + `.mono` iki satır.
- **K2 Teal «Güneş günleri» tahmin grafiği (01.12.2026)** → `web/src/grafik/k2/` (React + SVG, ECharts yok) → gün başına panel, ortak gündüz
  penceresi (gece gizli, `//` kesik), basamak H/V (damga aralık başı, aralık sonunda kapanır), kenarsız iç içe bant (saat saat durum: tam / iç
  bantsız / yalnız iç / bantsız / bozuk), geçmişte «P50 geçmiş yayın» soluk çizgi, bugün ayrımı (ölçülen | kalan Σ P50; birleşik yalnız küçük
  etiketli), okuma rayı (Şimdi + Bugün satırı → seçimde P90→P10), gözlenen kapsama HESAPLANIR, Tablo yarına kayar, doğrulama şeridi (varsayılan
  kapalı), desen kipi yalnız dolgular. Seçici: `grafik/bilesen/secici.tsx` (`?grafik=eski` geri dönüş). Başvuru: Opus K2R prototipi + 9 kare.
- **Finansal Etki Merkezi (02.12.2026, F1–F3):** dört hap sekme (`.sekme.fem-sekme`, localStorage hatırlar); mercek seçici (`.sekme` nakit/performans); SVG şelale (kümülatif çubuk, bağlayıcı çizgi, bin TL); saatlik risk çubuğu + temkinli bıyık (`.fem-risk`); kesim sayacı şeridi (`.fem-kesim`: rozet + mono süre + dayanak); «kalibre değil» boş durumu beklenen sayıyı gizler; sürüm paneli (girdi damgaları, revizyon günlüğü, yeniden üretim rozeti). Kalıp yeniden icat edilmez.
- **Finansal Etki Merkezi Faz 2 UX (02.12.2026):** `features/sayfalar/finans/*` — üst şerit (`FemUst`: santral/dönem seçici, `role="menu"` görünüm menüsü, durum hapı, `role="tablist"` dört alan: Dönem sonucu / Yarının riski / Mutabakat / Abonelik değeri, ok tuşlarıyla gezinir); sonuç › risk › neden › eylem › teknik ayrıntı sırası; kahraman tutar `tlTam` (tam TL, tr-TR) + nitelik (`Nitelik`: ön/senaryo/hesaplanan/resmî) + tek özet cümlesi (`ozetCumlesi`, yalnız tam toplamda); grafikler saf SVG + jeton sınıfı + `role="img"` + gizli tablo (`grafik/KopruCubugu`, `UretimKiyas`, `AralikCizgisi`, `SaatlikRisk`, `ProgramSecenekleri`); eksik veri «Hesaplanmadı», uydurma sıfır yok; teknik ayrıntı `details.fem-ayrinti`; kap sorguları 900/640 + 768/480 medya. Başvuru: Opus paketi 02–05 + 07_UYGULAMA_KAPANIS.
- **Portföy dört alan (04.12.2026, Faz 3 tur 2 P7):** `features/sayfalar/Portfoyler.tsx` (kök ≤300 satır: durum + bayat-önce + üst şerit) + `features/sayfalar/portfoy/*` — `AlanUst` (FemUst'tan genelleştirilmiş: 22 px h1, türe göre gruplu `role=menu` portföy seçici, dönem adımlayıcı Risk ve program'da pasif «Yarın, 4 Ara», tek durum hapı «Ön hesap, …», Varsayımlar, `role=tablist` dört alan + sorumluluk satırı «Dengeden sorumlu: …»); alanlar Genel bakış / Risk ve program / Netleşme ve maliyet / Üyelik ve sözleşmeler (K-1 A), her alan TEK uçtan (`pfAlanYolu.*`, sekme değişince yalnız o uç; `ayniysaEskisi`); yüzey dili FEM: bölüm başlığı + tek `pf-yuzey` + 1 px çizgili `pf-hucre` (kart içinde kart yok); grafikler saf SVG `portfoy/grafik/*` (`GunlukSeyir`, `AralikKarsilastirma`, `SaatlikProgram`, `SenaryoNoktalari`, `BagimlilikHaritasi`, `UyelikZamani`, `IraksakCubuk`): `role=img` + `aria-describedby` + görünür «Değerleri tablo olarak göster» (`VeriTablosu`, yığılmış tabloda `data-etiket` + `td::before`), geometri `useKapGenisligi` (ResizeObserver), grafik hücreleri sekme durağı değil; formlar sağ çekmece (`UyelikCekmecesi`: `aria-modal`, odak tuzağı, Escape, kapanınca odak açan düğmeye); durumlar: yapılı iskelet «N santral için hazırlanıyor», boş (tür açıklaması + «Tüm santrallerim» sonra), aralık doğrulanmadı → TL yok + API nedeni AYNEN + Doğruluk bağlantısı, kesim geçti → gün içi yolu, varsayımsal dağılım hapı, analitik netleşme boş durumu (API `bakislar=null`), FEM hata kalıbı; onay durumu (bekliyor/onaylandı/reddedildi/geri çekildi) `OnayHapi`, onay/ret yalnız yönetici, geri çekme açan için (sunucu doğrular). Dil bekçisi tek yasak liste + sözcük bütçesi ≤360/alan (`portfoy-tasarim.test.ts`). Eski «Portföy» (Portfoy.tsx) kaldırıldı; KGÜP hazırlık kartı `portfoy/KgupHazirlik.tsx` olarak Genel bakış sayfasında; FEM «Portföy (aynı dönem)» → «Portföy sonucunu Portföy sayfasında aç» bağlantısı; KGÜP `#kgup/<santral>?portfoy=&senaryo=` ile senaryo taslağını yalnız önizler («taslak, bildirilmedi»). Sahte API `portfoyRotasi` dört alan + santral-programı + POST karar/kapat; durum sınaması `web/.sahte-pf-durum` (kalibre_degil / kesim_gecti / belirsiz_2027 / sozlesme_yok).
- **Açılır liste (26.12.2026):** müşteri panelinin her yerinde `ui/Secici` (62 yerel select dönüştü: kabuk santral seçimi ve alarm atama, Santralim ayarları
  ve tarife / kalibrasyon planları, Mutabakat, Sayaç, Olay kaydı, Kuruluş, Paylaşım, Abonelik, KGÜP, Finansal etki, Portföy üyelik / P6 ekranları).
  Yeni ekran yerel `select` yazmaz. Örnek: `web/src/shell/Kabuk.tsx` santral seçimi; test `test/panel/secici.test.ts`.
- **Denetim kaydı tablosu (26.12.2026):** `Kurulus.tsx › KurulusDenetim` — insan dilinde işlem + ikincil kod, özet satırı + açılır Ek I listesi, sabit başlık.
  Teknik anahtar–değer yığını olan her tablo bu kalıbı izler; çip duvarı kurulmaz.
- **Sabit başlıklı uzun tablo (26.12.2026):** `grafik-kaydir tablo-sabit` (Olay kaydı, Mutabakat, portföy tabloları). Bkz. bilesen-dili.md.
- **Vitrin Solargis katmanı (29.12.2026, dal `f2-vitrin-solargis`):** bölüm kalıpları `web/src/features/vitrin/` — görsel + metin dönüşümlü satır
  (`UrunModulleri.tsx › .vt-satir`), üç sütun bej kart (`NedenPvquant.tsx`), ikon solda beyaz kart (`KullanimAlanlari.tsx › .vt-kart--alan`),
  rakam satırı (`RakamBandi.tsx`), tanım sözlüğü (`Yontem.tsx › .vt-sozluk`). Ürün görselleri raster değil: `UrunGorselleri.tsx` + `Grafik.tsx`
  (örnek gün verisi, «Örnek santral görünümü» etiketi). Yeni vitrin bölümü bu kalıplardan kurulur; jetonlar: jetonlar.md son bölüm.
- **Vitrin fiyatlandırma sayfası (30.12.2026, dal `f2-vitrin-canli-grafik`):** `web/src/features/vitrin/Fiyatlandirma.tsx` + `paket.ts`. Kalıplar:
  paket kartı (`.vt-paket`: üstte 3 px çizgi, öne çıkan pakette `--vt-turuncu` + küçük etiket; koyu zemin ve gölge YOK), çerçevesiz kapsam
  özeti (`.vt-kapsam`, ad · değer), yerel radyolu üç soruluk seçici (`.vt-secici` / `.vt-secim`; seçili durum bej zemin + iç çizgi), gruplu
  karşılaştırma tablosu (`.vt-matris`; mobilde yana kayar, ilk sütun ve grup adı yapışık). Fiyat rakamı yazılmaz («Teklifle» / «Görüşelim»);
  seçim başvuru formuna adresle taşınır (`/#basla?paket=…&api=1`), sayfa ağ isteği yapmaz. Üst çubuk üç açılır panel taşır: 1215 px altında
  menü aralığı sıkışır ve çağrı kısa adına döner (1024–1440 arası her 4 px'te ölçüldü). Bekçi: `web/test/vitrin/fiyatlandirma.test.ts`.
- **Vitrin canlı grafikleri — koyu terminal tuval motoru (31.12.2026, dal `f2-vitrin-canli-grafik`):** hero konsolunun üç sekmesi ve üç
  ürün panosu tek bir `<canvas>` motoruyla çizilir (`web/src/features/vitrin/grafikler/`; dış kütüphane yok). Motor, ürün sahibinin verdiği
  referans telemetri tuvalinin koyu terminal görünümünün (`THEMES.dark`) BİREBİR taşınmasıdır; taşınan işlev ve alan adları kaynakla aynıdır
  (`cloudNoise`, `buildDayPoint`, `attachHourlyBlocks`, `computeMonotoneTangents`, `traceMonotoneCurve`, `evalMonotoneY`, `renderFrame`,
  `drawLeadingDot`, `sampleContinuousY`, `revealX`, `lastKpiSig`). Açık tema ve tema anahtarı YOKTUR. Katmanlar: `temsiliVeri.ts` (üç veri
  seti: akış 289 nokta, «Şimdi» = Bugün 13:30; teslim günü ve uzlaştırma günü 05:00–20:00), `olcek.ts` (Fritsch–Carlson monoton kübik eğri),
  `gorunum.ts` (şerit okuması: etkin an + rozet + dört ölçüm), `oynatma.ts` (saf durum makinesi: çizim → 2400 ms bekleme → 380 ms sönme →
  soldan yeniden; hız 30 nokta/sn, 7,8 nokta/sn, 1,95 saat/sn), `cizim.ts` (saf çizici), `useCanliOynatma.ts` (saf rAF döngüsü, cihaz piksel
  oranı ≤ 3, React yalnız `lastKpiSig` değişince).
  **SIFIR ÖN-ÇİZİM:** tuvalde yalnız yatay ızgara, Y ekseni ve (programda) EAK tavanı sabittir; veri katmanlarının tamamı öncü noktanın
  konumunda kırpılır (`ctx.rect(0, 0, revealX, cssH); ctx.clip()`), noktanın sağında silüet yoktur. Hareket azaltmada grafik ilk kareden tam
  dolu ve sabittir. Fare / parmak / klavye odağı çizimi kullanıcının konumuna kilitler; bırakılınca 1,2 sn sonra akış kaldığı yerden sürer.
  Görünümler: akışta noktalı açık gökyüzü + kehribar alan ve 1,35 px çizgi + kenarsız %22 şerit ve 2,1 px tahmin + «Şimdi» yarığı;
  programda monoton 2,4 px eğri + ışık + şerit + saatlik düğümler + EAK kesikli çizgi ve rozet; uzlaştırma gününde fazla / eksik bölgeleri
  ve duvarsız 2,2 px yuvarlak uçlu saat platoları, çift öncü nokta. Görünür metinde iç terim yok: «Tahmin», «Kötümser–iyimser».
  Renkler `--vt-t-*` jetonlarıyla aynı değerdir (çizici ile CSS'i `tasarim.test.ts` eşler): kehribar YALNIZ gerçekleşen, mavi tahmin /
  program / aralık, yeşil ve gül yalnız sapma, soluk sarı yalnız açık gökyüzü yayı. Referanstan bilinçli üç sapma: EAK rozeti tuvalin sağ
  kenarına sıkıştırılır (kaynakta 520 px altında taşıyordu), dar tuvalde sol boşluk 40 px'tir (tavan etiketi kırpılmasın) ve tuval kabının
  gerçek genişliğinde çizilir (280 px alt sınırı dar telefonda görüntüyü sıkıştırıyordu). Kaynaktaki «basamak görünümü», «tekrar çiz» ve
  CSS nabız noktası taşınmadı (vitrinde CSS canlandırması yasak: `hiz.test.ts`). Üç hero sekmesinde tuval yüksekliği aynıdır (300 / 264 px).
  Tuval süs sayılır (`aria-hidden`); anlam şeritte ve kaydırıcının değer metnindedir. Derleme kabuğunda tuval boştur, ilk betik karesinde
  dolar (şerit kabukta doludur). Panel ve platform grafikleri bu kalıbı KULLANMAZ (onlar `grafik/rapor.ts` kurucusuyla).
  Bekçi: `web/test/vitrin/grafik-{veri,olcek,oynatma,bilesen}.test.ts` (çizim, çağrı kaydeden sahte bağlamla sınanır).
- **Vitrin geniş hero konsolu ve etkin gösterge düğmeleri (31.12.2026, dal `f2-vitrin-canli-grafik`):** hero ızgarası
  `minmax(0, .82fr) minmax(0, 1.38fr)` (1215 px altında `.9fr / 1.3fr`, 1023 px altında tek sütun); sağ sütunda yan boşluk yoktur, konsol
  sütunu uçtan uca doldurur (1216 px ve üstünde 703 px; tuval 669 × 300). Konsolun çevresinde asılı simge ya da pim YOKTUR (31.12.2026:
  dört turuncu karo kaldırıldı); arkada yalnız soluk güneş diski ve ızgara dokusu durur. Süs katmanı `.vt-hero__sus` konsoldan 56 px
  taşar (`inset: -56px 0`), sağ sütunun kendi boşluğu yoktur: konsol sol metinle dikeyde ortalanır. Konsol üç satırdır: (1) üst çubuk `.vt-konsol__ust`: solda üç sekme, sağda «Örnek santral görünümü» + Duraklat / Oynat (`Denetim`);
  (2) tek satır ölçüm şeridi `.vt-tel--yalin`: solda etkin an + rozet, yanında dört ölçüm (esnek satır; aralık ölçümünün sütunu 1,5 kat);
  (3) tuval + gösterge. Kap sorguları: 690 px altında sekmeler kısa adla, 660 px altında etkin an ölçümlerin üstüne çıkar (ölçümler yine tek
  satır), yalnız 480 px altında ölçümler ikişerli sarar ve üst çubuk iki satıra iner. Ürün panosunda etiket ve oynatma şeritte kalır
  (`Telemetri`, `yalin` değil); pano iç boşluğu 16 + 12 px, 1215 px altında görsel sütunu `600fr / 408fr`.
  **Gösterge = aç / kapat düğmesi** (`.vt-tlejant__dugme`, `aria-pressed` = seri açık): tıklama `toggleLayer` ile seriyi kapatır / açar
  (`State.hidden`, görünüm başına saklanır; çizicide `layerAlpha` 0 döner ve katman ile öncü noktası hiç çizilmez); üzerine gelinen AÇIK seri
  `isolate` ile öne çıkar (ötekiler `DIM_ALPHA` 0,16; düğmede `--secili` / `--kisik`), kapalı seri öne çıkarılamaz, sekme değişince vurgu
  sıfırlanır. Kapalı düğme: %40 opaklık, silik çerçeve, üstü çizili ad. Dokunmada «üzerine gelme» yoktur (`pointerType === "touch"` atlanır;
  `:hover` kuralı `@media (hover: hover)` içindedir). Hero'da konsola tıklamak sekme döndürmeyi durdurur. Sekme değişirken yükseklik
  oynamasın diye not ve gösterge asgari yükseklik taşır. Renk, çizgi kalınlığı ve çizim motoru bu işte DEĞİŞMEDİ.
  Bekçi: `grafik-bilesen.test.ts` (düğmenin React işleyicileri gerçek durum makinesiyle çağrılır, çizim sahte bağlamla sayılır),
  `tasarim.test.ts` «geniş hero».
  **Saat senkronu (31.12.2026):** üst başlık, tablonun vurgulu satırı ve tuvaldeki zaman hapı tek adımdan okur (`activeStep`;
  `activePoint` ondan türer) ve AYNI karede işlenir: kare döngüsü ile kullanıcı olayı React şeridini `flushSync` ile tuvalin boyandığı
  karede yazar (öncesinde hap başlıktan bir adım öndeydi). Akışın son noktası «Yarın · 24:00» okunur (tabloda aynı saat iki kez yazılmaz).
  «Yarın» tek gündür: üç günlük akışın üçüncü günü ile üretim programının teslim günü AYNI noktaları okur (az bulutlu gün, öğle zirvesi
  ≈ %79, program aralığının ortasında); sekme değiştiren ziyaretçi aynı gün için aynı profili görür (`grafik-veri.test.ts`).
- **Akıllı bölüm şeridi (31.12.2026, dal `f2-vitrin-canli-grafik`):** üç vitrin sayfasında (`/`, `/yontem`, `/fiyatlandirma`) ana üst çubuk ile
  bölüm şeridi AYNI anda görünmez. Tek kanca (`vitrin/useGecildi.ts`: `main#icerik`in ilk çocuğu, `rootMargin: -54px`) ikisini de sürer:
  üst çubuk `position: sticky` + `inert` → `translateY(-100%)`, şerit `position: fixed; top: 0; height: 54px` + `inert` kalkınca açılır. CSS
  kancası `inert` özniteliğinin kendisidir (`.vt-ust[inert]`, `.vt-altnav[inert]`): gizli çubuk odak almaz, erişilebilirlik ağacında yoktur,
  yerleşim değişmez (sıfır kayma; ölçüldü). Şerit: solda marka imzası `.vt-imza` (`PV` turuncu + `Quant` mürekkep 15,5 / 700 · 1,5 × 15 px
  ayırıcı · sayfa adı 13,5 / 600, başlık yazımı; tıklanınca sayfa başı), ortada çapalar (13 / 500; etkin olan 600 + 2 px `#D96A1B` çizgi +
  `aria-current="location"`; kalın genişliği `::before` ile ayrılır), sağda tek kompakt çağrı, alt kenarda 2 px okuma ilerleme çizgisi
  (`--vt-ilerleme`, pasif kaydırma + kare başına tek yazım). Dar ekran: liste yatay kayar (uçları maskeyle solar, etkin çapa ortalanır),
  çağrı ≤ 767 px'te, sayfa adı ≤ 479 px'te gizlenir. **Cam istisnası:** vitrinde `backdrop-filter` YALNIZ bu şeritte (%97 beyaz + 14 px;
  ürün sahibi kararı) — başka yüzeye taşınmaz (`tasarim.test.ts`). Sınıf adında «kilit» geçmez (dürüstlük bekçisi «kilitli kart» arar).
  Tuzak: `App.tsx` çapa dinleyicisi yalnız panelde çalışır; vitrin çapası panel sayfa adıyla çakışınca («#dogruluk») sayfa başa sarıyordu.
  Altbilgi telifi `kurumsal.ts telifYili()` (taban 2027, sonrası saat yılı); kanıt şeridinde tek bağlantı `/yontem#yt-sayim`.
  Bekçi: `web/test/vitrin/bolum-seridi.test.ts`.
