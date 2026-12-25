/** P6 V2 (portföy/toplayıcı paketi 6.1–6.10) — saf yardımcılar: modül görünürlüğü, altı durum sınıflaması, biçimleme ve özetler.
 *  Hesap yok: tutar ve enerji sunucudan geldiği gibi yazılır. Eksik değer «—»dir, 0 değildir; kısmi toplam tam toplam gibi gösterilmez.
 *  Görünürlük kararı yalnız GÖSTERİM içindir; yetki her istekte sunucuda denetlenir. */
import { zamanTr } from "./bicim.ts";   // an yazımı ürünün tek kuralından: piyasa saati + dilim etiketi

export type P6Modul = "erisim" | "toplu" | "risk" | "program" | "belge" | "rapor" | "dagilim" | "bildirim" | "webhook" | "olcek";
export const P6_SIRA: readonly P6Modul[] = ["erisim", "toplu", "risk", "program", "belge", "rapor", "dagilim", "bildirim", "webhook", "olcek"];
export const P6_AD: Record<P6Modul, { ad: string; soru: string }> = {
  erisim: { ad: "Erişim izinleri", soru: "Kim, hangi veriyi okuyabilir?" },
  toplu: { ad: "Toplu yükleme", soru: "Santral ve üyelikleri dosyadan ekle" },
  risk: { ad: "Dönem riski", soru: "Gelecek hafta ya da ay ne kadar sapabilir?" },
  program: { ad: "Günlük program dosyaları", soru: "Yarının programı ve kapasitesi hazır mı?" },
  belge: { ad: "Uzlaştırma belgesi", soru: "Belgedeki tutar hesapla uyuşuyor mu?" },
  rapor: { ad: "Aylık rapor", soru: "Ay nasıl kapandı?" },
  dagilim: { ad: "Üye belgeleri", soru: "Her üyenin payı ve belgesi" },
  bildirim: { ad: "Bildirimler", soru: "Dikkat isteyen ne var?" },
  webhook: { ad: "Dış bildirim", soru: "Olaylar kime iletiliyor?" },
  olcek: { ad: "Sistem durumu", soru: "Saklanan sonuçların sayaçları" },
};
export type P6Durum = { p6: boolean; moduller: { kod: string; ad: string }[]; kuruluslar_arasi: boolean; sentetik_profil: boolean; webhook_teslim: boolean; rol?: string | null; surum?: string };

export const yazabilirMi = (rol: string | null | undefined): boolean => rol === "editor" || rol === "admin";
export const yoneticiMi = (rol: string | null | undefined): boolean => rol === "admin";

/** Ekranda gösterilecek modüller: sunucunun etkin listesi ∩ role ve portföy türüne uygun olanlar. Uzlaştırma belgesi yalnız DSG portföyünde;
 *  üye belgeleri yalnız DSG ve toplayıcıda; dış bildirim ve sistem durumu yalnız yöneticide. Durum yoksa ya da paket kapalıysa hiçbiri. */
export function gorunurModuller(d: P6Durum | null | undefined, rol: string | null | undefined, portfoyTuru: string | null | undefined): P6Modul[] {
  if (!d || d.p6 !== true) return [];
  const etkin = new Set(d.moduller.map((m) => m.kod));
  return P6_SIRA.filter((m) => {
    if (!etkin.has(m)) return false;
    if (m === "belge") return portfoyTuru === "dsg";
    if (m === "dagilim") return portfoyTuru === "dsg" || portfoyTuru === "toplayici";
    if (m === "webhook" || m === "olcek") return yoneticiMi(rol);
    return true;
  });
}

/** Altı durum: yükleniyor · boş · kısmi · yetkisiz · başarısız · başarı. `bos` ve `kismi` içeriğe göre çağıran tarafından seçilir. */
export type Yuk<T> = { durum: "yukleniyor" } | { durum: "hazir"; veri: T } | { durum: "yetkisiz"; mesaj: string } | { durum: "yok"; mesaj: string } | { durum: "hata"; mesaj: string; kod?: number };
export const YUKLENIYOR = { durum: "yukleniyor" } as const;

/** HTTP hatasından durum. 403 yetkisiz; 404 «bu kayıt yok ya da size açık değil»; 409 ve 422 sunucunun gerekçesiyle; ötekiler genel hata. Jargon ve durum kodu metne yazılmaz. */
export function hataDurumu<T>(http: number | undefined, mesaj?: string | null): Yuk<T> {
  const m = (mesaj ?? "").trim(); const anlamli = m.length > 0 && !/^\d{3}\b/.test(m);
  if (http === 403) return { durum: "yetkisiz", mesaj: anlamli ? m : "Bu bölüm rolünüze açık değil." };
  if (http === 404) return { durum: "yok", mesaj: anlamli ? m : "Kayıt bulunamadı ya da kuruluşunuza açık değil." };
  if (http === 409 || http === 422 || http === 413) return { durum: "hata", mesaj: anlamli ? m : "İstek bu hâliyle işlenemedi; girdileri kontrol edin.", kod: http };
  return { durum: "hata", mesaj: "Yanıt alınamadı; bağlantıyı kontrol edip yeniden deneyin.", kod: http };
}

// ---------------------------------------------------------------- biçim (eksik = «—»)
const TIRE = "—";
const sayi = (v: unknown): number | null => {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
};
export function sayiYaz(v: unknown, ondalik = 2): string {
  const n = sayi(v);
  if (n === null) return TIRE;
  return `${n < 0 ? "−" : ""}${Math.abs(n).toLocaleString("tr-TR", { minimumFractionDigits: ondalik, maximumFractionDigits: ondalik })}`;
}
export const tlYaz = (v: unknown): string => sayiYaz(v, 2);
export const mwhYaz = (v: unknown): string => sayiYaz(v, 3);
export const yuzdeYaz = (v: unknown, ondalik = 1): string => { const s = sayiYaz(v, ondalik); return s === TIRE ? TIRE : `%${s}`; };
export function gunYaz(v: string | null | undefined): string {
  if (!v || !/^\d{4}-\d{2}-\d{2}/.test(v)) return TIRE;
  return `${v.slice(8, 10)}.${v.slice(5, 7)}.${v.slice(0, 4)}`;
}
/** ISO an → «GG.AA.YYYY SS:DD» (metindeki saat aynen; dilim çevirisi yapılmaz, etiket çağırana aittir). */
/** An: sunucu UTC ya da dilimli ISO gönderir; ekranda HER ZAMAN piyasa saatiyle (TSİ) ve dilim etiketiyle yazılır (ürünün `zamanTr` kuralı). Metni kesip yazmak UTC'yi TSİ gibi gösterirdi. */
export function anYaz(v: string | null | undefined): string {
  if (!v || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(v) || Number.isNaN(new Date(v).getTime())) return TIRE;
  return zamanTr(v);
}
/** Yalnız saat: «SS:DD TSİ». `anYaz` çıktısını sabit konumdan kesmez (boş ya da bozuk değerde «—» döner; kesme o durumda boş metin bırakıyordu). */
export function saatYaz(v: string | null | undefined): string {
  const a = anYaz(v); const i = a.indexOf(" ");
  return a === TIRE || i < 0 ? TIRE : a.slice(i + 1);
}
export const ayKodu = (v: string): boolean => /^\d{4}-(0[1-9]|1[0-2])$/.test(v);
export function oncekiAy(bugun: string): string {
  const y = Number(bugun.slice(0, 4)), a = Number(bugun.slice(5, 7));
  return a === 1 ? `${y - 1}-12` : `${y}-${String(a - 1).padStart(2, "0")}`;
}

// ---------------------------------------------------------------- ön hesap (K-1)
export const ON_HESAP_ETIKETI = "Ön hesap — kurum teyidi bekliyor";
type K1 = { etiket?: string; durum?: string; donem?: { bas?: string; bit?: string }; kullanim_notu?: string } | null | undefined;
/** Sunucudan gelen ön hesap durumu → şerit metni; yoksa null. Etiket sunucununkidir; istemci etiket uydurmaz. */
export function onHesapSeridi(k1: K1): { etiket: string; aciklama: string } | null {
  if (!k1 || k1.durum !== "on_hesap" || !k1.etiket) return null;
  const d = k1.donem;
  return { etiket: k1.etiket, aciklama: `${d?.bas ? `${gunYaz(d.bas)} – ${gunYaz(d.bit ?? d.bas)} teslim günleri. ` : ""}${k1.kullanim_notu ?? "Kesin toplam, kapanış, fatura ve uyarı eşiği olarak kullanılmaz."}` };
}

// ---------------------------------------------------------------- 6.1 dönem riski
export type RiskSonuc = { ad: string; durum: string; neden?: string | null; artik_q10_mwh?: number | null; artik_q90_mwh?: number | null; p10_mwh?: number | null; p50_mwh?: number | null; p90_mwh?: number | null; bant_mwh?: number | null };
export type RiskYaniti = { durum: string; not?: string; donem?: { kod: string; bas: string; bit: string; gun: number }; kapsam?: { uye: number; hesaba_giren: number; eksik: number; tam: boolean; not?: string; ortak_gun?: number; eksik_uyeler?: { ad: string; neden: string }[] };
  sonuclar?: Record<string, RiskSonuc>; merkez?: { p50_mwh: number | null; neden?: string | null }; k1?: K1; onbellek?: string; yontem_etiketi?: string; tl_senaryo?: { acik: boolean; neden?: string | null; not?: string | null };
  sinav?: { durum: string; durum_ad?: string }; uye_kaynaklari?: { ad: string; tur: string; neden?: string | null }[]; blok?: { gerekce?: string } };
export const RISK_DURUM_AD: Record<string, string> = { ok: "Hesaplandı", kismi: "Kısmi: eksik üye var", yetersiz_veri: "Yetersiz veri", uye_yok: "Üye yok" };
export function riskOzeti(r: RiskYaniti): { tur: "bos" | "kismi" | "tam" | "yetersiz"; baslik: string; satirlar: { ad: string; alt: string; ust: string; bant: string; aralik: string; durum: string; neden: string | null }[]; eksikler: { ad: string; neden: string }[] } {
  const tur = r.durum === "uye_yok" ? "bos" : r.durum === "ok" ? "tam" : r.durum === "kismi" ? "kismi" : "yetersiz";
  const sira = ["tahmini", "tam_bagimli", "bagimsiz"];
  const satirlar = sira.filter((k) => r.sonuclar?.[k]).map((k) => { const s = r.sonuclar![k];
    return { ad: s.ad, alt: mwhYaz(s.p10_mwh), ust: mwhYaz(s.p90_mwh), bant: mwhYaz(s.bant_mwh), aralik: s.artik_q10_mwh == null || s.artik_q90_mwh == null ? TIRE : `${mwhYaz(s.artik_q10_mwh)} … ${mwhYaz(s.artik_q90_mwh)}`,
      durum: s.durum === "ok" ? "hesaplandı" : "hesaplanamadı", neden: s.neden ?? null }; });
  return { tur, baslik: RISK_DURUM_AD[r.durum] ?? r.durum, satirlar, eksikler: r.kapsam?.eksik_uyeler ?? [] };
}

// ---------------------------------------------------------------- 6.2 portföy programı
export type ProgramBirim = { uevcb: string; durum: string; toplam_mwh: number | null; kurulu_guc_mw?: number | null; uye_adlari: string[]; engeller: unknown[]; uyarilar?: unknown[]; dosyalar?: Record<string, { ad: string; yol: string; etiket?: string }> };
export type ProgramYaniti = { durum: string; gun: string; etiket?: string; birimler: ProgramBirim[]; eksikler: unknown[]; uzlasma: { kapsam: string; portfoy_toplami_mwh: number | null; kismi_toplam_mwh: number | null; kismi_not: string | null; uye_sayisi: number; tamam_uye: number; tutarli: boolean | null };
  etiketler?: { kurum: string; calisma: string; ceyrek: string }; iletim?: string; k3?: { not: string }; baglam?: { saatler?: { secili?: { saat: string; profil_adi: string; an_tsi: string }; son_saat_gecti?: boolean; uyari?: string | null } }; uyeler?: { ad: string; durum: string; engeller: unknown[]; kosu?: { kaynak?: string } }[] };
const metinOl = (x: unknown): string => typeof x === "string" ? x : x && typeof x === "object" ? String((x as { metin?: unknown; neden?: unknown; ad?: unknown }).metin ?? (x as { neden?: unknown }).neden ?? (x as { ad?: unknown }).ad ?? JSON.stringify(x)) : String(x);
export function programOzeti(p: ProgramYaniti): { tur: "bos" | "kismi" | "tam"; kapsam: string; toplam: string; toplamNotu: string | null; kaydedilebilir: boolean; kismiKaydedilebilir: boolean; kismiToplam: string; engeller: string[] } {
  const u = p.uzlasma; const tam = p.durum === "tamam" && u.portfoy_toplami_mwh != null;
  const tur = u.uye_sayisi === 0 ? "bos" : tam ? "tam" : "kismi";
  // Üye düzeyindeki neden üyenin adıyla yazılır: aynı neden birkaç üyede tekrarlanınca hangisine ait olduğu kaybolmasın. Yinelenen satır bir kez gösterilir.
  const uyeli = (e: unknown): string => { const ad = e && typeof e === "object" ? (e as { ad?: unknown }).ad : null; const m = metinOl(e); return typeof ad === "string" && ad && m !== ad ? `${ad}: ${m}` : m; };
  const engeller = [...new Set([...p.birimler.flatMap((b) => b.engeller.map((e) => `${b.uevcb}: ${metinOl(e)}`)), ...(p.eksikler ?? []).map(uyeli)])];
  // Kısmi kayıt: en az bir birim tamamsa, AÇIK uyarıyla kaydedilebilir (sunucu «kısmi» diye işaretler; tamamlanmış dosya vermez, yalnız tamamlanan birimlerinkini).
  const tamamBirim = p.birimler.filter((b) => b.durum === "tamam").length;
  return { tur, kapsam: u.kapsam, toplam: mwhYaz(u.portfoy_toplami_mwh), kaydedilebilir: tam, kismiKaydedilebilir: tur === "kismi" && tamamBirim > 0, kismiToplam: mwhYaz(u.kismi_toplam_mwh),
    toplamNotu: tam ? null : (u.kismi_not ?? "Portföy toplamı tamamlanmadı; eksik üyenin değeri 0 sayılmaz."), engeller };
}

// ---------------------------------------------------------------- 6.2 bildirilen program ve karşılaştırma
export type BildirilenOnizleme = { durum: string; kapsam_ozeti: string; etiket: string; satir_sayisi: number; gecerli_satir: number; birim_onayi_gerekli: boolean; dosya: { ad: string | null; tur_adi: string };
  hatalar: { kod: string; metin: string; satir: number | null }[]; uyarilar: string[]; icerik: { toplam_mwh: number | null; tam_kapsam: boolean; eksik_birimler: string[] } };
/** Önizleme özeti: sorun varken ya da birim belirsizken kayıt açılmaz. Kısmi kapsam kaydedilebilir ama «tam» diye gösterilmez. */
export function bildirilenOzeti(o: BildirilenOnizleme): { tur: "hazir" | "hatali" | "birim_onayi"; onaylanabilir: boolean; cumle: string; toplam: string; kapsam: string } {
  const tur = o.birim_onayi_gerekli ? "birim_onayi" : o.durum === "gecerli" && o.hatalar.length === 0 ? "hazir" : "hatali";
  const kapsam = o.icerik.tam_kapsam ? "portföyün bütün birimleri dosyada" : o.icerik.eksik_birimler.length > 0 ? `dosyada olmayan birim: ${o.icerik.eksik_birimler.join(", ")}` : "kapsam tam değil";
  const cumle = tur === "hazir" ? `${o.gecerli_satir} satır kaydedilmeye hazır. Onaylamadan hiçbir kayıt oluşmaz.`
    : tur === "birim_onayi" ? "Dosyadaki değerlerin birimi kendiliğinden belirlenemedi; birimi seçip yeniden önizleyin." : `${o.hatalar.length} sorun bulundu; sorun varken hiçbir kayıt oluşmaz.`;
  return { tur, onaylanabilir: tur === "hazir", cumle, toplam: mwhYaz(o.icerik.toplam_mwh), kapsam };
}
export type ProgramKarsilastirma = { durum: string; gun: string; neden?: string | null; not?: string | null; bildirilen: { surum: number } | null; calisma: { surum: number; durum: string } | null;
  birimler: { uevcb: string; durum: string; hesaplanan_mwh: number | null; bildirilen_mwh: number | null; mutlak_fark_mwh: number | null; fark_orani_pct: number | null; payda?: string;
    saatler: { saat: number; hesaplanan_mw: number | null; bildirilen_mw: number | null; fark_mw: number | null }[] }[] };
export type BildirilenYaniti = { surumler: { kayit_id: string; surum: number; dosya_adi: string | null; dosya_turu: string; olusturma_zamani: string; toplam_mwh: number | null; tam_kapsam: boolean; etiket: string }[];
  karsilastirma: ProgramKarsilastirma | null };
/** Karşılaştırma yalnız sunucu «ok» derse gösterilir; değilse neden yazılır ve fark üretilmez. Fark ve oran sunucudan gelir; burada hesaplanmaz. */
export function karsilastirmaOzeti(k: ProgramKarsilastirma | null | undefined): { tur: "yok" | "var"; neden: string | null; not: string | null;
  satirlar: { uevcb: string; hesaplanan: string; bildirilen: string; fark: string; oran: string; farkliSaat: number }[] } {
  if (!k || k.durum !== "ok") return { tur: "yok", neden: k?.neden ?? "Karşılaştırma için hem kaydedilmiş program hem de bildirilen program gerekir.", not: null, satirlar: [] };
  return { tur: "var", neden: null, not: k.not ?? null, satirlar: k.birimler.map((b) => ({ uevcb: b.uevcb, hesaplanan: mwhYaz(b.hesaplanan_mwh), bildirilen: mwhYaz(b.bildirilen_mwh), fark: mwhYaz(b.mutlak_fark_mwh),
    oran: b.fark_orani_pct == null ? TIRE : `%${sayiYaz(b.fark_orani_pct, 2)}`, farkliSaat: b.saatler.length })) };
}

// ---------------------------------------------------------------- 6.9 belge ile hesap kıyası
/** Sunucunun kıyas yanıtı (p6_belge.kiyas): `durum` "ok" ya da "kiyaslanamaz"; kıyaslanamıyorsa `nedenler` dolu ve hesaplanan tutar boştur. */
export type BelgeKiyasi = { durum: string; nedenler?: string[]; fark_tanimi?: string; belge_eksi_hesap_tl?: string | null; fark_yonu?: string | null; k1?: string | null; not?: string | null; uye_notu?: string | null;
  belgedeki?: { etiket: string; grup_edt_tl?: string | null; bilinmeyen_tl?: string | null; tum_kalemler_net_tl?: string | null }; hesaplanan?: { etiket: string; grup_edt_tl?: string | null; on_hesap?: string | null } | null;
  uye_kiyasi?: { uye_kodu: string; uye_adi: string | null; belgedeki_net_tl: string | null; hesaplanan_net_tl: string | null; belge_eksi_hesap_tl: string | null }[] | null;
  belge: { uyarilar: string[]; dosya_adi: string | null } };
/** Kıyas yalnız sunucu «ok» derse ve iki tutar da varsa gösterilir; aksi hâlde fark YAZILMAZ ve nedenler listelenir (tire, sıfır fark demek değildir). */
export function kiyasOzeti(k: BelgeKiyasi): { tur: "kiyaslandi" | "kiyaslanamaz"; nedenler: string[]; belgedeki: string; hesaplanan: string; fark: string; yon: string | null; onHesap: string | null; notlar: string[] } {
  const tamam = k.durum === "ok" && k.hesaplanan?.grup_edt_tl != null && k.belge_eksi_hesap_tl != null;
  const nedenler = tamam ? [] : (k.nedenler && k.nedenler.length > 0 ? k.nedenler : ["Sunucu kıyas için neden bildirmedi; fark üretilmedi."]);
  return { tur: tamam ? "kiyaslandi" : "kiyaslanamaz", nedenler, belgedeki: tlYaz(k.belgedeki?.grup_edt_tl), hesaplanan: tamam ? tlYaz(k.hesaplanan?.grup_edt_tl) : "—", fark: tamam ? tlYaz(k.belge_eksi_hesap_tl) : "—",
    yon: tamam ? (k.fark_yonu ?? null) : null, onHesap: tamam ? (k.k1 ?? k.hesaplanan?.on_hesap ?? null) : null, notlar: [tamam ? k.not : null, k.uye_notu, ...k.belge.uyarilar].filter((x): x is string => !!x) };
}

// ---------------------------------------------------------------- 6.3 aylık rapor
export type RaporYaniti = { schema_version: string; content_sha256: string; generated_at: string; portfolio: {
  name: string; type: string; period: { code: string; name: string; status: string; status_label: string; complete: boolean; covered_days: number; days: number };
  production: { actual_mwh: number | null; complete: boolean; measured_hours: number; expected_hours: number; measurement_coverage_pct: number | null };
  program: { forecast_mwh: number | null; reported_mwh: number | null; reported_days: number | null };
  deviation: { mwh: number | null; pct: number | null; common_hours: number };
  capacity: { installed_kwp_at_start: number | null; installed_kwp_at_end: number | null; member_count: number };
  membership_timeline: { member: string; start: string; end_exclusive: string; days: number; installed_kwp: number | null; actual_mwh: number | null; forecast_mwh: number | null; measured_hours: number | null; expected_hours: number | null; data_source: string | null; data_note: string | null }[];
  settlement: null | { label: string; finality_label: string; items: Record<string, number | null>; preliminary: null | { label: string; note: string; items: Record<string, number | null> }; totals: { amount_tl: number | null; note: string }; revision: { no?: number | null; reason?: string | null }; method: string | null };
  rule_footnotes: { start: string; end_exclusive: string; imbalance_version: string; v: number | null; kupst_versions: string[]; dsg_threshold_label: string; preliminary: boolean }[];
  missing: { field: string; member: string | null; reason: string }[]; notes: string[]; visibility: { para_alanlari?: boolean } } };
export const RAPOR_KALEM_AD: Record<string, string> = { netting_group_tl: "Grup netleşmesi", individual_imbalance_tl: "Bireysel dengesizlik", netting_difference_tl: "Netleşme farkı", charges_kupst_tl: "Üretim planından sapma bedeli" };
export function raporOzeti(r: RaporYaniti): { tur: "bos" | "kismi" | "tam"; tamamlandi: boolean; uretim: string; tahmin: string; sapma: string; kapsama: string;
  netlesme: { tur: "gizli" | "yok" | "on_hesap" | "hesaplanan"; etiket: string | null; kalemler: { ad: string; tutar: string }[]; toplam: string; toplamNotu: string; kesinlik: string | null; neden: string | null } } {
  const b = r.portfolio; const s = b.settlement;
  const tur = b.membership_timeline.length === 0 ? "bos" : b.production.actual_mwh == null || !b.production.complete || !b.period.complete ? "kismi" : "tam";
  const neden = b.missing.find((m) => m.field === "settlement")?.reason ?? null;
  const kalem = (k: Record<string, number | null>) => Object.entries(k).map(([ad, v]) => ({ ad: RAPOR_KALEM_AD[ad] ?? ad, tutar: tlYaz(v) }));
  const netlesme = s === null
    ? { tur: (b.visibility.para_alanlari === false ? "gizli" : "yok") as "gizli" | "yok", etiket: null, kalemler: [], toplam: TIRE, toplamNotu: "", kesinlik: null, neden }
    : s.preliminary
      ? { tur: "on_hesap" as const, etiket: s.preliminary.label, kalemler: kalem(s.preliminary.items), toplam: TIRE, toplamNotu: s.totals.note, kesinlik: s.finality_label, neden: s.preliminary.note }
      : { tur: "hesaplanan" as const, etiket: s.label, kalemler: kalem(s.items), toplam: tlYaz(s.totals.amount_tl), toplamNotu: s.totals.note, kesinlik: s.finality_label, neden: null };
  return { tur, tamamlandi: b.period.complete, uretim: mwhYaz(b.production.actual_mwh), tahmin: mwhYaz(b.program.forecast_mwh), sapma: mwhYaz(b.deviation.mwh),
    kapsama: b.production.expected_hours ? `${b.production.measured_hours} / ${b.production.expected_hours} saat` : TIRE, netlesme };
}

// ---------------------------------------------------------------- 6.5 toplu yükleme
export type TopluOnizleme = { durum: string; kapsam_ozeti: string; dosya_adi?: string; not?: string; ozet: { satir: number; gecerli: number; hatali: number; uyari: number; yazilabilir: boolean; yeni_santral: number };
  satirlar: { no: number; durum: string; hatalar: string[]; uyarilar: string[]; islem: string | null; eslesme: string; degerler: Record<string, string | null> }[]; taninmayan_sutunlar: string[]; uyarilar: string[]; santraller?: { id: string; ad: string; uevcb: string | null }[] };
/** Dosyadaki santral kodu hiçbir kayda bağlanamayan satırların kodları (tekil, dosya sırasıyla). Sunucu adla birleştirme yapmaz: kullanıcı ya mevcut kaydı seçer ya da yeni kaydı açıkça ister. */
export function topluEslesmeyenler(o: TopluOnizleme): string[] {
  const kodlar: string[] = [];
  for (const s of o.satirlar) { const k = (s.degerler?.santral ?? "").trim(); if (s.eslesme === "yok" && k && !kodlar.includes(k)) kodlar.push(k); }
  return kodlar;
}
export const TOPLU_YENI = "__yeni__";
/** Kullanıcının kod başına seçimi → sunucunun beklediği iki alan. Seçilmeyen kod gönderilmez (sunucu satırı hatalı bırakır). */
export function topluSecimGovdesi(secim: Record<string, string>): { santral_esleme: string | null; yeni_kayit: string | null } {
  const esle: Record<string, string> = {}; const yeni: string[] = [];
  for (const [kod, v] of Object.entries(secim)) { if (v === TOPLU_YENI) yeni.push(kod); else if (v) esle[kod] = v; }
  return { santral_esleme: Object.keys(esle).length ? JSON.stringify(esle) : null, yeni_kayit: yeni.length ? JSON.stringify(yeni) : null };
}
export function topluOzeti(o: TopluOnizleme): { tur: "bos" | "hatali" | "hazir" | "islenmis"; onaylanabilir: boolean; cumle: string; hatalar: { no: number; metin: string }[] } {
  const z = o.ozet; const hatalar = o.satirlar.flatMap((s) => s.hatalar.map((h) => ({ no: s.no, metin: h })));
  const tur = z.satir === 0 ? "bos" : z.yazilabilir && o.durum === "hazir" ? "hazir" : z.hatali > 0 ? "hatali" : "islenmis";
  const cumle = tur === "bos" ? "Dosyada veri satırı yok." : tur === "hazir" ? `${z.gecerli} satır yazılmaya hazır. Onaylamadan hiçbir kayıt oluşmaz.`
    : tur === "hatali" ? `${z.hatali} satır hatalı; dosya bütün olarak işlenir, hatalı satır varken hiçbir kayıt yazılmaz.` : (o.not ?? "Bu dosya bu hâliyle işlenemez.");
  return { tur, onaylanabilir: tur === "hazir", cumle, hatalar };
}

// ---------------------------------------------------------------- 6.8 erişim izinleri
export type Izin = { id: string; durum: string; durum_ad: string; etkin_durum: string; alanlar: string[]; alan_adlari: string[]; amac: string; gecerli_bas: string; gecerli_bit: string; santral_tanimi?: string;
  hedef_kurulus_adi?: string; hedef_portfoy_adi?: string; hedef_plant_id?: string; kaynak_iletisim_maske?: string; kurum_kaydi_ad?: string; karar_notu?: string | null; veri_bas?: string | null; surum?: number };
export const IZIN_SINIF: Record<string, string> = { onaylandi: "dogrulandi", bekliyor: "beyan", reddedildi: "eksik", iptal: "eksik", geri_cekildi: "eksik", suresi_doldu: "eksik" };
/** Bir izin satırında role göre sunulabilecek eylemler. Sunucu yine denetler; burada yalnız olmayan düğme çizilmez. */
export type IzinEylemi = "onayla" | "reddet" | "geri_cek" | "iptal" | "daralt" | "kurum_kaydi";
export function izinEylemleri(i: Izin, taraf: "talep_eden" | "sahip", rol: string | null | undefined): IzinEylemi[] {
  const e = i.etkin_durum;
  if (taraf === "sahip") return !yoneticiMi(rol) ? [] : e === "bekliyor" ? ["onayla", "reddet"] : e === "onaylandi" ? ["daralt", "iptal"] : [];
  // talep eden: kurum kaydı beyanı düzenleyici ve yöneticiye açıktır (PVQuant izninden ayrı durum); iptal yalnız yöneticiye
  const kurum: IzinEylemi[] = yazabilirMi(rol) && (e === "bekliyor" || e === "onaylandi") ? ["kurum_kaydi"] : [];
  return e === "bekliyor" && yazabilirMi(rol) ? ["geri_cek", ...kurum] : e === "onaylandi" && yoneticiMi(rol) ? [...kurum, "iptal"] : kurum;
}
/** Kurum kaydı beyanının üç değeri; adlar sunucunun `kurum_kaydi_ad` metinleriyle aynıdır (testle sabit). */
export const KURUM_KAYDI_AD: Record<string, string> = { gorulmedi: "Kurum kaydı görülmedi", beyan_edildi: "Kurum kaydı beyan edildi", belge_goruldu: "Kurum kaydına ait belge görüldü" };
export type IzinGecmisi = { kayitlar: { zaman: string; eylem: string; sonuc: string; taraf: string; alan: string | null; neden_metni: string | null }[] };
const GECMIS_EYLEM: Record<string, string> = { talep: "Talep", onay: "Onay", ret: "Ret", karar: "Karar", iptal: "İptal", geri_cek: "Geri çekme", daralt: "Daraltma", kurum_kaydi: "Kurum kaydı beyanı", okuma: "Veri okuma", dosya: "Dosya üretimi", teslim: "Dış bildirim teslimi" };
/** Geçmiş satırı: işlem adı, kim (siz ya da karşı taraf) ve sonuç. Bilinmeyen işlem kodu ekrana ham yazılmaz. */
export function gecmisSatiri(k: IzinGecmisi["kayitlar"][number]): string {
  const kim = k.taraf === "siz" ? "kuruluşunuz" : "karşı taraf";
  return `${anYaz(k.zaman)}; ${GECMIS_EYLEM[k.eylem] ?? "İşlem"}; ${kim}; ${k.sonuc === "izin" ? "kabul edildi" : "reddedildi"}${k.neden_metni ? `: ${k.neden_metni}` : ""}`;
}
/** Daraltma gövdesi: yalnız değişen alanlar gönderilir. Alan eklemek ya da süreyi uzatmak daraltma değildir (yeni talep gerekir) → null. */
export function daraltmaGovdesi(i: Izin, secili: string[], bitis: string): { alanlar?: string[]; gecerli_bit?: string } | null {
  const alanlar = i.alanlar.filter((a) => secili.includes(a)); const g: { alanlar?: string[]; gecerli_bit?: string } = {};
  if (alanlar.length === 0 || secili.some((a) => !i.alanlar.includes(a))) return null;
  if (alanlar.length < i.alanlar.length) g.alanlar = alanlar;
  if (bitis && bitis !== i.gecerli_bit) { if (bitis > i.gecerli_bit || bitis <= i.gecerli_bas) return null; g.gecerli_bit = bitis; }
  return g.alanlar || g.gecerli_bit ? g : null;
}

// ---------------------------------------------------------------- 6.4 üye dağılımı
export type Dagilim = { durum: string; etiket: string; etiket_notu?: string; fatura_notu?: string; yontem_adi?: string; k1?: string | null; neden?: string | null;
  toplamlar?: { grup_edt_tl: string | null; grup_paylari_toplami_tl: string | null; bireysel_edt_tl: string | null; kupst_tl: string | null; ucret_tl: string | null; uyeler_net_tl: string | null };
  uyeler: { ad: string; plant_id: string; grup_payi_tl: string | null; bireysel_edt_tl: string | null; kupst_tl: string | null; ucret_tl: string | null; net_tl: string | null }[]; notlar?: string[] };
export type UyeBelgesi = { belge_id: string; uye_adi: string; durum: string; durum_adi: string; surum: number; net_tl: string | null; etiket: string; yayim_zamani: string | null; uye_kurulusu_gorur: boolean; gecersiz_neden: string | null };
export const BELGE_SINIF: Record<string, string> = { taslak: "beyan", yayimlandi: "dogrulandi", gecersiz: "eksik" };

// ---------------------------------------------------------------- 6.6 bildirimler
export type Bildirim = { id: string; kural: string; kural_adi: string; durum: string; onem: string; baslik: string; eylem?: string | null; ilk_gorulme: string; son_gorulme: string; gorulme_sayisi: number; duzelme_zamani: string | null;
  kamuya_aciklandi_adi?: string; geri_sayim?: { kalan_dk: number; gecti: boolean; son_an_tsi: string } };
export const BILDIRIM_DURUM_AD: Record<string, string> = { acik: "Açık", duzeldi: "Düzeldi", kapandi: "Kapandı" };
export function bildirimSirasi(l: Bildirim[]): Bildirim[] {
  const agirlik = (b: Bildirim) => (b.durum === "acik" ? 0 : 1) * 10 + (b.onem === "kritik" ? 0 : b.onem === "dikkat" ? 1 : 2);
  return [...l].sort((a, b) => agirlik(a) - agirlik(b) || b.son_gorulme.localeCompare(a.son_gorulme));
}

// ---------------------------------------------------------------- 6.6 ve 6.2 ayar kayıtları (son saatler, eşikler)
export type AyarGorunumu = { ayarlar: Record<string, { ad: string; deger: string; kaynak: string; gecerli_bas: string | null; varsayilan: boolean }>; adlar: string[]; profil_adlari: Record<string, string>; not?: string;
  kayitlar: { id: string; ad: string; deger: string; gecerli_bas: string; kaynak: string; portfoy_id: string | null; olusturma_zamani: string }[] };
/** Ayar kodlarının ekran adları (sunucu yalnız kod verir). Kısaltmalar açık yazılır. */
export const AYAR_AD: Record<string, string> = { kgup_son_saat: "Günlük program son bildirim saati", byt_son_saat: "Yük tevzi merkezine bildirim son saati", gun_ici_kapanis_dk: "Gün içi kapanışı (teslimden kaç dakika önce)",
  gop_oteleme_dk: "Gün öncesi piyasası ötelemesi (dakika)", fark_esigi_pct: "Program farkı eşiği (yüzde)", bitis_uyari_gun: "Bitiş uyarısı (kaç gün önce)", profil: "Bildirim yolu" };
export function ayarSatirlari(g: AyarGorunumu): { ad: string; etiket: string; deger: string; kaynak: string; varsayilan: boolean }[] {
  return g.adlar.filter((a) => g.ayarlar[a]).map((a) => { const x = g.ayarlar[a];
    return { ad: a, etiket: AYAR_AD[a] ?? "Ayar", deger: a === "profil" ? (g.profil_adlari[x.deger] ?? x.deger) : x.deger, kaynak: x.kaynak, varsayilan: x.varsayilan }; });
}

// ---------------------------------------------------------------- 6.9 belge ayrıntısı
export type BelgeAyrintisi = { belge_id: string; dosya_adi: string | null; uye_kirilimi: boolean; satir_erisimi?: string;
  satirlar: { no: number; kalem_ham: string; bilinen: boolean; yon: string; tutar: string | null; isaretli: string | null; uye_kodu: string | null; uye_adi: string | null }[];
  inceleme_listesi: { no: number; kalem_ham: string; neden: string; tutar: string | null; yon: string }[] };
export const YON_AD: Record<string, string> = { borc: "borç", alacak: "alacak" };
