/** K2 Teal — gün modeli (direktif §2.4, §4.2): yerel güneş günü başına bir panel. Σ saatlik P50 günlük TOPLAMDIR (medyan değil);
 *  ölçülen toplam eksik saat varsa «≥» ile; tepe saati veriden (sabit «öğlen» yok); kısmi gün = pencerede 24 saati olmayan gün. */
import type { Gunes, Satir, Veri } from "./veriHazirla";
import type { Pencere } from "./pencere";

export type Gun = {
  k: number; gun: string; bas: number; bit: number;
  /** takvim günü sınırları (yerel 00:00 ve ertesi 00:00) */
  takvimBas: number; takvimBit: number;
  satirlar: Satir[];
  /** pencere içindeki saatler */
  pen: Satir[];
  bugun: boolean; kismi: boolean; tamamenGecmis: boolean; tamamenGelecek: boolean;
  gunesK: Gunes | null;
  eksikOlcum: number; veriBasSaat: number; veriBitSaat: number;
  /** takvim gününde seride hiç olmayan saat sayısı (arşiv boşluğu; çizimde kopuk) */
  eksikSaat: number;
  tepe: Satir | null; olcVar: boolean;
  /** Σ saatlik P50 (kWh); herhangi bir saatte P50 yoksa null */
  p50Kwh: number | null;
  olculenKwh: number | null; olculenSaat: number;
};

const tepeBul = (ss: Satir[]): Satir | null => ss.filter((s) => s.p50 != null && s.p50 > 0).reduce<Satir | null>((a, s) => (a == null || (s.p50 as number) > (a.p50 as number) ? s : a), null);

export function gunleriKur(v: Veri, p: Pencere, satirlar: Satir[] = v.satir): Gun[] {
  const gunMap = new Map<string, Satir[]>();
  for (const s of satirlar) { if (!gunMap.has(s.gun)) gunMap.set(s.gun, []); (gunMap.get(s.gun) as Satir[]).push(s); }
  return [...gunMap.entries()].map(([gun, ss], k) => {
    const bas = ss[0].t, bit = ss[ss.length - 1].bit, takvimBas = bas - ss[0].saat * 3_600_000, takvimBit = takvimBas + 24 * 3_600_000;
    const bugun = bas <= v.simdi && v.simdi < bit;
    const olc = ss.filter((s) => s.olculen != null);
    const eksikSaat = ss[ss.length - 1].saat + 1 - ss[0].saat - ss.length;   // seride hiç olmayan iç saat
    const p50Tam = eksikSaat === 0 && ss.every((s) => s.p50 != null);   // eksik saatli günün Σ P50'si yazılmaz (toplam değil)
    return {
      k, gun, bas, bit, takvimBas, takvimBit, satirlar: ss, pen: ss.filter((s) => s.saat >= p.bas && s.saat < p.bit),
      bugun, kismi: ss[0].saat > 0 || ss[ss.length - 1].saat < 23, tamamenGecmis: bit <= v.simdi, tamamenGelecek: bas >= v.simdi,
      gunesK: v.gunesGun.get(gun) ?? null,
      eksikOlcum: ss.filter((s) => s.olcumBoslugu).length,
      eksikSaat,
      veriBasSaat: ss[0].saat, veriBitSaat: ss[ss.length - 1].saat + 1,
      tepe: tepeBul(bugun ? ss.filter((s) => !s.gecmis) : ss),
      olcVar: olc.length > 0,
      p50Kwh: p50Tam ? ss.reduce((a, s) => a + (s.p50 as number), 0) : null,
      olculenKwh: olc.length ? olc.reduce((a, s) => a + (s.olculen as number), 0) : null,
      olculenSaat: olc.length,
    };
  });
}
