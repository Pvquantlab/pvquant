/** 26.10 — iki panel eşzamanlama bekçisi: ortak sözlük, ortak biçimleyici, damga olay kanalı ve sayfa abonelikleri, önbellek eskitme.
 *  Kaynak pinleri: davranış değil, «aynı kavram aynı yerden» kuralı korunur. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const oku = (p: string) => readFileSync(new URL(`../../src/${p}`, import.meta.url), "utf8");

test("sözlük: iş durumu, tazelik, son veri/son tahmin ve sorun adları tek yerden", () => {
  const s = oku("lib/sozluk.ts");
  assert.match(s, /isDurumu: \{ tamam: "tamam", basarisiz: "başarısız", atlandi: "atlandı \(veri yazılmadı\)" \}/);   // G1 (Ü-1): atlanan iş sözlükte
  assert.match(s, /tazelik: \{ guncel: "güncel", eski: "eski" \}/);
  assert.match(s, /sonVeri: "son veri", sonTahmin: "son tahmin"/);
  assert.match(s, /kiraci_askida: "müşteri askıda"/);
  const degerler = (s.match(/"[^"]*"/g) ?? []).join(" ");   // yalnız dizge değerleri; yorumlar serbest
  assert.doesNotMatch(degerler, /kiracı|"bayat"|"taze"|düştü/);
});

test("platform Sistem ve müşteri gece işleri kartı aynı sözcükleri sözlükten alır", () => {
  const sistem = oku("features/yonetim/Sistem.tsx"), dig = oku("features/sayfalar/Digerleri.tsx"), kabuk = oku("shell/Kabuk.tsx");
  assert.match(sistem, /import \{ SOZLUK, isDurumu, tazelik, sorunAdi(?:, segmentKisa)? \} from "\.\.\/\.\.\/lib\/sozluk"/);
  // G1 (Ü-1): iş durumu ortak sözlükten (tamam + durum)
  assert.match(sistem, /\{isDurumu\(x\.tamam, x\.durum\)\}/); assert.match(sistem, /\{tazelik\(bayat\)\}/); assert.match(sistem, /\{sorunAdi\(s\)\}/);
  // eski sözcükler hiçbir dizge/şablon değerinde yok (kelime sınırıyla; kod kimlikleri .bayat/.taze ve yorumlar serbest)
  const metinler = (d: string) => (d.match(/"[^"\n]*"|`[^`]*`/g) ?? []).join(" ").replace(/\$\{[^}]*\}/g, "");   // ${…} kod ifadeleri dışarıda
  for (const [ad, d] of [["Sistem", sistem], ["sayfalar", oku("features/yonetim/sayfalar.tsx")], ["Kullanim", oku("features/yonetim/Kullanim.tsx")], ["Planlar", oku("features/yonetim/Planlar.tsx")]] as const)
    assert.doesNotMatch(metinler(d), /\b(taze|bayat|düştü)\b|Gece turu|Son koşu|Son SCADA|Piyasa fiyatı\b|kiracı/, ad);
  assert.match(sistem, /<th>Son veri<span className="birim">SCADA<\/span><\/th><th>Son tahmin<\/th>/);
  assert.doesNotMatch(dig, /isDurumu\(/); assert.doesNotMatch(dig, /"düştü"/);   // Dalga 2-A (YH-025): müşteri panelinde iş satırı yok (tek durum satırı); iş durumu sözlüğü platform Sistem'de
  assert.match(kabuk, /\{SOZLUK\.sonVeri\}/); assert.match(kabuk, /\$\{SOZLUK\.sonTahmin\}/); assert.match(kabuk, /\$\{SOZLUK\.sonKontrol\}/);
});

test("zaman biçimleyici tek: yasTr/zamanTr lib/bicim'de, platform istemcisi yeniden dışa aktarır", () => {
  const bicim = oku("lib/bicim.ts"), yonetim = oku("api/yonetim.ts");
  assert.match(bicim, /export function yasTr\(/); assert.match(bicim, /export function zamanTr\(/);
  assert.match(yonetim, /export \{ yasTr, zamanTr \} from "\.\.\/lib\/bicim"/);
  assert.doesNotMatch(yonetim, /export function yasTr\(|export function zamanTr\(/);
});

test("damga değişince önbellek eskir, olay yayılır ve veri sayfaları yeniden çeker", () => {
  const ud = oku("shell/useDamga.ts"), cl = oku("api/client.ts"), olay = oku("shell/damgaOlay.ts");
  assert.match(cl, /export function bellekEskit\(\): void \{\n  for \(const \[k, v\] of bellekte\) bellekte\.set\(k, \{ veri: v\.veri, zaman: 0 \}\);/);
  assert.match(ud, /if \(!ilk\) \{ bellekEskit\(\); damgaYay\(\); setSurum/);
  assert.match(olay, /export function useDamgaSurumu\(\): number/);
  for (const [dosya, adet] of [["features/santralim/Santralim.tsx", 14], ["features/sayfalar/Tahminler.tsx", 1], ["features/sayfalar/Dogruluk.tsx", 1],
                               ["features/sayfalar/Aylik.tsx", 1], ["features/sayfalar/Digerleri.tsx", 3]] as const) {
    const s = oku(dosya);
    assert.match(s, /useDamgaSurumu/, dosya);
    const n = (s.match(/\[plantId, ds(, (altGorunur|ayarGorunur|santralGorunur))?\]|\[ds\]/g) ?? []).length;   // 17.11: Santralim'de bölge efektleri görünürlük kapısıyla (ds yine bağımlılıkta)
    assert.ok(n >= adet, `${dosya}: damgaya bağlı efekt ${n} < ${adet}`);
  }
});

test("dosyalı yazma GET belleğini düşürür: yükleme sonrası sayfa kendi sonucunu taze görür", () => {
  // v2.565 inceleme: gonder her yazmada belleği boşaltıyordu, dosya gönderen uçlar boşaltmıyordu; yükleme sonrası
  // sayfanın kendi yenilemesi 60 sn bellekten dönüyordu (birim kıyası kartı eski kanıtı göstermeye devam etti).
  const cl = oku("api/client.ts");
  const dg = cl.slice(cl.indexOf("async function dosyaGonder<T>"), cl.indexOf("/** /summary yaniti"));
  assert.match(dg, /if \(!yol\.endsWith\("\/preview"\)\) bellekBosalt\(\);\n  return \(await y\.json\(\)\) as T;/);   // G2 O-3 (21.11): bellekBosalt = GET belleği + olumsuz bellek
  const parcalar = cl.split('const fd = new FormData(); fd.append("dosya", dosya);').slice(1);
  assert.ok(parcalar.length >= 7, `elle kurulan dosya ucu ${parcalar.length} < 7`);
  for (const p of parcalar) {
    const govde = p.slice(0, p.search(/\n {4}return (\(await )?y\.json\(\)/) + 1);
    assert.match(govde, /method: "POST", body: fd/);
    assert.match(govde, /\n {4}bellekBosalt\(\);/, govde.slice(0, 120));
  }
});
