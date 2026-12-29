/** Çizgi ikon ailesi (29.12.2026 Solargis katmanı): 24 birim tuval, 1,75 birim çizgi (CSS .vt-ikon), yuvarlak uç ve köşe.
 *  Renk currentColor'dan gelir (kartlarda vurgu turuncusu, hero karolarında beyaz). İkonlar süstür (aria-hidden): anlam her
 *  zaman yanındaki başlıkta yazılıdır. Satır içi stil yok. */
const CIZIM = {
  tahmin: <path d="M3 3v16a2 2 0 0 0 2 2h16M7 15c2 0 3-7 6-7s3 4 6 4" />,
  aralik: <path d="M3 3v16a2 2 0 0 0 2 2h16M7 13v4M11 7v7M15 4v7M19 9v6" />,
  program: <><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M8 2v4M16 2v4M3 10h18M7 17v-3h3.5v-2H14v3h3.5" /></>,
  uzlastirma: <path d="M12 3v18M5 21h14M5 7h14M5 7l-2.5 6a3 3 0 0 0 5 0L5 7ZM19 7l-2.5 6a3 3 0 0 0 5 0L19 7Z" />,
  rapor: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" /><path d="M14 2v6h6M8 18v-2M12 18v-6M16 18v-4" /></>,
  kalibrasyon: <><path d="M3 6h9M18 6h3M3 12h2M11 12h10M3 18h7M16 18h5" /><circle cx="15" cy="6" r="2.5" /><circle cx="8" cy="12" r="2.5" /><circle cx="13" cy="18" r="2.5" /></>,
  kayit: <><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" /><rect x="8" y="2" width="8" height="4" rx="1" /><path d="m8.5 14 2.5 2.5 4.5-4.5" /></>,
  kural: <><path d="M4 19.5V5a2 2 0 0 1 2-2h14v14H6.5A2.5 2.5 0 0 0 4 19.5Zm0 0A2.5 2.5 0 0 0 6.5 22H20v-5" /><path d="M9 8h7M9 12h5" /></>,
  alarm: <path d="M6 9a6 6 0 0 1 12 0c0 5.5 2 8 2 8H4s2-2.5 2-8M10 21h4" />,
  kurulum: <path d="M9 2v5M15 2v5M6 7h12v4a6 6 0 0 1-12 0V7ZM12 17v5" />,
  veri: <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4M12 15v2" /></>,
  disaAktar: <path d="M12 3v12M7 10l5 5 5-5M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />,
  seviye: <path d="M3 17 9 11l4 4 8-8M15 7h6v6" />,
  nobet: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3.5 2" /></>,
  finans: <path d="M4 21V10M10 21V4M16 21v-8M21 21H3M20 21v-5" />,
  lisansli: <><circle cx="7" cy="6" r="2.5" /><path d="M6 12h15l-3 9H3ZM4.5 16.5h15M13.5 12l-3 9" /></>,
  lisanssiz: <path d="M3 11 12 3l9 8M5 9.5V21h14V9.5M9 21v-6h6v6" />,
  gunes: <><circle cx="12" cy="12" r="4" /><path d="M12 2.5V5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3 7 7M17 17l1.7 1.7M5.3 18.7 7 17M17 7l1.7-1.7" /></>,
  asagi: <path d="m6 9.5 6 6 6-6" />,
} as const;

export type IkonAdi = keyof typeof CIZIM;

export function Ikon({ ad, sinif }: { ad: IkonAdi; sinif?: string }) {
  return (
    <svg className={sinif ? `vt-ikon ${sinif}` : "vt-ikon"} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {CIZIM[ad]}
    </svg>
  );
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
