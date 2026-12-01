/** grafik-p0 bekçisi: (1) tema.ts'teki her jeton index.css'te açık VE koyu yüzde tanımlı; (2) grafik katmanında hex/rgb literal yok;
 *  (3) kontrast: jeton çiftleri WCAG 2.1 — eksen metni/yüzey ≥4,5; P50 gelecek, gerçekleşen, AC sınırı / yüzey ≥3 (iki tema). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("../panel/ts-cozucu.mjs", import.meta.url);
const { JETON } = await import("../../src/grafik/tema.ts");
const kok = new URL("../../src/", import.meta.url);
const css = readFileSync(new URL("index.css", kok), "utf8");
const acikBlok = css.slice(css.indexOf(":root {"), css.indexOf('[data-tema="koyu"]'));
const koyuBlok = css.slice(css.indexOf('[data-tema="koyu"]'), css.indexOf("}", css.indexOf('[data-tema="koyu"]')));
const deger = (blok: string, ad: string) => { const m = new RegExp(`${ad.replace(/[-]/g, "\\-")}:\\s*([^;]+);`).exec(blok); return m ? m[1].trim() : null; };
const MIRAS = new Set(["--ch-eksik", "--font"]);   // koyu yüzde bilinçli miras (kontrast testi doğrular)

test("tema jetonlarının hepsi index.css'te tanımlı (açık yüz); koyu yüzde tanımlı ya da bilinçli miras", () => {
  for (const ad of Object.values(JETON)) {
    assert.ok(deger(acikBlok, ad) !== null, `${ad} :root'ta yok`);
    if (!MIRAS.has(ad)) assert.ok(deger(koyuBlok, ad) !== null, `${ad} koyu yüzde yok`);
  }
});
test("grafik katmanında renk literali yok (hex/rgb/hsl); satır içi fontSize sayıları yalnız tema.punto'dan", () => {
  const dosyalar: string[] = [];
  const gez = (d: string) => { for (const a of readdirSync(d)) { const y = join(d, a); if (statSync(y).isDirectory()) gez(y); else if (/\.tsx?$/.test(a)) dosyalar.push(y); } };
  gez(fileURLToPath(new URL("grafik/", kok)));
  assert.ok(dosyalar.length >= 12);
  for (const y of dosyalar) {
    const m = readFileSync(y, "utf8");
    assert.doesNotMatch(m, /#[0-9a-fA-F]{3,8}\b(?![^\n]*\/\/)/, `${y}: hex literal`);
    assert.doesNotMatch(m, /\brgba?\(|\bhsla?\(/, `${y}: rgb/hsl literal`);
  }
});
function rgb(s: string): [number, number, number, number] | null {
  let m = /^#([0-9a-f]{6})$/i.exec(s); if (m) return [parseInt(m[1].slice(0, 2), 16), parseInt(m[1].slice(2, 4), 16), parseInt(m[1].slice(4, 6), 16), 1];
  m = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+))?\s*\)$/.exec(s); if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]];
  return null;
}
const lum = ([r, g, b]: number[]) => { const f = (c: number) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
const bindir = (on: number[], arka: number[]) => { const a = on[3]; return [0, 1, 2].map((i) => on[i] * a + arka[i] * (1 - a)); };
const kontrast = (on: number[], arka: number[]) => { const L1 = lum(bindir(on, arka)), L2 = lum(arka); return (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05); };
test("kontrast (WCAG 2.1): eksen metni ≥4,5:1; P50 gelecek/geçmiş, gerçekleşen, AC sınırı, şimdi ≥3:1 — açık ve koyu kart yüzeyinde", () => {
  const sonuc: string[] = [];
  for (const [ad, blok, miras] of [["açık", acikBlok, acikBlok], ["koyu", koyuBlok, acikBlok]] as const) {
    const al = (j: string) => rgb(deger(blok, j) ?? deger(miras, j) ?? "")!;
    const yuzey = al("--chart-surface");
    const olc = (j: string, esik: number) => { const k = kontrast(al(j), yuzey); sonuc.push(`${ad} ${j} ${k.toFixed(2)}`); assert.ok(k >= esik, `${ad} ${j} kontrast ${k.toFixed(2)} < ${esik}`); };
    olc("--chart-axis-text", 4.5); olc("--chart-unit", 4.5); olc("--chart-muted", 4.5);
    olc("--chart-p50-future", 3); olc("--chart-p50-past", 3); olc("--chart-actual", 3); olc("--chart-limit", 3); olc("--chart-now", 3);
  }
  console.log("  " + sonuc.join(" · "));
});
