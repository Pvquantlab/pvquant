// Canlı grafiklerin imleç motoru (grafikler/oynatma.ts): tek saat, sahte zaman ve sahte kare kuyruğuyla sınanır.
// Tarayıcı gerekmez: motor saati ve requestAnimationFrame'i dışarıdan alır (useCanliOynatma gerçeklerini verir).
// Tuval motorunda grafik her karede doludur; canlı olan yalnız imleçtir (sakin akış, kullanıcıya sabitleme, 1,2 sn tutma).
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import type { Adimlar, OynatmaDurumu } from "../../src/features/vitrin/grafikler/oynatma.ts";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);   // uzantısız göreli içe aktarmalar (.ts) çözülsün

const { TUTMA_MS, ilkDurum, oynatmaMotoru, sonrakiSekme } = await import("../../src/features/vitrin/grafikler/oynatma.ts");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");

/** Sahte ortam: zaman elle ilerler; her 16 ms'de bekleyen kare çalışır. */
function ortamKur() {
  let an = 0, sira = 0;
  const kuyruk = new Map<number, () => void>();
  return {
    ortam: {
      simdi: () => an,
      kareIste: (geri: () => void) => { kuyruk.set(++sira, geri); return sira; },
      kareIptal: (k: number) => { kuyruk.delete(k); },
    },
    bekleyen: () => kuyruk.size,
    /** Kare çalışmadan zamanı ileri alır (arka plandaki sekme). */
    atla(ms: number) { an += ms; },
    ilerle(ms: number) {
      for (let kalan = ms; kalan > 0; kalan -= 16) {
        an += Math.min(16, kalan);
        const isler = [...kuyruk.values()];
        kuyruk.clear();
        for (const is of isler) is();
      }
    },
  };
}
const DUZ: Adimlar = { adet: 20, odak: 10, sayfa: 5, sure: 10000 };
function kur(g: Adimlar = DUZ) {
  const o = ortamKur(), bildirimler: OynatmaDurumu[] = [], turlar: number[] = [];
  const motor = oynatmaMotoru({ ...g, ortam: o.ortam, bildir: (d) => bildirimler.push(d), dongu: (t) => turlar.push(t) });
  return { ...o, motor, bildirimler, turlar };
}

test("açılış: imleç odak adımının ortasında; görünür olana dek kare istenmez (ekran dışında işlemci harcanmaz)", () => {
  assert.deepEqual(ilkDurum(DUZ), { konum: 0.525, adim: 10, elde: false, oynuyor: true, hareket: true, tur: 0 });
  const t = kur();
  assert.deepEqual(t.motor.durum(), ilkDurum(DUZ), "motorun ilk durumu sunucuda çizilen şeritle aynı");
  assert.equal(t.bekleyen(), 0);
  t.ilerle(500);
  assert.equal(t.bildirimler.length, 0);
  t.motor.gorunur(true);
  assert.equal(t.bekleyen(), 1, "tek kare isteği");
  t.motor.gorunur(true);
  assert.equal(t.bekleyen(), 1, "aynı bildirim ikinci kare açmaz");
});

test("sakin akış: imleç sabit hızla sağa akar, uçta baştan başlar ve tur sayılır; kare başına tek bildirim", () => {
  const t = kur();
  t.motor.gorunur(true);
  const ilk = t.motor.durum().konum;
  t.ilerle(1600);
  const d = t.motor.durum();
  assert.ok(Math.abs(d.konum - (ilk + 0.16)) < 1e-9, `1,6 sn → +0,16: ${d.konum}`);
  assert.equal(d.adim, 13);
  // kare kare: konum hiç geri gitmez, adım atlamaz
  const konumlar = t.bildirimler.map((b) => b.konum);
  for (let i = 1; i < konumlar.length; i++) assert.ok(konumlar[i] > konumlar[i - 1] && konumlar[i] - konumlar[i - 1] < 0.002, `kare ${i}`);
  assert.equal(t.bildirimler.length, 1 + 100, "görünür bildirimi + 100 kare");
  // tur sonu
  t.ilerle(3200);
  assert.deepEqual(t.turlar, [1]);
  assert.ok(t.motor.durum().konum < 0.01, `baştan: ${t.motor.durum().konum}`);
  assert.equal(t.motor.durum().tur, 1);
  t.ilerle(10000);
  assert.deepEqual(t.turlar, [1, 2]);
});

test("ekrandan çıkınca ve duraklatınca zaman donar; dönünce kaldığı yerden sürer; arka plandaki süre atlanmaz", () => {
  const t = kur();
  t.motor.gorunur(true);
  t.ilerle(800);
  const once = t.motor.durum().konum;
  t.motor.gorunur(false);
  assert.equal(t.bekleyen(), 0, "kare bırakıldı");
  t.ilerle(5000);
  assert.equal(t.motor.durum().konum, once);
  t.motor.gorunur(true);
  t.ilerle(16);
  assert.ok(t.motor.durum().konum - once < 0.002, "aradaki 5 sn sayılmadı");
  // duraklat
  t.motor.dugme();
  assert.equal(t.motor.durum().oynuyor, false);
  assert.equal(t.bekleyen(), 0);
  const duran = t.motor.durum().konum;
  t.ilerle(3000);
  assert.equal(t.motor.durum().konum, duran);
  t.motor.dugme();
  assert.equal(t.motor.durum().oynuyor, true);
  // sekme arkadayken biriken süre tek karede en çok 100 ms sayılır
  t.atla(60000);
  t.ilerle(16);
  assert.ok(t.motor.durum().konum - duran < 0.02, `sıçrama yok: ${t.motor.durum().konum - duran}`);
});

test("tarama: imleç kullanıcının konumuna HEMEN sabitlenir; bırakılınca 1,2 sn bekler, akış o konumdan sürer", () => {
  assert.equal(TUTMA_MS, 1200);
  const t = kur();
  t.motor.gorunur(true);
  t.ilerle(400);
  t.motor.tara(0.21);
  assert.deepEqual([t.motor.durum().konum, t.motor.durum().adim, t.motor.durum().elde], [0.21, 4, true], "aynı çağrıda, kare beklemeden");
  assert.equal(t.bekleyen(), 0, "eldeyken kare istenmez");
  t.ilerle(4000);
  assert.equal(t.motor.durum().konum, 0.21, "kullanıcı tutarken akış imleci götürmez");
  const adet = t.bildirimler.length;
  t.motor.tara(0.21);
  assert.equal(t.bildirimler.length, adet, "aynı konum yeniden bildirilmez");
  t.motor.tara(-3); assert.equal(t.motor.durum().konum, 0);
  t.motor.tara(7); assert.deepEqual([t.motor.durum().konum, t.motor.durum().adim], [1, 19], "uçlar sıkıştırılır");
  t.motor.tara(0.6);
  t.motor.birak();
  assert.equal(t.motor.durum().elde, false);
  t.ilerle(TUTMA_MS - 32);
  assert.equal(t.motor.durum().konum, 0.6, "tutma süresince yerinde");
  t.ilerle(64);
  const sonra = t.motor.durum().konum;
  assert.ok(sonra >= 0.6 && sonra < 0.61, `akış bırakılan konumdan sürer, geri sıçramaz: ${sonra}`);
  t.ilerle(1000);
  assert.ok(Math.abs(t.motor.durum().konum - sonra - 0.1) < 0.005);
  // tutma sırasında yeniden dokunma: sayaç baştan
  t.motor.tara(0.3); t.motor.birak(); t.ilerle(800); t.motor.tara(0.32); t.motor.birak(); t.ilerle(800);
  assert.equal(t.motor.durum().konum, 0.32);
});

test("duraklatılmışken tarama çalışır; bırakılan imleç yerinde kalır, oynatınca oradan akar", () => {
  const t = kur();
  t.motor.gorunur(true);
  t.motor.dugme();
  t.motor.tara(0.4); t.motor.birak();
  t.ilerle(5000);
  assert.deepEqual([t.motor.durum().konum, t.motor.durum().oynuyor], [0.4, false]);
  t.motor.dugme();
  t.ilerle(TUTMA_MS + 500);
  assert.ok(t.motor.durum().konum > 0.4 && t.motor.durum().konum < 0.46);
});

test("klavye: oklar adım adım gezer, sayfa ve uç tuşları çalışır; işlenmeyen tuş sayfaya bırakılır", () => {
  const t = kur();
  t.motor.gorunur(true);
  assert.equal(t.motor.tus("ArrowRight"), true);
  assert.deepEqual([t.motor.durum().adim, t.motor.durum().konum, t.motor.durum().elde], [11, 0.575, true], "adımın ortasına");
  t.motor.tus("ArrowLeft"); t.motor.tus("ArrowLeft");
  assert.equal(t.motor.durum().adim, 9);
  t.motor.tus("PageUp"); assert.equal(t.motor.durum().adim, 14);
  t.motor.tus("PageDown"); t.motor.tus("PageDown"); assert.equal(t.motor.durum().adim, 4);
  t.motor.tus("Home"); assert.equal(t.motor.durum().adim, 0);
  t.motor.tus("ArrowLeft"); assert.equal(t.motor.durum().adim, 0, "uçta durur");
  t.motor.tus("End"); assert.equal(t.motor.durum().adim, 19);
  t.motor.tus("ArrowUp"); assert.equal(t.motor.durum().adim, 19);
  for (const ad of ["a", "Tab", "Enter", " "]) assert.equal(t.motor.tus(ad), false, ad);
  t.ilerle(3000);
  assert.equal(t.motor.durum().adim, 19, "odak grafikteyken akış imleci götürmez");
  assert.equal(t.motor.tus("Escape"), true, "tutuşu bırakır");
  assert.equal(t.motor.durum().elde, false);
  assert.equal(t.motor.tus("Escape"), false);
});

test("hareket azaltma: hiç kare istenmez, imleç odak adımında durur; tarama ve klavye yine çalışır", () => {
  const t = kur();
  t.motor.hareketAzalt(true);
  t.motor.gorunur(true);
  assert.equal(t.bekleyen(), 0);
  assert.deepEqual(t.motor.durum(), { ...ilkDurum(DUZ), hareket: false });
  t.ilerle(20000);
  assert.equal(t.bekleyen(), 0);
  assert.equal(t.motor.durum().adim, 10);
  t.motor.tara(0.9);
  assert.equal(t.motor.durum().adim, 18);
  t.motor.birak();
  assert.equal(t.motor.durum().adim, 10, "bırakınca odağa döner (sayacak kare yok)");
  t.motor.tus("ArrowRight");
  assert.equal(t.motor.durum().adim, 11);
  t.motor.hareketAzalt(false);
  assert.equal(t.motor.durum().hareket, true);
});

test("zaman eğrisi: akış geceyi hızlı geçer; bırakılan imleç eğrinin tersiyle aynı konumdan sürer", () => {
  const kare = (u: number) => u * u;
  const t = kur({ ...DUZ, zaman: kare });
  t.motor.gorunur(true);
  assert.ok(Math.abs(t.motor.durum().konum - 0.525) < 1e-5, "açılış konumu eğriden bağımsız");
  t.motor.tara(0.25); t.motor.birak();
  t.ilerle(TUTMA_MS + 16);
  assert.ok(Math.abs(t.motor.durum().konum - 0.25) < 0.003, `sıçrama yok: ${t.motor.durum().konum}`);
  t.ilerle(1000);
  assert.ok(Math.abs(t.motor.durum().konum - kare(0.6)) < 0.004, `t = 0,5 + 0,1 → ${t.motor.durum().konum}`);
  // gerçek tahmin görünümü: üç günün gece dilimleri toplam sürenin küçük parçası
  const m = tahminModeli();
  const gece = [[0, 6 / 72], [20 / 72, 30 / 72], [44 / 72, 54 / 72]].reduce((a, [x0, x1]) => {
    let s = 0;
    for (let i = 0; i < 2000; i++) { const k = m.zaman!(i / 2000); if (k >= x0 && k < x1) s++; }
    return a + s / 2000;
  }, 0);
  assert.ok(gece < 0.12, `gece payı ${gece}`);
  for (let i = 1; i <= 200; i++) assert.ok(m.zaman!(i / 200) > m.zaman!((i - 1) / 200), "tekdüze artan");
});

test("görünüm devri (hero sekmesi): yeni görünümün adımlarıyla en soldan akar; yok edilen motor susar", () => {
  const t = kur(programModeli());
  t.motor.gorunur(true);
  t.motor.tara(0.9);
  t.motor.sifirla(sapmaModeli(), true);
  assert.deepEqual([t.motor.durum().konum, t.motor.durum().adim, t.motor.durum().elde], [0, 0, false]);
  assert.equal(t.bekleyen(), 1, "akış sürer");
  t.motor.sifirla(tahminModeli());
  assert.equal(t.motor.durum().adim, tahminModeli().odak, "baştan değilse odak adımı");
  const adet = t.bildirimler.length;
  t.motor.yokEt();
  assert.equal(t.bekleyen(), 0);
  t.motor.tara(0.5); t.ilerle(500);
  assert.equal(t.bildirimler.length, adet, "yok edilen motor bildirmez");
});

test("hero sekme döndürme: kullanıcı seçmediyse her tur sonunda sıradaki sekme; seçtiyse sabit", () => {
  assert.deepEqual([0, 1, 2].map((s) => sonrakiSekme(s, 3, false)), [1, 2, 0]);
  assert.deepEqual([0, 1, 2].map((s) => sonrakiSekme(s, 3, true)), [null, null, null]);
});

test("tur süreleri sakin: saat başına en az bir saniye; hiçbir görünüm 30 saniyeyi aşmaz", () => {
  for (const m of [tahminModeli(), programModeli(), sapmaModeli()]) {
    assert.ok(m.sure >= 15000 && m.sure <= 30000, `${m.tur}: ${m.sure}`);
    assert.ok(m.odak >= 0 && m.odak < m.adet && m.sayfa >= 1, m.tur);
  }
  assert.ok(programModeli().sure / programModeli().adet >= 1000);
});
