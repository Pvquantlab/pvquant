/** YH-002 (kapsamlı ürün denetimi G7-B29 / G7-B30) — Finansal etki SVG grafiklerinin yerleşim hesabı. Saf: React, DOM ve ağ yok; Node'da sınanır.
 *  Grafikler kabın GERÇEK piksel genişliğinde çizilir (1 çizim birimi = 1 px): yazı her ekranda 12,5–13 px kalır. Eski kurulum sabit 600 / 720
 *  birimlik çizimi kap genişliğine yayıyordu; yazı 1280 px'te 7–11 px'e düşüyor, 2560 px'te 38 px'e çıkıyordu.
 *  Bekçi: web/test/panel/dalga-1a-grafik.test.ts. */

/** Özet grafiklerinin (aralık, köprü, üretim kıyası, program seçenekleri) en büyük çizim genişliği; saatlik grafik kabın tamamını kullanır. */
export const FEM_GRAFIK_ENB = 720;
/** Çizimin kurulduğu en dar genişlik; kap bundan darsa SVG CSS ile küçülür (`.fem-svg { max-width: 100% }`). */
export const FEM_GRAFIK_ENK = 280;

/** Çizim genişliği (px): ölçülen kap genişliği, tam piksele yuvarlanır; `enb` verilirse onu aşmaz. Ölçüm yoksa alt sınır. */
export function cizimGenisligi(kap: number, enb?: number): number {
  const g = Number.isFinite(kap) && kap > 0 ? Math.round(kap) : FEM_GRAFIK_ENK;
  return Math.max(FEM_GRAFIK_ENK, enb != null ? Math.min(enb, g) : g);
}

/** Metnin yaklaşık genişliği (px). Temkinli tahmin: harf başına 0,6 em (tabular rakam genişliği); gerçek genişlik bundan küçüktür, yer dar ayrılmaz. */
export function metinGenisligi(metin: string, punto = 12.5): number {
  return Math.ceil(metin.length * punto * 0.6);
}

export type Capa = "start" | "middle" | "end";
export interface EtiketYeri { x: number; capa: Capa }

/** Uç etiketi `x`'e ortalanır; [sol, sag] alanından taşacaksa o kenara yaslanır. */
export function kenaraYasla(x: number, genislik: number, sol: number, sag: number): EtiketYeri {
  if (x - genislik / 2 < sol) return { x: sol, capa: "start" };
  if (x + genislik / 2 > sag) return { x: sag, capa: "end" };
  return { x, capa: "middle" };
}

/** Yerleşmiş etiketin kapladığı yatay aralık [baş, bitiş]. */
export function etiketKutusu(y: EtiketYeri, genislik: number): [number, number] {
  return y.capa === "start" ? [y.x, y.x + genislik] : y.capa === "end" ? [y.x - genislik, y.x] : [y.x - genislik / 2, y.x + genislik / 2];
}

/** Aralık çizgisinin iki uç etiketi: ikisi de alanın içinde kalır; aralarında `bosluk` kalmıyorsa ikincisi alt satıra iner. */
export function aralikEtiketleri(a: { x: number; genislik: number }, b: { x: number; genislik: number }, sol: number, sag: number, bosluk = 8) {
  const ya = kenaraYasla(a.x, a.genislik, sol, sag), yb = kenaraYasla(b.x, b.genislik, sol, sag);
  const [a0, a1] = etiketKutusu(ya, a.genislik), [b0, b1] = etiketKutusu(yb, b.genislik);
  const cakisir = a0 < b1 + bosluk && b0 < a1 + bosluk;
  return { a: { ...ya, satir: 0 }, b: { ...yb, satir: cakisir ? 1 : 0 }, satirSayisi: cakisir ? 2 : 1 };
}

/** Program seçenekleri düzeni: etiket sütunu | çizim alanı | değer sütunu. Değer ayrı sütunda durduğu için aralık çizgisiyle kesişemez.
 *  Çizim alanı 160 px'in altına düşecekse (telefon) dar düzen: etiket ve değer satırın üstünde, çizim tam genişlikte. */
export function secenekDuzeni(W: number, etiketler: string[], degerler: string[]) {
  const etiketSutunu = Math.max(0, ...etiketler.map((e) => metinGenisligi(e))) + 12;
  const degerSutunu = Math.max(0, ...degerler.map((d) => metinGenisligi(d, 13))) + 16;
  const dar = W - etiketSutunu - degerSutunu < 160;
  const sol = dar ? 8 : etiketSutunu, sag = dar ? 8 : degerSutunu;
  return { dar, sol, sag, gen: W - sol - sag, satir: dar ? 46 : 30 };
}
