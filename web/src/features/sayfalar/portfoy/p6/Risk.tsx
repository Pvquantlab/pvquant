/** P6 6.1 — çoklu santral dönem riski: gelecek hafta ya da ay için üç bağımlılık sonucu, kapsam ve eksik üyeler. Hesap sunucudadır; ekran yalnız gösterir. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { riskOzeti, anYaz, gunYaz } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Notlar, Yuzey } from "../ortak";
import { Kap, KayitSeridi, OnHesap } from "./ortak";
import { hataMesaji, useP6, type Kayit } from "./kanca";
import type { P6Ortak } from "./P6Alani";
import { Secici } from "../../../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

export function Risk({ portfoyId }: P6Ortak) {
  const [tur, setTur] = useState<"hafta" | "ay">("hafta"); const [kayit, setKayit] = useState<Kayit>(null);
  const [yuk] = useP6(() => p6.risk(portfoyId, tur), [portfoyId, tur]);
  const [kayitlar] = useP6(() => p6.riskKayitlar(portfoyId), [portfoyId, tur, yuk.durum]);   // sonuç hesap bitince kaydedilir: liste hesap tamamlanınca yeniden istenir
  const indir = () => { setKayit(null); p6.riskCsv(portfoyId, tur).catch((e: unknown) => setKayit({ tur: "hata", metin: hataMesaji(e) })); };
  return (<>
    <Bolum baslik="Dönem riski" alt="Dönemin beklenen üretiminden olası sapma; üç ayrı bağımlılık varsayımıyla" id="p6-risk"
      sag={<span className="pf-dugme-sira"><Secici className="girdi kucuk" aria-label="Dönem türü" value={tur} onChange={(e) => setTur(e.target.value as "hafta" | "ay")}><option value="hafta">Gelecek hafta</option><option value="ay">Gelecek ay</option></Secici>
        <button type="button" className="dugme" onClick={indir}>Tabloyu indir</button></span>}>
      <KayitSeridi kayit={kayit} />
      <Kap yuk={yuk} ad="Dönem riski">{(r) => { const o = riskOzeti(r);
        if (o.tur === "bos") return <Yuzey><Bos baslik="Bu tarihte portföyün geçerli üyesi yok" rol="status"><p>{r.not ?? "Üyelik eklenip onaylandığında dönem riski hesaplanır."}</p></Bos></Yuzey>;
        return <>
          <OnHesap k1={r.k1} />
          <Yuzey izgara>
            <Hucre span={7}>
              <div className="pf-ic-bas"><h3>{r.donem ? `${r.donem.kod} dönemi` : "Dönem"}</h3><span className="pf-alt"><Hap sinif={o.tur === "tam" ? "hesaplanan" : "eksik"}>{o.baslik}</Hap></span></div>
              <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Bağımlılık varsayımı</th><th>Sapma aralığı (MWh)</th><th>Alt sınır</th><th>Üst sınır</th><th style={{ textAlign: "left" }}>Durum</th></tr></thead>
                <tbody>{o.satirlar.map((s) => <tr key={s.ad}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{s.ad}</td><td>{s.aralik}</td><td>{s.alt}</td><td>{s.ust}</td>
                  <td style={{ textAlign: "left", whiteSpace: "normal" }}>{s.durum}{s.neden ? `: ${s.neden}` : ""}</td></tr>)}</tbody></table></div>
              {r.merkez?.p50_mwh == null && <p className="pf-not">Dönemin beklenen toplamı henüz yok{r.merkez?.neden ? `: ${r.merkez.neden.replace(/[.\s]+$/, "")}` : ""}. Bu yüzden alt ve üst sınır yazılmadı; yalnız sapma aralığı gösterilir.</p>}
            </Hucre>
            <Hucre span={5}>
              <div className="pf-ic-bas"><h3>Kapsam</h3></div>
              <dl className="pf-kunye"><dt>Üye</dt><dd>{r.kapsam ? `${r.kapsam.hesaba_giren} / ${r.kapsam.uye} hesaba girdi` : "—"}</dd><dt>Ortak gün</dt><dd>{r.kapsam?.ortak_gun ?? "—"}</dd>
                <dt>Geçmişe dönük sınama</dt><dd>{r.sinav?.durum_ad ?? "—"}</dd><dt>Tutar senaryosu</dt><dd>{r.tl_senaryo?.acik ? "Şartlar sağlandı" : "Kapalı"}</dd></dl>
              {o.eksikler.length > 0 && <><p className="pf-not">Hesaba girmeyen üyelerin değeri 0 sayılmadı; sonuç portföyün tamamını göstermez.</p>
                <ul className="not-listesi">{o.eksikler.map((e) => <li key={e.ad}><b style={{ fontWeight: 600 }}>{e.ad}</b>: {e.neden}</li>)}</ul></>}
            </Hucre>
          </Yuzey>
          <Notlar notlar={[r.yontem_etiketi, r.blok?.gerekce, r.tl_senaryo?.acik ? null : r.tl_senaryo?.neden, r.not]} />
        </>; }}</Kap>
    </Bolum>
    <Bolum baslik="Kayıtlı sonuçlar" alt="Hesaplanan dönem sonuçları; geçmişe dönük sınamada kullanılır" id="p6-risk-kayit">
      <Kap yuk={kayitlar} ad="Kayıtlı sonuçlar">{(k) => k.kayitlar.length === 0 ? <Yuzey><Bos baslik="Henüz kayıtlı sonuç yok" rol="status"><p>Sonuç, düzenleyici ya da yönetici hesabı çalıştırdığında kaydedilir; izleyicinin görüntülemesi kayıt açmaz.</p></Bos></Yuzey>
        : <Yuzey><Hucre><div className="grafik-kaydir"><table className="veri pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Dönem</th><th style={{ textAlign: "left" }}>Durum</th><th style={{ textAlign: "left" }}>Hesaplandı</th></tr></thead>
          <tbody>{k.kayitlar.map((x) => <tr key={x.id}><td style={{ textAlign: "left" }}>{gunYaz(x.bas)} – {gunYaz(x.bit)} (bitiş hariç)</td><td style={{ textAlign: "left" }}>{x.durum === "ok" ? "hesaplandı" : "eksik ya da hesaplanamadı"}</td><td style={{ textAlign: "left" }}>{anYaz(x.hesap_zamani)}</td></tr>)}</tbody></table></div></Hucre></Yuzey>}</Kap>
    </Bolum>
  </>);
}
