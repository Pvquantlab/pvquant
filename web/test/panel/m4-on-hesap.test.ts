/** K-1 (P6-20261222-V2, M4b) — «Ön hesap — kurum teyidi bekliyor» arayüzde (ON-02): tutarın yanında etiket, toplam dışı; 2026 döneminde hiçbir iz yok.
 *  Veri: test/panel/veri/m4/*.json — gerçek yerel servisin SENTETİK iki üyeli DSG için ürettiği yanıtlar (tests/test_db_m4_k1.py, PVQ_K1_KANIT_DIZINI).
 *  Bileşenler tarayıcı ve jsdom olmadan sunucu tarafında çizilir (görsel doğrulama değildir). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { ON_HESAP_ETIKETI, onHesapCumlesi, onHesapDonemi, onHesapSeridi } = await import("../../src/lib/onHesap.ts");
const { NetlesmeMaliyet } = await import("../../src/features/sayfalar/portfoy/NetlesmeMaliyet.tsx");
const { GenelBakis } = await import("../../src/features/sayfalar/portfoy/GenelBakis.tsx");

const veri = (ad: string) => JSON.parse(readFileSync(new URL(`./veri/${ad}`, import.meta.url), "utf8"));
const kaynak = (yol: string) => readFileSync(new URL("../../src/" + yol, import.meta.url), "utf8");
const metin = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const ETIKET = "Ön hesap — kurum teyidi bekliyor";

test("etiket metni sunucu sözleşmesiyle aynı ve tek yerde", () => {
  assert.equal(ON_HESAP_ETIKETI, ETIKET);
  const py = readFileSync(new URL("../../../src/pvquant/ext/turkiye/on_hesap.py", import.meta.url), "utf8");
  assert.match(py, new RegExp(`ETIKET = "${ETIKET}"`));
  for (const f of ["features/sayfalar/portfoy/GenelBakis.tsx", "features/sayfalar/portfoy/NetlesmeMaliyet.tsx", "features/sayfalar/finans/DonemSonucu.tsx", "features/sayfalar/Dogruluk.tsx"])
    assert.doesNotMatch(kaynak(f), /Ön hesap — kurum teyidi/, `${f}: etiket metni bileşende yeniden yazılmaz (lib/onHesap)`);
});

test("cümle: tutar varsa yanında etiket ve «toplama katılmadı»; tutar yoksa uydurulmaz", () => {
  const on = { durum: "on_hesap", kod: "edt_2027_teyitsiz", etiket: ETIKET, kesin_kullanim: false, donem: { bas: "2027-01-01", bit: "2027-01-03" }, tutar_tl: -1234.5 } as const;
  assert.equal(onHesapDonemi(on), "1 Oca 2027–3 Oca 2027");
  assert.equal(onHesapDonemi({ donem: { bas: "2027-01-02", bit: "2027-01-02" } }), "2 Oca 2027");
  assert.equal(onHesapCumlesi(on, "−1.235 TL"), `${ETIKET}: 1 Oca 2027–3 Oca 2027 teslim saatlerinin enerji dengesizlik tutarı −1.235 TL. Toplama katılmadı; toplam kesin değildir.`);
  const t = onHesapCumlesi(on);
  assert.match(t, /^Ön hesap — kurum teyidi bekliyor: /); assert.doesNotMatch(t, /TL/); assert.match(t, /kesin değildir/);
  assert.match(onHesapSeridi({ ...on, santral_tutar_tl: -2500, dsg: { tutarlar: { edt_dsg_tl: -2000 } } }), /Santrallerin bu saatlerdeki tutarı −2\.500 TL; toplama katılmadı\. Grup içi tutarın bu saatlere ait kısmı −2\.000 TL\./);
  assert.match(onHesapSeridi({ ...on, eski_kayit: true }), /bütünüyle ön hesap sayılır/);
});

test("Netleşme (gerçek 2027 yanıtı): şerit, etiketli dağılım; 2026 yanıtında iz yok", () => {
  const n = veri("m4/api_netlesme_2027-01-02.json");
  assert.equal(n.on_hesap.etiket, ETIKET); assert.equal(n.dagilim.etiket, ETIKET);
  const t = metin(renderToStaticMarkup(createElement(NetlesmeMaliyet, { n, tur: "dsg", donemAd: "2 Ocak 2027", anahtar: null, onAnahtar: () => {}, santralSayisi: 2 } as never)));
  assert.match(t, /Ön hesap — kurum teyidi bekliyor 2 Oca 2027 teslim saatlerinin enerji dengesizlik tutarı 2026 formülüyle hesaplandı; kesin değildir\./);
  assert.match(t, /Kapanış, kesin üye payı ve uyarı eşiği için kullanılmaz\./);
  assert.ok((t.match(/Ön hesap — kurum teyidi bekliyor/g) ?? []).length >= 2, "şerit + dağılım etiketi");
  const e = veri("m2/netlesme-2026-12-30.json");
  const t26 = metin(renderToStaticMarkup(createElement(NetlesmeMaliyet, { n: e, tur: "dsg", donemAd: "30 Aralık 2026", anahtar: null, onAnahtar: () => {}, santralSayisi: 2 } as never)));
  assert.doesNotMatch(t26, /Ön hesap/);
});

test("Genel bakış (gerçek 2027 yanıtı): şerit ve dengesizlik göstergesinde etiket", () => {
  const g = veri("m4/api_genel_2027-01-02.json");
  const t = metin(renderToStaticMarkup(createElement(GenelBakis, { g, tur: "dsg", donemAd: "2 Ocak 2027", santralSayisi: 2, git: () => {} } as never)));
  assert.match(t, /Ön hesap — kurum teyidi bekliyor 2 Oca 2027 teslim saatlerinin enerji dengesizlik tutarı/);
  assert.match(t, /Santrallerin bu saatlerdeki tutarı [−0-9.]+ TL; toplama katılmadı\./);
  assert.equal(g.finans.kesin, false);
});

test("tek santral dönem sonucu ve Doğruluk: etiket yardımcıdan, toplam dışı satır sunucudan", () => {
  const d = kaynak("features/sayfalar/finans/DonemSonucu.tsx");
  assert.match(d, /\{o\.on_hesap && <p className="fem-not" role="note">\{onHesapCumlesi\(o\.on_hesap, /);
  assert.match(d, /digerleri\.map\(\(b\) => <KalemSatiri key=\{b\.kod\} b=\{b\} \/>\)/, "toplanmayan ön hesap satırı «Toplama girmeyen kalemler» altında çizilir");
  const o = veri("m4/fem_ozet_2026-W53.json");
  const on = o.bilesenler.find((b: { kod: string }) => b.kod === "dengesizlik_on_hesap");
  assert.ok(on && on.toplanir === false && on.ad.includes(ETIKET) && o.toplam.on_hesap_haric === true && !o.toplam.giren.includes("dengesizlik_on_hesap"));
  assert.match(kaynak("features/sayfalar/Dogruluk.tsx"), /dz\.on_hesap && ` \$\{onHesapCumlesi\(dz\.on_hesap\)\}/);
  assert.match(kaynak("features/sayfalar/Dogruluk.tsx"), /\{a\.on_hesap \? " \(ön hesap\)" : ""\}/);
});
