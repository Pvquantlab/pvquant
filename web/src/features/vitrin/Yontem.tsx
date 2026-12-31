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

/** /yontem — yöntem ve doğrulama alt sayfası (kırıntı, büyük başlık, beyaz / bej bantlar). Sayı vaat edilmez, doğruluk
 *  yüzdesi yazılmaz; kamuya açık sonuç tablosu ya da kimliksiz veri ucu vaadi yok. Metinler yontem-metni.ts'ten.
 *  Sayfa ağ isteği yapmaz. */
const DISIPLIN: readonly (readonly [string, string])[] = [
  ["Aralık nasıl ayarlanır",
   "Aralığın genişliği, bu santralde geçmişte yapılan tahmin hatalarına göre ayarlanır; uzak günlerde genellikle daha geniştir. Üretim, hedeflenenden daha sık aralığın dışına çıkarsa aralık genişletilir, daha seyrek çıkarsa daraltılır. Yeni santralde ayar, yeterli geçmiş birikince başlar."],
  ["Eksik veri kuralı",
   "Ölçüm gelmeyen saat hesaba katılmaz ve sıfır sayılmaz; değer hesaplanamıyorsa yerinde tire görürsünüz. Her doğruluk değerinin yanında kaç günlük veriden hesaplandığı yazar."],
  ["Kendiniz denetleyin",
   "Tahmin önceden, saatiyle kaydedilir ve sonradan değiştirilmez. Santralinizin sonuçlarını panelde gün gün görür, saatlik tahmin ve üretimi dosya olarak indirip kendiniz karşılaştırırsınız."],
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
            <h2 className="vt-h2 vt-bolum__baslik" id="yt-disiplin-baslik">Aralık ve kayıt kuralları</h2>
            <div className="vt-izgara">
              {DISIPLIN.map(([baslik, metin]) => (
                <article key={baslik} className="vt-kart vt-kart--beyaz">
                  <h3 className="vt-kart__ad">{baslik}</h3>
                  <p className="vt-kart__metin">{metin}</p>
                </article>
              ))}
            </div>
            {/* Ana sayfadaki rakam bandının sayım kaydı (tarih, kaynak, sayım kuralı): bandın okuduğu sabitlerden yazılır. */}
            <p className="vt-dipnot" id="yt-sayim">Ana sayfadaki rakamlar {SAYIM_TARIHI} itibarıyla sayılmıştır. Kaynak: yazılım deposu, otomatik testler ve mevzuat kural kayıtları. Test sayısı iki takımın toplamıdır (hesaplama motoru {TEST_MOTOR.toLocaleString("tr-TR")}, arayüz {TEST_ARAYUZ.toLocaleString("tr-TR")}) ve yüzlüğe aşağı yuvarlanmıştır.</p>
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
