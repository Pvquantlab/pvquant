# Bileşen dili — kalıplar ve «ne zaman KULLANMA»

## Kart — ne zaman KULLANMA (skill'in ruhu)

Her metrik karta dönüşünce arayüz jenerikleşir. Kart yalnız bir KARAR birimini çerçeveler.
Alternatif merdiveni (önce bunlar denenır): satır içi değer → tablo özeti → grafik
anotasyonu → künye çipi → tek-yüzey kesit hücresi (TL bölümü emsali) → en son kart.
Kart-içinde-kart (2+ seviye çerçeve/gölge) yasak.

## Rapor bileşenleri — `web/src/ui/` (Faz 2, 25.12.2026)

Yeniden tasarlanan her müşteri ekranı bileşenlerini buradan alır; ekranın kök öğesi `ui` sınıfını taşır (rapor yüzeyi kabı: aile, punto,
mürekkep, odak halkası oradan gelir). Ortak stil `ui/ui.css` panel kabuğuyla iner; ekran kendi CSS'inde yalnız YERLEŞİMİNİ yazar ve ortak
bileşenin görünüşünü kopyalamaz. Bileşenler stil içe aktarmaz (Node'da çizilir), ekranlara ve API'ye bağlanmaz.

| Bileşen | Ne zaman | Ne zaman KULLANMA / kural |
|---|---|---|
| `Kart` | numaralı bölüm: başlık + isteğe bağlı durum etiketi, açıklama düğmesi, sağ araçlar; gövde `ui-govde` bölümleri | kart içinde kart yok; bölümü ayırmak için `ui-govde ui-ayrac` (ince çizgi) |
| `Rozet` · `Cip` | kısa durum etiketi (1–3 sözcük): `ton="ok"` sağlıklı/tamam, `ton="uyari"` dikkat, tonsuz nötr · çerçeveli sayım çipi | cümle yazılmaz (uzun metin gerekiyorsa `sar` ya da açıklama satırı); renk yalnız anlam taşır, süs değil |
| `Dugme` | `ana`: ekranın birincil eylemi · `kucuk`: tablo ve araç satırı | `ana` ekranda en çok bir kez; bağlantı gibi davranan eylem `ui-baglanti` |
| `Girdi` · `Alan` | metin girdisi · etiketi ve kontrolü tek `<label>` altında toplayan alan | yer tutucu açıklama yerine geçmez; hata yalnız `hatali` + görünür neden satırı (`ui-durum hata`) |
| `OnayKutusu` | açık rıza ve seçenek; yerel `<input type="checkbox">` basar | rol taklidi (`role="checkbox"`) yok; açıklaması uzunsa `Bilgi` etiketin DIŞINDA durur (tıklaması kutuyu değiştirmez) |
| `Tablo` · `TabloEtiketi` | yalnız yatay kurallı veri tablosu; «Tablo 2.1 Başlık» numarası kartın numarasını izler | sayı sütunu `sayi` sınıfıyla sağa; satıra özgü ikincil bilgi sayının YANINA değil ALTINA; dar ekranda `ui-kaydir` |
| `Bilgi` | uzun açıklama: ⓘ düğmesinin arkasındaki kutu (sayfa gövdesine bağlanır; Esc, dışarı tıklama, kaydırma kapatır) | karar için gereken bilgi kutuya saklanmaz; görünür kalır |
| `Acilir` | seçim listesi: yalnız-seçim birleşik kutusu (klavye, yazarak atlama, gruplu seçenek) | serbest metin araması gerekmiyorsa; iki seçenekli durumda parçalı düğme ya da onay kutusu |

**Rapor yapısı (Solargis PDF standardı, 26.12.2026)** — kaynak düzen: PDF'in bölüm başlığı + güçlü kuralla başlayan tablo + kutusuz «Notes:» satırı.

| Bileşen | Ne zaman | Ne zaman KULLANMA / kural |
|---|---|---|
| `RaporYapragi` · `Bolum` | sayfa tek beyaz yapraktır; bölüm = numarasız tipografik başlık + kısa açıklama + sağda durum, altında güçlü üst kuralla başlayan içerik, en altta not satırı | kart ızgarası (2 × 2) kurulmaz; bölüm kutuya alınmaz; boş bölümde ölü boşluk bırakılmaz |
| `OzetBandi` · `OzetOlcut` | sayfanın yönetici özeti: 3–5 ölçüt tek yüzeyde, sayı 28 px; dikkat / kritik hücrede 3 px üst çizgi + aynı hücrede durum sözcüğü | kayıt yokken kısa «kayıtlı sonuç yok»; uzun neden bölümde. Renk tek başına bırakılmaz |
| `Durum` | nokta + sözcük (hap değil): `ok`, `dikkat`, `kritik`, `notr` (içi boş halka: bekliyor, doğrulanamadı) | sözcük her zaman yazılır; etiket gerekiyorsa `Rozet` |
| `AdimHatti` | sıralı süreç (ör. KGÜP: tahmin → dosya → beyan → kabul): yatay eşit sütunlar, her adımda ad + durum + kısa not | sırasız liste için kullanılmaz; dar ekranda alt alta iner |
| `ParametreTablosu` | ad · değer çiftleri (PDF Ek I): başlıksız iki sütun, her satırın altında 1 px kural | sayısal karşılaştırma için `Tablo`; uzun açıklama değerin ALTINDA (`not`) |
| `Dipnot` · `OkBaglanti` | tablonun altındaki kutusuz not satırı (yasal ve yöntem notu) · başka sayfaya götüren oklu bağlantı (sağ altta) | renkli uyarı kutusu yok; karar için gereken bilgi dipnota saklanmaz |
| `Rozet ton="kritik"` | hizmeti durduran sorun: sakin ton (açık zemin + kırmızı mürekkep + 1 px çerçeve) | dolu kırmızı hap yok |

Eski `features/sayfalar/parcalar.tsx` (`Kart`, `Kpi`, `Sayfa` …) sınıfları müşteri panelinde `web/src/shell/rapor.css` katmanıyla aynı rapor diline çevrilir; yeni ekran onu değil
`src/ui`'yi kullanır, eski bileşen yeni ekrana KOPYALANMAZ. Yeni bir ortak bileşen gerekiyorsa `src/ui`'ye eklenir, stili `ui.css`'e
(`.ui` kapsamı, `ui-` öneki), dosyası `web/test/panel/dil.test.ts` listesine girer. İlk örnek ekran: `features/santralim/VeriSaha.tsx`.

## KPI kalıbı

`değer (mono, tabular, birimli) + çapa (Δ hedef/dün/bant) + pencere etiketi`.
Değer etiketinden görsel olarak baskın. Mod/boş durumda yeşil rozet değil nötr çip;
eksik veri «—» (tire disiplini, `?? 0` yasak — v2.310 dersi).
**Tire yalnız DEĞER yerinde** (hücre, KPI, çip içindeki sayı): cümlenin başına tire KONMAZ («— henüz tahmin yok» yasak;
«Henüz tahmin yok.» — 23.10.2026 kullanıcı bulgusu: konuşma çizgisi / madde imi gibi okunuyor). Değer tiresinin ardına
neden gelecekse orta noktayla: «— · gece değerlendirmesinde birikiyor»; iki tire yan yana gelmez.

## Başlık sistemi (23.10.2026, sekizinci tur)

Sayfa h1 28/600 + 15 px ikincil alt metin (`Sayfa`); bölüm eyebrow `.ozet-bas`/`.etiket-ust` 12,5/500 büyük harf
soluk; **kart h3 16/600 + ayrı satırda `p.kart-alt` 13,5/400 ikincil** (`Kart alt="…"`; «Başlık — açıklama» dizgisi
tek yerden bölünür, ilk harf büyütülür); grafik/tablo grup başlığı eyebrow + `p.kart-alt`. Başlıkta uzun çizgi YOK;
ana başlık kısa, alt başlık açıklayıcı. Numara `.kart-no` yalnız gerçek sırada (Santralim 1–7), ayraç CSS,
`aria-hidden`; numarasız kartı sırf tutarlılık için numaralandırma. Sağ slot ilk satırın taban çizgisine hizalı.

## Ölçüt grubu (24.10.2026)

Üçten fazla bilgi (metrik adı + değer + pencere + durum) tek `.cip` içine Meta ile dizilmez → `.olcut-serit > .olcut-grup`:
başlık + niteleyici, `dl.olcut-liste` etiket/değer çiftleri (değer Inter Tight 16/500 tabular, yoksa soluk «—»),
ayrı `.olcut-durum` satırı (yalnız durum gerçekten null ise; iki grup bağımsızsa tekrar normal). Çip, 2–4 kısa
metaveri için kalır; eylem düğmesi bilgi çipi gibi görünmez (`.dugme-indir` ikon + aria-label).

## Künye / tanım listesi (23.10.2026)

Etiket–değer çiftleri (santral bilgileri, veri durumu) `table.veri` + `tbody.mono` ile DEĞİL, `dl.kunye` ile:
etiket solda sabit kolon, değer kendi kolonunda sola hizalı (vitrin `.vt-tanim` kalıbı). Mono yalnız
`.kunye-sayi` (sayı/tarih/kimlik, tabular); durum ve eksik-veri cümleleri `.kunye-not` gövde ailesi soluk;
uyarı `.kunye-uyari`. Sağa dayalı uzun cümle ve mono düz yazı yasak — «terminal» imzası.

## Tablo
Kurumsal veri tablosu (23.10, santraller `table.veri.sayisal.santral`): veri sütunları içerik genişliğinde (`width:1%`
+ nowrap), ad sütunu esner, oluk 20 px; tarih sütunları esnek ve yalnız tarih/saat arasında kırılır (`TarihSaat`
parçaları); birim `.birim` soluk 12 px (`DegerBirim`); durum rozeti hücrede ikinci satır (`.hucre-alt`), alarm sayısı
`rozet-uyari`; boş değer soluk «—» + `title`; tıklanabilir satır `tr.satir-tikla` (imleç, hover/odak zemini, satır sonu
ok) — «satıra tıkla» çipi YOK; ≤900 px ad sütunu yapışkan; dipnot `ul.tanim-listesi`. Eşit yayılan 9 sütun yasak.

`table.veri` dili: mono sayı sütunları sağa, `th+th/td+td { padding-left }` oluk kuralı
(v2.309 dersi — oluk ilk sütun dolgusuyla sağlanmaz); başlık uppercase ise birim taşımaz.
Ayna/karşılaştırma tablosu: role=table + ✓ hücrelerinde alt-metin kuralı (emsaller.md).

## Durum göstergeleri

- Semantik aileler (07.12.2026 Paket 1, jetonlar.md «Renk rolleri»): kritik `--kritik`/`--uyari(-metin)` (kırmızı, dolu rozet + tehlike) ·
  dikkat/uyarı `--uyari-amber-*` (amber tint + mürekkep; grafik amberiyle AYRI jeton) · sağlıklı `--basari-*` (düşük doygunluk yeşil; marka değil) ·
  eksik/doğrulanmamış nötr (`--yuzey` + `--ikincil`). Koyu yüz türevleri tanımlı. Seçim/odak rengi semantik değildir: `--vurgu` (müşteri panelinde
  Faz 2'den beri rapor laciverti, odak `--odak`; platformda kobalt).
- Durum çipi: nokta + mono etiket; yanıp sönme yasak; alarm rozeti yalnız okunmamış sayısı.
- Dolu/primary düğme sayfada EN FAZLA bir; gerisi outline/ghost.

## Form ızgarası (23.10.2026, v2.468)

Satır içi formlar `.form-izgara`: etiket üstte (`.girdi-etiket`), kontroller 36 px, `auto-fit minmax(200px,1fr)`
hücreler, onay kutuları `.onay-grubu` içinde ve düğme kontrol satırıyla aynı taban çizgisinde; en çok 1100 px.
Satır içi `width/minWidth` YASAK — hücre genişliği ızgaradan. Uzun form yarım sütuna sıkışacaksa kartın altında tam
satır (`.alt-bolum` + eyebrow «Yeni …»). Tehlikeli işlem `.dugme-tehlike` (uyarı rengi, dolgu yok). Satır içi kod
`.kod`. Sayısal tablo `table.veri.sayisal` (gövde ailesi + tabular; mono yalnız kod/kimlik).

## Onay kutusu etiketi ve kopyalanabilir kod çipi (23.10)

Teknik tanımlayıcılı seçenek (`tahmin:oku`) → `.onay-kapsam`: insan dili etiket + altında küçük kod; değer aynı.
Kopyalanabilir yol/kod → `UcKopyala` (`.cip-kod.uc-kopyala`): pano + `execCommand` yedeği + dürüst «kopyalanamadı»,
geri bildirim çipin içinde `aria-live`. Formda düğme alt satıra düşüyorsa auto-fit değil AÇIK şablon: 1. satır uzun
alan tam genişlik, 2. satır kısa alan + düğme.

## Form ve ayar dili

Panel `.ayar/.girdi/.girdi-etiket/.ayar-durum/.ayar-onay` kalıbı (v2.285-286);
etikette uppercase yok (birimler bozulur). Vitrin formu asla gerçek gönderilmez;
bal küpü `vt-bal` kalıbı korunur.

## Bilgi ayırıcı standardı (23.10.2026, yedinci tur)

Orta nokta «·» bilgi ayırıcısı olarak KULLANILMAZ (iki sayı arasında işlem işareti gibi okunur, etiketsiz bilgileri tek
satıra yığar). Kural tablosu:
- **Farklı türden kısa bilgiler** (sayı, tarih, pencere, durum, kaynak) → `Meta` bileşeni (`src/lib/Meta.tsx`): her bilgi
  kendi dilimi, dilimler ince dikey ayraçla (ayraç her dilimin solunda mutlak; kap −19 px kenar + `clip-path: inset(0 0 0
  19px)` → satır BAŞINDAKİ dilimin ayracı kırpılır; `inset(0)` yetmez, kabın kutusu o şeridi içerir — 23.10 ölçüldü).
- **Kod/yol çipleri** (API uçları) → `.cip.cip-kod`: `.cip` hapının mono içerikli türevi (13 px, 28 px, `--kenar`); eylem
  düğmesi `.dugme.kucuk` (32 px) ile aynı aile — çip bilgi, düğme eylem. Uçlar `.uc-listesi` (eyebrow + `.uc-sira` +
  `.uc-not` Meta). Çip, rozet, telemetri,
  vitrin künyesi aynı bileşen; boş/false öğe atlanır; dilim içinde kırılma yok, dizi dilim sınırından sarar.
- **Aynı karttaki iki sayı** (bugün/yarın, ortalama/standart sapma, alarm/gecikme) → `Kpi.ikinci` {etiket, deger, birim}:
  ana değer büyük, ikincisi kendi etiketi ve birimiyle ayrı satır. «1.914,2 · 1.827,6 MWh» YASAK.
- **Düzyazı / not / KPI alt satırı** → virgül, noktalı virgül, parantez («%92,1 (sıcaklık düzeltmeli %93,0)»).
- **Etiket + niteleyici** (KPI etiketi, tablo satır etiketi) → virgül ya da parantez: «Tahmin hatası (WMAPE), 0–24 saat».
- **Uyarı / not listeleri** → `ul.not-listesi` satır satır (`join(" · ")` yasak).
- **Künye notu** → `.kunye-not` blok satır (durumun altında), satır içi ayraç yok.
- **Grafik**: tooltip başlığı `<b>saat</b> <soluk>geçmiş/tahmin</soluk>`; eksen adı «[yerel saat]»; «şimdi» hapı etiket + değer.
- **Alan adı dürüstlüğü**: `son_scada` = son ÖLÇÜM zaman damgası → etiket «son veri» (yükleme/güncelleme değil).
- Kalan tek orta nokta: avatar baş harfi yer tutucusu («·») ve kod yorumları.
- **Uzun çizgi «—» (23.10, sekizinci tur):** ad + işlem («Edikli GES — arşivle») ve ad + nitelik ayırıcısı olarak YASAK:
  işlem satır listesinde (`ul.islem-listesi`: ad solda, düğme sağda), nitelik `Meta`/virgül/parantezle. Kart başlığındaki
  «Başlık — açıklama» dizgisi kalır; `Kart` onu `.kart-alt` ile tipografik böler (çizgi görünmez). Durum mesajlarında
  nokta / noktalı virgül / iki nokta. KORUNAN: değer yerindeki tek «—», aralıklarda kısa çizgi «P10–P90», eksi «−»,
  tablo «ham → ayarlı», sembolden söz eden cümle, eyebrow etiketleri, sekme başlığı, vitrin başlıkları.

## Durum sözcüğü + neden (23.10.2026, altıncı tur)

Eksik/hesaplanamayan değer tek uzun soluk cümle DEĞİL: kısa durum sözcüğü (`.kunye-durum.eksik`: «Tanımlı değil»,
«Hesaplanamadı», «Belirtilmedi», «Yüklenmedi») + ` · ` + neden (`.kunye-not`). Tire yalnız sayı yerinde (KPI, hücre).
Uzun teknik açıklama (nasıl okunur, yöntem, piyasa kuralı) `<details class="aciklama">` ile katlanır — metin aynen,
kimlik satırı (mod, aralık kaynağı) görünür kalır. Sentetik/model sonucu ölçüm sanılmasın: `.rozet-notr`
«model hesabı · ölçüm değil».

## Boş / yükleniyor / hata durumları

- Boş: `.bos-durum` = başlık satırı (`.bos-bas`, gövde 500) + neden/ilk adım (`p`, soluk); kutu/çerçeve yok.
  «No data» tek satırı ve «— … — …» çift tireli cümle yasak.
- Yükleniyor: iskelet ya da «Yükleniyor…» soluk metin; spinner süsü değil.
- Hata: ne oldu + ne yapılır («sayfayı yenileyin»); özür/jargon yok.
- Yayın kapalıysa dürüst dil: «yayın açılınca» (KanitSeridi emsali).

## Yoğunluk ve ritim

4/8 px ölçeği; grup içi boşluk < gruplar arası (en yaygın slop imzası: her şey eşit 16 px);
satır ≤90ch; mobilde tıklama hedefi ≥44 px; 320 px'te taşma sıfır (üst çubuk ≤359 dolgu
kısma emsali); fold üstü gerçek veri alanı / krom ≥ %50.

## Hareket

Tek orkestrasyon anı (bölüm belirmesi R25: keyframe `from` ile gizleme + fill:backwards,
statik opacity-0 YASAK — v2.391 Ö10 dersi); durum geçişi ≤200 ms; print'te animation:none;
reduced-motion her şeyi keser.

### Secici — açılır liste (26.12.2026, ürün sahibi canlı denetimi)
- **Ne:** `web/src/ui/Secici.tsx`; yerel `select` öğesinin yerine geçer, aynı JSX sözleşmesi (çocuklar `option` / `optgroup`, `onChange` `e.target.value`).
  İçeride `Acilir` çizer: düğme `role="combobox"` + `aria-expanded/controls/haspopup`, menü `role="listbox"`, seçenek `role="option"`
  + `aria-selected`; ok / Home / End / Enter / boşluk / Esc, yazarak atlama, dışarı tıklama; menü gövdeye bağlıdır (kart ve kaydırma
  kabı kırpamaz), altta yer yoksa yukarı açılır, genişlik düğmeyi izler.
- **Görünüm:** IBM Plex Sans, ≥ 12 px; 2 px köşe; 1 px kenar (`--kenar-kontrol` düğme, `--menu-kenar` menü); düz yüzey (`--kart` / `--menu-zemin`);
  gölge jetondan (`--golge-menu: none`); etkin satır `--menu-etkin` + 2 px `--odak` iç çizgi (sakin arduvaz, parlak mavi yok); seçili satırda ✓.
- **Kapsam kuralı (istisna):** `.ui-acilir` ve `.ui-menu` kuralları `.ui` kabının DIŞINDA da geçerlidir — kabuk (santral seçimi) ve henüz
  rapor yüzeyine taşınmamış ekranlar aynı seçiciyi kullanır. **Müşteri panelinde ve platformda yerel `select` kalmadı**; bekçi
  `test/panel/secici.test.ts` (features/ ve shell/ taraması; vitrin ve giriş dışarıda) ve `platform-solargis.test.ts` (platformda 14 seçici).
- **Ne zaman KULLANMA:** çok seçimli liste (ayrı bileşen gerekir), 200+ seçenek (arama kutusu gerekir), vitrin / giriş yüzleri.

### Denetim kaydı — teknik tablo (26.12.2026)
- `Kuruluş › Denetim izi`: dört sütun (Zaman · İşlem · Kullanıcı · Ayrıntı), başlık satırı sabit (`.tablo-sabit` kaydırma kabı), işlem adı
  sözlükten (`eylemAdi`) ve kod ikincil satırda (`.dk-kod`); ayrıntı `lib/denetimOzet.ts` ile tek özet satırı (öncelikli ≤ 3 alan, kısaltma yok)
  + çok alanlı kayıtta `Ayrıntı (n alan)` açılır listesi (Ek I iki sütun, her satırın altında 1 px kıl çizgi). Hiçbir alan atılmaz.
- Platform (`/yonetim` › Denetim izi ve Genel bakış › Son işlemler) aynı dili konuşur: beş sütun (Zaman · İşlem · Aktör · Müşteri · Ayrıntı); kapsam ve
  eylem kodu işlem adının, IP aktörün, nesne türü ve kimliği müşterinin altında ikincil satırda; aynı özetleyici, aynı açılır Ek I listesi.
  Sütun planı sabit (`platform.css .plat-dk`): 1440 px'te kesilme ve yatay kaydırma yok. Eski `AyrintiCipleri` çip bileşeni kaldırıldı.

### Uzun tablolar — sabit başlık (26.12.2026)
- Sayfa akışında uzayan tablolar (`Denetim izi`, `Olay kaydı`, `Mutabakat kalemleri`, portföy santral / risk / netleşme tabloları) `grafik-kaydir
  tablo-sabit` kabında: en çok `min(62vh, 640px)`, kendi kaydırması, `thead th` `position: sticky; top: 0`. Üst ve alt kural iç gölgeyle
  (`inset 0 1px / -1px`) çizilir ki kaydırırken kaybolmasın. Platform liste tabloları da aynı kabı kullanır (kurallar `:where(.kabuk)`).

### Platform rapor parçaları — `web/src/features/yonetim/` (26.12.2026)
- **`DurumBandi` + `BantHucre`** (`bant.tsx`): tek satırda hizalı durum hücreleri (sağlık şeritleri, hüküm satırı). Hücrenin solunda 2 px anlam
  çizgisi (`ok` / `dikkat` / `kritik` / `notr`), üstte küçük ad, altta durum sözcüğü; bantlar kıl çizgiyle ayrılır. Hap etiketi KULLANILMAZ.
  `onClick` verilirse bandın tamamı düğmedir ve sağında oklu hedef metni durur.
- **`DurumHucre`**: bileşen / boyut hükmü ızgarası (`plat-hucreler s3 | s5`): ad (mikro etiket), durum sözcüğü (sözlükten), gerekçe.
- **`Olcut`** (`ortak.tsx`): eski ölçüt kartının girdileriyle `OzetOlcut` çizer; `ton="uyari"` 3 px dikkat çizgisidir (dolgu ve renkli sayı yok).
- **`Hata` / `Bildirim`**: kutusuz not satırı, solda 2 px çizgi, `role="alert"` / `role="status"`. **`GeriBag`**: detaydan listeye dönüş.
- **`TekSeferlik`**: bir kez gösterilen sır (davet bağlantısı, geçici parola, kurtarma kodları): köşesiz kutu, 1 px güçlü çerçeve, solda 3 px uyarı çizgisi.
- **Ton** uçtan gelen hizmet durumu kodundan sözlük yoluyla türetilir (`yardimci.ts durumTonu`); arayüz hüküm üretmez, bilinmeyen kod nötrdür.
- **Kimlik işareti** kabuğun parçasıdır (`PlatformKabugu.tsx`): mercan üst kural + dolu bant + üst çubuk etiketi; sayfalar ayrıca rozet basmaz.
- **Ne zaman KULLANMA:** müşteri panelinde (oradaki eşleri `Durum`, `OzetBandi`, `AdimHatti`); platformda kipli pencere ya da çekmece açmak için
  (onay ve yeniden doğrulama satır içi paneldir: `Kart className="plat-onay"`).
