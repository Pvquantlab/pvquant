// Açılış sırası sözleşmeleri: satır içi kabuk betikleri, panel geçişleri, yayın sonrası yenileme ve hafiflik kuralları.
// Kaynak metni okunur (derleme gerekmez). 29.12.2026 Solargis katmanı: hero'da video, poster ve raster yok; vitrin veri ucu
// okumaz — poster ön yüklemesi, erken doğrulama isteği, levha kuyruğu ve kaydırma canlandırması testleri özellikle
// birlikte kalktı; yerlerine «ilk ekran için HTML, gömülü CSS ve yazı tipi dışında hiçbir şey istenmez» sözleşmesi geldi.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const yapi = oku("../../vite.config.ts");
/** Yorumları atılmış derleme yapılandırması: «kalktı» diyen açıklamalar sayılmaz, yalnız çalışan kod. */
const yapiKod = yapi.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");

/** vite.config'teki iki satır içi betiğin JS gövdeleri (dize birleştirmeleri çözülerek). */
function betikler(): { bas: string; govde: string } {
  const al = (ad: string) => {
    const m = new RegExp(`const ${ad} = ([\\s\\S]*?)\\n\\s*(?:if|let|const)\\b`).exec(yapi);
    assert.ok(m, `${ad} bulunamadı`);
    const parcalar = [...m[1].matchAll(/'([^']*)'|`([^`]*)`/g)].map((p) => p[1] ?? p[2]);
    return parcalar.join("").replace(/^<script>/, "").replace(/<\/script>$/, "");
  };
  return { bas: al("bas"), govde: al("betik") };
}

/** Betiği sahte tarayıcı ortamında çalıştırır; ne yaptığını döndürür. */
function calistir(kod: string, yol: string, arama: string, jeton: string | null) {
  const olay = { kokTemizlendi: false, sinif: [] as string[], onyukleme: [] as Record<string, string>[], istek: [] as string[] };
  const kok = { set textContent(_: string) { olay.kokTemizlendi = true; } };
  const ortam = {
    location: { pathname: yol, search: arama },
    localStorage: { getItem: (k: string) => (k === "pvq_token" ? jeton : null) },
    document: {
      getElementById: (id: string) => (id === "root" ? kok : null),
      querySelector: () => null,
      documentElement: { classList: { add: (c: string) => olay.sinif.push(c) } },
      createElement: () => ({} as Record<string, string>),
      head: { appendChild: (l: Record<string, string>) => olay.onyukleme.push(l) },
    },
    fetch: (u: string) => { olay.istek.push(u); return Promise.resolve({ ok: true, json: () => Promise.resolve({}) }); },
    window: {} as Record<string, unknown>,
  };
  vm.runInNewContext(kod, ortam);
  return olay;
}

test("kabuk betiği: vitrin dalında kabuk kalır, hiçbir şey ön yüklenmez ve istenmez; diğer yollarda kabuk silinir; /yontem'e vt-sayfa", () => {
  const { govde } = betikler();
  // vitrin: oturumsuz kök, ya da ?vitrin (oturum olsa da)
  for (const [yol, arama, jeton] of [["/", "", null], ["/", "?vitrin", "j"], ["/", "?a=1&vitrin", "j"]] as const) {
    const o = calistir(govde, yol, arama, jeton);
    assert.equal(o.kokTemizlendi, false, `${yol}${arama}`);
    assert.equal(o.onyukleme.length + o.istek.length, 0, "ilk ekran için görsel ya da veri istenmez");
  }
  assert.doesNotMatch(yapiKod, /santral-poster|rel="preload";l\.as="image"|__pvqDogr|v1\/dogrulama|ayniKoken/, "poster ön yüklemesi ve erken doğrulama isteği derleme betiğinden kalktı");
  for (const [yol, arama, jeton, sinif] of [["/", "", "j", false], ["/yontem", "", null, true], ["/fiyatlandirma", "", null, true], ["/fiyatlandirma", "", "j", true], ["/parola-yenile", "", null, false], ["/baska", "", null, false]] as const) {
    const o = calistir(govde, yol, arama, jeton);
    assert.equal(o.kokTemizlendi, true, `${yol}`);
    assert.equal(o.onyukleme.length + o.istek.length, 0);
    assert.deepEqual(o.sinif, sinif ? ["vt-sayfa"] : []);
  }
  assert.match(oku("../../src/index.css"), /html\.vt-sayfa body \{ background: #FFFFFF; \}/);
});

test("baş betiği: kabuksuz yollarda kabuk ilk boyamadan önce gizlenir (yanlış rota karesi yok); vitrin dalına dokunmaz", () => {
  const { bas, govde } = betikler();
  const durumlar = [["/", "", null], ["/", "?vitrin", "j"], ["/", "?a=1&vitrin", "j"], ["/", "?vitrin=1", "j"], ["/", "?vitrinx", "j"], ["/", "", "j"],
    ["/yontem", "", null], ["/yontem", "", "j"], ["/yontem/", "", null], ["/fiyatlandirma", "", null], ["/fiyatlandirma", "", "j"], ["/fiyatlandirma/", "", null],
    ["/parola-yenile", "", null], ["/baska", "", null]] as const;
  for (const [yol, arama, jeton] of durumlar) {
    const b = calistir(bas, yol, arama, jeton);
    const g = calistir(govde, yol, arama, jeton);
    // iki betik aynı kararı verir: gizlenen kabuk gövde betiğinde silinir; korunan kabuk hiç gizlenmez
    assert.equal(b.sinif.includes("vt-kabuksuz"), g.kokTemizlendi, `${yol}${arama} jeton=${jeton}`);
    assert.deepEqual(b.sinif, !g.kokTemizlendi ? [] : yol === "/yontem" || yol === "/fiyatlandirma" ? ["vt-kabuksuz", "vt-sayfa"] : ["vt-kabuksuz"]);
    assert.equal(b.onyukleme.length + b.istek.length, 0, "baş betiği yalnız sınıf koyar");
  }
  assert.match(yapi, /const basStil = '<style>html\.vt-kabuksuz #root>\[data-kabuk\]\{display:none\}<\/style>'/);
  assert.ok(yapi.includes("`<meta charset=\"UTF-8\" />\\n    ${bas}\\n    ${basStil}`"), "baş betiği ve kuralı <head>'in başında, her derlemede");
  assert.ok(oku("../../src/features/vitrin/VitrinKabugu.tsx").includes('<div className="vt" data-kabuk="">'));
  for (const d of ["Vitrin.tsx", "Yontem.tsx", "Fiyatlandirma.tsx"]) {
    assert.ok(!oku(`../../src/features/vitrin/${d}`).includes("data-kabuk"), `${d}: React ağacında data-kabuk olmamalı`);
    assert.ok(oku(`../../src/features/vitrin/${d}`).includes('<div className="vt">'), `${d}: kök sınıfı kabukla aynı`);
  }
  const html = oku("../../index.html");
  assert.ok(html.includes('<meta charset="UTF-8" />') && html.includes('<div id="root"></div>'), "eklentinin bağlandığı işaretler");
});

test("panel geçişleri: ekran değişimleri startTransition içinde, tek kalıcı Suspense + kabuk içi Suspense", () => {
  const app = oku("../../src/App.tsx");
  // 24.10 Portföy geçiş turu: vurgu acil (setSecili), içerik geçiş — startTransition yine zorunlu
  // 18.11 gezinme (Parti A #1): parça inmişse geçiş; soğuksa önce parça (iskelet gösterilir), sonra geçiş — ikisi de startTransition
  assert.match(app, /const gec = \(\) => startTransition\(\(\) => \{ setSayfa\(s\); setBekleyen\(null\); \}\);/);
  assert.match(app, /if \(PARCALAR\[s\]\.hazirMi\(\)\) gec\(\);/);
  assert.match(app, /setSayfa=\{sayfaSec\}/);
  assert.doesNotMatch(app.replace(/startTransition\(\(\) => [^;\n]*\);/g, ""), /[^.]set(Sayfa|Girdi)\((true|"[a-z]+")\)/, "geçiş dışı ekran değişimi");
  assert.match(app, /if \(kusak === oturumKusagi\.current\) startTransition\(\(\) => setGirdi\(true\)\);/, "bekleyen giriş araya giren 401'i ezmez");
  assert.match(app, /startTransition\(\(\) => setGorunum\("giris"\)\)/);
  assert.match(app, /startTransition\(\(\) => \{ setGirdi\(false\); setGorunum\("giris"\); setGirisNo\(\(n\) => n \+ 1\); \}\)/);
  assert.match(app, /<Giris key=\{girisNo\}/);
  assert.equal((app.match(/<Suspense fallback=\{null\}>/g) ?? []).length, 2);
  assert.match(app, /return <Suspense fallback=\{null\}>\{icerik\}<\/Suspense>;/);
  assert.match(app, /Promise\.all\(\[Kabuk\.onYukle\(\), GenelBakis\.onYukle\(\)\]\)/);   // v2.608 (Faz 5 F5-B): ilk ekran Genel bakış; Santralim boş zamanda iner
  // giriş ekranı font bekleme listesi: her örnek ASCII + gerekirse Türkçe harf içerir (latin yüzü de istensin)
  const ornek = new Map([...app.matchAll(/document\.fonts\.load\("([^"]+)", "([^"]+)"\)/g)].map((m) => [m[1], m[2]]));
  // 01.01.2027: giriş ekranı vitrinin Solargis katmanında — yalnız IBM Plex Sans ister (vitrinin yerel yüzleri; dört ağırlık). Inter Variable,
  // Inter Tight ve Plex Mono giriş ekranı için İSTENMEZ (Plex Mono yalnız kod/anahtar, tembel iner)
  assert.equal(ornek.size, 4);
  for (const [f, s] of ornek) assert.match(s, /[A-Za-z]/, f);
  for (const a of ["400", "500", "600", "700"]) assert.match(ornek.get(`${a} 16px 'IBM Plex Sans'`) ?? "", /[ğşİ]/, a);
  assert.doesNotMatch(app, /fonts\.load\("[^"]*(IBM Plex Mono|Inter Tight|Inter Variable)/);
  assert.match(oku("../../src/features/giris/Giris.tsx"), /if \(r === "ok"\) \{ onGiris\(\); return; \}/);
  assert.match(oku("../../src/features/sayfalar/Digerleri.tsx"), /if \(tahminlereGit\) \{ tahminlereGit\(\);/);
});

test("yayın sonrası parça hatası: bir kez yenile, döngü yok, hata sınırı uygulamayı sarar", () => {
  const m = oku("../../src/main.tsx");
  assert.match(m, /window\.addEventListener\('vite:preloadError', \(e\) => \{/);
  assert.match(m, /if \(sessionStorage\.getItem\(YENILE\)\) return\n\s*sessionStorage\.setItem\(YENILE, '1'\)/);
  assert.ok(m.indexOf("e.preventDefault()") > m.indexOf("sessionStorage.setItem(YENILE, '1')"), "bayrak yenilemeden önce yazılır");
  assert.match(m, /sessionStorage\.removeItem\(YENILE\) \} catch \{ \/\* depo yok \*\/ \} \}, 10000\)/);
  assert.match(m, /if \(yenileniyor\) return null/);
  assert.match(m, /<HataSiniri>\s*<App \/>\s*<\/HataSiniri>/);
});

test("kabuktan devir: kabuk varken React ilk içerikli boyama bildirimini bekler; gizli sekme / API yok / 1 sn emniyet", () => {
  const m = oku("../../src/main.tsx");
  assert.match(m, /if \(!kok\.firstElementChild \|\| document\.visibilityState !== 'visible' \|\| window\.location\.hash\) return false/, "çapalı açılış beklemez");
  assert.match(m, /if \(performance\.getEntriesByName\('first-contentful-paint', 'paint'\)\.length > 0\) return false/, "bildirim zaten varsa beklenmez");
  assert.match(m, /g\.observe\(\{ type: 'paint', buffered: true \}\)/);
  assert.match(m, /getEntriesByName\('first-contentful-paint'\)\.length === 0\) return\n\s*g\.disconnect\(\)\n\s*baslat\(\)/, "geri çağrıda ek zamanlayıcı yok; render() zaten zamanlar");
  assert.match(m, /window\.setTimeout\(\(\) => \{ g\.disconnect\(\); baslat\(\) \}, 1000\)/);
  assert.doesNotMatch(m, /requestAnimationFrame/, "rAF gizli sekmede çalışmaz, sunumdan önce döner");
});

test("hafiflik: vitrinde video, raster ve illüstrasyon yok; ilk ekran durumsuz; kabuk dolgusu yalnız ince işaretçide", () => {
  const kok = new URL("../../src/features/vitrin/", import.meta.url);
  const gez = (d: URL): string[] => readdirSync(d, { withFileTypes: true }).flatMap((g) => (g.isDirectory() ? gez(new URL(g.name + "/", d)) : [fileURLToPath(new URL(g.name, d))]));
  const dosyalar = gez(kok);
  // depoda vitrin için yalnız kaynak ve yazı tipi kalır: eski 36 MB hero videosu, poster, 14 levha ve bulut fotoğrafları kalktı
  for (const d of dosyalar) assert.doesNotMatch(d, /\.(mp4|webm|mov|webp|avif|png|jpe?g|gif|svg)$/i, `${d}: medya dosyası`);
  const toplam = dosyalar.reduce((t, d) => t + statSync(d).size, 0);
  assert.ok(toplam < 400_000, `vitrin klasörü ${toplam} bayt (yazı tipleri dâhil)`);
  const fontBoy = dosyalar.filter((d) => /plex-sans-(latin|tr)-(400|600|700)\.woff2$/.test(d)).reduce((t, d) => t + statSync(d).size, 0);
  assert.ok(fontBoy < 90_000, `ilk ekran için ön yüklenen altı yazı tipi dosyası ${fontBoy} bayt`);
  assert.equal(existsSync(new URL("../../public/vitrin/og.png", import.meta.url)), true);
  // hero, rakam bandı ve pano dosyaları durumsuz: kabuk (derlemede HTML) ile React aynı çizer
  for (const ad of ["Hero.tsx", "RakamBandi.tsx", "UrunGorselleri.tsx"]) assert.doesNotMatch(oku(`../../src/features/vitrin/${ad}`), /useEffect|useState|useRef|window\.|document\./, `${ad}: durum ya da tarayıcı nesnesi`);
  // canlı grafiklerin durumu tek kancada toplanır; ilk karesi görünümün açılış durumudur (kabuk = React'in ilk karesi) ve tarayıcı
  // nesnelerine yalnız etki içinde dokunur (sunucuda çizilebilir). Tuval çizicisi ve model dosyaları saf kalır.
  const kanca = oku("../../src/features/vitrin/grafikler/useCanliOynatma.ts");
  assert.match(kanca, /useState<\{ model: GorunumModeli; durum: OynatmaDurumu \}>\(\(\) => \(\{ model: ayar\.model, durum: ilkDurum\(ayar\.model\) \}\)\)/);
  assert.match(kanca, /useLayoutEffect\(\(\) => \{/);
  for (const ad of ["cizim.ts", "gorunum.ts", "olcek.ts", "oynatma.ts", "temsiliVeri.ts", "bicim.ts"]) assert.doesNotMatch(oku(`../../src/features/vitrin/grafikler/${ad}`), /window\.|document\.|requestAnimationFrame|from "react"/, `${ad}: saf modül`);
  assert.equal((oku("../../src/features/vitrin/grafikler/Tuval.tsx").match(/useCanliOynatma\(/g) ?? []).length + (oku("../../src/features/vitrin/grafikler/HeroKonsol.tsx").match(/useCanliOynatma\(/g) ?? []).length, 2, "kanca iki yerde: ürün panosu ve hero konsolu");
  // CSS canlandırması yok: içerik hiçbir koşulda gizli başlamaz; grafiğin hareketi tek requestAnimationFrame saatindedir
  // (ekran dışında durur, hareket azaltma tercihinde hiç çalışmaz — grafik-oynatma testi)
  const css = oku("../../src/features/vitrin/vitrin.css");
  assert.doesNotMatch(css, /data-canlan|is-bekliyor|@keyframes|animation:/);
  // dış grafik kütüphanesi vitrine girmez (panelin echarts'ı ayrı tembel parçadadır)
  for (const d of dosyalar.filter((x) => /\.tsx?$/.test(x))) assert.doesNotMatch(readFileSync(d, "utf8"), /from "(echarts|chart\.js|recharts|d3)[^"]*"/, d);
  for (const d of dosyalar.filter((x) => /\.tsx$/.test(x))) assert.doesNotMatch(readFileSync(d, "utf8"), /data-canlan/, d);
  assert.match(css, /@media \(pointer: fine\) \{\n\s*\.vt \.vt-kabuk-dolgu \{ height: 100vh; \}\n\}/);
  assert.ok(oku("../../src/features/vitrin/VitrinKabugu.tsx").includes('className="vt-kabuk-dolgu"'));
  assert.ok(!oku("../../src/features/vitrin/Vitrin.tsx").includes("vt-kabuk-dolgu"), "dolgu yalnız kabukta");
});

test("çapalı açılış: sayfalar arası çapa düzeltmesi iki sayfada da kurulu", () => {
  for (const d of ["Vitrin.tsx", "Yontem.tsx", "Fiyatlandirma.tsx"]) assert.match(oku(`../../src/features/vitrin/${d}`), /useCapaKaydir\(\);/, d);
  assert.match(oku("../../src/features/vitrin/vitrin.css"), /\.vt \[id\] \{ scroll-margin-top: 76px; \}/);
});

test("kararlar: HTTP/3 için UDP 443 yayınlanır", () => {
  assert.match(oku("../../../docker-compose.yml"), /- "443:443\/udp"/);
});
