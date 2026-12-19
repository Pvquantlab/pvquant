/** K2 Teal — 15 gün şeridi verisi (direktif §2, §5.2 «Σ saatlik bant (üst sınır yaklaşımı)»): saatlik seriden yerel gün başına
 *  Σ saatlik P10…P90 (kWh; günün HER saatinde ilgili kantil varsa, yoksa null — toplanan kantiller günlük kantil DEĞİLDİR) ve ölçülen toplam
 *  (geçmiş günlerde; eksik saat sayısıyla). Bugün: ölçülen şimdiye kadar + kalan Σ P50 ayrı. Kısmi gün (pencerede 24 saati olmayan) işaretlenir. */
import type { Satir, Veri } from "./veriHazirla";

export type GunlukGun = {
  k: number; gun: string; bas: number; bit: number; ms: number; saatSayisi: number; kismi: boolean;
  gecmis: boolean; bugun: boolean;
  p10: number | null; p25: number | null; p50: number | null; p75: number | null; p90: number | null;
  bantVar: boolean; icBantVar: boolean;
  olculen: number | null; olcumSaat: number; eksikOlcum: number;
  /** ölçümü olan saatlerde Σ P50 (kWh): kısmi ölçümle fark bununla alınır, tam gün Σ P50 ile değil (denetim 01.12) */
  p50Eslesen: number | null;
  /** bugün: ölçülen şimdiye kadar (kWh) ve kalan Σ P50 (kWh) */
  olculenSimdiyeKadar: number | null; kalanP50: number | null;
  /** K8.2 (19.12.2026): bugün, geçmiş saatlerden ÖLÇÜMÜ OLMAYANLARIN Σ P50'si (kWh) ve saat sayısı — sütunda taralı «geçmiş saat P50 (ölçüm yok)»;
   *  ölçülen değildir, toplamlara EKLENMEZ (K1: gün toplamı «hesaplanamadı» kuralı değişmez) */
  eksikGecmisP50: number | null; eksikGecmisSaat: number;
  /** program/geçmiş tahmin mi: günün tüm saatleri geçmişteyse */
  gecmisTahmin: boolean;
  /** dilim sınırı artefaktı: kısmi uç gün ve pencerede sıfırdan büyük hiçbir değer yok (gece kırpığı) — GERÇEK sıfır tahmin günü değildir (tam gün) */
  sinirArtefakti: boolean;
};

const topla = (ss: Satir[], f: (s: Satir) => number | null): number | null => (ss.length && ss.every((s) => f(s) != null) ? ss.reduce((a, s) => a + (f(s) as number), 0) : null);

export function gunlukSerit(v: Veri): GunlukGun[] {
  const gunMap = new Map<string, Satir[]>();
  for (const s of v.satir) { if (!gunMap.has(s.gun)) gunMap.set(s.gun, []); (gunMap.get(s.gun) as Satir[]).push(s); }
  return [...gunMap.entries()].map(([gun, ss], k) => {
    const bas = ss[0].t, bit = ss[ss.length - 1].bit, bugun = bas <= v.simdi && v.simdi < bit, gecmis = bit <= v.simdi;
    const takvimBas = bas - ss[0].saat * 3_600_000;   // gün etiketi takvim gününden (kısmi günde ilk satır öğleden sonra olabilir)
    const olc = ss.filter((s) => s.olculen != null);
    const gec = ss.filter((s) => s.gecmis), kal = ss.filter((s) => !s.gecmis);
    const p10 = topla(ss, (s) => s.p10), p90 = topla(ss, (s) => s.p90), p25 = topla(ss, (s) => s.p25), p75 = topla(ss, (s) => s.p75);
    return {
      k, gun, bas, bit, ms: takvimBas + 12 * 3_600_000, saatSayisi: ss.length, kismi: ss[0].saat > 0 || ss[ss.length - 1].saat < 23 || ss.length < 24, gecmis, bugun,
      p10, p25, p50: topla(ss, (s) => s.p50), p75, p90,
      bantVar: p10 != null && p90 != null, icBantVar: p25 != null && p75 != null,
      olculen: gecmis && olc.length ? olc.reduce((a, s) => a + (s.olculen as number), 0) : null,
      olcumSaat: olc.length, eksikOlcum: ss.filter((s) => s.olcumBoslugu).length,
      p50Eslesen: gecmis && olc.length ? topla(olc, (s) => s.p50) : null,
      olculenSimdiyeKadar: bugun ? gec.filter((s) => s.olculen != null).reduce((a, s) => a + (s.olculen as number), 0) : null,
      kalanP50: bugun ? topla(kal, (s) => s.p50) : null,
      eksikGecmisP50: bugun ? topla(gec.filter((s) => s.olculen == null && s.p50 != null), (s) => s.p50) : null,
      eksikGecmisSaat: bugun ? gec.filter((s) => s.olculen == null).length : 0,
      gecmisTahmin: gecmis,
      sinirArtefakti: ss.length < 24 && !ss.some((s) => [s.p10, s.p25, s.p50, s.p75, s.p90, s.olculen].some((x) => x != null && x > 0)),
    };
  });
}
