// Vitrinin saf modülleri: örnek gün verisi, eğri yolları, başvuru alanı çözümü ve tek yöntem metni.
import { test } from "node:test";
import assert from "node:assert/strict";
import { numuneGun, NUMUNE_TARIH } from "../../src/features/vitrin/numuneGun.ts";
import { temsiliGun, TEMSILI_GUN } from "../../src/features/vitrin/temsiliGun.ts";
import { EGRI_H, EGRI_W, adimYolu, bantYolu, basamakYolu, cizgiYolu, farkBloklari, xSaat, yOran, yuzde1 } from "../../src/features/vitrin/egri.ts";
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
  const temsili = temsiliGun();
  const fark = farkBloklari(temsili);
  const programAdim = adimYolu(temsili.map((p) => [p.saat, p.program] as const)), gercekAdim = adimYolu(temsili.map((p) => [p.saat, p.gercek] as const));
  for (const yol of [cizgiYolu(gun, "p50"), cizgiYolu(gun, "gercek"), bantYolu(gun), basamakYolu(gun), programAdim, gercekAdim, fark.eksik, fark.fazla]) {
    assert.ok(yol.startsWith("M"), yol.slice(0, 20));
    for (const v of sayilar(yol)) assert.ok(v >= -0.5 && v <= Math.max(EGRI_W, EGRI_H) + 0.5, `alan dışı koordinat ${v}`);
  }
  assert.equal(xSaat(5), 0); assert.equal(xSaat(20), EGRI_W);
  assert.equal(yOran(0), EGRI_H); assert.equal(yOran(1), 0);
  // öğlen okuması: hero panosundaki üç değer bu saatin örnek gün değerleridir
  const ogle = gun.find((p) => p.saat === 12)!;
  assert.deepEqual([yuzde1(ogle.p50), yuzde1(ogle.gercek), yuzde1(ogle.p10), yuzde1(ogle.p90)], ["%72,4", "%73,5", "%20,6", "%85,8"]);
  // basamak yolu saat başlarında kırılır: yalnız yatay (H) ve dikey (V) parçalar, eğik parça yok
  assert.match(programAdim, /^M[\d.]+,[\d.]+( H[\d.]+| V[\d.]+)+$/);
  assert.equal(basamakYolu(gun), adimYolu(gun.map((p) => [p.saat, p.p50] as const)));
  // saatlik fark blokları iki basamağın ARASINA tam oturur: saat diliminin tam genişliği, üst ve alt kenar iki basamak değeri
  const kutular = (yol: string) => [...yol.matchAll(/M([\d.]+),([\d.]+) H([\d.]+) V([\d.]+) H([\d.]+) Z/g)].map((m) => m.slice(1).map(Number));
  const eksik = kutular(fark.eksik), fazla = kutular(fark.fazla);
  assert.equal(eksik.length + fazla.length, temsili.filter((p) => p.gercek !== p.program).length);
  const yakin = (a: number, b: number) => Math.abs(a - b) < 0.06;
  for (const [liste, altinda] of [[eksik, true], [fazla, false]] as const) {
    for (const [x0, ust, x1, alt, x0b] of liste) {
      const p = temsili.find((t) => yakin(xSaat(t.saat), x0))!;
      assert.ok(p && yakin(x1, xSaat(p.saat + 1)) && x0b === x0, "blok saat diliminin tam genişliğinde");
      assert.equal(p.gercek < p.program, altinda);
      assert.ok(yakin(ust, yOran(Math.max(p.gercek, p.program))) && yakin(alt, yOran(Math.min(p.gercek, p.program))), `saat ${p.saat}: blok iki basamağa oturmuyor`);
    }
  }
});

test("temsili gün (program ve gerçekleşen panosu): 1 Ekim Türkiye güneş öğlenine uygun çan; fark iki yönlü ve ölçülü", () => {
  const g = temsiliGun();
  const saat = (s: number) => g.find((p) => p.saat === s)!;
  assert.equal(TEMSILI_GUN, "1 Ekim");
  assert.ok(g.every((p, i) => p.program >= 0 && p.program < 1 && p.gercek >= 0 && p.gercek < 1 && (i === 0 || p.saat === g[i - 1].saat + 1)));
  // güneş fiziği: gün doğumundan önce ve 18:00'den sonra sıfır; tepe 12:00–13:00 diliminde; tepeye kadar artan, sonra azalan
  for (const s of [5, 6, 18, 19]) assert.deepEqual([saat(s).program, saat(s).gercek], [0, 0], `saat ${s}`);
  const tepe = g.reduce((a, b) => (b.program > a.program ? b : a));
  assert.equal(tepe.saat, 12);
  assert.ok(tepe.program >= 0.8 && tepe.program <= 0.84, `tepe ${tepe.program}`);
  for (let s = 6; s < 12; s++) assert.ok(saat(s + 1).program > saat(s).program, `sabah artışı ${s}`);
  for (let s = 12; s < 18; s++) assert.ok(saat(s + 1).program < saat(s).program, `akşam düşüşü ${s}`);
  assert.ok(saat(7).program >= 0.12 && saat(7).program <= 0.16);
  assert.ok(saat(8).program >= 0.35 && saat(8).program <= 0.42);
  assert.ok(saat(17).program >= 0.08 && saat(17).program <= 0.12);
  // güneş öğleninin iki yanında simetri (akşam ucu gün batımına yakın olduğu için bir saat hariç)
  for (const k of [1, 2, 3, 4]) assert.equal(saat(12 - k).program, saat(12 + k).program, `simetri ±${k} saat`);
  // fark: öğleye doğru bulut geçişinde gerçekleşen programın %10–15 altında; öğleden sonra iki saatte %4–7 üstünde; ötekiler küçük
  const oran = (s: number) => (saat(s).gercek - saat(s).program) / saat(s).program;
  for (const s of [11, 12]) assert.ok(oran(s) <= -0.1 && oran(s) >= -0.15, `saat ${s}: ${oran(s).toFixed(3)}`);
  for (const s of [14, 15]) assert.ok(oran(s) >= 0.04 && oran(s) <= 0.07, `saat ${s}: ${oran(s).toFixed(3)}`);
  for (const s of [7, 8, 9, 10, 13, 16, 17]) assert.ok(Math.abs(saat(s).gercek - saat(s).program) <= 0.0201, `saat ${s}: küçük fark`);   // kayan nokta payı
  assert.ok(g.every((p) => Math.abs(p.gercek - p.program) <= 0.12), "aşırı büyük sapma yok");
  assert.ok(g.some((p) => p.gercek < p.program) && g.some((p) => p.gercek > p.program), "hem eksik hem fazla üretim saati var");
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
