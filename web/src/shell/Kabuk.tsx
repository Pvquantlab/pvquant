import { tazelikDurumu } from "../lib/durum";
import { seritKalemi, sinifEki, sinifIsareti, type SinifBilgi } from "../lib/santralSinifi";   // YH-013
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { SOZLUK } from "../lib/sozluk";
import { ALARM_KURALI } from "../lib/alarmSozluk";
import { api, bayatDinle, bayatSayisi, bellekten, cikis, isit, ISITMA_GECIKME_MS, surumDinle, tahminDinle, yeniSurumVar, type AlarmSatiri, rolum } from "../api/client";   // v2.673: bellekten.servisModu + tahminDinle   // 16.11: isit — yan menüde ısıtma; 18.11: gecikmeli; bayat-önce çipi
import { IZLEYICI_IPUCU } from "../lib/rol";   // Paket 1b
import { GRUPLAR, NAV_KAPALI_ANAHTAR, kapaliGruplariOku } from "./gruplar";   // v2.608 (F5-A): bileşen dosyasından ayrı (fast refresh kuralı)
import { IkiAdimBolumu } from "../features/sayfalar/Kurulus";   // 26.10 Faz 6: 2FA kurulum kapısı
import type { SantralOzeti, Kullanici } from "../api/types";
import { useDamga } from "./useDamga";
import { sayiTr } from "../features/sayfalar/parcalar";
import { gucOlcekli } from "../lib/bicim";
import { Meta } from "../lib/Meta";
import { modEtiketi } from "../lib/modEtiketi";   // v2.673: kalibrasyon uygunluğu ≠ servis edilen mod
import { Secici } from "../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)

/* v2.290 — "Çift Yüz": her sayfanın varsayılan yüzü. Operasyon sayfaları (portföy,
   santral, veri, tahmin) koyu terminal; kanıt sayfaları (kalibrasyon, doğruluk,
   aylık, raporlar, hakkında) açık rapor dili. Yalnız "otomatik" tema kipinde
   devrededir; kullanıcı Açık/Koyu seçtiyse seçimi her sayfada geçerlidir. */
export const SAYFALAR = [
  { id: "genel", ad: "Genel bakış", yuz: "acik" },        // v2.608 (Faz 5 F5-B): varsayılan açılış — dört iş sorusu
  // Faz 3 tur 2 P7 (04.12.2026): «Portföy» (kiracı geneli, Portfoy.tsx) kaldırıldı — kimlik `portfoyler` korunur, görünen ad «Portföy» (03 §2.2 K-2); KGÜP hazırlık kartı Genel bakış'a taşındı
  { id: "portfoyler", ad: "Portföy", yuz: "acik" },   // v2.595 (Faz 3 F3-H): toplayıcı/DSG portföyleri; v2.608 (F5-A) «DSG ve portföyler»; P7 «Portföy»
  { id: "santralim", ad: "Santralim", yuz: "koyu" },
  { id: "veri", ad: "Veri yükleme", yuz: "koyu" },
  { id: "kalibrasyon", ad: "Kalibrasyon", yuz: "acik" },
  { id: "tahminler", ad: "Tahminler", yuz: "koyu" },
  { id: "kgup", ad: "KGÜP", yuz: "acik" },           // v2.608 (Faz 5 F5-A): üretim programı kartları Tahminler'den kendi sayfasına
  { id: "dogruluk", ad: "Doğruluk", yuz: "acik" },
  { id: "takvim", ad: "Takvim", yuz: "acik" },        // v2.518 (P3a)
  { id: "olaylar", ad: "Olay kaydı", yuz: "acik" },   // v2.521 (P1a)
  { id: "mutabakat", ad: "Mutabakat", yuz: "acik" },   // v2.522 (P2b-1)
  { id: "finans", ad: "Finansal etki", yuz: "acik" },   // v2.584 (Faz 2 F2-F)
  { id: "sayac", ad: "Sayaç", yuz: "acik" },   // v2.523 (P4a)
  { id: "aylik", ad: "Aylık beklenti", yuz: "acik" },
  { id: "raporlar", ad: "Raporlar", yuz: "acik" },
  { id: "paylasim", ad: "Paylaşım", yuz: "acik" },   // v2.608 (Faz 5 F5-A): kuruluşlar arası paylaşım Ayarlar'dan kendi sayfasına
  { id: "kurulus", ad: "Ayarlar", yuz: "acik" },        // 26.10 Faz 6: yönetim kartları Portföy'den buraya (ad kullanıcı kararı: «Ayarlar»; kimlik kurulus kalır)
  { id: "hakkinda", ad: "Hakkında", yuz: "acik" },      // v2.270
] as const;
export type SayfaId = (typeof SAYFALAR)[number]["id"];

/* v2.196 — D "Rapor Odasi": 1.5px cizgi SVG ikonlar (emoji yasak). */
const IKON_ORTAK = { width: 15, height: 15, viewBox: "0 0 20 20", fill: "none",
  stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const, "aria-hidden": true as const };
const IKONLAR: Record<SayfaId, ReactNode> = {
  genel: <svg {...IKON_ORTAK}><rect x="3" y="3" width="6" height="6" rx="1.5"/><rect x="11" y="3" width="6" height="6" rx="1.5"/><rect x="3" y="11" width="6" height="6" rx="1.5"/><rect x="11" y="11" width="6" height="6" rx="1.5"/></svg>,   // v2.608 (F5-B): dört kart
  santralim: <svg {...IKON_ORTAK}><rect x="3" y="3" width="6" height="6" rx="1"/><rect x="11" y="3" width="6" height="6" rx="1"/><rect x="3" y="11" width="6" height="6" rx="1"/><rect x="11" y="11" width="6" height="6" rx="1"/></svg>,
  veri: <svg {...IKON_ORTAK}><path d="M10 3v9M6.5 8.5 10 12l3.5-3.5"/><path d="M4 14v2.5h12V14"/></svg>,
  kalibrasyon: <svg {...IKON_ORTAK}><circle cx="10" cy="10" r="6.5"/><path d="M10 6.5V10l2.5 1.5"/></svg>,
  tahminler: <svg {...IKON_ORTAK}><path d="M3 15l4-5 3 3 4-6 3 4"/></svg>,
  kgup: <svg {...IKON_ORTAK}><path d="M5 3h7l3 3v11H5z"/><path d="M12 3v3h3"/><path d="M7.5 9.5h5M7.5 12.5h5"/></svg>,   // v2.608 (F5-A): program dosyası
  paylasim: <svg {...IKON_ORTAK}><circle cx="5" cy="10" r="2"/><circle cx="15" cy="5" r="2"/><circle cx="15" cy="15" r="2"/><path d="M6.8 9l6.4-3M6.8 11l6.4 3"/></svg>,   // v2.608 (F5-A): paylaşım
  dogruluk: <svg {...IKON_ORTAK}><path d="M4 3h12v14H4z"/><path d="M7.5 10l1.8 1.8 3.2-3.6"/></svg>,
  takvim: <svg {...IKON_ORTAK}><rect x="3" y="4" width="14" height="13" rx="1.5"/><path d="M3 8h14M7 4V2.5M13 4V2.5"/><path d="M7.5 12.5l1.8 1.8 3.2-3.6"/></svg>,   // v2.518 (P3a)
  olaylar: <svg {...IKON_ORTAK}><path d="M6 3.5h8l2 2v11H4v-11z"/><path d="M7 8h6M7 11h6M7 14h3"/></svg>,   // v2.521 (P1a)
  mutabakat: <svg {...IKON_ORTAK}><path d="M3.5 6h13M3.5 14h13"/><path d="M6 3.5l-2.5 2.5L6 8.5M14 11.5l2.5 2.5-2.5 2.5"/></svg>,   // v2.522 (P2b-1): iki yönlü kıyas
  portfoyler: <svg {...IKON_ORTAK}><circle cx="5.5" cy="6" r="2"/><circle cx="14.5" cy="6" r="2"/><circle cx="10" cy="14" r="2"/><path d="M7.2 7.2l1.6 4.6M12.8 7.2l-1.6 4.6M7.5 6h5"/></svg>,   // v2.595 (Faz 3 F3-H): üç düğüm, bağlı grup
  finans: <svg {...IKON_ORTAK}><rect x="3" y="5.5" width="14" height="9" rx="1.5"/><circle cx="10" cy="10" r="2.2"/><path d="M5.5 8.5v3M14.5 8.5v3"/></svg>,   // v2.584 (Faz 2 F2-F): banknot
  sayac: <svg {...IKON_ORTAK}><path d="M3.5 14.5a6.5 6.5 0 1 1 13 0"/><path d="M10 14.5l3.2-4.8"/><path d="M3.5 14.5h13"/></svg>,   // v2.523 (P4a): sayaç kadranı
  aylik: <svg {...IKON_ORTAK}><rect x="3" y="4" width="14" height="13" rx="1.5"/><path d="M3 8h14M7 4V2.5M13 4V2.5"/></svg>,
  raporlar: <svg {...IKON_ORTAK}><path d="M5 2.5h7L16 6v11.5H5z"/><path d="M12 2.5V6h4"/></svg>,
  kurulus: <svg {...IKON_ORTAK}><path d="M3 17V8l7-4 7 4v9"/><path d="M7 17v-6h6v6"/><path d="M10 4v3"/></svg>,   // 26.10 Faz 6
  hakkinda: <svg {...IKON_ORTAK}><circle cx="10" cy="10" r="7"/><path d="M10 9v5M10 6.5v.5"/></svg>,
};

/** Marka isareti: 1.5px stroke gunes (Vitrin'dekiyle ayni dil). */
export function GunesLogo() {   // v2.341: Giris de kullanır — tek marka işareti
  return (
    <svg width="22" height="22" viewBox="0 0 20 20" aria-hidden="true">
      <circle cx="10" cy="10" r="3.4" fill="none" stroke="var(--marka)" strokeWidth="1.5" />
      <g stroke="var(--marka)" strokeWidth="1.5" strokeLinecap="round">
        {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => {
          const k = (a * Math.PI) / 180;
          return <line key={a}
            x1={10 + 5.8 * Math.cos(k)} y1={10 + 5.8 * Math.sin(k)}
            x2={10 + 7.8 * Math.cos(k)} y2={10 + 7.8 * Math.sin(k)} />;
        })}
      </g>
    </svg>
  );
}

export function Kabuk({ sayfa, tiklanan, setSayfa, santral, plantId, onCikis, children, santraller, onSantral, santralYenile }:
  { sayfa: SayfaId; /** 24.10: tıklanan sayfa — vurgu geçişi beklemez (yoksa sayfa) */ tiklanan?: SayfaId; setSayfa: (s: SayfaId) => void; santral: string;
    plantId?: string; onCikis?: () => void; children: ReactNode;
    /** v2.263: gerçek santral seçici — liste ve seçim geri çağrısı (yoksa tek santral). */
    santraller?: { id: string; name: string; /** UI01: portföy kurulu güç toplamı için (/v1/plants zaten taşır) */ capacity_kwp?: number; /** YH-013 */ sinif?: SinifBilgi | null }[]; onSantral?: (id: string) => void;
    /** v2.302: yeni santral eklenince liste tazelensin */ santralYenile?: () => void }) {
  // v2.290: tema kipi — Açık/Koyu kalıcı seçimdir. 17.11: "oto" (varsayılan) artık SİSTEM tercihini izler (prefers-color-scheme);
  // eskiden sayfanın yüzünü izliyordu ve Genel bakış → Portföy geçişi temayı açıktan koyuya çeviriyordu (kullanıcı bulgusu).
  // SAYFALAR[].yuz alanı tema seçmez (nav pinleri için duruyor).
  const [temaKipi, setTemaKipi] = useState<"oto" | "acik" | "koyu">(() => {
    try { const k = localStorage.getItem("pvq_tema"); return k === "acik" || k === "koyu" ? k : "oto"; }
    catch { return "oto"; }
  });
  const [sistemKoyu, setSistemKoyu] = useState<boolean>(() => {
    try { return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-color-scheme: dark)").matches; } catch { return false; }
  });
  useEffect(() => {   // sistem teması değişirse (gün/gece) Oto kipi onu izler; sayfa geçişi etkilemez
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const din = (e: MediaQueryListEvent) => setSistemKoyu(e.matches);
    mq.addEventListener?.("change", din);
    return () => mq.removeEventListener?.("change", din);
  }, []);
  // v2.340 (#8): sekme başlığı sayfayı ve santralı yansıtsın — panel sekmeleri
  // arasında gezerken hepsi aynı başlığı taşıyordu, açık sekmeler ayırt edilemiyordu.
  useEffect(() => {
    const ad = SAYFALAR.find((s) => s.id === sayfa)?.ad ?? "Panel";
    document.title = `${ad} — ${santral} | PVQuant`;
    // temizleme şart: çıkışta Kabuk sökülür ama başlık kalırdı — giriş/vitrin
    // ekranındaki ziyaretçi sekmede santral adını görmeye devam ederdi.
    return () => { document.title = "PVQuant — Güneş santralleri için üretim tahmini ve doğruluk karnesi"; };
  }, [sayfa, santral]);
  const koyu = temaKipi === "koyu" || (temaKipi === "oto" && sistemKoyu);
  const kipSec = (k: "oto" | "acik" | "koyu") => {
    setTemaKipi(k);
    try { if (k === "oto") localStorage.removeItem("pvq_tema"); else localStorage.setItem("pvq_tema", k); } catch { /* gizli pencere */ }
  };
  // v2.196: yan-ozet kutulari — kurulu guc gercek veriden; gelene dek "—"
  // v2.237: ayni ozet istegi telemetri seridini de besler (yeni cagri yok)
  const [ozet, setOzet] = useState<SantralOzeti | null>(null);
  const kwp = ozet?.kapasite_kwp ?? null;
  // UI01 (24.12.2026): sol özet kutusu PORTFÖY bağlamıdır — santral sayısının yanında seçili santralin gücü duruyordu (iki farklı kapsam yan yana).
  // Toplam, santral listesindeki kurulu güçlerin toplamıdır; listede gücü olmayan kayıt varsa toplam yazılmaz (tire), liste hiç verilmediyse tek santralin gücü.
  const portfoyKwp = santraller === undefined ? kwp : santraller.length > 0 && santraller.every((x) => typeof x.capacity_kwp === "number") ? santraller.reduce((t, x) => t + (x.capacity_kwp ?? 0), 0) : null;
  const portfoyGuc = portfoyKwp === null ? null : gucOlcekli(portfoyKwp);
  // v2.238: ozet.son_kosu API'de yok (uyarlayici sabit null basiyor) —
  // "henuz kosu yok" her zaman yaniyordu, OYSA kosular vardi. Gercek kaynak
  // forecast_runs kapisi: undefined=yuklenmedi (segment gizli), null=liste
  // gercekten bos, string=son kosunun zamani. Ag hatasi "kosu yok" DEGILDIR.
  const [sonKosu, setSonKosu] = useState<string | null | undefined>(undefined);
  // v2.240: zil — undefined=yuklenmedi, null=istek dustu (hata != alarm yok),
  // dizi=gercek liste. Rozet: son 7 gunde alarm varsa.
  const [alarmlar, setAlarmlar] = useState<AlarmSatiri[] | null | undefined>(undefined);
  const [zilAcik, setZilAcik] = useState(false);
  // v2.265: otomatik tazeleme — damga değişince özet/koşu/alarm yeniden çekilir; kullanıcı listesi zil açılınca
  const { surum, sonYoklama } = useDamga(plantId);
  const [bayat, setBayat] = useState(bayatSayisi());   // 18.11 bayat-önce: sunucu son bilineni verdi, tazesi yolda → «güncelleniyor»
  useEffect(() => bayatDinle(() => setBayat(bayatSayisi())), []);
  const [yeniSurum, setYeniSurum] = useState(yeniSurumVar());   // 19.11 Bulgu 7: api sürümü değişti → sonraki sayfa geçişinde yeniden yüklenir
  useEffect(() => surumDinle(() => setYeniSurum(true)), []);
  // v2.673: servis edilen mod — yalnız bu santralın bellekteki tahmin yanıtından; sayfa tahmin yüklemediyse undefined (şeritte iddia yok)
  const [servis, setServis] = useState(() => (plantId ? bellekten.servisModu(plantId) : undefined));
  useEffect(() => { const oku = () => setServis(plantId ? bellekten.servisModu(plantId) : undefined); oku(); return tahminDinle(oku); }, [plantId]);
  // 18.11 gezinme (Parti C #10): ısıtma fare öğede ISITMA_GECIKME_MS durunca; ayrılınca/tıklanınca zamanlayıcı iptal (tıklamada sayfa kendi çeker)
  const isitZaman = useRef<number | null>(null);
  const isitIptal = () => { if (isitZaman.current != null) { window.clearTimeout(isitZaman.current); isitZaman.current = null; } };
  const isitPlanla = (id: SayfaId) => { isitIptal(); isitZaman.current = window.setTimeout(() => { isitZaman.current = null; isit(id, plantId); }, ISITMA_GECIKME_MS); };
  useEffect(() => isitIptal, []);
  const [kullanicilar, setKullanicilar] = useState<Kullanici[] | null>(null);
  const yazabilir = rolum() === "admin" || rolum() === "editor";
  // v2.216: sayfa-atlama paleti (⌘K) — SaaS kromunun tek "canli" parcasi;
  // arkasinda gercek islev olmayan krom (zil, ayarlar) bilerek yok.
  const [paletAcik, setPaletAcik] = useState(false);
  // v2.236: mobil cekmece — ≤900px'te kenar menu hamburger'la acilir
  const [menuAcik, setMenuAcik] = useState(false);
  // v2.608 (F5-A): kapalı gruplar — kullanıcı seçimi kalıcı; aktif sayfanın grubu kapatılsa da görünür kalır
  const [kapaliGruplar, setKapaliGruplar] = useState<string[]>(kapaliGruplariOku);
  const grupDegistir = (id: string) => setKapaliGruplar((k) => (k.includes(id) ? k.filter((x) => x !== id) : [...k, id]));
  useEffect(() => { try { localStorage.setItem(NAV_KAPALI_ANAHTAR, JSON.stringify(kapaliGruplar)); } catch { /* gizli pencere */ } }, [kapaliGruplar]);   // kalıcılık yan etkisi güncelleyicide değil
  // 16.11: sayfa değişince o sayfanın grubu açılır (palet/kırıntı ile kapalı gruba gidilebilir); sonrasında kullanıcı etkin grubu da katlayabilir —
  // önceki «etkin grup zorla açık» kuralı oku işlevsiz bırakıyordu (kullanıcı bulgusu)
  useEffect(() => { const g = GRUPLAR.find((x) => x.sayfalar.includes(sayfa)); if (g) setKapaliGruplar((k) => (k.includes(g.id) ? k.filter((x) => x !== g.id) : k)); }, [sayfa]);
  // v2.302: yeni santral formu — "Yakında" çipi gerçek oldu (yazma yetkisi: admin+editör)
  const [santralFormu, setSantralFormu] = useState(false);
  const [sorgu, setSorgu] = useState("");
  const [secili, setSecili] = useState(0);
  // v2.320: tema degisimi ATOMIK — sinif ~120ms tum transition'lari susturur ki
  // dugme/cip gibi .12s yumusatmali ogeler de zeminle AYNI karede donsun.
  useEffect(() => {
    const kok = document.documentElement;
    kok.classList.add("tema-gecisi");
    kok.dataset.tema = koyu ? "koyu" : "acik";
    const id = window.setTimeout(() => kok.classList.remove("tema-gecisi"), 120);
    return () => window.clearTimeout(id);
  }, [koyu]);
  // v2.300: kayan oturum — panel açıkken jeton 30 dk'da bir sessizce tazelenir (gece yarısı girişe düşme biter);
  // tarayıcı kapalıyken 12 saatlik ömür değişmez. Pasifleştirilen kullanıcının tazelemesi 401 ile girişe düşer.
  // v2.355: aynı yanıt hesap kutusunu da doldurur — firma adı KODA GÖMÜLÜ DEĞİL,
  // sunucudan gelir (gömülü "Meridyen Enerji" her müşterinin panelinde görünüyordu).
  const [hesap, setHesap] = useState<{ firma: string; rol: string } | null>(null);
  const [ikiAdimKurulmali, setIkiAdimKurulmali] = useState(false);   // 26.10 Faz 6 (O7): müşteri politikası → kurulum kapısı
  useEffect(() => {
    const tazele = () => api.oturumYenile().then((h) => {
      if (h) { setHesap({ firma: h.firma, rol: h.role }); setIkiAdimKurulmali(!!h.iki_adim_kurulmali); }
    });
    tazele();
    const z = setInterval(tazele, 30 * 60 * 1000);
    return () => clearInterval(z);
  }, []);
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault(); setPaletAcik((a) => !a); setSorgu(""); setSecili(0);
      } else if (e.key === "Escape") {
        setPaletAcik(false); setMenuAcik(false); setZilAcik(false);
      }
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, []);
  // TR katlama: "dog" da "Doğruluk"u bulsun (ğ→g, ı→i, ş→s, ç→c, ö→o, ü→u)
  const katla = (m: string) => m.toLocaleLowerCase("tr")
    .replace(/ğ/g, "g").replace(/ı/g, "i").replace(/ş/g, "s")
    .replace(/ç/g, "c").replace(/ö/g, "o").replace(/ü/g, "u");
  const bulunan = useMemo(() => {
    const q = katla(sorgu.trim());
    const grupAdi = (id: SayfaId) => GRUPLAR.find((g) => g.sayfalar.includes(id))?.ad ?? "";
    return q ? SAYFALAR.filter((s) => katla(s.ad).includes(q) || katla(grupAdi(s.id)).includes(q)) : [...SAYFALAR];   // v2.608 (F5-A): grup adıyla da arama
  }, [sorgu]);
  const paletSec = (id: SayfaId) => { setSayfa(id); setPaletAcik(false); };
  const mac = typeof navigator !== "undefined" && /Mac/.test(navigator.platform);
  useEffect(() => {
    if (plantId) {
      api.ozet(plantId).then(setOzet).catch(() => {});
      api.kosular(plantId)
        .then((k) => setSonKosu(k[0]?.run_at ?? null))
        .catch(() => {});
      api.alarmlar(plantId).then(setAlarmlar).catch(() => setAlarmlar(null));
    }
  }, [plantId, surum]);   // v2.265: surum → damga değişti
  // YH-033: ekip listesi yalnız atama yapabilen rollerce istenir (sunucu izleyiciye 403 döner; liste kişisel veri taşır)
  useEffect(() => { if (zilAcik && yazabilir && kullanicilar === null) api.kullanicilar().then(setKullanicilar).catch(() => {}); }, [zilAcik, yazabilir, kullanicilar]);
  const alarmYenile = () => { if (plantId) api.alarmlar(plantId).then(setAlarmlar).catch(() => {}); };
  useEffect(() => {
    document.body.style.overflow = menuAcik ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [menuAcik]);
  const bugun = new Date().toLocaleDateString("tr-TR",
    { day: "numeric", month: "short", year: "numeric", weekday: "short" });

  return (
    <div className="kabuk">
      <div className={`yan-ort${menuAcik ? " is-acik" : ""}`}
           onClick={() => setMenuAcik(false)} aria-hidden="true" />
      <nav className={`yan${menuAcik ? " is-acik" : ""}`}>
        <div className="logo"><GunesLogo />PVQuant</div>
        <div className="yan-etiket">Santral</div>
        {/* v2.263: seçici artık gerçek — liste /v1/plants'ten, seçim App'e döner */}
        <Secici className="yan-secim" value={plantId ?? ""} aria-label="Santral seç"
                onChange={(e) => onSantral?.(e.target.value)}>
          {(santraller && santraller.length ? santraller : [{ id: plantId ?? "", name: santral }] as NonNullable<typeof santraller>).map((s) => (
            <option key={s.id} value={s.id}>{s.name}{sinifEki(s.sinif)}</option>))}   {/* YH-013: adın yanında kısa sınıf eki (sunucu rozetinden) */}
        </Secici>
        {/* v2.302: "Yakında" çipi gerçek oldu — form yazma yetkisine açık */}
        {yazabilir ? (
          <button className="yan-yeni" onClick={() => { setSantralFormu(true); setMenuAcik(false); }}>
            + Yeni santral bağla
          </button>
        ) : (
          <button className="yan-yeni" disabled title="Yalnız yönetici ve editör">
            + Yeni santral bağla
          </button>
        )}
        <div className="yan-ozet">
          {/* v2.353: Math.max(1, …) tabanı kaldırıldı — sıfır santralde "1"
              yazıyordu (canlı kurulumda yakalandı). Sayaç gerçeği söyler. */}
          <div><div className="et">Portföy</div><div className="dg">{sayiTr(santraller?.length ?? 0)} <small>santral</small></div></div>
          <div><div className="et">Kurulu güç</div>
            <div className="dg">{portfoyGuc === null ? "—" : <>{portfoyGuc[0]} <small>{portfoyGuc[1]}</small></>}</div></div>
        </div>
        {/* v2.608 (Faz 5 F5-A): iş akışı grupları — başlık düğmesi açar/kapar; etkin grup başlığı mürekkep renginde (16.11: katlanabilir, sayfa değişince açılır) */}
        {GRUPLAR.map((g) => {
          const aktif = g.sayfalar.includes(tiklanan ?? sayfa);
          const acik = !kapaliGruplar.includes(g.id);
          return (
            <div key={g.id} className={`yan-grup${aktif ? " is-aktif" : ""}`}>
              <button type="button" className="yan-etiket yan-grup-bas" aria-expanded={acik} aria-controls={`yan-grup-${g.id}`}
                onClick={() => grupDegistir(g.id)}>
                <span>{g.ad}</span>
                <svg width="12" height="12" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
                  style={{ transform: acik ? "rotate(90deg)" : "none" }}><path d="M7 4l6 6-6 6" /></svg>
              </button>
              <div id={`yan-grup-${g.id}`} hidden={!acik}>   {/* her zaman çizilir: aria-controls hedefi var, düğmeler sökülüp takılmaz */}
                {g.sayfalar.map((id) => { const s = SAYFALAR.find((x) => x.id === id)!; return (
                  <button key={s.id} className="nav-btn"
                    onClick={() => { isitIptal(); setSayfa(s.id); setMenuAcik(false); }}
                    onMouseEnter={() => isitPlanla(s.id)} onMouseLeave={isitIptal} onFocus={() => isit(s.id, plantId)}   /* 16.11 gezinme hızı: niyet anında ana veri ısıtılır; 18.11: fare için 90 ms bekleme */
                    aria-current={(tiklanan ?? sayfa) === s.id ? "page" : undefined}>
                    {IKONLAR[s.id]}{s.ad}
                  </button>); })}
              </div>
            </div>);
        })}
        <div className="yan-alt">
          <div className="hesap">
            {/* v2.355: gerçek müşteri — yüklenene dek sessiz tire, asla başka firmanın adı değil */}
            <div className="avatar" aria-hidden="true">
              {(hesap?.firma ?? "").split(/\s+/).slice(0, 2).map((k) => k[0] ?? "").join("").toUpperCase() || "·"}
            </div>
            <div style={{ minWidth: 0 }}>
              <div className="t-ikincil hesap-ad">{hesap?.firma ?? "—"}</div>
              <div className="t-ikincil hesap-rol">
                {hesap ? ({ admin: "Yönetici", editor: "Editör", viewer: "İzleyici" }[hesap.rol] ?? hesap.rol) : "—"}
              </div>
            </div>
          </div>
          {onCikis && (
            <button className="t-ikincil hesap-cikis" onClick={onCikis}>
              Çıkış yap
            </button>
          )}
        </div>
      </nav>
      <main>
        <TemsilSeridi />
        <header className="ust">
          <button className="menu-dugme" aria-label="Menüyü aç"
            aria-expanded={menuAcik} onClick={() => setMenuAcik(true)}>
            <svg width="17" height="17" viewBox="0 0 20 20" fill="none"
              stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"
              aria-hidden="true">
              <path d="M3 5.5h14M3 10h14M3 14.5h14" />
            </svg>
          </button>
          <div className="t-ikincil ust-yol">
            Panel<span className="ust-yol-ayrac" aria-hidden="true">/</span><b>{santral}</b>
            <span className="mono ust-tarih">{bugun}</span>
          </div>
          <div className="ust-arac">
            <button className="arama"
              onClick={() => { setPaletAcik(true); setSorgu(""); setSecili(0); }}>
              <svg {...IKON_ORTAK}><circle cx="9" cy="9" r="5.5"/><path d="m13.2 13.2 3.3 3.3"/></svg>
              Sayfa ara<kbd>{mac ? "⌘K" : "Ctrl K"}</kbd>
            </button>
            <button className="ikon-dugme" aria-label={`Alarmlar${
                Array.isArray(alarmlar) && alarmlar.length
                  ? `, son kayıt ${alarmlar.length >= 20 ? "20+" : alarmlar.length}` : ""}`}
              aria-expanded={zilAcik}
              onClick={() => setZilAcik((a) => !a)}>
              <svg width="16" height="16" viewBox="0 0 20 20" fill="none"
                stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"
                strokeLinejoin="round" aria-hidden="true">
                <path d="M10 3a4.5 4.5 0 0 0-4.5 4.5c0 4-1.7 5.3-1.7 5.3h12.4s-1.7-1.3-1.7-5.3A4.5 4.5 0 0 0 10 3Z"/>
                <path d="M8.6 15.8a1.6 1.6 0 0 0 2.8 0"/>
              </svg>
              {Array.isArray(alarmlar) && alarmlar.some((x) =>
                !x.okundu && Date.now() - new Date(x.zaman).getTime() < 7 * 86400000) && (
                <i className="nokta-badge" aria-hidden="true" />
              )}
            </button>
            <div className="seg" role="group" aria-label="Tema">
              <button aria-pressed={temaKipi === "oto"} onClick={() => kipSec("oto")}
                      title="Sistem tercihini izler (cihazınızın açık/koyu ayarı); sayfa geçişi temayı değiştirmez">Oto</button>
              <button aria-pressed={temaKipi === "acik"} onClick={() => kipSec("acik")}>Açık</button>
              <button aria-pressed={temaKipi === "koyu"} onClick={() => kipSec("koyu")}>Koyu</button>
            </div>
          </div>
          {zilAcik && (
            <>
              <div className="zil-ort" onClick={() => setZilAcik(false)}
                   aria-hidden="true" />
              <div className="zil-panel" role="dialog" aria-label="Alarmlar">
                <div className="zil-bas">Alarmlar</div>
                <div className="zil-govde">
                {alarmlar === undefined || alarmlar === null ? (
                  <p className="zil-bos">{alarmlar === null
                    ? "Alarm listesi alınamadı; bağlantıyı kontrol edin."
                    : "Yükleniyor…"}</p>
                ) : alarmlar.length === 0 ? (
                  <p className="zil-bos">Alarm yok. Kurallar her gece tarar (veri kesintisi ve
                    tahmin doğruluğu düşüşü); ek kurallar Santralim › Santral ayarları'ndan açılır.</p>
                ) : (
                  alarmlar.map((x) => (
                    <div key={x.id} className="zil-satir">
                      <div className="zil-ust">
                        <b>{ALARM_KURALI[x.kural] ?? "Alarm"}</b>
                        <span className="mono">{(() => {
                          const d = new Date(x.zaman);
                          return isNaN(+d) ? "—" : d.toLocaleDateString("tr-TR",
                            { day: "numeric", month: "short" }) + " " +
                            d.toLocaleTimeString("tr-TR",
                            { hour: "2-digit", minute: "2-digit" });
                        })()}</span>
                      </div>
                      <p>{x.mesaj}</p>
                      {/* v2.265: okundu / atama — nokta rozeti yalnız okunmamışlar için yanar */}
                      <div className="zil-eylem">
                        {x.okundu
                          ? <span className="mono">okundu{x.okuyan ? ` (${x.okuyan})` : ""}</span>
                          : <button className="dugme t-etiket" disabled={!yazabilir} title={yazabilir ? undefined : IZLEYICI_IPUCU}
                              onClick={() => plantId && api.alarmOkundu(plantId, x.id).then(alarmYenile).catch(() => {})}>Okundu</button>}   {/* Paket 1b: okundu işareti Editör / Yönetici işi; izleyicide pasif */}
                        {yazabilir && kullanicilar && kullanicilar.length > 0 && (
                          <Secici className="mono t-kod" value={x.atanan_id ?? ""} aria-label="Ata" 
                                  onChange={(e) => plantId && api.alarmAta(plantId, x.id, e.target.value || null).then(alarmYenile).catch(() => {})}>
                            <option value="">atanmadı</option>
                            {kullanicilar.map((u) => <option key={u.id} value={u.id}>{u.email}</option>)}
                          </Secici>)}
                        {!yazabilir && x.atanan && <span className="mono">→ {x.atanan}</span>}
                      </div>
                    </div>
                  ))
                )}
                </div>
              </div>
            </>
          )}
        </header>
        {/* v2.237 — TELEMETRI SERIDI (F mockup'inin durust hali): yalniz
            GERCEK veri konusur — tazeleme kadansi gibi dogru olmayan
            iddialar bilerek yok. Ozet gelmeden serit hic cizilmez. */}
        {ozet && (() => {
          const sg = ozet.saglik;
          const tazelik = tazelikDurumu(sg);   // T4.3 (F-03): ışık ve metin aynı kuraldan (gecikmiş saatlik ölçümde yeşil ışık kalmaz)
          const trKosu = (x: string) => {
            const d = new Date(x);
            return isNaN(+d) ? x : d.toLocaleDateString("tr-TR",
              { day: "numeric", month: "short" }) + " " +
              d.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
          };
          return (
            <div className="telemetri">
              <span>
                <i className={"nokta-isik " + tazelik.sinif} aria-hidden="true" />
                {/* 23.10 yedinci tur: «son yükleme» → «son veri» (alan = son ÖLÇÜM zaman damgası); tarih ve
                    gecikme uyarısı ayrı dilimler, orta nokta yok */}
                {sg.son_scada === null
                  ? "Ölçüm verisi henüz yüklenmedi"   /* YH-003: ölçüm yokken kaynak adı yazılmaz */
                  : <Meta items={[
                      <span key="son-veri"><span className="meta-et">{SOZLUK.sonVeri}</span>{sg.son_scada}</span>,
                      // T4.2/T4.3: günlük kesinti, saatlik tazelik ve bilgi eksikliği tek kuraldan (lib/durum tazelikDurumu); metin rengi tekrarlar
                      // YH-011: «bugün ölçüm yok» nötrdür — uyarı rengi almaz (ışık gri); «güncel» gibi düz metin
                      tazelik.kod === "guncel" || tazelik.kod === "bugun_yok" ? tazelik.metin : <span key="tazelik" className="meta-uyari">{tazelik.metin}</span>,
                    ]} />}
              </span>
              {/* Faz 1 G1 (Ü-2): kamu referans / sanal test kaydı her sayfada rozetle söylenir — müşteri santrali izlenimi vermesin */}
              {/* YH-013: üç durum — sanal test, kamu referans, sınıf girilmedi; metin ve açıklama sunucu sözlüğünden (lib/santralSinifi) */}
              {sinifIsareti(ozet.sinif) && (
                <span className="meta-uyari" title={sinifIsareti(ozet.sinif)!.aciklama} aria-label={`Santral sınıfı: ${sinifIsareti(ozet.sinif)!.aciklama}`}>
                  {seritKalemi(ozet.sinif)}
                </span>
              )}
              {sonKosu !== undefined && (
                <span>{sonKosu
                  ? `${SOZLUK.sonTahmin} ${trKosu(sonKosu)}` : "henüz tahmin yok"}</span>
              )}
              <span className="tele-sag">
                {/* v2.265: 'tazelenir' iddiası ancak damga yoklaması gerçekten çalışıyorsa yazılır */}
                {/* UI01 (24.12.2026): şerit tek sakin satır — solda veri tazeliği, sağda son kontrol. Kalibrasyon kalemleri (uygunluk, tarih, dönem sapması)
                    silinmedi: tek «kalibrasyon <tarih>» kaleminde toplandı, öbür ikisi o kalemin ipucunda; aynı bilgi Santralim sayfasının model özetinde görünür yazılıdır. */}
                <Meta items={[
                  (() => { const ayrinti = [...modEtiketi(ozet.mod, servis, plantId, Date.now()),   // v2.673: «model Hibrit, Mod C» (kalibrasyon modu) servis modu gibi sunulmaz
                    ozet.sapma_pct !== null && `kalibrasyon dönemi sapması %${sayiTr(ozet.sapma_pct, 2)}`].filter(Boolean).join(" · ");   // K2 (§70 F2): «yıllık» değil, örneklem içi
                    return ozet.son_kalibrasyon ? <span key="kal" className="tele-ikincil" title={ayrinti || undefined}>kalibrasyon {ozet.son_kalibrasyon}</span> : ayrinti ? <span key="kal" className="tele-ikincil">{ayrinti}</span> : null; })(),
                  sonYoklama && `${SOZLUK.sonKontrol} ${sonYoklama.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}`,
                  bayat > 0 && "güncelleniyor",
                  yeniSurum && "yeni sürüm yayında; sonraki sayfa geçişinde yenilenir",
                ]} />
              </span>
            </div>
          );
        })()}
        <div className="icerik">{ikiAdimKurulmali ? <IkiAdimKapisi onTamam={() => setIkiAdimKurulmali(false)} /> : children}</div>
      </main>
      {/* v2.308: form üst şeridin İÇİNDE çiziliyordu — kendi karartma katmanının
          altında kalıp ekranın 224px yukarısına taşıyordu; her tıklama örtüye
          gidip diyaloğu kapatıyordu. Artık ⌘K paletiyle aynı seviyede. */}
      {santralFormu && (
        <YeniSantral kapat={() => setSantralFormu(false)}
                     eklendi={(id) => { setSantralFormu(false); santralYenile?.(); onSantral?.(id); }} />
      )}
      {paletAcik && (
        <div className="palet-ort" onClick={() => setPaletAcik(false)}>
          <div className="palet" role="dialog" aria-label="Sayfa arama"
               onClick={(e) => e.stopPropagation()}>
            <input className="palet-girdi" autoFocus
              placeholder="Sayfa ara… (Esc kapatır)"
              value={sorgu}
              onChange={(e) => { setSorgu(e.target.value); setSecili(0); }}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown") { e.preventDefault();
                  setSecili((i) => Math.min(i + 1, bulunan.length - 1)); }
                else if (e.key === "ArrowUp") { e.preventDefault();
                  setSecili((i) => Math.max(i - 1, 0)); }
                else if (e.key === "Enter" && bulunan[secili]) paletSec(bulunan[secili].id);
              }} />
            <div className="palet-liste">
              {bulunan.length === 0
                ? <div className="palet-bos">Eşleşen sayfa yok</div>
                : bulunan.map((s, i) => (
                  <button key={s.id} className="palet-satir"
                    aria-selected={i === secili}
                    onMouseEnter={() => setSecili(i)}
                    onClick={() => paletSec(s.id)}>
                    {IKONLAR[s.id]}{s.ad}
                    {(tiklanan ?? sayfa) === s.id && <span className="palet-not">şu an</span>}
                  </button>
                ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}


/** v2.302 — yeni santral formu: künyenin zorunlu çekirdeği (ad, konum, kurulu güç) + isteğe bağlı
 *  eğim/azimut/AC tavanı. Panel tipi müşteri diliyle (tek/çift yüzlü); ayrıntılar sonra Santralım'dan. */
function YeniSantral({ kapat, eklendi }: { kapat: () => void; eklendi: (id: string) => void }) {
  const [g, setG] = useState({ name: "", lat: "", lon: "", capacity_kwp: "", tilt: "", azimuth: "", ac_limit_kw: "", panel_tech: "", tz: "Europe/Istanbul" });   // 17.12 §52: panel tipi açık seçim (sessiz «bifacial» yok)
  const [hata, setHata] = useState<string | null>(null);
  const [mesgul, setMesgul] = useState(false);
  // 19.11 (canlı özellik testi, Bulgu 6): Escape = Vazgeç (⌘K paleti ve vitrin üst çubuğuyla tutarlı); gönderim sürerken kapanmaz
  useEffect(() => {
    const f = (e: KeyboardEvent) => { if (e.key === "Escape" && !mesgul) kapat(); };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [kapat, mesgul]);
  const al = (k: keyof typeof g) => (e: { target: { value: string } }) => setG({ ...g, [k]: e.target.value });
  const say = (v: string) => (v.trim() === "" ? null : Number(v.replace(",", ".")));
  const gonderF = async () => {
    setHata(null);
    if (!g.panel_tech) { setHata("Panel tipini seçin (tek yüzlü / çift yüzlü) — varsayılan atanmaz."); return; }
    setMesgul(true);
    try {
      const r = await api.santralEkle({
        name: g.name.trim(), lat: Number(g.lat.replace(",", ".")), lon: Number(g.lon.replace(",", ".")),
        capacity_kwp: Number(g.capacity_kwp.replace(",", ".")), tilt: say(g.tilt), azimuth: say(g.azimuth),
        ac_limit_kw: say(g.ac_limit_kw), panel_tech: g.panel_tech, tz: g.tz });
      eklendi(r.id);
    } catch (e) { setHata(String((e as Error).message ?? e)); } finally { setMesgul(false); }
  };
  const tamam = g.name.trim() && g.lat && g.lon && g.capacity_kwp;
  return (
    <div className="palet-ort" onClick={kapat}>
      {/* v2.308: kart örtünün ÇOCUĞU (⌘K emsali) — kardeş çizilince örtü
          formun üstüne boyanıyor ve her tıklama diyaloğu kapatıyordu. */}
      <div className="palet palet-genis" role="dialog" aria-label="Yeni santral bağla"
           onClick={(e) => e.stopPropagation()}>
        <div className="palet-govde" style={{ padding: "16px 18px" }}>
          <div className="form-baslik">Yeni santral bağla</div>
          <p className="soluk t-ikincil" style={{ margin: "0 0 12px" }}>
            Temel bilgiler yeterli; eğim, AC sınırı ve diğer ayarlar sonra Santralim sayfasından düzenlenir.
            Tahmin, SCADA verisi yüklenmeden fiziksel modelle başlar.</p>
          {hata && <p className="ayar-durum hata" style={{ margin: "0 0 8px" }}>{hata}</p>}
          <div className="ayar-kontrol" style={{ flexWrap: "wrap", gap: 10 }}>
            <label className="girdi-etiket">Santral adı
              <input className="girdi" style={{ width: 200 }} value={g.name} onChange={al("name")} placeholder="ör. Karapınar GES" /></label>
            <label className="girdi-etiket">Enlem
              <input className="girdi" style={{ width: 90 }} inputMode="decimal" value={g.lat} onChange={al("lat")} placeholder="37,87" /></label>
            <label className="girdi-etiket">Boylam
              <input className="girdi" style={{ width: 90 }} inputMode="decimal" value={g.lon} onChange={al("lon")} placeholder="32,49" /></label>
            <label className="girdi-etiket">Kurulu güç (kWp)
              <input className="girdi" style={{ width: 110 }} inputMode="decimal" value={g.capacity_kwp} onChange={al("capacity_kwp")} /></label>
            <label className="girdi-etiket">Panel tipi
              <Secici className="girdi" value={g.panel_tech} onChange={al("panel_tech")} required>
                <option value="">seçiniz (zorunlu)</option>
                <option value="bifacial">çift yüzlü</option>
                <option value="monofacial">tek yüzlü</option>
              </Secici></label>
            {/* v2.361: saat dilimi formda — Istanbul varsayımı Colorado test
                santralında güneşi 22:00'ye taşımıştı (24 Eyl canlı bulgusu). */}
            <label className="girdi-etiket">Saat dilimi
              <Secici className="girdi" value={g.tz} onChange={al("tz")}>
                <option value="Europe/Istanbul">Türkiye (Europe/Istanbul)</option>
                <option value="UTC">UTC</option>
                <option value="Europe/Berlin">Orta Avrupa (Berlin)</option>
                <option value="Europe/Athens">Doğu Avrupa (Atina)</option>
                <option value="Asia/Baku">Azerbaycan (Bakü)</option>
                <option value="Asia/Riyadh">Körfez (Riyad)</option>
                <option value="America/Denver">ABD Dağ (Denver)</option>
                <option value="Etc/GMT+7">Sabit UTC−7 (yaz saati yok)</option>
              </Secici></label>
            <label className="girdi-etiket">Eğim ° (isteğe bağlı)
              <input className="girdi" style={{ width: 90 }} inputMode="decimal" value={g.tilt} onChange={al("tilt")} /></label>
            <label className="girdi-etiket">Azimut ° (isteğe bağlı)
              <input className="girdi" style={{ width: 90 }} inputMode="decimal" value={g.azimuth} onChange={al("azimuth")} /></label>
            <label className="girdi-etiket">AC sınırı kW (isteğe bağlı)
              <input className="girdi" style={{ width: 110 }} inputMode="decimal" value={g.ac_limit_kw} onChange={al("ac_limit_kw")} /></label>
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 14, justifyContent: "flex-end" }}>
            <button className="dugme" onClick={kapat}>Vazgeç</button>
            <button className="dugme dugme-ana" disabled={!tamam || mesgul} onClick={gonderF}>
              {mesgul ? "Bağlanıyor…" : "Santralı bağla"}</button>
          </div>
        </div>
      </div>
    </div>
  );
}


/** 26.10 Faz 5 — platform sahibinin «müşteri gözüyle» görüntülemesi: yalnız localStorage `pvq_temsil` işareti varsa çizilir (platform
 *  sekmesi yazar), salt okunur ve 15 dk; «Kapat» jetonu ve işareti siler. Olağan müşteri oturumunda hiç render edilmez. */
function TemsilSeridi() {
  const [t, setT] = useState<{ kiraci: string; bitis: string } | null>(() => {
    try {
      const v = localStorage.getItem("pvq_temsil"); if (!v) return null;
      // 26.10 denetim-2: işaret var ama elimizdeki jeton temsil jetonu değilse (gerçek kullanıcı girişi) işaret bayattır — sil, şerit çizme
      const j = localStorage.getItem("pvq_token") ?? "";
      const g = JSON.parse(atob(j.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))) as { temsil?: string };
      if (!g.temsil) { localStorage.removeItem("pvq_temsil"); return null; }
      return JSON.parse(v) as { kiraci: string; bitis: string };
    } catch { localStorage.removeItem("pvq_temsil"); return null; }
  });
  const [kalan, setKalan] = useState(0);
  useEffect(() => {
    if (!t) return;
    const hesapla = () => setKalan(Math.max(0, Math.round((new Date(t.bitis).getTime() - Date.now()) / 60000)));
    hesapla(); const z = setInterval(hesapla, 30000); return () => clearInterval(z);
  }, [t]);
  if (!t) return null;
  const kapat = () => { cikis(); setT(null); window.location.href = "/"; };   // T4.4: görüntülemeyi kapatmak da çıkıştır — jeton ve işaretle birlikte seçim (pvq_plant / pvq_portfoy) ve bellek de gider
  return (
    <div className="temsil-serit" role="status">
      <b>Platform görüntülemesi</b><span className="temsil-serit__ayrac" aria-hidden="true">·</span>{t.kiraci}<span className="temsil-serit__ayrac" aria-hidden="true">·</span>salt okunur
      <span className="temsil-serit__ayrac" aria-hidden="true">·</span>{kalan > 0 ? `${kalan} dk kaldı` : "süre doldu"}
      <button type="button" className="temsil-serit__kapat" onClick={kapat}>Kapat</button>
    </div>
  );
}

/** 26.10 Faz 6 (O7) — kuruluş politikası «yöneticiler için 2FA zorunlu» açık ve bu yönetici 2FA'sız: panel yerine kurulum.
 *  Sunucu zaten yalnız kurulum uçlarına izin verir; burası dürüst açıklama + mevcut iki adım bölümü. Kurulunca içerik açılır. */
function IkiAdimKapisi({ onTamam }: { onTamam: () => void }) {
  const [kontrol, setKontrol] = useState(0);
  useEffect(() => { if (kontrol === 0) return; api.oturumYenile().then((h) => { if (h && !h.iki_adim_kurulmali) onTamam(); }); }, [kontrol, onTamam]);
  return (
    <div style={{ maxWidth: 720 }}>
      <h1 className="sayfa-baslik" style={{ marginBottom: 6 }}>İki adımlı doğrulama gerekli</h1>
      <p className="soluk t-govde" style={{ margin: "0 0 18px" }}>Hesabınızın yöneticisi iki adımlı doğrulamayı yöneticiler için zorunlu kıldı. Kurulumu tamamlayınca panel açılır.</p>
      <IkiAdimBolumu />
      <button className="dugme dugme-ana" style={{ marginTop: 14 }} onClick={() => setKontrol((k) => k + 1)}>Kurdum, devam et</button>
    </div>
  );
}
