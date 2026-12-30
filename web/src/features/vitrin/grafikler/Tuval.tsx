import type { ReactNode } from "react";
import { seriAdi } from "./cizim";
import type { GorunumModeli, Okuma } from "./gorunum";
import type { OynatmaDurumu } from "./oynatma";
import { useCanliOynatma, type Canli } from "./useCanliOynatma";

/** Canlı telemetri tuvali: açık sayfanın içindeki koyu grafik penceresi. Üstte telemetri şeridi (etkin saat + o saatin
 *  değerleri, sağda «Örnek santral görünümü» etiketi ve Duraklat / Oynat), altında çizim alanı.
 *  Çizim tek bir <canvas> öğesidir (cizim.ts; dış kütüphane yok) ve süs sayılır (aria-hidden): anlamı taşıyan, onu saran
 *  kaydırıcıdır (role="slider") — fareyle ya da parmakla taranır, klavyede ok tuşlarıyla adım adım gezilir; etkin adımın
 *  değerleri ekran okuyucuya aria-valuetext ile okunur. Şeritteki ölçümler aynı zamanda göstergedir: üzerine gelinen seri
 *  öne çıkar, ötekiler kısılır. Satır içi stil yok. */
export const ORNEK = "Örnek santral görünümü";
export const TEMSILI_NOT = "Temsili gündür; gerçek santral verisi değildir.";
/** Üretim programı grafiğinin ekseni üretim penceresidir; kalan saatler için not. */
export const PENCERE_NOTU = "20:00–05:00 arası program sıfırdır.";

const ANLATIM: Record<GorunumModeli["tur"], string> = {
  tahmin: "Saatlik tahmin ve aralık grafiği, üç günlük akış. Şimdi çizgisinin solunda gerçekleşen üretim, sağında tahmin ve iyimser–kötümser aralık çizilir.",
  program: "Üretim programı grafiği. Teslim gününün saatlik programı, aynı saatlerin kötümser–iyimser aralığı içinde yatay çizgilerle çizilir.",
  sapma: "Program ve gerçekleşen grafiği. Üstte gerçekleşen üretim eğrisi ve saatlik program çizgileri, altta saatlik sapma çubukları yer alır.",
};
const KULLANIM = "Saatler arasında gezinmek için ok tuşlarını kullanın.";

/** Telemetri şeridi: solda etkin saat ve değerler, sağda örnek etiketi ve oynatma denetimi. Rakamlar eş genişliklidir
 *  (tabular-nums) ve her değerin en az genişliği sabittir: saat değişirken şerit kaymaz. */
export function Telemetri({ okuma, durum, canli }: { okuma: Okuma; durum: OynatmaDurumu; canli: Pick<Canli, "dugme" | "vurgula"> }) {
  return (
    <div className="vt-tel">
      <p className="vt-tel__zaman"><b>{okuma.etiket}</b>{okuma.simdi && <span className="vt-tel__simdi">şimdi</span>}</p>
      <span className="vt-tel__cip">{ORNEK}</span>
      {durum.hareket && (
        <button type="button" className="vt-oynat" onClick={canli.dugme} aria-label={durum.oynuyor ? "Akışı duraklat" : "Akışı oynat"}>
          <svg className="vt-oynat__im" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d={durum.oynuyor ? "M4 3h3v10H4zM9 3h3v10H9z" : "M5 3v10l8-5z"} /></svg>
          <span className="vt-oynat__ad">{durum.oynuyor ? "Duraklat" : "Oynat"}</span>
        </button>
      )}
      <dl className="vt-tel__olcumler">
        {okuma.olcumler.map((o, i) => (
          <div key={i} className="vt-olcum" onPointerEnter={() => canli.vurgula(seriAdi(o.ton))} onPointerLeave={() => canli.vurgula(null)}>
            <dt><i className={`vt-tim vt-tim--${o.ton}`} aria-hidden="true" />{o.ad}</dt>
            <dd>{o.deger}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** Sapma çubuklarının iki rengi (şeritte yalnız etkin saatin sapması görünür; gösterge iki yönü de adlandırır). */
export function FarkLejanti() {
  return (
    <ul className="vt-tlejant" role="list">
      <li><i className="vt-tim vt-tim--fazla" aria-hidden="true" />Fazla üretim</li>
      <li><i className="vt-tim vt-tim--eksik" aria-hidden="true" />Eksik üretim</li>
    </ul>
  );
}

/** Şerit + çizim alanı. */
export function Tuval({ model, canli, lejant }: { model: GorunumModeli; canli: Canli; lejant?: ReactNode }) {
  const { durum } = canli;
  const okuma = model.okuma(durum.adim);
  return (
    <div className="vt-tuval">
      <Telemetri okuma={okuma} durum={durum} canli={canli} />
      <div className={`vt-cizim__alan vt-cizim__alan--${model.tur}`} ref={canli.alan} role="slider" tabIndex={0} aria-orientation="horizontal"
        aria-label={`${ANLATIM[model.tur]} ${KULLANIM} ${TEMSILI_NOT}`}
        aria-valuemin={0} aria-valuemax={model.adet - 1} aria-valuenow={durum.adim} aria-valuetext={okuma.sesli} {...canli.olaylar}>
        <canvas className="vt-cizim__tuval" ref={canli.tuval} aria-hidden="true" />
      </div>
      {lejant}
    </div>
  );
}

/** Ürün panosundaki canlı grafik. `alt`, etkin adıma bağlı pano içeriğidir (özet tablosu, kalem kartları). */
export function CanliGrafik({ model, lejant, alt }: { model: GorunumModeli; lejant?: ReactNode; alt?: (adim: number) => ReactNode }) {
  const canli = useCanliOynatma({ model });
  return (
    <>
      <Tuval model={model} canli={canli} lejant={lejant} />
      {alt?.(canli.durum.adim)}
    </>
  );
}
