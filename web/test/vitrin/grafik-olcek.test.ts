// Eğri ve yol yardımcıları (grafikler/olcek.ts): referans telemetri tuvalinin Fritsch–Carlson monoton kübik eğrisinin birebir
// taşınması (computeMonotoneTangents · traceMonotoneCurve · evalMonotoneY). Eğri düğümlerden geçer, komşu iki değerin dışına
// taşmaz (sıfırın altına sarkmaz, aralıktan çıkmaz) ve öncü nokta çizilen eğrinin TAM üstünde durur.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { computeMonotoneTangents, evalMonotoneY, roundRectPath, traceMonotoneCurve } = await import("../../src/features/vitrin/grafikler/olcek.ts");
const { DATASETS } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");

type Pt = { x: number; y: number };
/** Yol kaydeden sahte bağlam. */
function yol() {
  const k: [string, ...number[]][] = [];
  const c = {
    beginPath: () => k.push(["B"]), closePath: () => k.push(["Z"]),
    moveTo: (x: number, y: number) => k.push(["M", x, y]), lineTo: (x: number, y: number) => k.push(["L", x, y]),
    bezierCurveTo: (...a: number[]) => k.push(["C", ...a]), quadraticCurveTo: (...a: number[]) => k.push(["Q", ...a]),
  };
  return { c: c as never, k };
}
/** Kübik Bézier'in t anındaki noktası. */
const bezier = (p0: number, p1: number, p2: number, p3: number, t: number) => (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3;
const ZORLU: Pt[][] = [
  [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 20, y: 60 }, { x: 30, y: 96 }, { x: 40, y: 96 }, { x: 50, y: 20 }, { x: 60, y: 0 }, { x: 70, y: 0 }],
  [{ x: 0, y: 5 }, { x: 4, y: 80 }, { x: 8, y: 6 }, { x: 12, y: 79 }, { x: 16, y: 7 }],
  [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 2, y: 0 }, { x: 3, y: 50 }],
];

test("eğim hesabı (Fritsch–Carlson): düz bölümde ve yön değişiminde eğim sıfır; tekdüze veride işaret korunur", () => {
  assert.deepEqual(computeMonotoneTangents([{ x: 0, y: 0 }, { x: 10, y: 20 }]), [2, 2]);
  const m = computeMonotoneTangents(ZORLU[0]);
  assert.equal(m.length, ZORLU[0].length);
  assert.equal(m[0], 0, "düz başlangıç");
  assert.equal(m[1], 0, "sıfırdan kalkış: eğri sıfırın altına sarkmaz");
  assert.equal(m[3], 0, "tavana varış: eğri tavanı aşmaz");
  assert.equal(m[4], 0, "tepe (yön değişimi)");
  assert.ok(m[2] > 0 && m[5] < 0);
  for (const e of computeMonotoneTangents(ZORLU[1]).slice(1, -1)) assert.equal(e, 0, "zıplayan veride her ara düğüm yerel uçtur");
  const artan = computeMonotoneTangents([{ x: 0, y: 0 }, { x: 1, y: 1 }, { x: 2, y: 8 }, { x: 3, y: 9 }, { x: 4, y: 30 }]);
  for (const e of artan) assert.ok(e >= 0 && Number.isFinite(e));
});

test("eğri izi: her düğümden geçer; iki düğüm arasında komşu iki değerin dışına çıkmaz (taşma yok)", () => {
  for (const pts of ZORLU) {
    const { c, k } = yol();
    traceMonotoneCurve(c, pts, true);
    assert.deepEqual(k[0], ["M", pts[0].x, pts[0].y]);
    const egriler = k.slice(1);
    assert.equal(egriler.length, pts.length - 1);
    egriler.forEach((e, i) => {
      assert.equal(e[0], "C");
      const [, x1, y1, x2, y2, x, y] = e as [string, number, number, number, number, number, number];
      assert.deepEqual([x, y], [pts[i + 1].x, pts[i + 1].y], "eğri düğümde biter");
      const dx = pts[i + 1].x - pts[i].x;
      assert.ok(Math.abs(x1 - (pts[i].x + dx / 3)) < 1e-9 && Math.abs(x2 - (pts[i + 1].x - dx / 3)) < 1e-9, "denetim noktaları aralığın üçte birinde");
      const alt = Math.min(pts[i].y, pts[i + 1].y) - 1e-9, ust = Math.max(pts[i].y, pts[i + 1].y) + 1e-9;
      for (let t = 0; t <= 1; t += 0.05) { const v = bezier(pts[i].y, y1, y2, y, t); assert.ok(v >= alt && v <= ust, `taşma: ${v} ∉ [${alt}, ${ust}]`); }
    });
  }
  // moveToFirst = false: yol kesilmez, ilk düğüme çizgiyle bağlanır (dolgu ve şerit tek kapalı yol olur)
  const { c, k } = yol();
  traceMonotoneCurve(c, ZORLU[2], false);
  assert.deepEqual(k[0], ["L", 0, 0]);
  const bos = yol();
  traceMonotoneCurve(bos.c, [], true);
  assert.deepEqual(bos.k, []);
});

test("eğri değeri (evalMonotoneY): düğümde düğümün değeri, arada çizilen eğrinin değeri; uçların dışında uç değer", () => {
  for (const pts of ZORLU) {
    for (const p of pts) assert.ok(Math.abs(evalMonotoneY(pts, p.x) - p.y) < 1e-9);
    assert.equal(evalMonotoneY(pts, pts[0].x - 50), pts[0].y);
    assert.equal(evalMonotoneY(pts, pts[pts.length - 1].x + 50), pts[pts.length - 1].y);
    // çizilen Bézier ile aynı eğri: öncü nokta çizginin tam üstünde
    const { c, k } = yol();
    traceMonotoneCurve(c, pts, true);
    k.slice(1).forEach((e, i) => {
      const [, , y1, , y2, , y] = e as [string, number, number, number, number, number, number];
      for (let t = 0; t <= 1; t += 0.125) {
        const x = pts[i].x + (pts[i + 1].x - pts[i].x) * t;
        assert.ok(Math.abs(evalMonotoneY(pts, x) - bezier(pts[i].y, y1, y2, y, t)) < 1e-9, `x=${x}`);
      }
    });
  }
  assert.equal(evalMonotoneY([], 3), 0);
  assert.equal(evalMonotoneY([{ x: 0, y: 7 }], 3), 7);
});

test("teslim günü: program eğrisi her x'te kötümser ve iyimser eğrilerinin arasında kalır", () => {
  const pts = DATASETS.kgup.points, n = pts.length, blok = Math.floor((n - 1) / 4);
  const dugum = (al: (p: (typeof pts)[number]) => number): Pt[] => [{ x: 0, y: al(pts[0]) }, ...Array.from({ length: blok }, (_, b) => ({ x: Math.min(n - 1, b * 4 + 2), y: al(pts[b * 4]) })), { x: n - 1, y: al(pts[(blok - 1) * 4]) }];
  const ana = dugum((p) => p.kgup), ust = dugum((p) => p.kgupP90), alt = dugum((p) => p.kgupP10);
  assert.equal(ana.length, 17);
  for (let x = 0; x <= n - 1; x += 0.25) {
    const [a, u, l] = [evalMonotoneY(ana, x), evalMonotoneY(ust, x), evalMonotoneY(alt, x)];
    assert.ok(l - 1e-6 <= a && a <= u + 1e-6, `x=${x}: ${l} ≤ ${a} ≤ ${u}`);
    assert.ok(a >= 0 && u <= 96);
  }
});

test("yuvarlak köşeli kutu: yarıçap kutunun yarısını aşmaz; yol kapalıdır", () => {
  const { c, k } = yol();
  roundRectPath(c, 10, 20, 58, 20, 5);
  assert.deepEqual(k[0], ["B"]);
  assert.deepEqual(k[1], ["M", 15, 20]);
  assert.deepEqual(k[k.length - 1], ["Z"]);
  assert.equal(k.filter((x) => x[0] === "Q").length, 4);
  const hap = yol();
  roundRectPath(hap.c, 0, 0, 46, 18, 99);
  assert.deepEqual(hap.k[1], ["M", 9, 0], "yarıçap yüksekliğin yarısına iner (tam hap)");
  const kod = readFileSync(new URL("../../src/features/vitrin/grafikler/olcek.ts", import.meta.url), "utf8");
  for (const ad of ["computeMonotoneTangents", "traceMonotoneCurve", "evalMonotoneY", "roundRectPath"]) assert.ok(kod.includes(`export function ${ad}(`), ad);
  assert.doesNotMatch(kod, /window\.|document\.|from "react"/);
});
