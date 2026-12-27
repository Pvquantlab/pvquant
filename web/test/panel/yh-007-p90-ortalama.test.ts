// YH-007 (27.12.2026; kapsamlı ürün denetimi G4-B01, E09) — Aylık beklenti: «Güvenli (P90), N yıl ortalaması» kartı ile yıl yıl tablonun
// «Ömür ortalaması» satırı AYNI sayı. Kart tablonun satırını okur; bozunma oranı ve kaynağı kartta yazar; bozunmasız değer «bozunma hariç»
// etiketiyle aynı satırdadır. P-değeri yanıtı yoksa kart bankable kaydına düşer ve bunu söyler; yanıt beklenirken sayı gösterilmez.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { ORTALAMA_BILGI, bozunmaKaynagiKisa, gelirCumlesi, ortalamaAlt, p90Gelir, p90Ortalama, p90TekYil, pdHazir } = await import("../../src/lib/pdegerKart.ts");

const oku = (yol: string) => readFileSync(fileURLToPath(new URL(yol, import.meta.url)), "utf8");
const tr = (v: number, o = 0) => v.toLocaleString("tr-TR", { minimumFractionDigits: o, maximumFractionDigits: o });
const BICIM = { mwh: (kwh: number) => tr(kwh / 1000), yuzde: (v: number) => "%" + tr(v, 2), tl: (v: number) => tr(v), milyonTl: (v: number) => tr(v / 1e6, 2) };
const kantil = (p50: number, s: number) => ({ p50: Math.round(p50), p75: Math.round(p50 * (1 - 0.6745 * s)), p90: Math.round(p50 * (1 - 1.2816 * s)), p95: Math.round(p50 * (1 - 1.6449 * s)), p99: Math.round(p50 * (1 - 2.3263 * s)) });

// denetimdeki örnek: P50 546.280 MWh, σ₁ 0,0651, yıllar arası 0,0331, bozunma %0,5/yıl, 10 yıl
const P50 = 546_280_000, S1 = 0.0651, YA = 0.0331, N = 10, SN = Math.sqrt(S1 ** 2 - YA ** 2 + YA ** 2 / N);
const satirlar = Array.from({ length: N }, (_, i) => ({ n: i + 1, takvim_yili: 2024 + i, bicim: "yıl n", ...kantil(P50 * 0.995 ** i, S1) }));
const ORT = satirlar.reduce((a, r) => a + r.p50, 0) / N;
const BK = { durum: "ok", p50_kwh: P50, sigma_toplam: S1, N_yil: N, bilesenler: { yillar_arasi: YA }, bir_yil: kantil(P50, S1), n_yil: kantil(P50, SN),
             gelir: { tip: "sabit", fiyat_tl_mwh: 2800, p50_tl: P50 / 1000 * 2800, p90_1yil_tl: kantil(P50, S1).p90 / 1000 * 2800, p90_nyil_tl: kantil(P50, SN).p90 / 1000 * 2800 } };
const PD = { durum: "ok" as const, n_yil: N, bozunma_yuzde_yil: 0.5, bozunma_kaynak: "varsayılan (sektör tipik %0,5/yıl; ölçülen bozunma yok)", satirlar,
             omur_ortalamasi: { bicim: "ömür ortalaması", n_yil: N, ...kantil(ORT, SN) },
             tek_yil: { bicim: "tek yıl (bozunma hariç)", ...kantil(P50, S1) }, omur_ortalamasi_bozunmasiz: { bicim: "ömür ortalaması (bozunma hariç)", n_yil: N, ...kantil(P50, SN) },
             gelir: { tip: "sabit", fiyat_tl_mwh: 2800, n_yil: N, p50_tl: P50 / 1000 * 2800, p90_1yil_tl: kantil(P50, S1).p90 / 1000 * 2800, p90_omur_ortalamasi_tl: kantil(ORT, SN).p90 / 1000 * 2800 } };

test("YH-007: kart tablonun «Ömür ortalaması» satırını okur — aynı sayı, bozunma dâhil", () => {
  const o = p90Ortalama(BK, PD)!;
  assert.equal(o.p90, PD.omur_ortalamasi.p90, "kart = tablo satırı");
  assert.equal(BICIM.mwh(o.p90!), BICIM.mwh(PD.omur_ortalamasi.p90), "ekranda aynı yazı");
  assert.notEqual(BICIM.mwh(o.p90!), BICIM.mwh(BK.n_yil.p90), "eski kart (bankable, bozunma hariç) başka sayıydı");
  assert.ok(o.p90! < BK.n_yil.p90 && Math.abs(o.p90! / BK.n_yil.p90 - 0.9777) < 5e-4, "fark bozunmadan: on yılda ortalama ≈ %2,2");
  assert.deepEqual({ n: o.nYil, b: o.bozunma, y: o.bozunmaYuzdeYil, k: o.bozunmaKaynak, h: o.haricP90 }, { n: 10, b: "dahil", y: 0.5, k: "varsayılan", h: BK.n_yil.p90 });
  assert.equal(ortalamaAlt(o, BICIM), `bozunma %0,50/yıl dâhil; varsayılan; bozunma hariç ${BICIM.mwh(BK.n_yil.p90)} MWh`);
  // ölçülmüş bozunma kaynağıyla yazılır
  const olc = p90Ortalama(BK, { ...PD, bozunma_yuzde_yil: 0.62, bozunma_kaynak: "ölçüm (yıldan yıla verim kaybı, ±0,50)" })!;
  assert.match(ortalamaAlt(olc, BICIM), /^bozunma %0,62\/yıl dâhil; ölçüm; bozunma hariç /);
  assert.equal(bozunmaKaynagiKisa("Ölçüm (…)"), "ölçüm"); assert.equal(bozunmaKaynagiKisa(undefined), null);
  assert.match(ORTALAMA_BILGI, /«Ömür ortalaması» satırıdır/);
});

test("YH-007: tek yıl kartı tablonun 1. yıl satırıyla aynı sayı", () => {
  const t = p90TekYil(BK, PD);
  assert.equal(t.p90, satirlar[0].p90); assert.equal(t.p99, satirlar[0].p99);
  // yanıt yoksa ya da eski sunucu `tek_yil` göndermiyorsa bankable kaydı
  const { tek_yil: _t, ...eskiPd } = PD;
  assert.deepEqual(p90TekYil(BK, eskiPd), { p90: BK.bir_yil.p90, p99: BK.bir_yil.p99 });
  assert.deepEqual(p90TekYil(BK, null), { p90: BK.bir_yil.p90, p99: BK.bir_yil.p99 });
  assert.deepEqual(p90TekYil({ durum: "ok" }, null), { p90: null, p99: null });
});

test("YH-007: P-değeri yanıtı yoksa kart bankable kaydına düşer ve «bozunma hariç» der; beklenirken sayı yok", () => {
  assert.equal(p90Ortalama(BK, undefined), null, "yanıt bekleniyor: iskelet");
  for (const pd of [null, { durum: "bankable_yok" as const }, { durum: "ok" as const }]) {
    const o = p90Ortalama(BK, pd)!;
    assert.deepEqual(o, { nYil: 10, p90: BK.n_yil.p90, bozunma: "haric", bozunmaYuzdeYil: null, bozunmaKaynak: null, haricP90: null });
    assert.equal(ortalamaAlt(o, BICIM), "bozunma hariç");
    assert.equal(pdHazir(pd), false);
  }
  // ömür 10 yıldan uzunsa tablo «Ömür ortalaması (14 yıl)» der; kart aynı N'yi yazar, bankable'ın 10 yıllık değeri «hariç» diye sunulmaz
  const { omur_ortalamasi_bozunmasiz: _h, ...pd14 } = { ...PD, omur_ortalamasi: { ...PD.omur_ortalamasi, n_yil: 14 } };
  const o14 = p90Ortalama(BK, pd14)!;
  assert.equal(o14.nYil, 14); assert.equal(o14.haricP90, null); assert.equal(ortalamaAlt(o14, BICIM), "bozunma %0,50/yıl dâhil; varsayılan");
  // eski sunucu (bozunmasız alan yok), N aynı: bankable kaydı aynı N için bozunmasız değerdir
  const { omur_ortalamasi_bozunmasiz: _h2, ...pdEski } = PD;
  assert.equal(p90Ortalama(BK, pdEski)!.haricP90, BK.n_yil.p90);
});

test("YH-007: gelir cümlesi kartlarla aynı P-değerlerinden; sabit «10 yıl» yazısı yok", () => {
  const g = p90Gelir(BK, PD)!;
  assert.equal(g.bozunma, "dahil"); assert.equal(g.p90OrtalamaTl, PD.omur_ortalamasi.p90 / 1000 * 2800); assert.equal(g.p90TekYilTl, satirlar[0].p90 / 1000 * 2800);
  const c = gelirCumlesi(g, BICIM);
  assert.match(c, /^Gelir \(tarife: sabit, 2\.800 TL\/MWh\): P50 [\d.,]+ milyon TL\/yıl, P90 tek yıl [\d.,]+ milyon TL, P90 10 yıl ortalaması [\d.,]+ milyon TL \(bozunma dâhil\)\.$/);
  assert.ok(c.includes(BICIM.milyonTl(PD.omur_ortalamasi.p90 / 1000 * 2800)));
  const y = p90Gelir(BK, null)!;
  assert.equal(y.bozunma, "haric"); assert.equal(y.p90OrtalamaTl, BK.gelir.p90_nyil_tl); assert.match(gelirCumlesi(y, BICIM), /P90 10 yıl ortalaması [\d.,]+ milyon TL \(bozunma hariç\)\.$/);
  assert.equal(p90Gelir(BK, undefined), null, "yanıt beklenirken gelir cümlesi yazılmaz (sayı sonra değişmesin)");
  assert.equal(p90Gelir({ durum: "ok" }, PD && { ...PD, gelir: undefined }), null);
});

test("YH-007: ekran ve sunucu tek kaynağa bağlı (kaynak sabitleri)", () => {
  const ekran = oku("../../src/features/sayfalar/Aylik.tsx");
  assert.match(ekran, /p90Ortalama\(bk, pd\)/); assert.match(ekran, /p90TekYil\(bk, pd\)/); assert.match(ekran, /gelirCumlesi\(gelir, BICIM\)/);
  assert.match(ekran, /etiket=\{`Güvenli \(P90\), \$\{sayiTr\(ortalama\.nYil\)\} yıl ortalaması`\}/);
  assert.doesNotMatch(ekran, /bk\.n_yil\?\.p90|bk\.gelir\.p90_nyil_tl|P90 10 yıl/, "ekran bankable'ın bozunmasız ortalamasını kendi başına yazmaz");
  assert.match(ekran, /pd\.omur_ortalamasi\.p90/, "tablonun ömür ortalaması satırı yerinde");
  assert.match(ekran, /api\.pDegerleri\(plantId\)\.then\(setPd/, "yeniden hesaplamadan sonra kartların kaynağı tazelenir");
  const pdeger = oku("../../../src/pvquant/services/pdeger_service.py"), bankable = oku("../../../src/pvquant/services/bankable_service.py");
  for (const ad of ["def p_degerleri(", "def sigma_n(", '"tek_yil"', '"omur_ortalamasi_bozunmasiz"', '"p90_omur_ortalamasi_tl"', "Finans raporu için bağımsız doğrulama gerekir."]) assert.ok(pdeger.includes(ad), ad);
  assert.match(bankable, /"bir_yil": _pd\.p_degerleri\(/); assert.match(bankable, /"n_yil": _pd\.p_degerleri\(.*_pd\.sigma_n\(/);
  assert.ok(oku("./dil.test.ts").includes('"lib/pdegerKart.ts"'), "yeni metin dosyası dil bekçisinin listesinde");
});
