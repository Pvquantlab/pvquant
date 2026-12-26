/** K2S — 15 gün günlük enerji SÜTUN grafiği (01.12 tur 5): aynı mavi kimlik, renk dışı ayrım. Gün başına bir sütun:
 *  geçmiş gün = ölçülen enerji (kızıl, düz) + o gün için yayımlanmış Σ saatlik P50 gri çizgi; bugün = ölçülen şimdiye kadar (kızıl) üstüne
 *  kalan Σ P50 (açık dolgu + kobalt çerçeve); gelecek = Σ saatlik P50 (mavi, düz). Kısmi gün kesikli çerçeve + «*»; veri yok = metin. Varsayılan çizimde
 *  Σ saatlik kantil bıyığı YOK (gerçek günlük kantil değil; tablo/okumada «üst sınır yaklaşımı» notuyla). Değerler sütun üstüne basılmaz.
 *  Eksen başlığı «Günlük enerji (Σ saatlik P50), MWh»; sınır artefaktı günler (yalnız gece kırpığı) çizilmez. Renk yok: k2.css sınıfları. */
import { memo } from "react";
import { NBSP, adimHane, enerji, gunKisa, type Birim } from "./saf/bicim";
import type { GunlukGun } from "./saf/gunluk";
import type { Olcek } from "./saf/olcek";
import type { Gen } from "./saf/sigdir";
import type { Fontlar } from "./olcum";

export type SutunYerlesim = { W: number; plotW: number; plotH: number; padL: number; padR: number; padT: number; padB: number; dar: boolean; cw: number; bw: number };
export function sutunYerlesim(W: number, plotH: number, n: number, gen: Gen, F: Fontlar, olcek: Olcek, b: Birim, dar: boolean): SutunYerlesim {
  const son = olcek.tik[olcek.tik.length - 1], hane = adimHane(olcek.adim, b);
  const padL = Math.ceil(gen(enerji(son, b, hane), dar ? F.eksenDar : F.eksen)) + 10, padR = dar ? 10 : 24, padT = dar ? 46 : 50, padB = dar ? 34 : 40;   // üstte eksen başlığı (1. satır) + BUGÜN etiketi (2. satır)
  const plotW = Math.max(60, W - padL - padR), cw = plotW / Math.max(1, n);
  return { W, plotW, plotH, padL, padR, padT, padB, dar, cw, bw: Math.max(6, Math.min(36, Math.round(cw * 0.56))) };
}
/** Çizilecek günler: sınır artefaktı (yalnız gece kırpığı olan kısmi uç gün) dışarıda; gerçek sıfır tahmin günü (tam gün) kalır. */
export const cizilecekGunler = (G: GunlukGun[]): GunlukGun[] => G.filter((g) => !g.sinirArtefakti);

type Props = { G: GunlukGun[]; L: SutunYerlesim; olcek: Olcek; b: Birim; tz: string; gen: Gen; F: Fontlar; sec: number | null };

function GunlukSutunIc({ G, L, olcek, b, tz, gen, F, sec }: Props) {
  const Y = (v: number) => Math.round(L.padT + L.plotH - (v / olcek.tavan) * L.plotH);
  const yb = L.padT + L.plotH, xr = L.padL + L.plotW, H = yb + L.padB;
  const tikler = olcek.tik.filter((t) => t > 0), hane = adimHane(olcek.adim, b);
  const tikEtiket = tikler.filter((t) => Y(t) >= L.padT), ust = tikEtiket[tikEtiket.length - 1];   // tur 7: üst tik etiketli
  const fEks = L.dar ? F.eksenDar : F.eksen;
  const etiket = (g: GunlukGun, w: number): string[] => {
    const tam = gunKisa(g.ms, tz).split(" "), ad = tam[0], tarih = tam.slice(1).join(" ");
    if (w >= gen(tarih, fEks) + 6) return [ad, tarih];
    return w >= gen(ad, fEks) + 4 ? [ad] : [];
  };
  return (
    <svg width={L.W} height={H} viewBox={`0 0 ${L.W} ${H}`} aria-hidden="true" data-surekli="1" data-sutun="1" data-plot-h={L.plotH} data-pad-t={L.padT}>
      <defs><pattern id="k2s-kismi-desen" width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect className="s-kismi-zemin" width={6} height={6} /><line className="s-kismi-cizgi" x1={0} y1={0} x2={0} y2={6} strokeWidth={1.2} /></pattern><pattern id="k2s-gecmis-olcumsuz-desen" width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect className="s-go-zemin" width={6} height={6} /><line className="s-go-cizgi" x1={0} y1={0} x2={0} y2={6} strokeWidth={1.5} /></pattern></defs>
      <text className="t-eks" x={L.padL - 8} y={L.padT - 32} textAnchor="start">Günlük enerji (Σ saatlik P50), {b.enerji}</text>
      {tikler.map((t) => <line key={"iz" + t} className="g-izgara" x1={L.padL} x2={xr} y1={Y(t) + 0.5} y2={Y(t) + 0.5} />)}
      {sec != null && G[sec] && <rect className="imlec" x={L.padL + sec * L.cw} y={L.padT} width={L.cw} height={L.plotH} />}
      {G.map((g, i) => {
        const cx = Math.round(L.padL + (i + 0.5) * L.cw), x0 = cx - L.bw / 2;
        const el: React.ReactNode[] = [];
        if (g.gecmis) {
          if (g.olculen != null) el.push(<rect key="o" className={g.kismi || g.eksikOlcum ? "s-kismi-olc" : "s-sutun-olc"} x={x0 + 0.5} y={Y(g.olculen) + 0.5} width={L.bw - 1} height={Math.max(1, yb - Y(g.olculen) - 1)} />);
          else el.push(<text key="oy" className="t-eks" x={cx} y={yb - 6} textAnchor="middle">ölçüm yok</text>);
          if (g.p50 != null) el.push(<line key="p" className="s-gecmis-p50" x1={x0 - 3} x2={x0 + L.bw + 3} y1={Y(g.p50) + 0.5} y2={Y(g.p50) + 0.5} />);
        } else if (g.bugun) {
          const olc = g.olculenSimdiyeKadar ?? 0, kal = g.kalanP50, eks = g.eksikGecmisP50 ?? 0;   // K8.2: ölçümsüz geçmiş saatlerin P50'si ayrı (taralı), ölçülen sayılmaz
          if (olc > 0) el.push(<rect key="o" className="s-sutun-olc" x={x0} y={Y(olc)} width={L.bw} height={Math.max(1, yb - Y(olc))} />);
          if (eks > 0) el.push(<rect key="e" className="s-gecmis-olcumsuz" x={x0 + 0.5} y={Y(olc + eks) + 0.5} width={L.bw - 1} height={Math.max(1, Y(olc) - Y(olc + eks) - 1)} />);
          const taban = olc + eks;
          if (kal != null) el.push(<rect key="k" className="s-sutun-kalan" x={x0 + 0.5} y={Y(taban + kal) + 0.5} width={L.bw - 1} height={Math.max(1, Y(taban) - Y(taban + kal) - 1)} />, <line key="ku" className="s-kalan-ust" x1={x0} x2={x0 + L.bw} y1={Y(taban + kal) + 1} y2={Y(taban + kal) + 1} />);
          if (kal == null && olc === 0 && eks === 0) el.push(<text key="y" className="t-eks" x={cx} y={yb - 6} textAnchor="middle">veri yok</text>);
        } else if (g.p50 != null && g.p50 === 0 && !g.kismi) {   // gerçek sıfır tahmin günü (tam gün): tabanda kobalt tik + «0»
          el.push(<line key="s" className="s-sifir" x1={x0} x2={x0 + L.bw} y1={yb - 1} y2={yb - 1} />, <text key="st" className="t-eks f-thm" x={cx} y={yb - 6} textAnchor="middle">0</text>);
        } else if (g.p50 != null) {
          el.push(<rect key="p" className={"s-sutun-p50" + (g.kismi ? " s-kismi" : "")} x={x0} y={Y(g.p50)} width={L.bw} height={Math.max(1, yb - Y(g.p50))} />);
        } else el.push(<text key="y" className="t-eks" x={cx} y={yb - 6} textAnchor="middle">veri yok</text>);
        const et = etiket(g, L.cw - 4);
        return <g key={g.gun}>
          {g.bugun && <text className="t-bugun" x={cx} y={L.padT - 10} textAnchor="middle">BUGÜN</text>}
          {el}
          {et[0] && <text className={"t-gun-k" + (g.bugun ? " f-vurgu" : "")} x={cx} y={yb + 16} textAnchor="middle">{et[0]}{g.kismi ? " *" : ""}</text>}
          {et[1] && <text className="t-eks" x={cx} y={yb + 31} textAnchor="middle">{et[1]}</text>}
          <rect className="vurgu-hedef" data-i={i} x={L.padL + i * L.cw} y={0} width={L.cw} height={H} />
        </g>;
      })}
      <line className="g-taban" x1={L.padL} x2={xr} y1={yb + 0.5} y2={yb + 0.5} />
      {tikEtiket.map((t) => <text key={"y" + t} className="t-eks" x={L.padL - 8} y={Y(t) + 4} textAnchor="end">{enerji(t, b, hane).replace(NBSP + b.enerji, t === ust ? NBSP + b.enerji : "")}</text>)}
      <text className="t-eks" x={L.padL - 8} y={yb + 4} textAnchor="end">0</text>
    </svg>
  );
}
export const GunlukSutun = memo(GunlukSutunIc);
