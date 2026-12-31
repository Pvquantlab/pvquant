import { DATASETS, EAK_VAL, type Nokta, type VeriSeti } from "./temsiliVeri";
import { KGUP_LAST, odakAdimi, type Layer } from "./oynatma";
import { aralik, puan, yuzde1, YOK } from "./bicim";

/** Üç görünümün modeli: veri setini (temsiliVeri.ts) şerit okumasına, göstergeye ve ekran okuyucu metnine çevirir.
 *  Saf ve belleklidir; çizim bilgisi (piksel, renk) taşımaz. Şerit okuması, referans telemetri tuvalinin üst şeridinin
 *  (etkin an + rozet + dört ölçüm) birebir karşılığıdır.
 *  «Adım» şeridin ve kaydırıcının okuduğu birimdir: akışta ve uzlaştırma gününde on beş dakikalık nokta, üretim programında
 *  saat (şerit ve eksendeki zaman hapı tam saat gösterir).
 *  Renk tonu sözleşmesi: «tahmin» mavi ailesi (tahmin, program, aralık), «gercek» kehribar (YALNIZ gerçekleşen üretim);
 *  fazla üretim yeşil, eksik üretim güldür. */
export type Ton = "gercek" | "tahmin" | "bant" | "sinir" | "gok" | "fark";
export type FarkYonu = "eksik" | "fazla" | "esit";
export interface Olcum {
  ad: string; deger: string;
  /** Etiketin solundaki im (yalnız seri ölçümlerinde). */
  ton?: Ton;
  /** Üzerine gelinince öne çıkan seri. */
  katman?: Layer;
  /** Sapma ölçümünün yönü: değer yeşil / gül / soluk yazılır. */
  yon?: FarkYonu;
}
export interface Okuma { etiket: string; rozet: string; rozetTonu: "gercek" | "tahmin"; olcumler: readonly Olcum[]; sesli: string }
/** Özet tablosunun satırları: etkin adımın çevresindeki üç ardışık adım. Pencere eksenin iki ucunda içeride kalır; aynı
 *  adım iki kez yazılmaz. */
export function ozetPenceresi(adet: number, merkez: number): number[] {
  const ilk = Math.max(0, Math.min(adet - 3, merkez - 1));
  return [ilk, ilk + 1, ilk + 2];
}

export interface Lejant { katman: Layer; ad: string; ton: Ton }

interface Taban {
  veri: VeriSeti;
  /** Adım sayısı ve açılışta / hareket azaltmada okunan adım. */
  adet: number;
  odak: number;
  /** Adımın noktası (programda saatin ilk çeyreği). */
  nokta(adim: number): Nokta;
  okuma(adim: number): Okuma;
  lejant: readonly Lejant[];
}
export interface TahminModeli extends Taban { tur: "tahmin" }
export interface ProgramModeli extends Taban { tur: "program" }
export interface SapmaModeli extends Taban { tur: "sapma"; /** Adımdaki sapmanın yönü. */ yon(adim: number): FarkYonu }
export type GorunumModeli = TahminModeli | ProgramModeli | SapmaModeli;

const BANT = "Kötümser–iyimser";
const sesli = (etiket: string, olcumler: readonly Olcum[]) => `${etiket}: ${olcumler.map((o) => `${o.ad} ${o.deger === YOK ? "henüz yok" : o.deger}`).join("; ")}.`;
const oku = (etiket: string, rozet: string, rozetTonu: Okuma["rozetTonu"], olcumler: readonly Olcum[]): Okuma => ({ etiket, rozet, rozetTonu, olcumler, sesli: sesli(etiket, olcumler) });
/** Onda birin yarısından küçük fark sapma sayılmaz. */
export const farkYonu = (fark: number): FarkYonu => (fark > 0.05 ? "fazla" : fark < -0.05 ? "eksik" : "esit");

function taban(veri: VeriSeti) {
  const saatlik = veri.mode === "kgup";
  const adet = saatlik ? KGUP_LAST + 1 : veri.points.length;
  return { veri, adet, odak: odakAdimi(veri.mode), nokta: (adim: number) => veri.points[Math.max(0, Math.min(adet - 1, adim)) * (saatlik ? 4 : 1)] };
}

/* ── saatlik tahmin ve aralık: üç günlük akış, on beş dakikalık ── */
function tahminKur(): TahminModeli {
  const t = taban(DATASETS.flow3d);
  return {
    tur: "tahmin", ...t,
    okuma(adim) {
      const p = t.nokta(adim);
      const bulutKaybi = Math.max(0, p.clearSky - (p.isForecast ? p.forecast : (p.actual ?? 0)));
      const bas: Olcum[] = p.isForecast
        ? [{ ad: "Tahmin", deger: yuzde1(p.forecast), ton: "tahmin", katman: "forecast" }, { ad: BANT, deger: p.p90 > 0.1 ? aralik(p.p10, p.p90) : yuzde1(0), ton: "bant", katman: "band" }]
        : [{ ad: "Gerçekleşen", deger: yuzde1(p.actual), ton: "gercek", katman: "actual" }, { ad: BANT, deger: YOK, ton: "bant", katman: "band" }];
      return oku(p.fullLabel, p.isForecast ? "Tahmin Ufku" : "Gerçekleşen", p.isForecast ? "tahmin" : "gercek",
        [...bas, { ad: "Açık gökyüzü", deger: yuzde1(p.clearSky), katman: "clearsky" }, { ad: "Bulut kaybı", deger: yuzde1(bulutKaybi) }]);
    },
    lejant: [
      { katman: "actual", ad: "Gerçekleşen", ton: "gercek" }, { katman: "forecast", ad: "Tahmin", ton: "tahmin" },
      { katman: "band", ad: BANT, ton: "bant" }, { katman: "clearsky", ad: "Açık gökyüzü", ton: "gok" },
    ],
  };
}

/* ── üretim programı: teslim günü, saatlik ── */
function programKur(): ProgramModeli {
  const t = taban(DATASETS.kgup);
  return {
    tur: "program", ...t,
    okuma(adim) {
      const p = t.nokta(adim);
      return oku(p.fullLabel, "Teslim Programı", "tahmin", [
        { ad: "KGÜP Programı", deger: yuzde1(p.kgup), ton: "tahmin", katman: "kgup" },
        { ad: BANT, deger: p.kgupP90 > 0.1 ? aralik(p.kgupP10, p.kgupP90) : yuzde1(0), ton: "bant", katman: "band" },
        { ad: "EAK Sınırı", deger: yuzde1(EAK_VAL), katman: "eak" },
        { ad: "Tavana pay", deger: yuzde1(Math.max(0, EAK_VAL - p.kgup)) },
      ]);
    },
    lejant: [
      { katman: "kgup", ad: "KGÜP Programı", ton: "tahmin" }, { katman: "band", ad: BANT, ton: "bant" },
      { katman: "eak", ad: `EAK Sınırı (${yuzde1(EAK_VAL).replace(",0", "")})`, ton: "sinir" },
    ],
  };
}

/* ── program ve gerçekleşen: uzlaştırma günü; on beş dakikalık gerçekleşen + saatlik program ── */
function sapmaKur(): SapmaModeli {
  const t = taban(DATASETS.actual);
  const fark = (adim: number) => { const p = t.nokta(adim); return (p.actual ?? 0) - p.kgup; };
  const yon = (adim: number) => farkYonu(fark(adim));
  const yonAdi = { fazla: "Fazla üretim", eksik: "Eksik üretim", esit: "Sapma" } as const;
  return {
    tur: "sapma", ...t, yon,
    okuma(adim) {
      const p = t.nokta(adim);
      return oku(p.fullLabel, "Tamamlanan Gün", "gercek", [
        { ad: "Gerçekleşen", deger: yuzde1(p.actual), ton: "gercek", katman: "actual" },
        { ad: "KGÜP Programı", deger: yuzde1(p.kgup), ton: "tahmin", katman: "kgup" },
        { ad: yonAdi[yon(adim)], deger: puan(fark(adim)), katman: "diff", yon: yon(adim) },
        { ad: "Açık gökyüzü", deger: yuzde1(p.clearSky), katman: "clearsky" },
      ]);
    },
    lejant: [
      { katman: "actual", ad: "Gerçekleşen", ton: "gercek" }, { katman: "kgup", ad: "KGÜP Programı", ton: "tahmin" },
      { katman: "diff", ad: "Eksik / Fazla sapma", ton: "fark" }, { katman: "clearsky", ad: "Açık gökyüzü", ton: "gok" },
    ],
  };
}

const bellek = new Map<string, GorunumModeli>();
function bellekli<T extends GorunumModeli>(anahtar: string, kur: () => T): T {
  if (!bellek.has(anahtar)) bellek.set(anahtar, kur());
  return bellek.get(anahtar) as T;
}

export const tahminModeli = () => bellekli("tahmin", tahminKur);
export const programModeli = () => bellekli("program", programKur);
export const sapmaModeli = () => bellekli("sapma", sapmaKur);
