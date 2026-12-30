import { BUGUN, GORELI_ADLAR, GUN_ADLARI, SAAT_SAYISI, SIMDI_SAATI, akis, teslimGunu, uzlastirmaGunu, type ProgramSaati, type SaatDegeri, type UzlastirmaSaati } from "./temsiliVeri";
import { TUVAL_W, bantAlani, basamakAlani, basamakYolu, egriAlani, egriDegeri, egriKesici, egriYolu, sikistir, sureAgirliklari, yOran, zamanEgrisi, type Basamak, type Nokta } from "./olcek";
import { aralik, puan, saatAdi, yuzde1, yuzdeYa, YOK } from "./bicim";
import type { OynatmaDurumu } from "./oynatma";

/** Üç görünümün modeli: veri motorundaki günleri tuval geometrisine ve şerit okumasına çevirir. Saf ve belleklidir
 *  (çizim bileşenleri her karede yalnız ilerlemeye bağlı birkaç niteliği değiştirir; yollar bir kez yazılır).
 *  Saat dilimi hizası üç görünümde AYNIDIR: adım i, tuvalin [i / adet, (i + 1) / adet) yatay dilimidir ve [s:00, s+1:00)
 *  saatini taşır. Basamak ve sütun dilimi doldurur; eğrinin noktası, imleç çizgisi ve «Şimdi» çizgisi dilimin ORTASINDADIR
 *  (saatlik ortalama dilimin ortasına yazılır); eksen işareti dilimin başlangıç sınırıdır. Yarım saatlik kayma yoktur.
 *  Renk tonu sözleşmesi: «tahmin» mavi ailesi (tahmin, program, aralık), «gercek» amber (YALNIZ gerçekleşen üretim). */
export type Ton = "gercek" | "tahmin" | "bant" | "sinir" | "eksik" | "fazla" | "notr";
export interface Olcum { ad: string; deger: string; ton: Ton }
export interface Okuma { etiket: string; simdi: boolean; olcumler: readonly Olcum[]; sesli: string }

interface Taban {
  adet: number;
  /** Akış beklerken ve klavye odağında okunan saat. */
  odak: number;
  sayfa: number;
  /** Akış zamanı (0–1) → tuval konumu (0–1): gece adımları hızlı geçilir, süre üretim penceresine harcanır. */
  zaman(u: number): number;
  okuma(i: number): Okuma;
  /** Şeritte ve vurguda geçerli olan saat: tarama imleci, yoksa akışın ucu, o da yoksa odak saati. */
  aktif(d: OynatmaDurumu): number;
}

const sesli = (etiket: string, simdi: boolean, olcumler: readonly Olcum[]) =>
  `${etiket}${simdi ? ", şimdi" : ""}: ${olcumler.map((o) => `${o.ad} ${o.deger === YOK ? "henüz yok" : o.deger}`).join("; ")}.`;

/* ── saatlik tahmin ve aralık (çok günlü akış) ── */
export interface TahminModeli extends Taban {
  tur: "tahmin";
  duzen: "hafta" | "goreli";
  gunAdlari: readonly string[];
  degerler: readonly SaatDegeri[];
  /** «Şimdi» adımı ve tuvaldeki yeri. */
  simdi: number;
  simdiX: number;
  x(i: number): number;
  noktalar: { gercek: readonly Nokta[]; tahmin: readonly Nokta[] };
  yollar: { gercek: string; gercekAlan: string; tahmin: string; bant: string };
  /** Akışın ucundaki nokta: şimdiden önce gerçekleşen eğrisinde, sonra tahmin eğrisinde. */
  uc(ilerleme: number): { x: number; y: number; ton: "gercek" | "tahmin" };
  /** İki çizginin o açıklıkta çizilen kısmı: çizgi tam uçta biter (uçtan ötesi yola hiç yazılmaz); tam açıklıkta `yollar`. */
  kesik(ilerleme: number): { gercek: string; tahmin: string };
}

function tahminKur(duzen: "hafta" | "goreli"): TahminModeli {
  const ilkGun = duzen === "hafta" ? 0 : BUGUN - 1;
  const adlar: readonly string[] = duzen === "hafta" ? GUN_ADLARI : GORELI_ADLAR;
  const degerler = akis().filter((d) => d.gun >= ilkGun);
  const adet = degerler.length;
  const simdi = (BUGUN - ilkGun) * SAAT_SAYISI + SIMDI_SAATI;
  /** Adımın tuvaldeki yeri: saat diliminin ortası. */
  const x = (i: number) => ((i + 0.5) / adet) * TUVAL_W;
  const gercek: Nokta[] = [], tahmin: Nokta[] = [], ust: Nokta[] = [], alt: Nokta[] = [];
  degerler.forEach((d, i) => {
    if (d.gercek !== null) gercek.push([x(i), yOran(d.gercek)]);
    if (i >= simdi) { tahmin.push([x(i), yOran(d.tahmin)]); ust.push([x(i), yOran(d.iyimser)]); alt.push([x(i), yOran(d.kotumser)]); }
  });
  // ilk ve son yarım dilim (gece): çizgi tuvalin iki kenarına düz uzanır, kenarda boşluk kalmaz
  gercek.unshift([0, gercek[0][1]]);
  for (const dizi of [tahmin, ust, alt]) dizi.push([TUVAL_W, dizi[dizi.length - 1][1]]);
  const okuma = (i: number): Okuma => {
    const d = degerler[i];
    const etiket = `${adlar[d.gun]} ${saatAdi(d.saat)}`;
    const olcumler: Olcum[] = [
      { ad: "Gerçekleşen", deger: yuzdeYa(d.gercek), ton: "gercek" },
      { ad: "Tahmin", deger: yuzde1(d.tahmin), ton: "tahmin" },
      { ad: "Aralık", deger: aralik(d.kotumser, d.iyimser), ton: "bant" },
    ];
    return { etiket, simdi: i === simdi, olcumler, sesli: sesli(etiket, i === simdi, olcumler) };
  };
  const yollar = { gercek: egriYolu(gercek), gercekAlan: egriAlani(gercek), tahmin: egriYolu(tahmin), bant: bantAlani(ust, alt) };
  const kesGercek = egriKesici(gercek), kesTahmin = egriKesici(tahmin);
  return {
    tur: "tahmin", duzen, adet, odak: simdi, sayfa: SAAT_SAYISI, degerler, simdi, simdiX: x(simdi), x,
    zaman: zamanEgrisi(sureAgirliklari(degerler.map((d) => d.iyimser > 0 || (d.gercek ?? 0) > 0))),
    gunAdlari: adlar.slice(ilkGun),
    noktalar: { gercek, tahmin },
    yollar,
    kesik(ilerleme) {
      if (ilerleme >= 1) return yollar;
      const ux = sikistir(ilerleme) * TUVAL_W;
      return { gercek: kesGercek(ux), tahmin: kesTahmin(ux) };
    },
    uc(ilerleme) {
      const ux = sikistir(ilerleme) * TUVAL_W;
      return ux <= x(simdi) ? { x: ux, y: egriDegeri(gercek, ux), ton: "gercek" } : { x: ux, y: egriDegeri(tahmin, ux), ton: "tahmin" };
    },
    okuma,
    aktif: (d) => d.imlec ?? simdi,
  };
}

/* ── üretim programı (teslim günü, saatlik basamak) ── */
export interface ProgramModeli extends Taban {
  tur: "program";
  saatler: readonly ProgramSaati[];
  /** Saat diliminin tuvaldeki yatay sınırları. */
  dilim(i: number): readonly [x0: number, x1: number];
  yollar: { program: string; bant: string };
  eakY: number;
}

function programKur(): ProgramModeli {
  const saatler = teslimGunu();
  const adet = saatler.length;
  const dilim = (i: number) => [(i / adet) * TUVAL_W, ((i + 1) / adet) * TUVAL_W] as const;
  const basamak = (alan: "program" | "kotumser" | "iyimser"): Basamak[] => saatler.map((s, i) => [...dilim(i), yOran(s[alan])] as const);
  const okuma = (i: number): Okuma => {
    const s = saatler[i];
    const etiket = `${GORELI_ADLAR[BUGUN + 1]} ${saatAdi(s.saat)}`;
    const olcumler: Olcum[] = [
      { ad: "Program", deger: yuzde1(s.program), ton: "tahmin" },
      { ad: "Kötümser–iyimser", deger: aralik(s.kotumser, s.iyimser), ton: "bant" },
      { ad: "EAK", deger: yuzde1(s.eak), ton: "sinir" },
    ];
    return { etiket, simdi: false, olcumler, sesli: sesli(etiket, false, olcumler) };
  };
  const odak = saatler.reduce((en, s, i) => (s.program > saatler[en].program ? i : en), 0);
  return {
    tur: "program", adet, odak, sayfa: 6, saatler, dilim,
    zaman: zamanEgrisi(sureAgirliklari(saatler.map((s) => s.iyimser > 0))),
    yollar: { program: basamakYolu(basamak("program")), bant: basamakAlani(basamak("iyimser"), basamak("kotumser")) },
    eakY: yOran(saatler[0].eak),
    okuma,
    aktif: (d) => d.imlec ?? (d.evre === "akis" ? sikistir(Math.floor(d.akis * adet), 0, adet - 1) : odak),
  };
}

/* ── program ve gerçekleşen (uzlaştırma günü, saatlik sütun + yatay program çizgisi) ── */
/** Zaman dalgasının genişliği (sütun): dalga ucu geçerken her sütun bu kadar adımda dolar. Dalga ucu 0'dan
 *  adet + DALGA'ya yürür; sütun i, uç [i, i + DALGA] aralığındayken büyür. */
const DALGA = 2;
/** Sütunun «tamamlandı» sayıldığı dalga payı: yumuşak kapanışın son yüzde üçü gözle seçilmez; şerit ve etkin saat
 *  vurgusu sütun görünürde tamamlanınca o saate geçer (geride kalmaz). Akışta etkin saat üretim saatlerinin DIŞINA
 *  çıkmaz: ilk sütun büyürken şerit o saati okur, son sütundan sonra boş saate geçmez (şeritte boşta «%0,0» beklemez). */
const TAMAM_PAYI = 0.7;
/** Büyüyen sütun olmayan dalga birimlerinin (gün doğumu öncesi, gün batımı sonrası) süre ağırlığı: çizilecek bir şey yok. */
const BOS_BIRIM = 0.06;
/** Sütunun dilim içindeki kenar payı (dilim genişliğine oran): sütunlar arasında nefes. */
const SUTUN_PAYI = 0.09;

export interface SapmaModeli extends Taban {
  tur: "sapma";
  saatler: readonly UzlastirmaSaati[];
  dilim(i: number): readonly [x0: number, x1: number];
  sutun(i: number): readonly [x: number, genislik: number];
  /** Dalga geçerken saatin büyüme oranı (0–1). Sütun, program çizgisi ve fark parçası AYNI oranla ölçeklenir:
   *  her karede program çizgisi sütunun üstünde, fazla üretim parçası çizginin üstünde kalır. */
  dolum(i: number, ilerleme: number): number;
}

function sapmaKur(): SapmaModeli {
  const saatler = uzlastirmaGunu();
  const adet = saatler.length;
  const g = TUVAL_W / adet;
  const dilim = (i: number) => [i * g, (i + 1) * g] as const;
  const yonAdi = { eksik: "Eksik üretim", fazla: "Fazla üretim", esit: "Fark" } as const;
  const okuma = (i: number): Okuma => {
    const s = saatler[i];
    const etiket = `${GORELI_ADLAR[BUGUN - 1]} ${saatAdi(s.saat)}`;
    const olcumler: Olcum[] = [
      { ad: "Gerçekleşen", deger: yuzde1(s.gercek), ton: "gercek" },
      { ad: "Program", deger: yuzde1(s.program), ton: "tahmin" },
      { ad: yonAdi[s.yon], deger: puan(s.fark), ton: s.yon === "esit" ? "notr" : s.yon },
    ];
    return { etiket, simdi: false, olcumler, sesli: sesli(etiket, false, olcumler) };
  };
  const odak = saatler.reduce((en, s, i) => (s.fark < saatler[en].fark ? i : en), 0);
  const birim = adet + DALGA;
  const dolu = saatler.map((s) => s.program > 0 || s.gercek > 0);
  // dalga ucunun her birimi: o sırada büyüyen bir üretim sütunu varsa tam süre, yoksa gece hızı
  const buyuyen = Array.from({ length: birim }, (_, j) => dolu.some((d, i) => d && i <= j && j < i + DALGA));
  const ilkDolu = Math.max(0, dolu.indexOf(true)), sonDolu = Math.max(ilkDolu, dolu.lastIndexOf(true));
  return {
    tur: "sapma", adet, odak, sayfa: 3, saatler, dilim,
    zaman: zamanEgrisi(buyuyen.map((b) => (b ? 1 : BOS_BIRIM))),
    sutun: (i) => [(i + SUTUN_PAYI) * g, (1 - 2 * SUTUN_PAYI) * g] as const,
    dolum(i, ilerleme) {
      const u = sikistir((ilerleme * birim - i) / DALGA);
      return 1 - (1 - u) ** 3;
    },
    okuma,
    // akışta şerit, büyümesi biten son üretim saatini okur; ilk sütun büyürken o saati, son sütundan sonra yine onu
    aktif: (d) => d.imlec ?? (d.evre === "akis" ? sikistir(Math.floor(d.akis * birim - DALGA * TAMAM_PAYI), ilkDolu, sonDolu) : odak),
  };
}

export type GorunumModeli = TahminModeli | ProgramModeli | SapmaModeli;

const bellek = new Map<string, GorunumModeli>();
function bellekli<T extends GorunumModeli>(anahtar: string, kur: () => T): T {
  if (!bellek.has(anahtar)) bellek.set(anahtar, kur());
  return bellek.get(anahtar) as T;
}

/** Hero: beş günlük akış, gün adlarıyla (Pzt … Cum). Ürün panosu: dört gün, göreli adlarla (Dün · Bugün · Yarın · +2. gün). */
export const tahminModeli = (duzen: "hafta" | "goreli") => bellekli(`tahmin-${duzen}`, () => tahminKur(duzen));
export const programModeli = () => bellekli("program", programKur);
export const sapmaModeli = () => bellekli("sapma", sapmaKur);
