/** Solargis grafik dili (26.12.2026, ürün sahibi kararı) — sayfa grafiklerinin (ECharts) ORTAK seçenek kurucuları.
 *  Kaynak ölçüm: .claude/skills/pvquant-tasarim/referans/solargis-pdf.md «4. Geometri»; sözleşme: referans/grafik-tema.md «Solargis grafik dili».
 *  Kurallar: yalnız yatay kıl ızgara; koyu ve keskin taban çizgisi; eksen çizgisi ve çentik yok; yazı IBM Plex Sans (--font), 12 px tabanı;
 *  düz köşesiz çubuk; lejant altta, ortalı, yatay; ipucu kutusu köşesiz ve gölgesiz. Renk yalnız `index.css` jetonlarından `oku` ile gelir:
 *  bu dosyada ve çağıranlarda renk literali yoktur (bekçi: test/grafik/jeton.test.ts). Sayfa grafiği eksen, ızgara, ipucu ve lejantı ELLE kurmaz. */
export type Oku = (ad: string) => string;

/** punto: eksen ve lejant 12,5 / 12 (PDF 6 pt'nin okunur eşi), ipucu 13, birim 12 */
export const RAPOR_PUNTO = { eksen: 12.5, eksenDar: 12, birim: 12, lejant: 12, ipucu: 13, etiket: 12.5 } as const;

/** Seri rolleri → jeton. Anlam sözleşmesi: mavi = tahmin, amber = YALNIZ gerçekleşen, mercan = uzun dönem beklenen üretim (PVOUT). */
export const SERI = {
  tahmin: "--chart-p50-future", tahminGuclu: "--chart-p50-strong", gerceklesen: "--chart-actual", beklenenUretim: "--seri-pvout",
  isinim: "--seri-ghi", dni: "--seri-dni", yayinik: "--seri-dif", egik: "--seri-gti", enUygun: "--seri-optimum", kirpma: "--seri-kirpma", gece: "--seri-gece",
  ortalama: "--seri-ref", ikincil: "--seri-ref-2", sinir: "--chart-limit", bantDis: "--chart-band-future", bantIc: "--chart-band2-future",
  eksik: "--ch-eksik", enDusuk: "--ch-dusuk", vurgu: "--cubuk-vurgu", iyi: "--basari-metin", dikkat: "--uyari-amber", kritik: "--kritik",
} as const;
export type SeriRolu = keyof typeof SERI;
export const seriRengi = (oku: Oku, rol: SeriRolu): string => oku(SERI[rol]);

const aile = (oku: Oku) => oku("--font") || "system-ui, sans-serif";

/** Eksen yazısı: PDF eksen mürekkebi, gövde ailesi. */
export function raporEksenYazisi(oku: Oku, dar = false) {
  return { color: oku("--chart-axis-text"), fontFamily: aile(oku), fontSize: dar ? RAPOR_PUNTO.eksenDar : RAPOR_PUNTO.eksen };
}
/** Birim / eksen adı: köşeli ayraçla yazılır («[kWh/m²]»), ikincil mürekkep. */
export function raporBirimYazisi(oku: Oku) {
  return { color: oku("--chart-unit"), fontFamily: aile(oku), fontSize: RAPOR_PUNTO.birim };
}
/** Kategori ya da değer taşıyan TABAN ekseni: koyu keskin taban çizgisi, çentik ve ızgara yok. */
export function raporTabanEkseni(oku: Oku, dar = false) {
  return {
    axisTick: { show: false }, splitLine: { show: false },
    axisLine: { show: true, lineStyle: { color: oku("--chart-baseline"), width: 1 } },
    axisLabel: raporEksenYazisi(oku, dar), nameTextStyle: raporBirimYazisi(oku),
  };
}
/** DEĞER ekseni: yalnız yatay kıl ızgara; eksen çizgisi ve çentik yok. */
export function raporDegerEkseni(oku: Oku, dar = false) {
  return {
    axisLine: { show: false }, axisTick: { show: false },
    splitLine: { show: true, lineStyle: { color: oku("--chart-grid"), width: 1, type: "solid" as const } },
    axisLabel: raporEksenYazisi(oku, dar), nameTextStyle: raporBirimYazisi(oku),
  };
}
/** İpucu kutusu: grafik yüzeyi, 1 px kontrol sınırı, köşesiz, gölgesiz, gövde ailesi. */
export function raporIpucu(oku: Oku) {
  return {
    backgroundColor: oku("--chart-surface"), borderColor: oku("--kenar-kontrol"), borderWidth: 1, padding: [8, 10],
    extraCssText: "box-shadow:none;border-radius:0;",
    textStyle: { color: oku("--metin"), fontFamily: aile(oku), fontSize: RAPOR_PUNTO.ipucu },
  };
}
/** Lejant: grafiğin ALTINDA, ortalı, yatay; örnek 8 px kare. Çizgi serisi kendi `icon`unu verir. */
export function raporLejant(oku: Oku) {
  return {
    bottom: 0, left: "center" as const, orient: "horizontal" as const, icon: "rect", itemWidth: 8, itemHeight: 8, itemGap: 18, selectedMode: false as const,
    textStyle: { color: oku("--metin"), fontFamily: aile(oku), fontSize: RAPOR_PUNTO.lejant },
  };
}
/** Çubuk grafiğinin değer ekseni sınırları (26.12.2026): taban HER ZAMAN 0 (PDF çubuk kuralı: boy değerle orantılı okunur); tavan, en büyük değerin
 *  (çubuk, bıyık ucu ya da beklenti imi) üstünde değer etiketi için pay bırakır ve 1 · 2 · 2,5 · 3 · 4 · 5 × 10ⁿ merdiveninde bir adıma yuvarlanır.
 *  Böylece en uzun çubuğun bıyığı ve etiketi çizim alanının içinde kalır; eksen, veri değişince yeniden hesaplanır (sabit sınır yok). */
export function raporCubukEkseni(enBuyuk: number, etiketPayi = 0.12): { min: 0; max: number; interval: number } {
  if (!(enBuyuk > 0)) return { min: 0, max: 1, interval: 0.25 };   // veri yok ya da hepsi sıfır: boş ama düzgün eksen
  const hedef = enBuyuk * (1 + etiketPayi);
  const us = Math.pow(10, Math.floor(Math.log10(hedef)));
  // aday adımlar: 4–7 aralık veren ve tavanda en az boşluk bırakan adım seçilir (eşitlikte daha az çizgi)
  let secim: { max: number; adim: number; bosluk: number; n: number } | null = null;
  for (const u of [us / 100, us / 10, us]) for (const k of [1, 2, 2.5, 3, 4, 5]) {
    const adim = k * u, n = Math.ceil(hedef / adim - 1e-9), max = n * adim, bosluk = max - hedef;
    if (n < 4 || n > 7) continue;
    if (!secim || bosluk < secim.bosluk - 1e-12 || (Math.abs(bosluk - secim.bosluk) <= 1e-12 && n < secim.n)) secim = { max, adim, bosluk, n };
  }
  const { max, adim } = secim ?? { max: us * 10, adim: us * 2 };
  return { min: 0, max: +max.toPrecision(12), interval: +adim.toPrecision(12) };
}
/** Çubuk üstü değer etiketi. */
export function raporDegerEtiketi(oku: Oku) {
  return { color: oku("--metin"), fontFamily: aile(oku), fontSize: RAPOR_PUNTO.etiket };
}
/** Min / maks ya da P10–P90 bıyığının çizgisi (PDF: arduvaz, 1 px). */
export function raporBiyik(oku: Oku) {
  return { stroke: oku(SERI.ortalama), lineWidth: 1 };
}
