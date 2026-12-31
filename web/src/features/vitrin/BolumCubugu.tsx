import { useEffect, useRef, useState, type Ref } from "react";
import { BOLUMLER, YONTEM_BOLUMLERI, FIYAT_BOLUMLERI, etkinBolum, gecilenBolum, ilerleme } from "./bolumler";
import { CAGRI_KISA } from "./eylem";
import { useGecildi } from "./useGecildi";
import type { Kip } from "./UstCubuk";

/** Kipe göre şerit: çapa listesi ve marka imzasındaki sayfa adı. */
const CUBUK = {
  ana: { bolumler: BOLUMLER, ad: "Üretim Tahmini" },
  yontem: { bolumler: YONTEM_BOLUMLERI, ad: "Yöntem" },
  fiyatlandirma: { bolumler: FIYAT_BOLUMLERI, ad: "Fiyatlandırma" },
} as const satisfies Record<Kip, { bolumler: readonly (readonly [string, string])[]; ad: string }>;

/** Ekrandaki konuma göre geçilmiş son bölüm (bölüm bandı boşken işaret buna düşer). */
const gecilen = (bolumler: readonly (readonly [string, string])[]) => gecilenBolum(bolumler.map(([id]) => [id, document.getElementById(id)?.getBoundingClientRect().top ?? Infinity]));

/** Şeridin çizimi (durumsuz): `acik` değilken `inert` — CSS bu özniteliğe bakarak şeridi yukarı çeker ve gizler, odak düşmez.
 *  Sol: marka imzası (PVQuant | sayfa adı; sayfa başına götürür). Orta: bölüm çapaları, etkin olan `aria-current="location"`.
 *  Sağ: tek çağrı. Alt kenar: okuma ilerleme çizgisi (genişliği `--vt-ilerleme` ile, betikten). */
export function BolumSeridi({ kip, acik, aktif, kutu }: { kip: Kip; acik: boolean; aktif: string | null; kutu?: Ref<HTMLElement> }) {
  const { bolumler, ad } = CUBUK[kip];
  return (
    <nav ref={kutu} className="vt-altnav" aria-label="Sayfa bölümleri" inert={!acik}>
      <div className="vt-kap vt-altnav__ic">
        <a className="vt-imza" href="#icerik" aria-label={`PVQuant ${ad}: sayfa başına dön`}>
          <span className="vt-imza__marka"><b>PV</b>Quant</span>
          <i className="vt-imza__ayrac" aria-hidden="true" />
          <span className="vt-imza__ad">{ad}</span>
        </a>
        <ul role="list" className="vt-altnav__liste">
          {bolumler.map(([id, bolumAdi]) => (
            <li key={id}>
              <a className="vt-altnav__bag" href={`#${id}`} data-ad={bolumAdi} aria-current={aktif === id ? "location" : undefined}>{bolumAdi}</a>
            </li>
          ))}
        </ul>
        <a className="vt-dugme vt-dugme--ana vt-altnav__eylem" href={kip === "ana" ? "#basla" : "/#basla"}>{CAGRI_KISA}</a>
      </div>
      <i className="vt-altnav__ilerleme" aria-hidden="true" />
    </nav>
  );
}

/** Akıllı bölüm şeridi (31.12.2026): sayfa tepedeyken GİZLİDİR; ilk bölüm (hero / sayfa başı) geçilince üst çubuk yukarı
 *  çekilir ve bu şerit en tepede açılır (`position: fixed` + `transform`: sayfa içeriği kıpırdamaz). Ekranda hiçbir an iki
 *  marka ya da iki çağrı düğmesi olmaz. Tepeye dönülünce şerit gizlenir, üst çubuk geri gelir.
 *  Scroll-spy etkin bölümü işaretler ve dar ekranda görünür alana kaydırır (yalnız yatay; sayfayı oynatmaz). IO yoksa şerit
 *  hiç açılmaz, üst çubuk yapışık kalır. Hareket azaltma tercihinde geçişler anlıktır (vitrin.css) ve kaydırma yumuşatılmaz. */
export function BolumCubugu({ kip }: { kip: Kip }) {
  const { bolumler } = CUBUK[kip];
  const acik = useGecildi();
  const [aktif, setAktif] = useState<string | null>(null);
  const kutu = useRef<HTMLElement>(null);
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const kimlikler = bolumler.map(([id]) => id as string);
    // Bantta olanlar kümede tutulur (IO yalnız DEĞİŞEN girdileri bildirir); aktif = kümedekilerin belge sırasında SONUNCUSU.
    const bantta = new Set<string>();
    const io = new IntersectionObserver(
      (girdiler) => {
        for (const g of girdiler) {
          if (g.isIntersecting) bantta.add(g.target.id);
          else bantta.delete(g.target.id);
        }
        // bant boşsa (anlık sıçrama, son bölümden sonrası, sayfa başı) işaret geçilmiş son bölüme düşer: eski işaret asılı kalmaz
        setAktif(etkinBolum(kimlikler, bantta) ?? gecilen(bolumler));
      },
      { rootMargin: "-76px 0px -55% 0px", threshold: 0 },   // 54 px şerit + pay
    );
    for (const id of kimlikler) { const e = document.getElementById(id); if (e) io.observe(e); }
    return () => io.disconnect();
  }, [bolumler]);
  useEffect(() => {
    // okuma ilerlemesi: kaydırma olayı pasif dinlenir, kare başına bir kez yazılır (React durumu değil, CSS değişkeni)
    let kare = 0;
    const yaz = () => { kare = 0; kutu.current?.style.setProperty("--vt-ilerleme", ilerleme(window.scrollY, document.documentElement.scrollHeight - window.innerHeight).toFixed(4)); };
    const iste = () => { if (!kare) kare = requestAnimationFrame(yaz); };
    yaz();
    window.addEventListener("scroll", iste, { passive: true });
    window.addEventListener("resize", iste);
    return () => { cancelAnimationFrame(kare); window.removeEventListener("scroll", iste); window.removeEventListener("resize", iste); };
  }, []);
  useEffect(() => {
    // dar ekran: etkin çapa listenin görünür alanına ortalanır (yalnız listenin yatay kaydırması)
    const bag = kutu.current?.querySelector<HTMLElement>("[aria-current]"), liste = bag?.closest("ul");
    if (!bag || !liste || liste.scrollWidth <= liste.clientWidth) return;
    const b = bag.getBoundingClientRect(), l = liste.getBoundingClientRect();
    liste.scrollTo({ left: liste.scrollLeft + b.left - l.left - (l.width - b.width) / 2, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [aktif]);
  // şerit kapanınca işaret sıfırlanır; açılırken IO haber vermediyse (tepeden sayfa sonuna sıçrama) konumdan okunur
  useEffect(() => { setAktif((a) => (acik ? a ?? gecilen(bolumler) : null)); }, [acik, bolumler]);
  return <BolumSeridi kip={kip} acik={acik} aktif={aktif} kutu={kutu} />;
}
