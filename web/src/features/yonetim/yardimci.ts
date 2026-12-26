import { hizmetDurumu } from "../../lib/durum";
import type { DurumTonu } from "../../ui/Ozet";

/** Platform sayfalarının bileşen olmayan ortak yardımcıları (bileşen dosyasından ayrı: fast refresh kuralı). */

export const mesajCikar = (e: unknown) => String((e as Error).message ?? e);

/** Hizmet durumu kodu (uçtan) → rapor dili tonu (nokta + sözcük, 2 px durum çizgisi, 3 px hücre çizgisi aynı tonu okur).
 *  Kaynak tek: lib/durum sözlüğünün sınıfı okunur; burada yeni hüküm üretilmez. */
export function durumTonu(kod: string | null | undefined): DurumTonu {
  const s = hizmetDurumu(kod).sinif;
  return s.includes("rozet-kritik") ? "kritik" : s.includes("rozet-uyari") ? "dikkat" : s.includes("rozet-ok") ? "ok" : "notr";
}
