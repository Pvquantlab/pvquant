/** T4.6 A — Yarının riski görünümü: program (nokta) ile günlük enerji aralığı ayrı alanlardan okunur; aralığın bir ucu yoksa aralık yazılmaz
 *  (eksik uç 0 sayılmaz); kısmi kapsam ve eksik sınır cümleyle söylenir; dönem toplamı kaç günü kapsadığını söyler. Eski yanıtlar aynen çizilir. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { gunEnerjisi, donemGunMetni } = await import("../../src/lib/finansRisk.ts");
const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (y: string) => readFileSync(kok + y, "utf8");
const gun = (ek: Record<string, unknown> = {}) => ({ tarih: "2026-12-22", program_mwh: null, program_kaynak: "son_tahmin" as const, bant_mwh: { p10: 2.815, p50: 4.956, p90: 6.807 }, saat: 24, bant_saat: 24,
  beklenen_tl: null, kantil_tl: null, edt_kayip_tl: null, kupst_tl: null, nokta_mwh: 5.0, bildirilen_saat: 0, bant_kaynak: "senaryo" as const, dagilim_saat: 24, kapsam: "tam" as const, ...ek });

test("A2: program nokta tahmininden, enerji aralığı günlük aralıktan; ikisi karışmaz", () => {
  const e = gunEnerjisi(gun());
  assert.equal(e.programMwh, 5.0, "program = saatlik ortancaların toplamı (nokta), aralığın ortancası değil");
  assert.deepEqual(e.aralik, { p10: 2.815, p90: 6.807 });
  assert.equal(e.kaynak, "son tahmin (ortanca)");
  assert.equal(e.kapsamNot, null);
});

test("A4: tam bildirimde program bildirilen toplamdır (sıfır geçerlidir); kısmi bildirim saat sayısıyla söylenir", () => {
  const b = gunEnerjisi(gun({ program_kaynak: "bildirilen", program_mwh: 0, bildirilen_saat: 24 }));
  assert.equal(b.programMwh, 0); assert.equal(b.kaynak, "bildirilen KGÜP");
  const k = gunEnerjisi(gun({ program_kaynak: "karisik", program_mwh: 1.5, bildirilen_saat: 6 }));
  assert.equal(k.programMwh, 5.0, "kısmi bildirimde program alanı yalnız bildirilen saatleri toplar; ekranda nokta tahmini gösterilir");
  // RC8 ek düzeltme 2 (21.12.2026): metin sayıyla çelişmez — «kalan saatler son tahmin» birleşik hesabı (bildirim + kalan) tarif ediyordu; gösterilen değer nokta tahminidir
  assert.match(k.kaynak, /^6 saat için KGÜP bildirildi\. Gösterilen tahmin bu bildirimi içermez\.$/);
  assert.equal(k.baslik, "Yarının üretim tahmini");
  assert.equal(b.baslik, "Program (yarın)", "tam bildirim program olarak tanıtılır");
});

test("A3: ucu eksik aralık yazılmaz, sıfır uydurulmaz; nokta tahmini korunur", () => {
  const e = gunEnerjisi(gun({ bant_mwh: { p10: null, p50: 5.0, p90: null }, bant_kaynak: "nokta", dagilim_saat: 0, kapsam: "sinir_eksik" }));
  assert.equal(e.aralik, null); assert.equal(e.programMwh, 5.0);
  assert.equal(e.kapsamNot, "tahminin alt ve üst sınırı eksik; enerji aralığı ve maliyet hesaplanmadı");
  assert.equal(gunEnerjisi(gun({ bant_mwh: { p10: 1.2, p50: 5.0, p90: null } })).aralik, null, "tek uç da aralık değildir");
  const sifir = gunEnerjisi(gun({ bant_mwh: { p10: 0, p50: 0, p90: 0 }, nokta_mwh: 0 }));
  assert.deepEqual(sifir.aralik, { p10: 0, p90: 0 }); assert.equal(sifir.programMwh, 0, "geçerli sıfır gösterilir");
});

test("A3/A5: kısmi kapsam ve tahminsiz gün görünür", () => {
  assert.equal(gunEnerjisi(gun({ bant_saat: 20, dagilim_saat: 20, kapsam: "kismi" })).kapsamNot, "24 saatin 20 saatinde tahmin var; toplamlar yalnız bu saatleri kapsar");
  const yok = gunEnerjisi(gun({ bant_mwh: { p10: null, p50: null, p90: null }, nokta_mwh: null, bant_saat: 0, dagilim_saat: 0, kapsam: "yok", program_kaynak: "yok" }));
  assert.equal(yok.programMwh, null); assert.equal(yok.aralik, null); assert.equal(yok.kaynak, "program yok"); assert.equal(yok.kapsamNot, "bu gün için yayımlanmış tahmin yok");
  assert.equal(gunEnerjisi(gun({ saat: 23, bant_saat: 23, dagilim_saat: 23 })).kapsamNot, null, "23 saatlik gün tam kapsanmışsa not yok");
});

test("Eski yanıt (yeni alanlar yok): mevcut alanlardan aynı ekran", () => {
  const eski = { tarih: "2026-12-22", program_mwh: null, program_kaynak: "son_tahmin" as const, bant_mwh: { p10: 14.6, p50: 20.8, p90: 27.0 }, saat: 24, bant_saat: 24, beklenen_tl: null, kantil_tl: null, edt_kayip_tl: null, kupst_tl: null };
  const e = gunEnerjisi(eski);
  assert.equal(e.programMwh, 20.8); assert.deepEqual(e.aralik, { p10: 14.6, p90: 27.0 }); assert.equal(e.kapsam, "tam"); assert.equal(e.kapsamNot, null);
  assert.equal(gunEnerjisi({ ...eski, bant_saat: 10 }).kapsam, "kismi");
  assert.equal(gunEnerjisi({ ...eski, bant_saat: 0, bant_mwh: { p10: null, p50: null, p90: null } }).kapsam, "yok");
});

test("A3: dönem toplamı hesaba giren gün sayısını söyler", () => {
  const ufuk = { bas: "2026-12-22", bit: "2026-12-25", gun: 3 };
  assert.equal(donemGunMetni({ ufuk }), "3 günün toplamı");
  assert.equal(donemGunMetni({ ufuk, kapsam: { saat: 72, bant_saat: 72, dagilim_saat: 72, hesap_saat: 72, hesap_gun: 3, durum: "tam" } }), "3 günün toplamı");
  assert.equal(donemGunMetni({ ufuk, kapsam: { saat: 72, bant_saat: 72, dagilim_saat: 71, hesap_saat: 48, hesap_gun: 2, durum: "kismi" } }), "3 günün 2 gününün toplamı");
});

test("Görünüm: program ve aralık yardımcıdan gelir; eksik uç için 0 yazan eski ifade yok; durum türü genişledi", () => {
  const v = oku("features/sayfalar/finans/YarininRiski.tsx");
  assert.match(v, /const e0 = g0 \? gunEnerjisi\(g0\) : null;/);
  assert.match(v, /e0\?\.programMwh == null \? "—" : <>\{sayiTr\(e0\.programMwh, 1\)\}<small> MWh<\/small><\/>/);
  assert.match(v, /e0\.aralik \? `günlük enerji aralığı \$\{sayiTr\(e0\.aralik\.p10, 1\)\} – \$\{sayiTr\(e0\.aralik\.p90, 1\)\} MWh` : "günlük enerji aralığı hesaplanmadı"/);
  assert.match(v, /\{e0\?\.kapsamNot \? <p className="fem-not" role="note">\{e0\.kapsamNot\}\.<\/p> : null\}/);
  assert.match(v, /<dt>\{donemGunMetni\(r, \(n\) => sayiTr\(n\)\)\}<\/dt>/);
  assert.doesNotMatch(v, /bant_mwh\.p90 \?\? 0/, "eksik üst uç 0 diye yazılmaz");
  assert.doesNotMatch(v, /bant_mwh\.p50/, "program artık aralığın ortancasından okunmaz");
  const t = oku("api/types.ts");
  assert.match(t, /kgup_senaryolari: \{ durum: "ok" \| "kalibre_degil" \| "hesaplanamadi";/);
  assert.match(t, /nokta_mwh\?: number \| null; bildirilen_saat\?: number; bant_kaynak\?: "senaryo" \| "nokta" \| null; dagilim_saat\?: number; kapsam\?: "tam" \| "kismi" \| "sinir_eksik" \| "yok" \}/);
});


test("RC8-2: kısmi KGÜP örneği (kanit/kismi_KGUP.json) — sayı nokta tahmini (2 MWh) kalır, başlık ve açıklama bildirimi içermediğini söyler", () => {
  // 10.00 ve 11.00 TSİ birer MWh, diğer saatler sıfır; yalnız 10.00 için KGÜP 0,25 MWh. Bildirim + kalan tahmin 1,25 olurdu; ekran 2 gösterir ve öyle de adlandırır.
  const e = gunEnerjisi(gun({ program_kaynak: "karisik", program_mwh: 0.25, bildirilen_saat: 1, nokta_mwh: 2, bant_mwh: { p10: 0.9804016209269426, p50: 1.9807762866642835, p90: 2.851271758952487 } }));
  assert.equal(e.programMwh, 2);
  assert.notEqual(e.programMwh, 1.25); assert.notEqual(e.programMwh, 0.25);
  assert.equal(e.baslik, "Yarının üretim tahmini");
  assert.equal(e.kaynak, "1 saat için KGÜP bildirildi. Gösterilen tahmin bu bildirimi içermez.");
  assert.equal(e.kapsam, "tam"); assert.equal(e.kapsamNot, null);
  // saat sayısı bilinmiyorsa kapsamı abartmadan söyler
  assert.equal(gunEnerjisi(gun({ program_kaynak: "karisik", program_mwh: 0.25, bildirilen_saat: null, nokta_mwh: 2 })).kaynak, "KGÜP kısmen bildirildi. Gösterilen tahmin bu bildirimi içermez.");
  // tam bildirim: KGÜP toplamı ve gerçek sıfır korunur; son tahmin ve yok: başlık değişmez (yeni davranış yalnız kısmi bildirimde)
  const tam = gunEnerjisi(gun({ program_kaynak: "bildirilen", program_mwh: 0, bildirilen_saat: 24 })); assert.equal(tam.programMwh, 0); assert.equal(tam.baslik, "Program (yarın)");
  assert.equal(gunEnerjisi(gun()).baslik, "Program (yarın)");
  // kısmi kapsam + kısmi bildirim: kaç saatin hesaba katıldığı ayrıca söylenir
  const kk = gunEnerjisi(gun({ program_kaynak: "karisik", program_mwh: 0.25, bildirilen_saat: 1, nokta_mwh: 2, bant_saat: 20, dagilim_saat: 20, kapsam: "kismi" }));
  assert.equal(kk.kapsamNot, "24 saatin 20 saatinde tahmin var; toplamlar yalnız bu saatleri kapsar");
  // bileşen: başlık ve açıklama aynı yardımcıdan okunur; tablo/ufuk satırları aynı kaynak metnini kullanır
  const k = oku("features/sayfalar/finans/YarininRiski.tsx");
  assert.match(k, /\{e0\?\.baslik \?\? "Program \(yarın\)"\}/, "sabit «Program (yarın)» başlığı yardımcıdan gelir");
  assert.doesNotMatch(k, />Program \(yarın\)</, "sabit başlık metni kalmadı");
});
