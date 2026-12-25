/** Açılır liste (ui/Acilir.tsx) için saf klavye ve yerleşim mantığı: DOM'a dokunmaz, Node'da sınanır (test/panel/faz1-veri-saha.test.ts).
 *  Faz 1'de veriSahaHesap.ts içindeydi; Faz 2 Adım 3'te (25.12.2026) bileşenle birlikte buraya taşındı. */
export interface AcilirSecenek { deger: string; etiket: string; pasif?: boolean; grup?: string }
/** Bir sonraki seçilebilir seçenek; uçta kalır (sarmaz). bas verilirse oradan başlar (Home / End). */
export function acilirAdim(secenekler: AcilirSecenek[], etkin: number, yon: 1 | -1, bas?: number): number {
  let i = bas === undefined ? etkin : bas - yon;
  for (let k = 0; k < secenekler.length; k++) { i += yon; if (i < 0 || i >= secenekler.length) return etkin; if (!secenekler[i].pasif) return i; }
  return etkin;
}
/** Yazarak atlama: tek harfte bir sonraki eşleşme, çok harfte bulunduğu yerden. Türkçe küçük harf kuralı uygulanır ve noktalı / noktasız i
 *  eş sayılır: «i» hem «İnverter…» hem «IEC…» seçeneğini bulur (kısaltmalar iki klavye düzeninde de yazılabilsin). */
const yaziAnahtari = (s: string) => s.trim().toLocaleLowerCase("tr").replace(/ı/g, "i");
export function acilirYaziyla(secenekler: AcilirSecenek[], etkin: number, yazilan: string): number {
  const n = secenekler.length, aranan = yaziAnahtari(yazilan), bas = yazilan.length === 1 ? etkin + 1 : Math.max(etkin, 0);
  for (let j = 0; j < n; j++) { const i = (((bas + j) % n) + n) % n; if (!secenekler[i].pasif && yaziAnahtari(secenekler[i].etiket).startsWith(aranan)) return i; }
  return etkin;
}
export type AcilirDurum = { acik: boolean; etkin: number };
export type AcilirSonuc = AcilirDurum & { /** seçilecek sıra (varsa) */ sec?: number; /** tarayıcının varsayılanı engellensin mi */ engelle: boolean };
/** Tuş → yeni durum. Kapalıyken Enter / boşluk / ok açar; açıkken oklar gezer, Enter / boşluk seçer, Esc ve Tab kapatır (Tab seçimi değiştirmez). */
export function acilirTus(d: AcilirDurum, tus: string, secenekler: AcilirSecenek[], secili: number): AcilirSonuc {
  const ilk = () => (secili >= 0 && !secenekler[secili]?.pasif ? secili : acilirAdim(secenekler, -1, 1, 0));
  if (!d.acik) return tus === "Enter" || tus === " " || tus === "ArrowDown" || tus === "ArrowUp" ? { acik: true, etkin: ilk(), engelle: true } : { ...d, engelle: false };
  if (tus === "Escape") return { acik: false, etkin: -1, engelle: true };
  if (tus === "Tab") return { acik: false, etkin: -1, engelle: false };
  if (tus === "ArrowDown" || tus === "ArrowUp") return { acik: true, etkin: acilirAdim(secenekler, d.etkin, tus === "ArrowDown" ? 1 : -1), engelle: true };
  if (tus === "Home") return { acik: true, etkin: acilirAdim(secenekler, d.etkin, 1, 0), engelle: true };
  if (tus === "End") return { acik: true, etkin: acilirAdim(secenekler, d.etkin, -1, secenekler.length - 1), engelle: true };
  if (tus === "Enter" || tus === " ") return d.etkin >= 0 && !secenekler[d.etkin]?.pasif ? { acik: false, etkin: -1, sec: d.etkin, engelle: true } : { ...d, engelle: true };
  return { ...d, engelle: false };
}
/** Menü yerleşimi: düğmenin altına; altta yer yoksa ve üstte daha çok yer varsa yukarı. Görünür alanın dışına taşmaz. */
export function acilirKonum(dugme: { left: number; top: number; bottom: number; width: number }, gorunum: { genislik: number; yukseklik: number }, menu: { genislik: number; dogalYukseklik: number }):
  { left: number; top: number; minWidth: number; maxHeight: number; yukari: boolean } {
  const BOSLUK = 12, ARA = 4, TAVAN = 380, TABAN = 96;
  const alt = gorunum.yukseklik - dugme.bottom - BOSLUK, ust = dugme.top - BOSLUK;
  const yukari = menu.dogalYukseklik > alt && ust > alt;
  const maxHeight = Math.max(TABAN, Math.min(TAVAN, yukari ? ust : alt));
  const yukseklik = Math.min(menu.dogalYukseklik, maxHeight);
  return { left: Math.max(BOSLUK, Math.min(dugme.left, gorunum.genislik - Math.max(menu.genislik, dugme.width) - BOSLUK)), top: yukari ? dugme.top - ARA - yukseklik : dugme.bottom + ARA, minWidth: dugme.width, maxHeight, yukari };
}
