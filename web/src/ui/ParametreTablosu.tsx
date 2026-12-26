/** Parametre tablosu (Solargis PDF standardı, 26.12.2026; kaynak: PDF Ek I «PV configuration details»): başlıksız iki sütun, ad solda
 *  değer sabit sütunda, her satırın altında 1 px kural. Anlamca tanım listesidir (<dl>). Satıra özgü ikincil bilgi değerin ALTINDA durur.
 *  Stil: ui.css (.ui-param). */
import type { ReactNode } from "react";
import { sinif } from "./sinif";

export type Parametre = { kod: string; ad: ReactNode; deger: ReactNode; not?: ReactNode };

export function ParametreTablosu({ satirlar, className, "aria-label": etiket }: { satirlar: readonly Parametre[]; className?: string; "aria-label"?: string }) {
  return (
    <dl className={sinif("ui-param", className)} aria-label={etiket}>
      {satirlar.map((s) => (
        <div key={s.kod}>
          <dt>{s.ad}</dt>
          <dd>{s.deger}{s.not && <span className="ui-param-not">{s.not}</span>}</dd>
        </div>
      ))}
    </dl>
  );
}
