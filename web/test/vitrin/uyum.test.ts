// UYUM (29.12.2026) — vitrinin ticari, yasal ve dürüstlük bekçileri. Vitrin yalnız BUGÜN CANLIDA AÇIK olan lisanslı / lisanssız
// GES santral akışını anlatır. Kapalı işler «bugün panelde» diye sunulmaz; doğruluk bölümü yalnız yöntemi ve ölçüt tanımını
// anlatır; kanıtsız yüzde, sağlayıcı adı, müşteri logosu ve alıntı yoktur. Kaynak metni okunur (derleme gerekmez).
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { register } from "node:module";
import { KUNYE, KUNYE_ALANLARI, KVKK_AYDINLATMA, MARKA, kunyeSatirlari, telifYili } from "../../src/features/vitrin/kurumsal.ts";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);

const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
/** Kök + canlı grafik katmanı (grafikler/): şerit etiketleri ve ekran okuyucu metinleri de görünür yüzeydir. */
const kaynaklar = [...readdirSync(KOK).filter((a) => /\.(tsx|ts)$/.test(a)), ...readdirSync(new URL("grafikler/", KOK)).filter((a) => /\.(tsx|ts)$/.test(a)).map((a) => `grafikler/${a}`)];
const html = readFileSync(new URL("../../index.html", import.meta.url), "utf8");
/** Görünür yüzey: yorumları atılmış bütün vitrin kaynakları + index.html (başlık ve paylaşım kartı metinleri). */
const yuzey: readonly (readonly [string, string])[] = [...kaynaklar.map((k) => [k, yorumsuz(oku(k))] as const), ["index.html", html.replace(/<!--[\s\S]*?-->/g, "").replace(/<script>[\s\S]*?<\/script>/g, "")]];
/** Kaynaktaki görünür metin parçaları: çift tırnaklı dizgiler ve JSX metin düğümleri. */
const parcalar = (kod: string) => [...kod.matchAll(/"((?:[^"\\\n]|\\.)*)"/g), ...kod.matchAll(/>([^<>{}\n]{12,})</g)].map((m) => m[1]);

test("piyasa işletmecisinin kısa adı vitrinde geçmez: «piyasa işletmecisi» ve «TPYS» kullanılır", () => {
  for (const [ad, metin] of yuzey) {
    assert.doesNotMatch(metin, /ep[iİı]a[şs]/i, ad);
    assert.doesNotMatch(metin, /EPYS/, `${ad}: yalnız TPYS anılır`);
  }
  assert.match(oku("UrunModulleri.tsx"), /piyasa işletmecisinin iki günlük bülteniyle/);
  assert.match(oku("UrunModulleri.tsx"), /PVQuant TPYS'ye otomatik gönderim yapmaz\./);
});

test("rapor vaadi: sayfa sayılı ya da PDF sözü yok; yalnız «Aylık dönem raporu ve Excel / JSON çalışma dosyası»", () => {
  for (const [ad, metin] of yuzey) {
    assert.doesNotMatch(metin, /\bPDF\b|\bpdf\b/, `${ad}: PDF sözü`);
    assert.doesNotMatch(metin, /\d+ sayfa(lık)?/i, `${ad}: sayfa sayısı vaadi`);
  }
  assert.match(oku("UrunModulleri.tsx"), /"Aylık dönem raporu ve Excel \/ JSON çalışma dosyası"/);
  assert.match(oku("UrunModulleri.tsx"), /Aylık dönem raporu panelden web sayfası olarak iner; saatlik seriler Excel ve JSON çalışma dosyası olarak dışa aktarılır\./);
});

/** Kapalı paketin işleri. JS /i Türkçe büyük harfi güvenle katlamaz: baş harfler açıkça yazılır. */
const KAPALI = /[Tt]oplu program|[Üü]ye dağılım|[Bb]elgesi kıyas|[Bb]elge kıyas|[Aa]ylık portföy raporu|UEVÇB|[Bb]irleşik çalışma|[Nn]etleşme/;

test("kapalı portföy işleri «bugün panelde» diye sunulmaz: yalnız SSS'te ve «canlı panelde açık değildir» diliyle anılır", () => {
  for (const [ad, metin] of yuzey) {
    if (ad === "Sss.tsx") continue;
    assert.doesNotMatch(metin, KAPALI, `${ad}: kapalı iş anılıyor`);
    assert.doesNotMatch(metin, /portföy(ü|de|ler)?\b/i, `${ad}: portföy vaadi`);
  }
  const anan = parcalar(yorumsuz(oku("Sss.tsx"))).filter((p) => KAPALI.test(p));
  assert.equal(anan.length, 1, "kapalı işler tek yanıtta");
  assert.match(anan[0], /Toplu program dosyaları, üye dağılımı, uzlaştırma belgesi kıyası ve aylık portföy raporu canlı panelde açık değildir\./);
  assert.match(anan[0], /^Bu sayfa yalnız bugün canlıda açık olan santral akışını anlatır\./);
  for (const [ad, metin] of yuzey) {
    assert.doesNotMatch(metin, /[Bb]ugün panelde|[Dd]ördü de/, ad);
    assert.doesNotMatch(metin, /pilot kapsamında (devreye|kurumunuzla)/i, `${ad}: kapalı iş için pilot vaadi`);
    assert.doesNotMatch(metin, /100 santral|ölçek sınama|webhook/i, ad);
  }
  // başlık ve kitle satırı tek santral akışını söyler
  assert.match(oku("Hero.tsx"), /lisanslı ve lisanssız GES sahipleri, enerji ticareti ve operasyon ekipleri/);
  assert.match(html, /<meta name="description" content="Lisanslı ve lisanssız güneş santralleri \(GES\) için/);
});

test("kalibrasyon «aylık periyodik»: kapalı öğrenme kipi, yapay zekâ ya da her gün öğrenme iması yok", () => {
  for (const [ad, metin] of yuzey) {
    assert.doesNotMatch(metin, /Mod ?C\b|mod_c/i, ad);
    assert.doesNotMatch(metin, /yapay zek[âa]|makine öğren|derin öğren|\bAI\b/i, ad);
    assert.doesNotMatch(metin, /her gün öğren|öğrenen|kendi kendine|keskinleş|üretimden öğrenir|her yeni gün/i, ad);
  }
  for (const ad of ["UrunModulleri.tsx", "NedenPvquant.tsx", "Sss.tsx", "Altbilgi.tsx", "UstCubuk.tsx"]) assert.match(oku(ad), /aylık periyodik/, `${ad}: kalibrasyon sıklığı yazılı değil`);
  // dayanak: zamanlayıcıda kalibrasyon işi ayın belirli gününe bağlı (depoda varsa)
  const isci = new URL("../../../apps/worker/main.py", import.meta.url);
  if (existsSync(isci)) assert.match(readFileSync(isci, "utf8"), /_logla\("aylik_kalibrasyon", aylik_kalibrasyon\),\s*"cron", day=cfg\.worker_day_calibration,/);
});

test("açık karne kapalı: yayın vaadi, gün sayacı, kimliksiz veri ucu, kilitli kart ve «karneyi gör» düğmesi yok; yalnız yöntem ve ölçüt tanımı", () => {
  for (const [ad, metin] of yuzey) {
    assert.doesNotMatch(metin, /[Aa]çık karne/, ad);
    assert.doesNotMatch(metin, /30 (sınav )?gün|sınav günü birik|herkese açık|kamuya açık karne/i, ad);
    assert.doesNotMatch(metin, /v1\/dogrulama|herkes[^.]{0,40}çek|kimlik doğrulaması gerektirmeyen/i, ad);
    assert.doesNotMatch(metin, /[Kk]arneyi gör|karneye git|karneye bak|[Kk]arneyi görün/, ad);
    assert.doesNotMatch(metin, /kilit|yayımlandığında|yayına açıl|çok yakında|yakında/i, ad);
  }
  // vitrin doğrulama ucunu okumaz; derleme betiği de erken istek atmaz
  for (const k of kaynaklar) assert.doesNotMatch(oku(k), /useDogrulama|api\.dogrulama|__pvqDogr/, k);
  assert.doesNotMatch(readFileSync(new URL("../../vite.config.ts", import.meta.url), "utf8"), /__pvqDogr|fetch\("\/v1/);
  // doğruluk bölümü: dört ölçüt tanımı tek kaynaktan, yüzde ve sonuç tablosu yok
  const d = oku("Dogruluk.tsx");
  assert.match(d, /id="dogruluk"/);
  assert.match(d, /from "\.\/yontem-metni"/);
  assert.match(d, /\{KISA_TANIMLAR\.map\(/);
  assert.doesNotMatch(yorumsuz(d), /%|<table|durum\b/);
  assert.match(d, /Doğruluk sonuçlarınız panelde, kendi santralinizin verisiyle, gerçekleşen üretim geldikçe birikir\./);
});

test("bülten sınaması kayıttaki gibi: iki günlük bülten, 45 saatlik birim fiyat, en büyük fark 0,0043 TL", () => {
  const cumle = /[Bb]irim fiyat hesabı, piyasa işletmecisinin iki günlük bülteniyle 45 saatte karşılaştırılmıştır \(en büyük fark 0,0043 TL\)\./;
  assert.match(oku("TurkiyePiyasasi.tsx"), cumle);
  assert.match(oku("UrunModulleri.tsx"), cumle);
  for (const [ad, metin] of yuzey) assert.doesNotMatch(metin, /45 kalem|0,011|aylık bülten|günlük bülten(?!iyle)/, ad);
  // dayanak: uzlaştırma paketi defteri (depoda varsa aynı üç değeri taşır)
  const defter = new URL("../../../docs/UZLASTIRMA-PAKETI-2026-10-29.md", import.meta.url);
  if (existsSync(defter)) assert.match(readFileSync(defter, "utf8"), /26\.01\.2026 ve 26\.10\.2026[\s\S]{0,600}45\/45 saatte ±0,011 TL içinde \(en büyük fark 0,0043 TL/);
});

test("standart atfı yalnız teknik performans ölçütü bağlamında; finansman cümlesinden ayrı, banka raporu iması yok", () => {
  const atif = /IEC|ASTM|61724|E2848/;
  for (const [ad, metin] of yuzey) {
    if (ad !== "KullanimAlanlari.tsx") assert.doesNotMatch(metin, atif, `${ad}: standart atfı`);
    assert.doesNotMatch(metin, /banka|bankable|kredi veren|yatırımcıya raporla/i, ad);
  }
  const k = yorumsuz(oku("KullanimAlanlari.tsx"));
  const kart = (ad: string) => { const b = k.indexOf(`ad: "${ad}"`); return k.slice(b, k.indexOf("bag:", b)); };
  assert.match(kart("Operasyon nöbeti"), /Düzlem ışınımı ölçümü olan santralde performans oranı IEC\\u00a061724-\\u20601 tanımıyla hesaplanır; kapasite sınaması ASTM\\u00a0E2848 tanımıyla, istek üzerine rapor olarak çıkar\./);
  assert.doesNotMatch(kart("Finansman ön değerlendirmesi"), atif, "finansman kartında standart atfı yok");
  assert.match(kart("Finansman ön değerlendirmesi"), /Ön değerlendirme içindir; bağımsız teknik danışman raporunun yerine geçmez\./);
  assert.equal((k.match(/61724/g) ?? []).length, 1);
});

test("kanıtsız yüzde, kazanç vaadi, sağlayıcı adı, müşteri logosu ve alıntı yok", () => {
  const YASAK = [/\bceza/i, /tasarruf/i, /teminat/i, /garanti/i, /şablonuna uygun/i, /her gün TL/i, /rakiplerde yok/i, /kaç TL/i, /kurtar(ılan|dı|ır)/i,
    /en doğru|en iyi tahmin|sektörün en|\blider|bir numara/i, /daha az (hata|sapma|dengesizlik)/i, /gelir(inizi)? art/i, /maliyet(inizi)? (düşür|azalt)/i];
  for (const [ad, metin] of yuzey) {
    for (const d of YASAK) assert.doesNotMatch(metin, d, `${ad}: ${d}`);
    assert.doesNotMatch(metin, /referans(larımız)? müşteri|müşterilerimiz|bize güvenen|logo (duvar|bant|şerid)|müşteri logo|yıldız|“[^”]{20,}”\s*—/i, `${ad}: müşteri iması`);
    // yüzde yalnız yöntem tanımındaki eşiklerde (yontem-metni.ts) bulunur; grafik değerleri temsili veriden biçimlenir (grafikler/bicim.ts)
    if (ad !== "yontem-metni.ts") assert.doesNotMatch(metin.replace(/rootMargin: "[^"]*"/g, "").replace(/ % \d/g, ""), /%\s?\d|\d\s?%|yüzde \d/, `${ad}: elle yazılmış yüzde`);   // gözlemci kenar payı ve kalan işleci görünür metin değil
  }
  assert.deepEqual([...yorumsuz(oku("yontem-metni.ts")).matchAll(/%(\d+)/g)].map((m) => m[1]).sort(), ["100", "2", "2", "80"], "yöntem metnindeki yüzdeler yalnız tanım eşikleri");
});

test("vaat sınırı: piyasa sistemine otomatik gönderim yok; panelde görülen tutar resmî sonucun yerine geçmez", () => {
  for (const ad of ["UrunModulleri.tsx", "TurkiyePiyasasi.tsx"]) assert.match(oku(ad), /otomatik gönderim yapmaz/, ad);
  assert.match(oku("Sss.tsx"), /otomatik gönderim yapılmaz/);
  assert.match(oku("Sss.tsx"), /resmî uzlaştırma bildiriminin ve faturanın yerine geçmez/);
  assert.match(oku("UrunModulleri.tsx"), /Panelde gördüğünüz tutar yeniden hesaptır; resmî uzlaştırma sonucunun yerine geçmez\./);
  assert.match(oku("TurkiyePiyasasi.tsx"), /Uzlaştırma kalemlerinin TL karşılığı panelde, kendi santralinizin verisiyle ve yürürlükteki kuralla yeniden hesaplanır; resmî uzlaştırma sonucu değildir\./);
  assert.doesNotMatch(yorumsuz(oku("TurkiyePiyasasi.tsx")).replace("en büyük fark 0,0043 TL", ""), /\d+[.,]?\d* (bin )?TL|\d MW/, "bülten sınamasının farkı dışında elle yazılmış tutar ya da kurulu güç yok");
  assert.equal((oku("TurkiyePiyasasi.tsx").match(/^\s*\{ ikon: "/gm) ?? []).length, 5);
});

test("2027: «Ön hesap» etiketi panel sözleşmesiyle aynı sözcüklerle; kural dayanağı yazılı", () => {
  const etiket = /export const ON_HESAP_ETIKETI = "([^"]+)";/.exec(readFileSync(new URL("../../src/lib/onHesap.ts", import.meta.url), "utf8"))?.[1];
  assert.equal(etiket, "Ön hesap — kurum teyidi bekliyor");
  for (const ad of ["TurkiyePiyasasi.tsx", "Sss.tsx"]) {
    assert.ok(oku(ad).includes(etiket), `${ad}: etiket yok`);
    assert.match(oku(ad), /Karar 15046/, ad);
    assert.match(oku(ad), /DUY geçici madde 40 uyarınca 1 Ocak 2028'den önce başlamaz/, ad);
    assert.match(oku(ad), /kesin toplama katılmaz/, ad);
  }
});

test("silme sözü denetim iziyle çelişmez; uydurma kurumsal e-posta yazılmaz", () => {
  const giris = readFileSync(new URL("../../src/features/giris/Giris.tsx", import.meta.url), "utf8");
  for (const [ad, metin] of [...yuzey, ["Giris.tsx", yorumsuz(giris)] as const]) assert.doesNotMatch(metin, /silersiniz|silebilirsiniz|ya da siler/i, ad);
  assert.match(oku("Sss.tsx"), /Denetim izi değiştirilemez ve silinemez; hesap kapatmada silme talebiniz yasal saklama ve denetim ilkeleri çerçevesinde işlenir/);
  assert.match(oku("NedenPvquant.tsx"), /veritabanı düzeyinde yalıtılır, izniniz olmadan paylaşılmaz ve dilediğiniz an dışa aktarılır/);
  for (const k of kaynaklar) assert.doesNotMatch(yorumsuz(oku(k)), /[\w.+-]+@[\w-]+\.[a-z]{2,}/i, k);
});

test("telif satırı: taban yıl 2027 (saat 2026 olsa da «© 2027 PVQuant»); 2028 ve sonrasında yıl kendiliğinden ilerler", async (t) => {
  assert.deepEqual([2025, 2026, 2027, 2028, 2031].map((y) => telifYili(y)), [2027, 2027, 2027, 2028, 2031]);
  const { createElement } = await import("react");
  const { renderToStaticMarkup } = await import("react-dom/server");
  const { Kunye } = await import("../../src/features/vitrin/Kunye.tsx");
  const satir = () => renderToStaticMarkup(createElement(Kunye));
  // saat sınanan yıla kurulur (yalnız Date taklit edilir): 2026 → 2027, 2027 → 2027, 2028 → 2028
  t.mock.timers.enable({ apis: ["Date"], now: new Date("2026-12-31T12:00:00Z") });
  assert.equal(satir(), '<div class="vt-kunye" id="kunye"><span class="vt-kunye__telif">© 2027 PVQuant</span></div>');
  t.mock.timers.setTime(new Date("2027-06-15T12:00:00Z").getTime());
  assert.match(satir(), /© 2027 PVQuant</);
  t.mock.timers.setTime(new Date("2028-03-01T12:00:00Z").getTime());
  assert.match(satir(), /© 2028 PVQuant</);
  t.mock.timers.reset();
  // telif satırı tek yerde (Kunye.tsx): başka hiçbir vitrin kaynağında ya da index.html'de © işareti yok
  assert.deepEqual(yuzey.filter(([, metin]) => /©|&copy;/.test(metin)).map(([ad]) => ad), ["Kunye.tsx"]);
});

test("kurumsal künye ve KVKK metni tek veri yuvasında; yuva boşken uydurma bilgi de yer tutucu cümle de çizilmez", () => {
  assert.deepEqual(KUNYE_ALANLARI.map(([alan]) => alan), ["unvan", "adres", "mersis", "vergi", "eposta", "telefon"]);
  // yuva bugün boş: değerler ürün sahibinden gelir (doldurulduğunda bu üç sav bilerek güncellenir)
  assert.deepEqual(KUNYE, {});
  assert.equal(KVKK_AYDINLATMA, null);
  assert.deepEqual(kunyeSatirlari(), []);
  assert.deepEqual(kunyeSatirlari({ unvan: "  Örnek Unvan  ", adres: "   ", telefon: "0 000" }), [["unvan", "Unvan", "Örnek Unvan"], ["telefon", "Telefon", "0 000"]]);
  assert.equal(MARKA, "PVQuant");
  const alt = oku("Altbilgi.tsx");
  assert.match(alt, /import \{ Kunye \} from "\.\/Kunye";/);
  assert.match(alt, /<div className="vt-alt__son">\s*<Kunye \/>/);
  assert.doesNotMatch(yorumsuz(alt), /© ?\d{4}/, "telif satırı yuvadan gelir");
  const kunye = oku("Kunye.tsx");
  assert.match(kunye, /from "\.\/kurumsal"/);
  assert.match(kunye, /\{satirlar\.length > 0 && \(/, "boş yuvada künye listesi çizilmez");
  // telif yılı tek kuraldan: çizim anındaki yıl, tabanı 2027
  assert.match(kunye, /© \{telifYili\(\)\} \{KUNYE\.unvan\?\.trim\(\) \|\| MARKA\}/);
  assert.match(oku("kurumsal.ts"), /export const telifYili = \(yil = new Date\(\)\.getFullYear\(\)\): number => Math\.max\(2027, yil\);/);
  // sabit yıl yalnız o kuraldaki taban (2027); başka hiçbir yerde yıl yazmaz
  for (const ad of ["Kunye.tsx", "kurumsal.ts", "Altbilgi.tsx"]) assert.doesNotMatch(yorumsuz(oku(ad)).replace("Math.max(2027, yil)", ""), /TELIF_YILI|\b20\d\d\b/, `${ad}: sabit yıl`);
  const yontem = oku("Yontem.tsx");
  assert.match(yontem, /<section className="vt-bolum vt-bolum--bej" id="kvkk"/);
  assert.match(yontem, /<KvkkAydinlatma \/>/);
  const kvkk = oku("KvkkAydinlatma.tsx");
  assert.match(kvkk, /if \(!metin\) return null;/, "metin yokken hiçbir şey çizilmez");
  for (const [ad, metin] of yuzey) assert.doesNotMatch(metin, /yer alacak|eklenecek|hazırlanıyor|güncellenecek/i, `${ad}: yer tutucu cümle`);
  for (const ad of ["Altbilgi.tsx", "Basvuru.tsx", "UstCubuk.tsx", "NedenPvquant.tsx"]) assert.match(oku(ad), /\/yontem#kvkk/, ad);
});

test("paylaşım kartı: görsel adresi mutlak, dosya 1200 × 630 PNG; başlık ve açıklama yeni kapsamla uyumlu", () => {
  assert.match(html, /<meta property="og:image" content="https:\/\/pvquant\.com\/vitrin\/og\.png" \/>/);
  assert.match(html, /<meta name="twitter:image" content="https:\/\/pvquant\.com\/vitrin\/og\.png" \/>/);
  assert.match(html, /<meta property="og:url" content="https:\/\/pvquant\.com\/" \/>/);
  assert.match(html, /<meta property="og:image:width" content="1200" \/>\s*<meta property="og:image:height" content="630" \/>/);
  assert.doesNotMatch(html, /content="\/vitrin\/og\.png"/, "göreli görsel adresi kalmadı");
  assert.doesNotMatch(html, /doğruluk karnesi|TL karşılığı/, "eski vaat cümleleri paylaşım kartında kalmadı");
  const png = readFileSync(new URL("../../public/vitrin/og.png", import.meta.url));
  assert.equal(png.subarray(1, 4).toString("latin1"), "PNG");
  assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [1200, 630]);
  assert.ok(png.length < 400_000, `paylaşım kartı ${png.length} bayt`);
});

test("canlı grafikler: temsili veri her yüzeyde söylenir; doğruluk iddiası, iç terim ve başka ürün adı yok", () => {
  const grafik = yuzey.filter(([ad]) => ad.startsWith("grafikler/") || ad === "UrunGorselleri.tsx" || ad === "Hero.tsx");
  assert.ok(grafik.length >= 10, `${grafik.length} dosya`);
  for (const [ad, metin] of grafik) {
    for (const p of parcalar(metin)) {
      assert.doesNotMatch(p, /\bP(10|50|90)\b|koşu|numune|\bMAE\b|\bRMSE\b|doğruluk|isabet|başarı oranı|hata oranı/i, `${ad}: «${p}»`);
      assert.doesNotMatch(p, /meteologica|solargis|rüzg[aâ]r|wind|day-ahead|gün öncesi fiyat/i, `${ad}: «${p}»`);
      assert.doesNotMatch(p, /canlı veri|gerçek zamanlı|anlık üretim|sahadan/i, `${ad}: canlı ölçüm izlenimi «${p}»`);
    }
  }
  // her canlı tuvalin şeridinde «Örnek santral görünümü», her panonun altında ve ekran okuyucu etiketinde temsili veri notu
  const tuval = oku("grafikler/Tuval.tsx");
  assert.match(tuval, /export const ORNEK = "Örnek santral görünümü";/);
  assert.match(tuval, /export const TEMSILI_NOT = "Temsili gündür; gerçek santral verisi değildir\.";/);
  assert.match(tuval, /<span className="vt-tel__cip">\{ORNEK\}<\/span>/);
  assert.match(tuval, /aria-label=\{`\$\{ANLATIM\[model\.tur\]\} \$\{KULLANIM\} \$\{TEMSILI_NOT\}`\}/);
  assert.match(oku("grafikler/HeroKonsol.tsx"), /<figcaption className="vt-konsol__not">Saatlik değerler, kurulu güce oran\. \{TEMSILI_NOT\}\{model\.tur === "program" && ` \$\{PENCERE_NOTU\}`\}<\/figcaption>/);
  // veri motoru kendini temsili olarak tanıtır ve dış kaynak okumaz (ağ isteği, dosya, tarih damgası yok)
  const veri = oku("grafikler/temsiliVeri.ts");
  assert.match(veri, /temsili/i);
  assert.doesNotMatch(yorumsuz(veri), /fetch\(|import\.meta|Date\.now|new Date|Math\.random/, "veri deterministik: her açılışta aynı günler");
});
