/** K2 Teal — Türkçe biçim (direktif §4.2 «bicim»): tr-TR Intl, NBSP + birim, eksi U+2212, aralık en çizgisi, gün «Paz 8 Kas»
 *  (Intl «8 Kas Paz» sırası formatToParts ile düzeltilir), gün sonu «24:00». Saat dilimi her çağrıda parametredir; sabit +3 YOK.
 *  DOM yok; node:test ile sınanır. Birim santral ölçeğine göre sabit seçilir (≥10 MW → MW/MWh, altı kW/kWh). */
export const NBSP = " ", EKSI = "−", TIRE = "–", SAAT_MS = 3_600_000;

export type Birim = { guc: "kW" | "MW"; enerji: "kWh" | "MWh"; bol: number; /** varsayılan ondalık (eski olcek/birim.ts kuralı: MW 1 · <10 kW 2 · kW 0) */ hane: number };
export function birimSec(olcekKw: number): Birim {
  if (olcekKw >= 10_000) return { guc: "MW", enerji: "MWh", bol: 1000, hane: 1 };
  if (olcekKw < 10) return { guc: "kW", enerji: "kWh", bol: 1, hane: 2 };
  return { guc: "kW", enerji: "kWh", bol: 1, hane: 0 };
}
/** Eksen/adım hanesi: tam sayı adım → 0, kesirli ≥0,1 → 1 (2,5 MW adımı «2,5 / 5,0 / 7,5»), aksi 2. */
export function adimHane(adim: number, b: Birim): number { const a = adim / b.bol; return Number.isInteger(a) ? 0 : a >= 0.1 ? 1 : 2; }

const NF = new Map<string, Intl.NumberFormat>();
function nf(min: number, max: number): Intl.NumberFormat {
  const k = `${min}/${max}`; let f = NF.get(k);
  if (!f) { f = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: min, maximumFractionDigits: max }); NF.set(k, f); }
  return f;
}
export function sayi(v: number, hane = 0): string { return nf(hane, hane).format(v).replace("-", EKSI); }
/** Güç (kW) → «150,0 MW» / «1.234 kW»; null → «–». */
export function guc(kw: number | null | undefined, b: Birim, hane = b.hane): string {
  return gucSayi(kw, b, hane) + (kw == null || !Number.isFinite(kw) ? "" : NBSP + b.guc);
}
export function gucSayi(kw: number | null | undefined, b: Birim, hane = b.hane): string {
  if (kw == null || !Number.isFinite(kw)) return TIRE;
  return sayi(kw / b.bol, hane);
}
/** Enerji (kWh) → «456,5 MWh» / «1.234 kWh»; null → «–». */
export function enerji(kwh: number | null | undefined, b: Birim, hane = b.hane): string {
  if (kwh == null || !Number.isFinite(kwh)) return TIRE;
  return sayi(kwh / b.bol, hane) + NBSP + b.enerji;
}
export function yuzde(x: number | null | undefined, hane = 0): string {
  return x == null || !Number.isFinite(x) ? TIRE : "%" + sayi(x * 100, hane);
}
/** İmli fark: «+12,3 MW» / «−4,0 MW» / «±0,0 MW». */
export function fark(kw: number, b: Birim, hane = b.hane): string {
  const m = sayi(Math.abs(kw) / b.bol, hane), sifir = Number(m.replace(",", ".")) === 0;   // denetim 01.12: işaret YUVARLANMIŞ değerden («−0,0» yazılmaz)
  const on = sifir ? "±" : kw > 0 ? "+" : EKSI;
  return on + m + NBSP + b.guc;
}

const DTF = new Map<string, Intl.DateTimeFormat>();
function dtf(tz: string, ad: string, o: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
  const k = tz + "|" + ad; let f = DTF.get(k);
  if (!f) { f = new Intl.DateTimeFormat("tr-TR", { timeZone: tz, ...o }); DTF.set(k, f); }
  return f;
}
export function saat(ms: number, tz: string): string {
  return dtf(tz, "saat", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(ms);
}
/** «13:00–14:00» (aralık başı + adım). */
export function aralik(ms: number, tz: string, adimMs = SAAT_MS): string { const b = saat(ms + adimMs, tz); return saat(ms, tz) + TIRE + (b === "00:00" ? "24:00" : b); }
/** Gün sonu sınırı «24:00» (bir sonraki günün 00:00'ı yerine). */
export function bitSaat(ms: number, gunBitMs: number, tz: string): string { return ms === gunBitMs ? "24:00" : saat(ms, tz); }
/** «Paz 8 Kas». */
export function gunKisa(ms: number, tz: string): string {
  const p = Object.fromEntries(dtf(tz, "gk", { weekday: "short", day: "numeric", month: "short" }).formatToParts(ms).map((x) => [x.type, x.value]));
  return `${p.weekday} ${p.day} ${p.month}`;
}
/** «8 Kasım Pazar». */
export function gunUzun(ms: number, tz: string): string { return dtf(tz, "gu", { weekday: "long", day: "numeric", month: "long" }).format(ms); }
export function gunAd(ms: number, tz: string): string { return dtf(tz, "ga", { weekday: "short" }).format(ms); }
/** «8 Kas». */
export function tarihKisa(ms: number, tz: string): string { return dtf(tz, "tk", { day: "numeric", month: "short" }).format(ms); }
/** Yerel takvim parçaları: gün anahtarı «2026-11-08», saat 0–23, dakika. */
export function yerel(ms: number, tz: string): { gun: string; saat: number; dakika: number } {
  const p = Object.fromEntries(dtf(tz, "parca", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(ms).map((x) => [x.type, x.value]));
  return { gun: `${p.year}-${p.month}-${p.day}`, saat: Number(p.hour) % 24, dakika: Number(p.minute) };
}
/** Yerel kesirli saat (ör. 07:18 → 7,3) — doğuş/batış ve Şimdi/yayın konumları için. */
export function kesirSaat(ms: number, tz: string): number { const y = yerel(ms, tz); return y.saat + y.dakika / 60; }
export const buyukHarf = (s: string): string => s.toLocaleUpperCase("tr-TR");
export const toMs = (ts: string): number => new Date(ts).getTime();
