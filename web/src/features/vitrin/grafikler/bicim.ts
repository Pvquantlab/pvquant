/** Canlı grafiklerin sayı ve saat biçimleri (tek kaynak): şerit, tablo ve ekran okuyucu metni aynı işlevleri kullanır.
 *  Sayılar veri motorundan gelir; burada yalnız yazıya çevrilir. Tek ondalık, Türkçe biçim (Intl, tr-TR); eksi işareti gerçek
 *  eksi (−); sayı ile birimi bölünmez boşlukla bağlıdır (satır sonunda ayrılmaz). */
const ONDALIK = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const tek = (v: number) => ONDALIK.format(Math.abs(v * 100));

/** Kurulu güce oran → yüzde yazısı. */
export const yuzde1 = (v: number) => "%" + tek(v);
/** Henüz gerçekleşmemiş değer. */
export const YOK = "—";
export const yuzdeYa = (v: number | null) => (v === null ? YOK : yuzde1(v));
/** Aralık: alt ve üst sınır. */
export const aralik = (alt: number, ust: number) => `${yuzde1(alt)}–${yuzde1(ust)}`;
/** Fark, yüzde puanı olarak ve işaretiyle. */
export const puan = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${tek(v)}\u00A0puan`;
export const saatAdi = (s: number) => `${String(s).padStart(2, "0")}:00`;
