// UI01 (24.12.2026) — «Genel bakış» kurumsal hiyerarşi turu: yalnız sunum. Bu dosya turun sözleşmesini kilitler:
// yönetici şeridi tek yüzey ve mevcut uç alanlarından; uydurma grafik yok; yasal/dürüstlük cümleleri yerinde; hiza ve köşe jetondan.
// UI01 v2 (24.12.2026) — mikro ölçekli tipografi, hiyerarşi ve yoğunluk cilası: yedi düzeltme (şerit ↔ kart tekrarı, iki uçlu satır, KGÜP adım şeridi,
// finans satırları, uyarı şeridi, özet kutusu + KGÜP tablosu, üst yoğunluk + iskelet). v1 pinlerinden üçü bilinçli güncellendi; her biri yerinde notlu.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { gucOlcekli, GUC_BUYUK_BIRIM } = await import("../../src/lib/bicim.ts");

const oku = (p: string) => readFileSync(fileURLToPath(new URL("../../src/" + p, import.meta.url)), "utf8");
const gb = oku("features/genel/GenelBakis.tsx"), kgup = oku("features/sayfalar/portfoy/KgupHazirlik.tsx"), kabuk = oku("shell/Kabuk.tsx"), css = oku("index.css");
const blok = css.slice(css.indexOf("UI01 (24.12.2026) Genel bakış"), css.indexOf("/* Mutabakat: yükleme kartında santral/dönem bağlamı"));
// Solargis PDF standardı (26.12.2026) — ekran tek rapor yaprağına taşındı (onaylı prototip v4; 2 × 2 kart ızgarası kalktı). Yerleşim pinleri artık ekranın kendi stil dosyasını
// (features/genel/genelBakis.css → `yer`) ve ortak rapor bileşenlerinin stilini (ui/ui.css → `ui`) korur; `blok` yalnız kabuk hizası kuralları (index.css) için durur.
// İşlev, uç sözleşmesi, Türkçe metin, yasal/dürüstlük ve erişilebilirlik doğrulamaları AYNEN; değişen her görsel pin kanıt/solargis_tam/DEGISEN_DOGRULAMALAR.md'de önce/sonra ile yazılı.
const yorumsuz = (k: string) => k.replace(/\/\*[\s\S]*?\*\//g, "");
const yer = yorumsuz(oku("features/genel/genelBakis.css")), ui = yorumsuz(oku("ui/ui.css"));

test("UI01 kurulu güç: 1.000 kWp ve üstü MWp (sondaki sıfır yok), altı kWp; değer ve birim ayrı", () => {
  assert.equal(GUC_BUYUK_BIRIM, "MWp", "alan DC tepe gücüdür; AC sınırıyla (kW) karışmasın");
  assert.deepEqual(gucOlcekli(200000), ["200", "MWp"]); assert.deepEqual(gucOlcekli(100000), ["100", "MWp"]);
  assert.deepEqual(gucOlcekli(15230), ["15,23", "MWp"]); assert.deepEqual(gucOlcekli(1000), ["1", "MWp"]); assert.deepEqual(gucOlcekli(52500), ["52,5", "MWp"]);
  assert.deepEqual(gucOlcekli(328732), ["328,7", "MWp"], "100 MWp üstünde en çok bir ondalık"); assert.deepEqual(gucOlcekli(1250550), ["1.251", "MWp"], "1.000 MWp üstünde tam sayı (dar kutuda taşmaz)");
  assert.deepEqual(gucOlcekli(999), ["999", "kWp"]); assert.deepEqual(gucOlcekli(2.4), ["2,4", "kWp"], "küçük güçte ondalık korunur (gucTr kuralı)"); assert.deepEqual(gucOlcekli(260), ["260", "kWp"]);
});

test("UI01 yönetici şeridi: dört ölçüt tek yüzeyde, etiketler tek sabitten, değerler /genel-bakis alanlarından", () => {
  assert.match(gb, /const OZET_ETIKET = \["Bugün beklenen", "Yarın programı \(KGÜP\)", "Aylık finansal etki", "Açık riskler"\] as const;/);
  assert.equal((gb.match(/<Olcut etiket=\{OZET_ETIKET\[\d\]\}/g) ?? []).length, 4, "dört ölçüt ortak sabitten"); assert.match(gb, /OZET_ETIKET\.map\(\(e\) =>/, "iskelet aynı etiketlerle");
  assert.match(gb, /<OzetBandi className="gbr-ozet" role="group" aria-label="Özet" key="ozet">/);
  for (const alan of ["enerjiTr(b.beklenen_kwh)", "enerjiTr(ySayi.kwh)", "tlTr(f.son_sonuc.tutar_tl)", "sayiTr(r.adet)"]) assert.ok(gb.includes(alan), `şerit değeri uçtan: ${alan}`);   // YH-032: yarın sayısı program toplamı (yoksa beklenen) — lib/kgupProgram.yarinProgramSayisi
  assert.doesNotMatch(gb, /api\.(?!genelBakis\()[a-zA-Z]+\(/, "sayfa yeni uç çağırmaz (tek uç pini hiz-gezinme testinde)");
  assert.match(yer, /\.ui\.gbr \.gbr-ozet \{ grid-template-columns: repeat\(4, minmax\(0, 1fr\)\); \}/, "dört ölçüt yan yana"); assert.match(ui, /\.ui \.ui-yaprak \{ background: var\(--kart\); border: 1px solid var\(--kenar\); border-radius: var\(--rk\);/, "tek yüzey (rapor yaprağı), köşe jetondan");
  assert.match(ui, /\.ui \.ui-olcut \{[^}]*box-shadow: inset 1px 0 0 var\(--kenar\)/, "hücreler ince ayraçla ayrılır (dört ayrı kart değil)");
  assert.match(ui, /\.ui \.ui-olcut-dg \{[^}]*font-size: var\(--tr-sayi\)/); assert.match(css, /--tr-sayi: 28px;/); assert.match(ui, /\.ui \{[^}]*font-variant-numeric: tabular-nums/, "ana sayı 28 px, tabular");
  assert.match(yer, /@media \(max-width: 1300px\) \{\s*\.ui\.gbr \.gbr-ozet \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}/, "dar ekranda 2×2");
  assert.match(yer, /@media \(max-width: 560px\) \{\s*\.ui\.gbr \.gbr-ozet \{ grid-template-columns: minmax\(0, 1fr\); \}/, "telefonda tek sütun");
  // Solargis PDF standardı (26.12.2026): dikkat ve kritik hücrede 3 px üst durum çizgisi VE aynı hücrede durum sözcüğü (nokta + sözcük; kendi satırını kaplamaz). Kayıt yokken bantta kısa neden
  assert.match(ui, /\.ui \.ui-olcut \{[^}]*border-top: 3px solid transparent/); assert.match(ui, /\.ui \.ui-olcut\.dikkat \{ border-top-color: var\(--uyari-amber\); \}/); assert.match(ui, /\.ui \.ui-olcut\.kritik \{ border-top-color: var\(--kritik\); \}/);
  assert.match(gb, /ton=\{durumTonu\(durum\)\}\s*durum=\{<><Durum durum=\{durum\} etiket=\{durumEtiketi\} \/>\{ek && <>\{"\\u00a0· "\}\{ek\}<\/>\}<\/>\}/, "çizgi ve sözcük aynı durum kodundan; sözcük bağlamla aynı satırda");
  assert.match(gb, /capa=\{!f\.son_sonuc \? "kayıtlı sonuç yok" : f\.hesaplanamiyor \?\? `\$\{donemEtiket\(f\.son_sonuc\.donem_kodu\)\} · tahmini, net`\}/, "kayıt yokken bantta kısa «kayıtlı sonuç yok»; uzun neden yalnız bölümde");
});

test("UI01 dürüstlük: saatlik seri yokken eğri çizilmez; yasal ve yöntem cümleleri yerinde; amber yalnız ölçülen saat", () => {
  assert.doesNotMatch(gb, /<svg|echarts|polyline|<path/i, "uçta saatlik seri yok → gün içi eğri/sparkline yok");
  assert.match(gb, /className="gbr-saat-cubuk" role="img" aria-label=\{`Tahminin kapsadığı \$\{sayiTr\(b\.beklenen_saat\)\} saatin \$\{sayiTr\(b\.gerceklesen_saat\)\} saati ölçüldü`\}/, "saatlik durum saat SAYILARINDAN");
  assert.match(yer, /\.ui\.gbr \.gbr-saat-cubuk > i \{[^}]*background: var\(--chart-actual\)/); assert.match(yer, /\.ui\.gbr \.gbr-saat-tahmin \{ background: var\(--chart-p50-strong\); \}/);
  assert.equal((yer.match(/--chart-actual/g) ?? []).length, 2, "amber yalnız ölçülen saat çubuğu ve göstergesi");
  for (const m of ["<Dipnot>{y.not_}</Dipnot>", "<Dipnot>{r.not_}</Dipnot>", "<Dipnot>{f.not_}</Dipnot>"]) assert.ok(gb.includes(m), `uçtan gelen dipnot aynen yazılır: ${m}`);
  assert.match(gb, /Mutabakat sayfasındaki net yalnız EPİAŞ bildirimiyle karşılaştırılan dengesizlik ve KÜPST kalemlerini kapsar\. İki tutar aynı olmak zorunda değildir\./, "T4 kapsam açıklaması silinmedi (katlandı)");
  // UI01 v2 (bilinçli pin güncellemesi): «Tahmini finansal etki, net» satırı karttan kalktı (tutar şeritte bir kez). «tahmini» niteliği şeritte, «hesaplanamıyor» uyarısı kartta kalır
  assert.match(gb, /`\$\{donemEtiket\(f\.son_sonuc\.donem_kodu\)\} · tahmini, net`/, "şeritte «tahmini, net» niteliği");
  assert.match(gb, /\{f\.hesaplanamiyor && <Satir ad="Tahmini finansal etki" not=\{f\.hesaplanamiyor\} sakin><Durum durum=\{f\.durum\} etiket="Hesaplanamıyor" \/><\/Satir>\}/, "hesaplanamıyorsa durum sütunu bölümde; nokta tonu uçtaki durumdan (uydurma durum yok)");
  assert.match(kgup, /TPYS'ye bildirildiği beyan edilen dosyadır; TEİAŞ teyidi doğrulanmaz\./, "beyan ≠ kabul görünür dipnotta");
});

test("UI01 başlık ve durum dili: tek rozet, tablo ile aynı sözlük; «Ayrıntı» satırı yerine oklu ayak bağlantıları", () => {
  assert.match(kgup, /<Bolum id="gbr-kgup" baslik="Portföy KGÜP durumu"/); assert.doesNotMatch(kgup, /baslik="Yarının üretim programı, KGÜP"/);
  assert.match(gb, /a\.tahmin\.durum === "saglikli" \? "Tahmin hazır" :/, "kart başlığı tablonun «tahmin hazır» sözcüğüyle başlar");
  assert.match(gb, /return `\$\{tahmin\} · \$\{programOzetiEki\(a, eksikler\)\}`;/);   // YH-032: ikinci yarı lib/kgupProgram.programOzetiEki (kural yh-032 testinde)
  assert.match(gb, /sag=\{<Rozet durum=\{y\.durum\} etiket=\{programOzeti\(y, eksikler\) \?\? y\.etiket\} \/>\}/, "yarın kartında tek rozet; renk uçtaki durumdan");
  assert.match(kgup, /<th scope="col">Tahmin \(15:30 öncesi\)<\/th>/, "tabloda «tahmin hazır» sütun adıyla bağlanır");
  assert.doesNotMatch(gb, /<Satir ad="Ayrıntı">/); assert.doesNotMatch(gb, /<Satir ad="(Eksikler|Eylem)"/, "eksik/eylem tek uyarı şeridinde");
  for (const ad of ["Saatlik grafiği aç", "KGÜP dosyasına git", "Finansal etkiyi aç", "Mutabakat"]) assert.ok(gb.includes(`ad="${ad}" git={git} />`), `ayak bağlantısı: ${ad}`);
  // «Portföy» düğmesinin biçimi F2_02 bekçisiyle (f2-02-sayfa-kimligi) ortaktır: veriden gelen kimlik git_ üzerinden, metin yalnız «Portföy»; ok CSS'ten
  assert.match(gb, /<div className="ui-baglar"><button type="button" className="ui-okbag" onClick=\{\(\) => git_\(r\.kiraci!\.baglanti\)\}>Portföy<\/button><\/div>/);
  assert.equal((gb.match(/sayfa=\{[a-z]\.baglanti\}/g) ?? []).length, 3, "veriden gelen üç kart bağlantısı (F2_02 sayımı)");
  assert.match(ui, /\.ui \.ui-okbag::after \{ content: " →"; content: " →" \/ ""; \}/, "ok içerik değil süs"); assert.doesNotMatch(gb, /> →<\/span>/, "düğme metninde ok karakteri yok");
  assert.match(gb, /const ayniRisk = f\.eylem \? r\.liste\.find\(\(x\) => x\.kod === "mutabakat" && x\.ayrinti === f\.eylem\) : undefined;/, "uzlaştırma cümlesi iki kartta yinelenmez");
  assert.equal((gb.match(/<Rozet /g) ?? []).length, 5, "durum etiketi: öncelik satırı + dört bölüm başlığı; satır içi durumlar nokta + sözcük"); assert.equal((gb.match(/<HizmetDurumu /g) ?? []).length, 1, "sayfa durumu: başlığın sağında tek etiket (kabuk başlığı)");
});

test("UI01 hiza ve kabuk: içerik, üst çubuk ve durum şeridi aynı kenarda; «son kontrol» görünürde bir kez; özet kutusu portföy bağlamı", () => {
  assert.match(blok, /\.kabuk > main \{ --ic-kenar: max\(32px, calc\(\(100% - 1840px\) \/ 2 \+ 32px\)\); \}/);
  assert.match(blok, /\.kabuk > main:has\(\.gb\) \{ --ic-kenar: max\(32px, calc\(\(100% - 1440px\) \/ 2\)\); \}/); assert.match(blok, /\.icerik:has\(\.gb\) \{ max-width: 1504px; \}/, "Genel bakış 1440 px içerik");
  assert.match(css, /\.ust \{[^}]*padding: 0 var\(--ic-kenar, 40px\)/); assert.match(css, /\.telemetri \{[^}]*padding: 9px var\(--ic-kenar, 40px\)/);
  assert.match(gb, /<span className="cip" title=\{`son kontrol \$\{saatTr\(o\.zaman\)\}`\}>Seçili santral · \{guc\[0\]\} \{guc\[1\]\}<\/span>/, "sayfa sağ üstü: seçili santral bağlamı; hesap anı ipucunda");
  assert.equal((kabuk.match(/SOZLUK\.sonKontrol/g) ?? []).length, 1, "görünür «son kontrol» yalnız durum şeridinde");
  assert.match(kabuk, /<div className="et">Portföy<\/div><div className="dg">\{sayiTr\(santraller\?\.length \?\? 0\)\} <small>santral<\/small><\/div>/);
  // UI01 v2 (bilinçli pin güncellemesi): oran .9/1.1 → .88/1.12, değer 16 → 15 px, etiket aralığı .08 → .06em. Ölçüldü (yan menü 208 px, kaydırma çubuğuyla): iki etiketin sağ payı
  // eşit (10,3 / 9,5 px), iki değerin sağ payı eşit (20,3 / 20,4 px); «128 santral» (70,8 px) 72 px'lik kutuya hâlâ sığar. Önerilen .78/1.22'de «PORTFÖY» etiketi (61,7 px) 62 px'e dayanıyor, «128 santral» kesiliyordu
  assert.match(css, /\.yan-ozet \{ display: grid; grid-template-columns: minmax\(0, \.88fr\) minmax\(0, 1\.12fr\)/, "özet kutusu: ölçülen dengeli oran");
  assert.match(css, /\.yan-ozet \.dg \{ font-family: var\(--display\); font-size: 15px;/, "değer 15 px"); assert.match(css, /\.yan-ozet \.dg small \{ font-size: 12px;/, "birim 12 px tabanında");
  assert.match(css, /\.yan-ozet \.et \{[^}]*font-size: 12px;[^}]*letter-spacing: \.06em;/, "etiket 12 px, aralık .06em");
  assert.match(kabuk, /santraller\.every\(\(x\) => typeof x\.capacity_kwp === "number"\) \? santraller\.reduce\(\(t, x\) => t \+ \(x\.capacity_kwp \?\? 0\), 0\) : null/, "eksik güç varsa toplam uydurulmaz (tire)");
  assert.match(kabuk, /className="tele-ikincil" title=\{ayrinti \|\| undefined\}>kalibrasyon \{ozet\.son_kalibrasyon\}/, "kalibrasyon kalemleri silinmedi, tek kalemde toplandı");
});

test("UI01 jeton disiplini: blokta ham renk, cam ya da gölge yok; köşe yalnız jeton; 12 px altı metin yok", () => {
  assert.doesNotMatch(yer, /#[0-9a-fA-F]{3,8}\b/, "ham hex yok"); assert.doesNotMatch(yer, /rgba?\(|hsla?\(/, "ham rgb / hsl yok");
  assert.doesNotMatch(yer, /backdrop-filter|box-shadow|linear-gradient|radial-gradient|text-shadow|(^|[\s;{])filter\s*:/, "cam, gölge, geçiş yok");
  const koseler = [...yer.matchAll(/border-radius: ([^;]+);/g)].map((m) => m[1]);
  assert.ok(koseler.length > 0 && koseler.every((k) => ["var(--r)", "var(--rk)", "var(--r-etiket)"].includes(k)), `köşe yalnız jeton (kap 0, kontrol ve etiket 2 px): ${koseler.join(" | ")}`);
  const boyutlar = [...yer.matchAll(/font-size: ([^;]+);/g)].map((m) => m[1]);
  assert.ok(boyutlar.length > 0 && boyutlar.every((b) => /^var\(--tr-[a-z-]+\)$/.test(b)), `yazı boyutu yalnız rapor ölçeği jetonu: ${boyutlar.join(" | ")}`);
  // kapsam: her kural .ui.gbr altında; jeton tanımlanmaz; !important yok; eski gb- sınıfları yeni yerleşimde kullanılmaz
  for (const s of [...yer.matchAll(/(^|[{}])\s*([^{}@]+)\{/g)].map((m) => m[2].trim()).filter(Boolean)) for (const kol of s.split(",")) assert.ok(kol.trim().startsWith(".ui.gbr"), `kapsam dışı seçici «${kol.trim()}»`);
  assert.deepEqual([...yer.matchAll(/(?:^|[;{\s])(--[a-z0-9-]+)\s*:/g)].map((m) => m[1]), [], "jeton tanımlanmaz"); assert.doesNotMatch(yer, /!important/);
  assert.doesNotMatch(gb + kgup + yer, /(?<![a-z0-9-])gb-[a-z]/, "eski gb- sınıfları yok");
  const kucuk = new Set(boyutlar.map((b) => b.slice(4, -1)));
  for (const j of kucuk) { const m = new RegExp(`${j}: ([0-9.]+)px`).exec(css); assert.ok(m && Number(m[1]) >= 12, `${j} ≥ 12 px`); }
});

// ---------------------------------------------------------------- UI01 v2 — yedi mikro düzeltme
test("UI01 v2 (1) şerit ↔ kart tekrarı yok: üç değer yalnız şeritte; kalkan satırların notu kart alt başlığında (sıfır veri kaybı)", () => {
  assert.doesNotMatch(gb, /<Satir ad="(Beklenen üretim|Yarın beklenen|Tahmini finansal etki, net)"/, "tekrar eden ilk satırlar karttan kalktı");
  for (const alan of ["enerjiTr(b.beklenen_kwh)", "enerjiTr(ySayi.kwh)", "tlTr(f.son_sonuc.tutar_tl)"]) assert.equal(gb.split(alan).length - 1, 1, `değer sayfada bir kez (şeritte): ${alan}`);
  // neden / kapsam uyarısı şeridin hücresinde (v1 ile aynı ifade): değer yokken tire + neden
  assert.match(gb, /capa=\{bKapsam \?\? \(b\.beklenen_kwh == null \? b\.neden : `bugün · son tahmin, \$\{sayiTr\(b\.beklenen_saat\)\} saat`\)\}/);
  assert.match(gb, /: yKapsam \?\? \(y\.beklenen_kwh == null \? "son tahmin yarını kapsamıyor" : `\$\{gunTr\(y\.donem\)\} · yarın beklenen`\)\}/);   // YH-032: program toplamı yoksa eski çapa aynen
  // kalkan satırların notu: «son tahmin (P50), N saat» iki kartın alt başlığında; kapsam notu varsa şerit zaten onu yazar
  assert.match(gb, /const tahminNiteligi = \(saat: number\) => `son tahmin \(P50\), \$\{sayiTr\(saat\)\} saat`;/);
  assert.match(gb, /baslik=\{KART_BASLIKLARI\[0\]\} alt=\{kalemler\(gunTr\(b\.donem\), b\.beklenen_kwh != null && !bKapsam && tahminNiteligi\(b\.beklenen_saat\)\)\}/);
  assert.match(gb, /baslik=\{KART_BASLIKLARI\[1\]\} alt=\{kalemler\(gunTr\(y\.donem\), y\.beklenen_kwh != null && !yKapsam && tahminNiteligi\(y\.beklenen_saat\)\)\}/);
  // finans: hesap durumu + nitelik + hesap anı alt başlıkta tek satır; hesaplanamıyorsa yalnız dönem
  assert.match(gb, /const finansAlt = !fs \? "kayıtlı sonuç yok" : f\.hesaplanamiyor \? `son kayıtlı dönem: \$\{donemEtiket\(fs\.donem_kodu\)\}`/);
  assert.match(gb, /: kalemler\(donemEtiket\(fs\.donem_kodu\), \[fs\.hesap_durumu \? HESAP_DURUMU\[fs\.hesap_durumu\]\?\.etiket \?\? fs\.hesap_durumu : null, fs\.nitelik_ad\]\.filter\(Boolean\)\.join\(", "\), saatTr\(fs\.hesap_zamani\)\);/);
  assert.match(gb, /baslik=\{KART_BASLIKLARI\[3\]\} alt=\{finansAlt\}/);
  // kalem dizisi: kalem ortasından bölünmez, ayraç satır başına düşmez (yetim sözcük kalmaz)
  assert.match(gb, /const kalemler = \(\.\.\.k: \(string \| null \| false \| undefined\)\[\]\) => k\.filter\(\(x\): x is string => !!x\)\.map\(bolunmez\)\.join\("\\u00a0· "\);/);
});

test("UI01 v2 (2) ad–değer hücresi: ad, değer, hemen altında tek not, sağ sütunda durum; ≤560 px'te alt alta", () => {
  assert.match(gb, /return <div><dt>\{ad\}<\/dt><dd className=\{sakin \? "gbr-deger sakin" : "gbr-deger"\}>\{children\}<\/dd>\{n && <dd className="gbr-not">\{n\}<\/dd>\}\{alt && <dd className="gbr-alt">\{alt\}<\/dd>\}<\/div>;/, "okuma sırası ad → değer → not → ek satır (kırılım, durum)");
  assert.match(yer, /\.ui\.gbr \.gbr-meta > div \{ display: grid; grid-template-columns: 112px minmax\(0, 1fr\) max-content; grid-template-rows: auto auto;[^}]*align-items: center;/, "ad sabit sütunda, değer sütunu esner, durum sütunu içeriği kadar: orta koridor yok");
  assert.match(yer, /\.ui\.gbr \.gbr-meta \.gbr-alt \{ grid-column: 3; grid-row: 1 \/ span 2; \}/, "durum satırın sağ ucunda");
  assert.match(yer, /\.ui\.gbr \.gbr-meta \.gbr-not \{ grid-column: 2; grid-row: 2; align-self: start; \}/, "not değerin hemen altında");
  assert.match(yer, /@media \(max-width: 560px\) \{[^@]*\.ui\.gbr \.gbr-meta > div \{ grid-template-columns: 96px minmax\(0, 1fr\); grid-template-rows: auto auto auto;[^}]*\}[^@]*\.ui\.gbr \.gbr-meta \.gbr-alt \{ grid-column: 2; grid-row: 3; \}/, "dar ekranda durum değerin altına iner, taşma yok");
  assert.doesNotMatch(css, /\.kunye > div \{ display: grid; grid-template-columns: minmax\(0, 1fr\)/, "ortak .kunye kuralı değişmedi (yalnız .gb kapsamı)");
  // değer + durum: durum satırın sağ sütununda (durumlar sağ kenarda tek sütun); eski yan yana çift kalktı
  assert.match(gb, /<Satir ad="Tahmin yayını" [^>]*alt=\{<Durum durum=\{b\.tahmin\.durum\} \/>\}>/); assert.match(gb, /<Satir ad="Son ölçüm" [^>]*alt=\{<Durum durum=\{b\.olcum\.durum\} \/>\}>/);
  assert.doesNotMatch(gb + blok, /gb-ikili/, "değer + durum yan yana çifti kalktı");
});

test("UI01 v2 (3) KGÜP adım hattı: dört adım yatay, durum renginde nokta + sözcük, adımlar arasında 1 px ince çizgi; adım verisi uçtan", () => {
  assert.match(gb, /const ADIM_AD: Record<string, string> = \{ tahmin: "Tahmin", hazirlik: "Program dosyası", bildirim: "Bildirim beyanı", kabul: "TEİAŞ teyidi" \};/);
  assert.match(gb, /\{y\.program\.durum !== "uygulanmiyor" && y\.program\.adimlar\s*\? <AdimHatti className="gbr-hat" adimlar=/, "adım varsa adım hattı; yoksa ad–değer sütunları");
  assert.match(gb, /durum: <Durum durum=\{a\.durum\} etiket=\{a\.etiket\} \/>/); assert.match(gb, /return <DurumNoktasi ton=\{durumTonu\(durum\)\}>\{etiket \?\? hizmetDurumu\(durum\)\.etiket\}<\/DurumNoktasi>;/, "nokta tonu uçtaki durumdan (durum sözlüğü); durum sözcüğü her zaman yazılır (renk tek sinyal değil)");
  assert.match(gb, /ad: <span className="gbr-adim-ad"><span className="gbr-adim-no" aria-hidden="true">\{i \+ 1\}<\/span>\{ADIM_AD\[k\] \?\? k\}<\/span>/); assert.match(gb, /not: n\.length > 0 && n\.map\(\(x\) => <span key=\{x\} className="gbr-satir">\{x\}<\/span>\)/, "adım adı ve kısa teknik notlar");
  assert.match(gb, /k === "bildirim" && a\.en_yeni_kayit \? `müşteri dosyası · \$\{saatTr\(a\.en_yeni_kayit\)\}` : k === "kabul" \? null : a\.neden, k === "bildirim" && bildirimSaatiNotuGerekli\(a, pen\) \? penNot : null/, "adım notu v1 ile aynı kaynaklardan (YH-032: saat geçmiş ve beyan yoksa saat notu yinelenmez)");
  assert.match(gb, /<Satir ad="Program bildirimi" not=\{y\.program\.neden\} sakin><Durum durum="uygulanmiyor" etiket="Uygulanmıyor" \/><\/Satir>/); assert.match(gb, /<Satir ad="Program bildirimi" not=\{y\.program\.neden\} sakin><Durum durum=\{y\.program\.durum\} etiket=\{y\.program\.etiket\} \/><\/Satir>/);
  assert.match(ui, /\.ui \.ui-hat-adim \{[^}]*border-left: 1px solid var\(--kenar-hafif\); \}/, "adımları ayıran 1 px ince çizgi");
  for (const [ton, jeton] of [["ok", "--basari-metin"], ["dikkat", "--uyari-amber"], ["kritik", "--kritik"]]) assert.ok(ui.includes(`.ui .ui-nokta.${ton} > i { background: var(${jeton}); }`), `nokta rengi jetondan: ${ton}`);
  assert.match(ui, /\.ui \.ui-nokta > i \{[^}]*border-radius: 50%;[^}]*background: var\(--soluk\); \}/); assert.match(ui, /\.ui \.ui-nokta\.notr > i \{ background: none; box-shadow: inset 0 0 0 2px var\(--soluk\); \}/, "bekleyen adım içi boş halka (biçim de ayırır)");
  assert.match(ui, /\.ui \.ui-hat \{[^}]*display: grid; grid-auto-flow: column; grid-auto-columns: minmax\(0, 1fr\); \}/, "dört adım yatay, eş sütunlarda"); assert.match(yer, /\.ui\.gbr \.gbr-hat \.ui-hat-ad > span:first-child \{ flex: 1 0 100%; \}/, "ad kendi satırında, durum hemen altında (dört sütunda yan yana sığmaz)");
  assert.doesNotMatch(ui + yer, /\.(ui|gbr)-hat[^{]*\{[^}]*max-height/, "adım boyuna üst sınır yok (uzun not taşmasın)");
});

test("UI01 v2 (4) finans sütunları: EPİAŞ net tutar, altında belge satırı, kırılım + durum; senaryoda ortanca niteliği tutarın hemen altında", () => {
  assert.match(gb, /<Satir ad="EPİAŞ bildirimi" not=\{f\.epias \? kalemler\(`\$\{f\.epias\.surum_etiket\}, \$\{donemEtiket\(f\.epias\.donem\)\}`, "resmî belge", `\$\{sayiTr\(f\.epias\.kalem\)\} kalem`\) : "bu santral için yüklenmiş bildirim yok"\}/, "«resmî belge» niteliği korunur");
  assert.match(gb, /alt=\{f\.epias && <><span>\{kalemler\(`alacak \$\{tlTr\(f\.epias\.alacak_tl\)\}`, `borç \$\{tlTr\(f\.epias\.borc_tl\)\}`\)\}<\/span>\{f\.epias\.resmi_durum === "dogrulanmadi" && <Durum durum="dogrulanamadi" etiket="uzlaştırma doğrulanmadı" \/>\}<\/>\}>/);
  assert.match(gb, /\{birimli\(f\.epias \? tlTr\(f\.epias\.net_tl\) : "—"\)\}<\/Satir>/, "bildirim yoksa tire (sıfır uydurulmaz)");
  assert.match(gb, /<Satir ad="Önümüzdeki günler \(senaryo\)" not="orta senaryo \(ortanca\)" alt=\{kalemler\(`temkinli \$\{tlTr\(f\.son_sonuc\.maruziyet\.aralik_tl\.p25\)\}`, `iyimser \$\{tlTr\(f\.son_sonuc\.maruziyet\.aralik_tl\.p75\)\}`,/);
  assert.match(gb, /\{birimli\(tlTr\(f\.son_sonuc\.maruziyet\.aralik_tl\.p50\)\)\}<\/Satir>/);
  assert.match(yer, /\.ui\.gbr \.gbr-alt \{ display: grid; justify-items: start; gap: 1px; \}/, "kırılım ve durum alt alta"); assert.match(yer, /\.ui\.gbr \.gbr-sutunlar \{[^}]*display: grid; grid-auto-flow: column; grid-auto-columns: minmax\(0, 1fr\); \}/, "çok sütunlu bant: sütunlar yalnız verisi olan kalemler");
});

test("UI01 v2 (5) eylem satırı: metin tam genişlikte; düğmeler sığarsa aynı satırda, sığmazsa metnin altında; dolgu ve kutu yok", () => {
  assert.match(yer, /\.ui\.gbr \.gbr-eylem-ic > span:first-child \{ flex: 0 1 auto; min-width: 0; text-wrap: pretty; \}/, "metnin esas boyu kendi tek satırı; sararsa yetim sözcük kalmaz");
  assert.match(yer, /\.ui\.gbr \.gbr-dugmeler \{ display: flex; flex: 0 0 auto; gap: 6px; \}/, "düğmeler daralmaz, bölünmez");
  assert.match(yer, /\.ui\.gbr \.gbr-eylem-ic \{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;/);
  assert.doesNotMatch(yer, /\.gbr-eylem-ic > span:first-child \{ flex: 1 1 /, "metni daraltıp son sözcüğü alt satıra düşüren kural yok");
  assert.match(yer, /\.ui\.gbr \.gbr-not, \.ui\.gbr \.gbr-alt \{[^}]*text-wrap: pretty; \}/);
  assert.match(yer, /\.ui\.gbr \.gbr-eylem-ic \{[^}]*border-left: 2px solid var\(--uyari-amber\);/, "vurgu 2 px sol çizgi"); assert.doesNotMatch(yer, /\.gbr-eylem[a-z-]*[^{]*\{[^}]*background/, "eylem satırı dolgu taşımaz (renkli uyarı kutusu yok)");
});

test("UI01 v2 (6) Portföy KGÜP durumu tablosu: sabit oranlı sütunlar, son sütun sağa yaslı, satır üstünde ince vurgu", () => {
  assert.match(yer, /\.ui\.gbr \.gbr-kgup \{ table-layout: fixed; \}/, "sütun oranları sabit"); assert.match(kgup, /<Tablo className="gbr-kgup">/, "ortak tablo: yalnız yatay kural, gri başlık satırı");
  assert.ok(yer.includes(".ui.gbr .gbr-kgup thead th:nth-child(1) { width: 24%; } .ui.gbr .gbr-kgup thead th:nth-child(2) { width: 38%; } .ui.gbr .gbr-kgup thead th:nth-child(3) { width: 20%; } .ui.gbr .gbr-kgup thead th:nth-child(4) { width: 18%; }"), "sütun oranları %24 / %38 / %20 / %18");
  assert.match(kgup, /<th scope="col" className="sayi">Bildirim süresi<\/th>/); assert.match(kgup, /className=\{pr\.yukumlu \? "sayi" : "sayi gbr-kgup-bos"\}/); assert.match(ui, /\.ui \.ui-tablo th\.sayi, \.ui \.ui-tablo td\.sayi \{ text-align: right; \}/, "son sütun sağa yaslı");
  assert.match(yer, /@media \(hover: hover\) \{ \.ui\.gbr \.gbr-kgup tbody tr:hover > \* \{ background: var\(--dolgu-hafif\); \} \}/, "vurgu yalnız imleçli aygıtta");
  assert.match(yer, /@media \(max-width: 760px\) \{[^@]*\.ui\.gbr \.gbr-kgup tbody th, \.ui\.gbr \.gbr-kgup td, \.ui\.gbr \.gbr-kgup td\.sayi \{ padding: 2px 0; border-bottom: 0; text-align: left; \}/, "yığılmış görünümde hiza sıfırlanır");
  assert.equal((kgup.match(/<th scope="col"/g) ?? []).length, 4, "dört sütun (oranlar dört sütuna göre)");
});

test("UI01 v2 (7) üst yoğunluk ve iskelet: başlık → şerit 12 px (yalnız bu sayfa); iskelet gerçek satır yapısıyla aynı bileşen ve sınıflardan", () => {
  assert.match(blok, /\.sayfa-bas:has\(\+ \.gb\) \{ margin-bottom: 12px; \}/, "yalnız Genel bakış'ta"); assert.match(css, /\.sayfa-bas \{[^}]*margin-bottom: 18px; \}/, "ortak kural değişmedi");
  assert.match(ui, /\.ui \.ui-olcut \{[^}]*padding: 14px 20px 16px;/); assert.match(ui, /\.ui \.ui-bolum \+ \.ui-bolum, \.ui \.ui-ozet \+ \.ui-bolum \{ border-top: 1px solid var\(--kenar\); \}/, "bant ile ilk bölüm aynı yaprakta: arada boşluk yok, ince çizgi");
  assert.match(gb, /\["Bugüne kadar gerçekleşen", "Sapma", "Tahmin yayını", "Son ölçüm"\]/); assert.match(gb, /\["EPİAŞ bildirimi", null\]/);
  assert.match(gb, /const ISKELET_ALT: readonly \(readonly number\[\]\)\[\] = \[\[0, 0, 1, 1\], \[\], \[\], \[2, 1\]\];/, "değer altı satır sayısı gerçek satırlarla aynı");
  assert.match(gb, /\{ISKELET_SATIR\[k\]\.map\(\(e, i\) => \(\s*<Satir key=\{e \?\? i\} ad=\{e \?\? CUBUK\(148\)\}/, "iskelet satırı gerçek Satir bileşeninden");
  assert.match(gb, /<div aria-hidden="true"><AdimHatti className="gbr-hat" adimlar=\{ISKELET_SATIR\[1\]\.map\(/, "iskelette adım hattı aynı bileşen ve sınıftan"); assert.match(gb, /<div className="gbr-saat" aria-hidden="true"><div className="gbr-saat-bas">Saatlik durum<\/div>/);
  assert.match(gb, /<Bolum id=\{BOLUM_KIMLIK\[k\]\} baslik=\{KART_BASLIKLARI\[k\]\} alt=\{CUBUK\(230\)\} sag=\{ROZET_ISK\}/, "başlığın yanındaki açıklama ve durum etiketi iskelette de yer tutar; bölüm kimliği gerçek bölümle aynı sabitten");
  assert.match(yer, /\.ui\.gbr \.gbr-isk \{ display: inline-block; height: 12px; max-width: 100%; border-radius: var\(--r-etiket\); background: var\(--dolgu\); vertical-align: middle; \}/, "çubuk satır içi: satır boyu yazının satır yüksekliğinden gelir (bant değer satırı iskelette de 33,6 px; ölçüldü)");
  assert.match(gb, /sag=\{<span className="dugme-sira" aria-hidden="true">\{\[120, 180\]\.map\(\(g\) => <span key=\{g\} className="iskelet-alan iskelet-cubuk rozet-bicimi" style=\{\{ width: g, height: 22\.6 \}\} \/>\)\}<\/span>\}>/, "başlık rozeti + çip iskelette de yer tutar (dar ekranda alt satır; ölçüldü: 22,6 px)");
  assert.match(yer, /\.ui\.gbr \.gbr-saat-cubuk\.gbr-isk \{ display: block; height: 6px; background: var\(--dolgu\); \}/, "iskelet veri rengi taşımaz");
});

// ---------------------------------------------------------------- Solargis PDF standardı (26.12.2026) — rapor yaprağı (onaylı prototip v4)
test("Solargis PDF standardı Genel bakış: tek rapor yaprağı, bölüm sırası, yatay kurallı tablolar, kutusuz notlar, sunucu sözleşmesi", () => {
  // 1) 2 × 2 kart ızgarası yok; kök rapor yüzeyi (`gb` yalnız kabuk hizasının kancası); bölümler tek yaprakta ve sabit sırada
  assert.match(gb, /<div className="ui gbr gb" key="gb">/); assert.doesNotMatch(gb, /ızgara-genel|<Kart[ >]/, "kart ızgarası ve kart bileşeni yok");
  const sira = ["<RaporYapragi key=\"yaprak\">", "<OzetBandi className=\"gbr-ozet\" role=\"group\"", "<Bolum id={BOLUM_KIMLIK[0]}", "<Bolum id={BOLUM_KIMLIK[1]}", "<Bolum id={BOLUM_KIMLIK[2]}", "<Bolum id={BOLUM_KIMLIK[3]}", "<KgupHazirlik />"].map((p) => gb.indexOf(p));
  assert.ok(sira.every((i, n) => i >= 0 && (n === 0 || i > sira[n - 1])), `sıra: özet bandı → Bugün → Yarın → Açık riskler → Aylık finansal özet → Portföy KGÜP durumu (${sira.join(", ")})`);
  assert.match(gb, /<KgupHazirlik \/>\s*<\/RaporYapragi>/, "Portföy KGÜP durumu yaprağın son bölümü"); assert.match(gb, /const BOLUM_KIMLIK = \["gbr-bugun", "gbr-yarin", "gbr-risk", "gbr-finans"\] as const;/);
  // 3) bölüm: numarasız tipografik başlık, sağda durum; içerik güçlü üst kuralla başlar
  assert.match(ui, /\.ui \.ui-bolum-govde \{ border-top: 1px solid var\(--kenar-guclu\);/); assert.doesNotMatch(gb, /<Bolum[^>]*\bno=/, "bölüm numarası yok");
  // 5) Açık riskler: ortak tablo, zaman damgası sağa yaslı; satır içi durum nokta + sözcük; zaman yoksa tire
  assert.match(gb, /<Tablo className="gbr-risk-tablo">\s*<thead><tr><th scope="col">Durum<\/th><th scope="col">Risk<\/th><th scope="col" className="sayi">Zaman damgası<\/th><\/tr><\/thead>/);
  assert.match(gb, /<tr key=\{`\$\{x\.kod\}-\$\{i\}`\}><td><Durum durum=\{x\.durum\} \/><\/td>/); assert.match(gb, /\{x\.zaman \? bolunmez\(saatTr\(x\.zaman\)\) : "—"\}<\/td>/);
  assert.match(ui, /\.ui \.ui-tablo th \{[^}]*background: var\(--tablo-bas\);/, "gri başlık satırı"); assert.doesNotMatch(yer, /\.gbr-(risk-tablo|kgup)[^{]*\{[^}]*border-(left|right):/, "tablolarda dikey çizgi yok");
  // 6) notlar kutusuz: dipnot solda, oklu bağlantılar sağda; eylem satırı bandın hemen altında (T4 yönlendirmesi aynen)
  assert.match(gb, /ayak=\{<><Dipnot>\{y\.not_\}<\/Dipnot><div className="ui-baglar"><OkBag sayfa=\{y\.baglanti\} ad="KGÜP dosyasına git" git=\{git\} \/><\/div><\/>\}/);
  assert.match(ui, /\.ui \.ui-bolum-ayak \{[^}]*justify-content: space-between;/); assert.match(ui, /\.ui \.ui-baglar \{[^}]*margin-left: auto; \}/);
  assert.match(kgup, /<Dipnot>EPİAŞ bildirim süresi 14:00–15:30; program, 15:30 kesiminden önce verilmiş son tahminden üretilir\.<\/Dipnot>/);
  assert.match(gb, /<\/div>\s*\{b\.eylem && <Eylem dugmeler=\{b\.olcum\.durum !== "saglikli" && <><Ayrinti sayfa="veri" ad="Veri yükleme" git=\{git\} \/><Ayrinti sayfa="santralim" ad="Santral ayarları" git=\{git\} \/><\/>\}><b>Eylem:<\/b> \{b\.eylem\}<\/Eylem>\}/);
  // 7) sunucu sözleşmesi: EPİAŞ durumu yalnız «doğrulanmadı» iken yazılır; «doğrulandı» iddiası hiçbir yerde yok
  assert.doesNotMatch(gb + kgup, /uzlaştırma doğrulandı/);
});
