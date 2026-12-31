/** Canlı grafiklerin eğri ve yol yardımcıları. Saf işlevler: veri üretmez; yalnız verilen bağlama yol çizer.
 *  Referans telemetri tuvalinin eğri bölümünün birebir taşınmasıdır (işlev adları kaynakla aynı):
 *  Fritsch–Carlson monoton kübik eğri — düğümler arasında komşu iki değerin dışına çıkmaz (sıfırın altına sarkmaz,
 *  aralığın dışına taşmaz). Program eğrisi, altındaki ışık ve kötümser–iyimser şeridi aynı eğriyle çizilir. */
export interface Pt { x: number; y: number }
type Cizer = CanvasRenderingContext2D;

export function roundRectPath(c: Cizer, x: number, y: number, w: number, h: number, r: number) {
  const cr = Math.min(r, w / 2, h / 2);
  c.beginPath();
  c.moveTo(x + cr, y);
  c.lineTo(x + w - cr, y);
  c.quadraticCurveTo(x + w, y, x + w, y + cr);
  c.lineTo(x + w, y + h - cr);
  c.quadraticCurveTo(x + w, y + h, x + w - cr, y + h);
  c.lineTo(x + cr, y + h);
  c.quadraticCurveTo(x, y + h, x, y + h - cr);
  c.lineTo(x, y + cr);
  c.quadraticCurveTo(x, y, x + cr, y);
  c.closePath();
}

export function computeMonotoneTangents(pts: readonly Pt[]): number[] {
  const m = pts.length;
  const d = new Array<number>(m - 1);
  const tangents = new Array<number>(m).fill(0);
  for (let i = 0; i < m - 1; i++) {
    const dx = pts[i + 1].x - pts[i].x;
    d[i] = dx !== 0 ? (pts[i + 1].y - pts[i].y) / dx : 0;
  }
  tangents[0] = d[0];
  tangents[m - 1] = d[m - 2];
  for (let i = 1; i < m - 1; i++) {
    if (d[i - 1] * d[i] <= 0) {
      tangents[i] = 0;
    } else {
      tangents[i] = (d[i - 1] + d[i]) * 0.5;
    }
  }
  for (let i = 0; i < m - 1; i++) {
    if (Math.abs(d[i]) < 1e-6) {
      tangents[i] = 0;
      tangents[i + 1] = 0;
    } else {
      const a = tangents[i] / d[i];
      const b = tangents[i + 1] / d[i];
      const s = a * a + b * b;
      if (s > 9) {
        const tau = 3 / Math.sqrt(s);
        tangents[i] = tau * a * d[i];
        tangents[i + 1] = tau * b * d[i];
      }
    }
  }
  return tangents;
}

export function traceMonotoneCurve(c: Cizer, pts: readonly Pt[], moveToFirst: boolean) {
  if (pts.length < 2) return;
  const t = computeMonotoneTangents(pts);
  if (moveToFirst) c.moveTo(pts[0].x, pts[0].y);
  else c.lineTo(pts[0].x, pts[0].y);
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i];
    const p1 = pts[i + 1];
    const dx = (p1.x - p0.x) / 3;
    c.bezierCurveTo(
      p0.x + dx, p0.y + t[i] * dx,
      p1.x - dx, p1.y - t[i + 1] * dx,
      p1.x, p1.y,
    );
  }
}

/** Öncü noktanın pürüzsüz program eğrisine tam oturması için eğrinin x konumundaki y değeri. */
export function evalMonotoneY(pts: readonly Pt[], targetX: number): number {
  if (pts.length === 0) return 0;
  if (targetX <= pts[0].x) return pts[0].y;
  if (targetX >= pts[pts.length - 1].x) return pts[pts.length - 1].y;
  const tangents = computeMonotoneTangents(pts);
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i];
    const p1 = pts[i + 1];
    if (targetX >= p0.x && targetX <= p1.x) {
      const dx = p1.x - p0.x;
      const u = dx > 0 ? (targetX - p0.x) / dx : 0;
      const u2 = u * u;
      const u3 = u2 * u;
      const h00 = 2 * u3 - 3 * u2 + 1;
      const h10 = u3 - 2 * u2 + u;
      const h01 = -2 * u3 + 3 * u2;
      const h11 = u3 - u2;
      return h00 * p0.y + h10 * dx * tangents[i] + h01 * p1.y + h11 * dx * tangents[i + 1];
    }
  }
  return pts[pts.length - 1].y;
}
