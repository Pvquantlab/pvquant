/** Üretim kıyası: planlanan (tahmin mavisi) ve ölçülen (amber: YALNIZ gerçekleşen) MWh aynı ölçekte; ölçümsüz saat payı taralı. Jeton sınıfları, hex yok. */
import { useRef } from "react";
import { sayiTr } from "../../parcalar";
import { useKapGenisligi } from "../../portfoy/grafik/ortak";
import { FEM_GRAFIK_ENB, cizimGenisligi } from "./yerlesim";   // YH-002: çizim kabın gerçek piksel genişliğinde (en çok 720 px)
import { mwh1 } from "../../../../lib/finansMetin";

export function UretimKiyas({ planlanan, gerceklesen, olculenSaat, beklenenSaat, bekleniyorSaat = 0, id }: { planlanan: number | null; gerceklesen: number | null; olculenSaat: number; beklenenSaat: number;
  /** Paket 6 (F-12): dönemin henüz tamamlanmamış saatleri — eksik değildir; taralı paya girmez, ayrı söylenir */ bekleniyorSaat?: number; id: string }) {
  const kap = useRef<HTMLElement>(null);
  const W = cizimGenisligi(useKapGenisligi(kap, 600), FEM_GRAFIK_ENB);
  const enb = Math.max(1, Math.abs(planlanan ?? 0), Math.abs(gerceklesen ?? 0));
  const SATIR = 26, H = SATIR * 2 + 6, SOL = 132, SAG = 104, GEN = W - SOL - SAG;   // SOL: satır adı sütunu; SAG: değer yazısı («1.240,5 MWh»)
  const w = (v: number | null) => v == null ? 0 : Math.max(1.5, (Math.abs(v) / enb) * GEN);
  const eksikPay = beklenenSaat > 0 ? Math.max(0, Math.min(1, (beklenenSaat - olculenSaat) / beklenenSaat)) : 0;
  const satirlar: { ad: string; v: number | null; sinif: string; tarali: boolean }[] = [
    { ad: "Planlanan program", v: planlanan, sinif: "plan", tarali: false },
    { ad: "Ölçülen üretim", v: gerceklesen, sinif: "olculen", tarali: eksikPay > 0 },
  ];
  return (
    <figure ref={kap} className="fem-uretim" aria-label="Planlanan ve ölçülen üretim">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="fem-svg">
        <title id={`${id}-bas`}>Planlanan ve ölçülen üretim, MWh, aynı ölçek</title>
        <defs><pattern id={`${id}-tarama`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" className="fem-tarama" /></pattern></defs>
        {satirlar.map((s, i) => { const y = 3 + i * SATIR; const gw = w(s.v); return (
          <g key={s.ad} className={`fem-uretim-satir ${s.sinif}`}>
            <text x={SOL - 10} y={y + 14} textAnchor="end" className="fem-svg-etiket">{s.ad}</text>
            {s.v == null ? <text x={SOL} y={y + 14} className="fem-svg-etiket soluk">Hesaplanmadı</text> : <>
              <rect x={SOL} y={y + 4} width={gw} height={12} rx={2} className="fem-uretim-cubuk" />
              {s.tarali && <rect x={SOL + gw} y={y + 4} width={Math.max(0, Math.min(GEN - gw, GEN * eksikPay))} height={12} rx={2} fill={`url(#${id}-tarama)`} className="fem-uretim-eksik" />}
              <text x={SOL + gw + (s.tarali ? Math.min(GEN - gw, GEN * eksikPay) : 0) + 8} y={y + 14} className="fem-svg-deger">{mwh1(s.v)} MWh</text></>}
          </g>); })}
      </svg>
      <figcaption className="fem-svg-aciklama">Mavi program, amber ölçülen üretim; taralı pay ölçümsüz saatler ({sayiTr(Math.max(0, beklenenSaat - olculenSaat))} / {sayiTr(beklenenSaat)} saat), sıfır sayılmaz.{bekleniyorSaat > 0 ? ` Dönemin ${sayiTr(bekleniyorSaat)} saati henüz tamamlanmadı; eksik sayılmaz.` : ""}</figcaption>
      <div className="gorsel-gizli"><table id={`${id}-tablo`}><caption>Üretim verisi</caption><tbody>{satirlar.map((s) => <tr key={s.ad}><th scope="row">{s.ad}</th><td>{s.v == null ? "Hesaplanmadı" : `${mwh1(s.v)} MWh`}</td></tr>)}<tr><th scope="row">Ölçülen saat</th><td>{sayiTr(olculenSaat)} / {sayiTr(beklenenSaat)}</td></tr>{bekleniyorSaat > 0 && <tr><th scope="row">Henüz tamamlanmayan saat</th><td>{sayiTr(bekleniyorSaat)}</td></tr>}</tbody></table></div>
    </figure>);
}
