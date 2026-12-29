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

/** Formdaki sayıyı Türkçe ve SIKI biçimle okur. Boş → null (alan boş); geçerli biçime uymayan → undefined (hata iletisi gösterilir).
 *
 *  Kabul edilen üç biçim (başka hiçbir şey sayı sayılmaz; `Number()` gevşekliğine güvenilmez: «1e3», «0x10» reddedilir):
 *   1. Türkçe binlik gruplaması: «1.500» → 1500, «12.000.000» → 12000000, «1.500,5» → 1500.5. Grup `[1-9]` ile başlar: baştaki sıfırlı
 *      giriş («0.500», «0.250») ASLA binlik sayılmaz, ondalık okunur (0,5 ve 0,25).
 *   2. Boşluklu binlik: «1 500» → 1500, «1 500,5» → 1500.5.
 *   3. Tek ondalık ayraçlı düz sayı: «1500», «12,5», «0.5», «1.5».
 *  `binlikNokta: false` (MW gibi küçük ölçekli alanlar): YALNIZ noktayla yazılmış üç haneli grup binlik sayılmaz, ondalık okunur
 *  («1.500» → 1,5; «0.250» → 0,25). Nokta ve virgül birlikteyse biçim yine nettir: «1.500,5» → 1500,5.
 *
 *  Geçmiş: eski yerel okuyucu «1.500»ü 1,5 sayıyordu (alanın kendi örneği 1,5 kW kaydediliyordu); YH-037 bunu binlik yaptı. Çapraz denetim
 *  (28.12.2026) iki kenarı yakaladı: «0.500» 500 okunuyordu ve aynı okuyucu MW alanında «1.500»ü 1.500 MW yapıyordu. */
const BINLIK_NOKTA = /^[1-9]\d{0,2}(\.\d{3})+(,\d+)?$/;
const BINLIK_BOSLUK = /^[1-9]\d{0,2}([ \u00a0]\d{3})+(,\d+)?$/;
const DUZ_SAYI = /^(0|[1-9]\d*)([.,]\d+)?$/;   // tam kısım «0» ya da sıfırla başlamayan rakamlar: «01.500» belirsizdir, reddedilir
export function gucOku(metin: string, secenek: { binlikNokta?: boolean } = {}): number | null | undefined {
  const x = metin.trim();
  if (x === "") return null;
  let duz: string | null = null;
  if (BINLIK_NOKTA.test(x) && (secenek.binlikNokta !== false || x.includes(","))) duz = x.replace(/\./g, "").replace(",", ".");
  else if (BINLIK_BOSLUK.test(x)) duz = x.replace(/[ \u00a0]/g, "").replace(",", ".");
  else if (DUZ_SAYI.test(x)) duz = x.replace(",", ".");
  if (duz === null) return undefined;
  const n = Number(duz);
  return Number.isFinite(n) ? n : undefined;
}
/** Talimat miktarı (MW): üç haneli tek nokta binlik değil ondalıktır — «1.500» = 1,5 MW. */
export const mwOku = (metin: string): number | null | undefined => gucOku(metin, { binlikNokta: false });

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
