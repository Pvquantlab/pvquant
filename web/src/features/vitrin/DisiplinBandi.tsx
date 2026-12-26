/** Mühendislik disiplini bandı (R27 + rakip analizi Ö7/Ö14): Solargis'in istatistik üçlüsünün
 *  DÜRÜST karşılığı — müşteri/proje sayısı değil, depo ve test takımı gerçekleri. Ö7: her rakamın
 *  alt satırı alıcı dilinde tek anlam cümlesi ve rakama kendi kanıt bağlantısı; Mercury usulü
 *  dipnot sayım kuralını verir (13.10: rakam üstündeki «1» imi kalktı; «sayım kuralı →» bağı dipnota götürür). Ö14: başlık olumsuz kurgudan çıktı («logo duvarı yok» →
 *  «Disiplin, tarihli rakamla.»), iç jargon («mühür») vitrinden indi. Sayılar statiktir ve tarih
 *  künyesi taşır; bayatlarsa sürümle güncellenir (dal defteri kuralı). Kaynaklar: test takımı
 *  koşusu (python+web; "her sürümde tamamı koşar" sözünü ci.yml'deki iki iş birlikte tutar),
 *  forecast_horizon_days, alarm_service kuralları, mevzuat kural sicili.
 *  MKT01 (24.12.2026): rakamlar depodan yeniden sayıldı. «Kapatılmış bulgu kaydı» kalemi kalktı — dayandığı defter depoda değil,
 *  sayı buradan doğrulanamıyordu; yerine depodan sayılabilen mevzuat kural sicili kaydı geldi. Sayılar rakamlar.ts'te (tek kaynak);
 *  başlıktaki test sayısı iki sabitten HESAPLANIR (yüzlüğe aşağı), dipnotla çelişemez. */
import { Meta } from "../../lib/Meta";
import { TAHMIN_UFKU_GUN, UFUK_TAHMIN, UFUK_BANT } from "./ufuk";
import { SAYIM_TARIHI, TEST_MOTOR, TEST_ARAYUZ, ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "./rakamlar";
const TEST_YUVARLAK = (Math.floor((TEST_MOTOR + TEST_ARAYUZ) / 100) * 100).toLocaleString("tr-TR");
const RAKAMLAR = [
  [TEST_YUVARLAK, "otomatik test", "testlerin tamamı her sürümde koşar", "#vt-dipnot-1", "sayım kuralı"],
  [`${TAHMIN_UFKU_GUN} gün`, "tahmin ufku", `saatlik tahmin ${UFUK_TAHMIN}; iyimser–kötümser aralık ${UFUK_BANT} için`, "/yontem#yt-tanimlar", "aralığın tanımı"],
  [`${ALARM_VARSAYILAN} + ${ALARM_SECILEBILIR}`, "alarm kuralı", "ikisi varsayılan izler; on dördü santrale göre açılır", "#isler", "operasyon nöbeti"],
  [String(KURAL_SICILI_KAYDI), "tarihli mevzuat kuralı", "her biri yürürlük tarihi ve dayanağıyla kural sicilinde; 1 Ocak 2027 kuralları dâhil", "/yontem#para", "kural motoru"],
] as const;

export function DisiplinBandi() {
  return (
    <section className="vt-disiplin" id="rakamlar" aria-labelledby="vt-disiplin-baslik" data-canlan="">
      <div className="vt-kap">
        <h2 className="vt-disiplin__baslik" id="vt-disiplin-baslik">Vaat değil, tarihli rakam.</h2>
        <div className="vt-izgara vt-izgara--4 vt-disiplin__izgara">
          {RAKAMLAR.map(([deger, etiket, anlam, hedef, bagAd]) => (
            <div key={etiket} className="vt-disiplin__oge">
              <div className="vt-disiplin__deger">{deger}</div>
              <div className="vt-disiplin__etiket">{etiket}</div>
              <div className="vt-disiplin__alt">{anlam}</div>
              {hedef ? <a className="vt-bag vt-disiplin__bag" href={hedef}>{bagAd}</a> : <span className="vt-disiplin__bag" aria-hidden="true" />}
            </div>
          ))}
        </div>
        <p className="vt-kunye vt-disiplin__kunye"><Meta items={[`${SAYIM_TARIHI} itibarıyla`, "kaynak: yazılım deposu, otomatik test takımı ve mevzuat kural sicili"]} /></p>
        <p className="vt-kunye vt-disiplin__dipnot" id="vt-dipnot-1">Sayım kuralı: {SAYIM_TARIHI} sürümündeki iki test takımının (hesaplama motoru {TEST_MOTOR.toLocaleString("tr-TR")} + arayüz {TEST_ARAYUZ.toLocaleString("tr-TR")}) toplamı, yüzlüğe aşağı yuvarlanmış; her sürümde iki takım da baştan sona koşar.</p>
      </div>
    </section>
  );
}
