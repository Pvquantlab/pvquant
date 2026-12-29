import { numuneGun, NUMUNE_TARIH } from "./numuneGun";
import { TEMSILI_GUN } from "./temsiliGun";
import { yuzde1 } from "./egri";
import { Grafik, Lejant, type GrafikTuru } from "./Grafik";
import { Ikon } from "./Ikon";

/** Ürün görselleri (29.12.2026 Solargis katmanı): referanstaki görsel kartların yerinde PVQuant'ın kendi arayüz kesitleri —
 *  saf HTML + SVG, raster ve video yok. Her kart «Örnek santral görünümü» etiketi taşır; sayılar numuneGun.ts'teki
 *  01.10.2026 örnek gününden okunur (uydurma değer, TL tutarı ya da doğruluk yüzdesi yok). Bileşenler durumsuzdur. */
const saatAdi = (s: number) => `${String(s).padStart(2, "0")}:00`;
const ORNEK = "Örnek santral görünümü";
const OKUMA_SAATI = 12;

/** Pano üstü: başlık solda, «Örnek santral görünümü» rozeti HER genişlikte kartın sağ üst köşesinde (beş panoda aynı hizada);
 *  künye satırı ikisinin altında tam genişlikte. */
function PanoUst({ ad, alt }: { ad: string; alt: string }) {
  return (
    <div className="vt-pano__ust">
      <p className="vt-pano__ad">{ad}</p>
      <span className="vt-cip vt-pano__cip">{ORNEK}</span>
      <p className="vt-pano__alt">{alt}</p>
    </div>
  );
}

/** Hero panosu: gün öncesi tahmin + gerçekleşen, seçili saatin okuması. */
export function HeroPano() {
  const n = numuneGun().find((p) => p.saat === OKUMA_SAATI)!;
  return (
    <figure className="vt-pano vt-pano--hero">
      <PanoUst ad="Gün öncesi tahmin ve gerçekleşen" alt={`${NUMUNE_TARIH} · saatlik · kurulu güce oran, %`} />
      <Lejant tur="tahmin" />
      <Grafik tur="tahmin" />
      <dl className="vt-okuma">
        <div className="vt-okuma__oge"><dt>{saatAdi(OKUMA_SAATI)} tahmin</dt><dd>{yuzde1(n.p50)}</dd></div>
        <div className="vt-okuma__oge"><dt>{saatAdi(OKUMA_SAATI)} gerçekleşen</dt><dd>{yuzde1(n.gercek)}</dd></div>
        <div className="vt-okuma__oge"><dt>{saatAdi(OKUMA_SAATI)} aralık</dt><dd>{yuzde1(n.p10)} – {yuzde1(n.p90)}</dd></div>
      </dl>
      <figcaption className="vt-pano__not">Araştırma koşusundan alınmış örnek gündür; canlı panel çıktısı ya da doğruluk sonucu değildir.</figcaption>
    </figure>
  );
}

function GrafikPano({ tur, ad }: { tur: GrafikTuru; ad: string }) {
  return (
    <>
      <PanoUst ad={ad} alt={`${NUMUNE_TARIH} · kurulu güce oran, %`} />
      <Lejant tur={tur} />
      <Grafik tur={tur} kucuk />
    </>
  );
}

/** Tahmin ve aralık: grafik + üç saatlik değer şeridi. */
export function TahminGorsel() {
  const saatler = numuneGun().filter((p) => p.saat >= 11 && p.saat <= 13);
  return (
    <figure className="vt-pano">
      <GrafikPano tur="tahmin" ad="Saatlik tahmin ve aralık" />
      <table className="vt-seri">
        <thead><tr><th scope="col">Saat</th><th scope="col">Kötümser</th><th scope="col">Tahmin</th><th scope="col">İyimser</th></tr></thead>
        <tbody>
          {saatler.map((p) => (
            <tr key={p.saat}><th scope="row">{saatAdi(p.saat)}</th><td>{yuzde1(p.p10)}</td><td className="vt-seri__ana">{yuzde1(p.p50)}</td><td>{yuzde1(p.p90)}</td></tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

/** Üretim programı: saatlik basamak + indirilebilir dosya çipleri. */
export function ProgramGorsel() {
  return (
    <figure className="vt-pano">
      <GrafikPano tur="program" ad="Üretim programı (KGÜP)" />
      <ul className="vt-dosyalar" role="list">
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>KGÜP dosyası</b>saatlik TPYS CSV şablonu</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>EAK dosyası</b>verilebilecek en yüksek güç, CSV</span></li>
      </ul>
    </figure>
  );
}

/** Uzlaştırma kalemleri: saatlik program ↔ saatlik gerçekleşen farkı + iki ayrı kalem (tutar gösterilmez).
 *  Bu pano TEMSİLİ günle çizilir (temsiliGun.ts; ölçüm değildir): künye «temsili gün» der, yıl yazmaz; altındaki not açıkça söyler. */
export function SapmaGorsel() {
  return (
    <figure className="vt-pano">
      <PanoUst ad="Program ve gerçekleşen" alt={`${TEMSILI_GUN} · temsili gün · kurulu güce oran, %`} />
      <Lejant tur="sapma" />
      <Grafik tur="sapma" />
      <dl className="vt-kalemler">
        <div className="vt-kalem"><dt>EDT</dt><dd>Enerji dengesizlik tutarı<span>ayrı kalem · kural ve fiyat kaynağı etiketli</span></dd></div>
        <div className="vt-kalem"><dt>KÜPST</dt><dd>KGÜP sapma tutarı<span>ayrı kalem · kural ve fiyat kaynağı etiketli</span></dd></div>
      </dl>
      <figcaption className="vt-pano__not">Temsili gündür; gerçek santral verisi değildir.</figcaption>
    </figure>
  );
}

/** Dönem raporu ve çalışma dosyaları: saatlik seri şeridi + dosya listesi. */
export function RaporGorsel() {
  const gun = numuneGun().filter((p) => p.saat >= 6 && p.saat <= 18);
  return (
    <figure className="vt-pano">
      <PanoUst ad="Dönem raporu ve çalışma dosyaları" alt="Aylık dönem · saatlik seriler" />
      <div className="vt-serit" role="img" aria-label="Örnek günün saatlik gerçekleşen üretimi, kurulu güce oran olarak çubuklarla.">
        {gun.map((p) => <i key={p.saat} className={`vt-serit__cubuk vt-h--${Math.round(p.gercek * 20)}`} />)}
      </div>
      <ul className="vt-dosyalar vt-dosyalar--liste" role="list">
        <li className="vt-dosya"><Ikon ad="rapor" /><span><b>Aylık dönem raporu</b>dönem özeti</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>Excel çalışma dosyası</b>saatlik seriler</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>JSON çalışma dosyası</b>aynı veri, sisteminiz için</span></li>
      </ul>
    </figure>
  );
}
