import { TAHMIN_UFKU_GUN, UFUK_BANT } from "./ufuk";
import { CAGRI } from "./eylem";
import { Ikon, Ok, type IkonAdi } from "./Ikon";
import { HeroKonsol } from "./grafikler/HeroKonsol";

/** Hero (29.12.2026 Solargis katmanı): beyaz zemin, iki sütun — solda başlık (ilk öbek güneş turuncusu, kalanı mürekkep),
 *  giriş ve iki düğme; sağda referanstaki çizimin yerinde PVQuant'ın canlı konsolu (grafikler/HeroKonsol: üç sekmeli koyu
 *  telemetri penceresi, temsili veri, «Örnek santral görünümü»). Konsol çevresindeki dört turuncu karo ve güneş diski düz,
 *  vektör süstür (raster, video, bulanıklık yok). Bu bileşen durumsuzdur; oynatma durumu konsolun içindedir ve ilk karesi tam
 *  görünümdür: derlemede HTML'e dökülen kabuk (VitrinKabugu) AYNI kareyi çizer, React devraldığında görünür değişim olmaz.
 *  Kapsam: başlık ve kitle satırı yalnız bugün canlıda açık olan lisanslı / lisanssız GES santral akışını anlatır. */
const KARO: readonly IkonAdi[] = ["gunes", "program", "rapor", "alarm"];

export function Hero() {
  return (
    <section className="vt-hero" aria-labelledby="vt-hero-baslik">
      <div className="vt-kap vt-hero__ic">
        <div className="vt-hero__sol">
          <h1 className="vt-h1" id="vt-hero-baslik"><span className="vt-h1__vurgu">Güneş santralleri için saatlik üretim tahmini</span> ve hazır üretim programı</h1>
          <p className="vt-giris vt-hero__giris">PVQuant, lisanslı ve lisanssız GES'lerin saat saat ne üreteceğini {TAHMIN_UFKU_GUN} güne dek önceden söyler, {UFUK_BANT} için her saate iyimser–kötümser aralık ekler ve her tahmini ertesi gün gerçekleşen üretimle karşılaştırır.</p>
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
            {KARO.map((ad, i) => <span key={ad} className={`vt-karo vt-karo--${i + 1}`}><Ikon ad={ad} /></span>)}
          </div>
          <HeroKonsol />
        </div>
      </div>
    </section>
  );
}
