/**
 * tahminPencere — pure windowing/anchoring/aggregation for the Tahminler view.
 *
 * D1/D2 architecture: the page fetches ONE full series (ufuk="16d") and every
 * view is a client-side slice around a single anchor t0 = now floored to the
 * hour. The now-value is computed ONCE from that anchor and shared by all
 * views. No DOM, no ECharts — unit-testable as-is.
 *
 * D4: forecast hours are reported as the ACTUAL future samples in the slice
 * (the archive may end before t0 + nominal horizon); past context is stated
 * separately. Horizon keys are the API contract and unchanged.
 */

import type { TahminSerisi } from "../../api/types";
import { tarihBicimi } from "../../lib/bicim";

export type Ufuk = "24h" | "72h" | "7d" | "16d";
export type Saatlik = TahminSerisi["saatlik"][number];

/** Nominal FORECAST span per horizon key (hours ahead of t0). */
export const UFUK_ILERI_SAAT: Record<Ufuk, number> = {
  "24h": 24,
  "72h": 72,
  "7d": 168,
  "16d": 360, // v2.156 user decision: horizon is 15 days / 360 h
};

/** Trailing past-context window per horizon — the single named table (D1). */
export const GECMIS_BAGLAM_SAAT: Record<Ufuk, number> = {
  "24h": 6,
  "72h": 24,
  "7d": 24,
  "16d": 24,
};

/** Views above 7 days render the daily envelope (L1). */
export const GUNLUK_MOD: Record<Ufuk, boolean> = {
  "24h": false,
  "72h": false,
  "7d": false,
  "16d": true,
};

const toMs = (ts: string) => new Date(ts).getTime();

/** Anchor: now floored to the current hour (D1). */
export function t0Hesapla(nowMs: number): number {
  return Math.floor(nowMs / 3_600_000) * 3_600_000;
}

/**
 * The single now-value (D2): P50 at the sample matching the floored anchor;
 * nearest-sample fallback when the archive grid is offset. Every view must
 * receive THIS value.
 */
export function simdiDegeri(
  saatlik: Saatlik[],
  t0Ms: number,
): number | null {
  const i = enYakinIdx(saatlik, t0Ms);
  return i === null ? null : saatlik[i].p50_kw;
}

/** v2.318 (K7): t0'a en yakın örneğin GERÇEK ölçümü (gercek_kw) — yoksa null.
 *  simdiDegeri ile aynı ≤1 saat penceresi; adı, döndürdüğünün ÖLÇÜM olduğunu
 *  söyler (simdiDegeri'nin p50 döndürdüğü adından okunmuyordu — kadran bu
 *  yüzden bir kez tahmini "anlık güç" diye çizmişti, v2.310). */
export function simdiGercegi(
  saatlik: Saatlik[],
  t0Ms: number,
): number | null {
  const i = enYakinIdx(saatlik, t0Ms);
  return i === null ? null : saatlik[i].gercek_kw;
}

/** G4-C1 (UAT G4-3, QA İ-1): kadran için SON TAMAMLANMIŞ saatin ölçümü. t0 = floor(şimdi) süren saattir ve API ona ölçüm vermez (ts+1 sa ≤ şimdi
 *  kuralı); bu yüzden t0−1 sa (yoksa t0−2 sa) örneğinin gercek_kw'si döner, ts ile birlikte (etiket «HH:00 saati»). Daha eskisi «anlık» sayılmaz → null. */
export function simdiGercekSon(
  saatlik: Saatlik[],
  t0Ms: number,
): { kw: number; ts: string } | null {
  for (const geri of [1, 2]) {
    const hedef = t0Ms - geri * 3_600_000;
    const s = saatlik.find((x) => Math.abs(toMs(x.ts) - hedef) < 60_000);
    if (s && s.gercek_kw !== null) return { kw: s.gercek_kw, ts: s.ts };
  }
  return null;
}

function enYakinIdx(saatlik: Saatlik[], t0Ms: number): number | null {
  if (saatlik.length === 0) return null;
  let best = 0;
  let bestD = Infinity;
  for (let i = 0; i < saatlik.length; i++) {
    const d = Math.abs(toMs(saatlik[i].ts) - t0Ms);
    if (d < bestD) {
      bestD = d;
      best = i;
    }
  }
  // > 1h away means t0 is outside the archive entirely — no honest now-value.
  return bestD <= 3_600_000 ? best : null;
}

export type Dilim = {
  saatlik: Saatlik[];
  /** actual past-context hours included (may be clamped by archive start) */
  gecmisSaat: number;
  /** actual FORECAST hours included (may be clamped by archive end) — D4 */
  tahminSaat: number;
  /** nominal forecast hours for the tab label */
  nominalSaat: number;
};

/** Slice [t0 - context, t0 + horizon], clamped to the archive (D1/D5). */
export function dilimle(
  saatlik: Saatlik[],
  t0Ms: number,
  ufuk: Ufuk,
): Dilim {
  const startMs = t0Ms - GECMIS_BAGLAM_SAAT[ufuk] * 3_600_000;
  const endMs = t0Ms + UFUK_ILERI_SAAT[ufuk] * 3_600_000;
  const kesit = saatlik.filter((s) => {
    const ms = toMs(s.ts);
    return ms >= startMs && ms <= endMs;
  });
  let gecmis = 0;
  let tahmin = 0;
  for (const s of kesit) {
    if (toMs(s.ts) <= t0Ms) gecmis += 1;
    else tahmin += 1;
  }
  return {
    saatlik: kesit,
    gecmisSaat: gecmis,
    tahminSaat: tahmin,
    nominalSaat: UFUK_ILERI_SAAT[ufuk],
  };
}

export type GunToplam = {
  etiket: string; // "20 Ağu"
  /** Paket 7 (T-02): sunucu günün gündüz verisi olmadığını söylüyorsa null (0 değil) */
  p50Kwh: number | null;
  /** YH-006: günlük olası aralığın uçları (kWh) — SUNUCUDAN (`gun_kapsami[].aralik_p10_kwh` / `aralik_p90_kwh`); sunucu vermediyse null */
  p10Kwh: number | null;
  p90Kwh: number | null;
  /** hours of the slice falling on this day */
  saat: number;
  /** true when the day is clipped by the window (head context / tail horizon) */
  kismi: boolean;
  /** Paket 7 (T-02): sunucunun gün kapsamı notu (gündüz saati eksik gün); tam günde ya da sunucu vermediyse null */
  kapsamNotu: string | null;
};

/** Sunucunun gün kapsamı kaydı (api/types GunKapsami ile aynı alanlar; bu dosya saf kalsın diye yerel tip). */
export type GunKapsamiGirdi = { gun: string; kapsam: string; neden?: string | null; aciklama?: string | null; saat?: number | null; aralik_p10_kwh?: number | null; aralik_p90_kwh?: number | null };

function tzDayKey(ms: number, tz: string): string {
  return tarihBicimi("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
}

function fmtDay(ms: number, tz: string): string {
  return tarihBicimi("tr-TR", { timeZone: tz, day: "numeric", month: "short" }).format(new Date(ms));
}

/**
 * Daily energy totals derived from the SLICE (rows always match the plotted
 * window — D1 verification; D6 column population). Hourly kW × 1 h = kWh.
 * YH-006 (27.12.2026): günlük olası aralık (P10–P90) burada HESAPLANMAZ. Eskiden saatlik P10 / P90'lar toplanıyordu; bu, saatlerin tam
 * bağımlı olduğunu varsayar ve aralığı şişirir (aynı gün için Yarının riski 269,3–802,3 MWh, bu tablo 214,6–977,5 MWh gösteriyordu).
 * Aralık sunucunun tek işlevinden gelir (`kapsam[].aralik_p10_kwh` / `aralik_p90_kwh`: Yarının riski ve Paylaşım ile aynı sayı).
 * Sunucu vermediyse (eski sunucu, Mod B, ucu eksik gün) ya da pencere günü kırpıyorsa p10Kwh / p90Kwh null kalır; saatlik toplam günlük
 * aralık diye sunulmaz.
 */
/** YH-006: günlük enerji MWh yazımı — Yarının riski'ndeki «günlük enerji aralığı» ile aynı ondalık (1); 10 MWh altında 2 ondalık. */
export function mwhOndalik(kwh: number): number {
  return Math.abs(kwh) >= 10_000 ? 1 : 2;
}

export function gunlukToplamlar(
  saatlik: Saatlik[],
  tz: string,
  kapsam: GunKapsamiGirdi[] = [],
): GunToplam[] {
  // Paket 7 (T-02): `kapsam` sunucunun gün kapsamıdır (özet, portföy ve raporla aynı yardımcı). Yalnız KOŞUNUN KAPSADIĞI aralıktaki eksik
  // (neden «eksik») burada işlenir: gündüz verisi olmayan günün toplamı null olur (gece satırlarının 0'ı «0 kWh» okunmaz), hiç satırı olmayan
  // ara gün listeye eklenir (kaybolmaz), kısmi gün notuyla işaretlenir. Ufuk kırpığı (neden «ufuk») eski kuralda kalır (* ve kuyruk düşmesi).
  const eksikKapsam = new Map(kapsam.filter((k) => k.kapsam !== "tam" && k.neden === "eksik").map((k) => [k.gun, k]));
  const aralik = new Map(kapsam.map((k) => [k.gun, k]));   // YH-006: günlük olası aralık sunucudan, gün anahtarıyla
  const sayi = (v: number | null | undefined): v is number => typeof v === "number" && Number.isFinite(v);
  const rows: (GunToplam & { key: string; hepsiSifir: boolean })[] = [];
  for (const s of saatlik) {
    const ms = toMs(s.ts);
    const key = tzDayKey(ms, tz);
    let last = rows[rows.length - 1];
    if (!last || last.key !== key) {
      last = {
        key,
        etiket: fmtDay(ms, tz),
        p50Kwh: 0,
        p10Kwh: null,
        p90Kwh: null,
        saat: 0,
        kismi: false,
        kapsamNotu: null,
        hepsiSifir: true, // K1-tablo (v2.180): kuyruk gece kırpığı tespiti
      };
      rows.push(last);
    }
    (last.p50Kwh as number) += s.p50_kw;
    if (s.p50_kw > 0) last.hepsiSifir = false;
    last.saat += 1;
  }
  // Paket 7: hiç satırı olmayan ara gün (sunucu «veri yok / eksik» diyor) pencerenin içindeyse satır olarak eklenir
  if (rows.length) {
    const ilk = rows[0].key, son0 = rows[rows.length - 1].key;
    const var_ = new Set(rows.map((r) => r.key));
    for (const [gun] of eksikKapsam) {
      if (gun > ilk && gun < son0 && !var_.has(gun)) {
        rows.push({ key: gun, etiket: fmtDay(Date.parse(`${gun}T12:00:00Z`), "UTC"), p50Kwh: null, p10Kwh: null, p90Kwh: null, saat: 0, kismi: true, kapsamNotu: null, hepsiSifir: false });
      }
    }
    rows.sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
  }
  const out = rows.map(({ key, hepsiSifir, ...r }) => {
    const k = eksikKapsam.get(key);
    const veriYok = k?.kapsam === "veri_yok";
    const a = aralik.get(key);
    // Sunucunun aralığı günün KOŞUDAKİ bütün saatleri içindir. Pencere günü kırpıyorsa (satırdaki saat < koşunun o gündeki saati) P50 kısmi
    // toplamdır; yanına tam günün aralığı yazılmaz (aynı satırda iki ayrı kapsam olmaz).
    const tamDilim = r.saat === (sayi(a?.saat) ? a!.saat : 24);
    const aralikVar = !veriYok && tamDilim && sayi(a?.aralik_p10_kwh) && sayi(a?.aralik_p90_kwh);
    return {
      ...r,
      kismi: r.saat < 24,
      p50Kwh: veriYok ? null : r.p50Kwh,
      p10Kwh: aralikVar ? (a!.aralik_p10_kwh as number) : null,
      p90Kwh: aralikVar ? (a!.aralik_p90_kwh as number) : null,
      kapsamNotu: k ? (k.aciklama || (veriYok ? "tahmin yok" : "kısmi gün")) : null,
      hepsiSifir: hepsiSifir && !k,   // gündüzü eksik gün «gece kırpığı» değildir: kuyrukta olsa da düşmez
    };
  });
  // K1-tablo (v2.180): KUYRUKTAKİ kısmî gün penceredeki TÜM saatlerinde
  // p50=0 ise düşer — ufkun gece kırpığı (örn. son tahmin saati 2 Eyl
  // 04:00'te biterse '2 Eyl * → 0' satırı doğar). Satır teknik olarak
  // doğru ama '0 üretim günü' diye okunur (v2.160 K1 şikâyetinin tablo
  // yarısı). Tek saati bile >0 olan kuyruk günü KALIR; baştaki kısmî gün
  // (gerçek değerli) hiç etkilenmez. Grafikle tutarlılık: çizgi de o
  // kırpıkta sıfırda sürünüyordu, bilgi kaybı yok.
  const son = out[out.length - 1];
  if (son && son.kismi && son.hepsiSifir) out.pop();
  return out.map(({ hepsiSifir: _h, ...r }) => r);
}
