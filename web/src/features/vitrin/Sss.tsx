import type { ReactNode } from "react";
import { Ikon } from "./Ikon";

/** SSS (29.12.2026 Solargis katmanı): bej bantta başlık, altında beyaz satırlar (details / summary; JavaScript gerekmez).
 *  Yanıtlar yalnız bugün canlıda açık olan lisanslı / lisanssız GES santral akışını anlatır. Kapalı portföy işleri (toplu
 *  program, üye dağılımı, uzlaştırma belgesi kıyası, aylık portföy raporu) tek soruda ve «canlı panelde açık değildir»
 *  diliyle anılır; vaat edilmez. Kalibrasyon «aylık periyodik»; doğruluk yüzdesi, model ya da veri sağlayıcı adı yok;
 *  sayı yalnız mevzuat değeri (tarih, karar no). «Ön hesap» etiketi panel sözleşmesiyle aynı sözcüklerle (lib/onHesap.ts). */
const SORULAR = [
  ["Kurulum gerekir mi?",
   "Gerekmez. Hesabınızı biz açarız; sahada donanım kurulmaz ve mevcut sistemlerinize müdahale edilmez. Lisanslı santralde gerçekleşen üretim, santraliniz bir kez eşlendikten sonra kamuya açık üretim kaydından her gece alınır; üretim (SCADA) verilerinizi dilediğiniz zaman panelden yükleyebilirsiniz."],
  ["SCADA verisi olmadan çalışır mı?",
   "Evet. Santralin temel bilgileriyle (konum, kurulu güç, panel yerleşimi) tahmin üretilir. Üretim verileriniz yüklendikçe tahmin, aylık periyodik kalibrasyonla santralinize özel olarak ayarlanır; gerçekleşen üretim geldikçe doğruluk sonuçlarınız panelde birikir."],
  ["Fiyatlandırma nasıl belirleniyor?",
   "Süreç pilotla başlar. Abonelik aylıktır; teklif, seçtiğiniz pakete, santral sayınıza ve santrallerinizin kurulu gücüne (MW) göre hazırlanır. Sayfada fiyat rakamı yazmaz; başvurunuzun ardından teklifimiz kurumsal e-posta adresinize iletilir."],
  ["Doğruluk değerleri neye dayanıyor?",
   <>Tüm doğruluk değerleri ölçüme dayanır: tahminler her gece, gerçekleşen üretimle aynı yöntemle karşılaştırılır; sonuçlar panelde birikir ve geçmiş kayıtlar değiştirilemez. Kullanılan yöntem ve ölçüt tanımları <a className="vt-metin-bag" href="#dogruluk">bu sayfadaki doğruluk bölümünde</a> ve Yöntem sayfasında yer alır.</>],
  ["Tahminlerinize neden güvenelim?",
   "Tahminin nasıl oluştuğu açıktır: santralinizin yapısından başlar, geçmiş üretiminizle aylık periyodik kalibrasyondan geçer, iyimser–kötümser aralık geçmiş hatalara göre kurulur ve her gece sonuç ölçülür. Güven bizden değil ölçümden gelir: tahmin her gece basit yönteme ve sıkı referansa karşı aynı kuralla sınanır; geçmiş değiştirilmez."],
  ["Verilerimizin güvenliği nasıl sağlanıyor?",
   "Verileriniz kurumunuza aittir ve veritabanı düzeyinde yalıtılmış tutulur; izniniz olmadan başka bir kurumla paylaşılmaz. Verinizi dilediğiniz an dışa aktarabilirsiniz. Denetim izi değiştirilemez ve silinemez; hesap kapatmada silme talebiniz yasal saklama ve denetim ilkeleri çerçevesinde işlenir. Veri iletimi TLS ile şifrelenir."],
  ["Lisanssız santralim var; PVQuant bana ne sağlar?",
   "Dağıtıma bağlı lisanssız santralde dengesizlik tutarı ve KGÜP sapması size değil görevli tedarik şirketine yansır. PVQuant bu durumda saatlik üretim beklentisi, doğruluk takibi ve performans izleme sağlar. TL kalemleri yalnız dengeden sorumlu segmentlerde gösterilir."],
  ["Programı piyasa sistemine PVQuant mı iletiyor, fatura kimin sorumluluğunda?",
   "PVQuant üretim programı (KGÜP) ve EAK dosyalarını hazırlar; dosyayı piyasa sistemine (TPYS) siz yüklersiniz, otomatik gönderim yapılmaz. Panelde gördüğünüz uzlaştırma kalemleri yürürlükteki kuralla yapılmış yeniden hesaptır; resmî uzlaştırma bildiriminin ve faturanın yerine geçmez. Fatura ve uzlaştırma sorumluluğu piyasa katılımcısında kalır."],
  ["1 Ocak 2027 kuralları hesaba nasıl yansıyor?",
   "Kural motoru tarihlidir: her teslim saati, o tarihte yürürlükte olan kuralla hesaplanır; 1 Ocak 2027'den itibaren geçerli kurallar (Karar 15046) kural sicilinde yer alır. 2027 teslim saatlerinin enerji dengesizlik tutarı için kurum teyidi beklenmektedir; bu tutarlar «Ön hesap — kurum teyidi bekliyor» etiketiyle ayrı gösterilir ve kesin toplama katılmaz. 15 dakikalık uzlaştırma, DUY geçici madde 40 uyarınca 1 Ocak 2028'den önce başlamaz; program dosyaları saatliktir."],
  ["Pilot nasıl işliyor, neyi kapsıyor?",
   "Pilot, başvurunuzun ardından sizinle belirlenen santralle başlar: hesabınızı biz açarız, tahmin ilk geceden üretilir ve gerçekleşen üretiminiz geldikçe doğruluk sonuçlarınız birikir. Pilotun kapsamı: saatlik tahmin ve aralık, üretim programı dosyaları, doğruluk sonuçları ve temel alarm kuralları. Uzlaştırma kalemleri, aylık dönem raporu ve API erişimi abonelik paketlerindedir. Pilotun süresi ve koşulları teklifte yazılır."],
  ["Toplayıcı ya da DSG portföy işlemleri panelde var mı?",
   "Bu sayfa yalnız bugün canlıda açık olan santral akışını anlatır. Toplu program dosyaları, üye dağılımı, uzlaştırma belgesi kıyası ve aylık portföy raporu canlı panelde açık değildir. Portföy ihtiyacınızı başvuru formunda belirtirseniz kapsamı sizinle ayrıca değerlendiririz."],
] as const satisfies readonly (readonly [string, ReactNode])[];

export function Sss() {
  return (
    <section className="vt-bolum vt-bolum--bej" id="sss" aria-labelledby="vt-sss-baslik">
      <div className="vt-kap">
        <h2 className="vt-h2 vt-bolum__baslik" id="vt-sss-baslik">Sık sorulan sorular</h2>
        <div className="vt-sss">
          {SORULAR.map(([soru, cevap]) => (
            <details key={soru} className="vt-sss__oge">
              <summary>{soru}<Ikon ad="asagi" sinif="vt-sss__ok" /></summary>
              <p>{cevap}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}
