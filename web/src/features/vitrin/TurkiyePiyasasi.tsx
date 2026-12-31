import { ALARM_VARSAYILAN, ALARM_SECILEBILIR } from "./rakamlar";
import { Ikon, type IkonAdi } from "./Ikon";

/** Türkiye piyasası (/yontem#para): bölüm başı ve üç paragraflık giriş (kim bildirir · lisanssızda ne olur · hangi tarih
 *  neyi değiştirir), altında beş eylemsiz bej kart (üstte üç, altta iki geniş). Vaat sınırları: TPYS'ye otomatik gönderim
 *  yok; panelde görülen tutar bizim hesabımızdır, resmî fatura ve uzlaştırmanın yerine geçmez. Bülten sınaması kayıttaki
 *  gibi (docs/UZLASTIRMA-PAKETI-2026-10-29.md «#4»). «Ön hesap» etiketi panel sözleşmesiyle aynı (lib/onHesap.ts). */
const KARTLAR: readonly { ikon: IkonAdi; ad: string; etiket: string; metin: string; kunye: readonly string[] }[] = [
  { ikon: "program", ad: "Üretim programı", etiket: "Bir gün önce, 15:30'a kadar",
    metin: "Ertesi günün programını (KGÜP) ve verilebilecek en yüksek güç (EAK) dosyasını son bildirim saatinden (15:30) önce panelden indirirsiniz. EAK gece için ayrıca düşürülmez; bildirmeden önce denetleyin. İsterseniz alarm açarsınız: 15:30 geçtiğinde program hazırlanamamışsa ya da TEİAŞ'ın bildirim sistemine (TPYS) yüklediğiniz dosyayı panele de yüklememişseniz size haber verir.",
    kunye: ["saatlik", "KGÜP ve EAK", "isteğe bağlı alarm"] },
  { ikon: "uzlastirma", ad: "Sapma ve dengesizlik", etiket: "Ay boyunca, gün gün",
    metin: "KÜPST ile EDT ayrı hesaplanır; kural ve fiyat kaynağı yanında yazar. Birim fiyat hesabı, piyasa işletmecisinin iki günlük bülteniyle 45 saatte karşılaştırılmıştır (en büyük fark 0,0043 TL). Karşılaştırma yalnız dengesizliğin birim fiyatını kapsar. 1 Ocak 2027'den itibaren dengesizlik tutarı «Ön hesap — kurum teyidi bekliyor» etiketiyle ayrılır ve kesin toplama katılmaz.",
    kunye: ["KÜPST ve EDT ayrı", "kural ve fiyat kaynağı yazılı", "2027: ön hesap"] },
  { ikon: "disaAktar", ad: "Dosya ve API", etiket: "İstediğiniz an",
    metin: "KGÜP ve EAK dosyaları, TPYS'nin saatlik CSV düzenine göre hazırlanır. Dosya düzenini ve ondalık ayracı (nokta) ilk yüklemede denetleyin. Dosyayı siz yüklersiniz; PVQuant TPYS'ye otomatik gönderim yapmaz. Saatlik tahmini yazılım bağlantısıyla (API) kendi sisteminize de alabilirsiniz.",
    kunye: ["KGÜP ve EAK, CSV", "saatlik", "API anahtarı"] },
  { ikon: "alarm", ad: "Alarm kuralları", etiket: "Her gün",
    metin: `Kurallar verinizi ve tahminin hatasını her gün denetler, sorun görürse size haber verir. ${ALARM_VARSAYILAN} kural açık gelir: veri gelmediğinde ve tahmin hatası arttığında. ${ALARM_SECILEBILIR} kuralı santralinize göre siz açarsınız. Sabah, açık alarmlar panelde hazırdır.`,
    kunye: ["veri", "program", "performans"] },
  { ikon: "guncelleme", ad: "Gün içi güncelleme", etiket: "Sabah tahmininden sonra",
    metin: "Tahmin gün içinde yenilenir; önceki hâlleri kayıtta kalır. Yeni tahmin ile panele yüklediğiniz program (yüklemediyseniz PVQuant'ın önerisi) arasındaki fark belirginse panel, hangi saatleri hâlâ güncelleyebileceğinizi gösterir. Programı TPYS'de siz güncellersiniz (KGÜP revizyonu); PVQuant revize dosya üretmez.",
    kunye: ["gün içinde yenilenir", "öneri panelde", "önceki hâller kayıtta"] },
];

export function TurkiyePiyasasi() {
  return (
    <section className="vt-bolum" id="para" aria-labelledby="vt-para-baslik">
      <div className="vt-kap">
        <h2 className="vt-h2" id="vt-para-baslik">Sapma ve dengesizlik tutarını izleyin</h2>
        <div className="vt-bolum__giris vt-bolum__giris--genis">
          <p className="vt-orta">Lisanslı santralin ertesi gün saat saat ne üreteceği TEİAŞ'a önceden bildirilir: üretim programı (KGÜP). Bildirimi siz ya da toplayıcınız yapar. Üretim ile son güncellenen program arasındaki fark izin verilen payı aşarsa KGÜP sapma tutarı (KÜPST) doğar. Sektörde dengesizlik maliyeti denen enerji dengesizlik tutarı (EDT) ise piyasada satılan ile üretilen elektrik arasındaki farktan doğar ve dengeden sorumlu tarafın hesabına yazılır; borç da alacak da olabilir.</p>
          <p className="vt-orta">Lisanssız santralde bildirimi, santral dağıtıma bağlıysa görevli tedarik şirketi ya da toplayıcı, iletime bağlıysa santral sahibi yapar. Program sapmasının tutarı önce görevli tedarik şirketine ya da toplayıcıya yazılır; bu tutar sizden istenebilir, ödenmezse alacağınızdan düşülebilir.</p>
          <p className="vt-orta">Her saatin tutarı, o tarihte yürürlükte olan kuralla hesaplanır. Dengesizlik tutarı ise 1 Ocak 2027'den itibaren, kurum teyidi gelene kadar ön hesaptır. Dengeleme güç piyasasında 15 dakikalık uzlaştırma 1 Ocak 2028'den önce başlamaz; program dosyaları saatliktir.</p>
        </div>
        <div className="vt-izgara vt-izgara--5">
          {KARTLAR.map((k) => (
            <article key={k.ad} className="vt-kart">
              <Ikon ad={k.ikon} sinif="vt-kart__ikon" />
              <h3 className="vt-kart__ad">{k.ad}</h3>
              <p className="vt-kart__etiket">{k.etiket}</p>
              <p className="vt-kart__metin">{k.metin}</p>
              <ul className="vt-cipler" role="list">{k.kunye.map((d) => <li key={d} className="vt-cip">{d}</li>)}</ul>
            </article>
          ))}
        </div>
        <p className="vt-dipnot vt-bolum__son">Panelde gördüğünüz TL tutarları, kendi santralinizin verisiyle yaptığımız hesaptır. Resmî uzlaştırma sonucunun ve faturanın yerine geçmez.</p>
      </div>
    </section>
  );
}
