/** Secici (ui/Secici.tsx) için saf yardımcılar: yerel select çocuklarını (<option>, <optgroup>) Acilir seçeneklerine çevirir ve
 *  onChange için select uyumlu olay nesnesi üretir. DOM'a dokunmaz, Node'da sınanır (test/panel/secici.test.ts). 26.12.2026. */
import { Children, isValidElement, type ReactNode } from "react";
import type { AcilirSecenek } from "./acilirHesap";

type OptionOzellik = { value?: string | number | readonly string[]; children?: ReactNode; disabled?: boolean; hidden?: boolean; label?: string };
type GrupOzellik = { label?: string; children?: ReactNode; disabled?: boolean };

/** Çocuk düğümün düz metni (sayı ve iç içe parçalar dâhil); etiket hücresi JSX ise yalnız metin alınır. */
export function duzMetin(c: ReactNode): string {
  if (c === null || c === undefined || typeof c === "boolean") return "";
  if (typeof c === "string" || typeof c === "number") return String(c);
  if (Array.isArray(c)) return c.map(duzMetin).join("");
  if (isValidElement(c)) return duzMetin((c.props as { children?: ReactNode }).children);
  return "";
}

/** option / optgroup ağacını düzleştirir: değer `value` (yoksa metin), etiket metin, `disabled` → pasif, `hidden` atlanır, grup adı taşınır. */
export function secenekleriTopla(cocuk: ReactNode, grup?: string, grupPasif = false): AcilirSecenek[] {
  const sonuc: AcilirSecenek[] = [];
  Children.forEach(cocuk, (c) => {
    if (!isValidElement(c)) return;
    const tip = c.type as string | { displayName?: string };
    if (tip === "optgroup") { const o = c.props as GrupOzellik; sonuc.push(...secenekleriTopla(o.children, o.label, !!o.disabled)); return; }
    if (tip === "option") {
      const o = c.props as OptionOzellik; if (o.hidden) return;
      const etiket = o.label ?? duzMetin(o.children);
      const deger = o.value === undefined ? etiket : Array.isArray(o.value) ? String(o.value[0] ?? "") : String(o.value);
      sonuc.push({ deger, etiket, pasif: grupPasif || !!o.disabled || undefined, grup });
      return;
    }
    // Fragment ya da dizi: içine in
    sonuc.push(...secenekleriTopla((c.props as { children?: ReactNode }).children, grup, grupPasif));
  });
  return sonuc;
}

/** select onChange ile aynı biçimde kullanılan olay: yalnız target.value / currentTarget.value okunur. */
export function seciciOlay(value: string, name?: string): { target: { value: string; name: string }; currentTarget: { value: string; name: string }; type: "change" } {
  const hedef = { value, name: name ?? "" };
  return { target: hedef, currentTarget: hedef, type: "change" };
}
