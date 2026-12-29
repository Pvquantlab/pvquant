// Vitrinin saf modülleri: örnek gün verisi, eğri yolları, başvuru alanı çözümü ve tek yöntem metni.
import { test } from "node:test";
import assert from "node:assert/strict";
import { numuneGun, NUMUNE_TARIH } from "../../src/features/vitrin/numuneGun.ts";
import { EGRI_H, EGRI_W, bantYolu, basamakYolu, cizgiYolu, sapmaYollari, xSaat, yOran, yuzde1 } from "../../src/features/vitrin/egri.ts";
import { ROLLER, olcekCoz } from "../../src/features/vitrin/basvuruAlan.ts";
import { ADIMLAR, METRIKLER, KISA_TANIMLAR, YONTEM_KAPANIS, KVKK } from "../../src/features/vitrin/yontem-metni.ts";

test("örnek gün (01.10 koşusu) tutarlı: P10 ≤ P50 ≤ P90 < AC tavanı, saatler artan", () => {
  const gun = numuneGun();
  assert.equal(NUMUNE_TARIH, "01.10.2026");
  assert.ok(gun.length >= 10);
  gun.forEach((n, i) => {
    assert.ok(0 <= n.p10 && n.p10 <= n.p50 && n.p50 <= n.p90 && n.p90 < 1, `saat ${n.saat}`);
    assert.ok(0 <= n.gercek && n.gercek < 1, `saat ${n.saat}`);
    if (i > 0) assert.ok(n.saat > gun[i - 1].saat, `saat ${n.saat}`);
  });
  // sabah hikâyesi veriden okunur (grafik açıklaması buna dayanır): 08–11 gerçekleşen P10'un altında
  for (const s of [8, 9, 10, 11]) {
    const n = gun.find((p) => p.saat === s)!;
    assert.ok(n.gercek < n.p10, `saat ${s}: gerçekleşen aralığın altında olmalı`);
  }
});

test("eğri yolları yalnız örnek günden türetilir: çizim alanının dışına taşmaz, sayı üretmez", () => {
  const gun = numuneGun();
  const sayilar = (yol: string) => (yol.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
  for (const yol of [cizgiYolu(gun, "p50"), cizgiYolu(gun, "gercek"), bantYolu(gun), basamakYolu(gun), sapmaYollari(gun).eksik]) {
    assert.ok(yol.startsWith("M"), yol.slice(0, 20));
    for (const v of sayilar(yol)) assert.ok(v >= -0.5 && v <= Math.max(EGRI_W, EGRI_H) + 0.5, `alan dışı koordinat ${v}`);
  }
  assert.equal(xSaat(5), 0); assert.equal(xSaat(20), EGRI_W);
  assert.equal(yOran(0), EGRI_H); assert.equal(yOran(1), 0);
  // öğlen okuması: hero panosundaki üç değer bu saatin örnek gün değerleridir
  const ogle = gun.find((p) => p.saat === 12)!;
  assert.deepEqual([yuzde1(ogle.p50), yuzde1(ogle.gercek), yuzde1(ogle.p10), yuzde1(ogle.p90)], ["%72,4", "%73,5", "%20,6", "%85,8"]);
  // eksik ve fazla üretim çubukları birlikte bütün farklı saatleri kapsar
  const s = sapmaYollari(gun);
  const kutu = (yol: string) => (yol.match(/Z/g) ?? []).length;
  assert.equal(kutu(s.eksik) + kutu(s.fazla), gun.filter((p) => p.gercek !== p.p50).length);
});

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
    assert.match(metin, /açık-gök/);
    assert.match(metin, /o günün/);
    assert.doesNotMatch(metin, /günlerin oranı/);
    assert.doesNotMatch(metin, /gök açıklığı farkı/);
  }
  assert.equal(ADIMLAR.length, 4);
  assert.equal(KISA_TANIMLAR.length, 4);
  assert.equal(KVKK.length, 6);
  assert.match(YONTEM_KAPANIS, /geçmiş değiştirilmez/);
  assert.match(birlesik(METRIKLER), /“Yarın = dün aynı saat”/);
  assert.match(birlesik(KISA_TANIMLAR), /“yarın = dün aynı saat”/);
});
