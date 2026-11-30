/** Zaman ölçeği — depolama UTC, görüntü santral saat dilimi (Europe/Istanbul; TR'de DST yok ama her şey tz-güvenli Intl ile).
 *  Damga ARALIK BAŞIDIR: «14:00» = 14:00–15:00 ortalama; tooltip başlığı bunu açık yazar. DOM/ECharts yok — birim testli. */
import { tarihBicimi } from "../../lib/bicim";

export const SAAT_MS = 3_600_000;
export const toMs = (ts: string): number => new Date(ts).getTime();

export function tzSaat(ms: number, tz: string): number {
  return Number(tarihBicimi("en-GB", { timeZone: tz, hour: "2-digit", hourCycle: "h23" }).format(new Date(ms)));
}
export function gunAnahtari(ms: number, tz: string): string {
  return tarihBicimi("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
}
export function saatYaz(ms: number, tz: string): string {
  return tarihBicimi("tr-TR", { timeZone: tz, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(ms));
}
export function gunYaz(ms: number, tz: string): string {
  return tarihBicimi("tr-TR", { timeZone: tz, day: "numeric", month: "short" }).format(new Date(ms));
}
/** «28 Kas 20:00» — künye/tooltip tam zamanı. */
export function tamZamanYaz(ms: number, tz: string): string {
  return `${gunYaz(ms, tz)} ${saatYaz(ms, tz)}`;
}
/** Eksen etiketi: gün başında «29 Kas», aksi hâlde «14:00». */
export function eksenEtiketi(ms: number, tz: string): string {
  return tzSaat(ms, tz) === 0 ? gunYaz(ms, tz) : saatYaz(ms, tz);
}
/** Tooltip başlığı: «29 Kas 14:00–15:00» (aralık başı + adım). */
export function aralikBasligi(ms: number, adimMs: number, tz: string): string {
  return `${gunYaz(ms, tz)} ${saatYaz(ms, tz)}–${saatYaz(ms + adimMs, tz)}`;
}
/** Gün sınırı indeksleri (yerel 00:00 örnekleri). */
export function gunSiniriIndeksleri(zamanMs: number[], tz: string): number[] {
  const out: number[] = [];
  for (let i = 0; i < zamanMs.length; i++) if (tzSaat(zamanMs[i], tz) === 0) out.push(i);
  return out;
}
/** Eksen etiketi seyreltme: ≤96 örnek → her 6 saat, üstü → yalnız gün başı; dar ekranda 48+ örnekte gün başı. */
export function etiketGoster(ms: number, tz: string, n: number, dar: boolean): boolean {
  const h = tzSaat(ms, tz);
  if (n > 100 || (dar && n > 50)) return h === 0;   // 72 sa (97 örnek) hâlâ saat etiketli; 7g (169+) yalnız gün başı
  return dar ? h % 12 === 0 : h % 6 === 0;
}
/** «Çar 2 Ara» — ikinci eksen gün etiketi (OCF/Amperon gün adı dili). */
export function gunHaftaYaz(ms: number, tz: string): string {
  return tarihBicimi("tr-TR", { timeZone: tz, weekday: "short", day: "numeric", month: "short" }).format(new Date(ms)).replace(",", "");
}
