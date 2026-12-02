/** Program seçenekleri: yalnız kıyaslanabilir seçenekler (aynı 24 saat, aynı senaryo kümesi, KGÜP sapması dâhil) tek eksende nokta + aralık;
 *  kıyaslanamayan seçenekler ayrı listede, sıralamaya girmez. Ölçek görünür; eksi = santral öder. */
import { tlTam } from "../../../../lib/finansMetin";

export type Secenek = { kod: string; etiket: string; beklenen_tl: number | null; p10: number | null; p90: number | null; not: string; referans?: boolean };
export function ProgramSecenekleri({ secenekler, id }: { secenekler: Secenek[]; id: string }) {
  const dolu = secenekler.filter((s) => s.beklenen_tl != null);
  const vals = dolu.flatMap((s) => [s.beklenen_tl!, s.p10 ?? s.beklenen_tl!, s.p90 ?? s.beklenen_tl!]);
  if (dolu.length === 0) return <p className="fem-bos-not">Kıyaslanabilir program seçeneği yok.</p>;
  const enk = Math.min(0, ...vals), enb = Math.max(0, ...vals); const span = Math.max(1, enb - enk);
  const SOL = 200, W = 600, GEN = W - SOL - 16, SATIR = 30, H = SATIR * dolu.length + 20; const x = (v: number) => SOL + ((v - enk) / span) * GEN;
  return (
    <figure className="fem-secenek" aria-label="Program seçeneklerinin beklenen maliyeti">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="fem-svg">
        <title id={`${id}-bas`}>Program seçenekleri: beklenen maliyet (nokta) ve senaryo aralığı (çizgi), TL</title>
        <line x1={x(0)} x2={x(0)} y1={4} y2={H - 16} className="fem-eksen sifir" />
        {dolu.map((s, i) => { const y = 14 + i * SATIR; return (
          <g key={s.kod} className={`fem-secenek-satir${s.referans ? " referans" : ""}`}>
            <text x={SOL - 10} y={y + 4} textAnchor="end" className="fem-svg-etiket">{s.etiket}</text>
            {s.p10 != null && s.p90 != null && <line x1={x(s.p10)} x2={x(s.p90)} y1={y} y2={y} className="fem-secenek-aralik" />}
            <circle cx={x(s.beklenen_tl!)} cy={y} r={5} className="fem-secenek-nokta" />
            <text x={x(s.beklenen_tl!) + 9} y={y + 4} className="fem-svg-deger">{tlTam(s.beklenen_tl)}</text>
          </g>); })}
        <text x={x(enk)} y={H - 2} className="fem-svg-etiket soluk">{tlTam(enk)}</text><text x={x(enb)} y={H - 2} textAnchor="end" className="fem-svg-etiket soluk">{tlTam(enb)} TL</text>
      </svg>
      <div className="gorsel-gizli"><table id={`${id}-tablo`}><caption>Seçenek verisi</caption><thead><tr><th>Program</th><th>Beklenen (TL)</th><th>Aralık (TL)</th></tr></thead>
        <tbody>{dolu.map((s) => <tr key={s.kod}><td>{s.etiket}</td><td>{tlTam(s.beklenen_tl)}</td><td>{s.p10 != null ? `${tlTam(s.p10)} … ${tlTam(s.p90)}` : "—"}</td></tr>)}</tbody></table></div>
    </figure>);
}
