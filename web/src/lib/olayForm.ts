/** YH-037 (28.12.2026): olay kaydı formunun güvenli varsayılanları — saf kurallar (bileşenden ve ağdan bağımsız; node testinde yüklenir).
 *
 *  Eskiden: «Devre dışı güç» boşken «Kaydet» sorgusuz kaydediyor, sunucu boş değeri tesisin tamamı sayıyordu; EAK gerekçesi seçicisi türün
 *  önerisiyle dolu geliyor, kullanıcı seçmeden kaydediyordu. Kayıt KGÜP tavanını ve EAK dosyasını besler.
 *  Şimdi: kapasiteyi düşüren türlerde (1) gerekçe açıkça seçilmeden kayıt gönderilmez, (2) güç boşsa ilk tıklamada özet ve onay istenir.
 *  Sunucuda «boş = tesisin tamamı» kuralı ve hesap değişmedi (geriye uyum). */
export const GEREKCE_TEYIT_NOTU = "Önerilen eşleme TPYS şablonuyla teyit bekliyor.";
export const SORUMLULUK_SUTUNU = "Sorumluluk dışı (hesaptan çıkarılır)";
export const GEREKCE_SECIN = "seçin";
export const TAM_TESIS_DUGMESI = "Tesisin tamamını kaydet";

/** Formdaki sayıyı Türkçe okur: «1.500» → 1500 (binlik nokta), «1.500,5» → 1500.5, «1,5» → 1.5, «1.5» → 1.5, «1500» → 1500.
 *  Boş → null (alan boş); okunamayan → undefined (hata iletisi gösterilir).
 *  Eski yerel okuyucu «1.500»ü 1,5 sayıyordu: alanın kendi örneği («ör. 1.500») 1,5 kW olarak kaydediliyor, EAK'ye o değer yansıyordu. */
export function gucOku(metin: string): number | null | undefined {
  const x = metin.trim().replace(/\s/g, "");
  if (x === "") return null;
  const duz = x.includes(",") ? x.replace(/\./g, "").replace(",", ".") : /^\d{1,3}(\.\d{3})+$/.test(x) ? x.replace(/\./g, "") : x;
  const n = Number(duz);
  return Number.isFinite(n) ? n : undefined;
}

const binlik = (n: number): string => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");

/** «200.000 kW (200 MW)»: MW karşılığı yazılan kW'tan türetilir, en çok üç ondalık, sondaki sıfırlar atılır; Türkçe ayraçlar. */
export function kwMw(kw: number): string {
  const kwTam = Math.round(kw);
  const [tam, kesir] = (kwTam / 1000).toFixed(3).replace(/\.?0+$/, "").split(".");
  return `${binlik(kwTam)} kW (${binlik(Number(tam))}${kesir ? `,${kesir}` : ""} MW)`;
}

/** Güç boş bırakıldığında gösterilen özet: neyin sayılacağı ve neyi etkilediği. Taban bilinmiyorsa sayı uydurulmaz. */
export function tamTesisOzeti(tabanKw: number | null | undefined): string {
  const guc = tabanKw != null && tabanKw > 0 ? ` (bugünkü verilebilir güç ${kwMw(tabanKw)})` : "";
  return `Devre dışı güç girilmedi: tesisin tamamı devre dışı sayılacak${guc}. O saatlerde program tavanı ve EAK tümüyle düşer. Olay kısmiyse devre dışı gücü yazın.`;
}

export interface GerekceSecenegi { kod: string; etiket: string }

/** Seçici satırları: ilk satır boş «seçin»; türün önerisi «(önerilen)» diye işaretlenir ama SEÇİLİ GELMEZ. */
export function gerekceSecenekleri(gerekceler: GerekceSecenegi[], onerilen: string | null | undefined): GerekceSecenegi[] {
  return [{ kod: "", etiket: GEREKCE_SECIN }, ...gerekceler.map((g) => ({ kod: g.kod, etiket: g.kod === onerilen ? `${g.etiket} (önerilen)` : g.etiket }))];
}

export type KayitKarari = { tur: "hata"; metin: string } | { tur: "onay"; metin: string } | { tur: "gonder" };

/** «Kaydet»e basıldığında ne olur. `kapasiteyiDusurur` = türün kuralı (EAK düşer); `kwBos` = güç alanı boş; `onaylandi` = özet zaten
 *  gösterildi ve kullanıcı ikinci kez bastı. Kapasiteyi düşürmeyen türlerde (talimat, uzaktan açma) güç ve gerekçe kapasiteyi etkilemez. */
export function kayitKarari(g: { kapasiteyiDusurur: boolean; kwBos: boolean; gerekce: string; onaylandi: boolean; tabanKw: number | null | undefined }): KayitKarari {
  if (!g.kapasiteyiDusurur) return { tur: "gonder" };
  if (!g.gerekce) return { tur: "hata", metin: "TPYS EAK dosyasındaki gerekçeyi seçin; önerilen satır listede işaretli." };
  if (g.kwBos && !g.onaylandi) return { tur: "onay", metin: tamTesisOzeti(g.tabanKw) };
  return { tur: "gonder" };
}
