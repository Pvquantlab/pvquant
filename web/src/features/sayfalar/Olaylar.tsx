import { useEffect, useState, useRef } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { api, rolum } from "../../api/client";
import { IZLEYICI_IPUCU, yazabilir as yazabilirMi } from "../../lib/rol";   // YH-033: tek rol yardımcısı
import { RolAlani } from "../../lib/RolAlani";
import type { Olay, OlayOzet, OlayTur, OlayGiris } from "../../api/types";
import { Kart, Kpi, Sayfa, sayiTr, SayfaIskeleti } from "./parcalar";
import { Meta } from "../../lib/Meta";
import { tarihBicimi } from "../../lib/bicim";
import { Secici } from "../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)
import { GEREKCE_TEYIT_NOTU, SORUMLULUK_SUTUNU, TAM_TESIS_DUGMESI, gerekceSecenekleri, gucOku, kayitKarari, mwOku } from "../../lib/olayForm";   // YH-037: güvenli varsayılanlar

/** v2.521 (P1a) — Olay kaydı: planlı bakım, arıza, talimat (YAL/YAT), acil durum kesmesi, şebeke kesintisi, hasar. Kayıt santralın kendi
 *  kaydıdır; TPYS Arıza ve Bakım bildirimi ve Dâhilî Bilgi Platformu açıklaması ayrıca yapılır. Tüketiciler sunucuda: EAK dosyası (saatlik
 *  düşüm, kısmi saat orantılı, günün EAK tabanıyla sınırlı), KGÜP tavanı, aylık arıza sayacı (KÜPST n, alarm), kullanılabilirlik istisnası,
 *  hasar dosyası CSV. 01.11 ikinci inceleme: evre (planlı/sürüyor/bitti), çakışma uyarısı, kurumsal dil, açıklamalar bilgi alanlarında.
 *  02.11 üçüncü inceleme: devre dışı güç AC (kW), hasar «mücbir sebep»i otomatik seçmez, çakışma uyarısı dürüst, süren olay gün sonuna kadar,
 *  «Bitir» tam şimdi (UTC), dosyada «geçersiz». */
const saatTr = (iso: string | null | undefined) => iso ? tarihBicimi("tr-TR", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(iso)) : "—";
const sureTr = (bas: string, bit: string | null) => { const ms = (bit ? new Date(bit).getTime() : Date.now()) - new Date(bas).getTime(); if (ms <= 0) return "—"; const sa = ms / 3600000;
  return sa < 1 ? `${sayiTr(Math.round(ms / 60000))} dk` : sa < 48 ? `${sayiTr(sa, 1)} sa` : `${sayiTr(sa / 24, 1)} gün`; };
const yerelSimdi = () => { const d = new Date(); d.setSeconds(0, 0); const z = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${z(d.getMonth() + 1)}-${z(d.getDate())}T${z(d.getHours())}:${z(d.getMinutes())}`; };
const EVRE: Record<string, string> = { planli: "planlı", suruyor: "sürüyor", bitti: "bitti", iptal: "geçersiz" };
// YH-037 + Paket 1b: güç (kW) alanında «1.500» = 1500 (binlik nokta), «0.500» = 0,5; talimat (MW) alanında «1.500» = 1,5 (lib/olayForm)
const sol = { textAlign: "left" as const };

export function Olaylar({ plantId }: { plantId: string }) {
  const yaz = yazabilirMi(rolum());   // YH-033: izleyicide yeni olay formu ve satır işlemleri pasif (sunucu da reddeder)
  const ds = useDamgaSurumu();
  const [o, setO] = useState<OlayOzet | null | undefined>(undefined);
  const [gun, setGun] = useState(90);
  const [mesaj, setMesaj] = useState<{ metin: string; ton: "ok" | "hata" | "uyari" } | null>(null);
  const [form, setForm] = useState<{ tur: OlayTur; baslangic: string; bitis: string; kw: string; gerekce: string; neden: string; kanit: string; bildirim: string; talimatMw: string }>(
    { tur: "ariza", baslangic: yerelSimdi(), bitis: "", kw: "", gerekce: "", neden: "", kanit: "", bildirim: "", talimatMw: "" });   // v2.541: bildirim (acil kesme), talimatMw (YAL/YAT)
  const [onay, setOnay] = useState<string | null>(null);   // YH-037: boş güçte ilk tıklamada gösterilen özet; ikinci tıklama kaydeder
  const canli = useRef(0);   // 16.11 gezinme hızı — yarış koruması: son çağrı kazanır
  const yukle = () => { const n = ++canli.current; return api.olaylar(plantId, gun).then((v) => { if (n === canli.current) setO(v); }, () => { if (n === canli.current) setO(null); }); };
  useEffect(() => { setO(undefined); void yukle(); }, [plantId, ds, gun]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setOnay(null); }, [plantId]);   // Paket 1b: santral değişince açık onay özeti başka santrale taşınmaz
  const kural = o?.turler.find((t) => t.kod === form.tur);
  const hata = (e: unknown) => setMesaj({ metin: String((e as Error).message ?? e), ton: "hata" });
  /** `onayli`: yalnız onay satırındaki AYRI düğme true gönderir. Ana «Kaydet» her zaman false ile çağrılır ve onay açıkken pasiftir;
   *  böylece çift tıklama özeti atlayamaz (Paket 1b). */
  const kaydet = (onayli: boolean) => {
    setMesaj(null);
    const kw = gucOku(form.kw);
    if (kw === undefined) { setMesaj({ metin: "Devre dışı güç sayı olmalı (kW); boş bırakılırsa tesisin tamamı sayılır.", ton: "hata" }); return; }
    if (!form.baslangic) { setMesaj({ metin: "Başlangıç saati gerekli.", ton: "hata" }); return; }
    if (form.bitis && form.bitis <= form.baslangic) { setMesaj({ metin: "Bitiş, başlangıçtan sonra olmalı.", ton: "hata" }); return; }
    const talimatMw = mwOku(form.talimatMw);
    if (talimatMw === undefined || (talimatMw != null && talimatMw <= 0)) { setMesaj({ metin: "Talimat miktarı 0'dan büyük sayı olmalı (MW); bilinmiyorsa boş bırakın.", ton: "hata" }); return; }
    // YH-037: kapasiteyi düşüren türde gerekçe açıkça seçilir; güç boşsa önce özet gösterilir, ikinci tıklama kaydeder
    const karar = kayitKarari({ kapasiteyiDusurur: !!kural?.eak_dusur, kwBos: kw === null, gerekce: form.gerekce, onaylandi: onayli, tabanKw: o?.eak_bugun.taban_kw });
    if (karar.tur === "hata") { setMesaj({ metin: karar.metin, ton: "hata" }); return; }
    if (karar.tur === "onay") { setOnay(karar.metin); return; }
    setOnay(null);
    const g: OlayGiris = { tur: form.tur, baslangic: form.baslangic, bitis: form.bitis || null, etkilenen_kw: kw, neden: form.neden || null,
      eak_gerekcesi: kural?.eak_dusur ? (form.gerekce || null) : null, kanit: form.kanit || null,
      bildirim_zamani: form.tur === "acil_kesme" ? (form.bildirim || null) : null, talimat_mw: (form.tur === "talimat_yat" || form.tur === "talimat_yal") ? talimatMw : null };   // v2.541
    api.olayEkle(plantId, g).then((y) => {
      const evreMetni = y.evre === "planli" ? "planlı" : y.evre === "suruyor" ? "sürüyor" : "bitti";
      setMesaj(y.uyari ? { metin: `Kaydedildi (${evreMetni}). ${y.uyari}`, ton: "uyari" } : { metin: `Kaydedildi: ${y.tur_etiket}, ${saatTr(y.baslangic)}${y.bitis ? ` – ${saatTr(y.bitis)}` : ""} (${evreMetni}).`, ton: "ok" });
      setForm({ ...form, bitis: "", kw: "", gerekce: "", neden: "", kanit: "", bildirim: "", talimatMw: "" }); void yukle(); }).catch(hata);
  };
  // v2.541 (DK-741): şebeke işletmecisinin «acil durum sona erdi» bildirimi geldi → zamanı şimdi olarak yazar
  const bildirimGeldi = (ol: Olay) => api.olayGuncelle(plantId, ol.id, { bildirim_zamani: new Date().toISOString() }).then(() => { setMesaj({ metin: `Sona erme bildirimi kaydedildi: ${ol.tur_etiket} (${saatTr(ol.baslangic)}).`, ton: "ok" }); void yukle(); }).catch(hata);
  const bitir = (ol: Olay) => api.olayGuncelle(plantId, ol.id, { bitis: new Date().toISOString() }).then(() => { setMesaj({ metin: `Bitirildi: ${ol.tur_etiket} (${saatTr(ol.baslangic)}).`, ton: "ok" }); void yukle(); }).catch(hata);
  const gecersiz = (ol: Olay) => { if (!window.confirm(`${ol.tur_etiket} (${saatTr(ol.baslangic)}) kaydı geçersiz sayılsın mı?\nKayıt silinmez; hesaplardan çıkar ve dosyada «geçersiz» olarak kalır.`)) return;
    api.olayGuncelle(plantId, ol.id, { durum: "iptal" }).then(() => { setMesaj({ metin: `Geçersiz sayıldı: ${ol.tur_etiket}.`, ton: "ok" }); void yukle(); }).catch(hata); };
  if (o === undefined) return <Sayfa baslik="Olay kaydı"><SayfaIskeleti kpi={4} kart={2} /></Sayfa>;
  if (o === null) return <Sayfa baslik="Olay kaydı"><p className="soluk">Olay kaydı alınamadı.</p></Sayfa>;
  const sayac = o.ariza_sayaci; const sayacTon = sayac.sayi >= sayac.esik ? "uyari" : undefined;   // G3-B (U-16): ara kademe amber degil (amber yalniz gerceklesen); esik alti on uyari alt metinde
  const dahili = o.dahili_bilgi.find((d) => !d.gecti) ?? o.dahili_bilgi[0];
  const ayAd = `${o.ariza_sayaci.ay.slice(5)}.${o.ariza_sayaci.ay.slice(0, 4)}`;
  return (
    <Sayfa baslik="Olay kaydı" alt="Bakım, arıza, talimat, kesinti ve hasar olaylarını girin. Kayıtlar üretim programının tavanını, TPYS EAK dosyasını, aylık arıza sayacını ve kullanılabilirlik hesabını besler."
      sag={<span className="dugme-sira">
        <Secici className="girdi" value={gun} onChange={(e) => setGun(Number(e.target.value))} aria-label="Liste aralığı">
          <option value={30}>son 30 gün</option><option value={90}>son 90 gün</option><option value={365}>son 12 ay</option></Secici>
        <button className="dugme kucuk" title="Son 12 ayın olay listesi; sigorta ve hasar dosyası için (; ayraçlı CSV)" onClick={() => api.olaylarIndir(plantId, 365).catch(hata)}>Olay listesini indir (CSV)</button></span>}>
      <div className="ızgara satir-4" style={{ marginBottom: 14 }}>
        <Kpi etiket="Süren olay" deger={sayiTr(o.acik)} ton={o.acik > 0 ? "uyari" : undefined}
          alt={o.acik > 0 ? `başlamış, bitişi girilmemiş; program ve kullanılabilirlik hesabında sürüyor sayılır${o.planli > 0 ? `; ayrıca ${sayiTr(o.planli)} planlı` : ""}` : o.planli > 0 ? `süren olay yok; ${sayiTr(o.planli)} planlı (ileri tarihli)` : "süren olay yok"} />
        <Kpi etiket={`Arıza kaydı (${ayAd})`} deger={sayiTr(sayac.sayi)} birim={`/ ${sayiTr(sayac.esik)}`} ton={sayacTon}
          alt={sayac.n_ariza == null || sayac.n == null ? `bu segmentte arıza sayısı sapma tutarı katsayısını değiştirmez; kaynak ${sayac.kaynak}`
               : sayac.sayi >= sayac.esik ? `eşik aşıldı: bu ay sapma tutarı katsayısı ${sayiTr(sayac.n_ariza, 2)}`
               : `${sayiTr(sayac.esik)} ve üzerinde sapma tutarı katsayısı ${sayiTr(sayac.n, 2)}'ten ${sayiTr(sayac.n_ariza, 2)}'e çıkar; kaynak ${sayac.kaynak}`} />   {/* v2.600: katsayılar kural sicilinden; kural yoksa sayı basılmaz */}
        <Kpi etiket="Bugün kapasite düşümü" deger={sayiTr(o.eak_bugun.saat_sayisi)} birim="saat" ton={o.eak_bugun.saat_sayisi > 0 ? "uyari" : undefined}
          alt={o.eak_bugun.saat_sayisi > 0 ? `en çok ${sayiTr(o.eak_bugun.en_cok_kw, 0)} kW (taban ${sayiTr(o.eak_bugun.taban_kw, 0)} kW)${o.eak_bugun.kismi_saat > 0 ? `; ${sayiTr(o.eak_bugun.kismi_saat)} saatte kısmi süre, orantılı` : ""}${o.eak_bugun.suren > 0 ? "; bitişi girilmemiş olay gün sonuna kadar sayılır" : ""}` : "bugün kapasiteyi düşüren olay yok"} />
        <Kpi etiket="Dâhilî bilgi açıklaması" deger={dahili ? (dahili.gecti ? "süre doldu" : `${sayiTr(dahili.kalan_dk)} dk`) : "—"} ton={dahili ? "uyari" : undefined}
          alt={dahili ? `${dahili.tur}, ${dahili.esik}${dahili.kosul ? " (YEK-G: açıklanıp açıklanmayacağı sizin değerlendirmenizde)" : " eşiği"}: en geç ${saatTr(dahili.son_saat)} (1 saat kuralı; yürürlük ${dahili.yururluk}${dahili.basladi === false ? " — henüz başlamadı, bilgi amaçlı" : ""})`
            : `1 saat kuralı (yürürlük ${o.dahili_yururluk?.etiket ?? "01.01.2027"}): tesis 30 MW / portföy 50 MW eşiğinde süren olay yok`} />   {/* v2.538 (DK-613) */}
      </div>
      <div className="kart-sutunu">   {/* G2 Y-6 + QA İ-2 (21.11): .ızgara-cift kalktı — tek kartlı çift ızgara 1341+ px'te formu 424 px'e sıkıştırıp sağda ~630 px boşluk bırakıyordu; üç kart alt alta, 14 px aralık */}
        <Kart baslik="Yeni olay" alt="Olay başladığında girin; bitişi sonradan «Bitir» ile verin. Planlı bakımı ileri tarihle girebilirsiniz.">
          <RolAlani yazabilir={yaz}>
          <div className="form-izgara">
            <label className="girdi-etiket">Olay türü<Secici className="girdi" value={form.tur} onChange={(e) => { setOnay(null); setForm({ ...form, tur: e.target.value as OlayTur, gerekce: "" }); }}>
              {o.turler.map((t) => <option key={t.kod} value={t.kod}>{t.etiket}</option>)}</Secici></label>
            <label className="girdi-etiket">Başlangıç (Türkiye saati)<input className="girdi" type="datetime-local" value={form.baslangic} onChange={(e) => setForm({ ...form, baslangic: e.target.value })} /></label>
            <label className="girdi-etiket">Bitiş (boşsa olay sürüyor)<input className="girdi" type="datetime-local" value={form.bitis} min={form.baslangic || undefined} onChange={(e) => setForm({ ...form, bitis: e.target.value })} /></label>
            <label className="girdi-etiket" title="Devre dışı kalan güç, invertör çıkışı (AC) olarak; boş bırakılırsa tesisin tamamı (günün EAK tabanı) sayılır">Devre dışı güç (kW, AC; boşsa tesisin tamamı)<input className="girdi" inputMode="decimal" placeholder="ör. 1.500" value={form.kw} onChange={(e) => { setOnay(null); setForm({ ...form, kw: e.target.value }); }} /></label>
            {kural?.eak_dusur && <label className="girdi-etiket">TPYS EAK dosyasında gerekçe (seçim zorunlu)<Secici className="girdi" value={form.gerekce} onChange={(e) => setForm({ ...form, gerekce: e.target.value })}>
              {gerekceSecenekleri(o.gerekceler, kural.gerekce).map((g) => <option key={g.kod} value={g.kod}>{g.etiket}</option>)}</Secici></label>}
            {form.tur === "acil_kesme" && <label className="girdi-etiket" title="Şebeke işletmecisinin «acil durum sona erdi» bildiriminin size ulaştığı an (LÜY m.21(8): sona ermeden itibaren 15 dakika içinde telefon ve kalıcı veri saklayıcısı ile)">Sona erme bildirimi (şebeke işletmecisi, Türkiye saati; sonradan da girilebilir)<input className="girdi" type="datetime-local" value={form.bildirim} min={form.baslangic || undefined} onChange={(e) => setForm({ ...form, bildirim: e.target.value })} /></label>}   {/* v2.541 (DK-741) */}
            {(form.tur === "talimat_yat" || form.tur === "talimat_yal") && <label className="girdi-etiket" title="Talimatla istenen miktar (MW); yalnız kayıt içindir, uzlaştırma hesabına girmez">Talimat miktarı (MW, isteğe bağlı)<input className="girdi" inputMode="decimal" placeholder="ör. 5" value={form.talimatMw} onChange={(e) => setForm({ ...form, talimatMw: e.target.value })} /></label>}   {/* v2.541 (DK-743) */}
            <label className="girdi-etiket">Açıklama (isteğe bağlı)<input className="girdi" maxLength={500} placeholder="ör. invertör 3 arızası" value={form.neden} onChange={(e) => setForm({ ...form, neden: e.target.value })} /></label>
            <label className="girdi-etiket">Belge / tutanak no (isteğe bağlı)<input className="girdi" maxLength={500} placeholder="ör. servis raporu SR-1182" value={form.kanit} onChange={(e) => setForm({ ...form, kanit: e.target.value })} /></label>
            {kural?.eak_dusur && <p className="form-tam form-not">EAK gerekçesi: {GEREKCE_TEYIT_NOTU}</p>}   {/* alanların altında tam satır: seçici öteki girdilerle aynı hizada kalır */}
            <div className="form-tam dugme-sira"><button className="dugme" onClick={() => kaydet(false)} disabled={onay !== null}>Kaydet</button>
              {mesaj && <span className={`ayar-durum ${mesaj.ton}`}>{mesaj.metin}</span>}</div>
            {/* Paket 1b: onay, ana düğmenin ALTINDA ve kendi düğmesiyle — «Kaydet» yerinde ve pasif kalır; çift tıklama özeti atlayamaz */}
            {onay && <div className="form-tam" role="alert">
              <p className="form-not" style={{ color: "var(--uyari-metin)", margin: "0 0 8px" }}>{onay}</p>
              <div className="dugme-sira"><button className="dugme" type="button" onClick={() => kaydet(true)}>{TAM_TESIS_DUGMESI}</button>
                <button className="dugme" type="button" onClick={() => setOnay(null)}>Vazgeç</button></div>
            </div>}
          </div>
          </RolAlani>
          {kural && <p className="form-not t-ikincil" style={{ marginTop: 10 }}><b>{kural.etiket}:</b> {kural.not}.</p>}
        </Kart>
      {/* G2 Y-6 (UAT video, 21.11): tür tablosu .ızgara-cift'in dar sütununda (1341–1440 px) son sütunu kesiyordu → formun altında tam satır */}
        <Kart baslik="Olay türleri ve etkileri" alt="Her türün kapasite (EAK), aylık arıza sayacı ve kullanılabilirlik hesabına etkisi">
          <div className="grafik-kaydir"><table className="veri">
            <thead><tr><th style={sol}>Tür</th><th title="O saatlerde verilebilecek güç ve program tavanı düşer">Kapasiteyi düşürür</th><th title="Ayda 30 ve üzeri arıza kaydı sapma tutarı katsayısını yükseltir">Arıza sayacına girer</th><th title="Santralın elinde olmayan saatler: kullanılabilirlik hesabına katılmaz, santralın aleyhine sayılmaz">{SORUMLULUK_SUTUNU}</th><th style={sol} title="Türün önerilen gerekçesi; kayıtta gerekçeyi siz seçersiniz. Eşleme TPYS şablonuyla teyit bekliyor.">EAK gerekçesi (önerilen)</th></tr></thead>
            <tbody>{o.turler.map((t) => (
              <tr key={t.kod}><td style={sol}>{t.etiket}</td><td>{t.eak_dusur ? "evet" : "—"}</td><td>{t.sayac ? "evet" : "—"}</td><td>{t.istisna ? "evet" : "—"}</td>
                <td style={sol}>{o.gerekceler.find((g) => g.kod === t.gerekce)?.etiket ?? "—"}</td></tr>))}</tbody>
          </table></div>
          <details className="aciklama" style={{ marginTop: 10 }}>
            <summary>Bu sayfa nasıl çalışır</summary>
            <p style={{ margin: "6px 0 0" }}><b>Kapasite:</b> {o.aciklama.kapasite}</p>
            <p style={{ margin: "6px 0 0" }}><b>Arıza sayacı:</b> {o.aciklama.sayac}</p>
            <p style={{ margin: "6px 0 0" }}><b>Kullanılabilirlik:</b> {o.aciklama.kullanilabilirlik}</p>
            <p style={{ margin: "6px 0 0" }}><b>EAK gerekçesi:</b> {o.aciklama.gerekce}</p>
            <p style={{ margin: "6px 0 0" }}><b>Bitir / geçersiz say:</b> {o.aciklama.islem}</p>
            {o.aciklama.talimat && <p style={{ margin: "6px 0 0" }}><b>Talimat tutarı:</b> {o.aciklama.talimat}</p>}   {/* v2.538 (DK-733/DK-740) */}
            {o.aciklama.bildirim && <p style={{ margin: "6px 0 0" }}><b>Sona erme bildirimi ve gerekçe süresi:</b> {o.aciklama.bildirim}</p>}   {/* v2.541 (DK-741/DK-743) */}
            {o.dahili_yururluk && <p style={{ margin: "6px 0 0" }}><b>Dâhilî bilgi açıklaması:</b> {o.dahili_yururluk.not}</p>}   {/* v2.538 (DK-613) */}
            {o.yek_g_kayitli && o.yek_g_notu && <p style={{ margin: "6px 0 0" }}><b>YEK-G kaydı:</b> {o.yek_g_notu}</p>}   {/* v2.540 (DK-612) */}
            <p style={{ margin: "6px 0 0" }}>{o.not}</p>
          </details>
        </Kart>
      <Kart baslik="Olaylar" alt={`son ${sayiTr(o.pencere_gun)} gün, süren ve planlı olaylar; geçersiz sayılanlar listede ve hesaplarda yok, indirilen dosyada «geçersiz» olarak kalır`}
        sag={<span className="cip"><Meta items={[`${sayiTr(o.olaylar.length)} olay`, `${sayiTr(o.acik)} sürüyor`, ...(o.planli > 0 ? [`${sayiTr(o.planli)} planlı`] : [])]} /></span>}>
        {o.olaylar.length === 0 ? <p className="soluk" style={{ margin: 0 }}>Bu aralıkta olay kaydı yok.</p> : (
          <div className="grafik-kaydir tablo-sabit"><table className="veri">
            <thead><tr><th style={sol}>Tür</th><th style={sol}>Başlangıç</th><th style={sol}>Bitiş</th><th title="Süren olayda şu ana kadar">Süre</th><th>Devre dışı (kW)</th><th style={sol}>EAK gerekçesi</th><th style={sol}>Açıklama</th><th>Evre</th><th>İşlem</th></tr></thead>
            <tbody>{o.olaylar.map((ol) => (
              <tr key={ol.id}><td style={sol}>{ol.tur_etiket}</td><td style={{ ...sol, whiteSpace: "nowrap" }}>{saatTr(ol.baslangic)}</td>
                <td style={{ ...sol, whiteSpace: "nowrap" }}>{ol.bitis ? saatTr(ol.bitis) : <span className="soluk">girilmedi</span>}</td>
                <td className="mono" style={{ whiteSpace: "nowrap" }}>{ol.evre === "planli" && !ol.bitis ? "—" : sureTr(ol.baslangic, ol.bitis)}</td><td className="mono" style={{ whiteSpace: "nowrap" }}>{ol.etkilenen_kw != null ? sayiTr(ol.etkilenen_kw, 0) : "tamamı"}</td>
                <td style={sol}>{o.gerekceler.find((g) => g.kod === ol.eak_gerekcesi)?.etiket ?? "—"}</td>
                <td style={{ ...sol, whiteSpace: "normal", minWidth: 160 }}>{ol.neden ?? ((ol.kanit || ol.tur === "acil_kesme" || ol.tur === "talimat_yat" || ol.tur === "talimat_yal") ? "" : "—")}{ol.kanit ? <span className="soluk">{ol.neden ? " · " : ""}belge: {ol.kanit}</span> : null}
                  {ol.tur === "acil_kesme" && (ol.bildirim_zamani ? <span className="soluk">{ol.neden || ol.kanit ? " · " : ""}sona erme bildirimi {saatTr(ol.bildirim_zamani)}{ol.bildirim_gecikme_dk != null ? <> (bitişten {sayiTr(ol.bildirim_gecikme_dk)} dk sonra{ol.bildirim_15dk_asildi ? <span style={{ color: "var(--uyari-metin)" }}>; 15 dk aşıldı</span> : null})</> : null}</span>
                    : <span className="soluk">{ol.neden || ol.kanit ? " · " : ""}sona erme bildirimi girilmedi</span>)}   {/* v2.541 (DK-741) */}
                  {(ol.tur === "talimat_yat" || ol.tur === "talimat_yal") && <span className="soluk">{ol.talimat_mw != null ? `${ol.neden || ol.kanit ? " · " : ""}talimat ${sayiTr(ol.talimat_mw, 1)} MW` : ""}{ol.gerekce_son_gunu ? `${ol.neden || ol.kanit || ol.talimat_mw != null ? " · " : ""}uyulamadıysa gerekçe son günü ${ol.gerekce_son_gunu.split("-").reverse().join(".")}` : ""}</span>}   {/* v2.541 (DK-743) */}</td>
                <td><span className={`rozet rozet-kucuk ${ol.evre === "suruyor" ? "rozet-uyari" : ol.evre === "planli" ? "rozet-ok" : "rozet-notr"}`}>{EVRE[ol.evre]}</span></td>
                <td style={{ whiteSpace: "nowrap" }}>{ol.evre === "suruyor" && <button className="dugme kucuk" disabled={!yaz} title={yaz ? "Bitiş saati olarak şimdiyi yazar; kayıt hesaplarda kalır" : IZLEYICI_IPUCU} onClick={() => bitir(ol)}>Bitir</button>} {ol.tur === "acil_kesme" && !ol.bildirim_zamani && ol.evre !== "planli" && <button className="dugme kucuk" disabled={!yaz} title={yaz ? "Şebeke işletmecisinin «acil durum sona erdi» bildirimi şimdi geldi (LÜY m.21(8))" : IZLEYICI_IPUCU} onClick={() => bildirimGeldi(ol)}>Bildirim geldi</button>} <button className="dugme kucuk" disabled={!yaz} title={yaz ? "Yanlış kaydı hesaplardan çıkarır; silinmez" : IZLEYICI_IPUCU} onClick={() => gecersiz(ol)}>Geçersiz say</button></td></tr>))}</tbody>
          </table></div>)}
      </Kart>
      </div>
    </Sayfa>
  );
}
