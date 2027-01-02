/** Faz 3 tur 2 P7 (04.12.2026) — Portföy tasarım bekçisi (05 P7, AT-20/AT-21/AT-22): saf yardımcılar (portfoyMetin), kaynak taraması («bin TL» yok, «·» ayırıcı yok,
 *  iç kod yok), grafik dosyalarında hex/rgb yok + role=img + görünür «Değerleri tablo olarak göster», tablist ARIA (ok tuşları, Escape, menuitemradio), çekmece aria-modal + odak tuzağı,
 *  sözcük bütçesi ≤360/alan (sabit metin, grafik etiketleri hariç), TEK yasak liste (dil bekçisi), yığılmış tablo data-etiket, pf- jetonları (yeni ham renk yok). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const M = await import("../../src/lib/portfoyMetin.ts");
const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (y: string) => readFileSync(kok + y, "utf8");
const PF = "features/sayfalar/portfoy/";
const ALANLAR = ["GenelBakis.tsx", "RiskProgram.tsx", "NetlesmeMaliyet.tsx", "UyelikSozlesme.tsx"];
const dosyalar = [...readdirSync(kok + PF).filter((a) => a.endsWith(".tsx")).map((a) => PF + a), ...readdirSync(kok + PF + "grafik").map((a) => PF + "grafik/" + a), "features/sayfalar/Portfoyler.tsx", "lib/portfoyMetin.ts"];
const yorumsuz = (k: string) => k.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
/** JSX kaynaktan görünür sabit metin: dize sabitleri + etiketler arası metin düğümleri (ifade/sınıf adı/import dışı). */
function gorunurMetin(k: string): string {
  const y = yorumsuz(k).replace(/^import[^\n]*$/gm, "");
  const parcalar: string[] = [];
  for (const m of y.matchAll(/>([^<>{}]+)</g)) parcalar.push(m[1]);                       // etiketler arası düz metin
  for (const m of y.matchAll(/(?:baslik|alt|ad|etiket|title|aria-label|placeholder|metin|soru)=\{?"([^"]+)"/g)) parcalar.push(m[1]);   // metin nitelikleri
  for (const m of y.matchAll(/`([^`\n<>]*)`/g)) parcalar.push(m[1].replace(/\$\{[^}]*\}/g, " "));   // tek satırlık şablon dizeleri (ifadeler ve kod sayılmaz)
  for (const m of y.matchAll(/[?:(,] ?"([^"\n]{12,})"/g)) parcalar.push(m[1]);        // uzun dize sabitleri (koşullu metinler)
  return parcalar.join(" ");
}

test("saf yardımcılar: tür sınıfı, sorumluluk cümlesi, durum hapı, parça etiketi, TL koşulu nedeni AYNEN, FD-14 metni, süre ve biçim", () => {
  assert.equal(M.turSinifi("dsg"), "dsg"); assert.equal(M.turSinifi("toplayici"), "toplayici"); assert.equal(M.turSinifi("isletme"), "analitik"); assert.equal(M.turSinifi("ozel"), "analitik"); assert.equal(M.turSinifi(undefined), "analitik");
  assert.equal(M.sorumlulukCumlesi("dsg", "Anadolu DSG A.Ş."), "Dengeden sorumlu: Anadolu DSG A.Ş."); assert.match(M.sorumlulukCumlesi("dsg", null), /belirtilmedi/); assert.equal(M.sorumlulukCumlesi("analitik", "x"), "Mevzuat ilişkisi yok");
  assert.equal(M.uyeOzeti(3, 2, 327.73), "2 katılımcı, 3 santral, 327,7 MW"); assert.equal(M.uyeOzeti(2, null, null), "2 santral");
  assert.equal(M.durumHapi("dsg").uzun, "Ön hesap, DSG faturası yüklenmedi"); assert.equal(M.durumHapi("analitik").kisa, "Ön hesap"); assert.equal(M.durumHapi("toplayici", "uyumlu").tur, "resmi");
  assert.deepEqual(M.parcaEtiketi("onaylandi", "dogrulandi"), { ad: "Doğrulandı", sinif: "dogrulandi" }); assert.deepEqual(M.parcaEtiketi("bekliyor", "belgeli"), { ad: "Belgeli, onay bekliyor", sinif: "belgeli" });
  assert.deepEqual(M.parcaEtiketi("bekliyor", "beyan"), { ad: "Beyan, onay bekliyor", sinif: "beyan" }); assert.equal(M.parcaEtiketi("geri_cekildi", "beyan").sinif, "kapali");
  const neden = "saatlik aralık sınavı %92,0, kabul bandı dışında (%70–%90)";
  assert.equal(M.tlYokNedeni(neden), `Yarın için maliyet senaryosu gösterilmiyor: ${neden}.`, "AT-41: API nedeni aynen, kalan şart adlandırılır");
  assert.match(M.tlYokNedeni(null), /aralık doğrulanmadı/);
  assert.match(M.tercihMetni({ metin: "Seçenekler arasındaki fark senaryo yayılımına göre küçük; güçlü tercih yok. Fark senaryo farkıdır, kazanç vaadi değildir." }), /güçlü tercih yok/);
  assert.match(M.tercihMetni(null), /kazanç vaadi değildir/); assert.match(M.FD14_NOT, /senaryo farkıdır, kazanç vaadi değildir/);
  assert.equal(M.kalanSure(130, false), "2 sa 10 dk"); assert.equal(M.kalanSure(35, false), "35 dk"); assert.equal(M.kalanSure(0, false), "Kapandı"); assert.equal(M.kalanSure(50, true), "Kapandı");
  assert.equal(M.tlTam(2326200), "2.326.200"); assert.equal(M.tlTam(null), "—"); assert.equal(M.mwh0(1180.4), "1.180"); assert.equal(M.isaretliMwh(-830.3, 1), "−830,3"); assert.equal(M.isaretliMwh(12), "+12"); assert.equal(M.yuzde(8.04), "%8,0");
  assert.equal(M.sapmaYonu(-1), "eksik"); assert.equal(M.sapmaYonu(2), "fazla"); assert.equal(M.aralikEtiketi("dogrulandi").ad, "Aralık doğrulandı"); assert.equal(M.aralikEtiketi(null).sinif, "eksik");
  assert.equal(M.gunKisa("2026-12-04"), "4 Ara"); assert.equal(M.gunKisa(null), "—");
  assert.deepEqual(M.SEKMELER.map((s) => s.kod), ["genel", "risk", "maliyet", "uyelik"]);
  assert.equal(M.SEKMELER[2].ad, "Netleşme ve maliyet"); assert.equal(M.SEKMELER[3].ad, "Üyelik ve sözleşmeler");   // K-1 seçenek A
  for (const v of [...Object.values(M.TUR_AD), ...Object.values(M.TUR_KURALI), ...Object.values(M.ANAHTAR_AD), ...Object.values(M.KALEM_AD), ...Object.values(M.ONAY_AD)]) assert.doesNotMatch(v, /_|·|NOT VERIFIED/, v);
});

test("kaynak taraması: «bin TL» yok, «·» ayırıcı yok, iç kod/NOT VERIFIED yok; yöntem adı yok (MinT, LightGBM, kopula, konformal)", () => {
  for (const y of dosyalar) {
    const m = yorumsuz(oku(y));
    assert.doesNotMatch(m, /bin TL/, `${y}: tutar tam TL (kısaltma yok)`);
    assert.doesNotMatch(m, /[>"'`\s]·[\s<"'`]/, `${y}: «·» ayırıcı yok`);
    assert.doesNotMatch(m, /NOT VERIFIED|\bMinT\b|LightGBM|kopula|konformal/i, `${y}: yöntem/iç kod görünür yüzeyde`);
  }
});

test("grafikler: hex/rgb literal yok; figür grafiklerde role=img + aria-describedby tablo + görünür «Değerleri tablo olarak göster»; grafik hücreleri sekme durağı değil; geometri kapsayıcıdan", () => {
  const grafikler = dosyalar.filter((d) => d.includes("/grafik/"));
  for (const y of grafikler) {
    const m = oku(y);
    assert.doesNotMatch(m, /#[0-9a-fA-F]{3,8}\b(?![^\n]*\/\/)/, `${y}: hex literal`); assert.doesNotMatch(m, /\brgba?\(|\bhsla?\(/, `${y}: rgb/hsl literal`);
    assert.doesNotMatch(m, /tabIndex=\{0\}/, `${y}: grafik hücresi sekme durağı değil`);
    if (/IraksakCubuk|ortak\.tsx/.test(y)) continue;   // satır içi dekoratif çubuk (değer yanındaki hücrede) ve ortak yardımcılar
    assert.match(m, /<VeriTablosu /, `${y}: değer tablosu`);
    if (/SenaryoNoktalari/.test(y)) { assert.match(m, /aria-pressed=/, `${y}: seçenek satırları aria-pressed`); continue; }   // değerler satırda metin; mini SVG aria-hidden
    assert.match(m, /role="img"/, `${y}: role=img`); assert.match(m, /aria-describedby=\{`\$\{id\}-tablo`\}/, `${y}: tablo ile bağ`);
  }
  const ortak = oku(PF + "grafik/ortak.tsx");
  assert.match(ortak, /<summary>Değerleri tablo olarak göster/, "görünür tablo düğmesi"); assert.match(ortak, /data-etiket=\{j > 0 \? kolonlar\[j\] : undefined\}/, "ZR-26: her değer hücresinde sütun adı");
  assert.match(ortak, /new ResizeObserver\(oku\)/, "geometri kapsayıcı genişliğinden");
  for (const y of ["GunlukSeyir", "SaatlikProgram", "AralikKarsilastirma"]) assert.match(oku(`${PF}grafik/${y}.tsx`), /useKapGenisligi\(ref/, `${y}: kapsayıcı genişliği`);
});

test("ARIA: tablist + ok tuşları + Home/End, menü menuitemradio + Escape + ok tuşları, çekmece aria-modal + odak tuzağı + açan düğmeye dönüş, segment aria-pressed, tabpanel", () => {
  const ust = oku(PF + "AlanUst.tsx");
  assert.match(ust, /role="tablist"/); assert.match(ust, /role="tab" id=\{`\$\{uid\}-tab-\$\{t\.kod\}`\} aria-selected=\{p\.sekme === t\.kod\} aria-controls=\{p\.panelId\} tabIndex=\{p\.sekme === t\.kod \? 0 : -1\}/);
  assert.doesNotMatch(ust.slice(ust.indexOf('role="tablist"')), /aria-pressed/, "sekmede aria-pressed yok");
  assert.match(ust, /ArrowRight/); assert.match(ust, /"Home"/); assert.match(ust, /e\.key === "Escape"/); assert.match(ust, /ArrowDown/); assert.match(ust, /role="menuitemradio" className="pf-secenek" aria-checked=/);
  assert.match(ust, /aria-haspopup="menu" aria-expanded=\{menu === "portfoy"\}/); assert.match(ust, /aria-disabled=\{donemsiz \|\| undefined\}/, "dönem Risk ve program'da pasif");
  assert.match(ust, /Yarın, \{gunKisa\(p\.yarinGun\)\}/, "pasif dönemde «Yarın, 4 Ara»");
  const cek = oku(PF + "UyelikCekmecesi.tsx");
  assert.match(cek, /role="dialog" aria-modal="true" aria-labelledby="pf-cekmece-baslik"/); assert.match(cek, /e\.shiftKey && document\.activeElement === f\[0\]/, "odak tuzağı"); assert.match(cek, /e\.key === "Escape"/);
  assert.match(cek, /aria-invalid=\{!!basHata\}/, "doğrulama alanın altında, aria-invalid");
  assert.match(oku("features/sayfalar/Portfoyler.tsx"), /document\.getElementById\(id\)\?\.focus\(\)/, "çekmece kapanınca odak açan düğmeye (kimlikle; boyut değişse de)");
  assert.match(oku("features/sayfalar/Portfoyler.tsx"), /role="tabpanel" aria-labelledby=/);
  assert.match(oku(PF + "NetlesmeMaliyet.tsx"), /role="group" aria-label="Dağıtım anahtarı">.*aria-pressed=\{secili === a\}/, "anahtar segmenti aria-pressed");
  const css = oku("index.css");
  assert.match(css, /\.pf-sekmeler button \{ min-height: 44px; \}/, "375 px'te sekme ≥44"); assert.match(css, /\.pf-senaryo-sira \{[^}]*min-height: 44px/, "senaryo satırı ≥44"); assert.match(css, /\.pf-segment button, \.pf-veri-ac > summary, \.pf \.dugme \{ min-height: 40px; \}/, "375 px'te segment ≥40");
  assert.match(css, /table\.veri\.pf-tablo\.yigin td\[data-etiket\]::before \{ content: attr\(data-etiket\)/, "yığılmış tabloda sütun adı");
});

test("sözcük bütçesi: her alanın sabit görünür metni ≤360 sözcük (grafik etiketleri hariç)", () => {
  for (const a of ALANLAR) { const n = M.sozcukSayisi(gorunurMetin(oku(PF + a))); assert.ok(n <= 360, `${a}: ${n} sözcük (≤360)`); }
});

test("dil bekçisi — TEK yasak liste: tasarruf, kazanç (yalnız «kazanç vaadi değildir» serbest), kurtarılan, garanti, ceza, künye, kapı, pencere, koşu, kantil", () => {
  const YASAK: [RegExp, string][] = [[/tasarruf/i, "tasarruf"], [/kurtar(ılan|dı|ır)/i, "kurtarılan"], [/garanti/i, "garanti"], [/\bceza/i, "ceza"], [/künye/i, "künye"], [/\bkapı/i, "kapı"], [/pencere/i, "pencere"], [/koşu/i, "koşu"], [/kantil/i, "kantil"]];
  const ihlal: string[] = [];
  for (const y of dosyalar) {
    const m = yorumsuz(oku(y)).replace(/"pencere_acik"/g, "");   // API durum kodu (teslim.durum), görünür metin değil
    for (const [d, ad] of YASAK) { const e = d.exec(m); if (e) ihlal.push(`${y}:${m.slice(0, e.index).split("\n").length} «${e[0]}» (${ad})`); }
    for (const e of m.matchAll(/kazanç/gi)) { const cevre = m.slice(Math.max(0, e.index! - 4), e.index! + 24); if (!/kazanç vaadi değildir/.test(cevre)) ihlal.push(`${y}:${m.slice(0, e.index).split("\n").length} «kazanç» olumsuzlama dışında`); }
  }
  assert.deepEqual(ihlal, [], "yasak sözcük:\n" + ihlal.join("\n"));
});

test("jetonlar: pf- bloğu yalnız jeton (hex yalnız FEM jeton tanımında); kobalt odak/sekme istisnası .pf kapsamında; nav tek «Portföy»; FEM portföy kapsamı yönlendirir; Kgup önizleme yazmaz", () => {
  const css = oku("index.css"); const blok = css.slice(css.indexOf("Faz 3 tur 2 P7 (04.12.2026) Portföy"));
  assert.doesNotMatch(blok.replace(/rgba\(11,14,21,\.(32|18)\)|rgba\(0,0,0,\.1[24]\)/g, ""), /#[0-9a-fA-F]{3,8}\b/, "pf- bloğunda ham hex yok");
  assert.match(blok, /\.pf button:focus-visible[^{]*\{ outline: 2px solid var\(--fem-plan\)/, "kobalt odak istisnası .pf"); assert.match(blok, /\.pf-sekmeler button\[aria-selected="true"\]::after \{[^}]*background: var\(--fem-plan\)/, "aktif sekme çizgisi kobalt");
  assert.match(oku("shell/Kabuk.tsx"), /\{ id: "portfoyler", ad: "Portföy", yuz: "acik" \}/); assert.ok(!existsSync(kok + "features/sayfalar/Portfoy.tsx"), "Portfoy.tsx kaldırıldı");
  assert.match(oku("features/genel/GenelBakis.tsx"), /<KgupHazirlik \/>/, "KGÜP hazırlık kartı Genel bakış'ta");
  assert.match(oku("features/sayfalar/finans/FemUst.tsx"), /href="#portfoyler" className="fem-menu-baglanti">Portföy sonucunu Portföy sayfasında aç/, "AT-23: FEM portföy kapsamı yönlendirir");
  assert.doesNotMatch(oku("features/sayfalar/finans/FemUst.tsx"), /Portföy \(aynı dönem\)/);
  const kg = oku("features/sayfalar/Kgup.tsx");
  assert.match(kg, /api\.portfoySenaryoSantralProgrami\(sorgu\.portfoy, sorgu\.senaryo\)/, "önizleme salt okur"); assert.match(kg, /taslak, bildirilmedi/); assert.doesNotMatch(kg.slice(kg.indexOf("function PortfoyTaslagi"), kg.indexOf("export function Kgup")), /kgupIndir|kgupBildirilenYukle|gonder\(/, "önizleme kaydetmez/indirmez/bildirmez");
  const cl = oku("api/client.ts");
  for (const u of ["uyelikKarar", "uyelikKapat", "sozlesmeKarar"]) assert.match(cl, new RegExp(`${u}: \\(`), `${u} istemcide`);
});
