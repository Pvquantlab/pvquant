/** P6 V2 — web derleme anahtarı (ikinci, bağımsız anahtar; birincisi sunucudaki PVQ_P6). `VITE_P6=1` verilmedikçe paket kodu indirilmez ve sunucuya yoklama bile çıkmaz.
 *  Ayrı dosyadadır: Portföy sayfası yalnız bu sabiti alır, paketin geri kalanı anahtar açıkken ayrı parça olarak yüklenir. */
export const P6_DERLEMEDE_ACIK = (import.meta.env.VITE_P6 as string | undefined) === "1";
