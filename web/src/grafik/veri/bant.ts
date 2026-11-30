/** Belirsizlik bandı hazırlığı. Backend yuvalamayı garanti eder (p10≤p25≤p50≤p75≤p90); istemci yine DOĞRULAR: sırası bozuk ya da
 *  sayı olmayan nokta bantta çizilmez (null) ve sayılır — grafik sessizce yalan söylemez. Kırpık (p90 tavana dayalı) saatler
 *  işaretlenir: sıfır/ince bant orada kesinlik değil, tavan kesmesidir (U3, arka uç ac_power_band_sature ikizi). */
import type { TahminNoktasi } from "../tipler";

export type BantNoktasi = { alt: number | null; ust: number | null };
export type BantHazirlik = {
  dis: BantNoktasi[]; ic: BantNoktasi[];
  /** en az bir saatte dış/iç kantil var → seri ve lejant çizilir; eksik saatler null (TÜM-YA-DA-HİÇ DEĞİL — B2 P-4 bulgusu) */
  disVar: boolean; icVar: boolean;
  /** kantili olup sırası bozuk ya da negatif saatler (uydurma düzeltme yok) */
  tutarsiz: number;
  /** kantili hiç olmayan saatler (eski koşu / Mod A-B karışık arşiv) */
  bantsiz: number;
  kirpik: boolean[]; asim: boolean[];
};

const sayi = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

export function bantSature(p90: number | null | undefined, acKw: number | null): boolean {
  return acKw !== null && sayi(p90) && p90 >= acKw * (1 - 1e-9);
}

/** Tek noktanın bant tutarlılığı: dış bant için p10≤p50≤p90, iç için p10≤p25≤p50≤p75≤p90. */
export function bantTutarli(p: TahminNoktasi, ic: boolean): boolean {
  if (!sayi(p.p50) || p.p50 < 0) return false;
  if (!sayi(p.p10) || !sayi(p.p90) || p.p10 > p.p50 || p.p50 > p.p90 || p.p10 < 0) return false;
  if (!ic) return true;
  return sayi(p.p25) && sayi(p.p75) && p.p10 <= p.p25 && p.p25 <= p.p50 && p.p50 <= p.p75 && p.p75 <= p.p90;
}

export function bantHazirla(noktalar: (TahminNoktasi | null)[], acKw: number | null): BantHazirlik {
  const dolu = noktalar.filter((p): p is TahminNoktasi => !!p);
  const disVar = dolu.some((p) => sayi(p.p10) && sayi(p.p90));
  const icVar = disVar && dolu.some((p) => sayi(p.p25) && sayi(p.p75));
  let tutarsiz = 0, bantsiz = 0;
  const dis: BantNoktasi[] = [], ic: BantNoktasi[] = [], kirpik: boolean[] = [], asim: boolean[] = [];
  for (const p of noktalar) {
    if (!p) { dis.push({ alt: null, ust: null }); ic.push({ alt: null, ust: null }); kirpik.push(false); asim.push(false); continue; }
    const disYok = !(sayi(p.p10) && sayi(p.p90)), icYok = !(sayi(p.p25) && sayi(p.p75));
    const dOk = disVar && !disYok && bantTutarli(p, false);
    const iOk = icVar && !icYok && bantTutarli(p, true);
    if (disVar && disYok) bantsiz += 1;
    else if ((disVar && !dOk) || (icVar && !icYok && !iOk)) tutarsiz += 1;
    dis.push(dOk ? { alt: p.p10 as number, ust: p.p90 as number } : { alt: null, ust: null });
    ic.push(iOk ? { alt: p.p25 as number, ust: p.p75 as number } : { alt: null, ust: null });
    const asimVar = acKw !== null && (p.p50 > acKw || (sayi(p.p90) && p.p90 > acKw));
    asim.push(asimVar);
    kirpik.push(!asimVar && bantSature(p.p90, acKw));
  }
  return { dis, ic, disVar, icVar, tutarsiz, bantsiz, kirpik, asim };
}
