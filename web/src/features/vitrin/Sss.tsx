import type { ReactNode } from "react";

/** SSS (v2.384 + rakip analizi Ö13; 29.10: yedinci soru — lisanssız sahibine dürüst cevap, 04 §3.5).
 *  MKT01 (24.12.2026): 1, 3, 5, 6 ve 7. sorular toplayıcı/DSG gerçeğiyle ve silme–denetim izi ilkesiyle hizalandı; dört kurumsal
 *  soru eklendi (izin modeli, 1 Ocak 2027 kuralları, piyasa sistemine iletim ve fatura sorumluluğu, pilot ve ölçek kapsamı).
 *  Model/kütüphane adı yok; sayı yalnız mevzuat değeri (eşik, tarih) ve ölçek sınamasının santral adedi. */
const SORULAR = [
  ["Kurulum gerekir mi?",
   "Gerekmez. Hesabınızı biz açarız; sahada donanım kurulmaz ve mevcut sistemlerinize müdahale edilmez. Piyasa kimliği olan lisanslı santralde gerçekleşen üretim, kamuya açık üretim kaydından kendiliğinden akar; üretim (SCADA) verilerinizi dilediğiniz zaman panelden yükleyebilirsiniz. Portföylerde üye santrallerin verisi, santral sahibinin verdiği süreli izinle gelir."],
  ["SCADA verisi olmadan çalışır mı?",
   "Evet. Santralin temel bilgileriyle (konum, kurulu güç, panel yerleşimi) tahmin üretilir. Üretim verileriniz yüklendikçe model santralinize özel olarak kalibre edilir ve doğruluk karneniz oluşmaya başlar."],
  ["Fiyatlandırma nasıl belirleniyor?",
   "Süreç pilotla başlar. Fiyat, kurulu güç (MW) başına aylık aboneliktir; portföylerde santral sayısına, toplam kurulu güce ve toplayıcı ya da DSG yapısına göre tekliflendirilir. Başvuru formunu doldurmanızın ardından teklifimiz kurumsal e-posta adresinize iletilir."],
  ["Doğruluk değerleri neye dayanıyor?",
   "Tüm doğruluk değerleri ölçüme dayanır: tahminler her gece, gerçekleşen üretimle aynı yöntemle karşılaştırılır; sonuçlar panelde birikir ve geçmiş kayıtlar değiştirilemez. Bu sayfadaki Açık karne, aynı hesaplamanın kamuya açık örneğidir; yöntem tanımları karne bloğunun hemen altında yer alır."],
  ["Verilerimizin güvenliği nasıl sağlanıyor?",
   "Verileriniz kurumunuza aittir ve veritabanı düzeyinde yalıtılmış tutulur; izniniz olmadan başka bir kurumla paylaşılmaz. Kurumlar arası paylaşım yalnızca sizin verdiğiniz izinle açılır ve her erişim denetim izine işlenir. Verinizi dilediğiniz an dışa aktarabilirsiniz. Denetim izi değiştirilemez ve silinemez; hesap kapatmada silme talebiniz yasal saklama ve denetim ilkeleri çerçevesinde işlenir. Veri iletimi TLS ile şifrelenir."],
  ["Dengeden sorumlu değilsem (lisanssız santral) PVQuant bana ne sağlar?",
   "Dağıtıma bağlı lisanssız santralde dengesizlik tutarı ve KGÜP sapması size değil görevli tedarik şirketine ya da toplayıcı portföyüne yansır. PVQuant bu durumda saatlik üretim beklentisi, doğruluk karnesi ve performans takibi sağlar. Santraliniz bir toplayıcı ya da DSG portföyündeyse verinizi o portföyle süreli izinle paylaşırsınız; program dosyası ve üye dağılımı portföy yöneticisi tarafında üretilir. TL kalemleri yalnız dengeden sorumlu segmentlerde gösterilir."],
  ["Tahminlerinize neden güvenelim?",
   <>Tahminin nasıl oluştuğu açıktır: santralinizin yapısından başlar, geçmiş üretiminizle size özel ayarlanır, iyimser–kötümser aralık geçmiş hatalara göre kurulur ve her gece sonuç ölçülür. Güven bizden değil karneden gelir: tahmin her gece basit yönteme ve sıkı referansa karşı aynı kuralla sınanır; geçmiş değiştirilmez. Referans santrallerin karnesi, en az 30 sınav günü biriktiği sürece <a className="vt-bag vt-bag--metin" href="#karne">bu sayfadaki Açık karnede</a> herkese açıktır.</>],
  ["Toplayıcı ya da DSG olarak üye santrallerin verisine nasıl erişirim?",
   "Üye santralin sahibi, verisini portföyünüzle paylaşmak için panelden izin verir. İzin süreli ve kapsamı sınırlıdır; santral sahibi tek adımda iptal edebilir ve her erişim denetim izine yazılır. PVQuant, piyasa sistemlerindeki (TPYS, EPYS) kurum şifrenizi istemez ve saklamaz."],
  ["1 Ocak 2027 kuralları hesaba nasıl yansıyor?",
   "Kural motoru tarihlidir: her teslim saati, o tarihte yürürlükte olan kuralla hesaplanır. 1 Ocak 2027'den itibaren DSG üye dengesizlik eşiği Karar 15046 uyarınca %4,9 olarak uygulanır. 2027 teslim saatlerinin enerji dengesizlik tutarı için kurum teyidi beklenmektedir; bu tutarlar «Ön hesap — kurum teyidi bekliyor» etiketiyle ayrı gösterilir ve kesin toplama, rapor toplamına ya da üye payına katılmaz. 15 dakikalık uzlaştırma, DUY geçici madde 40 uyarınca 1 Ocak 2028'den önce başlamaz; program dosyaları saatliktir."],
  ["Programı piyasa sistemine PVQuant mı iletiyor, fatura kimin sorumluluğunda?",
   "PVQuant program ve EAK dosyalarını hazırlar; dosyayı piyasa sistemine (TPYS, EPYS) siz yüklersiniz, otomatik gönderim yapılmaz. Panelde gördüğünüz uzlaştırma kalemleri yürürlükteki kuralla yapılmış yeniden hesaptır; resmî uzlaştırma bildiriminin ve faturanın yerine geçmez. Fatura ve uzlaştırma sorumluluğu piyasa katılımcısında kalır."],
  ["Pilot nasıl işliyor, hangi ölçeği kapsıyor?",
   "Pilot, başvurunuzun ardından sizinle belirlenen santral ya da portföyle başlar: hesabınızı biz açarız, tahmin ilk geceden üretilir ve doğruluk karnesi birikmeye başlar. Portföy katmanı 100 santrallik sentetik portföyle ölçek sınamasından geçirilmiştir; pilot kapsamı 100 santrale kadardır, daha büyük portföyler ayrıca değerlendirilir. Portföy düzeyindeki otomatik bildirimler ve sistemden sisteme bildirim (webhook) kurumsal talep üzerine devreye alınır."],
] as const satisfies readonly (readonly [string, ReactNode])[];

export function Sss() {
  return (
    <section className="vt-bolum" id="sss" aria-labelledby="vt-sss-baslik" data-canlan="">
      <div className="vt-kap">
        <div className="vt-sss-yer">
          <div className="vt-bolum-bas"><h2 className="vt-h2" id="vt-sss-baslik">Sık sorulan sorular</h2></div>
          <div>
            {SORULAR.map(([soru, cevap]) => (
              <details key={soru} className="vt-sss">
                <summary>{soru}</summary>
                <p>{cevap}</p>
              </details>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
