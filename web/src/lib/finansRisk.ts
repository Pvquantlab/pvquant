/** F2 (02.12.2026) — Finansal risk sekmesi saf yardımcıları (DOM/ağ yok): 15:30 kesim sayacı, saatlik çubuk ölçeği, senaryo farkı metni. */
import type { FinansRisk, FinansRiskGun, FinansRiskSaat } from "../api/types";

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

/** T4.6 A: gün satırının ekran karşılığı (saf). Program (nokta) ile enerji aralığı AYRI alanlardan okunur; aralığın bir ucu yoksa aralık yazılmaz
 *  (eksik uç 0 sayılmaz); eksik kapsam cümleyle söylenir. Eski yanıtta `nokta_mwh`/`kapsam` yoksa mevcut alanlardan türetilir. */
export function gunEnerjisi(g: FinansRiskGun): { programMwh: number | null; baslik: string; kaynak: string; aralik: { p10: number; p90: number } | null; kapsam: "tam" | "kismi" | "sinir_eksik" | "yok"; kapsamNot: string | null } {
  const nokta = g.nokta_mwh !== undefined ? g.nokta_mwh : g.bant_mwh.p50;
  const programMwh = g.program_kaynak === "bildirilen" && g.program_mwh != null ? g.program_mwh : nokta ?? null;
  const p10 = g.bant_mwh.p10, p90 = g.bant_mwh.p90;
  const aralik = p10 != null && p90 != null && Number.isFinite(p10) && Number.isFinite(p90) ? { p10, p90 } : null;
  const kapsam = g.kapsam ?? (g.bant_saat <= 0 ? "yok" : g.bant_saat < g.saat ? "kismi" : "tam");
  const kaynak = g.program_kaynak === "bildirilen" ? "bildirilen KGÜP"
    // RC8 ek düzeltme 2 (21.12.2026): kısmi bildirimde gösterilen sayı nokta tahminidir (bildirimi içermez); eski metin «kalan saatler son tahmin»
    // bildirim + kalan tahmin birleşimini (örnekte 1,25 MWh) tarif ediyordu, sayı ise 2 MWh idi. Kısmi gün tam bildirim gibi tanıtılmaz.
    : g.program_kaynak === "karisik" ? `${g.bildirilen_saat != null ? `${g.bildirilen_saat} saat için KGÜP bildirildi` : "KGÜP kısmen bildirildi"}. Gösterilen tahmin bu bildirimi içermez.`
    : g.program_kaynak === "son_tahmin" ? "son tahmin (ortanca)" : "program yok";
  const kapsamNot = kapsam === "kismi" ? `${g.saat} saatin ${g.bant_saat} saatinde tahmin var; toplamlar yalnız bu saatleri kapsar`
    : kapsam === "sinir_eksik" ? "tahminin alt ve üst sınırı eksik; enerji aralığı ve maliyet hesaplanmadı"
    : kapsam === "yok" ? "bu gün için yayımlanmış tahmin yok" : null;
  const baslik = g.program_kaynak === "karisik" ? "Yarının üretim tahmini" : "Program (yarın)";   // RC8-2: yalnız kısmi bildirimde başlık değişir
  return { programMwh, baslik, kaynak, aralik, kapsam, kapsamNot };
}

/** YH-009 (27.12.2026; kapsamlı ürün denetimi G7-B28): «Program seçenekleri» kartının kapsamı. Kart tek günün 24 saatini vaat ederken üç günün toplamını
 *  gösteriyordu. Sunucu artık seçenekleri yarının saatlerinden hesaplar ve `kgup_senaryolari.kapsam` ile söyler: başlığa tarih ve saat yazılır.
 *  Alan yoksa (eski sunucu) tutarlar ufkun toplamıdır: alt başlık bunu açıkça söyler. Seçenek gösterilmiyorsa kapsam yazılmaz.
 *  Bu modül çalışma zamanında başka modül içe aktarmaz (saf); tarih ve sayı biçimleyicileri çağırandan gelir (`sonGun`: dışlayıcı bitişin kapsadığı son gün). */
export type SecenekBicimi = { say: (n: number) => string; gun: (iso: string) => string; sonGun: (iso: string) => string };
export const SECENEK_ALT = "Aynı senaryo kümesi; bildirim KGÜP sayfasında yapılır.";
export function secenekKapsami(r: Pick<FinansRisk, "ufuk" | "kapsam" | "kgup_senaryolari">, b: SecenekBicimi): { ek: string | null; alt: string } {
  const ks = r.kgup_senaryolari;
  if (!ks || ks.durum !== "ok") return { ek: null, alt: SECENEK_ALT };
  const k = ks.kapsam;
  if (k && k.tarih && k.saat > 0) return { ek: `${b.gun(k.tarih)}, ${b.say(k.saat)} saat`, alt: SECENEK_ALT };
  return { ek: null, alt: `${donemGunMetni(r, b.say)} (${b.gun(r.ufuk.bas)} – ${b.sonGun(r.ufuk.bit)}); aynı senaryo kümesi; bildirim KGÜP sayfasında yapılır.` };
}

/** T4.6 A: dönem toplamı kaç günü kapsıyor — ufuktaki her gün hesaba girmediyse başlık bunu söyler. */
export function donemGunMetni(r: Pick<FinansRisk, "ufuk" | "kapsam">, say: (n: number) => string = String): string {
  const hesap = r.kapsam?.hesap_gun;
  return hesap != null && hesap < r.ufuk.gun ? `${say(r.ufuk.gun)} günün ${say(hesap)} gününün toplamı` : `${say(r.ufuk.gun)} günün toplamı`;
}
