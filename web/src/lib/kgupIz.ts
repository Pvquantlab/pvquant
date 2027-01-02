/** P6 V2 T — tek santral KGÜP/EAK önizlemesindeki ek alanların ekran metni (saf; bileşen dosyası değil, testten doğrudan yüklenir).
 *  T1: kırpma izi — tahminin ilk değeri, uygulanan sınır ve nedeni. Dosyaya yazılan değer değişmez; bu yalnız görünürlük. */
import { sayiBicimi } from "./bicim";

export interface KgupKirpma { saat: number; ham_mw: number; sinir_mw: number; neden: string; neden_etiket?: string; kirpilan_mw?: number; sinir_kaynagi?: string | null }

const mw = (x: number): string => sayiBicimi("tr-TR", { maximumFractionDigits: 3 }).format(x);
const NEDEN: Record<string, string> = { negatif: "sıfırın altındaki tahmin", kurulu_guc: "kurulu güç", bakim: "bakım saati", eak: "EAK" };

/** «12:00: tahmin 8 MW, uygulanan sınır 7 MW (EAK)» */
export function kirpmaSatiri(k: KgupKirpma): string {
  return `${String(k.saat).padStart(2, "0")}:00: tahmin ${mw(k.ham_mw)} MW, uygulanan sınır ${mw(k.sinir_mw)} MW (${k.neden_etiket ?? NEDEN[k.neden] ?? k.neden})`;
}

/** İlk `enCok` satır + kalan sayısı (uzun gün listesi ekranı doldurmasın; tam liste yanıtta durur). */
export function kirpmaListesi(kirpmalar: KgupKirpma[] | null | undefined, enCok = 12): { satirlar: string[]; kalan: number; saat: number } {
  const k = kirpmalar ?? [];
  return { satirlar: k.slice(0, enCok).map(kirpmaSatiri), kalan: Math.max(k.length - enCok, 0), saat: new Set(k.map((x) => x.saat)).size };
}
