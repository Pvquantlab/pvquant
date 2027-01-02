/** Denetim kaydı (Kuruluş › Denetim izi) — Solargis teknik tablosu (26.12.2026): dört sütun ve sabit başlık, işlem adı müşteri dilinde,
 *  ayrıntı çip duvarı yerine tek özet satırı + çok alanlı kayıtta Ek I anahtar–değer listesi. Veri kaybı yok: her alan ya özette ya listede.
 *  Saf özetleyici Node'da sınanır; ekran kaynağı pinlenir. 26.12.2026: platform Denetim izi de aynı özetleyiciye ve aynı tablo diline geçti;
 *  eski çip bileşeni (lib/AyrintiCipleri) kaldırıldı. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const { denetimOzet, alanAdi, degerMetni, duzlestir } = await import("../../src/lib/denetimOzet.ts");
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");

test("özetleyici: öncelikli alanlar özete, kalanlar listeye; hiçbir alan kaybolmaz; iç nesneler düzleşir; değer kısaltılmaz", () => {
  const a = { esik_pr_esik: 0.7, esik_veri_gecikmesi_saat: 6, kod: "modul_kapali", yol: "/v1/plants/a1/alarm-kurallari", aktif: true, eski: { segment: null }, yeni: { segment: "yenilenebilir" } };
  const o = denetimOzet(a);
  assert.equal(o.toplam, 7); assert.equal(o.ozet.length + o.kalan.length, 7, "alan kaybı yok");
  assert.deepEqual(o.ozet.map((c) => c[0]), ["kod", "yol", "esik_pr_esik"], "öncelik: kod, yol; sonra kaynak sırası");
  assert.deepEqual(Object.fromEntries(o.ozet), { kod: "modul_kapali", yol: "/v1/plants/a1/alarm-kurallari", esik_pr_esik: "0,7" }, "ondalık Türkçe, kısaltma yok");
  assert.deepEqual(o.kalan.map((c) => c[0]), ["esik_veri_gecikmesi_saat", "aktif", "eski.segment", "yeni.segment"]);
  assert.deepEqual(o.kalan.find((c) => c[0] === "aktif"), ["aktif", "evet"]); assert.deepEqual(o.kalan.find((c) => c[0] === "eski.segment"), ["eski.segment", "—"]);
  // kısa kayıt: her şey özette, liste boş
  const k = denetimOzet({ donem: "2026-10", surum: "nihai", kalem: 10 }); assert.equal(k.kalan.length, 0); assert.deepEqual(k.ozet, [["donem", "2026-10"], ["surum", "nihai"], ["kalem", "10"]]);
  assert.deepEqual(denetimOzet({}), { ozet: [], kalan: [], toplam: 0 }); assert.deepEqual(denetimOzet(null), { ozet: [], kalan: [], toplam: 0 });
  // uzun değer kısaltılmaz (eski çip 48 karakterde kesiyordu)
  const uzun = "x".repeat(300); assert.equal(denetimOzet({ yol: uzun }).ozet[0][1], uzun);
  assert.equal(degerMetni(["a", "b"]), "a, b"); assert.equal(degerMetni(12345), "12.345"); assert.equal(degerMetni(false), "hayır"); assert.equal(degerMetni(""), "—");
  assert.deepEqual(duzlestir({ a: { b: { c: 1 } }, d: [1, 2] }), [["a.b.c", 1], ["d", [1, 2]]]);
  assert.equal(alanAdi("donem"), "Dönem"); assert.equal(alanAdi("esik_pr_esik"), "esik pr esik"); assert.equal(alanAdi("eski.segment"), "eski segment");
});

test("Kuruluş › Denetim izi ekranı: dört sütun, sabit başlık kabı, işlem adı + ikincil kod, özet + açılır liste; platform Denetim izi aynı dili konuşur", () => {
  const k = oku("../../src/features/sayfalar/Kurulus.tsx");
  assert.match(k, /<div className="grafik-kaydir tablo-sabit dk-tablo"><table className="veri">/, "sabit başlık kabı");
  assert.match(k, /<th scope="col" style=\{\{ textAlign: "left" \}\}>Zaman<\/th><th scope="col" style=\{\{ textAlign: "left" \}\}>İşlem<\/th><th scope="col" style=\{\{ textAlign: "left" \}\}>Kullanıcı<\/th><th scope="col" style=\{\{ textAlign: "left" \}\}>Ayrıntı<\/th>/);
  assert.match(k, /<span className="dk-islem">\{ad\}<\/span>/); assert.match(k, /<span className="dk-kod">\{k\.kapsam === "musteri" \? "ekibiniz" : "platform"\}/);
  assert.match(k, /denetimOzet\(k\.ayrinti\)/); assert.match(k, /<details className="dk-ayrinti"><summary>Ayrıntı \(\{sayiTr\(toplam\)\} alan\)<\/summary>/);
  assert.match(k, /<dl className="dk-liste">/); assert.doesNotMatch(k.replace(/\/\/.*$/gm, ""), /AyrintiCipleri/, "müşteri denetim izinde çip duvarı yok");
  assert.match(k, /Daha eski<\/button>/, "sayfalama korunur");
  assert.match(k, /function KurulusDenetim\(\)/, "bileşen adı korunur (yonetim.test pini)");
  // 26.12.2026: platform Denetim izi aynı özetleyiciyi ve aynı işaretlemeyi kullanır (çip duvarı kalmadı; bileşen dosyası silindi)
  const p = oku("../../src/features/yonetim/sayfalar.tsx");
  assert.match(p, /denetimOzet\(k\.ayrinti\)/); assert.match(p, /<details className="dk-ayrinti"><summary>Ayrıntı \(\{sayiTr\(toplam\)\} alan\)<\/summary>/); assert.match(p, /<dl className="dk-liste">/);
  assert.doesNotMatch(p, /AyrintiCipleri|plat-ayrinti/, "platform denetim izinde çip duvarı yok");
  assert.throws(() => oku("../../src/lib/AyrintiCipleri.tsx"), "kullanılmayan çip bileşeni kaldırıldı");
  // stil: rapor katmanında, kapsamlı
  const r = oku("../../src/shell/rapor.css");
  for (const s of [".tablo-sabit {", ".tablo-sabit table.veri thead th { position: sticky; top: 0;", ".dk-ozet {", ".dk-ayrinti summary {", ".dk-liste {", "table.veri th {"]) assert.ok(r.includes(s), s);
  assert.match(r, /table\.veri th \{[^}]*background: var\(--tablo-bas\);[^}]*border-top: 1px solid var\(--kenar-guclu\); border-bottom: 1px solid var\(--kenar-guclu\);/, "Solargis tablo başlığı");
  // uzun tablolar sabit başlıkla: olay kaydı, mutabakat kalemleri, portföy tabloları
  for (const [d, n] of [["../../src/features/sayfalar/Olaylar.tsx", 1], ["../../src/features/sayfalar/Mutabakat.tsx", 1], ["../../src/features/sayfalar/portfoy/GenelBakis.tsx", 1], ["../../src/features/sayfalar/portfoy/RiskProgram.tsx", 1], ["../../src/features/sayfalar/portfoy/NetlesmeMaliyet.tsx", 1]] as const)
    assert.ok((oku(d).match(/tablo-sabit/g) ?? []).length >= n, `${d}: sabit başlık`);
});
