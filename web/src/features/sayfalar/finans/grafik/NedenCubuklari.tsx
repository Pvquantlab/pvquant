/** Neden çubukları: kayıp sınıfları kayıp_kwh azalan; saat 0 gizli; ortak ölçek; TL yalnız API verirse. Tek mürekkep ailesi (renk veri rengi değil). */
import type { FinansDusukluk } from "../../../../api/types";
import { sayiTr } from "../../parcalar";
import { tlTam } from "../../../../lib/finansMetin";

export function NedenCubuklari({ siniflar }: { siniflar: FinansDusukluk["siniflar"] }) {
  const liste = siniflar.filter((s) => s.saat > 0).sort((a, b) => (b.kayip_kwh ?? 0) - (a.kayip_kwh ?? 0));
  const enb = Math.max(1, ...liste.map((s) => s.kayip_kwh ?? 0));
  if (liste.length === 0) return <p className="fem-bos-not">Saatli neden sınıfı yok.</p>;
  return (
    <ol className="fem-neden" aria-label="Kayıp sınıfları">
      {liste.map((s) => (
        <li key={s.kod} className="fem-neden-satir">
          <span className="fem-neden-ad">{s.ad}<small>{sayiTr(s.saat)} saat</small></span>
          <span className="fem-neden-cubuk" aria-hidden="true"><i style={{ width: `${Math.max(1, 100 * (s.kayip_kwh ?? 0) / enb)}%` }} /></span>
          <span className="fem-neden-deger">{s.kayip_kwh == null ? "—" : `${sayiTr(s.kayip_kwh / 1000, 1)} MWh`}<small>{s.kayip_tl == null ? "TL hesaplanmadı" : `${tlTam(s.kayip_tl)} TL`}</small></span>
        </li>))}
    </ol>);
}
