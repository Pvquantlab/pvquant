/** Aralık çizgisi: finansal senaryo aralığı (temkinli p10 … iyimser p90), ortanca çentiği, beklenen nokta. Maliyet jetonu; üretim bandıyla karıştırılmaz.
 *  YH-002: çizim kabın gerçek piksel genişliğinde (en çok 720 px); uç etiketleri kenara yaslanır, üst üste binecekse ikincisi alt satıra iner. */
import { useRef } from "react";
import { tlTam } from "../../../../lib/finansMetin";
import { useKapGenisligi } from "../../portfoy/grafik/ortak";
import { FEM_GRAFIK_ENB, aralikEtiketleri, cizimGenisligi, kenaraYasla, metinGenisligi, type Capa } from "./yerlesim";

export function AralikCizgisi({ p10, p50, p90, beklenen, id }: { p10: number | null; p50: number | null; p90: number | null; beklenen: number | null; id: string }) {
  const kap = useRef<HTMLElement>(null);
  const W = cizimGenisligi(useKapGenisligi(kap, 600), FEM_GRAFIK_ENB);
  const vals = [p10, p50, p90, beklenen].filter((v): v is number => v != null && Number.isFinite(v));
  if (vals.length < 2) return <figure ref={kap} className="fem-aralik"><p className="fem-bos-not">Aralık çizilmedi: senaryo kantilleri yok.</p></figure>;
  const enk = Math.min(0, ...vals), enb = Math.max(0, ...vals); const span = Math.max(1, enb - enk);
  const SOL = 12, GEN = W - 24; const x = (v: number) => SOL + ((v - enk) / span) * GEN;
  const uc = (v: number | null, ad: string) => { if (v == null) return null; const metin = `${ad} ${tlTam(v)}`; return { x: x(v), metin, genislik: metinGenisligi(metin) }; };
  const temkinli = uc(p10, "temkinli"), iyimser = uc(p90, "iyimser");
  const etiketler: { metin: string; x: number; capa: Capa; satir: number }[] = [];
  if (temkinli && iyimser) { const d = aralikEtiketleri(temkinli, iyimser, 0, W); etiketler.push({ metin: temkinli.metin, ...d.a }, { metin: iyimser.metin, ...d.b }); }
  else for (const u of [temkinli, iyimser]) if (u) etiketler.push({ metin: u.metin, ...kenaraYasla(u.x, u.genislik, 0, W), satir: 0 });
  const H = 48 + Math.max(0, ...etiketler.map((e) => e.satir)) * 15;   // etiket taban çizgisi 42: harf kuyruğu çizim alanının içinde kalır
  return (
    <figure ref={kap} className="fem-aralik" aria-label="Beklenen maliyet aralığı">
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`} className="fem-svg">
        <title id={`${id}-bas`}>Yarın beklenen maliyet: senaryo aralığı ve beklenen değer</title>
        <line x1={SOL} x2={W - 12} y1={18} y2={18} className="fem-eksen" />
        {p10 != null && p90 != null && <rect x={Math.min(x(p10), x(p90))} y={10} width={Math.max(2, Math.abs(x(p90) - x(p10)))} height={16} rx={3} className="fem-aralik-bant" />}
        {p50 != null && <line x1={x(p50)} x2={x(p50)} y1={6} y2={30} className="fem-aralik-ortanca" />}
        {beklenen != null && <circle cx={x(beklenen)} cy={18} r={5} className="fem-aralik-nokta" />}
        <line x1={x(0)} x2={x(0)} y1={8} y2={28} className="fem-eksen sifir" />
        {etiketler.map((e) => <text key={e.metin} x={e.x} y={42 + e.satir * 15} textAnchor={e.capa} className="fem-svg-etiket">{e.metin}</text>)}
      </svg>
      <figcaption className="fem-svg-aciklama">Bant: senaryoların %10–%90 aralığı (TL); çentik ortanca; nokta beklenen (ortalama) değer. Eksi tutar santralin ödediğidir. Üretim tahmin aralığı değildir.</figcaption>
      <div className="gorsel-gizli"><table id={`${id}-tablo`}><caption>Aralık verisi</caption><tbody><tr><th scope="row">Temkinli (%10)</th><td>{tlTam(p10)} TL</td></tr><tr><th scope="row">Ortanca</th><td>{tlTam(p50)} TL</td></tr><tr><th scope="row">İyimser (%90)</th><td>{tlTam(p90)} TL</td></tr><tr><th scope="row">Beklenen</th><td>{tlTam(beklenen)} TL</td></tr></tbody></table></div>
    </figure>);
}
