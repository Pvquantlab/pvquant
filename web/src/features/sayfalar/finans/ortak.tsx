/** Faz 2 UX (02.12.2026) — Finansal etki sayfasının paylaşılan küçük parçaları: nitelik hapı, uyarı şeridi, tablo sabitleri, bağlam tipi. Formül yok. */
import type { FinansMercekAd, FinansNitelik, FinansUyari } from "../../../api/types";
import { FINANS_NITELIK } from "../../../lib/durum";
import { NITELIK_ACIKLAMA, NITELIK_AD, SAYFA_AD, UYARI_METNI } from "../../../lib/finansMetin";
import { tarihBicimi } from "../../../lib/bicim";
import { SECENEK_ALT } from "../../../lib/finansRisk";
import type { IskeletSutun } from "../parcalar";

export const sol = { textAlign: "left" as const };
export const saatYaz = (iso: string | null | undefined) => iso ? tarihBicimi("tr-TR", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(iso)) : "—";

export type FemSekmeKodu = "ozet" | "risk" | "mutabakat" | "model";
export type Baglam = { plantId: string; kod: string; mercek: FinansMercekAd; setMercek: (m: FinansMercekAd) => void; kapsam: "santral" | "portfoy"; setKapsam: (k: "santral" | "portfoy") => void; gecmisDetay: React.ReactNode; onSantral?: (id: string) => void; sekmeyeGit: (s: FemSekmeKodu) => void };

/** Nitelik hapı: resmî dolu, senaryo/sözleşme tahmini kesikli, eksik soluk; metin + kenar (renk tek gösterge değil). */
export function Nitelik({ n, kucuk }: { n: FinansNitelik; kucuk?: boolean }) {
  const ad = NITELIK_AD[n] ?? FINANS_NITELIK[n]?.etiket ?? n;
  return <span className={`fem-nitelik ${n}${kucuk ? " kucuk" : ""}`} title={NITELIK_ACIKLAMA[n] ?? FINANS_NITELIK[n]?.aciklama}>{ad}</span>;
}

/** Hesap uyarıları: kod sözlükten müşteri diline; bilinmeyen kod servis metniyle. Eski kayıtta alan yok → çizilmez. */
export function Uyarilar({ uyarilar, plantId }: { uyarilar?: (FinansUyari & { santral?: string | null })[] | null; plantId: string }) {
  if (!uyarilar || uyarilar.length === 0) return null;
  // Faz 2 UX: aynı kodlu uyarı (portföyde santral başına yinelenir) tek şeritte; santral adları sona eklenir
  const gruplar = new Map<string, { u: FinansUyari; santraller: string[] }>();
  for (const u of uyarilar) {
    const g = gruplar.get(u.kod) ?? { u, santraller: [] };
    if (u.santral && !g.santraller.includes(u.santral)) g.santraller.push(u.santral);
    gruplar.set(u.kod, g);
  }
  return (
    <ul className="fem-seritler" aria-label="Hesap uyarıları">
      {[...gruplar.values()].map(({ u, santraller }) => { const m = UYARI_METNI[u.kod]; return (
        <li key={u.kod} className={`fem-serit ${u.seviye === "uyari" ? "dikkat" : "bilgi"}`}>
          <span className="fem-serit-ad">{u.seviye === "uyari" ? "Dikkat" : "Bilgi"}</span>
          <span>{m ? m.uzun : u.metin}{santraller.length > 0 ? ` Santraller: ${santraller.join(", ")}.` : ""}{m && plantId ? <> <a href={`#${m.sayfa}/${plantId}`}>{SAYFA_AD[m.sayfa] ?? m.sayfa}</a></> : null}</span>
        </li>); })}
    </ul>);
}

/** Kart başlık/açıklamaları: sayfa ve yükleme çerçevesi aynı metni basar. */
export const KART = {
  kalemler: { baslik: "Hesap ayrıntısı", alt: "Aynı saat kümesinden derlenen kalemler; toplama yalnız ilk grup girer. Alacak ve borç ayrı, net işaretli." },
  uretim: { baslik: "Üretim ve program", alt: "Planlanan program ile ölçülen üretim aynı ölçekte; ölçümsüz saat sıfır sayılmaz." },
  neden: { baslik: "Eksik üretimin nedenleri", alt: "Beklenen üretime göre kayıp sınıfları; program farkıyla toplanmaz." },
  adimlar: { baslik: "Sıradaki adımlar", alt: "Bu dönemin verisinden türeyen işler; PVQuant teklif vermez, santrali işletmez." },
  resmi: { baslik: "Resmî bildirimle karşılaştırma", alt: "EPİAŞ bildiriminin dengesizlik ve KGÜP sapma kalemleri PVQuant hesabıyla yan yana; bildirim esastır." },
  koken: { baslik: "Sonucun kökeni", alt: "Hangi ölçüm, program, fiyat ve kuraldan hesaplandığı." },
  sicil: { baslik: "Mevzuat dayanağı", alt: "Seçili dönemde yürürlükteki kural kayıtları." },
  hesap: { baslik: "Hesap bilgileri", alt: "Bu sonucun hangi varsayımlarla üretildiği; aynı varsayımlarla yeniden üretilebilir." },
  surum: { baslik: "Ölçüm sürümleri ve yeniden üretim", alt: "Sayaç yüklemeleri yalnız eklenerek günlüklenir; kayıtlı sonuç kaydedildiği girdi paketinden yeniden kurulur." },
  risk: { baslik: "Yarın beklenen maliyet", alt: "Yarının programı için beklenen dengesizlik ve KGÜP sapma maliyeti; senaryo dağılımı, vaat değildir." },
  saatlik: { baslik: "Yarının saatleri", alt: "Üstte program ve tahmin aralığı (MWh), altta beklenen ve temkinli maliyet (TL); iki ölçek ayrı." },
  secenek: { baslik: "Program seçenekleri", alt: SECENEK_ALT },   // YH-009: gün ve saat sayısı başlığa sunucunun kapsam alanından yazılır (lib/finansRisk secenekKapsami)
  ufuk: { baslik: "Önümüzdeki günler", alt: "Gün gün program, tahmin aralığı ve beklenen maliyet." },
  durum: { baslik: "Model durumu", alt: "Kayıtlardan okunur; finansal katkı için kıyas sonucu bekleniyor." },
  basabas: { baslik: "Başabaş (senaryo)", alt: "Aboneliğin kendini karşılaması için dönemde azalması gereken kayıp; girdiler sizin, senaryodur, vaat değildir." },
} as const;

export const BILESEN_SUTUN: readonly IskeletSutun[] = [{ ad: "Kalem", sol: true, tur: "metin" }, { ad: "Net (TL)", tur: "sayi" }, { ad: "Alacak (TL)", tur: "sayi" }, { ad: "Borç (TL)", tur: "sayi" }, { ad: "Nitelik", sol: true, tur: "rozet" }, { ad: "Kapsam (saat)", tur: "sayi" }, { ad: "Kaynak", sol: true, tur: "metin" }];
export const HESAP_ETIKET = ["Dönem", "Hesap durumu", "Üretim girdisi", "Program", "Fiyat", "Uzlaştırma kuralı", "Satış tarifesi", "Piyasa pozisyonu", "Hesap sözlüğü"] as const;
export const KOKEN_ETIKET = ["Ölçüm", "Program", "Fiyat", "Kural", "Kayıt"] as const;
export const DURUM_ETIKET = ["Servis edilen tahmin", "Kalibrasyon", "Gölge kıyası", "Finansal A/B/C kıyası"] as const;
