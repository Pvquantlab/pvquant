/** «Program ve gerçekleşen» panosunun TEMSİLİ günü (30.12.2026). Ölçüm ya da koşu çıktısı DEĞİLDİR: saatlik program ile
 *  gerçekleşen üretim arasındaki farkın (eksik ve fazla üretim) nasıl okunduğunu göstermek için elle kurulmuş örnektir ve
 *  pano bunu görünür yüzeyde söyler («temsili gün», «gerçek santral verisi değildir»). Hero ve öteki panolar gerçek araştırma
 *  koşusunu (numuneGun.ts) kullanmayı sürdürür; iki veri birbirine karıştırılmaz.
 *  Kuruluş gerekçesi — 1 Ekim, Türkiye (İç Anadolu, saatler TSİ): gün doğumu ≈ 06:55, gün batımı ≈ 18:40, güneş öğleni
 *  ≈ 12:40. Program bu yüzden 12:00–13:00 diliminde tepe yapan, öğlenin iki yanında simetrik bir çandır; 06:00–07:00 ve
 *  18:00 sonrası sıfırdır. Değerler kurulu güce oran (0–1), saat diliminin ortalamasıdır (saat s → s:00–s+1:00).
 *  Gerçekleşen: öğleye doğru kısa bir bulut geçişinde (11:00–13:00) programın altında, öğleden sonra iki saatte (14:00–16:00)
 *  hafif üstünde; öteki saatlerde programa yakın. Sınırları mantik.test.ts bekçiler (tepe, sabah ve akşam değerleri, farkın
 *  iki yönü ve büyüklüğü). */
export interface TemsiliSaat { saat: number; program: number; gercek: number }

/** Panoda görünen gün adı (yıl yazılmaz: belirli bir günün ölçümü izlenimi vermesin). */
export const TEMSILI_GUN = "1 Ekim";

const TEMSILI: readonly TemsiliSaat[] = [
  { saat: 5, program: 0, gercek: 0 },
  { saat: 6, program: 0, gercek: 0 },
  { saat: 7, program: 0.14, gercek: 0.13 },
  { saat: 8, program: 0.38, gercek: 0.37 },
  { saat: 9, program: 0.58, gercek: 0.57 },
  { saat: 10, program: 0.72, gercek: 0.7 },
  { saat: 11, program: 0.8, gercek: 0.69 },
  { saat: 12, program: 0.83, gercek: 0.72 },
  { saat: 13, program: 0.8, gercek: 0.79 },
  { saat: 14, program: 0.72, gercek: 0.77 },
  { saat: 15, program: 0.58, gercek: 0.61 },
  { saat: 16, program: 0.38, gercek: 0.39 },
  { saat: 17, program: 0.11, gercek: 0.1 },
  { saat: 18, program: 0, gercek: 0 },
  { saat: 19, program: 0, gercek: 0 },
];

export function temsiliGun(): readonly TemsiliSaat[] {
  return TEMSILI;
}
