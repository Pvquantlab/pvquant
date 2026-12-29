import { CanliGrafik, FarkLejanti, ORNEK, TEMSILI_NOT } from "./grafikler/Tuval";
import { programModeli, sapmaModeli, tahminModeli, type TahminModeli } from "./grafikler/gorunum";
import { saatAdi, yuzde1 } from "./grafikler/bicim";
import { GORELI_ADLAR, TESLIM_GUNU, UZLASTIRMA_GUNU, gunVerisi } from "./grafikler/temsiliVeri";
import { Ikon } from "./Ikon";

/** Ürün görselleri: referanstaki görsel kartların yerinde PVQuant'ın kendi arayüz kesitleri — saf HTML + SVG, raster ve
 *  video yok. Üç grafik panosu canlı telemetri tuvalidir (grafikler/): açık kartın içinde koyu grafik penceresi, üstünde
 *  etkin saatin değerleri; ekrana girince akar, fareyle / parmakla / klavyeyle taranır. Veri tek kaynaktan
 *  (grafikler/temsiliVeri.ts) gelir ve TEMSİLİDİR: her pano «Örnek santral görünümü» etiketi ve «gerçek santral verisi
 *  değildir» notu taşır; TL tutarı ya da doğruluk yüzdesi yok. Bu dosya durumsuzdur (oynatma durumu CanliGrafik'te). */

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

/** Etkin saatin çevresindeki üç saat: imleç gezdikçe tablo onunla kayar, etkin satır vurgulanır. */
function OzetTablosu({ model, aktif }: { model: TahminModeli; aktif: number }) {
  const ilk = Math.min(model.adet - 3, Math.max(0, aktif - 1));
  return (
    <table className="vt-seri">
      <thead><tr><th scope="col">Saat</th><th scope="col">Kötümser</th><th scope="col">Tahmin</th><th scope="col">İyimser</th></tr></thead>
      <tbody>
        {[ilk, ilk + 1, ilk + 2].map((i) => {
          const d = model.degerler[i];
          return (
            <tr key={i} className={i === aktif ? "vt-seri__etkin" : undefined}>
              <th scope="row">{GORELI_ADLAR[d.gun]} {saatAdi(d.saat)}</th><td>{yuzde1(d.kotumser)}</td><td className="vt-seri__ana">{yuzde1(d.tahmin)}</td><td>{yuzde1(d.iyimser)}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** Tahmin ve aralık: dört günlük akış + etkin saatin üç saatlik özet tablosu. */
export function TahminGorsel() {
  const model = tahminModeli("goreli");
  return (
    <figure className="vt-pano">
      <PanoUst ad="Saatlik tahmin ve aralık" alt={`Dört günlük akış · saatlik · ${BIRIM}`} />
      <CanliGrafik model={model} kimlik="vt-urun-tahmin" alt={(aktif) => <OzetTablosu model={model} aktif={aktif} />} />
      <figcaption className="vt-pano__not">{TEMSILI_NOT}</figcaption>
    </figure>
  );
}

/** Üretim programı: teslim gününün saatlik basamakları + indirilebilir dosya kartları. */
export function ProgramGorsel() {
  return (
    <figure className="vt-pano">
      <PanoUst ad="Üretim programı (KGÜP)" alt={`${GORELI_ADLAR[TESLIM_GUNU]} · teslim günü · saatlik · ${BIRIM}`} />
      <CanliGrafik model={programModeli()} kimlik="vt-urun-program" />
      <ul className="vt-dosyalar" role="list">
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>KGÜP dosyası</b>saatlik TPYS CSV şablonu</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>EAK dosyası</b>verilebilecek en yüksek güç, CSV</span></li>
      </ul>
      <figcaption className="vt-pano__not">{TEMSILI_NOT}</figcaption>
    </figure>
  );
}

/** Uzlaştırma kalemleri: saatlik program ↔ saatlik gerçekleşen farkı + iki ayrı kalem (tutar gösterilmez).
 *  Etkin saatte fark varsa (eksik ya da fazla üretim) iki kalem kartı da hafifçe vurgulanır: fark iki kalemi de doğurur. */
export function SapmaGorsel() {
  const model = sapmaModeli();
  return (
    <figure className="vt-pano">
      <PanoUst ad="Program ve gerçekleşen" alt={`${GORELI_ADLAR[UZLASTIRMA_GUNU]} · temsili gün · saatlik · ${BIRIM}`} />
      <CanliGrafik model={model} kimlik="vt-urun-sapma" lejant={<FarkLejanti />} alt={(aktif) => {
        const sinif = model.saatler[aktif].yon === "esit" ? "vt-kalem" : "vt-kalem vt-kalem--etkin";
        return (
          <dl className="vt-kalemler">
            <div className={sinif}><dt>EDT</dt><dd>Enerji dengesizlik tutarı<span>ayrı kalem · kural ve fiyat kaynağı etiketli</span></dd></div>
            <div className={sinif}><dt>KÜPST</dt><dd>KGÜP sapma tutarı<span>ayrı kalem · kural ve fiyat kaynağı etiketli</span></dd></div>
          </dl>
        );
      }} />
      <figcaption className="vt-pano__not">{TEMSILI_NOT}</figcaption>
    </figure>
  );
}

/** Dönem raporu ve çalışma dosyaları: saatlik seri şeridi + dosya listesi. */
export function RaporGorsel() {
  const gun = gunVerisi(UZLASTIRMA_GUNU).filter((p) => p.saat >= 6 && p.saat <= 18);
  return (
    <figure className="vt-pano">
      <PanoUst ad="Dönem raporu ve çalışma dosyaları" alt="Aylık dönem · saatlik seriler" cip />
      <div className="vt-serit" role="img" aria-label="Temsili bir günün saatlik gerçekleşen üretimi, kurulu güce oran olarak çubuklarla.">
        {gun.map((p) => <i key={p.saat} className={`vt-serit__cubuk vt-h--${Math.round((p.gercek ?? 0) * 20)}`} />)}
      </div>
      <ul className="vt-dosyalar vt-dosyalar--liste" role="list">
        <li className="vt-dosya"><Ikon ad="rapor" /><span><b>Aylık dönem raporu</b>dönem özeti</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>Excel çalışma dosyası</b>saatlik seriler</span></li>
        <li className="vt-dosya"><Ikon ad="disaAktar" /><span><b>JSON çalışma dosyası</b>aynı veri, sisteminiz için</span></li>
      </ul>
    </figure>
  );
}
