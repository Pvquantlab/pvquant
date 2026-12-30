import { AKIS_GUNLERI, BUGUN, CEYREK, EAK_ORANI, GORELI_ADLAR, PENCERE, SAAT_SAYISI, SIMDI_CEYREGI, TESLIM_GUNU, UZLASTIRMA_GUNU, ceyrekGunu, teslimGunu, uzlastirmaGunu,
  type CeyrekDegeri, type ProgramSaati, type UzlastirmaSaati } from "./temsiliVeri";
import { sikistir, sureAgirliklari, zamanEgrisi } from "./olcek";
import { aralik, puan, saatAdi, yuzde1, yuzdeYa, YOK } from "./bicim";

/** Üç görünümün modeli: veri motorundaki günleri tuval motorunun (cizim.ts) okuduğu dizilere ve şerit okumasına çevirir.
 *  Saf ve belleklidir; çizim bilgisi (piksel, renk) taşımaz.
 *  Yatay eksen 0–1 «konum»dur. Adım i, [i / adet, (i + 1) / adet) dilimidir; eğri noktası dilimin ortasındadır, plato ve
 *  çubuk dilimi doldurur, eksen işareti dilimin başlangıç sınırıdır.
 *  Renk tonu sözleşmesi: «tahmin» mavi ailesi (tahmin, program, aralık), «gercek» kehribar (YALNIZ gerçekleşen üretim);
 *  sapma çubuklarında fazla üretim yeşil, eksik üretim kırmızıdır. */
export type Ton = "gercek" | "tahmin" | "bant" | "sinir" | "eksik" | "fazla" | "notr";
export interface Olcum { ad: string; deger: string; ton: Ton }
export interface Okuma { etiket: string; simdi: boolean; olcumler: readonly Olcum[]; sesli: string }
export interface Isaret { konum: number; ad: string; ikincil?: boolean }

interface Taban {
  /** İmlecin ve şeridin adım sayısı (tahmin: çeyrek saat; program ve sapma: saat). */
  adet: number;
  /** Açılışta ve hareket azaltmada okunan adım. */
  odak: number;
  sayfa: number;
  /** Bir tam turun süresi (ms). */
  sure: number;
  /** Akış zamanı (0–1) → konum (0–1): gece hızlı geçilir. Verilmezse zaman konuma eşittir. */
  zaman?(u: number): number;
  okuma(i: number): Okuma;
  /** Konumdaki saat, çeyreğe yuvarlanmış («15:45»): eksendeki zaman hapı. */
  saat(konum: number): string;
  /** Eksenin sabit işaretleri. */
  isaretler: readonly Isaret[];
}

const sesli = (etiket: string, simdi: boolean, olcumler: readonly Olcum[]) =>
  `${etiket}${simdi ? ", şimdi" : ""}: ${olcumler.map((o) => `${o.ad} ${o.deger === YOK ? "henüz yok" : o.deger}`).join("; ")}.`;
const iki = (v: number) => String(v).padStart(2, "0");
/** Başlangıç saati ve saat sayısı verilen eksende konumun çeyreğe yuvarlanmış saati. */
const hapSaati = (ilk: number, saatSayisi: number) => (konum: number) => {
  const c = Math.floor(sikistir(konum, 0, 1 - 1e-9) * saatSayisi * CEYREK) + ilk * CEYREK;
  return `${iki(Math.floor(c / CEYREK) % SAAT_SAYISI)}:${iki((c % CEYREK) * (60 / CEYREK))}`;
};

/* ── saatlik tahmin ve aralık: üç günlük akış, on beş dakikalık ── */
export interface TahminModeli extends Taban {
  tur: "tahmin";
  degerler: readonly CeyrekDegeri[];
  /** «Şimdi» adımı ve konumu (adımın ortası). */
  simdi: number;
  simdiKonum: number;
  gunSayisi: number;
}

function tahminKur(): TahminModeli {
  const degerler = AKIS_GUNLERI.flatMap((g) => ceyrekGunu(g));
  const adet = degerler.length, gunBoyu = SAAT_SAYISI * CEYREK;
  const simdi = AKIS_GUNLERI.indexOf(BUGUN) * gunBoyu + SIMDI_CEYREGI;
  const okuma = (i: number): Okuma => {
    const d = degerler[i];
    const etiket = `${GORELI_ADLAR[d.gun]} ${iki(d.saat)}:${iki(d.dakika)}`;
    const olcumler: Olcum[] = [
      { ad: "Gerçekleşen", deger: yuzdeYa(d.gercek), ton: "gercek" },
      { ad: "Tahmin", deger: yuzde1(d.tahmin), ton: "tahmin" },
      { ad: "Aralık", deger: aralik(d.kotumser, d.iyimser), ton: "bant" },
    ];
    return { etiket, simdi: i === simdi, olcumler, sesli: sesli(etiket, i === simdi, olcumler) };
  };
  // gece çeyrekleri saat başına tek ağırlıkla sayılır: akış geceyi hızla geçer
  const saatlik = Array.from({ length: adet / CEYREK }, (_, s) => degerler.slice(s * CEYREK, (s + 1) * CEYREK).some((d) => d.tavan > 0));
  return {
    tur: "tahmin", adet, odak: simdi, sayfa: CEYREK, sure: 26000, degerler, simdi, simdiKonum: (simdi + 0.5) / adet, gunSayisi: AKIS_GUNLERI.length,
    zaman: zamanEgrisi(sureAgirliklari(saatlik)),
    okuma,
    saat: hapSaati(0, AKIS_GUNLERI.length * SAAT_SAYISI),
    isaretler: AKIS_GUNLERI.flatMap((g, n) => [
      { konum: n / AKIS_GUNLERI.length, ad: GORELI_ADLAR[g] },
      { konum: (n + 0.5) / AKIS_GUNLERI.length, ad: saatAdi(12), ikincil: true },
    ]),
  };
}

/** Üretim penceresinin ekseni: üçer saatlik işaretler, dilim sınırında. */
const SAAT_ISARETLERI = [6, 9, 12, 15, 18] as const;
const PENCERE_SAATI = PENCERE[1] - PENCERE[0] + 1;
const pencereIsaretleri: readonly Isaret[] = SAAT_ISARETLERI.map((s) => ({ konum: (s - PENCERE[0]) / PENCERE_SAATI, ad: saatAdi(s), ikincil: s % 6 !== 0 }));
const pencerede = (s: { saat: number }) => s.saat >= PENCERE[0] && s.saat <= PENCERE[1];

/* ── üretim programı: teslim günü, saatlik plato ── */
export interface ProgramModeli extends Taban {
  tur: "program";
  saatler: readonly ProgramSaati[];
  eak: number;
}

function programKur(): ProgramModeli {
  const saatler = teslimGunu().filter(pencerede);
  const okuma = (i: number): Okuma => {
    const s = saatler[i];
    const etiket = `${GORELI_ADLAR[TESLIM_GUNU]} ${saatAdi(s.saat)}`;
    const olcumler: Olcum[] = [
      { ad: "Program", deger: yuzde1(s.program), ton: "tahmin" },
      { ad: "Kötümser–iyimser", deger: aralik(s.kotumser, s.iyimser), ton: "bant" },
      { ad: "EAK", deger: yuzde1(s.eak), ton: "sinir" },
    ];
    return { etiket, simdi: false, olcumler, sesli: sesli(etiket, false, olcumler) };
  };
  return {
    tur: "program", adet: saatler.length, odak: saatler.reduce((en, s, i) => (s.program > saatler[en].program ? i : en), 0), sayfa: 3, sure: 16000,
    saatler, eak: EAK_ORANI, okuma, saat: hapSaati(PENCERE[0], PENCERE_SAATI), isaretler: pencereIsaretleri,
  };
}

/* ── program ve gerçekleşen: uzlaştırma günü; üstte çeyreklik gerçekleşen + saatlik program, altta saatlik sapma ── */
export interface SapmaModeli extends Taban {
  tur: "sapma";
  saatler: readonly UzlastirmaSaati[];
  /** Gerçekleşen üretim, on beş dakikalık (saat başına dört değer). */
  gercek: readonly number[];
  /** Sapma panelinin ölçeği: en büyük mutlak fark. */
  enBuyukFark: number;
}

function sapmaKur(): SapmaModeli {
  const saatler = uzlastirmaGunu();
  const yonAdi = { eksik: "Eksik üretim", fazla: "Fazla üretim", esit: "Sapma" } as const;
  const okuma = (i: number): Okuma => {
    const s = saatler[i];
    const etiket = `${GORELI_ADLAR[UZLASTIRMA_GUNU]} ${saatAdi(s.saat)}`;
    const olcumler: Olcum[] = [
      { ad: "Gerçekleşen", deger: yuzde1(s.gercek), ton: "gercek" },
      { ad: "KGÜP", deger: yuzde1(s.program), ton: "tahmin" },
      { ad: yonAdi[s.yon], deger: puan(s.fark), ton: s.yon === "esit" ? "notr" : s.yon },
    ];
    return { etiket, simdi: false, olcumler, sesli: sesli(etiket, false, olcumler) };
  };
  return {
    tur: "sapma", adet: saatler.length, odak: saatler.reduce((en, s, i) => (s.fark < saatler[en].fark ? i : en), 0), sayfa: 3, sure: 16000,
    saatler, gercek: ceyrekGunu(UZLASTIRMA_GUNU).filter(pencerede).map((d) => d.gercek ?? 0),
    enBuyukFark: Math.max(...saatler.map((s) => Math.abs(s.fark))),
    okuma, saat: hapSaati(PENCERE[0], PENCERE_SAATI), isaretler: pencereIsaretleri,
  };
}

export type GorunumModeli = TahminModeli | ProgramModeli | SapmaModeli;

const bellek = new Map<string, GorunumModeli>();
function bellekli<T extends GorunumModeli>(anahtar: string, kur: () => T): T {
  if (!bellek.has(anahtar)) bellek.set(anahtar, kur());
  return bellek.get(anahtar) as T;
}

export const tahminModeli = () => bellekli("tahmin", tahminKur);
export const programModeli = () => bellekli("program", programKur);
export const sapmaModeli = () => bellekli("sapma", sapmaKur);
