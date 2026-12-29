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

const { tlGorur, TL_KAPALI_NOTU, OLAY_KAYDI_GIRILMEDI } = await import("../../src/lib/rol.ts");

test("Rapor Faz 0 (R4): izleyici Finansal etki sayfasında istek atmaz ve nedenini okur; TL'li şablonlar pasif", () => {
  assert.equal(tlGorur("viewer"), false);
  for (const r of ["editor", "admin", null, undefined]) assert.equal(tlGorur(r), true, `rol ${r}: açık (sunucu yine zorlar)`);
  assert.equal(TL_KAPALI_NOTU, "Finansal tutarlar izleyici rolünde gösterilmez; Editör ya da Yönetici rolü görür.");
  const f = oku("../../src/features/sayfalar/FinansalEtki.tsx");
  // koşullu dönüş kancalardan ÖNCE değil, ayrı sarmalayıcıda: asıl sayfa (kancalar, istekler) izleyicide hiç kurulmaz
  const sarmal = f.slice(f.indexOf("export function FinansalEtki("), f.indexOf("function FinansalEtkiSayfasi("));
  assert.match(sarmal, /if \(!tlGorur\(rolum\(\)\)\) \{/); assert.match(sarmal, /\{TL_KAPALI_NOTU\}/); assert.match(sarmal, /return <FinansalEtkiSayfasi \{\.\.\.p\} \/>;/);
  assert.doesNotMatch(sarmal, /use(State|Effect|Ref)\(|api\./, "sarmalayıcıda kanca ve istek yok");
  // ön ısıtma izleyicide Finansal etki ucunu çağırmaz
  assert.match(oku("../../src/api/client.ts"), /if \(sayfa === "finans" && rolum\(\) === "viewer"\) return;/);
  // şablon düğmeleri: yalnız TL taşıyan ikisi pasif
  const d = oku("../../src/features/sayfalar/Digerleri.tsx");
  assert.match(d, /disabled=\{!tl && \(ad === "fatura" \|\| ad === "finansal-etki"\)\} title=\{!tl && \(ad === "fatura" \|\| ad === "finansal-etki"\) \? TL_KAPALI_IPUCU : undefined\}/);
  assert.match(d, /const tl = tlGorur\(rolum\(\)\);/);
  assert.match(d, /\{v\.tl_gizli && <p className="t-ikincil" role="note"[^>]*>\{TL_KAPALI_NOTU\}<\/p>\}/, "dönem raporu önizlemesi TL'nin neden görünmediğini söyler");
});

test("Rapor Faz 0 (d): önizlemede olay kaydı boşken «%100» yok; 2027 kalemi «ön hesap» etiketli", () => {
  assert.equal(OLAY_KAYDI_GIRILMEDI, "Olay kaydı girilmedi");
  const d = oku("../../src/features/sayfalar/Digerleri.tsx");
  assert.match(d, /deger=\{v\.kullanilabilirlik\?\.oran != null \? yuzdeTr\(v\.kullanilabilirlik\.oran \* 100, 1\) : v\.kullanilabilirlik \? OLAY_KAYDI_GIRILMEDI : "—"\}/);
  assert.doesNotMatch(d, /v\.kullanilabilirlik \? yuzdeTr\(v\.kullanilabilirlik\.oran \* 100, 1\)/, "oran null iken çarpma yok (NaN yazılmaz)");
  assert.match(d, /\{r\.kalem\}\{r\.on_hesap && <span className="soluk"> \(\{r\.on_hesap_etiket \?\? "Ön hesap — kurum teyidi bekliyor"\}\)<\/span>\}/);
  const t = oku("../../src/api/types.ts");
  assert.match(t, /kullanilabilirlik: \{ oran: number \| null; durum\?: string;/); assert.match(t, /on_hesap\?: boolean; on_hesap_etiket\?: string/); assert.match(t, /tl_gizli\?: boolean;/);
});
