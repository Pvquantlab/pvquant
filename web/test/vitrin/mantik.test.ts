// Vitrinin saf modülleri: örnek gün verisi, eğri yolları, başvuru alanı çözümü ve tek yöntem metni.
import { test } from "node:test";
import assert from "node:assert/strict";
import { numuneGun, NUMUNE_TARIH } from "../../src/features/vitrin/numuneGun.ts";
import { temsiliGun, yuzdeSinifi, TEMSILI_GUN } from "../../src/features/vitrin/temsiliGun.ts";
import { EGRI_H, EGRI_W, adimYolu, bantYolu, basamakYolu, cizgiYolu, xSaat, yOran, yuzde1 } from "../../src/features/vitrin/egri.ts";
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
  const programAdim = basamakYolu(gun);
  for (const yol of [cizgiYolu(gun, "p50"), cizgiYolu(gun, "gercek"), bantYolu(gun), programAdim]) {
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
});

test("temsili gün (program ve gerçekleşen panosu): 1 Ekim Türkiye güneş öğlenine uygun çan; fark yalnız dört saatte, iki yönlü ve belirgin", () => {
  const g = temsiliGun();
  const saat = (s: number) => g.find((p) => p.saat === s)!;
  assert.equal(TEMSILI_GUN, "1 Ekim");
  assert.ok(g.every((p, i) => p.program >= 0 && p.program < 1 && p.gercek >= 0 && p.gercek < 1 && (i === 0 || p.saat === g[i - 1].saat + 1)));
  assert.equal(g.length, 15, "grafik ızgarası on beş saat dilimi çizer (05:00–20:00)");
  // değerler tam yüzde: sütun yüksekliği yüzde sınıfıyla verilir
  for (const p of g) for (const v of [p.program, p.gercek]) assert.ok(Math.abs(v * 100 - yuzdeSinifi(v)) < 1e-9, `saat ${p.saat}: ${v} tam yüzde değil`);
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
  // fark: mikroskobik fark YOK — olağan saatlerde gerçekleşen programa eşit
  const farkli = g.filter((p) => p.gercek !== p.program).map((p) => p.saat);
  assert.deepEqual(farkli, [11, 12, 14, 15], "fark yalnız bulut geçişinde ve öğleden sonraki iki saatte");
  const oran = (s: number) => (saat(s).gercek - saat(s).program) / saat(s).program;
  // 11:00–13:00 belirgin eksik üretim (−%9 / −%12), 14:00–16:00 belirgin fazla üretim (+%6…+%9)
  assert.ok(oran(11) <= -0.08 && oran(11) >= -0.1, `saat 11: ${oran(11).toFixed(3)}`);
  assert.ok(oran(12) <= -0.11 && oran(12) >= -0.13, `saat 12: ${oran(12).toFixed(3)}`);
  for (const s of [14, 15]) assert.ok(oran(s) >= 0.06 && oran(s) <= 0.09, `saat ${s}: ${oran(s).toFixed(3)}`);
  // çizimde ayırt edilir: her fark en az 4 yüzde puanı (224 px'lik grafikte ≈ 9 px)
  for (const s of farkli) assert.ok(Math.abs(yuzdeSinifi(saat(s).gercek) - yuzdeSinifi(saat(s).program)) >= 4, `saat ${s}: fark çizimde seçilmez`);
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
