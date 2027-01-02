/** Faz 3 tur 2 P7 (04.12.2026) — Portföy sayfasının paylaşılan küçük parçaları: nitelik/onay hapı, bölüm + tek yüzey + hücre (kart içinde kart yok),
 *  boş/hata/iskelet durumları. Formül yok; renk yalnız pf- jeton sınıflarından. */
import type { ReactNode } from "react";
import type { FinansNitelik, OnayDurumu } from "../../../api/types";
import { NITELIK_AD, NITELIK_SINIF, ONAY_AD, ONAY_SINIF } from "../../../lib/portfoyMetin";
import { sayiTr } from "../parcalar";

export type Yuk<T> = T | null | undefined;   // undefined = yükleniyor, null = alınamadı
export const sol = { textAlign: "left" as const };
export const yaz = (v: number | null | undefined, ondalik = 0): string => v == null || !Number.isFinite(v) ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(v), ondalik)}`;

/** Nitelik hapı: metin + kenar (renk tek gösterge değil). */
export function Hap({ sinif, children, title }: { sinif: string; children: ReactNode; title?: string }) {
  return <span className={`pf-nitelik ${sinif}`} title={title}>{children}</span>;
}
export function FinansHapi({ n, varsayimsal }: { n: FinansNitelik | null | undefined; varsayimsal?: boolean }) {
  if (varsayimsal) return <Hap sinif="varsayim">Varsayımsal</Hap>;
  const k = n ?? "eksik";
  return <Hap sinif={NITELIK_SINIF[k] ?? "eksik"}>{NITELIK_AD[k] ?? k}</Hap>;
}
export function OnayHapi({ d }: { d: OnayDurumu | null | undefined }) {
  if (!d) return <Hap sinif="eksik">Onay durumu yok</Hap>;
  return <Hap sinif={ONAY_SINIF[d] ?? "eksik"}>{ONAY_AD[d] ?? d}</Hap>;
}

export function Bolum({ baslik, alt, sag, children, id }: { baslik: string; alt?: string; sag?: ReactNode; children: ReactNode; id?: string }) {
  return (
    <section className="pf-bolum" aria-labelledby={id}>
      <div className="pf-bolum-bas"><h2 id={id}>{baslik}</h2>{alt && <span className="pf-alt">{alt}</span>}{sag && <span className="pf-sag">{sag}</span>}</div>
      {children}
    </section>);
}
export function Yuzey({ children, className, izgara }: { children: ReactNode; className?: string; izgara?: boolean }) {
  return <div className={`pf-yuzey${izgara ? " pf-izgara" : ""}${className ? " " + className : ""}`}>{children}</div>;
}
export function Hucre({ span, children, className }: { span?: 5 | 6 | 7 | 12; children: ReactNode; className?: string }) {
  return <div className={`pf-hucre${span ? ` s${span}` : ""}${className ? " " + className : ""}`}>{children}</div>;
}
export function Etiket({ children }: { children: ReactNode }) { return <div className="pf-etiket">{children}</div>; }

/** Boş durum (bilesen-dili): başlık satırı + neden/ilk adım; kutu yok, tire yok. */
export function Bos({ baslik, children, rol }: { baslik: string; children: ReactNode; rol?: "status" | "alert" }) {
  return <div className="pf-bos" role={rol}><div className="bos-bas">{baslik}</div>{children}</div>;
}
/** Hata: FEM kalıbı — ne oldu + ne yapılır; özür/jargon yok. */
export function Hata({ baslik, metin }: { baslik: string; metin: string }) {
  return <Yuzey><Bos baslik={baslik} rol="alert"><p>{metin}</p></Bos></Yuzey>;
}
/** Yapılı iskelet: alan başlıkları gerçek, gövde çubuk; «N santral için hazırlanıyor» tek durum satırı. */
export function AlanIskeleti({ santral, bolumler }: { santral: number | null; bolumler: { baslik: string; satir?: number }[] }) {
  return (
    <div className="pf-akis" aria-busy="true">
      {bolumler.map((b) => (
        <section key={b.baslik} className="pf-bolum"><div className="pf-bolum-bas"><h2>{b.baslik}</h2></div>
          <div className="pf-yuzey"><div className="pf-hucre pf-iskelet-kpi" aria-hidden="true">
            {Array.from({ length: b.satir ?? 3 }, (_, i) => <span key={i} className="iskelet-alan" style={{ height: i === 0 ? 30 : 14, width: `${i === 0 ? 40 : 70 + (i % 3) * 8}%` }} />)}
          </div></div>
        </section>))}
      <p className="pf-not" role="status" aria-live="polite">Portföy hesabı {santral != null ? `${sayiTr(santral)} santral için` : ""} hazırlanıyor. Kapanmış ayda sonuç gece kaydından gelir; ilk açılış birkaç saniye sürebilir.</p>
    </div>);
}
/** Lejant: jeton sınıflı örnek + ad (grafik dışında, HTML). */
export function Lejant({ ogeler }: { ogeler: { sinif: string; ad: string }[] }) {
  return <ul className="pf-lejant" aria-label="Gösterim">{ogeler.map((o) => <li key={o.ad}><i className={o.sinif} aria-hidden="true" />{o.ad}</li>)}</ul>;
}
/** Not listesi: her not kendi satırında. */
export function Notlar({ notlar }: { notlar: (string | null | undefined)[] }) {
  const l = notlar.filter((n): n is string => !!n && n.trim().length > 0);
  return l.length ? <ul className="not-listesi">{l.map((n) => <li key={n}>{n}</li>)}</ul> : null;
}
