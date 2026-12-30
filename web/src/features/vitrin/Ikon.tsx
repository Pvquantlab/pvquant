import type { ReactNode } from "react";

/** Vitrin simge dili (30.12.2026) — tek modül, tek ızgara, tek ağırlık.
 *  - Izgara 24 × 24 birim, 2 birim güvenli kenar; köşe yarıçapı 2, uç ve köşe yuvarlak. Koordinatlar tam, yarım ya da
 *    çeyrek birimdedir; eğik çizgiler birkaç sabit açıdan seçilir (yamuk ya da elle çizilmiş görünen yol yok).
 *  - Çizgi her boyda 1,5 px'tir: kalınlık CSS'te (.vt-ikon) tanımlıdır ve ölçekle değişmez (non-scaling-stroke); simge
 *    18, 20 ya da 24 px çizilse de görsel ağırlık aynıdır. Çizimde stroke-width niteliği yazılmaz.
 *  - İki ton: anlamı taşıyan TEK yüzey (aralık bandı, PV modülü, kalkanın içi, onay mührü …) aynı rengin soluk dolgusudur
 *    (.vt-ikon__ton); çizgi her zaman tam renktir. Dolu küçük nokta .vt-ikon__dolu.
 *  - Renk currentColor'dan gelir: içerik yüzeyinde vurgu turuncusu, hero karolarında beyaz. Kart ve menü simgeleri sıcak
 *    tonlu kare rozetin (IkonKaro) içinde durur; hero karoları aynı rozetin dolu hâlidir.
 *  - Simgeler süstür (aria-hidden): anlam her zaman yanındaki başlıkta yazılıdır. Satır içi stil yok.
 *  Genel amaçlı simgelerin geometrisi Lucide ailesinden (ISC) uyarlanmıştır; enerji simgeleri (teslim, seviye, nobet,
 *  finans, lisansli, lisanssiz, aralik) bu ızgarada PVQuant için çizilmiştir. */
const T = "vt-ikon__ton";
const KALKAN = "M12 2.75 4.75 5.5v5.75c0 4.75 3 8.25 7.25 10 4.25-1.75 7.25-5.25 7.25-10V5.5Z";
const CAN = "M6 9a6 6 0 0 1 12 0c0 5.5 2 8 2 8H4s2-2.5 2-8";
const CIZIM = {
  /* ── ürün ve yöntem ── */
  /** Saatlik tahmin: eksen + günlük üretim eğrisi; eğrinin altı tonlu. */
  tahmin: <><path className={T} d="M7 15c2 0 3-7 6-7s3 4 6 4v6.5H7Z" /><path d="M3 3v16a2 2 0 0 0 2 2h16M7 15c2 0 3-7 6-7s3 4 6 4" /></>,
  /** Aralık: iyimser ve kötümser eğri, arası tonlu bant (sayfadaki grafiklerin bandı). */
  aralik: <><path className={T} d="M7 11c2.5 0 3.5-5 6.5-5S17 8.5 19 8.5V15c-2 0-2.5-1.5-5.5-1.5S9.5 17 7 17Z" /><path d="M3 3v16a2 2 0 0 0 2 2h16M7 11c2.5 0 3.5-5 6.5-5S17 8.5 19 8.5M7 17c2.5 0 3.5-3.5 6.5-3.5S17 15 19 15" /></>,
  /** Üretim programı: teslim günü (takvim) içinde saatlik basamak. */
  program: <><path className={T} d="M3 10V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4Z" /><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M8 2v4M16 2v4M3 10h18M7 17v-3h3.5v-2H14v3h3.5" /></>,
  uzlastirma: <><path className={T} d="M2.5 13a3 3 0 0 0 5 0ZM16.5 13a3 3 0 0 0 5 0Z" /><path d="M12 3v18M5 21h14M5 7h14M5 7l-2.5 6a3 3 0 0 0 5 0L5 7ZM19 7l-2.5 6a3 3 0 0 0 5 0L19 7Z" /></>,
  rapor: <><path className={T} d="M14 2v4a2 2 0 0 0 2 2h4Z" /><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" /><path d="M14 2v4a2 2 0 0 0 2 2h4M8 18v-2M12 18v-6M16 18v-4" /></>,
  kalibrasyon: <><path className={T} d="M12.5 6a2.5 2.5 0 0 0 5 0 2.5 2.5 0 0 0-5 0ZM5.5 12a2.5 2.5 0 0 0 5 0 2.5 2.5 0 0 0-5 0ZM10.5 18a2.5 2.5 0 0 0 5 0 2.5 2.5 0 0 0-5 0Z" /><path d="M3 6h9.5M17.5 6H21M3 12h2.5M10.5 12H21M3 18h7.5M15.5 18H21" /><circle cx="15" cy="6" r="2.5" /><circle cx="8" cy="12" r="2.5" /><circle cx="13" cy="18" r="2.5" /></>,
  kayit: <><rect className={T} x="8" y="2" width="8" height="4" rx="1" /><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" /><rect x="8" y="2" width="8" height="4" rx="1" /><path d="m8.5 14 2.5 2.5 4.5-4.5" /></>,
  kural: <><path className={T} d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20v5H6.5A2.5 2.5 0 0 1 4 19.5Z" /><path d="M4 19.5V5a2 2 0 0 1 2-2h14v14H6.5A2.5 2.5 0 0 0 4 19.5Zm0 0A2.5 2.5 0 0 0 6.5 22H20v-5" /><path d="M9 8h7M9 12h5" /></>,
  alarm: <><path className={T} d={`${CAN}Z`} /><path d={`${CAN}M10 21h4`} /></>,
  kurulum: <><path className={T} d="M6 7h12v4a6 6 0 0 1-12 0Z" /><path d="M9 2v5M15 2v5M6 7h12v4a6 6 0 0 1-12 0V7ZM12 17v5" /></>,
  veri: <><rect className={T} x="4" y="11" width="16" height="10" rx="2" /><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4M12 15v2" /></>,
  disaAktar: <><path className={T} d="M4 17h16v2a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2Z" /><path d="M12 3v12M7 10l5 5 5-5M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" /></>,
  /* ── kullanım alanları ── */
  /** Program teslimi: saatlik basamak taşıyan dosya + onay mührü (hazır ve teslim edilebilir çizelge). */
  teslim: <><circle className={T} cx="17.5" cy="17.5" r="4.5" /><path d="M20 10.5V8l-6-6H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h4.5" /><path d="M14 2v4a2 2 0 0 0 2 2h4M7.5 14.5v-2.25h2.25V9h2.5v3.25h1.25" /><circle cx="17.5" cy="17.5" r="4.5" /><path d="m15.5 17.5 1.5 1.5 2.5-2.5" /></>,
  /** Gün öncesi seviye seçimi: üst ve alt sınır, arası tonlu aralık; içinde seçilen seviye çizgisi ve hedef halkası. */
  seviye: <><path className={T} d="M3 5h18v14H3Z" /><path d="M3 5h18M3 19h18M3 10h6M15 10h6" /><circle cx="12" cy="10" r="3" /><circle className="vt-ikon__dolu" cx="12" cy="10" r="1" /></>,
  /** Operasyon nöbeti: koruma kalkanı içinde kesintisiz izleme nabzı. */
  nobet: <><path className={T} d={KALKAN} /><path d={KALKAN} /><path d="M8 12h1.75l1.5-3 1.75 5.5 1.25-2.5H16" /></>,
  /** Finansman ön değerlendirmesi: üretim dağılımı; beklenen (P50) ve güvenli (P90) değer çizgileri, P90'ın sağı tonlu. */
  finans: <><path className={T} d="M8 10.5C9 7 10.2 5 12 5c4 0 4.5 12.5 8.5 12.5v2.75H8Z" /><path d="M2.75 20.25h18.5M3.5 17.5c4 0 4.5-12.5 8.5-12.5s4.5 12.5 8.5 12.5M8 10.5v9.75M12 5v15.25" /></>,
  /** Lisanslı GES: saha tipi PV dizisi + iletim direği (şebekeye bağlı, programını piyasaya veren santral). */
  lisansli: <><path className={T} d="M4.75 8.5h7.5l2 12H2.75Z" /><path d="M4.75 8.5h7.5l2 12H2.75ZM3.75 14.5h9.5M8.5 8.5v12M19 3l-2 17.5M19 3l2 17.5M16 7.5h6M16.5 12h5" /></>,
  /** Lisanssız GES: düz çatılı ticari / sanayi yapısı ve çatısındaki eğik PV modülleri (öz tüketim). */
  lisanssiz: <><path className={T} d="M5.5 10.5 7.25 6h4L9.5 10.5ZM12.75 10.5 14.5 6h4l-1.75 4.5Z" /><path d="M2 19h20M3.5 19v-8.5h17V19M9.5 19v-4.5h5V19M5.5 10.5 7.25 6h4L9.5 10.5M12.75 10.5 14.5 6h4l-1.75 4.5" /></>,
  /* ── genel ── */
  gunes: <><circle className={T} cx="12" cy="12" r="4" /><circle cx="12" cy="12" r="4" /><path d="M12 2.5V5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3 7 7M17 17l1.7 1.7M5.3 18.7 7 17M17 7l1.7-1.7" /></>,
  asagi: <path d="m6 9.5 6 6 6-6" />,
} as const satisfies Record<string, ReactNode>;

export type IkonAdi = keyof typeof CIZIM;

export function Ikon({ ad, sinif }: { ad: IkonAdi; sinif?: string }) {
  return (
    <svg className={sinif ? `vt-ikon ${sinif}` : "vt-ikon"} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {CIZIM[ad]}
    </svg>
  );
}

/** Kare rozet içinde simge (kart ve bölüm başlıkları): 44 × 44 sıcak tonlu karo, içinde 24 px simge (1 : 1, keskin). */
export function IkonKaro({ ad, sinif }: { ad: IkonAdi; sinif?: string }) {
  return <span className={sinif ? `vt-simge-karo ${sinif}` : "vt-simge-karo"}><Ikon ad={ad} /></span>;
}

/** Düğme ve bağlantı oku (yazı rengini alır). */
export function Ok() {
  return (
    <svg className="vt-ok" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="M2.5 8h11M9.5 4l4 4-4 4" />
    </svg>
  );
}

/** Liste onay imi. */
export function Onay() {
  return (
    <svg className="vt-onay__im" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d="m2.5 8.5 3.5 3.5 7.5-8" />
    </svg>
  );
}
