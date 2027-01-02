/** K6 (19.12.2026, §70 F4) — finans sunumu saf yardımcıları: saat kümesi uzlaşması, durum cümlesi, yuvarlama notu, tahmin hatası, program farkı. Kenar durumları. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { saatKumesiOzeti, durumCumlesi, yuvarlamaNotu, tahminHatasiMetni, programFarkiNotu, tlTam, tlIsaretli } = await import("../../src/lib/finansMetin.ts");

const u = (p: Partial<{ P: number | null; Ps: number; G: number | null; Gs: number; B: number; F: number | null; n: number }> = {}) => {
  const d = { P: 25912.9, Ps: 720, G: 23965.8, Gs: 710, B: 720, F: -1688.8, n: 710, ...p };
  return { planlanan: { mwh: d.P, saat: d.Ps }, gerceklesen: { mwh: d.G, saat: d.Gs, beklenen_saat: d.B }, sapma: { mwh: d.F, ortak_saat: d.n } };
};
test("Kasım kaydı (§70): doğrudan fark −1.947,1; ortak-saat farkı −1.688,8; ölçümsüz 10 saatin programı 258,3 MWh türetilir", () => {
  const s = saatKumesiOzeti(u());
  assert.ok(Math.abs((s.dogrudanFarkMwh as number) + 1947.1) < 1e-6); assert.equal(s.turetildi, true);
  assert.ok(Math.abs((s.ortakProgramMwh as number) - 25654.6) < 1e-6); assert.ok(Math.abs((s.olcumsuzProgramMwh as number) - 258.3) < 1e-6);
  assert.equal(s.olcumsuzSaat, 10); assert.match(s.aciklama, /710 ortak saatte/); assert.match(s.aciklama, /258,3 MWh/); assert.match(s.aciklama, /ölçüm 0 sayılmaz/);
});
test("tam kapsam: ortak = planlanan = ölçülen saat → fark toplamların farkına eşit", () => {
  const s = saatKumesiOzeti(u({ P: 1000, Ps: 720, G: 950, Gs: 720, B: 720, F: -50, n: 720 }));
  assert.equal(s.olcumsuzSaat, 0); assert.ok(Math.abs((s.olcumsuzProgramMwh as number)) < 1e-9); assert.match(s.aciklama, /toplamların farkına eşittir/);
});
test("kısmi kapsam ama ölçümlü saatlerin bir kısmında program yok (ortak < ölçülen) → türetilmez, «—», açıklama", () => {
  const s = saatKumesiOzeti(u({ Gs: 715, n: 710 }));
  assert.equal(s.turetildi, false); assert.equal(s.ortakProgramMwh, null); assert.equal(s.olcumsuzProgramMwh, null); assert.match(s.aciklama, /doğrudan çıkarılamaz/);
});
test("ölçüm yok: fark null, ortak 0 → «fark hesaplanmadı»; sıfır değer uydurulmaz", () => {
  const s = saatKumesiOzeti(u({ G: null, Gs: 0, F: null, n: 0 }));
  assert.equal(s.farkMwh, null); assert.equal(s.dogrudanFarkMwh, null); assert.equal(s.ortakProgramMwh, null); assert.match(s.aciklama, /fark hesaplanmadı/);
});
test("gerçek sıfır üretim: ölçülen 0 MWh (ölçümlü) → fark = −program, türetim çalışır", () => {
  const s = saatKumesiOzeti(u({ P: 100, Ps: 24, G: 0, Gs: 24, B: 24, F: -100, n: 24 }));
  assert.equal(s.turetildi, true); assert.equal(s.ortakProgramMwh, 100); assert.equal(s.olcumsuzSaat, 0);
});
test("pozitif sapma ve büyük değerler: işaret ve binlik ayırıcı", () => {
  const s = saatKumesiOzeti(u({ P: 1234567.8, Ps: 8760, G: 1300000.2, Gs: 8700, B: 8760, F: 70000.4, n: 8700 }));
  assert.ok((s.dogrudanFarkMwh as number) > 0); assert.match(s.aciklama, /1\.234\.567|65\.432,4|ölçümsüz 60 saatin/);
});
test("durum cümlesi: kayıt (kısmi, 96/720 senaryo, 710/720 ölçüm, bildirim yok) ve tam/senaryo/hesaplanamadı", () => {
  const o = { meta: { hesap_durumu: "kismi" }, uzlastirma: { fiyat: { epias_saat: 624, senaryo_saat: 96 }, resmi: { bilesenler: [] } }, uretim: { gerceklesen: { saat: 710, beklenen_saat: 720 } }, donem: { saat: 720 } };
  const c = durumCumlesi(o);
  assert.match(c, /^Hesap durumu: kısmi hesap · fiyat: 624 saat EPİAŞ, 96 saat senaryo \(720 saatten\) · ölçüm 710 \/ 720 saat · EPİAŞ uzlaştırma bildirimi yok \(ön hesap\)\. Tahsilat ya da fatura kaydı değildir\.$/);
  assert.match(durumCumlesi({ ...o, meta: { hesap_durumu: "tam" }, uzlastirma: { fiyat: { epias_saat: 720, senaryo_saat: 0 }, resmi: { bilesenler: [{}] } } }), /tam hesap · fiyat: EPİAŞ saatlik · .* · EPİAŞ uzlaştırma bildirimi yüklü/);
  assert.match(durumCumlesi({ ...o, meta: { hesap_durumu: null, senaryo: { etiket: "x" } } }), /^Hesap durumu: senaryo/);
  assert.match(durumCumlesi({ ...o, meta: { hesap_durumu: "hesaplanamadi" }, uretim: { gerceklesen: { saat: 0, beklenen_saat: 0 } } }), /hesaplanamadı .* ölçüm yok/);
});
test("yuvarlama notu: kayıt (63.101.947 − 9.444.708 − 669.705 ≠ 52.987.533) → not; tutarlıysa null; tutarlar değiştirilmez", () => {
  const b = [{ tutar_tl: 63101946.6, toplanir: true }, { tutar_tl: -9444707.6, toplanir: true }, { tutar_tl: -669705.4, toplanir: true }, { tutar_tl: -14000, toplanir: false }];
  const n = yuvarlamaNotu(b, 52987533.4);   // net yuvarlanınca 533; kalemler 947 − 708 − 705 = 534
  assert.ok(n); assert.match(n!, /52\.987\.534 TL\) net tutardan 1 TL fazla/); assert.match(n!, /Hesap tam hassasiyetle/);
  assert.equal(yuvarlamaNotu([{ tutar_tl: 100.4, toplanir: true }, { tutar_tl: -50.4, toplanir: true }], 50), null);
  assert.equal(yuvarlamaNotu(b, null), null); assert.equal(yuvarlamaNotu([], 10), null);
  assert.equal(tlTam(-52987533.4), "−52.987.533"); assert.equal(tlIsaretli(669705.4), "+669.705");
});
test("tahmin hatası: doğrulama kaydı yoksa uydurulmaz ve Doğruluk penceresiyle karıştırılmaz; varsa WMAPE + saat", () => {
  const yok = tahminHatasiMetni({ wmape: null, n_saat: 702 });
  assert.equal(yok.dogrulamaYok, true); assert.equal(yok.deger, "Doğrulama kaydı yok"); assert.match(yok.not, /30\/60\/90 günlük değerler bu dönemin karşılığı değildir/);
  const var_ = tahminHatasiMetni({ wmape: 9.8, dogrulama_n_saat: 360, n_saat: 720 }); assert.equal(var_.deger, "%9,8"); assert.match(var_.not, /360 doğrulanmış gündüz saatinde/);
  assert.equal(tahminHatasiMetni({ wmape: Number.NaN, n_saat: 1 }).dogrulamaYok, true);
});
test("program farkı notu: kayıt (eksik 3.687,2 / fazla 2.103,1 → net −1.584,1; 702 sa) ile Fark (710 ortak sa) farklı saat kümesi; aynıysa belirtilir; n_saat 0 → null", () => {
  const n = programFarkiNotu({ n_saat: 702, eksik_mwh: 3687.2, fazla_mwh: 2103.1, net_mwh: -1584.1 }, 710)!;
  assert.match(n, /^Program farkı \(702 saat; öneri, ölçüm ve fiyat birlikte olan saatler\): eksik 3\.687,2 MWh, fazla 2\.103,1 MWh, net −1\.584,1 MWh\. «Fark» satırı 710 ortak saatte/);
  assert.match(programFarkiNotu({ n_saat: 720, eksik_mwh: 61.4, fazla_mwh: 19.1, net_mwh: -42.3 }, 720)!, /aynı saat kümesi/);
  assert.equal(programFarkiNotu({ n_saat: 0, eksik_mwh: null, fazla_mwh: null, net_mwh: null }, 710), null);
});
test("ay/yıl sınırı: saat sayıları yalnız API'den; 744 (31 gün) ve 8760 (yıl) değerleri biçimlenir, hesap yapılmaz", () => {
  const s = saatKumesiOzeti(u({ Ps: 744, Gs: 744, B: 744, n: 744, P: 1240.5, G: 1198.2, F: -42.3 }));
  assert.equal(s.planlananSaat, 744); assert.equal(s.olcumsuzSaat, 0);
});
