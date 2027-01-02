/** Grafik teması — TEK kaynak (grafik-tema.md sözleşmesi, Mühür B'nin `grafikTema.ts`'i). Her renk `index.css` jetonlarından
 *  `useTema().oku` ile okunur; bu katmanda ve kurucularda HEX/RGB LİTERAL YOKTUR (bekçi: test/grafik/jeton.test.ts).
 *  Jeton yoksa (test/SSR) değer boş kalır — uydurma renk basılmaz; tarayıcıda hepsi index.css'te tanımlıdır (aynı test doğrular). */
export const JETON = {
  p50Gelecek: "--chart-p50-future", p50Gecmis: "--chart-p50-past",
  bantGelecek: "--chart-band-future", bantGelecekKenar: "--chart-band-future-edge",
  bantGecmis: "--chart-band-past", bantGecmisKenar: "--chart-band-past-edge",
  bant2Gelecek: "--chart-band2-future", bant2Gecmis: "--chart-band2-past",
  gerceklesen: "--chart-actual",
  sinir: "--chart-limit", sinirTint: "--chart-limit-tint", satureTint: "--chart-sature-tint",
  simdi: "--chart-now", gunSiniri: "--chart-daybreak", izgara: "--chart-grid", taban: "--chart-baseline",
  eksenMetin: "--chart-axis-text", birim: "--chart-unit", yuzey: "--chart-surface", soluk: "--chart-muted",
  gece: "--chart-gece", eksik: "--ch-eksik", p50Guclu: "--chart-p50-strong", gunCift: "--chart-gun-cift", geceRaf: "--chart-gece-raf",
  metin: "--metin", kenar: "--kenar", kenarKontrol: "--kenar-kontrol",
} as const;
export type JetonAdi = keyof typeof JETON;

export type GrafikTema = {
  renk: Record<JetonAdi, string>;
  /** gövde ailesi (`--font`); ECharts canvas'ta tabular yok, eksen orantılı Inter (jetonlar.md 16.11 kararı) */
  font: string;
  koyu: boolean;
  /** punto: eksen 13/11, tooltip 13, eksen adı 12,5 (jetonlar.md «grafik eksen/lejant 12–13,5 px») */
  punto: { eksen: number; eksenDar: number; tooltip: number; eksenAdi: number; not: number; gunEtiketi: number };
  /** çizgi kalınlıkları — lejant örneği çizimle AYNI (23.10 altıncı tur) */
  kalinlik: { p50Gelecek: number; p50Gecmis: number; gerceklesen: number; bantKenar: number; sinir: number; simdi: number; asim: number };
  /** z sırası: kurallar < aşım tintı < bantlar < AC < P50 < aşım < şimdi noktası */
  z: { kurallar: number; tint: number; bantGecmis: number; bantGelecek: number; ac: number; p50Gecmis: number; p50Gelecek: number; asim: number; simdiNoktasi: number };
};

/** Jetonlardan tema nesnesi kurar. `oku(ad)` = getComputedStyle(:root).getPropertyValue(ad).trim() (lib/useTema). */
export function temaKur(oku: (ad: string) => string, koyu: boolean): GrafikTema {
  const renk = {} as Record<JetonAdi, string>;
  for (const [k, ad] of Object.entries(JETON) as [JetonAdi, string][]) renk[k] = oku(ad);
  return {
    renk, font: oku("--font") || "system-ui, sans-serif", koyu,
    punto: { eksen: 13.5, eksenDar: 11.5, tooltip: 13, eksenAdi: 12.5, not: 12.5, gunEtiketi: 13 },
    kalinlik: { p50Gelecek: 3.4, p50Gecmis: 2.4, gerceklesen: 2.8, bantKenar: 1.2, sinir: 1.6, simdi: 1.5, asim: 4 },   // 30.11 yeniden tasarım: seri ağırlıkları (Solargis/Grafana koyu seri dili)
    z: { kurallar: 0, tint: 1, bantGecmis: 2, bantGelecek: 3, ac: 4, p50Gecmis: 5, p50Gelecek: 6, asim: 7, simdiNoktasi: 8 },
  };
}

/* ---------------- option fabrikaları (grafik-tema.md §2: eksen/ızgara/tooltip kutusu BURADAN kurulur) ---------------- */

export function eksenYazisi(t: GrafikTema, dar: boolean) {
  return { color: t.renk.eksenMetin, fontFamily: t.font, fontSize: dar ? t.punto.eksenDar : t.punto.eksen };
}
export function eksenAdi(t: GrafikTema, ad: string, konum: "x" | "y") {
  return {
    name: ad, nameLocation: "middle" as const, nameGap: konum === "x" ? 30 : 56, ...(konum === "y" ? { nameRotate: 90 } : {}),
    nameTextStyle: { color: t.renk.birim, fontFamily: t.font, fontSize: t.punto.eksenAdi },
  };
}
export function izgaraCizgisi(t: GrafikTema) { return { lineStyle: { color: t.renk.izgara, width: 1 } }; }
export function tabanCizgisi(t: GrafikTema) { return { lineStyle: { color: t.renk.taban } }; }
/** Tek tooltip kutusu: yüzey jetonu, kenar jetonu, gölge yok, gövde ailesi — varsayılan beyaz kutu ASLA. */
export function tooltipKutusu(t: GrafikTema, dar: boolean) {
  return {
    backgroundColor: t.renk.yuzey, borderColor: t.renk.kenarKontrol, borderWidth: 1, padding: [8, 10],
    extraCssText: "box-shadow:none;border-radius:0;",   // Solargis PDF standardı: köşesiz, gölgesiz ipucu kutusu
    textStyle: { color: t.renk.metin, fontFamily: t.font, fontSize: t.punto.tooltip },
    ...(dar ? { triggerOn: "click" as const, confine: true } : { confine: true }),
  };
}

/** 30.11 yeniden tasarım — görsel yönler (URL ?yon=A|B|C; varsayılan C). Hepsi jeton tabanlı.
 *  C «Yalın kahraman + güneş günü şeridi» (referans sentezi: Solargis/meteocontrol/SAM — çizim kahraman, krom az, lejant altta, bant geniş ve
 *     KENARSIZ, gerçekleşen en doygun öğe; gece dolgusu YOK, seri sıfıra iner): tek mavi aile (geçmiş P50 aynı ton %55 opak), amber gerçekleşen
 *     + hafif dolgu (gerçekleşen enerji), eksen ALTINDA güneş günü şeridi (gece koyu / gündüz açık, doğuş-batış saatleri, gün adı), AC kutulu etiket.
 *  Önceki iki yön (karşılaştırma için tutulur; REDDEDİLDİ 30.11):
 *  A «Operasyon»: koyu-güçlü P50 (--chart-p50-strong), iki kademeli DOLGU bant + kesikli P10/P90 kenarları, gece ŞERİDİ, amber ölçüm NOKTALI,
 *     gün adları merkezde (ikinci eksen), yatay kesikli ızgara.
 *  B «Editoryal»: aynı P50 mürekkebi, bant yalnız ÇİZGİSEL yelpaze (P25/P75 düz ince, P10/P90 noktalı) + çok hafif dolgu, çift günler ZEBRA,
 *     gece eksen üstünde ince koyu RAF, amber ölçüm düz, gün adları merkezde. */
export type Yon = "A" | "B" | "C";
export function yonStili(y: Yon) {
  if (y === "C") return { bantDolguDis: 0.8, bantDolguIc: 0.85, bantKenarDis: "solid" as const, bantKenarIc: "solid" as const, bantKenarOpak: 0, geceSerit: false, geceRaf: false, zebra: false, olcumNokta: false, izgaraTur: "solid" as const, gelecekKesikli: false, dogrusal: false, gunlukAralikCubugu: true, gunesSeridi: true, gerceklesenDolgu: true, gecmisAyniTon: true };
  return y === "B"
    ? { bantDolguDis: 0.35, bantDolguIc: 0.0, bantKenarDis: "dotted" as const, bantKenarIc: "solid" as const, bantKenarOpak: 0.9, geceSerit: false, geceRaf: true, zebra: true, olcumNokta: false, izgaraTur: "solid" as const, gelecekKesikli: true, dogrusal: true, gunlukAralikCubugu: true, gunesSeridi: false, gerceklesenDolgu: false, gecmisAyniTon: false }
    : { bantDolguDis: 1.0, bantDolguIc: 1.0, bantKenarDis: "dashed" as const, bantKenarIc: "solid" as const, bantKenarOpak: 0.75, geceSerit: true, geceRaf: false, zebra: false, olcumNokta: true, izgaraTur: "dashed" as const, gelecekKesikli: false, dogrusal: false, gunlukAralikCubugu: false, gunesSeridi: false, gerceklesenDolgu: false, gecmisAyniTon: false };
}
