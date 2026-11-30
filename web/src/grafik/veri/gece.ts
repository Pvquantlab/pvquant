/** Gece şeritleri: API'nin verdiği astronomik doğuş/batış çiftlerinden (UTC ISO) pencere içi [batış, ertesi doğuş] aralıkları.
 *  İstemci saat UYDURMAZ: çift yoksa şerit yok. Çıktı ızgara indeksi değil ms aralığıdır; kurucu en yakın hücreye oturtur. */
import type { GunesCifti } from "../tipler";
import { toMs } from "../olcek/zaman";

export function geceAraliklari(gunes: GunesCifti[] | undefined, basMs: number, bitMs: number): { basMs: number; bitMs: number }[] {
  if (!gunes || gunes.length === 0 || !(bitMs > basMs)) return [];
  const sirali = gunes.map((g) => ({ dogus: toMs(g.dogus), batis: toMs(g.batis) }))
    .filter((g) => Number.isFinite(g.dogus) && Number.isFinite(g.batis) && g.batis > g.dogus)
    .sort((a, b) => a.dogus - b.dogus);
  const out: { basMs: number; bitMs: number }[] = [];
  // pencere başı ile ilk doğuş arası (gece)
  if (sirali.length && sirali[0].dogus > basMs) out.push({ basMs, bitMs: Math.min(sirali[0].dogus, bitMs) });
  for (let i = 0; i < sirali.length; i++) {
    const b = sirali[i].batis, d = i + 1 < sirali.length ? sirali[i + 1].dogus : bitMs;
    const s = Math.max(b, basMs), e = Math.min(d, bitMs);
    if (e > s) out.push({ basMs: s, bitMs: e });
  }
  return out;
}
