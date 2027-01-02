/** Paket 6 (F-14, F-15, F-12) — veri tazeliği TEK sözlükten: üst şerit (ışık + metin), Santralim rozeti (sınıf + metin + açıklama) ve örnek kip
 *  aynı kodları kullanır. Sunucunun «taze» kodu ve eski «guncel» yazımı sağlıklıdır; eksik, gecikmiş, bilinmeyen ve GELECEKTEKİ ölçüm hiçbir
 *  göstergede sağlıklı görünmez. Sabit saat: 19 Ara 2026 12:00 UTC. Girdi satırları sunucunun gerçek çıktı biçimidir (kalite_sozlugu.tazelik_durumu;
 *  aynı tablo Python testinde: tests/test_p8_f14_f15_f12_guncellik.py). Eşik 48 saat, değişmez. Kaynak: KANIT/D03/04_Tazelik.csv. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { tazelikDurumu, veriDurumuTuru, veriDurumuMetni, VERI_DURUMU_ROZET, GELECEK_ETIKET, dislamaAdi } = await import("../../src/lib/durum.ts");
const { ornekSaglik, ornekSonOlcum } = await import("../../src/api/ornek.ts");
const oku = (p: string) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");

const SIMDI = Date.UTC(2026, 11, 19, 12, 0, 0);
const iso = (yasSaat: number, saniye = 0) => new Date(SIMDI - yasSaat * 36e5 - saniye * 1e3).toISOString();
/** Sunucunun YENİ çıktısı (yaş → sözlük) */
const sunucu = (yas: number) => yas < 0 ? { kod: "gelecek", nitelik: "supheli", etiket: "ölçüm zamanı gelecekte", yas_saat: yas }
  : yas > 48 ? { kod: "gecikmis", nitelik: "gecikmis", etiket: `son ölçüm ${Math.floor(yas / 24)} gün önce`, yas_saat: yas }
  : { kod: "taze", nitelik: "olculmus", etiket: "veri güncel", yas_saat: yas };
/** Sunucunun ESKİ çıktısı: negatif yaşta da «taze» (düzeltme öncesi sürümle konuşan istemci) */
const eskiSunucu = (yas: number) => yas > 48 ? sunucu(yas) : { kod: "taze", nitelik: "olculmus", etiket: "veri güncel", yas_saat: yas };
const serit = (v: unknown, yas: number, kesinti = Math.max(0, Math.floor(yas / 24))) => tazelikDurumu({ son_scada: "19 Ara 2026", son_scada_iso: iso(yas), kesinti_gun: kesinti, veri_durumu: v as never }, SIMDI);
const rozet = (v: { kod: string; etiket: string; yas_saat?: number | null }, yas: number) => { const m = veriDurumuMetni(v, iso(yas), SIMDI); return { sinif: VERI_DURUMU_ROZET[m.tur], ...m }; };

test("F-14: sunucunun «taze» kodu 0, 1, 31 ve 48 saatte sağlıklıdır — ışık yeşil, metin uyarısız, rozet olumlu, ikisi çelişmez (eski: sarı ışık + olumlu rozet)", () => {
  for (const y of [0, 1, 6, 31, 47.9, 48]) {
    const s = serit(sunucu(y), y), r = rozet(sunucu(y), y);
    assert.equal(s.kod, "guncel", `yaş ${y}`); assert.equal(s.sinif, "nokta-isik--saglikli"); assert.match(s.metin, /^veri güncel/);   // YH-011: «veri akışı sağlıklı» kalktı; `bugun_olcum` yokken (eski sunucu) sunucunun etiketi
    assert.equal(r.sinif, "rozet-ok"); assert.equal(r.etiket, "veri güncel"); assert.equal(r.tur, "saglikli");
  }
  assert.equal(rozet(sunucu(31), 31).aciklama, "son geçerli ölçüm 31 saat önce"); assert.equal(rozet(sunucu(48), 48).aciklama, "son geçerli ölçüm 2 gün önce");
});

test("F-14: eski «guncel» kodu da sağlıklı kalır; gecikmiş, eksik ve bilinmeyen kod hiçbir göstergede sağlıklı değildir", () => {
  const g = { kod: "guncel", nitelik: "ok", etiket: "veri güncel", yas_saat: 1 };
  assert.equal(serit(g, 1).sinif, "nokta-isik--saglikli"); assert.equal(rozet(g, 1).sinif, "rozet-ok");
  for (const y of [48.1, 49]) { const s = serit(sunucu(y), y, 2), r = rozet(sunucu(y), y); assert.equal(s.kod, "gecikmis"); assert.equal(s.sinif, "nokta-isik--gecikti"); assert.equal(r.sinif, "rozet-uyari"); assert.equal(r.etiket, "son ölçüm 2 gün önce"); }
  assert.equal(serit(sunucu(80), 80).kod, "kesinti");                                           // günlük kesinti dalı önce gelir (değişmedi)
  for (const kod of ["xyz", "eksik", "", "TAZE"]) {
    const v = { kod, nitelik: "?", etiket: "bilinmeyen durum", yas_saat: 1 };
    assert.notEqual(serit(v, 1).sinif, "nokta-isik--saglikli", kod); assert.equal(rozet(v, 1).sinif, "rozet-notr", kod); assert.notEqual(veriDurumuTuru(v), "saglikli");
  }
  assert.equal(serit(null, 1).sinif, "nokta-isik--yok"); assert.equal(serit(undefined, 1).sinif, "nokta-isik--yok");
  assert.equal(tazelikDurumu({ son_scada: null, kesinti_gun: null }, SIMDI).kod, "yok");
});

test("F-15: gelecekteki ölçüm (−5 saat) — yeni sunucu kodu da, eski sunucunun «taze» + negatif yaşı da olumlu görünmez; açıklama «ölçüm zamanı gelecekte»", () => {
  for (const v of [sunucu(-5), eskiSunucu(-5)]) {
    const s = serit(v, -5, 0), r = rozet(v, -5);
    assert.deepEqual(s, { kod: "gelecek", sinif: "nokta-isik--gecikti", metin: "ölçüm zamanı gelecekte" });
    assert.equal(r.sinif, "rozet-uyari"); assert.equal(r.etiket, GELECEK_ETIKET); assert.equal(r.tur, "gelecek"); assert.doesNotMatch(r.aciklama, /önce/);
  }
  // ham zaman olmadan da (portföy satırı): negatif yaş tek başına yeter
  assert.equal(veriDurumuTuru({ kod: "taze", yas_saat: -0.1 }), "gelecek"); assert.equal(veriDurumuTuru({ kod: "gelecek", yas_saat: null }), "gelecek");
});

test("F-15: gelecekte olup yaşı sıfıra yuvarlanan ölçüm gerçek zamanlardan yakalanır; tam şimdi ve bir saniye önce sağlıklıdır", () => {
  const sifir = { kod: "taze", nitelik: "olculmus", etiket: "veri güncel", yas_saat: 0 };          // eski sunucu: −2 dakika → 0,0 saat, «taze»
  for (const sn of [1, 120]) {
    assert.equal(tazelikDurumu({ son_scada: "19 Ara 2026", son_scada_iso: iso(0, -sn), kesinti_gun: 0, veri_durumu: sifir }, SIMDI).kod, "gelecek", `${sn} sn ileride`);
    assert.equal(veriDurumuMetni(sifir, iso(0, -sn), SIMDI).etiket, GELECEK_ETIKET);
  }
  for (const sn of [0, 1]) assert.equal(tazelikDurumu({ son_scada: "19 Ara 2026", son_scada_iso: iso(0, sn), kesinti_gun: 0, veri_durumu: sifir }, SIMDI).kod, "guncel");
  // sözlük hiç gelmese de (eski API) ham zaman ilerideyse «bilgi eksik» değil «gelecek»
  assert.equal(tazelikDurumu({ son_scada: "22 Ara 2026", son_scada_iso: iso(-72), kesinti_gun: 0 }, SIMDI).kod, "gelecek");
});

test("F-14: örnek kip sunucu sözlüğünü üretir — «taze» / «gecikmis», eşik 48 saat, sunucunun etiketleri; arayüzde gerçek veriyle aynı sonuç", () => {
  const simdi = new Date(2026, 11, 19, 12, 30);
  const sg = ornekSaglik(simdi);
  assert.deepEqual(sg.veri_durumu, { kod: "taze", nitelik: "olculmus", etiket: "veri güncel", yas_saat: 1.5, bugun_olcum: true });   // YH-011: sunucunun ek alanı
  assert.equal(sg.son_scada_iso, ornekSonOlcum(simdi).toISOString());
  assert.equal(tazelikDurumu(sg, simdi.getTime()).sinif, "nokta-isik--saglikli"); assert.equal(VERI_DURUMU_ROZET[veriDurumuMetni(sg.veri_durumu!, sg.son_scada_iso, simdi.getTime()).tur], "rozet-ok");
  const o = oku("src/api/ornek.ts");
  assert.doesNotMatch(o, /kod: gecikmis \? "gecikmis" : "guncel"/); assert.match(o, /const gecikmis = ham > 48;/);
});

test("F-14: Kabuk, Santralim ve rozet bileşeni sınıfı/metni kendisi seçmez; tek sözlük lib/durum (kaynak sabitlemesi)", () => {
  const k = oku("src/shell/Kabuk.tsx"), p = oku("src/features/sayfalar/parcalar.tsx"), s = oku("src/features/santralim/Santralim.tsx"), d = oku("src/lib/durum.ts");
  assert.match(k, /const tazelik = tazelikDurumu\(sg\);/); assert.match(k, /tazelik\.kod === "guncel" \|\| tazelik\.kod === "bugun_yok" \? tazelik\.metin : <span key="tazelik" className="meta-uyari">/);   // YH-011: nötr durum da düz metin
  assert.match(p, /const m = veriDurumuMetni\(d, sonIso, undefined, kaynak\);/); assert.match(p, /VERI_DURUMU_ROZET\[m\.tur\]/); assert.match(p, /title=\{m\.aciklama\}/);
  assert.doesNotMatch(p, /d\.kod === "taze" \? "rozet-ok"/, "rozet kodu kendisi yorumlamaz");
  assert.match(s, /<VeriDurumu d=\{s\.veri_durumu\} sonIso=\{s\.son_scada_iso\} kaynak=\{s\.olcum_kaynagi\} \/>/);
  assert.match(d, /if \(d\.kod === "taze" \|\| d\.kod === "guncel"\) return d\.bugun_olcum === false \? "bugun_yok" : "saglikli";/);   // YH-011: yalnız açıkça «bugün ölçüm yok» nötrdür
  assert.equal(dislamaAdi("olcum_zamani_gelecekte"), "ölçüm zamanı gelecekte"); assert.equal(dislamaAdi("eksik"), "ölçüm eksik");
});

test("F-12: üretim kıyası henüz tamamlanmayan saatleri taralı (ölçümsüz) paya katmaz, ayrı söyler; alan yoksa (eski kayıt) metin aynı", () => {
  const u = oku("src/features/sayfalar/finans/grafik/UretimKiyas.tsx"), ds = oku("src/features/sayfalar/finans/DonemSonucu.tsx"), t = oku("src/api/types.ts");
  assert.match(u, /bekleniyorSaat = 0/); assert.match(u, /Dönemin \$\{sayiTr\(bekleniyorSaat\)\} saati henüz tamamlanmadı; eksik sayılmaz\./);
  assert.match(u, /bekleniyorSaat > 0 \? /); assert.match(u, /Henüz tamamlanmayan saat/);
  assert.match(ds, /bekleniyorSaat=\{u\.gerceklesen\.bekleniyor_saat \?\? 0\}/);
  assert.match(t, /donem_saat\?: number; bekleniyor_saat\?: number; ileri_tarihli_saat\?: number/);
});
