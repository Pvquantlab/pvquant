import type { ReactNode } from "react";
import { TAHMIN_UFKU_GUN, BANT_UFKU_GUN, UFUK_TAHMIN, UFUK_BANT } from "./ufuk";
import { Ok, Onay } from "./Ikon";
import { TahminGorsel, ProgramGorsel, SapmaGorsel, RaporGorsel } from "./UrunGorselleri";

/** «PVQuant nedir?» + ürün modülleri (29.12.2026 Solargis katmanı): referansın ürün sayfası akışı — bej bantta solda tanım,
 *  sağda onay imli liste; ardından aynı bantta görsel ve metnin sağ–sol dönüşümlü dizildiği dört modül satırı.
 *  Her satır bugün canlıda açık olan tek santral akışının bir parçasıdır; görseller PVQuant'ın kendi arayüz kesitleridir.
 *  Vaat sınırı: piyasa sistemine otomatik gönderim yok; panelde görülen tutar yeniden hesaptır, resmî sonucun yerine geçmez;
 *  kalibrasyon aylık periyodiktir. Bülten cümlesi kayıttaki gibi (docs/UZLASTIRMA-PAKETI-2026-10-29.md «#4»). */
const OZET: readonly string[] = [
  `Saatlik üretim tahmini, ${UFUK_TAHMIN}`,
  `İyimser–kötümser aralık, ${UFUK_BANT} için`,
  "Üretim programı (KGÜP) ve EAK dosyası, saatlik TPYS CSV şablonunda",
  "EDT ve KÜPST, yürürlükteki kuralla ayrı ayrı",
  "Aylık dönem raporu ve Excel / JSON çalışma dosyası",
];

const MODULLER: readonly { baslik: string; govde: readonly ReactNode[]; bag: readonly [string, string]; gorsel: ReactNode }[] = [
  {
    baslik: "Yarını saat saat, aralığıyla görün",
    govde: [
      `Her saat için beklenen üretim ${TAHMIN_UFKU_GUN} güne dek hesaplanır; ilk ${BANT_UFKU_GUN} gün için her saate, santralin geçmiş hatalarına göre ayarlanmış bir iyimser–kötümser aralık eklenir.`,
      "Programı hangi seviyeden vereceğinizi aralığı görerek siz seçersiniz; tek bir sayıdan ibaret tahmin bu riski göstermez.",
    ],
    bag: ["Aralık nasıl kurulur", "/yontem#yt-disiplin"],
    gorsel: <TahminGorsel />,
  },
  {
    baslik: "Üretim programınız teslim saatinden önce hazır",
    govde: [
      "Yarının saatlik üretim programı (KGÜP) ve verilebilecek en yüksek güç (EAK) panelden dosya olarak iner: saatlik TPYS CSV şablonu düzeninde.",
      "Teslim saati için alarm kuralı açılabilir; kural açıkken program hazırlanamadıysa ya da bildirdiğiniz dosya panele yüklenmediyse uyarılırsınız. Dosyayı piyasa sistemine siz yüklersiniz; PVQuant TPYS'ye otomatik gönderim yapmaz.",
    ],
    bag: ["Türkiye piyasası akışı", "/yontem#para"],
    gorsel: <ProgramGorsel />,
  },
  {
    baslik: "Uzlaştırma kalemlerini yürürlükteki kuralla izleyin",
    govde: [
      "Program sapması KGÜP sapma tutarına (KÜPST), piyasa pozisyonundan sapma enerji dengesizlik tutarına (EDT) dönüşür. İki kalem ayrı izlenir; hesap tarihli kural motoruyla, fiyat kaynağı ve kural sürümü etiketiyle yapılır.",
      "Birim fiyat hesabı, piyasa işletmecisinin iki günlük bülteniyle 45 saatte karşılaştırılmıştır (en büyük fark 0,0043 TL). Panelde gördüğünüz tutar yeniden hesaptır; resmî uzlaştırma sonucunun yerine geçmez.",
    ],
    bag: ["Hesap nasıl yapılır", "/yontem#para"],
    gorsel: <SapmaGorsel />,
  },
  {
    baslik: "Aylık dönem raporu ve Excel\u00a0/\u00a0JSON çalışma dosyası",
    govde: [
      "Aylık dönem raporu panelden web sayfası olarak iner; saatlik seriler Excel ve JSON çalışma dosyası olarak dışa aktarılır.",
      "İsterseniz aynı veri API anahtarıyla doğrudan sisteminize akar. Veriniz sizindir: dilediğiniz an dışa aktarırsınız.",
    ],
    bag: ["Veri güvenliği ve KVKK", "/yontem#kvkk"],
    gorsel: <RaporGorsel />,
  },
];

export function UrunModulleri() {
  return (
    <div className="vt-bant">
      <section className="vt-bolum vt-nedir" id="nedir" aria-labelledby="vt-nedir-baslik">
        <div className="vt-kap">
          <div className="vt-nedir__ic">
            <div className="vt-nedir__sol">
              <h2 className="vt-h2" id="vt-nedir-baslik">PVQuant nedir?</h2>
              <p className="vt-orta">PVQuant, güneş santralleri (GES) için <a className="vt-metin-bag" href="#urun">gün öncesi saatlik üretim tahmini</a> üreten ve bu tahmini üretim programına, uzlaştırma kalemlerinin izlenmesine ve aylık dönem raporuna bağlayan bir web panelidir.</p>
              <p className="vt-orta">Tahmin santralinizin yapısından başlar, geçmiş üretiminizle <a className="vt-metin-bag" href="#neden">aylık periyodik kalibrasyondan</a> geçer; sahada donanım kurulmaz.</p>
            </div>
            <ul className="vt-onay vt-onay--buyuk" role="list">
              {OZET.map((m) => <li key={m}><Onay />{m}</li>)}
            </ul>
          </div>
        </div>
      </section>
      <section className="vt-bolum vt-moduller" id="urun" aria-labelledby="vt-urun-baslik">
        <div className="vt-kap">
          <h2 className="vt-gizli" id="vt-urun-baslik">Ürün modülleri</h2>
          {MODULLER.map((m, i) => (
            <article key={m.baslik} className={i % 2 === 0 ? "vt-satir" : "vt-satir vt-satir--ters"}>
              <div className="vt-satir__gorsel">{m.gorsel}</div>
              <div className="vt-satir__metin">
                <h3 className="vt-h3 vt-h3--buyuk">{m.baslik}</h3>
                {m.govde.map((p, j) => <p key={j}>{p}</p>)}
                <a className="vt-dugme vt-dugme--ana" href={m.bag[1]}>{m.bag[0]}<Ok /></a>
              </div>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
