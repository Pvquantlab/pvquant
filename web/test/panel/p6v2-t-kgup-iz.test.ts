/** P6 V2 T — tek santral KGÜP/EAK ek alanlarının ekran metni (T1 kırpma izi, T2 EAK kaynağı uyarısı, T3 AC esası).
 *  Sunucu tarafı: tests/test_t1_kgup_kirpma_izi.py, tests/test_t2_eak_kaynak_uyarisi.py, tests/test_t3_ac_esasi.py. Dosya içeriği (KGUP.csv, EAK.csv) bu alanlardan etkilenmez. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { kirpmaSatiri, kirpmaListesi } = await import("../../src/lib/kgupIz.ts");
const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (yol: string) => readFileSync(kok + yol, "utf8");

test("T1: kırpma satırı — saat, tahminin ilk değeri, uygulanan sınır ve neden (TT-101, TT-102)", () => {
  assert.equal(kirpmaSatiri({ saat: 12, ham_mw: 8, sinir_mw: 7, neden: "eak", neden_etiket: "EAK" }), "12:00: tahmin 8 MW, uygulanan sınır 7 MW (EAK)");
  assert.equal(kirpmaSatiri({ saat: 12, ham_mw: 12, sinir_mw: 10, neden: "kurulu_guc" }), "12:00: tahmin 12 MW, uygulanan sınır 10 MW (kurulu güç)");
  assert.equal(kirpmaSatiri({ saat: 3, ham_mw: -0.5, sinir_mw: 0, neden: "negatif" }), "03:00: tahmin -0,5 MW, uygulanan sınır 0 MW (sıfırın altındaki tahmin)");
  assert.equal(kirpmaSatiri({ saat: 9, ham_mw: 7.0006, sinir_mw: 7, neden: "eak" }), "09:00: tahmin 7,001 MW, uygulanan sınır 7 MW (EAK)");
  assert.equal(kirpmaSatiri({ saat: 9, ham_mw: 1, sinir_mw: 0, neden: "bilinmeyen_kod" }), "09:00: tahmin 1 MW, uygulanan sınır 0 MW (bilinmeyen_kod)");
});

test("T1: liste — ilk satırlar, kalan sayısı ve saat sayısı; boş ve eksik alan güvenli", () => {
  const iz = [{ saat: 12, ham_mw: 12, sinir_mw: 10, neden: "kurulu_guc" }, { saat: 12, ham_mw: 12, sinir_mw: 7, neden: "eak" }, { saat: 13, ham_mw: 8, sinir_mw: 7, neden: "eak" }];
  const l = kirpmaListesi(iz);
  assert.equal(l.satirlar.length, 3); assert.equal(l.kalan, 0); assert.equal(l.saat, 2);
  const kisa = kirpmaListesi(iz, 2);
  assert.deepEqual([kisa.satirlar.length, kisa.kalan, kisa.saat], [2, 1, 2]);
  for (const bos of [null, undefined, []]) assert.deepEqual(kirpmaListesi(bos as never), { satirlar: [], kalan: 0, saat: 0 });
});

test("T1: KGÜP sayfası izi yalnız kayıt varsa, mevcut uyarı listesinden ayrı gösterir; tür tanımı ek alanları taşır", () => {
  const s = oku("features/sayfalar/Kgup.tsx");
  assert.match(s, /kgup\.kirpmalar && kgup\.kirpmalar\.length > 0 &&/);
  assert.match(s, /<summary>Sınıra göre değiştirilen saatler \(\{sayiTr\(iz\.saat\)\}\)<\/summary>/);
  assert.match(s, /\{kgup\.uyarilar\.length > 0 && <ul className="not-listesi uyari">\{kgup\.uyarilar\.map\(\(u\) => <li key=\{u\}>\{u\}<\/li>\)\}<\/ul>\}/, "mevcut uyarı listesi değişmedi");
  const t = oku("api/types.ts");
  assert.match(t, /kirpmalar\?: \{ saat: number; ham_mw: number; sinir_mw: number; neden: string;/);
  assert.match(t, /kirpma_notu\?: string \| null;/);
});

test("T2: EAK kaynağı uyarısı mevcut uyarı listesinde görünür; engelleme (422) sunucu gerekçesiyle «dosya üretilemedi» durumuna düşer", () => {
  const s = oku("features/sayfalar/Kgup.tsx");
  assert.match(s, /<ul className="not-listesi uyari">\{kgup\.uyarilar\.map/, "uyarı metni `uyarilar` listesinden çizilir (T2 metni buradadır)");
  assert.match(s, /kgupNeden \? \(kgupNeden\.durum === 422 \? "dosya üretilemedi" : "alınamadı"\)/, "422 boş durum değildir; gerekçe gösterilir");
  assert.match(s, /kurulu_guc: "kurulu güç"/, "EAK çipi kaynağı adıyla yazar");
  const t = oku("api/types.ts");
  assert.match(t, /eak_kaynak_uyarisi\?: \{ kod: string; kaynak: string \| null; engelleme: boolean; metin: string \} \| null;/);
});

test("T3: tür tanımı esas gücü ve AC sınırlamasını taşır; görünür neden `uyarilar` listesinden çizilir (karar varsayılan kapalı)", () => {
  const t = oku("api/types.ts");
  assert.match(t, /sinirlandi\?: \{ istenen_mw: number; sinir_mw: number; neden: string \} \};/);
  assert.match(t, /eak_esas_guc\?: \{ mw: number; kaynak: string; ac_esasi: boolean \};/);
  const py = readFileSync(fileURLToPath(new URL("../../../src/pvquant/services/santral_kunye_service.py", import.meta.url)), "utf8");
  assert.match(py, /^AC_ESASI_AYARI = "PVQ_KGUP_AC_ESASI"/m);
  assert.match(py, /return os\.environ\.get\(AC_ESASI_AYARI, "0"\) == "1"/, "karar yalnız açıkça 1 verilince açılır");
  assert.match(py, /return os\.environ\.get\(EAK_KAYNAK_ENGELI_AYARI, "0"\) == "1"/, "engelleme yalnız açıkça 1 verilince açılır");
});
