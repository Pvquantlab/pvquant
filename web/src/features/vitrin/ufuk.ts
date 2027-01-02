/** G2-08 (16.12.2026) — vitrin ufuk cümleleri için TEK kaynak. Kanıta dayalı, "en çok/dek" dili; sabit süre GARANTİSİ değil.
 *  Kanıt: canlı yayın koşuları (16.12) P50 346 saat (~14 gün); belirsizlik bandı (P10–P90) 207–231 saat (~8–9 gün; hava tahmini
 *  topluluğunun üye ufku − yayın yaşı ile değişir). Bant ufku koşu künyesinde ölçülür (`bant_ufuk_saat`); panel o değeri gösterir. */
export const TAHMIN_UFKU_GUN = 14;
export const BANT_UFKU_GUN = 8;
export const UFUK_TAHMIN = `${TAHMIN_UFKU_GUN} güne dek`;
export const UFUK_BANT = `ilk ${BANT_UFKU_GUN} gün`;
