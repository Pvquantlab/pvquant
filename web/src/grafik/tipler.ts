/** Grafik katmanı ortak tipleri (29.11.2026, grafik-p0-tahmin). Sayfa sözleşmesi ProductionForecastChart ile birebir:
 *  ts = UTC ISO (aralık BAŞI; «14:00» = 14:00–15:00 ortalama kW), null = veri yok (0 DEĞİL). */
export type TahminNoktasi = {
  ts: string;
  p10: number | null;
  p50: number;
  p90: number | null;
  /** v2.204 — iç bant; eski koşu / Mod A-B'de null (dürüst bantsızlık). */
  p25?: number | null;
  p75?: number | null;
};
export type GercekNoktasi = { ts: string; kw: number };
export type Santral = { acCapacityKw: number | null; lat: number; lon: number; timezone: string };
export type GunesCifti = { dogus: string; batis: string };
export type GrafikKipi = "hourly" | "daily";
