/** grafik-p0 (29.11.2026): zaman ve birim ölçeği — UTC→santral tz, aralık başı, TR biçim, sabit birim, eksen merdiveni. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("../panel/ts-cozucu.mjs", import.meta.url);
const z = await import("../../src/grafik/olcek/zaman.ts");
const b = await import("../../src/grafik/olcek/birim.ts");
const TZ = "Europe/Istanbul";

test("UTC damga santral saatine çevrilir; gün sınırı 21:00Z = 00:00 TSİ", () => {
  const ms = Date.parse("2026-11-28T21:00:00Z");
  assert.equal(z.tzSaat(ms, TZ), 0);
  assert.equal(z.gunAnahtari(ms, TZ), "2026-11-29");
  assert.equal(z.eksenEtiketi(ms, TZ), "29 Kas");
  assert.equal(z.eksenEtiketi(ms + 3 * z.SAAT_MS, TZ), "03:00");
  assert.equal(z.gunAnahtari(Date.parse("2026-11-28T20:59:00Z"), TZ), "2026-11-28");   // 23:59 TSİ hâlâ 28'i
});
test("tooltip başlığı aralık BAŞI + adım: «29 Kas 14:00–15:00»", () => {
  const ms = Date.parse("2026-11-29T11:00:00Z");
  assert.equal(z.aralikBasligi(ms, z.SAAT_MS, TZ), "29 Kas 14:00–15:00");
  assert.equal(z.aralikBasligi(ms, 15 * 60_000, TZ), "29 Kas 14:00–14:15");
  assert.equal(z.tamZamanYaz(Date.parse("2026-11-28T17:00:00Z"), TZ), "28 Kas 20:00");
});
test("başka saat dilimi: UTC-5'te damga o dilimde okunur (Europe/Istanbul sabit kodlanmaz)", () => {
  const ms = Date.parse("2026-11-29T05:00:00Z");
  assert.equal(z.tzSaat(ms, "America/New_York"), 0);
  assert.equal(z.gunAnahtari(ms, "America/New_York"), "2026-11-29");
});
test("gün sınırı indeksleri ve etiket seyreltme", () => {
  const bas = Date.parse("2026-11-28T21:00:00Z");
  const zamanlar = Array.from({ length: 48 }, (_, i) => bas + i * z.SAAT_MS);
  assert.deepEqual(z.gunSiniriIndeksleri(zamanlar, TZ), [0, 24]);
  assert.equal(z.etiketGoster(zamanlar[6], TZ, 48, false), true);     // 06:00 geniş
  assert.equal(z.etiketGoster(zamanlar[6], TZ, 48, true), false);     // dar: 12'de bir
  assert.equal(z.etiketGoster(zamanlar[12], TZ, 48, true), true);
  assert.equal(z.etiketGoster(zamanlar[6], TZ, 168, false), false);   // >100 örnek: yalnız gün başı
  assert.equal(z.etiketGoster(zamanlar[6], TZ, 97, false), true);     // 72 sa (97 örnek) saat etiketli
});
test("birim santral ölçeğine göre SABİT: 15 MW → MW, 1 MW → kW, 2,4 kW → ondalıklı kW", () => {
  assert.equal(b.gucBirimi(12_000).ad, "MW");
  assert.equal(b.gucBirimi(1_000).ad, "kW");
  assert.equal(b.gucBirimi(2.4).degerHane, 2);
  const mw = b.gucBirimi(12_000);
  assert.equal(b.gucYaz(12_000, mw), "12,00 MW");
  assert.equal(b.gucYaz(8_543, mw, false), "8,54");
  assert.equal(b.gucYaz(null, mw), "—");                      // tire yanına birim basılmaz
  assert.equal(b.gucYaz(1234.4, b.gucBirimi(1_000)), "1.234 kW");
  assert.equal(b.gucYaz(-40, b.gucBirimi(1_000)), "−40 kW");  // tipografik eksi
});
test("enerji ve yüzde biçimi (enerjiTr/yuzdeTr kuralı)", () => {
  assert.equal(b.enerjiYaz(101_478), "101,5 MWh");
  assert.equal(b.enerjiYaz(9_999), "9.999 kWh");
  assert.equal(b.yuzdeYaz(-8.44), "−%8,4");
  assert.equal(b.yuzdeYaz(2.1), "+%2,1");
  assert.equal(b.yuzdeYaz(0), "%0,0");
  assert.equal(b.yuzdeYaz(null), "—");
});
test("eksen merdiveni 1/2/5 × 10ⁿ, 4–6 çizgi; küçük santralda ondalık korunur", () => {
  assert.deepEqual(b.eksenMerdiveni(12), { tavan: 15, aralik: 5 });     // 12 MW → 15 MW (eski 1/2/5 merdiveni 20 veriyordu)
  assert.deepEqual(b.eksenMerdiveni(1.9), { tavan: 2, aralik: 0.5 });
  assert.deepEqual(b.eksenMerdiveni(0.0024 * 1000), { tavan: 3, aralik: 0.5 });
  assert.deepEqual(b.eksenMerdiveni(260_000), { tavan: 300_000, aralik: 50_000 });
  assert.deepEqual(b.eksenMerdiveni(0.95), { tavan: 1, aralik: 0.2 });
  assert.equal(b.eksenDegeriYaz(0.5, b.gucBirimi(1.9), 0.5), "0,5");
  assert.equal(b.eksenDegeriYaz(15, b.gucBirimi(12_000), 5), "15");
});
