/** Program seçenekleri: yalnız kıyaslanabilir seçenekler (aynı 24 saat, aynı senaryo kümesi, KGÜP sapması dâhil) tek eksende nokta + aralık;
 *  kıyaslanamayan seçenekler ayrı listede, sıralamaya girmez. Ölçek görünür; eksi = santral öder.
 *  YH-002: çizim kabın gerçek piksel genişliğinde (en çok 720 px); değerler sağda ayrı sütunda (aralık çizgisiyle kesişmez); dar kapta etiket satırın üstünde. */
import { useRef } from "react";
import { tlTam } from "../../../../lib/finansMetin";
import { useKapGenisligi } from "../../portfoy/grafik/ortak";
import { FEM_GRAFIK_ENB, cizimGenisligi, secenekDuzeni } from "./yerlesim";

export type Secenek = { kod: string; etiket: string; beklenen_tl: number | null; p10: number | null; p90: number | null; not: string; referans?: boolean };
export function ProgramSecenekleri({ secenekler, id }: { secenekler: Secenek[]; id: string }) {
  const kap = useRef<HTMLElement>(null);
  const W = cizimGenisligi(useKapGenisligi(kap, 600), FEM_GRAFIK_ENB);
  const dolu = secenekler.filter((s) => s.beklenen_tl != null);
  const vals = dolu.flatMap((s) => [s.beklenen_tl!, s.p10 ?? s.beklenen_tl!, s.p90 ?? s.beklenen_tl!]);
  if (dolu.length === 0) return <figure ref={kap} className="fem-secenek"><p className="fem-bos-not">Kıyaslanabilir program seçeneği yok.</p></figure>;
  const enk = Math.min(0, ...vals), enb = Math.max(0, ...vals); const span = Math.max(1, enb - enk);
  const d = secenekDuzeni(W, dolu.map((s) => s.etiket), dolu.map((s) => tlTam(s.beklenen_tl)));
  const SOL = d.sol, GEN = d.gen, SATIR = d.satir, UST = d.dar ? 30 : 14, H = SATIR * dolu.length + 24; const x = (v: number) => SOL + ((v - enk) / span) * GEN;
  return (
    <figure ref={kap} className="fem-secenek" aria-label="Program seçeneklerinin beklenen maliyeti">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="fem-svg">
        <title id={`${id}-bas`}>Program seçenekleri: beklenen maliyet (nokta) ve senaryo aralığı (çizgi), TL</title>
        {!d.dar && <line x1={x(0)} x2={x(0)} y1={4} y2={H - 20} className="fem-eksen sifir" />}
        {dolu.map((s, i) => { const y = UST + i * SATIR; return (
          <g key={s.kod} className={`fem-secenek-satir${s.referans ? " referans" : ""}`}>
            {d.dar ? <text x={SOL} y={y - 14} className="fem-svg-etiket">{s.etiket}</text> : <text x={SOL - 10} y={y + 4} textAnchor="end" className="fem-svg-etiket">{s.etiket}</text>}
            {d.dar && <line x1={x(0)} x2={x(0)} y1={y - 7} y2={y + 7} className="fem-eksen sifir" />}
            {s.p10 != null && s.p90 != null && <line x1={x(s.p10)} x2={x(s.p90)} y1={y} y2={y} className="fem-secenek-aralik" />}
            <circle cx={x(s.beklenen_tl!)} cy={y} r={5} className="fem-secenek-nokta" />
            <text x={W - 4} y={d.dar ? y - 14 : y + 4} textAnchor="end" className="fem-svg-deger">{tlTam(s.beklenen_tl)}</text>
          </g>); })}
        <text x={x(enk)} y={H - 6} className="fem-svg-etiket soluk">{tlTam(enk)}</text><text x={x(enb)} y={H - 6} textAnchor="end" className="fem-svg-etiket soluk">{tlTam(enb)} TL</text>
      </svg>
      <div className="gorsel-gizli"><table id={`${id}-tablo`}><caption>Seçenek verisi</caption><thead><tr><th>Program</th><th>Beklenen (TL)</th><th>Aralık (TL)</th></tr></thead>
        <tbody>{dolu.map((s) => <tr key={s.kod}><td>{s.etiket}</td><td>{tlTam(s.beklenen_tl)}</td><td>{s.p10 != null ? `${tlTam(s.p10)} … ${tlTam(s.p90)}` : "—"}</td></tr>)}</tbody></table></div>
    </figure>);
}
