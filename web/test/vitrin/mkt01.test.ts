// MKT01 (24.12.2026) — pazarlama sayfası ve giriş ekranı revizyonunun bekçileri: iddia temizliği (silme / denetim izi, 2027
// «Ön hesap», otomatik gönderim yok, portföy bildirimi vaadi yok), eylem sözlüğü, düğme halesinin kalkması, üç renk paleti,
// 2×2 form, dar açılır menü. v2 (ürün sahibi kararı): on dört PNG levha ve Levha bileşeni YERİNDE, koyu teknik şema katmanı
// (Sema.tsx) YOK, «Toplayıcı ve DSG» görselsiz ve rozetli üç sütun. v3: sakin ölçek (başlık tavanı, bölüm dolgusu, kart
// geometrisi, basık levha tepsileri) ve «Toplayıcı ve DSG» bölüm başında onay imli çıktı listesi. Kaynak metni okunur.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { CAGRI, CAGRI_KISA } from "../../src/features/vitrin/eylem.ts";
import { ROLLER, olcekCoz } from "../../src/features/vitrin/basvuruAlan.ts";
import { SAYIM_TARIHI, TEST_MOTOR, TEST_ARAYUZ, ALARM_VARSAYILAN, ALARM_SECILEBILIR, KURAL_SICILI_KAYDI } from "../../src/features/vitrin/rakamlar.ts";
import { KVKK } from "../../src/features/vitrin/yontem-metni.ts";

const KOK = new URL("../../src/features/vitrin/", import.meta.url);
const oku = (ad: string) => readFileSync(new URL(ad, KOK), "utf8");
const yorumsuz = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
const kaynaklar = readdirSync(KOK).filter((a) => /\.(tsx|ts)$/.test(a));
const giris = readFileSync(new URL("../../src/features/giris/Giris.tsx", import.meta.url), "utf8");
const css = oku("vitrin.css");
const katman = css.slice(css.lastIndexOf("/*", css.indexOf("MKT01 KATMANI")));

test("silme sözü denetim iziyle çelişmez: dört yüzeyde «dilediğiniz an silersiniz» yok, saklama çerçevesi var", () => {
  for (const [ad, metin] of [...kaynaklar.map((k) => [k, yorumsuz(oku(k))] as const), ["Giris.tsx", yorumsuz(giris)] as const])
    assert.doesNotMatch(metin, /silersiniz|silebilirsiniz|ya da siler/i, ad);
  assert.match(oku("Altbilgi.tsx"), /veritabanı düzeyinde yalıtılır, izniniz olmadan paylaşılmaz, dilediğiniz an dışa aktarılır/);
  assert.match(oku("Altbilgi.tsx"), /silme talebi saklama ve denetim ilkeleri çerçevesinde işlenir/);
  assert.match(oku("AcikKarne.tsx"), /veritabanı düzeyinde yalıtılır, izniniz olmadan paylaşılmaz ve dilediğiniz an dışa aktarılır/);
  assert.match(oku("Sss.tsx"), /Denetim izi değiştirilemez ve silinemez; hesap kapatmada silme talebiniz yasal saklama ve denetim ilkeleri çerçevesinde işlenir/);
  assert.match(giris.replace(/\s+/g, " "), /Hesap kapatmada silme talebi saklama ve denetim ilkeleri çerçevesinde işlenir/);
});

test("eylem sözlüğü: tek ad, üst çubukta uzun ve kısa biçim; eski ad hiçbir yüzeyde yok", () => {
  assert.equal(CAGRI, "Pilot ve demo talep et");
  assert.equal(CAGRI_KISA, "Pilot talep et");
  for (const ad of ["UstCubuk.tsx", "Hero.tsx", "AcikKarne.tsx", "ToplayiciDsg.tsx", "Basvuru.tsx", "Altbilgi.tsx", "Yontem.tsx"])
    assert.match(oku(ad), /from "\.\/eylem"/, `${ad} çağrı adını sözlükten almıyor`);
  assert.match(oku("UstCubuk.tsx"), /<span className="vt-cagri__uzun">\{CAGRI\}<\/span><span className="vt-cagri__kisa">\{CAGRI_KISA\}<\/span>/);
  assert.match(katman, /\.vt \.vt-cagri__kisa \{ display: none; \}/);
  assert.match(katman, /\.vt \.vt-ust__eylem \.vt-cagri__uzun \{ display: none; \}\n\s*\.vt \.vt-ust__eylem \.vt-cagri__kisa \{ display: inline; \}/);
  for (const k of kaynaklar) assert.doesNotMatch(oku(k), /Karnenizi başlatın|Karnemi başlat/, k);
});

test("kaldırılan iddialar geri dönmez: örnek dosyadan biçim öğrenme, 15 dk dilim, gerçek fiyat akışıyla önerilen seviye, iç not dili", () => {
  for (const k of kaynaklar) {
    const m = yorumsuz(oku(k));
    assert.doesNotMatch(m, /örnek dosyanızdan öğrenilir/, k);
    assert.doesNotMatch(m, /15 dk dilim/, k);
    assert.doesNotMatch(m, /gerçek fiyat akışıyla/, k);
    assert.doesNotMatch(m, /görünür e-posta yok|beş cümle, altbilgide|Bütün santralleriniz tek tabloda/, k);
  }
  assert.match(oku("IsIzgarasi.tsx"), /saatlik TPYS şablonu \(KGÜP\/EAK CSV\); 15 dakikalık iç hazırlık verisi ayrı/);
  assert.match(oku("IsIzgarasi.tsx"), /iyimser–kötümser üretim aralığı ve yürürlükteki kuralla uzlaştırma etkisi/);
  assert.match(oku("UstCubuk.tsx"), /UEVÇB bazlı KGÜP\/EAK CSV, birleşik çalışma XLSX, üye dağılım ve uzlaştırma belgesi kıyası/);
  assert.match(oku("UstCubuk.tsx"), /DSG, toplayıcı ve analitik portföyler; izinli veri paylaşımı, toplu program ve üye dağılımı/);
});

test("2027: kural dayanağı ve «Ön hesap» etiketi panel sözleşmesiyle aynı sözcüklerle", () => {
  const etiket = /export const ON_HESAP_ETIKETI = "([^"]+)";/.exec(readFileSync(new URL("../../src/lib/onHesap.ts", import.meta.url), "utf8"))?.[1];
  assert.equal(etiket, "Ön hesap — kurum teyidi bekliyor");
  for (const ad of ["IsIzgarasi.tsx", "TurkiyePiyasasi.tsx", "Sss.tsx"]) assert.ok(oku(ad).includes(etiket), `${ad}: etiket yok`);
  for (const ad of ["IsIzgarasi.tsx", "TurkiyePiyasasi.tsx", "Sss.tsx"]) assert.match(oku(ad), /Karar 15046/, ad);
  for (const ad of ["TurkiyePiyasasi.tsx", "Sss.tsx"]) {
    assert.match(oku(ad), /%4,9/, ad);
    assert.match(oku(ad), /DUY geçici madde 40 uyarınca 1 Ocak 2028'den önce başlamaz/, ad);
  }
  assert.match(oku("Sss.tsx"), /kesin toplama, rapor toplamına ya da üye payına katılmaz/);
});

test("vaat sınırı: piyasa sistemine otomatik gönderim yok, resmî faturanın yerine geçmez, portföy bildirimi kurumsal talep üzerine", () => {
  for (const ad of ["DortAdim.tsx", "ToplayiciDsg.tsx", "TurkiyePiyasasi.tsx"]) assert.match(oku(ad), /otomatik gönderim yapmaz/, ad);
  assert.match(oku("Sss.tsx"), /otomatik gönderim yapılmaz/);
  assert.match(oku("Sss.tsx"), /resmî uzlaştırma bildiriminin ve faturanın yerine geçmez/);
  assert.match(oku("ToplayiciDsg.tsx"), /resmî fatura ve uzlaştırma sonucunun yerine geçmez/);
  for (const ad of ["ToplayiciDsg.tsx", "TurkiyePiyasasi.tsx", "Sss.tsx"]) assert.match(oku(ad), /kurumsal talep üzerine devreye alınır/, ad);
  // portföy bildirimi ya da webhook «açık / canlı / hazır» diye sunulmaz
  for (const k of kaynaklar) assert.doesNotMatch(yorumsuz(oku(k)), /portföy (bildirim|webhook)[^.]{0,40}(canlıda|aktif|hazırdır)/i, k);
});

// v2: görsel katman ürün sahibi kararıyla tabandaki hâline döndü. Dosya adları ve boyutları sabitlenir (levhalar bayt bayt
// korunur: yeniden sıkıştırılmış ya da değiştirilmiş bir dosya bu savı düşürür).
const LEVHALAR: Record<string, number> = {
  "adim-aralik.png": 179800, "adim-fizik.png": 454374, "adim-karne.png": 268631, "adim-ogrenen.png": 438371,
  "is-finansman.png": 450970, "is-nobet.png": 262099, "is-teslim.png": 273447, "is-ticaret.png": 197798,
  "tl-alarm.png": 281441, "tl-aralik.png": 297555, "tl-sablon.png": 502751, "tl-sahne.png": 304635, "tl-sapma.png": 327130, "tl-teslim.png": 377107,
};

test("görsel katman: on dört PNG levha ve Levha bileşeni yerinde; koyu teknik şema katmanı (Sema.tsx) yok", () => {
  const varlik = new URL("varlik/", KOK);
  assert.deepEqual(readdirSync(varlik).filter((a) => /\.png$/i.test(a)).sort(), Object.keys(LEVHALAR).sort());
  for (const [ad, boy] of Object.entries(LEVHALAR)) assert.equal(statSync(new URL(ad, varlik)).size, boy, `${ad}: boyut değişmiş`);
  assert.equal(existsSync(new URL("Levha.tsx", KOK)), true);
  assert.equal(existsSync(new URL("Sema.tsx", KOK)), false);
  for (const [ad, adet] of [["DortAdim.tsx", 4], ["IsIzgarasi.tsx", 4], ["TurkiyePiyasasi.tsx", 6]] as const) {
    const m = oku(ad);
    const icerilen = [...m.matchAll(/^import \w+ from "\.\/varlik\/([\w-]+\.png)";$/gm)].map((x) => x[1]);
    assert.equal(icerilen.length, adet, `${ad}: levha adedi`);
    for (const p of icerilen) assert.ok(p in LEVHALAR, `${ad}: ${p} bilinen levha değil`);
    assert.match(m, /import \{ Levha \} from "\.\/Levha";/, ad);
    assert.match(m, /<Levha src=\{/, ad);
    assert.doesNotMatch(m, /<img/, `${ad}: görsel yalnız Levha üzerinden yüklenir`);
  }
  // on dört levhanın her biri tam bir bölümde kullanılır
  const kullanilan = ["DortAdim.tsx", "IsIzgarasi.tsx", "TurkiyePiyasasi.tsx"].flatMap((ad) => [...oku(ad).matchAll(/"\.\/varlik\/([\w-]+\.png)"/g)].map((x) => x[1]));
  assert.deepEqual([...kullanilan].sort(), Object.keys(LEVHALAR).sort());
  // şema katmanından hiçbir iz kalmadı (bileşen, sınıf, jeton)
  for (const ad of kaynaklar) assert.doesNotMatch(oku(ad), /from "\.\/Sema"|<Sema\w|vt-sm|--sema/, ad);
  assert.doesNotMatch(css, /vt-sm|--sema|vt-sm-gercek/, "şema kuralları stil dosyasında kalmadı");
  // levha ölçek kuralları ve WebKit genişlik güvencesi yerinde (ayrıntılı savlar hiz.test.ts ve yapi.test.ts'te)
  for (const kural of [".vt-sahne--resim img", ".vt-kesit__cizim--resim {", ".vt-levha--resim {", ".vt #katmanlar .vt-levha--resim", ".vt #isler .vt-is .vt-levha--resim"])
    assert.ok(css.includes(kural), `stil kuralı yok: ${kural}`);
  assert.equal((css.match(/--lv-olcek: /g) ?? []).length, 13);
});

test("amber sözleşmesi: MKT01 katmanı amber kullanmaz (amber yalnız gerçekleşen üretim)", () => {
  assert.doesNotMatch(katman.replace(/\/\*[\s\S]*?\*\//g, ""), /#E8940A|#F5A623|#E67E22|--vt-gunes|amber/i);
});

test("«Toplayıcı ve DSG»: görselsiz, rozetli üç sütun (çizim, şema ya da illüstrasyon yok)", () => {
  const m = oku("ToplayiciDsg.tsx");
  const kod = yorumsuz(m);
  assert.doesNotMatch(kod, /\.png|<img|<svg|Levha|Sema|vt-kesit__cizim|vt-levha/, "bölümde görsel yuvası yok");
  const yetiler = [...kod.matchAll(/\{ ad: "([^"]+)", etiket: "([^"]+)", grup: "(\w+)", ikon: "(\w+)",/g)];
  assert.equal(yetiler.length, 3);
  // rozet ikonları Rozet.tsx'teki mevcut kümeden; üçü birbirinden farklı (yeni simge çizilmez)
  const rozet = readFileSync(new URL("Rozet.tsx", KOK), "utf8");
  const ikonlar = yetiler.map((y) => y[4]);
  assert.equal(new Set(ikonlar).size, 3);
  for (const [, , , grup, ikon] of yetiler) {
    assert.ok(rozet.includes(`id="gl-${ikon}"`), `Rozet.tsx'te ${ikon} simgesi yok`);
    assert.match(rozet, new RegExp(`export type RozetGrubu = [^;]*"${grup}"`), grup);
  }
  // hücre sırası: rozet + üst etiket → h3 → gövde → çipler; yüzey «panel kesiti» (üç hücre, 1 px çizgi)
  assert.match(m, /<article key=\{ad\} className="vt-kesit__hucre vt-portfoy__hucre">\s*<div className="vt-portfoy__ust">\s*<Rozet grup=\{grup\} ikon=\{ikon\} \/>\s*<span className="vt-portfoy__etiket">\{etiket\}<\/span>\s*<\/div>\s*<h3 className="vt-h3">\{ad\}<\/h3>\s*<p className="vt-kart__metin">\{metin\}<\/p>\s*<ul className="vt-kesit__kunye">/);
  assert.match(m, /<div className="vt-kesit">/);
  assert.match(katman, /\.vt \.vt-portfoy__hucre \{ padding: /);
  assert.match(katman, /\.vt \.vt-portfoy__etiket \{ font: 600 14px\/20px/);   // üst etiket okunabilirlik tabanında (en az 14 px)
  // v3: hücreler eylemsiz kalır (R21) — hücre bloğunda bağlantı yok
  const hucreler = m.slice(m.indexOf('<div className="vt-kesit">'), m.indexOf('<p className="vt-not">'));
  assert.ok(hucreler.length > 200);
  assert.doesNotMatch(hucreler, /<a |href=/, "hücre içinde bağlantı yok");
  // v3: bölüm başı iki sütun — solda başlık ve DEĞİŞMEYEN giriş, sağda onay imli dört çıktı
  assert.match(m, /<div className="vt-portfoy-ust">\s*<div className="vt-bolum-bas">[\s\S]*?<p className="vt-giris">DSG, toplayıcı ve analitik portföylerde santraller tek programda toplanır: UEVÇB bazlı KGÜP ve EAK dosyaları, birleşik çalışma dosyası ve aylık portföy raporu aynı tahminden üretilir\. Dosyaları piyasa sistemine siz yüklersiniz; PVQuant TPYS ya da EPYS'ye otomatik gönderim yapmaz\.<\/p>\s*<\/div>\s*<div className="vt-portfoy-cikti">/);
  assert.match(m, /<ul className="vt-portfoy-cikti__liste" aria-labelledby="vt-portfoy-cikti-bas">\{CIKTILAR\.map\(\(c\) => <li key=\{c\}>\{c\}<\/li>\)\}<\/ul>/);
  const ciktilar = /const CIKTILAR: readonly string\[\] = \[([\s\S]*?)\];/.exec(kod)?.[1].match(/"[^"]+"/g)?.map((x) => x.slice(1, -1)) ?? [];
  assert.deepEqual(ciktilar, ["UEVÇB bazlı KGÜP ve EAK dosyaları (CSV)", "Birleşik çalışma dosyası (XLSX)", "Aylık portföy raporu (PDF, XLSX, JSON)", "Üye dağılım belgesi (iki ayrı kişinin onayıyla)"]);
  // liste yeni iddia taşımaz: her kalem ve biçim adı sayfanın başka bir yerinde zaten yazılı
  const baska = oku("TurkiyePiyasasi.tsx") + oku("UstCubuk.tsx") + m.slice(m.indexOf("const YETILER"), m.indexOf("const CIKTILAR"));
  for (const kanit of [/UEVÇB bazlı KGÜP ve EAK CSV/, /birleşik çalışma XLSX/, /aylık portföy raporu \(PDF, XLSX, JSON\)/, /Dağılım belgesi hazırlayan ve onaylayan iki ayrı kişinin onayıyla yayımlanır/])
    assert.match(baska, kanit, `dayanak yok: ${kanit}`);
  assert.match(katman, /\.vt \.vt-portfoy-cikti__liste li::before \{ content: "✓" \/ "";/);   // onay imi ekran okuyucuya okunmaz (ayna tablosuyla aynı kalıp)
  assert.match(katman, /@media \(max-width: 1080px\) \{\s*\.vt \.vt-portfoy-ust \{ grid-template-columns: 1fr;/);
});

test("v3 sakin ölçek: başlık tavanı, bölüm dolgusu, kart geometrisi ve basık levha tepsileri", () => {
  // A1: bölüm başlığı tavanı 54 px (üç başlık türünde aynı); dolgu ve hero başlığı yalnız ≥ 768 px'te (mobil kurallar yerinde)
  assert.match(katman, /\.vt \.vt-h2, \.vt \.vt-bolum--bant \.vt-h2, \.vt \.vt-bolum--gece \.vt-h2 \{ font-size: clamp\(34px, 3\.4vw, 54px\);/);
  const genis = /@media \(min-width: 768px\) \{([^@]*?)\n\}/.exec(katman)?.[1] ?? "";
  assert.match(genis, /\.vt \.vt-bolum \{ padding-block: 108px 96px; \}/);
  assert.match(genis, /\.vt \.vt-bolum--bant, \.vt \.vt-bolum--gece \{ padding-block: 108px; \}/);
  assert.match(genis, /\.vt \.vt-hero--video \.vt-hero__sol \.vt-h1 \{ font-size: clamp\(40px, 3\.75vw, 62px\);/);
  // A2: içerik kartları 14 px; «Dört adım» kartında gölge yok, 1 px kenar
  assert.match(katman, /\.vt \.vt-kart, \.vt \.vt-form-kart, \.vt \.vt-kesit, \.vt \.vt-sahne, \.vt \.vt-karne, \.vt \.vt-karne-pencere \.vt-pencere \{ border-radius: 14px; \}/);
  assert.match(katman, /\.vt #katmanlar \.vt-adim \{ box-shadow: none; border: 1px solid var\(--vt-kenar\); \}/);
  // A3: tepsiler 16/9, /yontem#para çizimi 220 px; geniş hücre (≥ 1081 px) sütun yüksekliğini korur
  assert.match(katman, /\.vt #katmanlar \.vt-levha--resim \{ aspect-ratio: 16 \/ 9; \}/);
  assert.match(katman, /\.vt #isler \.vt-is \.vt-levha--resim \{ aspect-ratio: 16 \/ 9; border-radius: 8px; \}/);
  assert.match(katman, /\.vt \.vt-kesit__hucre:not\(\.vt-kesit__hucre--genis\) \.vt-kesit__cizim--resim \{ height: 220px; \}/);
  // tabandaki levha kuralları yerinde: ezmeler genişliğe, kenar boşluğuna ve ölçek değişkenine dokunmaz (WebKit güvencesi sürer)
  const v3 = katman.slice(katman.indexOf("MKT01 v3"));
  assert.ok(v3.length > 500);
  assert.doesNotMatch(v3.replace(/\/\*[\s\S]*?\*\//g, ""), /levha--resim \{[^}]*(width|margin|--lv-olcek)/);
  assert.match(css, /\.vt-levha--resim \{ position: relative; aspect-ratio: 10 \/ 8;/);
  assert.match(css, /\.vt #isler \.vt-is \.vt-levha--resim \{[^}]*margin: 12px 12px 0;[^}]*width: calc\(100% - 24px\); \}/);
  assert.match(css, /\.vt-kesit__cizim--resim \{ position: relative; height: 300px; overflow: hidden; \}/);
});

test("düğme: bulanık hale kalktı, tek sistem (açıkta düz lacivert, koyuda düz beyaz)", () => {
  assert.match(katman, /\.vt \.vt-dugme--dolu::before, \.vt \.vt-dugme--gece::before \{ content: none; \}/);
  assert.match(katman, /--vt-jua-metin: none; --vt-jua-hale: none;/);
  assert.match(katman, /\.vt \.vt-dugme--dolu \{ background: var\(--vt-lacivert\); color: #FFFFFF;/);
  assert.match(katman, /\.vt \.vt-dugme--gece \{ background: #FFFFFF; color: var\(--vt-lacivert\);/);
  assert.doesNotMatch(katman.replace(/\/\*[\s\S]*?\*\//g, ""), /blur\(|box-shadow: 0 0 \d+px/, "katmanda bulanık gölge yok");
});

test("palet: katman lavanta, camgöbeği, ahududu ve krem tonu taşımaz; eylem ve koyu zemin vurgusu üç renkten", () => {
  const kod = katman.replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(kod, /#AA85FF|#0AB8DC|#B11F47|#8F1838|#EF7396|#FEF0E6|#F8E2D2|#FABD8F/i);
  assert.match(kod, /--vt-lacivert: #0B1B3C;/);
  assert.match(kod, /--vt-gok: #8FD3FF; --vt-gok-koyu: #1B4F8F;/);
  assert.match(kod, /--vt-eylem: var\(--vt-lacivert\);/);
  assert.match(kod, /--vt-gece-eylem: var\(--vt-gok\);/);
  assert.match(kod, /--vt-bant: var\(--vt-buz\);/);
  assert.match(kod, /\.vt \.vt-h1__vurgu, \.vt \.vt-hero--video \.vt-h1__vurgu \{ color: var\(--vt-gok-koyu\); \}/);
  // katman dosyanın SONUNDA: ardından başka katman başlığı gelmez
  assert.equal((katman.match(/═══ [A-ZÇĞİÖŞÜ]/g) ?? []).length, 1);
});

test("başvuru formu: dört alan, 2×2 ızgara, mobilde tek sütun; ölçek alanı uydurmadan çözülür", () => {
  const b = oku("Basvuru.tsx");
  const etiketler = [...b.matchAll(/<label className="vt-etiket">([^\n<]+)/g)].map((m) => m[1].trim());
  assert.deepEqual(etiketler, ["Kurumsal e-posta *", "Kuruluş adı", "Rol", "Santral sayısı / Toplam MW"]);
  assert.deepEqual(ROLLER.map(([, ad]) => ad), ["Toplayıcı", "DSG", "Santral sahibi"]);
  assert.match(b, /kurulus_adi: kurulus\.trim\(\) \|\| undefined, rol: rol \|\| undefined, santral_sayisi: santral,/);
  assert.match(b, /className="vt-bal" tabIndex=\{-1\} aria-hidden="true"/);
  assert.match(katman, /\.vt \.vt-form__alanlar \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); gap: 18px 16px; \}/);
  assert.match(katman, /@media \(max-width: 767px\) \{\n\s*\.vt \.vt-form__alanlar \{ grid-template-columns: 1fr; gap: 14px; \}\n\s*\.vt \.vt-form__gonder \{ width: 100%; \}/);
  assert.deepEqual(olcekCoz(""), {});
  assert.deepEqual(olcekCoz("yaklaşık"), {});
  assert.deepEqual(olcekCoz("12"), { santral: 12 });
  assert.deepEqual(olcekCoz("48,5"), { mw: 48.5 });
  assert.deepEqual(olcekCoz("48 MW"), { mw: 48 });
  assert.deepEqual(olcekCoz("12 / 48,5"), { santral: 12, mw: 48.5 });
  assert.deepEqual(olcekCoz("12 santral, 48.5 MW"), { santral: 12, mw: 48.5 });
  assert.deepEqual(olcekCoz("4,5 / 9"), { santral: undefined, mw: 9 });
});

test("açılır menü: iki sütunlu paneller dar ve ortada, «Ürün» dört sütunlu kalır", () => {
  const u = oku("UstCubuk.tsx");
  assert.equal((u.match(/genis: true/g) ?? []).length, 1);
  assert.match(u, /className=\{panel\.genis \? "vt-mega is-acik" : "vt-mega vt-mega--dar is-acik"\}/);
  assert.match(katman, /\.vt \.vt-mega--dar \{ right: auto; width: min\(100%, 800px\);/);
  assert.match(katman, /\.vt \.vt-mega--dar \.vt-mega__govde \{ max-width: none; \}/);
});

test("açık karne: boş kilit yok, uydurma ilerleme sayısı yok; yayın koşulu düz anlatılır", () => {
  const k = oku("AcikKarne.tsx");
  assert.doesNotMatch(yorumsuz(k), /MenuIkon|vt-kilitli__kilit|\/ 30 sınav günü/);
  assert.match(k, /Açık karne, en az 30 sınav günü biriken referans santral için yayımlanır\./);
  assert.doesNotMatch(oku("MenuIkon.tsx"), /kilit:/);
});

test("tarihli rakamlar: sayılar tek kaynaktan, tarihli ve sayılmış; doğrulanamayan kalem yok", () => {
  const d = oku("DisiplinBandi.tsx");
  assert.match(d, /from "\.\/rakamlar"/);
  assert.doesNotMatch(yorumsuz(d), /"900"|"32"|bulgu kaydı|04\.11\.2026|29\.10\.2026/);
  assert.match(SAYIM_TARIHI, /^\d{2}\.\d{2}\.\d{4}$/);
  assert.ok(TEST_MOTOR > 1000 && TEST_ARAYUZ > 100, "test adetleri sayılıp yazılmış olmalı");
  assert.equal(ALARM_VARSAYILAN, 2);
  assert.ok(ALARM_SECILEBILIR > 0 && KURAL_SICILI_KAYDI > 0);
});

test("KVKK çerçevesi ve giriş ekranı bağlantıları kırık değil", () => {
  assert.match(oku("Yontem.tsx"), /<section className="vt-bolum" id="kvkk"/);
  assert.equal(KVKK.length, 6);
  for (const ad of ["Altbilgi.tsx", "Basvuru.tsx", "UstCubuk.tsx"]) assert.match(oku(ad), /\/yontem#kvkk/, ad);
  assert.match(giris, /<a className="giris-yol" href="\/#basla">Pilot ve demo talebi<\/a>/);
  assert.match(giris, /<a className="giris-yol" href="\/yontem#kvkk">Veri güvenliği ve KVKK<\/a>/);
  assert.match(oku("Basvuru.tsx"), /id="basla"/);
  // uydurma kurumsal e-posta adresi yazılmaz
  for (const k of kaynaklar) assert.doesNotMatch(yorumsuz(oku(k)), /[\w.+-]+@[\w-]+\.[a-z]{2,}/i, k);
});

test("okunabilirlik tabanı: karşılaştırma tablosu, not ve kesit çipleri en az 14 px", () => {
  for (const [secici, punto] of [[".vt .vt-ayna__bas", 14], [".vt .vt-not", 15.5], [".vt .vt-kesit__etiket", 14], [".vt .vt-kesit__kunye li", 14.5], [".vt .vt-kesit__hucre .vt-kart__metin", 16]] as const) {
    const m = new RegExp(`${secici.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")} \\{ font-size: ([\\d.]+)px;`).exec(katman);
    assert.ok(m, `${secici} kuralı yok`);
    assert.ok(Number(m[1]) >= 14 && Number(m[1]) === punto, `${secici}: ${m[1]} px`);
  }
});
