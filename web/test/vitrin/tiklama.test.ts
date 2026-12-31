// Üst çubuk tıklanabilirlik sözleşmesi (29.12.2026 Solargis katmanı). Çubuk artık yüzen hap değil, akıştaki bej şerit:
// tıklamayı miras yoluyla kapatan kural (pointer-events: none) yok. Açılır panel ve örtüsü başlığın istif bağlamında kalır;
// örtü sayfayı karartır ama panelin altında durur. Kaynak metni okunur (derleme gerekmez).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const css = oku("../../src/features/vitrin/vitrin.css").replace(/\/\*[\s\S]*?\*\//g, "");   // yorumlar sayılmaz
const ust = oku("../../src/features/vitrin/UstCubuk.tsx");
const kural = (secici: string) => new RegExp(`(?:^|\\n)${secici.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} \\{([^}]*)\\}`).exec(css)?.[1] ?? "";

test("başlığın doğrudan çocukları: örtü, çubuk içi ve çekmece; hiçbiri tıklamayı kapatmaz", () => {
  const bas = ust.indexOf('<header className="vt-ust" inert={cekik}>');
  const son = ust.indexOf("</header>", bas);
  assert.ok(bas >= 0 && son > bas, '<header className="vt-ust" inert={cekik}> bulunamadı');
  const cocuklar = [...ust.slice(bas, son).matchAll(/^ {6}(?:\{[^<\n]*)?<[a-z]+\b[^>]*?className="([^"]+)"/gm)]
    .map((m) => m[1].split(/\s+/).find((s) => s.startsWith("vt-") && s !== "vt-kap"))
    .filter((s): s is string => s !== undefined);
  assert.deepEqual([...cocuklar].sort(), ["vt-cekmece", "vt-mega-ortu", "vt-ust__ic"]);
  // pointer-events: none yalnız iki yerde: hero'nun salt süs katmanı (tıklanacak bir şey taşımaz) ve yukarı çekilmiş (inert) üst çubuk
  const kapatan = [...css.matchAll(/([^{}]+)\{[^}]*pointer-events: none/g)].map((m) => m[1].trim());
  assert.deepEqual(kapatan, [".vt-ust[inert]", ".vt-hero__sus"]);
});

test("istif: bölüm şeridi çekilen başlığın üstünde açılır; açılır panel örtünün üstünde; örtü çubuğun hemen altından başlar", () => {
  const z = (secici: string) => Number(/z-index: (\d+)/.exec(kural(secici))?.[1] ?? NaN);
  assert.match(kural(".vt-ust"), /position: sticky; top: 0;/);
  // ikisi aynı anda görünmez (tek kanca); geçiş karelerinde açılan şerit, çekilen başlığın üstünde kalır
  assert.ok(z(".vt-altnav") > z(".vt-ust"), "bölüm şeridi başlığın üstünde");
  assert.ok(z(".vt-mega") > z(".vt-mega-ortu"), "panel bağlantıları örtünün üstünde");
  assert.match(kural(".vt-mega-ortu"), /position: absolute; top: 100%; left: 0; right: 0; height: 100vh;/);
  assert.match(kural(".vt-mega"), /position: absolute; top: 100%; left: 0; right: 0;/);
  assert.ok(z(".vt-cekmece") < z(".vt-ust"), "çekmece başlığın altında açılır (Menü / Kapat düğmesi üstte kalır)");
  assert.match(kural(".vt-cekmece"), /position: fixed; top: 57px; left: 0; right: 0; bottom: 0;/);
});

test("örtüye inen basış paneli belge dinleyicisinde kapatmaz (dokunmatikte tık sayfaya düşmesin)", () => {
  const tik = /const tik = \(e: PointerEvent\) => \{[\s\S]*?\n {4}\};/.exec(ust)?.[0];
  assert.ok(tik, "dış basış dinleyicisi (const tik) bulunamadı");
  assert.match(tik, /closest\("\.vt-mega-ortu"\)\) return;/);
  assert.match(ust, /<div className="vt-mega-ortu" aria-hidden="true" onClick=\{\(\) => setPanel\(null\)\} \/>/);
});

test("açılır menü: düğme durumu ve denetlediği panel erişilebilir; Esc odağı düğmeye geri verir", () => {
  assert.match(ust, /aria-expanded=\{panel === \(oge as Panel\)\.ad\}/);
  assert.match(ust, /aria-controls=\{`vt-mega-\$\{\(oge as Panel\)\.ad\.replace\(\/\\s\+\/g, "-"\)\}`\}/);
  assert.match(ust, /role="region" aria-label=\{`\$\{panel\.ad\} menüsü`\}/);
  assert.match(ust, /if \(e\.key !== "Escape"\) return;\n\s*e\.preventDefault\(\);\n\s*panelDugmeleri\.current\.get\(panel\)\?\.focus\(\);\n\s*setPanel\(null\);/);
  // panel bağlantısı tıklanınca panel kapanır (aynı sayfadaki çapada hashchange gelmeyebilir)
  assert.match(ust, /<a key=\{oge\.ad\} className="vt-mega__oge" href=\{adres\(oge\.hedef\)\} onClick=\{kapat\}>/);
});

test("çekmece açıkken çubuktaki birincil çağrı çekmeceyi kapatır (aynı çapada hashchange gelmez)", () => {
  const cta = ust.split("\n").find((s) => s.includes("vt-dugme--ana") && s.includes("vt-cagri"));
  assert.ok(cta, "çubuk çağrısı bulunamadı");
  assert.match(cta, /onClick=\{\(\) => setAcik\(false\)\}/);
});
