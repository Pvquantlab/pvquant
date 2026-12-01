/** K2 Teal — SVG yol üreticileri (direktif §4.2 «yollar»): BASAMAK `M x(t0),y H x(t0+1) V y1 H x(t0+2) …` — değer [t, t+1) boyunca
 *  yatay, son değer aralık SONUNDA kapanır (ECharts step:'start' 1 sa erken çizer; başvuru alınmaz). Bant: üst kenar basamak, alt kenar
 *  ters basamak, Z. Null ya da kopuk saatte poligon PARÇALANIR; karışık bant durumlarında saat sınırında kopar. */
import type { Satir } from "./veriHazirla";

export type Parca = { gecmis: boolean; satir: Satir[] };
type Sec = (s: Satir) => number | null;

/** Zamanda ardışık (bit = sonraki t) ve aynı geçmiş/gelecek durumundaki, `ok` sağlayan saatleri gruplar. */
export function parcala(ss: Satir[], ok: (s: Satir) => boolean, gecmisAyir = true): Parca[] {
  const out: Parca[] = []; let cur: Parca | null = null, sonBit = NaN;
  for (const s of ss) {
    if (!ok(s)) { cur = null; continue; }
    // ardışıklık ZAMANLA kurulur (dizi indeksiyle değil): seride hiç olmayan saat de kopukluktur — ara değer çizilmez (§0, §4.2)
    if (!cur || (gecmisAyir && cur.gecmis !== s.gecmis) || sonBit !== s.t) { cur = { gecmis: s.gecmis, satir: [] }; out.push(cur); }
    cur.satir.push(s); sonBit = s.bit;
  }
  return out;
}
export function basamak(ss: Satir[], f: Sec, X: (h: number) => number, Y: (v: number) => number): string {
  let d = "";
  ss.forEach((s, k) => { const yy = Y(f(s) as number); d += (k ? `V${yy}` : `M${X(s.saat)},${yy}`) + `H${X(s.saat + 1)}`; });
  return d;
}
export function bantPath(ss: Satir[], alt: Sec, ust: Sec, X: (h: number) => number, Y: (v: number) => number): string {
  let d = basamak(ss, ust, X, Y);
  for (let k = ss.length - 1; k >= 0; k--) d += `V${Y(alt(ss[k]) as number)}H${X(ss[k].saat)}`;
  return d + "Z";
}
export const disBantVar = (s: Satir): boolean => s.p10 != null && s.p90 != null;
export const icBantVar = (s: Satir): boolean => s.p25 != null && s.p75 != null;
