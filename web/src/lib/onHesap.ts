/** K-1 (P6-20261222-V2, M4b) — «Ön hesap — kurum teyidi bekliyor»: teyitsiz 2027 enerji dengesizlik tutarının arayüz etiketi.
 *  Sunucu durumu (`on_hesap`) makinece okunur verir; arayüz tutarın yanında etiketi yazar, tutarı toplama katmaz ve kesin diye sunmaz.
 *  Hesap ya da formül seçimi burada YOKTUR; metinler sunucudaki sözleşmeyle aynıdır (pvquant.ext.turkiye.on_hesap). */
import { gunYaz, sayiBicimi } from "./bicim";

export const ON_HESAP_ETIKETI = "Ön hesap — kurum teyidi bekliyor";

export interface OnHesap {
  durum: "on_hesap"; kod: string; etiket: string; surum?: string; kesin_kullanim: boolean; belirsiz_2027?: boolean; formul_dayanagi?: string;
  donem: { bas: string; bit: string }; saat?: number | null; hesaplanan_saat?: number | null; kullanim_notu?: string;
  /** tek santral: 2027 saatlerinin enerji dengesizlik tutarı (toplama girmez) */ tutar_tl?: number | null;
  /** tek santral: kesin hesaba giren toplam (ön hesap yok) ve türetilmiş, kesin olmayan gösterim tutarı */ toplam_haric_tl?: number | null; toplam_dahil_tl?: number | null;
  /** portföy: ön hesaplı santrallerin tutar toplamı (hepsi hesaplıysa) */ santral_tutar_tl?: number | null; santral_sayisi?: number;
  /** DSG: yalnız ön hesap saatleri / yalnız teyitli saatler */ tutarlar?: Record<string, number> | null; kesin_tutarlar?: Record<string, number> | null;
  dsg?: { tutarlar?: Record<string, number> | null; kesin_tutarlar?: Record<string, number> | null } | null;
  eski_kayit?: boolean;
}

/** Ön hesabın kapsadığı teslim günleri: «1 Oca 2027» ya da «1 Oca 2027–3 Oca 2027». */
export function onHesapDonemi(on: Pick<OnHesap, "donem">): string {
  const { bas, bit } = on.donem;
  return bas === bit ? gunYaz(bas) : `${gunYaz(bas)}–${gunYaz(bit)}`;
}

/** Tutarın yanına yazılan tek cümle. `tutar`: biçimlenmiş tutar metni (ör. «−12.345 TL»); verilmezse cümle tutarsız kurulur (tutar uydurulmaz). */
export function onHesapCumlesi(on: OnHesap, tutar?: string | null): string {
  const d = onHesapDonemi(on);
  return tutar
    ? `${ON_HESAP_ETIKETI}: ${d} teslim saatlerinin enerji dengesizlik tutarı ${tutar}. Toplama katılmadı; toplam kesin değildir.`
    : `${ON_HESAP_ETIKETI}: ${d} teslim saatlerinin enerji dengesizlik tutarı 2026 formülüyle hesaplandı; kesin değildir.`;
}

const tlMetni = (v: number): string => `${v < 0 ? "−" : ""}${sayiBicimi("tr-TR", { maximumFractionDigits: 0 }).format(Math.abs(v))} TL`;

/** Portföy şeridi (Genel bakış, Netleşme): hangi teslim günleri ön hesap, hangi tutar etiketli ve toplam dışı. Tutar yoksa uydurulmaz. */
export function onHesapSeridi(on: OnHesap): string {
  const d = onHesapDonemi(on);
  const dsg = on.dsg?.tutarlar?.edt_dsg_tl ?? on.tutarlar?.edt_dsg_tl ?? null;
  const parca: string[] = [`${d} teslim saatlerinin enerji dengesizlik tutarı 2026 formülüyle hesaplandı; kesin değildir.`];
  if (on.santral_tutar_tl != null) parca.push(`Santrallerin bu saatlerdeki tutarı ${tlMetni(on.santral_tutar_tl)}; toplama katılmadı.`);
  if (dsg != null) parca.push(`Grup içi tutarın bu saatlere ait kısmı ${tlMetni(dsg)}.`);
  parca.push(on.eski_kayit ? "Kayıtlı sonuç ayrıştırılamadığı için bütünüyle ön hesap sayılır." : "Kapanış, kesin üye payı ve uyarı eşiği için kullanılmaz.");
  return parca.join(" ");
}
