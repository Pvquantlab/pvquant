/** K4 (18.12.2026, §70 F5) — müşteri yüzeylerinde kanıtsız sayısal performans iddiası kalmaz; Veri yükleme kartları uygulamayla doğrulanmış cümleler taşır. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const KOK = fileURLToPath(new URL("../../src/", import.meta.url));   // yol «masaüstü» gibi ASCII dışı dizinlerde yüzde kodlanmasın
function dosyalar(d: string): string[] {
  return readdirSync(d).flatMap((ad) => { const y = join(d, ad); return statSync(y).isDirectory() ? dosyalar(y) : /\.(tsx?|html)$/.test(ad) ? [y] : []; });
}
const metinler = dosyalar(KOK).map((y) => [y.replace(KOK, ""), readFileSync(y, "utf8")] as const);

test("Kanıtsız bant iddiaları hiçbir müşteri yüzeyinde yok (%5–10 / %1–3 yıllık enerji sapması)", () => {
  const yasak = /beklenen yıllık enerji sapması|%5[–-]10|%1[–-]3 |yıllık enerji sapması %|garanti edil|kesin doğruluk/;
  const ihlal = metinler.filter(([, t]) => yasak.test(t)).map(([ad]) => ad);
  assert.deepEqual(ihlal, []);
});
test("Veri yükleme kartları: doğrulanmış kapı ve ölçüm cümleleri; eski «3 ay / 12 ay» gereksinimi yok", () => {
  const t = metinler.find(([ad]) => ad.endsWith("features/sayfalar/Digerleri.tsx"))![1];
  assert.match(t, /Hemen başlayın/); assert.match(t, /Santralinize uyarlayın/);
  assert.match(t, /en az 100 temizlenmiş gündüz saati ve örneklem dışı doğrulama \(en az 72 saat, 10 gün\)/);   // calib_service.MOD_B_ASGARI_SAAT / HOLDOUT_ASGARI_SAAT / _GUN
  assert.match(t, /geçilmezse mevcut model korunur/);
  assert.match(t, /ölçümleriniz güncel kaldıkça \(son 60 gün\) her ay otomatik yenilenir/);   // RC6 K7 nüansı: calib_service.KALIBRASYON_TAZELIK_GUN=60 — ölçüm bayatsa aylık iş koşmaz
  assert.match(t, /Tahminlerimizin başarısını kendi santralinizin gerçekleşen üretimiyle ölçün/);
  assert.doesNotMatch(t, /En az 3 ay SCADA verisi|önerilen 12 ay|3 aydan kısa/);
});
