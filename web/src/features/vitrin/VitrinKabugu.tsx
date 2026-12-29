import { UstCubuk } from "./UstCubuk";
import { BolumCubugu } from "./BolumCubugu";
import { Hero } from "./Hero";
import { RakamBandi } from "./RakamBandi";

/** Vitrin ilk ekran kabuğu. Derlemede (vite.config «pvq-vitrin-kabugu») HTML'e dökülür ve index.html'deki boş #root'un
 *  içine konur: tarayıcı üst çubuğu, alt gezinmeyi, hero'yu ve rakam bandını JavaScript beklemeden, CSS ve fontlar gelir
 *  gelmez çizer. React yüklenince createRoot aynı görünümü tek işlemde yerine koyar (aynı sarmalayıcılar, aynı sınıflar —
 *  görünür değişim yok). 29.12.2026: hero'da video, poster ve raster yok; kabuk hero'nun TAMAMINI çizer (başlık + pano).
 *  Bu dosya istemci paketine girmez (yalnız derleme betiği kabukHtml.ts üzerinden yükler).
 *  Yapı Vitrin.tsx'in ilk dört parçasıyla birebir aynı tutulmalı.
 *  Dolgu: kabuk tek ekran boyundaysa klasik kaydırma çubuklu masaüstünde çubuk ancak React tüm sayfayı koyunca belirir,
 *  sayfa 15 px daralır. Dolgu sayfayı baştan taşırır; çubuk ilk boyamada vardır, devirde genişlik değişmez.
 *  data-kabuk: yalnız bu kökte; kabuksuz yollarda (/yontem, oturumlu «/», öteki yollar) <head>'deki kural kabuğu ilk karede
 *  gizler. Vitrin.tsx / Yontem.tsx kökünde YOK — React ağacı kuraldan etkilenmez. */
export function VitrinKabugu() {
  return (
    <div className="vt" data-kabuk="">
      <a className="vt-atla" href="#icerik">İçeriğe geç</a>
      <UstCubuk onPanel={() => {}} kip="ana" />
      <BolumCubugu kip="ana" />
      <main id="icerik">
        <Hero />
        <RakamBandi />
        <div className="vt-kabuk-dolgu" aria-hidden="true" />
      </main>
    </div>
  );
}
