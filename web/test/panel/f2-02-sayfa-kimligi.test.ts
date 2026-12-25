// F2_02 (24.12.2026) — Genel bakış'taki kırık «Portföy» düğmesi: veriden gelen sayfa kimliği geçerli bir sayfaya çözülür ya da geçiş yapılmaz.
// Bekçi üç katmanlı: (1) çözücünün kendisi; (2) Genel bakış'ın ve sunucunun ürettiği HER kimlik bugünkü sayfa kümesine çözülür;
// (3) App veriden gelen kimliği çözücüden geçirmeden sayfa değiştirmez. Kaynak metni okunur (derleme gerekmez).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { ESKI_SAYFA_KIMLIGI, sayfaKimligi } from "../../src/shell/sayfaKimligi.ts";

const oku = (yol: string) => readFileSync(new URL("../../src/" + yol, import.meta.url), "utf8");
const kabuk = oku("shell/Kabuk.tsx");
const KIMLIKLER = [...kabuk.matchAll(/\{ id: "([a-z]+)", ad: "[^"]+", yuz: "(acik|koyu)" \}/g)].map((m) => m[1]);
const app = oku("App.tsx");
const genel = oku("features/genel/GenelBakis.tsx");

test("çözücü: geçerli kimlik aynen, kaldırılmış kimlik bugünkü karşılığına, tanınmayan null", () => {
  assert.ok(KIMLIKLER.length >= 18 && KIMLIKLER.includes("portfoyler") && !KIMLIKLER.includes("portfoy"));
  for (const id of KIMLIKLER) assert.equal(sayfaKimligi(id, KIMLIKLER), id);
  assert.equal(sayfaKimligi("portfoy", KIMLIKLER), "portfoyler");
  for (const kotu of ["", null, undefined, "yok", "Portfoy", "portfoy ", "constructor", "__proto__", "toString", "hasOwnProperty"])
    assert.equal(sayfaKimligi(kotu as string, KIMLIKLER), null, String(kotu));
  // karşılığı olmayan (yanlış yazılmış) eski kimlik girdisi sessizce geçerli sayılmaz
  assert.equal(sayfaKimligi("portfoy", ["genel"]), null);
});

test("eski kimlik tablosu: her girdi KALDIRILMIŞ bir kimlikten BUGÜNKÜ bir sayfaya gider", () => {
  for (const [eski, yeni] of Object.entries(ESKI_SAYFA_KIMLIGI)) {
    assert.ok(!KIMLIKLER.includes(eski), `${eski} hâlâ geçerli bir sayfa: tabloda olmamalı`);
    assert.ok(KIMLIKLER.includes(yeni), `${eski} → ${yeni}: hedef geçerli sayfa değil`);
  }
  assert.ok(Object.isFrozen(ESKI_SAYFA_KIMLIGI));
});

test("Genel bakış'ın kendi yazdığı kimlikler geçerli sayfa", () => {
  const yazilan = [...genel.matchAll(/<Ayrinti sayfa="([a-z]+)"/g), ...genel.matchAll(/git_\("([a-z]+)"\)/g)].map((m) => m[1]);
  assert.ok(yazilan.length >= 3, `yazılı kimlik ${yazilan.length}`);
  for (const id of yazilan) assert.ok(KIMLIKLER.includes(id), `Genel bakış «${id}» kimliğine gidiyor; böyle bir sayfa yok`);
  // veriden gelenler (b.baglanti, y.baglanti, f.baglanti, x.baglanti, r.kiraci.baglanti) yalnız `git` üzerinden gider — App'te çözülür
  assert.equal((genel.match(/sayfa=\{[a-z]\.baglanti\}/g) ?? []).length, 3);
  assert.match(genel, /onClick=\{\(\) => git_\(r\.kiraci!\.baglanti\)\}>Portföy<\/button>/);
});

test("sunucunun Genel bakış için gönderdiği her kimlik geçerli bir sayfaya çözülür", (t) => {
  const yol = new URL("../../../src/pvquant/services/genel_bakis_service.py", import.meta.url);
  if (!existsSync(yol)) { t.skip("arka uç kaynağı bu ortamda yok (yalnız arayüz kopyası)"); return; }
  const py = readFileSync(yol, "utf8");
  const sozluk = /^BAGLANTI = \{([^}]+)\}/m.exec(py);
  assert.ok(sozluk, "BAGLANTI sözlüğü bulunamadı");
  const gonderilen = new Set([...sozluk[1].matchAll(/: "([a-z_]+)"/g), ...py.matchAll(/"baglanti": "([a-z_]+)"/g)].map((m) => m[1]));
  assert.ok(gonderilen.size >= 7, `gönderilen kimlik ${gonderilen.size}`);
  assert.ok(gonderilen.has("portfoy"), "sunucu sözleşmesi değişmedi: kuruluş geneli satırı `portfoy` gönderir (bu yama arayüzde çözer)");
  for (const id of gonderilen) assert.notEqual(sayfaKimligi(id, KIMLIKLER), null, `sunucu «${id}» gönderiyor; arayüzde karşılığı yok (kırık düğme)`);
  // `"baglanti": <değişken>` biçiminde yazılmış bir kimlik bu taramadan kaçmasın
  assert.equal((py.match(/"baglanti": (?!")[^,}\s]/g) ?? []).length, 0, "değişkenden gelen `baglanti` var: kimlik kümesi elle denetlenmeli");
});

test("App: veriden gelen kimlik çözücüden geçer; çözülmeyen kimlikte sayfa değişmez", () => {
  assert.match(app, /const SAYFA_KIMLIKLERI: readonly SayfaId\[\] = SAYFALAR\.map\(\(s\) => s\.id\);/);
  assert.match(app, /const veridenSayfaSec = useCallback\(\(ham: string\) => \{ const s = sayfaKimligi\(ham, SAYFA_KIMLIKLERI\); if \(s\) sayfaSec\(s\); \}, \[sayfaSec\]\);/);
  assert.match(app, /<GenelBakis plantId=\{plantId\} git=\{veridenSayfaSec\} \/>/);
  assert.doesNotMatch(app, /<GenelBakis[^>]*git=\{sayfaSec\}/, "Genel bakış sayfaSec'i doğrudan almamalı");
  assert.match(app, /const sayfa = sayfaKimligi\(ham, SAYFA_KIMLIKLERI\);/, "adres çubuğundaki kimlik de çözülür (eski #portfoy yer imi)");
  // sayfaSec'in gövdesi kimliği doğrudan PARCALAR'da arar: ona yalnız geçerli kimlik ulaşmalı
  assert.match(app, /if \(PARCALAR\[s\]\.hazirMi\(\)\) gec\(\);/);
  for (const id of KIMLIKLER) assert.match(app, new RegExp(`\\b${id}: [A-Z]`), `PARCALAR'da ${id} yok`);
});
