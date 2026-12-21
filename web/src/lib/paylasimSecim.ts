/** K5 (18.12.2026, §70 F6) — kuruluşlar arası paylaşım: santral seçimi, doğrulama, onay özeti ve istek gövdesi (SAF; DOM/ağ yok).
 *  Kural: form varsayılanı GLOBAL seçili santraldır; listenin ilk öğesine sessiz düşüş YOKTUR. Onay, formun imzasına bağlıdır; alan değişince
 *  onay geçersizleşir; gönderilen gövde onaylanan imzadan türetilir. Arka uç kuralları değişmedi: bitiş boş → süresiz (paylasim_service.paylas
 *  bitis None → `aktif` iptal edilene dek), bitiş günü dâhil (+1 gün), izin kümesi PAYLASILABILIR, yalnız yönetici (yonetici_yetkisi). */
import { gecerliGun, PIYASA_TZ, yerelGun } from "./takvim.ts";
export type SantralKisa = { id: string; ad: string };
export type PaylasimFormu = { santral: string; eposta: string; izinler: string[]; bitis: string; takmaAd: string };
export type EtkinSantral = { id: string; ad: string | null; kaynak: "secim" | "global" | "yok"; neden?: string };

/** Etkin santral: açık seçim listedeyse o; yoksa global santral listedeyse o; aksi hâlde «yok» (ilk öğeye düşülmez). */
export function etkinSantral(secim: string, global: string, liste: SantralKisa[] | null): EtkinSantral {
  if (liste == null) return { id: "", ad: null, kaynak: "yok", neden: "santral listesi yükleniyor" };
  if (liste.length === 0) return { id: "", ad: null, kaynak: "yok", neden: "kuruluşunuzda santral yok" };
  const s = secim && liste.find((x) => x.id === secim);
  if (s) return { id: s.id, ad: s.ad, kaynak: "secim" };
  const g = global && liste.find((x) => x.id === global);
  if (g) return { id: g.id, ad: g.ad, kaynak: "global" };
  return { id: "", ad: null, kaynak: "yok", neden: secim || global ? "seçili santral listede yok; santral seçin" : "santral seçin" };
}

/** Global santral: #sayfa/<santral> derin bağlantısı, yoksa saklanan son seçim (App.tsx 213/219 ile aynı kaynak). */
export function globalSantralOku(hash: string, saklanan: string | null): string {
  const h = hash.replace(/^#\/?/, "").split("?")[0].split("/")[1];
  return h || saklanan || "";
}

const EPOSTA = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
/** Doğrulama hataları (boş dizi = gönderilebilir). `bugun` YYYY-MM-DD: PİYASA günü (Europe/Istanbul) — sunucudaki paylasim_service.bitis_dogrula
 *  ile aynı gün sınırı ve aynı takvim denetimi (T4.5-C, D09-02). Eskiden çağıran UTC gününü veriyor, 21:00–24:00 UTC arasında sunucunun
 *  reddedeceği «dün» burada geçiyordu; Date.parse da takvimde olmayan günü (2027-02-29, 2026-02-30) kabul ediyordu. */
export const paylasimBugun = (simdi: Date = new Date()): string => yerelGun(simdi, PIYASA_TZ);
export function dogrula(f: PaylasimFormu, etkin: EtkinSantral, bugun: string): string[] {
  const h: string[] = [];
  if (etkin.kaynak === "yok") h.push(etkin.neden ?? "santral seçin");
  if (!EPOSTA.test(f.eposta.trim())) h.push("karşı tarafın e-posta adresi geçersiz");
  if (f.izinler.length === 0) h.push("en az bir kapsam seçin");
  if (f.bitis) {
    if (!gecerliGun(f.bitis)) h.push("bitiş tarihi geçersiz");
    else if (f.bitis < bugun) h.push("bitiş tarihi geçmişte kalamaz");
  }
  return h;
}

export const tarihTr = (iso: string): string => { const [y, m, d] = iso.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }); };

/** Onay özeti metinleri (müşteri dili; iç kimlik yok). Bitiş boşsa arka uç davranışı: süresiz, siz iptal edene kadar; doluysa o gün dâhil. */
export function ozet(f: PaylasimFormu, etkin: EtkinSantral, etiket: (deger: string) => string) {
  return {
    santral: etkin.ad ?? "—",
    alici: f.eposta.trim(),
    kapsam: f.izinler.map(etiket),
    erisim: "yalnız okuma, günlük toplam düzeyinde",
    bitis: f.bitis ? `${tarihTr(f.bitis)} (o gün dâhil); sonrasında erişim kendiliğinden kapanır` : "süresiz — siz Paylaşım sayfasından iptal edene kadar açık kalır",
    takmaAd: f.takmaAd.trim() ? `karşı taraf santrali «${f.takmaAd.trim()}» adıyla görür` : "santral kendi adıyla görünür",
  };
}

/** Onay imzası: etkin santral + alan değerleri (sıra bağımsız izinler). Değişirse önceki onay geçersizdir. */
export function imza(f: PaylasimFormu, etkin: EtkinSantral): string {
  return JSON.stringify({ p: etkin.id, e: f.eposta.trim().toLowerCase(), i: [...f.izinler].sort(), b: f.bitis || null, t: f.takmaAd.trim() || null });
}

/** API gövdesi — YALNIZ onaylanan imzadan (gösterilen = gönderilen). */
export function istekGovdesi(f: PaylasimFormu, etkin: EtkinSantral, onayImzasi: string): { plant_id: string; hedef_eposta: string; izinler: string[]; bitis: string | null; takma_ad: string | null } | null {
  if (etkin.kaynak === "yok" || imza(f, etkin) !== onayImzasi) return null;   // bayat onay → gönderim yok
  return { plant_id: etkin.id, hedef_eposta: f.eposta.trim(), izinler: [...f.izinler].sort(), bitis: f.bitis || null, takma_ad: f.takmaAd.trim() || null };
}

export function basariMetni(o: ReturnType<typeof ozet>, hedefKurulus: string): string {
  return `Paylaşım kuruldu: ${o.santral} · ${o.kapsam.join(", ")} → ${hedefKurulus} (${o.alici}); bitiş: ${o.bitis.split(";")[0]}.`;
}

/** Abonelik notu (politika DEĞİŞMEZ; yalnız açıklama). uyarı kipi: işlem yapılır ve kayda geçer; zorla: sunucu 403 ile reddeder. */
export function abonelikNotu(a: { plan: { baslik: string }; zorlama: "uyari" | "zorla"; moduller: Record<string, { ad: string; dahil: boolean }> } | null | undefined): { metin: string; engel: boolean } | null {
  const m = a?.moduller?.paylasim;
  if (!a || !m || m.dahil) return null;
  return a.zorlama === "zorla"
    ? { metin: `${m.ad} ${a.plan.baslik} planına dâhil değil; sunucu bu paylaşımı reddeder. Teklif ya da yükseltme için Ayarlar › Aboneliğiniz.`, engel: true }
    : { metin: `${m.ad} ${a.plan.baslik} planına dâhil değil; uyarı kipinde işlem yapılır ve kuruluşunuzun denetim kaydına işlenir.`, engel: false };
}

/** Form yalnız yöneticiye açılır (sunucu: yonetici_yetkisi → 403); iptal yalnız yönetici ve etkin paylaşım. */
export const formGorunur = (rol: string): boolean => rol === "admin";
export const iptalEdilebilir = (x: { aktif: boolean; iptal: boolean }, rol: string): boolean => rol === "admin" && x.aktif && !x.iptal;
