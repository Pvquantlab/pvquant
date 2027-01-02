/** Seçici (Solargis rapor dili, 26.12.2026): yerel select öğesinin yerine geçen açılır liste. Aynı JSX ile kullanılır — çocuklar option /
 *  optgroup, onChange `e.target.value` okur — fakat tarayıcının kendi penceresi yerine Acilir'in gövdeye bağlı, klavye ve ekran okuyucu
 *  destekli menüsü çizilir (role="combobox" + listbox; ok / Home / End / Enter / boşluk / Esc; dışarı tıklama; altta yer yoksa yukarı).
 *  Stil: ui.css (.ui-acilir, .ui-menu) — kabuk ve eski ekranlarda da geçerli (kapsamsız), `girdi` gibi mevcut sınıflar korunur. */
import type { ChangeEvent, CSSProperties, ReactNode } from "react";
import { Acilir } from "./Acilir";
import { secenekleriTopla, seciciOlay } from "./seciciHesap";

export type SeciciOlay = ChangeEvent<HTMLSelectElement>;

export function Secici({ value, defaultValue, onChange, children, id, name, className, style, disabled, required, title,
  "aria-label": etiket, "aria-labelledby": etiketliyen, "aria-describedby": aciklayan, "aria-invalid": gecersiz }: {
  value?: string | number | null; defaultValue?: string | number; onChange?: (e: SeciciOlay) => void; children?: ReactNode;
  id?: string; name?: string; className?: string; style?: CSSProperties; disabled?: boolean; required?: boolean; title?: string;
  "aria-label"?: string; "aria-labelledby"?: string; "aria-describedby"?: string; "aria-invalid"?: boolean | "true" | "false" | "grammar" | "spelling" }) {
  const secenekler = secenekleriTopla(children);
  const deger = value === undefined || value === null ? (defaultValue === undefined ? (secenekler[0]?.deger ?? "") : String(defaultValue)) : String(value);
  return (
    <Acilir value={deger} secenekler={secenekler} id={id} className={className} style={style} disabled={disabled} title={title}
      hatali={gecersiz === true || gecersiz === "true"} aria-label={etiket} aria-labelledby={etiketliyen} aria-describedby={aciklayan} aria-required={required || undefined}
      onChange={(d) => onChange?.(seciciOlay(d, name) as unknown as SeciciOlay)} />
  );
}
