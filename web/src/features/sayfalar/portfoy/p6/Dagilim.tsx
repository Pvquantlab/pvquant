/** P6 6.4 — üye bazlı dağılım ve üye belgeleri. Toplu görünüm ve grup toplamı yalnız düzenleyici ve yöneticiye; üye kuruluş yalnız kendisine ayrılmış,
 *  yayımlanmış belgeyi görür. Belgeyi üreten yönetici yayımlayamaz; ikinci yönetici yayımlar. Belge fatura değildir. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { anYaz, ayKodu, BELGE_SINIF, oncekiAy, tlYaz, yazabilirMi, yoneticiMi } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Notlar, Yuzey } from "../ortak";
import { Alan, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import type { P6Ortak } from "./P6Alani";

export function Dagilim({ portfoyId, rol, bugun }: P6Ortak) {
  const [donem, setDonem] = useState(() => oncekiAy(bugun)); const yazar = yazabilirMi(rol); const yonetici = yoneticiMi(rol);
  // Toplu görünüm ucu yalnız düzenleyici ve yöneticiye açıktır: izleyicide istek hiç çıkmaz (sunucu 403 verirdi; bölüm zaten çizilmiyor).
  const [yuk, yenile] = useP6(() => (yazar ? p6.dagilim(portfoyId, donem) : new Promise<never>(() => {})), [portfoyId, donem, yazar]);
  const [benim] = useP6(() => p6.uyeBelgelerim(donem), [donem]);
  const is = useIslem();
  const uret = () => is.calistir(async () => { const r = await p6.uyeBelgesiUret(portfoyId, donem); yenile(); return `${r.uretilen.length} belge taslak olarak üretildi. Yayım için ikinci bir yöneticinin onayı gerekir.`; });
  const yayimla = (id: string) => is.calistir(async () => { await p6.uyeBelgesiYayimla(portfoyId, id); yenile(); return "Belge yayımlandı; üye kuruluş yalnız kendi belgesini görebilir."; });
  const indir = (id: string) => is.calistir(async () => { await p6.uyeBelgesiDosya(portfoyId, id, "pdf"); return "Belge indirildi."; });
  const [neden, setNeden] = useState("");
  const gecersiz = () => is.calistir(async () => { const r = await p6.uyeBelgesiGecersiz(portfoyId, donem, neden.trim()); setNeden(""); yenile();
    return `${r.gecersiz_kilinan.length} belge geçersiz kılındı. Yeni belge için yeniden üretim ve ikinci yöneticinin yayımı gerekir.`; });
  const toplu = () => is.calistir(async () => { await p6.uyeBelgeleriToplu(portfoyId, donem); return "Üyeye göre ayrılmış belgeler indirildi. Toplu görünüm dosyası üyelere gönderilmez."; });
  return (<>
    {yazar && <Bolum baslik="Üye dağılımı" alt="Grup tutarının üyelere dağılımı; yalnız yetkili toplu görünüm" id="p6-dagilim"
      sag={<Alan etiket="Dönem" id="p6-dagilim-donem"><input id="p6-dagilim-donem" className="girdi kucuk" type="month" value={donem} onChange={(e) => ayKodu(e.target.value) && setDonem(e.target.value)} /></Alan>}>
      <KayitSeridi kayit={is.kayit} />
      <Kap yuk={yuk} ad="Üye dağılımı">{({ dagilim: d, belgeler }) => <>
        {d.k1 && <p className="pf-serit" role="note"><span className="pf-serit-ad">{d.k1}</span><span>Bu dönemin dengesizlik tutarı kesin üye payı olarak kullanılmaz.</span></p>}
        {d.durum !== "ok" ? <Yuzey><Bos baslik="Dağılım hesaplanamadı" rol="status"><p>{d.neden ?? "Dağıtım anahtarı bu dönem için uygulanamadı; eşit paya geçilmedi."}</p></Bos></Yuzey>
        : <Yuzey><Hucre>
          <div className="pf-ic-bas"><h3>{d.yontem_adi ? `Dağıtım anahtarı: ${d.yontem_adi}` : "Dağılım"}</h3><span className="pf-alt"><Hap sinif={d.k1 || d.etiket.startsWith("Varsayımsal") ? "varsayim" : "dogrulandi"}>{d.etiket}</Hap></span></div>
          <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Üye</th><th>Grup payı</th><th>Bireysel dengesizlik</th><th>Üretim planından sapma bedeli</th><th>Ücret</th><th>Net (TL)</th></tr></thead>
            <tbody>{d.uyeler.map((u) => <tr key={u.plant_id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{u.ad}</td><td>{tlYaz(u.grup_payi_tl)}</td><td>{tlYaz(u.bireysel_edt_tl)}</td><td>{tlYaz(u.kupst_tl)}</td><td>{tlYaz(u.ucret_tl)}</td><td>{tlYaz(u.net_tl)}</td></tr>)}
              <tr><td style={{ textAlign: "left" }}><b style={{ fontWeight: 600 }}>Toplam</b></td><td>{tlYaz(d.toplamlar?.grup_paylari_toplami_tl)}</td><td>{tlYaz(d.toplamlar?.bireysel_edt_tl)}</td><td>{tlYaz(d.toplamlar?.kupst_tl)}</td><td>{tlYaz(d.toplamlar?.ucret_tl)}</td><td>{tlYaz(d.toplamlar?.uyeler_net_tl)}</td></tr></tbody></table></div>
          <Notlar notlar={[d.etiket_notu, d.fatura_notu, "Artı üye lehine, eksi aleyhinedir. Üretim planından sapma bedeli üyeler arasında netleştirilmez."]} />
        </Hucre></Yuzey>}
        <Yuzey><Hucre>
          <div className="pf-ic-bas"><h3>Üye belgeleri</h3><span className="pf-alt">Her belge yalnız ilgili üyenin kalemlerini taşır</span></div>
          {belgeler.length === 0 ? <Bos baslik="Bu dönem için belge üretilmedi" rol="status"><p>{yonetici ? "Dağılım hazırsa belgeleri taslak olarak üretin." : "Belge üretimi yönetici rolüne açıktır."}</p></Bos>
          : <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Üye</th><th>Sürüm</th><th>Net (TL)</th><th style={{ textAlign: "left" }}>Durum</th><th style={{ textAlign: "left" }}>İşlem</th></tr></thead>
            <tbody>{belgeler.map((b) => <tr key={b.belge_id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{b.uye_adi}</td><td>{b.surum}</td><td>{tlYaz(b.net_tl)}</td>
              <td style={{ textAlign: "left", whiteSpace: "normal" }}><Hap sinif={BELGE_SINIF[b.durum] ?? "eksik"}>{b.durum_adi}</Hap>{b.yayim_zamani ? <span className="hucre-alt">{anYaz(b.yayim_zamani)}</span> : null}{b.gecersiz_neden ? <span className="hucre-alt">neden: {b.gecersiz_neden}</span> : null}</td>
              <td style={{ textAlign: "left" }}><span className="pf-dugme-sira"><button type="button" className="dugme" disabled={is.mesgul} onClick={() => indir(b.belge_id)}>İndir</button>
                {yonetici && b.durum === "taslak" && <button type="button" className="dugme" disabled={is.mesgul} onClick={() => yayimla(b.belge_id)}>Yayımla</button>}</span></td></tr>)}</tbody></table></div>}
          <div className="pf-dugme-sira">{yonetici && <button type="button" className="dugme" disabled={is.mesgul || d.durum !== "ok"} onClick={uret}>Belgeleri üret</button>}
            {belgeler.length > 0 && <button type="button" className="dugme" disabled={is.mesgul} onClick={toplu}>Tümünü indir</button>}</div>
          <p className="pf-not">Belgeyi üreten yönetici yayımlayamaz; yayım ikinci bir yöneticinin işidir.</p>
          {yonetici && belgeler.some((b) => b.durum !== "gecersiz") && <div className="form-izgara" role="group" aria-label="Dönemin belgelerini geçersiz kıl">
            <label className="girdi-etiket" htmlFor="p6-gecersiz-neden"><span>Geçersiz kılma nedeni (5–300 karakter)</span><input id="p6-gecersiz-neden" className="girdi" value={neden} maxLength={300} onChange={(e) => setNeden(e.target.value)} placeholder="ör. grubun geçmişe dönük dağılması" /></label>
            <button type="button" className="dugme dugme-tehlike" disabled={is.mesgul || neden.trim().length < 5} onClick={gecersiz}>Dönemin belgelerini geçersiz kıl</button>
            <p className="pf-not">Taslak ve yayımlanmış bütün belgeler geçersiz olur; üye kuruluşlar belgeyi artık geçerli göremez. Kayıtlar silinmez.</p></div>}
        </Hucre></Yuzey>
      </>}</Kap>
    </Bolum>}
    <Bolum baslik="Kuruluşunuza ayrılan belgeler" alt="Üyesi olduğunuz gruplardan yayımlanan belgeler" id="p6-dagilim-benim"
      sag={!yazar ? <Alan etiket="Dönem" id="p6-benim-donem"><input id="p6-benim-donem" className="girdi kucuk" type="month" value={donem} onChange={(e) => ayKodu(e.target.value) && setDonem(e.target.value)} /></Alan> : undefined}>
      <Kap yuk={benim} ad="Belgeleriniz">{(m) => m.belgeler.length === 0 ? <Yuzey><Bos baslik="Size ayrılmış yayımlanmış belge yok" rol="status"><p>{m.not}</p></Bos></Yuzey>
        : <Yuzey><Hucre><div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Belge</th><th>Sürüm</th><th>Net (TL)</th><th style={{ textAlign: "left" }}>İşlem</th></tr></thead>
          <tbody>{m.belgeler.map((b) => <tr key={b.belge_id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{b.uye_adi}<span className="hucre-alt">{b.etiket}</span></td><td>{b.surum}</td><td>{tlYaz(b.net_tl)}</td>
            <td style={{ textAlign: "left" }}><button type="button" className="dugme" disabled={is.mesgul} onClick={() => is.calistir(async () => { await p6.uyeBelgemDosya(b.belge_id, "pdf"); return "Belge indirildi."; })}>İndir</button></td></tr>)}</tbody></table></div>
          <p className="pf-not">{m.not}</p></Hucre></Yuzey>}</Kap>
    </Bolum>
  </>);
}
