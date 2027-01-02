/** K2 Teal — lejant + kalibrasyon satırı (direktif §2.5, §5.2a, §5.5): yalnız GÖRÜNÜR öğeler; gözlenen kapsama çalışma anında hesaplanır
 *  («10 saatin 8'inde» gibi nominal iddia YOK); sığmazsa kısa varyant, o da sığmazsa sarar. Örnekler SVG sınıflarıyla (renk literali yok). */
import { NBSP, yuzde } from "./saf/bicim";
import type { Kapsama } from "./saf/kapsama";

export type LejantOgesi = { k: "gecmisOlcumsuz" | "p50" | "p50g" | "olc" | "bant" | "bantDis" | "bantIc" | "bos" | "art" | "p50k" | "nok" | "bantK" | "p50s" | "olcs" | "nokta" | "p50gs" | "icTek" | "sutunP50" | "sutunOlc" | "sutunKalan" | "biyik" | "gecmisP50" | "kismiOlc" | "sifir"; uzun: string; kisa: string };

const Ornek = ({ k }: { k: LejantOgesi["k"] }) => {
  switch (k) {
    case "p50": return <svg width={22} height={10}><path className="l-p50" d="M0,7H8V3H22" /></svg>;
    case "p50g": return <svg width={22} height={10}><path className="l-p50g" d="M0,7H8V3H22" /></svg>;
    case "olc": return <svg width={22} height={10}><path className="l-olc" d="M0,3H10V7H22" /></svg>;
    case "bant": return <svg width={22} height={12}><rect className="b-dis" x={0} y={0} width={22} height={12} /><rect className="b-ic" x={0} y={3} width={22} height={6} /></svg>;
    case "bantDis": return <svg width={22} height={12}><rect className="b-dis" x={0} y={0} width={22} height={12} /></svg>;
    case "bantIc": return <svg width={22} height={12}><rect className="b-dis" x={0} y={0} width={22} height={12} /><rect className="b-ic" x={0} y={0} width={22} height={12} /></svg>;
    case "bos": return <svg width={16} height={12}><rect className="g-bosluk-zemin" x={0} y={0} width={16} height={8} /><line className="g-bosluk-desen" x1={2} y1={8} x2={8} y2={0} /><line className="g-bosluk-desen" x1={8} y1={8} x2={14} y2={0} /><rect className="i-isaret" x={0} y={9} width={16} height={3} /></svg>;
    case "art": return <svg width={22} height={12}><rect className="a-bant" x={0} y={1} width={22} height={10} /><path className="a-cizgi" d="M0,8H10V4H22" /></svg>;
    case "p50k": return <svg width={18} height={10}><line className="k-p50" x1={0} x2={18} y1={5} y2={5} /></svg>;
    case "nok": return <svg width={10} height={10}><circle className="k-olc" cx={5} cy={5} r={3.5} /></svg>;
    case "p50s": return <svg width={24} height={10}><path className="l-p50 s-kilavuz" d="M1,8L8,3L16,6L23,2" /><circle className="n-p50" cx={8} cy={3} r={1.7} /><circle className="n-p50" cx={16} cy={6} r={1.7} /></svg>;
    case "p50gs": return <svg width={24} height={10}><path className="l-p50g s-kilavuz" d="M1,8L8,3L16,6L23,2" /></svg>;
    case "olcs": return <svg width={24} height={10}><path className="l-olc s-kilavuz" d="M1,3L8,7L16,4L23,8" /><circle className="n-olc" cx={8} cy={7} r={1.7} /><circle className="n-olc" cx={16} cy={4} r={1.7} /></svg>;
    case "nokta": return <svg width={12} height={10}><circle className="n-p50" cx={6} cy={5} r={2.2} /></svg>;
    case "icTek": return <svg width={22} height={12}><rect className="b-ic" x={0} y={0} width={22} height={12} /></svg>;
    case "sutunP50": return <svg width={12} height={12}><rect className="s-sutun-p50" x={1} y={0} width={10} height={12} /></svg>;
    case "sutunOlc": return <svg width={12} height={12}><rect className="s-sutun-olc" x={1} y={0} width={10} height={12} /></svg>;
    case "gecmisOlcumsuz": return <svg width={12} height={12}><defs><pattern id="k2s-go-desen-l" width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect className="s-go-zemin" width={6} height={6} /><line className="s-go-cizgi" x1={0} y1={0} x2={0} y2={6} strokeWidth={1.5} /></pattern></defs><rect className="s-gecmis-olcumsuz" x={1.5} y={0.5} width={9} height={11} /></svg>;
    case "sutunKalan": return <svg width={12} height={12}><rect className="s-sutun-kalan" x={1.5} y={0.5} width={9} height={11} /></svg>;
    case "biyik": return <svg width={12} height={12}><line className="s-biyik" x1={6.5} x2={6.5} y1={0} y2={12} /><line className="s-biyik" x1={2} x2={11} y1={0.5} y2={0.5} /><line className="s-biyik" x1={2} x2={11} y1={11.5} y2={11.5} /><line className="s-biyik-ic" x1={6.5} x2={6.5} y1={3} y2={9} /></svg>;
    case "gecmisP50": return <svg width={16} height={10}><line className="s-gecmis-p50" x1={0} x2={16} y1={5.5} y2={5.5} /></svg>;
    case "kismiOlc": return <svg width={14} height={12}><defs><pattern id="k2s-kismi-desen-l" width={6} height={6} patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect className="s-kismi-zemin" width={6} height={6} /><line className="s-kismi-cizgi" x1={0} y1={0} x2={0} y2={6} strokeWidth={1.2} /></pattern></defs><rect className="s-kismi-olc" style={{ fill: "url(#k2s-kismi-desen-l)" }} x={1.5} y={0.5} width={11} height={11} /></svg>;
    case "sifir": return <svg width={14} height={10}><line className="s-sifir" x1={1} x2={13} y1={8} y2={8} /></svg>;
    case "bantK": return <svg width={22} height={12}><rect className="b-dis" x={0} y={0} width={22} height={12} /><rect className="b-ic" x={0} y={3} width={22} height={6} /></svg>;
  }
};

export function kalibrasyonVaryantlari(K: Kapsama | null, modEtiketi: string | null, gunluk: boolean, bantDurum: { dis: boolean; ic: boolean }): string[] {
  const mod = modEtiketi ? `Mod ${modEtiketi}` : "tahmin modu bilinmiyor";
  if (gunluk) return [`${mod} · Σ saatlik bant günlük kantil değildir`, mod];
  if (!bantDurum.dis && !bantDurum.ic) return [`bu koşuda aralık yok · ${mod}`, "aralık yok"];
  const ad = bantDurum.dis && bantDurum.ic ? "nominal P10–P90 / P25–P75" : bantDurum.dis ? "nominal P10–P90 · P25–P75 yok" : "nominal P25–P75 · P10–P90 yok";
  const kap = (x: { n: number; oran: number | null }, etiket: string) => (x.n ? `${etiket} ${yuzde(x.oran)}` : `${etiket} hesaplanamadı`);
  if (!K || (K.dis.n === 0 && K.ic.n === 0)) return [`${ad} · ${mod} · bu pencerede gözlenen kapsama hesaplanamadı (geçmiş gündüz ölçümü yok)`, `${ad} · ${mod} · kapsama hesaplanamadı`, `nominal bant · ${mod}`];
  const parcalar = [bantDurum.dis ? kap(K.dis, "P10–P90") : "", bantDurum.ic ? kap(K.ic, "P25–P75") : ""].filter(Boolean).join(", ");
  const n = bantDurum.dis && bantDurum.ic && K.dis.n !== K.ic.n ? `${K.dis.n} / ${K.ic.n}` : String(bantDurum.dis ? K.dis.n : K.ic.n);
  return [`${ad} · ${mod} · bu pencerede gözlenen kapsama ${parcalar} (n${NBSP}=${NBSP}${n} gündüz saati)`,
          `nominal bant · ${mod} · bu pencerede gözlenen kapsama ${parcalar} (n${NBSP}=${NBSP}${n})`,
          `nominal bant · ${mod} · gözlenen kapsama ${parcalar} (n${NBSP}=${NBSP}${n})`];
}

export function Lejant({ ogeler, kisa, kalib, sar, onAyrinti }: { ogeler: LejantOgesi[]; kisa: boolean; kalib: string; sar: boolean; onAyrinti: () => void }) {
  return <footer className="k2-alt">
    <ul className="k2-lejant" aria-label="grafik açıklaması">
      {ogeler.map((o) => <li key={o.k}><Ornek k={o.k} /><span>{kisa ? o.kisa : o.uzun}</span></li>)}
    </ul>
    <span className={"k2-kalib" + (sar ? " sar" : "")}>{kalib} · <button type="button" onClick={onAyrinti}>ayrıntı</button></span>
  </footer>;
}
