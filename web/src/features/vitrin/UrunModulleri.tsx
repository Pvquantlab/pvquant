import type { ReactNode } from "react";
import { BANT_UFKU_GUN, UFUK_TAHMIN, UFUK_BANT } from "./ufuk";
import { Ok, Onay } from "./Ikon";
import { TahminGorsel, ProgramGorsel, SapmaGorsel, RaporGorsel } from "./UrunGorselleri";

/** «PVQuant nedir?» + ürün modülleri: bej bantta solda tanım, sağda onay imli liste; ardından görsel ve metnin sağ–sol
 *  dönüşümlü dizildiği dört modül satırı. Yalnız canlıda açık olan tek santral akışı anlatılır. Vaat sınırı: TPYS'ye
 *  otomatik gönderim yok; panelde görülen tutar bizim hesabımızdır, resmî sonucun yerine geçmez; her ay yeni ayar DENENİR.
 *  Bülten cümlesi kayıttaki gibi (docs/UZLASTIRMA-PAKETI-2026-10-29.md «#4»); yalnız dengesizliğin birim fiyatını kapsar. */
const OZET: readonly string[] = [
  `Saatlik üretim tahmini, ${UFUK_TAHMIN}`,
  `Kötümser–iyimser aralık, ${UFUK_BANT} için`,
  "TEİAŞ'a bildirilen program (KGÜP) ve en yüksek güç (EAK) için saatlik dosya",
  "KGÜP sapma tutarı (KÜPST) ve dengesizlik tutarı (EDT), ayrı ayrı",
  "Aylık rapor; saatlik veriler Excel ya da JSON dosyası olarak",
];

const MODULLER: readonly { baslik: string; govde: readonly ReactNode[]; bag: readonly [string, string]; gorsel: ReactNode }[] = [
  {
    baslik: "Yarını saat saat, aralığıyla görün",
    govde: [
      `Santralinizin saat saat ne üreteceği ${UFUK_TAHMIN} hesaplanır. İlk ${BANT_UFKU_GUN} günün her saati için bir alt, bir üst değer de verilir: kötümser–iyimser aralık. Yeterli geçmiş birikince aralık, bu santralde yapılan tahmin hatalarına göre ayarlanır.`,
      "Aralık genişse o saatin üretimi daha belirsizdir. Programı siz bildiriyorsanız alt değere mi üst değere mi yakın vereceğinize bu aralığa bakarak karar verirsiniz.",
    ],
    bag: ["Aralık nasıl ayarlanır", "/yontem#yt-disiplin"],
    gorsel: <TahminGorsel />,
  },
  {
    baslik: "Üretim programınız bildirim saatinden önce hazır",
    govde: [
      "Programı siz bildiriyorsanız ertesi günün üretim programı (KGÜP) ve verilebilecek en yüksek güç (EAK) dosyalarını son bildirim saatinden (15:30) önce panelden indirirsiniz. EAK, santral bilginizden ve girdiğiniz kısıtlardan alınır; gece saatleri ve hava durumu için ayrıca düşürülmez, bildirmeden önce denetleyin.",
      "Dosyayı TEİAŞ'ın bildirim sistemine (TPYS) siz yüklersiniz; PVQuant TPYS'ye otomatik gönderim yapmaz. İsterseniz bir alarm açarsınız: 15:30 geçtiğinde program hazırlanamamışsa ya da TPYS'ye bildirdiğiniz dosyayı panele de yüklememişseniz size haber verir.",
    ],
    bag: ["Türkiye piyasası akışı", "/yontem#para"],
    gorsel: <ProgramGorsel />,
  },
  {
    baslik: "Sapma ve dengesizlik tutarını izleyin",
    govde: [
      "Üretim ile son güncellenen program arasındaki fark izin verilen payı aşarsa KGÜP sapma tutarı (KÜPST) doğar. Dengesizlik tutarı (EDT) ise piyasada satılan ile üretilen elektrik arasındaki farktan doğar; borç da alacak da olabilir. Panel ikisini ayrı hesaplar. Ne kadar sattığınızı santral ayarlarında belirtmezseniz panel, satışı programa eşit sayar.",
      "Birim fiyat hesabı, piyasa işletmecisinin iki günlük bülteniyle 45 saatte karşılaştırılmıştır (en büyük fark 0,0043 TL). Bu karşılaştırma yalnız dengesizliğin birim fiyatını kapsar. Panelde gördüğünüz tutar bizim hesabımızdır; resmî uzlaştırma sonucunun yerine geçmez.",
    ],
    bag: ["Hesap nasıl yapılır", "/yontem#para"],
    gorsel: <SapmaGorsel />,
  },
  {
    baslik: "Aylık rapor ve saatlik veri dosyaları",
    govde: [
      "Ay kapanınca üretim ve tahmin tek raporda toplanır. Program bildiren santralde, tutarları görme yetkisi olan kullanıcının raporunda sapma ve dengesizlik tutarları da yer alır. Rapor panelden web sayfası olarak iner. Saatlik verileri Excel ya da JSON dosyası olarak ayrıca indirirsiniz.",
      "Aynı veriyi isterseniz yazılım bağlantısıyla (API) kendi sisteminize alırsınız. Veriniz sizindir: dilediğiniz an dışa aktarırsınız.",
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
              <p className="vt-orta">PVQuant, güneş santralinizin önümüzdeki günlerde <a className="vt-metin-bag" href="#urun">saat saat ne üreteceğini</a> hesaplayan bir web panelidir. Bu tahminden üretim programı dosyası hazırlar, programdan sapmanın ve dengesizliğin tutarını hesaplar, ay kapanınca rapor çıkarır.</p>
              <p className="vt-orta">Tahmin; santralinizin konumu, kurulu gücü ve panel yerleşimiyle başlar. Üretim veriniz güncel kaldıkça her ay tahmin hesabı için <a className="vt-metin-bag" href="#neden">santralinize özel yeni bir ayar</a> denenir; kalite denetimini geçmezse önceki ayar kalır. Sahada donanım kurulmaz.</p>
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
