/** Faz 2 (25.12.2026) — tasarım sistemi bekçisi. Rapor paleti panel kabuğunun (müşteri paneli ve platform) TEK jeton katmanıdır (index.css ilk iki blok);
 *  giriş ekranları (platform giriş kapısı dâhil) ve vitrin Faz 2 öncesi değerlerde sabittir; her metin mürekkebi her yüzeyde WCAG 2.1 AA (≥ 4,5 : 1) verir.
 *  26.12.2026 (ürün sahibi kararı): platform kabuğu Solargis standardına alındı; sabit yüz seçicisinden çıktı, giriş ve vitrin bekçileri aynen durur.
 *  Kaynak metni ve hesap: tarayıcı gerekmez. Değerler ürün sahibinin onayladığı tasarımdan gelir; değişiklik bu dosyayla birlikte yapılır.
 *  26.12.2026 (Solargis PDF standardı, ürün sahibi kararı): değerler Masaüstündeki üç Solargis Evaluate PDF'inden ÖLÇÜLEREK güncellendi
 *  (referans/solargis-pdf.md): köşe 0 / 2 px, tek tip ölçeği, PDF çizgi ve mürekkep tonları, gölgesiz menü. Kontrast ve yükleme kuralları aynen. */
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { register } from "node:module";
import test from "node:test";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);   // ortak bileşenler Node'da çizilir (stil içe aktarmazlar)

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const { Rozet, Cip } = await import("../../src/ui/Rozet.tsx");
const { Dugme } = await import("../../src/ui/Dugme.tsx");
const { Girdi, Alan } = await import("../../src/ui/Girdi.tsx");
const { OnayKutusu } = await import("../../src/ui/OnayKutusu.tsx");
const { Tablo, TabloEtiketi } = await import("../../src/ui/Tablo.tsx");
const { Kart } = await import("../../src/ui/Kart.tsx");
const { Bilgi } = await import("../../src/ui/Bilgi.tsx");
const { Acilir } = await import("../../src/ui/Acilir.tsx");
const { sinif } = await import("../../src/ui/sinif.ts");

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const css = oku("../../src/index.css");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "");
const blok = (bas: string) => { const i = css.indexOf(bas); assert.ok(i >= 0, `blok bulunamadı: ${bas}`); return yorumsuz(css.slice(i, css.indexOf("\n}", i))); };
const jetonlar = (b: string) => new Map([...b.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()] as const));
/** Rapor diliyle yazılan stil dosyaları (yeniden tasarlanan her ekranın CSS'i buraya eklenir). */
const RAPOR_STILLERI = ["../../src/ui/ui.css", "../../src/features/santralim/veriSaha.css", "../../src/shell/rapor.css", "../../src/features/genel/genelBakis.css", "../../src/features/yonetim/platform.css"];
const SABIT_ACIK_SECICI = ':root:where(:has(.giris), :has(.vt)) {';
const SABIT_KOYU_SECICI = '[data-tema="koyu"]:where(:has(.giris), :has(.vt)) {';
const ACIK = jetonlar(blok(":root {")), KOYU = jetonlar(blok('[data-tema="koyu"] {'));
const SABIT_ACIK = jetonlar(blok(SABIT_ACIK_SECICI)), SABIT_KOYU = jetonlar(blok(SABIT_KOYU_SECICI));

// ---- renk hesabı (WCAG 2.1) ----
type Renk = { r: number; g: number; b: number; a: number };
const renk = (v: string): Renk => {
  const h = /^#([0-9a-f]{6})$/i.exec(v);
  if (h) return { r: parseInt(h[1].slice(0, 2), 16), g: parseInt(h[1].slice(2, 4), 16), b: parseInt(h[1].slice(4, 6), 16), a: 1 };
  const m = /^rgba?\(([^)]+)\)$/.exec(v); assert.ok(m, `renk çözülemedi: ${v}`);
  const p = m[1].split(",").map((x) => Number(x.trim())); return { r: p[0], g: p[1], b: p[2], a: p[3] ?? 1 };
};
const ustune = (ust: Renk, alt: Renk): Renk => ({ r: ust.r * ust.a + alt.r * (1 - ust.a), g: ust.g * ust.a + alt.g * (1 - ust.a), b: ust.b * ust.a + alt.b * (1 - ust.a), a: 1 });
const parlaklik = (c: Renk) => { const f = (v: number) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
const kontrast = (a: Renk, b: Renk) => { const x = parlaklik(a), y = parlaklik(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };

test("rapor paleti: müşteri panelinin açık ve koyu yüzü onaylı değerlerde", () => {
  const beklenen: [string, string, string][] = [
    ["--zemin", "#F4F5F7", "#0E1826"], ["--kart", "#FFFFFF", "#16253B"], ["--yan", "#FFFFFF", "#16253B"],
    ["--dolgu", "#EDEFF1", "#20324C"], ["--dolgu-hafif", "#F4F5F7", "#1B2B43"],
    ["--metin", "#000000", "#F4F5F7"], ["--ikincil", "#555555", "#D0D5DB"], ["--soluk", "#656565", "#A5ADBA"], ["--silik", "#767676", "#A5ADBA"],
    ["--kenar", "#D0D5DB", "#364863"], ["--kenar-guclu", "#AAAAAA", "#4B5B75"], ["--kenar-hafif", "#E6E6E6", "#2A3A54"], ["--kenar-kontrol", "#777777", "#7C8BA4"],
    ["--vurgu", "#16253B", "#F4F5F7"], ["--vurgu-ustu", "#FFFFFF", "#16253B"], ["--vurgu-2", "#364863", "#D0D5DB"], ["--vurgu-metin", "#364863", "#DCE8FF"], ["--odak", "#16253B", "#BED2FA"],
    ["--basari-metin", "#166534", "#7BD9A3"], ["--uyari-amber-metin", "#8A5206", "#E3B06A"], ["--hata", "#CC0000", "#FF9A9A"],
    ["--pasif-metin", "#6E6E6E", "#8D9AB1"], ["--menu-zemin", "#FFFFFF", "#20324C"], ["--chart-surface", "#FFFFFF", "#16253B"],
    // Solargis PDF standardı (26.12.2026): PDF'ten ölçülen yeni jetonlar
    ["--tablo-bas", "#EEEEEE", "#20324C"], ["--kural", "#333333", "#A5ADBA"], ["--mercan", "#E44848", "#E44848"], ["--mercan-metin", "#C93232", "#E69494"],
  ];
  for (const [j, acik, koyu] of beklenen) { assert.equal(ACIK.get(j), acik, `${j} açık`); assert.equal(KOYU.get(j), koyu, `${j} koyu`); }
  // rapor dili jetonlarının hepsi iki yüzde de tanımlı (koyu yüz açık değeri miras almaz)
  for (const j of ["--dolgu", "--dolgu-hafif", "--silik", "--kenar-guclu", "--kenar-hafif", "--vurgu-2", "--vurgu-ustu", "--baglanti-ustu", "--odak", "--halka", "--pasif-metin", "--pasif-zemin", "--pasif-kenar",
    "--iz", "--bant", "--bant-kenar", "--menu-zemin", "--menu-kenar", "--menu-etkin", "--golge-menu", "--golge-kutu", "--hata", "--tablo-bas", "--kural", "--mercan", "--mercan-metin"]) { assert.ok(ACIK.has(j), `${j} açık yüzde yok`); assert.ok(KOYU.has(j), `${j} koyu yüzde yok`); }
});

test("panel kabuğu dışındaki yüzler (giriş ekranları, vitrin) Faz 2 öncesi değerleri okur; platform kabuğu müşteri paneliyle aynı jetonları okur", () => {
  // Faz 2'de değeri değişen her jetonun ESKİ değeri. Bu tablo dondurulmuştur: giriş ekranları ve vitrin yeniden tasarlanana dek değişmez.
  const ESKI_ACIK: Record<string, string> = {
    "--vurgu": "#1E40AF", "--vurgu-metin": "#1E40AF", "--vurgu-zemin": "rgba(30,64,175,.08)", "--vurgu-r": "30,64,175", "--basari-zemin": "#E8F3EC", "--kritik-metin": "#FFFFFF",
    "--uyari-amber-zemin": "#FBF0DC", "--amber-zemin": "#FDF1DE", "--uyari-zemin": "#FBEEEA", "--zemin": "#EAEEF5", "--kart": "#FFFFFF", "--yuzey": "rgba(17,24,39,.05)", "--yuzey2": "rgba(17,24,39,.09)",
    "--metin": "#111827", "--ikincil": "#3B4458", "--soluk": "#5F6982", "--kenar": "#D2D9E6", "--izgara": "rgba(11,14,21,.12)", "--kenar-kontrol": "#7A808C",
    "--yan": "#F3F5FA", "--yan-metin": "#3B4458", "--yan-cizgi": "rgba(11,14,21,.12)", "--kbd-metin": "var(--soluk)", "--chart-surface": "#FFFFFF",
    // Adım 2: yazı tipi ve köşe (koyu blok bunları tanımlamaz; açık değer iki temada geçerlidir)
    "--font": "'Inter Variable', 'Inter', system-ui, -apple-system, sans-serif", "--display": "'Inter Variable', 'Inter', system-ui, -apple-system, sans-serif",
    "--r": "8px", "--rk": "12px", "--r-hap": "999px",
    // Solargis PDF standardı (26.12.2026): müşteri panelinde değişen ölçek, çizgi, gölge, durum ve grafik jetonlarının önceki değerleri
    "--kenar-hafif": "#E4E7EA", "--pasif-kenar": "#D2D6DC", "--iz": "#C3C8D0", "--bant-kenar": "#D2D6DC", "--golge-menu": "0 4px 14px rgba(0,0,0,.12)",
    "--golge-kutu": "0 6px 20px rgba(0,0,0,.14)", "--notr": "#64748B", "--notr-acik": "#94A3B8", "--notr-r": "100,116,139", "--kritik": "#B3452B", "--uyari": "#B3452B",
    "--uyari-metin": "#B3452B", "--t-buyuk": "32px", "--t-baslik": "28px", "--t-bolum": "21px", "--t-kart": "16px", "--t-govde": "15px", "--t-ikincil": "13.5px", "--t-etiket": "12.5px",
    "--t-kod": "13px", "--t-veri": "14px", "--t-tablo": "14px", "--t-tablo-dar": "13px", "--t-sayfa-alt": "14.5px", "--t-kunye-etiket": "14px", "--t-kunye-sayi": "16px", "--t-nav": "15px",
    "--t-telemetri": "12.5px", "--w-baslik": "650", "--w-sayi": "550", "--w-etiket": "450", "--t-kpi-grafik": "24px", "--t-kpi-birincil": "40px", "--chart-p50-future": "#2D6FB5",
    "--chart-p50-past": "#5F8BC0", "--chart-p50-strong": "#1B4F8F", "--chart-band-future": "rgba(45,111,181,.20)", "--chart-band-future-edge": "#2D6FB5",
    "--chart-band-past": "rgba(45,111,181,.12)", "--chart-band-past-edge": "#5F8BC0", "--chart-band2-future": "rgba(45,111,181,.42)", "--chart-band2-past": "rgba(45,111,181,.26)",
    "--chart-limit": "#5C6880", "--chart-limit-tint": "rgba(92,104,128,.10)", "--chart-sature-tint": "rgba(92,104,128,.24)", "--chart-now": "#6B7789", "--chart-daybreak": "rgba(11,14,21,.26)",
    "--chart-grid": "rgba(11,14,21,.13)", "--chart-baseline": "rgba(11,14,21,.38)", "--chart-axis-text": "#5B6270", "--chart-unit": "#5B6270", "--chart-muted": "#5B6270",
    "--chart-gece": "rgba(11,14,21,.07)", "--chart-gun-cift": "rgba(11,14,21,.035)", "--chart-gece-raf": "rgba(11,14,21,.55)", "--ch-cubuk": "#4C9A6E", "--ch-dusuk": "#7F8B9A",
    "--ch-eksik": "rgba(100,116,139,.18)", "--ch-gy-yaz": "#16A34A", "--ch-gy-eki": "#5C6880", "--ch-gy-kis": "#66738A", "--vurgu-2": "#364863", "--chart-actual": "#C27803",
    // KPI tonu (parcalar.tsx Kpi): sabit yüzlerde önceki yumuşak geçişli dolgu ve 1 px çizgi; panel kabuğunda düz yüzey + 3 px üst durum çizgisi
    "--kpi-ton-amber": "linear-gradient(180deg, var(--amber-zemin) 0%, var(--kart) 72%)", "--kpi-ton-uyari": "linear-gradient(180deg, var(--uyari-zemin) 0%, var(--kart) 72%)", "--kpi-ton-cizgi": "1px", "--cubuk-vurgu": "#166534",
  };
  const ESKI_KOYU: Record<string, string> = {
    "--vurgu": "#7FA6FF", "--vurgu-metin": "#9DBBFF", "--vurgu-zemin": "rgba(127,166,255,.12)", "--vurgu-r": "127,166,255", "--basari-zemin": "rgba(123,217,163,.12)", "--kritik-metin": "#090D16",
    "--uyari-amber-zemin": "#2A2416", "--amber-zemin": "#2A2014", "--uyari-zemin": "#2E1A16", "--zemin": "#090D16", "--kart": "#1A1F2E", "--yuzey": "rgba(255,255,255,.07)", "--yuzey2": "rgba(255,255,255,.11)",
    "--metin": "#F2F4F8", "--ikincil": "#B7BFCF", "--soluk": "#9AA3B5", "--kenar": "#2F3749", "--izgara": "rgba(255,255,255,.11)", "--kenar-kontrol": "rgba(255,255,255,.38)",
    "--yan": "#0F1420", "--yan-metin": "#B7BFCF", "--yan-cizgi": "rgba(255,255,255,.10)", "--kbd-metin": "#9AA3B5", "--chart-surface": "#181B23", "--cubuk-vurgu": "#86EFAC",
    // Solargis PDF standardı (26.12.2026)
    "--kenar-hafif": "#2A3A54", "--pasif-kenar": "#2F4160", "--iz": "#4B5B75", "--bant-kenar": "#4B5B75", "--golge-menu": "0 6px 18px rgba(0,0,0,.45)", "--golge-kutu": "none",
    "--notr": "#7C8BA1", "--notr-acik": "#94A3B8", "--notr-r": "124,139,161", "--kritik": "#E9846A", "--uyari-metin": "#E9846A", "--chart-p50-future": "#7CB1E8", "--chart-p50-past": "#5E8DBF",
    "--chart-p50-strong": "#9CC7F2", "--chart-band-future": "rgba(124,177,232,.26)", "--chart-band-future-edge": "#7CB1E8", "--chart-band-past": "rgba(124,177,232,.15)",
    "--chart-band-past-edge": "#5E8DBF", "--chart-band2-future": "rgba(124,177,232,.48)", "--chart-band2-past": "rgba(124,177,232,.30)", "--chart-limit": "#93A2B4",
    "--chart-limit-tint": "rgba(147,162,180,.10)", "--chart-sature-tint": "rgba(147,162,180,.26)", "--chart-now": "#A3A9B4", "--chart-daybreak": "rgba(255,255,255,.26)",
    "--chart-grid": "rgba(255,255,255,.14)", "--chart-baseline": "rgba(255,255,255,.34)", "--chart-axis-text": "#A3A9B4", "--chart-unit": "#A3A9B4", "--chart-muted": "#A3A9B4",
    "--chart-gece": "rgba(255,255,255,.09)", "--chart-gun-cift": "rgba(255,255,255,.045)", "--chart-gece-raf": "rgba(255,255,255,.55)", "--ch-cubuk": "#34A06A", "--ch-dusuk": "#5E6C7E",
    "--ch-eksik": "rgba(124,139,161,.18)", "--ch-gy-yaz": "#22C55E", "--ch-gy-eki": "#A3A9B4", "--ch-gy-kis": "#8290A3", "--vurgu-2": "#D2D6DC", "--chart-actual": "#E8940A",
  };
  assert.deepEqual(Object.fromEntries(SABIT_ACIK), ESKI_ACIK, "açık sabit blok = Faz 2 öncesi değerler");
  assert.deepEqual(Object.fromEntries(SABIT_KOYU), ESKI_KOYU, "koyu sabit blok = Faz 2 öncesi değerler");
  // sabit bloklar gerçekten gerekli: listedeki her jeton müşteri panelinde en az bir yüzde farklı değerde
  for (const j of Object.keys(ESKI_ACIK)) assert.ok(ACIK.get(j) !== ESKI_ACIK[j] || (j in ESKI_KOYU && KOYU.get(j) !== ESKI_KOYU[j]), `${j} sabit blokta ama müşteri panelinde değişmemiş`);
  // basamak: iki sabit blok ana blokların ARDINDAN ve platform giriş kapısının kendi bloklarından ÖNCE gelir; :where() ek özgüllük taşımaz,
  // böylece giriş kapısının [data-yuz="platform"]:has(.giris) blokları eskisi gibi üstüne yazar
  const sira = [css.indexOf(":root {"), css.indexOf('[data-tema="koyu"] {'), css.indexOf(SABIT_ACIK_SECICI), css.indexOf(SABIT_KOYU_SECICI), css.indexOf(':root[data-yuz="platform"]:has(.giris) {')];
  assert.ok(sira.every((x) => x >= 0), "bloklar var"); assert.deepEqual([...sira].sort((a, b) => a - b), sira, "blok sırası");
  // sabit seçici başka hiçbir kuralda kullanılmaz (panel kuralı yanlışlıkla sabit yüze bağlanmasın) ve panel kabuğunu kapsamaz
  assert.equal(css.split(':where(:has(.giris), :has(.vt))').length - 1, 2);
  assert.doesNotMatch(SABIT_ACIK_SECICI + SABIT_KOYU_SECICI, /kabuk|platform/, "platform kabuğu sabit yüz değildir (26.12.2026)");
  // 26.12.2026: index.css'te platforma özgü her kural giriş kapısına (.giris) kapsamlıdır: kabuk, müşteri paneliyle aynı jetonları ve rapor katmanını okur
  const platformSecicileri = [...yorumsuz(css).matchAll(/[^{}]*\[data-yuz="platform"\][^{}]*\{/g)].map((m) => m[0].trim());
  assert.ok(platformSecicileri.length >= 3, `platform giriş kapısı kuralı: ${platformSecicileri.length}`);
  for (const sec of platformSecicileri) for (const kol of sec.split(",")) if (/data-yuz="platform"/.test(kol)) assert.match(kol, /^\s*:root\[data-yuz="platform"\](\[data-tema="acik"\])?:has\(\.giris\)/, `index.css: giriş kapısı dışında platform kuralı «${kol.trim().slice(0, 90)}»`);
});

test("kontrast tabanı (WCAG 2.1 AA): her metin mürekkebi her yüzeyde ≥ 4,5 : 1; kontrol sınırı ve odak ≥ 3 : 1 — açık ve koyu", () => {
  const dusuk: string[] = []; const enKucuk: string[] = [];
  for (const [ad, j] of [["açık", ACIK], ["koyu", KOYU]] as const) {
    const al = (n: string) => { const v = j.get(n); assert.ok(v, `${n} ${ad} yüzde yok`); return renk(v); };
    const kart = al("--kart"), zemin = al("--zemin");
    const yuzeyler: [string, Renk][] = [
      ["zemin", zemin], ["kart", kart], ["yan", al("--yan")], ["dolgu", al("--dolgu")], ["dolgu-hafif", al("--dolgu-hafif")], ["bant", al("--bant")], ["menü", al("--menu-zemin")], ["tablo başlığı", al("--tablo-bas")],
      ["kart + yüzey", ustune(al("--yuzey"), kart)], ["kart + yüzey2", ustune(al("--yuzey2"), kart)], ["zemin + yüzey", ustune(al("--yuzey"), zemin)], ["zemin + yüzey2", ustune(al("--yuzey2"), zemin)],
      ["kart + vurgu tinti", ustune(al("--vurgu-zemin"), kart)],
    ];
    let min = 99;
    const olc = (mAd: string, m: Renk, yAd: string, y: Renk, esik: number) => { const k = kontrast(m, y); if (k < min) min = k; if (k < esik) dusuk.push(`${ad} ${mAd} / ${yAd} ${k.toFixed(2)} < ${esik}`); };
    for (const m of ["--metin", "--ikincil", "--soluk", "--vurgu-metin"]) for (const [yAd, y] of yuzeyler) olc(m, al(m), yAd, y, 4.5);
    olc("--metin", al("--metin"), "menü etkin satır", al("--menu-etkin"), 4.5);
    olc("--silik", al("--silik"), "kart", kart, 4.5);                                               // yalnız kart yüzeyinde kullanılır
    olc("--hata", al("--hata"), "kart", kart, 4.5); olc("--hata", al("--hata"), "zemin", zemin, 4.5);
    for (const [yAd, y] of [["kart", kart], ["zemin", zemin], ["dolgu", al("--dolgu")]] as const) olc("--mercan-metin", al("--mercan-metin"), yAd, y, 4.5);   // mercan METİNDE bu tonla yazılır
    olc("--uyari-metin", al("--uyari-metin"), "kritik etiket zemini", ustune(al("--uyari-zemin"), kart), 4.5);                                        // sakin kritik etiket
    olc("--mercan", al("--mercan"), "kart (grafik nesnesi)", kart, 3); olc("--kural", al("--kural"), "kart", kart, 3);
    olc("--basari-metin", al("--basari-metin"), "başarı zemini", ustune(al("--basari-zemin"), kart), 4.5);
    olc("--uyari-amber-metin", al("--uyari-amber-metin"), "uyarı zemini", ustune(al("--uyari-amber-zemin"), kart), 4.5);
    olc("--pasif-metin", al("--pasif-metin"), "pasif zemin", al("--pasif-zemin"), 4.5);
    olc("--vurgu-ustu", al("--vurgu-ustu"), "vurgu dolgusu", al("--vurgu"), 4.5); olc("--vurgu-ustu", al("--vurgu-ustu"), "vurgu ikinci ton", al("--vurgu-2"), 4.5);
    for (const [yAd, y] of [["kart", kart], ["zemin", zemin]] as const) { olc("--kenar-kontrol", al("--kenar-kontrol"), yAd, y, 3); olc("--odak", al("--odak"), yAd, y, 3); }
    enKucuk.push(`${ad} en küçük ${min.toFixed(2)}`);
  }
  console.log("  " + enKucuk.join(" · "));
  assert.deepEqual(dusuk, [], "eşiğin altında kalan çiftler:\n" + dusuk.join("\n"));
  // --silik'in zeminde yetmediği ölçülüdür: kural «yalnız kart üstü» bu yüzden var (açık zeminde 4,5'in altında)
  assert.ok(kontrast(renk(ACIK.get("--silik")!), renk(ACIK.get("--zemin")!)) < 4.5);
});

test("yazı tipi: müşteri paneli IBM Plex Sans; dosyalar yalnız panel kabuğuyla inen tembel parçada (vitrin ve giriş demeti yüklemez)", () => {
  const YIGIN = "'IBM Plex Sans', 'Inter Variable', 'Inter', 'Helvetica Neue', Arial, system-ui, sans-serif";
  assert.equal(ACIK.get("--font"), YIGIN); assert.equal(ACIK.get("--display"), YIGIN, "başlık ve gövde tek aile");
  assert.ok(!KOYU.has("--font") && !KOYU.has("--display"), "aile temaya göre değişmez");
  assert.match(ACIK.get("--mono")!, /^'IBM Plex Mono'/, "mono yalnız kod / anahtar / kimlik (değişmedi)");
  // tek yükleme yeri: shell/panelStil.ts (kendi tembel parçası). Kabuk.tsx giriş demetindedir (SAYFALAR ve logo sabit içe aktarılır): içe aktarım oraya konmaz.
  const stil = oku("../../src/shell/panelStil.ts");
  assert.deepEqual([...stil.matchAll(/^import "(@fontsource\/[^"]+)";$/gm)].map((m) => m[1]), ["400", "500", "600", "700"].map((a) => `@fontsource/ibm-plex-sans/${a}.css`), "dört ağırlık, toplu dosyalar (unicode-range'li)");
  assert.doesNotMatch(stil, /fonts\.(googleapis|gstatic)\.com|latin(-ext)?(-\d{3})?\.css/, "üçüncü taraf yok; tek alt küme dosyası yok");
  const app = oku("../../src/App.tsx");
  assert.equal(app.split('import("./shell/panelStil")').length - 1, 1, "App.tsx tembel içe aktarır");
  assert.doesNotMatch(app, /^import [^\n]*panelStil/m, "sabit içe aktarım yok");
  assert.match(app, /const Kabuk = tembel\(\(\) => Promise\.all\(\[import\("\.\/shell\/Kabuk"\), panelYazilari\(\)\]\)\.then\(\(\[m\]\) => m\.Kabuk\)\);/, "yazılar panel kabuğuyla birlikte iner");
  assert.match(app, /window\.setTimeout\(coz, 1200\)/, "yazı beklemesi en çok 1,2 sn");
  for (const giris of ["../../index.html", "../../src/main.tsx", "../../src/fontlar.ts", "../../src/index.css", "../../src/shell/Kabuk.tsx", "../../src/features/vitrin/fontlar.ts", "../../src/features/vitrin/Vitrin.tsx",
    "../../src/features/vitrin/vitrin.css", "../../src/features/giris/Giris.tsx", "../../src/features/giris/ParolaYenile.tsx", "../../src/features/yonetim/PlatformGiris.tsx"]) assert.doesNotMatch(giris.endsWith(".css") ? yorumsuz(oku(giris)) : oku(giris), /ibm-plex-sans|panelStil|platformStil/, `${giris}: Plex Sans yüklemez`);
  // 26.12.2026 (ürün sahibi kararı): platform kabuğu da Plex Sans'ta. Aynı tembel parça, YALNIZ oturum açıldıktan sonra istenir (features/yonetim/platformStil.ts);
  // platform giriş kapısı (PlatformGiris.tsx, yukarıdaki listede) yüklemez. Yonetim.tsx parçayı doğrudan içe aktarmaz: tek yol platformStili().
  const platformStil = oku("../../src/features/yonetim/platformStil.ts"), yonetimKok = oku("../../src/features/yonetim/Yonetim.tsx");
  assert.match(platformStil, /return import\("\.\.\/\.\.\/shell\/panelStil"\)\s*\.then\(\(\) => import\("\.\/platform\.css"\)\)/, "aynı tembel parça, ardından platform yerleşimi");
  assert.doesNotMatch(platformStil, /^import [^\n]*(panelStil|\.css)/m, "sabit içe aktarım yok: giriş kapısı parçayı indirmez");
  assert.match(yonetimKok, /if \(!jeton\) return;\n\s*let canli = true; void platformStili\(\)\.then\(\(\) => \{ if \(canli\) setStilHazir\(true\); \}\);/, "katman yalnız oturum varken istenir");
  assert.match(yonetimKok, /if \(kurulmali\) return <IkiAdimKurulum[^\n]*\n\s*if \(!stilHazir\) return null;/, "kabuk, katman inmeden çizilmez; zorunlu iki adım kurulumu katmanı beklemez");
  assert.doesNotMatch(yonetimKok, /ibm-plex-sans|panelStil|\.css"/, "Yonetim.tsx stil dosyası içe aktarmaz");
});

test("köşe ve ölçek: kap 0 px, kontrol ve etiket 2 px (PDF'in keskin geometrisi); tek tip ölçeği (PDF pt × 1,556); 12 px altı metin yok", () => {
  for (const [j, v] of [["--r", "2px"], ["--rk", "0px"], ["--r-hap", "2px"], ["--r-etiket", "2px"]]) assert.equal(ACIK.get(j), v, j);
  for (const j of ["--r", "--rk", "--r-hap", "--r-etiket"]) assert.ok(parseFloat(ACIK.get(j)!) <= 2, `${j}: müşteri panelinde 2 px üstü köşe yok`);
  const rapor: Record<string, string> = { "--tr-baslik": "22px", "--tr-bolum": "17px", "--tr-etiket": "14px", "--tr-govde": "14px", "--tr-ikincil": "13px", "--tr-tablo": "12.5px", "--tr-kunye": "12px", "--tr-mikro": "12px", "--tr-sayi": "28px" };
  for (const [j, v] of Object.entries(rapor)) assert.equal(ACIK.get(j), v, j);
  // 26.12.2026: on sekiz sayfa tek ölçekte. Eski --t-* adları rapor ölçeğinin değerlerini taşır (ayrı «taşınmamış sayfa» ölçeği kalmadı)
  const tekOlcek: Record<string, string> = { "--t-buyuk": "28px", "--t-baslik": "22px", "--t-bolum": "17px", "--t-kart": "15px", "--t-govde": "14px", "--t-ikincil": "13px", "--t-etiket": "12px",
    "--t-kucuk": "12px", "--t-kod": "12.5px", "--t-veri": "13px", "--t-tablo": "12.5px", "--t-tablo-dar": "12px", "--t-kart-baslik": "17px", "--t-kpi-birincil": "34px" };
  for (const [j, v] of Object.entries(tekOlcek)) assert.equal(ACIK.get(j), v, `${j} tek ölçekte`);
  for (const [eski, yeni] of [["--t-baslik", "--tr-baslik"], ["--t-bolum", "--tr-bolum"], ["--t-govde", "--tr-govde"], ["--t-ikincil", "--tr-ikincil"], ["--t-tablo", "--tr-tablo"], ["--t-buyuk", "--tr-sayi"]]) assert.equal(ACIK.get(eski), ACIK.get(yeni), `${eski} = ${yeni}`);
  // 12 px alt sınırı: ölçek jetonlarının hiçbiri ve rapor diliyle yazılan stil dosyalarındaki hiçbir punto 12'nin altında değil
  for (const [j, v] of ACIK) if (/^--tr?-/.test(j) && /^[\d.]+px$/.test(v)) assert.ok(parseFloat(v) >= 12, `${j} ${v} < 12 px`);
  for (const dosya of RAPOR_STILLERI) {
    const kucuk = [...yorumsuz(oku(dosya)).matchAll(/font-size:\s*([\d.]+)px/g)].map((m) => Number(m[1])).filter((p) => p < 12);
    assert.deepEqual(kucuk, [], `${dosya}: 12 px altı punto`);
  }
});

// ---------------------------------------------------------------- Adım 3: ortak bileşenler (src/ui)
const ciz = (bilesen: unknown, ozellik: Record<string, unknown>, ...cocuk: unknown[]) => renderToStaticMarkup(createElement(bilesen as never, ozellik as never, ...(cocuk as never[])));

test("ortak bileşenler (src/ui): dosyalar, bağımlılık yönü, stil eşleşmesi ve dil listesi", () => {
  const dosyalar = readdirSync(new URL("../../src/ui/", import.meta.url)).sort();
  for (const d of ["Acilir.tsx", "Bilgi.tsx", "Dugme.tsx", "Girdi.tsx", "Kart.tsx", "OnayKutusu.tsx", "Rozet.tsx", "Tablo.tsx", "acilirHesap.ts", "sinif.ts", "ui.css"]) assert.ok(dosyalar.includes(d), `src/ui/${d}`);
  assert.deepEqual(dosyalar.filter((d) => !/\.(tsx?|css)$/.test(d)), [], "src/ui'de yalnız bileşen, saf mantık ve tek stil dosyası durur");
  assert.deepEqual(dosyalar.filter((d) => d.endsWith(".css")), ["ui.css"], "tek stil dosyası");
  const uiCss = yorumsuz(oku("../../src/ui/ui.css")); const tanimli = new Set([...uiCss.matchAll(/\.(ui-[a-z0-9-]+)/g)].map((m) => m[1]));
  const dil = oku("./dil.test.ts");
  for (const d of dosyalar.filter((x) => /\.tsx?$/.test(x))) {
    const k = oku(`../../src/ui/${d}`).replace(/\/\*[\s\S]*?\*\//g, "");
    // bağımlılık yönü: ortak bileşen ekranlara, API'ye ve kabuğa bağlanmaz; stil içe aktarmaz (Node'da çizilebilir, ekranın stil sırasını bozmaz)
    assert.doesNotMatch(k, /from "\.\.\/|\.css"|\bapi\.[a-zA-Z]+\(|fetch\(/, `ui/${d}: yalnız kendi klasöründen ve react'ten içe aktarır; ağ çağrısı yok`);
    for (const m of k.matchAll(/(?<![a-z0-9-])(ui-[a-z0-9-]+)/g)) assert.ok(tanimli.has(m[1]), `ui/${d}: .${m[1]} ui.css'te tanımlı değil`);
    assert.doesNotMatch(k, /(?<![a-z0-9-])vs-[a-z]/, `ui/${d}: ekrana özgü sınıf taşımaz`);
    assert.doesNotMatch(k, /style=\{\{[^}]*(#[0-9a-fA-F]{3,8}|rgba?\()/, `ui/${d}: satır içi ham renk yok`);
    assert.ok(dil.includes(`"ui/${d}"`), `ui/${d} dil listesinde değil (test/panel/dil.test.ts DOSYALAR)`);
  }
  // stil panel kabuğuyla iner; ekran dosyaları ortak stili kendisi yüklemez (sıra: ui.css önce, ekran stili sonra)
  assert.match(oku("../../src/shell/panelStil.ts"), /import "\.\.\/ui\/ui\.css";/);
  for (const giris of ["../../src/main.tsx", "../../src/App.tsx", "../../src/shell/Kabuk.tsx", "../../src/features/santralim/Santralim.tsx", "../../src/features/santralim/VeriSaha.tsx"]) assert.doesNotMatch(oku(giris), /^import [^\n]*ui\.css/m, `${giris}: ui.css'i içe aktarmaz`);
  // ilk taşınan ekran: «Veri ve Saha Bağlantısı» kökü rapor yüzeyi ve bileşenler src/ui'den
  const veri = oku("../../src/features/santralim/VeriSaha.tsx");
  assert.match(veri, /className="ui vs"/, "kök öğe rapor yüzeyi kabı");
  for (const ad of ["Acilir", "Bilgi", "Dugme", "Girdi", "Kart", "OnayKutusu", "Rozet", "Tablo"]) assert.match(veri, new RegExp(`from "\\.\\./\\.\\./ui/${ad}";`), `${ad} src/ui'den`);
  assert.doesNotMatch(veri, /function (VsBilgi|VsKart|TabloEtiketi)\b/, "yerel kopya kalmadı");
  // eski ortak parçalar bu fazda dokunulmadı: ekranlar yeniden tasarlandıkça src/ui'ye geçer
  assert.match(oku("../../src/features/sayfalar/parcalar.tsx"), /export function Kart\(/);
});

test("ortak bileşenler çizim sözleşmesi: sınıf adları, nitelik geçişi ve yerel öğeler", () => {
  assert.equal(sinif("a", false, undefined, " b  c ", null, ""), "a b c");
  assert.equal(ciz(Rozet, { ton: "ok" }, "tamam"), '<span class="ui-rozet ok">tamam</span>');
  assert.equal(ciz(Rozet, { ton: "uyari", sar: true, className: "ek", title: "neden" }, "bekliyor"), '<span class="ui-rozet uyari sar ek" title="neden">bekliyor</span>');
  assert.equal(ciz(Rozet, {}, "nötr"), '<span class="ui-rozet">nötr</span>', "ton yoksa nötr");
  assert.equal(ciz(Cip, { ton: "ok" }, "3 / 3"), '<span class="ui-cip ok">3 / 3</span>');
  assert.equal(ciz(Dugme, { ana: true, kucuk: true, disabled: true }, "Kaydet"), '<button type="button" class="ui-dugme kucuk ana" disabled="">Kaydet</button>');
  assert.equal(ciz(Dugme, { className: "ek" }, "Vazgeç"), '<button type="button" class="ui-dugme ek">Vazgeç</button>', "tür her zaman button: form içinde gönderim yapmaz");
  assert.equal(ciz(Girdi, { hatali: true, placeholder: "ör. 12", defaultValue: "" }), '<input class="ui-girdi hatali" placeholder="ör. 12" value=""/>');
  assert.equal(ciz(Alan, { className: "g2", title: "ipucu" }, "Ad"), '<label class="ui-alan g2" title="ipucu">Ad</label>');
  assert.equal(ciz(OnayKutusu, { className: "g6", title: "açıklama", defaultChecked: true, disabled: true }, " onaylıyorum"),
    '<label class="ui-onay g6" title="açıklama"><input type="checkbox" disabled="" checked=""/> onaylıyorum</label>', "yerel onay kutusu; sınıf ve başlık etikette, gerisi girdide");
  assert.equal(ciz(Tablo, { className: "kart-ici" }, createElement("tbody", null)), '<table class="ui-tablo kart-ici"><tbody></tbody></table>');
  assert.equal(ciz(TabloEtiketi, { no: "2.1", ad: "Saatlik kıyas", ek: "son 24 saat" }), '<div class="ui-tablo-etiket"><b>Tablo 2.1</b><span>Saatlik kıyas</span><span class="ek">son 24 saat</span></div>');
  assert.equal(ciz(Kart, { id: "k1", no: 3, baslik: "Sensörler", vurgulu: true, className: "ek", sag: "sağ" }, createElement("div", { className: "ui-govde" }, "içerik")),
    '<section class="ui-kart vurgulu ek" id="k1" aria-labelledby="k1-baslik"><div class="ui-kart-bas"><h2 id="k1-baslik"><span class="ui-no">3</span>Sensörler</h2><div class="ui-sag">sağ</div></div><div class="ui-govde">içerik</div></section>',
    "kart başlığı bölgeyi adlandırır (aria-labelledby)");
  const bilgi = ciz(Bilgi, { etiket: "Bu ne demek", baslik: "Açıklama" }, "metin");
  assert.match(bilgi, /^<button type="button" class="ui-bilgi" aria-label="Bu ne demek" aria-expanded="false">/); assert.doesNotMatch(bilgi, /ui-kutu|metin/, "kutu yalnız açıkken ve sayfa gövdesinde çizilir");
  const acilir = ciz(Acilir, { value: "a", onChange: () => {}, secenekler: [{ deger: "a", etiket: "Birinci" }, { deger: "b", etiket: "İkinci" }], "aria-label": "Seçim" });
  assert.match(acilir, /^<button type="button" class="ui-girdi ui-acilir" role="combobox" aria-haspopup="listbox" aria-expanded="false" aria-controls="[^"]+" aria-label="Seçim"><span class="ui-acilir-deger">Birinci<\/span>/);
  assert.doesNotMatch(acilir, /ui-menu|<select/, "menü kapalıyken çizilmez; yerel select yok");
});

// ---------------------------------------------------------------- Adım 4: rapor diliyle yazılan stil dosyalarının bekçisi
test("stil bekçisi (src/ui ve yeniden tasarlanan ekranlar): ham renk, jeton dışı gölge, gradyan ve cam yok; jeton tanımlanmaz; her jeton index.css'te", () => {
  // src/ui altındaki her stil dosyası listede olmalı: yeni dosya bekçinin dışında kalamaz. Yeniden tasarlanan her ekranın CSS'i de RAPOR_STILLERI'ne eklenir.
  for (const d of readdirSync(new URL("../../src/ui/", import.meta.url)).filter((x) => x.endsWith(".css"))) assert.ok(RAPOR_STILLERI.includes(`../../src/ui/${d}`), `src/ui/${d} RAPOR_STILLERI listesinde değil`);
  const taban = yorumsuz(css);
  for (const dosya of RAPOR_STILLERI) {
    const k = yorumsuz(oku(dosya));
    assert.doesNotMatch(k, /#[0-9a-fA-F]{3,8}\b/, `${dosya}: onaltılık renk`);
    assert.doesNotMatch(k, /\b(rgb|rgba|hsl|hsla|hwb|lab|lch|oklab|oklch|color)\(/, `${dosya}: renk işlevi (renk yalnız jetondan)`);
    assert.doesNotMatch(k, /(?:color|background|border[a-z-]*|outline|fill|stroke|box-shadow)\s*:[^;}]*\b(white|black|red|green|blue|gray|grey|orange|yellow|navy|silver)\b/, `${dosya}: adlandırılmış renk`);
    assert.doesNotMatch(k, /gradient\(/, `${dosya}: gradyan`);
    assert.doesNotMatch(k, /backdrop-filter|(^|[\s;{])filter\s*:/, `${dosya}: cam, bulanıklık ya da süzgeç gölgesi (drop-shadow)`);
    assert.doesNotMatch(k, /text-shadow/, `${dosya}: metin gölgesi`);
    // gölge: yalnız jetondan (yükseltilmiş iki yüzey: açılır menü ve açıklama kutusu), kaymasız ve bulanıksız halka (odak, seçim, etkin satır imi) ya da none
    for (const m of k.matchAll(/box-shadow:\s*([^;}]+)/g)) {
      assert.match(m[1].trim(), /^(none|var\(--golge-[a-z-]+\)|(inset )?0 0 0 \d+px var\(--[a-z0-9-]+\)|inset -?\d+px 0 0 var\(--[a-z0-9-]+\))$/, `${dosya}: jeton dışı gölge «${m[1].trim()}»`);
    }
    assert.deepEqual([...k.matchAll(/(?:^|[;{\s])(--[a-z0-9-]+)\s*:/g)].map((m) => m[1]), [], `${dosya}: jeton tanımlamaz (tek jeton katmanı index.css)`);
    const kullanilan = new Set([...k.matchAll(/var\((--[a-z0-9-]+)/g)].map((m) => m[1]));
    assert.ok(kullanilan.size >= 15, `${dosya}: jeton kullanımı ${kullanilan.size}`);
    for (const j of kullanilan) { assert.ok(ACIK.has(j), `${dosya}: ${j} index.css açık blokta tanımlı değil`); assert.match(taban, new RegExp(`(?:^|[;{\\s])${j}:\\s`)); }
    // !important yalnız hareket azaltma kuralında
    for (const satir of k.split("\n").filter((s) => s.includes("!important"))) assert.match(satir, /prefers-reduced-motion/, `${dosya}: !important yalnız hareket azaltmada`);
  }
  // bekçi gerçekten ısırıyor: aynı desenler bilinçli bozuk örnekleri yakalar
  for (const bozuk of [".ui .x { color: #1E40AF; }", ".ui .x { background: rgba(0, 0, 0, .2); }", ".ui .x { background: linear-gradient(#fff, #000); }"]) {
    assert.match(bozuk, /#[0-9a-fA-F]{3,8}\b|\b(rgb|rgba|hsl|hsla)\(|gradient\(/);
  }
  assert.doesNotMatch("0 6px 20px var(--golge)", /^(none|var\(--golge-[a-z-]+\)|(inset )?0 0 0 \d+px var\(--[a-z0-9-]+\)|inset -?\d+px 0 0 var\(--[a-z0-9-]+\))$/, "kaymalı gölge desene uymaz");
});

test("tasarım sözleşmesi belgeleri: rapor dili, ortak bileşenler ve iki zorunlu adım yazılı", () => {
  const yonerge = oku("../../../CLAUDE.md"), jeton = oku("../../../.claude/skills/pvquant-tasarim/referans/jetonlar.md");
  const bilesen = oku("../../../.claude/skills/pvquant-tasarim/referans/bilesen-dili.md"), emsal = oku("../../../.claude/skills/pvquant-tasarim/referans/emsaller.md");
  assert.match(yonerge, /## Rapor dili — Solargis PDF standardı \(26\.12\.2026\)/);
  for (const parca of ["IBM Plex Sans", "Köşe 0 / 2 px", "Gölge yok", "12 px altında metin yok", "Tek tip ölçeği", "web/src/ui/", "shell/rapor.css", "web/test/panel/dil.test.ts", "faz2-tasarim-sistemi.test.ts",
    "solargis-pdf-standardi.test.ts", "referans/solargis-pdf.md", "Mavi = tahmin, amber = yalnız gerçekleşen"]) assert.ok(yonerge.includes(parca), `CLAUDE.md: «${parca}»`);
  assert.match(yonerge, /### Ekran yeniden tasarımında iki zorunlu adım/);
  assert.match(yonerge, /1\. \*\*Prototipten ÖNCE bir dakikalık envanter\.\*\*/); assert.match(yonerge, /2\. \*\*Mühürden ÖNCE dört görünüm\.\*\*[^\n]*\*\*boş\*\*[^\n]*\*\*dolu\*\*[^\n]*\*\*Açık\*\*[^\n]*\*\*Koyu\*\*/);
  // kılavuzdaki değerler kaynakla aynı (harita çürümesin): rapor dili tablosundaki her jetonun açık ve koyu değeri index.css'ten doğrulanır
  assert.match(jeton, /## Rapor dili — müşteri panelinin jeton katmanı \(Faz 2, 25\.12\.2026/);
  for (const j of ["--zemin", "--kart", "--metin", "--ikincil", "--soluk", "--silik", "--kenar-guclu", "--kenar", "--kenar-hafif", "--kenar-kontrol", "--vurgu", "--odak", "--hata", "--dolgu", "--dolgu-hafif"]) {
    for (const [yuz, v] of [["açık", ACIK.get(j)], ["koyu", KOYU.get(j)]] as const) { assert.ok(v, j); assert.ok(jeton.includes(v!), `jetonlar.md: ${j} ${yuz} değeri ${v} yazılı değil`); }
  }
  for (const [j, v] of [["--tr-baslik", "22"], ["--tr-bolum", "17"], ["--tr-ikincil", "13"], ["--tr-kunye", "12"]]) { assert.equal(ACIK.get(j), `${v}px`); assert.match(jeton, new RegExp(`\\\`${j}\\\` ${v}\\b`), `jetonlar.md: ${j} ${v}`); }
  assert.match(bilesen, /## Rapor bileşenleri — `web\/src\/ui\/` \(Faz 2, 25\.12\.2026\)/);
  for (const ad of ["Kart", "Rozet", "Dugme", "Girdi", "OnayKutusu", "Tablo", "Bilgi", "Acilir", "RaporYapragi", "Bolum", "OzetBandi", "OzetOlcut", "Durum", "AdimHatti", "ParametreTablosu", "Dipnot", "OkBaglanti"]) assert.ok(bilesen.includes(`\`${ad}\``), `bilesen-dili.md: ${ad}`);
  // Solargis PDF standardı (26.12.2026): ölçüm belgesi ve jeton tablosu yazılı; yeni jetonların değerleri kaynakla aynı
  assert.match(jeton, /## Solargis PDF standardı \(26\.12\.2026; ürün sahibi kararı\)/);
  for (const j of ["--tablo-bas", "--kural", "--mercan", "--mercan-metin", "--chart-p50-future", "--chart-actual", "--ch-cubuk"]) for (const [yuz, v] of [["açık", ACIK.get(j)], ["koyu", KOYU.get(j)]] as const) { assert.ok(v, j); assert.ok(jeton.includes(v!), `jetonlar.md: ${j} ${yuz} değeri ${v} yazılı değil`); }
  assert.match(oku("../../../.claude/skills/pvquant-tasarim/referans/grafik-tema.md"), /## Solargis grafik dili \(26\.12\.2026/);
  assert.match(emsal, /Rapor dili ekranı \(Faz 1–2, 25\.12\.2026\)/); assert.match(emsal, /shell\/panelStil\.ts/);
});
