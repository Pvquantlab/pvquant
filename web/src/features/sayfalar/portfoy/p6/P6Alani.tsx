/** P6 V2 — Portföy sayfasının altındaki «Portföy işlemleri» alanı (6.1–6.10). Yalnız sunucu paketin açık olduğunu söylerse çizilir; kapalıysa ya da örnek kipte
 *  hiçbir şey çizilmez ve hiçbir istek tekrarlanmaz (tek santral ve portföysüz kuruluş etkilenmez). Sekme başına yalnız o bölümün ucu istenir. */
import { useEffect, useId, useRef, useState } from "react";
import { p6 } from "../../../../api/p6";
import { gorunurModuller, P6_AD, type P6Durum, type P6Modul } from "../../../../lib/p6";
import { Erisim, GelenTalepler } from "./Erisim";
import { Toplu } from "./Toplu";
import { Risk } from "./Risk";
import { Program } from "./Program";
import { Belge } from "./Belge";
import { Rapor } from "./Rapor";
import { Dagilim } from "./Dagilim";
import { Bildirimler } from "./Bildirimler";
import { DisBildirim } from "./DisBildirim";
import { SistemDurumu } from "./SistemDurumu";

export type P6Ortak = { portfoyId: string; portfoyTuru: string; rol: string; durum: P6Durum; bugun: string };
const ANAHTAR = "pvq_p6_bolum";

/** Portföyü OLMAYAN kuruluş (ör. tek santral sahibi) için: başka kuruluştan gelmiş izin talebi varsa onay yeri. Paket kapalıysa ya da talep yoksa hiçbir şey çizmez. */
export function P6GelenTalepler({ rol }: { rol: string }) {
  const [durum, setDurum] = useState<P6Durum | null>(null);
  useEffect(() => { let iptal = false; p6.durum().then((d) => { if (!iptal) setDurum(d); }, () => { if (!iptal) setDurum(null); }); return () => { iptal = true; }; }, []);
  if (!durum || !gorunurModuller(durum, rol, "analitik").includes("erisim")) return null;
  return <GelenTalepler rol={rol} yalnizVarsa />;
}

export function P6Alani({ portfoyId, portfoyTuru, rol, bugun }: { portfoyId: string; portfoyTuru: string; rol: string; bugun: string }) {
  const [durum, setDurum] = useState<P6Durum | null>(null);
  const [secili, setSecili] = useState<P6Modul | null>(() => { try { return localStorage.getItem(ANAHTAR) as P6Modul | null; } catch { return null; } });
  const uid = useId(); const sekmeler = useRef<(HTMLButtonElement | null)[]>([]);
  useEffect(() => { let iptal = false; p6.durum().then((d) => { if (!iptal) setDurum(d); }, () => { if (!iptal) setDurum(null); }); return () => { iptal = true; }; }, []);
  const moduller = gorunurModuller(durum, rol, portfoyTuru);
  if (!durum || moduller.length === 0) return null;
  const etkin = secili && moduller.includes(secili) ? secili : moduller[0];
  const sec = (m: P6Modul) => { setSecili(m); try { localStorage.setItem(ANAHTAR, m); } catch { /* özel oturum */ } };
  const tus = (e: React.KeyboardEvent, i: number) => {
    const son = moduller.length - 1; const hedef = e.key === "ArrowRight" ? (i === son ? 0 : i + 1) : e.key === "ArrowLeft" ? (i === 0 ? son : i - 1) : e.key === "Home" ? 0 : e.key === "End" ? son : -1;
    if (hedef < 0) return;
    e.preventDefault(); sec(moduller[hedef]); sekmeler.current[hedef]?.focus();
  };
  const o: P6Ortak = { portfoyId, portfoyTuru, rol, durum, bugun };
  const panel = `${uid}-panel`;
  return (
    <section className="pf-bolum p6-alan" aria-labelledby={`${uid}-bas`}>
      <div className="pf-bolum-bas"><h2 id={`${uid}-bas`}>Portföy işlemleri</h2><span className="pf-alt">Hesap sonuçları, dosyalar ve izinler; piyasa sistemine hiçbir şey iletilmez</span></div>
      <div className="pf-sekmeler p6-sekmeler" role="tablist" aria-label="Portföy işlemleri bölümleri">
        {moduller.map((m, i) => <button key={m} ref={(el) => { sekmeler.current[i] = el; }} type="button" role="tab" id={`${uid}-tab-${m}`} aria-selected={etkin === m} aria-controls={panel} tabIndex={etkin === m ? 0 : -1}
          onClick={() => sec(m)} onKeyDown={(e) => tus(e, i)}><span className="pf-sekme-ad">{P6_AD[m].ad}</span><span className="pf-sekme-soru">{P6_AD[m].soru}</span></button>)}
      </div>
      <div id={panel} role="tabpanel" aria-labelledby={`${uid}-tab-${etkin}`} className="pf-akis">
        {etkin === "erisim" && <Erisim {...o} />}
        {etkin === "toplu" && <Toplu {...o} />}
        {etkin === "risk" && <Risk {...o} />}
        {etkin === "program" && <Program {...o} />}
        {etkin === "belge" && <Belge {...o} />}
        {etkin === "rapor" && <Rapor {...o} />}
        {etkin === "dagilim" && <Dagilim {...o} />}
        {etkin === "bildirim" && <Bildirimler {...o} />}
        {etkin === "webhook" && <DisBildirim {...o} />}
        {etkin === "olcek" && <SistemDurumu />}
      </div>
    </section>);
}
