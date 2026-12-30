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
  ["yt-disiplin", "Aralık ve kayıt disiplini"],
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
