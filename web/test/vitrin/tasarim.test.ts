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

test("açık yüzey: koyu zemin, cam, bulanıklık ve ağır gölge yok", () => {
  assert.doesNotMatch(css, /backdrop-filter|filter:|blur\(|mix-blend-mode/);
  // zemin olarak kullanılan her düz renk açık tondadır; tek koyu yüzey mürekkep düğme ve «içeriğe geç» bağlantısı
  const koyu: string[] = [];
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    for (const z of m[2].matchAll(/background(?:-color)?: (#[0-9A-Fa-f]{6})\b/g)) if (parlaklik(z[1]) < 0.5) koyu.push(`${m[1].trim()} ${z[1]}`);
  }
  assert.deepEqual(koyu.map((k) => k.replace(/\s+/g, " ")), [".vt-dugme--ana:hover #0A1424", ".vt-karo::after #EE8A2C"]);
  const murekkepZemin = [...css.matchAll(/([^{}]+)\{[^}]*background: var\(--vt-murekkep\)/g)].map((m) => m[1].trim());
  assert.deepEqual(murekkepZemin, [".vt-atla", ".vt-dugme--ana"]);
  // gölge yalnız ürün panosunda ve açılır menüde; düşük opaklıkta
  const golgeler = [...css.matchAll(/([^{}]+)\{[^}]*box-shadow: ([^;]+);/g)].map((m) => [m[1].trim(), m[2]] as const).filter(([, g]) => !g.startsWith("inset"));
  assert.deepEqual(golgeler.map(([s]) => s), [".vt-mega", ".vt-pano"]);
  for (const [, g] of golgeler) for (const a of g.matchAll(/rgba\(22, 36, 59, (\.\d+)\)/g)) assert.ok(Number(a[1]) <= 0.3, `gölge opaklığı ${a[1]}`);
});

test("grafik renk sözleşmesi: mavi = tahmin, amber = YALNIZ gerçekleşen üretim; vurgu turuncusu grafikte veri rengi değil", () => {
  assert.equal(jeton("--vt-tahmin"), "#1F5FAE");
  assert.equal(jeton("--vt-gercek"), "#C27803");
  const gercekKullanan = [...css.matchAll(/([^{}]+)\{[^}]*var\(--vt-gercek\)[^}]*\}/g)].map((m) => m[1].trim()).sort();
  assert.deepEqual(gercekKullanan, [".vt-egri--gercek", ".vt-im--fazla", ".vt-im--gercek", ".vt-serit__cubuk", ".vt-sutun__fazla"], "amber yalnız gerçekleşen üretim: çizgi, lejant imleri, gerçekleşen çubukları ve programın üstünde kalan gerçekleşen (fazla üretim)");
  // saatlik sütun grafiği: gerçekleşen sütunu açık amber (kum), yalnız iki yerde; eksik üretim soğuk nötr gri
  assert.equal(jeton("--vt-gercek-acik"), "#E0AC4A");
  assert.equal(jeton("--vt-eksik"), "#CDD3DC");
  const kullanan = (ad: string) => [...css.matchAll(new RegExp(`([^{}]+)\\{[^}]*var\\(${ad}\\)[^}]*\\}`, "g"))].map((m) => m[1].trim()).sort();
  assert.deepEqual(kullanan("--vt-gercek-acik"), [".vt-im--sutun", ".vt-sutun__dolu"]);
  assert.deepEqual(kullanan("--vt-eksik"), [".vt-im--eksik", ".vt-sutun__eksik"]);
  // jilet gibi net: sütunlar piksel ızgarasında HTML kutusu, aralarında 5 px nefes (dar ekranda 4 px), üst köşe 3 px;
  // program kesiksiz 2,5 px mürekkep yatay çizgi (dikey bağlantı yok); kesikli çizgi ve yarı saydam blok kalmadı
  assert.match(css, /\.vt-sutunlar \{ position: absolute; inset: 0; display: grid; grid-template-columns: repeat\(15, minmax\(0, 1fr\)\); column-gap: 5px; \}/);
  assert.match(css, /\.vt \.vt-sutunlar \{ column-gap: 4px; \}/);
  assert.match(css, /\.vt-sutun__dolu \{ border-radius: 3px 3px 0 0; background: var\(--vt-gercek-acik\); \}/);
  assert.match(css, /\.vt-sutun__fazla \{ border-radius: 3px 3px 0 0; background: var\(--vt-gercek\); \}/);
  assert.match(css, /\.vt-sutun__hedef \{ border-top: 2\.5px solid var\(--vt-murekkep\); \}/);
  assert.doesNotMatch(css, /stroke-dasharray|dashed|vt-egri--(program|eksik|fazla)|fill-opacity/);
  assert.match(css, /\.vt-egri--adim \{ stroke-linejoin: miter; stroke-linecap: square; shape-rendering: crispEdges; \}/, "program basamağı piksel ızgarasına oturur");
  assert.match(css, /\.vt-egri--tahmin \{ stroke: var\(--vt-tahmin\); stroke-width: 2\.25; \}/);
  assert.match(css, /\.vt-egri--bant \{ fill: var\(--vt-bant-dolgu\); \}/);
  for (const m of css.matchAll(/\.vt-(egri|im)--[\w-]+ \{[^}]*\}/g)) assert.doesNotMatch(m[0], /--vt-turuncu|--vt-gunes/, m[0]);
  assert.match(css, /\.vt-egri \{ fill: none; vector-effect: non-scaling-stroke;/, "çizgi kalınlığı kutu gerilse de sabit (keskin)");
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
