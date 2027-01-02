/** Düğme (rapor dili): 3 px köşe, 30 px yükseklik; `ana` sayfanın birincil eylemi (ekranda en çok bir tane), `kucuk` tablo ve araç
 *  satırı içi (26 px). Tür her zaman "button": form içinde yanlışlıkla gönderim yapmaz. Stil: ui.css (.ui-dugme). */
import type { ButtonHTMLAttributes } from "react";
import { sinif } from "./sinif";

export function Dugme({ ana, kucuk, className, ...kalan }: { ana?: boolean; kucuk?: boolean } & Omit<ButtonHTMLAttributes<HTMLButtonElement>, "type">) {
  return <button type="button" className={sinif("ui-dugme", kucuk && "kucuk", ana && "ana", className)} {...kalan} />;
}
