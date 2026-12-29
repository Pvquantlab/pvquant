import type { EgriNoktasi } from "./numuneGun";

/** Örnek gün eğrilerinin SVG yolları (29.12.2026 referans katmanı) — hero grafik kartı ve ürün kartlarındaki küçük eğriler
 *  aynı işlevleri kullanır; veri tek kaynaktan (numuneGun.ts), burada sayı üretilmez.
 *  Koordinat uzayı sabit 1000 × 300; SVG preserveAspectRatio="none" ile kutuya gerilir, çizgiler vector-effect ile incelmez.
 *  Damga sözleşmesi (v2.382): değer saat ortalamasıdır, nokta saat ORTASINDA çizilir (saat + 0,5). */
export const EGRI_W = 1000;
export const EGRI_H = 300;
/** Yatay eksen 05:00–20:00 (19:00 değeri 19,5'te biter); dikey eksen kurulu güce oran, tavan 1 (referanstaki gibi en üst
 *  eksen etiketi çizim alanının üst kenarındadır; örnek günün en yüksek değeri 0,9444 — tavanı aşan nokta yok). */
export const SAAT_BAS = 5;
export const SAAT_SON = 20;
const TAVAN = 1;

export const xSaat = (saat: number) => ((saat - SAAT_BAS) / (SAAT_SON - SAAT_BAS)) * EGRI_W;
export const yOran = (oran: number) => (1 - oran / TAVAN) * EGRI_H;
const f = (v: number) => v.toFixed(1);

type Alan = "p10" | "p50" | "p90" | "gercek";
type Nokta = readonly [number, number];

/** Monoton kübik eğri (Fritsch–Carlson): noktalar arasında aşma üretmez; değerler saat noktalarından AYNEN geçer. */
function monotonC(d: readonly Nokta[]): string {
  const n = d.length;
  if (n < 2) return "";
  const m = d.slice(0, -1).map((p, i) => (d[i + 1][1] - p[1]) / (d[i + 1][0] - p[0]));
  const t = d.map((_, i) => (i === 0 ? m[0] : i === n - 1 ? m[n - 2] : m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2));
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i], b = t[i + 1] / m[i], s2 = a * a + b * b;
    if (s2 > 9) { const k = 3 / Math.sqrt(s2); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
  }
  let yol = "";
  for (let i = 0; i < n - 1; i++) {
    const h = (d[i + 1][0] - d[i][0]) / 3;
    yol += ` C${f(d[i][0] + h)},${f(d[i][1] + t[i] * h)} ${f(d[i + 1][0] - h)},${f(d[i + 1][1] - t[i + 1] * h)} ${f(d[i + 1][0])},${f(d[i + 1][1])}`;
  }
  return yol;
}

const dizi = (g: readonly EgriNoktasi[], alan: Alan): Nokta[] => g.map((p) => [xSaat(p.saat + 0.5), yOran(p[alan])] as const);

/** Düz eğri (tahmin ya da gerçekleşen). */
export function cizgiYolu(g: readonly EgriNoktasi[], alan: "p50" | "gercek"): string {
  const d = dizi(g, alan);
  return `M${f(d[0][0])},${f(d[0][1])}` + monotonC(d);
}

/** İyimser–kötümser aralık bandı (P10–P90 arası kapalı alan). */
export function bantYolu(g: readonly EgriNoktasi[]): string {
  const ust = dizi(g, "p90"), alt = [...dizi(g, "p10")].reverse();
  return `M${f(ust[0][0])},${f(ust[0][1])}` + monotonC(ust) + ` L${f(alt[0][0])},${f(alt[0][1])}` + monotonC(alt) + " Z";
}

/** Saatlik değer basamağı (genel): her saat dilimi boyunca değer yatay, saat başında dikey geçiş. Girdi [saat, oran]. */
export function adimYolu(d: readonly (readonly [saat: number, oran: number])[]): string {
  let yol = "";
  d.forEach(([saat, oran], i) => {
    const y = f(yOran(oran));
    yol += i === 0 ? `M${f(xSaat(saat))},${y}` : ` V${y}`;
    yol += ` H${f(xSaat(saat + 1))}`;
  });
  return yol;
}

/** Saatlik program basamakları: her saat dilimi boyunca tahminin beklenen değeri (yatay), saat başında dikey geçiş. */
export function basamakYolu(g: readonly EgriNoktasi[]): string {
  return adimYolu(g.map((p) => [p.saat, p.p50] as const));
}

/** Saatlik fark blokları (gerçekleşen − program): her saat diliminde İKİ BASAMAK ARASINDAKİ dikdörtgen, dilimin tam
 *  genişliğinde — blok üstte ve altta iki basamak çizgisine tam oturur (çizgi bloğun içinden çapraz geçmez).
 *  Eksik üretim (gerçekleşen < program) ve fazla üretim (gerçekleşen > program) ayrı yol; eşit saatte blok yok. */
export function farkBloklari(d: readonly { saat: number; program: number; gercek: number }[]): { eksik: string; fazla: string } {
  let eksik = "", fazla = "";
  for (const p of d) {
    if (p.gercek === p.program) continue;
    const x0 = xSaat(p.saat), x1 = xSaat(p.saat + 1);
    const ust = Math.min(yOran(p.gercek), yOran(p.program)), alt = Math.max(yOran(p.gercek), yOran(p.program));
    const kutu = `M${f(x0)},${f(ust)} H${f(x1)} V${f(alt)} H${f(x0)} Z `;
    if (p.gercek < p.program) eksik += kutu; else fazla += kutu;
  }
  return { eksik: eksik.trim(), fazla: fazla.trim() };
}

/** Tablo ve lejant yüzdesi: tek ondalık, Türkçe virgül. */
export const yuzde1 = (v: number) => "%" + (v * 100).toFixed(1).replace(".", ",");
