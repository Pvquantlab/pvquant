/** K3 (18.12.2026, §70 F3b/F3c) — referans karşılaştırması: adlar ve iki ölçü (yüzde puanı ↔ göreli). 10 kenar durumu. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);   // referansKiyas.ts uzantısız «./bicim» içe aktarır
const { REFERANS_AD, referansAdi, referansKiyasi } = await import("../../src/lib/referansKiyas.ts");

test("1 model daha iyi (kayıt: 31,1 → 29,8): +1,3 yüzde puanı, göreli iyileşme %4,2 — eski ekran «+4,3 puan» yazıyordu", () => {
  const k = referansKiyasi(31.1, 29.8, 4.3);
  assert.equal(k.hukum, "goreli_iyilesme"); assert.ok(Math.abs((k.puan as number) - 1.3) < 1e-9); assert.equal(k.puanMetin, "+1,3 yüzde puanı");
  assert.equal(k.goreliMetin, "göreli iyileşme %4,3"); assert.equal(k.hukumMetin, "PVQuant daha iyi");   // API değeri (yuvarlanmamış kaynaktan) öncelikli
  assert.equal(referansKiyasi(31.1, 29.8).goreliMetin, "göreli iyileşme %4,2");                           // API yoksa türetilir: 1,3/31,1 = %4,18
});
test("2 model daha kötü (kayıt 90g: 24,1 → 25,8): −1,7 yüzde puanı, göreli kötüleşme %7,1; iyileşme ima edilmez", () => {
  const k = referansKiyasi(24.1, 25.8, -7.0);
  assert.equal(k.hukum, "goreli_kotulesme"); assert.equal(k.puanMetin, "\u22121,7 yüzde puanı"); assert.equal(k.goreliMetin, "göreli kötüleşme %7,0"); assert.equal(k.hukumMetin, "referans daha iyi");
  assert.doesNotMatch(k.goreliMetin + " " + k.puanMetin + " " + k.hukumMetin, /PVQuant daha iyi|göreli iyileşme|\+/);
});
test("3 aynı performans: değişim yok, «+0,0» yazılmaz", () => {
  const k = referansKiyasi(20.0, 20.0, 0);
  assert.equal(k.hukum, "degisim_yok"); assert.equal(k.puanMetin, "0,0 yüzde puanı"); assert.equal(k.goreliMetin, "değişim yok"); assert.equal(k.goreliPct, 0);
});
test("4 referans hatası sıfır: göreli oran hesaplanamaz (bölme yok), puan yine verilir; Infinity/NaN yok", () => {
  const k = referansKiyasi(0, 3.2);
  assert.equal(k.hukum, "goreli_kotulesme"); assert.equal(k.goreliPct, null); assert.equal(k.puanMetin, "\u22123,2 yüzde puanı"); assert.match(k.goreliMetin, /hesaplanamadı/);
  assert.doesNotMatch(JSON.stringify(k), /Infinity|NaN/);
  assert.equal(referansKiyasi(0, 0).hukum, "degisim_yok");
});
test("5 model hatası sıfır: göreli iyileşme %100, puan = referans", () => {
  const k = referansKiyasi(12.5, 0);
  assert.equal(k.goreliMetin, "göreli iyileşme %100,0"); assert.equal(k.puanMetin, "+12,5 yüzde puanı");
});
test("6 eksik/geçersiz değerler: null, undefined, NaN, Infinity, negatif → hesaplanamadı, «—»", () => {
  for (const [r, m] of [[null, 10], [10, undefined], [NaN, 10], [10, Infinity], [-1, 10], ["12", 10]] as const) {
    const k = referansKiyasi(r as unknown, m as unknown); assert.equal(k.hukum, "hesaplanamadi", `${r},${m}`); assert.equal(k.puanMetin, "—"); assert.equal(k.goreliMetin, "hesaplanamadı");
  }
  const k = referansKiyasi(10, 8, NaN); assert.equal(k.goreliMetin, "göreli iyileşme %20,0");   // API değeri bozuksa türetilir
});
test("7 bilinmeyen referans anahtarı: yanıltıcı yedek ad yok, teknik anahtar görünür", () => {
  assert.equal(referansAdi("yeni_ref"), "Tanımsız referans (yeni_ref)");
  assert.notEqual(referansAdi("yeni_ref"), REFERANS_AD.persistans);
});
test("8 çoklu referans türleri: backend anahtarlarının hepsi ayrı ve anlaşılır adlı", () => {
  const anahtarlar = ["fizik", "ham_fizik", "persistans", "cliper"];
  const adlar = anahtarlar.map(referansAdi);
  assert.equal(new Set(adlar).size, 4);
  assert.match(referansAdi("ham_fizik"), /Kalibrasyonsuz/); assert.match(referansAdi("fizik"), /öğrenilmiş düzeltme/); assert.match(referansAdi("persistans"), /Son ölçümlere/); assert.match(referansAdi("cliper"), /Sektör/);
});
test("9 sıfıra yakın yuvarlama: |fark| < 0,05 değişim yok; 0,05 ve üstü işaretli yazılır", () => {
  assert.equal(referansKiyasi(20.04, 20.0).hukum, "degisim_yok");
  assert.equal(referansKiyasi(20.06, 20.0).puanMetin, "+0,1 yüzde puanı");
  assert.equal(referansKiyasi(20.0, 20.06).puanMetin, "\u22120,1 yüzde puanı");
});
test("10 farklı pencere/örneklem (30g ↔ 90g kayıt değerleri): aynı formül, farklı girdiler; göreli ↔ puan karışmaz", () => {
  const otuz = referansKiyasi(53.4, 29.1, 45.4), doksan = referansKiyasi(39.1, 24.8, 36.4);
  assert.equal(otuz.puanMetin, "+24,3 yüzde puanı"); assert.equal(otuz.goreliMetin, "göreli iyileşme %45,4");
  assert.equal(doksan.puanMetin, "+14,3 yüzde puanı"); assert.equal(doksan.goreliMetin, "göreli iyileşme %36,4");
  assert.ok(Math.abs((otuz.goreliPct as number) - (otuz.puan as number) / 53.4 * 100) < 0.2);   // API değeri türetilenle tutarlı
});
