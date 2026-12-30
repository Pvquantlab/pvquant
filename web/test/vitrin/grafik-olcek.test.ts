// Canlı grafiklerin ölçek katmanı (grafikler/olcek.ts) ile üç görünümün modeli (grafikler/gorunum.ts):
// imleç → adım dönüşümü, zaman eğrisi ve tersi, on beş dakikalık okuma; şeritteki her sayı veriden biçimlenir.
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);   // uzantısız göreli içe aktarmalar (.ts) çözülsün

const { ESIK_AGIRLIGI, GECE_AGIRLIGI, araDeger, egriDegeri, indeksBul, sikistir, sureAgirliklari, ters, zamanEgrisi } = await import("../../src/features/vitrin/grafikler/olcek.ts");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { AKIS_GUNLERI, BUGUN, CEYREK, EAK_ORANI, PENCERE, SAAT_SAYISI, SIMDI_CEYREGI, UZLASTIRMA_GUNU, ceyrekGunu, teslimGunu, uzlastirmaGunu } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");
const { aralik, puan, yuzde1, yuzdeYa, YOK } = await import("../../src/features/vitrin/grafikler/bicim.ts");

test("ölçek: sıkıştırma ve imleç → adım dönüşümü uçlarda tam değer verir", () => {
  assert.deepEqual([sikistir(-1), sikistir(0.4), sikistir(2), sikistir(7, 0, 5)], [0, 0.4, 1, 5]);
  assert.deepEqual([indeksBul(0, 15), indeksBul(0.0666, 15), indeksBul(0.0667, 15), indeksBul(0.999, 15), indeksBul(1, 15), indeksBul(-2, 15), indeksBul(9, 15)], [0, 0, 1, 14, 14, 0, 14]);
  for (const adet of [15, 288]) for (let i = 0; i < adet; i++) assert.equal(indeksBul((i + 0.5) / adet, adet), i, `adım ortası ${i}/${adet}`);
});

test("monoton eğri taşmaz: sıfırdan keskin kalkan, tavana değen ve zıplayan verilerde komşu iki değerin dışına çıkmaz", () => {
  for (const dizi of [[0, 0, 0.6, 0.9, 1, 1, 0.3, 0, 0], [0, 1, 0, 1, 0], [0.2, 0.2, 0.2], [0, 0.05, 0.9, 0.92, 0.1]]) {
    const d = dizi.map((v, i) => [i, v] as const);
    for (let x = 0; x <= dizi.length - 1; x += 0.01) {
      const i = Math.min(dizi.length - 2, Math.floor(x)), y = egriDegeri(d, x);
      assert.ok(y >= Math.min(dizi[i], dizi[i + 1]) - 1e-9 && y <= Math.max(dizi[i], dizi[i + 1]) + 1e-9, `${dizi} @ ${x.toFixed(2)}: ${y}`);
    }
    dizi.forEach((v, i) => assert.ok(Math.abs(egriDegeri(d, i) - v) < 1e-9, "düğümden geçer"));
  }
});

test("ara değer: imleç noktası çizilen çizginin tam üstünde; boş komşuda öteki değer, ikisi de boşsa nokta yok", () => {
  const dizi = [0, 0.4, 0.8, null, null];
  assert.equal(araDeger(dizi, 0.1), 0, "ilk adımın ortası");
  assert.ok(Math.abs(araDeger(dizi, 0.2)! - 0.2) < 1e-9, "iki adımın tam arası");
  assert.equal(araDeger(dizi, 0.5), 0.8);
  assert.equal(araDeger(dizi, 0.55), 0.8, "sağ komşu boş: son değer");
  assert.equal(araDeger(dizi, 0.75), null);
  assert.equal(araDeger(dizi, -1), 0);
  assert.equal(araDeger([null, 0.5], 0.3), null);
  assert.equal(araDeger([null, 0.5], 0.9), 0.5);
});

test("zaman eğrisi ve tersi: gece hızlı geçilir, eğri tekdüze; ters işlev akışı bırakılan konumdan sürdürür", () => {
  assert.ok(GECE_AGIRLIGI < ESIK_AGIRLIGI && ESIK_AGIRLIGI < 1);
  const uretim = [false, false, false, true, true, true, true, false, false, false];
  const w = sureAgirliklari(uretim);
  assert.deepEqual(w, [GECE_AGIRLIGI, GECE_AGIRLIGI, ESIK_AGIRLIGI, 1, 1, 1, 1, ESIK_AGIRLIGI, GECE_AGIRLIGI, GECE_AGIRLIGI]);
  const f = zamanEgrisi(w);
  assert.ok(Math.abs(f(0)) < 1e-9 && Math.abs(f(1) - 1) < 1e-9);
  for (let i = 1; i <= 500; i++) assert.ok(f(i / 500) > f((i - 1) / 500), `tekdüze ${i}`);
  // sürenin çoğu üretim penceresinde (konum 0,3–0,7) harcanır
  const icinde = Array.from({ length: 1000 }, (_, i) => f(i / 1000)).filter((k) => k >= 0.3 && k < 0.7).length / 1000;
  assert.ok(icinde > 0.7, `üretim payı ${icinde}`);
  for (const hedef of [0, 0.05, 0.31, 0.5, 0.77, 1]) assert.ok(Math.abs(f(ters(f, hedef)) - hedef) < 1e-4, `ters ${hedef}`);
  assert.ok(Math.abs(ters((u: number) => u, 0.37) - 0.37) < 1e-6);
});

test("tahmin görünümü: üç gün × 96 çeyrek; «Şimdi» verideki çeyrekte; şerit okuması veriyle birebir", () => {
  const m = tahminModeli();
  assert.equal(m, tahminModeli(), "bellekli");
  assert.deepEqual([m.tur, m.gunSayisi, m.adet, m.sayfa], ["tahmin", 3, 3 * SAAT_SAYISI * CEYREK, CEYREK]);
  assert.deepEqual(AKIS_GUNLERI, [BUGUN - 1, BUGUN, BUGUN + 1]);
  assert.equal(m.simdi, SAAT_SAYISI * CEYREK + SIMDI_CEYREGI);
  assert.equal(m.odak, m.simdi, "açılışta şerit «Şimdi»yi okur");
  assert.ok(Math.abs(m.simdiKonum - (m.simdi + 0.5) / m.adet) < 1e-12);
  assert.deepEqual(m.degerler, AKIS_GUNLERI.flatMap((g) => ceyrekGunu(g)), "model veri üretmez");
  m.degerler.forEach((d, i) => {
    const o = m.okuma(i);
    assert.deepEqual(o.olcumler, [
      { ad: "Gerçekleşen", deger: yuzdeYa(d.gercek), ton: "gercek" },
      { ad: "Tahmin", deger: yuzde1(d.tahmin), ton: "tahmin" },
      { ad: "Aralık", deger: aralik(d.kotumser, d.iyimser), ton: "bant" },
    ], o.etiket);
    assert.equal(o.simdi, i === m.simdi);
    assert.equal(d.gercek === null, i > m.simdi, `${o.etiket}: gerçekleşen yalnız «Şimdi»ye kadar`);
  });
  assert.equal(m.okuma(m.simdi).etiket, "Bugün 12:30");
  assert.equal(m.okuma(0).etiket, "Dün 00:00");
  assert.equal(m.okuma(m.adet - 1).etiket, "Yarın 23:45");
  assert.match(m.okuma(m.simdi).sesli, /^Bugün 12:30, şimdi: Gerçekleşen %\d+,\d; Tahmin %\d+,\d; Aralık %\d+,\d–%\d+,\d\.$/);
  assert.match(m.okuma(m.simdi + 8).sesli, /^Bugün 14:30: Gerçekleşen henüz yok; /, `tire sesli okunmaz (${YOK})`);
  // eksen: gün adları gün başlangıcında, öğle işaretleri ikincil; zaman hapı çeyreğe yuvarlanır
  assert.deepEqual(m.isaretler.filter((i) => !i.ikincil), [{ konum: 0, ad: "Dün" }, { konum: 1 / 3, ad: "Bugün" }, { konum: 2 / 3, ad: "Yarın" }]);
  assert.deepEqual(m.isaretler.filter((i) => i.ikincil).map((i) => [i.ad, +(i.konum * 6).toFixed(6)]), [["12:00", 1], ["12:00", 3], ["12:00", 5]]);
  assert.deepEqual([m.saat(0), m.saat(m.simdiKonum), m.saat((15.75 + 24) / 72 + 1e-9), m.saat(1)], ["00:00", "12:30", "15:45", "23:45"]);
});

test("program görünümü: 05:00–20:00 penceresinde on beş saatlik plato; her saat aralığın içinde, EAK'ın altında", () => {
  const m = programModeli(), gun = teslimGunu();
  assert.deepEqual(PENCERE, [5, 19]);
  assert.equal(m.adet, 15);
  assert.deepEqual(m.saatler, gun.filter((s) => s.saat >= 5 && s.saat <= 19));
  for (const s of gun) if (s.saat < 5 || s.saat > 19) assert.equal(s.program, 0, `pencere dışı saat ${s.saat}: program sıfır (alttaki not bunu söyler)`);
  assert.equal(m.eak, EAK_ORANI);
  m.saatler.forEach((s, i) => {
    assert.ok(s.kotumser <= s.program && s.program <= s.iyimser && s.iyimser <= m.eak, `saat ${s.saat}`);
    assert.deepEqual(m.okuma(i).olcumler, [
      { ad: "Program", deger: yuzde1(s.program), ton: "tahmin" },
      { ad: "Kötümser–iyimser", deger: aralik(s.kotumser, s.iyimser), ton: "bant" },
      { ad: "EAK", deger: yuzde1(s.eak), ton: "sinir" },
    ]);
  });
  assert.equal(m.saatler[m.odak].program, Math.max(...m.saatler.map((s) => s.program)), "açılışta tepe saati okunur");
  assert.equal(m.okuma(0).etiket, "Yarın 05:00");
  assert.deepEqual(m.isaretler.map((i) => [i.ad, +(i.konum * 15).toFixed(6), i.ikincil]), [["06:00", 1, false], ["09:00", 4, true], ["12:00", 7, false], ["15:00", 10, true], ["18:00", 13, false]]);
  assert.deepEqual([m.saat(0), m.saat(0.5), m.saat(10.75 / 15 + 1e-9), m.saat(1)], ["05:00", "12:30", "15:45", "19:45"]);
});

test("program ve gerçekleşen görünümü: saatlik program + çeyreklik gerçekleşen; çeyrek ortalaması saatlik değerdir", () => {
  const m = sapmaModeli(), gun = uzlastirmaGunu();
  assert.equal(m.adet, 15);
  assert.deepEqual(m.saatler, gun);
  assert.equal(m.gercek.length, 15 * CEYREK);
  assert.deepEqual(m.gercek, ceyrekGunu(UZLASTIRMA_GUNU).filter((d) => d.saat >= 5 && d.saat <= 19).map((d) => d.gercek));
  m.saatler.forEach((s, i) => {
    const ort = m.gercek.slice(i * CEYREK, (i + 1) * CEYREK).reduce((a, v) => a + v, 0) / CEYREK;
    assert.ok(Math.abs(ort - s.gercek) < 0.0011, `saat ${s.saat}: eğrinin saat ortalaması ${ort} = saatlik ${s.gercek}`);
    const o = m.okuma(i).olcumler;
    assert.deepEqual(o.slice(0, 2), [{ ad: "Gerçekleşen", deger: yuzde1(s.gercek), ton: "gercek" }, { ad: "KGÜP", deger: yuzde1(s.program), ton: "tahmin" }]);
    assert.deepEqual(o[2], { ad: { eksik: "Eksik üretim", fazla: "Fazla üretim", esit: "Sapma" }[s.yon], deger: puan(s.fark), ton: s.yon === "esit" ? "notr" : s.yon });
  });
  assert.equal(m.enBuyukFark, Math.max(...gun.map((s) => Math.abs(s.fark))));
  assert.equal(m.saatler[m.odak].fark, Math.min(...gun.map((s) => s.fark)), "açılışta en büyük eksik üretim saati okunur");
  assert.ok(gun.some((s) => s.yon === "fazla") && gun.some((s) => s.yon === "eksik"), "iki yön de görünür");
});
