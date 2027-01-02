/** P6 V2 — portföy paketi arayüzünün saf yardımcıları. Örnek yanıtlar GERÇEK yerel servisten üretilmiştir (tests/p6_web_ornek_uret.py; sentetik kuruluşlar).
 *  Sınanan: modül görünürlüğü, altı durum, eksik ≠ 0, kısmi toplamın tam gibi gösterilmemesi, ön hesap etiketinin sunucudan gelmesi, rol eylemleri. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as p6 from "../../src/lib/p6.ts";

const KOK = dirname(fileURLToPath(import.meta.url));
const VERI = join(KOK, "veri", "p6");
const oku = (ad: string): { _http: number; govde: any } => JSON.parse(readFileSync(join(VERI, `${ad}.json`), "utf-8"));
const kaynak = (yol: string): string => readFileSync(join(KOK, "..", "..", "src", yol), "utf-8");

test("P6 modül görünürlüğü: paket kapalıysa hiçbiri; rol ve portföy türü süzer", () => {
  const d = oku("durum_admin").govde as p6.P6Durum;
  assert.deepEqual(p6.gorunurModuller(null, "admin", "dsg"), []);
  assert.deepEqual(p6.gorunurModuller({ ...d, p6: false }, "admin", "dsg"), []);
  assert.deepEqual(p6.gorunurModuller(d, "admin", "dsg"), [...p6.P6_SIRA]);
  assert.deepEqual(p6.gorunurModuller(d, "viewer", "dsg"), ["erisim", "toplu", "risk", "program", "belge", "rapor", "dagilim", "bildirim"]);
  assert.deepEqual(p6.gorunurModuller(d, "editor", "toplayici"), ["erisim", "toplu", "risk", "program", "rapor", "dagilim", "bildirim"]);     // uzlaştırma belgesi yalnız DSG
  assert.deepEqual(p6.gorunurModuller(d, "admin", "analitik"), ["erisim", "toplu", "risk", "program", "rapor", "bildirim", "webhook", "olcek"]);
  assert.deepEqual(p6.gorunurModuller({ ...d, moduller: [{ kod: "risk", ad: "x" }] }, "admin", "dsg"), ["risk"]);                           // sunucunun etkin listesi esastır
  assert.deepEqual(p6.gorunurModuller(d, undefined, undefined), ["erisim", "toplu", "risk", "program", "rapor", "bildirim"]);                // rol bilinmiyorsa yönetim modülleri yok
  for (const m of p6.P6_SIRA) assert.ok(p6.P6_AD[m].ad && p6.P6_AD[m].soru);
});

test("altı durum: HTTP hatası durum sınıfına; metinde durum kodu ve jargon yok", () => {
  const v403 = oku("olcek_viewer_403"); const e403 = oku("erisim_veri_onay_oncesi_403");
  assert.equal(v403._http, 403);
  assert.equal(p6.hataDurumu(403, null).durum, "yetkisiz");
  assert.deepEqual(p6.hataDurumu(403, e403.govde.detail.mesaj), { durum: "yetkisiz", mesaj: e403.govde.detail.mesaj });
  assert.equal(p6.hataDurumu(404, "404 /v1/portfoyler/x").durum, "yok");
  assert.ok(!/404|\/v1\//.test((p6.hataDurumu(404, "404 /v1/portfoyler/x") as { mesaj: string }).mesaj));                                     // ham yol ve kod kullanıcıya yazılmaz
  const c = oku("rapor_dosya_degisti_409");
  assert.deepEqual(p6.hataDurumu(c._http, c.govde.detail), { durum: "hata", mesaj: "Rapor içeriği önizlemeden sonra değişti; önizlemeyi yenileyin.", kod: 409 });
  const b = oku("belge_toplayici_portfoyde");
  assert.equal(p6.hataDurumu(b._http, b.govde.detail).durum, "hata");
  assert.equal(p6.hataDurumu(undefined, undefined).durum, "hata");
  assert.equal(p6.hataDurumu(500, "500 iç hata").durum, "hata");
  assert.ok(!/500/.test((p6.hataDurumu(500, "500 iç hata") as { mesaj: string }).mesaj));
});

test("biçim: eksik değer tiredir, 0 değildir; gerçek sıfır 0 yazılır", () => {
  for (const bos of [null, undefined, "", "abc", Number.NaN]) { assert.equal(p6.sayiYaz(bos), "—"); assert.equal(p6.mwhYaz(bos), "—"); assert.equal(p6.tlYaz(bos), "—"); assert.equal(p6.yuzdeYaz(bos), "—"); }
  assert.equal(p6.tlYaz(0), "0,00"); assert.equal(p6.mwhYaz(0), "0,000");
  assert.equal(p6.tlYaz("-1000.01"), "−1.000,01"); assert.equal(p6.tlYaz(-0.5), "−0,50"); assert.equal(p6.mwhYaz(11.622), "11,622"); assert.equal(p6.yuzdeYaz(98.61), "%98,6");
  assert.equal(p6.gunYaz("2026-12-15"), "15.12.2026"); assert.equal(p6.gunYaz(null), "—"); assert.equal(p6.gunYaz("15.12.2026"), "—");
  assert.equal(p6.anYaz("2026-12-14T15:30+03:00"), "14.12.2026 15:30 TSİ"); assert.equal(p6.anYaz(""), "—");
  assert.equal(p6.anYaz("2026-12-23T07:31:05.123456+00:00"), "23.12.2026 10:31 TSİ");   // sunucu UTC gönderir; ekranda piyasa saati (tarayıcı turunda 07:31 yazdığı görüldü)
  assert.equal(p6.anYaz("2026-12-31T21:30:00+00:00"), "01.01.2027 00:30 TSİ");           // gün ve yıl sınırı da piyasa saatine göre
  assert.equal(p6.anYaz("2026-13-45T99:99"), "—");
  assert.equal(p6.oncekiAy("2027-01-05"), "2026-12"); assert.equal(p6.oncekiAy("2026-12-22"), "2026-11");
  assert.ok(p6.ayKodu("2026-11") && !p6.ayKodu("2026-13") && !p6.ayKodu("2026-1"));
});

test("6.1 dönem riski: tam, kısmi ve üyesiz ayrımı; eksik üye adıyla ve nedeniyle", () => {
  const tam = p6.riskOzeti(oku("risk_hafta").govde);
  assert.equal(tam.tur, "tam"); assert.equal(tam.satirlar.length, 3); assert.deepEqual(tam.eksikler, []);
  assert.ok(tam.satirlar.every((s) => s.durum === "hesaplandı" && s.aralik !== "—"));
  assert.ok(tam.satirlar.every((s) => s.alt === "—" && s.ust === "—"));                              // merkez beklentisi yok: bant UYDURULMAZ, tire kalır
  const izinsiz = p6.riskOzeti(oku("risk_izin_yok").govde);
  assert.equal(izinsiz.tur, "yetersiz"); assert.equal(izinsiz.eksikler.length, 2);
  const kismi = p6.riskOzeti(oku("risk_iptal_sonrasi_kismi").govde);
  assert.equal(kismi.tur, "kismi"); assert.deepEqual(kismi.eksikler.map((e) => e.ad), ["Üye kaydı A"]); assert.ok(kismi.eksikler[0].neden.length > 10);
  assert.equal(p6.riskOzeti(oku("risk_bos_portfoy").govde).tur, "bos");
});

test("6.2 portföy programı: eksik üyeyle toplam tamamlanmış gösterilmez; kaydetme yalnız tam sonuçta", () => {
  const tam = p6.programOzeti(oku("kgup_hazirla").govde);
  assert.deepEqual([tam.tur, tam.kapsam, tam.toplam, tam.kaydedilebilir, tam.toplamNotu], ["tam", "2/2", "11,622", true, null]);
  const eksik = p6.programOzeti(oku("kgup_iptal_sonrasi_eksik").govde);
  assert.deepEqual([eksik.tur, eksik.kapsam, eksik.toplam, eksik.kaydedilebilir], ["kismi", "1/2", "—", false]);
  assert.ok(eksik.toplamNotu && eksik.toplamNotu.length > 10);
  const bos = p6.programOzeti(oku("kgup_bos_portfoy").govde);
  assert.deepEqual([bos.tur, bos.toplam, bos.kaydedilebilir], ["bos", "—", false]);
});

test("6.3 aylık rapor: süren ay kısmi; netleşme rol ve kayıt durumuna göre; ön hesap toplamı tire", () => {
  const admin = p6.raporOzeti(oku("rapor_aralik_2026_12").govde);
  assert.equal(admin.tur, "kismi"); assert.equal(admin.tamamlandi, false); assert.notEqual(admin.uretim, "—"); assert.equal(admin.netlesme.tur, "yok"); assert.ok(admin.netlesme.neden);
  const izleyici = p6.raporOzeti(oku("rapor_2026_11_viewer").govde);
  assert.equal(izleyici.netlesme.tur, "gizli"); assert.equal(izleyici.netlesme.toplam, "—"); assert.deepEqual(izleyici.netlesme.kalemler, []);
  const dsg = oku("rapor_dsg_2026_11").govde as p6.RaporYaniti; const o = p6.raporOzeti(dsg);
  assert.equal(o.netlesme.tur, "hesaplanan"); assert.equal(o.netlesme.toplam, "−1.010,01"); assert.equal(o.netlesme.kalemler.length, 4);
  assert.ok(o.netlesme.kesinlik?.startsWith("Kesin değil")); assert.equal(o.tur, "bos");                                                     // DSG örneğinde onaylı üyelik yok: zaman çizgisi boş
  const eksik = p6.raporOzeti(oku("rapor_iptal_sonrasi_eksik").govde);
  assert.equal(eksik.uretim, "—"); assert.equal(eksik.tur, "kismi");                                                                         // bir üyenin verisi yok: toplam yazılmaz
  const onHesap: p6.RaporYaniti = JSON.parse(JSON.stringify(dsg));
  onHesap.portfolio.settlement = { ...dsg.portfolio.settlement!, items: {}, totals: { amount_tl: null, note: "Ön hesap tutarları rapor toplamına katılmaz." },
    preliminary: { label: p6.ON_HESAP_ETIKETI, note: "Ön hesap notu", items: { netting_group_tl: -700 } } };
  const k1 = p6.raporOzeti(onHesap).netlesme;
  assert.deepEqual([k1.tur, k1.etiket, k1.toplam, k1.kalemler[0].tutar], ["on_hesap", "Ön hesap — kurum teyidi bekliyor", "—", "−700,00"]);
});

test("6.5 toplu yükleme: hatalı dosya onaylanamaz; hata satır numarasıyla; hazır dosya onaylanabilir", () => {
  const h = p6.topluOzeti(oku("toplu_onizle_hatali").govde);
  assert.equal(h.tur, "hatali"); assert.equal(h.onaylanabilir, false); assert.deepEqual([...new Set(h.hatalar.map((x) => x.no))], [2, 3]); assert.match(h.cumle, /hiçbir kayıt yazılmaz/);
  const z = p6.topluOzeti(oku("toplu_onizle_hazir").govde);
  assert.equal(z.tur, "hazir"); assert.equal(z.onaylanabilir, true); assert.match(z.cumle, /2 satır yazılmaya hazır/);
  const bos = p6.topluOzeti({ ...oku("toplu_onizle_hazir").govde, satirlar: [], ozet: { satir: 0, gecerli: 0, hatali: 0, uyari: 0, yazilabilir: false, yeni_santral: 0 } });
  assert.equal(bos.tur, "bos"); assert.equal(bos.onaylanabilir, false);
});

test("6.8 erişim: eylemler tarafa, role ve duruma göre; üye kuruluş başkasının iznini yönetemez", () => {
  const onayli = oku("erisim_giden").govde.izinler[0] as p6.Izin; const bekleyen = oku("erisim_gelen_bekleyen").govde.izinler[0] as p6.Izin;
  assert.deepEqual(p6.izinEylemleri(bekleyen, "sahip", "admin"), ["onayla", "reddet"]);
  assert.deepEqual(p6.izinEylemleri(bekleyen, "sahip", "editor"), []);                                // onay yalnız sahibin yöneticisinden
  assert.deepEqual(p6.izinEylemleri(bekleyen, "talep_eden", "editor"), ["geri_cek", "kurum_kaydi"]);   // 23.12: kurum kaydı beyanı eklendi (sunucuda düzenleyiciye açık)
  assert.deepEqual(p6.izinEylemleri(bekleyen, "talep_eden", "viewer"), []);
  assert.deepEqual(p6.izinEylemleri(onayli, "sahip", "admin"), ["daralt", "iptal"]);
  assert.deepEqual(p6.izinEylemleri(onayli, "talep_eden", "admin"), ["kurum_kaydi", "iptal"]);
  assert.deepEqual(p6.izinEylemleri(onayli, "talep_eden", "editor"), ["kurum_kaydi"]);                    // iptal yine yalnız yöneticide
  assert.deepEqual(p6.izinEylemleri(onayli, "talep_eden", "viewer"), []);
  assert.deepEqual(p6.izinEylemleri({ ...onayli, etkin_durum: "iptal" }, "talep_eden", "admin"), []);
  assert.deepEqual(p6.izinEylemleri({ ...onayli, etkin_durum: "iptal" }, "sahip", "admin"), []);
  assert.ok(onayli.kaynak_iletisim_maske?.includes("***"));                                         // sahibin adresi maskeli gelir; ekranda açık adres olmaz
  for (const d of ["onaylandi", "bekliyor", "reddedildi", "iptal"]) assert.ok(p6.IZIN_SINIF[d]);
});

test("ön hesap şeridi yalnız sunucunun durumundan; istemci etiket uydurmaz", () => {
  assert.equal(p6.onHesapSeridi(null), null); assert.equal(p6.onHesapSeridi({ durum: "kesin" }), null); assert.equal(p6.onHesapSeridi({ durum: "on_hesap" }), null);
  const s = p6.onHesapSeridi({ durum: "on_hesap", etiket: p6.ON_HESAP_ETIKETI, donem: { bas: "2027-01-01", bit: "2027-01-31" }, kullanim_notu: "Kesin toplam olarak kullanılmaz." });
  assert.deepEqual(s, { etiket: "Ön hesap — kurum teyidi bekliyor", aciklama: "01.01.2027 – 31.01.2027 teslim günleri. Kesin toplam olarak kullanılmaz." });
  assert.equal(p6.onHesapSeridi(oku("risk_hafta").govde.k1), null);                                   // Aralık 2026 haftası: ön hesap yok
});

test("6.6 bildirim sırası: açık ve önemli olan üstte; 6.4 belge sınıfları tanımlı", () => {
  const b = (id: string, durum: string, onem: string, son: string) => ({ id, kural: "k", kural_adi: "K", durum, onem, baslik: id, ilk_gorulme: son, son_gorulme: son, gorulme_sayisi: 1, duzelme_zamani: null }) as p6.Bildirim;
  const sirali = p6.bildirimSirasi([b("d", "duzeldi", "kritik", "2026-12-14T10:00"), b("a2", "acik", "dikkat", "2026-12-14T09:00"), b("a1", "acik", "kritik", "2026-12-14T08:00"), b("a3", "acik", "dikkat", "2026-12-14T11:00")]);
  assert.deepEqual(sirali.map((x) => x.id), ["a1", "a3", "a2", "d"]);
  const belgeler = oku("dagilim_yayimli").govde.belgeler as p6.UyeBelgesi[];
  assert.ok(belgeler.some((x) => x.durum === "yayimlandi") && belgeler.some((x) => x.durum === "taslak"));
  for (const x of belgeler) assert.ok(p6.BELGE_SINIF[x.durum]);
});

test("örnek yanıtlar sentetiktir: gerçek adres, sır ya da kimlik bilgisi taşımaz", () => {
  for (const f of readdirSync(VERI)) {
    const t = readFileSync(join(VERI, f), "utf-8");
    assert.ok(!/whsec_|Bearer |pw_hash|secret"/i.test(t), f);
    for (const m of t.match(/[A-Za-z0-9._%+*-]+@[A-Za-z0-9.-]+/g) ?? []) assert.ok(m.endsWith("@ornek-sentetik.invalid"), `${f}: ${m}`);
  }
});

test("saf yardımcı dosyası arayüz ve ağ bağımlılığı taşımaz", () => {
  const k = kaynak("lib/p6.ts");
  assert.ok(!/from "react"|fetch\(|localStorage|import\.meta/.test(k));
  assert.ok(!/\?\? 0\b/.test(k));                                                                    // tire disiplini: eksik değere sıfır konmaz
});

// ---------------------------------------------------------------- ekran dosyaları: kaynak taraması (portföy tasarım bekçisinin P6 karşılığı)
const P6_DIZIN = "features/sayfalar/portfoy/p6/";
const ekranlar = readdirSync(join(KOK, "..", "..", "src", P6_DIZIN)).filter((a) => a.endsWith(".tsx") || a.endsWith(".ts")).map((a) => P6_DIZIN + a);
const yorumsuz = (k: string) => k.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");

test("P6 ekranları: on bölümün her biri ayrı dosyada ve kapsayıcıya bağlı", () => {
  const kap = kaynak(P6_DIZIN + "P6Alani.tsx");
  for (const [modul, bilesen] of [["erisim", "Erisim"], ["toplu", "Toplu"], ["risk", "Risk"], ["program", "Program"], ["belge", "Belge"], ["rapor", "Rapor"], ["dagilim", "Dagilim"], ["bildirim", "Bildirimler"], ["webhook", "DisBildirim"], ["olcek", "SistemDurumu"]]) {
    assert.ok(ekranlar.includes(`${P6_DIZIN}${bilesen}.tsx`), bilesen);
    assert.match(kap, new RegExp(`etkin === "${modul}" && <${bilesen}`), modul);
  }
  assert.deepEqual([...p6.P6_SIRA].sort(), ["belge", "bildirim", "dagilim", "erisim", "olcek", "program", "rapor", "risk", "toplu", "webhook"]);
});

test("P6 alanı paket kapalıyken hiçbir şey çizmez; sekmeler erişilebilir; seçim role uymuyorsa ilk bölüme döner", () => {
  const kap = kaynak(P6_DIZIN + "P6Alani.tsx");
  assert.match(kap, /if \(!durum \|\| moduller\.length === 0\) return null;/);                         // 404, örnek kip ya da kapalı paket: boş
  assert.match(kap, /p6\.durum\(\)\.then\(/); assert.match(kap, /\(\) => \{ if \(!iptal\) setDurum\(null\); \}/);   // hata sessizce «yok» sayılır, sayfa bozulmaz
  assert.match(kap, /role="tablist"/); assert.match(kap, /role="tab"/); assert.match(kap, /role="tabpanel"/); assert.match(kap, /aria-selected=\{etkin === m\}/);
  assert.match(kap, /ArrowRight/); assert.match(kap, /Home/); assert.match(kap, /End/);
  assert.match(kap, /secili && moduller\.includes\(secili\) \? secili : moduller\[0\]/);
  const sayfa = kaynak("features/sayfalar/Portfoyler.tsx");
  assert.match(sayfa, /<P6Alani key=\{p\.id\} portfoyId=\{p\.id\} portfoyTuru=\{ts\} rol=\{rolum\(\)\} bugun=\{bugunIso\(\)\} \/>/);   // portföy değişince durum sıfırlanır (key)
});

test("P6 ekranları: altı durum tek kaptan; yazma işlemleri tek sarmalayıcıdan; ham hata metni yok", () => {
  const ortak = kaynak(P6_DIZIN + "ortak.tsx"); const kanca = kaynak(P6_DIZIN + "kanca.ts");
  for (const d of ["yukleniyor", "yetkisiz", "yok"]) assert.match(ortak, new RegExp(`yuk\\.durum === "${d}"`), d);
  assert.match(ortak, /aria-busy="true"/); assert.match(ortak, /rol="alert"/); assert.match(ortak, /rol="status"/); assert.match(ortak, /role=\{kayit\.tur === "hata" \? "alert" : "status"\}/);
  assert.match(kanca, /if \(benim === sira\.current\)/);                                              // geç gelen eski yanıt yeni seçimi ezmez
  assert.match(kanca, /if \(kilit\.current\) return;/);                                               // aynı işleme çift basış yok sayılır
  for (const e of ekranlar.filter((y) => !/ortak|kanca|P6Alani|SistemDurumu/.test(y))) {
    const k = kaynak(e);
    assert.match(k, /<Kap yuk=/, `${e}: durum kabı`);
    assert.ok(!/\.catch\(\(\) => \{\}\)|alert\(|console\./.test(k), `${e}: sessiz hata ya da tarayıcı uyarısı yok`);
    assert.ok(!/e\.message|String\(e\)/.test(yorumsuz(k)), `${e}: ham hata metni ekrana yazılmaz`);
  }
});

test("P6 ekranları: dil ve tasarım — yasak sözcük, orta nokta ayırıcı, ham renk, sabit genişlik ve iç kod yok", () => {
  const YASAK: [RegExp, string][] = [[/tasarruf/i, "tasarruf"], [/kurtar(ılan|dı|ır)/i, "kurtarılan"], [/garanti/i, "garanti"], [/\bceza/i, "ceza"], [/künye/i, "künye"], [/\bkapı/i, "kapı"], [/pencere/i, "pencere"],
    [/koşu/i, "koşu"], [/kantil/i, "kantil"], [/kazanç/i, "kazanç"], [/\bKGÜP\b|\bEAK\b|\bUEVÇB\b|\bEDT\b|\bKÜPST\b/, "kısaltma (açık adı yazılır)"], [/webhook/i, "webhook (dış bildirim)"], [/önbellek/i, "önbellek (saklanan sonuç)"]];
  const ihlal: string[] = [];
  for (const y of [...ekranlar, "lib/p6.ts"]) {
    const ham = yorumsuz(kaynak(y));
    const m = ham.replace(/^import[^\n]*$/gm, "").replace(/p6\.webhook\w*|api\.webhooklar\(\)|r\.webhooklar\b|"webhook"|webhook_teslim|webhook:|WebhookGorunumu|etkin === "webhook"/g, "").replace(/o\.onbellek\.\w+|onbellek\??:/g, "");
    for (const [d, ad] of YASAK) { const e = d.exec(m); if (e) ihlal.push(`${y}:${m.slice(0, e.index).split("\n").length} «${e[0]}» (${ad})`); }
    assert.ok(!/ · /.test(m), `${y}: orta nokta ayırıcı yok`);
    assert.doesNotMatch(m, /#[0-9a-fA-F]{3,8}\b|rgba?\(/, `${y}: ham renk yok (yalnız jeton sınıfları)`);
    assert.doesNotMatch(m, /(min)?[wW]idth: ?\d{3,}/, `${y}: satır içi sabit genişlik yok`);
    assert.ok(!/\?\? 0\b/.test(m), `${y}: eksik değere sıfır konmaz`);
  }
  assert.deepEqual(ihlal, [], "yasak sözcük:\n" + ihlal.join("\n"));
});

test("P6 istemcisi: yanıtlar belleğe alınmaz, 401 sözleşmesi ortak, örnek kipte alan çizilmez; uçlar görev sözleşmesindeki yollar", () => {
  const c = kaynak("api/client.ts"); const a = kaynak("api/p6.ts");
  const g = c.slice(c.indexOf("export async function p6Istek"), c.indexOf("/** v2.264: oturum rolü"));
  assert.match(g, /if \(TABAN == null\) throw Object\.assign\(new Error\("Örnek kipte bu bölüm yok\."\), \{ durum: 404 \}\);/);
  assert.match(g, /cache: "no-store"/); assert.match(g, /if \(y\.status === 401\) \{ oturumDustu\(jeton\);/); assert.match(g, /if \(method !== "GET"\) bellekBosalt\(\);/);
  assert.ok(!/bellekte\.set|bellektenOku/.test(g), "P6 yanıtı GET belleğine yazılmaz (izin her okumada sunucuda)");
  for (const yol of ["/v1/p6/durum", "/erisim/talepler", "/v1/erisim/gelen", "/toplu-yukleme/onizle", "/toplu-yukleme/onayla", "/donem-riski", "/kgup-eak", "/uzlastirma-belgeleri/onizle", "/aylik-rapor/dosya",
    "/uye-dagilimi", "/uye-belgeleri/toplu", "/v1/uye-belgelerim", "/bildirimler/tara", "/webhook/teslim", "/v1/p6/olcek"]) assert.ok(a.includes(yol), yol);
  assert.match(a, /raporDosya: \(id: string, donem: string, fmt: "pdf" \| "xlsx" \| "json", icerik_sha256: string\)/);   // indirme önizlemenin içerik özetiyle
  assert.ok(!/sifre|parola|password/i.test(a + kaynak(P6_DIZIN + "Erisim.tsx")), "erişim ekranı kurum şifresi istemez (KT-804)");
});

test("P6 sunucu metinleri: ekrana düşen gerçek servis yanıtlarında ürün dilinin yasakladığı sözcük yok (sözlük dil.test.ts ile tektir)", () => {
  // Ekranlar sunucudan gelen ad, neden, not ve uyarı metinlerini olduğu gibi gösterir; kaynak taraması bunları görmez. Sözlük kopyalanmaz: dil.test.ts'ten okunur.
  const dil = readFileSync(join(KOK, "dil.test.ts"), "utf-8");
  const govde = dil.slice(dil.indexOf("const YASAK"), dil.indexOf("\n];", dil.indexOf("const YASAK")));
  const desenler = [...govde.matchAll(/^\s*\[(\/.+?\/[a-z]*), "/gm)].map((m) => { const s = m[1]; const son = s.lastIndexOf("/"); return new RegExp(s.slice(1, son), s.slice(son + 1)); });
  assert.ok(desenler.length >= 20, `sözlük okunamadı (${desenler.length})`);
  const ihlal: string[] = [];
  const gez = (v: unknown, yol: string, dosya: string): void => {
    if (typeof v === "string") {
      if (!/\s/.test(v)) return;   // tek sözcük: kod, kimlik ya da durum anahtarı; ekranda eşlenerek gösterilir
      if (/\.ayarlar\.\w+\.gerekce$/.test(yol)) return;   // kural sicilinin mevzuat dayanağı (çekirdek ürün metni); P6 ekranları bu alanı göstermez (aşağıda sabitlenir)
      const duz = v.replace(/koşul/gi, "");   // «koşul» ürün sözcüğüdür; yasak olan «koşu»dur
      for (const d of desenler) if (d.test(duz)) ihlal.push(`${dosya} ${yol}: «${v.slice(0, 90)}» ${d}`);
    } else if (Array.isArray(v)) v.forEach((x, i) => gez(x, `${yol}[${i}]`, dosya));
    else if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) gez(x, `${yol}.${k}`, dosya);
  };
  const dosyalar = readdirSync(VERI).filter((f) => f.endsWith(".json"));
  assert.ok(dosyalar.length >= 50);
  for (const f of dosyalar) gez(JSON.parse(readFileSync(join(VERI, f), "utf-8")).govde, "govde", f);
  assert.deepEqual(ihlal.slice(0, 12), []);
  for (const f of readdirSync(join(KOK, "..", "..", "src", "features", "sayfalar", "portfoy", "p6"))) assert.doesNotMatch(kaynak(`features/sayfalar/portfoy/p6/${f}`), /ayarlar\.\w+\.gerekce|\.gerekce\b(?<!blok\?\.gerekce)/, f);
});

test("P6 toplu yükleme: kayda bağlanamayan kodlar ayrılır; seçim sunucunun iki alanına çevrilir, seçilmeyen kod gönderilmez", () => {
  const o = oku("toplu_onizle_hatali").govde as p6.TopluOnizleme;
  assert.deepEqual(p6.topluEslesmeyenler(o), ["S03"]);                                   // S01/S02 UEVÇB ile eşleşti; S03 hiçbir kayda bağlanamadı
  assert.deepEqual(p6.topluEslesmeyenler(oku("toplu_onizle_hazir").govde as p6.TopluOnizleme), []);
  assert.ok((o.santraller ?? []).length > 0 && (o.santraller ?? []).every((x) => typeof x.id === "string" && typeof x.ad === "string"));
  assert.deepEqual(p6.topluSecimGovdesi({}), { santral_esleme: null, yeni_kayit: null });
  assert.deepEqual(p6.topluSecimGovdesi({ S03: p6.TOPLU_YENI, S04: "", S05: "kimlik-5" }), { santral_esleme: JSON.stringify({ S05: "kimlik-5" }), yeni_kayit: JSON.stringify(["S03"]) });
  const ekran = kaynak("features/sayfalar/portfoy/p6/Toplu.tsx");
  assert.equal((ekran.match(/topluSecimGovdesi\(secim\)/g) ?? []).length, 3);       // önizleme, düzeltme dosyası ve onay AYNI seçimle gider (kapsam özeti tutsun)
});

test("P6 günlük program: üye düzeyindeki neden üyenin adıyla yazılır ve satırlar tekildir (aynı neden birkaç üyede tekrarlanabilir)", () => {
  const p = oku("kgup_iptal_sonrasi_eksik").govde as p6.ProgramYaniti;
  const o = p6.programOzeti(p);
  assert.ok(o.engeller.includes("Üye kaydı A: Program verisi okunamadı: bu gün için son bildirim saatinden önce yayımlanmış tahmin yok"), JSON.stringify(o.engeller));
  const iki = p6.programOzeti({ ...p, eksikler: [...(p.eksikler ?? []), { ...(p.eksikler ?? [])[0] as object, ad: "Başka üye" }, (p.eksikler ?? [])[0]] } as p6.ProgramYaniti).engeller;
  assert.equal(new Set(iki).size, iki.length); assert.ok(iki.some((e) => e.startsWith("Başka üye: ")));
});

test("P6 iki anahtar: web derlemesinde VITE_P6=1 yoksa durum yoklaması bile yapılmaz (paket kapalı kurulumda sıfır istek)", () => {
  const ist = kaynak("api/p6.ts");
  assert.match(kaynak("lib/p6-anahtar.ts"), /export const P6_DERLEMEDE_ACIK = \(import\.meta\.env\.VITE_P6 as string \| undefined\) === "1";/);
  const sayfa = kaynak("features/sayfalar/Portfoyler.tsx");                      // paket ayrı parçadır: sayfa yalnız anahtarı ve tembel yükleyiciyi tanır
  assert.doesNotMatch(sayfa, /^import .* from "\.\/portfoy\/p6\//m); assert.doesNotMatch(sayfa, /from "\.\.\/\.\.\/(api|lib)\/p6"/);
  assert.equal((sayfa.match(/\{P6_DERLEMEDE_ACIK && <Suspense fallback=\{null\}><P6(Alani|GelenTalepler) /g) ?? []).length, 2);
  assert.match(ist, /durum: \(\) => P6_DERLEMEDE_ACIK \? json<P6Durum>\("\/v1\/p6\/durum"\) : Promise\.reject\(/);
  const kap = kaynak("features/sayfalar/portfoy/p6/P6Alani.tsx");
  assert.equal((kap.match(/p6\.durum\(\)/g) ?? []).length, 2);            // alan ve portföysüz «gelen talepler»: ikisi de önce durumu sorar
  for (const f of readdirSync(join(KOK, "..", "..", "src", "features", "sayfalar", "portfoy", "p6")).filter((x) => x !== "P6Alani.tsx"))
    assert.doesNotMatch(kaynak(`features/sayfalar/portfoy/p6/${f}`), /p6\.durum\(/, f);   // bölümler durumu kendileri sormaz; kapıdan geçmeden çizilmezler
});

test("6.9 belge kıyası: kıyaslanamayan sonuçta fark YAZILMAZ ve sunucunun nedenleri gösterilir; kıyaslanan sonuçta fark ve yönü sunucudan", () => {
  const yok = p6.kiyasOzeti(oku("belge_kiyas").govde as p6.BelgeKiyasi);            // hesap kaydının kural kimliği sentetik → sunucu «kiyaslanamaz» der
  assert.equal(yok.tur, "kiyaslanamaz"); assert.equal(yok.fark, "—"); assert.equal(yok.hesaplanan, "—"); assert.equal(yok.yon, null);
  assert.deepEqual(yok.nedenler, ["kural sicili farklı ya da hesap kaydında kural kimliği yok"]); assert.equal(yok.belgedeki, "−1.005,01");
  const var_ = p6.kiyasOzeti(oku("belge_kiyas_ok").govde as p6.BelgeKiyasi);       // geçerli kural kimlikli dönem: girdiler/00_beklenen.json «belge_eksi_hesap_tl»: −5,00
  assert.equal(var_.tur, "kiyaslandi"); assert.equal(var_.belgedeki, "−1.005,01"); assert.equal(var_.hesaplanan, "−1.000,01"); assert.equal(var_.fark, "−5,00");
  assert.match(var_.yon ?? "", /daha borçlu/); assert.deepEqual(var_.nedenler, []);
  assert.ok(var_.notlar.some((n) => /Bilinmeyen kalemler farka katılmadı/.test(n)));
  const bos = p6.kiyasOzeti({ durum: "ok", belge: { uyarilar: [], dosya_adi: null } } as p6.BelgeKiyasi);   // «ok» dese de tutar yoksa fark uydurulmaz
  assert.equal(bos.tur, "kiyaslanamaz"); assert.equal(bos.fark, "—"); assert.equal(bos.nedenler.length, 1);
  const ekran = kaynak("features/sayfalar/portfoy/p6/Belge.tsx");
  assert.doesNotMatch(ekran, /kiyaslanabilir|kiyas\.neden\b|kiyas\.fark\b/);     // ekranın eski, sunucuda olmayan alan adlarına dönmesini engeller
});

test("6.2 bildirilen program: sorun varken kayıt açılmaz; kısmi kapsam tam gösterilmez; karşılaştırma yalnız sunucu «ok» derse", () => {
  const iyi = p6.bildirilenOzeti(oku("kgup_bildirilen_onizle").govde as p6.BildirilenOnizleme);
  assert.equal(iyi.tur, "hazir"); assert.equal(iyi.onaylanabilir, true); assert.equal(iyi.toplam, "12,787"); assert.equal(iyi.kapsam, "portföyün bütün birimleri dosyada");
  const kotu = p6.bildirilenOzeti(oku("kgup_bildirilen_onizle_hatali").govde as p6.BildirilenOnizleme);
  assert.equal(kotu.tur, "hatali"); assert.equal(kotu.onaylanabilir, false); assert.equal(kotu.toplam, "—"); assert.equal(kotu.kapsam, "dosyada olmayan birim: 002");   // eksik birim 0 sayılmaz, toplam yazılmaz
  const birimsiz = p6.bildirilenOzeti({ ...(oku("kgup_bildirilen_onizle").govde as p6.BildirilenOnizleme), birim_onayi_gerekli: true });
  assert.equal(birimsiz.tur, "birim_onayi"); assert.equal(birimsiz.onaylanabilir, false);
  const yok = p6.karsilastirmaOzeti((oku("kgup_bildirilen_bos").govde as p6.BildirilenYaniti).karsilastirma);
  assert.equal(yok.tur, "yok"); assert.match(yok.neden ?? "", /hem hesaplanan çalışma kayd/); assert.deepEqual(yok.satirlar, []);
  assert.equal(p6.karsilastirmaOzeti(null).tur, "yok");
  const var_ = p6.karsilastirmaOzeti((oku("kgup_bildirilen").govde as p6.BildirilenYaniti).karsilastirma);
  assert.equal(var_.tur, "var"); assert.equal(var_.satirlar.length, 2);
  assert.deepEqual(var_.satirlar[0], { uevcb: "001", hesaplanan: "6,456", bildirilen: "7,103", fark: "0,647", oran: "%10,02", farkliSaat: 11 });   // sayılar sunucunun; burada hesap yok
  assert.match(var_.not ?? "", /Fark = bildirilen − hesaplanan/);
});

test("6.8 izin daraltma, kurum kaydı ve geçmiş: daraltma yalnız çıkarır ya da öne çeker; adlar sunucuyla aynı; ham işlem kodu ekrana düşmez", () => {
  const izinler = (oku("erisim_giden").govde as { izinler: p6.Izin[] }).izinler;
  const genis = izinler.find((i) => i.alanlar.length === 3)!; const dar = izinler.find((i) => i.alanlar.length === 2)!;
  assert.deepEqual(p6.daraltmaGovdesi(genis, ["olcum", "tahmin"], genis.gecerli_bit), { alanlar: ["olcum", "tahmin"] });
  assert.deepEqual(p6.daraltmaGovdesi(genis, genis.alanlar, "2027-02-01"), { gecerli_bit: "2027-02-01" });
  assert.equal(p6.daraltmaGovdesi(genis, genis.alanlar, genis.gecerli_bit), null);                         // değişiklik yok
  assert.equal(p6.daraltmaGovdesi(genis, genis.alanlar, "2027-06-01"), null);                              // uzatma daraltma değildir
  assert.equal(p6.daraltmaGovdesi(genis, [], genis.gecerli_bit), null);                                    // bütün alanları çıkarmak iptaldir, daraltma değil
  assert.equal(p6.daraltmaGovdesi(dar, ["olcum", "tahmin", "kunye"], dar.gecerli_bit), null);              // alan eklemek yeni taleptir
  assert.equal(p6.daraltmaGovdesi(genis, genis.alanlar, genis.gecerli_bas), null);                         // bitiş başlangıçtan sonra olmalı
  assert.equal(oku("erisim_daralt_genisletme_reddi")._http, 403);                                          // sunucu da genişletmeyi reddeder
  for (const i of izinler) assert.equal(p6.KURUM_KAYDI_AD[(i as unknown as { kurum_kaydi: string }).kurum_kaydi], (i as unknown as { kurum_kaydi_ad: string }).kurum_kaydi_ad);
  assert.deepEqual(Object.keys(p6.KURUM_KAYDI_AD), ["gorulmedi", "beyan_edildi", "belge_goruldu"]);
  const g = oku("erisim_gecmis").govde as p6.IzinGecmisi;
  const satirlar = g.kayitlar.map(p6.gecmisSatiri);
  assert.ok(satirlar.some((x) => /; Onay; karşı taraf; kabul edildi$/.test(x)), satirlar.join(" | "));
  assert.ok(satirlar.some((x) => /; Veri okuma; kuruluşunuz; reddedildi/.test(x)), satirlar.join(" | "));
  for (const x of satirlar) { assert.match(x, /^\d{2}\.\d{2}\.\d{4} \d{2}:\d{2} TSİ; /); assert.doesNotMatch(x, /karsi_taraf|; (okuma|onay|talep);|; (izin|ret)(:|$)/); }
  assert.match(p6.gecmisSatiri({ zaman: "2026-12-23T07:00:00+00:00", eylem: "yeni_bilinmeyen_kod", sonuc: "ret", taraf: "siz", alan: null, neden_metni: null }), /; İşlem; kuruluşunuz; reddedildi$/);
});

test("6.6 dolu bildirim listesi ve ayar kayıtları: gerçek satır yapısı; her ayar kodunun ekran adı var; yol kodu adıyla yazılır", () => {
  const dolu = oku("bildirimler_dolu").govde as { bildirimler: p6.Bildirim[] };
  assert.equal(dolu.bildirimler.length, 1); const b = p6.bildirimSirasi(dolu.bildirimler)[0];
  assert.equal(b.kural, "program_farki"); assert.equal(b.durum, "acik"); assert.match(b.baslik, /programında fark %10,02 \(eşik %5,0\)/);
  assert.equal(p6.anYaz(b.ilk_gorulme), "14.12.2026 14:00 TSİ");
  assert.deepEqual((oku("bildirimler_dolu_izleyici").govde as { bildirimler: unknown[] }).bildirimler, []);   // program farkı düzenleyici ve yöneticiye; izleyiciye sunucu göndermez
  assert.equal(oku("bildirim_karar_yanlis_kural")._http, 422); assert.equal(oku("bildirim_karar_editor_403")._http, 403);
  const ayar = oku("bildirim_saatleri_kayitli").govde as p6.AyarGorunumu;
  const satirlar = p6.ayarSatirlari(ayar);
  assert.equal(satirlar.length, ayar.adlar.length); for (const a of ayar.adlar) assert.ok(p6.AYAR_AD[a], `ayar kodunun ekran adı yok: ${a}`);
  assert.equal(satirlar.find((x) => x.ad === "kgup_son_saat")?.deger, "15:30");
  assert.equal(satirlar.find((x) => x.ad === "profil")?.deger, ayar.profil_adlari.tpys);                    // «tpys» kodu değil, adı
  assert.equal(ayar.kayitlar.length, 1); assert.equal(ayar.kayitlar[0].ad, "fark_esigi_pct"); assert.equal(oku("bildirim_saati_yaz_editor_403")._http, 403);
});

test("P6 uç kapsaması: sunucudaki her kullanıcı işlemi istemcide tanımlı ve istemcideki her işlem bir ekranda kullanılıyor", () => {
  const ist = kaynak("api/p6.ts");
  for (const yol of ["/erisim/talepler", "/karar", "/geri-cek", "/iptal", "/daralt", "/kurum-kaydi", "/gecmis", "/toplu-yukleme/sablon", "/toplu-yukleme/onizle", "/toplu-yukleme/onayla", "/donem-riski", "/donem-riski/kayitlar",
    "/kgup-eak/kayitlar", "/kgup-eak/bildirilen", "/kgup-eak/bildirilen/onizle", "/kgup-eak/bildirilen/onayla", "/bildirim-saatleri", "/uzlastirma-belgeleri/onizle", "/uzlastirma-belgeleri/onayla", "/kiyas", "/aylik-rapor", "/aylik-rapor/dosya",
    "/uye-dagilimi", "/uye-belgeleri", "/uye-belgeleri/gecersiz", "/uye-belgeleri/toplu", "/yayimla", "/uye-belgelerim", "/bildirimler", "/bildirimler/tara", "/webhook", "/webhook/abonelikler", "/webhook/teslim", "/v1/p6/olcek", "/v1/p6/durum"])
    assert.ok(ist.includes(yol), `istemcide uç yok: ${yol}`);
  const yontemler = [...ist.matchAll(/^  (\w+): \(/gm)].map((m) => m[1]);
  assert.ok(yontemler.length >= 45, String(yontemler.length));
  const ekranMetni = readdirSync(join(KOK, "..", "..", "src", "features", "sayfalar", "portfoy", "p6")).map((f) => kaynak(`features/sayfalar/portfoy/p6/${f}`)).join("\n");
  const kullanilmayan = yontemler.filter((y) => !new RegExp(`p6\\.${y}\\b`).test(ekranMetni));
  assert.deepEqual(kullanilmayan, []);                                                                     // düğmesi olmayan uç kalmasın (23.12'de sekiz işlemin ekranı eksikti)
});

test("6.2 kısmi kayıt ve birim topluluğu: eksik birim varken «tam» kayıt yok ama açık uyarıyla kısmi kayıt var; kısmi toplam portföy toplamı diye yazılmaz", () => {
  const eksik = p6.programOzeti(oku("kgup_iptal_sonrasi_eksik").govde as p6.ProgramYaniti);
  assert.equal(eksik.tur, "kismi"); assert.equal(eksik.kaydedilebilir, false); assert.equal(eksik.kismiKaydedilebilir, true);
  assert.equal(eksik.toplam, "—"); assert.equal(eksik.kismiToplam, "5,166");                            // portföy toplamı tire; tamamlanan birimlerin toplamı ayrı adla
  const tam = p6.programOzeti(oku("kgup_hazirla").govde as p6.ProgramYaniti);
  assert.equal(tam.kaydedilebilir, true); assert.equal(tam.kismiKaydedilebilir, false);
  assert.equal(p6.programOzeti(oku("kgup_bos_portfoy").govde as p6.ProgramYaniti).kismiKaydedilebilir, false);
  const hic = { ...(oku("kgup_iptal_sonrasi_eksik").govde as p6.ProgramYaniti) }; hic.birimler = hic.birimler.map((b) => ({ ...b, durum: "eksik" }));
  assert.equal(p6.programOzeti(hic).kismiKaydedilebilir, false);                                        // tamamlanan birim yoksa kısmi kayıt da yok
  const k = oku("kgup_kaydet_eksik"); assert.equal(k._http, 200); assert.equal(k.govde.durum, "kismi"); assert.equal(k.govde.ozet.portfoy_toplami_mwh, null); assert.equal(k.govde.ozet.kismi_toplam_mwh, 5.166);
  assert.equal(oku("kgup_dosya_eksik_409")._http, 409); assert.equal(oku("kgup_dosya_eksik_kismi")._http, 200);   // tamamlanmış çıktı verilmez; kısmi açıkça istenirse verilir
  assert.equal(oku("kgup_kaydet_topluluk")._http, 200); assert.equal(oku("kgup_kaydet_topluluk_gecersiz")._http, 422);
  assert.equal(oku("kgup_kayit_topluluk").govde.sonuc.topluluk.toplam_mwh, oku("kgup_kaydet_topluluk").govde.ozet.portfoy_toplami_mwh);   // topluluk = alt birimlerin toplamı
  const ekran = kaynak("features/sayfalar/portfoy/p6/Program.tsx");
  assert.match(ekran, /indir\(x\.kayit_id, "zip", true\)\}>Tamamlanan birimlerin dosyaları</); assert.match(ekran, /eksik birimler dosyada YOKTUR/);
  assert.match(ekran, /bu, portföy toplamı değildir/);
});

test("6.9 belge ayrıntısı: satırlar dosyadaki adıyla, tanınmayan kalem inceleme listesinde; üye kıyası yalnız kıyaslanan sonuçta", () => {
  const a = oku("belge_ayrinti").govde as p6.BelgeAyrintisi;
  assert.equal(a.satirlar.length, 2); assert.equal(a.satirlar[0].kalem_ham, "GRUP_EDT"); assert.equal(a.satirlar[0].bilinen, true); assert.equal(p6.YON_AD[a.satirlar[0].yon], "borç");
  assert.deepEqual(a.inceleme_listesi.map((x) => [x.no, x.kalem_ham, x.neden]), [[2, "EK_BILINMEYEN", "bilinmeyen kalem"]]); assert.equal(a.uye_kirilimi, false);
  assert.equal(oku("belge_onizle_uye_kirilimli").govde.durum, "hatali");                                // üyesi eşlenemeyen belge kaydedilmez (sunucu)
  const ekran = kaynak("features/sayfalar/portfoy/p6/Belge.tsx");
  assert.match(ekran, /ko\.tur === "kiyaslandi" && kiyas\.uye_kiyasi && kiyas\.uye_kiyasi\.length > 0/);   // üye kıyası tablosu: alan adları sunucu kodundan (p6_belge.kiyas); gerçek örnek yanıtı YOK
});
