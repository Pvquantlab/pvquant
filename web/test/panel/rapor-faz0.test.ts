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
  for (const r of ["editor", "admin"]) assert.equal(tlGorur(r), true, `rol ${r}: açık`);
  // Duet R4-6: sunucuyla (pvquant/yetki.py TL_ROLLERI) AYNI kural — yalnız bilinen iki rol görür; boş / okunamayan / bilinmeyen rol görmez
  for (const r of ["", null, undefined, "operator", "VIEWER", "Admin"]) assert.equal(tlGorur(r), false, `rol ${JSON.stringify(r)}: kapalı`);
  assert.match(oku("../../src/lib/rol.ts"), /export const tlGorur = \(rol: string \| null \| undefined\): boolean => rol === "editor" \|\| rol === "admin";/);
  assert.match(oku("../../../src/pvquant/yetki.py"), /TL_ROLLERI = \("editor", "admin"\)/);
  assert.equal(TL_KAPALI_NOTU, "Finansal tutarlar izleyici rolünde gösterilmez; Editör ya da Yönetici rolü görür.");
  const f = oku("../../src/features/sayfalar/FinansalEtki.tsx");
  // koşullu dönüş kancalardan ÖNCE değil, ayrı sarmalayıcıda: asıl sayfa (kancalar, istekler) izleyicide hiç kurulmaz
  const sarmal = f.slice(f.indexOf("export function FinansalEtki("), f.indexOf("function FinansalEtkiSayfasi("));
  assert.match(sarmal, /if \(!tlGorur\(rolum\(\)\)\) \{/); assert.match(sarmal, /\{TL_KAPALI_NOTU\}/); assert.match(sarmal, /return <FinansalEtkiSayfasi \{\.\.\.p\} \/>;/);
  assert.doesNotMatch(sarmal, /use(State|Effect|Ref)\(|api\./, "sarmalayıcıda kanca ve istek yok");
  // ön ısıtma izleyicide Finansal etki ucunu çağırmaz
  assert.match(oku("../../src/api/client.ts"), /if \(\(sayfa === "finans" \|\| sayfa === "mutabakat"\) && rolum\(\) === "viewer"\) return;/);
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

test("Rapor Faz 0 (R4, kalan yüzeyler): Mutabakat, Doğruluk uzlaştırma bölümü ve Genel bakış finans kartı izleyicide tutarsız, ek istek yok", () => {
  // Mutabakat: sarmalayıcı — asıl sayfa (kancalar, istekler) izleyicide kurulmaz
  const m = oku("../../src/features/sayfalar/Mutabakat.tsx");
  const sarmal = m.slice(m.indexOf("export function Mutabakat("), m.indexOf("function MutabakatSayfasi("));
  assert.match(sarmal, /if \(!tlGorur\(rolum\(\)\)\) \{/); assert.match(sarmal, /\{TL_KAPALI_NOTU\}/); assert.match(sarmal, /return <MutabakatSayfasi plantId=\{plantId\} \/>;/);
  assert.doesNotMatch(sarmal, /use(State|Effect|Ref)\(|api\./, "sarmalayıcıda kanca ve istek yok");
  // Doğruluk: uzlaştırma (tutar) bölümünde kartlar yerine tek not; dengesizlik isteği atılmaz
  const g = oku("../../src/features/sayfalar/Dogruluk.tsx");
  assert.match(g, /const tl = tlGorur\(rolum\(\)\);/);
  assert.match(g, /if \(!altGorunur\) return;\s*if \(!tl\) return;[^\n]*\n\s*let acik = true; setDz\(bellekten\.dengesizlik\(plantId\)\);/, "izleyicide dengesizlik isteği yok");
  const bolum = g.slice(g.indexOf('<div className="ozet-bas">Uzlaştırma<span'), g.indexOf("</section>", g.indexOf('<div className="ozet-bas">Uzlaştırma<span')));
  assert.match(bolum, /\{!tl \? <Kart baslik="Uzlaştırma kalemleri"><p className="t-ikincil" role="note"[^>]*>\{TL_KAPALI_NOTU\}<\/p><\/Kart> : <>/);
  assert.ok(bolum.indexOf("{!tl ?") < bolum.indexOf('<Kart baslik="Uzlaştırma kalemleri — enerji dengesizlik'), "tutar kartları koşulun içinde");
  assert.ok(bolum.indexOf("{yekdemKarti}") > bolum.indexOf("{!tl ?") && bolum.indexOf("Uzlaştırma kalemleri geri testi") > bolum.indexOf("{!tl ?"));
  // Genel bakış: tutar satırları yerine not; istek sayısı değişmez (aynı /genel-bakis yanıtı; sunucu tutarları göndermez)
  const b = oku("../../src/features/genel/GenelBakis.tsx");
  // şeritteki «—» ve nedeni sunucunun gönderdiği alanlardan (`hesaplanamiyor` = «izleyici rolünde gösterilmez»): şerit ifadesi değişmedi
  assert.match(b, /deger=\{f\.hesaplanamiyor \|\| !f\.son_sonuc \? "—" : tlTr\(f\.son_sonuc\.tutar_tl\)\}/);
  assert.match(b, /\{f\.son_sonuc && !f\.tl_gizli && <details className="ui-cekmece gbr-katla">/, "tutar açıklaması çekmecesi izleyicide yok");
  assert.match(b, /\{f\.tl_gizli \? null : <>\s*<dl className="gbr-sutunlar">/, "tutar satırları izleyicide çizilmez; neden bölüm dipnotunda (sunucudan)");
  assert.match(b, /<Dipnot>\{f\.not_\}<\/Dipnot>/);
  assert.doesNotMatch(b, /api\.(finansalEtki|mutabakat|dengesizlik)\(/, "Genel bakış tutar uçlarını çağırmaz");
  // ön ısıtma: iki tutar sayfası izleyicide atlanır
  assert.match(oku("../../src/api/client.ts"), /if \(\(sayfa === "finans" \|\| sayfa === "mutabakat"\) && rolum\(\) === "viewer"\) return;/);
  // Santralim dengesizlik ucundan yalnız santral ayarını okur (izleyicide uç segment + tl_gizli döner)
  const s = oku("../../src/features/santralim/Santralim.tsx");
  const cagri = s.slice(s.indexOf("api.dengesizlik(plantId, 14)"), s.indexOf("\n", s.indexOf("api.dengesizlik(plantId, 14)")));
  const alanlar = [...new Set([...cagri.matchAll(/\bd\.([a-z_]+)/g)].map((x) => x[1]))].sort();
  assert.deepEqual(alanlar, ["luy_istisna", "segment"], "Santralim tutar alanı okumaz");
});
