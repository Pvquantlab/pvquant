/** P6 V2 — portföy paketi (6.1–6.10) uçlarının ince istemcisi. Sözleşmeyi API belirler; burada hesap ve yetki kararı yoktur.
 *  Yanıtlar belleğe alınmaz (erişim izni her okumada sunucuda denetlenir). Dosyalar tarayıcıya indirilir; piyasa sistemine hiçbir şey iletilmez. */
import { p6Istek } from "./client";
import { P6_DERLEMEDE_ACIK } from "../lib/p6-anahtar";
import type { AyarGorunumu, BelgeAyrintisi, BelgeKiyasi, BildirilenOnizleme, BildirilenYaniti, Bildirim, Dagilim, Izin, IzinGecmisi, P6Durum, ProgramYaniti, RaporYaniti, RiskYaniti, TopluOnizleme, UyeBelgesi } from "../lib/p6";

const s = (o: Record<string, string | number | null | undefined>): string => {
  const q = Object.entries(o).filter(([, v]) => v !== null && v !== undefined && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
  return q ? `?${q}` : "";
};
const json = async <T>(yol: string, secenek?: Parameters<typeof p6Istek>[1]): Promise<T> => (await p6Istek(yol, secenek)).json() as Promise<T>;
const pf = (id: string) => `/v1/portfoyler/${id}`;
const form = (alanlar: Record<string, string | Blob | null | undefined>): FormData => { const f = new FormData(); for (const [k, v] of Object.entries(alanlar)) if (v !== null && v !== undefined && v !== "") f.append(k, v); return f; };

/** Yanıtı dosya olarak indirir (Content-Disposition adıyla). */
async function indir(yol: string, yedekAd: string, secenek?: Parameters<typeof p6Istek>[1]): Promise<void> {
  const y = await p6Istek(yol, secenek);
  const ad = /filename="?([^";]+)"?/.exec(y.headers.get("content-disposition") ?? "")?.[1] ?? yedekAd;
  const url = URL.createObjectURL(await y.blob()); const a = document.createElement("a");
  a.href = url; a.download = ad; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

export type ErisimGiden = { izinler: Izin[]; alanlar: { kod: string; ad: string }[]; azami_gun: number; kuruluslar_arasi: boolean; not: string };
export type ErisimGelen = { izinler: Izin[]; kuruluslar_arasi: boolean; yonetici: boolean; not: string };
export type TopluEk = { santral_esleme: string | null; yeni_kayit: string | null };
export type TopluGecmis = { gecmis: { id: string; dosya_adi: string | null; durum: string; satir: number; yazilan_uyelik: number; onay_zamani: string | null }[]; not: string; sinirlar: { dosya_mb: number; satir: number; sutun: number } };
export type ProgramKayitlari = { kayitlar: { kayit_id: string; gun: string; surum: number; durum: string; dosya_durumu: string; indirme_sayisi: number; olusturma_zamani: string; ozet: { kapsam: string; portfoy_toplami_mwh: number | null } }[]; durumlar: Record<string, string> };
export type BelgeListesi = { belgeler: { belge_id: string; belge_turu_adi: string; kaynak_adi: string; fatura_donemi: string; versiyon_donemi: string; surum: number; revizyon: string | null; dosya_adi: string | null; satir_sayisi: number; bilinmeyen_kalemler: string[]; toplamlar: { grup_edt_tl: string | null; tum_kalemler_net_tl: string | null; bilinmeyen_tl: string | null } }[]; not?: string };
export type BelgeOnizleme = { durum: string; kapsam_ozeti: string; hatalar: { kod: string; metin: string; satir?: number }[]; onay_gerekli: string[]; etiket: string; kaynak_notu?: string; sablon_notu?: string;
  icerik: { belge_turu: string; grup: string; fatura_donemi: string; bilinmeyen_kalemler: string[]; uye_kirilimi: boolean; toplamlar: { grup_edt_tl: string | null; tum_kalemler_net_tl: string | null; bilinmeyen_tl: string | null }; inceleme_listesi: { no: number; kalem_ham: string; neden: string; tutar: string; yon: string }[] } };
export type DagilimYaniti = { dagilim: Dagilim; belgeler: UyeBelgesi[] };
export type BildirimYaniti = { bildirimler: Bildirim[]; etkin: boolean; not: string; kurallar: { kod: string; ad: string; hedef_rol: string }[]; kararlar: { kod: string; ad: string }[]; payda_adi?: string;
  hatirlaticilar?: { kgup_eak?: { son_saat: string; iki_saat_kala_tsi: string; kaynak: string }; gop?: { oteleme_dk: number; not: string | null } } };
export type WebhookGorunumu = { abonelikler: { id: string; webhook_id: string; olaylar: string[]; aktif: boolean; url: string; hedef_aktif: boolean; olusturma_zamani: string }[];
  teslimler: { id: string; olay: string; durum: string; deneme: number; son_deneme?: string | null; neden?: string | null }[]; olaylar: { kod: string; ad: string }[]; tasiyici_acik: boolean; azami_deneme: number; bekleme_dk: number[]; govde_ornegi: Record<string, unknown>; not: string };
export type OlcekDurumu = { onbellek: { sayac: Record<string, number>; kayit: number; azami_kayit: number; varsayilan_omur_sn: number; anahtar_parcalari: string[] }; not: string };

export const p6 = {
  /** Derleme anahtarı kapalıyken (varsayılan) sunucuya HİÇ istek çıkmaz: paket kapalı kurulumda Portföy sayfası tek bir fazladan çağrı ya da konsol hatası üretmez. */
  durum: () => P6_DERLEMEDE_ACIK ? json<P6Durum>("/v1/p6/durum") : Promise.reject(Object.assign(new Error("Portföy paketi bu derlemede kapalı."), { durum: 404 })),
  // 6.8 erişim izinleri
  erisimGiden: (id: string) => json<ErisimGiden>(`${pf(id)}/erisim`),
  erisimGelen: () => json<ErisimGelen>("/v1/erisim/gelen"),
  erisimTalep: (id: string, g: { kaynak_eposta: string; santral_tanimi: string; amac: string; alanlar: string[]; gecerli_bas: string; gecerli_bit: string; hedef_plant_id: string }) => json<Izin>(`${pf(id)}/erisim/talepler`, { method: "POST", govde: g }),
  erisimKarar: (izin: string, g: { karar: "onaylandi" | "reddedildi"; kaynak_plant_id?: string | null; veri_bas?: string | null; karar_notu?: string | null }) => json<Izin>(`/v1/erisim/${izin}/karar`, { method: "POST", govde: g }),
  erisimGeriCek: (izin: string) => json<Izin>(`/v1/erisim/${izin}/geri-cek`, { method: "POST" }),
  erisimIptal: (izin: string) => json<Izin>(`/v1/erisim/${izin}/iptal`, { method: "POST" }),
  erisimDaralt: (izin: string, g: { alanlar?: string[]; gecerli_bit?: string }) => json<Izin>(`/v1/erisim/${izin}/daralt`, { method: "POST", govde: g }),
  erisimKurumKaydi: (izin: string, kurum_kaydi: string, aciklama: string | null) => json<Izin>(`/v1/erisim/${izin}/kurum-kaydi`, { method: "POST", govde: { kurum_kaydi, aciklama } }),
  erisimGecmis: (izin: string) => json<IzinGecmisi>(`/v1/erisim/${izin}/gecmis`),
  // 6.5 toplu yükleme
  topluGecmis: (id: string) => json<TopluGecmis>(`${pf(id)}/toplu-yukleme`),
  topluSablon: (id: string) => indir(`${pf(id)}/toplu-yukleme/sablon`, "toplu_yukleme_sablonu.csv"),
  topluOnizle: (id: string, dosya: File, ek?: TopluEk) => json<TopluOnizleme>(`${pf(id)}/toplu-yukleme/onizle`, { method: "POST", form: form({ dosya, ...ek }) }),
  topluOnayla: (id: string, dosya: File, kapsam_ozeti: string, ek?: TopluEk) => json<{ yazildi: number; not?: string }>(`${pf(id)}/toplu-yukleme/onayla`, { method: "POST", form: form({ dosya, kapsam_ozeti, ...ek }) }),
  topluDuzeltme: (id: string, dosya: File, ek?: TopluEk) => indir(`${pf(id)}/toplu-yukleme/onizle`, "toplu_yukleme_duzeltme.csv", { method: "POST", form: form({ dosya, duzeltme: "1", ...ek }) }),
  // 6.1 dönem riski
  risk: (id: string, tur: "hafta" | "ay") => json<RiskYaniti>(`${pf(id)}/donem-riski${s({ tur })}`),
  riskCsv: (id: string, tur: "hafta" | "ay") => indir(`${pf(id)}/donem-riski${s({ tur, fmt: "csv" })}`, `donem_riski_${tur}.csv`),
  riskKayitlar: (id: string) => json<{ kayitlar: { id: string; donem_kodu: string; bas: string; bit: string; durum: string; hesap_zamani: string }[] }>(`${pf(id)}/donem-riski/kayitlar`),
  // 6.2 portföy KGÜP/EAK
  program: (id: string, gun: string) => json<ProgramYaniti>(`${pf(id)}/kgup-eak${s({ gun })}`),
  programKaydet: (id: string, gun: string, topluluk?: { kod: string; alt: string[] } | null) =>
    json<{ kayit_id: string; durum: string; surum: number; tekrar?: boolean }>(`${pf(id)}/kgup-eak`, { method: "POST", govde: topluluk ? { gun, topluluk } : { gun } }),
  programKayitlari: (id: string, gun?: string) => json<ProgramKayitlari>(`${pf(id)}/kgup-eak/kayitlar${s({ gun })}`),
  programDosya: (id: string, kayit: string, tur: "zip" | "calisma_xlsx" | "calisma_csv", kismi = false) => indir(`${pf(id)}/kgup-eak/kayitlar/${kayit}/dosya${s({ tur, kismi: kismi ? 1 : null })}`, `portfoy_program_${tur}`),
  programBildirilen: (id: string, gun: string) => json<BildirilenYaniti>(`${pf(id)}/kgup-eak/bildirilen${s({ gun })}`),
  programBildirilenOnizle: (id: string, gun: string, dosya: File, birim: string | null) => json<BildirilenOnizleme>(`${pf(id)}/kgup-eak/bildirilen/onizle`, { method: "POST", form: form({ dosya, gun, birim }) }),
  programBildirilenOnayla: (id: string, gun: string, dosya: File, kapsam_ozeti: string, birim: string | null) =>
    json<{ kayit_id: string; surum: number; tekrar: boolean; toplam_mwh: number | null }>(`${pf(id)}/kgup-eak/bildirilen/onayla`, { method: "POST", form: form({ dosya, gun, kapsam_ozeti, birim }) }),
  ayarlar: (id: string, gun?: string) => json<AyarGorunumu>(`${pf(id)}/bildirim-saatleri${s({ gun })}`),
  ayarYaz: (id: string, g: { ad: string; deger: string; gecerli_bas: string; kaynak: string; portfoye_ozel: boolean }) => json<{ id: string }>(`${pf(id)}/bildirim-saatleri`, { method: "POST", govde: g }),
  // 6.9 uzlaştırma belgesi
  belgeAyrinti: (id: string, belge: string) => json<BelgeAyrintisi>(`${pf(id)}/uzlastirma-belgeleri/${belge}`),
  belgeler: (id: string, donem?: string) => json<BelgeListesi>(`${pf(id)}/uzlastirma-belgeleri${s({ donem })}`),
  belgeOnizle: (id: string, dosya: File, fatura_donemi: string, kaynak_turu: string) => json<BelgeOnizleme>(`${pf(id)}/uzlastirma-belgeleri/onizle`, { method: "POST", form: form({ dosya, fatura_donemi, kaynak_turu }) }),
  belgeOnayla: (id: string, dosya: File, fatura_donemi: string, kaynak_turu: string, kapsam_ozeti: string, bilinmeyen_onay: boolean) =>
    json<{ belge_id: string; surum: number; not?: string; tekrar: boolean }>(`${pf(id)}/uzlastirma-belgeleri/onayla`, { method: "POST", form: form({ dosya, fatura_donemi, kaynak_turu, kapsam_ozeti, bilinmeyen_onay: bilinmeyen_onay ? "1" : "0" }) }),
  belgeKiyas: (id: string, belge: string) => json<BelgeKiyasi>(`${pf(id)}/uzlastirma-belgeleri/${belge}/kiyas`),
  // 6.3 aylık rapor
  rapor: (id: string, donem: string) => json<RaporYaniti>(`${pf(id)}/aylik-rapor${s({ donem })}`),
  raporDosya: (id: string, donem: string, fmt: "pdf" | "xlsx" | "json", icerik_sha256: string) => indir(`${pf(id)}/aylik-rapor/dosya${s({ donem, fmt, icerik_sha256 })}`, `portfoy_aylik_raporu_${donem}.${fmt}`),
  // 6.4 üye dağılımı ve belgeleri
  dagilim: (id: string, donem: string) => json<DagilimYaniti>(`${pf(id)}/uye-dagilimi${s({ donem })}`),
  uyeBelgesiUret: (id: string, donem: string) => json<{ uretilen: string[]; not: string }>(`${pf(id)}/uye-belgeleri`, { method: "POST", govde: { donem } }),
  uyeBelgesiYayimla: (id: string, belge: string) => json<UyeBelgesi>(`${pf(id)}/uye-belgeleri/${belge}/yayimla`, { method: "POST" }),
  uyeBelgesiGecersiz: (id: string, donem: string, neden: string) => json<{ gecersiz_kilinan: string[] }>(`${pf(id)}/uye-belgeleri/gecersiz`, { method: "POST", govde: { donem, neden } }),
  uyeBelgesiDosya: (id: string, belge: string, fmt: "pdf" | "xlsx" | "json") => indir(`${pf(id)}/uye-belgeleri/${belge}/dosya${s({ fmt })}`, `uye_belgesi.${fmt}`),
  uyeBelgeleriToplu: (id: string, donem: string) => indir(`${pf(id)}/uye-belgeleri/toplu${s({ donem })}`, `uye_dagilim_belgeleri_${donem}.zip`),
  uyeBelgelerim: (donem?: string) => json<{ belgeler: UyeBelgesi[]; not: string }>(`/v1/uye-belgelerim${s({ donem })}`),
  uyeBelgemDosya: (belge: string, fmt: "pdf" | "xlsx" | "json") => indir(`/v1/uye-belgelerim/${belge}/dosya${s({ fmt })}`, `uye_belgesi.${fmt}`),
  // 6.6 bildirimler
  bildirimler: (id: string) => json<BildirimYaniti>(`${pf(id)}/bildirimler`),
  bildirimTara: (id: string) => json<{ etkin: boolean; yeni: number; suren: number; duzelen: number }>(`${pf(id)}/bildirimler/tara`, { method: "POST" }),
  bildirimKarar: (id: string, bildirim: string, g: { karar: string; aciklama_zamani?: string | null; dbp_bildirim_id?: string | null; not_?: string | null }) =>
    json<Bildirim>(`${pf(id)}/bildirimler/${bildirim}/karar`, { method: "POST", govde: g }),
  // 6.7 dış bildirim (webhook)
  webhook: (id: string) => json<WebhookGorunumu>(`${pf(id)}/webhook`),
  webhookAbone: (id: string, webhook_id: string, olaylar: string[]) => json<{ id: string }>(`${pf(id)}/webhook/abonelikler`, { method: "POST", govde: { webhook_id, olaylar } }),
  webhookKapat: (id: string, abonelik: string) => json<{ aktif: boolean }>(`${pf(id)}/webhook/abonelikler/${abonelik}/kapat`, { method: "POST" }),
  webhookTeslim: (id: string) => json<Record<string, number>>(`${pf(id)}/webhook/teslim`, { method: "POST" }),
  // 6.10 sistem durumu
  olcek: () => json<OlcekDurumu>("/v1/p6/olcek"),
};
