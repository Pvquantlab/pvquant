/** P6 V2 — portföy paketi alanının paylaşılan parçaları: istek kancası (altı durum), durum kabı, kayıt şeridi, dosya seçici ve ön hesap şeridi.
 *  Portföy sayfasının mevcut kalıpları kullanılır (Bolum, Yuzey, Bos, Hata, Hap); yeni renk ya da kart türü yoktur. */
import type { ReactNode } from "react";
import { Bos, Yuzey } from "../ortak";
import { onHesapSeridi, type Yuk } from "../../../../lib/p6";
import type { Kayit } from "./kanca";

/** Hazır olmayan durumların tek görünümü: yükleniyor (iskelet), yetkisiz, kayıt yok, başarısız. Hazırsa çocukları çizer. */
export function Kap<T>({ yuk, ad, children }: { yuk: Yuk<T>; ad: string; children: (veri: T) => ReactNode }) {
  if (yuk.durum === "hazir") return <>{children(yuk.veri)}</>;
  if (yuk.durum === "yukleniyor") return <Yuzey><div className="pf-hucre pf-iskelet-kpi" aria-busy="true"><span className="iskelet-alan" style={{ height: 22, width: "38%" }} /><span className="iskelet-alan" style={{ height: 14, width: "72%" }} /><span className="iskelet-alan" style={{ height: 14, width: "64%" }} /><p className="pf-not" role="status" aria-live="polite">{ad} hazırlanıyor.</p></div></Yuzey>;
  if (yuk.durum === "yetkisiz") return <Yuzey><Bos baslik={`${ad} rolünüze açık değil`} rol="status"><p>{yuk.mesaj}</p></Bos></Yuzey>;
  if (yuk.durum === "yok") return <Yuzey><Bos baslik={`${ad} bulunamadı`} rol="status"><p>{yuk.mesaj}</p></Bos></Yuzey>;
  return <Yuzey><Bos baslik={`${ad} alınamadı`} rol="alert"><p>{yuk.mesaj}</p></Bos></Yuzey>;
}

export function KayitSeridi({ kayit }: { kayit: Kayit }) {
  if (!kayit) return null;
  return <p className="pf-serit" role={kayit.tur === "hata" ? "alert" : "status"}><span className="pf-serit-ad">{kayit.tur === "hata" ? "Yapılamadı" : "Kayıt"}</span><span>{kayit.metin}</span></p>;
}
export function OnHesap({ k1 }: { k1: Parameters<typeof onHesapSeridi>[0] }) {
  const s = onHesapSeridi(k1);
  return s ? <p className="pf-serit" role="note"><span className="pf-serit-ad">{s.etiket}</span><span>{s.aciklama}</span></p> : null;
}

export function DosyaSec({ id, etiket, kabul, onSec, dosya }: { id: string; etiket: string; kabul: string; onSec: (d: File | null) => void; dosya: File | null }) {
  return <label className="girdi-etiket" htmlFor={id}><span>{etiket}</span>
    <input id={id} className="girdi" type="file" accept={kabul} onChange={(e) => onSec(e.target.files?.[0] ?? null)} />
    {dosya && <small className="pf-alt">{dosya.name}</small>}</label>;
}
export function Alan({ etiket, children, id }: { etiket: string; children: ReactNode; id?: string }) {
  return <label className="girdi-etiket" htmlFor={id}><span>{etiket}</span>{children}</label>;
}
