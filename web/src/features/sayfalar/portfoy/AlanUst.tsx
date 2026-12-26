/** Üst şerit (FemUst'tan genelleştirilmiş, dört alanda ortak): «Portföy» h1 22 px, türe göre gruplu portföy seçici (role=menu, ok tuşları, Escape → düğmeye dönüş),
 *  dönem adımlayıcı (Risk ve program'da pasif: «Yarın, 4 Ara»), tek durum hapı, Varsayımlar, role=tablist dört alan (ok tuşları, Home/End); altında sorumluluk satırı. */
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import type { FinansDonemTur, PortfoyKisa } from "../../../api/types";
import { TUR_AD as DONEM_TUR_AD, donemSecenekleri } from "../../../lib/donem";
import { SEKMELER, TUR_GRUP_AD, TUR_KISA, TUR_KURALI, gunKisa, sorumlulukCumlesi, turSinifi, uyeOzeti, type DurumHapi, type PortfoySekme, type TurSinifi } from "../../../lib/portfoyMetin";
import { sayiTr } from "../parcalar";
import { Secici } from "../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

type Props = {
  liste: PortfoyKisa[]; secili: PortfoyKisa | null; onSecili: (id: string) => void; onYeniPortfoy: (acanId: string) => void; yazabilir: boolean;
  tur: FinansDonemTur; kod: string; onTur: (t: FinansDonemTur) => void; onKod: (k: string) => void; yarinGun: string | null;
  sekme: PortfoySekme; onSekme: (s: PortfoySekme) => void; hap: DurumHapi; onHap: () => void; panelId: string;
  mw: number | null; santral: number | null; katilimci: number | null; sorumlu: string | null; varsayimlar: ReactNode;
};
export function AlanUst(p: Props) {
  const secenekler = donemSecenekleri(p.tur); const i = secenekler.findIndex((s) => s.kod === p.kod);
  const donemsiz = p.sekme === "risk"; const uid = useId();
  const [menu, setMenu] = useState<"portfoy" | "ayar" | null>(null);
  const menuRef = useRef<HTMLDivElement>(null); const pfDugme = useRef<HTMLButtonElement>(null); const ayarDugme = useRef<HTMLButtonElement>(null); const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => {
    if (!menu) return;
    const kapat = (e: MouseEvent) => { if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenu(null); };
    const tus = (e: KeyboardEvent) => {
      if (e.key === "Escape") { const d = menu === "portfoy" ? pfDugme.current : ayarDugme.current; setMenu(null); d?.focus(); return; }
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && menuRef.current) { const f = [...menuRef.current.querySelectorAll<HTMLElement>(".pf-menu .pf-secenek")]; if (!f.length) return; const k = f.indexOf(document.activeElement as HTMLElement); f[(k + (e.key === "ArrowDown" ? 1 : -1) + f.length) % f.length].focus(); e.preventDefault(); }
    };
    document.addEventListener("mousedown", kapat); document.addEventListener("keydown", tus);
    if (menu === "portfoy") menuRef.current?.querySelector<HTMLElement>(".pf-menu .pf-secenek")?.focus();
    return () => { document.removeEventListener("mousedown", kapat); document.removeEventListener("keydown", tus); };
  }, [menu]);
  const sekmeTus = (e: React.KeyboardEvent, idx: number) => {
    const n = SEKMELER.length; let h = idx;
    if (e.key === "ArrowRight") h = (idx + 1) % n; else if (e.key === "ArrowLeft") h = (idx - 1 + n) % n; else if (e.key === "Home") h = 0; else if (e.key === "End") h = n - 1; else return;
    e.preventDefault(); p.onSekme(SEKMELER[h].kod); tabRefs.current[h]?.focus();
  };
  const ts: TurSinifi = turSinifi(p.secili?.tur); const gruplar = (["dsg", "toplayici", "analitik"] as TurSinifi[]).map((t) => ({ t, ps: p.liste.filter((x) => turSinifi(x.tur) === t) })).filter((g) => g.ps.length);
  return (
    <header className="pf-bas">
      <div className="pf-bas-sira" ref={menuRef}>
        <h1 className="pf-baslik">Portföy</h1>
        <div className="pf-acilir">
          <button ref={pfDugme} type="button" className="pf-secici" aria-haspopup="menu" aria-expanded={menu === "portfoy"} aria-controls={`${uid}-pf`} onClick={() => setMenu((m) => (m === "portfoy" ? null : "portfoy"))}>
            <span className="pf-et">{TUR_KISA[ts]}</span><b>{p.secili?.ad ?? "Portföy seçin"}</b>{p.mw != null && <span className="pf-et pf-ara-gizle">{sayiTr(p.mw, 1)} MW</span>}<span className="pf-ok" aria-hidden="true" /></button>
          {menu === "portfoy" && <div id={`${uid}-pf`} className="pf-menu" role="menu" aria-label="Portföy seçimi">
            {gruplar.map((g) => <div key={g.t} role="presentation"><div className="pf-menu-grup">{TUR_GRUP_AD[g.t]}</div>
              {g.ps.map((x) => <button key={x.id} type="button" role="menuitemradio" className="pf-secenek" aria-checked={x.id === p.secili?.id} onClick={() => { p.onSecili(x.id); setMenu(null); pfDugme.current?.focus(); }}>
                <span>{x.ad}<span className="pf-alt">{sayiTr(x.uye_sayisi)} santral{x.kurulus_ad ? `, sorumlu: ${x.kurulus_ad}` : g.t === "analitik" ? ", mevzuat ilişkisi yok" : ""}{x.gecerli ? "" : "; geçerli değil"}</span></span></button>)}</div>)}
            {p.yazabilir && <><div className="pf-menu-grup ayrac" role="presentation">Yönetim</div>
              <button type="button" role="menuitem" className="pf-secenek" id={`${uid}-yeni`} onClick={() => { setMenu(null); p.onYeniPortfoy(`${uid}-yeni`); }}><span>Yeni portföy tanımla<span className="pf-alt">tür, sorumlu kuruluş ve ad</span></span></button></>}
          </div>}
        </div>
        <div className={`pf-donem`} role="group" aria-label="Dönem" aria-disabled={donemsiz || undefined} title={donemsiz ? "Risk ve program yarını gösterir; dönemden etkilenmez" : undefined}>
          <button type="button" aria-label="Önceki dönem" disabled={donemsiz || i < 0 || i >= secenekler.length - 1} onClick={() => p.onKod(secenekler[i + 1].kod)}>‹</button>
          {donemsiz ? <span className="pf-donem-ad" aria-live="polite">Yarın, {gunKisa(p.yarinGun)}</span>
            : <Secici className="girdi" value={p.kod} onChange={(e) => p.onKod(e.target.value)} aria-label="Dönem">{secenekler.map((s) => <option key={s.kod} value={s.kod}>{s.etiket}</option>)}{i < 0 && <option value={p.kod}>{p.kod}</option>}</Secici>}
          <button type="button" aria-label="Sonraki dönem" disabled={donemsiz || i <= 0} onClick={() => p.onKod(secenekler[i - 1].kod)}>›</button>
          {!donemsiz && <Secici className="girdi pf-ara-gizle" value={p.tur} onChange={(e) => p.onTur(e.target.value as FinansDonemTur)} aria-label="Dönem türü">{(Object.keys(DONEM_TUR_AD) as FinansDonemTur[]).map((t) => <option key={t} value={t}>{DONEM_TUR_AD[t]}</option>)}</Secici>}
        </div>
        <span className="pf-bosluk" />
        <button type="button" className={`pf-durum-hap ${p.hap.tur}`} onClick={p.onHap} title={`${p.hap.uzun}; Netleşme ve maliyet bölümüne gider`}><i aria-hidden="true" /><span>{p.hap.kisa}<span className="pf-uzun">{p.hap.uzun.slice(p.hap.kisa.length)}</span></span></button>
        <div className="pf-acilir">
          <button ref={ayarDugme} type="button" className="pf-ikon-dugme" aria-haspopup="dialog" aria-expanded={menu === "ayar"} aria-controls={`${uid}-ayar`} onClick={() => setMenu((m) => (m === "ayar" ? null : "ayar"))}>Varsayımlar</button>
          {menu === "ayar" && <div id={`${uid}-ayar`} className="pf-menu sag pf-ayar-menu" role="dialog" aria-label="Hesap varsayımları">{p.varsayimlar}</div>}
        </div>
      </div>
      <div className="pf-sorumluluk">
        <span className={`pf-tur-hap${ts === "analitik" ? " analitik" : ""}`}>{TUR_KISA[ts]}</span>
        <span>{ts === "analitik" ? sorumlulukCumlesi(ts, null) : <>Dengeden sorumlu: <b>{sorumlulukCumlesi(ts, p.sorumlu).replace("Dengeden sorumlu: ", "")}</b></>}</span>
        {p.santral != null && <span>{uyeOzeti(p.santral, ts === "dsg" ? p.katilimci : null, p.mw)}</span>}
        <span className="pf-ara-gizle">{TUR_KURALI[ts]}</span>
      </div>
      <div className="pf-sekmeler" role="tablist" aria-label="Portföy bölümleri">
        {SEKMELER.map((t, idx) => <button key={t.kod} ref={(el) => { tabRefs.current[idx] = el; }} type="button" role="tab" id={`${uid}-tab-${t.kod}`} aria-selected={p.sekme === t.kod} aria-controls={p.panelId} tabIndex={p.sekme === t.kod ? 0 : -1} onClick={() => p.onSekme(t.kod)} onKeyDown={(e) => sekmeTus(e, idx)}>
          <span className="pf-sekme-ad">{t.ad}</span><span className="pf-sekme-soru">{t.soru}</span></button>)}
      </div>
    </header>);
}
