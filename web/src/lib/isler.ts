/** P-1 (24.11.2026) — gece işleri tablosu: kayıtları yerel (TSİ) güne göre gruplar ve gün özeti üretir.
 *  Saf; sıralama girdideki gibi (sunucu zamana göre azalan verir). Sayı uydurulmaz: yalnız verilen kayıtlar sayılır. */
export interface IsSatiri { is: string; zaman: string; sure_sn: number | null; tamam: boolean; durum?: string; kod?: string }
export interface GunGrubu { gun: string; etiket: string; satirlar: IsSatiri[]; tamam: number; atlandi: number; basarisiz: number }

const TZ = "Europe/Istanbul";

export function gunAnahtari(iso: string, tz: string = TZ): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(iso));   // YYYY-MM-DD
}

export function gunEtiketi(iso: string, tz: string = TZ): string {
  return new Intl.DateTimeFormat("tr-TR", { timeZone: tz, day: "numeric", month: "long", weekday: "long" }).format(new Date(iso));
}

export function gunlereGrupla(isler: IsSatiri[], tz: string = TZ): GunGrubu[] {
  const out: GunGrubu[] = [];
  for (const x of isler) {
    const gun = gunAnahtari(x.zaman, tz);
    let g = out[out.length - 1];
    if (!g || g.gun !== gun) { g = { gun, etiket: gunEtiketi(x.zaman, tz), satirlar: [], tamam: 0, atlandi: 0, basarisiz: 0 }; out.push(g); }
    g.satirlar.push(x);
    if (x.durum === "atlandi") g.atlandi += 1; else if (x.tamam) g.tamam += 1; else g.basarisiz += 1;
  }
  return out;
}

export function grupOzeti(g: GunGrubu): string {
  const p = [`${g.tamam} tamam`];
  if (g.atlandi) p.push(`${g.atlandi} atlandı`);
  if (g.basarisiz) p.push(`${g.basarisiz} başarısız`);
  return p.join(" · ");
}

/** Dalga 2-A (YH-025, 27.12.2026): Veri yükleme sayfasındaki TEK durum satırı — iş günlüğü tablosunun yerine. Saf.
 *  Öncelik: sunucunun gerçek bayatlık notu (gece işleri çalışmıyor) → pencerede başarısız iş → sunucunun bilgi notu (santral yok / ilk gece)
 *  → «başarısız işlem yok». «Atlandı» (veri yazılmadı) başarısız DEĞİLDİR ve uyarı üretmez. Sayı uydurulmaz: yalnız verilen kayıtlar sayılır. */
export interface GeceDurumu { ton: "tamam" | "uyari" | "bilgi"; metin: string; basarisiz: number }
export function geceDurumu(j: { isler: IsSatiri[]; pencere_saat: number; not?: string | null; seviye?: "uyari" | "bilgi" | null; son_gece_isi?: string | null },
                           zaman: (iso: string) => string): GeceDurumu {
  const dusen = j.isler.filter((x) => !x.tamam && x.durum !== "atlandi");
  if (j.not && j.seviye !== "bilgi") return { ton: "uyari", metin: j.not, basarisiz: dusen.length };
  if (dusen.length > 0) {
    const son = dusen[0];   // sıra sunucudan: zamana göre azalan
    return { ton: "uyari", basarisiz: dusen.length,
             metin: `Son ${j.pencere_saat} saatte ${dusen.length} otomatik işlem başarısız oldu (son: ${son.is}, ${zaman(son.zaman)}).` };   // «ayrıntısını PVQuant ekibi izler» kartın alt notunda: iki kez yazılmaz
  }
  if (j.not) return { ton: "bilgi", metin: j.not, basarisiz: 0 };
  return { ton: "tamam", basarisiz: 0, metin: `Son ${j.pencere_saat} saatte başarısız otomatik işlem yok${j.son_gece_isi ? ` · son gece işlemi ${zaman(j.son_gece_isi)}` : ""}.` };
}
