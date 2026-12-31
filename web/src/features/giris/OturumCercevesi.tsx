import type { ReactNode } from "react";
import { BandImza } from "../sayfalar/BandImza";
import { GunesLogo } from "../vitrin/GunesLogo";
import { BANT_UFKU_GUN } from "../vitrin/ufuk";
import "./oturum.css";

const ZINCIR = [
  ["GHI", "küresel ışınım"], ["POA", "panel düzlemi"],
  ["T°", "hücre sıcaklığı"], ["kW", "AC güç"],
];

/** Müşteri girişi ve parola yenilemenin ortak hibrit çerçevesi (01.01.2027): solda koyu telemetri paneli, sağda beyaz form.
 *  Kök .vt sınıfını taşır (jetonlar, yazı tipi ve form kuralları vitrin.css'ten; ana pakette hazır). Belge sırası logo → form →
 *  tanıtım: logo tek öğedir, geniş ekranda koyu panelde, dar ekranda formun üstünde durur (yer değişimi oturum.css ızgarasında).
 *  Tanıtım metni vitrin doğruluk kurallarıyla yazılır: ayar koşulludur («veriniz güncel kaldıkça … denenir»), aralık yalnız ilk
 *  günler içindir, santralleri birlikte kapsayan işlemler canlıda açık olmadığı için anılmaz. */
export function OturumCercevesi({ children }: { children: ReactNode }) {
  return (
    <div className="vt oturum">
      <div className="oturum__logo">
        <a className="vt-logo" href="/" aria-label="PVQuant ana sayfa"><GunesLogo />PVQuant</a>
      </div>
      <main className="oturum__form-alan">
        <div className="oturum__form-kutu">{children}</div>
      </main>
      <div className="oturum__zemin" aria-hidden="true" />
      <aside className="oturum__tanitim" aria-labelledby="oturum-tanitim-baslik">
        <h2 className="oturum__baslik" id="oturum-tanitim-baslik">
          Santralinizin<br /><span className="oturum__vurgu">kendi fiziği</span>
        </h2>
        <p className="oturum__alt">
          Tahmin; panel geometrisi, kurulu güç ve inverter sınırlarıyla başlar. SCADA veya sayaç veriniz güncel
          kaldıkça her ay yeni ayar denenir; ilk {BANT_UFKU_GUN} gün için saatlik aralık verilir.
        </p>
        <ol className="oturum__zincir" aria-label="Işınımdan güce hesap adımları">
          {ZINCIR.map(([k, a]) => (
            <li key={k} className="oturum__halka">
              <span className="oturum__halka-ad">{k}</span>
              <span className="oturum__halka-aciklama">{a}</span>
            </li>
          ))}
        </ol>
        {/* v2.290: imza motifi — grafik anayasası (mavi = tahmin, amber = gerçekleşen) giriş ekranından itibaren tek çizimdir */}
        <figure className="oturum__figur">
          <div className="oturum__egri"><BandImza yukseklik={104} /></div>
          <figcaption>
            <p className="oturum__altyazi"><span>MAVİ BANT: KÖTÜMSER–İYİMSER ARALIK ·</span> <span>AMBER: GERÇEKLEŞEN</span></p>
            <p className="oturum__temsil">Temsili eğridir; gerçek santral verisi değildir.</p>
          </figcaption>
        </figure>
      </aside>
    </div>
  );
}
