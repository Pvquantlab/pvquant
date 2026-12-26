/** K2 Teal — tek gün SVG paneli (direktif §2.4, §4.1 GunPaneli, §5): bant <path> (dış/iç, kenarsız, saat saat duruma göre), basamak <path>
 *  (P50 güncel / geçmiş yayın, ölçülen), AC kesik, yatay ızgara, gece kenarı, Şimdi/yayın, işaretler, kısmi gün, doğrudan etiketler,
 *  doğrulama şeridi (isteğe bağlı), x etiketleri, imleç saat bandı. Renk YOK: yalnız CSS sınıfları. React.memo: hover yalnız ilgili paneli yeniler. */
import { memo, useMemo } from "react";
import { NBSP, adimHane, aralik, bitSaat, enerji, guc, gucSayi, gunKisa, kesirSaat, saat, type Birim } from "./saf/bicim";
import type { BugunAyrimi } from "./saf/bugunAyrimi";
import type { Gun } from "./saf/gunModeli";
import { xOlcek, yOlcek, type Olcek, type Yerlesim } from "./saf/olcek";
import { P, secVaryant, type Gen, type Parca } from "./saf/sigdir";
import { bantPath, basamak, disBantVar, icBantVar, parcala } from "./saf/yollar";
import type { Satir } from "./saf/veriHazirla";
import type { Fontlar } from "./olcum";
import { DogrulamaSeridi } from "./DogrulamaSeridi";

export type PanelProps = {
  d: Gun; L: Yerlesim; olcek: Olcek; pencere: { bas: number; bit: number };
  acKw: number | null; simdi: number; yayinMs: number | null; tz: string; b: Birim; ufukSaat: number | null;
  gen: Gen; F: Fontlar; B: BugunAyrimi | null;
  ilkSutun: boolean; kesik: boolean; etiketler: boolean; dogrulama: boolean; artikOlcek: number;
  /** dilimin son günü (yalnız o gün «ufkun sonu» der) */
  sonGun: boolean;
  /** vurgulu saat (yerel); yalnız bu panelde */
  secSaat: number | null;
};

type Seg = [number, number, number, number];

function satirVaryant(p: PanelProps): { s1: Parca[][]; s2: Parca[][] } {
  const { d, F, b, tz, B } = p;
  const gun = P(gunKisa(d.bas, tz), "t-guclu", F.etiket, 0);
  const tp = d.tepe, tepeA = tp ? aralik(tp.t, tz) : "";
  const tepeUzun = tp ? `tepe ${tepeA} ${guc(tp.p50, b, 0)}${tp.p10 != null && tp.p90 != null ? ` (P10–P90 ${gucSayi(tp.p10, b, 0)}–${guc(tp.p90, b, 0)})` : ""}` : "";
  const tepeKisa = tp ? `tepe ${tepeA} ${guc(tp.p50, b, 0)}` : "";
  if (d.bugun && B) {
    const ek = B.eksik ? "≥" : "";
    const bu = P("bugün", "t-guclu f-vurgu", F.etiket, 6);
    const ad = P("Ölçülen", "t-guclu f-olc", F.etiket, 10);
    const deg = P(ek + enerji(B.olculenKwh, b), "t-deger f-olc", F.deger, 6);
    const kap = `${saat(B.olcBas, tz)}–${saat(B.olcBit, tz)}`;
    const ar = P(`${kap} (${B.olcSaat} sa${B.eksik ? `, ${B.eksik} sa ölçüm yok` : ""})`, "f-olc", F.eksen, 6);
    const kAd = P("Kalan tahmin Σ P50", "f-thm", F.eksen, 0), kAdK = P("Kalan Σ P50", "f-thm", F.eksen, 0);
    const kDeg = P(enerji(B.kalanKwh, b), "t-ipucu f-thm", F.ipucu, 6);
    const kAr = P(`${saat(B.kalanBas, tz)}–${bitSaat(B.kalanBit, d.takvimBit, tz)} (${B.kalanSaat} sa)`, "f-thm", F.eksen, 6);
    const kArK = P(`${saat(B.kalanBas, tz)}–${bitSaat(B.kalanBit, d.takvimBit, tz)}`, "f-thm", F.eksen, 6);
    const s1 = B.gecmisSaat && B.olcSaat ? [[gun, bu, ad, deg, ar], [gun, ad, deg, ar], [gun, ad, deg, P(kap, "f-olc", F.eksen, 6)], [gun, deg, P("ölçülen", "f-olc", F.eksen)], [gun, deg]]
      : B.gecmisSaat ? [[gun, bu, P(`ölçüm yok (${B.gecmisSaat} sa)`, "f-olc", F.eksen, 10)], [gun, bu, P("ölçüm yok", "f-olc", F.eksen, 10)], [gun, bu]]   // K1 (§70 F1): geçmiş saat var, ölçüm yok → 0 kWh basılmaz
      : [[gun, bu, P("henüz ölçüm yok", "f-olc", F.eksen, 10)], [gun, bu]];
    return { s1, s2: [[kAd, kDeg, kAr], [kAd, kDeg, kArK], [kAdK, kDeg, kArK], [kAdK, kDeg]] };
  }
  if (d.kismi && d.tamamenGecmis) {
    const kap = `${saat(d.bas, tz)}–${bitSaat(d.bit, d.takvimBit, tz)}`, ek = d.eksikOlcum ? "≥" : "";
    const deg = d.olculenKwh != null ? P(ek + enerji(d.olculenKwh, b, 0), "t-deger f-olc", F.deger, 8) : null;
    const s1 = deg ? [[gun, deg, P(`ölçülen · kısmi gün (${kap})`, "f-olc", F.eksen)], [gun, deg, P(`ölçülen (${kap})`, "f-olc", F.eksen)], [gun, deg]]
      : [[gun, P(`kısmi gün (${kap})`, "", F.eksen, 8)], [gun, P("kısmi gün", "", F.eksen, 8)]];
    return { s1, s2: d.p50Kwh != null ? [[P(`tahmin Σ saatlik P50 ${enerji(d.p50Kwh, b, 0)} (${kap})`, "", F.eksen, 0)], [P(`tahmin Σ P50 ${enerji(d.p50Kwh, b, 0)}`, "", F.eksen, 0)], []] : [[]] };
  }
  if (d.kismi) {
    const kap = `${saat(d.bas, tz)}–${bitSaat(d.bit, d.takvimBit, tz)}`, ufuk = p.ufukSaat ? `${p.ufukSaat} sa ufkunun sonu` : "ufkun sonu";
    const s1 = p.sonGun ? [[gun, P(`kısmi gün (${kap}, ${ufuk})`, "", F.eksen, 8)], [gun, P(`kısmi gün (${kap})`, "", F.eksen, 8)], [gun, P("kısmi gün", "", F.eksen, 8)]]
      : [[gun, P(`kısmi gün (${kap})`, "", F.eksen, 8)], [gun, P("kısmi gün", "", F.eksen, 8)]];
    return { s1,
             s2: tp ? [[P(`${tepeKisa} · tam gün 15 gün görünümünde`, "", F.eksen, 0)], [P(tepeKisa, "", F.eksen, 0)], []] : [[]] };
  }
  if (d.tamamenGecmis && d.olculenKwh != null) {
    const ek = d.eksikOlcum ? "≥" : "";
    const deg = P(ek + enerji(d.olculenKwh, b, 0), "t-deger f-olc", F.deger, 8);
    const ad = d.eksikOlcum ? [`ölçülen · ${d.eksikOlcum} sa ölçüm yok`, `ölçülen (${d.eksikOlcum} sa yok)`] : ["ölçülen"];
    const s1 = ad.map((a) => [gun, deg, P(a, "f-olc", F.eksen)]).concat([[gun, deg]]);
    const s2 = d.p50Kwh != null ? [[P(`o gün için yayımlanmış tahmin Σ saatlik P50 ${enerji(d.p50Kwh, b, 0)}`, "", F.eksen, 0)], [P(`tahmin Σ saatlik P50 ${enerji(d.p50Kwh, b, 0)}`, "", F.eksen, 0)], [P(`tahmin Σ P50 ${enerji(d.p50Kwh, b, 0)}`, "", F.eksen, 0)]] : [[]];
    return { s1, s2 };
  }
  if (d.tamamenGecmis) {
    return { s1: [[gun, P("ölçüm yok", "f-olc", F.eksen, 8)]], s2: d.p50Kwh != null ? [[P(`tahmin Σ saatlik P50 ${enerji(d.p50Kwh, b, 0)}`, "", F.eksen, 0)], [P(`tahmin Σ P50 ${enerji(d.p50Kwh, b, 0)}`, "", F.eksen, 0)]] : [[]] };
  }
  if (d.p50Kwh == null || d.eksikSaat > 0) return { s1: [[gun, P(`Σ P50 hesaplanamadı (${d.eksikSaat || "eksik"} sa tahmin yok)`, "f-thm", F.eksen)], [gun, P("Σ P50 hesaplanamadı", "f-thm", F.eksen)], [gun]], s2: tp ? [[P(tepeKisa, "", F.eksen, 0)]] : [[]] };
  const deg = P(enerji(d.p50Kwh, b, 0), "t-deger f-thm", F.deger, 8);
  return { s1: [[gun, deg, P("Σ saatlik P50", "f-thm", F.eksen)], [gun, deg, P("Σ P50", "f-thm", F.eksen)], [gun, deg]],
           s2: tp ? [[P(tepeUzun, "", F.eksen, 0)], [P(tepeKisa, "", F.eksen, 0)]] : [[]] };
}

/** Doğrudan etiketler (ilk panel): hiçbir P50/ölçülen basamağını kesmeyen ilk aday konum. */
function dogrudanEtiketler(p: PanelProps, X: (h: number) => number, Y: (v: number) => number): { t: string; cls: string; x: number; y: number }[] {
  const { d, L, gen, F, olcek, acKw } = p;
  const segs: Seg[] = [];
  const f50 = (r: Satir) => r.p50, folc = (r: Satir) => r.olculen;
  for (const f of [f50, folc]) for (const pc of parcala(d.pen, (r) => f(r) != null)) pc.satir.forEach((s, k) => {
    const y = Y(f(s) as number); segs.push([X(s.saat), y, X(s.saat + 1), y]);
    if (k) { const yp = Y(f(pc.satir[k - 1]) as number); segs.push([X(s.saat), Math.min(y, yp), X(s.saat), Math.max(y, yp)]); }
  });
  const engel: Seg[] = [];
  if (acKw != null && acKw <= olcek.tavan + 1e-9) segs.push([0, Y(acKw), L.plotW, Y(acKw) + 1]);   // sınır yalnız eksenin içindeyken çizilir (saf/olcek.ts eksenTepesi)
  if (acKw != null) engel.push([0, L.padT, acKw <= olcek.tavan + 1e-9 ? 70 : 190, L.padT + 30]);   // eksen dışı notu («… · eksenin üstünde») daha uzun
  const tikH = adimHane(olcek.adim, p.b), tikW = Math.max(...olcek.tik.filter((t) => t > 0 && t !== acKw).map((t) => gen(gucSayi(t, p.b, tikH) + NBSP + p.b.guc, F.eksen)), 0);
  for (const t of olcek.tik) if (t > 0 && t !== acKw) engel.push([L.plotW - 4 - tikW, Y(t) - 14, L.plotW, Y(t)]);
  const hs = kesirSaat(p.simdi, p.tz);
  if (d.bugun && hs >= p.pencere.bas && hs < p.pencere.bit) { const xs = X(hs); engel.push([xs - 90, L.padT, xs + 80, L.padT + 18]); segs.push([xs, L.padT, xs + 1, L.padT + L.plotH]); }
  const bos = (x0: number, y0: number, x1: number, y1: number) => !segs.some(([a, b2, c, e]) => a <= x1 + 2 && c >= x0 - 2 && b2 <= y1 + 2 && e >= y0 - 2) &&
    !engel.some(([a, b2, c, e]) => a < x1 && c > x0 && b2 < y1 && e > y0);
  const out: { t: string; cls: string; x: number; y: number }[] = [];
  const yerlestir = (t: string, cls: string, merkez: Satir, f: (r: Satir) => number | null, ofsetler: number[]) => {
    const w = gen(t, F.etiket), adaylar = [...d.pen].filter((s) => f(s) != null).sort((a, b2) => Math.abs(a.saat - merkez.saat) - Math.abs(b2.saat - merkez.saat));
    if (!adaylar.length) return;
    const ilkSaat = adaylar.reduce((m, r) => Math.min(m, r.saat), 99), sonSaat = adaylar.reduce((m, r) => Math.max(m, r.saat), 0);
    for (const s of adaylar) for (const o of ofsetler) for (const xa of [(X(s.saat) + X(s.saat + 1)) / 2 - w / 2, X(s.saat + 1) + 4, X(s.saat) - w - 4]) {
      const x = Math.max(4, Math.min(L.plotW - w - 4, xa)), y = Y(f(s) as number) + o;
      if (x < X(ilkSaat) || x + w > X(sonSaat + 1)) continue;
      if (y - 11 < L.padT + 2 || y + 3 > L.padT + L.plotH) continue;
      if (!bos(x, y - 9, x + w, y + 3)) continue;
      engel.push([x - 2, y - 11, x + w + 2, y + 5]);
      out.push({ t, cls, x: Math.round(x), y: Math.round(y) }); return;
    }
  };
  const pozitif = (f: (r: Satir) => number | null) => d.pen.filter((s) => f(s) != null && (f(s) as number) > 0);
  const gel = pozitif((r) => (r.gecmis ? null : r.p50));
  const pf = gel.length ? (r: Satir) => (r.gecmis ? null : r.p50) : (r: Satir) => r.p50;
  const tepe = pozitif(pf).reduce<Satir | null>((a, s) => (!a || (pf(s) as number) > (pf(a) as number) ? s : a), null);
  const olc = pozitif(folc).reduce<Satir | null>((a, s) => (!a || (s.olculen as number) > (a.olculen as number) ? s : a), null);
  if (tepe) yerlestir(gel.length ? "P50" : "P50 · geçmiş", "f-thm", tepe, pf, [-6, -20, -34, 16, 30]);
  if (olc) yerlestir("Ölçülen", "f-olc", olc, folc, [16, 30, 44, -6]);
  return out;
}

function GunPaneliIc(p: PanelProps) {
  const { d, L, olcek, pencere, acKw, simdi, yayinMs, tz, b, gen, F, ilkSutun, kesik, etiketler, dogrulama, artikOlcek, secSaat } = p;
  const X = useMemo(() => xOlcek(L, pencere.bas), [L, pencere.bas]);
  const Y = useMemo(() => yOlcek(L, olcek.tavan), [L, olcek.tavan]);
  const yb = L.padT + L.plotH;
  const artik = dogrulama && d.olcVar && d.satirlar.some((s) => s.gecmis);
  const H = L.padT + L.plotH + (artik ? L.artGap + L.artH : 0) + L.altH;
  const fEks = L.dar ? F.eksenDar : F.eksen;
  const govde = useMemo(() => {
    const v = satirVaryant(p);
    const s1 = secVaryant(v.s1, gen, L.plotW), s2 = secVaryant(v.s2, gen, L.plotW);
    const dis = parcala(d.pen, disBantVar, false).map((pc) => bantPath(pc.satir, (r) => r.p10, (r) => r.p90, X, Y));
    const ic = parcala(d.pen, icBantVar, false).map((pc) => bantPath(pc.satir, (r) => r.p25, (r) => r.p75, X, Y));
    const p50 = parcala(d.pen, (r) => r.p50 != null).map((pc) => ({ gecmis: pc.gecmis, d: basamak(pc.satir, (r) => r.p50, X, Y) }));
    const olc = parcala(d.pen, (r) => r.olculen != null, false).map((pc) => basamak(pc.satir, (r) => r.olculen, X, Y));
    const etiket = etiketler ? dogrudanEtiketler(p, X, Y) : [];
    const xEtiket: { t: string; x: number }[] = [];
    for (let h = pencere.bas + 1; h < pencere.bit; h++) {
      if (h % L.step) continue;
      const t = `${String(h).padStart(2, "0")}:00`, yar = gen(t, fEks) / 2, x = X(h);
      if (x - yar < 2 || x + yar > L.plotW - 2) continue;
      xEtiket.push({ t, x });
    }
    return { s1, s2, dis, ic, p50, olc, etiket, xEtiket };
  }, [d, L, olcek, gen, X, Y, etiketler, pencere.bas, pencere.bit, fEks, acKw, simdi, yayinMs, tz, b, p.ufukSaat, F, p.B, p.sonGun]);   // eslint-disable-line react-hooks/exhaustive-deps -- secSaat bilerek dışarıda: hover yalnız imleci yeniler
  const tikler = olcek.tik.filter((t) => t > 0 && t !== acKw);
  const tikHane = adimHane(olcek.adim, b);
  const tikEtiket = tikler.filter((t) => Y(t) - 14 >= L.padT - 2), ust = tikEtiket[tikEtiket.length - 1];
  const yAlt = artik ? yb + L.artGap + L.artH : yb;
  // Şimdi/yayın işaretleri yalnız pencere içindeyse çizilir (gece saatinde panel dışına taşmaz); hap sağ kenarı aşarsa çizginin soluna geçer
  const hs = kesirSaat(simdi, tz), xs = d.bugun && hs >= pencere.bas && hs < pencere.bit ? X(hs) + 0.5 : null;
  const hy = yayinMs != null ? kesirSaat(yayinMs, tz) : null;
  const xy = d.bugun && hy != null && (yayinMs as number) >= d.takvimBas && (yayinMs as number) < d.takvimBit && hy >= pencere.bas && hy < pencere.bit ? X(hy) + 0.5 : null;
  const simdiMetin = `Şimdi ${saat(simdi, tz)}`, hw = Math.ceil(gen(simdiMetin, F.etiket)) + 10;
  const hx = xs == null ? 0 : Math.round(xs) + hw > L.plotW - 2 ? Math.max(0, Math.round(xs) - hw) : Math.round(xs);
  // yayın etiketi: AC çizgisi üst 2–17 px bandına düşerse yazı çizginin altına iner; AC etiketi tavana yapışıksa çizginin altına
  const acCizilir = acKw != null && acKw <= olcek.tavan + 1e-9;   // eksen dışındaysa çizgi yok, üst köşede not
  const yAc = acKw != null && acCizilir ? Y(acKw) : -Infinity;
  const yYayin = yAc >= L.padT + 2 && yAc < L.padT + 17 ? Math.round(yAc) + 13 : L.padT + 13;
  const yAcEtiket = !acCizilir ? L.padT + 12 : yAc - 14 < L.padT ? yAc + 12 : yAc - 4;
  return (
    <svg width={L.plotW} height={H} viewBox={`0 0 ${L.plotW} ${H}`} aria-hidden="true" data-gun={d.k} data-plot-h={L.plotH}>
      {govde.s1.map((e, i) => <text key={"a" + i} className={e.parca.cls} x={e.x} y={20}>{e.parca.t}</text>)}
      {govde.s2.map((e, i) => <text key={"b" + i} className={e.parca.cls} x={e.x} y={38}>{e.parca.t}</text>)}
      {d.gunesK && <>
        <rect className="g-gece" x={0} y={L.padT} width={Math.max(0, Math.min(L.plotW, X(d.gunesK.dogusSaat)))} height={L.plotH} />
        <rect className="g-gece" x={Math.min(L.plotW, Math.max(0, X(d.gunesK.batisSaat)))} y={L.padT} width={Math.max(0, L.plotW - Math.min(L.plotW, Math.max(0, X(d.gunesK.batisSaat))))} height={L.plotH} />
      </>}
      {tikler.map((t) => <line key={t} className="g-izgara" x1={0} x2={L.plotW} y1={Y(t) + 0.5} y2={Y(t) + 0.5} />)}
      {acKw != null && acCizilir && <line className="g-ac" x1={0} x2={L.plotW} y1={Y(acKw) + 0.5} y2={Y(acKw) + 0.5} />}
      {secSaat != null && secSaat >= pencere.bas && secSaat < pencere.bit && <rect className="imlec" x={X(secSaat)} y={L.padT} width={X(secSaat + 1) - X(secSaat)} height={L.plotH} />}
      {govde.dis.map((pd, i) => <path key={"d" + i} className="b-dis" d={pd} />)}
      {govde.ic.map((pd, i) => <path key={"i" + i} className="b-ic" d={pd} />)}
      {govde.p50.map((pc, i) => <path key={"p" + i} className={pc.gecmis ? "l-p50g" : "l-p50"} data-seri={pc.gecmis ? "p50-gecmis" : "p50"} d={pc.d} />)}
      {govde.olc.map((pd, i) => <path key={"o" + i} className="l-olc" data-seri="olculen" d={pd} />)}
      {d.pen.filter((r) => r.olcumBoslugu).map((r) => <rect key={"bo" + r.i} className="i-isaret" x={X(r.saat) + 1} y={yb + 1} width={Math.max(1, X(r.saat + 1) - X(r.saat) - 2)} height={3} />)}
      <line className="g-taban" x1={0} x2={L.plotW} y1={yb + 0.5} y2={yb + 0.5} />
      <line className="g-gun" x1={0.5} x2={0.5} y1={L.padT} y2={yb} /><line className="g-gun" x1={L.plotW - 0.5} x2={L.plotW - 0.5} y1={L.padT} y2={yb} />
      {d.gunesK && [d.gunesK.dogusSaat, d.gunesK.batisSaat].map((h, i) => { const x = X(h) + 0.5; return x >= 0 && x <= L.plotW ? <line key={"g" + i} className="g-tik" x1={x} x2={x} y1={yb + 1} y2={yb + 5} /> : null; })}
      {xy != null && (() => {   // yayın etiketi: solda yer yoksa (AC etiketi / panel kenarı) tikin sağına
        const t = `yayın ${saat(yayinMs as number, tz)}`, w = gen(t, F.eksen), solSinir = ilkSutun && acKw != null ? (acCizilir ? 72 : 192) : 2;
        const sagda = xy - 5 - w < solSinir && (xs == null || xy + 5 + w < hx - 2);
        return <><line className="l-yayin" x1={xy} x2={xy} y1={L.padT} y2={yYayin - 1} />
          <text className="hale t-eks" x={sagda ? xy + 5 : xy - 5} y={yYayin} textAnchor={sagda ? "start" : "end"}>{t}</text></>;
      })()}
      {xs != null && <>
        <line className="l-simdi" x1={xs} x2={xs} y1={L.padT} y2={yb} />
        <rect className="hap-r simdi" x={hx} y={L.padT + 1} width={hw} height={17} rx={3} />
        <text className="hap-m hap-simdi" x={hx + 5} y={L.padT + 13}>{simdiMetin}</text>
      </>}
      {d.kismi && p.sonGun && !d.bugun && !d.tamamenGecmis && d.veriBitSaat < pencere.bit && (() => {
        const xe = X(d.veriBitSaat) + 0.5, xm = Math.round((X(d.veriBitSaat) + X(pencere.bit - 1.2)) / 2), ym = Math.round(L.padT + L.plotH * 0.42);
        return <><line className="g-tik" x1={xe} x2={xe} y1={yb - 6} y2={yb + 5} />
          <text className="t-eks" x={xm} y={ym} textAnchor="middle">ufuk sonu</text><text className="t-eks" x={xm} y={ym + 15} textAnchor="middle">{saat(d.bit, tz)}</text></>;
      })()}
      {d.kismi && d.tamamenGecmis && d.veriBasSaat > pencere.bas && (() => {
        const xe = X(d.veriBasSaat) + 0.5;
        return <><line className="g-tik" x1={xe} x2={xe} y1={yb - 6} y2={yb + 5} />
          <text className="t-eks" x={Math.round((X(pencere.bas) + X(d.veriBasSaat)) / 2)} y={Math.round(L.padT + L.plotH * 0.42)} textAnchor="middle">pencere başı</text>
          <text className="t-eks" x={Math.round((X(pencere.bas) + X(d.veriBasSaat)) / 2)} y={Math.round(L.padT + L.plotH * 0.42) + 15} textAnchor="middle">{saat(d.bas, tz)}</text></>;
      })()}
      {ilkSutun && acKw != null && <text className="hale t-eks" x={5} y={yAcEtiket}>AC {guc(acKw, b, 0)}{acCizilir ? "" : " · eksenin üstünde"}</text>}
      {ilkSutun && tikEtiket.map((t) => <text key={"y" + t} className="hale t-eks" x={L.plotW - 4} y={Y(t) - 3} textAnchor="end">{gucSayi(t, b, tikHane)}{t === ust ? NBSP + b.guc : ""}</text>)}
      {govde.etiket.map((e, i) => <text key={"e" + i} className={"t-guclu " + e.cls} x={e.x} y={e.y}>{e.t}</text>)}
      {kesik && <path className="g-tik" d={`M${-L.gap / 2 - 5},${yb + 3}l4,-8M${-L.gap / 2 + 1},${yb + 3}l4,-8`} />}
      {artik && <DogrulamaSeridi d={d} X={X} y0={yb + L.artGap} L={L} b={b} artikOlcek={artikOlcek} ilkSutun={ilkSutun} />}
      {govde.xEtiket.map((e) => <text key={e.t} className="t-eks" x={e.x} y={yAlt + 15} textAnchor="middle">{e.t}</text>)}
    </svg>
  );
}
export const GunPaneli = memo(GunPaneliIc);
