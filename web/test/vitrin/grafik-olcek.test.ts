// Canlı grafiklerin ölçek ve yol katmanı (grafikler/olcek.ts) ile üç görünümün modeli (grafikler/gorunum.ts):
// eğri hiçbir veride %0'ın altına ya da %100'ün üstüne taşmaz, basamak çizgisi bandın dışına çıkmaz, sayı üretilmez.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);   // uzantısız göreli içe aktarmalar (.ts) çözülsün

const { ESIK_AGIRLIGI, GECE_AGIRLIGI, TUVAL_H, TUVAL_W, bantAlani, basamakAlani, basamakYolu, egriAlani, egriDegeri, egriKesici, egriYolu, indeksBul, noktaYolu, sikistir, sureAgirliklari, yOran, zamanEgrisi } = await import("../../src/features/vitrin/grafikler/olcek.ts");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { BUGUN, EAK_ORANI, SAAT_SAYISI, SIMDI_SAATI, akis, teslimGunu, uzlastirmaGunu } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");
const { aralik, puan, saatAdi, yuzde1, yuzdeYa, YOK } = await import("../../src/features/vitrin/grafikler/bicim.ts");
const { TAM_DURUM } = await import("../../src/features/vitrin/grafikler/oynatma.ts");

type Nokta = readonly [number, number];
const sayilar = (yol: string) => (yol.match(/-?\d+(?:\.\d+)?(?:e-?\d+)?/g) ?? []).map(Number);
/** Yoldaki (x, y) çiftleri: M, L ve C komutlarının bütün koordinatları (denetim noktaları dâhil). */
const ciftler = (yol: string) => [...yol.matchAll(/(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/g)].map((m) => [Number(m[1]), Number(m[2])] as const);

test("ölçek: dikey eksen 0 tabanda 1 tavanda; sıkıştırma ve imleç → adım dönüşümü uçlarda tam değer verir", () => {
  assert.deepEqual([yOran(0), yOran(1), yOran(0.5)], [TUVAL_H, 0, TUVAL_H / 2]);
  assert.deepEqual([sikistir(-1), sikistir(2), sikistir(0.3), sikistir(5, 1, 3)], [0, 1, 0.3, 3]);
  // tarama: imleç konumu → saat DİLİMİ (üç görünümde aynı kural); dilimin başı o saate aittir, sonu bir sonrakine
  assert.deepEqual([indeksBul(0, 120), indeksBul(1, 120), indeksBul(-3, 120), indeksBul(9, 120)], [0, 119, 0, 119]);
  assert.deepEqual([indeksBul(0, 24), indeksBul(0.999, 24), indeksBul(1, 24), indeksBul(0.5, 24)], [0, 23, 23, 12]);
  // [12:00, 13:00) dilimi: 12:00 anı 12. saate, 12:59 yine 12. saate, 13:00 anı 13. saate düşer (yarım saatlik kayma yok)
  assert.deepEqual([indeksBul(12 / 24, 24), indeksBul(12.99 / 24, 24), indeksBul(13 / 24, 24), indeksBul(11.99 / 24, 24)], [12, 12, 13, 11]);
  assert.deepEqual([indeksBul(60 / 120, 120), indeksBul(60.5 / 120, 120), indeksBul(60.99 / 120, 120), indeksBul(59.99 / 120, 120)], [60, 60, 60, 59]);
  assert.equal(noktaYolu(10, 20), "M10,20 h0", "nokta imi sıfır uzunluklu çizgi: gerilen tuvalde de tam daire");
});

test("monoton eğri taşmaz: sıfırdan keskin kalkan, tavana değen ve zıplayan verilerde eğri komşu iki değerin dışına çıkmaz", () => {
  const diziler: Nokta[][] = [
    [0, 0, 0, 0.12, 0.34, 0.54, 0.7, 0.8, 0.84, 0.81, 0.72, 0.56, 0.37, 0.16, 0, 0, 0].map((v, i) => [i * 40, yOran(v)] as const),
    [0, 1, 0, 1, 0, 1, 1, 1, 0, 0].map((v, i) => [i * 30, yOran(v)] as const),
    [0, 0.02, 0.98, 1, 1, 0.5, 0.49, 0, 0].map((v, i) => [i * 55, yOran(v)] as const),
    [0, 0.3, 0.31, 0.9, 0.1, 0.11, 0.6, 0].map((v, i) => [i * i * 12, yOran(v)] as const),   // eşit aralıklı olmayan x
  ];
  for (const d of diziler) {
    const yol = egriYolu(d);
    assert.ok(yol.startsWith("M") && !/NaN|Infinity/.test(yol), yol.slice(0, 30));
    for (const [x, y] of ciftler(yol)) {
      assert.ok(y >= -0.01 && y <= TUVAL_H + 0.01, `denetim noktası tuval dışında: y=${y}`);
      assert.ok(x >= d[0][0] - 0.01 && x <= d[d.length - 1][0] + 0.01, `x=${x}`);
    }
    // eğrinin kendisi: her aralıkta 40 örnek, komşu iki düğümün arasında kalır (aşım ve salınım yok)
    for (let i = 0; i < d.length - 1; i++) {
      const alt = Math.min(d[i][1], d[i + 1][1]), ust = Math.max(d[i][1], d[i + 1][1]);
      for (let k = 0; k <= 40; k++) {
        const x = d[i][0] + ((d[i + 1][0] - d[i][0]) * k) / 40;
        const y = egriDegeri(d, x);
        assert.ok(Number.isFinite(y) && y >= alt - 1e-6 && y <= ust + 1e-6, `aralık ${i}, x=${x}: y=${y} ∉ [${alt}, ${ust}]`);
      }
    }
    // düğümlerde eğri verinin tam üstünden geçer
    for (const [x, y] of d) assert.ok(Math.abs(egriDegeri(d, x) - y) < 1e-9);
  }
  assert.equal(egriYolu([]), "");
  assert.equal(egriAlani([[0, 0]]), "");
  assert.equal(bantAlani([[0, 0]], [[0, 1]]), "");
  assert.ok(Number.isNaN(egriDegeri([], 3)));
});

test("kesik eğri: çizgi tam uçta biter, uçtan ötesi yola yazılmaz; kesik parça asıl eğrinin aynısıdır", () => {
  const veri = [[0, 300], [100, 300], [180, 40], [260, 0], [340, 290], [420, 300], [500, 120]] as const;
  const tam = egriYolu(veri), kes = egriKesici(veri);
  const parcalar = (yol: string) => yol.split(" C");
  const sayilar = (yol: string) => [...yol.matchAll(/(-?[\d.]+),(-?[\d.]+)/g)].map((s) => [Number(s[1]), Number(s[2])] as const);
  assert.deepEqual([kes(-5), kes(0), egriKesici([])(10), egriKesici([[0, 1]])(10)], ["", "", "", ""], "ilk noktadan önce (ve boş veride) çizilecek çizgi yok");
  assert.deepEqual([kes(500), kes(900)], [tam, tam], "son noktada ve ötesinde eğrinin tamamı (aynı yazım)");
  for (let x = 0.5; x < 500; x += 0.73) {
    const yol = kes(x), p = parcalar(yol), n = veri.findIndex((d) => d[0] >= x);
    // geçilen parçalar tam yolun AYNI yazımıdır; yalnız son parça bölünür
    assert.deepEqual(p.slice(0, -1), parcalar(tam).slice(0, n), `x=${x}: geçilen parçalar`);
    assert.equal(p.length, n + 1, `x=${x}: parça sayısı`);
    const s = sayilar(yol), son = s[s.length - 1];
    assert.ok(Math.abs(son[0] - x) <= 0.051 && Math.abs(son[1] - egriDegeri(veri, x)) <= 0.051, `x=${x}: uç (${son}) eğrinin üstünde, ${egriDegeri(veri, x)}`);
    for (const [sx, sy] of s) assert.ok(sx <= x + 0.051 && sy >= -0.051 && sy <= 300.051, `x=${x}: denetim noktası (${sx}, ${sy}) ucun ötesinde ya da tuvalin dışında`);
  }
  // düğüm üstünde: o düğüme kadarki parçalar, bölünme yok
  assert.equal(kes(260), parcalar(tam).slice(0, 4).join(" C"));
  // bölünmüş parça asıl eğriyle aynı noktalardan geçer: kesik eğrinin ara değerleri tam eğrininkilerle çakışır
  const [, a, b, c] = sayilar(parcalar(kes(310))[4].replace(/^/, "0,0 ")), p0 = [260, 0] as const;
  for (const u of [0.25, 0.5, 0.75]) {
    const v = 1 - u, bx = v ** 3 * p0[0] + 3 * v * v * u * a[0] + 3 * v * u * u * b[0] + u ** 3 * c[0], by = v ** 3 * p0[1] + 3 * v * v * u * a[1] + 3 * v * u * u * b[1] + u ** 3 * c[1];
    assert.ok(Math.abs(by - egriDegeri(veri, bx)) < 0.2, `u=${u}: (${bx}, ${by}) ≠ ${egriDegeri(veri, bx)}`);
  }
  // tahmin modeli: kesik çizgiler aynı kesiciyle yazılır; tam açıklıkta bir kez yazılmış yolların KENDİSİ döner
  const m = tahminModeli("hafta");
  assert.deepEqual(m.kesik(1), { gercek: m.yollar.gercek, tahmin: m.yollar.tahmin, gercekAlan: m.yollar.gercekAlan, bant: m.yollar.bant });
  assert.deepEqual(m.kesik(0), { gercek: "", tahmin: "" });
  assert.deepEqual(m.kesik(m.simdiX / TUVAL_W), { gercek: m.yollar.gercek, tahmin: "" }, "«Şimdi»de gerçekleşen tam, tahmin henüz yok");
  assert.equal(m.kesik(0.9).gercek, m.yollar.gercek);
  assert.ok(m.yollar.tahmin.startsWith(m.kesik(0.7).tahmin.slice(0, m.kesik(0.7).tahmin.lastIndexOf(" C"))), "kesik tahmin çizgisi tam yolun başıdır");
});

test("alan ve bant yolları kapalıdır; basamak yolu yalnız yatay ve dikey parçadan oluşur", () => {
  const ust: Nokta[] = [[0, 100], [50, 40], [100, 90]], alt: Nokta[] = [[0, 160], [50, 120], [100, 170]];
  assert.match(egriAlani(ust), /^M0,100 C.* L100,300 L0,300 Z$/);
  assert.match(bantAlani(ust, alt), /^M0,100 C.* L100,170 C.* Z$/);
  const b = [[0, 10, 300], [10, 20, 200], [20, 30, 250]] as const;
  assert.equal(basamakYolu(b), "M0,300 H10 V200 H20 V250 H30");
  assert.match(basamakYolu(b), /^M[\d.]+,[\d.]+( [HV][\d.]+)+$/, "eğik parça yok");
  assert.equal(basamakAlani(b, [[0, 10, 300], [10, 20, 260], [20, 30, 280]]), "M0,300 H10 V200 H20 V250 H30 V280 H20 V260 H10 V300 H0 Z");
  assert.equal(basamakAlani(b, []), "");
});

test("tahmin görünümü: eğriler tuvalin içinde; «Şimdi» verideki saatte; uç nokta çizilen eğrinin tam üstünde", () => {
  for (const duzen of ["hafta", "goreli"] as const) {
    const m = tahminModeli(duzen);
    assert.equal(m.adet, (duzen === "hafta" ? 5 : 4) * SAAT_SAYISI);
    assert.deepEqual([...m.gunAdlari], duzen === "hafta" ? ["Pzt", "Sal", "Çar", "Per", "Cum"] : ["Dün", "Bugün", "Yarın", "+2. gün"]);
    const d = m.degerler[m.simdi];
    assert.deepEqual([d.gun, d.saat], [BUGUN, SIMDI_SAATI]);
    assert.equal(m.odak, m.simdi);
    for (const yol of Object.values(m.yollar)) {
      assert.ok(!/NaN|Infinity|undefined/.test(yol));
      for (const [x, y] of ciftler(yol)) assert.ok(x >= -0.01 && x <= TUVAL_W + 0.01 && y >= -0.01 && y <= TUVAL_H + 0.01, `${duzen}: (${x}, ${y}) tuval dışında`);
    }
    // gerçekleşen şimdide biter, tahmin şimdide başlar: iki çizgi tek noktada buluşur, üst üste binmez
    const [sonG] = m.noktalar.gercek.slice(-1), [ilkT] = m.noktalar.tahmin;
    assert.deepEqual(sonG, ilkT);
    assert.equal(sonG[0], m.simdiX);
    assert.equal(sonG[1], yOran(d.gercek as number), "buluşma noktası ölçülen değerin tam üstünde");
    // saat dilimi hizası: her nokta kendi diliminin ORTASINDA (saatlik ortalama); «Şimdi» çizgisi 12:00–13:00 diliminin ortasında
    for (const i of [0, 7, m.simdi, m.adet - 1]) assert.ok(Math.abs(m.x(i) - ((i + 0.5) / m.adet) * TUVAL_W) < 1e-9, `adım ${i}`);
    assert.ok(Math.abs(m.simdiX - ((m.simdi + 0.5) / m.adet) * TUVAL_W) < 1e-9);
    assert.equal(indeksBul(m.simdiX / TUVAL_W, m.adet), m.simdi, "imleç «Şimdi» çizgisinin üstündeyken şimdi saati seçilir");
    // çizgiler tuvalin iki kenarına uzanır (ilk ve son yarım dilimde boşluk yok): gerçekleşen soldan, tahmin sağa
    assert.deepEqual(m.noktalar.gercek[0], [0, yOran(0)]);
    assert.deepEqual(m.noktalar.tahmin[m.noktalar.tahmin.length - 1], [TUVAL_W, yOran(0)]);
    for (const dizi of [m.noktalar.gercek, m.noktalar.tahmin]) for (let k = 1; k < dizi.length; k++) assert.ok(dizi[k][0] > dizi[k - 1][0], "x sıkı artan");
    // günün tepesi öğlen diliminin ortasında çizilir: 12:30 (güneş öğlenine en yakın nokta)
    const tepe = m.noktalar.gercek.reduce((a, b) => (b[1] < a[1] ? b : a));
    assert.ok(Math.abs((tepe[0] / TUVAL_W) * m.adet % SAAT_SAYISI - 12.5) < 1e-6, `gerçekleşen tepe x: ${tepe[0]}`);
    // akışın ucu: şimdiden önce amber eğride, sonra mavi eğride; her ilerlemede sonlu ve tuvalin içinde
    for (let k = 0; k <= 200; k++) {
      const u = m.uc(k / 200);
      assert.equal(u.ton, u.x <= m.simdiX ? "gercek" : "tahmin");
      assert.ok(Number.isFinite(u.y) && u.y >= -1e-6 && u.y <= TUVAL_H + 1e-6 && u.x >= 0 && u.x <= TUVAL_W, `ilerleme ${k / 200}: (${u.x}, ${u.y})`);
    }
    // akış sırasında şerit «Şimdi»de durur; yalnız tarama imleci değiştirir
    assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0.2, ilerleme: 0.2 }), m.simdi);
    assert.equal(m.aktif({ ...TAM_DURUM, imlec: 7 }), 7);
  }
  // «Şimdi» hapının CSS konumu veriden: 12:00–13:00 diliminin ortası (hafta düzeninde 60,5 / 120, göreli düzende 36,5 / 96)
  assert.equal(tahminModeli("hafta").simdiX / TUVAL_W, 60.5 / 120);
  assert.equal(tahminModeli("goreli").simdiX / TUVAL_W, 36.5 / 96);
  const css = readFileSync(new URL("../../src/features/vitrin/vitrin.css", import.meta.url), "utf8");
  for (const duzen of ["hafta", "goreli"] as const) {
    const sol = Number(new RegExp(`\\.vt-simdi--${duzen} \\{ left: ([\\d.]+)%; \\}`).exec(css)?.[1]);
    assert.ok(Math.abs(sol - (tahminModeli(duzen).simdiX / TUVAL_W) * 100) < 0.0001, `${duzen}: hap %${sol}, çizgi %${(tahminModeli(duzen).simdiX / TUVAL_W) * 100}`);
  }
});

test("zaman eğrisi: gece adımları hızlı geçilir, süre üretim penceresine harcanır; eğri tekdüze ve yumuşak", () => {
  assert.ok(GECE_AGIRLIGI > 0 && GECE_AGIRLIGI <= 0.15 && ESIK_AGIRLIGI > GECE_AGIRLIGI && ESIK_AGIRLIGI < 1);
  assert.deepEqual(sureAgirliklari([false, false, true, true, false, false]), [GECE_AGIRLIGI, ESIK_AGIRLIGI, 1, 1, ESIK_AGIRLIGI, GECE_AGIRLIGI]);
  // ağırlıksız (eşit) adımlarda eğri kimliktir; bozuk girdide de güvenli
  const duz = zamanEgrisi([1, 1, 1, 1]);
  for (const u of [0, 0.1, 0.37, 0.5, 0.93, 1]) assert.ok(Math.abs(duz(u) - u) < 1e-9, `kimlik ${u}`);
  assert.deepEqual([zamanEgrisi([])(0.4), zamanEgrisi([1, 0, 1])(0.4), duz(-2), duz(7)], [0.4, 0.4, 0, 1]);
  /** Akış süresinin [a, b) konum aralığında geçen payı. */
  const pay = (zaman: (u: number) => number, a: number, b: number) => { let n = 0; for (let k = 0; k < 6000; k++) { const p = zaman((k + 0.5) / 6000); if (p >= a && p < b) n++; } return n / 6000; };
  for (const m of [programModeli(), sapmaModeli(), tahminModeli("hafta"), tahminModeli("goreli")]) {
    assert.deepEqual([m.zaman(0), m.zaman(1)], [0, 1], m.tur);
    let once = 0, enHizli = 0;
    for (let k = 1; k <= 3000; k++) {
      const v = m.zaman(k / 3000);
      assert.ok(Number.isFinite(v) && v >= once && v <= 1, `${m.tur}: ${k / 3000} → ${v} (geri gitmez)`);
      enHizli = Math.max(enHizli, v - once);
      once = v;
    }
    // çizgi ve basamak grafiklerinde uç, gece boyunca da görünür yürür; sütun grafiğinde boş birimler (çizilecek şey yok) daha hızlı atlanır
    assert.ok(enHizli < (m.tur === "sapma" ? 0.008 : 0.003), `${m.tur}: tek adımda en büyük ilerleme ${enHizli} (sıçrama yok)`);
  }
  // üretim programı: 24 saatin 13'ü gece ama akışın en az %80'i 06:00–19:00 penceresinde; gece dilimi gündüz diliminin beşte birinden kısa sürer
  const program = programModeli();
  assert.ok(pay(program.zaman, 6 / 24, 19 / 24) >= 0.85, `üretim penceresi payı ${pay(program.zaman, 6 / 24, 19 / 24)}`);
  assert.ok(pay(program.zaman, 0, 6 / 24) <= 0.08 && pay(program.zaman, 19 / 24, 1) <= 0.08, `gece payları ${pay(program.zaman, 0, 6 / 24)} / ${pay(program.zaman, 19 / 24, 1)}`);
  assert.ok(pay(program.zaman, 2 / 24, 3 / 24) < pay(program.zaman, 12 / 24, 13 / 24) / 5, "02:00 dilimi 12:00 diliminden en az beş kat hızlı");
  // çok günlü tahmin: her günün gecesi hızlı; beş günde üretim saatleri akışın en az %75'i
  const hafta = tahminModeli("hafta");
  let uretim = 0;
  for (let g = 0; g < 5; g++) uretim += pay(hafta.zaman, (g * 24 + 7) / 120, (g * 24 + 18) / 120);
  assert.ok(uretim >= 0.8, `üretim saatleri payı ${uretim}`);
  // program ve gerçekleşen: ilk üretim sütunu akışın ilk %3'ünde büyümeye başlar, son sütun son %3'te tamamlanır (baş ve sonda boş bekleme yok)
  const sapma = sapmaModeli(), gun = uzlastirmaGunu();
  const ilk = gun.findIndex((s) => s.program > 0), son = gun.length - 1 - [...gun].reverse().findIndex((s) => s.program > 0);
  assert.ok(sapma.dolum(ilk, sapma.zaman(0.03)) > 0, "ilk sütun hemen büyür");
  assert.ok(sapma.dolum(son, sapma.zaman(0.99)) === 1, "son sütun bitince akış da biter");
  assert.ok(sapma.dolum(son, sapma.zaman(0.9)) < 1);
});

test("şerit okuması veriyle birebir: etkin saatin değerleri akıştaki aynı saatten biçimlenir; uydurma sayı yok", () => {
  const m = tahminModeli("goreli");
  const veri = akis();
  for (let i = 0; i < m.adet; i += 5) {
    const d = m.degerler[i], o = m.okuma(i);
    assert.equal(d, veri[(BUGUN - 1) * SAAT_SAYISI + i], "tek kaynak");
    assert.deepEqual(o.olcumler.map((x) => [x.ad, x.deger]), [["Gerçekleşen", yuzdeYa(d.gercek)], ["Tahmin", yuzde1(d.tahmin)], ["Aralık", aralik(d.kotumser, d.iyimser)]]);
    assert.equal(o.simdi, i === m.simdi);
    assert.ok(o.sesli.startsWith(o.etiket) && o.sesli.includes(yuzde1(d.tahmin)), o.sesli);
  }
  assert.deepEqual([m.okuma(m.simdi).etiket, tahminModeli("hafta").okuma(60).etiket], ["Bugün 12:00", "Çar 12:00"]);
  assert.equal(m.okuma(m.simdi + 5).olcumler[0].deger, YOK, "gelecekte gerçekleşen yok: tire");
  assert.match(m.okuma(m.simdi + 5).sesli, /Gerçekleşen henüz yok/);
  // biçim: Türkçe ondalık virgül, yüzde işareti önde, gerçek eksi işareti, sayı ile birim arasında bölünmez boşluk
  assert.deepEqual([yuzde1(0.807), yuzde1(0), aralik(0.71, 0.84), puan(-0.101), puan(0.061), puan(0), saatAdi(7)], ["%80,7", "%0,0", "%71,0–%84,0", "−10,1\u00A0puan", "+6,1\u00A0puan", "0,0\u00A0puan", "07:00"]);
});

test("program görünümü: 24 eşit saat dilimi; basamak çizgisi her dilimde aralık bandının içinde, EAK çizgisinin altında", () => {
  const m = programModeli();
  const gun = teslimGunu();
  assert.deepEqual([m.adet, m.sayfa], [24, 6]);
  assert.deepEqual(m.saatler, gun);
  assert.match(m.yollar.program, /^M0,300( [HV][\d.]+)+$/);
  assert.ok(m.yollar.bant.endsWith(" Z") && !/[CLQ]/.test(m.yollar.bant), "bant da basamaklı: çizgiyle aynı dilim sınırları");
  for (const v of [...sayilar(m.yollar.program), ...sayilar(m.yollar.bant)]) assert.ok(v >= 0 && v <= TUVAL_W, `koordinat ${v}`);
  gun.forEach((s, i) => {
    const [x0, x1] = m.dilim(i);
    assert.ok(Math.abs(x1 - x0 - TUVAL_W / 24) < 1e-9 && Math.abs(x0 - (i * TUVAL_W) / 24) < 1e-9, `dilim ${i}`);
    assert.ok(yOran(s.iyimser) <= yOran(s.program) && yOran(s.program) <= yOran(s.kotumser) && m.eakY < yOran(s.iyimser), `saat ${s.saat}: basamak bandın dışında`);
  });
  assert.equal(m.eakY, yOran(EAK_ORANI));
  assert.ok(m.eakY > 0 && m.eakY <= yOran(0.95), "EAK çizgisi %95–100 bandında: kurulu gücün hemen altında");
  // saat dilimi hizası: basamak i tam [i:00, i+1:00) dilimi; eksen işaretleri (00 · 06 · 12 · 18) dilim başlangıç sınırlarında
  for (const saat of [0, 6, 12, 18]) assert.equal(m.dilim(saat)[0], (saat / 24) * TUVAL_W, `${saat}:00 işareti`);
  assert.equal(indeksBul(m.dilim(12)[0] / TUVAL_W, m.adet), 12);
  assert.equal(gun[m.odak].saat, 12, "bekleme sırasında şerit tepe saatinde durur");
  // akış sırasında şerit boyanan saati izler; bitince tepe saatine döner; tarama imleci her zaman önceliklidir
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0, ilerleme: 0 }), 0);
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0.5, ilerleme: 0.5 }), 12);
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 1, ilerleme: 1 }), 23);
  assert.equal(m.aktif(TAM_DURUM), m.odak);
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0.5, imlec: 3 }), 3);
  const o = m.okuma(m.odak);
  assert.equal(o.etiket, "Yarın 12:00");
  assert.deepEqual(o.olcumler.map((x) => [x.ad, x.deger]), [["Program", yuzde1(gun[12].program)], ["Kötümser–iyimser", aralik(gun[12].kotumser, gun[12].iyimser)], ["EAK", yuzde1(EAK_ORANI)]]);
  assert.equal(yuzde1(EAK_ORANI), "%96,0");
});

test("program ve gerçekleşen görünümü: on beş sütun dilimin içinde; dolum soldan sağa dalga; fark adı yönü söyler", () => {
  const m = sapmaModeli();
  const gun = uzlastirmaGunu();
  assert.deepEqual([m.adet, m.sayfa], [15, 3]);
  // eksen işaretleri dilim başlangıç sınırında: 06:00 işareti ikinci dilimin, 12:00 işareti sekizinci dilimin sol kenarı
  for (const saat of [6, 9, 12, 15, 18]) assert.equal(gun[indeksBul(m.dilim(saat - gun[0].saat)[0] / TUVAL_W + 1e-9, m.adet)].saat, saat);
  gun.forEach((_, i) => {
    const [d0, d1] = m.dilim(i), [x, w] = m.sutun(i);
    assert.ok(x > d0 && x + w < d1 && w > (d1 - d0) * 0.6, `sütun ${i}: [${x}, ${x + w}] dilim [${d0}, ${d1}]`);
    assert.ok(Math.abs(x - d0 - (d1 - (x + w))) < 1e-9, "sütun dilimde ortalı");
  });
  // dalga: 0'da boş, 1'de dolu; her sütun ilerlemeyle azalmaz; solda kalan sütun sağdakinden geride olmaz
  for (let i = 0; i < m.adet; i++) {
    assert.equal(m.dolum(i, 0), 0);
    assert.equal(m.dolum(i, 1), 1);
    let once = 0;
    for (let k = 0; k <= 100; k++) {
      const v = m.dolum(i, k / 100);
      assert.ok(Number.isFinite(v) && v >= once - 1e-9 && v >= 0 && v <= 1, `sütun ${i}, ilerleme ${k / 100}: ${v}`);
      if (i > 0) assert.ok(m.dolum(i - 1, k / 100) >= v - 1e-9, "dalga soldan sağa");
      once = v;
    }
  }
  assert.equal(gun[m.odak].saat, 10, "bekleme sırasında şerit en büyük eksik üretim saatinde durur");
  // akışta etkin saat, büyümesi (görünürde) BİTEN son sütundur: şeritteki değer yarım boydaki bir sütunun yanında okunmaz.
  // Etkin saat üretim saatlerinin dışına çıkmaz: şerit gün doğumu öncesinde ve gün batımı sonrasında «%0,0» okuyup
  // beklemez — ilk sütun büyürken o saati, son sütundan sonra yine onu okur.
  const ilkDolu = gun.findIndex((s) => s.program > 0 || s.gercek > 0), sonDolu = gun.length - 1 - [...gun].reverse().findIndex((s) => s.program > 0 || s.gercek > 0);
  assert.deepEqual([gun[ilkDolu].saat, gun[sonDolu].saat], [7, 17]);
  const gorulen = new Set<number>();
  for (let k = 0; k <= 400; k++) {
    const konum = k / 400, aktif = m.aktif({ ...TAM_DURUM, evre: "akis", akis: konum, ilerleme: konum });
    gorulen.add(aktif);
    assert.ok(aktif >= ilkDolu && aktif <= sonDolu, `konum ${konum}: etkin saat ${gun[aktif].saat} üretim saati değil`);
    assert.ok(gun[aktif].program > 0 || gun[aktif].gercek > 0);
    if (aktif > ilkDolu) assert.ok(m.dolum(aktif, konum) >= 0.97, `konum ${konum}: etkin sütun ${aktif} dolum ${m.dolum(aktif, konum)}`);
    if (aktif < sonDolu) assert.ok(m.dolum(aktif + 1, konum) < 1, `konum ${konum}: sonraki sütun da bitmiş ama etkin değil`);
  }
  assert.equal(gorulen.size, sonDolu - ilkDolu + 1, "akış her üretim saatini sırayla okur");
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0, ilerleme: 0 }), ilkDolu);
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 1, ilerleme: 1 }), sonDolu);
  // tarama ve klavye boş saatleri de okur (kullanıcı isterse 05:00'e gider)
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0.5, imlec: 0 }), 0);
  assert.equal(m.aktif(TAM_DURUM), m.odak);
  const adlar = (saat: number) => { const o = m.okuma(gun.findIndex((s) => s.saat === saat)); return [o.etiket, ...o.olcumler.map((x) => `${x.ad} ${x.deger} [${x.ton}]`)]; };
  const s10 = gun.find((s) => s.saat === 10)!, s14 = gun.find((s) => s.saat === 14)!, s12 = gun.find((s) => s.saat === 12)!;
  assert.deepEqual(adlar(10), ["Dün 10:00", `Gerçekleşen ${yuzde1(s10.gercek)} [gercek]`, `Program ${yuzde1(s10.program)} [tahmin]`, `Eksik üretim ${puan(s10.fark)} [eksik]`]);
  assert.deepEqual(adlar(14), ["Dün 14:00", `Gerçekleşen ${yuzde1(s14.gercek)} [gercek]`, `Program ${yuzde1(s14.program)} [tahmin]`, `Fazla üretim ${puan(s14.fark)} [fazla]`]);
  assert.deepEqual(adlar(12).slice(3), [`Fark ${puan(s12.fark)} [notr]`]);
  assert.ok(puan(s10.fark).startsWith("−") && puan(s14.fark).startsWith("+"));
});
