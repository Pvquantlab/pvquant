/** Özet bandı (Solargis PDF standardı, 26.12.2026): sayfanın yönetici özeti. Ölçütler tek yüzeyde yan yana, aralarında ince dikey çizgi;
 *  her hücre etiket, sayı (28 px), «durum · bağlam» satırı ve dönem ya da kırılım satırı taşır. Dikkat ve kritik hücrenin tepesinde 3 px
 *  durum çizgisi vardır; renk tek başına bırakılmaz: aynı hücrede durum sözcüğü yazılır. Stil: ui.css (.ui-ozet, .ui-olcut, .ui-nokta). */
import type { HTMLAttributes, ReactNode } from "react";
import { sinif } from "./sinif";

export type DurumTonu = "ok" | "dikkat" | "kritik" | "notr";

export function OzetBandi({ className, ...kalan }: HTMLAttributes<HTMLDivElement>) {
  return <div className={sinif("ui-ozet", className)} {...kalan} />;
}

/** Tek ölçüt hücresi. `ton` yalnız «dikkat» ve «kritik» için üst çizgi çizer; `durum` ve `alt` isteğe bağlı iki satırdır. */
export function OzetOlcut({ etiket, deger, birim, ton, durum, alt, className, ...kalan }:
  { etiket: ReactNode; deger: ReactNode; birim?: ReactNode; ton?: DurumTonu; durum?: ReactNode; alt?: ReactNode } & Omit<HTMLAttributes<HTMLDivElement>, "children">) {
  return (
    <div className={sinif("ui-olcut", ton === "dikkat" || ton === "kritik" ? ton : undefined, className)} {...kalan}>
      <div className="ui-olcut-et">{etiket}</div>
      <div className="ui-olcut-dg">{deger}{birim && <small> {birim}</small>}</div>
      {durum && <div className="ui-olcut-durum">{durum}</div>}
      {alt && <div className="ui-olcut-alt">{alt}</div>}
    </div>
  );
}

/** Durum: nokta + sözcük (hap değil). Sözcük her zaman yazılır; bekleyen ya da doğrulanamayan durum (`notr`) içi boş halkadır:
 *  biçim de ayırır, renk tek başına anlam taşımaz. */
export function Durum({ ton, className, children, ...kalan }: { ton?: DurumTonu } & HTMLAttributes<HTMLSpanElement>) {
  return <span className={sinif("ui-nokta", ton, className)} {...kalan}><i aria-hidden="true" />{children}</span>;
}
