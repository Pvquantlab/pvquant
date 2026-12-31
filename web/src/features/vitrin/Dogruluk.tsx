import { KISA_TANIMLAR, YONTEM_KAPANIS } from "./yontem-metni";
import { CAGRI } from "./eylem";
import { Ok, Onay } from "./Ikon";

/** Doğruluk ve yöntem: solda başlık, giriş ve iki kısa liste; sağda dört ölçüt tanımı (tek kaynak: yontem-metni.ts).
 *  Bölüm YALNIZ yöntemi ve ölçüt tanımlarını anlatır: kamuya açık sonuç tablosu, gün sayacı ya da kimliksiz veri ucu
 *  vaadi yok; doğruluk yüzdesi yazılmaz. Sonuçlar panelde, müşterinin kendi santral verisiyle birikir. */
const KARSI = ["Dünü tekrarlayan yöntem", "Birleşik referans: dün ile ay ortalaması"] as const;
const KAYIT = ["Tahmin önceden, saatiyle kaydedilir; sonradan değiştirilmez", "Her gece karşılaştırma, bütün santrallerde aynı kural", "Son günlerin sonucu, güncel ölçümle her gece yeniden hesaplanır"] as const;

export function Dogruluk() {
  return (
    <section className="vt-bolum" id="dogruluk" aria-labelledby="vt-dogruluk-baslik">
      <div className="vt-kap">
        <div className="vt-ikili">
          <div className="vt-ikili__sol">
            <h2 className="vt-h2" id="vt-dogruluk-baslik">Doğruluk nasıl ölçülür</h2>
            <p className="vt-orta">Her gece, önceden kaydedilen tahmin gerçekleşen üretimle karşılaştırılır. Sabah verilen tahmin ile bir gün önce program için kullanılan tahmin ayrı ayrı ölçülür. Doğruluk sonuçlarınız panelde, kendi santralinizin verisiyle, gerçekleşen üretim geldikçe birikir.</p>
            <h3 className="vt-liste-bas" id="vt-karsi">Neyle kıyaslanır</h3>
            <ul className="vt-onay" role="list" aria-labelledby="vt-karsi">{KARSI.map((m) => <li key={m}><Onay />{m}</li>)}</ul>
            <h3 className="vt-liste-bas" id="vt-kayit">Kayıt kuralları</h3>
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
