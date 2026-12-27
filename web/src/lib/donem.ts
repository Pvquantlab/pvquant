/** v2.595 (Faz 3 F3-H) — dönem seçenekleri (FinansalEtki'den ortak kullanıma taşındı; v2.584): kod biçimleri arka uçla aynı
 *  (YYYY-MM-DD | YYYY-Wnn | YYYY-MM | YYYY-QN | YYYY). Bugünden geriye: 14 gün, 8 hafta, 12 ay (süren ay dâhil), 4 çeyrek, 2 yıl. */
import type { FinansDonemTur } from "../api/types";
import { gunEkle, isoHaftaGun, PIYASA_TZ, yerelGun } from "./takvim.ts";   // T4.5-C (F-16): gün cihazdan değil işlevin diliminden
export type { FinansDonemTur };
export const TUR_AD: Record<FinansDonemTur, string> = { gun: "gün", hafta: "hafta", ay: "ay", ceyrek: "çeyrek", yil: "yıl" };
export const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const p2 = (n: number) => String(n).padStart(2, "0");

export function isoHafta(d: Date): [number, number] {
  const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate())); const gun = t.getUTCDay() || 7;
  t.setUTCDate(t.getUTCDate() + 4 - gun); const y = t.getUTCFullYear(); const bas = Date.UTC(y, 0, 1);
  return [y, Math.ceil(((t.getTime() - bas) / 86400000 + 1) / 7)];
}

/** T4.5-C (F-16): «bugün» CİHAZIN değil İŞLEVİN saat dilimindeki gündür — `tz` verilmezse piyasa dilimi (Europe/Istanbul), santrale bağlı
 *  ekranlarda santralin dilimi (plants.tz; sunucudaki donem_cozumle ile aynı kural). Eskiden seçenekler cihazın yerel tarihinden kuruluyordu:
 *  31 Ara 2026 21:30 UTC anında (İstanbul 1 Oca 00:30) UTC ve New York cihazları ilk ay olarak 2026-12, İstanbul ve Tokyo 2027-01 veriyordu.
 *  `bugun` mutlak bir andır; hangi cihazda üretildiği sonucu değiştirmez. */
export function donemSecenekleri(tur: FinansDonemTur, bugun: Date = new Date(), tz: string = PIYASA_TZ): { kod: string; etiket: string }[] {
  const out: { kod: string; etiket: string }[] = [];
  const gun0 = yerelGun(bugun, tz); const [y0, m0] = gun0.split("-").map(Number);
  if (tur === "gun") for (let i = 1; i <= 14; i++) { const g = gunEkle(gun0, -i); const [y, m, d] = g.split("-").map(Number); out.push({ kod: g, etiket: `${d} ${AYLAR[m - 1]} ${y}` }); }
  if (tur === "hafta") for (let i = 1; i <= 8; i++) { const [y, h] = isoHaftaGun(gunEkle(gun0, -7 * i)); out.push({ kod: `${y}-W${p2(h)}`, etiket: `${y}, ${h}. hafta` }); }
  if (tur === "ay") for (let i = 0; i < 12; i++) { let y = y0, m = m0 - i; while (m <= 0) { m += 12; y -= 1; } out.push({ kod: `${y}-${p2(m)}`, etiket: `${AYLAR[m - 1]} ${y}${i === 0 ? " (süren)" : ""}` }); }
  if (tur === "ceyrek") { const q0 = Math.floor((m0 - 1) / 3); for (let i = 0; i < 4; i++) { let q = q0 - i, y = y0; while (q < 0) { q += 4; y -= 1; } out.push({ kod: `${y}-Q${q + 1}`, etiket: `${y}, ${q + 1}. çeyrek${i === 0 ? " (süren)" : ""}` }); } }
  if (tur === "yil") for (let i = 0; i < 2; i++) { const y = y0 - i; out.push({ kod: String(y), etiket: `${y}${i === 0 ? " (süren)" : ""}` }); }
  return out;
}

/** Varsayılan dönem kodu: ay / çeyrek / yılda son TAM dönem, gün / haftada en yeni tamamlanmış dönem — sayfalar ve ön ısıtma aynı kuralı kullanır. */
export function varsayilanDonem(tur: FinansDonemTur, bugun: Date = new Date(), tz: string = PIYASA_TZ): string {
  const s = donemSecenekleri(tur, bugun, tz);
  return (tur === "ay" || tur === "ceyrek" || tur === "yil") && s[1] ? s[1].kod : s[0].kod;
}

/** 15.11.2026 (Genel bakış turu; 02.11 inceleme kuralı ortaklaştı): dönem kodu (2026-09 | 2026-Q3 | 2026 | 2026-W37 | 2026-09-14) ekranda ham
 *  görünmez — seçicideki etiketin aynısı. Tanınmayan biçim olduğu gibi döner (uydurma yok). */
export function donemEtiket(kod: string): string {
  const ay = /^(\d{4})-(\d{2})$/.exec(kod); if (ay) return `${AYLAR[Number(ay[2]) - 1] ?? ay[2]} ${ay[1]}`;
  const q = /^(\d{4})-Q([1-4])$/.exec(kod); if (q) return `${q[1]} ${q[2]}. çeyrek`;
  const h = /^(\d{4})-W(\d{2})$/.exec(kod); if (h) return `${h[1]}, ${Number(h[2])}. hafta`;
  const g = /^(\d{4})-(\d{2})-(\d{2})$/.exec(kod); if (g) return `${Number(g[3])} ${AYLAR[Number(g[2]) - 1] ?? g[2]} ${g[1]}`;
  return /^\d{4}$/.test(kod) ? `${kod} yılı` : kod;
}

/** YH-010 (kapsamlı ürün denetimi G7-B18): dönem kodundan dönem türü — 2026-12 ay · 2026-Q4 çeyrek · 2026 yıl · 2026-W52 hafta · 2026-12-26 gün.
 *  Tanınmayan biçim null (uydurma yok). */
export function donemTuru(kod: string): FinansDonemTur | null {
  if (/^\d{4}-(0[1-9]|1[0-2])$/.test(kod)) return "ay";
  if (/^\d{4}-Q[1-4]$/.test(kod)) return "ceyrek";
  if (/^\d{4}-W\d{2}$/.test(kod)) return "hafta";
  if (/^\d{4}-\d{2}-\d{2}$/.test(kod)) return "gun";
  return /^\d{4}$/.test(kod) ? "yil" : null;
}

const DONEM_ANAHTARI = "donem";
/** YH-010: adres sorgusundaki dönem (`?donem=2026-12`) — Genel bakış bağlantısı Finansal etki'yi bandın dönemiyle açar. Yalnız seçicide BUGÜN
 *  sunulan bir dönem kabul edilir; geçersiz biçim, gelecek ya da seçicide olmayan dönem yok sayılır (sayfa varsayılan dönemiyle açılır). */
export function donemSorgusu(search: string, bugun: Date = new Date(), tz: string = PIYASA_TZ): { tur: FinansDonemTur; kod: string } | null {
  const kod = new URLSearchParams(search).get(DONEM_ANAHTARI) ?? ""; const tur = donemTuru(kod);
  return tur && donemSecenekleri(tur, bugun, tz).some((s) => s.kod === kod) ? { tur, kod } : null;
}
/** Dönemi taşıyan göreli adres: `kod` null ise anahtar silinir; öbür sorgu anahtarları ve `#sayfa/santral` korunur (Santralim `?sekme=` kalıbı). */
export function donemAdresi(pathname: string, search: string, hash: string, kod: string | null): string {
  const q = new URLSearchParams(search);
  if (kod === null) q.delete(DONEM_ANAHTARI); else q.set(DONEM_ANAHTARI, kod);
  const s = q.toString();
  return `${pathname}${s ? `?${s}` : ""}${hash}`;
}

/** T4.5-C (F-02): dönem aralığının yanındaki not. Sunucu `suruyor` (örnek kip `suren`) verir: dönemin SON GÜNÜNDE pencere kırpılmamıştır
 *  (kirpildi=false) ama dönem sürmektedir → «(süren)». Kırpılmış ama sürmeyen (kapandı, gece hesabı henüz yok) → «(gece hesabı bekleniyor)».
 *  Alan yoksa (eski kayıt) eski kural: kirpildi → «(süren)». Saf; test edilir. */
export function donemSurenNotu(d: { kirpildi: boolean; suruyor?: boolean; suren?: boolean }): string {
  const suren = d.suruyor ?? d.suren;
  if (suren === true) return " (süren)";
  if (d.kirpildi) return suren === false ? " (gece hesabı bekleniyor)" : " (süren)";
  return "";
}

/** T4.5-C (F-16): «bugün» santralin dilimindedir (sunucu: aylik_rapor_service → plants.tz); cihazın saat dilimi listeyi değiştirmez. */
export function raporDonemSecenekleri(simdi: Date = new Date(), tz: string = PIYASA_TZ): { kod: string; etiket: string }[] {
  const [y, m] = yerelGun(simdi, tz).split("-").map(Number); const out: { kod: string; etiket: string }[] = [];
  for (let i = 1; i <= 12; i++) { let yy = y, mm = m - i; while (mm <= 0) { mm += 12; yy -= 1; } out.push({ kod: `${yy}-${String(mm).padStart(2, "0")}`, etiket: `${AYLAR[mm - 1]} ${yy}` }); }
  const qBu = Math.ceil(m / 12 * 4);
  for (let i = 0; i < 4; i++) { let q = qBu - i, yy = y; while (q <= 0) { q += 4; yy -= 1; } if (i > 0 || m % 3 !== 1) out.push({ kod: `${yy}-Q${q}`, etiket: `${yy} ${q}. çeyrek` }); }
  out.push({ kod: String(y), etiket: `${y} yılı (bugüne kadar)` }, { kod: String(y - 1), etiket: `${y - 1} yılı` });
  return out;
}
export const raporOncekiAy = (simdi: Date = new Date(), tz: string = PIYASA_TZ): string => { const [y, m] = yerelGun(simdi, tz).split("-").map(Number); return m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, "0")}`; };
