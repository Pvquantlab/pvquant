/** F2 (02.12.2026) — Finansal risk sekmesi saf yardımcıları (DOM/ağ yok): 15:30 kesim sayacı, saatlik çubuk ölçeği, senaryo farkı metni. */
import type { FinansRisk, FinansRiskSaat } from "../api/types";

/** Kesime kalan süre; geçmişse sonraki kesim. Metin iddiası değil, saat farkı. */
export function kesimKalan(kesim: FinansRisk["kesim"], simdiMs: number): { hedefIso: string; kalanDk: number; gecti: boolean; metin: string } {
  const hedef = kesim.gecti ? kesim.sonraki_zaman : kesim.zaman;
  const t = Date.parse(hedef);
  const kalanDk = Number.isFinite(t) ? Math.max(0, Math.round((t - simdiMs) / 60_000)) : 0;
  const sa = Math.floor(kalanDk / 60), dk = kalanDk % 60;
  const metin = !Number.isFinite(t) ? "kesim zamanı bilinmiyor" : kalanDk === 0 ? "kesim geçti" : sa > 0 ? `${sa} sa ${dk} dk` : `${dk} dk`;
  return { hedefIso: hedef, kalanDk, gecti: kesim.gecti, metin };
}

/** Saatlik çubuk ölçeği: maliyetler eksi; çubuk büyüklüğü |beklenen|, bıyık |p90|. enb = en büyük |p90| (yoksa |beklenen|). */
export function saatlikOlcek(saatlik: FinansRiskSaat[]): { enb: number; var: boolean } {
  const v = saatlik.map((s) => Math.max(Math.abs(s.p90_tl ?? 0), Math.abs(s.beklenen_tl ?? 0)));
  const enb = v.length ? Math.max(...v) : 0;
  return { enb: enb > 0 ? enb : 1, var: enb > 0 };
}

/** Senaryo farkı: artı = kantil programı daha düşük beklenen maliyet; «tasarruf» denmez. */
export function senaryoFarkMetni(fark: number | null | undefined): string {
  if (fark == null || !Number.isFinite(fark)) return "fark hesaplanmadı";
  if (Math.abs(fark) < 0.5) return "iki programın beklenen maliyeti aynı";
  return fark > 0 ? "kantil programı beklenen maliyeti düşürüyor (senaryo farkı)" : "P50 programı beklenen maliyeti düşürüyor (senaryo farkı)";
}

export const KAPI_AD: Record<string, string> = { dogrulandi: "tahmin aralığı doğrulandı", dogrulanmadi: "tahmin aralığı kalibre değil", yetersiz_veri: "aralık için yeterli gün yok" };

/** Faz 2 UX (02.12.2026): kesim durumu — açık/kapalı, kalan süre, başlık ve alt satır (metin iddiası yok; saat farkı). */
export function kesimDurumu(kesim: FinansRisk["kesim"], simdiMs: number): { acik: boolean; sure: string; baslik: string; alt: string } {
  const k = kesimKalan(kesim, simdiMs);
  const acik = !k.gecti && k.kalanDk > 0;
  return { acik, sure: k.metin, baslik: acik ? "Yarının programı için bildirim süresi" : "Yarının bildirim süresi geçti", alt: acik ? "Bildirim yalnız KGÜP sayfasından yapılır." : "Sonraki bildirim penceresi için KGÜP sayfası." };
}
