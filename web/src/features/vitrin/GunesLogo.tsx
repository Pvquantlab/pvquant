const ISINLAR = [0, 45, 90, 135, 180, 225, 270, 315];

/** Marka işareti — çizgili güneş (panel giriş ekranındaki amblemin aynısı; kullanıcı kararı 03.10.2026: «amblem olduğu gibi
 *  kalsın»). 29.12.2026: işaret sıcak güneş karosunun içinde beyaz çizilir (zemin ve renk vitrin.css .vt-logo__isaret). */
export function GunesLogo() {
  return (
    <span className="vt-logo__isaret" aria-hidden="true">
      <svg width="18" height="18" viewBox="0 0 20 20" focusable="false">
        <circle cx="10" cy="10" r="3.6" fill="none" stroke="currentColor" strokeWidth="1.8" />
        {ISINLAR.map((a) => {
          const k = (a * Math.PI) / 180;
          return (
            <line key={a} x1={(10 + 5.8 * Math.cos(k)).toFixed(2)} y1={(10 + 5.8 * Math.sin(k)).toFixed(2)}
              x2={(10 + 7.8 * Math.cos(k)).toFixed(2)} y2={(10 + 7.8 * Math.sin(k)).toFixed(2)}
              stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          );
        })}
      </svg>
    </span>
  );
}
