/** K2 Teal — bugün ayrımı (direktif §4.2 «bugunAyrimi», A2): ölçülen = [gün başı, şimdi) · kalan = [şimdi, gün sonu).
 *  Devam eden saat KALANDADIR. Birleşik değer yalnız etiketli küçük puntoyla gösterilir; program tahmininin karma günlük toplamı
 *  bugün için büyük sayı OLMAZ. İddialar `kontrol` ile döner; pilot veride hepsi doğru olmalıdır (test). */
import type { Gun } from "./gunModeli";
import { enerji, type Birim } from "./bicim";

/** K1 (18.12.2026, §70 F1): birleşik toplamın güvenilirlik durumu — eksik ölçüm 0 SAYILMAZ.
 *  tam = geçmiş gündüz saatlerinin hepsi ölçülü · kismi = gündüz ölçüm boşluğu var (alt sınır, «≥») ·
 *  olcum_yok = geçmiş saat var ama hiç ölçüm yok (toplam hesaplanamaz) · gun_basi = henüz geçmiş saat yok (tamamı tahmin) ·
 *  kalan_yok = kalan saatlerde P50 eksik. */
export type BirlesikDurum = "tam" | "kismi" | "olcum_yok" | "gun_basi" | "kalan_yok";

export type BugunAyrimi = {
  olcBas: number; olcBit: number; kalanBas: number; kalanBit: number;
  gecmisSaat: number; olcSaat: number; eksik: number; kalanSaat: number;
  olculenKwh: number; kalanKwh: number | null;
  /** ölçülen + kalan; yalnız durum tam/kismi/gun_basi iken sayı (kismi = alt sınır); olcum_yok/kalan_yok → null */
  birlesikKwh: number | null;
  birlesikDurum: BirlesikDurum;
  /** günün yayımlanmış TAM tahmini Σ saatlik P50 (gunModeli.p50Kwh; eksik saat ya da kısmi gün → null) — ölçümden bağımsız, ayrı korunur */
  gunTahminiKwh: number | null;
  kontrol: Record<string, boolean>; tamam: boolean;
};

export function bugunAyrimi(d: Gun, simdi: number): BugunAyrimi | null {
  const gec = d.satirlar.filter((s) => s.gecmis), kal = d.satirlar.filter((s) => !s.gecmis);
  if (!gec.length && !kal.length) return null;
  const olc = gec.filter((s) => s.olculen != null);
  const olcBas = gec.length ? gec[0].t : simdi, olcBit = gec.length ? gec[gec.length - 1].bit : simdi;
  const kalanBas = kal.length ? kal[0].t : simdi, kalanBit = kal.length ? kal[kal.length - 1].bit : simdi;
  const kalanKwh = kal.length && kal.every((s) => s.p50 != null) ? kal.reduce((a, s) => a + (s.p50 as number), 0) : null;
  const olculenKwh = olc.reduce((a, s) => a + (s.olculen as number), 0);
  const eksik = gec.filter((s) => s.olcumBoslugu).length;   // eksik = gündüz ölçüm boşluğu (geçmiş gün başlığıyla aynı tanım)
  const birlesikDurum: BirlesikDurum = kalanKwh == null ? "kalan_yok" : !gec.length ? "gun_basi" : !olc.length ? "olcum_yok" : eksik > 0 ? "kismi" : "tam";
  // K1: ölçüm hiç yokken 0 + kalan «0,0 MWh» çıkıyordu (v2.672 yalnız «Bugün ölçülen» hücresini düzeltmişti) → toplam yazılmaz
  const birlesikKwh = birlesikDurum === "olcum_yok" || birlesikDurum === "kalan_yok" ? null : olculenKwh + (kalanKwh as number);
  const kontrol = {
    "ölçülen bitişi = şimdi": !gec.length || olcBit === simdi,
    "kalan başlangıcı = şimdi": !kal.length || kalanBas === simdi,
    "devam eden saat kalanda": kal.some((s) => s.suruyor) && !gec.some((s) => s.suruyor),
    "çakışma yok": !gec.some((s) => kal.includes(s)),
    "kapsam = tüm gün": gec.length + kal.length === d.satirlar.length && d.satirlar.length === 24,
    "boşluk yok (ardışık saatler)": d.satirlar.every((s, k) => k === 0 || s.t === d.satirlar[k - 1].bit),
    "kalan saatlerde ölçüm yok": kal.every((s) => s.olculen == null),
  };
  return {
    olcBas, olcBit, kalanBas, kalanBit,
    gecmisSaat: gec.length, olcSaat: olc.length, eksik, kalanSaat: kal.length,
    olculenKwh, kalanKwh, birlesikKwh, birlesikDurum, gunTahminiKwh: d.kismi ? null : d.p50Kwh,   // kısmi gün (pencere günün tamamını içermiyor) → kısmi toplam «gün tahmini» diye yazılmaz
    kontrol, tamam: Object.values(kontrol).every(Boolean),
  };
}

/** Birleşik toplamın müşteri metni (SurekliGrafik, okuma, GunPaneli aynı sözlük). `deger` sayı ya da «hesaplanamadı»; `not` açıklama. */
/** Dalga 2-C (YH-015, 27.12.2026; sahip kararı [a]): grafikteki «Tahmini gün toplamı» adı AYRIŞTI — bu değer bugün ölçülen + kalan saatlerin
 *  tahminidir; Santralim'deki «Bugün beklenen» (günün P50 tahmini) ile aynı ad altında iki ayrı sayı okunuyordu. Hesap değişmedi; yalnız ad. */
export const BIRLESIK_ETIKET = "Gün sonu tahmini (ölçülen + kalan)";
/** aynı ad, cümle içinde (özet cümlesi ve ekran okuyucu metni) */
export const BIRLESIK_ETIKET_CUMLE = "gün sonu tahmini (ölçülen + kalan)";
/** Etiketin yanındaki not: «ölçülen + kalan» artık etikette yazdığı için nottan düşer (aynı bilgi iki kez yazılmaz); kalan bilgi aynen kalır. */
export function birlesikNotu(o: { not: string }): string { return o.not.replace(/^ölçülen \+ kalan; /, ""); }

export function birlesikOzeti(B: BugunAyrimi, b: Birim): { deger: string; not: string; notKisa: string; guvenilir: boolean } {
  const gt = B.gunTahminiKwh == null ? null : enerji(B.gunTahminiKwh, b);
  switch (B.birlesikDurum) {
    case "olcum_yok":
      return { deger: "hesaplanamadı", not: `bugün ölçüm yok${gt ? `; gün tahmini Σ P50 ${gt}` : ""}`, notKisa: "ölçüm yok", guvenilir: false };
    case "kalan_yok":
      return { deger: "hesaplanamadı", not: "kalan saatlerde tahmin eksik", notKisa: "tahmin eksik", guvenilir: false };
    case "gun_basi":
      return { deger: enerji(B.birlesikKwh, b), not: "gün başı; tamamı tahmin, gerçekleşen değil", notKisa: "tamamı tahmin", guvenilir: true };
    case "kismi":
      return { deger: "≥" + enerji(B.birlesikKwh, b), not: `ölçülen + kalan; ${B.eksik} sa ölçüm yok; gerçekleşen değil`, notKisa: `${B.eksik} sa ölçüm yok`, guvenilir: true };
    default:
      return { deger: enerji(B.birlesikKwh, b), not: "ölçülen + kalan; gerçekleşen değil", notKisa: "gerçekleşen değil", guvenilir: true };
  }
}
