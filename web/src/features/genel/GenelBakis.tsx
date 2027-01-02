import { useEffect, useState, type ReactNode } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { api, ayniysaEskisi, bellekten } from "../../api/client";
import type { GbAdim, GbRisk, GenelBakis as GenelBakisT } from "../../api/types";
import type { SayfaId } from "../../shell/Kabuk";
import { HizmetDurumu, Sayfa, SinifIsaretSatiri, enerjiTr, sayiTr } from "../sayfalar/parcalar";
import { sinifIsareti } from "../../lib/santralSinifi";   // YH-013
import { AdimHatti } from "../../ui/AdimHatti";
import { bildirimSaatiNotuGerekli, programOzetiEki, yarinProgramSayisi } from "../../lib/kgupProgram";   // YH-032: «Yarın programı» sayısı KGÜP sayfasıyla aynı gövdeden
import { Dugme } from "../../ui/Dugme";
import { Durum as DurumNoktasi, OzetBandi, OzetOlcut, type DurumTonu } from "../../ui/Ozet";
import { Bolum, Dipnot, OkBaglanti, RaporYapragi } from "../../ui/Rapor";
import { Rozet as DurumEtiketi, type RozetTonu } from "../../ui/Rozet";
import { Tablo } from "../../ui/Tablo";
import { HESAP_DURUMU, TAHMIN_ETIKETI, gunKapsamiNotu, hizmetDurumu } from "../../lib/durum";
import { gucOlcekli, zamanTr, yuzdeTr } from "../../lib/bicim";
import { donemAdresi, donemEtiket } from "../../lib/donem";
import { KgupHazirlik } from "../sayfalar/portfoy/KgupHazirlik";   // Faz 3 tur 2 P7: kiracı geneli KGÜP durumu (eski Portföy sayfasından); raporun son bölümü

/** v2.608 (Faz 5 F5-B) — GENEL BAKIŞ: müşterinin ilk ekranı, dört iş sorusu. Her değer tek uçtan (/genel-bakis), durum sözcükleri uçtan (durum sözlüğü);
 *  arayüz hesap yapmaz, yalnız biçimler. Değer yoksa tire ve neden (sıfır uydurulmaz); tahmini / resmî / senaryo nitelikleri ayrı yazılır; TPYS kabulü her
 *  zaman «doğrulanamadı».
 *  Solargis PDF standardı (26.12.2026, onaylı prototip v4) — YALNIZ SUNUM: 2 × 2 kart ızgarası kalktı. Sayfa tek rapor yaprağıdır (ui/Rapor); bölümler tam
 *  genişlikte ve şu sırayla dizilir: özet bandı → Bugün → Yarın (KGÜP) → Açık riskler → Aylık finansal özet → Portföy KGÜP durumu. Bölüm kutu değildir:
 *  tipografik başlık + sağda durum etiketi, güçlü üst kuralla başlayan içerik, altında kutusuz not satırı (dipnot solda, oklu bağlantılar sağda).
 *  Uç çağrısı, koşullar, sözcükler, ipuçları ve gezinme hedefleri değişmedi. Yerleşim: genelBakis.css (.ui.gbr); ortak görünüş: ui/ui.css. */

const tlTr = (v: number | null | undefined) => v == null ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(v), 0)}\u00a0TL`;   // UI01 v2: tutar ile «TL» arası bölünmez boşluk (satır sonunda «231.700» / «TL» ayrılmaz)
const saatTr = (iso: string | null | undefined, tz?: string) => iso ? zamanTr(iso, tz ?? "Europe/Istanbul") : "—";   // T4.5-Ek kabul (21.12): tz verilirse santralin dilimi (ölçüm anı), verilmezse piyasa saati «TSİ» (son kontrol, tahmin yayını)
const yasTr = (saat: number | null | undefined) => saat == null ? null : saat < 1 ? "1 saatten yeni" : saat < 48 ? `${sayiTr(Math.round(saat))} saat önce` : `${sayiTr(Math.round(saat / 24))} gün önce`;
const yuzdeIsaretli = (v: number) => yuzdeTr(v, 1, true);   // 16.11: işaret «%»den önce — ortak kural lib/bicim
/** UI01 v2 — kalem dizisi («A · B · C»): kalem ortasından bölünmez («… 24» / «saat», «borç» / «231.700 TL» gibi yetim parça kalmaz) ve ayraç satır başına düşmez.
 *  Kalem içi boşluklar ve ayracın önündeki boşluk bölünmez boşluktur; satır yalnız ayraçtan SONRA kırılır. Boş kalemler atlanır. */
const bolunmez = (m: string) => m.replace(/ /g, "\u00a0");
const kalemler = (...k: (string | null | false | undefined)[]) => k.filter((x): x is string => !!x).map(bolunmez).join("\u00a0· ");
/** UI01 v2: beklenen üretim yalnız özet bandında yazılır; niteliği («son tahmin (P50), N saat») bölüm başlığının yanındaki açıklamada kalır — değer bir kez, niteliği kayıpsız. */
const tahminNiteligi = (saat: number) => `son tahmin (P50), ${sayiTr(saat)} saat`;
const gunTr = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long", weekday: "long" });
const ADIM_AD: Record<string, string> = { tahmin: "Tahmin", hazirlik: "Program dosyası", bildirim: "Bildirim beyanı", kabul: "TEİAŞ teyidi" };   // 2-C (YH-046): «TPYS kabulü» → resmî ad «TEİAŞ teyidi» (anahtar `kabul` sözleşmedir, değişmez)
const EKSIK_AD: Record<string, string> = { segment: "piyasa segmenti seçilmedi", uevcb: "UEVÇB kodu girilmedi", kesim_oncesi_tahmin: "teslim saatinden önce verilmiş tahmin yok", bildirim_beyani: "bildirdiğiniz dosya yüklenmedi" };
const PENCERE: Record<string, string> = { erken: "henüz açılmadı", pencere_acik: "açık", gecikti: "geçti" };   // sütun başlığı «Bildirim saati» — değer onu yinelemez
/** UI01 (24.12.2026): başlıklar soru cümlesinden kurumsal başlığa çekildi — gerçek bölüm ve iskelet aynı sabiti kullanır (17.11 kuralı sürer). */
const KART_BASLIKLARI = ["Bugünün üretimi", "Yarının programı (KGÜP)", "Açık riskler", "Aylık finansal özet"] as const;
/** Bölüm kimlikleri (başlık bağlantısı: aria-labelledby) — gerçek bölüm ve iskelet aynı sabitten: veri gelince bölüm yerinde kalır. */
const BOLUM_KIMLIK = ["gbr-bugun", "gbr-yarin", "gbr-risk", "gbr-finans"] as const;
/** UI01: özet bandının dört ölçüt etiketi — gerçek bant ve iskelet aynı sabitten. */
const OZET_ETIKET = ["Bugün beklenen", "Yarın programı (KGÜP)", "Aylık finansal etki", "Açık riskler"] as const;

/** Ad–değer hücresi: ad, değer, hemen altında TEK not, sonra değerin ek satırları (`alt`: kırılım ya da durum). Okuma sırası ad → değer → not → ek satır;
 *  yerleşim hücrenin bulunduğu listeden gelir (genelBakis.css: .gbr-rakamlar iki büyük sayı, .gbr-meta ad · değer · durum satırı, .gbr-sutunlar çok sütunlu bant).
 *  `sakin`: değer sayı değil durum sözcüğüdür, gövde puntosunda yazılır. */
function Satir({ ad, children, not: n, alt, sakin }: { ad: ReactNode; children: ReactNode; not?: ReactNode; alt?: ReactNode; sakin?: boolean }) {
  return <div><dt>{ad}</dt><dd className={sakin ? "gbr-deger sakin" : "gbr-deger"}>{children}</dd>{n && <dd className="gbr-not">{n}</dd>}{alt && <dd className="gbr-alt">{alt}</dd>}</div>;
}
/** Ayrıntı sayfasına geçiş düğmesi — modül düzeyinde (render içinde tanımlanan bileşen her çizimde yeniden takılır, odak kaybolur). */
function Ayrinti({ sayfa, ad, git }: { sayfa: string; ad: string; git: (s: SayfaId) => void }) {
  return <Dugme kucuk onClick={() => git(sayfa as SayfaId)}>{ad}</Dugme>;
}
/** UI01: bölüm notunun sağındaki oklu bağlantı. Ok içerik değil süstür: stil tarafından eklenir (ui.css .ui-okbag::after), düğme metni yalnız addır. */
function OkBag({ sayfa, ad, git, donem }: { sayfa: string; ad: string; git: (s: SayfaId) => void;
  /** YH-010: hedef sayfa bu dönemle açılır (Finansal etki `?donem=` okur); verilmezse sayfa kendi varsayılan dönemiyle açılır */ donem?: string | null }) {
  return <OkBaglanti onClick={() => {
    if (donem) { const l = window.location; history.replaceState(history.state, "", donemAdresi(l.pathname, l.search, l.hash, donem)); }
    git(sayfa as SayfaId);
  }}>{ad}</OkBaglanti>;
}
/** Durum sözlüğü (lib/durum) → ortak bileşen tonu. Sözcük ve ton uçtaki durum kodundan gelir; burada eşik ya da hesap yoktur. */
const durumTonu = (durum: string): DurumTonu => { const s = hizmetDurumu(durum).sinif; return s.includes("rozet-kritik") ? "kritik" : s.includes("rozet-uyari") ? "dikkat" : s.includes("rozet-ok") ? "ok" : "notr"; };
/** UI01: satır içi durum — nokta + sözcük (etiket kutusu değil). Sözcük her zaman yazılır: renk tek sinyal değildir. */
function Durum({ durum, etiket }: { durum: string; etiket?: string }) {
  return <DurumNoktasi ton={durumTonu(durum)}>{etiket ?? hizmetDurumu(durum).etiket}</DurumNoktasi>;
}
/** Bölüm başlığının sağındaki durum etiketi: bölüm başına TEK etiket; sözcük uçtan, ton durum sözlüğünden. */
function Rozet({ durum, etiket }: { durum: string; etiket?: string }) {
  const ton = durumTonu(durum);
  return <DurumEtiketi ton={ton === "dikkat" ? "uyari" : ton}>{etiket ?? hizmetDurumu(durum).etiket}</DurumEtiketi>;
}
/** UI01: «65,4 MWh» / «4.868.300 TL» → değer ve birim ayrı kesim (birim küçük ve soluk yazılır). Biçim enerjiTr / tlTr ile aynıdır; tire tek başına kalır. */
const parca = (m: string): [string, string] => { const i = Math.max(m.lastIndexOf(" "), m.lastIndexOf("\u00a0")); return i > 0 ? [m.slice(0, i), m.slice(i + 1)] : [m, ""]; };   // tlTr birimi bölünmez boşlukla yazar; ikisi de ayraç
const birimli = (m: string): ReactNode => { const [dg, birim] = parca(m); return birim ? <>{dg}<small> {birim}</small></> : dg; };
/** YH-010 (kapsamlı ürün denetimi G1-B13): bant tutarının niteliği — kaydın hesap durumu (sözlük: lib/durum HESAP_DURUMU) ve nitelik adı (uçtan).
 *  Bölüm başlığının altındaki «dönem · hesap durumu, nitelik · saat» satırıyla AYNI alanlardan üretilir; burada eşik ya da hesap yoktur. */
type FinansSonuc = NonNullable<GenelBakisT["finans"]["son_sonuc"]>;
type Nitelik = { metin: string; ton?: RozetTonu; bilgi?: string };
function finansNiteligi(fs: FinansSonuc): Nitelik[] {
  const out: Nitelik[] = [];
  const hd = fs.hesap_durumu ? HESAP_DURUMU[fs.hesap_durumu] : undefined;
  if (fs.hesap_durumu) out.push({
    metin: hd?.etiket ?? fs.hesap_durumu,
    ton: hd?.sinif.includes("rozet-ok") ? "ok" : hd?.sinif.includes("rozet-uyari") ? "uyari" : undefined, bilgi: hd?.aciklama });
  if (fs.nitelik_ad && !out.some((n) => n.metin.toLocaleLowerCase("tr-TR") === fs.nitelik_ad!.toLocaleLowerCase("tr-TR"))) out.push({ metin: fs.nitelik_ad });
  return out;
}
/** Özet bandı hücresi: etiket · sayı (birim ayrı kesim) · «durum · bağlam» satırı · dönem satırı (`capa`) ve varsa kırılım satırı (çocuk).
 *  Dikkat ve kritik hücrenin tepesindeki 3 px durum çizgisi aynı durum kodundan gelir; durum sözcüğü kendi satırını kaplamaz, bağlamla aynı satırdadır. */
function Olcut({ etiket, deger, durum, durumEtiketi, ek, capa, nitelik, children }: { etiket: string; deger: string; durum: string; durumEtiketi?: string; ek?: ReactNode; capa: ReactNode;
  /** YH-010: tutarın niteliği (rozetler) — tutarla aynı satırda; hücre darsa tutarın hemen altına, durum satırının üstüne iner */ nitelik?: ReactNode; children?: ReactNode }) {
  const [dg, birim] = parca(deger);
  return <OzetOlcut etiket={etiket}
    deger={nitelik ? <span className="gbr-tutar-satir"><span className="gbr-tutar">{dg}{birim && <small> {birim}</small>}</span><span className="gbr-nitelik">{nitelik}</span></span> : dg} birim={nitelik ? undefined : birim || undefined} ton={durumTonu(durum)}
    durum={<><Durum durum={durum} etiket={durumEtiketi} />{ek && <>{"\u00a0· "}{ek}</>}</>}
    alt={<><span className="gbr-satir">{capa}</span>{children && <span className="gbr-satir">{children}</span>}</>} />;
}
/** Eylem satırı: dolgu ve kutu yok; ince çizgi + 2 px sol vurgu çizgisi, sağında küçük düğmeler. Bandın hemen altında durur. */
function Eylem({ children, dugmeler }: { children: ReactNode; dugmeler?: ReactNode }) {
  return <div className="gbr-eylem" role="note"><div className="gbr-eylem-ic"><span>{children}</span>{dugmeler && <span className="gbr-dugmeler">{dugmeler}</span>}</div></div>;
}
/** UI01: seçili santralin «Yarın» bölümü ile «Portföy KGÜP durumu» tablosu aynı sözcükle konuşur. Tablo yalnız «15:30 öncesi tahmin var mı» bilgisini taşır
 *  («tahmin hazır»); bölüm etiketi de önce tahmini söyler, sonra KGÜP dosyasını ve beyanını ekler («KGÜP eksik» / «dosya indirilmedi» / «dosya indirildi» / «beyan yüklendi»; lib/kgupProgram.programOzetiEki). Adım durumları
 *  ve eksik listesi uçtan gelir; burada eşik ya da hesap yoktur. Adım yoksa (uygulanmıyor, segment seçilmedi) null döner ve uçtan gelen sözcük yazılır. */
function programOzeti(y: GenelBakisT["yarin"], eksikler: string[]): string | null {
  const a = y.program.adimlar; if (!a) return null;
  const tahmin = a.tahmin.durum === "saglikli" ? "Tahmin hazır" : `Tahmin: ${a.tahmin.etiket.toLocaleLowerCase("tr-TR")}`;
  return `${tahmin} · ${programOzetiEki(a, eksikler)}`;   // YH-032: «KGÜP eksik» yalnız UEVÇB / segment eksikken; indirilmemiş dosya «dosya indirilmedi»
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
  if (hata && !o) return <Sayfa baslik="Genel bakış"><div className="ui gbr gb" key="gb"><RaporYapragi><div className="gbr-hata" role="alert"><div className="gbr-hata-bas">Genel bakış sunucudan alınamadı</div><p>Bağlantı kurulamadı ya da yanıt gelmedi; bağlantınızı denetleyip sayfayı yenileyin.</p><button type="button" className="ui-dugme kucuk" onClick={() => { setHata(false); setYenile((n) => n + 1); }}>Tekrar dene</button></div></RaporYapragi></div></Sayfa>;
  if (o === null) return <Sayfa baslik="Genel bakış"><div className="ui gbr gb" key="gb"><RaporYapragi><div className="gbr-hata"><p>Genel bakış bu kipte yok.</p></div></RaporYapragi></div></Sayfa>;
  if (o === undefined) return genelCerceve();   // 17.11: dört başlık anında; 18.11 yükleme düzeltmesi: aynı <Sayfa> kökü, gerçek etiketler
  const b = o.bugun, y = o.yarin, r = o.riskler, f = o.finans;
  const git_ = (s: string) => git(s as SayfaId);
  // UI01: aynı cümle bantta ve bölümde bir kez kurulur (iki yerde yazılınca biri geride kalır)
  const bKapsam = gunKapsamiNotu(b.beklenen_kapsam), yKapsam = gunKapsamiNotu(y.beklenen_kapsam);
  const ySayi = yarinProgramSayisi(y);
  const olcumYok = b.olcum.son ? "bugünün ölçümü henüz gelmedi" : "bugün için geçerli ölçüm alınmadı";
  // 15.11: bildirim saati henüz açılmadıysa «beyan yok» eksik değil, ritimdir (sözlük veri_bekleniyor) — «Bildirim beyanı» adımı zaten söyler
  const eksikler = y.program.eksik.filter((e) => !(e === "bildirim_beyani" && y.program.pencere?.durum === "erken"));
  const pen = y.program.pencere;
  const penNot = pen?.durum ? `bildirim saati ${PENCERE[pen.durum] ?? pen.durum}${pen.dakika_kaldi ? `, ${sayiTr(pen.dakika_kaldi)} dk kaldı` : ""}` : null;
  const guc = gucOlcekli(o.santral.kapasite_kwp);
  const ilkRisk = r.liste[0];
  // UI01: finans bölümünün eylemi risk listesindeki uzlaştırma maddesiyle aynı cümleyse ayrıntı bir kez («Açık riskler») yazılır; burada kısa not + düğme kalır
  const ayniRisk = f.eylem ? r.liste.find((x) => x.kod === "mutabakat" && x.ayrinti === f.eylem) : undefined;
  // UI01 v2: finans bölümünün açıklaması — dönem · hesap durumu, nitelik · hesap anı (tutar özet bandında). Hesaplanamıyorsa yalnız dönem
  const fs = f.son_sonuc;
  const fsNitelik = fs && !f.hesaplanamiyor ? finansNiteligi(fs) : [];   // YH-010: tutarın niteliği bantta tutarın yanında
  const finansAlt = !fs ? "kayıtlı sonuç yok" : f.hesaplanamiyor ? `son kayıtlı dönem: ${donemEtiket(fs.donem_kodu)}`
    : kalemler(donemEtiket(fs.donem_kodu), [fs.hesap_durumu ? HESAP_DURUMU[fs.hesap_durumu]?.etiket ?? fs.hesap_durumu : null, fs.nitelik_ad].filter(Boolean).join(", "), saatTr(fs.hesap_zamani));
  const saatOran = b.beklenen_saat > 0 ? Math.min(100, Math.round((b.gerceklesen_saat / b.beklenen_saat) * 100)) : null;
  // UI01: «Eksikler» ve «Eylem» iki ayrı satır yerine TEK eylem satırı
  const eksikEylem = eksikler.length > 0 || y.eylem ? <>{eksikler.length > 0 && <><b>Eksik:</b> {eksikler.map((e) => EKSIK_AD[e] ?? e).join("; ")}. </>}{y.eylem && <><b>Eylem:</b> {y.eylem}</>}</> : null;
  const cokSantral = !!r.kiraci && r.kiraci.santral > 1;
  return (
    <Sayfa baslik="Genel bakış" alt={`${o.santral.ad}: bugünkü üretim, yarının programı, açık riskler ve finansal durum.`}
      sag={<span className="dugme-sira">{sinifIsareti(o.santral) && <span className="rozet rozet-notr" title={sinifIsareti(o.santral)!.aciklama}>{sinifIsareti(o.santral)!.rozet}</span>}{/* YH-013: sanal test, kamu referans, sınıf girilmedi — sunucu sözlüğünden */}{o.santral.veri_turu && o.santral.veri_turu !== "canli" && <span className="rozet rozet-kucuk rozet-notr" title="Veri türü beyanı (yalnız etiket)">{o.santral.veri_turu_etiketi}</span>}<HizmetDurumu durum={o.genel.durum} etiket={o.genel.etiket} />
        {/* UI01: «son kontrol» görünür yüzeyde bir kez (üst durum şeridi); bu sayfanın hesap anı ipucunda kalır. Çip seçili santral bağlamını söyler */}
        <span className="cip" title={`son kontrol ${saatTr(o.zaman)}`}>Seçili santral · {guc[0]} {guc[1]}</span></span>}>
      {/* kök: rapor yüzeyi (.ui) + bu ekranın yerleşimi (.gbr). `gb` yalnız kabuk hizasının kancasıdır (index.css: içerik, üst çubuk ve durum şeridi 1440 px'te aynı kenarda) */}
      <div className="ui gbr gb" key="gb">
      {o.santral.tz_uyari && <p className="gbr-dilim-uyari">{o.santral.tz_uyari.metin}</p>}   {/* Faz 0 P0-02 (20.11): koordinat–dilim uyumsuzluğu */}
      {/* T4 (19.12, dış inceleme F4): 375 px'te eylem gerektiren ilk madde sayfanın çok altında kalıyordu; dar ekranda (≤900 px, CSS) risk listesinin ilk maddesi başlığın hemen altında.
          Veri sunucunun sıraladığı liste (eylem gerektirenler önce); yeni mantık/eşik yok. */}
      {r.liste.length > 0 && (r.durum === "dikkat" || r.durum === "kritik") && (() => { const x = r.liste[0]; return (
        <div className="gbr-oncelik" role="status">
          <div className="gbr-oncelik-ust"><Rozet durum={x.durum} /><span>{r.adet > 1 ? `eylem gerektiren ilk madde · +${sayiTr(r.adet - 1)} madde daha` : "eylem gerektiren madde"}</span></div>
          <div className="gbr-oncelik-govde"><button type="button" className="ui-baglanti gbr-risk-baslik" onClick={() => git_(x.baglanti)}>{x.baslik}</button>
            {x.ayrinti && <span className="gbr-risk-ayrinti">{x.ayrinti}{x.zaman ? `\u00a0· ${bolunmez(saatTr(x.zaman))}` : ""}</span>}</div>
          <Dugme kucuk onClick={() => git_(x.baglanti)}>İncele</Dugme></div>); })()}
      <RaporYapragi key="yaprak">
      {/* Özet bandı: dört ölçüt TEK yüzeyde, ince ayraçlı (dört ayrı kart değil). Değerlerin hepsi /genel-bakis alanlarıdır; arayüz hesap yapmaz. İlk üç sayı YALNIZ burada
          yazılır — aşağıdaki bölümlerde yinelenmez. Bölümde zaten yazan ayrıntı da bantta yinelenmez: kayıt yokken uzun neden cümlesi (finans bölümünde), portföy sayımı
          (risk bölümünde), sapma varken gerçekleşen üretim (Bugün bölümünün ilk sayısı). */}
      <OzetBandi className="gbr-ozet" role="group" aria-label="Özet" key="ozet">
        <Olcut etiket={OZET_ETIKET[0]} deger={enerjiTr(b.beklenen_kwh)} durum={b.durum} durumEtiketi={b.etiket}
          ek={b.gerceklesen_kwh == null ? olcumYok : b.sapma_pct != null ? `sapma ${yuzdeIsaretli(b.sapma_pct)}` : `gerçekleşen ${enerjiTr(b.gerceklesen_kwh)}`}
          capa={bKapsam ?? (b.beklenen_kwh == null ? b.neden : `bugün · son tahmin, ${sayiTr(b.beklenen_saat)} saat`)} />
        {/* YH-032: program toplamı varsa (KGÜP önizlemesiyle aynı gövde) o yazılır ve çapa bunu söyler; yoksa eski «yarın beklenen» tahmini */}
        <Olcut etiket={OZET_ETIKET[1]} deger={enerjiTr(ySayi.kwh)} durum={y.durum} durumEtiketi={programOzeti(y, eksikler) ?? y.etiket}
          capa={ySayi.kaynak === "program" ? `${gunTr(y.donem)} · program (P50)`
            : yKapsam ?? (y.beklenen_kwh == null ? "son tahmin yarını kapsamıyor" : `${gunTr(y.donem)} · yarın beklenen`)} />
        {/* YH-010: «alacak / borç» resmî uzlaştırma dilidir — kırılım yalnız AYNI dönemin EPİAŞ bildirimi yüklüyken çizilir; yoksa satır hiç çizilmez (yeni terim yok) */}
        <Olcut etiket={OZET_ETIKET[2]} deger={f.hesaplanamiyor || !f.son_sonuc ? "—" : tlTr(f.son_sonuc.tutar_tl)} durum={f.durum} durumEtiketi={f.etiket}
          nitelik={fsNitelik.length > 0 && fsNitelik.map((n) => <DurumEtiketi key={n.metin} ton={n.ton} title={n.bilgi}>{n.metin}</DurumEtiketi>)}
          capa={!f.son_sonuc ? "kayıtlı sonuç yok" : f.hesaplanamiyor ?? `${donemEtiket(f.son_sonuc.donem_kodu)} · tahmini, net`}>
          {!f.hesaplanamiyor && f.son_sonuc && f.epias != null && f.epias.donem === f.son_sonuc.donem_kodu && f.son_sonuc.alacak_tl != null && f.son_sonuc.borc_tl != null && kalemler(`alacak ${tlTr(f.son_sonuc.alacak_tl)}`, `borç ${tlTr(f.son_sonuc.borc_tl)}`)}</Olcut>
        <Olcut etiket={OZET_ETIKET[3]} deger={`${sayiTr(r.adet)} madde`} durum={r.durum} durumEtiketi={r.etiket} ek="seçili santralde"
          capa={ilkRisk ? <OkBaglanti onClick={() => git_(ilkRisk.baglanti)}>{ilkRisk.baslik}</OkBaglanti> : "eylem gerektiren madde yok"} />
      </OzetBandi>
      {/* 1 — bugün: iki izli bant (solda iki büyük sayı, sağda ad · değer · durum satırları), altında tam genişlik saatlik durum; eylem satırı bandın hemen altında */}
      <Bolum id={BOLUM_KIMLIK[0]} baslik={KART_BASLIKLARI[0]} alt={kalemler(gunTr(b.donem), b.beklenen_kwh != null && !bKapsam && tahminNiteligi(b.beklenen_saat))} sag={<Rozet durum={b.durum} etiket={b.etiket} />}
        ayak={<div className="ui-baglar"><OkBag sayfa={b.baglanti} ad="Saatlik grafiği aç" git={git} /></div>}>
        <div className="gbr-bugun">
          <dl className="gbr-rakamlar">
            <Satir ad="Bugüne kadar gerçekleşen" not={`${sayiTr(b.gerceklesen_saat)} ölçülmüş saat`}>{birimli(b.gerceklesen_kwh == null ? "—" : enerjiTr(b.gerceklesen_kwh))}</Satir>
            <Satir ad="Sapma" not={b.sapma_pct == null ? (b.sapma_not ?? "üretim sapması henüz hesaplanamıyor") : `gerçekleşen − beklenen, aynı ${sayiTr(b.ortak_saat)} saat`}>{b.sapma_pct == null ? "—" : yuzdeIsaretli(b.sapma_pct)}</Satir>
          </dl>
          <dl className="gbr-meta">
            <Satir ad="Tahmin yayını" not={b.tahmin.etiket ? TAHMIN_ETIKETI[b.tahmin.etiket] ?? b.tahmin.etiket : null} alt={<Durum durum={b.tahmin.durum} />}>{saatTr(b.tahmin.yayin)}</Satir>
            <Satir ad="Son ölçüm" not={b.olcum.son ? yasTr(b.olcum.yas_saat) : "geçerli ölçüm yok"} alt={<Durum durum={b.olcum.durum} />}>{saatTr(b.olcum.son, o.santral.tz)}</Satir>
          </dl>
          {/* UI01: /genel-bakis saatlik seri taşımaz (yalnız gün toplamları ve saat sayıları) → gün içi eğri ÇİZİLMEZ. Yerine saat sayılarının özeti:
              tahminin kapsadığı saatlerin kaçı ölçüldü (mavi = tahmin, amber = gerçekleşen ölçüm). Oran yalnız çubuğun boyudur; sayı olarak yazılmaz. */}
          {saatOran != null && <div className="gbr-saat">
            <div className="gbr-saat-bas">Saatlik durum</div>
            <dl className="gbr-saat-liste"><div><dt><i className="gbr-saat-tahmin" aria-hidden="true" />Tahmin</dt><dd>{sayiTr(b.beklenen_saat)} saat</dd></div>
              <div><dt><i className="gbr-saat-olcum" aria-hidden="true" />Ölçülen</dt><dd>{sayiTr(b.gerceklesen_saat)} saat</dd></div>
              <div><dt>Karşılaştırılan</dt><dd>{sayiTr(b.ortak_saat)} saat</dd></div></dl>
            <div className="gbr-saat-cubuk" role="img" aria-label={`Tahminin kapsadığı ${sayiTr(b.beklenen_saat)} saatin ${sayiTr(b.gerceklesen_saat)} saati ölçüldü`}><i style={{ width: `${saatOran}%` }} /></div></div>}
        </div>
        {b.eylem && <Eylem dugmeler={b.olcum.durum !== "saglikli" && <><Ayrinti sayfa="veri" ad="Veri yükleme" git={git} /><Ayrinti sayfa="santralim" ad="Santral ayarları" git={git} /></>}><b>Eylem:</b> {b.eylem}</Eylem>}   {/* T4: ölçüm yokken mevcut sayfalara yönlendirme */}
      </Bolum>
      {/* 2 — yarın: başlıkta TEK etiket; sözcük programOzeti (tablodaki «tahmin hazır» ile aynı sözlük). TPYS kabulü kendi adımında ve dipnotta her zaman yazılır.
          Program adımları dört sütunlu yatay adım hattıdır (ui/AdimHatti): adım adı, durum (nokta + sözcük), kısa teknik notlar. Adım durumu, sözcüğü ve notu uçtan gelir.
          Adım yoksa (uygulanmıyor / segment seçilmedi) aynı bantta ad–değer sütunları yazılır; eksik ve eylem bandın sağ sütunudur. */}
      <Bolum id={BOLUM_KIMLIK[1]} baslik={KART_BASLIKLARI[1]} alt={kalemler(gunTr(y.donem), y.beklenen_kwh != null && !yKapsam && tahminNiteligi(y.beklenen_saat))} sag={<Rozet durum={y.durum} etiket={programOzeti(y, eksikler) ?? y.etiket} />}
        ayak={<><Dipnot>{y.not_}</Dipnot><div className="ui-baglar"><OkBag sayfa={y.baglanti} ad="KGÜP dosyasına git" git={git} /></div></>}>
        {y.program.durum !== "uygulanmiyor" && y.program.adimlar
          ? <AdimHatti className="gbr-hat" adimlar={(Object.entries(y.program.adimlar) as [string, GbAdim][]).map(([k, a], i) => {
              // kabul: neden («PVQuant'tan doğrulanamaz») bölüm dipnotunda; beyan: zaman damgası nedenden bilgilendirici; «Bildirim saati» ayrı sütun değil, beyan adımının notu
              // YH-032: sürüm ayrı satır değil — «Program dosyası» adımının nedeni söyler («dosya indirildi (sürüm 2)»); KGÜP sayfasıyla aynı kural (lib/kgupProgram.adimSatirlari)
              const n = [k === "bildirim" && a.en_yeni_kayit ? `müşteri dosyası · ${saatTr(a.en_yeni_kayit)}` : k === "kabul" ? null : a.neden, k === "bildirim" && bildirimSaatiNotuGerekli(a, pen) ? penNot : null].filter((x): x is string => !!x);
              return { kod: k, ad: <span className="gbr-adim-ad"><span className="gbr-adim-no" aria-hidden="true">{i + 1}</span>{ADIM_AD[k] ?? k}</span>, durum: <Durum durum={a.durum} etiket={a.etiket} />,
                not: n.length > 0 && n.map((x) => <span key={x} className="gbr-satir">{x}</span>) }; })} />
          : <div className="gbr-bant genis">
            <dl className="gbr-sutunlar gbr-program">
              {y.program.durum === "uygulanmiyor" ? <Satir ad="Program bildirimi" not={y.program.neden} sakin><Durum durum="uygulanmiyor" etiket="Uygulanmıyor" /></Satir>
                : <><Satir ad="Program bildirimi" not={y.program.neden} sakin><Durum durum={y.program.durum} etiket={y.program.etiket} /></Satir>
                  {penNot && <Satir ad="Bildirim saati" not={pen?.dakika_kaldi ? `${sayiTr(pen.dakika_kaldi)} dk kaldı` : null} sakin>{PENCERE[pen?.durum ?? ""] ?? pen?.durum}</Satir>}</>}
            </dl>
            {eksikEylem && <div className="gbr-bant-eylem" role="note"><div className="gbr-eylem-ic"><span>{eksikEylem}</span></div></div>}
          </div>}
        {y.program.durum !== "uygulanmiyor" && y.program.adimlar && eksikEylem && <Eylem>{eksikEylem}</Eylem>}
      </Bolum>
      {/* 3 — riskler: yalnız yatay kurallı tablo (durum · risk · zaman damgası) ya da tek satırlık doğrulama */}
      <Bolum id={BOLUM_KIMLIK[2]} baslik={KART_BASLIKLARI[2]} alt={r.adet ? `bu santralde ${sayiTr(r.adet)} madde, eylem gerektirenler önce` : "bu santralde eylem gerektiren madde yok"} sag={<Rozet durum={r.durum} etiket={r.etiket} />}
        cizgisiz={r.liste.length > 0}
        ayak={<><Dipnot>{r.not_}</Dipnot>
          {/* Kuruluş geneli bağlantısı veriden gelen kimlikle gider (App'te çözülür); düğme biçimi F2_02 bekçisinin sabitlediği biçimdir */}
          {cokSantral && <div className="ui-baglar"><button type="button" className="ui-okbag" onClick={() => git_(r.kiraci!.baglanti)}>Portföy</button></div>}</>}>
        <SinifIsaretSatiri sinif={o.santral} />{/* YH-013: riskler gerçek yükümlülük gibi okunmasın — bölümün içinde, başlığın altında */}
        {r.liste.length === 0 ? <>
            {/* T4 (19.12, dış inceleme F2): «Ölçüm güncel» sabit yazılıyordu; ölçüm yokken de görünüyordu. Cümle «Bugün» bölümünün ölçüm durumundan kurulur; alarm/olay cümlesi ayrı. */}
            <p className="gbr-bos"><b>Açık risk yok.</b>{b.olcum.durum === "saglikli" ? `Ölçüm güncel (son ölçüm ${saatTr(b.olcum.son, o.santral.tz)})` : b.olcum.son ? `Ölçüm ${b.olcum.etiket} (son ölçüm ${saatTr(b.olcum.son, o.santral.tz)})` : "Bugün için geçerli ölçüm alınmadı"}; okunmamış alarm ve süren olay yok{MUTABAKAT_OZET[r.mutabakat_durum ?? ""] ?? (r.mutabakat_durum === "saglikli" ? ", uzlaştırma belgeleri yüklü" : "")}.</p>
            {b.olcum.durum !== "saglikli" && <p className="gbr-bos">Üretim sapması ölçüm gelmeden hesaplanamaz; veri bağlantınızı kontrol edin ya da geçmiş üretim verisi yükleyin. <button type="button" className="ui-baglanti" onClick={() => git_("veri")}>Veri yükleme</button></p>}</>
          : <Tablo className="gbr-risk-tablo">
            <thead><tr><th scope="col">Durum</th><th scope="col">Risk</th><th scope="col" className="sayi">Zaman damgası</th></tr></thead>
            <tbody>
              {r.liste.map((x: GbRisk, i) => (
                <tr key={`${x.kod}-${i}`}><td><Durum durum={x.durum} /></td>
                  <td><button type="button" className="ui-baglanti gbr-risk-baslik" onClick={() => git_(x.baglanti)}>{x.baslik}</button>{x.ayrinti && <span className="gbr-risk-ayrinti">{x.ayrinti}</span>}</td>
                  <td className={x.zaman ? "sayi gbr-risk-zaman" : "sayi gbr-risk-zaman gbr-bos-hucre"}>{x.zaman ? bolunmez(saatTr(x.zaman)) : "—"}</td></tr>))}
            </tbody>
          </Tablo>}
        {cokSantral && <p className="gbr-portfoy">
          Portföy ({sayiTr(r.kiraci!.santral)} santral): ölçümü eksik ya da gecikmiş {sayiTr(r.kiraci!.olcum_gecikmis)} santral; genel durumu kritik {sayiTr(r.kiraci!.kritik)}, dikkat gerektiren {sayiTr(r.kiraci!.dikkat)} santral.</p>}
      </Bolum>
      {/* 4 — finans: çok sütunlu bant; sütunlar yalnız verisi olan kalemlerdir (boş sütun açılmaz). Tahmini tutar özet bandındadır («tahmini, net» niteliğiyle); hesap durumu,
          nitelik ve hesap anı başlığın yanındaki açıklamada. Hesaplanamıyorsa durum sütunu bölümde kalır. EPİAŞ sütunu: net tutar, altında belge satırı, kırılım ve durum. */}
      <Bolum id={BOLUM_KIMLIK[3]} baslik={KART_BASLIKLARI[3]} alt={finansAlt} sag={<Rozet durum={f.durum} etiket={f.etiket} />}
        ayak={<><Dipnot>{f.not_}</Dipnot><div className="ui-baglar"><OkBag sayfa={f.baglanti} donem={fs?.donem_kodu} ad="Finansal etkiyi aç" git={git} /><OkBag sayfa="mutabakat" ad="Mutabakat" git={git} /></div></>}>
        <SinifIsaretSatiri sinif={o.santral} />{/* YH-013: tutarlar gerçek yükümlülük gibi okunmasın — bölümün içinde, başlığın altında */}
        <div className="gbr-bant">
          {/* Rapor Faz 0 (R4): izleyicide tutar satırları çizilmez — sunucu tutarları göndermez (`tl_gizli`) ve nedeni bölüm dipnotunda (`not_`)
              yazar; aynı cümle iki kez yazılmaz, ek istek yok */}
          {f.tl_gizli ? null : <>
          <dl className="gbr-sutunlar">
            {f.hesaplanamiyor && <Satir ad="Tahmini finansal etki" not={f.hesaplanamiyor} sakin><Durum durum={f.durum} etiket="Hesaplanamıyor" /></Satir>}
            <Satir ad="EPİAŞ bildirimi" not={f.epias ? kalemler(`${f.epias.surum_etiket}, ${donemEtiket(f.epias.donem)}`, "resmî belge", `${sayiTr(f.epias.kalem)} kalem`) : "bu santral için yüklenmiş bildirim yok"}
              alt={f.epias && <><span>{kalemler(`alacak ${tlTr(f.epias.alacak_tl)}`, `borç ${tlTr(f.epias.borc_tl)}`)}</span>{f.epias.resmi_durum === "dogrulanmadi" && <Durum durum="dogrulanamadi" etiket="uzlaştırma doğrulanmadı" />}</>}>
              {birimli(f.epias ? tlTr(f.epias.net_tl) : "—")}</Satir>
            {/* tutar ortancadır: «orta senaryo (ortanca)» niteliği tutarın hemen altında; aralık ve ufuk onun altında tek satır */}
            {f.son_sonuc?.maruziyet && <Satir ad="Önümüzdeki günler (senaryo)" not="orta senaryo (ortanca)" alt={kalemler(`temkinli ${tlTr(f.son_sonuc.maruziyet.aralik_tl.p25)}`, `iyimser ${tlTr(f.son_sonuc.maruziyet.aralik_tl.p75)}`, f.son_sonuc.maruziyet.ufuk?.gun ? `${sayiTr(f.son_sonuc.maruziyet.ufuk.gun)} gün` : null)}>
              {birimli(tlTr(f.son_sonuc.maruziyet.aralik_tl.p50))}</Satir>}
          </dl>
          </>}
          {f.eylem && <div className="gbr-bant-eylem" role="note"><div className="gbr-eylem-ic"><span>{ayniRisk ? <>{ayniRisk.baslik}; ayrıntı «{KART_BASLIKLARI[2]}» bölümünde.</> : <><b>Eylem:</b> {f.eylem}</>}</span>
            <span className="gbr-dugmeler"><Ayrinti sayfa="mutabakat" ad="Belgeyi yükle" git={git} /></span></div></div>}
        </div>
        {/* T4 (19.12, dış inceleme): iki sayfadaki tutarların kapsamı farklıdır; eşitlenmez, açıklanır. UI01: açıklama silinmedi, tek satırlık başlığın altına katlandı */}
        {f.son_sonuc && !f.tl_gizli && <details className="ui-cekmece gbr-katla"><summary><i className="gbr-katla-ok" aria-hidden="true" />Bu tutar Mutabakat sayfasındaki netle neden aynı değil?</summary>
          <div className="ui-cekmece-ic"><p>Bu tutar Finansal etki sayfasındaki dönem toplamıdır (hesaba giren tüm kalemler); Mutabakat sayfasındaki net yalnız EPİAŞ bildirimiyle karşılaştırılan dengesizlik ve KÜPST kalemlerini kapsar. İki tutar aynı olmak zorunda değildir.</p></div></details>}
      </Bolum>
      {/* 5 — Portföy KGÜP durumu (kuruluş geneli; kendi ucu): raporun son bölümü */}
      <KgupHazirlik />
      </RaporYapragi>
      </div>
    </Sayfa>
  );
}

/** 17.11 Genel bakış hız turu → 18.11 yükleme düzeltmesi — yükleme çerçevesi: bölümler gerçek başlıklarıyla ANINDA. Düz işlev (bileşen değil): içerikle aynı <Sayfa>
 *  kökü, aynı rapor yaprağı ve aynı bölüm konumları → veri gelince bölümler yerinde kalır, yalnız gövdeler değişir. Sayı, durum sözcüğü ve dipnot metni yazılmaz; hareket yok.
 *  UI01 v2 (24.12.2026): iskelet gerçek yapıyla BİREBİR — ad–değer hücreleri aynı bileşenden (Satir), adım hattı, saatlik durum ve not satırı aynı bileşen ve sınıflardan
 *  kurulur; değer, not ve durum nötr çubuktur. Satır boyu yapıdan gelir, elle ayarlanmaz: yapı değişirse iskelet de değişir. Veriye bağlı parçalar (eylem satırı, risk
 *  sayısı, Portföy KGÜP durumu) iskelette yoktur. */
const ISKELET_SATIR: readonly (readonly (string | null)[])[] = [
  ["Bugüne kadar gerçekleşen", "Sapma", "Tahmin yayını", "Son ölçüm"],   // ilk ikisi büyük sayı, son ikisi ad · değer · durum satırı; «Beklenen üretim» özet bandında
  [null, null, null, null],   // program adımları (adım hattı): adlar segmente göre değişir
  [],   // risk tablosu
  ["EPİAŞ bildirimi", null],   // «Tahmini finansal etki, net» özet bandında; ikinci sütun senaryo (veriye bağlı ad)
];
/** Değerin ek satır sayısı (durum / kırılım) — gerçek hücreyle aynı: tahmin yayını ve son ölçümde durum, EPİAŞ'ta kırılım + durum, senaryoda aralık. */
const ISKELET_ALT: readonly (readonly number[])[] = [[0, 0, 1, 1], [], [], [2, 1]];
const CUBUK = (genislik: number | string, boy?: "buyuk" | "rozet") => <span className={boy ? `gbr-isk ${boy}` : "gbr-isk"} style={{ width: genislik }} />;
const ROZET_ISK = <span aria-hidden="true">{CUBUK(92, "rozet")}</span>;
/** `liste` hücrelerin yerleşimini verir (.gbr-rakamlar / .gbr-meta / .gbr-sutunlar); `bas`–`son` o listeye düşen hücreleri seçer. */
const satirIskeleti = (k: number, liste: string, bas = 0, son?: number) => (
  <dl className={liste} aria-hidden="true">
    {ISKELET_SATIR[k].map((e, i) => (
      <Satir key={e ?? i} ad={e ?? CUBUK(148)} not={CUBUK(i % 2 ? "46%" : "62%")} alt={ISKELET_ALT[k][i] > 0 ? Array.from({ length: ISKELET_ALT[k][i] }, (_, j) => <span key={j}>{CUBUK(j ? 132 : liste === "gbr-meta" ? 84 : 164)}</span>) : undefined}>
        {liste === "gbr-meta" ? CUBUK(132) : CUBUK(i % 2 ? 96 : 128, "buyuk")}</Satir>)).slice(bas, son)}
  </dl>);
const dipIskeleti = <Dipnot aria-hidden="true">{CUBUK("72%")}</Dipnot>;
const bagIskeleti = <div className="ui-baglar" aria-hidden="true">{CUBUK(132)}</div>;
function genelCerceve() {
  const govde = (k: number) => k === 0 ? <div className="gbr-bugun">
      {satirIskeleti(0, "gbr-rakamlar", 0, 2)}
      {satirIskeleti(0, "gbr-meta", 2)}
      <div className="gbr-saat" aria-hidden="true"><div className="gbr-saat-bas">Saatlik durum</div>
        <div className="gbr-saat-liste">{[96, 104, 148].map((g) => <span key={g}>{CUBUK(g)}</span>)}</div><div className="gbr-saat-cubuk gbr-isk" /></div></div>
    : k === 1 ? <div aria-hidden="true"><AdimHatti className="gbr-hat" adimlar={ISKELET_SATIR[1].map((_, i) => ({ kod: `adim-${i}`, ad: CUBUK(i % 2 ? 128 : 96), durum: CUBUK(110), not: CUBUK(i % 2 ? "70%" : "52%") }))} /></div>
    : k === 2 ? <div className="gbr-isk-satir" aria-hidden="true">{CUBUK("58%")}{CUBUK("44%")}{CUBUK("51%")}</div>
    : <div className="gbr-bant">{satirIskeleti(3, "gbr-sutunlar")}</div>;
  const bolum = (k: number) => (
    <Bolum id={BOLUM_KIMLIK[k]} baslik={KART_BASLIKLARI[k]} alt={CUBUK(230)} sag={ROZET_ISK} ayak={k === 0 ? bagIskeleti : <>{dipIskeleti}{bagIskeleti}</>}>
      {govde(k)}
    </Bolum>);
  return (
    <Sayfa baslik="Genel bakış" alt="Bugünkü üretim, yarının programı, açık riskler ve finansal durum yükleniyor…"
      /* UI01 v2: başlığın sağındaki durum etiketi + çip iskelette de yer tutar — ≤560 px'te alt satıra iner; yokken veri gelince sayfa aşağı kayıyordu (ölçüldü: 22,6 px etiket) */
      sag={<span className="dugme-sira" aria-hidden="true">{[120, 180].map((g) => <span key={g} className="iskelet-alan iskelet-cubuk rozet-bicimi" style={{ width: g, height: 22.6 }} />)}</span>}>
      <div className="ui gbr gb" key="gb">
      <RaporYapragi key="yaprak">
      {/* UI01: özet bandı gerçek etiketleriyle anında; sayı, durum ve dönem satırı çubuk (gerçek bantla aynı hücre yapısı) */}
      <OzetBandi className="gbr-ozet" key="ozet" aria-hidden="true">
        {OZET_ETIKET.map((e) => <OzetOlcut key={e} etiket={e} deger={CUBUK(132, "buyuk")} durum={CUBUK(170)} alt={CUBUK(140)} />)}
      </OzetBandi>
      {bolum(0)}
      {bolum(1)}
      {bolum(2)}
      {bolum(3)}
      </RaporYapragi>
      <span className="ui-gizli" role="status" aria-live="polite">Genel bakış yükleniyor…</span>
      </div>
    </Sayfa>
  );
}
