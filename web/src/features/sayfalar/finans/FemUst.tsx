/** Faz 2 UX (02.12.2026) — üst bölge: başlık (22 px masaüstü), santral seçici, dönem adımlayıcı + tür, ayar menüsü (üretim kaynağı, satış pozisyonu, kapsam), durum hapı,
 *  dört sekme (role=tablist, ok tuşları, aria-selected). Kontroller mevcut duruma bağlı; dönem kontrolleri yalnız «Yarının riski» alanında (dönemden bağımsız) pasif. */
import { useEffect, useId, useRef, useState } from "react";
import type { FinansDonemTur, SantralKisa } from "../../../api/types";
import { TUR_AD, donemSecenekleri } from "../../../lib/donem";
import { PIYASA_TZ } from "../../../lib/takvim";
import { SEKMELER, type DurumHapi, type FemSekme } from "../../../lib/finansMetin";
import { SinifIsaretSatiri } from "../parcalar";   // YH-013
import { Secici } from "../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

export type FemAyar = { uretim: string | null; pozisyon: "program" | "uretim"; kapsam: "santral" | "portfoy" };
type Props = {
  plantId: string; santraller: SantralKisa[]; onSantral?: (id: string) => void;
  tur: FinansDonemTur; kod: string; onTur: (t: FinansDonemTur) => void; onKod: (k: string) => void; donemAraligi: string | null;
  ayar: FemAyar; onAyar: (a: Partial<FemAyar>) => void;
  sekme: FemSekme; onSekme: (s: FemSekme) => void; hap: DurumHapi; onHap: () => void; panelId: string;
};
// YH-003: ayar seçeneğinin adı kaynaktan bağımsızdır («tesis ölçümü»); fiilî kaynak hesabın veri kaynağı satırında yazar
const URETIM_AD: Record<string, string> = { "": "Santral ayarı", scada: "Tesis ölçümü (geçici)", sayac: "Sayaç, yüklü saatlerde (geçici)" };
const POZISYON_AD = { program: "Satış programa eşit (santral ayarı)", uretim: "Üretildiği kadar satış (senaryo)" } as const;

export function FemUst(p: Props) {
  // T4.5-C (F-16): seçenekler santralin dilimindeki «bugün»den (portföy görünümünde piyasa dilimi); cihazın saat dilimi listeyi değiştirmez
  const tz = p.ayar.kapsam === "portfoy" ? PIYASA_TZ : (p.santraller.find((x) => x.id === p.plantId)?.tz || PIYASA_TZ);
  const secenekler = donemSecenekleri(p.tur, new Date(), tz); const i = secenekler.findIndex((s) => s.kod === p.kod);
  const etiket = secenekler[i]?.etiket ?? p.kod;
  const donemsiz = p.sekme === "risk";
  const [menu, setMenu] = useState(false); const menuRef = useRef<HTMLDivElement>(null); const dugmeRef = useRef<HTMLButtonElement>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]); const uid = useId();
  useEffect(() => {
    if (!menu) return;
    const kapat = (e: MouseEvent) => { if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(false); };
    const tus = (e: KeyboardEvent) => { if (e.key === "Escape") { setMenu(false); dugmeRef.current?.focus(); } };
    document.addEventListener("mousedown", kapat); document.addEventListener("keydown", tus);
    return () => { document.removeEventListener("mousedown", kapat); document.removeEventListener("keydown", tus); };
  }, [menu]);
  const sekmeTus = (e: React.KeyboardEvent, idx: number) => {
    const n = SEKMELER.length; let h = idx;
    if (e.key === "ArrowRight") h = (idx + 1) % n; else if (e.key === "ArrowLeft") h = (idx - 1 + n) % n; else if (e.key === "Home") h = 0; else if (e.key === "End") h = n - 1; else return;
    e.preventDefault(); p.onSekme(SEKMELER[h].kod); tabRefs.current[h]?.focus();
  };
  const ayarOzet = [URETIM_AD[p.ayar.uretim ?? ""] !== "Santral ayarı" ? `üretim: ${URETIM_AD[p.ayar.uretim ?? ""]}` : null, p.ayar.pozisyon !== "program" ? "senaryo: üretildiği kadar satış" : null, p.ayar.kapsam === "portfoy" ? "portföy" : null].filter(Boolean).join("; ");
  return (
    <header className="fem-bas">
      <div className="fem-bas-sira">
        <h1 className="fem-baslik">Finansal etki</h1>
        <div className="fem-kontroller">
          {p.santraller.length > 1 && p.onSantral ? <Secici className="girdi fem-secici" value={p.plantId} onChange={(e) => p.onSantral!(e.target.value)} aria-label="Santral" disabled={p.ayar.kapsam === "portfoy"}>{p.santraller.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Secici>
            : <span className="fem-secici fem-secici-metin">{p.santraller.find((s) => s.id === p.plantId)?.name ?? "Santral"}</span>}
          <div className={`fem-donem${donemsiz ? " pasif" : ""}`} role="group" aria-label="Dönem" title={donemsiz ? "Yarının riski seçili dönemden bağımsızdır (yarın ve sonraki günler)." : undefined}>
            <button type="button" className="fem-donem-ok" aria-label="Önceki dönem" disabled={donemsiz || i < 0 || i >= secenekler.length - 1} onClick={() => p.onKod(secenekler[i + 1].kod)}>‹</button>
            <Secici className="girdi fem-donem-ad" value={p.kod} onChange={(e) => p.onKod(e.target.value)} aria-label="Dönem" disabled={donemsiz}>{secenekler.map((s) => <option key={s.kod} value={s.kod}>{s.etiket}</option>)}{i < 0 && <option value={p.kod}>{etiket}</option>}</Secici>
            <button type="button" className="fem-donem-ok" aria-label="Sonraki dönem" disabled={donemsiz || i <= 0} onClick={() => p.onKod(secenekler[i - 1].kod)}>›</button>
            <Secici className="girdi fem-donem-tur" value={p.tur} onChange={(e) => p.onTur(e.target.value as FinansDonemTur)} aria-label="Dönem türü" disabled={donemsiz}>{(Object.keys(TUR_AD) as FinansDonemTur[]).map((t) => <option key={t} value={t}>{TUR_AD[t]}</option>)}</Secici>
          </div>
          <div className="fem-acilir" ref={menuRef}>
            <button ref={dugmeRef} type="button" className="dugme fem-ayar-dugme" aria-haspopup="menu" aria-expanded={menu} aria-controls={`${uid}-menu`} onClick={() => setMenu((v) => !v)}>Görünüm ve girdiler{ayarOzet ? <span className="fem-ayar-ozet"> ({ayarOzet})</span> : null}</button>
            {menu && <div id={`${uid}-menu`} className="fem-menu" role="menu" aria-label="Görünüm ve girdiler">
              <div className="fem-menu-grup" role="group" aria-label="Kapsam"><button type="button" role="menuitemradio" aria-checked={p.ayar.kapsam === "santral"} onClick={() => { p.onAyar({ kapsam: "santral" }); }}>Santral</button>
                <a role="menuitem" href="#portfoyler" className="fem-menu-baglanti">Portföy sonucunu Portföy sayfasında aç</a></div>{/* Faz 3 tur 2 P7 (03 §2.2): portföy finansının tek evi Portföy sayfası; FEM santral kapsamında kalır */}
              <div className="fem-menu-grup" role="group" aria-label="Gerçekleşen üretimin kaynağı"><span className="fem-menu-bas">Gerçekleşen üretimin kaynağı</span>{Object.entries(URETIM_AD).map(([k, ad]) => <button key={k} type="button" role="menuitemradio" aria-checked={(p.ayar.uretim ?? "") === k} onClick={() => p.onAyar({ uretim: k || null })}>{ad}</button>)}</div>
              <div className="fem-menu-grup" role="group" aria-label="Satış pozisyonu"><span className="fem-menu-bas">Satış pozisyonu</span>{(Object.keys(POZISYON_AD) as (keyof typeof POZISYON_AD)[]).map((k) => <button key={k} type="button" role="menuitemradio" aria-checked={p.ayar.pozisyon === k} onClick={() => p.onAyar({ pozisyon: k })}>{POZISYON_AD[k]}</button>)}</div>
              <p className="fem-menu-not">Geçici görünümler kaydedilmez; sayaç sayfasındaki kalıcı seçim değişmez.</p>
            </div>}
          </div>
          <button type="button" className={`fem-durum-hap ${p.hap.tur}`} onClick={p.onHap} title="Mutabakat sekmesine gider"><span className="fem-durum-nokta" aria-hidden="true" />{p.hap.metin}</button>
        </div>
      </div>
      <p className={`fem-bas-alt${donemsiz ? "" : " donemli"}`}>{donemsiz ? "Yarın ve sonraki günler; seçili dönemden bağımsız." : <>{etiket}{p.donemAraligi ? <span className="soluk">, {p.donemAraligi}</span> : null}</>}</p>
      {/* YH-013: santral sınıfı işareti — tutarlar gerçek yükümlülük gibi okunmasın (yalnız santral kapsamında; portföy birden çok santrali toplar) */}
      {p.ayar.kapsam === "santral" && <SinifIsaretSatiri sinif={p.santraller.find((x) => x.id === p.plantId)?.sinif} />}
      <div className="fem-sekmeler" role="tablist" aria-label="Finansal etki alanları">
        {SEKMELER.map((t, idx) => <button key={t.kod} ref={(el) => { tabRefs.current[idx] = el; }} type="button" role="tab" id={`${uid}-tab-${t.kod}`} aria-selected={p.sekme === t.kod} aria-controls={p.panelId} tabIndex={p.sekme === t.kod ? 0 : -1} onClick={() => p.onSekme(t.kod)} onKeyDown={(e) => sekmeTus(e, idx)}>
          <span className="fem-sekme-ad">{t.ad}</span><span className="fem-sekme-soru">{t.soru}</span></button>)}
      </div>
    </header>);
}
