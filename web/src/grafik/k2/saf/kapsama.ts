/** K2 Teal — gözlenen kapsama (direktif §4.2 «kapsama», §5.5): geçmiş GÜNDÜZ saatlerinden ölçülen ve ilgili kantil çifti var
 *  olanlar alınır; P10–P90 ve P25–P75 oranları ile n AYRI AYRI döner. n = 0 → «hesaplanamadı». Sabit kapsama dizgisi YOK. */
import { gunduzMu, type Satir, type Veri } from "./veriHazirla";

export type Kapsama = {
  dis: { n: number; icinde: number; oran: number | null };
  ic: { n: number; icinde: number; oran: number | null };
  /** P25 = P50 olan gündüz saati (iç bant tek taraflı) / gündüz saati */
  tekTaraf: number; gunduzN: number;
};

export function kapsamaHesapla(v: Veri, satirlar: Satir[] = v.satir): Kapsama {
  const gecGunduz = satirlar.filter((s) => s.gecmis && s.olculen != null && gunduzMu(v, s));
  const d = gecGunduz.filter((s) => s.p10 != null && s.p90 != null);
  const i = gecGunduz.filter((s) => s.p25 != null && s.p75 != null);
  const dIc = d.filter((s) => (s.p10 as number) <= (s.olculen as number) && (s.olculen as number) <= (s.p90 as number)).length;
  const iIc = i.filter((s) => (s.p25 as number) <= (s.olculen as number) && (s.olculen as number) <= (s.p75 as number)).length;
  const gunduz = satirlar.filter((s) => gunduzMu(v, s));
  return {
    dis: { n: d.length, icinde: dIc, oran: d.length ? dIc / d.length : null },
    ic: { n: i.length, icinde: iIc, oran: i.length ? iIc / i.length : null },
    tekTaraf: gunduz.filter((s) => s.p25 != null && s.p50 != null && s.p25 === s.p50).length, gunduzN: gunduz.length,
  };
}
