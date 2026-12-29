// Canlı grafiklerin oynatma motoru (grafikler/oynatma.ts): tek saat, sahte zaman ve sahte kare kuyruğuyla sınanır.
// Tarayıcı gerekmez: motor saati ve requestAnimationFrame'i dışarıdan alır (useCanliOynatma gerçeklerini verir).
import { test } from "node:test";
import assert from "node:assert/strict";
import { DONGU_MS, ILK_DONME_TURU, SURE, TAM_DURUM, kareHesapla, oynatmaMotoru, sonrakiSekme, type OynatmaDurumu } from "../../src/features/vitrin/grafikler/oynatma.ts";

/** Sahte ortam: zaman elle ilerler; her 16 ms'de bekleyen kare çalışır. */
function ortamKur(baslangicAni = 0) {
  let an = baslangicAni, sira = 0;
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
function kur(baslangic: "bas" | "bekleme" = "bas", adet = 24, odak = 12, sayfa = 6, baslangicAni = 0) {
  const o = ortamKur(baslangicAni);
  const kareler: OynatmaDurumu[] = [];
  const turlar: number[] = [];
  const motor = oynatmaMotoru({ baslangic, adet, odak, sayfa, ortam: o.ortam, bildir: (d) => kareler.push(d), dongu: (t) => turlar.push(t) });
  return { ...o, motor, kareler, turlar };
}

test("zaman çizelgesi: yaklaşık 6 sn akış + 2,6 sn bekleme + yumuşak solma; akış 0'dan 1'e tekdüze artar", () => {
  assert.ok(SURE.akis >= 5000 && SURE.akis <= 6500, `akış ${SURE.akis} ms`);
  assert.ok(SURE.bekleme >= 2300 && SURE.bekleme <= 2800, `bekleme ${SURE.bekleme} ms`);
  assert.equal(DONGU_MS, SURE.akis + SURE.bekleme + SURE.solma);
  assert.ok(DONGU_MS >= 9000 && DONGU_MS <= 10000, "hero sekmesi tıklanmazsa 9–10 sn'de döner");
  assert.deepEqual(kareHesapla(0), { evre: "akis", akis: 0, opaklik: 1 });
  let once = -1;
  for (let t = 0; t < SURE.akis; t += 20) {
    const k = kareHesapla(t);
    assert.ok(k.evre === "akis" && k.akis >= once && k.akis >= 0 && k.akis <= 1 && k.opaklik === 1, `t=${t}: ${k.akis}`);
    once = k.akis;
  }
  assert.ok(kareHesapla(SURE.akis - 1).akis > 0.999);
  assert.deepEqual(kareHesapla(SURE.akis + 10), { evre: "bekleme", akis: 1, opaklik: 1 });
  const solma = kareHesapla(SURE.akis + SURE.bekleme + SURE.solma / 2);
  assert.ok(solma.evre === "solma" && solma.akis === 1 && solma.opaklik > 0.2 && solma.opaklik < 0.8);
  assert.ok(kareHesapla(DONGU_MS - 1).opaklik < 0.01, "döngü sonunda çizim sönmüş: baştan akış sıçramasız başlar");
});

test("ilk kare eksiksiz görünümdür: sunucuda ve kabukta çizilen durum (akış bitmiş, tam opak, imleç yok)", () => {
  assert.deepEqual(TAM_DURUM, { ilerleme: 1, akis: 1, opaklik: 1, evre: "bekleme", imlec: null, nabiz: 0, oynuyor: true, hareket: true, tur: 0 });
});

test("görünürlük: ekrana girmeden kare istenmez; girince akar, çıkınca durur, dönünce KALDIĞI yerden sürer", () => {
  const { motor, ilerle, bekleyen } = kur();
  assert.equal(bekleyen(), 0);
  ilerle(2000);
  assert.equal(motor.durum().akis, 0, "görünmezken zaman akmaz");
  motor.gorunur(true);
  assert.equal(bekleyen(), 1);
  ilerle(2000);
  const ara = motor.durum();
  assert.ok(ara.evre === "akis" && ara.akis > 0.2 && ara.akis < 0.5, `akış ${ara.akis}`);
  motor.gorunur(false);
  assert.equal(bekleyen(), 0, "ekran dışında requestAnimationFrame bırakılır");
  ilerle(30_000);
  assert.equal(motor.durum().akis, ara.akis, "ekran dışında geçen süre sayılmaz");
  motor.gorunur(true);
  ilerle(32);
  const sonra = motor.durum().akis;
  assert.ok(sonra >= ara.akis && sonra - ara.akis < 0.02, `geri dönüşte sıçrama yok: ${ara.akis} → ${sonra}`);
});

test("döngü: akış → bekleme → solma → yeniden akış; tur sayacı ve döngü bildirimi", () => {
  const { motor, ilerle, turlar, kareler } = kur();
  motor.gorunur(true);
  ilerle(SURE.akis + 100);
  assert.deepEqual([motor.durum().evre, motor.durum().ilerleme], ["bekleme", 1]);
  ilerle(SURE.bekleme);
  assert.equal(motor.durum().evre, "solma");
  ilerle(SURE.solma + 200);
  assert.deepEqual([motor.durum().evre, motor.durum().tur], ["akis", 1]);
  assert.deepEqual(turlar, [1]);
  ilerle(DONGU_MS);
  assert.deepEqual(turlar, [1, 2]);
  // hiçbir karede sayı bozulmaz
  for (const k of kareler) for (const v of [k.ilerleme, k.akis, k.opaklik, k.nabiz]) assert.ok(Number.isFinite(v) && v >= 0 && v <= 1, JSON.stringify(k));
});

test("hero açılışı: tam görünümle bekler, kısa süre sonra söner ve baştan akar (ilk tur sekme döndürmez)", () => {
  const { motor, ilerle, turlar } = kur("bekleme");
  assert.deepEqual([motor.durum().evre, motor.durum().ilerleme, motor.durum().opaklik], ["bekleme", 1, 1], "ilk kare = kabuktaki kare");
  motor.gorunur(true);
  ilerle(1000);
  assert.equal(motor.durum().evre, "bekleme");
  ilerle(1000);
  assert.ok(motor.durum().evre !== "bekleme", "en geç iki saniyede hareket başlar");
  ilerle(600);
  assert.deepEqual([motor.durum().evre, motor.durum().tur], ["akis", 1]);
  assert.deepEqual(turlar, [1]);
  // döndürme kuralı: ilk tur açılış sekmesini oynatır; kullanıcı seçtiyse hiç dönmez
  assert.equal(ILK_DONME_TURU, 2);
  assert.deepEqual([sonrakiSekme(0, 3, false, 1), sonrakiSekme(0, 3, false, 2), sonrakiSekme(1, 3, false, 3), sonrakiSekme(2, 3, false, 4)], [null, 1, 2, 0]);
  assert.deepEqual([sonrakiSekme(0, 3, true, 2), sonrakiSekme(2, 3, true, 9)], [null, null], "tıklanan sekmede kilitlenir");
});

test("Duraklat / Oynat: duraklayınca eksiksiz görünüm açılır ve zaman donar; oynatınca kaldığı yerden sürer", () => {
  const { motor, ilerle, bekleyen } = kur();
  motor.gorunur(true);
  ilerle(2000);
  const once = motor.durum().akis;
  motor.dugme();
  assert.equal(motor.durum().oynuyor, false);
  ilerle(SURE.acilim + 64);
  assert.deepEqual([motor.durum().ilerleme, motor.durum().opaklik, motor.durum().akis], [1, 1, once], "duraklatılan grafik yarım kalmaz: tamamı okunur");
  assert.equal(bekleyen(), 0, "açılım bitince kare istenmez (boşta işlemci harcanmaz)");
  ilerle(20_000);
  assert.equal(motor.durum().akis, once);
  motor.dugme();
  assert.equal(motor.durum().oynuyor, true);
  ilerle(SURE.acilim + 64);
  const sonra = motor.durum();
  assert.ok(sonra.akis > once && sonra.akis - once < 0.12 && Math.abs(sonra.ilerleme - sonra.akis) < 1e-9, `kaldığı yerden: ${once} → ${sonra.akis}`);
});

test("tarama (fare / parmak): imleç saate kilitlenir, akış durur ve tam görünüm açılır; bırakınca akış kaldığı yerden sürer", () => {
  const { motor, ilerle, turlar } = kur();
  motor.gorunur(true);
  ilerle(1500);
  const once = motor.durum().akis;
  motor.taramaBasla(7.4);
  assert.equal(motor.durum().imlec, 7, "en yakın saate yuvarlanır");
  motor.taramaBasla(99);
  assert.equal(motor.durum().imlec, 23, "son saatte sınırlanır");
  motor.taramaBasla(-4);
  assert.equal(motor.durum().imlec, 0);
  ilerle(DONGU_MS * 2);
  assert.deepEqual([motor.durum().akis, motor.durum().ilerleme, motor.durum().imlec], [once, 1, 0], "tarama sürerken zaman akmaz");
  assert.deepEqual(turlar, [], "taranan konsol sekme döndürmez");
  motor.taramaBitir();
  assert.equal(motor.durum().imlec, null);
  ilerle(SURE.acilim + 64);
  const sonra = motor.durum();
  assert.ok(sonra.oynuyor && sonra.akis > once && sonra.akis - once < 0.12, `kaldığı yerden: ${once} → ${sonra.akis}`);
  // kullanıcı Duraklat'a bastıysa tarama bitince akış BAŞLAMAZ
  motor.dugme();
  motor.taramaBasla(5);
  motor.taramaBitir();
  const donuk = motor.durum().akis;
  ilerle(5000);
  assert.deepEqual([motor.durum().akis, motor.durum().oynuyor, motor.durum().ilerleme], [donuk, false, 1]);
});

test("klavye: ok tuşları saat saat, sayfa tuşları sayfa adımıyla, Home / End uçlara gider; Escape taramayı bırakır", () => {
  const { motor } = kur("bas", 24, 12, 6);
  motor.gorunur(true);
  assert.equal(motor.tus("ArrowRight"), true);
  assert.equal(motor.durum().imlec, 13, "ilk tuş odak saatinden başlar");
  motor.tus("ArrowLeft"); motor.tus("ArrowLeft");
  assert.equal(motor.durum().imlec, 11);
  motor.tus("PageUp");
  assert.equal(motor.durum().imlec, 17);
  motor.tus("PageUp"); motor.tus("PageUp");
  assert.equal(motor.durum().imlec, 23, "son saatte sınırlanır");
  motor.tus("PageDown");
  assert.equal(motor.durum().imlec, 17);
  motor.tus("Home");
  assert.equal(motor.durum().imlec, 0);
  motor.tus("ArrowLeft");
  assert.equal(motor.durum().imlec, 0);
  motor.tus("End");
  assert.equal(motor.durum().imlec, 23);
  motor.tus("ArrowDown");
  assert.equal(motor.durum().imlec, 22, "aşağı ok = sol ok (kaydırıcı kalıbı)");
  motor.tus("ArrowUp");
  assert.equal(motor.durum().imlec, 23, "yukarı ok = sağ ok");
  assert.equal(motor.tus("a"), false, "başka tuşlar sayfaya bırakılır");
  assert.equal(motor.tus("Tab"), false);
  assert.equal(motor.tus("Escape"), true);
  assert.equal(motor.durum().imlec, null);
  assert.equal(motor.tus("Escape"), false, "tarama yokken Escape yutulmaz");
});

test("hareket azaltma: canlandırma yok, kare istenmez, eksiksiz son kare; tarama ve klavye yine çalışır", () => {
  const { motor, ilerle, bekleyen, turlar } = kur();
  motor.hareketAzalt(true);
  motor.gorunur(true);
  assert.equal(bekleyen(), 0);
  ilerle(DONGU_MS * 3);
  assert.deepEqual(motor.durum(), { ...TAM_DURUM, hareket: false, oynuyor: false });
  assert.deepEqual(turlar, []);
  motor.taramaBasla(9);
  assert.deepEqual([motor.durum().imlec, motor.durum().ilerleme, motor.durum().hareket], [9, 1, false]);
  motor.tus("ArrowRight");
  assert.equal(motor.durum().imlec, 10);
  assert.equal(bekleyen(), 0);
  motor.taramaBitir();
  // tercih kalkarsa akış başlar
  motor.hareketAzalt(false);
  assert.equal(bekleyen(), 1);
  ilerle(500);
  assert.ok(motor.durum().hareket && motor.durum().akis > 0);
});

test("sekme değişimi: akış sıfırdan başlar, imleç bırakılır, yeni görünümün adım sayısı geçerli olur", () => {
  const { motor, ilerle } = kur("bekleme", 120, 60, 24);
  motor.gorunur(true);
  motor.taramaBasla(100);
  motor.sifirla(15, 7, 3);
  assert.deepEqual([motor.durum().akis, motor.durum().imlec, motor.durum().evre], [0, null, "akis"]);
  ilerle(SURE.acilim + 64);
  assert.ok(motor.durum().ilerleme < 0.1, "boş tuvalden akar");
  motor.taramaBasla(100);
  assert.equal(motor.durum().imlec, 14, "yeni görünümün son adımı");
  motor.taramaBitir();
  motor.tus("PageUp");
  assert.equal(motor.durum().imlec, 10, "yeni odak ve sayfa adımı");
  // duraklatılmış konsolda sekme değişirse yeni görünüm eksiksiz çizilir (boş tuvalde donmaz)
  const d = kur();
  d.motor.gorunur(true);
  d.motor.dugme();
  d.motor.sifirla(24, 12, 6);
  assert.deepEqual([d.motor.durum().ilerleme, d.motor.durum().oynuyor], [1, false]);
});

test("sağlamlık: saat sıfırdan başlasa da, sekme arka plandan dönse de zaman sıçramaz; yok edilen motor bildirim yapmaz", () => {
  const { motor, ilerle, atla, kareler, bekleyen } = kur("bas", 24, 12, 6, 0);
  motor.gorunur(true);
  ilerle(160);
  assert.ok(motor.durum().akis > 0, "saat 0'dan başlayınca da ilerler");
  // sekme arka plandayken kare gelmez; dönünce tek karede en çok kısa bir adım atılır (akış ileri fırlamaz)
  const once = motor.durum().akis;
  atla(60_000);
  ilerle(16);
  assert.ok(motor.durum().akis - once < 0.05, `sıçrama: ${once} → ${motor.durum().akis}`);
  const adet = kareler.length;
  motor.yokEt();
  assert.equal(bekleyen(), 0);
  motor.dugme(); motor.taramaBasla(3);
  ilerle(500);
  assert.equal(kareler.length, adet, "bileşen kaldırıldıktan sonra durum bildirilmez");
});
