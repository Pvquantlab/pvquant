// Canlı grafik bileşenleri (grafikler/*.tsx) ve tuval çizicisi (grafikler/cizim.ts): GERÇEK bileşenler Node'da çizilir
// (tarayıcı ve jsdom yok); tuval çizimi, çağrıları kaydeden sahte bir 2B bağlamla sınanır: hangi yol, hangi renk, hangi
// kalınlık, hangi kırpma içinde, hangi sırayla. Sözleşme referans telemetri tuvalinin koyu terminal görünümüdür:
// SIFIR ÖN-ÇİZİM (veri katmanlarının tamamı öncü noktanın konumunda kırpılır), palet ve kalınlıklar birebir.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import type { Layer, State } from "../../src/features/vitrin/grafikler/oynatma.ts";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { Gosterge, Tuval, ORNEK, TEMSILI_NOT, PENCERE_NOTU } = await import("../../src/features/vitrin/grafikler/Tuval.tsx");
const { HeroKonsol } = await import("../../src/features/vitrin/grafikler/HeroKonsol.tsx");
const { OzetTablosu, TahminGorsel, ProgramGorsel, SapmaGorsel, RaporGorsel } = await import("../../src/features/vitrin/UrunGorselleri.tsx");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { activeStep, createState, ilkDurum, isVisible, isolate, setMode, toggleLayer } = await import("../../src/features/vitrin/grafikler/oynatma.ts");
const { DIM_ALPHA, THEMES, activePoint, eakRozeti, padOf, renderFrame } = await import("../../src/features/vitrin/grafikler/cizim.ts");
const { evalMonotoneY } = await import("../../src/features/vitrin/grafikler/olcek.ts");
const { DATASETS, EAK_VAL, NOW_IDX_3D } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");
const { aralik, yuzde1 } = await import("../../src/features/vitrin/grafikler/bicim.ts");

type Model = ReturnType<typeof tahminModeli> | ReturnType<typeof programModeli> | ReturnType<typeof sapmaModeli>;
type Mode = keyof typeof DATASETS;
const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const ciz = (model: Model, durum: object = {}, yalin = false) =>
  renderToStaticMarkup(createElement(Tuval, { model, yalin, canli: { durum: { ...ilkDurum(model), ...durum }, alan: { current: null }, tuval: { current: null }, dugme() {}, vurgula() {}, gizle() {}, olaylar: {} } as never }));
const say = (html: string, parca: string) => html.split(parca).length - 1;
const metin = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
const pal = THEMES.dark;

/** Sahte 2B bağlam: her çizim işlemini o andaki kalem durumu ve geçerli kırpma kutusuyla kaydeder (save / restore yığını
 *  gerçek bağlam gibi çalışır). Yazı genişliği harf başına 6,5 pikseldir. */
interface Gradyan { a: number[]; duraklar: [number, string][] }
interface Kayit { is: string; a: number[]; yazi?: string; renk: string; gradyan?: Gradyan; kalinlik: number; kesik: number[]; alfa: number; yol: [string, ...number[]][]; kirpma: number[] | null; font: string; hiza: string; birlesim: string; uc: string }
function baglam() {
  const kayitlar: Kayit[] = [];
  let yol: [string, ...number[]][] = [];
  let durum = { fillStyle: "" as unknown, strokeStyle: "" as unknown, lineWidth: 1, globalAlpha: 1, font: "", textAlign: "left", textBaseline: "alphabetic", lineJoin: "miter", lineCap: "butt", kesik: [] as number[], kirpma: null as number[] | null };
  const yigin: (typeof durum)[] = [];
  const yaz = (is: string, a: number[], doluMu: boolean, yazi?: string) => {
    const boya = doluMu ? durum.fillStyle : durum.strokeStyle;
    kayitlar.push({ is, a, yazi, renk: typeof boya === "string" ? boya : "gradyan", gradyan: typeof boya === "string" ? undefined : (boya as Gradyan), kalinlik: durum.lineWidth, kesik: [...durum.kesik],
      alfa: durum.globalAlpha, yol: [...yol], kirpma: durum.kirpma, font: durum.font, hiza: `${durum.textAlign}/${durum.textBaseline}`, birlesim: durum.lineJoin, uc: durum.lineCap });
  };
  const c: Record<string, unknown> = {
    save: () => yigin.push({ ...durum, kesik: [...durum.kesik] }),
    restore: () => { durum = yigin.pop()!; },
    beginPath: () => { yol = []; },
    moveTo: (x: number, y: number) => yol.push(["M", x, y]),
    lineTo: (x: number, y: number) => yol.push(["L", x, y]),
    bezierCurveTo: (...a: number[]) => yol.push(["C", ...a]),
    quadraticCurveTo: (...a: number[]) => yol.push(["Q", ...a]),
    arc: (x: number, y: number, r: number) => yol.push(["A", x, y, r]),
    rect: (...a: number[]) => yol.push(["R", ...a]),
    clip: () => { durum.kirpma = (yol.find((p) => p[0] === "R") as number[] | undefined)?.slice(1) as number[] ?? null; },
    closePath: () => yol.push(["Z"]),
    stroke: () => yaz("stroke", [], false),
    fill: () => yaz("fill", [], true),
    fillRect: (...a: number[]) => yaz("fillRect", a, true),
    fillText: (t: string, x: number, y: number) => yaz("fillText", [x, y], true, t),
    measureText: (t: string) => ({ width: t.length * 6.5 }),
    setLineDash: (d: number[]) => { durum.kesik = d; },
    createLinearGradient: (...a: number[]) => { const duraklar: [number, string][] = []; return { a, duraklar, addColorStop: (o: number, r: string) => duraklar.push([o, r]) }; },
  };
  for (const ad of ["fillStyle", "strokeStyle", "lineWidth", "globalAlpha", "font", "textAlign", "textBaseline", "lineJoin", "lineCap"] as const) {
    Object.defineProperty(c, ad, { get: () => durum[ad], set: (v: never) => { durum[ad] = v; } });
  }
  return { c: c as never, kayitlar, derinlik: () => yigin.length };
}
const B = { w: 496, h: 300 };
/** Bir kare çizer. `ayar` durum alanlarını ezer; `azalt` hareket azaltma tercihidir (grafik tam dolu). */
function kare(mode: Mode, ayar: Partial<State> = {}, b = B, azalt = false) {
  const { c, kayitlar, derinlik } = baglam();
  const state = { ...createState(mode, false), ...ayar };
  renderFrame(c, DATASETS[mode], state, b.w, b.h, azalt);
  assert.equal(derinlik(), 0, "her save bir restore ile kapanır");
  return kayitlar;
}
/** Çizicinin ölçeği (testte bağımsız hesaplanır). */
function olcek(mode: Mode, b = B) {
  const pad = padOf(mode, b.w), n = DATASETS[mode].points.length, plotW = b.w - pad.left - pad.right, plotH = b.h - pad.top - pad.bottom;
  return { pad, n, plotW, plotH, xOf: (i: number) => pad.left + (i / (n - 1)) * plotW, yOf: (v: number) => pad.top + plotH - (Math.max(0, Math.min(104, v)) / 104) * plotH };
}
const SON = { flow3d: { activeIndex: 288, autoCursorPos: 288 }, kgup: { kgupHourIdx: 14, kgupPos: 14 }, actual: { activeIndex: 60, autoCursorPos: 60 } } as const;
const yazilar = (k: Kayit[]) => k.filter((x) => x.is === "fillText").map((x) => x.yazi);
const cizgiler = (k: Kayit[], renk: string, kalinlik: number) => k.filter((x) => x.is === "stroke" && x.renk === renk && x.kalinlik === kalinlik);
const yaylar = (k: Kayit[], r: number) => k.filter((x) => (x.is === "fill" || x.is === "stroke") && x.yol.length === 1 && x.yol[0][0] === "A" && x.yol[0][3] === r);
const yakin = (a: number, b: number, e = 1e-6) => Math.abs(a - b) < e;
const FONT_EKSEN = '500 11px "IBM Plex Sans", "IBM Plex Sans Yedek", system-ui, sans-serif';
const FONT_HAP = '600 10.5px "IBM Plex Sans", "IBM Plex Sans Yedek", system-ui, sans-serif';

test("palet: koyu terminal görünümünün değerleri birebir; açık tema ve tema anahtarı yok", () => {
  assert.deepEqual(Object.keys(THEMES), ["dark"]);
  assert.deepEqual({ ...pal }, {
    bg: "#0E1826", grid: "rgba(248, 250, 252, 0.065)", axisBase: "rgba(248, 250, 252, 0.20)", axisText: "#94A3B8",
    pillBg: "#38BDF8", pillText: "#071324", forecastTint: "rgba(56, 189, 248, 0.035)", clearSkyStroke: "rgba(253, 224, 71, 0.24)",
    amber: "#F59E0B", amberStroke: "rgba(251, 191, 36, 0.90)", amberTop: "rgba(245, 158, 11, 0.32)", amberMid: "rgba(245, 158, 11, 0.15)", amberBot: "rgba(245, 158, 11, 0.02)",
    blue: "#38BDF8", blueBand: "rgba(56, 189, 248, 0.22)", blueGlowTop: "rgba(56, 189, 248, 0.18)", blueGlowBot: "rgba(56, 189, 248, 0.00)",
    surplusFill: "rgba(52, 211, 153, 0.22)", deficitFill: "rgba(251, 113, 133, 0.20)",
    eakStroke: "rgba(148, 163, 184, 0.45)", eakBadgeBg: "#24344D", eakBadgeText: "#F8FAFC",
    nowLine: "rgba(248, 250, 252, 0.34)", nowPillBg: "#F8FAFC", nowPillText: "#0E1826", crosshair: "rgba(248, 250, 252, 0.38)",
  });
  assert.equal(DIM_ALPHA, 0.16);
  const kod = oku("grafikler/cizim.ts") + oku("grafikler/Tuval.tsx") + oku("grafikler/HeroKonsol.tsx");
  assert.doesNotMatch(kod, /THEMES\.light|light:|data-theme|temaDegistir|Açık tema|Koyu tema/);
});

test("telemetri şeridi: etkin an + rozet solda, dört ölçüm TEK satırda; «Örnek santral görünümü» ve Duraklat / Oynat panoda şeritte, hero'da sekme çubuğunda", () => {
  const m = tahminModeli(), html = ciz(m), p = DATASETS.flow3d.points[NOW_IDX_3D];
  assert.match(html, /<p class="vt-tel__zaman"><b>Bugün · 13:30<\/b><span class="vt-tel__rozet vt-tel__rozet--gercek">Gerçekleşen<\/span><\/p>/);
  assert.match(html, new RegExp(`<span class="vt-tel__cip">${ORNEK}</span>`));
  assert.equal(ORNEK, "Örnek santral görünümü");
  assert.match(html, /<button type="button" class="vt-oynat" aria-label="Akışı duraklat">.*<span class="vt-oynat__ad">Duraklat<\/span><\/button>/);
  assert.match(ciz(m, { oynuyor: false }), /<button type="button" class="vt-oynat" aria-label="Akışı oynat">.*<span class="vt-oynat__ad">Oynat<\/span><\/button>/);
  assert.doesNotMatch(ciz(m, { hareket: false }), /vt-oynat/, "hareket azaltmada oynatma denetimi çizilmez");
  const olcumler = (h: string) => [...h.matchAll(/<div class="vt-olcum(?: vt-olcum--genis)?"><dt>(?:<i class="vt-tim vt-tim--(\w+)" aria-hidden="true"><\/i>)?([^<]+)<\/dt><dd(?: class="([\w-]+)")?>([^<]+)<\/dd><\/div>/g)].map((x) => x.slice(1));
  assert.deepEqual(olcumler(html), [
    ["gercek", "Gerçekleşen", undefined, yuzde1(p.actual)], ["bant", "Kötümser–iyimser", undefined, "—"],
    [undefined, "Bulutsuz hava", undefined, yuzde1(p.clearSky)], [undefined, "Bulut etkisi", undefined, yuzde1(p.clearSky - p.actual!)],
  ]);
  // şerit etkin adımı izler: tahmin ufkunda rozet ve ölçümler değişir, gerçekleşen yerine tahmin okunur
  const i = 96 * 2 + 50, q = DATASETS.flow3d.points[i], sonra = ciz(m, { adim: i });
  assert.match(sonra, /<b>Yarın · 12:30<\/b><span class="vt-tel__rozet vt-tel__rozet--tahmin">Tahmin<\/span>/);
  assert.deepEqual(olcumler(sonra).slice(0, 2), [["tahmin", "Tahmin", undefined, yuzde1(q.forecast)], ["bant", "Kötümser–iyimser", undefined, aralik(q.p10, q.p90)]]);
  // program: tam saat; uzlaştırma günü: sapmanın yönü değerin rengini belirler
  const program = ciz(programModeli());
  assert.match(program, /<b>Yarın · 12:00<\/b><span class="vt-tel__rozet vt-tel__rozet--tahmin">Yarının programı<\/span>/);
  assert.deepEqual(olcumler(program).map((x) => x[1]), ["Program (KGÜP)", "Kötümser–iyimser", "EAK Sınırı", "Sınıra kalan"]);
  assert.equal(olcumler(program)[2][3], yuzde1(EAK_VAL));
  const s = sapmaModeli(), fazla = Array.from({ length: s.adet }, (_, k) => k).find((k) => s.yon(k) === "fazla")!, eksik = Array.from({ length: s.adet }, (_, k) => k).find((k) => s.yon(k) === "eksik")!;
  assert.match(ciz(s, { adim: fazla }), /<dt>Fazla üretim<\/dt><dd class="vt-olcum__deger--fazla">\+\d+,\d\u00A0puan<\/dd>/);
  assert.match(ciz(s, { adim: eksik }), /<dt>Eksik üretim<\/dt><dd class="vt-olcum__deger--eksik">−\d+,\d\u00A0puan<\/dd>/);
  assert.match(ciz(s, { adim: 0 }), /<dt>Sapma<\/dt><dd class="vt-olcum__deger--esit">0,0\u00A0puan<\/dd>/);
  for (const h of [html, sonra, program]) { assert.equal(say(h, '<div class="vt-olcum'), 4); assert.doesNotMatch(h, / style="|NaN|undefined|\bP(10|50|90)\b/); }
  // aralık ölçümü iki değer taşır: sütunu geniştir (yalnız o); öteki ölçümler eşit sütunda
  for (const h of [html, program]) { assert.equal(say(h, '<div class="vt-olcum vt-olcum--genis"><dt><i class="vt-tim vt-tim--bant"'), 1); assert.equal(say(h, "vt-olcum--genis"), 1); }
  assert.equal(say(ciz(s), "vt-olcum--genis"), 0);
  // yalın şerit (hero konsolu): etiket ve oynatma denetimi şeritte değil sekme çubuğundadır; an ve ölçümler aynı satırda
  const yalin = ciz(m, {}, true);
  assert.match(yalin, /<div class="vt-tel vt-tel--yalin"><p class="vt-tel__zaman"><b>Bugün · 13:30<\/b><span class="vt-tel__rozet vt-tel__rozet--gercek">Gerçekleşen<\/span><\/p><dl class="vt-tel__olcumler">/);
  assert.doesNotMatch(yalin, /vt-tel__cip|vt-oynat/);
  assert.deepEqual(olcumler(yalin), olcumler(html));
  assert.match(html, /<div class="vt-tel"><p class="vt-tel__zaman">.*?<\/p><span class="vt-tel__cip">Örnek santral görünümü<\/span><button type="button" class="vt-oynat"/);
  // tek satır: ölçümler esnek satırdır (ızgara değil); yalnız dar kapta (< 480 px) ikişerli sarar. Hero'da an, ölçümlerin solunda
  const css = oku("vitrin.css");
  assert.match(css, /\.vt-tel__olcumler \{ grid-area: olcum; display: flex; gap: 8px 10px;[^}]*font-variant-numeric: tabular-nums;/);
  assert.match(css, /\.vt-olcum \{ flex: 1 1 0; min-width: 0; cursor: default; \}\n\.vt-olcum--genis \{ flex-grow: 1\.5; \}/);
  assert.match(css, /\.vt-tel--yalin \{ grid-template-columns: 132px minmax\(0, 1fr\); grid-template-areas: "zaman olcum"; column-gap: 16px; \}/);
  const kaplar = [...css.matchAll(/@container \(max-width: (\d+)px\) \{\n((?:  .*\n)+)\}/g)].map((x) => [Number(x[1]), x[2]] as const);
  assert.deepEqual(kaplar.map((x) => x[0]), [689, 659, 479, 380, 266]);
  const sarar = kaplar.filter((x) => /flex-wrap: wrap|flex: 1 1 calc\(50%/.test(x[1])).map((x) => x[0]);
  assert.deepEqual(sarar, [479], "600 px ve üstü kapta 2×2 ızgara yok: ölçümler yalnız 480 px altında sarar");
  assert.doesNotMatch(css, /\.vt-tel__olcumler \{[^}]*grid-template-columns/);
});

test("gösterge: her seri gerçek bir aç / kapat düğmesi; adlar «Tahmin» ve «Kötümser–iyimser»; kapalı ve vurgulu durumlar", () => {
  const dugmeler = (h: string) => [...h.matchAll(/<li class="vt-tlejant__oge"><button type="button" class="vt-tlejant__dugme( vt-tlejant__dugme--(?:secili|kisik))?" aria-pressed="(true|false)"><i class="vt-tim vt-tim--(\w+)" aria-hidden="true"><\/i><span class="vt-tlejant__ad">([^<]+)<\/span><\/button><\/li>/g)].map((m) => [m[4], m[3], m[2], m[1]?.split("--")[1]]);
  const html = ciz(tahminModeli());
  assert.match(html, /<ul class="vt-tlejant" role="list" aria-label="Grafik serileri"><li class="vt-tlejant__oge"><button type="button" class="vt-tlejant__dugme" aria-pressed="true">/);
  assert.deepEqual(dugmeler(html), [["Gerçekleşen", "gercek", "true", undefined], ["Tahmin", "tahmin", "true", undefined], ["Kötümser–iyimser", "bant", "true", undefined], ["Bulutsuz hava", "gok", "true", undefined]]);
  assert.deepEqual(dugmeler(ciz(programModeli())).map((d) => d[0]), ["Program (KGÜP)", "Kötümser–iyimser", "EAK Sınırı (%96)"]);
  assert.deepEqual(dugmeler(ciz(sapmaModeli())).map((d) => d[0]), ["Gerçekleşen", "Program (KGÜP)", "Eksik / fazla üretim", "Bulutsuz hava"]);
  for (const m of [tahminModeli(), programModeli(), sapmaModeli()]) assert.equal(say(ciz(m), "<button type=\"button\" class=\"vt-tlejant__dugme"), m.lejant.length, "her gösterge öğesi düğme");
  // üzerine gelinen açık seri: kendi düğmesi seçili, öteki AÇIK düğmeler kısık
  assert.deepEqual(dugmeler(ciz(tahminModeli(), { vurgu: "band" })).map((d) => d[3]), ["kisik", "kisik", "secili", "kisik"]);
  // kapalı seri: aria-pressed="false"; vurgu sırasında kısık sınıfı almaz (zaten soluk ve üstü çizili)
  assert.deepEqual(dugmeler(ciz(tahminModeli(), { gizli: ["band"] })).map((d) => d[2]), ["true", "true", "false", "true"]);
  assert.deepEqual(dugmeler(ciz(tahminModeli(), { gizli: ["band", "clearsky"], vurgu: "actual" })).map((d) => [d[2], d[3]]), [["true", "secili"], ["true", "kisik"], ["false", undefined], ["false", undefined]]);
  // stil: kapalı düğme %40, silik çerçeve, üstü çizili ad; vurguda öteki düğmeler %45; işaretçi imleci ve odak halkası
  const css = oku("vitrin.css");
  assert.match(css, /\.vt-tlejant__dugme \{[^}]*cursor: pointer;[^}]*\}/);
  assert.match(css, /\.vt-tlejant__dugme \{[^}]*touch-action: manipulation;/);
  assert.match(css, /\.vt-tlejant__dugme--secili \{ background: rgba\(248, 250, 252, \.06\); border-color: rgba\(248, 250, 252, \.46\); \}/, "üzerine gelinen düğme: ince parlak çerçeve");
  assert.match(css, /@media \(hover: hover\) \{\n  \.vt \.vt-tlejant__dugme:hover \{ background: rgba\(248, 250, 252, \.06\); border-color: rgba\(248, 250, 252, \.46\); \}\n\}/, "dokunmatikte yapışkan :hover yok");
  assert.match(css, /\.vt-tlejant__dugme--kisik \{ opacity: \.45; \}/);
  assert.match(css, /\.vt-tlejant__dugme\[aria-pressed="false"\] \{ opacity: \.4; border-color: rgba\(248, 250, 252, \.1\); \}/);
  assert.match(css, /\.vt-tlejant__dugme\[aria-pressed="false"\] \.vt-tlejant__ad \{ text-decoration: line-through; \}/);
  assert.match(css, /\.vt-tlejant__dugme:focus-visible \{ outline-offset: 2px; \}/);
  assert.match(css, /\.vt \.vt-konsol :focus-visible, \.vt \.vt-tuval :focus-visible \{ outline-color: var\(--vt-t-yazi\); \}/, "koyu zeminde açık odak halkası");
  const tuval = oku("grafikler/Tuval.tsx");
  assert.match(tuval, /onPointerEnter=\{\(\) => canli\.vurgula\(o\.katman \?\? null\)\} onPointerLeave=\{\(\) => canli\.vurgula\(null\)\}/, "şerit ölçümü → seri vurgusu");
  assert.doesNotMatch(tuval, /onKeyDown=\{[^}]*gizle/, "Enter ve Boşluk yerel <button> davranışıdır: ayrı tuş işleyicisi yok");
});
/** Göstergeyi gerçek bir durum makinesine bağlar: düğmelerin React işleyicileri (onClick, onPointerEnter / Leave) doğrudan
 *  çağrılır, ardından aynı durumla hem gösterge yeniden kurulur hem tuval karesi çizilir. */
function canliGosterge(model: Model) {
  const st = { ...createState(model.veri.mode, false), ...SON[model.veri.mode] } as State;
  const canli = { vurgula: (k: Layer | null) => { isolate(st, k); }, gizle: (k: Layer) => { toggleLayer(st, k); } };
  const dugmeler = () => {
    const ul = Gosterge({ model, durum: { vurgu: st.isolatedLayer, gizli: st.hidden[st.mode] }, canli });
    return (ul.props.children as { props: { children: { props: Record<string, never> & { children: [unknown, { props: { children: string } }] } } } }[]).map((li) => {
      const d = li.props.children.props as unknown as { className: string; "aria-pressed": boolean; type: string; onClick(): void; onPointerEnter(e: { pointerType: string }): void; onPointerLeave(): void; children: [unknown, { props: { children: string } }] };
      return { ad: d.children[1].props.children, sinif: d.className, acik: d["aria-pressed"], tur: d.type, tikla: () => d.onClick(), gir: (pointerType = "mouse") => d.onPointerEnter({ pointerType }), cik: () => d.onPointerLeave() };
    });
  };
  const bul = (ad: string) => dugmeler().find((d) => d.ad === ad)!;
  const cizim = () => { const { c, kayitlar } = baglam(); renderFrame(c, model.veri, st, B.w, B.h, false); return kayitlar; };
  return { st, dugmeler, bul, cizim };
}
test("gösterge düğmesi TIKLANINCA seri kapanır / açılır: aria-pressed değişir ve tuval o seriyi hiç çizmez", () => {
  // saatlik tahmin: dört seri, her birinin tuvaldeki izi
  const t = canliGosterge(tahminModeli());
  const iz = {
    "Gerçekleşen": (k: Kayit[]) => cizgiler(k, pal.amberStroke, 1.35).length,
    "Tahmin": (k: Kayit[]) => cizgiler(k, pal.blue, 2.1).length,
    "Kötümser–iyimser": (k: Kayit[]) => k.filter((x) => x.renk === pal.blueBand).length,
    "Bulutsuz hava": (k: Kayit[]) => k.filter((x) => x.kesik.join() === "2,4").length,
  };
  assert.deepEqual(t.dugmeler().map((d) => [d.tur, d.acik]), Array(4).fill(["button", true]));
  for (const ad of Object.keys(iz) as (keyof typeof iz)[]) assert.ok(iz[ad](t.cizim()) > 0, `${ad}: açıkken çizilir`);
  for (const ad of Object.keys(iz) as (keyof typeof iz)[]) {
    t.bul(ad).tikla();
    assert.equal(t.bul(ad).acik, false, `${ad}: aria-pressed="false"`);
    const k = t.cizim();
    assert.equal(iz[ad](k), 0, `${ad}: kapalıyken çizim çağrısı yok`);
    for (const oteki of Object.keys(iz) as (keyof typeof iz)[]) if (oteki !== ad) assert.ok(iz[oteki](k) > 0, `${oteki}: ${ad} kapalıyken çizilmeye devam eder`);
    assert.deepEqual(t.dugmeler().filter((d) => !d.acik).map((d) => d.ad), [ad]);
    t.bul(ad).tikla();
    assert.equal(t.bul(ad).acik, true, `${ad}: ikinci tıklamada geri açılır`);
    assert.ok(iz[ad](t.cizim()) > 0);
  }
  assert.deepEqual(t.st.hidden, { flow3d: [], kgup: [], actual: [] });
  // kapalı serinin öncü noktası da çizilmez (ışık huzmesi ve zaman hapı kalır); gerçekleşen bölgede nokta kehribardır
  const g = canliGosterge(tahminModeli());
  Object.assign(g.st, { activeIndex: 60, autoCursorPos: 60 });
  assert.equal(yaylar(g.cizim(), 4.6).length, 2);
  g.bul("Gerçekleşen").tikla();
  assert.equal(yaylar(g.cizim(), 4.6).length, 0, "kapalı serinin öncü noktası yok");
  assert.ok(yazilar(g.cizim()).some((y) => /^(Dün|Bugün) \d\d:\d\d$/.test(y)), "zaman hapı durur");
  // üretim programı: eğri, şerit ve EAK tavanı (kesikli çizgi + rozet) ayrı ayrı kapanır
  const p = canliGosterge(programModeli());
  assert.ok(cizgiler(p.cizim(), pal.blue, 2.4).length > 0 && p.cizim().some((x) => x.kesik.join() === "4,4") && yazilar(p.cizim()).includes(eakRozeti()));
  p.bul("EAK Sınırı (%96)").tikla();
  assert.ok(!p.cizim().some((x) => x.kesik.join() === "4,4") && !yazilar(p.cizim()).includes(eakRozeti()), "EAK çizgisi ve rozeti çizilmez");
  assert.ok(cizgiler(p.cizim(), pal.blue, 2.4).length > 0);
  p.bul("Program (KGÜP)").tikla();
  assert.equal(cizgiler(p.cizim(), pal.blue, 2.4).length, 0);
  assert.equal(yaylar(p.cizim(), 4.6).length, 0);
  assert.ok(p.cizim().some((x) => x.renk === pal.blueBand), "şerit açık kalır");
  assert.deepEqual(p.dugmeler().map((d) => d.acik), [false, true, false]);
  // program ve gerçekleşen: sapma dolguları ve saat platoları
  const s = canliGosterge(sapmaModeli());
  assert.ok(s.cizim().some((x) => x.renk === pal.surplusFill || x.renk === pal.deficitFill));
  s.bul("Eksik / fazla üretim").tikla();
  assert.ok(!s.cizim().some((x) => x.renk === pal.surplusFill || x.renk === pal.deficitFill));
  s.bul("Program (KGÜP)").tikla();
  assert.equal(cizgiler(s.cizim(), pal.blue, 2.2).length, 0);
  assert.ok(cizgiler(s.cizim(), pal.amberStroke, 1.35).length > 0, "gerçekleşen açık kalır");
  // renk ve kalınlık değişmez: bir seri kapalıyken ötekilerin çizim çağrıları açık hâldekiyle birebir aynıdır
  const tam = canliGosterge(tahminModeli()), eksik = canliGosterge(tahminModeli());
  eksik.bul("Bulutsuz hava").tikla();
  const sade = (k: Kayit[]) => k.filter((x) => x.kesik.join() !== "2,4").map((x) => [x.is, x.renk, x.kalinlik, x.alfa]);
  assert.deepEqual(sade(eksik.cizim()), sade(tam.cizim()));
});
test("gösterge düğmesinin ÜZERİNE GELİNCE yalnız o seri tam, öteki açık seriler %16; kapalı seri öne çıkarılamaz, ayrılınca hemen normale döner", () => {
  const t = canliGosterge(tahminModeli());
  t.bul("Tahmin").gir();
  assert.equal(t.st.isolatedLayer, "forecast");
  let k = t.cizim();
  assert.equal(cizgiler(k, pal.blue, 2.1)[0].alfa, 1);
  for (const x of [cizgiler(k, pal.amberStroke, 1.35)[0], k.find((y) => y.renk === pal.blueBand)!, k.find((y) => y.kesik.join() === "2,4")!]) assert.ok(yakin(x.alfa, DIM_ALPHA), "öteki seriler %16");
  assert.deepEqual(t.dugmeler().map((d) => d.sinif), ["vt-tlejant__dugme vt-tlejant__dugme--kisik", "vt-tlejant__dugme vt-tlejant__dugme--secili", "vt-tlejant__dugme vt-tlejant__dugme--kisik", "vt-tlejant__dugme vt-tlejant__dugme--kisik"]);
  t.bul("Tahmin").cik();
  assert.equal(t.st.isolatedLayer, null);
  k = t.cizim();
  for (const x of [cizgiler(k, pal.blue, 2.1)[0], cizgiler(k, pal.amberStroke, 1.35)[0], k.find((y) => y.renk === pal.blueBand)!]) assert.equal(x.alfa, 1, "ayrılınca tam açıklık");
  assert.ok(t.dugmeler().every((d) => d.sinif === "vt-tlejant__dugme"));
  // üzerindeyken tıklanıp kapatılan seri vurguyu bırakır; kapalı serinin üzerine gelmek hiçbir seriyi kısmaz
  t.bul("Kötümser–iyimser").gir();
  t.bul("Kötümser–iyimser").tikla();
  assert.equal(t.st.isolatedLayer, null);
  k = t.cizim();
  assert.equal(k.filter((x) => x.renk === pal.blueBand).length, 0);
  assert.equal(cizgiler(k, pal.blue, 2.1)[0].alfa, 1);
  t.bul("Kötümser–iyimser").cik();
  t.bul("Kötümser–iyimser").gir();
  assert.equal(t.st.isolatedLayer, null, "kapalı seri öne çıkarılamaz");
  assert.equal(cizgiler(t.cizim(), pal.amberStroke, 1.35)[0].alfa, 1);
  // imleç hâlâ üzerindeyken geri açılan seri hemen öne çıkar
  t.bul("Kötümser–iyimser").tikla();
  assert.equal(t.st.isolatedLayer, "band");
  assert.ok(yakin(cizgiler(t.cizim(), pal.blue, 2.1)[0].alfa, DIM_ALPHA));
  t.bul("Kötümser–iyimser").cik();
  // dokunmada «üzerine gelme» yok: parmak yalnız açar / kapatır, vurgu takılı kalmaz
  t.bul("Gerçekleşen").gir("touch");
  assert.equal(t.st.isolatedLayer, null);
  t.bul("Gerçekleşen").tikla();
  t.bul("Gerçekleşen").tikla();
  assert.equal(t.st.isolatedLayer, null);
  // sekme (görünüm) değişince vurgu sıfırlanır; kapalı seriler görünüm başına saklanır
  const st = createState("flow3d", false);
  toggleLayer(st, "band");
  isolate(st, "actual");
  setMode(st, "kgup", false);
  assert.deepEqual([st.isolatedLayer, st.hoverLayer, st.hidden.kgup.length], [null, null, 0], "yeni sekmede vurgu yok, bütün seriler açık");
  toggleLayer(st, "eak");
  setMode(st, "flow3d", false);
  assert.deepEqual(st.hidden, { flow3d: ["band"], kgup: ["eak"], actual: [] }, "her sekme kendi açık / kapalı durumunu korur");
  assert.equal(isVisible(st, "band"), false);
  assert.equal(isVisible(st, "eak"), true, "aynı adlı seri başka sekmede bağımsızdır");
  // kanca: tıklama ve vurgu aynı karede tuvale ve şeride yansır; hero'da konsola tıklamak sekmeyi sabitler
  const kanca = oku("grafikler/useCanliOynatma.ts");
  assert.match(kanca, /vurgula: \(seri: Layer \| null\) => \{ if \(s\.state && isolate\(s\.state, seri\)\) \{ sonra\(\); if \(s\.kare !== null\) bildir\(\); \} \},/);
  assert.match(kanca, /gizle: \(seri: Layer\) => \{\s*if \(!s\.state\) return;\s*toggleLayer\(s\.state, seri\);\s*sonra\(\);\s*if \(s\.kare !== null\) bildir\(\);\s*\},/);
  assert.match(kanca, /gizli: \[\.\.\.gizli\]/, "şeride kopya gider: React değişikliği görür");
  assert.match(oku("grafikler/HeroKonsol.tsx"), /onClickCapture=\{\(\) => \{ durumu\.current\.sabitlendi = true; \}\}/, "kapatılan seri kullanıcının altından başka sekmeye kaymaz");
});
test("erişilebilirlik: çizim alanı klavyeyle gezilen bir kaydırıcıdır; tuval süs sayılır, değerler ekran okuyucuya okunur", () => {
  for (const m of [tahminModeli(), programModeli(), sapmaModeli()]) {
    const html = ciz(m);
    const alan = new RegExp(`<div class="vt-cizim__alan vt-cizim__alan--${m.tur}" role="slider" tabindex="0" aria-orientation="horizontal" aria-label="([^"]+)" aria-valuemin="0" aria-valuemax="${m.adet - 1}" aria-valuenow="${m.odak}" aria-valuetext="([^"]+)"><canvas class="vt-cizim__tuval" aria-hidden="true"></canvas></div>`).exec(html);
    assert.ok(alan, m.tur);
    assert.ok(alan[1].endsWith(`Saatler arasında gezinmek için ok tuşlarını kullanın. ${TEMSILI_NOT}`), alan[1]);
    assert.equal(alan[2], m.okuma(m.odak).sesli);
    assert.equal(say(html, "<canvas"), 1, "tek tuval");
    assert.equal(say(html, "<svg"), 1, "çizimde SVG yok; kalan tek SVG oynatma düğmesinin imi");
  }
});

test("sabit katman: zemin, çok silik yatay ızgara, koyu taban çizgisi ve Y ekseni; programda tavan çizgisi yok, etiketi durur", () => {
  for (const mode of ["flow3d", "kgup", "actual"] as const) {
    const k = kare(mode), o = olcek(mode);
    assert.deepEqual([k[0].is, k[0].a, k[0].renk, k[0].kirpma], ["fillRect", [0, 0, B.w, B.h], pal.bg, null]);
    const eksen = k.filter((x) => x.is === "fillText" && x.hiza === "right/middle");
    assert.deepEqual(eksen.map((x) => x.yazi), ["0", "25", "50", "75", "%100"], mode);
    for (const e of eksen) assert.deepEqual([e.renk, e.font, e.a[0], e.kirpma, e.alfa], [pal.axisText, FONT_EKSEN, o.pad.left - 8, null, 1]);
    const yatay = k.filter((x) => x.is === "stroke" && x.yol.length === 2 && x.yol[0][1] === o.pad.left && x.yol[1][1] === o.pad.left + o.plotW && x.yol[0][2] === x.yol[1][2] && x.kesik.length === 0);
    assert.deepEqual(yatay.map((x) => x.renk), [pal.axisBase, ...Array(mode === "kgup" ? 3 : 4).fill(pal.grid)], `${mode}: programda %100 çizgisi çizilmez`);
    for (const x of yatay) { assert.equal(x.kalinlik, 1); assert.equal((x.yol[0][2] as number) % 1, 0.5, "bir piksellik çizgi piksel ızgarasında"); assert.equal(x.kirpma, null); }
    assert.deepEqual(yatay.map((x) => x.yol[0][2]), (mode === "kgup" ? [0, 25, 50, 75] : [0, 25, 50, 75, 100]).map((v) => Math.round(o.yOf(v)) + 0.5));
    assert.equal(k.filter((x) => x.is === "stroke" && x.yol.length === 2 && x.yol[0][1] === x.yol[1][1] && x.renk === pal.grid).length, 0, "dikey ızgara yok");
  }
  // boşluklar: programda sağda EAK rozetine yer; dar tuvalde tavan etiketi sola sığar
  assert.deepEqual(padOf("flow3d", 900), { top: 32, right: 18, bottom: 36, left: 44 });
  assert.deepEqual(padOf("kgup", 900), { top: 32, right: 74, bottom: 36, left: 44 });
  assert.deepEqual(padOf("kgup", 422), { top: 32, right: 64, bottom: 36, left: 40 });
  assert.deepEqual(padOf("actual", 315), { top: 32, right: 18, bottom: 36, left: 40 });
});

test("SIFIR ÖN-ÇİZİM: veri katmanlarının tamamı öncü noktanın konumunda kırpılır; noktanın sağı boştur", () => {
  const veriMi = (x: Kayit) => x.kesik.join() === "2,4" || [1.1, 1.35, 2.1, 2.2].includes(x.kalinlik) || [pal.blueBand, pal.surplusFill, pal.deficitFill, pal.clearSkyStroke, pal.amberStroke].includes(x.renk as never)
    || (x.gradyan?.duraklar.some(([, r]) => r === pal.amberTop || r === pal.blueGlowTop) ?? false) || yaylar([x], 2.5).length === 1 || x.yol.some((p) => p[0] === "C");
  for (const mode of ["flow3d", "kgup", "actual"] as const) {
    const o = olcek(mode);
    for (const oran of [0, 0.3, 0.6, 1]) {
      const ayar = mode === "kgup" ? { kgupPos: oran * 14, kgupHourIdx: Math.round(oran * 14) } : { autoCursorPos: oran * (o.n - 1), activeIndex: Math.round(oran * (o.n - 1)) };
      const k = kare(mode, ayar);
      const revealX = mode === "kgup" ? o.xOf(Math.min(o.n - 1, oran * 14 * 4 + 2)) : o.xOf(oran * (o.n - 1));
      const kirpilan = k.filter((x) => x.kirpma), acik = k.filter((x) => !x.kirpma);
      assert.ok(kirpilan.length >= 3, `${mode} ${oran}: veri katmanları çizildi`);
      for (const x of kirpilan) assert.deepEqual(x.kirpma!.map((v) => Number(v.toFixed(6))), [0, 0, Number(revealX.toFixed(6)), B.h], `${mode} ${oran}: kırpma kutusu öncü noktada biter`);
      assert.ok(kirpilan.every(veriMi), `${mode} ${oran}: kırpma içinde yalnız veri katmanı`);
      assert.deepEqual(acik.filter(veriMi), [], `${mode} ${oran}: kırpma dışında veri katmanı yok (silüet, ön-çizim yok)`);
      // kırpma dışında, noktanın sağına düşen her şey sabit katmandır: ızgara, eksen yazıları, EAK çizgisi ve rozeti
      for (const x of acik) {
        if (x.is === "fillRect" && x.renk === pal.bg) continue;
        const xs = x.is === "fillText" ? [x.a[0]] : x.is === "fillRect" ? [x.a[0] + x.a[2]] : x.yol.filter((p) => p[0] !== "Z").map((p) => (p[0] === "A" ? (p[1] as number) + (p[3] as number) : (p[p.length - 2] as number)));
        if (Math.max(...xs) <= revealX + 15) continue;   // öncü noktanın halesi ve zaman hapı noktaya bitişiktir
        const sabit = x.renk === pal.grid || x.renk === pal.axisBase || x.renk === pal.axisText || x.renk === pal.eakStroke || x.renk === pal.eakBadgeBg || x.renk === pal.eakBadgeText || x.renk === pal.pillBg || x.renk === pal.pillText;
        assert.ok(sabit, `${mode} ${oran}: noktanın sağında beklenmeyen çizim ${x.is} ${x.renk}`);
      }
    }
  }
  const cizim = oku("grafikler/cizim.ts");
  assert.match(cizim, /ctx\.rect\(0, 0, Math\.max\(0, revealX\), cssH\);\s*ctx\.clip\(\);/);
  assert.match(cizim, /const revealX = REDUCED_MOTION \? cssW : smoothX;/);
});

test("hareket azaltma: grafik ilk kareden tam dolu ve sabit (kırpma tuvalin tamamı)", () => {
  for (const mode of ["flow3d", "kgup", "actual"] as const) {
    const k = kare(mode, createState(mode, true), B, true), kirpilan = k.filter((x) => x.kirpma);
    assert.ok(kirpilan.length >= 3);
    for (const x of kirpilan) assert.deepEqual(x.kirpma, [0, 0, B.w, B.h], mode);
  }
  assert.ok(yazilar(kare("flow3d", createState("flow3d", true), B, true)).includes("Şimdi"));
});

test("saatlik tahmin (akış): noktalı açık gökyüzü, kehribar gerçekleşen alanı + 1,35 px çizgi, kenarsız şerit + 2,1 px tahmin", () => {
  const k = kare("flow3d", SON.flow3d), o = olcek("flow3d"), pts = DATASETS.flow3d.points, sx = o.xOf(NOW_IDX_3D);
  const gok = k.filter((x) => x.kesik.join() === "2,4");
  assert.equal(gok.length, 1);
  assert.deepEqual([gok[0].is, gok[0].renk, gok[0].kalinlik, gok[0].yol.length], ["stroke", pal.clearSkyStroke, 1.1, 289]);
  // gerçekleşen: alan «Şimdi»de biter; gradyan üç duraklı
  const alan = k.find((x) => x.is === "fill" && x.gradyan?.duraklar[0][1] === pal.amberTop)!;
  assert.deepEqual(alan.gradyan!.duraklar, [[0, pal.amberTop], [0.55, pal.amberMid], [1, pal.amberBot]]);
  assert.deepEqual(alan.gradyan!.a, [0, o.pad.top, 0, o.pad.top + o.plotH]);
  assert.ok(yakin(alan.yol[alan.yol.length - 2][1] as number, sx), "alan «Şimdi»de kapanır");
  const egri = cizgiler(k, pal.amberStroke, 1.35);
  assert.equal(egri.length, 1);
  assert.deepEqual([egri[0].yol.length, egri[0].birlesim], [NOW_IDX_3D + 1, "round"]);
  assert.ok(yakin(egri[0].yol[NOW_IDX_3D][2] as number, o.yOf(pts[NOW_IDX_3D].actual!)));
  // şerit: dolgu var, kenar çizgisi yok
  const serit = k.filter((x) => x.renk === pal.blueBand);
  assert.deepEqual(serit.map((x) => x.is), ["fill"], "şeridin kenar çizgisi yok");
  assert.equal(serit[0].yol.filter((p) => p[0] !== "Z").length, 2 * (288 - NOW_IDX_3D));
  assert.ok(yakin(serit[0].yol[0][1] as number, o.xOf(NOW_IDX_3D + 1)));
  const tahmin = cizgiler(k, pal.blue, 2.1);
  assert.equal(tahmin.length, 1);
  assert.deepEqual([tahmin[0].yol.length, tahmin[0].birlesim], [288 - NOW_IDX_3D, "round"]);
  assert.ok(yakin(tahmin[0].yol[0][2] as number, o.yOf(pts[NOW_IDX_3D + 1].forecast)));
  // sıra: gökyüzü → alan → eğri → şerit → tahmin
  const sira = [gok[0], alan, egri[0], serit[0], tahmin[0]].map((x) => k.indexOf(x));
  assert.deepEqual(sira, [...sira].sort((a, b) => a - b));
  // gelecek tonu: «Şimdi»den çizimin ulaştığı yere kadar
  const ton = k.find((x) => x.is === "fillRect" && x.renk === pal.forecastTint)!;
  assert.ok(yakin(ton.a[0], sx) && yakin(ton.a[2], o.pad.left + o.plotW - sx));
  assert.deepEqual([ton.a[1], ton.a[3]], [o.pad.top, o.plotH]);
});

test("«Şimdi» yarığı: öncü nokta oraya ulaşınca açılır; 4 px yarık, 1 px çizgi, hap ve nabız atan kehribar nokta", () => {
  const o = olcek("flow3d"), sx = o.xOf(NOW_IDX_3D), nowPt = DATASETS.flow3d.points[NOW_IDX_3D];
  const once = kare("flow3d", { autoCursorPos: 140, activeIndex: 140 });
  assert.ok(!yazilar(once).includes("Şimdi"), "nokta ulaşmadan yarık yok");
  assert.equal(once.filter((x) => x.renk === pal.forecastTint).length, 0, "gelecek tonu da yok");
  const k = kare("flow3d", { autoCursorPos: 150, activeIndex: 150, pulsePhase: Math.PI / 2 });
  const yarik = k.find((x) => x.is === "fillRect" && x.renk === pal.bg && x.a[2] === 4)!;
  assert.deepEqual(yarik.a.map((v) => Number(v.toFixed(6))), [Number((sx - 2).toFixed(6)), o.pad.top, 4, o.plotH]);
  const cizgi = cizgiler(k, pal.nowLine, 1)[0];
  assert.deepEqual(cizgi.yol, [["M", Math.round(sx) + 0.5, o.pad.top], ["L", Math.round(sx) + 0.5, o.pad.top + o.plotH]]);
  const hap = k.find((x) => x.is === "fill" && x.renk === pal.nowPillBg)!;
  assert.deepEqual(hap.yol[0].map((v) => (typeof v === "number" ? Number(v.toFixed(6)) : v)), ["M", Number((sx - 23 + 9).toFixed(6)), o.pad.top - 22], "46 × 18 px hap, tam yuvarlak");
  const yazi = k.find((x) => x.yazi === "Şimdi")!;
  assert.deepEqual([yazi.renk, yazi.font, yazi.hiza, yazi.a[1]], [pal.nowPillText, FONT_HAP, "center/middle", o.pad.top - 12.5]);
  // nabız: yarıçap 4,5 → 10 px, açıklık 0,42 → 0; çekirdek 3,5 px kehribar, zemin renginde 1,5 px çerçeve
  const ny = o.yOf(nowPt.actual!);
  const nabiz = k.find((x) => x.is === "fill" && x.renk.startsWith("rgba(245, 158, 11, 0.0") && x.yol[0][0] === "A")!;
  assert.deepEqual([nabiz.yol[0][3], nabiz.renk], [10, "rgba(245, 158, 11, 0.000)"]);
  const dar = kare("flow3d", { autoCursorPos: 150, activeIndex: 150, pulsePhase: -Math.PI / 2 }).find((x) => x.is === "fill" && x.renk === "rgba(245, 158, 11, 0.420)")!;
  assert.equal(dar.yol[0][3], 4.5);
  const cekirdek = yaylar(k, 3.5);
  assert.deepEqual(cekirdek.map((x) => [x.is, x.renk, x.kalinlik]), [["fill", pal.amber, 1], ["stroke", pal.bg, 1.5]].map(([is, renk, kal], i) => [is, renk, i === 1 ? kal : cekirdek[0].kalinlik]));
  assert.ok(yakin(cekirdek[0].yol[0][2] as number, ny));
  // hap hiçbir genişlikte kırpılmaz (hero 422 px, telefon 315 px)
  for (const w of [224, 250, 280, 315, 343, 422, 496, 760, 1100]) {
    const oo = olcek("flow3d", { w, h: 264 }), x = oo.xOf(NOW_IDX_3D);
    assert.ok(x - 23 >= 0 && x + 23 <= w && oo.pad.top - 22 >= 0, `${w}: «Şimdi» hapı tuvalin içinde`);
  }
});

test("üretim programı: pürüzsüz 2,4 px eğri, altında ışık, kenarsız şerit ve saatlik düğümler; kopuk kutu ve dikey duvar yok", () => {
  const k = kare("kgup", SON.kgup), o = olcek("kgup"), pts = DATASETS.kgup.points;
  const egri = cizgiler(k, pal.blue, 2.4).filter((x) => x.yol.some((p) => p[0] === "C"));
  assert.equal(egri.length, 1);
  assert.deepEqual([egri[0].yol[0][0], egri[0].yol.filter((p) => p[0] === "C").length, egri[0].yol.length, egri[0].birlesim, egri[0].uc], ["M", 16, 17, "round", "round"]);
  // düğümler: uçlar + her saat bloğunun ortası
  const dugumler = [{ x: o.xOf(0), y: o.yOf(pts[0].kgup) }, ...Array.from({ length: 15 }, (_, b) => ({ x: o.xOf(b * 4 + 2), y: o.yOf(pts[b * 4].kgup) })), { x: o.xOf(60), y: o.yOf(pts[56].kgup) }];
  egri[0].yol.forEach((p, i) => { const [x, y] = p.slice(-2) as number[]; assert.ok(yakin(x, dugumler[i].x) && yakin(y, dugumler[i].y), `düğüm ${i}`); });
  const isik = k.find((x) => x.is === "fill" && x.gradyan?.duraklar[0][1] === pal.blueGlowTop)!;
  assert.deepEqual(isik.gradyan!.duraklar, [[0, pal.blueGlowTop], [1, pal.blueGlowBot]]);
  const serit = k.filter((x) => x.renk === pal.blueBand);
  assert.deepEqual(serit.map((x) => x.is), ["fill"], "şeridin kenar çizgisi yok");
  assert.equal(serit[0].yol.filter((p) => p[0] === "C").length, 32, "üst ve alt sınır aynı pürüzsüz eğriyle");
  assert.ok(k.indexOf(isik) < k.indexOf(serit[0]) && k.indexOf(serit[0]) < k.indexOf(egri[0]));
  // saatlik düğüm noktaları: yalnız üreten saatlerde
  const noktalar = yaylar(k, 2.5), ureten = Array.from({ length: 15 }, (_, b) => b).filter((b) => pts[b * 4].kgup >= 0.5);
  assert.equal(noktalar.length, ureten.length * 2);
  noktalar.forEach((x, i) => {
    assert.deepEqual([x.is, x.renk], i % 2 === 0 ? ["fill", pal.bg] : ["stroke", pal.blue]);
    if (i % 2 === 1) assert.equal(x.kalinlik, 1.5);
    const d = dugumler[ureten[Math.floor(i / 2)] + 1];
    assert.ok(yakin(x.yol[0][1] as number, d.x) && yakin(x.yol[0][2] as number, d.y));
  });
  // dikey duvar ve dikdörtgen kutu yok; programda kehribar, yeşil ve gül yok
  for (const x of k.filter((y) => y.kirpma)) {
    assert.ok(!x.yol.some((p, i) => i > 0 && p[0] === "L" && x.yol[i - 1][0] === "L" && p[1] === x.yol[i - 1][1] && p[2] !== x.yol[i - 1][2] && x.is === "stroke"), "dikey çizgi");
    assert.ok(![pal.amber, pal.amberStroke, pal.surplusFill, pal.deficitFill, pal.clearSkyStroke].includes(x.renk as never));
  }
  assert.equal(k.filter((x) => x.kirpma && x.is === "fillRect").length, 0);
});

test("EAK tavanı: kesikli çizgi ve rozet sabit katmandadır; rozet hiçbir genişlikte kırpılmaz", () => {
  assert.equal(eakRozeti(), "EAK %96");
  for (const w of [224, 250, 280, 315, 343, 422, 496, 519, 520, 760, 1100]) {
    const b = { w, h: 264 }, o = olcek("kgup", b), k = kare("kgup", {}, b), yEak = Math.round(o.yOf(EAK_VAL)) + 0.5;
    const cizgi = k.find((x) => x.is === "stroke" && x.kesik.join() === "4,4")!;
    assert.deepEqual([cizgi.renk, cizgi.kalinlik, cizgi.kirpma], [pal.eakStroke, 1, null], "çizim başlamadan da görünür");
    assert.deepEqual(cizgi.yol, [["M", o.pad.left, yEak], ["L", o.pad.left + o.plotW, yEak]]);
    const rozet = k.find((x) => x.is === "fill" && x.renk === pal.eakBadgeBg)!;
    const xs = rozet.yol.filter((p) => p[0] !== "Z").map((p) => p[p.length - 2] as number), ys = rozet.yol.filter((p) => p[0] !== "Z").map((p) => p[p.length - 1] as number);
    assert.equal(Math.max(...xs) - Math.min(...xs), 58);
    assert.equal(Math.max(...ys) - Math.min(...ys), 20);
    assert.ok(Math.min(...xs) > o.pad.left + o.plotW, `${w}: rozet çizim alanının sağında`);
    assert.ok(Math.max(...xs) <= w - 2, `${w}: rozet tuvalin içinde (sağ kenar ${Math.max(...xs)})`);
    const yazi = k.find((x) => x.yazi === "EAK %96")!;
    assert.deepEqual([yazi.renk, yazi.font, yazi.hiza, yazi.kirpma], [pal.eakBadgeText, FONT_HAP, "center/middle", null]);
    assert.ok(yazi.a[0] - 45.6 / 2 >= Math.min(...xs) && yazi.a[0] + 45.6 / 2 <= Math.max(...xs), "yazı rozetin içinde");
    assert.ok(Math.min(...ys) >= 0);
  }
  assert.equal(kare("flow3d").filter((x) => x.kesik.join() === "4,4").length, 0);
  assert.equal(kare("actual").filter((x) => x.kesik.join() === "4,4").length, 0);
});

test("program ve gerçekleşen: kehribar alan + çizgi, fazla / eksik dolguları, duvarsız 2,2 px yuvarlak uçlu saat platoları", () => {
  const k = kare("actual", SON.actual), o = olcek("actual"), pts = DATASETS.actual.points;
  assert.equal(k.filter((x) => x.kesik.join() === "2,4" && x.renk === pal.clearSkyStroke && x.kalinlik === 1.1).length, 1);
  assert.equal(cizgiler(k, pal.amberStroke, 1.35)[0].yol.length, 61);
  // sapma dolguları: her çeyrek aralığında, farkın işaretine göre
  const beklenen: string[] = [];
  for (let i = 0; i < 60; i++) { const f = ((pts[i].actual! + pts[i + 1].actual!) - (pts[i].kgup + pts[i + 1].kgup)) * 0.5; if (Math.abs(f) >= 0.25) beklenen.push(f > 0 ? pal.surplusFill : pal.deficitFill); }
  const dolgular = k.filter((x) => x.renk === pal.surplusFill || x.renk === pal.deficitFill);
  assert.deepEqual(dolgular.map((x) => x.renk), beklenen);
  assert.ok(beklenen.includes(pal.surplusFill) && beklenen.includes(pal.deficitFill));
  for (const x of dolgular) assert.deepEqual([x.is, x.yol.length], ["fill", 5], "dört köşeli kapalı bölge");
  // platolar: on beş yatay çizgi, uçları komşu saate bir piksel mesafede (dikey duvar yok)
  const platolar = cizgiler(k, pal.blue, 2.2);
  assert.equal(platolar.length, 15);
  platolar.forEach((x, b) => {
    const y = Math.round(o.yOf(pts[b * 4].kgup)) + 0.5;
    assert.deepEqual(x.yol.map((p) => [p[0], Number((p[1] as number).toFixed(6)), p[2]]), [["M", Number((o.xOf(b * 4) + 1).toFixed(6)), y], ["L", Number((o.xOf(b * 4 + 4) - 1).toFixed(6)), y]]);
    assert.equal(x.uc, "round");
  });
  assert.equal(k.filter((x) => x.yol.some((p) => p[0] === "C")).length, 0, "bu görünümde program eğri değil platodur");
  assert.ok(k.indexOf(dolgular[0]) > k.indexOf(cizgiler(k, pal.amberStroke, 1.35)[0]) && k.indexOf(platolar[0]) > k.indexOf(dolgular[dolgular.length - 1]), "sıra: gerçekleşen → sapma → plato");
});

test("öncü nokta: nefes alan dış hale (11–14,5 px, %15), orta hale (7,5 px, %28), 4,6 px çekirdek; bir piksellik ışık huzmesi", () => {
  const o = olcek("flow3d"), pts = DATASETS.flow3d.points;
  for (const [faz, dis] of [[-Math.PI / 2, 11], [Math.PI / 2, 14.5], [0, 12.75]] as const) {
    const k = kare("flow3d", { autoCursorPos: 60.5, activeIndex: 61, pulsePhase: faz });
    const hale = k.find((x) => x.is === "fill" && x.renk === "rgba(245, 158, 11, 0.15)")!;
    assert.ok(yakin(hale.yol[0][3] as number, dis), `faz ${faz}: ${hale.yol[0][3]}`);
    const orta = k.find((x) => x.is === "fill" && x.renk === "rgba(245, 158, 11, 0.28)")!;
    assert.equal(orta.yol[0][3], 7.5);
    const cekirdek = yaylar(k, 4.6);
    assert.deepEqual(cekirdek.map((x) => [x.is, x.renk]), [["fill", pal.bg], ["stroke", pal.amber]]);
    assert.equal(cekirdek[1].kalinlik, 2.4);
    // nokta iki örnek arasında pürüzsüz ara değerdedir (çizginin tam üstünde)
    const y = o.yOf((pts[60].actual! + pts[61].actual!) / 2);
    for (const x of [hale, orta, ...cekirdek]) { assert.ok(yakin(x.yol[0][1] as number, o.xOf(60.5)) && yakin(x.yol[0][2] as number, y)); assert.equal(x.kirpma, null); }
  }
  // huzme: üstte ve altta sönük, ortada parlak; piksel ızgarasında
  const k = kare("flow3d", { autoCursorPos: 60.5, activeIndex: 61 });
  const huzme = k.find((x) => x.is === "stroke" && x.gradyan && x.yol.length === 2)!;
  assert.deepEqual(huzme.gradyan!.duraklar, [[0, "rgba(148, 163, 184, 0.08)"], [0.5, pal.crosshair], [1, "rgba(148, 163, 184, 0.14)"]]);
  assert.deepEqual([huzme.kalinlik, huzme.yol], [1, [["M", Math.round(o.xOf(60.5)) + 0.5, o.pad.top], ["L", Math.round(o.xOf(60.5)) + 0.5, o.pad.top + o.plotH]]]);
  // «Şimdi»den sonra nokta maviye döner
  const ileri = kare("flow3d", { autoCursorPos: 200, activeIndex: 200 });
  assert.deepEqual(yaylar(ileri, 4.6).map((x) => x.renk), [pal.bg, pal.blue]);
  assert.ok(ileri.some((x) => x.renk === "rgba(56, 189, 248, 0.15)") && !ileri.some((x) => x.renk === "rgba(245, 158, 11, 0.15)"));
  assert.ok(yakin(yaylar(ileri, 4.6)[0].yol[0][2] as number, o.yOf(pts[200].forecast)));
  // programda nokta pürüzsüz eğrinin TAM üstünde; uzlaştırma gününde çift nokta (mavi program + kehribar gerçekleşen)
  const op = olcek("kgup"), pp = DATASETS.kgup.points;
  const dugumler = [{ x: op.xOf(0), y: op.yOf(pp[0].kgup) }, ...Array.from({ length: 15 }, (_, b) => ({ x: op.xOf(b * 4 + 2), y: op.yOf(pp[b * 4].kgup) })), { x: op.xOf(60), y: op.yOf(pp[56].kgup) }];
  for (const pos of [0, 3.37, 7.5, 11.82, 14]) {
    const c = yaylar(kare("kgup", { kgupPos: pos, kgupHourIdx: Math.round(pos) }), 4.6)[1], x = op.xOf(Math.min(60, pos * 4 + 2));
    assert.deepEqual([c.renk, c.kalinlik], [pal.blue, 2.4]);
    assert.ok(yakin(c.yol[0][1] as number, x) && yakin(c.yol[0][2] as number, evalMonotoneY(dugumler, x)), `konum ${pos}: nokta eğrinin üstünde`);
  }
  const oa = olcek("actual"), pa = DATASETS.actual.points, cift = yaylar(kare("actual", { autoCursorPos: 30, activeIndex: 30 }), 4.6);
  assert.deepEqual(cift.map((x) => [x.is, x.renk]), [["fill", pal.bg], ["stroke", pal.blue], ["fill", pal.bg], ["stroke", pal.amber]]);
  assert.ok(yakin(cift[1].yol[0][2] as number, oa.yOf(pa[30].kgup)) && yakin(cift[3].yol[0][2] as number, oa.yOf(pa[30].actual!)));
});

test("X ekseni: etkin zaman hapı çizim alanının içinde kalır; yaklaştığı sabit etiket VE çentiği gizlenir (üst üste binme yok)", () => {
  for (const w of [224, 250, 280, 315, 343, 422, 496, 760, 1100]) {
    for (const mode of ["flow3d", "kgup", "actual"] as const) {
      const b = { w, h: 264 }, o = olcek(mode, b), adet = mode === "kgup" ? 15 : o.n;
      for (let adim = 0; adim < adet; adim += mode === "flow3d" ? 7 : 1) {
        const ayar = mode === "kgup" ? { kgupPos: adim, kgupHourIdx: adim } : { autoCursorPos: adim, activeIndex: adim };
        const k = kare(mode, ayar, b), p = activePoint(DATASETS[mode], { ...createState(mode, false), ...ayar });
        const hapYazi = k.filter((x) => x.is === "fillText" && x.renk === pal.pillText);
        assert.equal(hapYazi.length, 1);
        const yazi = hapYazi[0], beklenen = mode === "flow3d" ? `${p.dayName} ${p.timeLabel}` : mode === "kgup" ? p.hourLabel : p.timeLabel;
        assert.equal(yazi.yazi, beklenen);
        if (mode === "kgup") assert.match(yazi.yazi!, /^\d\d:00$/, "program hapında çeyrek saat yok");
        assert.deepEqual([yazi.font, yazi.hiza], [FONT_HAP, "center/middle"]);
        const hapW = Math.max(44, Math.ceil(beklenen.length * 6.5) + 14), sol = yazi.a[0] - hapW / 2, sag = yazi.a[0] + hapW / 2;
        assert.ok(sol >= o.pad.left - 1e-6 && sag <= o.pad.left + o.plotW + 1e-6, `${mode} ${w} adım ${adim}: hap çizim alanının içinde [${sol}, ${sag}]`);
        assert.equal(yazi.a[1], o.pad.top + o.plotH + 6 + 10 + 0.5);
        assert.ok(o.pad.top + o.plotH + 6 + 20 <= b.h, "hap tuvalin altından taşmaz");
        const zemin = k[k.indexOf(yazi) - 1];
        assert.deepEqual([zemin.is, zemin.renk], ["fill", pal.pillBg]);
        // sabit etiketler: hapla çakışan gizlenir, kalanlar hapa değmez
        const etiketler = k.filter((x) => x.is === "fillText" && x.hiza === "center/top");
        for (const e of etiketler) {
          assert.deepEqual([e.renk, e.font, e.a[1]], [pal.axisText, FONT_EKSEN, o.pad.top + o.plotH + 10]);
          const yari = e.yazi!.length * 6.5 / 2;
          assert.ok(e.a[0] + yari < sol - 2 || e.a[0] - yari > sag + 2, `${mode} ${w} adım ${adim}: «${e.yazi}» hapla çakışıyor`);
        }
        const centikler = k.filter((x) => x.is === "stroke" && x.renk === pal.axisBase && x.yol.length === 2 && x.yol[0][1] === x.yol[1][1]);
        if (mode === "flow3d") { assert.equal(centikler.length, 0); assert.ok(etiketler.every((e) => ["Dün", "Bugün", "Yarın"].includes(e.yazi!))); }
        else {
          assert.equal(centikler.length, etiketler.length, "gizlenen etiketin çentiği de gizlenir");
          centikler.forEach((c, i) => { assert.equal(c.yol[0][1], Math.round(etiketler[i].a[0]) + 0.5); assert.deepEqual([c.yol[0][2], c.yol[1][2]], [o.pad.top + o.plotH, o.pad.top + o.plotH + 4]); });
          assert.ok(etiketler.every((e) => ["06:00", "09:00", "12:00", "15:00", "18:00"].includes(e.yazi!)));
        }
      }
    }
  }
  // etkin saat sabit etiketin tam üstündeyken o etiket ve çentiği yok, öteki dördü yerinde
  const k = kare("actual", { autoCursorPos: 28, activeIndex: 28 });
  assert.deepEqual(k.filter((x) => x.is === "fillText" && x.hiza === "center/top").map((x) => x.yazi), ["06:00", "09:00", "15:00", "18:00"]);
  assert.equal(k.find((x) => x.renk === pal.pillText)!.yazi, "12:00");
  // programda etiket saat bloğunun ortasındadır (düğüm noktasının altında)
  const op = olcek("kgup"), kp = kare("kgup", { kgupPos: 0, kgupHourIdx: 0 });
  assert.ok(yakin(kp.find((x) => x.yazi === "12:00")!.a[0], op.xOf(7 * 4 + 2)));
});

test("seri vurgusu ve sönme: yalnız seçilen seri tam, ötekiler %16; sönerken veri katmanı açıklığı izler, tamamen sönünce çizilmez", () => {
  const k = kare("flow3d", { ...SON.flow3d, isolatedLayer: "forecast" });
  assert.equal(cizgiler(k, pal.blue, 2.1)[0].alfa, 1);
  for (const x of [cizgiler(k, pal.amberStroke, 1.35)[0], k.find((y) => y.renk === pal.blueBand)!, k.find((y) => y.kesik.join() === "2,4")!]) assert.ok(yakin(x.alfa, DIM_ALPHA));
  const p = kare("kgup", { ...SON.kgup, isolatedLayer: "eak" });
  assert.equal(p.find((x) => x.kesik.join() === "4,4")!.alfa, 1);
  assert.ok(yakin(cizgiler(p, pal.blue, 2.4)[0].alfa, DIM_ALPHA) && yakin(p.find((x) => x.renk === pal.blueBand)!.alfa, DIM_ALPHA));
  assert.ok(yakin(kare("kgup", { ...SON.kgup, isolatedLayer: "kgup" }).find((x) => x.kesik.join() === "4,4")!.alfa, DIM_ALPHA));
  const a = kare("actual", { ...SON.actual, isolatedLayer: "diff" });
  assert.equal(a.find((x) => x.renk === pal.surplusFill)!.alfa, 1);
  assert.ok(yakin(cizgiler(a, pal.blue, 2.2)[0].alfa, DIM_ALPHA));
  // sönme
  const yari = kare("flow3d", { ...SON.flow3d, phase: "fadeout", fadeAlpha: 0.5 });
  for (const x of yari.filter((y) => y.kirpma)) assert.equal(x.alfa, 0.5);
  const hapZemini = (kk: Kayit[]) => kk[kk.findIndex((x) => x.is === "fillText" && x.renk === pal.pillText) - 1];
  assert.equal(hapZemini(yari).alfa, 0.5);
  assert.equal(yari.find((x) => x.yazi === "0")!.alfa, 1, "ızgara ve eksen sönmez");
  const bitti = kare("flow3d", { ...SON.flow3d, phase: "fadeout", fadeAlpha: 0 });
  assert.equal(bitti.filter((x) => x.kirpma).length, 0);
  assert.ok(!yazilar(bitti).includes("Şimdi"));
  assert.equal(hapZemini(bitti).alfa, 0.25, "zaman hapı en az dörtte bir açıklıkta kalır");
  assert.deepEqual(yazilar(bitti).slice(0, 5), ["0", "25", "50", "75", "%100"]);
});

test("saat senkronu: etkin adım ne olursa olsun üst başlık, tablonun vurgulu satırı ve tuvaldeki zaman hapı AYNI saati okur; tabloda yinelenen saat yok", () => {
  const hap = (k: Kayit[]) => k.find((x) => x.is === "fillText" && x.renk === pal.pillText)!.yazi!;
  const duz = (t: string) => t.replace(" · ", " ");
  for (const model of [tahminModeli(), programModeli(), sapmaModeli()]) {
    const mode = model.veri.mode, n = model.veri.points.length;
    for (let i = 0; i < model.adet; i++) {
      const st = { ...createState(mode, false), ...(mode === "kgup" ? { kgupHourIdx: i, kgupPos: i } : { activeIndex: i, autoCursorPos: i }) } as State;
      const adim = activeStep(st, n), baslik = duz(model.okuma(adim).etiket);
      const { c, kayitlar } = baglam();
      renderFrame(c, model.veri, st, B.w, B.h, false);
      // akışta hap günü de yazar («Yarın 17:30»); programda ve uzlaştırma gününde yalnız saati («17:30»): başlık onunla biter
      assert.equal(mode === "flow3d" ? baslik : baslik.split(" ")[1], hap(kayitlar), `${mode} adım ${i}: başlık «${baslik}»`);
      assert.equal(duz(activePoint(model.veri, st).fullLabel), baslik, "tuvalin etkin noktası şeridin adımıyla aynı");
      assert.equal(ciz(model, { adim }).match(/<p class="vt-tel__zaman"><b>([^<]+)<\/b>/)![1], model.okuma(adim).etiket);
    }
  }
  // 1. ürün kartının tablosu: üç satır, tam biri vurgulu ve o satır başlıkla aynı saat; hiçbir adımda aynı saat iki kez yazılmaz
  const m = tahminModeli();
  for (let adim = 0; adim < m.adet; adim++) {
    const satirlar = [...renderToStaticMarkup(createElement(OzetTablosu, { model: m, aktif: adim })).matchAll(/<tr(?: class="(vt-seri__etkin)")?><th scope="row">([^<]+)<\/th>/g)].map((x) => [x[1], x[2]]);
    assert.equal(satirlar.length, 3);
    assert.equal(new Set(satirlar.map((x) => x[1])).size, 3, `adım ${adim}: ${satirlar.map((x) => x[1]).join(" | ")}`);
    assert.deepEqual(satirlar.filter((x) => x[0]).map((x) => x[1]), [m.okuma(adim).etiket], `adım ${adim}: vurgulu satır = başlık`);
  }
  assert.deepEqual([...renderToStaticMarkup(createElement(OzetTablosu, { model: m, aktif: 288 })).matchAll(/<th scope="row">([^<]+)<\/th>/g)].map((x) => x[1]), ["Yarın · 23:30", "Yarın · 23:45", "Yarın · 24:00"]);
  // tek kaynak: tuvalin etkin noktası şeridin adımından türetilir; kare döngüsünde React şeridi tuvalle AYNI karede işler
  assert.match(oku("grafikler/cizim.ts"), /return data\.points\[activeStep\(state, data\.points\.length\) \* \(data\.mode === "kgup" \? 4 : 1\)\];/);
  const kanca = oku("grafikler/useCanliOynatma.ts");
  assert.match(kanca, /import \{ flushSync \} from "react-dom";/);
  assert.match(kanca, /if \(hemen\) flushSync\(yaz\); else yaz\(\);/);
  assert.match(kanca, /if \(!\(bitti && guncel\.current\.dongu\?\.\(\)\)\) boya\(true\);/, "kare döngüsü: tuval ve şerit aynı karede");
  assert.match(kanca, /const sonra = \(\) => \{ if \(s\.kare === null\) boya\(true\); \};/, "kullanıcı olayı: aynı karede");
  assert.equal(kanca.split("flushSync(").length - 1, 1);
});
test("hero konsolu: üç sekme (sekme listesi), ilk kare birinci sekmenin dolu şeridi ve tuvali; temsili veri notu", () => {
  const html = renderToStaticMarkup(createElement(HeroKonsol));
  assert.match(html, /^<figure class="vt-konsol"><div class="vt-konsol__ust"><div class="vt-sekmeler" role="tablist" aria-label="Örnek santral görünümleri">/);
  // üst çubuk TEK satır: solda üç sekme, sağda etiket ve Duraklat / Oynat; şeritte ikinci bir başlık satırı yok
  assert.match(html, /<\/button><\/div><div class="vt-konsol__denetim"><span class="vt-tel__cip">Örnek santral görünümü<\/span><button type="button" class="vt-oynat" aria-label="Akışı duraklat">.*?<\/button><\/div><\/div><div class="vt-konsol__pano"/);
  assert.match(html, /<div class="vt-tuval"><div class="vt-tel vt-tel--yalin"><p class="vt-tel__zaman">/);
  assert.equal(say(html, "vt-oynat__ad"), 1);
  const sekmeler = [...html.matchAll(/<button type="button" role="tab" id="(vt-sekme-\w+)" class="vt-sekme" aria-selected="(true|false)" aria-controls="vt-konsol-pano" tabindex="(-?\d)"><span class="vt-sekme__uzun">([^<]+)<\/span><span class="vt-sekme__kisa">([^<]+)<\/span><\/button>/g)].map((m) => m.slice(1));
  assert.deepEqual(sekmeler, [
    ["vt-sekme-tahmin", "true", "0", "Saatlik tahmin", "Tahmin"],
    ["vt-sekme-program", "false", "-1", "Üretim programı (KGÜP)", "KGÜP"],
    ["vt-sekme-sapma", "false", "-1", "Program ve gerçekleşen", "Sapma"],
  ]);
  assert.match(html, /<div class="vt-konsol__pano" role="tabpanel" id="vt-konsol-pano" aria-labelledby="vt-sekme-tahmin">/);
  assert.match(html, /<b>Bugün · 13:30<\/b><span class="vt-tel__rozet vt-tel__rozet--gercek">Gerçekleşen<\/span>/, "sunucu karesinde şerit «Şimdi»nin değerleriyle dolu");
  assert.match(html, /<button type="button" class="vt-oynat" aria-label="Akışı duraklat">.*<span class="vt-oynat__ad">Duraklat<\/span><\/button>/, "ilk karede (kabukta) Duraklat düğmesi yerinde: sonradan belirmez");
  assert.equal(say(html, '<canvas class="vt-cizim__tuval" aria-hidden="true"></canvas>'), 1);
  assert.equal(say(html, ORNEK), 1);
  assert.match(html, new RegExp(`<figcaption class="vt-konsol__not">Saatlik değerler, kurulu güce oran\\. ${TEMSILI_NOT.replace(".", "\\.")}</figcaption></figure>$`));
  assert.equal(TEMSILI_NOT, "Temsili gündür; gerçek santral verisi değildir.");
  assert.equal(PENCERE_NOTU, "20:00–05:00 arası program sıfırdır.");
  // sekme mantığı: tıklama sabitler, klavye okları sekme değiştirir, tur sonu kuralı tek kaynaktan
  const kod = oku("grafikler/HeroKonsol.tsx");
  assert.match(kod, /onClick=\{\(\) => sec\(i, true\)\}/);
  assert.match(kod, /if \(kullanici\) durumu\.current\.sabitlendi = true;/);
  assert.match(kod, /const \[secili, setSecili\] = useState\(0\);/, "konsol her açılışta birinci sekmeyle (Saatlik tahmin) başlar");
  assert.match(kod, /const model = SEKMELER\[secili\]\.model\(\);/);
  assert.match(kod, /sonrakiSekme\(durumu\.current\.secili, SEKMELER\.length, durumu\.current\.sabitlendi\)/);
  assert.match(kod, /return yeni !== null;/, "sekme dönüyorsa eski görünüm bir kare daha çizilmez");
  assert.match(kod, /e\.key === "ArrowRight" \? \(secili \+ 1\) % n : e\.key === "ArrowLeft" \? \(secili \+ n - 1\) % n : e\.key === "Home" \? 0 : e\.key === "End" \? n - 1 : -1/);
  assert.match(kod, /<figure className="vt-konsol" onFocusCapture=\{klavyeOdagi\} onClickCapture=/);
  assert.match(kod, /<div className="vt-konsol__denetim"><Denetim durum=\{canli\.durum\} canli=\{canli\} \/><\/div>/);
  assert.match(kod, /<Tuval model=\{model\} canli=\{canli\} yalin \/>/);
  assert.match(kod, /if \(e\.target\.matches\(":focus-visible"\)\) durumu\.current\.sabitlendi = true;/, "klavye odağı konsoldayken sekme kendiliğinden dönmez");
  assert.match(kod, /\{model\.tur === "program" && ` \$\{PENCERE_NOTU\}`\}/, "pencere notu program sekmesinde");
  // üç sekmede tuval yüksekliği aynı: görünüme özel yükseklik kuralı yok
  const css = oku("vitrin.css").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.deepEqual([...css.matchAll(/\.vt-cizim__alan(--\w+)? \{[^}]*height: (\d+)px/g)].map((m) => [m[1], m[2]]), [[undefined, "300"], [undefined, "264"]], "tek yükseklik (masaüstü 300, dar ekran 264); sekmeye göre değişmez");
  assert.doesNotMatch(css, /\.vt-cizim__alan--(tahmin|program|sapma)/);
});

test("ürün panoları: her panoda «Örnek santral görünümü» ve temsili veri notu; tablo ve kalem kartları ortak veriyle tutarlı", () => {
  const tahmin = renderToStaticMarkup(createElement(TahminGorsel)), program = renderToStaticMarkup(createElement(ProgramGorsel));
  const sapma = renderToStaticMarkup(createElement(SapmaGorsel)), rapor = renderToStaticMarkup(createElement(RaporGorsel));
  for (const [ad, html] of [["tahmin", tahmin], ["program", program], ["sapma", sapma]] as const) {
    assert.match(html, /^<figure class="vt-pano"><div class="vt-pano__ust"><p class="vt-pano__ad">/, ad);
    assert.equal(say(html, ORNEK), 1, `${ad}: etiket bir kez`);
    assert.match(html, /<figcaption class="vt-pano__not">Temsili gündür; gerçek santral verisi değildir\.[^<]*<\/figcaption><\/figure>$/, ad);
    assert.equal(say(html, 'class="vt-tuval"'), 1, ad);
    assert.equal(say(html, "<canvas"), 1, ad);
    assert.doesNotMatch(html, / style="|NaN|undefined|\bP(10|50|90)\b/, ad);
  }
  assert.match(program, /<figcaption class="vt-pano__not">Temsili gündür; gerçek santral verisi değildir\. 20:00–05:00 arası program sıfırdır\.<\/figcaption>/);
  assert.equal(say(rapor, ORNEK), 1);
  assert.equal(say(rapor, "vt-tuval"), 0, "dönem raporu panosu açık kalır");
  // başlıklar ve alt satır: tarih yok (temsili gün), birim yazılı
  assert.match(tahmin, /<p class="vt-pano__ad">Saatlik tahmin ve aralık<\/p><p class="vt-pano__alt">Üç günlük örnek · ürün saatlik çalışır · kurulu güce oran, %<\/p>/);
  assert.match(program, /<p class="vt-pano__ad">Üretim programı \(KGÜP\)<\/p><p class="vt-pano__alt">Yarın · saatlik · kurulu güce oran, %<\/p>/);
  assert.match(sapma, /<p class="vt-pano__ad">Program ve gerçekleşen<\/p><p class="vt-pano__alt">Dün · temsili gün · kurulu güce oran, %<\/p>/);
  for (const html of [tahmin, program, sapma, rapor]) assert.doesNotMatch(metin(html), /\b20\d\d\b|\d\d\.\d\d\.\d{4}/, "tarihli ölçüm izlenimi yok");
  // özet tablosu: etkin adımın çevresindeki üç çeyrek, grafikle aynı veriden; etkin satır vurgulu
  const d = DATASETS.flow3d.points;
  const satirlar = [...tahmin.matchAll(/<tr(?: class="(vt-seri__etkin)")?><th scope="row">([^<]+)<\/th><td>([^<]+)<\/td><td class="vt-seri__ana">([^<]+)<\/td><td>([^<]+)<\/td><\/tr>/g)].map((x) => x.slice(1));
  assert.deepEqual(satirlar, [-1, 0, 1].map((k) => [k === 0 ? "vt-seri__etkin" : undefined, ["Bugün · 13:15", "Bugün · 13:30", "Bugün · 13:45"][k + 1], yuzde1(d[NOW_IDX_3D + k].p10), yuzde1(d[NOW_IDX_3D + k].forecast), yuzde1(d[NOW_IDX_3D + k].p90)]));
  assert.match(tahmin, /<th scope="col">Kötümser<\/th><th scope="col">Tahmin<\/th><th scope="col">İyimser<\/th>/);
  // program panosu: dosya kartları korunur
  assert.match(program, /<b>KGÜP dosyası<\/b>TPYS(?:'|&#x27;)nin saatlik CSV düzeninde</);
  assert.match(program, /<b>EAK dosyası<\/b>verilebilecek en yüksek güç, CSV/);
  // uzlaştırma panosu: açılış anında (Dün 12:00) şeridin yönü ile kalem kartlarının vurgusu aynı veriden
  const s = sapmaModeli(), yon = s.yon(s.odak);
  assert.equal(say(sapma, 'class="vt-kalem vt-kalem--etkin"'), yon === "esit" ? 0 : 2);
  assert.match(sapma, /<b>Dün · 12:00<\/b>/);
  assert.match(sapma, new RegExp(`<dd class="vt-olcum__deger--${yon}">`), "şerit değeri ve kart vurgusu aynı anın aynı yönünü gösterir");
  assert.doesNotMatch(/\.vt-kalem \{[^}]*\}/.exec(oku("vitrin.css"))![0], /transition/);
  assert.match(sapma, /<dt>EDT<\/dt><dd>Enerji dengesizlik tutarı<span>satılan ile üretilen arasındaki farktan doğar</);
  assert.match(sapma, /<dt>KÜPST<\/dt><dd>KGÜP sapma tutarı<span>sapmanın izin verilen payı aşan kısmından doğar</);
  assert.doesNotMatch(metin(sapma), /TL|₺/, "tutar gösterilmez");
  // dönem raporu şeridi: on üç saatlik çubuk, yükseklik sınıfı veriden
  assert.equal(say(rapor, 'class="vt-serit__cubuk vt-h--'), 13);
  // sayfada aynı görünüm iki kez çizilir (hero + pano): kimlikler çakışmaz
  const hepsi = renderToStaticMarkup(createElement(HeroKonsol)) + tahmin + program + sapma + rapor;
  const kimlikler = [...hepsi.matchAll(/ id="([^"]+)"/g)].map((x) => x[1]);
  assert.equal(new Set(kimlikler).size, kimlikler.length, "yinelenen kimlik");
});

test("kanca sözleşmesi: HiDPI tuval, saf requestAnimationFrame döngüsü, React yalnız değer değişince; dış grafik kütüphanesi ve SVG çizimi yok", () => {
  const kanca = oku("grafikler/useCanliOynatma.ts");
  assert.match(kanca, /new IntersectionObserver\(/);
  assert.match(kanca, /new ResizeObserver\(\(\) => \{ sabit\.olc\(\); sabit\.boya\(\); \}\)/, "boyut değişince yeniden ölçülür ve çizilir");
  assert.match(kanca, /matchMedia\("\(prefers-reduced-motion: reduce\)"\)/);
  assert.match(kanca, /s\.kare = requestAnimationFrame\(kare\);/);
  assert.match(kanca, /cancelAnimationFrame\(s\.kare\);/);
  assert.equal(kanca.split("requestAnimationFrame(").length - 1, 1, "tek kare kaynağı");
  assert.doesNotMatch(kanca, /setInterval|setTimeout/, "ikinci bir zamanlayıcı yok");
  // döngü yalnız ekrandayken ve hareket serbestken akar
  assert.match(kanca, /const calisiyor = \(\) => s\.gorunur && !s\.azalt;/);
  assert.match(kanca, /if \(s\.kare === null && calisiyor\(\) && s\.state\) s\.kare = requestAnimationFrame\(kare\);/);
  // her karede: durum ilerler, tuvalin tamamı yeniden çizilir
  assert.match(kanca, /const bitti = advance\(st, ts, guncel\.current\.model\.veri\.points\.length, s\.azalt\);\s*if \(!\(bitti && guncel\.current\.dongu\?\.\(\)\)\) boya\(true\);\s*planla\(\);/);
  assert.match(kanca, /renderFrame\(c, guncel\.current\.model\.veri, st, s\.cssW, s\.cssH, s\.azalt\);/);
  // cihaz piksel oranı: tuvalin arabelleği CSS boyutu × oran (en çok 3), bağlam aynı oranla ölçeklenir
  assert.match(kanca, /dpr = Math\.min\(window\.devicePixelRatio \|\| 1, 3\)/);
  assert.match(kanca, /s\.cssW = Math\.max\(160, Math\.floor\(kutu\.width\)\); s\.cssH = Math\.max\(160, Math\.floor\(kutu\.height\)\);/, "tuval kabının gerçek ölçüsünde: dar telefonda sıkışmaz");
  assert.match(kanca, /const w = Math\.floor\(s\.cssW \* dpr\), h = Math\.floor\(s\.cssH \* dpr\);/);
  assert.match(kanca, /c\.setTransform\(dpr, 0, 0, dpr, 0, 0\);/);
  // React durumu yalnız zaman damgası ya da değer GERÇEKTEN değişince
  assert.match(kanca, /const sig = `\$\{st\.mode\}:\$\{p\.fullLabel\}:\$\{p\.actual\}:\$\{p\.forecast\}:\$\{p\.kgup\}:\$\{st\.isPlaying\}:\$\{s\.azalt\}:\$\{st\.isolatedLayer\}:\$\{gizli\.join\(\)\}`;\s*if \(sig === s\.lastKpiSig\) return;\s*s\.lastKpiSig = sig;\s*const yaz = \(\) => setKayit\(/);
  assert.equal(kanca.split("setKayit(").length - 1, 1, "durum tek yerden güncellenir");
  assert.match(kanca, /document\.fonts\?\.ready\.then\(/, "yazı tipi gelince etiketler onunla yeniden çizilir");
  assert.match(kanca, /window\.addEventListener\("beforeprint", baski\);/);
  assert.match(kanca, /window\.removeEventListener\("beforeprint", baski\);/);
  assert.match(kanca, /gozlemci\?\.disconnect\(\);\s*boyut\?\.disconnect\(\);\s*sabit\.durdur\(\);/, "bileşen kalkınca gözlemciler ve kare bırakılır");
  assert.match(kanca, /return Math\.max\(0, Math\.min\(1, \(e\.clientX - kutu\.left - pad\.left\) \/ \(s\.cssW - pad\.left - pad\.right\)\)\);/, "imleç → konum: çizim alanıyla aynı dönüşüm");
  assert.match(kanca, /onPointerLeave: \(e: PointerEvent<HTMLDivElement>\) => \{ if \(e\.pointerType === "mouse"\) birak\(\); \}/);
  for (const olay of ["onPointerDown", "onPointerMove", "onPointerUp", "onPointerCancel", "onPointerLeave", "onFocus", "onBlur", "onKeyDown"]) assert.ok(kanca.includes(`${olay}:`), olay);
  assert.match(kanca, /if \(!s\.state \|\| !handleKey\(s\.state, e\.key, guncel\.current\.model\.veri\.points\.length\)\) return;\s*e\.preventDefault\(\);/, "yalnız işlenen tuş sayfadan alınır");
  assert.match(kanca, /const birak = \(\) => \{ if \(s\.state\) \{ handleLeave\(s\.state, !calisiyor\(\)\); sonra\(\); \} \};/);
  const dosyalar = ["cizim.ts", "Tuval.tsx", "HeroKonsol.tsx", "gorunum.ts", "olcek.ts", "oynatma.ts", "temsiliVeri.ts", "bicim.ts", "useCanliOynatma.ts"];
  for (const ad of dosyalar) {
    const kod = oku(`grafikler/${ad}`);
    for (const m of kod.matchAll(/from "([^"]+)"/g)) assert.ok(m[1] === "react" || m[1].startsWith("./") || (ad === "useCanliOynatma.ts" && m[1] === "react-dom"), `${ad}: dış bağımlılık ${m[1]}`);
    assert.doesNotMatch(kod, /echarts|highcharts|chart\.js|recharts|d3-|from "d3/, ad);
    if (ad !== "Tuval.tsx") assert.doesNotMatch(kod, /<svg|<path|<polyline|<rect |viewBox/, `${ad}: SVG çizimi yok`);
  }
  // çizici saf: tarayıcı nesnesi ve React yok; referanstaki işlev ve değişken adları korunur
  const cizim = oku("grafikler/cizim.ts");
  assert.doesNotMatch(cizim, /\bwindow\b|\bdocument\b|from "react"|requestAnimationFrame/);
  for (const ad of ["export function renderFrame(", "const drawLeadingDot = (", "const sampleContinuousY = (", "const beamGrad = ", "kgupSmoothNodes", "const layerAlpha = ("]) assert.ok(cizim.includes(ad), ad);
  assert.throws(() => oku("grafikler/Cizimler.tsx"), /ENOENT/);
  assert.equal(say(oku("grafikler/Tuval.tsx"), "<canvas className="), 1, "tek <canvas> öğesi, tek dosyada");
});
