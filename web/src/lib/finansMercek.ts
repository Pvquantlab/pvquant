import { KALIB_METNI, SERVIS_METNI, TAZE_SAAT, type ServisBilgisi } from "./modEtiketi.ts";
/** F1 (02.12.2026) — Finansal Etki Merkezi saf yardımcıları (DB/ağ yok; testlenir).
 *  Mercek seçimi (F0 K1: nakit C1 / performans C2; eski kayıtlarda tek liste), şelale (kümülatif adımlar), rejim/sorumlu metinleri,
 *  portföy santral-saat kapsaması özeti, model sekmesi metni (rakamlı iddia yok). Formül yok: sayılar API'den gelir, burada yalnız dizilir. */
import type { FinansBilesen, FinansMercekAd, FinansSorumlu, FinansToplam, FinansalEtki, PortfoyFinansalEtki } from "../api/types";

export const MERCEK_AD: Record<FinansMercekAd, string> = { nakit: "Nakit", performans: "Performans" };
export const MERCEK_ACIKLAMA: Record<FinansMercekAd, string> = {
  nakit: "Nakit merceği (uzlaştırma kimliği): piyasa pozisyonu × fiyat + enerji dengesizlik tutarı − KGÜP sapma tutarı. EPYS kalemleriyle aynı dildedir.",
  performans: "Performans merceği: gerçekleşen üretimin piyasa fiyatıyla değeri (referans gelir) − dengesizlik kaybı − KGÜP sapma tutarı. Gelir ve brüt dengesizlik aynı toplamda bulunmaz.",
};
export const REJIM_AD: Record<string, string> = { ptf: "PTF endeksli", yekdem: "YEKDEM", sabit: "sabit fiyat", ppa: "çok zamanlı / PPA", lisanssiz: "lisanssız (mahsuplaşma)" };   // Faz 2 UX: kısa

export type MercekGorunumu = { ad: FinansMercekAd | "eski"; bilesenler: FinansBilesen[]; toplam: FinansToplam; etiket: string; notlar: string[]; kaynak: "mercek" | "eski_kayit" };

/** Seçilen merceğin bileşen listesi ve toplamı; mercek yoksa (cikti_surumu < 1.2) eski tek liste «eski kayıt» etiketiyle (sayı uydurulmaz). */
export function mercekSec(o: Pick<FinansalEtki, "mercekler" | "bilesenler" | "toplam" | "toplam_etiket">, secim: FinansMercekAd): MercekGorunumu {
  const m = o.mercekler;
  if (!m || !m[secim]) {
    return { ad: "eski", bilesenler: o.bilesenler, toplam: o.toplam, etiket: o.toplam_etiket, notlar: ["Bu sonuç eski hesap biçimiyle kaydedildi (mercek ayrımı yok); yeni hesap nakit ve performans merceklerini ayrı verir."], kaynak: "eski_kayit" };
  }
  const x = m[secim];
  return { ad: secim, bilesenler: x.bilesenler, toplam: x.toplam, etiket: x.etiket, notlar: m.notlar ?? [], kaynak: "mercek" };
}

export type SelaleAdim = { kod: string; ad: string; deger: number; bas: number; bit: number; tur: "artis" | "azalis" | "toplam" | "sifir" };
/** Şelale adımları: toplama giren, tutarı olan satırlar sırayla kümülatif; son adım net toplam. Eksik satır adım olmaz (0 sayılmaz), ayrı listelenir. */
export function selaleVerisi(bilesenler: FinansBilesen[], toplam: FinansToplam): { adimlar: SelaleAdim[]; eksik: string[]; enb: number } {
  const adimlar: SelaleAdim[] = []; let kum = 0; const eksik: string[] = [];
  for (const b of bilesenler) {
    if (!b.toplanir) continue;
    if (b.tutar_tl == null) { eksik.push(b.ad); continue; }
    const bas = kum; kum += b.tutar_tl;
    adimlar.push({ kod: b.kod, ad: b.ad, deger: b.tutar_tl, bas, bit: kum, tur: b.tutar_tl > 0 ? "artis" : b.tutar_tl < 0 ? "azalis" : "sifir" });
  }
  if (toplam.tutar_tl != null) adimlar.push({ kod: "toplam", ad: "Net toplam", deger: toplam.tutar_tl, bas: 0, bit: toplam.tutar_tl, tur: "toplam" });
  const enb = Math.max(1, ...adimlar.flatMap((a) => [Math.abs(a.bas), Math.abs(a.bit)]));
  return { adimlar, eksik, enb };
}

export function sorumluMetni(s: FinansSorumlu | null | undefined, rejim: string | null | undefined): string {
  if (!s) return "dengesizlik sorumlusu bilgisi yok";
  if (s.sorumlu === "santral") return rejim === "ptf" ? "dengesizlik tutarını santral taşır (piyasa katılımcısı)" : "dengesizlik tutarını santral taşır (beyan)";
  if (s.sorumlu === "karsi_taraf") return "dengesizlik tutarını karşı taraf taşır (beyan / segment); santral nakdine girmez";
  return "dengesizlik sorumlusu beyan edilmedi; santral varsayımıyla senaryo (doğrulanmadı)";
}

export const UYARI_SINIF: Record<string, string> = { uyari: "rozet-uyari", bilgi: "rozet-notr" };

/** Portföy santral-saat kapsaması özeti; alanlar eski yanıtta yoksa null (uydurulmaz). */
export function kapsamaOzeti(p: Pick<PortfoyFinansalEtki, "santral_saat_kapsam" | "santral_saat_beklenen" | "santral_saat_kapsama_pct" | "saat_tamlik" | "rejim_alt_toplam">) {
  const var_ = p.santral_saat_beklenen != null && p.santral_saat_kapsam != null;
  return {
    var: var_, kapsam: var_ ? p.santral_saat_kapsam! : null, beklenen: var_ ? p.santral_saat_beklenen! : null,
    pct: var_ ? (p.santral_saat_kapsama_pct ?? (p.santral_saat_beklenen! ? +(100 * p.santral_saat_kapsam! / p.santral_saat_beklenen!).toFixed(2) : null)) : null,
    tamlik: p.saat_tamlik ?? null, rejimler: Object.entries(p.rejim_alt_toplam ?? {}).sort((a, b) => Math.abs(b[1].tutar_tl) - Math.abs(a[1].tutar_tl)),
  };
}

/** Sekme 4 (F4a bekliyor): metinde RAKAM yok — tasarruf, MAE, TL/MWh ya da yüzde basılmaz (anti-slop: kanıtsız iddia). */
export const MODEL_SEKMESI = {
  baslik: "Model katkısı ve başabaş",
  durum: "Kanıt yok, ölçüm sürüyor",
  metin: "Tahmin modelinin finansal katkısı yalnız aynı santral-saatlerde, aynı fiyat ve yön serisiyle, yayın anındaki tahminlerle kıyaslanabilir. Bu kıyas için gölge kıyası kapalı ve kabul penceresi devam ediyor; sonuç açıklanmadan sayı basılmaz.",
  madde: ["Servis edilen tahmin modu ve kalibrasyon durumu kayıtlardan okunur; burada değiştirilmez.", "Gölge kıyası açıldığında bu sekme mod başına uzlaştırma farkını kapsam ve saat sayısıyla raporlar; bu sürümde gölge sonucu raporlanmaz.", "Başabaş hesabı abonelik bedeli ve santralın kendi dönem kaybıyla, «senaryo» etiketiyle; vaat değildir."],
} as const;

/** F4a: kabul penceresi (Aralık protokolü) — tarih olarak çizilir, metin iddiası değildir; sonuç bekleniyor. */
export const KABUL_PENCERESI = { bas: "2026-12-01", bit: "2026-12-31", durum: "sonuç bekleniyor" } as const;
/** T4.6 (B6): kabul penceresi TARİHSELDİR (1–31 Aralık 2026, İstanbul günü). Pencere bittikten sonra bu ekranda bir sonuç kaydı yoksa
 *  «süreç bitti, açıklanmış sonuç yok» denir. Burada otomatik sonuç, yeni pencere ya da mod değişikliği ÜRETİLMEZ; kanıt durumu (AB_KANIT) aynı kalır. */
const KABUL_BAS_MS = Date.parse(`${KABUL_PENCERESI.bas}T00:00:00+03:00`);
const KABUL_SON_MS = Date.parse(`${KABUL_PENCERESI.bit}T00:00:00+03:00`) + 86_400_000;   // bitiş günü dâhil: 1 Ocak 2027 00:00 İstanbul
export const MODEL_SEKMESI_BITTI = {
  durum: "Kanıt yok, kabul süreci bitti",
  metin: "Tahmin modelinin finansal katkısı yalnız aynı santral-saatlerde, aynı fiyat ve yön serisiyle, yayın anındaki tahminlerle kıyaslanabilir. Kabul penceresi sona erdi ve açıklanmış bir sonuç yok; gölge kıyası da kapalı olduğundan sayı basılmaz.",
} as const;
export type KabulAsamasi = "baslamadi" | "suruyor" | "bitti";
export function kabulPenceresiDurumu(simdiMs: number) {
  const asama: KabulAsamasi = simdiMs >= KABUL_SON_MS ? "bitti" : simdiMs >= KABUL_BAS_MS ? "suruyor" : "baslamadi";
  const ilerleme = asama === "bitti" ? 1 : asama === "suruyor" ? (simdiMs - KABUL_BAS_MS) / (KABUL_SON_MS - KABUL_BAS_MS) : 0;
  return {
    asama, ilerleme, bas: KABUL_PENCERESI.bas, bit: KABUL_PENCERESI.bit,
    durum: asama === "bitti" ? "süreç bitti, açıklanmış sonuç yok" : asama === "suruyor" ? KABUL_PENCERESI.durum : "henüz başlamadı",
    baslik: asama === "bitti" ? MODEL_SEKMESI_BITTI.durum : MODEL_SEKMESI.durum,
    metin: asama === "bitti" ? MODEL_SEKMESI_BITTI.metin : MODEL_SEKMESI.metin,
    ek: asama === "bitti" ? "Yeni bir kabul dönemi tanımlanmadı; sonuç açıklanırsa burada görünür." : "Pencere boyunca tahmin ve kalibrasyon değişmez.",
  };
}
export const GOLGE_DURUMU = "raporlanmıyor (bu sürümde gölge kıyası ucu yok)";
export const AB_KANIT = "Kanıt yok";

/** Durum paneli metinleri (saf): servis edilen tahmin, kalibrasyon ve yaşı. Eksik/bayat/başka santral → iddia yok. */
export function modelDurumu(servis: ServisBilgisi, kalib: { mode?: string | null; tarih?: string | null } | null | undefined, plantId: string, simdiMs: number) {
  const sm = servis && servis.plant_id === plantId && (servis.mod === "A" || servis.mod === "B" || servis.mod === "C") ? servis.mod : null;
  const t = servis && servis.plant_id === plantId ? Date.parse(servis.kosu_zamani) : NaN;
  const yasSaat = Number.isFinite(t) ? (simdiMs - t) / 3_600_000 : null;
  const km = kalib?.mode === "A" || kalib?.mode === "B" || kalib?.mode === "C" ? kalib.mode : null;
  const kt = kalib?.tarih ? Date.parse(kalib.tarih) : NaN;
  const kalibYasGun = Number.isFinite(kt) && simdiMs >= kt ? Math.floor((simdiMs - kt) / 86_400_000) : null;
  return {
    servis: sm ? `Mod ${sm} · ${SERVIS_METNI[sm]}` : "tahmin yanıtı yok, mod bilinmiyor",
    servisEski: yasSaat != null && yasSaat > TAZE_SAAT,
    kalibrasyon: km ? KALIB_METNI[km] : kalib === null ? "kalibrasyon kaydı yok" : "kalibrasyon bilgisi alınamadı",
    kalibYasGun,
    golge: GOLGE_DURUMU, pencere: KABUL_PENCERESI, ab: AB_KANIT,
  };
}

/** Başabaş (F4a talimatı): gerekli kayıp azalması (TL) = abonelik bedeli; MWh karşılığı YAKLAŞIK = bedel / birim maliyet. Girdi yoksa null. */
export function basabasHesap(abonelikTl: number | null | undefined, birimTlMwh: number | null | undefined) {
  const bedel = abonelikTl != null && Number.isFinite(abonelikTl) && abonelikTl > 0 ? abonelikTl : null;
  const birim = birimTlMwh != null && Number.isFinite(birimTlMwh) && birimTlMwh > 0 ? birimTlMwh : null;
  return { gerekli_tl: bedel, yaklasik_mwh: bedel != null && birim != null ? bedel / birim : null };
}
export const rakamIceriyor = (s: string): boolean => /\d/.test(s);

/** Faz 2 UX (02.12.2026): başabaş girdisi ayrıştırma — Türkçe binlik/ondalık («15.000», «15000», «15.000,50»), yalnız pozitif sonlu; hata alan özel. */
export function basabasGirdi(metin: string): { deger: number | null; hata: string | null } {
  const t = metin.trim();
  if (t === "") return { deger: null, hata: null };
  let s = t.replace(/\s|TL/gi, "");
  if (/,\d{1,2}$/.test(s)) s = s.replace(/\./g, "").replace(",", ".");      // 15.000,50 → 15000.50
  else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");          // 15.000 → 15000
  else s = s.replace(",", ".");
  const v = Number(s);
  if (!Number.isFinite(v)) return { deger: null, hata: "Sayı okunamadı; örnek: 15.000" };
  if (v <= 0) return { deger: null, hata: "Bedel sıfırdan büyük bir tutar olmalı." };
  return { deger: v, hata: null };
}
