/** YH-007 (27.12.2026; kapsamlı ürün denetimi G4-B01, E09) — Aylık beklenti: «Güvenli (P90)» kartları yıl yıl tablonun SATIRLARINI okur.
 *
 *  Sorun: «Güvenli (P90), 10 yıl ortalaması» kartı 500.603 MWh, aynı ekrandaki tablonun «Ömür ortalaması» satırı 489.450 MWh gösteriyordu.
 *  Kart bankable kaydından (bozunma yok), tablo P-değeri yanıtından (yıl yıl bozunma dâhil) geliyordu; aynı ad iki ayrı sayıydı.
 *
 *  Kural: kart, tablonun «Ömür ortalaması» satırıdır (`/p-degerleri` → `omur_ortalamasi`); altında bozunma oranı ve kaynağı, aynı satırda
 *  «bozunma hariç» değer yazar. «Tek yıl» kartı 1. yıl satırıdır (`tek_yil`). P-değeri yanıtı yoksa kart bankable kaydına düşer ve bunu
 *  «bozunma hariç» diye söyler; yanıt beklenirken sayı gösterilmez (iskelet). Bu dosya SAF: sayı biçimleri parametreyle gelir. */

import type { Bankable, PDegerleri } from "../api/types";

export interface P90TekYil { p90: number | null; p99: number | null }
export interface P90Ortalama {
  nYil: number; p90: number | null;
  /** «dahil»: tablonun ömür ortalaması satırı. «haric»: bankable kaydı (P-değeri yanıtı yok). */
  bozunma: "dahil" | "haric";
  bozunmaYuzdeYil: number | null; bozunmaKaynak: "ölçüm" | "varsayılan" | null;
  /** aynı N için bozunmasız P90 (yalnız «dahil» iken; yoksa null) */
  haricP90: number | null;
}
export interface P90Gelir { tip: string | null; fiyatTlMwh: number; p50Tl: number; p90TekYilTl: number; p90OrtalamaTl: number; nYil: number; bozunma: "dahil" | "haric"; not: string | null }
export interface KartBicimi { mwh: (kwh: number) => string; yuzde: (v: number) => string; tl: (v: number) => string; milyonTl: (v: number) => string }

/** Kartın bilgi simgesi: eski alt satırın açıklaması + sayının nereden geldiği. */
export const ORTALAMA_BILGI = "Yıl yıl tablonun «Ömür ortalaması» satırıdır. Yıllar arası oynaklık ortalamada küçülür; bozunma her yıl beklenen üretimi düşürür.";

const sayi = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

/** P-değeri yanıtı kartı besleyebilir mi? (hazır + ömür ortalaması satırı var) */
export function pdHazir(pd: PDegerleri | null | undefined): pd is PDegerleri & { omur_ortalamasi: NonNullable<PDegerleri["omur_ortalamasi"]> } {
  return !!pd && pd.durum === "ok" && !!pd.omur_ortalamasi && sayi(pd.omur_ortalamasi.p90) && sayi(pd.omur_ortalamasi.n_yil);
}

/** Sunucunun bozunma kaynağı cümlesinden kısa ad: «ölçüm (yıldan yıla verim kaybı, ±0,50)» → «ölçüm». */
export function bozunmaKaynagiKisa(k: string | null | undefined): "ölçüm" | "varsayılan" | null {
  const s = (k ?? "").trim().toLocaleLowerCase("tr");
  return s.startsWith("ölçüm") ? "ölçüm" : s.startsWith("varsayılan") ? "varsayılan" : null;
}

/** «Güvenli (P90), tek yıl»: tablonun 1. yıl satırıyla aynı sayı (`tek_yil`); yanıt yoksa bankable kaydı (ikisi de bozunma hariç). */
export function p90TekYil(bk: Bankable | null | undefined, pd: PDegerleri | null | undefined): P90TekYil {
  const t = pd && pd.durum === "ok" ? pd.tek_yil : undefined;
  if (t && sayi(t.p90)) return { p90: t.p90, p99: sayi(t.p99) ? t.p99 : null };
  return { p90: sayi(bk?.bir_yil?.p90) ? bk!.bir_yil!.p90 : null, p99: sayi(bk?.bir_yil?.p99) ? bk!.bir_yil!.p99 : null };
}

/** «Güvenli (P90), N yıl ortalaması». `null` = P-değeri yanıtı bekleniyor (sayı gösterilmez). */
export function p90Ortalama(bk: Bankable | null | undefined, pd: PDegerleri | null | undefined): P90Ortalama | null {
  if (pd === undefined) return null;
  if (pdHazir(pd)) {
    const o = pd.omur_ortalamasi; const h = pd.omur_ortalamasi_bozunmasiz;
    const haric = h && sayi(h.p90) && h.n_yil === o.n_yil ? h.p90 : (bk?.N_yil ?? 10) === o.n_yil && sayi(bk?.n_yil?.p90) ? bk!.n_yil!.p90 : null;
    return { nYil: o.n_yil, p90: o.p90, bozunma: "dahil", bozunmaYuzdeYil: sayi(pd.bozunma_yuzde_yil) ? pd.bozunma_yuzde_yil : null,
             bozunmaKaynak: bozunmaKaynagiKisa(pd.bozunma_kaynak), haricP90: haric };
  }
  return { nYil: sayi(bk?.N_yil) ? bk!.N_yil! : 10, p90: sayi(bk?.n_yil?.p90) ? bk!.n_yil!.p90 : null, bozunma: "haric", bozunmaYuzdeYil: null, bozunmaKaynak: null, haricP90: null };
}

/** Kartın alt satırı: «bozunma %0,50/yıl dâhil; varsayılan; bozunma hariç 22.796 MWh» · yanıt yoksa «bozunma hariç». */
export function ortalamaAlt(o: P90Ortalama, b: Pick<KartBicimi, "mwh" | "yuzde">): string {
  if (o.bozunma === "haric") return "bozunma hariç";
  const parca = [o.bozunmaYuzdeYil != null ? `bozunma ${b.yuzde(o.bozunmaYuzdeYil)}/yıl dâhil` : "bozunma dâhil"];
  if (o.bozunmaKaynak) parca.push(o.bozunmaKaynak);
  if (o.haricP90 != null) parca.push(`bozunma hariç ${b.mwh(o.haricP90)} MWh`);
  return parca.join("; ");
}

/** Gelir cümlesinin sayıları: P-değeri yanıtından (kartlarla aynı P-değerleri, ortalama bozunma dâhil); yoksa bankable kaydından (bozunma hariç).
 *  `tlGorunur` yanlışsa (izleyici; lib/rol.tlGorur) null: sunucu da iki yanıttan `gelir` bloğunu düşer. */
export function p90Gelir(bk: Bankable | null | undefined, pd: PDegerleri | null | undefined, tlGorunur = true): P90Gelir | null {
  if (!tlGorunur) return null;   // R4 (çapraz denetim EK-1): izleyicide gelir cümlesi kurulmaz — iki kaynak da (P-değerleri, bankable) okunmaz
  const g = pdHazir(pd) ? pd.gelir : undefined;
  if (g && sayi(g.fiyat_tl_mwh) && sayi(g.p90_omur_ortalamasi_tl)) {
    return { tip: g.tip ?? null, fiyatTlMwh: g.fiyat_tl_mwh, p50Tl: g.p50_tl, p90TekYilTl: g.p90_1yil_tl, p90OrtalamaTl: g.p90_omur_ortalamasi_tl, nYil: g.n_yil, bozunma: "dahil", not: g.not ?? null };
  }
  const e = bk?.gelir;
  if (pd === undefined || !e || !sayi(e.fiyat_tl_mwh)) return null;
  return { tip: e.tip ?? null, fiyatTlMwh: e.fiyat_tl_mwh, p50Tl: e.p50_tl, p90TekYilTl: e.p90_1yil_tl, p90OrtalamaTl: e.p90_nyil_tl, nYil: sayi(bk?.N_yil) ? bk!.N_yil! : 10, bozunma: "haric", not: e.not ?? null };
}

/** «Gelir (tarife: sabit, 2.800 TL/MWh): P50 68,04 milyon TL/yıl, P90 tek yıl 62,63 milyon TL, P90 10 yıl ortalaması 62,14 milyon TL (bozunma dâhil).» */
export function gelirCumlesi(g: P90Gelir, b: Pick<KartBicimi, "tl" | "milyonTl">): string {
  return `Gelir (tarife: ${g.tip ?? "tanımlı"}, ${b.tl(g.fiyatTlMwh)} TL/MWh): P50 ${b.milyonTl(g.p50Tl)} milyon TL/yıl, P90 tek yıl ${b.milyonTl(g.p90TekYilTl)} milyon TL, `
    + `P90 ${g.nYil} yıl ortalaması ${b.milyonTl(g.p90OrtalamaTl)} milyon TL (bozunma ${g.bozunma === "dahil" ? "dâhil" : "hariç"}).${g.not ? " " + g.not + "." : ""}`;
}
