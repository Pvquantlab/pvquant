/** K2 Teal — okuma rayı (direktif §2.2–2.3, §4.1 OkumaRayi/SimdiSatiri/BugunSatiri, §7): masaüstünde kart üstünde sabit 2 satır —
 *  dinlenirken Şimdi satırı + Bugün satırı (ölçülerek sığan varyant), hover/odakta seçili saat/gün (P90→P10) + eylemler;
 *  dar ekranda yüzer panel (× ve «Şimdi'ye dön», dokunma hedefi ≥32 px). Ray çizimi örtmez. */
import { useLayoutEffect, useRef, type ReactNode } from "react";
import type { Icerik, Parca } from "./saf/okuma";
import type { Gen } from "./saf/sigdir";
import type { Fontlar } from "./olcum";

export function parcaGenislik(v: Parca[], gen: Gen, F: Fontlar): number {
  let w = 0;
  for (const p of v) { const font = p.hap ? F.etiket : F[p.f]; w += gen(p.t, font) + (p.hap ? 20 : p.ay ? 8 : 4); }
  return w;
}
/** Sığan ilk varyant; hiçbiri sığmazsa sonuncu (en kısa). */
export function varyantSec(vs: Parca[][], gen: Gen, F: Fontlar, W: number): Parca[] {
  for (const v of vs) if (parcaGenislik(v, gen, F) <= W) return v;
  return vs[vs.length - 1];
}
export function ParcaSatiri({ v }: { v: Parca[] }) {
  return <>{v.map((p, i) => {
    if (p.hap) return <span key={i} className="k2-hap">{p.t}</span>;
    if (p.ay) return <span key={i} className="ay">·</span>;
    const ic: ReactNode = p.b ? <b>{p.t}</b> : p.t;
    return <span key={i} className={p.cls}>{ic}{" "}</span>;
  })}</>;
}

/** Seçili saat/gün içeriği — masaüstü ray satırları. */
export function SecimSatirlari({ ic, gunluk }: { ic: Icerik; gunluk: boolean }) {
  return <>
    <div className="r-sat r1"><span className="k2-hap">{ic.baslik}</span>{!gunluk && <span className="r-birim">ortalama güç: </span>}
      {ic.degerler.map((d, i) => <span key={i}>{i > 0 && <span className="ay">·</span>}<span className={d.cls}>{d.ad} <b>{d.v}</b></span></span>)}</div>
    <div className="r-sat r2">{ic.not.map((n, i) => <span key={i}>{i > 0 && <span className="ay">·</span>}<span className={n.u ? "u" : undefined}>{n.t}</span></span>)}</div>
  </>;
}

/** Dar ekran yüzer okuma: varsayılan altta; seçili hedef alt bölgedeyse üste geçer (başlık ve ufuk seçici örtülmez). */
export function YuzerOkuma({ ic, gunluk, hedef, onSimdi, onKapat }: { ic: Icerik; gunluk: boolean; hedef: { top: number; bottom: number } | null; onSimdi: () => void; onKapat: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const ok = ref.current; if (!ok) return;
    ok.style.top = ""; ok.style.bottom = "8px";
    const h = ok.offsetHeight, vh = window.innerHeight;
    if (hedef && hedef.bottom > vh - h - 14 && hedef.top >= 8 + h + 6) { ok.style.bottom = ""; ok.style.top = "8px"; }
  }, [ic, hedef]);
  return <div ref={ref} className="k2-okuma yuzer" role="dialog" aria-label={ic.baslik} onPointerDown={(e) => e.stopPropagation()}>
    <div className="o-bas"><span>{ic.baslik}{!gunluk ? " · ortalama güç" : ""}</span><div><button type="button" onClick={onSimdi}>Şimdi'ye dön</button><button type="button" aria-label="Okumayı kapat" onClick={onKapat}>×</button></div></div>
    <div className="o-deg">
      <div className="o-k">{ic.degerler.filter((d) => d.k).map((d, i) => <span key={i} className={"o-d " + (d.cls ?? "")}>{d.ad} <b>{d.v}</b></span>)}</div>
      <div className="o-m">{ic.degerler.filter((d) => !d.k).map((d, i) => <span key={i} className={"o-d " + (d.cls ?? "")}>{d.ad} <b>{d.v}</b></span>)}
        <div className="o-not">{ic.not.map((n, i) => <span key={i}>{i > 0 ? " · " : ""}<span className={n.u ? "u" : undefined}>{n.t}</span></span>)}</div></div>
    </div>
  </div>;
}
