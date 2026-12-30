/** Canlı oynatma motoru — saf mantık (React ve tarayıcı nesnesi yok; saat ve kare isteği dışarıdan verilir, bu yüzden
 *  node:test içinde sahte saatle sınanır: test/vitrin/grafik-oynatma.test.ts).
 *  Döngü: AKIŞ (soldan sağa tarama) → BEKLEME (tam görünüm) → SOLMA (parlak katman söner) → baştan.
 *  Tuval hiçbir karede boş değildir: tam günün serisi kısık tonda («zemin» katmanı) her zaman çizilidir; akış onun üstünde
 *  parlak katmanı soldan sağa açar. Zemin yalnız görünüm değişirken (perde) söner.
 *  Motor yalnız ekrandayken ve kullanıcı izin veriyorken kare ister:
 *   - ekrandan çıkınca durur (işlemci ve pil harcamaz), dönünce kaldığı yerden sürer;
 *   - kullanıcı «Duraklat»a basınca ya da grafiği tararken (fare, parmak, klavye) zaman donar ve grafik tam görünüme açılır;
 *     tarama bitince açılım yumuşakça geri çekilir, akış KALDIĞI YERDEN sürer;
 *   - hareket azaltma tercihi açıkken hiç kare istenmez: grafik eksiksiz son karededir, tarama yine çalışır.
 *  Akış zamanı ile tuval konumu ayrıdır: görünüm bir zaman eğrisi verirse (gorunum.ts) gece adımları hızlı geçilir,
 *  süre üretim penceresine harcanır; motor eğrinin ne olduğunu bilmez, yalnız uygular.
 *  Görünüm değişimi (kullanıcının sekme seçimi) perdeyle yapılır: çizim kısa sürede söner, yeni görünüm sönmüş tuvalde
 *  devralır ve baştan akar — dolu grafik tek karede boş tuvale kesilmez. */
export const SURE = { akis: 6000, bekleme: 2600, solma: 500, acilim: 280, gecis: 160, vurgu: 220, nabiz: 1800 } as const;
export const DONGU_MS = SURE.akis + SURE.bekleme + SURE.solma;
/** İlk ekran (hero) tam görünümle açılır: döngü BEKLEME evresinin sonuna yakın başlar, kısa süre sonra baştan akar. */
const ILK_BEKLEME_MS = 1400;
/** Sekme arkadayken biriken süre tek karede atlanmaz. */
const EN_UZUN_KARE_MS = 100;

export type Evre = "akis" | "bekleme" | "solma";

export interface OynatmaDurumu {
  /** Görünür açıklık (0–1): akış konumu + tarama / duraklatma açılımı. */
  ilerleme: number;
  /** Akışın tuvaldeki konumu (0–1, zaman eğrisinden geçmiş): öncü nokta ve «aktif saat» bundan okunur. */
  akis: number;
  /** Seri katmanının opaklığı: SOLMA evresinde ve görünüm değişirken (perde) 1'den 0'a iner. */
  opaklik: number;
  /** Kısık tam gün katmanının açıklığı (0–1): yalnız görünüm değişirken (perde) iner; döngünün SOLMA evresinde 1 kalır. */
  zemin: number;
  evre: Evre;
  /** Etkin saat vurgusunun (dikey bant, seçili parça, fark çerçevesi) açıklığı (0–1). Akışın başında belirir, sonunda
   *  söner, odak saatinde yeniden belirir: bant akışın son saatinden odak saatine tek karede sıçramaz. Tarama ve
   *  duraklatmada tamdır. */
  vurgu: number;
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
export const TAM_DURUM: OynatmaDurumu = { ilerleme: 1, akis: 1, opaklik: 1, zemin: 1, evre: "bekleme", vurgu: 1, imlec: null, nabiz: 0, oynuyor: true, hareket: true, tur: 0 };

const sikistir = (v: number) => Math.min(1, Math.max(0, v));
const yumusak = (u: number) => u * u * (3 - 2 * u);
/** Akış eğrisi: uçlarda hafif yumuşama, ortada sabit hız (zaman ekseni düzgün taranır). */
const akisEgrisi = (u: number) => u + (yumusak(u) - u) * 0.45;

/** Döngü zamanından (ms) evre, akış ilerlemesi, opaklık ve etkin saat vurgusunun açıklığı. */
export function kareHesapla(t: number): { evre: Evre; akis: number; opaklik: number; vurgu: number } {
  if (t < SURE.akis) return { evre: "akis", akis: akisEgrisi(sikistir(t / SURE.akis)), opaklik: 1, vurgu: yumusak(sikistir(Math.min(t, SURE.akis - t) / SURE.vurgu)) };
  if (t < SURE.akis + SURE.bekleme) return { evre: "bekleme", akis: 1, opaklik: 1, vurgu: yumusak(sikistir((t - SURE.akis) / SURE.vurgu)) };
  return { evre: "solma", akis: 1, opaklik: 1 - yumusak(sikistir((t - SURE.akis - SURE.bekleme) / SURE.solma)), vurgu: 1 };
}

export interface Ortam {
  simdi(): number;
  kareIste(geri: () => void): number;
  kareIptal(kimlik: number): void;
}

/** Bir görünümün motora verdiği bilgiler (gorunum.ts modelleri bu biçimdedir). */
export interface Adimlar {
  adet: number;
  odak: number;
  /** Sayfa tuşlarının adımı (çok günlü akışta bir gün, tek günde altı saat). */
  sayfa: number;
  /** Akış zamanı (0–1) → tuval konumu (0–1); verilmezse zaman konuma eşittir. Tekdüze artmalı, 0'da 0 ve 1'de 1 olmalı. */
  zaman?(u: number): number;
}

export interface MotorAyari extends Adimlar {
  /** «bas»: boş tuvalden akar (ekrana girince); «bekleme»: tam görünümle açılır, kısa bekleyip baştan akar. */
  baslangic: "bas" | "bekleme";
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
  /** Yeni görünüm hemen devralır: akış sıfırdan başlar (perdesiz; kısık zemin tek karede değişir). */
  sifirla(gorunum: Adimlar): void;
  /** Yeni görünüme perdeyle geçiş (kullanıcının sekme seçimi): çizim söner, `uygula` sönmüş tuvalde çağrılır ve yeni
   *  görünümü döndürür, akış sıfırdan başlar. Kare akmıyorsa (ekran dışı, hareket azaltma) hemen uygulanır. */
  gecis(uygula: () => Adimlar): void;
  yokEt(): void;
}

export function oynatmaMotoru(ayar: MotorAyari): Motor {
  const { ortam } = ayar;
  let adet = ayar.adet, odak = ayar.odak, sayfa = ayar.sayfa, zaman = ayar.zaman;
  let t = ayar.baslangic === "bas" ? 0 : SURE.akis + SURE.bekleme - ILK_BEKLEME_MS;
  let tur = 0, acik = 0, perde = 0, nabizMs = 0;
  let gorunur = false, azalt = false, duraklatildi = false, bitti = false;
  let imlec: number | null = null;
  let bekleyen: (() => Adimlar) | null = null;
  let kare: number | null = null, sonAn: number | null = null;

  const acikHedef = () => (duraklatildi || imlec !== null ? 1 : 0);
  const perdeHedef = () => (bekleyen ? 1 : 0);
  const akiyor = () => !duraklatildi && imlec === null;
  const calismali = () => !bitti && gorunur && !azalt && (akiyor() || acik !== acikHedef() || perde !== perdeHedef());

  function durum(): OynatmaDurumu {
    if (azalt) return { ...TAM_DURUM, imlec, hareket: false, oynuyor: false, tur };
    const k = kareHesapla(t), a = yumusak(acik);
    const konum = zaman ? sikistir(zaman(k.akis)) : k.akis;
    return {
      ilerleme: konum + (1 - konum) * a, akis: konum, opaklik: (k.opaklik + (1 - k.opaklik) * a) * (1 - yumusak(perde)), zemin: 1 - yumusak(perde), evre: k.evre,
      vurgu: k.vurgu + (1 - k.vurgu) * a, imlec, nabiz: (nabizMs % SURE.nabiz) / SURE.nabiz, oynuyor: !duraklatildi, hareket: true, tur,
    };
  }
  function devral(g: Adimlar) {
    adet = g.adet; odak = g.odak; sayfa = g.sayfa; zaman = g.zaman;
    t = 0; acik = duraklatildi ? 1 : 0; imlec = null;
  }
  const bildir = () => { if (!bitti) ayar.bildir(durum()); };

  function adim() {
    kare = null;
    const an = ortam.simdi(), dt = Math.min(EN_UZUN_KARE_MS, Math.max(0, an - (sonAn ?? an)));
    sonAn = an;
    const hedef = acikHedef();
    if (acik !== hedef) acik = hedef > acik ? Math.min(hedef, acik + dt / SURE.acilim) : Math.max(hedef, acik - dt / SURE.acilim);
    if (bekleyen) {
      perde = Math.min(1, perde + dt / SURE.gecis);
      // perde kapandı: yeni görünüm sönmüş tuvalde devralır; perde bundan sonra açılır
      if (perde >= 1) { const uygula = bekleyen; bekleyen = null; devral(uygula()); }
    } else if (perde > 0) perde = Math.max(0, perde - dt / SURE.gecis);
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
    hareketAzalt(evet) {
      if (azalt === evet) return;
      azalt = evet;
      if (evet) {
        durdur();
        if (bekleyen) { const uygula = bekleyen; bekleyen = null; devral(uygula()); }
        acik = acikHedef(); perde = 0;
      }
      guncelle();
    },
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
    sifirla(g) { bekleyen = null; devral(g); guncelle(); },
    gecis(uygula) {
      if (bitti) return;
      if (azalt || !gorunur) { bekleyen = null; perde = 0; devral(uygula()); } else bekleyen = uygula;
      guncelle();
    },
    yokEt() { bitti = true; bekleyen = null; durdur(); },
  };
}

/** Hero konsolunun sekme döndürme kuralı: kullanıcı bir sekme seçtiyse konsol o sekmede sabitlendidir; seçmediyse ilk döngü
 *  açılış sekmesini baştan oynatır, döndürme ikinci döngünün sonunda başlar. Dönmeyecekse null. */
export const ILK_DONME_TURU = 2;
export function sonrakiSekme(secili: number, adet: number, sabitlendi: boolean, tur: number): number | null {
  return sabitlendi || tur < ILK_DONME_TURU ? null : (secili + 1) % adet;
}
