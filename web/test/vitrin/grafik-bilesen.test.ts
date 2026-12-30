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
const { BUGUN, EAK_ORANI, gunVerisi, teslimGunu, uzlastirmaGunu } = await import("../../src/features/vitrin/grafikler/temsiliVeri.ts");
const { TUVAL_H, yOran } = await import("../../src/features/vitrin/grafikler/olcek.ts");
const { aralik, puan, yuzde1 } = await import("../../src/features/vitrin/grafikler/bicim.ts");

type Durum = typeof TAM_DURUM;
type Model = ReturnType<typeof tahminModeli> | ReturnType<typeof programModeli> | ReturnType<typeof sapmaModeli>;
const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const ciz = (model: Model, durum: Partial<Durum> = {}, kimlik = "t") =>
  renderToStaticMarkup(createElement(Tuval, { model, kimlik, canli: { durum: { ...TAM_DURUM, ...durum }, alan: { current: null }, dugme() {}, sifirla() {}, gecis() {}, olaylar: {} } as never }));
const akista = (oran: number): Partial<Durum> => ({ evre: "akis", akis: oran, ilerleme: oran, nabiz: 0.3 });
/** Kısık tam gün katmanı (zemin) her karede aynıdır; kare pinleri akan parlak katmanı sayar, zemin ayrıca sınanır. */
const ZEMIN = /<g class="vt-zemin" opacity="([\d.]+)">(.*?)<\/g>/;
const zeminsiz = (html: string) => html.replace(ZEMIN, "");
const say = (html: string, parca: string) => zeminsiz(html).split(parca).length - 1;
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
  // (tahmin çizgisi «Şimdi» geçilene kadar hiç yazılmaz: boş yolla öğe çizilmez)
  for (const html of [k25, k65, k100]) {
    for (const s of ["vt-iz--isik", "vt-iz--bant", "vt-iz--gercek", "vt-simdi-cizgi"]) assert.equal(say(html, `${s}"`), 1, s);
    assert.equal(say(html, 'vt-iz--tahmin"'), html === k25 ? 0 : 1, "tahmin çizgisi");
    assert.match(html, /<span class="vt-simdi vt-simdi--hafta">Şimdi<\/span>/);
    assert.match(html, /<b>Çar 12:00<\/b>/, "akış sırasında şerit «Şimdi»de durur");
    assert.doesNotMatch(html, /NaN|undefined|Infinity/);
  }
  // duraklatılmış karede nabız durur
  assert.equal(say(ciz(m, { oynuyor: false }), "vt-hale"), 0);
  // akışın ucu döngü başında ve sonunda tek karede yanıp sönmez: iki kenarda opaklığı sıfırdan yükselir / sıfıra iner
  const ucOpakligi = (oran: number) => { const g = /<g opacity="([\d.]+)"><path class="vt-hale vt-hale--(?:gercek|tahmin)"/.exec(ciz(m, akista(oran))); return g ? Number(g[1]) : 0; };
  assert.deepEqual([ucOpakligi(0), ucOpakligi(1)], [0, 0]);
  assert.ok(ucOpakligi(0.005) > 0.1 && ucOpakligi(0.005) < 0.4 && ucOpakligi(0.012) > ucOpakligi(0.005), `baş: ${ucOpakligi(0.005)} → ${ucOpakligi(0.012)}`);
  assert.ok(ucOpakligi(0.995) > 0.1 && ucOpakligi(0.995) < 0.4, `son: ${ucOpakligi(0.995)}`);
  assert.deepEqual([ucOpakligi(0.1), ucOpakligi(0.5), ucOpakligi(0.9)], [1, 1, 1]);
  // çizgi akışın ucunda BİTER (kesik yol): son noktası uç noktasının merkezidir, uçtan ötesi yola yazılmaz.
  // Dikdörtgen kırpma dik eğride kalın çizginin yarısını ucun ötesine sızdırıyordu (noktanın altında / üstünde kıymık).
  const cizgiSonu = (html: string, ton: string) => { const d = new RegExp(`<path class="vt-iz vt-iz--${ton}" d="([^"]+)"`).exec(zeminsiz(html))![1]; return d.slice(d.lastIndexOf(" ") + 1); };
  const ucMerkezi = (html: string, ton: string) => new RegExp(`<path class="vt-nokta vt-nokta--${ton}" d="M([\\d.]+,[\\d.]+) h0"`).exec(html)![1];
  for (let k = 3; k < 98; k++) {
    const oran = k / 100 + 0.0037, html = zeminsiz(ciz(m, akista(oran))), ton = oran * 1000 <= m.simdiX ? "gercek" : "tahmin";
    assert.equal(cizgiSonu(html, ton), ucMerkezi(html, ton), `konum ${oran}: ${ton} çizgisi uçta biter`);
    for (const d of html.matchAll(/<path class="vt-iz vt-iz--(?:gercek|tahmin)" d="([^"]+)"/g))
      for (const s of d[1].matchAll(/([\d.]+),[\d.]+/g)) assert.ok(Number(s[1]) <= oran * 1000 + 0.06, `konum ${oran}: çizgi ucun ötesine geçmez (${s[1]})`);
    if (ton === "tahmin") assert.equal(/<path class="vt-iz vt-iz--gercek" d="([^"]+)"/.exec(html)![1], m.yollar.gercek, "geçilen gerçekleşen çizgisi tamdır");
  }
  // tam görünümde (bekleme, duraklatma, sunucu karesi) iki çizgi de bir kez yazılmış tam yoldur
  assert.ok(k100.includes(`<path class="vt-iz vt-iz--gercek" d="${m.yollar.gercek}"`) && k100.includes(`<path class="vt-iz vt-iz--tahmin" d="${m.yollar.tahmin}"`));
  // «Şimdi» düğümü: beyaz nokta, gerçekleşen eğrisinin bittiği ve tahmin eğrisinin başladığı TEK noktada (dilim ortası, ölçülen değer)
  const simdi = gunVerisi(BUGUN)[12];
  const nokta = /<path class="vt-nokta vt-nokta--simdi" d="M([\d.]+),([\d.]+) h0"/.exec(k100)!;
  assert.deepEqual([Number(nokta[1]), Number(nokta[2])], [Math.round(m.simdiX * 10) / 10, Math.round(yOran(simdi.gercek as number) * 10) / 10]);
  assert.ok(k100.includes(`<path class="vt-simdi-cizgi" d="M${Math.round(m.simdiX * 100) / 100},0 V300"`), "«Şimdi» çizgisi aynı x'te");
  assert.ok(m.yollar.gercek.endsWith(`${nokta[1]},${nokta[2]}`) && m.yollar.tahmin.startsWith(`M${nokta[1]},${nokta[2]} `), "iki eğri bu noktada buluşur");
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
  assert.ok(metin(k100).includes(`Program ${yuzde1(gun[12].program)} Kötümser–iyimser ${aralik(gun[12].kotumser, gun[12].iyimser)} EAK ${yuzde1(EAK_ORANI)}`), metin(k100));
  for (const html of [k25, k65, k100]) {
    for (const s of ["vt-aktif", "vt-sinir", "vt-iz--bant", "vt-iz--basamak"]) assert.equal(say(html, `${s}"`), 1, s);
    assert.match(html, new RegExp(`<span class="vt-sinir-et vt-y--${Math.round(EAK_ORANI * 100)}">EAK</span>`), "EAK etiketi çizgiyle aynı yükseklikte (veriden)");
    assert.ok(html.includes(`<path class="vt-sinir" d="M0,${Math.round(yOran(EAK_ORANI) * 100) / 100} H1000"`), "EAK çizgisi verideki değerde");
    assert.match(html, /<div class="vt-xeksen vt-xeksen--4" aria-hidden="true"><span>00:00<\/span><span>06:00<\/span><span>12:00<\/span><span>18:00<\/span><\/div>/);
  }
  // etkin saat vurgusu yalnız boyanmış saatte ve üretim varken çizilir (gece saatinde boş vurgu yok)
  assert.equal(say(k100, "vt-iz--secili"), 1);
  assert.equal(say(ciz(m, akista(0.3)), "vt-iz--secili"), 0, "boyanmakta olan saat henüz vurgulanmaz");
  assert.equal(say(ciz(m, { imlec: 2 }), "vt-iz--secili"), 0);
  assert.match(ciz(m, { imlec: 9 }), /<b>Yarın 09:00<\/b>/);
  // saat dilimi hizası: etkin saat vurgusu, seçili basamak ve şeritteki saat AYNI dilimi gösterir (12:00 → x 500–541,67)
  const ogle = ciz(m, { imlec: 12 });
  assert.match(ogle, /<b>Yarın 12:00<\/b>/);
  assert.match(ogle, /<rect class="vt-aktif" x="500" y="0" width="41\.67" height="300" opacity="1"/);
  assert.ok(ogle.includes(`<path class="vt-iz vt-iz--secili" d="M500,${Math.round(yOran(gun[12].program) * 100) / 100} H541.67"`), "seçili basamak 12:00–13:00 diliminde");
  // döngü sonunda vurgu da seriyle birlikte söner; akışın başında ve sonunda motorun vurgu açıklığıyla belirir / söner:
  // bant akışın son saatinden odak saatine (ya da boş tuvale) tek karede sıçramaz
  assert.match(ciz(m, { evre: "solma", opaklik: 0.25 }), /<rect class="vt-aktif"[^>]* opacity="0\.25"/);
  assert.match(ciz(m, { ...akista(0), vurgu: 0 }), /<rect class="vt-aktif"[^>]* opacity="0"/);
  assert.match(ciz(m, { ...akista(0.2), vurgu: 0.4 }), /<rect class="vt-aktif"[^>]* opacity="0\.4"/);
  assert.match(ciz(m, akista(0.2)), /<rect class="vt-aktif"[^>]* opacity="1"/);
  // seçili basamak (beyaz parça ve aralık kenarları) vurguyla AYNI açıklıkta: beklemede odak saatinde tek karede yanmaz
  assert.match(ciz(m, { vurgu: 0.3 }), /<g opacity="0\.3"><path class="vt-iz vt-iz--kenar"/);
  assert.match(ciz(m, { vurgu: 0.5, opaklik: 0.5, evre: "solma" }), /<g opacity="0\.25"><path class="vt-iz vt-iz--kenar"/);
  assert.match(k100, /<g opacity="1"><path class="vt-iz vt-iz--kenar"/);
});

test("program ve gerçekleşen kareleri: sütunlar soldan sağa dolar; eksik ve fazla üretim parçaları yalnız farklı saatlerde", () => {
  const m = sapmaModeli();
  const gun = uzlastirmaGunu();
  const dolu = gun.filter((s) => s.program > 0 || s.gercek > 0).length;
  const k0 = ciz(m, akista(0)), k25 = ciz(m, akista(0.25)), k65 = ciz(m, akista(0.65)), k100 = ciz(m);
  const govde = (html: string) => say(html, 'class="vt-sutun"');
  assert.equal(govde(k0), 0, "parlak katman sıfırdan başlar");
  assert.equal(ZEMIN.exec(k0)![2].split('class="vt-sutun"').length - 1, dolu, "ama tuval boş değil: kısık zeminde günün bütün sütunları çizili");
  assert.ok(govde(k25) > 0 && govde(k25) < govde(k65) && govde(k65) <= dolu, `${govde(k25)} < ${govde(k65)} ≤ ${dolu}`);
  assert.equal(govde(k100), dolu);
  assert.equal(say(k100, 'class="vt-hedef"'), dolu, "her dolu saatte yatay program çizgisi");
  assert.deepEqual([say(k100, 'class="vt-sutun vt-sutun--eksik"'), say(k100, 'class="vt-sutun vt-sutun--fazla"')], [2, 2]);
  for (const h of k100.matchAll(/<path class="vt-hedef" d="([^"]+)"/g)) assert.match(h[1], /^M[\d.]+,[\d.]+ H[\d.]+$/, "program çizgisi yalnız yatay: dikey bağlantı yok, çizgiler üst üste binmez");
  assert.doesNotMatch(k100, /<line|<polyline/);
  // bekleme: şerit en büyük eksik üretim saatinde; fark çerçevesi o sütunda
  const s10 = gun.find((s) => s.saat === 10)!;
  assert.match(k100, /<b>Dün 10:00<\/b>/);
  assert.ok(metin(k100).includes(`Gerçekleşen ${yuzde1(s10.gercek)} Program ${yuzde1(s10.program)} Eksik üretim ${duz(puan(s10.fark))}`), metin(k100));
  assert.equal(say(k100, 'class="vt-fark-cerceve"'), 1);
  // tarama: fazla üretim saatinde ad ve renk değişir; farksız saatte çerçeve çizilmez
  const fazla = ciz(m, { imlec: gun.findIndex((s) => s.saat === 14) });
  assert.match(fazla, /<i class="vt-tim vt-tim--fazla" aria-hidden="true"><\/i>Fazla üretim<\/dt><dd>\+[\d,]+\u00A0puan<\/dd>/);
  assert.equal(say(fazla, "vt-fark-cerceve"), 1);
  const esit = ciz(m, { imlec: gun.findIndex((s) => s.saat === 12) });
  assert.match(esit, /<i class="vt-tim vt-tim--notr" aria-hidden="true"><\/i>Fark<\/dt><dd>0,0\u00A0puan<\/dd>/);
  assert.equal(say(esit, "vt-fark-cerceve"), 0);
  // eksen: üç saatte bir işaret, adını taşıyan dilimin BAŞLANGIÇ sınırında (ızgara sütununun sol kenarı; program grafiğiyle aynı kural)
  assert.deepEqual([...k100.matchAll(/<span class="vt-kol--(\d+)(?: vt-xeksen__(ara|son))?">(\d\d:00)<\/span>/g)].map((x) => `${x[1]}:${x[3]}${x[2] ? ` (${x[2]})` : ""}`),
    ["2:06:00", "5:09:00 (ara)", "8:12:00", "11:15:00 (ara)", "14:18:00 (son)"]);
  // dar tuvalde ara işaretler kalkar; en dar tuvalde son işaretin yazısı gizlenir ama çizgisi kalır (yazı tuvalden taşmaz)
  assert.match(oku("vitrin.css"), /@container \(max-width: 250px\) \{\s*\.vt \.vt-xeksen__son \{ visibility: hidden; \}\s*\.vt \.vt-xeksen__son::before \{ visibility: visible; \}/);
  assert.match(oku("vitrin.css"), /@container \(max-width: 350px\) \{\s*\.vt \.vt-xeksen__ara \{ display: none; \}/);
  for (const saat of [6, 9, 12, 15, 18]) assert.equal(gun[saat - gun[0].saat].saat, saat, "ızgara sütunu = dilim sırası + 1");
  const css = oku("vitrin.css");
  assert.match(css, /\.vt-xeksen--15 span \{ grid-row: 1; \}/);
  assert.doesNotMatch(css, /\.vt-xeksen--15 span[^{]*\{[^}]*(justify-self: center|left: 50%)/, "işaret sütunun ortasında değil, dilim sınırında");
  assert.match(css, /\.vt-xeksen span::before \{ content: ""; position: absolute; left: 0;/, "işaret çizgisi dilimin sol kenarında");
});

test("büyüme tek harekettir: her karede program çizgisi sütunun tam üstünde, eksik parça çizginin altında, fazla parça çizginin üstünde", () => {
  const m = sapmaModeli();
  const gun = uzlastirmaGunu();
  const sayi = (parca: string, ad: string) => Number(new RegExp(` ${ad}="([\\d.]+)"`).exec(parca)?.[1]);
  let buyuyen = 0;
  for (let k = 0; k <= 400; k++) {
    const konum = k / 400;
    const html = ciz(m, akista(konum));
    const gruplar = [...zeminsiz(html).matchAll(/<g>(.*?)<\/g>/g)].map((x) => x[1]);
    const dolular = gun.map((s, i) => ({ s, i })).filter(({ s, i }) => (s.program > 0 || s.gercek > 0) && m.dolum(i, konum) > 0);
    assert.equal(gruplar.length, dolular.length, `konum ${konum}: çizilen saat sayısı`);
    gruplar.forEach((g, n) => {
      const { s, i } = dolular[n], dolum = m.dolum(i, konum), ad = `konum ${konum}, saat ${s.saat}`;
      if (dolum < 1) buyuyen++;
      const govde = /<rect class="vt-sutun" [^>]*>/.exec(g)?.[0] ?? "", fark = /<rect class="vt-sutun vt-sutun--(eksik|fazla)" [^>]*>/.exec(g);
      const hedef = /<path class="vt-hedef" d="M([\d.]+),([\d.]+) H([\d.]+)">/.exec(g);
      assert.ok(govde && hedef, `${ad}: sütun ve program çizgisi birlikte çizilir`);
      const tepe = sayi(govde, "y"), taban = tepe + sayi(govde, "height"), cizgi = Number(hedef![2]);
      assert.ok(Math.abs(taban - TUVAL_H) < 0.02, `${ad}: sütun tabana oturur`);
      assert.ok(Math.abs(cizgi - yOran(s.program * dolum)) < 0.011, `${ad}: çizgi programın ölçekli değerinde`);
      // çizgi sütunun genişliğini kaplar, dilimin dışına taşmaz
      const [d0, d1] = m.dilim(i), [x, w] = m.sutun(i);
      assert.ok(Number(hedef![1]) >= d0 && Number(hedef![3]) <= d1 && Number(hedef![1]) < x && Number(hedef![3]) > x + w, `${ad}: çizgi genişliği`);
      assert.equal(fark?.[1], s.yon === "esit" ? undefined : s.yon, `${ad}: fark parçası yalnız fark olan saatte, doğru renkte`);
      if (!fark) return assert.ok(Math.abs(cizgi - tepe) < 0.02, `${ad}: çizgi sütun tepesinde (asılı değil): ${cizgi} / ${tepe}`);
      const ust = sayi(fark[0], "y"), alt = ust + sayi(fark[0], "height");
      assert.ok(Math.abs(alt - tepe) < 0.02, `${ad}: fark parçası sütunun hemen üstünde`);
      if (s.yon === "eksik") assert.ok(Math.abs(cizgi - ust) < 0.02 && cizgi < tepe, `${ad}: eksik parça çizginin ALTINDA, çizgi parçanın tepesinde`);
      else assert.ok(Math.abs(cizgi - alt) < 0.02 && ust < cizgi, `${ad}: fazla parça çizginin ÜSTÜNDE (${ust} < ${cizgi})`);
      // oran büyüme boyunca korunur: gerçekleşen / program = çizilen yükseklikler oranı
      const gercekY = s.yon === "fazla" ? ust : tepe;
      if (dolum > 0.2) assert.ok(Math.abs((TUVAL_H - gercekY) / (TUVAL_H - cizgi) - s.gercek / s.program) < 0.01, `${ad}: oran`);
    });
    // program çizgisinde saydamlık oyunu yok: çizgi ya yerindedir ya hiç yoktur (soluk «hayalet» çizgi kalmadı)
    assert.doesNotMatch(html, /vt-hedef"[^>]*stroke-opacity/);
    // etkin çerçeve, etkin saatin fark parçasıyla AYNI dikdörtgen (sütunla birlikte büyür)
    const aktif = m.aktif({ ...TAM_DURUM, ...akista(konum) });
    const cerceve = /<path class="vt-fark-cerceve" opacity="1" d="M([\d.]+),([\d.]+) H([\d.]+) V([\d.]+) H[\d.]+ Z"/.exec(html);
    const beklenen = gun[aktif].yon !== "esit" && m.dolum(aktif, konum) > 0;
    assert.equal(cerceve !== null, beklenen, `konum ${konum}: çerçeve`);
    if (cerceve) {
      const parca = new RegExp(`<rect class="vt-sutun vt-sutun--${gun[aktif].yon}" x="${cerceve[1]}" y="([\\d.]+)" width="[\\d.]+" height="([\\d.]+)"`).exec(zeminsiz(html));
      assert.ok(parca && Math.abs(Number(parca[1]) - Number(cerceve[2])) < 0.02 && Math.abs(Number(parca[1]) + Number(parca[2]) - Number(cerceve[4])) < 0.02, `konum ${konum}: çerçeve fark parçasını sarar`);
    }
  }
  assert.ok(buyuyen > 300, `büyüme kareleri sınandı: ${buyuyen}`);
  // tarama / duraklatma açılımında da (ilerleme ≠ akış) aynı kural: yarım açılmış görünümde çerçeve sütunla aynı boyda
  const yarim = ciz(m, { evre: "akis", akis: 0.3, ilerleme: 0.62, imlec: gun.findIndex((s) => s.saat === 14) });
  const c = /<path class="vt-fark-cerceve" opacity="1" d="M([\d.]+),([\d.]+) H/.exec(yarim)!;
  assert.ok(yarim.includes(`<rect class="vt-sutun vt-sutun--fazla" x="${c[1]}" y="${c[2]}"`), "çerçeve fazla üretim parçasının tepesinde");
  // çerçeve etkin saat bandıyla AYNI açıklıkta: akış sonunda son saatten odak saatine tek karede atlamaz, beklemede belirir
  const soluk = ciz(m, { vurgu: 0.35 });
  assert.match(soluk, /<rect class="vt-aktif"[^>]* opacity="0\.35"/);
  assert.match(soluk, /<path class="vt-fark-cerceve" opacity="0\.35" d="M/);
  // akışta şerit boş saatte beklemez: ilk sütun büyürken 07:00'yi, son sütundan sonra 17:00'yi okur
  assert.match(ciz(m, akista(0)), /<b>Dün 07:00<\/b>/);
  assert.match(ciz(m, akista(0.02)), /<b>Dün 07:00<\/b>/);
  assert.match(ciz(m, akista(1)), /<b>Dün 17:00<\/b>/);
  for (let k = 0; k <= 200; k++) assert.doesNotMatch(ciz(m, akista(k / 200)), /<dt>[^<]*<i[^>]*><\/i>Program<\/dt><dd>%0,0<\/dd>/, `konum ${k / 200}: şeritte boş saat`);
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
  assert.match(html, /<button type="button" class="vt-oynat" aria-label="Akışı duraklat">.*<span class="vt-oynat__ad">Duraklat<\/span><\/button>/, "ilk karede (kabukta) Duraklat düğmesi yerinde: sonradan belirmez");
  assert.match(html, /<div class="vt-xeksen vt-xeksen--5" aria-hidden="true"><span>Pzt<\/span><span>Sal<\/span><span>Çar<\/span><span>Per<\/span><span>Cum<\/span><\/div>/);
  assert.equal(say(html, ORNEK), 1);
  assert.match(html, new RegExp(`<figcaption class="vt-konsol__not">Saatlik değerler, kurulu güce oran\\. ${TEMSILI_NOT.replace(".", "\\.")}</figcaption></figure>$`));
  assert.equal(TEMSILI_NOT, "Temsili gündür; gerçek santral verisi değildir.");
  // sekme mantığı: tıklama kilitler ve sıfırlar, klavye okları sekme değiştirir, döngü sonu kuralı tek kaynaktan
  const kod = oku("grafikler/HeroKonsol.tsx");
  assert.match(kod, /onClick=\{\(\) => sec\(i, true\)\}/);
  assert.match(kod, /if \(kullanici\) durumu\.current\.sabitlendi = true;/);
  assert.match(kod, /const \[secili, setSecili\] = useState\(0\);\s*const \[gosterilen, setGosterilen\] = useState\(0\);/, "konsol her açılışta birinci sekmeyle (Saatlik tahmin) başlar");
  assert.match(kod, /const goster = \(\) => \{ setGosterilen\(i\); return SEKMELER\[i\]\.model\(\); \};/, "yeni görünüm, motor devraldığı karede çizilir");
  assert.match(kod, /\n    canli\.gecis\(goster\);\n/, "her sekme değişimi perdeyle: kısık zemin tuvalde durduğu için görünüm tek karede değiştirilmez");
  assert.doesNotMatch(kod, /sifirla/);
  assert.match(kod, /const model = SEKMELER\[gosterilen\]\.model\(\);/);
  assert.match(kod, /aria-selected=\{i === secili\}/, "seçilen sekme hemen işaretlenir (perde beklenmez)");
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
  // uzlaştırma panosu: bekleme saatinde (10:00, eksik üretim) iki kalem kartı da vurgulu; lejant iki yönü adlandırır
  assert.equal(say(sapma, 'class="vt-kalem vt-kalem--etkin"'), 2);
  assert.match(sapma, /<b>Dün 10:00<\/b>/);
  assert.match(sapma, /<i class="vt-tim vt-tim--eksik" aria-hidden="true"><\/i>Eksik üretim<\/dt>/, "şerit, kart vurgusu ve sütun rengi aynı saatin aynı yönünü gösterir");
  // kart vurgusu şeritle AYNI karede değişir: geçiş canlandırması yok (şerit «fark yok» derken kart vurgulu kalmaz)
  assert.doesNotMatch(/\.vt-kalem \{[^}]*\}/.exec(oku("vitrin.css"))![0], /transition/);
  // lejant, şerit imi ve sütun parçası aynı jetonu okur: eksik = gümüş, fazla = açık amber
  for (const yon of ["eksik", "fazla"]) {
    assert.match(oku("vitrin.css"), new RegExp(`\\.vt-tim--${yon} \\{[^}]*background: var\\(--vt-t-${yon}\\);`));
    assert.match(oku("vitrin.css"), new RegExp(`\\.vt-sutun--${yon} \\{ fill: var\\(--vt-t-${yon}\\); \\}`));
  }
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
  assert.match(kanca, /indeksBul\(k\.width > 0 \? \(e\.clientX - k\.left\) \/ k\.width : 0, guncel\.current\.gorunum\.adet\)/, "imleç → saat dilimi (üç görünümde aynı kural)");
  assert.match(kanca, /zaman: ilk\.gorunum\.zaman/, "görünümün zaman eğrisi motora verilir");
  for (const olay of ["onPointerDown", "onPointerMove", "onPointerUp", "onPointerCancel", "onPointerLeave", "onFocus", "onBlur", "onKeyDown"]) assert.ok(kanca.includes(`${olay}:`), olay);
  assert.match(kanca, /if \(motor\.current\?\.tus\(e\.key\)\) e\.preventDefault\(\);/, "yalnız işlenen tuş sayfadan alınır");
  for (const ad of ["Cizimler.tsx", "Tuval.tsx", "HeroKonsol.tsx", "gorunum.ts", "olcek.ts", "oynatma.ts", "temsiliVeri.ts", "bicim.ts", "useCanliOynatma.ts"]) {
    const kod = oku(`grafikler/${ad}`);
    for (const m of kod.matchAll(/from "([^"]+)"/g)) assert.ok(m[1] === "react" || m[1].startsWith("./"), `${ad}: dış bağımlılık ${m[1]}`);
    assert.doesNotMatch(kod, /echarts|chart\.js|recharts|d3-|<canvas/, ad);
  }
});

test("boş kare yok: üç görünüm de akışın her anında tam günün serisini kısık zeminde çizer; zemin yalnız perdeyle söner", () => {
  const tam = (m: Model) => ZEMIN.exec(ciz(m))![2];
  for (const m of [tahminModeli("hafta"), tahminModeli("goreli"), programModeli(), sapmaModeli()]) {
    for (const oran of [0, 0.02, 0.25, 0.65, 1]) {
      const z = ZEMIN.exec(ciz(m, akista(oran)));
      assert.ok(z, `zemin katmanı çizilir (konum ${oran})`);
      assert.equal(z[1], "0.4", "kısık ton");
      assert.equal(z[2], tam(m), `zemin akış konumundan bağımsız, eksiksiz (konum ${oran})`);
      assert.doesNotMatch(z[0], /clip-path/, "zemin kırpılmaz");
    }
    // SOLMA: parlak katman söner, zemin durur; perde (görünüm değişimi): zemin de söner
    assert.equal(ZEMIN.exec(ciz(m, { evre: "solma", opaklik: 0 }))![1], "0.4");
    assert.equal(ZEMIN.exec(ciz(m, { opaklik: 0, zemin: 0 }))![1], "0");
  }
  const t = tam(tahminModeli("hafta"));
  for (const s of ["vt-iz--bant", "vt-iz--tahmin", "vt-iz--gercek"]) assert.equal(t.split(`${s}"`).length - 1, 1, s);
  const p = tam(programModeli());
  for (const s of ["vt-iz--bant", "vt-iz--basamak"]) assert.equal(p.split(`${s}"`).length - 1, 1, s);
});
