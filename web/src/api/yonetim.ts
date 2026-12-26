/** 24.10 Faz 2 — PLATFORM (PVQuant personeli) API istemcisi: /v1/yonetim/*.
 *  Müşteri istemcisinden (client.ts) AYRI jeton anahtarı (`pvq_platform_token`): iki yüz aynı tarayıcıda yan yana
 *  yaşar, müşteri 401 işleyicisi platform oturumunu düşürmez (ve tersi). Jeton `kapsam: platform` taşır; sunucu müşteri
 *  uçlarını bu jetona 403 ile kapatır. Örnek kipte (VITE_API_URL yok) yönetim yüzü yoktur: TABAN null → ekran bunu söyler. */
const _API_HAM = import.meta.env.VITE_API_URL as string | undefined;
export const PTABAN: string | null = _API_HAM == null ? null : _API_HAM === "." ? "" : _API_HAM;
const ANAHTAR = "pvq_platform_token";

export function platformJeton(): string | null { return localStorage.getItem(ANAHTAR); }
export function platformCikis(): void { localStorage.removeItem(ANAHTAR); }
/** A3/#2 (21.11): oturumun ikinci adımı — jetonun `yontem` iddiası (yalnız arayüz ipucu; yetki kararı sunucuda). Eski jetonda yok → "totp". */
export function oturumYontemi(): "totp" | "kurtarma" {
  try {
    const p = platformJeton()?.split(".")[1];
    if (!p) return "totp";
    const g = JSON.parse(atob(p.replace(/-/g, "+").replace(/_/g, "/"))) as { yontem?: string };
    return g.yontem === "kurtarma" ? "kurtarma" : "totp";
  } catch { return "totp"; }
}
let dusunce: (() => void) | null = null;
export function platformDusunce_kaydet(fn: (() => void) | null): void { dusunce = fn; }

export class YonetimHata extends Error { durum: number; constructor(durum: number, mesaj: string) { super(mesaj); this.durum = durum; } }

async function istek<T>(yol: string, method: "GET" | "POST" | "PUT" = "GET", govde?: unknown): Promise<T> {
  if (PTABAN == null) throw new YonetimHata(0, "Örnek kipte yönetim yüzü yok.");
  const j = platformJeton();
  let y: Response;
  try {
    y = await fetch(`${PTABAN}/v1/yonetim${yol}`, {
      method, body: govde === undefined ? undefined : JSON.stringify(govde),
      headers: { ...(j ? { Authorization: `Bearer ${j}` } : {}), ...(govde === undefined ? {} : { "Content-Type": "application/json" }) } });
  } catch {   // v2.608 (F5-D inceleme): ağ/sunucu yokken tarayıcının İngilizce «Failed to fetch» metni ekrana düşmesin
    throw new YonetimHata(0, "Sunucuya ulaşılamadı. Bağlantınızı kontrol edip yeniden deneyin.");
  }
  surumIsle(y.headers.get("x-pvq-yazilim"));   // 19.11 Bulgu 7 (inceleme): yönetim yüzü de sürüm kaymasını öğrenir (PlatformKabugu geçişte yeniden yükler)
  if (y.status === 401 && j) { platformCikis(); dusunce?.(); return new Promise<T>(() => {}); }
  if (!y.ok) {
    let mesaj = `${y.status} ${yol}`;
    try { const g = (await y.json()) as { detail?: unknown }; if (typeof g.detail === "string") mesaj = g.detail; } catch { /* gövde yok */ }
    throw new YonetimHata(y.status, mesaj);
  }
  return (await y.json()) as T;
}

export interface Ben { id: string; email: string; rol: "sahip" | "operator"; totp_aktif: boolean; son_giris: string | null; olusturma: string; kalan_kurtarma?: number | null }
export interface Kiraci { id: string; ad: string; plan: string; durum: string; olusturma: string; guncelleme: string | null; notlar: string | null;
  santral: number; kurulu_guc_kwp: number; kullanici: number; son_giris: string | null;
  /** P0 (26.12.2026, denetim 49 B2): abonelik durumu (yetki_service.durum_turet; Kullanım ekranıyla aynı kaynak) — `durum` kiracı hesabıdır */
  abonelik_durum?: string; abonelik_etiketi?: string; abonelik_bitis?: string | null }
export interface KiraciKullanici { id: string; email: string; rol: string; aktif: boolean; totp_aktif: boolean; son_giris: string | null; olusturma: string }
export interface KiraciSantral { id: string; ad: string; kapasite_kwp: number; tz: string; arsivli: boolean; olusturma: string; son_scada: string | null; son_kosu: string | null;
  /** v2.515: piyasa segmenti ve UEVÇB (params_json); segment yoksa KÜPST/DSG hesaplanamaz */
  segment?: string | null; uevcb?: string | null; kgup_yukumlu?: boolean | null;
  /** P0 (26.12.2026, denetim 49 B1/B3): salt okunur santral/veri türü (beyan yoksa varsayılan + beyan_edildi=false), künye özeti, AC sınırı */
  ac_limit_kw?: number | null; sinif?: SantralSinifOzeti; kunye?: KunyeOzeti | null }
export interface SantralSinifOzeti { santral_turu: string; veri_turu: string; santral_turu_etiketi: string; veri_turu_etiketi: string; tazelik_izlenir: boolean; beyan_edildi: boolean }
export interface KunyeOzeti { ac_kw: number | null; dc_kwp: number | null; lisans_durumu: string | null; devreye_alma_tarihi: string | null; dogrulama: string | null; kaynak: string | null; gecerli_bas: string }
export interface KiraciDetay { id: string; ad: string; plan: string; durum: string; notlar: string | null; olusturma: string; guncelleme: string | null; yonetici_2fa_zorunlu?: boolean;
  kullanicilar: KiraciKullanici[]; santraller: KiraciSantral[] }
export interface Kullanici extends KiraciKullanici { tenant_id: string; firma: string }
export interface Operator { id: string; email: string; rol: string; aktif: boolean; totp_aktif: boolean; son_giris: string | null; olusturma: string }
export interface Basvuru { id: string; eposta: string; santral_adi: string | null; kurulu_guc_kwp: number | null; okundu: boolean; created_at: string; kaynak?: string; kaynak_etiketi?: string }   // v2.609 (F6-D): kaynak
export interface DenetimKaydi { id: number; zaman: string; kapsam: string; aktor_id: string | null; aktor_eposta: string | null; tenant_id: string | null;
  eylem: string; nesne_tur: string | null; nesne_id: string | null; ayrinti: Record<string, unknown>; ip: string | null; kiraci_ad?: string | null }

// 25.10 Faz 3 — sistem izleme. Bayatlık HÜKÜMLERİ (bayat, taze, durum) uçtan gelir; arayüz eşik uydurmaz.
export interface SistemOzet {
  zaman: string;
  nabiz: { durum: "calisiyor" | "sessiz" | "yok"; son: string | null; yas_dk: number | null; ayrinti: Record<string, unknown>; aralik_dk: number; sessiz_dk: number };
  gece_turu: { taze: boolean; bayat_isler: string[]; son: string | null; esik_saat: number; uretici_isler: { kod: string; is: string; son_ok: string | null }[] };
  isler_24: { toplam: number; hata: number; atlandi?: number; bos_ok?: number };   // Faz 0 P0-06; G1 (Ü-1): atlanan ayrı
  meteo: { esik_saat: number; kaynaklar: { kaynak: string; son_indirme: string | null; nokta: number | null; satir: number | null; ilk: string | null; son_ts: string | null; yas_saat: number | null; bayat: boolean }[] };
  piyasa: { son_ts: string | null; son_guncelleme: string | null; satir: number; yas_saat: number | null; esik_saat: number; bayat: boolean;
    /** v2.516 (#4): EPİAŞ kimliği var mı (null = bilinmiyor), yön kapsamı (son yönlü saat, 7 günde yönlü/toplam saat, yön eksik mi), gün öncesi PTF ufku */
    kimlik?: boolean | null; yon_son?: string | null; yon_saat_7g?: number; saat_7g?: number; yon_bayat?: boolean; gop_son?: string | null };
  /** v2.516 (#3): platform izleme listesi — uzlaştırma/piyasa/bakım işleri, her biri kendi eşiğiyle; hüküm uçtan */
  izlenen?: { isler: { kod: string; is: string; siklik: string; esik_saat: number; son_ok: string | null; yas_saat: number | null;
    durum: "ok" | "esik_asimi" | "henuz_yok" | "beklenmiyor"; not: string | null }[]; bayat: string[] };
  yedek: { son_basarili: string | null; yas_saat: number | null; esik_saat: number; bayat: boolean; son_deneme: { zaman: string | null; tamam: boolean; ayrinti: string | null } | null };
  db: { boyut_bayt: number };
  santral: { etkin: number; arsivli: number };
}
export interface IsKaydi { id: string; kod: string; is: string; tenant_id: string | null; kiraci: string | null; plant_id: string | null; santral: string | null;
  zaman: string; sure_sn: number | null; tamam: boolean; durum: string; ayrinti: string | null }
export interface SantralEnvanter { id: string; ad: string; kapasite_kwp: number; tz: string; olusturma: string; tenant_id: string; kiraci: string; kiraci_durum: string;
  son_scada: string | null; son_kosu: string | null; son_hata: string | null; sorunlar: string[];
  /** v2.515: uzlaştırma hazırlığı — segment/UEVÇB ve yarının KGÜP arşivi (öneri sürümü, bildirilen, EAK) */
  segment?: string | null; uevcb?: string | null; kgup_yukumlu?: boolean | null;
  kgup_yarin?: { gun: string; oneri_surum: number | null; bildirilen: boolean; eak: boolean } }

// 25.10 Faz 4 — kullanım: sayaç türleri (dis_api, webhook, webhook_hata) + türetilmiş sayımlar (rapor, kosu, scada_saat, yukleme)
export interface KullanimToplam { dis_api: number; webhook: number; webhook_hata: number; rapor: number; kosu: number; scada_saat: number; yukleme: number;
  /** v2.516 (#6): KGÜP öneri sürümü (kgup_surum kaynak=pvquant) ve müşterinin yüklediği bildirilen dosya (kaynak=musteri) */
  kgup: number; kgup_bildirilen: number }
/** v2.516 (#5): müşteriler arası açık alarm özeti — okunmamış ve pencere_gun günden yeni; etiket arka uçtan */
/** v2.608 (Faz 5 F5-D): teknik sistem sağlığı — /sistem ham özeti + durum sözlüğü hükümleri (lib/durum.ts HIZMET_DURUMU). */
export interface SagDurum { durum: string; etiket: string; neden: string }
export interface SonIs { zaman: string | null; tamam: boolean; ayrinti: string | null }
export interface SistemSagligi {
  zaman: string; durum: string; etiket: string; sayim: Record<string, number>; sozluk_surumu: string; esik: Record<string, number>; not: string;
  bilesenler: {
    zamanlayici: SagDurum & { son: string | null; yas_dk: number | null };
    gece_isleri: SagDurum & { bayat: string[]; son: string | null; uretici_isler: { kod: string; is: string; son_ok: string | null }[]; is_hatasi_24: number };
    hava: SagDurum & { son_indirme: string | null; en_yeni_kosu: string | null; kaynak_sayisi: number; esik_saat: number; son_is: SonIs | null };
    epias: SagDurum & { kimlik: boolean | null; son_baglanti: SonIs | null; son_veri_alimi: string | null; en_yeni_kayit: string | null; yon_son: string | null; yon_saat_7g: number; gop_son: string | null; epias_uretim: SonIs | null };
    veritabani: SagDurum & { baglanti: SagDurum & { boyut_bayt: number }; yedek: SagDurum & { son_basarili: string | null; son_deneme: { zaman: string | null; tamam: boolean; ayrinti: string | null } | null; esik_saat: number }; yedek_dogrulama: SagDurum; hiz_sayaci?: SagDurum & { hata_sayisi: number; son_hata: string | null; son_basari: string | null };
      kunye?: SagDurum & { kosu: number; eksik: Record<string, number> };   // G5-P2 (25.11): koşu künyesi doluluğu (izlenebilirlik)
      yeniden_kurma?: SagDurum & { kosu: number; kurulabilir: number; kismi: number; kurulamaz: number };   // G5-P4 (26.11): son yayın koşusu yeniden kurulabilirliği
      kalibrasyon?: SagDurum & { esik_gun: number; uyari_gun?: number; sayim: Record<string, number>; santraller: { ad: string; mode: string | null; yas_gun: number | null; durum: string; yas_uyari?: boolean }[] };
      golge?: SagDurum & { etkin?: boolean; santral_sayisi?: number; kosu_7g?: number };   // C3: gölge pilotu görünürlüğü
      mod_c?: SagDurum & { uyari_sayisi?: number; kritik?: number; dikkat?: number; uyarilar?: { imza: string | null; seviye: string | null; metin: string | null }[] } };   // C4: Mod C izleme   // Tasarım A (26.11): kalibrasyon yaşı (danışma)
    sunucu: SagDurum & { api: SagDurum; hata_gunlugu: SagDurum; is_hatalari: SagDurum };
  };
  sureler: { is: string; kod: string; n: number; hata: number; ort_sn: number | null; en_uzun_sn: number | null; son: string | null }[];
  ham: SistemOzet;
}
/** v2.608 (Faz 5 F5-C/D): müşteri hizmet sağlığı — santral × beş boyut, kuruluş/portföy/platform toplamları (hizmet_sagligi_service). */
export interface HsBoyut extends SagDurum { [k: string]: unknown }
export interface HsSantral { id: string; ad: string; kapasite_kwp: number; tenant_id: string; kiraci: string; kiraci_durum: string; segment: string | null;
  durum: string; etiket: string; eylem_gereken: string[]; boyutlar: Record<string, HsBoyut> }
export interface HsGrup { id: string; ad: string; santral: number; durum: string; etiket: string; sayim: Record<string, number>;
  boyut: Record<string, { durum: string; sayim: Record<string, number> }>; dikkat_santral: { id: string; ad: string; durum: string; eylem_gereken: string[] }[]; tur?: string; tenant_id?: string }
export interface HizmetSagligi { zaman: string; yarin?: string; donem?: string; pencere?: { durum?: string } | null; santraller: HsSantral[]; kuruluslar: HsGrup[]; portfoyler: HsGrup[];
  ozet: { santral: number; kurulus?: number; durum: string; etiket: string; sayim: Record<string, number>; boyut: Record<string, { durum: string; sayim: Record<string, number> }>; dikkat_kurulus?: number };
  boyutlar?: string[]; esik: Record<string, number>; sozluk_surumu: string; not?: string }
export interface AlarmOzet { acik: number; musteri: number; santral: number; en_eski: string | null; pencere_gun: number;
  kurallar: { kural: string; etiket: string; adet: number; musteri: number }[] }
/** v2.609 (Faz 6 F6-B): kota durumu uçtan (yetki_service.kota_durumu) — limit null sınırsız, kullanım null ölçülmüyor; kaynak plan | ezme (sözleşme) */
import { surumIsle } from "./client";   // 19.11 Bulgu 7
import type { KotaDurum } from "./types";
export type { KotaDurum };   // F6-D: tek tanım api/types.ts (müşteri ve platform)
export type KotaAlani = "santral" | "kullanici" | "portfoy" | "ac_mw" | "aylik_dis_api" | "aylik_rapor" | "aylik_isleme_saat";
export interface KullanimAnlik { santral: number; ac_mw: number; ac_eksik_santral: number; kullanici: number; portfoy: number }
export interface KullanimKiraci { id: string; ad: string; plan: string; durum: string; etkin_anahtar: number; etkin_webhook: number; son_api_kullanim: string | null;
  bu_ay: KullanimToplam; onceki_ay: KullanimToplam;
  abonelik_durum: string; abonelik_etiketi: string; anlik: KullanimAnlik; kotalar: Record<KotaAlani, KotaDurum> }   // v2.609 (F6-B)
export interface KullanimOzet { ay: string; onceki_ay: string; turler: string[]; kiracilar: KullanimKiraci[]; kota_alanlari: KotaAlani[]; kota_sozlugu: Record<string, string> }
export interface KullanimGunler { ay: string; tenant_id: string; ad: string | null; gunler: ({ gun: string } & KullanimToplam)[] }

// 26.10 Faz 5 — planlar (uyarı kipi) + kimliğe bürünme
export type PlanLimitAlani = "santral_limit" | "kullanici_limit" | "api_rpm_limit" | "aylik_rapor_limit" | "aylik_dis_api_limit"
  | "ac_mw_limit" | "portfoy_limit" | "aylik_isleme_saat_limit";   // v2.609 (F6-B): üç yeni kota
export interface Plan { ad: string; baslik: string; santral_limit: number | null; kullanici_limit: number | null; api_rpm_limit: number | null;
  aylik_rapor_limit: number | null; aylik_dis_api_limit: number | null; ac_mw_limit: number | null; portfoy_limit: number | null; aylik_isleme_saat_limit: number | null;
  notlar: string | null; sira: number; guncelleme: string; kiraci: number;
  moduller: Record<string, { dahil: boolean; sinir: Record<string, unknown> | null; ad?: string; durum?: string | null; durum_etiketi?: string | null }> }   // v2.609 (F6-B): plan → modül varsayılanları, ad/durum sözlükten (salt okunur; düzenleme F6-C)
/** v2.609 (Faz 6 F6-A/C): kiracı abonelik hakları (yetki_service.haklar platform görünümü + yalnız-ekleme geçmiş). Hükümler ve sözcükler uçtan. */
export interface AbonelikModul { ad: string; dahil: boolean; kaynak: "plan" | "ek" | "cikar" | "yok"; sinir: Record<string, unknown> | null; durum: string; durum_etiketi: string }
export interface AbonelikGecmis { id: number; zaman: string; aktor: string | null; eylem: string; eski: Record<string, unknown> | null; yeni: Record<string, unknown> | null; gerekce: string | null }
export interface Abonelik { tenant_id: string; kiraci: string; plan: { ad: string; baslik: string }; durum: string; durum_etiketi: string; kayit_durumu: string | null; kayit_var: boolean;
  tarihler: { baslangic: string | null; bitis: string | null; pilot_bitis: string | null; kalan_gun: number | null };
  moduller: Record<string, AbonelikModul>; kotalar: Record<KotaAlani | "api_rpm", KotaDurum>; kullanim: Record<string, number | null | string>; uyarilar: string[]; zorlama: "uyari" | "zorla";
  sozlesme: { notu: string | null; teklif_ref: string | null; kota_ezme: Record<string, number | null>; modul_ek: string[]; modul_cikar: string[]; guncelleme: string | null; guncelleyen: string | null };
  sozluk: { durumlar: Record<string, string>; kota_durumlari: Record<string, string> }; zaman: string; gecmis: AbonelikGecmis[] }
export interface AbonelikGuncelle { plan?: string; bitis?: string | null; pilot_bitis?: string | null; modul_ek?: string[]; modul_cikar?: string[]; kota_ezme?: Record<string, number | null>;
  sozlesme_notu?: string | null; teklif_ref?: string | null; durum?: "aktif" | "askida" | "feshedildi"; gerekce: string }
export interface Temsil { token: string; tenant_id: string; kiraci: string; sure_dk: number; bitis: string }
// v2.520 (P5a) — YEKDEM aylık fiyat ilanı (7189 sayılı CK) ve TCMB kur arşivi; band konumu uçtan (bir önceki ayın ortalama USD alış kuruyla)
export interface YekdemFiyat { ay: string; tesis_tipi: string; fiyat_kr_kwh: number; yerli_katki_kr_kwh: number | null; kaynak: string | null; guncelleme: string | null;
  bant: { durum: "icinde" | "tabanda" | "tavanda" | "kur_yok"; usd_cent: number | null; kur_ortalama: number | null; kur_ayi: string; taban_cent: number; tavan_cent: number; taban_kr: number | null; tavan_kr: number | null;
    kur_gun?: number | null; kur_beklenen?: number | null; kur_eksik_gun?: string[] };
  /** kayıt güvenilirliği uçtan: resmi (EPİAŞ duyurusu, tarihli, kayıt zamanıyla tutarlı) | elle | dogrulanmamis (kaynak yok / tarih yok / tarih gelecekte ya da kayıttan sonra) */
  kayit: { durum: "resmi" | "elle" | "dogrulanmamis"; neden: string } }
export interface YekdemYonetim { bugun: string; fiyatlar: YekdemFiyat[]; bekleyen: { ay: string; tesis_tipi: string }[]; tesis_tipleri: string[]; tesis_etiket: Record<string, string>; bant_cent: Record<string, [number, number]>;
  baslangic_kr: Record<string, [number, number]>; kaynak_notu: string;
  kaynaklar: { epias_url: string; epias_baslik: string; tcmb_url: string; mevzuat: string };
  kur: { son_gun: string | null; son_usd_alis: number | null; son_eur_alis: number | null; gun_sayisi: number; ilk_gun: string | null; eksik_is_gunu_30: string[]; kaynak: string; kaynak_url?: string } }

/** Sorgu dizesi: boş/undefined alanlar atlanır. */
const sorgu = (p: Record<string, unknown>): string => {
  const q = Object.entries(p).filter(([, v]) => v !== undefined && v !== "" && v !== false).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
  return q ? "?" + q : "";
};

export const yonetim = {
  /** "hata" | "iki_adim" | "kilit" (429, R2) | { rol, email, iki_adim_kurulmali } — jeton depoya yazılır */
  giris: async (email: string, sifre: string, kod?: string): Promise<"hata" | "iki_adim" | "kilit" | { rol: string; email: string; iki_adim_kurulmali: boolean; ikinci_adim?: string | null; kurtarma_kalan?: number; kurtarma_uyari?: string | null }> => {
    if (PTABAN == null) return "hata";
    const y = await fetch(`${PTABAN}/v1/yonetim/giris`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, sifre, ...(kod ? { kod } : {}) }) });
    if (y.status === 429) return "kilit";   /* R2 QA İ-3: hesap/IP sınırı — «parola hatalı» değil */
    if (!y.ok) return "hata";
    const g = (await y.json()) as { token?: string; rol?: string; email?: string; iki_adim_gerekli?: boolean; iki_adim_kurulmali?: boolean;
      ikinci_adim?: string | null; kurtarma_kalan?: number; kurtarma_uyari?: string | null };
    if (g.iki_adim_gerekli) return "iki_adim";
    if (!g.token) return "hata";
    localStorage.setItem(ANAHTAR, g.token);
    return { rol: g.rol ?? "", email: g.email ?? email, iki_adim_kurulmali: !!g.iki_adim_kurulmali,
      ikinci_adim: g.ikinci_adim ?? null, kurtarma_kalan: g.kurtarma_kalan, kurtarma_uyari: g.kurtarma_uyari ?? null };   /* A3 (QA İ-2): uyarı giriş ekranında gösterilir */
  },
  oturumYenile: async (): Promise<{ rol: string; email: string; iki_adim_kurulmali: boolean } | null> => {
    try { const y = await istek<{ token: string; rol: string; email: string; iki_adim_kurulmali: boolean }>("/oturum/yenile", "POST");
      localStorage.setItem(ANAHTAR, y.token); return { rol: y.rol, email: y.email, iki_adim_kurulmali: y.iki_adim_kurulmali }; } catch { return null; }
  },
  ben: (): Promise<Ben> => istek("/ben"),
  parolaDegistir: (eski: string, yeni: string): Promise<{ tamam: boolean }> => istek("/parola", "POST", { eski, yeni }),
  ikiAdimBaslat: (): Promise<{ secret: string; otpauth_uri: string }> => istek("/iki-adim/baslat", "POST"),
  ikiAdimDogrula: (kod: string): Promise<{ tamam: boolean; kurtarma_kodlari: string[] }> => istek("/iki-adim/dogrula", "POST", { kod }),
  /** A3 (21.11): kurtarma kodu rotasyonu (TOTP şart) ve kurtarma oturumundan doğrulayıcıyı yeniden kurma. */
  ikiAdimKurtarmaYenile: (kod: string): Promise<{ kurtarma_kodlari: string[] }> => istek("/iki-adim/kurtarma-yenile", "POST", { kod }),
  ikiAdimYenidenKur: (g: { sifre?: string; kod?: string }): Promise<{ secret: string; otpauth_uri: string }> => istek("/iki-adim/yeniden-kur", "POST", g),
  operatorler: (): Promise<{ operatorler: Operator[]; roller: string[] }> => istek("/operatorler"),
  // 26.10 denetim-3: rol=sahip ve iki_adim_sifirla için aktörün parolası + kodu (yeniden doğrulama; çalınmış jeton yetmez)
  operatorEkle: (email: string, rol: string, dogrulama?: { sifre: string; kod: string }): Promise<Operator & { gecici_parola: string }> => istek("/operatorler", "POST", { email, rol, ...dogrulama }),
  operatorGuncelle: (id: string, g: { rol?: string; aktif?: boolean; iki_adim_sifirla?: boolean; sifre?: string; kod?: string }): Promise<{ tamam: boolean }> => istek(`/operatorler/${id}`, "PUT", g),
  kiracilar: (): Promise<{ kiracilar: Kiraci[] }> => istek("/kiracilar"),
  kiraciOlustur: (firma: string, yonetici_eposta: string, plan: string): Promise<{ tenant_id: string; user_id: string; davet_gonderildi: boolean; davet_baglantisi?: string; not?: string }> =>
    istek("/kiracilar", "POST", { firma, yonetici_eposta, plan }),
  kiraci: (id: string): Promise<KiraciDetay> => istek(`/kiracilar/${id}`),
  kiraciGuncelle: (id: string, g: { ad?: string; plan?: string; durum?: string; notlar?: string }): Promise<{ tamam: boolean }> => istek(`/kiracilar/${id}`, "PUT", g),
  kullanicilar: (q = "", limit = 100): Promise<{ kullanicilar: Kullanici[] }> => istek(`/kullanicilar?q=${encodeURIComponent(q)}&limit=${limit}`),
  kullaniciGuncelle: (id: string, g: { aktif?: boolean; rol?: string }): Promise<{ tamam: boolean }> => istek(`/kullanicilar/${id}`, "PUT", g),
  kullaniciParolaBaglantisi: (id: string): Promise<{ gonderildi: boolean; baglanti?: string; not?: string }> => istek(`/kullanicilar/${id}/parola-sifirlama`, "POST"),
  kullaniciIkiAdimSifirla: (id: string): Promise<{ tamam: boolean }> => istek(`/kullanicilar/${id}/iki-adim-sifirla`, "POST"),
  basvurular: (): Promise<{ basvurular: Basvuru[] }> => istek("/basvurular"),
  basvuruOkundu: (id: string): Promise<{ tamam: boolean }> => istek(`/basvurular/${id}/okundu`, "POST"),
  denetim: (p: { tenant_id?: string; eylem?: string; kapsam?: string; limit?: number; once_id?: number; eylem_haric?: string } = {}): Promise<{ kayitlar: DenetimKaydi[] }> =>
    istek(`/denetim${sorgu(p)}`),
  // 25.10 Faz 3 — sistem izleme (salt okunur)
  sistem: (): Promise<SistemOzet> => istek("/sistem"),
  // v2.608 (Faz 5 F5-D): iki ayrı sağlık görünümü — teknik (sistem) ve müşteri hizmeti; ikisi de salt okunur
  sistemSagligi: (): Promise<SistemSagligi> => istek("/sistem-sagligi"),
  hizmetSagligi: (p: { tenant_id?: string; yalniz_sorunlu?: boolean } = {}): Promise<HizmetSagligi> => istek(`/hizmet-sagligi${sorgu(p)}`),
  alarmlar: (): Promise<AlarmOzet> => istek("/alarmlar"),
  isler: (p: { saat?: number; yalniz_hata?: boolean; job?: string; tenant_id?: string; limit?: number; plant_id?: string } = {}): Promise<{ isler: IsKaydi[]; pencere_saat: number; is_turleri: { kod: string; is: string }[] }> =>
    istek(`/isler${sorgu(p)}`),
  santraller: (sorunlu = false): Promise<{ santraller: SantralEnvanter[]; esik: { scada_saat: number; kosu_saat: number }; toplam: number; yarin?: string }> =>
    istek(`/santraller${sorgu({ sorunlu })}`),
  // 25.10 Faz 4 — kullanım (salt okunur); ay 'YYYY-MM', boşsa bu ay
  kullanim: (ay?: string): Promise<KullanimOzet> => istek(`/kullanim${sorgu({ ay })}`),
  kullanimGunler: (tenant_id: string, ay?: string): Promise<KullanimGunler> => istek(`/kullanim${sorgu({ tenant_id, ay })}`),
  // 26.10 Faz 5
  planlar: (): Promise<{ planlar: Plan[]; limit_alanlari: PlanLimitAlani[] }> => istek("/planlar"),
  planGuncelle: (ad: string, g: Partial<Record<PlanLimitAlani, number>> & { baslik?: string; notlar?: string; sinirsiz?: PlanLimitAlani[] }): Promise<Plan> => istek(`/planlar/${ad}`, "PUT", g),
  temsil: (tenant_id: string): Promise<Temsil> => istek(`/kiracilar/${tenant_id}/temsil`, "POST"),
  // v2.609 (Faz 6 F6-A/C): abonelik hakları (salt okunur) + yaşam döngüsü eylemi (gerekçe zorunlu; fesih sahip) + plan modül varsayılanları (sahip)
  abonelik: (tenant_id: string): Promise<Abonelik> => istek(`/kiracilar/${tenant_id}/abonelik`),
  abonelikGuncelle: (tenant_id: string, g: AbonelikGuncelle): Promise<{ tamam: boolean; degisen: Record<string, { eski: string; yeni: string }>; abonelik: Abonelik }> => istek(`/kiracilar/${tenant_id}/abonelik`, "PUT", g),
  planModulGuncelle: (ad: string, moduller: Record<string, { dahil: boolean; sinir?: Record<string, unknown> | null }>): Promise<Plan> => istek(`/planlar/${ad}/moduller`, "PUT", { moduller }),
  // v2.520 (P5a) — YEKDEM ilanı ve kur arşivi (operatör de yazar; denetim izine düşer)
  yekdem: (): Promise<YekdemYonetim> => istek("/yekdem"),
  yekdemFiyat: (g: { ay: string; tesis_tipi: string; fiyat_kr_kwh: number; yerli_katki_kr_kwh: number | null; kaynak: string | null }): Promise<YekdemFiyat> => istek("/yekdem-fiyat", "PUT", g),
  kurDoldur: (bas: string, bit: string): Promise<{ yazilan: number; bulunamayan: string[]; bas: string; bit: string }> => istek("/kur-doldur", "POST", { bas, bit }),
};
/** Göreli yaş: «3 dk önce», «5 saat önce», «2 gün önce»; null «—». Hüküm değil, okunurluk. */
export { yasTr, zamanTr } from "../lib/bicim";   // 26.10 ortak sözlük: iki panel aynı biçimleyici
