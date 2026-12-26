/** Açılır liste (rapor dili; Faz 1 25.12.2026, Faz 2'de ortak bileşen): yerel <select> penceresinin yerine çizilen seçim bileşeni.
 *  ARIA: yalnız-seçim birleşik kutusu — düğme role="combobox" + aria-activedescendant, menü role="listbox", seçenek role="option".
 *  Menü sayfa gövdesine bağlanır (kart ve kaydırma kapsayıcıları kırpamaz), altta yer yoksa yukarı açılır.
 *  Klavye ve yerleşim mantığı saftır ve Node'da sınanır: acilirHesap.ts (acilirTus, acilirYaziyla, acilirKonum).
 *  Stil içe aktarılmaz; sınıflar ui.css'tedir (.ui-acilir, .ui-menu). */
import { useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent as ReactTusOlayi } from "react";
import { createPortal } from "react-dom";
import { acilirKonum, acilirTus, acilirYaziyla, type AcilirDurum, type AcilirSecenek } from "./acilirHesap";

const KAPALI: AcilirDurum = { acik: false, etkin: -1 };
const YAZI_ARASI_MS = 600;

export function Acilir({ value, onChange, secenekler, "aria-label": etiket, "aria-labelledby": etiketliyen, "aria-describedby": aciklayan, "aria-required": zorunlu, id, className, style, disabled, hatali, title }: {
  value: string; onChange: (deger: string) => void; secenekler: AcilirSecenek[];
  /** erişilebilir ad: aria-label ya da aria-labelledby; ikisi de yoksa saran <label> adı verir (düğme etiketlenebilir öğedir) */
  "aria-label"?: string; "aria-labelledby"?: string; "aria-describedby"?: string; "aria-required"?: boolean;
  id?: string; className?: string; style?: CSSProperties; disabled?: boolean; hatali?: boolean; title?: string }) {
  const kimlik = useId(); const menuId = `${kimlik}menu`;
  const dugme = useRef<HTMLButtonElement>(null); const menu = useRef<HTMLDivElement>(null);
  const yazi = useRef({ metin: "", an: 0 });
  const [d, setD] = useState<AcilirDurum>(KAPALI);
  const [konum, setKonum] = useState<CSSProperties | null>(null);
  const secili = secenekler.findIndex((s) => s.deger === value);

  // yerleşim: açılınca ve sayfa kaydıkça / boyut değişince; düğme görünür alandan çıkarsa kapanır
  useEffect(() => {
    if (!d.acik) { setKonum(null); return; }
    const yerlestir = () => {
      const b = dugme.current, m = menu.current; if (!b || !m) return;
      const r = b.getBoundingClientRect();
      if (r.bottom < 0 || r.top > window.innerHeight) { setD(KAPALI); return; }
      const k = acilirKonum(r, { genislik: document.documentElement.clientWidth, yukseklik: window.innerHeight }, { genislik: m.offsetWidth, dogalYukseklik: m.scrollHeight + 2 });
      setKonum({ left: k.left, top: k.top, minWidth: k.minWidth, maxHeight: k.maxHeight });
    };
    const kaydir = (e: Event) => { if (e.target !== menu.current) yerlestir(); };
    const disari = (e: MouseEvent) => {
      const t = e.target as Element;
      if (dugme.current?.contains(t) || menu.current?.contains(t)) return;
      const et = t.closest?.("label"); if (et && dugme.current && et.contains(dugme.current)) return;   // etiket tıklaması düğmeye ayrıca iletilir; iki kez aç-kapa olmasın
      setD(KAPALI);
    };
    yerlestir();
    window.addEventListener("scroll", kaydir, { passive: true, capture: true }); window.addEventListener("resize", yerlestir); document.addEventListener("mousedown", disari);
    return () => { window.removeEventListener("scroll", kaydir, { capture: true }); window.removeEventListener("resize", yerlestir); document.removeEventListener("mousedown", disari); };
  }, [d.acik]);

  // klavyeyle gezilen seçenek menünün görünür bölümünde kalır
  useEffect(() => {
    const m = menu.current, el = m?.querySelector<HTMLElement>(`[data-i="${d.etkin}"]`); if (!m || !el) return;
    if (el.offsetTop < m.scrollTop) m.scrollTop = el.offsetTop - 4;
    else if (el.offsetTop + el.offsetHeight > m.scrollTop + m.clientHeight) m.scrollTop = el.offsetTop + el.offsetHeight - m.clientHeight + 4;
  }, [d.etkin, konum]);

  const sec = (i: number) => {
    const s = secenekler[i]; if (!s || s.pasif) return;
    setD(KAPALI); dugme.current?.focus();
    if (s.deger !== value) onChange(s.deger);
  };
  const ilkEtkin = () => acilirTus(KAPALI, "Enter", secenekler, secili).etkin;
  const tus = (e: ReactTusOlayi<HTMLButtonElement>) => {
    if (e.key.length === 1 && e.key !== " " && !e.ctrlKey && !e.metaKey && !e.altKey) {   // yazarak atlama
      const an = Date.now(); yazi.current = { metin: an - yazi.current.an > YAZI_ARASI_MS ? e.key : yazi.current.metin + e.key, an };
      setD({ acik: true, etkin: acilirYaziyla(secenekler, d.acik ? d.etkin : secili, yazi.current.metin) }); e.preventDefault(); return;
    }
    const s = acilirTus(d, e.key, secenekler, secili);
    if (s.engelle) { e.preventDefault(); if (e.key === "Escape") e.stopPropagation(); }
    if (s.sec !== undefined) sec(s.sec); else if (s.acik !== d.acik || s.etkin !== d.etkin) setD({ acik: s.acik, etkin: s.etkin });
  };

  const bloklar: { grup?: string; ogeler: { s: AcilirSecenek; i: number }[] }[] = [];
  secenekler.forEach((s, i) => { const son = bloklar[bloklar.length - 1]; if (son && son.grup === s.grup) son.ogeler.push({ s, i }); else bloklar.push({ grup: s.grup, ogeler: [{ s, i }] }); });
  const secenekCiz = ({ s, i }: { s: AcilirSecenek; i: number }) => (
    <div key={s.deger} id={`${kimlik}s${i}`} data-i={i} role="option" aria-selected={i === secili} aria-disabled={s.pasif || undefined}
      className={`ui-menu-secenek${i === secili ? " secili" : ""}${i === d.etkin ? " etkin" : ""}`}
      onMouseMove={() => { if (!s.pasif && d.etkin !== i) setD({ acik: true, etkin: i }); }} onClick={() => sec(i)}>
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.2 8.4 6.5 11.6 12.8 4.6" /></svg><span>{s.etiket}</span>
    </div>);

  return (
    <>
      <button ref={dugme} type="button" id={id} className={`ui-girdi ui-acilir${hatali ? " hatali" : ""}${className ? ` ${className}` : ""}`} style={style} disabled={disabled} title={title}
        role="combobox" aria-haspopup="listbox" aria-expanded={d.acik} aria-controls={menuId} aria-label={etiket} aria-labelledby={etiketliyen} aria-describedby={aciklayan} aria-required={zorunlu || undefined} aria-activedescendant={d.acik && d.etkin >= 0 ? `${kimlik}s${d.etkin}` : undefined}
        onClick={() => setD(d.acik ? KAPALI : { acik: true, etkin: ilkEtkin() })} onKeyDown={tus}
        onKeyUp={(e) => { if (e.key === " ") e.preventDefault(); }}   // boşluk tuşu ayrıca tıklama üretmesin
        onBlur={(e) => { if (d.acik && !menu.current?.contains(e.relatedTarget as Node | null)) setD(KAPALI); }}>
        <span className="ui-acilir-deger">{secili >= 0 ? secenekler[secili].etiket : ""}</span>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 3.5 10.5 8 6 12.5" /></svg>
      </button>
      {d.acik && createPortal(
        <div ref={menu} id={menuId} className="ui-menu" role="listbox" aria-label={etiket} style={konum ?? { left: 0, top: 0, visibility: "hidden" }} onMouseDown={(e) => e.preventDefault()}>
          {bloklar.map((b, n) => b.grup
            ? <div key={`g${n}`} className="ui-menu-grup" role="group" aria-labelledby={`${kimlik}g${n}`}><div className="ui-menu-grup-ad" id={`${kimlik}g${n}`}>{b.grup}</div>{b.ogeler.map(secenekCiz)}</div>
            : b.ogeler.map(secenekCiz))}
        </div>, document.body)}
    </>);
}
