/** Durum etiketi (rapor dili): dikdörtgen, 2 px köşe, 12 px yarı kalın. Ton yalnız anlam taşır: «ok» sağlıklı/tamam, «uyari» dikkat,
 *  «kritik» hizmeti durduran sorun (sakin ton: açık zemin + kırmızı mürekkep + 1 px çerçeve; dolu kırmızı değil), «notr» ya da tonsuz nötr dolgu.
 *  Etiket içine cümle yazılmaz; uzun metin gerekiyorsa `sar` ile satır kırılır. Stil: ui.css (.ui-rozet). */
import type { HTMLAttributes } from "react";
import { sinif } from "./sinif";

export type RozetTonu = "ok" | "uyari" | "kritik" | "notr";

export function Rozet({ ton, sar, className, ...kalan }: { ton?: RozetTonu; sar?: boolean } & HTMLAttributes<HTMLSpanElement>) {
  return <span className={sinif("ui-rozet", ton, sar && "sar", className)} {...kalan} />;
}

/** Çerçeveli küçük çip: sayım ya da ikincil nitelik («3 / 5», «etkin»). `ton="ok"` tamamlanmış durumu gösterir. */
export function Cip({ ton, className, ...kalan }: { ton?: "ok" } & HTMLAttributes<HTMLSpanElement>) {
  return <span className={sinif("ui-cip", ton, className)} {...kalan} />;
}
