/** Aralık çizgisi: finansal senaryo aralığı (temkinli p10 … iyimser p90), ortanca çentiği, beklenen nokta. Maliyet jetonu; üretim bandıyla karıştırılmaz. */
import { tlTam } from "../../../../lib/finansMetin";

export function AralikCizgisi({ p10, p50, p90, beklenen, id }: { p10: number | null; p50: number | null; p90: number | null; beklenen: number | null; id: string }) {
  const vals = [p10, p50, p90, beklenen].filter((v): v is number => v != null && Number.isFinite(v));
  if (vals.length < 2) return <p className="fem-bos-not">Aralık çizilmedi: senaryo kantilleri yok.</p>;
  const enk = Math.min(0, ...vals), enb = Math.max(0, ...vals); const span = Math.max(1, enb - enk);
  const W = 600, H = 44, SOL = 12, GEN = W - 24; const x = (v: number) => SOL + ((v - enk) / span) * GEN;
  return (
    <figure className="fem-aralik" aria-label="Beklenen maliyet aralığı">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="fem-svg">
        <title id={`${id}-bas`}>Yarın beklenen maliyet: senaryo aralığı ve beklenen değer</title>
        <line x1={SOL} x2={W - 12} y1={18} y2={18} className="fem-eksen" />
        {p10 != null && p90 != null && <rect x={Math.min(x(p10), x(p90))} y={10} width={Math.max(2, Math.abs(x(p90) - x(p10)))} height={16} rx={3} className="fem-aralik-bant" />}
        {p50 != null && <line x1={x(p50)} x2={x(p50)} y1={6} y2={30} className="fem-aralik-ortanca" />}
        {beklenen != null && <circle cx={x(beklenen)} cy={18} r={5} className="fem-aralik-nokta" />}
        <line x1={x(0)} x2={x(0)} y1={8} y2={28} className="fem-eksen sifir" />
        {p10 != null && <text x={x(p10)} y={H - 2} textAnchor="middle" className="fem-svg-etiket">temkinli {tlTam(p10)}</text>}
        {p90 != null && <text x={x(p90)} y={H - 2} textAnchor="middle" className="fem-svg-etiket">iyimser {tlTam(p90)}</text>}
      </svg>
      <figcaption className="fem-svg-aciklama">Bant: senaryoların %10–%90 aralığı (TL); çentik ortanca; nokta beklenen (ortalama) değer. Eksi tutar santralin ödediğidir. Üretim tahmin aralığı değildir.</figcaption>
      <div className="gorsel-gizli"><table id={`${id}-tablo`}><caption>Aralık verisi</caption><tbody><tr><th scope="row">Temkinli (%10)</th><td>{tlTam(p10)} TL</td></tr><tr><th scope="row">Ortanca</th><td>{tlTam(p50)} TL</td></tr><tr><th scope="row">İyimser (%90)</th><td>{tlTam(p90)} TL</td></tr><tr><th scope="row">Beklenen</th><td>{tlTam(beklenen)} TL</td></tr></tbody></table></div>
    </figure>);
}
