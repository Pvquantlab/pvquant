// F1 (02.12.2026): Finansal Etki Merkezi saf yardımcıları — mercek seçimi (eski kayıt geriye uyumu), şelale kümülatif adımları ve işaretleri,
// portföy santral-saat kapsaması, model sekmesi metninde rakam yok (kanıtsız iddia yasağı).
import { test } from "node:test";
import assert from "node:assert/strict";
import { KAPI_AD, kesimKalan, saatlikOlcek, senaryoFarkMetni } from "../../src/lib/finansRisk.ts";
import { AB_KANIT, GOLGE_DURUMU, MODEL_SEKMESI, basabasHesap, kapsamaOzeti, mercekSec, modelDurumu, rakamIceriyor, selaleVerisi, sorumluMetni } from "../../src/lib/finansMercek.ts";

const b = (kod: string, tutar: number | null, toplanir = true, taban: string | null = null) => ({ kod, ad: kod, tutar_tl: tutar, alacak_tl: tutar == null ? null : Math.max(tutar, 0), borc_tl: tutar == null ? null : Math.max(-tutar, 0),
  nitelik: "hesaplanan" as const, nitelik_ad: "hesaplanan", kaynak: "", kapsam_saat: 10, beklenen_saat: 10, kapsam_orani: 1, kural_surumu: null, dayanak: null, toplanir, notlar: [] as string[], taban });
const toplam = (tutar: number | null, giren: string[]) => ({ tutar_tl: tutar, alacak_tl: null, borc_tl: null, nitelik: "hesaplanan" as const, nitelik_ad: "hesaplanan", giren, eksik: [] as string[], isaret: "artı = lehte" });

test("mercekSec: mercek varsa seçilen; yoksa eski tek liste «eski kayıt» etiketiyle (sayı uydurulmaz)", () => {
  const nakit = { bilesenler: [b("satis_geliri", 1000, true, "pozisyon_ptf"), b("dengesizlik", -100, true, "edt_brut")], toplam: toplam(900, ["satis_geliri", "dengesizlik"]), etiket: "nakit" };
  const perf = { bilesenler: [b("satis_geliri_uevm", 950, true, "uevm_ptf"), b("dengesizlik_kaybi", -50, true, "kayip")], toplam: toplam(900, ["satis_geliri_uevm", "dengesizlik_kaybi"]), etiket: "performans" };
  const o = { mercekler: { nakit, performans: perf, varsayilan: "nakit" as const, rejim: "ptf", dengesizlik_sorumlusu: { sorumlu: "santral" as const, kaynak: "x", dogrulandi: true }, notlar: ["n"] }, bilesenler: nakit.bilesenler, toplam: nakit.toplam, toplam_etiket: "t" };
  assert.equal(mercekSec(o, "performans").toplam.tutar_tl, 900);
  assert.equal(mercekSec(o, "performans").bilesenler[0].kod, "satis_geliri_uevm");
  assert.equal(mercekSec(o, "nakit").kaynak, "mercek");
  const eski = mercekSec({ bilesenler: nakit.bilesenler, toplam: toplam(850, ["satis_geliri"]), toplam_etiket: "eski etiket" }, "performans");
  assert.equal(eski.ad, "eski"); assert.equal(eski.kaynak, "eski_kayit"); assert.equal(eski.toplam.tutar_tl, 850); assert.match(eski.notlar[0], /eski hesap/);
});

test("selaleVerisi: kümülatif adımlar, işaretler, eksik satır çizilmez ve 0 sayılmaz", () => {
  const s = selaleVerisi([b("satis_geliri", 1000), b("dengesizlik", -300), b("kupst", 0), b("teminat", -999, false), b("dsg", null)], toplam(700, ["satis_geliri", "dengesizlik", "kupst"]));
  assert.deepEqual(s.adimlar.map((a) => [a.kod, a.bas, a.bit, a.tur]), [["satis_geliri", 0, 1000, "artis"], ["dengesizlik", 1000, 700, "azalis"], ["kupst", 700, 700, "sifir"], ["toplam", 0, 700, "toplam"]]);
  assert.deepEqual(s.eksik, ["dsg"]); assert.equal(s.enb, 1000);
  assert.equal(selaleVerisi([], toplam(null, [])).adimlar.length, 0);
});

test("kapsamaOzeti: santral-saat alanları; eski yanıtta yok → var=false (uydurulmaz); rejimler mutlak tutara göre sıralı", () => {
  const k = kapsamaOzeti({ santral_saat_kapsam: 2158, santral_saat_beklenen: 2160, santral_saat_kapsama_pct: null, saat_tamlik: { tam_santral: 2, kismi_santral: ["B"], etiket: "kismi" }, rejim_alt_toplam: { ptf: { tutar_tl: 100, santral: 1, nitelik: "hesaplanan" }, yekdem: { tutar_tl: -300, santral: 2, nitelik: "senaryo" } } });
  assert.equal(k.var, true); assert.equal(k.pct, 99.91); assert.deepEqual(k.rejimler.map((r) => r[0]), ["yekdem", "ptf"]);
  const e = kapsamaOzeti({});
  assert.equal(e.var, false); assert.equal(e.pct, null); assert.equal(e.tamlik, null); assert.deepEqual(e.rejimler, []);
});

test("sorumluMetni ve model sekmesi: beyan yok dürüstçe «doğrulanmadı»; F4a metninde rakam yok", () => {
  assert.match(sorumluMetni({ sorumlu: "beyan_yok", kaynak: "x", dogrulandi: false }, "yekdem"), /beyan edilmedi.*doğrulanmadı/);
  assert.match(sorumluMetni({ sorumlu: "santral", kaynak: "x", dogrulandi: true }, "ptf"), /piyasa katılımcısı/);
  assert.match(sorumluMetni(null, "ptf"), /yok/);
  for (const m of [MODEL_SEKMESI.baslik, MODEL_SEKMESI.durum, MODEL_SEKMESI.metin, ...MODEL_SEKMESI.madde]) assert.equal(rakamIceriyor(m), false, m);
});

test("F4a / AT-17: durum paneli metinlerinde rakamlı iddia yok; eksik tahmin ve kalibrasyonda iddia yok; başka santralın yanıtı sayılmaz", () => {
  const simdi = Date.parse("2026-12-02T12:00:00+03:00");
  const bos = modelDurumu(undefined, undefined, "p1", simdi);
  for (const m of [bos.servis, bos.kalibrasyon, bos.golge, bos.ab, GOLGE_DURUMU, AB_KANIT, MODEL_SEKMESI.metin, ...MODEL_SEKMESI.madde]) assert.equal(rakamIceriyor(m), false, m);
  assert.equal(bos.kalibYasGun, null); assert.equal(bos.servisEski, false);
  const d = modelDurumu({ plant_id: "p1", mod: "B", kosu_zamani: "2026-12-02T06:00:00+03:00" }, { mode: "C", tarih: "2026-07-29" }, "p1", simdi);
  assert.match(d.servis, /Mod B · kalibre fizik/); assert.match(d.kalibrasyon, /kalibrasyon C/); assert.equal(d.kalibYasGun, 126); assert.equal(d.servisEski, false);
  const baska = modelDurumu({ plant_id: "p2", mod: "B", kosu_zamani: "2026-12-02T06:00:00+03:00" }, null, "p1", simdi);
  assert.match(baska.servis, /mod bilinmiyor/); assert.match(baska.kalibrasyon, /kaydı yok/);
  const eski = modelDurumu({ plant_id: "p1", mod: "C", kosu_zamani: "2026-11-20T06:00:00+03:00" }, undefined, "p1", simdi);
  assert.equal(eski.servisEski, true);
});

test("F4a: başabaş — gerekli kayıp azalması = bedel; MWh yaklaşık = bedel / birim; girdi yok ya da sıfır → null (0 uydurulmaz)", () => {
  assert.deepEqual(basabasHesap(12000, 39.98), { gerekli_tl: 12000, yaklasik_mwh: 12000 / 39.98 });
  assert.deepEqual(basabasHesap(12000, null), { gerekli_tl: 12000, yaklasik_mwh: null });
  assert.deepEqual(basabasHesap(null, 39.98), { gerekli_tl: null, yaklasik_mwh: null });
  assert.deepEqual(basabasHesap(0, 39.98), { gerekli_tl: null, yaklasik_mwh: null });
  assert.deepEqual(basabasHesap(12000, 0), { gerekli_tl: 12000, yaklasik_mwh: null });
});

test("F2: kesim sayacı, saatlik ölçek ve senaryo farkı metni — tasarruf kelimesi yok, kapı adları rakamsız", () => {
  const k = { teslim_gunu: "2026-12-03", zaman: "2026-12-02T15:30:00+03:00", gecti: false, sonraki_zaman: "2026-12-03T15:30:00+03:00", dayanak: "x" };
  assert.deepEqual(kesimKalan(k, Date.parse("2026-12-02T13:00:00+03:00")), { hedefIso: k.zaman, kalanDk: 150, gecti: false, metin: "2 sa 30 dk" });
  assert.equal(kesimKalan({ ...k, gecti: true }, Date.parse("2026-12-02T16:00:00+03:00")).hedefIso, k.sonraki_zaman);
  assert.equal(kesimKalan(k, Date.parse("2026-12-02T15:31:00+03:00")).metin, "kesim geçti");
  assert.deepEqual(saatlikOlcek([{ beklenen_tl: -100, p90_tl: -300 } as never, { beklenen_tl: null, p90_tl: null } as never]), { enb: 300, var: true });
  assert.deepEqual(saatlikOlcek([]), { enb: 1, var: false });
  for (const m of [senaryoFarkMetni(310), senaryoFarkMetni(-5), senaryoFarkMetni(0.2), senaryoFarkMetni(null), ...Object.values(KAPI_AD)]) assert.doesNotMatch(m, /tasarruf|vaat|garanti/i);
  for (const m of Object.values(KAPI_AD)) assert.equal(rakamIceriyor(m), false, m);
  assert.match(senaryoFarkMetni(310), /kantil programı/); assert.match(senaryoFarkMetni(-5), /P50 programı/);
});
