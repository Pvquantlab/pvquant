import "./fontlar";
import "./vitrin.css";
import { UstCubuk } from "./UstCubuk";
import { BolumCubugu } from "./BolumCubugu";
import { Hero } from "./Hero";
import { RakamBandi } from "./RakamBandi";
import { UrunModulleri } from "./UrunModulleri";
import { NedenPvquant } from "./NedenPvquant";
import { KullanimAlanlari } from "./KullanimAlanlari";
import { Dogruluk } from "./Dogruluk";
import { Sss } from "./Sss";
import { Basvuru } from "./Basvuru";
import { Altbilgi } from "./Altbilgi";
import { useCapaKaydir } from "./useCapaKaydir";

/** Vitrin (halka açık yüz) — 29.12.2026 Solargis katmanı: açık, ferah beyaz / sıcak bej bant ritmi, IBM Plex Sans,
 *  mürekkep birincil düğme ve güneş turuncusu vurgu. Bölüm sırası (zemin): üst çubuk (bej; hero geçilince yerini bölüm şeridi alır) →
 *  Hero (beyaz) → Rakam bandı (beyaz) → «PVQuant nedir?» ve ürün modülleri (bej) → Neden PVQuant (beyaz) →
 *  Kullanım alanları (bej) → Doğruluk (beyaz) → SSS (bej) → Başvuru (beyaz) → Altbilgi (bej).
 *  Bu dosya yalnız bölümleri dizer; görünüm vitrin.css'te. Sayfa ağ isteği yapmaz (başvuru gönderimi dışında):
 *  ilk ekranda görsel, video ya da veri indirmesi yok. */
export function Vitrin({ onPanel }: { onPanel: () => void }) {
  useCapaKaydir();
  return (
    <div className="vt">
      <a className="vt-atla" href="#icerik">İçeriğe geç</a>
      <UstCubuk onPanel={onPanel} kip="ana" />
      <BolumCubugu kip="ana" />
      <main id="icerik">
        <Hero />
        <RakamBandi />
        <UrunModulleri />
        <NedenPvquant />
        <KullanimAlanlari />
        <Dogruluk />
        <Sss />
        <Basvuru />
      </main>
      <Altbilgi onPanel={onPanel} />
    </div>
  );
}
