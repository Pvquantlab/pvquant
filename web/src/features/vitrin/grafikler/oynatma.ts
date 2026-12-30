import { indeksBul, sikistir, ters } from "./olcek";

/** Canlı imleç motoru — saf mantık (React ve tarayıcı nesnesi yok; saat ve kare isteği dışarıdan verilir, bu yüzden
 *  node:test içinde sahte saatle sınanır: test/vitrin/grafik-oynatma.test.ts).
 *  Grafik HER karede tam doludur (çizim cizim.ts'te); canlı olan yalnız imleçtir: gün içinde sakin bir ritimle soldan sağa
 *  akar, uca varınca baştan başlar. Motor yalnız ekrandayken ve kullanıcı izin veriyorken kare ister:
 *   - ekrandan çıkınca durur (işlemci ve pil harcamaz), dönünce kaldığı yerden sürer;
 *   - «Duraklat» zamanı dondurur;
 *   - fare, parmak ya da klavye imleci kullanıcının konumuna sabitler; bırakılınca TUTMA süresi kadar orada bekler, sonra
 *     akış bırakıldığı konumdan sürer (imleç geri sıçramaz);
 *   - hareket azaltma tercihi açıkken hiç kare istenmez: imleç odak adımında durur, tarama yine çalışır.
 *  Akış zamanı ile konum ayrıdır: görünüm bir zaman eğrisi verirse gece hızlı geçilir. */
export const TUTMA_MS = 1200;
/** Sekme arkadayken biriken süre tek karede atlanmaz. */
const EN_UZUN_KARE_MS = 100;

export interface OynatmaDurumu {
  /** İmlecin yatay konumu (0–1). */
  konum: number;
  /** Konumun düştüğü adım: şerit ve ekran okuyucu bunu okur. */
  adim: number;
  /** İmleç kullanıcıda mı (fare, parmak, klavye). */
  elde: boolean;
  /** Akış sürüyor mu (düğme «Duraklat» mı gösterir). */
  oynuyor: boolean;
  /** Hareket serbest mi; değilse oynatma denetimi çizilmez. */
  hareket: boolean;
  /** Tamamlanan tur sayısı. */
  tur: number;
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
  sayfa: number;
  sure: number;
  zaman?(u: number): number;
}

export interface MotorAyari extends Adimlar {
  ortam: Ortam;
  /** Her durum değişiminde (akışta her karede) çağrılır. */
  bildir(durum: OynatmaDurumu): void;
  /** Bir tur tamamlandığında (hero sekme döndürme buradan tetiklenir). */
  dongu?(tur: number): void;
}

export interface Motor {
  durum(): OynatmaDurumu;
  gorunur(evet: boolean): void;
  hareketAzalt(evet: boolean): void;
  /** Duraklat / Oynat. */
  dugme(): void;
  /** İmleci konuma (0–1) sabitler. */
  tara(konum: number): void;
  /** Tutuşu bırakır: TUTMA süresi sonra akış o konumdan sürer. */
  birak(): void;
  /** Klavye: işlenen tuşta true döner. */
  tus(ad: string): boolean;
  /** Yeni görünüm devralır: `bastan` ise akış en soldan, değilse odak adımından başlar. */
  sifirla(gorunum: Adimlar, bastan?: boolean): void;
  yokEt(): void;
}

/** Görünümün açılış durumu: imleç odak adımının ortasında (sunucuda ve ilk karede çizilen şerit bunu okur). */
export const ilkDurum = (g: Adimlar): OynatmaDurumu => ({ konum: (g.odak + 0.5) / g.adet, adim: g.odak, elde: false, oynuyor: true, hareket: true, tur: 0 });

export function oynatmaMotoru(ayar: MotorAyari): Motor {
  const { ortam } = ayar;
  let g: Adimlar = ayar;
  const orta = (i: number) => (i + 0.5) / g.adet;
  const zamanaCevir = (konum: number) => (g.zaman ? ters(g.zaman, konum) : konum);
  /** Akışın zamanı (0–1). */
  let t = zamanaCevir(orta(g.odak));
  let tur = 0, tutma = 0;
  let gorunur = false, azalt = false, duraklatildi = false, bitti = false;
  let imlec: number | null = null, tutuluyor = false;
  let kare: number | null = null, sonAn: number | null = null;

  const akisKonumu = () => (g.zaman ? sikistir(g.zaman(t)) : t);
  /** Kare gerekir mi: akış sürüyorsa ya da bırakılmış imleç tutma süresini sayıyorsa. */
  const calismali = () => !bitti && gorunur && !azalt && !duraklatildi && (imlec === null || !tutuluyor);

  function durum(): OynatmaDurumu {
    const konum = azalt && imlec === null ? orta(g.odak) : imlec ?? akisKonumu();
    return { konum, adim: indeksBul(konum, g.adet), elde: imlec !== null && tutuluyor, oynuyor: !duraklatildi, hareket: !azalt, tur };
  }
  const bildir = () => { if (!bitti) ayar.bildir(durum()); };

  function adim() {
    kare = null;
    const an = ortam.simdi(), dt = Math.min(EN_UZUN_KARE_MS, Math.max(0, an - (sonAn ?? an)));
    sonAn = an;
    if (imlec !== null) {
      tutma -= dt;
      // tutma bitti: akış imlecin bırakıldığı konumdan sürer
      if (tutma <= 0) { t = zamanaCevir(imlec); imlec = null; }
    } else {
      t += dt / g.sure;
      if (t >= 1) { t -= 1; tur++; ayar.dongu?.(tur); }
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
  /** Durum değişti: çalışması gerekiyorsa kare iste, gerekmiyorsa bırak; her durumda yeni durumu bildir. */
  function guncelle() {
    if (calismali()) planla(); else durdur();
    bildir();
  }
  function sabitle(konum: number) {
    imlec = sikistir(konum); tutuluyor = true;
    guncelle();
  }

  return {
    durum,
    gorunur(evet) { if (gorunur === evet) return; gorunur = evet; guncelle(); },
    hareketAzalt(evet) { if (azalt === evet) return; azalt = evet; if (evet && !tutuluyor) imlec = null; guncelle(); },
    dugme() { duraklatildi = !duraklatildi; guncelle(); },
    tara(konum) { if (tutuluyor && imlec === sikistir(konum)) return; sabitle(konum); },
    birak() {
      if (imlec === null || !tutuluyor) return;
      tutuluyor = false; tutma = TUTMA_MS;
      // kare akmıyorsa (hareket azaltma) tutma sayılamaz: imleç hemen odağa döner; duraklatılmışsa bırakıldığı yerde kalır
      if (azalt) imlec = null;
      guncelle();
    },
    tus(ad) {
      const simdiki = durum().adim;
      if (ad === "Escape") {
        if (imlec === null) return false;
        t = zamanaCevir(imlec); imlec = null; tutuluyor = false; guncelle();
        return true;
      }
      const yeni = ad === "ArrowLeft" || ad === "ArrowDown" ? simdiki - 1 : ad === "ArrowRight" || ad === "ArrowUp" ? simdiki + 1 : ad === "PageDown" ? simdiki - g.sayfa : ad === "PageUp" ? simdiki + g.sayfa
        : ad === "Home" ? 0 : ad === "End" ? g.adet - 1 : null;
      if (yeni === null) return false;
      sabitle(orta(sikistir(yeni, 0, g.adet - 1)));
      return true;
    },
    sifirla(yeni, bastan = false) {
      g = yeni; imlec = null; tutuluyor = false;
      t = bastan ? 0 : zamanaCevir(orta(g.odak));
      guncelle();
    },
    yokEt() { bitti = true; durdur(); },
  };
}

/** Hero konsolunun sekme döndürme kuralı: kullanıcı bir sekme seçtiyse konsol o sekmede sabitlendidir; seçmediyse her turun
 *  sonunda sıradaki sekmeye geçer. Dönmeyecekse null. */
export function sonrakiSekme(secili: number, adet: number, sabitlendi: boolean): number | null {
  return sabitlendi ? null : (secili + 1) % adet;
}
