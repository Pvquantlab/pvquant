// §64 (18.12.2026) — Hakkında tabloları: 620 px tabanlı .grafik-kaydir sarmalayıcısı yok; yığın tablolarda her hücre mobil etiketini
// taşır (data-etiket = sütun başlığı), kural matrisi kaydırmalı; CSS kuralları mevcut. Çalışma zamanı kanıtı (1280/375 px) §64'te.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const tsx = readFileSync(fileURLToPath(new URL("../../src/features/sayfalar/Hakkinda.tsx", import.meta.url)), "utf8");
const css = readFileSync(fileURLToPath(new URL("../../src/index.css", import.meta.url)), "utf8");

test("Hakkında tabloları .hakkinda-tablo sarmalayıcısında; grafik-kaydir kalmadı", () => {
  assert.equal((tsx.match(/className="grafik-kaydir"/g) ?? []).length, 0);
  assert.equal((tsx.match(/className="hakkinda-tablo yigin"/g) ?? []).length, 3);
  assert.equal((tsx.match(/className="hakkinda-tablo kaydir"/g) ?? []).length, 1);
  assert.doesNotMatch(tsx, /minWidth: (180|240|320)/);   // mevzuat sabit genişlikleri kalktı (1280'de kart içi kaydırmanın sebebi)
});

test("yığın tablolarda her veri hücresi data-etiket taşır", () => {
  // yığın bloklarının içindeki <td ...> açılışları (kural matrisi bloğu hariç)
  const bloklar = tsx.split('className="hakkinda-tablo kaydir"');
  const yiginMetni = bloklar[0] + bloklar[1].slice(bloklar[1].indexOf('className="hakkinda-tablo yigin"'));
  const tdler = yiginMetni.match(/<td\b[^>]*>/g) ?? [];
  assert.ok(tdler.length >= 13, `beklenen ≥13 td, bulunan ${tdler.length}`);
  const etiketsiz = tdler.filter((t) => !/data-etiket="[^"]+"/.test(t));
  assert.deepEqual(etiketsiz, []);
});

test("CSS: sığan tablo, mobil yığın ve kural matrisi kaydırma kuralları", () => {
  assert.match(css, /\.hakkinda-tablo > table\.veri \{ width: 100%; min-width: 0;/);
  assert.match(css, /@media \(max-width: 700px\) \{\s*\n\s*\.hakkinda-tablo\.yigin > table\.veri[\s\S]*?display: block/);
  assert.match(css, /td\[data-etiket\]::before \{ content: attr\(data-etiket\)/);
  assert.match(css, /\.hakkinda-tablo\.kaydir \{ overflow-x: auto; \}/);
});
