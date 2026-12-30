// Vitrin simge dili (Ikon.tsx): tek aile (Phosphor Icons 2.1.1, MIT, «duotone» takımı), tek ızgara; sunum yönü: kutusuz iki ton.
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
const { Ikon } = await import("../../src/features/vitrin/Ikon.tsx");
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
const IKON_ADLARI = [...kaynak.matchAll(/^ {2}(\w+): [\["]/gm)].map((m) => m[1]) as IkonAdi[];
const ciz = (ad: IkonAdi) => renderToStaticMarkup(createElement(Ikon, { ad }));
const yollar = (ad: IkonAdi) => [...ciz(ad).matchAll(/ d="([^"]+)"/g)].map((m) => m[1]);
const say = (html: string, parca: string) => html.split(parca).length - 1;
const jeton = (ad: string) => new RegExp(`${ad}: (#[0-9A-Fa-f]{6})`).exec(css)![1];
const isik = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const kontrast = (a: string, b: string) => { const [u, v] = [isik(a), isik(b)].sort((p, q) => q - p); return (u + 0.05) / (v + 0.05); };

/** Simge → [özgün Phosphor adı, resmî yol verisinin özeti (sha256, ilk 16 hane; yollar «|» ile birleştirilir)]. */
const RESMI: Record<string, [string, string]> = {
  tahmin: ["chart-line", "78dfdb0dac415ddd"], aralik: ["arrows-vertical", "5837d177b02ec9d0"], program: ["calendar-dots", "245c1522d678aa8a"],
  uzlastirma: ["scales", "8a7f6ef7e21f4d6a"], rapor: ["file-text", "211ab4ee746d830b"], kalibrasyon: ["crosshair", "4085b3df94c67d32"],
  kayit: ["clipboard-text", "80d6c9457adc2158"], kural: ["gavel", "4d41cd73623ceb95"], alarm: ["bell", "2e9f15d28cdb01cc"],
  kurulum: ["plug", "881a1f936e579eb0"], veri: ["lock", "742698f3e8583c41"], disaAktar: ["tray-arrow-down", "e51d4e8aee9f6af8"],
  guncelleme: ["arrows-clockwise", "66e5667f7cef8207"], teslim: ["calendar-check", "ae8133f4c3ea0b95"], seviye: ["gauge", "19c2fb4111fcdf24"],
  nobet: ["shield-check", "65d423aeca4d8a93"], finans: ["chart-bar", "c008b91c9498e960"], lisansli: ["solar-panel", "d846ba8e096765b6"],
  lisanssiz: ["buildings", "3aa0ebba01789c15"], gunes: ["sun", "d28e2af9909616f3"], asagi: ["caret-down", "6d222fbd0557b262"],
};

/** Yol komutlarının uç noktaları (mutlak koordinat): simgenin ızgaradaki yerini ve boyunu sınamaya yeter. */
function ucNoktalar(d: string): [number, number][] {
  const noktalar: [number, number][] = [];
  let x = 0, y = 0, bx = 0, by = 0;
  for (const m of d.matchAll(/([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)/g)) {
    const goreli = m[1] === m[1].toLowerCase();
    let K = m[1].toUpperCase();
    if (K === "Z") { x = bx; y = by; continue; }
    // yay bayrakları sayıya bitişik yazılabilir (…,0,0,1-8,8): bayraklar tek hanedir
    const ham = m[2].match(/-?\d*\.?\d+(?:e-?\d+)?/g) ?? [];
    const adim = { M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, Q: 4, T: 2, A: 7 }[K]!;
    const s: number[] = [];
    for (const parca of ham) {
      const sira = s.length % adim;
      if (K === "A" && (sira === 3 || sira === 4) && /^[01]\d/.test(parca)) { s.push(Number(parca[0])); const kalan = parca.slice(1); if (kalan) s.push(Number(kalan)); } else s.push(Number(parca));
    }
    assert.ok(s.length > 0 && s.length % adim === 0, `${m[0].slice(0, 40)}: ${m[1]} komutunda eksik sayı`);
    for (let i = 0; i < s.length; i += adim) {
      const p = s.slice(i, i + adim);
      if (K === "H") x = goreli ? x + p[0] : p[0];
      else if (K === "V") y = goreli ? y + p[0] : p[0];
      else { const [px, py] = p.slice(-2); x = goreli ? x + px : px; y = goreli ? y + py : py; }
      noktalar.push([x, y]);
      if (K === "M") { bx = x; by = y; K = "L"; }
    }
  }
  return noktalar;
}

test("simge modülü: 21 simge tek aileden; yol verisi resmî dosyayla aynı; renk, kalınlık ve stil çizimde yazılmaz", () => {
  assert.deepEqual([...IKON_ADLARI].sort(), Object.keys(RESMI).sort());
  assert.equal(new Set(IKON_ADLARI).size, 21);
  for (const ad of IKON_ADLARI) {
    const html = ciz(ad), [phosphor, ozet] = RESMI[ad];
    // kök: süs olarak işaretli, 256 birim ızgara; içerik yalnız yol (ek nitelik, grup, başlık, satır içi stil yok)
    assert.match(html, /^<svg class="vt-ikon" viewBox="0 0 256 256" aria-hidden="true" focusable="false">(?:<path class="vt-ikon__ton" d="[^"]+"><\/path>)?<path d="[^"]+"><\/path><\/svg>$/, ad);
    assert.doesNotMatch(html, /NaN|undefined|style=|stroke|fill=|opacity=/, ad);
    // resmî yol: özeti dosyadakiyle aynı (elle düzeltme, kırpma, birleştirme yok)
    const d = yollar(ad);
    assert.equal(createHash("sha256").update(d.join("|")).digest("hex").slice(0, 16), ozet, `${ad}: yol verisi Phosphor «${phosphor}» dosyasından farklı`);
    assert.ok(new RegExp(`Phosphor \`${phosphor}\`(?: \\(bold\\))?\\. \\*/\\n {2}${ad}: `).test(kaynak), `${ad}: özgün ad (${phosphor}) yorumda yazılı`);
    // ızgara: çizim 256 birimlik karenin içinde ve ortasında, alanın çoğunu kullanır
    const noktalar = d.flatMap(ucNoktalar);
    const xs = noktalar.map((n) => n[0]), ys = noktalar.map((n) => n[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    assert.ok(x0 >= 0 && x1 <= 256 && y0 >= 0 && y1 <= 256, `${ad}: (${x0}–${x1}, ${y0}–${y1}) ızgaranın dışında`);
    if (ad !== "asagi") {
      assert.ok(Math.abs((x0 + x1) / 2 - 128) <= 32 && Math.abs((y0 + y1) / 2 - 128) <= 32, `${ad}: merkez (${(x0 + x1) / 2}, ${(y0 + y1) / 2})`);
      assert.ok(Math.max(x1 - x0, y1 - y0) >= 150, `${ad}: çizim küçük (${x1 - x0} × ${y1 - y0})`);
    }
  }
  // aynı çizim iki ada verilmez
  assert.equal(new Set(IKON_ADLARI.map((ad) => yollar(ad).join("|"))).size, 21);
});

test("kaynak ve lisans: aile, sürüm ve MIT bildirimi modülde yazılı; önceki ailelerden ve elle çizimden iz yok", () => {
  assert.match(kaynak, /Phosphor Icons ailesindendir \(sürüm 2\.1\.1, «duotone» takımı/);
  assert.match(kaynak, /Phosphor Icons — MIT License — Copyright \(c\) 2023 Phosphor Icons/);
  assert.match(kaynak, /The above copyright notice\s+\*?\s*and this permission notice shall be included in all copies or substantial portions of the Software\./);
  // önceki turların çizimleri geri gelmez: Tabler yolları, elle çizilmiş şekil öğeleri, çizgi tabanlı stil
  assert.doesNotMatch(kaynak, /Tabler|<circle|<rect|<line|<polyline|<polygon|strokeWidth|stroke=/);
  for (const [ne, eski] of [
    ["sıkı ızgaralı panel (Tabler solar-panel)", "M4.28 14h15.44"], ["bacalı fabrika (Tabler building-factory-2)", "M3 21h18"], ["EKG çizgisi (Tabler activity)", "M3 12h4l3 8l4 -16l3 8h4"],
    ["«Ayarlar» kaydırıcısı (Tabler adjustments-horizontal)", "M12 6a2 2 0 1 0 4 0"], ["elle çizilmiş dağılım eğrisi", "M8 10.5v9.75M12 5v15.25"], ["ev", "M3 11 12 3l9 8"],
  ] as const) assert.ok(!kaynak.includes(eski), `${ne} çizimi geri gelmiş`);
  // dört zayıf metaforun yerine seçilenler
  assert.deepEqual((["seviye", "nobet", "lisansli", "lisanssiz"] as const).map((ad) => RESMI[ad][0]), ["gauge", "shield-check", "solar-panel", "buildings"]);
  // çalışma zamanı bağımlılığı eklenmedi: simge ailesi paket olarak yüklenmez
  const paket = JSON.parse(readFileSync(new URL("../../package.json", import.meta.url), "utf8"));
  for (const ad of Object.keys({ ...paket.dependencies, ...paket.devDependencies })) assert.doesNotMatch(ad, /tabler|phosphor|lucide|carbon\/icons|heroicons|react-icons/, ad);
});

test("simge stili tek yerde: dolgu tabanlı, renk currentColor; hiçbir simge kuralı çizgi (stroke) yazmaz; 14 px altı yok", () => {
  assert.match(css, /\.vt-ikon \{ width: 24px; height: 24px; fill: currentColor; color: var\(--vt-murekkep\); \}/);
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    const secici = m[1].trim();
    if (!/ikon|karo|simge|__ok\b|vt-dosya/.test(secici)) continue;
    assert.doesNotMatch(m[2], /stroke|vector-effect/, `${secici}: simgeler dolgu tabanlıdır`);
  }
  assert.match(css, /\.vt-sss__ok \{ flex: none; width: 18px; height: 18px; color: var\(--vt-turuncu\);/);
  assert.match(css, /\.vt-nav__ok \{ width: 14px; height: 14px;/);
  // okuma boyutu: içerik simgeleri en az 20 px (yön okları 14 ve 18 px)
  for (const m of css.matchAll(/([^{}]*\.vt-ikon)\s*\{[^}]*width: (\d+)px/g)) assert.ok(Number(m[2]) >= 20, `${m[1].trim()}: ${m[2]} px`);
  // şeftali rozet zemini ve önceki turların ton sınıfı geri gelmez
  assert.doesNotMatch(css, /--vt-gunes-acik|#FCEBD0|vt-ikon__dolu/i);
});

test("sunum — kutusuz iki ton: rozet yok; lacivert ana geometri + amber resmî katman; hiza ve kontrast ölçülü", () => {
  assert.match(css, /\.vt-ikon \{ width: 24px; height: 24px; fill: currentColor; color: var\(--vt-murekkep\); \}/);
  assert.match(css, /\.vt-ikon__ton \{ fill: var\(--vt-gunes\); \}/);
  // kutu içinde kutu yok: rozet sınıfı ne bileşende ne stilde kalır; menü ve kart simgesi zeminsiz, kenarsız
  assert.doesNotMatch(css, /vt-simge-karo/);
  assert.doesNotMatch(kaynak, /IkonKaro|vt-simge-karo/);
  assert.match(css, /\.vt-mega__ikon \{ flex: none; margin-top: -2px; \}/, "24 px simge, 20 px'lik başlık satırının ortasına oturur");
  assert.match(css, /\.vt-mega__oge \{ display: flex; gap: 14px; padding: 8px 10px; border-radius: 4px; text-decoration: none; \}/);
  assert.match(css, /\.vt-kart__ikon \{ flex: none; width: 36px; height: 36px; \}/);
  assert.match(css, /\.vt-kart > \.vt-kart__ikon \+ \.vt-kart__ad \{ margin-top: 18px; \}/);
  // tek ve iki satırlı başlık: üst satır her kartta iki başlık satırı yüksekliğinde, simge ve başlık ortalı; gövde metni aynı hizada başlar
  assert.match(css, /\.vt-kart__ust \{ display: flex; align-items: center; gap: 14px; min-height: 52px; \}/);
  assert.match(css, /\.vt-kart--alan \.vt-kart__ad \{ font-size: 20px; line-height: 26px; \}/);
  assert.match(css, /\.vt-kart--alan \.vt-kart__metin \{ margin-top: 16px;/);
  // hero karosunda aynı iki ton: lacivert çizgi, açık katman
  assert.match(css, /\.vt-karo \{[^}]*background: linear-gradient\(135deg, #F7A823 0%, #E8590C 100%\); color: var\(--vt-murekkep\); \}/);
  assert.match(css, /\.vt-karo \.vt-ikon \{ width: 26px; height: 26px; \}/);
  assert.match(css, /\.vt-karo \.vt-ikon__ton \{ fill: var\(--vt-beyaz\); opacity: \.72; \}/);
  assert.match(css, /\.vt-dosya \.vt-ikon \{ flex: none; width: 22px; height: 22px; \}/);
  // ana geometri her yüzeyde metin ölçütünün üstünde; çizgi kendi katmanının üstünde de okunur; katman süstür (anlam çizgide)
  for (const zemin of [jeton("--vt-beyaz"), jeton("--vt-bej")]) assert.ok(kontrast(jeton("--vt-murekkep"), zemin) >= 7, `lacivert / ${zemin}`);
  assert.ok(kontrast(jeton("--vt-murekkep"), jeton("--vt-gunes")) >= 4.5, `lacivert / amber katman ${kontrast(jeton("--vt-murekkep"), jeton("--vt-gunes"))}`);
  for (const zemin of ["#F7A823", "#E8590C"]) assert.ok(kontrast(jeton("--vt-murekkep"), zemin) >= 4, `lacivert / hero karosu ${zemin}`);
  // ikinci katman yön oku dışında her simgede var ve ana geometriden ÖNCE çizilir
  for (const ad of IKON_ADLARI) assert.equal(say(ciz(ad), 'class="vt-ikon__ton"'), ad === "asagi" ? 0 : 1, ad);
});

test("kullanım alanları: altı kart, altı ayrı tek silüet; simge başlığın solunda; menü aynı simgeleri kullanır", () => {
  const html = renderToStaticMarkup(createElement(KullanimAlanlari));
  const beklenen = [["teslim", "Program teslimi"], ["seviye", "Gün öncesi seviye seçimi"], ["nobet", "Operasyon nöbeti"], ["finans", "Finansman ön değerlendirmesi"], ["lisansli", "Lisanslı GES"], ["lisanssiz", "Lisanssız GES"]] as const;
  assert.deepEqual([...oku("KullanimAlanlari.tsx").matchAll(/^\s*\{ ikon: "(\w+)", ad: "([^"]+)"/gm)].map((m) => [m[1], m[2]]), beklenen);
  assert.equal(say(html, '<div class="vt-kart__ust"><svg class="vt-ikon vt-kart__ikon"'), 6);
  for (const [ikon, ad] of beklenen) {
    const ic = ciz(ikon).replace(/^<svg[^>]*>/, "");
    assert.ok(html.includes(`${ic}<h3 class="vt-kart__ad">${ad}</h3>`), `${ad}: ${ikon} simgesi başlığın solunda`);
  }
  // onaylı çizelge, seviye göstergesi, koruma kalkanı, sütun grafiği, güneş altında panel, ticari yapı
  assert.deepEqual(beklenen.map(([ikon]) => RESMI[ikon][0]), ["calendar-check", "gauge", "shield-check", "chart-bar", "solar-panel", "buildings"]);
  assert.equal(new Set(beklenen.map(([ikon]) => ciz(ikon))).size, 6);
  const ust = oku("UstCubuk.tsx");
  for (const [ikon, ad] of beklenen) assert.match(ust, new RegExp(`ad: "${ad}"[^}]*ikon: "${ikon}"`), ad);
});

test("dil birliği: bütün kart simgeleri aynı sunumdan geçer; hero karoları ve menü aynı modülü kullanır; başka SVG simgesi yok", () => {
  for (const [Bilesen, adet] of [[NedenPvquant, 8], [TurkiyePiyasasi, 5]] as const) {
    const html = renderToStaticMarkup(createElement(Bilesen));
    assert.equal(say(html, '<svg class="vt-ikon vt-kart__ikon"'), adet);
    // bir bölümde aynı simge iki kartta kullanılmaz
    assert.equal(new Set([...html.matchAll(/(<svg class="vt-ikon[^>]*>.*?<\/svg>)/g)].map((m) => m[1])).size, adet);
  }
  assert.match(oku("TurkiyePiyasasi.tsx"), /\{ ikon: "guncelleme", ad: "Gün içi güncelleme"/);
  const hero = renderToStaticMarkup(createElement(Hero));
  assert.equal([...hero.matchAll(/<span class="vt-karo vt-karo--\d"><svg class="vt-ikon" viewBox="0 0 256 256"/g)].length, 4);
  assert.match(oku("UstCubuk.tsx"), /<Ikon ad=\{oge\.ikon\} sinif="vt-mega__ikon" \/>/);
  // tek sunum: simge çizimi yalnız Ikon.tsx'te (grafik tuvali ve marka işareti ayrı katmandır)
  for (const ad of readdirSync(KOK).filter((d) => d.endsWith(".tsx"))) {
    const dosya = oku(ad);
    assert.doesNotMatch(dosya, /IkonKaro|vt-simge-karo/, `${ad}: sunum dışı kart simgesi`);
    if (ad !== "Ikon.tsx" && ad !== "GunesLogo.tsx") assert.doesNotMatch(dosya, /<svg|<path /, `${ad}: modül dışında simge çizimi`);
  }
  // kullanılmayan simge yok: modüldeki her ad bir bileşende geçer
  const hepsi = readdirSync(KOK).filter((d) => d.endsWith(".tsx") && d !== "Ikon.tsx").map(oku).join("\n");
  for (const ad of IKON_ADLARI) assert.match(hepsi, new RegExp(`"${ad}"`), `${ad}: kullanılmıyor`);
});
