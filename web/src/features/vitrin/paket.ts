/** Paket sözlüğü ve başvuruya taşınan kapsam (30.12.2026): fiyatlandırma sayfasının ve başvuru formunun saf parçaları.
 *  Node testleri doğrudan çağırır. Kodlar sunucudaki sözlükle aynıdır (services/basvuru_service.PAKETLER, SANTRAL_TURLERI).
 *  Sayfa ağ isteği atmaz: seçim, başvuru bölümünün adresine sorgu parçası olarak yazılır ve form oradan okur. */
export const PAKETLER = [
  ["izleme", "İzleme ve Tahmin"],
  ["program", "Program ve Uzlaştırma"],
  ["kurumsal", "Çoklu Santral ve Kurumsal"],
  ["pilot", "Pilot"],
  ["finansman", "Finansman ön değerlendirmesi"],
] as const;
export type PaketKodu = (typeof PAKETLER)[number][0];

export const SANTRAL_TURLERI = [["lisansli", "Lisanslı santral"], ["lisanssiz", "Lisanssız santral"]] as const;
export type SantralTuru = (typeof SANTRAL_TURLERI)[number][0];

export const API_ETIKETI = "API erişimi";

/** Başvuruya taşınan seçim: yalnız sözlükteki değerler; boş alan hiç yazılmaz. */
export type Kapsam = { paket?: PaketKodu; tur?: SantralTuru; api?: true };

export const paketAdi = (kod: PaketKodu): string => PAKETLER.find(([k]) => k === kod)![1];

/** Başvuru bölümünün adresi: «/#basla?paket=program&api=1». Seçim yoksa düz çapa. */
export function basvuruHedefi(k: Kapsam = {}): string {
  const p = new URLSearchParams();
  if (k.paket) p.set("paket", k.paket);
  if (k.tur) p.set("tur", k.tur);
  if (k.api) p.set("api", "1");
  const sorgu = p.toString();
  return sorgu ? `/#basla?${sorgu}` : "/#basla";
}

/** Adresten seçimi okur: önce çapanın ardındaki sorgu parçası («#basla?paket=…»), yoksa adresin kendi sorgusu.
 *  Sözlükte olmayan değer yok sayılır (uydurma paket adı forma ve sunucuya gitmez). */
export function kapsamCoz(capa: string, sorgu = ""): Kapsam {
  const soru = capa.indexOf("?");
  const p = new URLSearchParams(soru >= 0 ? capa.slice(soru + 1) : sorgu);
  const k: Kapsam = {};
  const paket = PAKETLER.find(([kod]) => kod === p.get("paket"))?.[0];
  const tur = SANTRAL_TURLERI.find(([kod]) => kod === p.get("tur"))?.[0];
  if (paket) k.paket = paket;
  if (tur) k.tur = tur;
  if (p.get("api") === "1") k.api = true;
  return k;
}

/** Çapanın kimlik parçası: «#basla?paket=program» → «basla» (kaydırma hedefi sorgu parçasını taşımaz). */
export const capaKimligi = (capa: string): string => decodeURIComponent(capa.replace(/^#/, "").split("?")[0]);

/** Seçimin okunur özeti: «Program ve Uzlaştırma · API erişimi · Lisanslı santral». Boş seçimde boş liste. */
export function kapsamEtiketleri(k: Kapsam): string[] {
  return [k.paket ? paketAdi(k.paket) : null, k.api ? API_ETIKETI : null, k.tur ? SANTRAL_TURLERI.find(([kod]) => kod === k.tur)![1] : null]
    .filter((x): x is string => x !== null);
}

/** «Hangi paket size uygun?» — üç yanıt, tek öneri. Birden çok santral her durumda kurumsal pakete gider; tek santralde
 *  üretim programı bildiren program paketine, bildirmeyen izleme paketine. API kurumsal pakette dâhildir (ayrıca eklenmez). */
export function paketOner(programBildirir: boolean, cokSantral: boolean, apiIster: boolean): { paket: PaketKodu; api: boolean; apiDahil: boolean } {
  const paket: PaketKodu = cokSantral ? "kurumsal" : programBildirir ? "program" : "izleme";
  return { paket, api: apiIster, apiDahil: paket === "kurumsal" };
}
