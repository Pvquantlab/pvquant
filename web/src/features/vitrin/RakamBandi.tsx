import { TAHMIN_UFKU_GUN, BANT_UFKU_GUN, UFUK_TAHMIN } from "./ufuk";
import { Ok } from "./Ikon";
import { TEST_MOTOR, TEST_ARAYUZ, ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "./rakamlar";

/** Rakam bandı: müşteri logosu, alıntı ve ölçek rakamı YOK; yalnız tarihli ürün ve mühendislik gerçekleri (turuncu rakam,
 *  altında tek anlam cümlesi). Sayılar rakamlar.ts ve ufuk.ts'ten; test sayısı iki sabitten HESAPLANIR (yüzlüğe aşağı).
 *  Sayım tarihi, kaynak ve kural bu bantta yazmaz: aynı sabitlerden /yontem#yt-sayim kaydında yazılır; bandın tek
 *  bağlantısı oraya götürür. Otomasyon iddia edilmez (sayılar sürümle elle güncellenir). */
const TEST_YUVARLAK = (Math.floor((TEST_MOTOR + TEST_ARAYUZ) / 100) * 100).toLocaleString("tr-TR");

const RAKAMLAR: readonly (readonly [deger: string, anlam: string])[] = [
  [`${TAHMIN_UFKU_GUN} gün`, `Santralinizin saat saat ne üreteceği, ${UFUK_TAHMIN}`],
  [`${BANT_UFKU_GUN} gün`, `İlk ${BANT_UFKU_GUN} gün için her saate bir alt, bir üst değer (kötümser–iyimser aralık)`],
  [`${ALARM_VARSAYILAN} + ${ALARM_SECILEBILIR}`, "Alarm kuralı: ikisi açık gelir, on dördünü siz açarsınız"],
  [String(KURAL_SICILI_KAYDI), "Mevzuat kuralı kaydı: hangi kural hangi tarihte geçerli"],
  [TEST_YUVARLAK, "Otomatik yazılım testi: hesaplar ve ekranlar her sürümde bunlarla denetlenir"],
];

export function RakamBandi() {
  return (
    <section className="vt-rakamlar" id="rakamlar" aria-labelledby="vt-rakam-baslik">
      <div className="vt-kap">
        <h2 className="vt-rakamlar__baslik" id="vt-rakam-baslik">Vaat değil, tarihli rakam</h2>
        <dl className="vt-rakamlar__izgara">
          {RAKAMLAR.map(([deger, anlam]) => (
            <div key={anlam} className="vt-rakam">
              <dt className="vt-rakam__anlam">{anlam}</dt>
              <dd className="vt-rakam__deger">{deger}</dd>
            </div>
          ))}
        </dl>
        <a className="vt-ok-bag vt-rakamlar__kaynak" href="/yontem#yt-sayim">Rakamlar nasıl sayıldı<Ok /></a>
      </div>
    </section>
  );
}
