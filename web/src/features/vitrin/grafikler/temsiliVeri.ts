/** Vitrin grafiklerinin TEK veri kaynağı (canlı grafik katmanı): beş günlük TEMSİLİ güneş santrali akışı.
 *  Ölçüm ya da tahmin çıktısı DEĞİLDİR; hiçbir santralin verisi değildir ve her pano bunu görünür yüzeyde söyler
 *  («Örnek santral görünümü», «Temsili gündür; gerçek santral verisi değildir»). Sayılar elle yazılmaz: aşağıdaki güneş
 *  geometrisinden ve gün tarifinden HESAPLANIR; rastgelelik yoktur (aynı girdi → aynı çıktı, derlemede de tarayıcıda da).
 *
 *  Kuruluş — ekim başı, İç Anadolu, saatler TSİ: güneş öğleni ≈ 12:35, gün doğumu ≈ 06:50, gün batımı ≈ 18:20.
 *   1) Açık gök tavanı: güneş yüksekliği ve güneye bakan sabit eğimli panele geliş açısından saatlik ortalama güç
 *      (saat s → s:00–s+1:00 dilimi, beş dakikalık örneklerle). Güneş ufka çok yakınken (3° altı) evirici çalışmaz: sıfır.
 *   2) Gün tarifi: günün berraklığı + saatlik bulut çarpanı (tahmin için ve gerçekleşen için ayrı; hepsi ≤ 1, yani hiçbir
 *      değer açık gök tavanını aşamaz). Gerçekleşen çarpanı yazılmamış saatte gerçekleşen tahmine EŞİTTİR; yazılmışsa fark
 *      belirgindir (en az dört yüzde puanı) — bir iki piksellik kırıntı fark üretilmez.
 *   3) İyimser–kötümser aralık tahmin ufkuyla genişler (şimdi anında dar, iki gün sonra geniş) ve bulutlu saatte büyür;
 *      iyimser sınır açık gök tavanını geçemez.
 *  Saat dilimi sözleşmesi: «saat s» her yerde [s:00, s+1:00) uzlaştırma dilimidir (saatlik program ve uzlaştırma böyle
 *  işler); değer o dilimin ortalamasıdır. Çizimde basamak ve sütun dilimi doldurur, eğri noktası dilimin ortasındadır.
 *  Değerler kurulu güce orandır (0–1), binde bire yuvarlanır. Değişmezler test/vitrin/grafik-veri.test.ts'te bekçilenir:
 *  gece sıfır; HER seride (tahmin, kötümser, iyimser, gerçekleşen) tepe 12:00–13:00 diliminde; her saatte
 *  0 ≤ kötümser ≤ tahmin ≤ iyimser ≤ açık gök tavanı ≤ EAK ≤ 1; gece aralık genişliği sıfır; NaN yok. */

export interface SaatDegeri {
  /** Gün sırası (0 = Pzt … 4 = Cum). */
  gun: number;
  /** Saat dilimi başlangıcı (0–23). */
  saat: number;
  tahmin: number;
  kotumser: number;
  iyimser: number;
  /** Gerçekleşen üretim; şimdi anından sonraki saatlerde henüz yoktur (null). */
  gercek: number | null;
  /** O günün açık gök tavanı (hiçbir seri bunu aşamaz). */
  tavan: number;
}

export const GUN_SAYISI = 5;
export const SAAT_SAYISI = 24;
/** «Şimdi»: üçüncü gün (Çar) 12:00. Öncesi gerçekleşen, sonrası tahmin. */
export const BUGUN = 2;
export const SIMDI_SAATI = 12;
/** Üretim programı panosunun teslim günü («Yarın») ve uzlaştırma panosunun günü («Dün»). */
export const TESLIM_GUNU = BUGUN + 1;
export const UZLASTIRMA_GUNU = BUGUN - 1;
export const GUN_ADLARI = ["Pzt", "Sal", "Çar", "Per", "Cum"] as const;
export const GORELI_ADLAR = ["Önceki gün", "Dün", "Bugün", "Yarın", "+2. gün"] as const;
/** Emre amade kapasite (EAK): santralin o saatte verebileceği en yüksek güç. Örnek santral temiz ve eksiksiz çalışır
 *  durumdadır: gün boyu sabit, kurulu gücün hemen altında (bir iki dizi bakımda). Hava durumundan bağımsızdır; açık gök
 *  tavanı, dolayısıyla iyimser sınır ve program hiçbir saatte bunu aşamaz. */
export const EAK_ORANI = 0.96;

/* ── güneş geometrisi ── */
const RAD = Math.PI / 180;
const ENLEM = 38.5, BOYLAM = 33.5, SAAT_BOYLAMI = 45, YIL_GUNU = 274, PANEL_EGIMI = 28;
const SAPMA_ACISI = 23.45 * Math.sin(RAD * (360 / 365) * (284 + YIL_GUNU));
const B = RAD * (360 / 364) * (YIL_GUNU - 81);
const ZAMAN_DENKLEMI_DK = 9.87 * Math.sin(2 * B) - 7.53 * Math.cos(B) - 1.5 * Math.sin(B);
/** Güneş öğleni (TSİ, ondalık saat). */
export const GUNES_OGLENI = 12 + ((SAAT_BOYLAMI - BOYLAM) * 4 - ZAMAN_DENKLEMI_DK) / 60;
const EN_DUSUK_YUKSEKLIK = Math.sin(3 * RAD);

/** Bir andaki (ondalık saat) açık gök gücü, ölçeksiz. */
function anlikGuc(saat: number): number {
  const saatAcisi = 15 * (saat - GUNES_OGLENI) * RAD;
  const sinD = Math.sin(SAPMA_ACISI * RAD), cosD = Math.cos(SAPMA_ACISI * RAD);
  const sinYukseklik = Math.sin(ENLEM * RAD) * sinD + Math.cos(ENLEM * RAD) * cosD * Math.cos(saatAcisi);
  if (sinYukseklik <= EN_DUSUK_YUKSEKLIK) return 0;
  const dogrudan = 0.74 ** ((1 / sinYukseklik) ** 0.678);
  const e = (ENLEM - PANEL_EGIMI) * RAD;
  const cosGelis = Math.max(0, Math.sin(e) * sinD + Math.cos(e) * cosD * Math.cos(saatAcisi));
  return dogrudan * cosGelis + 0.1 * Math.sqrt(sinYukseklik);
}

const ORNEK = 12;
const hamSaatlik = Array.from({ length: SAAT_SAYISI }, (_, s) => {
  let t = 0;
  for (let k = 0; k < ORNEK; k++) t += anlikGuc(s + (k + 0.5) / ORNEK);
  return t / ORNEK;
});
/** En berrak günün tepe saatinde kurulu güce oran. */
const TEPE = 0.84;
const olcek = TEPE / Math.max(...hamSaatlik);
const bindeBir = (v: number) => Math.round(v * 1000) / 1000;
/** Evirici eşiği: kurulu gücün binde beşinin altı sıfır sayılır (şafak ve alacakaranlık kırıntısı çizilmez). */
const esik = (v: number) => (v < 0.005 ? 0 : v);

/** Açık gök tavanı: saatlik ortalama, kurulu güce oran (en berrak gün). */
export const ACIK_GOK: readonly number[] = hamSaatlik.map((v) => esik(v * olcek));

/* ── gün tarifi ── */
type Carpanlar = Readonly<Record<number, number>>;
interface GunTarifi { berraklik: number; tahmin: number; tahminSaat?: Carpanlar; gercekSaat?: Carpanlar }

const GUNLER: readonly GunTarifi[] = [
  // Pzt — hafif puslu açık gün; sabah pus beklenenden kalın, öğleden sonra beklenen bulut gelmedi
  { berraklik: 0.96, tahmin: 0.97, tahminSaat: { 15: 0.87 }, gercekSaat: { 9: 0.86, 10: 0.89, 15: 0.97 } },
  // Sal («Dün», uzlaştırma günü) — sabah pusu beklenenden geç dağıldı (eksik üretim), öğleden sonra beklenen bulut gelmedi
  // (fazla üretim). Sapmalar öğlen diliminin iki yanındadır: gerçekleşenin tepesi de 12:00–13:00 diliminde kalır.
  { berraklik: 1, tahmin: 0.99, tahminSaat: { 14: 0.9, 15: 0.89 }, gercekSaat: { 9: 0.88, 10: 0.87, 14: 0.985, 15: 0.97 } },
  // Çar («Bugün») — sabah sisi erken dağıldı, ardından iki saat ince bulut (yükseliş kırılmadan, biraz geriden gelir);
  // öğleden sonra parçalı bulut bekleniyor
  { berraklik: 0.97, tahmin: 0.99, tahminSaat: { 8: 0.84, 14: 0.95, 15: 0.93, 16: 0.93 }, gercekSaat: { 8: 0.98, 9: 0.9, 10: 0.92 } },
  // Per («Yarın», teslim günü) — açık gün; ince yüksek bulut olasılığı tahmini tavanın biraz altında tutar (aralık iki yöne de açılır)
  { berraklik: 1, tahmin: 0.95 },
  // Cum — bulutlu gün
  { berraklik: 0.98, tahmin: 0.75, tahminSaat: { 7: 0.62, 8: 0.66, 9: 0.72, 10: 0.78, 11: 0.76, 13: 0.74, 14: 0.72, 15: 0.68, 16: 0.7, 17: 0.66 } },
];

/** Aralık modeli: taban belirsizlik + ufuk başına artış + bulutluluk payı (hepsi tahmine oran). */
const ARALIK_TABAN = 0.035, ARALIK_GUNLUK = 0.045, ARALIK_BULUT = 0.6, ARALIK_UST_PAYI = 0.9;

function hesapla(): readonly SaatDegeri[] {
  const cikti: SaatDegeri[] = [];
  GUNLER.forEach((g, gun) => {
    for (let saat = 0; saat < SAAT_SAYISI; saat++) {
      const tavan = bindeBir(esik(ACIK_GOK[saat] * g.berraklik));
      const tb = g.tahminSaat?.[saat] ?? g.tahmin;
      const gecmis = gun < BUGUN || (gun === BUGUN && saat <= SIMDI_SAATI);
      const simdi = gun === BUGUN && saat === SIMDI_SAATI;
      const gercek = gecmis ? bindeBir(esik(tavan * (g.gercekSaat?.[saat] ?? tb))) : null;
      // şimdi anında tahmin ölçüme çapalıdır: iki çizgi aynı noktada buluşur
      const tahmin = simdi && gercek !== null ? gercek : bindeBir(esik(tavan * tb));
      // ufuk (gün): geçmiş saatlerin değeri bir gün önceden verilmiş tahmindir; gelecek saatler şimdiden ölçülür
      const ufuk = gecmis ? (simdi ? 0 : 1) : ((gun - BUGUN) * SAAT_SAYISI + saat - SIMDI_SAATI) / SAAT_SAYISI;
      const pay = ARALIK_TABAN + ARALIK_GUNLUK * ufuk + ARALIK_BULUT * (1 - tb);
      const kotumser = bindeBir(Math.max(0, tahmin * (1 - pay)));
      const iyimser = bindeBir(Math.max(tahmin, Math.min(tavan, tahmin * (1 + pay * ARALIK_UST_PAYI))));
      cikti.push({ gun, saat, tahmin, kotumser, iyimser, gercek, tavan });
    }
  });
  return cikti;
}

const AKIS = hesapla();

/** Beş günün tamamı: gün × saat sırasıyla 120 değer. */
export function akis(): readonly SaatDegeri[] {
  return AKIS;
}

/** Tek günün 24 saati. */
export function gunVerisi(gun: number): readonly SaatDegeri[] {
  return AKIS.slice(gun * SAAT_SAYISI, (gun + 1) * SAAT_SAYISI);
}

export interface ProgramSaati { saat: number; program: number; kotumser: number; iyimser: number; eak: number }

/** Teslim günü («Yarın»): saatlik program = tahminin beklenen değeri; aralık ve EAK aynı saatin sınırları. */
export function teslimGunu(): readonly ProgramSaati[] {
  return gunVerisi(TESLIM_GUNU).map((d) => ({ saat: d.saat, program: d.tahmin, kotumser: d.kotumser, iyimser: d.iyimser, eak: EAK_ORANI }));
}

export type FarkYonu = "eksik" | "fazla" | "esit";
export interface UzlastirmaSaati { saat: number; program: number; gercek: number; fark: number; yon: FarkYonu }

/** Uzlaştırma panosunun saat aralığı: 05:00–20:00 (on beş saat dilimi; gün doğumu ve batımı içeride). Dilimler üçer
 *  saatlik eksen işaretlerine (06 · 09 · 12 · 15 · 18) oturur: her işaret bir dilimin BAŞLANGIÇ sınırıdır. */
export const UZLASTIRMA_SAATLERI = [5, 19] as const;

/** Uzlaştırma günü («Dün»): saatlik program (bir gün önceden verilmiş tahmin) ve gerçekleşen; fark yüzde puanıdır. */
export function uzlastirmaGunu(): readonly UzlastirmaSaati[] {
  return gunVerisi(UZLASTIRMA_GUNU)
    .filter((d) => d.saat >= UZLASTIRMA_SAATLERI[0] && d.saat <= UZLASTIRMA_SAATLERI[1])
    .map((d) => {
      const gercek = d.gercek ?? 0;
      const fark = bindeBir(gercek - d.tahmin);
      return { saat: d.saat, program: d.tahmin, gercek, fark, yon: fark < 0 ? "eksik" : fark > 0 ? "fazla" : "esit" };
    });
}
