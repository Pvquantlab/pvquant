import { Ikon, Ok, type IkonAdi } from "./Ikon";

/** Kullanım alanları (29.12.2026 Solargis katmanı): referansın «kullanım senaryoları» bölümü — bej bantta başlık ve giriş,
 *  altında üç sütun beyaz kart: rozetsiz iki tonlu simge başlığın solunda, tek paragraf, altta ok bağlantısı.
 *  Altı kart da bugün canlıda açık olan tek santral akışındandır (lisanslı ve lisanssız GES). Rakam vaadi ve müşteri iması yok.
 *  Standart atfı (IEC 61724-1, ASTM E2848) yalnız teknik performans ölçütü bağlamında, operasyon kartındadır; finansman kartı
 *  ön değerlendirmeyle sınırlıdır ve bağımsız teknik danışman raporunun yerine geçmediğini söyler. */
const ALANLAR: readonly { ikon: IkonAdi; ad: string; metin: string; bag: readonly [string, string] }[] = [
  { ikon: "teslim", ad: "Program teslimi",
    metin: "Yarının saatlik üretim programı (KGÜP) ve EAK bildirimi bir gün önce, öğleden sonra hazırdır; panelden dosya olarak iner.",
    bag: ["Türkiye piyasası akışı", "/yontem#para"] },
  { ikon: "seviye", ad: "Gün öncesi seviye seçimi",
    metin: "Program seviyenizi iyimser–kötümser aralıktan siz seçersiniz; gerçekleşmeyle farkı her sabah görürsünüz.",
    bag: ["Ürün modülleri", "#urun"] },
  { ikon: "nobet", ad: "Operasyon nöbeti",
    metin: "Gece ekran başında kimse yokken kurallar izler; sabah açık alarmlar ve günün doğruluk sonucu hazırdır. Düzlem ışınımı ölçümü olan santralde performans oranı IEC\u00a061724-\u20601 tanımıyla hesaplanır; kapasite sınaması ASTM\u00a0E2848 tanımıyla, istek üzerine rapor olarak çıkar.",
    bag: ["Doğruluk nasıl ölçülür", "#dogruluk"] },
  { ikon: "finans", ad: "Finansman ön değerlendirmesi",
    metin: "Uzun dönem beklenen (P50) ve güvenli (P90) üretim, belirsizlik kalemleri ayrı ayrı gösterilerek hesaplanır. Ön değerlendirme içindir; bağımsız teknik danışman raporunun yerine geçmez.",
    bag: ["Yöntemin tamamı", "/yontem"] },
  { ikon: "lisansli", ad: "Lisanslı GES",
    metin: "Dengeden sorumlu santralde program, sapma ve uzlaştırma kalemleri (EDT ve KÜPST) tek panelde; gerçekleşen üretim, santraliniz bir kez eşlendikten sonra kamuya açık üretim kaydından her gece alınır.",
    bag: ["Uzlaştırma kalemlerinin hesabı", "/yontem#para"] },
  { ikon: "lisanssiz", ad: "Lisanssız GES",
    metin: "Dengesizlik kalemleri size değil görevli tedarik şirketine yansır; PVQuant saatlik üretim beklentisi, doğruluk takibi ve performans izleme sağlar.",
    bag: ["Sık sorulan sorular", "#sss"] },
];

export function KullanimAlanlari() {
  return (
    <section className="vt-bolum vt-bolum--bej" id="kullanim" aria-labelledby="vt-kullanim-baslik">
      <div className="vt-kap">
        <h2 className="vt-h2" id="vt-kullanim-baslik">Kullanım alanları</h2>
        <p className="vt-giris vt-bolum__giris">Lisanslı ve lisanssız güneş santrallerinde aynı tahmin, farklı işlerin sorusunu yanıtlar: program teslimi, seviye seçimi, operasyon ve finansman.</p>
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
