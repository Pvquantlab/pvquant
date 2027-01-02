/** YH-004 (26.12.2026, kapsamlı ürün denetimi G5-B03) — Doğruluk › Uzlaştırma kalemleri için kalem adları (saf; DB / ağ yok).
 *  «EDT» resmî kalem adıdır (enerji dengesizlik tutarı, DUY m.110) ve YALNIZ borç, alacak ve ikisinin farkı için kullanılır.
 *  Programa göre kayıp (sunucuda `dengesizlik_tl`) ayrı bir büyüklüktür: EDT ile toplanmaz, «EDT» adını taşımaz. Hesap sunucudadır; burada yalnız ad ve fark. */

export const SAPMA_MALIYETI_AD = "Programdan sapmanın maliyeti";
export const SAPMA_MALIYETI_BILGI = "Gerçekleşen üretim ile saatlik piyasa pozisyonu (varsayılanı üretim programı; Santralim › Program sınırları) arasındaki sapmanın, aynı enerjinin PTF'den satılmasına göre kaybı: eksik üretimde sapma × (dengesizlik fiyatı − PTF), fazla üretimde sapma × (PTF − dengesizlik fiyatı). Enerji dengesizlik tutarı (EDT) değildir; EDT borç, alacak ve net tutar aşağıdaki tabloda ayrı gösterilir.";
export const SAPMA_MALIYETI_KISA = "PTF'ye göre kayıp; enerji dengesizlik tutarı (EDT) değildir";

export const NET_EDT_AD = "Net EDT (borç − alacak)";
export const NET_EDT_BILGI = "Enerji dengesizlik tutarı (EDT), net: EDT borç − EDT alacak. Artı değer net borçtur.";

/** Net EDT = EDT borç − EDT alacak. Kalemlerden biri yoksa değer üretilmez (0 yazılmaz). */
export function netEdt(borcTl: number | null | undefined, alacakTl: number | null | undefined): number | null {
  if (borcTl == null || alacakTl == null || !Number.isFinite(borcTl) || !Number.isFinite(alacakTl)) return null;
  return borcTl - alacakTl;
}
