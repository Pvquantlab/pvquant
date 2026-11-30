/** Saf option kurucu — (girdi, tema) => EChartsOption + özet. Yan etkisiz, DOM yok; snapshot/yapı testli (test/grafik/tahminOption.test.ts).
 *  Veri doğruluğu: UTC→santral tz; damga aralık başı; kW ham veri seride KALIR (eksen/tooltip biçimler, toplam = girdi toplamı);
 *  eksik null (bağlanmaz); bant tutarsızsa o saatte çizilmez ve sayılır; bant tavana dayalıysa kırpık şeridi; sayı uydurulmaz.
 *  Görsel: mavi=tahmin (geçmiş/gelecek iki ton), amber=YALNIZ gerçekleşen, gece şeridi, gün sınırı, AC tavanı, «şimdi», ölçüm boşluğu şeridi. */
import type { EChartsOption, SeriesOption } from "echarts";
import type { GercekNoktasi, GrafikKipi, GunesCifti, Santral, TahminNoktasi } from "../tipler";
import { eksenAdi, eksenYazisi, izgaraCizgisi, tabanCizgisi, tooltipKutusu, type GrafikTema } from "../tema";
import { aralikBasligi, eksenEtiketi, etiketGoster, gunSiniriIndeksleri, saatYaz, tamZamanYaz, toMs, tzSaat } from "../olcek/zaman";
import { eksenDegeriYaz, eksenMerdiveni, gucBirimi, gucYaz, yuzdeYaz, type GucBirimi } from "../olcek/birim";
import { gercekHizala, izgaraKur } from "../veri/saatlikSeri";
import { bantHazirla, bantSature } from "../veri/bant";
import { ardisik, boslukAraliklari } from "../veri/eksik";
import { gecmisGelecek, sinirIndeksi } from "../veri/simdi";
import { gunlukZarf } from "../veri/gunluk";
import { geceAraliklari } from "../veri/gece";
import { tooltipHtml, type TooltipSatiri } from "../etkilesim/tooltip";

export type TahminGirdi = {
  forecast: TahminNoktasi[]; plant: Santral; nowMs: number; nowValue: number | null; mode: GrafikKipi;
  actual?: GercekNoktasi[]; gunes?: GunesCifti[];
  /** kap < 480 px: punto 11, etiket seyrek, tooltip dokunmada, eksen adı yok */
  dar: boolean;
  /** çizim alanı yüksekliği (px) — U2 3 px asgari bant ve kırpık şerit kalınlığı için */
  cizimYuksekligiPx: number;
  dataZoom: boolean;
  /** renk-körü kipi: ECharts decal desenleri (aria) */
  desen?: boolean;
};

export type TahminOzeti = {
  birim: GucBirimi; tavanKw: number; n: number; gecmisSaat: number; gelecekSaat: number; eksikSaat: number; duzenli: boolean;
  tepeKw: number | null; tepeMs: number | null; p50ToplamKwh: number; gercekSaat: number; gercekToplamKwh: number; boslukSaat: number;
  disBant: boolean; icBant: boolean; tutarsizSaat: number; bantsizSaat: number; kirpikSaat: number; asimSaat: number; geceSerit: number;
  gunlukSatir: number; basMs: number | null; bitMs: number | null;
};

export type TahminKurulum = { option: EChartsOption; ozet: TahminOzeti };

const enYakinIdx = (zamanMs: number[], ms: number): number => {
  let en = 0, enD = Infinity;
  for (let i = 0; i < zamanMs.length; i++) { const d = Math.abs(zamanMs[i] - ms); if (d < enD) { enD = d; en = i; } }
  return en;
};

export function tahminOption(g: TahminGirdi, t: GrafikTema): TahminKurulum {
  const tz = g.plant.timezone;
  const acKw = g.plant.acCapacityKw ?? null;
  const gunluk = g.mode === "daily";
  const enBuyukKw = Math.max(acKw ?? 0, ...g.forecast.map((p) => Math.max(p.p50, p.p90 ?? p.p50)), 0);
  const birim = gucBirimi(Math.max(acKw ?? 0, enBuyukKw));
  const { tavan, aralik } = eksenMerdiveni(enBuyukKw / birim.bol);
  const tavanKw = tavan * birim.bol, aralikKw = aralik * birim.bol;
  const kwPx = tavanKw / Math.max(g.cizimYuksekligiPx, 1);
  const minKw = 3 * kwPx;
  const series: SeriesOption[] = [];
  const puruzsuz = { smooth: 0.3, smoothMonotone: "x" as const };
  const bantSerisi = (ad: string, alt: (number | null)[], ust: (number | null)[], yigin: string, dolgu: string, kenar: string, kenarOp: number, kenarW: number, z: number): SeriesOption[] => {
    const fark = ust.map((u, i) => (u === null || alt[i] === null ? null : u - (alt[i] as number)));
    const cizgi = { color: kenar, opacity: kenarOp, width: kenarW };
    return [
      { name: ad, type: "line", stack: yigin, data: alt, lineStyle: cizgi, symbol: "none", silent: true, z, ...puruzsuz },
      { name: ad, type: "line", stack: yigin, data: fark, lineStyle: cizgi, symbol: "none", silent: true, z, areaStyle: { color: dolgu }, ...puruzsuz },
    ];
  };
  let cats: string[] = [], zamanMs: number[] = [], sinir = -1, adimMs = 3_600_000;
  let tooltipFmt: (c: string) => string = () => "";
  let etiketFn: (i: number, v: string) => boolean = () => true;
  let etiketBicim: (v: string) => string = (v) => v;
  let gunCizgileri: string[] = [];
  let asimIdx: boolean[] = [], kirpikIdx: boolean[] = [], boslukSeritleri: [number, number][] = [];
  const ozet: TahminOzeti = {
    birim, tavanKw, n: 0, gecmisSaat: 0, gelecekSaat: 0, eksikSaat: 0, duzenli: true, tepeKw: null, tepeMs: null, p50ToplamKwh: 0,
    gercekSaat: 0, gercekToplamKwh: 0, boslukSaat: 0, disBant: false, icBant: false, tutarsizSaat: 0, bantsizSaat: 0, kirpikSaat: 0, asimSaat: 0,
    geceSerit: 0, gunlukSatir: 0, basMs: null, bitMs: null,
  };
  const altBaslik = (gecmis: boolean) => (gecmis ? "geçmiş" : "tahmin");

  if (!gunluk) {
    // ---------- saatlik ----------
    const iz = izgaraKur(g.forecast);
    zamanMs = iz.zamanMs; adimMs = iz.adimMs;
    cats = zamanMs.map((ms) => new Date(ms).toISOString());
    sinir = sinirIndeksi(zamanMs, g.nowMs);
    ozet.n = cats.length; ozet.eksikSaat = iz.eksikSaat; ozet.duzenli = iz.duzenli;
    ozet.basMs = zamanMs[0] ?? null; ozet.bitMs = zamanMs.length ? zamanMs[zamanMs.length - 1] + adimMs : null;
    gunCizgileri = gunSiniriIndeksleri(zamanMs, tz).map((i) => cats[i]);
    etiketFn = (i, _v) => etiketGoster(zamanMs[i], tz, cats.length, g.dar);
    etiketBicim = (v) => eksenEtiketi(toMs(v), tz);
    const b = bantHazirla(iz.noktalar, acKw);
    ozet.disBant = b.disVar; ozet.icBant = b.icVar; ozet.tutarsizSaat = b.tutarsiz; ozet.bantsizSaat = b.bantsiz;
    asimIdx = b.asim; kirpikIdx = b.kirpik;
    ozet.asimSaat = b.asim.filter(Boolean).length; ozet.kirpikSaat = b.kirpik.filter(Boolean).length;
    const p50 = iz.noktalar.map((p) => (p ? p.p50 : null));
    for (let i = 0; i < p50.length; i++) { const v = p50[i]; if (v === null) continue; ozet.p50ToplamKwh += v * (adimMs / 3_600_000); if (ozet.tepeKw === null || v > ozet.tepeKw) { ozet.tepeKw = v; ozet.tepeMs = zamanMs[i]; } if (i <= sinir) ozet.gecmisSaat += 1; else ozet.gelecekSaat += 1; }
    const gercek = gercekHizala(zamanMs, g.actual ?? [], adimMs);
    boslukSeritleri = boslukAraliklari(gercek);
    for (const [a, c] of boslukSeritleri) ozet.boslukSaat += c - a + 1;
    for (const v of gercek) if (v !== null) { ozet.gercekSaat += 1; ozet.gercekToplamKwh += v * (adimMs / 3_600_000); }

    if (b.disVar) {
      const alt = b.dis.map((x, i) => (x.alt === null ? null : (x.ust as number) - x.alt < minKw ? Math.max(0, (p50[i] as number) - minKw / 2) : x.alt));
      const ust = b.dis.map((x, i) => (x.ust === null ? null : x.ust - (x.alt as number) < minKw ? Math.min(tavanKw, (p50[i] as number) + minKw / 2) : x.ust));
      const A = gecmisGelecek(alt, sinir), U = gecmisGelecek(ust, sinir);
      series.push(...bantSerisi("bantDisGecmis", A.gecmis, U.gecmis, "b_gecmis", t.renk.bantGecmis, t.renk.bantGecmisKenar, 0.4, t.kalinlik.bantKenar, t.z.bantGecmis),
                  ...bantSerisi("bantDisGelecek", A.gelecek, U.gelecek, "b_gelecek", t.renk.bantGelecek, t.renk.bantGelecekKenar, 0.5, t.kalinlik.bantKenar, t.z.bantGelecek));
    }
    if (b.icVar) {
      const A = gecmisGelecek(b.ic.map((x) => x.alt), sinir), U = gecmisGelecek(b.ic.map((x) => x.ust), sinir);
      series.push(...bantSerisi("bantIcGecmis", A.gecmis, U.gecmis, "b_ic_gecmis", t.renk.bant2Gecmis, t.renk.bantGecmisKenar, 0, 0, t.z.bantGecmis + 0.5),
                  ...bantSerisi("bantIcGelecek", A.gelecek, U.gelecek, "b_ic_gelecek", t.renk.bant2Gelecek, t.renk.bantGelecekKenar, 0, 0, t.z.bantGelecek + 0.5));
    }
    if (ozet.gercekSaat > 0) {
      series.push({ name: "gerceklesen", type: "line", data: gercek, lineStyle: { color: t.renk.gerceklesen, width: t.kalinlik.gerceklesen },
                    symbol: "none", connectNulls: false, z: t.z.p50Gecmis, ...puruzsuz });
    }
    if (g.gunes && g.gunes.length > 0 && cats.length > 1) {
      const tMin = zamanMs[0], tMax = zamanMs[zamanMs.length - 1];
      const isaretler: { cat: string; text: string }[] = [];
      for (const s of g.gunes) for (const [ms, ad] of [[toMs(s.dogus), "doğuş"], [toMs(s.batis), "batış"]] as [number, string][])
        if (Number.isFinite(ms) && ms >= tMin && ms <= tMax) isaretler.push({ cat: cats[enYakinIdx(zamanMs, ms)], text: `${ad} ${saatYaz(ms, tz)}` });
      if (isaretler.length) {
        const etiketli = cats.length <= 48 && !g.dar;
        series.push({ name: "__gunes", type: "scatter", data: [], silent: true, z: t.z.kurallar,
          markPoint: { symbol: "rect", symbolSize: [2.4, 10], symbolOffset: [0, 5], itemStyle: { color: t.renk.soluk }, silent: true,
            label: { show: etiketli, position: "top", distance: 8, color: t.renk.soluk, fontFamily: t.font, fontSize: t.punto.not },
            data: isaretler.map((m) => ({ coord: [m.cat, 0], label: { formatter: m.text } })) } } as unknown as SeriesOption);
      }
    }
    const P = gecmisGelecek(p50, sinir);
    series.push(
      { name: "p50Gecmis", type: "line", data: P.gecmis, lineStyle: { color: t.renk.p50Gecmis, width: t.kalinlik.p50Gecmis, cap: "round", join: "round" }, symbol: "none", connectNulls: false, z: t.z.p50Gecmis, ...puruzsuz },
      { name: "p50Gelecek", type: "line", data: P.gelecek, lineStyle: { color: t.renk.p50Gelecek, width: t.kalinlik.p50Gelecek, cap: "round", join: "round" }, symbol: "none", connectNulls: false, z: t.z.p50Gelecek, ...puruzsuz },
    );
    if (acKw !== null) {
      const ustu = p50.map((v) => (v !== null && v > acKw ? v : null));
      if (ustu.some((v) => v !== null)) series.push({ name: "asim", type: "line", data: ustu, lineStyle: { color: t.renk.p50Gelecek, width: t.kalinlik.asim, cap: "round" }, symbol: "none", silent: true, z: t.z.asim, ...puruzsuz });
    }
    const byCat = new Map(cats.map((c, i) => [c, i]));
    tooltipFmt = (c: string) => {
      const i = byCat.get(c); if (i === undefined) return "";
      const p = iz.noktalar[i], gecmis = zamanMs[i] <= g.nowMs, olcum = gercek[i];
      const satirlar: TooltipSatiri[] = [];
      const notlar: string[] = [];
      satirlar.push({ etiket: "Tahmin P50", deger: gucYaz(p?.p50 ?? null, birim), im: gecmis ? t.renk.p50Gecmis : t.renk.p50Gelecek });
      if (gecmis) {
        satirlar.push({ etiket: "Gerçekleşen", deger: gucYaz(olcum, birim), im: t.renk.gerceklesen });
        if (olcum !== null && p) {
          const fark = olcum - p.p50;
          satirlar.push({ etiket: "Fark (gerçek − tahmin)", deger: `${fark >= 0 ? "+" : ""}${gucYaz(fark, birim)}${p.p50 > 0 ? ` · ${yuzdeYaz((fark / p.p50) * 100)}` : ""}` });
        } else if (olcum === null && boslukSeritleri.some(([a, c2]) => i >= a && i <= c2)) notlar.push("Bu saatte ölçüm yok; çizgi kesik bırakıldı.");
      }
      if (p && b.icVar) satirlar.push({ etiket: "P25–P75", deger: b.ic[i].alt === null ? "—" : `${gucYaz(b.ic[i].alt, birim, false)} – ${gucYaz(b.ic[i].ust, birim)}`, im: gecmis ? t.renk.bant2Gecmis : t.renk.bant2Gelecek, imTuru: "dolgu" });
      if (p && b.disVar) satirlar.push({ etiket: "P10–P90", deger: b.dis[i].alt === null ? "—" : `${gucYaz(b.dis[i].alt, birim, false)} – ${gucYaz(b.dis[i].ust, birim)}`, im: gecmis ? t.renk.bantGecmis : t.renk.bantGelecek, imTuru: "dolgu" });
      if (p && acKw !== null) satirlar.push({ etiket: "AC payı", deger: gucYaz(acKw - p.p50, birim), im: t.renk.sinir, imTuru: "kesik" });
      if (!p) notlar.push("Bu saat için tahmin kaydı yok.");
      else if (b.disVar && !(typeof p.p10 === "number" && typeof p.p90 === "number")) notlar.push("Bu saatin tahmininde aralık yok.");
      else if ((b.disVar && b.dis[i].alt === null) || (b.icVar && typeof p.p25 === "number" && b.ic[i].alt === null)) notlar.push("Aralık değerleri tutarsız; bu saatte bant çizilmedi.");
      if (p && bantSature(p.p90, acKw)) notlar.push("Aralık AC sınırına dayalı; üst değer kırpılmış.");
      return tooltipHtml(t, { baslik: aralikBasligi(zamanMs[i], adimMs, tz), altBaslik: altBaslik(gecmis), satirlar, notlar });
    };
  } else {
    // ---------- günlük zarf (>7 g) ----------
    const gunler = gunlukZarf(g.forecast, tz);
    cats = gunler.map((d) => d.etiket); zamanMs = gunler.map((d) => d.ilkMs);
    ozet.n = cats.length; ozet.gunlukSatir = cats.length; ozet.basMs = gunler[0]?.ilkMs ?? null; ozet.bitMs = gunler.length ? gunler[gunler.length - 1].sonMs + 3_600_000 : null;
    let s = -1; for (let i = 0; i < gunler.length; i++) if (gunler[i].ilkMs <= g.nowMs) s = i; sinir = s;
    etiketFn = () => true; etiketBicim = (v) => v;
    const tepe = gunler.map((d) => d.tepeP50);
    for (let i = 0; i < tepe.length; i++) { if (ozet.tepeKw === null || tepe[i] > ozet.tepeKw) { ozet.tepeKw = tepe[i]; ozet.tepeMs = gunler[i].ilkMs; } if (i <= sinir) ozet.gecmisSaat += gunler[i].saat; else ozet.gelecekSaat += gunler[i].saat; }
    for (const p of g.forecast) ozet.p50ToplamKwh += p.p50;
    const qVar = gunler.length > 0 && gunler.every((d) => d.tepeP10 !== null && d.tepeP90 !== null);
    ozet.disBant = qVar;
    if (qVar) {
      const alt = gunler.map((d) => ((d.tepeP90 as number) - (d.tepeP10 as number) < minKw ? Math.max(0, d.tepeP50 - minKw / 2) : (d.tepeP10 as number)));
      const ust = gunler.map((d) => ((d.tepeP90 as number) - (d.tepeP10 as number) < minKw ? Math.min(tavanKw, d.tepeP50 + minKw / 2) : (d.tepeP90 as number)));
      const A = gecmisGelecek(alt, sinir), U = gecmisGelecek(ust, sinir);
      series.push(...bantSerisi("bantDisGecmis", A.gecmis, U.gecmis, "r_gecmis", t.renk.bantGecmis, t.renk.bantGecmisKenar, 0.4, t.kalinlik.bantKenar, t.z.bantGecmis),
                  ...bantSerisi("bantDisGelecek", A.gelecek, U.gelecek, "r_gelecek", t.renk.bantGelecek, t.renk.bantGelecekKenar, 0.5, t.kalinlik.bantKenar, t.z.bantGelecek));
    }
    const P = gecmisGelecek(tepe, sinir);
    series.push(
      { name: "p50Gecmis", type: "line", data: P.gecmis, lineStyle: { color: t.renk.p50Gecmis, width: t.kalinlik.p50Gecmis, cap: "round" }, symbol: "none", z: t.z.p50Gecmis },
      { name: "p50Gelecek", type: "line", data: P.gelecek, lineStyle: { color: t.renk.p50Gelecek, width: t.kalinlik.p50Gecmis, cap: "round" }, symbol: "none", z: t.z.p50Gelecek },
    );
    if (acKw !== null) {
      asimIdx = gunler.map((d) => d.tepeP50 > acKw); ozet.asimSaat = asimIdx.filter(Boolean).length;
      const ustu = gunler.map((d) => (d.tepeP50 > acKw ? d.tepeP50 : null));
      if (ustu.some((v) => v !== null)) series.push({ name: "asim", type: "line", data: ustu, lineStyle: { color: t.renk.p50Gelecek, width: t.kalinlik.asim, cap: "round" }, symbol: "none", silent: true, z: t.z.asim });
    }
    const byEtiket = new Map(gunler.map((d, i) => [d.etiket, i]));
    tooltipFmt = (c: string) => {
      const i = byEtiket.get(c); if (i === undefined) return "";
      const d = gunler[i], gecmis = d.sonMs <= g.nowMs;
      const satirlar: TooltipSatiri[] = [{ etiket: "Tepe P50", deger: gucYaz(d.tepeP50, birim), im: gecmis ? t.renk.p50Gecmis : t.renk.p50Gelecek }];
      if (d.tepeP10 !== null && d.tepeP90 !== null) satirlar.push({ etiket: "Tepe P10–P90", deger: `${gucYaz(d.tepeP10, birim, false)} – ${gucYaz(d.tepeP90, birim)}`, im: gecmis ? t.renk.bantGecmis : t.renk.bantGelecek, imTuru: "dolgu" });
      if (acKw !== null) satirlar.push({ etiket: "AC payı", deger: gucYaz(acKw - d.tepeP50, birim), im: t.renk.sinir, imTuru: "kesik" });
      const notlar = d.saat < 24 ? [`Günün ${d.saat} saati pencerede; kısmî gün.`] : [];
      return tooltipHtml(t, { baslik: `${d.etiket} · günlük tepe`, altBaslik: altBaslik(gecmis), satirlar, notlar });
    };
  }

  // ---------- kurallar: gece şeridi, ölçüm boşluğu, gün sınırı, AC, aşım tintı, kırpık şerit ----------
  const markArea: unknown[] = [];
  if (!gunluk && zamanMs.length > 1 && ozet.basMs !== null && ozet.bitMs !== null) {
    const geceler = geceAraliklari(g.gunes, ozet.basMs, ozet.bitMs);
    for (const ge of geceler) {
      const a = enYakinIdx(zamanMs, ge.basMs), c = enYakinIdx(zamanMs, ge.bitMs);
      if (c > a) { markArea.push([{ xAxis: cats[a], itemStyle: { color: t.renk.gece } }, { xAxis: cats[c] }]); ozet.geceSerit += 1; }
    }
    for (const [a, c] of boslukSeritleri) markArea.push([{ xAxis: cats[Math.max(0, a - 1)], yAxis: 0, itemStyle: { color: t.renk.eksik } }, { xAxis: cats[Math.min(cats.length - 1, c + 1)], yAxis: tavanKw }]);
  }
  if (acKw !== null) {
    for (const [a, c] of ardisik(asimIdx)) markArea.push([{ xAxis: cats[a], yAxis: acKw, itemStyle: { color: t.renk.sinirTint } }, { xAxis: cats[c], yAxis: tavanKw }]);
    for (const [a, c] of ardisik(kirpikIdx)) markArea.push([{ xAxis: cats[a], yAxis: acKw, itemStyle: { color: t.renk.satureTint } }, { xAxis: cats[c], yAxis: Math.max(0, acKw - 3 * kwPx) }]);
  }
  series.push({
    name: "__kurallar", type: "line", data: [], silent: true, z: t.z.kurallar,
    markLine: { silent: true, symbol: ["none", "none"], data: [
      ...gunCizgileri.map((c) => ({ xAxis: c, lineStyle: { type: [2, 4], color: t.renk.gunSiniri, width: 1 }, label: { show: false } })),
      ...(acKw !== null ? [{ yAxis: acKw, lineStyle: { color: t.renk.sinir, type: [6, 4], width: t.kalinlik.sinir }, label: { show: false } }] : []),
    ] as never },
    ...(markArea.length ? { markArea: { silent: true, data: markArea as never } } : {}),
  });
  const simdiCat = sinir >= 0 ? cats[sinir] : cats[0];
  if (simdiCat !== undefined) {
    series.push({ name: "__simdi", type: "line", data: [], silent: true, z: t.z.kurallar,
      markLine: { silent: true, symbol: ["none", "triangle"], symbolSize: 8, symbolRotate: 180,
        data: [{ xAxis: simdiCat, lineStyle: { type: [6, 3], color: t.renk.simdi, width: t.kalinlik.simdi }, label: { show: false } }] as never } });
    if (g.nowValue !== null && !gunluk)
      series.push({ name: "__simdiNoktasi", type: "scatter", data: [[simdiCat, g.nowValue]] as never, symbolSize: 8,
        itemStyle: { color: t.renk.simdi, borderColor: t.renk.yuzey, borderWidth: 1.5 }, silent: true, z: t.z.simdiNoktasi });
  }
  const cokNokta = cats.length > 2000;
  if (cokNokta) for (const s of series) if (s.type === "line" && Array.isArray(s.data) && s.data.length) (s as { sampling?: string }).sampling = "lttb";

  const eksenX = eksenYazisi(t, g.dar);
  const option: EChartsOption = {
    animation: false,
    backgroundColor: "transparent",
    aria: { enabled: true, label: { enabled: false }, decal: { show: !!g.desen } },
    legend: { show: false },   // lejant grafiğin DIŞINDA React bileşeni (grafik-tema.md §3)
    grid: { left: g.dar ? 52 : 76, right: g.dar ? 12 : 16, top: 34, bottom: g.dataZoom && !g.dar ? 58 : g.dar ? 32 : 48 },
    graphic: acKw !== null ? [{
      type: "text", right: (g.dar ? 12 : 16) + 6, top: 34 + g.cizimYuksekligiPx * (1 - acKw / tavanKw) - (g.dar ? 14 : 16),
      style: { text: `AC ${gucYaz(acKw, birim)}`, fill: t.renk.sinir, font: `${g.dar ? t.punto.eksenDar : 12}px ${t.font}` }, silent: true, z: 50,
    }] : [],
    xAxis: {
      type: "category", data: cats, boundaryGap: false,
      axisLabel: { ...eksenX, hideOverlap: true, interval: etiketFn as never, formatter: etiketBicim },
      axisLine: tabanCizgisi(t), axisTick: { show: true, interval: etiketFn as never, length: 4, lineStyle: { color: t.renk.taban } },
      splitLine: { show: false },
      ...(g.dar ? {} : eksenAdi(t, gunluk ? "[yerel gün]" : "[yerel saat, aralık başı]", "x")),
    },
    yAxis: {
      type: "value", min: 0, max: tavanKw, interval: aralikKw,
      axisLabel: { ...eksenX, formatter: (v: number) => eksenDegeriYaz(v / birim.bol, birim, aralik) },
      splitLine: izgaraCizgisi(t),
      ...(g.dar ? {} : eksenAdi(t, `Güç [${birim.ad}]`, "y")),
    },
    ...(g.dataZoom ? { dataZoom: [
      { type: "inside" as const, zoomOnMouseWheel: "ctrl" as const, moveOnMouseWheel: false, moveOnMouseMove: true, filterMode: "none" as const },
      ...(g.dar ? [] : [{ type: "slider" as const, height: 18, bottom: 6, brushSelect: false, borderColor: t.renk.kenar, backgroundColor: "transparent",
          fillerColor: t.renk.sinirTint, handleStyle: { color: t.renk.yuzey, borderColor: t.renk.kenarKontrol }, dataBackground: { lineStyle: { color: t.renk.soluk }, areaStyle: { color: t.renk.izgara } },
          selectedDataBackground: { lineStyle: { color: t.renk.p50Gelecek }, areaStyle: { color: t.renk.bantGelecek } }, textStyle: { color: t.renk.eksenMetin, fontFamily: t.font, fontSize: t.punto.eksenDar },
          labelFormatter: (_v: number, s: string) => (gunluk ? s : eksenEtiketi(toMs(s), tz)) }]),
    ] } : {}),
    tooltip: { trigger: "axis", axisPointer: { type: "cross", label: { show: false }, lineStyle: { color: t.renk.simdi }, crossStyle: { color: t.renk.simdi } },
      ...tooltipKutusu(t, g.dar), formatter: (params: unknown) => { const arr = params as { axisValue: string }[]; return arr?.length ? tooltipFmt(arr[0].axisValue) : ""; } },
    series,
  };
  return { option, ozet };
}

/** Erişilebilirlik cümlesi (role=img aria-label): dönem, tahmin toplamı, tepe, gerçekleşen — sayı uydurmaz, eksikleri söyler. */
export function ariaCumlesi(o: TahminOzeti, tz: string, kip: GrafikKipi): string {
  if (o.n === 0) return "Tahmin grafiği: gösterilecek veri yok.";
  const donem = o.basMs !== null && o.bitMs !== null ? `${tamZamanYaz(o.basMs, tz)} – ${tamZamanYaz(o.bitMs, tz)}` : "";
  const parcalar = [kip === "daily" ? `Günlük tepe üretim tahmini ${donem}` : `Saatlik üretim tahmini ${donem}`];
  parcalar.push(`beklenen toplam ${enerjiYazKisa(o.p50ToplamKwh)}`);
  if (o.tepeKw !== null && o.tepeMs !== null) parcalar.push(`tepe ${gucYaz(o.tepeKw, o.birim)} (${kip === "daily" ? tamZamanYaz(o.tepeMs, tz).split(" ")[0] : `${tamZamanYaz(o.tepeMs, tz)}, saat ${tzSaat(o.tepeMs, tz)}`})`);
  if (o.gercekSaat > 0) parcalar.push(`gerçekleşen ${o.gercekSaat} saatte ${enerjiYazKisa(o.gercekToplamKwh)}`);
  if (o.boslukSaat > 0) parcalar.push(`${o.boslukSaat} saat ölçüm yok`);
  if (o.disBant) parcalar.push("P10–P90 aralığı çizili");
  if (o.tutarsizSaat > 0) parcalar.push(`${o.tutarsizSaat} saatte aralık tutarsız`);
  if (o.kirpikSaat > 0) parcalar.push(`${o.kirpikSaat} saatte aralık AC sınırında kırpık`);
  return parcalar.join("; ") + ".";
}
function enerjiYazKisa(kwh: number): string {
  return kwh >= 10_000 ? `${(kwh / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} MWh` : `${Math.round(kwh).toLocaleString("tr-TR")} kWh`;
}
