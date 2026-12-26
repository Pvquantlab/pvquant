/** Santraller arası bağımlılık ısı haritası: tek ton kobalt, opaklık korelasyonla; köşegen soluk; değer hücrede yazılı (renk tek gösterge değil). */
import { sayiTr } from "../../parcalar";
import { VeriTablosu } from "./ortak";

export function BagimlilikHaritasi({ santraller, matris, ortRho, id }: { santraller: string[]; matris: number[][] | null; ortRho: number | null; id: string }) {
  const n = santraller.length;
  if (!matris || n < 2) return <p className="pf-not">Bağımlılık haritası için en az iki santral ve yeterli ortak gün gerekir.</p>;
  const c = 34, sol = 132, ust = 4; const W = sol + n * c + 4, H = ust + n * c + 70;
  const kisa = (a: string) => a.replace(/\s+GES$/i, "");
  const r = (i: number, j: number) => matris[i]?.[j];
  return (
    <figure className="pf-grafik" style={{ margin: 0, overflowX: "auto" }}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="pf-svg" style={{ maxWidth: W }}>
        <title id={`${id}-bas`}>Santraller arası korelasyon{ortRho != null ? `, ortalama ${sayiTr(ortRho, 2)}` : ""}</title>
        {santraller.map((a, i) => (
          <g key={a}>
            <text x={sol - 8} y={ust + i * c + c / 2 + 4} textAnchor="end" className="pf-svg-etiket" style={{ fontSize: 12 }}>{kisa(a)}</text>
            {santraller.map((b, j) => { const v = r(i, j); const op = v == null ? 0.04 : i === j ? 0.08 : Math.max(0.08, Math.min(0.9, 0.12 + 0.78 * Math.abs(v))); return (
              <g key={b}>
                <rect x={sol + j * c} y={ust + i * c} width={c - 2} height={c - 2} rx={3} className="pf-isi-hucre" style={{ opacity: op }} />
                {i !== j && <text x={sol + j * c + c / 2 - 1} y={ust + i * c + c / 2 + 4} textAnchor="middle" className={`pf-svg-deger${v != null && Math.abs(v) > 0.55 ? " ters" : ""}`} style={{ fontSize: 11.5 }}>{v == null ? "—" : sayiTr(v, 2)}</text>}
              </g>); })}
          </g>))}
        {santraller.map((b, j) => <text key={b} transform={`translate(${sol + j * c + c / 2 + 3},${ust + n * c + 6}) rotate(-50)`} textAnchor="end" className="pf-svg-etiket" style={{ fontSize: 12 }}>{kisa(b)}</text>)}
      </svg>
      <VeriTablosu id={`${id}-tablo`} baslik="Korelasyon matrisi" kolonlar={["Santral", ...santraller.map(kisa)]} satirlar={santraller.map((a, i) => [kisa(a), ...santraller.map((_, j) => (i === j ? "1,00" : r(i, j) == null ? "—" : sayiTr(r(i, j)!, 2)))])} />
    </figure>);
}
