/** E10 (K2 Teal direktifi): sayfa çıpası t0 = şimdi saat tabanı, bir kez değil — dakikalık zamanlayıcı ve görünürlük değişiminde yenilenir
 *  (saat değişmediyse aynı değer kalır; bağımlı useMemo'lar boşuna yeniden kurulmaz). */
import { useEffect, useState } from "react";
import { t0Hesapla } from "../features/sayfalar/tahminPencere";

export function useT0(): number {
  const [t0, setT0] = useState(() => t0Hesapla(Date.now()));
  useEffect(() => {
    const yenile = () => setT0((e) => { const y = t0Hesapla(Date.now()); return y === e ? e : y; });
    const z = setInterval(yenile, 60_000);
    document.addEventListener("visibilitychange", yenile);
    return () => { clearInterval(z); document.removeEventListener("visibilitychange", yenile); };
  }, []);
  return t0;
}
