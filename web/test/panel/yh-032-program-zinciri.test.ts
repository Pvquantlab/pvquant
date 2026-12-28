// YH-032 (29.12.2026): program zinciri iki sayfada tek kaynaktan. Genel bakışın «Yarın programı» sayısı KGÜP önizlemesiyle aynı gövdeden
// (`yarin.program_mwh`), adım notları tek işlevden, eylem cümlesi aynı alandan (`yarin.eylem`); revizyon tablosunda program kaynağı tahminse
// sütun «Varsayılan program (bildirim yok)». Sunucu kuralları tests/test_yh032_program_zinciri.py'de.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const { yarinProgramSayisi, revizyonProgramBasligi, adimSatirlari, bildirimSaatiNotuGerekli, programOzetiEki, PROGRAM_HAZIR_NOTU } = await import("../../src/lib/kgupProgram.ts");

test("YH-032: «Yarın programı» sayısı — program toplamı varsa o, yoksa yarın beklenen; sayı uydurulmaz", () => {
  assert.deepEqual(yarinProgramSayisi({ beklenen_kwh: 66900, program_mwh: 64.2 }), { kwh: 64200, kaynak: "program" });
  assert.deepEqual(yarinProgramSayisi({ beklenen_kwh: 66900, program_mwh: null }), { kwh: 66900, kaynak: "beklenen" });
  assert.deepEqual(yarinProgramSayisi({ beklenen_kwh: 66900 }), { kwh: 66900, kaynak: "beklenen" }, "eski yanıt (alan yok)");
  assert.deepEqual(yarinProgramSayisi({ beklenen_kwh: null, program_mwh: 0 }), { kwh: 0, kaynak: "program" }, "0 MWh program gerçek değerdir");
  assert.deepEqual(yarinProgramSayisi({ beklenen_kwh: null }), { kwh: null, kaynak: "beklenen" });
});

test("YH-032: revizyon sütunu — kaynak tahminse «Varsayılan program (bildirim yok)»", () => {
  assert.equal(revizyonProgramBasligi("tahmin"), "Varsayılan program (bildirim yok)");
  for (const k of ["bildirilen", "indirilen", null, undefined, "başka"]) assert.equal(revizyonProgramBasligi(k), "Program");
  const kgup = oku("../../src/features/sayfalar/Kgup.tsx");
  assert.match(kgup, /<th>Saat<\/th><th>\{revizyonProgramBasligi\(rv\.program_kaynak_kodu\)\} \(MWh\)<\/th>/);
  assert.match(oku("../../src/api/types.ts"), /program_kaynak_kodu\?: string \| null;/);
});

test("YH-032: adım notu — sürüm ayrı satır değil; iki sayfa aynı kuralı kullanır", () => {
  const A = (durum: string, neden: string, ek = {}) => ({ durum, etiket: "x", neden, ...ek });
  const program = { adimlar: { tahmin: A("saglikli", "kesim öncesi tahmin var"), hazirlik: A("saglikli", "dosya indirildi (sürüm 2)", { surum: 2 }),
    bildirim: A("kritik", "bildirim beyanı yok ve teslim saati geçti"), kabul: A("dogrulanamadi", "TEİAŞ teyidi PVQuant'tan doğrulanamaz") }, pencere: { durum: "gecikti", dakika_kaldi: 0 } };
  const s = adimSatirlari(program, { sayi: String, saat: (x: string) => x });
  assert.deepEqual(s[1].notlar, ["dosya indirildi (sürüm 2)"]);
  assert.deepEqual(s[2].notlar, ["bildirim beyanı yok ve teslim saati geçti"], "saat geçmiş ve beyan yok: neden zaten söylüyor, saat notu yinelenmez");
  assert.equal(bildirimSaatiNotuGerekli({ en_yeni_kayit: null }, { durum: "gecikti" }), false);
  assert.equal(bildirimSaatiNotuGerekli({ en_yeni_kayit: "2026-10-24T13:02:00Z" }, { durum: "gecikti" }), true);
  assert.equal(bildirimSaatiNotuGerekli({}, { durum: "pencere_acik" }), true); assert.equal(bildirimSaatiNotuGerekli({}, null), true);
  const gb = oku("../../src/features/genel/GenelBakis.tsx");
  assert.doesNotMatch(gb, /a\.surum != null \? `sürüm/, "Genel bakışta da ayrı «sürüm N» satırı yok");
  assert.match(gb, /const n = \[k === "bildirim" && a\.en_yeni_kayit \? `müşteri dosyası · \$\{saatTr\(a\.en_yeni_kayit\)\}` : k === "kabul" \? null : a\.neden, k === "bildirim" && bildirimSaatiNotuGerekli\(a, pen\) \? penNot : null\]/);
});

test("YH-032: sayfalar — aynı sayı, aynı eylem, «üretildi» cümlesi yok", () => {
  const gb = oku("../../src/features/genel/GenelBakis.tsx"), kgup = oku("../../src/features/sayfalar/Kgup.tsx");
  // Genel bakış: sayı program toplamından; çapa hangi sayının yazıldığını söyler
  assert.match(gb, /const ySayi = yarinProgramSayisi\(y\);/);
  assert.match(gb, /deger=\{enerjiTr\(ySayi\.kwh\)\}/);
  assert.match(gb, /capa=\{ySayi\.kaynak === "program" \? `\$\{gunTr\(y\.donem\)\} · program \(P50\)`\s*: yKapsam \?\? \(y\.beklenen_kwh == null \? "son tahmin yarını kapsamıyor" : `\$\{gunTr\(y\.donem\)\} · yarın beklenen`\)\}/);
  // KGÜP: eylem cümlesi Genel bakışla aynı alandan, yalnız aynı teslim gününde
  assert.match(kgup, /\{adimlar\.length > 0 && zincir\?\.eylem && <p className="form-not kgup-eylem" role="note"><b>Eylem:<\/b> \{zincir\.eylem\}<\/p>\}/);
  // önizleme notu: adımla çelişen «Dosya PVQuant'ta üretildi» hiçbir yerde yok
  assert.match(kgup, /\{kgup\.bildirim \?\? PROGRAM_HAZIR_NOTU\}/);
  assert.equal(PROGRAM_HAZIR_NOTU, "Program hazır; dosya indirildiğinde sürüm olarak kaydedilir. TPYS'ye gönderim ve kabul müşterinin sisteminden yapılır — indirilen dosya teslim edilmiş sayılmaz.");
  for (const [ad, d] of [["Kgup.tsx", kgup], ["GenelBakis.tsx", gb], ["lib/kgupProgram.ts", oku("../../src/lib/kgupProgram.ts")]] as const)
    assert.doesNotMatch(d, /Dosya PVQuant'ta üretildi|henüz üretilmedi|program dosyasını üretin|öneri sürümü \d+ üretildi/, `${ad}: eski sözcük kalmadı`);
  // sunucudaki cümleyle birebir (tek cümle, iki yerde aynı)
  const srv = readFileSync(new URL("../../../src/pvquant/services/kgup_service.py", import.meta.url), "utf8");
  const m = srv.match(/PROGRAM_HAZIR_NOTU = \("([^"]+)"\s*"([^"]+)"\)/);
  assert.ok(m, "sunucuda PROGRAM_HAZIR_NOTU"); assert.equal(m![1] + m![2], PROGRAM_HAZIR_NOTU);
});

test("YH-032: Genel bakış etiketi — indirilmemiş dosya «KGÜP eksik» değil «dosya indirilmedi»", () => {
  const a = (h: string, b: string) => ({ hazirlik: { durum: h }, bildirim: { durum: b } });
  assert.equal(programOzetiEki(a("veri_bekleniyor", "veri_bekleniyor"), ["bildirim_beyani"]), "dosya indirilmedi");
  assert.equal(programOzetiEki(a("dikkat", "kritik"), ["bildirim_beyani"]), "dosya indirilmedi");
  assert.equal(programOzetiEki(a("saglikli", "veri_bekleniyor"), ["bildirim_beyani"]), "dosya indirildi");
  assert.equal(programOzetiEki(a("saglikli", "saglikli"), []), "beyan yüklendi");
  // dosyanın üretilemeyeceği eksik: UEVÇB kodu ya da segment yok — indirilmiş olsa da «KGÜP eksik»
  assert.equal(programOzetiEki(a("saglikli", "saglikli"), ["uevcb"]), "KGÜP eksik");
  assert.equal(programOzetiEki(a("veri_bekleniyor", "veri_bekleniyor"), ["segment"]), "KGÜP eksik");
});

