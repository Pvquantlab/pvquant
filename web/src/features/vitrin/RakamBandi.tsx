import { TAHMIN_UFKU_GUN, BANT_UFKU_GUN, UFUK_TAHMIN, UFUK_BANT } from "./ufuk";
import { Ok } from "./Ikon";
import { TEST_MOTOR, TEST_ARAYUZ, ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "./rakamlar";

/** Rakam bandı (29.12.2026 Solargis katmanı): referanstaki «güven» bandının yerinde — müşteri logosu, alıntı ve ölçek rakamı
 *  YOK; yalnız tarihli ürün ve mühendislik gerçekleri. Düzen referansın rakam satırıdır: turuncu rakam, altında tek anlam cümlesi.
 *  Sayılar rakamlar.ts ve ufuk.ts'ten (tek kaynak); test sayısı iki sabitten HESAPLANIR (yüzlüğe aşağı). Sayım tarihi, kaynak
 *  ve sayım kuralı bu bantta yazmaz: aynı sabitlerden /yontem «Aralık ve kayıt disiplini» bölümünde (#yt-sayim) yazılır,
 *  ikisi çelişemez; bandın altındaki tek bağlantı o kayda götürür. Otomasyon iddia edilmez (sayılar sürümle elle güncellenir). */
const TEST_YUVARLAK = (Math.floor((TEST_MOTOR + TEST_ARAYUZ) / 100) * 100).toLocaleString("tr-TR");

const RAKAMLAR: readonly (readonly [deger: string, anlam: string])[] = [
  [`${TAHMIN_UFKU_GUN} gün`, `Saatlik tahmin ufku: her saat için beklenen üretim ${UFUK_TAHMIN}`],
  [`${BANT_UFKU_GUN} gün`, `İyimser–kötümser aralık ${UFUK_BANT} için her saate eklenir`],
  [`${ALARM_VARSAYILAN} + ${ALARM_SECILEBILIR}`, "Alarm kuralı: ikisi varsayılan izler, on dördü santrale göre açılır"],
  [String(KURAL_SICILI_KAYDI), "Tarihli kayıt; her biri yürürlük tarihi ve dayanağıyla mevzuat kural sicilinde"],
  [TEST_YUVARLAK, "Otomatik test; tamamı her sürümde baştan sona koşar"],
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
        <a className="vt-ok-bag vt-rakamlar__kaynak" href="/yontem#yt-sayim">Sayım kuralı ve tarihli kayıt<Ok /></a>
      </div>
    </section>
  );
}
