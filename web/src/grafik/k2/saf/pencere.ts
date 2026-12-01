/** K2 Teal — ortak gündüz penceresi (direktif §4.2 «pencere»):
 *  bas = min(06, sıfırdan büyük ilk değer saati, ⌊doğuş⌋) · bit = max(19, son sıfırdan büyük değer saati + 1, ⌈batış⌉).
 *  «Değer» = p10…p90, ölçülen (herhangi biri > 0). Kuralla sıfırdan büyük her saat pencereye girer; dışarıda > 0 değer kalması
 *  HATA sayılır (Ö8 varsayılanı: genişletilmez, kaydedilir, test düşer). Gizlenen saatler yalnız gece sıfırlarıdır. */
import type { Satir, Veri } from "./veriHazirla";

export type Pencere = { bas: number; bit: number; n: number; gizliSaat: number; sifirDisi: number };

export const degerVar = (s: Satir): boolean => [s.p10, s.p25, s.p50, s.p75, s.p90, s.olculen].some((v) => v != null && v > 0);

export function pencereKur(v: Veri, satirlar: Satir[] = v.satir): Pencere {
  let bas = 6, bit = 19;
  for (const s of satirlar) if (degerVar(s)) { bas = Math.min(bas, s.saat); bit = Math.max(bit, s.saat + 1); }
  const gunler = new Set(satirlar.map((s) => s.gun));
  for (const g of v.gunes) if (gunler.has(g.gun)) { bas = Math.min(bas, Math.floor(g.dogusSaat)); bit = Math.max(bit, Math.ceil(g.batisSaat)); }
  bas = Math.max(0, bas); bit = Math.min(24, bit);
  const disarida = satirlar.filter((s) => s.saat < bas || s.saat >= bit);
  const sifirDisi = disarida.filter(degerVar).length;
  return { bas, bit, n: bit - bas, gizliSaat: disarida.length, sifirDisi };
}
