/** K2 Teal — metin sığdırma (direktif §6 «metinler ölçülerek sığdırılır, kesilmez; sığmazsa önceden tanımlı kısa varyanta geçilir»).
 *  Ölçüm işlevi dışarıdan verilir (bileşen canvas measureText kullanır; saf katman DOM'a dokunmaz). */
export type Parca = { t: string; cls: string; font: string; ara: number };
export type Gen = (metin: string, font: string) => number;
export const P = (t: string, cls: string, font: string, ara = 6): Parca => ({ t, cls, font, ara });

export type Yerlesmis = { parca: Parca; x: number }[];
/** Sığan ilk varyantı seçer ve x konumlarını verir; hiçbiri sığmazsa boş. */
export function secVaryant(varyantlar: Parca[][], gen: Gen, Wmax: number): Yerlesmis {
  for (const v of varyantlar) {
    let x = 0; const out: Yerlesmis = [];
    for (const p of v) { x += p.ara; out.push({ parca: p, x: Math.round(x) }); x += gen(p.t, p.font); }
    if (x <= Wmax - 1) return out;
  }
  return [];
}
