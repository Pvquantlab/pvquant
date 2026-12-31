import { Ikon, Ok, type IkonAdi } from "./Ikon";

/** Kullanım alanları: bej bantta başlık ve giriş, altında üç sütun beyaz kart (simge başlığın solunda, tek paragraf, ok
 *  bağlantısı). Altı kart da canlıda açık olan tek santral akışındandır; rakam vaadi ve müşteri iması yok. Standart atfı
 *  (IEC 61724-1, ASTM E2848) yalnız teknik performans ölçütü bağlamında, izleme kartındadır; finansman kartı ön
 *  değerlendirmeyle sınırlıdır. Lisanssız kartında program ve tutar kısaltmaları geçmez. */
const ALANLAR: readonly { ikon: IkonAdi; ad: string; metin: string; bag: readonly [string, string] }[] = [
  { ikon: "teslim", ad: "Program bildirimi",
    metin: "Programı siz bildiriyorsanız ertesi günün KGÜP ve EAK dosyalarını son bildirim saatinden (15:30) önce panelden indirirsiniz. Denetleyip TPYS'ye siz yüklersiniz.",
    bag: ["Türkiye piyasası akışı", "/yontem#para"] },
  { ikon: "seviye", ad: "Program seviyesi",
    metin: "Programı siz bildiriyorsanız alt değere mi üst değere mi yakın vereceğinizi aralığa bakarak seçersiniz. Üretim verisi gelince program ile gerçekleşen arasındaki farkı panelde görürsünüz.",
    bag: ["Ürün modülleri", "#urun"] },
  { ikon: "nobet", ad: "Günlük izleme",
    metin: "Sabah, açık alarmlar ve son ölçülen günün tahmin sonucu panelde hazırdır. Güneş panellerinin yüzeyine gelen ışınım ölçülüyorsa performans oranı IEC\u00a061724-\u20601 tanımıyla hesaplanır. Hava sıcaklığı ve rüzgâr da ölçülüyorsa istek üzerine kapasite testi (ASTM\u00a0E2848) raporu alırsınız.",
    bag: ["Doğruluk nasıl ölçülür", "#dogruluk"] },
  { ikon: "finans", ad: "Finansman ön değerlendirmesi",
    metin: "Uzun dönem yıllık üretim iki değerle hesaplanır: beklenen (P50) ve daha temkinli olan (P90). Belirsizlik kalemleri ayrı ayrı gösterilir. Ön değerlendirme içindir; bağımsız teknik danışman raporunun yerine geçmez.",
    bag: ["Yöntemin tamamı", "/yontem"] },
  { ikon: "lisansli", ad: "Lisanslı GES",
    metin: "Program, programdan sapma ve dengesizlik tutarı tek panelde izlenir. Programı toplayıcınız bildiriyorsa PVQuant'ı, gerçekleşen üretimi tahminle karşılaştırmak için kullanırsınız. Gerçekleşen üretim, santraliniz bir kez eşlendikten sonra kamuya açık üretim kaydından her gece alınır.",
    bag: ["Sapma ve dengesizlik hesabı", "/yontem#para"] },
  { ikon: "lisanssiz", ad: "Lisanssız GES",
    metin: "Santralleriniz yarın saat saat ne üretecek, tahminini görürsünüz; üretim verisi gelince gerçekleşenle karşılaştırırsınız. Veriyi siz yüklersiniz: panelden dosya olarak ya da API eklentisiyle. Dağıtıma bağlı santralde programı görevli tedarik şirketi ya da toplayıcı, iletime bağlı santralde sahibi bildirir. Programdan sapmanın tutarı sizden istenebilir.",
    bag: ["Sık sorulan sorular", "#sss"] },
];

export function KullanimAlanlari() {
  return (
    <section className="vt-bolum vt-bolum--bej" id="kullanim" aria-labelledby="vt-kullanim-baslik">
      <div className="vt-kap">
        <h2 className="vt-h2" id="vt-kullanim-baslik">Kullanım alanları</h2>
        <p className="vt-giris vt-bolum__giris">Aynı saatlik tahmin farklı işlere yarar: programı hazırlamak, santrali izlemek, gerçekleşen üretimi beklenenle karşılaştırmak. Uzun dönem üretim hesabı ise finansman ön değerlendirmesi içindir.</p>
        <div className="vt-izgara">
          {ALANLAR.map((a) => (
            <article key={a.ad} className="vt-kart vt-kart--beyaz vt-kart--alan">
              <div className="vt-kart__ust">
                <Ikon ad={a.ikon} sinif="vt-kart__ikon" />
                <h3 className="vt-kart__ad">{a.ad}</h3>
              </div>
              <p className="vt-kart__metin">{a.metin}</p>
              <a className="vt-ok-bag" href={a.bag[1]}>{a.bag[0]}<Ok /></a>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
