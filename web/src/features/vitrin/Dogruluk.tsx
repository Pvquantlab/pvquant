import { KISA_TANIMLAR, YONTEM_KAPANIS } from "./yontem-metni";
import { CAGRI } from "./eylem";
import { Ok, Onay } from "./Ikon";

/** Doğruluk ve yöntem (29.12.2026 Solargis katmanı): güven katmanı — beyaz zeminde solda başlık, giriş ve iki kısa liste;
 *  sağda dört ölçüt tanımı (tek kaynak: yontem-metni.ts). Altında iki düğme.
 *  Bölüm YALNIZ doğruluk yöntemini ve ölçüt tanımlarını anlatır: kamuya açık sonuç tablosu, yayın tarihi, gün sayacı, kilitli
 *  kart ya da kimliksiz veri ucu vaadi yoktur; doğruluk yüzdesi yazılmaz. Sonuçların nerede biriktiği tek cümleyle söylenir:
 *  panelde, müşterinin kendi santral verisiyle. */
const KARSI = ["Basit yöntem: dünü tekrarlar", "Sıkı referans: iklim beklentisi ve süreklilik"] as const;
const KAYIT = ["Tahmin, zaman damgasıyla önceden kaydedilir", "Her gece bir sınav, tüm santrallerde aynı kural", "Geçmiş sonuç değiştirilmez; yenisi eklenir"] as const;

export function Dogruluk() {
  return (
    <section className="vt-bolum" id="dogruluk" aria-labelledby="vt-dogruluk-baslik">
      <div className="vt-kap">
        <div className="vt-ikili">
          <div className="vt-ikili__sol">
            <h2 className="vt-h2" id="vt-dogruluk-baslik">Doğruluk nasıl ölçülür</h2>
            <p className="vt-orta">Her gece günün tahmini, gerçekleşen üretimle aynı kuralla karşılaştırılır. Doğruluk sonuçlarınız panelde, kendi santralinizin verisiyle ilk gece sınavından itibaren birikir.</p>
            <h3 className="vt-liste-bas" id="vt-karsi">Neye karşı ölçülür</h3>
            <ul className="vt-onay" role="list" aria-labelledby="vt-karsi">{KARSI.map((m) => <li key={m}><Onay />{m}</li>)}</ul>
            <h3 className="vt-liste-bas" id="vt-kayit">Kayıt disiplini</h3>
            <ul className="vt-onay" role="list" aria-labelledby="vt-kayit">{KAYIT.map((m) => <li key={m}><Onay />{m}</li>)}</ul>
          </div>
          <dl className="vt-tanimlar">
            {KISA_TANIMLAR.map(([ad, tanim]) => (
              <div key={ad} className="vt-tanim"><dt>{ad}</dt><dd>{tanim}</dd></div>
            ))}
          </dl>
        </div>
        <div className="vt-eylemler vt-bolum__son">
          <a className="vt-dugme vt-dugme--ana" href="/yontem">Yöntemin tamamı<Ok /></a>
          <a className="vt-dugme vt-dugme--cizgi" href="#basla">{CAGRI}<Ok /></a>
        </div>
        <p className="vt-dipnot">{YONTEM_KAPANIS}</p>
      </div>
    </section>
  );
}
