/** Solargis PDF standardı (26.12.2026, ürün sahibi kararı) — bekçi. Müşteri panelinin yazı tipi, paleti, geometrisi ve grafik dili Masaüstündeki
 *  üç Solargis Evaluate PDF'inden ÖLÇÜLEREK alınmıştır (.claude/skills/pvquant-tasarim/referans/solargis-pdf.md). Bu dosya ölçülen değerlerin kodda
 *  durduğunu, belgeyle aynı olduğunu, giriş / vitrin yüzlerine sızmadığını (26.12.2026: platform kabuğu standarda alındı) ve veri renk sözleşmesinin (mavi = tahmin, amber = yalnız
 *  gerçekleşen) korunduğunu doğrular. Kaynak metni ve hesap: tarayıcı gerekmez. */
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "");
const css = oku("../../src/index.css");
const blok = (bas: string) => { const i = css.indexOf(bas); assert.ok(i >= 0, `blok bulunamadı: ${bas}`); return yorumsuz(css.slice(i, css.indexOf("\n}", i))); };
const jetonlar = (b: string) => new Map([...b.matchAll(/(?<![a-z0-9-])(--[a-z0-9-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()] as const));
const ACIK = jetonlar(blok(":root {")), KOYU = jetonlar(blok('[data-tema="koyu"] {'));
const SABIT_ACIK = jetonlar(blok(':root:where(:has(.giris), :has(.vt)) {'));
const belge = oku("../../../.claude/skills/pvquant-tasarim/referans/solargis-pdf.md");
const rapor = yorumsuz(oku("../../src/shell/rapor.css"));
const KAPSAM = ':where(.kabuk)';   // 26.12.2026: müşteri ve platform kabuğu aynı rapor katmanını okur; giriş ve vitrin kabuğun dışında

type Renk = [number, number, number, number];
const renk = (v: string): Renk => {
  const h = /^#([0-9a-f]{6})$/i.exec(v); if (h) return [parseInt(h[1].slice(0, 2), 16), parseInt(h[1].slice(2, 4), 16), parseInt(h[1].slice(4, 6), 16), 1];
  const m = /^rgba?\(([^)]+)\)$/.exec(v); assert.ok(m, `renk çözülemedi: ${v}`); const p = m[1].split(",").map((x) => Number(x.trim())); return [p[0], p[1], p[2], p[3] ?? 1];
};
const parlaklik = (c: number[]) => { const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
const ustune = (u: Renk, a: Renk): Renk => [u[0] * u[3] + a[0] * (1 - u[3]), u[1] * u[3] + a[1] * (1 - u[3]), u[2] * u[3] + a[2] * (1 - u[3]), 1];
const kontrast = (a: Renk, b: Renk) => { const x = parlaklik(a), y = parlaklik(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };

test("PDF'ten ölçülen açık yüz değerleri jeton katmanında birebir ve adli çıkarım belgesinde yazılı", () => {
  // [jeton, PDF değeri] — referans/solargis-pdf.md «3. Renk — açık yüz» tablosu
  const OLCUM: [string, string][] = [
    ["--kart", "#FFFFFF"], ["--zemin", "#F4F5F7"], ["--dolgu-hafif", "#F4F5F7"], ["--tablo-bas", "#EEEEEE"], ["--dolgu", "#EDEFF1"],
    ["--metin", "#000000"], ["--ikincil", "#555555"], ["--soluk", "#656565"],
    ["--kenar-guclu", "#AAAAAA"], ["--kenar", "#D0D5DB"], ["--kenar-hafif", "#E6E6E6"], ["--kural", "#333333"],
    ["--vurgu", "#16253B"], ["--vurgu-2", "#364863"], ["--mercan", "#E44848"], ["--hata", "#CC0000"],
    ["--chart-grid", "#E6E6E6"], ["--chart-baseline", "#333333"], ["--chart-limit", "#4B5B75"], ["--chart-p50-future", "#517FDB"],
    ["--seri-pvout", "#E44848"], ["--seri-ghi", "#517FDB"], ["--seri-dni", "#F9824A"], ["--seri-dif", "#66D4CC"], ["--seri-gti", "#71BF39"],
    ["--seri-optimum", "#58AC27"], ["--seri-kirpma", "#FFB32D"], ["--seri-gece", "#A5ADBA"], ["--seri-ref", "#16253B"], ["--ch-cubuk", "#E44848"],
    ["--isi-1", "#BCCEC1"], ["--isi-2", "#FDE19C"], ["--isi-3", "#FFBE8C"], ["--isi-4", "#F2906D"], ["--isi-5", "#E7695D"],
  ];
  for (const [j, v] of OLCUM) { assert.equal(ACIK.get(j), v, `${j} açık`); assert.ok(belge.includes("`" + v + "`"), `solargis-pdf.md: ${v} (${j}) ölçüm tablosunda yok`); }
  // belirsizlik bantları PDF'in p01–p99 / p10–p90 grileri (%80 saydam)
  assert.equal(ACIK.get("--chart-band-future"), "rgba(223,226,231,.8)"); assert.equal(ACIK.get("--chart-band2-future"), "rgba(208,213,219,.8)");
  for (const v of ["#DFE2E7", "#D0D5DB"]) assert.ok(belge.includes(v), `solargis-pdf.md: bant grisi ${v}`);
  // yazı tipi: PDF'te gömülü aile, panelin ilk ailesi
  assert.match(belge, /\*\*IBM Plex Sans\*\*: Regular \(400\), Medium \(500\), SemiBold \(600\), Bold \(700\)/);
  assert.match(ACIK.get("--font")!, /^'IBM Plex Sans'/); assert.equal(ACIK.get("--display"), ACIK.get("--font"));
});

test("geometri: kap 0 px, kontrol ve etiket 2 px; gölge jetonları kapalı (iki tema)", () => {
  assert.equal(ACIK.get("--rk"), "0px"); for (const j of ["--r", "--r-hap", "--r-etiket"]) assert.equal(ACIK.get(j), "2px", j);
  for (const j of ["--r", "--rk", "--r-hap", "--r-etiket"]) assert.ok(!KOYU.has(j), `${j} temaya göre değişmez`);
  for (const j of ["--golge-menu", "--golge-kutu"]) { assert.equal(ACIK.get(j), "none", `${j} açık`); assert.equal(KOYU.get(j), "none", `${j} koyu`); }
  // giriş ekranları (platform giriş kapısı dâhil) ve vitrin eski köşe ve gölgede kalır (sızma yok)
  assert.equal(SABIT_ACIK.get("--r"), "8px"); assert.equal(SABIT_ACIK.get("--rk"), "12px"); assert.equal(SABIT_ACIK.get("--r-hap"), "999px");
  assert.equal(SABIT_ACIK.get("--golge-menu"), "0 4px 14px rgba(0,0,0,.12)"); assert.equal(SABIT_ACIK.get("--t-baslik"), "28px"); assert.equal(SABIT_ACIK.get("--chart-p50-future"), "#2D6FB5");
});

test("veri renk sözleşmesi korunur: tahmin mavi, gerçekleşen amber, belirsizlik nötr gri, beklenen üretim mercan (iki tema, grafik nesnesi ≥ 3 : 1)", () => {
  for (const [ad, j] of [["açık", ACIK], ["koyu", KOYU]] as const) {
    const al = (n: string) => { const v = j.get(n); assert.ok(v, `${n} ${ad} yüzde yok`); return renk(v); };
    const yuzey = al("--chart-surface");
    const tahmin = al("--chart-p50-future"), gercek = al("--chart-actual"), mercan = al("--ch-cubuk");
    assert.ok(tahmin[2] > tahmin[0] + 60 && tahmin[2] > tahmin[1], `${ad}: tahmin mavi ailede (${j.get("--chart-p50-future")})`);
    assert.ok(gercek[0] > gercek[2] + 100 && gercek[1] > gercek[2] + 60, `${ad}: gerçekleşen amber ailede (${j.get("--chart-actual")})`);
    assert.ok(mercan[0] > mercan[1] + 80 && mercan[0] > mercan[2] + 80, `${ad}: beklenen üretim mercan ailede`);
    assert.notEqual(j.get("--chart-p50-future"), j.get("--chart-actual"));
    for (const b of ["--chart-band-future", "--chart-band2-future", "--chart-band-past", "--chart-band2-past"]) { const c = al(b); assert.ok(Math.max(c[0], c[1], c[2]) - Math.min(c[0], c[1], c[2]) <= 24, `${ad}: ${b} nötr gri (renk taşımaz)`); assert.ok(c[3] < 1, `${b} saydam katman`); }
    for (const s of ["--chart-p50-future", "--chart-p50-past", "--chart-actual", "--ch-cubuk", "--ch-dusuk", "--cubuk-vurgu", "--cubuk-notr", "--chart-limit", "--chart-now", "--chart-baseline", "--seri-pvout", "--seri-ghi"]) {
      const k = kontrast(ustune(al(s), yuzey), yuzey); assert.ok(k >= 3, `${ad}: ${s} grafik yüzeyinde ${k.toFixed(2)} < 3`);
    }
    for (const s of ["--chart-axis-text", "--chart-unit", "--chart-muted", "--chart-p50-strong"]) { const k = kontrast(al(s), yuzey); assert.ok(k >= 4.5, `${ad}: ${s} metin ${k.toFixed(2)} < 4,5`); }
    // ısı tablosu hücre metni her rampa basamağında okunur
    for (const b of ["--isi-1", "--isi-2", "--isi-3", "--isi-4", "--isi-5"]) assert.ok(kontrast(al("--isi-metin"), al(b)) >= 4.5, `${ad}: ${b} üstünde metin`);
  }
  // koyu yüzde seri renkleri PDF değerinde (ayrı koyu palet uydurulmaz)
  for (const s of ["--seri-pvout", "--seri-ghi", "--seri-dni", "--seri-dif", "--seri-gti", "--seri-optimum", "--seri-kirpma", "--seri-gece", "--ch-cubuk", "--chart-p50-future"]) assert.equal(KOYU.get(s), ACIK.get(s), `${s} iki temada aynı PDF değeri`);
  assert.equal(KOYU.get("--chart-actual"), "#FFB32D", "koyu yüzde gerçekleşen = PDF amberi");
});

test("rapor katmanı (shell/rapor.css): yalnız panel kabuğuna (.kabuk: müşteri ve platform) kapsamlı, tembel parçada; giriş ve vitrin okumaz", () => {
  // her kural panel kabuğu kapsamında başlar (virgüllü seçicinin her kolu dahil); @media içinde de aynı
  const kurallar = [...rapor.replace(/@media[^{]+\{/g, "").matchAll(/([^{}]+)\{[^{}]*\}/g)].map((m) => m[1].trim()).filter(Boolean);
  assert.ok(kurallar.length >= 60, `kural sayısı ${kurallar.length}`);
  for (const k of kurallar) for (const kol of k.split(/,\s*(?=:where)/)) assert.ok(kol.trim().startsWith(KAPSAM), `rapor.css: kapsam dışı seçici «${kol.trim().slice(0, 80)}»`);
  assert.doesNotMatch(rapor, /\.giris|\.vt\b|\.vt-|data-yuz/, "giriş ya da vitrin seçicisi yok; yüze göre ayrım yok (iki kabuk aynı katman)");
  // yükleme: yalnız panel kabuğunun tembel parçası
  const stil = oku("../../src/shell/panelStil.ts");
  assert.match(stil, /import "\.\.\/ui\/ui\.css";[\s\S]*import "\.\/rapor\.css";/, "ui.css önce, rapor katmanı sonra");
  for (const giris of ["../../index.html", "../../src/main.tsx", "../../src/App.tsx", "../../src/index.css", "../../src/shell/Kabuk.tsx", "../../src/features/vitrin/Vitrin.tsx", "../../src/features/giris/Giris.tsx",
    "../../src/features/giris/ParolaYenile.tsx", "../../src/features/yonetim/Yonetim.tsx", "../../src/features/yonetim/PlatformKabugu.tsx", "../../src/features/yonetim/PlatformGiris.tsx"]) assert.doesNotMatch(oku(giris), /rapor\.css/, `${giris}: rapor katmanını doğrudan yüklemez`);
  // katman, PDF tablo dilini taşır: gri başlık, 1 px güçlü kural, sakin kritik etiket, gölgesiz parçalı seçim
  assert.match(rapor, /table\.veri th \{ background: var\(--tablo-bas\); color: var\(--metin\); font-weight: 600;[^}]*border-top: 1px solid var\(--kenar-guclu\); border-bottom: 1px solid var\(--kenar-guclu\); \}/);
  assert.match(rapor, /table\.veri td \{[^}]*border-bottom: 1px solid var\(--kenar-guclu\); \}/);
  assert.match(rapor, /\.rozet-kritik \{ background: var\(--uyari-zemin\); color: var\(--uyari-metin\); box-shadow: inset 0 0 0 1px var\(--uyari-metin\); \}/);
  assert.match(rapor, /\.sekme button\[aria-pressed="true"\] \{[^}]*box-shadow: none; \}/);
});

test("panel kaynaklarında (müşteri ve platform) eski süs kalmadı: satır içi gradyan, gölge ve 2 px üstü köşe yok; grafik çubukları köşesiz", () => {
  const dosyalar: string[] = [];
  const gez = (d: string) => { for (const a of readdirSync(d)) { const y = join(d, a); if (statSync(y).isDirectory()) { if (!/\/(vitrin|giris)$/.test(y)) gez(y); } else if (/\.tsx?$/.test(a)) dosyalar.push(y); } };
  for (const kok of ["../../src/features/", "../../src/grafik/", "../../src/ui/", "../../src/shell/", "../../src/lib/"]) gez(fileURLToPath(new URL(kok, import.meta.url)));
  assert.ok(dosyalar.length >= 100, `dosya sayısı ${dosyalar.length}`);
  for (const y of dosyalar) {
    const k = readFileSync(y, "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    const ad = y.slice(y.indexOf("/src/") + 1);
    assert.doesNotMatch(k, /boxShadow\s*:\s*["'`](?!none)/, `${ad}: satır içi gölge`);
    assert.doesNotMatch(k, /backdropFilter|textShadow/, `${ad}: cam ya da metin gölgesi`);
    for (const m of k.matchAll(/borderRadius\s*:\s*(\[[^\]]*\]|"[^"]*"|'[^']*'|[\d.]+)/g)) {
      const sayilar = [...m[1].matchAll(/[\d.]+/g)].map((x) => Number(x[0])); const jetonlu = /var\(--r/.test(m[1]) || /%/.test(m[1]);
      assert.ok(jetonlu || sayilar.every((n) => n <= 2), `${ad}: 2 px üstü köşe «${m[0]}»`);
    }
  }
});

test("müşteri stilleri taraması: Finans / Portföy kuralları, tahmin grafiği ve ekran stillerinde 2 px üstü köşe, jeton dışı gölge, 12 px altı punto ve ham renk yok", () => {
  const golgeUygun = /^(none|var\(--golge-[a-z-]+\)|(inset )?0 0 0 \d+px var\(--[a-z0-9-]+\)|inset -?\d+px 0 0 var\(--[a-z0-9-]+\))$/;
  const koseUygun = (v: string) => v.split(/\s+/).every((p) => /^var\(--r[a-z-]*\)$/.test(p) || p === "0" || p === "inherit" || /%$/.test(p) || (/^[\d.]+px$/.test(p) && parseFloat(p) <= 2));
  const tara = (ad: string, kurallar: [string, string][]) => {
    for (const [sec, govde] of kurallar) {
      for (const m of govde.matchAll(/border-radius:\s*([^;}]+)/g)) assert.ok(koseUygun(m[1].trim()), `${ad}: «${sec.trim().slice(0, 60)}» köşe ${m[1].trim()}`);
      for (const m of govde.matchAll(/box-shadow:\s*([^;}]+)/g)) assert.match(m[1].trim(), golgeUygun, `${ad}: «${sec.trim().slice(0, 60)}» gölge ${m[1].trim()}`);
      for (const m of govde.matchAll(/font-size:\s*([\d.]+)px/g)) assert.ok(Number(m[1]) >= 12, `${ad}: «${sec.trim().slice(0, 60)}» ${m[1]} px`);
      for (const m of govde.matchAll(/font:\s*(?:\d+ )?([\d.]+)px/g)) assert.ok(Number(m[1]) >= 12, `${ad}: «${sec.trim().slice(0, 60)}» ${m[1]} px`);
      assert.doesNotMatch(govde, /backdrop-filter|text-shadow|drop-shadow\(/, `${ad}: «${sec.trim().slice(0, 60)}» cam ya da gölge süzgeci`);
    }
  };
  const kurallar = (k: string): [string, string][] => [...yorumsuz(k).replace(/@media[^{]+\{/g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => [m[1], m[2]]);
  // index.css: yalnız müşteri sayfalarına ait öneklerin kuralları (.fem-, .pf-, .mut-, .gb …); ortak sınıflar platformla paylaşıldığı için rapor.css'te çevrilir
  const musteri = kurallar(css).filter(([sec]) => /(^|[\s,>+~(])\.(fem|pf|mut|snt|tg|hakkinda)[-a-z0-9]*/.test(sec) && !/data-yuz="platform"/.test(sec));
  assert.ok(musteri.length >= 300, `müşteri kuralı sayısı ${musteri.length}`);
  tara("index.css", musteri);
  for (const dosya of ["../../src/grafik/k2/k2.css", "../../src/features/santralim/santralim.css", "../../src/features/santralim/veriSaha.css", "../../src/features/genel/genelBakis.css", "../../src/shell/rapor.css", "../../src/ui/ui.css", "../../src/features/yonetim/platform.css"]) {
    const k = oku(dosya); tara(dosya.slice(dosya.indexOf("/src/") + 1), kurallar(k));
    assert.doesNotMatch(yorumsuz(k), /#[0-9a-fA-F]{3,8}\b|\b(rgb|rgba|hsl|hsla)\(/, `${dosya}: ham renk (renk yalnız index.css jetonlarından)`);
  }
  // eski Genel bakış kuralları ve kobalt plan rengi geri gelmesin
  assert.doesNotMatch(yorumsuz(css), /\.gb-[a-z]/, "index.css: eski .gb-* kuralı yok (yerleşim features/genel/genelBakis.css)");
  assert.doesNotMatch(blok(":root { --fem-plan"), /#1E40AF/i, "kobalt plan rengi kalktı");
});

// ---------------------------------------------------------------- 26.12.2026 görsel inceleme düzeltmeleri (dört grafik / tema hatası)
test("çubuk ekseni: taban her zaman 0; tavan en yüksek çubuk, bıyık ucu ve değer etiketini içine alır; veri değişince yeniden hesaplanır", async () => {
  const { register } = await import("node:module"); register("./ts-cozucu.mjs", import.meta.url);
  const { raporCubukEkseni } = await import("../../src/grafik/rapor.ts");
  for (const tepe of [0.037, 0.4, 3, 61, 100, 150, 180, 198, 2742, 9452, 17874, 46810, 12_345_678]) {
    const e = raporCubukEkseni(tepe); const n = e.max / e.interval;
    assert.equal(e.min, 0, `${tepe}: taban 0`);
    assert.ok(e.max >= tepe * 1.12 - 1e-9, `${tepe}: tavan ${e.max} etiket payını (%12) içermiyor`);
    assert.ok(e.max <= tepe * 1.45, `${tepe}: tavan ${e.max} gereksiz yüksek (çubuklar basık kalır)`);
    assert.ok(Math.abs(n - Math.round(n)) < 1e-9 && n >= 4 && n <= 7, `${tepe}: ${n} aralık (4–7 tam aralık)`);
  }
  assert.deepEqual(raporCubukEkseni(180), { min: 0, max: 210, interval: 30 }, "180 kWh/m² tepe → 0–210 (eskiden etiket ve bıyık tavana taşıyordu)");
  assert.deepEqual(raporCubukEkseni(0), { min: 0, max: 1, interval: 0.25 }, "veri yokken düzgün boş eksen");
  assert.notDeepEqual(raporCubukEkseni(150), raporCubukEkseni(198), "tavan sabit değil: veriye göre değişir");
  // iki grafik de kurucuyu kullanır; ışınım grafiğinde tavan P90 ucundan hesaplanır ve değer etiketi bıyığın üstünde çizilir
  const aylik = oku("../../src/features/sayfalar/Aylik.tsx"), cubuk = oku("../../src/features/santralim/Cubuklar.tsx");
  assert.match(aylik, /const tepe = Math\.max\(0, \.\.\.bek\.map\(\(r\) => Math\.max\(r\.p50 \?\? 0, r\.p90 \?\? 0\)\)\);/);
  assert.match(aylik, /yAxis: \{ type: "value", name: "\[kWh\/m²\]", \.\.\.raporDegerEkseni\(oku\), \.\.\.raporCubukEkseni\(tepe\) \}/);
  assert.match(aylik, /y: Math\.min\(yHi, api\.coord\(\[xi, p50\]\)\[1\]\) - 5,/, "değer etiketi bıyığın üst ucunun üstünde");
  assert.match(cubuk, /const tepe = Math\.max\(0, \.\.\.degerler\.map\(\(v\) => v \?\? 0\), \.\.\.\(beklenti \?\? \[\]\)\.map\(\(v\) => v \?\? 0\)\);/);
  assert.match(cubuk, /yAxis: \{ type: "value", \.\.\.raporDegerEkseni\(oku\), \.\.\.raporCubukEkseni\(tepe\),/, "gerçekleşen üretim çubukları 0'dan başlar");
  assert.match(cubuk, /labelLayout: \{ hideOverlap: true \}/, "dar ekranda binen değer etiketi gizlenir");
});

test("tahmin grafiği: AC sınırı yalnız seri ona yaklaştığında eksene alınır; düşük üretimde eksen seriye göre, sınır not olarak", async () => {
  const { register } = await import("node:module"); register("./ts-cozucu.mjs", import.meta.url);
  const { acEksende, eksenTepesi, eksenAdimlari, AC_EKSEN_ESIGI } = await import("../../src/grafik/k2/saf/olcek.ts");
  assert.equal(AC_EKSEN_ESIGI, 0.5);
  // Karapınar örneği (inceleme bulgusu): AC 205 MW, seri tepesi 8,4 MW → eksen seriye göre; eskiden tavan 250 MW idi (eğri eksenin %3'ü)
  assert.equal(acEksende(205_400, 8_400), false); assert.equal(eksenTepesi(205_400, 8_400), 8_400);
  const dusuk = eksenAdimlari(eksenTepesi(205_400, 8_400) * 1.06, 6, true); assert.ok(dusuk.tavan <= 8_400 * 1.3, `düşük üretimde tavan ${dusuk.tavan} kW`);
  // kış günü: tepe sınırın %30'u → sınır ekseni büyütmez; %50 ve üstü → sınır eksende; sınır ekseni en çok 2 kat büyütür
  assert.equal(eksenTepesi(12_000, 3_600), 3_600); assert.equal(acEksende(12_000, 6_000), true); assert.equal(eksenTepesi(12_000, 6_000), 12_000);
  for (const tepe of [100, 3_000, 5_999, 6_000, 9_000, 12_000]) assert.ok(eksenTepesi(12_000, tepe) <= Math.max(tepe, 1) * 2 + 1e-9, `tepe ${tepe}: eksen en çok 2 kat`);
  // seri sınırı aşıyorsa (P90 > AC) ikisi de eksende; sınır yoksa ya da seri boşsa güvenli taban
  assert.equal(eksenTepesi(12_000, 13_500), 13_500); assert.equal(eksenTepesi(null, 7_000), 7_000); assert.equal(eksenTepesi(12_000, 0), 1); assert.equal(acEksende(0, 5), false);
  // çizim: sınır eksen dışındayken çizgi yok, değer üst köşede yazılı (bilgi kaybolmaz); «Nasıl okunur» metni aynı durumu söyler
  const cizim = oku("../../src/grafik/k2/SurekliCizim.tsx"), grafik = oku("../../src/grafik/k2/SurekliGrafik.tsx"), panel = oku("../../src/grafik/k2/GunPaneli.tsx");
  assert.match(grafik, /eksenAdimlari\(eksenTepesi\(plant\.acCapacityKw, v\.seriTepesiKw\) \* 1\.06, 6, true\)/);
  // seri tepesi AC sınırını İÇERMEZ (içerirse kural hiç işlemez: ilk denemede yakalanan hata); enBuyukKw birim seçimi için sınır dahil kalır
  const hazirla = oku("../../src/grafik/k2/saf/veriHazirla.ts");
  assert.match(hazirla, /const seriTepesiKw = Math\.max\(0, \.\.\.satir\.map\(\(s\) => Math\.max\(s\.p90 \?\? 0, s\.olculen \?\? 0, s\.p50 \?\? 0\)\)\);/);
  assert.match(hazirla, /const enBuyukKw = Math\.max\(g\.acKw \?\? 0, seriTepesiKw\);/);
  assert.match(cizim, /const acCizilir = acKw != null && acKw <= olcek\.tavan \+ 1e-9;/); assert.match(cizim, /const yAc = acKw != null && acCizilir \? Y\(acKw\) : null;/);
  assert.doesNotMatch(cizim, /eksenin üstünde<\/text>/, "not çizim alanında değil («Şimdi» etiketiyle çakışıyordu): grafiğin altında");
  assert.match(grafik, /plant\.acCapacityKw != null && plant\.acCapacityKw > olcek\.tavan \+ 1e-9 &&\s+<p className="k2-dipnot k2-ac-not" data-ac-not="1">AC sınırı \{guc\(plant\.acCapacityKw, b, 0\)\} bu görünümde eksenin üstünde kalır:/);
  assert.match(panel, /\{acKw != null && acCizilir && <line className="g-ac"/); assert.match(panel, /\{acCizilir \? "" : " · eksenin üstünde"\}/);
  assert.match(oku("../../src/grafik/k2/NasilOkunur.tsx"), /acEksende\(v\.acKw, v\.seriTepesiKw\) \? "kesik çizgi" : "bu pencerede eksenin üstünde kalır/);
  // örnek API: tahmin serisi santralin ölçeğinde (Karapınar'a Edikli serisi dönmez)
  const sahte = oku("../../../.claude/skills/pvquant-tasarim/betikler/sahte-api-panel.mjs");
  assert.match(sahte, /function forecast\(hours, id = "a1"\) \{/); assert.match(sahte, /forecast\(Math\.min\(384, Number\(url\.searchParams\.get\("hours"\) \?\? 384\)\), yol\.split\("\/"\)\[3\]\)/);
  assert.match(sahte, /const AC = olcekli \? Math\.round\(st\.kapasite_kwp \* 0\.79\) : 12000; const k = olcekli \? st\.bugun_kwh \/ BUGUN_KWH : 1;/);
});

test("koyu tema: parlak beyaz çubuk yok: nötr çubuk, «son ay» ve «en düşük ay» orta / koyu kayrak, kartta ≥ 3 : 1", () => {
  const kart = renk(KOYU.get("--kart")!), beyaz = renk("#F4F5F7");
  for (const j of ["--cubuk-notr", "--cubuk-vurgu", "--ch-dusuk"]) {
    const c = renk(KOYU.get(j)!); const k = kontrast(c, kart);
    assert.ok(k >= 3, `${j} koyu kartta ${k.toFixed(2)} < 3`);
    assert.ok(parlaklik(c) <= parlaklik(beyaz) * 0.45, `${j} ${KOYU.get(j)} koyu zeminde parlak (mürekkep beyazının %45'inden açık)`);
  }
  assert.notEqual(KOYU.get("--cubuk-vurgu"), KOYU.get("--ch-dusuk"), "son ay ile en düşük ay ayırt edilir");
  assert.ok(kontrast(renk(KOYU.get("--cubuk-vurgu")!), renk(KOYU.get("--ch-dusuk")!)) >= 1.5, "iki ton arasında görünür fark");
  // nakit köprüsünün satış çubuğu %86 opak çizilir: karışmış hâli de ≥ 3 : 1
  const notr = renk(KOYU.get("--cubuk-notr")!); assert.ok(kontrast(ustune([notr[0], notr[1], notr[2], 0.86], kart), kart) >= 3);
  assert.match(css, /\.fem-kopru-adim rect \{ fill: var\(--cubuk-notr\); opacity: \.86; \}/); assert.match(css, /\.fem-kopru-ornek \{[^}]*background: var\(--cubuk-notr\); opacity: \.86;/);
  assert.equal(ACIK.get("--cubuk-notr"), "#000000", "açık temada görünüş değişmedi (mürekkep)");
});

