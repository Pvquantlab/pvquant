/** K2 Teal — doğrulama şeridi (direktif §4.1, §7): geçmiş panellerin altında ölçülen − P50 artık çizgisi, P10−P50…P90−P50 bandı içinde.
 *  Varsayılan KAPALI. Ölçek: kipteki geçmiş saatlerin en büyük artığı (dışarıdan). SVG parçası; panel SVG'si içinde kullanılır. */
import { EKSI, NBSP, gucSayi, type Birim } from "./saf/bicim";
import type { Gun } from "./saf/gunModeli";
import type { Yerlesim } from "./saf/olcek";
import { bantPath, basamak, parcala } from "./saf/yollar";

export function DogrulamaSeridi({ d, X, y0, L, b, artikOlcek, ilkSutun }: { d: Gun; X: (h: number) => number; y0: number; L: Yerlesim; b: Birim; artikOlcek: number; ilkSutun: boolean }) {
  const h = L.artH, ym = y0 + Math.round(h / 2), k = (h / 2 - 2) / Math.max(1, artikOlcek);
  const Yr = (v: number) => Math.round(ym - v * k);
  const ss = d.pen.filter((s) => s.gecmis), hane = Number.isInteger(artikOlcek / b.bol) ? 0 : 1;
  return (
    <>
      <rect className="g-gece" x={0} y={y0} width={L.plotW} height={h} />
      {parcala(ss, (r) => r.p10 != null && r.p90 != null && r.p50 != null, false).map((pc, i) =>
        <path key={"ab" + i} className="a-bant" d={bantPath(pc.satir, (r) => (r.p10 as number) - (r.p50 as number), (r) => (r.p90 as number) - (r.p50 as number), X, Yr)} />)}
      <line className="a-sifir" x1={0} x2={L.plotW} y1={ym + 0.5} y2={ym + 0.5} />
      {parcala(ss, (r) => r.olculen != null && r.p50 != null, false).map((pc, i) =>
        <path key={"ac" + i} className="a-cizgi" d={basamak(pc.satir, (r) => (r.olculen as number) - (r.p50 as number), X, Yr)} />)}
      {ilkSutun && <>
        <text className="hale t-eks" x={4} y={y0 + 11}>ölçülen − P50</text>
        <text className="hale t-eks" x={L.plotW - 4} y={y0 + 11} textAnchor="end">+{gucSayi(artikOlcek, b, hane)}</text>
        <text className="hale t-eks" x={L.plotW - 4} y={y0 + h - 3} textAnchor="end">{EKSI}{gucSayi(artikOlcek, b, hane)}{NBSP}{b.guc}</text>
      </>}
    </>
  );
}
