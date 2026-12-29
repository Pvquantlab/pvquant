// Canlı grafik bileşenleri (grafikler/*.tsx): GERÇEK bileşenler Node'da çizilir (tarayıcı ve jsdom yok).
// Oynatma durumu dışarıdan verilerek %25 / %65 / %100 kareleri, tarama, duraklatma ve hareket azaltma hâlleri sınanır;
// hero konsolunun sunucu karesi (derlemede HTML'e dökülen kabuk) eksiksiz görünümdür.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { Tuval, ORNEK, TEMSILI_NOT } = await import("../../src/features/vitrin/grafikler/Tuval.tsx");
const { HeroKonsol } = await import("../../src/features/vitrin/grafikler/HeroKonsol.tsx");
const { TahminGorsel, ProgramGorsel, SapmaGorsel, RaporGorsel } = await import("../../src/features/vitrin/UrunGorselleri.tsx");
const { programModeli, sapmaModeli, tahminModeli } = await import("../../src/features/vitrin/grafikler/gorunum.ts");
const { TAM_DURUM } = await import("../../src/features/vitrin/grafikler/oynatma.ts");
const { BUGUN, gunVerisi, teslimGunu, uzlastirmaGunu } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");
const { aralik, puan, yuzde1 } = await import("../../src/features/vitrin/grafikler/bicim.ts");

type Durum = typeof TAM_DURUM;
type Model = ReturnType<typeof tahminModeli> | ReturnType<typeof programModeli> | ReturnType<typeof sapmaModeli>;
const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const ciz = (model: Model, durum: Partial<Durum> = {}, kimlik = "t") =>
  renderToStaticMarkup(createElement(Tuval, { model, kimlik, canli: { durum: { ...TAM_DURUM, ...durum }, alan: { current: null }, dugme() {}, sifirla() {}, olaylar: {} } as never }));
const akista = (oran: number): Partial<Durum> => ({ evre: "akis", akis: oran, ilerleme: oran, nabiz: 0.3 });
const say = (html: string, parca: string) => html.split(parca).length - 1;
/** Etiketsiz düz metin; bütün boşluklar (bölünmez boşluk dâhil) tek boşluğa iner. */
const duz = (s: string) => s.replace(/\s+/g, " ");
const metin = (html: string) => duz(html.replace(/<[^>]+>/g, " "));
const kirpma = (html: string) => Number(/<clipPath[^>]*><rect[^>]* width="([\d.]+)"/.exec(html)?.[1]);

test("telemetri şeridi: etkin saat + canlı değerler solda, «Örnek santral görünümü» ve Duraklat / Oynat sağda", () => {
  const html = ciz(tahminModeli("hafta"));
  const d = gunVerisi(BUGUN)[12];
  assert.match(html, /<p class="vt-tel__zaman"><b>Çar 12:00<\/b><span class="vt-tel__simdi">şimdi<\/span><\/p>/);
  assert.match(html, new RegExp(`<span class="vt-tel__cip">${ORNEK}</span>`));
  assert.equal(ORNEK, "Örnek santral görünümü");
  assert.match(html, /<button type="button" class="vt-oynat" aria-label="Akışı duraklat">.*<span class="vt-oynat__ad">Duraklat<\/span><\/button>/);
  const olcumler = [...html.matchAll(/<dt><i class="vt-tim vt-tim--(\w+)" aria-hidden="true"><\/i>([^<]+)<\/dt><dd>([^<]+)<\/dd>/g)].map((m) => [m[1], m[2], m[3]]);
  assert.deepEqual(olcumler, [["gercek", "Gerçekleşen", yuzde1(d.gercek as number)], ["tahmin", "Tahmin", yuzde1(d.tahmin)], ["bant", "Aralık", aralik(d.kotumser, d.iyimser)]]);
  // duraklatılmış: düğme «Oynat»; hareket azaltmada düğme hiç çizilmez (oynatılacak canlandırma yok)
  assert.match(ciz(tahminModeli("hafta"), { oynuyor: false }), /aria-label="Akışı oynat">.*<span class="vt-oynat__ad">Oynat<\/span>/);
  assert.doesNotMatch(ciz(tahminModeli("hafta"), { hareket: false, oynuyor: false }), /vt-oynat/);
  assert.doesNotMatch(html, / style="/, "satır içi stil yok");
});

test("erişilebilirlik: çizim alanı klavyeyle gezilen bir kaydırıcıdır; etkin saatin değerleri ekran okuyucuya okunur", () => {
  const m = tahminModeli("goreli");
  const html = ciz(m, { imlec: m.simdi + 26 });
  const alan = /<div class="vt-cizim__alan"[^>]*>/.exec(html)?.[0] ?? "";
  assert.match(alan, /role="slider" tabindex="0" aria-orientation="horizontal"/);
  assert.match(alan, /aria-label="Saatlik tahmin ve aralık grafiği\.[^"]*ok tuşlarını kullanın\. Temsili gündür; gerçek santral verisi değildir\."/);
  assert.match(alan, new RegExp(`aria-valuemin="0" aria-valuemax="${m.adet - 1}" aria-valuenow="${m.simdi + 26}"`));
  const o = m.okuma(m.simdi + 26);
  assert.ok(alan.includes(`aria-valuetext="${o.sesli}"`), alan);
  assert.match(o.sesli, /^Yarın 14:00: Gerçekleşen henüz yok; Tahmin %[\d,]+; Aralık %[\d,]+–%[\d,]+\.$/);
  // süs katmanları yardımcı teknolojiden gizli: SVG, eksen yazıları
  assert.match(html, /<svg class="vt-cizim__svg" viewBox="0 0 1000 300" preserveAspectRatio="none" aria-hidden="true" focusable="false">/);
  assert.match(html, /<div class="vt-xeksen vt-xeksen--4" aria-hidden="true"><span>Dün<\/span><span>Bugün<\/span><span>Yarın<\/span><span>\+2\. gün<\/span><\/div>/);
  for (const m2 of [programModeli(), sapmaModeli()]) assert.match(ciz(m2), /role="slider"[^>]*aria-label="[^"]+ ok tuşlarını kullanın\. Temsili gündür/);
});

test("saatlik tahmin kareleri: %25'te yalnız gerçekleşen akar, %65'te «Şimdi» geçilmiş ve mavi uç parlar, %100'de nabız «Şimdi»de", () => {
  const m = tahminModeli("hafta");
  const k25 = ciz(m, akista(0.25)), k65 = ciz(m, akista(0.65)), k100 = ciz(m);
  assert.deepEqual([kirpma(k25), kirpma(k65), kirpma(k100)], [250, 650, 1000], "çizim soldan sağa kırpma genişliğiyle açılır");
  // %25: «Şimdi» (%50) henüz geçilmedi → uç amber, şimdi noktası yok
  assert.equal(say(k25, 'class="vt-nokta vt-nokta--gercek"'), 1);
  assert.equal(say(k25, "vt-nokta--simdi"), 0);
  assert.equal(say(k25, "vt-nokta--tahmin"), 0);
  // %65: uç mavi ve parlıyor (hale), şimdi noktası yerinde
  assert.equal(say(k65, 'class="vt-nokta vt-nokta--tahmin"'), 1);
  assert.equal(say(k65, 'class="vt-hale vt-hale--tahmin"'), 1);
  assert.equal(say(k65, 'class="vt-nokta vt-nokta--simdi"'), 1);
  assert.equal(say(k65, "vt-nokta--gercek"), 0);
  // %100: uç noktası kalkar, nabız «Şimdi» noktasına geçer
  assert.equal(say(k100, "vt-nokta--tahmin") + say(k100, "vt-nokta--gercek"), 0);
  assert.equal(say(k100, 'class="vt-hale vt-hale--simdi"'), 1);
  // seri sırası ve renk sınıfları: aralık ve tahmin mavi ailesi, gerçekleşen amber; her seri bir kez
  for (const html of [k25, k65, k100]) {
    for (const s of ["vt-iz--isik", "vt-iz--bant", "vt-iz--tahmin", "vt-iz--gercek", "vt-simdi-cizgi"]) assert.equal(say(html, `${s}"`), 1, s);
    assert.match(html, /<span class="vt-simdi vt-simdi--hafta">Şimdi<\/span>/);
    assert.match(html, /<b>Çar 12:00<\/b>/, "akış sırasında şerit «Şimdi»de durur");
    assert.doesNotMatch(html, /NaN|undefined|Infinity/);
  }
  // duraklatılmış karede nabız durur
  assert.equal(say(ciz(m, { oynuyor: false }), "vt-hale"), 0);
});

test("tarama: imleç çizgisi ve vurgulu noktalar etkin saatte; şerit o saatin değerlerine geçer", () => {
  const m = tahminModeli("hafta");
  const gelecek = ciz(m, { imlec: m.simdi + 26 }), gecmis = ciz(m, { imlec: m.simdi - 23 });
  assert.equal(say(gelecek, 'class="vt-imlec"'), 1);
  assert.match(gelecek, /<b>Per 14:00<\/b>/);
  assert.doesNotMatch(gelecek, /vt-tel__simdi/);
  assert.deepEqual([say(gelecek, 'class="vt-nokta vt-nokta--tahmin"'), say(gelecek, 'class="vt-nokta vt-nokta--bant"'), say(gelecek, 'class="vt-nokta vt-nokta--gercek"')], [1, 2, 0], "gelecekte tahmin + aralığın iki sınırı");
  assert.match(gecmis, /<b>Sal 13:00<\/b>/);
  assert.deepEqual([say(gecmis, 'class="vt-nokta vt-nokta--gercek"'), say(gecmis, "vt-nokta--tahmin"), say(gecmis, "vt-nokta--bant")], [1, 0, 0], "geçmişte yalnız gerçekleşen");
  assert.equal(say(ciz(m), "vt-imlec"), 0);
});

test("üretim programı kareleri: saat saat boyanır; şerit boyanan saati izler, bekleyince tepe saatinde durur", () => {
  const m = programModeli();
  const gun = teslimGunu();
  const k25 = ciz(m, akista(0.25)), k65 = ciz(m, akista(0.65)), k100 = ciz(m);
  assert.deepEqual([kirpma(k25), kirpma(k65), kirpma(k100)], [250, 650, 1000]);
  assert.match(k25, /<b>Yarın 06:00<\/b>/);
  assert.match(k65, /<b>Yarın 15:00<\/b>/);
  assert.match(k100, /<b>Yarın 12:00<\/b>/);
  assert.ok(metin(k100).includes(`Program ${yuzde1(gun[12].program)} Kötümser–iyimser ${aralik(gun[12].kotumser, gun[12].iyimser)} EAK %90,0`), metin(k100));
  for (const html of [k25, k65, k100]) {
    for (const s of ["vt-aktif", "vt-sinir", "vt-iz--bant", "vt-iz--basamak"]) assert.equal(say(html, `${s}"`), 1, s);
    assert.match(html, /<span class="vt-sinir-et vt-y--90">EAK<\/span>/);
    assert.match(html, /<div class="vt-xeksen vt-xeksen--4" aria-hidden="true"><span>00:00<\/span><span>06:00<\/span><span>12:00<\/span><span>18:00<\/span><\/div>/);
  }
  // etkin saat vurgusu yalnız boyanmış saatte ve üretim varken çizilir (gece saatinde boş vurgu yok)
  assert.equal(say(k100, "vt-iz--secili"), 1);
  assert.equal(say(ciz(m, akista(0.3)), "vt-iz--secili"), 0, "boyanmakta olan saat henüz vurgulanmaz");
  assert.equal(say(ciz(m, { imlec: 2 }), "vt-iz--secili"), 0);
  assert.match(ciz(m, { imlec: 9 }), /<b>Yarın 09:00<\/b>/);
});

test("program ve gerçekleşen kareleri: sütunlar soldan sağa dolar; eksik ve fazla üretim parçaları yalnız farklı saatlerde", () => {
  const m = sapmaModeli();
  const gun = uzlastirmaGunu();
  const dolu = gun.filter((s) => s.program > 0 || s.gercek > 0).length;
  const k0 = ciz(m, akista(0)), k25 = ciz(m, akista(0.25)), k65 = ciz(m, akista(0.65)), k100 = ciz(m);
  const govde = (html: string) => say(html, 'class="vt-sutun"');
  assert.equal(govde(k0), 0, "akış boş tuvalden başlar");
  assert.ok(govde(k25) > 0 && govde(k25) < govde(k65) && govde(k65) <= dolu, `${govde(k25)} < ${govde(k65)} ≤ ${dolu}`);
  assert.equal(govde(k100), dolu);
  assert.equal(say(k100, 'class="vt-hedef"'), dolu, "her dolu saatte yatay program çizgisi");
  assert.deepEqual([say(k100, 'class="vt-sutun vt-sutun--eksik"'), say(k100, 'class="vt-sutun vt-sutun--fazla"')], [2, 2]);
  for (const h of k100.matchAll(/<path class="vt-hedef" d="([^"]+)"/g)) assert.match(h[1], /^M[\d.]+,[\d.]+ H[\d.]+$/, "program çizgisi yalnız yatay: dikey bağlantı yok, çizgiler üst üste binmez");
  assert.doesNotMatch(k100, /<line|<polyline/);
  // bekleme: şerit en büyük eksik üretim saatinde; fark çerçevesi o sütunda
  const s12 = gun.find((s) => s.saat === 12)!;
  assert.match(k100, /<b>Dün 12:00<\/b>/);
  assert.ok(metin(k100).includes(`Gerçekleşen ${yuzde1(s12.gercek)} Program ${yuzde1(s12.program)} Eksik üretim ${duz(puan(s12.fark))}`), metin(k100));
  assert.equal(say(k100, 'class="vt-fark-cerceve"'), 1);
  // tarama: fazla üretim saatinde ad ve renk değişir; farksız saatte çerçeve çizilmez
  const fazla = ciz(m, { imlec: gun.findIndex((s) => s.saat === 14) });
  assert.match(fazla, /<i class="vt-tim vt-tim--fazla" aria-hidden="true"><\/i>Fazla üretim<\/dt><dd>\+[\d,]+\u00A0puan<\/dd>/);
  assert.equal(say(fazla, "vt-fark-cerceve"), 1);
  const esit = ciz(m, { imlec: gun.findIndex((s) => s.saat === 9) });
  assert.match(esit, /<i class="vt-tim vt-tim--notr" aria-hidden="true"><\/i>Fark<\/dt><dd>0,0\u00A0puan<\/dd>/);
  assert.equal(say(esit, "vt-fark-cerceve"), 0);
  // eksen: üç saatte bir etiket, sütunların ortasında
  assert.deepEqual([...k100.matchAll(/<span class="vt-kol--(\d+)">(\d\d:00)<\/span>/g)].map((x) => `${x[1]}:${x[2]}`), ["2:06:00", "5:09:00", "8:12:00", "11:15:00", "14:18:00"]);
});

test("hero konsolu: üç sekme (sekme listesi), ilk kare birinci sekmenin eksiksiz görünümü; temsili veri notu", () => {
  const html = renderToStaticMarkup(createElement(HeroKonsol));
  assert.match(html, /^<figure class="vt-konsol"><div class="vt-sekmeler" role="tablist" aria-label="Örnek santral görünümleri">/);
  const sekmeler = [...html.matchAll(/<button type="button" role="tab" id="(vt-sekme-\w+)" class="vt-sekme" aria-selected="(true|false)" aria-controls="vt-konsol-pano" tabindex="(-?\d)"><span class="vt-sekme__uzun">([^<]+)<\/span><span class="vt-sekme__kisa">([^<]+)<\/span><\/button>/g)].map((m) => m.slice(1));
  assert.deepEqual(sekmeler, [
    ["vt-sekme-tahmin", "true", "0", "Saatlik tahmin", "Tahmin"],
    ["vt-sekme-program", "false", "-1", "Üretim programı (KGÜP)", "KGÜP"],
    ["vt-sekme-sapma", "false", "-1", "Program ve gerçekleşen", "Uzlaştırma"],
  ]);
  assert.match(html, /<div class="vt-konsol__pano" role="tabpanel" id="vt-konsol-pano" aria-labelledby="vt-sekme-tahmin">/);
  assert.equal(kirpma(html), 1000, "sunucu karesi eksiksiz: kabuk ile React'in ilk karesi aynı");
  assert.match(html, /<b>Çar 12:00<\/b><span class="vt-tel__simdi">şimdi<\/span>/);
  assert.match(html, /<div class="vt-xeksen vt-xeksen--5" aria-hidden="true"><span>Pzt<\/span><span>Sal<\/span><span>Çar<\/span><span>Per<\/span><span>Cum<\/span><\/div>/);
  assert.equal(say(html, ORNEK), 1);
  assert.match(html, new RegExp(`<figcaption class="vt-konsol__not">Saatlik değerler, kurulu güce oran\\. ${TEMSILI_NOT.replace(".", "\\.")}</figcaption></figure>$`));
  assert.equal(TEMSILI_NOT, "Temsili gündür; gerçek santral verisi değildir.");
  // sekme mantığı: tıklama kilitler ve sıfırlar, klavye okları sekme değiştirir, döngü sonu kuralı tek kaynaktan
  const kod = oku("grafikler/HeroKonsol.tsx");
  assert.match(kod, /onClick=\{\(\) => sec\(i, true\)\}/);
  assert.match(kod, /if \(kullanici\) durumu\.current\.sabitlendi = true;/);
  assert.match(kod, /canli\.sifirla\(m\.adet, m\.odak, m\.sayfa\);/, "sekme değişince akış sıfırdan başlar");
  assert.match(kod, /sonrakiSekme\(durumu\.current\.secili, SEKMELER\.length, durumu\.current\.sabitlendi, tur\)/);
  assert.match(kod, /e\.key === "ArrowRight" \? \(secili \+ 1\) % n : e\.key === "ArrowLeft" \? \(secili \+ n - 1\) % n : e\.key === "Home" \? 0 : e\.key === "End" \? n - 1 : -1/);
  assert.match(kod, /baslangic: "bekleme"/);
  assert.match(kod, /<figure className="vt-konsol" onFocusCapture=\{klavyeOdagi\}>/);
  assert.match(kod, /if \(e\.target\.matches\(":focus-visible"\)\) durumu\.current\.sabitlendi = true;/, "klavye odağı konsoldayken sekme kendiliğinden dönmez");
});

test("ürün panoları: her panoda «Örnek santral görünümü» ve temsili veri notu; tablo ve kalem kartları ortak veriyle tutarlı", () => {
  const tahmin = renderToStaticMarkup(createElement(TahminGorsel)), program = renderToStaticMarkup(createElement(ProgramGorsel));
  const sapma = renderToStaticMarkup(createElement(SapmaGorsel)), rapor = renderToStaticMarkup(createElement(RaporGorsel));
  for (const [ad, html] of [["tahmin", tahmin], ["program", program], ["sapma", sapma]] as const) {
    assert.match(html, /^<figure class="vt-pano"><div class="vt-pano__ust"><p class="vt-pano__ad">/, ad);
    assert.equal(say(html, ORNEK), 1, `${ad}: etiket bir kez`);
    assert.match(html, /<figcaption class="vt-pano__not">Temsili gündür; gerçek santral verisi değildir\.<\/figcaption><\/figure>$/, ad);
    assert.equal(say(html, 'class="vt-tuval"'), 1, ad);
    assert.equal(kirpma(html) || 1000, 1000, `${ad}: sunucu karesi eksiksiz`);
    assert.doesNotMatch(html, / style="|NaN|undefined/, ad);
  }
  assert.equal(say(rapor, ORNEK), 1);
  assert.equal(say(rapor, "vt-tuval"), 0, "dönem raporu panosu açık kalır");
  // başlıklar ve künye: tarih yok (temsili gün), birim yazılı
  assert.match(tahmin, /<p class="vt-pano__ad">Saatlik tahmin ve aralık<\/p><p class="vt-pano__alt">Dört günlük akış · saatlik · kurulu güce oran, %<\/p>/);
  assert.match(program, /<p class="vt-pano__ad">Üretim programı \(KGÜP\)<\/p><p class="vt-pano__alt">Yarın · teslim günü · saatlik · kurulu güce oran, %<\/p>/);
  assert.match(sapma, /<p class="vt-pano__ad">Program ve gerçekleşen<\/p><p class="vt-pano__alt">Dün · temsili gün · saatlik · kurulu güce oran, %<\/p>/);
  for (const html of [tahmin, program, sapma, rapor]) assert.doesNotMatch(metin(html), /\b20\d\d\b|\d\d\.\d\d\.\d{4}/, "tarihli ölçüm izlenimi yok");
  // özet tablosu: etkin saatin çevresindeki üç saat, grafikle aynı veriden; etkin satır vurgulu
  const bugun = gunVerisi(BUGUN);
  const satirlar = [...tahmin.matchAll(/<tr(?: class="(vt-seri__etkin)")?><th scope="row">([^<]+)<\/th><td>([^<]+)<\/td><td class="vt-seri__ana">([^<]+)<\/td><td>([^<]+)<\/td><\/tr>/g)].map((m) => m.slice(1));
  assert.deepEqual(satirlar, [11, 12, 13].map((s) => [s === 12 ? "vt-seri__etkin" : undefined, `Bugün ${s}:00`, yuzde1(bugun[s].kotumser), yuzde1(bugun[s].tahmin), yuzde1(bugun[s].iyimser)]));
  assert.match(tahmin, /<span class="vt-simdi vt-simdi--goreli">Şimdi<\/span>/);
  // program panosu: dosya kartları korunur
  assert.match(program, /<b>KGÜP dosyası<\/b>saatlik TPYS CSV şablonu/);
  assert.match(program, /<b>EAK dosyası<\/b>verilebilecek en yüksek güç, CSV/);
  // uzlaştırma panosu: bekleme saatinde (12:00, eksik üretim) iki kalem kartı da vurgulu; lejant iki yönü adlandırır
  assert.equal(say(sapma, 'class="vt-kalem vt-kalem--etkin"'), 2);
  assert.match(sapma, /<dt>EDT<\/dt><dd>Enerji dengesizlik tutarı/);
  assert.match(sapma, /<dt>KÜPST<\/dt><dd>KGÜP sapma tutarı/);
  assert.match(sapma, /<ul class="vt-tlejant" role="list"><li><i class="vt-tim vt-tim--eksik" aria-hidden="true"><\/i>Eksik üretim<\/li><li><i class="vt-tim vt-tim--fazla" aria-hidden="true"><\/i>Fazla üretim<\/li><\/ul>/);
  assert.doesNotMatch(metin(sapma), /TL|₺/, "tutar gösterilmez");
  // sayfada aynı görünüm iki kez çizilir (hero + pano): SVG kimlikleri çakışmaz
  const hepsi = renderToStaticMarkup(createElement(HeroKonsol)) + tahmin + program + sapma + rapor;
  const kimlikler = [...hepsi.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]);
  assert.ok(kimlikler.length >= 8, `${kimlikler.length} kimlik`);
  assert.equal(new Set(kimlikler).size, kimlikler.length, "yinelenen kimlik");
  for (const m of hepsi.matchAll(/url\(#([^)]+)\)/g)) assert.ok(kimlikler.includes(m[1]), `karşılıksız başvuru: ${m[1]}`);
});

test("kanca sözleşmesi: görünürlük gözlemcisi, hareket azaltma tercihi, tek kare kaynağı; dış grafik kütüphanesi yok", () => {
  const kanca = oku("grafikler/useCanliOynatma.ts");
  assert.match(kanca, /new IntersectionObserver\(/);
  assert.match(kanca, /matchMedia\("\(prefers-reduced-motion: reduce\)"\)/);
  assert.match(kanca, /requestAnimationFrame/);
  assert.match(kanca, /cancelAnimationFrame/);
  assert.doesNotMatch(kanca, /setInterval|setTimeout/, "ikinci bir zamanlayıcı yok");
  assert.match(kanca, /window\.addEventListener\("beforeprint", baski\);/, "baskıda grafik eksiksiz son karesiyle çıkar");
  assert.match(kanca, /window\.removeEventListener\("beforeprint", baski\);/);
  assert.match(kanca, /gozlemci\?\.disconnect\(\);\s*m\.yokEt\(\);/, "bileşen kalkınca gözlemci ve kare bırakılır");
  for (const olay of ["onPointerDown", "onPointerMove", "onPointerUp", "onPointerCancel", "onPointerLeave", "onFocus", "onBlur", "onKeyDown"]) assert.ok(kanca.includes(`${olay}:`), olay);
  assert.match(kanca, /if \(motor\.current\?\.tus\(e\.key\)\) e\.preventDefault\(\);/, "yalnız işlenen tuş sayfadan alınır");
  for (const ad of ["Cizimler.tsx", "Tuval.tsx", "HeroKonsol.tsx", "gorunum.ts", "olcek.ts", "oynatma.ts", "temsiliVeri.ts", "bicim.ts", "useCanliOynatma.ts"]) {
    const kod = oku(`grafikler/${ad}`);
    for (const m of kod.matchAll(/from "([^"]+)"/g)) assert.ok(m[1] === "react" || m[1].startsWith("./"), `${ad}: dış bağımlılık ${m[1]}`);
    assert.doesNotMatch(kod, /echarts|chart\.js|recharts|d3-|<canvas/, ad);
  }
});
