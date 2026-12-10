/** Aralık karşılaştırması: yarın portföy üretim aralığı üç yöntemle (bağımsız varsayım / bağımlılıklı / tam bağımlı toplam) yatay bantlar; ortanca ve taslak dikey çizgi. */
import { useRef } from "react";
import type { PortfoyProgramT } from "../../../../api/types";
import { mwh0 } from "../../../../lib/portfoyMetin";
import { VeriTablosu, useKapGenisligi } from "./ortak";

type Aralik = { p10: number | null; p90: number | null };
const SATIRLAR: { k: keyof NonNullable<PortfoyProgramT["beklenti"]>["araliklar_mwh"]; ad: string; alt: string; vurgu: boolean }[] = [
  { k: "bagimsiz", ad: "Bağımsız varsayım", alt: "santral hataları birbirinden bağımsız sayılsaydı", vurgu: false },
  { k: "bagimlilikli", ad: "PVQuant, bağımlılıklı", alt: "santraller arası korelasyonla", vurgu: true },
  { k: "naif", ad: "Tam bağımlı toplam", alt: "santral aralıkları doğrudan toplansaydı", vurgu: false },
];
export function AralikKarsilastirma({ beklenti, id }: { beklenti: NonNullable<PortfoyProgramT["beklenti"]>; id: string }) {
  const ref = useRef<HTMLDivElement>(null); const W = Math.min(640, useKapGenisligi(ref, 600));
  const p50 = beklenti.p50_mwh, taslak = beklenti.taslak_mwh; const a = beklenti.araliklar_mwh;
  const degerler = SATIRLAR.flatMap((s) => [a[s.k]?.p10, a[s.k]?.p90]).concat([p50, taslak]).filter((v): v is number => v != null && Number.isFinite(v));
  if (degerler.length < 2 || p50 == null) return <p className="pf-not">Aralık karşılaştırması için yeterli değer yok.</p>;
  const lo0 = Math.min(...degerler), hi0 = Math.max(...degerler), pad = Math.max(1, (hi0 - lo0) * 0.12); const min = lo0 - pad, max = hi0 + pad;
  const x = (v: number) => ((v - min) / (max - min)) * W;
  const RH = 62, UST = 30, ALT = 2 * RH + UST + 16;
  const ar = (r: Aralik | undefined) => (r && r.p10 != null && r.p90 != null ? `${mwh0(r.p10)}–${mwh0(r.p90)}` : "—");
  return (
    <figure className="pf-grafik" style={{ margin: 0 }} ref={ref}>
      <svg viewBox={`0 0 ${W} ${ALT + 24}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="pf-svg">
        <title id={`${id}-bas`}>Yarın portföy üretim aralığı üç yöntemle, MWh: bağımsız {ar(a.bagimsiz)}, bağımlılıklı {ar(a.bagimlilikli)}, tam bağımlı {ar(a.naif)}</title>
        {SATIRLAR.map((s, i) => { const r = a[s.k]; const y0 = i * RH + UST; const var_ = r && r.p10 != null && r.p90 != null; return (
          <g key={s.k}>
            <text x={0} y={y0 - 20} className={`pf-svg-etiket${s.vurgu ? " metin" : ""}`} style={{ fontSize: 12.5 }}>{s.ad}</text>
            <text x={0} y={y0 - 4} className="pf-svg-etiket">{var_ ? `${ar(r)} MWh` : "hesaplanmadı"}</text>
            {var_ && <rect x={x(r.p10!)} y={y0 + 2} width={Math.max(2, x(r.p90!) - x(r.p10!))} height={10} rx={5} className={s.vurgu ? "pf-aralik-vurgu" : "pf-aralik-soluk"} />}
          </g>); })}
        <line x1={x(p50)} x2={x(p50)} y1={UST} y2={ALT} className="pf-plan-ince" />
        {taslak != null && <line x1={x(taslak)} x2={x(taslak)} y1={UST} y2={ALT} className="pf-metin-kesik" style={{ strokeWidth: 1.5 }} />}
        {taslak != null && Math.abs(x(p50) - x(taslak)) < 6 ? <text x={x(p50)} y={ALT + 16} textAnchor="middle" className="pf-svg-etiket plan">ortanca = taslak {mwh0(p50)}</text>
          : <text x={x(p50)} y={ALT + 16} textAnchor={taslak != null && x(p50) < x(taslak) ? "end" : "start"} dx={taslak != null && x(p50) < x(taslak) ? -4 : 4} className="pf-svg-etiket plan">ortanca {mwh0(p50)}</text>}
        {taslak != null && Math.abs(x(p50) - x(taslak)) >= 6 && <text x={x(taslak)} y={ALT + 16} textAnchor={x(p50) < x(taslak) ? "start" : "end"} dx={x(p50) < x(taslak) ? 4 : -4} className="pf-svg-etiket metin">taslak {mwh0(taslak)}</text>}
      </svg>
      <VeriTablosu id={`${id}-tablo`} baslik="Üç yöntemle aralık" kolonlar={["Yöntem", "Alt (MWh)", "Üst (MWh)"]}
        satirlar={SATIRLAR.map((s) => [`${s.ad}, ${s.alt}`, mwh0(a[s.k]?.p10), mwh0(a[s.k]?.p90)]).concat([["Ortanca tahmin", mwh0(p50), mwh0(p50)], ["Taslak program", mwh0(taslak), mwh0(taslak)]])} />
    </figure>);
}
