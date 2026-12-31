import type { ReactNode } from "react";
import type { GorunumModeli, Okuma } from "./gorunum";
import type { OynatmaDurumu } from "./oynatma";
import { useCanliOynatma, type Canli } from "./useCanliOynatma";

/** Canlı telemetri tuvali: açık sayfanın içindeki koyu terminal penceresi. Üstte telemetri şeridi (etkin an + rozet, sağda
 *  «Örnek santral görünümü» etiketi ve Duraklat / Oynat; altında o anın dört ölçümü), ortada çizim alanı, altta gösterge.
 *  Çizim tek bir <canvas> öğesidir (cizim.ts; dış kütüphane yok) ve süs sayılır (aria-hidden): anlamı taşıyan, onu saran
 *  kaydırıcıdır (role="slider") — fareyle ya da parmakla taranır, klavyede ok tuşlarıyla adım adım gezilir; etkin adımın
 *  değerleri ekran okuyucuya aria-valuetext ile okunur. Şerit ölçümünün ya da gösterge öğesinin üzerine gelinen seri tam,
 *  ötekiler kısık çizilir. Satır içi stil yok. */
export const ORNEK = "Örnek santral görünümü";
export const TEMSILI_NOT = "Temsili gündür; gerçek santral verisi değildir.";
/** Üretim programı grafiğinin ekseni üretim saatleridir; kalan saatler için not. */
export const PENCERE_NOTU = "20:00–05:00 arası program sıfırdır.";

const ANLATIM: Record<GorunumModeli["tur"], string> = {
  tahmin: "Saatlik tahmin ve aralık grafiği, üç günlük akış. Şimdi çizgisinin solunda gerçekleşen üretim, sağında tahmin ve kötümser–iyimser aralık çizilir.",
  program: "Üretim programı grafiği. Teslim gününün saatlik programı, aynı saatlerin kötümser–iyimser aralığı içinde pürüzsüz bir eğriyle çizilir.",
  sapma: "Program ve gerçekleşen grafiği. Gerçekleşen üretim eğrisi ile saatlik program çizgileri birlikte çizilir; aradaki fazla ve eksik üretim boyanır.",
};
const KULLANIM = "Saatler arasında gezinmek için ok tuşlarını kullanın.";

/** Telemetri şeridi: solda etkin an ve rozeti, sağda örnek etiketi ve oynatma denetimi; altında dört ölçüm. Rakamlar eş
 *  genişliklidir (tabular-nums) ve ölçüm sütunları sabittir: an değişirken şerit kaymaz. */
export function Telemetri({ okuma, durum, canli }: { okuma: Okuma; durum: OynatmaDurumu; canli: Pick<Canli, "dugme" | "vurgula"> }) {
  return (
    <div className="vt-tel">
      <p className="vt-tel__zaman"><b>{okuma.etiket}</b><span className={`vt-tel__rozet vt-tel__rozet--${okuma.rozetTonu}`}>{okuma.rozet}</span></p>
      <span className="vt-tel__cip">{ORNEK}</span>
      {durum.hareket && (
        <button type="button" className="vt-oynat" onClick={canli.dugme} aria-label={durum.oynuyor ? "Akışı duraklat" : "Akışı oynat"}>
          <svg className="vt-oynat__im" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d={durum.oynuyor ? "M4 3h3v10H4zM9 3h3v10H9z" : "M5 3v10l8-5z"} /></svg>
          <span className="vt-oynat__ad">{durum.oynuyor ? "Duraklat" : "Oynat"}</span>
        </button>
      )}
      <dl className="vt-tel__olcumler">
        {okuma.olcumler.map((o, i) => (
          <div key={i} className="vt-olcum" onPointerEnter={() => canli.vurgula(o.katman ?? null)} onPointerLeave={() => canli.vurgula(null)}>
            <dt>{o.ton && <i className={`vt-tim vt-tim--${o.ton}`} aria-hidden="true" />}{o.ad}</dt>
            <dd className={o.yon && `vt-olcum__deger--${o.yon}`}>{o.deger}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** Gösterge: üzerine gelinen seri tek başına görünür (ötekiler kısılır). */
export function Gosterge({ model, vurgu, canli }: { model: GorunumModeli; vurgu: OynatmaDurumu["vurgu"]; canli: Pick<Canli, "vurgula"> }) {
  return (
    <ul className="vt-tlejant" role="list">
      {model.lejant.map((l) => (
        <li key={l.katman} className={vurgu && vurgu !== l.katman ? "vt-tlejant__oge vt-tlejant__oge--kisik" : "vt-tlejant__oge"}
          onPointerEnter={() => canli.vurgula(l.katman)} onPointerLeave={() => canli.vurgula(null)}>
          <i className={`vt-tim vt-tim--${l.ton}`} aria-hidden="true" />{l.ad}
        </li>
      ))}
    </ul>
  );
}

/** Şerit + çizim alanı + gösterge. */
export function Tuval({ model, canli }: { model: GorunumModeli; canli: Canli }) {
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
      <Gosterge model={model} vurgu={durum.vurgu} canli={canli} />
    </div>
  );
}

/** Ürün panosundaki canlı grafik. `alt`, etkin adıma bağlı pano içeriğidir (özet tablosu, kalem kartları). */
export function CanliGrafik({ model, alt }: { model: GorunumModeli; alt?: (adim: number) => ReactNode }) {
  const canli = useCanliOynatma({ model });
  return (
    <>
      <Tuval model={model} canli={canli} />
      {alt?.(canli.durum.adim)}
    </>
  );
}
