/** 24 px çizgi ikon seti — artık yalnız menü oku (asagi); karne kilidi MKT01'de (24.12.2026) kalktı;
 *  ürün ikonları Rozet sistemine taşındı (inceleme bulgusu 12). Stroke ayarı .vt-ik sınıfında. */
const CIZIMLER = {
  asagi: <path d="M6 9.5l6 6 6-6" />,
} as const;

export type IkonAdi = keyof typeof CIZIMLER;

export function MenuIkon({ ad }: { ad: IkonAdi }) {
  return (
    <svg className="vt-ik" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {CIZIMLER[ad]}
    </svg>
  );
}
