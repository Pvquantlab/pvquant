import { useEffect, useMemo, useRef, useState } from "react";
import { ALARM_KURALI } from "../../lib/alarmSozluk";
import type { ReactNode } from "react";
import { useDamgaSurumu } from "../../shell/damgaOlay";
import { useGorunur } from "../../lib/gorunur";
import type { PilotHazirlik, MeteoTercih, PrKarti, Saglik, AlarmKurallari, FizikTerimleri, FizikOnizleme, Kullanilabilirlik, Tarife, Yekdem, Sensorler, Sensor, Depolama, Kirlenme, VeriYoluOzet, VeriYoluSinama, GolgeGorunum, OlayAdaylari, BulutKimlikDurum, BulutKimlikSonuc, PilotDurum, EdgeToplayici, EdgeToplayiciYeni } from "../../api/types";
import { SEGMENTLER } from "../../api/types";
import type { BildirimBilgisi } from "../../api/types";   // G4-B (K-A)
/** G4-B (K-A): bildirim kesinliği sözcükleri — «doğrulanamadı» kesin hüküm değildir. */
const KESINLIK_AD: Record<string, string> = { dogrulandi: "doğrulandı", kismen: "kısmen doğrulandı", dogrulanamadi: "doğrulanamadı" };
import type { UevcbArama } from "../../api/types";
import type { EChartsOption } from "echarts";
import { api, bellekten, ayniysaEskisi } from "../../api/client";
import { yerelGun } from "../../lib/takvim";   // T4.5-C (F-16)
import { seciciDegeri, turGonderilsin } from "../../lib/santralSinifi";   // YH-013
import { olcumAdiBas, olcumVerisi } from "../../lib/olcumKaynagi";   // YH-003: serinin adı fiilî kaynaktan
import { golgeMetni, modelDurumu, SAPMA_ETIKETI, SAPMA_NOTU } from "../../lib/modEtiketi";   // K2 (§70 F2): servis edilen mod kalibrasyon kaydından çıkarılmaz
import type { SantralOzeti, TahminSerisi, GunesYolu, SaatAyMatrisi } from "../../api/types";
import { EChart } from "../../lib/EChart";
import { useTema } from "../../lib/useTema";
import { Bilgi, Kart, Kpi, sayiTr, sayiTrN, gucTr, enerjiTr, YerTutucu, VeriDurumu, Katla } from "../sayfalar/parcalar";
import { type ActualPoint, type ForecastPoint, type Plant } from "../sayfalar/ProductionForecastChart";
import { TahminGrafigiSecici } from "../../grafik/bilesen/secici";   // 29.11 grafik-p0: yeni grafik katmanı (A/B seçici)
import { Meta } from "../../lib/Meta";
import { gunKapsamiNotu, haftaKapsamiNotu } from "../../lib/durum";   // Paket 7 (T-02): gün kapsamı notu sunucunun sözlüğünden
import type { MeteoKaynaklar, MeteoPlan, MeteoBilesen, KalibrasyonCalistirSonuc, KalibrasyonOzeti, PencereDurumu, DeneyDurum, MeteoOneri, KanitSonucu, MeteoLiteratur } from "../../api/types";   // 08.12 M2 (Adaptif Meteoroloji); 09.12 M3 deney; 09.12 M4 kanıt
import { BILESEN_ETIKETI, PLAN_OTOMATIK, atiflar, kunyeSatirlari, planDogrula, planOtomatikMi, secenekler, planOzeti, deneySatirlari, metrikMetni, oneriMetni, literaturPlani, onerilenMi, planEsitMi, literaturOzeti, literaturSatirlari } from "../../lib/meteoPlan";   // 08.12 M2 + 09.12 M3 + M4

/** 29.10 dil turu — alarm kuralı adları ve açıklamaları (arka uç KURAL_ETIKET ile aynı; sunucu etiket göndermese de kod görünmez).
 *  test/panel/alarm-sozluk.test.ts arka uçla kıyaslar. */
const KURAL_ADI: Record<string, string> = ALARM_KURALI;   // v2.528 (P10): tek kaynak lib/alarmSozluk.ts (zil de aynı adları kullanır)
/** 01.11 Santral ayarları dil turu: her ayar satırı = kısa açıklama (1–2 cümle) + «Ayrıntı» (yerleşik details: klavyeyle Tab + Enter/Boşluk
 *  açılır; ne işe yarar / ne zaman değiştirilir / neyi etkiler). Ayar davranışları ve API değişmedi; yalnız metin ve sunum. */
/** Bilgi simgesi: sol sütunda düğme (aria-expanded/aria-controls, Tab + Enter/Boşluk), açılınca gövde satırın altında tam genişlikte
 *  (dar etiket sütununa sıkışmaz; uzun kontrol bloklarında da düğme açıklamanın hemen altında kalır). Aynı anda bir ayrıntı açık. */
function ayrintiDugmesi(acik: string | null, ayarla: (v: string | null) => void, id: string) {
  const bu = acik === id;
  return (
    // v2.641 inceleme: form denetimi DEĞİL (span role=button) — izleyici rolünde kart fieldset'i pasifken açıklamalar okunabilir kalsın
    <span role="button" tabIndex={0} className="ayar-ayrinti-dugme" aria-expanded={bu} aria-controls={`ayrinti-${id}`} onClick={() => ayarla(bu ? null : id)}
      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); ayarla(bu ? null : id); } }}>
      <span className="bilgi" aria-hidden="true">i</span>{bu ? "Ayrıntıyı gizle" : "Ayrıntı"}
    </span>);
}
function ayrintiGovdesi(acik: string | null, id: string, icerik: ReactNode) {
  return acik === id ? <div id={`ayrinti-${id}`} className="ayar-ayrinti-govde" role="region" aria-label="Ayar ayrıntısı">{icerik}</div> : null;
}
/** v2.543 (P9): depolama bağlantı şekli seçenekleri — ext/turkiye/depolama.KONFIGURASYONLAR ile birebir (sunucu yanıtı varsa o esas). */
const DEPOLAMA_KONF: Record<string, string> = { ek1a: "EK-1a — üretim barası; depolama ayrı kolda", ek1b: "EK-1b — aynı barada birden çok depolama ünitesi", ek1c: "EK-1c — iki üretim barası, ayrı trafo ve ölçü",
  ek1c_dagitim: "EK-1ç — dağıtım şebekesine bağlantı", ek2: "EK-2 — üretim ve depolama ayrı trafo ve ölçüyle" };
const KAL_DURUM: Record<string, string> = { gecti: "kalibrasyon vadesi geçti", yaklasiyor: "kalibrasyon vadesi yaklaşıyor", uygun: "kalibrasyon uygun", tarih_yok: "kalibrasyon tarihi yok" };
/** 13.12 K-3: pencere sınıfı etiketi — iki sınıf ayrı adlandırılır, doğruluk/üstünlük iddiası yok. */
const pencereEtiketi = (sinif: string) => sinif === "tarihsel" ? "tarihsel kalibrasyon (geçmiş dönem, dış meteo zinciri)" : sinif === "operasyonel" ? "operasyonel kalibrasyon (işletme dönemi, kendi hava tahmini arşivi)" : sinif;
/** v2.641 (02B-B10): kirlenme modelinin sayısal terimleri (API'de vardı, UI'da yoktu); aralıklar fizik_service.SAYISAL ile birebir */
const FT_SAYISAL = {
  soiling_gunluk_kayip: { etiket: "Günlük kirlenme kaybı (oran)", aralik: "0–0,02", ornek: "örn. 0,002", ipucu: "Yağışsız her gün biriken kayıp oranı; 0,002 = günde %0,2" },
  soiling_temizleme_mm: { etiket: "Temizleyen yağış (mm/gün)", aralik: "0,5–30", ornek: "örn. 5", ipucu: "Bu eşiği aşan günlük yağış birikimi sıfırlar" },
  soiling_baslangic: { etiket: "Başlangıç kirlenmesi (oran)", aralik: "0–0,3", ornek: "örn. 0,02", ipucu: "Serinin başındaki birikmiş kayıp oranı" },
} as const;
const tarihSaatKisa = (iso: string) => zamanTr(iso);   // T4.5-Ek: piyasa saati, «TSİ» etiketli   // 08.11 inceleme II: değerlendirme anı
/** Alarm kuralları konuya göre gruplanır; sözlükte olmayan yeni kural son gruba düşer (etiket bozulmaz). */
const KURAL_GRUPLARI: { ad: string; kurallar: string[] }[] = [
  { ad: "Veri ve model", kurallar: ["veri_gelmedi", "skill_dustu", "iletisim_kesintisi", "pr_dustu", "clipping_orani_yuksek", "kullanilabilirlik_dustu", "sensor_kalibrasyon"] },
  { ad: "Üretim programı", kurallar: ["kgup_teslim_gecikti", "kgup_revizyon_onerisi"] },
  { ad: "Uzlaştırma ve piyasa", kurallar: ["dengesizlik_asimi", "ptf_dusuk_saat", "ariza_sayaci_yaklasti"] },
  { ad: "Takvim ve hatırlatmalar", kurallar: ["takvim_son_tarih", "teminat_hatirlatma", "avans_hatirlatma"] },
];
/** 01.11 (ikinci dil turu): her kuralın koşulu düz cümle, güncel eşikle — kutunun altında ikinci satır (mono kısaltma «>%3 gelir» kalktı).
 *  Ek türeten sayılarda Türkçe ek sorunu olmasın diye eşik parantezde yazılır. Kaynak: alarm_service.ek_alarmlar / tara / worker zamanları. */
const KURAL_KOSULU: Record<string, (e: Record<string, number>) => string> = {
  veri_gelmedi: () => "Son ölçüm 48 saatten eskiyse (hiç ölçüm gelmemiş santralda ve sanal test santralında bu alarm üretilmez). Kontrol: her gece 07:00",   // v2.641 (02C-B5)
  skill_dustu: () => "Günlük tahmin hatası 7 gün üst üste 30 günlük ortalamanın 1,5 katını aşınca. Kontrol: her gece 07:00",
  iletisim_kesintisi: (e) => `Son ölçüm ${sayiTr(e.iletisim_esik_saat ?? 6, 0)} saatten eskiyse. Kontrol: her saat`,
  pr_dustu: (e) => `30 günlük performans oranı eşiğin (${yuzdeTr((e.pr_esik ?? 0.7) * 100, 0)}) altına düşünce. Kontrol: her gece 07:00`,
  clipping_orani_yuksek: (e) => `Son 7 günde kırpılan saatlerin payı eşiği (${yuzdeTr((e.clipping_esik ?? 0.15) * 100, 0)}) aşınca. Kontrol: her gece 07:00`,
  kullanilabilirlik_dustu: (e) => `Son 30 günün teknik kullanılabilirliği eşiğin (${yuzdeTr((e.kullanilabilirlik_esik ?? 0.97) * 100, 0)}) altında kalınca. Kontrol: her gece 07:00`,
  kgup_teslim_gecikti: () => "Yarının programı için 15:00'a kadar verilmiş tahmin yoksa kritik; tahmin var ama TPYS'ye bildirilen dosya yüklenmemişse uyarı. Kontrol: her gün 15:00, bildirim saati 15:30'da kapanmadan önce",
  kgup_revizyon_onerisi: (e) => `Bugünün programı güncel beklentiden eşik (${yuzdeTr((e.revizyon_esik ?? 0.10) * 100, 0)}) kadar sapınca ve o saatin revizyon süresi geçmediyse. Kontrol: 07:10–18:10 arası saat başı`,
  dengesizlik_asimi: (e) => `Son 30 günün dengesizlik maliyeti gelire oranla eşiği (${yuzdeTr((e.dengesizlik_esik ?? 0.03) * 100, 0)}) aşınca. Kontrol: her gece 07:00`,
  ptf_dusuk_saat: (e) => (e.ptf_esik_tl_mwh ?? 0) <= 0
    ? "Yarın fiyatın sıfır ya da negatif olduğu saat varsa; YEKDEM'li santralde yarının YEK fiyatının altı. Kontrol: her gün 14:40"
    : `Yarın fiyatın ${sayiTr(e.ptf_esik_tl_mwh, 0)} TL/MWh altında olduğu saat varsa. Kontrol: her gün 14:40`,
  ariza_sayaci_yaklasti: (e) => `Bu ayki arıza kaydı eşiğe (${sayiTr(e.ariza_esik ?? 25, 0)}) ulaşınca. Kontrol: her gece 07:00`,
  takvim_son_tarih: (e) => `Takvim'deki her son tarih için ${sayiTr(e.takvim_gun_once ?? 3, 0)} gün kala, bir kez. Kontrol: her gece 07:00`,
  teminat_hatirlatma: () => "Teminat mektubu 10:30'a kadar, teminat kontrolü 11:00. Kontrol: her iş günü 10:15; yalnız lisanslı santral",
  avans_hatirlatma: () => "Avans borcu 15:00'a kadar, alacak 17:00'a kadar. Kontrol: her iş günü 14:45; yalnız lisanslı santral",
  sensor_kalibrasyon: () => "Sensörler kartındaki bir sensörün kalibrasyon vadesi (son kalibrasyon + periyot) geçtiyse; verisi performans oranına girmeye devam eder. Kontrol: her gece 07:00",   // v2.542 (P8b-2)
  sayac_eksik_saat: (e) => `Vadesi gelen (Ölçüm Sist. Yön. m.8(2)) ama PVQuant'a yüklenmemiş sayaç saati eşiğe (${sayiTr(e.sayac_eksik_esik_saat ?? 24, 0)} saat) ulaşınca; aylık okumalı sayaçta veri günü geçmiş dönemin eksiği. Kontrol: her gece 07:00`,   // v2.526 (P7b)
};
/** Eşik girişleri: API ondalık oran tutan eşikleri (performans, kırpma, kullanılabilirlik, dengesizlik, revizyon) panel yüzde gösterir ve
 *  kaydederken 100'e böler; ötekiler sayı. Aralıklar alarm_service.kural_ayarla doğrulamasıyla aynı. */
const ESIK_ALANLARI: { k: string; etiket: string; yuzde?: boolean; aralik: string }[] = [
  { k: "pr_esik", etiket: "Performans oranı (%)", yuzde: true, aralik: "30–100" },
  { k: "clipping_esik", etiket: "Kırpma oranı (%)", yuzde: true, aralik: "1–100" },
  { k: "iletisim_esik_saat", etiket: "İletişim kesintisi (saat)", aralik: "1–48" },
  { k: "kullanilabilirlik_esik", etiket: "Kullanılabilirlik (%)", yuzde: true, aralik: "50–100" },
  { k: "dengesizlik_esik", etiket: "Dengesizlik maliyeti (gelirin %'si)", yuzde: true, aralik: "1–50" },
  { k: "revizyon_esik", etiket: "Program revizyonu sapması (%)", yuzde: true, aralik: "1–100" },
  { k: "takvim_gun_once", etiket: "Son tarihe kaç gün kala", aralik: "1–30" },
  { k: "ptf_esik_tl_mwh", etiket: "Düşük fiyat eşiği (TL/MWh)", aralik: "0 = sıfır ve negatif fiyat" },
  { k: "ariza_esik", etiket: "Arıza sayacı (adet)", aralik: "1–30" },
  { k: "sayac_eksik_esik_saat", etiket: "Eksik sayaç saati (adet)", aralik: "1–744" },   // v2.526 (P7b)
];
import { sayiOku as sayiOkuTr, tarihBicimi, yuzdeTr, zamanTr, saatDilimiEtiketi } from "../../lib/bicim";   // v2.641: dosyadaki yerel tarife sayiOku ile çakışmasın
import { rolum } from "../../api/client";   // v2.641: izleyici rolünde yazma kontrolleri pasif
import { yillikArtisNotu } from "../../lib/tarifeMetin";   // T4.6 (B6): yıllık artış ve baz yılı varsayımı ekranda açık yazılır
import { simdiDegeri, simdiGercekSon } from "../sayfalar/tahminPencere";
import { useT0 } from "../../lib/useT0";   // G4-C1: kadran son tamamlanmış saatin ölçümü
/** G4-C1 (QA İ-2): kadran ve not — veri türüne göre ad; sentetik/arşiv canlı ölçüm diye sunulmaz.
 *  YH-003: canlı serinin adı sabit «SCADA ölçümü» değildir; fiilî kaynaktan okunur (lib/olcumKaynagi: «SCADA verisi», «EPİAŞ Şeffaflık verisi», bilinmiyorsa «ölçüm»). */
const OLCUM_ADI: Record<string, string> = { sentetik: "sentetik veri", tarihsel_arsiv: "arşiv verisi", yok: "ölçüm" };
/** D-9 (UAT 22.11): santral değişince ayar yanıtı gelene dek yazma yok — önceki santralın segmenti/UEVÇB'si yeni santrala gitmesin. */
const AYAR_OKUNMADI = "Santral ayarları henüz okunmadı; birkaç saniye sonra yeniden deneyin.";
const OLCUM_NOTU: Record<string, string> = { sentetik: "Gerçekleşen seri sentetik veridir; canlı ölçüm olarak okunmamalı.", tarihsel_arsiv: "Gerçekleşen seri tarihsel arşiv verisidir; canlı ölçüm olarak okunmamalı." };
import { Cubuklar } from "./Cubuklar";
import { raporDegerEkseni, raporEksenYazisi, raporIpucu, raporTabanEkseni } from "../../grafik/rapor";
// UI03 (24.12.2026): 4 sekmeli kokpit — sunum bileşenleri (KokpitParcalari.tsx), saf hesap (kokpitHesap.ts) ve yalnız jetonlardan kurulu stil (santralim.css)
import "./santralim.css";
import "./veriSaha.css";
import { VeriSahaSekmesi } from "./VeriSaha";
import { PILOT_DURUM, SENSOR_FORM_BOS, baglantiFormu, gunKisa, hedefFormu, hedefGovdesi, type SensorForm } from "./veriSahaHesap";   // Faz 1: sekmenin sözlükleri ve saf hesapları ortak modülde
import type { EpiasUretim } from "../../api/types";
import { IsiMatrisi, KpiSeridi, Parcali, SantralBasligi, SekmeCubugu, VeriDefteri, type KpiHucresi } from "./KokpitParcalari";
import { SEKMELER, aylikDenetle, aylikOlcek, gunGerceklesenKwh, gunPenceresi, profilDenetle, sekmeAdresi, sekmeOku, seriDenetle, veriDefteri, type IsiKipi, type SantralSekme } from "./kokpitHesap";
import { Secici } from "../../ui/Secici";   // 26.12.2026: yerel select yerine Solargis seçicisi (aynı onChange sözleşmesi)
import { aliciGizliMetni, TL_KAPALI_NOTU, tlGorur } from "../../lib/rol";   // YH-033; R4 (kalan izleyici TL yüzeyleri)
/** UI03: sekme paneli kimliği (sekme düğmeleri aria-controls ile buna bağlanır). */
const PANEL_ID = "snt-panel";

/** v2.200 (D imzasi): 7 gunluk gorunum — cubuk yerine profilli tablo.
 *  Gun-ici profil 16 gunluk saatlik P50'den turetilir (dilimleme istemcide,
 *  Tahminler kalibi); toplam MWh API'nin kendi gunluk degeridir. Tum gunler
 *  AYNI olcekle cizilir — profiller karsilastirilabilir kalsin. */
// v2.640: EAK kaynağı müşteri etiketi (iç kod «kurulu_guc» mesaja sızıyordu) ve MW altı güçte kW gösterimi («0,00 MW» yerine «2 kW»)
const EAK_KAYNAK_ETIKET: Record<string, string> = { kurulu_guc: "kurulu güç", ac_tavani: "AC sınırı", eak_alani: "EAK alanı", gecici: "geçici kısıt", olay: "olay kaydı" };
const PILOT_ALAN_ETIKET: Record<string, string> = { panel_tipi: "Panel tipi", bifasiyal: "Bifasiyal", izleyici: "İzleyici", ac_siniri_kw: "AC sınırı", olcum_siniri: "Ölçüm sınırı", devreye_alma_tarihi: "Devreye alma tarihi" };
/** Tarife türünün ekran adı (form seçenekleriyle aynı sözcükler); izleyici satırı yalnız bunu yazar. */
const TARIFE_TIP_AD: Record<string, string> = { sabit: "sabit fiyat", cok_zamanli: "çok zamanlı (gündüz/puant/gece)", ptf: "piyasa (PTF) endeksli", yekdem: "YEKDEM (YEK destek fiyatı)" };
function eakKaynakEtiketi(kaynak: string): string { return kaynak.split("+").map((p) => EAK_KAYNAK_ETIKET[p] ?? p).join(" + "); }
function eakGucMetni(mw: number): string { return mw >= 1 ? `${sayiTr(mw, 2)} MW` : `${sayiTr(Math.round(mw * 1000))} kW`; }

function gunAnahtari(ms: number, tz: string): string {
  return tarihBicimi("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));
}

function GunProfili({ noktalar, tepe, vurgu }:
  { noktalar: number[]; tepe: number; vurgu?: boolean }) {
  if (noktalar.length < 2 || tepe <= 0)
    return <span style={{ color: "var(--soluk)" }}>—</span>;
  const d = noktalar.map((v, i) =>
    `${(2 + (i / (noktalar.length - 1)) * 96).toFixed(1)},${(23 - (v / tepe) * 19).toFixed(1)}`)
    .join(" ");
  return (
    <svg viewBox="0 0 100 26" aria-hidden="true"
      style={{ width: 100, height: 26, display: "block" }}>
      <polyline points={d} fill="none"
        stroke="var(--chart-p50-future)"   /* G3-B (U-3): P50 profili TAHMİN → mavi; yeşil çubuk jetonu aylık üretim çubuklarına aittir; bugün kalınlıkla vurgulanır */
        strokeWidth={vurgu ? 2.4 : 1.4} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** v2.368 — yöntem adları ÖZEL ADDIR (kurum/kişi/şirket), çevrilmez;
 *  görünür etikette doğru yazım kullanılır. Sözlükte olmayan ham değer
 *  alt-çizgisiz aynen basılır (yeni yöntem eklenince etiket bozulmaz). */
const YONTEM_ADI: Record<string, string> = {
  physical: "fiziksel", ashrae: "ASHRAE", martin_ruiz: "Martin–Ruiz",
  first_solar: "First Solar", kimber: "Kimber", nrel: "NREL",
};

// 24.10: grafik özellikleri sabit nesne — her render'da yeni {} üretilip option'ın yeniden kurulmasını önler
const GRAFIK_OZELLIKLERI = { exportButtons: true } as const;  // v2.215: PNG/CSV — SaaS eylemi

export function Santralim({ plantId, ad }: { plantId: string; ad?: string }) {
  // 24.10 açık tema geçiş turu: özet ve seri BAYAT-ÖNCE — bellekte son yanıt varsa (60 sn dolmuş olsa da) sayfa anında
  // çizilir, ağdan gelen yanıt üstüne yazar (Portföy kalıbı). İstekler zaten bağımsızdı; yalnız başlangıç durumu değişti.
  const [o, setO] = useState<SantralOzeti | null>(() => bellekten.ozet(plantId) ?? null);
  // 16.11 gezinme hızı — yarış koruması: santral değişince eski santralın geç gelen yanıtı yeni santralın durumuna yazılmaz (her .then plantRef'e bakar)
  const plantRef = useRef(plantId); plantRef.current = plantId;
  // 17.11 Santralim hız turu — görünürlük kapıları: ilk ekran (özet, seri, PR, sağlık, sensör, segment, kullanılabilirlik) hemen;
  // «Santral» bölümü (veri kaynakları, kaynak kıyası, pilot, bulut kimliği) ve ayarlar (tarife, alarm, fizik) bölge yaklaşınca;
  // sayfa altı (kirlenme, saat×ay, güneş yolu) kaydırılınca. ÖLÇÜLDÜ (canlı 17.11): 18 eşzamanlı istek 4 işçide her birini
  // 1,1–1,5 s kuyruğa sokuyordu; aynı uçlar tek tek 5–60 ms. İlk ekran artık 6 istek.
  const [santralRef, santralGorunur] = useGorunur<HTMLElement>();
  const [ayarRef, ayarGorunur] = useGorunur<HTMLDivElement>();
  const [altRef, altGorunur] = useGorunur<HTMLElement>();
  const [pr, setPr] = useState<PrKarti | null>(null);   // v2.249
  const [seri, setSeri] = useState<TahminSerisi | null>(() => bellekten.tahmin(plantId, "16d") ?? null);
  // K2 (§70 F2): servis edilen mod YALNIZ tahmin yanıtından, kalibrasyon kaydından ÇIKARILMAZ. Önce Kabuk üst şeridiyle aynı bellek (fetch yanıtı);
  // yoksa bu sayfanın kendi tahmin yanıtı (`seri.mod`/`kosu_zamani` = yanıtın mode/run_at alanları; örnek kipte tek kaynak). `seri` değişince tazelenir.
  const servis = useMemo(() => bellekten.servisModu(plantId) ?? (seri ? { plant_id: plantId, mod: seri.mod, kosu_zamani: seri.kosu_zamani } : undefined), [plantId, seri]);
  const md = useMemo(() => modelDurumu(o?.mod ?? null, servis, plantId, Date.now()), [o?.mod, servis, plantId]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [gy, setGy] = useState<GunesYolu | null>(null);
  const [sam, setSam] = useState<SaatAyMatrisi | null>(null);
  const { n, oku } = useTema();
  const ds = useDamgaSurumu();   // 26.10 eşzamanlama: damga (yeni koşu/ölçüm/fiyat/iş) değişince veri efektleri yeniden koşar
  // UI03 (24.12.2026): 4 sekme. Sekme adres sorgusuyla eşlenir (?sekme=profil; varsayılan sekmede anahtar yazılmaz) ve yalnız ETKİN sekmenin paneli
  // bağlanır: bölge verileri mevcut görünürlük kapılarıyla (santralRef / ayarRef / altRef) o sekme açılınca istenir. Form durumu bu bileşende
  // yaşadığı için sekme değişimi kaydedilmemiş girdiyi silmez. Sağlayıcı dönüşü (?bulut_oauth=) sonucu veri sekmesinde gösterildiği için orada açılır.
  const [sekme, setSekme] = useState<SantralSekme>(() => (new URLSearchParams(window.location.search).has("bulut_oauth") ? "veri" : sekmeOku(window.location.search)));
  const [gunSecim, setGunSecim] = useState<"bugun" | "yarin">("bugun");
  const [isiKipi, setIsiKipi] = useState<IsiKipi>("guc");
  const [epias, setEpias] = useState<EpiasUretim | null | undefined>(undefined);   // undefined = okunuyor, null = alınamadı
  const [seriYok, setSeriYok] = useState(false); const [samYok, setSamYok] = useState(false);   // boş durum ile yükleniyor durumu ayrılır
  useEffect(() => { setEpias(undefined); setSeriYok(false); setSamYok(false); }, [plantId]);
  useEffect(() => { api.epiasUretim(plantId).then((v) => { if (plantRef.current === plantId) setEpias(v); }).catch(() => { if (plantRef.current === plantId) setEpias(null); }); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {   // App'in #sayfa/santral eşlemesi aynı çizimde koşar; sorgu onun ardından yazılır (replaceState: geçmişe kayıt eklemez)
    const z = window.setTimeout(() => { const l = window.location; const hedef = sekmeAdresi(l.pathname, l.search, l.hash, sekme); if (hedef !== l.pathname + l.search + l.hash) history.replaceState(history.state, "", hedef); }, 0);
    return () => window.clearTimeout(z);
  }, [sekme, plantId]);
  useEffect(() => () => { const l = window.location; history.replaceState(history.state, "", sekmeAdresi(l.pathname, l.search, l.hash, null)); }, []);   // sayfadan çıkınca sorgu anahtarı kalmaz
  const [oHata, setOHata] = useState(false);   // 26.10 denetim-3: özet alınamazsa iskelet sonsuza dek kalıyordu (yakalanmamış ret)
  useEffect(() => { setO(bellekten.ozet(plantId) ?? null); setOHata(false);
    api.ozet(plantId).then((v) => { if (plantRef.current === plantId) setO((e) => ayniysaEskisi(e, v)); }, () => { if (plantRef.current === plantId) setOHata(true); }); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setSeri(bellekten.tahmin(plantId, "16d") ?? null); api.tahmin(plantId, "16d").then((v) => { if (plantRef.current === plantId) { setSeri((e) => ayniysaEskisi(e, v)); setSeriYok(false); } }).catch(() => { if (plantRef.current === plantId) setSeriYok(true); }); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps   // v2.365: kosusuz santralda 404 gurultusuz // v2.166: D1 — tam seri cek, istemcide "24h" dilimle (Tahminler kalibi)
  useEffect(() => { if (!altGorunur) return; api.gunesYolu(plantId).then((v) => { if (plantRef.current === plantId) setGy(v); }).catch(() => {}); }, [plantId, ds, altGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!altGorunur) return; api.saatAyMatrisi(plantId).then((v) => { if (plantRef.current === plantId) { setSam(v); setSamYok(false); } }).catch(() => { if (plantRef.current === plantId) setSamYok(true); }); }, [plantId, ds, altGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.pr(plantId).then((v) => { if (plantRef.current === plantId) setPr(v); }).catch(() => {}); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps   // v2.249
  const [sg, setSg] = useState<Saglik | null>(null);   // v2.256
  const [seg, setSeg] = useState<{ segment: string | null; dengesizlik_sahibi: string | null; bildirim?: BildirimBilgisi } | null>(null);   // v2.260; G4-B bildirim muhatabı
  // v2.513 (04 #14 kalan): UEVÇB kodu panelde görünür/düzenlenir; EPİAŞ Şeffaflık'tan kuruluş adıyla aranır (organization-list + uevcb-list)
  const [uevcb, setUevcb] = useState<string>("");
  // v2.539 (EK-3 DK-258/261): DSG kodu (aynı kod = aynı grup) ve toplayıcı portföyü işareti (DSG dışı, DUY m.20(4))
  const [dsgKodu, setDsgKodu] = useState<string>("");
  const [toplayici, setToplayici] = useState<boolean>(false);
  const [dsgMesaj, setDsgMesaj] = useState<string | null>(null);
  const [katilimci, setKatilimci] = useState<string>("");   // v2.541 (DK-252): piyasa katılımcısı kodu
  const [ldyeum, setLdyeum] = useState<string>("");         // v2.541 (DK-804): lisanstaki yıllık üretim miktarı (MWh)
  // v2.540 (EK-3 DK-612): YEK-G sisteminde kayıtlı tesis (beyan) → Olay kaydında eşik altı arıza için dâhilî bilgi hatırlatması (Karar 14967 Ek sıra 17)
  const [yekG, setYekG] = useState<boolean>(false);
  // v2.543 (P9 hazırlık): depolama ünitesi beyanı — dengeleme birimi eşiği (30 MW), emre amadelik eşiği (%85/%80), ayrı UEVÇB; hesap yok
  const [dep, setDep] = useState<Depolama | null>(null);
  const [df, setDf] = useState<{ guc: string; kap: string; konf: string; uevcb: string; kabul: string; but: boolean }>({ guc: "", kap: "", konf: "", uevcb: "", kabul: "", but: false });
  const [depMesaj, setDepMesaj] = useState<string | null>(null);
  const depDoldur = (d: Depolama | null | undefined) => { if (!d) return; setDep(d); setDf({ guc: d.guc_mw != null ? String(d.guc_mw) : "", kap: d.kapasite_mwh != null ? String(d.kapasite_mwh) : "", konf: d.konfigurasyon ?? "", uevcb: d.uevcb ?? "", kabul: d.kabul_tarihi ?? "", but: !!d.butunlesik }); };
  const depKaydet = (sil = false) => {
    if (seg === null) { setDepMesaj(AYAR_OKUNMADI); return; }   // D-9
    if (!seg.segment) { setDepMesaj("Önce piyasa segmentini seçin."); return; }
    const hedef = plantId;   // D-9: yanıt gelene dek santral değişirse eski yanıt yeni ekrana yazılmaz
    setDepMesaj(null);
    if (!sil && ((df.guc.trim() !== "" && sayiOkuTr(df.guc) === null) || (df.kap.trim() !== "" && sayiOkuTr(df.kap) === null))) { setDepMesaj("Güç ve kapasite sayı olmalı (örn. 12,5 ya da 12.000)."); return; }   // v2.641 (02B-B6)
    const g = sil ? { depolama_gucu_mw: null } : { depolama_gucu_mw: sayiOkuTr(df.guc), depolama_kapasite_mwh: sayiOkuTr(df.kap),
      depolama_konfigurasyon: df.konf || null, depolama_uevcb: df.uevcb || null, depolama_kabul_tarihi: df.kabul || null, depolama_butunlesik: df.but };
    api.segmentAyarla(plantId, seg.segment, uevcb || undefined, { depolama: g }).then((r) => { if (plantRef.current !== hedef) return; const d = (r as unknown as { depolama?: Depolama }).depolama; depDoldur(d); setDepMesaj(d?.var ? `Kaydedildi: ${sayiTr(d.guc_mw ?? 0, 1)} MW depolama ünitesi.` : "Kaydedildi: depolama beyanı kaldırıldı."); })
      .catch((e) => setDepMesaj(`Kaydedilemedi: ${String((e as Error).message ?? e)}`));
  };
  const [yekGMesaj, setYekGMesaj] = useState<string | null>(null);
  const yekGKaydet = (v: boolean) => {
    if (seg === null) { setYekGMesaj(AYAR_OKUNMADI); return; }   // D-9
    if (!seg.segment) { setYekGMesaj("Önce piyasa segmentini seçin."); return; }
    const hedef = plantId;
    api.segmentAyarla(plantId, seg.segment, uevcb || undefined, { yek_g_kayitli: v }).then(() => { if (plantRef.current !== hedef) return; setYekG(v); setYekGMesaj(v ? "Kaydedildi: YEK-G sisteminde kayıtlı." : "Kaydedildi: YEK-G kaydı yok."); })   // v2.641 (02B-B7): kutu yalnız başarıda değişir
      .catch((e) => setYekGMesaj(`Kaydedilemedi: ${String(e.message ?? e)}`));
  };
  const dsgKaydet = () => {
    if (seg === null) { setDsgMesaj(AYAR_OKUNMADI); return; }   // D-9
    if (!seg.segment) { setDsgMesaj("Önce piyasa segmentini seçin."); return; }
    const hedef = plantId;
    const ld = ldyeum.trim() === "" ? 0 : Number(ldyeum.replace(/\./g, "").replace(",", "."));   // v2.641 (02B-B3): boş → 0 → sunucu siler (null «dokunma» demekti)
    if (ld !== null && (!Number.isFinite(ld) || ld < 0)) { setDsgMesaj("Lisanstaki yıllık üretim miktarı sayı olmalı (MWh)."); return; }
    api.segmentAyarla(plantId, seg.segment, uevcb || undefined, { dsg_kodu: dsgKodu.trim(), toplayici_portfoyu: toplayici, piyasa_katilimcisi: katilimci.trim(), lisans_yillik_uretim_mwh: ld })
      .then((r) => { if (plantRef.current !== hedef) return; setSeg((s) => (s && r.bildirim ? { ...s, bildirim: r.bildirim } : s)); setDsgKodu(dsgKodu.trim()); setKatilimci(katilimci.trim()); setDsgMesaj(`Kaydedildi: ${dsgKodu.trim() ? `DSG ${dsgKodu.trim()}` : "DSG kodu yok"}${katilimci.trim() ? `, katılımcı ${katilimci.trim()}` : ""}${toplayici ? ", toplayıcı portföyünde" : ""}${ld ? `, lisans yıllık üretim ${ld} MWh` : ""}.`); })
      .catch((e) => setDsgMesaj(`Kaydedilemedi: ${String(e.message ?? e)}`));
  };
  const [uevcbMesaj, setUevcbMesaj] = useState<string | null>(null);
  const [gtsAdi, setGtsAdi] = useState<string>("");   // v2.541 (EK-2 DK-267): GTŞ/toplayıcı adı — UEVÇB kodu yoksa portföy KÜPST gruplaması
  const gtsAdiKaydet = () => {
    if (seg === null) { setUevcbMesaj(AYAR_OKUNMADI); return; }   // D-9
    if (!seg.segment) { setUevcbMesaj("Önce piyasa segmentini seçin."); return; }
    const hedef = plantId;
    api.segmentAyarla(plantId, seg.segment, uevcb || undefined, { gts_toplayici_adi: gtsAdi.trim() }).then((r) => { if (plantRef.current !== hedef) return; setSeg((s) => (s && r.bildirim ? { ...s, bildirim: r.bildirim } : s)); setGtsAdi(gtsAdi.trim()); setUevcbMesaj(gtsAdi.trim() ? `Kaydedildi: GTŞ/toplayıcı ${gtsAdi.trim()}.` : "Kaydedildi: GTŞ/toplayıcı adı yok."); })
      .catch((e) => setUevcbMesaj(`Kaydedilemedi: ${String(e.message ?? e)}`));
  };
  const [uevcbArama, setUevcbArama] = useState<string>("");
  const [uevcbAday, setUevcbAday] = useState<UevcbArama | null | "yok">(null);
  const uevcbKaydet = (kod: string) => {
    if (seg === null) { setUevcbMesaj(AYAR_OKUNMADI); return; }   // D-9
    if (!seg.segment) { setUevcbMesaj("Önce piyasa segmentini seçin."); return; }
    const hedef = plantId;
    // v2.640: boş dize SİLER (eskiden undefined → sunucu dokunmuyor, UI «Kaydedildi» diyordu)
    api.segmentAyarla(plantId, seg.segment, kod.trim()).then(() => { if (plantRef.current !== hedef) return; setUevcb(kod.trim()); setUevcbMesaj(kod.trim() ? `Kaydedildi: ${kod.trim()}` : "Kaydedildi."); }).catch((e) => setUevcbMesaj(`Kaydedilemedi: ${String(e.message ?? e)}`));
  };
  const uevcbAra = () => {
    setUevcbMesaj(null); setUevcbAday(null);
    api.uevcbAra(uevcbArama).then((r) => setUevcbAday(r ?? "yok")).catch((e) => { setUevcbAday("yok"); setUevcbMesaj(`Arama yapılamadı: ${String(e.message ?? e)}`); });
  };
  useEffect(() => { api.dengesizlik(plantId, 14).then((d) => { if (!d || plantRef.current !== plantId) return; setSeg({ segment: d.segment.segment, dengesizlik_sahibi: d.segment.dengesizlik_sahibi, bildirim: d.segment.bildirim }); setSinif({ santral_turu: d.segment.santral_turu ?? "operasyonel", veri_turu: d.segment.veri_turu ?? "canli", beyan: d.segment.beyan_edildi !== false }); setUevcb(d.segment.uevcb ?? ""); setDsgKodu(d.segment.dsg_kodu ?? ""); setToplayici(!!d.segment.toplayici_portfoyu); setYekG(!!d.segment.yek_g_kayitli); depDoldur(d.segment.depolama); setKatilimci(d.segment.piyasa_katilimcisi ?? ""); setLdyeum(d.segment.lisans_yillik_uretim_mwh != null ? String(d.segment.lisans_yillik_uretim_mwh).replace(".", ",") : "");   /* v2.641: ondalık virgülle (28000.5 → «28000,5»; noktalı gösterim binlik sanılıp 280005 oluyordu) */ setGtsAdi(d.segment.gts_toplayici_adi ?? ""); /* D-9 QA İ-1: satır yorumu bu iki çağrıyı yutuyordu (v2.641'den beri GTŞ adı okunmuyordu; boş Kaydet kayıtlı adı silerdi) */ if (d.luy_istisna !== undefined) setLuyIstisna((v) => (v === null ? !!d.luy_istisna : v));
    if (d.program) { setPozKaynak((v) => v ?? d.program!.pozisyon.kaynak); if (d.program.pozisyon.sabit_mwh != null) setPozSabit((v) => v || String(d.program!.pozisyon.sabit_mwh)); } }).catch(() => {}); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.saglik(plantId).then((v) => { if (plantRef.current === plantId) setSg(v); }).catch(() => {}); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps
  // v2.274 (Dalga 3 tamamlayıcısı): fizik terimleri — santral bazında aç/kapa + "açsam ne değişir?" önizlemesi
  const [ft, setFt] = useState<FizikTerimleri | null>(null);
  const [ftOn, setFtOn] = useState<FizikOnizleme | null>(null);
  const [ftMesaj, setFtMesaj] = useState<string | null>(null);
  useEffect(() => { if (!ayarGorunur) return; api.fizikTerimleri(plantId).then((v) => { if (plantRef.current === plantId) setFt(v); }).catch(() => {}); }, [plantId, ds, ayarGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [ftSon, setFtSon] = useState<Record<string, string>>({});
  const ftDegistir = (k: string, v: string) => {   // v2.641 (02B-B10): birden çok terim birikir; önizleme ve Uygula tümünü gönderir (eskiden yalnız sonuncusu gidiyordu)
    const aday: Record<string, string> = { ...ftSon, [k]: v };
    if (ft && String((ft as unknown as Record<string, unknown>)[k] ?? "") === v) delete aday[k];   // mevcut değere dönüldüyse değişiklik değil (sayısal terimler metin olarak kıyaslanır)
    setFtMesaj(null); setFtOn(null); setFtSon(aday);
    if (Object.keys(aday).length === 0) return;
    api.fizikOnizle(plantId, aday).then(setFtOn).catch((e) => setFtMesaj(String((e as Error).message ?? e)));
  };
  const ftUygula = (aday: Record<string, string>) => {
    api.fizikAyarla(plantId, aday).then((r) => { setFt(r); setFtOn(null); setFtSon({}); setFtMesaj(`Kaydedildi (${Object.keys(aday).length} terim). Bir sonraki tahminden itibaren geçerli.`); })
      .catch((e) => setFtMesaj(String((e as Error).message ?? e)));
  };
  // v2.275 (Dalga 4 tamamlayıcısı): EAK alanı + geçici kısıt — KGÜP ve toplayıcı çıktısı bunu okur
  const [eakKw, setEakKw] = useState<string>(""); const [gecKw, setGecKw] = useState<string>(""); const [gecBitis, setGecBitis] = useState<string>("");
  const [dengelemeBirimi, setDengelemeBirimi] = useState<boolean>(false);   // 29.10 (F-05): 15 dk dilimleme yalnız dengeleme birimi
  const [arizaAy, setArizaAy] = useState<string>("");   // 29.10 (v2.505): bu ay bildirilen arıza kaydı — KÜPST katsayısı eşiğinde yükselir
  const [teminatKat, setTeminatKat] = useState<string>("");   // v2.522 (P2b): dengesizlik teminatı risk katsayısı (değeri kaynakta yok; müşteri girer)
  const [kullSoz, setKullSoz] = useState<string>("");
  const [butceMwh, setButceMwh] = useState<string>("");       // v2.534 (P8b-1): finansal modeldeki yıllık bütçe (MWh); P-değeri kıyasında bütçe oranı         // v2.533 (P8a, K-07): O&M sözleşmesindeki kullanılabilirlik eşiği (%); açık kWh/TL kıyas tabanı
  const [prRef, setPrRef] = useState<string>("");   // v2.542 (P8b-2): tasarım/sözleşme PR (%) — ölçülen havayla beklenen üretimin referansı
  // v2.544 (dalga 3 kalanı): kirlenme göstergesi (açık-gök) ve veri yolu beyanı
  const [kir, setKir] = useState<Kirlenme | null | undefined>(undefined);
  const [vy, setVy] = useState<VeriYoluOzet | null>(null);
  const [golge, setGolge] = useState<GolgeGorunum | null | undefined>(undefined);   // v2.550 (D5): gölge görünüm
  const [golgeSinir, setGolgeSinir] = useState<string | null>(null);   // v2.641 (02A-B10): null = beyan edilen sınır (IEC 104 ayarı ya da Modbus profili)
  const [adaylar, setAdaylar] = useState<OlayAdaylari | null | undefined>(undefined);   // v2.555 (V2): olay adayları
  const [vyf, setVyf] = useState<{ tur: string; saglayici: string; periyot: string; onay: boolean; not: string; cekis: boolean; startdt: boolean }>({ tur: "", saglayici: "", periyot: "", onay: false, not: "", cekis: false, startdt: false });   // v2.548: startdt = IEC 104 sahip onayı
  const [vyMesaj, setVyMesaj] = useState<string | null>(null);
  const [vyb, setVyb] = useState<{ host: string; port: string; birim: string; zaman: string; profil: string; ca: string; cihazlar: string }>({ host: "", port: "502", birim: "1", zaman: "", profil: "sunspec", ca: "1", cihazlar: "" });   // v2.554: ca = IEC 104 ortak adres   // v2.552 (S2): kayıt haritası   // v2.545: Modbus TCP/SunSpec hedefi
  const [sinama, setSinama] = useState<VeriYoluSinama | null | "bekliyor">(null);
  const [bulutKimlik, setBulutKimlik] = useState<Record<string, string>>({});   // v2.562: sağlayıcının kimlik alanları sicilden   // v2.547: yalnız sınama isteğinde gider, kaydedilmez
  const [bulutBolge, setBulutBolge] = useState<string>("intl");
  const [pilot, setPilot] = useState<PilotDurum | null>(null);   // v2.560 (Aşama 4)
  const [edge, setEdge] = useState<{ toplayicilar: EdgeToplayici[]; not: string } | null>(null);   // v2.561 (Aşama 6)
  const [edgeYeni, setEdgeYeni] = useState<EdgeToplayiciYeni | null>(null);
  const [refSinir, setRefSinir] = useState<string | null>(null);   // v2.641 (02A-B10): null = beyan edilen sınır
  const beyanSinir = (v: VeriYoluOzet | null): string => v?.beyan?.iec104?.sinir || v?.profiller?.find((x) => x.kod === v?.beyan?.baglanti?.profil)?.sinir || "inverter_ac";
  const refSinirEtkin = refSinir ?? beyanSinir(vy); const golgeSinirEtkin = golgeSinir ?? beyanSinir(vy);
  const [refMesaj, setRefMesaj] = useState<string | null>(null);
  const [pilotHata, setPilotHata] = useState<string | null>(null);   // v2.641 (02A-B13): okunamadıysa kart sessizce gizlenmez (404 = uç yok → eski davranış: gizli)
  const pilotHatasi = (e: unknown) => { const m = String((e as Error).message ?? e); return m.startsWith("404") ? null : m; };
  const pilotYukle = () => { setPilotHata(null); api.pilot(plantId).then(setPilot).catch((e) => { setPilot(null); setPilotHata((h) => h ?? pilotHatasi(e)); }); api.edgeToplayicilar(plantId).then(setEdge).catch((e) => { setEdge(null); setPilotHata((h) => h ?? pilotHatasi(e)); }); };   // inceleme (yarış): başarı hatayı silmez; ilk hata kalır
  const tlAcik = tlGorur(rolum());   // R4: kirlenme / kullanılabilirlik TL karşılığı, tarife fiyatları ve YEK fiyatı izleyicide çizilmez (sunucu da düşer / 403)
  const yazabilir = rolum() !== "viewer";   // v2.641 (02A-B2/02C-B14): yalnız bilinen izleyici rolü pasif görür (örnek kipte/jetonsuz rol boş → açık); her çizimde okunur — oturum yenilemesi rolü değiştirirse kabuk yeniden çizer; sunucu 403 yine kapı
  const [segMesaj, setSegMesaj] = useState<string | null>(null);
  const [sinif, setSinif] = useState<{ santral_turu: string; veri_turu: string; /** YH-013: tür beyan edildi mi; eski sunucuda bilinmez = beyanlı sayılır */ beyan?: boolean } | null>(null);   // Faz 0 P0-01 (C1): santral türü / veri türü; null = henüz okunmadı
  // G1-A (UAT K-1, 21.11): segment / santral türü / veri türü seçimi YEREL tutulur; yazma yalnız «Kaydet» ile (seçim anında yazma
  // kayıttaki istemsiz segment değişikliğine yol açmıştı). Santral değişince seçimler düşer; yalnız değişen alan gönderilir.
  const [segSecim, setSegSecim] = useState<string | null>(null);
  const [sinifSecim, setSinifSecim] = useState<{ santral_turu?: string; veri_turu?: string }>({});
  const [segYolda, setSegYolda] = useState(false);   // QA İ-2: uçuşta çift tık yok
  useEffect(() => { setSegSecim(null); setSinifSecim({}); setSegMesaj(null); setSegYolda(false); }, [plantId]);
  const segYeni = segSecim !== null && segSecim !== (seg?.segment ?? "") ? segSecim : null;
  const sinifYeni: { santral_turu?: string; veri_turu?: string } = {};
  if (turGonderilsin(sinifSecim.santral_turu, sinif)) sinifYeni.santral_turu = sinifSecim.santral_turu;   // YH-013: beyansızda «operasyonel» seçimi de beyandır
  if (sinifSecim.veri_turu !== undefined && sinifSecim.veri_turu !== sinif?.veri_turu) sinifYeni.veri_turu = sinifSecim.veri_turu;
  const segDegisti = segYeni !== null || Object.keys(sinifYeni).length > 0;
  const segKaydet = () => {
    if (segYolda) return;
    setSegMesaj(null); setSegYolda(true);
    const hedef = plantId;   // QA İ-1: yanıt gelene dek santral değişirse eski santralın yanıtı yeni ekrana yazılmaz (plantRef kalıbı)
    const ayni = () => plantRef.current === hedef;
    // sıralı zincir (tek kapı yok): önce segment, sonra sınıf; biri düşerse başarılı olan durumda kalır, seçim yalnız o alan için düşer.
    // QA İ-3: segment Kaydet UEVÇB göndermez — UEVÇB'nin kendi Kaydet'i var; kutudaki kaydedilmemiş metin buradan sızmasın.
    let zincir: Promise<unknown> = Promise.resolve();
    if (segYeni) zincir = zincir.then(() => api.segmentAyarla(hedef, segYeni).then((r) => { if (!ayni()) return; setSeg({ segment: r.segment, dengesizlik_sahibi: r.dengesizlik_sahibi, bildirim: r.bildirim }); setSegSecim(null); }));
    if (Object.keys(sinifYeni).length) zincir = zincir.then(() => api.santralSinifiAyarla(hedef, sinifYeni).then((r) => { if (!ayni()) return; setSinif({ santral_turu: r.santral_turu, veri_turu: r.veri_turu, beyan: r.beyan_edildi !== false }); setSinifSecim({}); }));
    zincir.then(() => { if (ayni()) setSegMesaj("Kaydedildi"); }).catch((err) => { if (ayni()) setSegMesaj(`Kaydedilemedi: ${String((err as Error).message ?? err)}`); }).finally(() => { if (ayni()) setSegYolda(false); });
  };
  const pilotKapi = (kod: string, tamam: boolean, aciklama: string | null) => { setRefMesaj(null); api.pilotKapi(plantId, kod, { tamam, aciklama }).then(setPilot).catch((e) => setRefMesaj(`Kaydedilemedi: ${String((e as Error).message ?? e)}`)); };   // v2.641: hata artık görünür · Faz 1: beyan notu satır içi alandan gelir (tarayıcı istem penceresi kalktı)
  const [refSaatSonu, setRefSaatSonu] = useState(false);   // v2.640: portal dışa aktarımında damga saat SONU ise 1 saat geri alınır
  const pilotRef = (dosya: File | null) => { if (!dosya) return; setRefMesaj("kıyaslanıyor…"); api.pilotReferans(plantId, dosya, refSinirEtkin, refSaatSonu).then(() => { setRefMesaj(null); pilotYukle(); }).catch((e) => setRefMesaj(`Kıyaslanamadı: ${String((e as Error).message ?? e)}`)); };
  const edgeOlustur = () => { const ad = window.prompt("Saha veri toplayıcısı adı (ör. Kabin A)", "saha veri toplayıcısı"); if (ad === null) return; api.edgeToplayiciOlustur(plantId, ad || "saha veri toplayıcısı").then((r) => { setEdgeYeni(r); pilotYukle(); }).catch((e) => setRefMesaj(`Kaydedilemedi: ${String((e as Error).message ?? e)}`)); };
  const edgeIptal = (id: string) => { if (!window.confirm("Toplayıcı anahtarı iptal edilsin mi? Bu anahtarla gelen veri reddedilir; gelmiş veri kalır.")) return; api.edgeToplayiciIptal(plantId, id).then(() => { setEdgeYeni(null); pilotYukle(); }).catch((e) => setRefMesaj(`Kaydedilemedi: ${String((e as Error).message ?? e)}`)); };
  const [bk, setBk] = useState<BulutKimlikDurum | null>(null);   // v2.556 (K1): kayıtlı şifreli kimlik durumu (gizli yok)
  const [bkOnay, setBkOnay] = useState(false);
  const [bkDegistir, setBkDegistir] = useState(false);   // 10.11 inceleme II: kimlik kayıtlıyken kimlik alanları ve saklama onayı yalnız «Kimliği değiştir» ile açılır
  const [bkSantral, setBkSantral] = useState<string>("");
  const [bkSonuc, setBkSonuc] = useState<BulutKimlikSonuc | "bekliyor" | null>(null);
  const [bkOAuth, setBkOAuth] = useState<string | null>(null);   // v2.564: sahip onayı dönüş/başlatma mesajı (yalnız durum kodundan üretilir)
  const OAUTH_MESAJ: Record<string, string> = { tamam: "Sahip onayı alındı; belirteçler şifreli kaydedildi. Düzenli çekiş ayrı adımla açılır.", secim_bekliyor: "Sahip onayı alındı; hesapta birden çok santral var. Aşağıdan bu santrala karşılık geleni seçin.",
    durum_gecersiz: "Onay bağlantısı geçersiz, süresi dolmuş ya da daha önce kullanılmış; yeniden başlatın.", durum_yok: "Sağlayıcı dönüşünde durum değeri yok; yeniden başlatın.", sahip_reddetti: "Sağlayıcı sayfasında onay verilmedi.", saglayici_hatasi: "Sağlayıcı hata döndürdü; yeniden deneyin.",
    kod_yok: "Sağlayıcı yetkilendirme kodu göndermedi.", uygulama_yok: "Platform uygulaması bu kurulumda tanımlı değil.", belirtec_hatasi: "Yetkilendirme kodu belirteçle değiştirilemedi; yeniden başlatın.", kayit_hatasi: "Belirteçler alındı ancak kayıt tamamlanamadı; ayrıntı için son girişim satırına bakın.", hata: "Sahip onayı tamamlanamadı." };
  const bkOAuthBaslat = (sg: string) => { setBkOAuth("yönlendiriliyor…"); api.bulutOAuthBaslat(plantId, { saglayici: sg, bolge: bulutBolge, onaylar: { yalniz_okuma: !!vy?.beyan?.salt_okuma_onayi, sifreli_saklama: bkOnay } })
    .then((r) => { if (r.durum === "yonlendir" && r.yetki_url) { window.location.assign(r.yetki_url); } else { setBkOAuth(r.aciklama ?? r.durum); } })
    .catch((e) => setBkOAuth(`Başlatılamadı: ${String((e as Error).message ?? e)}`)); };
  const bkDurumSatiri = <>   {/* 10.11 inceleme: kayıt/sahip onayı sonucu tek öğe; kimlik kayıtlı ve kimlik giriş bloklarında aynı satır */}
    {bkSonuc && bkSonuc !== "bekliyor" && <span className={`ayar-durum ${bkSonuc.kaydedildi ? "ok" : "hata"}`}>{bkSonuc.kaydedildi ? `Kaydedildi: ${bkSonuc.dis_ad ?? bkSonuc.dis_kimlik} (hesap ${bkSonuc.etiket})` : (bkSonuc.aciklama ?? bkSonuc.durum)}</span>}
    {bkOAuth && bkOAuth !== "yönlendiriliyor…" && <span className={`ayar-durum ${bkOAuth === OAUTH_MESAJ.tamam || bkOAuth === OAUTH_MESAJ.secim_bekliyor ? "ok" : "hata"}`}>{bkOAuth}</span>}
  </>;
  const bkYukle = () => { api.bulutKimlik(plantId).then(setBk).catch(() => setBk(null)); api.veriYolu(plantId).then((v) => { if (v) setVy(v); }).catch(() => {}); };
  const bkKaydet = () => { setBkSonuc("bekliyor"); api.bulutKimlikKaydet(plantId, { saglayici: vyf.saglayici, kimlik: Object.fromEntries(Object.entries(bulutKimlik).filter(([, v]) => v)), bolge: bulutBolge,
      onaylar: { yalniz_okuma: !!vy?.beyan?.salt_okuma_onayi, sifreli_saklama: bkOnay }, dis_kimlik: bkSantral || null })
    .then((r) => { setBkSonuc(r); if (r.kaydedildi) { setBulutKimlik({}); setBkSantral(""); setBkOnay(false); setBkDegistir(r.durum !== "kaydedildi"); bkYukle(); } })
    .catch((e) => setBkSonuc({ durum: "hata", kaydedildi: false, aciklama: String((e as Error).message ?? e) })); };
  const [bkKiyasMesaj, setBkKiyasMesaj] = useState<{ sg: string; metin: string } | null>(null);   // v2.565: birim kıyası yükleme durumu · 10.11 inceleme: hangi sağlayıcıya ait olduğunu taşır
  const bkAyarla = (sg: string, g: { cekis_acik?: boolean; birim_dogrulandi?: boolean }) => { setBkKiyasMesaj(null); api.bulutKimlikAyarla(plantId, sg, g).then(bkYukle).catch((e) => setBkKiyasMesaj({ sg, metin: String((e as Error).message ?? e) })); };
  const bkSantralSec = (sg: string, disKimlik: string) => { api.bulutKimlikAyarla(plantId, sg, { dis_kimlik: disKimlik }).then(() => { setBkOAuth(null); bkYukle(); }).catch(() => {}); };   // v2.564: ertelenmiş seçim
  const bkKiyas = (sg: string, dosya: File | null) => { if (!dosya) return; setBkKiyasMesaj({ sg, metin: "kıyaslanıyor…" }); api.bulutBirimKiyas(plantId, sg, dosya).then((r) => { setBkKiyasMesaj(r.isaret_kaldirildi ? { sg, metin: "«Birim doğrulandı» işareti kaldırıldı: yeni kıyas belge yorumunu doğrulamadı. Saatler kaynak kıyasına yazılmıyor." } : null); bkYukle(); }).catch((e) => setBkKiyasMesaj({ sg, metin: `Kıyaslanamadı: ${String((e as Error).message ?? e)}` })); };
  const bkSil = (sg: string) => { if (!window.confirm("Kayıtlı kimlik silinsin mi? Düzenli çekiş durur; çekilmiş saatler kalır.")) return; api.bulutKimlikSil(plantId, sg).then(() => { setBkSonuc(null); setBkDegistir(false); bkYukle(); }).catch((e) => setBkKiyasMesaj({ sg, metin: `Silinemedi: ${String((e as Error).message ?? e)}` })); };
  const vyBulutSina = () => { setVyMesaj(null); setSinama("bekliyor"); api.veriYoluBulutSina(plantId, { saglayici: vyf.saglayici, kimlik: Object.fromEntries(Object.entries(bulutKimlik).filter(([, v]) => v)), bolge: bulutBolge })
    .then((r) => { setSinama(r); setBulutKimlik({}); api.veriYolu(plantId).then((v) => { if (v) setVy(v); }).catch(() => {}); })
    .catch((e) => setSinama({ durum: "baglanti_hatasi", zaman: new Date().toISOString(), aciklama: String((e as Error).message ?? e) })); };
  const [temizlikTl, setTemizlikTl] = useState<string>("");   // v2.545 (IH-090): bir temizliğin maliyeti — kirlenme kaybı tahminiyle karşılaştırılır
  const [sonTemizlik, setSonTemizlik] = useState<string>("");   // v2.546: son modül temizliği tarihi — temiz referans PR bu tarihten sonraki açık günlere bağlanır
  const [dosyaSiklik, setDosyaSiklik] = useState<string>("");   // v2.546: SCADA/sayaç dosyasını kaç günde bir yüklediğiniz — dosya tazelik eşiği iki katı
  const [noktaMesaj, setNoktaMesaj] = useState<string | null>(null);   // v2.554 (S4)
  const vyNoktaYukle = (dosya: File | null) => { if (!dosya) return; setNoktaMesaj("yükleniyor…"); api.veriYoluNoktaTablosu(plantId, dosya).then((r) => { setNoktaMesaj(`${sayiTr(r.n)} IOA yüklendi (${r.alanlar.join(", ")})`); api.veriYolu(plantId).then((v) => { if (v) setVy(v); }).catch(() => {}); }).catch((e) => setNoktaMesaj(`Yüklenemedi: ${String((e as Error).message ?? e)}`)); };
  const vySina = () => { setVyMesaj(null); setSinama("bekliyor"); api.veriYoluSina(plantId).then((r) => { setSinama(r); api.veriYolu(plantId).then((v) => { if (v) setVy(v); }).catch(() => {}); }).catch((e) => setSinama({ durum: "baglanti_hatasi", zaman: new Date().toISOString(), aciklama: String((e as Error).message ?? e) })); };   // 08.11 inceleme II: sonuç kalıcı yazıldığı için aşamalar hemen yenilenir
  const vyDoldur = (v: VeriYoluOzet | null) => { setVy(v); setVyf(hedefFormu(v)); };   // seçim kaldırılınca form da sıfırlanır
  const vybDoldur = (v: VeriYoluOzet | null) => { setVyb(baglantiFormu(v)); setSinama(null); };   // v2.549 (D3): zaman aşımı bağlantı başına
  const vyKaydet = (sil = false) => {
    setVyMesaj(null);
    api.veriYoluAyarla(plantId, sil ? { tur: null } : hedefGovdesi(vyf, vyb))
      .then((r) => { vyDoldur(r); vybDoldur(r); setVyMesaj(r.beyan ? `Kaydedildi: hedeflenen veri kaynağı ${r.hedef?.kisa ?? r.beyan.tur}.${r.beyan.tur === "modbus_sunspec" && r.beyan.baglanti ? " Ayarlar kaydedildi; bağlantı henüz sınanmadı — «Bağlantıyı sına» ile doğrulayın." : ""}` : "Kaydedildi: hedeflenen veri kaynağı seçimi kaldırıldı."); })
      .catch((e) => setVyMesaj(`Kaydedilemedi: ${String((e as Error).message ?? e)}`));
  };
  const [sens, setSens] = useState<Sensorler | null>(null); const [sf, setSf] = useState<SensorForm>(SENSOR_FORM_BOS); const [sensMesaj, setSensMesaj] = useState<string | null>(null);   // v2.542 (P8b-2, IH-092)
  const [luyIstisna, setLuyIstisna] = useState<boolean | null>(null);   // 31.10 (v2.510, Ç3): null = dokunulmadı (gönderilmez); LÜY m.5(1)(ç),(d),(e)
  // v2.517 (P2a): piyasa pozisyonu — EDM = gerçekleşen − pozisyon; program (satış programa eşit) | uretim (üretildiği kadar satış) | sabit MWh/saat
  const [pozKaynak, setPozKaynak] = useState<"program" | "uretim" | "sabit" | null>(null);
  const [pozSabit, setPozSabit] = useState<string>("");
  // D-9 (UAT 22.11, QA G1-A ertelenen): santral değişince önceki santralın ayar durumu DÜŞER — yeni yanıt gelene dek seçiciler kapalı, Kaydet'ler
  // AYAR_OKUNMADI der; eskiden önceki segment/UEVÇB/DSG değerleri görünür kalıyor ve DSG/YEK-G/depolama/GTŞ/UEVÇB Kaydet yeni santrala
  // önceki segmentle PUT atıyordu (kanıt: kanit/video/d9_qa/d9_once.json). Damga yenilemesinde (ds) sıfırlama yok — form boş yanıp sönmez.
  useEffect(() => { setSeg(null); setSinif(null); setUevcb(""); setDsgKodu(""); setToplayici(false); setYekG(false); setDep(null); setDf({ guc: "", kap: "", konf: "", uevcb: "", kabul: "", but: false });
    setKatilimci(""); setLdyeum(""); setGtsAdi(""); setLuyIstisna(null); setPozKaynak(null); setPozSabit(""); setDsgMesaj(null); setYekGMesaj(null); setDepMesaj(null); setUevcbMesaj(null); setUevcbArama(""); setUevcbAday(null); }, [plantId]);   // QA Ö-5: aday listesi de düşer
  const [eakMesaj, setEakMesaj] = useState<string | null>(null);
  // v2.640 (Santralim denetimi, Parti 1 — kritik): form SUNUCUDAKİ değerlerle açılır ve yalnız DOKUNULAN alanlar gönderilir.
  // Eskiden form boş açılıyor, «Ayarları kaydet» göndermediği alanları null ile siliyordu (20.11 canlı prova: yalnız temizlik
  // maliyeti girilince kayıtlı EAK kurulu güce düştü). Kaydet mesajı iç kodu değil müşteri etiketini, MW altını kW olarak yazar.
  const eakDokunulan = useRef<Set<string>>(new Set());
  const dokun = <T,>(ad: string, ayarla: (v: T) => void) => (v: T) => { eakDokunulan.current.add(ad); ayarla(v); };
  const eakSayi = (x: number | null | undefined) => (x == null ? "" : String(x).replace(".", ","));
  const eakYukle = () => api.eak(plantId).then((d) => { if (!d || plantRef.current !== plantId) return; if (eakDokunulan.current.size > 0) return;   // inceleme: damga değişimi kaydedilmemiş girdiyi ezmesin
    setEakKw(d.eak_kw != null ? String(d.eak_kw) : ""); setGecKw(d.eak_gecici ? String(d.eak_gecici.kw) : ""); setGecBitis(d.eak_gecici?.bitis ?? "");
    setDengelemeBirimi(!!d.dengeleme_birimi); setArizaAy(d.ariza_sayisi_ay ? String(d.ariza_sayisi_ay) : ""); setTeminatKat(eakSayi(d.teminat_risk_katsayisi));
    setKullSoz(d.kullanilabilirlik_sozlesme != null ? eakSayi(Math.round(d.kullanilabilirlik_sozlesme * 1000) / 10) : ""); setButceMwh(d.butce_kwh_yil != null ? eakSayi(d.butce_kwh_yil / 1000) : ""); setPrRef(d.pr_referans != null ? eakSayi(Math.round(d.pr_referans * 1000) / 10) : "");
    setTemizlikTl(eakSayi(d.temizlik_maliyeti_tl)); setSonTemizlik(d.son_temizlik_tarihi ?? ""); setDosyaSiklik(d.dosya_yukleme_sikligi_gun != null ? String(d.dosya_yukleme_sikligi_gun) : "");
    setLuyIstisna(d.luy_istisna ? true : null); setPozKaynak(d.pozisyon?.kaynak ?? null); setPozSabit(eakSayi(d.pozisyon?.sabit_mwh)); }).catch(() => {});
  useEffect(() => { eakYukle(); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps
  const eakKaydet = () => {
    setEakMesaj(null);
    const d = eakDokunulan.current; const g: Parameters<typeof api.eakAyarla>[1] = {};
    const ondalik = (s: string) => Number(s.replace(",", ".")); const binlik = (s: string) => Number(s.replace(/\./g, "").replace(",", "."));
    if (d.has("eak_kw")) g.eak_kw = eakKw ? Number(eakKw) : null;
    if (d.has("gecici")) { g.gecici_kw = gecKw ? Number(gecKw) : null; g.gecici_bitis = gecBitis || null; }
    if (d.has("dengeleme_birimi")) g.dengeleme_birimi = dengelemeBirimi;
    if (d.has("ariza")) g.ariza_sayisi_ay = arizaAy !== "" ? Number(arizaAy) : null;
    if (d.has("teminat")) g.teminat_risk_katsayisi = teminatKat !== "" ? ondalik(teminatKat) : null;
    if (d.has("kullSoz")) g.kullanilabilirlik_sozlesme = kullSoz !== "" ? (() => { const v = ondalik(kullSoz); return v > 1 ? v / 100 : v; })() : null;
    if (d.has("butce")) g.butce_kwh_yil = butceMwh !== "" ? binlik(butceMwh) * 1000 : null;
    if (d.has("prRef")) g.pr_referans = prRef !== "" ? (() => { const v = ondalik(prRef); return v > 1 ? v / 100 : v; })() : null;
    if (d.has("temizlik")) g.temizlik_maliyeti_tl = temizlikTl !== "" ? binlik(temizlikTl) : null;
    if (d.has("luy")) g.luy_istisna = !!luyIstisna;
    if (d.has("sonTemizlik")) g.son_temizlik_tarihi = sonTemizlik || null;
    if (d.has("dosyaSiklik")) g.dosya_yukleme_sikligi_gun = dosyaSiklik !== "" ? Number(dosyaSiklik) : null;
    if (d.has("pozisyon")) { g.pozisyon_kaynagi = pozKaynak ?? "program"; g.pozisyon_sabit_mwh = pozKaynak === "sabit" && pozSabit ? ondalik(pozSabit) : null; }
    if (Object.keys(g).length === 0) { setEakMesaj("Değişiklik yok."); return; }
    api.eakAyarla(plantId, g)
      .then((r) => { eakDokunulan.current.clear(); eakYukle(); setEakMesaj(`Kaydedildi. Bugün verilebilecek en yüksek güç ${eakGucMetni(r.eak_bugun.eak_mw)} (${eakKaynakEtiketi(r.eak_bugun.kaynak)})${r.ariza_sayisi_ay != null ? `; bu ay arıza kaydı ${sayiTr(r.ariza_sayisi_ay)}` : ""}`); })
      .catch((e) => setEakMesaj(String((e as Error).message ?? e)));
  };
  // v2.281: kullanılabilirlik (otomatik tespit) + tarife/gelir yapılandırması
  const [ku, setKu] = useState<Kullanilabilirlik | null>(null);
  useEffect(() => { api.kullanilabilirlik(plantId).then((v) => { if (plantRef.current === plantId) setKu(v); }).catch(() => {}); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setSens(null); api.sensorler(plantId).then((v) => { if (plantRef.current === plantId) setSens(v); }).catch(() => {}); }, [plantId, ds]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!santralGorunur) return; api.golgeSaatlik(plantId, golgeSinirEtkin).then((v) => { if (plantRef.current === plantId) setGolge(v); }).catch(() => { if (plantRef.current === plantId) setGolge(null); }); }, [plantId, santralGorunur, golgeSinirEtkin]);   // v2.641 (02A-B10): sınır seçilince yeniden çekilir; eski veri yüklenirken kalır
  useEffect(() => { if (!santralGorunur) return; setPilot(null); setEdge(null); setEdgeYeni(null); setRefMesaj(null); setPilotHata(null); api.pilot(plantId).then((v) => { if (plantRef.current === plantId) setPilot(v); }).catch((e) => { if (plantRef.current === plantId) { setPilot(null); setPilotHata(pilotHatasi(e)); } }); api.edgeToplayicilar(plantId).then((v) => { if (plantRef.current === plantId) setEdge(v); }).catch((e) => { if (plantRef.current === plantId) { setEdge(null); setPilotHata((h) => h ?? pilotHatasi(e)); } }); setBk(null); setBkSonuc(null); setBkOnay(false); setBkDegistir(false); api.bulutKimlik(plantId).then((v) => { if (plantRef.current === plantId) setBk(v); }).catch(() => { if (plantRef.current === plantId) setBk(null); }); setGolge(undefined); setGolgeSinir(null); setAdaylar(undefined); api.olayAdaylari(plantId).then((v) => { if (plantRef.current === plantId) setAdaylar(v); }).catch(() => { if (plantRef.current === plantId) setAdaylar(null); }); }, [plantId, santralGorunur]);   // v2.550/v2.555
  useEffect(() => {   // v2.564: sağlayıcıdan dönüş «?bulut_oauth=<sağlayıcı>:<durum>» — yalnız kod okunur, adres çubuğundan silinir
    const q = new URLSearchParams(window.location.search).get("bulut_oauth"); if (!q) return;
    const durum = (q.split(":")[1] ?? "hata").replace(/[^a-z_]/g, ""); setBkOAuth(OAUTH_MESAJ[durum] ?? OAUTH_MESAJ.hata);
    history.replaceState(history.state, "", window.location.pathname + window.location.hash);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { if (!altGorunur) return; setKir(undefined); api.kirlenme(plantId).then((v) => { if (plantRef.current === plantId) setKir(v); }).catch(() => { if (plantRef.current === plantId) setKir(null); }); }, [plantId, ds, altGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [vyDurum, setVyDurum] = useState<"bekliyor" | "tamam" | "hata">("bekliyor");   // G1-C (UAT B5-2): yüklenirken «alınamadı» yazılmaz
  useEffect(() => { if (!santralGorunur) return; setVy(null); setVyDurum("bekliyor"); api.veriYolu(plantId).then((v) => { if (plantRef.current !== plantId) return; vyDoldur(v); vybDoldur(v); setVyDurum(v ? "tamam" : "hata"); }).catch(() => { if (plantRef.current === plantId) setVyDurum("hata"); }); }, [plantId, ds, santralGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  const sensKaydet = (liste: Sensor[]) => {   // v2.542 (P8b-2): envanter bütünüyle gönderilir; vade sunucuda türetilir
    setSensMesaj(null);
    api.sensorlerAyarla(plantId, liste.map((s) => ({ tur: s.tur, olcum: s.olcum, marka_model: s.marka_model ?? null, seri_no: s.seri_no ?? null, sinif: s.sinif ?? null,
      kalibrasyon_tarihi: s.kalibrasyon_tarihi ?? null, kalibrasyon_periyodu_ay: s.kalibrasyon_periyodu_ay ?? 24, not: s.not ?? null })))
      .then((r) => { setSens(r); setSf(SENSOR_FORM_BOS); setSensMesaj(`Kaydedildi: ${sayiTr(r.sensorler.length)} sensör; ışınım kaynağı: ${r.isinim.etiket}.`); })
      .catch((e) => setSensMesaj(String((e as Error).message ?? e)));
  };
  // 08.12 M2 (Adaptif Meteoroloji): hava verisi kaynak seçimi + kalibrasyonu çalıştırma (editor/admin; açık onay; sunucu planı doğrular)
  const [mkay, setMkay] = useState<MeteoKaynaklar | null | undefined>(undefined);
  const [kalOz, setKalOz] = useState<KalibrasyonOzeti | null | undefined>(undefined);
  // 17.12 (§51/§52) pilot alım sertleştirme: santral bilgisi tamlığı + devreye alma rampası (yalnız rapor); onay ALAN BAZINDA ve DEĞERE BAĞLI
  const [pilotHaz, setPilotHaz] = useState<PilotHazirlik | null | undefined>(undefined);
  const [pilotOnayDurum, setPilotOnayDurum] = useState<string | null>(null);
  const [pilotGirdi, setPilotGirdi] = useState<Record<string, string>>({});   // alan → kullanıcı girdisi (panel_tipi, izleyici, devreye_alma_tarihi)
  useEffect(() => { setPilotHaz(undefined); setPilotOnayDurum(null); setPilotGirdi({}); api.pilotHazirlik(plantId).then((v) => { if (plantRef.current === plantId) setPilotHaz(v); }).catch(() => { if (plantRef.current === plantId) setPilotHaz(null); }); }, [plantId]);
  const pilotOnayla = (alan: string, deger?: string) => {
    setPilotOnayDurum("kaydediliyor…");
    const govde: { alanlar: string[]; onay: true; degerler?: Record<string, string> } = { alanlar: [alan], onay: true };
    if (deger) govde.degerler = { [alan]: deger };
    api.pilotHazirlikOnay(plantId, govde).then(() => api.pilotHazirlik(plantId)).then((v) => { if (plantRef.current !== plantId) return; setPilotHaz(v); setPilotOnayDurum(`${PILOT_ALAN_ETIKET[alan] ?? alan}: onay kaydedildi`); })
      .catch((e: unknown) => { if (plantRef.current === plantId) setPilotOnayDurum(`onay kaydedilemedi: ${e instanceof Error ? e.message : String(e)}`); });
  };  const [pencereDurumu, setPencereDurumu] = useState<PencereDurumu | null | undefined>(undefined);   // 13.12 K-3: kayıt olmasa da döner
  const [plan, setPlan] = useState<MeteoPlan>(PLAN_OTOMATIK);
  const [donem, setDonem] = useState<"otomatik" | "operasyonel" | "tarihsel">("otomatik");
  const [onayAdimi, setOnayAdimi] = useState(false);
  const [kalKosuyor, setKalKosuyor] = useState(false);
  const [kalSonuc, setKalSonuc] = useState<KalibrasyonCalistirSonuc | null>(null);
  const [kalHata, setKalHata] = useState<string | null>(null);
  useEffect(() => { if (!altGorunur) return; api.meteoKaynaklar().then(setMkay).catch(() => setMkay(null)); }, [altGorunur]);
  useEffect(() => { if (!altGorunur) return; setKalOz(undefined); api.kalibrasyonOzeti(plantId).then((v) => { if (plantRef.current === plantId) setKalOz(v); }).catch(() => { if (plantRef.current === plantId) setKalOz(null); }); }, [plantId, ds, altGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!altGorunur) return; setPencereDurumu(undefined); api.kalibrasyonPencere(plantId).then((v) => { if (plantRef.current === plantId) setPencereDurumu(v); }).catch(() => { if (plantRef.current === plantId) setPencereDurumu(null); }); }, [plantId, altGorunur]);   // 13.12 K-3
  // M6 (16.12): kayıtlı tercih varsa ekran onunla açılır (yoksa otomatik); kaydetme ayrı ve açık onaylı
  const [tercih, setTercih] = useState<MeteoTercih | null | undefined>(undefined);
  const [tercihDurum, setTercihDurum] = useState<string | null>(null);
  useEffect(() => { setPlan(PLAN_OTOMATIK); setDonem("otomatik"); setOnayAdimi(false); setKalSonuc(null); setKalHata(null); setTercih(undefined); setTercihDurum(null);
    api.meteoTercih(plantId).then((t) => { if (plantRef.current !== plantId) return; setTercih(t); if (t?.plan) setPlan(t.plan); if (t?.pencere) setDonem(t.pencere); }).catch(() => { if (plantRef.current === plantId) setTercih(null); }); }, [plantId]);
  const tercihPlani: MeteoPlan = tercih?.plan ?? PLAN_OTOMATIK;
  const tercihEsit = planEsitMi(plan, tercihPlani) && donem === (tercih?.pencere ?? "otomatik");
  const tercihKaydet = (otomatik = false) => {
    const govde = otomatik ? { plan: null, pencere: "otomatik" as const, onay: true as const } : { plan: planOtomatikMi(plan) ? null : plan, pencere: donem, onay: true as const };
    setTercihDurum("kaydediliyor…");
    api.meteoTercihKaydet(plantId, govde).then((t) => { setTercih(t); if (otomatik) { setPlan(PLAN_OTOMATIK); setDonem("otomatik"); } setTercihDurum(t.plan || t.pencere !== "otomatik" ? "tercih kaydedildi — aylık otomatik kalibrasyon bu seçimi kullanır" : "otomatik seçime dönüldü ve kaydedildi"); })
      .catch((e) => setTercihDurum(`kaydedilemedi: ${String((e as Error).message ?? e)}`));
  };
  const planHatalari = mkay ? planDogrula(plan, mkay.kaynaklar) : [];
  const kalCalistir = () => {
    if (!mkay || planHatalari.length) return;
    setKalKosuyor(true); setKalHata(null); setKalSonuc(null);
    api.kalibrasyonCalistir(plantId, { meteo_plan: planOtomatikMi(plan) ? null : plan, pencere: donem, hibrit: false, onay: true })
      .then((r) => { setKalSonuc(r); setOnayAdimi(false); if (r.durum === "ok") api.kalibrasyonOzeti(plantId).then(setKalOz).catch(() => undefined); })
      .catch((e) => setKalHata(String((e as Error).message ?? e)))
      .finally(() => setKalKosuyor(false));
  };
  // 09.12 M3: RAPOR-ONLY kaynak karşılaştırması — otomatik plan + en çok 3 elle plan; açık onay; arka plan işi + ilerleme + iptal; kayıt yazmaz
  const [dPlanlar, setDPlanlar] = useState<MeteoPlan[]>([{ ghi: "otomatik", temp: "era5", wind: "era5" }]);
  const [dOnay, setDOnay] = useState(false);
  const [dId, setDId] = useState<string | null>(null);
  const [dDurum, setDDurum] = useState<DeneyDurum | null>(null);
  const [dHata, setDHata] = useState<string | null>(null);
  useEffect(() => { setDId(null); setDDurum(null); setDHata(null); setDOnay(false); }, [plantId]);
  useEffect(() => {   // ilerleme: 2 sn'de bir durum; bitince durur (bileşen sökülürse de)
    if (!dId) return;
    let canli = true;
    const oku = () => api.deneyDurum(plantId, dId).then((d) => { if (!canli) return; setDDurum(d); if (d.durum === "calisiyor") z = window.setTimeout(oku, 2000); }).catch((e) => { if (canli) setDHata(String((e as Error).message ?? e)); });
    let z = window.setTimeout(oku, 500);
    return () => { canli = false; window.clearTimeout(z); };
  }, [dId, plantId]);
  const dPlanHatalari = mkay ? dPlanlar.flatMap((p, i) => planDogrula(p, mkay.kaynaklar).map((h) => `Plan ${i + 2}: ${h}`)) : [];
  const dBaslat = () => {
    if (!mkay || dPlanHatalari.length) return;
    setDHata(null); setDDurum(null);
    api.deneyBaslat(plantId, { planlar: [PLAN_OTOMATIK, ...dPlanlar], pencere: donem, onay: true })
      .then((r) => { setDId(r.deney_id); setDOnay(false); })
      .catch((e) => setDHata(String((e as Error).message ?? e)));
  };
  const dIptal = () => { if (dId) api.deneyIptal(plantId, dId).catch((e) => setDHata(String((e as Error).message ?? e))); };
  // 09.12 M4: kanıt tabanı — açık onay + rıza kutusu; bölgesel öneri (eşik sağlanmazsa sabit «Kanıt yetersiz» cümlesi)
  const [kRiza, setKRiza] = useState(false);
  const [kOnay, setKOnay] = useState(false);
  const [kSonuc, setKSonuc] = useState<KanitSonucu | null>(null);
  const [kHata, setKHata] = useState<string | null>(null);
  const [oneri, setOneri] = useState<MeteoOneri | null | undefined>(undefined);
  // 10.12 M5: literatür danışma katmanı — salt-okunur; santral/sayfa değişiminde bekleyen seçime DOKUNMAZ (yalnız etiket + açık düğme)
  const [lit, setLit] = useState<MeteoLiteratur | null | undefined>(undefined);
  useEffect(() => { if (!altGorunur) return; setLit(undefined); api.meteoLiteratur(plantId).then((v) => { if (plantRef.current === plantId) setLit(v); }).catch(() => { if (plantRef.current === plantId) setLit(null); }); }, [plantId, altGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (!altGorunur) return; setOneri(undefined); api.meteoOneri(plantId).then((v) => { if (plantRef.current === plantId) setOneri(v); }).catch(() => { if (plantRef.current === plantId) setOneri(null); }); }, [plantId, ds, altGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setKSonuc(null); setKHata(null); setKOnay(false); }, [dId]);
  const kanitGonder = () => {
    if (!dId) return;
    setKHata(null);
    api.kanitEkle(plantId, dId, { onay: true, anonim_paylasim: kRiza }).then((r) => { setKSonuc(r); setKOnay(false); api.meteoOneri(plantId).then(setOneri).catch(() => undefined); })
      .catch((e) => setKHata(String((e as Error).message ?? e)));
  };
  const [tarife, setTarife] = useState<Tarife>({ tip: "sabit" });
  const [tarifeMesaj, setTarifeMesaj] = useState<string | null>(null);
  // v2.312: sayı alanları METİN olarak yaşar. Doğrudan Number(e.target.value) yazmak
  // iki kusur üretiyordu: (a) Türkçe yazım "1250,5" → NaN, `?? ""` NaN'ı yakalamadığı
  // için kutuda "NaN" görünüyordu; (b) alan silinince Number("")=0 → kutu 0'a atlıyor
  // ve Kaydet'e basılırsa 0 TL/MWh KAYDEDİLİYORDU.
  const [tarifeMetin, setTarifeMetin] = useState<Record<string, string>>({});
  const [tarifeVar, setTarifeVar] = useState<boolean | null>(null);   // R4: izleyici satırı «tanımlı değil» ile «tür: …» ayrımını buradan yazar
  useEffect(() => { if (!ayarGorunur) return; api.tarife(plantId).then((t) => { if (plantRef.current !== plantId) return; setTarifeVar(t != null); if (t) { setTarife(t); setTarifeMetin({}); } }).catch(() => {}); }, [plantId, ds, ayarGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  /** "1250,5" ve "1.250,5" Türkçe yazımlarını okur; boş/bozuk girdi undefined döner (0 uydurmaz). */
  const sayiOku = (s: string): number | undefined => {
    const t = s.trim().replace(/\s/g, "");
    if (t === "") return undefined;
    const n = Number(t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : t);
    return Number.isFinite(n) ? n : undefined;
  };
  const sayiYaz = (x: number | null | undefined) => (x == null ? "" : String(x).replace(".", ","));
  type TarifeSayiAlani = "tl_mwh" | "prim_oran" | "sabit_ek_tl_mwh" | "usd_cent_kwh"
    | "kur_tl_usd" | "gunduz_tl_mwh" | "puant_tl_mwh" | "gece_tl_mwh" | "yerli_katki_usd_cent";
  // v2.520 (P5a): YEKDEM rejimi ve bugünün fiyatı uçtan (işletmeye giriş tarihinden türetilir; seçim onu ezer) — form alanları rejime göre
  const [yk, setYk] = useState<Yekdem | null>(null);
  useEffect(() => { if (tlAcik && tarife.tip === "yekdem") api.yekdem(plantId, 14).then((v) => { if (plantRef.current === plantId) setYk(v); }); else setYk(null); }, [plantId, ds, tarife.tip, tlAcik]);   // R4: YEK fiyatı ucu izleyiciye 403 — istek atılmaz   // eslint-disable-line react-hooks/exhaustive-deps
  const rejimEtkin: "cetvel1" | "7189" | null = tarife.rejim === "cetvel1" || tarife.rejim === "7189" ? tarife.rejim : (yk?.rejim.rejim ?? null);
  const tarifeSayi = (alan: TarifeSayiAlani) => ({
    value: tarifeMetin[alan] ?? sayiYaz(tarife[alan]),
    onChange: (e: { target: { value: string } }) => {
      setTarifeMetin({ ...tarifeMetin, [alan]: e.target.value });
      setTarife({ ...tarife, [alan]: sayiOku(e.target.value) });
      setTarifeMesaj(null);
    },
  });
  const tarifeKaydet = () => {
    setTarifeMesaj(null);
    // Zorunlu alan bozuk/boşken isteği ağa hiç çıkarma — evin "yol gösteren hata" kuralı.
    const eksik = tarife.tip === "sabit" && tarife.tl_mwh == null
      ? "Fiyat (TL/MWh) boş ya da okunamadı; ör. 2650 veya 2650,5 yazın."
      : tarife.tip === "cok_zamanli"
        && (tarife.gunduz_tl_mwh == null || tarife.puant_tl_mwh == null || tarife.gece_tl_mwh == null)
        ? "Çok zamanlı tarifede gündüz, puant ve gece fiyatlarının üçü de gerekir."
        : null;
    if (eksik) { setTarifeMesaj(eksik); return; }
    api.tarifeAyarla(plantId, tarife).then((r) => { setTarifeMetin({});
        setTarifeMesaj(r.tarife ? "Kaydedildi. Fatura şablonu ve yıllık gelir bunu kullanır." : "Kaldırıldı."); })
      .catch((e) => setTarifeMesaj(String((e as Error).message ?? e)));
  };
  const [ak, setAk] = useState<AlarmKurallari | null>(null);   // v2.265: ek alarm kuralları (opt-in)
  useEffect(() => { if (!ayarGorunur) return; api.alarmKurallari(plantId).then((v) => { if (plantRef.current === plantId) setAk(v); }).catch(() => {}); }, [plantId, ds, ayarGorunur]);   // eslint-disable-line react-hooks/exhaustive-deps
  // v2.641 (02C-B4): kural kutusu artık taslağı değiştirir; tek «Kaydet» kuralları, eşikleri ve alıcıları birlikte yazar (eskiden anında PUT eşik taslağını siliyordu)
  const [akSecili, setAkSecili] = useState<string[]>([]);
  const akDokunuldu = useRef(false);   // inceleme: taslak varken damga değişimi (yeni koşu/ölçüm) ak'ı yeniden yükleyip taslağı ezmesin
  const akDegistir = (kural: string, acik: boolean) => { akDokunuldu.current = true; setAkSecili((s) => (acik ? Array.from(new Set([...s, kural])) : s.filter((x) => x !== kural))); };
  // v2.519 (P7a): yeni kuralların eşikleri ve santral bazlı alıcılar — tek Kaydet; alıcılar yalnız burada gönderilir
  const [akEsik, setAkEsik] = useState<Record<string, string>>({});
  const [akAlici, setAkAlici] = useState("");
  const [akMesaj, setAkMesaj] = useState<string | null>(null);
  const [ayrinti, setAyrinti] = useState<string | null>(null);   // 01.11 dil turu: açık ayar ayrıntısı (satır kimliği)
  const vadeGecti = !!sens?.sensorler.some((x) => x.durum === "gecti");   // v2.608 (F5-E): sensör kartı katlaması bu sinyalle açık başlar
  useEffect(() => {
    if (!ak) return;
    if (akDokunuldu.current) return;   // kaydedilmemiş taslak korunur; Kaydet başarısında bayrak düşer ve sunucu değeri yüklenir
    setAkEsik(Object.fromEntries(ESIK_ALANLARI.map((a) => { const v = ak.esik[a.k]; return [a.k, v == null ? "" : String(a.yuzde ? Math.round(v * 1000) / 10 : v).replace(".", ",")]; })));
    setAkAlici((ak.alicilar ?? []).join(", ")); setAkSecili(ak.secili);
  }, [ak]);
  const akKaydet = () => {
    if (!ak) return;
    const esik = { ...ak.esik };
    for (const a of ESIK_ALANLARI) {   // v2.641 (02C-B2): okunamayan eşik sessizce atlanmaz
      const ham = (akEsik[a.k] ?? "").trim(); if (ham === "") continue;
      const v = sayiOkuTr(ham); if (v === null) { setAkMesaj(`Geçersiz eşik: «${a.etiket}» sayı olmalı (${a.aralik}).`); return; }
      esik[a.k] = a.yuzde ? v / 100 : v;
    }
    const alicilar = akAlici.split(/[,;\s]+/).map((x) => x.trim()).filter(Boolean);
    setAkMesaj(null);
    api.alarmKurallariAyarla(plantId, akSecili, esik, alicilar).then((r) => { akDokunuldu.current = false; setAk(r); setAkMesaj("Kaydedildi."); })
      .catch((e) => setAkMesaj(String((e as Error).message ?? e)));
  };
  const akKirli = !!ak && (akSecili.length !== ak.secili.length || akSecili.some((k) => !ak.secili.includes(k)));
  const akDeneme = () => { setAkMesaj(null); api.alarmDeneme(plantId).then((r) => setAkMesaj(r.gonderildi.length ? `Deneme gönderildi: ${r.gonderildi.join(", ")}${r.basarisiz.length ? ` · gönderilemedi: ${r.basarisiz.join(", ")}` : ""}` : `Deneme gönderilemedi: ${r.basarisiz.join(", ")}`)).catch((e) => setAkMesaj(`Deneme gönderilemedi: ${String((e as Error).message ?? e)}`)); };   // v2.641 (02C-B6)
  const t0 = useT0();   // E10 (K2 Teal): dakikalık/görünürlükte yenilenen çıpa (eskiden useMemo(..., []) ile bir kez)
  const nowVal = useMemo(
    () => (seri ? simdiDegeri(seri.saatlik, t0) : null), [seri, t0]);
  // v2.318 (K7): SCADA taze ise kadran GERÇEK ölçümü gösterir — o zaman yay amber
  // (gerçekleşen mürekkebi HAK EDİLİR); yoksa P50 tahmini, yay mavi. DERS: bu memo
  // ilk denemede `if (!o) return` guard'ının ALTINA kondu → kanca sırası bozuldu
  // (Rendered more hooks) — kancalar erken dönüşten önce yaşar.
  const nowGercek = useMemo(
    () => (seri ? simdiGercekSon(seri.saatlik, t0) : null), [seri, t0]);   // G4-C1 (QA İ-1): t0 süren saat → son tamamlanmış saat
  const veriTuru = seri?.gercek_veri_turu ?? sinif?.veri_turu ?? null;   // G4-C1 (QA Ö-1): önce seriyle gelen tür
  // UI03: saatlik grafik artık seçilen TAKVİM GÜNÜNÜ çizer (Bugün / Yarın; santral saat dilimi) — eskiden t0 − 6 sa … t0 + 24 sa kayan pencereydi
  const tzSantral = o?.tz ?? null;
  const dilim = useMemo(
    () => (seri && tzSantral ? { saatlik: gunPenceresi(seri.saatlik, tzSantral, t0, gunSecim) } : null), [seri, tzSantral, t0, gunSecim]);
  const bugunOlculen = useMemo(
    () => (seri && tzSantral ? gunGerceklesenKwh(gunPenceresi(seri.saatlik, tzSantral, t0, "bugun")) : null), [seri, tzSantral, t0]);
  // UI03 veri tutarlılığı: AC sınırı tek kaynaktan (tahmin yanıtı, yoksa özet); saat × ay hücreleri, tipik gün satırı, aylık enerji ve saatlik seri buna göre denetlenir
  const acKw = seri?.ac_tavani_kw ?? o?.ac_tavani_kw ?? null;
  const profil = useMemo(() => profilDenetle(sam, acKw), [sam, acKw]);
  const seriAsim = useMemo(() => (seri ? seriDenetle(seri.saatlik, acKw) : null), [seri, acKw]);
  const defter = useMemo(() => veriDefteri(vy?.etkin), [vy]);
  // 24.10 açık tema geçiş turu: grafik girdileri dilim/seri/özet değişmeden aynı referans — bu sayfanın 12 bağımsız
  // isteğinin her yanıtı (PR, sağlık, alarm, tarife…) render'ı tetikler; eski inline map'ler her seferinde yeni dizi
  // üretip ECharts option'ını boşuna yeniden kuruyordu.
  const grafikTahmin = useMemo<ForecastPoint[]>(
    () => (dilim ? dilim.saatlik.map((x) => ({ ts: x.ts, p10: x.p10_kw, p50: x.p50_kw, p90: x.p90_kw, p25: x.p25_kw, p75: x.p75_kw })) : []),
    [dilim]);
  const grafikGercek = useMemo<ActualPoint[]>(
    () => (dilim ? dilim.saatlik.filter((x) => x.gercek_kw !== null).map((x) => ({ ts: x.ts, kw: x.gercek_kw as number })) : []),
    [dilim]);
  const grafikSantral = useMemo<Plant | null>(
    () => (seri && o ? { acCapacityKw: seri.ac_tavani_kw ?? o.ac_tavani_kw, lat: o.lat, lon: o.lon, timezone: o.tz } : null),
    [seri, o]);
  // v2.200: gun-ici P50 profilleri — gunAnahtari(t0+i gun) ile gruplanir
  const gunProfilleri = useMemo(() => {
    if (!seri || !o) return null;
    const grup = new Map<string, number[]>();
    for (const x of seri.saatlik) {
      const k = gunAnahtari(new Date(x.ts).getTime(), o.tz);
      if (!grup.has(k)) grup.set(k, []);
      grup.get(k)!.push(x.p50_kw ?? 0);
    }
    const gunler = o.gunler.map((_, i) =>
      grup.get(gunAnahtari(t0 + i * 86_400_000, o.tz)) ?? []);
    const tepe = Math.max(1, ...gunler.flat());
    return { gunler, tepe };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seri, o, t0]);

  const gyOption = useMemo(() => {
    const soluk = oku("--soluk"), veri = oku("--font");
    const izgara = oku("--izgara");
    const renk: Record<string, string> = {  // v2.196: sabit hex -> D tokenlari
      yaz: oku("--ch-gy-yaz") || oku("--marka"),
      ekinoks: oku("--ch-gy-eki") || "#6B7570",
      kis: oku("--ch-gy-kis") || "#8A8478" };
    const ad: Record<string, string> = {
      yaz: "Yaz gündönümü", ekinoks: "Ekinoks", kis: "Kış gündönümü" };
    // v2.201: D cizim dili — yay karakterleri ayrisir (yaz duz, ekinoks
    // kesikli, kis noktali); ayni saati mevsimler arasinda izleyen soluk
    // dikmeler; tepe noktasina mevsim etiketi (veriden: en yuksek el.)
    const cizgiTip: Record<string, "solid" | "dashed" | "dotted"> = {
      yaz: "solid", ekinoks: "dashed", kis: "dotted" };
    const egriler = gy?.egriler ?? [];
    const saatDikmeleri: object[] = [];
    const saatler = [...new Set(egriler.flatMap((e) => e.saat.map((p) => p[2])))];
    for (const h of saatler) {
      const pts = egriler
        .map((e) => e.saat.find((p) => p[2] === h))
        .filter((p): p is [number, number, number] => !!p)
        .map((p) => [p[0], p[1]]);
      if (pts.length >= 2)
        saatDikmeleri.push({ type: "line" as const, silent: true, symbol: "none",
          z: 1, tooltip: { show: false },
          lineStyle: { color: izgara, width: 1, type: [2, 3] }, data: pts });
    }
    const tepeEtiketleri = egriler.map((e) => {
      const apex = e.nokta.reduce((a, b) => (b[1] > a[1] ? b : a), e.nokta[0]);
      return { type: "scatter" as const, silent: true, symbolSize: 0.1, z: 5,
        tooltip: { show: false }, itemStyle: { color: "transparent" },
        label: { show: true, position: "bottom" as const, distance: 10,
          color: renk[e.ad], fontFamily: veri, fontSize: 12.5,
          formatter: `${(ad[e.ad] ?? e.ad).toLowerCase()} ${Math.round(apex[1])}°` },
        data: [apex] };
    });
    const seriler = [
      ...saatDikmeleri,
      ...egriler.flatMap((e) => [
        { name: ad[e.ad] ?? e.ad, type: "line" as const, symbol: "none",
          smooth: true, z: 3,
          lineStyle: { color: renk[e.ad], width: e.ad === "yaz" ? 2.2 : 2,
            type: cizgiTip[e.ad] ?? "solid" },
          itemStyle: { color: renk[e.ad] }, data: e.nokta },
        { name: ad[e.ad] ?? e.ad, type: "scatter" as const,
          symbolSize: e.ad === "yaz" ? 5 : 4, z: 4,
          itemStyle: { color: e.ad === "yaz" ? oku("--chart-p50-future") : renk[e.ad] },   /* G3-B: amber yalnız gerçekleşen — güneş yolu «yaz» noktası tahmin mavisi */
          tooltip: { show: true },
          label: { show: e.ad === "yaz", position: "top" as const,
            color: soluk, fontSize: 12, fontFamily: veri,
            formatter: (pr: { value: [number, number, number] }) =>
              `${pr.value[2]}:00` },
          data: e.saat },
      ]),
      ...tepeEtiketleri,
    ];
    return {
      grid: { left: 60, right: 16, top: 26, bottom: 46 }, animation: false,
      tooltip: { ...raporIpucu(oku),   // Solargis PDF standardı (26.12.2026): ipucu ve eksenler ortak rapor kurucusundan
        formatter: (p0: unknown) => {
          const p1 = p0 as { seriesName: string; value: number[] };
          const saat = p1.value.length > 2 ? ` ${p1.value[2]}:00` : "";
          return `${p1.seriesName}${saat}<br/>azimut ${Math.round(p1.value[0])}°, yükseklik ${Math.round(p1.value[1])}°`;
        } },
      xAxis: { type: "value", min: 45, max: 315, name: "[panel yönü, azimut]",
        nameLocation: "middle", nameGap: 30,
        // v2.202: tikler 45'lik adimla — 90/180/270 tam duser, ana yonler okunur
        interval: 45,
        ...raporTabanEkseni(oku),
        axisLabel: { ...raporEksenYazisi(oku),
          formatter: (v: number) =>
            ({ 90: "Doğu 90°", 180: "Güney 180°", 270: "Batı 270°"
             } as Record<number, string>)[v] ?? `${v}°` } },
      yAxis: { type: "value", min: 0, max: 90, name: "Güneş yüksekliği [°]",
        interval: 30,
        nameLocation: "middle", nameGap: 36, nameRotate: 90,
        ...raporDegerEkseni(oku) },
      series: seriler,
    } as EChartsOption;  // v2.148: üretim derlemesi literal daraltması
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gy, n]);


  if (!o) return oHata ? <div style={{ color: "var(--soluk)" }} role="status">Santral özeti alınamadı; sayfayı yenileyin.</div> : <SantralimIskeleti ad={ad} />;

  const s = o.saglik;
  // v2.198 (D ozet seridi): anlik guc = simdiDegeri; gece/veri yokken "—".
  const tavan = acKw;
  // v2.318: gercek_kw=0 da ölçümdür (gece) — ?? sıfırı korur, yalnız null'da düşer.
  const gosterilen = nowGercek?.kw ?? nowVal;
  const olcumMu = nowGercek !== null;
  const olcumSaati = nowGercek ? `${new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: o.tz }).format(new Date(nowGercek.ts))} ${saatDilimiEtiketi(o.tz)}` : null;   // T4.5-Ek: santralin yerel saati + dilim etiketi (yabancı santralde yerel saat korunur)
  const olcumAdi = veriTuru === "canli" ? olcumVerisi(s.olcum_kaynagi) : (OLCUM_ADI[veriTuru ?? ""] ?? "ölçüm");
  const anlikPay = gosterilen !== null && tavan ? Math.max(0, Math.min(1, gosterilen / tavan)) : null;
  // UI03: gösterge şeridi — dört hücre; değer yoksa tire (birim yazılmaz), alt satır yalnız değerin kapsamını ya da kaynağını söyler
  const enerjiParca = (kwh: number | null | undefined): [string | null, string | undefined] => { if (kwh == null) return [null, undefined]; const [d, b] = enerjiTr(kwh).split(" "); return [d, b]; };
  const [bugunD, bugunB] = enerjiParca(o.bugun_kwh); const [yarinD, yarinB] = enerjiParca(o.yarin_kwh);
  const prDeger = pr?.durum === "ok" && pr.PR != null ? pr.PR : null;
  const kpiler: KpiHucresi[] = [
    { etiket: "Bugün beklenen", deger: bugunD, birim: bugunB, ton: "tahmin", bilgi: "Beklenen değer (P50); her gece gerçekleşenle sınanır.",
      alt: bugunOlculen && !gunKapsamiNotu(o.bugun_kapsam) ? `ölçülen ${enerjiTr(bugunOlculen.kwh)} · ${sayiTr(bugunOlculen.saat)} saat` : (gunKapsamiNotu(o.bugun_kapsam) ?? "gün sonu itibarıyla") },   // Paket 7 (T-02): kapsam notu önce
    // 2-C (YH-015): «Yarın KGÜP» → «Yarın beklenen (P50)» — değer bildirilmiş program değil P50 tahminidir (KGÜP bildirilen programdır)
    { etiket: "Yarın beklenen (P50)", deger: yarinD, birim: yarinB, ton: "tahmin", bilgi: "Yarının beklenen üretimi (P50); üretim programı önerisi bu değerden kurulur. Bildirilmiş program (KGÜP) değildir.",
      alt: gunKapsamiNotu(o.yarin_kapsam) ?? (o.hava[1] ? `${sayiTr(o.hava[1].isinim, 1)} kWh/m² ışınım` : null) },
    { etiket: "PR · 30 gün", deger: prDeger === null ? null : yuzdeTr(prDeger * 100, 1), bilgi: "Performans oranı (IEC 61724-1), ölçülen düzlem ışınımından; son 30 günün geçerli ölçümleri.",
      alt: pr === null ? null : prDeger !== null ? (pr.PR_sicaklik != null ? `sıcaklık düzeltmeli ${yuzdeTr(pr.PR_sicaklik * 100, 1)}` : null) : pr.durum === "poa_yok" ? "düzlem ışınımı ölçümü yetersiz" : "ölçüm birikmedi" },
    // 2-C (YH-015): «Anlık / Son ölçüm» iki ayrı şeyi tek adla gösteriyordu. Ölçüm varsa «Son ölçüm»; yoksa hücre tahmindir ve adı «Bu saat beklenen»,
    // alt satır «ölçüm yok» der (tahmin ölçüm sanılmasın).
    { etiket: olcumMu ? "Son ölçüm" : "Bu saat beklenen", deger: gosterilen === null ? null : sayiTr(gosterilen), birim: "kW", ton: gosterilen === null ? undefined : olcumMu ? "olcum" : "tahmin",
      alt: gosterilen === null ? "ölçüm yok · şu anı kapsayan tahmin yok" : `${olcumMu ? `${olcumAdi} · ${olcumSaati} saati` : "ölçüm yok · son tahminden"}${anlikPay !== null ? ` · AC ${yuzdeTr(anlikPay * 100, 0)}` : ""}` },
  ];
  const isiKipEtkin: IsiKipi = isiKipi === "isinim" && prDeger === null ? "guc" : isiKipi;   // PR düşerse ışınım kipi boş matris göstermez, güce döner
  const bugunScadaVar = !!(o.saglik?.son_scada_iso && gunAnahtari(Date.parse(o.saglik.son_scada_iso), o.tz) === gunAnahtari(Date.now(), o.tz));   /* G2 Y-2 + QA İ-1: ham ISO + gunAnahtari (aynı tz, gün sınırında doğru) */
  return (
    <div className="snt">
      <SantralBasligi ad={o.ad}
        dc={`${gucTr(o.kapasite_kwp)} kWp`} ac={o.ac_tavani_kw == null ? null : `${sayiTr(o.ac_tavani_kw)} kW`}
        konum={`${sayiTr(o.lat, 2)}°K, ${sayiTr(o.lon, 2)}°D`}
        durum={s.son_scada == null ? <span className="rozet rozet-notr">ölçüm yüklenmedi</span>
          : s.veri_durumu ? <VeriDurumu d={s.veri_durumu} sonIso={s.son_scada_iso} kaynak={s.olcum_kaynagi} kucuk={false} />
          : (s.kesinti_gun ?? 0) > 2 ? <span className="rozet rozet-uyari" title="Son yüklemeden bu yana yeni ölçüm yok">{sayiTr(s.kesinti_gun!)} gündür yeni veri yok</span>
          : <span className="rozet rozet-notr">tazelik bilgisi yok</span>}
        sonGuncelleme={s.son_scada_iso ? zamanTr(s.son_scada_iso, o.tz) : s.son_scada}
        sag={/* 22.10 (v2.463): mod yokken «— · Mod» basılıyordu; K2 (§70 F2): rozet SERVİS EDİLEN tahmini yazar (kalibrasyon kaydı «Hibrit · Mod C» değil) */
          md.yayin.durum === "yok"
          ? <span className="cip">{md.yayin.metin}</span>
          : <span className={`rozet ${md.yayin.durum === "var" ? "rozet-ok" : "rozet-notr"}`}><Meta items={["servis edilen tahmin", md.yayin.metin]} /></span>} />
      <SekmeCubugu sekme={sekme} onSekme={setSekme} panelId={PANEL_ID} />

      {/* UI03 (24.12.2026): dört sekme. Kart blokları 17.11 bütünlük turundaki içerikleriyle AYNEN taşındı; yeniden yazılan dört parça: gösterge
          şeridi, saatlik grafik kartı (Bugün / Yarın + durum satırı), saat × ay matrisi (AC sınırı denetimli) ve aylık üretim kartı.
          Uzun açıklama paragrafları tek satırlık dip nota ya da bilgi simgesine alındı. Görünürlük kapıları (useGorunur) sekme panellerinde. */}
      <div id={PANEL_ID} role="tabpanel" aria-labelledby={`${PANEL_ID}-sekme-${sekme}`} className="santralim-akis snt-panel" data-sekme={sekme}>

      {sekme === "uretim" && <>
      <section className="bolum">
        <KpiSeridi hucreler={kpiler} />
        <Kart baslik="Saatlik üretim" alt={o.anlati || undefined}
          sag={<Parcali etiket="Gün" deger={gunSecim} onDeger={setGunSecim} secenekler={[{ kod: "bugun", ad: "Bugün" }, { kod: "yarin", ad: "Yarın" }]} />}>
          {seri && dilim && dilim.saatlik.length > 0 && grafikSantral ? (
            <TahminGrafigiSecici
              forecast={grafikTahmin}
              actual={grafikGercek}
              nowMs={t0}
              nowValue={gunSecim === "bugun" ? nowVal : null}
              gunes={seri.gunes}
              mode="hourly"
              plant={grafikSantral}
              features={GRAFIK_OZELLIKLERI}
              height={340}
              kunye={{ kosuZamani: seri.kosu_zamani || null, mod: seri.mod }}
            />
          ) : !seri && !seriYok ? <YerTutucu yukseklik={340} />
            : <p className="snt-bos" role="status">{gunSecim === "bugun" ? "Bugünü" : "Yarını"} kapsayan tahmin yok; yeni tahminle grafik kendiliğinden dolar.</p>}
          {/* durum satırı: canlı ölçüm ve EPİAŞ eşitlemesi + üretim programına geçiş. G4-C1 (UAT G4-3): sentetik/arşiv seri «ölçüm» diye sunulmaz;
              G2 Y-2 (UAT video, 21.11): yükleme çağrısı yalnız bugünün ölçümü yokken. */}
          <div className="snt-durum" role="group" aria-label="Veri eşitleme durumu">
            <span className="snt-durum-o"><b>{olcumAdiBas(s.olcum_kaynagi)}</b>   {/* YH-003: «SCADA» yalnız fiilî kaynak SCADA iken */}
              {s.son_scada == null ? <span className="rozet rozet-kucuk rozet-notr">yüklenmedi</span>
                : <>{s.veri_durumu ? <VeriDurumu d={s.veri_durumu} sonIso={s.son_scada_iso} kaynak={s.olcum_kaynagi} /> : null}<span className="snt-durum-zaman">{s.son_scada_iso ? zamanTr(s.son_scada_iso, o.tz) : s.son_scada}</span></>}
              {grafikGercek.length > 0 && veriTuru && veriTuru !== "canli" && <span className="rozet rozet-kucuk rozet-uyari" title={OLCUM_NOTU[veriTuru] ?? "Gerçekleşen seri canlı ölçüm değildir."}>{OLCUM_ADI[veriTuru] ?? "canlı ölçüm değil"}</span>}
            </span>
            <span className="snt-durum-o"><b>EPİAŞ</b>
              {epias === undefined ? <span className="snt-eksik">okunuyor…</span>
                : epias === null ? <span className="rozet rozet-kucuk rozet-notr">bilgi alınamadı</span>
                : epias.uygun ? <><span className="rozet rozet-kucuk rozet-ok">eşitleme açık</span><span className="snt-durum-zaman">{epias.son ? zamanTr(epias.son, o.tz) : "kayıt bekleniyor"}</span></>
                : <span className="rozet rozet-kucuk rozet-notr" title={epias.neden}>eşitleme kapalı</span>}
            </span>
            {seriAsim && (seriAsim.p50 > 0 || seriAsim.gercek > 0) && tavan !== null && <span className="snt-denetim uyari" role="status">AC sınırı ({sayiTr(tavan)} kW) üstünde {sayiTr(seriAsim.p50)} tahmin, {sayiTr(seriAsim.gercek)} ölçüm saati</span>}
            {!bugunScadaVar && <a className="snt-baglanti" href={`#veri/${plantId}`}>Bugünün SCADA verisini yükle</a>}
            <a className="snt-baglanti snt-durum-son" href={`#kgup/${plantId}`}>Üretim programı (KGÜP) →</a>
          </div>
        </Kart>
      </section>
      <section className="bolum">
      <div className="sira-2">
        <Kart baslik="7 günlük görünüm" alt={haftaKapsamiNotu(o.hafta_kapsam) ?? undefined} sag={<span className="cip mono">
          {o.hafta_mwh == null ? "—" : `${enerjiTr(o.hafta_mwh * 1000)} toplam`}</span>}>
          {/* v2.200 (D imzasi): profilli tablo — profil gun-ici P50 egrisi,
              tum gunler ayni olcekte; tepe = gunun en yuksek P50 saati */}
          <table className="veri">
            <thead><tr>
              <th>Gün</th><th style={{ textAlign: "left" }}>Profil</th>
              <th>Tepe güç (kW)</th><th>Günlük toplam</th>
            </tr></thead>
            <tbody className="mono">
              {/* v2.310: "bugün" satırı DİZİN 0 DEĞİL. Pencere son koşunun gününden
                  başlıyor; koşu dünse (9 Eyl'de görüldü: SAL · BUGÜN · YARIN · CUM…)
                  0. satır dünü gösteriyor. Eski kod 0. satırı koşulsuz "Bugün · " diye
                  etiketliyor ve profili orada vurguluyordu — dünü bugün diye yazıyordu.
                  Artık etiketin kendisi söylüyor; vurgu da onu izliyor. */}
              {o.gunler.map((g, i) => {
                const nk = gunProfilleri?.gunler[i] ?? [];
                const gunTepe = nk.length ? Math.max(...nk) : null;
                const bugunMu = g.etiket.toLocaleUpperCase("tr-TR") === "BUGÜN";
                return (
                  <tr key={g.etiket}>
                    <td style={{ color: bugunMu ? "var(--metin)" : "var(--ikincil)",
                                 fontWeight: bugunMu ? 600 : undefined }}>
                      {g.etiket}</td>
                    <td style={{ textAlign: "left" }}>
                      <GunProfili noktalar={nk}
                        tepe={gunProfilleri?.tepe ?? 1} vurgu={bugunMu} /></td>
                    <td>{gunTepe === null ? "—" : sayiTr(gunTepe)}</td>
                    <td>{enerjiTr(g.mwh == null ? null : g.mwh * 1000)}
                      {gunKapsamiNotu(g.kapsam) && <span className="hucre-alt soluk t-kucuk" style={{ display: "block" }}>{gunKapsamiNotu(g.kapsam)}</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="snt-dip"><span>Profiller aynı ölçekte · değerler beklenen (P50)</span><Bilgi metin="Profiller aynı ölçekte çizilir; kısa görünen gün, beklenen üretimi düşük olan gündür. Değerler beklenen (P50) tahmindir." /></p>
        </Kart>
        <Kart baslik="Hava" alt="Önümüzdeki günler"
          sag={<span className="cip">profesyonel meteoroloji verisi</span>}>
          {o.hava.length === 0 && (
            /* v2.90: bos kart sessiz kalmasin — neden bos, soyle */
            <p className="t-ikincil" style={{ color: "var(--soluk)", margin: 0, lineHeight: 1.65 }}>
              Hava özeti son tahminle gelir; bugünü kapsayan tahmin henüz yok.
              Yeni tahminle bu kart kendiliğinden dolar.
            </p>
          )}
          <div className="hava">
            {o.hava.map((h) => (
              <div key={h.etiket} className="hava-kart">
                <div className="hava-gun">{h.etiket}</div>
                <div className="hava-sic mono">{sayiTr(h.sicaklik, 1)}°</div>
                <div className="hava-isin mono">{sayiTr(h.isinim, 1)} kWh/m²</div>
              </div>
            ))}
          </div>
        </Kart>
      </div>
      </section>
      </>}

      {sekme === "profil" && <>
      <section className="bolum" ref={altRef}>
      <div className="snt-cift">
        <Kart baslik="Saatlik üretim profili" alt="Saat × ay matrisi"
          sag={sam && sam.saatler.length > 0 ? <span className="cip"><Meta items={["tüm geçerli ölçümler", sam.tz]} /></span> : null}>
          {samYok && !sam
            ? <p className="snt-bos" role="status">Saat × ay profili şu anda alınamadı.</p>
            : <IsiMatrisi sam={sam} denetim={profil} kip={isiKipEtkin} onKip={setIsiKipi} kwp={o.kapasite_kwp} pr={prDeger} saatDilimi={saatDilimiEtiketi(sam?.tz ?? o.tz)} />}
        </Kart>
        {/* v2.205: beklenti-P50 imleci (D bullet dili) — yalniz TAM kapsanmis aylarda; imlecin hakemi gun-oncesi arsiv.
            v2.360: küçük santralda aylar kWh konuşur; UI03: 10.000 MWh üstünde GWh (kokpitHesap.aylikOlcek), son 12 ay, son ay --cubuk-vurgu. */}
        {(() => { const son12 = o.aylik.slice(-12); const olcek = aylikOlcek(son12);
          const olc = (v: number | null) => (v == null ? null : v * olcek.carpan);
          const asan = aylikDenetle(son12, acKw);
          return (
        <Kart baslik="Aylık üretim" alt="Gerçekleşen üretim"
          sag={<span className="cip"><Meta items={["son 12 ay", olcek.birim]} /></span>}>
          {son12.length === 0 ? <p className="snt-bos" role="status">Aylık üretim için geçerli ölçüm birikmedi.</p> : <>
          <Cubuklar etiketler={son12.map((a) => a.ay)} degerler={son12.map((a) => olc(a.mwh))}
            kapsamPct={son12.map((a) => a.kapsam_pct)}
            beklenti={son12.map((a) => olc(a.beklenti_mwh))}
            birim={olcek.birim} ondalik={olcek.ondalik}
            vurguIdx={son12.length - 1} yukseklik={300} />
          <Katla ozet="Aylık tablo" not={`üretim, beklenti, sapma ve kapsam; ${olcek.birim}`}>
          <table className="veri">
            <thead><tr><th>Ay</th><th>Üretim {olcek.birim}</th><th>Beklenti {olcek.birim}</th><th>Sapma</th><th>Kapsam %</th></tr></thead>
            <tbody className="mono">
              {[...son12].reverse().map((a) => (
                <tr key={a.ay}>
                  <td>{a.ay}</td><td>{sayiTrN(olc(a.mwh), olcek.ondalik)}</td>
                  <td>{a.beklenti_mwh === null ? "—" : sayiTr(olc(a.beklenti_mwh) as number, olcek.ondalik)}</td>
                  <td>{a.mwh === null || a.beklenti_mwh === null || a.beklenti_mwh === 0 ? "—"
                    : `${a.mwh >= a.beklenti_mwh ? "+" : "−"}${yuzdeTr(
                        Math.abs((a.mwh - a.beklenti_mwh) / a.beklenti_mwh) * 100, 1)}`}</td>
                  <td style={{ color: "var(--ikincil)" }}>{sayiTr(a.kapsam_pct, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </Katla>
          <p className="snt-dip">
            <span>Çubuk {olcek.birim} · vurgulu çubuk son ay</span>
            <Bilgi metin="Beklenti, her gün için gün başlamadan önce verilmiş son tahminin toplamıdır; ay tamamen kapsanmadan gösterilmez." />
            {acKw === null ? null : asan.length > 0
              ? <span className="snt-denetim uyari" role="status">{sayiTr(asan.length)} ay AC sınırının izin verdiği enerjiyi aşıyor ({asan.map((a) => a.ay).join(", ")})</span>
              : <span className="snt-denetim ok">tüm aylar AC sınırı × ay saatinin içinde</span>}
          </p>
          </>}
        </Kart>); })()}
      </div>
      <div className="snt-cift">
      <Kart baslik="Kirlenme ve ölçüm tutarlılığı" bilgi="Açık günlerde ölçülen ışınımın açık-gök modeline oranı ile açık gün performans oranı birlikte okunur: sapma sensörde mi, modüllerde mi? Ön tanı göstergesidir; kayıp satırı ayrı etiketli bir tahmindir."
        sag={kir?.durum === "ok" ? <span className="cip">{sayiTr(kir.acik_gun ?? 0)} açık gün · son ölçümden geriye {sayiTr(kir.pencere_gun)} gün</span> : null}>
        {kir === undefined ? <YerTutucu yukseklik={160} /> : kir?.durum === "ok" ? (
          <>
            <p className="t-ikincil" style={{ margin: "0 0 10px" }}>
              {kir.tazelik?.bayat && <span className="rozet rozet-kucuk rozet-uyari" style={{ marginRight: 8 }}>veri {sayiTr(kir.tazelik.veri_yasi_gun)} gündür güncellenmedi</span>}
              <span className="soluk">{kir.hesaplama_zamani ? `Değerlendirme ${tarihSaatKisa(kir.hesaplama_zamani)}; veri ${kir.son_olcum ? gunKisa(kir.son_olcum) : "son ölçüm"} gününe kadar.` : ""}{kir.tazelik?.not ? ` ${kir.tazelik.not}` : ""}</span>
            </p>
            <div className="ızgara satir-4" style={{ marginBottom: 12 }}>
              <Kpi etiket="Açık-gök endeksi (son 7 açık gün)" deger={kir.age_7g != null ? yuzdeTr(kir.age_7g * 100, 1) : "—"} alt="ölçülen ışınım / açık-gök modeli, medyan" />
              <Kpi etiket="Endeks eğilimi (son 30 gün)" deger={kir.age_egim_pct_ay != null ? `${kir.age_egim_pct_ay > 0 ? "+" : ""}${sayiTr(kir.age_egim_pct_ay, 1)} %/ay` : "—"} alt={kir.age_egim_pct_ay != null ? `${sayiTr(kir.acik_gun_30 ?? 0)} açık günle · göreli değişim, puan değil` : `eğilim için en az 8 açık gün gerekir (${sayiTr(kir.acik_gun_30 ?? 0)} var)`} />
              <Kpi etiket="Açık gün PR (son 7 açık gün)" deger={kir.pr_acik_7g != null ? yuzdeTr(kir.pr_acik_7g * 100, 1) : "—"} alt={kir.pr_egim_pct_ay != null ? `eğilim ${kir.pr_egim_pct_ay > 0 ? "+" : ""}${sayiTr(kir.pr_egim_pct_ay, 1)} %/ay` : "eğilim için açık gün yetersiz"} />
              <Kpi etiket="Son yağış (hava tahmini arşivi)" deger={kir.son_yagis?.gun_once != null ? `${sayiTr(kir.son_yagis.gun_once)} gün önce` : "—"} alt={kir.son_yagis?.mm != null ? `son ölçüm gününe göre · ${sayiTr(kir.son_yagis.mm, 1)} mm tahmin, ölçülen yağış değil` : (kir.son_yagis?.not ?? "")} />
            </div>
            {kir.yorum && <p className="t-ikincil" style={{ margin: "0 0 10px", lineHeight: 1.5 }}>   {/* v2.641 (02C-B12): bayat veride yorum geçmiş zaman ve nötr rozet */}
              <span className={`rozet rozet-kucuk ${kir.tazelik?.bayat ? "rozet-notr" : kir.yorum.kod === "kararli" || kir.yorum.kod === "toparlanma" ? "rozet-ok" : kir.yorum.kod === "yetersiz" || kir.yorum.kod === "atmosfer" ? "rozet-notr" : "rozet-uyari"}`} style={{ marginRight: 8 }}>{kir.yorum.baslik}{kir.tazelik?.bayat ? " (o tarihte)" : ""}</span>
              <span className="soluk">{kir.yorum.metin}</span>
              {kir.yorum.kod !== "yetersiz" && <> <b style={{ fontWeight: 500 }}>{kir.tazelik?.bayat
                ? (kir.yorum.tur === "olcum" ? "Son ölçüm tarihinde ölçüm sapması vardı; üretim kaybı değil." : kir.yorum.tur === "uretim" ? "Son ölçüm tarihinde üretim kaybı olasıydı; bugünkü durum bilinmiyor." : "O tarihte eylem gerekmiyordu.")
                : (kir.yorum.tur === "olcum" ? "Ölçüm sapması; üretim kaybı değil." : kir.yorum.tur === "uretim" ? "Üretim kaybı olası." : "Eylem gerekmez.")}</b></>}</p>}
            {kir.son_temizlik && <p className="soluk t-ikincil" style={{ margin: "0 0 10px" }}>Son temizlik {gunKisa(kir.son_temizlik.tarih)} (son ölçüm gününe göre {sayiTr(kir.son_temizlik.gun_once)} gün önce){kir.kayip?.referans_kaynak ? `; temiz referans: ${kir.kayip.referans_kaynak}` : ""}.</p>}
            {/* 08.11 inceleme (faz 1): kayıp satırı güvenilirlik sınıfına göre — anlamlı: tahmin + temizlik karşılaştırması; zayıf/belirsiz: şartlı senaryo, karşılaştırma yok; sensör şüphesi: askıda, sayı yok */}
            {kir.kayip && (kir.kayip.durum === "ok" ? (
              <p className="t-ikincil" style={{ margin: "0 0 10px", lineHeight: 1.5 }}>
                <span className={`rozet rozet-kucuk ${kir.kayip.nitelik === "tahmin" && !kir.tazelik?.bayat ? "rozet-uyari" : "rozet-notr"}`} style={{ marginRight: 8 }}>{kir.kayip.nitelik === "tahmin" ? "kirlenme kaybı tahmini" : "kirlenme kaybı · şartlı senaryo"}{kir.tazelik?.bayat ? " (o tarihte)" : ""}</span>
                Son ölçüme kadar {sayiTr(kir.kayip.son30_gun ?? 30)} gün: <b className={kir.kayip.nitelik !== "tahmin" ? "soluk" : undefined} style={{ fontWeight: kir.kayip.nitelik !== "tahmin" ? 400 : 500 }} title={kir.kayip.nitelik !== "tahmin" ? "şartlı senaryo: güvenilirlik zayıf/belirsiz; karşılaştırma için değil" : undefined}>{sayiTr((kir.kayip.son30_kayip_kwh ?? 0) / 1000, 1)} MWh</b>{!tlAcik ? null : kir.kayip.son30_kayip_tl != null ? <> · <b className={kir.kayip.nitelik !== "tahmin" ? "soluk" : undefined} style={{ fontWeight: kir.kayip.nitelik !== "tahmin" ? 400 : 500 }}>{sayiTr(kir.kayip.son30_kayip_tl, 0)} TL</b></> : <> · TL karşılığı yok (satış fiyatı tanımlı değil)</>}
                {kir.kayip.son7_gunluk_kayip_pct != null ? <> · son 7 günde günlük ortalama {yuzdeTr(kir.kayip.son7_gunluk_kayip_pct, 1)}</> : null}; temiz referans PR {yuzdeTr((kir.kayip.referans_pr ?? 0) * 100, 1)}.
                {!tlAcik ? null : kir.kayip.temizlik ? <> Temizlik maliyeti {sayiTr(kir.kayip.temizlik.maliyet_tl, 0)} TL: {kir.kayip.temizlik.son30_karsilar ? "son 30 günün tahmini kaybı karşılıyor" : "son 30 günün tahmini kaybı henüz karşılamıyor"}{kir.kayip.temizlik.geri_odeme_gun != null ? `, geri ödeme yaklaşık ${sayiTr(kir.kayip.temizlik.geri_odeme_gun)} gün` : ""}.</>
                  : kir.kayip.temizlik_neden ? <> Temizlik karşılaştırması yok: {kir.kayip.temizlik_neden}.</> : kir.kayip.nitelik === "tahmin" ? <> Temizlik maliyeti girilmedi (Santral ayarları).</> : null}
                <span className="soluk"> {kir.kayip.gecerlilik_metin}</span>
              </p>
            ) : kir.kayip.durum === "askida" ? (
              <p className="t-ikincil" style={{ margin: "0 0 10px", lineHeight: 1.5 }}>
                <span className="rozet rozet-kucuk rozet-notr" style={{ marginRight: 8 }}>kirlenme kaybı tahmini askıda</span>
                <span className="soluk">{kir.kayip.aciklama}{tlAcik && kir.kayip.temizlik_neden ? ` Temizlik maliyeti girilmişse de ${kir.kayip.temizlik_neden}.` : ""}</span>
              </p>
            ) : <p className="soluk t-ikincil" style={{ margin: "0 0 10px" }}>Kirlenme kaybı tahmini: {kir.kayip.aciklama ?? "hesaplanamadı"}</p>)}
            {kir.gunler && kir.gunler.length > 0 && (
              <div className="grafik-kaydir">
                <table className="veri">
                  <thead><tr><th>Açık gün</th><th>Açık saat</th><th>Açık-gök endeksi</th><th>Açık gün PR</th></tr></thead>
                  <tbody>{kir.gunler.map((g) => (<tr key={g.gun}><td>{gunKisa(g.gun)}</td><td>{sayiTr(g.acik_saat)}</td><td>{yuzdeTr(g.age * 100, 1)}</td><td>{g.pr_acik != null ? yuzdeTr(g.pr_acik * 100, 1) : "—"}</td></tr>))}</tbody>
                </table>
              </div>)}
            <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>Işınım sensörü: {kir.sensor.etiket}. Kirlenme sensörü ve uydu referansı yok; kirlenme oranı doğrudan ölçülmez, kayıp açık-gök performans oranından tahmin edilir.</p>
            {kir.yontem && <details className="aciklama" style={{ marginTop: 8 }}><summary>Yöntem ve sınırlar</summary><ul className="t-ikincil" style={{ margin: "6px 0 0 18px", padding: 0 }}>{kir.yontem.map((s, i) => <li key={i}>{s}</li>)}{kir.kayip?.not && <li>{kir.kayip.not}</li>}</ul></details>}
          </>
        ) : (
          <p className="soluk" style={{ margin: 0 }}>{kir?.aciklama ?? "Gösterge şu anda alınamadı."}{kir?.tazelik?.not ? ` ${kir.tazelik.not}` : ""}</p>
        )}
      </Kart>
      {gy && gy.egriler.length > 0 && (
        <Kart baslik="Güneş yolu" alt="Yaz, ekinoks ve kış karşılaştırması"
          sag={<span className="cip"><Meta items={[`${gy.lat}°K`, gy.tz]} /></span>}>
          <EChart option={gyOption} height={300}
            ariaLabel="Azimut ve yükseklik düzleminde yaz gündönümü, ekinoks ve kış gündönümü güneş yolları, saat işaretleriyle" />
          <p className="snt-dip"><span>Eğri: günlük güneş yolu · nokta: saat başı</span><Bilgi metin="Eğriler güneşin gökyüzündeki günlük yolunu, noktalar saat başlarını gösterir. Panel eğimi, yönü ve gölgelenme değerlendirmesi bu geometriye dayanır." /></p>
        </Kart>
      )}
      </div>
      </section>
      </>}

      {sekme === "veri" && <>
      <section className="bolum" ref={santralRef}>
        {/* Faz 1 (25.12.2026): sekme rapor diliyle tek sütun — özet şeridi + numaralı kartlar (VeriSaha.tsx çizer). Durum, API çağrıları ve yarış korumaları bu bileşende kalır. */}
        <VeriSahaSekmesi plantId={plantId} yazabilir={yazabilir} islenenSaat={s.islenen_saat} anomaliSaat={s.anomali}
          defterTablosu={<VeriDefteri satirlar={defter} tz={o.tz} yukleniyor={!vy && vyDurum === "bekliyor"} hata={!vy && vyDurum === "hata"} />}
          {...{ vy, vyDurum, vyf, setVyf, vyb, setVyb, vyMesaj, sinama, noktaMesaj, vyKaydet, vySina, vyBulutSina, vyNoktaYukle }}
          {...{ bk, bkOnay, setBkOnay, bkDegistir, setBkDegistir, bkSantral, setBkSantral, bkSonuc, bkOAuth, bkKiyasMesaj, bulutKimlik, setBulutKimlik, bulutBolge, setBulutBolge, bkKaydet, bkOAuthBaslat, bkAyarla, bkKiyas, bkSil, bkSantralSec, bkDurumSatiri }}
          golge={golge} adaylar={adaylar} golgeSinirEtkin={golgeSinirEtkin} setGolgeSinir={setGolgeSinir} beyanSiniri={beyanSinir(vy)}
          {...{ pilotHaz, pilotGirdi, setPilotGirdi, pilotOnayDurum, pilotOnayla }}
          tarihliBilgiyeGit={() => { setSekme("ayar"); window.setTimeout(() => document.getElementById(PANEL_ID)?.scrollIntoView({ block: "start" }), 0); }}   // tarihli santral bilgileri «Ayarlar ve Alarmlar» sekmesinde (Santral ayarları)
          {...{ sens, sf, setSf, sensMesaj, sensKaydet, vadeGecti }}
          {...{ pilot, pilotHata, edge, edgeYeni, refSinirEtkin, setRefSinir, refSaatSonu, setRefSaatSonu, refMesaj, pilotKapi, pilotRef, edgeOlustur, edgeIptal }} edgeYeniKapat={() => setEdgeYeni(null)} />
      </section>
      </>}

      {sekme === "ayar" && <>
      <section className="bolum">
        <Kart baslik="Santral bilgileri ve veri durumu" className="snt-teknik">
          {/* 23.10 dördüncü tur: tablo → tanım listesi (.kunye, vitrin .vt-tanim kalıbı). Etiket solda sabit kolon,
              değer solda hizalı kendi kolonunda; sayı/tarih/kimlik mono (.kunye-sayi), durum ve açıklama cümleleri
              gövde ailesinde (.kunye-not / .kunye-uyari). Değerler ve anlamları aynen korunur. */}
          {/* 23.10 altıncı tur: eksik/hesaplanamayan satırlar iki kademe — kısa DURUM sözcüğü (.kunye-durum) +
              neden (.kunye-not); sayılar .kunye-sayi (mono yalnız sayı/tarih/kimlik). «İşlenen veri» ve «Şüpheli
              kayıt» AYNI saatlik tablonun iki ayrık alt kümesidir (bayrak geçerli / geçerli değil) — etiketler bunu
              söyler; sayaçlar ve kaynak aynen. */}
          <dl className="kunye">
            <div><dt>DC gücü</dt><dd><span className="kunye-sayi">{gucTr(o.kapasite_kwp)} kWp</span></dd></div>
            <div><dt>AC sınırı</dt><dd>{o.ac_tavani_kw == null
              ? <><span className="kunye-durum eksik">Tanımlı değil</span><span className="kunye-not">santral ayarlarından girilir</span></>
              : <span className="kunye-sayi">{sayiTr(o.ac_tavani_kw)} kW</span>}</dd></div>
            <div><dt>Eğim / azimut</dt><dd><span className="kunye-sayi">{o.egim_azimut}</span></dd></div>
            {/* 17.12 (§54): devreye alma / işletmeye giriş tarihi — etkin kaynak, onay durumu, çelişki (pilot hazırlığı verisinden; yalnız bilgi) */}
            <div><dt>Devreye alma tarihi</dt>
              <dd>{pilotHaz === undefined ? <span className="kunye-not">yükleniyor…</span>
                : !pilotHaz?.kunye.alanlar.devreye_alma_tarihi ? <span className="kunye-durum eksik">Okunamadı</span>
                : (() => { const a = pilotHaz.kunye.alanlar.devreye_alma_tarihi; return a.deger == null
                    ? <><span className="kunye-durum eksik">Girilmemiş</span><span className="kunye-not">tarih varsayılmaz; «Santral bilgileri ve onay durumu» kartından girilir</span></>
                    : <><span className="kunye-sayi">{String(a.deger)}</span>{" "}
                        <span className={`rozet rozet-kucuk ${a.durum === "dogrulandi" ? "rozet-ok" : a.durum === "eski" ? "rozet-uyari" : "rozet-notr"}`} title={a.not ?? undefined}>{PILOT_DURUM[a.durum]}</span>
                        {a.kaynak && <span className="kunye-not">{a.kaynak}</span>}   {/* §63 ek: teknik kaynak hiçbir kullanıcı niteliğinde (title/aria) sunulmaz; yalnız eskiAlanMi mantığında */}
                        {a.celiski && a.celiski.length > 0 && <span className="kunye-not">Farklı tarih de kayıtlı: {a.celiski.join(", ")} — tarihli santral bilgisi geçerli</span>}</>; })()}</dd></div>
            <div><dt>Saat dilimi</dt><dd><span className="kunye-sayi">{o.tz}</span></dd></div>
            <div><dt>Son veri</dt>
              <dd>{s.son_scada == null
                ? <><span className="kunye-durum eksik">Yüklenmedi</span><span className="kunye-not">Ölçüm verisi henüz yüklenmedi</span></>
                : s.veri_durumu
                  ? <><span className="kunye-sayi">{s.son_scada}</span>{" "}<VeriDurumu d={s.veri_durumu} sonIso={s.son_scada_iso} kaynak={s.olcum_kaynagi} />   {/* v2.605 (F4-K): tazelik ortak sözlükten; etiket süreyi söyler, ikinci not yok */}</>
                : (s.kesinti_gun ?? 0) > 2
                  ? <><span className="kunye-sayi">{s.son_scada}</span>{" "}
                      <span className="rozet rozet-uyari t-kucuk" style={{ marginLeft: 6 }} title="Son yüklemeden bu yana yeni ölçüm yok">{sayiTr(s.kesinti_gun!)} gündür yeni veri yok</span></>
                  : <span className="kunye-sayi">{s.son_scada}</span>}</dd></div>
            <div><dt>Geçerli ölçüm</dt><dd><span className="kunye-sayi">{sayiTr(s.islenen_saat)}</span> saat<span className="kunye-not">kalite bayrağı geçerli olan saatler</span></dd></div>
            <div><dt>Şüpheli ölçüm</dt><dd><span className="kunye-sayi">{sayiTr(s.anomali)}</span> saat işaretlendi<span className="kunye-not">geçerli sayıma girmez; hiçbir satır silinmedi</span></dd></div>
            {/* v2.249 (Dalga 1.4): IEC 61724-1 performans orani — olcumden, POA yoksa tire + neden */}
            <div><dt>Performans oranı (PR, 30 gün)</dt>
              <dd>{pr?.durum === "ok" && pr.PR != null
                ? <>{yuzdeTr(pr.PR * 100, 1)}{pr.PR_sicaklik != null && ` (sıcaklık düzeltmeli ${yuzdeTr(pr.PR_sicaklik * 100, 1)})`}
                    {pr.isinim_uyari && <span className="rozet rozet-kucuk rozet-uyari" style={{ marginLeft: 6 }} title={pr.isinim_uyari}>yatay sensör beyanı</span>}
                    <span className="kunye-not">{pr.isinim_uyari ? `${pr.isinim_uyari} ` : ""}{sayiTr(pr.gun)} gün değerlendirildi{pr.son_olcum ? `, son ölçüm ${tarihBicimi("tr-TR", { day: "numeric", month: "short", year: "numeric" }).format(new Date(pr.son_olcum.length === 10 ? pr.son_olcum + "T00:00:00" : pr.son_olcum))}` : ""}{(pr.kirpma_saat ?? 0) > 0 && pr.PR_kirpma_disi != null ? `; AC sınırında kırpılan ${sayiTr(pr.kirpma_saat ?? 0)} saat dışında ${yuzdeTr(pr.PR_kirpma_disi * 100, 1)}` : ""}</span></>
                : pr?.durum === "poa_yok"
                  ? <><span className="kunye-durum eksik">Hesaplanamadı</span><span className="kunye-not">düzlem ışınımı (POA) ölçümü {pr.poa_orani != null ? `saatlerin ${yuzdeTr(pr.poa_orani * 100, 0)}'inde` : "yok"}; PR için en az %95 gerekir</span></>
                  : <><span className="kunye-durum eksik">Hesaplanamadı</span><span className="kunye-not">ölçüm birikmedi</span></>}</dd></div>
            {/* v2.542 (P8b-2, IH-092): ışınım ölçümünün kaynağı ve kalibrasyon durumu — PR ve beklenen üretim bu ölçüme dayanır */}
            <div><dt>Işınım ölçümü kaynağı</dt>
              <dd>{sens?.isinim.duzlem
                ? <>{sens.isinim.etiket}<span className="kunye-not">{KAL_DURUM[sens.isinim.kalibrasyon ?? "tarih_yok"]}{sens.isinim.vade ? `, vade ${gunKisa(sens.isinim.vade)}` : ""}</span></>
                : <><span className="kunye-durum eksik">Beyan edilmedi</span><span className="kunye-not">Sensörler kartından girilir; PR ve beklenen üretim ölçülen düzlem-içi ışınıma dayanır</span></>}</dd></div>
            {/* v2.285: segment salt-okunur — değişiklik "Santral ayarları" kartından */}
            <div><dt>Piyasa segmenti</dt>
              <dd>{seg?.segment
                ? <>{SEGMENTLER.find((x) => x.deger === seg.segment)?.etiket ?? seg.segment}
                    {seg.dengesizlik_sahibi && <span className="kunye-not">dengesizlik: {seg.dengesizlik_sahibi}</span>}</>
                : <><span className="kunye-durum eksik">Belirtilmedi</span><span className="kunye-not">santral ayarlarından seçilir</span></>}</dd></div>
            {/* v2.256 (Dalga 3.11): bozunma ve eğilim — POA yoksa model-normalize verimle; yetersizse neden */}
            <div><dt>Yıllık verim kaybı (bozunma)</dt>
              <dd>{sg?.bozunma_yuzde_yil != null
                ? <>{yuzdeTr(sg.bozunma_yuzde_yil, 2)}/yıl{sg.bozunma_ga && ` (±${sayiTr(Math.abs(sg.bozunma_ga[1] - sg.bozunma_ga[0]) / 2, 2)})`}
                    <span className="kunye-not">{sayiTr(sg.ay)} ay</span></>
                : sg?.egim_yuzde_yil != null
                  ? <>eğilim {yuzdeTr(sg.egim_yuzde_yil, 1)}/yıl<span className="kunye-not">{sayiTr(sg.gun)} gün; {sg.not || "bozunma için ≥13 ay"}</span></>
                  : <><span className="kunye-durum eksik">Hesaplanamadı</span><span className="kunye-not">{sg?.not || "ölçüm birikmedi"}</span></>}</dd></div>
            {/* v2.281: kullanılabilirlik — otomatik arıza tespiti (olay günlüğü yok; dürüst not) */}
            {/* 04.11 v2.531 (K-07, ENV-F10): teknik kullanılabilirlik (IEC 61724-3); sözleşmesel tanım O&M sözleşmesine göre ayrı — MTBF/MTTR olay kaydındaki arızalardan */}
            <div><dt>Teknik kullanılabilirlik (30 gün)</dt>
              <dd>{ku?.durum === "ok" && ku.A_t != null
                ? <>{yuzdeTr(ku.A_t * 100, 1)} zaman, {ku.A_e != null ? `${yuzdeTr(ku.A_e * 100, 1)} enerji` : "—"}
                    <span className="kunye-not">{sayiTr(ku.ariza_saat ?? 0)} arıza saati, veri {yuzdeTr((ku.veri_orani ?? 0) * 100, 0)}, otomatik tespit; sözleşmesel tanım O&amp;M sözleşmenize göre ayrı{(ku.ariza_olay_sayisi ?? 0) > 0 && ku.mtbf_saat != null ? ` · olay kaydı: ${sayiTr(ku.ariza_olay_sayisi ?? 0)} arıza, MTBF ${sayiTr(ku.mtbf_saat, 0)} sa, MTTR ${sayiTr(ku.mttr_saat ?? 0, 1)} sa` : ""}{ku.sozlesme ? (ku.sozlesme.acik_puan > 0 ? ` · sözleşme eşiği ${yuzdeTr(ku.sozlesme.esik * 100, Number.isInteger(ku.sozlesme.esik * 100) ? 0 : 1)}: açık ${sayiTr(ku.sozlesme.acik_puan * 100, 1)} puan ≈ ${sayiTr(ku.sozlesme.acik_kwh / 1000, 1)} MWh${tlAcik && ku.sozlesme.acik_tl != null ? ` / ${sayiTr(ku.sozlesme.acik_tl)} TL, fiyat: ${ku.sozlesme.fiyat_kaynak}` : ""} — kıyas tabanı, alacak değil` : ` · sözleşme eşiği ${yuzdeTr(ku.sozlesme.esik * 100, Number.isInteger(ku.sozlesme.esik * 100) ? 0 : 1)} karşılanıyor`) : ""}</span></>
                : <><span className="kunye-durum eksik">Hesaplanamadı</span><span className="kunye-not">{ku?.durum === "yetersiz" ? "üretim mümkün saat yetersiz" : "ölçüm/beklenti birikmedi"}</span></>}</dd></div>
          </dl>
          <div className="snt-teknik-alt">
            <div className="etiket-ust">Model ve kalibrasyon</div>
          {/* K2 (§70 F2): «Durum: Hibrit · Mod C» aktif KALİBRASYON kaydıydı, üst şerit aynı anda «Mod B servis» diyordu. Satırlar ayrıldı:
              servis edilen tahmin (yanıt meta verisi; yoksa açıkça «bilgi yok») · kalibrasyon (kayıt + tarih) · hibrit uygunluğu · sapma etiketi
              «yıllık» değil: calibrations.quality_json.deviation_pct kalibrasyon penceresinde örneklem içi toplam sapmadır. */}
          <div className="md-dizi md-dizi-model">
            <div className="md-uzun"><span className="e">Servis edilen tahmin</span>
              {md.yayin.durum === "yok"
                ? <span className="cip">bilgi yok</span>
                : <span className={`rozet ${md.yayin.durum === "var" ? "rozet-ok" : "rozet-notr"}`}>{md.yayin.metin}</span>}</div>
            <div className="md-uzun"><span className="e">Kalibrasyon</span>
              <span className="d t-ikincil">{md.kalibrasyon.metin}{o.son_kalibrasyon ? ` · ${o.son_kalibrasyon}` : ""}</span></div>
            {md.hibritMetni && <div className="md-uzun"><span className="e">Hibrit (Mod C)</span>
              <span className="d t-ikincil">{md.hibritMetni}</span></div>}
            {(() => { const gm = golgeMetni(o.golge, o.tz); return gm == null ? null :   /* K8.4: gölge meta verisi — kanıt amaçlı paralel hesap; yayını ve aktivasyonu etkilemez */
              <div className="md-uzun"><span className="e">Paralel tahmin (gölge) <small className="soluk">(kanıt amaçlı; yayını etkilemez)</small></span>
                <span className="d t-ikincil">{gm}</span></div>; })()}
            {md.farkli && md.hibrit === "yok" && <div className="md-uzun"><span className="e">Not</span>
              <span className="d t-ikincil">kalibrasyon kaydı (Mod {md.kalibrasyon.mod}) servis edilen tahminden farklı</span></div>}
            <div><span className="e">{SAPMA_ETIKETI} <small className="soluk">({SAPMA_NOTU})</small></span>
              <span className="d">{o.sapma_pct == null ? "—" : yuzdeTr(o.sapma_pct, 2)}</span></div>
          </div>
          </div>
        </Kart>
        {/* UI03: alarm kuralları, eşikler ve bildirim alıcıları kendi kartında (içerik «Santral ayarları» kartından aynen); eşikler açık başlar */}
        <Kart baslik="Alarmlar ve bildirimler" alt="Kural anahtarları, eşikler ve alıcılar" className="snt-alarm">
          <fieldset className="rol-alan" disabled={!yazabilir}>
          <div className="ayar">
            <div><div className="ayar-ad">Alarm kuralları ve bildirimler</div>
              <div className="ayar-aciklama">Hangi durumda uyarı üretileceği ve kime gideceği. İki temel kural her santralde açık; diğerleri seçime bağlıdır ve işaretlendiği anda geçerli olur.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "alarm")}
              </div>
            <div className="ayar-kontrol">
              {ak ? <>
                {/* 01.11 (P7a incelemesi + dil turu): sabit iki kural listede işaretli ve değiştirilemez (gerçek API secilebilir'e koymaz); kurallar konu gruplarında */}
                <div className="kural-gruplar">
                  {(() => {
                    const hepsi = [...ak.varsayilan.filter((k) => !ak.secilebilir.includes(k)), ...ak.secilebilir];
                    const yerlesen = new Set(KURAL_GRUPLARI.flatMap((g) => g.kurallar));
                    return KURAL_GRUPLARI.map((g, gi) => {
                      const kurallar = [...g.kurallar.filter((k) => hepsi.includes(k)), ...(gi === KURAL_GRUPLARI.length - 1 ? hepsi.filter((k) => !yerlesen.has(k)) : [])];
                      if (kurallar.length === 0) return null;
                      return (
                        <div key={g.ad} className="kural-grup">
                          <div className="etiket-ust">{g.ad}</div>
                          <div className="kural-izgara">
                            {kurallar.map((k) => { const sabit = ak.varsayilan.includes(k); return (
                              <label key={k} className={`kural-satir${sabit ? " sabit" : ""}`}>
                                <input type="checkbox" checked={sabit || akSecili.includes(k)} disabled={sabit} onChange={(e) => akDegistir(k, e.target.checked)} />
                                <span className="kural-metin">
                                  <span className="kural-ad">{ak.etiket[k] ?? KURAL_ADI[k] ?? k}{sabit && <span className="soluk"> (her santralde açık)</span>}</span>
                                  <span className="kural-kosul">{(KURAL_KOSULU[k] ?? (() => ""))(ak.esik)}</span>
                                </span>
                              </label>); })}
                          </div>
                        </div>);
                    });
                  })()}
                </div>
                {/* v2.519 (P7a) + 01.11 ikinci dil turu: tüm eşikler düzenlenebilir (yüzdeler panelde %, API'de oran); alıcılar; Kaydet hücreye yayılmaz */}
                <div className="form-izgara form-alarm">
                  <Katla className="form-tam" ozet="Eşikleri düzenle" not="kural cümlelerindeki değerler; varsayılanlar çoğu santral için yeterlidir" acik>
                    <div className="form-izgara form-alarm" style={{ marginTop: 0 }}>
                      {ESIK_ALANLARI.map((a) => (
                        <label key={a.k} className="girdi-etiket" title={`Geçerli aralık: ${a.aralik}`}>{a.etiket}
                          <input className="girdi" inputMode="decimal" placeholder={a.aralik} value={akEsik[a.k] ?? ""} onChange={(e) => { akDokunuldu.current = true; setAkEsik({ ...akEsik, [a.k]: e.target.value }); }} /></label>))}
                      <p className="form-not form-tam">Kural cümlelerindeki değerler bu eşiklerden gelir. Düşük fiyat eşiği 0 ise sıfır ve negatif fiyatlı saatler sayılır; YEKDEM'li santralde yarının YEK fiyatı (Cetvel I günün kuruyla, 7189 aylık ilan) kullanılır.</p>
                    </div>
                  </Katla>
                  <div className="etiket-ust form-tam">Bildirim alıcıları</div>
                  {ak.alicilar_gizli
                    ? <p className="form-not form-tam">{aliciGizliMetni(ak.alici_sayisi)}</p>   /* YH-033: sunucu izleyiciye adres göndermez */
                    : <label className="girdi-etiket form-tam">E-posta alıcıları (virgülle ayırın; en çok 10; isteğe bağlı)
                    <input className="girdi" value={akAlici} onChange={(e) => { akDokunuldu.current = true; setAkAlici(e.target.value); }} placeholder="sahip@ornek.com, saha@ornek.com" /></label>}
                  <p className="form-not form-tam">Alarmlar paneldeki zile{ak.ortam_alicisi ? ", PVQuant izleme adresine" : ""} ve Kuruluş sayfasındaki «alarm.yeni» webhook alıcılarına da gider.</p>
                  <div className="form-tam satir-tam">
                    <button className="dugme kucuk" onClick={akKaydet}>Kaydet</button>
                    <button className="dugme kucuk" onClick={akDeneme} title="Kayıtlı alıcılara deneme e-postası; alarm listesine yazılmaz, webhook'a gitmez">Deneme e-postası gönder</button>
                    {akKirli && !akMesaj && <span className="ayar-durum">Kural seçimi değişti; kaydedilmedi.</span>}
                    {akMesaj && <span className={`ayar-durum ${/^(Kayded|Deneme gönderildi)/.test(akMesaj) ? "ok" : "hata"}`}>{akMesaj}</span>}
                  </div>
                </div>
              </> : <span className="ayar-durum">—</span>}
            </div>
            {ayrintiGovdesi(ayrinti, "alarm", <>
<p><b>Zilde:</b> her alarm paneldeki zile düşer; okundu işaretlenir ve bir ekip üyesine atanabilir.</p>
                <p><b>Sıklık sınırı:</b> her kural aynı santralde günde en çok bir alarm üretir; yaklaşan son tarih kuralı her tarih için bir kez. Kuralın altındaki cümle ne zaman çalıştığını, kullandığı eşiği ve kontrol saatini söyler.</p>
              </>)}
          </div>
          </fieldset>
        </Kart>
        {/* v2.285 (tasarım çıtası): ayarlar veri tablosundan çıktı — her ayar ad + açıklama solda, kontroller sağda.
            01.11 dil turu: sol sütun = ad + 1–2 cümle + «Ayrıntı» (details); sağ sütun = yalnız karar vermeyi kolaylaştıran etiketler
            (birim, aralık, zorunlu/isteğe bağlı) ve ne zaman geçerli olduğu. Kaynak: segment.KURALLAR, kgup_service.eak_etkin, tarife_service,
            fizik_service, alarm_service — açıklamalar koddan doğrulandı, tahmin yok. */}
      <div ref={ayarRef}>
        <Kart baslik="Santral ayarları" bilgi="Piyasa kimliği, satış tarifesi, üretim programı sınırları, fiziksel model terimleri ve alarm bildirimleri.">
          <fieldset className="rol-alan" disabled={!yazabilir}>{!yazabilir && <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>İzleyici rolü: santral ayarları salt okunur; değişiklik için editör ya da yönetici rolü gerekir.</p>}
          <div className="ayar-izgara">   {/* 17.11: kısa ayar blokları geniş ekranda iki sütun (ÖLÇÜLDÜ: tek sütunda kart 3561 px, yanında 2400 px boşluk) */}
          <div className="ayar">
            <div><div className="ayar-ad">Piyasa segmenti</div>
              <div className="ayar-aciklama">Santralinizin piyasadaki konumu. Dengesizlik sorumluluğu, program bildirimi yükümlülüğü ve sapma tutarı uygulaması buna göre belirlenir.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "segment")}
              </div>
            <div className="ayar-kontrol">
              <label className="girdi-etiket">Segment (uzlaştırma hesapları için gerekli)
                <Secici className="girdi" value={segSecim ?? seg?.segment ?? ""} disabled={seg === null} aria-label="Piyasa segmenti"
                  onChange={(e) => { setSegMesaj(null); setSegSecim(e.target.value); }}>   {/* G1-A: yalnız yerel seçim; yazma Kaydet'te */}
                  <option value="" disabled>seçiniz</option>
                  {SEGMENTLER.map((x) => <option key={x.deger} value={x.deger}>{x.etiket}</option>)}
                </Secici>
              </label>
              {seg?.dengesizlik_sahibi && <span className="ayar-durum">Dengesizlik sorumlusu: {seg.dengesizlik_sahibi}</span>}
              {seg?.bildirim && <span className={`ayar-durum${seg.bildirim.kesinlik === "dogrulanamadi" ? " uyari" : ""}`} title={[seg.bildirim.dayanak, seg.bildirim.not].filter((x) => x && x !== "—").join(" — ")}>
                Bildirim muhatabı: {seg.bildirim.muhatap_etiketi} ({KESINLIK_AD[seg.bildirim.kesinlik] ?? seg.bildirim.kesinlik})</span>}   {/* G4-B (K-A): mevzuat ekseni; abonelik kapsamı ve santral türünden ayrı */}
              <label className="girdi-etiket">Santral türü <span className="soluk">(sanal test santralında ölçüm tazeliği izlenmez ve veri gecikmesi alarmı üretilmez; tahmin, karne ve kota değişmez)</span>
                <Secici className="girdi" value={seciciDegeri(sinifSecim.santral_turu, sinif)} disabled={sinif === null} aria-label="Santral türü" onChange={(e) => { setSegMesaj(null); setSinifSecim((x) => ({ ...x, santral_turu: e.target.value })); }}>
                  {sinif === null && <option value="" disabled>okunuyor…</option>}{sinif?.beyan === false && <option value="" disabled>seçin (sınıf girilmedi)</option>}<option value="operasyonel">operasyonel santral</option><option value="sanal_test">sanal test santralı (geliştirme)</option><option value="kamu_referans">kamu referans kaydı (kamuya açık gerçek santral; müşteri değil)</option>
                </Secici>
              </label>
              <label className="girdi-etiket">Veri türü <span className="soluk">(yalnız etiket; karne ve finans çıktılarında arşiv/sentetik notu)</span>
                <Secici className="girdi" value={sinifSecim.veri_turu ?? sinif?.veri_turu ?? ""} disabled={sinif === null} aria-label="Veri türü" onChange={(e) => { setSegMesaj(null); setSinifSecim((x) => ({ ...x, veri_turu: e.target.value })); }}>
                  {sinif === null && <option value="" disabled>okunuyor…</option>}<option value="canli">canlı ölçüm</option><option value="tarihsel_arsiv">tarihsel arşiv verisi</option><option value="sentetik">sentetik veri</option><option value="yok">ölçüm verisi yok</option>
                </Secici>
              </label>   {/* Faz 0 P0-01 C1 (21.11) */}
              <div className="dugme-sira" style={{ marginTop: 8 }}>
                <button className="dugme" disabled={!segDegisti || segYolda} onClick={segKaydet} aria-label="Piyasa segmenti, santral türü ve veri türünü kaydet">{segYolda ? "Kaydediliyor…" : "Kaydet"}</button>
                {segDegisti && !segYolda && <span className="soluk t-ikincil">kaydedilmemiş değişiklik</span>}
              </div>
              {segMesaj && <span role="status" className={`ayar-durum ${segMesaj.startsWith("Kaydedildi") ? "ok" : "hata"}`}>{segMesaj}</span>}
            </div>
            {ayrintiGovdesi(ayrinti, "segment", <>
                <p><b>Ne zaman değiştirilir:</b> lisans ya da YEKDEM durumu değiştiğinde (örneğin YEKDEM süresi bitince serbest piyasaya geçiş) ve toplayıcı ya da görevli tedarik şirketi (GTŞ) portföyüne giriş-çıkışta.</p>
                <p><b>Neyi etkiler:</b> Doğruluk sayfasındaki uzlaştırma hesabı, Portföy'deki dengeden sorumlu grup (DSG) ve UEVÇB tabloları, Takvim'deki son tarihler ve alarm kuralları. Segment seçilmeden KÜPST ve DSG hesaplanamaz; Takvim tüm segmentlerin tarihlerini gösterir.</p>
                <ul>
                  <li><b>Lisanslı (serbest piyasa):</b> KGÜP bildirir; dengesizlik santralde ya da DSG'de; KÜPST uygulanır; gelir piyasa fiyatı (PTF) ya da ikili anlaşma.</li>
                  <li><b>Lisanslı (YEKDEM):</b> KGÜP bildirir; gelir YEKDEM fiyatı; dengesizlik santralde ya da DSG'de; KÜPST uygulanır.</li>
                  <li><b>YEKA:</b> KGÜP bildirir; sözleşme fiyatı; dengesizlik sözleşmeye göre.</li>
                  <li><b>Lisanssız (iletim bağlantılı):</b> KGÜP'ü kendi UEVÇB'siyle bildirir; dengesizlik toplayıcı ya da GTŞ portföyünde; KÜPST uygulanır.</li>
                  <li><b>Lisanssız (dağıtım):</b> programı GTŞ ya da toplayıcı bildirir; dengesizlik ve sapma tutarı santrale değil GTŞ/toplayıcı portföyüne (UEVÇB) yansır, santrale dağılımı sözleşmeye bağlıdır.</li>
                  <li><b>Öz tüketim (saatlik mahsup):</b> dengesizlik yok; fazla enerji GTŞ fiyatıyla, eksik tüketim tarifeyle mahsuplaşır.</li>
                </ul>
                <p><b>Ne zaman geçerli:</b> «Kaydet»e basınca kaydedilir; sonraki hesaplar ve program dosyaları yeni segmenti kullanır.</p>
              </>)}
          </div>
          {/* v2.539 (EK-3 DK-258/261): DSG kodu ve toplayıcı portföyü — Portföy sayfasındaki DSG hesabının gruplaması bu alanlara bağlı */}
          <div className="ayar">
            <div><div className="ayar-ad">Dengeden Sorumlu Grup (DSG)</div>
              <div className="ayar-aciklama">Santralinizin üyesi olduğu DSG'nin adı ya da kodu; aynı kodu taşıyan santraller Portföy sayfasında birlikte netleştirilir. Toplayıcı portföyündeki santral DSG hesabına girmez.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "dsg")}
              </div>
            <div className="ayar-kontrol">
              <div className="dugme-sira" style={{ alignItems: "flex-end" }}>
                <label className="girdi-etiket">DSG kodu (isteğe bağlı)
                  <input className="girdi" value={dsgKodu} maxLength={32} placeholder="örn. DSG-ABC" onChange={(e) => setDsgKodu(e.target.value)} /></label>
                <label className="girdi-etiket" title="Aynı piyasa katılımcısına (aynı lisans sahibi tüzel kişiye) ait santraller DSG hesabında tek üye olarak toplanır; üye eşiği katılımcı düzeyinde uygulanır (DUY m.111)">Piyasa katılımcısı kodu (isteğe bağlı)
                  <input className="girdi" value={katilimci} maxLength={32} placeholder="örn. ABC Enerji" onChange={(e) => setKatilimci(e.target.value)} /></label>
                <label className="girdi-etiket" title="Lisansa dercedilen yıllık elektrik enerjisi üretim miktarı (LDYEÜM, MWh); piyasadan alım sınırı YEÜM göstergesi için (Karar 14626)">Lisanstaki yıllık üretim (MWh, isteğe bağlı)
                  <input className="girdi" inputMode="decimal" placeholder="örn. 28.000" value={ldyeum} onChange={(e) => setLdyeum(e.target.value)} /></label>
                <label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                  <input type="checkbox" checked={toplayici} onChange={(e) => setToplayici(e.target.checked)} /> Toplayıcı portföyünde</label>
                <button className="dugme" onClick={dsgKaydet}>Kaydet</button>
              </div>
              {dsgMesaj && <span className={`ayar-durum ${dsgMesaj.startsWith("Kaydedildi") ? "ok" : "hata"}`}>{dsgMesaj}</span>}
            </div>
            {ayrintiGovdesi(ayrinti, "dsg", <>
                <p><b>Ne işe yarar:</b> Kod girilmezse dengesizliğini kendisi taşıyan bütün santralleriniz tek DSG varsayılır. Kod girilince yalnız aynı kodlu santraller birlikte netleşir; kodsuz kalan santral, başka santrallerde kod varken hesap dışı tutulur.</p>
                <p><b>Toplayıcı portföyü:</b> Toplayıcı DSG'de yer alamaz (DUY m.20(4)); portföyüne geçen santral DSG'den çıkar. Bu işaret beyandır, PVQuant toplayıcı sözleşmesini görmez.</p>
                <p><b>Eşik:</b> Üye eşiği piyasa katılımcısı düzeyinde uygulanır (DUY m.111); aynı «piyasa katılımcısı kodu»nu taşıyan santraller DSG hesabında tek üye olarak toplanır. Kod girilmezse her santral ayrı üye sayılır, bireysel tutar fazla görünebilir (çıkarım).</p>
                <p><b>Piyasadan alım sınırı:</b> Karar 14626 (RG 06.06.2026-33272): takvim yılında alış ikili anlaşma, GÖP/GİP alımı, yerine getirilen yük atma talimatı, vadeli uzun pozisyon ve negatif enerji dengesizlik miktarı toplamı YEÜM'ü (lisanstaki yıllık üretim × kabul oranı × toplayıcı dışı gün/365) geçemez. Lisanstaki yıllık üretimi girerseniz Doğruluk sayfasında yıl içi negatif dengesizlik miktarı YEÜM'e oranlanır; öbür kalemler PVQuant'ta olmadığından gösterge alt sınırdır.</p>
              </>)}
          </div>
          <Katla className="ayar-gelismis form-tam" ozet="YEK-G kaydı ve depolama ünitesi" not="nadiren değişen beyanlar">   {/* G3-C (O-11/U-11): ayar formu ~3,5 ekrandı */}
          {/* v2.540 (EK-3 DK-612): YEK-G kaydı — Dâhilî Bilgi Platformu Asgarî Veriler Listesi sıra 17 (eşiksiz arıza/plansız bakım) */}
          <div className="ayar">
            <div><div className="ayar-ad">YEK-G sistemi kaydı</div>
              <div className="ayar-aciklama">Tesisiniz YEK-G (yenilenebilir enerji kaynak belgesi) sisteminde kayıtlıysa, Dâhilî Bilgi Platformu'nda arıza ve plansız bakım bilgisi eşiksiz açıklanır; Olay kaydı eşik altı arızada da hatırlatır.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "yekg")}
              </div>
            <div className="ayar-kontrol">
              <label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
                <input type="checkbox" checked={yekG} onChange={(e) => yekGKaydet(e.target.checked)} /> YEK-G sisteminde kayıtlı</label>
              {yekGMesaj && <span className={`ayar-durum ${yekGMesaj.startsWith("Kaydedildi") ? "ok" : "hata"}`}>{yekGMesaj}</span>}
            </div>
            {ayrintiGovdesi(ayrinti, "yekg", <>
                <p><b>Dayanak:</b> Karar 14967 (RG 20.10.2026-33406) Ek sıra 17: YEK-G sisteminde yer alan yenilenebilir tesislerin arıza veya plansız bakım nedeniyle emre amade olamaması bilgisi; eşik yok, yükümlü üretim lisansı sahibi ve toplayıcı. Sıra 1'deki 30 MW / 50 MW eşiği bu satır için geçerli değildir.</p>
                <p><b>Şart:</b> Fıkra 3(b) uyarınca eşiksiz veriler, dâhilî bilgi tanımının unsurlarını sağladıkları takdirde açıklanır; değerlendirme sizindir. Açıklanacaksa fıkra 4(a) uyarınca en geç 1 saat içinde. Yürürlük 1.1.2027 (çıkarım).</p>
              </>)}
          </div>
          {/* v2.543 (P9 hazırlık): depolama ünitesi beyanı — eşikler mevzuattan (DUY m.22, m.81/A), hesap ilk depolamalı müşteriyle */}
          <div className="ayar">
            <div><div className="ayar-ad">Depolama ünitesi</div>
              <div className="ayar-aciklama">Tesisle bütünleşik ya da bağlı depolama ünitesi varsa gücünü, bağlantı şeklini ve kabul tarihini girin. 30 MW ve üzeri ünite ilişkili UEVÇB'yi dengeleme birimi yapar; emre amadelik eşiği kabulden itibaren ilk 5 yıl %85, sonra %80.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "depolama")}
              </div>
            <div className="ayar-kontrol">
              <div className="dugme-sira" style={{ alignItems: "flex-end", flexWrap: "wrap" }}>
                <label className="girdi-etiket">Depolama gücü (MW)
                  <input className="girdi" inputMode="decimal" style={{ width: 110 }} placeholder="ör. 12" value={df.guc} onChange={(e) => setDf({ ...df, guc: e.target.value.replace(/[^0-9.,]/g, "") })} /></label>
                <label className="girdi-etiket">Kapasite (MWh, isteğe bağlı)
                  <input className="girdi" inputMode="decimal" style={{ width: 120 }} placeholder="ör. 24" value={df.kap} onChange={(e) => setDf({ ...df, kap: e.target.value.replace(/[^0-9.,]/g, "") })} /></label>
                <label className="girdi-etiket">Bağlantı şekli (Depolama Yön. EK)
                  <Secici className="girdi" value={df.konf} aria-label="Bağlantı konfigürasyonu" onChange={(e) => setDf({ ...df, konf: e.target.value })}>
                    <option value="">beyan yok</option>{Object.entries(dep?.konfigurasyonlar ?? DEPOLAMA_KONF).map(([k, v]) => <option key={k} value={k}>{v.split(" — ")[0]}</option>)}</Secici></label>
                <label className="girdi-etiket">Depolama UEVÇB kodu
                  <input className="girdi" maxLength={32} placeholder="ayrı UEVÇB" value={df.uevcb} onChange={(e) => setDf({ ...df, uevcb: e.target.value })} /></label>
                <label className="girdi-etiket">Depolama kabul tarihi
                  <input className="girdi" type="date" value={df.kabul} onChange={(e) => setDf({ ...df, kabul: e.target.value })} /></label>
                <label className="ayar-onay" title="Üretimle bütünleşik depolama (7189 Ek-1 (e) satırı; EK-1c eşdeğerlik şartı aranmaz)">
                  <input type="checkbox" checked={df.but} onChange={(e) => setDf({ ...df, but: e.target.checked })} /> üretimle bütünleşik</label>
                <button className="dugme" onClick={() => depKaydet(false)}>Kaydet</button>
                {dep?.var && <button className="dugme" onClick={() => depKaydet(true)}>Beyanı kaldır</button>}
              </div>
              {depMesaj && <span className={`ayar-durum ${depMesaj.startsWith("Kaydedildi") ? "ok" : "hata"}`}>{depMesaj}</span>}
              {dep?.var && (
                <div className="t-ikincil" style={{ display: "grid", gap: 4 }}>
                  <span><span className={`rozet rozet-kucuk ${dep.dengeleme_birimi.yukumlu ? "rozet-uyari" : "rozet-ok"}`}>{dep.dengeleme_birimi.yukumlu ? "dengeleme birimi" : "dengeleme birimi değil"}</span> <span className="soluk">{dep.dengeleme_birimi.not}</span></span>
                  {dep.emre_amadelik && <span><span className={`rozet rozet-kucuk ${dep.emre_amadelik.oran != null ? "rozet-notr" : "rozet-uyari"}`}>{dep.emre_amadelik.oran != null ? `emre amadelik eşiği ${yuzdeTr(dep.emre_amadelik.oran * 100, 0)}` : "kabul tarihi yok"}</span> <span className="soluk">{dep.emre_amadelik.not} {dep.emre_amadelik.sonuc}</span></span>}
                  {dep.uevcb ? <span className="soluk">Depolama UEVÇB {dep.uevcb}. {dep.uevcb_notu}</span> : <span className="soluk">{dep.uevcb_notu}</span>}
                </div>)}
            </div>
            {ayrintiGovdesi(ayrinti, "depolama", <>
                <p><b>Dengeleme birimi:</b> DUY m.22(2)(ç) — işletmedeki elektriksel kurulu gücü 30 MW ve üzeri depolama ünitesi bulunan tesislerin ilişkili UEVÇB'leri dengeleme birimidir; m.22(4)(i) 30 MW altı muaf; m.22(4)(c) güneş tesisi talep ve onayla yük alma/yük atma yönünde dengeleme birimi olabilir. Eşik tesisin değil depolama ünitesinin gücüne bağlıdır. Yükümlüyseniz «Üretim programı sınırları»ndaki «Dengeleme birimi» işaretini açın.</p>
                <p><b>Emre amadelik:</b> DUY m.81/A(2)(b) — kabul tarihinden itibaren ilk beş yıl %85, sonraki yıllarda %80; (2)(a) EK-1 bağlantı şeklinde çalışabilir olmak. (3) Şart sağlanmayan uzlaştırma döneminde tesisten sisteme verilen enerjinin tamamı uzlaştırmada dikkate alınmaz (YEKDEM'e bedelsiz katkı); (4) veriş sıfırsa uygulanmaz; tespit fatura dönemi bazında. {dep?.emre_amadelik?.olcum_notu ?? "Oranın ölçüm yöntemi mevzuatta yazmıyor; PVQuant oran hesaplamaz."}</p>
                <p><b>Ayrı UEVÇB ve bağlantı şekli:</b> DUY m.21(8) depolama ünitesine bağlı ölçüm noktalarını ayrı UEVÇB altına kaydettirir; Depolama Yönetmeliği EK-1a/1b/1c/1ç ve EK-2 tek hat şemalarını, m.4(4) emre amadeliği «EK-1 şekline uygun çalışabilir olma» olarak tanımlar (RG 29.12.2025-33122, 1.1.2026).</p>
                <p><b>YEKDEM:</b> {dep?.yekdem_notu ?? "7189 sayılı CK Ek-1 (e) bütünleşik depolama fiyatı yalnız depolandıktan sonra sisteme verilen enerjiye uygulanır."}</p>
                <p><b>Uzlaştırma çözünürlüğü:</b> {dep?.smf_cozunurluk?.etiket ?? "Saatlik; 15 dakikalık geçiş tarihi belirsiz."}</p>
                <p><b>Sınır:</b> {dep?.not ?? "Hazırlık katmanı; hesap yok."}</p>
              </>)}
          </div>
          </Katla>
          {/* v2.513 (04 #14 kalan): UEVÇB kodu — KGÜP/EAK dosya adı ve toplayıcı portföyü KÜPST gruplaması bu koda bağlı; EPİAŞ'tan arama */}
          <div className="ayar">
            <div><div className="ayar-ad">UEVÇB kodu</div>
              <div className="ayar-aciklama">EPİAŞ'ın santralinizi uzlaştırmada tanıdığı birim kodu. Program dosyalarının adında ve toplayıcı portföyü hesaplarında kullanılır.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "uevcb")}
              </div>
            <div className="ayar-kontrol">
              <div className="dugme-sira" style={{ alignItems: "flex-end" }}>
                <label className="girdi-etiket">UEVÇB kodu (isteğe bağlı)
                  <input className="girdi" value={uevcb} maxLength={32} placeholder="örn. 40X000000000123A" onChange={(e) => setUevcb(e.target.value)} /></label>
                <button className="dugme" onClick={() => uevcbKaydet(uevcb)}>Kaydet</button>
              </div>
              <div className="dugme-sira" style={{ alignItems: "flex-end" }}>   {/* v2.541 (DK-267) */}
                <label className="girdi-etiket" title="Görevli tedarik şirketi ya da toplayıcının adı; UEVÇB kodu girilmemişse Portföy sayfasındaki KÜPST hesabı santralleri bu ada göre birimler">GTŞ / toplayıcı adı (UEVÇB kodu yoksa gruplama için)
                  <input className="girdi" value={gtsAdi} maxLength={64} placeholder="örn. ABC bölgesi GTŞ" onChange={(e) => setGtsAdi(e.target.value)} /></label>
                <button className="dugme" onClick={gtsAdiKaydet}>Kaydet</button>
              </div>
              <div className="dugme-sira" style={{ alignItems: "flex-end" }}>
                <label className="girdi-etiket">EPİAŞ'ta ara (kuruluş adı, en az 3 harf)
                  <input className="girdi" value={uevcbArama} minLength={3} placeholder="örn. Format Lab" onChange={(e) => setUevcbArama(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && uevcbArama.trim().length >= 3) uevcbAra(); }} /></label>
                <button className="dugme" disabled={uevcbArama.trim().length < 3} onClick={uevcbAra}>Ara</button>
              </div>
              {uevcbAday === "yok" && <span className="ayar-durum">Örnek kipte ya da EPİAŞ kimliği tanımlı değilken arama yapılamaz.</span>}
              {uevcbAday && uevcbAday !== "yok" && uevcbAday.kuruluslar.length === 0 && <span className="ayar-durum">Bu adla kuruluş bulunamadı ({sayiTr(uevcbAday.toplam_kurulus)} kuruluş tarandı).</span>}
              {uevcbAday && uevcbAday !== "yok" && uevcbAday.kuruluslar.map((k) => (
                <div key={String(k.kurulus_id)} style={{ display: "grid", gap: 6 }}>
                  <span className="soluk t-ikincil">{k.kurulus}</span>
                  {k.uevcbler.length === 0 && <span className="soluk">{k.hata ? `UEVÇB listesi alınamadı: ${k.hata}` : "UEVÇB kaydı yok"}</span>}
                  {k.uevcbler.map((u) => <button key={String(u.id)} className="dugme" style={{ display: "block", width: "100%", textAlign: "left" }} title="Bu UEVÇB'yi santrale kaydet" onClick={() => uevcbKaydet(u.eic ?? String(u.id))}><span className="mono">{u.eic ?? String(u.id)}</span>{u.name ? <span className="soluk"> · {u.name}</span> : null}</button>)}
                </div>))}
              {uevcbMesaj && <span className={`ayar-durum ${uevcbMesaj.startsWith("Kaydedildi") ? "ok" : "hata"}`}>{uevcbMesaj}</span>}
            </div>
            {ayrintiGovdesi(ayrinti, "uevcb", <>
                <p><b>Kısaltma:</b> uzlaştırmaya esas veriş-çekiş birimi.</p>
                <p><b>Nereden bulunur:</b> EPYS ya da TPYS kayıtlarınızdan; bilmiyorsanız EPİAŞ Şeffaflık Platformu'nda kuruluş adıyla arayıp listeden seçin (arama, PVQuant'ta EPİAŞ kimliği tanımlıysa çalışır).</p>
                <p><b>Neyi etkiler:</b> indirilen program ve EAK dosyalarının adı (KGUP_kod_gün_sürüm.csv, EAK_kod_gün.csv); dağıtıma bağlı lisanssız santrallerde sapma tutarı GTŞ ya da toplayıcının UEVÇB'si üzerinden gruplanır. Kod boşsa Portföy hesabı «GTŞ / toplayıcı adı»na göre birimler; ad da boşsa santral tek birim varsayılır ve etiketlenir. Boş bırakılırsa dosya adında kod yerine «UEVCB» yazılır.</p>
                <p><b>Ne zaman geçerli:</b> Kaydet'ten sonraki program dosyasında ve Portföy tablolarında.</p>
              </>)}
          </div>
          <div className="ayar">
            <div><div className="ayar-ad">Satış tarifesi</div>
              <div className="ayar-aciklama">Ürettiğiniz enerjinin satış fiyatı. Fatura özeti, yıllık gelir beklentisi ve lisanslı YEKDEM santralinde Doğruluk'taki YEKDEM kartında kullanılır; dengesizlik hesaplarını etkilemez.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "tarife")}
              </div>
            <div className="ayar-kontrol">
              {!tlAcik ? <p className="form-not satir-tam">{tarifeVar == null ? "Tarife bilgisi yükleniyor…" : tarifeVar ? `Tarife türü: ${TARIFE_TIP_AD[tarife.tip] ?? tarife.tip}.` : "Tarife tanımlı değil."} {TL_KAPALI_NOTU}</p> : <>
              <label className="girdi-etiket">Tarife tipi (isteğe bağlı)
                <Secici className="girdi" value={tarife.tip} onChange={(e) => setTarife({ ...tarife, tip: e.target.value as Tarife["tip"] })}>
                  <option value="sabit">sabit fiyat</option><option value="cok_zamanli">çok zamanlı (gündüz/puant/gece)</option><option value="ptf">piyasa (PTF) endeksli</option><option value="yekdem">YEKDEM (YEK destek fiyatı)</option>
                </Secici>
              </label>
              {tarife.tip === "sabit" &&
                <label className="girdi-etiket">Fiyat (TL/MWh)
                  <input className="girdi" style={{ width: 110 }} inputMode="decimal" placeholder="örn. 2.400" {...tarifeSayi("tl_mwh")} /></label>}
              {tarife.tip === "ptf" && <>
                <label className="girdi-etiket">Prim oranı (0,05 = %5)
                  <input className="girdi" style={{ width: 90 }} inputMode="decimal" placeholder="0,05" {...tarifeSayi("prim_oran")} /></label>
                <label className="girdi-etiket">Sabit ek (TL/MWh)
                  <input className="girdi" style={{ width: 110 }} inputMode="decimal" placeholder="0" {...tarifeSayi("sabit_ek_tl_mwh")} /></label></>}
              {tarife.tip === "cok_zamanli" && <>
                <label className="girdi-etiket">Gündüz 06–17 (TL/MWh)
                  <input className="girdi" style={{ width: 110 }} inputMode="decimal" {...tarifeSayi("gunduz_tl_mwh")} /></label>
                <label className="girdi-etiket">Puant 17–22 (TL/MWh)
                  <input className="girdi" style={{ width: 110 }} inputMode="decimal" {...tarifeSayi("puant_tl_mwh")} /></label>
                <label className="girdi-etiket">Gece 22–06 (TL/MWh)
                  <input className="girdi" style={{ width: 110 }} inputMode="decimal" {...tarifeSayi("gece_tl_mwh")} /></label></>}
              {tarife.tip === "yekdem" && <>
                <label className="girdi-etiket">Fiyat rejimi
                  <Secici className="girdi" value={tarife.rejim ?? "otomatik"} onChange={(e) => { setTarife({ ...tarife, rejim: e.target.value as Tarife["rejim"] }); setTarifeMesaj(null); }}>
                    <option value="otomatik">işletmeye giriş tarihinden (otomatik)</option><option value="cetvel1">Cetvel I (ABD senti, günlük kur)</option><option value="7189">7189 sayılı CK (TL, aylık ilan)</option>
                  </Secici></label>
                {rejimEtkin === "7189" && <>
                  <label className="girdi-etiket">Tesis tipi
                    <Secici className="girdi" value={tarife.tesis_tipi ?? "gunes"} onChange={(e) => { setTarife({ ...tarife, tesis_tipi: e.target.value as Tarife["tesis_tipi"] }); setTarifeMesaj(null); }}>
                      <option value="gunes">güneş</option><option value="gunes_depolamali">bütünleşik depolamalı güneş</option>
                    </Secici></label>
                  <div className="onay-grubu satir-tam">
                    <label className="ayar-onay" title="7189 sayılı CK Ek-1: yerli aksam kullanan tesise işletmeye girişten 5 yıl (depolamalı 10 yıl) ek fiyat; EPİAŞ ilanındaki yerli katkı satırı">
                      <input type="checkbox" checked={!!tarife.yerli_katki} onChange={(e) => { setTarife({ ...tarife, yerli_katki: e.target.checked }); setTarifeMesaj(null); }} /> Yerli katkı fiyatı uygulanıyor (işletmeye girişten 5 yıl)</label>
                  </div></>}
                {rejimEtkin === "cetvel1" && <>
                  <label className="girdi-etiket">YEK fiyatı (ABD senti/kWh; boşsa 13,3)
                    <input className="girdi" style={{ width: 100 }} inputMode="decimal" placeholder="13,3" {...tarifeSayi("usd_cent_kwh")} /></label>
                  <label className="girdi-etiket">Yerli katkı (ABD senti/kWh, isteğe bağlı)
                    <input className="girdi" style={{ width: 100 }} inputMode="decimal" placeholder="0" {...tarifeSayi("yerli_katki_usd_cent")} /></label>
                  <label className="girdi-etiket">Yedek kur (TL/USD, isteğe bağlı)
                    <input className="girdi" style={{ width: 90 }} inputMode="decimal" placeholder="TCMB kuru yoksa" {...tarifeSayi("kur_tl_usd")} /></label></>}
                {rejimEtkin == null && <>
                  <label className="girdi-etiket">YEK fiyatı (ABD senti/kWh)
                    <input className="girdi" style={{ width: 100 }} inputMode="decimal" placeholder="örn. 13,3" {...tarifeSayi("usd_cent_kwh")} /></label>
                  <label className="girdi-etiket">Kur (TL/USD)
                    <input className="girdi" style={{ width: 90 }} inputMode="decimal" {...tarifeSayi("kur_tl_usd")} /></label></>}
                <p className="form-not satir-tam">
                  {yk == null ? "Rejim ve bugünkü fiyat yükleniyor…"
                    : rejimEtkin == null ? "Rejim belirlenemedi: işletmeye giriş tarihini Takvim › Santral tarihleri'nde girin ya da rejimi seçin. O zamana kadar fiyat = YEK fiyatı × girdiğiniz kur."
                    : <>Rejim: {rejimEtkin === "cetvel1" ? "Cetvel I" : "7189 sayılı CK"} ({tarife.rejim === "cetvel1" || tarife.rejim === "7189" ? "seçildi" : yk.rejim.kaynak_turu === "hesaplanan" ? `işletmeye giriş ${yk.rejim.isletmeye_giris ? new Date(yk.rejim.isletmeye_giris).toLocaleDateString("tr-TR") : ""} tarihinden` : "belirsiz"}).
                      {" "}{yk.fiyat?.toplam_tl_mwh != null ? <>Bugünkü fiyat {sayiTr(yk.fiyat.toplam_tl_mwh, 0)} TL/MWh: {yk.fiyat.kaynak_etiket}{yk.fiyat.yerli_tl_mwh ? `; yerli katkı ${sayiTr(yk.fiyat.yerli_tl_mwh, 0)} TL/MWh dâhil` : ""}.</>
                        : yk.fiyat ? <>Bugün fiyat hesaplanamadı: {yk.fiyat.kaynak_etiket}.</> : "Kaydedince bugünkü fiyat burada görünür."}</>}
                </p></>}
              {yillikArtisNotu(tarife) && <p className="form-not satir-tam">{yillikArtisNotu(tarife)}</p>}
              <div className="satir-tam">
                <button className="dugme" onClick={tarifeKaydet}>Kaydet</button>
                <button className="dugme" onClick={() => api.tarifeAyarla(plantId, null).then(() => { setTarife({ tip: "sabit" }); setTarifeMetin({}); setTarifeMesaj("Kaldırıldı."); }).catch((e) => setTarifeMesaj(`Kaldırılamadı: ${String((e as Error).message ?? e)}`))}>Kaldır</button>
                {tarifeMesaj && <span className={`ayar-durum ${tarifeMesaj.startsWith("Kayded") || tarifeMesaj.startsWith("Kald") ? "ok" : "hata"}`}>{tarifeMesaj}</span>}
              </div></>}
            </div>
            {ayrintiGovdesi(ayrinti, "tarife", <>
                <p><b>Ne zaman değiştirilir:</b> satış sözleşmeniz ya da YEKDEM rejiminiz/yerli katkı durumunuz değiştiğinde. Tarife girilmemişse gelir alanları boş kalır; tahmin ve uzlaştırma etkilenmez. Lisanslı YEKDEM santralinde tarife YEKDEM seçilince Doğruluk sayfasında YEKDEM kartı (günlük fiyat, aylık ilan ve band, m.23(6) saatleri) açılır.</p>
                <ul>
                  <li><b>Sabit fiyat:</b> her saat aynı TL/MWh (0–100.000).</li>
                  <li><b>Çok zamanlı:</b> gündüz 06–17, puant 17–22, gece 22–06 (Türkiye saati) için ayrı TL/MWh.</li>
                  <li><b>Piyasa endeksli:</b> gün öncesi piyasa takas fiyatı (PTF) × (1 + prim oranı) + sabit ek; prim oranı −0,5 ile 1,0 arasında (0,05 = %5).</li>
                  <li><b>YEKDEM:</b> iki fiyat rejimi vardır ve işletmeye giriş tarihinden belirlenir (30.6.2021'e kadar Cetvel I, 1.7.2021–31.12.2030 arası 7189 sayılı CK). Cetvel I: YEK fiyatı (ABD senti/kWh, güneş 13,3) × enerjinin verildiği günün TCMB döviz alış kuru (tatil ve hafta sonunda önceki iş günü kuru); yerli katkı işletmeye girişten 5 yıl. 7189: EPİAŞ'ın her ay ilan ettiği TL fiyatı (+ yerli katkı, 5 yıl); ilan edilmemiş ay için önceki ayın fiyatı. Girdiğiniz kur yalnız TCMB kuru bulunmadığında kullanılır.</li>
                </ul>
                <p><b>Ne zaman geçerli:</b> Kaydet'ten sonraki rapor ve beklenti hesaplarında; «Kaldır» tarifeyi siler.</p>
              </>)}
          </div>
          </div>
          <Katla className="ayar-gelismis form-tam" ozet="İşletme ayarları" not="üretim programı sınırları, bakım pencereleri, tarife ve bütçe">
          <div className="ayar">
            <div><div className="ayar-ad">İşletme ayarları</div>
              <div className="ayar-aciklama">Üretim programı sınırları ve piyasa varsayımları, performans hedefleri, bakım ve temizlik, veri güncelliği, risk kayıtları. Boş alanlarda AC sınırı ve varsayılan kurallar geçerlidir.</div>
              {ayrintiDugmesi(ayrinti, setAyrinti, "program")}
              </div>
            <div className="ayar-kontrol">
              <div className="form-izgara form-program">
                {/* 08.11 inceleme II (faz 1): alanlar beş gruba ayrıldı — anahtarlar, doğrulama ve hesaplar değişmedi */}
                <div className="form-tam ayar-grup">Üretim programı ve piyasa</div>
                <label className="girdi-etiket">Verilebilecek en yüksek güç (EAK), kW
                  <input className="girdi" inputMode="numeric" placeholder="boşsa AC sınırı" value={eakKw} onChange={(e) => dokun("eak_kw", setEakKw)(e.target.value)} /></label>
                <label className="girdi-etiket">Geçici kısıt (kW, isteğe bağlı)
                  <input className="girdi" inputMode="numeric" placeholder="ör. 8.000" value={gecKw} onChange={(e) => dokun("gecici", setGecKw)(e.target.value)} /></label>
                <label className="girdi-etiket">Kısıt bitişi (bitiş günü dâhil)
                  <input className="girdi" type="date" value={gecBitis} onChange={(e) => dokun("gecici", setGecBitis)(e.target.value)} /></label>
                <label className="girdi-etiket">Piyasa pozisyonu
                  <Secici className="girdi" value={pozKaynak ?? "program"} onChange={(e) => dokun("pozisyon", setPozKaynak)(e.target.value as "program" | "uretim" | "sabit")} aria-label="Piyasa pozisyonu kaynağı">
                    <option value="program">programa eşit satış</option>
                    <option value="uretim">üretildiği kadar satış</option>
                    <option value="sabit">sabit miktar (baz yük)</option>
                  </Secici></label>
                {pozKaynak === "sabit" && (
                  <label className="girdi-etiket">Sabit satış (MWh/saat)
                    <input className="girdi" inputMode="decimal" placeholder="ör. 2,5" value={pozSabit} onChange={(e) => dokun("pozisyon", setPozSabit)(e.target.value)} /></label>)}
                <div className="form-tam ayar-grup">Performans ve üretim hedefleri</div>
                <label className="girdi-etiket">Yıllık üretim bütçesi (MWh, isteğe bağlı)
                  <input className="girdi" inputMode="decimal" placeholder="ör. 24.000" value={butceMwh} onChange={(e) => dokun("butce", setButceMwh)(e.target.value.replace(/[^0-9.,]/g, ""))} /></label>
                <label className="girdi-etiket" title="Tasarım raporu ya da O&M sözleşmesindeki performans oranı (%50–95). Girilmezse beklenen üretim santralın kendi son 12 ay ölçülen PR'ına göre hesaplanır ve EPI kendi geçmişine göre okunur.">Referans performans oranı (%, isteğe bağlı)
                  <input className="girdi" inputMode="decimal" placeholder="ör. 82" value={prRef} onChange={(e) => dokun("prRef", setPrRef)(e.target.value.replace(/[^0-9.,]/g, ""))} /></label>
                <label className="girdi-etiket">Kullanılabilirlik sözleşme eşiği (%, isteğe bağlı)
                  <input className="girdi" inputMode="decimal" placeholder="ör. 98" value={kullSoz} onChange={(e) => dokun("kullSoz", setKullSoz)(e.target.value.replace(/[^0-9.,]/g, ""))} /></label>
                <div className="form-tam ayar-grup">Bakım ve temizlik</div>
                <label className="girdi-etiket" title="Son modül temizliğinin tarihi. Girilirse kirlenme kaybı tahmininin temiz referansı bu tarihten sonraki açık günlere bağlanır (en az 3 açık gün gerekir).">Son temizlik tarihi (isteğe bağlı)
                  <input className="girdi" type="date" max={yerelGun(new Date(), bellekten.santralTz(plantId))} value={sonTemizlik} onChange={(e) => dokun("sonTemizlik", setSonTemizlik)(e.target.value)} /></label>
                {tlAcik && <label className="girdi-etiket" title="Santralın tamamı için BİR temizlik işleminin toplam bedeli (TL; modül başına değil). Kirlenme kaybı tahmini bu bedelle karşılaştırılır ve geri ödeme süresi gösterilir.">Santral temizlik maliyeti (TL, bir temizlik; isteğe bağlı)
                  <input className="girdi" inputMode="decimal" placeholder="ör. 45.000" value={temizlikTl} onChange={(e) => dokun("temizlik", setTemizlikTl)(e.target.value.replace(/[^0-9.,]/g, ""))} /></label>}   {/* R4 (O-1): tutar girdisi izleyicide çizilmez; sunucu da alanı düşer */}
                {/* v2.608 (Faz 5 F5-E) aşamalı açılım: seyrek değişen alanlar katlı; aynı Kaydet hepsini yazar, alanlar DOM'da */}
                <Katla className="form-tam" ozet="Gelişmiş alanlar" not="dengeleme birimi ve istisnalar, veri güncelliği, risk ve arıza kayıtları">
                  <div className="form-izgara" style={{ marginTop: 0 }}>
                    <div className="form-tam ayar-grup">Dengeleme ve istisnalar</div>
                    <div className="onay-grubu form-tam">
                      <label className="ayar-onay" title="Yalnız dengeleme güç piyasasındaki dengeleme birimleri için; ardışık saatler arasında 200 MWh ve üzeri farkta 15 dakikalık program satırları (DUY m.69(3)). Güneş santralleri varsayılan olarak dengeleme birimi değildir.">
                        <input type="checkbox" checked={dengelemeBirimi} onChange={(e) => dokun("dengeleme_birimi", setDengelemeBirimi)(e.target.checked)} /> Dengeleme birimi (15 dakikalık program satırları)</label>
                      {seg?.segment === "lisanssiz_iletim" && (   /* v2.510 (Ç3): yalnız iletime bağlı lisanssız segmentte anlamlı (Karar 14907 Md.5) */
                        <label className="ayar-onay" title="Tesis Lisanssız Elektrik Üretim Yönetmeliği m.5(1) (ç), (d) ya da (e) bendi kapsamındaysa (şebekeye enerji vermeyen öz tüketim tesisi, verimli kojenerasyon, mikrokojenerasyon) EPDK Karar 14907 Md.5 gereği 1.11.2026'dan itibaren KGÜP sapma tutarı uygulanmaz; uzlaştırma kartları bu saatlerde KÜPST'yi 0 gösterir.">
                          <input type="checkbox" checked={!!luyIstisna} onChange={(e) => dokun("luy", setLuyIstisna)(e.target.checked)} /> LÜY m.5(1) (ç)/(d)/(e) kapsamında (KÜPST uygulanmaz)</label>)}
                    </div>
                    <div className="form-tam ayar-grup">Veri güncelliği</div>
                    <label className="girdi-etiket" title="SCADA ya da sayaç dosyasını kaç günde bir yüklediğiniz (1–90). Veri kaynakları kartında yükleme, bu sürenin iki katından eskiyse uyarı alır; girilmezse 30 gün.">Dosya yükleme sıklığı (gün, isteğe bağlı)
                      <input className="girdi" inputMode="numeric" style={{ width: 110 }} placeholder="ör. 7" value={dosyaSiklik} onChange={(e) => dokun("dosyaSiklik", setDosyaSiklik)(e.target.value.replace(/[^0-9]/g, ""))} /></label>
                    <div className="form-tam ayar-grup">Risk ve arıza kayıtları</div>
                    <label className="girdi-etiket">Teminat risk katsayısı (isteğe bağlı)
                      <input className="girdi" inputMode="decimal" placeholder="ör. 1,5" value={teminatKat} onChange={(e) => dokun("teminat", setTeminatKat)(e.target.value.replace(/[^0-9.,]/g, ""))} /></label>
                    <label className="girdi-etiket">Bu ay arıza kaydı (adet; Olay kaydı sayfası varsa oradan sayılır)
                      <input className="girdi" inputMode="numeric" placeholder="0" value={arizaAy} onChange={(e) => dokun("ariza", setArizaAy)(e.target.value.replace(/[^0-9]/g, ""))} /></label>
                  </div>
                </Katla>
                <div className="form-tam satir-tam">
                  <button className="dugme" onClick={eakKaydet}>Ayarları kaydet</button>
                  {eakMesaj && <span className={`ayar-durum ${eakMesaj.startsWith("Kayded") ? "ok" : "hata"}`}>{eakMesaj}</span>}
                </div>
              </div>
            </div>
            {ayrintiGovdesi(ayrinti, "program", <>
                <ul>
                  <li className="ayar-grup-li"><b>Üretim programı ve piyasa</b></li>
                  <li><b>Verilebilecek en yüksek güç (EAK):</b> mevzuattaki adıyla emre amade kapasite; santralin o gün sisteme verebileceği en yüksek güç. Program hiçbir saatte bunu aşmaz. Boşsa AC sınırı, o da yoksa kurulu güç kullanılır; üst sınır kurulu güçtür.</li>
                  <li><b>Geçici kısıt ve bitişi:</b> bakım ya da arıza süresince EAK yerine geçer; bitiş günü dâhil o güne kadar geçerlidir, sonra kendiliğinden kalkar.</li>
                  <li><b>Piyasa pozisyonu:</b> Doğruluk sayfasındaki uzlaştırma hesabında dengesizliğin tabanı. Satışınız programa eşitse «programa eşit satış» (varsayılan); üretim olduğu gibi satılıyorsa (ikili anlaşma, dengesizlik alıcıda) «üretildiği kadar satış»; her saat sabit miktar satıyorsanız «sabit miktar» ve MWh/saat değeri. Sapma tutarı her durumda programa göre hesaplanır.</li>
                  <li className="ayar-grup-li"><b>Performans ve üretim hedefleri</b></li>
                  <li><b>Yıllık üretim bütçesi:</b> finansal modelinizdeki yıllık üretim (MWh). Girilirse Aylık beklenti sayfasındaki «Yıl yıl P-değerleri» kartı tamamlanmış yılların ve cari yılın gerçekleşenini bütçeye oranlar (hava düzeltmesiz). Girilmezse kıyas yalnız P50/P90'a göredir.</li>
                  <li><b>Referans performans oranı:</b> tasarım raporu ya da O&M sözleşmesindeki performans oranı (%50–95). Girilirse Aylık beklenti sayfasındaki «Beklenen üretim (ölçülen hava) ve EPI» kartı beklenen üretimi bu orana göre hesaplar ve EPI tasarıma göre okunur. Girilmezse santralın kendi son 12 ay ölçülen PR'ı kullanılır; EPI o zaman kendi geçmişine göre okunur, kart bunu söyler.</li>
                  <li><b>Kullanılabilirlik sözleşme eşiği:</b> O&amp;M sözleşmenizdeki kullanılabilirlik eşiği (ör. %98). Girilirse Santral bilgileri kartı, son 30 günün teknik kullanılabilirliği bu eşiğin altında kaldığında açığı enerji ve satış fiyatıyla TL olarak gösterir. Sözleşmenizdeki tanım, istisna listesi ve tazmin formülü farklı olabilir; bu değer kıyas tabanıdır, alacak değildir. Alarm kurallarındaki «Kullanılabilirlik (%)» eşiği ayrıdır: o uyarı üretir, bu açığı hesaplar.</li>
                  <li className="ayar-grup-li"><b>Bakım ve temizlik</b></li>
                  <li><b>Son temizlik tarihi:</b> son modül temizliğinin günü. Kirlenme kaybı tahmininin «temiz referans» PR'ı bu tarihten sonraki açık günlerden alınır (en az 3 açık gün); yoksa 90 günlük pencerenin kantili kullanılır ve kart bunu söyler.</li>
                  <li><b>Santral temizlik maliyeti:</b> santralın tamamı için bir temizlik işleminin toplam bedeli (TL; modül başına değil). Kirlenme ve ölçüm tutarlılığı kartındaki kayıp tahminiyle karşılaştırılır: son 30 günün tahmini kaybı maliyeti karşılıyorsa ve geri ödeme süresi kısaysa temizlik ekonomiktir. Tahmin yalnız «modüller kirleniyor olabilir» ya da «sensör ve modüller birlikte» yorumunda karar tahminidir; sensör şüphesinde askıya alınır.</li>
                  <li className="ayar-grup-li"><b>Gelişmiş alanlar</b> (katlı; dengeleme ve istisnalar, veri güncelliği, risk ve arıza kayıtları)</li>
                  <li><b>Dengeleme birimi:</b> yalnız dengeleme güç piyasasına katılan dengeleme birimleri için. Ardışık iki saat arasında 200 MWh ve üzeri fark olduğunda program 15 dakikalık satırlarla üretilir (DUY m.69(3)). Güneş santralleri varsayılan olarak dengeleme birimi değildir; genellikle kapalı kalır.</li>
                  <li><b>Dosya yükleme sıklığı:</b> SCADA ya da sayaç dosyasını kaç günde bir yüklediğiniz. Veri kaynakları kartı yüklemeyi bu sürenin iki katından eskiyse «yükleme N günden eski» diye uyarır; girilmezse 30 gün.</li>
                  <li><b>Teminat risk katsayısı:</b> EPİAŞ dengesizlik teminatı formülündeki katsayı (3 ayın en yüksek aylık negatif dengesizlik miktarı × 12 aylık ortalama SMF × katsayı). Değeri Teminat Usul ve Esasları kaynağında yer almıyor; EPYS'deki teminat hesabınızdan alıp girin. Girilmezse Doğruluk'taki teminat göstergesi tutar vermez.</li>
                  <li><b>Bu ay arıza kaydı:</b> EPİAŞ'a bildirdiğiniz aylık arıza sayısı. Olay kaydı sayfasına girilen arıza olayları otomatik sayılır; bu alan yedektir, ikisinin büyüğü kullanılır. Kural tablosundaki eşikte (30 kayıt) sapma tutarı fiyat katsayısı yükselir; «Arıza sayacı eşiğe yaklaştı» alarmı bu sayıyı izler.</li>
                </ul>
                <p><b>Ne zaman geçerli:</b> Kaydet'ten sonraki program dosyasında, uzlaştırma hesaplarında ve ilgili kartlarda (kirlenme, veri kaynakları, aylık beklenti).</p>
              </>)}
          </div>
          </Katla>
          {/* v2.608 (Faz 5 F5-E) aşamalı açılım: tahmin fiziğinin terimleri kart düzeyinde katlı — piyasa kimliği, tarife, işletme ve alarm satırları açık kalır */}
          <Katla className="ayar-gelismis" ozet="Gelişmiş ayarlar" not="fiziksel model terimleri; varsayılanlar çoğu santral için yeterlidir">
            <div className="ayar">
              <div><div className="ayar-ad">Fiziksel model terimleri</div>
                <div className="ayar-aciklama">Tahminde ışınım ve panel kayıplarının hesaplanma biçimi. Seçim 7 günlük önizlemede gösterilir; «Uygula» ile kaydedilir ve sonraki tahminlerde geçerli olur.</div>
                {ayrintiDugmesi(ayrinti, setAyrinti, "fizik")}
                </div>
              <div className="ayar-kontrol">
                {ft ? <>
                  {(["iam_model", "spectral_model", "soiling_model", "kar_model"] as const).map((k) => (
                    <label key={k} className="girdi-etiket" title={ft.not[k] ?? ""}>{ft.etiket[k]}
                      <Secici className="girdi" value={ftSon[k] ?? ft[k]} onChange={(e) => ftDegistir(k, e.target.value)}>
                        {/* v2.368 (bulgu 7 kararı): yöntem adları sektörün adlarıdır,
                            çevrilmez — ama ÖZEL AD yazımıyla basılır (imla, çeviri
                            değil); ne yaptıkları title ipucunda anlatılır. */}
                        {ft.secenekler[k].map((sc) => <option key={sc} value={sc}>{sc === "none" ? "kapalı" : "açık" + (ft.secenekler[k].length > 2 ? ` (${YONTEM_ADI[sc] ?? sc.replace("_", " ")})` : "")}</option>)}
                      </Secici>
                    </label>))}
                  {(ftSon.soiling_model ?? ft.soiling_model) !== "none" && (Object.keys(FT_SAYISAL) as (keyof typeof FT_SAYISAL)[]).map((k) => (   /* v2.641 (02B-B10): kirlenme açıkken sayısal terimler; boş = sunucu varsayılanı; Türkçe ondalık okunur; önizleme alan terk edilince */
                    <label key={`${k}-${ft[k] ?? ""}`} className="girdi-etiket" title={FT_SAYISAL[k].ipucu}>{FT_SAYISAL[k].etiket} <span className="soluk">({FT_SAYISAL[k].aralik})</span>
                      <input className="girdi" inputMode="decimal" placeholder={FT_SAYISAL[k].ornek} defaultValue={ft[k] != null ? String(ft[k]).replace(".", ",") : ""} aria-label={FT_SAYISAL[k].etiket}
                        onBlur={(e) => { const ham = e.target.value.trim(); if (ham === "") return; const v = sayiOkuTr(ham); if (v === null) { setFtMesaj(`${FT_SAYISAL[k].etiket}: sayı olmalı (${FT_SAYISAL[k].aralik}).`); return; } ftDegistir(k, String(v)); }} />
                    </label>))}
                  {ftOn && <div className="ayar-panel">
                    <span>Önizleme (7 gün, yalnız fiziksel model): <b>{ftOn.toplam_fark_pct == null ? "—" : yuzdeTr(ftOn.toplam_fark_pct, 2)}</b> enerji farkı ({sayiTr(ftOn.toplam_mevcut_kwh / 1000, 1)} → {sayiTr(ftOn.toplam_aday_kwh / 1000, 1)} MWh)</span>
                    {!ftOn.nem_var && <span className="soluk">nem verisi yok; spektral düzeltme etkisiz</span>}
                    {!ftOn.kar_var && <span className="soluk">kar verisi yok; kar örtüsü etkisiz</span>}
                    <button className="dugme" onClick={() => { if (Object.keys(ftSon).length > 0) ftUygula(ftSon); }}>Uygula{Object.keys(ftSon).length > 1 ? ` (${Object.keys(ftSon).length} terim)` : ""}</button>
                  </div>}
                  {ftMesaj && <span className={`ayar-durum ${ftMesaj.startsWith("Kayded") ? "ok" : "hata"}`}>{ftMesaj}</span>}
                </> : <span className="ayar-durum">—</span>}
              </div>
              {ayrintiGovdesi(ayrinti, "fizik", <>
                  <ul>
                    <li><b>Geliş açısı kaybı:</b> cam yüzeyinden yansıma kaybı. Fiziksel: cam fiziğinden hesap; ASHRAE: tek katsayılı basit eğri; Martin–Ruiz: ölçüme dayalı deneysel eğri.</li>
                    <li><b>Spektral düzeltme (First Solar):</b> hava kütlesi ve nemle spektrum düzeltmesi; nem verisi gerekir, hava kaynağında nem yoksa etkisizdir.</li>
                    <li><b>Kirlenme (Kimber):</b> yağmurla sıfırlanan birikimli toz kaybı; yağış verisiyle çalışır.</li>
                    <li><b>Kar örtüsü (NREL):</b> kar örtüsünün kayarak erime modeli; kar yağışı verisi gerekir, kaynakta yoksa etkisizdir.</li>
                  </ul>
                  <p><b>Ne zaman değiştirilir:</b> gerçekleşen üretimle tahmin arasında mevsimsel ya da sabah-akşam saatlerine özgü sapma görüyorsanız; önizlemedeki 7 günlük enerji farkını inceleyip uygulayın.</p>
                </>)}
            </div>
          </Katla>
          </fieldset>
        </Kart>
      </div>
      </section>
      <section className="bolum" ref={altRef}>
      {/* 08.12.2026 M2 (Adaptif Meteoroloji): hava verisi kaynakları — son kalibrasyonun kaynak bilgisi (istenen → gerçekleşen, kapsama, geri dönüş,
          atıf) ve bileşen başına (ışınım / sıcaklık / rüzgar) otomatik ya da elle kaynak seçimiyle kalibrasyonu çalıştırma. Elle seçilen kaynak
          kapsamıyorsa başka kaynak konmaz (sunucu 'atlandi' + sebep). Kabul şartları, formül ve eşikler değişmez. Üstünlük iddiası yok. */}
      <Kart baslik="Hava verisi kaynakları" bilgi="Kalibrasyonda kullanılan geçmiş ışınım, sıcaklık ve rüzgar verisinin kaynağı. Otomatik seçim bugünkü sırayı izler; elle seçilen kaynak dönemi kapsamıyorsa yerine başka kaynak konmaz, kalibrasyon yapılmaz."
        sag={kalOz?.meteo?.kunye ? <span className="cip"><Meta items={[`ışınım: ${kunyeSatirlari(kalOz.meteo, mkay?.kaynaklar ?? [])[0]?.gerceklesen ?? "—"}`, kalOz.pencere?.sinif === "tarihsel" ? "geçmiş dönem" : "işletme dönemi"]} /></span>
          : <span className="cip">{kalOz === undefined ? "yükleniyor" : "kaynak bilgisi yok"}</span>}>
        {(() => { const o = oneriMetni(oneri === undefined ? null : oneri, mkay?.kaynaklar ?? []); const ky = mkay?.kaynaklar ?? []; const bolge = lit?.bolge ?? oneri?.bolge ?? null; return (
          <>
            {/* 10.12 M5: iki kanıt kaynağı AYRI satırlarda — literatür (atlas) ve santrale özgü ampirik (M4); birleştirme/sıralama yok */}
            <dl className="kunye" style={{ margin: "0 0 10px" }}>
              <div><dt>Bölge</dt><dd>{lit === undefined && oneri === undefined ? <span className="kunye-not">yükleniyor</span> : <>{bolge ? `${bolge} (yaklaşık)` : "belirlenemedi"}{lit?.bolge_sinirlamasi ? <span className="kunye-not"> · {lit.bolge_sinirlamasi}</span> : null}</>}</dd></div>
              <div><dt>Literatür temelli öneri</dt><dd>{lit === undefined ? <span className="kunye-not">yükleniyor</span> : <>{literaturOzeti(lit, ky)}{lit?.yuklendi ? <span className="kunye-not"> · {lit.atlas_adi ?? `Türkiye Meteoroloji Atlası v${lit.atlas_surum}`}</span> : null}</>}</dd></div>
              <div><dt>Santrale özgü performans kanıtı</dt><dd>{oneri === undefined ? <span className="kunye-not">yükleniyor</span> : <>{o.metin}{oneri?.kapsam ? <span className="kunye-not"> · kapsam: {oneri.kapsam}</span> : null}</>}</dd></div>
            </dl>
            <Katla ozet="Bilimsel dayanaklar ve sınırlamalar" not={lit?.yuklendi ? `${lit.atlas_adi ?? "Türkiye Meteoroloji Atlası"} · ${lit.atlas_tarih ?? ""}` : "literatür katmanı yok"}>
              {lit?.yuklendi ? (
                <>
                  <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>{lit.aciklama}</p>
                  <table className="veri" aria-label="Literatür temelli öneri dayanakları">
                    <thead><tr><th>Veri</th><th>Önerilen</th><th>Kanıt kaynağı</th><th>Bilimsel kanıt düzeyi</th><th>Bağımsız kanıt sayısı</th><th>Gerekçe</th></tr></thead>
                    <tbody>{literaturSatirlari(lit, ky).map((r) => (
                      <tr key={r.bilesen}><td>{r.bilesen}</td><td>{r.onerilen}{r.kullanilabilir === false ? <span className="kunye-not"> · bu ortamda kullanılamıyor</span> : null}</td><td>{r.kanitKaynagi}</td><td>{r.guven}</td><td className="mono">{r.n}</td><td className="soluk">{r.sebep}</td></tr>))}
                    </tbody>
                  </table>
                  <ul className="tanim-listesi" style={{ margin: "8px 0 0" }}>
                    {literaturSatirlari(lit, ky).flatMap((r) => [
                      ...r.kisitlar.map((k, i) => <li key={`${r.bilesen}-k${i}`} className="soluk t-ikincil">{r.bilesen}: {k}</li>),
                      ...r.atiflar.map((a, i) => <li key={`${r.bilesen}-a${i}`} className="t-ikincil">{r.bilesen} · {a.url ? <a href={a.url} target="_blank" rel="noopener noreferrer">{a.metin}</a> : a.metin}{a.dogrulandi ? "" : " (atıf içeriği doğrulanamadı)"}</li>),
                    ])}
                  </ul>
                  <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>Santrale özgü performans kanıtı (karşılaştırma deneyleri) ayrı satırda gösterilir; iki kanıt kaynağı birleştirilmez ve sıralanmaz. Atlas sürümü {lit.atlas_surum}{lit.atlas_sha256 ? ` · sağlama ${lit.atlas_sha256.slice(0, 12)}` : ""}.</p>
                </>
              ) : <p className="soluk" style={{ margin: 0 }}>{lit === undefined ? "yükleniyor" : literaturOzeti(lit, ky)}</p>}
            </Katla>
          </>); })()}
        {/* 13.12 K-3 (onboarding kalibrasyon mimarisi): tarihsel (geçmiş dönem, dış meteo zinciri) ile operasyonel (işletme dönemi, kendi NWP) pencere
            AYRI gösterilir; «işletme dönemi ölçümü» yalnız ÖRNEKLEM ilerlemesidir — Mod B kaydı ayrıca holdout ve tavan kapılarına bağlıdır; uygunluk ya da
            doğruluk iddiası yok, kalibrasyon mantığı/eşik değişmez. Kayıt yoksa da görünür (yeni müşteri ilk günden). */}
        <dl className="kunye" style={{ margin: "0 0 10px" }} aria-label="Kalibrasyon penceresi">
          <div><dt>Son kalibrasyon penceresi</dt><dd>{kalOz === undefined ? <span className="kunye-not">yükleniyor</span>
            : kalOz === null ? <>aktif kalibrasyon kaydı yok<span className="kunye-not"> · tahmin kalibrasyonsuz (Mod A) servis edilir</span></>
            : kalOz.pencere?.sinif ? <>{pencereEtiketi(kalOz.pencere.sinif)}{kalOz.pencere.meteo_kaynak ? <span className="kunye-not"> · kaynak: {kalOz.pencere.meteo_kaynak}</span> : null}</>
            : <>{kalOz.mode}<span className="kunye-not"> · eski kayıt, pencere sınıfı yazılmamış</span></>}</dd></div>
          <div><dt>İşletme dönemi ölçümü</dt><dd>{pencereDurumu === undefined ? <span className="kunye-not">yükleniyor</span>
            : !pencereDurumu || pencereDurumu.hata ? <>—<span className="kunye-not"> · hesaplanamadı</span></>
            : <>{sayiTr(pencereDurumu.n_gunduz_operasyonel ?? 0)} / {sayiTr(pencereDurumu.asgari_gunduz_saat ?? 0)} temiz gündüz saati
              <span className="kunye-not"> · hava tahmini arşivi başlangıcı {pencereDurumu.kesim_utc ? gunKisa(pencereDurumu.kesim_utc.replace(" ", "T")) : "—"} sonrası · {pencereDurumu.orneklem_tamam ? "asgari örneklem tamam" : "örneklem birikiyor"} · uygunluk iddiası değil (örneklem dışı doğrulama ve tavan kapıları ayrı)</span></>}</dd></div>
          <div><dt>Otomatik pencere seçimi</dt><dd>{pencereDurumu === undefined ? <span className="kunye-not">yükleniyor</span>
            : !pencereDurumu || pencereDurumu.hata ? "—"
            : <>{pencereDurumu.sinif_otomatik ? pencereEtiketi(pencereDurumu.sinif_otomatik) : "—"}{pencereDurumu.kesim_oncesi_olcum ? <span className="kunye-not"> · kesim öncesi geçmiş ölçüm var</span> : <span className="kunye-not"> · kesim öncesi ölçüm yok</span>}</>}</dd></div>
        </dl>
        {kalOz?.meteo ? (
          <>
            <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>Son kalibrasyon {kalOz.tarih ? gunKisa(kalOz.tarih) : "—"} · {kalOz.meteo.uygulandi ? "seçilen kaynaklar uygulandı" : `uygulanmadı: ${kalOz.meteo.neden ?? "—"}`}</p>
            <table className="veri" aria-label="Son kalibrasyonun hava verisi kaynakları">
              <thead><tr><th>Veri</th><th>İstenen</th><th>Kullanılan</th><th>Kapsama</th><th>Deneme sırası</th></tr></thead>
              <tbody>{kunyeSatirlari(kalOz.meteo, mkay?.kaynaklar ?? []).map((r) => (
                <tr key={r.bilesen}><td>{r.bilesen}</td><td>{r.istenen}</td><td>{r.gerceklesen}</td><td className="mono">{r.kapsama}</td><td className="soluk">{r.adimlar}</td></tr>))}
              </tbody>
            </table>
            {atiflar(kalOz.meteo, mkay?.kaynaklar ?? []).length > 0 && <p className="soluk t-ikincil" style={{ margin: "8px 0 0" }}>Kaynak ve lisans: {atiflar(kalOz.meteo, mkay?.kaynaklar ?? []).join(" · ")}. Veriler PVQuant tarafından işlenmiştir.</p>}
          </>
        ) : kalOz === undefined ? <YerTutucu yukseklik={72} /> : <p className="soluk" style={{ margin: 0 }}>Bu santral için kaynak bilgisi taşıyan bir kalibrasyon kaydı yok; bir sonraki kalibrasyon kaynakları kayda yazar.</p>}
        <div style={{ marginTop: 12 }}>
        <fieldset className="rol-alan" disabled={!yazabilir}>
          {!yazabilir && <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>İzleyici rolü: kaynak seçimi ve kalibrasyon salt okunur.</p>}
          <Katla ozet="Kaynak seçimi ve kalibrasyonu çalıştır" not={mkay === null ? "kaynak kaydı alınamadı" : undefined}>
            {mkay ? (
              <>
                <div className="girdi-satir" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 10 }}>
                  {(["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => (
                    <label key={b} className="girdi-etiket">{BILESEN_ETIKETI[b]}
                      <Secici className="girdi" value={plan[b]} aria-label={`${BILESEN_ETIKETI[b]} kaynağı`} onChange={(e) => { setPlan({ ...plan, [b]: e.target.value }); setOnayAdimi(false); setKalSonuc(null); }}>
                        <option value="otomatik">{onerilenMi(lit, b, "otomatik") ? "Otomatik — Önerilen" : "Otomatik"} ({mkay.otomatik_sira[b].map((k) => mkay.kaynaklar.find((x) => x.anahtar === k)?.ad.split(" (")[0] ?? k).join(" → ")})</option>
                        {secenekler(mkay.kaynaklar, b).map((o) => <option key={o.anahtar} value={o.anahtar} disabled={o.pasif}>{o.ad}{onerilenMi(lit, b, o.anahtar) ? " — Önerilen" : ""}{o.pasif ? ` — ${o.neden ?? "kullanılamaz"}` : ""}</option>)}
                      </Secici></label>))}
                  <label className="girdi-etiket">Dönem
                    <Secici className="girdi" value={donem} aria-label="Kalibrasyon dönemi" onChange={(e) => { setDonem(e.target.value as typeof donem); setOnayAdimi(false); }}>
                      <option value="otomatik">otomatik</option><option value="operasyonel">işletme dönemi (kendi arşivi)</option><option value="tarihsel">geçmiş dönem (dış kaynaklar)</option>
                    </Secici></label>
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 8 }}>   {/* 10.12 M5: yalnız bekleyen seçim; kayıt/kalibrasyon/dış istek yok */}
                  <button type="button" className="dugme" disabled={!lit?.yuklendi || planEsitMi(plan, literaturPlani(lit)) || kalKosuyor} onClick={() => { setPlan(literaturPlani(lit)); setOnayAdimi(false); setKalSonuc(null); }}>Önerilen kaynakları seç</button>
                  <button type="button" className="dugme" disabled={planOtomatikMi(plan) || kalKosuyor} onClick={() => { setPlan(PLAN_OTOMATIK); setOnayAdimi(false); setKalSonuc(null); }}>Otomatik seçime dön</button>
                  <button type="button" className="dugme" disabled={tercih === undefined || tercihEsit || planHatalari.length > 0 || kalKosuyor} onClick={() => tercihKaydet(false)} title="Kayıtlı tercih aylık otomatik kalibrasyonda da kullanılır">Tercih olarak kaydet</button>
                  {(tercih?.plan || (tercih?.pencere && tercih.pencere !== "otomatik")) && <button type="button" className="dugme" disabled={kalKosuyor} onClick={() => tercihKaydet(true)}>Kayıtlı tercihi sil (otomatik)</button>}
                  <span className="soluk t-ikincil">Kaydetmeden yapılan seçim yalnız bu ekranda bekler; kalibrasyon ayrıca onaylanır.</span>
                </div>
                {/* M6 (16.12): şeffaflık — önerilen (literatür) · kayıtlı tercih · son kalibrasyonda gerçekten kullanılan (üçü ayrı kaynaktan okunur) */}
                <p className="soluk t-ikincil" style={{ margin: "6px 0 0" }} aria-label="Kaynak seçimi şeffaflığı">
                  Önerilen: {lit?.yuklendi ? planOzeti(literaturPlani(lit), mkay.kaynaklar) : "literatür katmanı kapalı — otomatik"} ·
                  Kayıtlı tercih: {tercih === undefined ? "…" : tercih?.plan ? `${planOzeti(tercih.plan, mkay.kaynaklar)} (dönem ${tercih.pencere})` : tercih?.pencere && tercih.pencere !== "otomatik" ? `otomatik kaynaklar, dönem ${tercih.pencere}` : "yok (otomatik)"} ·
                  Son kalibrasyonda kullanılan: {kalOz?.meteo?.kunye?.bilesenler ? (["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => `${BILESEN_ETIKETI[b].toLocaleLowerCase("tr")} ${kalOz.meteo?.kunye?.bilesenler?.[b]?.kaynak ?? "—"}`).join(", ") : "kayıt yok"}
                  {tercihDurum && <span role="status" style={{ marginLeft: 8 }}>{tercihDurum}</span>}
                </p>
                {planHatalari.length > 0 && <ul className="tanim-listesi" role="alert" style={{ margin: "8px 0 0" }}>{planHatalari.map((h) => <li key={h} className="kunye-uyari">{h}</li>)}</ul>}
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 10 }}>
                  {!onayAdimi
                    ? <button type="button" className="dugme" disabled={planHatalari.length > 0 || kalKosuyor} onClick={() => setOnayAdimi(true)}>Kalibrasyonu çalıştır…</button>
                    : <>
                      <span className="t-ikincil">{planOtomatikMi(plan) ? "Otomatik kaynak seçimiyle" : `Seçim: ${(["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => `${BILESEN_ETIKETI[b].toLocaleLowerCase("tr")} ${plan[b] === "otomatik" ? "otomatik" : (mkay.kaynaklar.find((x) => x.anahtar === plan[b])?.ad ?? plan[b])}`).join(", ")} ile`} kalibrasyon şimdi çalışacak; kabul şartları değişmez, mevcut ayar yalnız kabul edilirse yenilenir.</span>
                      <button type="button" className="dugme dugme-ana" disabled={kalKosuyor} onClick={kalCalistir}>{kalKosuyor ? "Çalışıyor…" : "Onayla ve çalıştır"}</button>
                      <button type="button" className="dugme" disabled={kalKosuyor} onClick={() => setOnayAdimi(false)}>Vazgeç</button>
                    </>}
                </div>
                {kalHata && <p className="kunye-uyari" role="alert" style={{ margin: "8px 0 0" }}>{kalHata}</p>}
                {kalSonuc && (
                  <div role="status" style={{ marginTop: 10 }}>
                    <p style={{ margin: "0 0 6px" }}>{kalSonuc.durum === "ok" ? <span className="rozet rozet-ok">kabul edildi · Mod {kalSonuc.mode}</span> : <span className="rozet rozet-uyari">kabul edilmedi</span>}
                      <span className="soluk t-ikincil" style={{ marginLeft: 8 }}>{kalSonuc.kabul_sebebi ?? ""}</span></p>
                    <table className="veri" aria-label="Çalıştırılan kalibrasyonun hava verisi kaynakları">
                      <thead><tr><th>Veri</th><th>İstenen</th><th>Kullanılan</th><th>Kapsama</th><th>Deneme sırası</th></tr></thead>
                      <tbody>{kunyeSatirlari(kalSonuc.meteo, mkay.kaynaklar).map((r) => (
                        <tr key={r.bilesen}><td>{r.bilesen}</td><td>{r.istenen}</td><td>{r.gerceklesen}</td><td className="mono">{r.kapsama}</td><td className="soluk">{r.adimlar}</td></tr>))}
                      </tbody>
                    </table>
                    {kalSonuc.challenger_notu && <p className="soluk t-ikincil" style={{ margin: "6px 0 0" }}>{kalSonuc.challenger_notu}</p>}
                  </div>)}
                <p className="soluk t-ikincil" style={{ margin: "10px 0 0" }}>{mkay.not}</p>
              </>
            ) : mkay === undefined ? <YerTutucu yukseklik={60} /> : <p className="soluk" style={{ margin: 0 }}>Kaynak kaydı şu anda alınamadı.</p>}
          </Katla>
          <Katla ozet="Kaynakları karşılaştır" not="rapor; kayıt yazmaz">
            {mkay ? (
              <>
                <p className="soluk t-ikincil" style={{ margin: "0 0 8px" }}>Aynı ölçüm dönemi, aynı eğitim dilimi ve aynı kabul şartlarıyla birden çok kaynak planı yan yana uydurulur; metrikler tüm planların tahmin ürettiği ortak saatlerde, dokunulmamış son dilimde ölçülür. Sonuç yalnız rapordur: mevcut ayar değişmez, kaynak terfisi yoktur. Plan 1 her zaman otomatik seçimdir.</p>
                {dPlanlar.map((p, i) => (
                  <div key={i} className="girdi-satir" style={{ display: "grid", gridTemplateColumns: "auto repeat(3, minmax(160px, 1fr)) auto", gap: 10, alignItems: "end", marginBottom: 6 }}>
                    <span className="t-ikincil" style={{ paddingBottom: 8 }}>Plan {i + 2}</span>
                    {(["ghi", "temp", "wind"] as MeteoBilesen[]).map((b) => (
                      <label key={b} className="girdi-etiket">{BILESEN_ETIKETI[b]}
                        <Secici className="girdi" value={p[b]} aria-label={`Plan ${i + 2} ${BILESEN_ETIKETI[b]} kaynağı`} onChange={(e) => { const y = dPlanlar.slice(); y[i] = { ...p, [b]: e.target.value }; setDPlanlar(y); setDOnay(false); }}>
                          <option value="otomatik">otomatik</option>
                          {secenekler(mkay.kaynaklar, b).map((o) => <option key={o.anahtar} value={o.anahtar} disabled={o.pasif}>{o.ad}{o.pasif ? ` — ${o.neden ?? "kullanılamaz"}` : ""}</option>)}
                        </Secici></label>))}
                    <button type="button" className="dugme" aria-label={`Plan ${i + 2} kaldır`} disabled={dPlanlar.length <= 1} onClick={() => { setDPlanlar(dPlanlar.filter((_, j) => j !== i)); setDOnay(false); }}>Kaldır</button>
                  </div>))}
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 6 }}>
                  <button type="button" className="dugme" disabled={dPlanlar.length >= 3} onClick={() => setDPlanlar([...dPlanlar, { ghi: "otomatik", temp: "nasa_power", wind: "nasa_power" }])}>Plan ekle</button>
                  <span className="soluk t-ikincil">en çok 4 plan (otomatik + 3); dönem seçimi yukarıdaki «Dönem» alanından</span>
                </div>
                {dPlanHatalari.length > 0 && <ul className="tanim-listesi" role="alert" style={{ margin: "8px 0 0" }}>{dPlanHatalari.map((h) => <li key={h} className="kunye-uyari">{h}</li>)}</ul>}
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 10 }}>
                  {dDurum?.durum === "calisiyor"
                    ? <>
                      <span className="rozet"><Meta items={[`${dDurum.ilerleme.adim}/${dDurum.ilerleme.toplam}`, dDurum.ilerleme.mesaj]} /></span>
                      <button type="button" className="dugme" onClick={dIptal}>İptal</button>
                    </>
                    : !dOnay
                      ? <button type="button" className="dugme" disabled={dPlanHatalari.length > 0 || !!dId && dDurum == null} onClick={() => setDOnay(true)}>Kaynakları karşılaştır…</button>
                      : <>
                        <span className="t-ikincil">{[PLAN_OTOMATIK, ...dPlanlar].map((p, i) => `${i + 1}: ${planOzeti(p, mkay.kaynaklar)}`).join(" · ")} — {dPlanlar.length + 1} plan sırayla uydurulacak; kayıt yazılmaz, mevcut ayar değişmez.</span>
                        <button type="button" className="dugme dugme-ana" onClick={dBaslat}>Onayla ve başlat</button>
                        <button type="button" className="dugme" onClick={() => setDOnay(false)}>Vazgeç</button>
                      </>}
                </div>
                {dHata && <p className="kunye-uyari" role="alert" style={{ margin: "8px 0 0" }}>{dHata}</p>}
                {dDurum && dDurum.durum !== "calisiyor" && (
                  <div role="status" style={{ marginTop: 10 }}>
                    {dDurum.durum === "hata" && <p className="kunye-uyari" style={{ margin: "0 0 6px" }}>Karşılaştırma tamamlanamadı: {dDurum.hata ?? "—"}</p>}
                    {dDurum.sonuc?.hata && <p className="kunye-uyari" style={{ margin: "0 0 6px" }}>{dDurum.sonuc.hata}</p>}
                    {dDurum.sonuc && !dDurum.sonuc.hata && (
                      <>
                        <p className="soluk t-ikincil" style={{ margin: "0 0 6px" }}>{dDurum.durum === "iptal" ? "İptal edildi; tamamlanan planlar gösterilir. " : ""}Ortak saat: son dilim {sayiTr(dDurum.sonuc.ortak_saat.holdout ?? 0)}, seçim doğrulaması {sayiTr(dDurum.sonuc.ortak_saat.dogrulama ?? 0)} · dilimler: eğitim {sayiTr(dDurum.sonuc.dilimler?.egitim.saat ?? 0)} s, doğrulama {sayiTr(dDurum.sonuc.dilimler?.dogrulama.saat ?? 0)} s, son dilim {sayiTr(dDurum.sonuc.dilimler?.holdout.saat ?? 0)} s · süre {sayiTr(Math.round(dDurum.sonuc.sure_sn ?? 0))} s</p>
                        <table className="veri" aria-label="Kaynak karşılaştırması sonuçları">
                          <thead><tr><th>Plan</th><th>Kullanılan (ışınım / sıcaklık / rüzgar)</th><th>Kapsama</th><th>Kabul</th><th>WMAPE</th><th>MAE</th><th>RMSE</th><th>MBE</th><th>n</th></tr></thead>
                          <tbody>{deneySatirlari(dDurum.sonuc.planlar, mkay.kaynaklar).map((r, i) => (
                            <tr key={i}><td>{i + 1}: {r.plan}</td><td>{r.kaynaklar}</td><td className="mono">{r.kapsama}</td>
                              <td>{r.kabul == null ? <span className="soluk">{r.durum}</span> : <span className={`rozet ${r.kabul ? "rozet-ok" : "rozet-uyari"}`} title={r.durum}>{r.kabul ? "kabul edilir" : "kabul edilmez"}</span>}</td>
                              <td className="mono">{metrikMetni(r.holdout, "wmape_pct")}</td><td className="mono">{metrikMetni(r.holdout, "mae_kw")}</td><td className="mono">{metrikMetni(r.holdout, "rmse_kw")}</td><td className="mono">{metrikMetni(r.holdout, "mbe_kw")}</td><td className="mono">{metrikMetni(r.holdout, "n")}</td></tr>))}
                          </tbody>
                        </table>
                        <p className="soluk t-ikincil" style={{ margin: "6px 0 0" }}>Metrikler son dilimde (eğitimde kullanılmadı), ortak saatlerde. Sayısal fark tek başına üstünlük göstermez; kapsama, n ve kabul durumuyla birlikte okunur. «Kabul edilmez» satırının sebebi rozetin açıklamasında.</p>
                        {dDurum.durum === "bitti" && dId && (
                          <div style={{ marginTop: 10, display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                            {kSonuc
                              ? <span className="ayar-durum ok">Kanıt tabanına eklendi: {sayiTr(kSonuc.eklenen)} satır{kSonuc.atlanan_duplike ? `, ${sayiTr(kSonuc.atlanan_duplike)} tekrar atlandı` : ""}{kSonuc.bolge ? ` · bölge ${kSonuc.bolge} (yaklaşık)` : ""}.</span>
                              : !kOnay
                                ? <>
                                  <label className="girdi-etiket" style={{ flexDirection: "row", alignItems: "center", gap: 6 }}><input type="checkbox" checked={kRiza} onChange={(e) => setKRiza(e.target.checked)} /> anonim paylaşıma izin veriyorum (bölgesel öneri için; kiracı ve santral kimliği paylaşılmaz)</label>
                                  <button type="button" className="dugme" onClick={() => setKOnay(true)}>Sonucu kanıt tabanına ekle…</button>
                                </>
                                : <>
                                  <span className="t-ikincil">Bu karşılaştırmanın uygulanan planları kanıt tabanına yazılacak ({kRiza ? "anonim paylaşım açık" : "yalnız kendi hesabınız"}); mevcut ayar ve kaynak seçimi değişmez, kayıt silinmez.</span>
                                  <button type="button" className="dugme dugme-ana" onClick={kanitGonder}>Onayla ve kaydet</button>
                                  <button type="button" className="dugme" onClick={() => setKOnay(false)}>Vazgeç</button>
                                </>}
                            {kHata && <span className="kunye-uyari" role="alert">{kHata}</span>}
                          </div>)}
                      </>)}
                  </div>)}
              </>
            ) : mkay === undefined ? <YerTutucu yukseklik={60} /> : <p className="soluk" style={{ margin: 0 }}>Kaynak kaydı şu anda alınamadı.</p>}
          </Katla>
        </fieldset>
        </div>
      </Kart>
      </section>
      </>}

      </div>
    </div>
  );
}

/** 17.11 Santralim hız turu — sayfanın kendi iskeleti: başlık gerçek santral adıyla ANINDA (tıklama → ilk kare); UI03: kalıcı başlık, sekme
 *  adları, dört gösterge hücresi ve grafik kartı gerçek boyutlarında yer tutucu (içerik gelince sıçrama yok). Sayı göstermez. */
function SantralimIskeleti({ ad }: { ad?: string }) {
  return (
    <div className="snt" role="status" aria-live="polite" aria-label="Yükleniyor">
      <SantralBasligi ad={ad && ad !== "—" ? ad : "Santralim"} dc={null} ac={null} konum={null} durum={null} sonGuncelleme={null} yukleniyor />   {/* App santral listesi gelmeden «—» geçirir; tire başlık olmasın */}
      <div className="snt-sekmeler" aria-hidden="true">{SEKMELER.map((t, i) => <span key={t.kod} className={i === 0 ? "etkin" : undefined}>{t.ad}</span>)}</div>
      <div className="santralim-akis snt-panel">
        <section className="bolum">
          <KpiSeridi yukleniyor hucreler={[{ etiket: "Bugün beklenen", deger: null }, { etiket: "Yarın beklenen (P50)", deger: null }, { etiket: "PR · 30 gün", deger: null }, { etiket: "Son ölçüm", deger: null }]} />
          <Kart baslik="Saatlik üretim">
            <div className="iskelet-alan" style={{ height: 340 }} />
          </Kart>
        </section>
        <span className="gorsel-gizli">Yükleniyor…</span>
      </div>
    </div>
  );
}
