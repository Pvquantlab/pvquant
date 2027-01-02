/** Iraksak çubuk: tablo hücresinde işaretli sapma/fark (artı mürekkep, eksi uyarı ailesi; sıfır çizgisi ortada). Değer yanındaki hücrede metin olduğundan SVG dekoratif (aria-hidden), sekme durağı değil. */
export function IraksakCubuk({ v, maks }: { v: number | null | undefined; maks: number }) {
  if (v == null || !Number.isFinite(v) || maks <= 0) return null;
  const W = 100, H = 12, o = W / 2, x = Math.min(o, (Math.abs(v) / maks) * o);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} aria-hidden="true" focusable="false" style={{ display: "block", marginLeft: "auto" }}>
      <line x1={o} x2={o} y1={0} y2={H} className="pf-iraksak-eksen" />
      <rect x={v < 0 ? o - x : o} y={2} width={Math.max(1, x)} height={H - 4} rx={2} className={v < 0 ? "pf-iraksak-eksi" : "pf-iraksak-arti"} />
    </svg>);
}
