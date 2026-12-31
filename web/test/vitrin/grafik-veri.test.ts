// Canlı grafiklerin veri motoru (grafikler/temsiliVeri.ts) ve görünüm modelleri (grafikler/gorunum.ts): referans telemetri
// tuvalinin veri bölümünün birebir taşınması. Sayılar elle yazılmaz; burada değişmezleri bekçilenir: nokta sayıları, «Şimdi»
// anı, gece sıfır, 0 ≤ kötümser ≤ tahmin ≤ iyimser ≤ açık gökyüzü ≤ EAK, programın kendi aralığının içinde kalması, şerit
// okumasının veriyle birebir olması ve görünür yüzeyde iç terim bulunmaması.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);   // uzantısız göreli içe aktarmalar (.ts) çözülsün

const { DATASETS, EAK_VAL, GORELI_ADLAR, NOW_IDX_3D, TESLIM_GUNU, UZLASTIRMA_GUNU, attachHourlyBlocks, buildDayPoint, cloudNoise, raporSaatleri } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");
const { farkYonu, programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { aralik, puan, yuzde1, YOK } = await import("../../src/features/vitrin/grafikler/bicim.ts");

const oku = (ad: string) => readFileSync(new URL(`../../src/features/vitrin/grafikler/${ad}`, import.meta.url), "utf8");
const yorumsuz = (kod: string) => kod.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const tekOndalik = (v: number) => Math.abs(v * 10 - Math.round(v * 10)) < 1e-9;

test("üç veri seti: akış 289 nokta (Dün 00:00 → Yarın 24:00), program ve uzlaştırma günü 05:00–20:00 (61 nokta)", () => {
  assert.equal(EAK_VAL, 96);
  assert.deepEqual([...GORELI_ADLAR], ["Dün", "Bugün", "Yarın"]);
  assert.deepEqual([UZLASTIRMA_GUNU, TESLIM_GUNU], [0, 2]);
  const { flow3d, kgup, actual } = DATASETS;
  assert.deepEqual([flow3d.points.length, kgup.points.length, actual.points.length], [289, 61, 61]);
  assert.deepEqual([flow3d.mode, kgup.mode, actual.mode], ["flow3d", "kgup", "actual"]);
  // akış: gün sınırları ve «Şimdi» = Bugün 13:30 (150. nokta)
  assert.equal(NOW_IDX_3D, 150);
  assert.equal(flow3d.nowIndex, NOW_IDX_3D);
  assert.equal(flow3d.points[0].fullLabel, "Dün · 00:00");
  assert.equal(flow3d.points[NOW_IDX_3D].fullLabel, "Bugün · 13:30");
  assert.equal(flow3d.points[288].fullLabel, "Yarın · 24:00", "son nokta günün kapanışı: 23:45 iki kez yazılmaz");
  assert.equal(flow3d.points[287].fullLabel, "Yarın · 23:45");
  for (const set of [flow3d, actual]) assert.equal(new Set(set.points.map((p) => p.fullLabel)).size, set.points.length, `${set.mode}: her noktanın saati benzersiz`);
  assert.deepEqual([48, 144, 240].map((i) => flow3d.points[i].dayName), ["Dün", "Bugün", "Yarın"], "eksendeki gün adları gün ortasından okunur");
  flow3d.points.forEach((p, i) => { if (i < 288) assert.equal(p.absStep, i); });
  // program: teslim günü, yalnız tam saat etiketi; uzlaştırma günü: çeyrek saat etiketi
  assert.equal(kgup.points[0].fullLabel, "Yarın · 05:00");
  assert.equal(kgup.points[60].fullLabel, "Yarın · 20:00");
  assert.equal(actual.points[0].fullLabel, "Dün · 05:00");
  assert.equal(actual.points[29].fullLabel, "Dün · 12:15");
  assert.equal(actual.points[60].fullLabel, "Dün · 20:00");
  for (const p of kgup.points) assert.match(p.fullLabel, /^Yarın · \d\d:00$/, "program başlığında çeyrek saat yok");
  for (const set of [flow3d, kgup, actual]) for (const p of set.points) assert.match(p.hourLabel, /^\d\d:00$/);
});

test("gerçekleşen ve tahmin: «Şimdi»ye kadar gerçekleşen var, sonrası yok (sayı uydurulmaz); teslim gününde gerçekleşen hiç yok", () => {
  const { flow3d, kgup, actual } = DATASETS;
  flow3d.points.forEach((p, i) => {
    assert.equal(p.isForecast, i > NOW_IDX_3D, p.fullLabel);
    if (p.isForecast) assert.equal(p.actual, null, p.fullLabel); else assert.equal(p.actual, p.forecast, p.fullLabel);
  });
  assert.equal(flow3d.points.filter((p) => !p.isForecast).length, NOW_IDX_3D + 1);
  for (const p of kgup.points) { assert.equal(p.actual, null); assert.equal(p.isForecast, true); }
  for (const p of actual.points) { assert.notEqual(p.actual, null); assert.equal(p.isForecast, false); }
});

test("değişmezler: gece sıfır; 0 ≤ kötümser ≤ tahmin ≤ iyimser ≤ açık gökyüzü ≤ EAK; tek ondalık; NaN yok", () => {
  for (const set of Object.values(DATASETS)) {
    for (const p of set.points) {
      for (const v of [p.clearSky, p.forecast, p.p10, p.p90, p.kgup, p.kgupP10, p.kgupP90]) { assert.ok(Number.isFinite(v), p.fullLabel); assert.ok(tekOndalik(v), `${p.fullLabel}: ${v}`); assert.ok(v >= 0 && v <= EAK_VAL, `${p.fullLabel}: ${v}`); }
      assert.ok(p.p10 <= p.forecast && p.forecast <= p.p90 + 1e-9, `${p.fullLabel}: ${p.p10} ≤ ${p.forecast} ≤ ${p.p90}`);
      assert.ok(p.p90 <= p.clearSky + 0.05, `${p.fullLabel}: iyimser sınır açık gökyüzünü aşmaz`);
      const saat = p.stepInDay / 4;
      if (saat <= 5.75 || saat >= 18.75) assert.deepEqual([p.clearSky, p.forecast, p.p10, p.p90], [0, 0, 0, 0], `${p.fullLabel}: gece`);
    }
  }
  // gün ortasında üretim var; tepe gün ortasındadır (sabah 09:00'da tepe yapan bozuk gün değil)
  for (const g of [0, 1, 2]) {
    const gun = DATASETS.flow3d.points.slice(g * 96, g * 96 + 96);
    const tepe = gun.reduce((a, p) => (p.clearSky > a.clearSky ? p : a));
    assert.ok(tepe.stepInDay / 4 >= 11.5 && tepe.stepInDay / 4 <= 13, `${GORELI_ADLAR[g]}: tepe ${tepe.timeLabel}`);
    assert.ok(tepe.clearSky > 80 && tepe.clearSky < 90);
  }
  // tahmin ufku uzadıkça aralık açılır
  const genislik = (i: number) => DATASETS.flow3d.points[i].p90 - DATASETS.flow3d.points[i].p10;
  assert.ok(genislik(96 * 2 + 48) > genislik(96 + 60), "yarın öğlen aralığı, bugün öğleden sonra aralığından geniş");
});

test("teslim günü programı: öğle zirvesi %78–82; her üreten saatte kötümser < program < iyimser ve program EAK %96'nın altında", () => {
  const saatler = Array.from({ length: 15 }, (_, b) => DATASETS.kgup.points[b * 4]);
  const zirve = Math.max(...saatler.map((p) => p.kgup)), tepe = saatler.find((p) => p.kgup === zirve)!;
  assert.ok(zirve >= 78 && zirve <= 82, `zirve %${zirve}`);
  assert.ok(["11:00", "12:00", "13:00"].includes(tepe.hourLabel), `zirve öğle saatinde: ${tepe.hourLabel}`);
  for (const p of saatler) {
    assert.ok(p.kgup < EAK_VAL && p.kgupP90 <= EAK_VAL, `${p.hourLabel}: tavanın altında`);
    if (p.kgup >= 0.5) assert.ok(p.kgupP10 < p.kgup && p.kgup < p.kgupP90, `${p.hourLabel}: ${p.kgupP10} < ${p.kgup} < ${p.kgupP90}`);
    else assert.deepEqual([p.kgup, p.kgupP10, p.kgupP90], [0, 0, 0], `${p.hourLabel}: üretim yok`);
  }
  // tek tepeli gün: zirveye dek artar, sonra azalır (eğri dalgalanmaz)
  const k = saatler.map((p) => p.kgup), t = k.indexOf(zirve);
  for (let i = 1; i < k.length; i++) assert.ok(i <= t ? k[i] >= k[i - 1] : k[i] <= k[i - 1], `${saatler[i].hourLabel}: ${k[i - 1]} → ${k[i]}`);
  // iki «Yarın» tek gündür: üç günlük akışın üçüncü günü, programın okuduğu noktalarla birebir aynıdır
  const akis = DATASETS.flow3d.points;
  for (const p of DATASETS.kgup.points) {
    const q = akis[TESLIM_GUNU * 96 + p.stepInDay];
    assert.deepEqual([q.forecast, q.p10, q.p90, q.clearSky], [p.forecast, p.p10, p.p90, p.clearSky], `Yarın ${p.timeLabel}`);
  }
  const yarin = akis.slice(TESLIM_GUNU * 96), akisZirve = Math.max(...yarin.map((p) => p.forecast));
  assert.ok(akisZirve >= 78 && akisZirve <= 82 && Math.abs(akisZirve - zirve) < 1, `akışta Yarın zirvesi %${akisZirve}, programda %${zirve}`);
  for (const p of yarin) if (p.forecast >= 0.5) assert.ok(p.p10 < p.forecast && p.forecast < p.p90 && p.p90 <= p.clearSky && p.clearSky < EAK_VAL, `${p.fullLabel}: ${p.p10} < ${p.forecast} < ${p.p90} ≤ ${p.clearSky}`);
  assert.doesNotMatch(oku("temsiliVeri.ts"), /teslim = false|NOW_IDX_3D, true\)/, "teslim günü için ayrı profil yok");
});

test("saatlik program (attachHourlyBlocks): saatin dört çeyreğinde aynı değer; teslim gününde her saat kendi aralığının İÇİNDE", () => {
  const { kgup, actual } = DATASETS;
  for (const set of [kgup, actual]) {
    for (let b = 0; b < 15; b++) {
      const blok = set.points.slice(b * 4, b * 4 + 4);
      for (const p of blok) assert.deepEqual([p.kgup, p.kgupP10, p.kgupP90], [blok[0].kgup, blok[0].kgupP10, blok[0].kgupP90], `${set.mode} ${blok[0].hourLabel}`);
    }
  }
  let ureten = 0;
  for (let b = 0; b < 15; b++) {
    const p = kgup.points[b * 4];
    assert.ok(p.kgupP10 <= p.kgup && p.kgup <= p.kgupP90, `${p.hourLabel}: ${p.kgupP10} ≤ ${p.kgup} ≤ ${p.kgupP90}`);
    assert.ok(p.kgup <= EAK_VAL);
    if (p.kgup >= 0.5) { ureten++; assert.ok(p.kgup > p.kgupP10 && p.kgup < p.kgupP90, `${p.hourLabel}: program aralığın kenarına yapışmaz`); }
  }
  assert.ok(ureten >= 11, `${ureten} üreten saat`);
  assert.deepEqual([kgup.points[0].kgup, kgup.points[56].kgup], [0, 0], "05:00 ve 19:00 saatleri sıfır");
  // uzlaştırma gününde program ile gerçekleşen arasında iki yönde de fark var (fazla ve eksik üretim)
  const farklar = actual.points.map((p) => (p.actual ?? 0) - p.kgup);
  assert.ok(farklar.some((f) => f > 1) && farklar.some((f) => f < -1));
  // işlev saftır: aynı girdi → aynı çıktı
  const yeniden = attachHourlyBlocks(Array.from({ length: 61 }, (_, k) => buildDayPoint(2, 20 + k, NOW_IDX_3D)), false);
  assert.deepEqual(yeniden.map((p) => p.kgup), kgup.points.map((p) => p.kgup));
  assert.equal(cloudNoise(1.25), cloudNoise(1.25));
  const veri = yorumsuz(oku("temsiliVeri.ts"));
  assert.doesNotMatch(veri, /fetch\(|import\.meta|Date\.now|new Date|Math\.random/, "deterministik: her açılışta aynı günler");
  for (const ad of ["export function cloudNoise", "export function buildDayPoint", "export function attachHourlyBlocks", "export const NOW_IDX_3D = 96 + 54;"]) assert.ok(veri.includes(ad), ad);
});

test("saatlik tahmin görünümü: şerit okuması veriyle birebir; «Şimdi»den önce Gerçekleşen, sonra Tahmin", () => {
  const m = tahminModeli(), pts = DATASETS.flow3d.points;
  assert.deepEqual([m.tur, m.adet, m.odak], ["tahmin", 289, NOW_IDX_3D]);
  assert.equal(m, tahminModeli(), "model belleklidir");
  const simdi = m.okuma(m.odak), p = pts[NOW_IDX_3D];
  assert.deepEqual([simdi.etiket, simdi.rozet, simdi.rozetTonu], ["Bugün · 13:30", "Gerçekleşen", "gercek"]);
  assert.deepEqual(simdi.olcumler.map((o) => [o.ad, o.deger, o.ton, o.katman]), [
    ["Gerçekleşen", yuzde1(p.actual), "gercek", "actual"], ["Kötümser–iyimser", YOK, "bant", "band"],
    ["Bulutsuz hava", yuzde1(p.clearSky), undefined, "clearsky"], ["Bulut etkisi", yuzde1(Math.max(0, p.clearSky - p.actual!)), undefined, undefined],
  ]);
  const i = 96 * 2 + 50, ileri = m.okuma(i), q = pts[i];
  assert.deepEqual([ileri.etiket, ileri.rozet, ileri.rozetTonu], ["Yarın · 12:30", "Tahmin", "tahmin"]);
  assert.deepEqual(ileri.olcumler.map((o) => [o.ad, o.deger]), [
    ["Tahmin", yuzde1(q.forecast)], ["Kötümser–iyimser", aralik(q.p10, q.p90)], ["Bulutsuz hava", yuzde1(q.clearSky)], ["Bulut etkisi", yuzde1(Math.max(0, q.clearSky - q.forecast))],
  ]);
  assert.equal(m.okuma(288).olcumler[1].deger, yuzde1(0), "gece: aralık yok, sıfır yazılır");
  assert.equal(simdi.sesli, `Bugün · 13:30: Gerçekleşen ${yuzde1(p.actual)}; Kötümser–iyimser henüz yok; Bulutsuz hava ${yuzde1(p.clearSky)}; Bulut etkisi ${yuzde1(Math.max(0, p.clearSky - p.actual!))}.`);
  assert.deepEqual(m.lejant.map((l) => [l.katman, l.ad, l.ton]), [["actual", "Gerçekleşen", "gercek"], ["forecast", "Tahmin", "tahmin"], ["band", "Kötümser–iyimser", "bant"], ["clearsky", "Bulutsuz hava", "gok"]]);
  assert.equal(m.nokta(-5), pts[0]);
  assert.equal(m.nokta(999), pts[288]);
});

test("üretim programı görünümü: on beş saatlik adım; şerit tam saat okur; EAK sınırı ve tavana pay veriden", () => {
  const m = programModeli(), pts = DATASETS.kgup.points;
  assert.deepEqual([m.tur, m.adet, m.odak], ["program", 15, 7]);
  for (let b = 0; b < 15; b++) {
    const o = m.okuma(b), p = pts[b * 4];
    assert.equal(m.nokta(b), p);
    assert.equal(o.etiket, `Yarın · ${String(b + 5).padStart(2, "0")}:00`);
    assert.deepEqual([o.rozet, o.rozetTonu], ["Yarının programı", "tahmin"]);
    assert.deepEqual(o.olcumler.map((x) => [x.ad, x.deger, x.katman]), [
      ["Program (KGÜP)", yuzde1(p.kgup), "kgup"], ["Kötümser–iyimser", p.kgupP90 > 0.1 ? aralik(p.kgupP10, p.kgupP90) : yuzde1(0), "band"],
      ["EAK Sınırı", yuzde1(EAK_VAL), "eak"], ["Sınıra kalan", yuzde1(Math.max(0, EAK_VAL - p.kgup)), undefined],
    ]);
  }
  assert.equal(m.okuma(7).etiket, "Yarın · 12:00");
  assert.deepEqual(m.lejant.map((l) => [l.katman, l.ad, l.ton]), [["kgup", "Program (KGÜP)", "tahmin"], ["band", "Kötümser–iyimser", "bant"], ["eak", "EAK Sınırı (%96)", "sinir"]]);
});

test("program ve gerçekleşen görünümü: sapma işaretli puan; yön şeridi, kart vurgusunu ve değer rengini birlikte belirler", () => {
  const m = sapmaModeli(), pts = DATASETS.actual.points;
  assert.deepEqual([m.tur, m.adet, m.odak], ["sapma", 61, 28]);
  assert.equal(m.okuma(m.odak).etiket, "Dün · 12:00");
  const yonler = new Set<string>();
  for (let i = 0; i < 61; i++) {
    const o = m.okuma(i), p = pts[i], fark = p.actual! - p.kgup, yon = farkYonu(fark);
    yonler.add(yon);
    assert.equal(m.yon(i), yon);
    assert.deepEqual([o.rozet, o.rozetTonu], ["Tamamlanan Gün", "gercek"]);
    assert.deepEqual(o.olcumler.map((x) => [x.ad, x.deger, x.katman, x.yon]), [
      ["Gerçekleşen", yuzde1(p.actual), "actual", undefined], ["Program (KGÜP)", yuzde1(p.kgup), "kgup", undefined],
      [{ fazla: "Fazla üretim", eksik: "Eksik üretim", esit: "Sapma" }[yon], puan(fark), "diff", yon], ["Bulutsuz hava", yuzde1(p.clearSky), "clearsky", undefined],
    ]);
  }
  assert.deepEqual([...yonler].sort(), ["eksik", "esit", "fazla"]);
  assert.deepEqual([farkYonu(0.04), farkYonu(-0.04), farkYonu(0.06), farkYonu(-0.06)], ["esit", "esit", "fazla", "eksik"]);
  assert.deepEqual(m.lejant.map((l) => [l.katman, l.ad, l.ton]), [["actual", "Gerçekleşen", "gercek"], ["kgup", "Program (KGÜP)", "tahmin"], ["diff", "Eksik / fazla üretim", "fark"], ["clearsky", "Bulutsuz hava", "gok"]]);
});

test("biçim: tek ondalık, virgül, yüzde işareti önde; değer yoksa tire; fark işaretli ve bölünmez boşluklu", () => {
  assert.deepEqual([yuzde1(0), yuzde1(54.2), yuzde1(96), yuzde1(null), yuzde1(Number.NaN)], ["%0,0", "%54,2", "%96,0", "—", "—"]);
  assert.equal(aralik(44.4, 63.6), "%44,4–%63,6");
  assert.deepEqual([puan(1.1), puan(-3.25), puan(0.04), puan(-0.04)], ["+1,1\u00A0puan", "−3,3\u00A0puan", "0,0\u00A0puan", "0,0\u00A0puan"]);
  assert.equal(YOK, "—");
});

test("görünür yüzey: iç terim yok — «Tahmin» ve «Kötümser–iyimser»; dönem raporu şeridi aynı veriden", () => {
  for (const m of [tahminModeli(), programModeli(), sapmaModeli()]) {
    const yazilar = [...m.lejant.map((l) => l.ad), ...Array.from({ length: m.adet }, (_, i) => m.okuma(i)).flatMap((o) => [o.etiket, o.rozet, o.sesli, ...o.olcumler.flatMap((x) => [x.ad, x.deger])])];
    for (const y of yazilar) {
      assert.doesNotMatch(y, /\bP\s?(10|50|90)\b|NaN|undefined|null/, y);
      if (m.tur === "program") assert.doesNotMatch(y, /:(15|30|45)/, `program şeridinde çeyrek saat: ${y}`);
    }
  }
  for (const ad of ["gorunum.ts", "Tuval.tsx", "HeroKonsol.tsx", "cizim.ts"]) assert.doesNotMatch(yorumsuz(oku(ad)), /"[^"\n]*\bP(10|50|90)\b[^"\n]*"|>[^<{\n]*\bP(10|50|90)\b/, `${ad}: görünür metinde iç terim`);
  const rapor = raporSaatleri();
  assert.deepEqual(rapor.map((r) => r.saat), [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]);
  rapor.forEach((r) => {
    const blok = DATASETS.actual.points.filter((p) => Math.floor(p.stepInDay / 4) === r.saat);
    assert.equal(blok.length, 4);
    assert.ok(Math.abs(r.gercek - blok.reduce((a, p) => a + p.actual!, 0) / 4) < 1e-9);
    assert.ok(Math.round(r.gercek / 5) >= 0 && Math.round(r.gercek / 5) <= 20, "çubuk sınıfı vt-h--0 … vt-h--20 aralığında");
  });
});
