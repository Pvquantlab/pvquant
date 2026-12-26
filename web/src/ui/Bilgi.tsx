/** Açıklama düğmesi ve kutusu (rapor dili; Faz 1 25.12.2026, Faz 2'de ortak bileşen). Uzun açıklama sayfayı doldurmaz: ⓘ düğmesinin arkasında durur.
 *  Stil içe aktarılmaz; sınıflar ui.css'tedir (.ui-bilgi, .ui-kutu). */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** ⓘ düğmesi ve açıklama kutusu. Kutu gövdeye bağlanır; dışarı tıklama, Esc, kaydırma ve boyut değişimi kapatır. */
export function Bilgi({ etiket, baslik, genis = false, children }: { etiket: string; baslik: string; genis?: boolean; children: ReactNode }) {
  const [acik, setAcik] = useState(false); const [konum, setKonum] = useState<{ left: number; top: number } | null>(null);
  const dugme = useRef<HTMLButtonElement>(null); const kutu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!acik) { setKonum(null); return; }
    const b = dugme.current, k = kutu.current; if (!b || !k) return;
    const r = b.getBoundingClientRect(), g = k.offsetWidth, y = k.offsetHeight;
    const ust = r.bottom + 8 + y > window.innerHeight - 12 && r.top - 8 - y > 12 ? r.top - 8 - y : r.bottom + 8;
    setKonum({ left: Math.max(12, Math.min(r.left - 8, document.documentElement.clientWidth - g - 12)), top: Math.max(12, Math.min(ust, window.innerHeight - y - 12)) });
    const kapat = () => setAcik(false);
    const disari = (e: MouseEvent) => { const t = e.target as Node; if (!b.contains(t) && !k.contains(t)) kapat(); };
    const tus = (e: KeyboardEvent) => { if (e.key === "Escape") { kapat(); b.focus(); } };
    document.addEventListener("mousedown", disari); document.addEventListener("keydown", tus); window.addEventListener("scroll", kapat, { passive: true }); window.addEventListener("resize", kapat);
    return () => { document.removeEventListener("mousedown", disari); document.removeEventListener("keydown", tus); window.removeEventListener("scroll", kapat); window.removeEventListener("resize", kapat); };
  }, [acik]);
  return (
    <>
      <button ref={dugme} type="button" className="ui-bilgi" aria-label={etiket} aria-expanded={acik} onClick={(e) => { e.preventDefault(); setAcik(!acik); }}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.3" /><path d="M8 7.2v3.6" /><circle cx="8" cy="5" r=".5" className="nokta" /></svg>
      </button>
      {acik && createPortal(<div ref={kutu} className={`ui-kutu${genis ? " genis" : ""}`} role="dialog" aria-label={baslik} style={konum ?? { left: 0, top: 0, visibility: "hidden" }}><h3>{baslik}</h3>{children}</div>, document.body)}
    </>);
}
