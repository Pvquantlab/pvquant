/** T4.6 C (B6) — tarife baz yılı ekranda ve yıl sonu kabul penceresi.
 *  1) Ayar ekranı baz yılını gizli alan olarak taşır (okunan nesne bütünüyle durumda, bütünüyle geri gönderilir) ve yıllık artış varsa varsayımı açık yazar.
 *  2) Kabul penceresi 1–31 Aralık 2026 olarak tarihsel kalır; 1 Ocak 2027 00:00 İstanbul'dan itibaren «süreç bitti, açıklanmış sonuç yok» denir —
 *     otomatik sonuç, yeni pencere ya da mod açılışı üretilmez. 3) 2027 kural belirsizliği metinleri yerinde.
 *  Sunucu tarafı: tests/test_t46_c_tarife_baz_yili.py, tests/test_db_t46_c_tarife_kayit_turu.py. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { VARSAYILAN_BAZ_YILI, yillikArtisNotu } = await import("../../src/lib/tarifeMetin.ts");
const { AB_KANIT, KABUL_PENCERESI, MODEL_SEKMESI, MODEL_SEKMESI_BITTI, kabulPenceresiDurumu, modelDurumu, rakamIceriyor } = await import("../../src/lib/finansMercek.ts");
const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const depo = fileURLToPath(new URL("../../../", import.meta.url));
const oku = (yol: string) => readFileSync(kok + yol, "utf8");

test("C: yıllık artış notu — baz yılı kayıtlıysa yılı, değilse 2026 varsayımını açık söyler; artış yoksa not yok", () => {
  assert.equal(yillikArtisNotu({ eskalasyon_yillik: 0.1, baz_yili: 2027 }), "Bu tarifede fiyat her yıl %10 artar; baz yılı 2027 (bu yıl ve öncesinde artış uygulanmaz).");
  assert.equal(yillikArtisNotu({ eskalasyon_yillik: 0.1 }), "Bu tarifede fiyat her yıl %10 artar. Baz yılı kayıtlı değil; hesap 2026 yılını baz alır.");
  assert.match(yillikArtisNotu({ eskalasyon_yillik: 0.025, baz_yili: 2030 }) as string, /%2,5 artar; baz yılı 2030/);
  for (const t of [null, undefined, {}, { eskalasyon_yillik: 0 }, { eskalasyon_yillik: 0, baz_yili: 2027 }, { baz_yili: 2027 }, { eskalasyon_yillik: Number.NaN }, { eskalasyon_yillik: -0.1 }])
    assert.equal(yillikArtisNotu(t as never), null, JSON.stringify(t));
  // bozuk baz değeri (sunucu zaten reddeder) yıl gibi gösterilmez
  assert.match(yillikArtisNotu({ eskalasyon_yillik: 0.1, baz_yili: 2027.5 }) as string, /kayıtlı değil; hesap 2026/);
  assert.match(yillikArtisNotu({ eskalasyon_yillik: 0.1, baz_yili: "2027" as never }) as string, /kayıtlı değil; hesap 2026/);
});

test("C: varsayılan baz yılı sunucudaki sabitle aynı (tek değer, iki yerde; kayma olursa bu test düşer)", () => {
  const py = readFileSync(depo + "src/pvquant/services/tarife_service.py", "utf8");
  const m = py.match(/^VARSAYILAN_BAZ_YILI = (\d{4})$/m);
  assert.ok(m, "tarife_service.VARSAYILAN_BAZ_YILI bulunamadı");
  assert.equal(Number(m![1]), VARSAYILAN_BAZ_YILI); assert.equal(VARSAYILAN_BAZ_YILI, 2026);
});

test("C: ayar ekranı baz yılını taşır — okunan nesne durumda bütün, alan düzenlemesi yayarak, kayıt durumu bütün gönderir; not görünür", () => {
  const s = oku("features/santralim/Santralim.tsx");
  assert.match(s, /api\.tarife\(plantId\)\.then\(\(t\) => \{ if \(t && plantRef\.current === plantId\) \{ setTarife\(t\); setTarifeMetin\(\{\}\); \} \}\)/, "okunan tarife nesnesi kırpılmadan duruma alınır");
  assert.match(s, /setTarife\(\{ \.\.\.tarife, \[alan\]: sayiOku\(e\.target\.value\) \}\);/, "sayı alanı düzenlemesi öteki alanları korur");
  assert.match(s, /onChange=\{\(e\) => setTarife\(\{ \.\.\.tarife, tip: e\.target\.value as Tarife\["tip"\] \}\)\}/, "tarife tipi değişimi öteki alanları korur");
  assert.match(s, /api\.tarifeAyarla\(plantId, tarife\)\.then/, "kayıt durumdaki nesnenin tamamını yollar");
  assert.match(s, /\{yillikArtisNotu\(tarife\) && <p className="form-not satir-tam">\{yillikArtisNotu\(tarife\)\}<\/p>\}/, "yıllık artış ve baz yılı notu formda");
  assert.match(oku("api/types.ts"), /eskalasyon_yillik\?: number;\n[^\n]*baz_yili\?: number;/, "Tarife türünde baz_yili");
  assert.match(oku("api/client.ts"), /tarifeAyarla: \(p: string, tarife: Tarife \| null\): Promise<\{ tarife: Tarife \| null \}> => gonder\(`\/v1\/plants\/\$\{p\}\/tarife`, "PUT", \{ tarife \}\)/, "istemci gövdeyi süzmez");
});

const ms = (iso: string) => Date.parse(iso);

test("C: kabul penceresi tarihsel kalır; gün sınırı İstanbul saatiyle", () => {
  assert.deepEqual({ ...KABUL_PENCERESI }, { bas: "2026-12-01", bit: "2026-12-31", durum: "sonuç bekleniyor" });
  const once = kabulPenceresiDurumu(ms("2026-11-30T23:59:59+03:00"));
  assert.equal(once.asama, "baslamadi"); assert.equal(once.ilerleme, 0); assert.equal(once.durum, "henüz başlamadı");
  const ilk = kabulPenceresiDurumu(ms("2026-12-01T00:00:00+03:00"));
  assert.equal(ilk.asama, "suruyor"); assert.equal(ilk.ilerleme, 0);
  const orta = kabulPenceresiDurumu(ms("2026-12-21T12:00:00+03:00"));
  assert.equal(orta.asama, "suruyor"); assert.equal(orta.durum, "sonuç bekleniyor"); assert.equal(orta.baslik, MODEL_SEKMESI.durum); assert.equal(orta.metin, MODEL_SEKMESI.metin);
  assert.ok(Math.abs(orta.ilerleme - 20.5 / 31) < 1e-9);
  // 31 Aralık 23:59:59 İstanbul (20:59:59 UTC) hâlâ pencerenin içinde; 1 Ocak 00:00 İstanbul (21:00 UTC) bitmiş
  const son = kabulPenceresiDurumu(ms("2026-12-31T20:59:59Z"));
  assert.equal(son.asama, "suruyor"); assert.ok(son.ilerleme < 1 && son.ilerleme > 0.9999);
  const bitti = kabulPenceresiDurumu(ms("2026-12-31T21:00:00Z"));
  assert.equal(bitti.asama, "bitti"); assert.equal(bitti.ilerleme, 1);
  for (const d of [bitti, kabulPenceresiDurumu(ms("2027-01-01T09:00:00+03:00")), kabulPenceresiDurumu(ms("2027-06-15T12:00:00+03:00")), kabulPenceresiDurumu(ms("2030-01-01T00:00:00+03:00"))]) {
    assert.equal(d.asama, "bitti"); assert.equal(d.bas, "2026-12-01"); assert.equal(d.bit, "2026-12-31");   // pencere kaymaz, yenisi açılmaz
    assert.equal(d.durum, "süreç bitti, açıklanmış sonuç yok"); assert.equal(d.baslik, "Kanıt yok, kabul süreci bitti");
    assert.match(d.metin, /Kabul penceresi sona erdi ve açıklanmış bir sonuç yok/); assert.match(d.ek, /Yeni bir kabul dönemi tanımlanmadı/);
  }
});

test("C: yıl sonundan sonra otomatik sonuç, yeni pencere ya da mod açılışı üretilmez; kanıt durumu aynı", () => {
  const d = kabulPenceresiDurumu(ms("2027-01-02T12:00:00+03:00"));
  for (const m of [d.durum, d.baslik, d.metin, d.ek, MODEL_SEKMESI_BITTI.durum, MODEL_SEKMESI_BITTI.metin]) {
    assert.doesNotMatch(m, /geçti|başarılı|kabul edildi|onaylandı|PASS|kanıtlandı|Mod [ABC]|2027|Ocak/i, m);
    assert.doesNotMatch(m, /koşu|kantil|künye|tasarruf|garanti/i, m);
  }
  for (const m of [d.baslik, d.metin, d.ek, d.durum]) assert.equal(rakamIceriyor(m), false, m);   // F4a kuralı: bu metinlerde rakam yok
  assert.equal(AB_KANIT, "Kanıt yok");
  const md = modelDurumu(undefined, undefined, "p1", ms("2027-01-02T12:00:00+03:00"));
  assert.equal(md.ab, "Kanıt yok"); assert.deepEqual({ ...md.pencere }, { bas: "2026-12-01", bit: "2026-12-31", durum: "sonuç bekleniyor" }); assert.match(md.servis, /mod bilinmiyor/);
  const s = oku("features/sayfalar/finans/AbonelikDegeri.tsx");
  assert.match(s, /const kabul = kabulPenceresiDurumu\(simdi\);/); assert.match(s, /\{kabul\.baslik\}/); assert.match(s, /\{kabul\.metin\}/);
  assert.match(s, /Kabul penceresi \{gunYaz\(kabul\.bas\)\} – \{gunYaz\(kabul\.bit\)\}; \{kabul\.durum\}\. \{kabul\.ek\}/);
  assert.match(s, /<dt>Finansal A\/B\/C kıyası<\/dt><dd><span className="kunye-durum eksik">\{d\.ab\}<\/span><\/dd>/, "kanıt satırı değişmedi");
  assert.doesNotMatch(s, /KABUL_PENCERESI\.durum/, "sabit «sonuç bekleniyor» metni tarih bakılmadan basılmaz");
});

test("C: 2027 kural belirsizliği metinleri yerinde", () => {
  assert.match(oku("features/sayfalar/Dogruluk.tsx"), /dz\.kural\?\.belirsiz_2027 && " 1\.1\.2027 sonrası kural metni hukuken belirsiz; 2026 kuralı sürdürüldü\."/);
  for (const f of ["features/sayfalar/portfoy/GenelBakis.tsx", "features/sayfalar/portfoy/NetlesmeMaliyet.tsx"]) assert.match(oku(f), /kural_durumu === "belirsiz_2027"/, f);
  assert.match(oku("features/sayfalar/Portfoyler.tsx"), /2026'da %5; 1 Ocak 2027'den %4,9 \(Karar 15046\)/);   // M2: «2027 oranı yayımlanınca güncellenir» notu yayımlanan oranla değişti (teknik/05 satır 18); koruma eşdeğer: üye eşiği notu yerinde ve yayımlanan oranı taşıyor
  const py = readFileSync(depo + "src/pvquant/services/dengesizlik_service.py", "utf8");
  assert.match(py, /1\.1\.2027 m\.110 metni hukuken belirsiz \(varsayılan: 2026 rejimi sürer — hukuki dayanağı olmayan varsayım\)/);
});
