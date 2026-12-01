/** K2 Teal — bugün ayrımı (direktif §4.2 «bugunAyrimi», A2): ölçülen = [gün başı, şimdi) · kalan = [şimdi, gün sonu).
 *  Devam eden saat KALANDADIR. Birleşik değer yalnız etiketli küçük puntoyla gösterilir; program tahmininin karma günlük toplamı
 *  bugün için büyük sayı OLMAZ. İddialar `kontrol` ile döner; pilot veride hepsi doğru olmalıdır (test). */
import type { Gun } from "./gunModeli";

export type BugunAyrimi = {
  olcBas: number; olcBit: number; kalanBas: number; kalanBit: number;
  gecmisSaat: number; olcSaat: number; eksik: number; kalanSaat: number;
  olculenKwh: number; kalanKwh: number | null; birlesikKwh: number | null;
  kontrol: Record<string, boolean>; tamam: boolean;
};

export function bugunAyrimi(d: Gun, simdi: number): BugunAyrimi | null {
  const gec = d.satirlar.filter((s) => s.gecmis), kal = d.satirlar.filter((s) => !s.gecmis);
  if (!gec.length && !kal.length) return null;
  const olc = gec.filter((s) => s.olculen != null);
  const olcBas = gec.length ? gec[0].t : simdi, olcBit = gec.length ? gec[gec.length - 1].bit : simdi;
  const kalanBas = kal.length ? kal[0].t : simdi, kalanBit = kal.length ? kal[kal.length - 1].bit : simdi;
  const kalanKwh = kal.length && kal.every((s) => s.p50 != null) ? kal.reduce((a, s) => a + (s.p50 as number), 0) : null;
  const olculenKwh = olc.reduce((a, s) => a + (s.olculen as number), 0);
  const kontrol = {
    "ölçülen bitişi = şimdi": !gec.length || olcBit === simdi,
    "kalan başlangıcı = şimdi": !kal.length || kalanBas === simdi,
    "devam eden saat kalanda": kal.some((s) => s.suruyor) && !gec.some((s) => s.suruyor),
    "çakışma yok": !gec.some((s) => kal.includes(s)),
    "kapsam = tüm gün": gec.length + kal.length === d.satirlar.length && d.satirlar.length === 24,
    "boşluk yok (ardışık saatler)": d.satirlar.every((s, k) => k === 0 || s.t === d.satirlar[k - 1].bit),
    "kalan saatlerde ölçüm yok": kal.every((s) => s.olculen == null),
  };
  return {
    olcBas, olcBit, kalanBas, kalanBit,
    gecmisSaat: gec.length, olcSaat: olc.length, eksik: gec.filter((s) => s.olcumBoslugu).length, kalanSaat: kal.length,   // eksik = gündüz ölçüm boşluğu (geçmiş gün başlığıyla aynı tanım)
    olculenKwh, kalanKwh, birlesikKwh: kalanKwh == null ? null : olculenKwh + kalanKwh,
    kontrol, tamam: Object.values(kontrol).every(Boolean),
  };
}
