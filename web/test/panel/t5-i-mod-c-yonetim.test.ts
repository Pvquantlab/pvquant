/** T5-I — Mod C yönetim ekranı: görünüm modeli (saf) + GERÇEK bileşenin sunucu tarafında çizimi (tarayıcı ve jsdom YOK; görsel doğrulama değildir).
 *  Veri: test/panel/veri/t5-i/*.json — gerçek yerel servisin SENTETİK kuruluşlar için ürettiği yanıtlar (tests/t5_i_yanit_uret.py; müşteri verisi yok).
 *  Sınananlar: hangi oturumda ne görünür (yönetici olmayan: hiçbir şey), yükleme / kanıt yok / hata / erişim yok / örnek kip durumlarında veri
 *  gösterilmemesi, 29 ↔ 30 gün, üç kararın ayrı yazılması, ekranda yazma denetimi bulunmaması, gizli alan ve ekip içi terim sızmaması. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const m = await import("../../src/lib/modCYonetim.ts");
const { ModCYonetimGorunum } = await import("../../src/features/sayfalar/modc/Gorunum.tsx");

const veri = (ad: string) => JSON.parse(readFileSync(new URL(`./veri/t5-i/${ad}.json`, import.meta.url), "utf8"));
const TAM = veri("tam"), EKSIK = veri("eksik29"), BOS = veri("bos"), ON_KONTROL = veri("tam.on-kontrol"), PROVA = veri("tam.donus-provasi");
const kaynak = (yol: string) => readFileSync(new URL("../../src/" + yol, import.meta.url), "utf8");
const yok = { durum: "yok", veri: null, zaman: null } as const;
const f = () => {};
const ciz = (ekran: string, d: unknown, ek: Record<string, unknown> = {}) =>
  renderToStaticMarkup(createElement(ModCYonetimGorunum, { ekran, d, onKontrol: yok, prova: yok, onKontrolCalistir: f, provaCalistir: f, yenidenDene: f, ozetIndir: f, ...ek } as never));
const metin = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
const dugmeler = (html: string) => [...html.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map((x) => metin(x[1]));

// Panel dil kuralı (test/panel/dil.test.ts ile aynı desenlerin bu ekrana uyan alt kümesi) + sızıntı desenleri
const YASAK: RegExp[] = [/koşu/i, /künye/i, /\bzarf/i, /\bNWP\b/, /D-1\b/, /bant (kalibrasyonu|kapsaması|sınavı)/i, /\bceza/i, /tasarruf/i, /garanti/i, /EDT kaybı/i, /karşı-olgu/i,
  /kıyas/i, /bekçi/i, /artefakt/i, /fail-closed/i, /\.pkl/, /\/srv\/|\/opt\/|\/tmp\//, /sha(16|256)/i, /Traceback/, /onaylayan/i, /undefined|\bNaN\b|\[object/, /hibrit_|mod_c_/];

test("yönetici olmayan oturumda bölüm hiç çizilmez; örnek kipte sayı gösterilmez", () => {
  const tamam = { tur: "tamam" } as const;
  for (const rol of ["viewer", "editor", "", "platform"]) assert.equal(m.ekranDurumu(rol, false, tamam, true), "gizli", rol);
  assert.equal(m.ekranDurumu("admin", true, tamam, true), "ornek", "örnek kipte yanıt olsa bile örnek durumu");
  assert.equal(m.ekranDurumu("admin", false, { tur: "bekliyor" }, false), "yukleniyor");
  assert.equal(m.ekranDurumu("admin", false, { tur: "hata", durum: 403 }, false), "yetki_yok");
  assert.equal(m.ekranDurumu("admin", false, { tur: "hata", durum: 404 }, false), "bulunamadi");
  for (const durum of [500, 502, undefined]) assert.equal(m.ekranDurumu("admin", false, { tur: "hata", durum }, false), "hata");
  assert.equal(m.ekranDurumu("admin", false, tamam, true), "hazir");
  assert.equal(m.ekranDurumu("admin", false, tamam, false), "hata", "yanıt yok ya da başka santrale aitse veri gösterilmez");
  assert.equal(ciz("gizli", TAM), "", "yetkisiz görünüm: tek karakter bile yok");
});

test("veri gösterilmeyen durumlar: yükleme, hata, erişim yok, santral yok, örnek kip — eldeki yanıt ekrana sızmaz", () => {
  for (const ekran of ["yukleniyor", "hata", "yetki_yok", "bulunamadi", "ornek"]) {
    const h = ciz(ekran, TAM); const t = metin(h);
    assert.match(t, /^Mod C yönetimi/, ekran);
    for (const sizinti of [TAM.santral.ad, TAM.santral.id, "30 / 30", "%4,0", "5a5a5a5a", "TL"]) assert.ok(!t.includes(sizinti), `${ekran}: «${sizinti}» görünmemeli`);
    assert.deepEqual(dugmeler(h), ekran === "hata" ? ["Yeniden dene"] : [], ekran);
    for (const y of YASAK) assert.doesNotMatch(t, y, `${ekran}: ${y}`);
  }
  assert.match(metin(ciz("yukleniyor", null)), /Mod C yönetimi yükleniyor/);
  assert.match(ciz("yukleniyor", null), /role="status"/);
  assert.match(metin(ciz("yetki_yok", null)), /Bu oturumda görüntülenemiyor.*yalnız yönetici rolüyle/);
  assert.match(metin(ciz("bulunamadi", null)), /Santral bu hesapta bulunamadı.*Hesap değiştirdiyseniz/);
  assert.match(metin(ciz("ornek", null)), /Örnek kipte gösterilmez.*örnek değerler gerçek sonuç gibi gösterilmez/);
  assert.match(metin(ciz("hata", null)), /Şu anda alınamadı.*Hiçbir ayar değişmedi/);
  assert.match(metin(ciz("hazir", null)), /Şu anda alınamadı/, "hazır denip veri yoksa hata durumu çizilir");
});

test("30 gün tam kanıt: sunucunun sayıları aynen; ön şartlar karşılansa da ekran izin vermez", () => {
  const t = metin(ciz("hazir", TAM));
  const k = m.kanitOzeti(TAM);
  assert.equal(k.sayac, "30 / 30"); assert.equal(k.yeterli, true); assert.equal(k.bos, false);
  assert.match(k.pencere, /^\d{1,2} \S+ \d{4} – \d{1,2} \S+ \d{4}$/);
  assert.match(t, /Müşteriye sunulan tahmin Mod B · kalibre fizik/, "fiilen sunulan mod son yayımlanmış tahminden");
  assert.match(t, /Tahmin anındaki ön hüküm Mod C · hibrit/, "ön hüküm ayrı satırda; sunulanla karıştırılmaz");
  assert.match(t, /Paralel tahmin \(gölge\) Mod A, B, C/);
  assert.match(t, /ön şartlar karşılandı/); assert.match(t, /Otuz gün tek başına izin değildir/);
  assert.match(t, /bu ekran aktivasyon yapmaz; 30 gün gözlem tek başına izin değildir/);
  assert.match(t, /Ön kontrol izin vermez: sonucu ne olursa olsun bu ekran Mod C'yi açmaz/);
  assert.match(t, /Ön kontrol .*Tahmin anındaki karar .*Sahibin onayı /, "üç karar ayrı ayrı yazılır");
  const [ilk, ikinci] = m.metrikTablolari(TAM);
  assert.equal(ilk.baslik, "İlk 24 saat"); assert.equal(ikinci.baslik, "24–48 saat");
  assert.deepEqual(ilk.satirlar.map((s: { ad: string }) => s.ad), ["Mod A", "Mod B", "Mod C"]);
  const kova = TAM.metrikler.kovalar["00-24"];
  for (const s of ilk.satirlar) {   // ekrandaki her sayı sunucu yanıtındaki sayının biçimlenmiş hâli (yeniden hesap yok)
    const ham = kova.mod[s.mod];
    assert.equal(s.hata, `%${ham.wmape_pct.toFixed(1).replace(".", ",")}`);
    assert.equal(s.sapma, `+%${ham.sapma_pct.toFixed(1).replace(".", ",")}`);
    assert.equal(s.kapsama, `%${Math.round(kova.bant.mod[s.mod].picp80_pct)}`);
    assert.ok(t.includes(s.maliyet) && s.maliyet.endsWith(" TL"));
  }
  assert.equal(ilk.satirlar[1].fark, "referans"); assert.equal(ilk.satirlar[1].maliyetFark, "referans");
  // T5-Ek2: fark B − aday (motorla aynı yön): C ucuz → artı, A pahalı → eksi
  assert.match(ilk.satirlar[2].maliyetFark, /^\+[\d.]+ TL$/, "Mod C farkı artı işaretli (B eksi C > 0: C ucuz)");
  assert.match(ilk.satirlar[0].maliyetFark, /^\u2212[\d.]+ TL$/, "Mod A farkı eksi (A pahalı)");
  assert.equal(Math.round(Math.abs(TAM.maliyet.fark_tl["B-C"])).toLocaleString("tr-TR"), ilk.satirlar[2].maliyetFark.replace(/[^\d.]/g, ""));
  assert.match(m.maliyetNotu(TAM), /Mod B eksi aday/);
  assert.ok(ikinci.satirlar.every((s: { maliyet: string }) => s.maliyet === m.TIRE), "maliyet yalnız hesaplandığı tabloda; öbüründe tire");
  assert.match(t, /Varsayımsal karşılaştırmadır.*Resmî uzlaştırma ya da fatura değildir/);
  assert.match(t, /Hibrit model etkin · sürüm 3 · kimlik 5a5a5a5a/); assert.match(t, /Kalibrasyon bağı uyumlu/); assert.match(t, /Genel anahtar açık/);
});

test("29 gün: sınırın altı açıkça yazılır; eksik gün başarı sayılmaz; açık engeller listelenir", () => {
  const k = m.kanitOzeti(EKSIK);
  assert.equal(k.sayac, "29 / 30"); assert.equal(k.yeterli, false);
  assert.equal(EKSIK.kanit.eksik_gunler.length, 1);
  const t = metin(ciz("hazir", EKSIK));
  assert.match(t, /29 \/ 30 gün/); assert.match(t, /Eksik gün 1 gün .*Eksik gün başarı sayılmaz/);
  assert.match(t, /açık engel var/); assert.doesNotMatch(t, /ön şartlar karşılandı/);
  const ok = m.onKontrolGorunumu(EKSIK.on_kontrol);
  const durum = Object.fromEntries(ok.adimlar.map((a: { kod: string; rozet: { metin: string } }) => [a.kod, a.rozet.metin]));
  assert.equal(durum.kanit_gun, "karşılanmadı"); assert.equal(durum.eksik_gozlem, "karşılanmadı"); assert.equal(durum.metrik, "karşılandı", "ölçüt iyi olsa da gün eksik");
  assert.equal(durum.model, "karşılanmadı"); assert.equal(durum.santral_onayi, "karşılanmadı"); assert.equal(durum.kalibrasyon_bagi, "karşılanmadı"); assert.equal(durum.genel_anahtar, "karşılanmadı");
  assert.match(t, /Müşteriye sunulan tahmin tahmin kaydı yok/); assert.match(t, /Hibrit model kayıt yok/); assert.match(t, /Santral onayı kayıt yok/); assert.match(t, /Genel anahtar kapalı/);
  assert.match(t, /Kalibrasyon bağı etkin kalibrasyon yok/);
});

test("kanıt yok: boş durum; ölçülmemiş sonuç başarı gibi gösterilmez", () => {
  const k = m.kanitOzeti(BOS);
  assert.equal(k.bos, true); assert.equal(k.sayac, "0 / 30");
  const t = metin(ciz("hazir", BOS));
  assert.match(t, /Bu dönemde eşleşmiş kanıt yok/); assert.match(t, /Bu dönemde paralel tahmin kaydı yok/);
  assert.match(t, /Ölçüm yok .*Ölçülmemiş sonuç başarı sayılmaz/);
  assert.deepEqual(m.metrikTablolari(BOS), []);
  assert.match(t, /Mod C ölçütleri ölçülemedi/); assert.match(t, /Son ölçüm ölçüm yok/);
  assert.doesNotMatch(t, /%\d/, "kanıt yokken ekranda yüzde değeri yok");
  assert.match(m.maliyetNotu(BOS), /^Dengesizlik maliyeti farkı: üç modun ortak, fiyatı ve kuralı bilinen saati yok\.$/);
});

test("ekranda yazma denetimi yok: yalnız yeniden okuyan iki düğme ve özet indirme", () => {
  for (const d of [TAM, EKSIK, BOS]) {
    const h = ciz("hazir", d);
    assert.deepEqual(dugmeler(h), ["Değerlendirme özetini indir", "Ön kontrolü çalıştır", "Provayı çalıştır"]);
    assert.doesNotMatch(h, /<(form|input|select|textarea)\b/, "girdi alanı yok");
    assert.doesNotMatch(h, /type="submit"|role="switch"|type="checkbox"/);
    assert.doesNotMatch(dugmeler(h).join(" | "), /etkinleştir|aktivasyon(?! ön)|Mod C'yi aç|onay|anahtar|kaydet|geç\b|uygula/i, "aktivasyon / onay / anahtar eylemi sunan düğme yok");
    assert.doesNotMatch(h, /onClick|href=/, "çizimde bağlantı ya da satır içi eylem yok");
    assert.doesNotMatch(h, /<a\b/, "dış bağlantı yok");
  }
  const g = kaynak("features/sayfalar/modc/Gorunum.tsx") + kaynak("features/sayfalar/ModCYonetim.tsx");
  assert.doesNotMatch(g, /method:|"POST"|"PUT"|"PATCH"|"DELETE"|gonder\(|localStorage\.setItem/, "bileşenlerde yazan çağrı yok");
});

test("«Ön kontrolü çalıştır» ve «Provayı çalıştır»: çalışırken düğme kapalı; sonuç yeniden okunan yanıttan; hata eski sonucu saklamaz", () => {
  const calisiyor = ciz("hazir", TAM, { onKontrol: { durum: "calisiyor", veri: null, zaman: null } });
  assert.match(calisiyor, /<button[^>]*disabled[^>]*>Ön kontrolü çalıştır<\/button>/); assert.match(metin(calisiyor), /Ön kontrol yeniden okunuyor/);
  const tamam = metin(ciz("hazir", EKSIK, { onKontrol: { durum: "tamam", veri: ON_KONTROL.on_kontrol, zaman: ON_KONTROL.zaman } }));
  assert.match(tamam, /Son çalıştırma: \d{2}\.\d{2}\.\d{4} \d{2}:\d{2} TSİ\. Hiçbir kayıt yazılmadı\./);
  assert.match(tamam, /ön şartlar karşılandı/, "kart yeniden okunan ön kontrolü gösterir (sayfa açılışındaki değil)");
  const hata = metin(ciz("hazir", EKSIK, { onKontrol: { durum: "hata", veri: null, zaman: null } }));
  assert.match(hata, /Ön kontrol şu anda yeniden okunamadı.*Hiçbir ayar değişmedi/); assert.match(hata, /açık engel var/);
  const pr = m.provaGorunumu(PROVA.donus_provasi);
  assert.equal(pr.satirlar.length, 4); assert.ok(pr.satirlar.every((s: { doner: boolean; sonuc: string; gerekce: string }) => s.doner && s.sonuc === "Mod B · kalibre fizik" && s.gerekce !== m.TIRE));
  const p = metin(ciz("hazir", TAM, { prova: { durum: "tamam", veri: PROVA.donus_provasi, zaman: PROVA.zaman } }));
  assert.match(p, /B'ye dönüş provası Varsayımsaldır; hiçbir kayıt yazılmaz/); assert.match(p, /Santral onayını kapatma .*Genel anahtarı kapatma .*Kalibrasyon değişirse .*Model kaydı kullanılamazsa/);
  assert.match(p, /Dört yolun dördünde de bir sonraki tahmin kalibre modelle \(Mod B\) verilir/); assert.match(p, /Provadır: hiçbir kayıt yazılmadı, hiçbir anahtar değişmedi/);
  assert.match(p, /Dönülecek model hazır/);
});

test("gizli alan ve ekip içi terim ekrana çıkmaz (üç yanıt, bütün metin)", () => {
  for (const [ad, d] of [["tam", TAM], ["eksik29", EKSIK], ["bos", BOS]] as const) {
    const t = metin(ciz("hazir", d, { onKontrol: { durum: "tamam", veri: d.on_kontrol, zaman: d.zaman }, prova: { durum: "tamam", veri: d.donus_provasi, zaman: d.zaman } }));
    for (const y of YASAK) assert.doesNotMatch(t, y, `${ad}: ${y}`);
    assert.ok(t.length > 1500, `${ad}: ekran dolu`);
  }
  const ham = JSON.stringify(TAM);
  for (const y of ["artifact_path", "onaylayan", "gerekce\":", "sha256", "training_report", "holdout_json"]) assert.ok(!ham.includes(y), `yanıtta «${y}» alanı yok`);
  const yazi = (kaynak("lib/modCYonetim.ts") + kaynak("features/sayfalar/modc/Gorunum.tsx")).replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");
  for (const y of [/koşu/i, /künye/i, /\bNWP\b/, /tasarruf/i, /garanti/i, /\bceza/i, /kıyas/i, /bekçi/i, /artefakt/i]) assert.doesNotMatch(yazi, y, `kaynak metni: ${y}`);
});

test("hesap ya da santral değişimi: başka santralin yanıtı gösterilmez; özet dosyası eldeki yanıttan", () => {
  assert.equal(m.yanitGecerli(TAM, TAM.santral.id), true);
  assert.equal(m.yanitGecerli(TAM, EKSIK.santral.id), false, "eski santralin / eski hesabın yanıtı yeni seçime taşınmaz");
  assert.equal(m.yanitGecerli(null, TAM.santral.id), false); assert.equal(m.yanitGecerli(undefined, TAM.santral.id), false);
  const o = m.ozetDosyasi(EKSIK);
  assert.match(o.ad, /^mod-c-degerlendirme-ozeti-22222222-\d{4}-\d{2}-\d{2}\.txt$/);
  assert.ok(o.icerik.startsWith(EKSIK.ozet_metni)); assert.match(o.icerik, /Yalnız görüntüleme: bu özet hiçbir ayarı değiştirmez\./);
  assert.match(o.icerik, /Eşleşmiş gözlem günü: 29 \/ 30 \(eksik 1 gün\)/); assert.match(o.icerik, /Aktivasyon: bu ekrandan yapılamaz/);
  const kap = kaynak("features/sayfalar/ModCYonetim.tsx");
  assert.match(kap, /if \(!yonetici \|\| ornekKip\) return;\s*\n\s*api\.modCYonetim\(plantId\)/, "yönetici değilse ya da örnek kipte istek atılmaz");
  assert.match(kap, /setD\(null\); setOnKontrol\(BOS\); setProva\(BOS\); setIstek\(\{ tur: "bekliyor" \}\);/, "santral / oturum değişince eldeki her şey silinir");
  assert.match(kap, /oturumDegisince\(\(\) => setOturum/); assert.match(kap, /\[plantId, yonetici, oturum, deneme, ds\]/);
  assert.match(kap, /if \(benim !== baglam\.current\) return;/, "eski bağlamın yanıtı yeni ekrana yazılmaz");
  assert.doesNotMatch(kaynak("features/sayfalar/Digerleri.tsx"), /<ModCYonetim\b/, "Dalga 2-A (YH-016 asgari, K4): bölüm müşteri panelinde çizilmez; bileşen yerinde, platforma taşıma pilot sonrası");
});
