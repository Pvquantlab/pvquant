/** Faz 2 UX (02.12.2026) — Finansal etki sayfası metin sözlükleri ve saf biçim yardımcıları (DOM/ağ yok; testlenir).
 *  Formül yok: sayılar API'den gelir; burada yalnız dizilir ve adlandırılır. Görünür yüzeyde iç kod/alan adı yazılmaz. */
import type { FinansBilesen, FinansNitelik, FinansOneri, FinansToplam, FinansUzlastirma } from "../api/types";
import { sayiBicimi } from "./bicim";
/** parcalar.sayiTr ile aynı biçim (tr-TR, sabit ondalık); lib katmanı React dosyasına bağlanmaz (node testleri). */
const sayiTr = (x: number, ondalik = 0): string => sayiBicimi("tr-TR", { minimumFractionDigits: ondalik, maximumFractionDigits: ondalik }).format(x);

export type FemSekme = "ozet" | "risk" | "mutabakat" | "model";
/** Sekme kodları ve localStorage anahtarı DEĞİŞMEZ (pvq_fem_sekme); yalnız görünür ad ve soru yeni. */
export const SEKMELER: { kod: FemSekme; ad: string; soru: string }[] = [
  { kod: "ozet", ad: "Dönem sonucu", soru: "Ne kazandım, neden?" },
  { kod: "risk", ad: "Yarının riski", soru: "Yarın neyi göze alıyorum?" },
  { kod: "mutabakat", ad: "Mutabakat", soru: "Sonuç doğru ve izlenebilir mi?" },
];
/** Dalga 2-A (YH-024, 27.12.2026; karar K2): «Abonelik değeri» sekmesi Finansal etki'den çıktı — müşterinin finans sayfasında satıcının kendi
 *  değerini sorguluyor ve yanıtı «Kanıt yok» idi. Sekme kodu `model` sözleşmede kalır (FemSekme); tarayıcıda saklı eski seçim listede olmadığı
 *  için «Dönem sonucu»na düşer. Bölümün bileşeni (finans/AbonelikDegeri) yerinde; Kuruluş › Abonelik'e taşıma pilot sonrası. */
export const GIZLI_SEKME = { kod: "model", ad: "Abonelik değeri", soru: "PVQuant kendini karşılıyor mu?" } as const;

/** Öneri kodu → kısa başlık (servis `oneriler()` kodları). Bilinmeyen kod → metnin ilk cümlesi (uydurma yok). */
export const ONERI_BASLIK: Record<string, string> = {
  bildirim_yok: "EPİAŞ bildirimini yükleyin", olcum_eksik: "Eksik ölçümü tamamlayın", piyasa_verisi_eksik: "Piyasa verisi eksik", tarife_yok: "Satış tarifesini girin",
  sapma_buyuk: "Program sapması yüksek", sapma_orta: "Program sapması orta", mutabakat_fark: "Resmî tutarla fark var", olay_kaydi: "Kesintileri olay kaydına işleyin",
  bildirilen_yok: "KGÜP bildirimi yüklenmedi", dsg_kodu: "DSG kodu tanımlı değil", kupst_katsayi: "KÜPST katsayısı", maruziyet: "Önümüzdeki günlerin riski",
  resmi_ay: "Resmî karşılık aylık bildirimde", sozlesme_esigi: "Sözleşme eşiğini girin",
};
export const ONERI_TUR_AD: Record<string, string> = { eylem: "Yapılacak", oneri: "Öneri", bilgi: "Bilgi" };
export const ONERI_SINIF: Record<string, string> = { eylem: "rozet-dikkat", oneri: "rozet-notr", bilgi: "rozet-notr" };   // eylem (uyarı) > öneri (nötr)
export const SAYFA_AD: Record<string, string> = { tahminler: "Tahminler", kgup: "KGÜP sayfası", santralim: "Santral ayarları", kurulus: "Ayarlar", veri: "Veri yükleme", mutabakat: "Bildirimi yükle", sayac: "Sayaç", dogruluk: "Doğruluk", olaylar: "Olay kaydı", portfoyler: "Portföyler" };

/** Uyarı kodu → müşteri dili (servis metni alan adı taşıyor olabilir; görünür yüzeyde bu sözlük). Bilinmeyen kod → servis metni. */
export const UYARI_METNI: Record<string, { uzun: string; kisa: string; sayfa: string }> = {
  dengesizlik_sorumlusu_beyan_yok: { uzun: "Dengesizlik sorumlusu beyan edilmediği için varsayımla hesaplandı.", kisa: "dengesizlik sorumlusu beyan edilmedi", sayfa: "santralim" },
  segment_beyan_yok: { uzun: "Piyasa segmenti beyan edilmedi; dengesizlik tutarı senaryo, KGÜP sapma tutarı hesaplanmadı.", kisa: "piyasa segmenti beyan edilmedi", sayfa: "santralim" },
};

/** Bileşen kodu → kısa kaynak cümlesi (ham `kaynak` yalnız Hesap ayrıntısı tablosunda). */
export const KAYNAK_KISA: Record<string, string> = {
  satis_geliri: "Gerçekleşen üretim × sözleşme fiyatı", satis_geliri_uevm: "Gerçekleşen üretim × PTF", dengesizlik: "EPİAŞ saatlik fiyat ve sistem yönüyle yeniden hesap",
  dengesizlik_kaybi: "Referans gelire göre kayıp", kupst: "Yürürlükteki KÜPST kuralı",
};
/** Kısa bileşen adı (kahraman kalemleri); yoksa API adı. */
export const KALEM_AD: Record<string, string> = { satis_geliri: "Enerji satışı", satis_geliri_uevm: "Üretimin piyasa değeri (PTF ile)", dengesizlik: "Dengesizlik tutarı", dengesizlik_kaybi: "Dengesizlik kaybı", kupst: "KGÜP sapma tutarı" };

export const NITELIK_AD: Record<FinansNitelik, string> = { resmi: "Resmî", hesaplanan: "Hesaplanan", sozlesme_tahmini: "Sözleşme tahmini", senaryo: "Senaryo", eksik: "Eksik" };
export const NITELIK_ACIKLAMA: Record<FinansNitelik, string> = {
  resmi: "EPİAŞ bildirimindeki tutar", hesaplanan: "EPİAŞ fiyatıyla PVQuant yeniden hesabı", sozlesme_tahmini: "Sözleşme fiyatı varsayımıyla; fatura değildir",
  senaryo: "En az bir girdi varsayım; doğrulanmadı", eksik: "Girdi eksik; tutar verilmez",
};
export const REJIM_KISA: Record<string, string> = { ptf: "PTF endeksli", yekdem: "YEKDEM", sabit: "Sabit fiyat (ikili anlaşma)", ppa: "Çok zamanlı / PPA", lisanssiz: "Lisanssız (mahsuplaşma)" };
export const MERCEK_KISA: Record<"nakit" | "performans", string> = {
  nakit: "Tahmini nakit sonucu: satış geliri, dengesizlik tutarı ve KGÜP sapması; EPİAŞ kalemleriyle aynı dilde. Tahsilat kaydı değildir.",
  performans: "Performans değerlemesi: üretimin piyasa fiyatıyla değeri eksi dengesizlik kaybı ve KGÜP sapması. Gelir ve brüt dengesizlik birlikte toplanmaz.",
};
export const MERCEK_BASLIK: Record<"nakit" | "performans", string> = { nakit: "tahmini nakit sonucu", performans: "performans değerlemesi" };

/** Tam TL: tam sayı, tr-TR binlik, eksi «−»; null → «—». Kısaltma («bin TL») KPI'da yok. */
export const tlTam = (v: number | null | undefined): string => v == null || !Number.isFinite(v) ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(Math.round(v)))}`;
/** İşaretli tam TL: +/−. */
export const tlIsaretli = (v: number | null | undefined): string => v == null || !Number.isFinite(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${sayiTr(Math.abs(Math.round(v)))}`;
/** MWh biçimi (bir ondalık). */
export const mwh1 = (v: number | null | undefined): string => v == null || !Number.isFinite(v) ? "—" : `${v < 0 ? "−" : ""}${sayiTr(Math.abs(v), 1)}`;

/** Gelir satırı: toplanır ve tabanı «uevm…» ya da «pozisyon…» (yoksa artı işaretli ilk toplanan satır: eski kayıt). */
export function gelirSatiri(bilesenler: FinansBilesen[]): FinansBilesen | null {
  const t = bilesenler.find((b) => b.toplanir && (b.taban?.startsWith("uevm") || b.taban?.startsWith("pozisyon")));
  if (t) return t;
  return bilesenler.find((b) => b.toplanir && b.tutar_tl != null && b.tutar_tl > 0) ?? null;
}

/** Özet cümlesi için fark: yalnız eksik yokken ve iki değer varken (toplam − gelir). Tek türev sayı; başka yüzde/oran türetilmez. */
export function ozetCumlesi(mk: { bilesenler: FinansBilesen[]; toplam: FinansToplam }, mercek: "nakit" | "performans" | "eski"): { gelir: number; fark: number; metin: string } | null {
  if (mk.toplam.eksik.length > 0 || (mk.toplam.kismi?.length ?? 0) > 0 || mk.toplam.tutar_tl == null) return null;   // F-24: kısmi kapsamlı kalemle özet cümlesi kurulmaz
  const g = gelirSatiri(mk.bilesenler);
  if (!g || g.tutar_tl == null) return null;
  const fark = mk.toplam.tutar_tl - g.tutar_tl;
  const bas = mercek === "performans" ? "Üretiminizin piyasa değeri" : "Satış geliriniz";
  const metin = Math.abs(fark) < 0.5 ? `${bas} ${tlTam(g.tutar_tl)} TL; dengesizlik ve KGÜP sapması net sonucu değiştirmedi.`
    : `${bas} ${tlTam(g.tutar_tl)} TL. Dengesizlik ve KGÜP sapması bunu ${tlTam(Math.abs(fark))} TL ${fark < 0 ? "azalttı" : "artırdı"}.`;
  return { gelir: g.tutar_tl, fark, metin };
}

/** Öneriler: eylem › öneri › bilgi sırası; başlık sözlükten, gövde ilk cümle. */
export function onerileriSirala(liste: FinansOneri[]): FinansOneri[] {
  const sira: Record<string, number> = { eylem: 0, oneri: 1, bilgi: 2 };
  return [...liste].sort((a, b) => (sira[a.tur] ?? 3) - (sira[b.tur] ?? 3));
}
export const ilkCumle = (s: string): string => { const m = /^(.*?[.!?])(\s|$)/.exec(s.trim()); return m ? m[1] : s.trim(); };
export const oneriBaslik = (o: FinansOneri): string => ONERI_BASLIK[o.kod] ?? ilkCumle(o.metin);

/** Üst bölge durum hapı: resmî belge var mı; varsa farkla mı uyumlu mu. Nitelik yeniden sınıflandırılmaz, API'nin durum alanı okunur. */
export type DurumHapi = { tur: "on_hesap" | "resmi_uyumlu" | "resmi_fark" | "resmi_karsilastirildi"; metin: string; kisa: string };
export function durumHapi(uz: Pick<FinansUzlastirma, "resmi"> | null | undefined, kapsam: "santral" | "portfoy"): DurumHapi {
  if (kapsam === "portfoy" || !uz || uz.resmi.bilesenler.length === 0) return { tur: "on_hesap", metin: "Ön hesap, EPİAŞ bildirimi yok", kisa: "Ön hesap" };
  const d = Object.values(uz.resmi.durum ?? {});
  if (d.some((x) => x === "fark")) return { tur: "resmi_fark", metin: "Bildirim yüklü, fark var", kisa: "Fark var" };
  if (d.length > 0 && d.every((x) => x === "uyumlu")) return { tur: "resmi_uyumlu", metin: "Resmî bildirimle uyumlu", kisa: "Uyumlu" };
  return { tur: "resmi_karsilastirildi", metin: "Resmî bildirimle karşılaştırıldı", kisa: "Karşılaştırıldı" };
}

/** Mevzuat dayanağı: `madde` zaten RG içeriyorsa `yayim_rg` eklenmez (tekrar yok). */
export function dayanakMetni(madde: string | null | undefined, yayimRg: string | null | undefined): string {
  const m = (madde ?? "").trim();
  if (!yayimRg) return m || "—";
  if (/\bRG\b/i.test(m) || m.includes(yayimRg)) return m;
  return m ? `${m}, RG ${yayimRg}` : `RG ${yayimRg}`;
}
/** Sicil değer anahtarları → okunur Türkçe. */
export const SICIL_ANAHTAR: Record<string, string> = { acik: "açık", fazla: "fazla", dengede: "dengede", pencere_acilis: "pencere açılış", bytm_son: "BYTM son", son: "son bildirim", teyit: "teyit", eak_acilis: "EAK açılış", n_ariza: "n (arıza)", ariza_esigi: "arıza eşiği", AFL_dali: "AFL dalı" };
export function sicilDegerYaz(d: unknown, derin = 0): string {
  if (d == null) return "—";
  if (typeof d === "number") return sayiTr(d, Number.isInteger(d) ? 0 : 3);
  if (typeof d === "boolean") return d ? "evet" : "hayır";
  if (Array.isArray(d)) return derin > 1 ? "[…]" : d.map((x) => sicilDegerYaz(x, derin + 1)).join(", ");
  if (typeof d === "object") return derin > 1 ? "{…}" : Object.entries(d as Record<string, unknown>).map(([k, x]) => `${SICIL_ANAHTAR[k] ?? k.replace(/_/g, " ")}: ${typeof x === "object" && x !== null ? `(${sicilDegerYaz(x, derin + 1)})` : sicilDegerYaz(x, derin + 1)}`).join(", ");
  return String(d);
}
/** Döneme yürürlük süzgeci (kapalı aralık). */
export const yururlukte = (k: { yururluk_bas: string; yururluk_bit?: string | null }, bas: string, bit: string) => k.yururluk_bas <= bit && (!k.yururluk_bit || k.yururluk_bit >= bas);

/** Eksen tavanı: verinin üstündeki 1–2–5 × 10ⁿ. 0 → 1. */
export function eksenTavani(enb: number): number {
  const v = Math.abs(enb);
  if (!Number.isFinite(v) || v <= 0) return 1;
  const us = 10 ** Math.floor(Math.log10(v)); const kat = v / us;
  return (kat <= 1 ? 1 : kat <= 2 ? 2 : kat <= 5 ? 5 : 10) * us;
}

// ---------------------------------------------------------------- K6 (19.12.2026, §70 F4) — saat kümesi, hesap durumu, yuvarlama ve tahmin hatası metinleri (SAF)
/** Üretim ve program saat kümeleri. Toplamlar farklı saat kümelerindendir: planlanan = programı olan TÜM saatler, ölçülen = ölçümü olan saatler,
 *  fark = yalnız ikisinin birlikte olduğu (ortak) saatlerde gerçekleşen − program (finansal_etki_service.uretim_ozeti_saf). Ortak saat sayısı ölçülen
 *  saat sayısına eşitse (her ölçümlü saatin programı var) ortak saatlerdeki program ve ölçüm toplamları API alanlarından TÜRETİLİR (ölçülen − fark);
 *  değilse türetilmez («—»). Uydurma değer yok. */
export type SaatKumesiOzeti = {
  planlananMwh: number | null; planlananSaat: number; olculenMwh: number | null; olculenSaat: number; beklenenSaat: number; ortakSaat: number;
  farkMwh: number | null; dogrudanFarkMwh: number | null; ortakProgramMwh: number | null; ortakOlculenMwh: number | null; olcumsuzProgramMwh: number | null;
  olcumsuzSaat: number; turetildi: boolean; aciklama: string;
  /** K8.4: değerlerin kaynağı — «sunucu» (API saat kümesi alanları) | «turetilmis» (eski API, web çıkarımı) | «yok» */
  kaynak: "sunucu" | "turetilmis" | "yok";
};
export function saatKumesiOzeti(u: { planlanan: { mwh: number | null; saat: number }; gerceklesen: { mwh: number | null; saat: number; beklenen_saat: number };
                                      sapma: { mwh: number | null; ortak_saat: number; ortak_program_mwh?: number | null; ortak_olculen_mwh?: number | null; olcumsuz_program_mwh?: number | null;
                                               saat_kumesi?: { ortak: number; planlanan: number; olculen: number; program_olcumsuz: number } | null } }): SaatKumesiOzeti {
  const P = u.planlanan.mwh, G = u.gerceklesen.mwh, F = u.sapma.mwh, n = u.sapma.ortak_saat;
  const sayi = (v: number | null | undefined): v is number => v != null && Number.isFinite(v);
  const dogrudan = sayi(P) && sayi(G) ? G - P : null;
  const sk = u.sapma.saat_kumesi;
  if (sk && n > 0 && sayi(F) && sayi(u.sapma.ortak_program_mwh) && sayi(u.sapma.ortak_olculen_mwh)) {   // K8.4: sunucu değerleri (gerçek saat kümesi); ölçümsüz program None → 0 MWh değil «—»
    const olcumsuzSaat = sk.program_olcumsuz, olcumsuzProgram = sayi(u.sapma.olcumsuz_program_mwh) ? u.sapma.olcumsuz_program_mwh : (olcumsuzSaat === 0 ? 0 : null);
    const aciklama = olcumsuzSaat > 0
      ? `Fark yalnız ${sayiTr(n)} ortak saatte hesaplanır (sunucu saat kümesi). ${sayi(dogrudan) ? `Toplamların doğrudan farkı (${mwh1(dogrudan)} MWh) ` : "Toplamların farkı "}ölçümsüz ${sayiTr(olcumsuzSaat)} saatin programını${olcumsuzProgram == null ? "" : ` (${mwh1(olcumsuzProgram)} MWh)`} da içerir; bu saatlerde ölçüm 0 sayılmaz, karşılaştırmaya girmez.${sk.olculen > n ? ` ${sayiTr(sk.olculen - n)} ölçüm saatinde program yok; o saatler de farka girmez.` : ""}`
      : sk.olculen > n ? `Fark ${sayiTr(n)} ortak saatte hesaplanır; ${sayiTr(sk.olculen - n)} ölçüm saatinde program yok, o saatler farka girmez.`
      : "Bütün program saatleri ölçülü; fark toplamların farkına eşittir.";
    return { planlananMwh: P, planlananSaat: u.planlanan.saat, olculenMwh: G, olculenSaat: u.gerceklesen.saat, beklenenSaat: u.gerceklesen.beklenen_saat, ortakSaat: n,
      farkMwh: F, dogrudanFarkMwh: dogrudan, ortakProgramMwh: u.sapma.ortak_program_mwh, ortakOlculenMwh: u.sapma.ortak_olculen_mwh, olcumsuzProgramMwh: olcumsuzProgram,
      olcumsuzSaat, turetildi: false, aciklama, kaynak: "sunucu" };
  }
  const turetilebilir = sayi(P) && sayi(G) && sayi(F) && n > 0 && n === u.gerceklesen.saat;
  const ortakOlculen = turetilebilir ? G : null;
  const ortakProgram = turetilebilir ? G! - F! : null;
  const olcumsuzProgram = turetilebilir ? P! - ortakProgram! : null;
  const olcumsuzSaat = Math.max(0, u.planlanan.saat - n);
  let aciklama: string;
  if (!sayi(F) || n === 0) aciklama = "Program ve ölçümün birlikte olduğu saat yok; fark hesaplanmadı.";
  else if (turetilebilir) aciklama = olcumsuzSaat > 0
    ? `Fark yalnız ${sayiTr(n)} ortak saatte hesaplanır. Toplamların doğrudan farkı (${mwh1(dogrudan!)} MWh) ölçümsüz ${sayiTr(olcumsuzSaat)} saatin programını (${mwh1(olcumsuzProgram!)} MWh) da içerir; bu saatlerde ölçüm 0 sayılmaz, karşılaştırmaya girmez.`
    : `Bütün program saatleri ölçülü; fark toplamların farkına eşittir.`;
  else aciklama = `Fark yalnız ${sayiTr(n)} ortak saatte hesaplanır; planlanan (${sayiTr(u.planlanan.saat)} saat) ve ölçülen (${sayiTr(u.gerceklesen.saat)} saat) toplamları farklı saat kümelerindendir ve doğrudan çıkarılamaz.`;
  return { planlananMwh: P, planlananSaat: u.planlanan.saat, olculenMwh: G, olculenSaat: u.gerceklesen.saat, beklenenSaat: u.gerceklesen.beklenen_saat, ortakSaat: n,
    farkMwh: F, dogrudanFarkMwh: dogrudan, ortakProgramMwh: ortakProgram, ortakOlculenMwh: ortakOlculen, olcumsuzProgramMwh: olcumsuzProgram, olcumsuzSaat, turetildi: turetilebilir, aciklama,
    kaynak: turetilebilir ? "turetilmis" : "yok" };
}

/** Ana tutarın yanındaki durum cümlesi: hesap durumu + fiyat kaynağı + ölçüm kapsamı + resmî bildirim. Tahsilat kaydı değildir. */
export const HESAP_DURUMU_AD: Record<string, string> = { tam: "tam hesap", kismi: "kısmi hesap", senaryo: "senaryo", hesaplanamadi: "hesaplanamadı" };
export function durumCumlesi(o: { meta: { hesap_durumu?: string | null; senaryo?: unknown }; uzlastirma: { fiyat: { epias_saat: number; senaryo_saat: number }; resmi: { bilesenler: unknown[] } };
                               uretim: { gerceklesen: { saat: number; beklenen_saat: number } }; donem: { saat: number } }): string {
  const d = o.meta.hesap_durumu ?? (o.meta.senaryo ? "senaryo" : null);
  const parcalar: string[] = [];
  parcalar.push(d ? `Hesap durumu: ${HESAP_DURUMU_AD[d] ?? d}` : "Hesap durumu: belirtilmedi");
  const f = o.uzlastirma.fiyat; const toplam = f.epias_saat + f.senaryo_saat;
  parcalar.push(f.senaryo_saat > 0 ? `fiyat: ${sayiTr(f.epias_saat)} saat EPİAŞ, ${sayiTr(f.senaryo_saat)} saat senaryo${toplam ? ` (${sayiTr(toplam)} saatten)` : ""}` : "fiyat: EPİAŞ saatlik");
  const g = o.uretim.gerceklesen;
  parcalar.push(g.beklenen_saat ? `ölçüm ${sayiTr(g.saat)} / ${sayiTr(g.beklenen_saat)} saat` : "ölçüm yok");
  parcalar.push(o.uzlastirma.resmi.bilesenler.length > 0 ? "EPİAŞ uzlaştırma bildirimi yüklü" : "EPİAŞ uzlaştırma bildirimi yok (ön hesap)");
  return parcalar.join(" · ") + ". Tahsilat ya da fatura kaydı değildir.";
}

/** Yuvarlama notu: kalemler tam liraya ayrı yuvarlandığında yuvarlanmış kalem toplamı, yuvarlanmış net tutardan ±1 TL ayrışabilir.
 *  Yalnız gerçekten ayrışıyorsa metin döner; hiçbir tutar değiştirilmez (kaynak hassasiyeti korunur). */
export function yuvarlamaNotu(bilesenler: { tutar_tl: number | null; toplanir: boolean }[], toplamTl: number | null): string | null {
  if (toplamTl == null || !Number.isFinite(toplamTl)) return null;
  const girenler = bilesenler.filter((b) => b.toplanir && b.tutar_tl != null && Number.isFinite(b.tutar_tl as number));
  if (girenler.length === 0) return null;
  const kalemToplami = girenler.reduce((a, b) => a + Math.round(b.tutar_tl as number), 0);
  const fark = kalemToplami - Math.round(toplamTl);
  if (fark === 0) return null;
  return `Kalemler tam liraya ayrı yuvarlanır; gösterilen kalemlerin toplamı (${tlTam(kalemToplami)} TL) net tutardan ${sayiTr(Math.abs(fark))} TL ${fark > 0 ? "fazla" : "eksik"} görünür. Hesap tam hassasiyetle yapılır, yalnız gösterim yuvarlanır.`;
}

/** «Tahmin hatası» ölçütü: dönem için doğrulama kaydı yoksa uydurulmaz; Doğruluk sayfası farklı pencere (30/60/90 gün) kullanır, oradaki değer bu dönemin karşılığı değildir. */
export function tahminHatasiMetni(th: { wmape: number | null; dogrulama_n_saat?: number | null; n_saat: number }): { deger: string; not: string; dogrulamaYok: boolean } {
  if (th.wmape == null || !Number.isFinite(th.wmape)) return { deger: "Doğrulama kaydı yok", not: "Bu takvim dönemi için saat saat doğrulama kaydı oluşmadı; Doğruluk sayfasındaki 30/60/90 günlük değerler bu dönemin karşılığı değildir.", dogrulamaYok: true };
  return { deger: `%${sayiTr(th.wmape, 1)}`, not: th.dogrulama_n_saat ? `WMAPE, ${sayiTr(th.dogrulama_n_saat)} doğrulanmış gündüz saatinde` : "WMAPE, dönemin doğrulama kaydından", dogrulamaYok: false };
}

/** «Program farkı» notu: dusukluk.tahmin_hatasi öneri+ölçüm+fiyat birlikte olan saatlerde (dengesizlik çekirdeği); «Fark» satırı bildirilen program dâhil ortak saatlerde — saat kümeleri farklı. */
export function programFarkiNotu(th: { n_saat: number; eksik_mwh: number | null; fazla_mwh: number | null; net_mwh: number | null }, ortakSaat: number): string | null {
  if (!th.n_saat) return null;
  const farkli = th.n_saat !== ortakSaat;
  return `Program farkı (${sayiTr(th.n_saat)} saat; öneri, ölçüm ve fiyat birlikte olan saatler): eksik ${mwh1(th.eksik_mwh ?? 0)} MWh, fazla ${mwh1(th.fazla_mwh ?? 0)} MWh${th.net_mwh != null ? `, net ${th.net_mwh < 0 ? "−" : th.net_mwh > 0 ? "+" : ""}${mwh1(Math.abs(th.net_mwh))} MWh` : ""}.${farkli ? ` «Fark» satırı ${sayiTr(ortakSaat)} ortak saatte (bildirilen program dâhil) hesaplanır; iki saat kümesi farklıdır, değerler birbirine eklenmez.` : " «Fark» satırıyla aynı saat kümesi."}`;
}
