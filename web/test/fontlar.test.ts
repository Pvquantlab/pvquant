// v2.384 — Fontlar kendi sunucumuzdan: Google Fonts isteği kalmamalı (KVKK + açılış hızı).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");

test("hiçbir giriş dosyası Google Fonts'a istek atmaz", () => {
  for (const yol of ["../index.html", "../src/index.css", "../src/main.tsx", "../src/fontlar.ts"]) {
    assert.doesNotMatch(oku(yol), /fonts\.(googleapis|gstatic)\.com/, yol);
  }
});

test("vitrin yazısı IBM Plex Sans (29.12.2026 Solargis katmanı): dört ağırlık, yerel woff2 (latin + Türkçe alt küme), lisans yanında; serif yok", () => {
  const vitrin = oku("../src/features/vitrin/fontlar.ts");
  assert.doesNotMatch(vitrin, /fonts\.(googleapis|gstatic)\.com/);
  assert.ok(vitrin.includes('import "./font/plex-sans.css";'), "Plex Sans yüzleri yerel CSS'ten");
  assert.doesNotMatch(vitrin, /bricolage|source-|space-grotesk/);
  const css = oku("../src/features/vitrin/vitrin.css");
  assert.match(css, /--vt-sans: 'IBM Plex Sans', 'IBM Plex Sans Yedek', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Arial, sans-serif;/);
  assert.equal((css.match(/--vt-sans: /g) ?? []).length, 1, "tek tanım: katman üstüne katman yok");
  assert.doesNotMatch(css, /--vt-baslik|--vt-mono/, "başlık ve gövde tek aile; eş aralıklı aile yok");
  // sekiz yüz: ağırlık başına latin dosyası + Türkçe alt küme; dosyalar depoda
  const yuzler = [...oku("../src/features/vitrin/font/plex-sans.css").matchAll(/@font-face\s*\{([^}]*)\}/g)].map((m) => m[1]);
  assert.equal(yuzler.length, 8);
  for (const [i, agirlik] of ["400", "500", "600", "700"].entries()) {
    const [latin, tr] = [yuzler[2 * i], yuzler[2 * i + 1]];
    for (const y of [latin, tr]) {
      assert.match(y, /font-family: 'IBM Plex Sans';/);
      assert.match(y, new RegExp(`font-weight: ${agirlik};`));
      assert.match(y, /font-display: swap;/);
    }
    assert.match(latin, new RegExp(`src: url\\(\\./plex-sans-latin-${agirlik}\\.woff2\\)`));
    assert.match(latin, /unicode-range: U\+0000-00FF,U\+0131,/, "ı latin yüzünde");
    assert.match(tr, new RegExp(`src: url\\(\\./plex-sans-tr-${agirlik}\\.woff2\\)`));
    assert.match(tr, /unicode-range: U\+011E-011F,U\+0130,U\+015E-015F,U\+20BA;/, "sıra şart: Türkçe alt küme latin yüzünden sonra");
    assert.ok(statSync(new URL(`../src/features/vitrin/font/plex-sans-latin-${agirlik}.woff2`, import.meta.url)).size > 15_000);
    const trBoy = statSync(new URL(`../src/features/vitrin/font/plex-sans-tr-${agirlik}.woff2`, import.meta.url)).size;
    assert.ok(trBoy > 500 && trBoy < 5000, `Türkçe alt küme ${agirlik}: ${trBoy} B`);
  }
  assert.match(oku("../src/features/vitrin/font/OFL-Plex.txt"), /SIL Open Font License, Version 1\.1/);
  // Inter Tight içe aktarmaları yerinde: dosyaları vitrin modülü yükler, panel aynı yüzleri kullanır (aşağıdaki panel testi)
  for (const agirlik of ["300", "400", "500", "600"]) assert.ok(vitrin.includes(`@fontsource/inter-tight/${agirlik}.css`), `Inter Tight ${agirlik}`);
});

test("vitrin metni yalnız latin yüzü + Türkçe alt kümeyle dizilir: latin-ext gerektiren harf yok", () => {
  // Fontsource latin aralığı + Türkçe alt küme (font/plex-sans.css ile aynı)
  const ARALIK: readonly (readonly [number, number])[] = [[0x0000, 0x00FF], [0x0131, 0x0131], [0x0152, 0x0153], [0x02BB, 0x02BC], [0x02C6, 0x02C6], [0x02DA, 0x02DA], [0x02DC, 0x02DC],
    [0x2000, 0x206F], [0x20AC, 0x20AC], [0x2122, 0x2122], [0x2191, 0x2191], [0x2193, 0x2193], [0x2212, 0x2212], [0x2215, 0x2215],
    [0x011E, 0x011F], [0x0130, 0x0130], [0x015E, 0x015F], [0x20BA, 0x20BA]];
  const kapsar = (k: number) => ARALIK.some(([a, b]) => k >= a && k <= b);
  const kok = new URL("../src/features/vitrin/", import.meta.url);
  const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1").replace(/\\u([0-9a-fA-F]{4})/g, (_, h) => String.fromCharCode(parseInt(h, 16)));
  let taranan = 0;
  for (const ad of readdirSync(kok).filter((a) => /\.tsx?$/.test(a))) {
    for (const harf of yorumsuz(oku(`../src/features/vitrin/${ad}`))) {
      taranan++;
      assert.ok(kapsar(harf.codePointAt(0)!), `${ad}: «${harf}» (U+${harf.codePointAt(0)!.toString(16).toUpperCase()}) yüklü yüzlerde yok`);
    }
  }
  assert.ok(taranan > 30_000, `taranan harf ${taranan}`);
});

test("panel aileleri @fontsource'tan yüklenir; panel kabuğu yığını (müşteri ve platform) 'IBM Plex Sans' ile, sabit yüzler (giriş ekranları, vitrin) 'Inter Variable' ile başlar", () => {
  const fontlar = oku("../src/fontlar.ts");
  for (const paket of ["@fontsource-variable/inter/opsz.css", "@fontsource/ibm-plex-mono/"]) {
    assert.ok(fontlar.includes(paket), paket);
  }
  // 22.10 tek tasarım sistemi: başlık ailesi vitrinle ortak Inter Tight; Space Grotesk bayt yükü olarak geri gelmesin
  assert.doesNotMatch(fontlar, /space-grotesk/);
  assert.match(oku("../src/main.tsx"), /import ['"]\.\/fontlar['"]/);
  // Faz 2 (25.12.2026, ürün sahibi kararı): müşteri panelinin ailesi IBM Plex Sans (16.11 «tek aile Inter» kararının yerine); Inter yığında yedek.
  // Giriş ekranları (platform giriş kapısı dâhil) ve vitrin sabitleme bloğunda eski yığında kalır. Plex Sans dosyaları giriş demetine girmez (bekçi: panel/faz2-tasarim-sistemi.test.ts).
  // 26.12.2026 (ürün sahibi kararı): platform kabuğu Solargis standardına alındı ve sabitleme bloğundan çıktı; seçicide artık yalnız giriş ve vitrin var.
  assert.match(oku("../src/index.css"), /^:root \{[^}]*?\n  --font: 'IBM Plex Sans', 'Inter Variable', 'Inter'/);
  assert.match(oku("../src/index.css"), /:root:where\(:has\(\.giris\), :has\(\.vt\)\) \{\n[^}]*?--font: 'Inter Variable', 'Inter', system-ui, -apple-system, sans-serif;/);
  // 16.11 tek aile: panelde display = gövde ailesi; Inter Tight yalnız vitrin. .mono veri rolü gövde ailesinde, Plex yalnız kod.
  assert.match(oku("../src/index.css"), /^:root \{[^}]*?\n  --display: 'IBM Plex Sans', 'Inter Variable', 'Inter'/);
  assert.match(oku("../src/index.css"), /:root:where\(:has\(\.giris\), :has\(\.vt\)\) \{\n[^}]*?--display: 'Inter Variable', 'Inter', system-ui, -apple-system, sans-serif;/);
  assert.match(oku("../src/index.css"), /\.mono \{ font-family: var\(--font\); font-variant-numeric: tabular-nums; \}/);
  // 16.11 inceleme: tabular ve b/strong 600 PANEL köküne bağlı (vitrin .vt hariç, :where ile sıfır özgüllük); body düzeyinde değil
  assert.match(oku("../src/index.css"), /:where\(body:not\(:has\(\.vt\)\)\) \{ font-variant-numeric: tabular-nums; \}/);
  assert.match(oku("../src/index.css"), /:where\(body:not\(:has\(\.vt\)\)\) :where\(b, strong\) \{ font-weight: 600; \}/);
  assert.doesNotMatch(oku("../src/index.css"), /^body \{[^}]*font-variant-numeric/m);
  assert.doesNotMatch(oku("../src/index.css"), /^b, strong \{/m);
  assert.doesNotMatch(oku("../src/features/sayfalar/ProductionForecastChart.tsx"), /(font|fontFamily): ["'`][^\n]*(IBM Plex Mono|Inter Tight)/);
  // Inter Tight dosyalarını vitrin yükler; Vitrin.tsx tembel değil, ana pakette — panel de aynı yüzleri görür
  assert.match(oku("../src/App.tsx"), /import \{ Vitrin \} from "\.\/features\/vitrin\/Vitrin";/);
  assert.match(oku("../src/features/vitrin/Vitrin.tsx"), /import "\.\/fontlar";/);
});

// Türkçe harf alt kümesi ve ön yükleme
test("ön yükleme: ilk ekranın üç ağırlığı (400 / 600 / 700) latin + Türkçe alt küme; latin-ext, 500 ve Inter Tight ön yüklenmez", () => {
  const vitrin = oku("../src/features/vitrin/fontlar.ts");
  const tr = vitrin.indexOf('import "./font/inter-tight-tr.css"');
  assert.ok(tr > 0, "Inter Tight Türkçe alt kümesi içe aktarılmalı (panel)");
  // sıra şart: çakışan unicode-range'de tarayıcı SON tanımlanan yüzü önce dener
  for (const agirlik of ["300", "400", "500", "600"]) {
    assert.ok(vitrin.indexOf(`@fontsource/inter-tight/${agirlik}.css`) < tr, `Türkçe alt küme ${agirlik}'den sonra gelmeli`);
  }
  const css = oku("../src/features/vitrin/font/inter-tight-tr.css");
  const yuzler = [...css.matchAll(/@font-face\s*\{([^}]*)\}/g)].map((m) => m[1]);
  assert.equal(yuzler.length, 3);
  for (const [i, agirlik] of ["400", "500", "600"].entries()) {
    assert.match(yuzler[i], new RegExp(`font-weight: ${agirlik};`));
    assert.match(yuzler[i], /font-family: 'Inter Tight';/);
    assert.match(yuzler[i], new RegExp(`src: url\\(\\./inter-tight-tr-${agirlik}\\.woff2\\)`));
    assert.match(yuzler[i], /unicode-range: U\+011E-011F,U\+0130,U\+015E-015F,U\+20BA;/);
  }
  const yapi = oku("../vite.config.ts");
  const kritik = /const KRITIK_FONT = (\/.*\/)\n/.exec(yapi)?.[1] ?? "";
  assert.ok(kritik, "KRITIK_FONT bulunamadı");
  const re = new RegExp(kritik.slice(1, -1));
  for (const ad of ["plex-sans-latin-400-AbC123xy.woff2", "plex-sans-tr-400-AbC123xy.woff2", "plex-sans-latin-600-AbC123xy.woff2", "plex-sans-tr-600-AbC123xy.woff2",
    "plex-sans-latin-700-AbC123xy.woff2", "plex-sans-tr-700-AbC123xy.woff2", "ibm-plex-sans-latin-700-normal-AbC123xy.woff2"]) {
    assert.ok(re.test(ad), `ön yüklenmeli: ${ad}`);
  }
  for (const ad of ["plex-sans-latin-500-AbC123xy.woff2", "plex-sans-tr-500-AbC123xy.woff2", "ibm-plex-sans-latin-ext-400-normal-AbC123xy.woff2", "ibm-plex-sans-cyrillic-400-normal-AbC123xy.woff2",
    "inter-tight-latin-500-normal-AbC123xy.woff2", "inter-tight-tr-600-AbC123xy.woff2", "ibm-plex-mono-latin-400-normal-AbC123xy.woff2"]) {
    assert.ok(!re.test(ad), `ön yüklenmemeli: ${ad}`);
  }
  // Türkçe yüzler CSS'e gömülmez (gömülü yüz ilk karede yedek fontla çizdiriyordu): 5 KB altı olsalar da ayrı dosya kalırlar
  assert.match(yapi, /assetsInlineLimit: \(dosya\) => \(\/\(inter-tight\|plex-sans\)-tr-\\d\{3\}\\\.woff2\$\/\.test\(dosya\) \? false : undefined\)/);
});

test("panel fontları toplu ağırlık dosyalarından: tek alt küme (unicode-range'siz) içe aktarma yok", () => {
  const fontlar = oku("../src/fontlar.ts");
  assert.doesNotMatch(fontlar, /@fontsource\/[\w-]+\/latin(-ext)?(-\d{3})?\.css/);
  for (const d of ["ibm-plex-mono/400", "ibm-plex-mono/500", "ibm-plex-mono/600"]) {
    assert.ok(fontlar.includes(`@fontsource/${d}.css`), d);
  }
});

// FOUT kayması ve Firefox'un gereksiz latin-ext inişi. 29.12.2026: yedek yüzler IBM Plex Sans'a göre.
test("vitrin: metrik eşlemeli yedek yüzler <head>'de satır içi; Inter Tight latin-ext aralığı tr/latin yüzlerinin çizdiğini kapsamaz", () => {
  const yedek = oku("../src/features/vitrin/font/plex-sans-yedek.css");
  const yuz = [...yedek.matchAll(/@font-face \{([\s\S]*?)\}/g)].map((m) => m[1]);
  assert.equal(yuz.length, 4, "dört ağırlık aralığı");
  for (const [agirlik, boy, ust, alt] of [["100 449", "100.06%", "102.44%", "27.48%"], ["450 549", "102.36%", "100.14%", "26.87%"], ["550 649", "97.30%", "105.34%", "28.26%"], ["650 900", "98.79%", "103.76%", "27.84%"]]) {
    const y = yuz.find((x) => x.includes(`font-weight: ${agirlik};`));
    assert.ok(y, agirlik);
    assert.match(y, /font-family: 'IBM Plex Sans Yedek';/);
    assert.match(y, new RegExp(`size-adjust: ${boy.replace(".", "\\.")};`));
    assert.match(y, new RegExp(`ascent-override: ${ust.replace(".", "\\.")};`));
    assert.match(y, new RegExp(`descent-override: ${alt.replace(".", "\\.")};`));
    assert.match(y, /line-gap-override: 0%;/);
    assert.match(y, /src: local\(/, "yalnız yerel font: ağdan bayt yok");
    assert.doesNotMatch(y, /url\(/);
  }
  // tek kaynak: <head>'de satır içi (Firefox yüklenmemiş local() yüzü atlıyor); CSS demetine ikinci kez girmez
  assert.ok(!oku("../src/features/vitrin/fontlar.ts").includes('import "./font/plex-sans-yedek.css";'), "yedek CSS demetinde olmamalı");
  const yapi = oku("../vite.config.ts");
  assert.match(yapi, /plugins: \[interTightAralik\(\), react\(\), fontOnYukle\(\), yedekFont\(\), vitrinKabugu\(\), cssGom\(\), fontBekle\(\)\]/);
  assert.match(yapi, /new URL\('\.\/src\/features\/vitrin\/font\/plex-sans-yedek\.css', import\.meta\.url\)/);
  assert.ok(yapi.includes(`["400","600","700"].forEach(function(w){document.fonts.load(w+" 1em \\'IBM Plex Sans Yedek\\'").catch(function(){})})`), "yerel yüzler CSS inmeden yüklenir; yerel font yoksa (Android) red yakalanır");
  assert.ok(yapi.includes("'U+0100-011D,U+0120-012F,U+0132-015D,U+0160-02BA,'"), "ğ İ ı ş Inter Tight latin-ext'ten çıkar");
  assert.ok(yapi.includes("'U+20AD-20B9,U+20BB-20C0,'"), "₺ Inter Tight latin-ext'ten çıkar");
});
