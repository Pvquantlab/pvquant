// /fiyatlandirma sayfası, «Fiyatlandırma» menüsü ve başvuruya paket aktarımı (30.12.2026). Kaynak metni okunur; paket.ts'in saf
// işlevleri doğrudan çağrılır. Sayfanın dürüstlük sınırları burada sabitlenir: fiyat rakamı, pilot için süre ya da ücret sözü yok;
// sayfa ağ isteği yapmaz; seçim başvuru formuna yalnız sözlükteki değerlerle taşınır.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PAKETLER, SANTRAL_TURLERI, basvuruHedefi, capaKimligi, kapsamCoz, kapsamEtiketleri, paketAdi, paketOner } from "../../src/features/vitrin/paket.ts";
import { FIYAT_BOLUMLERI } from "../../src/features/vitrin/bolumler.ts";

const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
const sayfa = yorumsuz(oku("Fiyatlandirma.tsx"));

test("paket sözlüğü: kararlaştırılan adlar; sunucudaki sözlükle aynı kodlar ve adlar", () => {
  assert.deepEqual(PAKETLER.map(([, ad]) => ad), ["İzleme ve Tahmin", "Program ve Uzlaştırma", "Çoklu Santral ve Kurumsal", "Pilot", "Finansman ön değerlendirmesi"]);
  const servis = readFileSync(new URL("../../../src/pvquant/services/basvuru_service.py", import.meta.url), "utf8");
  const sozluk = servis.slice(servis.indexOf("PAKETLER = {"), servis.indexOf("}", servis.indexOf("PAKETLER = {")));
  for (const [kod, ad] of PAKETLER) assert.ok(sozluk.includes(`"${kod}": "${ad}"`), `sunucu sözlüğünde ${kod} → ${ad} yok`);
  assert.equal((sozluk.match(/"\w+": "/g) ?? []).length, PAKETLER.length, "sunucuda fazladan paket kodu yok");
  for (const [kod] of SANTRAL_TURLERI) assert.match(servis, new RegExp(`SANTRAL_TURLERI = \\{[^}]*"${kod}":`));
  assert.equal(paketAdi("kurumsal"), "Çoklu Santral ve Kurumsal");
});

test("başvuru adresi: seçim çapanın ardına yazılır; yalnız sözlükteki değerler geri okunur", () => {
  assert.equal(basvuruHedefi(), "/#basla");
  assert.equal(basvuruHedefi({ paket: "program", api: true }), "/#basla?paket=program&api=1");
  assert.equal(basvuruHedefi({ paket: "izleme", tur: "lisanssiz" }), "/#basla?paket=izleme&tur=lisanssiz");
  assert.deepEqual(kapsamCoz("#basla?paket=program&api=1"), { paket: "program", api: true });
  assert.deepEqual(kapsamCoz("#basla?paket=kurumsal&tur=lisansli&api=1"), { paket: "kurumsal", tur: "lisansli", api: true });
  // gidiş–dönüş: her birleşim aynen geri okunur
  for (const [paket] of PAKETLER) for (const [tur] of SANTRAL_TURLERI) for (const api of [undefined, true] as const) {
    const k = { paket, tur, ...(api ? { api } : {}) };
    assert.deepEqual(kapsamCoz(basvuruHedefi(k).slice(1)), k);
  }
  // sözlük dışı değer yok sayılır (uydurma paket adı forma ve sunucuya gitmez)
  assert.deepEqual(kapsamCoz("#basla?paket=altin&tur=hibrit&api=evet"), {});
  assert.deepEqual(kapsamCoz("#basla?paket=<script>&api=0"), {});
  assert.deepEqual(kapsamCoz("#basla?paket=Program"), {}, "kod büyük-küçük harfe duyarlı");
  assert.deepEqual(kapsamCoz("#basla"), {});
  assert.deepEqual(kapsamCoz(""), {});
  // adresin kendi sorgusu da okunur; çapadaki sorgu önceliklidir
  assert.deepEqual(kapsamCoz("#basla", "?paket=pilot"), { paket: "pilot" });
  assert.deepEqual(kapsamCoz("#basla?paket=izleme", "?paket=pilot"), { paket: "izleme" });
  assert.equal(capaKimligi("#basla?paket=program&api=1"), "basla");
  assert.equal(capaKimligi("#kvkk"), "kvkk");
  assert.deepEqual(kapsamEtiketleri({ paket: "program", api: true, tur: "lisansli" }), ["Program ve Uzlaştırma", "API erişimi", "Lisanslı santral"]);
  assert.deepEqual(kapsamEtiketleri({}), []);
});

test("paket seçici: üç yanıtın sekiz birleşimi tek öneriye gider", () => {
  for (const program of [true, false]) for (const cok of [true, false]) for (const api of [true, false]) {
    const o = paketOner(program, cok, api);
    assert.equal(o.paket, cok ? "kurumsal" : program ? "program" : "izleme", `${program}/${cok}/${api}`);
    assert.equal(o.apiDahil, cok, "API yalnız kurumsal pakette dâhil");
    assert.equal(o.api, api);
  }
});

test("fiyatlandırma sayfası: tek h1, altı çapalı bölüm, her çağrı sözlükten ve başvuru bölümüne; ağ isteği yok", () => {
  assert.equal((sayfa.match(/<h1\b/g) ?? []).length, 1);
  assert.match(sayfa, /<nav className="vt-kirinti" aria-label="Kırıntı"><a href="\/">Ana sayfa<\/a>/);
  assert.match(sayfa, /<UstCubuk onPanel=\{onPanel\} kip="fiyatlandirma" \/>\s*<BolumCubugu kip="fiyatlandirma" \/>\s*<main id="icerik">/);
  assert.match(sayfa, /<\/main>\s*<Altbilgi \/>/);
  assert.match(sayfa, /document\.title = "PVQuant — Fiyatlandırma";/);
  assert.deepEqual(FIYAT_BOLUMLERI.map(([id]) => id), ["paketler", "ek", "secici", "karsilastirma", "pilot", "fiyat-sss"]);
  for (const [id] of FIYAT_BOLUMLERI) assert.match(sayfa, new RegExp(`<section className="vt-bolum[^"]*" id="${id}" aria-labelledby="vt-`), id);
  // düğme adı tek sözlükten: sayfada «talep et» elle yazılmaz
  assert.doesNotMatch(sayfa, /talep et/i);
  assert.equal((sayfa.match(/\{CAGRI\}<Ok \/>/g) ?? []).length + (sayfa.match(/\{CAGRI_KISA\}<Ok \/>/g) ?? []).length, 7, "altı uzun adlı çağrı + tablo altındaki kısa adlı çağrı");
  // aynı adlı düğmeler ekran okuyucuda paket adıyla ayrışır
  assert.ok((sayfa.match(/aria-label=\{`\$\{CAGRI\}: /g) ?? []).length >= 3);
  assert.doesNotMatch(sayfa, /api\/client|fetch\(|XMLHttpRequest|sendBeacon|localStorage|sessionStorage/, "sayfa ağ isteği yapmaz, yanıt saklamaz");
  assert.doesNotMatch(sayfa, /<form\b|onSubmit/, "gönderim yalnız başvuru formunda");
});

test("fiyat ve pilot dürüstlüğü: rakam, para birimi, süre ve ücret sözü yok; sayılar tek kaynaktan", () => {
  for (const ad of ["Fiyatlandirma.tsx", "paket.ts"]) {
    const k = yorumsuz(oku(ad));
    assert.doesNotMatch(k, /₺|\bTL\b|\bUSD\b|\bEUR\b|[$€]\s?\d|\bKDV\b|indirim|kampanya/i, `${ad}: fiyat rakamı ya da para birimi`);
    assert.doesNotMatch(k, /ücretsiz|bedelsiz|bedava|\b\d+\s*gün(lük)?\b|\b\d+\s*(ay|hafta)\b|deneme sürümü/i, `${ad}: pilot için süre ya da ücret sözü`);
    assert.doesNotMatch(k, /mahsuplaşma (hesab|yap[ıa]l[ıi]r)|öz tüketim (hesab|optimiz)/i, `${ad}: lisanssız santral için hesap vaadi`);
    // elle yazılmış iki ve üstü basamaklı sayı yok (ufuk.ts ve rakamlar.ts'ten okunur); P50 / P90 ölçüt adıdır
    assert.doesNotMatch(k.replace(/P[59]0\b/g, "").replace(/padStart\(2, "0"\)/g, ""), /(?<![\w-])\d{2,}(?![\w-])/, `${ad}: elle yazılmış sayı`);
  }
  assert.match(sayfa, /fiyat: "Teklifle"/);
  assert.match(sayfa, /fiyat: "Görüşelim"/);
  assert.match(sayfa, /const FIYAT_ESASI = "Pakete, santral sayısına ve kurulu güce göre";/);
  assert.match(sayfa, /Mahsuplaşma, öz tüketim ve fatura hesabı yapılmaz\./, "lisanssız santralde kapsam dışı olan açıkça yazılı");
  assert.match(sayfa, /Dengesizlik taşımayan, üretim beklentisi ve doğruluk izlemek isteyen santraller için\./);
  assert.match(sayfa, /Sahada donanım kurulmaz/);
  assert.match(sayfa, /Pilotun süresi ve koşulları başvurunuzun ardından sizinle belirlenir ve teklifte yazılır\./);
  assert.match(sayfa, /Pilotun kapsamı: saatlik tahmin ve aralık, üretim programı dosyaları, doğruluk sonuçları ve temel alarm kuralları\. Uzlaştırma kalemleri, aylık dönem raporu ve API erişimi abonelik paketlerindedir\./);
  assert.match(sayfa, /indirilebilir standart belge yoktur\. Ön değerlendirme içindir; bağımsız teknik danışman raporunun yerine geçmez\./);
  assert.match(sayfa, /resmî uzlaştırma sonucunun yerine geçmez/);
  assert.match(sayfa, /Bildirim bir kez gönderilir; yeniden deneme yapılmaz\./);
  assert.match(sayfa, /düzlem içi ışınım ölçümü olan santralde hesaplanır/, "ışınım ölçümü koşulu satırda yazılı");
  assert.match(sayfa, /Ödeme ve faturalama panel dışında yürütülür|ödeme ve faturalama panel dışında yürütülür/);
});

test("paket kartları ve karşılaştırma: üç paket aynı sırayla; öne çıkan paket program; altı grup; her satır üç hücre", () => {
  const kodlar = [...sayfa.matchAll(/\{ kod: "(\w+)", etiket:/g)].map((m) => m[1]);
  assert.deepEqual(kodlar, ["izleme", "program", "kurumsal"]);
  assert.equal((sayfa.match(/one: true/g) ?? []).length, 1);
  assert.match(sayfa, /\{ kod: "program", etiket: "Önerilen · lisanslı santral", fiyat: "Teklifle", one: true,/);
  const gruplar = [...sayfa.matchAll(/^ {2}\["([^"]+)", \[$/gm)].map((m) => m[1]);
  assert.deepEqual(gruplar, ["Tahmin", "Doğruluk ve izleme", "Program", "Uzlaştırma", "Rapor ve veri", "Kuruluş"]);
  const matris = sayfa.slice(sayfa.indexOf("const MATRIS"), sayfa.indexOf("const ADIMLAR"));
  const satirlar = matris.split("\n").filter((l) => /^ {4}\[/.test(l));
  assert.ok(satirlar.length >= 24, `satır ${satirlar.length}`);
  for (const l of satirlar) assert.match(l, /, (?:true|false|[A-Z_]+|"[^"]+"|`[^`]+`), (?:true|false|[A-Z_]+|"[^"]+"|`[^`]+`), (?:true|false|[A-Z_]+|"[^"]+"|`[^`]+`)\],$/, l);
  // iç içelik: bir pakette açık olan iş üst pakette kapalı olamaz
  for (const l of satirlar) assert.doesNotMatch(l, /, true, false(, (true|false))?\],$|, true, true, false\],$/, `üst pakette eksilen satır: ${l}`);
  assert.match(matris, /\["API erişimi", null, "Eklenti", "Eklenti", "Dâhil"\]/);
  // erişilebilir tablo: başlık hücreleri kapsamlı; im yalnız görsel değil
  assert.match(sayfa, /<th scope="col">Özellik<\/th>/);
  assert.match(sayfa, /<th scope="row">\{ad\}/);
  assert.match(sayfa, /<Onay \/><span className="vt-gizli">Dâhil<\/span>/);
  assert.match(sayfa, /<span className="vt-gizli">Dâhil değil<\/span>/);
  assert.match(sayfa, /<div className="vt-matris-kap" role="region" aria-labelledby="vt-karsilastirma-baslik" tabIndex=\{0\}>/, "yana kayan tablo klavyeyle kaydırılır");
  // tablo altı: her paket sütununda fiyat esası ve o paketi taşıyan başvuru bağlantısı; düğme adı sözlükten (dar sütunda kısa ad)
  const alt = sayfa.slice(sayfa.indexOf("<tfoot>"), sayfa.indexOf("</tfoot>"));
  assert.match(alt, /<th scope="row"><a className="vt-ok-bag" href="#secici">Paket seçiciye dönün<\/a><\/th>/);
  assert.match(alt, /<span className="vt-matris__esas">\{k\.fiyat\}<\/span>\s*<a className=\{k\.one \? "vt-dugme vt-dugme--ana" : "vt-dugme vt-dugme--cizgi"\} href=\{basvuruHedefi\(\{ paket: k\.kod \}\)\}\s*aria-label=\{`\$\{CAGRI\}: \$\{paketAdi\(k\.kod\)\}`\}>\{CAGRI_KISA\}<Ok \/><\/a>/);
  assert.doesNotMatch(sayfa.slice(sayfa.indexOf("</table>"), sayfa.indexOf('id="pilot"')), /vt-dugme/, "tablonun altında ayrı genel düğme yok");
  // önerilen sütun: baştan sona ince yan çizgi; koyu zemin ve gölge yok. Değerlerde yalın ton ayrımı (hap yok)
  assert.match(sayfa, /<td key=\{KARTLAR\[i\]\.kod\} className=\{KARTLAR\[i\]\.one \? "vt-matris__one" : undefined\}>/);
  const stil = oku("vitrin.css");
  assert.match(stil, /\.vt-matris \.vt-matris__one \{ border-left: 1px solid var\(--vt-cizgi\); border-right: 1px solid var\(--vt-cizgi\); \}/);
  assert.match(stil, /\.vt-matris__dahil \{ font-weight: 600; color: var\(--vt-murekkep\); \}/);
  assert.match(stil, /\.vt-matris__kosul \{ font-weight: 400; color: var\(--vt-ikincil\); \}/);
  assert.match(sayfa, /const KOSULLU: readonly string\[\] = \["Eklenti", ISINIM, TEKLIFTE\];/);
  for (const k of stil.match(/\.vt-matris__(?:dahil|kosul|esas)[^{]*\{[^}]*\}/g)!) assert.doesNotMatch(k, /background|border-radius|box-shadow/, "değer etiketi hap değil");
});

test("paket seçici erişilebilir: yerel radyo grubu, legend'lı alan kümesi, canlı sonuç bölgesi", () => {
  assert.match(sayfa, /<fieldset key=\{kod\} className="vt-secici__soru">\s*<legend>\{soru\}<\/legend>/);
  assert.match(sayfa, /<input className="vt-secim__girdi" type="radio" name=\{`vt-secici-\$\{kod\}`\}/);
  assert.match(sayfa, /<div className="vt-secici__sonuc" role="status">/);
  assert.match(sayfa, /href=\{basvuruHedefi\(\{ paket: oneri\.paket, api: oneri\.api \? true : undefined/);
  const css = oku("vitrin.css");
  assert.match(css, /\.vt-secim__girdi:focus-visible \+ \.vt-secim__ad \{ outline: 2px solid var\(--vt-turuncu\); outline-offset: 2px; \}/);
  assert.match(css, /\.vt-secim__ad \{[^}]*min-height: 44px;/, "dokunma hedefi");
  // öne çıkan paket: üst vurgu çizgisi ve etiket; koyu zemin ya da gölge değil
  assert.match(css, /\.vt-paket--one \{ border-top-color: var\(--vt-turuncu\); \}/);
  assert.doesNotMatch(css.match(/\.vt-paket[^{]*\{[^}]*\}/g)!.join("\n"), /background: var\(--vt-murekkep\)|box-shadow/);
});

test("menü: «Fiyatlandırma» üçüncü açılır panel; iki sütun, altta sayfanın tamamı; çekmecede ve altbilgide bağlantı", () => {
  const u = yorumsuz(oku("UstCubuk.tsx"));
  assert.match(u, /export type Kip = "ana" \| "yontem" \| "fiyatlandirma";/);
  assert.match(u, /ad: "Fiyatlandırma", alt: \["Paketlerin tamamı", "\/fiyatlandirma"\], gruplar: \[/);
  const panel = u.slice(u.indexOf('ad: "Fiyatlandırma", alt:'), u.indexOf("] as const;", u.indexOf('ad: "Fiyatlandırma", alt:')));
  assert.deepEqual([...panel.matchAll(/\{ ad: "([^"]+)", ogeler:/g)].map((m) => m[1]), ["Abonelik paketleri", "Eklenti ve hizmetler"]);
  assert.deepEqual([...panel.matchAll(/\{ ad: "([^"]+)", aciklama:/g)].map((m) => m[1]),
    ["İzleme ve Tahmin", "Program ve Uzlaştırma", "Çoklu Santral ve Kurumsal", "Pilot", "API erişimi", "Finansman ön değerlendirmesi"]);
  for (const m of panel.matchAll(/hedef: "([^"]+)"/g)) assert.match(m[1], /^\/fiyatlandirma#(paketler|ek|pilot)$/);
  assert.match(u, /PANELLER\[0\], PANELLER\[1\], PANELLER\[2\], \["Türkiye piyasası", "\/yontem#para"\]/);
  assert.match(u, /\["Fiyatlandırma", "\/fiyatlandirma"\],/, "mobil çekmecede bağlantı");
  assert.match(u, /const adres = \(hedef: string\) => \(kip !== "ana" && hedef\.startsWith\("#"\) \? `\/\$\{hedef\}` : hedef\);/);
  assert.match(u, /const simdiki = \(hedef: string\) => \(kip !== "ana" && hedef === KIP_YOLU\[kip\] \? "page" : undefined\);/);
  assert.match(yorumsuz(oku("Altbilgi.tsx")), /\["Fiyatlandırma", "\/fiyatlandirma"\],/);
  assert.match(yorumsuz(oku("BolumCubugu.tsx")), /fiyatlandirma: \{ bolumler: FIYAT_BOLUMLERI, ad: "Fiyatlandırma", kunye: "\/fiyatlandirma" \}/);
});

test("yol: /fiyatlandirma özel yoldur (müşteri paneli çizilmez), kabuksuz boyanır ve taramaya açıktır", () => {
  const app = readFileSync(new URL("../../src/App.tsx", import.meta.url), "utf8");
  assert.match(app, /y === "\/yontem" \|\| y === "\/fiyatlandirma" \|\| y === "\/parola-yenile"/);
  assert.match(app, /else if \(window\.location\.pathname === "\/fiyatlandirma"\)\s*icerik = <Fiyatlandirma onPanel=\{fiyattanPanele\} \/>;/);
  // «Panele giriş»: oturum varsa kök adres (panel), yoksa geçmişe kayıt düşen giriş ekranı; sayfa zemini sınıfı taşınmaz
  assert.match(app, /const fiyattanPanele = \(\) => \{\s*if \(localStorage\.getItem\("pvq_token"\)\) \{ window\.location\.assign\("\/"\); return; \}\s*history\.pushState\(\{ pvqGorunum: "giris" \}, "", "\/"\);\s*document\.documentElement\.classList\.remove\("vt-sayfa"\);/);
  assert.match(sayfa, /<Altbilgi \/>/, "altbilgi çapaları ana sayfaya gitmeyi sürdürür");
  assert.match(sayfa, /<h1 className="vt-h1 vt-h1--sayfa">Paketler ve teklif<\/h1>/);
  assert.match(sayfa, /<h2 className="vt-h3 vt-h3--buyuk">Santralinizi ve ölçeğinizi yazın<\/h2>/);
  assert.doesNotMatch(sayfa, /<h[1-3][^>]*>[^<{]*\.<\/h[1-3]>/, "başlıklar noktasız");
  // karşılaştırma başlığı: masaüstünde bölüm çubuğunun altında yapışık, gölgesiz; mobilde yatay kaydırma sürer
  const css = oku("vitrin.css");
  assert.match(css, /\.vt-matris thead th \{ position: sticky; top: 53px; z-index: 5; background: var\(--vt-beyaz\);/);
  assert.match(css, /\.vt-altnav \{ position: sticky; top: 0; z-index: 30;/);
  assert.match(css, /\.vt-altnav__ic \{[^}]*height: 52px;/);
  assert.doesNotMatch(css.match(/^\.vt-matris-kap \{[^}]*\}/m)![0], /overflow/);
  assert.match(css, /  \.vt \.vt-matris-kap \{ overflow-x: auto; \}\n  \.vt \.vt-matris thead th \{ top: auto; z-index: auto; width: auto; \}/);
  const yapi = readFileSync(new URL("../../vite.config.ts", import.meta.url), "utf8");
  assert.equal((yapi.match(/p==="\/yontem"\|\|p==="\/fiyatlandirma"/g) ?? []).length, 2, "baş ve gövde betiği aynı kararı verir");
});

test("başvuru formu: seçim yalnız varken görünür, «Temizle» ile kalkar ve gönderime eklenir; dört alan etiketi değişmedi", () => {
  const b = yorumsuz(oku("Basvuru.tsx"));
  assert.match(b, /useState<Kapsam>\(\(\) => \(typeof window === "undefined" \? \{\} : kapsamCoz\(window\.location\.hash, window\.location\.search\)\)\)/);
  assert.match(b, /\{secili\.length > 0 && \(\s*<p className="vt-secili">\s*<span className="vt-secili__ad">Seçili kapsam<\/span>\s*<span className="vt-secili__deger">\{secili\.join\(" · "\)\}<\/span>\s*<button type="button" className="vt-secili__temizle" onClick=\{temizle\}>Temizle<\/button>/);
  assert.match(b, /\.\.\.\(secili\.length > 0 \? \{ paket: kapsam\.paket, santral_turu: kapsam\.tur, api_ihtiyaci: kapsam\.api, kaynak: "fiyatlandirma" \} : \{\}\),/, "seçim yoksa gövde eskisiyle aynı");
  assert.match(b, /window\.history\.replaceState\(null, "", /, "temizlenen seçim adresten de kalkar");
  assert.match(b, /Teklif pakete, santral sayısına ve kurulu güce \(MW\) göre hazırlanır;/);
  const istemci = readFileSync(new URL("../../src/api/client.ts", import.meta.url), "utf8");
  assert.match(istemci, /paket\?: string; santral_turu\?: string; api_ihtiyaci\?: boolean; kaynak\?: "fiyatlandirma" \}/);
  // SSS'teki fiyat esası ve pilot kapsamı sayfayla aynı dilde
  const sss = yorumsuz(oku("Sss.tsx"));
  assert.match(sss, /teklif, seçtiğiniz pakete, santral sayınıza ve santrallerinizin kurulu gücüne \(MW\) göre hazırlanır/);
  assert.match(sss, /Pilotun kapsamı: saatlik tahmin ve aralık, üretim programı dosyaları, doğruluk sonuçları ve temel alarm kuralları\. Uzlaştırma kalemleri, aylık dönem raporu ve API erişimi abonelik paketlerindedir\./);
  assert.doesNotMatch(sss, /ücretsiz|bedelsiz|\b60 gün/i);
  assert.deepEqual(yorumsuz(oku("kurumsal.ts")).match(/KUNYE[^=]*= \{\s*\}/)?.length, 1, "kurumsal bilgiler boş kalır (uydurma yok)");
});
