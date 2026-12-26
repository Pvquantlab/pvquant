/** Dalga 1a (26.12.2026) — kapsamlı ürün denetiminin (26.12.2026) yanıltıcı etiket bulguları. Hesap değişmez; yalnız ad, cümle ve bir tablo sütunu.
 *  YH-004 (G5-B03): «Dengesizlik maliyeti · EDT» resmî kalem adını (enerji dengesizlik tutarı) başka bir büyüklüğe veriyordu. Değer programa göre
 *  kayıptır (PTF'ye göre); EDT adı yalnız borç, alacak ve ikisinin farkı için geçer. Aylık tabloda «Net EDT (borç − alacak)» ayrı sütundur.
 *  YH-005, YH-008 ve G3-B01 aşağıda kendi başlıklarıyla. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
import { SAPMA_ETIKETI, SAPMA_NOTU } from "../../src/lib/modEtiketi.ts";
import { NET_EDT_AD, NET_EDT_BILGI, SAPMA_MALIYETI_AD, SAPMA_MALIYETI_BILGI, SAPMA_MALIYETI_KISA, netEdt } from "../../src/lib/uzlastirmaKalem.ts";

register("./ts-cozucu.mjs", import.meta.url);   // veriSahaHesap.ts uzantısız içe aktarır (faz1-veri-saha.test.ts ile aynı çözücü)
const { ADAY_TEMIZ, ADAY_VERI_YOK, adayBosMetni } = await import("../../src/features/santralim/veriSahaHesap.ts");

const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (yol: string) => readFileSync(kok + yol, "utf8");

test("YH-004: net EDT = EDT borç − EDT alacak; eksik kalemde değer uydurulmaz", () => {
  // Denetimdeki Kasım 2026 satırı (E13): borç 13.142.141, alacak 3.697.432 → 9.444.709; Finansal etki › Dönem sonucu aynı tutarı gösterir (E21, ±1 TL)
  assert.equal(netEdt(13_142_141, 3_697_432), 9_444_709);
  assert.equal(netEdt(100, 250), -150, "alacak büyükse net alacak eksi işaretle");
  assert.equal(netEdt(0, 0), 0);
  for (const [b, a] of [[null, 5], [5, null], [undefined, 5], [5, undefined], [NaN, 5], [5, NaN]] as const) assert.equal(netEdt(b, a), null);
});

test("YH-004: adlar — programa göre kayıp «EDT» adını taşımaz; EDT yalnız borç − alacak için", () => {
  assert.equal(SAPMA_MALIYETI_AD, "Programdan sapmanın maliyeti");
  assert.equal(NET_EDT_AD, "Net EDT (borç − alacak)");
  assert.doesNotMatch(SAPMA_MALIYETI_AD, /EDT/);
  assert.match(SAPMA_MALIYETI_BILGI, /PTF/); assert.match(SAPMA_MALIYETI_BILGI, /Enerji dengesizlik tutarı \(EDT\) değildir/);
  assert.match(SAPMA_MALIYETI_KISA, /EDT\) değildir/); assert.match(NET_EDT_BILGI, /EDT borç − EDT alacak/);
});

test("YH-004: Doğruluk › Uzlaştırma kalemleri — KPI, yükleme iskeleti ve aylık tablo aynı adı kullanır; «Net EDT» sütunu alacağın hemen yanında", () => {
  const s = oku("features/sayfalar/Dogruluk.tsx");
  assert.doesNotMatch(s, /· EDT/, "«· EDT» eki hiçbir etikette kalmadı");
  assert.doesNotMatch(s, /[Dd]engesizlik maliyeti/, "eski ad sayfada kalmadı (KPI, ipucu, alt satır, tablo, iskelet)");
  assert.match(s, /<BilgiliEtiket metin=\{SAPMA_MALIYETI_AD\} bilgi=\{SAPMA_MALIYETI_BILGI\} \/>/, "KPI etiketi ve ipucu sözlükten");
  assert.match(s, /<KpiIskeleti etiket=\{SAPMA_MALIYETI_AD\} alt=\{1\} \/>/, "yükleme iskeleti aynı ad");
  assert.match(s, /<th>EDT borç \(TL\)<\/th><th>EDT alacak \(TL\)<\/th><th title=\{NET_EDT_BILGI\}>\{NET_EDT_AD\} \(TL\)<\/th><th title=\{SAPMA_MALIYETI_KISA\}>\{SAPMA_MALIYETI_AD\} \(TL\)<\/th><th>KÜPST \(TL\)<\/th>/, "başlık sırası");
  assert.match(s, /<td>\{a\.edta_tl != null \? sayiTr\(a\.edta_tl\) : "—"\}<\/td><td>\{tlHucre\(netEdt\(a\.edtb_tl, a\.edta_tl\)\)\}<\/td>/, "hücre aynı satırın borç ve alacağından");
  assert.match(s, /\{ ad: "EDT alacak \(TL\)" \}, \{ ad: `\$\{NET_EDT_AD\} \(TL\)` \}, \{ ad: `\$\{SAPMA_MALIYETI_AD\} \(TL\)` \}/, "iskelet sütunları gerçek tabloyla aynı sırada");
});

/** YH-005 (pazar bulgusu K-TRM-B05): AFL = azami fiyat limiti (EPDK kurul kararıyla belirlenen üst fiyat sınırı); «aylık fiyat limiti» yanlış açılımdı. */
function kaynakDosyalari(dizin: string): string[] {
  return readdirSync(dizin, { withFileTypes: true }).flatMap((g) => g.isDirectory() ? kaynakDosyalari(dizin + g.name + "/") : /\.(ts|tsx)$/.test(g.name) ? [dizin + g.name] : []);
}

test("YH-005: «aylık fiyat limiti» web/src içinde hiçbir dosyada geçmez; Doğruluk AFL'yi «azami fiyat limiti» diye açar", () => {
  const ihlal = kaynakDosyalari(kok).filter((d) => /aylık fiyat limiti/i.test(readFileSync(d, "utf8"))).map((d) => d.slice(kok.length));
  assert.deepEqual(ihlal, []);
  const s = oku("features/sayfalar/Dogruluk.tsx");
  assert.match(s, /AFL azami fiyat limiti,/, "kısaltmalar satırı");
  assert.match(s, /Azami fiyat limiti AFL'nin uygulandığı saat: /, "geri test cümlesi");
  // dil bekçisi kalıbı tanır: aynı hata bir daha yazılırsa dil.test kırmızı
  assert.match(readFileSync(fileURLToPath(new URL("./dil.test.ts", import.meta.url)), "utf8"), /\[\/aylık fiyat limiti\/i, "azami fiyat limiti \(AFL\)"\]/);
});

/** YH-008 (G6-B01): Kalibrasyon sayfasındaki değer yıllık enerji hatası değil, kalibrasyon dönemindeki sistematik sapmadır; Santralim aynı değeri doğru adla gösterir. */
test("YH-008: «Yıllık enerji sapması» web/src içinde kalmadı; Kalibrasyon kartı ve iskeleti Santralim'le aynı sabiti kullanır", () => {
  const ihlal = kaynakDosyalari(kok).filter((d) => /Yıllık enerji sapması/i.test(readFileSync(d, "utf8"))).map((d) => d.slice(kok.length));
  assert.deepEqual(ihlal, []);
  const s = oku("features/sayfalar/Digerleri.tsx");
  assert.equal((s.match(/<Kart baslik=\{SAPMA_ETIKETI\} alt=\{SAPMA_NOTU\}>/g) ?? []).length, 2, "dolu kart ve yükleme iskeleti");
  assert.match(oku("features/santralim/Santralim.tsx"), /\{SAPMA_ETIKETI\} <small className="soluk">\(\{SAPMA_NOTU\}\)<\/small>/, "Santralim aynı sabit");
  assert.equal(SAPMA_ETIKETI, "Kalibrasyon dönemi sapması"); assert.match(SAPMA_NOTU, /örneklem içi/);
});

/** G3-B01: cihaz durumu örneği hiç yokken «arıza ya da alarm biti taşımıyor, örnekleme boşluğu yok» deniyordu; veri yokluğu sağlık kanıtı gibi okunuyordu. */
test("G3-B01: olay adayı boş durumu örnek sayısına bağlı — örnek yokken olumlu cümle kurulmaz", () => {
  assert.equal(adayBosMetni(0), ADAY_VERI_YOK);
  for (const n of [null, undefined, NaN, -1]) assert.equal(adayBosMetni(n), ADAY_VERI_YOK, `örnek sayısı ${n}: bilinmiyorsa da olumlu cümle yok`);
  assert.equal(adayBosMetni(1), ADAY_TEMIZ); assert.equal(adayBosMetni(288), ADAY_TEMIZ);
  assert.match(ADAY_VERI_YOK, /^Bu santralden cihaz durumu okunmuyor; olay adayı üretilemez\./);
  assert.doesNotMatch(ADAY_VERI_YOK, /taşımıyor|boşluğu yok|arıza yok|sağlıklı/);
  const s = oku("features/santralim/VeriSaha.tsx");
  assert.match(s, /\{adaylar\.adaylar\.length === 0 \? <p className="ui-ipucu">\{adayBosMetni\(adaylar\.n_ornek\)\}<\/p> : \(/, "cümle örnek sayısından");
  assert.doesNotMatch(s, /arıza ya da alarm biti taşımıyor/, "sabit olumlu cümle ekranda yazılı değil");
});
