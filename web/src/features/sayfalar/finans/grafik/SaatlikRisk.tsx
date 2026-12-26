/** Yarının saatleri: üst panel program ve tahmin aralığı (MWh, mavi/bant), alt panel beklenen ve temkinli maliyet (TL, maliyet jetonu). İki eksen ayrı, tavan 1–2–5×10ⁿ. */
import { useRef, useState } from "react";
import type { FinansRiskSaat } from "../../../../api/types";
import { sayiTr } from "../../parcalar";
import { useKapGenisligi } from "../../portfoy/grafik/ortak";
import { cizimGenisligi } from "./yerlesim";   // YH-002: çizim kabın gerçek piksel genişliğinde (tam genişlik, sabit yükseklik)
import { eksenTavani, tlIsaretli } from "../../../../lib/finansMetin";

export function SaatlikRisk({ saatlik, id }: { saatlik: FinansRiskSaat[]; id: string }) {
  const [secili, setSecili] = useState<number | null>(null);
  const kap = useRef<HTMLElement>(null);
  const W = cizimGenisligi(useKapGenisligi(kap, 720));
  if (saatlik.length === 0) return <figure ref={kap} className="fem-saatlik"><p className="fem-bos-not">Saatlik veri yok.</p></figure>;
  const H = 232, SOL = 52, SAG = 12, GEN = W - SOL - SAG; const bw = GEN / saatlik.length;
  const pMax = eksenTavani(Math.max(...saatlik.map((s) => Math.max(s.program_mwh, s.p90_mwh))));
  const cMax = eksenTavani(Math.max(...saatlik.map((s) => Math.max(Math.abs(s.beklenen_tl ?? 0), Math.abs(s.p90_tl ?? 0)))));
  const yU = (v: number) => 84 - (v / pMax) * 72; const yA = (v: number) => 202 - (v / cMax) * 84;
  const xi = (i: number) => SOL + i * bw;
  const saat = (z: string) => String(new Date(z).getHours()).padStart(2, "0");
  const bant = `${saatlik.map((s, i) => `${xi(i) + bw / 2},${yU(s.p90_mwh)}`).join(" ")} ${[...saatlik].reverse().map((s, i) => `${xi(saatlik.length - 1 - i) + bw / 2},${yU(s.p10_mwh)}`).join(" ")}`;
  const cizgi = saatlik.map((s, i) => `${xi(i) + bw / 2},${yU(s.program_mwh)}`).join(" ");
  const sec = secili != null ? saatlik[secili] : null;
  return (
    <figure ref={kap} className="fem-saatlik" aria-label="Yarının saatlik program, aralık ve maliyeti">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="fem-svg" onMouseLeave={() => setSecili(null)}>
        <title id={`${id}-bas`}>Üstte program ve tahmin aralığı (MWh), altta beklenen ve temkinli maliyet (TL)</title>
        <text x={SOL - 6} y={16} textAnchor="end" className="fem-svg-etiket">{sayiTr(pMax, pMax < 10 ? 1 : 0)}</text><text x={SOL - 6} y={86} textAnchor="end" className="fem-svg-etiket">0</text>
        <text x={SOL} y={11} className="fem-svg-etiket soluk">MWh</text>
        <line x1={SOL} x2={W - SAG} y1={84} y2={84} className="fem-eksen" /><line x1={SOL} x2={W - SAG} y1={yU(pMax / 2)} y2={yU(pMax / 2)} className="fem-svg-izgara" />
        <polygon points={bant} className="fem-plan-bant" /><polyline points={cizgi} className="fem-plan-cizgi" fill="none" />
        <text x={SOL - 6} y={122} textAnchor="end" className="fem-svg-etiket">{sayiTr(cMax, 0)}</text><text x={SOL - 6} y={204} textAnchor="end" className="fem-svg-etiket">0</text>
        <text x={SOL} y={112} className="fem-svg-etiket soluk">TL (maliyet)</text>
        <line x1={SOL} x2={W - SAG} y1={202} y2={202} className="fem-eksen" /><line x1={SOL} x2={W - SAG} y1={yA(cMax / 2)} y2={yA(cMax / 2)} className="fem-svg-izgara" />
        <g role="list" aria-label="Saat başına program ve beklenen maliyet">{saatlik.map((s, i) => { const b = Math.abs(s.beklenen_tl ?? 0), p = Math.abs(s.p90_tl ?? 0); const x = xi(i); return (
          <g key={s.zaman} className={`fem-saat${secili === i ? " secili" : ""}`} tabIndex={0} role="listitem" aria-label={`${saat(s.zaman)}:00 program ${sayiTr(s.program_mwh, 2)} MWh, aralık ${sayiTr(s.p10_mwh, 2)}–${sayiTr(s.p90_mwh, 2)}, beklenen ${tlIsaretli(s.beklenen_tl)} TL, temkinli ${tlIsaretli(s.p90_tl)} TL`}
            onMouseEnter={() => setSecili(i)} onFocus={() => setSecili(i)} onBlur={() => setSecili(null)} onClick={() => setSecili(i)}>
            <rect x={x} y={8} width={bw} height={H - 30} className="fem-saat-hedef" />
            {p > 0 && <line x1={x + bw / 2} x2={x + bw / 2} y1={yA(p)} y2={yA(b)} className="fem-maliyet-biyik" />}
            {b > 0 && <rect x={x + bw * 0.2} y={yA(b)} width={bw * 0.6} height={202 - yA(b)} rx={1.5} className="fem-maliyet-cubuk" />}
            {i % 3 === 0 && <text x={x + bw / 2} y={H - 10} textAnchor="middle" className="fem-svg-etiket">{saat(s.zaman)}</text>}
          </g>); })}</g>
      </svg>
      <p className="fem-saat-ipucu" role="status">{sec ? <><b>{saat(sec.zaman)}:00</b> program {sayiTr(sec.program_mwh, 2)} MWh (aralık {sayiTr(sec.p10_mwh, 2)}–{sayiTr(sec.p90_mwh, 2)}); beklenen {tlIsaretli(sec.beklenen_tl)} TL, temkinli {tlIsaretli(sec.p90_tl)} TL; PTF {sayiTr(sec.ptf, 0)} TL/MWh ({sec.fiyat_kaynak === "epias_gop" ? "gün öncesi" : "senaryo"})</> : "Saat ayrıntısı için çubuğa gelin ya da Tab ile seçin."}</p>
      <figcaption className="fem-svg-aciklama">Üst: mavi çizgi program, açık bant tahmin aralığı (%10–%90, MWh). Alt: sütun beklenen maliyet, ince çizgi temkinli senaryo (%90, TL). Eksenler bağımsız; saatler yerel.</figcaption>
      <div className="gorsel-gizli"><table id={`${id}-tablo`}><caption>Saatlik veri</caption><thead><tr><th>Saat</th><th>Program (MWh)</th><th>Aralık (MWh)</th><th>Beklenen (TL)</th><th>Temkinli (TL)</th></tr></thead>
        <tbody>{saatlik.map((s) => <tr key={s.zaman}><td>{saat(s.zaman)}:00</td><td>{sayiTr(s.program_mwh, 2)}</td><td>{sayiTr(s.p10_mwh, 2)}–{sayiTr(s.p90_mwh, 2)}</td><td>{tlIsaretli(s.beklenen_tl)}</td><td>{tlIsaretli(s.p90_tl)}</td></tr>)}</tbody></table></div>
    </figure>);
}
