import { CanliGrafik, ORNEK, PENCERE_NOTU, TEMSILI_NOT } from "./grafikler/Tuval";
import { programModeli, sapmaModeli, tahminModeli, type TahminModeli } from "./grafikler/gorunum";
import { yuzde1 } from "./grafikler/bicim";
import { GORELI_ADLAR, TESLIM_GUNU, UZLASTIRMA_GUNU, raporSaatleri } from "./grafikler/temsiliVeri";
import { Ikon } from "./Ikon";

/** Ürün görselleri: PVQuant'ın kendi arayüz kesitleri (saf HTML + SVG, raster ve video yok). Üç grafik panosu canlı
 *  telemetri tuvalidir (grafikler/). Veri tek kaynaktan (grafikler/temsiliVeri.ts) gelir ve TEMSİLİDİR: her pano «Örnek
 *  santral görünümü» etiketi ve «gerçek santral verisi değildir» notu taşır; TL tutarı ya da doğruluk yüzdesi yok.
 *  Bu dosya durumsuzdur (oynatma durumu CanliGrafik'te). */

/** Pano üstü: başlık solda; künye satırı altında tam genişlikte. Canlı panolarda «Örnek santral görünümü» etiketi
 *  telemetri şeridinin sağındadır; `cip` yalnız şeridi olmayan panoda (dönem raporu) başlığın sağına konur. */
function PanoUst({ ad, alt, cip = false }: { ad: string; alt: string; cip?: boolean }) {
  return (
    <div className="vt-pano__ust">
      <p className="vt-pano__ad">{ad}</p>
      {cip && <span className="vt-cip vt-pano__cip">{ORNEK}</span>}
      <p className="vt-pano__alt">{alt}</p>
    </div>
  );
}

const BIRIM = "kurulu güce oran, %";

/** Etkin adımın çevresindeki üç çeyrek saat: imleç gezdikçe tablo onunla kayar, etkin satır vurgulanır. */
export function OzetTablosu({ model, aktif }: { model: TahminModeli; aktif: number }) {
  const ilk = Math.min(model.adet - 3, Math.max(0, aktif - 1));
  return (
    <table className="vt-seri">
      <thead><tr><th scope="col">Saat</th><th scope="col">Kötümser</th><th scope="col">Tahmin</th><th scope="col">İyimser</th></tr></thead>
      <tbody>
        {[ilk, ilk + 1, ilk + 2].map((i) => {
          const d = model.nokta(i);
          return (
            <tr key={i} className={i === aktif ? "vt-seri__etkin" : undefined}>
              <th scope="row">{d.fullLabel}</th><td>{yuzde1(d.p10)}</td><td className="vt-seri__ana">{yuzde1(d.forecast)}</td><td>{yuzde1(d.p90)}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** Tahmin ve aralık: üç günlük akış + etkin adımın çevresindeki özet tablosu. */
export function TahminGorsel() {
  const model = tahminModeli();
  return (
    <figure className="vt-pano">
      <PanoUst ad="Saatlik tahmin ve aralık" alt={`Üç günlük örnek · ürün saatlik çalışır · ${BIRIM}`} />
      <CanliGrafik model={model} alt={(aktif) => <OzetTablosu model={model} aktif={aktif} />} />
      <figcaption className="vt-pano__not">{TEMSILI_NOT}</figcaption>
    </figure>
  );
}

/** Üretim programı: ertesi günün saatlik program eğrisi + indirilebilir dosya kartları. */
export function ProgramGorsel() {
  return (
    <figure className="vt-pano">
      <PanoUst ad="Üretim programı (KGÜP)" alt={`${GORELI_ADLAR[TESLIM_GUNU]} · saatlik · ${BIRIM}`} />
      <CanliGrafik model={programModeli()} />
      <ul className="vt-dosyalar" role="list">
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>KGÜP dosyası</b>TPYS'nin saatlik CSV düzeninde</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>EAK dosyası</b>verilebilecek en yüksek güç, CSV</span></li>
      </ul>
      <figcaption className="vt-pano__not">{TEMSILI_NOT} {PENCERE_NOTU}</figcaption>
    </figure>
  );
}

/** Program ve gerçekleşen: saatlik program ↔ gerçekleşen farkı + iki ayrı tutar kartı (tutar gösterilmez).
 *  Etkin anda fark varsa iki kart da hafifçe vurgulanır. */
export function SapmaGorsel() {
  const model = sapmaModeli();
  return (
    <figure className="vt-pano">
      <PanoUst ad="Program ve gerçekleşen" alt={`${GORELI_ADLAR[UZLASTIRMA_GUNU]} · temsili gün · ${BIRIM}`} />
      <CanliGrafik model={model} alt={(aktif) => {
        const sinif = model.yon(aktif) === "esit" ? "vt-kalem" : "vt-kalem vt-kalem--etkin";
        return (
          <dl className="vt-kalemler">
            <div className={sinif}><dt>EDT</dt><dd>Enerji dengesizlik tutarı<span>satılan ile üretilen arasındaki farktan doğar</span></dd></div>
            <div className={sinif}><dt>KÜPST</dt><dd>KGÜP sapma tutarı<span>sapmanın izin verilen payı aşan kısmından doğar</span></dd></div>
          </dl>
        );
      }} />
      <figcaption className="vt-pano__not">{TEMSILI_NOT}</figcaption>
    </figure>
  );
}

/** Aylık rapor ve veri dosyaları: saatlik şerit + dosya listesi. */
export function RaporGorsel() {
  const gun = raporSaatleri();
  return (
    <figure className="vt-pano">
      <PanoUst ad="Aylık rapor ve veri dosyaları" alt="Aylık dönem · saatlik veriler" cip />
      <div className="vt-serit" role="img" aria-label="Temsili bir günün saatlik gerçekleşen üretimi, kurulu güce oran olarak çubuklarla.">
        {gun.map((p) => <i key={p.saat} className={`vt-serit__cubuk vt-h--${Math.round(p.gercek / 5)}`} />)}
      </div>
      <ul className="vt-dosyalar vt-dosyalar--liste" role="list">
        <li className="vt-dosya"><Ikon ad="rapor" /><span><b>Aylık rapor</b>dönem özeti</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>Excel dosyası</b>saatlik veriler</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>JSON dosyası</b>aynı veri, sisteminiz için</span></li>
      </ul>
    </figure>
  );
}
