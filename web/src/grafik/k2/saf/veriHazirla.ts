/** K2 Teal — veri hazırlama (direktif §4.2 «veriHazirla», §5.2a bant durumları, §5.3 eksik veri).
 *  Girdi sayfa sözleşmesidir (TahminNoktasi: ts = aralık BAŞI UTC; p10/p90/p25/p75 null olabilir; GercekNoktasi; gunes).
 *  Veri DEĞİŞTİRİLMEZ: yumuşatma, ara değer, null→0, kantil genişletme, P90 kırpma YOK. Kantil sırası bozuksa o saatte bant
 *  çizilmez (P50 kalır) ve sayılır. Bant durumu saat saat belirlenir. DOM yok; node:test ile sınanır. */
import type { GercekNoktasi, GunesCifti, TahminNoktasi } from "../../tipler";
import { SAAT_MS, kesirSaat, toMs, yerel } from "./bicim";

export type BantDurumu = "tam" | "ic-yok" | "dis-yok" | "yok" | "bozuk";
export type Satir = {
  i: number; t: number; bit: number; gun: string; saat: number;
  gecmis: boolean; suruyor: boolean;
  p10: number | null; p25: number | null; p50: number | null; p75: number | null; p90: number | null;
  /** null = ölçüm yok (gece 0 ile karıştırılmaz) */
  olculen: number | null;
  bant: BantDurumu;
  /** gündüz geçmiş saatte ölçüm yok (son ölçümden sonrası boşluk sayılmaz) */
  olcumBoslugu: boolean;
  p90AcAsimi: boolean;
};
export type Gunes = { gun: string; dogus: number; batis: number; dogusSaat: number; batisSaat: number };
export type Bosluk = { bas: number; bit: number; n: number; iBas: number; iBit: number };
export type Veri = {
  satir: Satir[]; simdi: number; adim: number; tz: string; acKw: number | null;
  gunes: Gunes[]; gunesGun: Map<string, Gunes>;
  bosluk: Bosluk[];
  /** E11 sayımları */
  sorun: { bozukSira: number; bantsiz: number; icBantsiz: number; disBantsiz: number; duzenli: boolean };
  sonOlcumMs: number | null;
  enBuyukKw: number;
  /** yalnız serinin (P90, P50, ölçülen) en büyük değeri; AC sınırı dahil değil */
  seriTepesiKw: number;
};

const sayiMi = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/** Bir saatin bant durumu (§5.2a). Sıra denetimi mevcut kantiller arasında yapılır: p10≤p25≤p50≤p75≤p90. */
export function bantDurumu(p: { p10: number | null; p25: number | null; p50: number | null; p75: number | null; p90: number | null }): BantDurumu {
  const sira = [p.p10, p.p25, p.p50, p.p75, p.p90].filter(sayiMi);
  for (let k = 1; k < sira.length; k++) if (sira[k - 1] > sira[k]) return "bozuk";
  const dis = sayiMi(p.p10) && sayiMi(p.p90), ic = sayiMi(p.p25) && sayiMi(p.p75);
  return dis && ic ? "tam" : dis ? "ic-yok" : ic ? "dis-yok" : "yok";
}

export function veriHazirla(g: { forecast: TahminNoktasi[]; actual?: GercekNoktasi[]; gunes?: GunesCifti[]; nowMs: number; tz: string; acKw: number | null }): Veri {
  const { tz, nowMs: simdi } = g;
  const adim = SAAT_MS;
  const sirali = g.forecast.map((p) => ({ p, t: toMs(p.ts) })).filter((x) => Number.isFinite(x.t)).sort((a, b) => a.t - b.t);
  let duzenli = true;
  for (let k = 1; k < sirali.length; k++) if (sirali[k].t - sirali[k - 1].t !== adim) duzenli = false;
  const olcumMap = new Map<number, number>();
  for (const a of g.actual ?? []) { const ms = toMs(a.ts); if (Number.isFinite(ms) && sayiMi(a.kw)) olcumMap.set(ms, a.kw); }
  const sorun = { bozukSira: 0, bantsiz: 0, icBantsiz: 0, disBantsiz: 0, duzenli };
  const satir: Satir[] = sirali.map(({ p, t }, i) => {
    const y = yerel(t, tz);
    const ham = { p10: sayiMi(p.p10) ? p.p10 : null, p25: sayiMi(p.p25) ? p.p25 : null, p50: sayiMi(p.p50) ? p.p50 : null, p75: sayiMi(p.p75) ? p.p75 : null, p90: sayiMi(p.p90) ? p.p90 : null };
    const bant = bantDurumu(ham);
    if (bant === "bozuk") sorun.bozukSira++; else if (bant === "yok") sorun.bantsiz++; else if (bant === "ic-yok") sorun.icBantsiz++; else if (bant === "dis-yok") sorun.disBantsiz++;
    const bozuk = bant === "bozuk";
    const olc = olcumMap.get(t);
    return {
      i, t, bit: t + adim, gun: y.gun, saat: y.saat,
      gecmis: t < simdi, suruyor: t <= simdi && simdi < t + adim,
      p10: bozuk ? null : ham.p10, p25: bozuk ? null : ham.p25, p50: ham.p50, p75: bozuk ? null : ham.p75, p90: bozuk ? null : ham.p90,
      olculen: olc == null ? null : olc,
      bant, olcumBoslugu: false,
      p90AcAsimi: g.acKw != null && sayiMi(ham.p90) && ham.p90 > g.acKw,
    };
  });
  // güneş (astronomik; API'den, istemci UYDURMAZ)
  const gunes: Gunes[] = (g.gunes ?? []).map((c) => ({ dogus: toMs(c.dogus), batis: toMs(c.batis) }))
    .filter((c) => Number.isFinite(c.dogus) && Number.isFinite(c.batis) && c.batis > c.dogus)
    .map((c) => ({ gun: yerel(c.dogus, tz).gun, dogus: c.dogus, batis: c.batis, dogusSaat: kesirSaat(c.dogus, tz), batisSaat: kesirSaat(c.batis, tz) }));
  const gunesGun = new Map(gunes.map((c) => [c.gun, c]));
  // ölçüm boşlukları: gündüz geçmiş saatte olculen null; son ölçümden sonrası kesinti sayılmaz (§5.3)
  const sonOlcumMs = satir.reduce<number | null>((a, s) => (s.olculen !== null && (a === null || s.t > a) ? s.t : a), null);
  const bosluk: Bosluk[] = [];
  let acik: Bosluk | null = null;
  for (const s of satir) {
    const gs = gunesGun.get(s.gun);
    const gunduz = !!gs && s.bit > gs.dogus && s.t < gs.batis;
    const eksik = sonOlcumMs !== null && s.t <= sonOlcumMs && s.olculen === null && gunduz;
    s.olcumBoslugu = eksik;
    if (eksik && !acik) acik = { bas: s.t, bit: s.bit, n: 1, iBas: s.i, iBit: s.i };
    else if (eksik && acik) { acik.bit = s.bit; acik.n++; acik.iBit = s.i; }
    else if (acik) { bosluk.push(acik); acik = null; }
  }
  if (acik) bosluk.push(acik);
  // 26.12.2026: seri tepesi AC sınırından AYRI tutulur: eksen, sınırı yalnız seri ona yaklaştığında kapsar (saf/olcek.ts eksenTepesi). enBuyukKw (sınır dahil)
  // birim seçimi içindir ve değişmedi.
  const seriTepesiKw = Math.max(0, ...satir.map((s) => Math.max(s.p90 ?? 0, s.olculen ?? 0, s.p50 ?? 0)));
  const enBuyukKw = Math.max(g.acKw ?? 0, seriTepesiKw);
  return { satir, simdi, adim, tz, acKw: g.acKw, gunes, gunesGun, bosluk, sorun, sonOlcumMs, enBuyukKw, seriTepesiKw };
}

/** Saat gündüzde mi (astronomik; çift yoksa bilinmiyor → false). */
export function gunduzMu(v: Veri, s: Satir): boolean { const gs = v.gunesGun.get(s.gun); return !!gs && s.bit > gs.dogus && s.t < gs.batis; }
export function geceMi(v: Veri, s: Satir): boolean { const gs = v.gunesGun.get(s.gun); return !!gs && (s.bit <= gs.dogus || s.t >= gs.batis); }
