/** P6 6.2 — bildirilen program: kullanıcının kendi piyasa sisteminden bildirdiği programı yüklemesi, sürümleri ve hesaplananla karşılaştırma.
 *  Önizleme yazmaz; sorun varken ya da birim belirsizken kayıt açılmaz. Her kayıt yeni sürümdür, eski sürüm silinmez. Fark ve oran sunucudan gelir. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { anYaz, bildirilenOzeti, karsilastirmaOzeti, mwhYaz, yazabilirMi, type BildirilenOnizleme } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Notlar, Yuzey } from "../ortak";
import { DosyaSec, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

export function ProgramBildirilen({ portfoyId, gun, rol }: { portfoyId: string; gun: string; rol: string }) {
  const [yuk, yenile] = useP6(() => p6.programBildirilen(portfoyId, gun), [portfoyId, gun]);
  const [dosya, setDosya] = useState<File | null>(null); const [on, setOn] = useState<BildirilenOnizleme | null>(null); const [birim, setBirim] = useState("");
  const is = useIslem(); const yazar = yazabilirMi(rol);
  const sec = (d: File | null) => { setDosya(d); setOn(null); setBirim(""); is.temizle(); };
  const onizle = () => dosya && is.calistir(async () => { setOn(await p6.programBildirilenOnizle(portfoyId, gun, dosya, birim || null)); return "Önizleme hazır; hiçbir kayıt yazılmadı."; });
  const onayla = () => dosya && on && is.calistir(async () => { const r = await p6.programBildirilenOnayla(portfoyId, gun, dosya, on.kapsam_ozeti, birim || null); setOn(null); setDosya(null); yenile();
    return r.tekrar ? `Aynı dosya daha önce kaydedilmiş (sürüm ${r.surum}); yeni sürüm açılmadı.` : `Bildirilen program sürüm ${r.surum} olarak kaydedildi; önceki sürümler silinmez.`; });
  const o = on ? bildirilenOzeti(on) : null;
  return (
    <Bolum baslik="Bildirilen program" alt="Kendi sisteminizden bildirdiğiniz programı yükleyin; hesaplananla karşılaştırılır" id="p6-program-bildirilen">
      <KayitSeridi kayit={is.kayit} />
      {yazar && <Yuzey><Hucre>
        <div className="form-izgara"><DosyaSec id="p6-bildirilen-dosya" etiket="Bildirilen program dosyası (CSV ya da XLSX)" kabul=".csv,.xlsx" onSec={sec} dosya={dosya} />
          {on?.birim_onayi_gerekli && <label className="girdi-etiket" htmlFor="p6-bildirilen-birim"><span>Dosyadaki değerlerin birimi</span>
            <Secici id="p6-bildirilen-birim" className="girdi" value={birim} onChange={(e) => setBirim(e.target.value)}><option value="">seçiniz</option><option value="mw">Ortalama güç (MW)</option><option value="mwh">Enerji (MWh)</option></Secici></label>}
          <button type="button" className="dugme" disabled={!dosya || is.mesgul} onClick={onizle}>Önizle</button></div>
        {o && on && <>
          <div className="pf-ic-bas"><h3>Önizleme</h3><span className="pf-alt"><Hap sinif={o.tur === "hazir" ? "hesaplanan" : "eksik"}>{o.tur === "hazir" ? "Kaydedilmeye hazır" : o.tur === "birim_onayi" ? "Birim seçimi gerekli" : "Sorun var"}</Hap></span></div>
          <p className="pf-not">{o.cumle}</p>
          <dl className="pf-kunye"><dt>Dosya biçimi</dt><dd>{on.dosya.tur_adi}</dd><dt>Satır</dt><dd>{on.gecerli_satir} / {on.satir_sayisi} geçerli</dd><dt>Günlük toplam</dt><dd>{o.toplam} MWh</dd><dt>Kapsam</dt><dd>{o.kapsam}</dd></dl>
          {on.hatalar.length > 0 && <ul className="not-listesi">{on.hatalar.map((h, i) => <li key={`${i}-${h.kod}`}>{h.satir != null ? `Satır ${h.satir}: ` : ""}{h.metin}</li>)}</ul>}
          <Notlar notlar={on.uyarilar} />
          <button type="button" className="dugme" disabled={!o.onaylanabilir || is.mesgul} onClick={onayla}>Onayla ve kaydet</button>
        </>}
      </Hucre></Yuzey>}
      <Kap yuk={yuk} ad="Bildirilen program">{(b) => { const k = karsilastirmaOzeti(b.karsilastirma);
        return <>
          {b.surumler.length === 0 ? <Yuzey><Bos baslik="Bu gün için bildirilen program yüklenmedi" rol="status"><p>{yazar ? "Programı kendi sisteminizden bildirdikten sonra aynı dosyayı buraya yükleyin." : "Yükleme düzenleyici ve yönetici rollerine açıktır."}</p></Bos></Yuzey>
          : <Yuzey><Hucre><div className="pf-ic-bas"><h3>Yüklenen sürümler</h3><span className="pf-alt">{b.surumler[0].etiket}</span></div>
            <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Sürüm</th><th style={{ textAlign: "left" }}>Dosya</th><th style={{ textAlign: "left" }}>Yüklendi</th><th>Toplam (MWh)</th><th style={{ textAlign: "left" }}>Kapsam</th></tr></thead>
              <tbody>{b.surumler.map((x) => <tr key={x.kayit_id}><td style={{ textAlign: "left" }}>{x.surum}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.dosya_adi ?? "adsız dosya"}<span className="hucre-alt">{x.dosya_turu}</span></td>
                <td style={{ textAlign: "left" }}>{anYaz(x.olusturma_zamani)}</td><td>{mwhYaz(x.toplam_mwh)}</td><td style={{ textAlign: "left" }}>{x.tam_kapsam ? "bütün birimler" : "kısmi"}</td></tr>)}</tbody></table></div></Hucre></Yuzey>}
          <Yuzey><Hucre><div className="pf-ic-bas"><h3>Hesaplanan ile bildirilen</h3><span className="pf-alt">Üretim birimi başına günlük toplam</span></div>
            {k.tur === "yok" ? <Bos baslik="Karşılaştırma yapılamadı" rol="status"><p>{k.neden}</p></Bos>
            : <><div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Birim</th><th>Hesaplanan (MWh)</th><th>Bildirilen (MWh)</th><th>Mutlak fark (MWh)</th><th>Fark oranı</th><th>Farklı saat</th></tr></thead>
                <tbody>{k.satirlar.map((x) => <tr key={x.uevcb}><td style={{ textAlign: "left" }}>{x.uevcb}</td><td>{x.hesaplanan}</td><td>{x.bildirilen}</td><td>{x.fark}</td><td>{x.oran}</td><td>{x.farkliSaat}</td></tr>)}</tbody></table></div>
              <Notlar notlar={[k.not, "Fark oranının paydası hesaplanan günlük toplamdır."]} /></>}
          </Hucre></Yuzey>
        </>; }}</Kap>
    </Bolum>);
}
