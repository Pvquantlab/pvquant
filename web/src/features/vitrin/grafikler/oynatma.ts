/** Canlı oynatma motoru — saf mantık (React ve tarayıcı nesnesi yok; saat ve kare isteği dışarıdan verilir, bu yüzden
 *  node:test içinde sahte saatle sınanır: test/vitrin/grafik-oynatma.test.ts).
 *  Döngü: AKIŞ (soldan sağa çizim) → BEKLEME (tam görünüm) → SOLMA (yumuşak kapanış) → baştan.
 *  Motor yalnız ekrandayken ve kullanıcı izin veriyorken kare ister:
 *   - ekrandan çıkınca durur (işlemci ve pil harcamaz), dönünce kaldığı yerden sürer;
 *   - kullanıcı «Duraklat»a basınca ya da grafiği tararken (fare, parmak, klavye) zaman donar ve grafik tam görünüme açılır;
 *     tarama bitince açılım yumuşakça geri çekilir, akış KALDIĞI YERDEN sürer;
 *   - hareket azaltma tercihi açıkken hiç kare istenmez: grafik eksiksiz son karededir, tarama yine çalışır. */
export const SURE = { akis: 6000, bekleme: 2600, solma: 500, acilim: 280, nabiz: 1800 } as const;
export const DONGU_MS = SURE.akis + SURE.bekleme + SURE.solma;
/** İlk ekran (hero) tam görünümle açılır: döngü BEKLEME evresinin sonuna yakın başlar, kısa süre sonra baştan akar. */
const ILK_BEKLEME_MS = 1400;
/** Sekme arkadayken biriken süre tek karede atlanmaz. */
const EN_UZUN_KARE_MS = 100;

export type Evre = "akis" | "bekleme" | "solma";

export interface OynatmaDurumu {
  /** Görünür açıklık (0–1): akış ilerlemesi + tarama / duraklatma açılımı. */
  ilerleme: number;
  /** Ham akış ilerlemesi (0–1): öncü nokta ve «aktif saat» bundan okunur. */
  akis: number;
  /** Seri katmanının opaklığı (yalnız SOLMA evresinde 1'den 0'a iner). */
  opaklik: number;
  evre: Evre;
  /** Kullanıcının tarama imleci (adım indeksi) ya da yok. */
  imlec: number | null;
  /** Canlı nokta halkasının evresi (0–1). */
  nabiz: number;
  /** Akış sürüyor mu (düğme «Duraklat» mı gösterir). */
  oynuyor: boolean;
  /** Hareket serbest mi; değilse oynatma denetimi çizilmez. */
  hareket: boolean;
  /** Tamamlanan döngü sayısı. */
  tur: number;
}

/** Sunucuda çizilen ve hareket azaltmada kalınan kare: eksiksiz, keskin son görünüm. */
export const TAM_DURUM: OynatmaDurumu = { ilerleme: 1, akis: 1, opaklik: 1, evre: "bekleme", imlec: null, nabiz: 0, oynuyor: true, hareket: true, tur: 0 };

const sikistir = (v: number) => Math.min(1, Math.max(0, v));
const yumusak = (u: number) => u * u * (3 - 2 * u);
/** Akış eğrisi: uçlarda hafif yumuşama, ortada sabit hız (zaman ekseni düzgün taranır). */
const akisEgrisi = (u: number) => u + (yumusak(u) - u) * 0.45;

/** Döngü zamanından (ms) evre, akış ilerlemesi ve opaklık. */
export function kareHesapla(t: number): { evre: Evre; akis: number; opaklik: number } {
  if (t < SURE.akis) return { evre: "akis", akis: akisEgrisi(sikistir(t / SURE.akis)), opaklik: 1 };
  if (t < SURE.akis + SURE.bekleme) return { evre: "bekleme", akis: 1, opaklik: 1 };
  return { evre: "solma", akis: 1, opaklik: 1 - yumusak(sikistir((t - SURE.akis - SURE.bekleme) / SURE.solma)) };
}

export interface Ortam {
  simdi(): number;
  kareIste(geri: () => void): number;
  kareIptal(kimlik: number): void;
}

export interface MotorAyari {
  /** «bas»: boş tuvalden akar (ekrana girince); «bekleme»: tam görünümle açılır, kısa bekleyip baştan akar. */
  baslangic: "bas" | "bekleme";
  adet: number;
  odak: number;
  /** Sayfa tuşlarının adımı (çok günlü akışta bir gün, tek günde altı saat). */
  sayfa: number;
  ortam: Ortam;
  bildir(durum: OynatmaDurumu): void;
  /** Bir döngü tamamlandığında (sekme döndürme buradan tetiklenir). */
  dongu?(tur: number): void;
}

export interface Motor {
  durum(): OynatmaDurumu;
  gorunur(evet: boolean): void;
  hareketAzalt(evet: boolean): void;
  /** Duraklat / Oynat. */
  dugme(): void;
  taramaBasla(indeks: number): void;
  taramaBitir(): void;
  /** Klavye: işlenen tuşta true döner. */
  tus(ad: string): boolean;
  /** Yeni görünüm (sekme değişimi): akış sıfırdan başlar. */
  sifirla(adet: number, odak: number, sayfa: number): void;
  yokEt(): void;
}

export function oynatmaMotoru(ayar: MotorAyari): Motor {
  const { ortam } = ayar;
  let adet = ayar.adet, odak = ayar.odak, sayfa = ayar.sayfa;
  let t = ayar.baslangic === "bas" ? 0 : SURE.akis + SURE.bekleme - ILK_BEKLEME_MS;
  let tur = 0, acik = 0, nabizMs = 0;
  let gorunur = false, azalt = false, duraklatildi = false, bitti = false;
  let imlec: number | null = null;
  let kare: number | null = null, sonAn: number | null = null;

  const acikHedef = () => (duraklatildi || imlec !== null ? 1 : 0);
  const akiyor = () => !duraklatildi && imlec === null;
  const calismali = () => !bitti && gorunur && !azalt && (akiyor() || acik !== acikHedef());

  function durum(): OynatmaDurumu {
    if (azalt) return { ...TAM_DURUM, imlec, hareket: false, oynuyor: false, tur };
    const k = kareHesapla(t), a = yumusak(acik);
    return {
      ilerleme: k.akis + (1 - k.akis) * a, akis: k.akis, opaklik: k.opaklik + (1 - k.opaklik) * a, evre: k.evre,
      imlec, nabiz: (nabizMs % SURE.nabiz) / SURE.nabiz, oynuyor: !duraklatildi, hareket: true, tur,
    };
  }
  const bildir = () => { if (!bitti) ayar.bildir(durum()); };

  function adim() {
    kare = null;
    const an = ortam.simdi(), dt = Math.min(EN_UZUN_KARE_MS, Math.max(0, an - (sonAn ?? an)));
    sonAn = an;
    const hedef = acikHedef();
    if (acik !== hedef) acik = hedef > acik ? Math.min(hedef, acik + dt / SURE.acilim) : Math.max(hedef, acik - dt / SURE.acilim);
    if (akiyor()) {
      t += dt; nabizMs += dt;
      if (t >= DONGU_MS) { t -= DONGU_MS; tur++; ayar.dongu?.(tur); }
    }
    bildir();
    planla();
  }
  function planla() {
    if (kare !== null || !calismali()) return;
    sonAn ??= ortam.simdi();
    kare = ortam.kareIste(adim);
  }
  function durdur() {
    if (kare !== null) { ortam.kareIptal(kare); kare = null; }
    sonAn = null;
  }
  /** Durum değişti: çalışması gerekiyorsa kare iste, gerekmiyorsa bırak; her durumda yeni kareyi bildir. */
  function guncelle() {
    if (calismali()) planla(); else durdur();
    bildir();
  }

  return {
    durum,
    gorunur(evet) { if (gorunur === evet) return; gorunur = evet; if (!evet) durdur(); guncelle(); },
    hareketAzalt(evet) { if (azalt === evet) return; azalt = evet; if (evet) { durdur(); acik = acikHedef(); } guncelle(); },
    dugme() { duraklatildi = !duraklatildi; guncelle(); },
    taramaBasla(indeks) {
      const yeni = Math.min(adet - 1, Math.max(0, Math.round(indeks)));
      if (yeni === imlec) return;
      imlec = yeni; guncelle();
    },
    taramaBitir() { if (imlec === null) return; imlec = null; guncelle(); },
    tus(ad) {
      const simdiki = imlec ?? odak;
      const yeni = ad === "ArrowLeft" || ad === "ArrowDown" ? simdiki - 1 : ad === "ArrowRight" || ad === "ArrowUp" ? simdiki + 1 : ad === "PageDown" ? simdiki - sayfa : ad === "PageUp" ? simdiki + sayfa
        : ad === "Home" ? 0 : ad === "End" ? adet - 1 : null;
      if (ad === "Escape") { if (imlec === null) return false; imlec = null; guncelle(); return true; }
      if (yeni === null) return false;
      imlec = Math.min(adet - 1, Math.max(0, yeni)); guncelle();
      return true;
    },
    sifirla(yeniAdet, yeniOdak, yeniSayfa) {
      adet = yeniAdet; odak = yeniOdak; sayfa = yeniSayfa;
      t = 0; acik = duraklatildi ? 1 : 0; imlec = null;
      guncelle();
    },
    yokEt() { bitti = true; durdur(); },
  };
}

/** Hero konsolunun sekme döndürme kuralı: kullanıcı bir sekme seçtiyse konsol o sekmede sabitlendidir; seçmediyse ilk döngü
 *  açılış sekmesini baştan oynatır, döndürme ikinci döngünün sonunda başlar. Dönmeyecekse null. */
export const ILK_DONME_TURU = 2;
export function sonrakiSekme(secili: number, adet: number, sabitlendi: boolean, tur: number): number | null {
  return sabitlendi || tur < ILK_DONME_TURU ? null : (secili + 1) % adet;
}
