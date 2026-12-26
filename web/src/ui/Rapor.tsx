/** Rapor yaprağı ve bölümü (Solargis PDF standardı, 26.12.2026). Sayfa tek beyaz yapraktır; bölümler kutu değildir: tipografik başlık
 *  (solda başlık + kısa açıklama, sağda durum etiketi), altında güçlü üst kuralla başlayan içerik, en altta kutusuz not satırı.
 *  Kaynak düzen: PDF'in bölüm başlığı + tablo + «Notes:» satırı. Stil: ui.css (.ui-yaprak, .ui-bolum, .ui-dipnot, .ui-okbag). */
import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from "react";
import { sinif } from "./sinif";

/** Tek rapor yüzeyi: içindeki `Bolum`ler ince çizgiyle ayrılır, kart içinde kart olmaz. */
export function RaporYapragi({ className, ...kalan }: HTMLAttributes<HTMLDivElement>) {
  return <div className={sinif("ui-yaprak", className)} {...kalan} />;
}

/** Rapor bölümü. `alt` kısa açıklamadır (başlığın yanında; `altSatir` ile kendi satırında); `sag` durum etiketi ya da çip;
 *  `ayak` tablonun altındaki not satırıdır (dipnot solda, oklu bağlantılar sağda). `cizgisiz` içeriğin üst kuralını kaldırır
 *  (içerik kendi kuralıyla başlıyorsa: tablo başlık satırı). */
export function Bolum({ id, baslik, alt, altSatir, sag, ayak, cizgisiz, className, children }:
  { id: string; baslik: ReactNode; alt?: ReactNode; altSatir?: boolean; sag?: ReactNode; ayak?: ReactNode; cizgisiz?: boolean; className?: string; children?: ReactNode }) {
  return (
    <section className={sinif("ui-bolum", className)} id={id} aria-labelledby={`${id}-baslik`}>
      <div className="ui-bolum-bas">
        <h2 id={`${id}-baslik`}>{baslik}</h2>
        {alt && <p className={sinif("ui-bolum-alt", altSatir && "alt-satir")}>{alt}</p>}
        {sag && <div className="ui-sag">{sag}</div>}
      </div>
      <div className={sinif("ui-bolum-govde", cizgisiz && "cizgisiz")}>{children}</div>
      {ayak && <div className="ui-bolum-ayak">{ayak}</div>}
    </section>
  );
}

/** Kutusuz not satırı (PDF «Notes:»): tablonun ya da bölümün altında, ikincil mürekkep, çerçeve ve dolgu yok. */
export function Dipnot({ className, ...kalan }: HTMLAttributes<HTMLParagraphElement>) {
  return <p className={sinif("ui-dipnot", className)} {...kalan} />;
}

/** Oklu bağlantı: başka sayfaya ya da ayrıntıya götüren ikincil eylem. Ok süs olduğu için stil tarafından eklenir. */
export function OkBaglanti({ className, ...kalan }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" className={sinif("ui-okbag", className)} {...kalan} />;
}
