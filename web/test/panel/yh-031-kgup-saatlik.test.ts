// YH-031 (29.12.2026): KGÜP sayfasında 24 saatlik program tablosu ve grafiği, Genel bakışla aynı uçtan adım hattı, öne alınmış beyan yükleme.
// Saf kurallar lib/kgupProgram.ts'te; sayfa yalnız çizer. Hesap yok: sayılar `/kgup` yanıtından, adım durumları `/genel-bakis` yanıtından.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const { programSaatleri, grafikOlcegi, grafikNotu, adimSatirlari, pencereNotu, ayniTeslimGunu, saatAdi, seviyeAdi, ADIM_AD, ADIM_SIRASI } = await import("../../src/lib/kgupProgram.ts");

const sayi = (v: number, hane = 0) => v.toLocaleString("tr-TR", { minimumFractionDigits: hane, maximumFractionDigits: hane });
const gun = (carpan: number, eak = 12) => ({ satirlar: Array.from({ length: 24 }, (_, h) => ({ saat: h, kgup_mwh: h >= 7 && h <= 17 ? +(carpan * (6 - Math.abs(12 - h))).toFixed(3) : 0, eak_mwh: eak, eak_mw: eak })) });

test("YH-031: saat satırları — 24 satır, saat sırası, P50 ayrı seri, sınır işareti; eksik P50 sıfır yazılmaz", () => {
  const secili = { ...gun(0.62), kirpmalar: [{ saat: 12, ham_mw: 9, sinir_mw: 8, neden: "eak" }] };
  const s = programSaatleri({ ...secili, satirlar: [...secili.satirlar].reverse() }, gun(1));
  assert.equal(s.length, 24);
  assert.deepEqual(s.map((x) => x.saat), Array.from({ length: 24 }, (_, h) => h), "saat sırası yanıttaki sıradan bağımsız");
  assert.equal(s[12].secili_mwh, 3.72); assert.equal(s[12].p50_mwh, 6); assert.equal(s[12].eak_mw, 12);
  assert.equal(s[12].sinir, true); assert.equal(s[11].sinir, false);
  assert.equal(s[0].secili_mwh, 0, "gece saati yanıtta 0 ise 0 (dosyadaki değer)");
  // P50 yanıtı yok ya da kısmi: o saat null kalır
  assert.ok(programSaatleri(secili).every((x) => x.p50_mwh === null));
  const kismi = programSaatleri(secili, { satirlar: gun(1).satirlar.slice(0, 10) });
  assert.equal(kismi[5].p50_mwh, 0); assert.equal(kismi[15].p50_mwh, null);
  // eski yanıt: yalnız eak_mwh alanı (aynı değer, MW)
  assert.equal(programSaatleri({ satirlar: [{ saat: 3, kgup_mwh: 1, eak_mwh: 7 }] })[0].eak_mw, 7);
  assert.equal(saatAdi(7), "07:00"); assert.equal(seviyeAdi("p10"), "P10");
});

test("YH-031: grafik ölçeği — EAK tavanı seriye yakınsa eksende, değilse çizilmez ve açıklamada yazılır", () => {
  const yakin = grafikOlcegi(programSaatleri(gun(1, 8)));            // tepe 6 MWh, EAK 8 MW
  assert.deepEqual(yakin, { tavan: 10, eakGorunur: true, enYuksekEak: 8 });
  const uzak = grafikOlcegi(programSaatleri(gun(1, 200)));           // kış günü: EAK tepenin iki katından büyük
  assert.deepEqual(uzak, { tavan: 10, eakGorunur: false, enYuksekEak: 200 });
  const sinirda = grafikOlcegi(programSaatleri(gun(1, 12)));         // tam iki kat: eksende
  assert.equal(sinirda.eakGorunur, true); assert.equal(sinirda.tavan, 20);
  // seçili seviye P50'den küçükse eksen P50'yi de taşır
  assert.equal(grafikOlcegi(programSaatleri(gun(0.5, 100), gun(4))).tavan, 50);
  // boş ya da sıfır gün: tavan 1, EAK çizilmez
  assert.deepEqual(grafikOlcegi(programSaatleri({ satirlar: gun(0, 12).satirlar })), { tavan: 1, eakGorunur: false, enYuksekEak: 12 });
  assert.deepEqual(grafikOlcegi([]), { tavan: 1, eakGorunur: false, enYuksekEak: null });
  // not, lejantın söylemediğini söyler (seri adı ve birim yinelenmez)
  assert.equal(grafikNotu(yakin, sayi), "EAK tavanı: verilebilecek en yüksek güç (MW); saatlik programda 1 MW × 1 saat = 1 MWh olduğundan aynı eksende okunur. Saatler Türkiye saati.");
  assert.equal(grafikNotu(uzak, sayi), "EAK tavanı 200,00 MW grafiğin üstünde kaldığı için çizilmedi. Saatler Türkiye saati.");
  assert.equal(grafikNotu({ eakGorunur: false, enYuksekEak: null }, sayi), "Saatler Türkiye saati.");
});

test("YH-031: adım hattı — dört adım, ad ve not kuralı Genel bakışla aynı; adım yoksa boş", () => {
  const A = (durum: string, neden: string, ek = {}) => ({ durum, etiket: durum === "saglikli" ? "Sağlıklı" : "Veri bekleniyor", neden, ...ek });
  const program = { adimlar: { tahmin: A("saglikli", "kesim öncesi tahmin var", { en_yeni_kayit: "2026-10-24T03:12:00Z" }), hazirlik: A("saglikli", "dosya indirildi (sürüm 2)", { surum: 2 }),
    bildirim: A("veri_bekleniyor", "bildirim beyanı yok"), kabul: A("dogrulanamadi", "TEİAŞ teyidi PVQuant'tan doğrulanamaz") }, pencere: { durum: "pencere_acik", dakika_kaldi: 42 } };
  const bicim = { sayi: (v: number) => sayi(v), saat: (iso: string) => `S(${iso.slice(11, 16)})` };
  const s = adimSatirlari(program, bicim);
  assert.deepEqual(s.map((x) => [x.no, x.kod, x.ad]), [[1, "tahmin", "Tahmin"], [2, "hazirlik", "Program dosyası"], [3, "bildirim", "Bildirim beyanı"], [4, "kabul", "TEİAŞ teyidi"]]);
  assert.deepEqual(s[0].notlar, ["kesim öncesi tahmin var"]);
  assert.deepEqual(s[1].notlar, ["dosya indirildi (sürüm 2)"], "YH-032: sürüm ayrı satır değil, adımın nedeni söyler");
  assert.deepEqual(s[2].notlar, ["bildirim beyanı yok", "bildirim saati açık, 42 dk kaldı"]);
  assert.deepEqual(s[3].notlar, [], "kabul adımının nedeni sayfa notunda; burada yinelenmez");
  assert.equal(s[3].durum, "dogrulanamadi");
  const yuklu = adimSatirlari({ ...program, adimlar: { ...program.adimlar, bildirim: A("saglikli", "bildirildiği beyan edildi (müşteri dosyası)", { en_yeni_kayit: "2026-10-24T13:02:00Z" }) }, pencere: { durum: "gecikti" } }, bicim);
  assert.deepEqual(yuklu[2].notlar, ["müşteri dosyası · S(13:02)", "bildirim saati geçti"]);
  assert.deepEqual(adimSatirlari({ adimlar: null, pencere: null }, bicim), []);
  assert.deepEqual(adimSatirlari(null, bicim), []);
  assert.equal(pencereNotu({ durum: "erken" }, sayi), "bildirim saati henüz açılmadı"); assert.equal(pencereNotu(null, sayi), null);
  assert.equal(ayniTeslimGunu("2026-10-25", "2026-10-25"), true); assert.equal(ayniTeslimGunu("2026-10-25", "2026-10-26"), false); assert.equal(ayniTeslimGunu("2026-10-25", null), false);
  // adlar Genel bakıştaki sözlükle birebir (iki sayfa aynı adı yazar)
  const gb = oku("../../src/features/genel/GenelBakis.tsx");
  for (const k of ADIM_SIRASI) assert.ok(gb.includes(`${k}: "${ADIM_AD[k]}"`), `Genel bakış ADIM_AD.${k} = «${ADIM_AD[k]}»`);
});

test("YH-031: sayfa — adım hattı Genel bakış ucundan, grafik + 24 satır tablo, beyan yükleme öne alındı", () => {
  const k = oku("../../src/features/sayfalar/Kgup.tsx");
  // adım hattı: durum hesaplanmaz, `/genel-bakis` yanıtının yarin.program alanı; yalnız aynı teslim gününde
  assert.match(k, /api\.genelBakis\(plantId\)\.then\(/);
  assert.match(k, /const zincir = kgup && gb && ayniTeslimGunu\(kgup\.gun, gb\.yarin\.donem\) \? gb\.yarin : null;\s*const adimlar = zincir \? adimSatirlari\(zincir\.program,/);
  assert.match(k, /\{adimlar\.length > 0 && <div className="ui kgup-hat"><AdimHatti aria-label="Yarının programı: adımlar"/);
  // grafik ve tablo: aynı önizleme yanıtı; P50 yalnız seçili seviye P50 değilken ayrı seri
  assert.match(k, /<SaatlikGrafik kgup=\{kgup\} p50=\{kgupKantil === "p50" \? null : kgupP50\} bekliyor=\{kgupBekliyor\} \/>/);
  assert.match(k, /<SaatlikTablo kgup=\{kgup\} p50=\{kgupKantil === "p50" \? null : kgupP50\} \/>/);
  assert.match(k, /if \(kgupKantil !== "p50"\) api\.kgupOnizleme\(plantId, undefined, "p50"\)/);
  assert.match(k, /<details className="aciklama genis" open>\s*<summary>Saatlik program tablosu/);
  assert.match(k, /<th scope="col">Saat<\/th><th scope="col">Program · \{seviyeAdi\(kgup\.kantil\)\} \(MWh\)<\/th>/);
  assert.match(k, /<th scope="row">Toplam<\/th><td>\{sayiTr\(kgup\.toplam_mwh, 3\)\}<\/td>/, "toplam, özetteki büyük sayıyla aynı alandan");
  assert.match(k, /\{p50Tam && <td>\{p50 \? sayiTr\(p50\.toplam_mwh, 3\) : "—"\}<\/td>\}/, "P50 toplamı da yanıtın toplam alanından; satırlar burada toplanmaz");
  // sıra: özet → adım hattı → grafik → düğmeler → tablo
  const sira = ['className="program-ozet"', 'className="ui kgup-hat"', "<SaatlikGrafik kgup", '<div className="dugme-grubu">', "<SaatlikTablo kgup"].map((x) => k.indexOf(x));
  assert.ok(sira.every((x, i) => x > 0 && (i === 0 || x > sira[i - 1])), `sıra: ${sira.join(" < ")}`);
  // beyan yükleme: düğme kümesinde, rol kapısı içinde; kapalı satırın içinde değil
  const kume = k.slice(k.indexOf('<div className="dugme-grubu">'), k.indexOf("Toplayıcı / DSG"));
  assert.match(kume, /<div className="etiket-ust">Bildirim beyanı<\/div>\s*<RolAlani yazabilir=\{yaz\}>\s*<label className="girdi-etiket">Bildirilen dosya/);
  const kiyas = k.slice(k.indexOf("<summary>Bildirilen KGÜP ile kıyas</summary>"), k.indexOf("<summary>Bildirim dosyası biçimi"));
  assert.doesNotMatch(kiyas, /type="file"/, "kıyas satırında ikinci yükleme alanı yok");
  assert.equal((k.match(/bildirilenYukle\(kgup\.gun, f\)/g) ?? []).length, 1, "tek yükleme alanı");
  assert.match(k, /setKiyas\(r\.kiyas\); setKiyasAcik\(true\);/, "yükleme sonrası kıyas satırı açılır");
  // grafik dili: jeton sınıfları; ham renk yok
  const css = oku("../../src/index.css"); const blok = css.slice(css.indexOf("/* YH-031 (29.12.2026)"), css.indexOf(".kgup-ornek.eak"));
  assert.doesNotMatch(blok, /#[0-9a-fA-F]{3,8}\b|rgba?\(/, "KGÜP grafik stilinde ham renk yok");
  assert.match(css, /\.kgup-izgara \{ stroke: var\(--chart-grid\)/); assert.match(css, /\.kgup-taban \{ stroke: var\(--chart-baseline\)/);
});
