/** YH-009 (27.12.2026) — kapsamlı ürün denetimi G7-B28 (E22): «Program seçenekleri» kartı «Aynı 24 saat» diyor, üç günün toplamını gösteriyordu.
 *  Sunucu seçenekleri artık yarının saatlerinden hesaplar ve `kgup_senaryolari.kapsam` ile söyler; kart başlığına gün ve saat sayısı yazılır.
 *  Alan yoksa (eski sunucu) tutarlar ufkun toplamıdır: alt başlık bunu açıkça söyler. Hesap sunucudadır (tests/test_yh009_program_secenekleri.py). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { SECENEK_ALT, secenekKapsami, donemGunMetni } = await import("../../src/lib/finansRisk.ts");
const { ornekFinansRisk } = await import("../../src/api/ornek.ts");
const { gunYaz, sonGunYaz } = await import("../../src/lib/bicim.ts");

const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (y: string) => readFileSync(kok + y, "utf8");
const ufuk = { bas: "2026-12-28", bit: "2026-12-31", gun: 3 };   // bit dışlayıcı: 28, 29, 30 Aralık
const tam = { saat: 72, bant_saat: 72, dagilim_saat: 72, hesap_saat: 72, hesap_gun: 3, durum: "tam" as const };
const tr = { say: (n: number) => n.toLocaleString("tr-TR"), gun: gunYaz, sonGun: sonGunYaz };

test("kapsam alanı varsa başlığa gün ve saat sayısı yazılır; alt başlıkta «24 saat» iddiası yok", () => {
  const k = secenekKapsami({ ufuk, kapsam: tam, kgup_senaryolari: { durum: "ok", kapsam: { tarih: "2026-12-28", saat: 24 } } }, tr);
  assert.deepEqual(k, { ek: `${gunYaz("2026-12-28")}, 24 saat`, alt: SECENEK_ALT });
  assert.match(k.ek!, /^28 Ara 2026, 24 saat$/);
  assert.equal(SECENEK_ALT, "Aynı senaryo kümesi; bildirim KGÜP sayfasında yapılır.");
  // kısmi kapsam: yarının 22 saati hesaba girdiyse başlık 22 der (24 uydurulmaz)
  assert.equal(secenekKapsami({ ufuk, kapsam: tam, kgup_senaryolari: { durum: "ok", kapsam: { tarih: "2026-12-28", saat: 22 } } }, tr).ek, "28 Ara 2026, 22 saat");
});

test("eski sunucu (kapsam alanı yok): tutarlar ufkun toplamıdır, alt başlık bunu söyler", () => {
  const eski = secenekKapsami({ ufuk, kapsam: tam, kgup_senaryolari: { durum: "ok" } }, tr);
  assert.equal(eski.ek, null, "24 saat denmez");
  assert.equal(eski.alt, "3 günün toplamı (28 Ara 2026 – 30 Ara 2026); aynı senaryo kümesi; bildirim KGÜP sayfasında yapılır.");
  const kismi = secenekKapsami({ ufuk, kapsam: { ...tam, hesap_gun: 2, hesap_saat: 48, durum: "kismi" as const }, kgup_senaryolari: { durum: "ok", kapsam: null } }, tr);
  assert.ok(kismi.alt.startsWith(`${donemGunMetni({ ufuk, kapsam: { ...tam, hesap_gun: 2 } }, tr.say)} (`)); assert.match(kismi.alt, /^3 günün 2 gününün toplamı \(/);
  assert.equal(secenekKapsami({ ufuk, kgup_senaryolari: { durum: "ok", kapsam: { tarih: "2026-12-28", saat: 0 } } }, tr).ek, null, "saat 0 ise kapsam yazılmaz");
});

test("seçenek gösterilmiyorsa (doğrulanmadı, hesaplanamadı, yok) kapsam yazılmaz", () => {
  for (const ks of [null, { durum: "kalibre_degil" as const, neden: "x" }, { durum: "hesaplanamadi" as const, neden: "Yarın için tahmin aralığı eksik; program seçenekleri hesaplanmadı." }])
    assert.deepEqual(secenekKapsami({ ufuk, kapsam: tam, kgup_senaryolari: ks }, tr), { ek: null, alt: SECENEK_ALT });
});

test("kart başlığı yardımcıdan; «Aynı 24 saat» sabiti kalktı; grafik bileşeni aynı girdiyi alır", () => {
  const y = oku("features/sayfalar/finans/YarininRiski.tsx"), o = oku("features/sayfalar/finans/ortak.tsx");
  assert.match(y, /const sk = secenekKapsami\(r, \{ say: \(n\) => sayiTr\(n\), gun: gunYaz, sonGun: sonGunYaz \}\);/);
  assert.match(y, /<Kart baslik=\{sk\.ek \? `\$\{KART\.secenek\.baslik\} \(\$\{sk\.ek\}\)` : KART\.secenek\.baslik\} alt=\{sk\.alt\}>/);
  assert.match(y, /<ProgramSecenekleri secenekler=\{secenekler\} id="fem-secenek" \/>/);
  assert.match(o, /secenek: \{ baslik: "Program seçenekleri", alt: SECENEK_ALT \}/);
  for (const d of [y, o, oku("lib/finansRisk.ts"), oku("features/sayfalar/finans/cerceve.tsx")]) assert.doesNotMatch(d, /Aynı 24 saat/);
  assert.doesNotMatch(oku("lib/finansRisk.ts"), /^import (?!type )/m, "saf modül: çalışma zamanında içe aktarım yok (finans-mercek testi doğrudan yükler)");
  // korunanlar: senaryo notu ve «N günün toplamı» satırları yerinde
  assert.match(y, /\{senaryoFarkMetni\(fark\)\}\. \{ks\.fark\?\.not \?\? ""\}/);
  assert.match(y, /<dt>\{donemGunMetni\(r, \(n\) => sayiTr\(n\)\)\}<\/dt>/);
  assert.match(oku("api/types.ts"), /kapsam\?: \{ tarih: string; saat: number \} \| null;/);
});

test("örnek kip sunucunun yeni çıktısını üretir: ortanca programın tutarı yarının beklenen maliyetine eşit", () => {
  const r = ornekFinansRisk("ornek");
  const ks = r.kgup_senaryolari!, g0 = r.gunler[0];
  assert.equal(r.surum, "f2-risk-1.1");
  assert.deepEqual(ks.kapsam, { tarih: g0.tarih, saat: 24 });
  assert.equal(ks.p50!.beklenen_tl, g0.beklenen_tl, "kabul kriteri: «Ortanca (P50) programı» = «Yarın beklenen maliyet»");
  assert.notEqual(ks.p50!.beklenen_tl, r.donem!.beklenen_tl, "üç günün toplamı seçenek tutarı değil");
  assert.equal(r.donem!.beklenen_tl, -7350, "dönem toplamı değişmedi");
  // fark = ortanca programın maliyeti − kantil programının maliyeti (artı = kantil daha düşük maliyetli); aynı günün sayılarından
  assert.equal(ks.fark!.p50_eksi_tau_senaryo_tl, ks.tau_senaryo!.beklenen_tl! - ks.p50!.beklenen_tl!);
  assert.ok(ks.fark!.p50_eksi_tau_senaryo_tl > 0 && Math.abs(ks.tau_senaryo!.beklenen_tl!) < Math.abs(ks.p50!.beklenen_tl!));
  assert.match(ks.fark!.not, /kazanç vaadi değildir/);
  assert.equal(secenekKapsami(r, tr).ek, `${gunYaz(g0.tarih)}, 24 saat`);
});
