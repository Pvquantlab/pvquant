import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { api, ayniysaEskisi, bellekten, hataDurumu, hataDetayi, rolum } from "../../api/client";
import { yazabilir as yazabilirMi } from "../../lib/rol";   // YH-033: tek rol yardımcısı
import { RolAlani } from "../../lib/RolAlani";
import type { GenelBakis as GenelBakisT, KgupRevizyon, KgupOnizleme, KgupSurum, KgupKiyas, PortfoySantralProgramiT } from "../../api/types";
import { Kart, Sayfa, sayiTr } from "./parcalar";
import { yuzdeTr } from "../../lib/bicim";   // 16.11: yüzde işaret sırası tek kural (−%8,4)
import { Meta } from "../../lib/Meta";
import { kirpmaListesi } from "../../lib/kgupIz";   // P6 V2 T1: kırpma izi metni
import { Secici } from "../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)
// YH-031 (29.12.2026): saatlik program tablosu ve grafiği + Genel bakışla aynı uçtan adım hattı
import { AdimHatti } from "../../ui/AdimHatti";
import { Durum as DurumNoktasi, type DurumTonu } from "../../ui/Ozet";
import { hizmetDurumu } from "../../lib/durum";
import { zamanTr } from "../../lib/bicim";
import { adimSatirlari, ayniTeslimGunu, grafikNotu, grafikOlcegi, programSaatleri, PROGRAM_HAZIR_NOTU, revizyonProgramBasligi, saatAdi, seviyeAdi } from "../../lib/kgupProgram";
import { useKapGenisligi } from "./portfoy/grafik/ortak";
import { cizimGenisligi } from "./finans/grafik/yerlesim";

/** v2.608 (Faz 5 F5-A) — KGÜP sayfası: «Üretim programı (KGÜP) — yarının saatlik programı» ve «Bugünün programı — revizyon önerisi»
 *  kartları Tahminler'den TAŞINDI (bileşen gövdeleri, api çağrıları ve durumlar aynen; Tahminler'de yalnız bağlantı kaldı). Piyasa ve
 *  finans grubunun ilk sayfası. İstekler bağımsız, yanıt yoldayken yer tutucu (24.10 kalıbı).
 *  17.11 KGÜP hız ve bütünlük turu: (1) bayat-önce — önizleme ve revizyon bellekte varsa santral geçişinde anında çizilir, ağdan tazelenir
 *  (ayniysaEskisi: aynı veri yeniden çizdirmez); (2) ilk ekran 3 → 2 istek: sürüm geçmişi yalnız açılır alan açılınca istenir (kıyasla aynı kalıp);
 *  (3) iki bölümlü akış (Yarın / Bugün, .akis: 28/14 ritmi, eyebrow) ve kart başlıkları sayfa başlığını yinelemez; (4) gövde iskeletleri
 *  gerçek yerleşimin kalıbında (özet satırı + düğme kümesi + açılır satırlar; revizyonda satır listesi) — veri gelince sıçrama küçülür. */
// 29.10 (F-05 #4): panelin önerdiği her kantil indirilebilir
const KGUP_KANTILLER = ["p10", "p25", "p50", "p75", "p90"] as const;
type KgupKantil = (typeof KGUP_KANTILLER)[number];

export function Kgup({ plantId }: { plantId: string }) {
  const yaz = yazabilirMi(rolum());   // YH-033: izleyicide beyan yükleme pasif (sunucu da reddeder)
  const ds = useDamgaSurumu();   // 26.10 eşzamanlama
  const [kgup, setKgup] = useState<KgupOnizleme | null | undefined>(() => bellekten.kgup(plantId));   // v2.260; 17.11 bayat-önce
  const [kgupHata, setKgupHata] = useState<string | null>(null);
  const [kgupNeden, setKgupNeden] = useState<{ durum: number; detay?: string } | null>(null);   // G1-C (UAT Y-3): 422/5xx boş durum DEĞİL — sunucu gerekçesi gösterilir
  const [kgupKantil, setKgupKantil] = useState<KgupKantil>("p50");   // 29.10
  // 19.11 (canlı özellik testi, Bulgu 2): seçici yalnız indirilecek dosyayı belirliyordu; büyük değer, seviye çipi, dosya adı ve SHA hep P50 kalıyordu
  // (P10 seçip 1.062,9 MWh görüp 665,7 MWh indirmek). Artık önizleme seçili seviyeyi izler; yoldayken eski değer solgun bekler (iskelet seçiciyi sökerdi).
  const [kgupBekliyor, setKgupBekliyor] = useState(false);
  // YH-031: seçili seviye P50 değilken grafikte ve tabloda beklenen değer (P50) ayrı seridir; aynı uç, aynı önbellek anahtarı
  const [kgupP50, setKgupP50] = useState<KgupOnizleme | null | undefined>(() => bellekten.kgup(plantId, "p50"));
  // YH-031: adım hattı Genel bakışın «Yarın programı» bölümüyle AYNI uçtan (`/genel-bakis` → yarin.program); burada durum hesaplanmaz
  const [gb, setGb] = useState<GenelBakisT | null | undefined>(() => bellekten.genelBakis(plantId));
  const [kiyasAcik, setKiyasAcik] = useState(false);   // beyan yüklenince kıyas satırı kendiliğinden açılır
  const [surumler, setSurumler] = useState<KgupSurum[] | undefined>(undefined);   // v2.502 (F-06): indirilen dosyaların sürüm geçmişi
  // T4.5 (D07-04): BAĞLAM = ekrandaki santral. Açılır alanların, yükleme / şablon kayıtlarının ve indirmelerin yanıtı efekt temizliğine bağlı
  // değildi: yanıt yoldayken santral değişirse önceki santralın sürüm listesi, kıyası, işlem mesajı, indirme hatası ve yeniden çekilen önizlemesi
  // yeni santralın ekranına yazılıyordu. Her yanıt artık yalnız isteği atan santral hâlâ ekrandaysa yazılır (önizleme için seviye de aynıysa).
  const santralRef = useRef(plantId); const kantilRef = useRef(kgupKantil);
  useLayoutEffect(() => { santralRef.current = plantId; kantilRef.current = kgupKantil; }, [plantId, kgupKantil]);
  const bagdas = (p: string) => santralRef.current === p;
  const hataYaz = (p: string) => (e: unknown) => { if (bagdas(p)) setKgupHata(String((e as Error).message ?? e)); };
  const onizlemeYenile = (p: string, k: KgupKantil) => { api.kgupOnizleme(p, undefined, k).then((v) => { if (bagdas(p) && kantilRef.current === k) setKgup(v); }).catch(() => {}); };
  const surumleriYenile = () => { const p = plantId; api.kgupSurumler(p).then((v) => { if (bagdas(p)) setSurumler(v); }); };
  const [kiyas, setKiyas] = useState<KgupKiyas | null>(null);   // v2.503: bildirilen ↔ öneri
  const [yukleMesaj, setYukleMesaj] = useState<string | null>(null);
  // 29.10 (v2.506): dışa aktarma biçimi müşterinin dosyasından öğrenilebilir; v2.512: varsayılan artık resmî TPYS KGUP.csv ile birebir
  const [sablonMesaj, setSablonMesaj] = useState<string | null>(null);
  const sablonOgren = (dosya: File) => {
    setSablonMesaj(null); const p = plantId;
    api.kgupSablonOgren(p, dosya).then((r) => {
      if (!bagdas(p)) return;
      setSablonMesaj(`Öğrenildi: ${r.sablon.kolonlar.join(" · ")}; ayraç «${r.sablon.ayrac}», ondalık «${r.sablon.ondalik}».${r.eslesmeyen.length ? ` Yazılmayan kolonlar: ${r.eslesmeyen.join(", ")}.` : ""}${r.uyarilar.length ? ` ${r.uyarilar.join(" ")}` : ""}`);
      onizlemeYenile(p, kantilRef.current);
    }).catch((e) => { if (bagdas(p)) setSablonMesaj(String((e as Error).message ?? e)); });
  };
  const sablonSifirla = () => {
    setSablonMesaj(null); const p = plantId;
    api.kgupSablonSifirla(p).then(() => { if (!bagdas(p)) return; setSablonMesaj("Varsayılan biçime dönüldü."); onizlemeYenile(p, kantilRef.current); })
      .catch((e) => { if (bagdas(p)) setSablonMesaj(String((e as Error).message ?? e)); });
  };
  const bildirilenYukle = (gun: string, dosya: File) => {
    setYukleMesaj(null); const p = plantId;
    api.kgupBildirilenYukle(p, gun, dosya).then((r) => { if (!bagdas(p)) return; setKiyas(r.kiyas); setKiyasAcik(true); api.genelBakis(p).then((v) => { if (v && bagdas(p)) setGb(v); }).catch(() => {}); setYukleMesaj(r.kayit.yeni ? `Kaydedildi: bildirilen sürüm ${r.kayit.surum}, ${sayiTr(r.kayit.toplam_mwh, 1)} MWh.` : "Aynı içerik zaten kayıtlı."); surumleriYenile(); })
      .catch((e) => { if (bagdas(p)) setYukleMesaj(String((e as Error).message ?? e)); });
  };
  const [rv, setRv] = useState<KgupRevizyon | null | undefined>(() => bellekten.kgupRevizyon(plantId));   // v2.507 (F-10); 17.11 bayat-önce
  useEffect(() => {
    let acik = true;
    // 17.11: bellekte varsa anında (iskelet yok), yoksa iskelet; sürüm geçmişi açılış isteği değil (açılır alan açılınca)
    setRv(bellekten.kgupRevizyon(plantId));
    setSurumler(undefined); setKiyas(null); setKiyasAcik(false); setYukleMesaj(null); setSablonMesaj(null); setKgupHata(null);   // inceleme: önceki santralın kıyası/mesajı kalmasın
    api.kgupRevizyon(plantId).then((v) => { if (acik) setRv((e) => (v ? ayniysaEskisi(e, v) : v)); }, () => { if (acik) setRv(null); });
    // YH-031: adım durumları — bellekte varsa anında, ağdan tazelenir; alınamazsa hat çizilmez (sayfanın geri kalanı etkilenmez)
    setGb(bellekten.genelBakis(plantId));
    api.genelBakis(plantId).then((v) => { if (acik) setGb((e) => (v ? ayniysaEskisi(e, v) : v)); }, () => { if (acik) setGb(null); });
    return () => { acik = false; };
  }, [plantId, ds]);   // 26.10 eşzamanlama: damga değişince yeniden çekilir
  const oncekiSantral = useRef(plantId);
  useEffect(() => {
    let acik = true;
    // 19.11 Bulgu 2: önizleme = santral × seviye. Santral geçişinde bellekte yoksa iskelet (17.11 kalıbı); yalnız seviye değişiminde
    // eski değer solgun bekler — seçici kartın gövdesinde, iskelet onu sökerdi (odak kaybı). p50 dışı seviyeler sunucuda aynı anahtarla önbellekli.
    const santralDegisti = oncekiSantral.current !== plantId; oncekiSantral.current = plantId;
    const bellek = bellekten.kgup(plantId, kgupKantil);
    if (bellek || santralDegisti) setKgup(bellek);
    setKgupBekliyor(!bellek); setKgupNeden(null);
    // inceleme: seviye değişiminde yanıt gelmezse (null) eski geçerli değer kalır ve uyarı yazılır — null kartı boşaltıp seçiciyi sökerdi (geri dönüş yolu kapanırdı)
    api.kgupOnizleme(plantId, undefined, kgupKantil).then((v) => { if (acik) { setKgup((e) => (v ? ayniysaEskisi(e, v) : (santralDegisti || e === undefined) ? v : e)); if (!v && !santralDegisti) setKgupHata("Seçilen seviye için önizleme alınamadı; önceki seviyenin değeri gösteriliyor."); setKgupBekliyor(false); } }, (e) => { if (acik) { setKgup((x) => ((santralDegisti || x === undefined) ? null : x)); setKgupNeden({ durum: hataDurumu(e) ?? 0, detay: hataDetayi(e) }); if (!santralDegisti) setKgupHata(`Seçilen seviye için önizleme alınamadı${hataDurumu(e) ? ` (hata kodu ${hataDurumu(e)})` : ""}; önceki seviyenin değeri gösteriliyor.`); setKgupBekliyor(false); } });   // G1-C: hata = boş durum değil; QA İ-1: seviye değişiminde hata sessiz kalmaz
    return () => { acik = false; };
  }, [plantId, ds, kgupKantil]);
  useEffect(() => {   // YH-031: P50 serisi yalnız seçili seviye P50 değilken ayrıca istenir (P50 seçiliyken önizlemenin kendisidir)
    let acik = true;
    setKgupP50(bellekten.kgup(plantId, "p50"));
    if (kgupKantil !== "p50") api.kgupOnizleme(plantId, undefined, "p50").then((v) => { if (acik) setKgupP50((e) => (v ? ayniysaEskisi(e, v) : e)); }, () => {});
    return () => { acik = false; };
  }, [plantId, ds, kgupKantil]);
  // adım hattı yalnız iki yanıt aynı teslim gününü anlatıyorsa (lib/kgupProgram.ayniTeslimGunu)
  const zincir = kgup && gb && ayniTeslimGunu(kgup.gun, gb.yarin.donem) ? gb.yarin : null;
  const adimlar = zincir ? adimSatirlari(zincir.program, { sayi: (v) => sayiTr(v), saat: (iso) => zamanTr(iso) }) : [];
  return (
    <Sayfa baslik="Üretim programı (KGÜP)" alt="KGÜP: kesinleşmiş gün öncesi üretim/tüketim programı. Yarının saatlik üretim programı: dosya üretme, bildirim beyanı ve kıyas; bugünün programı için revizyon önerisi. Dosya PVQuant'ta üretilir, TPYS'ye bildirim müşterinin sistemindendir.">
      {/* v2.260 (Dalga 4.13): KGÜP bildirim dosyası — D-1 15:30 öncesi koşudan saatlik program (TPYS CSV) */}
      {/* 23.10 altıncı tur: hiyerarşi — (1) program özeti: büyük değer + seviye/tahmin zamanı + teslim günü ve
          bildirim durumu rozeti; (2) indirme düğmeleri iki etiketli küme (bildirim dosyası · toplayıcı);
          (3) piyasa takvimi kuralı açılır alanda. Düğmelerin onClick'leri ve api çağrıları aynen. */}
      {/* 29.10 (05 §5, 08 #10): KGÜP kartı ilk ekranda, tek birincil eylem (.dugme-ana), kantil seçimi (P10/P25/P50/P75/P90),
          dosya özeti (SHA-256) ve «indirilen dosya teslim sayılmaz» notu; şablon durumu açık */}
      <div className="akis">
      <section className="bolum">
      <div className="ozet-bas">Yarın<span className="sag">teslim günü programı</span></div>
      <PortfoyTaslagi plantId={plantId} />
      <Kart baslik="Program dosyası — yarının saatlik programı; bildirim beyanı ve kıyas"
        sag={<span className="cip">{kgup ? <Meta items={[`teslim günü ${new Date(kgup.teslim.hedef_gun + "T12:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "short" })}`, `teyit ${kgup.teslim.teyit_saati.slice(0, 5)}`]} /> : kgup === undefined ? "hesaplanıyor" : kgupNeden ? (kgupNeden.durum === 422 ? "dosya üretilemedi" : "alınamadı") : "tahmin bekleniyor"}</span>}>   {/* QA İ-3: çip gövdeyle çelişmez */}
        {kgup === undefined ? (
          /* 24.10: yanıt yoldayken «program henüz yok» yazılmaz — yer tutucu (önce boş durum görünüp sonra doluyordu); 17.11: gövde kalıbında iskelet */
          <ProgramIskeleti />
        ) : kgup ? (
          <>
            <div className="program-ozet" aria-busy={kgupBekliyor || undefined}>
              <span className="sayi-buyuk">{sayiTr(kgup.toplam_mwh, 1)} <small className="t-govde" style={{ fontWeight: 400, color: "var(--soluk)" }}>MWh</small></span>
              <span className="soluk t-ikincil"><Meta items={[kgup.kantil.toUpperCase(), `tahmin ${kgup.kosu.run_at ? new Date(kgup.kosu.run_at).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : "—"}`]} /></span>
              <span className={`rozet ${kgup.teslim.durum === "pencere_acik" ? "rozet-ok" : "rozet-notr"}`}>
                bildirim saati {kgup.teslim.durum === "pencere_acik" ? "açık" : kgup.teslim.durum === "erken" ? "henüz açılmadı" : "kapandı"} (14:00–15:30)
              </span>
              {kgup.oneri && kgup.oneri.durum === "ok" && kgup.oneri.kantil &&
                <span className="cip" title={kgup.oneri.not ?? ""}>önerilen seviye {kgup.oneri.kantil.toUpperCase()}</span>}
              {kgup.eak && <span className="cip" title="Verilebilecek en yüksek güç (mevzuatta emre amade kapasite, EAK); Santral ayarları › Program sınırları">EAK {sayiTr(kgup.eak.eak_mw, 2)} MW ({({ gecici: "geçici kısıt", eak_alani: "EAK alanı", ac_tavani: "AC sınırı", kurulu_guc: "kurulu güç" } as Record<string, string>)[kgup.eak.kaynak] ?? kgup.eak.kaynak})</span>}
            </div>
            {/* YH-031: dört adım — durum ve sözcük Genel bakışla aynı uçtan; TEİAŞ teyidi her zaman «doğrulanamadı» */}
            {adimlar.length > 0 && <div className="ui kgup-hat"><AdimHatti aria-label="Yarının programı: adımlar" adimlar={adimlar.map((a) => ({ kod: a.kod,
              ad: <span className="kgup-adim-ad"><span className="kgup-adim-no" aria-hidden="true">{a.no}</span>{a.ad}</span>,
              durum: <DurumNoktasi ton={durumTonu(a.durum)}>{a.etiket ?? hizmetDurumu(a.durum).etiket}</DurumNoktasi>,
              not: a.notlar.length > 0 && a.notlar.map((n) => <span key={n} className="kgup-adim-not">{n}</span>) }))} /></div>}
            {/* YH-032: eylem cümlesi Genel bakışla aynı alandan (yarin.eylem); bildirim saati geçtiyse gün içi revizyona yönlendirir */}
            {adimlar.length > 0 && zincir?.eylem && <p className="form-not kgup-eylem" role="note"><b>Eylem:</b> {zincir.eylem}</p>}
            {/* YH-031: bildirilecek programın 24 saati — dosyayı indirmeden görülür (grafik + aşağıda tablo) */}
            <SaatlikGrafik kgup={kgup} p50={kgupKantil === "p50" ? null : kgupP50} bekliyor={kgupBekliyor} />
            <div className="dugme-grubu">
              <div>
                <div className="etiket-ust">Bildirim dosyası</div>
                <div className="dugme-sira">
                  <Secici className="girdi" aria-label="Program seviyesi (kantil)" value={kgupKantil} onChange={(e) => setKgupKantil(e.target.value as KgupKantil)}>
                    {KGUP_KANTILLER.map((k) => <option key={k} value={k}>{k.toUpperCase()}{k === "p50" ? " (beklenen)" : k === "p10" ? " (temkinli)" : k === "p90" ? " (iddialı)" : ""}</option>)}
                  </Secici>
                  <button className="dugme dugme-ana" disabled={kgupBekliyor} onClick={() => { setKgupHata(null); { const p = plantId; api.kgupIndir(p, undefined, kgupKantil).then(() => { if (bagdas(p)) surumleriYenile(); }).catch(hataYaz(p)); } }}>KGÜP (CSV)</button>
                  {/* v2.512: EAK TPYS'de ayrı ekran ve ayrı dosya (EAK.csv; 09:00–15:30); kurulu güç farkı «kaynak yetersizliği» sütununda */}
                  <button className="dugme" disabled={kgupBekliyor} title="TPYS «EAK giriş» ekranı için ayrı dosya (EAK.csv biçimi); bildirim saati 09:00–15:30" onClick={() => { setKgupHata(null); api.kgupIndir(plantId, undefined, kgupKantil, "eak").catch(hataYaz(plantId)); }}>EAK (CSV)</button>
                </div>
              </div>
              {/* YH-031: bildirim beyanı kapalı satırın içinden öne alındı — dosya seçimi tek tık; kayıt ve kıyas aynı uç (v2.503) */}
              <div>
                <div className="etiket-ust">Bildirim beyanı</div>
                <RolAlani yazabilir={yaz}>
                <label className="girdi-etiket">Bildirilen dosya ({new Date(kgup.gun + "T12:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "short" })} için)
                  <input className="girdi" type="file" accept=".csv,text/csv" title="TPYS'ye yüklediğiniz KGÜP dosyası; beyan olarak saklanır ve öneriyle saat saat kıyaslanır" onChange={(e) => { const f = e.target.files?.[0]; if (f) bildirilenYukle(kgup.gun, f); e.target.value = ""; }} /></label>
                </RolAlani>
              </div>
              {/* v2.275: toplayıcı/DSG çıktısı — bantlı saatlik ve 15 dk (2027 hazırlığı) */}
              <div>
                <div className="etiket-ust">Toplayıcı / DSG</div>
                <div className="dugme-sira">
                  <button className="dugme" onClick={() => { setKgupHata(null); api.toplayiciIndir(plantId, "xlsx", 60).catch(hataYaz(plantId)); }}>Toplayıcı (Excel, saatlik)</button>
                  <button className="dugme" onClick={() => { setKgupHata(null); api.toplayiciIndir(plantId, "csv", 15).catch(hataYaz(plantId)); }}>Toplayıcı (CSV, 15 dk)</button>
                </div>
              </div>
            </div>
            {kgupHata && <p className="t-ikincil" style={{ color: "var(--uyari-metin)", margin: "8px 0 0" }}>{kgupHata}</p>}
            {yukleMesaj && <p className="t-ikincil" role="status" style={{ margin: "8px 0 0", color: yukleMesaj.startsWith("Kaydedildi") || yukleMesaj.startsWith("Aynı") ? undefined : "var(--uyari-metin)" }}>{yukleMesaj}</p>}
            <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>
              {kgup.bildirim ?? PROGRAM_HAZIR_NOTU}
              {kgup.sablon && ` Dosya biçimi: ${kgup.sablon.kaynak ? "müşteri dosyasından öğrenildi" : "TPYS şablonu (KGUP.csv, EAK.csv)"}.`}{kgup.sha256 && <> Dosya özeti (SHA-256): <span className="kimlik">{kgup.sha256.slice(0, 12)}…</span></>}
            </p>
            <SaatlikTablo kgup={kgup} p50={kgupKantil === "p50" ? null : kgupP50} />
            {kgup.uyarilar.length > 0 && <ul className="not-listesi uyari">{kgup.uyarilar.map((u) => <li key={u}>{u}</li>)}</ul>}
            {/* P6 V2 T1: kırpma izi — tahminin ilk değeri ve uygulanan sınır; dosyadaki değer değişmez */}
            {kgup.kirpmalar && kgup.kirpmalar.length > 0 && (() => { const iz = kirpmaListesi(kgup.kirpmalar); return (
              <details className="aciklama genis" open>
                <summary>Sınıra göre değiştirilen saatler ({sayiTr(iz.saat)})</summary>
                {kgup.kirpma_notu && <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>{kgup.kirpma_notu}</p>}
                <ul className="not-listesi">{iz.satirlar.map((m) => <li key={m}>{m}</li>)}{iz.kalan > 0 && <li>ve {sayiTr(iz.kalan)} satır daha</li>}</ul>
              </details>); })()}
            {kgup.sicrama_saatleri.length > 0 && <p className="t-ikincil" style={{ margin: "8px 0 0" }}>≥200 MWh ani değişim: saat {kgup.sicrama_saatleri.join(", ")}; dosyada 15 dakikalık adımlar.</p>}
            {/* v2.502 (F-06): sürüm geçmişi — her indirme değiştirilemez kayıt; aynı içerik yeni sürüm açmaz; dosya bayt bayt geri alınır */}
            <details className="aciklama genis" onToggle={(e) => { if ((e.currentTarget as HTMLDetailsElement).open && surumler === undefined) surumleriYenile(); }}>   {/* 17.11: açılınca istenir */}
              <summary>Sürüm geçmişi{surumler && surumler.length > 0 ? ` (${sayiTr(surumler.length)} kayıt)` : ""}</summary>
              {surumler === undefined ? <p className="soluk">yükleniyor…</p>
               : surumler.length === 0 ? <p className="soluk">Henüz indirilmiş dosya yok. Her KGÜP ve EAK indirmesi sürüm olarak saklanır; aynı içerik yeniden indirilince yeni sürüm açılmaz.</p>
               : (
                <div className="grafik-kaydir">
                  <table className="veri dar">
                    <thead><tr><th>Teslim günü</th><th>Kaynak</th><th>Sürüm</th><th>Seviye</th><th>Tahmin</th><th>Toplam (MWh)</th><th>İndiren</th><th>Kayıt</th><th>Özet (SHA-256)</th><th aria-hidden="true" /></tr></thead>
                    <tbody>
                      {surumler.map((v) => (
                        <tr key={v.id}>
                          <td>{new Date(v.teslim_gunu + "T12:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "short" })}</td>
                          <td>{v.kaynak === "musteri" ? <span className="rozet rozet-notr rozet-kucuk" title="Müşteri beyanı; TEİAŞ teyidi doğrulanmadı">bildirilen</span> : v.kaynak === "eak" ? <span className="rozet rozet-notr rozet-kucuk" title="TPYS EAK.csv biçiminde emre amade kapasite dosyası (v2.513)">EAK</span> : <>öneri{v.gop_esas && <span className="rozet rozet-ok rozet-kucuk" style={{ marginLeft: 6 }} title="Gün öncesi piyasası teklif kapanışından (bir gün önce 12:30) önce indirilen son öneri; GÖP teklifine esas alınabilecek sürüm">GÖP'e esas</span>}</>}</td>
                          <td>{v.surum}</td><td>{v.kantil === "bildirilen" || v.kantil === "eak" ? "—" : v.kantil.toUpperCase()}</td>
                          <td>{v.run_at ? new Date(v.run_at).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : "—"}</td>
                          <td>{v.toplam_mwh != null ? sayiTr(v.toplam_mwh, 1) : "—"}</td>
                          <td>{v.indiren ?? "API"}</td>
                          <td>{new Date(v.olusturma).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" })}</td>
                          <td title={v.sha256}>{v.sha256.slice(0, 12)}…</td>
                          <td><button className="dugme" onClick={() => { setKgupHata(null); api.kgupSurumIndir(plantId, v.id).catch(hataYaz(plantId)); }}>İndir</button></td>
                        </tr>))}
                    </tbody>
                  </table>
                </div>
              )}
            </details>
            {/* v2.503 (F-06): müşterinin TPYS'ye bildirdiği dosya — beyan kaydı + öneriyle saat saat kıyas */}
            <details className="aciklama genis" open={kiyasAcik} onToggle={(e) => { const acik = (e.currentTarget as HTMLDetailsElement).open; setKiyasAcik(acik); if (acik && kiyas === null) { const p = plantId; api.kgupKiyas(p, kgup.gun).then((v) => { if (v && bagdas(p)) setKiyas(v); }); } }}>
              <summary>Bildirilen KGÜP ile kıyas</summary>
              <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>
                TPYS'ye yüklediğiniz dosyayı yukarıdaki «Bildirim beyanı» alanından yükleyin; beyan olarak değiştirilemez biçimde saklanır ve PVQuant önerisiyle saat saat kıyaslanır. TEİAŞ teyidi burada doğrulanmaz.
              </p>
              {kiyas && kiyas.ozet && (
                <>
                  <p className="t-ikincil" style={{ margin: "8px 0 6px" }}>
                    {kiyas.ozet.ayni ? "Bildirilen program öneriyle aynı." : <>Bildirilen program öneriden {sayiTr(kiyas.ozet.farkli_saat)} saatte ayrılıyor: toplam fark {sayiTr(kiyas.ozet.fark_toplam_mwh, 3)} MWh, mutlak {sayiTr(kiyas.ozet.fark_mutlak_mwh, 3)} MWh; en büyük fark {String(kiyas.ozet.en_buyuk_fark_saat).padStart(2, "0")}:00 saatinde {sayiTr(kiyas.ozet.en_buyuk_fark_mwh, 3)} MWh.</>}
                    {kiyas.oneri && ` Kıyaslanan: öneri sürüm ${kiyas.oneri.surum}`}{kiyas.bildirilen && `, bildirilen sürüm ${kiyas.bildirilen.surum}.`}
                  </p>
                  {!kiyas.ozet.ayni && (
                    <div className="grafik-kaydir">
                      <table className="veri sayisal dar">
                        <thead><tr><th>Saat</th><th>Öneri (MWh)</th><th>Bildirilen (MWh)</th><th>Fark (MWh)</th></tr></thead>
                        <tbody>{kiyas.saatler.filter((h) => Math.abs(h.fark_mwh) > 0.0005).map((h) => (
                          <tr key={h.saat}><td>{String(h.saat).padStart(2, "0")}:00</td><td>{sayiTr(h.oneri_mwh, 3)}</td><td>{sayiTr(h.bildirilen_mwh, 3)}</td><td>{sayiTr(h.fark_mwh, 3)}</td></tr>))}</tbody>
                      </table>
                    </div>
                  )}
                </>
              )}
              {kiyas && !kiyas.ozet && <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>{kiyas.bildirilen ? "Bu gün için indirilmiş öneri yok; kıyas yapılamadı." : "Bu gün için bildirilen dosya henüz yüklenmedi."}</p>}
            </details>
            <details className="aciklama genis">
              <summary>Bildirim dosyası biçimi{kgup.sablon?.kaynak ? " · müşteri dosyasından" : " · varsayılan"}</summary>
              <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>
                {kgup.sablon ? <>Şu anki biçim: {kgup.sablon.kolonlar.join(" · ")}; ayraç «{kgup.sablon.ayrac}», ondalık «{kgup.sablon.ondalik}». {kgup.sablon.durum.charAt(0).toLocaleUpperCase("tr-TR") + kgup.sablon.durum.slice(1)}.</> : "Biçim bilgisi yok."}
                {" "}Bir KGÜP dosyası seçin (CSV ya da Excel); kolon adları, sırası, ayraç ve ondalık o dosyadan öğrenilir ve sonraki KGÜP indirmeleri aynı biçimde çıkar. EAK dosyası her zaman TPYS EAK.csv biçimindedir.
              </p>
              <RolAlani yazabilir={yaz}>
              <div className="dugme-sira" style={{ alignItems: "flex-end", flexWrap: "wrap", gap: 8 }}>
                <label className="girdi-etiket">Örnek dosya
                  <input className="girdi" type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={(e) => { const f = e.target.files?.[0]; if (f) sablonOgren(f); e.target.value = ""; }} /></label>
                {kgup.sablon?.kaynak && <button className="dugme" onClick={sablonSifirla}>Varsayılana dön</button>}
              </div>
              </RolAlani>
              {sablonMesaj && <p className="t-ikincil" style={{ margin: "8px 0 0", color: sablonMesaj.startsWith("Öğrenildi") || sablonMesaj.startsWith("Varsayılan") ? undefined : "var(--uyari-metin)" }}>{sablonMesaj}</p>}
            </details>
            <details className="aciklama">
              <summary>Piyasa takvimi ve program kuralı</summary>
              <p>
                {kgup.gip && `${kgup.gip.kural} Örnek: ${kgup.gip.ornek_teslimat} teslimatı için kapı ${kgup.gip.ornek_kapi}, revizyon son ${kgup.gip.ornek_revizyon_son}. `}
                Program, teslim saatinden (bir gün önce 15:30) önce verilmiş son tahminin saatlik beklenen (P50) değeridir; program ≤ verilebilecek en yüksek güç (EAK) ≤ kurulu güç
                kuralı uygulanır. KGÜP dosyasının sütun yapısı TPYS KGUP.csv ile aynıdır; ondalık ayraç ve TPYS kabulü doğrulanmadı, «Bildirim dosyası biçimi» alanından kendi dosyanızla değiştirilebilir; EAK ayrı dosyadır (TPYS EAK.csv, bildirim 09:00–15:30). Dosya bir öneridir, bildirim TPYS'de yapılır.
              </p>
            </details>
          </>
        ) : (
          <div className="bos-durum" role="status">   {/* G1-C: 409 (program yok) ile 422 (dosya üretilemedi) ve diğer hatalar ayrı metin; sunucu gerekçesi gizlenmez */}
            {kgupNeden?.durum === 422 ? (<>
              <div className="bos-bas">Yarının program dosyası üretilemedi</div>
              <p>{kgupNeden.detay ? `${kgupNeden.detay} ` : ""}Tahmin yayını tamamlanınca bu sayfayı yenileyin; sorun sürerse Santralim'de veri kaynağınızı kontrol edin.</p>
            </>) : kgupNeden ? (<>
              <div className="bos-bas">Program önizlemesi alınamadı</div>
              <p>{kgupNeden.durum ? `Hata kodu ${kgupNeden.durum}. ` : "Bağlantı kurulamadı. "}Sayfayı yenileyin; sorun sürerse Hakkında sayfasındaki hizmet sağlığına bakın.</p>
            </>) : (<>
              <div className="bos-bas">Yarın için program henüz yok</div>
              <p>Teslim saatinden önce verilmiş tahmin yok; sabah tahmini üretildiğinde burada görünür.</p>
            </>)}
          </div>
        )}
      </Kart>
      </section>
      {/* v2.507 (F-10): bugünün programı ↔ güncel beklenti — eşik üstü ve revize edilebilir saatler; yol gösterici, kayıt yazmaz */}
      <section className="bolum">
      <div className="ozet-bas">Bugün<span className="sag">gün içi revizyon</span></div>
      <Kart baslik="Revizyon önerisi — bugünün programı ↔ güncel beklenti"
        sag={<span className="cip">{rv === undefined ? "hesaplanıyor" : rv?.durum === "ok" ? <Meta items={[rv.oneri_saatleri.length ? `${sayiTr(rv.oneri_saatleri.length)} saat öneri` : "öneri yok", `eşik ${yuzdeTr(rv.esik_oran * 100, 0)}`, rv.program_kaynagi ?? ""]} /> : rv?.durum === "gun_bitti" ? "gün bitti" : rv?.durum === "program_yok" ? "bugün için program yok" : "tahmin yok"}</span>}>
        {rv === undefined ? <RevizyonIskeleti />
         : !rv || rv.durum !== "ok" ? (
          <div className="bos-durum">
            <div className="bos-bas">{rv?.durum === "gun_bitti" ? "Bugünün revizyon pencereleri kapandı." : rv?.durum === "program_yok" ? "Bugün için bildirilmiş ya da indirilmiş program bulunamadı." : "Güncel tahmin olmadığından kıyas yapılamadı."}</div>
            <p>Program kaynağı sırasıyla: panele yüklenen bildirilen dosya, indirilen son öneri, 15:30 kesimi öncesi tahmin. Her saatin revizyon son anı GİP kapı kapanışı + 30 dakikadır.</p>
          </div>
        ) : (
          <>
            {rv.oneri_saatleri.length > 0
              ? <p className="t-ikincil" style={{ margin: "0 0 8px" }}><b>Öneri:</b> saat {rv.oneri_saatleri.map((h) => `${String(h).padStart(2, "0")}:00`).join(", ")} için program güncel beklentiden eşik üstü sapıyor; bu saatlerde fark {sayiTr(rv.saatler.filter((u) => u.oneri).reduce((a, u) => a + (u.fark_mwh ?? 0), 0), 1)} MWh.{rv.ilk_revizyon_son && <> İlk saat için revizyon son anı <b>{new Date(rv.ilk_revizyon_son).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}</b>.</>}</p>
              : rv.saatler.length === 0
              ? <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>Bugün için kalan üretim saati yok; revizyon önerisi yarının programıyla yenilenir.</p>   /* G4-10 (Q-23) */
              : <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>Kalan saatlerde program ile güncel beklenti arasındaki fark eşiğin altında; revizyon gerekmiyor.</p>}
            <div className="grafik-kaydir">
              <table className="veri">
                <thead><tr><th>Saat</th><th>{revizyonProgramBasligi(rv.program_kaynak_kodu)} (MWh)</th><th>Güncel beklenti (MWh)</th><th>Fark (MWh)</th><th>Eşik (MWh)</th><th>Revizyon son anı</th><th></th></tr></thead>
                <tbody className="mono">
                  {rv.saatler.map((u) => (
                    <tr key={u.saat}><td>{String(u.saat).padStart(2, "0")}:00</td><td>{sayiTr(u.program_mwh, 3)}</td><td>{u.beklenen_mwh != null ? sayiTr(u.beklenen_mwh, 3) : "—"}</td>
                      <td>{u.fark_mwh != null ? sayiTr(u.fark_mwh, 3) : "—"}</td><td>{sayiTr(u.esik_mwh, 3)}</td>
                      <td>{new Date(u.revizyon_son).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}{!u.revize_mumkun && <span className="soluk"> (geçti)</span>}</td>
                      <td>{u.oneri ? <span className="rozet rozet-uyari rozet-kucuk">revize et</span> : u.revize_mumkun && (u.program_mwh > 0 || (u.beklenen_mwh ?? 0) > 0) ? <span className="rozet rozet-ok rozet-kucuk">uygun</span> : ""}</td></tr>))}
                </tbody>
              </table>
            </div>
            <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>Program: {rv.program_kaynagi}. Güncel beklenti: {rv.beklenen_kaynagi}. {rv.not}</p>
          </>
        )}
      </Kart>
      </section>
      </div>
    </Sayfa>
  );
}

/** Faz 3 tur 2 P7 (04.12.2026): Portföy › Risk ve program'dan gelen `#kgup/<santral>?portfoy=<id>&senaryo=<kod>` sorgusu — seçili senaryonun santral programı
 *  yalnız ÖNİZLEME olarak yüklenir (api.portfoySenaryoSantralProgrami, salt okur): kaydedilmez, indirilmez, bildirilmez; «taslak — bildirilmedi» etiketi. */
function portfoySorgusu(): { portfoy: string; senaryo: string } | null {
  const q = new URLSearchParams(window.location.hash.split("?")[1] ?? "");
  const portfoy = q.get("portfoy"), senaryo = q.get("senaryo");
  return portfoy && senaryo && /^[A-Za-z0-9_-]{1,64}$/.test(portfoy) && /^[a-z_]{1,32}$/.test(senaryo) ? { portfoy, senaryo } : null;
}
function PortfoyTaslagi({ plantId }: { plantId: string }) {
  const [sorgu] = useState(portfoySorgusu);
  const [v, setV] = useState<PortfoySantralProgramiT | null | undefined>(() => (sorgu ? bellekten.portfoySenaryoSantralProgrami(sorgu.portfoy, sorgu.senaryo) : null));
  useEffect(() => { if (!sorgu) return; let acik = true; api.portfoySenaryoSantralProgrami(sorgu.portfoy, sorgu.senaryo).then((r) => { if (acik) setV(r); }, () => { if (acik) setV(null); }); return () => { acik = false; }; }, [sorgu]);
  if (!sorgu) return null;
  const s = v && v.durum === "ok" ? v.santraller?.find((x) => x.plant_id === plantId) ?? null : null;
  return (   // Yarın bölümünün içinde (ayrı bölüm açmaz; iki bölümlü akış pini korunur)
      <Kart baslik={`Portföy senaryosu, taslak program — ${v?.ad ?? "portföy senaryosu"}`} alt="Portföy sayfasından açıldı; bu santralin saatlik taslağı. Kaydedilmez ve bildirilmez; bildirim yalnız yukarıdaki dosya ile ve sizin elinizle."
        sag={<span className="rozet rozet-notr rozet-kucuk">taslak, bildirilmedi</span>}>
        {v === undefined ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Senaryo programı yükleniyor…</p>
          : v === null ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Senaryo programı alınamadı; Portföy sayfasından yeniden açın.</p>
          : v.durum !== "ok" ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Bu senaryo için program yok: {v.neden ?? "aralık doğrulanmadı"}.</p>
          : !s ? <p className="soluk t-ikincil" style={{ margin: 0 }}>Seçili santral bu portföy senaryosunda yer almıyor.</p>
          : <>
            <p className="t-ikincil" style={{ margin: "0 0 8px" }}>{new Date((v.gun ?? "") + "T12:00:00").toLocaleDateString("tr-TR", { day: "numeric", month: "long" })} için toplam <b>{s.toplam_mwh == null ? "—" : sayiTr(s.toplam_mwh, 1)} MWh</b>; saatler yerel.</p>
            <div className="grafik-kaydir"><table className="veri sayisal dar"><thead><tr><th>Saat</th><th>Taslak (MWh)</th></tr></thead>
              <tbody>{s.saatlik.map((h) => <tr key={h.saat}><td>{String(new Date(h.saat).getHours()).padStart(2, "0")}:00</td><td>{h.mwh == null ? "—" : sayiTr(h.mwh, 3)}</td></tr>)}</tbody></table></div>
            <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>{v.yazma ?? "Taslaktır; bildirim yalnız KGÜP sayfasında kullanıcı eliyle."} <a href="#portfoyler">Portföy sayfasına dön</a></p>
          </>}
      </Kart>);
}

/** Durum sözlüğü (lib/durum) → ortak bileşen tonu; Genel bakıştaki eşlemeyle aynı. Sözcük ve ton uçtaki durum kodundan gelir. */
const durumTonu = (durum: string): DurumTonu => { const c = hizmetDurumu(durum).sinif; return c.includes("rozet-kritik") ? "kritik" : c.includes("rozet-uyari") ? "dikkat" : c.includes("rozet-ok") ? "ok" : "notr"; };

/** YH-031 — yarının saatlik programı (grafik). Mavi çizgi indirilecek program (seçili seviye); seçili seviye P50 değilse beklenen değer (P50)
 *  ince arduvaz çizgi; EAK tavanı kesikli. Solargis grafik dili: yalnız yatay kıl ızgara, koyu taban, lejant altta ortalı; AC / EAK sınırı
 *  kuralı (grafik-tema 10): tavan seriye yakınsa eksene alınır, değilse çizilmez ve değeri açıklamada yazılır. Hesap yok (lib/kgupProgram). */
function SaatlikGrafik({ kgup, p50, bekliyor }: { kgup: KgupOnizleme; p50: KgupOnizleme | null | undefined; bekliyor: boolean }) {
  const [secili, setSecili] = useState<number | null>(null);
  const kap = useRef<HTMLElement>(null);
  const W = cizimGenisligi(useKapGenisligi(kap, 720));
  const p50Ayri = kgup.kantil !== "p50";
  const saatler = programSaatleri(kgup, p50Ayri ? p50 : null);
  if (saatler.length === 0) return null;
  const p50Tam = p50Ayri && saatler.every((x) => x.p50_mwh != null);
  const olcek = grafikOlcegi(saatler);
  const H = 212, SOL = 52, SAG = 12, UST = 22, TABAN = H - 26, GEN = W - SOL - SAG, bw = GEN / saatler.length;
  const y = (v: number) => TABAN - (v / olcek.tavan) * (TABAN - UST);
  const xo = (i: number) => SOL + i * bw + bw / 2;
  const hane = olcek.tavan < 10 ? 1 : 0;
  const cizgi = (al: (x: (typeof saatler)[number]) => number) => saatler.map((x, i) => `${xo(i)},${y(al(x))}`).join(" ");
  const eakYolu = olcek.eakGorunur ? saatler.map((x, i) => x.eak_mw == null ? "" : `M${SOL + i * bw},${y(x.eak_mw)}H${SOL + (i + 1) * bw}`).join("") : "";
  const sec = secili != null ? saatler[secili] : null;
  const sv = seviyeAdi(kgup.kantil);
  return (
    <figure ref={kap} className="kgup-saatlik" aria-label="Yarının saatlik programı" aria-busy={bekliyor || undefined}>
      <div className="etiket-ust">Saatlik program</div>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby="kgup-saatlik-bas" aria-describedby="kgup-saatlik-tablo" className="fem-svg" onMouseLeave={() => setSecili(null)}>
        <title id="kgup-saatlik-bas">Yarının saatlik programı, MWh</title>
        <text x={SOL} y={12} className="fem-svg-etiket soluk">[MWh]</text>
        <text x={SOL - 6} y={y(olcek.tavan) + 4} textAnchor="end" className="fem-svg-etiket">{sayiTr(olcek.tavan, hane)}</text>
        <text x={SOL - 6} y={y(olcek.tavan / 2) + 4} textAnchor="end" className="fem-svg-etiket">{sayiTr(olcek.tavan / 2, olcek.tavan / 2 < 10 ? 1 : 0)}</text>
        <text x={SOL - 6} y={TABAN + 4} textAnchor="end" className="fem-svg-etiket">0</text>
        <line x1={SOL} x2={W - SAG} y1={y(olcek.tavan)} y2={y(olcek.tavan)} className="kgup-izgara" /><line x1={SOL} x2={W - SAG} y1={y(olcek.tavan / 2)} y2={y(olcek.tavan / 2)} className="kgup-izgara" />
        <line x1={SOL} x2={W - SAG} y1={TABAN} y2={TABAN} className="kgup-taban" />
        {eakYolu && <path d={eakYolu} className="kgup-eak-cizgi" fill="none" />}
        {p50Tam && <polyline points={cizgi((x) => x.p50_mwh as number)} className="kgup-p50-cizgi" fill="none" />}
        <polyline points={cizgi((x) => x.secili_mwh)} className="fem-plan-cizgi" fill="none" />
        <g role="list" aria-label="Saat başına program">{saatler.map((x, i) => (
          <g key={x.saat} className={`fem-saat${secili === i ? " secili" : ""}`} tabIndex={0} role="listitem"
            aria-label={`${saatAdi(x.saat)} program ${sayiTr(x.secili_mwh, 3)} MWh${p50Tam ? `, P50 ${sayiTr(x.p50_mwh as number, 3)} MWh` : ""}${x.eak_mw != null ? `, EAK tavanı ${sayiTr(x.eak_mw, 2)} MW` : ""}`}
            onMouseEnter={() => setSecili(i)} onFocus={() => setSecili(i)} onBlur={() => setSecili(null)} onClick={() => setSecili(i)}>
            <rect x={SOL + i * bw} y={UST - 6} width={bw} height={TABAN - UST + 6} className="fem-saat-hedef" />
            {secili === i && <circle cx={xo(i)} cy={y(x.secili_mwh)} r={4} className="kgup-im" />}
            {i % 3 === 0 && <text x={xo(i)} y={H - 8} textAnchor="middle" className="fem-svg-etiket">{String(x.saat).padStart(2, "0")}</text>}
          </g>))}</g>
      </svg>
      <p className="fem-saat-ipucu" role="status">{sec
        ? <><b>{saatAdi(sec.saat)}</b> program ({sv}) {sayiTr(sec.secili_mwh, 3)} MWh{p50Tam && <>; P50 {sayiTr(sec.p50_mwh as number, 3)} MWh</>}{sec.eak_mw != null && <>; EAK tavanı {sayiTr(sec.eak_mw, 2)} MW</>}{sec.sinir && "; sınıra göre değiştirildi"}</>
        : "Saat seçin: program ve tavan değerleri burada yazılır."}</p>
      <div className="lejant" role="list" aria-label="grafik açıklaması">
        <span role="listitem"><i className="kgup-ornek program" aria-hidden="true" />Program ({sv})</span>
        {p50Tam && <span role="listitem"><i className="kgup-ornek p50" aria-hidden="true" />Beklenen (P50)</span>}
        {olcek.eakGorunur && <span role="listitem"><i className="kgup-ornek eak" aria-hidden="true" />EAK tavanı</span>}
      </div>
      <figcaption className="fem-svg-aciklama">{grafikNotu(olcek, sayiTr)}</figcaption>
    </figure>);
}

/** YH-031 — yarının saatlik programı (tablo): 24 satır saat × MWh; sayılar indirilecek dosyadaki değerlerdir (aynı yanıtın `satirlar` alanı). */
function SaatlikTablo({ kgup, p50 }: { kgup: KgupOnizleme; p50: KgupOnizleme | null | undefined }) {
  const p50Ayri = kgup.kantil !== "p50";
  const saatler = programSaatleri(kgup, p50Ayri ? p50 : null);
  if (saatler.length === 0) return null;
  const p50Tam = p50Ayri && saatler.every((x) => x.p50_mwh != null);
  const sinirVar = saatler.some((x) => x.sinir);
  return (
    <details className="aciklama genis" open>
      <summary>Saatlik program tablosu ({sayiTr(saatler.length)} saat)</summary>
      <div className="grafik-kaydir">
        <table className="veri sayisal dar" id="kgup-saatlik-tablo">
          <caption className="gorsel-gizli">Yarının saatlik programı: saat, program, EAK tavanı</caption>
          <thead><tr><th scope="col">Saat</th><th scope="col">Program · {seviyeAdi(kgup.kantil)} (MWh)</th>{p50Tam && <th scope="col">Beklenen · P50 (MWh)</th>}<th scope="col">EAK tavanı (MW)</th>{sinirVar && <th scope="col">Not</th>}</tr></thead>
          <tbody>{saatler.map((x) => (
            <tr key={x.saat}><td>{saatAdi(x.saat)}</td><td>{sayiTr(x.secili_mwh, 3)}</td>{p50Tam && <td>{sayiTr(x.p50_mwh as number, 3)}</td>}<td>{x.eak_mw != null ? sayiTr(x.eak_mw, 2) : "—"}</td>{sinirVar && <td className="metin">{x.sinir ? "sınıra göre değiştirildi" : ""}</td>}</tr>))}</tbody>
          <tfoot><tr><th scope="row">Toplam</th><td>{sayiTr(kgup.toplam_mwh, 3)}</td>{p50Tam && <td>{p50 ? sayiTr(p50.toplam_mwh, 3) : "—"}</td>}<td></td>{sinirVar && <td></td>}</tr></tfoot>
        </table>
      </div>
    </details>);
}

/** 17.11 — gövde iskeletleri: gerçek yerleşimin kalıbı (ölçüm 1440 px: program gövdesi ~340 px = özet satırı 29 + düğme kümesi 61 + not 40 +
 *  dört açılır satır; revizyon gövdesi gün ortasında ~450 px = not + 13 saat satırı). Sayı/veri göstermez; hareket yok. */
function ProgramIskeleti() {
  return (
    <div className="iskelet-govde" role="status" aria-live="polite" aria-label="Yükleniyor">
      <div className="program-ozet"><span className="iskelet-alan" style={{ height: 30, width: 150 }} /><span className="iskelet-alan" style={{ height: 14, width: 200 }} /><span className="iskelet-alan" style={{ height: 22, width: 240, borderRadius: "var(--r-etiket)" }} /></div>
      <span className="iskelet-alan" style={{ height: 58, width: "100%", marginTop: 10 }} />
      <span className="iskelet-alan" style={{ height: 212, width: "100%", marginTop: 10 }} />
      <div className="dugme-grubu">
        <div><span className="iskelet-alan" style={{ height: 12, width: 110 }} /><span className="iskelet-alan" style={{ height: 34, width: 300 }} /></div>
        <div><span className="iskelet-alan" style={{ height: 12, width: 110 }} /><span className="iskelet-alan" style={{ height: 34, width: 320 }} /></div>
      </div>
      <span className="iskelet-alan" style={{ height: 14, width: "85%", marginTop: 6 }} />
      {Array.from({ length: 4 }, (_, i) => <span key={i} className="iskelet-alan" style={{ height: 18, width: 180 + (i % 2) * 40, marginTop: 8 }} />)}
      <span className="gorsel-gizli">Yükleniyor…</span>
    </div>
  );
}
function RevizyonIskeleti() {
  return (
    <div className="iskelet-govde" role="status" aria-live="polite" aria-label="Yükleniyor">
      <span className="iskelet-alan" style={{ height: 14, width: "70%" }} />
      <div className="iskelet-satirlar">{Array.from({ length: 13 }, (_, i) => <span key={i} className="iskelet-alan" style={{ opacity: i === 0 ? 0.6 : 1 }} />)}</div>
      <span className="gorsel-gizli">Yükleniyor…</span>
    </div>
  );
}
