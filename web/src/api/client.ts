import type { PencereDurumu, PilotHazirlik, FinansRisk, SayacRevizyonlar, YenidenUretim, KuralSicil, MusteriAbonelik, AbonelikTalep, DengesizlikSaatlik, DsgAnahtar, KgupRevizyon, PiyasaDurum, KgupSurum, KgupKiyas, DengesizlikGeriTest, SantralOzeti, TahminSerisi, Karne, AylikBeklenti , SaatProfili , HataDagilimi , GunesYolu , SaatAyMatrisi , KalibrasyonOzeti , PrKarti , KonformalAyar , Backtest , Kayma , Hijyen , Saglik , Dengesizlik , KgupOnizleme , SantralKisa , Portfoy , PortfoyDsg , PortfoyTahmin , EpiasUretim , Bankable , PDegerleri , Kullanilabilirlik , KayipAyrisimi , KayipAgaci , GucMatrisi , Tarife , ApiAnahtar , ApiAnahtarYeni , Webhook , Kullanici , AlarmKurallari , Damga , Nowcast , Hakkinda , Guvenilirlik , FizikTerimleri , FizikOnizleme , PaylasimListesi , PaylasilanVeri , Dogrulama , TakimUyesi , Isler , RaporJson , DenetimKaydi , KurulusAyarlar, PortfoyAnahtar, PortfoyKupst, UevcbArama , Takvim, KunyeTarihler, Yekdem, Olay, OlayOzet, OlayGiris, OlayYanit, MutabakatOzet, MutabakatYukleme, SaatlikKiyas, SaatlikYuklemeYanit, KuralTablosu, SayacOzet, SayacYuklemeYanit, SayacAyar, SayacKaynak, RaporDonemVeri, RaporGonderim, RaporGonderimSonuc, Performans, Sensorler, Sensor, Kirlenme, VeriYoluOzet, VeriYoluSinama , GolgeGorunum, OlayAdaylari, BulutKimlikDurum, BulutKimlikKayit, BulutKimlikSonuc, BulutOAuthBaslat, BulutBirimKiyas, PilotDurum, ReferansKiyasOzet, EdgeToplayici, EdgeToplayiciYeni , EakDurum, BagimsizDogrulama, FinansalEtki, FinansalEtkiGecmis, PortfoyFinansalEtki, PortfoyKisa, PortfoyDetay, PortfoyUye, PortfoySozlesme, Kurulus, PortfoyTahminT, PortfoySapmaT, PortfoyRiskT, PortfoyDsgT, PortfoyRevizyonT, PortfoyFinansT, GenelBakis, SantralSinifi, BildirimBilgisi, PortfoyGenelT, PortfoyProgramT, PortfoyNetlesmeT, PortfoyUyelikT, PortfoySantralProgramiT, PortfoyKararYaniti , MeteoKaynaklar, MeteoTercih, MeteoPlan, KalibrasyonCalistirSonuc, DeneyDurum, KanitSonucu, MeteoOneri, MeteoLiteratur } from "./types";
import type { ModCYonetim, ModCOnKontrolYaniti, ModCProvaYaniti } from "./types";   // T5-I: Mod C yönetimi (salt okunur)
import { donemSecenekleri } from "../lib/donem";   // 16.11: ısıtma — Finansal etki varsayılan dönemi
import type { ScadaKarar } from "../lib/yuklemeKarari";   // T4.5-B (D06-03)
import { PIYASA_TZ } from "../lib/takvim";   // T4.5-C (F-16)
import { damgaYay } from "../shell/damgaOlay";   // 18.11 bayat-önce: taze yanıt gelince açık sayfa yenilenir
import { ornekOzet, ornekTahmin, ornekKarne, ornekAylik, ornekBagimsiz, ornekFinansalEtki } from "./ornek";

/** Ince API istemcisi (v2.73-A). Kural: sozlesmeyi API belirler, istemci uyar.
 *  VITE_API_URL tanimliysa GERCEK kapiya gider; degilse ornek veriye duser. */
const _API_HAM = import.meta.env.VITE_API_URL as string | undefined;
/** v2.148: "." = AYNI KÖKEN (caddy arkası) — fetch'ler göreli /v1'e gider,
 *  alan adından bağımsız tek build. Tanımsız = örnek kip (API'siz demo). */
const TABAN = _API_HAM === "." ? "" : _API_HAM;
/** v2.609 (F6-D inceleme): örnek kip (API tabanı yok) — null yanıt «alınamadı» değil «bu kipte yok» demektir. */
export const ornekKip = TABAN == null;

/** UI ufuk etiketi -> saat. Kapinin dili saat sayisidir (?hours=N, tavan 384). */
const UFUK_SAAT = { "24h": 24, "72h": 72, "7d": 168, "16d": 384 } as const;
type Ufuk = keyof typeof UFUK_SAAT;

/** Gercek kapinin yanit sekli — apps/api/main.py v2.72 ile birebir. */
interface ForecastYanit {
  plant_id: string;
  run_at: string | null;
  mode: "A" | "B" | "C" | null;
  etiket?: string | null;                              // v2.605: yayin | gun_ici | elle
  nwp_bilesenler?: Record<string, string> | null;      // v2.605: {kaynak: ISO üretim zamanı}
  kalibrasyon_var?: boolean | null;                    // G1 (F1-03): koşu kalibrasyonlu mu
  hours: number;
  /** v2.203 — pencerenin astronomik dogus/batis ciftleri (UTC ISO). */
  gunes?: { gun: string; dogus_utc: string; batis_utc: string }[];
  gun_kapsami?: import("./types").GunKapsami[];   // Paket 7 (T-02)
  series: { ts_utc: string; p10_kw: number | null;
            p50_kw: number | null; p90_kw: number | null;
            /* v2.204: ic bant — eski kosu/Mod A-B'de null */
            p25_kw?: number | null; p75_kw?: number | null;
            /* G4-C1 (UAT G4-3): gerçekleşen üretim — yalnız tamamlanmış geçmiş saat; yoksa null */ gercek_kw?: number | null }[];
  /** G4-C1: canli | sentetik | tarihsel_arsiv | yok */ gercek_veri_turu?: string | null;
}

/** v2.73-C: 401'de oturum dusurulur — token 12 saatte olur, SPA sessiz kirilmasin. */
let oturumDusunce: (() => void) | null = null;
export function oturumDusunce_kaydet(fn: (() => void) | null): void {
  oturumDusunce = fn;
}

/** v2.321: UÇUŞTAKİ GET birleştirici. Geliştirmede StrictMode her effect'i iki
 *  kez koşturur; sayfa açılışının ~11 isteği 22'ye katlanıp az sayıda işçiyi
 *  dolduruyordu (ölçüldü: /portfoy tek başına 340ms, sayfa yükünde 1289ms —
 *  ağır uçların kopyaları sırayı tıkıyor). Aynı yola İKİNCİ istek uçuş
 *  bitmeden gelirse aynı söz paylaşılır; StrictMode korunur, ağ yükü yarıya
 *  iner. Yalnız GET — mutasyonlar (gonder) asla birleştirilmez. Söz çözülünce
 *  kayıt düşer: sonraki ziyaret her zaman taze veri çeker (önbellek DEĞİL). */
const ucustakiler = new Map<string, Promise<unknown>>();
/** v2.325: KISA ÖMÜRLÜ GET BELLEĞİ — sayfa geçişleri "hemen" olsun diye.
 *  60 sn içinde aynı yola dönüş ağa çıkmadan bellekten döner (kapılı sayfalar
 *  anında belirir); süre dolunca her zamanki taze çekim. Görünen değerler
 *  arkadan sessizce DEĞİŞMEZ (SWR değil) ve her yazma işlemi (gonder) belleği
 *  tümden boşaltır — kullanıcı kendi değişikliğini daima taze görür.
 *  damga yoklaması getir kullanmaz (kendi ETag fetch'i) → tazelik sinyali
 *  önbelleğe takılmaz. */
const bellekte = new Map<string, { veri: unknown; zaman: number }>();
const BELLEK_MS = 600_000;
/** G2 O-3 (UAT video P-8/Ş3, 21.11): «veri yok» yanıtları (404/409/422) 30 s olumsuz bellekte — yan menü ısıtması + sayfa + bileşenler aynı ucu
 *  2–5 kez istiyordu (forecast 404 ×5, monthly 404 ×2, kgup 422 ×2). Her yazma ve damga eskitme bu belleği de boşaltır; 5xx/ağ hatası yazılmaz. */
const olumsuz = new Map<string, { hata: Error; zaman: number }>();
const OLUMSUZ_MS = 30_000;
let bellekNesli = 0;   // QA İ-6: boşaltma/eskitme sonrası gelen ESKİ uçuşun 404'ü olumsuz belleğe yazılmaz
/** T4.4 (D07-02): OTURUM NESLİ — çıkışta (ve başka jetonla girişte) artar. Eski oturumun yoldaki isteği yeni oturuma HİÇBİR ŞEY veremez:
 *  yanıtı (başarılı, boş, hatalı ya da 401) belleğe / olumsuz belleğe yazılmaz, bekleyenine teslim edilmez, yeni oturumu düşüremez. */
let oturumNesli = 0;
const ASLA = <T,>(): Promise<T> => new Promise<T>(() => {});   // v2.84 kalıbı: eski oturumun sözü çözülmez (konsol gürültüsü yok)
/** T4.5 (D07-03): SEKME KİMLİĞİ — aynı tarayıcı profilindeki sekmeler jetonu ve seçimi ORTAK depoda (localStorage) tutar; ama görünüm, seçim,
 *  bellek ve yoldaki istekler sekmeye özeldir. Bu sekmenin elindeki her şeyin HANGİ oturuma ait olduğu burada tutulur (kullanıcı + kuruluş +
 *  görüntüleme işareti; jetonun kendisi değil — aynı hesabın jeton yenilemesi kimliği DEĞİŞTİRMEZ). Depodaki jetonun kimliği bundan farklıysa
 *  oturumu BAŞKA BİR SEKME değiştirmiştir: bu sekmenin eski görünümü, seçimi, belleği ve istekleri kapatılır; ortak anahtarlara DOKUNULMAZ
 *  (onlar artık yeni, geçerli oturumundur). Doğrulama yalnız `storage` olayına bağlı değildir: sekme görünür olunca, odak alınca, geçmişten
 *  dönülünce ve HER ağ çağrısından önce / sonra yeniden yapılır (uyuyan sekme olayı kaçırır). */
function depoJetonu(): string | null { try { return localStorage.getItem("pvq_token"); } catch { return null; } }
export function jetonKimligi(jeton: string | null): string | null {
  if (!jeton) return null;
  try {
    const g = JSON.parse(atob(jeton.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))) as { sub?: unknown; tenant_id?: unknown; temsil?: unknown };
    if (g && typeof g.sub === "string" && g.sub) return `${g.sub}|${typeof g.tenant_id === "string" ? g.tenant_id : ""}|${typeof g.temsil === "string" ? g.temsil : ""}`;
  } catch { /* çözülemeyen jeton */ }
  return `ham:${jeton}`;   // gövdesi okunamayan jeton: kimlik jetonun kendisidir (her değişim kullanıcı değişimi sayılır — güvenli taraf)
}
let sekmeKimligi: string | null = TABAN == null ? null : jetonKimligi(depoJetonu());
const degisimDinleyenler = new Set<(oturumVar: boolean) => void>();
/** T4.5: başka sekme oturumu değiştirdiğinde çağrılır — `oturumVar`: depoda şimdi geçerli bir oturum var mı (yoksa giriş ekranı). */
export function oturumDegisince(f: (oturumVar: boolean) => void): () => void {
  degisimDinleyenler.add(f);
  return () => { degisimDinleyenler.delete(f); if (degisimDinleyenler.size === 0) gecisKilidi = false; };   // kilidi açacak taraf kalmadıysa kilit de kalmaz
}
/** T4.5: bu sekmenin kimliği depodaki oturumla aynı mı? Farklıysa sekme YERELDE kapatılır / yeni oturuma geçirilir ve dinleyenlere bildirilir.
 *  Dönüş `false` = çağıranın elindeki iş ESKİ oturuma aittir (istek atılmaz, yanıt teslim edilmez, depoya yazılmaz).
 *  Sekmede oturum yokken (giriş / vitrin ekranı) depoya oturum gelmişse eski veri yoktur: oturum devralınır ve `true` döner. */
export function oturumDogrula(): boolean {
  if (TABAN == null) return true;
  const k = jetonKimligi(depoJetonu());
  if (k === sekmeKimligi) return !gecisKilidi;
  const eskiVar = sekmeKimligi !== null;
  sekmeKimligi = k;
  if (eskiVar) { kopusSayisi++; yerelKapat(); gecisKilidi = degisimDinleyenler.size > 0; oturumKanal.yay(); }
  for (const f of [...degisimDinleyenler]) f(k !== null);
  return !eskiVar;
}
/** T4.5: GEÇİŞ KİLİDİ — sekme eski oturumdan koparıldığı anda eski görünümün bileşenleri hâlâ takılıdır (React henüz çizmedi) ve zamanlayıcıları,
 *  görünürlük dinleyicileri ya da düğmeleri yeni oturumun jetonuyla ESKİ santral için istek atabilir. Kilit, görünümü yöneten taraf (App) eski
 *  ağacı söküp `oturumGecisiBitti()` diyene dek bu sekmenin bütün kimlikli isteklerini ve seçim yazımlarını durdurur. Dinleyen yoksa (görünüm
 *  yok) kilit kurulmaz. */
let gecisKilidi = false;
export function oturumGecisiBitti(): void { gecisKilidi = false; }
/** T4.5: bu sekmenin başka sekme yüzünden eski oturumdan KOPARILMA sayısı. Kopuştan önce atılmış her isteğin yanıtı (GET, kayıt, dosya, indirme)
 *  kilit açıldıktan sonra gelse de teslim edilmez. Aynı sekmedeki çıkış / giriş bunu artırmaz (orada oturum nesli ve jeton karşılaştırması var). */
let kopusSayisi = 0;
/** T4.5: seçim (santral / portföy) ortak depoya YALNIZ sekme depodaki oturumun sekmesiyken yazılır ya da silinir — eski oturumun sekmesi
 *  yeni oturumun seçimini ezemez, silemez. */
export function secimYaz(anahtar: "pvq_plant" | "pvq_portfoy", deger: string | null): void {
  if (!oturumDogrula()) return;
  try { if (deger) localStorage.setItem(anahtar, deger); else localStorage.removeItem(anahtar); } catch { /* depo yok */ }
}
/** T4.5: KİMLİKLİ AĞ ÇAĞRISI — panelin kimlik taşıyan bütün istekleri buradan geçer. İstekten önce ve yanıt geldiğinde sekme kimliği yeniden
 *  doğrulanır: eski oturumun sekmesi yeni oturumun jetonuyla istek ATMAZ (kayıt dahil), oturum değiştikten sonra dönen başarı / hata / 401
 *  bu sekmeye teslim edilmez (söz çözülmez) ve yeni oturumu düşüremez. */
async function ag(adres: string, secenek?: RequestInit): Promise<Response> {
  if (!oturumDogrula()) return ASLA<Response>();
  const kopus = kopusSayisi;
  let y: Response;
  try { y = await fetch(adres, secenek); } catch (h) { if (!oturumDogrula() || kopus !== kopusSayisi) return ASLA<Response>(); throw h; }
  if (!oturumDogrula() || kopus !== kopusSayisi) return ASLA<Response>();   // kopuş: istek eski oturumun sekmesinden atılmıştı (sekme yenisine geçmiş olsa bile)
  return y;
}
/** T4.4 (F-13, D07-02): boşaltma uçuştaki GET kayıtlarını da düşürür — yazmadan / çıkıştan SONRAKİ okuma, ÖNCE başlamış isteğe katılmaz.
 *  Aynı nesildeki (aynı oturum, arada yazma / damga yok) eşdeğer okumalar yine TEK istekte birleşir. */
function bellekBosalt(): void { bellekte.clear(); olumsuz.clear(); ucustakiler.clear(); bellekNesli++; }
/** T4.2 (19.12.2026, dış inceleme T4 s.3): YALNIZ bir yolun önbellek kaydını düşürür — yanlış dönemle gelen 200 yanıtı yeniden kullanılmasın (genel önbellek ve diğer kayıtlar aynen). */
export function bellekUnut(yol: string): void { bellekte.delete(yol); olumsuz.delete(yol); }   // 16.11 gezinme hızı: 60 sn → 10 dk. Tazelik damgaya bağlı: damga değişince bellekEskit yaşı sıfırlar (görünür sekmede 60 sn yoklama), her yazma belleği boşaltır; süre yalnız emniyet.
function getir<T>(yol: string): Promise<T> {
  const anilan = bellekte.get(yol);
  if (anilan && Date.now() - anilan.zaman < BELLEK_MS)
    return Promise.resolve(anilan.veri as T);
  const olumsuzKayit = olumsuz.get(yol);
  if (olumsuzKayit && Date.now() - olumsuzKayit.zaman < OLUMSUZ_MS) return Promise.reject(olumsuzKayit.hata);
  const eldeki = ucustakiler.get(yol);
  if (eldeki) return eldeki as Promise<T>;
  const nesil = bellekNesli; const oturum = oturumNesli;
  const soz: Promise<T> = (async () => {
    const jeton = localStorage.getItem("pvq_token");
    let y: Response;
    try {
      y = await ag(`${TABAN}${yol}`, {
        headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    } catch (h) { if (oturum !== oturumNesli) return ASLA<T>(); throw h; }
    if (oturum !== oturumNesli) return ASLA<T>();   // T4.4 (D07-02): yanıt geldiğinde oturum değişmiş — yeni oturuma veri, hata ya da 401 düşüşü taşınmaz
    if (y.status === 401) {
      cikis(); oturumDusunce?.();
      // v2.379 (bulgu 30, Chrome canlı): asla-çözülmeyen söz finally'ye
      // ULAŞMAZ → yol uçuştaki haritasında sonsuza dek kalıyordu. Yeniden
      // girişten sonraki aynı-yol çağrısı ölü sözü bulup ağa hiç çıkmıyor,
      // panel "Yükleniyor..."da asılıyordu (oturumu dolan HER müşteri,
      // yeniden girişte). Kayıt burada elle düşer; söz yine çözülmez —
      // v2.84'ün "konsol gürültüsü yok" sözleşmesi aynen.
      // T4.4: kayıt artık cikis() içinde düşer (bellekBosalt uçuş haritasını boşaltır); ayrı silme gerekmez ve yeni oturumun kaydına dokunulmaz.
      return new Promise<T>(() => {});
    }
    if (!y.ok) {   // G1-C (UAT Y-3, 21.11): hataya durum kodu ve sunucu gerekçesi iliştirilir — mesaj metni aynı (startsWith("404") kontrolleri bozulmaz)
      let detay: string | undefined;
      try { const g = (await y.json()) as { detail?: unknown }; const m = detayMesaji(g.detail, ""); detay = m || undefined; } catch { /* gövde yok */ }
      if (oturum !== oturumNesli) return ASLA<T>();
      const hata = Object.assign(new Error(`${y.status} ${yol}`), { durum: y.status, detay });
      if ((y.status === 404 || y.status === 409 || y.status === 422) && nesil === bellekNesli) olumsuz.set(yol, { hata, zaman: Date.now() });
      throw hata;
    }
    const veri = (await y.json()) as T;
    if (oturum !== oturumNesli) return ASLA<T>();
    surumIsle(y.headers.get("x-pvq-yazilim"));
    // T4.4 (F-13): yazmadan / damga eskitmesinden ÖNCE başlamış isteğin yanıtı belleğe YAZILMAZ (eski tutar geri gelmesin) ve bayat / tahmin
    // sinyali üretmez. İsteği atan çağrı yanıtını yine alır; sırayı bileşen kendi bağlamıyla korur.
    if (nesil === bellekNesli) {
      bellekte.set(yol, { veri, zaman: Date.now() });
      if (TAHMIN_YOLU.test(yol)) tahminKanal.yay();   // v2.673: üst şerit servis edilen modu aynı yanıttan okur (yeni istek yok)
      bayatIsle(yol, y.headers.get("x-bayat") === "1");
    }
    return veri;
  })();
  ucustakiler.set(yol, soz);
  soz.finally(() => { if (ucustakiler.get(yol) === soz) ucustakiler.delete(yol); }).catch(() => {});   // T4.4: eski isteğin temizliği YENİ isteğin kaydını silmez
  return soz;
}

/** 18.11 canlı teşhis — SUNUCU bayat-önce: damga değişince sunucu son bilinen yanıtı anında ve `X-Bayat: 1` ile döner, tazesini arka planda
 *  üretir (ÖLÇÜLDÜ: :50 iş koşusundan sonra açık sekme 2,7–5,8 s bekliyordu). İstemci: bayat yanıt kullanılır (sayfa dolu), Kabuk
 *  «güncelleniyor» yazar, yol 4/6/10/20/30 s sonra tek-uçuş yeniden istenir; taze gelince bellek yenilenir ve damgaYay() ile açık sayfa
 *  bellekten yolundan (iskeletsiz) tazelenir. Beş denemeden sonra vazgeçilir (bir sonraki damga/TTL'de yenilenir). Dürüstlük: bayat
 *  veri «güncel» diye sunulmaz — çip yanar; hesap/etiket değişmez. */
const bayatlar = new Map<string, number>();   // yol → deneme sayısı
const bayatZamanlayici = new Map<string, number>();   // yol → planlı yeniden isteme (tek plan; sayfanın kendi isteği ikinci plan açmaz)
/** inceleme (19.11): dinleyici kanalı — bayat ve sürüm sinyalleri aynı kalıbı paylaşır (kayıt → çıkarıcı; yay). */
function kanal() { const d = new Set<() => void>(); return { dinle: (f: () => void) => { d.add(f); return () => { d.delete(f); }; }, yay: () => { for (const f of d) f(); } }; }
const bayatKanal = kanal();
/** v2.673 (01.12): tahmin yanıtı önbelleğe girdiğinde yayılır — Kabuk üst şeridi santralın SERVİS EDİLEN modunu buradan izler. */
const TAHMIN_YOLU = /^\/v1\/plants\/[^/]+\/forecast\?hours=\d+$/;
const tahminKanal = kanal();
export const tahminDinle = tahminKanal.dinle;
// 19.11 (canlı özellik testi, Bulgu 7 — sürüm kayması): api her yanıta X-PVQ-Yazilim yazar (X-PVQ-Surum KGÜP arşiv sürümüdür); sayfa ömründe ilk görülen değer saklanır, değişince
// «yeni sürüm» bayrağı kalkar (Kabuk çipi) ve sonraki sayfa geçişi App.sayfaSec'te bir kez yeniden yükler. Hemen yenileme yok: formdaki girdi kaybolmasın.
// Neden: v2.637 dağıtımında açık sekme eski paketle yeni api gövdesini (200 {yok:true}) alıp Kalibrasyon'da çöktü; paket kimliği derlemeye gerekmez, ilk görülenle kıyas yeter.
let ilkSurum: string | null = null; let yeniSurum = false;
const surumKanal = kanal();
export function yeniSurumVar(): boolean { return yeniSurum; }
export const surumDinle = surumKanal.dinle;
export function surumIsle(s: string | null): void {
  if (!s) return;
  if (ilkSurum === null) { ilkSurum = s; return; }
  if (s !== ilkSurum && !yeniSurum) { yeniSurum = true; surumKanal.yay(); }
}
const BAYAT_BEKLEME_SN = [4, 6, 10, 20, 30] as const;
export function bayatSayisi(): number { return bayatlar.size; }
export function bayatDinle(d: () => void): () => void { return bayatKanal.dinle(d); }   // imza pinli (hiz-gezinme); gövde ortak kanal
const bayatYay = bayatKanal.yay;
function bayatIsle(yol: string, bayat: boolean): void {
  if (!bayat) {
    if (bayatlar.delete(yol)) { bayatYay(); damgaYay(); }   // tazesi geldi: açık sayfa yeniden çeker (bellekte taze, iskelet yok)
    return;
  }
  const n = bayatlar.get(yol);
  if (n === undefined) { bayatlar.set(yol, 0); bayatYay(); bayatPlanla(yol, 0); return; }
  if (bayatZamanlayici.has(yol)) return;   // plan zaten var (bu yanıt sayfanın kendi isteğinden geldi)
  if (n + 1 < BAYAT_BEKLEME_SN.length) { bayatlar.set(yol, n + 1); bayatPlanla(yol, n + 1); }
  else { bayatlar.delete(yol); bayatYay(); }   // vazgeç: sonraki damga/TTL'de yenilenir
}
function bayatPlanla(yol: string, n: number): void {
  bayatZamanlayici.set(yol, window.setTimeout(() => {
    bayatZamanlayici.delete(yol);
    if (!bayatlar.has(yol)) return;
    const b = bellekte.get(yol); if (b) bellekte.set(yol, { veri: b.veri, zaman: 0 });   // tazelik kuralına takılmasın
    getir(yol).catch(() => { bayatlar.delete(yol); bayatYay(); });
  }, BAYAT_BEKLEME_SN[Math.min(n, BAYAT_BEKLEME_SN.length - 1)] * 1000));
}

/** 24.10 Portföy geçiş turu — BAYAT OKUYUCU (stale-while-revalidate; sayfanın bilinçli, görünür kullanımı için):
 *  yolun bellekteki SON başarılı yanıtını yaşına bakmadan döner; getir'in 60 sn tazelik kuralı DEĞİŞMEZ. Sayfa dönüşte
 *  önce bunu çizer, getir ile tazeler ve tazelenirken bunu söyler («güncelleniyor»). Hesap sınırı aynı: cikis() ve her
 *  yazma belleği boşaltır; örnek kipte bellek yoktur (undefined). */
/** 26.10 eşzamanlama — damga değişince çağrılır: kayıtlar SİLİNMEZ, yaşı sıfırlanır; bayat-önce okuyucu (bellekten) son yanıtı
 *  çizmeye devam eder, getir ise 60 sn kuralına takılmadan ağa çıkar. Eski kusur: damga değişimi 60 sn içinde gelirse yeniden
 *  çekim bellekten dönüyor, panel yeni koşuyu/ölçümü bir sonraki değişime dek göremiyordu. */
export function bellekEskit(): void {
  for (const [k, v] of bellekte) bellekte.set(k, { veri: v.veri, zaman: 0 });
  olumsuz.clear(); ucustakiler.clear(); bellekNesli++;   // G2 O-3: damga değişti → «veri yok» yanıtı da yeniden sorulur; T4.4: damgadan sonraki okuma eski uçuşa katılmaz
}

/** 29.10: Portföy DSG yolu — varsayılan anahtar yolda yazılmaz (bellek anahtarı eski yolla aynı kalsın) */
export function dsgYolu(gun = 30, anahtar: DsgAnahtar = "sapma", grup?: string | null): string {   // v2.539: DSG grubu seçimi
  return `/v1/portfoy/dsg?gun=${gun}${anahtar === "sapma" ? "" : `&anahtar=${anahtar}`}${grup ? `&grup=${encodeURIComponent(grup)}` : ""}`;
}
export function kupstYolu(gun = 30, anahtar: PortfoyAnahtar = "sapma"): string {   // v2.511 (04 #14)
  return `/v1/portfoy/kupst?gun=${gun}${anahtar !== "sapma" ? `&anahtar=${anahtar}` : ""}`;
}

export function bellektenOku<T>(yol: string): T | undefined {
  if (TABAN == null) return undefined;
  return bellekte.get(yol)?.veri as T | undefined;
}
/** 19.11 (canlı özellik testi, Bulgu 4): iş gereği «kayıt yok» uçları (kalibrasyon, kayıp ağacı) 404 yerine 200 + {yok: true} döner — sayfalar null görmeye devam eder. */
export function yokIseNull<T>(v: T | undefined): T | null | undefined { return v && (v as { yok?: boolean }).yok === true ? null : v; }

/** 24.10 açık tema geçiş turu — sayfaların BAYAT-ÖNCE başlangıcı (Portföy kalıbı): dönüşte bellekteki son yanıt
 *  anında çizilir, taze yanıt arkadan gelir («güncelleniyor» çipi). Yollar ve uyarlayıcılar api.* ile birebir aynıdır;
 *  yalnız okur, ağa çıkmaz. Örnek kipte undefined (bellek yok). */
/** 18.11 Mutabakat (Grup 1): yol kurucular api.* ve bellekten.* tarafından ortak — iki yerde yazılıp ayrışmasın. */
function mutabakatYolu(p: string, donem?: string | null, surum?: string | null, uretim?: string | null): string {
  const q = [donem ? `donem=${donem}` : "", surum ? `surum=${surum}` : "", uretim ? `uretim=${uretim}` : ""].filter(Boolean).join("&");
  return `/v1/plants/${p}/mutabakat${q ? `?${q}` : ""}`;
}
function finansalEtkiYolu(p: string, donem?: string | null, uretim?: string | null, taze = false): string {   // 18.11 Finansal etki (Grup 1)
  const q = new URLSearchParams(); if (donem) q.set("donem", donem); if (uretim) q.set("uretim", uretim); if (taze) q.set("taze", "1");
  return `/v1/plants/${p}/finansal-etki${q.size ? `?${q}` : ""}`;
}
const portfoyFinansalEtkiYolu = (donem?: string | null): string => `/v1/portfoy/finansal-etki${donem ? `?donem=${encodeURIComponent(donem)}` : ""}`;   // Faz 2 UX: api + bellekten aynı yol
/** Faz 3 tur 2 P6 (04.12.2026): portföy ALAN uçları — yol kurucu TEK yerde (api.* ve bellekten.* birebir aynı dizgiyi kurar). Sorgu sırası sabit (bellek anahtarı). */
export const pfAlanYolu = {
  genel: (id: string, donem?: string | null, gorunum: "nakit" | "performans" = "nakit", parca?: "hafif" | "ek") => `/v1/portfoyler/${id}/genel?gorunum=${gorunum}${donem ? `&donem=${encodeURIComponent(donem)}` : ""}${parca ? `&parca=${parca}` : ""}`,
  program: (id: string, hedef: "yarin" | "bugun" = "yarin") => `/v1/portfoyler/${id}/program?hedef=${hedef}`,
  netlesme: (id: string, donem?: string | null, anahtar?: string | null) => `/v1/portfoyler/${id}/netlesme${[donem ? `donem=${encodeURIComponent(donem)}` : "", anahtar ? `anahtar=${encodeURIComponent(anahtar)}` : ""].filter(Boolean).map((q, i) => (i ? "&" : "?") + q).join("")}`,
  uyelik: (id: string) => `/v1/portfoyler/${id}/uyelik`,
  santralProgrami: (id: string, kod: string, hedef: "yarin" | "bugun" = "yarin") => `/v1/portfoyler/${id}/senaryo/${encodeURIComponent(kod)}/santral-programi?hedef=${hedef}`,
};
function finansalEtkiSenaryoYolu(p: string, donem: string | null, pozisyon: "program" | "uretim" | "sabit", sabitMwh?: number | null, uretim?: string | null): string {
  const q = new URLSearchParams({ pozisyon }); if (donem) q.set("donem", donem); if (sabitMwh != null) q.set("sabit_mwh", String(sabitMwh)); if (uretim) q.set("uretim", uretim);
  return `/v1/plants/${p}/finansal-etki/senaryo?${q}`;
}
function saatlikKiyasYolu(p: string, donem?: string | null, uretim?: string | null): string {
  const q = [donem ? `donem=${donem}` : "", uretim ? `uretim=${uretim}` : ""].filter(Boolean).join("&");
  return `/v1/plants/${p}/mutabakat/saatlik${q ? `?${q}` : ""}`;
}

export type OnayKarari = "onaylandi" | "reddedildi" | "geri_cekildi";
export const bellekten = {
  ozet: (p: string): SantralOzeti | undefined => { const g = bellektenOku<OzetYanit>(`/v1/plants/${p}/summary`); return g ? uyarlaOzet(g) : undefined; },
  /** T4.5-C (F-16): santralin saat dilimi (plants.tz) — bellekteki özetten ya da santral listesinden; ikisi de yoksa (ve örnek kipte) piyasa dilimi.
   *  Dönem seçicileri «bugün»ü bu dilimde hesaplar (sunucu: santral günü). Ağa çıkmaz. */
  santralTz: (p: string): string => bellektenOku<OzetYanit>(`/v1/plants/${p}/summary`)?.plant?.tz
    || bellektenOku<SantralKisa[]>(`/v1/plants`)?.find((x) => x.id === p)?.tz || PIYASA_TZ,
  tahmin: (p: string, u: Ufuk): TahminSerisi | undefined => { const g = bellektenOku<ForecastYanit>(`/v1/plants/${p}/forecast?hours=${UFUK_SAAT[u]}`); return g ? uyarla(g) : undefined; },
  /** v2.673: santralın bellekteki EN YENİ tahmin yanıtından servis edilen mod (ufuklar arasında run_at en büyük); yanıt yoksa undefined — iddia yok.
   *  plant_id yanıtın kendi alanıdır (istek yolundan türetilmez): santral geçişinde eski santralın yanıtı eşleşmez. */
  servisModu: (p: string): { plant_id: string | null; mod: "A" | "B" | "C" | null; kosu_zamani: string } | undefined => {
    let en: ForecastYanit | undefined;
    for (const u of Object.keys(UFUK_SAAT) as Ufuk[]) {
      const g = bellektenOku<ForecastYanit>(`/v1/plants/${p}/forecast?hours=${UFUK_SAAT[u]}`);
      if (g && (!en || Date.parse(g.run_at ?? "") > Date.parse(en.run_at ?? ""))) en = g;
    }
    return en ? { plant_id: en.plant_id ?? null, mod: en.mode ?? null, kosu_zamani: en.run_at ?? "" } : undefined;
  },
  karne: (p: string, gun = 60): Karne | undefined => {
    const k0 = bellektenOku<Karne>(`/v1/plants/${p}/skill?bucket=0-24&gun=${gun}`), k1 = bellektenOku<Karne>(`/v1/plants/${p}/skill?bucket=24-72&gun=${gun}`);
    return k0 && k1 ? { ...k0, gunluk: [...k0.gunluk, ...k1.gunluk] } : undefined;
  },
  kalibrasyon: (p: string): KalibrasyonOzeti | null | undefined => yokIseNull(bellektenOku<KalibrasyonOzeti>(`/v1/plants/${p}/kalibrasyon`)),   // 19.11 Bulgu 4
  aylik: (p: string): AylikBeklenti | undefined => bellektenOku<AylikBeklenti>(`/v1/plants/${p}/monthly`),
  genelBakis: (p: string): GenelBakis | undefined => bellektenOku<GenelBakis>(`/v1/plants/${p}/genel-bakis`),   // v2.608 (F5-B)
  abonelik: (): MusteriAbonelik | undefined => bellektenOku<MusteriAbonelik>("/v1/abonelik"),   // v2.609 (F6-D)
  // 17.11 KGÜP hız turu: santral geçişinde bellekteki önizleme/revizyon anında çizilir, ağdan tazelenir (kgupOnizleme/kgupRevizyon yollarıyla birebir)
  kgup: (p: string, kantil = "p50"): KgupOnizleme | undefined => bellektenOku<KgupOnizleme>(`/v1/plants/${p}/kgup?fmt=json&kantil=${kantil}`),   // 19.11 Bulgu 2: seçili seviye
  kgupRevizyon: (p: string): KgupRevizyon | undefined => bellektenOku<KgupRevizyon>(`/v1/plants/${p}/kgup/revizyon`),
  // 18.11 DSG ve portföyler hız turu: portföy geçişinde ve sayfaya dönüşte bellekteki yanıtlar anında (api.portfoy* yollarıyla birebir)
  portfoyler: (): PortfoyKisa[] | undefined => bellektenOku<{ portfoyler: PortfoyKisa[] }>("/v1/portfoyler")?.portfoyler,
  portfoyDetay: (id: string): PortfoyDetay | undefined => bellektenOku<PortfoyDetay>(`/v1/portfoyler/${id}`),
  portfoylerTahmin: (id: string, gun = 7): PortfoyTahminT | undefined => bellektenOku<PortfoyTahminT>(`/v1/portfoyler/${id}/tahmin?gun=${gun}`),
  portfoySapma: (id: string, donem?: string | null): PortfoySapmaT | undefined => bellektenOku<PortfoySapmaT>(`/v1/portfoyler/${id}/sapma?ozet=1${donem ? `&donem=${encodeURIComponent(donem)}` : ""}`),
  portfoyDsgPerspektif: (id: string, donem?: string | null): PortfoyDsgT | undefined => bellektenOku<PortfoyDsgT>(`/v1/portfoyler/${id}/dsg${donem ? `?donem=${encodeURIComponent(donem)}` : ""}`),
  portfoyFinans: (id: string, donem?: string | null): PortfoyFinansT | undefined => bellektenOku<PortfoyFinansT>(`/v1/portfoyler/${id}/finansal-etki${donem ? `?donem=${encodeURIComponent(donem)}` : ""}`),
  portfoyRisk: (id: string, gun = 2): PortfoyRiskT | undefined => bellektenOku<PortfoyRiskT>(`/v1/portfoyler/${id}/risk?gun=${gun}`),
  portfoyRevizyon: (id: string, hedef: "yarin" | "bugun" = "yarin"): PortfoyRevizyonT | undefined => bellektenOku<PortfoyRevizyonT>(`/v1/portfoyler/${id}/revizyon?hedef=${hedef}`),
  // Faz 3 tur 2 P6/P7 (04.12.2026): dört alan + senaryo santral programı bayat-önce (pfAlanYolu ile birebir)
  portfoyGenel: (id: string, donem?: string | null, gorunum: "nakit" | "performans" = "nakit"): PortfoyGenelT | undefined => bellektenOku<PortfoyGenelT>(pfAlanYolu.genel(id, donem, gorunum)),
  portfoyProgram: (id: string, hedef: "yarin" | "bugun" = "yarin"): PortfoyProgramT | undefined => bellektenOku<PortfoyProgramT>(pfAlanYolu.program(id, hedef)),
  portfoyNetlesme: (id: string, donem?: string | null, anahtar?: string | null): PortfoyNetlesmeT | undefined => bellektenOku<PortfoyNetlesmeT>(pfAlanYolu.netlesme(id, donem, anahtar)),
  portfoyUyelik: (id: string): PortfoyUyelikT | undefined => bellektenOku<PortfoyUyelikT>(pfAlanYolu.uyelik(id)),
  portfoySenaryoSantralProgrami: (id: string, kod: string, hedef: "yarin" | "bugun" = "yarin"): PortfoySantralProgramiT | undefined => bellektenOku<PortfoySantralProgramiT>(pfAlanYolu.santralProgrami(id, kod, hedef)),
  portfoy: (): Portfoy | undefined => bellektenOku<Portfoy>("/v1/portfoy"),   // Faz 3 tur 2 P7: KGÜP hazırlık kartı Genel bakış'a taşındı (bayat-önce)
  // 18.11 Doğruluk (Grup 1): karne dışındaki altı yanıt da bayat-önce (api.* yollarıyla birebir)
  bagimsizDogrulama: (p: string, gun = 30, kural: "program" | "gun_oncesi" = "program"): BagimsizDogrulama | undefined => bellektenOku<BagimsizDogrulama>(`/v1/plants/${p}/dogrulama/bagimsiz?gun=${gun}&kural=${kural}`),
  dengesizlik: (p: string, gun = 90): Dengesizlik | undefined => bellektenOku<Dengesizlik>(`/v1/plants/${p}/dengesizlik?gun=${gun}`),
  backtest: (p: string, gun = 90): Backtest | undefined => bellektenOku<Backtest>(`/v1/plants/${p}/backtest?gun=${gun}`),
  guvenilirlik: (p: string, gun = 60): Guvenilirlik | undefined => bellektenOku<Guvenilirlik>(`/v1/plants/${p}/guvenilirlik?gun=${gun}`),
  konformal: (p: string): KonformalAyar | undefined => bellektenOku<KonformalAyar>(`/v1/plants/${p}/konformal`),
  hataDagilimi: (p: string, gun = 120): HataDagilimi | undefined => bellektenOku<HataDagilimi>(`/v1/plants/${p}/hata-dagilimi?gun=${gun}&kova=0-24`),
  yekdem: (p: string, gun = 90): Yekdem | undefined => bellektenOku<Yekdem>(`/v1/plants/${p}/yekdem?gun=${gun}`),   // 18.11 Parti 3: Doğruluk YEKDEM kartı baştan (api.yekdem ile aynı yol)
  // 18.11 Aylık (Grup 1): yıllık beklenti, P-değerleri ve performans da bayat-önce
  bankable: (p: string): Bankable | undefined => bellektenOku<Bankable>(`/v1/plants/${p}/bankable`),
  pDegerleri: (p: string): PDegerleri | undefined => bellektenOku<PDegerleri>(`/v1/plants/${p}/p-degerleri`),
  performans: (p: string, ay = 12): Performans | undefined => bellektenOku<Performans>(`/v1/plants/${p}/performans?ay=${ay}`),
  // 18.11 Kalibrasyon (Grup 1): altı teşhis yanıtı da bayat-önce
  hijyen: (p: string, gun = 30): Hijyen | undefined => bellektenOku<Hijyen>(`/v1/plants/${p}/hijyen?gun=${gun}`),
  kayma: (p: string, gun = 30): Kayma | undefined => bellektenOku<Kayma>(`/v1/plants/${p}/kayma?gun=${gun}`),
  kayipAgaci: (p: string): KayipAgaci | null | undefined => yokIseNull(bellektenOku<KayipAgaci>(`/v1/plants/${p}/kayip-agaci`)),   // 19.11 Bulgu 4
  gucMatrisi: (p: string): GucMatrisi | undefined => bellektenOku<GucMatrisi>(`/v1/plants/${p}/guc-matrisi`),
  saatProfili: (p: string, gun = 30): SaatProfili | undefined => bellektenOku<SaatProfili>(`/v1/plants/${p}/saat-profili?gun=${gun}&kova=0-24`),
  kayipAyrisimi: (p: string, gun = 30): KayipAyrisimi | undefined => bellektenOku<KayipAyrisimi>(`/v1/plants/${p}/kayip-ayrisimi?gun=${gun}`),
  takvim: (p: string, gun = 90): Takvim | undefined => bellektenOku<Takvim>(`/v1/plants/${p}/takvim?gun=${gun}`),   // 18.11 Takvim (Grup 1): bayat-önce
  mutabakat: (p: string, donem?: string | null, surum?: string | null, uretim?: string | null): MutabakatOzet | undefined => bellektenOku<MutabakatOzet>(mutabakatYolu(p, donem, surum, uretim)),   // 18.11 Mutabakat (Grup 1)
  saatlikKiyas: (p: string, donem?: string | null, uretim?: string | null): SaatlikKiyas | undefined => bellektenOku<SaatlikKiyas>(saatlikKiyasYolu(p, donem, uretim)),
  // 18.11 Finansal etki (Grup 1): sonuç ve senaryo bayat-önce (örnek kipte yok → undefined, sayfa ağ yolunu izler)
  finansalEtki: (p: string, donem?: string | null, uretim?: string | null): FinansalEtki | undefined => TABAN == null ? undefined : bellektenOku<FinansalEtki>(finansalEtkiYolu(p, donem, uretim)),
  finansalEtkiSenaryo: (p: string, donem: string | null, pozisyon: "program" | "uretim" | "sabit", sabitMwh?: number | null, uretim?: string | null): FinansalEtki | undefined => TABAN == null ? undefined : bellektenOku<FinansalEtki>(finansalEtkiSenaryoYolu(p, donem, pozisyon, sabitMwh, uretim)),
  portfoyFinansalEtki: (donem?: string | null): PortfoyFinansalEtki | undefined => TABAN == null ? undefined : bellektenOku<PortfoyFinansalEtki>(portfoyFinansalEtkiYolu(donem)),   // Faz 2 UX (02.12.2026): portföy bayat-önce
};

/** 24.10 — bayat-önce tazelemesi: taze yanıt bellekteki bayat değerle BİREBİR aynıysa eski referans korunur; böylece
 *  useMemo'lu grafik seçenekleri yeniden kurulmaz, ECharts aynı veriyi ikinci kez çizmez (4× CPU'da Aylık/Tahminler'in
 *  «tam» süresini uzatan tek fark buydu). Farklıysa taze değer döner; veri hiçbir zaman bastırılmaz. */
export function ayniysaEskisi<T>(eski: T | null | undefined, yeni: T): T {
  if (eski == null || yeni == null) return yeni;
  try { return JSON.stringify(eski) === JSON.stringify(yeni) ? (eski as T) : yeni; } catch { return yeni; }
}

/** v2.609 (F6-E): abonelik kapıları zorla kipinde nesne detail {kod, mesaj, …} döner — kullanıcı mesajı okunur; metin detail aynen; aksi hâlde varsayılan. */
function detayMesaji(d: unknown, varsayilan: string): string {
  if (typeof d === "string") return d;
  if (d && typeof d === "object" && typeof (d as { mesaj?: unknown }).mesaj === "string") return (d as { mesaj: string }).mesaj;
  return varsayilan;
}

/** G1-C (21.11): getir/gonder hatasındaki HTTP durum kodu ve sunucu gerekçesi — sayfalar «veri yok» (404/409) ile gerçek hatayı ayırır. */
export function hataDurumu(e: unknown): number | undefined { const d = (e as { durum?: unknown } | null)?.durum; return typeof d === "number" ? d : undefined; }
export function hataDetayi(e: unknown): string | undefined { const d = (e as { detay?: unknown } | null)?.detay; return typeof d === "string" && d ? d : undefined; }

/** v2.264: JSON gövdeli POST/DELETE — getir'in 401 sözleşmesi; 4xx'te sunucunun detail'i Error olur. */
/** 09.12 M3: bellek DIŞI GET — iş durumu yoklaması gibi her çağrıda taze yanıt gereken uçlar için (getir 10 dk bellekler). */
async function tazeGetir<T>(yol: string): Promise<T> {
  const jeton = localStorage.getItem("pvq_token");
  const y = await ag(`${TABAN}${yol}`, { cache: "no-store", headers: { ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}) } });
  surumIsle(y.headers.get("x-pvq-yazilim"));
  if (y.status === 401) { oturumDustu(jeton); return new Promise<T>(() => {}); }
  if (!y.ok) {
    let mesaj = `${y.status} ${yol}`;
    try { const g = (await y.json()) as { detail?: unknown }; mesaj = detayMesaji(g.detail, mesaj); } catch { /* gövde yok */ }
    throw Object.assign(new Error(mesaj), { durum: y.status });
  }
  return (await y.json()) as T;
}

async function gonder<T>(yol: string, method: "POST" | "DELETE" | "PUT" | "PATCH", govde?: unknown): Promise<T> {
  const jeton = localStorage.getItem("pvq_token");
  const y = await ag(`${TABAN}${yol}`, {
    method, body: govde === undefined ? undefined : JSON.stringify(govde),
    headers: { ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}), ...(govde === undefined ? {} : { "Content-Type": "application/json" }) } });
  surumIsle(y.headers.get("x-pvq-yazilim"));   // 19.11 Bulgu 7
  if (y.status === 401) { oturumDustu(jeton); return new Promise<T>(() => {}); }
  if (!y.ok) {
    let mesaj = `${y.status} ${yol}`;
    try { const g = (await y.json()) as { detail?: unknown }; mesaj = detayMesaji(g.detail, mesaj); } catch { /* gövde yok */ }
    throw Object.assign(new Error(mesaj), { durum: y.status });   // G1-C: durum kodu
  }
  // v2.325: her başarılı yazmadan sonra GET belleği düşer — kullanıcı kendi
  // değişikliğini taze görür. Tek istisna oturum yenileme: veri değiştirmez ve
  // her sayfa geçişinde koştuğundan belleği silseydi önbellek hiç işlemezdi
  // (ilk ölçümde yakalandı: dönüş yine 393 ms'ydi).
  if (yol !== "/v1/oturum/yenile") bellekBosalt();
  return (await y.json()) as T;
}

/** P6 V2 (22.12.2026): portföy paketi (6.1–6.10) uçları için ham istek. 401 sözleşmesi ve hata nesnesi (`durum`) getir/gonder ile aynıdır; `kod` sunucunun
 *  makinece okunur gerekçesidir. Yanıt GET belleğine ALINMAZ: bu uçlarda yetki ve erişim izni her okumada sunucuda yeniden denetlenir. Yazma başarılıysa GET
 *  belleği düşer (gonder ile aynı). Örnek kipte (API tabanı yok) 404 atar: paket alanı çizilmez. */
export async function p6Istek(yol: string, secenek?: { method?: "GET" | "POST"; govde?: unknown; form?: FormData }): Promise<Response> {
  if (TABAN == null) throw Object.assign(new Error("Örnek kipte bu bölüm yok."), { durum: 404 });
  const jeton = localStorage.getItem("pvq_token"); const method = secenek?.method ?? "GET";
  const y = await ag(`${TABAN}${yol}`, { method, cache: "no-store", body: secenek?.form ?? (secenek?.govde === undefined ? undefined : JSON.stringify(secenek.govde)),
    headers: { ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}), ...(secenek?.govde === undefined || secenek?.form ? {} : { "Content-Type": "application/json" }) } });
  surumIsle(y.headers.get("x-pvq-yazilim"));
  if (y.status === 401) { oturumDustu(jeton); return new Promise<Response>(() => {}); }
  if (!y.ok) {
    let mesaj = `${y.status} ${yol}`; let kod: string | undefined;
    try { const g = (await y.json()) as { detail?: unknown }; mesaj = detayMesaji(g.detail, mesaj); const k = (g.detail as { kod?: unknown } | null)?.kod; if (typeof k === "string") kod = k; } catch { /* gövde yok */ }
    throw Object.assign(new Error(mesaj), { durum: y.status, kod });
  }
  if (method !== "GET") bellekBosalt();
  return y;
}

/** v2.264: oturum rolü — JWT gövdesinden (imza sunucuda doğrulanır; burada yalnız görünürlük kararı). */
export function rolum(): string {
  if (TABAN == null) return "admin";
  try {
    const t = localStorage.getItem("pvq_token"); if (!t) return "";
    const g = JSON.parse(atob(t.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))) as { role?: string };
    return g.role ?? "";
  } catch { return ""; }
}

/** Gercek yaniti UI sekline tasi. API'nin vermedigi alanlar null kalir
 *  (gunluk bant, AC tavani; gercek_kw G4-C1 ile API'den) — istemci veri UYDURMAZ. */
function uyarla(g: ForecastYanit): TahminSerisi {
  const simdi = Date.now();
  let simdiIdx: number | null = null;
  const saatlik = g.series.map((s, i) => {
    if (simdiIdx === null && new Date(s.ts_utc).getTime() > simdi)
      simdiIdx = Math.max(0, i - 1);
    return { ts: s.ts_utc, p50_kw: s.p50_kw ?? 0,
             p10_kw: s.p10_kw, p90_kw: s.p90_kw,
             p25_kw: s.p25_kw ?? null, p75_kw: s.p75_kw ?? null,  // v2.204
             gercek_kw: s.gercek_kw ?? null };   // G4-C1: API'den gerçekleşen (geçmiş saat), yoksa null — istemci yine uydurmaz
  });
  const gunler = new Map<string, number>();
  for (const s of saatlik) {
    const gun = s.ts.slice(0, 10);
    gunler.set(gun, (gunler.get(gun) ?? 0) + s.p50_kw);  // saatlik kW -> gunluk kWh
  }
  return {
    mod: g.mode, model: "", kosu_zamani: g.run_at ?? "",
    etiket: g.etiket ?? null, nwp_bilesenler: g.nwp_bilesenler ?? null,   // v2.605 (F4-K): tahmin etiketi ve hava tahmini kaynak zamanları
    kalibrasyon_var: g.kalibrasyon_var ?? null,   // G1 (F1-03)
    ufuk_saat: g.hours, ac_tavani_kw: null, simdi_idx: simdiIdx,
    gercek_veri_turu: g.gercek_veri_turu ?? null,   // G4-C1 (QA Ö-1): aynı yanıttan; sentetik/arşiv etiketi yarışsız
    gunes: (g.gunes ?? []).map((x) =>
      ({ gun: x.gun, dogus: x.dogus_utc, batis: x.batis_utc })),
    gun_kapsami: g.gun_kapsami ?? [],   // Paket 7 (T-02): gün kapsamı sunucudan; istemci yeniden hesaplamaz
    saatlik,
    gunluk: [...gunler].map(([tarih, p50_kwh]) =>
      ({ tarih, p50_kwh, p10_kwh: null, p90_kwh: null })),
  };
}

/** v2.73-B: gercek oturum. Ornek kipte (TABAN yok) kapi yoktur, gecis serbest.
 *  v2.338: iki adımlı doğrulama — parola doğru ama kod gerekiyorsa "iki_adim"
 *  döner (token yok); istemci kod alanını açar ve kodla yeniden çağırır. */
export async function giris(email: string, sifre: string, kod?: string):
    Promise<"ok" | "iki_adim" | "hata"> {
  if (TABAN == null) return "ok";
  const y = await fetch(`${TABAN}/v1/auth/login`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, sifre, ...(kod ? { kod } : {}) }) });
  if (!y.ok) return "hata";
  const g = (await y.json()) as { token?: string; iki_adim_gerekli?: boolean };
  if (g.iki_adim_gerekli) return "iki_adim";
  if (!g.token) return "hata";
  if (localStorage.getItem("pvq_token") !== g.token) { oturumNesli++; isitildi.clear(); oturumJetonlari.clear(); bellekBosalt(); }   // T4.4: başka jetonla giriş de oturum sınırıdır (arada cikis() çağrılmamış olsa bile)
  // T4.5 (D07-03): depoda BAŞKA kimliğin oturumu duruyorsa (öteki sekmede açık kalmış) onun seçimi ve görüntüleme işareti yeni oturuma taşınmaz
  if (jetonKimligi(depoJetonu()) !== jetonKimligi(g.token)) { localStorage.removeItem("pvq_plant"); localStorage.removeItem("pvq_portfoy"); localStorage.removeItem("pvq_temsil"); }
  localStorage.setItem("pvq_token", g.token);
  sekmeKimligi = jetonKimligi(g.token);   // bu sekme artık yeni oturumun sekmesi (öteki sekmeler `storage` olayı ya da ilk doğrulamada öğrenir)
  return "ok";
}

/** T4.4: 401 yalnız isteği ATAN oturumu düşürür. Yanıt geldiğinde jeton değişmişse (çıkış + başka kullanıcının girişi, ya da jeton yenileme)
 *  eski isteğin 401'i yeni oturumu kapatamaz. */
function oturumDustu(jeton: string | null): void {
  let simdiki: string | null = null; try { simdiki = localStorage.getItem("pvq_token"); } catch { /* depo yok */ }
  // Aynı oturumun kayan yenilemeyle (oturumYenile) değişmiş ÖNCEKİ jetonu da bu oturuma aittir: onun 401'i eskisi gibi girişe düşürür.
  if (simdiki !== jeton && !(jeton !== null && oturumJetonlari.has(jeton))) return;
  cikis(); oturumDusunce?.();
}
const oturumJetonlari = new Set<string>();   // bu oturumda yenilemeyle bırakılmış jetonlar (çıkışta / başka jetonla girişte boşalır)
/** T4.4: oturum kapandı kanalı — App santral seçimini ve listesini bununla sıfırlar (gönüllü çıkış, 401 düşüşü ve her cikis() çağrısı aynı yoldan). */
const oturumKanal = kanal();
export const oturumKapaninca = oturumKanal.dinle;

/** T4.5: sekmenin YEREL oturum durumu kapanır — oturumu başka sekme değiştirdiğinde (oturumDogrula). cikis() ile aynı yerel temizlik (bayat
 *  yenilemeler, ısıtma kaydı, yenilenmiş jeton kümesi, bellek, uçuştaki GET kayıtları; oturum nesli artar → yoldaki yanıtlar teslim edilmez);
 *  ortak depoya DOKUNMAZ: oradaki jeton ve seçim yeni oturumundur. */
function yerelKapat(): void {
  bayatlar.clear(); bayatYay(); for (const z of bayatZamanlayici.values()) window.clearTimeout(z); bayatZamanlayici.clear();
  oturumNesli++; isitildi.clear(); oturumJetonlari.clear();
  bellekBosalt();
}
export function cikis(): void {
  bayatlar.clear(); bayatYay(); for (const z of bayatZamanlayici.values()) window.clearTimeout(z); bayatZamanlayici.clear();   // 18.11: bekleyen bayat yenilemeleri hesapla birlikte düşer
  // T4.5 (D07-03): ortak anahtarlar YALNIZ bu sekmenin oturumuna aitse silinir. Başka sekme arada başka kullanıcıyla girdiyse (bu sekme henüz
  // fark etmeden çıkışa basıldı ya da eski isteğin 401'i geldi) depodaki jeton ve seçim YENİ oturumundur: silinmez, yalnız bu sekme kapanır.
  const benim = TABAN == null || sekmeKimligi === null || jetonKimligi(depoJetonu()) === sekmeKimligi;
  if (benim) {
    localStorage.removeItem("pvq_token");
    localStorage.removeItem("pvq_temsil");   // 26.10 denetim-2: görüntüleme işareti oturumla birlikte gider (süresi dolan temsil sonraki girişte şerit bırakmasın)
    // T4.4 (D07-02): kullanıcıya bağlı SEÇİM de oturumla gider — sonraki kullanıcı önceki kuruluşun santral / portföy kimliğiyle istek atmasın
    localStorage.removeItem("pvq_plant"); localStorage.removeItem("pvq_portfoy");
  }
  sekmeKimligi = null;   // sekmede oturum kalmadı; depoda başka oturum varsa ilk doğrulamada (odak, görünürlük, istek) devralınır
  oturumNesli++; isitildi.clear(); oturumJetonlari.clear();
  bellekBosalt();   // v2.325: hesap sınırı — sonraki oturum önceki hesabın verisini bellekte bulmasın; T4.4: uçuştaki GET kayıtları da düşer
  oturumKanal.yay();
}

/** T4.5 (D07-03): sekme kimliği doğrulamasının tetikleyicileri. `storage` olayı görünür / arka plandaki sekmeye hemen haber verir; uyuyan
 *  (dondurulmuş) sekme ve geçmişten (bfcache) dönen sayfa olayı KAÇIRIR — bu yüzden görünürlük, uyanış, odak ve pageshow da doğrular.
 *  Hiçbiri gelmezse bile her ağ çağrısı (ag) ve her seçim yazımı (secimYaz) kendi doğrulamasını yapar. Örnek kipte oturum yoktur. */
if (TABAN != null && typeof window !== "undefined" && typeof window.addEventListener === "function") {
  const dogrula = () => { oturumDogrula(); };
  window.addEventListener("storage", (e) => { if (e.key === null || e.key === "pvq_token") oturumDogrula(); });
  window.addEventListener("focus", dogrula); window.addEventListener("pageshow", dogrula); window.addEventListener("popstate", dogrula);
  if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") oturumDogrula(); });
    document.addEventListener("resume", dogrula);
  }
}

/** v2.88: SCADA onizleme yaniti — apps/api/main.py v2.87 ile birebir. */
export interface ScadaOnizleme {
  file_format: { encoding: string; delimiter: string; decimal: string;
                 header_row: number; sheet_name: string | null;
                 n_preview_rows: number; confidence: number };
  mapping: { timestamp: string; power: string | null; energy: string | null;
             poa_irradiance: string | null; temp_ambient: string | null;
             temp_module: string | null; wind_speed: string | null;
             ghi: string | null; confidence: Record<string, number> };
  unmapped_columns: string[];
  sample_rows: { columns: string[]; rows: (string | null)[][] };
  matched_template: string | null;
  notes: string[];
  onerilen_tz: string;
  /** T4.5-B (D06-03): aynı dosya kaydedilirse ne olacağı — sunucu YAZMADAN hesaplar. Hesaplanamadıysa null ve nedeni `karar_notu`. */
  karar?: ScadaKarar | null;
  karar_notu?: string | null;
}

/** v2.89: kayit yaniti — apps/api/main.py v2.87 /scada ucu ile birebir. */
export interface ScadaKayit {
  batch_id: string;
  n_satir: number;
  /** T4.5-B (D06-03): uygulanan karar — eklenen, değişen, aynı kalan, korunan, alınmayan saat sayıları ve nedenleri. */
  karar?: ScadaKarar;
  report: { n_rows_read: number; n_rows_valid: number;
            flag_counts: Record<string, number>; gap_hours: number;
            gap_periods: [string, string][];
            coverage_start: string | null; coverage_end: string | null;
            warnings: string[] };
  transform: { source_timezone: string | null; power_unit: string;
               irradiance_unit: string | null;
               irradiance_unit_source: string | null;
               timestep_minutes: number; energy_to_power: boolean;
               energy_cumulative: boolean };
}

/** v2.91: otomatik esleme reddi — sihirbazi kuran yapilandirilmis 422. */
export interface EslemeVerisi {
  tur: "esleme";
  columns: string[];
  sample_rows: { columns: string[]; rows: (string | null)[][] };
  file_format: ScadaOnizleme["file_format"];
}
export class EslemeHatasi extends Error {
  veri: EslemeVerisi;
  constructor(veri: EslemeVerisi) { super("esleme reddi"); this.veri = veri; }
}

/** v2.363: cihaz/invertör bazlı dosya freni — panel "Topla/Ortala" seçimi sunar. */
export interface CihazBazliVerisi { tur: "cihaz_bazli"; satir: number; damga: number; oran: number; mesaj: string; oneri?: "sum" | "mean" /* v2.373: kopya mükerrerde mean */ }
export class CihazBazliHatasi extends Error {
  veri: CihazBazliVerisi;
  constructor(veri: CihazBazliVerisi) { super(veri.mesaj); this.veri = veri; }
}

/** v2.94: gecmis kosu satiri — /runs ucu ile birebir. */
export interface KosuSatiri { run_at: string; mode: string; model: string;
  /** v2.273: bant kaynağı — gefs (n üye) ya da model */
  bant?: { kaynak: string; uye?: number; not?: string } | null;
  /** v2.274: sapma katmanı — aktifse oran_genel (ör. 0,95 = tahmin %5 yüksek kalıyordu) */
  sapma?: { aktif: boolean; neden?: string | null; oran_genel?: number; n_gun?: number } | null;
  /** G2-08 (16.12): bandın (P10–P90) ve P50'nin koşu anından itibaren gerçek ufku, saat; bant yoksa null */
  bant_ufuk_saat?: number | null;
  tahmin_ufuk_saat?: number | null;
  /** v2.276: koşu türü — 'gun_ici' (öğle/ikindi güncellemesi) | null (sabah) */
  etiket?: string | null;
  /** G2-04 (16.12): uygulanan katmana göre dürüst bant yöntemi metni; konformal_durumu: uygulanmadi | artefakt_k3 | gece_qhat */
  bant_yontemi?: string | null;
  konformal_durumu?: string | null;
}
/** v2.240 — zil kapısı satırı (apps/api alarmlar ile birebir). */
export interface AlarmSatiri {
  id: string; kural: string; siddet: string; mesaj: string; zaman: string;
  /** v2.265: okundu/atama */
  okundu?: boolean; okuyan?: string | null; okunma?: string | null; atanan_id?: string | null; atanan?: string | null;
}

/** v2.88: dosyali POST — getir'in 401 sozlesmesinin aynisi. 4xx'te sunucunun
 *  detail mesaji Error olur (422 esleme reddi UI'da durustce okunur). */
async function dosyaGonder<T>(yol: string, dosya: File,
                              alanlar?: Record<string, string>): Promise<T> {
  const jeton = localStorage.getItem("pvq_token");
  const veri = new FormData();
  veri.append("dosya", dosya);
  if (alanlar)
    for (const [k, v] of Object.entries(alanlar)) veri.append(k, v);
  const y = await ag(`${TABAN}${yol}`, {
    method: "POST", body: veri,
    headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
  if (y.status === 401) {
    oturumDustu(jeton);
    return new Promise<T>(() => {});   // v2.84 sozlesmesi: sessiz dusus
  }
  if (!y.ok) {
    let mesaj = `${y.status} ${yol}`;
    let esleme: EslemeHatasi | CihazBazliHatasi | null = null;
    try {
      const g = (await y.json()) as { detail?: unknown };
      const d = g.detail;
      if (d && typeof d === "object" && (d as { tur?: string }).tur === "esleme")
        esleme = new EslemeHatasi(d as EslemeVerisi);   // v2.91
      else if (d && typeof d === "object" && (d as { tur?: string }).tur === "cihaz_bazli")
        esleme = new CihazBazliHatasi(d as CihazBazliVerisi);   // v2.363
      else mesaj = detayMesaji(d, mesaj);
    } catch { /* govde yoksa durum kodu kalir */ }
    if (esleme) throw esleme;
    throw new Error(mesaj);
  }
  // v2.565 inceleme: dosyalı yazma da GET belleğini düşürür (gonder ile aynı sözleşme). Eski kusur: yükleme
  // sonrası sayfanın kendi yenilemesi 60 sn boyunca bellekten dönüyor, kullanıcı yüklediğinin sonucunu göremiyordu.
  // Önizleme ucu veri yazmaz; belleğe dokunmaz.
  if (!yol.endsWith("/preview")) bellekBosalt();
  return (await y.json()) as T;
}

/** /summary yaniti — apps/api/main.py v2.74-A ile birebir. */
interface OzetYanit {
  plant: { id: string; name: string; capacity_kwp: number;
           ac_limit_kw: number | null; lat: number; lon: number; tz: string;
           tilt: number | null; azimuth: number | null;
           panel_tech: string | null };
  mode: "A" | "B" | "C" | null; sapma_pct: number | null;
  anlati: string | null; bugun_kwh: number | null; yarin_kwh: number | null;
  yarin_hava: string; hafta_mwh: number | null; model_alt: string;
  kalibrasyon_tarihi: string | null;
  hava: { gun: string; derece: number; kwhm2: number }[];
  gunler: { etiket: string; mwh: number | null }[];
  gunler_kapsam?: import("./types").GunKapsami[];   // Paket 7 (T-02): gunler ile aynı sırada
  bugun_kapsam?: import("./types").GunKapsami | null; yarin_kapsam?: import("./types").GunKapsami | null;   // Paket 7 (T-02)
  hafta_kapsam?: { gun: number; tam: number; kismi: number; veri_yok: number } | null;
  saglik: { son_scada: string | null; islenen_saat: number; anomali: number;
            veri_durumu?: { kod: string; nitelik: string; etiket: string; yas_saat: number | null } | null;   // v2.605 (F4-K)
            olcum_kaynagi?: { kaynak_kod?: string | null; kaynak_ad?: string | null; kaynak_etiket?: string | null } | null };   // YH-003: fiilî ölçüm kaynağı (eski sunucuda yok)
  aylik: { ay: string; mwh: number | null; saglam_saat: number | null;
           kapsam_pct: number | null;
           /* v2.205: ay TAM kapsanmadan API null gonderir */
           beklenti_mwh?: number | null }[];
  /** Faz 1 G1 (Ü-2): santral türü / veri türü beyanı + üst şerit rozeti (API `santral_sinifi`). */
  sinif?: (SantralSinifi & { rozet?: string | null }) | null;
}

const AYLAR_KISA_TR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz",
                       "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"];

/** '2026-06' -> 'Haz 26' (Streamlit'in aylik cubuk sesi). */
function ayEtiketi(ay: string): string {
  const [yil, ayNo] = ay.split("-");
  const ad = AYLAR_KISA_TR[Number(ayNo) - 1];
  return ad ? `${ad} ${yil.slice(2)}` : ay;
}

function trTarih(iso: string | null): string | null {
  return iso ? new Date(iso).toLocaleDateString("tr-TR",
    { day: "numeric", month: "short", year: "numeric" }) : null;
}

/** API yanitini UI sekline tasi. Sapma UI'da mutlak deger (%X,XX kalibi);
 *  egim/azimut null ise ornekteki 'varsayilan' sesi; kesinti_gun istemcide. */
function uyarlaOzet(g: OzetYanit): SantralOzeti {
  const sonScada = g.saglik.son_scada;
  const kesintiGun = sonScada
    ? Math.max(0, Math.floor((Date.now() - new Date(sonScada).getTime()) / 86400000))
    : null;
  return {
    ad: g.plant.name, kapasite_kwp: g.plant.capacity_kwp,
    ac_tavani_kw: g.plant.ac_limit_kw,
    lat: g.plant.lat, lon: g.plant.lon, tz: g.plant.tz,
    egim_azimut: g.plant.tilt !== null && g.plant.azimuth !== null
      ? `${g.plant.tilt}° / ${g.plant.azimuth}°`
      : "20° / 180° (varsayılan)",
    mod: g.mode, model_adi: g.model_alt || "—",
    sapma_pct: g.sapma_pct !== null ? Math.abs(g.sapma_pct) : null,
    son_kalibrasyon: trTarih(g.kalibrasyon_tarihi),
    saatlik_mape: null, son_kosu: null,
    bugun_kwh: g.bugun_kwh, yarin_kwh: g.yarin_kwh, hafta_mwh: g.hafta_mwh,
    bugun_kapsam: g.bugun_kapsam ?? null, yarin_kapsam: g.yarin_kapsam ?? null, hafta_kapsam: g.hafta_kapsam ?? null,   // Paket 7 (T-02)
    anlati: g.anlati ?? "",
    hava: g.hava.map((h) => ({ etiket: h.gun, sicaklik: h.derece,
                               isinim: h.kwhm2 })),
    // Paket 7 (T-02): mwh null GEÇİRİLİR — gündüz verisi olmayan gün «0,0 MWh» değil «—» okunur (eskiden ?? 0 sıfıra çeviriyordu)
    gunler: g.gunler.map((x, i) => ({ etiket: x.etiket, mwh: x.mwh, kapsam: g.gunler_kapsam?.[i] ?? null })),
    // v2.316: mwh null GEÇİRİLİR — rapor doğrulaması dersi: buradaki ?? 0,
    // API dürüst boşluk gönderse bile onu "0,0 MWh" ölçümüne çeviriyordu.
    aylik: g.aylik.map((a) => ({ ay: ayEtiketi(a.ay), mwh: a.mwh,
      saglam_saat: a.saglam_saat ?? 0, kapsam_pct: a.kapsam_pct ?? 0,
      // v2.205: beklenti 0'a INDIRGENMEZ — null durust yokluktur (imlec yok)
      beklenti_mwh: a.beklenti_mwh ?? null })),
    saglik: { son_scada: trTarih(sonScada), son_scada_iso: sonScada ?? null, kesinti_gun: kesintiGun,   // G2 Y-2: ham ISO da taşınır
              islenen_saat: g.saglik.islenen_saat, anomali: g.saglik.anomali,
              veri_durumu: g.saglik.veri_durumu ?? null,   // v2.605 (F4-K): tazelik rozeti API sözlüğünden (uydurulmaz)
              olcum_kaynagi: g.saglik.olcum_kaynagi ?? null },   // YH-003: serinin fiilî kaynağı sunucudan (uydurulmaz; yoksa ekran «ölçüm» yazar)
    sinif: g.sinif ?? null,   // E QA İ-K12-2 (23.11): /summary.sinif aktarılmıyordu → Kabuk «KAMU REFERANS / SANAL TEST» rozeti hiç çizilmiyordu
  };
}

/** v2.147: kapinin bulgusu — kod (D1..D18/R1..R2), seviye, mesaj, beklenen/bulunan. */
export interface DenetimBulgusu {
  kod: string; seviye: "hata" | "uyari";
  mesaj: string; beklenen?: string; bulunan?: string;
}
export class RaporDenetimHata extends Error {
  bulgular: DenetimBulgusu[];
  constructor(mesaj: string, bulgular: DenetimBulgusu[]) {
    super(mesaj); this.bulgular = bulgular;
  }
}

export const api = {
  /** v2.88: SCADA onizleme — dosyayi kapiya tasir, yaniti OLDUGU GIBI doner
   *  (yorum UI'nin isi degil; icat yok). Ornek kipte kapi yok — durust hata. */
  scadaOnizleme: async (p: string, dosya: File): Promise<ScadaOnizleme> => {
    if (TABAN == null) throw new Error(
      "Örnek kipte dosya kapısı yok — VITE_API_URL tanımlı değil.");
    return dosyaGonder<ScadaOnizleme>(`/v1/plants/${p}/scada/preview`, dosya);
  },
  /** v2.89: onayli kayit — dosya + santral kaydindan gelen tz. Karne
   *  yanitta doner; UI oldugu gibi gosterir (yorum yok, icat yok). */
  scadaYukle: async (p: string, dosya: File, tz: string | null,
                     esleme?: Record<string, string>,
                     tekrar?: "sum" | "mean" /* v2.363: cihaz bazlı dosyada birleşim */): Promise<ScadaKayit> => {
    if (TABAN == null) throw new Error(
      "Örnek kipte dosya kapısı yok — VITE_API_URL tanımlı değil.");
    const alanlar: Record<string, string> = {};
    if (tz) alanlar.source_timezone = tz;   // v2.91: bos -> santral tz (sunucu)
    if (tekrar) alanlar.duplicate_policy = tekrar;
    if (esleme)
      for (const [k, v] of Object.entries(esleme))
        if (v) alanlar["map_" + k] = v;     // v2.91: sihirbaz kararlari
    return dosyaGonder<ScadaKayit>(`/v1/plants/${p}/scada`, dosya, alanlar);
  },
  /** v2.93: taze tahmin kosusu — es zamanli, 10-20 sn surer. */
  tahminKos: async (p: string): Promise<{ run_id: string }> => {
    if (TABAN == null) throw new Error(
      "Örnek kipte koşu tetiklenmez — VITE_API_URL tanımlı değil.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/forecast/run`, {
      method: "POST",
      headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) {
      oturumDustu(jeton);
      return new Promise(() => {});   // v2.84 sozlesmesi
    }
    if (!y.ok) {
      let mesaj = `${y.status} kosu`;
      try {
        const g = (await y.json()) as { detail?: unknown };
        if (typeof g.detail === "string") mesaj = g.detail;
      } catch { /* govde yoksa kod kalir */ }
      throw new Error(mesaj);
    }
    return (await y.json()) as { run_id: string };
  },
  /** v2.94: gecmis kosular — ornek kipte sayfanin eski sabit listesi doner. */
  kosular: async (p: string): Promise<KosuSatiri[]> => {
    if (TABAN == null) return [
      { run_at: "2026-07-30T12:58:00", mode: "C", model: "hybrid_residual" },
      { run_at: "2026-07-30T00:42:00", mode: "C", model: "hybrid_residual" },
      { run_at: "2026-07-30T00:30:00", mode: "C", model: "hybrid_residual" },
      { run_at: "2026-07-29T20:27:00", mode: "C", model: "hybrid_residual" },
      { run_at: "2026-07-28T21:49:00", mode: "B", model: "barhdadi_bennis" },
    ];
    return getir<KosuSatiri[]>(`/v1/plants/${p}/runs`);
  },
  /** v2.94: rapor indir — blob + Content-Disposition adi; 401 sozlesmesi ayni.
      v2.147 (Adim 4): 422 yapilandirilmis govde (mesaj+bulgular) tipli hataya
      cevrilir; SPA denetim bulgularini kullaniciya gosterir. */
  raporIndir: async (p: string, fmt: "xlsx" | "json"): Promise<void> => {   // Rapor Faz 0 (R1): «pdf» ve «pdf16» kapandı (uç 410)
    if (TABAN == null) throw new Error(
      "Örnek kipte rapor üretimi yok — VITE_API_URL tanımlı değil.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/report?fmt=${fmt}`, {
      headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) {
      oturumDustu(jeton);
      return new Promise<void>(() => {});   // v2.84 sozlesmesi
    }
    if (!y.ok) {
      let mesaj = `${y.status} rapor`;
      try {
        const g = (await y.json()) as { detail?: unknown };
        if (typeof g.detail === "string") mesaj = g.detail;
        else if (g.detail && typeof g.detail === "object") {
          const d = g.detail as { mesaj?: string; bulgular?: DenetimBulgusu[] };
          if (Array.isArray(d.bulgular))
            throw new RaporDenetimHata(d.mesaj ?? "denetim geçemedi", d.bulgular);
          if (d.mesaj) mesaj = d.mesaj;
        }
      } catch (h) {
        if (h instanceof RaporDenetimHata) throw h;
        /* govde yoksa kod kalir */
      }
      throw new Error(mesaj);
    }
    const cd = y.headers.get("Content-Disposition") ?? "";
    const es = /filename="([^"]+)"/.exec(cd);
    const ad = es ? es[1] : `PVQuant_rapor.${fmt}`;
    const url = URL.createObjectURL(await y.blob());
    const a = document.createElement("a");
    a.href = url; a.download = ad; a.click();
    URL.revokeObjectURL(url);
  },
  /** v2.351: JSON raporunu indirmeden panelde önizlemek için — aynı uç
      (?fmt=json), aynı 401 sözleşmesi; blob yerine çözümlenmiş gövde döner.
      Her çağrı sunucuda yeni rapor kimliği üretir (report_log izi) — bilinçli:
      önizleme de bir üretimdir. */
  raporJson: async (p: string): Promise<RaporJson> => {
    if (TABAN == null) throw new Error(
      "Örnek kipte rapor üretimi yok — VITE_API_URL tanımlı değil.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/report?fmt=json`, {
      headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) {
      oturumDustu(jeton);
      return new Promise<RaporJson>(() => {});
    }
    if (!y.ok) {
      let mesaj = `${y.status} rapor`;
      try {
        const g = (await y.json()) as { detail?: unknown };
        if (typeof g.detail === "string") mesaj = g.detail;
        else if (g.detail && typeof g.detail === "object") {
          const d = g.detail as { mesaj?: string };
          if (d.mesaj) mesaj = d.mesaj;
        }
      } catch { /* govde yoksa kod kalir */ }
      throw new Error(mesaj);
    }
    return (await y.json()) as RaporJson;
  },
  /** karne: gercek kapisi HENUZ yok — API tarafiyla birlikte dogana
   *  kadar ornekte kalir; var olmayan URL cagrilmaz (v2.73-A karari). */
  ozet: async (p: string): Promise<SantralOzeti> => {
    if (TABAN == null) return ornekOzet;
    return uyarlaOzet(await getir<OzetYanit>(`/v1/plants/${p}/summary`));
  },
  karne: async (p: string, gun = 60): Promise<Karne> => {
    if (TABAN == null) return ornekKarne;
    // v2.76: KPI'lar 0-24 kovasindan; grafik karsilastirmasi icin 24-72 de
    // cekilir ve gunluk birlesir (kapi kova basina calisir).
    // v2.230: gun parametresi kapida ZATEN vardi (1-365) — donem segmenti
    // icin istemciden gecirilir; varsayilan 60 (mockup H karari).
    // v2.568: «program» kovası (D-1 KGÜP kesimi öncesi son koşu) ayrı KPI — uzlaştırma maliyetini belirleyen program doğruluğu
    const [k0, k1, kp, kg] = await Promise.all([
      getir<Karne>(`/v1/plants/${p}/skill?bucket=0-24&gun=${gun}`),
      getir<Karne>(`/v1/plants/${p}/skill?bucket=24-72&gun=${gun}`),
      getir<Karne>(`/v1/plants/${p}/skill?bucket=program&gun=${gun}`).catch(() => null),
      getir<Karne>(`/v1/plants/${p}/skill?bucket=gun_ici&gun=${gun}`).catch(() => null),   // v2.569: gün içi güncelleme kovası ayrı satır
    ]);
    const ozet = (x: Karne | null) => x ? { wmape_ort: x.wmape_ort, gun_sayisi: x.gun_sayisi, naife_ustunluk_pct: x.naife_ustunluk_pct } : null;
    return { ...k0, gunluk: [...k0.gunluk, ...k1.gunluk, ...(kp?.gunluk ?? []), ...(kg?.gunluk ?? [])], program: ozet(kp), gun_ici: ozet(kg) };
  },
  /** v2.575 (Faz 1 F1-D): bağımsız doğrulama — gece işinin kayıtlı sonucu (≤36 sa) ya da anında hesap; örnek kipte temsili. */
  bagimsizDogrulama: async (p: string, gun = 30, kural: "program" | "gun_oncesi" = "program"): Promise<BagimsizDogrulama> => {
    if (TABAN == null) return { ...ornekBagimsiz, gun, meta: { ...ornekBagimsiz.meta, kural } } as BagimsizDogrulama;
    return getir<BagimsizDogrulama>(`/v1/plants/${p}/dogrulama/bagimsiz?gun=${gun}&kural=${kural}`);
  },
  /** v2.584 (Faz 2 F2-F): Finansal Etki Merkezi — gece işinin kayıtlı sonucu (≤36 sa) ya da anında hesap; örnek kipte temsili. */
  finansalEtki: async (p: string, donem?: string | null, uretim?: string | null, taze = false): Promise<FinansalEtki> => {
    if (TABAN == null) return ornekFinansalEtki(donem ?? "2026-10") as unknown as FinansalEtki;
    return getir<FinansalEtki>(finansalEtkiYolu(p, donem, uretim, taze));   // 18.11: yol tek yerde (bellekten ile birebir)
  },
  /** v2.584: pozisyon senaryosu (program | uretim | sabit MWh/saat) — kaydedilmez, «senaryo» damgalı. */
  /** T4.2: seçilen dönemin finansal etki kaydını (program ve senaryo yolu) belleğten düşür — dönem uyuşmazlığında yenileme ağa çıkar; sunucuda yeniden hesap tetiklenmez (taze=1 kullanılmaz). */
  finansalEtkiUnut: (p: string, donem: string | null, pozisyon: "program" | "uretim" | "sabit", uretim?: string | null): void => { const d = donem ?? null; bellekUnut(finansalEtkiYolu(p, d, uretim)); if (pozisyon !== "program") bellekUnut(finansalEtkiSenaryoYolu(p, d, pozisyon, null, uretim)); },
  finansalEtkiSenaryo: async (p: string, donem: string | null, pozisyon: "program" | "uretim" | "sabit", sabitMwh?: number | null, uretim?: string | null): Promise<FinansalEtki> => {
    if (TABAN == null) { const o = ornekFinansalEtki(donem ?? "2026-10") as unknown as FinansalEtki; return { ...o, kayitli: false, meta: { ...o.meta, senaryo: { pozisyon: { kaynak: pozisyon, sabit_mwh: sabitMwh ?? null }, etiket: pozisyon === "uretim" ? "üretildiği kadar satış" : pozisyon === "sabit" ? `sabit ${sabitMwh} MWh/saat` : "satış programa eşit", not: "Senaryo hesabı (örnek kip)." } } }; }
    return getir<FinansalEtki>(finansalEtkiSenaryoYolu(p, donem, pozisyon, sabitMwh, uretim));
  },
  /** v2.584: dönemin kayıtlı sürümleri ve varsayımları. */
  /** F1 (02.12.2026): mevzuat kural sicili (kod içi, sürümlü) + anlık görüntüler; örnek kipte yok (null) */
  kuralSicil: async (bas?: string | null, bit?: string | null): Promise<KuralSicil | null> => {   // F3 kabul: döneme yürürlük süzgeci sunucuda da (isteğe bağlı)
    if (TABAN == null) return null;
    const q = bas || bit ? `?${[bas ? `bas=${bas}` : null, bit ? `bit=${bit}` : null].filter(Boolean).join("&")}` : "";
    return getir<KuralSicil>(`/v1/kurallar/sicil${q}`);
  },
  /** F2 (02.12.2026): saatlik finansal risk (senaryo); örnek kipte temsili veri */
  finansRisk: async (p: string, gun = 3): Promise<FinansRisk | null> => {
    if (TABAN == null) return (await import("./ornek")).ornekFinansRisk(p);
    return getir<FinansRisk>(`/v1/plants/${p}/finans/risk?gun=${gun}`);
  },
  /** F3: kayıtlı sonucun girdi paketinden yeniden üretimi (yazmaz); örnek kipte null */
  finansalEtkiYenidenUretim: async (p: string, sonucId: string): Promise<YenidenUretim | null> => {
    if (TABAN == null) return null;
    return getir<YenidenUretim>(`/v1/plants/${p}/finansal-etki/${sonucId}/yeniden-uretim`);
  },
  /** T5-I: Mod C yönetim ekranı — YALNIZ OKUMA (yönetici). Örnek kipte null: örnek değer gerçek sonuç gibi gösterilmez. */
  modCYonetim: async (p: string): Promise<ModCYonetim | null> => {
    if (TABAN == null) return null;
    return getir<ModCYonetim>(`/v1/plants/${p}/mod-c/yonetim`);
  },
  /** T5-I: «Aktivasyon ön kontrolü» — her çağrıda sunucudan YENİDEN okunur (bellekteki yanıt kullanılmaz); hiçbir şey yazmaz. */
  modCOnKontrol: async (p: string): Promise<ModCOnKontrolYaniti | null> => {
    if (TABAN == null) return null;
    const yol = `/v1/plants/${p}/mod-c/on-kontrol`; bellekUnut(yol);
    return getir<ModCOnKontrolYaniti>(yol);
  },
  /** T5-I: «B'ye dönüş provası» — her çağrıda yeniden okunur; hiçbir ayar ya da kayıt değişmez. */
  modCDonusProvasi: async (p: string): Promise<ModCProvaYaniti | null> => {
    if (TABAN == null) return null;
    const yol = `/v1/plants/${p}/mod-c/donus-provasi`; bellekUnut(yol);
    return getir<ModCProvaYaniti>(yol);
  },
  /** F3: sayaç revizyon günlüğü; örnek kipte null */
  sayacRevizyonlar: async (p: string): Promise<SayacRevizyonlar | null> => {
    if (TABAN == null) return null;
    return getir<SayacRevizyonlar>(`/v1/plants/${p}/sayac/revizyonlar`);
  },
  finansalEtkiGecmis: async (p: string, donem: string | null): Promise<FinansalEtkiGecmis> => {
    if (TABAN == null) return { donem_kodu: donem ?? "2026-10", surumler: [] };
    return getir<FinansalEtkiGecmis>(`/v1/plants/${p}/finansal-etki/gecmis${donem ? `?donem=${encodeURIComponent(donem)}` : ""}`);
  },
  /** v2.584: portföy finansal etki (santral satırları + toplam); örnek kipte yok. */
  portfoyFinansalEtki: async (donem?: string | null): Promise<PortfoyFinansalEtki | null> => {
    if (TABAN == null) return null;
    return getir<PortfoyFinansalEtki>(portfoyFinansalEtkiYolu(donem));
  },
  alarmlar: async (p: string, n = 20): Promise<AlarmSatiri[]> => {
    if (TABAN == null) return [];
    return getir<AlarmSatiri[]>(`/v1/plants/${p}/alarmlar?n=${n}`);
  },
  /** v2.263: santral listesi ve portföy özeti. */
  santraller: async (): Promise<SantralKisa[]> => {
    if (TABAN == null) return [{ id: "ornek", name: "Konya GES", capacity_kwp: 4514, tz: "Europe/Istanbul" }];
    try { return await getir<SantralKisa[]>(`/v1/plants`); } catch { return []; }
  },
  /** 24.10: üçü de hatayı FIRLATIR — Portföy «sunucu hatası» ile «veri yok»u ayırır (canlıda /portfoy/tahmin 500
   *  dönerken sayfa «Henüz tahmin yok» yazıyordu). Örnek kipte null = veri yok. Tek çağıran: Portfoy.tsx. */
  portfoyTahmin: async (gun = 7): Promise<PortfoyTahmin | null> => {
    if (TABAN == null) return null;
    return getir<PortfoyTahmin>(`/v1/portfoy/tahmin?gun=${gun}`);
  },
  portfoyDsg: async (gun = 30, anahtar: DsgAnahtar = "sapma", grup?: string | null): Promise<PortfoyDsg | null> => {   // 29.10: üyelere dağıtım anahtarı; v2.539: grup
    if (TABAN == null) return null;
    return getir<PortfoyDsg>(dsgYolu(gun, anahtar, grup));
  },  portfoyKupst: async (gun = 30, anahtar: PortfoyAnahtar = "sapma"): Promise<PortfoyKupst | null> => {   // v2.511 (04 #14)
    if (TABAN == null) return null;
    return getir<PortfoyKupst>(kupstYolu(gun, anahtar));
  },

  portfoy: async (): Promise<Portfoy | null> => {
    if (TABAN == null) return null;
    return getir<Portfoy>(`/v1/portfoy`);
  },
  /** v2.270: Hakkında — veri kaynakları ve lisanslar. */
  hakkinda: async (): Promise<Hakkinda | null> => {
    if (TABAN == null) return null;
    try { return await getir<Hakkinda>(`/v1/hakkinda`); } catch { return null; }
  },
  /** v2.266: kısa ufuk persistansı. */
  nowcast: async (p: string): Promise<Nowcast | null> => {
    if (TABAN == null) return null;
    try { return await getir<Nowcast>(`/v1/plants/${p}/nowcast`); } catch { return null; }
  },
  /** v2.265: alarm okundu/atama, kullanıcılar, kural seçimi, damga. */
  alarmOkundu: (p: string, id: string): Promise<{ okundu: boolean }> => gonder(`/v1/plants/${p}/alarmlar/${id}/okundu`, "POST"),
  alarmAta: (p: string, id: string, kime: string | null): Promise<{ atandi: string | null }> => gonder(`/v1/plants/${p}/alarmlar/${id}/ata`, "POST", { kime }),
  kullanicilar: async (): Promise<Kullanici[]> => { if (TABAN == null) return []; try { return await getir<Kullanici[]>(`/v1/kullanicilar`); } catch { return []; } },
  alarmKurallari: async (p: string): Promise<AlarmKurallari | null> => {
    if (TABAN == null) return null;
    try { return await getir<AlarmKurallari>(`/v1/plants/${p}/alarm-kurallari`); } catch { return null; }
  },
  alarmKurallariAyarla: (p: string, kurallar: string[], esik: Record<string, number>, alicilar?: string[]): Promise<AlarmKurallari> =>
    gonder(`/v1/plants/${p}/alarm-kurallari`, "PUT", alicilar === undefined ? { kurallar, esik } : { kurallar, esik, alicilar }),   // v2.519: alıcılar yalnız verilince
  /** Damga: 304 → değişmedi (veri null). Ağ hatası fırlatır (çağıran geri çekilir). */
  damga: async (p: string, etag: string | null): Promise<{ etag: string | null; veri: Damga | null; degisti: boolean }> => {
    if (TABAN == null) return { etag: null, veri: null, degisti: false };
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/damga`, { headers: { ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}), ...(etag ? { "If-None-Match": etag } : {}) } });
    surumIsle(y.headers.get("x-pvq-yazilim"));   // 19.11 Bulgu 7 (inceleme): boşta duran sekme kaymayı 30 s'lik yoklamadan öğrenir (304'te de başlık var; middleware her yanıta yazar)
    if (y.status === 304) return { etag, veri: null, degisti: false };
    if (y.status === 401) { oturumDustu(jeton); return new Promise(() => {}); }
    if (!y.ok) throw new Error(`${y.status} damga`);
    return { etag: y.headers.get("ETag"), veri: (await y.json()) as Damga, degisti: true };
  },
  /** v2.264: dış erişim yönetimi (admin). */
  apiAnahtarlari: async (): Promise<{ anahtarlar: ApiAnahtar[]; kapsamlar: string[]; kapsam_aciklama?: Record<string, string> }> => {
    if (TABAN == null) return { anahtarlar: [], kapsamlar: ["tahmin:oku", "kgup:oku", "gerceklesen:oku", "alarm:oku", "rapor:indir", "santral:yaz"] };
    return getir(`/v1/api-anahtarlari`);
  },
  apiAnahtarUret: (ad: string, kapsamlar: string[], gecerlilik_gun: number | null): Promise<ApiAnahtarYeni> =>
    gonder(`/v1/api-anahtarlari`, "POST", { ad, kapsamlar, gecerlilik_gun }),
  apiAnahtarIptal: (id: string): Promise<{ iptal: boolean }> => gonder(`/v1/api-anahtarlari/${id}`, "DELETE"),
  webhooklar: async (): Promise<{ webhooklar: Webhook[] }> => {
    if (TABAN == null) return { webhooklar: [] };
    return getir(`/v1/webhooklar`);
  },
  webhookEkle: (url: string, plant_id: string | null): Promise<Webhook & { secret: string }> =>
    gonder(`/v1/webhooklar`, "POST", { url, plant_id, olaylar: ["tahmin.yeni", "alarm.yeni"] }),   // v2.519: yeni alıcılar alarm olayını da alır
  webhookSil: (id: string): Promise<{ silindi: boolean }> => gonder(`/v1/webhooklar/${id}`, "DELETE"),
  webhookDene: (id: string): Promise<{ durum: number; ok: boolean }> => gonder(`/v1/webhooklar/${id}/dene`, "POST"),
  /** v2.289: kuruluşlar arası paylaşım (kurmak admin; alınanları görmek herkese açık). */
  paylasimlar: async (): Promise<PaylasimListesi> => {
    if (TABAN == null) return { verilenler: [], alinanlar: [], izin_secenekleri: [] };
    return getir(`/v1/paylasimlar`);
  },
  paylasimEkle: (g: { plant_id: string; hedef_eposta: string; izinler: string[]; bitis: string | null; takma_ad: string | null }): Promise<{ id: string; hedef_kurulus: string }> =>
    gonder(`/v1/paylasimlar`, "POST", g),
  paylasimIptal: (id: string): Promise<{ iptal: boolean }> => gonder(`/v1/paylasimlar/${id}`, "DELETE"),
  paylasimVeri: (id: string, tur: string): Promise<PaylasilanVeri> => getir(`/v1/paylasimlar/${id}/veri?tur=${tur}`),
  /** v2.298: "veriniz sizindir" — ham SCADA CSV dökümü (blob indirme, rapor kalıbı). */
  scadaDisa: async (p: string, baslangic?: string, bitis?: string): Promise<void> => {
    if (TABAN == null) throw new Error("Örnek kipte dışa aktarma yok.");
    const jeton = localStorage.getItem("pvq_token");
    const q = [baslangic ? `baslangic=${baslangic}` : "", bitis ? `bitis=${bitis}` : ""].filter(Boolean).join("&");
    const y = await ag(`${TABAN}/v1/plants/${p}/scada/disa${q ? `?${q}` : ""}`,
      { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) throw new Error(`Dışa aktarma başarısız (${y.status}).`);
    const es = /filename="([^"]+)"/.exec(y.headers.get("Content-Disposition") ?? "");
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : "pvquant_scada.csv"; a.click(); URL.revokeObjectURL(url);
  },
  scadaSil: (p: string, baslangic: string, bitis: string): Promise<{ silinen_satir: number }> =>
    gonder(`/v1/plants/${p}/scada?baslangic=${baslangic}&bitis=${bitis}`, "DELETE"),
  /** v2.302: yeni santral bağlama — "Yakında" çipi gerçek oldu. */
  santralEkle: (g: { name: string; lat: number; lon: number; capacity_kwp: number;
    tilt?: number | null; azimuth?: number | null; panel_tech?: string; ac_limit_kw?: number | null;
    tz?: string /* v2.361: saat dilimi formdan — varsayılan sunucuda Europe/Istanbul */ }): Promise<{ id: string }> =>
    gonder(`/v1/plants`, "POST", g),
  /** v2.303: santral yaşam döngüsü — arşivle (silmez), arşivi listele, geri al (yalnız yönetici). */
  santralArsivle: (id: string): Promise<{ arsivlendi: boolean }> => gonder(`/v1/plants/${id}`, "DELETE"),
  santralArsivi: async (): Promise<{ santraller: { id: string; name: string; capacity_kwp: number }[] }> => {
    if (TABAN == null) return { santraller: [] };
    return getir(`/v1/plants-arsiv`);
  },
  santralGeriAl: (id: string): Promise<{ geri_alindi: boolean }> => gonder(`/v1/plants/${id}/geri-al`, "POST"),
  /** v2.301: gece işleri görünürlüğü. */
  isler: async (n?: number): Promise<Isler | null> => {   // P-1 (24.11): n verilirse ?n= (≤300); yoksa eski çağrı (60)
    if (TABAN == null) return null;
    try { return await getir<Isler>(n == null ? `/v1/isler` : `/v1/isler?n=${Math.max(1, Math.min(300, Math.trunc(n)))}`); } catch { return null; }
  },
  /** v2.300: kayan oturum — geçerli jetonla yenisi (rol/durum sunucudan taze). Sessiz: hata yutulur,
      401 zaten genel sözleşmeyle girişe düşürür.
      v2.355: yanıt artık hesap kimliğini de taşır (firma/rol/e-posta) — kabuk bunu çizer. */
  oturumYenile: async (): Promise<{ role: string; firma: string; email: string; iki_adim_kurulmali?: boolean } | null> => {
    if (TABAN == null) return null;
    const oturum = oturumNesli; const onceki = localStorage.getItem("pvq_token");
    try {
      const y = await gonder<{ token: string; role: string; firma: string; email: string; iki_adim_kurulmali?: boolean }>(`/v1/oturum/yenile`, "POST");
      // T4.4 (D07-02): yenileme yanıtı geldiğinde oturum değişmişse (çıkış + başka kullanıcının girişi) ESKİ kullanıcının jetonu YENİ oturumun
      // üzerine yazılmaz ve kimliği kabuğa verilmez.
      if (oturum !== oturumNesli) return null;
      // T4.5 (D07-03): başka sekme arada oturumu değiştirdiyse bu yanıt buraya hiç ulaşmaz (ag teslim etmez) — A'nın geç yenilemesi B'nin jetonunu ezemez.
      // Yenilenen jeton aynı hesabındır; sekme kimliği onunla eşitlenir (öteki sekmeler için kimlik değişmez: kullanıcı değişimi sayılmaz).
      if (y?.token) { if (onceki && onceki !== y.token) oturumJetonlari.add(onceki); localStorage.setItem("pvq_token", y.token); sekmeKimligi = jetonKimligi(y.token); }
      return y ? { role: y.role, firma: y.firma, email: y.email, iki_adim_kurulmali: !!y.iki_adim_kurulmali } : null;
    } catch { return null; /* ağ hatası: mevcut jetonla devam */ }
  },
  // 26.10 Faz 6 — kuruluş (yalnız yönetici)
  kurulusDenetim: (onceId?: number): Promise<{ kayitlar: DenetimKaydi[] }> => getir(`/v1/kurulus/denetim?limit=100${onceId ? `&once_id=${onceId}` : ""}`),
  kurulusAyarlar: (): Promise<KurulusAyarlar> => getir(`/v1/kurulus/ayarlar`),
  kurulusAyarGuncelle: (yonetici_2fa_zorunlu: boolean): Promise<KurulusAyarlar> => gonder(`/v1/kurulus/ayarlar`, "PUT", { yonetici_2fa_zorunlu }),
  /** v2.299: ekip yönetimi (yalnız yönetici) + kendi parolası (herkes). */
  takim: async (): Promise<{ uyeler: TakimUyesi[]; roller: string[] }> => {
    if (TABAN == null) return { uyeler: [], roller: [] };
    return getir(`/v1/takim`);
  },
  takimEkle: (email: string, rol: string): Promise<{ id: string; email: string; rol: string; gecici_parola: string }> =>
    gonder(`/v1/takim`, "POST", { email, rol }),
  /** v2.339: üyenin 2FA'sını yönetici sıfırlar (telefon+kurtarma kodu kaybı çıkışı). */
  takimIkiAdimSifirla: (id: string): Promise<{ tamam: boolean }> =>
    gonder(`/v1/takim/${id}/iki-adim-sifirla`, "POST"),
  takimGuncelle: (id: string, g: { rol?: string; aktif?: boolean }): Promise<{ tamam: boolean }> =>
    gonder(`/v1/takim/${id}`, "PUT", g),
  parolaDegistir: (eski: string, yeni: string): Promise<{ tamam: boolean }> =>
    gonder(`/v1/parola`, "POST", { eski, yeni }),

  // v2.338: iki adımlı doğrulama (kullanıcının kendi hesabı)
  ikiAdimDurum: (): Promise<{ aktif: boolean; kalan_kurtarma: number }> =>
    getir(`/v1/iki-adim`),
  ikiAdimBaslat: (): Promise<{ secret: string; otpauth_uri: string; qr_svg: string }> =>
    gonder(`/v1/iki-adim/baslat`, "POST"),
  ikiAdimDogrula: (kod: string): Promise<{ kurtarma_kodlari: string[] }> =>
    gonder(`/v1/iki-adim/dogrula`, "POST", { kod }),
  ikiAdimKapat: (kod: string): Promise<{ tamam: boolean }> =>
    gonder(`/v1/iki-adim/kapat`, "POST", { kod }),
  ikiAdimKurtarmaYenile: (kod: string): Promise<{ kurtarma_kodlari: string[] }> =>
    gonder(`/v1/iki-adim/kurtarma-yenile`, "POST", { kod }),
  /** v2.294: kamuya açık doğrulama karnesi — kimliksiz uç, jeton eklenmez (401 yönlendirmesi tetiklenmesin). */
  /** v2.328: vitrin "Karneni başlat" başvurusu — kamuya açık, jetonsuz. */
  /** v2.335: "şifremi unuttum" — jetonsuz kamu uçları; yanıt hesap varlığı sızdırmaz. */
  /** v2.339: postaAcik = sunucu mektup gönderebiliyor mu (hesap varlığı DEĞİL).
   *  false ise arayüz "gönderildi" DEMEZ — yoksa kullanıcı olmayan postayı bekler. */
  parolaSifirlaIstek: async (eposta: string): Promise<{ ok: boolean; postaAcik: boolean }> => {
    if (TABAN == null) return { ok: true, postaAcik: true };
    try {
      const y = await fetch(`${TABAN}/v1/parola-sifirla-istek`, { method: "POST",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ eposta }) });
      if (!y.ok) return { ok: false, postaAcik: false };
      const g = (await y.json()) as { posta_acik?: boolean };
      return { ok: true, postaAcik: g.posta_acik !== false };
    } catch { return { ok: false, postaAcik: false }; }
  },
  parolaSifirla: async (jeton: string, parola: string): Promise<{ tamam: boolean; neden?: string }> => {
    if (TABAN == null) return { tamam: true };
    try {
      const y = await fetch(`${TABAN}/v1/parola-sifirla`, { method: "POST",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jeton, parola }) });
      if (y.ok) return { tamam: true };
      const j = await y.json().catch(() => null);
      return { tamam: false, neden: typeof j?.detail === "string" ? j.detail : undefined };
    } catch { return { tamam: false, neden: "Sunucuya ulaşılamadı." }; }
  },
  vitrinBasvuru: async (g: { eposta: string; santral_adi?: string; kurulu_guc_kwp?: number;
    /** MKT01: toplayıcı / DSG / santral sahibi başvurusu — isteğe bağlı; eski gövde geçerli kalır */ kurulus_adi?: string; rol?: string; santral_sayisi?: number;
    /** 30.12.2026: fiyatlandırma sayfasından taşınan seçim — isteğe bağlı; sunucu sözlükle doğrular */ paket?: string; santral_turu?: string; api_ihtiyaci?: boolean; kaynak?: "fiyatlandirma" }): Promise<{ tamam: boolean; neden?: string; teyit?: boolean }> => {
    if (TABAN == null) return { tamam: true };
    try {
      const y = await fetch(`${TABAN}/v1/vitrin/basvuru`, { method: "POST",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(g) });
      if (y.ok) return { tamam: true };
      const d = (await y.json().catch(() => null)) as { detail?: unknown } | null;
      return { tamam: false, neden: typeof d?.detail === "string" ? d.detail : "Gönderilemedi — yeniden deneyin." };
    } catch { return { tamam: false, neden: "Ağ hatası — yeniden deneyin." }; }
  },
  /** v2.328: başvuru listesi (yalnız yönetici) + okundu işareti. */
  // 24.10 Faz 2: vitrin başvuruları platform yüzüne taşındı (api/yonetim.ts); müşteri uçları kaldırıldı.
  dogrulama: async (): Promise<Dogrulama | null> => {
    if (TABAN == null) return null;
    try { const y = await fetch(`${TABAN}/v1/dogrulama`); return y.ok ? (await y.json()) as Dogrulama : null; }
    catch { return null; }
  },
  /** OpenAPI sayfası adresi (gerçek kipte). */
  docsAdresi: (): string | null => (TABAN == null ? null : `${TABAN || ""}/docs`),
  /** v2.260: KGÜP önizleme (json) ve dosya indirme (csv, rapor kalıbı). */
  kgupOnizleme: async (p: string, gun?: string, kantil = "p50"): Promise<KgupOnizleme | null> => {
    if (TABAN == null) return null;
    try { return await getir<KgupOnizleme>(`/v1/plants/${p}/kgup?fmt=json&kantil=${kantil}${gun ? `&gun=${gun}` : ""}`); }
    catch (e) { if (hataDurumu(e) === 409) return null; throw e; }   // G1-C: 409 = program yok (boş durum); 422/5xx sayfaya çıkar, gizlenmez
  },
  /** v2.512: fmt "eak" → TPYS EAK.csv biçiminde EAK dosyası (ayrı ekran/servis; arşive yazılmaz) */
  kgupIndir: async (p: string, gun?: string, kantil = "p50", fmt: "csv" | "eak" = "csv"): Promise<void> => {
    if (TABAN == null) throw new Error("Örnek kipte KGÜP dosyası yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/kgup?kantil=${kantil}${gun ? `&gun=${gun}` : ""}${fmt === "eak" ? "&fmt=eak" : ""}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const cd = y.headers.get("Content-Disposition") ?? ""; const es = /filename="([^"]+)"/.exec(cd);
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : (fmt === "eak" ? "EAK.csv" : "KGUP.csv"); a.click(); URL.revokeObjectURL(url);
  },
  /** v2.502 (F-06): sürüm geçmişi; örnek kipte boş liste. */
  kgupSurumler: async (p: string, gun?: string): Promise<KgupSurum[]> => {
    if (TABAN == null) return [];
    try { return (await getir<{ surumler: KgupSurum[] }>(`/v1/plants/${p}/kgup/surumler${gun ? `?gun=${gun}` : ""}`)).surumler; } catch { return []; }
  },
  /** v2.503: müşterinin bildirdiği KGÜP dosyasını yükle (beyan; TPYS kabulü doğrulanmaz) → kayıt + kıyas. */
  kgupBildirilenYukle: async (p: string, gun: string, dosya: File): Promise<{ kayit: { surum: number; sha256: string; yeni: boolean; toplam_mwh: number }; kiyas: KgupKiyas }> => {
    if (TABAN == null) throw new Error("Örnek kipte yükleme yok.");
    const jeton = localStorage.getItem("pvq_token"); const fd = new FormData(); fd.append("dosya", dosya);
    const y = await ag(`${TABAN}/v1/plants/${p}/kgup/bildirilen?gun=${gun}`, { method: "POST", body: fd, headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    bellekBosalt();   // v2.565 inceleme: dosyalı yazma sonrası GET belleği düşer (gonder ile aynı sözleşme)
    return y.json();
  },
  /** 29.10 (v2.506): dışa aktarma biçimini müşterinin EPYS dosyasından öğren / sıfırla */
  kgupSablonOgren: async (p: string, dosya: File): Promise<{ sablon: NonNullable<KgupOnizleme["sablon"]>; eslesme: Record<string, string>; eslesmeyen: string[]; uyarilar: string[] }> => {
    if (TABAN == null) throw new Error("Örnek kipte yükleme yok.");
    const jeton = localStorage.getItem("pvq_token"); const fd = new FormData(); fd.append("dosya", dosya);
    const y = await ag(`${TABAN}/v1/plants/${p}/kgup/sablon`, { method: "POST", body: fd, headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    bellekBosalt();   // v2.565 inceleme: dosyalı yazma sonrası GET belleği düşer (gonder ile aynı sözleşme)
    return y.json();
  },
  kgupSablonSifirla: (p: string): Promise<{ sablon: NonNullable<KgupOnizleme["sablon"]> }> => gonder(`/v1/plants/${p}/kgup/sablon`, "DELETE"),
  /** v2.522 (P2b-1): EPİAŞ uzlaştırma bildirimiyle mutabakat — dönem listesi + seçili dönemin kalem tablosu */
  mutabakat: (p: string, donem?: string | null, surum?: string | null, uretim?: string | null): Promise<MutabakatOzet> => getir<MutabakatOzet>(mutabakatYolu(p, donem, surum, uretim)),   // v2.526: uretim scada | sayac; 18.11: yol tek yerde (bellekten ile birebir)
  /** v2.522: EPYS «Uzlaştırma Bildirimi» dosyasını yükle (CSV/XLSX; dönem ve sürüm boşsa dosyadan okunur) */
  /** v2.528 (P10, ENV-F04): uzlaştırma kuralı ve parametre sürüm tablosu — panelde de görünür (Hakkında) */
  kurallar: (segment?: string | null): Promise<KuralTablosu> => getir<KuralTablosu>(`/v1/kurallar${segment ? `?segment=${segment}` : ""}`),
  /** v2.527 (P2b-2): EPYS saatlik detayı — kıyas, yükleme, CSV */
  saatlikKiyas: (p: string, donem?: string | null, uretim?: string | null): Promise<SaatlikKiyas> => getir<SaatlikKiyas>(saatlikKiyasYolu(p, donem, uretim)),
  saatlikYukle: async (p: string, dosya: File, donem?: string | null): Promise<SaatlikYuklemeYanit> => {
    if (TABAN == null) throw new Error("Örnek kipte yükleme yok.");
    const jeton = localStorage.getItem("pvq_token"); const fd = new FormData(); fd.append("dosya", dosya);
    const y = await ag(`${TABAN}/v1/plants/${p}/mutabakat/saatlik${donem ? `?donem=${donem}` : ""}`, { method: "POST", body: fd, headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<SaatlikYuklemeYanit>(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    bellekBosalt();   // v2.565 inceleme: dosyalı yazma sonrası GET belleği düşer (gonder ile aynı sözleşme)
    return (await y.json()) as SaatlikYuklemeYanit; },
  saatlikKiyasIndir: async (p: string, donem: string, uretim?: string | null): Promise<void> => {
    if (TABAN == null) throw new Error("Örnek kipte indirme yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/mutabakat/saatlik?donem=${donem}&fmt=csv${uretim ? `&uretim=${uretim}` : ""}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const cd = y.headers.get("Content-Disposition") ?? ""; const es = /filename="([^"]+)"/.exec(cd);
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : `saatlik_kiyas_${donem}.csv`; a.click(); URL.revokeObjectURL(url); },
  mutabakatYukle: async (p: string, dosya: File, donem?: string | null, surum?: string | null): Promise<MutabakatYukleme> => {
    if (TABAN == null) throw new Error("Örnek kipte yükleme yok.");
    const jeton = localStorage.getItem("pvq_token"); const fd = new FormData(); fd.append("dosya", dosya);
    const q = [donem ? `donem=${donem}` : "", surum ? `surum=${surum}` : ""].filter(Boolean).join("&");
    const y = await ag(`${TABAN}/v1/plants/${p}/mutabakat${q ? `?${q}` : ""}`, { method: "POST", body: fd, headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    bellekBosalt();   // v2.565 inceleme: dosyalı yazma sonrası GET belleği düşer (gonder ile aynı sözleşme)
    return y.json();
  },
  /** v2.523 (P4a): sayaç izleme — geliş beklentisi, SCADA ↔ sayaç farkı, yüklemeler, lisanssız SCADA durumu */
  sayac: (p: string, gun = 30): Promise<SayacOzet> => getir<SayacOzet>(`/v1/plants/${p}/sayac?gun=${gun}`),
  sayacAyar: (p: string, g: SayacAyar): Promise<SayacOzet> => gonder(`/v1/plants/${p}/sayac-ayar`, "PUT", g),
  /** v2.523: OSOS / MASS / EPYS sayaç dışa aktarımını yükle (CSV/XLSX) */
  sayacYukle: async (p: string, dosya: File, kaynak: SayacKaynak): Promise<SayacYuklemeYanit> => {
    if (TABAN == null) throw new Error("Örnek kipte yükleme yok.");
    const jeton = localStorage.getItem("pvq_token"); const fd = new FormData(); fd.append("dosya", dosya);
    const y = await ag(`${TABAN}/v1/plants/${p}/sayac?kaynak=${kaynak}`, { method: "POST", body: fd, headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    bellekBosalt();   // v2.565 inceleme: dosyalı yazma sonrası GET belleği düşer (gonder ile aynı sözleşme)
    return y.json();
  },
  /** v2.554 (S4): IEC 104 nokta tablosu CSV (ioa, alan, carpan[, ad][, tip]) → beyana */
  veriYoluNoktaTablosu: async (p: string, dosya: File): Promise<{ n: number; alanlar: string[]; tablo: { ioa: number; alan: string; carpan: number; ad: string | null }[] }> => {
    if (TABAN == null) throw new Error("Örnek kipte yükleme yok.");
    const jeton = localStorage.getItem("pvq_token"); const fd = new FormData(); fd.append("dosya", dosya);
    const y = await ag(`${TABAN}/v1/plants/${p}/veri-yolu/iec104-nokta-tablosu`, { method: "POST", body: fd, headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    bellekBosalt();   // v2.565 inceleme: dosyalı yazma sonrası GET belleği düşer (gonder ile aynı sözleşme)
    return y.json();
  },
  /** v2.523: günlük SCADA ↔ sayaç tablosu (CSV) */
  sayacIndir: async (p: string, gun = 30): Promise<void> => {
    if (TABAN == null) throw new Error("Örnek kipte indirme yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/sayac.csv?gun=${gun}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const b = await y.blob(); const u = URL.createObjectURL(b); const a = document.createElement("a"); a.href = u; a.download = `pvquant_sayac_scada_${gun}g.csv`; a.click(); URL.revokeObjectURL(u);
  },
  /** v2.525 (raporlama): dönem raporu — önizleme (JSON) ve HTML indirme; donem YYYY-MM | YYYY-QN | YYYY */
  raporDonem: (p: string, donem: string): Promise<RaporDonemVeri> => getir<RaporDonemVeri>(`/v1/plants/${p}/rapor-donem?donem=${donem}&fmt=json`),
  raporDonemIndir: async (p: string, donem: string): Promise<void> => {
    if (TABAN == null) throw new Error("Örnek kipte rapor üretimi yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/rapor-donem?donem=${donem}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const cd = y.headers.get("Content-Disposition") ?? ""; const es = /filename="([^"]+)"/.exec(cd);
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : `donem_raporu_${donem}.html`; a.click(); URL.revokeObjectURL(url);
  },
  raporGonderim: (p: string): Promise<RaporGonderim> => getir<RaporGonderim>(`/v1/plants/${p}/rapor-gonderim`),
  raporGonderimAyarla: (p: string, g: { aktif?: boolean; gun?: number; alicilar?: string[] }): Promise<RaporGonderim> => gonder(`/v1/plants/${p}/rapor-gonderim`, "PUT", g),
  raporGonderimDene: (p: string, donem?: string | null): Promise<RaporGonderimSonuc> => gonder(`/v1/plants/${p}/rapor-gonderim/dene${donem ? `?donem=${donem}` : ""}`, "POST"),
  /** v2.522 (P2b, IH-036): DSG üye dağılımı belgesi (CSV) */
  portfoyDsgIndir: async (gun = 30, anahtar: DsgAnahtar = "sapma", grup?: string | null): Promise<void> => {   // v2.539: grup
    if (TABAN == null) throw new Error("Örnek kipte indirme yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/portfoy/dsg.csv?gun=${gun}&anahtar=${anahtar}${grup ? `&grup=${encodeURIComponent(grup)}` : ""}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const b = await y.blob(); const u = URL.createObjectURL(b); const a = document.createElement("a"); a.href = u; a.download = `pvquant_dsg_uye_dagilimi_${gun}g_${anahtar}.csv`; a.click(); URL.revokeObjectURL(u);
  },
  /** v2.507 (F-10): bugünün programı için revizyon önerisi */
  kgupRevizyon: async (p: string): Promise<KgupRevizyon | null> => {
    if (TABAN == null) return null;
    return getir<KgupRevizyon>(`/v1/plants/${p}/kgup/revizyon`);
  },
  /** v2.507: piyasa verisi bağlantısı (EPİAŞ kimliği, son fiyat, yön saati) */
  piyasaDurum: async (): Promise<PiyasaDurum | null> => {
    if (TABAN == null) return null;
    return getir<PiyasaDurum>(`/v1/piyasa/durum`);
  },
  /** v2.513 (04 #14): UEVÇB adayları — kuruluş adıyla EPİAŞ Şeffaflık araması; örnek kipte null */
  uevcbAra: async (kurulus: string): Promise<UevcbArama | null> => {
    if (TABAN == null) return null;
    return getir<UevcbArama>(`/v1/epias/uevcb-ara?kurulus=${encodeURIComponent(kurulus)}`);
  },
  kgupKiyas: async (p: string, gun: string): Promise<KgupKiyas | null> => {
    if (TABAN == null) return null;
    try { return await getir<KgupKiyas>(`/v1/plants/${p}/kgup/kiyas?gun=${gun}`); } catch { return null; }
  },
  /** v2.502: arşivdeki dosyayı bayt bayt indir. */
  kgupSurumIndir: async (p: string, surumId: string): Promise<void> => {
    if (TABAN == null) throw new Error("Örnek kipte arşiv yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/kgup/surumler/${surumId}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const cd = y.headers.get("Content-Disposition") ?? ""; const es = /filename="([^"]+)"/.exec(cd);
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : "KGUP.csv"; a.click(); URL.revokeObjectURL(url);
  },
  /** v2.275: toplayıcı/DSG çıktısı (csv|xlsx, saatlik|15 dk) — KGÜP indirme kalıbı. */
  toplayiciIndir: async (p: string, fmt: "csv" | "xlsx" = "csv", adim: 60 | 15 = 60, gun?: string): Promise<void> => {
    if (TABAN == null) throw new Error("Örnek kipte toplayıcı dosyası yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/toplayici?fmt=${fmt}&adim=${adim}${gun ? `&gun=${gun}` : ""}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const cd = y.headers.get("Content-Disposition") ?? ""; const es = /filename="([^"]+)"/.exec(cd);
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : `TOPLAYICI.${fmt}`; a.click(); URL.revokeObjectURL(url);
  },
  /** v2.281: kullanılabilirlik, kayıp ağacı, tarife, şablon raporlar. */
  kayipAyrisimi: async (p: string, gun = 30): Promise<KayipAyrisimi | null> => {   // v2.533 (P8a)
    if (TABAN == null) return null;
    try { return await getir<KayipAyrisimi>(`/v1/plants/${p}/kayip-ayrisimi?gun=${gun}`); } catch { return null; }
  },
  kullanilabilirlik: async (p: string, gun = 30): Promise<Kullanilabilirlik | null> => {
    if (TABAN == null) return null;
    try { return await getir<Kullanilabilirlik>(`/v1/plants/${p}/kullanilabilirlik?gun=${gun}`); } catch { return null; }
  },
  kayipAgaci: async (p: string): Promise<KayipAgaci | null> => {
    if (TABAN == null) return null;
    try { return yokIseNull(await getir<KayipAgaci>(`/v1/plants/${p}/kayip-agaci`)) ?? null; } catch { return null; }
  },
  kayipAgaciHesapla: (p: string): Promise<KayipAgaci> => gonder(`/v1/plants/${p}/kayip-agaci/hesapla`, "POST"),
  /** v2.283: modül davranışı (güç matrisi). */
  gucMatrisi: async (p: string): Promise<GucMatrisi | null> => {
    if (TABAN == null) return null;
    try { return await getir<GucMatrisi>(`/v1/plants/${p}/guc-matrisi`); } catch { return null; }
  },
  gucMatrisiHesapla: (p: string): Promise<GucMatrisi> => gonder(`/v1/plants/${p}/guc-matrisi/hesapla`, "POST"),
  tarife: async (p: string): Promise<Tarife | null> => {
    if (TABAN == null) return null;
    try { return (await getir<{ tarife: Tarife | null }>(`/v1/plants/${p}/tarife`)).tarife; } catch { return null; }
  },
  tarifeAyarla: (p: string, tarife: Tarife | null): Promise<{ tarife: Tarife | null }> => gonder(`/v1/plants/${p}/tarife`, "PUT", { tarife }),
  raporSablonIndir: async (p: string, ad: "kapasite-testi" | "fatura" | "kullanilabilirlik" | "beklenen-gerceklesen" | "bagimsiz-dogrulama" | "finansal-etki"): Promise<void> => {   // v2.576: bağımsız doğrulama raporu
    if (TABAN == null) throw new Error("Örnek kipte şablon rapor yok.");
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/rapor-sablon/${ad}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    const cd = y.headers.get("Content-Disposition") ?? ""; const es = /filename="([^"]+)"/.exec(cd);
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : `${ad}.html`; a.click(); URL.revokeObjectURL(url);
  },
  /** v2.278: bankable yıllık beklenti (saklı sonuç; 404 → null) ve yeniden hesaplama (1–2 dk). */
  bankable: async (p: string): Promise<Bankable | null> => {
    if (TABAN == null) return null;
    try { return await getir<Bankable>(`/v1/plants/${p}/bankable`); } catch { return null; }
  },
  bankableHesapla: (p: string): Promise<Bankable> => gonder(`/v1/plants/${p}/bankable/hesapla`, "POST"),
  pDegerleri: async (p: string): Promise<PDegerleri | null> => {   // v2.534 (P8b-1)
    if (TABAN == null) return null;
    try { return await getir<PDegerleri>(`/v1/plants/${p}/p-degerleri`); } catch { return null; }
  },
  performans: async (p: string, ay = 12): Promise<Performans | null> => {   // v2.542 (P8b-2)
    if (TABAN == null) return null;
    try { return await getir<Performans>(`/v1/plants/${p}/performans?ay=${ay}`); } catch { return null; }
  },
  sensorler: async (p: string): Promise<Sensorler | null> => {   // v2.542 (P8b-2, IH-092)
    if (TABAN == null) return null;
    try { return await getir<Sensorler>(`/v1/plants/${p}/sensorler`); } catch { return null; }
  },
  sensorlerAyarla: (p: string, sensorler: Sensor[]): Promise<Sensorler> => gonder(`/v1/plants/${p}/sensorler`, "PUT", { sensorler }),
  /** 08.12 M2: aktif kalibrasyon özeti (ağdan; meteo künyesi dâhil). Kayıt yoksa null. */
  kalibrasyonOzeti: async (p: string): Promise<KalibrasyonOzeti | null> => { if (TABAN == null) return null; const v = await getir<KalibrasyonOzeti | { yok: true }>(`/v1/plants/${p}/kalibrasyon`); return (v as { yok?: boolean }).yok === true ? null : (v as KalibrasyonOzeti); },
  /** 13.12 K-3: aynı uçtan pencere durumu — aktif kalibrasyon kaydı olmasa da (yok:true) döner; sunucu önbelleği paylaşılır. */
  kalibrasyonPencere: async (p: string): Promise<PencereDurumu | null> => { if (TABAN == null) return null; const v = await getir<{ pencere_durumu?: PencereDurumu | null }>(`/v1/plants/${p}/kalibrasyon`); return v.pencere_durumu ?? null; },
  /** 09.12 M3: rapor-only kaynak karşılaştırması — başlat (202, {deney_id}) / durum / iptal. Kayıt yazmaz. */
  deneyBaslat: (p: string, govde: { planlar: MeteoPlan[]; pencere: "otomatik" | "operasyonel" | "tarihsel"; onay: true }): Promise<{ deney_id: string; durum: string }> =>
    gonder(`/v1/plants/${p}/kalibrasyon/deney`, "POST", govde),
  deneyDurum: (p: string, id: string): Promise<DeneyDurum> => tazeGetir<DeneyDurum>(`/v1/plants/${p}/kalibrasyon/deney/${id}`),   // bellek dışı: ilerleme her yoklamada taze
  deneyIptal: (p: string, id: string): Promise<{ iptal: boolean; durum: string }> => gonder(`/v1/plants/${p}/kalibrasyon/deney/${id}/iptal`, "POST"),
  /** 09.12 M4: biten karşılaştırmayı açık onayla kanıt tabanına yaz (rıza isteğe bağlı); bölgesel öneri; kendi kanıt satırları. */
  kanitEkle: (p: string, deneyId: string, govde: { onay: true; anonim_paylasim: boolean }): Promise<KanitSonucu> => gonder(`/v1/plants/${p}/kalibrasyon/deney/${deneyId}/kanit`, "POST", govde),
  meteoLiteratur: async (p: string): Promise<MeteoLiteratur | null> => { if (TABAN == null) return null; try { return await getir<MeteoLiteratur>(`/v1/plants/${p}/meteo/literatur`); } catch { return null; } },   // 10.12 M5: salt-okunur literatür katmanı; hata → null (UI «otomatik» varsayar)
  meteoOneri: async (p: string, bilesen: "temp" | "wind" | "ghi" = "temp"): Promise<MeteoOneri | null> => { if (TABAN == null) return null; try { return await getir<MeteoOneri>(`/v1/plants/${p}/meteo/oneri?bilesen=${bilesen}`); } catch { return null; } },
  /** 08.12 M2 (Adaptif Meteoroloji): tarihsel meteo kaynak kaydı (yetenek matrisi, kullanılabilirlik, lisans) — bellekten/önbellek dışı, küçük. */
  /** M6 (16.12): kalıcı kaynak tercihi — okuma / kaydetme (açık onay); plan null + pencere otomatik = otomatiğe dön */
  meteoTercih: async (p: string): Promise<MeteoTercih | null> => { if (TABAN == null) return null; try { return await getir<MeteoTercih>(`/v1/plants/${p}/meteo/tercih`); } catch { return null; } },
  meteoTercihKaydet: (p: string, govde: { plan: MeteoPlan | null; pencere: "otomatik" | "operasyonel" | "tarihsel"; onay: true }): Promise<MeteoTercih> => gonder(`/v1/plants/${p}/meteo/tercih`, "PUT", govde),
  /** 17.12 (§51): pilot hazırlığı — künye tamlığı + devreye alma rampası (yalnız rapor); onay: alanları «doğrulandı» işaretler (editör/yönetici). */
  pilotHazirlik: async (p: string): Promise<PilotHazirlik | null> => { if (TABAN == null) return null; try { return await getir<PilotHazirlik>(`/v1/plants/${p}/pilot-hazirlik`); } catch { return null; } },
  pilotHazirlikOnay: (p: string, govde: { alanlar: string[]; onay: true; degerler?: Record<string, string> }): Promise<{ kunye_onay: Record<string, unknown>; panel_tech?: string | null }> => gonder(`/v1/plants/${p}/pilot-hazirlik/onay`, "PUT", govde),
  meteoKaynaklar: async (): Promise<MeteoKaynaklar | null> => { if (TABAN == null) return null; try { return await getir<MeteoKaynaklar>(`/v1/meteo/kaynaklar`); } catch { return null; } },
  /** 08.12 M2: seçilen kaynak planıyla kalibrasyon çalıştır (editor/admin, açık onay; sunucu planı doğrular; elle plan kapsamıyorsa 'atlandi'). */
  kalibrasyonCalistir: (p: string, govde: { meteo_plan: MeteoPlan | null; pencere: "otomatik" | "operasyonel" | "tarihsel"; hibrit: boolean; onay: true }): Promise<KalibrasyonCalistirSonuc> =>
    gonder(`/v1/plants/${p}/kalibrasyon/calistir`, "POST", govde),
  kirlenme: async (p: string, gun = 90): Promise<Kirlenme | null> => {   // v2.544 (dalga 3 kalanı)
    if (TABAN == null) return null;
    try { return await getir<Kirlenme>(`/v1/plants/${p}/kirlenme?gun=${gun}`); } catch { return null; }
  },
  veriYolu: async (p: string): Promise<VeriYoluOzet | null> => {   // v2.544 (P4b hazırlık)
    if (TABAN == null) return null;
    try { return await getir<VeriYoluOzet>(`/v1/plants/${p}/veri-yolu`); } catch { return null; }
  },
  veriYoluSina: (p: string): Promise<VeriYoluSinama> => gonder(`/v1/plants/${p}/veri-yolu/sinama`, "POST", {}),   // v2.545: yalnız okuma sınaması
  /** v2.560 (Aşama 4): pilot kapıları; örnek kipte null */
  pilot: async (p: string): Promise<PilotDurum | null> => { if (TABAN == null) return null; try { return await getir<PilotDurum>(`/v1/plants/${p}/pilot`); } catch { return null; } },
  pilotKapi: (p: string, kod: string, g: { tamam: boolean; aciklama?: string | null }): Promise<PilotDurum> => gonder(`/v1/plants/${p}/pilot/kapi/${kod}`, "PUT", g),
  pilotReferans: async (p: string, dosya: File, sinir: string, saatSonu = false): Promise<ReferansKiyasOzet> => {   // v2.640: saat sonu etiketi
    if (TABAN == null) throw new Error("Örnek kipte yükleme yok.");
    const jeton = localStorage.getItem("pvq_token"); const fd = new FormData(); fd.append("dosya", dosya);
    const y = await ag(`${TABAN}/v1/plants/${p}/pilot/referans?sinir=${encodeURIComponent(sinir)}&saat_sonu=${saatSonu ? 1 : 0}`, { method: "POST", body: fd, headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise(() => {}); }
    if (!y.ok) { let m = `${y.status}`; try { const g = await y.json(); if (typeof g.detail === "string") m = g.detail; } catch { /* yok */ } throw new Error(m); }
    bellekBosalt();   // v2.565 inceleme: dosyalı yazma sonrası GET belleği düşer (gonder ile aynı sözleşme)
    return y.json();
  },
  /** v2.561 (Aşama 6): saha toplayıcısı kimlikleri; anahtar yalnız üretim yanıtında */
  edgeToplayicilar: async (p: string): Promise<{ toplayicilar: EdgeToplayici[]; not: string } | null> => { if (TABAN == null) return null; try { return await getir(`/v1/plants/${p}/edge/toplayici`); } catch { return null; } },
  edgeToplayiciOlustur: (p: string, ad: string): Promise<EdgeToplayiciYeni> => gonder(`/v1/plants/${p}/edge/toplayici`, "POST", { ad }),
  edgeToplayiciIptal: (p: string, id: string): Promise<{ iptal: boolean }> => gonder(`/v1/plants/${p}/edge/toplayici/${id}`, "DELETE"),
  /** v2.556/v2.557 (K1/K2): şifreli bulut kimliği — yanıtlar gizli içermez; örnek kipte null */
  bulutKimlik: async (p: string): Promise<BulutKimlikDurum | null> => { if (TABAN == null) return null; try { return await getir<BulutKimlikDurum>(`/v1/plants/${p}/bulut-kimlik`); } catch { return null; } },
  bulutKimlikKaydet: (p: string, g: { saglayici: string; kimlik: Record<string, string>; bolge?: string | null; onaylar: { yalniz_okuma: boolean; sifreli_saklama: boolean }; dis_kimlik?: string | null }): Promise<BulutKimlikSonuc> => gonder(`/v1/plants/${p}/bulut-kimlik`, "POST", g),   // kimlik yalnız bu istekte düz; sunucu zarf şifreler
  bulutKimlikAyarla: (p: string, sg: string, g: { cekis_acik?: boolean; birim_dogrulandi?: boolean; dis_kimlik?: string }): Promise<BulutKimlikKayit> => gonder(`/v1/plants/${p}/bulut-kimlik/${sg}`, "PATCH", g),
  bulutKimlikSil: (p: string, sg: string): Promise<{ silindi: boolean }> => gonder(`/v1/plants/${p}/bulut-kimlik/${sg}`, "DELETE"),
  bulutBirimKiyas: (p: string, sg: string, dosya: File): Promise<BulutBirimKiyas> => dosyaGonder(`/v1/plants/${p}/bulut-kimlik/${sg}/birim-kiyas`, dosya),   // v2.565: portal dışa aktarımıyla birim kıyası (özet kayda iner)
  bulutOAuthBaslat: (p: string, g: { saglayici: string; bolge?: string | null; onaylar: { yalniz_okuma: boolean; sifreli_saklama: boolean } }): Promise<BulutOAuthBaslat> => gonder(`/v1/plants/${p}/bulut-kimlik/oauth/baslat`, "POST", g),   // v2.564: sahip onayı — dönen adrese tarayıcı gider
  /** v2.550 (D5): gölge saatlik görünüm (son 7 gün); örnek kipte null */
  golgeSaatlik: async (p: string, sinir?: string): Promise<GolgeGorunum | null> => {   // v2.641 (02A-B10): ölçüm sınırı seçilebilir (eskiden hep inverter_ac)
    if (TABAN == null) return null; try { return await getir<GolgeGorunum>(`/v1/plants/${p}/golge-saatlik${sinir ? `?sinir=${encodeURIComponent(sinir)}` : ""}`); } catch { return null; } },
  /** v2.555 (V2): cihaz durumundan olay adayları; örnek kipte null */
  olayAdaylari: async (p: string): Promise<OlayAdaylari | null> => { if (TABAN == null) return null; try { return await getir<OlayAdaylari>(`/v1/plants/${p}/olay-adaylari`); } catch { return null; } },
  veriYoluBulutSina: (p: string, g: { saglayici: string; kimlik: Record<string, string>; bolge?: string | null }): Promise<VeriYoluSinama> => gonder(`/v1/plants/${p}/veri-yolu/bulut-sinama`, "POST", g),   // v2.547: kimlik yalnız bu istekte gider, saklanmaz
  veriYoluAyarla: (p: string, g: { tur: string | null; saglayici?: string | null; periyot_dk?: number | null; salt_okuma_onayi?: boolean; not?: string | null; baglanti?: { host: string; port?: number | null; birim?: number | null; zaman_asimi_sn?: number | null; profil?: string | null; cihazlar?: { birim: number }[] } | null; ornekleme_acik?: boolean; startdt_onayi?: boolean; iec104?: { ca?: number | null; sinir?: string | null } | null }): Promise<VeriYoluOzet> =>
    gonder(`/v1/plants/${p}/veri-yolu`, "PUT", g),
  /** v2.278: EPİAŞ gerçekleşen üretim — durum ve santral eşlemesi. */
  epiasUretim: async (p: string): Promise<EpiasUretim | null> => {
    if (TABAN == null) return null;
    try { return await getir<EpiasUretim>(`/v1/plants/${p}/epias-uretim`); } catch { return null; }
  },
  epiasUretimAyarla: (p: string, epias_santral_id: number | null): Promise<EpiasUretim> => gonder(`/v1/plants/${p}/epias-uretim`, "PUT", { epias_santral_id }),
  /** v2.518 (P3a): piyasa ve mevzuat takvimi (yaklaşan, aylık zincir, günlük saatler, künye tarihleri) ve künye tarih ayarı. */
  takvim: (p: string, gun = 90): Promise<Takvim> => getir<Takvim>(`/v1/plants/${p}/takvim?gun=${gun}`),
  /** v2.521 (P1a): olay kaydı — liste/özet, ekleme, güncelleme (kapatma/iptal), hasar dosyası CSV. */
  /** v2.608 (Faz 5 F5-B): Genel bakış — dört kart tek uçtan; örnek kipte yok (null → sayfa dürüst boş durum). */
  genelBakis: async (p: string): Promise<GenelBakis | null> => { if (TABAN == null) return null; return getir<GenelBakis>(`/v1/plants/${p}/genel-bakis`); },
  /** v2.609 (Faz 6 F6-D): kuruluşun aboneliği (her rol okur) ve teklif / yükseltme talebi (yazma yetkisi; doğrudan satın alma yok). */
  abonelik: async (): Promise<MusteriAbonelik | null> => { if (TABAN == null) return null; return getir<MusteriAbonelik>("/v1/abonelik"); },
  abonelikTalep: (t: AbonelikTalep): Promise<{ tamam: boolean; id: string; kaynak: string }> => gonder("/v1/abonelik/talep", "POST", t),
  olaylar: (p: string, gun = 90): Promise<OlayOzet> => getir<OlayOzet>(`/v1/plants/${p}/olaylar?gun=${gun}`),
  olayEkle: (p: string, g: OlayGiris): Promise<OlayYanit> => gonder(`/v1/plants/${p}/olaylar`, "POST", g),
  olayGuncelle: (p: string, id: string, g: Partial<OlayGiris> & { durum?: "iptal" }): Promise<Olay> => gonder(`/v1/plants/${p}/olaylar/${id}`, "PUT", g),
  olaylarIndir: async (p: string, gun = 365): Promise<void> => {
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/olaylar.csv?gun=${gun}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) throw new Error(`Dışa aktarma başarısız (${y.status}).`);
    const es = /filename="([^"]+)"/.exec(y.headers.get("Content-Disposition") ?? "");
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es?.[1] ?? "pvquant_olay_kaydi.csv"; a.click(); URL.revokeObjectURL(url);
  },
  /** v2.520 (P5a): YEKDEM katmanı — rejim, bugünün YEK fiyatı, aylık ilan ve band, kur, m.23(6) işareti; alınamazsa null. */
  yekdem: async (p: string, gun = 90): Promise<Yekdem | null> => {
    try { return await getir<Yekdem>(`/v1/plants/${p}/yekdem?gun=${gun}`); } catch { return null; }
  },
  kunyeTarihler: (p: string, g: Record<string, string | number | null>): Promise<{ kunye: KunyeTarihler }> => gonder(`/v1/plants/${p}/kunye-tarihler`, "PUT", g),
  /** v2.641: deneme alarmı e-postası — alerts yazmaz; kayıtlı alıcılara (SMTP yoksa 409). */
  alarmDeneme: (p: string): Promise<{ gonderildi: string[]; basarisiz: string[]; not: string }> => gonder(`/v1/plants/${p}/alarm-kurallari/deneme`, "POST", {}),
  /** v2.640 (Santralim denetimi, Parti 1 — kritik): işletme ayarlarının kayıtlı değerleri — form bununla ön dolar, yalnız dokunulan alanı gönderir. */
  eak: async (p: string): Promise<EakDurum | null> => { if (TABAN == null) return null; try { return await getir<EakDurum>(`/v1/plants/${p}/eak`); } catch { return null; } },
  /** v2.275: EAK alanı / geçici kısıt / KÜPST katsayıları. */
  eakAyarla: (p: string, g: { eak_kw?: number | null; gecici_kw?: number | null; gecici_bitis?: string | null; kupst_n?: number | null; kupst_tolerans?: number | null; dengeleme_birimi?: boolean | null; ariza_sayisi_ay?: number | null; luy_istisna?: boolean | null;
    pozisyon_kaynagi?: "program" | "uretim" | "sabit" | null; pozisyon_sabit_mwh?: number | null; teminat_risk_katsayisi?: number | null; kullanilabilirlik_sozlesme?: number | null; butce_kwh_yil?: number | null; pr_referans?: number | null; temizlik_maliyeti_tl?: number | null; son_temizlik_tarihi?: string | null; dosya_yukleme_sikligi_gun?: number | null }):
    Promise<EakDurum> =>
    gonder(`/v1/plants/${p}/eak`, "PUT", g),
  /** Faz 0 P0-01 (21.11, C1): santral türü (operasyonel | sanal_test) ve veri türü (canli | tarihsel_arsiv | sentetik | yok) beyanı; kısmi istek. */
  santralSinifiAyarla: (p: string, g: { santral_turu?: string; veri_turu?: string }): Promise<SantralSinifi> => gonder(`/v1/plants/${p}/santral-sinifi`, "PUT", g),
  segmentAyarla: async (p: string, segment: string, uevcb?: string, ek?: { dsg_kodu?: string; toplayici_portfoyu?: boolean; yek_g_kayitli?: boolean; piyasa_katilimcisi?: string; lisans_yillik_uretim_mwh?: number | null; gts_toplayici_adi?: string; depolama?: Record<string, unknown> }): Promise<{ segment: string | null; dengesizlik_sahibi: string | null; kgup_yukumlu: boolean | null; dsg_kodu?: string | null; toplayici_portfoyu?: boolean; yek_g_kayitli?: boolean; bildirim?: BildirimBilgisi }> => {   // v2.539: DSG kodu / toplayıcı portföyü; v2.540: YEK-G; G4-B: bildirim muhatabı
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/segment`, { method: "PUT", headers: { "Content-Type": "application/json", ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}) }, body: JSON.stringify({ segment, uevcb, ...(ek ?? {}) }) });
    if (!y.ok) throw new Error(`${y.status} segment`);
    return y.json();
  },
  /** v2.503 (F-07): 12 aylık uzlaştırma kalemleri geri testi — kapı yok/hata → null. */
  dengesizlikGeriTest: async (p: string, gun = 365): Promise<DengesizlikGeriTest | null> => {
    if (TABAN == null) return null;
    try { return await getir<DengesizlikGeriTest>(`/v1/plants/${p}/dengesizlik/geri-test?gun=${gun}`); } catch { return null; }
  },
  /** v2.259: dengesizlik simülatörü — kapı yok/hata → null. */
  /** v2.517 (P2a): saatlik uzlaştırma dökümü — JSON önizleme (son n satır) ve CSV/XLSX indirme. */
  dengesizlikSaatlik: async (p: string, gun = 90, n = 48): Promise<DengesizlikSaatlik | null> => {
    try { return await getir<DengesizlikSaatlik>(`/v1/plants/${p}/dengesizlik/saatlik?gun=${gun}&n=${n}`); } catch { return null; }
  },
  dengesizlikSaatlikIndir: async (p: string, fmt: "csv" | "xlsx", gun = 90): Promise<void> => {
    const jeton = localStorage.getItem("pvq_token");
    const y = await ag(`${TABAN}/v1/plants/${p}/dengesizlik/saatlik?gun=${gun}&fmt=${fmt}`, { headers: jeton ? { Authorization: `Bearer ${jeton}` } : {} });
    if (y.status === 401) { oturumDustu(jeton); return new Promise<void>(() => {}); }
    if (!y.ok) throw new Error(`Dışa aktarma başarısız (${y.status}).`);
    const es = /filename="([^"]+)"/.exec(y.headers.get("Content-Disposition") ?? "");
    const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
    a.href = url; a.download = es ? es[1] : `pvquant_uzlastirma_saatlik.${fmt}`; a.click(); URL.revokeObjectURL(url);
  },
  dengesizlik: async (p: string, gun = 90): Promise<Dengesizlik | null> => {
    if (TABAN == null) return null;
    try { return await getir<Dengesizlik>(`/v1/plants/${p}/dengesizlik?gun=${gun}`); } catch { return null; }
  },
  /** v2.256: sağlık — kapı yok/hata → null. */
  saglik: async (p: string): Promise<Saglik | null> => {
    if (TABAN == null) return null;
    try { return await getir<Saglik>(`/v1/plants/${p}/saglik`); } catch { return null; }
  },
  /** v2.254: veri hijyeni — kapı yok/hata → null. */
  hijyen: async (p: string, gun = 30): Promise<Hijyen | null> => {
    if (TABAN == null) return null;
    try { return await getir<Hijyen>(`/v1/plants/${p}/hijyen?gun=${gun}`); } catch { return null; }
  },
  /** v2.253: geriye dönük sınav ve kayma denetimi — hata/kapı yok → null. */
  backtest: async (p: string, gun = 90): Promise<Backtest | null> => {
    if (TABAN == null) return null;
    try { return await getir<Backtest>(`/v1/plants/${p}/backtest?gun=${gun}`); } catch { return null; }
  },
  /** v2.274: fizik terimleri — durum / yazma / önizleme. */
  fizikTerimleri: async (p: string): Promise<FizikTerimleri | null> => {
    if (TABAN == null) return null;
    try { return await getir<FizikTerimleri>(`/v1/plants/${p}/fizik-terimleri`); } catch { return null; }
  },
  fizikAyarla: (p: string, ayar: Record<string, string | number>): Promise<FizikTerimleri> => gonder(`/v1/plants/${p}/fizik-terimleri`, "PUT", { ayar }),
  fizikOnizle: (p: string, ayar: Record<string, string | number>): Promise<FizikOnizleme> => gonder(`/v1/plants/${p}/fizik-terimleri/onizle`, "POST", { ayar }),
  guvenilirlik: async (p: string, gun = 60): Promise<Guvenilirlik | null> => {
    if (TABAN == null) return null;
    try { return await getir<Guvenilirlik>(`/v1/plants/${p}/guvenilirlik?gun=${gun}`); } catch { return null; }
  },
  kayma: async (p: string, gun = 30): Promise<Kayma | null> => {
    if (TABAN == null) return null;
    try { return await getir<Kayma>(`/v1/plants/${p}/kayma?gun=${gun}`); } catch { return null; }
  },
  /** v2.252: bant kalibrasyon ayarı — kapı yoksa/hata {aktif:false}. */
  konformal: async (p: string): Promise<KonformalAyar> => {
    if (TABAN == null) return { aktif: false };
    try { return await getir<KonformalAyar>(`/v1/plants/${p}/konformal`); }
    catch { return { aktif: false }; }
  },
  /** v2.249: performans orani (IEC 61724-1) — kapi yoksa/hata null (kunye tire yazar). */
  pr: async (p: string, gun = 30): Promise<PrKarti | null> => {
    if (TABAN == null) return null;
    try { return await getir<PrKarti>(`/v1/plants/${p}/pr?gun=${gun}`); }
    catch { return null; }
  },
  kalibrasyon: async (p: string): Promise<KalibrasyonOzeti | null> => {
    if (TABAN == null) return null;
    try { return yokIseNull(await getir<KalibrasyonOzeti>(`/v1/plants/${p}/kalibrasyon`)) ?? null; }
    catch { return null; }
  },
  saatAyMatrisi: async (p: string): Promise<SaatAyMatrisi> => {
    if (TABAN == null) return { saatler: [], hucreler: [], toplam: [], birim: "kW", tz: "UTC" };
    return getir<SaatAyMatrisi>(`/v1/plants/${p}/saat-ay-matrisi`);
  },
  gunesYolu: async (p: string): Promise<GunesYolu> => {
    if (TABAN == null) return { lat: 0, lon: 0, tz: "UTC", yil: 2026, egriler: [] };
    return getir<GunesYolu>(`/v1/plants/${p}/gunes-yolu`);
  },
  hataDagilimi: async (p: string, gun = 120): Promise<HataDagilimi> => {
    if (TABAN == null) return { kutular: [], mu: null, sd: null, ndays: 0,
      p10: null, p50: null, p90: null, birim: "MWh/gun", kova: "0-24", tz: "UTC" };
    return getir<HataDagilimi>(`/v1/plants/${p}/hata-dagilimi?gun=${gun}&kova=0-24`);
  },
  saatProfili: async (p: string, gun = 30): Promise<SaatProfili> => {   // v2.532: saat × gün matrisi yerine saat profili (Kalibrasyon)
    if (TABAN == null) return { saatler: [], profil: [], gun_sayisi: 0, ilk_gun: null, son_gun: null, sistematik: [], esik_kw: 0,
      metrik: "isaretli_hata", birim: "kW", tz: "UTC" };
    return getir<SaatProfili>(`/v1/plants/${p}/saat-profili?gun=${gun}&kova=0-24`);
  },
  aylik: async (p: string): Promise<AylikBeklenti> => {
    if (TABAN == null) return ornekAylik;
    return getir<AylikBeklenti>(`/v1/plants/${p}/monthly`);
  },
  tahmin: async (p: string, u: Ufuk): Promise<TahminSerisi> => {
    if (TABAN == null) return ornekTahmin(u);
    return uyarla(await getir<ForecastYanit>(
      `/v1/plants/${p}/forecast?hours=${UFUK_SAAT[u]}`));
  },
  // ---------------------------------------------------------------- v2.595 (Faz 3 F3-H) — portföy yönetimi; örnek kipte dürüst boş (null / [])
  portfoyler: async (): Promise<PortfoyKisa[] | null> => { if (TABAN == null) return null; return (await getir<{ portfoyler: PortfoyKisa[] }>("/v1/portfoyler")).portfoyler; },
  portfoyDetay: async (id: string, tarih?: string | null): Promise<PortfoyDetay | null> => { if (TABAN == null) return null; return getir<PortfoyDetay>(`/v1/portfoyler/${id}${tarih ? `?tarih=${tarih}` : ""}`); },
  portfoyUyeler: async (id: string, tum = true): Promise<PortfoyUye[]> => { if (TABAN == null) return []; return (await getir<{ uyeler: PortfoyUye[] }>(`/v1/portfoyler/${id}/uyeler${tum ? "?tum=1" : ""}`)).uyeler; },
  portfoyEkle: (g: { ad: string; tur: string; gecerli_bas: string; gecerli_bit?: string | null; kurulus_id?: string | null; notlar?: string | null; dsg?: Record<string, unknown> | null }) => gonder<{ id: string }>("/v1/portfoyler", "POST", g),
  portfoyGuncelle: (id: string, g: Record<string, unknown>) => gonder<PortfoyDetay>(`/v1/portfoyler/${id}`, "PUT", g),
  uyelikEkle: (id: string, g: { plant_id: string; gecerli_bas: string; gecerli_bit?: string | null; kaynak?: string; dogrulama?: string; belge_adi?: string | null; notlar?: string | null }) => gonder<{ id: string }>(`/v1/portfoyler/${id}/uyeler`, "POST", g),
  uyelikGuncelle: (id: string, uyelikId: string, g: Record<string, unknown>) => gonder<PortfoyUye>(`/v1/portfoyler/${id}/uyeler/${uyelikId}`, "PUT", g),
  kuruluslar: async (): Promise<Kurulus[]> => { if (TABAN == null) return []; return (await getir<{ kuruluslar: Kurulus[] }>("/v1/kuruluslar")).kuruluslar; },
  kurulusEkle: (g: { ad: string; tur: string; epias_kodu?: string | null }) => gonder<{ id: string }>("/v1/kuruluslar", "POST", g),
  sozlesmeler: async (portfoyId: string): Promise<PortfoySozlesme[]> => { if (TABAN == null) return []; return (await getir<{ sozlesmeler: PortfoySozlesme[] }>(`/v1/sozlesmeler?portfoy_id=${portfoyId}`)).sozlesmeler; },
  sozlesmeEkle: (g: Record<string, unknown>) => gonder<{ id: string }>("/v1/sozlesmeler", "POST", g),
  portfoylerTahmin: async (id: string, gun = 7): Promise<PortfoyTahminT | null> => { if (TABAN == null) return null; return getir<PortfoyTahminT>(`/v1/portfoyler/${id}/tahmin?gun=${gun}`); },   // ad: eski api.portfoyTahmin (MinT, /v1/portfoy/tahmin) ile çakışmasın
  portfoySapma: async (id: string, donem?: string | null): Promise<PortfoySapmaT | null> => { if (TABAN == null) return null; return getir<PortfoySapmaT>(`/v1/portfoyler/${id}/sapma?ozet=1${donem ? `&donem=${encodeURIComponent(donem)}` : ""}`); },   // 18.11: ozet=1 — panelin kullanmadığı 744 satırlık saatlik liste (185 KB) gelmez
  portfoyRisk: async (id: string, gun = 2): Promise<PortfoyRiskT | null> => { if (TABAN == null) return null; return getir<PortfoyRiskT>(`/v1/portfoyler/${id}/risk?gun=${gun}`); },
  portfoyDsgPerspektif: async (id: string, donem?: string | null): Promise<PortfoyDsgT | null> => { if (TABAN == null) return null; return getir<PortfoyDsgT>(`/v1/portfoyler/${id}/dsg${donem ? `?donem=${encodeURIComponent(donem)}` : ""}`); },
  portfoyRevizyon: async (id: string, hedef: "yarin" | "bugun" = "yarin"): Promise<PortfoyRevizyonT | null> => { if (TABAN == null) return null; return getir<PortfoyRevizyonT>(`/v1/portfoyler/${id}/revizyon?hedef=${hedef}`); },
  portfoyFinans: async (id: string, donem?: string | null): Promise<PortfoyFinansT | null> => { if (TABAN == null) return null; return getir<PortfoyFinansT>(`/v1/portfoyler/${id}/finansal-etki${donem ? `?donem=${encodeURIComponent(donem)}` : ""}`); },
  // Faz 3 tur 2 P6/P7 (04.12.2026): dört ALAN ucu (tek istekte alanın bütün verisi) + senaryo santral programı (yalnız okur; KGÜP sayfası taslak olarak açar) + onay akışı
  portfoyGenel: async (id: string, donem?: string | null, gorunum: "nakit" | "performans" = "nakit"): Promise<PortfoyGenelT | null> => { if (TABAN == null) return null; return getir<PortfoyGenelT>(pfAlanYolu.genel(id, donem, gorunum)); },
  /** 14.12 P-A: iki aşamalı Genel bakış — hafif (yarın/eylemler hariç, hızlı) + ek (yalnız yarın + eylemler); sayfa önce hafifi çizer, ek gelince birleştirir. */
  portfoyGenelHafif: async (id: string, donem?: string | null, gorunum: "nakit" | "performans" = "nakit"): Promise<PortfoyGenelT | null> => { if (TABAN == null) return null; return getir<PortfoyGenelT>(pfAlanYolu.genel(id, donem, gorunum, "hafif")); },
  portfoyGenelEk: async (id: string, donem?: string | null, gorunum: "nakit" | "performans" = "nakit"): Promise<PortfoyGenelT | null> => { if (TABAN == null) return null; return getir<PortfoyGenelT>(pfAlanYolu.genel(id, donem, gorunum, "ek")); },
  portfoyProgram: async (id: string, hedef: "yarin" | "bugun" = "yarin"): Promise<PortfoyProgramT | null> => { if (TABAN == null) return null; return getir<PortfoyProgramT>(pfAlanYolu.program(id, hedef)); },
  portfoyNetlesme: async (id: string, donem?: string | null, anahtar?: string | null): Promise<PortfoyNetlesmeT | null> => { if (TABAN == null) return null; return getir<PortfoyNetlesmeT>(pfAlanYolu.netlesme(id, donem, anahtar)); },
  portfoyUyelik: async (id: string): Promise<PortfoyUyelikT | null> => { if (TABAN == null) return null; return getir<PortfoyUyelikT>(pfAlanYolu.uyelik(id)); },
  portfoySenaryoSantralProgrami: async (id: string, kod: string, hedef: "yarin" | "bugun" = "yarin"): Promise<PortfoySantralProgramiT | null> => { if (TABAN == null) return null; return getir<PortfoySantralProgramiT>(pfAlanYolu.santralProgrami(id, kod, hedef)); },
  /** D-8 onay akışı: onay/ret yalnız admin (sunucu 403), geri çekme yalnız açan; bekliyor dışı 409 — hata iletisi sunucudan. */
  uyelikKarar: (portfoyId: string, uyelikId: string, g: { karar: OnayKarari; not?: string | null }) => gonder<PortfoyKararYaniti>(`/v1/portfoyler/${portfoyId}/uyeler/${uyelikId}/karar`, "POST", g),
  /** Üyelik kapatma (03 §3.3 madde 5): bitiş hariç sınır (ay başı); DSG'de aynı katılımcının santralleri `birlikte`; erken bitiş geçmiş düzeltme (neden + belge). */
  uyelikKapat: (portfoyId: string, uyelikId: string, g: { gecerli_bit: string; birlikte?: boolean; neden?: string | null; dogrulama?: string | null; belge_adi?: string | null }) => gonder<PortfoyKararYaniti>(`/v1/portfoyler/${portfoyId}/uyeler/${uyelikId}/kapat`, "POST", g),
  sozlesmeKarar: (sozlesmeId: string, g: { karar: OnayKarari; not?: string | null }) => gonder<PortfoyKararYaniti>(`/v1/sozlesmeler/${sozlesmeId}/karar`, "POST", g),
};

/** 16.11 gezinme hızı — ISITMA: yan menüde fareyle/odakla üzerine gelinen sayfanın ana verisi önceden çekilir (getir: uçuş
 *  birleştirme + bellek). Yalnız gerçek API'de; aynı sayfa+santral bellek süresi içinde bir kez. Hata sessiz. Sayfa başına 1–2 uç:
 *  sunucudaki yanıt önbelleği ısınır, tıklama anında bellekten çizilir; tıklanmazsa en fazla bu kadar fazladan istek gider. */
const ISITMA: Record<string, (p: string) => Promise<unknown>[]> = {
  genel: (p) => [api.genelBakis(p)],
  santralim: (p) => [api.ozet(p), api.tahmin(p, "16d"), api.pr(p), api.saglik(p)],   // 17.11: ilk ekranın dört ucu (künye PR + veri durumu da)
  tahminler: (p) => [api.tahmin(p, "16d"), api.ozet(p)],
  aylik: (p) => [api.aylik(p), api.ozet(p)],
  dogruluk: (p) => [api.karne(p), api.hataDagilimi(p)],   // 18.11 Parti 3: hata dağılımı artık açılışta (üst KPI) — ısıtma sayfanın ilk çağrısıyla birebir
  kalibrasyon: (p) => [api.kalibrasyon(p)],
  // 16.11 piyasa/finans: sayfaların ilk çağrısıyla birebir aynı yol (aksi hâlde bellek ve sunucu önbelleği ısınmaz)
  kgup: (p) => [api.kgupOnizleme(p), api.kgupRevizyon(p)],
  mutabakat: (p) => [api.mutabakat(p)],
  finans: (p) => [api.finansalEtki(p, donemSecenekleri("ay")[1]?.kod ?? donemSecenekleri("ay")[0].kod)],   // FinansalEtki.tsx varsayılanı: son tam ay
  // 18.11 DSG ve portföyler: liste + hatırlanan portföyün (pvq_portfoy) açılış uçları, sayfanın varsayılan dönemiyle (geçen ay) — ilk tıklamada bellekten
  portfoyler: () => { const pf = localStorage.getItem("pvq_portfoy"); const d = donemSecenekleri("ay")[1]?.kod ?? donemSecenekleri("ay")[0].kod;
    return pf ? [api.portfoyler(), api.portfoyGenelHafif(pf, d), api.portfoyGenelEk(pf, d)] : [api.portfoyler()]; /* 14.12 P-A: sayfa hafif+ek ister; ısıtma aynı iki parça */ },   // Faz 3 tur 2 P7: açılış = liste + Genel bakış alanı (tek uç)
  // 16.11 operasyon: sayfaların açılış çağrılarıyla aynı yollar
  sayac: (p) => [api.sayac(p)],
  veri: (p) => [api.epiasUretim(p), api.isler()],
  olaylar: (p) => [api.olaylar(p)],
  takvim: (p) => [api.takvim(p)],
};
const isitildi = new Map<string, number>();
/** 18.11 gezinme (Parti C #10): fare menüyü tararken her geçilen sayfanın 1–5 isteği anında fırlıyordu (6 öğe → 10+ istek; canlıda 4 işçi).
 *  Isıtma artık fare öğede bu kadar durursa başlar; ayrılırsa iptal. Klavye odağı (onFocus) niyet sayılır, gecikmesiz. */
export const ISITMA_GECIKME_MS = 90;
export function isit(sayfa: string, plantId?: string): void {
  if (TABAN == null || !plantId) return;
  const f = ISITMA[sayfa]; if (!f) return;
  if ((sayfa === "finans" || sayfa === "mutabakat") && rolum() === "viewer") return;   // Rapor Faz 0 (R4): tutar uçları izleyiciye 403 döner — ön ısıtma boşa istek atmaz
  const k = `${sayfa}/${plantId}`; const simdi = Date.now();
  if ((isitildi.get(k) ?? 0) > simdi - BELLEK_MS) return;
  isitildi.set(k, simdi);
  for (const soz of f(plantId)) soz.catch(() => {});
}
