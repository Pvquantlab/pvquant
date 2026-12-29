import { numuneGun } from "./numuneGun";
import { temsiliGun, yuzdeSinifi, TEMSILI_GUN, type TemsiliSaat } from "./temsiliGun";
import { EGRI_H, EGRI_W, bantYolu, basamakYolu, cizgiYolu } from "./egri";

/** Örnek gün grafiği (29.12.2026 Solargis katmanı) — hero panosu ve ürün görselleri aynı bileşeni kullanır.
 *  Renk sözleşmesi: mavi = tahmin (çizgi, basamak ve iyimser–kötümser bant), amber = YALNIZ gerçekleşen üretim.
 *  Eksen yazıları HTML'dir (sabit punto, keskin); konumlar sınıfla verilir, satır içi stil yok. Durumsuzdur: derlemede
 *  HTML'e dökülen kabukta da aynı çizilir.
 *  tur:
 *   - tahmin (bant + tahmin + gerçekleşen) ve program (bant + saatlik basamak): numuneGun.ts (01.10.2026 araştırma koşusu;
 *     canlı panel çıktısı DEĞİL), kutuya gerilen SVG eğrileri (vector-effect ile çizgi kalınlığı sabit).
 *   - sapma («Program ve gerçekleşen»): temsiliGun.ts (elle kurulmuş TEMSİLİ gün; ölçüm değildir ve pano bunu söyler).
 *     SVG değil, piksel ızgarasına oturan HTML kutuları: her saat bir sütun (gerçekleşen), sütun genişliğinde yatay program
 *     çizgisi. Dikey bağlantı çizgisi YOK — hiçbir çizgi üst üste binmez. Fark yalnız belirgin olduğu saatlerde çizilir:
 *     eksik üretimde sütun tepesi ile program çizgisi arası soğuk gri, fazla üretimde çizginin üstünde kalan kısım koyu amber. */
export type GrafikTuru = "tahmin" | "program" | "sapma";

const Y_ISARET = [0, 25, 50, 75, 100] as const;
const X_ISARET = [6, 9, 12, 15, 18] as const;
const saatAdi = (s: number) => `${String(s).padStart(2, "0")}:00`;

const ACIKLAMA: Record<GrafikTuru, string> = {
  tahmin: "Mavi çizgi tahmini, mavi bant iyimser–kötümser aralığı, amber çizgi gerçekleşen üretimi gösterir. Sabah saatlerinde gerçekleşen üretim aralığın altında kalıyor; öğleden sonra aralığın içinde.",
  program: "Basamaklı mavi çizgi, tahminin beklenen değerinden kurulan saatlik üretim programını; bant aynı saatlerin iyimser–kötümser aralığını gösterir.",
  sapma: "Sütunlar saatlik gerçekleşen üretimi, her sütunun üstündeki koyu yatay çizgi o saatin programını gösterir. On birden on üçe kadar iki saatte gerçekleşen programın altında (eksik üretim), on dörtten on altıya kadar iki saatte programın üstünde (fazla üretim); öteki saatlerde programa eşit.",
};

export function Grafik({ tur, kucuk = false }: { tur: GrafikTuru; kucuk?: boolean }) {
  const gun = numuneGun();
  const temsili = tur === "sapma" ? temsiliGun() : null;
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
        {temsili ? (
          <div className="vt-sutunlar">{temsili.map((p) => <Sutun key={p.saat} p={p} />)}</div>
        ) : (
          <svg className="vt-grafik__svg" viewBox={`0 0 ${EGRI_W} ${EGRI_H}`} preserveAspectRatio="none" focusable="false">
            <path className="vt-egri vt-egri--bant" d={bantYolu(gun)} />
            {tur === "tahmin" && <path className="vt-egri vt-egri--tahmin" d={cizgiYolu(gun, "p50")} />}
            {tur === "program" && <path className="vt-egri vt-egri--tahmin vt-egri--adim" d={basamakYolu(gun)} />}
            {tur === "tahmin" && <path className="vt-egri vt-egri--gercek" d={cizgiYolu(gun, "gercek")} />}
          </svg>
        )}
      </div>
    </div>
  );
}

/** Bir saatin sütunu. Kutular alttan yükselir, yükseklik yüzde sınıfıyla verilir (.vt-yz--N). Katman sırası (alttan üste):
 *  eksik (program yüksekliğinde gri) ya da fazla (gerçekleşen yüksekliğinde koyu amber) → dolu (sütun: ikisinden küçüğü) →
 *  hedef (program yüksekliğinde kutunun üst kenarı = yatay program çizgisi). Eşit saatte yalnız dolu + hedef çizilir:
 *  çizgi sütunun tepesine oturur. Sıfır saatte hiçbir şey çizilmez. */
function Sutun({ p }: { p: TemsiliSaat }) {
  const program = yuzdeSinifi(p.program), gercek = yuzdeSinifi(p.gercek);
  return (
    <div className="vt-sutun">
      {gercek < program && <i className={`vt-sutun__eksik vt-yz--${program}`} />}
      {gercek > program && <i className={`vt-sutun__fazla vt-yz--${gercek}`} />}
      {gercek > 0 && <i className={`vt-sutun__dolu${gercek > program ? " vt-sutun__dolu--duz" : ""} vt-yz--${Math.min(program, gercek)}`} />}
      {program > 0 && <i className={`vt-sutun__hedef vt-yz--${program}`} />}
    </div>
  );
}

/** Lejant: grafik türüne göre seri adları (renk tek başına anlam taşımaz; ad yanında yazılıdır). */
export function Lejant({ tur }: { tur: GrafikTuru }) {
  return (
    <ul className="vt-lejant" role="list">
      {tur === "tahmin" && <li><i className="vt-im vt-im--gercek" aria-hidden="true" />Gerçekleşen</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--sutun" aria-hidden="true" />Gerçekleşen (saatlik)</li>}
      {tur === "tahmin" && <li><i className="vt-im vt-im--tahmin" aria-hidden="true" />Tahmin</li>}
      {tur === "program" && <li><i className="vt-im vt-im--tahmin" aria-hidden="true" />Saatlik program</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--hedef" aria-hidden="true" />Program (saatlik)</li>}
      {tur !== "sapma" && <li><i className="vt-im vt-im--bant" aria-hidden="true" />İyimser–kötümser aralık</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--eksik" aria-hidden="true" />Eksik üretim</li>}
      {tur === "sapma" && <li><i className="vt-im vt-im--fazla" aria-hidden="true" />Fazla üretim</li>}
    </ul>
  );
}
