/** Canlı grafiklerin ortak ölçek yardımcıları. Saf işlevler: veri üretmez, çizim yapmaz (çizim cizim.ts'te, tuvalde). */
export type Nokta = readonly [x: number, y: number];

export const sikistir = (v: number, alt = 0, ust = 1) => Math.min(ust, Math.max(alt, v));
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

/** Düğümlerden geçen monoton kübiğin x konumundaki değeri (komşu iki değerin dışına çıkmaz). */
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

/** Yatay konum oranından (0–1) saat dilimi indeksi. Her adım bir DİLİMDİR ([s:00, s+1:00)): imleç dilimin neresinde
 *  olursa olsun o dilim seçilir — üç grafikte aynı kural. */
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

/** Tekdüze artan f'nin tersi (0–1 → 0–1), ikiye bölerek: imlecin bırakıldığı konumdan akışın süreceği zamanı bulur. */
export function ters(f: (u: number) => number, hedef: number): number {
  let a = 0, b = 1;
  for (let i = 0; i < 24; i++) { const o = (a + b) / 2; if (f(o) < hedef) a = o; else b = o; }
  return (a + b) / 2;
}

/** Adım merkezlerine yazılmış dizinin (i → (i + 0,5) / adet) yatay konumdaki değeri: komşu iki nokta arasında doğrusal.
 *  Çizgi de aynı noktalar arasında düz çizilir; imleç noktası çizginin TAM üstünde durur. Boş (null) komşuda öteki değer. */
export function araDeger(dizi: readonly (number | null)[], konum: number): number | null {
  const u = sikistir(konum * dizi.length - 0.5, 0, dizi.length - 1), i = Math.min(dizi.length - 2, Math.floor(u));
  const a = dizi[i], b = dizi[i + 1];
  return a === null ? (u - i > 0.5 ? b : null) : b === null ? a : a + (b - a) * (u - i);
}
