// YH-013 (27.12.2026; kapsamlı ürün denetimi G1-B18, karar K5) — SANTRAL SINIFI İŞARETİ: tek sözlük, beş yüzey + Santralim ayarı.
// Rozet ve işaret cümlesi sunucudan (`durum_sozlugu.santral_sinifi`); panel sınıfı kendisi yorumlamaz. Beyansız santral «SINIF GİRİLMEDİ» rozeti
// taşır (davranış aynı); kamu referans ve sanal testte tek işaret cümlesi. «Kritik», «borç» sözcükleri, tutarlar, toplamlar ve filtreler değişmez.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { seciciDegeri, seritKalemi, sinifEki, sinifIsareti, turGonderilsin } = await import("../../src/lib/santralSinifi.ts");

const oku = (g: string) => readFileSync(fileURLToPath(new URL(g, import.meta.url)), "utf8");
// sunucunun dört durumu (durum_sozlugu.sinif_ozeti çıktıları)
const OP = { santral_turu: "operasyonel", santral_turu_etiketi: "operasyonel santral", rozet: null, isaret: null, beyan_edildi: true };
const KR = { santral_turu: "kamu_referans", santral_turu_etiketi: "kamu referans kaydı (kamuya açık gerçek santral verisi; müşteri santrali değil)", rozet: "KAMU REFERANS",
             isaret: "Kamu referans verisi: tutarlar ve uyarılar gerçek yükümlülük değildir", beyan_edildi: true };
const ST = { santral_turu: "sanal_test", santral_turu_etiketi: "sanal test santralı (geliştirme)", rozet: "SANAL TEST", isaret: "Sanal test santralı: tutarlar ve uyarılar gerçek yükümlülük değildir", beyan_edildi: true };
const BY = { santral_turu: "operasyonel", santral_turu_etiketi: "operasyonel santral (tür beyan edilmedi — varsayılan)", rozet: "SINIF GİRİLMEDİ",
             isaret: "Santral sınıfı girilmedi: Santralim › Ayarlar ve Alarmlar bölümünden seçin; seçilene dek operasyonel santral gibi izlenir", beyan_edildi: false };

test("YH-013: dört sınıf durumu — işaret yalnız sunucu rozeti varken; beyanlı operasyonel ve eski sunucu işaretsiz", () => {
  assert.equal(sinifIsareti(OP), null); assert.equal(sinifIsareti(null), null); assert.equal(sinifIsareti(undefined), null);
  assert.equal(sinifIsareti({ santral_turu: "sanal_test", santral_turu_etiketi: "sanal test santralı" }), null, "eski sunucu: rozet yoksa panel sınıfı kendisi yorumlamaz");
  assert.deepEqual(sinifIsareti(KR), { rozet: "KAMU REFERANS", aciklama: KR.isaret, beyansiz: false });
  assert.deepEqual(sinifIsareti(ST), { rozet: "SANAL TEST", aciklama: ST.isaret, beyansiz: false });
  assert.deepEqual(sinifIsareti(BY), { rozet: "SINIF GİRİLMEDİ", aciklama: BY.isaret, beyansiz: true });
  // işaret cümlesi yoksa (ara sürüm) açıklama etikete düşer; uydurma yok
  assert.equal(sinifIsareti({ ...KR, isaret: null })!.aciklama, KR.santral_turu_etiketi);
});

test("YH-013: üst şerit kalemi ve santral seçici eki", () => {
  assert.equal(seritKalemi(OP), null);
  assert.equal(seritKalemi(KR), `KAMU REFERANS · ${KR.santral_turu_etiketi}`); assert.equal(seritKalemi(ST), `SANAL TEST · ${ST.santral_turu_etiketi}`);
  assert.equal(seritKalemi(BY), "SINIF GİRİLMEDİ", "beyansız santrale şeritte «operasyonel» denmez");
  assert.deepEqual([OP, KR, ST, BY, null].map(sinifEki), ["", " · kamu referans", " · sanal test", " · sınıf girilmedi", ""]);
});

test("YH-013: Santralim ayarı — beyansızda seçici boş («seçin»); «operasyonel» seçimi de gönderilir", () => {
  const beyansiz = { santral_turu: "operasyonel", beyan: false }, beyanli = { santral_turu: "operasyonel", beyan: true }, eski = { santral_turu: "operasyonel" };
  assert.equal(seciciDegeri(undefined, beyansiz), ""); assert.equal(seciciDegeri(undefined, beyanli), "operasyonel"); assert.equal(seciciDegeri(undefined, eski), "operasyonel");
  assert.equal(seciciDegeri("kamu_referans", beyansiz), "kamu_referans"); assert.equal(seciciDegeri(undefined, null), "");
  assert.equal(turGonderilsin("operasyonel", beyansiz), true, "beyansız santralde varsayılana eşit seçim de beyandır (eskiden gönderilmiyordu)");
  assert.equal(turGonderilsin("operasyonel", beyanli), false); assert.equal(turGonderilsin("operasyonel", eski), false, "eski sunucu: davranış eskisi gibi");
  assert.equal(turGonderilsin("kamu_referans", beyanli), true); assert.equal(turGonderilsin(undefined, beyansiz), false); assert.equal(turGonderilsin("", beyansiz), false);
});

test("YH-013: beş yüzey ve Santralim aynı yardımcıdan okur (kaynak sabitleri)", () => {
  const kabuk = oku("../../src/shell/Kabuk.tsx"), genel = oku("../../src/features/genel/GenelBakis.tsx"), fem = oku("../../src/features/sayfalar/finans/FemUst.tsx");
  const pf = oku("../../src/features/sayfalar/portfoy/GenelBakis.tsx"), snt = oku("../../src/features/santralim/Santralim.tsx"), parca = oku("../../src/features/sayfalar/parcalar.tsx");
  assert.match(kabuk, /\{seritKalemi\(ozet\.sinif\)\}/); assert.match(kabuk, /<option key=\{s\.id\} value=\{s\.id\}>\{s\.name\}\{sinifEki\(s\.sinif\)\}<\/option>/);
  assert.doesNotMatch(kabuk, /ozet\.sinif\.rozet\} · /, "şerit metni yardımcıdan");
  assert.match(genel, /sinifIsareti\(o\.santral\) && <span className="rozet rozet-notr"/); assert.equal((genel.match(/<SinifIsaretSatiri sinif=\{o\.santral\} \/>/g) ?? []).length, 2, "«Açık riskler» ve finans bölümünün üstünde");
  assert.doesNotMatch(genel, /santral_turu === "sanal_test" &&/, "Genel bakış sınıfı kendisi yorumlamaz");
  assert.match(fem, /p\.ayar\.kapsam === "santral" && <SinifIsaretSatiri sinif=\{p\.santraller\.find\(\(x\) => x\.id === p\.plantId\)\?\.sinif\} \/>/);
  assert.match(pf, /sinifIsareti\(siniflar\[s\.plant_id\]\)/); assert.doesNotMatch(pf, /api\/client/, "Portföy tablosu saf kalır: veri çekmez");
  assert.match(oku("../../src/features/sayfalar/Portfoyler.tsx"), /<GenelBakis [^>]*siniflar=\{siniflar\}/); assert.match(oku("../../src/features/sayfalar/Portfoyler.tsx"), /const siniflar = useSantralSiniflari\(\);/);
  assert.match(snt, /turGonderilsin\(sinifSecim\.santral_turu, sinif\)/); assert.match(snt, /seciciDegeri\(sinifSecim\.santral_turu, sinif\)/);
  assert.match(snt, /sinif\?\.beyan === false && <option value="" disabled>seçin \(sınıf girilmedi\)<\/option>/);
  assert.match(parca, /export function SinifIsaretSatiri/); assert.match(parca, /<span className="rozet rozet-kucuk rozet-notr">\{i\.rozet\}<\/span>/);
  // rozet ve işaret metinleri web'de yazılmaz: yalnız sunucu sözlüğünde
  for (const [ad, d] of [["Kabuk", kabuk], ["Genel bakış", genel], ["FemUst", fem], ["Portföy", pf], ["parcalar", parca], ["lib", oku("../../src/lib/santralSinifi.ts").split("*/").slice(1).join("*/")]] as const)
    assert.doesNotMatch(d.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, ""), /SINIF GİRİLMEDİ|KAMU REFERANS|SANAL TEST|gerçek yükümlülük değildir/, ad);
});

test("YH-013: sunucu sözlüğü ve liste uçları; hesap ve dış API değişmedi (kaynak sabitleri)", () => {
  const sozluk = oku("../../../src/pvquant/services/durum_sozlugu.py"), santral = oku("../../../src/pvquant/services/plant_service.py");
  for (const ad of ['ROZET_BEYANSIZ = "SINIF GİRİLMEDİ"', '"kamu_referans": "Kamu referans verisi: tutarlar ve uyarılar gerçek yükümlülük değildir"', "def sinif_ozeti(", '"tazelik_izlenir": st in ("operasyonel", "kamu_referans")'])
    assert.ok(sozluk.includes(ad), ad);
  assert.match(santral, /def listele_sinifli\(/); assert.match(santral, /d\["sinif"\] = _ds\.sinif_ozeti\(d\.pop\("params_json", None\)\)/, "params_json istemciye gönderilmez");
  assert.match(oku("../../../src/pvquant/services/portfoy_service.py"), /"sinif": _ds\.sinif_ozeti\(pj\)/);
  assert.ok(oku("./dil.test.ts").includes('"lib/santralSinifi.ts"'));
});
