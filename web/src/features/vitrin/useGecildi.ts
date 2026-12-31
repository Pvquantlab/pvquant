import { useEffect, useState } from "react";

/** Sayfanın ilk bölümü (ana sayfada hero, alt sayfalarda sayfa başı) yukarıdan çıktı mı? Üst çubuk ve bölüm şeridi bu TEK
 *  işarete bağlanır: geçilmeden üst çubuk, geçilince şerit görünür; ikisi aynı anda görünmez. Pay şeridin boyudur (54 px):
 *  ilk bölümün altı şeridin altına girince döner. IO yoksa (ya da betik çalışmıyorsa) hep `false`: üst çubuk yerinde kalır. */
export function useGecildi(): boolean {
  const [gecti, setGecti] = useState(false);
  useEffect(() => {
    const ilk = document.getElementById("icerik")?.firstElementChild;
    if (!ilk || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((g) => setGecti(!g[g.length - 1].isIntersecting), { rootMargin: "-54px 0px 0px 0px" });
    io.observe(ilk);
    return () => io.disconnect();
  }, []);
  return gecti;
}
