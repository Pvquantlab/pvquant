/** A/B seçici (grafik-p0-tahmin): yeni TahminGrafigi varsayılan; geri dönüş TEK satır — GRAFIK_V2 = false ya da tarayıcıda
 *  localStorage.pvq_grafik = "eski" (karşılaştırma için). Eski bileşen onaydan sonra ayrı commit'le kaldırılır. */
import ProductionForecastChart from "../../features/sayfalar/ProductionForecastChart";
import { TahminGrafigi, type TahminGrafigiProps } from "./TahminGrafigi";

export const GRAFIK_V2 = true;

function eskiIstendi(): boolean {
  try { return localStorage.getItem("pvq_grafik") === "eski"; } catch { return false; }
}

export function TahminGrafigiSecici(p: TahminGrafigiProps) {
  if (GRAFIK_V2 && !eskiIstendi()) return <TahminGrafigi {...p} />;
  const { kunye: _k, yukleniyor: _y, hata: _h, ...eski } = p;
  return <ProductionForecastChart {...eski} />;
}
