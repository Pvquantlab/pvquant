import { numuneGun } from "./numuneGun";
import { temsiliGun, TEMSILI_GUN } from "./temsiliGun";
import { EGRI_H, EGRI_W, adimYolu, bantYolu, basamakYolu, cizgiYolu, farkBloklari } from "./egri";

/** Örnek gün grafiği (29.12.2026 Solargis katmanı) — hero panosu ve ürün görselleri aynı bileşeni kullanır.
 *  Veri tek kaynaktan: numuneGun.ts (01.10.2026 araştırma koşusu; canlı panel çıktısı DEĞİL). Burada sayı üretilmez.
 *  Renk sözleşmesi: mavi = tahmin (çizgi, basamak ve iyimser–kötümser bant), amber = YALNIZ gerçekleşen üretim.
 *  Çizim: eksen yazıları HTML (sabit punto, keskin), eğriler kutuya gerilen SVG (vector-effect ile çizgi kalınlığı sabit);
 *  konumlar sınıfla verilir, satır içi stil yok. Durumsuzdur: derlemede HTML'e dökülen kabukta da aynı çizilir.
 *  tur: tahmin (bant + tahmin + gerçekleşen), program (bant + saatlik basamak), sapma (program ve gerçekleşen saatlik basamak +
 *  ikisi arasındaki saatlik fark blokları).
 *  «sapma» türü ayrı veri kullanır: temsiliGun.ts (elle kurulmuş TEMSİLİ gün; ölçüm değildir ve pano bunu söyler). Uzlaştırma
 *  saatlik yapıldığı için orada gerçekleşen de saatlik basamaktır; fark bloğu iki basamağın arasına tam oturur. */
export type GrafikTuru = "tahmin" | "program" | "sapma";

const Y_ISARET = [0, 25, 50, 75, 100] as const;
const X_ISARET = [6, 9, 12, 15, 18] as const;
const saatAdi = (s: number) => `${String(s).padStart(2, "0")}:00`;

const ACIKLAMA: Record<GrafikTuru, string> = {
  tahmin: "Mavi çizgi tahmini, mavi bant iyimser–kötümser aralığı, amber çizgi gerçekleşen üretimi gösterir. Sabah saatlerinde gerçekleşen üretim aralığın altında kalıyor; öğleden sonra aralığın içinde.",
  program: "Basamaklı mavi çizgi, tahminin beklenen değerinden kurulan saatlik üretim programını; bant aynı saatlerin iyimser–kötümser aralığını gösterir.",
  sapma: "Kesikli basamak saatlik programı, amber basamak saatlik gerçekleşen üretimi, aradaki bloklar saatlik farkı gösterir: öğleye doğru iki saatte gerçekleşen programın altında (eksik üretim), öğleden sonra iki saatte hafif üstünde (fazla üretim).",
};

export function Grafik({ tur, kucuk = false }: { tur: GrafikTuru; kucuk?: boolean }) {
  const gun = numuneGun();
  const temsili = tur === "sapma" ? temsiliGun() : null;
  const sapma = temsili ? farkBloklari(temsili) : null;
  const gunAdi = temsili
    ? `Temsili bir ${TEMSILI_GUN} günü, kurulu güce oran olarak saatlik değerler.`
    : "1 Ekim 2026 örnek günü, kurulu güce oran olarak saatlik değerler.";
  const sonNot = temsili
    ? "Temsili örnektir; gerçek santral verisi, canlı panel çıktısı ya da sonuç değildir."
    : "Örnek santral görünümüdür; canlı panel çıktısı ya da sonuç değildir.";
  return (
    <div className={kucuk ? "vt-grafik vt-grafik--kucuk" : "vt-grafik"} role="img"
      aria-label={`${gunAdi} ${ACIKLAMA[tur]} ${sonNot}`}>
      <div className="vt-grafik__alan" aria-hidden="true">
        {Y_ISARET.map((v) => <i key={v} className={`vt-grafik__cizgi vt-y--${v}`} />)}
        {Y_ISARET.map((v) => <span key={v} className={`vt-grafik__yet vt-y--${v}`}>{v}</span>)}
        {X_ISARET.map((s) => <span key={s} className={`vt-grafik__xet vt-x--${s}`}>{saatAdi(s)}</span>)}
        <svg className="vt-grafik__svg" viewBox={`0 0 ${EGRI_W} ${EGRI_H}`} preserveAspectRatio="none" focusable="false">
          {tur !== "sapma" && <path className="vt-egri vt-egri--bant" d={bantYolu(gun)} />}
          {sapma && <path className="vt-egri vt-egri--eksik" d={sapma.eksik} />}
          {sapma && sapma.fazla && <path className="vt-egri vt-egri--fazla" d={sapma.fazla} />}
          {tur === "tahmin" && <path className="vt-egri vt-egri--tahmin" d={cizgiYolu(gun, "p50")} />}
          {tur === "program" && <path className="vt-egri vt-egri--tahmin" d={basamakYolu(gun)} />}
          {temsili && <path className="vt-egri vt-egri--program" d={adimYolu(temsili.map((p) => [p.saat, p.program] as const))} />}
          {temsili && <path className="vt-egri vt-egri--gercek vt-egri--adim" d={adimYolu(temsili.map((p) => [p.saat, p.gercek] as const))} />}
          {tur === "tahmin" && <path className="vt-egri vt-egri--gercek" d={cizgiYolu(gun, "gercek")} />}
        </svg>
      </div>
    </div>
  );
}

/** Lejant: grafik türüne göre seri adları (renk tek başına anlam taşımaz; ad yanında yazılıdır). */
export function Lejant({ tur }: { tur: GrafikTuru }) {
  return (
    <ul className="vt-lejant" role="list">
      {tur === "tahmin" && <li><i className="vt-im vt-im--gercek" aria-hidden="true" />Gerçekleşen</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--gercek" aria-hidden="true" />Gerçekleşen (saatlik)</li>}
      {tur === "tahmin" && <li><i className="vt-im vt-im--tahmin" aria-hidden="true" />Tahmin</li>}
      {tur === "program" && <li><i className="vt-im vt-im--tahmin" aria-hidden="true" />Saatlik program</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--program" aria-hidden="true" />Program (saatlik)</li>}
      {tur !== "sapma" && <li><i className="vt-im vt-im--bant" aria-hidden="true" />İyimser–kötümser aralık</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--eksik" aria-hidden="true" />Eksik üretim</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--fazla" aria-hidden="true" />Fazla üretim</li>}
    </ul>
  );
}
