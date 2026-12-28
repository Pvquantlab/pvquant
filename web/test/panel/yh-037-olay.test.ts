/** YH-037 (28.12.2026): olay kaydında güvenli varsayılanlar — web formu.
 *  Eskiden «Devre dışı güç» boşken «Kaydet» sorgusuz kaydediyor (sunucu tesisin tamamı sayıyor) ve EAK gerekçesi türün önerisiyle
 *  seçili geliyordu. Kayıt KGÜP tavanını ve EAK dosyasını besler. Sahip seçimleri: [a] kW kalır, özet MW karşılığını da yazar;
 *  [a] gerekçe açık seçim zorunlu, öneri «(önerilen)» diye işaretli, altında teyit notu. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { GEREKCE_TEYIT_NOTU, SORUMLULUK_SUTUNU, TAM_TESIS_DUGMESI, GEREKCE_SECIN, kwMw, tamTesisOzeti, gerekceSecenekleri, kayitKarari, gucOku } = await import("../../src/lib/olayForm.ts");
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const sayfa = oku("../../src/features/sayfalar/Olaylar.tsx");
const GEREKCELER = [{ kod: "kaynak_yetersizligi", etiket: "kaynak yetersizliği" }, { kod: "iklim_verim", etiket: "iklim / verim" }, { kod: "mucbir", etiket: "mücbir sebep" },
  { kod: "dissal", etiket: "dışsal" }, { kod: "guvenlik", etiket: "güvenlik" }];

test("YH-037: kW ↔ MW özeti Türkçe ayraçlarla; MW yazılan kW'tan türetilir", () => {
  assert.equal(kwMw(200000), "200.000 kW (200 MW)");
  assert.equal(kwMw(1500), "1.500 kW (1,5 MW)");
  assert.equal(kwMw(12500.4), "12.500 kW (12,5 MW)");
  assert.equal(kwMw(2.4), "2 kW (0,002 MW)");
  assert.equal(kwMw(1234567), "1.234.567 kW (1.234,567 MW)");
});

test("YH-037: boş güç özeti neyin sayılacağını ve neyi etkilediğini söyler; taban bilinmiyorsa sayı uydurmaz", () => {
  const m = tamTesisOzeti(200000);
  assert.equal(m, "Devre dışı güç girilmedi: tesisin tamamı devre dışı sayılacak (bugünkü verilebilir güç 200.000 kW (200 MW)). O saatlerde program tavanı ve EAK tümüyle düşer. Olay kısmiyse devre dışı gücü yazın.");
  for (const bos of [null, undefined, 0]) { const b = tamTesisOzeti(bos); assert.match(b, /^Devre dışı güç girilmedi: tesisin tamamı devre dışı sayılacak\. /); assert.doesNotMatch(b, /kW|MW/); }
});

test("YH-037: gerekçe seçici boş «seçin» ile açılır; türün önerisi işaretlidir ama seçili gelmez", () => {
  const s = gerekceSecenekleri(GEREKCELER, "kaynak_yetersizligi");
  assert.deepEqual(s[0], { kod: "", etiket: GEREKCE_SECIN });
  assert.equal(s.length, 6);
  assert.equal(s.find((x: { kod: string }) => x.kod === "kaynak_yetersizligi").etiket, "kaynak yetersizliği (önerilen)");
  assert.equal(s.filter((x: { etiket: string }) => /önerilen/.test(x.etiket)).length, 1);
  assert.equal(gerekceSecenekleri(GEREKCELER, null).filter((x: { etiket: string }) => /önerilen/.test(x.etiket)).length, 0);
  assert.equal(GEREKCE_TEYIT_NOTU, "Önerilen eşleme TPYS şablonuyla teyit bekliyor.");
});

test("YH-037: «Kaydet» kararı — gerekçe yoksa hata, güç boşsa önce onay, ikinci tıklamada gönder", () => {
  const taban = 200000;
  // kapasiteyi düşüren tür, gerekçe seçilmedi → gönderilmez
  assert.deepEqual(kayitKarari({ kapasiteyiDusurur: true, kwBos: false, gerekce: "", onaylandi: false, tabanKw: taban }).tur, "hata");
  assert.match(kayitKarari({ kapasiteyiDusurur: true, kwBos: true, gerekce: "", onaylandi: true, tabanKw: taban }).metin, /gerekçeyi seçin/);
  // gerekçe var, güç boş → ilk tıklama onay ister
  const ilk = kayitKarari({ kapasiteyiDusurur: true, kwBos: true, gerekce: "kaynak_yetersizligi", onaylandi: false, tabanKw: taban });
  assert.equal(ilk.tur, "onay"); assert.match(ilk.metin, /200\.000 kW \(200 MW\)/);
  // ikinci tıklama (onay gösterildi) → gönder
  assert.deepEqual(kayitKarari({ kapasiteyiDusurur: true, kwBos: true, gerekce: "kaynak_yetersizligi", onaylandi: true, tabanKw: taban }), { tur: "gonder" });
  // güç yazıldıysa onay gerekmez
  assert.deepEqual(kayitKarari({ kapasiteyiDusurur: true, kwBos: false, gerekce: "dissal", onaylandi: false, tabanKw: taban }), { tur: "gonder" });
  // kapasiteyi düşürmeyen tür (talimat, uzaktan açma): ne gerekçe ne onay
  assert.deepEqual(kayitKarari({ kapasiteyiDusurur: false, kwBos: true, gerekce: "", onaylandi: false, tabanKw: taban }), { tur: "gonder" });
});

test("YH-037: form kurallara bağlı — öneri seçili gelmez, onay satırı ve düğme adı, sütun adı; sunucuya giden alanlar aynı", () => {
  assert.match(sayfa, /import \{ GEREKCE_TEYIT_NOTU, SORUMLULUK_SUTUNU, TAM_TESIS_DUGMESI, gerekceSecenekleri, gucOku, kayitKarari, mwOku \} from "\.\.\/\.\.\/lib\/olayForm";/);
  // eski sessiz varsayılanlar yok
  assert.doesNotMatch(sayfa, /value=\{form\.gerekce \|\| kural\.gerekce/, "gerekçe önerisi seçili gelmez");
  assert.doesNotMatch(sayfa, /gerekce: k\?\.gerekce \?\? ""/, "tür değişince öneri forma yazılmaz");
  assert.match(sayfa, /setOnay\(null\); setForm\(\{ \.\.\.form, tur: e\.target\.value as OlayTur, gerekce: "" \}\)/);
  assert.match(sayfa, /<Secici className="girdi" value=\{form\.gerekce\} onChange=/);
  assert.match(sayfa, /gerekceSecenekleri\(o\.gerekceler, kural\.gerekce\)\.map/);
  assert.match(sayfa, /\{kural\?\.eak_dusur && <p className="form-tam form-not">EAK gerekçesi: \{GEREKCE_TEYIT_NOTU\}<\/p>\}/, "teyit notu alanların altında, yalnız kapasiteyi düşüren türde");
  // karar sırası: mevcut doğrulamalardan sonra, gönderimden önce
  const kaydet = sayfa.slice(sayfa.indexOf("const kaydet = (onayli: boolean) => {"), sayfa.indexOf("const bildirimGeldi"));
  assert.match(kaydet, /const karar = kayitKarari\(\{ kapasiteyiDusurur: !!kural\?\.eak_dusur, kwBos: kw === null, gerekce: form\.gerekce, onaylandi: onayli, tabanKw: o\?\.eak_bugun\.taban_kw \}\);/);
  assert.match(kaydet, /if \(karar\.tur === "hata"\) \{ setMesaj\(\{ metin: karar\.metin, ton: "hata" \}\); return; \}\s*if \(karar\.tur === "onay"\) \{ setOnay\(karar\.metin\); return; \}/);
  assert.ok(kaydet.indexOf("kayitKarari(") < kaydet.indexOf("api.olayEkle("), "onay, gönderimden önce");
  assert.match(kaydet, /etkilenen_kw: kw,/); assert.match(kaydet, /eak_gerekcesi: kural\?\.eak_dusur \? \(form\.gerekce \|\| null\) : null/);
  // güç değişince onay düşer; onay satırı ve düğmeler
  assert.match(sayfa, /onChange=\{\(e\) => \{ setOnay\(null\); setForm\(\{ \.\.\.form, kw: e\.target\.value \}\); \}\}/);
  // Paket 1b (çapraz denetim, 28.12.2026): onay ana düğmeden AYRI — ayrıntısı paket1b-capraz-duzeltme.test.ts
  assert.match(sayfa, /<button className="dugme" onClick=\{\(\) => kaydet\(false\)\} disabled=\{onay !== null\}>Kaydet<\/button>/);
  assert.match(sayfa, /<button className="dugme" type="button" onClick=\{\(\) => kaydet\(true\)\}>\{TAM_TESIS_DUGMESI\}<\/button>/);
  assert.match(sayfa, /<button className="dugme" type="button" onClick=\{\(\) => setOnay\(null\)\}>Vazgeç<\/button>/);
  assert.equal(TAM_TESIS_DUGMESI, "Tesisin tamamını kaydet");
  // sütun adı
  assert.equal(SORUMLULUK_SUTUNU, "Sorumluluk dışı (hesaptan çıkarılır)");
  assert.match(sayfa, /<th title="[^"]*">\{SORUMLULUK_SUTUNU\}<\/th>/);
  assert.doesNotMatch(sayfa, /Kullanılabilirlikten düşülür/);
  // tür tablosu: gerekçe artık «varsayılan» değil «önerilen»
  assert.match(sayfa, /<th style=\{sol\} title="[^"]*teyit bekliyor\.">EAK gerekçesi \(önerilen\)<\/th>/);
  assert.doesNotMatch(sayfa, /EAK gerekçesi \(varsayılan\)/);
});

test("YH-037: güç alanı Türkçe okunur — alanın kendi örneği «1.500» 1.500 kW'tır (eskiden 1,5 kW kaydediliyordu)", () => {
  assert.equal(gucOku("1.500"), 1500);
  assert.equal(gucOku(" 2.400 "), 2400);
  assert.equal(gucOku("12.000.000"), 12000000);
  assert.equal(gucOku("1.500,5"), 1500.5);
  assert.equal(gucOku("1500"), 1500);
  assert.equal(gucOku("1,5"), 1.5);
  assert.equal(gucOku("1.5"), 1.5, "üçlü grup değilse nokta ondalıktır");
  assert.equal(gucOku("0,5"), 0.5);
  assert.equal(gucOku(""), null); assert.equal(gucOku("   "), null);
  assert.equal(gucOku("abc"), undefined); assert.equal(gucOku("1.50.0"), undefined);
  // sayfa yerel okuyucu yerine bunu kullanır (güç ve talimat miktarı)
  assert.match(sayfa, /const kw = gucOku\(form\.kw\);/); assert.match(sayfa, /const talimatMw = mwOku\(form\.talimatMw\);/);   // Paket 1b: MW alanı ayrı okuyucu
  assert.doesNotMatch(sayfa, /Number\(x\.includes\(","\)/);
  assert.match(sayfa, /placeholder="ör\. 1\.500" value=\{form\.kw\}/);
});
