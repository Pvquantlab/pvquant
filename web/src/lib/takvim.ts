/** T4.5-C (F-16, F-17, D09-02) — TAKVİM: «bugün hangi gün» sorusunun tek yanıtı. Cihazın saat dilimi HİÇBİR sonucu değiştirmez.
 *
 *  Kural (sunucudaki pvquant/zaman.py ile aynı): piyasa günü ve kesimler İstanbul dilimindedir (PIYASA_TZ); santral günü santralin kendi
 *  dilimindedir (plants.tz). İstemci bir işlevin gününü, sunucunun o işlev için kullandığı dilimle hesaplar: finansal etki ve dönem raporu
 *  santral dilimi; portföy, mutabakat ve paylaşım bitişi piyasa dilimi.
 *
 *  SAF: DOM yok, ağ yok. Takvim günü «YYYY-MM-DD» metnidir; gün aritmetiği UTC üzerinde yapılır (yaz saati geçişi günü kaydırmaz). */
export const PIYASA_TZ = "Europe/Istanbul";

const p2 = (n: number) => String(n).padStart(2, "0");
const BICIM = new Map<string, Intl.DateTimeFormat>();
function bicim(tz: string): Intl.DateTimeFormat {
  let f = BICIM.get(tz);
  if (!f) {
    f = new Intl.DateTimeFormat("en-CA", { timeZone: tz, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
    BICIM.set(tz, f);
  }
  return f;
}

export interface YerelParca { y: number; m: number; d: number; saat: number; dakika: number; saniye: number }

/** Mutlak anın verilen dilimdeki duvar saati parçaları. Tanınmayan dilim → piyasa dilimi (uydurma yok: sunucunun varsayılanı da budur). */
export function yerelParca(an: Date | number, tz: string = PIYASA_TZ): YerelParca {
  let f: Intl.DateTimeFormat;
  try { f = bicim(tz || PIYASA_TZ); } catch { f = bicim(PIYASA_TZ); }
  const o: Record<string, number> = {};
  for (const p of f.formatToParts(typeof an === "number" ? new Date(an) : an)) if (p.type !== "literal") o[p.type] = Number(p.value);
  return { y: o.year, m: o.month, d: o.day, saat: o.hour, dakika: o.minute, saniye: o.second };
}

export const gunIso = (y: number, m: number, d: number): string => `${String(y).padStart(4, "0")}-${p2(m)}-${p2(d)}`;

/** Mutlak anın verilen dilimdeki takvim günü («YYYY-MM-DD»). */
export function yerelGun(an: Date | number = new Date(), tz: string = PIYASA_TZ): string {
  const p = yerelParca(an, tz);
  return gunIso(p.y, p.m, p.d);
}

/** Takvimde VAR OLAN bir gün mü: biçim + ay uzunluğu + artık yıl (2027-02-29 yok, 2028-02-29 var). Date.parse bunu ayırmaz (taşan günü
 *  sessizce ertesi aya yuvarlar). Sunucudaki date.fromisoformat ile aynı sonuç. */
export function gecerliGun(iso: string): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return false;
  const y = +m[1], a = +m[2], g = +m[3];
  if (y < 1 || a < 1 || a > 12 || g < 1) return false;
  const t = new Date(Date.UTC(2000, a - 1, g)); t.setUTCFullYear(y);   // 0–99 yılları 19xx'e kaymasın
  return t.getUTCFullYear() === y && t.getUTCMonth() === a - 1 && t.getUTCDate() === g;
}

function utcGun(iso: string): Date { const [y, m, d] = iso.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); }
const utcIso = (t: Date): string => gunIso(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate());

/** Takvim gününe n gün ekler (eksi olabilir). */
export function gunEkle(iso: string, n: number): string { const t = utcGun(iso); t.setUTCDate(t.getUTCDate() + n); return utcIso(t); }
/** İki takvim günü arasındaki gün farkı (b − a). */
export function gunFarki(a: string, b: string): number { return Math.round((utcGun(b).getTime() - utcGun(a).getTime()) / 86_400_000); }
/** Haftanın günü: 1 = Pazartesi … 7 = Pazar (ISO). */
export function haftaGunu(iso: string): number { return utcGun(iso).getUTCDay() || 7; }
/** Takvim gününün ISO haftası: [ISO yılı, hafta]. Yıl başı ve sonunda ISO yılı takvim yılından farklı olabilir (1 Oca 2027 → 2026, 53). */
export function isoHaftaGun(iso: string): [number, number] {
  const t = utcGun(iso); t.setUTCDate(t.getUTCDate() + 4 - haftaGunu(iso));
  const y = t.getUTCFullYear();
  return [y, Math.ceil(((t.getTime() - Date.UTC(y, 0, 1)) / 86_400_000 + 1) / 7)];
}

/** Dilimin o andaki UTC farkı (ms): yerel duvar saati − UTC. */
function dilimFarki(ms: number, tz: string): number {
  const p = yerelParca(ms, tz);
  return Date.UTC(p.y, p.m - 1, p.d, p.saat, p.dakika, p.saniye) - Math.floor(ms / 1000) * 1000;
}

/** Yerel duvar saatinin («YYYY-MM-DD» + saat:dakika) mutlak anı (ms). Yaz saati geçişinde var olmayan saat ileri kayar; iki kez yaşanan
 *  saatte ilki alınır. Böylece gün başından gün başına fark 23 ya da 25 saat çıkabilir (uydurma 24 değil). */
export function yerelAn(iso: string, saat = 0, dakika = 0, tz: string = PIYASA_TZ): number {
  const [y, m, d] = iso.split("-").map(Number);
  const duvar = Date.UTC(y, m - 1, d, saat, dakika);
  // İki aday: geçişten önceki ve sonraki farkla. Duvar saatini gerçekten veren aday(lar) geçerlidir.
  const adaylar = [duvar - dilimFarki(duvar - 86_400_000, tz), duvar - dilimFarki(duvar + 86_400_000, tz)];
  const uyan = adaylar.filter((t) => dilimFarki(t, tz) === duvar - t);
  return uyan.length ? Math.min(...uyan) : Math.max(...adaylar);   // iki kez yaşanan saat: ilki; var olmayan saat: geçiş anı / ileri kaymış saat
}
/** Yerel günün başlangıcının mutlak anı (ms). */
export const gunBasi = (iso: string, tz: string = PIYASA_TZ): number => yerelAn(iso, 0, 0, tz);
/** Yerel günün saat sayısı: 24; yaz saati geçişli dilimde 23 ya da 25. */
export const gunSaati = (iso: string, tz: string = PIYASA_TZ): number => Math.round((gunBasi(gunEkle(iso, 1), tz) - gunBasi(iso, tz)) / 3_600_000);
/** [bas, bit) takvim aralığının saat sayısı (yerel dilimde; 23/25 saatlik günler doğal çıkar). */
export const aralikSaati = (bas: string, bit: string, tz: string = PIYASA_TZ): number => Math.round((gunBasi(bit, tz) - gunBasi(bas, tz)) / 3_600_000);
