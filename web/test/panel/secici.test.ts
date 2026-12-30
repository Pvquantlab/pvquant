/** Solargis seçici (26.12.2026, ürün sahibi canlı denetimi): müşteri panelinde ve platformda yerel select kalmadı; her açılır liste ui/Secici → Acilir
 *  (gövdeye bağlı menü, combobox/listbox ARIA, ok / Home / End / Enter / boşluk / Esc, dışarı tıklama, yukarı açılma). Bu dosya bekçidir:
 *  1) kaynak taraması — features/ ve shell/ altında (vitrin ve giriş hariç; platform 26.12.2026'da kapsama alındı) `<select` yok; 2) Secici yerel select sözleşmesini korur
 *  (option / optgroup çocukları, e.target.value); 3) klavye mantığı saf fonksiyonlarda; 4) stil kuralları ui.css'te ve kapsamsız (kabukta da geçerli). */
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { register } from "node:module";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement, Fragment } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { Secici } = await import("../../src/ui/Secici.tsx");
const { secenekleriTopla, seciciOlay, duzMetin } = await import("../../src/ui/seciciHesap.ts");
const { acilirTus } = await import("../../src/ui/acilirHesap.ts");
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const ciz = (bilesen: unknown, ozellik: Record<string, unknown>, ...cocuk: unknown[]) => renderToStaticMarkup(createElement(bilesen as never, ozellik as never, ...(cocuk as never[])));
const h = (tip: string, ozellik: Record<string, unknown> | null, ...cocuk: unknown[]) => createElement(tip, ozellik, ...(cocuk as never[]));

function dosyalar(kok: string, out: string[] = []): string[] {
  for (const ad of readdirSync(kok)) { const y = join(kok, ad); if (statSync(y).isDirectory()) dosyalar(y, out); else if (/\.tsx$/.test(ad)) out.push(y); }
  return out;
}

test("müşteri panelinde ve platformda yerel <select> kalmadı (features/ ve shell/; vitrin ve giriş dışında)", () => {
  const kok = fileURLToPath(new URL("../../src/", import.meta.url));
  const hepsi = dosyalar(kok + "features").concat(dosyalar(kok + "shell"));
  const musteri = hepsi.filter((y) => !/features\/(vitrin|giris)\//.test(y));
  const ihlal = musteri.filter((y) => /<select\b/.test(yorumsuz(readFileSync(y, "utf8"))));
  assert.deepEqual(ihlal.map((y) => y.slice(kok.length)), [], "yerel select kaldı");
  assert.ok(musteri.length > 40, `taranan dosya: ${musteri.length}`);
  // vitrin / giriş Secici kullanmaz (kabuğun dışında), ama yerel select'leri de kalmadı: vitrinin son açılır listesi (başvuru «Rol») 30.12.2026'da
  // düğme grubuna çevrildi. Platform 26.12.2026'da taşındı: features/yonetim altında yerel select 0 (ayrıntılı bekçi: platform-solargis.test.ts)
  const sabit = hepsi.filter((y) => /features\/(vitrin|giris)\//.test(y) && /<select\b/.test(yorumsuz(readFileSync(y, "utf8"))));
  assert.deepEqual(sabit.map((y) => y.slice(kok.length)), [], "vitrin / girişte yerel select kaldı");
  assert.deepEqual(hepsi.filter((y) => /features\/yonetim\//.test(y) && /<select\b/.test(yorumsuz(readFileSync(y, "utf8")))).map((y) => y.slice(kok.length)), [], "platformda yerel select kaldı");
  // 62 dönüşüm: her ekranda Secici src/ui'den gelir
  const secici = musteri.filter((y) => /<Secici\b/.test(readFileSync(y, "utf8")));
  assert.ok(secici.length >= 20, `Secici kullanan dosya: ${secici.length}`);
  for (const y of secici) assert.match(readFileSync(y, "utf8"), /import \{ Secici \} from "(\.\.\/)+ui\/Secici";/, `${y.slice(kok.length)}: Secici src/ui'den`);
});

test("Secici: option / optgroup çocukları Acilir seçeneğine çevrilir; değer, etiket, pasif, grup, gizli", () => {
  const s = secenekleriTopla([
    h("option", { value: "" , disabled: true }, "seçiniz"),
    h("option", { value: "a" }, "Birinci"),
    h("option", { value: 3 }, "Üçüncü ", h("span", null, "(sayı değeri)")),
    h("option", { value: "g", hidden: true }, "gizli"),
    h("optgroup", { label: "Grup" }, h("option", { value: "x" }, "Grupta"), h("option", { value: "y", disabled: true }, "Grupta pasif")),
    createElement(Fragment, null, h("option", { value: "z" }, "Parçada")),
    false, null, "serbest metin",
  ]);
  assert.deepEqual(s.map((x) => x.deger), ["", "a", "3", "x", "y", "z"]);
  assert.deepEqual(s.map((x) => x.etiket), ["seçiniz", "Birinci", "Üçüncü (sayı değeri)", "Grupta", "Grupta pasif", "Parçada"]);
  assert.equal(s[0].pasif, true); assert.equal(s[1].pasif, undefined); assert.equal(s[4].pasif, true);
  assert.deepEqual(s.map((x) => x.grup), [undefined, undefined, undefined, "Grup", "Grup", undefined]);
  assert.equal(duzMetin(["a", 1, null, h("b", null, "c")]), "a1c");
  // onChange: yerel select ile aynı okuma biçimi
  const o = seciciOlay("a", "alan"); assert.equal(o.target.value, "a"); assert.equal(o.currentTarget.value, "a"); assert.equal(o.target.name, "alan"); assert.equal(o.type, "change");
});

test("Secici çizimi: combobox düğmesi, seçili etiket, yerel select yok; sınıf, id, aria ve zorunluluk geçer; menü kapalıyken çizilmez", () => {
  const html = ciz(Secici, { className: "girdi", id: "tur", value: "b", required: true, "aria-label": "Santral türü", onChange: () => {} },
    h("option", { value: "", disabled: true }, "seçiniz"), h("option", { value: "a" }, "Çatı"), h("option", { value: "b" }, "Arazi"));
  assert.match(html, /^<button type="button" id="tur" class="ui-girdi ui-acilir girdi" role="combobox" aria-haspopup="listbox" aria-expanded="false" aria-controls="[^"]+" aria-label="Santral türü" aria-required="true"/);
  assert.match(html, /<span class="ui-acilir-deger">Arazi<\/span>/);
  assert.doesNotMatch(html, /<select|<option|role="listbox"/);
  // değer sayı olabilir; eşleşme dizgeyle
  assert.match(ciz(Secici, { value: 7, onChange: () => {} }, h("option", { value: 7 }, "Yedi gün")), /<span class="ui-acilir-deger">Yedi gün<\/span>/);
  // aria-invalid → hatalı görünüm; disabled geçer; etiket sarmalı kullanım için aria-label zorunlu değil
  assert.match(ciz(Secici, { value: "a", "aria-invalid": true, disabled: true, onChange: () => {} }, h("option", { value: "a" }, "A")), /class="ui-girdi ui-acilir hatali" disabled="" role="combobox"/);
});

test("klavye: kapalıyken Enter / boşluk / ok açar, Home / End uçlara, Esc kapatır, pasif seçenek atlanır (saf mantık, Acilir ile ortak)", () => {
  const S = [{ deger: "", etiket: "seçiniz", pasif: true }, { deger: "a", etiket: "A" }, { deger: "b", etiket: "B" }, { deger: "c", etiket: "C" }];
  const kapali = { acik: false, etkin: -1 };
  assert.deepEqual(acilirTus(kapali, "Enter", S, -1), { acik: true, etkin: 1, engelle: true }, "pasif ilk seçenek atlanır");
  assert.deepEqual(acilirTus(kapali, " ", S, 2), { acik: true, etkin: 2, engelle: true });
  assert.equal(acilirTus(kapali, "ArrowDown", S, -1).acik, true);
  assert.equal(acilirTus({ acik: true, etkin: 1 }, "End", S, 1).etkin, 3); assert.equal(acilirTus({ acik: true, etkin: 3 }, "Home", S, 3).etkin, 1, "Home pasif ilkten sonrakine");
  assert.equal(acilirTus({ acik: true, etkin: 1 }, "ArrowUp", S, 1).etkin, 1, "pasif seçeneğe çıkılmaz, uçta kalır");
  assert.deepEqual(acilirTus({ acik: true, etkin: 2 }, "Escape", S, 1), { acik: false, etkin: -1, engelle: true });
  assert.equal(acilirTus({ acik: true, etkin: 2 }, "Enter", S, 1).sec, 2);
  assert.equal(acilirTus({ acik: true, etkin: 0 }, "Enter", S, 1).sec, undefined, "pasif seçilmez");
});

test("stil: Secici / Acilir kuralları ui.css'te ve kapsamsız (kabuk ve eski ekranlar), menü 2 px köşe, gölge jetondan (yok), seçili ✓, etkin vurgu arduvaz", () => {
  const css = yorumsuz(oku("../../src/ui/ui.css"));
  assert.match(css, /\n\.ui-acilir \{[^}]*display: flex;/); assert.doesNotMatch(css, /\n\.ui \.ui-acilir\b/, "düğme kuralı .ui kapsamı dışında");
  assert.match(css, /\.ui-menu \{ position: fixed;[^}]*border: 1px solid var\(--menu-kenar\); border-radius: var\(--r\);[^}]*box-shadow: var\(--golge-menu\)/, "menü: 1 px kenar, 2 px köşe, gölge jetondan");
  assert.match(css, /\.ui-menu \.ui-menu-secenek\.etkin \{ background: var\(--menu-etkin\);/); assert.match(css, /\.ui-menu \.ui-menu-secenek\.secili svg \{ visibility: visible; \}/);
  const jeton = oku("../../src/index.css");
  assert.match(jeton, /--golge-menu: none;/); assert.match(jeton, /--r: 2px;/);
  // rapor katmanı: eski girdi sınıfını taşıyan seçici düğmesi, yan menü seçicisi ve alarm atama seçicisi aynı kutu dilinde
  const rapor = yorumsuz(oku("../../src/shell/rapor.css"));
  for (const sec of [".girdi.ui-acilir {", ".yan-secim.ui-acilir {", ".mono.ui-acilir {"]) assert.ok(rapor.includes(sec), sec);
  // açılır paneller de aynı dil: gölge yok, güçlü kenar, 2 px
  assert.ok(rapor.includes(".palet { border: 1px solid var(--kenar-guclu); border-radius: var(--r); box-shadow: none; }"), "bildirim paneli ve sayfa arama: düz, 1 px, 2 px köşe, gölgesiz");
});
