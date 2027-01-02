/** K2S «Sürekli» çizim (01.12 görsel düzeltme): TEK tam genişlik zaman serisi — paylaşılan zaman ve güç ekseni, gün sınırları + üst gün
 *  şeridi (gün adı · günlük metrik), astronomik gece yıkaması, kenarsız iç içe bantlar ve P50/ölçülen kılavuz çizgileri (aralık ortası),
 *  saatlik ortalama noktaları, AC, Şimdi/yayın, ölçüm boşluğu işareti, isteğe bağlı basamak görünümü ve doğrulama şeridi.
 *  Renk YOK: yalnız k2.css sınıfları. React.memo; hover yalnız imleç katmanını yeniler (secI prop). */
import { memo, useMemo } from "react";
import { NBSP, adimHane, guc, gucSayi, gunKisa, saat, type Birim } from "./saf/bicim";
import type { Gun } from "./saf/gunModeli";
import type { Olcek } from "./saf/olcek";
import type { Gen } from "./saf/sigdir";
import { basamakBant, basamakYolu, kilavuzBant, kilavuzYolu, ortaNoktalar, saatAdimi, type Xms } from "./saf/surekli";
import { disBantVar, icBantVar, parcala, type Parca } from "./saf/yollar";
import type { Satir, Veri } from "./saf/veriHazirla";
import type { Fontlar } from "./olcum";

export type SurekliYerlesim = { W: number; plotW: number; plotH: number; padL: number; padR: number; padT: number; padB: number; artGap: number; artH: number; dar: boolean; hp: number };
export function surekliYerlesim(W: number, plotH: number, nSaat: number, gen: Gen, F: Fontlar, olcek: Olcek, b: Birim, dar: boolean): SurekliYerlesim {
  const son = olcek.tik[olcek.tik.length - 1], hane = adimHane(olcek.adim, b);
  const padL = Math.ceil(gen(gucSayi(son, b, hane) + NBSP + b.guc, dar ? F.eksenDar : F.eksen)) + 10;   // sola hizalı güç ekseni
  const padR = dar ? 10 : 24, padT = dar ? 40 : 40, padB = dar ? 20 : 24, plotW = Math.max(60, W - padL - padR);   // sağda nefes payı
  return { W, plotW, plotH, padL, padR, padT, padB, artGap: 8, artH: dar ? 40 : 48, dar, hp: plotW / Math.max(1, nSaat) };
}

export type SurekliProps = {
  v: Veri; gunler: Gun[]; L: SurekliYerlesim; olcek: Olcek; b: Birim; tz: string; acKw: number | null; simdi: number; yayinMs: number | null;
  gen: Gen; F: Fontlar; basamak: boolean; dogrulama: boolean; artikOlcek: number; secI: number | null;
  /** isteğe bağlı zaman alanı (ms): Santralim «Bugün» = takvim günü; verilmezse dilimin tamamı */
  alan?: { bas: number; bit: number } | null;
};

function SurekliCizimIc(p: SurekliProps) {
  const { v, gunler, L, olcek, b, tz, acKw, simdi, yayinMs, gen, F, basamak, dogrulama, artikOlcek, secI, alan } = p;
  const ss = v.satir; const bas = alan?.bas ?? ss[0]?.t ?? simdi, bit = alan?.bit ?? ss[ss.length - 1]?.bit ?? simdi + 1;
  const X: Xms = useMemo(() => (ms) => L.padL + ((ms - bas) / (bit - bas)) * L.plotW, [L.padL, L.plotW, bas, bit]);
  const Y = useMemo(() => (val: number) => Math.round(L.padT + L.plotH - (val / olcek.tavan) * L.plotH), [L.padT, L.plotH, olcek.tavan]);
  const yb = L.padT + L.plotH;
  const artik = dogrulama && ss.some((s) => s.gecmis && s.olculen != null);
  const H = yb + (artik ? L.artGap + L.artH : 0) + L.padB;
  const fEks = L.dar ? F.eksenDar : F.eksen;
  const govde = useMemo(() => {
    const Yol = basamak ? basamakYolu : kilavuzYolu, Bant = basamak ? basamakBant : kilavuzBant;
    const ss = v.satir.filter((s) => s.t >= bas && s.bit <= bit);
    const dis = parcala(ss, disBantVar, false).map((pc) => Bant(pc, (r) => r.p10, (r) => r.p90, X, Y));
    const ic = parcala(ss, icBantVar, false).map((pc) => Bant(pc, (r) => r.p25, (r) => r.p75, X, Y));
    const p50 = parcala(ss, (r) => r.p50 != null).map((pc) => ({ gecmis: pc.gecmis, d: Yol(pc, (r) => r.p50, X, Y) }));
    const olc = parcala(ss, (r) => r.olculen != null, false).map((pc) => Yol(pc, (r) => r.olculen, X, Y));
    const noktaVar = false;   // tur 4: kalıcı nokta işareti yok — saatlik değerler hover/odakta
    const nokta = noktaVar ? parcala(ss, (r) => r.p50 != null).flatMap((pc) => ortaNoktalar(pc, (r) => r.p50, X, Y).map((n) => ({ ...n, gecmis: pc.gecmis }))) : [];
    const noktaOlc = noktaVar ? parcala(ss, (r) => r.olculen != null, false).flatMap((pc) => ortaNoktalar(pc, (r) => r.olculen, X, Y)) : [];
    // gece: batış → ertesi doğuş
    const gece: { x0: number; x1: number }[] = [];
    const gs = [...v.gunes].sort((a, c) => a.dogus - c.dogus);
    if (gs.length && gs[0].dogus > bas) gece.push({ x0: X(bas), x1: X(Math.min(gs[0].dogus, bit)) });
    for (let i = 0; i < gs.length; i++) { const s0 = Math.max(gs[i].batis, bas), s1 = Math.min(i + 1 < gs.length ? gs[i + 1].dogus : bit, bit); if (s1 > s0) gece.push({ x0: X(s0), x1: X(s1) }); }
    // gün şeridi
    let sonSag = -Infinity;
    const gunSerit = gunler.filter((d) => d.takvimBit > bas && d.takvimBas < bit).map((d) => {
      const x0 = Math.max(L.padL, X(d.takvimBas)), x1 = Math.min(L.padL + L.plotW, X(d.takvimBit)), w = x1 - x0;
      const ad = gunKisa(d.takvimBas + 12 * 3_600_000, tz), parcalar = ad.split(" "), kisaAd = parcalar[0], tarih = parcalar.slice(1).join(" ");
      const metrik = d.bugun ? "BUGÜN" : "";   // tur 3: gün başlığı sade — günlük metrikler tablo/okumada
      const cls = "t-bugun";
      // tur 7: uçtaki kısa günler de TAM etiket alır — etiket çizim alanı dışına (SVG içinde) taşabilir, komşu etiketle çakışmaz
      const adaylar = [ad, tarih, kisaAd];
      let adGoster = "", cxS = (x0 + x1) / 2;
      for (const a of adaylar) { const yarim = gen(a, F.gun) / 2, c = Math.max(yarim + 1, Math.min(L.W - yarim - 1, (x0 + x1) / 2)); if (c - yarim >= sonSag + 6) { adGoster = a; cxS = c; break; } }
      if (adGoster) sonSag = cxS + gen(adGoster, F.gun) / 2;
      const mGoster = metrik && w >= gen(metrik, F.etiket) + 8 ? metrik : "";
      return { x0, x1, cx: Math.round(cxS), ad: adGoster, metrik: mGoster, cls, sinir: d.takvimBas > bas };
    });
    // saat etiketleri
    const adim = saatAdimi(L.hp, L.dar ? 30 : 96), xEtiket: { x: number; t: string }[] = [];   // tur 3: seyrek etiket (72 sa → 12:00, 24 sa → 3 sa)
    for (const s of ss) if (adim >= 24 ? s.saat === 12 : (s.saat % adim === 0 && s.saat !== 0)) { const x = X(s.t), t = `${String(s.saat).padStart(2, "0")}:00`, yar = gen(t, fEks) / 2; const son = xEtiket[xEtiket.length - 1]; if (x - yar >= L.padL && x + yar <= L.padL + L.plotW && (!son || x - yar >= son.x + gen(son.t, fEks) / 2 + 6)) xEtiket.push({ x, t }); }   // v2.671: dar ekranda (7 g × 375 px) komşu saat etiketi çakışırsa atlanır
    return { dis, ic, p50, olc, nokta, noktaOlc, gece, gunSerit, xEtiket };
  }, [ss, basamak, X, Y, L, v.gunes, bas, bit, gunler, tz, gen, F, fEks]);
  const tikler = olcek.tik.filter((t) => t > 0 && t !== acKw), tikHane = adimHane(olcek.adim, b);
  const tikEtiket = tikler.filter((t) => Y(t) >= L.padT), ust = tikEtiket[tikEtiket.length - 1];   // tur 7: üst tik (tavan) etiketli
  const sec = secI != null ? ss[secI] : null;
  const hs = simdi >= bas && simdi < bit ? X(simdi) : null;
  const simdiMetin = `Şimdi ${saat(simdi, tz)}`, hw = Math.ceil(gen(simdiMetin, F.etiket)) + 12;
  const hx = hs == null ? 0 : Math.round(hs) + hw > L.padL + L.plotW - 2 ? Math.round(hs) - hw : Math.round(hs);
  const xy = yayinMs != null && yayinMs >= bas && yayinMs < bit ? X(yayinMs) : null;
  // AC sınırı yalnız eksenin içindeyken çizilir (saf/olcek.ts eksenTepesi: seri tepesi sınırın yarısının altındaysa eksen seriye göre ölçeklenir).
  // Eksen dışındayken çizgi ve etiket çizilmez; sınır değeri grafiğin ALTINDA not olarak yazılır (SurekliGrafik: «Şimdi» etiketiyle çakışmasın diye çizim alanında değil).
  const acCizilir = acKw != null && acKw <= olcek.tavan + 1e-9;
  const yAc = acKw != null && acCizilir ? Y(acKw) : null;
  const xr = L.padL + L.plotW;
  return (
    <svg width={L.W} height={H} viewBox={`0 0 ${L.W} ${H}`} aria-hidden="true" data-surekli="1" data-plot-h={L.plotH} data-pad-t={L.padT}>
      <defs><pattern id="k2s-bosluk-desen" width={7} height={7} patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect className="g-bosluk-zemin" width={7} height={7} /><line className="g-bosluk-desen" x1={0} y1={0} x2={0} y2={7} strokeWidth={1} /></pattern></defs>
      {tikler.map((t) => <line key={"iz" + t} className="g-izgara" x1={L.padL} x2={xr} y1={Y(t) + 0.5} y2={Y(t) + 0.5} />)}
      {govde.gunSerit.filter((g) => g.sinir).map((g, i) => <line key={"gs" + i} className="g-gun" x1={Math.round(g.x0) + 0.5} x2={Math.round(g.x0) + 0.5} y1={L.padT - 4} y2={yb} />)}
      {yAc != null && <line className="g-ac" x1={L.padL} x2={xr} y1={yAc + 0.5} y2={yAc + 0.5} />}
      {sec && <rect className="imlec" x={X(sec.t)} y={L.padT} width={Math.max(1, X(sec.bit) - X(sec.t))} height={L.plotH} />}
      {govde.dis.map((d, i) => <path key={"d" + i} className="b-dis" d={d} />)}
      {govde.ic.map((d, i) => <path key={"i" + i} className="b-ic" d={d} />)}
      {govde.p50.map((pc, i) => <path key={"p" + i} className={(pc.gecmis ? "l-p50g" : "l-p50") + " s-kilavuz"} data-seri={pc.gecmis ? "p50-gecmis" : "p50"} d={pc.d} />)}
      {govde.olc.map((d, i) => <path key={"o" + i} className="l-olc s-kilavuz" data-seri="olculen" d={d} />)}
      {govde.nokta.map((n) => <circle key={"n" + n.i} className={n.gecmis ? "n-p50g" : "n-p50"} cx={n.x} cy={n.y} r={1.6} />)}
      {govde.noktaOlc.map((n) => <circle key={"no" + n.i} className="n-olc" cx={n.x} cy={n.y} r={1.7} />)}
      {v.bosluk.map((bo, i) => { const x0 = Math.max(L.padL, X(bo.bas)), x1 = Math.min(xr, X(bo.bit)), w = x1 - x0; if (w <= 0) return null;
        const t = `ölçüm yok (${bo.n} sa)`, sigar = w >= gen(t, F.etiket) + 8;
        return <g key={"bo" + i}>
          <rect className="g-bosluk" x={x0} y={L.padT} width={w} height={L.plotH} />
          <rect className="i-isaret" x={x0 + 1} y={yb + 1} width={Math.max(1, w - 2)} height={3} />
          {sigar && <text className="t-bosluk hale" x={(x0 + x1) / 2} y={L.padT + L.plotH * 0.5} textAnchor="middle">{t}</text>}
        </g>; })}
      <line className="g-taban" x1={L.padL} x2={xr} y1={yb + 0.5} y2={yb + 0.5} />
      {v.gunes.flatMap((g) => [g.dogus, g.batis]).filter((ms) => ms >= bas && ms <= bit).map((ms, i) => <line key={"gt" + i} className="g-tik" x1={Math.round(X(ms)) + 0.5} x2={Math.round(X(ms)) + 0.5} y1={yb + 1} y2={yb + 5} />)}
      {xy != null && <line className="l-yayin" x1={Math.round(xy) + 0.5} x2={Math.round(xy) + 0.5} y1={yb - 6} y2={yb + 5} />}
      {hs != null && <>
        <line className="l-simdi" x1={Math.round(hs) + 0.5} x2={Math.round(hs) + 0.5} y1={L.padT - 2} y2={yb} />
        <rect className="hap-r simdi" x={hx + 0.5} y={L.padT - 1.5} width={hw} height={16} rx={4} />
        <text className="hap-simdi" x={hx + 6} y={L.padT + 10}>{simdiMetin}</text>
      </>}
      {sec && [["n-bant", sec.p90], ["n-bant", sec.p75], [sec.gecmis ? "n-p50g" : "n-p50", sec.p50], ["n-bant", sec.p25], ["n-bant", sec.p10], ["n-olc", sec.olculen]].map(([cls, val], i) =>
        val == null ? null : <circle key={"s" + i} className={cls as string} cx={(X(sec.t) + X(sec.bit)) / 2} cy={Y(val as number)} r={3.5} />)}
      {govde.gunSerit.map((g, i) => g.ad ? <text key={"ga" + i} className="t-gun" x={g.cx} y={14} textAnchor="middle">{g.ad}</text> : null)}
      {govde.gunSerit.map((g, i) => g.metrik ? <text key={"gm" + i} className={g.cls} x={g.cx} y={28} textAnchor="middle">{g.metrik}</text> : null)}
      {yAc != null && acKw != null && <text className="hale t-eks t-ac" x={L.padL + 6} y={yAc - 14 < L.padT ? yAc + 13 : yAc - 6}>AC sınırı {guc(acKw, b, 0)}</text>}
      {tikEtiket.map((t) => <text key={"y" + t} className="t-eks" x={L.padL - 8} y={Y(t) + 4} textAnchor="end">{gucSayi(t, b, tikHane)}{t === ust ? NBSP + b.guc : ""}</text>)}
      <text className="t-eks" x={L.padL - 8} y={yb + 4} textAnchor="end">0</text>
      {govde.xEtiket.map((e) => <text key={e.t + e.x} className="t-eks" x={e.x} y={(artik ? yb + L.artGap + L.artH : yb) + 15} textAnchor="middle">{e.t}</text>)}
      {artik && <ArtikSerit ss={ss.filter((s) => s.t >= bas && s.bit <= bit)} X={X} y0={yb + L.artGap} L={L} b={b} artikOlcek={artikOlcek} basamak={basamak} />}
    </svg>
  );
}
function ArtikSerit({ ss, X, y0, L, b, artikOlcek, basamak }: { ss: Satir[]; X: Xms; y0: number; L: SurekliYerlesim; b: Birim; artikOlcek: number; basamak: boolean }) {
  const h = L.artH, ym = y0 + Math.round(h / 2), k = (h / 2 - 2) / Math.max(1, artikOlcek), hane = adimHane(artikOlcek, b);
  const Yr = (val: number) => Math.round(ym - val * k);
  const gec = ss.filter((s) => s.gecmis);
  const Yol = basamak ? basamakYolu : kilavuzYolu, Bant = basamak ? basamakBant : kilavuzBant;
  const bantP: Parca[] = parcala(gec, (r) => r.p10 != null && r.p90 != null && r.p50 != null, false);
  return <>
    <rect className="g-gece" x={L.padL} y={y0} width={L.plotW} height={h} />
    {bantP.map((pc, i) => <path key={"ab" + i} className="a-bant" d={Bant(pc, (r) => (r.p10 as number) - (r.p50 as number), (r) => (r.p90 as number) - (r.p50 as number), X, Yr)} />)}
    <line className="a-sifir" x1={L.padL} x2={L.padL + L.plotW} y1={ym + 0.5} y2={ym + 0.5} />
    {parcala(gec, (r) => r.olculen != null && r.p50 != null, false).map((pc, i) => <path key={"ac" + i} className="a-cizgi" d={Yol(pc, (r) => (r.olculen as number) - (r.p50 as number), X, Yr)} />)}
    <text className="hale t-eks" x={L.padL + 6} y={y0 + 11}>ölçülen − P50</text>
    <text className="t-eks" x={L.padL - 8} y={y0 + 11} textAnchor="end">+{gucSayi(artikOlcek, b, hane)}</text>
    <text className="t-eks" x={L.padL - 8} y={y0 + h - 2} textAnchor="end">−{gucSayi(artikOlcek, b, hane)}</text>
  </>;
}
export const SurekliCizim = memo(SurekliCizimIc);
