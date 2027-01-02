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
export const dislamaAdi = (k: string): string => k === "eksik" ? "ölçüm eksik" : k === "olcum_zamani_gelecekte" ? "ölçüm zamanı gelecekte" : k.startsWith("bayrak:") ? (BAYRAK_AD[k.slice(7)] ?? k.slice(7)) : k.startsWith("olay:") ? `${k.slice(5).split("+").map((t) => OLAY_AD[t] ?? t).join(" ve ")} olayı` : k;

/** Paket 6 (F-14/F-15): VERİ TAZELİĞİ SÖZLÜĞÜ — tek yer. Üst şerit (ışık + metin), Santralim ve Portföy rozeti, rozet açıklaması ve örnek kip
 *  aynı işlevi kullanır; sunucu sözlüğüyle (kalite_sozlugu.TAZELIK_KODLARI) aynı kodlar. «taze» sunucunun kodu, «guncel» eski örnek kip
 *  yazımıdır: ikisi de sağlıklıdır. Bilinmeyen kod hiçbir göstergede sağlıklı sayılmaz. Ölçüm zamanı gelecekteyse (sunucu «gelecek» dedi, yaş
 *  negatif ya da ham zaman şimdiden ileride) durum «gelecek»tir: gerçek zamanlar yuvarlamadan ÖNCE kıyaslanır (−2 dakika 0 saate yuvarlanır). */
/** Paket 7 (T-02, T-10): gün kapsamı notu — tek satır, sunucunun sözlüğünden (`aciklama`). Tam günde ya da alan yokken null (satır eskisi gibi).
 *  İstemci kapsamı yeniden hesaplamaz; sunucu vermediyse not da yoktur. */
export function gunKapsamiNotu(k: { kapsam: string; aciklama?: string | null } | null | undefined): string | null {
  if (!k || k.kapsam === "tam") return null;
  return k.aciklama || (k.kapsam === "kismi" ? "kısmi gün" : "tahmin yok");
}

/** Yedi günlük toplamın notu: listede eksik ya da kısmi gün varsa sayısı; yoksa null. */
export function haftaKapsamiNotu(h: { gun: number; tam: number; kismi: number; veri_yok: number } | null | undefined): string | null {
  if (!h) return null;
  const n = h.kismi + h.veri_yok;
  return n > 0 ? `eksik ya da kısmi gün: ${n}` : null;
}

/** YH-011 asgari (27.12.2026; kapsamlı ürün denetimi G1-B03, G2-B01, G8-B10): NÖTR «bugün ölçüm yok» durumu. Sunucu «taze» dedi (son geçerli
 *  ölçüm 48 saat içinde) ama ölçüm bugüne ait değil (`bugun_olcum === false`, piyasa günü TSİ): gösterge olumlu da uyarı da değildir — gri.
 *  Eskiden bu durumda şerit «veri akışı sağlıklı», rozet «veri güncel» diyordu (ölçüm 20 saat eskiyken). Eşik ve sunucu kodu DEĞİŞMEDİ; alan
 *  yoksa (eski sunucu) davranış eskisi gibidir. Ürün sahibi kararı: nötr durumda ışık gri. */
export type VeriDurumuTuru = "saglikli" | "bugun_yok" | "gecikmis" | "gelecek" | "eksik" | "bilinmeyen";
export const GELECEK_ETIKET = "ölçüm zamanı gelecekte";
export const BUGUN_YOK_ETIKET = "bugün ölçüm yok";
export const GUNCEL_ETIKET = "ölçüm güncel";
export const VERI_DURUMU_ROZET: Record<VeriDurumuTuru, string> = { saglikli: "rozet-ok", bugun_yok: "rozet-notr", gecikmis: "rozet-uyari", gelecek: "rozet-uyari", eksik: "rozet-notr", bilinmeyen: "rozet-notr" };
export function veriDurumuTuru(d: { kod: string; yas_saat?: number | null; bugun_olcum?: boolean | null }, sonIso?: string | null, simdiMs: number = Date.now()): VeriDurumuTuru {
  const son = sonIso ? Date.parse(sonIso) : NaN;
  if (d.kod === "gelecek" || (d.yas_saat != null && d.yas_saat < 0) || (Number.isFinite(son) && son > simdiMs)) return "gelecek";
  if (d.kod === "taze" || d.kod === "guncel") return d.bugun_olcum === false ? "bugun_yok" : "saglikli";
  if (d.kod === "gecikmis") return "gecikmis";
  if (d.kod === "eksik") return "eksik";
  return "bilinmeyen";
}
/** Kaynağın olağan ritim notu (sunucu sözlüğü `olcum_uygunluk_service.OLCUM_RITMI`); bilinmiyorsa null — istemci ritim uydurmaz. */
export function kaynakRitmi(k: { kaynak_ritim?: string | null } | null | undefined): string | null {
  const r = k?.kaynak_ritim;
  return typeof r === "string" && r.trim() !== "" ? r.trim() : null;
}
/** Rozetin kısa metni ve açıklaması (ipucu): gelecekte ise sunucu etiketi ne derse desin «ölçüm zamanı gelecekte».
 *  YH-011: bugün ölçüm yoksa etiket «bugün ölçüm yok» (açıklamada kaynağın ritim notu); bugün ölçüm varsa «ölçüm güncel». */
export function veriDurumuMetni(d: { kod: string; etiket: string; yas_saat?: number | null; bugun_olcum?: boolean | null }, sonIso?: string | null, simdiMs: number = Date.now(),
                                kaynak?: { kaynak_ritim?: string | null } | null): { tur: VeriDurumuTuru; etiket: string; aciklama: string } {
  const tur = veriDurumuTuru(d, sonIso, simdiMs);
  if (tur === "gelecek") return { tur, etiket: GELECEK_ETIKET, aciklama: "Son satırın ölçüm zamanı şimdiden ileride; veri güncel sayılmaz" };
  const y = d.yas_saat;
  const yas = y != null ? (y >= 48 ? `${Math.round(y / 24).toLocaleString("tr-TR")} gün` : `${Math.round(y).toLocaleString("tr-TR")} saat`) : null;
  if (tur === "bugun_yok") {
    const ritim = kaynakRitmi(kaynak);
    return { tur, etiket: BUGUN_YOK_ETIKET, aciklama: [yas ? `son geçerli ölçüm ${yas} önce` : null, ritim].filter(Boolean).join("; ") || BUGUN_YOK_ETIKET };
  }
  const etiket = tur === "saglikli" && d.bugun_olcum === true ? GUNCEL_ETIKET : d.etiket;
  return { tur, etiket, aciklama: yas ? `son geçerli ölçüm ${yas} önce` : etiket };
}

/** T4.3 (19.12.2026, F-03): üst şerit tazelik durumu — TEK kural; renk tek başına bilgi taşımaz, metin aynı durumu söyler.
 *  Öncelik: ölçüm yok → günlük kesinti (> 2 gün) → saatlik tazelik (API sözlüğü veri_durumu; Paket 6: sözlük veriDurumuTuru) → tazelik bilgisi yok (eski API) → güncel.
 *  Açık alarmlar ayrı göstergedir (zil); burada karışmaz.
 *  YH-011 asgari (27.12.2026): şerit «sağlıklı» hükmü vermez. Bugün ölçüm varsa «ölçüm güncel» (yeşil); 48 saat içinde ama bugün ölçüm yoksa
 *  «bugün ölçüm yok · son geçerli ölçüm N saat önce» + kaynağın ritim notu, ışık GRİ (`bugun_yok`: olumlu da uyarı da değil). */
export type TazelikDurumu = { kod: "yok" | "kesinti" | "gecikmis" | "gelecek" | "bilgi_eksik" | "bugun_yok" | "guncel"; sinif: "nokta-isik--yok" | "nokta-isik--gecikti" | "nokta-isik--saglikli"; metin: string };
export function tazelikDurumu(sg: { son_scada: string | null; son_scada_iso?: string | null; kesinti_gun: number | null; veri_durumu?: { kod: string; etiket: string; yas_saat: number | null; bugun_olcum?: boolean | null } | null;
                                    olcum_kaynagi?: { kaynak_ritim?: string | null } | null }, simdiMs: number = Date.now()): TazelikDurumu {
  if (sg.son_scada === null) return { kod: "yok", sinif: "nokta-isik--yok", metin: "Ölçüm verisi henüz yüklenmedi" };   // YH-003: ölçüm yokken kaynak adı yazılmaz
  if (sg.kesinti_gun !== null && sg.kesinti_gun > 2) return { kod: "kesinti", sinif: "nokta-isik--gecikti", metin: `${sg.kesinti_gun} gündür yeni veri yok` };
  const v = sg.veri_durumu;
  // F-15: ham zaman şimdiden ilerideyse sözlük ne derse desin (ya da hiç gelmese de) sağlıklı gösterilmez
  const sonMs = sg.son_scada_iso ? Date.parse(sg.son_scada_iso) : NaN;
  if (Number.isFinite(sonMs) && sonMs > simdiMs) return { kod: "gelecek", sinif: "nokta-isik--gecikti", metin: GELECEK_ETIKET };
  if (v === undefined) return { kod: "bilgi_eksik", sinif: "nokta-isik--yok", metin: "saatlik tazelik bilgisi yok (günlük veri geliyor)" };
  if (v === null) return { kod: "bilgi_eksik", sinif: "nokta-isik--yok", metin: "saatlik tazelik bilgisi alınamadı (günlük veri geliyor)" };
  const tur = veriDurumuTuru(v, sg.son_scada_iso, simdiMs);
  if (tur === "gelecek") return { kod: "gelecek", sinif: "nokta-isik--gecikti", metin: GELECEK_ETIKET };
  const yas = v.yas_saat != null ? ` · son geçerli ölçüm ${Math.round(v.yas_saat)} saat önce` : "";
  if (tur === "bugun_yok") { const ritim = kaynakRitmi(sg.olcum_kaynagi); return { kod: "bugun_yok", sinif: "nokta-isik--yok", metin: `${BUGUN_YOK_ETIKET}${yas}${ritim ? ` · ${ritim}` : ""}` }; }
  if (tur !== "saglikli") return { kod: "gecikmis", sinif: "nokta-isik--gecikti", metin: `${v.etiket}${yas}` };
  return { kod: "guncel", sinif: "nokta-isik--saglikli", metin: `${v.bugun_olcum === true ? GUNCEL_ETIKET : v.etiket}${yas}` };
}
