/** YH-031 (29.12.2026) — KGÜP sayfasının saatlik program görünümü ve adım hattı için saf yardımcılar.
 *  Hesap YOK: sayılar `/v1/plants/{id}/kgup` yanıtının `satirlar` alanından (kesim öncesi koşu, EAK sınırı uygulanmış), adım durumları
 *  `/v1/plants/{id}/genel-bakis` yanıtının `yarin.program` alanından gelir — Genel bakış ile AYNI uç, aynı sözcük. Burada yalnız
 *  satır birleştirme, eksen ölçeği ve metin sırası vardır. Tarayıcıya ve React'e bağlı değildir (Node'da sınanır). */
import type { GbAdim, KgupOnizleme } from "../api/types";

type Satirlar = Pick<KgupOnizleme, "satirlar">;

/** Bir saatin satırı. `secili_mwh` indirilecek dosyadaki değerdir; `p50_mwh` yalnız seçili seviye P50 değilken ayrı bir seridir. */
export interface ProgramSaati { saat: number; secili_mwh: number; p50_mwh: number | null; eak_mw: number | null; sinir: boolean }

/** Saat etiketi: «07:00». Dosyadaki saat sütunuyla aynı yazım. */
export const saatAdi = (saat: number): string => `${String(saat).padStart(2, "0")}:00`;

/** Seviye adı: «P50». Seçici, tablo başlığı ve grafik açıklaması aynı yazımı kullanır. */
export const seviyeAdi = (kantil: string): string => kantil.toUpperCase();

/** Seçili seviyenin satırları + (varsa) P50 satırları → saat sırasında tek liste. P50 yanıtı yoksa ya da o saat onda yoksa `p50_mwh` null kalır
 *  (0 yazılmaz). `sinir`: o saatte program sınıra göre değiştirildi mi (yanıtın `kirpmalar` listesi). */
export function programSaatleri(secili: Satirlar & Pick<KgupOnizleme, "kirpmalar">, p50?: Satirlar | null): ProgramSaati[] {
  const p = new Map((p50?.satirlar ?? []).map((r) => [r.saat, r.kgup_mwh]));
  const kirpilan = new Set((secili.kirpmalar ?? []).map((k) => k.saat));
  return [...secili.satirlar].sort((a, b) => a.saat - b.saat).map((r) => {
    const eak = r.eak_mw ?? r.eak_mwh;   // eak_mwh: eski alan adı (aynı değer, MW)
    return { saat: r.saat, secili_mwh: r.kgup_mwh, p50_mwh: p.has(r.saat) ? (p.get(r.saat) as number) : null,
      eak_mw: typeof eak === "number" && Number.isFinite(eak) ? eak : null, sinir: kirpilan.has(r.saat) };
  });
}

/** Eksen tavanı: verinin üstündeki 1–2–5 × 10ⁿ (lib/finansMetin.eksenTavani ile aynı kural; o dosya burada içe aktarılmaz). */
function tavan125(enb: number): number {
  const v = Math.abs(enb);
  if (!Number.isFinite(v) || v <= 0) return 1;
  const us = 10 ** Math.floor(Math.log10(v)); const kat = v / us;
  return (kat <= 1 ? 1 : kat <= 2 ? 2 : kat <= 5 ? 5 : 10) * us;
}

/** Grafik ölçeği. EAK tavanı programın en yüksek saatinin iki katını aşıyorsa eksene ALINMAZ (kış gününde 200 MW'lık tavan 40 MWh'lik
 *  eğriyi tabana yapıştırırdı); o durumda tavan çizilmez, değeri açıklamada yazılır. Saatlik çözünürlükte 1 MW × 1 saat = 1 MWh:
 *  EAK (MW) ile program (MWh) aynı eksende okunur. */
export function grafikOlcegi(saatler: readonly ProgramSaati[]): { tavan: number; eakGorunur: boolean; enYuksekEak: number | null } {
  const prog = Math.max(0, ...saatler.map((s) => Math.max(s.secili_mwh, s.p50_mwh ?? 0)));
  const eaklar = saatler.map((s) => s.eak_mw).filter((x): x is number => x != null);
  const eak = eaklar.length > 0 ? Math.max(...eaklar) : null;
  const eakGorunur = eak != null && prog > 0 && eak <= prog * 2;
  return { tavan: tavan125(Math.max(prog, eakGorunur ? (eak as number) : 0)), eakGorunur, enYuksekEak: eak };
}

/** Grafik notu: lejantın SÖYLEMEDİĞİ bilgi (seri adları lejantta, birim eksende; aynı bilgi iki kez yazılmaz). EAK tavanı çizildiyse ne olduğu ve
 *  neden MWh ekseninde okunduğu; çizilmediyse değeri ve nedeni (grafik-tema kural 10). */
export function grafikNotu(olcek: { eakGorunur: boolean; enYuksekEak: number | null }, sayi: (v: number, hane?: number) => string): string {
  const eak = olcek.enYuksekEak == null ? "" : olcek.eakGorunur
    ? "EAK tavanı: verilebilecek en yüksek güç (MW); saatlik programda 1 MW × 1 saat = 1 MWh olduğundan aynı eksende okunur. "
    : `EAK tavanı ${sayi(olcek.enYuksekEak, 2)} MW grafiğin üstünde kaldığı için çizilmedi. `;
  return `${eak}Saatler Türkiye saati.`;
}

// ---- adım hattı ----
/** Adım sırası ve adları. Adlar Genel bakış «Yarın programı» bölümüyle birebir (features/genel/GenelBakis.tsx ADIM_AD; test kilitler). */
export const ADIM_SIRASI = ["tahmin", "hazirlik", "bildirim", "kabul"] as const;
export const ADIM_AD: Record<string, string> = { tahmin: "Tahmin", hazirlik: "Program dosyası", bildirim: "Bildirim beyanı", kabul: "TEİAŞ teyidi" };
const PENCERE: Record<string, string> = { erken: "henüz açılmadı", pencere_acik: "açık", gecikti: "geçti" };

export interface AdimSatiri { kod: string; no: number; ad: string; durum: string; etiket: string | undefined; notlar: string[] }
type Program = { adimlar: Record<string, GbAdim> | null; pencere: { durum?: string; dakika_kaldi?: number } | null };

/** Bildirim saati notu: «bildirim saati açık, 42 dk kaldı». Genel bakıştaki cümleyle aynı. */
export function pencereNotu(pencere: Program["pencere"], sayi: (v: number) => string): string | null {
  if (!pencere?.durum) return null;
  return `bildirim saati ${PENCERE[pencere.durum] ?? pencere.durum}${pencere.dakika_kaldi ? `, ${sayi(pencere.dakika_kaldi)} dk kaldı` : ""}`;
}

/** YH-032: bildirim adımına «bildirim saati …» notu eklenir mi? Saat geçmiş ve beyan yoksa adımın nedeni bunu zaten söyler
 *  («bildirim beyanı yok ve teslim saati geçti»); aynı bilgi ikinci kez yazılmaz. */
export const bildirimSaatiNotuGerekli = (adim: { en_yeni_kayit?: string | null }, pencere: { durum?: string } | null | undefined): boolean =>
  !(pencere?.durum === "gecikti" && !adim.en_yeni_kayit);

/** Dört adımın satırları (durum kodu ve sözcüğü uçtan; burada eşik yok). Adım yoksa (yükümlülük yok / segment seçilmedi) boş liste.
 *  Not kuralı Genel bakışla aynı (features/genel/GenelBakis.tsx aynı ifadeyi yazar; testler iki dosyayı birlikte kilitler): beyan yüklendiyse
 *  «müşteri dosyası · saat», değilse neden; «kabul» adımının nedeni sayfa notunda yazılıdır, burada yinelenmez; bildirim adımına bildirim saati
 *  eklenir (`bildirimSaatiNotuGerekli`). Sürüm ayrı satır DEĞİLDİR: «Program dosyası» adımının nedeni onu söyler («dosya indirildi (sürüm 2)»). */
export function adimSatirlari(program: Program | null | undefined, bicim: { sayi: (v: number) => string; saat: (iso: string) => string }): AdimSatiri[] {
  const a = program?.adimlar;
  if (!a) return [];
  const pen = pencereNotu(program?.pencere ?? null, bicim.sayi);
  return ADIM_SIRASI.filter((k) => a[k]).map((k, i) => {
    const x = a[k];
    const notlar = [k === "bildirim" && x.en_yeni_kayit ? `müşteri dosyası · ${bicim.saat(x.en_yeni_kayit)}` : k === "kabul" ? null : x.neden,
      k === "bildirim" && bildirimSaatiNotuGerekli(x, program?.pencere) ? pen : null].filter((n): n is string => !!n);
    return { kod: k, no: i + 1, ad: ADIM_AD[k] ?? k, durum: x.durum, etiket: x.etiket, notlar };
  });
}

/** Adım hattı yalnız iki yanıt AYNI teslim gününü anlatıyorsa çizilir (gece yarısı çevresinde iki ucun «yarın»ı bir an ayrışabilir;
 *  yanlış günün durumu yazılmaz). */
export const ayniTeslimGunu = (kgupGun: string | null | undefined, genelBakisDonem: string | null | undefined): boolean =>
  !!kgupGun && !!genelBakisDonem && kgupGun.slice(0, 10) === genelBakisDonem.slice(0, 10);

// ---- YH-032: iki sayfa aynı sayı, aynı eylem ----
/** Genel bakış «Yarın programı» sayısı. Program toplamı (KGÜP sayfasının önizlemesiyle aynı gövdeden, P50) varsa O yazılır; yoksa (yükümlülük yok,
 *  program üretilemedi) «yarın beklenen» tahmini. Hangi sayının yazıldığı çapada söylenir; sayı uydurulmaz. */
export function yarinProgramSayisi(y: { beklenen_kwh: number | null; program_mwh?: number | null }): { kwh: number | null; kaynak: "program" | "beklenen" } {
  return typeof y.program_mwh === "number" ? { kwh: y.program_mwh * 1000, kaynak: "program" } : { kwh: y.beklenen_kwh, kaynak: "beklenen" };
}

/** Revizyon tablosunun program sütunu. Bildirim de indirme de yoksa program 15:30 öncesi tahminden VARSAYILIR; sütun bunu söyler. */
export const revizyonProgramBasligi = (kod: string | null | undefined): string => kod === "tahmin" ? "Varsayılan program (bildirim yok)" : "Program";

/** Önizleme notunun yedeği (yanıt `bildirim` alanını taşımıyorsa): sunucudaki cümleyle aynı (kgup_service.PROGRAM_HAZIR_NOTU). */
export const PROGRAM_HAZIR_NOTU = "Program hazır; dosya indirildiğinde sürüm olarak kaydedilir. TPYS'ye gönderim ve kabul müşterinin sisteminden yapılır — indirilen dosya teslim edilmiş sayılmaz.";

/** Genel bakış «Yarın programı» etiketinin ikinci yarısı («Tahmin hazır · …»). YH-032 (karar [b]): «Program dosyası» adımı dosyanın
 *  İNDİRİLDİĞİNİ söyler; program tahmin varken hazırdır. Bu yüzden indirilmemiş dosya «KGÜP eksik» değil «dosya indirilmedi»dir;
 *  «KGÜP eksik» yalnız dosyanın üretilemeyeceği eksikte (UEVÇB kodu ya da piyasa segmenti yok) yazılır. Durum hesaplanmaz. */
export function programOzetiEki(adimlar: { hazirlik: { durum: string }; bildirim: { durum: string } }, eksikler: readonly string[]): string {
  if (eksikler.some((e) => e === "uevcb" || e === "segment")) return "KGÜP eksik";
  if (adimlar.hazirlik.durum !== "saglikli") return "dosya indirilmedi";
  return adimlar.bildirim.durum === "saglikli" ? "beyan yüklendi" : "dosya indirildi";
}

