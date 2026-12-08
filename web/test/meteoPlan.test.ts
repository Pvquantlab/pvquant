// 08.12 M2 — meteoPlan saf yardımcıları (node --test; tsx ile çalışır? Depo test komutu .ts dosyalarını doğrudan koşturur)
import test from "node:test";
import assert from "node:assert/strict";
import { secenekler, planDogrula, kunyeSatirlari, adimMetni, planOtomatikMi, PLAN_OTOMATIK, planOzeti, metrikMetni, deneySatirlari } from "../src/lib/meteoPlan.ts";
import type { MeteoKaynak, MeteoKunye } from "../src/api/types.ts";

const K: MeteoKaynak[] = [
  { anahtar: "nwp_arsiv", ad: "Kendi arşivi", bilesenler: ["ghi", "temp", "wind"], grid: "", gecikme_gun: 0, hesap: "yok", kapsama: "", atif: null, not: "", kullanilabilir: true, eksik: null, lisans: null, kurum: "PVQuant", ticari_kullanim: true },
  { anahtar: "cams", ad: "CAMS Radiation", bilesenler: ["ghi"], grid: "", gecikme_gun: 2, hesap: "e-posta", kapsama: "", atif: "cams", not: "", kullanilabilir: true, eksik: null, lisans: "CC BY 4.0", kurum: "Copernicus", ticari_kullanim: true },
  { anahtar: "era5_land", ad: "ERA5-Land", bilesenler: ["temp", "wind"], grid: "", gecikme_gun: 5, hesap: "CDS", kapsama: "", atif: "era5_land", not: "", kullanilabilir: false, eksik: "CDS anahtarı yok", lisans: "CC BY 4.0", kurum: "Copernicus", ticari_kullanim: true },
];

test("secenekler bileşene göre süzer, kimliksiz kaynak pasif", () => {
  assert.deepEqual(secenekler(K, "ghi").map((s) => s.anahtar), ["nwp_arsiv", "cams"]);
  const t = secenekler(K, "temp");
  assert.deepEqual(t.map((s) => [s.anahtar, s.pasif]), [["nwp_arsiv", false], ["era5_land", true]]);
});

test("planDogrula: bileşeni vermeyen ve kullanılamayan kaynak reddedilir", () => {
  assert.deepEqual(planDogrula(PLAN_OTOMATIK, K), []);
  assert.equal(planDogrula({ ghi: "era5_land", temp: "otomatik", wind: "otomatik" }, K).length, 1);
  assert.match(planDogrula({ ghi: "otomatik", temp: "era5_land", wind: "otomatik" }, K)[0], /kullanılamaz/);
  assert.ok(planOtomatikMi(PLAN_OTOMATIK));
});

test("kunyeSatirlari istenen→gerçekleşen, kapsama ve adımlar; adım metni müşteri dilinde", () => {
  const m: MeteoKunye = { plan: { ghi: "otomatik", temp: "era5_land", wind: "otomatik" }, uygulandi: true, kaynak: "cams", etiket: "x",
    kunye: { surum: "M1", plan: { ghi: "otomatik", temp: "era5_land", wind: "otomatik" }, atif: ["cams"],
      bilesenler: { ghi: { kaynak: "cams", kapsama: 0.98, denenen: ["nwp_arsiv:yok", "cams:ok"] }, temp: { kaynak: "era5_land", kapsama: 1, denenen: ["era5_land:ok"] } } } };
  const s = kunyeSatirlari(m, K);
  assert.equal(s[0].gerceklesen, "CAMS Radiation"); assert.equal(s[0].kapsama, "98 %"); assert.equal(s[0].adimlar, "kendi arşivi: yok → CAMS: alındı");
  assert.equal(s[1].istenen, "ERA5-Land"); assert.equal(s[2].gerceklesen, "—");
  const m2: MeteoKunye = { ...m, kunye: { ...m.kunye!, bilesenler: { temp: { kaynak: "nasa-power", kapsama: 1, denenen: ["nasa-power:tamamlama"] } } } };
  assert.equal(kunyeSatirlari(m2, [...K, { ...K[0], anahtar: "nasa_power", ad: "NASA POWER (MERRA-2)" }])[1].gerceklesen, "NASA POWER (MERRA-2)");   // kısa ad → kayıt adı
  assert.equal(adimMetni("cams:hata:RuntimeError"), "CAMS: alınamadı");
  assert.equal(kunyeSatirlari({ plan: PLAN_OTOMATIK, uygulandi: false, kunye: null }, K)[0].gerceklesen, "uygulanmadı");
});


test("M3: plan özeti, metrik metni ve karşılaştırma satırları (üstünlük yorumu yok)", () => {
  assert.equal(planOzeti(PLAN_OTOMATIK, K), "otomatik");
  assert.equal(planOzeti({ ghi: "cams", temp: "era5_land", wind: "otomatik" }, K), "ışınım CAMS Radiation, sıcaklık ERA5-Land");
  assert.equal(metrikMetni({ n: 10, wmape_pct: 12.34, mae_kw: 5, rmse_kw: 7.25, mbe_kw: 1.5 }, "wmape_pct"), "12,3 %");
  assert.equal(metrikMetni({ n: 10, wmape_pct: 12.34, mae_kw: 5, rmse_kw: 7.25, mbe_kw: 1.5 }, "mbe_kw"), "+1,5 kW");
  assert.equal(metrikMetni(null, "n"), "—");
  const s = deneySatirlari([
    { plan: PLAN_OTOMATIK, uygulandi: true, neden: null, meteo: null, kaynaklar: { ghi: "cams", temp: "nasa-power", wind: "nasa-power" }, kapsama: { ghi: 0.99, temp: 1, wind: 1 }, eta_bos: 0.9, bg: 0.3, egitim_saat: 500, sapma_pct: 1,
      kabul: { gecti: false, sebep: "holdout WMAPE 40 > 35" }, dogrulama: null, holdout: { n: 100, wmape_pct: 40, mae_kw: 1, rmse_kw: 2, mbe_kw: 0 }, kendi_holdout: null, sure_sn: 12.4 },
    { plan: { ghi: "otomatik", temp: "era5_land", wind: "otomatik" }, uygulandi: false, neden: "meteo alınamadı: kapsamıyor", meteo: null, kaynaklar: null, kapsama: null, eta_bos: null, bg: null, egitim_saat: null, sapma_pct: null, kabul: null, dogrulama: null, holdout: null, kendi_holdout: null, sure_sn: 1 },
  ], [...K, { ...K[0], anahtar: "nasa_power", ad: "NASA POWER (MERRA-2)" }]);
  assert.equal(s[0].kaynaklar, "CAMS Radiation / NASA POWER / NASA POWER"); assert.equal(s[0].kapsama, "99 / 100 / 100 %"); assert.match(s[0].durum, /kabul edilmez/); assert.equal(s[0].kabul, false);
  assert.match(s[1].durum, /uygulanamadı/); assert.equal(s[1].kabul, null); assert.equal(s[1].kaynaklar, "—");
});
