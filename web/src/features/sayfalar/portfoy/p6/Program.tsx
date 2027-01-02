/** P6 6.2 — portföy günlük program ve kapasite dosyaları. Üretim birimi başına kurum dosyaları ayrı, çalışma dosyası ayrı. Eksik ya da engelli birim varken
 *  tamamlanmış çıktı verilmez; değer kendiliğinden düşürülmez. Dosyayı kullanıcı kendi sisteminden yükler; buradan iletim yoktur. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { anYaz, gunYaz, mwhYaz, programOzeti, yazabilirMi } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Notlar, Yuzey } from "../ortak";
import { Alan, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import { ProgramBildirilen } from "./ProgramBildirilen";
import type { P6Ortak } from "./P6Alani";

const gunEkle = (g: string, n: number): string => { const d = new Date(`${g}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

export function Program({ portfoyId, rol, bugun }: P6Ortak) {
  const [gun, setGun] = useState(() => gunEkle(bugun, 1));
  const [yuk] = useP6(() => p6.program(portfoyId, gun), [portfoyId, gun]);
  const [kayitlar, kayitYenile] = useP6(() => p6.programKayitlari(portfoyId, gun), [portfoyId, gun]);
  const is = useIslem();
  const [top, setTop] = useState<{ kod: string; alt: string[] }>({ kod: "", alt: [] });
  const kaydet = (topluluk?: { kod: string; alt: string[] }) => is.calistir(async () => { const k = await p6.programKaydet(portfoyId, gun, topluluk ?? null); kayitYenile(); if (topluluk) setTop({ kod: "", alt: [] });
    return k.durum === "tamam" ? `Program kaydedildi (sürüm ${k.surum}). Dosyaları aşağıdan indirebilirsiniz.` : `Kayıt eksik birimlerle oluştu (sürüm ${k.surum}); tamamlanmış dosya verilmez, yalnız tamamlanan birimlerin dosyaları indirilebilir.`; });
  const indir = (kid: string, tur: "zip" | "calisma_xlsx", kismi = false) => is.calistir(async () => { await p6.programDosya(portfoyId, kid, tur, kismi); kayitYenile();
    return kismi ? "Yalnız tamamlanan birimlerin dosyaları indirildi; eksik birimler dosyada YOKTUR." : "Dosya indirildi. Bildirimin kabulü kendi sisteminizdedir."; });
  return (<>
    <Bolum baslik="Günlük program ve kapasite dosyaları" alt="Seçilen teslim günü için üretim birimi başına program ve kullanılabilir kapasite" id="p6-program"
      sag={<Alan etiket="Teslim günü" id="p6-program-gun"><input id="p6-program-gun" className="girdi kucuk" type="date" value={gun} onChange={(e) => e.target.value && setGun(e.target.value)} /></Alan>}>
      <KayitSeridi kayit={is.kayit} />
      <Kap yuk={yuk} ad="Günlük program">{(p) => { const o = programOzeti(p); const saat = p.baglam?.saatler;
        if (o.tur === "bos") return <Yuzey><Bos baslik="Bu gün için kapsamda üye yok" rol="status"><p>{o.toplamNotu}</p></Bos></Yuzey>;
        return <>
          {saat?.uyari && <p className="pf-serit" role="note"><span className="pf-serit-ad">Son saat</span><span>{saat.uyari}</span></p>}
          <Yuzey izgara>
            <Hucre span={7}>
              <div className="pf-ic-bas"><h3>Üretim birimleri</h3><span className="pf-alt">{gunYaz(p.gun)}; {p.etiket}</span></div>
              <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Birim</th><th style={{ textAlign: "left" }}>Üyeler</th><th>Program (MWh)</th><th style={{ textAlign: "left" }}>Durum</th></tr></thead>
                <tbody>{p.birimler.map((b) => <tr key={b.uevcb}><td style={{ textAlign: "left" }}>{b.uevcb}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{b.uye_adlari.join(", ")}</td><td>{mwhYaz(b.toplam_mwh)}</td>
                  <td style={{ textAlign: "left" }}><Hap sinif={b.durum === "tamam" ? "hesaplanan" : "eksik"}>{b.durum === "tamam" ? "Tamam" : "Eksik ya da engelli"}</Hap></td></tr>)}</tbody></table></div>
              {o.engeller.length > 0 && <><p className="pf-not">Aşağıdaki nedenlerle tamamlanmış dosya verilmez. Program değeri kendiliğinden düşürülmez; düzeltmeyi kaynağında yapın.</p>
                <ul className="not-listesi">{o.engeller.map((e) => <li key={e}>{e}</li>)}</ul></>}
              {yazabilirMi(rol) && o.kaydedilebilir && p.birimler.length >= 2 && <div className="form-izgara" role="group" aria-label="Üretim birimi topluluğu">
                <label className="girdi-etiket" htmlFor="p6-top-kod"><span>Topluluk kodu</span><input id="p6-top-kod" className="girdi" value={top.kod} onChange={(e) => setTop({ ...top, kod: e.target.value })} placeholder="kurum sistemindeki topluluk kodu" /></label>
                <div className="onay-grubu">{p.birimler.map((b) => <label key={b.uevcb} className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                  <input type="checkbox" checked={top.alt.includes(b.uevcb)} onChange={(e) => setTop({ ...top, alt: e.target.checked ? [...top.alt, b.uevcb] : top.alt.filter((x) => x !== b.uevcb) })} /> {b.uevcb}</label>)}</div>
                <button type="button" className="dugme" disabled={is.mesgul || !top.kod.trim() || top.alt.length < 1} onClick={() => kaydet({ kod: top.kod.trim(), alt: top.alt })}>Topluluk olarak kaydet</button>
                <p className="pf-not">Topluluk değeri seçilen birimlerin dosyalarına yazılan değerlerin toplamıdır; elle değiştirilmez. Birimlerin kendi dosyaları da üretilir.</p></div>}
            </Hucre>
            <Hucre span={5}>
              <div className="pf-ic-bas"><h3>Portföy toplamı</h3><span className="pf-alt"><Hap sinif={o.tur === "tam" ? "hesaplanan" : "eksik"}>{o.tur === "tam" ? "Tamamlandı" : "Tamamlanmadı"}</Hap></span></div>
              <dl className="pf-kunye"><dt>Toplam</dt><dd>{o.toplam} MWh</dd><dt>Kapsam</dt><dd>{o.kapsam} üye</dd>
                <dt>Son bildirim saati</dt><dd>{saat?.secili ? `${saat.secili.saat} (${saat.secili.profil_adi})` : "—"}</dd></dl>
              {o.toplamNotu && <p className="pf-not">{o.toplamNotu}</p>}
              {yazabilirMi(rol) && <button type="button" className="dugme" disabled={is.mesgul || !o.kaydedilebilir} onClick={() => kaydet()}>Programı kaydet</button>}
              {yazabilirMi(rol) && o.kismiKaydedilebilir && <><p className="pf-not">Tamamlanan birimlerin toplamı {o.kismiToplam} MWh; bu, portföy toplamı değildir.</p>
                <button type="button" className="dugme" disabled={is.mesgul} onClick={() => kaydet()}>Eksik birimlerle kaydet</button></>}
              {!yazabilirMi(rol) && <p className="pf-not">Kaydetme düzenleyici ve yönetici rollerine açıktır.</p>}
            </Hucre>
          </Yuzey>
          <Notlar notlar={[p.etiketler?.kurum, p.etiketler?.calisma, p.iletim, p.k3?.not]} />
        </>; }}</Kap>
    </Bolum>
    <Bolum baslik="Kaydedilen programlar" alt="Her kayıt yeni sürümdür; eski kayıt silinmez" id="p6-program-kayit">
      <Kap yuk={kayitlar} ad="Kaydedilen programlar">{(k) => k.kayitlar.length === 0
        ? <Yuzey><Bos baslik="Bu gün için kayıt yok" rol="status"><p>Program tamamlandığında kaydedin; kurum dosyaları kayıttan indirilir.</p></Bos></Yuzey>
        : <Yuzey><Hucre><div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Sürüm</th><th style={{ textAlign: "left" }}>Kaydedildi</th><th>Toplam (MWh)</th><th style={{ textAlign: "left" }}>Durum</th><th style={{ textAlign: "left" }}>Dosyalar</th></tr></thead>
          <tbody>{k.kayitlar.map((x) => <tr key={x.kayit_id}><td style={{ textAlign: "left" }}>{x.surum}</td><td style={{ textAlign: "left" }}>{anYaz(x.olusturma_zamani)}</td><td>{mwhYaz(x.ozet.portfoy_toplami_mwh)}</td>
            <td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.durum !== "tamam" ? <Hap sinif="eksik">Eksik birimli</Hap> : null}{x.durum !== "tamam" ? " " : ""}{k.durumlar[x.dosya_durumu] ?? "durum bilinmiyor"}</td>
            <td style={{ textAlign: "left" }}><span className="pf-dugme-sira">{x.durum === "tamam" ? <button type="button" className="dugme" disabled={is.mesgul} onClick={() => indir(x.kayit_id, "zip")}>Kurum dosyaları</button>
              : <button type="button" className="dugme" disabled={is.mesgul} onClick={() => indir(x.kayit_id, "zip", true)}>Tamamlanan birimlerin dosyaları</button>}
              <button type="button" className="dugme" disabled={is.mesgul} onClick={() => indir(x.kayit_id, "calisma_xlsx")}>Çalışma dosyası</button></span></td></tr>)}</tbody></table></div>
          <p className="pf-not">Kurum dosyaları resmî şablona uygundur; kurum sisteminin kabulü denenmedi. Çalışma dosyası kurum sistemine yüklenmez.</p></Hucre></Yuzey>}</Kap>
    </Bolum>
    <ProgramBildirilen key={`${portfoyId}-${gun}`} portfoyId={portfoyId} gun={gun} rol={rol} />
  </>);
}
