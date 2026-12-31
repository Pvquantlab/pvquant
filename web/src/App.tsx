import { Suspense, lazy, startTransition, useCallback, useEffect, useLayoutEffect, useRef, useState, type ComponentType, type ReactNode } from "react";
import { cikis, oturumDegisince, oturumDusunce_kaydet, oturumGecisiBitti, oturumKapaninca, secimYaz } from "./api/client";
import { Vitrin } from "./features/vitrin/Vitrin";
import { Yontem } from "./features/vitrin/Yontem";
import type { SayfaId } from "./shell/Kabuk";
import { SAYFALAR } from "./shell/Kabuk";
import { sayfaKimligi } from "./shell/sayfaKimligi";   // F2_02: veriden gelen sayfa kimliği (API yanıtı, adres çubuğu) geçerli kimliğe çözülür
import { GRUPLAR, SANTRALSIZ } from "./shell/gruplar";   // v2.608 (F5-A): santral seçimi gerektirmeyen sayfalar tek kaynaktan; 18.11: ön yükleme sırası yan menü sırası
import { Sayfa, SayfaIskeleti } from "./features/sayfalar/parcalar";   // 18.11 gezinme (Parti A #1): geçiş iskeleti hedef sayfanın başlığıyla
import { api, yeniSurumVar } from "./api/client";   // 19.11 Bulgu 7
import type { SantralKisa } from "./api/types";

/** Performans (14.10): panel, giriş ve ECharts vitrin ziyaretçisine İNMEZ.
 *  Paket tek parçayken 1,6 MB'tı ve ilk boyama onu bekliyordu (3G'de ~11 sn);
 *  rota bazlı tembel yükleme vitrin paketini panelden ayırır. Panel parçaları
 *  girişten sonra, ekrana gelmeden hemen önce iner. */
/** 16.10 hız turu 4: giriş ekranı yazıları inene dek ekran değişmez — en çok 1,2 sn; sonra yine açılır (yazı yedek
 *  fonttan gerçeğine geçer). Önceden ekran önce boş, sonra yedek fontla geliyor, ardından yazılar yer değiştiriyordu.
 *  01.01.2027: giriş ekranı vitrinin Solargis katmanında, yazısı IBM Plex Sans (vitrinin yerel yüzleri, features/vitrin/font;
 *  ana pakette tanımlı). 400 gövde, 500 etiket, 600 düğme ve bağlantı, 700 logo ve başlık; Inter Variable artık istenmez.
 *  Her örnek ASCII + Türkçe harf taşır: latin yüzü ve Türkçe alt küme birlikte iner. */
function girisFontlari(): Promise<unknown> {
  if (typeof document === "undefined" || !document.fonts?.load) return Promise.resolve();
  const yukle = Promise.all([
    document.fonts.load("400 16px 'IBM Plex Sans'", "Aa ğşİ"),
    document.fonts.load("500 16px 'IBM Plex Sans'", "Aa ğşİ"),
    document.fonts.load("600 16px 'IBM Plex Sans'", "Aa ğşİ"),
    document.fonts.load("700 16px 'IBM Plex Sans'", "Aa ğşİ"),
  ]).catch(() => {});
  return Promise.race([yukle, new Promise((coz) => window.setTimeout(coz, 1200))]);
}
const Giris = lazy(() => Promise.all([import("./features/giris/Giris"), girisFontlari()]).then(([m]) => ({ default: m.Giris })));
const ParolaYenile = lazy(() => import("./features/giris/ParolaYenile").then((m) => ({ default: m.ParolaYenile })));
// 24.10 Faz 2: platform yönetimi — ayrı yol, ayrı jeton, ayrı kabuk; müşteri paneline dokunmaz
const Yonetim = lazy(() => import("./features/yonetim/Yonetim").then((m) => ({ default: m.Yonetim })));
// 30.12.2026: fiyatlandırma sayfası ayrı parçadır — yalnız /fiyatlandirma ziyaretçisi indirir (ana paket ve panel büyümez)
const Fiyatlandirma = lazy(() => import("./features/vitrin/Fiyatlandirma").then((m) => ({ default: m.Fiyatlandirma })));
/** 16.10 hız turu 4: önceden indirilebilen tembel bileşen. React.lazy, modül zaten inmiş olsa bile ilk çizimde bir
 *  mikro görev askıya alır; panelin ilk girişinde yeni kurulan iç Suspense bu arada boş içerik alanını gösteriyordu
 *  (3G kare kaydı: yan menü var, içerik ~3 kare boş). Modül önceden indiyse bileşen doğrudan çizilir; seçim bir
 *  kez, takılırken yapılır (aynı yerde tür değişip yeniden takılma olmasın). */
function tembel<P extends object>(yukle: () => Promise<ComponentType<P>>) {
  let hazir: ComponentType<P> | null = null;
  const onYukle = () => yukle().then((k) => (hazir = k));
  const Tembel = lazy(() => onYukle().then((k) => ({ default: k })));
  function Bilesen(props: P) {
    const [K] = useState(() => hazir);
    return K ? <K {...props} /> : <Tembel {...props} />;
  }
  return Object.assign(Bilesen, { onYukle, /** 18.11 gezinme (Parti A #1): parça inmiş mi — soğuksa geçişte hedef başlıklı iskelet basılır */ hazirMi: () => hazir !== null });
}
/** Faz 2 (25.12.2026): müşteri panelinin yazı tipi IBM Plex Sans. @font-face kuralları kendi tembel parçasındadır (shell/panelStil.ts) ve panel kabuğu
 *  çizilmeden önce iner; vitrin, giriş ve platform yüklemez. Yazılar inene dek kabuk en çok 1,2 sn bekler (giriş ekranıyla aynı kalıp), sonra yine açılır. */
function panelYazilari(): Promise<unknown> {
  return import("./shell/panelStil").then(() => {
    if (typeof document === "undefined" || !document.fonts?.load) return;
    const yukle = Promise.all(["400", "500", "600", "700"].map((a) => document.fonts.load(`${a} 15px 'IBM Plex Sans'`, "Aa ğşİ"))).catch(() => {});
    return Promise.race([yukle, new Promise((coz) => window.setTimeout(coz, 1200))]);
  });
}
const Kabuk = tembel(() => Promise.all([import("./shell/Kabuk"), panelYazilari()]).then(([m]) => m.Kabuk));
const Santralim = tembel(() => import("./features/santralim/Santralim").then((m) => m.Santralim));
const GenelBakis = tembel(() => import("./features/genel/GenelBakis").then((m) => m.GenelBakis));   // v2.608 (Faz 5 F5-B): varsayılan açılış
const Tahminler = tembel(() => import("./features/sayfalar/Tahminler").then((m) => m.Tahminler));
const Kgup = tembel(() => import("./features/sayfalar/Kgup").then((m) => m.Kgup));   // v2.608 (Faz 5 F5-A)
const Paylasim = tembel(() => import("./features/sayfalar/Paylasim").then((m) => m.Paylasim));   // v2.608 (Faz 5 F5-A)
const Dogruluk = tembel(() => import("./features/sayfalar/Dogruluk").then((m) => m.Dogruluk));
const Takvim = tembel(() => import("./features/sayfalar/Takvim").then((m) => m.Takvim));   // v2.518 (P3a)
const Olaylar = tembel(() => import("./features/sayfalar/Olaylar").then((m) => m.Olaylar));   // v2.521 (P1a)
const Mutabakat = tembel(() => import("./features/sayfalar/Mutabakat").then((m) => m.Mutabakat));   // v2.522 (P2b-1)
const Sayac = tembel(() => import("./features/sayfalar/Sayac").then((m) => m.Sayac));   // v2.523 (P4a)
const FinansalEtki = tembel(() => import("./features/sayfalar/FinansalEtki").then((m) => m.FinansalEtki));   // v2.584 (Faz 2 F2-F)
const Portfoyler = tembel(() => import("./features/sayfalar/Portfoyler").then((m) => m.Portfoyler));   // v2.595 (Faz 3 F3-H)
const Aylik = tembel(() => import("./features/sayfalar/Aylik").then((m) => m.Aylik));
const VeriYukleme = tembel(() => import("./features/sayfalar/Digerleri").then((m) => m.VeriYukleme));
const Kalibrasyon = tembel(() => import("./features/sayfalar/Digerleri").then((m) => m.Kalibrasyon));
const Raporlar = tembel(() => import("./features/sayfalar/Digerleri").then((m) => m.Raporlar));
const Kurulus = tembel(() => import("./features/sayfalar/Kurulus").then((m) => m.Kurulus));   // 26.10 Faz 6
const Hakkinda = tembel(() => import("./features/sayfalar/Hakkinda").then((m) => m.Hakkinda));
/** 24.10 performans turu: panel açılınca öteki sayfa parçaları BOŞ ZAMANDA sırayla indirilir — ilk ziyarette
 *  parça inişi (yavaş ağda ~200 ms) kalmaz; ilk boyamayı geciktirmez (idle + 1,5 sn sonra), veri tasarrufu/2G'de
 *  atlanır. Aynı import() ifadeleri olduğundan tembel bileşenler inmiş parçayı kullanır; veri çekilmez.
 *  18.11 gezinme (Parti A #8): liste 7 parçada kalmıştı (KGÜP, Mutabakat, Takvim … soğuk iniyordu; 4G'de ilk ziyaret
 *  başlığı 150–180 ms). Artık HER sayfanın parçası (SAYFALAR ile aynı kaynaktan; test pini) yan menü sırasıyla + ECharts
 *  (grafik sayfaları artık onu beklemez, ama görünür grafik gelince hazır olsun diye Santralim'den hemen sonra). */
const PARCALAR: Record<SayfaId, { onYukle: () => Promise<unknown>; hazirMi: () => boolean }> = {
  genel: GenelBakis, santralim: Santralim, tahminler: Tahminler, aylik: Aylik, dogruluk: Dogruluk,
  kalibrasyon: Kalibrasyon, veri: VeriYukleme, raporlar: Raporlar, kgup: Kgup, portfoyler: Portfoyler, mutabakat: Mutabakat,
  finans: FinansalEtki, sayac: Sayac, olaylar: Olaylar, takvim: Takvim, paylasim: Paylasim, kurulus: Kurulus, hakkinda: Hakkinda,
};
const ONYUKLENECEKLER: (() => Promise<unknown>)[] = [
  Santralim.onYukle, () => import("./lib/echarts"),
  ...GRUPLAR.flatMap((g) => g.sayfalar).filter((id) => id !== "genel" && id !== "santralim").map((id) => PARCALAR[id].onYukle),
];
function parcalariOnyukle() {
  const b = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
  if (b?.saveData || /2g/.test(b?.effectiveType ?? "")) return;
  const w = window as Window & { requestIdleCallback?: (fn: () => void, o?: { timeout: number }) => number };
  const bosZamanda = (fn: () => void) =>
    typeof w.requestIdleCallback === "function" ? w.requestIdleCallback(fn, { timeout: 4000 }) : window.setTimeout(fn, 1500);
  window.setTimeout(() => bosZamanda(async () => {
    for (const y of ONYUKLENECEKLER) { try { await y(); } catch { /* ağ yoksa sessiz; ziyarette yeniden denenir */ } }
  }), 1500);
}

/** 18.11 gezinme (Parti A #1): parça inerken içerik alanı — hedef sayfanın gerçek başlığı + genel iskelet (sayfaya özel iskelet
 *  parçanın içinde; o gelince yerine oturur). Başlık çubuğu yok (bas={false}): başlık zaten gerçek. Parça inince sayfa bileşeni
 *  tembel() sayesinde eşzamanlı çizilir — yeni Suspense sınırı askıya almaz, boş kare yok. */
const GECIS_BASLIK: Partial<Record<SayfaId, string>> = { dogruluk: "Doğruluk karnesi", kgup: "Üretim programı (KGÜP)" };   // Faz 3 tur 2 P7: Portföy h1 = yan menü adı   // h1'i yan menü adından farklı sayfalar (test: sayfa dosyasında aynı metin); Santralim'in h1'i santral adı
function GecisIskeleti({ sayfa, santralAd }: { sayfa: SayfaId; santralAd: string }) {
  const ad = sayfa === "santralim" ? santralAd : GECIS_BASLIK[sayfa] ?? SAYFALAR.find((s) => s.id === sayfa)?.ad ?? "";
  return <Sayfa baslik={ad}><SayfaIskeleti kpi={4} kart={2} bas={false} /></Sayfa>;
}

/** v2.353: kiracının hiç santrali yokken sayfalar çizilmez — hepsi plantId ister
 *  ve boş/yabancı kimlikle 404 üretir. Kabuk (dolayısıyla "+ Yeni santral bağla")
 *  görünür kalır; içerik yerine yönlendirici bir karşılama basılır. */
function SantralYok() {
  return (
    <div style={{ maxWidth: 520, margin: "72px auto", textAlign: "center" }}>
      <h2 className="t-bolum" style={{ marginBottom: 10 }}>Henüz santral eklenmedi</h2>
      <p className="t-ikincil" style={{ color: "var(--ikincil)", lineHeight: 1.75 }}>
        Başlamak için sol üstteki <b>+ Yeni santral bağla</b> düğmesini kullanın.
        Adı, kurulu gücü ve konumu yeterli: tahmin ilk gece otomatik olarak üretilir,
        doğruluk karnesi ölçüm geldikçe dolar.
      </p>
    </div>
  );
}

/** T4.5: müşteri panelini çizmeyen yollar (App'in alt kısmındaki dallarla aynı liste). */
function ozelYol(): boolean {
  const y = window.location.pathname;
  return y === "/yonetim" || y.startsWith("/yonetim/") || y === "/yontem" || y === "/fiyatlandirma" || y === "/parola-yenile" || new URLSearchParams(window.location.search).has("vitrin");
}

const SAYFA_KIMLIKLERI: readonly SayfaId[] = SAYFALAR.map((s) => s.id);

/** v2.525 (B16): «#takvim/<santral>» → {sayfa, santral}; bilinmeyen sayfa adı yok sayılır */
function hashBaglanti(): { sayfa?: SayfaId; santral?: string } {
  const h = window.location.hash.replace(/^#\/?/, "").split("?")[0];   // Faz 3 tur 2 P7: #kgup/<santral>?portfoy=&senaryo= — sorgu sayfaya kalır (Kgup önizleme)
  if (!h) return {};
  const [ham, santral] = h.split("/");
  const sayfa = sayfaKimligi(ham, SAYFA_KIMLIKLERI);   // F2_02: kaldırılmış kimlik (eski «#portfoy» yer imi) bugünkü sayfasına çözülür; bilinmeyen yok sayılır
  return { sayfa: sayfa ?? undefined, santral: santral && /^[A-Za-z0-9-]{1,40}$/.test(santral) ? santral : undefined };
}

export default function App() {
  const [sayfa, setSayfa] = useState<SayfaId>(() => hashBaglanti().sayfa ?? "genel");   // v2.608 (F5-B): açılış Genel bakış; #santralim yer imleri çalışır
  // v2.263: santral seçimi gerçek — liste girişten sonra /v1/plants'ten.
  // v2.353: SABİT VARSAYILAN KİMLİK ÖLDÜ. Geliştirme kalıntısı bir UUID
  // ("1242a0a8-…", yerel Konya GES) varsayılandı; TAZE KURULUMDA panel o
  // santrali isteyip 404 alıyor ve sonsuz "Yükleniyor..."da kalıyordu —
  // yani her YENİ MÜŞTERİ bu duvara çarpardı (22 Eyl 2026 canlı kurulumda
  // yakalandı). Seçim artık yalnız gerçek listeden ya da localStorage'dan.
  const [plantId, setPlantId] = useState<string>(() => hashBaglanti().santral || localStorage.getItem("pvq_plant") || "");   // v2.525 (B16): #sayfa/santral derin bağlantısı
  const [santraller, setSantraller] = useState<SantralKisa[]>([]);
  // v2.83: oturum kalicidir — jeton varsa panelden basla; hukmu sunucu verir
  // (curuk/olmus jeton ilk cagrida 401 yer, oturumDusunce girise dusurur).
  const [girdi, setGirdi] = useState(() => !!localStorage.getItem("pvq_token"));

  const [gorunum, setGorunum] = useState<"vitrin" | "giris">("vitrin");
  // giriş ekranı her oturum düşüşünde taze takılır: başarılı girişten hemen sonra (panel parçaları inerken) bir 401
  // gelirse eski Giris «bekliyor» düğmesiyle takılı kalmasın
  const [girisNo, setGirisNo] = useState(0);
  // oturum kuşağı: girişte parçalar inerken 401 gelirse bekleyen «panele geç» iptal olur (jetonsuz panel açılmasın)
  const oturumKusagi = useRef(0);

  useEffect(() => {
    oturumDusunce_kaydet(() => {                   // v2.73-C: 401 -> giris
      oturumKusagi.current++;
      startTransition(() => { setGirdi(false); setGorunum("giris"); setGirisNo((n) => n + 1); });   // v2.81: vitrine degil girise
    });
    return () => oturumDusunce_kaydet(null);
  }, []);
  // T4.4 (D07-02): oturum kapanınca (gönüllü çıkış ya da 401 düşüşü — ikisi de cikis() üzerinden) santral seçimi, santral listesi ve
  // adresteki santral kimliği sıfırlanır. Sonraki kullanıcı önceki kuruluşun santral kimliğiyle tek istek atmaz; seçim yeni listeden gelir.
  const [listeHazir, setListeHazir] = useState(false);
  useEffect(() => oturumKapaninca(() => {
    setPlantId(""); setSantraller([]); setListeHazir(false);
    if (window.location.pathname === "/" && window.location.hash.includes("/"))
      history.replaceState(history.state, "", window.location.hash.split("/")[0]);
  }), []);
  // T4.5 (D07-03): oturumu BAŞKA SEKME değiştirdi (çıkış, başka kullanıcının girişi, görüntüleme kipi başlangıcı / bitişi). İstemci bu sekmenin
  // eski belleğini ve isteklerini kapattı ve geçiş kilidini kurdu; burada eski GÖRÜNÜM kapanır. İki adım:
  //  (1) `perde`: panel / giriş dalı o çizimde HİÇBİR ŞEY basmaz. Bu çizim askıya alınamaz (tembel parça yok), bu yüzden eski kuruluşun kabuğu
  //      ve sayfaları — bütün durumlarıyla — hemen sökülür; ekranda eski kuruluşun bilgisi yeni parça / veri beklenirken kalmaz.
  //  (2) perde çiziminin yerleşim etkisinde kilit açılır ve hedef görünüm kurulur: depoda geçerli oturum varsa panel SIFIRDAN takılır (liste onun
  //      jetonuyla istenir, seçim listeden gelir), yoksa giriş ekranı.
  // Özel yollar (/yonetim, /yontem, /parola-yenile, ?vitrin) müşteri panelini çizmez: orada yalnız seçim sıfırlanır ve kilit açılır; `girdi`
  // değişmez, müşteri ucu çağrılmaz (platform sekmesi görüntüleme başlatınca kendi içinde müşteri paneli istekleri atmasın).
  const [perde, setPerde] = useState(false);
  useEffect(() => oturumDegisince((oturumVar) => {
    oturumKusagi.current++;
    setPlantId(""); setSantraller([]); setListeHazir(false);
    if (window.location.pathname === "/" && window.location.hash.includes("/"))
      history.replaceState(history.state, "", window.location.hash.split("/")[0]);
    if (!ozelYol()) {
      setGirdi(oturumVar);
      if (!oturumVar) { setGorunum("giris"); setGirisNo((n) => n + 1); }
    }
    setPerde(true);
  }), []);
  useLayoutEffect(() => {
    if (!perde) return;
    oturumGecisiBitti(); setPerde(false);
    if (girdi && !ozelYol()) santralYenile();
  }, [perde]);   // eslint-disable-line react-hooks/exhaustive-deps -- yalnız perde çiziminden sonra; girdi o çizimde hedef değerindedir
  // 19.10: giriş ekranı URL değil durum — vitrinden girişe geçiş geçmişe kayıt düşmüyordu, tarayıcının Geri tuşu
  // vitrine dönmek yerine siteden çıkıyordu. Geçiş aynı adrese bir kayıt ekler; Geri/İleri kaydın durumunu izler.
  const giriseGec = () => {
    history.pushState({ pvqGorunum: "giris" }, "");
    startTransition(() => setGorunum("giris"));
  };
  // 30.12.2026: /fiyatlandirma'daki «Panele giriş». Oturum varsa kök adres paneli açar (tam yükleme: santral listesi özel yolda
  // çekilmedi). Oturum yoksa ana sayfadaki kalıbın aynısı: geçmişe bir kayıt düşer ve giriş ekranı çizilir; Geri tuşu
  // fiyatlandırma sayfasına döner. Sayfa zemini sınıfı (vt-sayfa) giriş ekranına taşınmaz.
  const fiyattanPanele = () => {
    if (localStorage.getItem("pvq_token")) { window.location.assign("/"); return; }
    history.pushState({ pvqGorunum: "giris" }, "", "/");
    document.documentElement.classList.remove("vt-sayfa");
    startTransition(() => { setGorunum("giris"); setGirisNo((n) => n + 1); });
  };
  useEffect(() => {
    const gezin = (e: PopStateEvent) =>
      startTransition(() => setGorunum(e.state?.pvqGorunum === "giris" ? "giris" : "vitrin"));
    window.addEventListener("popstate", gezin);
    return () => window.removeEventListener("popstate", gezin);
  }, []);

  const santralYenile = () => {
    api.santraller().then((l) => {
      setSantraller(l); setListeHazir(true);
      // v2.353: liste BOŞSA da seçim temizlenir. Eski hâlinde `l.length &&`
      // koşulu yüzünden boş listede hiçbir şey olmuyor, geçersiz kimlik asılı
      // kalıyordu; son santral arşivlenince de aynı tuzak doğardı.
      // T4.5: seçim boşsa (oturum bu sekmeye başka sekmeden geldi) önce GEÇERLİ oturumun ortak depodaki seçimine bakılır — öteki sekmede
      // seçilmiş santral ilk santralla ezilmesin. Depodaki değer de listede yoksa (yabancı / eski) ilk santral.
      let kayitli = ""; try { kayitli = localStorage.getItem("pvq_plant") ?? ""; } catch { /* depo yok */ }
      setPlantId((mevcut) =>
        l.some((x) => x.id === mevcut) ? mevcut : l.some((x) => x.id === kayitli) ? kayitli : (l.length ? l[0].id : ""));
    }).catch(() => { setListeHazir(true); });   // liste alınamadıysa eski davranış: kapı metni görünür (sonsuz boş alan olmaz)
  };
  useEffect(() => { if (girdi) santralYenile(); }, [girdi]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (girdi) parcalariOnyukle(); }, [girdi]);
  const santralSec = (id: string) => setPlantId(id);
  // 16.10 hız turu 4: ekran geçişleri «geçiş» (transition) olarak yapılır — yeni ekranın parçası inerken eski ekran
  // yerinde kalır. Önceden vitrin → giriş, giriş → panel ve panelde ilk kez açılan her sayfada ekran (yan menü dahil)
  // boşalıyordu (kare kaydı, 3G + 4× CPU: her geçişte en az bir tamamen boş kare). Tek ve kalıcı Suspense sınırı bunu sağlar.
  // 24.10 Portföy geçiş turu: yan menü vurgusu ACİL güncelleme, içerik GEÇİŞ — tıklanan satır aynı karede seçili görünür;
  // içerik parçası/verisi gelene dek eski sayfa yerinde kalır. Eskiden vurgu da geçişle beklediğinden ilk ziyarette
  // (parça inene dek) tıklamanın görünür karşılığı yoktu.
  const [secili, setSecili] = useState<SayfaId>(() => hashBaglanti().sayfa ?? "genel");
  // 18.11 gezinme (Parti A #1): parça SOĞUKSA (her mühürde parça adları değişir; 4G'de Santralim 870 ms) içerik alanına aynı karede
  // HEDEF sayfanın başlığıyla genel iskelet basılır, sayfa parça inince geçişle gelir. Önceden geçiş eski sayfayı parça gelene dek
  // tutuyordu («tıkladım, bir şey olmadı»). Parça inmişse eski davranış: geçiş anında biter, iskelet hiç görünmez.
  // Sıra koruması: soğuk parça inmeden başka sayfa tıklanırsa geç gelen yükleme sayfayı değiştirmez (seciliRef). `bekleyen` acil
  // güncellemeyle anında iskelet; sayfa ile AYNI geçişte temizlenir — arada başka bir çizim eski sayfayı bir an gösteremez.
  const [bekleyen, setBekleyen] = useState<SayfaId | null>(null);
  // G2 O-2 (UAT video P-5, 21.11): scrollTo(0,0) sayfaSec içinde eşzamanlıydı, içerik ise startTransition ile geliyordu → eski sayfa başa sarılmış
  // hâlde bir kare (dev derlemede 215–350 ms) görünüyordu. Kaydırma artık yeni içerikle (sayfa) ya da soğuk parça iskeletiyle (bekleyen) AYNI karede.
  useLayoutEffect(() => { window.scrollTo(0, 0); }, [sayfa, bekleyen]);
  const seciliRef = useRef<SayfaId>(secili);
  const sayfaSec = useCallback((s: SayfaId) => {
    if (yeniSurumVar()) {   // 19.11 Bulgu 7: api sürümü sayfa açıkken değişti → eski paketle devam etmek yerine hedef sayfada yeniden yükle (bir kez; yeni paket ilk sürümü yeniden öğrenir)
      const santral = window.location.hash.split("/")[1];
      history.replaceState(history.state, "", `#${s}${santral ? `/${santral}` : ""}`); window.location.reload(); return;   // replaceState: hashchange üretmez (din → sayfaSec yeniden girmez)
    }
    if (s === seciliRef.current) window.scrollTo(0, 0);   // QA İ-5 (21.11): açık sayfaya yeniden tıklama — sayfa değişmez, useLayoutEffect tetiklenmez; eski davranış korunur
    // 18.11 Finansal etki yükleme düzeltmesi (ÖLÇÜLDÜ): kaydırılmış sayfadan geçişte konum korunuyordu → yeni sayfanın ortasına (yer tutucuların içine) iniliyordu; her sayfa geçişi başa
    setSecili(s); seciliRef.current = s;
    const gec = () => startTransition(() => { setSayfa(s); setBekleyen(null); });
    if (PARCALAR[s].hazirMi()) gec();
    else { setBekleyen(s); PARCALAR[s].onYukle().catch(() => {}).then(() => { if (seciliRef.current === s) gec(); }); }
  }, []);
  // F2_02 (24.12.2026): Genel bakış kartları ayrıntı sayfasının kimliğini SUNUCUDAN alır. Sunucu kuruluş geneli satırında kaldırılmış `portfoy`
  // kimliğini gönderiyordu; sayfaSec onu denetlemeden `PARCALAR[s].hazirMi` ile okuyup çöküyordu («Portföy» düğmesi). Veriden gelen kimlik önce
  // çözülür: eski kimlik bugünkü sayfasına gider, tanınmayan kimlikte geçiş yapılmaz.
  const veridenSayfaSec = useCallback((ham: string) => { const s = sayfaKimligi(ham, SAYFA_KIMLIKLERI); if (s) sayfaSec(s); }, [sayfaSec]);
  // v2.353: kalıcılık TEK yerde — seçim nereden değişirse değişsin (kullanıcı
  // tıklaması, otomatik ilk santral, son santral arşivlenince boşalma) depo
  // izler. Eskiden yalnız elle seçim yazıyordu; otomatik geçişler kaydolmuyordu.
  // T4.5 (D07-03): yazma ve silme secimYaz üzerinden — sekme depodaki oturumun sekmesi değilse (başka sekme oturumu değiştirdi) ortak seçime
  // dokunulmaz. Boş seçim yalnız liste GELDİKTEN sonra silinir (liste boş / son santral arşivlendi); oturum kapanırken silmeyi cikis() yapar,
  // başka sekmenin oturumuna geçerken ise seçim silinmez (o oturumun öteki sekmede yaptığı seçimdir).
  useEffect(() => {
    if (plantId) secimYaz("pvq_plant", plantId);
    else if (listeHazir) secimYaz("pvq_plant", null);
  }, [plantId, listeHazir]);
  // v2.525 (P10 B16): derin bağlantı — adres çubuğu #sayfa/santral'ı izler (panelde, yonetim/yontem dışında; replaceState: geçmişe kayıt eklemez, elle yazılan/yapıştırılan adres sayfayı seçer)
  useEffect(() => {
    if (!girdi || window.location.pathname !== "/") return;
    const hedef = `#${sayfa}${plantId ? `/${plantId}` : ""}`;
    if (window.location.hash !== hedef) history.replaceState(history.state, "", hedef);
  }, [girdi, sayfa, plantId]);
  // 31.12.2026: yalnız panelde dinlenir. Vitrinin sayfa içi çapaları panel sayfa adlarıyla çakışabilir («#dogruluk»): oturumsuz ziyaretçide
  // dinleyici o çapayı panel sayfası sanıp sayfayı başa sarıyordu (bölüm şeridinden «Doğruluk»a gidilemiyordu).
  useEffect(() => {
    if (!girdi || ozelYol()) return;
    const din = () => { const h = hashBaglanti(); if (h.sayfa && h.sayfa !== sayfa) sayfaSec(h.sayfa); if (h.santral && h.santral !== plantId) setPlantId(h.santral); };
    window.addEventListener("hashchange", din); return () => window.removeEventListener("hashchange", din);
  }, [girdi, sayfa, plantId, sayfaSec]);
  // v2.353: yedek ad "Konya GES" idi — başka müşterinin panelinde bizim
  // referans santralimizin adı görünürdü. Ad yoksa dürüst tire.
  const santralAd = santraller.find((x) => x.id === plantId)?.name ?? "—";
  // v2.333 (rapor m.5): /yontem — kamuya açık yöntem/doğrulama alt sayfası.
  // Caddyfile.web try_files ile her yol index.html'e düştüğünden ek sunucu işi yok.
  let icerik: ReactNode;
  // 24.10 Faz 2: /yonetim — PVQuant personeli yüzü (kendi girişi ve jetonu; müşteri oturumuyla ilgisiz)
  if (window.location.pathname === "/yonetim" || window.location.pathname.startsWith("/yonetim/"))
    icerik = <Yonetim />;
  else if (window.location.pathname === "/yontem")
    icerik = <Yontem />;
  // 30.12.2026: /fiyatlandirma — kamuya açık paket ve teklif sayfası (ağ isteği yapmaz; seçim başvuru formuna adresle taşınır)
  else if (window.location.pathname === "/fiyatlandirma")
    icerik = <Fiyatlandirma onPanel={fiyattanPanele} />;
  // v2.335: e-postadaki sıfırlama bağlantısı — kimliksiz kamu sayfası
  else if (window.location.pathname === "/parola-yenile")
    icerik = <ParolaYenile />;
  // v2.293: ?vitrin — oturum açıkken de vitrini görme kapısı (pazarlama sayfasını
  // müşteriye göstermeden önce kendi gözünle denetle; "Panele giriş" adresi temizler).
  else if (new URLSearchParams(window.location.search).has("vitrin"))
    icerik = <Vitrin onPanel={() => { window.location.search = ""; }} />;
  else if (perde)
    icerik = null;   // T4.5: oturum başka sekmede değişti — eski görünüm bu çizimde sökülür (yukarıdaki açıklama)
  else if (!girdi)
    icerik = gorunum === "vitrin"
      ? <Vitrin onPanel={giriseGec} />   // v2.81
      : <Giris key={girisNo} onGiris={() => {
          // panelin ilk ekranı için kabuk, Santralim ve santral listesi AYNI ANDA istenir (önceden sırayla: kabuk
          // çizilince sayfa parçası, o çizilince liste). İki parça da inene dek giriş ekranı (düğme «bekliyor») kalır:
          // panel boş içerik alanıyla değil, tek parça gelir. Hata olursa geçiş yine yapılır (hata sınırı/yenileme yakalar).
          const kusak = oturumKusagi.current;
          santralYenile();
          Promise.all([Kabuk.onYukle(), GenelBakis.onYukle()]).catch(() => {})   // v2.608: ilk ekran Genel bakış
            .finally(() => { if (kusak === oturumKusagi.current) startTransition(() => setGirdi(true)); });
        }} />;
  else icerik = (
    <Kabuk sayfa={sayfa} tiklanan={secili} setSayfa={sayfaSec} santral={santralAd} plantId={plantId}
           santraller={santraller} onSantral={santralSec} santralYenile={santralYenile}
           onCikis={() => { cikis(); setGirdi(false);
                            setGorunum("vitrin"); }}>  {/* gonullu cikis -> vitrin */}
      {/* yan menü ve üst çubuk yerinde kalır; yalnız içerik alanı yeni sayfayı bekler (parça soğuksa hedef başlıklı iskelet) */}
      {bekleyen ? <GecisIskeleti sayfa={bekleyen} santralAd={santralAd} /> : <Suspense fallback={null}>
      {/* v2.353: santral yokken sayfalar hiç çizilmez — her biri plantId ile
          uç çağırır ve boş kimlikte 404/asılı istek üretirdi. Portföy istisna:
          santral eklemenin ikinci yolu orada. */}
      {/* v2.608 (F5-A): santral seçimi gerektirmeyen sayfalar kapıdan muaf */}
      {/* T4.4: seçim çıkışta sıfırlandığı için liste gelene dek «santral eklenmedi» DENMEZ (yanlış hüküm olurdu); liste gelince ya seçim ya kapı */}
      {listeHazir && !plantId && !SANTRALSIZ.includes(sayfa) && <SantralYok />}
      {sayfa === "portfoyler" && <Portfoyler />}   {/* v2.595 (Faz 3 F3-H): santral seçimi gerektirmez */}
      {sayfa === "kurulus" && <Kurulus santralYenile={santralYenile} />}   {/* 26.10 Faz 6 */}
      {plantId && sayfa === "genel" && <GenelBakis plantId={plantId} git={veridenSayfaSec} />}   {/* v2.608 (Faz 5 F5-B) */}
      {plantId && sayfa === "santralim" && <Santralim plantId={plantId} ad={santralAd} />}   {/* 17.11: iskelet başlığı gerçek adla anında */}
      {plantId && sayfa === "veri" && <VeriYukleme plantId={plantId}
        santralimeGit={() => sayfaSec("santralim")}
        tahminlereGit={() => sayfaSec("tahminler")} />}
      {plantId && sayfa === "kalibrasyon" && <Kalibrasyon plantId={plantId} />}
      {plantId && sayfa === "tahminler" && <Tahminler plantId={plantId} kgupGit={() => sayfaSec("kgup")} />}
      {plantId && sayfa === "kgup" && <Kgup plantId={plantId} />}   {/* v2.608 (Faz 5 F5-A) */}
      {sayfa === "paylasim" && <Paylasim />}   {/* v2.608 (Faz 5 F5-A): santral seçimi gerektirmez */}
      {plantId && sayfa === "dogruluk" && <Dogruluk plantId={plantId} />}
      {plantId && sayfa === "takvim" && <Takvim plantId={plantId} />}
      {plantId && sayfa === "olaylar" && <Olaylar plantId={plantId} />}
      {plantId && sayfa === "mutabakat" && <Mutabakat plantId={plantId} />}
      {plantId && sayfa === "finans" && <FinansalEtki plantId={plantId} santraller={santraller} onSantral={santralSec} />}
      {plantId && sayfa === "sayac" && <Sayac plantId={plantId} />}
      {plantId && sayfa === "aylik" && <Aylik plantId={plantId} />}
      {plantId && sayfa === "raporlar" && <Raporlar plantId={plantId} />}
      {sayfa === "hakkinda" && <Hakkinda />}
      </Suspense>}
    </Kabuk>
  );
  return <Suspense fallback={null}>{icerik}</Suspense>;
}
