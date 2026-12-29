/** Paket 1b (28.12.2026): #167 + #168 bağımsız çapraz denetiminin bulguları — web tarafı.
 *  (a) Sayı okuyucu sıkı biçim: baştaki sıfırlı giriş binlik sayılmaz; MW alanında üç haneli tek nokta ondalıktır; `Number()` gevşekliği
 *      («1e3», «0x10») kabul edilmez. (b) Santral değişince onay özeti sıfırlanır. (c) «Tesisin tamamını kaydet» ana «Kaydet»ten ayrı
 *      düğmedir ve onay açıkken «Kaydet» pasiftir: çift tıklama özeti atlayamaz. (d) İzleyicide alarm «Okundu» düğmesi pasif. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { gucOku, mwOku } = await import("../../src/lib/olayForm.ts");
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");

test("Paket 1b: güç alanı (kW) — geçerli Türkçe binlik, boşluklu binlik ve tek ondalık ayraç; gerisi reddedilir", () => {
  // binlik gruplaması yalnız [1-9] ile başlayan grupta
  assert.equal(gucOku("1.500"), 1500);
  assert.equal(gucOku("12.000"), 12000);
  assert.equal(gucOku("200.000"), 200000);
  assert.equal(gucOku("12.000.000"), 12000000);
  assert.equal(gucOku("1.500,5"), 1500.5);
  // baştaki sıfırlı giriş ASLA binlik değil: ondalık
  assert.equal(gucOku("0.500"), 0.5);
  assert.equal(gucOku("0.250"), 0.25);
  assert.equal(gucOku("0,5"), 0.5);
  // boşluklu binlik
  assert.equal(gucOku("1 500"), 1500);
  assert.equal(gucOku("1 500,5"), 1500.5);
  assert.equal(gucOku("12 000 000"), 12000000);
  // tek ondalık ayraçlı düz sayı
  assert.equal(gucOku("1500"), 1500);
  assert.equal(gucOku("12,5"), 12.5);
  assert.equal(gucOku("0.5"), 0.5);
  assert.equal(gucOku("1.5"), 1.5);
  assert.equal(gucOku("1.50"), 1.5);
  assert.equal(gucOku(" 2.400 "), 2400, "baştaki ve sondaki boşluk atılır");
  // boş
  assert.equal(gucOku(""), null); assert.equal(gucOku("   "), null);
  // reddedilenler: belirsiz ya da sayı olmayan biçim
  for (const kotu of ["1.5,5", "1..5,0", "1e3", "0x10", "1,5,5", "1.500.00", "01.500", "1 50", "15 00", "-5", "+5", "1,", ".5", "abc", "1.500 kW", "Infinity", "1_000"])
    assert.equal(gucOku(kotu), undefined, kotu);
});

test("Paket 1b: talimat miktarı (MW) — üç haneli tek nokta binlik değil ondalıktır", () => {
  assert.equal(mwOku("1.500"), 1.5, "1,5 MW (kW alanında aynı metin 1.500 kW'tır)");
  assert.equal(mwOku("0.250"), 0.25);
  assert.equal(mwOku("0.500"), 0.5);
  assert.equal(mwOku("5"), 5);
  assert.equal(mwOku("12,5"), 12.5);
  assert.equal(mwOku("1.5"), 1.5);
  // nokta ve virgül birlikteyse biçim nettir: binlik + ondalık
  assert.equal(mwOku("1.500,5"), 1500.5);
  assert.equal(mwOku("1 500"), 1500, "boşluklu binlik açık yazımdır");
  assert.equal(mwOku(""), null);
  for (const kotu of ["1.5,5", "1..5,0", "1e3", "0x10", "12.000.000", "abc"]) assert.equal(mwOku(kotu), undefined, kotu);
  // aynı metin, iki alan: birim farkı okuyucuda
  assert.equal(gucOku("1.500"), 1500); assert.equal(mwOku("1.500"), 1.5);
  assert.equal(gucOku("1.500", { binlikNokta: false }), 1.5);
});

test("Paket 1b: Olay kaydı — iki alan ayrı okuyucu; santral değişince onay sıfırlanır; onay düğmesi ana «Kaydet»ten ayrı", () => {
  const s = oku("../../src/features/sayfalar/Olaylar.tsx");
  assert.match(s, /const kw = gucOku\(form\.kw\);/);
  assert.match(s, /const talimatMw = mwOku\(form\.talimatMw\);/);
  assert.doesNotMatch(s, /const sayiOku = /, "tek okuyucu iki alana birden bağlı değil");
  // santral değişimi
  assert.match(s, /useEffect\(\(\) => \{ setOnay\(null\); \}, \[plantId\]\);/);
  // karar yalnız açık parametreyle onaylanır; durumdan (state) okunmaz
  assert.match(s, /const kaydet = \(onayli: boolean\) => \{/);
  assert.match(s, /onaylandi: onayli, tabanKw:/);
  assert.doesNotMatch(s, /onaylandi: onay !== null/);
  // ana düğme: her zaman «Kaydet», onay açıkken pasif; adı ve işlevi onaya göre DEĞİŞMEZ
  assert.match(s, /<button className="dugme" onClick=\{\(\) => kaydet\(false\)\} disabled=\{onay !== null\}>Kaydet<\/button>/);
  assert.doesNotMatch(s, /\{onay \? TAM_TESIS_DUGMESI : "Kaydet"\}/);
  assert.doesNotMatch(s, /onClick=\{kaydet\}/);
  // onay satırı ana düğme satırından SONRA çizilir (ana düğme yerinden oynamaz) ve kendi düğmesini taşır
  const ana = s.indexOf('onClick={() => kaydet(false)}'), onayBlok = s.indexOf('{onay && <div className="form-tam" role="alert">'), onayDugme = s.indexOf('onClick={() => kaydet(true)}');
  assert.ok(ana > 0 && onayBlok > ana && onayDugme > onayBlok, "sıra: ana düğme → onay bloğu → onay düğmesi");
  assert.equal((s.match(/kaydet\(true\)/g) ?? []).length, 1, "onaylı kayıt tek yerden");
  assert.match(s, /<button className="dugme" type="button" onClick=\{\(\) => kaydet\(true\)\}>\{TAM_TESIS_DUGMESI\}<\/button>\s*<button className="dugme" type="button" onClick=\{\(\) => setOnay\(null\)\}>Vazgeç<\/button>/);
});

test("Paket 1b: alarm «Okundu» düğmesi izleyicide pasif; kişi metni sunucudan gelir", () => {
  const k = oku("../../src/shell/Kabuk.tsx");
  assert.match(k, /import \{ IZLEYICI_IPUCU \} from "\.\.\/lib\/rol";/);
  assert.match(k, /<button className="dugme t-etiket" disabled=\{!yazabilir\} title=\{yazabilir \? undefined : IZLEYICI_IPUCU\}\s*onClick=\{\(\) => plantId && api\.alarmOkundu\(plantId, x\.id\)/);
  assert.match(k, /const yazabilir = rolum\(\) === "admin" \|\| rolum\(\) === "editor";/, "zil: atama ve okundu yalnız Editör / Yönetici");
  // KGÜP sürüm tablosu ve portföy geçmişi sunucunun gönderdiği kişiyi olduğu gibi yazar (izleyicide «ekip üyesi»); web'de maske yok
  assert.match(oku("../../src/features/sayfalar/Kgup.tsx"), /<td>\{v\.indiren \?\? "API"\}<\/td>/);
  assert.match(oku("../../src/features/sayfalar/portfoy/UyelikSozlesme.tsx"), /data-etiket="Kişi">\{g\.aktor_eposta \?\? "sistem"\}<\/td>/);
});

