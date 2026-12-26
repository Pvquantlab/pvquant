/** P6 6.6 ve 6.2 — son saatler ve eşikler: geçerlilik tarihli ayar kayıtları. Kayıt yalnız EKLENİR; eski kayıt değişmez, geçmiş günün geçerli değeri korunur.
 *  Yeni kayıt yalnız yöneticiye açıktır. Ayar kaydı yoksa kural sicili ve ürün varsayılanı geçerlidir. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { anYaz, AYAR_AD, ayarSatirlari, gunYaz, yoneticiMi } from "../../../../lib/p6";
import { Bolum, Hucre, Yuzey } from "../ortak";
import { Alan, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

export function BildirimAyar({ portfoyId, rol, bugun }: { portfoyId: string; rol: string; bugun: string }) {
  const [yuk, yenile] = useP6(() => p6.ayarlar(portfoyId), [portfoyId]);
  const is = useIslem(); const [f, setF] = useState({ ad: "", deger: "", bas: bugun, kaynak: "" });
  const eksik = !f.ad || !f.deger.trim() || !f.bas || f.kaynak.trim().length < 3;
  const yaz = () => is.calistir(async () => { await p6.ayarYaz(portfoyId, { ad: f.ad, deger: f.deger.trim(), gecerli_bas: f.bas, kaynak: f.kaynak.trim(), portfoye_ozel: true }); yenile(); setF({ ...f, deger: "", kaynak: "" });
    return "Ayar kaydı eklendi. Önceki kayıtlar değişmedi; yeni değer başlangıç tarihinden itibaren geçerlidir."; });
  return (
    <Bolum baslik="Son saatler ve eşikler" alt="Geçerlilik tarihli ayarlar; kayıt yalnız eklenir" id="p6-ayar">
      <KayitSeridi kayit={is.kayit} />
      <Kap yuk={yuk} ad="Ayarlar">{(g) => <>
        <Yuzey><Hucre>
          <div className="grafik-kaydir"><table className="veri pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Ayar</th><th style={{ textAlign: "left" }}>Geçerli değer</th><th style={{ textAlign: "left" }}>Dayanak</th></tr></thead>
            <tbody>{ayarSatirlari(g).map((x) => <tr key={x.ad}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.etiket}</td><td style={{ textAlign: "left" }}>{x.deger}</td>
              <td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.varsayilan ? "ürün varsayılanı ya da kural kaydı" : x.kaynak}</td></tr>)}</tbody></table></div>
          {g.not && <p className="pf-not">{g.not}</p>}
        </Hucre></Yuzey>
        {yoneticiMi(rol) && <Yuzey><Hucre>
          <div className="pf-ic-bas"><h3>Yeni ayar kaydı</h3><span className="pf-alt">Yalnız bu portföy için; başlangıç tarihinden itibaren geçerli</span></div>
          <div className="form-izgara">
            <Alan etiket="Ayar" id="p6-ayar-ad"><Secici id="p6-ayar-ad" className="girdi" value={f.ad} onChange={(e) => setF({ ...f, ad: e.target.value })}><option value="">seçiniz</option>{g.adlar.map((a) => <option key={a} value={a}>{AYAR_AD[a] ?? "Ayar"}</option>)}</Secici></Alan>
            <Alan etiket="Değer" id="p6-ayar-deger">{f.ad === "profil"
              ? <Secici id="p6-ayar-deger" className="girdi" value={f.deger} onChange={(e) => setF({ ...f, deger: e.target.value })}><option value="">seçiniz</option>{Object.entries(g.profil_adlari).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Secici>
              : <input id="p6-ayar-deger" className="girdi" value={f.deger} onChange={(e) => setF({ ...f, deger: e.target.value })} placeholder={f.ad.endsWith("_saat") ? "ör. 15:30" : "sayı"} />}</Alan>
            <Alan etiket="Geçerlilik başlangıcı" id="p6-ayar-bas"><input id="p6-ayar-bas" className="girdi" type="date" value={f.bas} onChange={(e) => setF({ ...f, bas: e.target.value })} /></Alan>
            <Alan etiket="Dayanak (duyuru, karar ya da iç yazı)" id="p6-ayar-kaynak"><input id="p6-ayar-kaynak" className="girdi" value={f.kaynak} onChange={(e) => setF({ ...f, kaynak: e.target.value })} /></Alan>
            <button type="button" className="dugme" disabled={eksik || is.mesgul} onClick={yaz}>Kaydı ekle</button>
          </div>
        </Hucre></Yuzey>}
        {g.kayitlar.length > 0 && <Yuzey><Hucre><div className="pf-ic-bas"><h3>Ayar kayıtları</h3></div>
          <div className="grafik-kaydir"><table className="veri pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Ayar</th><th style={{ textAlign: "left" }}>Değer</th><th style={{ textAlign: "left" }}>Geçerlilik başlangıcı</th><th style={{ textAlign: "left" }}>Dayanak</th><th style={{ textAlign: "left" }}>Eklendi</th></tr></thead>
            <tbody>{g.kayitlar.map((x) => <tr key={x.id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{AYAR_AD[x.ad] ?? "Ayar"}</td><td style={{ textAlign: "left" }}>{x.ad === "profil" ? (g.profil_adlari[x.deger] ?? x.deger) : x.deger}</td>
              <td style={{ textAlign: "left" }}>{gunYaz(x.gecerli_bas)}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.kaynak}</td><td style={{ textAlign: "left" }}>{anYaz(x.olusturma_zamani)}</td></tr>)}</tbody></table></div></Hucre></Yuzey>}
      </>}</Kap>
    </Bolum>);
}
