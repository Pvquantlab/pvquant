/** P6 6.9 — DSG uzlaştırma belgesi: yükleme, önizleme, onay, sürümler ve belge ile hesap kıyası. Belgedeki tutar, sistemde hesaplanan tutar ve sözleşmeyle
 *  dağıtılan tutar ayrı tutulur. Kaynak türü kullanıcı beyanıdır; belge resmî olarak doğrulanmış sayılmaz. Grup toplamından üye payı üretilmez. */
import { useState } from "react";
import { p6, type BelgeOnizleme } from "../../../../api/p6";
import { ayKodu, oncekiAy, tlYaz, yazabilirMi, kiyasOzeti, type BelgeKiyasi, YON_AD, type BelgeAyrintisi } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Notlar, Yuzey } from "../ortak";
import { Alan, DosyaSec, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import type { P6Ortak } from "./P6Alani";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

const KAYNAKLAR: [string, string][] = [["epys_disa_aktarim", "Kurum sisteminden dışa aktarım (beyan)"], ["kurum_bildirimi", "Kurum bildirimi (beyan)"], ["elle_hazirlanan", "Elle hazırlanan tablo"], ["diger", "Diğer"]];

export function Belge({ portfoyId, rol, bugun }: P6Ortak) {
  const [donem, setDonem] = useState(() => oncekiAy(bugun)); const [dosya, setDosya] = useState<File | null>(null); const [kaynak, setKaynak] = useState("diger");
  const [on, setOn] = useState<BelgeOnizleme | null>(null); const [bilinmeyen, setBilinmeyen] = useState(false); const [kiyas, setKiyas] = useState<BelgeKiyasi | null>(null);
  const [liste, listeYenile] = useP6(() => p6.belgeler(portfoyId, donem), [portfoyId, donem]);
  const is = useIslem(); const yazar = yazabilirMi(rol);
  const sec = (d: File | null) => { setDosya(d); setOn(null); setBilinmeyen(false); is.temizle(); };
  const onizle = () => dosya && is.calistir(async () => { const o = await p6.belgeOnizle(portfoyId, dosya, donem, kaynak); setOn(o); return "Önizleme hazır; belge henüz kaydedilmedi."; });
  const onayla = () => dosya && on && is.calistir(async () => { const r = await p6.belgeOnayla(portfoyId, dosya, donem, kaynak, on.kapsam_ozeti, bilinmeyen); setOn(null); setDosya(null); listeYenile();
    return r.tekrar ? "Bu dosya daha önce yüklenmiş; yeni sürüm açılmadı." : `Belge sürüm ${r.surum} olarak kaydedildi; önceki sürümler silinmez.`; });
  const [ayrinti, setAyrinti] = useState<BelgeAyrintisi | null>(null);
  const ayrintiAc = (id: string) => is.calistir(async () => { setAyrinti(await p6.belgeAyrinti(portfoyId, id)); return "Belge ayrıntısı hazır."; });
  const kiyasla = (id: string) => is.calistir(async () => { setKiyas(await p6.belgeKiyas(portfoyId, id)); return "Kıyas hazır."; });
  const onayGerek = on ? on.onay_gerekli.includes("bilinmeyen_kalem") : false;
  const ko = kiyas ? kiyasOzeti(kiyas) : null;
  return (<>
    <Bolum baslik="Uzlaştırma belgesi" alt="Belgedeki tutarı sistemde hesaplananla karşılaştırın" id="p6-belge"
      sag={<Alan etiket="Fatura dönemi" id="p6-belge-donem"><input id="p6-belge-donem" className="girdi kucuk" type="month" value={donem} onChange={(e) => { if (ayKodu(e.target.value)) { setDonem(e.target.value); setOn(null); setKiyas(null); } }} /></Alan>}>
      <KayitSeridi kayit={is.kayit} />
      {yazar && <Yuzey><Hucre>
        <div className="form-izgara"><DosyaSec id="p6-belge-dosya" etiket="Belge (CSV ya da XLSX)" kabul=".csv,.xlsx" onSec={sec} dosya={dosya} />
          <Alan etiket="Kaynak türü" id="p6-belge-kaynak"><Secici id="p6-belge-kaynak" className="girdi" value={kaynak} onChange={(e) => { setKaynak(e.target.value); setOn(null); }}>{KAYNAKLAR.map(([k, a]) => <option key={k} value={k}>{a}</option>)}</Secici></Alan>
          <button type="button" className="dugme" disabled={!dosya || is.mesgul} onClick={onizle}>Önizle</button></div>
        {on && <>
          <div className="pf-ic-bas"><h3>Önizleme</h3><span className="pf-alt"><Hap sinif={on.durum === "gecerli" ? "hesaplanan" : "eksik"}>{on.durum === "gecerli" ? "Kaydedilebilir" : "Hatalı"}</Hap> <Hap sinif="beyan">{on.etiket}</Hap></span></div>
          {on.hatalar.length > 0 && <ul className="not-listesi">{on.hatalar.map((h, i) => <li key={`${h.kod}-${i}`}>{h.satir ? `Satır ${h.satir}: ` : ""}{h.metin}</li>)}</ul>}
          <dl className="pf-kunye"><dt>Grup</dt><dd>{on.icerik.grup}</dd><dt>Grup dengesizlik tutarı</dt><dd>{tlYaz(on.icerik.toplamlar.grup_edt_tl)} TL</dd>
            <dt>Bütün kalemlerin neti</dt><dd>{tlYaz(on.icerik.toplamlar.tum_kalemler_net_tl)} TL</dd><dt>Tanınmayan kalemler</dt><dd>{on.icerik.bilinmeyen_kalemler.length ? `${on.icerik.bilinmeyen_kalemler.join(", ")} (${tlYaz(on.icerik.toplamlar.bilinmeyen_tl)} TL)` : "yok"}</dd>
            <dt>Üye kırılımı</dt><dd>{on.icerik.uye_kirilimi ? "var" : "yok; grup toplamından üye payı üretilmez"}</dd></dl>
          {onayGerek && <label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}><input type="checkbox" checked={bilinmeyen} onChange={(e) => setBilinmeyen(e.target.checked)} /> Tanınmayan kalemler saklansın; kıyasa katılmayacaklarını biliyorum</label>}
          <Notlar notlar={[on.kaynak_notu, on.sablon_notu]} />
          <button type="button" className="dugme" disabled={on.durum !== "gecerli" || (onayGerek && !bilinmeyen) || is.mesgul} onClick={onayla}>Onayla ve kaydet</button>
        </>}
      </Hucre></Yuzey>}
      <Kap yuk={liste} ad="Yüklenen belgeler">{(l) => l.belgeler.length === 0
        ? <Yuzey><Bos baslik="Bu dönem için yüklenmiş belge yok" rol="status"><p>{yazar ? "Belgeyi yükleyip önizledikten sonra onaylayın." : "Belge yükleme düzenleyici ve yönetici rollerine açıktır."}</p></Bos></Yuzey>
        : <Yuzey><Hucre><div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Belge</th><th style={{ textAlign: "left" }}>Tür ve kaynak</th><th>Sürüm</th><th>Grup tutarı (TL)</th><th style={{ textAlign: "left" }}>Kıyas</th></tr></thead>
          <tbody>{l.belgeler.map((b) => <tr key={b.belge_id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{b.dosya_adi ?? "adsız belge"}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{b.belge_turu_adi}<span className="hucre-alt">{b.kaynak_adi}</span></td>
            <td>{b.surum}</td><td>{tlYaz(b.toplamlar.grup_edt_tl)}</td><td style={{ textAlign: "left" }}><button type="button" className="dugme" disabled={is.mesgul} onClick={() => kiyasla(b.belge_id)}>Hesapla karşılaştır</button> <button type="button" className="dugme" disabled={is.mesgul} onClick={() => ayrintiAc(b.belge_id)}>Ayrıntı</button></td></tr>)}</tbody></table></div></Hucre></Yuzey>}</Kap>
    </Bolum>
    {kiyas && <Bolum baslik="Belge ile hesap kıyası" alt="Fark = belgedeki tutar eksi sistemde hesaplanan tutar" id="p6-belge-kiyas">
      <Yuzey><Hucre>
        {ko && ko.tur === "kiyaslanamaz" ? <Bos baslik="Kıyaslanamıyor; fark üretilmedi" rol="status">
            <p>Yüklenen belgedeki grup tutarı {ko.belgedeki} TL. Sistemdeki hesapla karşılaştırılamadı:</p>
            <ul className="not-listesi">{ko.nedenler.map((n, i) => <li key={`${i}-${n}`}>{n}</li>)}</ul></Bos>
        : ko && <>
          {ko.onHesap && <p className="pf-serit" role="note"><span className="pf-serit-ad">{ko.onHesap}</span><span>Hesaplanan tutar ön hesaptır; fark kesin sayılmaz.</span></p>}
          <dl className="pf-kunye"><dt>{kiyas.belgedeki?.etiket ?? "Yüklenen belgedeki tutar"}</dt><dd>{ko.belgedeki} TL</dd><dt>{kiyas.hesaplanan?.etiket ?? "Sistemde hesaplanan tutar"}</dt><dd>{ko.hesaplanan} TL</dd>
            <dt>Fark (belge eksi hesap)</dt><dd>{ko.fark} TL{ko.yon ? `; ${ko.yon}` : ""}</dd></dl></>}
        {ko && ko.tur === "kiyaslandi" && kiyas.uye_kiyasi && kiyas.uye_kiyasi.length > 0 && <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Üye</th><th>Belgedeki net (TL)</th><th>Hesaplanan net (TL)</th><th>Fark (TL)</th></tr></thead>
          <tbody>{kiyas.uye_kiyasi.map((u) => <tr key={u.uye_kodu}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{u.uye_adi ?? u.uye_kodu}</td><td>{tlYaz(u.belgedeki_net_tl)}</td><td>{tlYaz(u.hesaplanan_net_tl)}</td><td>{tlYaz(u.belge_eksi_hesap_tl)}</td></tr>)}</tbody></table></div>}
        <Notlar notlar={ko ? ko.notlar : []} />
      </Hucre></Yuzey>
    </Bolum>}
    {ayrinti && <Bolum baslik="Belge ayrıntısı" alt={ayrinti.dosya_adi ?? "adsız belge"} id="p6-belge-ayrinti">
      <Yuzey><Hucre>
        <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Satır</th><th style={{ textAlign: "left" }}>Kalem (dosyadaki adıyla)</th><th style={{ textAlign: "left" }}>Yön</th><th>Tutar (TL)</th><th style={{ textAlign: "left" }}>Üye</th><th style={{ textAlign: "left" }}>Durum</th></tr></thead>
          <tbody>{ayrinti.satirlar.map((x) => <tr key={x.no}><td style={{ textAlign: "left" }}>{x.no}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.kalem_ham}</td><td style={{ textAlign: "left" }}>{YON_AD[x.yon] ?? "—"}</td><td>{tlYaz(x.tutar)}</td>
            <td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.uye_adi ?? x.uye_kodu ?? "—"}</td><td style={{ textAlign: "left" }}>{x.bilinen ? "tanındı" : "tanınmadı; kıyasa katılmaz"}</td></tr>)}</tbody></table></div>
        {ayrinti.inceleme_listesi.length > 0 && <><div className="pf-ic-bas"><h3>İnceleme listesi</h3><span className="pf-alt">Saklanan ama hesaba katılmayan satırlar</span></div>
          <ul className="not-listesi">{ayrinti.inceleme_listesi.map((x) => <li key={`${x.no}-${x.kalem_ham}`}>Satır {x.no}: {x.kalem_ham}, {tlYaz(x.tutar)} TL ({YON_AD[x.yon] ?? "yön yok"}); {x.neden}</li>)}</ul></>}
        {!ayrinti.uye_kirilimi && <p className="pf-not">Belge üye kırılımı içermiyor; grup toplamından üye payı üretilmez.</p>}
      </Hucre></Yuzey>
    </Bolum>}
  </>);
}
