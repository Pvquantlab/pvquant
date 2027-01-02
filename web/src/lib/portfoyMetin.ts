/** Faz 3 tur 2 P7 (04.12.2026) — Portföy sayfası metin sözlükleri ve saf biçim yardımcıları (DOM/ağ yok; node testleri).
 *  Formül yok: sayılar API'den gelir, burada yalnız adlandırılır ve dizilir. Görünür yüzeyde iç kod, yöntem ya da kaynak adı yazılmaz.
 *  Dil bekçisi (test/panel/portfoy-tasarim.test.ts): tek yasak liste — tasarruf, kazanç (yalnız «kazanç vaadi değildir» olumsuzlaması serbest),
 *  kurtarılan, garanti, ceza, künye, kapı, pencere, koşu, kantil (açıklamasız) görünür metinde geçmez. */
import type { FinansNitelik, OnayDurumu, PortfoyTur, UyelikDogrulama } from "../api/types";
import { sayiBicimi, tarihBicimi } from "./bicim";
import { tlTam, tlIsaretli, mwh1, eksenTavani } from "./finansMetin";

export { tlTam, tlIsaretli, mwh1, eksenTavani };
const sayiTr = (x: number, ondalik = 0): string => sayiBicimi("tr-TR", { minimumFractionDigits: ondalik, maximumFractionDigits: ondalik }).format(x);

/** Üç ekran türü: arka uç `tur` dsg | toplayici | isletme | ozel; isletme ve ozel «analitik» sınıfında (mevzuat ilişkisi yok). */
export type TurSinifi = "dsg" | "toplayici" | "analitik";
export const turSinifi = (tur: PortfoyTur | string | null | undefined): TurSinifi => tur === "dsg" || tur === "toplayici" ? tur : "analitik";
export const TUR_AD: Record<TurSinifi, string> = { dsg: "Dengeden sorumlu grup", toplayici: "Toplayıcı portföyü", analitik: "Analitik portföy" };
export const TUR_KISA: Record<TurSinifi, string> = { dsg: "DSG", toplayici: "Toplayıcı", analitik: "Analitik" };
export const TUR_GRUP_AD: Record<TurSinifi, string> = { dsg: "Dengeden sorumlu gruplar", toplayici: "Toplayıcı portföyleri", analitik: "Analitik portföyler" };
/** Türün tek cümlelik kuralı (sorumluluk satırı). */
export const TUR_KURALI: Record<TurSinifi, string> = {
  dsg: "Üye eşiği içindeki karşıt sapmalar grupta netleşir; eşiği aşan kısım üyede kalır.",
  toplayici: "Dengesizlik toplayıcı portföyünde tek birimde netleşir; santrale sözleşmeyle yansıtılır.",
  analitik: "Yalnız izleme ve toplu tahmin; dengesizlik her santralde tek başına uzlaştırılır.",
};
/** Yeni portföy formunda tür açıklaması. */
export const TUR_ACIKLAMA: Record<TurSinifi, string> = {
  dsg: "Grup sorumlusu dengeden sorumludur; üye eşiği içinde netleşme.",
  toplayici: "Toplayıcı dengeden sorumludur; DSG'ye katılamaz.",
  analitik: "Yalnız izleme ve toplu tahmin; mevzuat ilişkisi yok.",
};
/** Sorumluluk satırı: tür hapı + «Dengeden sorumlu: …» + üye sayısı/MW. Sorumlu adı yoksa dürüst sözcük. */
export function sorumlulukCumlesi(tur: TurSinifi, sorumlu: string | null | undefined): string {
  if (tur === "analitik") return "Mevzuat ilişkisi yok";
  return `Dengeden sorumlu: ${sorumlu?.trim() || (tur === "dsg" ? "grup sorumlusu belirtilmedi" : "toplayıcı belirtilmedi")}`;
}
export function uyeOzeti(santral: number, katilimci: number | null, mw: number | null): string {
  const s = `${sayiTr(santral)} santral`;
  const k = katilimci != null && katilimci > 0 ? `${sayiTr(katilimci)} katılımcı, ` : "";
  return `${k}${s}${mw != null ? `, ${sayiTr(mw, 1)} MW` : ""}`;
}

export type PortfoySekme = "genel" | "risk" | "maliyet" | "uyelik";
/** Dört alan (03 §2.1 K-1 seçenek A); kod localStorage anahtarına yazılır (pvq_pf_sekme). */
export const SEKMELER: { kod: PortfoySekme; ad: string; soru: string }[] = [
  { kod: "genel", ad: "Genel bakış", soru: "Portföyüm nerede duruyor?" },
  { kod: "risk", ad: "Risk ve program", soru: "Yarının programını revize etmeli miyim?" },
  { kod: "maliyet", ad: "Netleşme ve maliyet", soru: "Kim neyi öder, netleşme ne getirdi?" },
  { kod: "uyelik", ad: "Üyelik ve sözleşmeler", soru: "Kim, ne zamandan beri, hangi şartla?" },
];

/** Üst şerit durum hapı: resmî belge bugün portföy düzeyinde yok → her tür «Ön hesap»; eki türe göre. */
export type DurumHapi = { tur: "on_hesap" | "resmi"; kisa: string; uzun: string };
export function durumHapi(tur: TurSinifi, mutabakatDurum?: string | null): DurumHapi {
  if (mutabakatDurum === "uyumlu" || mutabakatDurum === "karsilastirildi") return { tur: "resmi", kisa: "Resmî belgeyle karşılaştırıldı", uzun: "Resmî belgeyle karşılaştırıldı" };
  const ek = tur === "dsg" ? "DSG faturası yüklenmedi" : tur === "toplayici" ? "toplayıcı mutabakatı yok" : "santral sonuçlarının toplamı";
  return { tur: "on_hesap", kisa: "Ön hesap", uzun: `Ön hesap, ${ek}` };
}

/** Onay durumu (D-8) rozet sözcüğü ve sınıfı — sözcük uçtan gelen kodun Türkçesidir, arayüz yeniden sınıflamaz. */
export const ONAY_AD: Record<OnayDurumu, string> = { bekliyor: "Onay bekliyor", onaylandi: "Onaylandı", reddedildi: "Reddedildi", geri_cekildi: "Geri çekildi" };
export const ONAY_SINIF: Record<OnayDurumu, string> = { bekliyor: "bekliyor", onaylandi: "dogrulandi", reddedildi: "dikkat", geri_cekildi: "eksik" };
export const DOGRULAMA_AD: Record<UyelikDogrulama, string> = { beyan: "Beyan", belgeli: "Belgeli", dogrulandi: "Doğrulandı" };
export const DOGRULAMA_SINIF: Record<UyelikDogrulama, string> = { beyan: "beyan", belgeli: "hesaplanan", dogrulandi: "dogrulandi" };
/** Zaman çizelgesi parçası: onay + belge birlikte tek sözcük. */
export function parcaEtiketi(durum: OnayDurumu | null | undefined, dogrulama: UyelikDogrulama | null | undefined): { ad: string; sinif: "dogrulandi" | "belgeli" | "beyan" | "kapali" } {
  if (durum === "reddedildi" || durum === "geri_cekildi") return { ad: ONAY_AD[durum], sinif: "kapali" };
  if (durum === "onaylandi" && dogrulama === "dogrulandi") return { ad: "Doğrulandı", sinif: "dogrulandi" };
  if (dogrulama === "dogrulandi" || dogrulama === "belgeli") return { ad: durum === "bekliyor" ? "Belgeli, onay bekliyor" : "Belgeli", sinif: "belgeli" };
  return { ad: durum === "bekliyor" ? "Beyan, onay bekliyor" : "Beyan", sinif: "beyan" };
}

/** Nitelik hapı sözcükleri (FEM ile aynı dil) + portföye özgü iki durum. */
export const NITELIK_AD: Record<FinansNitelik, string> = { resmi: "Resmî", hesaplanan: "Hesaplanan", sozlesme_tahmini: "Sözleşmeye dayalı", senaryo: "Senaryo", eksik: "Eksik" };
export const NITELIK_SINIF: Record<FinansNitelik, string> = { resmi: "resmi", hesaplanan: "hesaplanan", sozlesme_tahmini: "dogrulandi", senaryo: "senaryo", eksik: "eksik" };
export const KURAL_BELIRSIZ_AD = "Kural belirsiz (2027)";
export const VARSAYIMSAL_AD = "Varsayımsal";

/** Dağılım anahtarı adları (arka uç `dagitim.YONTEMLER`); bilinmeyen kod olduğu gibi. */
export const ANAHTAR_AD: Record<string, string> = { sabit_pay: "Sabit pay", sapma: "Sapma payı", uretim: "Üretim payı", esit: "Eşit pay", kurulu: "Kurulu güç payı", ozel: "Özel kural" };
export const anahtarAd = (k: string | null | undefined): string => (k ? ANAHTAR_AD[k] ?? k : "—");
export const SORUMLU_AD: Record<string, string> = { santral: "santral", toplayici: "toplayıcı", dsg: "dengeden sorumlu grup", gts: "görevli tedarik şirketi" };
export const SOZLESME_TUR_AD: Record<string, string> = { dsg_uyelik: "DSG üyelik ve maliyet paylaşım sözleşmesi", toplayici: "Toplayıcı hizmet sözleşmesi", satis: "Satış sözleşmesi", isletme: "İşletme sözleşmesi" };
export const KALEM_AD: Record<string, string> = { satis_geliri: "Enerji satışı", satis_geliri_uevm: "Üretimin piyasa değeri", dengesizlik: "Dengesizlik tutarı (santral toplamı)", dengesizlik_kaybi: "Dengesizlik kaybı", kupst: "KGÜP sapma tutarı",
  dengesizlik_dsg: "Dengesizlik tutarı (DSG içinde)", netlesme_farki: "Netleşme farkı", sozlesmesel_dagilim: "Sözleşmeye göre dağılım", ucret: "Yönetim ücreti" };
export const EYLEM_TUR_AD: Record<string, string> = { eylem: "Yapılacak", oneri: "Öneri", bilgi: "Bilgi" };
/** G3-B QA İ-1 hiyerarşisi (eylem uyarı › öneri nötr); Portföy alanında tür etiketi metin (`.pf-eylem-tur.yap`), rozet sınıfı liste/çip kullanımları için. */
export const EYLEM_SINIF: Record<string, string> = { eylem: "rozet-dikkat", oneri: "rozet-notr", bilgi: "rozet-notr" };
export const SAYFA_AD: Record<string, string> = { tahminler: "Tahminler", kgup: "KGÜP sayfası", santralim: "Santral ayarları", kurulus: "Ayarlar", veri: "Veri yükleme", finans: "Finansal etki", dogruluk: "Doğruluk", mutabakat: "Mutabakat", portfoyler: "Portföy" };
export const HAZIRLIK_DURUM_AD: Record<string, string> = { tamam: "tamam", eksik: "eksik", uygulanmaz: "uygulanmaz" };

/** TL gösterim koşulu kapalıyken neden: API `guven.neden` AYNEN (kalan şartı adlandırır, AT-41); başına yalnız sabit önek. */
export function tlYokNedeni(neden: string | null | undefined): string {
  const n = (neden ?? "").trim();
  return n ? `Yarın için maliyet senaryosu gösterilmiyor: ${n.endsWith(".") ? n : n + "."}` : "Yarın için maliyet senaryosu gösterilmiyor: aralık doğrulanmadı.";
}
/** FD-14 dili: tercih cümlesi API `tercih.metin` ile gelir; yoksa sabit olumsuzlama. Sayı türetilmez. */
export const FD14_NOT = "Bu bir senaryo farkıdır, kazanç vaadi değildir; fiyat yarının gün öncesi piyasası sonucuna göre değişir.";
export function tercihMetni(t: { metin?: string | null; guclu?: boolean } | null | undefined): string {
  const m = (t?.metin ?? "").trim();
  return m || "Seçenekler arasında güçlü tercih yok. " + FD14_NOT;
}

/** Kısa tarih «4 Ara», gün adıyla «4 Ara Cuma»; saat «15:30». */
export function gunKisa(iso: string | null | undefined, gunAdi = false): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  if (Number.isNaN(d.getTime())) return "—";
  return tarihBicimi("tr-TR", gunAdi ? { day: "numeric", month: "short", weekday: "long" } : { day: "numeric", month: "short" }).format(d);
}
export function gunUzun(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return Number.isNaN(d.getTime()) ? "—" : tarihBicimi("tr-TR", { day: "numeric", month: "long", year: "numeric" }).format(d);
}
export function saatKisa(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso); return Number.isNaN(d.getTime()) ? "—" : tarihBicimi("tr-TR", { hour: "2-digit", minute: "2-digit" }).format(d);
}
export function zamanKisa(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso); return Number.isNaN(d.getTime()) ? "—" : tarihBicimi("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(d);
}
/** Kalan süre: dakika → «2 sa 10 dk» / «35 dk» / «Kapandı». */
export function kalanSure(kalanDk: number | null | undefined, gecti: boolean): string {
  if (gecti || kalanDk == null || kalanDk <= 0) return "Kapandı";
  const sa = Math.floor(kalanDk / 60), dk = kalanDk % 60;
  return sa > 0 ? `${sa} sa ${dk} dk` : `${dk} dk`;
}
/** MWh tam sayı (eksende ve KPI'da); null → «—». */
export const mwh0 = (v: number | null | undefined): string => v == null || !Number.isFinite(v) ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(Math.round(v)))}`;
export const isaretliMwh = (v: number | null | undefined, ondalik = 0): string => v == null || !Number.isFinite(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${sayiTr(Math.abs(v), ondalik)}`;
export const yuzde = (v: number | null | undefined, hane = 1): string => v == null || !Number.isFinite(v) ? "—" : `%${sayiTr(Math.abs(v), hane)}`;
/** Sapma yönü sözcüğü: artı fazla üretim, eksi eksik (API işaret sözleşmesi: gerçekleşen − program). */
export const sapmaYonu = (v: number | null | undefined): string => v == null ? "" : v < 0 ? "eksik" : v > 0 ? "fazla" : "sapmasız";
/** Doğrulama (aralık) rozeti. */
export function aralikEtiketi(durum: string | null | undefined): { ad: string; sinif: "dogrulandi" | "dikkat" | "eksik" } {
  if (durum === "dogrulandi") return { ad: "Aralık doğrulandı", sinif: "dogrulandi" };
  if (durum === "dogrulanmadi") return { ad: "Aralık doğrulanmadı", sinif: "dikkat" };
  return { ad: "Aralık için veri yetersiz", sinif: "eksik" };
}
/** Sözcük sayımı (sözcük bütçesi testi): JSX kaynaktaki görünür dizgiler için kaba sayım. */
export const sozcukSayisi = (metin: string): number => metin.trim().split(/\s+/).filter((s) => /[A-Za-zÇĞİÖŞÜçğıöşü]/.test(s)).length;

/** T4.6 D4 (AS-1): karar (onay / ret / geri çekme) hatasının ekran metni — NEDEN ve YAPILACAK İŞ birlikte. İki ayrı kişi şartı sunucuda ve
 *  veritabanında zorlanır; burada yalnız sunucunun gerekçesi müşteri diline çevrilir (iç kural kodu ve ekip terimi ekrana çıkmaz). */
export function kararHataMetni(e: unknown): string {
  const m = e instanceof Error ? e.message : String(e ?? "");
  const durum = (e as { durum?: unknown } | null)?.durum;
  const kod = typeof durum === "number" ? durum : /^\s*403\b/.test(m) ? 403 : /^\s*409\b/.test(m) ? 409 : undefined;
  if (/kaydı açan kişi onaylayamaz/.test(m)) return "Bu kaydı siz açtınız; kaydı açan kişi kendi kaydını onaylayamaz ya da reddedemez. Kararı başka bir yönetici vermeli. Kayıt o zamana kadar onay bekler; bekleyen kayıtla dağılım sözleşmeye dayalı sayılmaz, varsayımsal olarak gösterilir. Kaydı isterseniz geri çekebilirsiniz.";
  if (/yalnız açan kişi geri çekebilir/.test(m)) return "Bekleyen kaydı yalnız açan kişi geri çekebilir. Yöneticiyseniz kaydı onaylayabilir ya da reddedebilirsiniz.";
  if (/admin (rolü )?gerekli|Yönetici rolü gerekir/.test(m)) return "Onay ve ret yalnız yönetici rolündedir. Kaydı bir yöneticinin karara bağlaması gerekir; kaydı siz açtıysanız geri çekebilirsiniz.";
  if (kod === 403) return "Bu işlem için yetkiniz yok; onay ve ret yöneticinin, geri çekme kaydı açanındır.";
  if (kod === 409) return "Kayıt artık onay beklemiyor.";
  return m.replace(/^\d{3}\s*/, "").replace(/\s*\([A-Z]{1,2}-\d+\)\s*$/, "") || "İşlem yapılamadı.";
}
