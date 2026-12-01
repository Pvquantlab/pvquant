/** Grafik seçici (v2.671, 01.12): VARSAYILAN = K2S «Sürekli» (Nordic Grid, React+SVG). Geri dönüşler tek anahtarla:
 *  ?grafik=panel / localStorage.pvq_grafik="panel" → K2 gün panelleri; ?grafik=eski / "eski" → eski ECharts bileşeni (fallback, silinmez).
 *  GRAFIK_V2 = false → eski bileşen. Yön C (TahminGrafigi) yalnız tip kaynağı. */
import ProductionForecastChart from "../../features/sayfalar/ProductionForecastChart";
import type { TahminGrafigiProps } from "./TahminGrafigi";
import { K2Grafik } from "../k2/ProductionForecastChart";
import { K2SGrafik } from "../k2/SurekliGrafik";

export const GRAFIK_V2 = true;
export type GrafikKipi = "surekli" | "panel" | "eski";

/** Kip: URL ?grafik= (sekme bazlı) > localStorage pvq_grafik (kalıcı) > varsayılan «surekli». Bilinmeyen değer varsayılana düşer. */
export function grafikKipi(): GrafikKipi {
  if (!GRAFIK_V2) return "eski";
  try {
    const m = typeof location !== "undefined" ? /[?&]grafik=(surekli|panel|eski)\b/.exec(location.search) : null;
    const k = m ? m[1] : localStorage.getItem("pvq_grafik");
    return k === "panel" || k === "eski" ? k : "surekli";
  } catch { return "surekli"; }
}
export const surekliIstendi = (): boolean => grafikKipi() === "surekli";

export function TahminGrafigiSecici(p: TahminGrafigiProps) {
  const kip = grafikKipi();
  if (kip === "surekli") return <K2SGrafik {...p} />;
  if (kip === "panel") return <K2Grafik {...p} />;
  const { kunye: _k, yukleniyor: _y, hata: _h, ...eski } = p;
  return <ProductionForecastChart {...eski} />;
}
