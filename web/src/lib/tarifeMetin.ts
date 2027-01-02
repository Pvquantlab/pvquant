/** T4.6 (B6): satış tarifesindeki yıllık fiyat artışının baz yılı — saf metin yardımcıları (ayar ekranı).
 *  Baz yılı tarifede isteğe bağlı bir alandır; kayıtta yoksa hesap 2026'yı baz alır (sunucudaki tarife_service.VARSAYILAN_BAZ_YILI ile aynı sabit;
 *  eşitlik testle sabitlenir). Ekranda bu alan için giriş kutusu yoktur: okunan tarife nesnesi bütünüyle saklanır ve bütünüyle geri gönderilir. */
import type { Tarife } from "../api/types";

export const VARSAYILAN_BAZ_YILI = 2026;

const yuzdeYaz = (oran: number): string => String(+(oran * 100).toFixed(4)).replace(".", ",");

/** Yıllık artış uygulanıyorsa kullanıcıya gösterilecek cümle; uygulanmıyorsa null. Baz yılı kayıtlı değilse varsayım AÇIKÇA yazılır. */
export function yillikArtisNotu(t: Pick<Tarife, "eskalasyon_yillik" | "baz_yili"> | null | undefined): string | null {
  const oran = t?.eskalasyon_yillik;
  if (oran == null || !Number.isFinite(oran) || oran <= 0) return null;
  const baz = t?.baz_yili;
  const kayitli = typeof baz === "number" && Number.isInteger(baz);
  return kayitli
    ? `Bu tarifede fiyat her yıl %${yuzdeYaz(oran)} artar; baz yılı ${baz} (bu yıl ve öncesinde artış uygulanmaz).`
    : `Bu tarifede fiyat her yıl %${yuzdeYaz(oran)} artar. Baz yılı kayıtlı değil; hesap ${VARSAYILAN_BAZ_YILI} yılını baz alır.`;
}
