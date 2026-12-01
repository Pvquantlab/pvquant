/** F1 (02.12.2026) — Finansal Etki Merkezi saf yardımcıları (DB/ağ yok; testlenir).
 *  Mercek seçimi (F0 K1: nakit C1 / performans C2; eski kayıtlarda tek liste), şelale (kümülatif adımlar), rejim/sorumlu metinleri,
 *  portföy santral-saat kapsaması özeti, model sekmesi metni (rakamlı iddia yok). Formül yok: sayılar API'den gelir, burada yalnız dizilir. */
import type { FinansBilesen, FinansMercekAd, FinansSorumlu, FinansToplam, FinansalEtki, PortfoyFinansalEtki } from "../api/types";

export const MERCEK_AD: Record<FinansMercekAd, string> = { nakit: "Nakit", performans: "Performans" };
export const MERCEK_ACIKLAMA: Record<FinansMercekAd, string> = {
  nakit: "Nakit merceği (uzlaştırma kimliği): piyasa pozisyonu × fiyat + enerji dengesizlik tutarı − KGÜP sapma tutarı. EPYS kalemleriyle aynı dildedir.",
  performans: "Performans merceği: gerçekleşen üretimin piyasa fiyatıyla değeri (referans gelir) − dengesizlik kaybı − KGÜP sapma tutarı. Gelir ve brüt dengesizlik aynı toplamda bulunmaz.",
};
export const REJIM_AD: Record<string, string> = { ptf: "PTF endeksli (gün öncesi piyasa)", yekdem: "YEKDEM", sabit: "sabit fiyat (ikili anlaşma)", ppa: "çok zamanlı / PPA", lisanssiz: "lisanssız (mahsuplaşma)" };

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
  metin: "Tahmin modelinin finansal katkısı yalnız aynı santral-saatlerde, aynı fiyat ve yön serisiyle, yayın anındaki tahminlerle kıyaslanabilir. Bu kıyas için gölge koşusu kapalı ve kabul penceresi devam ediyor; sonuç açıklanmadan sayı basılmaz.",
  madde: ["Servis edilen mod ve kalibrasyon durumu üst şeritte görünür.", "Gölge kıyası açıldığında bu sekme mod başına uzlaştırma farkını kapsam ve saat sayısıyla raporlar.", "Başabaş hesabı abonelik bedeli ve santralın kendi geçmiş kayıp oranıyla, «senaryo» etiketiyle gelecek."],
} as const;
export const rakamIceriyor = (s: string): boolean => /\d/.test(s);
