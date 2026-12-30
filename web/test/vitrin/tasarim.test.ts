// TASARIM (29.12.2026 Solargis katmanı) — görsel kimliğin bekçileri: referanstan ölçülen zemin / mürekkep / ölçü jetonları,
// kontrast tabanları, IBM Plex Sans, açık zemin (koyu yüzey, cam ve bulanıklık yok), mercan yerine mürekkep düğme ve güneş
// turuncusu vurgu, grafik renk sözleşmesi (mavi = tahmin, amber = yalnız gerçekleşen), duyarlı kırılımlar.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const ham = readFileSync(new URL("../../src/features/vitrin/vitrin.css", import.meta.url), "utf8");
const css = ham.replace(/\/\*[\s\S]*?\*\//g, "");
const jeton = (ad: string) => new RegExp(`${ad}: ([^;]+);`).exec(css)?.[1].trim() ?? "";

/** WCAG göreli parlaklık ve kontrast oranı. */
function parlaklik(hex: string): number {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const kontrast = (a: string, b: string) => { const [x, y] = [parlaklik(a), parlaklik(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test("zemin ve mürekkep referanstan ölçülen değerlerde: beyaz + sıcak bej, lacivert mürekkep, sıcak çizgi", () => {
  assert.equal(jeton("--vt-beyaz"), "#FFFFFF");
  assert.equal(jeton("--vt-bej"), "#F5F3ED");
  assert.equal(jeton("--vt-murekkep"), "#16243B");
  assert.equal(jeton("--vt-cizgi"), "#E0DDD1");
  assert.equal(jeton("--vt-cizgi-koyu"), "#CCCED0");
  assert.match(css, /\.vt \{[^}]*background: var\(--vt-beyaz\); color: var\(--vt-murekkep\);/);
  assert.match(css, /\.vt-bolum--bej, \.vt-bant \{ background: var\(--vt-bej\); \}/);
  assert.match(css, /\.vt-ust \{[^}]*background: var\(--vt-bej\); border-bottom: 1px solid var\(--vt-cizgi\); \}/);
  assert.match(css, /\.vt-alt \{[^}]*background: var\(--vt-bej\); \}/);
});

test("kontrast: ana metin ≥ 14:1, ikincil metin ≥ 7:1, vurgu ve düğme AA üstü (beyazda ve bejde)", () => {
  const [beyaz, bej, murekkep, ikincil, turuncu] = ["--vt-beyaz", "--vt-bej", "--vt-murekkep", "--vt-ikincil", "--vt-turuncu"].map(jeton);
  assert.ok(kontrast(murekkep, beyaz) >= 15, `mürekkep / beyaz ${kontrast(murekkep, beyaz).toFixed(2)}`);
  assert.ok(kontrast(murekkep, bej) >= 14, `mürekkep / bej ${kontrast(murekkep, bej).toFixed(2)}`);
  assert.ok(kontrast(ikincil, beyaz) >= 7 && kontrast(ikincil, bej) >= 7, "ikincil metin AAA");
  assert.ok(kontrast(turuncu, beyaz) >= 4.5 && kontrast(turuncu, bej) >= 4.5, `vurgu AA: ${kontrast(turuncu, beyaz).toFixed(2)} / ${kontrast(turuncu, bej).toFixed(2)}`);
  assert.ok(kontrast("#FFFFFF", murekkep) >= 15, "birincil düğme yazısı");
  assert.ok(kontrast(jeton("--vt-kontrol"), beyaz) >= 3, "girdi çerçevesi 3:1");
  assert.ok(kontrast(jeton("--vt-tahmin"), beyaz) >= 4.5 && kontrast(jeton("--vt-gercek"), beyaz) >= 3, "grafik çizgileri");
  // yer tutucu ve hata metni de okunur
  assert.ok(kontrast("#6B7587", beyaz) >= 4.5 && kontrast("#9F2A16", beyaz) >= 4.5);
});

test("düğme: birincil mürekkep (mercan değil), ikincil ince çerçeveli açık yüzey; dokunma hedefi yeterli", () => {
  assert.match(css, /\.vt-dugme--ana \{ background: var\(--vt-murekkep\); border-color: var\(--vt-murekkep\); color: #FFFFFF; \}/);
  assert.match(css, /\.vt-dugme--cizgi \{ background: #FFFFFF; border-color: var\(--vt-murekkep\); color: var\(--vt-murekkep\); \}/);
  assert.match(css, /\.vt-dugme \{[^}]*min-height: 36px;[^}]*border: 1px solid transparent; border-radius: 4px; font: 600 14px\/20px var\(--vt-sans\);/);
  assert.match(css, /\.vt-dugme--buyuk \{ min-height: 44px;/);
  // referansın mercanı (panelde hata rengi okunur) ve kırmızı tonlar düğme ya da vurgu olarak kullanılmaz
  assert.doesNotMatch(css, /#E44847|#E5484D|#DC2626|#EF4444|coral|tomato|crimson/i);
  assert.match(css, /\.vt-h1__vurgu \{ color: var\(--vt-turuncu\); \}/);
  assert.match(css, /\.vt-rakam__deger \{[^}]*color: var\(--vt-turuncu\);/);
  assert.match(css, /\.vt :focus-visible \{ outline: 2px solid var\(--vt-turuncu\); outline-offset: 2px;/);
});

test("yazı: IBM Plex Sans, serif yok; referans ölçeği 56 / 48 / 32 / 28 / 20 / 18 px, 700; 12 px altında metin yok", () => {
  assert.equal(jeton("--vt-sans"), "'IBM Plex Sans', 'IBM Plex Sans Yedek', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Arial, sans-serif");
  assert.match(css, /\.vt \{[^}]*font-family: var\(--vt-sans\); font-size: 16px; line-height: 1\.5; font-weight: 400;/);
  assert.match(css, /-webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale;/);
  assert.doesNotMatch(css.replace(/sans-serif/g, ""), /serif|Georgia|Source Serif|Inter Tight|Times/i);
  // panelin küresel başlık kuralı (aile, harf aralığı, renk) vitrine sızmaz
  assert.match(css, /\.vt :where\(h1, h2, h3, h4\) \{ font-family: inherit; letter-spacing: normal; color: inherit; \}/);
  assert.match(css, /\.vt-h1 \{ font-size: 56px; line-height: 67px; font-weight: 700;/);
  assert.match(css, /\.vt-h1--sayfa \{ font-size: 48px; line-height: 58px;/);
  assert.match(css, /\.vt-h2 \{ font-size: 32px; line-height: 40px; font-weight: 700;/);
  assert.match(css, /\.vt-h3--buyuk \{ font-size: 28px; line-height: 34px;/);
  assert.match(css, /\.vt-giris \{ font-size: 20px; line-height: 28px; \}/);
  assert.match(css, /\.vt-kart__ad \{ font-size: 18px; line-height: 24px; font-weight: 700; \}/);
  for (const m of css.matchAll(/font-size: ([\d.]+)px/g)) assert.ok(Number(m[1]) >= 12, `küçük punto: ${m[1]} px`);
  for (const m of css.matchAll(/font: \d{3} ([\d.]+)px/g)) assert.ok(Number(m[1]) >= 12, `küçük punto: ${m[1]} px`);
  assert.doesNotMatch(css, /font-weight: (100|200|300);/, "ince ağırlık yok (dört ağırlık yüklü: 400 / 500 / 600 / 700)");
});

test("ölçü: kap 1168 px, üst çubuk 66 px, alt gezinme 52 px, kart köşesi 6 px ve dolgusu 32 px, ızgara aralığı 30 px, görsel 568 + 96 + metin 440", () => {
  assert.equal(jeton("--vt-kap"), "1168px");
  assert.match(css, /\.vt-kap \{ width: 100%; max-width: calc\(var\(--vt-kap\) \+ 2 \* var\(--vt-kenar\)\); margin-inline: auto; padding-inline: var\(--vt-kenar\); \}/);
  assert.match(css, /\.vt-ust__ic \{[^}]*height: 66px; \}/);
  assert.match(css, /\.vt-altnav \{ position: sticky; top: 0;[^}]*background: #FFFFFF; border-bottom: 1px solid var\(--vt-cizgi\); \}/);
  assert.match(css, /\.vt-altnav__ic \{[^}]*height: 52px; \}/);
  // künye tek taban çizgisinde ve satır yüksekliği puntodan büyük: etiket çubuğun üst kenarına dayanmaz, kırpılmaz
  assert.match(css, /\.vt-altnav__kunye \{ display: inline-flex; align-items: baseline; gap: 10px; padding: 8px 0;/);
  assert.match(css, /\.vt-altnav__ust \{ font-size: 12px; line-height: 20px;/);
  assert.match(css, /\.vt-altnav__ad \{ font-size: 15px; line-height: 20px;/);
  assert.match(css, /\.vt-izgara \{ display: grid; grid-template-columns: repeat\(3, minmax\(0, 1fr\)\); gap: 30px; \}/);
  assert.match(css, /\.vt-kart \{[^}]*padding: 32px; border-radius: 6px; background: var\(--vt-bej\); \}/);
  assert.match(css, /\.vt-kart--beyaz \{ background: #FFFFFF; \}/);
  // dengeli ızgaralar: sekiz kart 4 × 2 (orta genişlikte 2 × 4); beş kart 3 + 2 (altı sütunda 2-2-2 / 3-3)
  assert.match(css, /\.vt-izgara--4 \{ grid-template-columns: repeat\(4, minmax\(0, 1fr\)\); gap: 24px; \}/);
  assert.match(css, /\.vt \.vt-izgara--4 \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); gap: 30px; \}/);
  assert.match(css, /\.vt-izgara--5 \{ grid-template-columns: repeat\(6, minmax\(0, 1fr\)\); \}\n\.vt-izgara--5 > \* \{ grid-column: span 2; \}\n\.vt-izgara--5 > :nth-child\(n\+4\) \{ grid-column: span 3; \}/);
  assert.match(css, /\.vt \.vt-izgara--5 > \* \{ grid-column: auto; \}\n\s*\.vt \.vt-izgara--5 > :last-child \{ grid-column: 1 \/ -1; \}/);
  assert.match(css, /\.vt-satir \{ display: grid; grid-template-columns: minmax\(0, 568fr\) minmax\(0, 440fr\); column-gap: 96px; align-items: center; padding-right: 64px; \}/);
  assert.match(css, /\.vt-satir--ters \{ grid-template-columns: minmax\(0, 440fr\) minmax\(0, 568fr\); padding-right: 0; padding-left: 64px; \}/);
  assert.match(css, /\.vt-bolum \{ padding: 104px 0; \}/);
  assert.match(css, /\.vt-alt__izgara \{ display: grid; grid-template-columns: repeat\(4, minmax\(0, 1fr\)\);/);
});

test("açık sayfa: koyu zemin yalnız canlı telemetri tuvalinde; cam, bulanıklık ve ağır gölge yok", () => {
  assert.doesNotMatch(css, /backdrop-filter|filter:|blur\(|mix-blend-mode/);
  // zemin olarak kullanılan her düz renk açık tondadır; düz koyu yüzey yalnız mürekkep düğme ve «içeriğe geç» bağlantısı
  const koyu: string[] = [];
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    for (const z of m[2].matchAll(/background(?:-color)?: (#[0-9A-Fa-f]{6})\b/g)) if (parlaklik(z[1]) < 0.5) koyu.push(`${m[1].trim()} ${z[1]}`);
  }
  assert.deepEqual(koyu.map((k) => k.replace(/\s+/g, " ")), [".vt-dugme--ana:hover #0A1424", ".vt-karo::after #EE8A2C"]);
  const murekkepZemin = [...css.matchAll(/([^{}]+)\{[^}]*background: var\(--vt-murekkep\)/g)].map((m) => m[1].trim());
  assert.deepEqual(murekkepZemin, [".vt-atla", ".vt-dugme--ana"]);
  // telemetri tuvali: grafik penceresinin İÇİ koyu (derin gece laciverti geçişi + ince cam kenarlık); yalnız iki kapta
  assert.equal(jeton("--vt-t-ust"), "#112036");
  assert.equal(jeton("--vt-t-alt"), "#0D1829");
  assert.equal(jeton("--vt-t-cam"), "rgba(255, 255, 255, .08)");
  const tuvalZemin = [...css.matchAll(/([^{}]+)\{[^}]*background: linear-gradient\(180deg, var\(--vt-t-ust\) 0%, var\(--vt-t-alt\) 100%\)/g)].map((m) => m[1].trim());
  assert.deepEqual(tuvalZemin, [".vt-tuval", ".vt-konsol"], "koyu zemin yalnız ürün panosunun tuvalinde ve hero konsolunda");
  assert.equal([...css.matchAll(/var\(--vt-t-(ust|alt)\)/g)].length, 5, "tuval zemini başka yüzeye sızmadı (iki kap × iki durak + «Şimdi» hapının yazısı)");
  for (const s of [".vt-tuval", ".vt-konsol"]) assert.match(css, new RegExp(`\\${s} \\{[^}]*border: 1px solid var\\(--vt-t-cam\\);`), `${s}: cam kenarlık`);
  assert.match(css, /\.vt-kilavuz \{[^}]*border-top: 1px solid var\(--vt-t-kilavuz\); \}/, "fısıltı yatay kılavuz");
  assert.doesNotMatch(css, /\.vt-kilavuz[^{]*\{[^}]*border-(left|right)/, "dikey ızgara yok");
  // sayfanın kendisi açık kalır
  assert.match(css, /\.vt \{[^}]*background: var\(--vt-beyaz\); color: var\(--vt-murekkep\);/);
  assert.match(css, /\.vt-pano \{[^}]*background: #FFFFFF;/, "pano kartı beyaz: koyu olan yalnız içindeki grafik penceresi");
  // gölge yalnız ürün panosunda, hero konsolunda ve açılır menüde; düşük opaklıkta
  const golgeler = [...css.matchAll(/([^{}]+)\{[^}]*box-shadow: ([^;]+);/g)].map((m) => [m[1].trim(), m[2]] as const).filter(([, g]) => !g.startsWith("inset"));
  assert.deepEqual(golgeler.map(([s]) => s), [".vt-mega", ".vt-pano", ".vt-konsol"]);
  for (const [, g] of golgeler) for (const a of g.matchAll(/rgba\(22, 36, 59, (\.\d+)\)/g)) assert.ok(Number(a[1]) <= 0.3, `gölge opaklığı ${a[1]}`);
});

test("tuval okunurluğu: koyu zeminde yazı ≥ 4,5 : 1, seri renkleri ≥ 3 : 1; tuval içinde odak halkası açık renk", () => {
  const zeminler = [jeton("--vt-t-ust"), jeton("--vt-t-alt")];
  for (const z of zeminler) {
    for (const ad of ["--vt-t-yazi", "--vt-t-soluk"]) assert.ok(kontrast(jeton(ad), z) >= 4.5, `${ad} / ${z}: ${kontrast(jeton(ad), z).toFixed(2)}`);
    for (const ad of ["--vt-t-gercek", "--vt-t-sutun", "--vt-t-fazla", "--vt-t-tahmin", "--vt-t-tahmin-acik", "--vt-t-eksik", "--vt-t-sinir"]) assert.ok(kontrast(jeton(ad), z) >= 3, `${ad} / ${z}: ${kontrast(jeton(ad), z).toFixed(2)}`);
  }
  // sütun grafiğinde üç parça birbirinden de ayrışır: gövde (amber) ↔ fazla (açık amber) ↔ eksik (gümüş)
  assert.ok(kontrast(jeton("--vt-t-fazla"), jeton("--vt-t-sutun")) >= 1.5);
  assert.ok(kontrast(jeton("--vt-t-eksik"), jeton("--vt-t-sutun")) >= 1.5, "eksik üretim yalnız renk tonuyla değil parlaklıkla da ayrışır (gri tonlamada okunur)");
  assert.ok(kontrast(jeton("--vt-t-eksik"), jeton("--vt-t-fazla")) >= 2.5);
  // «Şimdi» hapı: beyaz zemin üstünde tuval laciverti yazı
  assert.match(css, /\.vt-simdi \{[^}]*background: #FFFFFF;[^}]*color: var\(--vt-t-alt\);/);
  assert.ok(kontrast("#FFFFFF", jeton("--vt-t-alt")) >= 7);
  // odak: sayfanın turuncu halkası koyu zeminde yetersiz kalır; tuval ve konsol içinde açık renk halka
  assert.match(css, /\.vt \.vt-konsol :focus-visible, \.vt \.vt-tuval :focus-visible \{ outline-color: var\(--vt-t-yazi\); \}/);
  // tuvaldeki bütün yazılar ≥ 12 px ve rakamlar eş genişlikli
  for (const s of [".vt-tel__zaman", ".vt-tel__olcumler", ".vt-yet", ".vt-xeksen"]) assert.match(css, new RegExp(`\\${s} \\{[^}]*font-variant-numeric: tabular-nums;`), `${s}: tabular-nums`);
  assert.match(css, /\.vt-oynat \{[^}]*min-width: 28px; min-height: 28px;/);
  assert.match(css, /\.vt \.vt-oynat \{ min-width: 44px; min-height: 44px; \}/, "dokunmatikte 44 px hedef");
  assert.match(css, /\.vt-sekme \{[^}]*min-height: 44px;/);
  for (const s of [".vt-sekme", ".vt-oynat"]) assert.match(css, new RegExp(`\\${s} \\{[^}]*touch-action: manipulation;`), `${s}: çift dokunma yakınlaştırması yok`);
  assert.match(css, /\.vt-cizim__alan \{[^}]*touch-action: pan-y;[^}]*user-select: none; \}/, "taranırken sayfa dikey kayar, eksen yazısı seçilmez");
  for (const s of [".vt-tuval", ".vt-konsol"]) assert.match(css, new RegExp(`\\${s} \\{[^}]*color-scheme: dark;`), `${s}: tarayıcı çizimleri koyu şemada`);
  // canlı gösterge: şerit, eksen ve lejant yazıları çift tıklamada / hızlı dokunmada seçilip mavi boyanmaz (değerler her karede değişir)
  assert.match(css, /\.vt-tuval \{[^}]*-webkit-user-select: none; user-select: none; \}/);
});

test("grafik renk sözleşmesi: mavi = tahmin, amber = YALNIZ gerçekleşen üretim; vurgu turuncusu grafikte veri rengi değil", () => {
  const kullanan = (ad: string) => [...css.matchAll(new RegExp(`([^{}]+)\\{[^}]*var\\(${ad}\\)[^}]*\\}`, "g"))].map((m) => m[1].trim().replace(/\s+/g, " ")).sort();
  // açık yüzeydeki iki veri rengi: özet tablosunun tahmin sütunu (mavi) ve dönem raporu şeridinin gerçekleşen çubukları (amber)
  assert.equal(jeton("--vt-tahmin"), "#1F5FAE");
  assert.equal(jeton("--vt-gercek"), "#C27803");
  assert.deepEqual(kullanan("--vt-tahmin"), [".vt-seri__ana"]);
  assert.deepEqual(kullanan("--vt-gercek"), [".vt-serit__cubuk"]);
  // koyu tuval paleti: amber / altın = gerçekleşen, gök mavisi = tahmin ve program, soğuk gümüş = eksik üretim
  assert.equal(jeton("--vt-t-gercek"), "#FBBF24");
  assert.equal(jeton("--vt-t-sutun"), "#F59E0B");
  assert.equal(jeton("--vt-t-fazla"), "#FDE68A");
  assert.equal(jeton("--vt-t-tahmin"), "#38BDF8");
  assert.equal(jeton("--vt-t-tahmin-acik"), "#BAE6FD");
  assert.equal(jeton("--vt-t-bant"), "rgba(56, 189, 248, .24)");
  assert.equal(jeton("--vt-t-eksik"), "#7F8FA6");
  assert.deepEqual(kullanan("--vt-t-gercek"), [".vt-iz--gercek", ".vt-nokta--gercek, .vt-hale--gercek", ".vt-tim--gercek"], "amber yalnız gerçekleşen üretim: çizgi, uç noktası ve şerit imi");
  assert.deepEqual(kullanan("--vt-t-sutun"), [".vt-sutun"], "gerçekleşen sütunları");
  assert.deepEqual(kullanan("--vt-t-fazla"), [".vt-sutun--fazla", ".vt-tim--fazla"], "fazla üretim = programın üstünde kalan gerçekleşen: amber ailesi");
  assert.deepEqual(kullanan("--vt-t-tahmin"), [".vt-hedef", ".vt-iz--tahmin", ".vt-nokta--tahmin, .vt-hale--tahmin", ".vt-tim--tahmin"], "mavi: tahmin eğrisi, program basamağı ve program çizgisi");
  assert.deepEqual(kullanan("--vt-t-bant"), [".vt-iz--bant"]);
  assert.deepEqual(kullanan("--vt-t-eksik"), [".vt-sutun--eksik", ".vt-tim--eksik"]);
  assert.match(css, /\.vt-isik__ust \{ stop-color: rgba\(251, 191, 36, \.3\); \}/, "gerçekleşenin altındaki ışık: aynı amber, yarı saydam (bulanıklık yok)");
  // yeşil / petrol yok; vurgu turuncusu ve güneş sarısı çizimde veri rengi değil
  for (const m of css.matchAll(/\.vt-(iz|tim|nokta|hale|sutun|hedef|isik|sinir|imlec|aktif|gelecek|fark)[\w-]* \{[^}]*\}/g)) assert.doesNotMatch(m[0], /--vt-turuncu|--vt-gunes/, m[0]);
  for (const m of css.matchAll(/--vt-t-[\w-]+: (#[0-9A-Fa-f]{6})/g)) {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(m[1].slice(i, i + 2), 16));
    assert.ok(!(g > r + 24 && g > b + 24), `yeşil ağırlıklı tuval rengi: ${m[0]}`);
  }
  // jilet gibi net: çizgi kalınlığı kutu gerilse de sabit; basamak ve sütun piksel ızgarasında; kesikli çizgi ve bulanık dolgu yok
  assert.match(css, /\.vt-iz \{ fill: none; vector-effect: non-scaling-stroke;/);
  assert.match(css, /\.vt-iz--basamak \{ stroke-linejoin: miter; stroke-linecap: square; shape-rendering: crispEdges; \}/, "program basamağı piksel ızgarasına oturur");
  assert.match(css, /\.vt-iz--tahmin \{ stroke: var\(--vt-t-tahmin\); stroke-width: 2\.25; \}/);
  assert.match(css, /\.vt-iz--gercek \{ stroke: var\(--vt-t-gercek\); stroke-width: 2\.5; \}/);
  assert.match(css, /\.vt-sutun \{ fill: var\(--vt-t-sutun\); shape-rendering: crispEdges; \}/);
  assert.match(css, /\.vt-hedef \{ fill: none; stroke: var\(--vt-t-tahmin\); stroke-width: 2\.5; vector-effect: non-scaling-stroke; shape-rendering: crispEdges; \}/);
  assert.match(css, /\.vt-nokta \{ fill: none; stroke-width: 9; stroke-linecap: round; vector-effect: non-scaling-stroke; \}/, "nokta imi: yuvarlak uçlu sıfır uzunluklu çizgi (gerilen tuvalde tam daire)");
  assert.doesNotMatch(css, /stroke-dasharray|dashed|fill-opacity/);
  // «Şimdi» hapının yeri veriyle aynı: 12:00–13:00 diliminin ortası (grafik-olcek testi veriden doğrular)
  assert.match(css, /\.vt-simdi--hafta \{ left: 50\.4167%; \}/);
  assert.match(css, /\.vt-simdi--goreli \{ left: 38\.0208%; \}/);
  // EAK etiketi çizginin ALTINDA durur: %96 çizgisi ile %100 kılavuzu arasına yazı sıkışmaz
  assert.match(css, /\.vt-sinir-et \{[^}]*transform: translateY\(calc\(100% \+ 5px\)\); \}/);
  assert.match(css, /\.vt-y--96 \{ bottom: 96%; \}/);
});

test("duyarlı düzen: 1215 / 1023 / 767 / 479 px kırılımları; dar ekranda tek sütun ve yapışık üst çubuk", () => {
  for (const g of [1215, 1023, 767, 479]) assert.ok(css.includes(`@media (max-width: ${g}px) {`), `${g} px kırılımı`);
  const blok = (g: number) => { const b = css.indexOf(`@media (max-width: ${g}px) {`); return css.slice(b, css.indexOf("\n}\n", b)); };
  assert.match(blok(1023), /\.vt \.vt-nav, \.vt \.vt-ust__giris, \.vt \.vt-altnav \{ display: none; \}/);
  assert.match(blok(1023), /\.vt \.vt-menu-dugme \{ display: inline-flex; \}/);
  assert.match(blok(1023), /\.vt \.vt-ust \{ position: sticky; top: 0; \}/);
  assert.match(blok(1023), /\.vt \.vt-nedir__ic, \.vt \.vt-satir, \.vt \.vt-satir--ters, \.vt \.vt-ikili, \.vt \.vt-basvuru \{ grid-template-columns: minmax\(0, 1fr\);/);
  assert.match(blok(1023), /\.vt \.vt-izgara \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);/);
  assert.match(blok(767), /\.vt \.vt-izgara, \.vt \.vt-izgara--2, \.vt \.vt-tanimlar \{ grid-template-columns: minmax\(0, 1fr\);/);
  assert.match(blok(767), /\.vt \.vt-form__gonder \{ width: 100%; \}/);
  assert.match(blok(479), /\.vt \.vt-eylemler \{ flex-direction: column; align-items: stretch;/);
  // taşma güvencesi: ızgara sütunları minmax(0, …) ile kurulur (içerik sütunu genişletemez)
  for (const m of css.matchAll(/grid-template-columns: ([^;]+);/g)) assert.match(m[1], /minmax\(0, /, `taşabilir sütun: ${m[1]}`);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{/);
  assert.doesNotMatch(css, /100dvh|scrollbar-gutter/);
});
