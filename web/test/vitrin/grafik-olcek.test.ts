// Canlı grafiklerin ölçek ve yol katmanı (grafikler/olcek.ts) ile üç görünümün modeli (grafikler/gorunum.ts):
// eğri hiçbir veride %0'ın altına ya da %100'ün üstüne taşmaz, basamak çizgisi bandın dışına çıkmaz, sayı üretilmez.
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);   // uzantısız göreli içe aktarmalar (.ts) çözülsün

const { TUVAL_H, TUVAL_W, bantAlani, basamakAlani, basamakYolu, egriAlani, egriDegeri, egriYolu, indeksBul, noktaYolu, sikistir, yOran } = await import("../../src/features/vitrin/grafikler/olcek.ts");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { BUGUN, SAAT_SAYISI, SIMDI_SAATI, akis, teslimGunu, uzlastirmaGunu } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");
const { aralik, puan, saatAdi, yuzde1, yuzdeYa, YOK } = await import("../../src/features/vitrin/grafikler/bicim.ts");
const { TAM_DURUM } = await import("../../src/features/vitrin/grafikler/oynatma.ts");

type Nokta = readonly [number, number];
const sayilar = (yol: string) => (yol.match(/-?\d+(?:\.\d+)?(?:e-?\d+)?/g) ?? []).map(Number);
/** Yoldaki (x, y) çiftleri: M, L ve C komutlarının bütün koordinatları (denetim noktaları dâhil). */
const ciftler = (yol: string) => [...yol.matchAll(/(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/g)].map((m) => [Number(m[1]), Number(m[2])] as const);

test("ölçek: dikey eksen 0 tabanda 1 tavanda; sıkıştırma ve imleç → adım dönüşümü uçlarda tam değer verir", () => {
  assert.deepEqual([yOran(0), yOran(1), yOran(0.5)], [TUVAL_H, 0, TUVAL_H / 2]);
  assert.deepEqual([sikistir(-1), sikistir(2), sikistir(0.3), sikistir(5, 1, 3)], [0, 1, 0.3, 3]);
  // tarama: imleç konumundan en yakın adım (çizgi grafikte nokta, sütun grafikte dilim)
  assert.deepEqual([indeksBul(0, 120, false), indeksBul(1, 120, false), indeksBul(0.5, 121, false), indeksBul(-3, 120, false), indeksBul(9, 120, false)], [0, 119, 60, 0, 119]);
  assert.deepEqual([indeksBul(0, 24, true), indeksBul(0.999, 24, true), indeksBul(1, 24, true), indeksBul(0.5, 24, true)], [0, 23, 23, 12]);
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
  // «Şimdi» hapının CSS konumu veriden: hafta düzeninde %50, göreli düzende %37,5
  assert.equal(tahminModeli("hafta").simdiX / TUVAL_W, 0.5);
  assert.equal(tahminModeli("goreli").simdiX / TUVAL_W, 0.375);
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
  assert.deepEqual([m.adet, m.ortala, m.sayfa], [24, true, 6]);
  assert.deepEqual(m.saatler, gun);
  assert.match(m.yollar.program, /^M0,300( [HV][\d.]+)+$/);
  assert.ok(m.yollar.bant.endsWith(" Z") && !/[CLQ]/.test(m.yollar.bant), "bant da basamaklı: çizgiyle aynı dilim sınırları");
  for (const v of [...sayilar(m.yollar.program), ...sayilar(m.yollar.bant)]) assert.ok(v >= 0 && v <= TUVAL_W, `koordinat ${v}`);
  gun.forEach((s, i) => {
    const [x0, x1] = m.dilim(i);
    assert.ok(Math.abs(x1 - x0 - TUVAL_W / 24) < 1e-9 && Math.abs(x0 - (i * TUVAL_W) / 24) < 1e-9, `dilim ${i}`);
    assert.ok(yOran(s.iyimser) <= yOran(s.program) && yOran(s.program) <= yOran(s.kotumser) && m.eakY < yOran(s.iyimser), `saat ${s.saat}: basamak bandın dışında`);
  });
  assert.equal(m.eakY, yOran(0.9));
  assert.equal(gun[m.odak].saat, 12, "bekleme sırasında şerit tepe saatinde durur");
  // akış sırasında şerit boyanan saati izler; bitince tepe saatine döner; tarama imleci her zaman önceliklidir
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0, ilerleme: 0 }), 0);
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0.5, ilerleme: 0.5 }), 12);
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 1, ilerleme: 1 }), 23);
  assert.equal(m.aktif(TAM_DURUM), m.odak);
  assert.equal(m.aktif({ ...TAM_DURUM, evre: "akis", akis: 0.5, imlec: 3 }), 3);
  const o = m.okuma(m.odak);
  assert.equal(o.etiket, "Yarın 12:00");
  assert.deepEqual(o.olcumler.map((x) => [x.ad, x.deger]), [["Program", yuzde1(gun[12].program)], ["Kötümser–iyimser", aralik(gun[12].kotumser, gun[12].iyimser)], ["EAK", "%90,0"]]);
});

test("program ve gerçekleşen görünümü: on beş sütun dilimin içinde; dolum soldan sağa dalga; fark adı yönü söyler", () => {
  const m = sapmaModeli();
  const gun = uzlastirmaGunu();
  assert.deepEqual([m.adet, m.ortala], [15, true]);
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
  assert.equal(gun[m.odak].saat, 12);
  const adlar = (saat: number) => { const o = m.okuma(gun.findIndex((s) => s.saat === saat)); return [o.etiket, ...o.olcumler.map((x) => `${x.ad} ${x.deger} [${x.ton}]`)]; };
  const s12 = gun.find((s) => s.saat === 12)!, s14 = gun.find((s) => s.saat === 14)!, s9 = gun.find((s) => s.saat === 9)!;
  assert.deepEqual(adlar(12), ["Dün 12:00", `Gerçekleşen ${yuzde1(s12.gercek)} [gercek]`, `Program ${yuzde1(s12.program)} [tahmin]`, `Eksik üretim ${puan(s12.fark)} [eksik]`]);
  assert.deepEqual(adlar(14), ["Dün 14:00", `Gerçekleşen ${yuzde1(s14.gercek)} [gercek]`, `Program ${yuzde1(s14.program)} [tahmin]`, `Fazla üretim ${puan(s14.fark)} [fazla]`]);
  assert.deepEqual(adlar(9).slice(3), [`Fark ${puan(s9.fark)} [notr]`]);
  assert.ok(puan(s12.fark).startsWith("−") && puan(s14.fark).startsWith("+"));
});
