import { TAHMIN_UFKU_GUN, UFUK_BANT } from "./ufuk";
import { CAGRI } from "./eylem";
import { Ok } from "./Ikon";
import { HeroKonsol } from "./grafikler/HeroKonsol";

/** Hero: beyaz zemin, iki sütun. Solda başlık (ilk öbek güneş turuncusu), giriş ve iki düğme; sağda canlı konsol
 *  (grafikler/HeroKonsol: temsili veri, «Örnek santral görünümü»), arkasında yalnız soluk güneş diski ve ızgara dokusu.
 *  Bileşen durumsuzdur; konsolun ilk karesi derlemede HTML'e dökülen kabukla (VitrinKabugu) aynıdır.
 *  Başlık ve kitle satırı yalnız canlıda açık olan lisanslı / lisanssız GES santral akışını anlatır. */
export function Hero() {
  return (
    <section className="vt-hero" aria-labelledby="vt-hero-baslik">
      <div className="vt-kap vt-hero__ic">
        <div className="vt-hero__sol">
          <h1 className="vt-h1" id="vt-hero-baslik"><span className="vt-h1__vurgu">Güneş santralleri için</span> saatlik üretim tahmini</h1>
          <p className="vt-giris vt-hero__giris">PVQuant, güneş santralinizin (GES) saat saat ne üreteceğini {TAHMIN_UFKU_GUN} güne dek hesaplar; {UFUK_BANT} için her saate bir alt, bir üst değer ekler. Üretim programını (KGÜP) TEİAŞ'a siz bildiriyorsanız dosyasını da hazırlar. Üretim verisi geldikçe gerçekleşeni tahminle karşılaştırır.</p>
          <div className="vt-eylemler">
            <a className="vt-dugme vt-dugme--ana vt-dugme--buyuk" href="#basla">{CAGRI}<Ok /></a>
            <a className="vt-dugme vt-dugme--cizgi vt-dugme--buyuk" href="#urun">Ürünü inceleyin<Ok /></a>
          </div>
          <p className="vt-hero__kimin"><b>Kimin için</b> lisanslı ve lisanssız GES sahipleri, enerji ticareti ve operasyon ekipleri</p>
        </div>
        <div className="vt-hero__sag">
          <div className="vt-hero__sus" aria-hidden="true">
            <i className="vt-hero__disk" />
            <i className="vt-hero__doku" />
          </div>
          <HeroKonsol />
        </div>
      </div>
    </section>
  );
}
