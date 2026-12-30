// Vitrin simge dili (Ikon.tsx): tek aile (Tabler Icons 3.64.0, MIT), tek ızgara, tek ağırlık, nötr kare rozet.
// GERÇEK bileşenler Node'da çizilir. Yol verisi resmî dosyalardan alınmıştır; aşağıdaki özetler o dosyalardan hesaplandı:
// bir yol elle değiştirilirse ya da aile dışından simge eklenirse test kırılır.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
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
const kaynak = oku("Ikon.tsx");
type IkonAdi = Parameters<typeof Ikon>[0]["ad"];
/** Modüldeki simge adları: çizim tablosunun anahtarları (kaynaktan okunur; bileşen dosyası yalnız bileşen dışa verir). */
const IKON_ADLARI = [...kaynak.matchAll(/^ {2}(\w+): \[/gm)].map((m) => m[1]) as IkonAdi[];
const ciz = (ad: IkonAdi) => renderToStaticMarkup(createElement(Ikon, { ad }));
const yollar = (ad: IkonAdi) => [...ciz(ad).matchAll(/<path d="([^"]+)"><\/path>/g)].map((m) => m[1]);
const say = (html: string, parca: string) => html.split(parca).length - 1;

/** Simge → [özgün Tabler adı, resmî yol verisinin özeti (sha256, ilk 16 hane; yollar «|» ile birleştirilir), yol sayısı]. */
const RESMI: Record<string, [string, string, number]> = {
  tahmin: ["chart-line", "92b0f9fc843f70de", 2], aralik: ["arrows-vertical", "215c715c39ae9496", 3], program: ["calendar-event", "2758a4597ec0ad77", 5],
  uzlastirma: ["scale", "06c701616acf8c24", 5], rapor: ["file-text", "8cb0ddc118759496", 5], kalibrasyon: ["gauge", "8e4096c8e0674c40", 4],
  kayit: ["clipboard-list", "147d08547cf2e595", 6], kural: ["gavel", "63916a368a2811fd", 5], alarm: ["bell", "08d55a85f7872b14", 2],
  kurulum: ["plug", "1d9f66da88053d49", 4], veri: ["lock", "b171ff8532640571", 3], disaAktar: ["download", "0d3101bf98bc6fcc", 3],
  guncelleme: ["refresh", "edc4e013022118ea", 2], teslim: ["file-check", "d4adcd1efdd6947f", 3], seviye: ["adjustments-horizontal", "25daa7e944328362", 9],
  nobet: ["activity", "406523de6f6794c5", 1], finans: ["chart-bar", "c3093dad48f84688", 4], lisansli: ["solar-panel", "9d9eabbcf36559c5", 6],
  lisanssiz: ["building-factory-2", "d058d48a4e5ba71f", 5], gunes: ["sun", "b69401282095eb7d", 2], asagi: ["chevron-down", "45c0952a29df0533", 1],
};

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

test("simge modülü: 21 simge tek aileden; yol verisi resmî dosyayla aynı; kalınlık, renk ve stil çizimde yazılmaz", () => {
  assert.deepEqual([...IKON_ADLARI].sort(), Object.keys(RESMI).sort());
  assert.equal(new Set(IKON_ADLARI).size, 21);
  for (const ad of IKON_ADLARI) {
    const html = ciz(ad), [tabler, ozet, adet] = RESMI[ad];
    // kök: süs olarak işaretli, 24 birim ızgara; içerik yalnız yol (ek nitelik, grup, başlık, satır içi stil yok)
    assert.match(html, /^<svg class="vt-ikon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">(?:<path d="[^"]+"><\/path>)+<\/svg>$/, ad);
    assert.doesNotMatch(html, /NaN|undefined/, ad);
    // resmî yol: sayısı ve özeti dosyadakiyle aynı (elle düzeltme, kırpma, birleştirme yok)
    const d = yollar(ad);
    assert.equal(d.length, adet, `${ad}: yol sayısı`);
    assert.equal(createHash("sha256").update(d.join("|")).digest("hex").slice(0, 16), ozet, `${ad}: yol verisi Tabler «${tabler}» dosyasından farklı`);
    assert.ok(new RegExp(`Tabler \`${tabler}\`\\. \\*/\\n {2}${ad}: \\[`).test(kaynak), `${ad}: özgün ad (${tabler}) yorumda yazılı`);
    // ızgara: çizim 24 birimlik karenin içinde ve ortasında, alanın çoğunu kullanır
    const noktalar = d.flatMap(yolNoktalari);
    const xs = noktalar.map((n) => n[0]), ys = noktalar.map((n) => n[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    assert.ok(x0 >= 2 - 1e-6 && x1 <= 22 + 1e-6 && y0 >= 2 - 1e-6 && y1 <= 22 + 1e-6, `${ad}: (${x0}–${x1}, ${y0}–${y1}) güvenli alanın dışında`);
    if (ad !== "asagi") {
      assert.ok(Math.abs((x0 + x1) / 2 - 12) <= 1 && Math.abs((y0 + y1) / 2 - 12) <= 1.5, `${ad}: merkez (${(x0 + x1) / 2}, ${(y0 + y1) / 2})`);
      assert.ok(Math.max(x1 - x0, y1 - y0) >= 16, `${ad}: çizim küçük (${x1 - x0} × ${y1 - y0})`);
    }
  }
  // aynı çizim iki ada verilmez
  assert.equal(new Set(IKON_ADLARI.map((ad) => yollar(ad).join("|"))).size, 21);
});

test("kaynak ve lisans: aile, sürüm ve MIT bildirimi modülde yazılı; elle çizim katmanı kalmadı", () => {
  assert.match(kaynak, /Tabler Icons ailesindendir \(sürüm 3\.64\.0, «outline» takımı\)/);
  assert.match(kaynak, /Tabler Icons — MIT License — Copyright \(c\) 2020-2026 Paweł Kuna/);
  assert.match(kaynak, /The above copyright notice\s+\*?\s*and this permission notice shall be included in all copies or substantial portions of the Software\./);
  // önceki turun elle çizilmiş iki tonlu katmanı ve şekil öğeleri geri gelmez
  assert.doesNotMatch(kaynak, /vt-ikon__ton|vt-ikon__dolu|<circle|<rect|<line|<polyline|<polygon/);
  assert.doesNotMatch(css, /vt-ikon__ton|vt-ikon__dolu|--vt-gunes-acik|#FCEBD0/i, "tonlu dolgu ve şeftali rozet zemini kaldırıldı");
  for (const [ne, eski] of [
    ["elle çizilmiş dosya + basamak + mühür", "v-2.25h2.25V9h2.5v3.25h1.25"], ["elle çizilmiş bant + hedef halkası", "M3 5h18M3 19h18"],
    ["elle çizilmiş dağılım eğrisi", "M8 10.5v9.75M12 5v15.25"], ["panel + iletim direği", "M19 3l-2 17.5"], ["çatı modüllü yapı", "M5.5 10.5 7.25 6h4L9.5 10.5"],
    ["ev", "M3 11 12 3l9 8"], ["dört ince çubuk", "M4 21V10M10 21V4M16 21v-8"], ["borsa oku", "M3 17 9 11l4 4 8-8"],
  ] as const) assert.ok(!kaynak.includes(eski), `${ne} çizimi geri gelmiş`);
  // çalışma zamanı bağımlılığı eklenmedi: simge ailesi paket olarak yüklenmez
  const paket = JSON.parse(readFileSync(new URL("../../package.json", import.meta.url), "utf8"));
  for (const ad of Object.keys({ ...paket.dependencies, ...paket.devDependencies })) assert.doesNotMatch(ad, /tabler|phosphor|lucide|carbon\/icons|heroicons|react-icons/, ad);
});

test("çizgi ağırlığı tek yerde: ailenin kendi ölçüsü (24 birimde 2); başka hiçbir simge kuralı kalınlık yazmaz", () => {
  assert.match(css, /\.vt-ikon \{ width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; \}/);
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    const secici = m[1].trim();
    if (secici === ".vt-ikon" || !/ikon|karo|simge|__ok\b|vt-dosya/.test(secici)) continue;
    assert.doesNotMatch(m[2], /stroke-width|vector-effect|stroke: (?!none)/, `${secici}: simge kalınlığı ve çizgi rengi yalnız .vt-ikon'da; çizim ailenin oranıyla ölçeklenir`);
  }
  // okuma boyutları: menü ve hero 24 px (çizgi tam 2 px), kart rozeti 28 px, dosya satırı ve SSS oku 20 px, menü oku 16 px
  assert.match(css, /\.vt-simge-karo \.vt-ikon \{ width: 28px; height: 28px; \}/);
  assert.doesNotMatch(css, /\.vt-mega__ikon \.vt-ikon|\.vt-karo \.vt-ikon/, "menü rozetinde ve hero karosunda simge 24 px (1 : 1) çizilir");
  assert.match(css, /\.vt-dosya \.vt-ikon \{ flex: none; width: 20px; height: 20px; color: var\(--vt-murekkep\); \}/);
  assert.match(css, /\.vt-sss__ok \{ flex: none; width: 20px; height: 20px; color: var\(--vt-turuncu\);/);
  assert.match(css, /\.vt-nav__ok \{ width: 16px; height: 16px;/);
  // 20 px altında simge yok (menü oku hariç): küçük boyutta ayrıntı birbirine girmez
  for (const m of css.matchAll(/([^{}]+\.vt-ikon)\s*\{[^}]*width: (\d+)px/g)) assert.ok(Number(m[2]) >= 20, `${m[1].trim()}: ${m[2]} px`);
});

test("rozet: koyu lacivert simge, nötr zeminli ince kenarlı kare; şeftali zemin ve turuncu simge yok; kontrast ölçülü", () => {
  assert.match(css, /\.vt-simge-karo \{ flex: none; display: grid; place-items: center; width: 48px; height: 48px; border: 1px solid var\(--vt-cizgi\); border-radius: 8px; background: var\(--vt-beyaz\); color: var\(--vt-murekkep\); \}/);
  assert.match(css, /\.vt-kart--beyaz \.vt-simge-karo \{ background: var\(--vt-bej\); \}/, "beyaz kartta rozet taş rengi, taş rengi kartta beyaz");
  assert.match(css, /\.vt-mega__ikon \{ flex: none; display: grid; place-items: center; width: 36px; height: 36px; border: 1px solid var\(--vt-cizgi\); border-radius: 6px; background: var\(--vt-bej\); color: var\(--vt-murekkep\); \}/);
  assert.match(css, /\.vt-mega__oge:hover \.vt-mega__ikon \{ background: var\(--vt-beyaz\); \}/, "üzerine gelince satır taş rengi, rozet beyaz: rozet kaybolmaz");
  assert.match(css, /\.vt-karo \{[^}]*width: 44px; height: 44px; border-radius: 8px; background: linear-gradient\(135deg, #F7A823 0%, #E8590C 100%\); color: var\(--vt-murekkep\); \}/, "hero karosunda simge lacivert");
  const jeton = (ad: string) => new RegExp(`${ad}: (#[0-9A-Fa-f]{6})`).exec(css)![1];
  const isik = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const kontrast = (a: string, b: string) => { const [u, v] = [isik(a), isik(b)].sort((p, q) => q - p); return (u + 0.05) / (v + 0.05); };
  const simge = jeton("--vt-murekkep");
  // içerik rozetleri: metin ölçütü (4,5 : 1) fazlasıyla; hero karosu: gradyanın iki ucunda da grafik ölçütünün (3 : 1) üstünde
  for (const zemin of [jeton("--vt-beyaz"), jeton("--vt-bej")]) assert.ok(kontrast(simge, zemin) >= 7, `simge / rozet ${kontrast(simge, zemin)}`);
  for (const zemin of ["#F7A823", "#E8590C"]) {
    assert.ok(kontrast(simge, zemin) >= 4, `simge / hero karosu ${zemin}: ${kontrast(simge, zemin)}`);
    assert.ok(kontrast("#FFFFFF", zemin) < kontrast(simge, zemin), "beyaz simge aynı zeminde daha zayıftı");
  }
  const html = renderToStaticMarkup(createElement(IkonKaro, { ad: "nobet", sinif: "vt-kart__ikon" }));
  assert.match(html, /^<span class="vt-simge-karo vt-kart__ikon"><svg class="vt-ikon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">/);
});

test("kullanım alanları: altı kart, altı ayrı tek silüet; rozet içinde ve başlığın solunda; menü aynı simgeleri kullanır", () => {
  const html = renderToStaticMarkup(createElement(KullanimAlanlari));
  const beklenen = [["teslim", "Program teslimi"], ["seviye", "Gün öncesi seviye seçimi"], ["nobet", "Operasyon nöbeti"], ["finans", "Finansman ön değerlendirmesi"], ["lisansli", "Lisanslı GES"], ["lisanssiz", "Lisanssız GES"]] as const;
  assert.deepEqual([...oku("KullanimAlanlari.tsx").matchAll(/^\s*\{ ikon: "(\w+)", ad: "([^"]+)"/gm)].map((m) => [m[1], m[2]]), beklenen);
  assert.equal(say(html, '<div class="vt-kart__ust"><span class="vt-simge-karo vt-kart__ikon"><svg class="vt-ikon"'), 6);
  for (const [ikon, ad] of beklenen) {
    const svg = ciz(ikon).replace(/^<svg[^>]*>/, "");
    assert.ok(html.includes(`${svg}</span><h3 class="vt-kart__ad">${ad}</h3>`), `${ad}: ${ikon} simgesi başlığın solunda`);
  }
  // hedef yön: onaylı dosya, yatay kaydırıcı, izleme nabzı, sütun grafiği, tek güneş paneli, sanayi tesisi
  assert.deepEqual(beklenen.map(([ikon]) => RESMI[ikon][0]), ["file-check", "adjustments-horizontal", "activity", "chart-bar", "solar-panel", "building-factory-2"]);
  const ust = oku("UstCubuk.tsx");
  for (const [ikon, ad] of beklenen) assert.match(ust, new RegExp(`ad: "${ad}"[^}]*ikon: "${ikon}"`), ad);
});

test("dil birliği: bütün kart simgeleri rozetten geçer; hero karoları ve menü aynı modülü kullanır; başka SVG simgesi yok", () => {
  for (const [Bilesen, adet] of [[NedenPvquant, 8], [TurkiyePiyasasi, 5]] as const) {
    const html = renderToStaticMarkup(createElement(Bilesen));
    assert.equal(say(html, '<span class="vt-simge-karo vt-kart__ikon"><svg class="vt-ikon"'), adet);
    // bir bölümde aynı simge iki kartta kullanılmaz
    assert.equal(new Set([...html.matchAll(/<span class="vt-simge-karo vt-kart__ikon">(<svg.*?<\/svg>)/g)].map((m) => m[1])).size, adet);
  }
  assert.match(oku("TurkiyePiyasasi.tsx"), /\{ ikon: "guncelleme", ad: "Gün içi güncelleme"/);
  const hero = renderToStaticMarkup(createElement(Hero));
  assert.equal([...hero.matchAll(/<span class="vt-karo vt-karo--\d"><svg class="vt-ikon" viewBox="0 0 24 24"/g)].length, 4);
  // çıplak kart simgesi kalmadı; simge çizimi yalnız Ikon.tsx'te (grafik tuvali ve marka işareti ayrı katmandır)
  for (const ad of readdirSync(KOK).filter((d) => d.endsWith(".tsx"))) {
    const dosya = oku(ad);
    assert.doesNotMatch(dosya, /<Ikon [^>]*sinif="vt-kart__ikon"/, `${ad}: rozetsiz kart simgesi`);
    if (ad !== "Ikon.tsx" && ad !== "GunesLogo.tsx") assert.doesNotMatch(dosya, /<svg|<path /, `${ad}: modül dışında simge çizimi`);
  }
  // kullanılmayan simge yok: modüldeki her ad bir bileşende geçer
  const hepsi = readdirSync(KOK).filter((d) => d.endsWith(".tsx") && d !== "Ikon.tsx").map(oku).join("\n");
  for (const ad of IKON_ADLARI) assert.match(hepsi, new RegExp(`"${ad}"`), `${ad}: kullanılmıyor`);
});
