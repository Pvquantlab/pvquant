/** Üyelik zaman çizelgesi: ay ekseni, santral başına parçalar (doğrulandı dolu / belgeli açık dolu / beyan kesikli çerçeve / kapanmış soluk), başka portföydeki parça soluk + adlı, bugün çizgisi (uyarı ailesi). */
import { gunUzun } from "../../../../lib/portfoyMetin";
import { Lejant } from "../ortak";
import { VeriTablosu } from "./ortak";

export type ZamanParca = { bas: string; bit: string | null; sinif: "dogrulandi" | "belgeli" | "beyan" | "kapali"; etiket: string; diger?: string | null };
export type ZamanSatiri = { anahtar: string; ad: string; alt: string; aciklama: string; parcalar: ZamanParca[] };

export function UyelikZamani({ satirlar, bas, bit, bugun, id }: { satirlar: ZamanSatiri[]; bas: string; bit: string; bugun: string; id: string }) {
  const W = 760; const t0 = Date.parse(bas + "T00:00:00"), t1 = Date.parse(bit + "T00:00:00");
  const x = (iso: string) => Math.max(0, Math.min(W, ((Date.parse(iso.length === 10 ? iso + "T00:00:00" : iso) - t0) / (t1 - t0)) * W));
  const aylar: Date[] = []; for (const d = new Date(t0); d.getTime() <= t1; d.setMonth(d.getMonth() + 1)) aylar.push(new Date(d));
  const ayX = (d: Date) => ((d.getTime() - t0) / (t1 - t0)) * W;
  if (satirlar.length === 0) return <p className="pf-not">Bu portföyde üyelik kaydı yok.</p>;
  return (
    <figure className="pf-grafik" style={{ margin: 0 }}>
      <div className="pf-zaman-kaydir"><div className="pf-zaman" role="img" aria-labelledby={`${id}-bas`} aria-describedby={`${id}-tablo`}>
        <span id={`${id}-bas`} className="gorsel-gizli">Üyelik zaman çizelgesi, {gunUzun(bas)} – {gunUzun(bit)}</span>
        <div className="pf-zaman-satir"><span /><svg viewBox={`0 0 ${W} 36`} aria-hidden="true" className="pf-svg">
          {aylar.map((a) => <g key={a.toISOString()}>{a.getMonth() === 0 && <text x={ayX(a) + 3} y={12} className="pf-svg-etiket metin" style={{ fontSize: 12 }}>{a.getFullYear()}</text>}
            <text x={ayX(a) + 3} y={29} className="pf-svg-etiket" style={{ fontSize: 12 }}>{a.toLocaleDateString("tr-TR", { month: "short" })}</text><line x1={ayX(a)} x2={ayX(a)} y1={a.getMonth() === 0 ? 0 : 18} y2={36} className="pf-isi-cizgi" /></g>)}
        </svg></div>
        {satirlar.map((r) => (
          <div key={r.anahtar} className="pf-zaman-satir"><span className="pf-ad">{r.ad}<small>{r.alt}</small></span>
            <svg viewBox={`0 0 ${W} 22`} aria-hidden="true" className="pf-svg">
              {aylar.map((a) => <line key={a.toISOString()} x1={ayX(a)} x2={ayX(a)} y1={0} y2={22} className="pf-isi-cizgi" />)}
              {r.parcalar.map((p, i) => { const x0 = x(p.bas), x1 = p.bit ? x(p.bit) : W; return (
                p.diger ? <rect key={i} x={x0} y={19} width={Math.max(3, x1 - x0)} height={3} rx={1.5} className="pf-zaman-diger"><title>{p.etiket}</title></rect>   /* 06.12 K-6: başka portföydeki üyelik ince alt çizgi; ad satır başlığında */
                  : <rect key={i} x={x0} y={5} width={Math.max(3, x1 - x0)} height={12} rx={6} className={`pf-zaman-${p.sinif}`}><title>{p.etiket}</title></rect>); })}
              <line x1={x(bugun)} x2={x(bugun)} y1={0} y2={22} className="pf-zaman-bugun" />
            </svg></div>))}
      </div></div>
      <Lejant ogeler={[{ sinif: "plan", ad: "Doğrulandı" }, { sinif: "bant", ad: "Belgeli, ikinci yönetici onayı bekliyor" }, { sinif: "cerceve", ad: "Beyan" }, { sinif: "diger", ad: "Başka portföyde de üye" }, { sinif: "bugun", ad: "Bugün" }]} />
      <VeriTablosu id={`${id}-tablo`} baslik="Üyelik parçaları" kolonlar={["Santral", "Başlangıç", "Bitiş", "Durum", "Portföy"]}
        satirlar={satirlar.flatMap((r) => r.parcalar.map((p) => [r.ad, gunUzun(p.bas), p.bit ? gunUzun(p.bit) : "süresiz", p.etiket, p.diger ?? "bu portföy"]))} />
    </figure>);
}
