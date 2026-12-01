/** Eksik veri maskesi — null ≠ 0. Ardışık null aralıkları [bas, bit] indeks çiftleri (ölçüm boşluğu şeridi için).
 *  Yalnız ilk ve son dolu örnek ARASINDAKİ boşluklar «kesinti»dir; sondan sonrası «henüz ölçüm yok»tur, şerit çizilmez. */
export function boslukAraliklari(dizi: (number | null)[]): [number, number][] {
  let ilk = -1, son = -1;
  for (let i = 0; i < dizi.length; i++) if (dizi[i] !== null) { if (ilk < 0) ilk = i; son = i; }
  if (ilk < 0) return [];
  const out: [number, number][] = [];
  let s = -1;
  for (let i = ilk; i <= son; i++) {
    const bos = dizi[i] === null;
    if (bos && s < 0) s = i;
    if (!bos && s >= 0) { out.push([s, i - 1]); s = -1; }
  }
  return out;
}
/** Ardışık true aralıkları (aşım / kırpık şeritleri). */
export function ardisik(idx: boolean[]): [number, number][] {
  const out: [number, number][] = [];
  let s = -1;
  for (let i = 0; i < idx.length; i++) {
    if (idx[i] && s === -1) s = i;
    if ((!idx[i] || i === idx.length - 1) && s !== -1) { out.push([s, idx[i] ? i : i - 1]); s = -1; }
  }
  return out;
}
