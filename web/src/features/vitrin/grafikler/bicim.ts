/** Canlı grafiklerin sayı biçimleri (tek kaynak): şerit, tablo ve ekran okuyucu metni aynı işlevleri kullanır.
 *  Sayılar veri motorundan gelir (kurulu güce yüzde oran); burada yalnız yazıya çevrilir. Tek ondalık, ondalık ayırıcı virgül;
 *  eksi işareti gerçek eksi (−); sayı ile birimi bölünmez boşlukla bağlıdır (satır sonunda ayrılmaz). */
/** Henüz gerçekleşmemiş değer. */
export const YOK = "—";
const tek = (v: number) => Math.abs(v).toFixed(1).replace(".", ",");

/** Yüzde yazısı; değer yoksa tire (sayı uydurulmaz). */
export const yuzde1 = (v: number | null) => (v === null || Number.isNaN(v) ? YOK : "%" + tek(v));
/** Aralık: alt ve üst sınır. */
export const aralik = (alt: number, ust: number) => `${yuzde1(alt)}–${yuzde1(ust)}`;
/** Fark, yüzde puanı olarak ve işaretiyle; onda birin yarısından küçük fark sıfır yazılır. */
export const puan = (v: number) => `${Math.abs(v) < 0.05 ? "" : v > 0 ? "+" : "−"}${tek(Math.abs(v) < 0.05 ? 0 : v)}\u00A0puan`;
