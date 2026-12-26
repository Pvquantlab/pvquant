/** Köprü çubuğu: gelirden net sonuca giden toplanır kalemler tek yatay şeritte (kümülatif). Yalnız SVG + jeton sınıfları (hex yok).
 *  Pozitif/negatif/sıfır/eksik/büyük tutar: eksik kalem çizilmez, altında «Hesaplanmadı»; ölçek |en büyük ara toplam|. Renk tek gösterge değil: doku + etiket + gizli tablo. */
import { useRef } from "react";
import type { FinansBilesen, FinansToplam } from "../../../../api/types";
import { useKapGenisligi } from "../../portfoy/grafik/ortak";
import { FEM_GRAFIK_ENB, cizimGenisligi } from "./yerlesim";   // YH-002: çizim kabın gerçek piksel genişliğinde (en çok 720 px)
import { KALEM_AD, tlIsaretli, tlTam } from "../../../../lib/finansMetin";

export function KopruCubugu({ bilesenler, toplam, id }: { bilesenler: FinansBilesen[]; toplam: FinansToplam; id: string }) {
  const kap = useRef<HTMLElement>(null);
  const W = cizimGenisligi(useKapGenisligi(kap, 600), FEM_GRAFIK_ENB);
  const toplanir = bilesenler.filter((b) => b.toplanir);
  const adimlar: { kod: string; ad: string; deger: number; bas: number; bit: number }[] = []; const eksik: FinansBilesen[] = [];
  let kum = 0;
  for (const b of toplanir) { if (b.tutar_tl == null) { eksik.push(b); continue; } adimlar.push({ kod: b.kod, ad: KALEM_AD[b.kod] ?? b.ad, deger: b.tutar_tl, bas: kum, bit: kum + b.tutar_tl }); kum += b.tutar_tl; }
  const net = toplam.tutar_tl;
  const enb = Math.max(1, ...adimlar.flatMap((a) => [Math.abs(a.bas), Math.abs(a.bit)]), Math.abs(net ?? 0));
  const H = 58, SOL = 8, GEN = W - 16; const sifir = SOL + GEN / 2;
  const x = (v: number) => sifir + (v / enb) * (GEN / 2);
  if (adimlar.length === 0) return <figure ref={kap} className="fem-kopru"><p className="fem-bos-not">Köprü çizilmedi: toplanır kalemlerin tutarı yok.</p></figure>;
  return (
    <figure ref={kap} className="fem-kopru" aria-label="Gelirden net sonuca köprü">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="fem-svg">
        <title id={`${id}-bas`}>Gelirden net sonuca köprü, TL</title>
        <defs><pattern id={`${id}-tarama`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" className="fem-tarama" /></pattern></defs>
        <line x1={sifir} x2={sifir} y1={6} y2={H - 14} className="fem-eksen" />
        {adimlar.map((a, i) => { const x1 = Math.min(x(a.bas), x(a.bit)); const w = Math.max(2, Math.abs(x(a.bit) - x(a.bas))); const y = 10;
          return (<g key={a.kod} className={`fem-kopru-adim ${a.deger > 0 ? "artis" : a.deger < 0 ? "azalis" : "sifir"}`}>
            <rect x={x1} y={y} width={w} height={20} rx={2} />
            {a.deger < 0 && <rect x={x1} y={y} width={w} height={20} rx={2} fill={`url(#${id}-tarama)`} />}
            {i > 0 && <line x1={x(a.bas)} x2={x(a.bas)} y1={y - 3} y2={y + 23} className="fem-kopru-bag" />}
          </g>); })}
        {net != null && <g className="fem-kopru-net"><line x1={x(net)} x2={x(net)} y1={4} y2={H - 10} /><text x={x(net) + (x(net) > W / 2 ? -5 : 5)} y={H - 4} textAnchor={x(net) > W / 2 ? "end" : "start"} className="fem-svg-etiket">net {tlTam(net)} TL</text></g>}
        {adimlar[0] && <text x={x(0) + (adimlar[0].deger >= 0 ? 4 : -4)} y={H - 4} textAnchor={adimlar[0].deger >= 0 ? "start" : "end"} className="fem-svg-etiket soluk">0</text>}
      </svg>
      <ol className="fem-kopru-lejant">
        {adimlar.map((a) => <li key={a.kod}><span className={`fem-kopru-ornek ${a.deger > 0 ? "artis" : a.deger < 0 ? "azalis" : "sifir"}`} aria-hidden="true" />{a.ad} <b>{tlIsaretli(a.deger)} TL</b></li>)}
        {eksik.map((b) => <li key={b.kod} className="eksik">{KALEM_AD[b.kod] ?? b.ad} <b>Hesaplanmadı</b></li>)}
      </ol>
      <div className="gorsel-gizli"><table id={`${id}-tablo`}><caption>Köprü verisi</caption><thead><tr><th>Kalem</th><th>Tutar (TL)</th><th>Ara toplam (TL)</th></tr></thead>
        <tbody>{adimlar.map((a) => <tr key={a.kod}><td>{a.ad}</td><td>{tlIsaretli(a.deger)}</td><td>{tlIsaretli(a.bit)}</td></tr>)}{eksik.map((b) => <tr key={b.kod}><td>{b.ad}</td><td>Hesaplanmadı</td><td>—</td></tr>)}<tr><td>Net</td><td>{tlIsaretli(net)}</td><td>—</td></tr></tbody></table></div>
    </figure>);
}
