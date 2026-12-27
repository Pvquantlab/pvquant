// Dalga 2-C (27.12.2026) — P0/P1 TERİM VE ETİKETLER: YH-015 (Santralim gösterge şeridi), YH-023 (kart adı, plan notu), YH-046 (mevzuat terimleri).
// Ekrandaki ad «KGÜP sapma tutarı» kalır; resmî ad ve kısaltma ilk geçişte ve ipucunda (sahip kararı). API alan adları ve kodlar değişmez.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { KGUP_RESMI, KUPST_RESMI, SAHA_TOPLAYICI, TEYIT_ADI } = await import("../../src/lib/terimler.ts");

const oku = (g: string) => readFileSync(fileURLToPath(new URL(g, import.meta.url)), "utf8");
/** yorumlar hariç kaynak (görünen metin ve kod) */
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\/|(^|[^:])\/\/.*$/gm, "$1");
const santralim = oku("../../src/features/santralim/Santralim.tsx"), veriSaha = oku("../../src/features/santralim/VeriSaha.tsx");

test("2-C sözlük: resmî adlar tek yerde (DUY terimleri)", () => {
  assert.equal(KUPST_RESMI, "KÜPST: kesinleşmiş günlük üretim/tüketim programından sapma tutarı");
  assert.equal(KGUP_RESMI, "KGÜP: kesinleşmiş gün öncesi üretim/tüketim programı");
  assert.equal(TEYIT_ADI, "TEİAŞ teyidi"); assert.equal(SAHA_TOPLAYICI, "saha veri toplayıcısı");
});

test("2-C YH-015: Santralim gösterge şeridi — «Yarın beklenen (P50)»; ölçüm varsa «Son ölçüm», yoksa «Bu saat beklenen» ve «ölçüm yok»", () => {
  const s = yorumsuz(santralim);
  assert.doesNotMatch(s, /"Yarın KGÜP"|"Anlık \/ Son ölçüm"/, "eski etiketler kalktı (iskelet dâhil)");
  assert.equal((s.match(/etiket: "Yarın beklenen \(P50\)"/g) ?? []).length, 2, "gerçek hücre ve iskelet");
  assert.match(s, /etiket: olcumMu \? "Son ölçüm" : "Bu saat beklenen"/);
  assert.match(s, /"ölçüm yok · son tahminden"/); assert.match(s, /"ölçüm yok · şu anı kapsayan tahmin yok"/);
  assert.match(s, /Bildirilmiş program \(KGÜP\) değildir\./, "ipucu P50 ile bildirilen programı ayırır");
  assert.match(s, /etiket: "Bugün beklenen"/, "«Bugün beklenen» aynı kaldı");
});

test("2-C YH-023: «Pilot hazırlığı» kart adı kalktı; plan notu plan adını, bugün çalıştığını ve kapanma koşulunu yazar", () => {
  assert.match(veriSaha, /baslik="Santral bilgileri ve onay durumu"/); assert.doesNotMatch(yorumsuz(veriSaha) + yorumsuz(santralim), /Pilot hazırlığı/);
  assert.match(santralim, /«Santral bilgileri ve onay durumu» kartından girilir/);
  const abonelik = oku("../../src/features/sayfalar/Abonelik.tsx");
  assert.match(abonelik, /<b>\{m\.ad\}<\/b>, \{a\.plan\.baslik\} planına dâhil değil\. \{a\.zorlama === "zorla" \? "Bu sayfa kısıtlı\." : "Bugün kullanılabilir; plan kapsamı uygulanmaya başladığında yalnız teklif ya da yükseltmeyle açık kalır\."\}/);
  assert.doesNotMatch(yorumsuz(abonelik), /bilgi amaçlı çalışmaya devam ediyor/);
  assert.match(abonelik, /Teklif ya da yükseltme talebi için Ayarlar › Aboneliğiniz\./, "not korunur: talep yönlendirmesi yerinde («Kaldırılması riskli»)");
  assert.match(abonelik, /if \(!a \|\| !m \|\| m\.dahil\) return null;/, "görünme koşulu aynı");
});

test("2-C YH-046: «TPYS kabulü» → «TEİAŞ teyidi» (bildirimin sonucu); dosya biçimi kabulü ayrı kavram", () => {
  const genel = oku("../../src/features/genel/GenelBakis.tsx"), kgup = oku("../../src/features/sayfalar/Kgup.tsx"), hazirlik = oku("../../src/features/sayfalar/portfoy/KgupHazirlik.tsx"), dogruluk = oku("../../src/features/sayfalar/Dogruluk.tsx");
  assert.match(genel, /bildirim: "Bildirim beyanı", kabul: "TEİAŞ teyidi" \}/, "adım anahtarı `kabul` sözleşmedir; yalnız adı değişti");
  assert.match(kgup, /title="Müşteri beyanı; TEİAŞ teyidi doğrulanmadı"/); assert.match(kgup, /TEİAŞ teyidi burada doğrulanmaz\./);
  assert.equal((hazirlik.match(/TEİAŞ teyidi doğrulanmaz/g) ?? []).length, 2); assert.match(dogruluk, /\(TEİAŞ teyidi doğrulanmaz\)/);
  for (const [ad, d] of [["Genel bakış", genel], ["KGÜP hazırlık", hazirlik], ["Doğruluk", dogruluk]] as const) assert.doesNotMatch(yorumsuz(d), /TPYS kabulü/, ad);
  // KGÜP sayfasında tek istisna: dosyanın TPYS'ye yüklenebilirliği (biçim) — bildirimin sonucu değil
  assert.equal((yorumsuz(kgup).match(/TPYS kabulü/g) ?? []).length, 1); assert.match(kgup, /ondalık ayraç ve TPYS kabulü doğrulanmadı/);
  assert.match(kgup, /TPYS'ye bildirim müşterinin sistemindendir\./, "otomatik TPYS gönderimi yok beyanı yerinde");
});

test("2-C YH-046: KÜPST ve KGÜP resmî adları ilk geçişte ve ipucunda; ekrandaki ad «KGÜP sapma tutarı» kaldı", () => {
  const dogruluk = oku("../../src/features/sayfalar/Dogruluk.tsx"), mutabakat = oku("../../src/features/sayfalar/Mutabakat.tsx"), risk = oku("../../src/features/sayfalar/finans/YarininRiski.tsx"), kgup = oku("../../src/features/sayfalar/Kgup.tsx");
  assert.match(dogruluk, /<BilgiliEtiket metin="KGÜP sapma tutarı · KÜPST" bilgi=\{`\$\{KUPST_RESMI\}\. Programdan tolerans üstü sapmanın tutarıdır;/);
  assert.doesNotMatch(dogruluk, /Kesinleşmiş gün öncesi üretim programından tolerans üstü/, "KÜPST'ün dayanağı günlük programdır; eski ipucu KGÜP'ün adını kullanıyordu");
  assert.match(mutabakat, /KGÜP sapma tutarının resmî adı — KÜPST: kesinleşmiş günlük üretim\/tüketim programından sapma tutarı\./);
  assert.match(risk, /<dt title=\{KUPST_RESMI\}>KGÜP sapma tutarı<\/dt>/);
  assert.match(kgup, /<Sayfa baslik="Üretim programı \(KGÜP\)" alt="KGÜP: kesinleşmiş gün öncesi üretim\/tüketim programı\. Yarının saatlik üretim programı:/);
  // kapsam dışı: ad değişmedi
  assert.match(oku("../../src/lib/finansMetin.ts"), /KGÜP sapma tutarı/); assert.match(risk, /<dt>Dengesizlik kaybı<\/dt>/);
});

test("2-C YH-046: saha bileşeni «saha veri toplayıcısı»; «toplayıcı» tek başına yalnız piyasa aktörü", () => {
  const v = yorumsuz(veriSaha);
  for (const ad of ['"Sahaya bağlantı ön şartları ve saha veri toplayıcısı"', "<h3>Saha veri toplayıcısı</h3>", "Tanımlı saha veri toplayıcısı yok", "etkin saha veri toplayıcısı", "Saha veri toplayıcısı anahtarı üret", "Sunucu saha veri toplayıcısına komut göndermez"])
    assert.ok(v.includes(ad), ad);
  const tek = (v.match(/[Tt]oplayıcı/g) ?? []).length, saha = (v.match(/[Ss]aha veri toplayıcı/g) ?? []).length;
  assert.equal(tek, saha, "Veri ve Saha Bağlantısı'nda «toplayıcı» sözcüğü yalnız «saha veri toplayıcısı» içinde geçer");
  const hesap = oku("../../src/features/santralim/veriSahaHesap.ts");
  assert.match(hesap, /"Saha veri toplayıcısı veri gönderiyor" : "Saha veri toplayıcısı tanımlı"/, "özet şeridi çipi de aynı adla");
  assert.ok(oku("./dil.test.ts").includes('"lib/terimler.ts"'));
});

test("2-C YH-015: grafikteki «Tahmini gün toplamı» adı ayrıştı — «Gün sonu tahmini (ölçülen + kalan)»; hesap aynı, bilgi iki kez yazılmaz", async () => {
  const { BIRLESIK_ETIKET, birlesikNotu } = await import("../../src/grafik/k2/saf/bugunAyrimi.ts");
  assert.equal(BIRLESIK_ETIKET, "Gün sonu tahmini (ölçülen + kalan)");
  // «ölçülen + kalan» etikette; nottan düşer, kalan bilgi aynen
  assert.equal(birlesikNotu({ not: "ölçülen + kalan; gerçekleşen değil" }), "gerçekleşen değil");
  assert.equal(birlesikNotu({ not: "ölçülen + kalan; 3 sa ölçüm yok; gerçekleşen değil" }), "3 sa ölçüm yok; gerçekleşen değil");
  assert.equal(birlesikNotu({ not: "bugün ölçüm yok; gün tahmini Σ P50 490,9 MWh" }), "bugün ölçüm yok; gün tahmini Σ P50 490,9 MWh");
  assert.equal(birlesikNotu({ not: "gün başı; tamamı tahmin, gerçekleşen değil" }), "gün başı; tamamı tahmin, gerçekleşen değil");
  const grafik = oku("../../src/grafik/k2/SurekliGrafik.tsx"), okuma = oku("../../src/grafik/k2/saf/okuma.ts"), ayrim = oku("../../src/grafik/k2/saf/bugunAyrimi.ts");
  assert.match(grafik, /<dt>\{BIRLESIK_ETIKET\}<\/dt><dd>\{bo\.deger\}<small>\{birlesikNotu\(bo\)\}<\/small><\/dd>/);
  assert.match(okuma, /`\$\{BIRLESIK_ETIKET\} \$\{bo\.deger\}: \$\{bo\.not\}`/);
  assert.equal((okuma.match(/`\$\{BIRLESIK_ETIKET_CUMLE\} \$\{bo\.deger\} — \$\{birlesikNotu\(bo\)\}`/g) ?? []).length, 2, "özet cümlesinin iki uzunluğu aynı adla");
  const yardim = oku("../../src/grafik/k2/NasilOkunur.tsx");
  assert.match(yardim, /yalnız <b>gün sonu tahminidir \(ölçülen \+ kalan\), gerçekleşen değildir<\/b>/, "«Nasıl okunur» yardımı da aynı adla");
  for (const d of [grafik, okuma, yardim]) assert.doesNotMatch(yorumsuz(d), /[Tt]ahmini gün toplamı/);
  // hesap değişmedi: birleşik değer ve notun kaynağı aynı işlev
  assert.match(ayrim, /default:\n\s+return \{ deger: enerji\(B\.birlesikKwh, b\), not: "ölçülen \+ kalan; gerçekleşen değil"/);
  assert.match(yorumsuz(santralim), /etiket: "Bugün beklenen"/, "Santralim göstergesi günün P50 tahmini olarak aynı adla kaldı");
});
