// T4.5-B (D06-03, D06-04) — SCADA yeniden yükleme kararının ekrandaki dökümü. Saf işlevler + kaynak pinleri (tarayıcı DEĞİL).
// Sayılar sunucudan gelir; istemci yeniden hesaplamaz, uydurmaz. Sunucu davranışı: tests/test_db_t45_b_scada_tekrar_yukleme.py.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { kararAyrintilari, kararSatirlari, type ScadaKarar } from "../../src/lib/yuklemeKarari.ts";

// 01_KABUL.md B dosyası (orta saat gücü boş) için sunucunun verdiği karar
const B: ScadaKarar = {
  satir: 3, yazilan: 2, eklenen: 0, degisen: 0, ayni: 2, korunan: 0, reddedilen: 1, korunan_alan: {}, ret_nedeni: { guc_bos: 1 },
  eski_enerji_birakilan: 0, isaret_yeniden_degerlendirilen: 0,
  aciklama: ["Dosyadaki 3 saatten 0 saat eklenecek, 0 saat değişecek, 2 saat aynı kalacak, 1 saat alınmayacak.",
    "1 saatte güç değeri boş: bu satırlar alınmayacak, kayıtlı ölçüm olduğu gibi korunacak (ilk saat: 2026-06-30T08:00:00Z)."],
};
// C dosyası (ışınım sütunu yok, orta saat 250 kW)
const C: ScadaKarar = { ...B, yazilan: 3, degisen: 1, ayni: 2, korunan: 3, reddedilen: 0, korunan_alan: { poa_wm2: 3 }, ret_nedeni: {},
  aciklama: ["Dosyadaki 3 saatten 0 saat eklendi, 1 saat değişti, 2 saat aynı kaldı, 0 saat alınmadı.",
    "3 saatte dosyada bulunmayan değer kayıtlı değerle korundu (ışınım: 3 saat)."] };

test("önizleme gelecek kipinde, kayıt geçmiş kipinde; beş sınıfın hepsi görünür ve sayılar sunucununkidir", () => {
  assert.deepEqual(kararSatirlari(B, false), [["Dosyadaki saat", 3], ["Eklenecek saat", 0], ["Değişecek saat", 0], ["Aynı kalacak saat", 2],
    ["Alınmayacak saat", 1], ["Kayıtlı değeri korunacak saat", 0]]);
  assert.deepEqual(kararSatirlari(C, true), [["Dosyadaki saat", 3], ["Eklenen saat", 0], ["Değişen saat", 1], ["Aynı kalan saat", 2],
    ["Alınmayan saat", 0], ["Kayıtlı değeri korunan saat", 3]]);
});

test("dışlayan sınıfların toplamı dosyadaki saat sayısıdır; korunan saatler bu toplamın dışında ayrı satırdır", () => {
  for (const k of [B, C]) {
    const s = new Map(kararSatirlari(k, true));
    assert.equal(s.get("Eklenen saat")! + s.get("Değişen saat")! + s.get("Aynı kalan saat")! + s.get("Alınmayan saat")!, s.get("Dosyadaki saat"));
  }
});

test("ayrıntı: neden ve korunan alan cümleleri aynen gösterilir; tabloyu yineleyen ilk cümle gösterilmez", () => {
  assert.deepEqual(kararAyrintilari(B), [B.aciklama[1]]);
  assert.match(kararAyrintilari(B)[0], /güç değeri boş.*korunacak/);
  assert.deepEqual(kararAyrintilari(C), ["3 saatte dosyada bulunmayan değer kayıtlı değerle korundu (ışınım: 3 saat)."]);
  assert.deepEqual(kararAyrintilari({ ...B, aciklama: [B.aciklama[0]] }), []);
});

test("kaynak pini: karar hem onay ekranında (önizleme) hem yükleme sonucunda gösterilir; boş saat işareti adlandırılmıştır", () => {
  const k = readFileSync(new URL("../../src/features/sayfalar/Digerleri.tsx", import.meta.url), "utf8");
  assert.match(k, /kararSatirlari\(on\.karar, false\)/);
  assert.match(k, /kararSatirlari\(karne\.karar, true\)/);
  assert.match(k, /on\.karar_notu/);
  assert.match(k, /eksik: "Boş saat"/);
  assert.equal((k.match(/Kayıtlı veriyle karşılaştırma/g) ?? []).length, 2);
  const c = readFileSync(new URL("../../src/api/client.ts", import.meta.url), "utf8");
  assert.match(c, /karar\?: ScadaKarar \| null;/);
  assert.match(c, /karar\?: ScadaKarar;/);
});
