/** Platform mini (27.12.2026): platform müşteri detayındaki «Künye» hücresi ham kod ve ISO tarih basmaz.
 *  Eskiden «lisansli · devreye 2021-06-30 · belgeli (belge)» yazıyordu; artık «lisanslı · devreye 30.06.2021 · belgeli (belge)».
 *  Kodlar santral_kunye_service kümeleriyle aynı (LISANS_DURUMLARI, DOGRULAMALAR, KAYNAKLAR); API alanları değişmedi. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { LISANS_ETIKET, DOGRULAMA_ETIKET, KAYNAK_ETIKET, gunTr, kunyeParcalari } = await import("../../src/lib/kunyeEtiket.ts");
const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");

test("Platform mini: etiket sözlüğü sunucunun kod kümelerini eksiksiz karşılar (sahip seçimi [a])", () => {
  const sunucu = oku("../../../src/pvquant/services/santral_kunye_service.py");
  const kume = (ad: string) => [...(new RegExp(`^${ad} = \\(([^)]*)\\)`, "m").exec(sunucu)?.[1] ?? "").matchAll(/"([a-z_]+)"/g)].map((e) => e[1]);
  assert.deepEqual(Object.keys(LISANS_ETIKET).sort(), kume("LISANS_DURUMLARI").sort());
  assert.deepEqual(Object.keys(DOGRULAMA_ETIKET).sort(), kume("DOGRULAMALAR").sort());
  assert.deepEqual(Object.keys(KAYNAK_ETIKET).sort(), kume("KAYNAKLAR").sort());
  assert.deepEqual(LISANS_ETIKET, { lisansli: "lisanslı", lisanssiz: "lisanssız", muaf: "lisans muafiyeti" });
  assert.deepEqual(DOGRULAMA_ETIKET, { beyan: "müşteri beyanı", belgeli: "belgeli", dogrulandi: "doğrulandı" });
  assert.deepEqual(KAYNAK_ETIKET, { kayit: "kayıt", beyan: "beyan", belge: "belge", goc: "veri taşıma", epias: "EPİAŞ" });
});

test("Platform mini: tarih gg.aa.yyyy; gün kaymaz, tanınmayan metin aynen kalır", () => {
  assert.equal(gunTr("2021-06-30"), "30.06.2021");
  assert.equal(gunTr("2000-01-01"), "01.01.2000");
  assert.equal(gunTr("2026-09-02T21:30:00+00:00"), "02.09.2026");   // saat dilimi hesabı yok
  assert.equal(gunTr("bilinmiyor"), "bilinmiyor");
});

test("Platform mini: hücre parçaları — sıra aynı, kodlar Türkçe, kaynak aynı kodsa yinelenmez", () => {
  const k = (lisans_durumu: string | null, devreye_alma_tarihi: string | null, dogrulama: string | null, kaynak: string | null) => ({ lisans_durumu, devreye_alma_tarihi, dogrulama, kaynak });
  assert.deepEqual(kunyeParcalari(k("lisansli", "2021-06-30", "belgeli", "belge")), ["lisanslı", "devreye 30.06.2021", "belgeli (belge)"]);
  assert.deepEqual(kunyeParcalari(k("lisansli", "2020-09-18", "dogrulandi", "epias")), ["lisanslı", "devreye 18.09.2020", "doğrulandı (EPİAŞ)"]);
  assert.deepEqual(kunyeParcalari(k(null, null, "beyan", "goc")), ["müşteri beyanı (veri taşıma)"]);
  assert.deepEqual(kunyeParcalari(k("muaf", null, "beyan", "beyan")), ["lisans muafiyeti", "müşteri beyanı"]);
  assert.deepEqual(kunyeParcalari(k("lisanssiz", null, "beyan", "kayit")), ["lisanssız", "müşteri beyanı (kayıt)"]);
  assert.deepEqual(kunyeParcalari(k(null, null, null, "beyan")), [], "doğrulama yoksa kaynak tek başına yazılmaz (eski davranış)");
  // sözlükte olmayan kod gizlenmez
  assert.deepEqual(kunyeParcalari(k("yeni_kod", null, "baska", "ozel")), ["yeni_kod", "baska (ozel)"]);
  for (const p of kunyeParcalari(k("lisansli", "2021-06-30", "dogrulandi", "goc"))) assert.doesNotMatch(p, /lisansli|dogrulandi|\bgoc\b|\d{4}-\d{2}-\d{2}/);
});

test("Platform mini: hücre sözlüğü kullanır; ipucundaki geçerlilik günü de gg.aa.yyyy; API türü ve boş durum aynı", () => {
  const s = oku("../../src/features/yonetim/sayfalar.tsx"), y = oku("../../src/api/yonetim.ts");
  const kh = s.slice(s.indexOf("function KunyeHucresi("), s.indexOf("function MusteriDetay("));
  assert.match(s, /import \{ gunTr, kunyeParcalari \} from "\.\.\/\.\.\/lib\/kunyeEtiket";/);
  assert.match(kh, /const parca = kunyeParcalari\(k\);/);
  assert.match(kh, /title=\{`künye geçerlilik başlangıcı \$\{gunTr\(k\.gecerli_bas\)\}; DC \$\{k\.dc_kwp \?\? "—"\} kWp, AC \$\{k\.ac_kw \?\? "—"\} kW`\}/);
  assert.match(kh, /: <span className="bos">beyan<\/span>\}/, "parça yoksa «beyan» notu aynen");
  assert.match(s, /künye yok<\/span>\}/, "kayıt yoksa «künye yok» etiketi aynen");
  assert.match(y, /export interface KunyeOzeti \{ ac_kw: number \| null; dc_kwp: number \| null; lisans_durumu: string \| null; devreye_alma_tarihi: string \| null; dogrulama: string \| null; kaynak: string \| null; gecerli_bas: string \}/);
});
