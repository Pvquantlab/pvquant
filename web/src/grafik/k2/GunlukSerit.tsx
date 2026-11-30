/** K2 Teal — 15 gün takvim şeridi (direktif §2, §5.2, §6): gün başına kutu (Σ saatlik P10–P90 dış, P25–P75 iç, Σ P50 çizgi; geçmiş günde
 *  soluk çizgi + ölçülen nokta), bugün çerçeveli; dar ekranda yatay liste. Etiket «Σ saatlik bant (üst sınır yaklaşımı)»; günlük kantil DEĞİLDİR. */
import { memo } from "react";
import { NBSP, enerji, gunKisa, type Birim } from "./saf/bicim";
import type { GunlukGun } from "./saf/gunluk";
import type { Olcek } from "./saf/olcek";
import type { Gen } from "./saf/sigdir";
import type { Fontlar } from "./olcum";

export type SeritYerlesim = { dar: boolean; cols: number; cw: number; gap: number; H: number; padT: number; plotH: number; sira: number; axisW: number; rowH: number; topH: number; W: number };

export function seritYerlesim(W: number, n: number, gen: Gen, F: Fontlar, olcek: Olcek, b: Birim): SeritYerlesim {
  const dar = W < 600, son = olcek.tik[olcek.tik.length - 1];
  if (dar) { const rowH = 26, topH = 18; return { dar, cols: 1, cw: 0, gap: 0, H: topH + rowH * n + 4, padT: 0, plotH: 0, sira: n, axisW: 0, rowH, topH, W }; }
  const gap = 4, axisW = Math.ceil(gen(`${enerji(son, b, 0)}`, F.eksen)) + 10;
  let cols = n, cw = Math.floor((W - axisW - gap * (cols - 1)) / cols);
  if (cw < 40) { cols = Math.ceil(n / 2); cw = Math.floor((W - axisW - gap * (cols - 1)) / cols); }
  const sira = Math.ceil(n / cols), padT = 38, plotH = sira > 1 ? 250 : W >= 1000 ? 400 : 320;
  return { dar, cols, cw, gap, H: padT + plotH + 24, padT, plotH, sira, axisW, rowH: 0, topH: 0, W };
}

type Props = { G: GunlukGun[]; L: SeritYerlesim; olcek: Olcek; b: Birim; tz: string; sec: number | null };

function Kutu({ g, Pf, c, bw, dikey }: { g: GunlukGun; Pf: (v: number) => number; c: number; bw: number; dikey: boolean }) {
  const R = (a: number, z: number) => { const p1 = Pf(a), p2 = Pf(z), lo = Math.min(p1, p2), len = Math.abs(p2 - p1);
    return dikey ? { x: c - bw / 2, y: lo, width: bw, height: len } : { x: lo, y: c - bw / 2, width: len, height: bw }; };
  const e = bw / 2 + 5;
  return <>
    {g.bantVar && <rect className="b-dis" {...R(g.p10 as number, g.p90 as number)} />}
    {g.icBantVar && <rect className="b-ic" {...R(g.p25 as number, g.p75 as number)} />}
    {g.p50 != null && (dikey ? <line className={g.gecmisTahmin ? "k-p50g" : "k-p50"} x1={c - e} x2={c + e} y1={Pf(g.p50)} y2={Pf(g.p50)} />
                             : <line className={g.gecmisTahmin ? "k-p50g" : "k-p50"} y1={c - e} y2={c + e} x1={Pf(g.p50)} x2={Pf(g.p50)} />)}
    {g.gecmis && g.olculen != null && (dikey ? <circle className="k-olc" cx={c} cy={Pf(g.olculen)} r={3.5} /> : <circle className="k-olc" cx={Pf(g.olculen)} cy={c} r={3.5} />)}
  </>;
}

function GunlukSeritIc({ G, L, olcek, b, tz, sec }: Props) {
  const son = olcek.tik[olcek.tik.length - 1];
  const sayi = (kwh: number | null) => (kwh == null ? "yok" : enerji(kwh, b, 0).replace(NBSP + b.enerji, ""));
  if (!L.dar) {
    const Y = (v: number) => Math.round(L.padT + L.plotH - (v / olcek.tavan) * L.plotH);
    const xr = L.cols * L.cw + (L.cols - 1) * L.gap, RW = xr + L.axisW;
    const siralar: GunlukGun[][] = []; for (let k = 0; k < G.length; k += L.cols) siralar.push(G.slice(k, k + L.cols));
    return <div className="k2-serit">
      {siralar.map((gs, si) => (
        <svg key={si} width={RW} height={L.H} viewBox={`0 0 ${RW} ${L.H}`} aria-hidden="true" data-sira={si} data-plot-h={L.plotH} style={{ marginTop: si ? 12 : 0 }}>
          {olcek.tik.map((v) => <line key={v} className={v ? "g-izgara" : "g-taban"} x1={0} x2={xr} y1={Y(v) + 0.5} y2={Y(v) + 0.5} />)}
          {gs.map((g, c) => {
            const i = si * L.cols + c, x0 = c * (L.cw + L.gap), cx = Math.round(x0 + L.cw / 2), bw = Math.round(Math.min(24, L.cw * 0.5));
            const [ad, ...tarih] = gunKisa(g.ms, tz).split(" ");
            const olc = g.gecmis && g.olculen != null, v = olc ? g.olculen : g.p50;
            return <g key={g.gun}>
              {g.bugun && <rect className="k-bugun" x={x0 + 0.5} y={0.5} width={L.cw - 1} height={L.H - 1} rx={6} />}
              {sec === i && <rect className="imlec" x={x0} y={0} width={L.cw} height={L.H} />}
              <text className={"t-guclu" + (g.bugun ? " f-vurgu" : "")} x={cx} y={15} textAnchor="middle">{g.bugun ? "Bugün" : ad}</text>
              <text x={cx} y={30} textAnchor="middle">{tarih.join(" ")}{g.kismi ? " *" : ""}</text>
              <Kutu g={g} Pf={Y} c={cx} bw={bw} dikey />
              <text className={"t-guclu " + (olc ? "f-olc" : "f-thm")} x={cx} y={L.padT + L.plotH + 17} textAnchor="middle">{(olc && g.eksikOlcum ? "≥" : "") + sayi(v)}</text>
              <rect className="vurgu-hedef" data-i={i} x={x0} y={0} width={L.cw} height={L.H} />
            </g>;
          })}
          {olcek.tik.map((v) => <text key={"y" + v} x={xr + 6} y={Y(v) + 4}>{sayi(v)}{v === son ? NBSP + b.enerji : ""}</text>)}
        </svg>))}
    </div>;
  }
  const labW = 82, valW = 46, tw = L.W - labW - valW;
  const X = (v: number) => Math.round(labW + (v / olcek.tavan) * tw);
  return <div className="k2-serit dar">
    <svg width={L.W} height={L.H} viewBox={`0 0 ${L.W} ${L.H}`} aria-hidden="true" data-liste="1">
      {olcek.tik.map((v) => <line key={v} className={v ? "g-izgara" : "g-taban"} x1={X(v) + 0.5} x2={X(v) + 0.5} y1={L.topH - 2} y2={L.H - 4} />)}
      {olcek.tik.filter((v, k) => k === 0 || v === son || k % 2 === 0).map((v) => <text key={"t" + v} className="t-eks" x={X(v)} y={11} textAnchor={v === son ? "end" : v ? "middle" : "start"}>{sayi(v)}{v === son ? NBSP + b.enerji : ""}</text>)}
      {G.map((g, i) => {
        const y0 = L.topH + i * L.rowH, cy = y0 + L.rowH / 2, olc = g.gecmis && g.olculen != null, v = olc ? g.olculen : g.p50;
        return <g key={g.gun}>
          {g.bugun && <rect className="k-bugun" x={0.5} y={y0 + 0.5} width={L.W - 1} height={L.rowH - 1} rx={5} />}
          {sec === i && <rect className="imlec" x={0} y={y0} width={L.W} height={L.rowH} />}
          <text className={"t-guclu" + (g.bugun ? " f-vurgu" : "")} x={6} y={cy + 4}>{gunKisa(g.ms, tz)}</text>
          <Kutu g={g} Pf={X} c={cy} bw={10} dikey={false} />
          <text className={"t-guclu " + (olc ? "f-olc" : "f-thm")} x={L.W - 6} y={cy + 4} textAnchor="end">{sayi(v)}</text>
          <rect className="vurgu-hedef" data-i={i} x={0} y={y0} width={L.W} height={L.rowH} />
        </g>;
      })}
    </svg>
  </div>;
}
export const GunlukSerit = memo(GunlukSeritIc);
