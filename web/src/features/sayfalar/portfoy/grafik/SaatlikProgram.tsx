/** Yarın saat saat: portföy toplamı — ortanca tahmin (kobalt çizgi), %10–%90 aralığı (bant; doğrulanmadıysa yalnız kesikli çerçeve), mevcut taslak (basamak, kesikli),
 *  seçili senaryo (basamak, düz; yalnız aralık doğrulandığında). Fiyat sütunu tabloda; grafikte ikinci eksen yok. */
import { useRef } from "react";
import type { PortfoyProgramSaat } from "../../../../api/types";
import { mwh0, mwh1 } from "../../../../lib/portfoyMetin";
import { sayiTr } from "../../parcalar";
import { Lejant } from "../ortak";
import { VeriTablosu, saatEtiketi, useKapGenisligi, yuvarlakTavan } from "./ortak";

export function SaatlikProgram({ saatlik, dogru, senaryo, senaryoAd, id }: { saatlik: PortfoyProgramSaat[]; dogru: boolean; senaryo?: (number | null)[] | null; senaryoAd?: string | null; id: string }) {
  const ref = useRef<HTMLDivElement>(null); const W = useKapGenisligi(ref, 900);
  if (saatlik.length === 0) return <p className="pf-not">Yarın için saatlik tahmin yok.</p>;
  const dar = W < 560, H = dar ? 220 : 280, SOL = 44, SAG = 8, UST = 24, ALT = 28, G = W - SOL - SAG, Y = H - UST - ALT, n = saatlik.length, bw = G / n;
  const sen = senaryo && senaryo.length === n ? senaryo : null;
  const enb = Math.max(1, ...saatlik.map((s, i) => Math.max(s.p90 ?? 0, s.p50 ?? 0, s.taslak ?? 0, sen?.[i] ?? 0)));
  const tavan = yuvarlakTavan(enb * 1.05);
  const y = (v: number) => UST + Y - (v / tavan) * Y, xc = (i: number) => SOL + i * bw + bw / 2;
  const gun = saatlik.map((s, i) => ({ s, i })).filter(({ s }) => (s.p50 ?? 0) > 0 || (s.taslak ?? 0) > 0);
  const ilk = Math.max(0, (gun[0]?.i ?? 0) - 1), son = Math.min(n - 1, (gun[gun.length - 1]?.i ?? n - 1) + 1);
  const bantli = saatlik.slice(ilk, son + 1).map((s, k) => ({ s, i: ilk + k })).filter(({ s }) => s.p10 != null && s.p90 != null);
  const bant = bantli.length ? `${bantli.map(({ s, i }) => `${xc(i)},${y(s.p90!)}`).join(" ")} ${[...bantli].reverse().map(({ s, i }) => `${xc(i)},${y(Math.max(0, s.p10!))}`).join(" ")}` : "";
  const cizgi = saatlik.map((s, i) => (s.p50 == null ? null : `${xc(i)},${y(s.p50)}`)).filter(Boolean).join(" ");
  const basamak = (deger: (i: number) => number | null | undefined) => { let d = ""; let acik = false; saatlik.forEach((_, i) => { const v = deger(i); const x0 = SOL + i * bw, x1 = x0 + bw; if (v == null) { acik = false; return; } d += `${acik ? "L" : "M"}${x0},${y(v)} L${x1},${y(v)} `; acik = true; }); return d; };
  const T = (f: (s: PortfoyProgramSaat, i: number) => number | null | undefined) => { let t = 0; let var_ = false; saatlik.forEach((s, i) => { const v = f(s, i); if (v != null) { t += v; var_ = true; } }); return var_ ? t : null; };
  const kolonlar = ["Saat", "Ortanca (MWh)", dogru ? "Aralık (MWh)" : "Aralık, doğrulanmadı (MWh)", ...(sen ? ["Seçili senaryo (MWh)"] : []), "Mevcut taslak (MWh)", "Fiyat (TL/MWh)"];
  const satir = (s: PortfoyProgramSaat, i: number) => [saatEtiketi(s.saat), mwh1(s.p50), s.p10 != null && s.p90 != null ? `${mwh1(s.p10)}–${mwh1(s.p90)}` : "—", ...(sen ? [mwh1(sen[i])] : []), mwh1(s.taslak), s.ptf == null ? "—" : `${sayiTr(s.ptf, 0)}${s.ptf_tahmin ? " (tahmin)" : ""}`];
  return (
    <figure className="pf-grafik" style={{ margin: 0 }} ref={ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="pf-svg">
        <title id={`${id}-bas`}>Yarın saat saat portföy üretim tahmini, aralık ve program, MWh</title>
        {[0, 1, 2, 3, 4].map((k) => { const v = (tavan * k) / 4; return <g key={k}><line x1={SOL} x2={W - SAG} y1={y(v)} y2={y(v)} className="pf-svg-izgara" /><text x={SOL - 8} y={y(v) + 4} textAnchor="end" className="pf-svg-etiket">{mwh0(v)}</text></g>; })}
        <text x={0} y={12} className="pf-svg-etiket">MWh</text>
        {bant && <polygon points={bant} className={dogru ? "pf-plan-bant" : "pf-plan-bant-cerceve"} />}
        {cizgi && <polyline points={cizgi} fill="none" className="pf-plan-cizgi" style={{ strokeLinejoin: "round" }} />}
        <path d={basamak((i) => saatlik[i].taslak)} fill="none" className={dogru && sen ? "pf-soluk-kesik" : "pf-metin-kesik"} />
        {dogru && sen && <path d={basamak((i) => sen[i])} fill="none" className="pf-metin-cizgi" />}
        {saatlik.map((s, i) => (i % (dar ? 6 : 3) === 0 ? <text key={s.saat} x={xc(i)} y={H - 10} textAnchor="middle" className="pf-svg-etiket">{saatEtiketi(s.saat).slice(0, 2)}</text> : null))}
      </svg>
      <Lejant ogeler={[{ sinif: "plan cizgi", ad: "Ortanca tahmin" }, dogru ? { sinif: "bant", ad: "%10–%90 aralığı, bağımlılıklı" } : { sinif: "cerceve", ad: "%10–%90 aralığı, doğrulanmadı (yalnız çerçeve)" }, ...(dogru && sen ? [{ sinif: "metin cizgi", ad: senaryoAd ?? "Seçili senaryo" }] : []), { sinif: dogru && sen ? "kesik soluk" : "kesik", ad: "Mevcut taslak" }]} />
      <VeriTablosu id={`${id}-tablo`} baslik="Saatlik değerler" kolonlar={kolonlar} satirlar={gun.map(({ s, i }) => satir(s, i))}
        toplam={["Toplam", mwh1(T((s) => s.p50)), "", ...(sen ? [mwh1(T((_, i) => sen[i]))] : []), mwh1(T((s) => s.taslak)), ""]} />
    </figure>);
}
