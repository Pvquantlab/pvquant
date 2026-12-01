/** grafik-p0: saf kurucu — yapı/snapshot pinleri: seri sırası, renkler YALNIZ jeton adından (sahte oku), tooltip tek şablon, aria,
 *  connectNulls:false, dar/dataZoom davranışı, toplam eşitliği (grafik = girdi ±0,5 %), performans bütçesi (bilgi). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("../panel/ts-cozucu.mjs", import.meta.url);
const { tahminOption, ariaCumlesi } = await import("../../src/grafik/kurucu/tahminOption.ts");
const { temaKur, JETON } = await import("../../src/grafik/tema.ts");
const H = 3_600_000, BAS = Date.parse("2026-11-28T21:00:00Z"), TZ = "Europe/Istanbul";
const tema = temaKur((ad) => `jeton(${ad})`, false);
const PROFIL = [0, 0, 0, 0, 0, 0.01, 0.09, 0.26, 0.45, 0.63, 0.76, 0.84, 0.86, 0.84, 0.76, 0.63, 0.45, 0.26, 0.09, 0.01, 0, 0, 0, 0];
const seri = (n: number, ac = 12_000) => Array.from({ length: n }, (_, i) => { const p50 = Math.min(ac, Math.round(PROFIL[(i + 3) % 24] * 15_230)); return { ts: new Date(BAS + i * H).toISOString(), p10: Math.round(p50 * 0.8), p25: Math.round(p50 * 0.9), p50, p75: Math.min(ac, Math.round(p50 * 1.1)), p90: Math.min(ac, Math.round(p50 * 1.2)) }; });
const plant = { acCapacityKw: 12_000, lat: 38.4, lon: 34.6, timezone: TZ };
const girdi = (ek: Record<string, unknown> = {}) => ({ forecast: seri(72), plant, nowMs: BAS + 24 * H, nowValue: 100, mode: "hourly" as const,
  actual: Array.from({ length: 24 }, (_, i) => ({ ts: new Date(BAS + i * H).toISOString(), kw: i >= 10 && i < 13 ? NaN : Math.round(PROFIL[(i + 3) % 24] * 14_000) })).filter((a) => !Number.isNaN(a.kw)),
  gunes: [0, 1, 2].map((g) => ({ dogus: new Date(BAS + g * 24 * H + 7.9 * H).toISOString(), batis: new Date(BAS + g * 24 * H + 17.6 * H).toISOString() })),
  dar: false, cizimYuksekligiPx: 278, dataZoom: true, ...ek });

test("seri sırası ve adları sabit (snapshot pini); «şimdi» etiketi", () => {
  const { option } = tahminOption(girdi(), tema);
  const simdi = (option.series as { name: string; markLine?: { label?: { formatter?: string } } }[]).find((s) => s.name === "__simdi")!;
  assert.equal(simdi.markLine!.label!.formatter, "şimdi");
  const adlar = (option.series as { name: string }[]).map((s) => s.name);
  assert.deepEqual(adlar, ["bantDisGecmis", "bantDisGecmis", "bantDisGelecek", "bantDisGelecek", "bantIcGecmis", "bantIcGecmis", "bantIcGelecek", "bantIcGelecek",
    "gerceklesen", "p50Gecmis", "p50Gelecek", "__kurallar", "__simdi", "__simdiNoktasi"]);   // 72 sa: doğuş/batış işaretleri yok (gece şeridi yeter)
  const kisa = tahminOption(girdi({ forecast: seri(30), nowMs: BAS + 12 * H }), tema);
  assert.ok((kisa.option.series as { name: string }[]).some((s) => s.name === "__gunes"));   // ≤48 sa: etiketli işaretler
});
test("hiçbir renk literal değil: option içindeki her color/fill jeton(…) biçiminde; transparent dışında ham değer yok", () => {
  const { option } = tahminOption(girdi(), tema);
  const js = JSON.stringify(option, (k, v) => (typeof v === "function" ? undefined : v));
  const renkler = [...js.matchAll(/"(?:color|fill|borderColor|backgroundColor|fillerColor)":"([^"]*)"/g)].map((m) => m[1]);
  assert.ok(renkler.length > 20);
  for (const r of renkler) assert.ok(r.startsWith("jeton(--") || r === "transparent", `literal renk: ${r}`);
  assert.doesNotMatch(js, /#[0-9a-fA-F]{6}\b|rgba?\(/);
  for (const ad of Object.values(JETON)) assert.ok(typeof ad === "string" && ad.startsWith("--"));
});
test("eksik veri bağlanmaz, gerçekleşen boşluğu şerit olur, amber yalnız gerçekleşen", () => {
  const { option, ozet } = tahminOption(girdi(), tema);
  const s = option.series as { name: string; connectNulls?: boolean; lineStyle?: { color: string }; markArea?: { data: unknown[] } }[];
  for (const x of s.filter((y) => ["gerceklesen", "p50Gecmis", "p50Gelecek"].includes(y.name))) assert.equal(x.connectNulls, false);
  assert.equal(s.find((y) => y.name === "gerceklesen")!.lineStyle!.color, "jeton(--chart-actual)");
  const amberli = s.filter((y) => JSON.stringify(y, (k, v) => (typeof v === "function" ? undefined : v)).includes("--chart-actual")).map((y) => y.name);
  assert.deepEqual(amberli, ["gerceklesen"]);
  assert.equal(ozet.boslukSaat, 3); assert.equal(ozet.gercekSaat, 21); assert.equal(ozet.geceSerit, 4);
  const kurallar = s.find((y) => y.name === "__kurallar")!;
  assert.ok(kurallar.markArea!.data.length >= 5);
});
test("tooltip tek şablon: aralık başlığı, geçmiş/tahmin, satır sırası tahmin→gerçek→fark→bant→AC, «—» ve notlar", () => {
  const { option } = tahminOption(girdi(), tema);
  const fmt = (option.tooltip as { formatter: (p: unknown) => string }).formatter;
  const cat = (i: number) => new Date(BAS + i * H).toISOString();
  const h12 = fmt([{ axisValue: cat(14) }]);
  assert.match(h12, /<b>29 Kas 14:00–15:00<\/b> <span[^>]*>geçmiş<\/span>/);
  const sira = ["Tahmin P50", "Gerçekleşen", "Fark (gerçek − tahmin)", "P25–P75", "P10–P90", "AC payı"].map((e) => h12.indexOf(e));
  assert.ok(sira.every((v, i) => v >= 0 && (i === 0 || v > sira[i - 1])), `sıra bozuk: ${sira}`);
  assert.match(h12, /MW/);
  const h11 = fmt([{ axisValue: cat(11) }]);                       // ölçüm boşluğu
  assert.match(h11, /Gerçekleşen<\/td><td[^>]*>—<\/td>/); assert.match(h11, /ölçüm yok/);
  assert.doesNotMatch(h11, /0,00 MW<\/td><\/tr><tr><td[^>]*>Fark/);
  const h30 = fmt([{ axisValue: cat(30) }]);
  assert.match(h30, /tahmin<\/span>/); assert.doesNotMatch(h30, /Gerçekleşen/);
  assert.equal(fmt([]), "");
  assert.match(h12, /jeton\(--chart-muted\)/);
});
test("toplam eşitliği: P50 serileri girdinin toplamına eşit (±0,5 %); eksen kW ham, biçim MW", () => {
  const g = girdi();
  const { option, ozet } = tahminOption(g, tema);
  const s = option.series as { name: string; data: (number | null)[] }[];
  const topla = (ad: string) => s.find((x) => x.name === ad)!.data.reduce<number>((a, v) => a + (v ?? 0), 0);
  const sinirDeger = g.forecast[24].p50;   // sınır örneği iki seride de var
  const grafik = topla("p50Gecmis") + topla("p50Gelecek") - sinirDeger;
  const girdiToplam = g.forecast.reduce((a, p) => a + p.p50, 0);
  assert.ok(Math.abs(grafik - girdiToplam) / girdiToplam < 0.005);
  assert.equal(ozet.p50ToplamKwh, girdiToplam);
  assert.equal(ozet.birim.ad, "MW"); assert.equal((option.yAxis as { max: number }).max, 15_000);   // ince merdiven: 12 MW → 15 MW tavan
  const fmt = (option.yAxis as { axisLabel: { formatter: (v: number) => string } }).axisLabel.formatter;
  assert.equal(fmt(15_000), "15"); assert.equal(fmt(5_000), "5"); assert.equal(fmt(0), "0");
});
test("yön B: gelecek P50 kesikli + doğrusal, dış bant noktalı kenar, zebra/raf, 15g aralık kutusu; yön A: düz + yumuşatılmış + gece şeridi", () => {
  const A = tahminOption(girdi(), tema).option.series as Record<string, any>[];
  const B = tahminOption(girdi({ yon: "B" as const }), tema).option.series as Record<string, any>[];
  const g = (s: Record<string, any>[], ad: string) => s.find((x) => x.name === ad)!;
  assert.equal(g(A, "p50Gelecek").lineStyle.type, "solid"); assert.deepEqual(g(B, "p50Gelecek").lineStyle.type, [7, 5]);
  assert.equal(g(A, "p50Gelecek").smooth, 0.3); assert.equal(g(B, "p50Gelecek").smooth, 0);
  assert.equal(g(A, "bantDisGelecek").lineStyle.type, "dashed"); assert.equal(g(B, "bantDisGelecek").lineStyle.type, "dotted");
  assert.equal(g(A, "gerceklesen").showSymbol, true); assert.equal(g(B, "gerceklesen").showSymbol, false);
  assert.equal(g(A, "p50Gelecek").lineStyle.color, "jeton(--chart-p50-strong)");
  const kA = g(A, "__kurallar").markArea.data.length, kB = g(B, "__kurallar").markArea.data.length;
  assert.ok(kA > 0 && kB > 0);
  const gunB = tahminOption(girdi({ forecast: seri(360), mode: "daily" as const, actual: [], yon: "B" as const }), tema).option.series as { name: string }[];
  assert.deepEqual(gunB.map((s) => s.name), ["gunlukAralikKutu", "__kurallar", "__simdi"]);
});
test("tutarsız bant saati çizilmez ve sayılır; p10>p90 sessizce düzeltilmez", () => {
  const f = seri(48); f[30] = { ...f[30], p10: f[30].p90, p90: f[30].p10 };
  const { option, ozet } = tahminOption(girdi({ forecast: f }), tema);
  assert.equal(ozet.tutarsizSaat, 1);
  const s = option.series as { name: string; data: (number | null)[] }[];
  assert.equal(s.filter((x) => x.name === "bantDisGelecek")[0].data[30], null);
  const fmt = (option.tooltip as { formatter: (p: unknown) => string }).formatter;
  assert.match(fmt([{ axisValue: f[30].ts }]), /tutarsız/);
});
test("kırpma: tavana dayalı bant → kırpık şerit ve tooltip notu; AC etiketi birimli", () => {
  const { option, ozet } = tahminOption(girdi(), tema);
  assert.ok(ozet.kirpikSaat > 0);
  const fmt = (option.tooltip as { formatter: (p: unknown) => string }).formatter;
  const kirpikTs = girdi().forecast.find((p) => p.p90 === 12_000)!.ts;
  assert.match(fmt([{ axisValue: kirpikTs }]), /AC sınırına dayalı/);
  assert.equal((option.graphic as { style: { text: string } }[])[0].style.text, "AC sınırı 12,00 MW");
});
test("dar ekran: punto 11, dokunmada tooltip, slider yok, eksen adı yok; geniş: slider + eksen adı", () => {
  const dar = tahminOption(girdi({ dar: true }), tema).option as Record<string, any>;
  assert.equal(dar.xAxis[0].axisLabel.fontSize, 11.5); assert.equal(dar.tooltip.triggerOn, "click"); assert.equal(dar.dataZoom.length, 1); assert.equal(dar.yAxis.name, undefined);
  const genis = tahminOption(girdi(), tema).option as Record<string, any>;
  assert.equal(genis.dataZoom.length, 2); assert.equal(genis.yAxis.name, "Güç [MW]");
  assert.equal(genis.xAxis.length, 2);   // 30.11: ikinci eksen gün adı (öğlen örneğinde «Çar 2 Ara»)
  assert.equal(genis.xAxis[1].axisLabel.formatter(new Date(BAS + 36 * H).toISOString()), "30 Kas Pzt");   // Intl tr-TR sırası: gün ay haftagünü
  assert.equal(genis.xAxis[1].axisLabel.interval(36, ""), true); assert.equal(genis.xAxis[1].axisLabel.interval(35, ""), false);
  assert.deepEqual(genis.dataZoom[0].xAxisIndex, [0, 1]);
  assert.equal(genis.dataZoom[0].zoomOnMouseWheel, "ctrl");
  assert.equal(tahminOption(girdi({ dataZoom: false }), tema).option.dataZoom, undefined);
});
test("aria: enabled + decal kipi; cümle sayı uydurmaz, eksikleri söyler; boş veri dürüst", () => {
  const { option, ozet } = tahminOption(girdi({ desen: true }), tema);
  assert.deepEqual(option.aria, { enabled: true, label: { enabled: false }, decal: { show: true } });
  const c = ariaCumlesi(ozet, TZ, "hourly");
  assert.match(c, /^Saatlik üretim tahmini 29 Kas 00:00 – 2 Ara 00:00; beklenen toplam .* MWh; tepe 12,00 MW \(/);
  const g = tahminOption(girdi({ forecast: seri(360), mode: "daily" as const, actual: [] }), tema);
  assert.match(ariaCumlesi(g.ozet, TZ, "daily"), /^Günlük üretim tahmini .*15 gün; beklenen toplam .*; en yüksek gün /);
  assert.match(c, /gerçekleşen 21 saatte/); assert.match(c, /3 saat ölçüm yok/); assert.match(c, /P10–P90 aralığı çizili/); assert.match(c, /kırpık/);
  const bos = tahminOption(girdi({ forecast: [], actual: [], gunes: [] }), tema);
  assert.equal(ariaCumlesi(bos.ozet, TZ, "hourly"), "Tahmin grafiği: gösterilecek veri yok.");
  assert.ok((bos.option.series as { data?: unknown[] }[]).every((x) => !x.data || x.data.length === 0));   // veri yok; çökmez
});
test("günlük kip (15g): günlük ENERJİ çubukları + P10–P90 bıyığı; toplam = tablo kuralı; kısmî gün notu; AC yok; eksen MWh", () => {
  const f = seri(360);
  const { option, ozet } = tahminOption(girdi({ forecast: f, mode: "daily" as const, actual: [] }), tema);
  assert.equal(ozet.gunlukSatir, 15); assert.equal(ozet.enerjiKip, true); assert.equal(ozet.birim.ad, "MWh");
  const adlar = (option.series as { name: string }[]).map((s) => s.name);
  assert.deepEqual(adlar, ["gunlukGecmis", "gunlukGelecek", "gunlukAralik", "__kurallar", "__simdi"]);
  const s = option.series as { name: string; type: string; data: unknown[] }[];
  assert.equal(s[0].type, "bar"); assert.equal(s[2].type, "custom");
  // toplam eşitliği: çubuklar (geçmiş+gelecek) = girdi Σ p50 (kuyruk sıfır günü düşmediyse)
  const cubukToplam = [...s[0].data, ...s[1].data].reduce<number>((a, v) => a + (v === null ? 0 : typeof v === "number" ? v : (v as { value: number }).value), 0);
  assert.ok(Math.abs(cubukToplam - ozet.p50ToplamKwh) < 1e-6);
  assert.equal((option.yAxis as { name?: string }).name, "Enerji [MWh]");
  assert.equal((option.graphic as unknown[]).length, 0);   // AC etiketi enerji kipinde yok
  const fmt = (option.tooltip as { formatter: (p: unknown) => string }).formatter;
  const h = fmt([{ axisValue: "29 Kas" }]);
  assert.match(h, /29 Kas · günlük toplam/); assert.match(h, /Tahmin P50/); assert.match(h, /P10–P90/); assert.doesNotMatch(h, /kısmî gün/);   // 29 Kas tam gün
  assert.match(fmt([{ axisValue: "29 Kas" }]), /günlük toplam/);
  const kismi = tahminOption(girdi({ forecast: f.slice(3), mode: "daily" as const, actual: [] }), tema);
  assert.match((kismi.option.tooltip as { formatter: (p: unknown) => string }).formatter([{ axisValue: "29 Kas" }]), /Günün 21 saati pencerede; kısmî gün/);
  assert.doesNotMatch(h, /Gerçekleşen<\/td><td[^>]*>[0-9]/);   // ölçüm yok → toplam uydurulmaz
});
test("günlük enerji: gerçekleşen yalnız 24 saati ölçülmüş günde; eksik günde null; kuyruk sıfır kısmî gün düşer", async () => {
  const { gunlukEnerji } = await import("../../src/grafik/veri/gunluk.ts");
  const f = seri(72).slice(3);   // 29 Kas 03:00'dan başlar → 21 sa kısmî gün + 2 tam gün
  const tam = f.slice(21, 45).map((p) => ({ ts: p.ts, kw: p.p50 })), eksik = f.slice(45, 58).map((p) => ({ ts: p.ts, kw: p.p50 }));
  const g = gunlukEnerji(f, [...tam, ...eksik], TZ);
  assert.equal(g.length, 3); assert.equal(g[0].saat, 21); assert.equal(g[0].kismi, true); assert.equal(g[0].gercekKwh, null);
  assert.equal(g[1].saat, 24); assert.equal(g[1].gercekKwh, g[1].p50Kwh); assert.equal(g[2].gercekKwh, null); assert.equal(g[2].gercekSaat, 13);
  assert.equal(g[1].p10Kwh, f.slice(21, 45).reduce((a, p) => a + (p.p10 as number), 0));
  const sifir = gunlukEnerji([...f.slice(0, 45), { ts: f[45].ts, p50: 0, p10: 0, p90: 0 }], [], TZ);
  assert.equal(sifir.length, 2);   // 1 Ara 00:00 tek saat 0 → kuyruk düşer
});
test("bantsız eski koşu (Mod A/B): bant serisi yok, lejant iddiası yok, P50 çizilir", () => {
  const f = seri(48).map((p) => ({ ts: p.ts, p50: p.p50, p10: null, p90: null }));
  const { option, ozet } = tahminOption(girdi({ forecast: f }), tema);
  assert.equal(ozet.disBant, false); assert.equal(ozet.icBant, false);
  assert.ok(!(option.series as { name: string }[]).some((s) => s.name.startsWith("bant")));
});
test("performans (bilgi): 408 saat + 5 kantil + gerçekleşen kurucu ≤ 60 ms; 20k nokta lttb", () => {
  const g = girdi({ forecast: seri(408) });
  const t0 = performance.now(); for (let i = 0; i < 5; i++) tahminOption(g, tema); const ms = (performance.now() - t0) / 5;
  console.log(`  kurucu 408 sa: ${ms.toFixed(1)} ms`);
  assert.ok(ms < 60, `kurucu ${ms} ms > 60`);
  const buyuk = Array.from({ length: 2_500 }, (_, i) => ({ ts: new Date(BAS + i * H).toISOString(), p10: 1, p50: 2, p90: 3 }));
  const { option } = tahminOption(girdi({ forecast: buyuk, actual: [], gunes: [] }), tema);
  assert.equal((option.series as { name: string; sampling?: string }[]).find((s) => s.name === "p50Gelecek")!.sampling, "lttb");
});
