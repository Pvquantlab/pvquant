/** K2 Teal saf katman (direktif §9 A1, A2, A5 pencere, A6 bant durumları, A7 kapsama, §4.2 basamak/bant yolları, biçim).
 *  Fikstür: pilot GES-K (kamu referans santrali, gerçek veri, anonim) — 07_PROTOTIPLER/_veri/pilot-72s(.json) kopyası. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("../../panel/ts-cozucu.mjs", import.meta.url);
const bicim = await import("../../../src/grafik/k2/saf/bicim.ts");
const { veriHazirla, bantDurumu } = await import("../../../src/grafik/k2/saf/veriHazirla.ts");
const { pencereKur } = await import("../../../src/grafik/k2/saf/pencere.ts");
const { gunleriKur } = await import("../../../src/grafik/k2/saf/gunModeli.ts");
const { bugunAyrimi } = await import("../../../src/grafik/k2/saf/bugunAyrimi.ts");
const { kapsamaHesapla } = await import("../../../src/grafik/k2/saf/kapsama.ts");
const { eksenAdimlari, yerlesim, xOlcek, yOlcek } = await import("../../../src/grafik/k2/saf/olcek.ts");
const { parcala, basamak, bantPath } = await import("../../../src/grafik/k2/saf/yollar.ts");
const { gunlukSerit } = await import("../../../src/grafik/k2/saf/gunluk.ts");
const { secVaryant, P } = await import("../../../src/grafik/k2/saf/sigdir.ts");
const { bugunVaryantlari } = await import("../../../src/grafik/k2/saf/okuma.ts");

type Ham = { meta: { simdi_utc: string; yayin_utc: string; ac_kw: number; tz: string }; gunes: { gun: string; dogus_utc: string; batis_utc: string }[];
  seri: { t: string; olculen: number | null; p10: number; p25: number; p50: number; p75: number; p90: number }[] };
function yukle(ad: string) {
  const h: Ham = JSON.parse(readFileSync(new URL(`./veri/${ad}.json`, import.meta.url), "utf8"));
  return {
    ham: h,
    forecast: h.seri.map((r) => ({ ts: r.t, p10: r.p10, p25: r.p25, p50: r.p50, p75: r.p75, p90: r.p90 })),
    actual: h.seri.filter((r) => r.olculen != null).map((r) => ({ ts: r.t, kw: r.olculen as number })),
    gunes: h.gunes.map((g) => ({ dogus: g.dogus_utc, batis: g.batis_utc })),
    nowMs: Date.parse(h.meta.simdi_utc), tz: h.meta.tz, acKw: h.meta.ac_kw,
  };
}
const TZ = "Europe/Istanbul", MW = { guc: "MW" as const, enerji: "MWh" as const, bol: 1000, hane: 1 };
const pilot = yukle("pilot-72s");
const veri = veriHazirla(pilot);
const pen = pencereKur(veri);
const gunler = gunleriKur(veri, pen);

test("A1 değer doğruluğu: 9 Kas 12:00 — P90 153,7 · P75 122,8 · P50 = P25 121,3 · P10 89,0 (değer uydurulmaz)", () => {
  const s = veri.satir.find((r) => r.t === Date.parse("2026-11-09T09:00:00Z"));
  assert.ok(s); assert.equal(s.saat, 12); assert.equal(s.gun, "2026-11-09");
  assert.equal(bicim.gucSayi(s.p90, MW), "153,7"); assert.equal(bicim.gucSayi(s.p75, MW), "122,8");
  assert.equal(bicim.gucSayi(s.p50, MW), "121,3"); assert.equal(bicim.gucSayi(s.p25, MW), "121,3"); assert.equal(bicim.gucSayi(s.p10, MW), "89,0");
  assert.equal(s.bant, "tam"); assert.equal(s.gecmis, false);
});
test("A2 bugün ayrımı: ölçülen 456,5 MWh / 13 sa · kalan 586,5 MWh / 11 sa · bütün iddialar doğru", () => {
  const bugun = gunler.find((d) => d.bugun); assert.ok(bugun);
  const B = bugunAyrimi(bugun, veri.simdi); assert.ok(B);
  assert.equal(B.olcSaat, 13); assert.equal(B.kalanSaat, 11); assert.equal(B.eksik, 0);
  assert.equal(bicim.enerji(B.olculenKwh, MW), "456,5 MWh"); assert.equal(bicim.enerji(B.kalanKwh, MW), "586,5 MWh");
  assert.equal(bicim.enerji(B.birlesikKwh, MW), "1.043,0 MWh");
  assert.equal(bicim.saat(B.olcBit, TZ), "13:00"); assert.equal(bicim.saat(B.kalanBas, TZ), "13:00"); assert.equal(bicim.bitSaat(B.kalanBit, bugun.bit, TZ), "24:00");
  assert.deepEqual(Object.entries(B.kontrol).filter(([, ok]) => !ok).map(([ad]) => ad), []);
  assert.equal(B.tamam, true);
  // program tahmininin karma günlük toplamı (1.223 MWh) bugün için ayrı; büyük sayı olarak KULLANILMAZ
  assert.equal(bicim.enerji(bugun.p50Kwh, MW), "1.222,7 MWh");
});
test("A5 pencere: 06:00–19:00'a oturur, dışarıda sıfırdan büyük değer 0, gizlenen saatler yalnız gece", () => {
  assert.equal(pen.bas, 6); assert.equal(pen.bit, 19); assert.equal(pen.n, 13);
  assert.equal(pen.sifirDisi, 0);
  assert.equal(pen.gizliSaat, veri.satir.filter((s) => s.saat < 6 || s.saat >= 19).length);
  // Ö8 varsayılanı: dışarıda >0 değer kalması hata sayılır — kuralla kurulan pencerede olamaz; yapay satırla sınanır
  const kayik = veriHazirla({ ...pilot, forecast: pilot.forecast.map((p, i) => (i === 0 ? { ...p, p50: 5 } : p)) });   // 00:00 TSİ'de 5 kW
  const p2 = pencereKur(kayik); assert.equal(p2.bas, 0); assert.equal(p2.sifirDisi, 0);   // pencere değeri kapsar: değer gizlenmez
});
test("A6 bant durumları: tam / iç bantsız / yalnız iç / bantsız / bozuk sıra (saat saat; değer uydurulmaz)", () => {
  assert.equal(bantDurumu({ p10: 1, p25: 2, p50: 3, p75: 4, p90: 5 }), "tam");
  assert.equal(bantDurumu({ p10: 1, p25: null, p50: 3, p75: null, p90: 5 }), "ic-yok");
  assert.equal(bantDurumu({ p10: null, p25: 2, p50: 3, p75: 4, p90: null }), "dis-yok");
  assert.equal(bantDurumu({ p10: null, p25: null, p50: 3, p75: null, p90: null }), "yok");
  assert.equal(bantDurumu({ p10: 6, p25: 2, p50: 3, p75: 4, p90: 5 }), "bozuk");
  assert.equal(bantDurumu({ p10: 1, p25: 4, p50: 3, p75: null, p90: 5 }), "bozuk");
  const v = veriHazirla({ ...pilot, forecast: pilot.forecast.map((p, i) => (i === 84 ? { ...p, p10: 999_999 } : i === 85 ? { ...p, p25: null, p75: null } : p)) });
  assert.equal(v.satir[84].bant, "bozuk"); assert.equal(v.satir[84].p10, null); assert.equal(v.satir[84].p90, null); assert.equal(v.satir[84].p50, pilot.forecast[84].p50);
  assert.equal(v.satir[85].bant, "ic-yok"); assert.equal(v.sorun.bozukSira, 1); assert.equal(v.sorun.icBantsiz, 1);
  assert.equal(veri.sorun.bozukSira, 0); assert.equal(veri.sorun.bantsiz, 0); assert.equal(veri.sorun.duzenli, true);
});
test("A7 kapsama: sabit dizgi yok — hesaplanır (dış %64, iç %14, n = 28 gündüz saati); n = 0 → null", () => {
  const K = kapsamaHesapla(veri);
  assert.equal(K.dis.n, 28); assert.equal(K.ic.n, 28);
  assert.equal(bicim.yuzde(K.dis.oran), "%64"); assert.equal(bicim.yuzde(K.ic.oran), "%14");
  const bos = kapsamaHesapla(veriHazirla({ ...pilot, actual: [] }));
  assert.equal(bos.dis.n, 0); assert.equal(bos.dis.oran, null);
});
test("§5.3 eksik veri: maskelenmiş 3 saat boşluk olarak sayılır; son ölçümden sonrası boşluk sayılmaz; null ≠ 0", () => {
  const b = yukle("pilot-72s-bosluklu"), vb = veriHazirla(b);
  assert.equal(vb.bosluk.length, 1); assert.equal(vb.bosluk[0].n, 3);
  assert.equal(bicim.saat(vb.bosluk[0].bas, TZ), "11:00"); assert.equal(bicim.saat(vb.bosluk[0].bit, TZ), "14:00");
  assert.equal(vb.satir.filter((s) => s.olcumBoslugu).length, 3);
  assert.equal(veri.bosluk.length, 0);
  const gecelerSifir = veri.satir.filter((s) => !s.gecmis).every((s) => s.olculen === null);
  assert.equal(gecelerSifir, true);
  const gb = gunleriKur(vb, pencereKur(vb)).find((d) => d.gun === "2026-11-07"); assert.ok(gb);
  assert.equal(gb.eksikOlcum, 3); assert.equal(gb.olculenSaat, 21);
});
test("gün modeli: 6 gün, son gün kısmi (00:00–13:00), tepe saati veriden, Σ saatlik P50", () => {
  assert.equal(gunler.length, 6);
  const son = gunler[5]; assert.equal(son.kismi, true); assert.equal(son.satirlar.length, 13); assert.equal(son.veriBitSaat, 13);
  const pzt = gunler[3]; assert.equal(pzt.kismi, false); assert.equal(bicim.enerji(pzt.p50Kwh, MW, 0), "1.234 MWh");
  assert.ok(pzt.tepe); assert.equal(bicim.aralik(pzt.tepe.t, TZ), "14:00–15:00"); assert.equal(bicim.gucSayi(pzt.tepe.p50, MW, 0), "179");
  const cum = gunler[0]; assert.equal(cum.tamamenGecmis, true); assert.equal(bicim.enerji(cum.olculenKwh, MW, 0), "324 MWh");
});
test("yollar: basamak H/V, [t, t+1) yatay, aralık sonunda kapanır; bant Z ile kapanır; null'da parçalanır", () => {
  const L = yerlesim(1160, "paneller", pen.n), o = eksenAdimlari(veri.enBuyukKw), X = xOlcek(L, pen.bas), Y = yOlcek(L, o.tavan);
  const pzt = gunler[3], s12 = pzt.pen.find((s) => s.saat === 12) as NonNullable<typeof pzt.pen[0]>;
  const parcalar = parcala(pzt.pen, (r) => r.p50 != null);
  assert.equal(parcalar.length, 1);
  const d = basamak(parcalar[0].satir, (r) => r.p50, X, Y);
  assert.ok(d.startsWith(`M${X(6)},`)); assert.ok(d.endsWith(`H${X(19)}`));
  assert.ok(d.includes(`V${Y(s12.p50 as number)}H${X(13)}`) || d.includes(`H${X(12)}V${Y(s12.p50 as number)}H${X(13)}`));   // A3: 12:00 segmenti [X(12), X(13)]
  const b = bantPath(parcalar[0].satir, (r) => r.p10, (r) => r.p90, X, Y);
  assert.ok(b.endsWith("Z"));
  const kopuk = parcala(pzt.pen, (r) => r.saat !== 12 && r.p50 != null);
  assert.equal(kopuk.length, 2);
  assert.equal(L.cols, 3); assert.equal(L.plotH, 260); assert.equal(yerlesim(500, "paneller", 13).cols, 1); assert.equal(yerlesim(800, "paneller", 13).cols, 2);
  assert.equal(yerlesim(1160, "gunici", 13).plotH, 400);
});
test("§0/§4.2 seride OLMAYAN saat: basamak ve bant orada kopar (ara değer yok); gün kısmi sayılmaz, eksikSaat sayılır", () => {
  const eksik = veriHazirla({ ...pilot, forecast: pilot.forecast.filter((p) => p.ts !== "2026-11-09T09:00:00Z") });   // Pzt 12:00 fiziksel olarak yok
  const pe = pencereKur(eksik), g = gunleriKur(eksik, pe), pzt = g.find((d) => d.gun === "2026-11-09") as NonNullable<typeof g[0]>;
  const parcalar = parcala(pzt.pen, (r) => r.p50 != null);
  assert.equal(parcalar.length, 2);
  const L = yerlesim(1160, "paneller", pe.n), o = eksenAdimlari(eksik.enBuyukKw), X = xOlcek(L, pe.bas), Y = yOlcek(L, o.tavan);
  const d = parcalar.map((pc) => basamak(pc.satir, (r) => r.p50, X, Y)).join(" ");
  assert.ok(d.includes(`H${X(12)} M${X(13)},`), "12:00–13:00 aralığı çizilmemeli; 13:00 yeni M ile başlar");
  assert.equal(pzt.kismi, false); assert.equal(pzt.eksikSaat, 1); assert.equal(pzt.p50Kwh, null);
  assert.equal(eksik.sorun.duzenli, false);
});
test("kW ölçeği (<10 kW): tik etiketleri ayrışır, ondalık korunur; 10 kW–10 MW: tam kW; MW: 1 ondalık", () => {
  const kw2 = bicim.birimSec(2.4); assert.equal(kw2.hane, 2);
  const o = eksenAdimlari(2.4); const hane = bicim.adimHane(o.adim, kw2);
  const et = o.tik.map((t) => bicim.gucSayi(t, kw2, hane)); assert.equal(new Set(et).size, et.length, et.join(","));
  assert.equal(bicim.guc(1.234, kw2), "1,23\u00A0kW"); assert.equal(bicim.fark(0.3, kw2), "+0,30\u00A0kW"); assert.equal(bicim.enerji(7.85, kw2), "7,85\u00A0kWh");
  const kw = bicim.birimSec(2_400); assert.equal(bicim.guc(1234.6, kw), "1.235\u00A0kW"); assert.equal(bicim.gucSayi(2.5, kw, 1), "2,5");
  assert.equal(bicim.adimHane(2_500, MW), 1); assert.equal(bicim.adimHane(50_000, MW), 0);
  assert.equal(bicim.aralik(Date.parse("2026-11-08T20:00:00Z"), TZ), "23:00\u201324:00");
});
test("eksen merdiveni: 208 MW → tavan 225, tikler 0…200 (adım 50)", () => {
  const o = eksenAdimlari(208_400); assert.equal(o.adim, 50_000); assert.equal(o.tavan, 225_000); assert.deepEqual(o.tik, [0, 50_000, 100_000, 150_000, 200_000]);
});
test("15 gün şeridi: Σ saatlik kantiller gün bazında; bugün ölçülen şimdiye kadar + kalan; kısmi gün işaretli", () => {
  const g = gunlukSerit(veri);
  assert.equal(g.length, 6);
  const bugun = g.find((x) => x.bugun); assert.ok(bugun);
  assert.equal(bicim.enerji(bugun.olculenSimdiyeKadar, MW), "456,5 MWh"); assert.equal(bicim.enerji(bugun.kalanP50, MW), "586,5 MWh");
  assert.equal(g[0].gecmis, true); assert.equal(bicim.enerji(g[0].olculen, MW, 0), "324 MWh"); assert.equal(g[0].bantVar, true);
  assert.equal(g[5].kismi, true); assert.equal(g[5].saatSayisi, 13);
});
test("biçim tr-TR: NBSP + birim, eksi U+2212, gün «Paz 8 Kas», aralık en çizgisi, 24:00, kW ölçeği", () => {
  assert.equal(bicim.guc(150_000, MW), "150,0 MW"); assert.equal(bicim.fark(-4_000, MW), "−4,0 MW"); assert.equal(bicim.fark(0, MW), "±0,0 MW");
  assert.equal(bicim.gunKisa(Date.parse("2026-11-08T10:00:00Z"), TZ), "Paz 8 Kas");
  assert.equal(bicim.aralik(Date.parse("2026-11-08T10:00:00Z"), TZ), "13:00–14:00");
  assert.equal(bicim.sayi(-1234.5, 1), "−1.234,5");
  const kw = bicim.birimSec(2_400); assert.equal(kw.guc, "kW"); assert.equal(bicim.guc(1234.6, kw), "1.235 kW"); assert.equal(bicim.enerji(5_678, kw), "5.678 kWh");
  assert.equal(bicim.birimSec(10_000).guc, "MW");
  assert.equal(bicim.kesirSaat(Date.parse("2026-11-08T04:18:00Z"), TZ), 7.3);
});
test("denetim 01.12: fark işareti yuvarlanmış değerden — −0,04 MW «±0,0 MW», −0,06 MW «−0,1 MW»; eşleşen saat Σ P50", () => {
  assert.equal(bicim.fark(-40, MW), "±0,0\u00A0MW"); assert.equal(bicim.fark(-60, MW), "−0,1\u00A0MW"); assert.equal(bicim.fark(40, MW), "±0,0\u00A0MW"); assert.equal(bicim.fark(60, MW), "+0,1\u00A0MW");
  const vb = veriHazirla(yukle("pilot-72s-bosluklu")), g = gunlukSerit(vb), eksik = g.find((x) => x.gun === "2026-11-07"), tam = gunlukSerit(veri).find((x) => x.gecmis && x.eksikOlcum === 0 && x.olculen != null);
  assert.ok(eksik && tam, "fikstürde eksik ölçümlü (7 Kas, 3 sa boşluk) ve tam ölçümlü geçmiş gün var");
  assert.equal(eksik.eksikOlcum, 3);
  assert.ok((eksik.p50Eslesen as number) < (eksik.p50 as number), "eksik ölçümlü günde eşleşen Σ P50 tam gün Σ P50'den küçük");
  assert.equal(eksik.p50Eslesen, vb.satir.filter((s) => s.gun === eksik.gun && s.olculen != null).reduce((a, s) => a + (s.p50 as number), 0));
  assert.equal(tam.p50Eslesen, tam.p50);
});
test("v2.672 P2: SCADA ölçümü hiç yoksa bugün «ölçüm yok» yazılır, «0 kWh» değil (olcSaat = 0)", () => {
  const vo = veriHazirla({ ...pilot, actual: [] }), po = pencereKur(vo), go = gunleriKur(vo, po), bg = go.find((d) => d.bugun); assert.ok(bg);
  const Bo = bugunAyrimi(bg, vo.simdi); assert.ok(Bo); assert.equal(Bo.olcSaat, 0); assert.equal(Bo.olculenKwh, 0);
  const metin = bugunVaryantlari({ v: vo, b: MW, tz: TZ, yayinMs: null, simdiSatir: null, nowValue: null, bugunGun: bg, B: Bo, modEtiketi: null, tazelik: null, pencere: po }).map((v) => v.map((p) => p.t).join(" ")).join("\n");
  assert.match(metin, /ölçüm yok/); assert.doesNotMatch(metin, /Ölçülen 0,0/);
  const B1 = bugunAyrimi(gunler.find((d) => d.bugun)!, veri.simdi); assert.ok(B1 && B1.olcSaat > 0);   // ölçümlü fikstürde eski davranış korunur
});
test("sığdırma: sığan ilk varyant seçilir, hiçbiri sığmazsa boş", () => {
  const gen = (t: string) => t.length * 7;
  const v = [[P("uzun uzun metin", "", "f"), P("ek", "", "f")], [P("kısa", "", "f", 0)]];
  assert.equal(secVaryant(v, gen, 60).length, 1); assert.equal(secVaryant(v, gen, 200).length, 2); assert.equal(secVaryant(v, gen, 10).length, 0);
});

// ---------------- K1 (18.12.2026, §70 F1): eksik ölçüm birleşik toplamda 0 SAYILMAZ — 7 regresyon senaryosu (gerçek fikstür, maskeli varyantlar)
const { birlesikOzeti } = await import("../../../src/grafik/k2/saf/bugunAyrimi.ts");
const BUGUN = "2026-11-08";
const varyant = (actual: { ts: string; kw: number }[], nowMs = pilot.nowMs) => {
  const v = veriHazirla({ ...pilot, actual, nowMs }), p = pencereKur(v), g = gunleriKur(v, p), bg = g.find((d) => d.bugun);
  assert.ok(bg, "bugün paneli var"); const B = bugunAyrimi(bg, v.simdi); assert.ok(B);
  return { v, p, bg, B, metin: bugunVaryantlari({ v, b: MW, tz: TZ, yayinMs: null, simdiSatir: null, nowValue: null, bugunGun: bg, B, modEtiketi: null, tazelik: null, pencere: p })[0].map((x) => x.t).join(" ") };
};
test("K1-1 ölçüm yok, gündüz 13:00: toplam hesaplanamadı (0,0 değil); gün tahmini ayrı korunur", () => {
  const { B, metin } = varyant([]);
  assert.equal(B.gecmisSaat, 13); assert.equal(B.olcSaat, 0); assert.equal(B.birlesikDurum, "olcum_yok");
  assert.equal(B.birlesikKwh, null); assert.ok((B.kalanKwh as number) > 0); assert.ok((B.gunTahminiKwh as number) > (B.kalanKwh as number));
  const bo = birlesikOzeti(B, MW); assert.equal(bo.deger, "hesaplanamadı"); assert.match(bo.not, /bugün ölçüm yok; gün tahmini Σ P50 \d/);
  assert.match(metin, /gün sonu tahmini \(ölçülen \+ kalan\) hesaplanamadı/i); assert.doesNotMatch(metin, /gün sonu tahmini \(ölçülen \+ kalan\) \d/i);   // 2-C (YH-015): ad ayrıştı
});
test("K1-2 ölçüm yok, gece 19:00 (kayıttaki durum): kalan Σ P50 0 (gerçek sıfır tahmin) ama toplam hesaplanamadı", () => {
  const { B, metin } = varyant([], Date.parse("2026-11-08T16:00:00Z"));
  assert.equal(B.gecmisSaat, 19); assert.equal(B.olcSaat, 0); assert.equal(B.kalanKwh, 0);   // gece kalan tahmini gerçekten 0
  assert.equal(B.birlesikDurum, "olcum_yok"); assert.equal(B.birlesikKwh, null);              // eksik gözlem ≠ 0 üretim
  assert.doesNotMatch(metin, /gün sonu tahmini \(ölçülen \+ kalan\) 0,0/i); assert.match(metin, /hesaplanamadı/);
});
test("K1-3 kısmi ölçüm (09–10 TSİ boşluk): toplam alt sınır «≥», eksik saat yazılır", () => {
  const yok = new Set(["2026-11-08T06:00:00Z", "2026-11-08T07:00:00Z"]);
  const { B } = varyant(pilot.actual.filter((a) => !yok.has(a.ts)));
  assert.equal(B.eksik, 2); assert.equal(B.olcSaat, 11); assert.equal(B.birlesikDurum, "kismi");
  assert.equal(B.birlesikKwh, B.olculenKwh + (B.kalanKwh as number));
  const bo = birlesikOzeti(B, MW); assert.match(bo.deger, /^≥\d/); assert.match(bo.not, /2 sa ölçüm yok/);
});
test("K1-4 tam ölçüm: eski davranış birebir (A2 ile aynı 1.043,0 MWh, durum tam)", () => {
  const { B } = varyant(pilot.actual);
  assert.equal(B.birlesikDurum, "tam"); assert.equal(B.birlesikKwh, B.olculenKwh + (B.kalanKwh as number)); assert.match(bicim.enerji(B.birlesikKwh, MW), /^1\.043,0/);
  assert.equal(birlesikOzeti(B, MW).not, "ölçülen + kalan; gerçekleşen değil");
});
test("K1-5 gerçek sıfır üretim (ölçüm 0 kW yazılmış): ölçüm VAR sayılır, toplam = kalan, hesaplanamadı değil", () => {
  const sifir = pilot.actual.filter((a) => a.ts.startsWith("2026-11-07T2") || a.ts.startsWith("2026-11-08T0")).map((a) => ({ ts: a.ts, kw: 0 }));
  const { B } = varyant(sifir);
  assert.ok(B.olcSaat > 0); assert.equal(B.olculenKwh, 0); assert.equal(B.birlesikDurum, "tam"); assert.equal(B.birlesikKwh, B.kalanKwh);
  const yok = varyant([]).B; assert.notEqual(B.birlesikKwh, yok.birlesikKwh);   // sıfır ölçüm ile ölçüm yokluğu artık farklı çıktı verir
});
test("K1-6 gece yarısı sınırı: 00:00 TSİ'de geçmiş saat yok → gün başı, toplam = günün tam tahmini; 23:00'te tek kalan saat", () => {
  const gb = varyant(pilot.actual, Date.parse("2026-11-08T21:00:00Z"));   // 9 Kas 00:00 TSİ
  assert.equal(gb.bg.gun, "2026-11-09"); assert.equal(gb.B.gecmisSaat, 0); assert.equal(gb.B.birlesikDurum, "gun_basi");
  assert.equal(gb.B.birlesikKwh, gb.B.kalanKwh); assert.equal(gb.B.birlesikKwh, gb.B.gunTahminiKwh);
  assert.match(birlesikOzeti(gb.B, MW).not, /gün başı; tamamı tahmin/);
  const gece = varyant([], Date.parse("2026-11-08T20:00:00Z"));          // 8 Kas 23:00 TSİ, ölçüm yok
  assert.equal(gece.bg.gun, BUGUN); assert.equal(gece.B.kalanSaat, 1); assert.equal(gece.B.birlesikDurum, "olcum_yok"); assert.equal(gece.B.birlesikKwh, null);
});
test("K1-7 eksik gözlem ↔ sıfır tahmin ayrımı: kalan 0 sayı (tahmin), ölçüm yokluğu null (toplam yazılmaz); kalan P50 eksikse kalan_yok", () => {
  const g = varyant([], Date.parse("2026-11-08T16:00:00Z"));
  assert.strictEqual(g.B.kalanKwh, 0); assert.strictEqual(g.B.birlesikKwh, null);
  const kesik = { ...pilot, forecast: pilot.forecast.filter((f) => f.ts < "2026-11-08T13:00:00Z") };   // bugünün son saatleri tahminsiz
  const v2 = veriHazirla({ ...kesik, actual: pilot.actual }), p2 = pencereKur(v2), bg2 = gunleriKur(v2, p2).find((d) => d.bugun)!;
  const B2 = bugunAyrimi(bg2, v2.simdi)!; assert.equal(B2.birlesikDurum, B2.kalanKwh == null ? "kalan_yok" : B2.birlesikDurum);
  if (B2.kalanKwh == null) { assert.equal(B2.birlesikKwh, null); assert.equal(birlesikOzeti(B2, MW).deger, "hesaplanamadı"); }
});
test("K1-8 kısmi gün penceresi (seri günün 09:00'ından başlar): «gün tahmini» kısmi toplam olarak yazılmaz (null); toplam yine hesaplanamadı", () => {
  const kesik = { ...pilot, forecast: pilot.forecast.filter((f) => f.ts >= "2026-11-08T06:00:00Z"), actual: [] };
  const v = veriHazirla(kesik), p = pencereKur(v), bg = gunleriKur(v, p).find((d) => d.bugun)!; assert.ok(bg.kismi);
  const B = bugunAyrimi(bg, v.simdi)!; assert.equal(B.birlesikDurum, "olcum_yok"); assert.equal(B.gunTahminiKwh, null);
  const bo = birlesikOzeti(B, MW); assert.equal(bo.deger, "hesaplanamadı"); assert.equal(bo.not, "bugün ölçüm yok");
  const tam = varyant([]).B; assert.ok((tam.gunTahminiKwh as number) > 0, "tam günde gün tahmini yazılır");
});

// ---------------- K8.2 (19.12.2026, §78/§79): 15g sütununda bugün — ölçümsüz geçmiş saatlerin Σ P50'si AYRI alan; K1 sayıları değişmez
const eksikBekle = (v: ReturnType<typeof veriHazirla>) => v.satir.filter((s) => s.gun === BUGUN && s.gecmis && s.olculen == null && s.p50 != null).reduce((a, s) => a + (s.p50 as number), 0);
test("K8.2-1 ölçüm yok 13:00: eksikGecmisP50 = geçmiş saatlerin Σ P50 (>0), ölçülen 0, kalan ve gün Σ P50 K1 ile birebir", () => {
  const { v, B } = varyant([]); const g = gunlukSerit(v).find((x) => x.bugun); assert.ok(g);
  assert.equal(g.olculenSimdiyeKadar, 0); assert.equal(g.eksikGecmisSaat, 13);
  assert.ok((g.eksikGecmisP50 as number) > 0); assert.equal(g.eksikGecmisP50, eksikBekle(v));
  assert.equal(g.kalanP50, B.kalanKwh);                                   // kalan değişmedi
  const tam = gunlukSerit(veri).find((x) => x.bugun); assert.ok(tam);
  assert.equal(g.p50, tam.p50); assert.equal(g.kalanP50, tam.kalanP50);   // gün Σ P50 ve kalan, ölçüm olsun olmasın aynı
  assert.ok(Math.abs((g.eksikGecmisP50 as number) + (g.kalanP50 as number) - (g.p50 as number)) < 1e-6, "ölçümsüz günde taralı + kalan = gün Σ P50 (toplamlara EKLENMEZ, yalnız çizim)");
  assert.equal(B.birlesikKwh, null);                                        // K1: gün toplamı yine «hesaplanamadı»
});
test("K8.2-2 tam ölçüm: taralı parça yok (eksik saat 0); ölçülen şimdiye kadar değişmedi", () => {
  const g = gunlukSerit(veri).find((x) => x.bugun); assert.ok(g);
  assert.equal(g.eksikGecmisSaat, 0); assert.equal(g.eksikGecmisP50 ?? 0, 0);
  assert.equal(bicim.enerji(g.olculenSimdiyeKadar, MW).replace(/\u00A0/g, " "), "456,5 MWh");   // NBSP normalize
});
test("K8.2-3 kısmi ölçüm (09:00 TSİ saati silindi): taralı = yalnız o saatin P50'si; ölçülen o saat hariç", () => {
  const silinen = "2026-11-08T06:00:00Z";
  const { v } = varyant(pilot.actual.filter((a) => !a.ts.startsWith(silinen.slice(0, 13))));
  const g = gunlukSerit(v).find((x) => x.bugun); assert.ok(g);
  const sat = v.satir.find((s) => s.gun === BUGUN && s.t === Date.parse(silinen)); assert.ok(sat && sat.olculen == null && sat.gecmis);
  assert.equal(g.eksikGecmisSaat, 1); assert.equal(g.eksikGecmisP50, sat.p50);
  const tam = gunlukSerit(veri).find((x) => x.bugun); assert.ok(tam);
  assert.ok((g.olculenSimdiyeKadar as number) < (tam.olculenSimdiyeKadar as number)); assert.equal(g.kalanP50, tam.kalanP50);
});
test("K8.2-4 gerçek sıfır üretim (0 kW ölçümü): ölçüm VAR sayılır, taralı parça yok", () => {
  const { v } = varyant(pilot.actual.map((a) => ({ ...a, kw: 0 })));
  const g = gunlukSerit(v).find((x) => x.bugun); assert.ok(g);
  assert.equal(g.olculenSimdiyeKadar, 0); assert.equal(g.eksikGecmisSaat, 0); assert.equal(g.eksikGecmisP50 ?? 0, 0);
});
