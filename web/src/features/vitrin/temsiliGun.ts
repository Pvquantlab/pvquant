/** «Program ve gerçekleşen» panosunun TEMSİLİ günü (30.12.2026). Ölçüm ya da koşu çıktısı DEĞİLDİR: saatlik program ile
 *  gerçekleşen üretim arasındaki farkın (eksik ve fazla üretim) nasıl okunduğunu göstermek için elle kurulmuş örnektir ve
 *  pano bunu görünür yüzeyde söyler («temsili gün», «gerçek santral verisi değildir»). Hero ve öteki panolar gerçek araştırma
 *  koşusunu (numuneGun.ts) kullanmayı sürdürür; iki veri birbirine karıştırılmaz.
 *  Kuruluş gerekçesi — 1 Ekim, Türkiye (İç Anadolu, saatler TSİ): gün doğumu ≈ 06:55, gün batımı ≈ 18:40, güneş öğleni
 *  ≈ 12:40. Program bu yüzden 12:00–13:00 diliminde tepe yapan, öğlenin iki yanında simetrik bir çandır; 06:00–07:00 ve
 *  18:00 sonrası sıfırdır. Değerler kurulu güce oran (0–1), saat diliminin ortalamasıdır (saat s → s:00–s+1:00) ve TAM
 *  YÜZDEDİR: grafik sütun yüksekliğini yüzde sınıfıyla verir (vitrin.css .vt-yz--N; satır içi stil yok).
 *  Gerçekleşen: olağan saatlerde programa EŞİT (1–2 puanlık mikroskobik fark çizilmez); yalnız öğleye doğru kısa bir bulut
 *  geçişinde (11:00–13:00) belirgin biçimde altında, öğleden sonra iki saatte (14:00–16:00) belirgin biçimde üstünde.
 *  Sınırları mantik.test.ts bekçiler (tepe, sabah ve akşam değerleri, farkın yeri, yönü ve büyüklüğü). */
export interface TemsiliSaat { saat: number; program: number; gercek: number }

/** Panoda görünen gün adı (yıl yazılmaz: belirli bir günün ölçümü izlenimi vermesin). */
export const TEMSILI_GUN = "1 Ekim";

const TEMSILI: readonly TemsiliSaat[] = [
  { saat: 5, program: 0, gercek: 0 },
  { saat: 6, program: 0, gercek: 0 },
  { saat: 7, program: 0.14, gercek: 0.14 },
  { saat: 8, program: 0.38, gercek: 0.38 },
  { saat: 9, program: 0.58, gercek: 0.58 },
  { saat: 10, program: 0.72, gercek: 0.72 },
  { saat: 11, program: 0.8, gercek: 0.73 },    // bulut geçişi: programın %9 altında
  { saat: 12, program: 0.83, gercek: 0.73 },   // bulut geçişi: programın %12 altında
  { saat: 13, program: 0.8, gercek: 0.8 },
  { saat: 14, program: 0.72, gercek: 0.78 },   // programın %8 üstünde
  { saat: 15, program: 0.58, gercek: 0.62 },   // programın %7 üstünde
  { saat: 16, program: 0.38, gercek: 0.38 },
  { saat: 17, program: 0.11, gercek: 0.11 },
  { saat: 18, program: 0, gercek: 0 },
  { saat: 19, program: 0, gercek: 0 },
];

/** Oran → grafikteki yüzde sınıfının sayısı (0–100, tam sayı). */
export const yuzdeSinifi = (oran: number) => Math.round(oran * 100);

export function temsiliGun(): readonly TemsiliSaat[] {
  return TEMSILI;
}
