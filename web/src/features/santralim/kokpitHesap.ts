/** UI03 (24.12.2026) — Santralim 4 sekmeli kokpitin SAF yardımcıları: sekme kimliği ve adres eşlemesi, klavye gezinmesi, takvim günü
 *  penceresi, saat × ay profilinin fiziksel tutarlılık denetimi (AC sınırı), aylık çubuk ölçeği ve veri kaynağı defteri.
 *  DOM, React ve ağ yok: birim testleri doğrudan bu dosyayı sınar (test/panel/ui03-santralim-4-sekme.test.ts). */
import type { SaatAyMatrisi, SantralOzeti, TahminSerisi, VeriYoluEtkin } from "../../api/types";
import { tarihBicimi } from "../../lib/bicim";
import { gunKisa } from "./veriSahaHesap";

export const SEKMELER = [
  { kod: "uretim", ad: "Üretim ve İzleme" },
  { kod: "profil", ad: "Güneş Profili ve Analiz" },
  { kod: "veri", ad: "Veri ve Saha Bağlantısı" },
  { kod: "ayar", ad: "Ayarlar ve Alarmlar" },
] as const;
export type SantralSekme = (typeof SEKMELER)[number]["kod"];
export const VARSAYILAN_SEKME: SantralSekme = "uretim";
const SEKME_ANAHTARI = "sekme";

/** Adres sorgusundan sekme (`?sekme=profil`); bilinmeyen ya da boş değer varsayılana düşer. */
export function sekmeOku(search: string): SantralSekme {
  const v = new URLSearchParams(search).get(SEKME_ANAHTARI);
  return SEKMELER.some((s) => s.kod === v) ? (v as SantralSekme) : VARSAYILAN_SEKME;
}

/** Sekmeyi taşıyan göreli adres: varsayılan sekmede sorgu anahtarı yazılmaz; öbür sorgu anahtarları ve `#sayfa/santral` korunur. */
export function sekmeAdresi(pathname: string, search: string, hash: string, sekme: SantralSekme | null): string {
  const q = new URLSearchParams(search);
  if (sekme === null || sekme === VARSAYILAN_SEKME) q.delete(SEKME_ANAHTARI); else q.set(SEKME_ANAHTARI, sekme);
  const s = q.toString();
  return `${pathname}${s ? `?${s}` : ""}${hash}`;
}

/** Sekme şeridi klavyesi (WAI-ARIA tablist): sol/sağ ok sarar, Home/End uçlara gider; başka tuşta null (olay yutulmaz). */
export function sekmeTus(tus: string, idx: number, n: number = SEKMELER.length): number | null {
  if (tus === "ArrowRight") return (idx + 1) % n;
  if (tus === "ArrowLeft") return (idx - 1 + n) % n;
  if (tus === "Home") return 0;
  if (tus === "End") return n - 1;
  return null;
}

type Saatlik = TahminSerisi["saatlik"][number];
const gunAnahtari = (ms: number, tz: string): string => tarihBicimi("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(ms));

/** Santralin saat diliminde bugünün ya da yarının takvim günü anahtarı (YYYY-AA-GG). Yarın, yerel gün ortasına 24 saat eklenerek bulunur
 *  (yaz saati geçişinde 23 ya da 25 saatlik günde de doğru güne düşer). */
export function gunKodu(simdiMs: number, tz: string, gun: "bugun" | "yarin"): string {
  const bugun = gunAnahtari(simdiMs, tz);
  if (gun === "bugun") return bugun;
  return new Date(Date.parse(`${bugun}T12:00:00Z`) + 86_400_000).toISOString().slice(0, 10);
}

/** Saatlik serinin seçilen takvim gününe düşen örnekleri (santral saat dilimi). Seri o günü kapsamıyorsa boş dizi. */
export function gunPenceresi(saatlik: Saatlik[], tz: string, simdiMs: number, gun: "bugun" | "yarin"): Saatlik[] {
  const hedef = gunKodu(simdiMs, tz, gun);
  return saatlik.filter((s) => gunAnahtari(Date.parse(s.ts), tz) === hedef);
}

/** Günün ölçülmüş enerjisi (kWh): saatlik ortalama güç × 1 saat. Hiç ölçüm yoksa null (0 uydurulmaz). */
export function gunGerceklesenKwh(pencere: Saatlik[]): { kwh: number; saat: number } | null {
  const olc = pencere.filter((s) => s.gercek_kw !== null);
  return olc.length ? { kwh: olc.reduce((t, s) => t + (s.gercek_kw as number), 0), saat: olc.length } : null;
}

export type ProfilDenetimi = {
  /** kW; AC sınırını aşan hücre sınıra kırpılır, öbürleri aynen */
  hucreler: (number | null)[][];
  /** kırpılan hücrelerin ham değeri (kW); aynı ızgara, kırpılmayan hücrede null */
  ham: (number | null)[][];
  /** kWh/gün (tipik gün): gösterilen hücrelerin sütun toplamıyla tutarlı */
  toplam: (number | null)[];
  acKw: number | null;
  /** AC sınırını aşan hücre sayısı ve bunların en yükseği (kW) */
  kirpilan: number; enYuksekHam: number | null;
  /** sunucunun «tipik gün» toplamı hücre toplamıyla uyuşmayan ay indeksleri (0 = Ocak) */
  uyumsuzAy: number[];
  /** kırpma ya da uyumsuzluk nedeniyle toplamı hücrelerden yeniden hesaplanan ay indeksleri */
  yenidenHesaplanan: number[];
  tutarli: boolean;
};

/** Saat × ay profilinin fiziksel tutarlılık denetimi.
 *  Sözleşme (ozet_service.saat_ay_matrisi): hücre = o ay ve saatin ortalama gücü (kW, 1 saatlik ortalama = o saatin kWh'i);
 *  «toplam» = saat ortalamalarının sütun toplamı (tipik günün kWh'i).
 *  Kural 1: saatlik ortalama güç AC sınırını aşamaz; aşan hücre sınıra kırpılır ve sayılır (ham değer saklanır, gizlenmez).
 *  Kural 2: tipik gün satırı gösterilen hücrelerin toplamı olmak zorundadır; sunucu toplamı ham hücre toplamından
 *  yuvarlama payının (hücre başına 0,5 kWh ya da %1) ötesinde sapıyorsa ya da sütunda kırpma varsa satır hücrelerden hesaplanır. */
export function profilDenetle(sam: SaatAyMatrisi | null | undefined, acKw: number | null | undefined): ProfilDenetimi {
  const sinir = typeof acKw === "number" && Number.isFinite(acKw) && acKw > 0 ? acKw : null;
  const bos: ProfilDenetimi = { hucreler: [], ham: [], toplam: [], acKw: sinir, kirpilan: 0, enYuksekHam: null, uyumsuzAy: [], yenidenHesaplanan: [], tutarli: true };
  if (!sam || sam.hucreler.length === 0) return bos;
  let kirpilan = 0; let enYuksekHam: number | null = null;
  const ham: (number | null)[][] = [];
  const hucreler = sam.hucreler.map((satir) => { const hs: (number | null)[] = []; ham.push(hs);
    return satir.map((v) => {
      if (v !== null && sinir !== null && v > sinir) { kirpilan += 1; enYuksekHam = enYuksekHam === null ? v : Math.max(enYuksekHam, v); hs.push(v); return sinir; }
      hs.push(null); return v;
    }); });
  const ayAdedi = Math.max(sam.toplam.length, ...sam.hucreler.map((s) => s.length));
  const uyumsuzAy: number[] = []; const yenidenHesaplanan: number[] = []; const toplam: (number | null)[] = [];
  for (let m = 0; m < ayAdedi; m++) {
    const hamSutun = sam.hucreler.map((s) => s[m] ?? null).filter((v): v is number => v !== null);
    const gosterilen = hucreler.map((s) => s[m] ?? null).filter((v): v is number => v !== null);
    if (hamSutun.length === 0) { toplam.push(null); continue; }
    const hamToplam = hamSutun.reduce((a, b) => a + b, 0);
    const sunucu = sam.toplam[m] ?? null;
    const pay = Math.max(hamSutun.length * 0.5, hamToplam * 0.01);
    const uyumsuz = sunucu === null || Math.abs(sunucu - hamToplam) > pay;
    const sutundaKirpma = ham.some((s) => (s[m] ?? null) !== null);
    if (uyumsuz) uyumsuzAy.push(m);
    if (uyumsuz || sutundaKirpma) { yenidenHesaplanan.push(m); toplam.push(gosterilen.reduce((a, b) => a + b, 0)); }
    else toplam.push(sunucu);
  }
  return { hucreler, ham, toplam, acKw: sinir, kirpilan, enYuksekHam, uyumsuzAy, yenidenHesaplanan, tutarli: kirpilan === 0 && uyumsuzAy.length === 0 };
}

export type IsiKipi = "guc" | "kf" | "isinim";
export const ISI_KIPLERI: { kod: IsiKipi; ad: string; birim: string; gunBirim: string }[] = [
  { kod: "guc", ad: "Güç", birim: "kW", gunBirim: "MWh/gün" },
  { kod: "kf", ad: "Kapasite faktörü", birim: "%", gunBirim: "%" },
  { kod: "isinim", ad: "Işınım", birim: "W/m²", gunBirim: "kWh/m²" },
];

/** Kapasite faktörü (%): saatlik ortalama güç ÷ AC sınırı; sınır tanımlı değilse DC güç. Sonuç 0–100 aralığındadır (kırpılmış hücrede 100). */
export function kapasiteFaktoru(kw: number | null, payda: number | null): number | null {
  if (kw === null || payda === null || !(payda > 0)) return null;
  return Math.max(0, Math.min(100, (kw / payda) * 100));
}

/** Eşdeğer düzlem ışınımı (W/m²): P = P₀ × (G / 1000) × PR bağıntısının tersi. Ölçülen ışınım DEĞİLDİR; üretimden türetilir ve
 *  AC sınırında kırpılan saatte alt sınırdır. PR ya da DC güç yoksa null (değer uydurulmaz). */
export function esdegerIsinim(kw: number | null, kwp: number | null, pr: number | null): number | null {
  if (kw === null || kwp === null || pr === null || !(kwp > 0) || !(pr > 0)) return null;
  return (1000 * kw) / (kwp * pr);
}

/** Bir hücrenin seçili kipteki değeri (kW · % · W/m²). */
export function isiDegeri(kip: IsiKipi, kw: number | null, g: { acKw: number | null; kwp: number | null; pr: number | null }): number | null {
  if (kip === "guc") return kw;
  if (kip === "kf") return kapasiteFaktoru(kw, g.acKw ?? g.kwp);
  return esdegerIsinim(kw, g.kwp, g.pr);
}

/** Tipik gün satırının seçili kipteki değeri: güç → MWh/gün, kapasite faktörü → günlük % (24 saat), ışınım → kWh/m². */
export function isiGunDegeri(kip: IsiKipi, kwhGun: number | null, g: { acKw: number | null; kwp: number | null; pr: number | null }): number | null {
  if (kwhGun === null) return null;
  if (kip === "guc") return kwhGun / 1000;
  if (kip === "kf") { const payda = g.acKw ?? g.kwp; return payda !== null && payda > 0 ? Math.min(100, (kwhGun / (payda * 24)) * 100) : null; }
  return g.kwp !== null && g.pr !== null && g.kwp > 0 && g.pr > 0 ? kwhGun / (g.kwp * g.pr) : null;
}

export type AylikOlcek = { birim: "kWh" | "MWh" | "GWh"; carpan: number; ondalik: number };
/** Aylık çubukların birimi santral ölçeğine göre: en büyük ay < 10 MWh → kWh, ≥ 10.000 MWh → GWh, arası MWh (1.000 MWh üstünde ondalıksız). Girdi MWh. */
export function aylikOlcek(aylik: { mwh: number | null; beklenti_mwh: number | null }[]): AylikOlcek {
  const enBuyuk = Math.max(0, ...aylik.map((a) => Math.max(a.mwh ?? 0, a.beklenti_mwh ?? 0)));
  if (enBuyuk < 10) return { birim: "kWh", carpan: 1000, ondalik: 0 };
  if (enBuyuk >= 10_000) return { birim: "GWh", carpan: 0.001, ondalik: 2 };
  return { birim: "MWh", carpan: 1, ondalik: enBuyuk >= 1000 ? 0 : 1 };   // dört haneli MWh'de ondalık çubuk etiketlerini üst üste bindirir
}

/** «2026-07» → o ayın saat sayısı (UTC takvimi; ay uzunluğu saat diliminden bağımsızdır). Biçim bozuksa null. */
export function aySaati(ay: string): number | null {
  const m = /^(\d{4})-(\d{2})$/.exec(ay); if (!m) return null;
  const y = Number(m[1]), a = Number(m[2]); if (a < 1 || a > 12) return null;
  return new Date(Date.UTC(y, a, 0)).getUTCDate() * 24;
}

/** Aylık üretimin fiziksel üst sınırı: AC sınırı × ayın saat sayısı. Aşan aylar listelenir (değer değiştirilmez, yalnız işaretlenir). */
export function aylikDenetle(aylik: SantralOzeti["aylik"], acKw: number | null | undefined): { ay: string; mwh: number; ustSinirMwh: number }[] {
  if (!(typeof acKw === "number" && acKw > 0)) return [];
  const asan: { ay: string; mwh: number; ustSinirMwh: number }[] = [];
  for (const a of aylik) {
    const saat = aySaati(a.ay); if (saat === null || a.mwh === null) continue;
    const ust = (acKw * saat) / 1000;
    if (a.mwh > ust) asan.push({ ay: a.ay, mwh: a.mwh, ustSinirMwh: ust });
  }
  return asan;
}

/** Saatlik seride AC sınırını aşan örnek sayısı (P50, P90 ve ölçüm ayrı ayrı). Grafik çizimi değişmez; durum satırı bunu söyler. */
export function seriDenetle(saatlik: Saatlik[], acKw: number | null | undefined): { p50: number; p90: number; gercek: number } {
  const s = { p50: 0, p90: 0, gercek: 0 };
  if (!(typeof acKw === "number" && acKw > 0)) return s;
  const pay = acKw * 1.001;   // yuvarlama payı
  for (const x of saatlik) {
    if (x.p50_kw > pay) s.p50 += 1;
    if (x.p90_kw !== null && x.p90_kw > pay) s.p90 += 1;
    if (x.gercek_kw !== null && x.gercek_kw > pay) s.gercek += 1;
  }
  return s;
}

export type DefterSatiri = {
  grup: "scada" | "epias" | "sayac";
  grupAd: string;
  /** bu grupta tanımlı kaynak var mı */
  tanimli: boolean;
  kaynak: string | null; tur: string | null;
  /** son paket (alınma anı) ve son ölçüm anı, ISO; yoksa null */
  sonPaket: string | null; sonOlcum: string | null;
  yasSaat: number | null;
  saglik: "ok" | "uyari" | "notr";
  saglikEtiketi: string;
  ayrinti: string | null;
  /** Faz 1 (25.12.2026): «Bağlantı» hücresinin alt satırı — YALNIZ kimlik / yapılandırma: kaynağın kendi ayrıntısı (dosya adı, santral kimliği) */
  baglantiNotu: string[];
  /** Faz 1 (25.12.2026): «Sağlık» hücresinin alt satırları — YALNIZ canlı durum: veri cümlesi ve son sorgunun sonucu. Son sorgu satırı varsa bağlantı sonucu
   *  ayrıca yazılmaz (aynı sorgunun tarihi ve sonucu satırda iki kez geçmesin); son sorgu satırı yoksa bağlantı sonucu burada görünür. */
  saglikNotu: string[];
};
const GRUP_ADI: Record<DefterSatiri["grup"], string> = { scada: "SCADA", epias: "EPİAŞ / Uzlaştırma", sayac: "Sayaç / İnvertör" };
const grupOf = (tur: string): DefterSatiri["grup"] => /epias|uzlastirma/.test(tur) ? "epias" : /sayac|inverter|bulut|fusionsolar/.test(tur) ? "sayac" : "scada";

/** Veri kaynağı defteri: üç sabit grup (SCADA · EPİAŞ / Uzlaştırma · Sayaç / İnvertör), her etkin kaynak bir satır; kaynağı olmayan grup
 *  «tanımlı değil» satırıyla görünür (boş grup gizlenmez). Sağlık yalnız sunucunun tazelik koduna bakar; renk tek başına bilgi taşımaz. */
export function veriDefteri(etkin: VeriYoluEtkin[] | null | undefined): DefterSatiri[] {
  const satirlar: DefterSatiri[] = [];
  for (const grup of ["scada", "epias", "sayac"] as const) {
    const uyeler = (etkin ?? []).filter((e) => grupOf(e.tur) === grup);
    if (uyeler.length === 0) { satirlar.push({ grup, grupAd: GRUP_ADI[grup], tanimli: false, kaynak: null, tur: null, sonPaket: null, sonOlcum: null, yasSaat: null, saglik: "notr", saglikEtiketi: "tanımlı değil", ayrinti: null, baglantiNotu: [], saglikNotu: [] }); continue; }
    for (const e of uyeler) {
      const saglik: DefterSatiri["saglik"] = !e.tanimli ? "notr" : e.baglanti?.durum === "hata" ? "uyari" : e.tazelik === "guncel" ? "ok" : e.tazelik === "gecikmis" || e.tazelik === "dosya_eski" ? "uyari" : "notr";
      satirlar.push({ grup, grupAd: GRUP_ADI[grup], tanimli: e.tanimli, kaynak: e.etiket, tur: e.tur_etiketi, sonPaket: e.son, sonOlcum: e.son_olcum ?? null, yasSaat: e.yas_saat,
        saglik, saglikEtiketi: !e.tanimli ? "tanımlı değil" : e.tazelik_etiketi, ayrinti: e.veri_etiketi ?? e.ayrinti,
        baglantiNotu: e.ayrinti ? [e.ayrinti] : [],
        saglikNotu: [e.veri_etiketi && e.veri_etiketi !== e.tazelik_etiketi ? e.veri_etiketi : null,
          e.cekis ? `son sorgu ${e.cekis.zaman ? `${gunKisa(e.cekis.zaman)}: ` : ""}${e.cekis.etiket}`
            : e.baglanti ? `bağlantı: ${e.baglanti.etiket}${e.baglanti.zaman ? ` · ${gunKisa(e.baglanti.zaman)}` : ""}` : null].filter((x): x is string => !!x) });
    }
  }
  return satirlar;
}

/** Gecikme metni: 48 saatin altı saat, üstü gün; değer yoksa tire. */
export function gecikmeMetni(yasSaat: number | null | undefined): string {
  if (yasSaat === null || yasSaat === undefined || !Number.isFinite(yasSaat)) return "—";
  return yasSaat >= 48 ? `${Math.round(yasSaat / 24).toLocaleString("tr-TR")} gün` : `${Math.round(yasSaat).toLocaleString("tr-TR")} sa`;
}
