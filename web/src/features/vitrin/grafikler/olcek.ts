/** Canlı grafiklerin ortak ölçek ve yol yardımcıları. Saf işlevler: veri üretmez, yalnız verilen noktaları tuval
 *  koordinatına çevirir ve SVG yolu yazar. Tuval sabit 1000 × 300 birimdir; SVG preserveAspectRatio="none" ile kutuya
 *  gerilir, çizgi kalınlığı vector-effect ile sabit kalır (her genişlikte keskin).
 *  Eğri monoton kübiktir (Fritsch–Carlson): noktalardan AYNEN geçer ve iki komşu değerin dışına çıkamaz — sıfırın altına
 *  ya da tavanın üstüne taşan «dalga» üretmez (bekçi: test/vitrin/grafik-olcek.test.ts). */
export const TUVAL_W = 1000;
export const TUVAL_H = 300;

export type Nokta = readonly [x: number, y: number];

const f = (v: number) => (Math.round(v * 10) / 10).toString();
export const sikistir = (v: number, alt = 0, ust = 1) => Math.min(ust, Math.max(alt, v));

/** Dikey ölçek: kurulu güce oran (0–1) → tuval y'si (0 tabanda, 1 tavanda). */
export const yOran = (oran: number) => (1 - oran) * TUVAL_H;

/** Monoton kübik eğrinin düğüm eğimleri. */
function egimler(d: readonly Nokta[]): number[] {
  const n = d.length;
  const m = d.slice(0, -1).map((p, i) => (d[i + 1][1] - p[1]) / (d[i + 1][0] - p[0]));
  const t = d.map((_, i) => (i === 0 ? m[0] : i === n - 1 ? m[n - 2] : m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2));
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i], b = t[i + 1] / m[i], s2 = a * a + b * b;
    if (s2 > 9) { const k = 3 / Math.sqrt(s2); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
  }
  return t;
}

/** Eğrinin «C» parçaları (başlangıç «M»si olmadan). */
function egriParcalari(d: readonly Nokta[]): string {
  if (d.length < 2) return "";
  const t = egimler(d);
  let yol = "";
  for (let i = 0; i < d.length - 1; i++) {
    const h = (d[i + 1][0] - d[i][0]) / 3;
    yol += ` C${f(d[i][0] + h)},${f(d[i][1] + t[i] * h)} ${f(d[i + 1][0] - h)},${f(d[i + 1][1] - t[i + 1] * h)} ${f(d[i + 1][0])},${f(d[i + 1][1])}`;
  }
  return yol;
}

/** Noktalardan geçen düzgün eğri. */
export function egriYolu(d: readonly Nokta[]): string {
  return d.length ? `M${f(d[0][0])},${f(d[0][1])}` + egriParcalari(d) : "";
}

/** Eğrinin altındaki alan (taban çizgisine kapanır). */
export function egriAlani(d: readonly Nokta[], taban = TUVAL_H): string {
  return d.length < 2 ? "" : `${egriYolu(d)} L${f(d[d.length - 1][0])},${f(taban)} L${f(d[0][0])},${f(taban)} Z`;
}

/** İki eğri arasındaki kapalı bant (üst sınır → alt sınır geri dönüş). */
export function bantAlani(ust: readonly Nokta[], alt: readonly Nokta[]): string {
  if (ust.length < 2 || alt.length < 2) return "";
  const geri = [...alt].reverse();
  return `${egriYolu(ust)} L${f(geri[0][0])},${f(geri[0][1])}${egriParcalari(geri)} Z`;
}

/** Çizilen eğrinin x konumundaki y değeri (aynı kübik; öncü nokta ve imleç eğrinin TAM üstünde durur). */
export function egriDegeri(d: readonly Nokta[], x: number): number {
  if (d.length === 0) return Number.NaN;
  if (x <= d[0][0]) return d[0][1];
  const son = d.length - 1;
  if (x >= d[son][0]) return d[son][1];
  const t = egimler(d);
  let i = 0;
  while (i < son - 1 && d[i + 1][0] < x) i++;
  const h = d[i + 1][0] - d[i][0], u = (x - d[i][0]) / h, u2 = u * u, u3 = u2 * u;
  return (2 * u3 - 3 * u2 + 1) * d[i][1] + (u3 - 2 * u2 + u) * h * t[i] + (-2 * u3 + 3 * u2) * d[i + 1][1] + (u3 - u2) * h * t[i + 1];
}

export type Basamak = readonly [x0: number, x1: number, y: number];

/** Saatlik basamak çizgisi: her dilim boyunca yatay, dilim sınırında dikey geçiş (eğik parça yok). */
export function basamakYolu(b: readonly Basamak[]): string {
  let yol = "";
  b.forEach(([x0, x1, y], i) => {
    yol += i === 0 ? `M${f(x0)},${f(y)}` : ` V${f(y)}`;
    yol += ` H${f(x1)}`;
  });
  return yol;
}

/** Basamaklı bant: her dilimde üst ve alt sınır arası dikdörtgen. Basamak çizgisi aynı dilim sınırlarını kullandığı için
 *  bandın dışına taşamaz (eğri bant + basamak çizgisi köşelerde taşıyordu). */
export function basamakAlani(ust: readonly Basamak[], alt: readonly Basamak[]): string {
  if (ust.length === 0 || ust.length !== alt.length) return "";
  let yol = "";
  ust.forEach(([x0, x1, y], i) => { yol += (i === 0 ? `M${f(x0)},${f(y)}` : ` V${f(y)}`) + ` H${f(x1)}`; });
  for (let i = alt.length - 1; i >= 0; i--) yol += ` V${f(alt[i][2])} H${f(alt[i][0])}`;
  return yol + " Z";
}

/** Sıfır uzunluklu çizgi: yuvarlak uçla ve sabit kalınlıkla çizilince, tuval gerilse de TAM daire olur (nokta imi). */
export const noktaYolu = (x: number, y: number) => `M${f(x)},${f(y)} h0`;

/** Yatay konum oranından (0–1) en yakın adım indeksi. */
export function indeksBul(oran: number, adet: number, ortala: boolean): number {
  const v = ortala ? Math.floor(oran * adet) : Math.round(oran * (adet - 1));
  return sikistir(v, 0, adet - 1);
}
