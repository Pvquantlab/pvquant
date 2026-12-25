# PVQuant — Claude çalışma kuralları

## Tasarım yığını (Mühür A, 05.10.2026)

Her UI/grafik işinde ÖNCE `pvquant-tasarim` skill'i yüklenir (`.claude/skills/pvquant-tasarim/`)
— jetonlar, mavi=tahmin/amber=gerçekleşen sözleşmesi, grafik karar tablosu, emsaller, QA
betikleri oradadır ve genel skill'lerin stil önerilerini EZER.

Rol ayrımı (çakışma kuralı): palet/font/grafik-türü VERİSİ `ui-ux-pro-max`'ten aranır;
nihai seçim `frontend-design` ilkeleriyle gerekçelendirilir ve `pvquant-tasarim`
jetonlarına bağlanır; üretim sonrası `web-design-guidelines` denetiminden geçer.
İki skill'e birden «stili sen seç» dedirtilmez.

## Rapor dili (Faz 2, 25.12.2026) — müşteri panelinin tasarım sözleşmesi

Müşteri paneli tek jeton katmanından çizilir: `web/src/index.css` ilk iki blok (açık `:root`, koyu `[data-tema="koyu"]`).
Değer tablosu ve gerekçeler: `.claude/skills/pvquant-tasarim/referans/jetonlar.md` «Rapor dili»; bileşen kuralları:
`referans/bilesen-dili.md` «Rapor bileşenleri». Aşağıdaki kurallar testle zorlanır (`web/test/panel/faz2-tasarim-sistemi.test.ts`):

- **Jeton dışı değer yok.** Renk, yazı tipi, punto ve köşe yalnız `var(--…)`. `web/src/ui/` ve yeniden tasarlanan ekran CSS'lerinde
  ham renk, gradyan, cam ve jeton dışı gölge yazılmaz; bu dosyalar jeton TANIMLAMAZ. Yeni ekranın CSS'i testteki `RAPOR_STILLERI`
  listesine eklenir.
- **Yazı tipi IBM Plex Sans** (400 / 500 / 600 / 700), sayılar `tabular-nums`. Dosyalar yalnız `web/src/shell/panelStil.ts` tembel
  parçasında: vitrin, giriş ekranı ve `index.html` Plex Sans yüklemez; Google Fonts yok.
- **Köşe 3 px** (`--r`, `--rk`), durum etiketi 2 px (`--r-etiket`). **12 px altında metin yok.**
- **Mürekkep:** `--metin` / `--ikincil` / `--soluk` her yüzeyde ≥ 4,5 : 1; `--silik` yalnız kart yüzeyinde. Kontrol sınırı ≥ 3 : 1.
- **Bileşenler `web/src/ui/`'den:** `Kart`, `Rozet`, `Dugme`, `Girdi` / `Alan`, `OnayKutusu`, `Tablo`, `Bilgi`, `Acilir`. Ekranın kök
  öğesi `ui` sınıfını taşır; ortak stil `ui/ui.css` panel kabuğuyla iner, ekran kendi CSS'inde yalnız yerleşimini yazar. Eski
  `features/sayfalar/parcalar.tsx` yeniden tasarlanmamış sayfalar içindir: yeni ekran onu değil `src/ui`'yi kullanır.
- **Platform (`/yonetim`), giriş ekranları ve vitrin Faz 2 öncesi değerlerde sabittir** (`index.css` iki `:where()` bloğu). Müşteri
  jetonunun değerini değiştiren iş, eski değeri o bloğa ve testteki tabloya ekler.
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
