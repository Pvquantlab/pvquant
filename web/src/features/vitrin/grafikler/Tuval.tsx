import type { PointerEvent, ReactNode } from "react";
import type { GorunumModeli, Okuma } from "./gorunum";
import type { OynatmaDurumu } from "./oynatma";
import { useCanliOynatma, type Canli } from "./useCanliOynatma";

/** Canlı telemetri tuvali: açık sayfanın içindeki koyu terminal penceresi. Üstte telemetri şeridi (etkin an + rozet ve o
 *  anın dört ölçümü TEK yatay satırda; «Örnek santral görünümü» etiketi ile Duraklat / Oynat ürün panosunda şeridin sağında,
 *  hero konsolunda sekme çubuğunda), ortada çizim alanı, altta gösterge.
 *  Çizim tek bir <canvas> öğesidir (cizim.ts; dış kütüphane yok) ve süs sayılır (aria-hidden): anlamı taşıyan, onu saran
 *  kaydırıcıdır (role="slider") — fareyle ya da parmakla taranır, klavyede ok tuşlarıyla adım adım gezilir; etkin adımın
 *  değerleri ekran okuyucuya aria-valuetext ile okunur. Gösterge gerçek düğmelerdir: tıklanan seri tuvalde kapanır / açılır
 *  (aria-pressed), üzerine gelinen açık seri tam, ötekiler kısık çizilir; şerit ölçümünün üzerine gelmek de aynı vurguyu
 *  yapar. Satır içi stil yok. */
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

/** Örnek etiketi ve oynatma denetimi: ürün panosunda telemetri şeridinin sağında, hero konsolunda sekme çubuğunun sağında. */
export function Denetim({ durum, canli }: { durum: OynatmaDurumu; canli: Pick<Canli, "dugme"> }) {
  return (
    <>
      <span className="vt-tel__cip">{ORNEK}</span>
      {durum.hareket && (
        <button type="button" className="vt-oynat" onClick={canli.dugme} aria-label={durum.oynuyor ? "Akışı duraklat" : "Akışı oynat"}>
          <svg className="vt-oynat__im" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d={durum.oynuyor ? "M4 3h3v10H4zM9 3h3v10H9z" : "M5 3v10l8-5z"} /></svg>
          <span className="vt-oynat__ad">{durum.oynuyor ? "Duraklat" : "Oynat"}</span>
        </button>
      )}
    </>
  );
}

/** Telemetri şeridi: solda etkin an ve rozeti, yanında dört ölçüm tek yatay satırda (aralık ölçümünün sütunu daha geniştir).
 *  Rakamlar eş genişliklidir (tabular-nums) ve sütunlar sabittir: an değişirken şerit kaymaz. `yalin` şeritte (hero konsolu)
 *  örnek etiketi ve oynatma denetimi çizilmez: onlar sekme çubuğundadır. */
export function Telemetri({ okuma, durum, canli, yalin = false }: { okuma: Okuma; durum: OynatmaDurumu; canli: Pick<Canli, "dugme" | "vurgula">; yalin?: boolean }) {
  return (
    <div className={yalin ? "vt-tel vt-tel--yalin" : "vt-tel"}>
      <p className="vt-tel__zaman"><b>{okuma.etiket}</b><span className={`vt-tel__rozet vt-tel__rozet--${okuma.rozetTonu}`}>{okuma.rozet}</span></p>
      {!yalin && <Denetim durum={durum} canli={canli} />}
      <dl className="vt-tel__olcumler">
        {okuma.olcumler.map((o, i) => (
          <div key={i} className={o.ton === "bant" ? "vt-olcum vt-olcum--genis" : "vt-olcum"} onPointerEnter={() => canli.vurgula(o.katman ?? null)} onPointerLeave={() => canli.vurgula(null)}>
            <dt>{o.ton && <i className={`vt-tim vt-tim--${o.ton}`} aria-hidden="true" />}{o.ad}</dt>
            <dd className={o.yon && `vt-olcum__deger--${o.yon}`}>{o.deger}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** Gösterge: her seri bir aç / kapat düğmesidir (aria-pressed = seri açık). Tıklanan seri tuvalde hemen kapanır ya da geri
 *  gelir; açık bir düğmenin üzerine gelinince yalnız o seri tam, öteki açık seriler kısık çizilir. Kapalı düğme soluk ve üstü
 *  çizilidir; üzerine gelinen düğme parlak çerçeve alır, öteki açık düğmeler kısılır. Dokunmada «üzerine gelme» yoktur
 *  (vurgu takılı kalmasın): parmak yalnız açar / kapatır. Kanca kullanmaz: düz işlevdir. */
export function Gosterge({ model, durum, canli }: { model: GorunumModeli; durum: Pick<OynatmaDurumu, "vurgu" | "gizli">; canli: Pick<Canli, "vurgula" | "gizle"> }) {
  return (
    <ul className="vt-tlejant" role="list" aria-label="Grafik serileri">
      {model.lejant.map((l) => {
        const acik = !durum.gizli.includes(l.katman);
        const ek = !acik || !durum.vurgu ? "" : durum.vurgu === l.katman ? " vt-tlejant__dugme--secili" : " vt-tlejant__dugme--kisik";
        return (
          <li key={l.katman} className="vt-tlejant__oge">
            <button type="button" className={`vt-tlejant__dugme${ek}`} aria-pressed={acik}
              onClick={() => canli.gizle(l.katman)} onPointerLeave={() => canli.vurgula(null)}
              onPointerEnter={(e: PointerEvent) => { if (e.pointerType !== "touch") canli.vurgula(l.katman); }}>
              <i className={`vt-tim vt-tim--${l.ton}`} aria-hidden="true" /><span className="vt-tlejant__ad">{l.ad}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** Şerit + çizim alanı + gösterge. `yalin`: örnek etiketi ve oynatma denetimi dışarıda (hero konsolunun sekme çubuğunda). */
export function Tuval({ model, canli, yalin = false }: { model: GorunumModeli; canli: Canli; yalin?: boolean }) {
  const { durum } = canli;
  const okuma = model.okuma(durum.adim);
  return (
    <div className="vt-tuval">
      <Telemetri okuma={okuma} durum={durum} canli={canli} yalin={yalin} />
      <div className={`vt-cizim__alan vt-cizim__alan--${model.tur}`} ref={canli.alan} role="slider" tabIndex={0} aria-orientation="horizontal"
        aria-label={`${ANLATIM[model.tur]} ${KULLANIM} ${TEMSILI_NOT}`}
        aria-valuemin={0} aria-valuemax={model.adet - 1} aria-valuenow={durum.adim} aria-valuetext={okuma.sesli} {...canli.olaylar}>
        <canvas className="vt-cizim__tuval" ref={canli.tuval} aria-hidden="true" />
      </div>
      <Gosterge model={model} durum={durum} canli={canli} />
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
