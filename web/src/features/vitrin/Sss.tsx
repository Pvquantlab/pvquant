import type { ReactNode } from "react";
import { Ikon } from "./Ikon";

/** SSS: bej bantta başlık, altında beyaz satırlar (details / summary; JavaScript gerekmez). Yanıtlar yalnız canlıda açık
 *  olan lisanslı / lisanssız GES santral akışını anlatır. Kapalı portföy işleri tek soruda ve «canlı panelde açık değildir»
 *  diliyle anılır; vaat edilmez. Doğruluk yüzdesi, model ya da veri sağlayıcı adı yok; sayı yalnız mevzuat değeri.
 *  «Ön hesap» etiketi panel sözleşmesiyle aynı sözcüklerle (lib/onHesap.ts). */
const SORULAR = [
  ["Kurulum gerekir mi?",
   "Gerekmez. Hesabınızı biz açarız; sahada donanım kurulmaz ve mevcut sistemlerinize müdahale edilmez. Lisanslı santralde gerçekleşen üretim, santraliniz bir kez eşlendikten sonra kamuya açık üretim kaydından her gece alınır; üretim (SCADA) verilerinizi dilediğiniz zaman panelden yükleyebilirsiniz."],
  ["SCADA verisi olmadan çalışır mı?",
   "Evet. Santralin temel bilgileriyle (konum, kurulu güç, panel yerleşimi) tahmin üretilir. Üretim veriniz güncel kaldıkça aylık periyodik kalibrasyonda tahmin hesabı için santralinize özel yeni bir ayar denenir; kalite denetimini geçmezse önceki ayar kalır. Gerçekleşen üretim geldikçe doğruluk sonuçlarınız panelde birikir."],
  ["Fiyatlandırma nasıl belirleniyor?",
   "Süreç pilotla başlar. Abonelik aylıktır; teklif, seçtiğiniz pakete, santral sayınıza ve santrallerinizin kurulu gücüne (MW) göre hazırlanır. Sayfada fiyat rakamı yazmaz; başvurunuzun ardından teklifimiz kurumsal e-posta adresinize iletilir."],
  ["Doğruluk değerleri neye dayanıyor?",
   <>Tüm doğruluk değerleri ölçüme dayanır: tahminler her gece, gerçekleşen üretimle aynı yöntemle karşılaştırılır; sonuçlar panelde birikir ve yayımlanan tahmin sonradan değiştirilmez. Kullanılan yöntem ve ölçüt tanımları <a className="vt-metin-bag" href="#dogruluk">bu sayfadaki doğruluk bölümünde</a> ve Yöntem sayfasında yer alır.</>],
  ["Tahminlerinize neden güvenelim?",
   "Tahminin nasıl oluştuğu açıktır: santralinizin konumu, kurulu gücü ve panel yerleşimiyle başlar; üretim veriniz güncel kaldıkça aylık periyodik kalibrasyonda yeni bir ayar denenir, kötümser–iyimser aralık geçmiş tahmin hatalarına göre ayarlanır ve sonuç her gece ölçülür. Güven bizden değil ölçümden gelir: tahmin her gece aynı kuralla, dünü tekrarlayan yöntemle ve birleşik referansla kıyaslanır; yayımlanan tahmin sonradan değiştirilmez."],
  ["Verilerimizin güvenliği nasıl sağlanıyor?",
   "Verileriniz kurumunuza aittir ve veritabanı düzeyinde yalıtılmış tutulur; izniniz olmadan başka bir kurumla paylaşılmaz. Verinizi dilediğiniz an dışa aktarabilirsiniz. Denetim izi değiştirilemez ve silinemez; hesap kapatmada silme talebiniz yasal saklama ve denetim ilkeleri çerçevesinde işlenir. Veri iletimi TLS ile şifrelenir."],
  ["Lisanssız santralim var; PVQuant bana ne sağlar?",
   "Santralinizin yarın saat saat ne üreteceğinin tahminini görür, üretim verisi gelince gerçekleşenle karşılaştırırsınız; ışınım ölçümünüz varsa performans oranı da hesaplanır. Veriyi siz yüklersiniz: panelden dosya olarak ya da API eklentisiyle. Programı, dağıtıma bağlı santralde görevli tedarik şirketi ya da toplayıcı, iletime bağlı santralde sahibi bildirir. Program sapmasının tutarı önce görevli tedarik şirketine ya da toplayıcıya yazılır; bu tutar sizden istenebilir, ödenmezse alacağınızdan düşülebilir."],
  ["Programı piyasa sistemine PVQuant mı iletiyor, fatura kimin sorumluluğunda?",
   "PVQuant üretim programı (KGÜP) ve EAK dosyalarını hazırlar; dosyayı piyasa sistemine (TPYS) siz yüklersiniz, otomatik gönderim yapılmaz. Panelde gördüğünüz tutarlar bizim hesabımızdır; resmî uzlaştırma bildiriminin ve faturanın yerine geçmez. Fatura ve uzlaştırma sorumluluğu piyasa katılımcısında kalır."],
  ["1 Ocak 2027 kuralları hesaba nasıl yansıyor?",
   "Her saatin tutarı, o tarihte yürürlükte olan kuralla hesaplanır. Enerji dengesizlik tutarında 1 Ocak 2027'den itibaren uygulanacak Dengeleme ve Uzlaştırma Yönetmeliği (DUY) formülü için kurum teyidi beklenmektedir; bu tutarlar «Ön hesap — kurum teyidi bekliyor» etiketiyle ayrı gösterilir ve kesin toplama katılmaz. Dengeden sorumlu grup (DSG) üyesi için yeni dengesizlik eşiği 1 Ocak 2027'den itibaren geçerlidir (Karar 15046). Dengeleme güç piyasasında 15 dakikalık uzlaştırma, DUY geçici madde 40 uyarınca 1 Ocak 2028'den önce başlamaz; program dosyaları saatliktir."],
  ["Pilot nasıl işliyor, neyi kapsıyor?",
   "Pilot, başvurunuzun ardından sizinle belirlenen santralle başlar: hesabınızı biz açarız, tahmin ilk geceden üretilir ve gerçekleşen üretiminiz geldikçe doğruluk sonuçlarınız birikir. Pilotun kapsamı: saatlik tahmin ve aralık, üretim programı dosyaları, doğruluk sonuçları ve temel alarm kuralları. Sapma ve dengesizlik tutarları, aylık rapor ve API erişimi abonelik paketlerindedir. Pilotun süresi ve koşulları teklifte yazılır."],
  ["Toplayıcı ya da DSG portföy işlemleri panelde var mı?",
   "Bu sayfa yalnız bugün canlıda açık olan santral akışını anlatır. Toplu program dosyaları, üye dağılımı, uzlaştırma belgesi kıyası ve aylık portföy raporu canlı panelde açık değildir. Portföy ihtiyacınız varsa formda rolünüzü seçin; kapsamı size döndüğümüzde birlikte değerlendiririz."],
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
