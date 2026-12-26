import type { ReactNode } from "react";
import type { DurumTonu } from "../../ui/Ozet";

/** Platformun saf rapor parçaları (Solargis PDF standardı, 26.12.2026): durum bandı, durum hücresi, not satırı, dönüş bağlantısı.
 *  İstemciye, sözlüğe ve stile bağlanmaz (yalnız react ve tür): Node'da çizilip sınanır (test/panel/platform-solargis.test.ts).
 *  Görünüş: features/yonetim/platform.css. Hüküm uçtan gelir; buradaki parçalar yalnız çizer. */

/** Hata ve bilgi satırı: kutusuz not (rapor dili); hata `role="alert"`, bilgi `role="status"`. Değiştirici sınıflar öneklidir
 *  (`plat-not--…`): genel `.bilgi` (bilgi simgesi) gibi tek sözcüklü sınıflarla çakışmaz. */
export function Hata({ m }: { m: string | null }) { return m ? <p role="alert" className="plat-not plat-not--hata">{m}</p> : null; }
export function Bildirim({ m }: { m: string | null }) { return m ? <p role="status" className="plat-not plat-not--bilgi">{m}</p> : null; }
export function Bos({ bas, alt }: { bas: string; alt?: string }) { return <div className="bos-durum"><div className="bos-bas">{bas}</div>{alt && <p>{alt}</p>}</div>; }

/** Üst görünüme dönüş bağlantısı (detaydan listeye). */
export function GeriBag({ ad, onClick }: { ad: string; onClick: () => void }) {
  return <button type="button" className="plat-geri" onClick={onClick}>← {ad}</button>;
}

/** Durum bandı (rapor dili): tek satırda hizalı durum hücreleri. Hap yok: her hücrenin solunda 2 px anlam çizgisi, üstünde küçük ad, altında
 *  durum sözcüğü; hücreler kıl çizgiyle ayrılır. `onClick` verilirse bandın tamamı tıklanır (ilgili ayrıntı sayfasına götürür). */
export function DurumBandi({ baslik, git, title, onClick, mesgul, children }:
  { baslik: ReactNode; git?: ReactNode; title?: string; onClick?: () => void; mesgul?: boolean; children: ReactNode }) {
  const ic = <><span className="plat-bant-ad">{baslik}</span><span className="plat-bant-hucreler">{children}</span>{git && <span className="plat-bant-git">{git}</span>}</>;
  return onClick
    ? <button type="button" className="plat-bant tikla" onClick={onClick} title={title} aria-busy={mesgul || undefined}>{ic}</button>
    : <div className="plat-bant" title={title} aria-busy={mesgul || undefined}>{ic}</div>;
}
export function BantHucre({ ton = "notr", ad, children }: { ton?: DurumTonu; ad?: ReactNode; children: ReactNode }) {
  return <span className={`plat-bant-hucre ${ton}`}>{ad && <span className="plat-bant-et">{ad}</span>}<span className="plat-bant-dg">{children}</span></span>;
}

/** Durum hücresi (Sistem bileşenleri, hizmet boyutları): ad, durum sözcüğü ve gerekçe; hücrenin solunda 2 px anlam çizgisi (ton). */
export function DurumHucre({ ad, ton, durum, alt }: { ad: ReactNode; ton: DurumTonu; durum: ReactNode; alt?: ReactNode }) {
  return (
    <div className={`plat-hucre ${ton}`}>
      <div className="plat-hucre-ad">{ad}</div>
      <div className="plat-hucre-durum">{durum}</div>
      {alt && <div className="plat-hucre-alt">{alt}</div>}
    </div>
  );
}
