// 08.12 M2 — meteoPlan saf yardımcıları (node --test; tsx ile çalışır? Depo test komutu .ts dosyalarını doğrudan koşturur)
import test from "node:test";
import assert from "node:assert/strict";
import { secenekler, planDogrula, kunyeSatirlari, adimMetni, planOtomatikMi, PLAN_OTOMATIK, planOzeti, metrikMetni, deneySatirlari, oneriMetni } from "../src/lib/meteoPlan.ts";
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


test("M4: öneri metni — yetersizse sabit cümle, öneriyse gözlem dili ve kaynak adı", () => {
  const yok = oneriMetni(null, K); assert.equal(yok.metin, "Kanıt yetersiz — varsayılan kaynak zinciri"); assert.equal(yok.durum, "yok");
  const az = oneriMetni({ durum: "kanit_yetersiz", mesaj: "Kanıt yetersiz — varsayılan kaynak zinciri", bolge: "İç Anadolu", bilesen: "temp", n_deney: 2, n_santral: 2, adaylar: {}, esik: { asgari_santral: 3, asgari_fark_pt: 1, asgari_tutarlilik: 0.75 } }, K);
  assert.match(az.metin, /^Kanıt yetersiz — varsayılan kaynak zinciri \(2 santral \/ 2 deney/); assert.match(az.baslik, /İç Anadolu \(yaklaşık\)/); assert.equal(az.durum, "yetersiz");
  const on = oneriMetni({ durum: "oneri", aday: "cams", mesaj: "Bu bölgede 3 santral / 3 deneyde temp kaynağı «cams» … Bu bir gözlemdir, üstünlük iddiası değildir; otomatik varsayılan değişmez.", bolge: "Ege", bilesen: "temp", n_deney: 3, n_santral: 3, adaylar: {}, esik: {} }, K);
  assert.match(on.metin, /«CAMS Radiation»/); assert.match(on.metin, /üstünlük iddiası değildir/); assert.equal(on.durum, "oneri");
});

// 10.12 M5 — literatür danışma katmanı yardımcıları: yüklenmemiş → otomatik; Ege → era5 temp/wind; bileşen başına tek «Önerilen»; özet/satır metinleri üstünlük sözcüğü içermez
import { literaturPlani, onerilenMi, planEsitMi, literaturOzeti, literaturSatirlari } from "../src/lib/meteoPlan.ts";
import type { MeteoLiteratur, MeteoLiteraturBilesen, MeteoKaynak } from "../src/api/types.ts";
const bil = (b: "ghi" | "temp" | "wind", onerilen: string, guven: MeteoLiteraturBilesen["guven"], n: number, sebep: string): MeteoLiteraturBilesen => ({
  bilesen: b, parametre: b === "ghi" ? "ghi" : b === "temp" ? "t2m" : "ws10", degerlendirme: `ege.${b}`, onerilen, onerilen_ad: onerilen === "otomatik" ? "Otomatik seçim" : "ERA5 (Copernicus CDS, nokta serisi)",
  oneri_turu: onerilen === "otomatik" ? "yok" : "en_iyi_dogrulanmis", kanit_kaynagi: "literatur", guven, guven_etiketi: { HIGH: "Yüksek", MEDIUM: "Orta", LOW: "Düşük", INSUFFICIENT: "Yetersiz" }[guven ?? "LOW"], n_bagimsiz_kanit: n,
  sinanan_urun_surumleri: [], onerilen_urun_surum: null, sebep, kullanilabilir: onerilen === "otomatik" ? null : true, kaynak_eksik: null, kisitlar: ["kısıt A", "kısıt B", "kısıt C"], celiskiler: [], ozet_bagimli: false,
  atiflar: onerilen === "otomatik" ? [] : [{ kanit_id: "tulgerkara2024", baslik: "Evaluation of ERA5 and MERRA-2", yazarlar: ["Tulger Kara, G.", "Elbir, T."], yil: 2024, doi: "10.21205/deufmd.2024267602", url: null, erisim: "acik_tam_metin", atif_dogrulama: "DOGRULANDI" }] });
const KAY: MeteoKaynak[] = [{ anahtar: "era5", ad: "ERA5 (Copernicus CDS, nokta serisi)", bilesenler: ["temp", "wind"], grid: "", gecikme_gun: null, hesap: "", kapsama: "", atif: "era5", not: "", kullanilabilir: true, eksik: null, lisans: null, kurum: "", ticari_kullanim: true }];
const EGE: MeteoLiteratur = { katman: "literatur", otomatik_plan_degisti: false, yuklendi: true, atlas_surum: "1.0.1", atlas_tarih: "2026-12-10", atlas_sha256: "abc", bolge: "Ege", bolge_slug: "ege", bolge_notu: "yaklaşık", aciklama: "açıklama", hata: null,
  bilesenler: { ghi: bil("ghi", "otomatik", "LOW", 1, "Düşük kanıt düzeyi — otomatik seçim önerilir"), temp: bil("temp", "era5", "MEDIUM", 2, "Bölgede doğrudan doğrulanmış"), wind: bil("wind", "era5", "MEDIUM", 1, "aynı referansla") },
  kaynak_plani: { ghi: "otomatik", temp: "era5", wind: "era5" } };
const KAPALI: MeteoLiteratur = { ...EGE, yuklendi: false, hata: "Literatür katmanı doğrulanamadı", kaynak_plani: { ghi: "otomatik", temp: "otomatik", wind: "otomatik" } };

test("M5 literaturPlani: Ege → era5/era5, kapalı/boş → otomatik", () => {
  assert.deepEqual(literaturPlani(EGE), { ghi: "otomatik", temp: "era5", wind: "era5" });
  assert.deepEqual(literaturPlani(KAPALI), PLAN_OTOMATIK); assert.deepEqual(literaturPlani(null), PLAN_OTOMATIK); assert.deepEqual(literaturPlani(undefined), PLAN_OTOMATIK);
});
test("M5 onerilenMi: bileşen başına tam bir seçenek etiketlenir", () => {
  assert.equal(onerilenMi(EGE, "ghi", "otomatik"), true); assert.equal(onerilenMi(EGE, "ghi", "era5"), false);
  assert.equal(onerilenMi(EGE, "temp", "era5"), true); assert.equal(onerilenMi(EGE, "temp", "otomatik"), false); assert.equal(onerilenMi(EGE, "temp", "nasa_power"), false);
  assert.equal(onerilenMi(KAPALI, "temp", "otomatik"), true); assert.equal(onerilenMi(null, "wind", "otomatik"), true);
  assert.equal(planEsitMi(literaturPlani(EGE), { ghi: "otomatik", temp: "era5", wind: "era5" }), true); assert.equal(planEsitMi(PLAN_OTOMATIK, literaturPlani(EGE)), false);
});
test("M5 özet ve satırlar: güven + kanıt sayısı görünür, üstünlük/garanti sözcüğü yok, DOI bağlantısı", () => {
  const oz = literaturOzeti(EGE, KAY);
  assert.equal(oz, "ışınım otomatik · sıcaklık ERA5 (Orta, 2 kanıt) · rüzgar ERA5 (Orta, 1 kanıt)");
  assert.match(literaturOzeti(KAPALI, KAY), /kullanılamıyor — otomatik seçim/); assert.match(literaturOzeti(null, KAY), /alınamadı — otomatik seçim/);
  const s = literaturSatirlari(EGE, KAY);
  assert.equal(s.length, 3); assert.equal(s[1].onerilen, "ERA5 (Copernicus CDS, nokta serisi)"); assert.equal(s[1].guven, "Orta"); assert.equal(s[1].n, "2"); assert.equal(s[1].kanitKaynagi, "Literatür temelli öneri");
  assert.equal(s[0].kisitlar.length, 2, "en çok 2 kısıt"); assert.equal(s[1].atiflar[0].url, "https://doi.org/10.21205/deufmd.2024267602"); assert.equal(s[1].atiflar[0].dogrulandi, true);
  for (const m of [oz, ...s.map((r) => r.sebep + r.onerilen)]) for (const y of ["üstün", "garanti", "kazanan", "en iyi kaynak"]) assert.equal(m.toLocaleLowerCase("tr").includes(y), false, `${y} geçmemeli: ${m}`);
  assert.deepEqual(literaturSatirlari(null, KAY), []);
});
