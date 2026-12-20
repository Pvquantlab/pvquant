/** K2 (18.12.2026, §70 F2) — modelDurumu: servis edilen mod YALNIZ tahmin yanıtından; kalibrasyon kaydı «Hibrit · Mod C» servis gibi sunulmaz;
 *  meta yoksa açık «bilgi yok»; gölge iddiası yok. Desteklenen durumlar: B servis / C kalibrasyon, C/C, A/kalibrasyon yok, B/B, eski, başka santral. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { modelDurumu, modEtiketi, TAZE_SAAT, YAYIN_YOK_METNI, SAPMA_ETIKETI, SAPMA_NOTU } from "../../src/lib/modEtiketi.ts";

const SIMDI = Date.UTC(2026, 11, 18, 16, 0);
const servis = (mod: "A" | "B" | "C" | null, saatOnce = 4, plant = "p1") => ({ plant_id: plant, mod, kosu_zamani: new Date(SIMDI - saatOnce * 3_600_000).toISOString() });

test("Mod B servis / kalibrasyon C (kayıttaki Karapınar durumu): servis B, kalibrasyon C'ye uygun, hibrit uygun-yayımlanmıyor, farklı=true", () => {
  const m = modelDurumu("C", servis("B"), "p1", SIMDI);
  assert.deepEqual(m.yayin, { mod: "B", durum: "var", metin: "Mod B · kalibre fizik" });
  assert.deepEqual(m.kalibrasyon, { mod: "C", metin: "C'ye uygun (hibrit)" });
  assert.equal(m.hibrit, "uygun_yayimlanmiyor"); assert.equal(m.hibritMetni, "kalibrasyon uygun; Mod C servis edilmiyor"); assert.equal(m.farkli, true);
  assert.doesNotMatch(JSON.stringify(m), /gölge/i);   // gölge koşu verisi yok → iddia yok
  assert.deepEqual(modEtiketi("C", servis("B"), "p1", SIMDI).slice(1), ["servis edilen tahmin: Mod B · kalibre fizik", "Mod C servis edilmiyor"]);   // üst şeritle aynı hüküm
});
test("Mod C servis / kalibrasyon C: hibrit yayında, farklı=false", () => {
  const m = modelDurumu("C", servis("C"), "p1", SIMDI);
  assert.equal(m.yayin.metin, "Mod C · hibrit"); assert.equal(m.hibrit, "yayinda"); assert.equal(m.hibritMetni, "Mod C servis ediliyor"); assert.equal(m.farkli, false);
});
test("Mod A servis / kalibrasyon yok: kalibrasyon bekliyor, hibrit satırı yok", () => {
  const m = modelDurumu(null, servis("A"), "p1", SIMDI);
  assert.equal(m.yayin.metin, "Mod A · fiziksel model (kalibrasyonsuz)"); assert.equal(m.kalibrasyon.metin, "yok; kalibrasyon bekliyor");
  assert.equal(m.hibrit, "yok"); assert.equal(m.hibritMetni, null); assert.equal(m.farkli, false);
});
test("Mod B / kalibrasyon B: tutarlı", () => {
  const m = modelDurumu("B", servis("B"), "p1", SIMDI);
  assert.equal(m.kalibrasyon.metin, "B (kalibre fizik)"); assert.equal(m.farkli, false); assert.equal(m.hibrit, "yok");
});
test("Yayın meta verisi yok / başka santral / bozuk damga / gelecekten damga: açık «bilgi yok», kalibrasyon yine yazılır, hibrit uygun-yayımlanmıyor iddia etmez mi? → yayın modu bilinmediğinden «uygun_yayimlanmiyor» yerine mod null ile değerlendirilir", () => {
  for (const s of [undefined, null, servis("B", 2, "p2"), { plant_id: "p1", mod: "B" as const, kosu_zamani: "bozuk" }, servis("B", -5)]) {
    const m = modelDurumu("C", s, "p1", SIMDI);
    assert.deepEqual(m.yayin, { mod: null, durum: "yok", metin: YAYIN_YOK_METNI });
    assert.equal(m.kalibrasyon.metin, "C'ye uygun (hibrit)"); assert.equal(m.farkli, false);
  }
});
test("Eski tahmin yanıtı (> TAZE_SAAT): durum eski, metinde gün sayısı", () => {
  const m = modelDurumu("C", servis("B", TAZE_SAAT + 40), "p1", SIMDI);
  assert.equal(m.yayin.durum, "eski"); assert.match(m.yayin.metin, /^Mod B · kalibre fizik \(eski: 3 gün önce\)$/);
});
test("Servis modu bilinmiyor (yanıt var, mod alanı boş): metin «mod bilinmiyor», kalibrasyondan çıkarım yok", () => {
  const m = modelDurumu("C", servis(null), "p1", SIMDI);
  assert.equal(m.yayin.metin, "mod bilinmiyor"); assert.equal(m.yayin.mod, null); assert.equal(m.hibrit, "uygun_yayimlanmiyor");
});
test("Sapma etiketi «yıllık» demez", () => {
  assert.equal(SAPMA_ETIKETI, "Kalibrasyon dönemi sapması"); assert.match(SAPMA_NOTU, /örneklem içi/); assert.doesNotMatch(SAPMA_ETIKETI + SAPMA_NOTU, /[Yy]ıllık sapma/);
});
