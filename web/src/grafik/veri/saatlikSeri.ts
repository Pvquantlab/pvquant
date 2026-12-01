/** Saatlik seri ızgarası (G3-A, 21.11 kuralı korunur): seyrek seri kategori ekseninde geceyi sıkıştırmasın diye eksen ADIM aralıklı
 *  sürekli ızgaradır (adım = serideki en küçük aralık, en çok 1 saat); eksik saatler null — istemci veri UYDURMAZ (çizgi/bant kesik,
 *  tooltip «—»). Adım 1 dk'dan küçükse ya da ızgara 2000 hücreyi aşarsa (kayık ts) ya da noktalar ızgaraya oturmuyorsa ham sıra korunur. */
import type { TahminNoktasi } from "../tipler";
import { SAAT_MS, toMs } from "../olcek/zaman";

export type Izgara = {
  zamanMs: number[];
  noktalar: (TahminNoktasi | null)[];
  adimMs: number;
  /** true: düzenli ızgara (eksik saatler null); false: ham sıra (düzensiz/kayık zaman damgaları) */
  duzenli: boolean;
  eksikSaat: number;
};

export function izgaraKur(forecast: TahminNoktasi[]): Izgara {
  const hamMs = forecast.map((p) => toMs(p.ts));
  if (hamMs.length === 0) return { zamanMs: [], noktalar: [], adimMs: SAAT_MS, duzenli: true, eksikSaat: 0 };
  let adim = SAAT_MS;
  for (let i = 1; i < hamMs.length; i++) { const d = hamMs[i] - hamMs[i - 1]; if (d > 0 && d < adim) adim = d; }
  const makul = adim >= 60_000 && (hamMs[hamMs.length - 1] - hamMs[0]) / adim <= 2000;
  const sirali = hamMs.every((v, i) => (i === 0 || v > hamMs[i - 1]) && Number.isFinite(v));
  if (makul && sirali) {
    const byMs = new Map(forecast.map((p) => [toMs(p.ts), p]));
    const zamanMs: number[] = []; const noktalar: (TahminNoktasi | null)[] = [];
    for (let t = hamMs[0]; t <= hamMs[hamMs.length - 1]; t += adim) { zamanMs.push(t); noktalar.push(byMs.get(t) ?? null); }
    const dolu = noktalar.filter(Boolean).length;
    if (dolu === forecast.length) return { zamanMs, noktalar, adimMs: adim, duzenli: true, eksikSaat: noktalar.length - dolu };
  }
  return { zamanMs: hamMs, noktalar: forecast.slice(), adimMs: adim, duzenli: false, eksikSaat: 0 };
}

/** Gerçekleşen ölçümleri ızgaraya oturtur (en yakın örnek; adımın yarısından uzak ölçüm alınmaz — uydurma yok). */
export function gercekHizala(zamanMs: number[], gercek: { ts: string; kw: number }[], adimMs: number): (number | null)[] {
  const out: (number | null)[] = new Array(zamanMs.length).fill(null);
  if (zamanMs.length === 0) return out;
  for (const g of gercek) {
    const ms = toMs(g.ts);
    if (!Number.isFinite(ms) || !Number.isFinite(g.kw)) continue;
    let en = 0, enD = Infinity;
    for (let i = 0; i < zamanMs.length; i++) { const d = Math.abs(zamanMs[i] - ms); if (d < enD) { enD = d; en = i; } }
    if (enD <= adimMs / 2) out[en] = g.kw;
  }
  return out;
}
