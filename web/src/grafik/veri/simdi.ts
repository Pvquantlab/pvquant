/** «Şimdi» çıpası (D2 tek kaynak: sayfa t0 verir, bileşen hesaplamaz). Sınır indeksi = t0'ı geçmeyen son örnek. */
export function sinirIndeksi(zamanMs: number[], nowMs: number): number {
  let b = -1;
  for (let i = 0; i < zamanMs.length; i++) if (zamanMs[i] <= nowMs) b = i;
  return b;
}
/** Geçmiş/gelecek ayrımı — sınır örneği iki tarafta da yer alır (çizgi kopmaz). */
export function gecmisGelecek<T>(degerler: (T | null)[], sinir: number): { gecmis: (T | null)[]; gelecek: (T | null)[] } {
  return {
    gecmis: degerler.map((v, i) => (sinir >= 0 && i <= sinir ? v : null)),
    gelecek: degerler.map((v, i) => (i >= Math.max(sinir, 0) ? v : null)),
  };
}
