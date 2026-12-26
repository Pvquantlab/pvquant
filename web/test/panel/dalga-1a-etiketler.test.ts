/** Dalga 1a (26.12.2026) — kapsamlı ürün denetiminin (26.12.2026) yanıltıcı etiket bulguları. Hesap değişmez; yalnız ad, cümle ve bir tablo sütunu.
 *  YH-004 (G5-B03): «Dengesizlik maliyeti · EDT» resmî kalem adını (enerji dengesizlik tutarı) başka bir büyüklüğe veriyordu. Değer programa göre
 *  kayıptır (PTF'ye göre); EDT adı yalnız borç, alacak ve ikisinin farkı için geçer. Aylık tabloda «Net EDT (borç − alacak)» ayrı sütundur. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { NET_EDT_AD, NET_EDT_BILGI, SAPMA_MALIYETI_AD, SAPMA_MALIYETI_BILGI, SAPMA_MALIYETI_KISA, netEdt } from "../../src/lib/uzlastirmaKalem.ts";

const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (yol: string) => readFileSync(kok + yol, "utf8");

test("YH-004: net EDT = EDT borç − EDT alacak; eksik kalemde değer uydurulmaz", () => {
  // Denetimdeki Kasım 2026 satırı (E13): borç 13.142.141, alacak 3.697.432 → 9.444.709; Finansal etki › Dönem sonucu aynı tutarı gösterir (E21, ±1 TL)
  assert.equal(netEdt(13_142_141, 3_697_432), 9_444_709);
  assert.equal(netEdt(100, 250), -150, "alacak büyükse net alacak eksi işaretle");
  assert.equal(netEdt(0, 0), 0);
  for (const [b, a] of [[null, 5], [5, null], [undefined, 5], [5, undefined], [NaN, 5], [5, NaN]] as const) assert.equal(netEdt(b, a), null);
});

test("YH-004: adlar — programa göre kayıp «EDT» adını taşımaz; EDT yalnız borç − alacak için", () => {
  assert.equal(SAPMA_MALIYETI_AD, "Programdan sapmanın maliyeti");
  assert.equal(NET_EDT_AD, "Net EDT (borç − alacak)");
  assert.doesNotMatch(SAPMA_MALIYETI_AD, /EDT/);
  assert.match(SAPMA_MALIYETI_BILGI, /PTF/); assert.match(SAPMA_MALIYETI_BILGI, /Enerji dengesizlik tutarı \(EDT\) değildir/);
  assert.match(SAPMA_MALIYETI_KISA, /EDT\) değildir/); assert.match(NET_EDT_BILGI, /EDT borç − EDT alacak/);
});

test("YH-004: Doğruluk › Uzlaştırma kalemleri — KPI, yükleme iskeleti ve aylık tablo aynı adı kullanır; «Net EDT» sütunu alacağın hemen yanında", () => {
  const s = oku("features/sayfalar/Dogruluk.tsx");
  assert.doesNotMatch(s, /· EDT/, "«· EDT» eki hiçbir etikette kalmadı");
  assert.doesNotMatch(s, /[Dd]engesizlik maliyeti/, "eski ad sayfada kalmadı (KPI, ipucu, alt satır, tablo, iskelet)");
  assert.match(s, /<BilgiliEtiket metin=\{SAPMA_MALIYETI_AD\} bilgi=\{SAPMA_MALIYETI_BILGI\} \/>/, "KPI etiketi ve ipucu sözlükten");
  assert.match(s, /<KpiIskeleti etiket=\{SAPMA_MALIYETI_AD\} alt=\{1\} \/>/, "yükleme iskeleti aynı ad");
  assert.match(s, /<th>EDT borç \(TL\)<\/th><th>EDT alacak \(TL\)<\/th><th title=\{NET_EDT_BILGI\}>\{NET_EDT_AD\} \(TL\)<\/th><th title=\{SAPMA_MALIYETI_KISA\}>\{SAPMA_MALIYETI_AD\} \(TL\)<\/th><th>KÜPST \(TL\)<\/th>/, "başlık sırası");
  assert.match(s, /<td>\{a\.edta_tl != null \? sayiTr\(a\.edta_tl\) : "—"\}<\/td><td>\{tlHucre\(netEdt\(a\.edtb_tl, a\.edta_tl\)\)\}<\/td>/, "hücre aynı satırın borç ve alacağından");
  assert.match(s, /\{ ad: "EDT alacak \(TL\)" \}, \{ ad: `\$\{NET_EDT_AD\} \(TL\)` \}, \{ ad: `\$\{SAPMA_MALIYETI_AD\} \(TL\)` \}/, "iskelet sütunları gerçek tabloyla aynı sırada");
});
