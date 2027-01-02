/** K2 Teal — ölçek ve yerleşim (direktif §6; prototip `yerlesim()` davranışı). Eşik ÇİZİM ALANI genişliği W'dir.
 *  Eksen merdiveni 1/2/2,5/5 × 10ⁿ, tavan yarım adıma yuvarlanır (boş üst bant ≤ %10). Değerler aynı birimde; veri değişmez. */

export type Olcek = { adim: number; tavan: number; tik: number[] };
export function eksenAdimlari(maks: number, hedef = 5, tamTik = false): Olcek {
  const m = Math.max(maks, 1e-9), ham = m / hedef, us = Math.pow(10, Math.floor(Math.log10(ham)));
  const adim = [1, 2, 2.5, 5, 10].map((k) => k * us).find((a) => a >= ham) ?? 10 * us;
  const tavan = +(Math.ceil(m / (tamTik ? adim : adim / 2)) * (tamTik ? adim : adim / 2)).toPrecision(12);   // tamTik: üst ızgara çizgisi etiketli tik
  const tik: number[] = []; for (let v = 0; v <= tavan + 1e-9; v += adim) tik.push(+v.toPrecision(12));
  return { adim, tavan, tik };
}

/** AC sınırı ve eksen (26.12.2026): sınır, seri tepesi ona YAKLAŞTIĞINDA eksene alınır. Düşük üretimli günlerde (kış, kapalı hava) seri tepesi sınırın
 *  yarısının altındaysa eksen seriye göre ölçeklenir; sınır çizgisi çizilmez, değeri çizim alanının üst köşesine not olarak yazılır. Böylece sınır,
 *  ekseni en çok 2 kat büyütür (eskiden 205 MW'lık santralde 8 MW'lık eğri eksenin %4'üne sıkışıyordu). Seri sınırı aşıyorsa ikisi de eksendedir. */
export const AC_EKSEN_ESIGI = 0.5;
export function acEksende(acKw: number | null | undefined, seriTepesi: number): boolean {
  return acKw != null && acKw > 0 && seriTepesi >= acKw * AC_EKSEN_ESIGI;
}
/** Eksenin kapsaması gereken en büyük değer (kW): seri tepesi; sınır eksendeyse ikisinin büyüğü. En az 1 (boş seride sıfıra bölünmesin). */
export function eksenTepesi(acKw: number | null | undefined, seriTepesi: number): number {
  return Math.max(acEksende(acKw, seriTepesi) ? (acKw as number) : 0, seriTepesi, 1);
}

export type UfukTipi = "gunici" | "paneller";
export type Yerlesim = {
  W: number; dar: boolean; cols: number; gap: number; plotW: number; plotH: number;
  padT: number; altH: number; artGap: number; artH: number; hp: number; step: number;
};
/** W: çizim alanı genişliği; n: pencere saat sayısı. Prototip değerleri birebir (Ö1 reddedildi: ölçeğe yuvarlanmaz). */
export function yerlesim(W: number, tip: UfukTipi, n: number): Yerlesim {
  const dar = W < 600, gap = 16;
  const cols = tip === "gunici" || dar ? 1 : (W - 2 * gap) / 3 >= 300 ? 3 : 2;
  const plotW = Math.max(40, Math.floor((W - gap * (cols - 1)) / cols));
  const plotH = tip === "gunici" ? (dar ? 360 : W < 1000 ? 460 : 400) : dar ? 170 : cols === 3 ? 260 : 240;
  const padT = 46, altH = dar ? 18 : 20, artGap = 8, artH = dar ? 40 : 48;
  const hp = plotW / Math.max(1, n);
  const step = [1, 2, 3, 6].find((k) => k * hp >= (dar ? 36 : 40)) ?? 6;
  return { W, dar, cols, gap, plotW, plotH, padT, altH, artGap, artH, hp, step };
}
/** Saat sınırı → tam piksel (bütün öğeler aynı sınırı kullanır; yalnız görüntü nicelemesi ≤0,5 px). */
export const xOlcek = (L: Pick<Yerlesim, "hp">, pencereBas: number) => (h: number): number => Math.round((h - pencereBas) * L.hp);
export const yOlcek = (L: Pick<Yerlesim, "padT" | "plotH">, tavan: number) => (v: number): number => Math.round(L.padT + L.plotH - (v / tavan) * L.plotH);
