/** Program senaryoları: her seçenek bir satır (aria-pressed düğme) — beklenen maliyet noktası + senaryoların %10–90 bandı ortak eksende; değerler satırda metin olarak
 *  (mini SVG dekoratif, aria-hidden). Değer tablosu altta. İşaret: API maliyeti eksi verir (santral öder); burada mutlak değer «maliyet» olarak yazılır. */
import type { PortfoySenaryo } from "../../../../api/types";
import { tlTam } from "../../../../lib/portfoyMetin";
import { sayiTr } from "../../parcalar";
import { Lejant } from "../ortak";
import { VeriTablosu } from "./ortak";

export function SenaryoNoktalari({ senaryolar, secili, onSec, enDusuk, id }: { senaryolar: PortfoySenaryo[]; secili: string; onSec: (kod: string) => void; enDusuk: string | null; id: string }) {
  const m = (v: number) => Math.abs(v);   // maliyet büyüklüğü
  const degerler = senaryolar.flatMap((s) => [m(s.p10_tl), m(s.p90_tl), m(s.beklenen_tl)]);
  const min = Math.min(...degerler) * 0.9, max = Math.max(...degerler) * 1.05 || 1;
  const W = 400, H = 26; const x = (t: number) => (max === min ? W / 2 : ((t - min) / (max - min)) * W);
  return (
    <div className="pf-senaryolar">
      <div role="group" aria-label="Senaryo seçimi">
        {senaryolar.map((s) => { const lo = Math.min(m(s.p10_tl), m(s.p90_tl)), hi = Math.max(m(s.p10_tl), m(s.p90_tl)); return (
          <button key={s.kod} type="button" className="pf-senaryo-sira" aria-pressed={s.kod === secili} onClick={() => onSec(s.kod)}>
            <span><span className="pf-ad">{s.ad}</span><span className="pf-alt">{s.kod === enDusuk ? "en düşük beklenen maliyet" : s.kod === "taslak" ? "bugünkü taslak program" : `${sayiTr(s.santral.filter((x) => x.degisen_saat > 0).length)} santralde değişiklik`}</span></span>
            <span className="pf-grafik-yer">
              <svg viewBox={`0 0 ${W} ${H}`} aria-hidden="true" focusable="false"><line x1={0} x2={W} y1={13} y2={13} className="pf-svg-izgara" />
                <rect x={x(lo)} y={8} width={Math.max(2, x(hi) - x(lo))} height={10} rx={5} className="pf-maliyet-bant" />
                <circle cx={x(m(s.beklenen_tl))} cy={13} r={6} className={`pf-nokta${s.kod === secili ? " secili" : ""}`} /></svg>
            </span>
            <span className="pf-v">{tlTam(m(s.beklenen_tl))} TL<span className="pf-alt">{tlTam(lo)}–{tlTam(hi)}</span></span>
          </button>); })}
      </div>
      <Lejant ogeler={[{ sinif: "metin", ad: "Beklenen maliyet" }, { sinif: "maliyet", ad: "Senaryoların %10–90 aralığı" }]} />
      <VeriTablosu id={`${id}-tablo`} baslik="Senaryo maliyetleri" kolonlar={["Seçenek", "Beklenen (TL)", "%10 (TL)", "%90 (TL)", "Değişen santral"]}
        satirlar={senaryolar.map((s) => [s.ad, tlTam(m(s.beklenen_tl)), tlTam(Math.min(m(s.p10_tl), m(s.p90_tl))), tlTam(Math.max(m(s.p10_tl), m(s.p90_tl))), sayiTr(s.santral.filter((x) => x.degisen_saat > 0).length)])} />
    </div>);
}
