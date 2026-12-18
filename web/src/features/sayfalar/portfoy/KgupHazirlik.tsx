/** Faz 3 tur 2 P7 (04.12.2026) — «Yarının üretim programı, KGÜP» hazırlık kartı: eski Portföy sayfasından (Portfoy.tsx, kaldırıldı) Genel bakış'a taşındı.
 *  Kiracı geneli: /v1/portfoy santral listesi; yalnız program yükümlülüğü olan santraller «hazır/eksik» alır. «Tüm santrallerim» sanal portföyü sunucu tarafında sonra. */
import { useEffect, useState } from "react";
import { api, bellekten } from "../../../api/client";
import type { Portfoy } from "../../../api/types";
import { Meta } from "../../../lib/Meta";
import { Kart, sayiTr } from "../parcalar";

const tarih = (iso: string) => new Date(iso).toLocaleString("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export function KgupHazirlik() {
  const [p, setP] = useState<Portfoy | null | undefined>(() => bellekten.portfoy());   // bayat-önce
  useEffect(() => { let acik = true; setP(bellekten.portfoy()); api.portfoy().then((v) => { if (acik) setP(v); }, () => { if (acik) setP((e) => e ?? null); }); return () => { acik = false; }; }, []);
  if (!p || p.santraller.length === 0 || !p.santraller.some((r) => r.program)) return null;
  const t = p.toplam;
  return (
    <Kart baslik="Yarının üretim programı, KGÜP" alt="EPİAŞ bildirim süresi 14:00–15:30; program, 15:30 kesiminden önce verilmiş son tahminden üretilir"
      sag={<span className="cip">{t && t.program_yukumlu != null ? <Meta items={[`${sayiTr(t.program_hazir ?? 0)} / ${sayiTr(t.program_yukumlu)} tahmin hazır`, (t.program_bildirilen ?? 0) > 0 && `${sayiTr(t.program_bildirilen ?? 0)} bildirildi`, (t.program_segment_yok ?? 0) > 0 && `${sayiTr(t.program_segment_yok ?? 0)} santralde segment seçilmedi`]} /> : "—"}</span>}>
      <ul className="tanim-listesi program-listesi">
        {p.santraller.map((r) => {
          const pr = r.program; if (!pr) return null;
          const rozet = pr.yukumlu === null ? ["rozet-notr", "segment seçilmedi"] : pr.yukumlu === false ? ["rozet-notr", "program yükümlülüğü yok"]
            : pr.hazir === true ? ["rozet-ok", "tahmin hazır"] : pr.hazir === false ? ["rozet-uyari", "15:30 öncesi tahmin yok"] : ["rozet-notr", "kontrol edilemedi"];   // G2 Y-4 (21.11): «hazır» = kesim öncesi tahmin var
          return (
            <li key={r.id}><b>{r.ad}</b>
              <span>
                <span className={`rozet ${rozet[0]} rozet-kucuk`}>{rozet[1]}</span>
                {pr.bildirilen && <span className="rozet rozet-ok rozet-kucuk" style={{ marginLeft: 6 }} title="Panele yüklenen, TPYS'ye bildirildiği beyan edilen dosya; TPYS kabulü doğrulanmaz">müşteri beyanı</span>}
                <span className="soluk"><Meta items={[pr.hazir && pr.run_at && `tahmin ${tarih(pr.run_at)}`, pr.bildirilen && pr.bildirim_zamani && `dosya ${tarih(pr.bildirim_zamani)}`, pr.not && pr.yukumlu === true && pr.hazir !== false && pr.not, pr.yukumlu === false && r.segment && "dengesizliği tedarikçi/toplayıcı portföyü taşır",
                  pr.yukumlu && `bildirim süresi ${pr.teslim.durum === "pencere_acik" ? `açık, ${sayiTr(pr.teslim.dakika_kaldi)} dk kaldı` : pr.teslim.durum === "erken" ? "henüz açılmadı" : "kapandı"}`]} /></span>
              </span>
            </li>);
        })}
      </ul>
    </Kart>);
}
