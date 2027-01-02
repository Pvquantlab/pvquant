/** Tablo (rapor dili): yalnız yatay kural, başlık satırı dolgulu, sayılar sağa hizalı (`th.sayi`, `td.sayi`). `kart-ici` sınıfı tabloyu kart
 *  kenarına yaslar. Dar ekranda yatay kaydırma için <div className="ui-kaydir"> içine alınır. Stil: ui.css (.ui-tablo). */
import type { ReactNode, TableHTMLAttributes } from "react";
import { sinif } from "./sinif";

export function Tablo({ className, ...kalan }: TableHTMLAttributes<HTMLTableElement>) {
  return <table className={sinif("ui-tablo", className)} {...kalan} />;
}

/** Numaralı tablo başlığı: «Tablo 3.1  Başlık  ek açıklama». Numara kartın bölüm numarasını izler. */
export function TabloEtiketi({ no, ad, ek, children }: { no: string; ad: string; ek?: string; children?: ReactNode }) {
  return <div className="ui-tablo-etiket"><b>Tablo {no}</b><span>{ad}</span>{ek && <span className="ek">{ek}</span>}{children}</div>;
}
