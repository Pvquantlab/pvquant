/** P6 V2 — portföy paketi alanının kancaları: tek uçtan okuma (altı durum) ve yazma işlemi sarmalayıcısı. Bileşen içermez. */
import { useCallback, useEffect, useRef, useState } from "react";
import { hataDurumu, YUKLENIYOR, type Yuk } from "../../../../lib/p6";

export type Kayit = { tur: "tamam" | "hata"; metin: string } | null;
const durumKodu = (e: unknown): number | undefined => { const d = (e as { durum?: unknown } | null)?.durum; return typeof d === "number" ? d : undefined; };
export const hataMesaji = (e: unknown): string => { const y = hataDurumu<never>(durumKodu(e), e instanceof Error ? e.message : null); return y.durum === "hazir" || y.durum === "yukleniyor" ? "" : y.mesaj; };

/** Tek uçtan okuma. Bağımlılık değişince yeniden ister; geç gelen eski yanıt yeni seçimin üzerine yazılmaz. */
export function useP6<T>(al: () => Promise<T>, bagimlilik: readonly unknown[]): [Yuk<T>, () => void] {
  const [yuk, setYuk] = useState<Yuk<T>>(YUKLENIYOR); const [sayac, setSayac] = useState(0); const sira = useRef(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const getir = useCallback(al, bagimlilik);
  useEffect(() => {
    const benim = ++sira.current; setYuk(YUKLENIYOR);
    getir().then((veri) => { if (benim === sira.current) setYuk({ durum: "hazir", veri }); },
      (e: unknown) => { if (benim === sira.current) setYuk(hataDurumu<T>(durumKodu(e), e instanceof Error ? e.message : null)); });
  }, [getir, sayac]);
  return [yuk, useCallback(() => setSayac((n) => n + 1), [])];
}

/** Yazma işlemi sarmalayıcısı: meşgul durumu, başarı ve sunucunun gerekçesiyle hata. Aynı düğmeye ikinci basış işlem sürerken yok sayılır. */
export function useIslem(): { mesgul: boolean; kayit: Kayit; calistir: (is: () => Promise<string>) => void; temizle: () => void } {
  const [mesgul, setMesgul] = useState(false); const [kayit, setKayit] = useState<Kayit>(null); const kilit = useRef(false);
  const calistir = useCallback((is: () => Promise<string>) => {
    if (kilit.current) return;
    kilit.current = true; setMesgul(true); setKayit(null);
    is().then((metin) => setKayit({ tur: "tamam", metin }), (e: unknown) => setKayit({ tur: "hata", metin: hataMesaji(e) })).finally(() => { kilit.current = false; setMesgul(false); });
  }, []);
  return { mesgul, kayit, calistir, temizle: useCallback(() => setKayit(null), []) };
}
