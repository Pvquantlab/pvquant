/** Numaralı kart (rapor dili): ince çizgili yüzey, başlık satırı (numara + başlık + isteğe bağlı etiket, açıklama düğmesi ve sağ araçlar),
 *  altında gövde bölümleri (<div className="ui-govde">). `vurgulu` özet şeridinden atlanınca kısa süreli odak halkası verir. Stil: ui.css (.ui-kart). */
import type { ReactNode } from "react";
import { sinif } from "./sinif";

export function Kart({ id, no, baslik, bilgi, etiket, sag, vurgulu = false, className, children }: {
  id: string; no: number; baslik: string; bilgi?: ReactNode; etiket?: ReactNode; sag?: ReactNode; vurgulu?: boolean; className?: string; children: ReactNode }) {
  return (
    <section className={sinif("ui-kart", vurgulu && "vurgulu", className)} id={id} aria-labelledby={`${id}-baslik`}>
      <div className="ui-kart-bas"><h2 id={`${id}-baslik`}><span className="ui-no">{no}</span>{baslik}</h2>{etiket}{bilgi}{sag && <div className="ui-sag">{sag}</div>}</div>
      {children}
    </section>);
}
