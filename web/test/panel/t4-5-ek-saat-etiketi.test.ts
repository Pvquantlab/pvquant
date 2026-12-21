// T4.5-Ek (21.12.2026, ürün sahibi kararı): Türkiye piyasa saatleri «TSİ» etiketi taşır; yabancı santralin yerel saati korunur ve dilimi etiketlenir.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as bc from "../../src/lib/bicim.ts";

const oku = (p: string) => readFileSync(new URL("../../src/" + p, import.meta.url), "utf8");

test("saatDilimiEtiketi: İstanbul → TSİ; başka dilim → kısa dilim adı; boş → piyasa (TSİ)", () => {
  assert.equal(bc.saatDilimiEtiketi("Europe/Istanbul"), "TSİ");
  assert.equal(bc.saatDilimiEtiketi(undefined), "TSİ");
  assert.match(bc.saatDilimiEtiketi("Europe/Berlin"), /^(GMT[+-]\d|CET|CEST)$/);
  assert.match(bc.saatDilimiEtiketi("Asia/Tokyo"), /^(GMT\+9|JST)$/);
  assert.equal(bc.saatDilimiEtiketi("UTC"), "UTC");
});

test("zamanTr: piyasa saati TSİ etiketli; santral dilimi verilince yerel saat + o dilimin etiketi; boş → —", () => {
  assert.equal(bc.zamanTr("2026-12-19T00:55:00Z"), "19.12.2026 03:55 TSİ");
  assert.equal(bc.zamanTr("2026-12-31T21:30:00Z"), "01.01.2027 00:30 TSİ");
  assert.match(bc.zamanTr("2026-12-19T00:55:00Z", "Europe/Berlin"), /^19\.12\.2026 01:55 (GMT\+1|CET)$/);
  assert.match(bc.zamanTr("2026-12-19T00:55:00Z", "Asia/Tokyo"), /^19\.12\.2026 09:55 (GMT\+9|JST)$/);
  assert.equal(bc.zamanTr(null), "—");
  assert.equal(bc.zamanTr("2026-12-19T00:55:00Z", "Europe/Istanbul", false), "19.12.2026 03:55", "etiket kapatılabilir (tablo başlığında dilim ayrıca yazılıyorsa)");
});

test("kaynak pinleri: Santralim değerlendirme anı ve anlık ölçüm saati, Mutabakat yükleme saati ve Genel bakış etiketli yardımcıyı kullanır", () => {
  const s = oku("features/santralim/Santralim.tsx");
  assert.match(s, /tarihSaatKisa = \(iso: string\) => zamanTr\(iso\)/, "değerlendirme anı piyasa saatidir → TSİ etiketi");
  assert.match(s, /saatDilimiEtiketi\(o\.tz\)/, "anlık ölçüm saati santralin dilimiyle ve o dilimin etiketiyle");
  const m = oku("features/sayfalar/Mutabakat.tsx");
  assert.doesNotMatch(m, /hour: "2-digit", minute: "2-digit" \}\)\.format\(new Date\(iso\)\)/, "cihaz dilimli saat yazımı kalktı");
  assert.match(m, /zamanTr\(/);
  assert.match(oku("features/genel/GenelBakis.tsx"), /const saatTr = \(iso: string \| null \| undefined\) => iso \? zamanTr\(iso\) : "—"/);
});
