/** P6 6.3 — portföy aylık raporu: önizleme ve aynı içerikten PDF, tablo ve veri dosyası. Para alanları yalnız düzenleyici ve yöneticide üretilir (sunucu süzer).
 *  İndirme, önizlemedeki içerik özetiyle istenir: içerik değiştiyse dosya verilmez, önizleme yenilenir. */
import { useState } from "react";
import { p6 } from "../../../../api/p6";
import { ayKodu, gunYaz, mwhYaz, oncekiAy, raporOzeti, sayiYaz, yuzdeYaz } from "../../../../lib/p6";
import { Bolum, Bos, Hap, Hucre, Notlar, Yuzey } from "../ortak";
import { Alan, Kap, KayitSeridi } from "./ortak";
import { useIslem, useP6 } from "./kanca";
import type { P6Ortak } from "./P6Alani";

export function Rapor({ portfoyId, bugun }: P6Ortak) {
  const [donem, setDonem] = useState(() => oncekiAy(bugun));
  const [yuk, yenile] = useP6(() => p6.rapor(portfoyId, donem), [portfoyId, donem]);
  const is = useIslem();
  const indir = (fmt: "pdf" | "xlsx" | "json", ozet: string) => is.calistir(async () => {
    try { await p6.raporDosya(portfoyId, donem, fmt, ozet); return "Rapor indirildi; içerik önizlemeyle aynıdır."; }
    catch (e) { if ((e as { durum?: number }).durum === 409) yenile(); throw e; } });
  return (
    <Bolum baslik="Aylık rapor" alt="Üyelik, üretim, tahmin, sapma ve netleşme; eksik değer boş bırakılır" id="p6-rapor"
      sag={<Alan etiket="Dönem" id="p6-rapor-donem"><input id="p6-rapor-donem" className="girdi kucuk" type="month" value={donem} onChange={(e) => ayKodu(e.target.value) && setDonem(e.target.value)} /></Alan>}>
      <KayitSeridi kayit={is.kayit} />
      <Kap yuk={yuk} ad="Aylık rapor">{(r) => { const o = raporOzeti(r); const b = r.portfolio; const n = o.netlesme;
        return <>
          {!o.tamamlandi && <p className="pf-serit" role="note"><span className="pf-serit-ad">Tamamlanmamış dönem</span><span>{b.period.status_label}; {b.period.covered_days} / {b.period.days} gün kapsandı.</span></p>}
          {n.tur === "on_hesap" && <p className="pf-serit" role="note"><span className="pf-serit-ad">{n.etiket}</span><span>{n.neden}</span></p>}
          {o.tur === "bos" ? <Yuzey><Bos baslik="Bu dönemde onaylı üyelik yok" rol="status"><p>Onaylanan üyelikler zaman çizgisine ve toplamlara girer. Bekleyen kayıtlar aşağıdaki eksikler listesinde görünür.</p></Bos></Yuzey>
          : <Yuzey izgara>
            <Hucre span={5}>
              <div className="pf-ic-bas"><h3>{b.period.name}</h3><span className="pf-alt"><Hap sinif={o.tur === "tam" ? "hesaplanan" : "eksik"}>{o.tur === "tam" ? "Tam" : "Kısmi"}</Hap></span></div>
              <dl className="pf-kunye"><dt>Gerçekleşen üretim</dt><dd>{o.uretim} MWh</dd><dt>Tahmin</dt><dd>{o.tahmin} MWh</dd>
                <dt>Sapma</dt><dd>{o.sapma} MWh{b.deviation.pct != null ? ` (${yuzdeYaz(b.deviation.pct, 2)})` : ""}</dd>
                <dt>Ölçüm kapsaması</dt><dd>{o.kapsama}</dd><dt>Üye</dt><dd>{b.capacity.member_count}</dd>
                <dt>Kurulu güç</dt><dd>{sayiYaz(b.capacity.installed_kwp_at_start, 0)} → {sayiYaz(b.capacity.installed_kwp_at_end, 0)} kWp</dd></dl>
              <p className="pf-not">Sapma yalnız ölçüm ve tahminin birlikte bulunduğu {b.deviation.common_hours} saatten hesaplanır.</p>
            </Hucre>
            <Hucre span={7}>
              <div className="pf-ic-bas"><h3>Üyelik zaman çizgisi</h3></div>
              <div className="grafik-kaydir"><table className="veri sayisal pf-tablo"><thead><tr><th style={{ textAlign: "left" }}>Üye</th><th style={{ textAlign: "left" }}>Dönem içi</th><th>Gerçekleşen (MWh)</th><th>Tahmin (MWh)</th></tr></thead>
                <tbody>{b.membership_timeline.map((m) => <tr key={`${m.member}-${m.start}`}><td style={{ textAlign: "left", whiteSpace: "normal" }}>{m.member}{m.data_note ? <span className="hucre-alt">{m.data_note}</span> : null}</td>
                  <td style={{ textAlign: "left" }}>{gunYaz(m.start)} – {gunYaz(m.end_exclusive)} (bitiş hariç)</td><td>{mwhYaz(m.actual_mwh)}</td><td>{mwhYaz(m.forecast_mwh)}</td></tr>)}</tbody></table></div>
            </Hucre>
          </Yuzey>}
          <Yuzey><Hucre>
            <div className="pf-ic-bas"><h3>Netleşme ve masraf</h3>{n.etiket && <span className="pf-alt"><Hap sinif={n.tur === "on_hesap" ? "varsayim" : "hesaplanan"}>{n.etiket}</Hap></span>}</div>
            {n.tur === "gizli" ? <p className="pf-not">Tutar, netleşme, masraf ve sözleşme alanları düzenleyici ve yönetici rollerine açıktır.</p>
            : n.tur === "yok" ? <Bos baslik="Bu dönem için tutar üretilmedi" rol="status"><p>{n.neden ?? "Dönem hesap kaydı yok."}</p></Bos>
            : <><dl className="pf-kunye">{n.kalemler.map((k) => <span key={k.ad} style={{ display: "contents" }}><dt>{k.ad}</dt><dd>{k.tutar} TL</dd></span>)}<dt>Rapor toplamı</dt><dd>{n.toplam === "—" ? "—" : `${n.toplam} TL`}</dd></dl>
              <Notlar notlar={[n.toplamNotu, n.kesinlik, "Borç eksi, alacak artı işaretlidir. Bu rapor fatura ya da uzlaştırma bildirimi değildir."]} /></>}
          </Hucre></Yuzey>
          {b.missing.length > 0 && <Yuzey><Hucre><div className="pf-ic-bas"><h3>Eksikler</h3><span className="pf-alt">Boş bırakılan değerler ve nedenleri</span></div>
            <ul className="not-listesi">{b.missing.map((m, i) => <li key={`${m.field}-${m.member ?? ""}-${i}`}>{m.member ? <b style={{ fontWeight: 600 }}>{m.member}: </b> : null}{m.reason}</li>)}</ul></Hucre></Yuzey>}
          <div className="pf-dugme-sira"><button type="button" className="dugme" disabled={is.mesgul} onClick={() => indir("pdf", r.content_sha256)}>PDF indir</button>
            <button type="button" className="dugme" disabled={is.mesgul} onClick={() => indir("xlsx", r.content_sha256)}>Tablo dosyası indir</button>
            <button type="button" className="dugme" disabled={is.mesgul} onClick={() => indir("json", r.content_sha256)}>Veri dosyası indir</button></div>
          <Notlar notlar={b.notes} />
        </>; }}</Kap>
    </Bolum>);
}
