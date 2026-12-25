/** Onay kutusu (rapor dili): yerel <input type="checkbox"> + etiketi tek <label> içinde; klavye, ekran okuyucu ve form davranışı yereldir.
 *  Açık temada tarayıcının kendi kutusu, koyu temada belirgin kenarlı çizim (ui.css). `className` ve `title` etikete, diğer her şey girdiye gider. */
import type { InputHTMLAttributes, ReactNode } from "react";
import { sinif } from "./sinif";

export function OnayKutusu({ className, title, children, ...girdi }: { className?: string; title?: string; children?: ReactNode } & Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "className" | "title" | "children">) {
  return <label className={sinif("ui-onay", className)} title={title}><input type="checkbox" {...girdi} />{children}</label>;
}
