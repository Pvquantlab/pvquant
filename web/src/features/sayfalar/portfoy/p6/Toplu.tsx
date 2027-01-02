/** P6 6.5 — toplu santral ve üyelik yükleme: şablon, dosya, önizleme, satır hataları, onay ve geçmiş. Önizleme yazmaz; hatalı satır varken hiçbir kayıt oluşmaz.
 *  Onay, önizlemedeki kapsam özetiyle gider: dosya ya da veri değiştiyse sunucu yeni önizleme ister. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { anYaz, TOPLU_YENI, topluEslesmeyenler, topluOzeti, topluSecimGovdesi, yazabilirMi, type TopluOnizleme } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Yuzey } from "../ortak";
import { DosyaSec, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import type { P6Ortak } from "./P6Alani";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

export function Toplu({ portfoyId, rol }: P6Ortak) {
  const [dosya, setDosya] = useState<File | null>(null); const [on, setOn] = useState<TopluOnizleme | null>(null);
  const [gecmis, gecmisYenile] = useP6(() => p6.topluGecmis(portfoyId), [portfoyId]);
  const is = useIslem(); const yazar = yazabilirMi(rol);
  const [secim, setSecim] = useState<Record<string, string>>({});
  const sec = (d: File | null) => { setDosya(d); setOn(null); setSecim({}); is.temizle(); };
  const onizle = () => dosya && is.calistir(async () => { const o = await p6.topluOnizle(portfoyId, dosya, topluSecimGovdesi(secim)); setOn(o); return "Önizleme hazır; hiçbir kayıt yazılmadı."; });
  const duzeltme = () => dosya && is.calistir(async () => { await p6.topluDuzeltme(portfoyId, dosya, topluSecimGovdesi(secim)); return "Düzeltme dosyası indirildi; her satırın yanında düzeltilmesi gereken yazar."; });
  const onayla = () => dosya && on && is.calistir(async () => { const r = await p6.topluOnayla(portfoyId, dosya, on.kapsam_ozeti, topluSecimGovdesi(secim)); setOn(null); setDosya(null); setSecim({}); gecmisYenile(); return `${r.yazildi} üyelik yazıldı. Kayıtlar onay bekliyor; farklı bir yönetici onaylayana kadar hesapta beyan sayılır.`; });
  const sablon = () => is.calistir(async () => { await p6.topluSablon(portfoyId); return "Şablon indirildi."; });
  const o = on ? topluOzeti(on) : null; const eslesmeyen = on ? [...new Set([...topluEslesmeyenler(on), ...Object.keys(secim)])] : [];
  return (<>
    <Bolum baslik="Toplu yükleme" alt="Santral ve üyelikleri tek dosyadan ekleyin; kodlar metindir, baştaki sıfır korunur" id="p6-toplu"
      sag={<button type="button" className="dugme" disabled={is.mesgul} onClick={sablon}>Şablonu indir</button>}>
      <KayitSeridi kayit={is.kayit} />
      {!yazar ? <Yuzey><Bos baslik="Yükleme rolünüze açık değil" rol="status"><p>Dosya yükleme düzenleyici ve yönetici rollerine açıktır. Geçmiş yüklemeleri aşağıda görebilirsiniz.</p></Bos></Yuzey>
      : <Yuzey><Hucre>
        <div className="form-izgara"><DosyaSec id="p6-toplu-dosya" etiket="Dosya (CSV ya da XLSX)" kabul=".csv,.xlsx" onSec={sec} dosya={dosya} />
          <button type="button" className="dugme" disabled={!dosya || is.mesgul} onClick={onizle}>Önizle</button></div>
        {o && on && <>
          <div className="pf-ic-bas"><h3>Önizleme</h3><span className="pf-alt"><Hap sinif={o.tur === "hazir" ? "hesaplanan" : "eksik"}>{o.tur === "hazir" ? "Yazılmaya hazır" : o.tur === "hatali" ? "Hatalı satır var" : o.tur === "bos" ? "Boş dosya" : "İşlenemez"}</Hap></span></div>
          <p className="pf-not">{o.cumle}</p>
          <dl className="pf-kunye"><dt>Satır</dt><dd>{on.ozet.satir}</dd><dt>Geçerli</dt><dd>{on.ozet.gecerli}</dd><dt>Hatalı</dt><dd>{on.ozet.hatali}</dd><dt>Yeni santral</dt><dd>{on.ozet.yeni_santral}</dd></dl>
          {o.hatalar.length > 0 && <div className="grafik-kaydir"><table className="veri pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Satır</th><th style={{ textAlign: "left" }}>Düzeltilmesi gereken</th></tr></thead>
            <tbody>{o.hatalar.map((h, i) => <tr key={`${h.no}-${i}`}><td style={{ textAlign: "left" }}>{h.no}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{h.metin}</td></tr>)}</tbody></table></div>}
          {eslesmeyen.length > 0 && <>
            <div className="pf-ic-bas"><h3>Kayda bağlanamayan santral kodları</h3><span className="pf-alt">Ad ile birleştirme yapılmaz; her kod için seçimi siz yaparsınız</span></div>
            <div className="form-izgara">{eslesmeyen.map((kod) => <label key={kod} className="girdi-etiket" htmlFor={`p6-toplu-es-${kod}`}><span>Dosyadaki kod: {kod}</span>
              <Secici id={`p6-toplu-es-${kod}`} className="girdi" value={secim[kod] ?? ""} onChange={(e) => setSecim({ ...secim, [kod]: e.target.value })}>
                <option value="">seçilmedi (satır hatalı kalır)</option><option value={TOPLU_YENI}>Yeni santral kaydı aç</option>
                {(on.santraller ?? []).map((x) => <option key={x.id} value={x.id}>{x.ad}{x.uevcb ? `, üretim birimi kodu ${x.uevcb}` : ""}</option>)}</Secici></label>)}
              <button type="button" className="dugme" disabled={!dosya || is.mesgul} onClick={onizle}>Seçimlerle yeniden önizle</button></div>
            <p className="pf-not">Yeni santral kaydı için dosyada o satırın enlem, boylam, santral adı ve kurulu güç (kWp, DC) sütunları dolu olmalıdır.</p>
          </>}
          {on.ozet.hatali > 0 && <button type="button" className="dugme" disabled={!dosya || is.mesgul} onClick={duzeltme}>Düzeltme dosyasını indir</button>}
          {on.taninmayan_sutunlar.length > 0 && <p className="pf-not">Tanınmayan sütunlar yok sayılmadı, yalnız işlenmedi: {on.taninmayan_sutunlar.join(", ")}.</p>}
          <button type="button" className="dugme" disabled={!o.onaylanabilir || is.mesgul} onClick={onayla}>Onayla ve yaz</button>
        </>}
      </Hucre></Yuzey>}
    </Bolum>
    <Bolum baslik="Yükleme geçmişi" id="p6-toplu-gecmis">
      <Kap yuk={gecmis} ad="Yükleme geçmişi">{(g) => g.gecmis.length === 0
        ? <Yuzey><Bos baslik="Henüz yükleme yok" rol="status"><p>{g.not}</p></Bos></Yuzey>
        : <Yuzey><Hucre><div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Dosya</th><th style={{ textAlign: "left" }}>Onay zamanı</th><th>Satır</th><th>Yazılan üyelik</th></tr></thead>
          <tbody>{g.gecmis.map((x) => <tr key={x.id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.dosya_adi ?? "adsız dosya"}</td><td style={{ textAlign: "left" }}>{anYaz(x.onay_zamani)}</td><td>{x.satir}</td><td>{x.yazilan_uyelik}</td></tr>)}</tbody></table></div>
          <p className="pf-not">Sınırlar: en çok {g.sinirlar.dosya_mb} MB, {g.sinirlar.satir} satır.</p></Hucre></Yuzey>}</Kap>
    </Bolum>
  </>);
}
