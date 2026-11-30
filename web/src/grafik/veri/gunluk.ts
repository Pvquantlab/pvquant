/** Günlük zarf (D7/V1): saatlik görünümün çizdiği AYNI (kırpık ya da değil) seriden santral-tz günün tepe P50/P10/P90'ı.
 *  Kuyruktaki <6 örnekli gün düşer (sahte «sıfıra çöküş»); baştaki kısmî gün kalır. Sayı uydurulmaz. */
import type { TahminNoktasi } from "../tipler";
import { gunAnahtari, gunYaz, toMs } from "../olcek/zaman";

export type GunSatiri = { etiket: string; anahtar: string; ilkMs: number; sonMs: number; tepeP50: number; tepeP10: number | null; tepeP90: number | null; saat: number };

export function gunlukZarf(forecast: TahminNoktasi[], tz: string): GunSatiri[] {
  const rows: GunSatiri[] = [];
  for (const p of forecast) {
    const ms = toMs(p.ts);
    const anahtar = gunAnahtari(ms, tz);
    let son = rows[rows.length - 1];
    if (!son || son.anahtar !== anahtar) {
      son = { anahtar, etiket: gunYaz(ms, tz), ilkMs: ms, sonMs: ms, tepeP50: p.p50, tepeP10: p.p10 ?? null, tepeP90: p.p90 ?? null, saat: 1 };
      rows.push(son);
    } else {
      son.saat += 1; son.sonMs = ms; son.tepeP50 = Math.max(son.tepeP50, p.p50);
      son.tepeP10 = son.tepeP10 === null || p.p10 == null ? null : Math.max(son.tepeP10, p.p10);
      son.tepeP90 = son.tepeP90 === null || p.p90 == null ? null : Math.max(son.tepeP90, p.p90);
    }
  }
  while (rows.length > 1 && rows[rows.length - 1].saat < 6) rows.pop();
  return rows;
}
