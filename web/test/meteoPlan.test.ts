// 08.12 M2 — meteoPlan saf yardımcıları (node --test; tsx ile çalışır? Depo test komutu .ts dosyalarını doğrudan koşturur)
import test from "node:test";
import assert from "node:assert/strict";
import { secenekler, planDogrula, kunyeSatirlari, adimMetni, planOtomatikMi, PLAN_OTOMATIK } from "../src/lib/meteoPlan.ts";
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
