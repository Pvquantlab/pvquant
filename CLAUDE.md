# PVQuant — Claude çalışma kuralları

## Tasarım yığını (Mühür A, 05.10.2026)

Her UI/grafik işinde ÖNCE `pvquant-tasarim` skill'i yüklenir (`.claude/skills/pvquant-tasarim/`)
— jetonlar, mavi=tahmin/amber=gerçekleşen sözleşmesi, grafik karar tablosu, emsaller, QA
betikleri oradadır ve genel skill'lerin stil önerilerini EZER.

Rol ayrımı (çakışma kuralı): palet/font/grafik-türü VERİSİ `ui-ux-pro-max`'ten aranır;
nihai seçim `frontend-design` ilkeleriyle gerekçelendirilir ve `pvquant-tasarim`
jetonlarına bağlanır; üretim sonrası `web-design-guidelines` denetiminden geçer.
İki skill'e birden «stili sen seç» dedirtilmez.

## Rapor dili — Solargis PDF standardı (26.12.2026) — müşteri panelinin ve platformun tasarım sözleşmesi

Ürün sahibi kararı: müşteri panelinin TAMAMI (kabuk + 18 sayfa + grafikler) Masaüstündeki üç Solargis Evaluate PDF'inin yazı tipi, palet,
tablo ve grafik diliyle çizilir. Değerler tahmin değil ÖLÇÜMDÜR: `.claude/skills/pvquant-tasarim/referans/solargis-pdf.md` (adli çıkarım).
Yalnız tasarım dili alınır; Solargis logosu, adı ve metni panele taşınmaz. Faz 2'nin (25.12.2026) jeton katmanı bu standardın tabanıdır.
Aynı karar 26.12.2026'da **platform yönetim uygulamasına** (`/yonetim`: kabuk + on sayfa + detay görünümleri) genişletildi: platform kabuğu
müşteri paneliyle AYNI jetonları ve AYNI rapor katmanını okur (aşağıda «Platform»).

Panel kabuğu (müşteri ve platform) tek jeton katmanından çizilir: `web/src/index.css` ilk iki blok (açık `:root`, koyu `[data-tema="koyu"]`).
Değer tablosu ve gerekçeler: `referans/jetonlar.md` «Rapor dili» ve «Solargis PDF standardı»; bileşen kuralları: `referans/bilesen-dili.md`
«Rapor bileşenleri»; grafik dili: `referans/grafik-tema.md` «Solargis grafik dili». Aşağıdaki kurallar testle zorlanır
(`web/test/panel/faz2-tasarim-sistemi.test.ts`, `web/test/panel/solargis-pdf-standardi.test.ts`, `web/test/panel/platform-solargis.test.ts`):

- **Jeton dışı değer yok.** Renk, yazı tipi, punto ve köşe yalnız `var(--…)`. `web/src/ui/`, `web/src/shell/rapor.css` ve ekran CSS'lerinde
  ham renk, gradyan, cam ve gölge yazılmaz; bu dosyalar jeton TANIMLAMAZ. Yeni ekranın CSS'i testteki `RAPOR_STILLERI` listesine eklenir.
- **Yazı tipi IBM Plex Sans** (400 / 500 / 600 / 700; PDF'te gömülü aile), sayılar `tabular-nums`. Dosyalar yalnız `web/src/shell/panelStil.ts`
  tembel parçasında: vitrin, giriş ekranı ve `index.html` Plex Sans yüklemez; Google Fonts yok. Platform kabuğu aynı parçayı oturum açıldıktan
  SONRA ister (`web/src/features/yonetim/platformStil.ts`); platform giriş kapısı yüklemez.
- **Köşe 0 / 2 px:** kap (kart, rapor yaprağı, tablo, menü, pencere) `--rk` 0; kontrol (düğme, girdi, parçalı seçim) `--r` 2; durum etiketi
  `--r-etiket` 2. Gerçek daire (nokta, avatar) dışında 2 px üstü köşe yok. **Gölge yok** (`--golge-*` = `none`); yükseltilmiş yüzeyi 1 px
  güçlü çerçeve ayırır. **12 px altında metin yok.**
- **Tek tip ölçeği** (PDF pt × 1,556, taban 12 px): sayfa başlığı 22 · bölüm ve kart başlığı 17 · gövde 14 · ikincil 13 · tablo 12,5 ·
  mikro etiket 12 · özet sayısı 28. Eski `--t-*` adları aynı değerleri taşır; ayrı «taşınmamış sayfa» ölçeği kalmadı.
- **Mürekkep:** `--metin` / `--ikincil` / `--soluk` her yüzeyde ≥ 4,5 : 1; `--silik` yalnız kart yüzeyinde. Kontrol sınırı ≥ 3 : 1.
- **Tablo:** yalnız yatay 1 px kural (`--kenar-guclu`), gri başlık satırı (`--tablo-bas`), sayılar sağa hizalı ve `tabular-nums`; tablo etiketi
  üstte («Tablo 2.1 Başlık»), not altta kutusuz (`Dipnot`). Parametre tablosu (ad · değer) `ParametreTablosu`.
- **Grafik:** yalnız yatay kıl ızgara (`--chart-grid`), koyu taban çizgisi (`--chart-baseline`), düz köşesiz çubuk, altta ortalı lejant, gölgesiz
  köşesiz ipucu kutusu. Seri paleti PDF'ten: tahmin = GHI mavisi, gerçekleşen = amber, uzun dönem beklenen üretim = PVOUT mercanı, belirsizlik
  bandı = soğuk gri. «Mavi = tahmin, amber = yalnız gerçekleşen» sözleşmesi aynen geçerli.
- **Yerel `select` yok (26.12.2026):** her açılır liste `Secici` (müşteri kabuğu ve platform dâhil; vitrin / giriş hariç); açılır menü ve paneller düz, 1 px kenar, 2 px köşe, gölgesiz. Uzun tablolar `tablo-sabit` kabında sabit başlıkla; veri tablosu başlığı `--tablo-bas` dolgulu, `--kenar-guclu` üst/alt kurallı (`web/test/panel/secici.test.ts`, `denetim-kaydi.test.ts`, `platform-solargis.test.ts`).
- **Bileşenler `web/src/ui/`'den:** `Kart`, `Rozet`, `Dugme`, `Girdi` / `Alan`, `OnayKutusu`, `Tablo`, `Bilgi`, `Acilir` ve rapor yapısı için
  `RaporYapragi`, `Bolum`, `Dipnot`, `OkBaglanti`, `OzetBandi`, `OzetOlcut`, `Durum`, `AdimHatti`, `ParametreTablosu`. Ekranın kök öğesi `ui`
  sınıfını taşır; ortak stil `ui/ui.css` panel kabuğuyla iner, ekran kendi CSS'inde yalnız yerleşimini yazar. Eski
  `features/sayfalar/parcalar.tsx` sınıfları (`.kart`, `.kpi`, `table.veri`, `.rozet`, `.dugme` …) panel kabuğunda (müşteri ve platform)
  `shell/rapor.css` katmanıyla aynı rapor diline çevrilir; yeni ekran `src/ui`'yi kullanır.
- **Giriş ekranları ve vitrin Faz 2 öncesi değerlerde sabittir** (`index.css` iki `:where(:has(.giris), :has(.vt))` bloğu; `rapor.css`
  kuralları `:where(.kabuk)` kapsamındadır: giriş ve vitrin kabuğun dışında kalır). Giriş ekranları: müşteri girişi, parola yenileme, platform
  giriş kapısı ve zorunlu iki adım kurulumu (`.giris`). Panel jetonunun değerini değiştiren iş, eski değeri o bloğa ve testteki tabloya ekler.
- **Platform (`/yonetim`, 26.12.2026):** kabuk ve on sayfa bu standarttadır. Platforma özgü yerleşim ve parçalar
  `web/src/features/yonetim/platform.css` dosyasındadır (her kural `:root[data-yuz="platform"] .kabuk` altında; jeton tanımlamaz; testteki
  `RAPOR_STILLERI` listesinde). `index.css`'te platforma özgü kalan her kural giriş kapısına kapsamlıdır (`:has(.giris)`).
  Kimlik işareti zorunludur ve iki temada görünür: pencerenin tepesinde 3 px mercan kural, yan menüde dolu «PLATFORM · PVQuant personeli»
  bandı, üst çubukta aynı etiket (yanlış pencerede işlem riski). Durum şeritleri `DurumBandi` / `BantHucre` (solda 2 px anlam çizgisi, hap
  yok), bileşen ve boyut hükümleri `DurumHucre`, ad–değer listeleri `ParametreTablosu`, Genel bakış `RaporYapragi` + `OzetBandi`; sayı sütunu
  `.sayi` ile sağa. Denetim izi müşteri «Denetim kaydı» ile aynı tablo dilindedir (`lib/denetimOzet.ts`). Platformda grafik ve kipli pencere
  yoktur; grafik eklenirse yalnız `grafik/rapor.ts` kurucusuyla çizilir. Bekçi: `web/test/panel/platform-solargis.test.ts`.
- **Türkçe arayüz dili:** görünür metinde iç terim yok (`web/test/panel/dil.test.ts` sözlüğü: «künye» yerine «santral bilgileri»,
  «zarf» yerine «aralık» …). Yeni her bileşen ve ekran dosyası o testin dosya listesine eklenir. Tarih `gg.aa.yyyy`, sayı Türkçe
  biçimde, birim ayrı ve soluk; etiket içine cümle yazılmaz; tire yalnız değer yerinde.

### Ekran yeniden tasarımında iki zorunlu adım

1. **Prototipten ÖNCE bir dakikalık envanter.** Ekranın bugünkü bileşenleri (`src/ui`, `parcalar.tsx`, ekranın kendi dosyaları) ve o
   ekranı sabitleyen testler (`grep -rl "<EkranDosyası>" web/test`) listelenir. Var olan bileşen yeniden yazılmaz; canlıdaki hiçbir
   işlev, ipucu (`title`) ya da doğrulama prototipte düşmez.
2. **Mühürden ÖNCE dört görünüm.** Prototip hem **boş** (veri yok, yükleniyor, hata) hem **dolu** veriyle, hem **Açık** hem **Koyu**
   temada gözle doğrulanır. Dolu veride: aynı bilgi iki yerde gösterilmez, sütunlar arasında boşluk kalmaz, sayılar ondalıktan hizalanır.

## Dürüstlük anayasası (testle zorlanır)

Sayı uydurulmaz; logo duvarı/müşteri alıntısı/yıldız yok; görünür yüzeyde yöntem/kaynak adı
yok; amber YALNIZ gerçekleşen üretim; eylem rengi yalnız düğme/bağlantı/odak; vitrin formu
gerçek gönderilmez. Ayrıntı: `.claude/skills/pvquant-tasarim/referans/anti-slop.md`.

## Mühür ritüeli (özet)

Uygulama → python `.venv/bin/python3 -m pytest` (RLS için `docker compose up -d db`) →
web `npm test` / `npx tsc --noEmit` / `npm run build` / `npx oxlint src/features/...`
(AYRI çıkış kodları; `grep -c` zincir kırar) → CDP doğrulama (`tarama.mjs`) → önizleme →
AÇIK kullanıcı onayı → Türkçe NE/NEDEN/KANIT commit (`git add -A` YASAK) → push → CI
TARAYICIDAN izlenir (anonim API kota yakar) → sunucu
`ssh root@178.18.206.235 "cd /opt/pvquant && git pull && docker compose build web && docker compose up -d"`
→ canlı CDP doğrulama → defter + bellek. Workflow YAML düzenlenirse `yaml.safe_load` kapısı.
