import { GunesLogo } from "./GunesLogo";
import { CAGRI } from "./eylem";
import { Kunye } from "./Kunye";

/** Altbilgi (29.12.2026 Solargis katmanı): bej zemin, solda logo ve tek cümlelik tanım, sağda üç bağlantı sütunu; altta ince
 *  çizgiyle ayrılan satır (künye + iki bağlantı). Yalnız bugün var olan yüzeylere bağ verilir.
 *  onPanel yoksa (/yontem, /fiyatlandirma) «Panele giriş» çıkmaz, çapalar ana sayfaya (/#…) gider.
 *  Alt satırın solu künye yuvasıdır (Kunye.tsx ← kurumsal.ts): unvan, adres ve iletişim ürün sahibinden gelince orada çizilir;
 *  yuva boşken yer tutucu cümle basılmaz. */
const SUTUNLAR: readonly { ad: string; baglar: readonly (readonly [string, string])[] }[] = [
  { ad: "Ürün", baglar: [
    ["Genel bakış", "#nedir"],
    ["Saatlik tahmin ve aralık", "#urun"],
    ["Neden PVQuant", "#neden"],
    ["Kullanım alanları", "#kullanim"],
    ["Türkiye piyasası", "/yontem#para"],
  ] },
  { ad: "Doğruluk ve yöntem", baglar: [
    ["Doğruluk nasıl ölçülür", "#dogruluk"],
    ["Yöntem ve doğrulama", "/yontem"],
    ["Metrik sözlüğü", "/yontem#yt-tanimlar"],
    ["Aralık ve kayıt disiplini", "/yontem#yt-disiplin"],
  ] },
  { ad: "Kurumsal", baglar: [
    ["Fiyatlandırma", "/fiyatlandirma"],
    [CAGRI, "#basla"],
    ["Sık sorulan sorular", "#sss"],
    ["Veri güvenliği ve KVKK", "/yontem#kvkk"],
  ] },
];

export function Altbilgi({ onPanel }: { onPanel?: () => void }) {
  const on = onPanel ? "" : "/";
  return (
    <footer className="vt-alt">
      <div className="vt-kap">
        <div className="vt-alt__izgara">
          <div className="vt-alt__marka">
            <a className="vt-logo" href="/"><GunesLogo />PVQuant</a>
            <p className="vt-alt__tanim">Güneş santralleri için saatlik üretim tahmini; her gece gerçekleşen üretimle karşılaştırılır. Tahmin santralin yapısından başlar, geçmiş üretimle aylık periyodik kalibrasyondan geçer.</p>
          </div>
          {SUTUNLAR.map((s) => (
            <nav key={s.ad} aria-label={s.ad}>
              <h2 className="vt-alt__baslik">{s.ad}</h2>
              <ul className="vt-alt__liste" role="list">
                {s.baglar.map(([ad, hedef]) => <li key={ad}><a href={hedef.startsWith("#") ? on + hedef : hedef}>{ad}</a></li>)}
              </ul>
            </nav>
          ))}
        </div>
        <div className="vt-alt__son">
          <Kunye />
          <span className="vt-alt__son-bag">
            <a href="/yontem#kvkk">Veri güvenliği ve KVKK</a>
            {onPanel && <button type="button" onClick={onPanel}>Panele giriş</button>}
          </span>
        </div>
      </div>
    </footer>
  );
}
