// v2.673 (01.12.2026): üst şerit etiketi — kalibrasyon uygunluğu ≠ servis edilen mod; servis modu yalnız aynı santralın
// geçerli/taze tahmin yanıtından; eksik/bayat/bilinmeyen dürüstçe; santral geçişinde eski santralın tahmini kullanılmaz.
import { test } from "node:test";
import assert from "node:assert/strict";
import { modEtiketi, TAZE_SAAT } from "../../src/lib/modEtiketi.ts";

const SIMDI = Date.parse("2026-12-01T12:00:00Z");
const servis = (mod: "A" | "B" | "C" | null, saatOnce = 2, plant = "p1") => ({ plant_id: plant, mod, kosu_zamani: new Date(SIMDI - saatOnce * 3_600_000).toISOString() });

test("kalibrasyon C + servis B → uygunluk, servis ve «Mod C servis edilmiyor» ayrı ayrı", () => {
  assert.deepEqual(modEtiketi("C", servis("B"), "p1", SIMDI), ["kalibrasyon C'ye uygun (hibrit)", "servis edilen tahmin: Mod B · kalibre fizik", "Mod C servis edilmiyor"]);
});
test("kalibrasyon C + servis C → hibrit servis ediliyor; uyarı yok", () => {
  assert.deepEqual(modEtiketi("C", servis("C"), "p1", SIMDI), ["kalibrasyon C'ye uygun (hibrit)", "servis edilen tahmin: Mod C · hibrit"]);
});
test("kalibrasyon B + servis B; kalibrasyon yok + servis A", () => {
  assert.deepEqual(modEtiketi("B", servis("B"), "p1", SIMDI), ["kalibrasyon B (kalibre fizik)", "servis edilen tahmin: Mod B · kalibre fizik"]);
  assert.deepEqual(modEtiketi(null, servis("A"), "p1", SIMDI), ["kalibrasyon yok", "servis edilen tahmin: Mod A · fiziksel model (kalibrasyonsuz)"]);
});
test("tahmin yanıtı yoksa yalnız kalibrasyon; servis modu kalibrasyondan ÇIKARILMAZ", () => {
  assert.deepEqual(modEtiketi("C", undefined, "p1", SIMDI), ["kalibrasyon C'ye uygun (hibrit)"]);
  assert.deepEqual(modEtiketi("C", null, "p1", SIMDI), ["kalibrasyon C'ye uygun (hibrit)"]);
});
test("santral geçişi: başka santralın tahmini kullanılmaz; plantId yoksa iddia yok", () => {
  assert.deepEqual(modEtiketi("C", servis("B", 2, "p2"), "p1", SIMDI), ["kalibrasyon C'ye uygun (hibrit)"]);
  assert.deepEqual(modEtiketi("C", servis("B"), undefined, SIMDI), ["kalibrasyon C'ye uygun (hibrit)"]);
});
test("bayat tahmin «eski» etiketiyle; geçersiz damga ve bilinmeyen mod dürüst", () => {
  const e = modEtiketi("B", servis("B", TAZE_SAAT + 40), "p1", SIMDI);
  assert.equal(e[1], "servis edilen tahmin: Mod B · kalibre fizik (eski: 3 gün önce)");
  assert.deepEqual(modEtiketi("B", { plant_id: "p1", mod: "B", kosu_zamani: "" }, "p1", SIMDI), ["kalibrasyon B (kalibre fizik)"]);
  assert.deepEqual(modEtiketi("B", servis(null), "p1", SIMDI), ["kalibrasyon B (kalibre fizik)", "servis edilen tahmin: mod bilinmiyor"]);
  assert.deepEqual(modEtiketi("X", servis("B"), "p1", SIMDI)[0], "kalibrasyon yok");
});
