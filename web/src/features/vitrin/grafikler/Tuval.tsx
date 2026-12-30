import type { ReactNode } from "react";
import { ProgramCizim, SapmaCizim, TahminCizim } from "./Cizimler";
import { saatAdi } from "./bicim";
import type { GorunumModeli, Okuma } from "./gorunum";
import type { OynatmaDurumu } from "./oynatma";
import { useCanliOynatma, type Canli } from "./useCanliOynatma";

/** Canlı telemetri tuvali: açık sayfanın içindeki koyu grafik penceresi. Üstte telemetri şeridi (etkin saat + o saatin
 *  değerleri, sağda «Örnek santral görünümü» etiketi ve Duraklat / Oynat), altında çizim alanı.
 *  Çizim alanı tek bir kaydırıcı gibi davranır (role="slider"): fareyle ya da parmakla taranır, klavyede ok tuşlarıyla saat
 *  saat gezilir; etkin saatin değerleri ekran okuyucuya aria-valuetext ile okunur. Eksen yazıları HTML'dir (sabit punto,
 *  keskin); konumları sınıfla ya da ızgarayla verilir, satır içi stil yok. */
export const ORNEK = "Örnek santral görünümü";
export const TEMSILI_NOT = "Temsili gündür; gerçek santral verisi değildir.";

const Y_ISARET = [0, 25, 50, 75, 100] as const;
/** Eksen işaretleri saat diliminin başlangıç sınırıdır: «12:00» işareti [12:00, 13:00) diliminin sol kenarındadır. */
const PROGRAM_SAATLERI = [0, 6, 12, 18] as const;
const SAPMA_SAATLERI = [6, 9, 12, 15, 18] as const;
/** Dar tuvalde gizlenen ara işaretler (06 · 12 · 18 kalır); en dar tuvalde son işaretin yazısı da sığmaz, çizgisi kalır. */
const SAPMA_ARA = new Set<number>([9, 15]);
const SAPMA_SON = SAPMA_SAATLERI[SAPMA_SAATLERI.length - 1];

const ANLATIM: Record<GorunumModeli["tur"], string> = {
  tahmin: "Saatlik tahmin ve aralık grafiği. Şimdi çizgisinin solunda gerçekleşen üretim, sağında tahmin ve iyimser–kötümser aralık çizilir.",
  program: "Üretim programı grafiği. Teslim gününün saatlik programı, aynı saatlerin kötümser–iyimser aralığı içinde basamak basamak çizilir.",
  sapma: "Program ve gerçekleşen grafiği. Her saat bir sütundur; sütunun üstündeki yatay çizgi o saatin programıdır, aradaki fark eksik ya da fazla üretimdir.",
};
const KULLANIM = "Saatler arasında gezinmek için ok tuşlarını kullanın.";

/** Telemetri şeridi: solda etkin saat ve değerler, sağda örnek etiketi ve oynatma denetimi. Rakamlar eş genişliklidir
 *  (tabular-nums) ve her değerin en az genişliği sabittir: saat değişirken şerit kaymaz. */
export function Telemetri({ okuma, durum, dugme }: { okuma: Okuma; durum: OynatmaDurumu; dugme: () => void }) {
  return (
    <div className="vt-tel">
      <p className="vt-tel__zaman"><b>{okuma.etiket}</b>{okuma.simdi && <span className="vt-tel__simdi">şimdi</span>}</p>
      <span className="vt-tel__cip">{ORNEK}</span>
      {durum.hareket && (
        <button type="button" className="vt-oynat" onClick={dugme} aria-label={durum.oynuyor ? "Akışı duraklat" : "Akışı oynat"}>
          <svg className="vt-oynat__im" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d={durum.oynuyor ? "M4 3h3v10H4zM9 3h3v10H9z" : "M5 3v10l8-5z"} /></svg>
          <span className="vt-oynat__ad">{durum.oynuyor ? "Duraklat" : "Oynat"}</span>
        </button>
      )}
      <dl className="vt-tel__olcumler">
        {okuma.olcumler.map((o, i) => (
          <div key={i} className="vt-olcum">
            <dt><i className={`vt-tim vt-tim--${o.ton}`} aria-hidden="true" />{o.ad}</dt>
            <dd>{o.deger}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Eksen({ model }: { model: GorunumModeli }) {
  if (model.tur === "tahmin") {
    return <div className={`vt-xeksen vt-xeksen--${model.gunAdlari.length}`} aria-hidden="true">{model.gunAdlari.map((ad) => <span key={ad}>{ad}</span>)}</div>;
  }
  if (model.tur === "program") {
    return <div className="vt-xeksen vt-xeksen--4" aria-hidden="true">{PROGRAM_SAATLERI.map((s) => <span key={s}>{saatAdi(s)}</span>)}</div>;
  }
  // her işaret, adını taşıyan saat diliminin BAŞLANGIÇ sınırındadır (program grafiğiyle aynı kural): 12:00 işareti 12:00–13:00 sütununun sol kenarı
  const ilk = model.saatler[0].saat;
  return <div className="vt-xeksen vt-xeksen--15" aria-hidden="true">{SAPMA_SAATLERI.map((s) => <span key={s} className={`vt-kol--${s - ilk + 1}${SAPMA_ARA.has(s) ? " vt-xeksen__ara" : s === SAPMA_SON ? " vt-xeksen__son" : ""}`}>{saatAdi(s)}</span>)}</div>;
}

/** Sütun grafiğinin iki fark rengi (şeritte yalnız etkin saatin farkı görünür; lejant iki yönü de adlandırır). */
export function FarkLejanti() {
  return (
    <ul className="vt-tlejant" role="list">
      <li><i className="vt-tim vt-tim--eksik" aria-hidden="true" />Eksik üretim</li>
      <li><i className="vt-tim vt-tim--fazla" aria-hidden="true" />Fazla üretim</li>
    </ul>
  );
}

/** Şerit + çizim alanı. `kimlik` SVG tanımlarının (kırpma, ışık geçişi) kimliğine ön ektir: sayfada aynı görünüm iki kez
 *  çizilir (hero konsolu ve ürün panosu), kimlikler çakışmaz. */
export function Tuval({ model, canli, kimlik, lejant }: { model: GorunumModeli; canli: Canli; kimlik: string; lejant?: ReactNode }) {
  const { durum } = canli;
  const aktif = model.aktif(durum);
  const okuma = model.okuma(aktif);
  return (
    <div className="vt-tuval">
      <Telemetri okuma={okuma} durum={durum} dugme={canli.dugme} />
      <div className="vt-cizim">
        <span className="vt-cizim__birim" aria-hidden="true">%</span>
        <div className="vt-cizim__alan" ref={canli.alan} role="slider" tabIndex={0} aria-orientation="horizontal"
          aria-label={`${ANLATIM[model.tur]} ${KULLANIM} ${TEMSILI_NOT}`}
          aria-valuemin={0} aria-valuemax={model.adet - 1} aria-valuenow={aktif} aria-valuetext={okuma.sesli} {...canli.olaylar}>
          {Y_ISARET.map((v) => <i key={v} className={`vt-kilavuz vt-y--${v}`} />)}
          {Y_ISARET.map((v) => <span key={v} className={`vt-yet vt-y--${v}`}>{v}</span>)}
          {model.tur === "tahmin" && <TahminCizim model={model} durum={durum} kimlik={kimlik} />}
          {model.tur === "program" && <ProgramCizim model={model} durum={durum} aktif={aktif} kimlik={kimlik} />}
          {model.tur === "sapma" && <SapmaCizim model={model} durum={durum} aktif={aktif} />}
          {model.tur === "tahmin" && <span className={`vt-simdi vt-simdi--${model.duzen}`}>Şimdi</span>}
          {model.tur === "program" && <span className="vt-sinir-et vt-y--96">EAK</span>}
        </div>
        <Eksen model={model} />
      </div>
      {lejant}
    </div>
  );
}

/** Ürün panosundaki canlı grafik: ekrana girince boş tuvalden akar. `alt`, etkin saate bağlı pano içeriğidir
 *  (özet tablosu, kalem kartları): etkin saat ve taranıp taranmadığı verilir. */
export function CanliGrafik({ model, kimlik, lejant, alt }: { model: GorunumModeli; kimlik: string; lejant?: ReactNode; alt?: (aktif: number, durum: OynatmaDurumu) => ReactNode }) {
  const canli = useCanliOynatma({ gorunum: model, baslangic: "bas" });
  return (
    <>
      <Tuval model={model} canli={canli} kimlik={kimlik} lejant={lejant} />
      {alt?.(model.aktif(canli.durum), canli.durum)}
    </>
  );
}
