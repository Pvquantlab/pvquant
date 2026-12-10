/** Faz 3 tur 2 P7 — grafik ortak parçaları: kapsayıcı genişliği (ResizeObserver; geometri kaptan kurulur), görünür «Değerleri tablo olarak göster» düğmesiyle
 *  açılan veri tablosu (ZR-26: yığılmış tabloda her değer hücresinde sütun adı `data-etiket`). Renk literal yok; grafik hücreleri sekme durağı değil. */
import { useEffect, useState, type ReactNode, type RefObject } from "react";
import { eksenTavani } from "../../../../lib/portfoyMetin";

/** Kapsayıcı genişliği (CSS px); ilk ölçümden önce `varsayilan`. */
export function useKapGenisligi<T extends HTMLElement>(ref: RefObject<T | null>, varsayilan = 720): number {
  const [w, setW] = useState(varsayilan);
  useEffect(() => {
    const el = ref.current; if (!el) return;
    const oku = () => { const g = Math.round(el.getBoundingClientRect().width); if (g > 0) setW(g); };
    oku();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(oku); ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}
/** Eksen tavanı: 1–1,2–1,5–2–2,5–3–4–5–6–8–10 × 10ⁿ (prototipteki merdiven; eksenTavani'nin ince hâli). */
export function yuvarlakTavan(v: number): number {
  if (!Number.isFinite(v) || v <= 0) return eksenTavani(v);
  const b = 10 ** Math.floor(Math.log10(v)); const n = v / b;
  return ([1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((k) => n <= k) ?? 10) * b;
}
/** Grafiğin değerleri: görünür düğme (summary) → yığılmış tablo; ekran okuyucu için grafik `aria-describedby` ile buna bağlanır. */
export function VeriTablosu({ id, baslik, kolonlar, satirlar, toplam }: { id: string; baslik: string; kolonlar: string[]; satirlar: ReactNode[][]; toplam?: ReactNode[] }) {
  return (
    <details className="pf-ayrinti pf-veri-ac">
      <summary>Değerleri tablo olarak göster<span className="pf-not">{baslik}</span></summary>
      <div className="pf-ic"><div className="grafik-kaydir">
        <table id={id} className="veri sayisal pf-tablo yigin"><caption className="gorsel-gizli">{baslik}</caption>
          <thead><tr>{kolonlar.map((k, i) => <th key={k} style={i === 0 ? { textAlign: "left" } : undefined}>{k}</th>)}</tr></thead>
          <tbody>
            {satirlar.map((r, i) => <tr key={i}>{r.map((h, j) => <td key={j} data-etiket={j > 0 ? kolonlar[j] : undefined} style={j === 0 ? { textAlign: "left" } : undefined}>{h}</td>)}</tr>)}
            {toplam && <tr className="toplam">{toplam.map((h, j) => <td key={j} data-etiket={j > 0 ? kolonlar[j] : undefined} style={j === 0 ? { textAlign: "left" } : undefined}>{h}</td>)}</tr>}
          </tbody></table>
      </div></div>
    </details>);
}
export const saatEtiketi = (iso: string): string => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? iso : `${String(d.getHours()).padStart(2, "0")}:00`; };
