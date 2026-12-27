/** YH-003 (27.12.2026; kapsamlı ürün denetimi G7-B03, G8-B02, X1-Y08, V2-Y02) — gerçekleşen üretim serisinin EKRANDAKİ adı.
 *
 *  Sorun: ekranlar seriyi sabit «SCADA» diye anıyordu; ölçüm satırları EPİAŞ Şeffaflık'tan gelen santralde bu yanlıştı.
 *  Kural: seri, fiilî kaynağı SCADA değilken hiçbir ekranda «SCADA» diye adlandırılmaz. Ad bu dosyada YAZILMAZ; sunucunun
 *  tek sözlüğünden gelir (kaynak_kod / kaynak_ad / kaynak_etiket — özet ucu `saglik.olcum_kaynagi`, sayaç kıyası
 *  `fark.olcum_kaynagi`, mutabakat `pvquant.uretim_kaynak`). Alan yoksa (eski sunucu, sayım düştü, ölçüm yok) ad «ölçüm»dür.
 *
 *  Santral AYARI ayrı bir şeydir (uzlastirma_girdi: scada | sayac): ekrandaki adı kaynaktan bağımsızdır («tesis ölçümü»),
 *  ürün sahibi kararı 27.12.2026. Ayar «tesis ölçümü» iken fiilî kaynak EPİAŞ Şeffaflık olabilir; ikisi yan yana yazılır. */

import type { OlcumKaynagi } from "../api/types";

export type { OlcumKaynagi };

/** Kaynak bilinmediğinde serinin adı. */
export const OLCUM_ADI_YOK = "ölçüm";

/** Sunucu serinin kaynağını adıyla bildirdi mi? («yok» = ölçüm satırı yok: ad verilmez.) */
export function kaynakBilinir(k: OlcumKaynagi | null | undefined): k is OlcumKaynagi & { kaynak_kod: string; kaynak_ad: string } {
  return !!k && typeof k.kaynak_ad === "string" && k.kaynak_ad.trim() !== "" && typeof k.kaynak_kod === "string" && k.kaynak_kod !== "" && k.kaynak_kod !== "yok";
}

/** Serinin kısa adı: «SCADA» · «EPİAŞ Şeffaflık» · … ; bilinmiyorsa «ölçüm». Sütun, çip, cümle içi. */
export function olcumAdi(k: OlcumKaynagi | null | undefined): string {
  return kaynakBilinir(k) ? k.kaynak_ad : OLCUM_ADI_YOK;
}

/** Cümle ya da etiket başında: «ölçüm» → «Ölçüm»; kaynak adı olduğu gibi. */
export function olcumAdiBas(k: OlcumKaynagi | null | undefined): string {
  return kaynakBilinir(k) ? k.kaynak_ad : "Ölçüm";
}

/** «SCADA verisi» · «EPİAŞ Şeffaflık verisi»; bilinmiyorsa «ölçüm» (kadran notu, gösterge altı). */
export function olcumVerisi(k: OlcumKaynagi | null | undefined): string {
  return kaynakBilinir(k) ? `${k.kaynak_ad} verisi` : OLCUM_ADI_YOK;
}

/** Yalnız SCADA'ya özgü açıklamalar (brüt AC üretim, inverter) bu doğruyken yazılır. */
export function scadaMi(k: OlcumKaynagi | null | undefined): boolean {
  return k?.kaynak_kod === "scada";
}

/** Veri kaynağı satırı: beyan varsa o (ör. «EPİAŞ Şeffaflık gerçekleşen üretim (… SCADA değil)»), yoksa kısa ad. */
export function olcumBeyani(k: OlcumKaynagi | null | undefined): string {
  return kaynakBilinir(k) ? (k.kaynak_etiket?.trim() || k.kaynak_ad) : OLCUM_ADI_YOK;
}

/** Santral ayarının (uzlastirma_girdi) ekrandaki adı; sunucu seçenekle birlikte `ad` gönderir, eski sunucuda yerel karşılık. */
export const AYAR_ADI: Record<string, string> = { scada: "tesis ölçümü", sayac: "sayaç" };
export function ayarAdi(kod: string | null | undefined, secenekler?: { kod: string; ad?: string | null }[] | null): string {
  const s = secenekler?.find((x) => x.kod === kod)?.ad;
  return (s && s.trim()) || AYAR_ADI[kod ?? ""] || AYAR_ADI.scada;
}
