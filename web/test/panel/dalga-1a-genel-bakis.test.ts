/** Dalga 1a-C (YH-010, kapsamlı ürün denetimi G1-B13 / G7-B18) — Genel bakış «Aylık finansal etki» bandı.
 *  1) Bağlantı dönemi taşır: «Finansal etkiyi aç» Finansal etki'yi bandın dönemiyle açar (banttaki Aralık tutarından Kasım dönemine inilmez).
 *  2) Nitelik rozeti: kaydın hesap durumu ve niteliği («kısmi hesap», «senaryo») tutarın yanında.
 *  3) «alacak / borç» kırılımı yalnız AYNI dönemin EPİAŞ bildirimi yüklüyken çizilir. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { donemAdresi, donemSorgusu, donemTuru } = await import("../../src/lib/donem.ts");

const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (yol: string) => readFileSync(kok + yol, "utf8");
const BUGUN = new Date("2026-12-27T07:00:00Z");   // 27 Aralık 2026 10:00 İstanbul

test("dönem türü kodun biçiminden okunur; tanınmayan biçim null", () => {
  assert.equal(donemTuru("2026-12"), "ay"); assert.equal(donemTuru("2026-Q4"), "ceyrek"); assert.equal(donemTuru("2026"), "yil");
  assert.equal(donemTuru("2026-W52"), "hafta"); assert.equal(donemTuru("2026-12-26"), "gun");
  for (const bozuk of ["", "aralik", "2026-13", "2026-Q5", "26-12", "2026-12-26T00:00", "2026-W5", "<script>"]) assert.equal(donemTuru(bozuk), null, bozuk);
});

test("adres sorgusundaki dönem yalnız seçicide sunulan bir dönemse kabul edilir", () => {
  assert.deepEqual(donemSorgusu("?donem=2026-12", BUGUN), { tur: "ay", kod: "2026-12" }, "süren ay (bandın dönemi)");
  assert.deepEqual(donemSorgusu("?sekme=veri&donem=2026-09", BUGUN), { tur: "ay", kod: "2026-09" }, "öbür anahtarlar okumayı bozmaz");
  assert.deepEqual(donemSorgusu("?donem=2026-Q4", BUGUN), { tur: "ceyrek", kod: "2026-Q4" });
  assert.deepEqual(donemSorgusu("?donem=2026-W51", BUGUN), { tur: "hafta", kod: "2026-W51" });
  assert.equal(donemSorgusu("", BUGUN), null, "anahtar yok"); assert.equal(donemSorgusu("?donem=", BUGUN), null, "boş değer");
  assert.equal(donemSorgusu("?donem=2025-11", BUGUN), null, "seçicide olmayan (12 aydan eski) dönem yok sayılır");
  assert.equal(donemSorgusu("?donem=2027-03", BUGUN), null, "gelecek dönem yok sayılır");
  assert.equal(donemSorgusu("?donem=aralik", BUGUN), null, "geçersiz biçim yok sayılır");
});

test("dönemi taşıyan adres: anahtar yazılır ya da silinir; öbür sorgu anahtarları ve #sayfa/santral korunur", () => {
  assert.equal(donemAdresi("/", "", "#genel/a1", "2026-12"), "/?donem=2026-12#genel/a1");
  assert.equal(donemAdresi("/", "?donem=2026-11", "#finans/a1", "2026-12"), "/?donem=2026-12#finans/a1", "eski değer ezilir");
  assert.equal(donemAdresi("/", "?donem=2026-12", "#finans/a1", null), "/#finans/a1", "silinince sorgu boş kalır");
  assert.equal(donemAdresi("/panel", "?x=1&donem=2026-12", "", null), "/panel?x=1");
});

test("Finansal etki açılışta adresteki dönemi okur, «Dönem sonucu» sekmesiyle açılır ve parametreyi bırakmaz", () => {
  const s = oku("features/sayfalar/FinansalEtki.tsx");
  assert.match(s, /const \[gelen\] = useState\(\(\) => donemSorgusu\(window\.location\.search, new Date\(\), santralTz\)\);/, "dönem bir kez, açılışta okunur");
  assert.match(s, /useState<FinansDonemTur>\(gelen\?\.tur \?\? "ay"\)/, "tür adresteki dönemden");
  assert.match(s, /useState<string>\(\(\) => gelen\?\.kod \?\? varsayilanDonem\("ay", new Date\(\), santralTz\)\)/, "dönem yoksa bugünkü varsayılan (son tam ay)");
  assert.match(s, /useState<Sekme>\(\(\) => \(gelen \? "ozet" : sekmeOku\(\)\)\)/, "dönemle gelindiğinde Dönem sonucu sekmesi; kayıtlı sekme tercihi ezilmez");
  assert.match(s, /useEffect\(\(\) => donemParametresiSil, \[\]\);/, "sayfadan çıkınca adreste dönem anahtarı kalmaz");
  assert.match(s, /const turDegis = \(t: FinansDonemTur\) => \{ donemParametresiSil\(\);/, "tür elle değişince adres seçimle çelişmez");
  assert.match(s, /onKod=\{\(k\) => \{ donemParametresiSil\(\); setKod\(k\); \}\}/, "dönem elle değişince adres seçimle çelişmez");
});

test("Genel bakış: «Finansal etkiyi aç» bağlantısı kaydın dönemini taşır", () => {
  const s = oku("features/genel/GenelBakis.tsx");
  assert.match(s, /<OkBag sayfa=\{f\.baglanti\} donem=\{fs\?\.donem_kodu\} ad="Finansal etkiyi aç" git=\{git\} \/>/, "bandın (kaydın) dönemi bağlantıya verilir");
  assert.match(s, /if \(donem\) \{ const l = window\.location; history\.replaceState\(history\.state, "", donemAdresi\(l\.pathname, l\.search, l\.hash, donem\)\); \}/, "dönem adrese sayfa geçişinden önce yazılır");
});

test("bant: tutarın niteliği (hesap durumu, senaryo) rozet olarak tutarın yanında; bölümdeki satır ve «tahmini, net» yerinde", () => {
  const s = oku("features/genel/GenelBakis.tsx");
  // rozetler kaydın kendi alanlarından: hesap durumu sözlükten (lib/durum HESAP_DURUMU), nitelik adı uçtan — bölüm başlığının altındaki satırla aynı alanlar
  assert.match(s, /function finansNiteligi\(fs: FinansSonuc\): Nitelik\[\] \{/);
  assert.match(s, /const hd = fs\.hesap_durumu \? HESAP_DURUMU\[fs\.hesap_durumu\] : undefined;/);
  assert.match(s, /metin: hd\?\.etiket \?\? fs\.hesap_durumu,/, "sözlükte olmayan durum kodu olduğu gibi yazılır (uydurma yok)");
  assert.match(s, /if \(fs\.nitelik_ad && !out\.some\(\(n\) => n\.metin\.toLocaleLowerCase\("tr-TR"\) === fs\.nitelik_ad!\.toLocaleLowerCase\("tr-TR"\)\)\) out\.push\(\{ metin: fs\.nitelik_ad \}\);/, "aynı sözcük iki kez yazılmaz");
  assert.match(s, /const fsNitelik = fs && !f\.hesaplanamiyor \? finansNiteligi\(fs\) : \[\];/, "hesaplanamıyorsa ya da kayıt yoksa rozet yok (tutar da tiredir)");
  assert.match(s, /nitelik=\{fsNitelik\.length > 0 && fsNitelik\.map\(\(n\) => <DurumEtiketi key=\{n\.metin\} ton=\{n\.ton\} title=\{n\.bilgi\}>\{n\.metin\}<\/DurumEtiketi>\)\}/, "bant hücresine rozet olarak verilir");
  assert.match(s, /<span className="gbr-tutar-satir"><span className="gbr-tutar">\{dg\}\{birim && <small> \{birim\}<\/small>\}<\/span><span className="gbr-nitelik">\{nitelik\}<\/span><\/span>/, "rozet tutarla aynı satır kabında");
  // dokunulmayanlar: bölümdeki «dönem · kısmi hesap, senaryo · saat» satırı ve banttaki «dönem · tahmini, net» satırı
  assert.match(s, /: kalemler\(donemEtiket\(fs\.donem_kodu\), \[fs\.hesap_durumu \? HESAP_DURUMU\[fs\.hesap_durumu\]\?\.etiket \?\? fs\.hesap_durumu : null, fs\.nitelik_ad\]\.filter\(Boolean\)\.join\(", "\), saatTr\(fs\.hesap_zamani\)\);/);
  assert.match(s, /`\$\{donemEtiket\(f\.son_sonuc\.donem_kodu\)\} · tahmini, net`/);
  const css = oku("features/genel/genelBakis.css");
  assert.match(css, /\.ui\.gbr \.gbr-tutar-satir \{ display: flex; flex-wrap: wrap; align-items: center; column-gap: 10px; row-gap: 2px; white-space: normal; \}/, "sığmazsa rozetler tutarın altına iner");
  assert.match(css, /\.ui\.gbr \.gbr-tutar \{ white-space: nowrap; \}/, "tutar ve birimi bölünmez");
});

test("bant: «alacak / borç» kırılımı yalnız AYNI dönemin EPİAŞ bildirimi yüklüyken çizilir", () => {
  const s = oku("features/genel/GenelBakis.tsx");
  assert.match(s, /\{!f\.hesaplanamiyor && f\.son_sonuc && f\.epias != null && f\.epias\.donem === f\.son_sonuc\.donem_kodu && f\.son_sonuc\.alacak_tl != null && f\.son_sonuc\.borc_tl != null && kalemler\(`alacak \$\{tlTr\(f\.son_sonuc\.alacak_tl\)\}`, `borç \$\{tlTr\(f\.son_sonuc\.borc_tl\)\}`\)\}<\/Olcut>/);
  assert.doesNotMatch(s, /gelir \/ kesinti|kesinti \(tahmini\)/, "bildirim yokken yerine yeni terim yazılmaz; satır çizilmez");
  // bölümdeki resmî belge satırı aynen: bildirim varsa kendi alacak / borç kırılımı, yoksa «yüklenmiş bildirim yok» ve tire
  assert.match(s, /alt=\{f\.epias && <><span>\{kalemler\(`alacak \$\{tlTr\(f\.epias\.alacak_tl\)\}`, `borç \$\{tlTr\(f\.epias\.borc_tl\)\}`\)\}<\/span>/);
});
