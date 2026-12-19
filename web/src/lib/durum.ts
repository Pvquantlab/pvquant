import type { FinansNitelik } from "../api/types";
/** v2.605 (Faz 4 F4-K) — durum sözlükleri (bileşen dosyasından ayrı: fast refresh yalnız bileşen dışa aktaran dosyalarda çalışır).
 *  Müşteri dili; iç terim yok. Hesap durumu finansal sonuç meta'sından (F4-G), tahmin etiketi arşiv etiketinden (F4-B). */
export const HESAP_DURUMU: Record<string, { etiket: string; sinif: string; aciklama: string }> = {
  tam: { etiket: "tam hesap", sinif: "rozet-ok", aciklama: "bütün saatler ölçülü ve EPİAŞ fiyatlı" },
  kismi: { etiket: "kısmi hesap", sinif: "rozet-uyari", aciklama: "ölçüm ya da fiyat eksik saatler var" },
  senaryo: { etiket: "senaryo", sinif: "rozet-notr", aciklama: "senaryo fiyatı ya da senaryo pozisyonuyla" },
  hesaplanamadi: { etiket: "hesaplanamadı", sinif: "rozet-notr", aciklama: "ölçüm yok" },
};

/** Tahmin etiketi (API `etiket`: yayin | gun_ici | elle | null) → müşteri dili. */
export const TAHMIN_ETIKETI: Record<string, string> = { yayin: "gece tahmini", gun_ici: "gün içi güncelleme", elle: "elle istenen tahmin" };

/** v2.608 (Faz 5 F5-B/C): hizmet durumu sözlüğü — API `durum` kodu (durum_sozlugu.py) → müşteri sözcüğü ve rozet sınıfı. Sözcükler uçtaki `etiket`
 *  ile aynıdır; burada yalnız sınıf eşlemesi ve yedek etiket durur. «kritik» uyarı ailesinin dolgulu türevi (`.rozet-kritik`). */
export const HIZMET_DURUMU: Record<string, { etiket: string; sinif: string }> = {
  saglikli: { etiket: "Sağlıklı", sinif: "rozet-ok" },
  dikkat: { etiket: "Dikkat gerekiyor", sinif: "rozet-uyari" },
  kritik: { etiket: "Kritik", sinif: "rozet-uyari rozet-kritik" },
  veri_bekleniyor: { etiket: "Veri bekleniyor", sinif: "rozet-notr" },
  dogrulanamadi: { etiket: "Doğrulanamadı", sinif: "rozet-notr" },
  uygulanmiyor: { etiket: "Uygulanmıyor", sinif: "rozet-notr" },
  plan_disi: { etiket: "Plan dışı", sinif: "rozet-notr" },   // G4-B (K-A Eksen 3): yükümlülük bilgisi var, modül planda değil; eylem/alarm yok
};
export const hizmetDurumu = (kod: string | null | undefined) => HIZMET_DURUMU[kod ?? ""] ?? { etiket: kod ?? "—", sinif: "rozet-notr" };

/** 15.11.2026 (Portföy turu): finansal nitelik sözlüğü — FinansalEtki, Portföy ve DSG/portföyler sayfalarındaki üç kopya tek kaynakta. */
export const FINANS_NITELIK: Record<FinansNitelik, { etiket: string; sinif: string; aciklama: string }> = {
  resmi: { etiket: "resmî", sinif: "rozet-ok", aciklama: "EPİAŞ uzlaştırma bildiriminden ya da resmî fiyat ve kur kaydından alınan değer." },
  hesaplanan: { etiket: "hesaplanan", sinif: "rozet-notr", aciklama: "PVQuant'ın EPİAŞ saatlik fiyatı ve sistem yönüyle yeniden hesabı; resmî uzlaştırma sonucu değildir." },
  sozlesme_tahmini: { etiket: "sözleşme tahmini", sinif: "rozet-notr", aciklama: "Santral ayarlarındaki tarife ya da sözleşme varsayımıyla hesaplanan tahmin; fatura değildir." },
  senaryo: { etiket: "senaryo", sinif: "rozet-notr",   /* G3-B (U-17): nitelik bir sınıflandırmadır, uyarı değil — tablonun yarısı kırmızı olunca gerçek uyarı seçilemiyordu */ aciklama: "Varsayımsal hesap: senaryo fiyatı, varsayılan sistem yönü ya da sözleşme verisi olmayan üyelik." },
  eksik: { etiket: "eksik", sinif: "rozet-notr", aciklama: "Gerekli veri (fiyat, sistem yönü, katsayı, ölçüm ya da bildirim) olmadığından hesaplanamadı." },
};

/** T4 (19.12.2026): yükleme doğrulama bayrakları ve dışlama nedenleri — müşteri yüzeyinde ham anahtar («bayrak:frozen_value») yerine Türkçe ad.
 *  Anlamlar io/ingestion/contracts.py ile birebir (frozen_value = aynı değerin saatlerce tekrarı; iletişim arızası olabilir). Doğruluk ve Finansal etki aynı sözlüğü kullanır. */
export const BAYRAK_AD: Record<string, string> = { negative_power: "negatif güç", night_production: "gece üretimi", over_capacity: "kurulu güç üstü", frozen_value: "sabit (donmuş) ölçüm",
  duplicate_time: "yinelenen zaman", dst_ambiguous: "yaz saati belirsizliği", unparseable: "okunamayan değer", gunluk_ozet: "günlük özet satırı", partial_hour: "kısmi saat", kisinti: "kısıntı", anomali: "aykırı değer" };
export const OLAY_AD: Record<string, string> = { ariza: "arıza", planli_bakim: "planlı bakım", talimat_yat: "yük atma talimatı", talimat_yal: "yük alma talimatı", acil_kesme: "acil durum kesmesi", sebeke_kesintisi: "şebeke kesintisi", hasar: "hasar" };
/** dışlama anahtarı → kısa müşteri metni: «eksik», «bayrak:frozen_value» → «sabit (donmuş) ölçüm», «olay:ariza» → «arıza olayı» */
export const dislamaAdi = (k: string): string => k === "eksik" ? "ölçüm eksik" : k.startsWith("bayrak:") ? (BAYRAK_AD[k.slice(7)] ?? k.slice(7)) : k.startsWith("olay:") ? `${k.slice(5).split("+").map((t) => OLAY_AD[t] ?? t).join(" ve ")} olayı` : k;

/** T4.3 (19.12.2026, F-03): üst şerit tazelik durumu — TEK kural; renk tek başına bilgi taşımaz, metin aynı durumu söyler.
 *  Öncelik: SCADA yok → günlük kesinti (> 2 gün) → saatlik tazelik (API sözlüğü veri_durumu: guncel dışı = gecikmiş/yok) → tazelik bilgisi yok (eski API) → güncel.
 *  Açık alarmlar ayrı göstergedir (zil); burada karışmaz. */
export type TazelikDurumu = { kod: "yok" | "kesinti" | "gecikmis" | "bilgi_eksik" | "guncel"; sinif: "nokta-isik--yok" | "nokta-isik--gecikti" | "nokta-isik--saglikli"; metin: string };
export function tazelikDurumu(sg: { son_scada: string | null; kesinti_gun: number | null; veri_durumu?: { kod: string; etiket: string; yas_saat: number | null } | null }): TazelikDurumu {
  if (sg.son_scada === null) return { kod: "yok", sinif: "nokta-isik--yok", metin: "SCADA verisi henüz yüklenmedi" };
  if (sg.kesinti_gun !== null && sg.kesinti_gun > 2) return { kod: "kesinti", sinif: "nokta-isik--gecikti", metin: `${sg.kesinti_gun} gündür yeni veri yok` };
  const v = sg.veri_durumu;
  if (v === undefined) return { kod: "bilgi_eksik", sinif: "nokta-isik--yok", metin: "saatlik tazelik bilgisi yok (günlük akış sağlıklı)" };
  if (v === null) return { kod: "bilgi_eksik", sinif: "nokta-isik--yok", metin: "saatlik tazelik bilgisi alınamadı (günlük akış sağlıklı)" };
  if (v.kod !== "guncel") return { kod: "gecikmis", sinif: "nokta-isik--gecikti", metin: `${v.etiket}${v.yas_saat != null ? ` · son geçerli ölçüm ${Math.round(v.yas_saat)} saat önce` : ""}` };
  return { kod: "guncel", sinif: "nokta-isik--saglikli", metin: `veri akışı sağlıklı${v.yas_saat != null ? ` · son geçerli ölçüm ${Math.round(v.yas_saat)} saat önce` : ""}` };
}
