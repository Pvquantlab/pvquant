/** K8.4 (19.12.2026): gölge meta metni (saf) + saat kümesi özeti sunucu-öncelikli, eski API'de geriye uyumlu. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { golgeMetni } = await import("../../src/lib/modEtiketi.ts");
const { saatKumesiOzeti } = await import("../../src/lib/finansMetin.ts");

const N = (s: string) => s.replace(/\u00A0/g, " ");
test("golgeMetni: alan yok → satır yok; null → alınamadı; yok / eski / var ayrımı; aktivasyon-kabul iması yok", () => {
  assert.equal(golgeMetni(undefined), null);
  assert.equal(golgeMetni(null), "bilgi alınamadı");
  assert.match(golgeMetni({ durum: "yok", son_kosu: null, modlar: [], pencere: { gun: 0, hedef_gun: 30 } }) as string, /^yok \(bu santral için paralel tahmin kaydı bulunmuyor\)$/);
  const eski = golgeMetni({ durum: "eski", son_kosu: "2026-12-14T02:00:00+00:00", modlar: ["A", "B"], pencere: { gun: 1, hedef_gun: 30 } }) as string;
  assert.match(N(eski), /^son hesap 14 Ara 05:00 \(eski; yeni kayıt yok\) · Mod A, B · 1\/30 gün$/);
  const v = golgeMetni({ durum: "var", son_kosu: "2026-12-19T02:00:15+00:00", modlar: ["A", "B", "C"], pencere: { gun: 11, hedef_gun: 30 } }) as string;
  assert.match(N(v), /^son hesap 19 Ara 05:00 · Mod A, B, C · 11\/30 gün$/);
  for (const m of [eski, v]) assert.doesNotMatch(m, /aktif|aktivasyon|kabul|başar|onay|WMAPE|PICP|eşik|koşu/i);
  assert.equal(golgeMetni({ durum: "var", son_kosu: "bozuk", modlar: [], pencere: { gun: 0, hedef_gun: 30 } }), "son hesap tarih okunamadı · 0/30 gün");
});

const taban = { planlanan: { mwh: 2.77, saat: 23 }, gerceklesen: { mwh: 2.8, saat: 22, beklenen_saat: 24 } };
test("saatKumesiOzeti: sunucu alanları varsa onlar kullanılır — türetmenin imkânsız olduğu kısmi kümede de değer verir", () => {
  const sk = saatKumesiOzeti({ ...taban, sapma: { mwh: 0.105, ortak_saat: 21, ortak_program_mwh: 2.695, ortak_olculen_mwh: 2.8, olcumsuz_program_mwh: 0.075,
    saat_kumesi: { ortak: 21, planlanan: 23, olculen: 22, program_olcumsuz: 2 } } });
  assert.equal(sk.kaynak, "sunucu"); assert.equal(sk.turetildi, false);
  assert.equal(sk.ortakProgramMwh, 2.695); assert.equal(sk.ortakOlculenMwh, 2.8); assert.equal(sk.olcumsuzProgramMwh, 0.075); assert.equal(sk.olcumsuzSaat, 2);
  assert.match(sk.aciklama, /21 ortak saatte .*sunucu saat kümesi/); assert.match(sk.aciklama, /1 ölçüm saatinde program yok/);
});
test("saatKumesiOzeti: eski API (alan yok) → önceki davranış birebir (türetilebilirse türetilir, değilse «—»)", () => {
  const t1 = saatKumesiOzeti({ planlanan: { mwh: 1240.5, saat: 744 }, gerceklesen: { mwh: 1198.2, saat: 720, beklenen_saat: 744 }, sapma: { mwh: -42.3, ortak_saat: 720 } });
  assert.equal(t1.kaynak, "turetilmis"); assert.equal(t1.turetildi, true); assert.equal(Math.round(t1.ortakProgramMwh! * 10) / 10, 1240.5); assert.equal(t1.olcumsuzSaat, 24);
  const t2 = saatKumesiOzeti({ ...taban, sapma: { mwh: 0.105, ortak_saat: 21 } });   // ortak 21 ≠ ölçülen 22 → türetilemez
  assert.equal(t2.kaynak, "yok"); assert.equal(t2.ortakProgramMwh, null); assert.match(t2.aciklama, /doğrudan çıkarılamaz/);
});
test("saatKumesiOzeti: eksik veri ile gerçek sıfır ayrımı — ölçümsüz program None ve 0 saat → 0; ortak ölçülen 0 → 0 (— değil); ortak 0 → fark yok", () => {
  const tam = saatKumesiOzeti({ planlanan: { mwh: 2.77, saat: 24 }, gerceklesen: { mwh: 0, saat: 24, beklenen_saat: 24 }, sapma: { mwh: -2.77, ortak_saat: 24, ortak_program_mwh: 2.77, ortak_olculen_mwh: 0, olcumsuz_program_mwh: null,
    saat_kumesi: { ortak: 24, planlanan: 24, olculen: 24, program_olcumsuz: 0 } } });
  assert.equal(tam.kaynak, "sunucu"); assert.equal(tam.ortakOlculenMwh, 0); assert.equal(tam.olcumsuzProgramMwh, 0); assert.match(tam.aciklama, /Bütün program saatleri ölçülü/);
  const bos = saatKumesiOzeti({ planlanan: { mwh: 2.77, saat: 24 }, gerceklesen: { mwh: null, saat: 0, beklenen_saat: 24 }, sapma: { mwh: null, ortak_saat: 0, ortak_program_mwh: null, ortak_olculen_mwh: null, olcumsuz_program_mwh: 2.77,
    saat_kumesi: { ortak: 0, planlanan: 24, olculen: 0, program_olcumsuz: 24 } } });
  assert.equal(bos.kaynak, "yok"); assert.equal(bos.ortakProgramMwh, null); assert.match(bos.aciklama, /fark hesaplanmadı/);
});
