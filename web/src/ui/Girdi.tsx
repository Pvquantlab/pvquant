/** Metin girdisi ve etiketli alan (rapor dili). Girdi 32 px, kontrol sınırı --kenar-kontrol (≥ 3 : 1); `hatali` yalnız doğrulama hatasında.
 *  Alan, etiket metnini ve içindeki kontrolü tek <label> altında toplar: etikete tıklamak kontrole odaklanır. Stil: ui.css (.ui-girdi, .ui-alan). */
import type { InputHTMLAttributes, LabelHTMLAttributes } from "react";
import { sinif } from "./sinif";

export function Girdi({ hatali, className, ...kalan }: { hatali?: boolean } & InputHTMLAttributes<HTMLInputElement>) {
  return <input className={sinif("ui-girdi", hatali && "hatali", className)} {...kalan} />;
}

export function Alan({ className, ...kalan }: LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={sinif("ui-alan", className)} {...kalan} />;
}
