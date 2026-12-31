/** Kurumsal künye ve KVKK aydınlatma metni — TEK veri yuvası (29.12.2026).
 *  Değerleri ÜRÜN SAHİBİ doldurur: tescilli unvan, açık adres, sicil ve iletişim bilgisi; hukukçu onaylı aydınlatma metni.
 *  Yuva boşken görünür yüzeyde uydurma unvan, adres, iletişim bilgisi ya da hukuki metin ÇİZİLMEZ ve yer tutucu cümle basılmaz:
 *   - Kunye.tsx (altbilgi) yalnız telif satırını marka adıyla ve içinde bulunulan yılla basar (yıl sabit yazılmaz);
 *   - KvkkAydinlatma.tsx (/yontem#kvkk) hiçbir şey çizmez (bölümün teknik ilkeleri ayrıca yazılıdır).
 *  Doldurmak için yalnız bu dosya değişir; bileşenlere dokunulmaz. Görünür bir e-posta adresi eklendiğinde
 *  test/vitrin/uyum.test.ts'teki «uydurma kurumsal e-posta yazılmaz» bekçisi bu dosyayı kapsam dışına alacak biçimde güncellenir. */
export const MARKA = "PVQuant";

/** Telif yılı: tabanı 2027, sonrasında çizim anındaki yıl (saat geride olsa da taban yazılır; 2028 ve sonrası kendiliğinden ilerler). */
export const telifYili = (yil = new Date().getFullYear()): number => Math.max(2027, yil);

/** Künye alanları, görünür sırayla. Boş bırakılan alan çizilmez. */
export const KUNYE_ALANLARI = [
  ["unvan", "Unvan"],
  ["adres", "Adres"],
  ["mersis", "MERSİS no"],
  ["vergi", "Vergi dairesi ve no"],
  ["eposta", "E-posta"],
  ["telefon", "Telefon"],
] as const;
export type KunyeAlani = (typeof KUNYE_ALANLARI)[number][0];

/** Gerçek değerler buraya yazılır (örnek: `unvan: "…"`). Şu an BOŞ: hiçbir satır çizilmez. */
export const KUNYE: Partial<Record<KunyeAlani, string>> = {};

export type AydinlatmaBolumu = { baslik: string; paragraflar: readonly string[] };
export type Aydinlatma = { guncelleme: string; bolumler: readonly AydinlatmaBolumu[] };

/** Hukukçu onaylı KVKK aydınlatma metni buraya girer (güncelleme tarihi GG.AA.YYYY + başlıklı bölümler). Şu an YOK (null). */
export const KVKK_AYDINLATMA: Aydinlatma | null = null;

/** Dolu künye satırları: [alan, etiket, değer]. Boşluk dışında içeriği olmayan değer boş sayılır. */
export function kunyeSatirlari(kunye: Partial<Record<KunyeAlani, string>> = KUNYE): readonly (readonly [KunyeAlani, string, string])[] {
  return KUNYE_ALANLARI.flatMap(([alan, etiket]) => {
    const deger = kunye[alan]?.trim();
    return deger ? [[alan, etiket, deger] as const] : [];
  });
}
