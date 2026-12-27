/** YH-006 (27.12.2026) — kapsamlı ürün denetimi G2-B28, V2-Y01 (E08, E22): günlük olası aralık web'de HESAPLANMAZ.
 *  Eskiden Tahminler ve Paylaşım saatlik P10 / P90'ları topluyordu (214,6–977,5 MWh); Yarının riski senaryo gün toplamının kantilini
 *  gösteriyordu (269,3–802,3 MWh). Sunucu artık üç yüzeye de aynı işlevden aynı sayıyı verir (tests/test_yh006_gunluk_aralik.py);
 *  web yalnız gösterir. Sunucu alanı göndermiyorsa aralık gösterilmez: saatlik toplam günlük aralık diye sunulmaz. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { gunlukToplamlar, mwhOndalik } = await import("../../src/features/sayfalar/tahminPencere.ts");
const { ornekTahmin } = await import("../../src/api/ornek.ts");
const oku = (p: string) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");
const sunucu = (p: string) => readFileSync(new URL(`../../../${p}`, import.meta.url), "utf8");

const TZ = "Europe/Istanbul";
const TAM = { gun: "2026-06-22", kapsam: "tam", gecerli_gunduz_saat: 14, beklenen_gunduz_saat: 14, saat: 24, takvim_saat: 24, neden: null, aciklama: "" };

/** 21 Haz 00:00 İstanbul'dan 72 saat; gündüz (06–19 yerel) 500 kW, gece 0; P10 = 0,8·P50, P90 = 1,2·P50. */
function seri(bantsiz = false) {
  const bas = Date.UTC(2026, 5, 20, 21, 0, 0), out: { ts: string; p50_kw: number; p10_kw: number | null; p90_kw: number | null }[] = [];
  for (let i = 0; i < 72; i++) {
    const saat = i % 24, kw = saat >= 6 && saat <= 19 ? 500 : 0;
    out.push({ ts: new Date(bas + i * 36e5).toISOString(), p50_kw: kw, p10_kw: bantsiz ? null : kw * 0.8, p90_kw: bantsiz ? null : kw * 1.2 });
  }
  return out;
}

test("günlük aralık sunucudan okunur; saatlik P10 / P90 toplanmaz", () => {
  const kapsam = [{ ...TAM, gun: "2026-06-21", aralik_p10_kwh: 6240.5, aralik_p90_kwh: 7710.25 }, { ...TAM, aralik_p10_kwh: 6100, aralik_p90_kwh: 7900 }, { ...TAM, gun: "2026-06-23" }];
  const g = gunlukToplamlar(seri(), TZ, kapsam);
  assert.deepEqual(g.map((x) => [x.etiket, x.p50Kwh, x.p10Kwh, x.p90Kwh]), [["21 Haz", 7000, 6240.5, 7710.25], ["22 Haz", 7000, 6100, 7900], ["23 Haz", 7000, null, null]]);
  const saatlikToplam = [7000 * 0.8, 7000 * 1.2];
  assert.notEqual(g[0].p10Kwh, saatlikToplam[0]); assert.notEqual(g[0].p90Kwh, saatlikToplam[1]);
  assert.ok((g[0].p10Kwh as number) > saatlikToplam[0] && (g[0].p90Kwh as number) < saatlikToplam[1], "senaryo aralığı saatlik toplamdan dardır");
});

test("sunucu aralık göndermiyorsa (eski sunucu, bantsız koşu, ucu eksik gün) aralık gösterilmez; uydurulmaz", () => {
  for (const kapsam of [[], [TAM], [{ ...TAM, aralik_p10_kwh: null, aralik_p90_kwh: null }], [{ ...TAM, aralik_p10_kwh: 6100 }], [{ ...TAM, aralik_p10_kwh: 6100, aralik_p90_kwh: Number.NaN }]]) {
    const g = gunlukToplamlar(seri(), TZ, kapsam as never);
    assert.ok(g.every((x) => x.p10Kwh === null && x.p90Kwh === null), JSON.stringify(kapsam)); assert.equal(g[1].p50Kwh, 7000);
  }
  assert.ok(gunlukToplamlar(seri(), TZ).every((x) => x.p10Kwh === null), "kapsam verilmeyince de saatlik toplam dönmez");
  // gündüz verisi olmayan gün: toplam da aralık da yok
  const veriYok = gunlukToplamlar(seri(), TZ, [{ ...TAM, kapsam: "veri_yok", gecerli_gunduz_saat: 0, neden: "eksik", aciklama: "tahmin yok", aralik_p10_kwh: 1, aralik_p90_kwh: 2 }]);
  assert.equal(veriYok[1].p50Kwh, null); assert.equal(veriYok[1].p10Kwh, null); assert.equal(veriYok[1].p90Kwh, null);
  // bantsız koşuda sunucu aralık verse bile P50 toplamı aynen; aralık yine yalnız sunucudan
  assert.equal(gunlukToplamlar(seri(true), TZ, [{ ...TAM, aralik_p10_kwh: 6100, aralik_p90_kwh: 7900 }])[1].p10Kwh, 6100);
});

test("pencerenin kırptığı günde aralık gösterilmez: P50 kısmi toplam, sunucunun aralığı tam gün içindir", () => {
  const kapsam = [{ ...TAM, gun: "2026-06-21", aralik_p10_kwh: 6240.5, aralik_p90_kwh: 7710.25 }, { ...TAM, aralik_p10_kwh: 6100, aralik_p90_kwh: 7900 }, { ...TAM, gun: "2026-06-23", aralik_p10_kwh: 6000, aralik_p90_kwh: 8000 }];
  const kirpik = gunlukToplamlar(seri().slice(0, 60), TZ, kapsam);   // 3. günün yalnız ilk 12 saati pencerede
  assert.deepEqual(kirpik.map((x) => [x.etiket, x.saat, x.kismi, x.p10Kwh, x.p90Kwh]), [["21 Haz", 24, false, 6240.5, 7710.25], ["22 Haz", 24, false, 6100, 7900], ["23 Haz", 12, true, null, null]]);
  assert.equal(kirpik[2].p50Kwh, 3000, "kısmi toplam aynen (06–11 saatleri)");
  // koşunun kendisi o günün 12 saatini kapsıyorsa (ufuk sonu) ve pencere hepsini gösteriyorsa aralık yazılır: aynı kapsam
  const ufukSonu = gunlukToplamlar(seri().slice(0, 60), TZ, [...kapsam.slice(0, 2), { ...kapsam[2], kapsam: "kismi", saat: 12, neden: "ufuk", aciklama: "tahmin günün 6/14 gündüz saatini kapsıyor" }]);
  assert.deepEqual([ufukSonu[2].saat, ufukSonu[2].p10Kwh, ufukSonu[2].p90Kwh], [12, 6000, 8000]);
});

test("MWh yazımı: 10 MWh ve üstü 1 ondalık (Yarının riski ile aynı), altı 2 ondalık", () => {
  assert.equal(mwhOndalik(269_300), 1); assert.equal(mwhOndalik(10_000), 1); assert.equal(mwhOndalik(9_999.9), 2); assert.equal(mwhOndalik(487), 2); assert.equal(mwhOndalik(0), 2);
});

test("ekranlar: Tahminler ve Paylaşım sunucunun aralığını gösterir; sütun adları ve birim", () => {
  const tp = oku("src/features/sayfalar/tahminPencere.ts"), t = oku("src/features/sayfalar/Tahminler.tsx"), p = oku("src/features/sayfalar/Paylasim.tsx");
  assert.doesNotMatch(tp, /\+= s\.p10_kw|\+= s\.p90_kw/, "saatlik kantil toplamı kalktı");
  assert.match(tp, /p10Kwh: aralikVar \? \(a!\.aralik_p10_kwh as number\) : null,/);
  assert.match(t, /<th>Beklenen \(P50\) MWh<\/th>/); assert.match(t, />Günlük olası aralık \(MWh\)<\/th>/);
  assert.doesNotMatch(t, /P10–P90 kWh|Beklenen \(P50\) kWh/);
  assert.match(t, /sayiTr\(g\.p10Kwh \/ 1000, mwhOndalik\(g\.p50Kwh \?\? g\.p90Kwh\)\)\} – \$\{sayiTr\(g\.p90Kwh \/ 1000, mwhOndalik\(g\.p50Kwh \?\? g\.p90Kwh\)\)\}/);
  assert.match(p, /<th>Beklenen \(P50\) MWh<\/th><th title="[^"]+">Günlük olası aralık \(MWh\)<\/th>/);
  assert.match(p, /g\.aralik_p10_kwh == null \|\| g\.aralik_p90_kwh == null \? "—"/);
  assert.doesNotMatch(p, /g\.p10_kwh|g\.p90_kwh|P10–P90 \(kWh\)/, "paylaşım ekranı saatlik toplamı göstermez");
  assert.match(p, /<tr><th>Gün<\/th><th>Üretim \(kWh\)<\/th><\/tr>/, "gerçekleşen üretim paylaşımı değişmedi");
  // Yarının riski aynı sayıyı 1 ondalık MWh ile yazar (sunucudan `bant_mwh`)
  assert.match(oku("src/features/sayfalar/finans/YarininRiski.tsx"), /günlük enerji aralığı \$\{sayiTr\(e0\.aralik\.p10, 1\)\} – \$\{sayiTr\(e0\.aralik\.p90, 1\)\} MWh/);
});

test("sunucu sözleşmesi ve örnek kip", () => {
  const api = sunucu("apps/api/main.py"), pay = sunucu("src/pvquant/services/paylasim_service.py"), risk = sunucu("src/pvquant/services/finansal_risk_service.py");
  for (const k of [api, pay, risk]) assert.ok(k.includes("gunluk_olasi_araliklar(") || k.includes("aralik=True"), "üç yüzey aynı işlevden");
  assert.ok(api.includes('"aralik_p10_kwh": (ar[g]["p10_kwh"] if g in ar else None), "aralik_p90_kwh": (ar[g]["p90_kwh"] if g in ar else None)'));
  assert.ok(pay.includes('"aralik_p10_kwh": v.get("aralik_p10_kwh"), "aralik_p90_kwh": v.get("aralik_p90_kwh")') && pay.includes('"p10_kwh": v.get("p10_kwh")'), "eski alanlar yerinde");
  assert.match(oku("src/api/types.ts"), /aralik_p10_kwh\?: number \| null; aralik_p90_kwh\?: number \| null \}/);
  const o = ornekTahmin("7d");
  assert.equal(o.gun_kapsami!.length, 7);
  for (const [i, k] of o.gun_kapsami!.entries()) {
    const g = o.gunluk[i];
    assert.equal(k.gun, g.tarih); assert.equal(k.p50_kwh, g.p50_kwh);
    assert.ok(k.aralik_p10_kwh! > g.p10_kwh! && k.aralik_p10_kwh! < g.p50_kwh && k.aralik_p90_kwh! < g.p90_kwh! && k.aralik_p90_kwh! > g.p50_kwh, "örnek aralık saatlik toplamdan dar, P50'yi içerir");
  }
  const satir = gunlukToplamlar(o.saatlik, "Europe/Istanbul", o.gun_kapsami);
  assert.ok(satir.length >= 7 && satir.filter((x) => !x.kismi).every((x) => x.p10Kwh !== null && x.p90Kwh !== null), "örnek kipte tam günlerin aralığı dolu");
});
