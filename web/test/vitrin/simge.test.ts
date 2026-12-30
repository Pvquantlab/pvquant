// Vitrin simge dili (Ikon.tsx): tek modül, 24 birim ızgara, her boyda 1,5 px çizgi, tek tonlu yüzey, kare rozet.
// GERÇEK bileşenler Node'da çizilir; kalınlık ve renk yalnız CSS'ten gelir, klişe metaforlar geri dönemez.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { register } from "node:module";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { Ikon, IkonKaro } = await import("../../src/features/vitrin/Ikon.tsx");
const { KullanimAlanlari } = await import("../../src/features/vitrin/KullanimAlanlari.tsx");
const { NedenPvquant } = await import("../../src/features/vitrin/NedenPvquant.tsx");
const { TurkiyePiyasasi } = await import("../../src/features/vitrin/TurkiyePiyasasi.tsx");
const { Hero } = await import("../../src/features/vitrin/Hero.tsx");

const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const css = oku("vitrin.css").replace(/\/\*[\s\S]*?\*\//g, "");
type IkonAdi = Parameters<typeof Ikon>[0]["ad"];
/** Modüldeki simge adları: çizim tablosunun anahtarları (kaynaktan okunur; bileşen dosyası yalnız bileşen dışa verir). */
const IKON_ADLARI = [...oku("Ikon.tsx").matchAll(/^ {2}(\w+): </gm)].map((m) => m[1]) as IkonAdi[];
const ciz = (ad: IkonAdi) => renderToStaticMarkup(createElement(Ikon, { ad }));
const say = (html: string, parca: string) => html.split(parca).length - 1;

/** Yolun ÜSTÜNDEKİ noktalar (mutlak koordinat): doğru parçalarının uçları, eğri ve yayların sık örnekleri. */
function yolNoktalari(d: string): [number, number][] {
  const noktalar: [number, number][] = [];
  let x = 0, y = 0, bx = 0, by = 0, dx = 0, dy = 0;   // (dx, dy): son eğrinin ikinci denetim noktası (S için)
  const kubik = (p: number[][]) => { for (let t = 0.05; t < 1.001; t += 0.05) { const u = 1 - t; noktalar.push([0, 1].map((e) => u ** 3 * p[0][e] + 3 * u * u * t * p[1][e] + 3 * u * t * t * p[2][e] + t ** 3 * p[3][e]) as [number, number]); } };
  const yay = (x0: number, y0: number, r: number, buyuk: number, saat: number, x1: number, y1: number) => {
    // dairesel yay (rx = ry, dönme yok): uç noktalardan merkez
    const mx = (x0 - x1) / 2, my = (y0 - y1) / 2, kare = mx * mx + my * my, yaricap = Math.max(r, Math.sqrt(kare));
    const k = (buyuk === saat ? -1 : 1) * Math.sqrt(Math.max(0, yaricap * yaricap - kare) / kare);
    const cx = (x0 + x1) / 2 + k * my, cy = (y0 + y1) / 2 - k * mx;
    const a0 = Math.atan2(y0 - cy, x0 - cx);
    let fark = Math.atan2(y1 - cy, x1 - cx) - a0;
    if (saat && fark < 0) fark += 2 * Math.PI;
    if (!saat && fark > 0) fark -= 2 * Math.PI;
    for (let t = 0.05; t < 1.001; t += 0.05) noktalar.push([cx + yaricap * Math.cos(a0 + fark * t), cy + yaricap * Math.sin(a0 + fark * t)]);
  };
  for (const m of d.matchAll(/([MmLlHhVvCcSsAaZz])([^MmLlHhVvCcSsAaZz]*)/g)) {
    const goreli = m[1] === m[1].toLowerCase();
    let K = m[1].toUpperCase();
    const s = (m[2].match(/-?\d*\.?\d+/g) ?? []).map(Number);
    if (K === "Z") { x = bx; y = by; continue; }
    const adim = { M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, A: 7 }[K]!;
    assert.ok(s.length > 0 && s.length % adim === 0, `${d}: ${m[1]} komutunda eksik sayı`);
    for (let i = 0; i < s.length; i += adim) {
      const p = s.slice(i, i + adim), mut = (px: number, py: number) => (goreli ? [x + px, y + py] : [px, py]);
      if (K === "H") x = goreli ? x + p[0] : p[0];
      else if (K === "V") y = goreli ? y + p[0] : p[0];
      else if (K === "C" || K === "S") {
        const c1 = K === "C" ? mut(p[0], p[1]) : [2 * x - dx, 2 * y - dy], c2 = mut(p[adim - 4], p[adim - 3]), son = mut(p[adim - 2], p[adim - 1]);
        kubik([[x, y], c1, c2, son]);
        [dx, dy] = c2; [x, y] = son;
        continue;
      } else if (K === "A") {
        assert.ok(p[0] === p[1] && p[2] === 0, `${d}: yalnız dairesel yay`);
        const son = mut(p[5], p[6]);
        yay(x, y, p[0], p[3], p[4], son[0], son[1]);
        [x, y] = son;
      } else [x, y] = mut(p[0], p[1]);
      noktalar.push([x, y]); dx = x; dy = y;
      if (K === "M") { bx = x; by = y; K = "L"; }
    }
  }
  return noktalar;
}

test("simge modülü: yirmi simge tek ızgarada; süs olarak işaretli; kalınlık, renk ve stil çizimde yazılmaz", () => {
  assert.equal(IKON_ADLARI.length, 20);
  assert.equal(new Set(IKON_ADLARI).size, 20);
  for (const ad of IKON_ADLARI) {
    const html = ciz(ad);
    assert.match(html, /^<svg class="vt-ikon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">/, ad);
    assert.doesNotMatch(html, /style=|stroke-width|stroke=|fill=|opacity=|transform=|<line |<polyline|<polygon|<g[ >]|<defs|<title/, `${ad}: görünüm yalnız CSS'ten gelir`);
    assert.doesNotMatch(html, /NaN|undefined/, ad);
    // sınıflar: yalnız ton yüzeyi ve dolu nokta
    for (const s of html.matchAll(/class="([^"]+)"/g)) assert.ok(["vt-ikon", "vt-ikon__ton", "vt-ikon__dolu"].includes(s[1]), `${ad}: ${s[1]}`);
    // iki ton: anlamı taşıyan yüzey çizgiden ÖNCE çizilir (çizgi üstte kalır); yön oku tek çizgidir
    const ton = say(html, 'class="vt-ikon__ton"');
    if (ad === "asagi") assert.equal(ton, 0);
    else {
      assert.ok(ton >= 1, `${ad}: ton yüzeyi yok`);
      assert.match(html, /^<svg[^>]*><(?:path|rect|circle) class="vt-ikon__ton"/, `${ad}: ton yüzeyi ilk öğe`);
      const sonTon = html.lastIndexOf('class="vt-ikon__ton"'), ilkCizgi = html.search(/<(?:path|rect|circle) (?!class="vt-ikon__ton")/);
      assert.ok(sonTon < ilkCizgi, `${ad}: ton yüzeyleri çizgilerden önce`);
    }
    // ızgara: bütün noktalar 2 birim güvenli kenarın içinde, en ince adım çeyrek birim (0,05 hassasiyet: yay uçları)
    const noktalar: [number, number][] = [];
    for (const y of html.matchAll(/ d="([^"]+)"/g)) noktalar.push(...yolNoktalari(y[1]));
    for (const r of html.matchAll(/<rect[^>]* x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"/g)) noktalar.push([+r[1], +r[2]], [+r[1] + +r[3], +r[2] + +r[4]]);
    for (const c of html.matchAll(/cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/g)) noktalar.push([+c[1] - +c[3], +c[2] - +c[3]], [+c[1] + +c[3], +c[2] + +c[3]]);
    assert.ok(noktalar.length >= 3, `${ad}: çizim boş`);
    for (const [x, y] of noktalar) assert.ok(x >= 2 - 1e-6 && x <= 22 + 1e-6 && y >= 2 - 1e-6 && y <= 22 + 1e-6, `${ad}: (${x}, ${y}) güvenli alanın dışında`);
    // optik denge: çizim ızgaranın ortasında durur ve alanın çoğunu kullanır
    const xs = noktalar.map((n) => n[0]), ys = noktalar.map((n) => n[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    if (ad !== "asagi") {
      assert.ok(Math.abs((x0 + x1) / 2 - 12) <= 1 && Math.abs((y0 + y1) / 2 - 12) <= 1, `${ad}: merkez (${(x0 + x1) / 2}, ${(y0 + y1) / 2})`);
      assert.ok(Math.max(x1 - x0, y1 - y0) >= 16, `${ad}: çizim küçük (${x1 - x0} × ${y1 - y0})`);
    }
  }
});

test("çizgi ağırlığı tek yerde: her boyda 1,5 px; başka hiçbir simge kuralı kalınlık yazmaz", () => {
  assert.match(css, /\.vt-ikon \{ width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 1\.5; stroke-linecap: round; stroke-linejoin: round; \}/);
  assert.match(css, /\.vt-ikon \* \{ vector-effect: non-scaling-stroke; \}/, "kalınlık ölçekle değişmez: 18, 20, 24 ve 28 px'te aynı ağırlık");
  assert.match(css, /\.vt-ikon__ton \{ fill: currentColor; stroke: none; opacity: \.26; \}/);
  assert.match(css, /\.vt-ikon__dolu \{ fill: currentColor; stroke: none; \}/);
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    const secici = m[1].trim();
    if (secici === ".vt-ikon" || secici === ".vt-ikon *" || !/ikon|karo|simge|__ok\b|vt-dosya/.test(secici)) continue;
    assert.doesNotMatch(m[2], /stroke-width|vector-effect|stroke: (?!none)/, `${secici}: simge kalınlığı ve rengi yalnız .vt-ikon'da`);
  }
  // çizimi kendi kalınlığıyla gelen tek simge yok: boyut değiştiren kurallar yalnız genişlik / yükseklik yazar
  assert.match(css, /\.vt-simge-karo \.vt-ikon \{ width: 28px; height: 28px; \}/);
  assert.match(css, /\.vt-mega__ikon \.vt-ikon \{ width: 20px; height: 20px; \}/);
  assert.doesNotMatch(css, /\.vt-karo \.vt-ikon/, "hero karosunda simge 24 px (1 : 1) çizilir");
});

test("kare rozet: 44 × 44 sıcak tonlu karo, köşe 8; menü rozeti aynı dilin küçüğü; simge rengi rozette okunur", () => {
  assert.match(css, /\.vt-simge-karo \{ flex: none; display: grid; place-items: center; width: 44px; height: 44px; border-radius: 8px; background: var\(--vt-gunes-acik\); color: var\(--vt-turuncu\); \}/);
  assert.match(css, /\.vt-mega__ikon \{[^}]*width: 32px; height: 32px; border-radius: 6px; background: var\(--vt-gunes-acik\); color: var\(--vt-turuncu\); \}/);
  assert.match(css, /\.vt-karo \{[^}]*width: 44px; height: 44px; border-radius: 8px;/, "hero karosu aynı ölçü ve köşe");
  const jeton = (ad: string) => new RegExp(`${ad}: (#[0-9A-Fa-f]{6})`).exec(css)![1];
  const isik = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const kontrast = (a: string, b: string) => { const [u, v] = [isik(a), isik(b)].sort((p, q) => q - p); return (u + 0.05) / (v + 0.05); };
  assert.ok(kontrast(jeton("--vt-turuncu"), jeton("--vt-gunes-acik")) >= 4.5, `simge / rozet ${kontrast(jeton("--vt-turuncu"), jeton("--vt-gunes-acik"))}`);
  const html = renderToStaticMarkup(createElement(IkonKaro, { ad: "nobet", sinif: "vt-kart__ikon" }));
  assert.match(html, /^<span class="vt-simge-karo vt-kart__ikon"><svg class="vt-ikon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">/);
});

test("kullanım alanları: altı kart, altı ayrı enerji simgesi, her biri rozet içinde ve başlığın solunda", () => {
  const html = renderToStaticMarkup(createElement(KullanimAlanlari));
  const kaynak = oku("KullanimAlanlari.tsx");
  const beklenen = [["teslim", "Program teslimi"], ["seviye", "Gün öncesi seviye seçimi"], ["nobet", "Operasyon nöbeti"], ["finans", "Finansman ön değerlendirmesi"], ["lisansli", "Lisanslı GES"], ["lisanssiz", "Lisanssız GES"]] as const;
  assert.deepEqual([...kaynak.matchAll(/^\s*\{ ikon: "(\w+)", ad: "([^"]+)"/gm)].map((m) => [m[1], m[2]]), beklenen);
  assert.equal(say(html, '<div class="vt-kart__ust"><span class="vt-simge-karo vt-kart__ikon"><svg class="vt-ikon"'), 6);
  for (const [ikon, ad] of beklenen) {
    const svg = ciz(ikon).replace(/^<svg[^>]*>/, "");
    assert.ok(html.includes(`${svg}</span><h3 class="vt-kart__ad">${ad}</h3>`), `${ad}: ${ikon} simgesi başlığın solunda`);
  }
  // altı simge birbirinden ve genel amaçlı simgelerden farklıdır
  assert.equal(new Set(beklenen.map(([ikon]) => ciz(ikon))).size, 6);
});

test("klişe metaforlar geri dönmez: ev, boş saat, dört ince çubuk, borsa oku çizimleri modülde yok", () => {
  const kaynak = oku("Ikon.tsx");
  for (const [ne, eski] of [
    ["ev (lisanssız GES)", "M3 11 12 3l9 8"], ["boş saat (operasyon nöbeti)", 'r="9"'], ["saat akrebi", "M12 7v5l3.5 2"],
    ["dört ince çubuk (finansman)", "M4 21V10M10 21V4M16 21v-8"], ["borsa oku (seviye seçimi)", "M3 17 9 11l4 4 8-8"], ["aralık çubukları", "M7 13v4M11 7v7M15 4v7M19 9v6"],
  ] as const) assert.ok(!kaynak.includes(eski), `${ne} çizimi geri gelmiş`);
  // yeni metaforların ayırt edici parçaları yerinde
  const parca = (ad: IkonAdi, d: string, ne: string) => assert.ok(ciz(ad).includes(d), `${ad}: ${ne}`);
  parca("teslim", "v-2.25h2.25V9h2.5v3.25h1.25", "saatlik basamak");
  parca("teslim", "m15.5 17.5 1.5 1.5 2.5-2.5", "onay imi");
  parca("seviye", "M3 5h18M3 19h18", "üst ve alt sınır");
  parca("seviye", '<circle cx="12" cy="10" r="3">', "hedef halkası");
  parca("nobet", "M8 12h1.75l1.5-3 1.75 5.5 1.25-2.5H16", "izleme nabzı");
  parca("finans", "M8 10.5v9.75M12 5v15.25", "P90 ve P50 çizgileri");
  parca("lisansli", "M19 3l-2 17.5M19 3l2 17.5M16 7.5h6M16.5 12h5", "iletim direği");
  parca("lisanssiz", "M5.5 10.5 7.25 6h4L9.5 10.5", "çatıdaki PV modülü");
});

test("dil birliği: bütün kart simgeleri rozetten geçer; hero karoları ve menü aynı modülü kullanır; başka SVG simgesi yok", () => {
  for (const [Bilesen, adet] of [[NedenPvquant, 8], [TurkiyePiyasasi, 5]] as const) {
    const html = renderToStaticMarkup(createElement(Bilesen));
    assert.equal(say(html, '<span class="vt-simge-karo vt-kart__ikon"><svg class="vt-ikon"'), adet);
  }
  const hero = renderToStaticMarkup(createElement(Hero));
  assert.equal([...hero.matchAll(/<span class="vt-karo vt-karo--\d"><svg class="vt-ikon" viewBox="0 0 24 24"/g)].length, 4);
  const ust = oku("UstCubuk.tsx");
  assert.match(ust, /ad: "Program teslimi"[^}]*ikon: "teslim"/);
  for (const [ad, ikon] of [["Gün öncesi seviye seçimi", "seviye"], ["Operasyon nöbeti", "nobet"], ["Finansman ön değerlendirmesi", "finans"], ["Lisanslı GES", "lisansli"], ["Lisanssız GES", "lisanssiz"]])
    assert.match(ust, new RegExp(`ad: "${ad}"[^}]*ikon: "${ikon}"`), ad);
  // çıplak kart simgesi kalmadı; simge çizimi yalnız Ikon.tsx'te (grafik tuvali ve marka işareti ayrı katmandır)
  for (const ad of readdirSync(KOK).filter((d) => d.endsWith(".tsx"))) {
    const kaynak = oku(ad);
    assert.doesNotMatch(kaynak, /<Ikon [^>]*sinif="vt-kart__ikon"/, `${ad}: rozetsiz kart simgesi`);
    if (ad !== "Ikon.tsx" && ad !== "GunesLogo.tsx") assert.doesNotMatch(kaynak, /<svg|<path /, `${ad}: modül dışında simge çizimi`);
  }
  // kullanılmayan simge yok: modüldeki her ad bir bileşende geçer
  const hepsi = readdirSync(KOK).filter((d) => d.endsWith(".tsx") && d !== "Ikon.tsx").map(oku).join("\n");
  for (const ad of IKON_ADLARI) assert.match(hepsi, new RegExp(`"${ad}"`), `${ad}: kullanılmıyor`);
});
