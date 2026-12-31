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

const cizim = readFileSync(new URL("../../src/features/vitrin/grafikler/cizim.ts", import.meta.url), "utf8");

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

test("ölçü: kap 1168 px, üst çubuk 66 px, akıllı bölüm şeridi 54 px, kart köşesi 6 px ve dolgusu 32 px, ızgara aralığı 30 px, görsel 568 + 96 + metin 440", () => {
  assert.equal(jeton("--vt-kap"), "1168px");
  assert.match(css, /\.vt-kap \{ width: 100%; max-width: calc\(var\(--vt-kap\) \+ 2 \* var\(--vt-kenar\)\); margin-inline: auto; padding-inline: var\(--vt-kenar\); \}/);
  assert.match(css, /\.vt-ust__ic \{[^}]*height: 66px; \}/);
  // akıllı bölüm şeridi (31.12.2026): en tepede sabit 54 px, %97 beyaz, altta 1 px krem çizgi, gölgesiz
  assert.match(css, /\.vt-altnav \{ position: fixed; top: 0; left: 0; right: 0; z-index: 41; height: 54px; background: rgba\(255, 255, 255, \.97\);[^}]*border-bottom: 1px solid var\(--vt-cizgi\);/);
  assert.doesNotMatch(/\.vt-altnav \{[^}]*\}/.exec(css)![0], /box-shadow/);
  assert.match(css, /\.vt-altnav__ic \{ display: flex; align-items: center; gap: 24px; height: 100%; \}/);
  // marka imzası: PVQuant 15,5 / 700 / −0,025em · ayırıcı 1,5 × 15 px · sayfa adı 13,5 / 600 / −0,01em (büyük harfe çevrilmez)
  assert.match(css, /\.vt-imza \{ display: inline-flex;[^}]*gap: 11px;/);
  assert.match(css, /\.vt-imza__marka \{ font-size: 15\.5px; line-height: 1; font-weight: 700; letter-spacing: -\.025em; color: var\(--vt-murekkep\); \}/);
  assert.match(css, /\.vt-imza__marka b \{ font-weight: inherit; color: var\(--vt-turuncu\); \}/);
  assert.match(css, /\.vt-imza__ayrac \{ width: 1\.5px; height: 15px; border-radius: 1px; background: #D3CCBE; \}/);
  assert.match(css, /\.vt-imza__ad \{ font-size: 13\.5px; line-height: 1; font-weight: 600; letter-spacing: -\.01em; color: #2D3F59; \}/);
  for (const m of css.matchAll(/\.vt-(?:imza|altnav)[^{]*\{([^}]*)\}/g)) assert.doesNotMatch(m[1], /text-transform|font-family/, "şerit: büyük harf ve yeni yazı tipi yok");
  // çapalar 13 / 500, etkin olan 600 + 2 px turuncu çizgi; kalın yazının genişliği önceden ayrılır (komşular kaymaz)
  assert.match(css, /\.vt-altnav__bag \{[^}]*min-width: 44px;[^}]*font-size: 13px; line-height: 20px; font-weight: 500; color: #58657A;[^}]*white-space: nowrap; \}/);
  assert.match(css, /\.vt-altnav__bag::before \{ content: attr\(data-ad\); height: 0; overflow: hidden; font-weight: 600; visibility: hidden; \}/);
  assert.match(css, /\.vt-altnav__bag\[aria-current\] \{ font-weight: 600; color: var\(--vt-murekkep\); \}\n\.vt-altnav__bag\[aria-current\]::after \{ background: #D96A1B; \}/);
  assert.match(css, /\.vt-altnav__bag::after \{[^}]*height: 2px;/);
  // tek kompakt çağrı (12,5 / 600, 6 px köşe, 7 × 13 dolgu; dokunma alanı sözde öğeyle 46 px) ve 2 px okuma ilerleme çizgisi
  assert.match(css, /\.vt-altnav__eylem \{ position: relative; flex: none; min-height: 0; padding: 7px 13px; border-radius: 6px; font-size: 12\.5px; line-height: 16px; \}\n\.vt-altnav__eylem::before \{ content: ""; position: absolute; inset: -7px 0; \}/);
  assert.match(css, /\.vt-altnav__ilerleme \{[^}]*height: 2px; transform-origin: 0 50%; transform: scaleX\(var\(--vt-ilerleme, 0\)\); background: linear-gradient\(90deg, #D96A1B, var\(--vt-gunes\)\); \}/);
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

test("açık sayfa: koyu zemin yalnız canlı telemetri tuvalinde; cam yalnız akıllı bölüm şeridinde, başka bulanıklık ve ağır gölge yok", () => {
  // tek istisna (ürün sahibi kararı, 31.12.2026): kaydırınca açılan bölüm şeridi %97 beyaz + 14 px arka plan bulanıklığı
  const serit = /^\.vt-altnav \{[^}]*\}/m.exec(css)![0];
  assert.match(serit, /-webkit-backdrop-filter: blur\(14px\); backdrop-filter: blur\(14px\);/);
  assert.doesNotMatch(css.replace(serit, ""), /backdrop-filter|filter:|blur\(|mix-blend-mode/);
  // zemin olarak kullanılan her düz renk açık tondadır; düz koyu yüzey yalnız mürekkep düğme ve «içeriğe geç» bağlantısı
  const koyu: string[] = [];
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    for (const z of m[2].matchAll(/background(?:-color)?: (#[0-9A-Fa-f]{6})\b/g)) if (parlaklik(z[1]) < 0.5) koyu.push(`${m[1].trim()} ${z[1]}`);
  }
  // şeritteki etkin çapa çizgisi yüzey değil, 2 px'lik işarettir (turuncu, mürekkep değil)
  assert.deepEqual(koyu.map((k) => k.replace(/\s+/g, " ")), [".vt-dugme--ana:hover #0A1424", ".vt-altnav__bag[aria-current]::after #D96A1B"]);
  assert.match(css, /\.vt-altnav__bag::after \{[^}]*height: 2px;/);
  const murekkepZemin = [...css.matchAll(/([^{}]+)\{[^}]*background: var\(--vt-murekkep\)/g)].map((m) => m[1].trim());
  assert.deepEqual(murekkepZemin, [".vt-atla", ".vt-dugme--ana"]);
  // telemetri tuvali: grafik penceresinin İÇİ koyu (düz terminal zemini + gölgesiz bir piksellik çerçeve); yalnız iki kapta
  assert.equal(jeton("--vt-t-zemin"), "#0E1826");
  assert.equal(jeton("--vt-t-cam"), "rgba(248, 250, 252, .1)");
  const tuvalZemin = [...css.matchAll(/([^{}]+)\{[^}]*background: var\(--vt-t-zemin\)/g)].map((m) => m[1].trim());
  assert.deepEqual(tuvalZemin, [".vt-tuval", ".vt-konsol"], "koyu zemin yalnız ürün panosunun tuvalinde ve hero konsolunda");
  assert.equal([...css.matchAll(/var\(--vt-t-zemin\)/g)].length, 2, "tuval zemini başka yüzeye sızmadı");
  assert.doesNotMatch(css, /--vt-t-(ust|alt)\b/, "eski iki duraklı zemin kalktı: terminal zemini düzdür");
  for (const s of [".vt-tuval", ".vt-konsol"]) assert.match(css, new RegExp(`\\${s} \\{[^}]*border: 1px solid var\\(--vt-t-cam\\);`), `${s}: cam kenarlık`);
  // çizim tuvaldedir: ızgara, seriler ve eksen yazıları CSS'te değil cizim.ts'te (çok silik yatay ızgara, koyu taban çizgisi)
  assert.match(cizim, /grid: "rgba\(248, 250, 252, 0\.065\)",\s*axisBase: "rgba\(248, 250, 252, 0\.20\)",/);
  assert.match(cizim, /ctx\.strokeStyle = val === 0 \? pal\.axisBase : pal\.grid;/, "fısıltı yatay kılavuz, koyu taban çizgisi");
  assert.doesNotMatch(css, /\.vt-(kilavuz|iz|sutun|hedef|nokta|hale|xeksen|yet|simdi|imlec)\b/, "eski SVG çizim sınıfları kalktı");
  // sayfanın kendisi açık kalır
  assert.match(css, /\.vt \{[^}]*background: var\(--vt-beyaz\); color: var\(--vt-murekkep\);/);
  assert.match(css, /\.vt-pano \{[^}]*background: #FFFFFF;/, "pano kartı beyaz: koyu olan yalnız içindeki grafik penceresi");
  // gölge yalnız ürün panosunda ve açılır menüde; düşük opaklıkta. Hero konsolu (terminal penceresi) gölgesizdir
  const golgeler = [...css.matchAll(/([^{}]+)\{[^}]*box-shadow: ([^;]+);/g)].map((m) => [m[1].trim(), m[2]] as const).filter(([, g]) => !g.startsWith("inset"));
  assert.deepEqual(golgeler.map(([s]) => s), [".vt-mega", ".vt-pano"]);
  for (const [, g] of golgeler) for (const a of g.matchAll(/rgba\(22, 36, 59, (\.\d+)\)/g)) assert.ok(Number(a[1]) <= 0.3, `gölge opaklığı ${a[1]}`);
});

test("tuval okunurluğu: koyu zeminde yazı ≥ 4,5 : 1, seri renkleri ≥ 3 : 1; tuval içinde odak halkası açık renk", () => {
  const z = jeton("--vt-t-zemin");
  for (const ad of ["--vt-t-yazi", "--vt-t-soluk"]) assert.ok(kontrast(jeton(ad), z) >= 4.5, `${ad} / ${z}: ${kontrast(jeton(ad), z).toFixed(2)}`);
  for (const ad of ["--vt-t-gercek", "--vt-t-fazla", "--vt-t-tahmin", "--vt-t-eksik", "--vt-t-sinir", "--vt-t-gok"]) assert.ok(kontrast(jeton(ad), z) >= 3, `${ad} / ${z}: ${kontrast(jeton(ad), z).toFixed(2)}`);
  // sapma yalnız renkle ayrışmaz: şeritte yönün adı («Fazla üretim» / «Eksik üretim») ve işaretli değer yazar; ikisi de zeminden net ayrışır
  for (const ad of ["--vt-t-fazla", "--vt-t-eksik"]) assert.ok(kontrast(jeton(ad), z) >= 5, ad);
  // şeritteki rozetler: kendi soluk zeminlerinde okunur (zemin, terminal zemininin üstüne %16 karışım)
  for (const [yazi, r, g, b] of [["#FBBF24", 245, 158, 11], ["#7DD3FC", 56, 189, 248]] as const) {
    const kar = (v: number, i: number) => Math.round(v * 0.16 + parseInt(z.slice(1 + i * 2, 3 + i * 2), 16) * 0.84).toString(16).padStart(2, "0");
    assert.ok(kontrast(yazi, `#${kar(r, 0)}${kar(g, 1)}${kar(b, 2)}`) >= 4.5, yazi);
  }
  // tuvaldeki haplar: «Şimdi» ve EAK rozeti açık yazı / koyu yazı çiftleriyle, zaman hapı mavi zeminde lacivert yazıyla okunur
  assert.match(cizim, new RegExp(`bg: "${z}"`), "tuval zemini CSS jetonuyla aynı değer");
  assert.ok(kontrast("#F8FAFC", z) >= 7, "«Şimdi» hapı");
  assert.ok(kontrast("#F8FAFC", "#24344D") >= 7, "EAK rozeti");
  assert.ok(kontrast("#071324", "#38BDF8") >= 7, "zaman hapı");
  // odak: sayfanın turuncu halkası koyu zeminde yetersiz kalır; tuval ve konsol içinde açık renk halka
  assert.match(css, /\.vt \.vt-konsol :focus-visible, \.vt \.vt-tuval :focus-visible \{ outline-color: var\(--vt-t-yazi\); \}/);
  // şerit ve gösterge yazıları (DOM) ≥ 12 px ve rakamlar eş genişlikli
  for (const s of [".vt-tel__zaman", ".vt-tel__olcumler"]) assert.match(css, new RegExp(`\\${s} \\{[^}]*font-variant-numeric: tabular-nums;`), `${s}: tabular-nums`);
  for (const m of css.matchAll(/\.vt-(?:tel|olcum|tlejant|oynat|sekme|konsol)[\w-]* (?:dt |dd |b )?\{[^}]*?font(?:-size)?: (?:\d+ )?([\d.]+)px/g)) assert.ok(Number(m[1]) >= 12, m[0]);
  // tuvalin İÇİNDEKİ yazılar referans telemetri tuvaliyle birebirdir: eksen 500 / 11 px, haplar ve rozet 600 / 10,5 px (IBM Plex
  // Sans; rakamları eş genişliklidir). Bu iki boyut vitrinin 12 px tabanının bilinen tek istisnasıdır (jetonlar.md) ve başka boyut yoktur
  assert.match(cizim, /const FONT_AXIS = '500 11px "IBM Plex Sans", "IBM Plex Sans Yedek", system-ui, sans-serif';/);
  assert.match(cizim, /const FONT_PILL = '600 10\.5px "IBM Plex Sans", "IBM Plex Sans Yedek", system-ui, sans-serif';/);
  assert.deepEqual([...cizim.matchAll(/\b([\d.]+)px/g)].map((m) => m[1]), ["11", "10.5"], "tuvalde yalnız bu iki yazı boyutu");
  assert.deepEqual([...new Set([...cizim.matchAll(/ctx\.font = (\w+);/g)].map((m) => m[1]))].sort(), ["FONT_AXIS", "FONT_PILL"]);
  assert.match(css, /\.vt-oynat \{[^}]*min-width: 28px; min-height: 28px;/);
  assert.match(css, /\.vt \.vt-oynat \{ min-width: 44px; min-height: 44px; \}/, "dokunmatikte 44 px hedef");
  // gösterge düğmesi 28 px hap olarak kalır; dokunma alanı görünmez bir katmanla 44 px'e çıkar (satır aralığı 16 px: alanlar üst üste binmez)
  assert.match(css, /\.vt-tlejant__dugme \{ position: relative;[^}]*padding: 4px 8px;[^}]*font: 500 12px\/18px var\(--vt-sans\);/);
  assert.match(css, /\.vt \.vt-tlejant \{ row-gap: 16px; \}\n  \.vt \.vt-tlejant__dugme::before \{ content: ""; position: absolute; inset: -9px -4px; \}/);
  assert.match(css, /\.vt-sekme \{[^}]*min-height: 44px;/);
  for (const s of [".vt-sekme", ".vt-oynat"]) assert.match(css, new RegExp(`\\${s} \\{[^}]*touch-action: manipulation;`), `${s}: çift dokunma yakınlaştırması yok`);
  assert.match(css, /\.vt-cizim__alan \{[^}]*touch-action: pan-y;[^}]*user-select: none; \}/, "taranırken sayfa dikey kayar, yazı seçilmez");
  assert.match(css, /\.vt-cizim__tuval \{ position: absolute; inset: 0; display: block; width: 100%; height: 100%; \}/, "tuval kabını doldurur: arabelleği cihaz piksel oranıyla büyür, yerleşimi değişmez");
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
  // koyu tuval paleti: kehribar = gerçekleşen, gök mavisi = tahmin / program / aralık; fazla üretim yeşil, eksik üretim gül
  assert.equal(jeton("--vt-t-gercek"), "#F59E0B");
  assert.equal(jeton("--vt-t-tahmin"), "#38BDF8");
  assert.equal(jeton("--vt-t-fazla"), "#34D399");
  assert.equal(jeton("--vt-t-eksik"), "#FB7185");
  assert.equal(jeton("--vt-t-sinir"), "#94A3B8");
  assert.equal(jeton("--vt-t-gok"), "#FDE047");
  assert.equal(jeton("--vt-t-yazi"), "#F1F5F9");
  assert.equal(jeton("--vt-t-soluk"), "#94A3B8");
  // tuval çizicisi AYNI değerleri kullanır: şerit imi ile çizgi aynı renktir
  const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(", ");
  assert.match(cizim, new RegExp(`amber: "${jeton("--vt-t-gercek")}"`));
  assert.match(cizim, new RegExp(`blue: "${jeton("--vt-t-tahmin")}"`));
  assert.match(cizim, new RegExp(`axisText: "${jeton("--vt-t-soluk")}"`));
  assert.match(cizim, new RegExp(`surplusFill: "rgba\\(${rgb(jeton("--vt-t-fazla"))}, 0\\.22\\)"`));
  assert.match(cizim, new RegExp(`deficitFill: "rgba\\(${rgb(jeton("--vt-t-eksik"))}, 0\\.20\\)"`));
  assert.match(cizim, new RegExp(`eakStroke: "rgba\\(${rgb(jeton("--vt-t-sinir"))}, 0\\.45\\)"`));
  assert.match(cizim, new RegExp(`clearSkyStroke: "rgba\\(${rgb(jeton("--vt-t-gok"))}, 0\\.24\\)"`));
  assert.match(cizim, new RegExp(`blueBand: "rgba\\(${rgb(jeton("--vt-t-tahmin"))}, 0\\.22\\)"`));
  assert.deepEqual(kullanan("--vt-t-gercek"), [".vt-tim--gercek"], "kehribar yalnız gerçekleşen üretim");
  assert.deepEqual(kullanan("--vt-t-tahmin"), [".vt-tim--tahmin"]);
  assert.deepEqual(kullanan("--vt-t-fazla"), [".vt-olcum dd.vt-olcum__deger--fazla", ".vt-tim--fark"]);
  assert.deepEqual(kullanan("--vt-t-eksik"), [".vt-olcum dd.vt-olcum__deger--eksik", ".vt-tim--fark"]);
  assert.deepEqual(kullanan("--vt-t-gok"), [".vt-tim--gok"]);
  assert.match(css, /\.vt-tel__rozet--gercek \{ background: rgba\(245, 158, 11, \.16\); color: #FBBF24; \}/, "kehribar rozet yalnız gerçekleşen anında");
  assert.match(css, /\.vt-tel__rozet--tahmin \{ background: rgba\(56, 189, 248, \.16\); color: #7DD3FC; \}/);
  // çizicide kehribar yalnız gerçekleşen katmanında (alan + çizgi), «Şimdi» noktasında ve gerçekleşenin öncü noktasında
  const kullanim = cizim.slice(cizim.indexOf("export function renderFrame"));
  assert.deepEqual([...kullanim.matchAll(/pal\.(amber\w*)/g)].map((m) => m[1]), ["amberTop", "amberMid", "amberBot", "amberStroke", "amber", "amber", "amber"]);
  assert.equal([...kullanim.matchAll(/245, 158, 11/g)].length, 3, "kehribar hale: «Şimdi» nabzı + iki gerçekleşen öncü noktası");
  const gercekKatmani = kullanim.slice(kullanim.indexOf("// KATMAN B"), kullanim.indexOf("// KATMAN C"));
  assert.match(gercekKatmani, /data\.mode === "flow3d" \|\| data\.mode === "actual"/, "program görünümünde gerçekleşen katmanı çizilmez");
  const programCizimi = kullanim.slice(kullanim.indexOf("// KATMAN F"), kullanim.indexOf("// KATMAN H"));
  assert.doesNotMatch(programCizimi, /pal\.(amber|surplus|deficit|clearSky)/, "program ve EAK katmanında kehribar, yeşil, gül ve sarı yok");
  // yeşil ve gül yalnız sapma bölgelerinde; vurgu turuncusu ve güneş sarısı grafikte veri rengi değil
  assert.deepEqual([...kullanim.matchAll(/pal\.(surplusFill|deficitFill)/g)].map((m) => m[1]), ["surplusFill", "deficitFill"], "fazla / eksik rengi tek yerde: sapma bölgesi");
  assert.match(kullanim, /ctx\.fillStyle = midDiff > 0 \? pal\.surplusFill : pal\.deficitFill;/);
  for (const m of css.matchAll(/\.vt-(tim|tel|olcum|cizim|tlejant)[\w-]* \{[^}]*\}/g)) assert.doesNotMatch(m[0], /--vt-turuncu|--vt-gunes/, m[0]);
  for (const m of css.matchAll(/--vt-t-([\w-]+): (#[0-9A-Fa-f]{6})/g)) {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(m[2].slice(i, i + 2), 16));
    assert.ok(m[1] === "fazla" || !(g > r + 24 && g > b + 24), `yeşil ağırlıklı tuval rengi (yalnız fazla üretim çubuğu yeşildir): ${m[0]}`);
  }
  // jilet gibi net: kalınlıklar referansla birebir (CSS pikseli; arabellek cihaz piksel oranıyla büyür), bulanıklık ve gölge yok
  assert.deepEqual([...kullanim.matchAll(/ctx\.lineWidth = ([\d.]+);/g)].map((m) => Number(m[1])), [1, 1.1, 1.35, 2.1, 2.4, 1.5, 2.2, 1, 1, 1.5, 1, 2.4, 1],
    "ızgara 1 · açık gökyüzü 1,1 · gerçekleşen 1,35 · tahmin 2,1 · program eğrisi 2,4 · düğüm 1,5 · plato 2,2 · EAK 1 · «Şimdi» 1 + 1,5 · huzme 1 · öncü nokta 2,4 · çentik 1");
  assert.doesNotMatch(cizim, /shadowBlur|shadowColor|ctx\.filter\b|globalCompositeOperation/);
  assert.doesNotMatch(css, /stroke-dasharray|dashed|fill-opacity/);
  // kesikli çizgi yalnız iki yerde: en arkadaki noktalı açık gökyüzü yayı (2/4) ve EAK sınırı (4/4)
  assert.deepEqual([...cizim.matchAll(/setLineDash\(\[([^\]]+)\]\)/g)].map((m) => m[1]), ["2, 4", "4, 4"]);
  // EAK rozeti çizim alanının sağında durur ve tuvalin sağ kenarından taşmaz (dar hero ve telefon dâhil)
  assert.match(cizim, /const bx = Math\.min\(pad\.left \+ plotW \+ 8, cssW - bw - 2\);/);
});

test("geniş hero: sol metin ≈ %37, sağ konsol ≈ %63; konsol sütununu uçtan uca doldurur, üst çubuk tek satır", () => {
  // 1216 px ve üstü: kap 1168 px, sütun aralığı 48 px → konsol (1168 − 48) × 1,38 / 2,2 ≈ 703 px (hedef 680–760 px)
  assert.match(css, /\.vt-hero__ic \{ display: grid; grid-template-columns: minmax\(0, \.82fr\) minmax\(0, 1\.38fr\); column-gap: 48px; align-items: center; \}/);
  assert.match(css, /--vt-kap: 1168px; --vt-kenar: 24px;/);
  const konsol = (1168 - 48) * 1.38 / (0.82 + 1.38);
  assert.ok(konsol >= 680 && konsol <= 760, `konsol ${konsol.toFixed(1)} px`);
  // sağ sütunda boşluk yok: konsol sütunu doldurur ve sol metinle dikeyde ortalanır; süs katmanı (disk, doku) yerleşimden yer yemez
  assert.match(css, /\.vt-hero__sag \{ position: relative; \}/);
  assert.match(css, /\.vt-hero__sus \{ position: absolute; inset: -56px 0; pointer-events: none; \}/);
  assert.doesNotMatch(css, /vt-karo|\.vt-hero__sag \{[^}]*padding: \d\dpx/, "karo ya da karo için ayrılmış boşluk kalmadı");
  const blok = (g: number) => { const b = css.indexOf(`@media (max-width: ${g}px) {`); return css.slice(b, css.indexOf("\n}\n", b)); };
  assert.match(blok(1215), /\.vt \.vt-hero__ic \{ grid-template-columns: minmax\(0, \.9fr\) minmax\(0, 1\.3fr\); column-gap: 32px; \}\n  \.vt \.vt-hero__sus \{ inset: 0 0 -56px; \}/);
  assert.match(blok(1023), /\.vt \.vt-hero__ic \{ grid-template-columns: minmax\(0, 1fr\); row-gap: 40px; \}/);
  // üst çubuk: sekmeler solda, etiket + Duraklat / Oynat sağda, aynı satırda; yalnız dar kapta (< 480 px) alt satıra iner
  assert.match(css, /\.vt-konsol__ust \{ display: flex; align-items: stretch; justify-content: space-between; column-gap: 8px; border-bottom: 1px solid var\(--vt-t-cam\); \}/);
  assert.match(css, /\.vt-konsol__denetim \{ flex: none; display: flex; align-items: center;/);
  assert.equal([...css.matchAll(/\.vt-konsol__ust \{[^}]*flex-wrap: wrap/g)].length, 1);
  assert.match(css, /@container \(max-width: 479px\) \{\n  \.vt \.vt-konsol__ust \{ flex-wrap: wrap;/);
  // ürün panoları: tuval kartın genişliğini kullanır (iç yan boşluk 16 + 12 px); orta genişlikte görsel sütunu büyür
  assert.match(css, /\.vt-pano \{ position: relative; z-index: 1; padding: 20px 16px 18px;/);
  assert.match(css, /\.vt-tuval \{ margin-top: 14px; padding: 12px;/);
  assert.match(blok(1215), /\.vt \.vt-satir \{ grid-template-columns: minmax\(0, 600fr\) minmax\(0, 408fr\); column-gap: 40px; padding: 0; \}\n  \.vt \.vt-satir--ters \{ grid-template-columns: minmax\(0, 408fr\) minmax\(0, 600fr\); \}/);
  // sekme değişirken konsol yüksekliği oynamaz: not ve gösterge için ayrılmış asgari yükseklikler
  assert.match(css, /@container \(max-width: 689px\) \{\n(?:  .*\n)*  \.vt \.vt-konsol__not \{ min-height: 50px; \}/);
  assert.match(css, /\.vt \.vt-konsol \.vt-tlejant \{ min-height: 83px; align-content: flex-start; \}/);
});

test("duyarlı düzen: 1215 / 1023 / 767 / 479 px kırılımları; dar ekranda tek sütun, yapışık üst çubuk ve taşmayan bölüm şeridi", () => {
  for (const g of [1215, 1023, 767, 479]) assert.ok(css.includes(`@media (max-width: ${g}px) {`), `${g} px kırılımı`);
  const blok = (g: number) => { const b = css.indexOf(`@media (max-width: ${g}px) {`); return css.slice(b, css.indexOf("\n}\n", b)); };
  assert.match(blok(1023), /\.vt \.vt-nav, \.vt \.vt-ust__giris \{ display: none; \}/);
  // bölüm şeridi dar ekranda da çalışır: liste yatay kaydırılır (çubuğu gizli, uçları solar), çağrı ≤ 767 px'te, sayfa adı ≤ 479 px'te gizlenir
  for (const g of [1215, 1023, 767, 479]) assert.doesNotMatch(blok(g), /\.vt-altnav[^_{]*\{ display: none/, `${g}: şerit kapatılmaz`);
  assert.match(css, /\.vt-altnav__liste \{[^}]*min-width: 0;[^}]*overflow-x: auto; scrollbar-width: none; \}\n\.vt-altnav__liste::-webkit-scrollbar \{ display: none; \}/);
  assert.match(blok(1023), /\.vt \.vt-altnav__liste \{ -webkit-mask-image: linear-gradient\(90deg, transparent, #000 14px, #000 calc\(100% - 14px\), transparent\);/);
  assert.match(blok(767), /\.vt \.vt-altnav__eylem \{ display: none; \}/);
  assert.match(blok(479), /\.vt \.vt-imza__ayrac, \.vt \.vt-imza__ad \{ display: none; \}/);
  assert.match(blok(1023), /\.vt \.vt-menu-dugme \{ display: inline-flex; \}/);
  // üst çubuk her genişlikte yapışık (taban kural): hero geçilince `inert` ile yukarı çekilir, yerini bölüm şeridi alır
  assert.match(css, /\n\.vt-ust \{ position: sticky; top: 0; z-index: 40;/);
  assert.doesNotMatch(blok(1023), /\.vt \.vt-ust \{/);
  assert.match(blok(1023), /\.vt \.vt-nedir__ic, \.vt \.vt-satir, \.vt \.vt-satir--ters, \.vt \.vt-ikili, \.vt \.vt-basvuru \{ grid-template-columns: minmax\(0, 1fr\);/);
  assert.match(blok(1023), /\.vt \.vt-izgara \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);/);
  assert.match(blok(767), /\.vt \.vt-izgara, \.vt \.vt-izgara--2, \.vt \.vt-tanimlar \{ grid-template-columns: minmax\(0, 1fr\);/);
  assert.match(blok(767), /\.vt \.vt-form__gonder \{ width: 100%; \}/);
  assert.match(blok(479), /\.vt \.vt-eylemler \{ flex-direction: column; align-items: stretch;/);
  // taşma güvencesi: ızgara sütunları minmax(0, …) ile kurulur (içerik sütunu genişletemez)
  for (const m of css.matchAll(/grid-template-columns: ([^;]+);/g)) assert.match(m[1], /minmax\(0, /, `taşabilir sütun: ${m[1]}`);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{\n  \.vt \*, \.vt \*::before, \.vt \*::after \{ transition: none !important; \}\n\}/);
  assert.doesNotMatch(css, /100dvh|scrollbar-gutter/);
});
