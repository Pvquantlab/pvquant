/** P6 6.6 — portföy bildirimleri: aday kurallardan doğan uyarılar, ilk ve son görülme, kanıtlı düzelme. Tarama istek üzerinedir; aynı olayın yeniden taranması
 *  yeni kayıt üretmez. Kurallar yalnız sınama profilinde etkindir; kapalıyken tarama hiçbir şey yazmaz. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { anYaz, BILDIRIM_DURUM_AD, bildirimSirasi, saatYaz, yazabilirMi, yoneticiMi } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Yuzey } from "../ortak";
import { Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import { BildirimAyar } from "./BildirimAyar";
import type { P6Ortak } from "./P6Alani";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

export function Bildirimler({ portfoyId, rol, bugun }: P6Ortak) {
  const [yuk, yenile] = useP6(() => p6.bildirimler(portfoyId), [portfoyId]);
  const is = useIslem();
  const [karar, setKarar] = useState<Record<string, { karar: string; an: string; no: string; not: string }>>({});
  const kararYaz = (id: string) => is.calistir(async () => { const k = karar[id]; await p6.bildirimKarar(portfoyId, id, { karar: k.karar, aciklama_zamani: k.an ? `${k.an}:00+03:00` : null, dbp_bildirim_id: k.no.trim() || null, not_: k.not.trim() || null });
    yenile(); return "Karar kaydedildi. PVQuant kamuya açıklama yapmaz; yalnız beyanınızı kanıtıyla saklar."; });
  const tara = () => is.calistir(async () => { const r = await p6.bildirimTara(portfoyId); yenile(); return r.etkin ? `Tarama tamamlandı: ${r.yeni} yeni, ${r.suren} süren, ${r.duzelen} düzelen.` : "Bildirim kuralları bu kurulumda kapalı; tarama hiçbir kayıt yazmadı."; });
  return (<>
    <Bolum baslik="Bildirimler" alt="Program farkı, yaklaşan bitişler ve değerlendirme gerektiren olaylar" id="p6-bildirim"
      sag={yazabilirMi(rol) ? <button type="button" className="dugme" disabled={is.mesgul} onClick={tara}>Şimdi tara</button> : undefined}>
      <KayitSeridi kayit={is.kayit} />
      <Kap yuk={yuk} ad="Bildirimler">{(b) => { const liste = bildirimSirasi(b.bildirimler); const h = b.hatirlaticilar?.kgup_eak;
        return <>
          {!b.etkin && <p className="pf-serit" role="note"><span className="pf-serit-ad">Kapalı</span><span>{b.not}</span></p>}
          {liste.length === 0 ? <Yuzey><Bos baslik="Açık bildirim yok" rol="status"><p>{b.etkin ? "Son taramada dikkat isteyen bir durum bulunmadı. Bu, değerlendirilemeyen kuralların sorunsuz olduğu anlamına gelmez." : b.not}</p></Bos></Yuzey>
          : <Yuzey><Hucre><div className="grafik-kaydir"><table className="veri pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Bildirim</th><th style={{ textAlign: "left" }}>Kural</th><th style={{ textAlign: "left" }}>İlk ve son görülme</th><th style={{ textAlign: "left" }}>Durum</th></tr></thead>
            <tbody>{liste.map((x) => <tr key={x.id}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.baslik}{x.eylem ? <span className="hucre-alt">{x.eylem}</span> : null}</td><td style={{ textAlign: "left", whiteSpace: "normal" }}>{x.kural_adi}</td>
              <td style={{ textAlign: "left" }}>{anYaz(x.ilk_gorulme)}<span className="hucre-alt">{anYaz(x.son_gorulme)}; {x.gorulme_sayisi} kez</span></td>
              <td style={{ textAlign: "left", whiteSpace: "normal" }}><Hap sinif={x.durum === "acik" ? (x.onem === "kritik" ? "eksik" : "beyan") : "hesaplanan"}>{BILDIRIM_DURUM_AD[x.durum] ?? x.durum}</Hap>
                {x.geri_sayim ? <span className="hucre-alt">{x.geri_sayim.gecti ? "değerlendirme süresi geçti" : `kalan ${x.geri_sayim.kalan_dk} dakika`}</span> : null}
                {x.kamuya_aciklandi_adi ? <span className="hucre-alt">kamuya açıklama: {x.kamuya_aciklandi_adi}</span> : null}</td></tr>)}</tbody></table></div>
            {yoneticiMi(rol) && liste.filter((x) => x.kural === "dahili_bilgi" && x.durum === "acik").map((x) => { const k = karar[x.id] ?? { karar: "", an: "", no: "", not: "" }; const koy = (y: Partial<typeof k>) => setKarar({ ...karar, [x.id]: { ...k, ...y } });
              return <div key={x.id} className="form-izgara" role="group" aria-label={`Karar: ${x.baslik}`}>
                <label className="girdi-etiket" htmlFor={`p6-karar-${x.id}`}><span>Karar: {x.baslik}</span>
                  <Secici id={`p6-karar-${x.id}`} className="girdi" value={k.karar} onChange={(e) => koy({ karar: e.target.value })}><option value="">seçiniz</option>{b.kararlar.map((y) => <option key={y.kod} value={y.kod}>{y.ad}</option>)}</Secici></label>
                {k.karar === "aciklandi" && <><label className="girdi-etiket" htmlFor={`p6-karar-an-${x.id}`}><span>Açıklama zamanı (piyasa saati)</span><input id={`p6-karar-an-${x.id}`} className="girdi" type="datetime-local" value={k.an} onChange={(e) => koy({ an: e.target.value })} /></label>
                  <label className="girdi-etiket" htmlFor={`p6-karar-no-${x.id}`}><span>Açıklama kayıt numarası</span><input id={`p6-karar-no-${x.id}`} className="girdi" value={k.no} onChange={(e) => koy({ no: e.target.value })} /></label></>}
                <label className="girdi-etiket" htmlFor={`p6-karar-not-${x.id}`}><span>Not</span><input id={`p6-karar-not-${x.id}`} className="girdi" value={k.not} onChange={(e) => koy({ not: e.target.value })} /></label>
                <button type="button" className="dugme" disabled={!k.karar || is.mesgul} onClick={() => kararYaz(x.id)}>Kararı kaydet</button></div>; })}
          </Hucre></Yuzey>}
          <Yuzey><Hucre><div className="pf-ic-bas"><h3>Kurallar ve hatırlatmalar</h3></div>
            <dl className="pf-kunye">{b.kurallar.map((k) => <span key={k.kod} style={{ display: "contents" }}><dt>{k.ad}</dt><dd>{k.hedef_rol === "admin" ? "yöneticiye" : "düzenleyici ve yöneticiye"}</dd></span>)}
              {h && <><dt>Program son saati</dt><dd>{h.son_saat}; iki saat kala {saatYaz(h.iki_saat_kala_tsi)}</dd></>}</dl>
            <p className="pf-not">{b.not}</p></Hucre></Yuzey>
        </>; }}</Kap>
    </Bolum>
    <BildirimAyar portfoyId={portfoyId} rol={rol} bugun={bugun} />
  </>);
}
