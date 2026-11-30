/** Birim ölçeği — kW (ortalama güç) ↔ kWh (saatlik enerji) dönüşümü YALNIZ veri katmanında; burada yalnız biçim.
 *  Birim santralin ÖLÇEĞİNE göre sabit seçilir (karne/enerjiTr ile aynı eşik: 10 MW), değere göre satır satır değişmez.
 *  TR biçim: binlik nokta, ondalık virgül, tipografik eksi (U+2212), «—» = veri yok (sıfır uydurulmaz). */
import { sayiBicimi } from "../../lib/bicim";

export type GucBirimi = { ad: "kW" | "MW"; bol: number; eksenHane: number; degerHane: number };

/** Santral ölçeğinden (AC tavanı ya da seri tepesi, kW) sabit güç birimi. */
export function gucBirimi(olcekKw: number): GucBirimi {
  if (olcekKw >= 10_000) return { ad: "MW", bol: 1000, eksenHane: 1, degerHane: 2 };
  if (olcekKw < 10) return { ad: "kW", bol: 1, eksenHane: 2, degerHane: 2 };
  return { ad: "kW", bol: 1, eksenHane: 0, degerHane: 0 };
}
export function sayiYaz(v: number, hane: number): string {
  return sayiBicimi("tr-TR", { minimumFractionDigits: hane, maximumFractionDigits: hane })
    .format(Number(v.toFixed(hane))).replace(/^-/, "−");
}
/** Değer (kW) → birimli metin; null → «—» (birimsiz). */
export function gucYaz(kw: number | null | undefined, b: GucBirimi, birimli = true): string {
  if (kw == null || !Number.isFinite(kw)) return "—";
  const s = sayiYaz(kw / b.bol, b.degerHane);
  return birimli ? `${s} ${b.ad}` : s;
}
/** Eksen etiketi (ölçek biriminde). */
export function eksenDegeriYaz(deger: number, b: GucBirimi, araligaGore?: number): string {
  const hane = araligaGore == null ? b.eksenHane : araligaGore >= 1 ? 0 : araligaGore >= 0.1 ? 1 : 2;
  return sayiYaz(deger, hane);
}
/** Enerji (kWh) → «101.478 kWh» / «1,2 MWh» (parcalar.enerjiTr kuralı; React bağımlılığı olmasın diye burada). */
export function enerjiYaz(kwh: number | null | undefined): string {
  if (kwh == null || !Number.isFinite(kwh)) return "—";
  return Math.abs(kwh) < 10_000 ? `${sayiYaz(kwh, 0)} kWh` : `${sayiYaz(kwh / 1000, 1)} MWh`;
}
/** Yüzde: «−%8,4» / «+%2,1» (lib/bicim.yuzdeTr ile aynı kural, işaretli). */
export function yuzdeYaz(v: number | null | undefined, hane = 1): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const n = Number(Math.abs(v).toFixed(hane));
  const on = v < 0 && n !== 0 ? "−" : v > 0 && n !== 0 ? "+" : "";
  return `${on}%${sayiYaz(n, hane)}`;
}
/** Eksen merdiveni: v2.360'ın 1/2/5 × 10ⁿ merdiveni 12 MW'lık santralde tavanı 20 MW'a atıp çizim alanının %40'ını boş bırakıyordu
 *  (29.11 ÖNCE karesi). İnce basamak (1 · 1,2 · 1,5 · 2 · 2,5 · 3 · 4 · 5 · 6 · 8 · 10) × 10ⁿ, 4–6 ızgara çizgisi; en küçük santral dahil.
 *  Girdi ve çıktı AYNI birimde; veri değerleri değişmez. */
const BASAMAK: [number, number][] = [[1, 0.2], [1.2, 0.3], [1.5, 0.5], [2, 0.5], [2.5, 0.5], [3, 0.5], [4, 1], [5, 1], [6, 1], [8, 2], [10, 2]];
export function eksenMerdiveni(enBuyuk: number): { tavan: number; aralik: number } {
  const hedef = Math.max(enBuyuk * 1.05, 1e-3);
  const kat = Math.pow(10, Math.floor(Math.log10(hedef)));
  const mant = hedef / kat;
  const [b, a] = BASAMAK.find(([t]) => mant <= t + 1e-9) ?? [10, 2];
  return { tavan: +(b * kat).toPrecision(12), aralik: +(a * kat).toPrecision(12) };
}
