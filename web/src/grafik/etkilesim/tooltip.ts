/** Tooltip TEK şablon (05_Standartlar §1 + grafik-karar.md): başlık = yerel zaman ARALIĞI («29 Kas 14:00–15:00») + geçmiş/tahmin;
 *  satırlar seri sırasına göre (tahmin → gerçekleşen → Δ → bant → bağlam); değer + birim, tabular; «—» = veri yok; notlar en altta.
 *  Stil yalnız tema jetonlarından (satır içi style ECharts HTML tooltip'inin tek yolu; renk literal yok). */
import type { GrafikTema } from "../tema";

export type TooltipSatiri = { etiket: string; deger: string; im?: string; imTuru?: "cizgi" | "dolgu" | "kesik" };
export type TooltipIcerigi = { baslik: string; altBaslik?: string; satirlar: TooltipSatiri[]; notlar?: string[] };

const kacis = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function tooltipHtml(t: GrafikTema, i: TooltipIcerigi): string {
  const im = (renk: string | undefined, tur: TooltipSatiri["imTuru"]) => {
    if (!renk) return `<span style="display:inline-block;width:10px;margin-right:6px"></span>`;
    if (tur === "kesik") return `<span style="display:inline-block;width:10px;border-top:2px dashed ${renk};margin-right:6px;vertical-align:middle"></span>`;
    if (tur === "dolgu") return `<span style="display:inline-block;width:10px;height:8px;background:${renk};margin-right:6px;vertical-align:baseline;border-radius:1px"></span>`;
    return `<span style="display:inline-block;width:10px;border-top:2.5px solid ${renk};margin-right:6px;vertical-align:middle"></span>`;
  };
  const satir = (s: TooltipSatiri) =>
    `<tr><td style="padding:1px 14px 1px 0;color:${t.renk.soluk};white-space:nowrap">${im(s.im, s.imTuru)}${kacis(s.etiket)}</td>` +
    `<td style="text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;color:${t.renk.metin};font-weight:600">${kacis(s.deger)}</td></tr>`;
  const notlar = (i.notlar ?? []).map((n) => `<div style="margin-top:4px;color:${t.renk.soluk};font-size:${t.punto.not}px;max-width:260px;white-space:normal">${kacis(n)}</div>`).join("");
  return `<b>${kacis(i.baslik)}</b>${i.altBaslik ? ` <span style="color:${t.renk.soluk}">${kacis(i.altBaslik)}</span>` : ""}` +
    `<table style="border-collapse:collapse;margin-top:4px">${i.satirlar.map(satir).join("")}</table>${notlar}`;
}
