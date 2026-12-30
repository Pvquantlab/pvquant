import { ALARM_VARSAYILAN, ALARM_SECILEBILIR } from "./rakamlar";
import { Ikon, type IkonAdi } from "./Ikon";

/** Türkiye piyasası (/yontem#para, 29.12.2026 Solargis katmanı): beyaz zeminde bölüm başı ve giriş, altında üç sütun bej kart.
 *  Her kart bugün canlıda açık olan tek santral akışının bir yeti grubunu anlatır; illüstrasyon levhaları kalktı (raster yok).
 *  Kartlar eylemsizdir. Beş kart dengeli dizilir: üst satırda üç, alt satırda iki geniş kart (satır sonunda boşluk kalmaz). Vaat sınırları: piyasa sistemine otomatik gönderim yok; panelde görülen tutar yeniden hesaptır, resmî
 *  fatura ve uzlaştırmanın yerine geçmez; portföy düzeyindeki bildirimler anılmaz.
 *  Bülten sınaması kayıttaki gibi yazılır (docs/UZLASTIRMA-PAKETI-2026-10-29.md «#4»: iki günün bülteni, 45 saatlik birim fiyat,
 *  en büyük fark 0,0043 TL). «Ön hesap» etiketi panel sözleşmesiyle aynı sözcüklerle (lib/onHesap.ts). */
const KARTLAR: readonly { ikon: IkonAdi; ad: string; etiket: string; metin: string; kunye: readonly string[] }[] = [
  { ikon: "program", ad: "Teslim programı", etiket: "Bir gün önce, teslim saati",
    metin: "Yarının saatlik programı ve verilebilecek en yüksek güç (EAK) bildirimi teslim saatinden önce hazırdır. Teslim saati için alarm kuralı açılabilir; kural açıkken program hazırlanamadıysa ya da bildirdiğiniz dosya panele yüklenmediyse uyarılırsınız.",
    kunye: ["saatlik", "EAK", "açılabilir teslim alarmı"] },
  { ikon: "uzlastirma", ad: "Uzlaştırma kalemleri", etiket: "Ay boyunca, gün gün",
    metin: "Dengesizlik tutarı (EDT) ve KGÜP sapması (KÜPST) ayrı kalem olarak izlenir; hesap yürürlükteki formülle, fiyat kaynağı ve kural sürümü etiketiyle yapılır; birim fiyat hesabı, piyasa işletmecisinin iki günlük bülteniyle 45 saatte karşılaştırılmıştır (en büyük fark 0,0043 TL). 1 Ocak 2027 sonrası teslim saatlerinin dengesizlik tutarı, kurum teyidi gelene dek «Ön hesap — kurum teyidi bekliyor» etiketiyle ayrılır ve kesin toplama katılmaz.",
    kunye: ["EDT ve KÜPST ayrı", "kural ve kaynak etiketi", "2027: ön hesap ayrı"] },
  { ikon: "disaAktar", ad: "Dosya ve API ile dışa aktarım", etiket: "Teslimle birlikte",
    metin: "Programı ve tahmin aralığını indirirsiniz: KGÜP ve EAK dosyaları saatlik TPYS CSV şablonu düzeninde (ondalık ayraç şablonda örneklenmediğinden nokta varsayılır). İsterseniz API anahtarıyla doğrudan sisteminize akar. Dosyayı piyasa sistemine siz yüklersiniz; PVQuant TPYS'ye otomatik gönderim yapmaz.",
    kunye: ["KGÜP ve EAK CSV", "saatlik TPYS şablonu", "API anahtarı"] },
  { ikon: "alarm", ad: "Alarm kuralları", etiket: "Gece ve gündüz",
    metin: `Gece ekran başında kimse yokken kurallar izler: ${ALARM_VARSAYILAN} kural varsayılan, ${ALARM_SECILEBILIR} kural santralinize göre açılır. Sabah açık alarmlar ve günün doğruluk sonucu hazırdır.`,
    kunye: ["veri", "program hazırlığı", "performans"] },
  { ikon: "guncelleme", ad: "Gün içi güncelleme", etiket: "Sabah hesabından itibaren",
    metin: "İyimser–kötümser aralık gün içinde güncellendikçe önceki hâlleri kayıtta kalır; gün içi piyasa revizyon penceresi panelde gösterilir.",
    kunye: ["iyimser–kötümser", "gün içi güncelleme", "önceki hâller kayıtta"] },
];

export function TurkiyePiyasasi() {
  return (
    <section className="vt-bolum" id="para" aria-labelledby="vt-para-baslik">
      <div className="vt-kap">
        <h2 className="vt-h2" id="vt-para-baslik">Uzlaştırma kalemlerinizi yürürlükteki kuralla izleyin.</h2>
        <p className="vt-orta vt-bolum__giris vt-bolum__giris--genis">Elektrik piyasasında dengeden sorumlu her santral, ertesi gün saat saat ne üreteceğini önceden bildirir: üretim programı (KGÜP). Program sapması KGÜP sapma tutarına (KÜPST), piyasa pozisyonundan sapma enerji dengesizlik tutarına (EDT) dönüşür; lisanssız santralde bu kalemler santral sahibine değil görevli tedarik şirketine yansır. PVQuant programınızı hazırlar, gün içi düzeltme fırsatlarını izler ve iki kalemi yürürlükteki formül ve fiyat kaynağı etiketiyle ayrı ayrı raporlar. Kural motoru tarihlidir: her teslim saati o tarihte yürürlükte olan kuralla hesaplanır; 1 Ocak 2027'den itibaren geçerli kurallar (Karar 15046) kural sicilindedir. 15 dakikalık uzlaştırma, DUY geçici madde 40 uyarınca 1 Ocak 2028'den önce başlamaz; program ve arşiv saatliktir.</p>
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
        <p className="vt-dipnot vt-bolum__son">Uzlaştırma kalemlerinin TL karşılığı panelde, kendi santralinizin verisiyle ve yürürlükteki kuralla yeniden hesaplanır; resmî uzlaştırma sonucu değildir. PVQuant resmî fatura ve uzlaştırmanın yerine geçmez.</p>
      </div>
    </section>
  );
}
