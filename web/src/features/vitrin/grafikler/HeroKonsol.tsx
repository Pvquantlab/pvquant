import { useRef, useState, type FocusEvent, type KeyboardEvent } from "react";
import { programModeli, sapmaModeli, tahminModeli, type GorunumModeli } from "./gorunum";
import { sonrakiSekme } from "./oynatma";
import { Denetim, PENCERE_NOTU, TEMSILI_NOT, Tuval } from "./Tuval";
import { useCanliOynatma } from "./useCanliOynatma";

/** Hero konsolu: üç sekmeli canlı telemetri penceresi (saatlik tahmin · üretim programı · program ve gerçekleşen); hero'nun
 *  sağ sütununu uçtan uca doldurur (geniş, yatay terminal). Üst çubuk tek satırdır: solda üç sekme, sağda «Örnek santral
 *  görünümü» etiketi ve Duraklat / Oynat. Altında tek satırlık ölçüm şeridi, tuval ve gösterge düğmeleri.
 *  Her sekme öncü noktanın ardından soldan sağa çizilir, sağ uçta bekler ve söner. Kullanıcı dokunmazsa sekmeler her turun
 *  sonunda sırayla döner; konsolun içine tıklanınca (sekme, gösterge düğmesi, oynatma) ya da klavye odağı girince konsol o
 *  sekmede sabitlenir: kapatılan seri, kullanıcının altından başka sekmeye kaymaz. Üç sekmede tuval yüksekliği aynıdır. */
const SEKMELER: readonly { kimlik: string; ad: string; kisa: string; model: () => GorunumModeli }[] = [
  { kimlik: "tahmin", ad: "Saatlik tahmin", kisa: "Tahmin", model: tahminModeli },
  { kimlik: "program", ad: "Üretim programı (KGÜP)", kisa: "KGÜP", model: programModeli },
  { kimlik: "sapma", ad: "Program ve gerçekleşen", kisa: "Uzlaştırma", model: sapmaModeli },
];

export function HeroKonsol() {
  const [secili, setSecili] = useState(0);
  const durumu = useRef({ secili: 0, sabitlendi: false });
  const dugmeler = useRef<(HTMLButtonElement | null)[]>([]);
  const model = SEKMELER[secili].model();
  const canli = useCanliOynatma({
    model,
    dongu: () => {
      const yeni = sonrakiSekme(durumu.current.secili, SEKMELER.length, durumu.current.sabitlendi);
      if (yeni !== null) sec(yeni, false);
      return yeni !== null;
    },
  });
  function sec(i: number, kullanici: boolean) {
    if (kullanici) durumu.current.sabitlendi = true;
    durumu.current.secili = i;
    setSecili(i);
  }
  /** Klavye odağı konsola girince kendiliğinden döndürme durur: okunan sekme kullanıcının altından değişmez. */
  const klavyeOdagi = (e: FocusEvent<HTMLElement>) => { if (e.target.matches(":focus-visible")) durumu.current.sabitlendi = true; };
  const tus = (e: KeyboardEvent<HTMLDivElement>) => {
    const n = SEKMELER.length;
    const yeni = e.key === "ArrowRight" ? (secili + 1) % n : e.key === "ArrowLeft" ? (secili + n - 1) % n : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : -1;
    if (yeni < 0) return;
    e.preventDefault();
    sec(yeni, true);
    dugmeler.current[yeni]?.focus();
  };
  return (
    <figure className="vt-konsol" onFocusCapture={klavyeOdagi} onClickCapture={() => { durumu.current.sabitlendi = true; }}>
      <div className="vt-konsol__ust">
        <div className="vt-sekmeler" role="tablist" aria-label="Örnek santral görünümleri" onKeyDown={tus}>
          {SEKMELER.map((s, i) => (
            <button key={s.kimlik} type="button" role="tab" id={`vt-sekme-${s.kimlik}`} className="vt-sekme" ref={(e) => { dugmeler.current[i] = e; }}
              aria-selected={i === secili} aria-controls="vt-konsol-pano" tabIndex={i === secili ? 0 : -1} onClick={() => sec(i, true)}>
              <span className="vt-sekme__uzun">{s.ad}</span><span className="vt-sekme__kisa">{s.kisa}</span>
            </button>
          ))}
        </div>
        <div className="vt-konsol__denetim"><Denetim durum={canli.durum} canli={canli} /></div>
      </div>
      <div className="vt-konsol__pano" role="tabpanel" id="vt-konsol-pano" aria-labelledby={`vt-sekme-${SEKMELER[secili].kimlik}`}>
        <Tuval model={model} canli={canli} yalin />
      </div>
      <figcaption className="vt-konsol__not">Saatlik değerler, kurulu güce oran. {TEMSILI_NOT}{model.tur === "program" && ` ${PENCERE_NOTU}`}</figcaption>
    </figure>
  );
}
