import { useEffect, useRef, useState } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { api, bellekten, ornekKip } from "../../api/client";
import type { FinansalEtki as FinansalEtkiT, FinansalEtkiGecmis, FinansBilesen, FinansDonemTur, FinansMercekAd, FinansNitelik, FinansRisk, FinansUyari, KalibrasyonOzeti, KuralSicil, PortfoyFinansalEtki, DengesizlikSaatlik, SayacRevizyonlar, YenidenUretim } from "../../api/types";
import { KAPI_AD, kesimKalan, saatlikOlcek, senaryoFarkMetni } from "../../lib/finansRisk";   // F2 (02.12.2026)
import { MERCEK_ACIKLAMA, MERCEK_AD, MODEL_SEKMESI, REJIM_AD, UYARI_SINIF, basabasHesap, kapsamaOzeti, mercekSec, modelDurumu, selaleVerisi, sorumluMetni } from "../../lib/finansMercek";   // F1 (02.12.2026): saf yardımcılar
import { FINANS_NITELIK as NITELIK } from "../../lib/durum";
import { donemEtiket, donemSecenekleri, TUR_AD } from "../../lib/donem";   // v2.595: ortak dönem seçenekleri
import { Cipler, HesapDurumu, IskeletHucre, IskeletSatir, type IskeletSutun, Kart, Katla, Kpi, KpiIskeleti, KunyeIskeleti, ListeIskeleti, MetinIskeleti, SatirlarIskeleti, Sayfa, sayiTr, YerTutucu } from "./parcalar";
import { ModulNotu } from "./Abonelik";   // v2.609 (Faz 6 F6-D): kapalı özellik notu (uyarı kipi)
import { gunYaz, sonGunYaz, tarihBicimi, yuzdeTr } from "../../lib/bicim";   // 16.11 inceleme: gün/son gün yardımcıları ortak

/** v2.584 (Faz 2 F2-F) — Finansal etki: seçilen dönemde planlanan ve gerçekleşen üretim, sapma ve tahmini mali karşılığı. Var olan hesapların
 *  (dengesizlik, KGÜP sapma tutarı, tarife, YEKDEM, kayıp ayrışımı, mutabakat) aynı saat kümesinde derlenmiş hâlidir; formül yazmaz. Her satır
 *  niteliğini taşır: resmî (EPİAŞ bildirimi) › hesaplanan (EPİAŞ fiyatıyla yeniden hesap) › sözleşme tahmini (tarife varsayımı) › senaryo › eksik.
 *  İşaret: artı santral lehine (alacak), eksi aleyhine (borç). Toplama yalnız satış geliri, dengesizlik ve KGÜP sapma tutarı girer; resmî satırlar,
 *  DSG, göstergeler, üretim düşüklüğü ve ileriye dönük maruziyet yan yana gösterilir, toplanmaz (çift sayım yok). */
const ONERI_SINIF: Record<string, string> = { eylem: "rozet-dikkat", oneri: "rozet-notr", bilgi: "rozet-notr" };   // G3-B QA İ-1: eylem (uyarı) > öneri (nötr) hiyerarşisi
const SAYFA_AD: Record<string, string> = { tahminler: "Tahminler", kgup: "KGÜP", mutabakat: "Mutabakat", santralim: "Santralim", kurulus: "Ayarlar", veri: "Veri yükleme", olaylar: "Olay kaydı", hakkinda: "Hakkında", sayac: "Sayaç" };
const sol = { textAlign: "left" as const };
const yaz = (v: number | null | undefined, ondalik = 0) => v == null ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(v), ondalik)}`;
const isaretli = (v: number | null | undefined, ondalik = 0) => v == null ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${sayiTr(Math.abs(v), ondalik)}`;
const binTl = (v: number | null | undefined) => v == null ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(v) / 1000, 1)}`;
const saatYaz = (iso: string | null | undefined) => iso ? tarihBicimi("tr-TR", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(iso)) : "—";

function Rozet({ n, kucuk = true }: { n: FinansNitelik; kucuk?: boolean }) {
  const x = NITELIK[n] ?? NITELIK.eksik;
  return <span className={`rozet ${kucuk ? "rozet-kucuk " : ""}${x.sinif}`} title={x.aciklama}>{x.etiket}</span>;
}

function BilesenSatiri({ b }: { b: FinansBilesen }) {
  return (
    <tr className={b.toplanir ? undefined : "soluk"}>
      <td style={{ ...sol, whiteSpace: "normal" }}>{b.ad}{b.notlar.length > 0 && <div className="hucre-alt soluk" style={{ whiteSpace: "normal", maxWidth: "48ch" }}>{b.notlar[0]}</div>}</td>
      <td className="mono" style={{ fontWeight: b.toplanir ? 600 : 400 }}>{yaz(b.tutar_tl)}</td>
      <td className="mono">{b.alacak_tl == null ? "—" : sayiTr(b.alacak_tl, 0)}</td>
      <td className="mono">{b.borc_tl == null ? "—" : sayiTr(b.borc_tl, 0)}</td>
      <td><Rozet n={b.nitelik} /></td>
      <td className="mono">{b.kapsam_saat != null && b.beklenen_saat ? `${sayiTr(b.kapsam_saat)} / ${sayiTr(b.beklenen_saat)}` : "—"}</td>
      <td style={{ ...sol, whiteSpace: "normal" }} className="soluk">{b.kaynak || "—"}</td>
    </tr>);
}

/** F1 (02.12.2026, Faz 2 04 talimatı): dört sekme — paylaşılan santral/dönem/girdi seçicileri sayfa başlığında; sekme hash'e yazılmaz, oturum içinde hatırlanır. */
type Sekme = "ozet" | "risk" | "mutabakat" | "model";
const SEKMELER: { kod: Sekme; ad: string; alt: string }[] = [
  { kod: "ozet", ad: "Özet ve maliyet kırılımı", alt: "mercek, bileşenler, şelale, DSG, saatlik maliyet" },
  { kod: "risk", ad: "Yarın riski ve KGÜP", alt: "önümüzdeki günler, program, senaryo motoru bekleniyor" },
  { kod: "mutabakat", ad: "Mutabakat ve izlenebilirlik", alt: "resmî bildirim, kural sicili, veri kaynağı, anlık görüntüler" },
  { kod: "model", ad: "Model katkısı ve başabaş", alt: "kanıt yok, ölçüm sürüyor" },
];
const SEKME_ANAHTAR = "pvq_fem_sekme";
const sekmeOku = (): Sekme => { try { const v = localStorage.getItem(SEKME_ANAHTAR); return (SEKMELER.some((s) => s.kod === v) ? v : "ozet") as Sekme; } catch { return "ozet"; } };
const sekmeYaz = (v: Sekme) => { try { localStorage.setItem(SEKME_ANAHTAR, v); } catch { /* özel pencere */ } };
const SAYFA_ALT = "Seçilen dönemde planlanan ve gerçekleşen üretim, aradaki fark ve bunun tahmini mali karşılığı. Tutarlar PVQuant'ın yeniden hesabıdır; EPİAŞ uzlaştırma sonucu değildir. Resmî değerler ayrıca işaretlenir; eksi tutar santralin ödediğidir.";   // 18.11: sayfa ve iskelet aynı açıklama (yeniden akış yok)

/** 18.11 Parti 2 (aşamalı çizim): kart başlıkları ve açıklamaları tek yerde — sayfa ve yükleme çerçevesi aynı metni basar (çerçeve gerçek başlık taşır). */
const KART = {
  bilesenler: { baslik: "Finansal sonuç bileşenleri", alt: "Aynı saat kümesinden derlenen satırlar; toplama yalnız ilk grup girer. Alacak ve borç ayrı sütunlarda, net tutar işaretli." },
  resmi: { baslik: "Resmî bildirimle karşılaştırma", alt: "Ay döneminde EPİAŞ uzlaştırma bildiriminin dengesizlik ve KGÜP sapma kalemleri, PVQuant hesabıyla yan yana. Bildirim esastır." },
  oneri: { baslik: "Ne yapmalı", alt: "Bu dönemin verisinden türeyen gözlemler. Eylem: var olan bir sayfada yapılabilir; öneri: değerlendirin; bilgi: hesabın sınırı. PVQuant piyasaya teklif vermez, santralı işletmez." },
  dusukluk: { baslik: "Üretim düşüklüğü", alt: "Beklenen üretim ile gerçekleşen arasındaki fark, nedenine göre. TL karşılığı satış fiyatıyla gelir kaybı tahminidir; uzlaştırma kalemi değildir ve dengesizlik satırıyla toplanmaz." },
  ufuk: { baslik: "Önümüzdeki günler", alt: "Gelecek günlerin programı ile son dönemin planlanan MWh başına net uzlaştırma oranının çeyreklerinden türeyen aralık. Senaryodur; vaat değildir." },
  hesap: { baslik: "Hesap bilgileri", alt: "Bu sonucun hangi varsayımlarla üretildiği; aynı varsayımlarla yeniden üretilebilir." },
  // F1 (02.12.2026): sekme panelleri — sayfa ve çerçeve aynı metni basar
  dsg: { baslik: "Dengeden Sorumlu Grup (DSG)", alt: "DSG içinde hesaplanan dengesizlik tutarı bağımsız tutarın yerine geçer; ikisi toplanmaz. Netleşme farkı bilgi satırıdır, sözleşmeye bağlıdır." },
  saatlik: { baslik: "Saatlik maliyetler", alt: "Dönem penceresindeki saatlerin dengesizlik ve KGÜP sapma tutarları; Doğruluk ve Mutabakat ile aynı saatlik hesap. Açılınca yüklenir." },
  kgup: { baslik: "Üretim programı (KGÜP)", alt: "Programı KGÜP sayfası üretir ve TPYS'ye bildirilmiş sürümleri saklar; bu sekme onu değiştirmez, yalnız bağlar." },
  kaynak: { baslik: "Veri kaynağı", alt: "Sonucun hangi ölçüm, program ve fiyat sürümünden hesaplandığı. Ön sonuç (hesaplanan) ile resmî sonuç (EPİAŞ bildirimi) ayrı işaretlenir." },
  sicil: { baslik: "Mevzuat parametreleri", alt: "Hesapta kullanılan kural sicili: değer, yürürlük, dayanak ve doğrulama durumu. Çıkarım ya da belirsiz kayıtlar sonuçta aynı etiketle taşınır." },
} as const;
const KPI_BILGI = {
  planlanan: "Üretim programı: TPYS'ye bildirildiği beyan edilen KGÜP varsa o, yoksa bir gün önce 15:30'dan önceki son PVQuant tahmini. Ölçümsüz saatlerin programı da sayılır.",
  gerceklesen: "Ölçülen üretim: SCADA brüt AC ya da santral ayarına göre bağlantı noktası sayacı (net). Ölçümü olmayan saat sıfır sayılmaz, toplama girmez.",
  fark: "Gerçekleşen − program, yalnız hem program hem ölçüm olan saatlerde. Artı fazla üretim, eksi eksik üretim. Mali karşılığı enerji dengesizlik satırındadır.",
  etki: "Enerji satışı + enerji dengesizlik tutarı + KGÜP sapma tutarı, net. Resmî satırlar, DSG, göstergeler, üretim düşüklüğü ve maruziyet bu toplama girmez.",
} as const;

/** 18.11: bellekteki sonuç — pozisyon «program» ise finansal etki, değilse senaryo yolu (api.* ile aynı yol kurucular); bileşen dışında, efekt bağımlılığı olmasın diye saf. */
const bellektekiSonuc = (plantId: string, kod: string, uretim: string | null, pozisyon: "program" | "uretim") =>
  pozisyon === "program" ? bellekten.finansalEtki(plantId, kod, uretim) : bellekten.finansalEtkiSenaryo(plantId, kod, pozisyon, null, uretim);

export function FinansalEtki({ plantId }: { plantId: string }) {
  const ds = useDamgaSurumu();
  const [tur, setTur] = useState<FinansDonemTur>("ay");
  const [kod, setKod] = useState<string>(() => donemSecenekleri("ay")[1]?.kod ?? donemSecenekleri("ay")[0].kod);   // varsayılan son tam ay
  const [uretim, setUretim] = useState<string | null>(null);
  const [pozisyon, setPozisyon] = useState<"program" | "uretim">("program");
  const [sekme, setSekme] = useState<Sekme>(sekmeOku);
  const [mercek, setMercek] = useState<FinansMercekAd>("nakit");           // F0 K1: varsayılan nakit (C1)
  const [kapsam, setKapsam] = useState<"santral" | "portfoy">("santral");  // F1: santral / portföy görünümü (aynı dönem)
  // 18.11 Finansal etki (Grup 1): sonuç BAYAT-ÖNCE (santral/dönem/üretim/pozisyon geçişinde bellekte olan anında, ağdan tazelenir; tazeleme düşerse
  // bellekteki kalır); sayfa .akis bölüm ritminde (çiftler .sira-2, eşit sütun); sayfaya özel iskelet (başlık + seçici anında, 4 KPI + bileşenler kartı).
  const [o, setO] = useState<FinansalEtkiT | null | undefined>(() => bellektekiSonuc(plantId, kod, uretim, pozisyon));
  const [gecmis, setGecmis] = useState<FinansalEtkiGecmis | null | undefined>(undefined);
  const [gecmisAcik, setGecmisAcik] = useState(false);   // 18.11 Parti 2: kapalı «Kayıtlı sürümler» alanında yer tutucu çizilmez (kalıcı iskelet parçası ölçüldü)
  const gecmisAcikRef = useRef(false);   // efekt bağımlılığı olmadan: açıkken dönem/santral değişirse liste yeniden yüklenir (son kontrol bulgusu)
  const [hataKodu, setHataKodu] = useState<string | null>(null);   // 18.11 yükleme düzeltmesi: hata türü ayrılır (geçersiz dönem / sunucu / ağ); bellekte sonuç varsa o kalır, hata gösterilmez
  const secenekler = donemSecenekleri(tur);
  useEffect(() => {
    let acik = true; setO(bellektekiSonuc(plantId, kod, uretim, pozisyon)); setGecmis(undefined); setHataKodu(null);
    if (gecmisAcikRef.current) api.finansalEtkiGecmis(plantId, kod).then((v) => { if (acik) setGecmis(v); }, () => { if (acik) setGecmis(null); });
    const istek = pozisyon === "program" ? api.finansalEtki(plantId, kod, uretim) : api.finansalEtkiSenaryo(plantId, kod, pozisyon, null, uretim);
    istek.then((v) => { if (acik) setO(v); }, (h: unknown) => { if (acik) { setO((e) => e ?? null); setHataKodu(hataKoduOku(h)); } });
    return () => { acik = false; };
  }, [plantId, kod, uretim, pozisyon, ds]);
  const turDegis = (t: FinansDonemTur) => { setTur(t); const s = donemSecenekleri(t); setKod((t === "ay" || t === "ceyrek" || t === "yil") && s[1] ? s[1].kod : s[0].kod); };
  const gecmisAc = () => { if (gecmis === undefined) api.finansalEtkiGecmis(plantId, kod).then(setGecmis, () => setGecmis(null)); };
  const secici = (
    <span className="dugme-sira">
      <select className="girdi" value={tur} onChange={(e) => turDegis(e.target.value as FinansDonemTur)} aria-label="Dönem türü">
        {(Object.keys(TUR_AD) as FinansDonemTur[]).map((t) => <option key={t} value={t}>{TUR_AD[t]}</option>)}</select>
      <select className="girdi" value={kod} onChange={(e) => setKod(e.target.value)} aria-label="Dönem">
        {secenekler.map((s) => <option key={s.kod} value={s.kod}>{s.etiket}</option>)}</select>
      <select className="girdi" value={uretim ?? ""} onChange={(e) => setUretim(e.target.value || null)} aria-label="Üretim girdisi" title="Gerçekleşen üretimin kaynağı: santral ayarı (Sayaç sayfasındaki kalıcı seçim), SCADA ya da yüklü saatlerde sayaç (geçici görünüm)">
        <option value="">üretim: santral ayarı</option><option value="scada">üretim: SCADA (geçici)</option><option value="sayac">üretim: sayaç, yüklü saatlerde (geçici)</option></select>
      <select className="girdi" value={pozisyon} onChange={(e) => setPozisyon(e.target.value as "program" | "uretim")} aria-label="Satış pozisyonu senaryosu" title="Senaryo: satışın programa eşit sayılması (varsayılan) ya da üretildiği kadar satış (dengesizlik alıcıda, yalnız KGÜP sapma tutarı kalır). Senaryo kaydedilmez.">
        <option value="program">pozisyon: santral ayarı</option><option value="uretim">senaryo: üretildiği kadar satış</option></select>
    </span>);
  // 18.11 yükleme düzeltmesi (ÖLÇÜLDÜ): çerçeve ve içerik ayrı köklerdi (çerçeve bileşeni / Sayfa) → her dönem/santral/girdi değişiminde bütün ağaç,
  // dönem seçicileri dâhil yeniden takılıyordu (klavye odağı body'ye düşüyordu; CLS ölçümü kör kalıyordu). Artık tek <Sayfa> kökü: başlık ve seçiciler
  // sabit, kartlar yerinde kalır, yalnız gövdeler iskeletten içeriğe geçer. «Kayıtlı sürümler» alanı iki durumda da aynı öğe (açıkken yüklenir).
  const gecmisDetay = (
    <details className="aciklama" onToggle={(e) => { gecmisAcikRef.current = e.currentTarget.open; setGecmisAcik(e.currentTarget.open); gecmisAc(); }}>
      <summary>Kayıtlı sürümler ve varsayımların geçmişi</summary>
      {!gecmisAcik ? null : gecmis === undefined ? <YerTutucu yukseklik={48} /> : gecmis === null ? <p className="soluk">Sürüm listesi alınamadı.</p> : gecmis.surumler.length === 0 ? <p className="soluk" style={{ margin: 0 }}>Bu dönem için kayıtlı sürüm yok; gece hesabı ilk kaydı oluşturur.</p> : (
        <div className="grafik-kaydir"><table className="veri sayisal dar">
          <thead><tr><th style={sol}>Hesap zamanı</th><th>Toplam (TL)</th><th style={sol}>Nitelik</th><th style={sol}>Üretim girdisi</th><th style={sol}>Kural</th></tr></thead>
          <tbody>{gecmis.surumler.map((s) => <tr key={s.id}><td style={sol}>{saatYaz(s.hesap_zamani)}</td><td className="mono">{yaz(s.toplam?.tutar_tl)}</td><td style={sol}><Rozet n={s.toplam?.nitelik ?? "eksik"} /></td><td style={sol}>{s.uretim_girdisi === "sayac" ? "sayaç" : "SCADA"}</td><td style={sol} className="mono">{String((s.varsayimlar as { kural_surumu?: string | null }).kural_surumu ?? "—")}</td></tr>)}</tbody>
        </table></div>)}
    </details>);
  const senaryo = o?.meta.senaryo;
  const sekmeDegis = (v: Sekme) => { setSekme(v); sekmeYaz(v); };
  const sekmeBar = (
    <div className="sekme fem-sekme" role="tablist" aria-label="Finansal Etki Merkezi bölümleri">
      {SEKMELER.map((t) => <button key={t.kod} type="button" role="tab" aria-selected={sekme === t.kod} aria-pressed={sekme === t.kod} title={t.alt} onClick={() => sekmeDegis(t.kod)}>{t.ad}</button>)}
    </div>);
  const ctx: Baglam = { plantId, kod, mercek, setMercek, kapsam, setKapsam, gecmisDetay };
  return (
    <Sayfa baslik="Finansal Etki Merkezi" alt={SAYFA_ALT} sag={secici}>
      <ModulNotu kod="finansal_etki" />
      {sekmeBar}
      {senaryo ? <p className="form-not t-ikincil" style={{ margin: "12px 0 0", color: "var(--uyari-metin)" }}><b>Senaryo görünümü:</b> {senaryo.etiket}. {senaryo.not}</p> : null}
      <div className="sekme-panel" role="tabpanel" aria-label={SEKMELER.find((t) => t.kod === sekme)?.ad}>
        {sekme === "model" ? <ModelSekmesi plantId={plantId} o={o} /> : o === undefined ? cerceve(kod, gecmisDetay, sekme) : o === null ? <FinansalEtkiHata kodu={hataKodu} /> : icerik(o, ctx, sekme)}
      </div>
    </Sayfa>
  );
}

type Baglam = { plantId: string; kod: string; mercek: FinansMercekAd; setMercek: (m: FinansMercekAd) => void; kapsam: "santral" | "portfoy"; setKapsam: (k: "santral" | "portfoy") => void; gecmisDetay: React.ReactNode };

/** Yüklenmiş sonuç — sekmeye göre bölümler (düz işlevler: çerçeveyle aynı öğe türleri aynı konumda kalsın, kartlar yeniden takılmasın). */
function icerik(o: FinansalEtkiT, ctx: Baglam, sekme: Sekme) {
  if (sekme === "ozet") return ctx.kapsam === "portfoy" ? <div className="akis"><KapsamSecici ctx={ctx} /><PortfoyPaneli kod={ctx.kod} /></div> : bolumOzet(o, ctx);
  if (sekme === "risk") return bolumRisk(o, ctx.plantId);
  return bolumMutabakat(o, ctx);
}

function KapsamSecici({ ctx }: { ctx: Baglam }) {
  return (
    <div className="ozet-bas">Kapsam
      <span className="sag"><span className="sekme" role="group" aria-label="Kapsam">
        <button type="button" aria-pressed={ctx.kapsam === "santral"} onClick={() => ctx.setKapsam("santral")}>Santral</button>
        <button type="button" aria-pressed={ctx.kapsam === "portfoy"} onClick={() => ctx.setKapsam("portfoy")}>Portföy</button></span></span>
    </div>);
}

/** Sekme 1 — özet ve maliyet kırılımı: uyarılar, dönem KPI'ları, mercek seçici + bileşenler, şelale, DSG ayrı panel, saatlik maliyet, düşüklük, öneriler. */
function bolumOzet(o: FinansalEtkiT, ctx: Baglam) {
  const u = o.uretim; const uz = o.uzlastirma; const r = uz.resmi; const du = o.dusukluk; const m = o.meta;
  const mk = mercekSec(o, ctx.mercek); const top = mk.toplam;
  const toplananlar = mk.bilesenler.filter((b) => b.toplanir); const digerleri = [...mk.bilesenler.filter((b) => !b.toplanir), ...o.bilesenler.filter((b) => !b.toplanir && !mk.bilesenler.some((x) => x.kod === b.kod))];
  const resmiEdt = r.bilesenler.find((b) => b.kod === "dengesizlik_resmi");
  const kapsama = u.gerceklesen.kapsama; const th = du.tahmin_hatasi;
  const durumMetni = o.kayitli ? `gece hesabı ${saatYaz(o.hesap_zamani ?? m.hesap_zamani)}` : m.senaryo ? "senaryo hesabı" : "anlık hesap";
  const rejim = o.mercekler?.rejim ?? m.rejim ?? null; const sorumlu = o.mercekler?.dengesizlik_sorumlusu ?? m.dengesizlik_sorumlusu ?? null;
  const selale = selaleVerisi(mk.bilesenler, top);
  return (
      <div className="akis">
      <KapsamSecici ctx={ctx} />
      <Uyarilar uyarilar={o.uyarilar} plantId={ctx.plantId} />
      <section className="bolum">
      <div className="ozet-bas">Dönem<span className="sag">{o.donem.etiket}</span></div>
      <div className="ızgara satir-4 fem-kpi">
        <Kpi birincil etiket={`Tahmini finansal etki (${mk.ad === "eski" ? "eski hesap" : MERCEK_AD[mk.ad].toLowerCase() + " merceği"})`} bilgi={`${mk.ad === "eski" ? KPI_BILGI.etki : MERCEK_ACIKLAMA[mk.ad]} ${top.isaret}.`}
          deger={binTl(top.tutar_tl)} birim={top.tutar_tl == null ? undefined : "bin TL"}
          ikinci={resmiEdt ? { etiket: "EPİAŞ bildirimi, dengesizlik", deger: `${binTl(resmiEdt.tutar_tl)} bin TL` } : undefined}
          alt={<><Rozet n={top.nitelik} /> <HesapDurumu d={m.hesap_durumu} /> {top.giren.length ? `${top.giren.length} bileşen toplandı` : "toplanacak bileşen yok"}{top.eksik.length ? `; eksik: ${top.eksik.length}` : ""}</>} />   {/* v2.605 (F4-K): hesap durumu (tam / kısmi / senaryo) */}
        <Kpi etiket={`Planlanan üretim (${(o.donem.etiket ?? o.donem.kod).replace(" (süren dönem, bugüne kadar)", ", süren")})`} bilgi={KPI_BILGI.planlanan}
          deger={u.planlanan.mwh == null ? "—" : sayiTr(u.planlanan.mwh, 1)} birim={u.planlanan.mwh == null ? undefined : "MWh"}
          alt={`${u.planlanan.kaynak_etiket}; ${sayiTr(u.planlanan.saat)} saat${u.planlanan.tamamlanan_saat ? `, ${sayiTr(u.planlanan.tamamlanan_saat)} saati tahmin arşivinden` : ""}`} />
        <Kpi etiket="Gerçekleşen üretim" ton="amber" bilgi={KPI_BILGI.gerceklesen}
          deger={u.gerceklesen.mwh == null ? "—" : sayiTr(u.gerceklesen.mwh, 1)} birim={u.gerceklesen.mwh == null ? undefined : "MWh"}
          ikinci={{ etiket: "Ölçülen saat", deger: `${sayiTr(u.gerceklesen.saat)} / ${sayiTr(u.gerceklesen.beklenen_saat)}`, birim: "saat" }}
          alt={`${u.gerceklesen.sinir_etiket}${kapsama?.kapsama_pct != null ? `; kapsama ${yuzdeTr(kapsama.kapsama_pct, 0)}` : ""}`} />
        <Kpi etiket="Üretim ve program farkı" bilgi={KPI_BILGI.fark}
          deger={isaretli(u.sapma.mwh, 1)} birim={u.sapma.mwh == null ? undefined : "MWh"}
          ikinci={u.sapma.pct != null ? { etiket: u.sapma.yon === "fazla" ? "Fazla üretim" : u.sapma.yon === "eksik" ? "Eksik üretim" : "Dengede", deger: yuzdeTr(Math.abs(u.sapma.pct), 1), birim: "programın" } : undefined}
          alt={u.sapma.mwh == null ? "program ve ölçüm aynı saatlerde yok" : `${sayiTr(u.sapma.ortak_saat)} ortak saat${u.sapma.tahmine_gore_mwh != null ? `; gün öncesi tahmine göre ${isaretli(u.sapma.tahmine_gore_mwh, 1)} MWh` : ""}`} />
      </div>
      <Kart baslik={KART.bilesenler.baslik} alt={mk.ad === "eski" ? KART.bilesenler.alt : MERCEK_ACIKLAMA[mk.ad]}
        sag={<span className="dugme-sira">
          {o.mercekler ? <span className="sekme" role="group" aria-label="Mercek">
            {(["nakit", "performans"] as FinansMercekAd[]).map((a) => <button key={a} type="button" aria-pressed={ctx.mercek === a} onClick={() => ctx.setMercek(a)}>{MERCEK_AD[a]}</button>)}</span> : null}
          <Cipler items={[rejim ? `rejim: ${REJIM_AD[rejim] ?? rejim}` : null, `${sayiTr(o.donem.saat)} saat`, uz.fiyat.senaryo_saat > 0 ? `${sayiTr(uz.fiyat.senaryo_saat)} saat senaryo fiyatı` : "EPİAŞ fiyatı", uz.hesaplanamayan_saat > 0 && `${sayiTr(uz.hesaplanamayan_saat)} saat hesaplanamadı`, durumMetni]} /></span>}>
        {mk.kaynak === "eski_kayit" ? <p className="soluk t-ikincil" style={{ margin: "0 0 10px" }}>{mk.notlar[0]}</p> : null}
        <div className="sira-2 fem-selale-satir">
          <Selale adimlar={selale.adimlar} enb={selale.enb} eksik={selale.eksik} />
          <dl className="kunye fem-kunye-dar">
            <div><dt>Gelir tabanı</dt><dd>{rejim ? REJIM_AD[rejim] ?? rejim : "—"}<span className="kunye-not">{o.gelir.tarife.etiket}{o.gelir.tarife.ortalama_fiyat_tl_mwh != null && ` · ortalama ${sayiTr(o.gelir.tarife.ortalama_fiyat_tl_mwh, 0)} TL/MWh`}</span></dd></div>
            <div><dt>Dengesizlik sorumlusu</dt><dd>{sorumlu ? sorumluMetni(sorumlu, rejim) : "—"}{sorumlu && !sorumlu.dogrulandi && <span className="kunye-not">{sorumlu.kaynak}</span>}</dd></div>
            <div><dt>Sistem yönü</dt><dd>{uz.fiyat.yon_eksik_saat ? `${sayiTr(uz.fiyat.yon_eksik_saat)} saat yön verisi yok (hesaplanmadı)` : uz.fiyat.yon_varsayilan_saat ? `${sayiTr(uz.fiyat.yon_varsayilan_saat)} saat dengede varsayıldı (senaryo fiyatı)` : "EPİAŞ sistem yönünden (saatlik)"}<span className="kunye-not">katsayılar sistem yönüne göre seçilir, santralın sapma işaretinden türetilmez</span></dd></div>
            <div><dt>Sonuç niteliği</dt><dd><Rozet n={top.nitelik} /> <HesapDurumu d={m.hesap_durumu} /><span className="kunye-not">{o.kayitli ? "kayıtlı anlık görüntü" : "anlık hesap; EPİAŞ uzlaştırma sonucu değildir"}</span></dd></div>
          </dl>
        </div>
        <div className="grafik-kaydir"><table className="veri sayisal">
          {BILESEN_BASLIK}
          <tbody>
            {toplananlar.map((b) => <BilesenSatiri key={b.kod} b={b} />)}
            <tr style={{ fontWeight: 600 }}><td style={sol}>Toplam</td><td className="mono">{yaz(top.tutar_tl)}</td><td className="mono">{top.alacak_tl == null ? "—" : sayiTr(top.alacak_tl, 0)}</td><td className="mono">{top.borc_tl == null ? "—" : sayiTr(top.borc_tl, 0)}</td>
              <td><Rozet n={top.nitelik} /></td><td className="mono">—</td><td style={{ ...sol, whiteSpace: "normal" }} className="soluk">{mk.etiket}</td></tr>
            {digerleri.length > 0 && <tr><td colSpan={7} className="etiket-ust" style={{ ...sol, paddingTop: 14 }}>Toplama girmeyen satırlar</td></tr>}
            {digerleri.map((b) => <BilesenSatiri key={b.kod} b={b} />)}
          </tbody>
        </table></div>
        <details className="aciklama">
          <summary>Satırların notları ve neden farklı oldukları</summary>
          <ul className="not-listesi">
            {o.bilesenler.filter((b) => b.notlar.length > 0).map((b) => <li key={b.kod}><b>{b.ad}:</b> {b.notlar.join(" ")}</li>)}
            {uz.notlar.map((n) => <li key={n}>{n}</li>)}
            {o.gelir.notlar.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </details>
      </Kart>
      </section>
      <section className="bolum">
      <div className="ozet-bas">DSG ve saatlik maliyet<span className="sag">yerine geçer, toplama girmez</span></div>
      <div className="sira-2">
        <DsgPaneli uz={uz} plantId={ctx.plantId} />
        <SaatlikMaliyet plantId={ctx.plantId} pencereGun={m.pencere_gun} />
      </div>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Düşüklük ve eylem<span className="sag">neden ve öneriler</span></div>
      <div className="sira-2">
        <Kart baslik={KART.dusukluk.baslik} alt={KART.dusukluk.alt}>
          <dl className="kunye">
            <div><dt>Program farkı</dt><dd>{th.n_saat ? <>eksik {sayiTr(th.eksik_mwh ?? 0, 1)} MWh, fazla {sayiTr(th.fazla_mwh ?? 0, 1)} MWh <span className="kunye-not">({th.program}; mali karşılığı dengesizlik satırında)</span></> : <span className="kunye-durum eksik">Hesaplanamadı</span>}</dd></div>
            <div><dt>Tahmin hatası</dt><dd>{th.wmape != null ? <span className="kunye-sayi">{yuzdeTr(th.wmape, 1)}</span> : <span className="kunye-durum eksik">Hesaplanamadı</span>}{th.wmape != null && <span className="kunye-not"> saatlik toplam hata oranı, bağımsız doğrulama (Doğruluk sayfası)</span>}</dd></div>
            <div><dt>Enerji performansı</dt><dd>{du.kayip?.epi != null ? <span className="kunye-sayi">{sayiTr(du.kayip.epi * 100, 1)}</span> : <span className="kunye-durum eksik">Hesaplanamadı</span>}{du.kayip?.epi != null && <span className="kunye-not"> gerçekleşen / beklenen, yüzde</span>}</dd></div>
          </dl>
          {du.kayip?.durum === "ok" ? (
            <div className="grafik-kaydir" style={{ marginTop: 10 }}><table className="veri sayisal dar">
              <thead><tr><th style={sol}>Neden sınıfı</th><th>Saat</th><th>Kayıp (kWh)</th><th>Gelir kaybı (TL)</th></tr></thead>
              <tbody>{du.siniflar.filter((s) => s.saat > 0).map((s) => <tr key={s.kod}><td style={{ ...sol, whiteSpace: "normal" }}>{s.ad}</td><td className="mono">{sayiTr(s.saat)}</td><td className="mono">{s.kayip_kwh == null ? "—" : sayiTr(s.kayip_kwh, 0)}</td><td className="mono">{s.kayip_tl == null ? "—" : sayiTr(s.kayip_tl, 0)}</td></tr>)}</tbody>
            </table></div>
          ) : <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>{du.kayip?.durum === "yetersiz" ? "Dönemde üretim mümkün saat yetersiz; neden ayrışımı yapılmadı." : "Beklenen üretim verisi olmadığından neden ayrışımı yapılmadı."}</p>}
          <ul className="not-listesi">
            {du.bilesenler.map((b) => <li key={b.kod}><b>{b.ad}:</b> {b.tutar_tl == null ? b.notlar[0] ?? "hesaplanmadı" : `${yaz(b.tutar_tl)} TL`} <Rozet n={b.nitelik} /></li>)}
            {du.sozlesme?.not && <li className="soluk">{du.sozlesme.not}</li>}
          </ul>
        </Kart>
        <Kart baslik={KART.oneri.baslik} alt={KART.oneri.alt}>
          {o.oneriler.length === 0 ? <div className="bos-durum"><div className="bos-bas">Dikkat gerektiren bir gözlem yok</div><p>Program, ölçüm, fiyat verisi ve bildirim bu dönem için yeterli; hesap tam kapsamlı.</p></div> : (
            <ul className="not-listesi">
              {o.oneriler.map((x) => (
                <li key={x.kod} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                  <span className={`rozet rozet-kucuk ${ONERI_SINIF[x.tur] ?? "rozet-notr"}`} style={{ flex: "0 0 auto", marginTop: 2 }}>{x.tur_ad}</span>
                  <span>{x.metin}{x.dayanak ? <span className="soluk"> ({x.dayanak})</span> : null}{x.sayfa && SAYFA_AD[x.sayfa] ? <> <a href={`#${x.sayfa}/${ctx.plantId}`}>{SAYFA_AD[x.sayfa]} sayfasına git</a></> : null}</span>
                </li>))}
            </ul>)}
        </Kart>
      </div>
      </section>
      </div>
  );
}

/** Sekme 2 — yarın riski ve KGÜP: var olan ileriye dönük aralık + KGÜP sayfasına derin bağ; beklenen maliyet motoru (F2) GÖSTERİLMEZ (dürüst bekleyen durum). */
function bolumRisk(o: FinansalEtkiT, plantId: string) {
  const ma = o.maruziyet; const u = o.uretim;
  return (
      <div className="akis">
      <section className="bolum">
      <div className="ozet-bas">Önümüzdeki günler<span className="sag">program ve aralık</span></div>
      <RiskPaneli plantId={plantId} />
      <div className="sira-2">
        <Kart baslik={KART.ufuk.baslik} alt={KART.ufuk.alt}
          sag={<Cipler items={[`${sayiTr(ma.ufuk.gun)} gün`, ma.gecmis_gun > 0 && `son ${sayiTr(ma.gecmis_gun)} günün oranı`, ma.program_mwh != null && `${sayiTr(ma.program_mwh, 1)} MWh program`]} />}>
          <Katla ozet="Geçmiş oran göstergesi (naif)" not="son dönemin planlanan MWh başına net oranının çeyrekleri; dağılım değil, bilgi" className="fem-katla">
          {ma.nitelik !== "senaryo" || !ma.aralik_tl ? (
            <div className="bos-durum"><div className="bos-bas">Aralık hesaplanamadı</div><p>{ma.notlar.slice(1).join(" ") || "Gelecek günler için program ya da yeterli geçmiş yok."}</p></div>
          ) : (
            <>
              <dl className="kunye">
                <div><dt>Temkinli (çeyrek 1)</dt><dd><span className="kunye-sayi">{binTl(ma.aralik_tl.p25)} bin TL</span><span className="kunye-not">{isaretli(ma.oran_tl_mwh?.p25, 0)} TL/MWh</span></dd></div>
                <div><dt>Orta (ortanca)</dt><dd><span className="kunye-sayi">{binTl(ma.aralik_tl.p50)} bin TL</span><span className="kunye-not">{isaretli(ma.oran_tl_mwh?.p50, 0)} TL/MWh</span></dd></div>
                <div><dt>İyimser (çeyrek 3)</dt><dd><span className="kunye-sayi">{binTl(ma.aralik_tl.p75)} bin TL</span><span className="kunye-not">{isaretli(ma.oran_tl_mwh?.p75, 0)} TL/MWh</span></dd></div>
              </dl>
              <ul className="not-listesi">
                <li>Program kaynağı: {Object.entries(ma.kaynak).map(([k, v]) => `${v} saat ${k === "bildirilen" ? "bildirilen KGÜP" : "son tahmin"}`).join(", ") || "yok"}; dönem {gunYaz(ma.ufuk.bas)} – {sonGunYaz(ma.ufuk.bit)}.</li>
                <li>{ma.notlar[0]}</li>
              </ul>
            </>)}
          </Katla>
        </Kart>
        <Kart baslik={KART.kgup.baslik} alt={KART.kgup.alt}>
          <dl className="kunye">
            <div><dt>Bu dönemin programı</dt><dd>{u.planlanan.kaynak_etiket}<span className="kunye-not">{sayiTr(u.planlanan.bildirilen_saat)} saat bildirilen, {sayiTr(u.planlanan.oneri_saat)} saat öneri</span></dd></div>
            <div><dt>Gelecek günler</dt><dd>{Object.entries(ma.kaynak).map(([k, v]) => `${sayiTr(v)} saat ${k === "bildirilen" ? "bildirilen KGÜP" : "son tahmin"}`).join(", ") || "program yok"}<span className="kunye-not">{sayiTr(ma.ufuk.gun)} gün ufuk</span></dd></div>
            <div><dt>Beklenen maliyet</dt><dd>yukarıdaki risk panelinde<span className="kunye-not">senaryo dağılımı; bant kalibrasyon kapısı geçilmemişse gösterilmez</span></dd></div>
          </dl>
          <div className="dugme-sira" style={{ marginTop: 12 }}>
            <a className="dugme" href={`#kgup/${plantId}`}>KGÜP sayfasına git</a>
            <a className="dugme" href={`#tahminler/${plantId}`}>Tahminler</a>
          </div>
        </Kart>
      </div>
      </section>
      </div>
  );
}

/** F2 (02.12.2026) — saatlik finansal risk: kesim sayacı, kapı, gün kartları, saatlik çubuklar (beklenen + temkinli bıyığı), KGÜP kantil senaryoları, varsayımlar. */
function RiskPaneli({ plantId }: { plantId: string }) {
  const [r, setR] = useState<FinansRisk | null | undefined>(undefined);
  const [simdi, setSimdi] = useState(() => Date.now());
  useEffect(() => { let canli = true; setR(undefined); api.finansRisk(plantId, 3).then((v) => { if (canli) setR(v); }, () => { if (canli) setR(null); }); return () => { canli = false; }; }, [plantId]);
  useEffect(() => { const t = setInterval(() => setSimdi(Date.now()), 60_000); return () => clearInterval(t); }, []);
  if (r === undefined) return <Kart baslik="Beklenen maliyet (senaryo)" alt=" "><SatirlarIskeleti satir={5} /></Kart>;
  if (r === null) return <Kart baslik="Beklenen maliyet (senaryo)" alt=" "><div className="bos-durum"><div className="bos-bas">Risk hesabı alınamadı</div><p>{ornekKip ? "Örnek kipte risk hesabı yok." : "Risk ucuna ulaşılamadı (bu sürümde uç olmayabilir)."}</p></div></Kart>;
  const kesim = kesimKalan(r.kesim, simdi); const olcek = saatlikOlcek(r.saatlik); const ks = r.kgup_senaryolari;
  const ilkGun = r.gunler[0]; const kapiAd = KAPI_AD[r.kapi.durum] ?? r.kapi.durum;
  const fiyatCip = Object.entries(r.fiyat.kaynak_saat).map(([k, v]) => `${sayiTr(v)} saat ${k === "epias_gop" ? "gün öncesi PTF" : k === "epias" ? "EPİAŞ" : "senaryo fiyatı"}`).join(", ");
  const kaynakAd = (k: string) => k === "bildirilen" ? "bildirilen KGÜP" : k === "karisik" ? "kısmen bildirilen" : k === "son_tahmin" ? "son tahmin P50" : "program yok";
  return (
    <>
      <Kart baslik="Beklenen maliyet (senaryo)" alt="Gelecek günlerin programı için beklenen dengesizlik ve KGÜP sapma maliyeti: tahmin bandından üretilen senaryoların dağılımı. Vaat değildir; bildirim yalnız KGÜP sayfasında."
        sag={<Cipler items={[`${sayiTr(r.ufuk.gun)} gün`, `${sayiTr(r.n_senaryo)} senaryo`, fiyatCip, kapiAd]} />}>
        <div className="fem-kesim" role="status">
          <span className={`rozet rozet-kucuk ${kesim.gecti ? "rozet-notr" : "rozet-uyari"}`}>{kesim.gecti ? "kesim geçti" : "kesime kalan"}</span>
          <b className="mono">{kesim.metin}</b>
          <span className="soluk t-ikincil">{gunYaz(r.kesim.teslim_gunu)} teslimi için son bildirim {saatYaz(kesim.hedefIso)} ({r.kesim.dayanak})</span>
        </div>
        {!r.kalibre ? (
          <div className="bos-durum"><div className="bos-bas">Tahmin aralığı kalibre değil — beklenen maliyet gösterilmez</div>
            <p>{r.kapi.neden ?? r.kapi.aciklama ?? "Aralık içinde kalan günler kabul sınırında değil."} {r.kapi.picp80 != null ? `Son ${sayiTr(r.kapi.pencere_gun)} günde PICP80 ${yuzdeTr(r.kapi.picp80, 1)} (kabul ${r.kapi.kabul_araligi?.map((x) => yuzdeTr(x, 0)).join("–") ?? "—"}), ${sayiTr(r.kapi.n_gun)} gün.` : `Son ${sayiTr(r.kapi.pencere_gun)} günde değerlendirilebilir bant yok.`} Program ve bant bilgi amaçlıdır.</p></div>
        ) : (
          <div className="ızgara satir-4 fem-kpi" style={{ marginTop: 12 }}>
            <Kpi birincil etiket={`Yarın beklenen maliyet (${ilkGun ? gunYaz(ilkGun.tarih) : "—"})`} deger={ilkGun?.beklenen_tl != null ? binTl(ilkGun.beklenen_tl) : "—"} birim={ilkGun?.beklenen_tl != null ? "bin TL" : undefined}
              alt={ilkGun?.kantil_tl ? <>temkinli {binTl(ilkGun.kantil_tl.p10)} · ortanca {binTl(ilkGun.kantil_tl.p50)} · iyimser {binTl(ilkGun.kantil_tl.p90)} bin TL <Rozet n="senaryo" /></> : "—"}
              bilgi="Senaryo ortalaması; temkinli/iyimser senaryo dağılımının %10 ve %90 kantilleridir (gün toplamından; saatlik kantiller toplanmaz)." />
            <Kpi etiket="Dönem beklenen" deger={r.donem?.beklenen_tl != null ? binTl(r.donem.beklenen_tl) : "—"} birim={r.donem?.beklenen_tl != null ? "bin TL" : undefined}
              alt={r.donem?.kantil_tl ? `${binTl(r.donem.kantil_tl.p10)} … ${binTl(r.donem.kantil_tl.p90)} bin TL` : "—"} bilgi={`${sayiTr(r.ufuk.gun)} günün toplamı; dağılım senaryo toplamlarından.`} />
            <Kpi etiket="Dengesizlik / KÜPST payı" deger={ilkGun?.edt_kayip_tl != null ? binTl(ilkGun.edt_kayip_tl) : "—"} birim={ilkGun?.edt_kayip_tl != null ? "bin TL" : undefined}
              alt={ilkGun?.kupst_tl != null ? `KÜPST ${binTl(ilkGun.kupst_tl)} bin TL` : "—"} bilgi="Yarın için referansa göre dengesizlik kaybı ve KÜPST beklenen değerleri (ayrı kalemler)." />
            <Kpi etiket="Program (yarın)" deger={ilkGun?.bant_mwh.p50 != null ? sayiTr(ilkGun.bant_mwh.p50, 1) : "—"} birim={ilkGun?.bant_mwh.p50 != null ? "MWh" : undefined}
              alt={ilkGun ? `bant ${ilkGun.bant_mwh.p10 != null ? sayiTr(ilkGun.bant_mwh.p10, 1) : "—"} – ${ilkGun.bant_mwh.p90 != null ? sayiTr(ilkGun.bant_mwh.p90, 1) : "—"} MWh · ${kaynakAd(ilkGun.program_kaynak)}` : "—"} />
          </div>)}
        {r.saatlik.length > 0 && r.kalibre && (
          <figure className="fem-risk" aria-label="Yarının saatlik beklenen maliyeti">
            <svg viewBox="0 0 720 190" role="img" aria-describedby="fem-risk-aciklama" style={{ width: "100%", height: "auto", display: "block" }}>
              {(() => { const W = 720, SOL = 46, GEN = W - SOL - 8, UST = 10, YUK = 130; const bw = GEN / r.saatlik.length; const y = (v: number) => UST + YUK - (v / olcek.enb) * YUK;
                return (<>
                  <line x1={SOL} x2={W - 8} y1={UST + YUK} y2={UST + YUK} className="fem-risk-eksen" />
                  {[0.5, 1].map((k) => <g key={k}><line x1={SOL} x2={W - 8} y1={y(olcek.enb * k)} y2={y(olcek.enb * k)} className="fem-risk-izgara" /><text x={SOL - 6} y={y(olcek.enb * k) + 4} className="fem-risk-etiket" textAnchor="end">{sayiTr(olcek.enb * k / 1000, 1)}</text></g>)}
                  {r.saatlik.map((h, i) => { const b = Math.abs(h.beklenen_tl ?? 0), p = Math.abs(h.p90_tl ?? 0); const x = SOL + i * bw; const saat = new Date(h.zaman).getHours();
                    return (<g key={h.zaman} className="fem-risk-saat"><title>{`${String(saat).padStart(2, "0")}:00 · beklenen ${isaretli((h.beklenen_tl ?? 0) / 1000, 2)} bin TL · temkinli ${isaretli((h.p90_tl ?? 0) / 1000, 2)} · program ${sayiTr(h.program_mwh, 2)} MWh (${sayiTr(h.p10_mwh, 2)}–${sayiTr(h.p90_mwh, 2)}) · PTF ${sayiTr(h.ptf, 0)} ${h.fiyat_kaynak === "epias_gop" ? "gün öncesi" : "senaryo"}`}</title>
                      {p > 0 && <line x1={x + bw / 2} x2={x + bw / 2} y1={y(p)} y2={y(b)} className="fem-risk-biyik" />}
                      {b > 0 && <rect x={x + bw * 0.18} y={y(b)} width={bw * 0.64} height={UST + YUK - y(b)} rx={1.5} />}
                      {saat % 3 === 0 && <text x={x + bw / 2} y={UST + YUK + 16} className="fem-risk-etiket" textAnchor="middle">{String(saat).padStart(2, "0")}</text>}
                    </g>); })}
                </>); })()}
            </svg>
            <figcaption id="fem-risk-aciklama" className="soluk t-ikincil">Çubuk: saatin beklenen maliyeti (ortalama senaryo); ince çizgi: temkinli senaryo (yüzde doksan). Dikey eksen bin TL, saatler yerel; çubuk yüksekliği maliyet büyüklüğü (santral öder).</figcaption>
          </figure>)}
        {r.gunler.length > 1 && r.kalibre && (
          <div className="grafik-kaydir" style={{ marginTop: 10 }}><table className="veri sayisal dar">
            <thead><tr><th style={sol}>Gün</th><th>Program (MWh)</th><th>Bant (MWh)</th><th>Beklenen (bin TL)</th><th>Temkinli</th><th>İyimser</th><th>KÜPST payı</th></tr></thead>
            <tbody>{r.gunler.map((g) => <tr key={g.tarih}><td style={sol}>{gunYaz(g.tarih)}{g.program_kaynak !== "son_tahmin" ? <div className="hucre-alt soluk">{kaynakAd(g.program_kaynak)}</div> : null}</td>
              <td className="mono">{g.bant_mwh.p50 != null ? sayiTr(g.bant_mwh.p50, 1) : "—"}</td><td className="mono">{g.bant_mwh.p10 != null ? `${sayiTr(g.bant_mwh.p10, 1)} – ${sayiTr(g.bant_mwh.p90 ?? 0, 1)}` : "—"}</td>
              <td className="mono">{g.beklenen_tl != null ? binTl(g.beklenen_tl) : "—"}</td><td className="mono">{g.kantil_tl ? binTl(g.kantil_tl.p10) : "—"}</td><td className="mono">{g.kantil_tl ? binTl(g.kantil_tl.p90) : "—"}</td><td className="mono">{g.kupst_tl != null ? binTl(g.kupst_tl) : "—"}</td></tr>)}</tbody>
          </table></div>)}
        <Katla ozet="Varsayımlar ve kaynaklar" not={`kural ${r.kural_surumu ?? "—"}; yön ${r.yon.kaynak === "gecmis" ? `geçmiş ${sayiTr(r.yon.gun)} gün` : "varsayılan"}; yayılım ${r.fiyat.spread_kaynak === "gecmis" ? "geçmiş" : "varsayılan"}`} className="fem-katla">
          <ul className="not-listesi">{r.varsayimlar.map((v) => <li key={v.kod}>{v.metin}</li>)}{r.notlar.map((n) => <li key={n}>{n}</li>)}
            {r.kosu && <li>Tahmin hesabı: {saatYaz(r.kosu.run_at)}{r.kosu.mode ? ` · Mod ${r.kosu.mode}` : ""}.</li>}
            <li>Aralık kapısı: {kapiAd}{r.kapi.picp80 != null ? ` (PICP80 ${yuzdeTr(r.kapi.picp80, 1)}, ${sayiTr(r.kapi.n_gun)} gün)` : ""}.</li></ul>
        </Katla>
      </Kart>
      <Kart baslik="KGÜP kantil senaryoları" alt="Aynı senaryo kümesinde farklı programların beklenen maliyeti. P50 planı gerçekleşme kabul edilmez; fark «senaryo farkı»dır, kazanç vaadi değil. Bildirim KGÜP sayfasında yapılır."
        sag={<Cipler items={[ks?.durum === "ok" && ks.tau_senaryo?.tau != null ? `KÜPST'lü kantil P${Math.round(ks.tau_senaryo.tau * 100)}` : null, ks?.durum === "ok" && ks.tau_kural?.tau_ort != null ? `kural τ* ort. P${Math.round(ks.tau_kural.tau_ort * 100)}` : null]} />}>
        {!ks || ks.durum !== "ok" ? (
          <div className="bos-durum"><div className="bos-bas">Kantil senaryoları gösterilmez</div><p>{ks?.neden ?? r.kapi.neden ?? "Bant kalibrasyon kapısı geçilmedi ya da tahmin bandı yok."}</p></div>
        ) : (
          <>
            <div className="grafik-kaydir"><table className="veri sayisal dar">
              <thead><tr><th style={sol}>Program</th><th>Beklenen (bin TL)</th><th>Temkinli</th><th>İyimser</th><th style={sol}>Not</th></tr></thead>
              <tbody>
                {[ks.p50, ks.bildirilen, ks.tau_kural, ks.tau_senaryo].filter((x): x is NonNullable<typeof x> => !!x).map((x) => <tr key={x.etiket}>
                  <td style={sol}>{x.etiket}{x.tau != null ? <div className="hucre-alt soluk">P{Math.round(x.tau * 100)}</div> : x.tau_ort != null ? <div className="hucre-alt soluk">saat başına; ortalama P{Math.round(x.tau_ort * 100)}</div> : x.saat != null ? <div className="hucre-alt soluk">{sayiTr(x.saat)} saat bildirilen</div> : null}</td>
                  <td className="mono">{x.beklenen_tl != null ? binTl(x.beklenen_tl) : "—"}</td><td className="mono">{x.kantil_tl?.p10 != null ? binTl(x.kantil_tl.p10) : "—"}</td><td className="mono">{x.kantil_tl?.p90 != null ? binTl(x.kantil_tl.p90) : "—"}</td>
                  <td style={{ ...sol, whiteSpace: "normal" }} className="soluk">{x === ks.p50 ? "referans program (tahmin ortancası)" : x === ks.tau_senaryo ? "beklenen maliyeti en küçükleyen kantil; aynı senaryo kümesinde tarama" : x === ks.tau_kural ? "gazeteci-çocuk kuralı; KÜPST içermez" : "KGÜP sayfasından bildirilen program"}</td></tr>)}
              </tbody>
            </table></div>
            <dl className="kunye" style={{ marginTop: 10 }}>
              <div><dt>Senaryo farkı</dt><dd><span className="kunye-sayi">{isaretli((ks.fark?.p50_eksi_tau_senaryo_tl ?? 0) / 1000, 1)} bin TL</span><span className="kunye-not">{senaryoFarkMetni(ks.fark?.p50_eksi_tau_senaryo_tl)}; {ks.fark?.not}</span></dd></div>
            </dl>
          </>)}
      </Kart>
    </>);
}

/** Sekme 3 — mutabakat ve izlenebilirlik: resmî bildirim kıyası, veri kaynağı paneli, kural sicili, hesap bilgileri + anlık görüntüler. */
function bolumMutabakat(o: FinansalEtkiT, ctx: Baglam) {
  const u = o.uretim; const uz = o.uzlastirma; const r = uz.resmi; const m = o.meta; const plantId = ctx.plantId; const gecmisDetay = ctx.gecmisDetay;
  const resmiEdt = r.bilesenler.find((b) => b.kod === "dengesizlik_resmi"); const resmiKupst = r.bilesenler.find((b) => b.kod === "kupst_resmi");
  const hesEdt = uz.bilesenler.find((b) => b.kod === "dengesizlik"); const hesKupst = uz.bilesenler.find((b) => b.kod === "kupst");
  const durumMetni = o.kayitli ? `gece hesabı ${saatYaz(o.hesap_zamani ?? m.hesap_zamani)}` : m.senaryo ? "senaryo hesabı" : "anlık hesap";
  return (
      <div className="akis">
      <section className="bolum">
      <div className="ozet-bas">Resmî bildirim<span className="sag">EPİAŞ ↔ PVQuant</span></div>
      <div className="sira-2">
        <Kart baslik={KART.resmi.baslik} alt={KART.resmi.alt}
          sag={r.guvenilirlik?.etiket ? <span className="rozet rozet-kucuk rozet-notr">{r.guvenilirlik.etiket}</span> : undefined}>
          {r.bilesenler.length === 0 ? (
            <div className="bos-durum"><div className="bos-bas">{o.donem.tur === "ay" ? "Bu dönem için bildirim yok" : "Resmî karşılık aylık bildirimde"}</div><p>{r.not ?? "Bu dönem için karşılaştırılacak resmî kalem bulunmadı."}</p></div>
          ) : (
            <>
              <div className="grafik-kaydir"><table className="veri sayisal dar">
                <thead><tr><th style={sol}>Kalem</th><th>PVQuant (TL)</th><th>EPİAŞ (TL)</th><th>Fark (TL)</th><th style={sol}>Durum</th></tr></thead>
                <tbody>
                  {([["Enerji dengesizlik tutarı", hesEdt, resmiEdt, r.fark.dengesizlik, r.durum?.dengesizlik], ["KGÜP sapma tutarı", hesKupst, resmiKupst, r.fark.kupst, r.durum?.kupst]] as const).map(([ad, h, rs, fark, durum]) => rs && (
                    <tr key={ad}><td style={sol}>{ad}</td><td className="mono">{yaz(h?.tutar_tl)}</td><td className="mono">{yaz(rs.tutar_tl)}</td><td className="mono">{isaretli(fark)}</td>
                      <td style={sol}><span className={`rozet rozet-kucuk ${durum === "uyumlu" ? "rozet-ok" : durum === "fark" ? "rozet-uyari" : "rozet-notr"}`}>{rs.notlar[0]?.replace("Mutabakat durumu: ", "").replace(/\.$/, "") ?? "—"}</span></td></tr>))}
                </tbody>
              </table></div>
              <ul className="not-listesi">
                {r.fark_etiket && <li>Fark: {r.fark_etiket}.</li>}
                {r.bildirim?.surum_etiket && <li>Bildirim: {r.bildirim.surum_etiket}, yükleme {saatYaz(r.bildirim.zaman)}.</li>}
                {r.saatlik_detay?.yuklu && r.saatlik_detay.toplam?.edt_net_fark_tl != null && <li>Saatlik detay yüklü: {sayiTr(r.saatlik_detay.ortak_saat)} ortak saatte dengesizlik farkı {isaretli(r.saatlik_detay.toplam.edt_net_fark_tl, 2)} TL (eş kapsamlı).</li>}
                {r.bilesenler.flatMap((b) => b.notlar.slice(1)).map((n) => <li key={n}>{n}</li>)}
                {r.eylem && <li><b>Ne yapmalı:</b> {r.eylem}</li>}
              </ul>
            </>)}
        </Kart>
        <Kart baslik={KART.kaynak.baslik} alt={KART.kaynak.alt}>
          <dl className="kunye">
            <div><dt>Ölçüm</dt><dd>{u.gerceklesen.kaynak_etiket ?? u.gerceklesen.sinir_etiket}<span className="kunye-not">santral ayarı: {u.gerceklesen.ayar_etiketi ?? u.gerceklesen.secim_etiket}{u.gerceklesen.kaynak_etiket ? "" : ` · ${u.gerceklesen.sinir_etiket}`}{m.girdi?.olcum ? ` · ${sayiTr(m.girdi.olcum.saat)} saat` : ""}{m.girdi?.olcum?.son_alinma ? `, son geliş ${saatYaz(m.girdi.olcum.son_alinma)}` : ""}</span></dd></div>
            <div><dt>Fiyat</dt><dd>{m.girdi?.fiyat?.itibariyle ? `${saatYaz(m.girdi.fiyat.itibariyle)} itibarıyla geçerli sürüm` : "hesap anındaki fiyatlar"}<span className="kunye-not">{sayiTr(uz.fiyat.epias_saat)} saat EPİAŞ{uz.fiyat.senaryo_saat ? `, ${sayiTr(uz.fiyat.senaryo_saat)} saat senaryo` : ""}{m.girdi?.fiyat?.sha16 ? <> · <span className="kimlik">{m.girdi.fiyat.sha16}</span></> : null}</span></dd></div>
            <div><dt>Sonuç türü</dt><dd>{r.bilesenler.length ? "resmî bildirimle karşılaştırıldı" : "ön sonuç (hesaplanan)"}<span className="kunye-not">{r.bilesenler.length ? "fark = hesaplanan − resmî; bildirim esastır" : "resmî bildirim yüklenince fark hesaplanır"}</span></dd></div>
            <div><dt>Durum</dt><dd>{durumMetni} <HesapDurumu d={m.hesap_durumu} /></dd></div>
          </dl>
          <div className="dugme-sira" style={{ marginTop: 12 }}><a className="dugme" href={`#mutabakat/${plantId}`}>Mutabakat sayfası: bildirim yükle</a></div>
        </Kart>
      </div>
      </section>
      <section className="bolum">
      <div className="ozet-bas">Mevzuat parametreleri<span className="sag">kural sicili</span></div>
      <KuralSicilPaneli kuralSurumu={m.kural_surumu_tam ?? uz.kural_surumu} sicilSha={m.kural_sicili_sha ?? null} donemBas={o.donem.bas} donemBit={o.donem.bit} />
      </section>
      <section className="bolum">
      <div className="ozet-bas">Hesap<span className="sag">varsayımlar ve sürümler</span></div>
      <Kart baslik={KART.hesap.baslik} alt={KART.hesap.alt}>
        <dl className="kunye">
          <div><dt>Dönem</dt><dd>{donemEtiket(o.donem.kod)}<span className="kunye-not"><span className="kunye-sayi">{gunYaz(o.donem.bas)} – {sonGunYaz(o.donem.bit)}</span>{o.donem.kirpildi && " · süren dönem, bugüne kadar"}</span></dd></div>
          <div><dt>Hesap durumu</dt><dd>{durumMetni}{o.kayitli ? <span className="kunye-not"> kayıtlı sonuç; yeni hesap yeni kayıt olur, eski kayıt silinmez</span> : <span className="kunye-not"> kaydedilmedi</span>}</dd></div>
          <div><dt>Üretim girdisi</dt><dd>{u.gerceklesen.kaynak_etiket ?? u.gerceklesen.secim_etiket}<span className="kunye-not">santral ayarı: {u.gerceklesen.ayar_etiketi ?? u.gerceklesen.secim_etiket}{u.gerceklesen.kaynak_etiket ? "" : ` · ${u.gerceklesen.sinir_etiket}`}</span></dd></div>
          <div><dt>Program</dt><dd>{u.planlanan.kaynak_etiket}<span className="kunye-not"> {sayiTr(u.planlanan.bildirilen_saat)} saat bildirilen, {sayiTr(u.planlanan.oneri_saat)} saat öneri</span></dd></div>
          <div><dt>Fiyat</dt><dd>{uz.fiyat.senaryo_saat > 0 ? <>{sayiTr(uz.fiyat.epias_saat)} saat EPİAŞ, {sayiTr(uz.fiyat.senaryo_saat)} saat senaryo</> : "EPİAŞ saatlik PTF, SMF ve sistem yönü"}</dd></div>
          <div><dt>Uzlaştırma kuralı</dt><dd><span className="kimlik">{m.kural_surumu_tam ?? uz.kural_surumu ?? "—"}</span>{m.kural_sicili_sha && <span className="kunye-not">kural sicili {m.kural_sicili_surumu ?? ""} · <span className="kimlik">{m.kural_sicili_sha}</span></span>}</dd></div>
          {/* v2.605 (F4-K): yeniden üretim için damgalar — fiyat sürümü (F4-G), tahmin kayıtları (F4-B arşivi), girdi ve ayar damgaları, çıktı sürümü */}
          {m.girdi?.fiyat && <div><dt>Fiyat sürümü</dt><dd><span className="kimlik">{m.girdi.fiyat.sha16}</span><span className="kunye-not">{m.girdi.fiyat.itibariyle ? `${saatYaz(m.girdi.fiyat.itibariyle)} itibarıyla geçerli fiyatlar` : "hesap anındaki fiyatlar"}; {sayiTr(m.girdi.fiyat.epias_saat)} saat EPİAŞ, {sayiTr(m.girdi.fiyat.senaryo_saat)} saat senaryo</span></dd></div>}
          {m.girdi?.program && <div><dt>Tahmin kayıtları</dt><dd>{m.girdi.program.kosular.length ? <><span className="kunye-sayi">{sayiTr(m.girdi.program.kosular.length)}</span> kayıt<span className="kunye-not"><span className="kimlik">{m.girdi.program.kosular.slice(0, 2).map((k) => k.slice(0, 8)).join(", ")}{m.girdi.program.kosular.length > 2 ? ", …" : ""}</span>; arşivdeki tahmin kimlikleri</span></> : <><span className="kunye-durum eksik">Bildirilen program</span><span className="kunye-not">arşiv tahmini kullanılmadı</span></>}</dd></div>}
          {m.girdi?.sha16 && <div><dt>Girdi damgası</dt><dd><span className="kimlik">{m.girdi.sha16}</span><span className="kunye-not">ölçüm, program, fiyat, ayar ve sözlüklerin bileşik özeti; aynı damga aynı sonucu verir{m.ayar_sha && <>; santral ayarı <span className="kimlik">{m.ayar_sha}</span></>}</span></dd></div>}
          <div><dt>Satış tarifesi</dt><dd>{o.gelir.tarife.etiket}{o.gelir.tarife.ortalama_fiyat_tl_mwh != null && <span className="kunye-not"> ortalama {sayiTr(o.gelir.tarife.ortalama_fiyat_tl_mwh, 0)} TL/MWh</span>}</dd></div>
          <div><dt>Piyasa pozisyonu</dt><dd>{m.pozisyon.kaynak === "uretim" ? "üretildiği kadar satış" : m.pozisyon.kaynak === "sabit" ? `sabit ${sayiTr(m.pozisyon.sabit_mwh ?? 0, 2)} MWh/saat` : "satış programa eşit"}</dd></div>
          <div><dt>Hesap sözlüğü</dt><dd><span className="kunye-sayi">{m.sozluk_surumu}</span>{m.yazilim_surumu && <> · yazılım <span className="kunye-sayi">{m.yazilim_surumu}</span></>}{m.cikti_surumu && <> · çıktı <span className="kunye-sayi">{m.cikti_surumu}</span></>}</dd></div>
        </dl>
        {gecmisDetay}
        {NASIL_DETAY}
      </Kart>
      <SurumPaneli plantId={ctx.plantId} o={o} />
      </section>
      </div>
  );
}

/** Statik açıklama (sayfa ve çerçeve aynı öğe). */
const NASIL_DETAY = (
  <details className="aciklama">
    <summary>Nasıl hesaplanır</summary>
    <p>Dönemin bütün saatleri tek küme olarak alınır; program, ölçüm, fiyat ve kalemler aynı saatlerden türer. Enerji satışı gerçekleşen üretimin tarifeyle çarpımıdır.
      Enerji dengesizlik tutarı ve KGÜP sapma tutarı, Doğruluk ve Mutabakat sayfalarıyla aynı saatlik hesaptan gelir; alacak ve borç 19.10.2026'dan itibaren ayrı toplanır.
      Toplam yalnız bu üç satırdır. Resmî bildirim satırları, DSG içi tutar, teminat ve YEKDEM göstergeleri, üretim düşüklüğü ve ileriye dönük aralık yan yana gösterilir, toplanmaz; aksi hâlde aynı sapma iki kez sayılırdı.
      Senaryo fiyatlı ya da sistem yönü varsayılan saat varsa satır senaryo niteliği alır; eksik satır toplamın niteliğini düşürür. Santralin taşımadığı kalemler (lisanssız dağıtım, öz tüketim) bilgi amaçlı kalır.</p>
  </details>);
/** Bileşen tablosu sütunları — sayfa başlık satırı ve iskelet aynı listeden (sapamaz). */
const BILESEN_SUTUN: readonly IskeletSutun[] = [{ ad: "Bileşen", sol: true, tur: "metin" }, { ad: "Net (TL)", tur: "sayi" }, { ad: "Alacak (TL)", tur: "sayi" }, { ad: "Borç (TL)", tur: "sayi" }, { ad: "Nitelik", sol: true, tur: "rozet" }, { ad: "Kapsam (saat)", tur: "sayi" }, { ad: "Kaynak", sol: true, tur: "metin" }];
const BILESEN_BASLIK = <thead><tr>{BILESEN_SUTUN.map((k) => <th key={k.ad} style={k.sol ? sol : undefined}>{k.ad}</th>)}</tr></thead>;
/** Künye etiketleri yalnız HER sonuçta bulunan satırlar (koşullu «Fiyat sürümü», «Tahmin kayıtları», «Girdi damgası» iskelette yok: veri gelince eklenir). */
const HESAP_ETIKET = ["Dönem", "Hesap durumu", "Üretim girdisi", "Program", "Fiyat", "Uzlaştırma kuralı", "Satış tarifesi", "Piyasa pozisyonu", "Hesap sözlüğü"] as const;
const DUSUKLUK_ETIKET = ["Program farkı", "Tahmin hatası", "Enerji performansı"] as const;
const DSG_ETIKET = ["DSG içi dengesizlik tutarı", "Tek başına", "Netleşme farkı"] as const;   // F1
const KGUP_ETIKET = ["Bu dönemin programı", "Gelecek günler", "Beklenen maliyet"] as const;
const KAYNAK_ETIKET = ["Ölçüm kaynağı", "Fiyat sürümü", "Sonuç türü", "Resmî belge"] as const;
/** api/client getir: hata iletisi «<durum> <yol>» ile başlar; ağ hatası (TypeError) kodsuz. */
const hataKoduOku = (h: unknown): string | null => (h instanceof Error ? /^(\d{3}) / .exec(h.message)?.[1] : null) ?? null;

/** Yanıt alınamadı: yükleme (çerçeve), boş veri (kart içi «boş durum»), eksik ölçüm (kapsam/«Hesaplanamadı») ve hesap hatası ayrı dillerde;
 *  burası yalnız SONUCUN HİÇ gelmediği durum. Bellekte önceki sonuç varsa bu görünmez (bayat-önce). */
function FinansalEtkiHata({ kodu }: { kodu: string | null }) {
  const gecersiz = kodu === "400" || kodu === "404" || kodu === "422";
  const sunucu = kodu != null && kodu >= "500";
  return (
    <div className="bos-durum" role="alert">
      <div className="bos-bas">{gecersiz ? "Bu dönem için finansal etki hesaplanamadı" : sunucu ? "Sunucu finansal etkiyi üretemedi" : "Finansal etki sunucudan alınamadı"}</div>
      <p>{gecersiz ? "Dönem kodu geçersiz ya da gelecek dönem olabilir; başka bir dönem seçin." : sunucu ? `Sunucu hatası (${kodu}). Sayfayı yenileyin; sürerse sistem yöneticinize bildirin.` : "Bağlantı kurulamadı ya da yanıt gelmedi; bağlantınızı denetleyip sayfayı yenileyin."}</p>
    </div>);
}

/** 18.11 Parti 2 (aşamalı çizim) → 18.11 yükleme düzeltmesi — yükleme ÇERÇEVESİ: sayfanın gerçek yapısı anında (dört bölüm başlığı, dört KPI etiketi
 *  + bilgi, altı kartın gerçek başlık ve açıklaması); gövdeler artık tek gri blok değil, gerçek kalıbın iskeleti (ÖLÇÜLDÜ 1440, Karapınar örneği:
 *  bileşen tablosu 9 satır/927 px, KPI 193 px, künye satırı 65 px). Bileşen tablosu gerçek sütun başlıkları, «Toplam» ve «Toplama girmeyen satırlar»
 *  satırlarıyla (hizmet her sonuçta en az 3 toplanan + 4 toplanmayan satır üretir); künyeler yalnız koşulsuz etiketleriyle. Gerçek gecikme
 *  gizlenmez: değerler gelene dek gri çubuk, hareket yok, tek gizli durum satırı. KPI iskeleti ortak (parcalar.KpiIskeleti). */
/** Yükleme çerçevesi: sekme başına gerçek bölüm başlıkları ve kart başlıklarıyla aynı yapı (F1: özet 3, risk 1, mutabakat 3 bölüm) — içerik gelince yeniden akış yok. */
function cerceve(kod: string, gecmisDetay: React.ReactNode, sekme: Sekme = "ozet") {
  const donem = donemEtiket(kod);
  const durum = <span className="gorsel-gizli" role="status" aria-live="polite">Finansal etki hesabı yükleniyor…</span>;
  if (sekme === "risk") {
    return (
      <div className="akis">
        <section className="bolum">
          <div className="ozet-bas">Önümüzdeki günler<span className="sag">program ve aralık</span></div>
          <div className="sira-2">
            <Kart baslik={KART.ufuk.baslik} alt={KART.ufuk.alt}><SatirlarIskeleti satir={4} /><ListeIskeleti satir={2} /></Kart>
            <Kart baslik={KART.kgup.baslik} alt={KART.kgup.alt}><KunyeIskeleti etiketler={KGUP_ETIKET} /></Kart>
          </div>
        </section>
        {durum}
      </div>);
  }
  if (sekme === "mutabakat") {
    return (
      <div className="akis">
        <section className="bolum">
          <div className="ozet-bas">Resmî bildirim<span className="sag">EPİAŞ ↔ PVQuant</span></div>
          <div className="sira-2">
            <Kart baslik={KART.resmi.baslik} alt={KART.resmi.alt}><MetinIskeleti satir={3} /></Kart>
            <Kart baslik={KART.kaynak.baslik} alt={KART.kaynak.alt}><KunyeIskeleti etiketler={KAYNAK_ETIKET} /></Kart>
          </div>
        </section>
        <section className="bolum">
          <div className="ozet-bas">Mevzuat parametreleri<span className="sag">kural sicili</span></div>
          <Kart baslik={KART.sicil.baslik} alt={KART.sicil.alt}><SatirlarIskeleti satir={6} /></Kart>
        </section>
        <section className="bolum">
          <div className="ozet-bas">Hesap<span className="sag">varsayımlar ve sürümler</span></div>
          <Kart baslik={KART.hesap.baslik} alt={KART.hesap.alt}><KunyeIskeleti etiketler={HESAP_ETIKET} />{gecmisDetay}{NASIL_DETAY}</Kart>
        </section>
        {durum}
      </div>);
  }
  return (
      <div className="akis">
        <section className="bolum">
          <div className="ozet-bas">Dönem<span className="sag">{donem}</span></div>
          <div className="ızgara satir-4">
            <KpiIskeleti etiket={`Planlanan üretim (${donem})`} bilgi={KPI_BILGI.planlanan} />
            <KpiIskeleti etiket="Gerçekleşen üretim" ton="amber" bilgi={KPI_BILGI.gerceklesen} ikinci />
            <KpiIskeleti etiket="Üretim ve program farkı" bilgi={KPI_BILGI.fark} ikinci />
            <KpiIskeleti etiket="Tahmini finansal etki (nakit merceği)" bilgi={KPI_BILGI.etki} />
          </div>
          <Kart baslik={KART.bilesenler.baslik} alt={KART.bilesenler.alt}>
            <div className="grafik-kaydir"><table className="veri sayisal iskelet-tablo" aria-hidden="true">
              {BILESEN_BASLIK}
              <tbody>
                {[0, 1, 2].map((i) => <IskeletSatir key={i} sutunlar={BILESEN_SUTUN} notlu />)}
                <tr style={{ fontWeight: 600 }}><td style={sol}>Toplam</td>{BILESEN_SUTUN.slice(1).map((k) => <td key={k.ad} style={k.sol ? sol : undefined}><IskeletHucre tur={k.tur} /></td>)}</tr>
                <tr><td colSpan={7} className="etiket-ust" style={{ ...sol, paddingTop: 14 }}>Toplama girmeyen satırlar</td></tr>
                {[0, 1, 2, 3, 4].map((i) => <IskeletSatir key={i} sutunlar={BILESEN_SUTUN} notlu />)}{/* G2 O-1 (UAT video P-2, 21.11): «toplama girmeyen» gerçekte 4–5 satır; yorum bitişik (tbody içinde boşluk metni yok) */}
              </tbody>
            </table></div>
            <details className="aciklama"><summary>Satırların notları ve neden farklı oldukları</summary><MetinIskeleti satir={3} /></details>
          </Kart>
        </section>
        <section className="bolum">
          <div className="ozet-bas">DSG ve saatlik maliyet<span className="sag">yerine geçer, toplama girmez</span></div>
          <div className="sira-2">
            <Kart baslik={KART.dsg.baslik} alt={KART.dsg.alt}><KunyeIskeleti etiketler={DSG_ETIKET} /></Kart>
            <Kart baslik={KART.saatlik.baslik} alt={KART.saatlik.alt}><MetinIskeleti satir={2} /></Kart>
          </div>
        </section>
        <section className="bolum">
          <div className="ozet-bas">Düşüklük ve eylem<span className="sag">neden ve öneriler</span></div>
          <div className="sira-2">
            <Kart baslik={KART.dusukluk.baslik} alt={KART.dusukluk.alt}><KunyeIskeleti etiketler={DUSUKLUK_ETIKET} /><div style={{ marginTop: 10 }}><SatirlarIskeleti satir={6} /></div><ListeIskeleti satir={2} /></Kart>
            <Kart baslik={KART.oneri.baslik} alt={KART.oneri.alt}><ListeIskeleti satir={4} rozetli /></Kart>
          </div>
        </section>
        {durum}
      </div>
  );
}


// ───────────────────────────────────────────── F1 (02.12.2026) yeni paneller — formül yok, sayı API'den; eksik veri «—» ya da «Hesaplanmadı»

/** K7 / AT-18: açık uyarılar (segment beyanı, dengesizlik sorumlusu). Eski kayıtta alan yok → hiçbir şey çizilmez. */
function Uyarilar({ uyarilar, plantId }: { uyarilar?: FinansUyari[] | null; plantId: string }) {
  if (!uyarilar || uyarilar.length === 0) return null;
  return (
    <ul className="not-listesi fem-uyarilar" aria-label="Hesap uyarıları">
      {uyarilar.map((u) => <li key={u.kod} style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
        <span className={`rozet rozet-kucuk ${UYARI_SINIF[u.seviye] ?? "rozet-notr"}`} style={{ flex: "0 0 auto", marginTop: 2 }}>{u.seviye === "uyari" ? "uyarı" : "bilgi"}</span>
        <span>{u.metin} {u.kod.includes("segment") || u.kod.includes("sorumlusu") ? <a href={`#santralim/${plantId}`}>Santral ayarları</a> : null}</span></li>)}
    </ul>);
}

/** Şelale: toplama giren satırlar kümülatif; yatay çubuklar tek mürekkep ailesi (artış dolu, azalış çizgili dolgu), net toplam vurgulu. Renk veri rengi DEĞİL
 *  (mavi = tahmin, amber = gerçekleşen sözleşmesi korunur). Eksik satır çizilmez, altında sayılır. */
function Selale({ adimlar, enb, eksik }: { adimlar: ReturnType<typeof selaleVerisi>["adimlar"]; enb: number; eksik: string[] }) {
  if (adimlar.length === 0) return <div className="bos-durum"><div className="bos-bas">Şelale çizilemedi</div><p>Toplama giren satırların tutarı yok.</p></div>;
  const SOL = 210, GEN = 300, SAG = 96, SATIR = 30, W = SOL + GEN + SAG; const H = adimlar.length * SATIR + 18;
  const x = (v: number) => SOL + GEN / 2 + (v / enb) * (GEN / 2);
  const kisa = (ad: string) => ad.length > 30 ? ad.slice(0, 29) + "…" : ad;
  return (
    <figure className="fem-selale" aria-label="Finansal etki şelalesi">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-describedby="fem-selale-aciklama" style={{ width: "100%", height: "auto", display: "block" }}>
        <line x1={x(0)} x2={x(0)} y1={6} y2={H - 10} className="fem-selale-sifir" />
        {adimlar.map((a, i) => {
          const y = 8 + i * SATIR; const x1 = Math.min(x(a.bas), x(a.bit)); const w = Math.max(1.5, Math.abs(x(a.bit) - x(a.bas)));
          return (
            <g key={a.kod} className={`fem-selale-adim ${a.tur}`}>
              <text x={SOL - 8} y={y + 14} className="fem-selale-etiket" textAnchor="end"><title>{a.ad}</title>{kisa(a.ad)}</text>
              {i > 0 && a.tur !== "toplam" && <line x1={x(a.bas)} x2={x(a.bas)} y1={y - 4} y2={y + 3} className="fem-selale-bag" />}
              <rect x={x1} y={y + 3} width={w} height={SATIR - 10} rx={2} />
              <text x={a.deger >= 0 ? x1 + w + 6 : x1 - 6} y={y + 14} className="fem-selale-deger" textAnchor={a.deger >= 0 ? "start" : "end"}>{isaretli(a.deger / 1000, 1)}{a.tur !== "toplam" && a.tur !== "sifir" ? <tspan className="fem-selale-kum"> · küm. {isaretli(a.bit / 1000, 1)}</tspan> : null}</text>
            </g>);
        })}
      </svg>
      <figcaption id="fem-selale-aciklama" className="soluk t-ikincil">Toplama giren satırlar sırayla, her çubuk bir öncekinin bittiği yerden başlar (kümülatif); sıfır çizgisine göre artı santral lehine. Birim bin TL.{eksik.length ? ` Çizilmeyen (eksik) satır: ${eksik.join(", ")}.` : ""}</figcaption>
    </figure>);
}

/** C7: DSG içi tutar bağımsız tutarın YERİNE geçer; toplama girmez; netleşme farkı bilgi. Üye değilse neden. */
function DsgPaneli({ uz, plantId }: { uz: FinansalEtkiT["uzlastirma"]; plantId: string }) {
  const d = uz.dsg; const dsgB = uz.bilesenler.find((b) => b.kod === "dengesizlik_dsg");
  return (
    <Kart baslik={KART.dsg.baslik} alt={KART.dsg.alt}
      sag={<Cipler items={[d?.grup ? `grup: ${d.grup}` : "üyelik yok", d?.santral ? `${sayiTr(d.santral)} üye` : null, d?.dagitim_etiket ?? null]} />}>
      {d?.uye && dsgB ? (
        <dl className="kunye">
          <div><dt>DSG içi dengesizlik tutarı</dt><dd><span className="kunye-sayi">{yaz(dsgB.tutar_tl)} TL</span> <Rozet n={dsgB.nitelik} /><span className="kunye-not">toplama girmez; bağımsız tutarın yerine geçer</span></dd></div>
          <div><dt>Tek başına</dt><dd><span className="kunye-sayi">{yaz(d.uye.edt_tek_tl)} TL</span></dd></div>
          <div><dt>Netleşme farkı</dt><dd><span className="kunye-sayi">{isaretli(d.uye.netlesme_farki_tl)} TL</span><span className="kunye-not">artı = lehte, varsayımsal; üyeye yansıması sözleşmeye bağlı{d.uye.pay_pct != null ? `; üye payı ${yuzdeTr(d.uye.pay_pct, 1)}` : ""}</span></dd></div>
          {d.esik != null && <div><dt>Üye eşiği</dt><dd>{yuzdeTr(d.esik * 100, 0)}<span className="kunye-not">PH = max(A, F)</span></dd></div>}
        </dl>
      ) : (
        <div className="bos-durum"><div className="bos-bas">DSG hesabı yok</div><p>{d?.neden ?? "Bu santral için DSG üyeliği beyan edilmedi; dengesizlik tutarı bağımsız santral olarak hesaplanır."} <a href={`#portfoyler`}>Portföyler</a> · <a href={`#santralim/${plantId}`}>Santral ayarları</a></p></div>
      )}
    </Kart>);
}

const SAATLIK_KOLON: Record<string, string> = { zaman: "Saat", program_mwh: "Program (MWh)", gerceklesen_mwh: "Gerçekleşen (MWh)", sapma_mwh: "Sapma (MWh)", yon: "Sistem yönü", edt_net_tl: "Dengesizlik (TL)", kupst_tl: "KÜPST (TL)", toplam_maliyet_tl: "Toplam maliyet (TL)", durum: "Durum" };
/** Saatlik maliyet: var olan dengesizlik saatlik dökümünden (Doğruluk/Dengesizlik ile aynı çekirdek), açılınca yüklenir; sütun adları uçtan, bilinenler Türkçeleşir. */
function SaatlikMaliyet({ plantId, pencereGun }: { plantId: string; pencereGun: number }) {
  const [v, setV] = useState<DengesizlikSaatlik | null | undefined>(undefined);
  const [acik, setAcik] = useState(false);
  useEffect(() => {
    if (!acik || v !== undefined) return;
    let canli = true;
    api.dengesizlikSaatlik(plantId, Math.max(14, Math.min(365, pencereGun || 30)), 48).then((r) => { if (canli) setV(r); }, () => { if (canli) setV(null); });
    return () => { canli = false; };
  }, [acik, plantId, pencereGun, v]);
  const kolonlar = v ? v.kolonlar.filter((k) => k in SAATLIK_KOLON) : [];
  return (
    <Kart baslik={KART.saatlik.baslik} alt={KART.saatlik.alt}>
      <Katla ozet="Saatlik döküm (son 48 saat)" not="hesaplanan; EPİAŞ sonucu değil" acik={acik} className="fem-katla">
        <div onFocus={() => setAcik(true)} onClick={() => setAcik(true)} role="presentation">
          {!acik ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Açmak için tıklayın.</p> : v === undefined ? <SatirlarIskeleti satir={4} /> : v === null ? <p className="soluk" style={{ margin: 0 }}>{ornekKip ? "Örnek kipte saatlik döküm yok." : "Saatlik döküm alınamadı."}</p> : v.satirlar.length === 0 ? <p className="soluk" style={{ margin: 0 }}>Pencerede saatlik satır yok.</p> : (
            <div className="grafik-kaydir"><table className="veri sayisal dar">
              <thead><tr>{kolonlar.map((k) => <th key={k} style={k === "zaman" || k === "yon" || k === "durum" ? sol : undefined}>{SAATLIK_KOLON[k]}</th>)}</tr></thead>
              <tbody>{v.satirlar.slice(0, 48).map((r, i) => <tr key={i}>{kolonlar.map((k) => <td key={k} className={typeof r[k] === "number" ? "mono" : undefined} style={k === "zaman" || k === "yon" || k === "durum" ? sol : undefined}>{r[k] == null ? "—" : typeof r[k] === "number" ? yaz(r[k] as number, k.endsWith("_mwh") ? 3 : 0) : String(r[k])}</td>)}</tr>)}</tbody>
            </table></div>)}
          {v && <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>{v.not}</p>}
        </div>
      </Katla>
    </Kart>);
}

const DOGRULAMA_SINIF: Record<string, string> = { dogrulandi: "rozet-ok", cikarim: "rozet-notr", yorum: "rozet-notr", varsayim: "rozet-notr", belirsiz: "rozet-uyari", dogrulanamadi: "rozet-uyari" };
const DOGRULAMA_AD: Record<string, string> = { dogrulandi: "doğrulandı", cikarim: "çıkarım", yorum: "yorum", varsayim: "varsayım", belirsiz: "belirsiz", dogrulanamadi: "doğrulanamadı" };
/** Mevzuat parametre paneli: /v1/kurallar/sicil (kod içi, sürümlü); doğrulama durumu satır başında; değer uydurulmaz (sicilde ne varsa). */
/** Kabul düzeltmesi (02.12, canlı: 71 kayıt): seçili döneme yürürlükte olan kayıtlar ana tabloda; geçmiş/gelecek kayıtlar katlanır. Değer değişmez. */
const yururlukte = (k: { yururluk_bas: string; yururluk_bit?: string | null }, bas: string, bit: string) => k.yururluk_bas <= bit && (!k.yururluk_bit || k.yururluk_bit >= bas);
function KuralSicilPaneli({ kuralSurumu, sicilSha, donemBas, donemBit }: { kuralSurumu: string | null; sicilSha: string | null; donemBas?: string | null; donemBit?: string | null }) {
  const [v, setV] = useState<KuralSicil | null | undefined>(undefined);
  useEffect(() => { let canli = true; api.kuralSicil().then((r) => { if (canli) setV(r); }, () => { if (canli) setV(null); }); return () => { canli = false; }; }, []);
  // kabul düzeltmesi (02.12, canlı sicil): iç içe nesne/dizi değerler «[object Object]» basıyordu → özyinelemeli yazım
  const deger = (d: unknown, derin = 0): string => d == null ? "—" : typeof d === "number" ? sayiTr(d, Number.isInteger(d) ? 0 : 3) : typeof d === "boolean" ? (d ? "evet" : "hayır")
    : Array.isArray(d) ? (derin > 1 ? "[…]" : d.map((x) => deger(x, derin + 1)).join(", "))
    : typeof d === "object" ? (derin > 1 ? "{…}" : Object.entries(d as Record<string, unknown>).map(([k, x]) => `${k}: ${typeof x === "object" && x !== null ? `(${deger(x, derin + 1)})` : deger(x, derin + 1)}`).join(" · ")) : String(d);
  return (
    <Kart baslik={KART.sicil.baslik} alt={KART.sicil.alt}
      sag={<Cipler items={[kuralSurumu ? `kural: ${kuralSurumu}` : null, sicilSha ? `sicil ${sicilSha}` : null, v?.surum ? `sicil sürümü ${v.surum}` : null]} />}>
      {v === undefined ? <SatirlarIskeleti satir={6} /> : v === null ? <div className="bos-durum"><div className="bos-bas">Kural sicili alınamadı</div><p>{ornekKip ? "Örnek kipte kural sicili yok; canlıda /v1/kurallar/sicil ucundan okunur." : "Sicil ucuna ulaşılamadı."}</p></div> : (
        <>
          {(() => {
            const bas = donemBas ?? "", bit = donemBit ?? "9999-12-31";
            const guncel = donemBas ? v.kayitlar.filter((k) => yururlukte(k, bas, bit)) : v.kayitlar;
            const diger = donemBas ? v.kayitlar.filter((k) => !yururlukte(k, bas, bit)) : [];
            const tablo = (liste: KuralSicil["kayitlar"]) => (
              <div className="grafik-kaydir"><table className="veri dar">
                <thead><tr><th style={sol}>Durum</th><th style={sol}>Parametre</th><th style={sol}>Değer</th><th style={sol}>Yürürlük</th><th style={sol}>Dayanak</th></tr></thead>
                <tbody>{liste.map((k) => <tr key={`${k.kural_id}-${k.surum}-${k.yururluk_bas}`}>
              <td style={sol}><span className={`rozet rozet-kucuk ${DOGRULAMA_SINIF[k.dogrulama] ?? "rozet-notr"}`}>{DOGRULAMA_AD[k.dogrulama] ?? k.dogrulama}</span></td>
              <td style={{ ...sol, whiteSpace: "normal" }}>{k.parametre}{k.segmentler?.length ? <div className="hucre-alt soluk">{k.segmentler.join(", ")}{k.kosul ? ` · ${k.kosul}` : ""}</div> : null}</td>
              <td style={{ ...sol, whiteSpace: "normal" }} className="mono">{deger(k.deger)}</td>
              <td style={sol} className="mono">{k.yururluk_bas}{k.yururluk_bit ? ` – ${k.yururluk_bit}` : " –"}</td>
              <td style={{ ...sol, whiteSpace: "normal" }} className="soluk">{k.madde}{k.yayim_rg ? ` (RG ${k.yayim_rg})` : ""}</td></tr>)}</tbody>
              </table></div>);
            return (<>
              {guncel.length === 0 ? <div className="bos-durum"><div className="bos-bas">Döneme yürürlükte kayıt yok</div><p>Sicilde bu dönemi kapsayan kayıt bulunmadı.</p></div> : tablo(guncel)}
              {diger.length > 0 && <Katla ozet={`Dönem dışı kayıtlar (${sayiTr(diger.length)})`} not="geçmiş ve gelecek yürürlük; hesaba girmez" className="fem-katla">{tablo(diger)}</Katla>}
            </>);
          })()}
          {v.anlik.length > 0 && <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>Anlık görüntüler: {v.anlik.slice(0, 3).map((a) => `${a.sha16} (${a.kayit_sayisi} kayıt${a.olusturma ? `, ${saatYaz(a.olusturma)}` : ""})`).join("; ")}.</p>}
        </>)}
    </Kart>);
}

/** Portföy görünümü (aynı dönem): santral-saat kapsaması, saat tamlığı, rejim alt toplamları (karşılaştırılamaz), santral satırları, uyarılar. */
function PortfoyPaneli({ kod }: { kod: string }) {
  const [v, setV] = useState<PortfoyFinansalEtki | null | undefined>(undefined);
  useEffect(() => { let canli = true; setV(undefined); api.portfoyFinansalEtki(kod).then((r) => { if (canli) setV(r); }, () => { if (canli) setV(null); }); return () => { canli = false; }; }, [kod]);
  if (v === undefined) return <section className="bolum"><div className="ozet-bas">Portföy<span className="sag">{donemEtiket(kod)}</span></div><div className="ızgara satir-4"><KpiIskeleti etiket="Portföy toplamı" /><KpiIskeleti etiket="Santral-saat kapsaması" /><KpiIskeleti etiket="Saat tamlığı" /><KpiIskeleti etiket="Santral" /></div><Kart baslik="Santraller" alt=" "><SatirlarIskeleti satir={4} /></Kart></section>;
  if (v === null) return <div className="bos-durum"><div className="bos-bas">Portföy sonucu yok</div><p>{ornekKip ? "Örnek kipte portföy hesabı yok." : "Portföy finansal etkisi alınamadı ya da bu kiracıda santral yok."}</p></div>;
  const k = kapsamaOzeti(v);
  return (
    <section className="bolum">
      <div className="ozet-bas">Portföy<span className="sag">{donemEtiket(kod)}</span></div>
      <Uyarilar uyarilar={v.uyarilar?.map((u) => ({ ...u, metin: `${u.santral ?? "—"}: ${u.metin}` }))} plantId="" />
      <div className="ızgara satir-4">
        <Kpi etiket="Portföy toplamı (nakit merceği)" deger={binTl(v.toplam.tutar_tl)} birim={v.toplam.tutar_tl == null ? undefined : "bin TL"} alt={<><Rozet n={v.toplam.nitelik} /> {sayiTr(v.toplam.toplanan_santral)} / {sayiTr(v.toplam.santral_sayisi)} santral toplandı</>} bilgi="Santral toplamlarının toplamı; eksik nitelikli santral toplama girmez; rejimler karşılaştırılamaz, alt toplamlar ayrı." />
        <Kpi etiket="Santral-saat kapsaması" deger={k.var ? `${sayiTr(k.kapsam!)} / ${sayiTr(k.beklenen!)}` : "—"} birim={k.var ? "santral-saat" : undefined} alt={k.var && k.pct != null ? `kapsama ${yuzdeTr(k.pct, 1)}` : "eski yanıtta alan yok"} bilgi="Σ ölçümlü saat / Σ beklenen saat (santral × saat); eksik saat 0 sayılmaz." />
        <Kpi etiket="Saat tamlığı" deger={k.tamlik ? sayiTr(k.tamlik.tam_santral) : "—"} birim={k.tamlik ? "tam santral" : undefined} alt={k.tamlik ? (k.tamlik.kismi_santral.length ? `kısmi: ${k.tamlik.kismi_santral.join(", ")}` : "bütün santraller tam") : "—"} />
        <Kpi etiket="Gerçekleşen üretim" ton="amber" deger={v.toplam.gerceklesen_mwh == null ? "—" : sayiTr(v.toplam.gerceklesen_mwh, 1)} birim={v.toplam.gerceklesen_mwh == null ? undefined : "MWh"} alt={v.toplam.planlanan_mwh != null ? `planlanan ${sayiTr(v.toplam.planlanan_mwh, 1)} MWh` : "—"} />
      </div>
      <div className="sira-2">
        <Kart baslik="Rejim alt toplamları" alt="Gelir tabanı rejimine göre (PTF, YEKDEM, sabit, PPA, lisanssız); rejimler birbirine eklenmez, karşılaştırılamaz.">
          {k.rejimler.length === 0 ? <div className="bos-durum"><div className="bos-bas">Alt toplam yok</div><p>Toplama giren santral yok ya da eski yanıt.</p></div> : (
            <div className="grafik-kaydir"><table className="veri sayisal dar"><thead><tr><th style={sol}>Rejim</th><th>Santral</th><th>Toplam (TL)</th><th style={sol}>Nitelik</th></tr></thead>
              <tbody>{k.rejimler.map(([r, x]) => <tr key={r}><td style={sol}>{REJIM_AD[r] ?? r}</td><td className="mono">{sayiTr(x.santral)}</td><td className="mono">{yaz(x.tutar_tl)}</td><td style={sol}>{x.nitelik ? <Rozet n={x.nitelik as FinansNitelik} /> : "—"}</td></tr>)}</tbody></table></div>)}
        </Kart>
        <Kart baslik="Santraller" alt="Santral başına toplam ve kapsam; satıra tıklayınca santralın Finansal Etki Merkezi açılır.">
          <div className="grafik-kaydir"><table className="veri sayisal dar"><thead><tr><th style={sol}>Santral</th><th style={sol}>Rejim</th><th>Kapsam (saat)</th><th>Toplam (TL)</th><th style={sol}>Nitelik</th></tr></thead>
            <tbody>{v.santraller.map((s) => <tr key={s.plant_id} className="satir-tikla" onClick={() => { location.hash = `#finans/${s.plant_id}`; }}>
              <td style={sol}>{s.ad ?? s.plant_id.slice(0, 8)}{s.hata ? <div className="hucre-alt soluk">{s.hata}</div> : null}</td><td style={sol}>{s.rejim ? REJIM_AD[s.rejim] ?? s.rejim : "—"}</td>
              <td className="mono">{s.kapsam_saat != null && s.beklenen_saat ? `${sayiTr(s.kapsam_saat)} / ${sayiTr(s.beklenen_saat)}` : "—"}</td><td className="mono">{yaz(s.toplam?.tutar_tl)}</td><td style={sol}>{s.toplam ? <Rozet n={s.toplam.nitelik} /> : "—"}</td></tr>)}</tbody></table></div>
          <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>{v.kapsama_notu ?? v.not}</p>
        </Kart>
      </div>
    </section>);
}

/** F3 (02.12.2026) — ölçüm sürümleri ve yeniden üretim: sayaç revizyon günlüğü (yalnız ekleme), kayıtlı sonucun girdi paketinden bit bit yeniden kurulması. */
function SurumPaneli({ plantId, o }: { plantId: string; o: FinansalEtkiT }) {
  const [rev, setRev] = useState<SayacRevizyonlar | null | undefined>(undefined);
  const [yu, setYu] = useState<YenidenUretim | null | undefined | "bekliyor">(undefined);
  useEffect(() => { let canli = true; setRev(undefined); setYu(undefined); api.sayacRevizyonlar(plantId).then((v) => { if (canli) setRev(v); }, () => { if (canli) setRev(null); }); return () => { canli = false; }; }, [plantId, o.id]);
  const dene = () => { if (!o.id) return; setYu("bekliyor"); api.finansalEtkiYenidenUretim(plantId, o.id).then((v) => setYu(v), () => setYu(null)); };
  const g = o.meta.girdi;
  return (
    <Kart baslik="Ölçüm sürümleri ve yeniden üretim" alt="Sayaç yüklemeleri yalnız eklenerek günlüklenir; kayıtlı sonuç, kaydedildiği girdi paketinden yeniden kurulur. Paket yoksa «yeniden üretilemez» denir; canlı tablolardan yeniden hesap «aynı» sayılmaz."
      sag={<Cipler items={[o.kayitli && o.id ? `kayıt ${o.id.slice(0, 8)}` : "anlık hesap", g?.sha16 ? `girdi ${g.sha16}` : null]} />}>
      <dl className="kunye">
        <div><dt>Girdi damgaları</dt><dd>{g ? <span className="mono">ölçüm {g.olcum?.sha16 ?? "—"} · program {g.program?.sha16 ?? "—"} · fiyat {g.fiyat?.sha16 ?? "—"}</span> : "—"}<span className="kunye-not">aynı damga aynı sonucu verir; fiyat sürümü {g?.fiyat?.itibariyle ? saatYaz(g.fiyat.itibariyle) : "güncel görünüm"}</span></dd></div>
        <div><dt>Sayaç revizyon günlüğü</dt><dd>{rev === undefined ? "yükleniyor…" : rev === null ? (ornekKip ? "örnek kipte yok" : "alınamadı (bu sürümde uç olmayabilir)") : rev.durum === "tablo_yok" ? "bu sürümde günlük tablosu yok" : rev.satir === 0 ? "sayaç yüklemesi yok" : `${sayiTr(rev.satir)} satır, ${sayiTr(rev.saat)} saat, ${sayiTr(rev.yuklemeler.length)} yükleme`}
          {rev && rev.durum === "ok" && rev.cok_surumlu_saat.length > 0 ? <span className="kunye-not">{sayiTr(rev.cok_surumlu_saat.length)} saatte birden çok sürüm (en çok {sayiTr(Math.max(...rev.cok_surumlu_saat.map((x) => x.surum)))}); eski değerler silinmedi</span> : rev && rev.durum === "ok" && rev.satir > 0 ? <span className="kunye-not">her saat tek sürüm</span> : null}</dd></div>
        <div><dt>Yeniden üretim</dt><dd>
          {!o.kayitli || !o.id ? <span className="kunye-durum eksik">anlık hesap; kayıt yok</span>
            : yu === undefined ? <button type="button" className="dugme" onClick={dene} disabled={ornekKip}>Kayıtlı sonucu paketinden yeniden kur</button>
            : yu === "bekliyor" ? "yeniden kuruluyor…"
            : yu === null ? <span className="kunye-durum eksik">uç alınamadı</span>
            : <><span className={`rozet rozet-kucuk ${yu.durum === "uyusuyor" ? "rozet-ok" : yu.durum === "farkli" ? "rozet-uyari" : "rozet-notr"}`}>{yu.durum === "uyusuyor" ? "bit bit aynı" : yu.durum === "farkli" ? "farklı" : yu.durum === "yeniden_uretilemez" ? "yeniden üretilemez" : yu.durum}</span>
              {yu.farklar?.length ? <span className="kunye-not">{yu.farklar.map((f) => `${f.alan}: ${yaz(f.kayitli)} → ${yaz(f.yeniden)}`).join("; ")}</span> : null}
              <span className="kunye-not">{yu.not ?? yu.neden ?? yu.hata}{yu.yeniden?.yazilim_surumu && yu.kayitli?.yazilim_surumu && yu.yeniden.yazilim_surumu !== yu.kayitli.yazilim_surumu ? ` · yazılım ${yu.kayitli.yazilim_surumu} → ${yu.yeniden.yazilim_surumu}` : ""}</span></>}
        </dd></div>
      </dl>
    </Kart>);
}

/** Sekme 4 — F4a (02.12.2026): durum paneli (servis edilen tahmin, kalibrasyon yaşı, gölge, kabul penceresi; MAE / TL/MWh / yüzde basılmaz; finansal A/B/C «Kanıt yok»)
 *  + başabaş (girdiler: abonelik bedeli ve birim maliyet; birim varsayılanı santralın dönem kaybı/MWh «senaryo»; çıktı gerekli kayıp azalması, MWh yaklaşık). */
const ABONELIK_ANAHTAR = (p: string) => `pvq_fem_abonelik_${p}`;
function ModelSekmesi({ plantId, o }: { plantId: string; o: FinansalEtkiT | null | undefined }) {
  const [servis, setServis] = useState(() => bellekten.servisModu(plantId));
  const [kalib, setKalib] = useState<KalibrasyonOzeti | null | undefined>(() => bellekten.kalibrasyon(plantId));
  const [bedelMetin, setBedelMetin] = useState<string>(() => { try { return localStorage.getItem(ABONELIK_ANAHTAR(plantId)) ?? ""; } catch { return ""; } });
  const [birimMetin, setBirimMetin] = useState<string>("");
  useEffect(() => {
    let canli = true;
    if (!servis || servis.plant_id !== plantId) api.tahmin(plantId, "24h").then(() => { if (canli) setServis(bellekten.servisModu(plantId)); }, () => { /* iddia yok */ });
    if (kalib === undefined) api.kalibrasyon(plantId).then((k) => { if (canli) setKalib(k); }, () => { if (canli) setKalib(null); });
    return () => { canli = false; };
  }, [plantId, servis, kalib]);
  const d = modelDurumu(servis, kalib, plantId, Date.now());
  const varsayilanBirim = o?.basabas?.kayip_mwh_basina_tl ?? null;
  const bedel = bedelMetin.trim() === "" ? null : Number(bedelMetin.replace(",", "."));
  const birim = birimMetin.trim() === "" ? varsayilanBirim : Number(birimMetin.replace(",", "."));
  const bb = basabasHesap(bedel, birim);
  const bedelYaz = (v: string) => { setBedelMetin(v); try { if (v.trim() === "") localStorage.removeItem(ABONELIK_ANAHTAR(plantId)); else localStorage.setItem(ABONELIK_ANAHTAR(plantId), v); } catch { /* özel pencere */ } };
  const donem = o?.donem?.etiket ?? "seçili dönem";
  return (
    <div className="akis"><section className="bolum">
      <div className="ozet-bas">{MODEL_SEKMESI.baslik}<span className="sag">{MODEL_SEKMESI.durum}</span></div>
      <div className="sira-2">
        <Kart baslik="Durum" alt={MODEL_SEKMESI.metin}>
          <dl className="kunye">
            <div><dt>Servis edilen tahmin</dt><dd>{d.servis}{d.servisEski ? <span className="kunye-not">tahmin yanıtı eski; güncel yayın için Tahminler sayfası</span> : null}</dd></div>
            <div><dt>Kalibrasyon</dt><dd>{d.kalibrasyon}{d.kalibYasGun != null ? <span className="kunye-not">{sayiTr(d.kalibYasGun)} gün önce{kalib?.tarih ? ` (${gunYaz(kalib.tarih)})` : ""}</span> : null}</dd></div>
            <div><dt>Gölge kıyası</dt><dd>{d.golge}</dd></div>
            <div><dt>Kabul penceresi</dt><dd>{gunYaz(d.pencere.bas)} – {gunYaz(d.pencere.bit)}<span className="kunye-not">{d.pencere.durum}; Aralık protokolü boyunca tahmin, kalibrasyon ve gölge ayarı değişmez</span></dd></div>
            <div><dt>Finansal A/B/C kıyası</dt><dd><span className="kunye-durum eksik">{d.ab}</span><span className="kunye-not">aynı santral-saat, aynı fiyat ve yön serisiyle mod başına uzlaştırma farkı ölçülmeden sayı basılmaz</span></dd></div>
          </dl>
          <ul className="not-listesi" style={{ marginTop: 10 }}>{MODEL_SEKMESI.madde.map((m) => <li key={m}>{m}</li>)}</ul>
        </Kart>
        <Kart baslik="Başabaş (senaryo)" alt="Aboneliğin kendini karşılaması için dönemde azalması gereken kayıp. Girdiler sizindir; birim maliyet varsayılanı santralın bu dönemdeki kaybından gelir. Senaryodur, vaat değildir."
          sag={<Cipler items={[donem, "senaryo"]} />}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}>
            <label className="girdi-etiket"><span>Abonelik bedeli (TL, dönem başına)</span>
              <input className="girdi mono" type="number" inputMode="decimal" min={0} step="any" value={bedelMetin} onChange={(e) => bedelYaz(e.target.value)} placeholder="sözleşmenizdeki tutar" aria-describedby="fem-bb-bedel-not" /></label>
            <label className="girdi-etiket"><span>Birim maliyet (TL/MWh)</span>
              <input className="girdi mono" type="number" inputMode="decimal" min={0} step="any" value={birimMetin} onChange={(e) => setBirimMetin(e.target.value)}
                placeholder={varsayilanBirim != null ? `${sayiTr(varsayilanBirim, 2)} (varsayılan)` : "varsayılan yok"} aria-describedby="fem-bb-birim-not" /></label>
          </div>
          <p id="fem-bb-birim-not" className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>{o?.basabas ? <>{o.basabas.not} <Rozet n={o.basabas.nitelik} />{o.basabas.kapsam_saat != null && o.basabas.beklenen_saat ? ` kapsam ${sayiTr(o.basabas.kapsam_saat)} / ${sayiTr(o.basabas.beklenen_saat)} saat` : ""}</> : o === undefined ? "Dönem hesabı yükleniyor; birim maliyet varsayılanı bekleniyor." : "Bu kayıtta birim maliyet varsayılanı yok (eski hesap ya da kayıp satırı eksik); değeri siz girin."}</p>
          <dl className="kunye" style={{ marginTop: 12 }}>
            <div><dt>Gerekli kayıp azalması</dt><dd>{bb.gerekli_tl == null ? <span className="kunye-durum eksik">bedel girilmedi</span> : <span className="kunye-sayi">{yaz(bb.gerekli_tl)} TL</span>}<span className="kunye-not" id="fem-bb-bedel-not">abonelik bedeline eşit; dönemde bu kadar kayıp azalmazsa abonelik kendini karşılamaz</span></dd></div>
            <div><dt>MWh karşılığı (yaklaşık)</dt><dd>{bb.yaklasik_mwh == null ? <span className="kunye-durum eksik">{bb.gerekli_tl == null ? "—" : "birim maliyet yok"}</span> : <span className="kunye-sayi">≈ {sayiTr(bb.yaklasik_mwh, 1)} MWh</span>}<span className="kunye-not">bedel / birim maliyet; birim maliyet senaryo olduğundan yaklaşıktır</span></dd></div>
          </dl>
        </Kart>
      </div>
    </section></div>);
}
