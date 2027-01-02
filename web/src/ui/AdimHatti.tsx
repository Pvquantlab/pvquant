/** Adım hattı (Solargis PDF standardı, 26.12.2026): sıralı bir sürecin adımları yatay, eşit sütunlarda; her sütunda adım adı, sağında durum,
 *  altında kısa not. Sütunlar ince dikey çizgiyle ayrılır; dar ekranda alt alta iner. Sıra anlam taşıdığı için liste <ol>'dür.
 *  Stil: ui.css (.ui-hat). */
import type { ReactNode } from "react";
import { sinif } from "./sinif";

export type Adim = { kod: string; ad: ReactNode; durum?: ReactNode; not?: ReactNode };

export function AdimHatti({ adimlar, className, "aria-label": etiket }: { adimlar: readonly Adim[]; className?: string; "aria-label"?: string }) {
  return (
    <ol className={sinif("ui-hat", className)} aria-label={etiket}>
      {adimlar.map((a) => (
        <li key={a.kod} className="ui-hat-adim">
          <div className="ui-hat-ad"><span>{a.ad}</span>{a.durum}</div>
          {a.not && <div className="ui-hat-not">{a.not}</div>}
        </li>
      ))}
    </ol>
  );
}
