import { useEffect, useRef, useState } from "react";
import { BOLUMLER, YONTEM_BOLUMLERI, FIYAT_BOLUMLERI } from "./bolumler";
import { CAGRI_KISA } from "./eylem";
import type { Kip } from "./UstCubuk";

/** Kipe göre çubuk: çapa listesi, künye adı ve künyenin hedefi. */
const CUBUK = {
  ana: { bolumler: BOLUMLER, ad: "Üretim tahmini", kunye: "#icerik" },
  yontem: { bolumler: YONTEM_BOLUMLERI, ad: "Yöntem", kunye: "/yontem" },
  fiyatlandirma: { bolumler: FIYAT_BOLUMLERI, ad: "Fiyatlandırma", kunye: "/fiyatlandirma" },
} as const satisfies Record<Kip, { bolumler: readonly (readonly [string, string])[]; ad: string; kunye: string }>;

/** Alt gezinme çubuğu (29.12.2026 Solargis katmanı): referansın ürün sayfalarındaki ikinci çubuk — beyaz, 52 px, altında
 *  1 px çizgi; solda sayfa künyesi (marka ve sayfa adı tek taban çizgisinde, bağlantılarla aynı dikey eksende), sağda bölüm çapaları ve çağrı. Üst çubuk kaydırınca gider; bu çubuk sayfanın üstüne
 *  yapışır (≥ 1024 px). Dar ekranda gizlenir: orada üst çubuk yapışıktır ve çapalar çekmecededir.
 *  Scroll-spy aktif bölümü turuncu işaretler. IO yoksa işaretleme yapılmaz ve çubuk düz bağlantı listesi gibi davranır. */
export function BolumCubugu({ kip }: { kip: Kip }) {
  const { bolumler, ad, kunye } = CUBUK[kip];
  const [aktif, setAktif] = useState<string | null>(null);
  const kutu = useRef<HTMLElement>(null);
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const kimlikler = bolumler.map(([id]) => id as string);
    const hedefler = kimlikler.map((id) => document.getElementById(id)).filter((e): e is HTMLElement => e !== null);
    // Bantta olanlar kümede tutulur (IO yalnız DEĞİŞEN girdileri bildirir); aktif = kümedekilerin belge sırasında SONUNCUSU.
    const bantta = new Set<string>();
    const io = new IntersectionObserver(
      (girdiler) => {
        for (const g of girdiler) {
          if (g.isIntersecting) bantta.add(g.target.id);
          else bantta.delete(g.target.id);
        }
        const sirali = kimlikler.filter((id) => bantta.has(id));
        if (sirali.length > 0) setAktif(sirali[sirali.length - 1]);
        // sayfa başına dönüldüyse (hiçbir bölüm bantta değil) eski işaret asılı kalmasın
        else if (window.scrollY < 300) setAktif(null);
      },
      { rootMargin: "-76px 0px -55% 0px", threshold: 0 },   // 52 px çubuk + pay
    );
    hedefler.forEach((e) => io.observe(e));
    return () => io.disconnect();
  }, [bolumler]);
  return (
    <nav ref={kutu} className="vt-altnav" aria-label="Sayfa bölümleri">
      <div className="vt-kap vt-altnav__ic">
        <a className="vt-altnav__kunye" href={kunye}>
          <span className="vt-altnav__ust">PVQuant</span>
          <span className="vt-altnav__ad">{ad}</span>
        </a>
        <ul role="list" className="vt-altnav__liste">
          {bolumler.map(([id, bolumAdi]) => (
            <li key={id}>
              <a className="vt-altnav__bag" href={`#${id}`} aria-current={aktif === id ? "true" : undefined}>{bolumAdi}</a>
            </li>
          ))}
          <li><a className="vt-altnav__bag vt-altnav__bag--eylem" href={kip === "ana" ? "#basla" : "/#basla"}>{CAGRI_KISA}</a></li>
        </ul>
      </div>
    </nav>
  );
}
