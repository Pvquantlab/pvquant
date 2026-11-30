/** grafik-p0: saf veri dönüşümleri — eksik veri uydurulmaz (null ≠ 0), bant sırası doğrulanır, kırpma işaretlenir, günlük zarf. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("../panel/ts-cozucu.mjs", import.meta.url);
const { izgaraKur, gercekHizala } = await import("../../src/grafik/veri/saatlikSeri.ts");
const { bantHazirla, bantTutarli, bantSature } = await import("../../src/grafik/veri/bant.ts");
const { boslukAraliklari, ardisik } = await import("../../src/grafik/veri/eksik.ts");
const { sinirIndeksi, gecmisGelecek } = await import("../../src/grafik/veri/simdi.ts");
const { gunlukZarf } = await import("../../src/grafik/veri/gunluk.ts");
const { geceAraliklari } = await import("../../src/grafik/veri/gece.ts");
const H = 3_600_000, BAS = Date.parse("2026-11-28T21:00:00Z");
const n = (i: number, p50 = 100, ek: Record<string, number | null> = {}) => ({ ts: new Date(BAS + i * H).toISOString(), p10: p50 * 0.8, p50, p90: p50 * 1.2, p25: p50 * 0.9, p75: p50 * 1.1, ...ek });

test("ızgara: eksik saat null ile DOLDURULUR, 0 yazılmaz; sayı korunur", () => {
  const iz = izgaraKur([n(0), n(1), n(3), n(4)]);
  assert.equal(iz.duzenli, true); assert.equal(iz.zamanMs.length, 5); assert.equal(iz.noktalar[2], null); assert.equal(iz.eksikSaat, 1);
  assert.equal(iz.noktalar.filter(Boolean).length, 4);
});
test("ızgara: 15 dk adım, sırasız/kopya damga → ham sıra (veri silinmez)", () => {
  const q = [0, 0.25, 0.5, 0.75].map((h) => ({ ...n(0), ts: new Date(BAS + h * H).toISOString() }));
  assert.equal(izgaraKur(q).adimMs, 15 * 60_000);
  const kopya = [n(0), n(1), n(1), n(2)];
  const iz = izgaraKur(kopya); assert.equal(iz.duzenli, false); assert.equal(iz.noktalar.length, 4);
  assert.equal(izgaraKur([]).noktalar.length, 0);
});
test("gerçekleşen hizalama: adımın yarısından uzak ölçüm alınmaz, boşluk null kalır", () => {
  const z = [0, 1, 2, 3].map((i) => BAS + i * H);
  const g = gercekHizala(z, [{ ts: new Date(BAS).toISOString(), kw: 10 }, { ts: new Date(BAS + 2 * H + 10 * 60_000).toISOString(), kw: 30 }, { ts: new Date(BAS + 7 * H).toISOString(), kw: 99 }], H);
  assert.deepEqual(g, [10, null, 30, null]);
});
test("bant: sıra bozuk / negatif / eksik kantil → o saatte bant yok ve sayılır; tüm-ya-da-hiç DEĞİL", () => {
  const p = [n(0), n(1, 100, { p10: 150 }), n(2, -40), n(3, 100, { p25: null, p75: null })];
  const b = bantHazirla(p, null);
  assert.equal(b.disVar, true); assert.equal(b.icVar, true);            // bir saatte p25 eksik → o saatte iç bant null, seri kalır (tüm-ya-da-hiç değil)
  assert.deepEqual(b.dis[0], { alt: 80, ust: 120 }); assert.deepEqual(b.ic[3], { alt: null, ust: null }); assert.deepEqual(b.dis[3], { alt: 80, ust: 120 });
  assert.deepEqual(b.dis[1], { alt: null, ust: null }); assert.deepEqual(b.dis[2], { alt: null, ust: null });
  assert.equal(b.tutarsiz, 2); assert.equal(b.bantsiz, 0);
  const k = bantHazirla([n(0), n(1, 100, { p10: null, p90: null, p25: null, p75: null }), n(2)], null);   // eski koşu saati
  assert.equal(k.disVar, true); assert.equal(k.bantsiz, 1); assert.equal(k.tutarsiz, 0); assert.deepEqual(k.dis[1], { alt: null, ust: null }); assert.deepEqual(k.dis[2], { alt: 80, ust: 120 });
  assert.equal(bantHazirla([n(0, 100, { p10: null, p90: null })], null).disVar, false);   // hiç kantil yok → bant yok
  assert.equal(bantTutarli(n(0), true), true); assert.equal(bantTutarli(n(0, 100, { p75: 85 }), true), false);
});
test("kırpma: p90 tavana dayalı → kırpık; p50 tavanı aşarsa aşım (kırpık değil)", () => {
  const b = bantHazirla([n(0, 50), n(1, 95, { p90: 100 }), n(2, 110, { p90: 110 })], 100);
  assert.deepEqual(b.kirpik, [false, true, false]); assert.deepEqual(b.asim, [false, false, true]);
  assert.equal(bantSature(100 * (1 - 1e-12), 100), true); assert.equal(bantSature(99, 100), false); assert.equal(bantSature(100, null), false);
});
test("boşluk aralıkları: yalnız ilk–son ölçüm arası; sondaki henüz-yok boşluk şerit değil", () => {
  assert.deepEqual(boslukAraliklari([null, 1, null, null, 4, 5, null, null]), [[2, 3]]);
  assert.deepEqual(boslukAraliklari([null, null]), []);
  assert.deepEqual(ardisik([true, true, false, true]), [[0, 1], [3, 3]]);
});
test("şimdi sınırı ve geçmiş/gelecek ayrımı (sınır örneği iki tarafta)", () => {
  const z = [0, 1, 2, 3].map((i) => BAS + i * H);
  assert.equal(sinirIndeksi(z, BAS + 1.5 * H), 1); assert.equal(sinirIndeksi(z, BAS - H), -1);
  const a = gecmisGelecek([1, 2, 3, 4], 1);
  assert.deepEqual(a.gecmis, [1, 2, null, null]); assert.deepEqual(a.gelecek, [null, 2, 3, 4]);
});
test("günlük zarf: santral tz gün anahtarı, tepe P50/P10/P90, <6 örnekli kuyruk düşer, baş kalır", () => {
  const p = [...Array.from({ length: 30 }, (_, i) => n(i, 50 + i)), n(30, 999)];
  const g = gunlukZarf(p, "Europe/Istanbul");
  assert.equal(g.length, 2); assert.equal(g[0].etiket, "29 Kas"); assert.equal(g[0].tepeP50, 73); assert.equal(g[1].saat, 7);
  assert.equal(g[0].tepeP90, 73 * 1.2);
  assert.equal(gunlukZarf([n(0, 10, { p10: null })], "Europe/Istanbul")[0].tepeP10, null);
});
test("gece aralıkları: yalnız API çiftlerinden, pencereye kırpılır; çift yoksa şerit yok", () => {
  const d = (h: number) => new Date(BAS + h * H).toISOString();
  const g = geceAraliklari([{ dogus: d(8), batis: d(17) }, { dogus: d(32), batis: d(41) }], BAS, BAS + 48 * H);
  assert.deepEqual(g.map((x) => [(x.basMs - BAS) / H, (x.bitMs - BAS) / H]), [[0, 8], [17, 32], [41, 48]]);
  assert.deepEqual(geceAraliklari(undefined, BAS, BAS + H), []); assert.deepEqual(geceAraliklari([], BAS, BAS + H), []);
});
