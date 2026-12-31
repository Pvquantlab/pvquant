/** Vitrin grafiklerinin TEK veri kaynağı (canlı grafik katmanı): üç günlük TEMSİLİ güneş santrali akışı (Dün · Bugün · Yarın).
 *  Ölçüm ya da tahmin çıktısı DEĞİLDİR; hiçbir santralin verisi değildir ve her pano bunu görünür yüzeyde söyler
 *  («Örnek santral görünümü», «Temsili gündür; gerçek santral verisi değildir»). Sayılar elle yazılmaz: aşağıdaki gün yayından
 *  ve sabit katsayılı bulut dokusundan HESAPLANIR; rastgelelik yoktur (aynı girdi → aynı çıktı, derlemede de tarayıcıda da).
 *
 *  Motor, referans telemetri tuvalinin (koyu terminal) veri bölümünün birebir taşınmasıdır; işlev ve alan adları kaynakla aynıdır:
 *  `cloudNoise` (bulut dokusu), `buildDayPoint` (on beş dakikalık nokta), `attachHourlyBlocks` (saatlik program blokları).
 *  Değerler kurulu güce yüzde orandır (0–100), tek ondalığa yuvarlanır. `p10` / `p90` kötümser ve iyimser sınırdır.
 *  Değişmezler test/vitrin/grafik-veri.test.ts'te bekçilenir: gece sıfır; her noktada 0 ≤ kötümser ≤ tahmin ≤ iyimser ≤
 *  açık gökyüzü ≤ EAK; teslim gününde her saatin programı kendi kötümser–iyimser aralığının içinde; NaN yok. */

/** Emre amade kapasite (EAK): santralin verebileceği en yüksek güç, kurulu güce yüzde oran. Hiçbir seri bunu aşamaz. */
export const EAK_VAL = 96.0;
/** «Şimdi»: Bugün 13:30 (289 noktanın 150'ncisi). Öncesi gerçekleşen, sonrası tahmin. */
export const NOW_IDX_3D = 96 + 54;
/** Akışın üç günü; uzlaştırma panosunun günü «Dün», üretim programı panosunun teslim günü «Yarın». */
export const GORELI_ADLAR = ["Dün", "Bugün", "Yarın"] as const;
export const UZLASTIRMA_GUNU = 0;
export const TESLIM_GUNU = 2;

export interface Nokta {
  absStep: number; dayIdx: number; stepInDay: number;
  dayName: string; timeLabel: string; hourLabel: string; fullLabel: string;
  /** Açık gökyüzü tavanı (en arkadaki noktalı yay). */
  clearSky: number;
  /** Gerçekleşen üretim; şimdi anından sonra henüz yoktur (null). */
  actual: number | null;
  forecast: number; p10: number; p90: number;
  isForecast: boolean;
  /** Saatlik program ve aynı saatin kötümser / iyimser sınırı (saatin dört çeyreğinde aynı değer). */
  kgup: number; kgupP10: number; kgupP90: number;
}

export function cloudNoise(t: number): number {
  return (
    Math.sin(t * 0.43) * 0.40 +
    Math.sin(t * 1.17 + 1.3) * 0.28 +
    Math.sin(t * 2.63 + 0.6) * 0.19 +
    Math.sin(t * 5.19 + 2.0) * 0.09 +
    Math.cos(t * 8.41 + 0.4) * 0.04
  );
}

export function buildDayPoint(dayIdx: number, stepInDay: number, nowAbsStep: number, teslim = false): Nokta {
  const absStep = dayIdx * 96 + stepInDay;
  const hourFloat = stepInDay / 4;
  const sunrise = 5.75;
  const sunset = 18.75;

  let clearSky = 0;
  if (hourFloat > sunrise && hourFloat < sunset) {
    const norm = (hourFloat - sunrise) / (sunset - sunrise);
    const peak = teslim ? 88.0 : dayIdx === 0 ? 86.2 : dayIdx === 1 ? 85.4 : 84.0;
    clearSky = Math.pow(Math.sin(norm * Math.PI), 1.16) * peak;
  }

  let cloudFactor = 1.0;
  if (clearSky > 0.5) {
    const n = cloudNoise(absStep * 0.25);
    if (dayIdx === 0) {
      // Dün: sabah kısa bulut, öğlen açık
      const dip = Math.exp(-Math.pow((hourFloat - 10.6) / 0.85, 2)) * 0.19;
      cloudFactor = 0.96 - dip - Math.max(0, n) * 0.12;
    } else if (dayIdx === 1) {
      // Bugün: öğleden sonra belirgin bulut geçişi
      const dip1 = Math.exp(-Math.pow((hourFloat - 11.4) / 0.95, 2)) * 0.13;
      const dip2 = Math.exp(-Math.pow((hourFloat - 14.3) / 1.15, 2)) * 0.30;
      cloudFactor = 0.94 - dip1 - dip2 - Math.max(0, n + 0.06) * 0.14;
    } else if (teslim) {
      // Teslim günü (yalnız üretim programı veri seti): az bulutlu gün, öğleden sonra hafif geçiş; öğle zirvesi ≈ %79 ve
      // program kendi aralığının ortasında (üstünde de altında da pay kalır)
      const dip = Math.exp(-Math.pow((hourFloat - 14.2) / 1.2, 2)) * 0.05;
      cloudFactor = 0.925 - dip - Math.max(0, n) * 0.03;
    } else {
      // Yarın: parçalı bulutlu, tahmin aralığı belirgin
      const dip = Math.exp(-Math.pow((hourFloat - 12.8) / 1.5, 2)) * 0.23;
      cloudFactor = 0.90 - dip - Math.max(0, n + 0.10) * 0.16;
    }
    cloudFactor = Math.max(0.28, Math.min(0.99, cloudFactor));
  }

  const rawVal = Math.min(EAK_VAL, Math.min(clearSky, clearSky * cloudFactor));
  const isForecast = absStep > nowAbsStep;
  const horizonHours = Math.max(0, (absStep - nowAbsStep) / 4);

  const spread = clearSky > 1.0
    ? (3.4 + Math.min(12.2, horizonHours * 0.28)) * (clearSky / 85)
    : 0;

  const forecast = Number(rawVal.toFixed(1));
  const p10 = Number(Math.max(0, forecast - spread * 1.10).toFixed(1));
  const p90 = Number(Math.min(clearSky, Math.min(EAK_VAL, forecast + spread * 0.92)).toFixed(1));

  const hh = String(Math.floor(hourFloat)).padStart(2, "0");
  const mm = String((stepInDay % 4) * 15).padStart(2, "0");

  return {
    absStep,
    dayIdx,
    stepInDay,
    dayName: GORELI_ADLAR[dayIdx],
    timeLabel: `${hh}:${mm}`,
    hourLabel: `${hh}:00`,
    fullLabel: `${GORELI_ADLAR[dayIdx]} · ${hh}:${mm}`,
    clearSky: Number(clearSky.toFixed(1)),
    actual: isForecast ? null : forecast,
    forecast,
    p10,
    p90,
    isForecast,
    kgup: 0,
    kgupP10: 0,
    kgupP90: 0,
  };
}

/** Saatlik program bloklarını bağlar: teslim gününde program her saatte kesinlikle [kgupP10, kgupP90] içinde kalır. */
export function attachHourlyBlocks(series: Nokta[], withActualBias: boolean): Nokta[] {
  const hourMap = new Map<number, Nokta[]>();
  for (let i = 0; i < series.length; i++) {
    const hKey = Math.floor(series[i].absStep / 4);
    if (!hourMap.has(hKey)) hourMap.set(hKey, []);
    hourMap.get(hKey)!.push(series[i]);
  }

  hourMap.forEach((pts, hKey) => {
    const avgF = pts.reduce((a, p) => a + p.forecast, 0) / pts.length;
    const avgP10 = pts.reduce((a, p) => a + p.p10, 0) / pts.length;
    const avgP90 = pts.reduce((a, p) => a + p.p90, 0) / pts.length;

    if (avgF < 1.2) {
      for (let j = 0; j < pts.length; j++) {
        pts[j].kgup = 0;
        pts[j].kgupP10 = 0;
        pts[j].kgupP90 = 0;
      }
      return;
    }

    let kgupVal: number;
    const bandLow = Number(Math.max(0, avgP10).toFixed(1));
    const bandHigh = Number(Math.min(EAK_VAL, Math.max(avgP90, avgF + 2.4)).toFixed(1));

    if (withActualBias) {
      // Dün (program ve gerçekleşen): saatlik program ile gerçekleşen arasında belirgin fark
      const bias = Math.sin(hKey * 0.92 + 0.5) * 4.6;
      kgupVal = Number(Math.max(0, Math.min(EAK_VAL, avgF + bias)).toFixed(1));
    } else {
      // Yarın (teslim programı): program her saatte kendi kötümser–iyimser aralığının içinde
      const minSafe = bandLow + Math.min(1.6, (bandHigh - bandLow) * 0.25);
      const maxSafe = bandHigh - Math.min(1.6, (bandHigh - bandLow) * 0.25);
      const gentleNudge = Math.sin(hKey * 0.68) * 1.1;
      kgupVal = Number(Math.max(minSafe, Math.min(maxSafe, avgF + gentleNudge)).toFixed(1));
    }

    for (let j = 0; j < pts.length; j++) {
      pts[j].kgup = kgupVal;
      pts[j].kgupP10 = bandLow;
      pts[j].kgupP90 = bandHigh;
    }
  });

  return series;
}

export type Mode = "flow3d" | "kgup" | "actual";
export interface VeriSeti { mode: Mode; points: readonly Nokta[]; nowIndex: number }

/** Üç sabit veri seti. */
export const DATASETS: Readonly<Record<Mode, VeriSeti>> = (() => {
  // 1) Üç günlük akış (Dün 00:00 → Yarın 24:00 = 289 nokta)
  const flow3d: Nokta[] = [];
  for (let i = 0; i <= 288; i++) {
    const d = Math.min(2, Math.floor(i / 96));
    const s = i === 288 ? 95 : i % 96;
    flow3d.push(buildDayPoint(d, s, NOW_IDX_3D));
  }
  // son nokta günün kapanışıdır: 23:45'in değerini taşır, kendi saatiyle okunur (tabloda aynı saat iki kez yazılmaz)
  flow3d[288] = { ...flow3d[288], timeLabel: "24:00", fullLabel: `${GORELI_ADLAR[2]} · 24:00` };

  // 2) Üretim programı: Yarın 05:00 (adım 20) .. 20:00 (adım 80) = 61 nokta (on beş saat)
  const kgup: Nokta[] = [];
  for (let s = 20; s <= 80; s++) {
    const p = buildDayPoint(2, s, NOW_IDX_3D, true);
    p.isForecast = true;
    p.actual = null;
    p.fullLabel = `Yarın · ${p.hourLabel}`;
    kgup.push(p);
  }
  attachHourlyBlocks(kgup, false);

  // 3) Program ve gerçekleşen: Dün 05:00 .. 20:00 = 61 nokta
  const actual: Nokta[] = [];
  for (let s = 20; s <= 80; s++) {
    const p = buildDayPoint(0, s, 999);
    p.isForecast = false;
    p.fullLabel = `Dün · ${p.timeLabel}`;
    actual.push(p);
  }
  attachHourlyBlocks(actual, true);

  return {
    flow3d: { mode: "flow3d", points: flow3d, nowIndex: NOW_IDX_3D },
    kgup: { mode: "kgup", points: kgup, nowIndex: -1 },
    actual: { mode: "actual", points: actual, nowIndex: -1 },
  };
})();

/** Dönem raporu şeridi: uzlaştırma gününün 06:00–18:00 saatlik ortalama gerçekleşen üretimi (yüzde). */
export function raporSaatleri(): readonly { saat: number; gercek: number }[] {
  const pts = DATASETS.actual.points;
  return Array.from({ length: 13 }, (_, k) => {
    const saat = pts.filter((p) => Math.floor(p.stepInDay / 4) === k + 6);
    return { saat: k + 6, gercek: saat.reduce((a, p) => a + (p.actual ?? 0), 0) / saat.length };
  });
}
