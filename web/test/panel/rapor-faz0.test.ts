// Rapor Faz 0 (29.12.2026): iki bozuk PDF kartının kaldırılması (karar R1), izleyiciye TL kapısı (karar R4) ve dönem raporu önizlemesinin
// doğruluk yamaları. Sunucu kuralları tests/test_rapor_faz0.py'de.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");

test("Rapor Faz 0 (R1): Raporlar ekranında iki PDF kartı yok; Excel, JSON, dönem raporu ve gönderim duruyor", () => {
  const d = oku("../../src/features/sayfalar/Digerleri.tsx"), c = oku("../../src/api/client.ts");
  const sayfa = d.slice(d.indexOf('<Sayfa baslik="Raporlar"'), d.indexOf("function VerinizSizindirKarti"));
  assert.ok(sayfa.length > 500, "Raporlar sayfası bulundu");
  assert.doesNotMatch(sayfa, /<Kart baslik="16 sayfalık müşteri raporu">/);
  assert.doesNotMatch(d, /hazirla\("pdf16"\)|hazirla\("pdf"\)|\["PDF", "pdf",/, "PDF hazırlama çağrısı kalmadı");
  assert.match(d, /const kartlar: \[string, "xlsx" \| "json", string\]\[\] = \[\s*\/\/[^\n]*\n\s*\["Excel", "xlsx",/);
  assert.match(sayfa, /<DonemRaporuKarti plantId=\{plantId\} \/>/); assert.match(sayfa, /<GonderimKarti plantId=\{plantId\} \/>/);
  assert.match(sayfa, /<div className="ızgara satir-2"/, "iki kart: iki sütun (boş üçüncü sütun kalmaz)");
  // istemci kapalı biçimi isteyemez (tür düzeyinde)
  assert.match(c, /raporIndir: async \(p: string, fmt: "xlsx" \| "json"\): Promise<void> =>/);
  assert.doesNotMatch(c, /fmt: "pdf" \| "pdf16"/);
});
