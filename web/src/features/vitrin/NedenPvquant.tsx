import { BANT_UFKU_GUN } from "./ufuk";
import { ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "./rakamlar";
import { Ikon, Ok, type IkonAdi } from "./Ikon";

/** «Neden PVQuant»: beyaz zeminde sekiz bej kart (masaüstünde 4 × 2, orta genişlikte 2 × 4); kartta ikon, başlık, tek
 *  paragraf ve gerekiyorsa tek düğme. Her cümle sayfanın başka yerinde de yazılı ürün gerçeğidir; sayılar rakamlar.ts /
 *  ufuk.ts'ten. Kanıtsız yüzde, veri sağlayıcı adı ve müşteri iması yok. Ayar «her ay denenir» diye anlatılır;
 *  «o tarihte yürürlükte olan kural» cümlesi 2027 ön hesabı istisnasıyla birlikte durur. */
const KARTLAR: readonly { ikon: IkonAdi; ad: string; metin: string; bag?: readonly [string, string] }[] = [
  { ikon: "kalibrasyon", ad: "Santrale özel ayar",
    metin: "Tahmin; panel eğimi ve yönü, kurulu güç, inverter sınırı ve kayıplarla başlar. Üretim veriniz güncel kaldıkça her ay tahmin hesabı için yeni bir ayar denenir; kalite denetimini geçmezse önceki ayar kalır." },
  { ikon: "aralik", ad: "Tahminin aralığı",
    metin: `İlk ${BANT_UFKU_GUN} günün her saati için bir alt, bir üst değer verilir. Aralık genişse o saatin üretimi daha belirsizdir.`,
    bag: ["Aralık nasıl ayarlanır", "/yontem#yt-disiplin"] },
  { ikon: "kayit", ad: "Değiştirilmeyen tahmin",
    metin: "Yayımlanan tahmin sonradan değiştirilmez. Her gece, gelen ölçümle aynı kurala göre karşılaştırılır; sonuçlar gün gün birikir.",
    bag: ["Yöntemi okuyun", "/yontem"] },
  { ikon: "kural", ad: "Tarihine göre kural",
    metin: `Her saatin tutarı, o tarihte yürürlükte olan mevzuat kuralıyla hesaplanır; ${KURAL_SICILI_KAYDI} kural kaydı tutulur. Dengesizlik tutarı, 1 Ocak 2027'den itibaren kurum teyidi gelene kadar ön hesaptır.` },
  { ikon: "alarm", ad: "Alarm kuralları",
    metin: `Veri gelmedi mi, tahmin hatası arttı mı: bu ${ALARM_VARSAYILAN} kural açık gelir. ${ALARM_SECILEBILIR} kuralı santralinize göre siz açarsınız.` },
  { ikon: "kurulum", ad: "Sahada kurulum yok",
    metin: "Sahada donanım kurulmaz, mevcut sistemlerinize müdahale edilmez. Lisanslı santralde gerçekleşen üretim, santraliniz bir kez eşlendikten sonra kamuya açık üretim kaydından her gece alınır; lisanssız santralde veriyi siz yüklersiniz." },
  { ikon: "veri", ad: "Veriniz sizindir",
    metin: "Kuruluş verisi veritabanı düzeyinde yalıtılır, izniniz olmadan paylaşılmaz ve dilediğiniz an dışa aktarılır.",
    bag: ["Veri güvenliği ve KVKK", "/yontem#kvkk"] },
  { ikon: "disaAktar", ad: "Dosya ve API",
    metin: "Program dosyalarını ve saatlik verileri (Excel, JSON) panelden indirirsiniz. Tahmini, programı ve gerçekleşen üretimi yazılım bağlantısıyla (API) kendi sisteminize de alabilirsiniz." },
];

export function NedenPvquant() {
  return (
    <section className="vt-bolum" id="neden" aria-labelledby="vt-neden-baslik">
      <div className="vt-kap">
        <h2 className="vt-h2 vt-bolum__baslik" id="vt-neden-baslik">Neden PVQuant</h2>
        <div className="vt-izgara vt-izgara--4">
          {KARTLAR.map((k) => (
            <article key={k.ad} className="vt-kart">
              <Ikon ad={k.ikon} sinif="vt-kart__ikon" />
              <h3 className="vt-kart__ad">{k.ad}</h3>
              <p className="vt-kart__metin">{k.metin}</p>
              {k.bag && <a className="vt-dugme vt-dugme--ana vt-kart__dugme" href={k.bag[1]}>{k.bag[0]}<Ok /></a>}
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
