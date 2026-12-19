/** K3 (18.12.2026, §70 F3b/F3c) — referans karşılaştırması: adlar ve iki ayrı ölçü (SAF; DOM yok).
 *  Göreli iyileşme (%) = 100 × (referans hatası − model hatası) / referans hatası  (API `beceri_pct` ile aynı tanım)
 *  Yüzde puanı farkı    = referans hatası (%) − model hatası (%)
 *  İkisi aynı şey değildir; eski ekran göreli değeri «puan» diye yazıyordu (31,1 → 29,8: 1,3 puan, göreli %4,2). Yuvarlama yalnız gösterimde.
 *  Anahtarlar `bagimsiz_dogrulama_service.referanslar()` ile birebir; bilinmeyen anahtar yanıltıcı bir ada düşmez, «tanımsız» yazılır. */
import { yuzdeTr } from "./bicim";

export const REFERANS_AD: Record<string, string> = {
  fizik: "Fiziksel model (öğrenilmiş düzeltme olmadan)",                  // aynı tahminin fizik P50'si, katman öncesi; kalibreyse kalibre (mevcut rapor pini)
  ham_fizik: "Kalibrasyonsuz fiziksel model (Mod A eşdeğeri)",            // aynı tahminin KALİBRASYONSUZ fizik P50'si — Mod B/C katkısının ölçüsü
  persistans: "Son ölçümlere göre tahmin (gök açıklığıyla ölçekli)",      // yayın anından önce ölçülmüş son aynı saat × açık gök oranı
  cliper: "Sektör referansı (iklim ortalaması ve son ölçümler)",          // iklimsel (ay×saat) + persistans, ağırlık dönem öncesi 30 gün
};
export const referansAdi = (anahtar: string): string => REFERANS_AD[anahtar] ?? `Tanımsız referans (${anahtar})`;

export type KiyasHukmu = "goreli_iyilesme" | "goreli_kotulesme" | "degisim_yok" | "hesaplanamadi";
export type Kiyas = {
  hukum: KiyasHukmu;
  /** referans − model, yüzde puanı; hesaplanamazsa null */
  puan: number | null;
  /** 100 × (ref − model) / ref; ref 0 ise null */
  goreliPct: number | null;
  puanMetin: string; goreliMetin: string; hukumMetin: string;
};
const SIFIR_ESIK = 0.05;   // |puan| < 0,05 → gösterimde 0,0 → «değişim yok» (yanıltıcı «+0,0» yazılmaz)
const sonlu = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const puanYaz = (p: number): string => { const n = Math.abs(p); const g = yuzdeTr(n, 1).slice(1); return `${p < 0 ? "\u2212" : p > 0 ? "+" : ""}${g} yüzde puanı`; };

/** `goreliApi`: API'nin kendi hesabı (beceri_pct) varsa o kullanılır (yuvarlanmamış değerlerden); yoksa ref/model'den türetilir. */
export function referansKiyasi(refWmape: unknown, modelWmape: unknown, goreliApi?: unknown): Kiyas {
  const yok: Kiyas = { hukum: "hesaplanamadi", puan: null, goreliPct: null, puanMetin: "—", goreliMetin: "hesaplanamadı", hukumMetin: "hesaplanamadı" };
  if (!sonlu(refWmape) || !sonlu(modelWmape) || refWmape < 0 || modelWmape < 0) return yok;
  const puan = refWmape - modelWmape;
  const goreliPct = refWmape > 0 ? (sonlu(goreliApi) ? goreliApi : (puan / refWmape) * 100) : null;
  if (Math.abs(puan) < SIFIR_ESIK) return { hukum: "degisim_yok", puan, goreliPct: goreliPct == null ? null : 0, puanMetin: "0,0 yüzde puanı", goreliMetin: "değişim yok", hukumMetin: "değişim yok" };
  const iyi = puan > 0;
  const goreliMetin = goreliPct == null ? "göreli oran hesaplanamadı (referans hatası sıfır)" : `göreli ${iyi ? "iyileşme" : "kötüleşme"} ${yuzdeTr(Math.abs(goreliPct), 1)}`;
  return { hukum: iyi ? "goreli_iyilesme" : "goreli_kotulesme", puan, goreliPct, puanMetin: puanYaz(puan), goreliMetin, hukumMetin: iyi ? "PVQuant daha iyi" : "referans daha iyi" };
}
