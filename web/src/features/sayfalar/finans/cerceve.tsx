/** Faz 2 UX (02.12.2026) — yükleme çerçevesi: sekme başına gerçek yapı (kahraman + köprü + üretim; neden + adımlar; mutabakat adımları + kartlar); hareketsiz iskelet, tek gizli durum satırı.
 *  İçerik gelince aynı öğe konumları dolar (yeniden akış yok). */
import type { ReactNode } from "react";
import { donemEtiket } from "../../../lib/donem";
import { IskeletHucre, IskeletSatir, Kart, KunyeIskeleti, ListeIskeleti, MetinIskeleti, SatirlarIskeleti } from "../parcalar";
import { BILESEN_SUTUN, DURUM_ETIKET, HESAP_ETIKET, KART, KOKEN_ETIKET, sol } from "./ortak";
import type { FemSekmeKodu } from "./ortak";

const Kahraman = ({ etiket }: { etiket: string }) => (
  <div className="fem-kahraman" aria-hidden="true">
    <span className="fem-etiket">{etiket}</span>
    <p className="fem-deger"><span className="iskelet-cubuk" style={{ width: "11ch", height: 40 }} /></p>
    <div className="fem-kahraman-alt"><span className="iskelet-cubuk" style={{ width: "22ch" }} /></div>
    <MetinIskeleti satir={2} />
  </div>);

export function cerceve(kod: string, gecmisDetay: ReactNode, sekme: FemSekmeKodu = "ozet") {
  const donem = donemEtiket(kod);
  const durum = <span className="gorsel-gizli" role="status" aria-live="polite">Finansal etki hesabı yükleniyor…</span>;
  if (sekme === "risk") {
    return (
      <div className="akis fem-akis" aria-busy="true">
        <section className="bolum fem-yuzey"><div className="fem-izgara"><div className="fem-hucre s7"><Kahraman etiket="Yarın beklenen maliyet" /></div><div className="fem-hucre s5"><span className="fem-etiket">Program (yarın)</span><SatirlarIskeleti satir={3} /></div></div></section>
        <section className="bolum"><Kart baslik={KART.saatlik.baslik} alt={KART.saatlik.alt}><SatirlarIskeleti satir={5} /></Kart></section>
        <section className="bolum"><div className="sira-2 fem-sira"><Kart baslik={KART.secenek.baslik} alt={KART.secenek.alt}><SatirlarIskeleti satir={3} /></Kart><Kart baslik={KART.ufuk.baslik} alt={KART.ufuk.alt}><SatirlarIskeleti satir={4} /></Kart></div></section>
        {durum}
      </div>);
  }
  if (sekme === "mutabakat") {
    return (
      <div className="akis fem-akis" aria-busy="true">
        <section className="bolum fem-yuzey">
          <ol className="fem-adimlar" aria-hidden="true">{["PVQuant hesabı", "Dengesizlik sorumlusu beyanı", "EPİAŞ bildirimi", "Resmî tutarla uyum"].map((t, i) => <li key={t} className="fem-adim bekliyor"><span className="fem-adim-n">{i + 1}</span><div><b>{t}</b><span className="fem-adim-alt"><span className="iskelet-cubuk" style={{ width: "14ch" }} /></span></div></li>)}</ol>
          <div className="sira-2 fem-sira"><Kart baslik={KART.resmi.baslik} alt={KART.resmi.alt}><MetinIskeleti satir={3} /></Kart><Kart baslik={KART.koken.baslik} alt={KART.koken.alt}><KunyeIskeleti etiketler={KOKEN_ETIKET} /></Kart></div>
        </section>
        <section className="bolum"><Kart baslik={KART.sicil.baslik} alt={KART.sicil.alt}><SatirlarIskeleti satir={6} /></Kart></section>
        <section className="bolum"><div className="sira-2 fem-sira"><Kart baslik={KART.hesap.baslik} alt={KART.hesap.alt}><KunyeIskeleti etiketler={HESAP_ETIKET} />{gecmisDetay}</Kart><Kart baslik={KART.surum.baslik} alt={KART.surum.alt}><KunyeIskeleti etiketler={["Sayaç revizyon günlüğü", "Yeniden üretim"]} /></Kart></div></section>
        {durum}
      </div>);
  }
  if (sekme === "model") {
    return (
      <div className="akis fem-akis" aria-busy="true">
        <section className="bolum fem-yuzey"><div className="fem-izgara"><div className="fem-hucre s6"><Kahraman etiket="PVQuant kendini karşılıyor mu?" /></div><div className="fem-hucre s6"><span className="fem-etiket">{KART.durum.baslik}</span><KunyeIskeleti etiketler={DURUM_ETIKET} /></div></div></section>
        <section className="bolum"><Kart baslik={KART.basabas.baslik} alt={KART.basabas.alt}><SatirlarIskeleti satir={3} /></Kart></section>
        {durum}
      </div>);
  }
  return (
    <div className="akis fem-akis" aria-busy="true">
      <section className="bolum fem-yuzey">
        <div className="fem-izgara">
          <div className="fem-hucre s7"><Kahraman etiket={`Dönem sonucu, ${donem}`} /><div className="iskelet-cubuk" style={{ width: "100%", height: 58 }} aria-hidden="true" /></div>
          <div className="fem-hucre s5"><span className="fem-etiket">Üretim ve program</span><SatirlarIskeleti satir={2} /><div className="fem-fark-satir"><span>Fark</span><span className="iskelet-cubuk" style={{ width: "8ch", height: 28 }} /></div><SatirlarIskeleti satir={1} /></div>
        </div>
      </section>
      <section className="bolum"><div className="sira-2 fem-sira">
        <Kart baslik={KART.neden.baslik} alt={KART.neden.alt}><SatirlarIskeleti satir={4} /><ListeIskeleti satir={3} /></Kart>
        <Kart baslik={KART.adimlar.baslik} alt={KART.adimlar.alt}><ListeIskeleti satir={3} rozetli /></Kart>
      </div></section>
      <section className="bolum">
        <details className="fem-ayrinti"><summary><span className="fem-ayrinti-bas">{KART.kalemler.baslik}</span><span className="soluk">yükleniyor…</span></summary>
          <div className="fem-ayrinti-ic"><div className="grafik-kaydir"><table className="veri sayisal iskelet-tablo" aria-hidden="true">
            <thead><tr>{BILESEN_SUTUN.map((k) => <th key={k.ad} style={k.sol ? sol : undefined}>{k.ad}</th>)}</tr></thead>
            <tbody>
              {[0, 1, 2].map((i) => <IskeletSatir key={i} sutunlar={BILESEN_SUTUN} notlu />)}
              <tr className="fem-toplam-satir"><td style={sol}>Toplam</td>{BILESEN_SUTUN.slice(1).map((k) => <td key={k.ad} style={k.sol ? sol : undefined}><IskeletHucre tur={k.tur} /></td>)}</tr>
              <tr><td colSpan={7} className="etiket-ust" style={{ ...sol, paddingTop: 14 }}>Toplama girmeyen kalemler</td></tr>
              {[0, 1, 2, 3, 4].map((i) => <IskeletSatir key={i} sutunlar={BILESEN_SUTUN} notlu />)}
            </tbody></table></div></div></details>
      </section>
      {durum}
    </div>);
}
