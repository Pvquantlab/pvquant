/**
 * ProductionForecastChart v5 — utility-grade probabilistic PV forecast chart.
 *
 * v5 (data-correctness pass). The component no longer decides the window, the
 * mode, or the now-value: the page slices ONE series around ONE anchor
 * (tahminPencere.ts) and passes `nowValue` + `mode` down — D2's single source.
 *
 *  D3  A filled dot marks the series value at t0 on the now divider (the
 *      divider no longer implies y=0).
 *  V1  Daily mode renders a narrow ribbon: daily max(P10)..max(P90) hugging
 *      the daily max(P50) peak line — never an area anchored to zero.
 *  V2  AC limit: plain dashed terminus, no end symbols (own __rules series
 *      with markLine-level symbol ["none","none"]).
 *  V3  Day rules: 1px dotted, no markers. Only __now carries the single
 *      down-pointing triangle at the plot top.
 *  U2  3px minimum rendered band height in BOTH modes (display-level only;
 *      tooltips keep true values).
 *  U3  Saturation strip (v2.179, hourly only): hours where the band top
 *      rests on the AC ceiling (p90 >= limit*(1-1e-9), the client twin of
 *      backend flag ac_power_band_sature v2.177) get a thin tinted strip
 *      under the limit line + a tooltip row. The zero-width band there is
 *      ceiling-truncated, not model certainty; the exceed '>' test never
 *      fires on clipped data, so saturation was a blind spot.
 *  D7  Daily peak/ribbon aggregate the same clipped series the hourly view
 *      plots: max over the day of P50 (and of P10/P90 for the ribbon).
 *
 * Theme resolves live from <html data-tema="koyu">; `dark` prop overrides.
 * All colors come from CHART_TOKENS (CSS vars + spec fallbacks).
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { sayiBicimi, tarihBicimi } from "../../lib/bicim";
import type * as echarts from "../../lib/echarts";
import { echartsHazir, echartsYukle } from "../../lib/echartsYukle";   // 18.11 gezinme (Parti A #2): kütüphane tembel; Tahminler sayfası onu beklemez
import type { EChartsOption, SeriesOption } from "echarts";
import { eksenTepesi } from "../../grafik/k2/saf/olcek";

// ---------------------------------------------------------------- types

export type ForecastPoint = {
  ts: string;
  p10: number | null;
  p50: number;
  p90: number | null;
  /** v2.204 — ic bant; eski kosular/Mod A-B'de null (durust bantsizlik). */
  p25?: number | null;
  p75?: number | null;
};

export type ActualPoint = { ts: string; kw: number };

export type Plant = {
  acCapacityKw: number | null;
  lat: number;
  lon: number;
  timezone: string;
};

export type ChartFeatures = {
  rangeSelector?: boolean;
  dataZoom?: boolean;
  exportButtons?: boolean;
};

export type ProductionForecastChartProps = {
  forecast: ForecastPoint[]; // pre-sliced window from tahminPencere.dilimle
  plant: Plant;
  /** Single anchor (ms) shared by every view — from tahminPencere.t0Hesapla. */
  nowMs: number;
  /** Single now-value shared by every view — from tahminPencere.simdiDegeri. */
  nowValue: number | null;
  mode: "hourly" | "daily";
  actual?: ActualPoint[];
  /** v2.203 — pencerenin astronomik dogus/batis ciftleri (ISO, UTC).
   *  Verilmezse isaret cizilmez; istemci saat UYDURMAZ. */
  gunes?: { dogus: string; batis: string }[];
  dark?: boolean;
  features?: ChartFeatures;
  height?: number;
};

// ---------------------------------------------------------------- tokens

function cssVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const v = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return v || fallback;
}

export const CHART_TOKENS = (dark: boolean) => ({
  p50Future: cssVar("--chart-p50-future", dark ? "#FBBF24" : "#D97706"),
  p50FutureWidth: 3,
  p50Past: cssVar("--chart-p50-past", dark ? "#14B8A6" : "#0D9488"),
  p50PastWidth: 2,
  bandFutFill: cssVar(
    "--chart-band-future",
    dark ? "rgba(245,158,11,0.28)" : "rgba(251,191,36,0.30)",
  ),
  bandFutEdge: cssVar("--chart-band-future-edge", dark ? "#FBBF24" : "#D97706"),
  bandFutEdgeOpacity: 0.5,
  bandPastFill: cssVar(
    "--chart-band-past",
    dark ? "rgba(20,184,166,0.16)" : "rgba(20,184,166,0.18)",
  ),
  bandPastEdge: cssVar("--chart-band-past-edge", dark ? "#2DD4BF" : "#0D9488"),
  bandPastEdgeOpacity: dark ? 0.35 : 0.4,
  bandEdgeWidth: 1,
  // v2.204: ic bant (P25-P75) murekkebi — dis banttan koyu ayni aile
  bandIcFutFill: cssVar(
    "--chart-band2-future",
    dark ? "rgba(124,177,232,0.34)" : "rgba(45,111,181,0.28)",
  ),
  bandIcPastFill: cssVar(
    "--chart-band2-past",
    dark ? "rgba(124,177,232,0.24)" : "rgba(45,111,181,0.20)",
  ),
  actualLine: cssVar("--chart-actual", dark ? "#E8ECEF" : "#1A222B"),
  actualWidth: 2.2, // v2.201: D cizim dili — gerceklesen murekkebi bir tik kalin
  acLimit: cssVar("--chart-limit", dark ? "#A78BFA" : "#7C3AED"),
  acExceedTint: cssVar(
    "--chart-limit-tint",
    dark ? "rgba(167,139,250,0.10)" : "rgba(124,58,237,0.08)",
  ),
  satureTint: cssVar(
    "--chart-sature-tint",
    dark ? "rgba(167,139,250,0.28)" : "rgba(124,58,237,0.22)",
  ),
  nowLine: cssVar("--chart-now", dark ? "#E2E8F0" : "#334155"),
  dayBreak: cssVar("--chart-daybreak", dark ? "#334155" : "#E2E8F0"),
  gridLine: cssVar("--chart-grid", dark ? "#1E293B" : "#EFF3F7"),
  // v2.218: Solargis cizim dili — taban cizgisi izgaradan koyu
  baseLine: cssVar("--chart-baseline",
    dark ? "rgba(255,255,255,0.34)" : "rgba(22,32,45,0.38)"),
  axisText: cssVar("--chart-axis-text", dark ? "#94A3B8" : "#475569"),
  unitText: cssVar("--chart-unit", dark ? "#94A3B8" : "#64748B"),
  surface: cssVar("--chart-surface", dark ? "#0F172A" : "#FFFFFF"),
  labelText: dark ? "#E8ECEF" : "#1A222B",
  mutedText: cssVar("--chart-muted", dark ? "#94A3B8" : "#64748B"),
  btnBorder: cssVar("--chart-btn-border", "rgba(100,116,139,0.4)"),
  z: {
    rules: 0,
    exceedTint: 1,
    bandPast: 2,
    bandFut: 3,
    ac: 4,
    p50Past: 5,
    p50Fut: 6,
    exceed: 7,
    nowDot: 8,
  },
});

// ---------------------------------------------------------------- helpers

const toMs = (ts: string) => new Date(ts).getTime();
const nfKw = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 0 });

// 24.10 performans turu: biçimleyiciler önbellekten (tarihBicimi) — nokta başına Intl kurulumu kalktı
function fmtClock(ms: number, tz: string): string {
  return tarihBicimi("tr-TR", { timeZone: tz, hour: "2-digit", minute: "2-digit" }).format(new Date(ms));
}

function fmtTime(ms: number, tz: string): string {
  return tarihBicimi("tr-TR", { timeZone: tz, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(ms));
}

function fmtDay(ms: number, tz: string): string {
  return tarihBicimi("tr-TR", { timeZone: tz, day: "numeric", month: "short" }).format(new Date(ms));
}

function fmtAxisLabel(ms: number, tz: string): string {
  const parts = tarihBicimi("tr-TR", {
    timeZone: tz, day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(ms));
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  return get("hour") === "00"
    ? `${get("day")} ${get("month")}`
    : `${get("hour")}:${get("minute")}`;
}

function tzHour(ms: number, tz: string): number {
  return Number(tarihBicimi("en-GB", { timeZone: tz, hour: "2-digit", hourCycle: "h23" }).format(new Date(ms)));
}

function tzDayKey(ms: number, tz: string): string {
  return tarihBicimi("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
}

function nearestTs(ms: number, tsList: string[]): string {
  let best = tsList[0];
  let bestD = Infinity;
  for (const t of tsList) {
    const d = Math.abs(toMs(t) - ms);
    if (d < bestD) {
      bestD = d;
      best = t;
    }
  }
  return best;
}

export function splitPastFuture<T>(
  values: (T | null)[],
  boundaryIdx: number,
): { past: (T | null)[]; future: (T | null)[] } {
  return {
    past: values.map((v, i) =>
      boundaryIdx >= 0 && i <= boundaryIdx ? v : null,
    ),
    future: values.map((v, i) => (i >= Math.max(boundaryIdx, 0) ? v : null)),
  };
}

export function bandSature(
  p90: number | null | undefined,
  acVal: number | null,
): boolean {
  // U3: v2.177 arka-uç maskesinin birebir istemci karşılığı.
  return acVal !== null && typeof p90 === "number" &&
    p90 >= acVal * (1 - 1e-9);
}

function contiguous(idx: boolean[]): [number, number][] {
  const out: [number, number][] = [];
  let s = -1;
  for (let i = 0; i < idx.length; i++) {
    if (idx[i] && s === -1) s = i;
    if ((!idx[i] || i === idx.length - 1) && s !== -1) {
      out.push([s, idx[i] ? i : i - 1]);
      s = -1;
    }
  }
  return out;
}

type BandStyle = {
  fill: string;
  edge: string;
  edgeOpacity: number;
  edgeWidth: number;
};

export function buildBandSeries(
  name: string,
  lower: (number | null)[],
  upper: (number | null)[],
  stackId: string,
  st: BandStyle,
  z: number,
): SeriesOption[] {
  const delta = upper.map((u, i) =>
    u === null || lower[i] === null ? null : u - (lower[i] as number),
  );
  const edge = { color: st.edge, opacity: st.edgeOpacity, width: st.edgeWidth };
  // v2.218: monoton yumusatma — Solargis profil dili; smoothMonotone "x"
  // tepe asma/tasma yapmaz, veri degerleri degismez (yalniz ara cizim).
  const puruzsuz = { smooth: 0.3, smoothMonotone: "x" as const };
  return [
    {
      name,
      type: "line",
      stack: stackId,
      data: lower,
      lineStyle: edge,
      symbol: "none",
      silent: true,
      z,
      ...puruzsuz,
    },
    {
      name,
      type: "line",
      stack: stackId,
      data: delta,
      lineStyle: edge,
      symbol: "none",
      silent: true,
      z,
      areaStyle: { color: st.fill },
      ...puruzsuz,
    },
  ];
}

// ---------------------------------------------------------------- daily agg
// D7/V1: aggregate the SAME (already clipped-or-not) series the hourly view
// plots — max over the plant-tz day of P50, P10 and P90.

type DayRow = {
  label: string;
  firstMs: number;
  lastMs: number;
  maxP50: number;
  maxP10: number | null;
  maxP90: number | null;
  /** sample count for the day — tail days with too few samples are pruned */
  saat: number;
};

export function buildDays(forecast: ForecastPoint[], tz: string): DayRow[] {
  const rows: (DayRow & { key: string })[] = [];
  for (const p of forecast) {
    const ms = toMs(p.ts);
    const key = tzDayKey(ms, tz);
    let last = rows[rows.length - 1];
    if (!last || last.key !== key) {
      last = {
        key,
        label: fmtDay(ms, tz),
        firstMs: ms,
        lastMs: ms,
        maxP50: p.p50,
        maxP10: p.p10,
        maxP90: p.p90,
        saat: 1,
      };
      rows.push(last);
    } else {
      last.saat += 1;
      last.lastMs = ms;
      last.maxP50 = Math.max(last.maxP50, p.p50);
      last.maxP10 =
        last.maxP10 === null || p.p10 === null
          ? null
          : Math.max(last.maxP10, p.p10);
      last.maxP90 =
        last.maxP90 === null || p.p90 === null
          ? null
          : Math.max(last.maxP90, p.p90);
    }
  }
  const out = rows.map(({ key: _k, ...r }) => r);
  // Prune the TAIL day when the horizon leaves it only a sliver (< 6 samples):
  // a near-empty final day plots as a false collapse-to-zero. Head days stay —
  // the current (partial) day is always meaningful.
  while (out.length > 1 && out[out.length - 1].saat < 6) out.pop();
  return out;
}

// ---------------------------------------------------------------- option

export type BuildInput = {
  forecast: ForecastPoint[];
  plant: Plant;
  nowMs: number;
  nowValue: number | null;
  mode: "hourly" | "daily";
  actual?: ActualPoint[];
  gunes?: { dogus: string; batis: string }[];
  dark: boolean;
  features: ChartFeatures;
  narrow: boolean;
  plotHeightPx: number;
};

export function buildChartOption(input: BuildInput): EChartsOption {
  const {
    forecast,
    plant,
    nowMs,
    nowValue,
    mode,
    actual,
    gunes,
    dark,
    features,
    narrow,
  } = input;
  const T = CHART_TOKENS(dark);
  const tz = plant.timezone;
  const daily = mode === "daily";

  // 26.12.2026: AC sınırı yalnız seri ona yaklaştığında eksene alınır (grafik/k2/saf/olcek.ts eksenTepesi; düşük üretimli günde eğri tabana yapışmasın)
  const rawMax = eksenTepesi(plant.acCapacityKw, Math.max(0, ...forecast.map((p) => Math.max(p.p50, p.p90 ?? p.p50))));
  // v2.360: eksen tavanı SANTRALIN ölçeğinden türer (1/2/5 merdiveni) — sabit
  // 1.000 kW tabanı 2,4 kWp santralın çizgisini dipte okunmaz bırakıyordu
  // (24 Eyl canlı bulgusu). Büyük santralde davranış eskiyle aynı sınıfta.
  const hedef = Math.max(rawMax * 1.05, 1e-3);
  const kat = Math.pow(10, Math.floor(Math.log10(hedef)));
  const mant = hedef / kat;
  const yMax = (mant <= 1 ? 1 : mant <= 2 ? 2 : mant <= 5 ? 5 : 10) * kat;
  // 4-6 çizgi hedefi merdivenle birlikte: 1→5, 2→4, 5→5 dilim.
  const yAralik = yMax / (Math.abs(yMax / kat - 2) < 1e-9 ? 4 : 5);
  const nfEksen = sayiBicimi("tr-TR", { maximumFractionDigits: yAralik >= 1 ? 0 : yAralik >= 0.1 ? 1 : 2 });
  const kwPerPx = yMax / Math.max(input.plotHeightPx, 1);
  const minKw = 3 * kwPerPx; // U2: 3px minimum rendered band height

  // v2.166: undefined 'null degil' tuzagi — acVal'i normalize et; aksi halde
  // AC markLine yAxis: undefined ile kurulur ve ECharts 'coord' cokusu verir.
  const acVal = plant.acCapacityKw ?? null;
  const series: SeriesOption[] = [];
  let cats: string[];
  let axisIntervalFn: (i: number, v: string) => boolean;
  let axisFmtFn: (v: string) => string;
  let nowCat: string;
  let dayRuleCats: string[] = [];
  let tooltipFmt: (c: string) => string;
  let exceedIdx: boolean[] = [];
  let satureIdx: boolean[] = []; // U3

  // v2.218: tooltip rapor-tablosu dili — sol etiket soluk, sag deger tabular
  // hizali, seri murekkebi kucuk kare rozetle (Solargis lejant dili).
  const nokta = (renk: string) =>
    `<span style="display:inline-block;width:8px;height:8px;border-radius:2px;` +
    `background:${renk};margin-right:6px;vertical-align:baseline"></span>`;
  const satir = (etiket: string, deger: string, rozet = "") =>
    `<tr><td style="padding:1px 14px 1px 0;color:${T.mutedText};` +
    `white-space:nowrap">${rozet}${etiket}</td>` +
    `<td style="text-align:right;font-variant-numeric:tabular-nums;` +
    `white-space:nowrap">${deger}</td></tr>`;

  if (!daily) {
    // -------- hourly (24s / 72s / 7g)
    // G3-A (UAT video Y-5, 21.11): seyrek seri (saat atlanmış — ör. gece satırı yazılmamış tohum ya da kesinti) kategori ekseninde
    // 14 saatlik geceyi 1 saatlik yere sıkıştırıyor, doğuş/batış etiketleri aynı kategoriye yapışıyor, 00:00 kategorisi olmadığı için gün
    // çizgisi/etiketi çıkmıyordu. Eksen artık ADIM aralıklı sürekli ızgara (adım = serideki en küçük aralık, en çok 1 saat); eksik saatler
    // null — istemci veri UYDURMAZ (çizgi/bant kesik, tooltip boş). Seri sürekliyse (üretim koşusu tüm saatleri yazar) çıktı birebir aynı.
    const hamMs = forecast.map((p) => toMs(p.ts));
    let adim = 3_600_000;
    for (let i = 1; i < hamMs.length; i++) { const d = hamMs[i] - hamMs[i - 1]; if (d > 0 && d < adim) adim = d; }
    const byMs = new Map(forecast.map((p) => [toMs(p.ts), p]));
    let pts: (ForecastPoint | null)[] = [];
    // QA G3-A Ö-6: adım 1 dk'dan küçükse ya da ızgara 2000 hücreyi aşarsa (ms düzeyi kayık ts) döngüye hiç girilmez — sekme donmaz
    const izgaraMakul = hamMs.length > 0 && adim >= 60_000 && (hamMs[hamMs.length - 1] - hamMs[0]) / adim <= 2000;
    if (izgaraMakul) for (let t = hamMs[0]; t <= hamMs[hamMs.length - 1]; t += adim) pts.push(byMs.get(t) ?? null);
    // QA G3-A İ-1/İ-2: seri sırasız ya da noktalar ızgaraya oturmuyorsa (kayık/kopya ts) ızgara nokta SİLERDİ → eski kategori davranışına dönülür
    const izgaraUyumlu = izgaraMakul && pts.filter(Boolean).length === forecast.length && hamMs.every((v, i) => i === 0 || v > hamMs[i - 1]);
    if (!izgaraUyumlu) pts = forecast.slice();
    cats = izgaraUyumlu ? pts.map((p, i) => p ? p.ts : new Date(hamMs[0] + i * adim).toISOString()) : forecast.map((p) => p.ts);
    let boundaryIdx = -1;
    for (let i = 0; i < cats.length; i++) {
      if (toMs(cats[i]) <= nowMs) boundaryIdx = i;
    }
    nowCat = boundaryIdx >= 0 ? cats[boundaryIdx] : cats[0]; // bos dizide undefined — asagida bekci var
    dayRuleCats = cats.filter((t) => tzHour(toMs(t), tz) === 0);
    axisIntervalFn = (_i, v) => {
      const h = tzHour(toMs(v), tz);
      return cats.length > 96 ? h === 0 : h % 6 === 0;
    };
    axisFmtFn = (v) => fmtAxisLabel(toMs(v), tz);

    const byTs = new Map(forecast.map((p) => [p.ts, p]));
    const hasOuter = forecast.every(
      (p) => typeof p.p10 === "number" && typeof p.p90 === "number",
    );
    const actualByTs = new Map<string, number>();
    (actual ?? []).forEach((a) =>
      actualByTs.set(nearestTs(toMs(a.ts), cats), a.kw),
    );

    if (hasOuter) {
      const loAdj = pts.map((p) => {
        if (!p) return null;
        const lo = p.p10 as number;
        const hi = p.p90 as number;
        return hi - lo < minKw ? Math.max(0, p.p50 - minKw / 2) : lo;
      });
      const hiAdj = pts.map((p) => {
        if (!p) return null;
        const lo = p.p10 as number;
        const hi = p.p90 as number;
        return hi - lo < minKw ? Math.min(yMax, p.p50 + minKw / 2) : hi;
      });
      const lo = splitPastFuture(loAdj, boundaryIdx);
      const hi = splitPastFuture(hiAdj, boundaryIdx);
      series.push(
        ...buildBandSeries("bandPast", lo.past, hi.past, "b_past", {
          fill: T.bandPastFill,
          edge: T.bandPastEdge,
          edgeOpacity: T.bandPastEdgeOpacity,
          edgeWidth: T.bandEdgeWidth,
        }, T.z.bandPast),
        ...buildBandSeries("bandFut", lo.future, hi.future, "b_fut", {
          fill: T.bandFutFill,
          edge: T.bandFutEdge,
          edgeOpacity: T.bandFutEdgeOpacity,
          edgeWidth: T.bandEdgeWidth,
        }, T.z.bandFut),
      );
    }

    // v2.204: IC bant (P25-P75) — Solargis'in ic ice yuzdelik dili.
    // Yalniz TUM noktalar sayisal ise cizilir (eski kosu/Mod A-B: yok).
    // Backend yuvalamayi garanti eder (p10<=p25, p75<=p90); kenar cizgisi
    // yok — ic bant dolgusuyla konusur, dis bandin kenari kaliteyi tasir.
    const hasInner = forecast.every(
      (p) => typeof p.p25 === "number" && typeof p.p75 === "number",
    );
    if (hasInner) {
      const loIc = splitPastFuture(
        pts.map((p) => (p ? (p.p25 as number) : null)), boundaryIdx);
      const hiIc = splitPastFuture(
        pts.map((p) => (p ? (p.p75 as number) : null)), boundaryIdx);
      series.push(
        ...buildBandSeries("bandIcPast", loIc.past, hiIc.past, "b_ic_past", {
          fill: T.bandIcPastFill, edge: T.bandPastEdge,
          edgeOpacity: 0, edgeWidth: 0,
        }, T.z.bandPast + 0.5),
        ...buildBandSeries("bandIcFut", loIc.future, hiIc.future, "b_ic_fut", {
          fill: T.bandIcFutFill, edge: T.bandFutEdge,
          edgeOpacity: 0, edgeWidth: 0,
        }, T.z.bandFut + 0.5),
      );
    }

    if (actualByTs.size > 0) {
      series.push({
        name: "actual",
        type: "line",
        data: cats.map((t) => actualByTs.get(t) ?? null),
        lineStyle: { color: T.actualLine, width: T.actualWidth },
        symbol: "none",
        connectNulls: false,
        z: T.z.p50Past,
        smooth: 0.3,
        smoothMonotone: "x",
      });
    }

    // v2.203: dogus/batis isaretleri — taban cizgisinde amber tik + saat
    // etiketi (D dili). Yalniz API'nin verdigi astronomik ciftler; pencere
    // disindakiler ve verilmeyenler cizilmez.
    if (gunes && gunes.length > 0 && cats.length > 1) {
      const tMin = toMs(cats[0]);
      const tMax = toMs(cats[cats.length - 1]);
      const isaretler: { cat: string; text: string }[] = [];
      for (const g of gunes) {
        const ciftler: [number, string][] = [
          [toMs(g.dogus), "doğuş"], [toMs(g.batis), "batış"]];
        for (const [ms, ad] of ciftler) {
          if (Number.isFinite(ms) && ms >= tMin && ms <= tMax)
            isaretler.push({ cat: nearestTs(ms, cats),
                             text: `${ad} ${fmtClock(ms, tz)}` });
        }
      }
      if (isaretler.length > 0) {
        // v2.229: cok gunlu pencerede (72s+) saat etiketleri birbirine ve
        // "[saat · yerel]" eksen adina biniyordu — 48 saatten uzun dilimde
        // yalniz amber tikler kalir; tam etiket 24s gorunumunde.
        const cokGun = cats.length > 48;
        series.push({
          name: "__gunes",
          type: "scatter",
          data: [],
          silent: true,
          z: T.z.rules,
          markPoint: {
            symbol: "rect",
            symbolSize: [2.4, 10],
            symbolOffset: [0, 5],
            itemStyle: { color: T.mutedText },   // G3-A / U-2: amber yalnız gerçekleşen üretim — tik soluk gri
            silent: true,
            label: {
              // v2.307: "doğuş 06:26" etiketi "[saat · yerel]" eksen adına biniyordu;
              // etiket tikin ÜSTÜNE alındı (grafik içine), eksen adı altta serbest kaldı.
              show: !cokGun, position: "top", distance: narrow ? 6 : 8,
              color: T.mutedText, fontFamily: "'Inter Variable', 'Inter', system-ui, sans-serif",
              fontSize: narrow ? 11 : 12.5,
            },
            data: isaretler.map((m) => ({
              coord: [m.cat, 0], label: { formatter: m.text } })),
          },
        } as unknown as SeriesOption);
      }
    }

    const p50sp = splitPastFuture(pts.map((p) => (p ? p.p50 : null)), boundaryIdx);
    series.push(
      {
        name: "p50past",
        type: "line",
        data: p50sp.past,
        lineStyle: {
          color: T.p50Past,
          width: T.p50PastWidth,
          cap: "round",
          join: "round",
        },
        symbol: "none",
        z: T.z.p50Past,
        smooth: 0.3,
        smoothMonotone: "x",
      },
      {
        name: "p50fut",
        type: "line",
        data: p50sp.future,
        lineStyle: {
          color: T.p50Future,
          width: T.p50FutureWidth,
          cap: "round",
          join: "round",
        },
        symbol: "none",
        z: T.z.p50Fut,
        smooth: 0.3,
        smoothMonotone: "x",
      },
    );

    if (acVal !== null) {
      exceedIdx = pts.map(
        (p) => !!p && (p.p50 > acVal || (typeof p.p90 === "number" && p.p90 > acVal)),
      );
      // U3: doyma = üst bant tavanda AMA aşım değil (aşım kendi dilini
      // konuşuyor); kırpık veride p90 > tavan imkânsız, bu yüzden ayrı test.
      satureIdx = pts.map(
        (p, i) => !!p && bandSature(p.p90, acVal) && !exceedIdx[i],
      );
      const over = pts.map((p) => (p && p.p50 > acVal ? p.p50 : null));
      if (over.some((v) => v !== null)) {
        series.push({
          name: "exceed",
          type: "line",
          data: over,
          lineStyle: { color: T.p50Future, width: 4, cap: "round" },
          symbol: "none",
          silent: true,
          z: T.z.exceed,
          smooth: 0.3,
          smoothMonotone: "x",
        });
      }
    }

    tooltipFmt = (ts: string) => {
      const p = byTs.get(ts);
      if (!p) return "";
      const isPast = toMs(ts) <= nowMs;
      const rows: string[] = [
        satir("P50", `${nfKw.format(p.p50)} kW`,
          nokta(isPast ? T.p50Past : T.p50Future)),
      ];
      if (typeof p.p10 === "number" && typeof p.p90 === "number") {
        rows.push(
          satir("P10–P90",
            `${nfKw.format(p.p10)} – ${nfKw.format(p.p90)} kW`,
            nokta(isPast ? T.bandPastFill : T.bandFutFill)),
          satir("Bant", `${nfKw.format(p.p90 - p.p10)} kW`),
        );
      }
      if (acVal !== null) {
        rows.push(satir("AC payı", `${nfKw.format(acVal - p.p50)} kW`,
          nokta(T.acLimit)));
      }
      const a = actualByTs.get(ts);
      if (typeof a === "number") {
        rows.push(satir("Gerçekleşen", `${nfKw.format(a)} kW`,
          nokta(T.actualLine)));
      }
      const notlar: string[] = [];
      if (typeof p.p90 === "number" && bandSature(p.p90, acVal)) {
        // U3: sıfır/ince bant burada kesinlik değil, tavan kesmesi.
        notlar.push(`<div style="margin-top:4px;color:${T.mutedText};` +
          `font-size:12.5px">Aralık AC sınırına dayalı; üst değer kırpılmış</div>`);
      }
      return (
        `<b>${fmtTime(toMs(ts), tz)}</b> <span style="color:${T.mutedText}">${isPast ? "geçmiş" : "tahmin"}</span>` +
        `<table style="border-collapse:collapse;margin-top:4px">` +
        rows.join("") + `</table>` + notlar.join("")
      );
    };
  } else {
    // -------- daily envelope (>7g) — V1 ribbon around the peak, D7 max(P50)
    const days = buildDays(forecast, tz);
    cats = days.map((d) => d.label);
    const byLabel = new Map(days.map((d) => [d.label, d]));
    let bIdx = -1;
    for (let i = 0; i < days.length; i++) {
      if (days[i].firstMs <= nowMs) bIdx = i;
    }
    nowCat = bIdx >= 0 ? cats[bIdx] : cats[0];
    axisIntervalFn = () => true;
    axisFmtFn = (v) => v;

    const hasQ = days.every(
      (d) => d.maxP10 !== null && d.maxP90 !== null,
    );
    const peak = days.map((d) => d.maxP50);
    const peakSp = splitPastFuture(peak, bIdx);

    if (hasQ) {
      const loAdj = days.map((d) => {
        const lo = d.maxP10 as number;
        const hi = d.maxP90 as number;
        return hi - lo < minKw ? Math.max(0, d.maxP50 - minKw / 2) : lo;
      });
      const hiAdj = days.map((d) => {
        const lo = d.maxP10 as number;
        const hi = d.maxP90 as number;
        return hi - lo < minKw ? Math.min(yMax, d.maxP50 + minKw / 2) : hi;
      });
      const lo = splitPastFuture(loAdj, bIdx);
      const hi = splitPastFuture(hiAdj, bIdx);
      series.push(
        ...buildBandSeries("ribPast", lo.past, hi.past, "r_past", {
          fill: T.bandPastFill,
          edge: T.bandPastEdge,
          edgeOpacity: T.bandPastEdgeOpacity,
          edgeWidth: T.bandEdgeWidth,
        }, T.z.bandPast),
        ...buildBandSeries("ribFut", lo.future, hi.future, "r_fut", {
          fill: T.bandFutFill,
          edge: T.bandFutEdge,
          edgeOpacity: T.bandFutEdgeOpacity,
          edgeWidth: T.bandEdgeWidth,
        }, T.z.bandFut),
      );
    }

    series.push(
      {
        name: "peakPast",
        type: "line",
        data: peakSp.past,
        lineStyle: { color: T.p50Past, width: 2, cap: "round" },
        symbol: "none",
        z: T.z.p50Past,
      },
      {
        name: "peakFut",
        type: "line",
        data: peakSp.future,
        lineStyle: { color: T.p50Future, width: 2, cap: "round" },
        symbol: "none",
        z: T.z.p50Fut,
      },
    );

    if (acVal !== null) {
      exceedIdx = days.map((d) => d.maxP50 > acVal);
      const over = days.map((d) => (d.maxP50 > acVal ? d.maxP50 : null));
      if (over.some((v) => v !== null)) {
        series.push({
          name: "exceed",
          type: "line",
          data: over,
          lineStyle: { color: T.p50Future, width: 4, cap: "round" },
          symbol: "none",
          silent: true,
          z: T.z.exceed,
        });
      }
    }

    tooltipFmt = (label: string) => {
      const d = byLabel.get(label);
      if (!d) return "";
      const isPast = d.lastMs <= nowMs;
      const rows: string[] = [
        satir("Tepe P50", `${nfKw.format(d.maxP50)} kW`,
          nokta(isPast ? T.p50Past : T.p50Future)),
      ];
      if (d.maxP10 !== null && d.maxP90 !== null) {
        rows.push(satir("Tepe P10–P90",
          `${nfKw.format(d.maxP10)} – ${nfKw.format(d.maxP90)} kW`,
          nokta(isPast ? T.bandPastFill : T.bandFutFill)));
      }
      if (acVal !== null) {
        rows.push(satir("AC payı", `${nfKw.format(acVal - d.maxP50)} kW`,
          nokta(T.acLimit)));
      }
      return (
        `<b>${label}</b> <span style="color:${T.mutedText}">${isPast ? "geçmiş" : "tahmin"}</span>` +
        `<table style="border-collapse:collapse;margin-top:4px">` +
        rows.join("") + `</table>`
      );
    };
  }

  // -------- rules: day boundaries + AC (no markers, V2/V3)
  series.push({
    name: "__rules",
    type: "line",
    data: [],
    silent: true,
    markLine: {
      silent: true,
      symbol: ["none", "none"], // series-level: kills default circle/arrow
      data: [
        ...dayRuleCats.map((t) => ({
          xAxis: t,
          lineStyle: { type: [2, 4], color: T.dayBreak, width: 1 },
          label: { show: false },
        })),
        ...(acVal !== null && acVal <= yMax
          ? [
              {
                yAxis: acVal,
                lineStyle: { color: T.acLimit, type: [6, 4], width: 1.5 },
                label: { show: false },
              },
            ]
          : []),
      ] as never,
    },
    markArea:
      acVal !== null && (exceedIdx.some(Boolean) || satureIdx.some(Boolean))
        ? {
            silent: true,
            data: [
              ...contiguous(exceedIdx).map(([a, b]) => [
                {
                  xAxis: cats[a],
                  yAxis: acVal,
                  itemStyle: { color: T.acExceedTint },
                },
                { xAxis: cats[b], yAxis: yMax },
              ]),
              // U3: tavan altına yapışık ince şerit — kalınlık U2'nin
              // 3px diliyle (3*kwPerPx), taban 0'ın altına düşmez.
              ...contiguous(satureIdx).map(([a, b]) => [
                {
                  xAxis: cats[a],
                  yAxis: acVal,
                  itemStyle: { color: T.satureTint },
                },
                { xAxis: cats[b], yAxis: Math.max(0, acVal - 3 * kwPerPx) },
              ]),
            ] as never,
          }
        : undefined,
    z: T.z.rules,
  });

  // -------- now divider: its own series, single triangle at the top (V3)
  if (nowCat !== undefined) series.push({
    name: "__now",
    type: "line",
    data: [],
    silent: true,
    markLine: {
      silent: true,
      symbol: ["none", "triangle"],
      symbolSize: 8,
      symbolRotate: 180,
      data: [
        {
          xAxis: nowCat,
          lineStyle: { type: [6, 3], color: T.nowLine, width: 1.5 },
          label: { show: false },
        },
      ] as never,
    },
    z: T.z.rules,
  });

  // -------- D3: filled dot at the series value on the now divider
  if (nowValue !== null && !daily && nowCat !== undefined) {
    series.push({
      name: "__nowdot",
      type: "scatter",
      data: [[nowCat, nowValue]] as never,
      symbolSize: 8,
      itemStyle: {
        color: T.nowLine,
        borderColor: T.surface,
        borderWidth: 1.5,
      },
      silent: true,
      z: T.z.nowDot,
    });
  }

  return {
    animation: false,
    backgroundColor: "transparent",
    legend: { show: false }, // legend is the component's HTML layer
    grid: {
      // v2.201: D cizim dili — dondurulmus eksen basligi + alt eksen notu payi
      left: narrow ? 60 : 76, // 60: «AC 3.560» etiketi 11 px'te sütuna sığsın (24.10)
      right: narrow ? 12 : 16,
      top: 34,
      bottom: features.dataZoom ? 58 : narrow ? 32 : 48,
    },
    graphic:
      acVal !== null
        ? [
            {
              type: "text",
              // Dar ekranda «AC 3.560» (12 px mono ≈ 62 px) 52 px'lik eksen sütununa sığmayıp eksen çizgisi ve
              // «şimdi» noktasının üstüne taşıyordu (24.10 üç motor turu, 375 px); sağ uca almak P90 tepesine biniyordu.
              // 31.10 (v2.514): eksen sütununda kalınca ekranın ortasındaki «Güç [kW]» eksen başlığıyla çakışıyordu
              // (AC = tavanın yarısı). Etiket artık çizim alanının SAĞ kenarında, kesikli çizginin hemen ÜSTÜNDE:
              // AC üstünde hiçbir seri bulunmaz (kırpık) ve «şimdi» çizgisi sağ uca nadiren gelir; eksen sütunu başlığa kalır.
              right: (narrow ? 12 : 16) + 6,
              top: acVal > yMax ? 34 + 2 : 34 + input.plotHeightPx * (1 - acVal / yMax) - (narrow ? 14 : 16),   // eksen dışındaysa çizgi yok; not üst köşede
              style: {
                text: acVal > yMax ? `AC ${nfKw.format(acVal)} · eksenin üstünde` : `AC ${nfKw.format(acVal)}`,
                fill: T.acLimit,
                font: `12px 'IBM Plex Sans', 'Inter Variable', 'Inter', system-ui, sans-serif`,
              },
              silent: true,
              z: 50,
            },
          ]
        : [],
    xAxis: {
      type: "category",
      data: cats,
      boundaryGap: false,
      axisLabel: {
        color: T.axisText,
        hideOverlap: true,
        interval: axisIntervalFn as never,
        formatter: axisFmtFn,
        fontFamily: "'Inter Variable', 'Inter', system-ui, sans-serif",
        fontSize: narrow ? 11 : 13,
      },
      // v2.218: Solargis cizim dili — taban cizgisi izgaradan belirgin,
      // etiketli saatlerde kisa dis tik (Fig 7.3/7.6 eksen grameri).
      axisLine: { lineStyle: { color: T.baseLine } },
      axisTick: {
        show: true,
        interval: axisIntervalFn as never,
        length: 4,
        lineStyle: { color: T.baseLine },
      },
      splitLine: { show: false },
      // v2.201: D cizim dili — Solargis'in koseli parantezli eksen notu
      ...(narrow ? {} : {
        name: daily ? "[yerel gün]" : "[yerel saat]",
        nameLocation: "middle" as const,
        nameGap: 30,
        nameTextStyle: { color: T.unitText, fontFamily: "'Inter Variable', 'Inter', system-ui, sans-serif", fontSize: 12.5 },
      }),
    },
    yAxis: {
      type: "value",
      min: 0,
      max: yMax,
      // v2.218 → v2.360: aralık artık merdivenden türer (küçük santral dahil).
      interval: yAralik,
      axisLabel: {
        color: T.axisText,
        fontFamily: "'Inter Variable', 'Inter', system-ui, sans-serif",
        fontSize: narrow ? 11 : 13,
        // v2.360: küçük eksende ondalık korunur — 0,4/0,8 etiketleri "0" diye
        // yuvarlanıp merdiven boyunca "0 0 1 1 2" okunuyordu.
        formatter: (v: number) => nfEksen.format(v),
      },
      splitLine: { lineStyle: { color: T.gridLine, width: 1 } },
      ...(narrow ? {} : {
        name: "Güç [kW]",
        nameLocation: "middle" as const,
        nameGap: 56,
        nameRotate: 90,
        nameTextStyle: { color: T.unitText, fontFamily: "'Inter Variable', 'Inter', system-ui, sans-serif", fontSize: 12.5 },
      }),
    },
    ...(features.dataZoom
      ? {
          dataZoom: [
            { type: "inside" as const },
            { type: "slider" as const, height: 18, bottom: 6 },
          ],
        }
      : {}),
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "cross", label: { show: false } },
      backgroundColor: T.surface,
      borderColor: T.gridLine,
      borderWidth: 0.5,
      extraCssText: "box-shadow:none;",
      textStyle: { color: T.labelText, fontFamily: "'Inter Variable', 'Inter', system-ui, sans-serif", fontSize: 13 },
      formatter: (params: unknown) => {
        const arr = params as { axisValue: string }[];
        if (!arr?.length) return "";
        return tooltipFmt(arr[0].axisValue);
      },
    },
    series,
  };
}

// ---------------------------------------------------------------- component

function useDomDark(override?: boolean): boolean {
  const read = () =>
    typeof document !== "undefined" &&
    document.documentElement.dataset.tema === "koyu";
  const [domDark, setDomDark] = useState(read);
  useEffect(() => {
    if (typeof document === "undefined") return;
    // 24.10: yalnız data-tema — Kabuk'un 120 ms'lik .tema-gecisi sınıfı tema bilgisi taşımaz (useTema ile aynı karar)
    const obs = new MutationObserver(() => setDomDark(read()));
    obs.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-tema"],
    });
    return () => obs.disconnect();
  }, []);
  return override ?? domDark;
}

// 23.10 altıncı tur: lejant örneği ÇİZİMLE aynı — kalınlık çizgi serisinden (geçmiş 2, tahmin 3), kesikli yalnız
// gerçekten kesikli çizilen AC sınırı (eskiden «Tahmin P50» kesikli gösterilip düz çiziliyordu).
function LineSample({ color, dashed, width = 3 }: { color: string; dashed?: boolean; width?: number }) {
  return (
    <span
      style={{
        display: "inline-block",
        width: 20,
        borderTop: dashed ? `${width}px dashed ${color}` : `${width}px solid ${color}`,
        verticalAlign: "middle",
      }}
    />
  );
}

function BandSample({
  pastFill,
  futFill,
  pastEdge,
  futEdge,
}: {
  pastFill: string;
  futFill: string;
  pastEdge: string;
  futEdge: string;
}) {
  return (
    <span
      style={{
        display: "inline-flex",
        width: 18,
        height: 10,
        verticalAlign: "middle",
        borderTop: `1px solid ${futEdge}`,
        borderBottom: `1px solid ${pastEdge}`,
      }}
    ><i style={{ flex: 1, background: pastFill }} /><i style={{ flex: 1, background: futFill }} /></span>
  );
}

export default function ProductionForecastChart({
  forecast,
  plant,
  nowMs,
  nowValue,
  mode,
  actual,
  gunes,
  dark,
  features = {},
  height = 360,
}: ProductionForecastChartProps) {
  const ref = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const [kut, setKut] = useState(() => echartsHazir());
  useEffect(() => {
    if (kut) return;
    let acik = true;
    echartsYukle().then((m) => { if (acik) setKut(m); }, () => { /* ağ yoksa grafik boş kalır */ });
    return () => { acik = false; };
  }, [kut]);
  const [narrow, setNarrow] = useState(false);
  const isDark = useDomDark(dark);
  const T = CHART_TOKENS(isDark);

  const daily = mode === "daily";
  const hasOuter =
    !daily &&
    forecast.every(
      (p) => typeof p.p10 === "number" && typeof p.p90 === "number",
    );
  const hasActual = !daily && (actual ?? []).length > 0;
  // v2.204: ic bant lejanti — veri tam ise gorunur
  const hasInner =
    !daily &&
    forecast.every(
      (p) => typeof p.p25 === "number" && typeof p.p75 === "number",
    );
  const plotHeightPx = height - 34 - (features.dataZoom ? 58 : 30);

  const option = useMemo(
    () =>
      buildChartOption({
        forecast,
        plant,
        nowMs,
        nowValue,
        mode,
        actual,
        gunes,
        dark: isDark,
        features,
        narrow,
        plotHeightPx,
      }),
    [
      forecast,
      plant,
      nowMs,
      nowValue,
      mode,
      actual,
      gunes,
      isDark,
      features,
      narrow,
      plotHeightPx,
    ],
  );

  useEffect(() => {
    if (!ref.current || !kut) return;
    const chart = kut.init(ref.current);
    chartRef.current = chart;
    const onResize = () => {
      chart.resize();
      setNarrow(ref.current ? ref.current.clientWidth < 480 : false);
    };
    onResize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartRef.current = null;
    };
  }, [kut]);

  useEffect(() => {
    chartRef.current?.setOption(option, { notMerge: true });
  }, [option, kut]);

  const exportCsv = () => {
    const head = ["ts", "p10", "p50", "p90", "gerceklesen_kw"];
    const aBy = new Map((actual ?? []).map((a) => [a.ts, a.kw]));
    const lines = forecast.map((p) =>
      [p.ts, p.p10 ?? "", p.p50, p.p90 ?? "", aBy.get(p.ts) ?? ""].join(","),
    );
    const blob = new Blob([[head.join(","), ...lines].join("\n")], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "pvquant_tahmin.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportPng = () => {
    const chart = chartRef.current;
    if (!chart) return;
    const a = document.createElement("a");
    a.href = chart.getDataURL({ pixelRatio: 2, backgroundColor: T.surface });
    a.download = "pvquant_tahmin.png";
    a.click();
  };

  // 22.10 ikinci denetim: dışa aktarma düğmeleri panel hap diliyle (Inter Tight 500, 999 köşe)
  // 23.10 altıncı tur: ≥32 px (panel düğme tabanı); üç krom satırı (lejant / şimdi+birim / PNG-CSV) TEK şeride indi:
  // şimdi hapı solda, lejant ortada (.lejant: gövde ailesi), dışa aktarma sağda; dar ekranda sarar.
  const btn: React.CSSProperties = {
    font: "600 13px var(--font)",
    padding: "5px 12px",
    minHeight: 32,
    border: `1px solid ${T.btnBorder}`,
    borderRadius: "var(--r)",
    background: "transparent",
    color: "inherit",
    cursor: "pointer",
  };
  const pill: React.CSSProperties = {
    font: "500 12.5px var(--font)",
    background: T.surface,
    border: `1px solid ${T.btnBorder}`,
    borderRadius: "var(--r)",
    padding: "4px 10px",
    whiteSpace: "nowrap",
  };

  return (
    <div>
      <div className="grafik-serit">
        <span style={{ ...pill, color: T.labelText }} aria-label="şu anki beklenen üretim">
          <span style={{ color: T.mutedText, marginRight: 6 }}>şimdi</span>
          {nowValue !== null ? `${nfKw.format(nowValue)} kW` : "—"}
        </span>
        <div className="lejant" role="list" aria-label="grafik açıklaması" style={{ gap: narrow ? "6px 12px" : "6px 16px" }}>
          <span role="listitem">
            <LineSample color={T.p50Past} width={T.p50PastWidth} />
            {daily ? "Geçmiş tepe" : "Geçmiş P50"}
          </span>
          <span role="listitem">
            <LineSample color={T.p50Future} width={T.p50FutureWidth} />
            {daily ? "Tahmin tepe" : "Tahmin P50"}
          </span>
          {hasInner && (
            <span role="listitem">
              <BandSample
                pastFill={T.bandIcPastFill}
                futFill={T.bandIcFutFill}
                pastEdge="transparent"
                futEdge="transparent"
              />
              P25–P75
            </span>
          )}
          {(hasOuter || daily) && (
            <span role="listitem">
              <BandSample
                pastFill={T.bandPastFill}
                futFill={T.bandFutFill}
                pastEdge={T.bandPastEdge}
                futEdge={T.bandFutEdge}
              />
              {daily ? "Tepe P10–P90" : "P10–P90"}
            </span>
          )}
          {plant.acCapacityKw !== null && (
            <span role="listitem">
              <LineSample color={T.acLimit} dashed width={1.5} />
              AC sınırı
            </span>
          )}
          {hasActual && (
            <span role="listitem">
              <LineSample color={T.actualLine} width={2} />
              Gerçekleşen
            </span>
          )}
        </div>
        {(narrow || daily) && (
          <span style={{ font: "12.5px 'Inter Variable', 'Inter', system-ui, sans-serif", color: T.mutedText, whiteSpace: "nowrap" }}>
            {daily ? "günlük tepe ve aralık, " : ""}kW
          </span>
        )}
        {features.exportButtons && (
          <span style={{ display: "inline-flex", gap: 6, marginLeft: "auto" }}>
            <button style={btn} onClick={exportPng} title="Grafiği PNG olarak indir">
              PNG
            </button>
            <button style={btn} onClick={exportCsv} title="Seriyi CSV olarak indir">
              CSV
            </button>
          </span>
        )}
      </div>
      <div ref={ref} style={{ width: "100%", height }} />
    </div>
  );
}
