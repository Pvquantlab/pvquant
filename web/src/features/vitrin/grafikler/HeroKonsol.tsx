import { useRef, useState, type FocusEvent, type KeyboardEvent } from "react";
import { programModeli, sapmaModeli, tahminModeli, type GorunumModeli } from "./gorunum";
import { sonrakiSekme } from "./oynatma";
import { TEMSILI_NOT, Tuval } from "./Tuval";
import { useCanliOynatma } from "./useCanliOynatma";

/** Hero konsolu: üç sekmeli canlı telemetri penceresi (saatlik tahmin · üretim programı · program ve gerçekleşen).
 *  Sunucuda ve ilk karede birinci sekme tam görünümle çizilir (derlemede HTML'e dökülen kabuk = React'in ilk karesi);
 *  ardından akış baştan oynar. Kullanıcı dokunmazsa sekmeler her döngünün sonunda sırayla döner; bir sekmeye
 *  tıklanınca konsol o sekmede kilitlenir ve akış o sekmede sıfırdan başlar. Duraklatılmış ya da taranan konsol dönmez;
 *  klavye odağı konsola girdiğinde de döndürme durur.
 *  Sekme geçişi zıplamaz: seçilen sekme hemen işaretlenir, çizim kısa bir perdeyle söner ve yeni görünüm sönmüş tuvalde
 *  devralır (`gosterilen`). Döngü sonundaki kendiliğinden dönüş de perdeyle yapılır: kısık tam gün zemini tuvalde durduğu
 *  için görünüm tek karede değiştirilmez. */
const SEKMELER: readonly { kimlik: string; ad: string; kisa: string; model: () => GorunumModeli }[] = [
  { kimlik: "tahmin", ad: "Saatlik tahmin", kisa: "Tahmin", model: () => tahminModeli("hafta") },
  { kimlik: "program", ad: "Üretim programı (KGÜP)", kisa: "KGÜP", model: programModeli },
  { kimlik: "sapma", ad: "Program ve gerçekleşen", kisa: "Uzlaştırma", model: sapmaModeli },
];

export function HeroKonsol() {
  const [secili, setSecili] = useState(0);
  const [gosterilen, setGosterilen] = useState(0);
  const durumu = useRef({ secili: 0, sabitlendi: false });
  const dugmeler = useRef<(HTMLButtonElement | null)[]>([]);
  const model = SEKMELER[gosterilen].model();
  const canli = useCanliOynatma({
    gorunum: model, baslangic: "bekleme",
    dongu: (tur) => {
      const yeni = sonrakiSekme(durumu.current.secili, SEKMELER.length, durumu.current.sabitlendi, tur);
      if (yeni !== null) sec(yeni, false);
    },
  });
  function sec(i: number, kullanici: boolean) {
    if (kullanici) durumu.current.sabitlendi = true;
    durumu.current.secili = i;
    setSecili(i);
    const goster = () => { setGosterilen(i); return SEKMELER[i].model(); };
    canli.gecis(goster);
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
    <figure className="vt-konsol" onFocusCapture={klavyeOdagi}>
      <div className="vt-sekmeler" role="tablist" aria-label="Örnek santral görünümleri" onKeyDown={tus}>
        {SEKMELER.map((s, i) => (
          <button key={s.kimlik} type="button" role="tab" id={`vt-sekme-${s.kimlik}`} className="vt-sekme" ref={(e) => { dugmeler.current[i] = e; }}
            aria-selected={i === secili} aria-controls="vt-konsol-pano" tabIndex={i === secili ? 0 : -1} onClick={() => sec(i, true)}>
            <span className="vt-sekme__uzun">{s.ad}</span><span className="vt-sekme__kisa">{s.kisa}</span>
          </button>
        ))}
      </div>
      <div className="vt-konsol__pano" role="tabpanel" id="vt-konsol-pano" aria-labelledby={`vt-sekme-${SEKMELER[secili].kimlik}`}>
        <Tuval model={model} canli={canli} kimlik={`vt-hero-${SEKMELER[gosterilen].kimlik}`} />
      </div>
      <figcaption className="vt-konsol__not">Saatlik değerler, kurulu güce oran. {TEMSILI_NOT}</figcaption>
    </figure>
  );
}
