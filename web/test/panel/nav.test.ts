// v2.608 (Faz 5 F5-A) — yan menü grupları bekçisi: her sayfa kimliği TAM BİR grupta, App her kimliği çizer, hash derin bağlantısı
// bilinen kimlikleri korur, gruplar brief §6 düzenine uyar (beş grup, sıra sabit), KGÜP ve Paylaşım çift hedef değil.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const oku = (yol: string) => readFileSync(new URL("../../src/" + yol, import.meta.url), "utf8");
const kabuk = oku("shell/Kabuk.tsx");
const idler = [...kabuk.matchAll(/\{ id: "([a-z]+)", ad: "[^"]+", yuz: "(acik|koyu)" \}/g)].map((m) => m[1]);
const gruplarKaynak = oku("shell/gruplar.ts");
const gruplar = [...gruplarKaynak.matchAll(/\{ id: "([a-z]+)", ad: "([^"]+)", sayfalar: \[([^\]]+)\] \}/g)].map((m) => ({ id: m[1], ad: m[2], sayfalar: m[3].split(",").map((s) => s.trim().replace(/"/g, "")) }));

test("her sayfa kimliği tam bir grupta; grup listesi brief düzeninde", () => {
  assert.ok(idler.length >= 18, `SAYFALAR ${idler.length}`);   // Faz 3 tur 2 P7 (04.12.2026): «portfoy» (Portfoy.tsx) kalktı; tek «Portföy» = portfoyler
  assert.deepEqual(gruplar.map((g) => g.ad), ["Genel bakış", "Üretim", "Piyasa ve finans", "Operasyon", "Yönetim"]);
  const sayim = new Map<string, number>();
  for (const g of gruplar) for (const s of g.sayfalar) sayim.set(s, (sayim.get(s) ?? 0) + 1);
  for (const id of idler) assert.equal(sayim.get(id), 1, `${id} tam bir grupta olmalı`);
  for (const [id] of sayim) assert.ok(idler.includes(id), `${id} SAYFALAR'da yok`);
  assert.deepEqual(gruplar[0].sayfalar, ["genel"]);   // Faz 3 tur 2 P7: Genel bakış grubunda yalnız genel (K-2: tek nav öğesi «Portföy»)
  assert.deepEqual(gruplar[2].sayfalar, ["kgup", "portfoyler", "mutabakat", "finans"]);
  assert.match(kabuk, /\{ id: "portfoyler", ad: "Portföy", yuz: "acik" \}/, "görünen ad «Portföy», kimlik korunur");
  assert.doesNotMatch(kabuk, /id: "portfoy",/, "eski Portföy sayfası nav'da yok");
  assert.deepEqual(gruplar[4].sayfalar, ["raporlar", "paylasim", "kurulus", "hakkinda"]);
});

test("App her kimliği çizer; santralsız sayfalar kapıdan muaf; KGÜP ve Paylaşım kendi sayfasında", () => {
  const app = oku("App.tsx");
  for (const id of idler) assert.match(app, new RegExp(`sayfa === "${id}"`), `App'te ${id} rotası`);
  assert.match(app, /hashBaglanti\(\)\.sayfa \?\? "genel"/);
  assert.match(app, /!plantId && !SANTRALSIZ\.includes\(sayfa\) && <SantralYok \/>/);
  const santralsiz = /SANTRALSIZ: SayfaId\[\] = \[([^\]]+)\]/.exec(gruplarKaynak)![1].split(",").map((s) => s.trim().replace(/"/g, ""));
  assert.deepEqual(santralsiz, ["portfoyler", "kurulus", "paylasim", "hakkinda"]);   // Faz 3 tur 2 P7: «portfoy» kalktı
  for (const id of santralsiz) assert.ok(idler.includes(id), `${id} SAYFALAR'da yok`);
  assert.match(app, /<Tahminler plantId=\{plantId\} kgupGit=/);
  assert.match(app, /sayfa === "kgup" && <Kgup plantId=/);
  assert.match(app, /sayfa === "paylasim" && <Paylasim \/>/);
});

test("yan menü: grup başlığı aria-expanded, etkin grup da katlanabilir ve sayfa değişince açılır, kapalı gruplar kalıcı; palet grup adıyla arar", () => {
  assert.match(kabuk, /const acik = !kapaliGruplar\.includes\(g\.id\)/);   // 16.11: «aktif ||» zorlaması kalktı — ok işlevsiz kalıyordu
  assert.match(kabuk, /GRUPLAR\.find\(\(x\) => x\.sayfalar\.includes\(sayfa\)\)/);   // sayfa değişince grubu açan etki
  assert.match(kabuk, /aria-expanded=\{acik\} aria-controls=/);
  assert.match(kabuk, /<div id=\{`yan-grup-\$\{g\.id\}`\} hidden=\{!acik\}>/);   // inceleme: kapsayıcı her zaman çizilir
  assert.match(kabuk, /localStorage\.setItem\(NAV_KAPALI_ANAHTAR/);
  assert.match(kabuk, /import \{ GRUPLAR, NAV_KAPALI_ANAHTAR, kapaliGruplariOku \} from "\.\/gruplar"/);
  assert.match(kabuk, /katla\(grupAdi\(s\.id\)\)\.includes\(q\)/);
  assert.match(kabuk, /aria-current=\{\(tiklanan \?\? sayfa\) === s\.id \? "page" : undefined\}/);
});

test("19.11 Bulgu 6: «Yeni santral bağla» penceresi Escape ile kapanır (⌘K paletiyle tutarlı), gönderim sürerken kapanmaz", () => {
  const ys = kabuk.slice(kabuk.indexOf("function YeniSantral("), kabuk.indexOf("function YeniSantral(") + 1400);
  assert.match(ys, /if \(e\.key === "Escape" && !mesgul\) kapat\(\);/);
  assert.match(ys, /window\.addEventListener\("keydown", f\)/); assert.match(ys, /\}, \[kapat, mesgul\]\);/);
});
