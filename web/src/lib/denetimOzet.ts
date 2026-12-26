/** Denetim kaydı (Kuruluş › Denetim izi) için saf özetleyici (26.12.2026): ham `ayrinti` nesnesi → tek okunur özet satırı + kalan alanların
 *  anahtar–değer listesi. Hiçbir alan atılmaz: özet satırına girmeyen her şey listeye gider; değerler kısaltılmaz. DOM yok, Node'da sınanır. */
export type Cift = [string, string];

/** Alan adlarının müşteri dili (bilinmeyen anahtar kendi adıyla kalır; snake_case boşluğa çevrilir) */
const ALAN_ADI: Record<string, string> = {
  donem: "Dönem", surum: "Sürüm", kalem: "Kalem", durum: "Durum", alici: "Alıcı", kaynak: "Kaynak", kod: "Kod", yol: "Yol", neden: "Neden",
  eski: "Eski", yeni: "Yeni", eposta: "E-posta", email: "E-posta", rol: "Rol", plant: "Santral", plant_id: "Santral", santral: "Santral",
  ad: "Ad", url: "Adres", olaylar: "Olaylar", id: "Kimlik", sayi: "Sayı", adet: "Adet", gun: "Gün", saat: "Saat", tarih: "Tarih",
  segment: "Segment", santral_turu: "Santral türü", veri_turu: "Veri türü", kapsam: "Kapsam", kapsamlar: "Kapsamlar", esik: "Eşik", aralik: "Aralık",
  dosya: "Dosya", dosya_adi: "Dosya adı", boyut: "Boyut", satir: "Satır", mod: "Mod", tip: "Tip", tur: "Tür", hedef: "Hedef", deger: "Değer",
};
/** Özet satırına önce giren alanlar (sırayla); kalanlar listeye */
const ONCELIK = ["durum", "donem", "surum", "kalem", "ad", "plant", "santral", "eposta", "email", "rol", "alici", "kaynak", "kod", "neden", "hedef", "deger", "yol"];

export const alanAdi = (k: string): string => ALAN_ADI[k] ?? k.replace(/[._]/g, " ");

/** Değer metni: sayı Türkçe biçimde, mantıksal evet/hayır, boş «—», dizi virgülle, nesne JSON (kısaltma yok) */
export function degerMetni(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "evet" : "hayır";
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("tr-TR") : v.toLocaleString("tr-TR", { maximumFractionDigits: 4 });
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return v.map(degerMetni).join(", ");
  return JSON.stringify(v);
}

/** İç nesneleri düzleştirir: {eski: {status: "a"}} → "eski.status" */
export function duzlestir(a: Record<string, unknown>, on = ""): [string, unknown][] {
  return Object.entries(a).flatMap(([k, v]) => v && typeof v === "object" && !Array.isArray(v)
    ? duzlestir(v as Record<string, unknown>, on + k + ".") : [[on + k, v] as [string, unknown]]);
}

/** Özet: en çok `enCok` alan (öncelik sırasıyla, sonra kaynak sırası) ile tek satır; kalan alanlar listede. Alan sayısı ≤ enCok ise liste boştur. */
export function denetimOzet(ayrinti: Record<string, unknown> | null | undefined, enCok = 3): { ozet: Cift[]; kalan: Cift[]; toplam: number } {
  const duz = duzlestir(ayrinti ?? {});
  const sirali = [...duz].sort((x, y) => {
    const ix = ONCELIK.indexOf(x[0].split(".")[0]), iy = ONCELIK.indexOf(y[0].split(".")[0]);
    return (ix < 0 ? 99 : ix) - (iy < 0 ? 99 : iy) || duz.indexOf(x) - duz.indexOf(y);
  });
  const ciftler: Cift[] = sirali.map(([k, v]) => [k, degerMetni(v)]);
  if (ciftler.length <= enCok) return { ozet: ciftler, kalan: [], toplam: ciftler.length };
  return { ozet: ciftler.slice(0, enCok), kalan: ciftler.slice(enCok), toplam: ciftler.length };
}

/** Eylem kodunun insan dili yoksa koddan okunur ad: «kgup_sablon_ogren» → «Kgup şablon ogren» yerine kodu olduğu gibi bırakır; yalnız alt çizgi boşluğa */
export const kodMetni = (kod: string): string => kod.replace(/_/g, " ");
