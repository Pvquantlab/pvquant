/** Faz 2 UX (02.12.2026) — Portföy sonucu (aynı dönem): bayat-önce (bellekten.portfoyFinansalEtki), santral-saat kapsaması, rejim alt toplamları, santral satırları (tık → santral). Her zaman ön hesap. */
import { useEffect, useState } from "react";
import { api, bellekten, ornekKip } from "../../../api/client";
import type { FinansNitelik, PortfoyFinansalEtki } from "../../../api/types";
import { REJIM_AD, kapsamaOzeti } from "../../../lib/finansMercek";
import { tlIsaretli, tlTam } from "../../../lib/finansMetin";
import { yuzdeTr } from "../../../lib/bicim";
import { Kart, KpiIskeleti, SatirlarIskeleti, sayiTr } from "../parcalar";
import { Nitelik, Uyarilar, sol } from "./ortak";

export function PortfoySonucu({ kod, onSantral }: { kod: string; onSantral?: (id: string) => void }) {
  const [v, setV] = useState<PortfoyFinansalEtki | null | undefined>(() => bellekten.portfoyFinansalEtki(kod));
  useEffect(() => { let canli = true; setV(bellekten.portfoyFinansalEtki(kod)); api.portfoyFinansalEtki(kod).then((r) => { if (canli) setV(r); }, () => { if (canli) setV((e) => e ?? null); }); return () => { canli = false; }; }, [kod]);
  if (v === undefined) return <section className="bolum fem-yuzey" aria-busy="true"><div className="fem-izgara"><div className="fem-hucre s7"><KpiIskeleti etiket="Portföy toplamı" /></div><div className="fem-hucre s5"><KpiIskeleti etiket="Santral-saat kapsaması" /></div></div><SatirlarIskeleti satir={4} /><span className="gorsel-gizli" role="status">Portföy hesabı yükleniyor…</span></section>;
  if (v === null) return <div className="bos-durum"><div className="bos-bas">Portföy sonucu yok</div><p>{ornekKip ? "Örnek kipte portföy hesabı yok." : "Portföy finansal etkisi alınamadı ya da bu kiracıda santral yok."}</p></div>;
  const k = kapsamaOzeti(v);
  const sec = (id: string) => { if (onSantral) onSantral(id); else location.hash = `#finans/${id}`; };
  return (
    <div className="akis fem-akis">
      <p className="fem-serit bilgi"><span className="fem-serit-ad">Portföy</span><span>Portföy finansının tek evi Portföy sayfasıdır; dört alan (genel bakış, risk ve program, netleşme, üyelik) oradadır. <a href="#portfoyler">Portföy sonucunu Portföy sayfasında aç</a></span></p>{/* Faz 3 tur 2 P7 yönlendirme (03 §2.2) */}
      <Uyarilar uyarilar={v.uyarilar} plantId="" />
      <section className="bolum fem-yuzey">
        <div className="fem-izgara">
          <div className="fem-hucre s7">
            <div className="fem-kahraman">
              <span className="fem-etiket">Portföy toplamı, tahmini nakit sonucu</span>
              <p className="fem-deger">{v.toplam.tutar_tl == null ? <span className="fem-deger-yok">Hesaplanmadı</span> : <>{tlTam(v.toplam.tutar_tl)}<small> TL</small></>}</p>
              <div className="fem-kahraman-alt"><Nitelik n={v.toplam.nitelik} /> <span className="soluk">{sayiTr(v.toplam.toplanan_santral)} / {sayiTr(v.toplam.santral_sayisi)} santral toplandı; ön hesap, resmî bildirimle karşılaştırılmadı</span></div>
              <p className="fem-not">Santral toplamlarının toplamı; eksik nitelikli santral toplama girmez. Rejimler birbirine eklenmez, alt toplamlar ayrı.</p>
            </div>
          </div>
          <div className="fem-hucre s5">
            <div className="fem-etiket">Kapsam</div>
            <div className="fem-kapsama">
              <span>Santral-saat</span>
              <span className="fem-serit-cubuk" aria-hidden="true"><i style={{ width: `${k.pct ?? 0}%` }} /></span>
              <b>{k.var ? `${sayiTr(k.kapsam!)} / ${sayiTr(k.beklenen!)}` : "—"}</b>
              <span className="soluk">{k.var && k.pct != null ? `kapsama ${yuzdeTr(k.pct, 1)}` : "eski yanıtta alan yok"}{k.tamlik ? `; ${sayiTr(k.tamlik.tam_santral)} santral tam${k.tamlik.kismi_santral.length ? `, kısmi: ${k.tamlik.kismi_santral.join(", ")}` : ""}` : ""}</span>
            </div>
            <div className="fem-fark-satir"><span>Gerçekleşen üretim</span><b className="fem-buyuk">{v.toplam.gerceklesen_mwh == null ? "—" : `${sayiTr(v.toplam.gerceklesen_mwh, 1)} MWh`}</b><span className="soluk">{v.toplam.planlanan_mwh != null ? `planlanan ${sayiTr(v.toplam.planlanan_mwh, 1)} MWh` : "planlanan yok"}</span></div>
          </div>
        </div>
      </section>
      <section className="bolum">
        <div className="sira-2 fem-sira">
          <Kart baslik="Santraller" alt="Santral başına toplam ve kapsam; satır seçilince o santralın dönem sonucu açılır.">
            <div className="grafik-kaydir"><table className="veri sayisal dar"><thead><tr><th style={sol}>Santral</th><th style={sol}>Rejim</th><th>Kapsam (saat)</th><th>Toplam (TL)</th><th style={sol}>Nitelik</th></tr></thead>
              <tbody>{v.santraller.map((s) => <tr key={s.plant_id} className="satir-tikla" tabIndex={0} onClick={() => sec(s.plant_id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sec(s.plant_id); } }}>
                <td style={sol}>{s.ad ?? s.plant_id.slice(0, 8)}{s.hata ? <div className="hucre-alt soluk">{s.hata}</div> : null}</td><td style={sol}>{s.rejim ? REJIM_AD[s.rejim] ?? s.rejim : "—"}</td>
                <td className="mono">{s.kapsam_saat != null && s.beklenen_saat ? `${sayiTr(s.kapsam_saat)} / ${sayiTr(s.beklenen_saat)}` : "—"}</td><td className="mono">{s.toplam?.tutar_tl == null ? "Hesaplanmadı" : tlIsaretli(s.toplam.tutar_tl)}</td><td style={sol}>{s.toplam ? <Nitelik n={s.toplam.nitelik} kucuk /> : "—"}</td></tr>)}</tbody></table></div>
            <p className="fem-not">{v.kapsama_notu ?? v.not}</p>
          </Kart>
          <Kart baslik="Rejim alt toplamları" alt="Gelir tabanı rejimine göre; rejimler birbirine eklenmez, karşılaştırılamaz.">
            {k.rejimler.length === 0 ? <div className="bos-durum"><div className="bos-bas">Alt toplam yok</div><p>Toplama giren santral yok ya da eski yanıt.</p></div> : (
              <div className="grafik-kaydir"><table className="veri sayisal dar"><thead><tr><th style={sol}>Rejim</th><th>Santral</th><th>Toplam (TL)</th><th style={sol}>Nitelik</th></tr></thead>
                <tbody>{k.rejimler.map(([r, x]) => <tr key={r}><td style={sol}>{REJIM_AD[r] ?? r}</td><td className="mono">{sayiTr(x.santral)}</td><td className="mono">{tlIsaretli(x.tutar_tl)}</td><td style={sol}>{x.nitelik ? <Nitelik n={x.nitelik as FinansNitelik} kucuk /> : "—"}</td></tr>)}</tbody></table></div>)}
          </Kart>
        </div>
      </section>
    </div>);
}
