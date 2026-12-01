/** A/B seçici (grafik-p0-tahmin): yeni TahminGrafigi varsayılan; geri dönüş TEK satır — GRAFIK_V2 = false ya da tarayıcıda
 *  localStorage.pvq_grafik = "eski" (karşılaştırma için). Eski bileşen onaydan sonra ayrı commit'le kaldırılır. */
import ProductionForecastChart from "../../features/sayfalar/ProductionForecastChart";
import type { TahminGrafigiProps } from "./TahminGrafigi";
import { K2Grafik } from "../k2/ProductionForecastChart";
import { K2SGrafik } from "../k2/SurekliGrafik";   // 01.12 görsel düzeltme PROTOTİPİ: yalnız ?grafik=surekli / localStorage pvq_grafik=surekli ile   // 01.12 K2 Teal (React + SVG): GRAFIK_V2 dalı; Yön C (TahminGrafigi) ve eski bileşen onaydan sonra ayrı committe kaldırılır

export const GRAFIK_V2 = true;

/** Eski bileşen: localStorage.pvq_grafik = "eski" (kalıcı) ya da URL'de ?grafik=eski (sekme bazlı A/B karşılaştırma için). */
export function surekliIstendi(): boolean {
  try {
    if (typeof location !== "undefined" && /[?&]grafik=surekli\b/.test(location.search)) return true;
    return localStorage.getItem("pvq_grafik") === "surekli";
  } catch { return false; }
}
function eskiIstendi(): boolean {
  try {
    if (typeof location !== "undefined" && /[?&]grafik=eski\b/.test(location.search)) return true;
    return localStorage.getItem("pvq_grafik") === "eski";
  } catch { return false; }
}

export function TahminGrafigiSecici(p: TahminGrafigiProps) {
  if (GRAFIK_V2 && surekliIstendi()) return <K2SGrafik {...p} />;
  if (GRAFIK_V2 && !eskiIstendi()) return <K2Grafik {...p} />;
  const { kunye: _k, yukleniyor: _y, hata: _h, ...eski } = p;
  return <ProductionForecastChart {...eski} />;
}
