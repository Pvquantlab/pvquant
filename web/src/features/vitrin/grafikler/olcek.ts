/** Canlı grafiklerin ortak ölçek ve yol yardımcıları. Saf işlevler: veri üretmez, yalnız verilen noktaları tuval
 *  koordinatına çevirir ve SVG yolu yazar. Tuval sabit 1000 × 300 birimdir; SVG preserveAspectRatio="none" ile kutuya
 *  gerilir, çizgi kalınlığı vector-effect ile sabit kalır (her genişlikte keskin).
 *  Eğri monoton kübiktir (Fritsch–Carlson): noktalardan AYNEN geçer ve iki komşu değerin dışına çıkamaz — sıfırın altına
 *  ya da tavanın üstüne taşan «dalga» üretmez (bekçi: test/vitrin/grafik-olcek.test.ts). */
export const TUVAL_W = 1000;
export const TUVAL_H = 300;

export type Nokta = readonly [x: number, y: number];

const f = (v: number) => (Math.round(v * 10) / 10).toString();
export const sikistir = (v: number, alt = 0, ust = 1) => Math.min(ust, Math.max(alt, v));

/** Dikey ölçek: kurulu güce oran (0–1) → tuval y'si (0 tabanda, 1 tavanda). */
export const yOran = (oran: number) => (1 - oran) * TUVAL_H;

/** Monoton kübik eğrinin düğüm eğimleri. */
function egimler(d: readonly Nokta[]): number[] {
  const n = d.length;
  const m = d.slice(0, -1).map((p, i) => (d[i + 1][1] - p[1]) / (d[i + 1][0] - p[0]));
  const t = d.map((_, i) => (i === 0 ? m[0] : i === n - 1 ? m[n - 2] : m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2));
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i], b = t[i + 1] / m[i], s2 = a * a + b * b;
    if (s2 > 9) { const k = 3 / Math.sqrt(s2); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
  }
  return t;
}

/** Eğrinin Bézier denetim noktaları, parça parça: [P0, P1, P2, P3]. */
function egriDenetimleri(d: readonly Nokta[]): (readonly [Nokta, Nokta, Nokta, Nokta])[] {
  if (d.length < 2) return [];
  const t = egimler(d);
  return d.slice(0, -1).map((p, i) => {
    const q = d[i + 1], h = (q[0] - p[0]) / 3;
    return [p, [p[0] + h, p[1] + t[i] * h], [q[0] - h, q[1] - t[i + 1] * h], q] as const;
  });
}
const parca = (a: Nokta, b: Nokta, c: Nokta) => ` C${f(a[0])},${f(a[1])} ${f(b[0])},${f(b[1])} ${f(c[0])},${f(c[1])}`;

/** Eğrinin «C» parçaları (başlangıç «M»si olmadan). */
function egriParcalari(d: readonly Nokta[]): string {
  return egriDenetimleri(d).map(([, a, b, c]) => parca(a, b, c)).join("");
}

/** Noktalardan geçen düzgün eğri. */
export function egriYolu(d: readonly Nokta[]): string {
  return d.length ? `M${f(d[0][0])},${f(d[0][1])}` + egriParcalari(d) : "";
}

/** Eğrinin baştan x konumuna kadarki kısmını yazan işlev (akışın ucu). Tam parçalar bir kez yazılır; x'in düştüğü parça o
 *  noktada BÖLÜNÜR (de Casteljau), çizgi tam uçta biter ve bölünmüş parça asıl eğrinin aynısıdır. Dikdörtgen kırpma dik
 *  eğride kalın çizginin yarısını ucun ötesine sızdırır (uç noktasının altında ya da üstünde ince kıymık); kesik yolda
 *  uçtan ötesi hiç çizilmez. x ilk noktadan öndeyse boş yol, son noktadan sonraysa eğrinin tamamı (egriYolu ile aynı) döner. */
export function egriKesici(d: readonly Nokta[]): (x: number) => string {
  const denetim = egriDenetimleri(d);
  if (denetim.length === 0) return () => "";
  const onek = [`M${f(d[0][0])},${f(d[0][1])}`];
  denetim.forEach(([, a, b, c], i) => onek.push(onek[i] + parca(a, b, c)));
  const ara = (p: Nokta, q: Nokta, u: number): Nokta => [p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u];
  return (x) => {
    if (!(x > d[0][0])) return "";
    if (x >= d[d.length - 1][0]) return onek[denetim.length];
    let i = 0;
    while (d[i + 1][0] < x) i++;
    const [p0, p1, p2, p3] = denetim[i], u = (x - p0[0]) / (p3[0] - p0[0]);
    const q1 = ara(p0, p1, u), a = ara(p1, p2, u), b = ara(p2, p3, u), q2 = ara(q1, a, u), c = ara(a, b, u);
    return onek[i] + parca(q1, q2, ara(q2, c, u));
  };
}

/** Eğrinin altındaki alan (taban çizgisine kapanır). */
export function egriAlani(d: readonly Nokta[], taban = TUVAL_H): string {
  return d.length < 2 ? "" : `${egriYolu(d)} L${f(d[d.length - 1][0])},${f(taban)} L${f(d[0][0])},${f(taban)} Z`;
}

/** İki eğri arasındaki kapalı bant (üst sınır → alt sınır geri dönüş). */
export function bantAlani(ust: readonly Nokta[], alt: readonly Nokta[]): string {
  if (ust.length < 2 || alt.length < 2) return "";
  const geri = [...alt].reverse();
  return `${egriYolu(ust)} L${f(geri[0][0])},${f(geri[0][1])}${egriParcalari(geri)} Z`;
}

/** Çizilen eğrinin x konumundaki y değeri (aynı kübik; öncü nokta ve imleç eğrinin TAM üstünde durur). */
export function egriDegeri(d: readonly Nokta[], x: number): number {
  if (d.length === 0) return Number.NaN;
  if (x <= d[0][0]) return d[0][1];
  const son = d.length - 1;
  if (x >= d[son][0]) return d[son][1];
  const t = egimler(d);
  let i = 0;
  while (i < son - 1 && d[i + 1][0] < x) i++;
  const h = d[i + 1][0] - d[i][0], u = (x - d[i][0]) / h, u2 = u * u, u3 = u2 * u;
  return (2 * u3 - 3 * u2 + 1) * d[i][1] + (u3 - 2 * u2 + u) * h * t[i] + (-2 * u3 + 3 * u2) * d[i + 1][1] + (u3 - u2) * h * t[i + 1];
}

export type Basamak = readonly [x0: number, x1: number, y: number];

/** Saatlik basamak çizgisi: her dilim boyunca yatay, dilim sınırında dikey geçiş (eğik parça yok). */
export function basamakYolu(b: readonly Basamak[]): string {
  let yol = "";
  b.forEach(([x0, x1, y], i) => {
    yol += i === 0 ? `M${f(x0)},${f(y)}` : ` V${f(y)}`;
    yol += ` H${f(x1)}`;
  });
  return yol;
}

/** Basamaklı bant: her dilimde üst ve alt sınır arası dikdörtgen. Basamak çizgisi aynı dilim sınırlarını kullandığı için
 *  bandın dışına taşamaz (eğri bant + basamak çizgisi köşelerde taşıyordu). */
export function basamakAlani(ust: readonly Basamak[], alt: readonly Basamak[]): string {
  if (ust.length === 0 || ust.length !== alt.length) return "";
  let yol = "";
  ust.forEach(([x0, x1, y], i) => { yol += (i === 0 ? `M${f(x0)},${f(y)}` : ` V${f(y)}`) + ` H${f(x1)}`; });
  for (let i = alt.length - 1; i >= 0; i--) yol += ` V${f(alt[i][2])} H${f(alt[i][0])}`;
  return yol + " Z";
}

/** Sıfır uzunluklu çizgi: yuvarlak uçla ve sabit kalınlıkla çizilince, tuval gerilse de TAM daire olur (nokta imi). */
export const noktaYolu = (x: number, y: number) => `M${f(x)},${f(y)} h0`;

/** Yatay konum oranından (0–1) saat dilimi indeksi. Her adım bir DİLİMDİR ([s:00, s+1:00)): imleç dilimin neresinde
 *  olursa olsun o saat seçilir — eğri, basamak ve sütun grafiklerinde aynı kural. */
export function indeksBul(oran: number, adet: number): number {
  return sikistir(Math.floor(oran * adet), 0, adet - 1);
}

/* ── zaman eğrisi: akış süresinin tuvaldeki konuma dönüşümü ── */
/** Üretim olmayan (gece) adımın akıştaki süre payı, üretim adımına oranla; gün doğumu ve batımı komşusu ara değer alır. */
export const GECE_AGIRLIGI = 0.1;
export const ESIK_AGIRLIGI = 0.4;

/** Adım başına süre ağırlığı: üretim olan adım 1, üretime komşu boş adım yarım, kalan gece adımları GECE_AGIRLIGI. */
export function sureAgirliklari(uretim: readonly boolean[]): number[] {
  return uretim.map((dolu, i) => (dolu ? 1 : uretim[i - 1] || uretim[i + 1] ? ESIK_AGIRLIGI : GECE_AGIRLIGI));
}

const TABLO = 512;
/** Akış zamanı (0–1) → tuval konumu (0–1). Her adım ağırlığı kadar süre alır: gece saatleri hızla geçilir, akışın
 *  ağırlığı üretim penceresinde kalır. Düğümlerden monoton kübik geçer: hız, gece ile gündüz arasında basamak yapmaz,
 *  yumuşakça değişir; eğri hiçbir yerde geri gitmez, 0'da 0 ve 1'de 1'dir. Değerler bir kez tabloya yazılır (her karede
 *  yalnız bir doğrusal ara değer). */
export function zamanEgrisi(agirliklar: readonly number[]): (u: number) => number {
  const n = agirliklar.length;
  const toplam = agirliklar.reduce((a, b) => a + b, 0);
  if (n === 0 || !agirliklar.every((a) => a > 0)) return (u) => sikistir(u);
  const dugumler: Nokta[] = [[0, 0]];
  let birikim = 0;
  agirliklar.forEach((a, i) => { birikim += a; dugumler.push([i === n - 1 ? 1 : birikim / toplam, (i + 1) / n]); });
  const tablo = Array.from({ length: TABLO + 1 }, (_, k) => sikistir(egriDegeri(dugumler, k / TABLO)));
  return (u) => {
    const v = sikistir(u) * TABLO, k = Math.min(TABLO - 1, Math.floor(v));
    return tablo[k] + (tablo[k + 1] - tablo[k]) * (v - k);
  };
}
