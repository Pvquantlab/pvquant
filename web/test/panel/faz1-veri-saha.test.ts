/** Faz 1 (25.12.2026) — «Veri ve Saha Bağlantısı» sekmesi: onaylı rapor dili tasarımın üretim uygulamasına taşınması.
 *  Sınananlar: (1) açılır liste bileşeninin klavye, yazarak atlama ve yerleşim mantığı (saf işlevler) ile kapalı hâlinin ARIA çizimi;
 *  (2) hedef bağlantı formu ↔ sunucu gövdesi eşlemesi ve eylem düğmelerinin durumu; (3) özet şeridinin gerçek yanıttan türetilmesi;
 *  (4) santral bilgileri satırının işlemi, ön şartların müşteri dilindeki metni, protokol notunun tekilleştirilmesi; (5) GERÇEK bileşenin
 *  sunucu tarafında çizimi (tarayıcı ve jsdom yok): numaralı kartlar, kapalı başlayan beşinci kart, izleyici rolü, uç yanıt vermediğinde
 *  gizlenen kartlar, okunamadı kartı; (6) kaynak ve stil bekçileri: prototip kalıntısı yok, stil yalnız sekmeye kapsamlı, yazı tipi kendi
 *  sunucumuzdan. Çatı: depodaki tek test koşucusu (node --test; `npm test`). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { register } from "node:module";
register("./t5-i-tsx-yukleyici.mjs", import.meta.url);

const { createElement } = await import("react");
const { renderToStaticMarkup } = await import("react-dom/server");
const h = await import("../../src/features/santralim/veriSahaHesap.ts");
const V = await import("../../src/features/santralim/VeriSaha.tsx");
const A = await import("../../src/ui/Acilir.tsx");
const k = await import("../../src/features/santralim/kokpitHesap.ts");
const P = await import("../../src/features/santralim/KokpitParcalari.tsx");

const oku = (yol: string) => readFileSync(new URL(yol, import.meta.url), "utf8");
const ciz = (bilesen: unknown, ozellik: Record<string, unknown>) => renderToStaticMarkup(createElement(bilesen as never, ozellik as never));
const metin = (html: string) => html.replace(/<[^>]*>/g, " ").replace(/&#x27;/g, "'").replace(/&amp;/g, "&").replace(/&gt;/g, ">").replace(/\s+/g, " ").trim();
const yorumsuz = (kaynak: string) => kaynak.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`])\/\/[^\n]*/g, "$1");   // kod notlarındaki tarihçe dili testin konusu değil
const f = () => {};

// ---------------------------------------------------------------- örnek yanıtlar (uçların sözleşmesiyle aynı biçim; değerler sınama içindir)
const YETENEK = { sinama: true, sinama_etiketi: "yalnızca okuma sınaması (anlık ölçüm)", veri_okuma: true, duzenli_cekis: true, dogrulama: "sahte", dogrulama_etiketi: "gerçek cihaz/hesapla doğrulanmadı", yapilandirma: "adres ve port", ozet: "Giriş sınanır. SolarEdge V1 kapandı (devre dışı)." };
const VY = {
  etkin: [{ tur: "scada_dosya", etiket: "SCADA dosyası", tur_etiketi: "dosya kaynağı", tanimli: true, son: "2026-10-23T07:12:00+00:00", son_olcum: "2026-10-22T20:00:00+00:00", ayrinti: "edikli_2026-10-22.csv", tazelik: "dosya", tazelik_etiketi: "dosya yüklemesi", veri_etiketi: "geçmişe dönük dosya", yas_saat: 400 },
    { tur: "epias_seffaflik", etiket: "EPİAŞ Şeffaflık", tur_etiketi: "platform bağlantısı", tanimli: true, son: "2026-10-28T20:05:00+00:00", ayrinti: "santral kimliği 2579", tazelik: "gecikmis", tazelik_etiketi: "gecikmiş", veri_etiketi: "11 gündür yeni veri yok", yas_saat: 260, baglanti: { durum: "ok", etiket: "son sorgu başarılı", zaman: "2026-11-08T05:00:00+00:00" },
      cekis: { kod: "kayit_yok", etiket: "çekiş başarılı, EPİAŞ'ta yeni kayıt yok", zaman: "2026-11-08T02:18:00+00:00" } }],
  beyan: null as unknown, hedef: null as unknown, asamalar: [], taze_saat: 48, dosya_eski_gun: 30,
  not: "Dosya kaynakları geçmişe dönük çalışır. Bulut bağlantıları anahtarla sınanır (ör. FusionSolar V2.0). SolarEdge V1 API 3 Kasım 2026'da kapandı; o bağlantı devre dışı. Diğer protokoller için gerekenler listelenir. Bu liste ne gerektiğini söyler, tarih vermez.",
  yollar: [
    { tur: "modbus_sunspec", kisa: "Modbus TCP / SunSpec", etiket: "Modbus TCP / SunSpec (inverter, enerji sayacı)", durum: "kurulmadi", durum_etiketi: "bağlantı henüz kurulmadı", tur_etiketi: "saha protokolü", yon: "protokol", gerekenler: ["IP:port ve birim kimliği"], not: "Yalnız okuma.", yetenekler: YETENEK },
    { tur: "scada_dosya", kisa: "SCADA dosyası", etiket: "SCADA / izleme dosyası yükleme", durum: "mevcut", durum_etiketi: "uygulamada mevcut", tur_etiketi: "dosya kaynağı", yon: "dosya", gerekenler: ["Saatlik dışa aktarım dosyası"], not: "Dosya tabanlıdır." },
    { tur: "inverter_bulut_api", kisa: "İnverter bulutu API", etiket: "İnverter bulutu API", durum: "kurulmadi", durum_etiketi: "bağlantı henüz kurulmadı", tur_etiketi: "bulut bağlantısı", yon: "api", gerekenler: ["Yalnızca okuma izinli hesap"], not: "Beş bulut bağlantısı hazırlandı. SolarEdge V1 API 3 Kasım 2026'da kapandı; devre dışı. GoodWe anahtar gelince.", yetenekler: YETENEK }],
  profiller: [{ kod: "sunspec", ad: "SunSpec (otomatik model keşfi)", aciklama: "", uretici: null, fonksiyon: 3, sinir: "inverter_ac", belge: null, birim_varsayilan: 1, dogrulama: "" }],
  bulut: { saglayicilar: [{ kod: "fusionsolar", ad: "Huawei FusionSolar", kimlik_alanlari: ["kullanici"], bolge: false, not: "", durum: "hazir" }, { kod: "solaredge_v1", ad: "SolarEdge Monitoring API (V1)", kimlik_alanlari: [], bolge: false, not: "SolarEdge V1 Monitoring API 3 Kasım 2026'da kapatıldı; site API anahtarları geçersiz. V2 filo anahtarı bağlantısı ayrı kayıttır.", durum: "kapandi" }], bolgeler: [], henuz_yok: [], not: "" },
};
const ALAN = (etiket: string, deger: unknown, durum: string, kaynak: string | null, ek: Record<string, unknown> = {}) => ({ etiket, deger, durum, kaynak, not: null, ...ek });
const PILOT_HAZ = { surum: "1", zaman: "2026-11-09T00:00:00+00:00",
  kunye: { kabul: false, kabul_satiri: "6 alanın 1'i doğrulandı", not: "", sayim: {},
    alanlar: { panel_tipi: ALAN("Panel tipi", "bifacial", "beyan", "santral kaydı", { deger_etiketi: "çift yüzlü" }), bifasiyal: ALAN("Bifasiyal", true, "beyan", "santral kaydı"), izleyici: ALAN("İzleyici", "sabit", "varsayilan", null, { deger_etiketi: "sabit eğim" }),
      ac_siniri_kw: ALAN("AC sınırı", null, "eksik", "tarihli santral bilgisi", { not: "Kırpma taraması bu değere dayanır." }), olcum_siniri: ALAN("Ölçüm sınırı", "plant_gross_ac", "dogrulandi", "tarihli santral bilgisi", { deger_etiketi: "tesis brüt AC" }),
      devreye_alma_tarihi: ALAN("Devreye alma tarihi", "2024-03-18", "eski", "tarihli santral bilgisi", { celiski: ["2024-04-01"], teknik_kaynak: "params_json.isletmeye_giris" }) } },
  rampa: { durum: "yetersiz_veri", guven: null, mesaj: "Yeterli ölçüm yok: 2 ay (en az 15 günlü), hüküm için 3 ay gerekir", onerilen_pencere_bas: null } };
const KAPI = (kod: string, ad: string, kaynak: string, p0: boolean, tamam = false, ek: Record<string, unknown> = {}) => ({ kod, ad, kaynak, p0, aciklama: `${ad} açıklaması.`, tamam, not: null, zaman: null, aktor_id: null, durum_etiketi: tamam ? "sahibin beyanıyla kapalı" : "açık", ...ek });
const PILOT = { sahaya_hazir: false, p0_acik: ["G01", "G03", "G04", "G10"], referans_sonuc: null, not: "teknik not: tests/test_pilot_kapilar.py her mühürde koşar",
  kapilar: [KAPI("G01", "Gerçek cihaz ve tam profil", "saha", true), KAPI("G02", "Yetki", "saha", true, true, { zaman: "2026-11-05T09:00:00+00:00", not: "sahip + O&M yazılı izni" }), KAPI("G03", "Yalnızca okuma ve oturum", "saha", true), KAPI("G04", "Referans dışa aktarım", "saha", true),
    KAPI("G05", "Tipli çözümleme ve tam aralık", "kod", true, true, { aciklama: "Tipli sentinel ve sonlu değer denetimi, kapanış örneğiyle tam saat — PVQuant testleri (v2.549–v2.551).", not: "tests/test_canli_cozumleme.py", durum_etiketi: "kod testleriyle kapalı; gerçek cihazda doğrulanmadı" }),
    KAPI("G06", "MBAP ve cihaz/akış kimliği", "kod", true, true, { aciklama: "MBAP başlık doğrulaması — PVQuant testleri (v2.549–v2.550, v2.558).", durum_etiketi: "kod testleriyle kapalı; gerçek cihazda doğrulanmadı" }),
    KAPI("G07", "Huawei bağlantısı", "saha", false), KAPI("G08", "GoodWe bağlantısı", "saha", false), KAPI("G09", "Sungrow bağlantısı", "saha", false), KAPI("G10", "Kesinti ve geri dönüş planı", "saha", true)] };
const SENS = { sensorler: [{ tur: "piranometre", olcum: "poa", marka_model: "Kipp & Zonen SMP10", seri_no: "SMP10-2241", sinif: "A", kalibrasyon_tarihi: "2024-12-20", kalibrasyon_periyodu_ay: 24, vade: "2026-12-20", durum: "yaklasiyor", kalan_gun: 45 }],
  isinim: { duzlem: "poa", etiket: "Piranometre — düzlem-içi ışınım" }, turler: h.SENSOR_TURLERI, olcumler: h.OLCUMLER, siniflar: ["A", "B"], not: "IEC 61724-1:2021 izleme sınıfları A ve B." };
const GOLGE_BOS = { bas: "", bit: "", saatler: [], ozet: { n_saat: 0, n_tam: 0, n_kismi: 0, n_mevcut: 0, n_fark_05kwh: 0 }, sinir: "inverter_ac", sinir_etiketi: "inverter AC çıkışı", oncelik: {}, not: "Kaynak kıyası notu." };
const SAAT = { ts_utc: "2026-11-08T08:00:00+00:00", secilen: { kaynak: "modbus_sunspec", cihaz_id: "SN-A", power_kw: null, energy_kwh: 2700, tamlik: "measured_partial", tamlik_etiketi: "kısmi saat ölçümü", yontem: "sayac", revizyon: 1, kapsama_dk: 45 }, neden: "kısmi saat", alternatif_sayisi: 0, mevcut: { power_kw: null, energy_kwh: 3590, flag: null, kaynak: "scada_dosya" }, fark_kwh: -890 };
const ADAYLAR = { pencere_saat: 72, n_ornek: 288, not: "Adaylar cihaz durumundan türetilir.", adaylar: [{ tur: "ariza", tur_etiketi: "arıza / alarm", cihaz_id: "SN-A", bas: "2026-11-08T11:30:00+00:00", bit: "2026-11-08T12:15:00+00:00", sure_dk: 45, kodlar: ["AC kesici açık"], kayitli: false }] };
const EDGE = { toplayicilar: [{ id: "e1", ad: "Kabin A", prefix: "a1b2c3d4", durum: "etkin", olusturma: "", son_gorulme: null, son_sira: null, iptal_zamani: null }], not: "Sunucu saha veri toplayıcısına komut göndermez." };

const OZELLIK = (ek: Record<string, unknown> = {}) => ({
  plantId: "a1", yazabilir: true, islenenSaat: 14812, anomaliSaat: 3210, defterTablosu: createElement("table", { className: "veri takvim snt-defter" }),
  vy: VY, vyDurum: "tamam", vyf: h.hedefFormu(null), setVyf: f, vyb: h.baglantiFormu(null), setVyb: f, vyMesaj: null, sinama: null, noktaMesaj: null, vyKaydet: f, vySina: f, vyBulutSina: f, vyNoktaYukle: f,
  bk: null, bkOnay: false, setBkOnay: f, bkDegistir: false, setBkDegistir: f, bkSantral: "", setBkSantral: f, bkSonuc: null, bkOAuth: null, bkKiyasMesaj: null, bulutKimlik: {}, setBulutKimlik: f, bulutBolge: "intl", setBulutBolge: f,
  bkKaydet: f, bkOAuthBaslat: f, bkAyarla: f, bkKiyas: f, bkSil: f, bkSantralSec: f, bkDurumSatiri: null,
  golge: GOLGE_BOS, adaylar: { ...ADAYLAR, adaylar: [] }, golgeSinirEtkin: "inverter_ac", setGolgeSinir: f, beyanSiniri: "inverter_ac",
  pilotHaz: PILOT_HAZ, pilotGirdi: {}, setPilotGirdi: f, pilotOnayDurum: null, pilotOnayla: f, tarihliBilgiyeGit: f,
  sens: SENS, sf: h.SENSOR_FORM_BOS, setSf: f, sensMesaj: null, sensKaydet: f, vadeGecti: false,
  pilot: PILOT, pilotHata: null, edge: EDGE, edgeYeni: null, edgeYeniKapat: f, refSinirEtkin: "inverter_ac", setRefSinir: f, refSaatSonu: false, setRefSaatSonu: f, refMesaj: null, pilotKapi: f, pilotRef: f, edgeOlustur: f, edgeIptal: f, ...ek });
const kartlar = (html: string) => [...html.matchAll(/<h2 id="vs-kart-[a-z]+-baslik"><span class="ui-no">(\d)<\/span>([^<]+)<\/h2>/g)].map((m) => `${m[1]} ${m[2]}`);

// ---------------------------------------------------------------- 1) açılır liste
const SECENEK = [{ deger: "", etiket: "Hedef bağlantı seçilmedi" }, { deger: "scada", etiket: "SCADA dosyası", grup: "Kullanıma hazır" }, { deger: "v1", etiket: "SolarEdge V1 — devre dışı", grup: "Kurulum gerektiren protokoller", pasif: true },
  { deger: "bulut", etiket: "İnverter bulutu API", grup: "Kurulum gerektiren protokoller" }, { deger: "iec", etiket: "IEC 60870-5-104", grup: "Kurulum gerektiren protokoller" }];

test("açılır liste: Enter / boşluk / ok açar; oklar pasif seçeneği atlar; Enter seçer; Esc ve Tab seçmeden kapatır", () => {
  for (const tus of ["Enter", " ", "ArrowDown", "ArrowUp"]) assert.deepEqual(h.acilirTus({ acik: false, etkin: -1 }, tus, SECENEK, 1), { acik: true, etkin: 1, engelle: true }, `kapalıyken ${tus} açar ve seçili seçenekte başlar`);
  assert.deepEqual(h.acilirTus({ acik: false, etkin: -1 }, "Tab", SECENEK, 1), { acik: false, etkin: -1, engelle: false }, "kapalıyken Tab'a dokunulmaz");
  assert.equal(h.acilirTus({ acik: false, etkin: -1 }, "Enter", SECENEK, 2).etkin, 0, "seçili seçenek pasifse ilk seçilebilirde başlar");
  assert.equal(h.acilirTus({ acik: true, etkin: 1 }, "ArrowDown", SECENEK, 1).etkin, 3, "pasif seçenek atlanır");
  assert.equal(h.acilirTus({ acik: true, etkin: 3 }, "ArrowUp", SECENEK, 1).etkin, 1);
  assert.equal(h.acilirTus({ acik: true, etkin: 4 }, "ArrowDown", SECENEK, 1).etkin, 4, "uçta kalır, başa sarmaz");
  assert.equal(h.acilirTus({ acik: true, etkin: 3 }, "Home", SECENEK, 1).etkin, 0); assert.equal(h.acilirTus({ acik: true, etkin: 0 }, "End", SECENEK, 1).etkin, 4);
  assert.deepEqual(h.acilirTus({ acik: true, etkin: 3 }, "Enter", SECENEK, 1), { acik: false, etkin: -1, sec: 3, engelle: true });
  assert.deepEqual(h.acilirTus({ acik: true, etkin: 4 }, " ", SECENEK, 1), { acik: false, etkin: -1, sec: 4, engelle: true });
  assert.equal(h.acilirTus({ acik: true, etkin: 2 }, "Enter", SECENEK, 1).sec, undefined, "pasif seçenek seçilemez");
  assert.deepEqual(h.acilirTus({ acik: true, etkin: 3 }, "Escape", SECENEK, 1), { acik: false, etkin: -1, engelle: true });
  assert.deepEqual(h.acilirTus({ acik: true, etkin: 3 }, "Tab", SECENEK, 1), { acik: false, etkin: -1, engelle: false }, "Tab seçimi değiştirmeden kapatır, odak ilerler");
});

test("açılır liste: yazarak atlama Türkçe harf kuralıyla; yerleşim altta yer yoksa yukarı ve görünür alanın içinde", () => {
  assert.equal(h.acilirYaziyla(SECENEK, 0, "i"), 3, "«i» → «İnverter…»"); assert.equal(h.acilirYaziyla(SECENEK, 3, "i"), 4, "aynı harf bir sonraki eşleşmeye: «IEC…» (noktalı / noktasız i eş)");
  assert.equal(h.acilirYaziyla(SECENEK, 0, "ı"), 3); assert.equal(h.acilirYaziyla(SECENEK, 4, "İ"), 3, "sondan başa döner");
  assert.equal(h.acilirYaziyla(SECENEK, 0, "sc"), 1); assert.equal(h.acilirYaziyla(SECENEK, 0, "so"), 0, "pasif seçeneğe atlamaz");
  assert.equal(h.acilirYaziyla(SECENEK, 1, "z"), 1, "eşleşme yoksa yerinde kalır");
  const gorunum = { genislik: 1440, yukseklik: 900 };
  const asagi = h.acilirKonum({ left: 300, top: 200, bottom: 232, width: 240 }, gorunum, { genislik: 240, dogalYukseklik: 325 });
  assert.deepEqual([asagi.yukari, asagi.top, asagi.left, asagi.minWidth], [false, 236, 300, 240]); assert.equal(asagi.maxHeight, 380, "tavan 380 px: sekiz seçenekli liste kaydırmasız sığar");
  const yukari = h.acilirKonum({ left: 300, top: 840, bottom: 872, width: 240 }, gorunum, { genislik: 240, dogalYukseklik: 131 });
  assert.equal(yukari.yukari, true, "altta 16 px var, üstte 828"); assert.equal(yukari.top, 840 - 4 - 131); assert.ok(yukari.top >= 12 && yukari.top + 131 <= 900);
  const kenar = h.acilirKonum({ left: 1300, top: 200, bottom: 232, width: 120 }, gorunum, { genislik: 300, dogalYukseklik: 100 });
  assert.equal(kenar.left, 1440 - 300 - 12, "sağ kenardan taşmaz");
  const kisik = h.acilirKonum({ left: 10, top: 300, bottom: 332, width: 200 }, { genislik: 800, yukseklik: 500 }, { genislik: 200, dogalYukseklik: 600 });
  assert.equal(kisik.yukari, true); assert.equal(kisik.maxHeight, 288, "sığmayan liste kalan yere sıkışır ve kendi içinde kayar");
});

test("açılır liste (çizim): kapalıyken düğme birleşik kutudur; menü yalnız açıkken ve sayfa gövdesinde çizilir; yerel select yok", () => {
  const html = ciz(A.Acilir, { value: "scada", onChange: f, secenekler: SECENEK, "aria-label": "Hedeflenen veri kaynağı" });
  assert.match(html, /^<button type="button" class="ui-girdi ui-acilir" role="combobox" aria-haspopup="listbox" aria-expanded="false" aria-controls="[^"]+" aria-label="Hedeflenen veri kaynağı">/);
  assert.match(html, /<span class="ui-acilir-deger">SCADA dosyası<\/span>/); assert.doesNotMatch(html, /role="listbox"|<select|aria-activedescendant/);
  const kaynak = oku("../../src/ui/Acilir.tsx");
  assert.match(kaynak, /\{d\.acik && createPortal\(\n\s+<div ref=\{menu\} id=\{menuId\} className="ui-menu" role="listbox"/, "menü gövdeye bağlanır: kart ve kaydırma kapsayıcıları kırpamaz");
  assert.match(kaynak, /role="option" aria-selected=\{i === secili\} aria-disabled=\{s\.pasif \|\| undefined\}/); assert.match(kaynak, /role="group" aria-labelledby=\{`\$\{kimlik\}g\$\{n\}`\}/);
  assert.match(kaynak, /onKeyUp=\{\(e\) => \{ if \(e\.key === " "\) e\.preventDefault\(\); \}\}/, "boşluk tuşu ayrıca tıklama üretmez");
  assert.match(kaynak, /if \(s\.deger !== value\) onChange\(s\.deger\);/, "aynı değer yeniden seçilince olay yayılmaz");
  assert.doesNotMatch(yorumsuz(kaynak), /<select|\.css"/);
});

// ---------------------------------------------------------------- 2) hedef bağlantı formu ve eylem düğmeleri
test("hedef formu: sunucu kaydından dolar, aynı gövdeyle kaydedilir; değişiklik yokken gövde aynıdır", () => {
  assert.deepEqual(h.hedefFormu(null), h.HEDEF_FORMU_BOS); assert.deepEqual(h.baglantiFormu(null), h.BAGLANTI_FORMU_BOS);
  const kayit = { ...VY, beyan: { tur: "modbus_sunspec", saglayici: "SMA", periyot_dk: 15, salt_okuma_onayi: true, not: null, beyan_zamani: "", ornekleme_acik: true, baglanti: { host: "evirici-1.saha", port: 502, birim: 3, zaman_asimi_sn: 10, profil: "sunspec", cihazlar: [{ birim: 4 }, { birim: 5 }] } } } as never;
  const vyf = h.hedefFormu(kayit), vyb = h.baglantiFormu(kayit);
  assert.deepEqual(vyf, { tur: "modbus_sunspec", saglayici: "SMA", periyot: "15", onay: true, not: "", cekis: true, startdt: false });
  assert.deepEqual(vyb, { host: "evirici-1.saha", port: "502", birim: "3", zaman: "10", profil: "sunspec", ca: "1", cihazlar: "4, 5" });
  assert.deepEqual(h.hedefGovdesi(vyf, vyb), { tur: "modbus_sunspec", saglayici: "SMA", periyot_dk: 15, salt_okuma_onayi: true, not: null, ornekleme_acik: true, startdt_onayi: false, iec104: null,
    baglanti: { host: "evirici-1.saha", port: 502, birim: 3, zaman_asimi_sn: 10, profil: "sunspec", cihazlar: [{ birim: 4 }, { birim: 5 }] } });
  assert.equal(h.hedefDegisti(vyf, vyb, kayit), false); assert.equal(h.hedefDegisti(vyf, { ...vyb, port: "503" }, kayit), true); assert.equal(h.hedefDegisti({ ...vyf, cekis: false }, vyb, kayit), true);
  const iec = h.hedefGovdesi({ ...h.HEDEF_FORMU_BOS, tur: "iec104", onay: true, startdt: true }, { ...h.BAGLANTI_FORMU_BOS, host: " rtu-1.saha ", port: "2404", ca: "7" });
  assert.deepEqual([iec.startdt_onayi, iec.iec104, iec.baglanti?.host, iec.baglanti?.birim, iec.baglanti?.profil], [true, { ca: 7 }, "rtu-1.saha", null, null], "IEC 104: ortak adres ve STARTDT onayı; Modbus alanları gitmez");
  assert.equal(h.hedefGovdesi({ ...h.HEDEF_FORMU_BOS, tur: "scada_dosya" }, { ...h.BAGLANTI_FORMU_BOS, host: "rtu-1.saha" }).baglanti, null, "dosya kaynağında adres gönderilmez");
  assert.equal(JSON.stringify(h.hedefGovdesi(h.HEDEF_FORMU_BOS, h.BAGLANTI_FORMU_BOS)).includes("kimlik"), false, "kimlik bilgisi bu gövdede yok");
  assert.match(oku("../../src/features/santralim/Santralim.tsx"), /api\.veriYoluAyarla\(plantId, sil \? \{ tur: null \} : hedefGovdesi\(vyf, vyb\)\)/, "ekran aynı gövdeyi gönderir (tek kaynak)");
});

test("eylem düğmeleri: kaydet yalnız hedef seçiliyken ve kayıttan fark varken; kaldır yalnız seçim ya da kayıt varken; sınama yalnız sınanabilir bağlantıda", () => {
  const taban = { vy: VY as never, vyf: h.hedefFormu(null), vyb: h.baglantiFormu(null), sinaniyor: false, kimlikDolu: false, kimlikKayitli: false, kimlikDegistir: false };
  const bos = h.hedefDugmeleri(taban);
  assert.deepEqual(bos, { kaydet: { pasif: true, ipucu: "Önce bir hedef seçin" }, kaldir: { gorunur: false }, sina: { eylem: null, pasif: true, etiket: "Bağlantıyı sına", ipucu: "Sınanacak cihaz bağlantısı tanımlı değil" } });
  const secildi = h.hedefDugmeleri({ ...taban, vyf: { ...taban.vyf, tur: "modbus_sunspec" } });
  assert.deepEqual([secildi.kaydet.pasif, secildi.kaldir.gorunur, secildi.sina.pasif], [false, true, true], "seçilen ama kaydedilmeyen hedef sınanamaz");
  const beyan = { tur: "modbus_sunspec", saglayici: null, periyot_dk: null, salt_okuma_onayi: true, not: null, beyan_zamani: "", baglanti: { host: "evirici-1.saha", port: 502, birim: 1 } };
  const kayitli = { ...VY, beyan } as never; const kf = { vy: kayitli, vyf: h.hedefFormu(kayitli), vyb: h.baglantiFormu(kayitli) };
  const hazir = h.hedefDugmeleri({ ...taban, ...kf });
  assert.deepEqual([hazir.kaydet, hazir.sina.eylem, hazir.sina.pasif, hazir.sina.etiket], [{ pasif: true, ipucu: "Kaydedilecek değişiklik yok" }, "cihaz", false, "Bağlantıyı sına"]);
  assert.equal(h.hedefDugmeleri({ ...taban, ...kf, sinaniyor: true }).sina.etiket, "Sınanıyor…"); assert.equal(h.hedefDugmeleri({ ...taban, ...kf, sinaniyor: true }).sina.pasif, true);
  const onaysiz = { ...VY, beyan: { ...beyan, salt_okuma_onayi: false } } as never;
  assert.match(h.hedefDugmeleri({ ...taban, vy: onaysiz, vyf: h.hedefFormu(onaysiz), vyb: h.baglantiFormu(onaysiz) }).sina.ipucu, /^Önce «yalnızca veri okunmasını onaylıyorum»/);
  const iec = (ek: Record<string, unknown>) => { const v = { ...VY, beyan: { ...beyan, tur: "iec104", ...ek } } as never; return h.hedefDugmeleri({ ...taban, vy: v, vyf: h.hedefFormu(v), vyb: h.baglantiFormu(v) }).sina.etiket; };
  assert.equal(iec({}), "Ulaşılabilirliği sına"); assert.equal(iec({ startdt_onayi: true, nokta_tablosu: [{ ioa: 1, alan: "guc_w", carpan: 1, ad: null }] }), "Noktaları oku");
  const bulut = { ...VY, beyan: { ...beyan, tur: "inverter_bulut_api", saglayici: "fusionsolar", baglanti: null } } as never; const bf = { vy: bulut, vyf: h.hedefFormu(bulut), vyb: h.baglantiFormu(bulut) };
  assert.deepEqual([h.hedefDugmeleri({ ...taban, ...bf }).sina.eylem, h.hedefDugmeleri({ ...taban, ...bf }).sina.pasif, h.hedefDugmeleri({ ...taban, ...bf, kimlikDolu: true }).sina.pasif], ["bulut", true, false], "bulut sınaması kimlik alanları dolunca");
  assert.equal(h.hedefDugmeleri({ ...taban, ...bf, kimlikDolu: true, kimlikKayitli: true }).sina.eylem, null, "kimlik kayıtlıyken ayrı sınama düğmesi yok");
  assert.equal(h.hedefDugmeleri({ ...taban, ...bf, kimlikDolu: true, kimlikKayitli: true, kimlikDegistir: true }).sina.eylem, "bulut");
});

// ---------------------------------------------------------------- 3) özet şeridi
test("özet şeridi: dört hücre gerçek yanıttan; yükleniyor ve okunamadı durumları sayı uydurmaz", () => {
  const dolu = h.ozetSeridi({ vy: VY as never, vyDurum: "tamam", pilotHaz: PILOT_HAZ as never, sens: SENS as never, pilot: PILOT as never, edge: EDGE as never });
  assert.deepEqual(dolu.map((x) => [x.kod, x.ad, x.deger, x.alt]), [
    ["kaynak", "Veri kaynağı", "SCADA dosyası", `Son ölçüm: ${h.gunKisa("2026-10-22T20:00:00+00:00")} · +1 kaynak`],
    ["kunye", "Santral bilgileri", "1 / 6 onaylı", "1 eksik · 1 varsayılan · 2 onay bekliyor · 1 onay yenilenmeli"],
    ["sensor", "Sensör envanteri", "1 sensör", "Düzlem-içi ışınım"],
    ["saha", "Canlı saha bağlantısı", "Saha veri toplayıcısı tanımlı", "4 açık ön şart"]]);
  assert.deepEqual(dolu[0].rozet, { metin: "17 gün eski", ton: "notr" }, "şeritte uzun veri cümlesi değil, tek satırlık kısa durum");
  const kaynak = (ek: Record<string, unknown>) => h.kisaTazelik({ ...VY.etkin[0], ...ek } as never);
  assert.deepEqual([kaynak({ yas_saat: 391 }).metin, kaynak({ yas_saat: 5.2 }).metin, kaynak({ yas_saat: 0.2 }).metin, kaynak({ yas_saat: null }).metin], ["16 gün eski", "5 saat eski", "1 saat eski", "dosya yüklemesi"]);
  assert.deepEqual(kaynak({ tazelik: "dosya_eski", yas_saat: 2184 }), { metin: "91 gün eski", ton: "uyari" });
  assert.deepEqual([kaynak({ tazelik: "guncel" }), kaynak({ tazelik: "guncel", birim_dogrulandi: false }), kaynak({ tazelik: "gecikmis" }), kaynak({ tazelik: "yok" }), kaynak({ tanimli: false, tazelik: "guncel" })],
    [{ metin: "güncel", ton: "ok" }, { metin: "güncel", ton: "notr" }, { metin: "gecikmiş", ton: "uyari" }, { metin: "veri yok", ton: "notr" }, { metin: "tanımlı değil", ton: "notr" }]);
  for (const e of [{ yas_saat: 391 }, { tazelik: "dosya_eski", yas_saat: 99999 }, { tazelik: "gecikmis" }, { tanimli: false }]) assert.ok(kaynak(e).metin.length <= 16 && !kaynak(e).metin.includes("·"), "tek kısa ifade");
  const bos = h.ozetSeridi({ vy: null, vyDurum: "bekliyor", pilotHaz: undefined, sens: null, pilot: null, edge: null });
  assert.deepEqual(bos.map((x) => x.deger), ["—", "—", "—", "—"]); assert.deepEqual(bos.map((x) => x.alt), ["yükleniyor…", "yükleniyor…", "yükleniyor…", "ön şart bilgisi yok"]);
  assert.equal(h.ozetSeridi({ vy: null, vyDurum: "hata", pilotHaz: null, sens: null, pilot: null, edge: null })[0].alt, "bilgi alınamadı");
  assert.equal(h.ozetSeridi({ vy: { ...VY, etkin: [] } as never, vyDurum: "tamam", pilotHaz: undefined, sens: null, pilot: null, edge: null })[0].deger, "Veri gelmedi");
  const veriGeliyor = { toplayicilar: [{ ...EDGE.toplayicilar[0], son_gorulme: "2026-11-09T10:00:00+00:00" }] };
  assert.equal(h.ozetSeridi({ vy: null, vyDurum: "tamam", pilotHaz: undefined, sens: null, pilot: { ...PILOT, p0_acik: [] } as never, edge: veriGeliyor as never })[3].deger, "Saha veri toplayıcısı veri gönderiyor");
  assert.equal(h.ozetSeridi({ vy: null, vyDurum: "tamam", pilotHaz: undefined, sens: null, pilot: { ...PILOT, p0_acik: [] } as never, edge: { toplayicilar: [] } })[3].alt, "ön şartlar tamam");
});

// ---------------------------------------------------------------- 4) santral bilgileri, ön şartlar, protokol notu
test("santral bilgileri satırı: onaylı alanda iş yok; yazılabilir alan düzenlenir; beyan tek tıkla onaylanır; kalanı tarihli bilgiden girilir", () => {
  const a = PILOT_HAZ.kunye.alanlar as never as Record<string, { durum: string; deger: unknown }>;
  assert.deepEqual(Object.keys(a).map((ad) => h.kunyeIslemi(ad, a[ad] as never)), ["duzenle", "onayla", "duzenle", "tarihli", "onayli", "duzenle"]);
  assert.equal(h.kunyeIslemi("bifasiyal", { ...a.bifasiyal, deger: null } as never), "tarihli", "değeri olmayan beyan onaylanamaz");
  assert.deepEqual(Object.values(a).map((x) => h.kunyeDegeri(x as never)), ["çift yüzlü", "evet", "sabit eğim", null, "tesis brüt AC", "18.03.2024"], "ISO gün Türkçe rapor biçiminde gösterilir");
  assert.deepEqual([h.tarihTr("2024-03-18"), h.tarihTr("2024-03-18T10:00:00"), h.tarihTr("tesis brüt AC"), h.tarihTr("")], ["18.03.2024", "2024-03-18T10:00:00", "tesis brüt AC", ""], "yalnız tam ISO gün çevrilir");
  assert.deepEqual(Object.values(a).map((x) => h.kunyeKaynagi(x as never)), ["santral kaydı", "santral kaydı", "varsayılan", "tarihli santral bilgisi", "tarihli santral bilgisi", "tarihli santral bilgisi"], "her satırın kaynak etiketi var");
  assert.equal(h.kunyeKaynagi({ ...a.izleyici, durum: "beyan" } as never), "kaynak belirtilmemiş");
  assert.match(oku("../../src/features/santralim/VeriSaha.tsx"), /onClick=\{\(\) => pilotOnayla\(ad, girdi \|\| String\(a\.deger\)\)\}/, "sunucuya giden değer ham kalır (ISO)");
  assert.deepEqual(h.kunyeSayimi(a as never), { toplam: 6, onayli: 1, ozet: "1 eksik · 1 varsayılan · 2 onay bekliyor · 1 onay yenilenmeli" });
  assert.deepEqual(h.KUNYE_ROZET.eski, { etiket: "Onay yenilenmeli", ton: "uyari" }); assert.equal(h.KUNYE_SECENEK.panel_tipi.secenekler.length, 2);
  assert.equal(h.eskiAlanMi({ deger: "2024-03-18", teknik_kaynak: "params_json.isletmeye_giris" }), true);
});

test("ön şartlar: kod şartının görünür metni müşteri dilinde (sürüm ve test atfı yok); gruplar saha / kod / markaya özgü", () => {
  const g = h.sartGruplari(PILOT.kapilar as never);
  assert.deepEqual([g.saha.map((k) => k.kod), g.kod.map((k) => k.kod), g.marka.map((k) => k.kod)], [["G01", "G02", "G03", "G04", "G10"], ["G05", "G06"], ["G07", "G08", "G09"]]);
  for (const k of g.kod) { const m = h.sartMetni(k); assert.doesNotMatch(m, /v2\.\d|PVQuant testleri|mühür|sentinel|MBAP/, k.kod); assert.ok(m.length > 60 && m.endsWith(".")); }
  assert.equal(h.sartMetni({ kod: "G77", kaynak: "kod", aciklama: "Yeni denetim — PVQuant testleri (v3.001)." }), "Yeni denetim.", "sözlükte olmayan kod şartında test atfı kırpılır");
  assert.equal(h.sartMetni(PILOT.kapilar[0] as never), "Gerçek cihaz ve tam profil açıklaması.", "saha şartında sunucunun açıklaması aynen");
  assert.match(h.KOD_SARTI_DURUMU, /geçti · gerçek cihazda doğrulanmadı$/, "kod denetimi geçti ≠ gerçek cihazda doğrulandı");
});

test("protokol notu: cümlelere ayrılır (kısaltma ve sürüm numarasında bölünmez); yinelenen «SolarEdge V1» uyarısı tek yerde kalır", () => {
  assert.deepEqual(h.cumleler(VY.not), ["Dosya kaynakları geçmişe dönük çalışır.", "Bulut bağlantıları anahtarla sınanır (ör. FusionSolar V2.0).", "SolarEdge V1 API 3 Kasım 2026'da kapandı; o bağlantı devre dışı.", "Diğer protokoller için gerekenler listelenir.", "Bu liste ne gerektiğini söyler, tarih vermez."]);
  // çekmece: kapanan bağlantının uyarısı genel maddelerden çıkar ve kendi bloğunda bir kez; «Bu liste…» önceki maddeye eklenir
  const sicilNotu = VY.bulut.saglayicilar[1].not;
  assert.deepEqual(h.protokolKurallari(VY.not, sicilNotu), { maddeler: ["Dosya kaynakları geçmişe dönük çalışır.", "Bulut bağlantıları anahtarla sınanır (ör. FusionSolar V2.0).", "Diğer protokoller için gerekenler listelenir. Bu liste ne gerektiğini söyler, tarih vermez."], kapanan: { baslik: "SolarEdge V1", metin: sicilNotu } });
  assert.deepEqual(h.protokolKurallari(VY.not).kapanan, { baslik: "SolarEdge V1", metin: "SolarEdge V1 API 3 Kasım 2026'da kapandı; o bağlantı devre dışı." }, "sicil notu yoksa genel nottaki cümle bloğa taşınır");
  assert.deepEqual(h.protokolKurallari("Tek kural. Bu ek açıklamadır."), { maddeler: ["Tek kural. Bu ek açıklamadır."], kapanan: null }); assert.deepEqual(h.protokolKurallari("Bu ilk cümledir. İkinci."), { maddeler: ["Bu ilk cümledir.", "İkinci."], kapanan: null });
  assert.deepEqual(h.protokolKurallari(null), { maddeler: [], kapanan: null });
  assert.deepEqual(h.cumleler("Sağlayıcı adı ör. Deye Cloud yazılır. Port 502. Sonra sınanır."), ["Sağlayıcı adı ör. Deye Cloud yazılır.", "Port 502.", "Sonra sınanır."]);
  assert.deepEqual(h.cumleler(""), []); assert.deepEqual(h.cumleler(null), []); assert.deepEqual(h.cumleler("Tek cümle"), ["Tek cümle"]);
  assert.equal(h.tekilNot(VY.not, VY.yollar[2].not), "Beş bulut bağlantısı hazırlandı. GoodWe anahtar gelince.");
  assert.equal(h.tekilNot(VY.not, YETENEK.ozet), "Giriş sınanır.");
  assert.equal(h.tekilNot("Genel not.", VY.yollar[2].not), VY.yollar[2].not, "genel kurallarda yoksa uyarı seçili kaynağın notunda kalır");
  assert.equal(h.tekilNot(VY.not, null), "");
});

// ---------------------------------------------------------------- 5) sekmenin çizimi
test("sekme (çizim): özet şeridi + beş numaralı kart; beşinci kart kapalı başlar; yerel select ve prototip kalıntısı yok", () => {
  const html = ciz(V.VeriSahaSekmesi, OZELLIK()); const m = metin(html);
  assert.deepEqual(kartlar(html), ["1 Veri kaynakları ve bağlantı durumu", "2 Kaynak kıyası ve cihaz durumu", "3 Santral bilgileri ve onay durumu", "4 Sensörler ve kalibrasyon", "5 Sahaya bağlantı ön şartları ve saha veri toplayıcısı"]);
  assert.equal((html.match(/<button type="button" class="vs-ozet-hucre">/g) ?? []).length, 4);
  for (const p of ["Veri kaynağı SCADA dosyası 17 gün eski Son ölçüm:", "Santral bilgileri 1 / 6 onaylı", "Sensör envanteri 1 sensör Düzlem-içi ışınım", "Canlı saha bağlantısı Saha veri toplayıcısı tanımlı 4 açık ön şart"]) assert.ok(m.includes(p), `şerit: ${p}`);
  assert.doesNotMatch(html, /<select/); assert.equal((html.match(/role="combobox"/g) ?? []).length, 5, "hedef, kıyas sınırı, sensör türü / ölçümü / sınıfı (Kart 5 kapalı)");
  // Kart 1: defter tablosu, bağlantılar, pasif eylemler, kapalı çekmece
  assert.match(html, /<b>Tablo 1\.1<\/b><span>Veri kaynakları defteri<\/span>/); assert.match(html, /<table class="veri takvim snt-defter">/);
  for (const b of ['href="#veri/a1">Veri yükleme</a>', 'href="#sayac/a1">Sayaç</a>', 'href="#mutabakat/a1">Uzlaştırma</a>']) assert.ok(html.includes(b), b);
  assert.match(m, /Geçerli ölçüm 14\.812 saat · şüpheli 3\.210 saat/);
  assert.match(html, /<button type="button" class="ui-dugme ana" disabled="" title="Önce bir hedef seçin">Ayarları kaydet<\/button><button type="button" class="ui-dugme" disabled="" title="Sınanacak cihaz bağlantısı tanımlı değil">Bağlantıyı sına<\/button><\/div>/, "hedef yokken kaydet ve sına pasif, «Seçimi kaldır» yok");
  assert.match(m, /Bir hedef seçin: yalnız o kaynağın gereksinimleri burada görünür\./);
  assert.match(html, /<details class="ui-cekmece"><summary>.*?Tüm protokol kuralları<\/summary>/); assert.doesNotMatch(html, /<details[^>]* open/);
  // defter kartın tepesinde tek gösterim; altında ince çizgiyle ayrılan iki sütun (yeni bağlantı | gereksinimler); en altta kurallar çekmecesi
  assert.doesNotMatch(html, /Etkin veri kaynakları|vs-kaynak-satir/, "yinelenen etkin kaynak listesi yok");
  const sira = ["Tablo 1.1", "Geçerli ölçüm", "Yeni veri bağlantısı", "Bağlantı gereksinimleri", "Tüm protokol kuralları"].map((x) => m.indexOf(x)); assert.ok(sira.every((x, i) => x > 0 && (i === 0 || x > sira[i - 1])), `Kart 1 sırası: ${sira}`);
  assert.match(html, /<div class="ui-govde vs-iki ui-ayrac">\s*<fieldset class="rol-alan"><div class="ui-bolum-ad">Yeni veri bağlantısı<\/div>/);
  assert.equal((m.match(/3 Kasım 2026/g) ?? []).length, 1, "kapanan API uyarısı tek yerde");
  assert.match(html, /<div><h5>Yalnızca okuma onayı<\/h5><p>[^<]+<\/p><\/div><div><h5>SolarEdge V1<\/h5><p>SolarEdge V1 Monitoring API 3 Kasım 2026&#x27;da kapatıldı; site API anahtarları geçersiz\. V2 filo anahtarı bağlantısı ayrı kayıttır\.<\/p><\/div>/, "uyarı sağ sütunda, okuma onayının altında kendi bloğunda");
  assert.match(html, /<h5>Genel kurallar<\/h5><ul><li>Dosya kaynakları geçmişe dönük çalışır\.<\/li><li>[^<]+<\/li><li>Diğer protokoller için gerekenler listelenir\. Bu liste ne gerektiğini söyler, tarih vermez\.<\/li><\/ul>/, "genel maddelerde uyarı yok; «Bu liste…» önceki maddede");
  // Kart 2: canlı saat yokken tek satır
  assert.match(m, /Son 7 günde «inverter AC çıkışı» sınırında canlı okumadan türetilmiş saat yok\. Modbus \/ SunSpec ya da IEC 104 çekişi açıldığında/); assert.doesNotMatch(html, /vs-olcutler|Tablo 2\.1/);
  // Kart 3: dört sütun, satır başına ⓘ yok, işlemler
  assert.match(html, /<thead><tr><th>Parametre<\/th><th>Değer ve Kaynak<\/th><th>Durum<\/th><th>İşlem<\/th><\/tr><\/thead>/);
  assert.equal((html.split('id="vs-kart-kunye"')[1].split('id="vs-kart-sensor"')[0].match(/class="ui-bilgi"/g) ?? []).length, 1, "açıklama yalnız kart başlığında");
  assert.match(html, /<button type="button" class="ui-dugme kucuk">Doğru, onayla<\/button>/); assert.match(html, /<button type="button" class="ui-baglanti">Tarihli santral bilgilerinden gir →<\/button>/);
  assert.match(m, /AC sınırı Girilmemiş · tarihli santral bilgisi Eksik Tarihli santral bilgilerinden gir →/); assert.match(m, /Devreye alma tarihi 18\.03\.2024 · tarihli santral bilgisi Farklı tarih de kayıtlı: 01\.04\.2024/, "tarihler Türkçe biçimde");
  assert.match(m, /İzleyici sabit eğim · varsayılan Varsayılan/, "varsayılan değerde de kaynak etiketi var"); assert.doesNotMatch(m, /2024-03-18|2024-04-01/);
  assert.match(html, /<table class="ui-tablo kart-ici vs-kunye-tablo"><colgroup><col class="vs-sut-ad"\/><col\/><col class="vs-sut-durum"\/><col class="vs-sut-islem"\/><\/colgroup>/);
  assert.match(m, /Devreye alma \/ kapasite Yeterli ölçüm yok: 2 ay \(en az 15 günlü\), hüküm için 3 ay gerekir Yetersiz veri/);
  assert.doesNotMatch(m, /6 alanın 1'i doğrulandı|Eksik ve varsayılan alanlar onaylanamaz/, "tablonun altında kural paragrafı yok: kurallar başlıktaki açıklama kutusunda");
  assert.match(html, /<span class="ui-rozet">1 \/ 6 onaylı · 1 eksik · 1 varsayılan · 2 onay bekliyor · 1 onay yenilenmeli<\/span>/, "sayım kart başlığının sağında");
  assert.match(html.split('id="vs-kart-kunye"')[1].split('id="vs-kart-sensor"')[0], /<\/table><\/div><\/section><section class="ui-kart[^"]*" $/, "kart tabloyla biter");
  assert.doesNotMatch(html, /params_json|teknik_kaynak/, "teknik kaynak görünür yüzeyde ya da nitelikte yok");
  // Kart 4: gerçek tarih girdisi ve birincil düğme
  assert.match(html, /<input class="ui-girdi tarih-bos" type="date" value=""\/>/); assert.match(html, /<button type="button" class="ui-dugme ana">\+ Sensör ekle<\/button>/);
  assert.match(html, /<\/table><\/div><div class="vs-sensor-ekle">\s*<div class="vs-alt-baslik">Yeni sensör ekle<\/div><div class="vs-sensor-form">/, "envanter tablosu ile ekleme formu iki ayrı bölge; form açık (tıklama kapısı yok)");
  assert.match(m, /Kipp & Zonen SMP10 · SMP10-2241 A .* Vade yaklaşıyor \(45 gün\) Kaldır/); assert.match(m, /Periyot \[ay\]/);
  // Kart 5: kapalı; başlıkta canlı durum çipleri
  assert.doesNotMatch(html, /id="vs-saha-govde"|vs-sartlar/); assert.match(html, /aria-expanded="false" aria-controls="vs-saha-govde"><span>Kurulumu aç<\/span>/);
  assert.match(m, /İleri kurulum 1 \/ 5 saha ön şartı Referans CSV yok 1 etkin saha veri toplayıcısı Kurulumu aç/);
  for (const yok of [/Prototip/, /Sıfırla/, /Örnek canlı veri/, /Boş durum/, /örnek veri/i, /pvqt_/, /v2\.5\d\d/, /her mühürde/]) assert.doesNotMatch(html, yok, `prototip ya da iç dil kalıntısı: ${yok}`);
});

test("Kart 1: etkin kaynakların tek gösterimi defter tablosudur; dosya adı, santral kimliği, bağlantı ve son sorgu sonucu satırın alt satırlarında", () => {
  const satirlar = k.veriDefteri(VY.etkin as never);
  assert.deepEqual(satirlar.map((x) => [x.kaynak, x.baglantiNotu, x.saglikNotu]), [
    ["SCADA dosyası", ["edikli_2026-10-22.csv"], ["geçmişe dönük dosya"]],
    ["EPİAŞ Şeffaflık", ["santral kimliği 2579"], ["11 gündür yeni veri yok", `son sorgu ${h.gunKisa("2026-11-08T02:18:00+00:00")}: çekiş başarılı, EPİAŞ'ta yeni kayıt yok`]],
    [null, [], []]]);
  const sade = k.veriDefteri([{ ...VY.etkin[1], ayrinti: null, baglanti: null, cekis: null, veri_etiketi: "gecikmiş" }] as never)[1];
  assert.deepEqual([sade.baglantiNotu, sade.saglikNotu], [[], []], "ayrıntı yoksa alt satır yok; veri cümlesi sağlık etiketini yinelemez");
  const sorgusuz = k.veriDefteri([{ ...VY.etkin[1], cekis: null }] as never)[1];
  assert.deepEqual(sorgusuz.saglikNotu, ["11 gündür yeni veri yok", `bağlantı: son sorgu başarılı · ${h.gunKisa("2026-11-08T05:00:00+00:00")}`], "son sorgu satırı yoksa bağlantı sonucu Sağlık altında görünür (bilgi kaybolmaz)");
  const html = ciz(V.VeriSahaSekmesi, OZELLIK({ defterTablosu: createElement(P.VeriDefteri as never, { satirlar, tz: "Europe/Istanbul" } as never) })); const m = metin(html);
  assert.match(html, /<td>SCADA dosyası<span class="snt-defter-alt">dosya kaynağı · edikli_2026-10-22\.csv<\/span><\/td>/, "kimlik bilgisi Bağlantı altında tek satır");
  assert.match(html, /<td>EPİAŞ Şeffaflık<span class="snt-defter-alt">platform bağlantısı · santral kimliği 2579<\/span><\/td>/);
  const epias = html.slice(html.indexOf("EPİAŞ / Uzlaştırma"), html.indexOf("Sayaç / İnvertör")); const sorguGunu = h.gunKisa("2026-11-08T02:18:00+00:00");
  assert.equal(epias.split(sorguGunu).length - 1, 1, "aynı satırda son sorgu tarihi bir kez"); assert.equal((metin(epias).match(/son sorgu/g) ?? []).length, 1, "aynı satırda son sorgu sonucu bir kez");
  assert.match(html, /<span class="rozet rozet-kucuk rozet-uyari" title="11 gündür yeni veri yok">gecikmiş<\/span><span class="snt-defter-alt">11 gündür yeni veri yok<\/span><span class="snt-defter-alt">son sorgu [^<]+: çekiş başarılı, EPİAŞ&#x27;ta yeni kayıt yok<\/span>/);
  for (const bilgi of [/edikli_2026-10-22\.csv/g, /santral kimliği 2579/g, /çekiş başarılı, EPİAŞ'ta yeni kayıt yok/g, /11 gündür yeni veri yok/g]) assert.equal((m.match(bilgi) ?? []).length, 1, `${bilgi}: bir kez (kayıp yok, yineleme yok)`);
  assert.deepEqual([...html.matchAll(/<th>([^<]*)<\/th>/g)].map((x) => x[1]).slice(0, 6), ["Kaynak", "Bağlantı", "Son paket", "Son ölçüm", "Gecikme", "Sağlık"]);
  const veri = yorumsuz(oku("../../src/features/santralim/VeriSaha.tsx"));
  assert.doesNotMatch(veri, /vy\.etkin\.map\(|Etkin veri kaynakları/, "kaynaklar sunum dosyasında ikinci kez listelenmez");
  assert.match(veri, /\{vy && vy\.etkin\.length === 0 && <p className="ui-ipucu">Henüz veri gelmedi:/, "hiç kaynak yokken yönlendirme defterin altında");
});

test("Kart 5 (kaynak): toplayıcı anahtarı düğmesi her durumda birincil ve kendi genişliğinde; salt okuma notu düğmenin altında", () => {
  const veri = oku("../../src/features/santralim/VeriSaha.tsx"), css = oku("../../src/features/santralim/veriSaha.css");
  const uiCss = oku("../../src/ui/ui.css");   // Faz 2 Adım 3: ortak bileşen kuralları (onay kutusu, odak halkası, kart gövdesi) buraya taşındı; kapsam .vs → .ui
  assert.match(veri, /<Dugme ana onClick=\{edgeOlustur\}>Saha veri toplayıcısı anahtarı üret<\/Dugme>\n\s+<\/fieldset>\n\s+<p className="ui-ipucu">Sunucu saha veri toplayıcısına komut göndermez; yalnızca okunan veriyi alır\. İptal edilen anahtarla gelen veri reddedilir\.<\/p>/);
  assert.match(css, /\.vs \.vs-alt-panel fieldset\.rol-alan > \.ui-dugme \{ justify-self: start; \}/, "ızgara hücresine yayılmaz");
  assert.match(veri, /<Bilgi etiket="Saha veri toplayıcısı ve anahtar güvenliği"[^\n]*<p>\{edge\.not\}<\/p><\/Bilgi>/, "sunucunun kendi notu açıklama kutusunda");
  assert.match(veri, /\{edge\.toplayicilar\.length === 0 \? <p className="ui-ipucu">Tanımlı saha veri toplayıcısı yok\.<\/p> : \(/, "boş ve dolu durumda aynı düğme ve aynı not");
  // beyan notu açıklama cümlesine eklenmez: altında kendi soluk satırı
  assert.match(veri, /<p className="vs-sart-acik" id=\{`vs-sart-\$\{k\.kod\}-acik`\}>\{sartMetni\(k\)\}<\/p>\n\s+\{k\.kaynak === "saha" && k\.not && <p className="vs-sart-beyan">Beyan notu: \{k\.not\}<\/p>\}/);
  assert.match(css, /\.vs \.vs-sart-beyan \{ grid-column: 2; font-size: var\(--tr-kunye\); color: var\(--ikincil\); \}/);
  // ilerleme çubuğu: 4 px, görünür iz, yüksek kontrastlı dolgu (iki temada jetondan)
  assert.match(css, /\.vs \.vs-ilerleme \{ flex: 1 1 240px; min-width: 120px; height: 4px; background: var\(--iz\); overflow: hidden; \}/); assert.match(css, /\.vs \.vs-ilerleme i \{ display: block; height: 100%; background: var\(--vurgu\);/);
  // Faz 2 Adım 1: iz rengi genel jeton (index.css); değerler aynı
  const genelCss = oku("../../src/index.css"); const acikta = (j: string, v: string) => new RegExp(`^:root \\{[^}]*?${j}: ${v};`), koyuda = (j: string, v: string) => new RegExp(`\\[data-tema="koyu"\\] \\{\\n[^}]*?${j}: ${v};`);
  assert.match(genelCss, acikta("--iz", "#D0D5DB"), "iz rengi açık temada tanımlı"); assert.match(genelCss, koyuda("--iz", "#4B5B75"), "iz rengi koyu temada tanımlı");
  // Kart 2 ölçüt şeridi (onaylı referans): büyük harfli mikro etiket üstte, kalın sayı altta
  assert.match(css, /\.vs \.vs-olcut \{ padding: 9px 12px 10px; min-width: 0; display: flex; flex-direction: column-reverse; gap: 2px; \}/); assert.match(css, /\.vs \.vs-olcut b \{ font-size: 18px; font-weight: 700; line-height: 1\.25; \}/);
  assert.match(css, /\.vs \.vs-olcut span \{ font-size: var\(--tr-mikro\); font-weight: 600; letter-spacing: \.05em; text-transform: uppercase; color: var\(--ikincil\); \}/); assert.match(css, /\.vs \.vs-olcut\.dikkat b \{ color: var\(--uyari-amber-metin\); \}/, "uyarı hücresinde sayı amber");
  assert.match(veri, /<div className="vs-olcut"><b>\{sayiTr\(golge\.ozet\.n_saat\)\}<\/b><span>saat<\/span><\/div>/, "işaretlemede sayı önce; görünüşte etiket üstte");
  assert.match(css, /\.vs table\.vs-kunye-tablo \{ table-layout: fixed; \}/); assert.match(css, /\.vs \.vs-sut-ad \{ width: 21%; \} \.vs \.vs-sut-durum \{ width: 160px; \} \.vs \.vs-sut-islem \{ width: 270px; \}/, "masaüstünde %21 · kalan · 160 px · 270 px");
  // görsel eşlik (referans görüntüler): nötr rapor tonları onaylı jetonlarla birebir; sekme içi kabuğun genişliğinde; genel stil sızmaz
  // Faz 2 Adım 1: palet genel jeton katmanında (index.css); sekmenin gördüğü değerler aynı
  for (const [j, v] of [["--kart", "#FFFFFF"], ["--dolgu", "#EDEFF1"], ["--dolgu-hafif", "#F4F5F7"], ["--metin", "#000000"], ["--ikincil", "#555555"], ["--silik", "#767676"], ["--kenar-guclu", "#AAAAAA"], ["--kenar", "#D0D5DB"], ["--kenar-hafif", "#E6E6E6"], ["--kenar-kontrol", "#777777"]]) assert.match(genelCss, acikta(j, v), `açık tema: yüzey, dolgu, mürekkep ve kural tonları (${j})`);
  for (const [j, v] of [["--kart", "#16253B"], ["--dolgu", "#20324C"], ["--dolgu-hafif", "#1B2B43"], ["--metin", "#F4F5F7"], ["--ikincil", "#D0D5DB"], ["--silik", "#A5ADBA"], ["--kenar-guclu", "#4B5B75"], ["--kenar", "#364863"], ["--kenar-hafif", "#2A3A54"], ["--kenar-kontrol", "#7C8BA4"]]) assert.match(genelCss, koyuda(j, v), `koyu tema: aynı aile tersine (${j})`);
  assert.doesNotMatch(css, /\n\.vs \{[^}]*max-width/, "sekme içi sekme çubuğuyla aynı genişlikte: sabit üst sınır yok");
  assert.match(css, /\.vs \.snt-defter \.rozet \{ padding: 1px 7px; border: 0; [^}]*font-family: var\(--font\); [^}]*letter-spacing: 0; \}/, "genel rozetin kenarlığı, yazı tipi ve harf aralığı sekmeye sızmaz");
  assert.match(css, /\.vs table\.veri\.snt-defter th, \.vs table\.veri\.snt-defter td \{ white-space: normal; padding: 8px 10px; /); assert.match(css, /\.vs table\.veri\.snt-defter thead th \{ padding: 6px 10px; /, "defter rapor tablosu ölçülerinde (başlık 6 / 10, hücre 8 / 10)");
  assert.match(css, /\.vs \.snt-defter-alt \{ display: block; margin-top: 2px; font-size: var\(--tr-kunye\); line-height: 1\.45; overflow-wrap: anywhere; \}/); assert.match(css, /\.vs \.snt-defter-alt, \.vs \.snt-defter-bos th, \.vs \.snt-defter-bos td \{ color: var\(--ikincil\); \}/, "alt satır ikincil mürekkepte");
  assert.match(css, /\.vs \.vs-sensor-ekle \{ padding: 14px 16px 16px; border-top: 1px solid var\(--bant-kenar\); background: var\(--bant\); /);
  // şeridin yüzeyi ve çizgisi: açıkta önceki değerler (nötr açık ton + yumuşak kural), koyuda kart yüzeyinden bir basamak yukarı (dolgu) + tablo kuralı
  assert.match(genelCss, /^:root \{[^}]*?--bant: #F4F5F7; --bant-kenar: #D0D5DB;/, "açık tema: şerit nötr açık ton + PDF soğuk gri kuralı"); assert.match(genelCss, /\[data-tema="koyu"\] \{\n[^}]*?--bant: #20324C; --bant-kenar: #4B5B75;/, "koyu tema: şerit kart yüzeyinden (#16253B) ayrışır"); assert.match(css, /\.vs \.vs-sensor-form \{ display: grid; grid-template-columns: repeat\(12, minmax\(0, 1fr\)\); gap: 10px 12px; align-items: end; \}/, "form kendi kutusunu çizmez: alanlar tabloyla aynı 16 px hizasında");
  assert.match(css, /\.vs \.ui-tablo \.vs-seri-kaynak \{ display: block; margin-top: 1px; font-size: 12px; font-weight: 400; line-height: 1\.35; color: var\(--ikincil\); white-space: nowrap; \}/, "kaynak, sayının altında kendi satırında; hücre sağa hizalı olduğu için o da sağda");
  assert.match(css, /\.vs \.ui-tablo\.vs-taban-hiza td \{ vertical-align: baseline; \}/, "iki satırlı hücre varken satırdaki sayılar aynı taban çizgisinde");
  // koyu temada onay kutusu: yerel girdi korunur, yalnız görünüşü çizilir; açık temada tarayıcının kendi kutusu kalır
  assert.match(uiCss, /\n\.ui input\[type="checkbox"\] \{ margin: 3px 0 0; width: 15px; height: 15px; accent-color: var\(--vurgu\); flex: none; \}/, "açık tema kuralı değişmedi");
  assert.equal((uiCss.match(/appearance: none/g) ?? []).length, 2, "görünüş sıfırlama yalnız bir kuralda (önekli + öneksiz)"); assert.match(uiCss, /\[data-tema="koyu"\] \.ui input\[type="checkbox"\] \{ -webkit-appearance: none; appearance: none; box-sizing: border-box; [^}]*border: 1px solid var\(--kenar-kontrol\); border-radius: var\(--r-etiket\); background: var\(--kart\); cursor: pointer; \}/, "boş kutu: girdi alanlarıyla aynı belirgin kenar");
  assert.match(uiCss, /\[data-tema="koyu"\] \.ui input\[type="checkbox"\]:checked \{ background: var\(--vurgu\); border-color: var\(--vurgu\); \}/); assert.match(uiCss, /\[data-tema="koyu"\] \.ui input\[type="checkbox"\]:checked::before \{ transform: scale\(1\); \}/, "işaretli kutu: dolu + onay imi");
  assert.match(uiCss, /\[data-tema="koyu"\] \.ui input\[type="checkbox"\]:not\(:disabled\):hover \{ border-color: var\(--metin\); \}/); assert.match(uiCss, /\[data-tema="koyu"\] \.ui input\[type="checkbox"\]:disabled \{ border-color: var\(--pasif-kenar\); background: var\(--pasif-zemin\); cursor: not-allowed; \}/);
  assert.match(uiCss, /\.ui :focus-visible \{ outline: 2px solid var\(--odak\); outline-offset: 2px; border-radius: 1px; \}/, "odak halkası onay kutusunda da geçerli");
  // Faz 2 Adım 3: yedi onay kutusunun dördü ortak OnayKutusu bileşeninden çizilir; bileşen de yerel <input type="checkbox"> basar (rol taklidi yok)
  assert.equal((veri.match(/type="checkbox"/g) ?? []).length + (veri.match(/<OnayKutusu[ >]/g) ?? []).length, 7, "onay kutuları yerel girdi olarak kalır");
  const onay = oku("../../src/ui/OnayKutusu.tsx"); assert.match(onay, /<input type="checkbox" \{\.\.\.girdi\} \/>/, "ortak bileşen yerel girdi basar"); assert.doesNotMatch(veri + onay, /role="checkbox"/);
  // özet şeridi etiketi: referans etiketiyle aynı ölçü, tek satır
  assert.match(css, /\.vs \.vs-ozet-deger \.ui-rozet \{ flex: none; padding: 1px 7px; border-radius: var\(--r-etiket\); font-size: 12px; font-weight: 600; line-height: 1\.55; white-space: nowrap; \}/); assert.match(css, /\.vs \.vs-ozet-deger \{ display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; font-size: 16px; font-weight: 700; line-height: 1\.35;/, "etiket değerle dikey ortalı");
  assert.match(uiCss, /\.ui \.ui-govde\.ui-ayrac \{ padding-top: 14px; border-top: 1px solid var\(--kenar\); \}/); assert.match(css, /\.vs \.ui-govde\.vs-defter-bolum \{ padding-bottom: 12px; \}/);
  // damga onayının açıklaması (taban koddaki ipucu metni) kaybolmaz: onay kutusunun yanındaki açıklama kutusunda
  assert.match(veri, /<OnayKutusu checked=\{refSaatSonu\} onChange=\{\(e\) => setRefSaatSonu\(e\.target\.checked\)\}> damga saat sonunu gösteriyor<\/OnayKutusu>\n\s+<Bilgi etiket="Saat sonu damgası ne demek" baslik="Saat sonu damgası"><p>Bazı portal dışa aktarımlarında zaman damgası saatin sonunu gösterir \(10:00 satırı 09:00–10:00 üretimidir\)\. İşaretlerseniz damgalar 1 saat geri alınır\.<\/p><\/Bilgi>/);
  assert.match(veri, /<details className="ui-cekmece">\n\s+<summary><OkSimgesi \/>Tüm protokol kuralları<\/summary>/, "protokol kuralları çekmecesi kapalı başlar (open yok)");
});

test("sekme (çizim): canlı kıyas verisi ölçüt şeridi ve olay adayları tablosuyla çizilir; saatlik tablo kapalı çekmecede", () => {
  const html = ciz(V.VeriSahaSekmesi, OZELLIK({ golge: { ...GOLGE_BOS, saatler: [SAAT], ozet: { n_saat: 3, n_tam: 2, n_kismi: 1, n_mevcut: 3, n_fark_05kwh: 2 } }, adaylar: ADAYLAR })); const m = metin(html);
  assert.equal((html.match(/<div class="vs-olcut(?: dikkat)?">/g) ?? []).length, 4); assert.match(m, /3 saat 2 tam saat ölçümü 1 kısmi saat \(üretim serisine yazılmadı\) 2 saatte fark > 0,5 kWh/);
  assert.match(html, /<b>Tablo 2\.1<\/b><span>Cihaz durumundan olay adayları<\/span><span class="ek">son 72 saat · 288 örnek<\/span>/);
  assert.match(m, /arıza \/ alarm SN-A 11-08 11:30 → 12:15 45 AC kesici açık kayıt yok/);
  assert.match(html, /<details class="ui-cekmece"><summary>.*?Saatlik kıyas tablosu <span class="ui-say">son 1 saat; özet yukarıda<\/span><\/summary>/);
  assert.match(m, /Modbus \/ SunSpec · SN-A kısmi saat ölçümü · sayac 2\.700,0 3\.590,0 SCADA dosyası −890,0 kısmi saat/);   // eksi işareti U+2212 (sayiTr)
  assert.match(html, /<td class="sayi">3\.590,0<span class="vs-seri-kaynak">SCADA dosyası<\/span><\/td><td class="sayi">−890,0<\/td>/, "üretim serisinin sayısı üst satırda sağa hizalı; satırın kaynağı altında (bilgi korunur)");
  assert.match(html, /<th class="sayi">Enerji <span class="ui-birim">\[kWh\]<\/span><\/th><th class="sayi">Üretim serisi <span class="ui-birim">\[kWh\]<\/span><\/th><th class="sayi">Fark <span class="ui-birim">\[kWh\]<\/span><\/th>/, "üç sayı sütunu da sağa hizalı; ek sütun yok");
  assert.match(html, /<table class="ui-tablo vs-taban-hiza">/);
  const kaynaksiz = ciz(V.VeriSahaSekmesi, OZELLIK({ golge: { ...GOLGE_BOS, saatler: [{ ...SAAT, mevcut: { ...SAAT.mevcut, kaynak: null } }, { ...SAAT, ts_utc: "2026-11-08T07:00:00+00:00", mevcut: null, fark_kwh: null }], ozet: { n_saat: 2, n_tam: 0, n_kismi: 2, n_mevcut: 1, n_fark_05kwh: 1 } }, adaylar: ADAYLAR }));
  assert.match(kaynaksiz, /<td class="sayi">3\.590,0<\/td>/, "kaynak yoksa alt satır çizilmez"); assert.match(kaynaksiz, /<td class="sayi">—<\/td><td class="sayi">—<\/td>/, "üretim serisinde değer yoksa çizgi");
  assert.doesNotMatch(html, /<\/td>\s+<td|<tr>\s+<td/, "tablo satırında boşluk metin düğümü yok");
  assert.match(html, /<th class="sayi">Enerji <span class="ui-birim">\[kWh\]<\/span><\/th>/, "birim köşeli ayraçta, sayı sütunu sağa hizalı");
});

test("sekme (çizim): uç yanıt vermeyince kart gizlenir ve numaralar kayar; okunamadıysa kart gizlenmez; izleyici rolünde alanlar pasif", () => {
  assert.deepEqual(kartlar(ciz(V.VeriSahaSekmesi, OZELLIK({ golge: null, pilot: null, edge: null }))), ["1 Veri kaynakları ve bağlantı durumu", "2 Santral bilgileri ve onay durumu", "3 Sensörler ve kalibrasyon"]);
  const hata = ciz(V.VeriSahaSekmesi, OZELLIK({ pilot: null, edge: null, pilotHata: "500 sunucu hatası" }));
  assert.equal(kartlar(hata).at(-1), "5 Sahaya bağlantı ön şartları ve saha veri toplayıcısı"); assert.match(metin(hata), /Ön şartlar ya da saha veri toplayıcısı okunamadı: 500 sunucu hatası\. Sayfayı yenileyin; sürerse destek\./);
  const bekliyor = metin(ciz(V.VeriSahaSekmesi, OZELLIK({ vy: null, vyDurum: "bekliyor", pilotHaz: undefined, golge: undefined, sens: null })));
  assert.doesNotMatch(bekliyor, /alınamadı|okunamadı/, "yüklenirken hata metni yazılmaz"); assert.match(bekliyor, /Veri kaynağı — yükleniyor…/);
  const alinamadi = metin(ciz(V.VeriSahaSekmesi, OZELLIK({ vy: null, vyDurum: "hata", pilotHaz: null })));
  assert.match(alinamadi, /Veri kaynağı bilgisi şu anda alınamadı\./); assert.match(alinamadi, /Pilot hazırlık bilgisi bu kez okunamadı\./);
  const izleyici = ciz(V.VeriSahaSekmesi, OZELLIK({ yazabilir: false }));
  assert.equal((izleyici.match(/<fieldset class="rol-alan" disabled="">/g) ?? []).length, 2, "kaynak ve sensör alanları (Kart 5 kapalı)"); assert.match(metin(izleyici), /İzleyici rolü: bağlantı ayarları salt okunur\./);
  assert.doesNotMatch(ciz(V.VeriSahaSekmesi, OZELLIK()), /<fieldset class="rol-alan" disabled/);
  assert.match(ciz(V.VeriSahaSekmesi, OZELLIK({ vadeGecti: true })), /<span class="ui-rozet uyari">vadesi geçen sensör var<\/span>/);
});

// ---------------------------------------------------------------- 6) kaynak ve stil bekçileri
test("kaynak: sunum bileşenleri API çağırmaz ve stil içe aktarmaz; beyan notu satır içi; beşinci kartın iç çekmeceleri her açılışta kapalı", () => {
  const veri = oku("../../src/features/santralim/VeriSaha.tsx"), acilir = oku("../../src/ui/Acilir.tsx"), hesap = oku("../../src/features/santralim/veriSahaHesap.ts"), s = oku("../../src/features/santralim/Santralim.tsx");
  // Faz 2 Adım 3: yasak ortak bileşenlerin tamamına genişledi (src/ui'deki her dosya; Acilir.tsx dahil)
  const uiDosyalari = readdirSync(new URL("../../src/ui/", import.meta.url)).filter((x) => /\.tsx?$/.test(x));
  assert.ok(uiDosyalari.includes("Acilir.tsx") && uiDosyalari.length >= 10, `src/ui dosyaları: ${uiDosyalari.join(" ")}`); void acilir;
  for (const [ad, k] of [["VeriSaha.tsx", yorumsuz(veri)], ["veriSahaHesap.ts", yorumsuz(hesap)], ...uiDosyalari.map((x) => [`ui/${x}`, yorumsuz(oku(`../../src/ui/${x}`))])] as [string, string][]) {
    assert.doesNotMatch(k, /\bapi\.[a-zA-Z]+\(|from "\.\.\/\.\.\/api\/client"/, `${ad}: API çağrısı Santralim.tsx'te kalır`); assert.doesNotMatch(k, /\.css"/, `${ad}: stil içe aktarmaz (Node'da çizilebilir)`);
    assert.doesNotMatch(k, /<select[\s>]/, `${ad}: yerel select yok`); assert.doesNotMatch(k, /fonts\.(googleapis|gstatic)\.com/, ad);
    assert.doesNotMatch(k, /window\.(prompt|alert)\(/, `${ad}: tarayıcı istem penceresi yok`);
  }
  assert.doesNotMatch(hesap, /from "react"|document\.|window\./, "hesap modülü saf: React ve tarayıcı yok");
  // beyan notu: eskiden tarayıcı istem penceresiydi; artık satır içi alan — gövde aynı (tamam + açıklama)
  assert.match(s, /const pilotKapi = \(kod: string, tamam: boolean, aciklama: string \| null\) => \{ setRefMesaj\(null\); api\.pilotKapi\(plantId, kod, \{ tamam, aciklama \}\)\.then\(setPilot\)\.catch\(/);
  assert.doesNotMatch(s, /window\.prompt\("Beyan notu/); assert.match(veri, /onClick=\{\(\) => \{ pilotKapi\(k\.kod, true, beyan\.not\.trim\(\) \|\| null\); setBeyan\(null\); \}\}>Beyanı kaydet<\/Dugme>/);
  assert.match(veri, /if \(e\.target\.checked\) setBeyan\(\{ kod: k\.kod, not: "" \}\); else \{ setBeyan\(null\); if \(k\.tamam\) pilotKapi\(k\.kod, false, null\); \}/, "işaret kaldırma doğrudan yazılır; yeni beyan «Beyanı kaydet» ile");
  // Kart 5 gövdesi yalnız açıkken bağlanır: yeniden açıldığında iç çekmeceler kapalı başlar
  assert.match(veri, /\{acik && \(\n\s+<div id="vs-saha-govde">/); assert.match(veri, /const \[sahaAcik, setSahaAcik\] = useState\(false\);/); assert.match(veri, /if \(kod === "saha"\) setSahaAcik\(true\);/);
  // sahte anahtar yok: toplayıcı anahtarı yalnız sunucu yanıtından
  assert.match(veri, /<code>\{edgeYeni\.anahtar\}<\/code>/); assert.doesNotMatch(veri, /Math\.random|pvqt_/);
  assert.match(s, /api\.edgeToplayiciOlustur\(plantId, ad \|\| "saha veri toplayıcısı"\)/); assert.match(s, /edgeYeniKapat=\{\(\) => setEdgeYeni\(null\)\}/);
  // tarihli bilgiler: gerçek sekmeye geçiş
  assert.match(s, /tarihliBilgiyeGit=\{\(\) => \{ setSekme\("ayar"\); window\.setTimeout\(\(\) => document\.getElementById\(PANEL_ID\)\?\.scrollIntoView\(\{ block: "start" \}\), 0\); \}\}/);
  assert.match(veri, /\{p\.golge !== null && <KiyasKarti /, "kıyas ucu yanıt vermediyse kart çizilmez (örnek veriyle doldurulmaz)");
  assert.match(veri, /<p>\{pilotHaz \? `\$\{pilotHaz\.kunye\.kabul_satiri\}\. ` : ""\}Eksik ve varsayılan alanlar onaylanamaz: önce gerçek değer girilir\. AC sınırı ve ölçüm sınırı tarihli santral bilgilerinden gelir\.<\/p>/, "Kart 3 kuralları ve kabul satırı başlıktaki açıklama kutusunda");
});

test("stil: veriSaha.css yalnız sekmeye, ui.css yalnız rapor yüzeyine kapsamlı; jeton tanımlamazlar; cam ve gradyan yok; yazı tipi kendi sunucumuzdan", () => {
  // Faz 2 Adım 3 (25.12.2026): ortak bileşen kuralları src/ui/ui.css'e taşındı. Kapsam doğrulaması iki dosyada ayrı ayrı (ve daha dar) uygulanır;
  // toplam seçici sayısı eşiği aynı (> 200): kural kaybolmadı, yer değiştirdi.
  const yorumsuzCss = (yol: string) => oku(yol).replace(/\/\*[\s\S]*?\*\//g, "");
  const secimleri = (kaynak: string) => kaynak.replace(/@media[^{]*\{/g, "").replace(/\{[^{}]*\}/g, "{}").split("{}").map((x) => x.replace(/\}/g, "").trim()).filter(Boolean).flatMap((x) => x.split(",").map((y) => y.trim()));
  const sekmeCss = yorumsuzCss("../../src/features/santralim/veriSaha.css"), uiCss = yorumsuzCss("../../src/ui/ui.css"); const css = sekmeCss + "\n" + uiCss;
  const secimler = secimleri(sekmeCss), uiSecimler = secimleri(uiCss);
  assert.ok(secimler.length + uiSecimler.length > 200, `seçici sayısı: ${secimler.length} + ${uiSecimler.length}`);
  assert.ok(secimler.length > 100 && uiSecimler.length > 100, "iki dosya da dolu");
  for (const sec of secimler) assert.match(sec, /^(\[data-tema="koyu"\] )?\.vs(?![a-z-])/, `sekme dosyasında kapsam dışı seçici: ${sec}`);
  // 26.12.2026 (Solargis seçici): .ui-acilir kuralları kapsamsızdır — kabuk (santral seçimi) ve henüz taşınmamış ekranlar da aynı seçiciyi kullanır (test/panel/secici.test.ts)
  for (const sec of uiSecimler) assert.match(sec, /^(\[data-tema="koyu"\] )?\.ui(-menu|-kutu|-acilir(-deger)?)?(?![a-z-])/, `ui.css'te kapsam dışı seçici: ${sec}`);
  assert.doesNotMatch(uiCss, /\.vs\b|vs-/, "ortak stil sekmeye bağlı değil");
  assert.doesNotMatch(css, /:root|(^|[\s,}])(html|body)\b/); assert.doesNotMatch(css, /backdrop-filter|filter\s*:|gradient\(/, "cam / bulanıklık / gradyan yok");
  assert.deepEqual([...new Set([...css.matchAll(/(?:^|[;{\s])(--[a-z0-9-]+)\s*:/g)].map((m) => m[1]).filter((j) => !j.startsWith("--vs-")))], [], "yalnız --vs- önekli jeton tanımlanır (index.css jetonları ezilmez)");
  // Faz 2 Adım 1 (25.12.2026, ürün sahibi kararı): sekmenin renkleri genel rapor jetonlarından gelir (index.css, açık ve koyu yüz); yerelde yalnız yazı, ölçek ve köşe
  // jetonları kalır. Önceki doğrulama («genel jeton kullanılmaz») Faz 1 yalıtımıydı; yerine daha sıkısı: her renk jetonu iki yüzde tanımlı ve dosyada ham renk yok.
  const genel = [...new Set([...css.matchAll(/var\((--[a-z0-9-]+)/g)].map((m) => m[1]).filter((j) => !j.startsWith("--vs-")))];
  assert.ok(genel.length >= 25, `genel jeton sayısı: ${genel.length}`);
  const taban = oku("../../src/index.css").replace(/\/\*[\s\S]*?\*\//g, ""); const koyuBas = taban.indexOf('[data-tema="koyu"] {');
  const acikBlok = taban.slice(taban.indexOf(":root {"), taban.indexOf("\n}")), koyuBlok = taban.slice(koyuBas, taban.indexOf("\n}", koyuBas));
  // yazı, ölçek ve köşe jetonları temaya göre değişmez: yalnız açık blokta tanımlıdır (Adım 2); renk jetonlarının hepsi iki yüzde de tanımlı
  const temasiz = /^--(font|display|mono|r|rk|r-hap|r-etiket|tr-[a-z]+)$/;
  for (const j of genel) { assert.match(acikBlok, new RegExp(`${j}:\\s`), `${j} açık yüzde tanımlı`); if (!temasiz.test(j)) assert.match(koyuBlok, new RegExp(`${j}:\\s`), `${j} koyu yüzde tanımlı`); }
  assert.ok(genel.filter((j) => !temasiz.test(j)).length >= 25, "renk jetonu sayısı");
  assert.doesNotMatch(css, /#[0-9a-fA-F]{3,8}\b|\b(rgb|rgba|hsl|hsla|oklch)\(/, "sekme stilinde ham renk yok: renk yalnız genel jetonlardan");
  // Faz 2 Adım 2 (25.12.2026): yazı, ölçek ve köşe de genel katmanda (--font, --tr-*, --r, --r-etiket); sekme stilinde yerel jeton kalmadı
  assert.doesNotMatch(css, /--vs-/, "yerel jeton kalmadı: sekme yalnız genel jetonlarla çizilir");
  const tanimli = new Set([...css.matchAll(/(--vs-[a-z0-9-]+)\s*:/g)].map((m) => m[1]));
  for (const j of new Set([...css.matchAll(/var\((--vs-[a-z0-9-]+)/g)].map((m) => m[1]))) assert.ok(tanimli.has(j), `${j} tanımlı`);
  assert.match(css, /\.vs \.vs-sart \{ display: grid; grid-template-columns: minmax\(22px, auto\) minmax\(0, 1fr\) auto;/, "«sistem» etiketi sütununu kendi genişliği kadar açar");
  assert.match(uiCss, /\[data-tema="koyu"\] \.ui, \[data-tema="koyu"\] \.ui-menu, \[data-tema="koyu"\] \.ui-kutu \{\s*color-scheme: dark;/, "koyu temada yerel takvim ve onay kutusu koyu çizilir");
  assert.match(uiCss, /\.ui-menu \{ position: fixed; z-index: \d+;/);
  assert.match(oku("../../src/shell/panelStil.ts"), /import "\.\.\/ui\/ui\.css";/, "ortak stil panel kabuğuyla birlikte, ekran stillerinden önce iner");
  // yazı tipi: paketten, yalnız bu ekranın parçasında; panel girişi ve vitrin yüklemez
  const s = oku("../../src/features/santralim/Santralim.tsx");
  // Faz 2 Adım 2 (25.12.2026): yazı tipi artık panelin tamamında; içe aktarım Santralim.tsx'ten panel kabuğuyla inen tembel parçaya taşındı (500 ağırlığı eklendi)
  const stilKatmani = oku("../../src/shell/panelStil.ts");
  for (const agirlik of ["400", "500", "600", "700"]) assert.ok(stilKatmani.includes(`import "@fontsource/ibm-plex-sans/${agirlik}.css";`), `IBM Plex Sans ${agirlik}`);
  assert.doesNotMatch(s, /ibm-plex-sans/, "Santralim.tsx yazı tipini kendisi yüklemez");
  assert.match(s, /import "\.\/veriSaha\.css";/); assert.match(oku("../../package.json"), /"@fontsource\/ibm-plex-sans": "\^5\./);
  for (const giris of ["../../src/fontlar.ts", "../../src/features/vitrin/fontlar.ts", "../../src/index.css", "../../index.html", "../../src/main.tsx", "../../src/shell/Kabuk.tsx"]) assert.doesNotMatch(oku(giris), /ibm-plex-sans/, `${giris}: açılış yüküne girmez`);
  assert.doesNotMatch(css + s, /fonts\.(googleapis|gstatic)\.com/);
  assert.doesNotMatch(oku("../../src/index.css"), /\.vs[\s.{-]|--vs-/, "genel stil dosyasına sekme kuralı eklenmedi");
});
