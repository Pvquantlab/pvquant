/** A/B seçici (grafik-p0-tahmin): yeni TahminGrafigi varsayılan; geri dönüş TEK satır — GRAFIK_V2 = false ya da tarayıcıda
 *  localStorage.pvq_grafik = "eski" (karşılaştırma için). Eski bileşen onaydan sonra ayrı commit'le kaldırılır. */
import ProductionForecastChart from "../../features/sayfalar/ProductionForecastChart";
import { TahminGrafigi, type TahminGrafigiProps } from "./TahminGrafigi";

export const GRAFIK_V2 = true;

/** Eski bileşen: localStorage.pvq_grafik = "eski" (kalıcı) ya da URL'de ?grafik=eski (sekme bazlı A/B karşılaştırma için). */
function eskiIstendi(): boolean {
  try {
    if (typeof location !== "undefined" && /[?&]grafik=eski\b/.test(location.search)) return true;
    return localStorage.getItem("pvq_grafik") === "eski";
  } catch { return false; }
}

export function TahminGrafigiSecici(p: TahminGrafigiProps) {
  if (GRAFIK_V2 && !eskiIstendi()) return <TahminGrafigi {...p} />;
  const { kunye: _k, yukleniyor: _y, hata: _h, ...eski } = p;
  return <ProductionForecastChart {...eski} />;
}
