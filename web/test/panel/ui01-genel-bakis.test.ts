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
  assert.match(gb, /<div className="gb-ozet" role="group" aria-label="Özet" key="ozet">/);
  for (const alan of ["enerjiTr(b.beklenen_kwh)", "enerjiTr(y.beklenen_kwh)", "tlTr(f.son_sonuc.tutar_tl)", "sayiTr(r.adet)"]) assert.ok(gb.includes(alan), `şerit değeri uçtan: ${alan}`);
  assert.doesNotMatch(gb, /api\.(?!genelBakis\()[a-zA-Z]+\(/, "sayfa yeni uç çağırmaz (tek uç pini hiz-gezinme testinde)");
  assert.match(blok, /\.gb-ozet \{[^}]*grid-template-columns: repeat\(4, minmax\(0, 1fr\)\)[^}]*border: 1px solid var\(--kenar\); border-radius: var\(--rk\)/, "tek yüzey, kart köşesi jetondan");
  assert.match(blok, /\.gb-olcut \{[^}]*border-left: 1px solid var\(--izgara\)/, "hücreler ince ayraçla ayrılır (dört ayrı kart değil)");
  assert.match(blok, /\.gb-olcut-dg \{[^}]*font-size: var\(--t-baslik\)[^}]*font-variant-numeric: tabular-nums/, "ana sayı 28 px, tabular");
  assert.match(blok, /@media \(max-width: 1100px\) \{\s*\.gb-ozet \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}/, "dar ekranda 2×2");
  assert.match(blok, /@media \(max-width: 560px\) \{\s*\.gb-ozet \{ grid-template-columns: minmax\(0, 1fr\); \}/, "telefonda tek sütun");
});

test("UI01 dürüstlük: saatlik seri yokken eğri çizilmez; yasal ve yöntem cümleleri yerinde; amber yalnız ölçülen saat", () => {
  assert.doesNotMatch(gb, /<svg|echarts|polyline|<path/i, "uçta saatlik seri yok → gün içi eğri/sparkline yok");
  assert.match(gb, /className="gb-saat-cubuk" role="img" aria-label=\{`Tahminin kapsadığı \$\{sayiTr\(b\.beklenen_saat\)\} saatin \$\{sayiTr\(b\.gerceklesen_saat\)\} saati ölçüldü`\}/, "saatlik durum saat SAYILARINDAN");
  assert.match(blok, /\.gb-saat-cubuk > i \{[^}]*background: var\(--chart-actual\)/); assert.match(blok, /\.gb-saat-tahmin \{ background: var\(--chart-p50-strong\); \}/);
  assert.equal((blok.match(/--chart-actual/g) ?? []).length, 2, "amber yalnız ölçülen saat çubuğu ve göstergesi");
  for (const m of ["<p className=\"gb-dip\">{y.not_}</p>", "<p className=\"gb-dip\">{r.not_}</p>", "<p className=\"gb-dip\">{f.not_}</p>"]) assert.ok(gb.includes(m), `uçtan gelen dipnot aynen yazılır: ${m}`);
  assert.match(gb, /Mutabakat sayfasındaki net yalnız EPİAŞ bildirimiyle karşılaştırılan dengesizlik ve KÜPST kalemlerini kapsar\. İki tutar aynı olmak zorunda değildir\./, "T4 kapsam açıklaması silinmedi (katlandı)");
  // UI01 v2 (bilinçli pin güncellemesi): «Tahmini finansal etki, net» satırı karttan kalktı (tutar şeritte bir kez). «tahmini» niteliği şeritte, «hesaplanamıyor» uyarısı kartta kalır
  assert.match(gb, /`\$\{donemEtiket\(f\.son_sonuc\.donem_kodu\)\} · tahmini, net`/, "şeritte «tahmini, net» niteliği");
  assert.match(gb, /\{f\.hesaplanamiyor && <Satir ad="Tahmini finansal etki" not=\{f\.hesaplanamiyor\} uyari>Hesaplanamıyor<\/Satir>\}/, "hesaplanamıyorsa uyarı satırı kartta");
  assert.match(kgup, /TPYS'ye bildirildiği beyan edilen dosyadır; TPYS kabulü doğrulanmaz\./, "beyan ≠ kabul görünür dipnotta");
});

test("UI01 başlık ve durum dili: tek rozet, tablo ile aynı sözlük; «Ayrıntı» satırı yerine oklu ayak bağlantıları", () => {
  assert.match(kgup, /<Kart baslik="Portföy KGÜP durumu"/); assert.doesNotMatch(kgup, /baslik="Yarının üretim programı, KGÜP"/);
  assert.match(gb, /a\.tahmin\.durum === "saglikli" \? "Tahmin hazır" :/, "kart başlığı tablonun «tahmin hazır» sözcüğüyle başlar");
  assert.match(gb, /!dosyaTamam \? "KGÜP eksik" : a\.bildirim\.durum === "saglikli" \? "beyan yüklendi" : "dosya hazır"/);
  assert.match(gb, /sag=\{<Rozet durum=\{y\.durum\} etiket=\{programOzeti\(y, eksikler\) \?\? y\.etiket\} \/>\}/, "yarın kartında tek rozet; renk uçtaki durumdan");
  assert.match(kgup, /<th scope="col">Tahmin \(15:30 öncesi\)<\/th>/, "tabloda «tahmin hazır» sütun adıyla bağlanır");
  assert.doesNotMatch(gb, /<Satir ad="Ayrıntı">/); assert.doesNotMatch(gb, /<Satir ad="(Eksikler|Eylem)"/, "eksik/eylem tek uyarı şeridinde");
  for (const ad of ["Saatlik grafiği aç", "KGÜP dosyasına git", "Finansal etkiyi aç", "Mutabakat"]) assert.ok(gb.includes(`ad="${ad}" git={git} />`), `ayak bağlantısı: ${ad}`);
  // «Portföy» düğmesinin biçimi F2_02 bekçisiyle (f2-02-sayfa-kimligi) ortaktır: veriden gelen kimlik git_ üzerinden, metin yalnız «Portföy»; ok CSS'ten
  assert.match(gb, /<div className="gb-ayak"><button type="button" className="gb-ok" onClick=\{\(\) => git_\(r\.kiraci!\.baglanti\)\}>Portföy<\/button><\/div>/);
  assert.equal((gb.match(/sayfa=\{[a-z]\.baglanti\}/g) ?? []).length, 3, "veriden gelen üç kart bağlantısı (F2_02 sayımı)");
  assert.match(blok, /\.gb-ok::after \{ content: " →"; content: " →" \/ ""; \}/, "ok içerik değil süs"); assert.doesNotMatch(gb, /> →<\/span>/, "düğme metninde ok karakteri yok");
  assert.match(gb, /const ayniRisk = f\.eylem \? r\.liste\.find\(\(x\) => x\.kod === "mutabakat" && x\.ayrinti === f\.eylem\) : undefined;/, "uzlaştırma cümlesi iki kartta yinelenmez");
  assert.equal((gb.match(/<Rozet /g) ?? []).length, 6, "hap: sayfa durumu + öncelik şeridi + dört kart başlığı; satır içi durumlar nokta + sözcük");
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
  assert.doesNotMatch(blok, /#[0-9a-fA-F]{3,8}\b/, "ham hex yok"); assert.doesNotMatch(blok, /rgba?\(/, "ham rgb yok");
  assert.doesNotMatch(blok, /backdrop-filter|box-shadow|linear-gradient|radial-gradient/, "cam, gölge, geçiş yok");
  const koseler = [...blok.matchAll(/border-radius: ([^;]+);/g)].map((m) => m[1]);
  assert.ok(koseler.length > 0 && koseler.every((k) => ["var(--r)", "var(--rk)", "var(--r-hap)", "50%", "inherit", "4px"].includes(k)), `köşe yalnız jeton (odak halkası 4 px emsali, nokta %50): ${koseler.join(" | ")}`);
  const boyutlar = [...blok.matchAll(/font-size: ([^;]+);/g)].map((m) => m[1]);
  assert.ok(boyutlar.every((b) => /^var\(--t-[a-z-]+\)$/.test(b)), `yazı boyutu yalnız jeton: ${boyutlar.join(" | ")}`);
  const kucuk = new Set(boyutlar.map((b) => b.slice(4, -1)));
  for (const j of kucuk) { const m = new RegExp(`${j}: ([0-9.]+)px`).exec(css); assert.ok(m && Number(m[1]) >= 12, `${j} ≥ 12 px`); }
});

// ---------------------------------------------------------------- UI01 v2 — yedi mikro düzeltme
test("UI01 v2 (1) şerit ↔ kart tekrarı yok: üç değer yalnız şeritte; kalkan satırların notu kart alt başlığında (sıfır veri kaybı)", () => {
  assert.doesNotMatch(gb, /<Satir ad="(Beklenen üretim|Yarın beklenen|Tahmini finansal etki, net)"/, "tekrar eden ilk satırlar karttan kalktı");
  for (const alan of ["enerjiTr(b.beklenen_kwh)", "enerjiTr(y.beklenen_kwh)", "tlTr(f.son_sonuc.tutar_tl)"]) assert.equal(gb.split(alan).length - 1, 1, `değer sayfada bir kez (şeritte): ${alan}`);
  // neden / kapsam uyarısı şeridin hücresinde (v1 ile aynı ifade): değer yokken tire + neden
  assert.match(gb, /capa=\{bKapsam \?\? \(b\.beklenen_kwh == null \? b\.neden : `bugün · son tahmin, \$\{sayiTr\(b\.beklenen_saat\)\} saat`\)\}/);
  assert.match(gb, /capa=\{yKapsam \?\? \(y\.beklenen_kwh == null \? "son tahmin yarını kapsamıyor" : `\$\{gunTr\(y\.donem\)\} · yarın beklenen`\)\}/);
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

test("UI01 v2 (2) iki uçlu satır: solda etiket + tek not, sağda sağa yaslı değer ve altında durum; ≤560 px'te alt alta", () => {
  assert.match(gb, /return <div><dt>\{ad\}<\/dt><dd className=\{uyari \? "gb-deger kunye-uyari" : "gb-deger"\}>\{children\}\{alt && <span className="gb-deger-alt">\{alt\}<\/span>\}<\/dd>\{n && <dd className="gb-not">\{n\}<\/dd>\}<\/div>;/, "not ikinci <dd>: okuma sırası etiket → değer → not");
  assert.match(blok, /\.gb \.kunye > div \{ grid-template-columns: minmax\(0, 1fr\) fit-content\(62%\); grid-template-rows: auto 1fr;[^}]*align-items: baseline; \}/, "etiket sütunu esner, değer sütunu içeriği kadar: orta koridor yok; not etiketin hemen altında");
  assert.match(blok, /\.gb \.kunye \.gb-deger \{ grid-column: 2; grid-row: 1 \/ span 2; display: grid; justify-items: end;[^}]*text-align: right; \}/, "değer sağa yaslı");
  assert.match(blok, /\.gb \.kunye \.gb-not \{ grid-column: 1; grid-row: 2; align-self: start; \}/, "not etiketin hemen altında");
  assert.match(blok, /@media \(max-width: 560px\) \{\s*\.gb \.kunye > div \{ grid-template-columns: minmax\(0, 1fr\); \}\s*\.gb \.kunye \.gb-deger \{ grid-column: 1; grid-row: auto; justify-items: start; text-align: left; \}/, "dar ekranda alt alta, taşma yok");
  assert.doesNotMatch(css, /\.kunye > div \{ display: grid; grid-template-columns: minmax\(0, 1fr\)/, "ortak .kunye kuralı değişmedi (yalnız .gb kapsamı)");
  // değer + durum: durum değerin altında (rakamlar sağ kenarda tek sütun); eski yan yana çift kalktı
  assert.match(gb, /<Satir ad="Tahmin yayını" [^>]*alt=\{<Durum durum=\{b\.tahmin\.durum\} \/>\}>/); assert.match(gb, /<Satir ad="Son ölçüm" [^>]*alt=\{<Durum durum=\{b\.olcum\.durum\} \/>\}>/);
  assert.doesNotMatch(gb + blok, /gb-ikili/, "değer + durum yan yana çifti kalktı");
});

test("UI01 v2 (3) KGÜP adım şeridi: dört adım, durum renginde düğüm, 1 px ızgara çizgisi, sağda durum sözcüğü; adım verisi uçtan", () => {
  assert.match(gb, /const ADIM_AD: Record<string, string> = \{ tahmin: "Tahmin", hazirlik: "Program dosyası", bildirim: "Bildirim beyanı", kabul: "TPYS kabulü" \};/);
  assert.match(gb, /\{y\.program\.durum !== "uygulanmiyor" && y\.program\.adimlar\s*\? <ol className="gb-adimlar">/, "adım varsa şerit; yoksa iki uçlu satırlar");
  assert.match(gb, /<li key=\{k\} className=\{`gb-adim gb-adim--\$\{durumTonu\(a\.durum\)\}`\}><i aria-hidden="true" \/>/, "düğüm tonu uçtaki durumdan (durum sözlüğü)");
  assert.match(gb, /<span className="gb-adim-ad">\{ADIM_AD\[k\] \?\? k\}<\/span>\{n && <span className="gb-not">\{n\}<\/span>\}/); assert.match(gb, /<span className="gb-adim-durum">\{a\.etiket\}<\/span>/, "durum sözcüğü her zaman yazılır (renk tek sinyal değil)");
  assert.match(gb, /k === "bildirim" && a\.en_yeni_kayit \? `müşteri dosyası · \$\{saatTr\(a\.en_yeni_kayit\)\}` : k === "kabul" \? null : a\.neden, k === "bildirim" \? penNot : null/, "adım notu v1 ile aynı kaynaklardan");
  assert.match(gb, /<Satir ad="Program bildirimi" not=\{y\.program\.neden\}>Uygulanmıyor<\/Satir>/); assert.match(gb, /<Satir ad="Program bildirimi" not=\{y\.program\.neden\} uyari>\{y\.program\.etiket\}<\/Satir>/);
  assert.match(blok, /\.gb-adim::before \{ content: ""; position: absolute; left: 4px;[^}]*width: 1px; background: var\(--izgara\); \}/, "düğümleri bağlayan 1 px ızgara çizgisi");
  for (const [ton, jeton] of [["ok", "--basari"], ["dikkat", "--uyari-amber"], ["kritik", "--kritik"]]) assert.ok(blok.includes(`.gb-adim--${ton} > i { background: var(${jeton}); }`), `düğüm rengi jetondan: ${ton}`);
  assert.match(blok, /\.gb-adim > i \{[^}]*border-radius: 50%; background: var\(--soluk\); \}/); assert.match(blok, /\.gb-adim--notr > i \{ background: none; border: 1\.5px solid var\(--soluk\); \}/, "bekleyen adım içi boş halka (biçim de ayırır)");
  assert.match(blok, /\.gb-adimlar \{[^}]*display: flex; flex-direction: column; flex: 1 1 auto; \}/, "şerit kartın boş yüksekliğini alır (iki üst kart dengeli)");
  assert.doesNotMatch(blok, /\.gb-adim[^{]*\{[^}]*max-height/, "adım boyuna üst sınır yok (uzun not taşmasın)");
});

test("UI01 v2 (4) finans satırları: EPİAŞ solda başlık + tek kalem satırı, sağda net tutar ve altında kırılım + durum; senaryoda ortanca niteliği tutarın altında", () => {
  assert.match(gb, /<Satir ad="EPİAŞ bildirimi" not=\{f\.epias \? kalemler\(`\$\{f\.epias\.surum_etiket\}, \$\{donemEtiket\(f\.epias\.donem\)\}`, "resmî belge", `\$\{sayiTr\(f\.epias\.kalem\)\} kalem`\) : "bu santral için yüklenmiş bildirim yok"\}/, "«resmî belge» niteliği korunur");
  assert.match(gb, /alt=\{f\.epias && <><span>\{kalemler\(`alacak \$\{tlTr\(f\.epias\.alacak_tl\)\}`, `borç \$\{tlTr\(f\.epias\.borc_tl\)\}`\)\}<\/span>\{f\.epias\.resmi_durum === "dogrulanmadi" && <Durum durum="dogrulanamadi" etiket="uzlaştırma doğrulanmadı" \/>\}<\/>\}>/);
  assert.match(gb, /<span className="kunye-sayi">\{f\.epias \? tlTr\(f\.epias\.net_tl\) : "—"\}<\/span>/, "bildirim yoksa tire (sıfır uydurulmaz)");
  assert.match(gb, /<Satir ad="Önümüzdeki günler \(senaryo\)" alt="orta senaryo \(ortanca\)" not=\{kalemler\(`temkinli \$\{tlTr\(f\.son_sonuc\.maruziyet\.aralik_tl\.p25\)\}`, `iyimser \$\{tlTr\(f\.son_sonuc\.maruziyet\.aralik_tl\.p75\)\}`,/);
  assert.match(gb, /<span className="kunye-sayi">\{tlTr\(f\.son_sonuc\.maruziyet\.aralik_tl\.p50\)\}<\/span>/);
  assert.match(blok, /\.gb-deger-alt \{ display: grid; justify-items: end; gap: 1px; font-size: var\(--t-not\);/, "kırılım ve durum alt alta, sağa yaslı");
});

test("UI01 v2 (5) uyarı şeridi: metin tam genişlikte; düğmeler sığarsa aynı satırda, sığmazsa metnin altında; yetim sözcük yok", () => {
  assert.match(blok, /\.gb-uyari > span:first-child \{ flex: 0 1 auto; min-width: 0; text-wrap: balance; \}/, "metnin esas boyu kendi tek satırı; sararsa satırlar dengelenir");
  assert.match(blok, /\.gb-uyari > \.dugme-sira \{ flex: 0 0 auto; flex-wrap: nowrap; \}/, "düğmeler daralmaz, bölünmez");
  assert.match(blok, /\.gb-uyari \{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;/);
  assert.doesNotMatch(blok, /\.gb-uyari > span:first-child \{ flex: 1 1 260px/, "eski kural (metni daraltıp son sözcüğü alt satıra düşüren) kalktı");
  assert.match(blok, /\.gb-not, \.gb \.kunye \.gb-not \{[^}]*text-wrap: balance; \}/); assert.match(blok, /\.gb-kart \.kart-alt \{ text-wrap: balance; \}/);
});

test("UI01 v2 (6) Portföy KGÜP durumu tablosu: sabit oranlı sütunlar, son sütun sağa yaslı, satır üstünde ince vurgu", () => {
  assert.match(blok, /\.gb-kgup \{ width: calc\(100% \+ 20px\); margin: 0 -10px; table-layout: fixed;/, "vurgu için hücre dolgusu; metin kart içeriğiyle aynı hizada");
  assert.ok(blok.includes(".gb-kgup thead th:nth-child(1) { width: 24%; } .gb-kgup thead th:nth-child(2) { width: 38%; } .gb-kgup thead th:nth-child(3) { width: 20%; } .gb-kgup thead th:nth-child(4) { width: 18%; }"), "sütun oranları %24 / %38 / %20 / %18");
  assert.match(blok, /\.gb-kgup th:last-child, \.gb-kgup td:last-child \{ text-align: right; \}/); assert.match(blok, /@media \(hover: hover\) \{ \.gb-kgup tbody tr:hover > \* \{ background: var\(--yuzey\); \} \}/, "vurgu yalnız imleçli aygıtta");
  assert.match(blok, /@media \(max-width: 760px\) \{[^@]*\.gb-kgup \{ width: 100%; margin: 0; \}[^@]*\.gb-kgup th:last-child, \.gb-kgup td:last-child \{ text-align: left; \}/, "yığılmış görünümde hiza ve genişlik sıfırlanır");
  assert.equal((kgup.match(/<th scope="col">/g) ?? []).length, 4, "dört sütun (oranlar dört sütuna göre)");
});

test("UI01 v2 (7) üst yoğunluk ve iskelet: başlık → şerit 12 px (yalnız bu sayfa); iskelet gerçek satır yapısıyla aynı bileşen ve sınıflardan", () => {
  assert.match(blok, /\.sayfa-bas:has\(\+ \.gb\) \{ margin-bottom: 12px; \}/, "yalnız Genel bakış'ta"); assert.match(css, /\.sayfa-bas \{[^}]*margin-bottom: 18px; \}/, "ortak kural değişmedi");
  assert.match(blok, /\.gb-olcut \{[^}]*padding: 11px 20px 12px;/); assert.match(blok, /\.gb-ozet \{[^}]*margin: 0 0 12px;/, "şerit → kart 12 px (kart aralığıyla aynı adım)");
  assert.match(gb, /\["Bugüne kadar gerçekleşen", "Sapma", "Tahmin yayını", "Son ölçüm"\]/); assert.match(gb, /\["EPİAŞ bildirimi", null\]/);
  assert.match(gb, /const ISKELET_ALT: readonly \(readonly number\[\]\)\[\] = \[\[0, 0, 1, 1\], \[\], \[\], \[2, 1\]\];/, "değer altı satır sayısı gerçek satırlarla aynı");
  assert.match(gb, /\{ISKELET_SATIR\[k\]\.map\(\(e, i\) => \(\s*<Satir key=\{e \?\? i\} ad=\{e \?\? CUBUK\(148\)\}/, "iskelet satırı gerçek Satir bileşeninden");
  assert.match(gb, /<ol className="gb-adimlar" aria-hidden="true">/, "iskelette adım şeridi aynı sınıflardan"); assert.match(gb, /<div className="gb-saat" aria-hidden="true"><div className="gb-saat-bas">Saatlik durum<\/div>/);
  assert.match(gb, /<Kart className="gb-kart" baslik=\{KART_BASLIKLARI\[k\]\} alt=\{"\\u00a0"\} sag=\{ROZET_ISK\}>/, "alt başlık satırı iskelette de yer tutar");
  assert.match(blok, /\.gb-olcut-dg \.iskelet-alan \{ margin: 3\.8px 0; \}/, "şerit değer satırı iskelette de 33,6 px (ölçüldü)");
  assert.match(gb, /sag=\{<span className="dugme-sira" aria-hidden="true">\{\[120, 180\]\.map\(\(g\) => <span key=\{g\} className="iskelet-alan iskelet-cubuk rozet-bicimi" style=\{\{ width: g, height: 26\.3 \}\} \/>\)\}<\/span>\}>/, "başlık rozeti + çip iskelette de yer tutar (dar ekranda alt satır)");
  assert.match(blok, /\.gb-adim > \.iskelet-alan, \.gb-saat-cubuk\.iskelet-alan \{ background: var\(--yuzey\); \}/, "iskelet veri rengi taşımaz");
});
