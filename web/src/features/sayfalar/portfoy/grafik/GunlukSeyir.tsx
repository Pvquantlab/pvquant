/** Günlük seyir: gün başına gerçekleşen üretim (amber çubuk, YALNIZ gerçekleşen) ve program (kobalt çizgi); eksik ölçüm içeren gün taralı. Saf SVG, geometri kapsayıcıdan. */
import { useRef } from "react";
import type { PortfoyGunlukSeyir } from "../../../../api/types";
import { gunKisa, isaretliMwh, mwh0, mwh1 } from "../../../../lib/portfoyMetin";
import { Lejant } from "../ortak";
import { VeriTablosu, useKapGenisligi, yuvarlakTavan } from "./ortak";

export function GunlukSeyir({ gunluk, donemAd, id }: { gunluk: PortfoyGunlukSeyir[]; donemAd: string; id: string }) {
  const ref = useRef<HTMLDivElement>(null); const W = useKapGenisligi(ref, 900);
  if (gunluk.length === 0) return <p className="pf-not">Bu dönem için günlük program ve ölçüm satırı yok.</p>;
  const dar = W < 560, H = dar ? 200 : 240, SOL = 48, SAG = 8, UST = 24, ALT = 28, G = W - SOL - SAG, Y = H - UST - ALT; const n = gunluk.length, bw = G / n;
  const tavan = yuvarlakTavan(Math.max(1, ...gunluk.map((d) => Math.max(d.gerceklesen_mwh ?? 0, d.program_mwh ?? 0))) * 1.05);
  const y = (v: number) => UST + Y - (v / tavan) * Y;
  return (
    <figure className="pf-grafik" style={{ margin: 0 }} ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="pf-svg">
        <title id={`${id}-bas`}>{donemAd} günlük program ve gerçekleşen üretim, MWh</title>
        <defs><pattern id={`${id}-tarama`} width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="5" className="pf-tarama" /></pattern></defs>
        {[0, 1, 2, 3, 4].map((k) => { const v = (tavan * k) / 4; return <g key={k}><line x1={SOL} x2={W - SAG} y1={y(v)} y2={y(v)} className="pf-svg-izgara" /><text x={SOL - 8} y={y(v) + 4} textAnchor="end" className="pf-svg-etiket">{mwh0(v)}</text></g>; })}
        <text x={0} y={12} className="pf-svg-etiket">MWh</text>
        {gunluk.map((d, i) => { const x0 = SOL + i * bw + bw * 0.18, w = Math.max(2, bw * 0.64); const g = d.gerceklesen_mwh, p = d.program_mwh; return (
          <g key={d.gun}>
            {g != null && <rect x={x0} y={y(g)} width={w} height={Math.max(0, UST + Y - y(g))} rx={2} className="pf-olculen-cubuk" />}
            {d.eksik && <rect x={x0} y={UST + Y - 10} width={w} height={10} fill={`url(#${id}-tarama)`} />}
            {p != null && <line x1={x0 - 2} x2={x0 + w + 2} y1={y(p)} y2={y(p)} className="pf-plan-cizgi" />}
            {((i % (dar ? 7 : 3) === 0 && n - 1 - i >= (dar ? 3 : 1)) || i === n - 1) && <text x={SOL + i * bw + bw / 2} y={H - 10} textAnchor="middle" className="pf-svg-etiket">{i + 1}</text>}
          </g>); })}
      </svg>
      <Lejant ogeler={[{ sinif: "plan cizgi", ad: "Program (KGÜP)" }, { sinif: "olculen", ad: "Gerçekleşen" }, { sinif: "tarali", ad: "Eksik ölçüm içeren gün" }]} />
      <VeriTablosu id={`${id}-tablo`} baslik="Günlük değerler" kolonlar={["Gün", "Program (MWh)", "Gerçekleşen (MWh)", "Sapma (MWh)", "Ölçüm"]}
        satirlar={gunluk.map((d) => [gunKisa(d.gun), mwh1(d.program_mwh), mwh1(d.gerceklesen_mwh), isaretliMwh(d.sapma_mwh, 1), d.eksik ? "eksik saat var" : "tam"])} />
    </figure>);
}
