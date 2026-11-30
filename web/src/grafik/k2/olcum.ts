/** K2 Teal — metin genişliği ölçümü (canvas measureText; önbellekli). Saf katman DOM'a dokunmaz; bu modül bileşen tarafındadır.
 *  Punto jetonları §6: etiket 600 12 · değer 600 20 · ipucu 600 14 · eksen 400 12 (dar 11) · gövde 400 13. */
import type { Gen } from "./saf/sigdir";

export type Fontlar = { etiket: string; deger: string; ipucu: string; eksen: string; eksenDar: string; govde: string; baslik: string; gun: string };
export function fontlarKur(aile: string): Fontlar {
  return { etiket: `600 12px ${aile}`, deger: `600 20px ${aile}`, ipucu: `600 14px ${aile}`, eksen: `400 12px ${aile}`, eksenDar: `400 11px ${aile}`, govde: `400 13px ${aile}`, baslik: `600 16px ${aile}`, gun: `600 13px ${aile}` };
}
export function genKur(): { gen: Gen; sifirla: () => void } {
  let ctx: CanvasRenderingContext2D | null = null;
  let onb = new Map<string, Map<string, number>>(), sonFont = "";
  const gen: Gen = (t, font) => {
    if (!ctx) { try { ctx = document.createElement("canvas").getContext("2d"); } catch { ctx = null; } }
    if (!ctx) return t.length * 7;   // test/SSR: kaba tahmin
    let m = onb.get(font); if (!m) onb.set(font, (m = new Map()));
    let w = m.get(t);
    if (w === undefined) { if (sonFont !== font) { ctx.font = font; sonFont = font; } w = ctx.measureText(t).width; m.set(t, w); }
    return w;
  };
  return { gen, sifirla: () => { onb = new Map(); sonFont = ""; } };
}
