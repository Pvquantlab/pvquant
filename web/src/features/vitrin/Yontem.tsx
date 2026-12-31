import { useEffect } from "react";
import "./fontlar";
import "./vitrin.css";
import { UstCubuk } from "./UstCubuk";
import { BolumCubugu } from "./BolumCubugu";
import { Altbilgi } from "./Altbilgi";
import { useCapaKaydir } from "./useCapaKaydir";
import { TurkiyePiyasasi } from "./TurkiyePiyasasi";
import { ADIMLAR, METRIKLER, KVKK } from "./yontem-metni";
import { SAYIM_TARIHI, TEST_MOTOR, TEST_ARAYUZ } from "./rakamlar";
import { CAGRI } from "./eylem";
import { KvkkAydinlatma } from "./KvkkAydinlatma";
import { Ok } from "./Ikon";

/** /yontem — yöntem ve doğrulama alt sayfası (29.12.2026 Solargis katmanı: referansın iç sayfa düzeni — kırıntı, büyük başlık,
 *  beyaz / bej bantlar). Dürüstlük kuralları burada da geçerli: sayı vaat edilmez, doğruluk yüzdesi yazılmaz; kamuya açık
 *  sonuç tablosu, yayın koşulu ya da kimliksiz veri ucu vaadi yoktur. Metinler yontem-metni.ts'ten (tek kaynak).
 *  Sayfa ağ isteği yapmaz. */
const DISIPLIN: readonly (readonly [string, string])[] = [
  ["Aralık gerçek hatayla ayarlanır",
   "İyimser–kötümser bandın genişliği varsayımla değil, santralin geçmiş sınav sonuçlarıyla kalibre edilir ve tahmin ufkuna göre değişir: yarın için dar, üç gün sonrası için daha geniştir. Kapsama hedeften saparsa bant otomatik olarak daraltılır ya da genişletilir."],
  ["Yetersiz veriyle değer üretilmez",
   "Doğruluk değerleri kaç günlük pencereden hesaplandıysa o pencere sonucun üzerinde yazar. Ölçüm olmayan dönem için değer üretilmez; eksik veri sıfır sayılmaz, tire ile gösterilir."],
  ["Denetlenebilirlik",
   "Tahmin zaman damgasıyla önceden kaydedilir; karşılaştırma tüm santraller için aynı kuralla yapılır. Kendi santralinizin günlük sonuçlarını panelde gün gün izler, saatlik serileri dosya olarak dışa aktarırsınız."],
];

export function Yontem() {
  useCapaKaydir();
  useEffect(() => {
    const eski = document.title;
    document.title = "PVQuant — Yöntem ve doğrulama";
    return () => { document.title = eski; };
  }, []);
  return (
    <div className="vt">
      <a className="vt-atla" href="#icerik">İçeriğe geç</a>
      <UstCubuk kip="yontem" />
      <BolumCubugu kip="yontem" />
      <main id="icerik">
        <section className="vt-sayfa-bas">
          <div className="vt-kap">
            <nav className="vt-kirinti" aria-label="Kırıntı"><a href="/">Ana sayfa</a><span aria-hidden="true">/</span><span aria-current="page">Yöntem</span></nav>
            <h1 className="vt-h1 vt-h1--sayfa">Sayıların arkasındaki yöntem.</h1>
            <p className="vt-giris vt-sayfa-bas__giris">Paneldeki her doğruluk değeri aynı gece sürecinden çıkar. Bu sayfa o süreci, metrik tanımlarını ve sonuçların nasıl denetlenebileceğini açıklar: beyan değil, tarif.</p>
          </div>
        </section>

        <section className="vt-bolum vt-bolum--bej" id="yt-adimlar" aria-labelledby="yt-adimlar-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2 vt-bolum__baslik" id="yt-adimlar-baslik">Doğruluk kaydı nasıl oluşur</h2>
            <div className="vt-izgara vt-izgara--2">
              {ADIMLAR.map(([baslik, metin], i) => (
                <article key={baslik} className="vt-kart vt-kart--beyaz">
                  <span className="vt-kart__no">{String(i + 1).padStart(2, "0")}</span>
                  <h3 className="vt-kart__ad">{baslik}</h3>
                  <p className="vt-kart__metin">{metin}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="vt-bolum" id="yt-tanimlar" aria-labelledby="yt-tanimlar-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2 vt-bolum__baslik" id="yt-tanimlar-baslik">Metrikler ne ölçer</h2>
            <dl className="vt-sozluk">
              {METRIKLER.map(([ad, tanim]) => (
                <div key={ad} className="vt-sozluk__satir"><dt>{ad}</dt><dd>{tanim}</dd></div>
              ))}
            </dl>
          </div>
        </section>

        <section className="vt-bolum vt-bolum--bej" id="yt-disiplin" aria-labelledby="yt-disiplin-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2 vt-bolum__baslik" id="yt-disiplin-baslik">Aralık ve kayıt disiplini</h2>
            <div className="vt-izgara">
              {DISIPLIN.map(([baslik, metin]) => (
                <article key={baslik} className="vt-kart vt-kart--beyaz">
                  <h3 className="vt-kart__ad">{baslik}</h3>
                  <p className="vt-kart__metin">{metin}</p>
                </article>
              ))}
            </div>
            {/* Ana sayfadaki rakam bandının sayım kaydı (tarih, kaynak, sayım kuralı): bandın okuduğu sabitlerden yazılır. */}
            <p className="vt-dipnot" id="yt-sayim">Ana sayfadaki rakamlar {SAYIM_TARIHI} itibarıyla sayılmıştır; kaynak: yazılım deposu, otomatik test takımı ve mevzuat kural sicili. Test sayısının sayım kuralı: iki test takımının (hesaplama motoru {TEST_MOTOR.toLocaleString("tr-TR")} + arayüz {TEST_ARAYUZ.toLocaleString("tr-TR")}) toplamı, yüzlüğe aşağı yuvarlanmış.</p>
            <div className="vt-eylemler vt-bolum__son">
              <a className="vt-dugme vt-dugme--ana" href="/#basla">{CAGRI}<Ok /></a>
              <a className="vt-dugme vt-dugme--cizgi" href="/#dogruluk">Doğruluk bölümüne dönün<Ok /></a>
            </div>
          </div>
        </section>

        <TurkiyePiyasasi />

        {/* Veri güvenliği ve KVKK çerçevesi — altbilgi, başvuru formu ve giriş ekranı buraya bağlanır. Bu liste hukuki aydınlatma
            metninin kendisi DEĞİLDİR: doğrulanabilir teknik ilkelerdir. Aydınlatma metninin yeri ayrı bir yuvadır
            (KvkkAydinlatma.tsx ← kurumsal.ts); metin girilince aynı çapada çizilir, girilmemişken hiçbir şey basılmaz. */}
        <section className="vt-bolum vt-bolum--bej" id="kvkk" aria-labelledby="yt-kvkk-baslik">
          <div className="vt-kap">
            <h2 className="vt-h2 vt-bolum__baslik" id="yt-kvkk-baslik">Veri güvenliği ve KVKK</h2>
            <dl className="vt-sozluk vt-sozluk--beyaz">
              {KVKK.map(([ad, tanim]) => (
                <div key={ad} className="vt-sozluk__satir"><dt>{ad}</dt><dd>{tanim}</dd></div>
              ))}
            </dl>
            <KvkkAydinlatma />
          </div>
        </section>
      </main>
      <Altbilgi />
    </div>
  );
}
