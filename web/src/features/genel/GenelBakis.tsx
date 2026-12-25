import { useEffect, useState, type ReactNode } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { api, ayniysaEskisi, bellekten } from "../../api/client";
import type { GbAdim, GbRisk, GenelBakis as GenelBakisT } from "../../api/types";
import type { SayfaId } from "../../shell/Kabuk";
import { HizmetDurumu as Rozet, Kart, Katla, ListeIskeleti, Sayfa, enerjiTr, sayiTr } from "../sayfalar/parcalar";
import { HESAP_DURUMU, TAHMIN_ETIKETI, gunKapsamiNotu, hizmetDurumu } from "../../lib/durum";
import { gucOlcekli, zamanTr, yuzdeTr } from "../../lib/bicim";
import { donemEtiket } from "../../lib/donem";
import { KgupHazirlik } from "../sayfalar/portfoy/KgupHazirlik";   // Faz 3 tur 2 P7: kiracı geneli KGÜP hazırlık kartı (eski Portföy sayfasından)

/** v2.608 (Faz 5 F5-B) — GENEL BAKIŞ: müşterinin ilk ekranı, dört iş sorusu, dört kart. Her değer tek uçtan (/genel-bakis), durum sözcükleri
 *  uçtan (durum sözlüğü); arayüz hesap yapmaz, yalnız biçimler. Her kart: ana değer, dönem, tazelik, kapsam, eylem ve ayrıntı sayfasına bağlantı.
 *  Değer yoksa tire ve neden (sıfır uydurulmaz); tahmini / resmî / senaryo nitelikleri ayrı yazılır; TPYS kabulü her zaman «doğrulanamadı». */

const tlTr = (v: number | null | undefined) => v == null ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(v), 0)}\u00a0TL`;   // UI01 v2: tutar ile «TL» arası bölünmez boşluk (satır sonunda «231.700» / «TL» ayrılmaz)
const saatTr = (iso: string | null | undefined, tz?: string) => iso ? zamanTr(iso, tz ?? "Europe/Istanbul") : "—";   // T4.5-Ek kabul (21.12): tz verilirse santralin dilimi (ölçüm anı), verilmezse piyasa saati «TSİ» (son kontrol, tahmin yayını)
const yasTr = (saat: number | null | undefined) => saat == null ? null : saat < 1 ? "1 saatten yeni" : saat < 48 ? `${sayiTr(Math.round(saat))} saat önce` : `${sayiTr(Math.round(saat / 24))} gün önce`;
const yuzdeIsaretli = (v: number) => yuzdeTr(v, 1, true);   // 16.11: işaret «%»den önce — ortak kural lib/bicim
/** UI01 v2 — kalem dizisi («A · B · C»): kalem ortasından bölünmez («… 24» / «saat», «borç» / «231.700 TL» gibi yetim parça kalmaz) ve ayraç satır başına düşmez.
 *  Kalem içi boşluklar ve ayracın önündeki boşluk bölünmez boşluktur; satır yalnız ayraçtan SONRA kırılır. Boş kalemler atlanır. */
const bolunmez = (m: string) => m.replace(/ /g, "\u00a0");
const kalemler = (...k: (string | null | false | undefined)[]) => k.filter((x): x is string => !!x).map(bolunmez).join("\u00a0· ");
/** UI01 v2: kartın ilk satırı (beklenen üretim) yönetici şeridine taşındı; satırın notu («son tahmin (P50), N saat») kart alt başlığında kalır — değer bir kez, niteliği kayıpsız. */
const tahminNiteligi = (saat: number) => `son tahmin (P50), ${sayiTr(saat)} saat`;
const gunTr = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long" });
const ADIM_AD: Record<string, string> = { tahmin: "Tahmin", hazirlik: "Program dosyası", bildirim: "Bildirim beyanı", kabul: "TPYS kabulü" };
const EKSIK_AD: Record<string, string> = { segment: "piyasa segmenti seçilmedi", uevcb: "UEVÇB kodu girilmedi", kesim_oncesi_tahmin: "teslim saatinden önce verilmiş tahmin yok", bildirim_beyani: "bildirdiğiniz dosya yüklenmedi" };
const PENCERE: Record<string, string> = { erken: "henüz açılmadı", pencere_acik: "açık", gecikti: "geçti" };   // satır başlığı «Bildirim saati» — değer onu yinelemez
/** UI01 (24.12.2026): kart başlıkları soru cümlesinden kurumsal başlığa çekildi — gerçek kart ve iskelet aynı sabiti kullanır (17.11 kuralı sürer). */
const KART_BASLIKLARI = ["Bugünün üretimi", "Yarının programı (KGÜP)", "Açık riskler", "Aylık finansal özet"] as const;
/** UI01: yönetici şeridinin dört ölçüt etiketi — gerçek şerit ve iskelet aynı sabitten. */
const OZET_ETIKET = ["Bugün beklenen", "Yarın programı (KGÜP)", "Aylık finansal etki", "Açık riskler"] as const;

/** UI01 v2 (24.12.2026) — iki uçlu satır: solda etiket ve hemen altında TEK yardımcı not, sağda sağa yaslı değer; `alt` değerin altındaki ikinci satırdır
 *  (durum ya da kırılım). Not ikinci <dd>'dir: okuma sırası etiket → değer → not kalır, yerleşim CSS ızgarasından gelir (.gb .kunye; ≤560 px'te alt alta). */
function Satir({ ad, children, not: n, alt, uyari }: { ad: ReactNode; children: ReactNode; not?: ReactNode; alt?: ReactNode; uyari?: boolean }) {
  return <div><dt>{ad}</dt><dd className={uyari ? "gb-deger kunye-uyari" : "gb-deger"}>{children}{alt && <span className="gb-deger-alt">{alt}</span>}</dd>{n && <dd className="gb-not">{n}</dd>}</div>;
}
/** Ayrıntı sayfasına geçiş düğmesi — modül düzeyinde (render içinde tanımlanan bileşen her çizimde yeniden takılır, odak kaybolur). */
function Ayrinti({ sayfa, ad, git }: { sayfa: string; ad: string; git: (s: SayfaId) => void }) {
  return <button type="button" className="dugme kucuk" onClick={() => git(sayfa as SayfaId)}>{ad}</button>;
}
/** UI01: kart ayağındaki oklu bağlantı («Ayrıntı» satırının yerine). Ok içerik değil süstür: CSS ile çizilir (.gb-ok::after), düğme metni yalnız addır. */
function OkBag({ sayfa, ad, git }: { sayfa: string; ad: string; git: (s: SayfaId) => void }) {
  return <button type="button" className="gb-ok" onClick={() => git(sayfa as SayfaId)}>{ad}</button>;
}
/** UI01: satır içi durum — nokta + sözcük (hap değil). Sözcük ve ton durum sözlüğünden (lib/durum); kartta tek hap başlıktaki rozettir. */
const durumTonu = (durum: string) => { const s = hizmetDurumu(durum).sinif; return s.includes("rozet-kritik") ? "kritik" : s.includes("rozet-uyari") ? "dikkat" : s.includes("rozet-ok") ? "ok" : "notr"; };
function Durum({ durum, etiket }: { durum: string; etiket?: string }) {
  return <span className={`gb-durum gb-durum--${durumTonu(durum)}`}><i aria-hidden="true" />{etiket ?? hizmetDurumu(durum).etiket}</span>;
}
/** UI01: «65,4 MWh» / «4.868.300 TL» → değer ve birim ayrı kesim (şeritte birim küçük yazılır). Biçim enerjiTr / tlTr ile aynıdır; tire tek başına kalır. */
const parca = (m: string): [string, string] => { const i = Math.max(m.lastIndexOf(" "), m.lastIndexOf("\u00a0")); return i > 0 ? [m.slice(0, i), m.slice(i + 1)] : [m, ""]; };   // tlTr birimi bölünmez boşlukla yazar; ikisi de ayraç
function Olcut({ etiket, deger, capa, children }: { etiket: string; deger: string; capa: ReactNode; children?: ReactNode }) {
  const [dg, birim] = parca(deger);
  return <div className="gb-olcut"><div className="gb-olcut-et">{etiket}</div><div className="gb-olcut-dg">{dg}{birim && <small> {birim}</small>}</div><div className="gb-olcut-capa">{capa}</div>{children && <div className="gb-olcut-alt">{children}</div>}</div>;
}
/** UI01: seçili santral kartı ile «Portföy KGÜP durumu» tablosu aynı sözcükle konuşur. Tablo yalnız «15:30 öncesi tahmin var mı» bilgisini taşır
 *  («tahmin hazır»); kart başlığı da önce tahmini söyler, sonra KGÜP dosyasını ve beyanını ekler («KGÜP eksik» / «dosya hazır» / «beyan yüklendi»; kısa tutulur ki dar kartta başlık bölünmesin). Adım durumları ve eksik listesi uçtan gelir;
 *  burada eşik ya da hesap yoktur. Adım yoksa (uygulanmıyor, segment seçilmedi) null döner ve uçtan gelen sözcük yazılır. */
function programOzeti(y: GenelBakisT["yarin"], eksikler: string[]): string | null {
  const a = y.program.adimlar; if (!a) return null;
  const tahmin = a.tahmin.durum === "saglikli" ? "Tahmin hazır" : `Tahmin: ${a.tahmin.etiket.toLocaleLowerCase("tr-TR")}`;
  const dosyaTamam = a.hazirlik.durum === "saglikli" && !eksikler.some((e) => e === "uevcb" || e === "segment");
  return `${tahmin} · ${!dosyaTamam ? "KGÜP eksik" : a.bildirim.durum === "saglikli" ? "beyan yüklendi" : "dosya hazır"}`;
}

/** G4-B (K-A): «açık risk yok» cümlesinin uzlaştırma eki — takip kapalı/plan dışı/doğrulanamadı iken «belgeler yüklü» iddiası yok. */
const MUTABAKAT_OZET: Record<string, string> = { uygulanmiyor: "; uzlaştırma bildirimi bu santralde takip edilmiyor", plan_disi: "; uzlaştırma bildirimi planınıza dâhil değil",
  dogrulanamadi: "; uzlaştırma bildirimi muhatabı doğrulanamadı", veri_bekleniyor: "; uzlaştırma bildirimi henüz beklenmiyor" };
export function GenelBakis({ plantId, git }: { plantId: string; git: (s: SayfaId) => void }) {
  const ds = useDamgaSurumu();
  const [o, setO] = useState<GenelBakisT | null | undefined>(() => bellekten.genelBakis(plantId));   // bayat-önce
  const [hata, setHata] = useState(false);
  const [yenile, setYenile] = useState(0);   // T4 (19.12): yüklenemediğinde «Tekrar dene» aynı santral için isteği yineler
  useEffect(() => {
    let acik = true;   // F5-F inceleme: santral değişince önceki santralın geç yanıtı yenisini ezmesin (Kgup/Tahminler kalıbı)
    setHata(false); setO(bellekten.genelBakis(plantId));
    api.genelBakis(plantId).then((v) => { if (acik) setO((e) => (v ? ayniysaEskisi(e ?? undefined, v) : null)); }, () => { if (acik) setHata(true); });
    return () => { acik = false; };
  }, [plantId, ds, yenile]);
  if (hata && !o) return <Sayfa baslik="Genel bakış"><div className="bos-durum" role="alert"><div className="bos-bas">Genel bakış sunucudan alınamadı</div><p>Bağlantı kurulamadı ya da yanıt gelmedi; bağlantınızı denetleyip sayfayı yenileyin.</p><button type="button" className="dugme kucuk" onClick={() => { setHata(false); setYenile((n) => n + 1); }}>Tekrar dene</button></div></Sayfa>;
  if (o === null) return <Sayfa baslik="Genel bakış"><p className="soluk">Genel bakış bu kipte yok.</p></Sayfa>;
  if (o === undefined) return genelCerceve();   // 17.11: dört soru başlığı anında; 18.11 yükleme düzeltmesi: aynı <Sayfa> kökü, gerçek satır etiketleri
  const b = o.bugun, y = o.yarin, r = o.riskler, f = o.finans;
  const git_ = (s: string) => git(s as SayfaId);
  // UI01: aynı cümle şeritte ve kartta bir kez kurulur (iki yerde yazılınca biri geride kalır)
  const bKapsam = gunKapsamiNotu(b.beklenen_kapsam), yKapsam = gunKapsamiNotu(y.beklenen_kapsam);
  const olcumYok = b.olcum.son ? "bugünün ölçümü henüz gelmedi" : "bugün için geçerli ölçüm alınmadı";
  // 15.11: bildirim saati henüz açılmadıysa «beyan yok» eksik değil, ritimdir (sözlük veri_bekleniyor) — «Bildirim beyanı» satırı zaten söyler
  const eksikler = y.program.eksik.filter((e) => !(e === "bildirim_beyani" && y.program.pencere?.durum === "erken"));
  const pen = y.program.pencere;
  const penNot = pen?.durum ? `bildirim saati ${PENCERE[pen.durum] ?? pen.durum}${pen.dakika_kaldi ? `, ${sayiTr(pen.dakika_kaldi)} dk kaldı` : ""}` : null;
  const guc = gucOlcekli(o.santral.kapasite_kwp);
  const ilkRisk = r.liste[0];
  // UI01: finans kartının eylemi risk listesindeki uzlaştırma maddesiyle aynı cümleyse ayrıntı bir kez («Açık riskler») yazılır; burada kısa not + bağlantı kalır
  const ayniRisk = f.eylem ? r.liste.find((x) => x.kod === "mutabakat" && x.ayrinti === f.eylem) : undefined;
  // UI01 v2: finans kartının alt başlığı — dönem · hesap durumu, nitelik · hesap anı (kalkan «Tahmini finansal etki, net» satırının notu; tutar şeritte). Hesaplanamıyorsa yalnız dönem
  const fs = f.son_sonuc;
  const finansAlt = !fs ? "kayıtlı sonuç yok" : f.hesaplanamiyor ? `son kayıtlı dönem: ${donemEtiket(fs.donem_kodu)}`
    : kalemler(donemEtiket(fs.donem_kodu), [fs.hesap_durumu ? HESAP_DURUMU[fs.hesap_durumu]?.etiket ?? fs.hesap_durumu : null, fs.nitelik_ad].filter(Boolean).join(", "), saatTr(fs.hesap_zamani));
  const saatOran = b.beklenen_saat > 0 ? Math.min(100, Math.round((b.gerceklesen_saat / b.beklenen_saat) * 100)) : null;
  return (
    <Sayfa baslik="Genel bakış" alt={`${o.santral.ad}: bugünkü üretim, yarının programı, açık riskler ve finansal durum.`}
      sag={<span className="dugme-sira">{o.santral.santral_turu === "sanal_test" && <span className="rozet rozet-notr" title="Sanal test santralı: ölçüm tazeliği izlenmez; tahmin ve karne hesapları değişmez">{o.santral.santral_turu_etiketi}</span>}{o.santral.veri_turu && o.santral.veri_turu !== "canli" && <span className="rozet rozet-kucuk rozet-notr" title="Veri türü beyanı (yalnız etiket)">{o.santral.veri_turu_etiketi}</span>}<Rozet durum={o.genel.durum} etiket={o.genel.etiket} />
        {/* UI01: «son kontrol» görünür yüzeyde bir kez (üst durum şeridi); bu sayfanın hesap anı ipucunda kalır. Çip seçili santral bağlamını söyler */}
        <span className="cip" title={`son kontrol ${saatTr(o.zaman)}`}>Seçili santral · {guc[0]} {guc[1]}</span></span>}>
      <div className="gb" key="gb">
      {o.santral.tz_uyari && <p className="t-ikincil" style={{ color: "var(--uyari-metin)", margin: "0 0 12px" }}>{o.santral.tz_uyari.metin}</p>}   {/* Faz 0 P0-02 (20.11): koordinat–dilim uyumsuzluğu */}
      {/* T4 (19.12, dış inceleme F4): 375 px'te eylem gerektiren ilk madde sayfanın ~1.700 px altında kalıyordu; dar ekranda (≤900 px, CSS) risk listesinin ilk maddesi başlığın hemen altında.
          Veri sunucunun sıraladığı liste (eylem gerektirenler önce); yeni mantık/eşik yok. */}
      {r.liste.length > 0 && (r.durum === "dikkat" || r.durum === "kritik") && (() => { const x = r.liste[0]; return (
        <div className="gb-oncelik" role="status">
          <div className="gb-oncelik-ust"><Rozet durum={x.durum} kucuk /><span className="gb-oncelik-adet">{r.adet > 1 ? `eylem gerektiren ilk madde · +${sayiTr(r.adet - 1)} madde daha` : "eylem gerektiren madde"}</span></div>
          <div className="gb-oncelik-govde"><button type="button" className="plat-baglanti gb-oncelik-baslik" onClick={() => git_(x.baglanti)}>{x.baslik}</button>
            {x.ayrinti && <span className="kunye-not">{x.ayrinti}{x.zaman ? `\u00a0· ${bolunmez(saatTr(x.zaman))}` : ""}</span>}</div>
          <button type="button" className="dugme kucuk" onClick={() => git_(x.baglanti)}>İncele</button></div>); })()}
      {/* UI01 — yönetici şeridi: dört ölçüt TEK yüzeyde, ince ayraçlı (dört ayrı kart değil). Her hücre: değer + çapa + dönem + birim. Değerlerin hepsi
          /genel-bakis alanlarıdır; arayüz hesap yapmaz. UI01 v2: ilk üç değer YALNIZ burada yazılır — aşağıdaki kartların ilk satırında yinelenmez. */}
      <div className="gb-ozet" role="group" aria-label="Özet" key="ozet">
        <Olcut etiket={OZET_ETIKET[0]} deger={enerjiTr(b.beklenen_kwh)} capa={bKapsam ?? (b.beklenen_kwh == null ? b.neden : `bugün · son tahmin, ${sayiTr(b.beklenen_saat)} saat`)}>
          {b.gerceklesen_kwh == null ? olcumYok : `gerçekleşen ${enerjiTr(b.gerceklesen_kwh)}${b.sapma_pct == null ? "" : ` · sapma ${yuzdeIsaretli(b.sapma_pct)}`}`}</Olcut>
        <Olcut etiket={OZET_ETIKET[1]} deger={enerjiTr(y.beklenen_kwh)} capa={yKapsam ?? (y.beklenen_kwh == null ? "son tahmin yarını kapsamıyor" : `${gunTr(y.donem)} · yarın beklenen`)}>
          <Durum durum={y.durum} etiket={programOzeti(y, eksikler) ?? y.etiket} /></Olcut>
        <Olcut etiket={OZET_ETIKET[2]} deger={f.hesaplanamiyor || !f.son_sonuc ? "—" : tlTr(f.son_sonuc.tutar_tl)} capa={f.hesaplanamiyor ?? (f.son_sonuc ? `${donemEtiket(f.son_sonuc.donem_kodu)} · tahmini, net` : "kayıtlı sonuç yok")}>
          {!f.hesaplanamiyor && f.son_sonuc && f.son_sonuc.alacak_tl != null && f.son_sonuc.borc_tl != null && kalemler(`alacak ${tlTr(f.son_sonuc.alacak_tl)}`, `borç ${tlTr(f.son_sonuc.borc_tl)}`)}</Olcut>
        <Olcut etiket={OZET_ETIKET[3]} deger={`${sayiTr(r.adet)} madde`} capa={<>seçili santralde{r.kiraci && r.kiraci.santral > 1 && <> · portföyde kritik {sayiTr(r.kiraci.kritik)}, dikkat {sayiTr(r.kiraci.dikkat)} santral</>}</>}>
          {ilkRisk ? <button type="button" className="gb-ok" onClick={() => git_(ilkRisk.baglanti)}>{ilkRisk.baslik}</button> : "eylem gerektiren madde yok"}</Olcut>
      </div>
      <div className="ızgara-genel" key="izgara">
        {/* 1 — bugün */}
        {/* UI01 v2: «Beklenen üretim» satırı kalktı — değer yönetici şeridinin ilk hücresinde (aynı alan, aynı neden/kapsam notu); satırın «son tahmin (P50), N saat» notu alt başlıkta. Kart operasyon kırılımıyla başlar */}
        <Kart className="gb-kart" baslik={KART_BASLIKLARI[0]} alt={kalemler(gunTr(b.donem), b.beklenen_kwh != null && !bKapsam && tahminNiteligi(b.beklenen_saat))} sag={<Rozet durum={b.durum} etiket={b.etiket} />}>
          <dl className="kunye">
            <Satir ad="Bugüne kadar gerçekleşen" not={b.gerceklesen_kwh == null ? olcumYok : `${sayiTr(b.gerceklesen_saat)} ölçülmüş saat`}>
              <span className="kunye-sayi">{b.gerceklesen_kwh == null ? "—" : enerjiTr(b.gerceklesen_kwh)}</span></Satir>
            <Satir ad="Sapma" not={b.sapma_pct == null ? (b.sapma_not ?? "üretim sapması henüz hesaplanamıyor") : `gerçekleşen − beklenen, aynı ${sayiTr(b.ortak_saat)} saat`}>
              <span className="kunye-sayi">{b.sapma_pct == null ? "—" : yuzdeIsaretli(b.sapma_pct)}</span></Satir>
            <Satir ad="Tahmin yayını" not={b.tahmin.etiket ? TAHMIN_ETIKETI[b.tahmin.etiket] ?? b.tahmin.etiket : null} alt={<Durum durum={b.tahmin.durum} />}>
              <span className="kunye-sayi">{saatTr(b.tahmin.yayin)}</span></Satir>
            <Satir ad="Son ölçüm" not={b.olcum.son ? yasTr(b.olcum.yas_saat) : "geçerli ölçüm yok"} alt={<Durum durum={b.olcum.durum} />}><span className="kunye-sayi">{saatTr(b.olcum.son, o.santral.tz)}</span></Satir>
          </dl>
          {/* UI01: /genel-bakis saatlik seri taşımaz (yalnız gün toplamları ve saat sayıları) → gün içi eğri ÇİZİLMEZ. Yerine saat sayılarının özeti:
              tahminin kapsadığı saatlerin kaçı ölçüldü (mavi = tahmin, amber = gerçekleşen ölçüm). Oran yalnız çubuğun boyudur; sayı olarak yazılmaz. */}
          {saatOran != null && <div className="gb-saat">
            <div className="gb-saat-bas">Saatlik durum</div>
            <div className="gb-saat-cubuk" role="img" aria-label={`Tahminin kapsadığı ${sayiTr(b.beklenen_saat)} saatin ${sayiTr(b.gerceklesen_saat)} saati ölçüldü`}><i style={{ width: `${saatOran}%` }} /></div>
            <dl className="gb-saat-liste"><div><dt><i className="gb-saat-tahmin" aria-hidden="true" />Tahmin</dt><dd>{sayiTr(b.beklenen_saat)} saat</dd></div>
              <div><dt><i className="gb-saat-olcum" aria-hidden="true" />Ölçülen</dt><dd>{sayiTr(b.gerceklesen_saat)} saat</dd></div>
              <div><dt>Karşılaştırılan</dt><dd>{sayiTr(b.ortak_saat)} saat</dd></div></dl></div>}
          {b.eylem && <div className="gb-uyari" role="note"><span><b>Eylem:</b> {b.eylem}</span>{b.olcum.durum !== "saglikli" && <span className="dugme-sira"><Ayrinti sayfa="veri" ad="Veri yükleme" git={git} /><Ayrinti sayfa="santralim" ad="Santral ayarları" git={git} /></span>}</div>}   {/* T4: ölçüm yokken mevcut sayfalara yönlendirme */}
          <div className="gb-ayak"><OkBag sayfa={b.baglanti} ad="Saatlik grafiği aç" git={git} /></div>
        </Kart>
        {/* 2 — yarın */}
        {/* UI01: başlıkta TEK rozet; sözcük programOzeti (tablodaki «tahmin hazır» ile aynı sözlük). «Program hazır» toptan iddiası kalktığı için başlıktaki ikinci
            «TPYS kabulü doğrulanamadı» rozeti de kalktı — TPYS kabulü kendi adımında ve dipnotta her zaman yazılır. */}
        {/* UI01 v2: «Yarın beklenen» satırı kalktı — değer şeridin ikinci hücresinde; satırın notu alt başlıkta. Program adımları düz satır değil, dört adımlı süreç şeridi
            (.gb-adimlar): solda durum renginde düğüm ve düğümleri bağlayan 1 px çizgi, ortada adım adı + tek teknik not, sağda kısa durum sözcüğü. Adım durumu, sözcüğü ve notu
            uçtan gelir; düğümün rengi durum sözlüğündeki tondur (Durum ile aynı işlev). Adım yoksa (uygulanmıyor / segment seçilmedi) iki uçlu satırlar aynen yazılır. */}
        <Kart className="gb-kart" baslik={KART_BASLIKLARI[1]} alt={kalemler(gunTr(y.donem), y.beklenen_kwh != null && !yKapsam && tahminNiteligi(y.beklenen_saat))} sag={<Rozet durum={y.durum} etiket={programOzeti(y, eksikler) ?? y.etiket} />}>
          {y.program.durum !== "uygulanmiyor" && y.program.adimlar
            ? <ol className="gb-adimlar">
              {(Object.entries(y.program.adimlar) as [string, GbAdim][]).map(([k, a]) => {
                // kabul: neden («PVQuant'tan doğrulanamaz») kart dipnotunda; beyan: zaman damgası nedenden bilgilendirici; «Bildirim saati» ayrı satır değil, beyan adımının notu
                const n = [a.surum != null ? `sürüm ${sayiTr(a.surum)}` : null,
                  k === "bildirim" && a.en_yeni_kayit ? `müşteri dosyası · ${saatTr(a.en_yeni_kayit)}` : k === "kabul" ? null : a.neden, k === "bildirim" ? penNot : null].filter(Boolean).join(" · ");
                return (
                  <li key={k} className={`gb-adim gb-adim--${durumTonu(a.durum)}`}><i aria-hidden="true" />
                    <div className="gb-adim-govde"><span className="gb-adim-ad">{ADIM_AD[k] ?? k}</span>{n && <span className="gb-not">{n}</span>}</div>
                    <span className="gb-adim-durum">{a.etiket}</span></li>); })}
            </ol>
            : <dl className="kunye">
              {y.program.durum === "uygulanmiyor" ? <Satir ad="Program bildirimi" not={y.program.neden}>Uygulanmıyor</Satir>
                : <><Satir ad="Program bildirimi" not={y.program.neden} uyari>{y.program.etiket}</Satir>
                  {penNot && <Satir ad="Bildirim saati" not={pen?.dakika_kaldi ? `${sayiTr(pen.dakika_kaldi)} dk kaldı` : null}>{PENCERE[pen?.durum ?? ""] ?? pen?.durum}</Satir>}</>}
            </dl>}
          {/* UI01: «Eksikler» ve «Eylem» iki ayrı satır + rozet yığını yerine TEK uyarı şeridi */}
          {(eksikler.length > 0 || y.eylem) && <div className="gb-uyari" role="note"><span>{eksikler.length > 0 && <><b>Eksik:</b> {eksikler.map((e) => EKSIK_AD[e] ?? e).join("; ")}. </>}{y.eylem && <><b>Eylem:</b> {y.eylem}</>}</span></div>}
          <p className="gb-dip">{y.not_}</p>
          <div className="gb-ayak"><OkBag sayfa={y.baglanti} ad="KGÜP dosyasına git" git={git} /></div>
        </Kart>
        {/* 3 — riskler */}
        <Kart className="gb-kart" baslik={KART_BASLIKLARI[2]} alt={r.adet ? `bu santralde ${sayiTr(r.adet)} madde, eylem gerektirenler önce` : "bu santralde eylem gerektiren madde yok"} sag={<Rozet durum={r.durum} etiket={r.etiket} />}>
          {r.liste.length === 0 ? <div className="bos-durum"><div className="bos-bas">Açık risk yok.</div>
              {/* T4 (19.12, dış inceleme F2): «Ölçüm güncel» sabit yazılıyordu; ölçüm yokken de görünüyordu. Cümle «Bugün» kartının ölçüm durumundan kurulur; alarm/olay cümlesi ayrı. */}
              <p>{b.olcum.durum === "saglikli" ? `Ölçüm güncel (son ölçüm ${saatTr(b.olcum.son, o.santral.tz)})` : b.olcum.son ? `Ölçüm ${b.olcum.etiket} (son ölçüm ${saatTr(b.olcum.son, o.santral.tz)})` : "Bugün için geçerli ölçüm alınmadı"}; okunmamış alarm ve süren olay yok{MUTABAKAT_OZET[r.mutabakat_durum ?? ""] ?? (r.mutabakat_durum === "saglikli" ? ", uzlaştırma belgeleri yüklü" : "")}.</p>
              {b.olcum.durum !== "saglikli" && <p>Üretim sapması ölçüm gelmeden hesaplanamaz; veri bağlantınızı kontrol edin ya da geçmiş üretim verisi yükleyin. <button type="button" className="plat-baglanti" onClick={() => git_("veri")}>Veri yükleme</button></p>}</div>
            : <ul className="tanim-listesi risk-listesi">
              {r.liste.map((x: GbRisk, i) => (
                <li key={`${x.kod}-${i}`}><Durum durum={x.durum} /><div><button type="button" className="plat-baglanti risk-baslik" onClick={() => git_(x.baglanti)}>{x.baslik}</button>
                  {x.ayrinti && <span className="kunye-not">{x.ayrinti}{x.zaman ? `\u00a0· ${bolunmez(saatTr(x.zaman))}` : ""}</span>}</div></li>))}
            </ul>}
          {r.kiraci && r.kiraci.santral > 1 && <p className="kunye-dip">
            Portföy ({sayiTr(r.kiraci.santral)} santral): ölçümü eksik ya da gecikmiş {sayiTr(r.kiraci.olcum_gecikmis)} santral; genel durumu kritik {sayiTr(r.kiraci.kritik)}, dikkat gerektiren {sayiTr(r.kiraci.dikkat)} santral.</p>}
          <p className="gb-dip">{r.not_}</p>
          {/* Kuruluş geneli bağlantısı veriden gelen kimlikle gider (App'te çözülür); düğme biçimi F2_02 bekçisinin sabitlediği biçimdir — yalnız yeri ayağa taşındı */}
          {r.kiraci && r.kiraci.santral > 1 && <div className="gb-ayak"><button type="button" className="gb-ok" onClick={() => git_(r.kiraci!.baglanti)}>Portföy</button></div>}
        </Kart>
        {/* 4 — finans */}
        {/* UI01 v2: «Tahmini finansal etki, net» satırı kalktı — tutar şeridin üçüncü hücresinde («tahmini, net» niteliğiyle); satırın notu (hesap durumu, nitelik, hesap anı)
            alt başlıkta tek satır. Hesaplanamıyorsa uyarı satırı kartta kalır. EPİAŞ satırı: solda başlık + tek kısa kalem satırı, sağda net tutar ve altında alacak · borç + durum. */}
        <Kart className="gb-kart" baslik={KART_BASLIKLARI[3]} alt={finansAlt} sag={<Rozet durum={f.durum} etiket={f.etiket} />}>
          <dl className="kunye">
            {f.hesaplanamiyor && <Satir ad="Tahmini finansal etki" not={f.hesaplanamiyor} uyari>Hesaplanamıyor</Satir>}
            <Satir ad="EPİAŞ bildirimi" not={f.epias ? kalemler(`${f.epias.surum_etiket}, ${donemEtiket(f.epias.donem)}`, "resmî belge", `${sayiTr(f.epias.kalem)} kalem`) : "bu santral için yüklenmiş bildirim yok"}
              alt={f.epias && <><span>{kalemler(`alacak ${tlTr(f.epias.alacak_tl)}`, `borç ${tlTr(f.epias.borc_tl)}`)}</span>{f.epias.resmi_durum === "dogrulanmadi" && <Durum durum="dogrulanamadi" etiket="uzlaştırma doğrulanmadı" />}</>}>
              <span className="kunye-sayi">{f.epias ? tlTr(f.epias.net_tl) : "—"}</span></Satir>
            {/* sağdaki tutar ortancadır: «orta senaryo (ortanca)» niteliği tutarın hemen altında; aralık ve ufuk solda tek satır */}
            {f.son_sonuc?.maruziyet && <Satir ad="Önümüzdeki günler (senaryo)" alt="orta senaryo (ortanca)" not={kalemler(`temkinli ${tlTr(f.son_sonuc.maruziyet.aralik_tl.p25)}`, `iyimser ${tlTr(f.son_sonuc.maruziyet.aralik_tl.p75)}`, f.son_sonuc.maruziyet.ufuk?.gun ? `${sayiTr(f.son_sonuc.maruziyet.ufuk.gun)} gün` : null)}>
              <span className="kunye-sayi">{tlTr(f.son_sonuc.maruziyet.aralik_tl.p50)}</span></Satir>}
          </dl>
          {f.eylem && <div className="gb-uyari" role="note"><span>{ayniRisk ? <>{ayniRisk.baslik}; ayrıntı «{KART_BASLIKLARI[2]}» kartında.</> : <><b>Eylem:</b> {f.eylem}</>}</span>
            <span className="dugme-sira"><Ayrinti sayfa="mutabakat" ad="Belgeyi yükle" git={git} /></span></div>}
          <p className="gb-dip">{f.not_}</p>
          {/* T4 (19.12, dış inceleme): iki sayfadaki tutarların kapsamı farklıdır; eşitlenmez, açıklanır. UI01: açıklama silinmedi, tek satırlık başlığın altına katlandı */}
          {f.son_sonuc && <Katla ozet="Bu tutar Mutabakat sayfasındaki netle neden aynı değil?" className="gb-katla"><p>Bu tutar Finansal etki sayfasındaki dönem toplamıdır (hesaba giren tüm kalemler); Mutabakat sayfasındaki net yalnız EPİAŞ bildirimiyle karşılaştırılan dengesizlik ve KÜPST kalemlerini kapsar. İki tutar aynı olmak zorunda değildir.</p></Katla>}
          <div className="gb-ayak"><OkBag sayfa={f.baglanti} ad="Finansal etkiyi aç" git={git} /><OkBag sayfa="mutabakat" ad="Mutabakat" git={git} /></div>
        </Kart>
      </div>
      <KgupHazirlik />
      </div>
    </Sayfa>
  );
}

/** 17.11 Genel bakış hız turu → 18.11 yükleme düzeltmesi — yükleme çerçevesi: dört kart gerçek başlıklarıyla ANINDA. Düz işlev (bileşen değil): içerikle aynı <Sayfa>
 *  kökü ve aynı dört Kart konumu → veri gelince kartlar yerinde kalır, yalnız gövdeler değişir (önceden ayrı bileşen kökü: 24 kök değişimi, CLS 0,105). Sayı göstermez; hareket yok.
 *  UI01 v2 (24.12.2026): iskelet gerçek satır yapısıyla BİREBİR — iki uçlu satırlar aynı bileşenden (Satir), adım şeridi, saatlik durum, dipnot ve ayak aynı sınıflardan kurulur;
 *  değer, not ve durum çubuktur. Satır boyu yapıdan gelir, elle ayarlanmaz: yapı değişirse iskelet de değişir. Veriye bağlı parçalar (uyarı şeridi, risk sayısı) iskelette yoktur. */
const ISKELET_SATIR: readonly (readonly (string | null)[])[] = [
  ["Bugüne kadar gerçekleşen", "Sapma", "Tahmin yayını", "Son ölçüm"],   // UI01 v2: «Beklenen üretim» yönetici şeridinde (kartta satır yok)
  [null, null, null, null],   // program adımları (adım şeridi): adlar segmente göre değişir
  [],   // risk listesi
  ["EPİAŞ bildirimi", null],   // UI01 v2: «Tahmini finansal etki, net» şeritte; ikinci satır senaryo (veriye bağlı etiket)
];
/** Değerin altındaki satır sayısı (durum / kırılım) — gerçek satırla aynı: tahmin yayını ve son ölçümde durum, EPİAŞ'ta kırılım + durum, senaryoda nitelik. */
const ISKELET_ALT: readonly (readonly number[])[] = [[0, 0, 1, 1], [], [], [2, 1]];
const CUBUK = (genislik: number | string) => <span className="iskelet-alan iskelet-cubuk" style={{ width: genislik }} />;
const ROZET_ISK = <span className="iskelet-alan iskelet-cubuk rozet-bicimi" style={{ width: 92, alignSelf: "center" }} aria-hidden="true" />;   // ortalı: taban çizgisine oturunca başlığı 1,5 px uzatıyordu (ölçüldü)
const satirIskeleti = (k: number) => (
  <dl className="kunye" aria-hidden="true">
    {ISKELET_SATIR[k].map((e, i) => (
      <Satir key={e ?? i} ad={e ?? CUBUK(148)} not={CUBUK(i % 2 ? "46%" : "62%")} alt={ISKELET_ALT[k][i] > 0 ? Array.from({ length: ISKELET_ALT[k][i] }, (_, j) => <span key={j}>{CUBUK(j ? 132 : 164)}</span>) : undefined}>
        <span className="kunye-sayi">{CUBUK(i % 2 ? 72 : 104)}</span></Satir>))}
  </dl>);
const dipIskeleti = <p className="gb-dip" aria-hidden="true">{CUBUK("94%")} {CUBUK("58%")}</p>;
const ayakIskeleti = <div className="gb-ayak" aria-hidden="true"><span className="gb-ayak-isk">{CUBUK(132)}</span></div>;
function genelCerceve() {
  const govde = (k: number) => k === 0 ? <>{satirIskeleti(0)}
      <div className="gb-saat" aria-hidden="true"><div className="gb-saat-bas">Saatlik durum</div><div className="gb-saat-cubuk iskelet-alan" />
        <dl className="gb-saat-liste">{[96, 104, 148].map((g) => <div key={g}><dd>{CUBUK(g)}</dd></div>)}</dl></div>
      {ayakIskeleti}</>
    : k === 1 ? <><ol className="gb-adimlar" aria-hidden="true">
        {ISKELET_SATIR[1].map((_, i) => <li key={i} className="gb-adim"><i className="iskelet-alan" />
          <div className="gb-adim-govde"><span className="gb-adim-ad">{CUBUK(i % 2 ? 124 : 84)}</span>{i < 3 && <span className="gb-not">{CUBUK(i === 2 ? "78%" : "44%")}</span>}</div>
          <span className="gb-adim-durum">{CUBUK(i < 2 ? 56 : 104)}</span></li>)}</ol>
      {dipIskeleti}{ayakIskeleti}</>
    : k === 2 ? <><ListeIskeleti satir={3} rozetli />{dipIskeleti}{ayakIskeleti}</>
    : <>{satirIskeleti(3)}{dipIskeleti}<div className="gb-katla gb-katla-isk" aria-hidden="true">{CUBUK("52%")}</div>{ayakIskeleti}</>;
  const kart = (k: number) => (
    <Kart className="gb-kart" baslik={KART_BASLIKLARI[k]} alt={"\u00a0"} sag={ROZET_ISK}>
      {govde(k)}
    </Kart>);
  return (
    <Sayfa baslik="Genel bakış" alt="Bugünkü üretim, yarının programı, açık riskler ve finansal durum yükleniyor…"
      /* UI01 v2: başlığın sağındaki rozet + çip iskelette de yer tutar — ≤560 px'te alt satıra iner; yokken veri gelince sayfa 47 px aşağı kayıyordu (ölçüldü: 26,3 px hap + 20 px aralık) */
      sag={<span className="dugme-sira" aria-hidden="true">{[120, 180].map((g) => <span key={g} className="iskelet-alan iskelet-cubuk rozet-bicimi" style={{ width: g, height: 26.3 }} />)}</span>}>
      <div className="gb" key="gb">
      {/* UI01: yönetici şeridi gerçek etiketleriyle anında; değer ve alt satırlar çubuk (gerçek şeritle aynı hücre yüksekliği) */}
      <div className="gb-ozet" key="ozet" aria-hidden="true">
        {OZET_ETIKET.map((e) => <div className="gb-olcut" key={e}><div className="gb-olcut-et">{e}</div><div className="gb-olcut-dg"><span className="iskelet-alan iskelet-cubuk" style={{ width: "54%", height: 26 }} /></div>
          <div className="gb-olcut-capa"><span className="iskelet-alan iskelet-cubuk" style={{ width: "78%" }} /></div><div className="gb-olcut-alt"><span className="iskelet-alan iskelet-cubuk" style={{ width: "62%" }} /></div></div>)}
      </div>
      <div className="ızgara-genel" key="izgara">
        {kart(0)}
        {kart(1)}
        {kart(2)}
        {kart(3)}
      </div>
      <span className="gorsel-gizli" role="status" aria-live="polite">Genel bakış yükleniyor…</span>
      </div>
    </Sayfa>
  );
}
