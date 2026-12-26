/** P6 6.7 — portföy olaylarının dış adrese iletimi (yalnız yönetici). İleti yalnız olay kimliği, tür, zaman, portföy kimliği ve oturum gerektiren bağlantı taşır;
 *  güç, santral adı, üye, sözleşme ve tutar taşımaz. Gerçek gönderim ayarla kapalıysa kuyruk bekler ve ağa istek çıkmaz. */
import { useEffect, useState } from "react";
import { api } from "../../../../api/client";
import { p6 } from "../../../../api/p6";
import { anYaz } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Yuzey } from "../ortak";
import { Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import type { P6Ortak } from "./P6Alani";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

export function DisBildirim({ portfoyId }: P6Ortak) {
  const [yuk, yenile] = useP6(() => p6.webhook(portfoyId), [portfoyId]);
  const is = useIslem();
  const kapat = (id: string) => is.calistir(async () => { await p6.webhookKapat(portfoyId, id); yenile(); return "Abonelik kapatıldı; kuyruktaki iletiler gönderilmez."; });
  const [hedefler, setHedefler] = useState<{ id: string; url: string }[] | null>(null); const [f, setF] = useState<{ hedef: string; olaylar: string[] }>({ hedef: "", olaylar: [] });
  useEffect(() => { let acik = true; api.webhooklar().then((r) => { if (acik) setHedefler(r.webhooklar.map((w) => ({ id: w.id, url: w.url }))); }, () => { if (acik) setHedefler([]); }); return () => { acik = false; }; }, []);
  const abone = () => is.calistir(async () => { await p6.webhookAbone(portfoyId, f.hedef, f.olaylar); setF({ hedef: "", olaylar: [] }); yenile(); return "Abonelik kuruldu. Yalnız seçilen portföy olayları bu adrese iletilir."; });
  const teslim = () => is.calistir(async () => { await p6.webhookTeslim(portfoyId); yenile(); return "Kuyruk işlendi. Her teslimde abonelik ve dayanak izinler yeniden denetlenir."; });
  return (
    <Bolum baslik="Dış bildirim" alt="Portföy olaylarını kendi sisteminize iletin" id="p6-dis-bildirim" sag={<button type="button" className="dugme" disabled={is.mesgul} onClick={teslim}>Kuyruğu işle</button>}>
      <KayitSeridi kayit={is.kayit} />
      <Kap yuk={yuk} ad="Dış bildirim">{(w) => <>
        {!w.tasiyici_acik && <p className="pf-serit" role="note"><span className="pf-serit-ad">Gönderim kapalı</span><span>Bu kurulumda dış adrese gerçek gönderim kapalı; olaylar kuyrukta bekler ve ağa istek çıkmaz.</span></p>}
        <Yuzey izgara>
          <Hucre span={7}>
            <div className="pf-ic-bas"><h3>Abonelikler</h3><span className="pf-alt">Yalnız bu portföy için açıkça kurulan abonelikler</span></div>
            {w.abonelikler.length === 0 ? <Bos baslik="Bu portföy için abonelik yok" rol="status"><p>Santral ya da genel abonelikler portföy olaylarını kendiliğinden almaz. Hedef adresi Ayarlar bölümünde tanımlayıp aşağıdan bu portföye açıkça bağlayın.</p></Bos>
            : <div className="grafik-kaydir"><table className="veri pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Hedef</th><th style={{ textAlign: "left" }}>Olaylar</th><th style={{ textAlign: "left" }}>Durum</th><th style={{ textAlign: "left" }}>İşlem</th></tr></thead>
              <tbody>{w.abonelikler.map((a) => <tr key={a.id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{a.url}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{a.olaylar.map((o) => w.olaylar.find((x) => x.kod === o)?.ad ?? o).join(", ")}</td>
                <td style={{ textAlign: "left" }}><Hap sinif={a.aktif && a.hedef_aktif ? "hesaplanan" : "eksik"}>{a.aktif ? (a.hedef_aktif ? "Açık" : "Hedef kapalı") : "Kapalı"}</Hap></td>
                <td style={{ textAlign: "left" }}>{a.aktif ? <button type="button" className="dugme dugme-tehlike" disabled={is.mesgul} onClick={() => kapat(a.id)}>Kapat</button> : <span className="pf-alt">yok</span>}</td></tr>)}</tbody></table></div>}
            <div className="pf-ic-bas"><h3>Abonelik kur</h3><span className="pf-alt">Tanımlı bir hedef adresi bu portföyün olaylarına bağlar</span></div>
            {hedefler === null ? <p className="pf-not" aria-busy="true">Hedef adresler hazırlanıyor.</p> : hedefler.length === 0 ? <p className="pf-not">Tanımlı hedef adres yok. Önce Ayarlar bölümünde bir hedef adres tanımlayın; sonra buradan portföye bağlayın.</p>
            : <div className="form-izgara">
              <label className="girdi-etiket" htmlFor="p6-abone-hedef"><span>Hedef adres</span><Secici id="p6-abone-hedef" className="girdi" value={f.hedef} onChange={(e) => setF({ ...f, hedef: e.target.value })}><option value="">seçiniz</option>{hedefler.map((h) => <option key={h.id} value={h.id}>{h.url}</option>)}</Secici></label>
              <div className="onay-grubu">{w.olaylar.map((o) => <label key={o.kod} className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <input type="checkbox" checked={f.olaylar.includes(o.kod)} onChange={(e) => setF({ ...f, olaylar: e.target.checked ? [...f.olaylar, o.kod] : f.olaylar.filter((x) => x !== o.kod) })} /> {o.ad}</label>)}</div>
              <button type="button" className="dugme" disabled={!f.hedef || f.olaylar.length === 0 || is.mesgul} onClick={abone}>Abone et</button></div>}
          </Hucre>
          <Hucre span={5}>
            <div className="pf-ic-bas"><h3>İletinin içeriği</h3></div>
            <dl className="pf-kunye">{Object.keys(w.govde_ornegi).map((k) => <span key={k} style={{ display: "contents" }}><dt><code className="kod">{k}</code></dt><dd>{k === "baglanti" ? "oturum gerektiren bağlantı" : k === "tur" ? "olay türü" : k === "zaman" ? "olay zamanı" : k === "surum" ? "içerik sürümü" : "kimlik"}</dd></span>)}</dl>
            <p className="pf-not">{w.not}</p>
            <p className="pf-not">En çok {w.azami_deneme} deneme; bekleme {w.bekleme_dk.join(", ")} dakika.</p>
          </Hucre>
        </Yuzey>
        {w.teslimler.length > 0 && <Yuzey><Hucre><div className="pf-ic-bas"><h3>Son teslimler</h3></div>
          <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Olay</th><th style={{ textAlign: "left" }}>Durum</th><th>Deneme</th><th style={{ textAlign: "left" }}>Son deneme</th></tr></thead>
            <tbody>{w.teslimler.map((t) => <tr key={t.id}><td style={{ textAlign: "left" }}>{w.olaylar.find((x) => x.kod === t.olay)?.ad ?? t.olay}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{t.durum}{t.neden ? `: ${t.neden}` : ""}</td><td>{t.deneme}</td><td style={{ textAlign: "left" }}>{anYaz(t.son_deneme)}</td></tr>)}</tbody></table></div></Hucre></Yuzey>}
      </>}</Kap>
    </Bolum>);
}
