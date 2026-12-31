// AKILLI BÖLÜM ŞERİDİ (31.12.2026) — sayfa tepedeyken yalnız ana üst çubuk görünür; ilk bölüm (hero / sayfa başı) geçilince
// üst çubuk yukarı çekilir ve en tepede 54 px'lik şerit açılır: «PVQuant | Üretim Tahmini» marka imzası, bölüm çapaları
// (etkin olan aria-current="location"), tek «Pilot talep et». İkisi tek kancadan (useGecildi) beslenir: ekranda hiçbir an iki
// marka ya da iki çağrı olmaz. Bileşenler Node'da çizilir (tepe durumu = ilk çizim); geçiş kuralları kaynaktan okunur.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { BOLUMLER, YONTEM_BOLUMLERI, FIYAT_BOLUMLERI, etkinBolum, gecilenBolum, ilerleme } from "../../src/features/vitrin/bolumler.ts";
register("../panel/t5-i-tsx-yukleyici.mjs", import.meta.url);

const { BolumCubugu, BolumSeridi } = await import("../../src/features/vitrin/BolumCubugu.tsx");
const { UstCubuk } = await import("../../src/features/vitrin/UstCubuk.tsx");
const oku = (ad: string) => readFileSync(new URL(`../../src/features/vitrin/${ad}`, import.meta.url), "utf8");
const css = oku("vitrin.css").replace(/\/\*[\s\S]*?\*\//g, "");
const serit = (ozellik: Record<string, unknown>) => renderToStaticMarkup(createElement(BolumSeridi, ozellik as never));
/** Şeritte işaretli çapaların adları. */
const isaretli = (html: string) => [...html.matchAll(/<a class="vt-altnav__bag"[^>]*aria-current="location"[^>]*>([^<]+)<\/a>/g)].map((m) => m[1]);

test("tepe (scrollY = 0): bölüm şeridi gizli ve odak almaz; ana üst çubuk görünür", () => {
  const tepe = renderToStaticMarkup(createElement(BolumCubugu, { kip: "ana" }));
  assert.match(tepe, /^<nav class="vt-altnav" aria-label="Sayfa bölümleri" inert="">/, "ilk çizimde şerit inert");
  assert.deepEqual(isaretli(tepe), [], "tepede işaretli bölüm yok");
  const ust = renderToStaticMarkup(createElement(UstCubuk, { kip: "ana", onPanel: () => {} }));
  assert.match(ust, /^<header class="vt-ust">/, "ilk çizimde üst çubuk inert değil");
  // gizli şeridin stili: yukarı çekik, saydam, görünmez (erişilebilirlik ağacından ve odak sırasından düşer)
  assert.match(css, /\n\.vt-altnav\[inert\] \{ transform: translateY\(-100%\); opacity: 0; visibility: hidden; transition-delay: 0s, 0s, \.24s; \}/);
  // derleme kabuğu da aynı tepe durumunu basar: betik inmeden önce çift çubuk görünmez
  assert.match(oku("VitrinKabugu.tsx"), /<BolumCubugu kip="ana" \/>/);
});

test("hero geçilince: üst çubuk çekilir, şerit «PVQuant | Üretim Tahmini» imzasıyla açılır; tek marka, tek çağrı", () => {
  const acik = serit({ kip: "ana", acik: true, aktif: "neden" });
  assert.match(acik, /^<nav class="vt-altnav" aria-label="Sayfa bölümleri">/, "açık şeritte inert yok");
  // marka imzası: PV (turuncu) + Quant, süs ayırıcı, başlık yazımıyla sayfa adı; tıklanınca sayfa başına
  assert.ok(acik.includes('<a class="vt-imza" href="#icerik" aria-label="PVQuant Üretim Tahmini: sayfa başına dön"><span class="vt-imza__marka"><b>PV</b>Quant</span><i class="vt-imza__ayrac" aria-hidden="true"></i><span class="vt-imza__ad">Üretim Tahmini</span></a>'));
  assert.doesNotMatch(acik, /ÜRETİM TAHMİNİ|PVQUANT/, "eski büyük harfli künye kalktı");
  assert.equal((acik.match(/vt-imza__marka/g) ?? []).length, 1, "şeritte tek marka");
  assert.deepEqual([...acik.matchAll(/<a class="vt-altnav__bag" href="#([^"]+)" data-ad="([^"]+)"/g)].map((m) => [m[1], m[2]]), BOLUMLER.map(([id, ad]) => [id, ad]));
  assert.deepEqual(BOLUMLER.map(([, ad]) => ad), ["Genel bakış", "Ürün", "Neden PVQuant", "Kullanım alanları", "Doğruluk", "SSS"]);
  assert.deepEqual([...acik.matchAll(/<a class="vt-dugme[^"]*" href="([^"]+)">([^<]+)<\/a>/g)].map((m) => [m[1], m[2]]), [["#basla", "Pilot talep et"]]);
  assert.match(acik, /<i class="vt-altnav__ilerleme" aria-hidden="true"><\/i><\/nav>$/);
  // alt sayfalarda imza sayfanın adını taşır, çağrı ana sayfadaki başvuruya gider
  assert.match(serit({ kip: "yontem", acik: true, aktif: null }), /<span class="vt-imza__ad">Yöntem<\/span>[\s\S]*href="\/#basla">Pilot talep et</);
  assert.match(serit({ kip: "fiyatlandirma", acik: true, aktif: null }), /<span class="vt-imza__ad">Fiyatlandırma<\/span>/);
  // iki çubuk TEK kancadan beslenir: biri açıkken öteki inert (çift PVQuant / çift çağrı yok)
  const kanca = oku("useGecildi.ts"), ust = oku("UstCubuk.tsx"), cubuk = oku("BolumCubugu.tsx");
  assert.match(kanca, /const ilk = document\.getElementById\("icerik"\)\?\.firstElementChild;/);
  // hızlı art arda kaydırmada bildirimler toplu gelir: geçerli olan SONUNCUSUDUR (ilki okunursa şerit kapalı kalır)
  assert.match(kanca, /new IntersectionObserver\(\(g\) => setGecti\(!g\[g\.length - 1\]\.isIntersecting\), \{ rootMargin: "-54px 0px 0px 0px" \}\)/);
  assert.match(kanca, /if \(!ilk \|\| typeof IntersectionObserver === "undefined"\) return;/, "IO yoksa şerit açılmaz, üst çubuk kalır");
  assert.match(cubuk, /const acik = useGecildi\(\);/);
  assert.match(cubuk, /<nav ref=\{kutu\} className="vt-altnav" aria-label="Sayfa bölümleri" inert=\{!acik\}>/);
  // açık mobil çekmece üst çubuğu yerinde tutar (çekmece başlığın içinde); çekilen çubuk açık paneli kapatır
  assert.match(ust, /const cekik = useGecildi\(\) && !acik;\n\s*useEffect\(\(\) => \{ if \(cekik\) setPanel\(null\); \}, \[cekik\]\);/);
  assert.match(ust, /<header className="vt-ust" inert=\{cekik\}>/);
  assert.match(css, /\n\.vt-ust\[inert\] \{ transform: translateY\(-100%\); opacity: 0; pointer-events: none; \}/);
  // sıfır yerleşim kayması: üst çubuk akıştaki yerini korur (sticky + transform), şerit akışın dışında (fixed + transform)
  assert.match(css, /\n\.vt-ust \{ position: sticky; top: 0; z-index: 40; transition: transform \.24s ease, opacity \.24s ease;/);
  assert.match(css, /\n\.vt-altnav \{ position: fixed; top: 0; left: 0; right: 0; z-index: 41; height: 54px;[^}]*transition: transform \.24s ease, opacity \.24s ease, visibility 0s; \}/);
  for (const k of [/\n\.vt-ust\[inert\] \{[^}]*\}/, /\n\.vt-altnav\[inert\] \{[^}]*\}/]) assert.doesNotMatch(k.exec(css)![0], /display|height|margin|position/, "gizleme yerleşime dokunmaz");
});

test("bölüm takibi: işaret yalnız etkin çapada (aria-current=\"location\"); bantta birden çok bölüm varsa belge sırasında sonuncusu", () => {
  for (const [id, ad] of BOLUMLER) assert.deepEqual(isaretli(serit({ kip: "ana", acik: true, aktif: id })), [ad], id);
  assert.deepEqual(isaretli(serit({ kip: "ana", acik: true, aktif: null })), []);
  assert.deepEqual(isaretli(serit({ kip: "yontem", acik: true, aktif: YONTEM_BOLUMLERI[1][0] })), [YONTEM_BOLUMLERI[1][1]]);
  assert.deepEqual(isaretli(serit({ kip: "fiyatlandirma", acik: true, aktif: FIYAT_BOLUMLERI[0][0] })), [FIYAT_BOLUMLERI[0][1]]);
  const kimlikler = BOLUMLER.map(([id]) => id as string);
  assert.equal(etkinBolum(kimlikler, new Set()), null);
  assert.equal(etkinBolum(kimlikler, new Set(["urun"])), "urun");
  assert.equal(etkinBolum(kimlikler, new Set(["neden", "urun"])), "neden", "küme sırası değil belge sırası");
  assert.equal(etkinBolum(kimlikler, new Set(["sss", "dogruluk", "kullanim"])), "sss");
  assert.equal(etkinBolum(kimlikler, new Set(["yabanci"])), null);
  const cubuk = oku("BolumCubugu.tsx");
  assert.match(cubuk, /aria-current=\{aktif === id \? "location" : undefined\}/);
  assert.match(cubuk, /\{ rootMargin: "-76px 0px -55% 0px", threshold: 0 \}/);
  // bant boşken (anlık sıçrama, son bölümden sonrası) işaret geçilmiş son bölüme düşer; hiçbiri geçilmediyse kalkar
  const ustler = (...u: number[]) => kimlikler.map((id, i) => [id, u[i]] as const);
  assert.equal(gecilenBolum(ustler(900, 1900, 2900, 3900, 4900, 5900)), null, "sayfa başı");
  assert.equal(gecilenBolum(ustler(-4000, -3000, -2000, -1000, 76, 900)), "dogruluk", "çapa hedefi çizgide (76 px)");
  assert.equal(gecilenBolum(ustler(-9000, -8000, -7000, -6000, -5000, -4000)), "sss", "sayfa sonu: son bölüm");
  assert.equal(gecilenBolum(ustler(-200, 77, 900, 1900, 2900, 3900)), "nedir", "çizginin altındaki sayılmaz");
  assert.match(cubuk, /setAktif\(etkinBolum\(kimlikler, bantta\) \?\? gecilen\(bolumler\)\);/);
  assert.match(cubuk, /const gecilen = \(bolumler: readonly \(readonly \[string, string\]\)\[\]\) => gecilenBolum\(bolumler\.map\(\(\[id\]\) => \[id, document\.getElementById\(id\)\?\.getBoundingClientRect\(\)\.top \?\? Infinity\]\)\);/);
  // şerit kapanınca işaret sıfırlanır; açılırken gözlemci haber vermediyse konumdan okunur (eski bölüm işaretli gelmez)
  assert.match(cubuk, /useEffect\(\(\) => \{ setAktif\(\(a\) => \(acik \? a \?\? gecilen\(bolumler\) : null\)\); \}, \[acik, bolumler\]\);/);
  // çapa hedefi 54 px'lik şeridin altında kalmaz
  const pay = Number(/\n\.vt \[id\] \{ scroll-margin-top: (\d+)px; \}/.exec(css)?.[1]);
  assert.ok(pay >= 54 + 16, `scroll-margin-top ${pay} px`);
  for (const id of ["urun", "neden", "kullanim", "dogruluk", "sss"]) assert.ok(kimlikler.includes(id), `#${id} şeritte`);
});

test("okuma ilerlemesi: kaydırma oranı 0–1 arasına sıkışır; pasif dinleyici, kare başına tek yazım", () => {
  assert.equal(ilerleme(0, 4000), 0);
  assert.equal(ilerleme(1000, 4000), 0.25);
  assert.equal(ilerleme(4000, 4000), 1);
  assert.equal(ilerleme(5200, 4000), 1, "esnek kaydırma taşması");
  assert.equal(ilerleme(-80, 4000), 0);
  assert.equal(ilerleme(0, 0), 0, "kaydırılamayan sayfa");
  const cubuk = oku("BolumCubugu.tsx");
  assert.match(cubuk, /style\.setProperty\("--vt-ilerleme", ilerleme\(window\.scrollY, document\.documentElement\.scrollHeight - window\.innerHeight\)\.toFixed\(4\)\)/);
  assert.match(cubuk, /window\.addEventListener\("scroll", iste, \{ passive: true \}\);/);
  assert.match(cubuk, /const iste = \(\) => \{ if \(!kare\) kare = requestAnimationFrame\(yaz\); \};/);
  assert.doesNotMatch(cubuk, /style=\{/, "satır içi stil yok: değer CSS değişkeniyle");
});

test("hareket azaltma: çubuklar kaymadan anında değişir; etkin çapaya kaydırma yumuşatılmaz", () => {
  // iki çubuğun hareketi yalnız `transition`dır; tercih açıkken vitrinin bütün geçişleri kapanır → aç / kapa tek karede
  assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{\n  \.vt \*, \.vt \*::before, \.vt \*::after \{ transition: none !important; \}\n\}/);
  assert.doesNotMatch(css, /@keyframes|animation:/);
  assert.doesNotMatch(css, /scroll-behavior/);
  assert.match(oku("BolumCubugu.tsx"), /behavior: window\.matchMedia\("\(prefers-reduced-motion: reduce\)"\)\.matches \? "auto" : "smooth"/);
});

test("vitrinin sayfa içi çapaları panel yönlendiricisine düşmez («#dogruluk» sayfayı başa sarmaz)", () => {
  const app = readFileSync(new URL("../../src/App.tsx", import.meta.url), "utf8");
  assert.match(app, /useEffect\(\(\) => \{\n\s*if \(!girdi \|\| ozelYol\(\)\) return;\n\s*const din = \(\) => \{ const h = hashBaglanti\(\);[^\n]*\n\s*window\.addEventListener\("hashchange", din\);/);
});
