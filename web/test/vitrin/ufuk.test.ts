/** G2-08 (16.12.2026) — vitrin ufuk iddiaları kanıta bağlı tek kaynaktan gelir; «15 gün aralık» iddiası geri dönmez. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { TAHMIN_UFKU_GUN, BANT_UFKU_GUN, UFUK_TAHMIN, UFUK_BANT } from "../../src/features/vitrin/ufuk.ts";

const oku = (p: string) => readFileSync(resolve(import.meta.dirname, "../../src", p), "utf8");

test("ufuk sabitleri: bant ufku tahmin ufkunu aşamaz; cümleler «dek / ilk» dilinde (garanti değil)", () => {
  assert.ok(BANT_UFKU_GUN >= 1 && BANT_UFKU_GUN <= TAHMIN_UFKU_GUN && TAHMIN_UFKU_GUN <= 15);
  assert.match(UFUK_TAHMIN, /güne dek$/); assert.match(UFUK_BANT, /^ilk \d+ gün$/);
});

test("vitrin: 15 gün aralık iddiası yok; ufuk anan beş yüzey tek kaynaktan okur, elle gün sayısı yazmaz", () => {
  for (const d of ["features/vitrin/RakamBandi.tsx", "features/vitrin/UrunModulleri.tsx", "features/vitrin/UstCubuk.tsx", "features/vitrin/Hero.tsx", "features/vitrin/NedenPvquant.tsx"]) {
    const k = oku(d);
    assert.doesNotMatch(k, /15 gün(e)?\b/, `${d}: sabit 15 gün iddiası`);
    assert.match(k, /from "\.\/ufuk"/, `${d}: ufuk sabitini kullanmıyor`);
    assert.doesNotMatch(k.replace(/\/\*[\s\S]*?\*\//g, ""), /\b(14|8) gün/, `${d}: gün sayısı elle yazılmış`);
  }
});

test("panel: bant olmayan gün «Bant yok» der; aralık ufku künyeden okunur", () => {
  const t = oku("features/sayfalar/Tahminler.tsx");
  assert.match(t, />Bant yok</); assert.match(t, /bant_ufuk_saat/);
  assert.match(oku("api/client.ts"), /bant_ufuk_saat\?: number \| null/);
});
