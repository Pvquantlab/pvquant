// Canlı grafik bileşenleri (grafikler/*.tsx) ve tuval çizicisi (grafikler/cizim.ts): GERÇEK bileşenler Node'da çizilir
// (tarayıcı ve jsdom yok); tuval çizimi, çağrıları kaydeden sahte bir 2B bağlamla sınanır: hangi çizgi, hangi renk,
// hangi kalınlık, hangi sırayla. Grafik ilk karesinden doludur; imleç katmanı ayrıdır.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { Tuval, ORNEK, TEMSILI_NOT, PENCERE_NOTU } = await import("../../src/features/vitrin/grafikler/Tuval.tsx");
const { HeroKonsol } = await import("../../src/features/vitrin/grafikler/HeroKonsol.tsx");
const { TahminGorsel, ProgramGorsel, SapmaGorsel, RaporGorsel } = await import("../../src/features/vitrin/UrunGorselleri.tsx");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { ilkDurum } = await import("../../src/features/vitrin/grafikler/oynatma.ts");
const { KALINLIK, RENK, eakRozeti, etkinNokta, imlecCiz, kutu, seriAdi, zeminCiz } = await import("../../src/features/vitrin/grafikler/cizim.ts");
const { yuzde1 } = await import("../../src/features/vitrin/grafikler/bicim.ts");

type Model = ReturnType<typeof tahminModeli> | ReturnType<typeof programModeli> | ReturnType<typeof sapmaModeli>;
const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const ciz = (model: Model, durum: object = {}) =>
  renderToStaticMarkup(createElement(Tuval, { model, canli: { durum: { ...ilkDurum(model), ...durum }, alan: { current: null }, tuval: { current: null }, dugme() {}, vurgula() {}, olaylar: {} } as never }));
const say = (html: string, parca: string) => html.split(parca).length - 1;
const metin = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

/** Sahte 2B bağlam: her çizim işlemini o andaki kalem durumuyla kaydeder. Yazı genişliği harf başına 6,5 pikseldir. */
interface Kayit { is: string; a: number[]; yazi?: string; renk: string; kalinlik: number; kesik: number[]; alfa: number; yol: [string, ...number[]][] }
function baglam() {
  const kayitlar: Kayit[] = [];
  let yol: [string, ...number[]][] = [];
  const c: Record<string, unknown> = { fillStyle: "", strokeStyle: "", lineWidth: 1, globalAlpha: 1, font: "", textAlign: "left", textBaseline: "alphabetic", lineJoin: "", lineCap: "" };
  let kesik: number[] = [];
  const renk = (v: unknown) => (typeof v === "string" ? v : "gradyan");
  const yaz = (is: string, a: number[], doluMu: boolean, yazi?: string) =>
    kayitlar.push({ is, a, yazi, renk: renk(doluMu ? c.fillStyle : c.strokeStyle), kalinlik: c.lineWidth as number, kesik: [...kesik], alfa: c.globalAlpha as number, yol: [...yol] });
  Object.assign(c, {
    beginPath: () => { yol = []; },
    moveTo: (x: number, y: number) => yol.push(["M", x, y]),
    lineTo: (x: number, y: number) => yol.push(["L", x, y]),
    arc: (x: number, y: number, r: number) => yol.push(["A", x, y, r]),
    roundRect: (x: number, y: number, w: number, h: number, r: number) => yol.push(["R", x, y, w, h, r]),
    closePath: () => yol.push(["Z"]),
    stroke: () => yaz("stroke", [], false),
    fill: () => yaz("fill", [], true),
    fillRect: (...a: number[]) => yaz("fillRect", a, true),
    strokeRect: (...a: number[]) => yaz("strokeRect", a, false),
    clearRect: (...a: number[]) => yaz("clearRect", a, true),
    fillText: (t: string, x: number, y: number) => yaz("fillText", [x, y], true, t),
    measureText: (t: string) => ({ width: t.length * 6.5 }),
    setLineDash: (d: number[]) => { kesik = d; },
    createLinearGradient: (...a: number[]) => { const duraklar: [number, string][] = []; return { a, duraklar, addColorStop: (o: number, r: string) => duraklar.push([o, r]) }; },
  });
  return { c: c as never, kayitlar, ham: c };
}
const B = { w: 496, h: 286 };
function zemin(model: Model, vurgu: Parameters<typeof zeminCiz>[3] = null, b = B) {
  const { c, kayitlar } = baglam();
  zeminCiz(c, model, b, vurgu);
  return kayitlar;
}
function imlec(model: Model, konum: number, b = B) {
  const { c, kayitlar } = baglam();
  imlecCiz(c, model, b, konum);
  return kayitlar;
}
const yazilar = (k: Kayit[]) => k.filter((x) => x.is === "fillText").map((x) => x.yazi);
const cizgiler = (k: Kayit[], renk: string, kalinlik: number) => k.filter((x) => x.is === "stroke" && x.renk === renk && x.kalinlik === kalinlik);
const rgba = (hex: string, a: number) => `rgba(${parseInt(hex.slice(1, 3), 16)}, ${parseInt(hex.slice(3, 5), 16)}, ${parseInt(hex.slice(5, 7), 16)}, ${a})`;
const BEYAZ = (a: number) => `rgba(255, 255, 255, ${a})`;

test("telemetri şeridi: etkin an + canlı değerler solda, «Örnek santral görünümü» ve Duraklat / Oynat sağda", () => {
  const m = tahminModeli(), html = ciz(m), d = m.degerler[m.simdi];
  assert.match(html, /<p class="vt-tel__zaman"><b>Bugün 12:30<\/b><span class="vt-tel__simdi">şimdi<\/span><\/p>/);
  assert.match(html, new RegExp(`<span class="vt-tel__cip">${ORNEK}</span>`));
  assert.equal(ORNEK, "Örnek santral görünümü");
  assert.match(html, /<button type="button" class="vt-oynat" aria-label="Akışı duraklat">.*<span class="vt-oynat__ad">Duraklat<\/span><\/button>/);
  assert.match(ciz(m, { oynuyor: false }), /<button type="button" class="vt-oynat" aria-label="Akışı oynat">.*<span class="vt-oynat__ad">Oynat<\/span><\/button>/);
  assert.doesNotMatch(ciz(m, { hareket: false }), /vt-oynat/, "hareket azaltmada oynatma denetimi çizilmez");
  const olcumler = [...html.matchAll(/<div class="vt-olcum"><dt><i class="vt-tim vt-tim--(\w+)" aria-hidden="true"><\/i>([^<]+)<\/dt><dd>([^<]+)<\/dd><\/div>/g)].map((x) => x.slice(1));
  assert.deepEqual(olcumler, [["gercek", "Gerçekleşen", yuzde1(d.gercek!)], ["tahmin", "Tahmin", yuzde1(d.tahmin)], ["bant", "Aralık", `${yuzde1(d.kotumser)}–${yuzde1(d.iyimser)}`]]);
  // şerit etkin adımı izler: başka adımda o adımın değerleri
  const sonra = ciz(m, { adim: m.simdi + 12, konum: (m.simdi + 12.5) / m.adet });
  assert.match(sonra, /<b>Bugün 15:30<\/b><\/p>/);
  assert.match(sonra, new RegExp(`Tahmin</dt><dd>${yuzde1(m.degerler[m.simdi + 12].tahmin)}</dd>`));
  assert.match(sonra, /Gerçekleşen<\/dt><dd>—<\/dd>/, "gelecekte gerçekleşen yok: tire, sayı uydurulmaz");
  assert.doesNotMatch(html, / style="|NaN|undefined/);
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

test("tuval zemini: çok silik yatay ızgara, koyu taban çizgisi, yüzde ekseni; ilk kareden dolu", () => {
  for (const m of [tahminModeli(), programModeli(), sapmaModeli()]) {
    const k = zemin(m), kt = kutu(m, B);
    assert.deepEqual(k[0], { ...k[0], is: "clearRect", a: [0, 0, B.w, B.h] });
    assert.deepEqual(yazilar(k).slice(0, 6), ["%", "0", "25", "50", "75", "100"], m.tur);
    const izgara = cizgiler(k, BEYAZ(0.07), 1).filter((x) => x.yol.length === 2 && x.yol[0][2] === x.yol[1][2] && x.yol[0][1] === kt.x0 && x.yol[1][1] === kt.x1);
    assert.equal(izgara.length, m.tur === "program" ? 3 : 4, `${m.tur}: %25–%100 kılavuzları (programda %100 çizgisi yok, etiketi durur)`);
    for (const x of izgara) assert.equal(x.yol[0][2] % 1, 0.5, "bir piksellik çizgi piksel ızgarasında");
    assert.equal(cizgiler(k, BEYAZ(0.28), 1).filter((x) => x.yol[0][2] === Math.round(kt.y1) + 0.5).length, 1, "taban çizgisi");
    assert.ok(k.length > 20, `${m.tur}: ${k.length} işlem — boş açılış yok`);
    for (const x of k) for (const p of x.yol) for (const v of p.slice(1) as number[]) assert.ok(Number.isFinite(v), `${m.tur}: sonlu olmayan koordinat`);
  }
  assert.deepEqual(kutu(programModeli(), B), { x0: 34, x1: 484, y0: 28, y1: 258, alt: null, taban: 258 });
});

test("saatlik tahmin: kehribar gerçekleşen + ışık, mavi tahmin, açılan aralık (dolgu + keskin sınırlar), noktalı tavan, «Şimdi»", () => {
  const m = tahminModeli(), k = zemin(m), kt = kutu(m, B);
  const X = (i: number) => kt.x0 + ((i + 0.5) / m.adet) * (kt.x1 - kt.x0), Y = (v: number) => kt.y1 - v * (kt.y1 - kt.y0);
  assert.deepEqual([KALINLIK.egri, KALINLIK.plato, KALINLIK.kenar], [2.25, 2.5, 1.25]);
  assert.deepEqual([RENK.gercek, RENK.tahmin, RENK.fazla, RENK.eksik], ["#F59E0B", "#38BDF8", "#34D399", "#F87171"]);
  // gerçekleşen: «Şimdi»ye kadar her çeyrek, tam veri noktalarında
  const [gercek] = cizgiler(k, RENK.gercek, 2.25);
  assert.equal(gercek.yol.length, m.simdi + 1);
  gercek.yol.forEach((p, i) => assert.deepEqual(p, [i === 0 ? "M" : "L", X(i), Y(m.degerler[i].gercek!)]));
  // tahmin: «Şimdi»den sona; ilk noktası gerçekleşenin son noktası (kopukluk yok)
  const [tahmin] = cizgiler(k, RENK.tahmin, 2.25);
  assert.equal(tahmin.yol.length, m.adet - m.simdi);
  assert.deepEqual(tahmin.yol[0].slice(1), gercek.yol.at(-1)!.slice(1));
  tahmin.yol.forEach((p, j) => assert.deepEqual(p.slice(1), [X(m.simdi + j), Y(m.degerler[m.simdi + j].tahmin)]));
  // ışık: kehribar, %26 → %0, tabana kapanır
  const isik = k.find((x) => x.is === "fill" && x.renk === "gradyan")!;
  assert.deepEqual((baglamGradyani(m) as { duraklar: unknown }).duraklar, [[0, rgba(RENK.gercek, 0.26)], [1, rgba(RENK.gercek, 0)]]);
  assert.deepEqual(isik.yol.at(-1), ["Z"]);
  assert.equal(isik.yol.at(-2)![2], kt.y1);
  // aralık: %18 dolgu kapalı çokgen; üst ve alt sınır 1,25 px, %55
  const dolgu = k.find((x) => x.is === "fill" && x.renk === rgba(RENK.tahmin, 0.18))!;
  assert.equal(dolgu.yol.length, 2 * (m.adet - m.simdi) + 1);
  const sinirlar = cizgiler(k, rgba(RENK.tahmin, 0.55), 1.25);
  assert.equal(sinirlar.length, 2, "üst ve alt sınır");
  const yarin = m.adet - 48;   // yarın 12:00
  assert.ok(sinirlar[0].yol.some((p) => p[1] === X(yarin) && p[2] === Y(m.degerler[yarin].iyimser)));
  assert.ok(sinirlar[1].yol.some((p) => p[1] === X(yarin) && p[2] === Y(m.degerler[yarin].kotumser)));
  for (const s of sinirlar) assert.ok(s.yol.filter((p) => p[0] === "M").length === 2, "gece sınır çizilmez: bugün ve yarın iki ayrı parça");
  // açık gök tavanı: noktalı, %22, en arkada (serilerden önce çizilir)
  const tavan = k.find((x) => x.is === "stroke" && x.renk === BEYAZ(0.22))!;
  assert.deepEqual(tavan.kesik, [1.5, 4]);
  assert.equal(tavan.yol.filter((p) => p[0] === "M").length, 3, "üç günün üç yayı");
  assert.ok(k.indexOf(tavan) < k.indexOf(dolgu) && k.indexOf(dolgu) < k.indexOf(gercek) && k.indexOf(gercek) < k.indexOf(tahmin), "sıra: tavan → aralık → gerçekleşen → tahmin");
  // «Şimdi»: net dikey çizgi ve üstünde hap etiket; çizim alanının içinde
  const sx = Math.round(kt.x0 + m.simdiKonum * (kt.x1 - kt.x0)) + 0.5;
  assert.ok(cizgiler(k, BEYAZ(0.78), 1).some((x) => x.yol[0][1] === sx && x.yol[0][2] === kt.y0 && x.yol[1][2] === kt.y1));
  const etiket = k.find((x) => x.yazi === "Şimdi")!;
  assert.deepEqual([etiket.a[0], etiket.renk], [sx, RENK.zemin]);
  assert.ok(etiket.a[1] > 0 && etiket.a[1] < kt.y0, "etiket çizim alanının üstünde, tuvalin içinde");
});
/** Gerçekleşen ışığının gradyanı: zemin çizilirken oluşturulan ilk gradyan. */
function baglamGradyani(m: Model) {
  const { c, ham } = baglam();
  const gradyanlar: unknown[] = [], asil = ham.createLinearGradient as (...a: number[]) => unknown;
  ham.createLinearGradient = (...a: number[]) => { const g = asil(...a); gradyanlar.push(g); return g; };
  zeminCiz(c, m, B);
  return gradyanlar[0];
}

test("üretim programı: duvarsız keskin platolar, saatlik aralık kutuları, plato altı ışık; EAK kesikli çizgi ve içeride rozet", () => {
  const m = programModeli(), k = zemin(m), kt = kutu(m, B);
  const X = (u: number) => kt.x0 + u * (kt.x1 - kt.x0), Y = (v: number) => kt.y1 - v * (kt.y1 - kt.y0);
  const platolar = cizgiler(k, RENK.tahmin, 2.5);
  assert.equal(platolar.length, 15);
  platolar.forEach((p, i) => assert.deepEqual(p.yol, [["M", X(i / 15), Y(m.saatler[i].program)], ["L", X((i + 1) / 15), Y(m.saatler[i].program)]], `saat ${m.saatler[i].saat}: yalnız yatay`));
  // dikey duvar yok: saatler arası yalnız %14 silik iz
  const izler = cizgiler(k, rgba(RENK.tahmin, 0.14), 1);
  assert.ok(izler.length >= 10 && izler.every((x) => x.yol[0][1] === x.yol[1][1]), "silik dikey iz");
  assert.equal(k.filter((x) => x.is === "stroke" && x.renk === RENK.tahmin && x.yol.some((p, i) => i > 0 && p[1] === x.yol[i - 1][1])).length, 0, "tam renkli dikey parça yok");
  // aralık: üretim saatlerinde %20 kutu + iki keskin kenar
  const uretim = m.saatler.filter((s) => s.iyimser > 0);
  const kutular = k.filter((x) => x.is === "fillRect" && x.renk === rgba(RENK.tahmin, 0.2));
  assert.equal(kutular.length, uretim.length);
  kutular.forEach((x, j) => { assert.ok(Math.abs(x.a[1] - Y(uretim[j].iyimser)) < 1e-9); assert.ok(Math.abs(x.a[1] + x.a[3] - Y(uretim[j].kotumser)) < 1e-9); });
  assert.equal(cizgiler(k, rgba(RENK.tahmin, 0.55), 1.25).length, 2 * uretim.length);
  assert.equal(k.filter((x) => x.is === "fillRect" && x.renk === "gradyan").length, uretim.length, "plato altı ışık");
  // EAK: 4/4 kesikli çizgi; rozet çerçeveli, sağ kenarın İÇİNDE (kırpılmaz) — dar tuvalde de
  const eak = k.find((x) => x.is === "stroke" && x.kesik.join() === "4,4")!;
  assert.deepEqual([eak.renk, eak.yol[0][2], eak.yol[0][1], eak.yol[1][1]], [RENK.sinir, Math.round(Y(m.eak)) + 0.5, kt.x0, kt.x1]);
  assert.equal(eakRozeti(m), "EAK %96");
  for (const b of [B, { w: 247, h: 232 }, { w: 900, h: 286 }]) {
    const kk = zemin(m, null, b), cerceve = kk.find((x) => x.is === "strokeRect")!, yazi = kk.find((x) => x.yazi === "EAK %96")!, sag = kutu(m, b).x1;
    assert.ok(cerceve.a[0] + cerceve.a[2] <= sag - 3 && cerceve.a[0] > kutu(m, b).x0, `${b.w}: rozet içeride`);
    assert.ok(cerceve.a[2] >= 7 * 6.5 + 12, "yazı çerçeveye sığar");
    assert.ok(Math.abs(yazi.a[0] - (cerceve.a[0] + cerceve.a[2] / 2)) < 1e-9, "yazı çerçevede ortalı");
    assert.ok(cerceve.a[1] > Y(1) - 1 && cerceve.a[1] + cerceve.a[3] < kutu(m, b).y1);
  }
  assert.doesNotMatch(yazilar(k).join(" "), /Şimdi/);
});

test("program ve gerçekleşen: üstte kehribar eğri + mavi platolar (dağınık dolgu yok), altta sıfır eksenli sapma çubukları", () => {
  const m = sapmaModeli(), b = { w: 496, h: 318 }, k = zemin(m, null, b), kt = kutu(m, b);
  const ana = kt.y1 - kt.y0, altBoy = kt.alt!.y1 - kt.alt!.y0;
  assert.ok(Math.abs(ana / (ana + altBoy) - 0.72) < 0.005, `ana panel %72: ${ana / (ana + altBoy)}`);
  assert.equal(kt.alt!.y1, kt.taban);
  const [gercek] = cizgiler(k, RENK.gercek, 2.25);
  assert.equal(gercek.yol.length, 60, "on beş dakikalık eğri");
  gercek.yol.forEach((p, i) => assert.ok(Math.abs((p[2] as number) - (kt.y1 - m.gercek[i] * ana)) < 1e-9));
  assert.equal(cizgiler(k, RENK.tahmin, 2.5).length, 15);
  assert.equal(k.filter((x) => x.is === "fill").length, 1, "tek dolgu: gerçekleşenin ışığı; program ile eğri arası boyanmaz");
  // sapma çubukları: sıfır ekseninden yukarı yeşil (fazla), aşağı kırmızı (eksik); eşit saatte çubuk yok
  const sifir = Math.round((kt.alt!.y0 + kt.alt!.y1) / 2) + 0.5;
  assert.ok(cizgiler(k, BEYAZ(0.28), 1).some((x) => x.yol[0][2] === sifir), "sıfır ekseni");
  assert.ok(cizgiler(k, BEYAZ(0.14), 1).some((x) => x.yol[0][2] > kt.y1 && x.yol[0][2] < kt.alt!.y0), "paneller arası ince ayırıcı");
  const cubuklar = k.filter((x) => x.is === "fillRect");
  const farkli = m.saatler.filter((s) => s.yon !== "esit");
  assert.equal(cubuklar.length, farkli.length);
  cubuklar.forEach((x, j) => {
    const s = farkli[j], boy = x.a[3];
    assert.equal(x.renk, s.yon === "fazla" ? RENK.fazla : RENK.eksik, `saat ${s.saat}`);
    if (s.yon === "fazla") assert.ok(Math.abs(x.a[1] + boy - sifir) < 1e-9, "fazla: eksenin üstünde"); else assert.equal(x.a[1], sifir, "eksik: eksenin altında");
    assert.ok(boy >= 2 && x.a[1] >= kt.alt!.y0 && x.a[1] + boy <= kt.alt!.y1, "panelin içinde");
    assert.ok(Math.abs(boy - Math.max(2, (Math.abs(s.fark) / m.enBuyukFark) * (altBoy / 2 - 1))) < 1e-9, "boy farkla orantılı");
  });
  assert.ok(yazilar(k).includes("Saatlik sapma (puan)"));
});

test("seri vurgusu: yalnız seçilen seri tam, ötekiler beşte bir açıklıkta; şerit tonu seriye çevrilir", () => {
  assert.deepEqual(["gercek", "tahmin", "bant", "sinir", "eksik", "fazla", "notr"].map((t) => seriAdi(t as never)), ["gercek", "tahmin", "bant", "sinir", "fark", "fark", "fark"]);
  const m = tahminModeli();
  const alfa = (vurgu: Parameters<typeof zeminCiz>[3]) => {
    const k = zemin(m, vurgu);
    return [cizgiler(k, RENK.gercek, 2.25)[0].alfa, cizgiler(k, RENK.tahmin, 2.25)[0].alfa, k.find((x) => x.renk === rgba(RENK.tahmin, 0.18))!.alfa];
  };
  assert.deepEqual(alfa(null), [1, 1, 1]);
  assert.deepEqual(alfa("gercek"), [1, 0.2, 0.2]);
  assert.deepEqual(alfa("tahmin"), [0.2, 1, 0.2]);
  assert.deepEqual(alfa("bant"), [0.2, 0.2, 1]);
  const s = sapmaModeli(), ks = zemin(s, "fark", { w: 496, h: 318 });
  assert.ok(ks.filter((x) => x.is === "fillRect").every((x) => x.alfa === 1));
  assert.deepEqual([cizgiler(ks, RENK.gercek, 2.25)[0].alfa, cizgiler(ks, RENK.tahmin, 2.5)[0].alfa], [0.2, 0.2]);
  const p = programModeli(), kp = zemin(p, "sinir");
  assert.deepEqual([kp.find((x) => x.kesik.join() === "4,4")!.alfa, cizgiler(kp, RENK.tahmin, 2.5)[0].alfa], [1, 0.2]);
  // ızgara ve eksen yazıları vurgudan etkilenmez
  assert.ok(zemin(m, "gercek").filter((x) => x.is === "fillText").every((x) => x.alfa === 1));
});

test("imleç katmanı: bir piksellik çizgi, dış halkalı parlak nokta çizginin tam üstünde, eksende çakışmayan zaman hapı", () => {
  const m = tahminModeli(), kt = kutu(m, B), X = (u: number) => kt.x0 + u * (kt.x1 - kt.x0);
  for (const konum of [0.02, 0.2, m.simdiKonum, 0.6, 0.8, 0.999]) {
    const k = imlec(m, konum), ix = Math.round(X(konum)) + 0.5;
    const cizgi = cizgiler(k, BEYAZ(0.62), 1);
    assert.deepEqual(cizgi.map((x) => x.yol), [[["M", ix, kt.y0], ["L", ix, kt.y1]]], `konum ${konum}: tek imleç çizgisi`);
    const n = etkinNokta(m, konum);
    const halkalar = k.filter((x) => x.is === "fill" && x.yol[0]?.[0] === "A");
    if (n && n.deger > 0) {
      assert.deepEqual(halkalar.map((x) => [x.yol[0][1], x.yol[0][3], x.renk]), [[ix, 7.5, rgba(n.renk, 0.3)], [ix, 4, n.renk]], "dış halka + nokta");
      assert.equal(n.renk, konum <= m.simdiKonum ? RENK.gercek : RENK.tahmin, "«Şimdi»nin solunda kehribar, sağında mavi");
    } else assert.equal(halkalar.length, 0, "üretim yokken nokta çizilmez");
    // zaman hapı: tuvalin içinde, taban çizgisinin altında; yaklaştığı sabit işaretin yazısı çizilmez
    const hap = k.find((x) => x.is === "fill" && x.yol[0]?.[0] === "R")!, [, hx, hy, hw, hh] = hap.yol[0] as [string, number, number, number, number];
    assert.ok(hx >= 0 && hx + hw <= B.w && hy > kt.taban && hy + hh <= B.h, `konum ${konum}: hap tuvalin içinde (${hx}–${hx + hw})`);
    const saat = k.find((x) => x.yazi === m.saat(konum))!;
    assert.ok(saat && Math.abs(saat.a[0] - (hx + hw / 2)) < 1e-9, "saat hapın ortasında");
    assert.match(m.saat(konum), /^\d\d:(00|15|30|45)$/);
    for (const x of k.filter((y) => y.is === "fillText" && y !== saat)) {
      const sol = x.a[0], sag = sol + x.yazi!.length * 6.5;
      assert.ok(sag < hx - 5 || sol > hx + hw + 5, `konum ${konum}: «${x.yazi}» hapla çakışıyor`);
      assert.ok(sag <= B.w, `«${x.yazi}» taşıyor`);
    }
  }
  // hap uzaktayken bütün işaretler yazılır; yaklaşınca o işaret gizlenir, çentiği kalır
  assert.deepEqual(yazilar(imlec(m, 0.51)).filter((y) => y !== "12:30"), ["Dün", "12:00", "Bugün", "Yarın", "12:00"], "hapın altında kalan 12:00 gizli");
  assert.deepEqual(yazilar(imlec(m, 0.36)).filter((y) => y === "Bugün"), [], "hap «Bugün»e yaklaşınca yazı gizlenir");
  assert.equal(cizgiler(imlec(m, 0.36), BEYAZ(0.28), 1).length, m.isaretler.length, "çentikler hep çizilir");
  // dar tuval: ikincil işaretler (ara saatler) komşusuna değiyorsa atlanır, hiçbir yazı üst üste binmez
  for (const model of [m, programModeli(), sapmaModeli()]) {
    for (const w of [247, 279, 422, 496]) {
      const k = imlec(model, 0.999, { w, h: 280 }).filter((x) => x.is === "fillText").sort((a, b) => a.a[0] - b.a[0]);
      for (let i = 1; i < k.length; i++) if (k[i].renk === RENK.soluk && k[i - 1].renk === RENK.soluk) assert.ok(k[i].a[0] - (k[i - 1].a[0] + k[i - 1].yazi!.length * 6.5) >= 6, `${model.tur} ${w}: «${k[i - 1].yazi}» ile «${k[i].yazi}» bitişik`);
    }
  }
  // sapma görünümünde tek imleç iki paneli birden keser; nokta gerçekleşen eğrisinde
  const s = sapmaModeli(), bs = { w: 496, h: 318 }, ks = imlec(s, 0.5, bs), kk = kutu(s, bs);
  assert.deepEqual(cizgiler(ks, BEYAZ(0.62), 1)[0].yol.map((p) => p[2]), [kk.y0, kk.alt!.y1]);
  assert.equal(etkinNokta(s, 0.5)!.renk, RENK.gercek);
  // program görünümünde nokta platonun üstünde
  const p = programModeli();
  assert.deepEqual(etkinNokta(p, 0.5), { deger: p.saatler[7].program, renk: RENK.tahmin });
});

test("hero konsolu: üç sekme (sekme listesi), ilk kare birinci sekmenin dolu şeridi ve tuvali; temsili veri notu", () => {
  const html = renderToStaticMarkup(createElement(HeroKonsol));
  assert.match(html, /^<figure class="vt-konsol"><div class="vt-sekmeler" role="tablist" aria-label="Örnek santral görünümleri">/);
  const sekmeler = [...html.matchAll(/<button type="button" role="tab" id="(vt-sekme-\w+)" class="vt-sekme" aria-selected="(true|false)" aria-controls="vt-konsol-pano" tabindex="(-?\d)"><span class="vt-sekme__uzun">([^<]+)<\/span><span class="vt-sekme__kisa">([^<]+)<\/span><\/button>/g)].map((m) => m.slice(1));
  assert.deepEqual(sekmeler, [
    ["vt-sekme-tahmin", "true", "0", "Saatlik tahmin", "Tahmin"],
    ["vt-sekme-program", "false", "-1", "Üretim programı (KGÜP)", "KGÜP"],
    ["vt-sekme-sapma", "false", "-1", "Program ve gerçekleşen", "Uzlaştırma"],
  ]);
  assert.match(html, /<div class="vt-konsol__pano" role="tabpanel" id="vt-konsol-pano" aria-labelledby="vt-sekme-tahmin">/);
  assert.match(html, /<b>Bugün 12:30<\/b><span class="vt-tel__simdi">şimdi<\/span>/, "sunucu karesinde şerit «Şimdi»nin değerleriyle dolu");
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
  assert.match(kod, /e\.key === "ArrowRight" \? \(secili \+ 1\) % n : e\.key === "ArrowLeft" \? \(secili \+ n - 1\) % n : e\.key === "Home" \? 0 : e\.key === "End" \? n - 1 : -1/);
  assert.match(kod, /<figure className="vt-konsol" onFocusCapture=\{klavyeOdagi\}>/);
  assert.match(kod, /if \(e\.target\.matches\(":focus-visible"\)\) durumu\.current\.sabitlendi = true;/, "klavye odağı konsoldayken sekme kendiliğinden dönmez");
  assert.match(kod, /\{model\.tur === "program" && ` \$\{PENCERE_NOTU\}`\}/, "pencere notu program sekmesinde");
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
    assert.doesNotMatch(html, / style="|NaN|undefined/, ad);
  }
  assert.match(program, /<figcaption class="vt-pano__not">Temsili gündür; gerçek santral verisi değildir\. 20:00–05:00 arası program sıfırdır\.<\/figcaption>/);
  assert.equal(say(rapor, ORNEK), 1);
  assert.equal(say(rapor, "vt-tuval"), 0, "dönem raporu panosu açık kalır");
  // başlıklar ve alt satır: tarih yok (temsili gün), birim yazılı
  assert.match(tahmin, /<p class="vt-pano__ad">Saatlik tahmin ve aralık<\/p><p class="vt-pano__alt">Üç günlük akış · on beş dakikalık · kurulu güce oran, %<\/p>/);
  assert.match(program, /<p class="vt-pano__ad">Üretim programı \(KGÜP\)<\/p><p class="vt-pano__alt">Yarın · teslim günü · saatlik · kurulu güce oran, %<\/p>/);
  assert.match(sapma, /<p class="vt-pano__ad">Program ve gerçekleşen<\/p><p class="vt-pano__alt">Dün · temsili gün · kurulu güce oran, %<\/p>/);
  for (const html of [tahmin, program, sapma, rapor]) assert.doesNotMatch(metin(html), /\b20\d\d\b|\d\d\.\d\d\.\d{4}/, "tarihli ölçüm izlenimi yok");
  // özet tablosu: etkin adımın çevresindeki üç çeyrek, grafikle aynı veriden; etkin satır vurgulu
  const m = tahminModeli(), d = m.degerler;
  const satirlar = [...tahmin.matchAll(/<tr(?: class="(vt-seri__etkin)")?><th scope="row">([^<]+)<\/th><td>([^<]+)<\/td><td class="vt-seri__ana">([^<]+)<\/td><td>([^<]+)<\/td><\/tr>/g)].map((x) => x.slice(1));
  assert.deepEqual(satirlar, [-1, 0, 1].map((k) => [k === 0 ? "vt-seri__etkin" : undefined, ["Bugün 12:15", "Bugün 12:30", "Bugün 12:45"][k + 1], yuzde1(d[m.simdi + k].kotumser), yuzde1(d[m.simdi + k].tahmin), yuzde1(d[m.simdi + k].iyimser)]));
  // program panosu: dosya kartları korunur
  assert.match(program, /<b>KGÜP dosyası<\/b>saatlik TPYS CSV şablonu/);
  assert.match(program, /<b>EAK dosyası<\/b>verilebilecek en yüksek güç, CSV/);
  // uzlaştırma panosu: açılış saatinde (en büyük eksik üretim) iki kalem kartı da vurgulu; gösterge iki yönü adlandırır
  assert.equal(say(sapma, 'class="vt-kalem vt-kalem--etkin"'), 2);
  assert.match(sapma, /<b>Dün 10:00<\/b>/);
  assert.match(sapma, /<i class="vt-tim vt-tim--eksik" aria-hidden="true"><\/i>Eksik üretim<\/dt>/, "şerit, kart vurgusu ve çubuk rengi aynı saatin aynı yönünü gösterir");
  assert.doesNotMatch(/\.vt-kalem \{[^}]*\}/.exec(oku("vitrin.css"))![0], /transition/);
  // gösterge imi, şerit imi ve tuvaldeki çubuk aynı rengi okur: fazla = yeşil, eksik = kırmızı
  for (const yon of ["eksik", "fazla"] as const) {
    assert.match(oku("vitrin.css"), new RegExp(`\\.vt-tim--${yon} \\{[^}]*background: var\\(--vt-t-${yon}\\);`));
    assert.match(oku("vitrin.css"), new RegExp(`--vt-t-${yon}: ${RENK[yon]};`));
  }
  assert.match(sapma, /<dt>EDT<\/dt><dd>Enerji dengesizlik tutarı/);
  assert.match(sapma, /<dt>KÜPST<\/dt><dd>KGÜP sapma tutarı/);
  assert.match(sapma, /<ul class="vt-tlejant" role="list"><li><i class="vt-tim vt-tim--fazla" aria-hidden="true"><\/i>Fazla üretim<\/li><li><i class="vt-tim vt-tim--eksik" aria-hidden="true"><\/i>Eksik üretim<\/li><\/ul>/);
  assert.doesNotMatch(metin(sapma), /TL|₺/, "tutar gösterilmez");
  // sayfada aynı görünüm iki kez çizilir (hero + pano): kimlikler çakışmaz
  const hepsi = renderToStaticMarkup(createElement(HeroKonsol)) + tahmin + program + sapma + rapor;
  const kimlikler = [...hepsi.matchAll(/ id="([^"]+)"/g)].map((x) => x[1]);
  assert.equal(new Set(kimlikler).size, kimlikler.length, "yinelenen kimlik");
});

test("kanca sözleşmesi: HiDPI tuval, tek kare kaynağı, React yalnız adım değişince; dış grafik kütüphanesi ve SVG çizimi yok", () => {
  const kanca = oku("grafikler/useCanliOynatma.ts");
  assert.match(kanca, /new IntersectionObserver\(/);
  assert.match(kanca, /new ResizeObserver\(sabit\.boya\)/, "boyut değişince yeniden çizilir");
  assert.match(kanca, /matchMedia\("\(prefers-reduced-motion: reduce\)"\)/);
  assert.match(kanca, /kareIste: \(geri\) => requestAnimationFrame\(geri\), kareIptal: \(k\) => cancelAnimationFrame\(k\)/);
  assert.doesNotMatch(kanca, /setInterval|setTimeout/, "ikinci bir zamanlayıcı yok");
  // cihaz piksel oranı: tuvalin arabelleği CSS boyutu × oran, bağlam aynı oranla ölçeklenir
  assert.match(kanca, /oran = window\.devicePixelRatio \|\| 1/);
  assert.match(kanca, /t\.width = Math\.round\(w \* oran\); t\.height = Math\.round\(h \* oran\);/);
  assert.match(kanca, /z\.setTransform\(oran, 0, 0, oran, 0, 0\);\s*zeminCiz\(z, model, \{ w, h \}, s\.vurgu\);/);
  assert.match(kanca, /if \(anahtar !== s\.anahtar\) \{/, "grafiğin tamamı yalnız boyut, görünüm ya da vurgu değişince yeniden çizilir");
  assert.match(kanca, /c\.drawImage\(s\.zemin, 0, 0\);\s*c\.setTransform\(oran, 0, 0, oran, 0, 0\);\s*imlecCiz\(c, model, \{ w, h \}, s\.konum\);/, "her karede: hazır görüntü + imleç");
  // React durumu yalnız adım (ya da denetim) değişince
  assert.match(kanca, /if \(!o \|\| o\.adim !== d\.adim \|\| o\.oynuyor !== d\.oynuyor \|\| o\.hareket !== d\.hareket\) setKayit\(/);
  assert.equal(kanca.split("setKayit(").length - 1, 1, "durum tek yerden güncellenir");
  assert.match(kanca, /document\.fonts\?\.ready\.then\(/, "yazı tipi gelince etiketler onunla yeniden çizilir");
  assert.match(kanca, /window\.addEventListener\("beforeprint", baski\);/);
  assert.match(kanca, /window\.removeEventListener\("beforeprint", baski\);/);
  assert.match(kanca, /gozlemci\?\.disconnect\(\);\s*boyut\?\.disconnect\(\);\s*m\.yokEt\(\);/, "bileşen kalkınca gözlemciler ve kare bırakılır");
  assert.match(kanca, /return \(e\.clientX - r\.left - k\.x0\) \/ \(k\.x1 - k\.x0\);/, "imleç → konum: çizim kutusuyla aynı dönüşüm");
  assert.match(kanca, /onPointerLeave: \(e: PointerEvent<HTMLDivElement>\) => \{ if \(e\.pointerType === "mouse"\) motor\.current\?\.birak\(\); \}/);
  for (const olay of ["onPointerDown", "onPointerMove", "onPointerUp", "onPointerCancel", "onPointerLeave", "onFocus", "onBlur", "onKeyDown"]) assert.ok(kanca.includes(`${olay}:`), olay);
  assert.match(kanca, /if \(motor\.current\?\.tus\(e\.key\)\) e\.preventDefault\(\);/, "yalnız işlenen tuş sayfadan alınır");
  // gösterge → seri vurgusu
  assert.match(oku("grafikler/Tuval.tsx"), /onPointerEnter=\{\(\) => canli\.vurgula\(seriAdi\(o\.ton\)\)\} onPointerLeave=\{\(\) => canli\.vurgula\(null\)\}/);
  const dosyalar = ["cizim.ts", "Tuval.tsx", "HeroKonsol.tsx", "gorunum.ts", "olcek.ts", "oynatma.ts", "temsiliVeri.ts", "bicim.ts", "useCanliOynatma.ts"];
  for (const ad of dosyalar) {
    const kod = oku(`grafikler/${ad}`);
    for (const m of kod.matchAll(/from "([^"]+)"/g)) assert.ok(m[1] === "react" || m[1].startsWith("./"), `${ad}: dış bağımlılık ${m[1]}`);
    assert.doesNotMatch(kod, /echarts|highcharts|chart\.js|recharts|d3-|from "d3/, ad);
    if (ad !== "Tuval.tsx") assert.doesNotMatch(kod, /<svg|<path|<polyline|<rect |viewBox/, `${ad}: SVG çizimi yok`);
  }
  // çizici saf: tarayıcı nesnesi ve React yok; eski SVG çizim dosyası kaldırıldı
  const cizim = oku("grafikler/cizim.ts");
  assert.doesNotMatch(cizim, /\bwindow\b|\bdocument\b|from "react"|requestAnimationFrame/);
  assert.throws(() => oku("grafikler/Cizimler.tsx"), /ENOENT/);
  assert.equal(say(oku("grafikler/Tuval.tsx"), "<canvas className="), 1, "tek <canvas> öğesi, tek dosyada");
});
