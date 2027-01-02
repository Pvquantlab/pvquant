/** Dalga 1a-B (YH-002, kapsamlı ürün denetimi G7-B29 / G7-B30) — Finansal etki SVG grafikleri kabın gerçek piksel genişliğinde çizilir.
 *  Sorun: sabit çizim genişliği (600 / 720 birim) kap genişliğine yayılıyordu; yazı 1280 px'te 7–11 px'e düşüyor, 2560 px'te 38 px'e çıkıyordu;
 *  «temkinli …» etiketi sol kenardan kırpılıyor, seçenek değerleri aralık çizgisinin üstüne düşüyordu.
 *  Kural: çizim genişliği = ölçülen kap genişliği (1 birim = 1 px), dört özet grafiği en çok 720 px, saatlik grafik tam genişlik. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { FEM_GRAFIK_ENB, FEM_GRAFIK_ENK, aralikEtiketleri, cizimGenisligi, etiketKutusu, kenaraYasla, metinGenisligi, secenekDuzeni } from "../../src/features/sayfalar/finans/grafik/yerlesim.ts";

const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (yol: string) => readFileSync(kok + yol, "utf8");
const GENISLIKLER = [280, 320, 347, 507, 720, 915, 987, 1738];   // ölçülen kap genişlikleri (375 / 1280 / 1920 / 2560 px ekranlar) ve sınırlar

test("çizim genişliği: kap genişliğine eşit, alt ve üst sınırla; ölçüm yoksa alt sınır", () => {
  assert.equal(FEM_GRAFIK_ENB, 720); assert.equal(FEM_GRAFIK_ENK, 280);
  assert.equal(cizimGenisligi(507, FEM_GRAFIK_ENB), 507, "1280 px ekrandaki hücre: olduğu gibi");
  assert.equal(cizimGenisligi(987, FEM_GRAFIK_ENB), 720, "2560 px ekranda özet grafiği 720 px'te durur");
  assert.equal(cizimGenisligi(1738), 1738, "üst sınır verilmezse kabın tamamı (saatlik grafik)");
  assert.equal(cizimGenisligi(506.6, FEM_GRAFIK_ENB), 507, "tam piksele yuvarlanır");
  assert.equal(cizimGenisligi(180, FEM_GRAFIK_ENB), 280, "çok dar kapta çizim 280 px'te kalır (CSS küçültür)");
  for (const bozuk of [0, -5, NaN, Infinity]) assert.equal(cizimGenisligi(bozuk, FEM_GRAFIK_ENB), 280, String(bozuk));
});

test("metin genişliği tahmini temkinlidir: harf başına en az 0,6 em", () => {
  assert.equal(metinGenisligi(""), 0);
  assert.ok(metinGenisligi("temkinli −129.689") >= 17 * 12.5 * 0.6);
  assert.ok(metinGenisligi("−396.427", 13) > metinGenisligi("−396.427", 12.5));
});

test("uç etiketi çizim alanının dışına taşmaz: ortalanır, sığmazsa kenara yaslanır", () => {
  const g = metinGenisligi("temkinli −129.689");
  for (const W of GENISLIKLER) for (let x = 0; x <= W; x += W / 16) {
    const y = kenaraYasla(x, g, 0, W); const [bas, bit] = etiketKutusu(y, g);
    assert.ok(bas >= 0 && bit <= W, `W=${W} x=${x}: [${bas}, ${bit}]`);
  }
  assert.deepEqual(kenaraYasla(12, g, 0, 600), { x: 0, capa: "start" }, "denetimdeki durum: değer sol kenarda, etiket sola yaslanır");
  assert.deepEqual(kenaraYasla(590, g, 0, 600), { x: 600, capa: "end" });
  assert.deepEqual(kenaraYasla(300, g, 0, 600), { x: 300, capa: "middle" });
});

test("aralık çizgisinin iki uç etiketi: ikisi de alanın içinde; üst üste binecekse ikincisi alt satıra iner", () => {
  const a = metinGenisligi("temkinli −129.689"), b = metinGenisligi("iyimser −24.708");
  for (const W of GENISLIKLER) for (const [xa, xb] of [[12, W - 12], [12, 40], [W / 2 - 10, W / 2 + 10], [W - 40, W - 12], [W / 3, W / 3]]) {
    const d = aralikEtiketleri({ x: xa, genislik: a }, { x: xb, genislik: b }, 0, W);
    const [a0, a1] = etiketKutusu(d.a, a), [b0, b1] = etiketKutusu(d.b, b);
    assert.ok(a0 >= 0 && a1 <= W && b0 >= 0 && b1 <= W, `W=${W} (${xa}, ${xb}): kutular alanın içinde`);
    const ustUste = a0 < b1 && b0 < a1;
    if (d.a.satir === d.b.satir) assert.equal(ustUste, false, `W=${W} (${xa}, ${xb}): aynı satırda üst üste binmez`);
    assert.equal(d.satirSayisi, d.b.satir + 1);
  }
  assert.equal(aralikEtiketleri({ x: 12, genislik: a }, { x: 495, genislik: b }, 0, 507).satirSayisi, 1, "uçlar ayrıkken tek satır");
  assert.equal(aralikEtiketleri({ x: 250, genislik: a }, { x: 260, genislik: b }, 0, 507).satirSayisi, 2, "uçlar yakınken iki satır");
});

test("program seçenekleri düzeni: değerler ayrı sütunda (aralık çizgisiyle kesişemez); dar kapta etiket satırın üstüne çıkar", () => {
  const etiket = ["Ortanca (P50) programı", "En düşük maliyetli kantil (P45)", "Bildirilen program (24 saat)"], deger = ["−396.427", "−390.376", "−401.112"];
  for (const W of GENISLIKLER) {
    const d = secenekDuzeni(W, etiket, deger);
    assert.ok(d.gen >= 120, `W=${W}: çizim alanı ${d.gen} px`);
    assert.equal(d.sol + d.gen + d.sag, W, `W=${W}: sütunlar genişliği tam doldurur`);
    if (!d.dar) {
      assert.ok(d.sag >= Math.max(...deger.map((v) => metinGenisligi(v, 13))), `W=${W}: değer sütunu en uzun değeri alır`);
      assert.ok(d.sol >= Math.max(...etiket.map((e) => metinGenisligi(e))), `W=${W}: etiket sütunu en uzun etiketi alır`);
    }
  }
  assert.equal(secenekDuzeni(720, etiket, deger).dar, false);
  assert.equal(secenekDuzeni(320, etiket, deger).dar, true, "telefon genişliğinde etiket satırın üstünde");
  assert.ok(secenekDuzeni(320, etiket, deger).satir > secenekDuzeni(720, etiket, deger).satir, "dar düzende satır daha yüksek");
});

test("beş SVG grafiği kap genişliğinden kurulur; sabit çizim genişliği ve yayılan SVG yok", () => {
  const G = "features/sayfalar/finans/grafik/";
  for (const [ad, ustSinir] of [["AralikCizgisi", true], ["KopruCubugu", true], ["UretimKiyas", true], ["ProgramSecenekleri", true], ["SaatlikRisk", false]] as const) {
    const s = oku(`${G}${ad}.tsx`);
    assert.match(s, /import \{ useKapGenisligi \} from "\.\.\/\.\.\/portfoy\/grafik\/ortak";/, `${ad}: Portföy grafikleriyle aynı kanca`);
    assert.match(s, ustSinir ? /const W = cizimGenisligi\(useKapGenisligi\(kap, \d+\), FEM_GRAFIK_ENB\)/ : /const W = cizimGenisligi\(useKapGenisligi\(kap, \d+\)\)/, `${ad}: çizim genişliği ölçülen kaptan${ustSinir ? ", en çok 720 px" : ", tam genişlik"}`);
    assert.match(s, /<figure ref=\{kap\} /, `${ad}: ölçülen öğe figürün kendisi (boş durumda da yerinde)`);
    assert.match(s, /<svg width=\{W\} height=\{H\} viewBox=\{`0 0 \$\{W\} \$\{H\}`\}/, `${ad}: 1 birim = 1 px`);
    assert.doesNotMatch(s, /\bW = (600|720)\b/, `${ad}: sabit çizim genişliği kalmadı`);
    assert.doesNotMatch(s, /\brx=/, `${ad}: köşesiz çubuk (rapor dili: düz köşe)`);
  }
  assert.doesNotMatch(oku(`${G}NedenCubuklari.tsx`), /useKapGenisligi|<svg/, "neden çubukları HTML'dir; bu işte dokunulmadı");
  const css = oku("index.css");
  assert.match(css, /\.fem-svg \{ display: block; max-width: 100%; height: auto; font-family: var\(--font\); \}/, "SVG kendi genişliğinde; yalnız dar kapta küçülür");
  assert.doesNotMatch(css, /\.fem-svg \{[^}]*(?<!max-)width: 100%/, "SVG kabına yayılmaz (yazıyı ölçekleyen kural)");
  assert.match(css, /\.fem-svg-etiket \{ font-size: 12\.5px;/); assert.match(css, /\.fem-svg-deger \{ font-size: 13px;/);
});

test("aralık çizgisi ve program seçenekleri yerleşimi saf işlevlerden alır", () => {
  const a = oku("features/sayfalar/finans/grafik/AralikCizgisi.tsx");
  assert.match(a, /aralikEtiketleri\(/); assert.doesNotMatch(a, /textAnchor="middle" className="fem-svg-etiket">temkinli/, "uç etiketi koşulsuz ortalanmaz");
  const p = oku("features/sayfalar/finans/grafik/ProgramSecenekleri.tsx");
  assert.match(p, /secenekDuzeni\(/);
  assert.doesNotMatch(p, /x\(s\.beklenen_tl!\) \+ 9/, "değer yazısı noktanın yanına (çizginin üstüne) yazılmaz");
  assert.match(p, /<text x=\{W - 4\} y=\{[^}]+\} textAnchor="end" className="fem-svg-deger">\{tlTam\(s\.beklenen_tl\)\}<\/text>/, "değer sağdaki sütunda, sağa hizalı");
});
