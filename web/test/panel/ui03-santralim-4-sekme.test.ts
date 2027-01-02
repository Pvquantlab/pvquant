/** UI03 (24.12.2026) — Santralim 4 sekmeli kokpit.
 *  Sınananlar: (1) dört sekme, adres eşlemesi ve klavye gezinmesi; (2) takvim günü penceresi (Bugün / Yarın); (3) VERİ TUTARLILIĞI: saat × ay
 *  matrisinde hiçbir hücre AC sınırını aşmaz, «tipik gün» satırı hücrelerle tutarlıdır, üç kipte (kW · % · W/m²) birim ve sınırlar doğrudur,
 *  aylık enerji ve saatlik seri fiziksel üst sınıra göre denetlenir; (4) boş ve yükleniyor durumları (GERÇEK bileşenlerin sunucu tarafında çizimi;
 *  tarayıcı ve jsdom yok); (5) sayfa kaynağında dört panelin içeriği ve görünürlük kapıları; (6) stil bekçisi: yalnız jeton, gölge / cam / gradyan yok.
 *  Çatı: depodaki tek test koşucusu (node --test; `npm test`). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const h = await import("../../src/features/santralim/kokpitHesap.ts");
const P = await import("../../src/features/santralim/KokpitParcalari.tsx");

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const ciz = (bilesen: unknown, ozellik: Record<string, unknown>) => renderToStaticMarkup(createElement(bilesen as never, ozellik as never));
const metin = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const f = () => {};

// Edikli GES (15.230 kWp DC, 12.000 kW AC) — denetimi tetikleyen örnek matris: eski örnek veri üreticisinin formülü (yaz öğlesinde AC sınırı aşılır,
// «toplam» satırı hücrelerden bağımsız 1.800.000 kWh/gün tepe değeriyle üretilir). Gerçek uç sözleşmesi: hücre kW, toplam = sütun toplamı (kWh/gün).
const KWP = 15230, AC = 12000, PR = 0.808;
const PROFIL = [0, 0, 0, 0, 0, 0.012, 0.09, 0.26, 0.45, 0.63, 0.76, 0.84, 0.86, 0.84, 0.76, 0.63, 0.45, 0.26, 0.09, 0.012, 0, 0, 0, 0];
const mevsim = (m: number) => 0.55 + 0.45 * (1 + Math.sin((m - 3) / 12 * 2 * Math.PI)) / 2;
const SAAT = Array.from({ length: 24 }, (_, i) => String(i).padStart(2, "0") + ":00");
const HATALI = { saatler: SAAT, hucreler: SAAT.map((_, s) => Array.from({ length: 12 }, (_, m) => (PROFIL[s] === 0 ? null : Math.round(PROFIL[s] * KWP * mevsim(m))))),
  toplam: Array.from({ length: 12 }, (_, m) => Math.round(1800000 * mevsim(m))), birim: "kW", tz: "Europe/Istanbul" };
const TEM = 6;

test("dört sekme: adlar, sıra, varsayılan; adres sorgusu okunur ve yazılır", () => {
  assert.deepEqual(h.SEKMELER.map((s) => s.ad), ["Üretim ve İzleme", "Güneş Profili ve Analiz", "Veri ve Saha Bağlantısı", "Ayarlar ve Alarmlar"]);
  assert.deepEqual(h.SEKMELER.map((s) => s.kod), ["uretim", "profil", "veri", "ayar"]);
  assert.equal(h.VARSAYILAN_SEKME, "uretim");
  assert.equal(h.sekmeOku(""), "uretim"); assert.equal(h.sekmeOku("?sekme=profil"), "profil"); assert.equal(h.sekmeOku("?grafik=panel&sekme=ayar"), "ayar");
  assert.equal(h.sekmeOku("?sekme=yok"), "uretim", "bilinmeyen sekme varsayılana düşer"); assert.equal(h.sekmeOku("?sekme="), "uretim");
  assert.equal(h.sekmeAdresi("/", "", "#santralim/a1", "veri"), "/?sekme=veri#santralim/a1");
  assert.equal(h.sekmeAdresi("/", "?sekme=veri", "#santralim/a1", "uretim"), "/#santralim/a1", "varsayılan sekmede anahtar yazılmaz");
  assert.equal(h.sekmeAdresi("/", "?grafik=panel&sekme=veri", "#santralim/a1", "profil"), "/?grafik=panel&sekme=profil#santralim/a1", "öbür sorgu anahtarları korunur");
  assert.equal(h.sekmeAdresi("/", "?grafik=panel&sekme=veri", "#kgup", null), "/?grafik=panel#kgup", "sayfadan çıkınca anahtar silinir");
});

test("sekme klavyesi: sol/sağ ok sarar, Home/End uçlara gider, başka tuş yutulmaz", () => {
  assert.equal(h.sekmeTus("ArrowRight", 0), 1); assert.equal(h.sekmeTus("ArrowRight", 3), 0, "sondan başa sarar");
  assert.equal(h.sekmeTus("ArrowLeft", 0), 3, "baştan sona sarar"); assert.equal(h.sekmeTus("ArrowLeft", 2), 1);
  assert.equal(h.sekmeTus("Home", 2), 0); assert.equal(h.sekmeTus("End", 1), 3);
  for (const tus of ["Enter", " ", "Tab", "ArrowDown", "a"]) assert.equal(h.sekmeTus(tus, 1), null, tus);
});

test("sekme şeridi: dört role=tab, tek seçili, gezici tabindex, panele bağlı", () => {
  for (const [i, s] of h.SEKMELER.entries()) {
    const html = ciz(P.SekmeCubugu, { sekme: s.kod, onSekme: f, panelId: "snt-panel" });
    assert.match(html, /^<div class="snt-sekmeler" role="tablist" aria-label="Santralim bölümleri">/);
    const dugmeler = [...html.matchAll(/<button[^>]*>/g)].map((m) => m[0]);
    assert.equal(dugmeler.length, 4);
    assert.deepEqual(dugmeler.map((d) => /aria-selected="true"/.test(d)), [0, 1, 2, 3].map((k) => k === i), "yalnız etkin sekme seçili");
    assert.deepEqual(dugmeler.map((d) => /tabindex="0"/.test(d)), [0, 1, 2, 3].map((k) => k === i), "yalnız etkin sekme sekme sırasında");
    for (const d of dugmeler) { assert.match(d, /role="tab"/); assert.match(d, /aria-controls="snt-panel"/); assert.match(d, /type="button"/); }
    assert.match(html, new RegExp(`id="snt-panel-sekme-${s.kod}"`));
  }
});

test("takvim günü penceresi: Bugün ve Yarın santralin saat diliminde 24'er saat; kapsanmayan gün boş", () => {
  const tz = "Europe/Istanbul";
  const bas = Date.UTC(2026, 11, 23, 21, 0, 0);   // 24 Ara 00:00 TSİ
  const seri = Array.from({ length: 60 }, (_, i) => ({ ts: new Date(bas + i * 3600e3).toISOString(), p50_kw: i, p10_kw: null, p90_kw: null, p25_kw: null, p75_kw: null, gercek_kw: i < 10 ? i * 2 : null }));
  const simdi = Date.UTC(2026, 11, 24, 10, 30, 0);   // 24 Ara 13:30 TSİ
  assert.equal(h.gunKodu(simdi, tz, "bugun"), "2026-12-24"); assert.equal(h.gunKodu(simdi, tz, "yarin"), "2026-12-25");
  assert.equal(h.gunKodu(Date.UTC(2026, 11, 24, 21, 30, 0), tz, "bugun"), "2026-12-25", "21:30 UTC, TSİ'de ertesi gündür");
  assert.equal(h.gunKodu(Date.UTC(2026, 11, 31, 10, 0, 0), tz, "yarin"), "2027-01-01", "yıl sınırı");
  const bugun = h.gunPenceresi(seri, tz, simdi, "bugun"), yarin = h.gunPenceresi(seri, tz, simdi, "yarin");
  assert.equal(bugun.length, 24); assert.equal(yarin.length, 24);
  assert.equal(bugun[0].p50_kw, 0); assert.equal(bugun[23].p50_kw, 23); assert.equal(yarin[0].p50_kw, 24, "yarın 00:00 TSİ'den başlar");
  assert.deepEqual(h.gunPenceresi(seri, tz, Date.UTC(2026, 11, 27, 10, 0, 0), "bugun"), [], "seri o günü kapsamıyorsa boş dizi (boş durum çizilir)");
  assert.deepEqual(h.gunPenceresi([], tz, simdi, "bugun"), []);
  assert.deepEqual(h.gunGerceklesenKwh(bugun), { kwh: 90, saat: 10 }, "0 kW de ölçümdür: toplam 0+2+…+18, 10 saat");
  assert.equal(h.gunGerceklesenKwh(yarin), null, "ölçüm yoksa null (0 uydurulmaz)");
});

test("VERİ TUTARLILIĞI — Temmuz tipik gün: hiçbir hücre AC sınırını aşmaz; tipik gün satırı hücrelerin toplamıdır", () => {
  // denetim öncesi tespit (hatalı örnek veri): dokuz hücre 12.000 kW üstünde, Temmuz 12:00 = 13.098 kW; «toplam» satırı 1.800.000 kWh
  const hamAsan = HATALI.hucreler.flat().filter((v) => v !== null && v > AC);
  assert.equal(hamAsan.length, 9); assert.equal(Math.max(...(hamAsan as number[])), 13098); assert.equal(HATALI.hucreler[12][TEM], 13098); assert.equal(HATALI.toplam[TEM], 1800000);
  const d = h.profilDenetle(HATALI, AC);
  assert.equal(d.acKw, AC); assert.equal(d.kirpilan, 9); assert.equal(d.enYuksekHam, 13098); assert.equal(d.tutarli, false);
  for (const satir of d.hucreler) for (const v of satir) assert.ok(v === null || v <= AC, `hücre ${v} > AC sınırı`);
  assert.deepEqual([11, 12, 13].map((s) => d.hucreler[s][TEM]), [AC, AC, AC], "Temmuz 11:00–13:00 sınıra kırpılır");
  assert.deepEqual([11, 12, 13].map((s) => d.ham[s][TEM]), [12793, 13098, 12793], "ham değer saklanır (gizlenmez)");
  assert.equal(d.ham[10][TEM], null, "kırpılmayan hücrede ham kayıt yok"); assert.equal(d.hucreler[10][TEM], 11575, "sınırın altındaki hücre aynen");
  assert.equal(d.hucreler[0][TEM], null, "boş hücre boş kalır");
  // tipik gün satırı: gösterilen hücrelerin sütun toplamı (kWh/gün); fiziksel üst sınır AC × 24 saat
  for (let m = 0; m < 12; m++) {
    const sutun = d.hucreler.reduce((t, s) => t + (s[m] ?? 0), 0);
    assert.equal(d.toplam[m], sutun, `ay ${m + 1}: tipik gün = hücre toplamı`);
    assert.ok((d.toplam[m] as number) <= AC * 24, `ay ${m + 1}: tipik gün ≤ AC × 24`);
  }
  assert.equal(d.toplam[TEM], 103076, "Temmuz tipik gün 103.076 kWh (ham sütun 105.760; sunucu satırı 1.800.000 idi)");
  assert.deepEqual(d.uyumsuzAy, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], "sunucu toplamı 12 ayda da hücrelerle uyuşmuyor");
  assert.deepEqual(d.yenidenHesaplanan, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
});

test("VERİ TUTARLILIĞI — tutarlı matris değişmez; sınır yoksa kırpma yok ama toplam yine denetlenir; boş girdi", () => {
  const hucreler = HATALI.hucreler.map((s) => s.map((v) => (v === null ? null : Math.min(AC, v))));
  const TUTARLI = { ...HATALI, hucreler, toplam: Array.from({ length: 12 }, (_, m) => hucreler.reduce((t, s) => t + (s[m] ?? 0), 0)) };
  const d = h.profilDenetle(TUTARLI, AC);
  assert.equal(d.tutarli, true); assert.equal(d.kirpilan, 0); assert.equal(d.enYuksekHam, null); assert.deepEqual(d.uyumsuzAy, []); assert.deepEqual(d.yenidenHesaplanan, []);
  assert.deepEqual(d.hucreler, TUTARLI.hucreler); assert.deepEqual(d.toplam, TUTARLI.toplam, "sunucu toplamı aynen gösterilir");
  // yuvarlama payı: sunucu yuvarlanmamış ortalamaları toplar; hücre başına 0,5 kWh sapma uyumsuzluk sayılmaz
  const yuvarlak = h.profilDenetle({ ...TUTARLI, toplam: TUTARLI.toplam.map((v) => v + 7) }, AC);
  assert.equal(yuvarlak.tutarli, true); assert.deepEqual(yuvarlak.toplam, TUTARLI.toplam.map((v) => v + 7));
  const sinirsiz = h.profilDenetle(HATALI, null);
  assert.equal(sinirsiz.acKw, null); assert.equal(sinirsiz.kirpilan, 0, "AC sınırı tanımlı değilse hücre kırpılmaz"); assert.equal(sinirsiz.hucreler[12][TEM], 13098);
  assert.equal(sinirsiz.uyumsuzAy.length, 12); assert.equal(sinirsiz.toplam[TEM], 105760, "toplam yine hücrelerden");
  for (const bos of [null, undefined, { saatler: [], hucreler: [], toplam: [], birim: "kW", tz: "UTC" }]) {
    const b = h.profilDenetle(bos as never, AC); assert.deepEqual(b.hucreler, []); assert.deepEqual(b.toplam, []); assert.equal(b.tutarli, true);
  }
  for (const gecersiz of [0, -5, Number.NaN]) assert.equal(h.profilDenetle(HATALI, gecersiz).acKw, null, `geçersiz sınır ${gecersiz}`);
  const tekAyBos = h.profilDenetle({ ...TUTARLI, hucreler: TUTARLI.hucreler.map((s) => s.map((v, m) => (m === 0 ? null : v))), toplam: TUTARLI.toplam.map((v, m) => (m === 0 ? null : v)) }, AC);
  assert.equal(tekAyBos.toplam[0], null, "ölçümsüz ayda toplam null (0 uydurulmaz)"); assert.equal(tekAyBos.tutarli, true);
});

test("VERİ TUTARLILIĞI — üç kip: kW, kapasite faktörü (%) ve eşdeğer ışınım (W/m²) aynı matristen, birimleriyle", () => {
  const g = { acKw: AC, kwp: KWP, pr: PR };
  assert.deepEqual(h.ISI_KIPLERI.map((k) => [k.kod, k.birim, k.gunBirim]), [["guc", "kW", "MWh/gün"], ["kf", "%", "%"], ["isinim", "W/m²", "kWh/m²"]]);
  assert.equal(h.isiDegeri("guc", 11575, g), 11575);
  assert.equal(h.kapasiteFaktoru(6000, AC), 50); assert.equal(h.kapasiteFaktoru(AC, AC), 100);
  assert.equal(h.kapasiteFaktoru(13098, AC), 100, "kapasite faktörü %100'ü aşamaz"); assert.equal(h.kapasiteFaktoru(-5, AC), 0);
  assert.equal(h.kapasiteFaktoru(null, AC), null); assert.equal(h.kapasiteFaktoru(100, null), null); assert.equal(h.kapasiteFaktoru(100, 0), null);
  assert.equal(h.isiDegeri("kf", 6000, { acKw: null, kwp: 12000, pr: PR }), 50, "AC sınırı yoksa payda DC güç");
  // eşdeğer ışınım: 1000 × P / (P₀ × PR); Temmuz öğlesi (kırpılmış 12.000 kW) → 975 W/m²
  assert.ok(Math.abs((h.esdegerIsinim(AC, KWP, PR) as number) - 975.15) < 0.01);
  assert.equal(h.esdegerIsinim(AC, KWP, null), null, "PR yoksa ışınım uydurulmaz"); assert.equal(h.esdegerIsinim(AC, null, PR), null); assert.equal(h.esdegerIsinim(null, KWP, PR), null);
  assert.equal(h.isiDegeri("isinim", AC, { ...g, pr: 0 }), null);
  // tipik gün satırı (Temmuz, 103.076 kWh): 103,076 MWh · günlük kapasite faktörü %35,79 · 8,376 kWh/m²
  assert.ok(Math.abs((h.isiGunDegeri("guc", 103076, g) as number) - 103.076) < 1e-9);
  assert.ok(Math.abs((h.isiGunDegeri("kf", 103076, g) as number) - 35.79) < 0.01);
  assert.ok(Math.abs((h.isiGunDegeri("isinim", 103076, g) as number) - 8.376) < 0.001);
  assert.equal(h.isiGunDegeri("kf", AC * 30, g), 100, "günlük oran da %100'ü aşamaz");
  for (const kip of ["guc", "kf", "isinim"] as const) assert.equal(h.isiGunDegeri(kip, null, g), null);
  assert.equal(h.isiGunDegeri("isinim", 1000, { ...g, pr: null }), null);
});

test("VERİ TUTARLILIĞI — aylık çubuk ölçeği ve fiziksel üst sınır; saatlik seride sınır aşımı sayımı", () => {
  const ay = (mwh: number | null, beklenti: number | null = null) => ({ mwh, beklenti_mwh: beklenti });
  assert.deepEqual(h.aylikOlcek([ay(0.2), ay(4.1, 9.9)]), { birim: "kWh", carpan: 1000, ondalik: 0 }, "10 MWh altı kWh");
  assert.deepEqual(h.aylikOlcek([ay(926), ay(null)]), { birim: "MWh", carpan: 1, ondalik: 1 });
  assert.deepEqual(h.aylikOlcek([ay(926), ay(2742, 2650)]), { birim: "MWh", carpan: 1, ondalik: 0 }, "dört haneli MWh ondalıksız");
  assert.deepEqual(h.aylikOlcek([ay(46800), ay(12000)]), { birim: "GWh", carpan: 0.001, ondalik: 2 }, "10.000 MWh üstü GWh");
  assert.deepEqual(h.aylikOlcek([]), { birim: "kWh", carpan: 1000, ondalik: 0 });
  assert.equal(h.aySaati("2026-07"), 744); assert.equal(h.aySaati("2026-02"), 672); assert.equal(h.aySaati("2028-02"), 696, "artık yıl"); assert.equal(h.aySaati("2026-13"), null); assert.equal(h.aySaati("Tem 26"), null);
  const aylik = [{ ay: "2026-06", mwh: 2599, saglam_saat: 412, kapsam_pct: 57, beklenti_mwh: 2529 }, { ay: "2026-07", mwh: 2742, saglam_saat: 445, kapsam_pct: 56, beklenti_mwh: 2650 },
    { ay: "2026-08", mwh: 9000, saglam_saat: 700, kapsam_pct: 94, beklenti_mwh: null }, { ay: "2026-09", mwh: null, saglam_saat: 0, kapsam_pct: 0, beklenti_mwh: null }];
  assert.deepEqual(h.aylikDenetle(aylik.slice(0, 2), AC), [], "Temmuz 2.742 MWh ≤ 12 MW × 744 sa = 8.928 MWh");
  assert.deepEqual(h.aylikDenetle(aylik, AC), [{ ay: "2026-08", mwh: 9000, ustSinirMwh: 8928 }], "üst sınırı aşan ay işaretlenir (değer değiştirilmez); verisiz ay atlanır");
  assert.deepEqual(h.aylikDenetle(aylik, null), [], "AC sınırı yoksa denetim yapılamaz");
  const seri = [{ p50_kw: 12000, p90_kw: 12000, gercek_kw: 11990 }, { p50_kw: 12001, p90_kw: 12010, gercek_kw: null }, { p50_kw: 12500, p90_kw: 13000, gercek_kw: 12400 }, { p50_kw: 0, p90_kw: null, gercek_kw: 0 }]
    .map((x, i) => ({ ts: new Date(Date.UTC(2026, 6, 15, 9 + i)).toISOString(), p10_kw: null, p25_kw: null, p75_kw: null, ...x }));
  assert.deepEqual(h.seriDenetle(seri, AC), { p50: 1, p90: 1, gercek: 1 }, "‰1 yuvarlama payı içindeki örnek aşım sayılmaz");
  assert.deepEqual(h.seriDenetle(seri, null), { p50: 0, p90: 0, gercek: 0 });
});

test("ısı matrisi (çizim): hücreler AC sınırının içinde, kırpılan dokuz hücre işaretli, birim ve ipucu kiple tutarlı", () => {
  const denetim = h.profilDenetle(HATALI, AC);
  const ortak = { sam: HATALI, denetim, onKip: f, kwp: KWP, pr: PR, saatDilimi: "TSİ" };
  const sayilar = (html: string) => [...html.matchAll(/<td[^>]*>([^<]*)<\/td>/g)].map((m) => m[1]).filter((t) => t !== "–").map((t) => Number(t.replace("≥", "").replace(/\./g, "").replace(",", ".")));
  const govde = (html: string) => html.slice(html.indexOf("<tbody>"), html.indexOf("</tbody>"));
  const guc = ciz(P.IsiMatrisi, { ...ortak, kip: "guc" });
  assert.equal(Math.max(...sayilar(govde(guc))), AC, "en büyük hücre tam AC sınırı (12.000 kW)");
  assert.ok(sayilar(govde(guc)).every((v) => v <= AC)); assert.doesNotMatch(govde(guc), />13\.098</, "ham 13.098 hücrede görünmez");
  assert.equal((guc.match(/class="kirpik"/g) ?? []).length, 9, "kırpılan dokuz hücre kesik sınır çizgisiyle işaretli");
  assert.match(guc, /title="Tem 12:00 · 12\.000 kW · AC sınırında kırpıldı \(ham 13\.098 kW\)"/, "ham değer ipucunda");
  assert.match(guc, /title="Tem 10:00 · 11\.575 kW"/);
  assert.equal((govde(guc).match(/<tr>/g) ?? []).length, 15, "tümü boş gece saatleri (00–04, 20–23) satır kaplamaz");
  assert.match(guc, /<tfoot><tr><th scope="row">Tipik gün<\/th>/);
  assert.match(guc, /title="Tem · 103,1 MWh\/gün · hücrelerden hesaplandı">103,1<\/td>/, "Temmuz tipik gün 103,1 MWh");
  assert.doesNotMatch(guc, /1\.800/, "1.800 MWh'lik tutarsız satır gösterilmez");
  assert.match(metin(guc), /Hücre kW · tipik gün MWh\/gün/);
  assert.match(metin(guc), /9 hücre AC sınırında \(12\.000 kW\) kırpıldı; ham en yüksek 13\.098 kW · tipik gün satırı 12 ayda hücrelerle uyuşmuyordu, hücrelerden hesaplandı/);
  const kf = ciz(P.IsiMatrisi, { ...ortak, kip: "kf" });
  assert.equal(Math.max(...sayilar(govde(kf))), 100); assert.ok(sayilar(govde(kf)).every((v) => v >= 0 && v <= 100), "kapasite faktörü 0–100");
  assert.match(kf, /title="Tem 12:00 · 100,0 % · 12\.000 kW · AC sınırında kırpıldı \(ham 13\.098 kW\)"/);
  assert.match(kf, /title="Tem · 35,8 % · hücrelerden hesaplandı">35,8<\/td>/); assert.match(metin(kf), /Hücre % · tipik gün %/);
  const isinim = ciz(P.IsiMatrisi, { ...ortak, kip: "isinim" });
  assert.match(isinim, /title="Tem 12:00 · 975 W\/m² · 12\.000 kW · AC sınırında kırpıldı \(ham 13\.098 kW\)">≥975<\/td>/, "kırpılan saatte ışınım alt sınırdır (≥)");
  assert.match(isinim, /title="Tem · 8,38 kWh\/m² · hücrelerden hesaplandı">8,38<\/td>/); assert.match(metin(isinim), /Hücre W\/m² · tipik gün kWh\/m²/);
  assert.match(isinim, /data-kip="isinim"/);
  // tutarlı veri: uyarı yerine olumlu denetim satırı
  const hucreler = HATALI.hucreler.map((s) => s.map((v) => (v === null ? null : Math.min(AC, v))));
  const TUTARLI = { ...HATALI, hucreler, toplam: Array.from({ length: 12 }, (_, m) => hucreler.reduce((t, s) => t + (s[m] ?? 0), 0)) };
  const temiz = ciz(P.IsiMatrisi, { ...ortak, sam: TUTARLI, denetim: h.profilDenetle(TUTARLI, AC), kip: "guc" });
  assert.match(metin(temiz), /AC sınırı 12\.000 kW: tüm hücreler sınırın içinde, tipik gün satırı hücrelerle tutarlı/); assert.doesNotMatch(temiz, /class="kirpik"/); assert.doesNotMatch(temiz, /hücrelerden hesaplandı/);
});

test("ısı matrisi (çizim): yükleniyor, boş, AC sınırı tanımsız, PR yokken ışınım kipi kapalı, büyük santralde MW", () => {
  const bosDenetim = h.profilDenetle(null, AC);
  const yukleniyor = ciz(P.IsiMatrisi, { sam: null, denetim: bosDenetim, kip: "guc", onKip: f, kwp: KWP, pr: PR, saatDilimi: "TSİ" });
  assert.match(yukleniyor, /role="status"/); assert.match(metin(yukleniyor), /^Yükleniyor…$/); assert.doesNotMatch(yukleniyor, /<table|\d/, "yüklenirken tablo ve sayı yok");
  const bos = ciz(P.IsiMatrisi, { sam: { saatler: [], hucreler: [], toplam: [], birim: "kW", tz: "UTC" }, denetim: bosDenetim, kip: "guc", onKip: f, kwp: KWP, pr: PR, saatDilimi: "TSİ" });
  assert.equal(metin(bos), "Saat × ay profili için geçerli ölçüm birikmedi."); assert.match(bos, /role="status"/); assert.doesNotMatch(bos, /<table/);
  const sinirsiz = ciz(P.IsiMatrisi, { sam: HATALI, denetim: h.profilDenetle(HATALI, null), kip: "guc", onKip: f, kwp: KWP, pr: PR, saatDilimi: "TSİ" });
  assert.match(metin(sinirsiz), /AC sınırı tanımlı değil; sınır denetimi yapılamadı/); assert.doesNotMatch(sinirsiz, /class="kirpik"/);
  const prsiz = ciz(P.IsiMatrisi, { sam: HATALI, denetim: h.profilDenetle(HATALI, AC), kip: "guc", onKip: f, kwp: KWP, pr: null, saatDilimi: "TSİ" });
  assert.match(prsiz, /<button type="button" aria-pressed="false" disabled="" title="Eşdeğer ışınım için performans oranı gerekir[^"]*">Işınım \(W\/m²\)<\/button>/);
  assert.match(prsiz, /<button type="button" aria-pressed="true">Güç \(kW\)<\/button>/);
  const buyukHucre = HATALI.hucreler.map((s) => s.map((v) => (v === null ? null : v * 17)));
  const BUYUK = { ...HATALI, hucreler: buyukHucre, toplam: Array.from({ length: 12 }, (_, m) => buyukHucre.reduce((t, s) => t + (s[m] ?? 0), 0)) };
  const buyuk = ciz(P.IsiMatrisi, { sam: BUYUK, denetim: h.profilDenetle(BUYUK, 205400), kip: "guc", onKip: f, kwp: 260000, pr: PR, saatDilimi: "TSİ" });
  assert.match(buyuk, /Güç \(MW\)/); assert.match(metin(buyuk), /Hücre MW · tipik gün MWh\/gün/); assert.match(buyuk, /title="Tem 12:00 · 205,4 MW · AC sınırında kırpıldı \(ham 222\.666 kW\)">205,4<\/td>/);
});

test("gösterge şeridi: dört hücre; değer yoksa tire ve birimsiz; yüklenirken sayı yok", () => {
  const hucreler = [{ etiket: "Bugün beklenen", deger: "65,4", birim: "MWh", ton: "tahmin", alt: "gün sonu itibarıyla", bilgi: "Beklenen değer (P50)." }, { etiket: "Yarın beklenen (P50)", deger: "64,2", birim: "MWh" },
    { etiket: "PR · 30 gün", deger: null, birim: "%", alt: "ölçüm birikmedi" }, { etiket: "Son ölçüm", deger: "8.411", birim: "kW", ton: "olcum", alt: "SCADA ölçümü · 13:00 TSİ saati" }];
  const html = ciz(P.KpiSeridi, { hucreler });
  assert.equal((html.match(/class="snt-kpi-h/g) ?? []).length, 4);
  assert.deepEqual([...html.matchAll(/<div class="snt-kpi-et">([^<]*)/g)].map((m) => m[1]), ["Bugün beklenen", "Yarın beklenen (P50)", "PR · 30 gün", "Son ölçüm"]);
  assert.match(html, /<div class="snt-kpi-dg">65,4 <small>MWh<\/small><\/div>/);
  assert.match(html, /<div class="snt-kpi-dg"><span class="snt-eksik">—<\/span><\/div>/, "değer yokken tire; «— %» yazılmaz");
  assert.match(html, /class="snt-kpi-h snt-kpi-tahmin"/); assert.match(html, /class="snt-kpi-h snt-kpi-olcum"/, "seri anahtarı: mavi tahmin, amber ölçüm");
  assert.equal((html.match(/class="bilgi"/g) ?? []).length, 1, "açıklama bilgi simgesinde");
  const bekle = ciz(P.KpiSeridi, { hucreler, yukleniyor: true });
  assert.match(bekle, /aria-busy="true"/); assert.equal((bekle.match(/snt-kpi-iskelet/g) ?? []).length, 4);
  assert.doesNotMatch(metin(bekle), /\d,\d|8\.411|—/, "yüklenirken değer ve tire gösterilmez"); assert.doesNotMatch(bekle, /SCADA ölçümü/);
});

test("kalıcı başlık: ad, DC / AC, konum, durum, son güncelleme; AC tanımsız ve yükleniyor durumları", () => {
  const html = ciz(P.SantralBasligi, { ad: "Edikli GES", dc: "15.230 kWp", ac: "12.000 kW", konum: "38,41°K, 34,61°D", durum: "veri güncel", sonGuncelleme: "24.12.2026 22:00 TSİ" });
  assert.match(html, /<h1>Edikli GES<\/h1>/);
  assert.deepEqual([...html.matchAll(/<dt>([^<]*)<\/dt>/g)].map((m) => m[1]), ["DC", "AC", "Konum", "Durum", "Son güncelleme"]);
  for (const d of ["15.230 kWp", "12.000 kW", "38,41°K, 34,61°D", "veri güncel", "24.12.2026 22:00 TSİ"]) assert.ok(html.includes(d), d);
  const eksik = ciz(P.SantralBasligi, { ad: "Yeni GES", dc: "2,4 kWp", ac: null, konum: null, durum: "ölçüm yüklenmedi", sonGuncelleme: null });
  assert.match(eksik, /<dt>AC<\/dt><dd><span class="snt-eksik" title="Santral ayarlarından girilir">tanımlı değil<\/span><\/dd>/);
  assert.match(eksik, /<dt>Son güncelleme<\/dt><dd[^>]*>—<\/dd>/);
  const bekle = ciz(P.SantralBasligi, { ad: "Edikli GES", dc: null, ac: null, konum: null, durum: null, sonGuncelleme: null, yukleniyor: true });
  assert.equal((bekle.match(/snt-bas-iskelet/g) ?? []).length, 5); assert.doesNotMatch(bekle, /tanımlı değil|—/, "yüklenirken «tanımlı değil» ya da tire yazılmaz");
});

test("veri kaynağı defteri: üç sabit grup, son paket ve gecikme, sağlık rozeti; boş grup gizlenmez; yükleniyor ve hata", () => {
  const etkin = [
    { tur: "scada_dosya", etiket: "SCADA dosyası", tur_etiketi: "dosya kaynağı", tanimli: true, son: "2026-10-23T07:12:00+00:00", son_olcum: "2026-10-22T20:00:00+00:00", ayrinti: "son dosya edikli.csv", tazelik: "dosya", tazelik_etiketi: "dosya yüklemesi", yas_saat: 391, veri_etiketi: "geçmişe dönük dosya" },
    { tur: "epias_seffaflik", etiket: "EPİAŞ Şeffaflık", tur_etiketi: "platform bağlantısı", tanimli: true, son: "2026-10-28T20:05:00+00:00", son_olcum: "2026-10-27T20:00:00+00:00", ayrinti: "santral kimliği 2579", tazelik: "gecikmis", tazelik_etiketi: "gecikmiş", yas_saat: 30 },
    { tur: "iec104", etiket: "IEC 104", tur_etiketi: "protokol", tanimli: true, son: "2026-12-24T19:00:00+00:00", ayrinti: null, tazelik: "guncel", tazelik_etiketi: "güncel", yas_saat: 1, baglanti: { durum: "hata", etiket: "son sınama başarısız", zaman: null } },
  ];
  const d = h.veriDefteri(etkin as never);
  assert.deepEqual(d.map((s) => [s.grup, s.grupAd, s.kaynak, s.saglik, s.saglikEtiketi]), [
    ["scada", "SCADA", "SCADA dosyası", "notr", "dosya yüklemesi"], ["scada", "SCADA", "IEC 104", "uyari", "güncel"],
    ["epias", "EPİAŞ / Uzlaştırma", "EPİAŞ Şeffaflık", "uyari", "gecikmiş"], ["sayac", "Sayaç / İnvertör", null, "notr", "tanımlı değil"]], "bağlantı hatası veri güncel olsa da uyarıdır; boş grup satırı kalır");
  assert.equal(d[0].ayrinti, "geçmişe dönük dosya", "veri cümlesi ayrıntıdan önce"); assert.equal(d[2].ayrinti, "santral kimliği 2579");
  assert.equal(h.veriDefteri([{ ...etkin[2], tur: "inverter_bulut_api", etiket: "FusionSolar bulutu", baglanti: null }] as never).find((s) => s.grup === "sayac")?.saglik, "ok", "güncel ve bağlantısı sağlam kaynak olumlu");
  for (const bos of [null, undefined, []]) assert.deepEqual(h.veriDefteri(bos as never).map((s) => [s.grupAd, s.tanimli, s.saglikEtiketi]), [["SCADA", false, "tanımlı değil"], ["EPİAŞ / Uzlaştırma", false, "tanımlı değil"], ["Sayaç / İnvertör", false, "tanımlı değil"]]);
  assert.equal(h.gecikmeMetni(1), "1 sa"); assert.equal(h.gecikmeMetni(47.4), "47 sa"); assert.equal(h.gecikmeMetni(391), "16 gün"); assert.equal(h.gecikmeMetni(null), "—"); assert.equal(h.gecikmeMetni(undefined), "—");
  const html = ciz(P.VeriDefteri, { satirlar: d, tz: "Europe/Istanbul" });
  assert.deepEqual([...html.matchAll(/<th>([^<]*)<\/th>/g)].map((m) => m[1]), ["Kaynak", "Bağlantı", "Son paket", "Son ölçüm", "Gecikme", "Sağlık"]);
  assert.equal((html.match(/<tr/g) ?? []).length, 5, "başlık + dört satır");
  assert.match(html, /23\.10\.2026 10:12 TSİ/, "son paket TSİ etiketiyle"); assert.match(html, /22\.10\.2026 23:00 TSİ/); assert.match(html, /<td>16 gün<\/td>/);
  assert.match(html, /<span class="rozet rozet-kucuk rozet-uyari" title="santral kimliği 2579">gecikmiş<\/span>/);
  assert.match(html, /<tr class="snt-defter-bos"><th scope="row">Sayaç \/ İnvertör<\/th><td>—<\/td><td>—<\/td><td>—<\/td><td>—<\/td><td><span class="rozet rozet-kucuk rozet-notr">tanımlı değil<\/span><\/td><\/tr>/);
  const bekle = ciz(P.VeriDefteri, { satirlar: h.veriDefteri(null), tz: "Europe/Istanbul", yukleniyor: true });
  assert.match(bekle, /role="status"/); assert.doesNotMatch(bekle, /<table|tanımlı değil/, "yüklenirken «tanımlı değil» yazılmaz");
  assert.match(metin(ciz(P.VeriDefteri, { satirlar: h.veriDefteri(null), tz: "Europe/Istanbul", hata: true })), /Veri kaynağı bilgisi şu anda alınamadı/);
});

test("sayfa: dört panel yalnız etkin sekmede bağlanır; her panelin içeriği ve görünürlük kapısı yerinde", () => {
  const s = oku("../../src/features/santralim/Santralim.tsx");
  assert.match(s, /<SekmeCubugu sekme=\{sekme\} onSekme=\{setSekme\} panelId=\{PANEL_ID\} \/>/);
  assert.match(s, /<div id=\{PANEL_ID\} role="tabpanel" aria-labelledby=\{`\$\{PANEL_ID\}-sekme-\$\{sekme\}`\} className="santralim-akis snt-panel" data-sekme=\{sekme\}>/);
  const kodlar = ["uretim", "profil", "veri", "ayar"];
  const bas = kodlar.map((k) => { const i = s.indexOf(`{sekme === "${k}" && <>`); assert.ok(i > 0, k); assert.equal(s.split(`{sekme === "${k}" && <>`).length - 1, 1, `${k}: tek panel`); return i; });
  assert.deepEqual([...bas].sort((a, b) => a - b), bas, "paneller sekme sırasında");
  const panel = (i: number) => s.slice(bas[i], i < 3 ? bas[i + 1] : s.indexOf("function SantralimIskeleti"));
  const [uretim, profil, veri, ayar] = [0, 1, 2, 3].map(panel);
  // 1) Üretim ve İzleme
  for (const p of ["<KpiSeridi hucreler={kpiler} />", '<Kart baslik="Saatlik üretim"', '<Parcali etiket="Gün" deger={gunSecim} onDeger={setGunSecim} secenekler={[{ kod: "bugun", ad: "Bugün" }, { kod: "yarin", ad: "Yarın" }]} />',
    "<TahminGrafigiSecici", "forecast={grafikTahmin}", "actual={grafikGercek}", "plant={grafikSantral}", "gunes={seri.gunes}", 'className="snt-durum"', "<b>{olcumAdiBas(s.olcum_kaynagi)}</b>", "<b>EPİAŞ</b>",   // YH-003: seri adı fiilî kaynaktan (eskiden sabit «SCADA»)
    "href={`#kgup/${plantId}`}>Üretim programı (KGÜP) →</a>", '<Kart baslik="7 günlük görünüm"', '<Kart baslik="Hava"']) assert.ok(uretim.includes(p), `üretim: ${p}`);
  assert.match(s, /\{ etiket: "Bugün beklenen",[\s\S]{0,700}\{ etiket: "Yarın beklenen \(P50\)",[\s\S]{0,500}\{ etiket: "PR · 30 gün",[\s\S]{0,1100}\{ etiket: olcumMu \? "Son ölçüm" : "Bu saat beklenen",/, "dört gösterge bu sırada");
  assert.match(s, /acCapacityKw: seri\.ac_tavani_kw \?\? o\.ac_tavani_kw/, "grafiğin AC sınırı çizgisi santralin sınırından");
  // 2) Güneş Profili ve Analiz
  for (const p of ['<section className="bolum" ref={altRef}>', "<IsiMatrisi sam={sam} denetim={profil} kip={isiKipEtkin} onKip={setIsiKipi} kwp={o.kapasite_kwp} pr={prDeger}", '<Kart baslik="Aylık üretim"', "<Cubuklar etiketler={son12.map((a) => a.ay)}",
    "vurguIdx={son12.length - 1}", "birim={olcek.birim} ondalik={olcek.ondalik}", "const son12 = o.aylik.slice(-12); const olcek = aylikOlcek(son12);", "const asan = aylikDenetle(son12, acKw);", '<Kart baslik="Güneş yolu"', '<Kart baslik="Kirlenme ve ölçüm tutarlılığı"'])
    assert.ok(profil.includes(p), `profil: ${p}`);
  assert.match(oku("../../src/features/santralim/Cubuklar.tsx"), /i === vurguIdx \? seriRengi\(oku, "vurgu"\)/, "son ay çubuğu --cubuk-vurgu jetonundan");
  assert.match(oku("../../src/grafik/rapor.ts"), /vurgu: "--cubuk-vurgu"/, "ortak kurucuda vurgu rolü --cubuk-vurgu jetonuna bağlı");   // 26.12.2026: renk ortak rapor kurucusundan okunur
  assert.match(s, /const acKw = seri\?\.ac_tavani_kw \?\? o\?\.ac_tavani_kw \?\? null;\n  const profil = useMemo\(\(\) => profilDenetle\(sam, acKw\), \[sam, acKw\]\);/, "matris AC sınırıyla denetlenir (tek kaynak)");
  // 3) Veri ve Saha Bağlantısı — Faz 1 (25.12.2026): panel tek bileşen çağırır; özet şeridini ve numaralı kartları VeriSaha.tsx çizer (tek sütun, rapor dili).
  //    Veri kaynakları defteri ayrı kart değil, birinci kartın ilk tablosudur; içerik ve bağlantılar aynen durur.
  const veriSaha = oku("../../src/features/santralim/VeriSaha.tsx");
  for (const p of ['<section className="bolum" ref={santralRef}>', "<VeriSahaSekmesi plantId={plantId} yazabilir={yazabilir}", "<VeriDefteri satirlar={defter} tz={o.tz}", "vySina, vyBulutSina", 'tarihliBilgiyeGit={() => { setSekme("ayar");'])
    assert.ok(veri.includes(p), `veri: ${p}`);
  for (const p of ['ad="Veri kaynakları defteri"', "href={`#veri/${plantId}`}>Veri yükleme</a>", "href={`#sayac/${plantId}`}>Sayaç</a>", "href={`#mutabakat/${plantId}`}>Uzlaştırma</a>", 'onClick={dg.sina.eylem === "bulut" ? vyBulutSina : vySina}',
    'baslik="Veri kaynakları ve bağlantı durumu"', 'baslik="Kaynak kıyası ve cihaz durumu"', 'baslik="Santral bilgileri ve onay durumu"', 'baslik="Sensörler ve kalibrasyon"', 'const baslik = "Sahaya bağlantı ön şartları ve saha veri toplayıcısı";'])
    assert.ok(veriSaha.includes(p), `veri sekmesi: ${p}`);
  assert.ok(oku("../../src/features/santralim/veriSahaHesap.ts").includes('etiket: "Bağlantıyı sına"'), "sınama düğmesinin etiketi");
  // 4) Ayarlar ve Alarmlar
  for (const p of ['<Kart baslik="Santral bilgileri ve veri durumu" className="snt-teknik">', "<dt>DC gücü</dt>", "<dt>AC sınırı</dt>", "<dt>Eğim / azimut</dt>", '<div className="etiket-ust">Model ve kalibrasyon</div>', "{md.kalibrasyon.metin}",
    '<Kart baslik="Alarmlar ve bildirimler"', 'className="snt-alarm"', "Alarm kuralları ve bildirimler", 'ozet="Eşikleri düzenle"', "Bildirim alıcıları", "<div ref={ayarRef}>", '<Kart baslik="Santral ayarları"', '<section className="bolum" ref={altRef}>', '<Kart baslik="Hava verisi kaynakları"'])
    assert.ok(ayar.includes(p), `ayar: ${p}`);
  assert.match(ayar, /ozet="Eşikleri düzenle" not="[^"]*" acik>/, "alarm eşikleri açık başlar");
  // kartlar tek yerde: bir kart iki sekmede yinelenmez
  for (const kart of ["Hava", "7 günlük görünüm", "Güneş yolu", "Kirlenme ve ölçüm tutarlılığı", "Santral ayarları", "Hava verisi kaynakları", "Alarmlar ve bildirimler", "Santral bilgileri ve veri durumu"])
    assert.equal(s.split(`<Kart baslik="${kart}"`).length - 1, 1, `${kart}: tek kart`);
  for (const kart of ["Veri kaynakları ve bağlantı durumu", "Kaynak kıyası ve cihaz durumu", "Santral bilgileri ve onay durumu", "Sensörler ve kalibrasyon"]) {   // Faz 1 (25.12.2026): veri sekmesinin kartları VeriSaha.tsx'te
    assert.equal(veriSaha.split(`baslik="${kart}"`).length - 1, 1, `${kart}: tek kart`); assert.ok(!s.includes(`baslik="${kart}"`), `${kart}: başka sekmede yinelenmez`);
  }
});

test("sayfa: sekme adresle eşlenir; boş ve yükleniyor durumları; iskelet sayı göstermez", () => {
  const s = oku("../../src/features/santralim/Santralim.tsx");
  assert.match(s, /const \[sekme, setSekme\] = useState<SantralSekme>\(\(\) => \(new URLSearchParams\(window\.location\.search\)\.has\("bulut_oauth"\) \? "veri" : sekmeOku\(window\.location\.search\)\)\);/, "sağlayıcı dönüşü veri sekmesinde açılır");
  assert.match(s, /const hedef = sekmeAdresi\(l\.pathname, l\.search, l\.hash, sekme\); if \(hedef !== l\.pathname \+ l\.search \+ l\.hash\) history\.replaceState\(history\.state, "", hedef\);/);
  assert.match(s, /history\.replaceState\(history\.state, "", sekmeAdresi\(l\.pathname, l\.search, l\.hash, null\)\); \}, \[\]\);/, "sayfadan çıkınca sorgu anahtarı kalmaz");
  assert.match(s, /\) : !seri && !seriYok \? <YerTutucu yukseklik=\{340\} \/>\n\s*: <p className="snt-bos" role="status">\{gunSecim === "bugun" \? "Bugünü" : "Yarını"\} kapsayan tahmin yok;/, "grafik: yükleniyor ≠ boş");
  assert.match(s, /\{seri && dilim && dilim\.saatlik\.length > 0 && grafikSantral \? \(/, "seçilen günü kapsayan seri yoksa grafik çizilmez");
  assert.match(s, /gunPenceresi\(seri\.saatlik, tzSantral, t0, gunSecim\)/, "grafik seçilen takvim gününü çizer");
  assert.match(s, /nowValue=\{gunSecim === "bugun" \? nowVal : null\}/, "yarın görünümünde «şimdi» değeri yok");
  assert.match(s, /\{samYok && !sam\n\s*\? <p className="snt-bos" role="status">Saat × ay profili şu anda alınamadı\.<\/p>/);
  assert.match(s, /son12\.length === 0 \? <p className="snt-bos" role="status">Aylık üretim için geçerli ölçüm birikmedi\.<\/p>/);
  assert.match(s, /<VeriDefteri satirlar=\{defter\} tz=\{o\.tz\} yukleniyor=\{!vy && vyDurum === "bekliyor"\} hata=\{!vy && vyDurum === "hata"\} \/>/);
  assert.match(s, /const isiKipEtkin: IsiKipi = isiKipi === "isinim" && prDeger === null \? "guc" : isiKipi;/, "PR düşerse ışınım kipi boş matris göstermez");
  assert.match(s, /epias === undefined \? <span className="snt-eksik">okunuyor…<\/span>/); assert.match(s, /: epias === null \? <span className="rozet rozet-kucuk rozet-notr">bilgi alınamadı<\/span>/);
  assert.match(s, /role="status">Santral özeti alınamadı; sayfayı yenileyin\.<\/div> : <SantralimIskeleti ad=\{ad\} \/>;/);
  const iskelet = s.slice(s.indexOf("function SantralimIskeleti"));
  assert.match(iskelet, /<SantralBasligi ad=\{ad && ad !== "—" \? ad : "Santralim"\}[^\n]* yukleniyor \/>/); assert.match(iskelet, /<KpiSeridi yukleniyor hucreler=/);
  assert.match(iskelet, /SEKMELER\.map\(\(t, i\) => <span key=\{t\.kod\}/, "iskelette sekme adları etkisiz (düğme değil)"); assert.doesNotMatch(iskelet, /<button|\d{2},\d/);
  // yeniden yazılan parçalarda uzun paragraf yok: açıklama bilgi simgesinde ya da tek satırlık dip notta
  for (const eski of ["Her hücre o ay ve saatteki çok yıllı ortalama gücü (kW) gösterir; \"Tipik gün\"", "Beklenti, her gün için gün başlamadan önce verilmiş son tahminin\n", "Model en güncel verinizle en iyi sonucu verir.", 'className="ozet-bas"'])
    assert.ok(!s.includes(eski), `kalktı: ${eski.slice(0, 40)}`);
  // Faz 1 (25.12.2026): sekiz kartın beşi veri sekmesinde (VeriSaha.tsx; açıklama kutusu Bilgi), üçü bu dosyada
  assert.equal((s.match(/ bilgi=(?:"|\{`)/g) ?? []).length, 3, "üç kartın uzun açıklaması başlığın yanındaki bilgi simgesinde");
  assert.equal((oku("../../src/features/santralim/VeriSaha.tsx").match(/ bilgi=\{<Bilgi /g) ?? []).length, 5, "veri sekmesinin beş kartının açıklaması başlıktaki bilgi simgesinde");
  assert.match(oku("../../src/features/sayfalar/parcalar.tsx"), /\{bas\}\{bilgi && <Bilgi metin=\{bilgi\} \/>\}<\/h3>/);
});

test("stil bekçisi: yalnız index.css jetonları; sabit renk, gölge, cam ve gradyan yok; kullanılan her jeton tanımlı", () => {
  const css = oku("../../src/features/santralim/santralim.css").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(css, /#[0-9a-fA-F]{3,8}\b/, "onaltılık renk yok");
  assert.doesNotMatch(css, /\b(rgb|rgba|hsl|hsla|oklch|oklab|lab|lch)\(/, "renk işlevi yok (color-mix yalnız jetonları karıştırır)");
  assert.doesNotMatch(css, /box-shadow|text-shadow|drop-shadow/, "gölge yok");
  assert.doesNotMatch(css, /backdrop-filter|filter\s*:/, "cam / bulanıklık yok");
  assert.doesNotMatch(css, /gradient\(/, "gradyan yok");
  assert.doesNotMatch(css, /(?:color|background|border[a-z-]*|outline|fill|stroke)\s*:[^;]*\b(white|black|red|green|blue|gray|grey|orange|yellow)\b/, "adlandırılmış renk yok");
  for (const m of css.matchAll(/color-mix\(([^;]*)\)/g)) assert.match(m[1], /^in srgb, var\(--[a-z0-9-]+\) calc\(var\(--t(, 0)?\) \* var\(--isi-doygunluk\)\), var\(--kart\)$/, `color-mix yalnız jeton karıştırır: ${m[0]}`);
  const taban = oku("../../src/index.css");
  const yerel = new Set(["--t", "--isi-murekkep", "--isi-doygunluk"]);
  const kullanilan = new Set([...css.matchAll(/var\((--[a-z0-9-]+)/g)].map((m) => m[1]));
  assert.ok(kullanilan.size >= 20);
  for (const j of kullanilan) if (!yerel.has(j)) assert.match(taban, new RegExp(`\\n\\s*(?:[^\\n]*;\\s*)?${j}:\\s`), `${j} index.css'te tanımlı`);
  for (const j of ["--yuzey2", "--kenar-kontrol", "--vurgu", "--cubuk-vurgu", "--chart-actual", "--chart-p50-future", "--chart-limit"]) assert.match(taban, new RegExp(`${j}:`), j);
  assert.match(css, /\.snt \.dugme \{ background: var\(--yuzey2\); border: 1px solid var\(--kenar-kontrol\); color: var\(--metin\);/, "mat düğme: yüzey 2 + kontrol sınırı");
  assert.match(css, /input\[type="checkbox"\]:checked \{ background: var\(--vurgu\); border-color: var\(--vurgu\); \}/, "anahtar açıkken yalnız --vurgu");
  assert.match(css, /\.snt-isi td\.kirpik \{ outline: 1px dashed var\(--chart-limit\);/, "kırpılan hücre AC sınırı çizgisinin diliyle");
  // sunum bileşenleri: satır içi renk yok (yalnız --t oranı aktarılır)
  const tsx = oku("../../src/features/santralim/KokpitParcalari.tsx");
  assert.doesNotMatch(tsx, /#[0-9a-fA-F]{6}\b|rgba?\(/); assert.deepEqual([...new Set([...tsx.matchAll(/style=\{\{ ([^:]+):/g)].map((m) => m[1]))], ['"--t"'], "satır içi stil yalnız ısı oranı");
  assert.doesNotMatch(tsx, /\.css"/, "sunum bileşenleri stil içe aktarmaz (Node'da çizilebilir)");
  assert.match(oku("../../src/features/santralim/Santralim.tsx"), /import "\.\/santralim\.css";/);
});

test("örnek veri üreticisi: saat × ay hücresi AC sınırını aşmaz, toplam hücrelerin toplamıdır; günlük hedef tek kaynaktan", () => {
  const api = oku("../../../.claude/skills/pvquant-tasarim/betikler/sahte-api-panel.mjs");
  assert.match(api, /PROFIL\[s\] === 0 \? null : Math\.min\(ac, Math\.round\(PROFIL\[s\] \* kwp \* mevsim\(m\)\)\)/, "hücre min(AC, …)");
  assert.match(api, /const toplam = Array\.from\(\{ length: 12 \}, \(_, m\) => hucreler\.reduce\(\(t, satir\) => t \+ \(satir\[m\] \?\? 0\), 0\)\);/, "toplam = sütun toplamı");
  assert.doesNotMatch(api, /Math\.round\(1800000 \*/, "hücrelerden bağımsız 1.800.000 kWh'lik toplam kalktı");
  assert.match(api, /"saat-ay-matrisi": saatAyMatrisi\(KWP, AC\),/);
  assert.match(api, /bugun_kwh: BUGUN_KWH, yarin_kwh: YARIN_KWH,/); assert.match(api, /mwh: GUN_MWH\[i\] \}\)\),/, "7 gün tablosu özetle aynı hedeften");
  assert.match(api, /const p50 = Math\.min\(AC, yuv\(hedefKwh \* ham\(i\) \/ gunToplami\(g\)\)\);/, "saatlik seri gün hedefine ölçeklenir ve AC sınırında kalır");   // 26.12.2026: seri santralin ölçeğinde; yuvarlama küçük santralde seriyi sıfırlamaz
  assert.match(api, /const hedefKwh = !olcekli \? tabanKwh : g === 0 \? st\.bugun_kwh : g === 1 \? st\.yarin_kwh : tabanKwh \* k;/, "öbür santrallerde gün hedefi özetteki bugün / yarın değeridir (tek kaynak)");
  assert.match(api, /const BUGUNE_CIPALA = process\.env\.SAHTE_BUGUN === "1";/, "bugüne çıpalama isteğe bağlı; varsayılan sabit tarih");
  // aynı formül burada koşturulur: Edikli için sınır ve toplam
  const hucreler = SAAT.map((_, s) => Array.from({ length: 12 }, (_, m) => (PROFIL[s] === 0 ? null : Math.min(AC, Math.round(PROFIL[s] * KWP * mevsim(m))))));
  assert.equal(Math.max(...(hucreler.flat().filter((v) => v !== null) as number[])), AC);
  assert.equal(hucreler.reduce((t, s) => t + (s[TEM] ?? 0), 0), 103076);
  assert.equal(h.profilDenetle({ saatler: SAAT, hucreler, toplam: Array.from({ length: 12 }, (_, m) => hucreler.reduce((t, s) => t + (s[m] ?? 0), 0)), birim: "kW", tz: "Europe/Istanbul" }, AC).tutarli, true);
});
