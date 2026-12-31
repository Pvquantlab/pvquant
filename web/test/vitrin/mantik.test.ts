// Vitrinin saf modülleri: başvuru alanı çözümü ve tek yöntem metni.
// Grafik verisi, ölçek ve oynatma motoru kendi dosyalarında sınanır: grafik-veri / grafik-olcek / grafik-oynatma.test.ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { ROLLER, olcekCoz } from "../../src/features/vitrin/basvuruAlan.ts";
import { ADIMLAR, METRIKLER, KISA_TANIMLAR, YONTEM_KAPANIS, KVKK } from "../../src/features/vitrin/yontem-metni.ts";

test("başvuru alanı: rol sözlüğü sunucuyla aynı; ölçek alanı uydurmadan çözülür", () => {
  assert.deepEqual(ROLLER.map(([kod]) => kod), ["toplayici", "dsg", "santral_sahibi"]);
  assert.deepEqual(ROLLER.map(([, ad]) => ad), ["Toplayıcı", "DSG", "Santral sahibi"]);
  assert.deepEqual(olcekCoz(""), {});
  assert.deepEqual(olcekCoz("yaklaşık"), {});
  assert.deepEqual(olcekCoz("12"), { santral: 12 });
  assert.deepEqual(olcekCoz("48,5"), { mw: 48.5 });
  assert.deepEqual(olcekCoz("48 MW"), { mw: 48 });
  assert.deepEqual(olcekCoz("12 / 48,5"), { santral: 12, mw: 48.5 });
  assert.deepEqual(olcekCoz("12 santral, 48.5 MW"), { santral: 12, mw: 48.5 });
  assert.deepEqual(olcekCoz("4,5 / 9"), { santral: undefined, mw: 9 });
});

test("yöntem metni hesapla eşleşir ve tek kaynaktan gelir", () => {
  const birlesik = (dizi: readonly (readonly [string, string])[]) => dizi.map(([, metin]) => metin).join(" ");
  for (const metin of [birlesik(METRIKLER), birlesik(KISA_TANIMLAR)]) {
    assert.match(metin, /gündüz saatlerinin oranı/);
    assert.match(metin, /kurulu gücün %2'sini/);
    assert.match(metin, /en yaygın kıyas yöntemidir/);
    assert.match(metin, /o günün/);
    assert.doesNotMatch(metin, /günlerin oranı/);
    assert.doesNotMatch(metin, /gök açıklığı farkı/);
  }
  assert.equal(ADIMLAR.length, 4);
  assert.equal(KISA_TANIMLAR.length, 4);
  assert.equal(KVKK.length, 6);
  assert.match(YONTEM_KAPANIS, /yayımlanan tahmin sonradan değiştirilmez/);
  // tam tanım (kural ve açık-gök ölçeği) /yontem sözlüğünde; ana sayfadaki kısa tanım aynı kuralı yalın söyler
  assert.match(birlesik(METRIKLER), /“Yarın = dün aynı saat”/);
  assert.match(birlesik(METRIKLER), /açık-gök/);
  assert.match(birlesik(KISA_TANIMLAR), /Yarının dün gibi geçeceği varsayılır; yalnız güneşin gökteki yerinin değişmesi hesaba katılır\./);
});
