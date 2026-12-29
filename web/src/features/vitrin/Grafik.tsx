import { numuneGun } from "./numuneGun";
import { EGRI_H, EGRI_W, bantYolu, basamakYolu, cizgiYolu, sapmaYollari } from "./egri";

/** Örnek gün grafiği (29.12.2026 Solargis katmanı) — hero panosu ve ürün görselleri aynı bileşeni kullanır.
 *  Veri tek kaynaktan: numuneGun.ts (01.10.2026 araştırma koşusu; canlı panel çıktısı DEĞİL). Burada sayı üretilmez.
 *  Renk sözleşmesi: mavi = tahmin (çizgi, basamak ve iyimser–kötümser bant), amber = YALNIZ gerçekleşen üretim.
 *  Çizim: eksen yazıları HTML (sabit punto, keskin), eğriler kutuya gerilen SVG (vector-effect ile çizgi kalınlığı sabit);
 *  konumlar sınıfla verilir, satır içi stil yok. Durumsuzdur: derlemede HTML'e dökülen kabukta da aynı çizilir.
 *  tur: tahmin (bant + tahmin + gerçekleşen), program (bant + saatlik basamak), sapma (basamak + gerçekleşen + fark çubukları). */
export type GrafikTuru = "tahmin" | "program" | "sapma";

const Y_ISARET = [0, 25, 50, 75, 100] as const;
const X_ISARET = [6, 9, 12, 15, 18] as const;
const saatAdi = (s: number) => `${String(s).padStart(2, "0")}:00`;

const ACIKLAMA: Record<GrafikTuru, string> = {
  tahmin: "Mavi çizgi tahmini, mavi bant iyimser–kötümser aralığı, amber çizgi gerçekleşen üretimi gösterir. Sabah saatlerinde gerçekleşen üretim aralığın altında kalıyor; öğleden sonra aralığın içinde.",
  program: "Basamaklı mavi çizgi, tahminin beklenen değerinden kurulan saatlik üretim programını; bant aynı saatlerin iyimser–kötümser aralığını gösterir.",
  sapma: "Basamaklı çizgi saatlik programı, amber çizgi gerçekleşen üretimi, çubuklar ikisi arasındaki saatlik farkı gösterir.",
};

export function Grafik({ tur, kucuk = false }: { tur: GrafikTuru; kucuk?: boolean }) {
  const gun = numuneGun();
  const sapma = tur === "sapma" ? sapmaYollari(gun) : null;
  return (
    <div className={kucuk ? "vt-grafik vt-grafik--kucuk" : "vt-grafik"} role="img"
      aria-label={`1 Ekim 2026 örnek günü, kurulu güce oran olarak saatlik değerler. ${ACIKLAMA[tur]} Örnek santral görünümüdür; canlı panel çıktısı ya da sonuç değildir.`}>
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
          {tur === "sapma" && <path className="vt-egri vt-egri--program" d={basamakYolu(gun)} />}
          {tur !== "program" && <path className="vt-egri vt-egri--gercek" d={cizgiYolu(gun, "gercek")} />}
        </svg>
      </div>
    </div>
  );
}

/** Lejant: grafik türüne göre seri adları (renk tek başına anlam taşımaz; ad yanında yazılıdır). */
export function Lejant({ tur }: { tur: GrafikTuru }) {
  return (
    <ul className="vt-lejant" role="list">
      {tur !== "program" && <li><i className="vt-im vt-im--gercek" aria-hidden="true" />Gerçekleşen</li>}
      {tur === "tahmin" && <li><i className="vt-im vt-im--tahmin" aria-hidden="true" />Tahmin</li>}
      {tur === "program" && <li><i className="vt-im vt-im--tahmin" aria-hidden="true" />Saatlik program</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--program" aria-hidden="true" />Program</li>}
      {tur !== "sapma" && <li><i className="vt-im vt-im--bant" aria-hidden="true" />İyimser–kötümser aralık</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--eksik" aria-hidden="true" />Saatlik fark</li>}
    </ul>
  );
}
