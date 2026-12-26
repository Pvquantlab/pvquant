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
  assert.match(oku("features/genel/GenelBakis.tsx"), /const saatTr = \(iso: string \| null \| undefined, tz\?: string\) => iso \? zamanTr\(iso, tz \?\? "Europe\/Istanbul"\) : "—"/);
});

test("T4.5-Ek kabul bulgusu (21.12): Genel bakış «Son ölçüm» santralin kendi diliminde yazılır (Tokyo santrali TSİ değil GMT+9)", () => {
  // Kabul turunda Tokyo (Asia/Tokyo) test santralinin Genel bakışı «Son ölçüm 30.06.2026 12:00 TSİ» gösterdi: ölçüm anı santrale bağlıdır,
  // piyasa saati değil. Kaynak pini: GenelBakis.tsx ölçüm anını santral dilimiyle biçimler; sistem/piyasa anları (son kontrol, tahmin yayını) TSİ kalır.
  const kaynak = oku("features/genel/GenelBakis.tsx");
  assert.match(kaynak, /saatTr\(b\.olcum\.son, o\.santral\.tz\)/, "Satır «Son ölçüm» santral dilimiyle (o.santral.tz) biçimlenmeli");
  assert.doesNotMatch(kaynak, /saatTr\(b\.olcum\.son\)(?!, )/, "ölçüm anı dilimsiz (TSİ varsayılan) çağrılmamalı");
  assert.match(kaynak, /son kontrol \$\{saatTr\(o\.zaman\)\}/, "sistem anı (son kontrol) TSİ kalır");
  // Davranış: aynı an Tokyo için 18:00 GMT+9, İstanbul için 12:00 TSİ
  assert.equal(bc.zamanTr("2026-06-30T09:00:00Z", "Asia/Tokyo"), "30.06.2026 18:00 GMT+9");
  assert.equal(bc.zamanTr("2026-06-30T09:00:00Z"), "30.06.2026 12:00 TSİ");
});
