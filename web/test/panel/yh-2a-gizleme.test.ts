// Dalga 2-A (27.12.2026) — pilot öncesi GİZLEME, yalnız web (kararlar K2 ve K4; YH-016 asgari, YH-024, YH-025, envanter G6-B12).
// Müşteri panelinde: (1) Kalibrasyon «Mod C yönetimi» çizilmez ve istek atılmaz; (2) Finansal etki «Abonelik değeri» sekmesi yok (üç sekme),
// saklı eski seçim «Dönem sonucu»na düşer; (3) Veri yükleme iş günlüğü TABLOSU yok, tek durum satırı (başarısız iş → tek uyarı; «atlandı» arıza
// değil); (4) Kalibrasyon pasif «Yeniden kalibre et» düğmesi ve yanlış notu yok. Bileşen dosyaları ve API uçları yerinde; taşıma pilot sonrası.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { SEKMELER, GIZLI_SEKME } = await import("../../src/lib/finansMetin.ts");
const { geceDurumu, gunlereGrupla } = await import("../../src/lib/isler.ts");

const yol = (g: string) => fileURLToPath(new URL(g, import.meta.url));
const oku = (g: string) => readFileSync(yol(g), "utf8");
const digerleri = oku("../../src/features/sayfalar/Digerleri.tsx");
const bolum = (bas: string, son: string) => digerleri.slice(digerleri.indexOf(bas), digerleri.indexOf(son, digerleri.indexOf(bas)));

test("2-A (1) YH-016 asgari: Kalibrasyon «Mod C yönetimi»ni çizmez, parçayı içe aktarmaz; bileşen dosyaları yerinde", () => {
  assert.doesNotMatch(digerleri, /<ModCYonetim\b/, "müşteri panelinde çizilmez");
  assert.doesNotMatch(digerleri, /^import .*ModCYonetim/m, "içe aktarılmaz: istek atılmaz, parça müşteri paketine girmez");
  for (const d of ["../../src/features/sayfalar/ModCYonetim.tsx", "../../src/features/sayfalar/modc/Gorunum.tsx", "../../src/lib/modCYonetim.ts"]) assert.ok(existsSync(yol(d)), `${d} silinmedi (platforma taşıma pilot sonrası)`);
  // müşteri panelinin hiçbir dosyası bileşeni içe aktarmıyor
  for (const d of ["../../src/features/sayfalar/Digerleri.tsx", "../../src/features/santralim/Santralim.tsx", "../../src/shell/Kabuk.tsx", "../../src/App.tsx"])
    if (existsSync(yol(d))) assert.doesNotMatch(oku(d), /from "[^"]*ModCYonetim"/, d);
});

test("2-A (2) YH-024: Finansal etki üç sekme; «Abonelik değeri» listede yok; saklı eski seçim «Dönem sonucu»na düşer", () => {
  assert.deepEqual(SEKMELER.map((s: { kod: string }) => s.kod), ["ozet", "risk", "mutabakat"]);
  assert.deepEqual(SEKMELER.map((s: { ad: string }) => s.ad), ["Dönem sonucu", "Yarının riski", "Mutabakat"]);
  assert.equal(GIZLI_SEKME.kod, "model"); assert.equal(GIZLI_SEKME.ad, "Abonelik değeri");
  const fem = oku("../../src/features/sayfalar/FinansalEtki.tsx");
  assert.doesNotMatch(fem, /AbonelikDegeri/, "sekmenin bileşeni Finansal etki'de çizilmez ve içe aktarılmaz");
  assert.match(fem, /SEKMELER\.some\(\(s\) => s\.kod === v\) \? v : "ozet"/, "listede olmayan saklı seçim (eski «model») «Dönem sonucu»na düşer");
  assert.ok(existsSync(yol("../../src/features/sayfalar/finans/AbonelikDegeri.tsx")), "bileşen dosyası silinmedi");
  // sekme düğmeleri listeden çizilir: listede yoksa düğme de yok
  assert.match(oku("../../src/features/sayfalar/finans/FemUst.tsx"), /SEKMELER\.map\(/);
});

test("2-A (3) YH-025: Veri yükleme'de iş günlüğü tablosu yok; tek durum satırı tek kuraldan", () => {
  assert.doesNotMatch(digerleri, /function GeceIsleriKarti|<GeceIsleriKarti/);
  const b = bolum("function GeceIsleriDurumu()", "\n}\n");
  assert.ok(b.length > 100); assert.doesNotMatch(b, /<table|<thead|gunlereGrupla|Tümünü göster/, "tablo ve «tümünü göster» kalktı");
  assert.match(b, /geceDurumu\(j, zamanTr\)/); assert.match(b, /d\.ton === "uyari" \? "ayar-durum hata" : "soluk t-ikincil"/);
  assert.match(digerleri, /<GeceIsleriDurumu \/>/);
  assert.doesNotMatch(digerleri, /fontWeight: x\.tamam \? undefined : 600/, "«atlandı» satırı kırmızı-kalın yazılmıyor");
});

test("2-A (3) geceDurumu: «atlandı» arıza değildir; başarısız iş ve gerçek bayatlık tek uyarı cümlesi", () => {
  const z = (iso: string) => iso.slice(0, 16).replace("T", " ");
  const is = (ad: string, zaman: string, tamam: boolean, durum?: string) => ({ is: ad, zaman, sure_sn: 1, tamam, durum });
  const J = (isler: unknown[], ek: object = {}) => ({ isler: isler as never, pencere_saat: 48, not: null, son_gece_isi: "2026-12-27T02:12:00Z", ...ek });
  // denetimdeki durum (E26): 1 tamam · 13 atlandı → uyarı YOK
  const e26 = J([is("Tahmin", "2026-12-27T02:00:00Z", true, "ok"), ...Array.from({ length: 13 }, (_, i) => is(`İş ${i}`, "2026-12-27T01:00:00Z", false, "atlandi"))]);
  assert.deepEqual(geceDurumu(e26, z), { ton: "tamam", basarisiz: 0, metin: "Son 48 saatte başarısız otomatik işlem yok · son gece işlemi 2026-12-27 02:12." });
  assert.equal(gunlereGrupla(e26.isler)[0].atlandi, 13, "gruplama yardımcısı yerinde (platform ve testler kullanır)");
  // başarısız iş: tek cümle, sayı ve son başarısız işin adı / zamanı
  const dusen = J([is("Tahmin", "2026-12-27T02:00:00Z", false, "error"), is("Hava verisi", "2026-12-27T01:00:00Z", true, "ok"), is("Değerlendirme", "2026-12-26T02:00:00Z", false, "error"), is("EPİAŞ", "2026-12-26T01:00:00Z", false, "atlandi")]);
  assert.deepEqual(geceDurumu(dusen, z), { ton: "uyari", basarisiz: 2, metin: "Son 48 saatte 2 otomatik işlem başarısız oldu (son: Tahmin, 2026-12-27 02:00)." });
  // sunucunun gerçek bayatlık notu en önce; bilgi notu (santral yok / ilk gece) uyarı değildir
  assert.deepEqual(geceDurumu(J([is("Tahmin", "2026-12-25T02:00:00Z", true)], { not: "Gece işlemleri 30 saattir çalışmadı.", seviye: "uyari" }), z), { ton: "uyari", basarisiz: 0, metin: "Gece işlemleri 30 saattir çalışmadı." });
  assert.equal(geceDurumu(J([], { not: "İlk gece işlemi bekleniyor.", seviye: "bilgi", son_gece_isi: null }), z).ton, "bilgi");
  assert.equal(geceDurumu(J([], { son_gece_isi: null }), z).metin, "Son 48 saatte başarısız otomatik işlem yok.");
});

test("2-A (4) Kalibrasyon: pasif «Yeniden kalibre et» düğmesi ve yanlış not yok; otomatik yenileme bilgisi kaldı", () => {
  assert.doesNotMatch(digerleri, />Yeniden kalibre et</); assert.doesNotMatch(digerleri, /className="dugme" disabled\s+title="Kalibrasyon, ölçüm güncel kaldıkça/);
  assert.doesNotMatch(digerleri, /elle yenileme henüz panelde değil<\/span>|elle yeniden kalibrasyon henüz panelde değil"/, "yanlış not görünür metinde ve ipucunda yok");
  assert.match(digerleri, /<span className="soluk t-etiket" style=\{\{ textAlign: "right" \}\}>ölçüm güncel kaldıkça her ay otomatik yenilenir<\/span>/);
});

test("2-A: korunanlar — nitelik / kaynak beyanları ve «Kaldırılması riskli» öğeler yerinde; sunucu dosyası değişmedi", () => {
  assert.match(oku("../../../src/pvquant/services/kayip_ayrisimi_service.py"), /otomatik tespit/, "Kalibrasyon kayıp ayrışımındaki «(otomatik tespit)» eki (sunucu metni)");
  assert.match(oku("../../src/features/sayfalar/Aylik.tsx") + oku("../../../src/pvquant/services/pdeger_service.py"), /Finans raporu için bağımsız doğrulama gerekir/);
  assert.match(oku("../../../apps/api/main.py"), /mod-c|mod_c/i, "Mod C ucu yerinde (platform yoluna bağlama pilot sonrası)");
});
