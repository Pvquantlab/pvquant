/** Faz 2 UX (02.12.2026) — Mutabakat: dört bağımsız adım (PVQuant hesabı, dengesizlik sorumlusu beyanı, resmî belge, resmî tutarla uyum), resmî kıyas tablosu,
 *  sonucun kökeni, mevzuat dayanağı (döneme yürürlükte), hesap bilgileri + kayıtlı sürümler, ölçüm sürümleri ve yeniden üretim. Yeniden sınıflama yok; API alanları okunur. */
import { useEffect, useState } from "react";
import { api, ornekKip } from "../../../api/client";
import type { FinansalEtki as FinansalEtkiT, KuralSicil, SayacRevizyonlar, YenidenUretim } from "../../../api/types";
import { dayanakMetni, sicilDegerYaz, tlIsaretli, yururlukte } from "../../../lib/finansMetin";
import { ayarAdi } from "../../../lib/olcumKaynagi";   // YH-003: santral ayarının ekrandaki adı; fiilî kaynak kaynak_etiket'te
import { donemEtiket } from "../../../lib/donem";
import { gunYaz, sonGunYaz } from "../../../lib/bicim";
import { HesapDurumu, Kart, Katla, SatirlarIskeleti, sayiTr } from "../parcalar";
import { KART, saatYaz, sol, type Baglam } from "./ortak";

const DOGRULAMA_AD: Record<string, string> = { dogrulandi: "doğrulandı", cikarim: "çıkarım", yorum: "yorum", varsayim: "varsayım", belirsiz: "belirsiz", dogrulanamadi: "doğrulanamadı" };
const DOGRULAMA_SINIF: Record<string, string> = { dogrulandi: "rozet-ok", belirsiz: "rozet-uyari", dogrulanamadi: "rozet-uyari" };

export function MutabakatSekmesi({ o, ctx }: { o: FinansalEtkiT; ctx: Baglam }) {
  const u = o.uretim; const uz = o.uzlastirma; const r = uz.resmi; const m = o.meta; const plantId = ctx.plantId;
  const resmiEdt = r.bilesenler.find((b) => b.kod === "dengesizlik_resmi"); const resmiKupst = r.bilesenler.find((b) => b.kod === "kupst_resmi");
  const hesEdt = uz.bilesenler.find((b) => b.kod === "dengesizlik"); const hesKupst = uz.bilesenler.find((b) => b.kod === "kupst");
  const sorumlu = o.mercekler?.dengesizlik_sorumlusu ?? m.dengesizlik_sorumlusu ?? null;
  const belgeVar = r.bilesenler.length > 0; const durumlar = Object.values(r.durum ?? {});
  const uyum: "uyumlu" | "fark" | "yok" = !belgeVar ? "yok" : durumlar.some((d) => d === "fark") ? "fark" : durumlar.length > 0 && durumlar.every((d) => d === "uyumlu") ? "uyumlu" : "yok";
  const hesapZamani = o.kayitli ? `gece hesabı, ${saatYaz(o.hesap_zamani ?? m.hesap_zamani)}` : m.senaryo ? "senaryo hesabı" : `anlık hesap, ${saatYaz(m.hesap_zamani)}`;
  const adimlar: { n: number; t: string; alt: string; durum: "tamam" | "resmi" | "fark" | "bekliyor" }[] = [
    { n: 1, t: "PVQuant hesabı", alt: hesapZamani, durum: "tamam" },
    { n: 2, t: "Dengesizlik sorumlusu beyanı", alt: sorumlu && sorumlu.sorumlu !== "beyan_yok" ? `${sorumlu.sorumlu === "santral" ? "santral taşır" : "karşı taraf taşır"}${sorumlu.dogrulandi ? "" : " (doğrulanmadı)"}` : "beyan edilmedi; varsayımla hesaplandı", durum: sorumlu && sorumlu.sorumlu !== "beyan_yok" ? "tamam" : "bekliyor" },
    { n: 3, t: "EPİAŞ bildirimi", alt: belgeVar ? `${r.bildirim?.surum_etiket ?? "bildirim yüklü"}${r.bildirim?.zaman ? `, ${saatYaz(r.bildirim.zaman)}` : ""}` : o.donem.tur === "ay" ? "bu dönem için yüklenmedi" : "resmî karşılık aylık bildirimde", durum: belgeVar ? "resmi" : "bekliyor" },
    { n: 4, t: "Resmî tutarla uyum", alt: uyum === "uyumlu" ? "kalemler uyumlu" : uyum === "fark" ? `fark var${r.fark_etiket ? `: ${r.fark_etiket}` : ""}` : belgeVar ? "durum alanı yok" : "bildirim yüklenince hesaplanır", durum: uyum === "uyumlu" ? "resmi" : uyum === "fark" ? "fark" : "bekliyor" },
  ];
  return (
    <div className="akis fem-akis">
      <section className="bolum fem-yuzey">
        <ol className="fem-adimlar" aria-label="Mutabakat adımları">
          {adimlar.map((a) => <li key={a.n} className={`fem-adim ${a.durum}`}><span className="fem-adim-n" aria-hidden="true">{a.n}</span><div><b>{a.t}</b><span className="fem-adim-alt">{a.alt}</span><span className="gorsel-gizli">{a.durum === "tamam" ? "tamamlandı" : a.durum === "resmi" ? "resmî" : a.durum === "fark" ? "fark var" : "bekliyor"}</span></div></li>)}
        </ol>
        <div className="sira-2 fem-sira">
          <Kart baslik={KART.resmi.baslik} alt={KART.resmi.alt} sag={r.guvenilirlik?.etiket ? <span className="rozet rozet-kucuk rozet-notr">{r.guvenilirlik.etiket}</span> : undefined}>
            {!belgeVar ? <div className="bos-durum"><div className="bos-bas">{o.donem.tur === "ay" ? "Bu dönem için bildirim yok" : "Resmî karşılık aylık bildirimde"}</div><p>{r.not ?? "Bu dönem için karşılaştırılacak resmî kalem bulunmadı."}</p><div className="dugme-sira" style={{ marginTop: 10 }}><a className="dugme dugme-ana" href={`#mutabakat/${plantId}`}>Bildirimi yükle</a></div></div> : <>
              <div className="grafik-kaydir"><table className="veri sayisal dar">
                <thead><tr><th style={sol}>Kalem</th><th>PVQuant (TL)</th><th>EPİAŞ (TL)</th><th>Fark (TL)</th><th style={sol}>Durum</th></tr></thead>
                <tbody>{([["Dengesizlik tutarı", hesEdt, resmiEdt, r.fark.dengesizlik, r.durum?.dengesizlik], ["KGÜP sapma tutarı", hesKupst, resmiKupst, r.fark.kupst, r.durum?.kupst]] as const).map(([ad, h, rs, fark, durum]) => rs && (
                  <tr key={ad}><td style={sol}>{ad}</td><td className="mono">{h?.tutar_tl == null ? "Hesaplanmadı" : tlIsaretli(h.tutar_tl)}</td><td className="mono">{tlIsaretli(rs.tutar_tl)}</td><td className="mono">{tlIsaretli(fark)}</td>
                    <td style={sol}><span className={`rozet rozet-kucuk ${durum === "uyumlu" ? "rozet-ok" : durum === "fark" ? "rozet-uyari" : "rozet-notr"}`}>{durum === "uyumlu" ? "uyumlu" : durum === "fark" ? "fark var" : rs.notlar[0]?.replace("Mutabakat durumu: ", "").replace(/\.$/, "") ?? "—"}</span></td></tr>))}</tbody>
              </table></div>
              <ul className="not-listesi">
                {r.fark_etiket && <li>Fark: {r.fark_etiket}.</li>}
                {r.saatlik_detay?.yuklu && r.saatlik_detay.toplam?.edt_net_fark_tl != null && <li>Saatlik detay yüklü: {sayiTr(r.saatlik_detay.ortak_saat)} ortak saatte dengesizlik farkı {tlIsaretli(r.saatlik_detay.toplam.edt_net_fark_tl)} TL.</li>}
                {r.bilesenler.flatMap((b) => b.notlar.slice(1)).map((n) => <li key={n}>{n}</li>)}
                {r.eylem && <li><b>Ne yapmalı:</b> {r.eylem}</li>}
              </ul>
              <div className="dugme-sira" style={{ marginTop: 10 }}><a className="dugme" href={`#mutabakat/${plantId}`}>Mutabakat sayfası</a></div></>}
          </Kart>
          <Kart baslik={KART.koken.baslik} alt={KART.koken.alt}>
            <dl className="kunye fem-kunye">
              <div><dt>Ölçüm</dt><dd>{u.gerceklesen.kaynak_etiket ?? u.gerceklesen.sinir_etiket}<span className="kunye-not">santral ayarı: {u.gerceklesen.ayar_ad ?? ayarAdi(u.gerceklesen.secim)}{m.girdi?.olcum ? `; ${sayiTr(m.girdi.olcum.saat)} saat` : ""}{m.girdi?.olcum?.son_alinma ? `, son geliş ${saatYaz(m.girdi.olcum.son_alinma)}` : ""}</span></dd></div>
              <div><dt>Program</dt><dd>{u.planlanan.kaynak_etiket}<span className="kunye-not">{sayiTr(u.planlanan.bildirilen_saat)} saat bildirilen, {sayiTr(u.planlanan.oneri_saat)} saat öneri</span></dd></div>
              <div><dt>Fiyat</dt><dd>{m.girdi?.fiyat?.itibariyle ? `${saatYaz(m.girdi.fiyat.itibariyle)} itibarıyla geçerli sürüm` : "hesap anındaki fiyatlar"}<span className="kunye-not">{sayiTr(uz.fiyat.epias_saat)} saat EPİAŞ{uz.fiyat.senaryo_saat ? `, ${sayiTr(uz.fiyat.senaryo_saat)} saat senaryo` : ""}{uz.fiyat.yon_eksik_saat ? `, ${sayiTr(uz.fiyat.yon_eksik_saat)} saat yön verisi yok` : ""}</span></dd></div>
              <div><dt>Kayıt</dt><dd>{hesapZamani} <HesapDurumu d={m.hesap_durumu} /></dd></div>
            </dl>
            <Katla ozet="Kural ve teknik kimlikler" className="fem-katla">
              <dl className="kunye fem-kunye">
                <div><dt>Kural</dt><dd>{m.kural_sicili_surumu ? `kural sicili ${m.kural_sicili_surumu}` : uz.kural_surumu ?? "—"}<span className="kunye-not">{m.kural_surumu_tam ?? ""}</span></dd></div>
                <div><dt>Fark tanımı</dt><dd>{belgeVar ? "resmî bildirimle karşılaştırıldı; fark = hesaplanan − resmî, bildirim esastır" : "ön sonuç (hesaplanan); bildirim yüklenince fark hesaplanır"}</dd></div>
                {m.girdi?.sha16 && <div><dt>Girdi damgası</dt><dd><span className="kimlik">{m.girdi.sha16}</span>{m.ayar_sha && <span className="kunye-not">santral ayarı <span className="kimlik">{m.ayar_sha}</span></span>}</dd></div>}
                {m.girdi?.fiyat?.sha16 && <div><dt>Fiyat sürümü</dt><dd><span className="kimlik">{m.girdi.fiyat.sha16}</span></dd></div>}
                {m.girdi?.program && <div><dt>Tahmin kayıtları</dt><dd>{m.girdi.program.kosular.length ? <span className="kimlik">{m.girdi.program.kosular.slice(0, 3).map((k) => k.slice(0, 8)).join(", ")}{m.girdi.program.kosular.length > 3 ? ", …" : ""}</span> : "bildirilen program; arşiv tahmini kullanılmadı"}</dd></div>}
                <div><dt>Uzlaştırma kuralı</dt><dd><span className="kimlik">{m.kural_surumu_tam ?? uz.kural_surumu ?? "—"}</span>{m.kural_sicili_sha && <span className="kunye-not">sicil <span className="kimlik">{m.kural_sicili_sha}</span></span>}</dd></div>
                <div><dt>Sözlük ve yazılım</dt><dd><span className="kimlik">{m.sozluk_surumu}{m.yazilim_surumu ? `, ${m.yazilim_surumu}` : ""}{m.cikti_surumu ? `, çıktı ${m.cikti_surumu}` : ""}</span></dd></div>
              </dl>
            </Katla>
          </Kart>
        </div>
      </section>
      <section className="bolum">
        <KuralSicilPaneli kuralSurumu={m.kural_surumu_tam ?? uz.kural_surumu} donemBas={o.donem.bas} donemBit={o.donem.bit} />
      </section>
      <section className="bolum">
        <details className="fem-ayrinti">
          <summary><span className="fem-ayrinti-bas">Hesap bilgileri ve sürümler</span><span className="soluk">dönem, girdiler, tarife, pozisyon; kayıtlı sürümler, sayaç günlüğü, yeniden üretim</span></summary>
          <div className="fem-ayrinti-ic">
        <div className="sira-2 fem-sira">
          <Kart baslik={KART.hesap.baslik} alt={KART.hesap.alt}>
            <dl className="kunye fem-kunye">
              <div><dt>Dönem</dt><dd>{donemEtiket(o.donem.kod)}<span className="kunye-not">{gunYaz(o.donem.bas)} – {sonGunYaz(o.donem.bit)}{(o.donem.suruyor ?? o.donem.kirpildi) && "; süren dönem, bugüne kadar"}</span></dd></div>
              <div><dt>Hesap durumu</dt><dd>{hesapZamani}<span className="kunye-not">{o.kayitli ? "kayıtlı sonuç; yeni hesap yeni kayıt olur, eski kayıt silinmez" : "kaydedilmedi"}</span></dd></div>
              <div><dt>Üretim girdisi</dt><dd>{u.gerceklesen.kaynak_etiket ?? u.gerceklesen.sinir_etiket}<span className="kunye-not">santral ayarı: {u.gerceklesen.ayar_ad ?? ayarAdi(u.gerceklesen.secim)}</span></dd></div>
              <div><dt>Program</dt><dd>{u.planlanan.kaynak_etiket}</dd></div>
              <div><dt>Fiyat</dt><dd>{uz.fiyat.senaryo_saat > 0 ? `${sayiTr(uz.fiyat.epias_saat)} saat EPİAŞ, ${sayiTr(uz.fiyat.senaryo_saat)} saat senaryo` : "EPİAŞ saatlik PTF, SMF ve sistem yönü"}</dd></div>
              <div><dt>Uzlaştırma kuralı</dt><dd><span className="kimlik">{m.kural_surumu_tam ?? uz.kural_surumu ?? "—"}</span></dd></div>
              <div><dt>Satış tarifesi</dt><dd>{o.gelir.tarife.etiket}{o.gelir.tarife.ortalama_fiyat_tl_mwh != null && <span className="kunye-not">ortalama {sayiTr(o.gelir.tarife.ortalama_fiyat_tl_mwh, 0)} TL/MWh</span>}</dd></div>
              <div><dt>Piyasa pozisyonu</dt><dd>{m.pozisyon.kaynak === "uretim" ? "üretildiği kadar satış" : m.pozisyon.kaynak === "sabit" ? `sabit ${sayiTr(m.pozisyon.sabit_mwh ?? 0, 2)} MWh/saat` : "satış programa eşit"}</dd></div>
              <div><dt>Hesap sözlüğü</dt><dd>{m.sozluk_surumu}</dd></div>
            </dl>
            {ctx.gecmisDetay}
            <Katla ozet="Nasıl hesaplanır" className="fem-katla"><p className="fem-not">Dönemin bütün saatleri tek küme olarak alınır; program, ölçüm, fiyat ve kalemler aynı saatlerden türer. Enerji satışı gerçekleşen üretimin tarifeyle çarpımıdır.
              Dengesizlik tutarı ve KGÜP sapma tutarı Doğruluk ve Mutabakat sayfalarıyla aynı saatlik hesaptan gelir; alacak ve borç ayrı toplanır. Toplam yalnız bu kalemlerdir. Resmî bildirim satırları, DSG içi tutar, göstergeler, üretim düşüklüğü ve ileriye dönük aralık yan yana gösterilir, toplanmaz; aksi hâlde aynı sapma iki kez sayılırdı.
              Senaryo fiyatlı ya da sistem yönü varsayılan saat varsa kalem senaryo niteliği alır; eksik kalem toplamın niteliğini düşürür.</p></Katla>
          </Kart>
          <SurumPaneli plantId={plantId} o={o} />
        </div>
          </div>
        </details>
      </section>
    </div>);
}

/** Mevzuat dayanağı: seçili döneme yürürlükte olan kayıtlar; gelecek yürürlüklü ve dönem dışı kayıtlar katlanır. Değer sicilden; uydurulmaz. */
function KuralSicilPaneli({ kuralSurumu, donemBas, donemBit }: { kuralSurumu: string | null; donemBas: string; donemBit: string }) {
  const [v, setV] = useState<KuralSicil | null | undefined>(undefined);
  useEffect(() => { let canli = true; api.kuralSicil().then((r) => { if (canli) setV(r); }, () => { if (canli) setV(null); }); return () => { canli = false; }; }, []);
  const guncel = v ? v.kayitlar.filter((k) => yururlukte(k, donemBas, donemBit)) : [];
  const diger = v ? v.kayitlar.filter((k) => !yururlukte(k, donemBas, donemBit)) : [];
  const say = guncel.reduce<Record<string, number>>((a, k) => { a[k.dogrulama] = (a[k.dogrulama] ?? 0) + 1; return a; }, {});
  const dogrulamaOzet = Object.entries(say).map(([d, n]) => `${sayiTr(n)} ${DOGRULAMA_AD[d] ?? d}`).join(", ");
  const tablo = (liste: KuralSicil["kayitlar"]) => (
    <div className="grafik-kaydir"><table className="veri dar">
      <thead><tr><th style={sol}>Durum</th><th style={sol}>Parametre</th><th style={sol}>Değer</th><th style={sol}>Yürürlük</th><th style={sol}>Dayanak</th></tr></thead>
      <tbody>{liste.map((k) => <tr key={`${k.kural_id}-${k.surum}-${k.yururluk_bas}`}>
        <td style={sol}><span className={`rozet rozet-kucuk ${DOGRULAMA_SINIF[k.dogrulama] ?? "rozet-notr"}`}>{DOGRULAMA_AD[k.dogrulama] ?? k.dogrulama}</span></td>
        <td style={{ ...sol, whiteSpace: "normal" }}>{k.parametre}{k.segmentler?.length ? <div className="hucre-alt soluk">{k.segmentler.join(", ")}{k.kosul ? `; ${k.kosul}` : ""}</div> : null}</td>
        <td style={{ ...sol, whiteSpace: "normal" }} className="mono">{sicilDegerYaz(k.deger)}</td>
        <td style={sol} className="mono">{gunYaz(k.yururluk_bas)}{k.yururluk_bit ? ` – ${gunYaz(k.yururluk_bit)}` : " –"}</td>
        <td style={{ ...sol, whiteSpace: "normal" }} className="soluk">{dayanakMetni(k.madde, k.yayim_rg)}</td></tr>)}</tbody>
    </table></div>);
  return (
    <Kart baslik={KART.sicil.baslik} alt={`${KART.sicil.alt} Dönem ${gunYaz(donemBas)} – ${sonGunYaz(donemBit)}${kuralSurumu ? `; kural ${kuralSurumu}` : ""}${v?.surum ? `; sicil sürümü ${v.surum}` : ""}.`}>
      {v === undefined ? <SatirlarIskeleti satir={6} /> : v === null ? <div className="bos-durum"><div className="bos-bas">Kural sicili alınamadı</div><p>{ornekKip ? "Örnek kipte kural sicili yok." : "Sicil ucuna ulaşılamadı."}</p></div> : <>
        {guncel.length === 0 ? <div className="bos-durum"><div className="bos-bas">Döneme yürürlükte kayıt yok</div><p>Sicilde bu dönemi kapsayan kayıt bulunmadı.</p></div> : <>
          <p className="fem-not fem-sicil-ozet">{sayiTr(guncel.length)} kayıt bu döneme yürürlükte ({dogrulamaOzet}). Değerler sicilden okunur; hesaba bu kayıtlar girer.</p>
          <Katla ozet={`Yürürlükteki kayıtlar (${sayiTr(guncel.length)})`} not="parametre, değer, yürürlük, dayanak" className="fem-katla">{tablo(guncel)}</Katla></>}
        {diger.length > 0 && <Katla ozet={`Dönem dışı kayıtlar (${sayiTr(diger.length)})`} not="geçmiş ve gelecek yürürlük; hesaba girmez" className="fem-katla">{tablo(diger)}</Katla>}
        {v.anlik.length > 0 && <Katla ozet="Sicil anlık görüntüleri" className="fem-katla"><p className="fem-not">{v.anlik.slice(0, 3).map((a) => `${a.sha16} (${a.kayit_sayisi} kayıt${a.olusturma ? `, ${saatYaz(a.olusturma)}` : ""})`).join("; ")}.</p></Katla>}
      </>}
    </Kart>);
}

/** Ölçüm sürümleri ve yeniden üretim: «Bit bit aynı» yalnız gerçek yeniden kurma sonucu (uyusuyor). */
function SurumPaneli({ plantId, o }: { plantId: string; o: FinansalEtkiT }) {
  const [rev, setRev] = useState<SayacRevizyonlar | null | undefined>(undefined);
  const [yu, setYu] = useState<YenidenUretim | null | undefined | "bekliyor">(undefined);
  useEffect(() => { let canli = true; setRev(undefined); setYu(undefined); api.sayacRevizyonlar(plantId).then((v) => { if (canli) setRev(v); }, () => { if (canli) setRev(null); }); return () => { canli = false; }; }, [plantId, o.id]);
  const dene = () => { if (!o.id) return; setYu("bekliyor"); api.finansalEtkiYenidenUretim(plantId, o.id).then((v) => setYu(v), () => setYu(null)); };
  const g = o.meta.girdi;
  return (
    <Kart baslik={KART.surum.baslik} alt={KART.surum.alt}>
      <dl className="kunye fem-kunye">
        <div><dt>Sayaç revizyon günlüğü</dt><dd>{rev === undefined ? "yükleniyor…" : rev === null ? (ornekKip ? "örnek kipte yok" : "alınamadı") : rev.durum === "tablo_yok" ? "bu sürümde günlük tablosu yok" : rev.satir === 0 ? "sayaç yüklemesi yok" : `${sayiTr(rev.satir)} satır, ${sayiTr(rev.saat)} saat, ${sayiTr(rev.yuklemeler.length)} yükleme`}
          {rev && rev.durum === "ok" && rev.cok_surumlu_saat.length > 0 ? <span className="kunye-not">{sayiTr(rev.cok_surumlu_saat.length)} saatte birden çok sürüm; eski değerler silinmedi</span> : rev && rev.durum === "ok" && rev.satir > 0 ? <span className="kunye-not">her saat tek sürüm</span> : null}</dd></div>
        <div><dt>Yeniden üretim</dt><dd>
          {!o.kayitli || !o.id ? <span className="kunye-durum eksik">anlık hesap; kayıt yok</span>
            : yu === undefined ? <button type="button" className="dugme" onClick={dene} disabled={ornekKip}>Kayıtlı sonucu paketinden yeniden kur</button>
            : yu === "bekliyor" ? <span role="status">yeniden kuruluyor…</span>
            : yu === null ? <span className="kunye-durum eksik">uç alınamadı</span>
            : <><span className={`rozet rozet-kucuk ${yu.durum === "uyusuyor" ? "rozet-ok" : yu.durum === "farkli" ? "rozet-uyari" : "rozet-notr"}`}>{yu.durum === "uyusuyor" ? "bit bit aynı" : yu.durum === "farkli" ? "farklı" : yu.durum === "yeniden_uretilemez" ? "yeniden üretilemez" : yu.durum}</span>
              {yu.farklar?.length ? <span className="kunye-not">{yu.farklar.map((f) => `${f.alan}: ${tlIsaretli(f.kayitli)} → ${tlIsaretli(f.yeniden)}`).join("; ")}</span> : null}
              <span className="kunye-not">{yu.not ?? yu.neden ?? yu.hata}{yu.yeniden?.yazilim_surumu && yu.kayitli?.yazilim_surumu && yu.yeniden.yazilim_surumu !== yu.kayitli.yazilim_surumu ? `; yazılım ${yu.kayitli.yazilim_surumu} → ${yu.yeniden.yazilim_surumu}` : ""}</span></>}
        </dd></div>
        {g && <div><dt>Girdi damgaları</dt><dd><span className="kimlik">ölçüm {g.olcum?.sha16 ?? "—"}; program {g.program?.sha16 ?? "—"}; fiyat {g.fiyat?.sha16 ?? "—"}</span></dd></div>}
      </dl>
    </Kart>);
}
