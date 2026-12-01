/** K2 Teal bekçileri (direktif A7, A9, §0, §3): (1) sabit kapsama iddiası yok («10 saatin 8», «%80 güven» vb.) — yüzdeler hesaplanır;
 *  (2) TSX/TS içinde hex/rgb/hsl literali yok (jeton.test.ts tüm grafik/ ağacını tarar; burada k2.css'in de yalnız .k2 kapsamında
 *  olduğu ve ECharts'ın K2'ye girmediği denetlenir); (3) Mod C seçilmez/varsayılan yapılmaz; (4) veri değiştirme yok (yumuşatma, min bant). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const kok = fileURLToPath(new URL("../../../src/grafik/k2/", import.meta.url));
const dosyalar: string[] = [];
const gez = (d: string) => { for (const a of readdirSync(d)) { const y = join(d, a); if (statSync(y).isDirectory()) gez(y); else if (/\.(tsx?|css)$/.test(a)) dosyalar.push(y); } };
gez(kok);
const yorumsuz = (m: string) => m.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/[^\n]*/g, "$1");
const kaynak = Object.fromEntries(dosyalar.map((y) => [y, yorumsuz(readFileSync(y, "utf8"))]));

test("A7: sabit kapsama dizgisi yok; kapsama metni yalnız hesaplanmış değerle kurulur", () => {
  for (const [y, m] of Object.entries(kaynak)) {
    assert.doesNotMatch(m, /10 saatin 8|%80 güven|%50 güven|saatlerin %80/i, `${y}: nominal kapsama iddiası`);
  }
  assert.match(kaynak[join(kok, "Lejant.tsx")], /gözlenen kapsama/);
});
test("A9 / §0: ECharts K2'ye girmez; k2.css renkleri yalnız .k2 kapsamında; TS/TSX'te renk literali yok", () => {
  for (const [y, m] of Object.entries(kaynak)) {
    if (y.endsWith(".css")) {
      const bloklar = m.replace(/\/\*[\s\S]*?\*\//g, "").match(/[^{}]+\{[^}]*\}/g) ?? [];
      for (const b of bloklar) { const sec = b.slice(0, b.indexOf("{")).trim(); if (/#[0-9a-f]{3,8}\b|rgba?\(/i.test(b)) assert.match(sec, /\.k2\b/, `k2.css: renk tanımı .k2 dışında: «${sec}»`); }
      continue;
    }
    assert.doesNotMatch(m, /from ["'].*echarts/, `${y}: echarts içe aktarımı`);
    assert.doesNotMatch(m, /#[0-9a-fA-F]{3,8}\b(?![^\n]*\/\/)/, `${y}: hex literal`);
    assert.doesNotMatch(m, /\b(rgba?|hsla?)\(/, `${y}: rgb/hsl literal`);
  }
});
test("§0: Mod C seçilmez/varsayılan yapılmaz; yalnız verilen mod gösterilir", () => {
  for (const [y, m] of Object.entries(kaynak)) assert.doesNotMatch(m, /mod\s*[:=]\s*["']C["']|Mod C['"]/, `${y}: Mod C sabiti`);
});
test("§0 veri: yumuşatma, ara değer, minimum bant kalınlığı, P90 kırpma yok", () => {
  for (const [y, m] of Object.entries(kaynak)) {
    if (y.endsWith(".css")) continue;
    assert.doesNotMatch(m, /smooth|interpolat|Math\.min\([^)]*p90|minBant|asgariKalinlik/i, `${y}: veri değiştirme izi`);
  }
});
