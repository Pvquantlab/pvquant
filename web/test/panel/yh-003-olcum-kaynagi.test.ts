/** YH-003 (27.12.2026) — kapsamlı ürün denetimi G7-B03, G8-B02, X1-Y08, V2-Y02: gerçekleşen üretim serisinin ekrandaki adı.
 *
 *  Kural: seri, fiilî kaynağı SCADA değilken hiçbir ekranda «SCADA» diye adlandırılmaz. Ad sunucunun tek sözlüğünden gelir
 *  (kaynak_kod / kaynak_ad / kaynak_etiket); web kaynak adı gömmez; alan yoksa «ölçüm» yazar. Santral ayarının adı kaynaktan
 *  bağımsızdır («tesis ölçümü», ürün sahibi kararı). Korunanlar: «… SCADA değil» beyanı, Veri ve Saha defterindeki
 *  «SCADA» grubu, dosya yükleme yönergeleri, Tahminler'deki ön şart cümlesi, lisanssız tesisin SCADA bağlantı durumu. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { AYAR_ADI, OLCUM_ADI_YOK, ayarAdi, kaynakBilinir, olcumAdi, olcumAdiBas, olcumBeyani, olcumVerisi, scadaMi } from "../../src/lib/olcumKaynagi.ts";
import { tazelikDurumu } from "../../src/lib/durum.ts";

const kok = fileURLToPath(new URL("../../src/", import.meta.url));
const oku = (yol: string) => readFileSync(kok + yol, "utf8");
const sunucu = (yol: string) => readFileSync(fileURLToPath(new URL("../../../" + yol, import.meta.url)), "utf8");

const BEYAN_EPIAS = "EPİAŞ Şeffaflık gerçekleşen üretim (kamuya açık; uzlaştırmaya esas; SCADA değil)";
const EPIAS = { kaynak_kod: "epias", kaynak_ad: "EPİAŞ Şeffaflık", kaynak_etiket: BEYAN_EPIAS };
const SCADA = { kaynak_kod: "scada", kaynak_ad: "SCADA", kaynak_etiket: "SCADA (tesis ölçümü; uzlaştırmaya esas sayaç değil)" };
const YOK = { kaynak_kod: "yok", kaynak_ad: "ölçüm yok", kaynak_etiket: "ölçüm yok" };

test("ad sunucudan: EPİAŞ kaynaklı seride «SCADA» yazmaz; SCADA kaynaklıda yazar", () => {
  assert.equal(olcumAdi(EPIAS), "EPİAŞ Şeffaflık"); assert.equal(olcumAdiBas(EPIAS), "EPİAŞ Şeffaflık"); assert.equal(olcumVerisi(EPIAS), "EPİAŞ Şeffaflık verisi");
  assert.equal(olcumBeyani(EPIAS), BEYAN_EPIAS, "veri kaynağı satırı beyanı aynen basar");
  assert.equal(scadaMi(EPIAS), false);
  for (const f of [olcumAdi, olcumAdiBas, olcumVerisi]) assert.doesNotMatch(f(EPIAS), /SCADA/);
  assert.equal(olcumAdi(SCADA), "SCADA"); assert.equal(olcumVerisi(SCADA), "SCADA verisi"); assert.equal(scadaMi(SCADA), true);
  assert.equal(olcumAdi({ kaynak_kod: "karisik", kaynak_ad: "sayaç dosyası + EPİAŞ Şeffaflık" }), "sayaç dosyası + EPİAŞ Şeffaflık", "yeni kod gelirse ad yine sunucudan");
});

test("alan yoksa (eski sunucu, sayım düştü, ölçüm yok) kaynak uydurulmaz: «ölçüm»", () => {
  for (const k of [undefined, null, {}, YOK, { kaynak_kod: "scada" }, { kaynak_ad: "SCADA" }, { kaynak_kod: "scada", kaynak_ad: "  " }, { kaynak_kod: "", kaynak_ad: "SCADA" }]) {
    assert.equal(kaynakBilinir(k), false); assert.equal(olcumAdi(k), OLCUM_ADI_YOK); assert.equal(olcumAdiBas(k), "Ölçüm"); assert.equal(olcumVerisi(k), "ölçüm"); assert.equal(olcumBeyani(k), "ölçüm");
    assert.equal(scadaMi(k), k === undefined || k === null ? false : k.kaynak_kod === "scada");
  }
  assert.equal(OLCUM_ADI_YOK, "ölçüm");
});

test("santral ayarının adı kaynaktan bağımsız: «tesis ölçümü»; sunucu adı varsa o", () => {
  assert.deepEqual(AYAR_ADI, { scada: "tesis ölçümü", sayac: "sayaç" });
  assert.equal(ayarAdi("scada"), "tesis ölçümü"); assert.equal(ayarAdi("sayac"), "sayaç"); assert.equal(ayarAdi(null), "tesis ölçümü"); assert.equal(ayarAdi("bilinmeyen"), "tesis ölçümü");
  assert.equal(ayarAdi("scada", [{ kod: "scada", ad: "tesis ölçümü" }, { kod: "sayac", ad: "sayaç verisi (yüklü saatlerde; kalan saatlerde tesis ölçümü)" }]), "tesis ölçümü");
  assert.equal(ayarAdi("sayac", [{ kod: "sayac", ad: "sayaç verisi (yüklü saatlerde; kalan saatlerde tesis ölçümü)" }]), "sayaç verisi (yüklü saatlerde; kalan saatlerde tesis ölçümü)");
  assert.equal(ayarAdi("scada", [{ kod: "scada" }]), "tesis ölçümü", "eski sunucu: seçenek adı yok");
  for (const v of Object.values(AYAR_ADI)) assert.doesNotMatch(v, /SCADA/);
});

test("üst şerit: ölçüm yokken kaynak adı yazılmaz", () => {
  const d = tazelikDurumu({ son_scada: null, kesinti_gun: null });
  assert.equal(d.kod, "yok"); assert.equal(d.metin, "Ölçüm verisi henüz yüklenmedi");
  assert.match(oku("shell/Kabuk.tsx"), /\? "Ölçüm verisi henüz yüklenmedi"/);
});

/** Yorumlar atılır; kalan kodda «SCADA» yalnız izinli (korunan ya da SCADA'ya koşullu) ifadelerde geçebilir. */
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
const EKRANLAR: Record<string, string[]> = {
  "features/sayfalar/Mutabakat.tsx": ['scadaMi(uk) ? "SCADA brüt üretimdir, EPİAŞ uzlaştırmaya esas sayaç verisi (UEVM) değildir; sayaç net veriştir. "'],
  "features/sayfalar/Sayac.tsx": ['scada_dosya: "SCADA dosyası"', 'olcumScada ? "SCADA brüt AC üretim, sayaç" : "Sayaç"', '<b>SCADA bağlantı durumu:</b>', 'baslik="SCADA bağlantı durumu"', '"SCADA bağlantısı zorunlu"',
    "PVQuant şebeke işletmecisinin SCADA'sına bağlı değildir. PVQuant'taki SCADA dosyası tazeliği ayrı bir göstergedir.",
    'olcumScada ? "SCADA ya da inverter santralin ürettiği brüt enerjiyi, sayaç şebekeye verilen net enerjiyi ölçer." : "Sayaç şebekeye verilen net enerjiyi ölçer."'],
  "features/sayfalar/Aylik.tsx": [],
  "features/santralim/Santralim.tsx": ["Bugünün SCADA verisini yükle", 'title="SCADA ya da sayaç dosyasını kaç günde bir yüklediğiniz (1–90).', "<b>Dosya yükleme sıklığı:</b> SCADA ya da sayaç dosyasını kaç günde bir yüklediğiniz."],
  "grafik/k2/SurekliGrafik.tsx": [],
  "grafik/k2/saf/okuma.ts": [],
  "shell/Kabuk.tsx": ["Tahmin, SCADA verisi yüklenmeden fiziksel modelle başlar."],
  "lib/durum.ts": [],
  "lib/olcumKaynagi.ts": [],
  "features/sayfalar/finans/FemUst.tsx": [],
  "features/sayfalar/finans/MutabakatSekmesi.tsx": [],
  "features/sayfalar/finans/DonemSonucu.tsx": [],
  "features/sayfalar/FinansalEtki.tsx": [],
};

test("ekranlar seriyi sabit «SCADA» diye adlandırmaz (izinli ifadeler dışında sözcük geçmez)", () => {
  for (const [dosya, izinli] of Object.entries(EKRANLAR)) {
    let k = yorumsuz(oku(dosya));
    for (const ifade of izinli) { assert.ok(k.includes(ifade), `${dosya}: korunan ifade yerinde — ${ifade}`); k = k.split(ifade).join(""); }
    const kalan = k.split("\n").filter((s) => /SCADA/.test(s)).map((s) => s.trim().slice(0, 160));
    assert.deepEqual(kalan, [], `${dosya}: seri adı sabit yazılmış`);
  }
});

test("ekranlar adı yardımcıdan okur", () => {
  const ay = oku("features/sayfalar/Aylik.tsx");
  assert.match(ay, /<Kart baslik=\{`Gerçekleşen üretim — son 12 ay \(\$\{olcumAdi\(o\.saglik\.olcum_kaynagi\)\}\)`\}>/);
  assert.equal((ay.match(/<Kart baslik="Gerçekleşen üretim — son 12 ay">/g) ?? []).length, 2, "yüklenirken kaynak adı yazılmaz");
  const snt = oku("features/santralim/Santralim.tsx");
  assert.match(snt, /<span className="snt-durum-o"><b>\{olcumAdiBas\(s\.olcum_kaynagi\)\}<\/b>/);
  assert.match(snt, /const olcumAdi = veriTuru === "canli" \? olcumVerisi\(s\.olcum_kaynagi\) : \(OLCUM_ADI\[veriTuru \?\? ""\] \?\? "ölçüm"\);/);
  assert.match(snt, /<span className="kunye-not">Ölçüm verisi henüz yüklenmedi<\/span>/);
  const mut = oku("features/sayfalar/Mutabakat.tsx");
  assert.match(mut, /: <>\{olcumBeyani\(uk\)\}, \{sayiTr\(m\.pvquant\.saat\)\} saat/, "E20: girdi satırı fiilî kaynağı gösterir");
  assert.match(mut, /üretim: santral ayarı — \{ayarAdi\(o\.uretim_ayari\)\}<\/option>/);
  assert.match(mut, /`üretim: \$\{ayarAdi\(k\.uretim\)\}`/);
  const say = oku("features/sayfalar/Sayac.tsx");
  assert.match(say, /const ad = olcumAdi\(f\.olcum_kaynagi\); const adBas = olcumAdiBas\(f\.olcum_kaynagi\); const olcumScada = scadaMi\(f\.olcum_kaynagi\);/);
  assert.match(say, /<Kart baslik=\{`Sayaç ve \$\{ad\} üretim karşılaştırması`\}/); assert.match(say, />\{adBas\} \(kWh\)<\/th>/);
  assert.match(oku("features/sayfalar/finans/FemUst.tsx"), /scada: "Tesis ölçümü \(geçici\)"/);
  assert.match(oku("features/sayfalar/FinansalEtki.tsx"), /<td style=\{sol\}>\{ayarAdi\(s\.uretim_girdisi\)\}<\/td>/);
  const ms = oku("features/sayfalar/finans/MutabakatSekmesi.tsx");
  assert.equal((ms.match(/santral ayarı: \{u\.gerceklesen\.ayar_ad \?\? ayarAdi\(u\.gerceklesen\.secim\)\}/g) ?? []).length, 2);
  assert.doesNotMatch(ms, /secim_etiket|ayar_etiketi/, "ayarın rapor etiketi («SCADA ölçümü») ekrana basılmaz");
  for (const d of ["grafik/k2/SurekliGrafik.tsx", "grafik/k2/saf/okuma.ts"]) assert.match(oku(d), /bugün veri gelmedi/);
  assert.match(oku("features/sayfalar/Digerleri.tsx"), /: "dönemde ölçüm yok"\} \/>/);
});

test("istemci ve türler: fiilî kaynak özetten taşınır, uydurulmaz", () => {
  const t = oku("api/types.ts"), c = oku("api/client.ts");
  assert.match(t, /export interface OlcumKaynagi \{ kaynak_kod\?: string \| null; kaynak_ad\?: string \| null; kaynak_etiket\?: string \| null;/);   // YH-011: + kaynak_ritim
  assert.match(t, /olcum_kaynagi\?: OlcumKaynagi \| null \};\n\}/); assert.match(t, /export interface UretimKaynak extends OlcumKaynagi \{/);
  assert.match(c, /olcum_kaynagi: g\.saglik\.olcum_kaynagi \?\? null \}/);
});

test("korunanlar yerinde: beyan, defter grubu, yükleme yönergeleri, ön şart cümlesi", () => {
  assert.match(oku("features/santralim/kokpitHesap.ts"), /GRUP_ADI: Record<DefterSatiri\["grup"\], string> = \{ scada: "SCADA", epias: "EPİAŞ \/ Uzlaştırma", sayac: "Sayaç \/ İnvertör" \}/);
  const dg = oku("features/sayfalar/Digerleri.tsx");
  assert.match(dg, /SCADA dosyası yüklenmeyen lisanslı santralda gerçekleşen üretim, EPİAŞ Şeffaflık Platformu'ndan saatlik olarak alınır/); assert.match(dg, /Yüklenen SCADA her zaman önceliklidir\./);
  assert.match(oku("features/sayfalar/Tahminler.tsx"), /yalnız canlı SCADA bağlantısı olan santrallerde çalışır\./);
  assert.match(oku("features/santralim/VeriSaha.tsx"), /Henüz veri gelmedi: SCADA dosyası yükleyin ya da lisanslı tesiste EPİAŞ Şeffaflık santral kimliğini girin\./);
});

test("sunucu sözlüğü: beyan metni ve örnek kip aynı sözlükten", () => {
  const ou = sunucu("src/pvquant/services/olcum_uygunluk_service.py");
  assert.ok(ou.includes(`"epias": ("EPİAŞ Şeffaflık", "${BEYAN_EPIAS}")`), "«… SCADA değil» beyanı bayt bayt");
  assert.ok(ou.includes(`"scada": ("SCADA", "${SCADA.kaynak_etiket}")`));
  assert.ok(sunucu("src/pvquant/services/dengesizlik_service.py").includes('AYAR_ADI = {"scada": "tesis ölçümü", "sayac": "sayaç verisi (yüklü saatlerde; kalan saatlerde tesis ölçümü)"}'));
  const or = oku("api/ornek.ts");
  assert.ok(or.includes(`olcum_kaynagi: { kaynak_kod: "scada", kaynak_ad: "SCADA", kaynak_etiket: "${SCADA.kaynak_etiket}" }`));
  assert.ok(or.includes('kaynak_ad: "SCADA", ayar_ad: "tesis ölçümü"'));
});
