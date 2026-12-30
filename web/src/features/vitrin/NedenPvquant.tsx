import { BANT_UFKU_GUN } from "./ufuk";
import { ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "./rakamlar";
import { Ikon, Ok, type IkonAdi } from "./Ikon";

/** «Neden PVQuant» (29.12.2026 Solargis katmanı): referansın «neden» ızgarası — beyaz zeminde üç sütun bej kart; kartta çizgi
 *  ikon, başlık, tek paragraf ve gerekiyorsa tek düğme. Sekiz kart masaüstünde 4 × 2, orta genişlikte 2 × 4 dizilir (son satırda boşluk kalmaz). Her cümle sayfanın başka yerinde de yazılı ürün gerçeğidir; sayılar
 *  rakamlar.ts / ufuk.ts'ten okunur. Kanıtsız doğruluk ya da kazanç yüzdesi, veri sağlayıcı adı ve müşteri iması yok.
 *  Kalibrasyon «aylık periyodik» anlatılır: sürekli öğrenme iması yok. */
const KARTLAR: readonly { ikon: IkonAdi; ad: string; metin: string; bag?: readonly [string, string] }[] = [
  { ikon: "kalibrasyon", ad: "Santrale özel kalibrasyon",
    metin: "Tahmin santralinizin yapısından başlar: panel eğimi ve yönü, kurulu güç, inverter sınırı ve kayıplar. Geçmiş üretim verinizle aylık periyodik kalibrasyondan geçer." },
  { ikon: "aralik", ad: "Tek sayı değil, aralık",
    metin: `İlk ${BANT_UFKU_GUN} gün için her saate iyimser–kötümser aralık eklenir; aralığın genişliği santralin geçmiş sınav sonuçlarıyla ayarlanır.`,
    bag: ["Aralık disiplini", "/yontem#yt-disiplin"] },
  { ikon: "kayit", ad: "Her gece ölçüm, değişmeyen kayıt",
    metin: "Günün tahmini, gerçekleşen üretimle her gece aynı kuralla karşılaştırılır. Sonuç birikir; geçmiş değiştirilmez.",
    bag: ["Yöntemi okuyun", "/yontem"] },
  { ikon: "kural", ad: "Tarihli kural motoru",
    metin: `Her teslim saati, o tarihte yürürlükte olan kuralla hesaplanır; ${KURAL_SICILI_KAYDI} tarihli kayıt, yürürlük tarihi ve dayanağıyla kural sicilinde.` },
  { ikon: "alarm", ad: "Gece nöbeti kurallarda",
    metin: `Veri kesildi mi, tahmin isabeti düştü mü: ${ALARM_VARSAYILAN} kural varsayılan izler; ${ALARM_SECILEBILIR} kural santralinize göre açılır.` },
  { ikon: "kurulum", ad: "Kurulumsuz başlangıç",
    metin: "Sahada donanım kurulmaz, mevcut sistemlerinize müdahale edilmez. Lisanslı santralde gerçekleşen üretim, santraliniz bir kez eşlendikten sonra kamuya açık üretim kaydından her gece alınır." },
  { ikon: "veri", ad: "Veriniz sizindir",
    metin: "Kuruluş verisi veritabanı düzeyinde yalıtılır, izniniz olmadan paylaşılmaz ve dilediğiniz an dışa aktarılır.",
    bag: ["Veri güvenliği ve KVKK", "/yontem#kvkk"] },
  { ikon: "disaAktar", ad: "Dosya ve API",
    metin: "KGÜP ve EAK dosyaları, Excel / JSON çalışma dosyası ve API anahtarıyla doğrudan sisteminize akış." },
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
