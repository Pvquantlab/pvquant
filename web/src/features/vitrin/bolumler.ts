/** Alt gezinme çubuğunun çapaları: sıra, sayfadaki bölüm sırasıyla BİREBİR aynıdır — scroll-spy «belge sırasında sonuncu»
 *  kuralı buna dayanır; yapi.test hem hedef kimlikleri hem sırayı Vitrin.tsx / Yontem.tsx kompozisyonuna karşı bekçiler. */
export const BOLUMLER = [
  ["nedir", "Genel bakış"],
  ["urun", "Ürün"],
  ["neden", "Neden PVQuant"],
  ["kullanim", "Kullanım alanları"],
  ["dogruluk", "Doğruluk"],
  ["sss", "SSS"],
] as const;

/** /yontem sayfasının çapaları (aynı kural). */
export const YONTEM_BOLUMLERI = [
  ["yt-adimlar", "Kayıt nasıl oluşur"],
  ["yt-tanimlar", "Metrikler"],
  ["yt-disiplin", "Aralık ve kayıt kuralları"],
  ["para", "Türkiye piyasası"],
  ["kvkk", "Veri güvenliği ve KVKK"],
] as const;

/** /fiyatlandirma sayfasının çapaları (aynı kural). */
export const FIYAT_BOLUMLERI = [
  ["paketler", "Paketler"],
  ["ek", "Eklenti ve hizmet"],
  ["secici", "Paket seçici"],
  ["karsilastirma", "Karşılaştırma"],
  ["pilot", "Pilot"],
  ["fiyat-sss", "Sorular"],
] as const;

/** Etkin bölüm: banttaki bölümlerin belge sırasında SONUNCUSU (bantta bölüm yoksa `null`). */
export const etkinBolum = (kimlikler: readonly string[], bantta: ReadonlySet<string>): string | null => kimlikler.filter((id) => bantta.has(id)).pop() ?? null;

/** Okuma ilerlemesi (0–1): kaydırılan yol / kaydırılabilir yol. Kaydırılacak yol yoksa 0. */
/** Bant boşken (sıçrama, son bölümden sonrası): başlangıcı çizginin üstünde kalan bölümlerin sonuncusu; hiçbiri geçilmediyse yok. */
export const gecilenBolum = (ustler: readonly (readonly [string, number])[], cizgi = 77): string | null => ustler.filter(([, ust]) => ust < cizgi).pop()?.[0] ?? null;
export const ilerleme = (y: number, yol: number): number => (yol > 0 ? Math.min(1, Math.max(0, y / yol)) : 0);
