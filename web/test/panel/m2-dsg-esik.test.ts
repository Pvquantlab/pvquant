/** M2 (P6-20261222-V2) — DSG üye eşiği ekranda yuvarlanmaz ve kaynağıyla GERÇEK servis yanıtından çizilir (MT-208, MT-209).
 *  Veri: test/panel/veri/m2/netlesme-*.json — gerçek yerel servisin (GET /v1/portfoyler/{id}/netlesme) SENTETİK iki üyeli DSG için ürettiği yanıtlar
 *  (tests/test_db_m2_esik_ekrana.py, PVQ_M2_YANIT_YAZ=1; müşteri verisi yok). Sahte API kullanılmaz: taban kusuru yalnız gerçek yanıtta görünüyordu.
 *  Bileşen tarayıcı ve jsdom olmadan sunucu tarafında çizilir (görsel doğrulama değildir). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { oranYuzdeTr, oranTr, esikGosterimi } = await import("../../src/lib/bicim.ts");
const { NetlesmeMaliyet } = await import("../../src/features/sayfalar/portfoy/NetlesmeMaliyet.tsx");

const veri = (ad: string) => JSON.parse(readFileSync(new URL(`./veri/m2/netlesme-${ad}.json`, import.meta.url), "utf8"));
const kaynak = (yol: string) => readFileSync(new URL("../../src/" + yol, import.meta.url), "utf8");
const metin = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const ciz = (n: unknown, donemAd: string) => metin(renderToStaticMarkup(createElement(NetlesmeMaliyet, { n, tur: "dsg", donemAd, anahtar: null, onAnahtar: () => {}, santralSayisi: 2 } as never)));

test("oran gösterimi tek yardımcıda ve kayıpsız: %10, %5, %4,9 (%5,0 yok)", () => {
  assert.equal(oranYuzdeTr(0.10), "%10"); assert.equal(oranYuzdeTr(0.05), "%5"); assert.equal(oranYuzdeTr(0.049), "%4,9");
  assert.equal(oranYuzdeTr(0.0495), "%4,95"); assert.equal(oranYuzdeTr(1), "%100"); assert.equal(oranYuzdeTr(null), "—");
  assert.equal(oranTr(0.05), "0,05"); assert.equal(oranTr(0.10), "0,10"); assert.equal(oranTr(0.049), "0,049"); assert.equal(oranTr(undefined), "—");
  assert.equal(esikGosterimi(0.049, null), "%4,9"); assert.equal(esikGosterimi(null, []), null);
  assert.equal(esikGosterimi(0.049, [{ bas: "2026-12-28", bit: "2026-12-31", esik: 0.05 }, { bas: "2027-01-01", bit: "2027-01-03", esik: 0.049 }]),
    "28 Ara 2026–31 Ara 2026: %5; 1 Oca 2027–3 Oca 2027: %4,9");
});

test("eşik ekranlarında yuvarlayan kalıp kalmadı", () => {
  const n = kaynak("features/sayfalar/portfoy/NetlesmeMaliyet.tsx");
  assert.doesNotMatch(n, /yuzdeTr\((ky|k)\.esik \* 100, 0\)/, "eşik artık yuzdeTr(…, 0) ile yuvarlanmaz");
  assert.doesNotMatch(n, /2027 oranı yayımlanmadı|2027 için üye eşiği/, "oran yayımlandı; yayımlanmadı metni kalmadı");
  assert.match(kaynak("features/sayfalar/Hakkinda.tsx"), /\{oranTr\(r\.dsg_esik\)\}/, "Hakkında kural tablosu oranı kayıpsız yazar");
  assert.doesNotMatch(kaynak("features/sayfalar/Hakkinda.tsx"), /sayiMi\(r\.dsg_esik, 2\)/);
  assert.match(kaynak("features/sayfalar/Portfoyler.tsx"), /1 Ocak 2027'den %4,9 \(Karar 15046\)/);
  assert.doesNotMatch(kaynak("features/sayfalar/Portfoyler.tsx"), /2027 oranı yayımlanınca güncellenir/);
});

for (const [ad, beklenen, karar, donemAd] of [["2025-06-10", "%10", "32755", "10 Haziran 2025"], ["2026-12-30", "%5", "13869", "30 Aralık 2026"], ["2027-01-02", "%4,9", "15046", "2 Ocak 2027"]] as const) {
  test(`MT-208 gerçek yanıt ${ad}: üye eşiği ${beklenen}, kaynağıyla çizilir`, () => {
    const n = veri(ad);
    assert.ok(n.kaynak.esik != null && n.kaynak.esik_kaynak.includes(karar), "gerçek servis yanıtında eşik ve kaynak dolu");
    const t = ciz(n, donemAd);
    assert.match(t, new RegExp(`Üye eşiği ${beklenen.replace("%", "%")} [^%]*${karar}`), "Netleşmenin kaynağı: eşik + kaynak");
    assert.match(t, new RegExp(`DSG üye eşiği ${beklenen} [^%]*${karar}`), "Kullanılan kurallar: dsg.esik satırı çizildi");
    assert.equal((t.match(/DSG üye eşiği %/g) ?? []).length, 1, "DSG üye eşiği satırı bir kez (yedek satır ile sicil satırı birlikte çizilmez)");
    assert.doesNotMatch(t, /%5,0|%10,0|%4,90/);
    if (beklenen !== "%5") assert.doesNotMatch(t, /Üye eşiği %5\b/);
    assert.doesNotMatch(t, /yayımlanmadı/);
  });
}

test("MT-209 2027 dönemi: iki kural satırı — eşik belirsiz değil, formül teyit bekliyor", () => {
  const n = veri("2027-01-02"); const t = ciz(n, "2 Ocak 2027");
  assert.deepEqual(n.kurallar.map((k: { kod: string; belirsiz_2027: boolean }) => [k.kod, k.belirsiz_2027]), [["dsg.esik", false], ["edt.formul_2027", true]]);
  assert.match(t, /DSG üye eşiği %4,9 Karar 15046 \(RG 05\.12\.2026-33451\).*?alınması yorum Dengesizlik formülü \(1 Ocak 2027 sonrası\)/, "eşik satırı teyit bekliyor diye işaretlenmez (ek yok, ardından formül satırı)");
  assert.match(t, /Dengesizlik formülü \(1 Ocak 2027 sonrası\) 2026 formülüyle ön hesap .*kurum teyidi bekleniyor/);
  const o = veri("2026-12-30");
  assert.deepEqual(o.kurallar.map((k: { kod: string }) => k.kod), ["dsg.esik"], "2026 döneminde formül satırı yok");
  assert.doesNotMatch(ciz(o, "30 Aralık 2026"), /Dengesizlik formülü \(1 Ocak 2027 sonrası\)/);
});

test("MT-207 yıl sınırını geçen hafta: iki oran da tarih aralığıyla görünür", () => {
  const n = veri("2026-W53"); const t = ciz(n, "2026 53. hafta");
  assert.deepEqual(n.kaynak.esik_dilimleri.map((d: { esik: number }) => d.esik), [0.05, 0.049]);
  assert.match(t, /Üye eşiği 28 Ara 2026–31 Ara 2026: %5; 1 Oca 2027–3 Oca 2027: %4,9/);
  assert.match(t, /%4,9 Karar 13869 [^<]*; Karar 15046/, "iki dilimin kaynağı da yazılır (%5 Karar 15046'ya bağlanmaz)");
});
