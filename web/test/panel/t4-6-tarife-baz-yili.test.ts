/** T4.6 C (B6) — tarife baz yılı ekranda ve yıl sonu kabul penceresi.
 *  1) Ayar ekranı baz yılını gizli alan olarak taşır (okunan nesne bütünüyle durumda, bütünüyle geri gönderilir) ve yıllık artış varsa varsayımı açık yazar.
 *  2) YH-001 (26.12.2026, kapsamlı ürün denetimi G7-B45): kabul penceresi koda gömülü tarih DEĞİLDİR; tarihli üst durum, ilerleme çubuğu ve
 *     «süreç bitti» metni müşteri yüzünden kalktı (T4.6 B6'nın «tarihsel pencere» davranışı ürün sahibi kararıyla geri alındı). 3) 2027 kural belirsizliği metinleri yerinde.
 *  Sunucu tarafı: tests/test_t46_c_tarife_baz_yili.py, tests/test_db_t46_c_tarife_kayit_turu.py. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { VARSAYILAN_BAZ_YILI, yillikArtisNotu } = await import("../../src/lib/tarifeMetin.ts");
const finansMercek = await import("../../src/lib/finansMercek.ts");
const { AB_KANIT, MODEL_SEKMESI, modelDurumu, rakamIceriyor } = finansMercek;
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
  assert.match(s, /api\.tarife\(plantId\)\.then\(\(t\) => \{ if \(plantRef\.current !== plantId\) return; setTarifeVar\(t != null\); if \(t\) \{ setTarife\(t\); setTarifeMetin\(\{\}\); \} \}\)/, "okunan tarife nesnesi kırpılmadan duruma alınır");
  assert.match(s, /setTarife\(\{ \.\.\.tarife, \[alan\]: sayiOku\(e\.target\.value\) \}\);/, "sayı alanı düzenlemesi öteki alanları korur");
  assert.match(s, /onChange=\{\(e\) => setTarife\(\{ \.\.\.tarife, tip: e\.target\.value as Tarife\["tip"\] \}\)\}/, "tarife tipi değişimi öteki alanları korur");
  assert.match(s, /api\.tarifeAyarla\(plantId, tarife\)\.then/, "kayıt durumdaki nesnenin tamamını yollar");
  assert.match(s, /\{yillikArtisNotu\(tarife\) && <p className="form-not satir-tam">\{yillikArtisNotu\(tarife\)\}<\/p>\}/, "yıllık artış ve baz yılı notu formda");
  assert.match(oku("api/types.ts"), /eskalasyon_yillik\?: number;\n[^\n]*baz_yili\?: number;/, "Tarife türünde baz_yili");
  assert.match(oku("api/client.ts"), /tarifeAyarla: \(p: string, tarife: Tarife \| null\): Promise<\{ tarife: Tarife \| null \}> => gonder\(`\/v1\/plants\/\$\{p\}\/tarife`, "PUT", \{ tarife \}\)/, "istemci gövdeyi süzmez");
});

const ms = (iso: string) => Date.parse(iso);

test("C (YH-001, 26.12.2026): kabul penceresi koda gömülü tarih değildir; yıl dönümünde metin kendiliğinden değişmez", () => {
  // Kapsamlı ürün denetimi G7-B45: 1–31 Aralık 2026 penceresi koda gömülüydü; 1 Ocak 2027 00:00 İstanbul'da bütün kuruluşlarda başlık kendiliğinden
  // «kabul süreci bitti»ye dönecekti. Ürün sahibi kararı (26.12.2026): tarihli üst durum müşteri yüzünden kalkar; başlık «Kanıt yok, ölçüm sürüyor» kalır.
  for (const ad of ["KABUL_PENCERESI", "MODEL_SEKMESI_BITTI", "kabulPenceresiDurumu"]) assert.equal(ad in finansMercek, false, `${ad} artık dışa aktarılmaz`);
  const kaynak = oku("lib/finansMercek.ts");
  assert.doesNotMatch(kaynak, /20\d\d-\d\d-\d\d/, "kaynakta sabit takvim günü yok");
  assert.doesNotMatch(kaynak, /kabul süreci bitti|süreç bitti|[Kk]abul penceresi sona erdi|[Kk]abul penceresi devam ediyor/);
  assert.equal(MODEL_SEKMESI.durum, "Kanıt yok, ölçüm sürüyor");
  for (const m of [MODEL_SEKMESI.durum, MODEL_SEKMESI.metin]) {
    assert.doesNotMatch(m, /pencere|bitti|sona erdi|devam ediyor/i, m);
    assert.doesNotMatch(m, /geçti|başarılı|kabul edildi|onaylandı|PASS|kanıtlandı|Mod [ABC]|2026|2027|Aralık|Ocak/i, m);
    assert.doesNotMatch(m, /koşu|kantil|künye|tasarruf|garanti/i, m);
    assert.equal(rakamIceriyor(m), false, m);   // F4a kuralı: bu metinlerde rakam yok
  }
  // Durum paneli yıl dönümünün iki yanında ve aylar sonra aynı: 31 Aralık 23:59:59, 1 Ocak 00:00 (İstanbul), 15 Haziran 2027
  const anlar = ["2026-12-31T20:59:59Z", "2026-12-31T21:00:00Z", "2027-01-01T09:00:00+03:00", "2027-06-15T12:00:00+03:00"].map((a) => modelDurumu(undefined, null, "p1", ms(a)));
  for (const d of anlar) { assert.deepEqual(d, anlar[0]); assert.equal("pencere" in d, false, "durum panelinde tarihli pencere alanı yok"); assert.equal(d.ab, "Kanıt yok"); assert.match(d.servis, /mod bilinmiyor/); }
  assert.equal(AB_KANIT, "Kanıt yok");
});

test("C (YH-001): Abonelik değeri sekmesi tarihli üst durum, ilerleme çubuğu ve pencere satırı çizmez; kanıt satırı aynı", () => {
  const s = oku("features/sayfalar/finans/AbonelikDegeri.tsx");
  assert.doesNotMatch(s, /kabulPenceresiDurumu|kabul\.|Kabul penceresi|progressbar|fem-zaman-cizgisi/);
  assert.match(s, /<p className="fem-deger"><span className="fem-deger-yok">\{MODEL_SEKMESI\.durum\}<\/span><\/p>/, "başlık sabit: «Kanıt yok, ölçüm sürüyor»");
  assert.match(s, /<p className="fem-ozet-cumle">\{MODEL_SEKMESI\.metin\}<\/p>/);
  assert.match(s, /<dt>Finansal A\/B\/C kıyası<\/dt><dd><span className="kunye-durum eksik">\{d\.ab\}<\/span><\/dd>/, "kanıt satırı değişmedi");
  assert.doesNotMatch(oku("index.css"), /fem-zaman-cizgisi/, "çizilmeyen ilerleme çubuğunun kuralı da kalkar");
  // yükleme iskeleti gerçek durum paneliyle aynı dört satırı gösterir (iskelette «Kabul penceresi» satırı vardı, panelde hiç yoktu)
  assert.match(oku("features/sayfalar/finans/ortak.tsx"), /export const DURUM_ETIKET = \["Servis edilen tahmin", "Kalibrasyon", "Gölge kıyası", "Finansal A\/B\/C kıyası"\] as const;/);
});

test("C: 2027 kural belirsizliği metinleri yerinde", () => {
  assert.match(oku("features/sayfalar/Dogruluk.tsx"), /dz\.kural\?\.belirsiz_2027 && " 1\.1\.2027 sonrası kural metni hukuken belirsiz; 2026 kuralı sürdürüldü\."/);
  for (const f of ["features/sayfalar/portfoy/GenelBakis.tsx", "features/sayfalar/portfoy/NetlesmeMaliyet.tsx"]) assert.match(oku(f), /kural_durumu === "belirsiz_2027"/, f);
  assert.match(oku("features/sayfalar/Portfoyler.tsx"), /2026'da %5; 1 Ocak 2027'den %4,9 \(Karar 15046\)/);   // M2: «2027 oranı yayımlanınca güncellenir» notu yayımlanan oranla değişti (teknik/05 satır 18); koruma eşdeğer: üye eşiği notu yerinde ve yayımlanan oranı taşıyor
  const py = readFileSync(depo + "src/pvquant/services/dengesizlik_service.py", "utf8");
  assert.match(py, /1\.1\.2027 m\.110 metni hukuken belirsiz \(varsayılan: 2026 rejimi sürer — hukuki dayanağı olmayan varsayım\)/);
});
