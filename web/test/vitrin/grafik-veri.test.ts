// Canlı grafiklerin veri motoru (grafikler/temsiliVeri.ts): güneş fiziği ve aralık invaryantları.
// Veri TEMSİLİDİR ve tek kaynaktır: hero konsolu, üç ürün panosu ve özet tablosu aynı 120 saati okur.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  ACIK_GOK, BUGUN, EAK_ORANI, GORELI_ADLAR, GUN_ADLARI, GUN_SAYISI, GUNES_OGLENI, SAAT_SAYISI, SIMDI_SAATI, TESLIM_GUNU, UZLASTIRMA_GUNU,
  CEYREK, SIMDI_CEYREGI, UZLASTIRMA_SAATLERI, akis, ceyrekGunu, gunVerisi, teslimGunu, uzlastirmaGunu,
} from "../../src/features/vitrin/grafikler/temsiliVeri.ts";

const GECE = [0, 1, 2, 3, 4, 5, 6, 19, 20, 21, 22, 23];
const sonlu = (v: number) => Number.isFinite(v);

test("güneş geometrisi: 1 Ekim Türkiye'sinde güneş öğleni 12:00–13:00 diliminde; açık gök çanı tek tepeli, gece kesin sıfır", () => {
  assert.ok(GUNES_OGLENI > 12.4 && GUNES_OGLENI < 12.7, `güneş öğleni ${GUNES_OGLENI}`);
  assert.equal(ACIK_GOK.length, SAAT_SAYISI);
  for (const s of GECE) assert.equal(ACIK_GOK[s], 0, `saat ${s}`);
  const tepe = ACIK_GOK.indexOf(Math.max(...ACIK_GOK));
  assert.equal(tepe, 12, "tepe 12:00–13:00 diliminde");
  assert.equal(ACIK_GOK[12], 0.84);
  for (let s = 6; s < 12; s++) assert.ok(ACIK_GOK[s + 1] > ACIK_GOK[s], `sabah artışı ${s}`);
  for (let s = 12; s < 18; s++) assert.ok(ACIK_GOK[s + 1] < ACIK_GOK[s], `akşam düşüşü ${s}`);
  // güneş öğleni dilimin ortasından sonra: 13:00 dilimi 11:00 diliminden yüksek (çan öğleden sonraya hafif yatık)
  assert.ok(ACIK_GOK[13] > ACIK_GOK[11]);
  // ilk ve son ışık saatleri küçük ama sıfır değil; kırıntı değer yok
  for (const s of [7, 17]) assert.ok(ACIK_GOK[s] >= 0.1 && ACIK_GOK[s] <= 0.2, `saat ${s}: ${ACIK_GOK[s]}`);
});

test("zorunlu invaryant: her saatte 0 ≤ kötümser ≤ tahmin ≤ iyimser ≤ açık gök tavanı ≤ EAK ≤ 1; NaN ve negatif yok", () => {
  const veri = akis();
  assert.equal(veri.length, GUN_SAYISI * SAAT_SAYISI);
  assert.deepEqual([GUN_ADLARI.length, GORELI_ADLAR.length], [GUN_SAYISI, GUN_SAYISI]);
  veri.forEach((d, i) => {
    const ad = `${GUN_ADLARI[d.gun]} ${d.saat}`;
    assert.deepEqual([d.gun, d.saat], [Math.floor(i / SAAT_SAYISI), i % SAAT_SAYISI], ad);
    for (const v of [d.tahmin, d.kotumser, d.iyimser, d.tavan]) assert.ok(sonlu(v), `${ad}: sonlu değil`);
    assert.ok(0 <= d.kotumser && d.kotumser <= d.tahmin && d.tahmin <= d.iyimser && d.iyimser <= d.tavan && d.tavan <= EAK_ORANI && EAK_ORANI <= 1,
      `${ad}: 0 ≤ ${d.kotumser} ≤ ${d.tahmin} ≤ ${d.iyimser} ≤ ${d.tavan} ≤ ${EAK_ORANI} ≤ 1`);
    if (d.gercek !== null) assert.ok(sonlu(d.gercek) && d.gercek >= 0 && d.gercek <= d.tavan, `${ad}: gerçekleşen ${d.gercek}`);
    // binde bir çözünürlük: şeritte ve tabloda aynı ondalık okunur
    for (const v of [d.tahmin, d.kotumser, d.iyimser, d.gercek ?? 0]) assert.ok(Math.abs(v * 1000 - Math.round(v * 1000)) < 1e-9, `${ad}: ${v}`);
  });
});

test("gece kesin sıfır: 00:00–06:00 ve 19:00–23:00 saatlerinde her gün her seri %0; gece aralık genişliği kesin sıfır", () => {
  for (const d of akis()) {
    if (!GECE.includes(d.saat)) continue;
    assert.deepEqual([d.tahmin, d.kotumser, d.iyimser, d.gercek ?? 0, d.tavan], [0, 0, 0, 0, 0], `${GUN_ADLARI[d.gun]} ${d.saat}`);
  }
  // üretim olmayan HER saatte (gün batımı dilimi dâhil) aralık kapanır: sıfırın üstünde asılı bant yok
  for (const d of akis()) if (d.tahmin === 0) assert.equal(d.iyimser - d.kotumser, 0, `${GUN_ADLARI[d.gun]} ${d.saat}: gece bandı açık`);
  // üretim penceresi 07:00–18:00 dilimleri: gün doğumu ≈ 06:50 ve gün batımı ≈ 18:20 (ufka yakın güneş eviriciyi çalıştırmaz)
  for (let g = 0; g < GUN_SAYISI; g++) assert.deepEqual(gunVerisi(g).filter((d) => d.tahmin > 0).map((d) => d.saat), [7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17], GUN_ADLARI[g]);
});

test("öğlen zirvesi: her gün tepe 12:00–13:00 diliminde; açık günde %76–84, bulutlu günde %58–68", () => {
  const tepeler = Array.from({ length: GUN_SAYISI }, (_, g) => gunVerisi(g).reduce((a, b) => (b.tahmin > a.tahmin ? b : a)));
  for (const t of tepeler) assert.equal(t.saat, 12, `${GUN_ADLARI[t.gun]}: tepe saati ${t.saat}`);
  for (const g of [0, 1, 2, 3]) assert.ok(tepeler[g].tahmin >= 0.76 && tepeler[g].tahmin <= 0.84, `${GUN_ADLARI[g]}: ${tepeler[g].tahmin}`);
  assert.ok(tepeler[4].tahmin >= 0.58 && tepeler[4].tahmin <= 0.68, `bulutlu gün: ${tepeler[4].tahmin}`);
  // her gün tek tepeli gün ışığı: sabah artar, akşam azalır (bulutlu gün dâhil)
  for (let g = 0; g < GUN_SAYISI; g++) {
    const gun = gunVerisi(g);
    for (let s = 6; s < 12; s++) assert.ok(gun[s + 1].tahmin > gun[s].tahmin, `${GUN_ADLARI[g]} ${s}`);
    for (let s = 12; s < 18; s++) assert.ok(gun[s + 1].tahmin < gun[s].tahmin, `${GUN_ADLARI[g]} ${s}`);
  }
});

test("zirve HER seride 12:00–13:00 diliminde: tahmin, kötümser, iyimser ve gerçekleşen; gerçekleşen de tek tepeli", () => {
  const tepeSaati = (dizi: readonly number[]) => dizi.indexOf(Math.max(...dizi));
  for (let g = 0; g < GUN_SAYISI; g++) {
    const gun = gunVerisi(g);
    for (const alan of ["tahmin", "kotumser", "iyimser", "tavan"] as const) {
      const dizi = gun.map((d) => d[alan]);
      assert.equal(tepeSaati(dizi), 12, `${GUN_ADLARI[g]} ${alan}: tepe saati ${tepeSaati(dizi)}`);
      assert.equal(dizi.filter((v) => v === dizi[12]).length, 1, `${GUN_ADLARI[g]} ${alan}: tepe tek saatte`);
    }
    if (g > BUGUN) continue;
    // gerçekleşen: bulut sapması olsa da tepe öğlen diliminde; sabah artar, öğleden sonra azalır (çizgide kulak / çift tepe yok)
    const gercek = gun.filter((d) => d.gercek !== null).map((d) => d.gercek as number);
    assert.equal(tepeSaati(gercek), 12, `${GUN_ADLARI[g]} gerçekleşen: tepe saati ${tepeSaati(gercek)}`);
    for (let s = 6; s < 12; s++) assert.ok(gercek[s + 1] > gercek[s], `${GUN_ADLARI[g]} gerçekleşen ${s}`);
    for (let s = 12; s < gercek.length - 1 && s < 18; s++) assert.ok(gercek[s + 1] < gercek[s], `${GUN_ADLARI[g]} gerçekleşen ${s}`);
  }
});

test("«Şimdi»: gerçekleşen yalnız şimdiye kadar var; şimdi anında tahmin ölçüme çapalı; aralık ufukla genişler", () => {
  for (const d of akis()) {
    const gecmis = d.gun < BUGUN || (d.gun === BUGUN && d.saat <= SIMDI_SAATI);
    assert.equal(d.gercek !== null, gecmis, `${GUN_ADLARI[d.gun]} ${d.saat}`);
  }
  const simdi = gunVerisi(BUGUN)[SIMDI_SAATI];
  assert.equal(simdi.tahmin, simdi.gercek, "iki çizgi «Şimdi»de aynı noktada buluşur");
  assert.ok(simdi.kotumser < simdi.tahmin && simdi.tahmin < simdi.iyimser);
  // yelpaze: aynı saatte alt sınırın tahmine uzaklığı bugün < yarın < +2. gün (üst sınırı açık gök tavanı keser)
  const pay = (g: number, s: number) => { const d = gunVerisi(g)[s]; return (d.tahmin - d.kotumser) / d.tahmin; };
  for (const s of [10, 13, 15]) {
    if (s > SIMDI_SAATI) assert.ok(pay(BUGUN, s) < pay(BUGUN + 1, s), `saat ${s}: bugün < yarın`);
    assert.ok(pay(BUGUN + 1, s) < pay(BUGUN + 2, s), `saat ${s}: yarın < +2. gün`);
  }
});

test("sapmalar gerçekçi ve iki yönlü: kırıntı fark yok (ya eşit ya en az 4 puan); her geçmiş günde hem eksik hem fazla saat", () => {
  for (let g = 0; g <= BUGUN; g++) {
    const farklar = gunVerisi(g).filter((d) => d.gercek !== null && !(g === BUGUN && d.saat === SIMDI_SAATI)).map((d) => ({ saat: d.saat, fark: (d.gercek as number) - d.tahmin }));
    for (const f of farklar) assert.ok(f.fark === 0 || Math.abs(f.fark) >= 0.04, `${GUN_ADLARI[g]} ${f.saat}: ${f.fark.toFixed(3)} kırıntı fark`);
    assert.ok(farklar.some((f) => f.fark < 0), `${GUN_ADLARI[g]}: eksik üretim saati yok`);
    assert.ok(farklar.some((f) => f.fark > 0), `${GUN_ADLARI[g]}: fazla üretim saati yok`);
    assert.ok(farklar.every((f) => Math.abs(f.fark) <= 0.12), `${GUN_ADLARI[g]}: abartılı sapma`);
  }
});

test("teslim günü (üretim programı): 24 saat; program aralığın içinde ve EAK'ın altında; EAK temiz santral düzeyinde (%95–100)", () => {
  const gun = teslimGunu();
  assert.equal(TESLIM_GUNU, BUGUN + 1);
  assert.deepEqual(gun.map((s) => s.saat), Array.from({ length: 24 }, (_, i) => i));
  const kaynak = gunVerisi(TESLIM_GUNU);
  gun.forEach((s, i) => {
    assert.deepEqual([s.program, s.kotumser, s.iyimser], [kaynak[i].tahmin, kaynak[i].kotumser, kaynak[i].iyimser], `saat ${s.saat}: tahmin akışıyla aynı kaynak`);
    assert.ok(s.kotumser <= s.program && s.program <= s.iyimser && s.iyimser <= s.eak, `saat ${s.saat}`);
    assert.equal(s.eak, EAK_ORANI);
  });
  assert.ok(EAK_ORANI > Math.max(...gun.map((s) => s.iyimser)) && EAK_ORANI <= 1, "EAK tek düz sınır: programın üstünde, kurulu gücün altında");
  assert.ok(EAK_ORANI >= 0.95, `EAK ${EAK_ORANI}: eksiksiz çalışan santralde emre amade kapasite kurulu gücün hemen altındadır`);
  assert.ok(EAK_ORANI > Math.max(...ACIK_GOK), "en berrak günün açık gök tavanı da EAK'ın altında: iyimser sınır hiçbir gün EAK'ı aşamaz");
  // EAK hava durumundan bağımsız: gece saatinde de aynı değer (program sıfır olsa da santral emre amade)
  assert.equal(new Set(gun.map((s) => s.eak)).size, 1);
  // aralık iki yöne de açık: tepe saatinde program hem alt hem üst sınırdan ayrışır
  const tepe = gun[12];
  assert.ok(tepe.program - tepe.kotumser >= 0.04 && tepe.iyimser - tepe.program >= 0.03, `${tepe.kotumser} / ${tepe.program} / ${tepe.iyimser}`);
});

test("uzlaştırma günü (program ve gerçekleşen): on beş saat; 09:00–11:00 eksik, 14:00–16:00 fazla üretim; fark = gerçekleşen − program", () => {
  const gun = uzlastirmaGunu();
  assert.equal(UZLASTIRMA_GUNU, BUGUN - 1);
  assert.deepEqual(gun.map((s) => s.saat), Array.from({ length: 15 }, (_, i) => i + UZLASTIRMA_SAATLERI[0]));
  for (const s of gun) {
    assert.ok(Math.abs(s.fark - (s.gercek - s.program)) < 1e-9, `saat ${s.saat}`);
    assert.equal(s.yon, s.fark < 0 ? "eksik" : s.fark > 0 ? "fazla" : "esit", `saat ${s.saat}`);
  }
  assert.deepEqual(gun.filter((s) => s.yon === "eksik").map((s) => s.saat), [9, 10]);
  assert.deepEqual(gun.filter((s) => s.yon === "fazla").map((s) => s.saat), [14, 15]);
  for (const s of gun.filter((x) => x.yon !== "esit")) assert.ok(Math.abs(s.fark) >= 0.04, `saat ${s.saat}: fark çizimde seçilir (${s.fark})`);
  // en büyük eksik üretim 10:00 diliminde: bekleme sırasında şeridin ve kalem kartlarının durduğu saat
  assert.equal(gun.reduce((a, b) => (b.fark < a.fark ? b : a)).saat, 10);
  // sapmalar öğlen diliminin iki yanında: programın da gerçekleşenin de tepesi 12:00 sütunu
  assert.equal(gun.reduce((a, b) => (b.gercek > a.gercek ? b : a)).saat, 12);
  assert.equal(gun.reduce((a, b) => (b.program > a.program ? b : a)).saat, 12);
  // pencerenin iki ucu gece: ilk iki ve son iki dilim sıfır (gün doğumu ve batımı grafiğin içinde)
  assert.deepEqual([gun[0], gun[1], gun[13], gun[14]].map((s) => s.program + s.gercek), [0, 0, 0, 0]);
});

test("on beş dakikalık doku: 96 çeyrek; saatin dört çeyreği saatlik değere ortalanır; aralık sırası ve tavan korunur", () => {
  assert.deepEqual([CEYREK, SIMDI_CEYREGI], [4, SIMDI_SAATI * 4 + 2]);
  for (let gun = 0; gun < GUN_SAYISI; gun++) {
    const c = ceyrekGunu(gun), saatlik = gunVerisi(gun);
    assert.equal(c.length, SAAT_SAYISI * CEYREK);
    assert.equal(c, ceyrekGunu(gun), "bellekli: her okuyan aynı diziyi görür");
    c.forEach((d, i) => {
      const ad = `${GUN_ADLARI[gun]} ${d.saat}:${d.dakika}`;
      assert.deepEqual([d.gun, d.saat, d.dakika], [gun, Math.floor(i / CEYREK), (i % CEYREK) * 15], ad);
      for (const v of [d.tahmin, d.kotumser, d.iyimser, d.tavan, d.gercek ?? 0]) assert.ok(sonlu(v) && v >= 0 && v <= EAK_ORANI, `${ad}: ${v}`);
      assert.ok(d.kotumser <= d.tahmin && d.tahmin <= d.iyimser && d.iyimser <= d.tavan, `${ad}: ${d.kotumser} ≤ ${d.tahmin} ≤ ${d.iyimser} ≤ tavan ${d.tavan}`);
      if (d.gercek !== null) assert.ok(d.gercek <= d.tavan, `${ad}: gerçekleşen ${d.gercek} açık gök tavanını (${d.tavan}) aşamaz`);
      if (saatlik[d.saat].tahmin === 0) assert.deepEqual([d.tahmin, d.kotumser, d.iyimser, d.gercek ?? 0], [0, 0, 0, 0], `${ad}: gece kesin sıfır`);
      const gecmis = gun < BUGUN || (gun === BUGUN && i <= SIMDI_CEYREGI);
      assert.equal(d.gercek !== null, gecmis, `${ad}: gerçekleşen yalnız «Şimdi»ye kadar`);
    });
    for (const s of saatlik) {
      const dort = c.slice(s.saat * CEYREK, (s.saat + 1) * CEYREK), ort = (al: (d: (typeof c)[number]) => number) => dort.reduce((a, d) => a + al(d), 0) / CEYREK;
      const simdiSaati = gun === BUGUN && s.saat === SIMDI_SAATI;
      if (!simdiSaati) assert.ok(Math.abs(ort((d) => d.tahmin) - s.tahmin) < 0.0011, `${GUN_ADLARI[gun]} ${s.saat}: tahmin ortalaması ${ort((d) => d.tahmin)} ≠ ${s.tahmin}`);
      if (gun < BUGUN && s.gercek !== null && s.gercek < 0.9) assert.ok(Math.abs(ort((d) => d.gercek ?? 0) - s.gercek) < 0.0011, `${GUN_ADLARI[gun]} ${s.saat}: gerçekleşen ortalaması`);
    }
  }
  // «Şimdi»de mavi eğri kehribar eğrinin bittiği noktadan başlar (kopukluk yok)
  const simdi = ceyrekGunu(BUGUN)[SIMDI_CEYREGI];
  assert.equal(simdi.tahmin, simdi.gercek);
  // bulut dokusu: geçmiş günün gerçekleşeni tahmin eğrisinden ayrışır ama deterministiktir
  const dun = ceyrekGunu(BUGUN - 1).filter((d) => d.tahmin > 0.1);
  assert.ok(dun.filter((d) => Math.abs(d.gercek! - d.tahmin) > 0.01).length > dun.length / 3, "gerçekleşen eğrisi dokulu");
  // aralık ileriye doğru açılır: yarının öğle aralığı bugünün «Şimdi» sonrasından geniş
  const gen = (d: { iyimser: number; kotumser: number }) => d.iyimser - d.kotumser;
  assert.ok(gen(ceyrekGunu(BUGUN + 1)[50]) > gen(ceyrekGunu(BUGUN)[SIMDI_CEYREGI + 1]));
});
