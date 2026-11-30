/** K2S «Sürekli» — tek zaman serisi için yol üreticileri (01.12 görsel düzeltme direktifi).
 *  Değer = [t, t+1 sa) aralığının ORTALAMASI; damga aralık başı. Varsayılan gösterim: saatlik ortalamaları aralık ORTASINDA (t + 30 dk)
 *  doğrusal birleştiren görsel KILAVUZ — fiziksel anlık güç değil (lejant/okuma bunu söyler). Parçanın ilk ve son yarım saati, değeri
 *  aralık sınırına kadar yatay taşır (uydurma yok: o yarım saat zaten o aralığın ortalamasıdır). Kopuk/null saatte yol parçalanır.
 *  İsteğe bağlı analitik görünüm: basamak (aralık sınırlarında). Zaman ölçeği ms tabanlı (X(ms)); saf, DOM yok. */
import type { Satir } from "./veriHazirla";
import type { Parca } from "./yollar";

type Sec = (s: Satir) => number | null;
export type Xms = (ms: number) => number;
export type Yv = (v: number) => number;
const orta = (s: Satir): number => (s.t + s.bit) / 2;
const r1 = (v: number): number => Math.round(v * 10) / 10;

/** Doğrusal kılavuz çizgi: M X(t0),y0 L m0,y0 L m1,y1 … L mN,yN L X(bitN),yN */
export function kilavuzYolu(pc: Parca, f: Sec, X: Xms, Y: Yv): string {
  const ss = pc.satir; if (!ss.length) return "";
  let d = `M${r1(X(ss[0].t))},${Y(f(ss[0]) as number)}`;
  for (const s of ss) d += `L${r1(X(orta(s)))},${Y(f(s) as number)}`;
  const son = ss[ss.length - 1];
  return d + `L${r1(X(son.bit))},${Y(f(son) as number)}`;
}
/** Kılavuz bant poligonu: üst kenar ileri, alt kenar geri, Z. */
export function kilavuzBant(pc: Parca, alt: Sec, ust: Sec, X: Xms, Y: Yv): string {
  const ss = pc.satir; if (!ss.length) return "";
  let d = kilavuzYolu(pc, ust, X, Y);
  const son = ss[ss.length - 1];
  d += `L${r1(X(son.bit))},${Y(alt(son) as number)}`;
  for (let k = ss.length - 1; k >= 0; k--) d += `L${r1(X(orta(ss[k])))},${Y(alt(ss[k]) as number)}`;
  return d + `L${r1(X(ss[0].t))},${Y(alt(ss[0]) as number)}Z`;
}
/** Basamak (analitik görünüm): her değer [t, bit) boyunca yatay. */
export function basamakYolu(pc: Parca, f: Sec, X: Xms, Y: Yv): string {
  let d = "";
  pc.satir.forEach((s, k) => { const y = Y(f(s) as number); d += (k ? `V${y}` : `M${r1(X(s.t))},${y}`) + `H${r1(X(s.bit))}`; });
  return d;
}
export function basamakBant(pc: Parca, alt: Sec, ust: Sec, X: Xms, Y: Yv): string {
  let d = basamakYolu(pc, ust, X, Y);
  for (let k = pc.satir.length - 1; k >= 0; k--) d += `V${Y(alt(pc.satir[k]) as number)}H${r1(X(pc.satir[k].t))}`;
  return d + "Z";
}
/** Saatlik ortalama işaretleri (aralık ortası noktaları) — kılavuz görünümünde hangi noktaların VERİ olduğunu gösterir. */
export function ortaNoktalar(pc: Parca, f: Sec, X: Xms, Y: Yv): { x: number; y: number; i: number }[] {
  return pc.satir.map((s) => ({ x: r1(X(orta(s))), y: Y(f(s) as number), i: s.i }));
}
/** Saat etiketi adımı: piksel/saat'e göre 1/2/3/6/12/24 (etiket aralığı ≥ hedef px). */
export function saatAdimi(pxSaat: number, hedef = 44): number { return [1, 2, 3, 6, 12, 24].find((k) => k * pxSaat >= hedef) ?? 24; }
