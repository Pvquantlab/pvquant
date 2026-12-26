// T4.5-C (F-02, F-12 örnek kip, F-16, F-17, D09-02) — takvim ve dönem: CİHAZIN saat dilimi hiçbir sonucu değiştirmez.
// Her senaryo dört cihaz diliminde (Europe/Istanbul, UTC, Asia/Tokyo, America/New_York) AYNI süreçte koşar: process.env.TZ değiştirilir ve
// değişimin gerçekten etkili olduğu getTimezoneOffset ile doğrulanır. Beklenenler elle, İstanbul takviminden yazılmıştır (ürün çıktısından değil).
// Gerçek modüller: lib/takvim, lib/donem, lib/paylasimSecim, lib/bicim, api/ornek. Tarayıcı DEĞİL (gerçek tarayıcı senaryosu: 03_Fable_Devir.md).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./t4-4-yukleyici.mjs", import.meta.url);

(globalThis as any).localStorage ??= { getItem: () => null, setItem() {}, removeItem() {} };
const tk = await import("../../src/lib/takvim.ts");
const dn = await import("../../src/lib/donem.ts");
const ps = await import("../../src/lib/paylasimSecim.ts");
const bc = await import("../../src/lib/bicim.ts");
const orn = await import("../../src/api/ornek.ts");

const CIHAZLAR: [string, number][] = [["Europe/Istanbul", -180], ["UTC", 0], ["Asia/Tokyo", -540], ["America/New_York", 300]];   // [dilim, Ocak'ta getTimezoneOffset]
const ILK_TZ = process.env.TZ;
/** f'yi dört cihaz diliminde koşar; sonuçların hepsi aynı olmalıdır. İlk dilimin sonucunu döner. */
function herCihazda<T>(f: () => T, ne = ""): T {
  const sonuc: [string, string][] = [];
  try {
    for (const [tz, ofset] of CIHAZLAR) {
      process.env.TZ = tz;
      assert.equal(new Date(2027, 0, 15, 12).getTimezoneOffset(), ofset, `cihaz dilimi gerçekten ${tz} oldu`);
      sonuc.push([tz, JSON.stringify(f())]);
    }
  } finally { if (ILK_TZ === undefined) delete process.env.TZ; else process.env.TZ = ILK_TZ; }
  for (const [tz, s] of sonuc) assert.equal(s, sonuc[0][1], `${ne} — ${tz} cihazı İstanbul cihazıyla aynı sonucu verir`);
  return JSON.parse(sonuc[0][1]) as T;
}
const an = (iso: string) => new Date(iso);
const TSI = (y: number, m: number, d: number, h = 12, mi = 0) => new Date(Date.UTC(y, m - 1, d, h - 3, mi));   // TSİ duvar saati → mutlak an

// ------------------------------------------------------------------ takvim yardımcıları
test("takvim: takvimde olmayan gün reddedilir — 2027-02-29 yok, 2028-02-29 var; ay uzunluğu, yüzyıl kuralı ve biçim", () => {
  const gecerli = ["2028-02-29", "2024-02-29", "2000-02-29", "2026-12-31", "2026-01-01", "2027-02-28"];
  const gecersiz = ["2027-02-29", "2026-02-30", "2100-02-29", "2026-04-31", "2026-13-01", "2026-00-10", "2026-01-00", "2026-1-1", "26-01-01", "2026-01-01T00:00", ""];
  herCihazda(() => { for (const g of gecerli) assert.equal(tk.gecerliGun(g), true, g); for (const g of gecersiz) assert.equal(tk.gecerliGun(g), false, g); return 1; });
  assert.ok(!Number.isNaN(Date.parse("2027-02-29T00:00:00Z")), "eski denetimin kullandığı Date.parse bu günü kabul ediyordu (kusurun koşulu)");
});

test("takvim: aynı mutlak an, dilime göre gün — 31 Ara 2026 21:30 UTC İstanbul ve Tokyo'da 1 Ocak, UTC ve New York'ta 31 Aralık", () => {
  const t = an("2026-12-31T21:30:00Z");
  assert.deepEqual(herCihazda(() => [tk.yerelGun(t), tk.yerelGun(t, "Europe/Istanbul"), tk.yerelGun(t, "Asia/Tokyo"), tk.yerelGun(t, "UTC"), tk.yerelGun(t, "America/New_York")]),
    ["2027-01-01", "2027-01-01", "2027-01-01", "2026-12-31", "2026-12-31"]);
  assert.deepEqual(herCihazda(() => [tk.yerelGun(an("2026-12-31T20:59:59Z")), tk.yerelGun(an("2026-12-31T21:00:00Z"))]), ["2026-12-31", "2027-01-01"], "gün sınırı 21:00 UTC");
});

test("takvim: 23 ve 25 saatlik günler (yaz saati geçişi) yerel dilimde; İstanbul'da her gün 24 saat; ay toplamları", () => {
  const r = herCihazda(() => ({
    berlin: [tk.gunSaati("2026-03-29", "Europe/Berlin"), tk.gunSaati("2026-10-25", "Europe/Berlin"), tk.gunSaati("2026-06-15", "Europe/Berlin")],
    newyork: [tk.gunSaati("2026-03-08", "America/New_York"), tk.gunSaati("2026-11-01", "America/New_York")],
    istanbul: [tk.gunSaati("2026-03-29"), tk.gunSaati("2026-10-25")],
    aylar: [tk.aralikSaati("2026-03-01", "2026-04-01", "Europe/Berlin"), tk.aralikSaati("2026-10-01", "2026-11-01", "Europe/Berlin"), tk.aralikSaati("2026-12-01", "2027-01-01"), tk.aralikSaati("2028-02-01", "2028-03-01")],
    basi: [new Date(tk.gunBasi("2027-01-01")).toISOString(), new Date(tk.gunBasi("2026-03-29", "Europe/Berlin")).toISOString(), new Date(tk.gunBasi("2026-03-30", "Europe/Berlin")).toISOString()],
  }));
  assert.deepEqual(r.berlin, [23, 25, 24]); assert.deepEqual(r.newyork, [23, 25]); assert.deepEqual(r.istanbul, [24, 24]);
  assert.deepEqual(r.aylar, [743, 745, 744, 696], "Mart 743, Ekim 745 (Berlin); Aralık 744; artık yıl Şubatı 29 × 24");
  assert.deepEqual(r.basi, ["2026-12-31T21:00:00.000Z", "2026-03-28T23:00:00.000Z", "2026-03-29T22:00:00.000Z"]);
});

test("takvim: ISO haftası yıl sınırında — 1 Oca 2027 → 2026 53. hafta; 30 Ara 2024 → 2025 1. hafta; gün ekleme artık günü atlar", () => {
  assert.deepEqual(herCihazda(() => [tk.isoHaftaGun("2027-01-01"), tk.isoHaftaGun("2027-01-03"), tk.isoHaftaGun("2027-01-04"), tk.isoHaftaGun("2024-12-30"), tk.isoHaftaGun("2021-01-03"), tk.isoHaftaGun("2026-12-27")]),
    [[2026, 53], [2026, 53], [2027, 1], [2025, 1], [2020, 53], [2026, 52]]);
  assert.deepEqual(herCihazda(() => [tk.gunEkle("2028-02-28", 1), tk.gunEkle("2027-02-28", 1), tk.gunEkle("2027-01-01", -1), tk.gunFarki("2026-12-01", "2027-01-01"), tk.haftaGunu("2027-01-01")]),
    ["2028-02-29", "2027-03-01", "2026-12-31", 31, 5]);
});

// ------------------------------------------------------------------ F-16: dönem seçici
test("F-16 kabul: 31 Ara 2026 21:30 UTC — İstanbul santrali için ilk ay HER cihazda 2027-01, ilk tamamlanmış gün 2026-12-31", () => {
  const t = an("2026-12-31T21:30:00Z");
  const r = herCihazda(() => ({ ay: dn.donemSecenekleri("ay", t).slice(0, 2), gun: dn.donemSecenekleri("gun", t)[0], hafta: dn.donemSecenekleri("hafta", t)[0],
    ceyrek: dn.donemSecenekleri("ceyrek", t)[0], yil: dn.donemSecenekleri("yil", t), varsayilan: (["gun", "hafta", "ay", "ceyrek", "yil"] as const).map((x) => dn.varsayilanDonem(x, t)) }), "dönem seçici");
  assert.deepEqual(r.ay, [{ kod: "2027-01", etiket: "Ocak 2027 (süren)" }, { kod: "2026-12", etiket: "Aralık 2026" }]);
  assert.deepEqual(r.gun, { kod: "2026-12-31", etiket: "31 Aralık 2026" });
  assert.deepEqual(r.hafta, { kod: "2026-W52", etiket: "2026, 52. hafta" }, "1 Oca 2027 (Cuma) − 7 gün = 25 Ara 2026: 52. hafta");
  assert.deepEqual(r.ceyrek, { kod: "2027-Q1", etiket: "2027, 1. çeyrek (süren)" });
  assert.deepEqual(r.yil, [{ kod: "2027", etiket: "2027 (süren)" }, { kod: "2026", etiket: "2026" }]);
  assert.deepEqual(r.varsayilan, ["2026-12-31", "2026-W52", "2026-12", "2026-Q4", "2026"], "varsayılanlar: son tam ay / çeyrek / yıl, en yeni tamamlanmış gün / hafta");
});

test("F-16: gün sınırının iki yanı — 20:59 UTC'de (İstanbul 31 Ara 23:59) Aralık sürüyor; yabancı santral kendi yerel kuralını korur", () => {
  const once = an("2026-12-31T20:59:00Z"), sonra = an("2026-12-31T21:30:00Z");
  assert.deepEqual(herCihazda(() => [dn.donemSecenekleri("ay", once)[0].kod, dn.donemSecenekleri("gun", once)[0].kod, dn.donemSecenekleri("yil", once)[0].kod]), ["2026-12", "2026-12-30", "2026"]);
  const yabanci = herCihazda(() => ({ ny: [dn.donemSecenekleri("ay", sonra, "America/New_York")[0].kod, dn.donemSecenekleri("gun", sonra, "America/New_York")[0].kod],
    tokyo: [dn.donemSecenekleri("ay", sonra, "Asia/Tokyo")[0].kod, dn.donemSecenekleri("gun", sonra, "Asia/Tokyo")[0].kod],
    berlinDst: dn.donemSecenekleri("gun", an("2026-03-28T23:30:00Z"), "Europe/Berlin")[0].kod }), "yabancı santral");
  assert.deepEqual(yabanci.ny, ["2026-12", "2026-12-30"], "New York santrali: yerel gün hâlâ 31 Aralık");
  assert.deepEqual(yabanci.tokyo, ["2027-01", "2026-12-31"]);
  assert.equal(yabanci.berlinDst, "2026-03-28", "Berlin santrali, 23 saatlik günün ilk yarım saati: dün = 28 Mart");
});

test("F-16: ay sonu, ISO haftası, yıl değişimi ve artık gün — seçenek listeleri", () => {
  const r = herCihazda(() => ({
    artik: [dn.donemSecenekleri("gun", TSI(2028, 2, 29, 0, 30))[0].kod, dn.donemSecenekleri("gun", TSI(2028, 3, 1, 0, 30))[0].kod, dn.donemSecenekleri("ay", TSI(2028, 3, 1, 0, 30)).slice(0, 2).map((x) => x.kod)],
    artikDegil: dn.donemSecenekleri("gun", TSI(2027, 3, 1, 0, 30))[0].kod,
    hafta: [dn.donemSecenekleri("hafta", TSI(2027, 1, 4, 0, 30))[0].kod, dn.donemSecenekleri("hafta", TSI(2027, 1, 11, 0, 30))[0].kod, dn.donemSecenekleri("hafta", TSI(2026, 1, 5, 12))[0].kod],
    aylar: dn.donemSecenekleri("ay", TSI(2027, 1, 31, 23, 59)).map((x) => x.kod), ceyrek: dn.donemSecenekleri("ceyrek", TSI(2027, 1, 1, 0, 30)).map((x) => x.kod),
    gunler: dn.donemSecenekleri("gun", TSI(2027, 1, 3, 12)).map((x) => x.kod),
  }));
  assert.deepEqual(r.artik, ["2028-02-28", "2028-02-29", ["2028-03", "2028-02"]]); assert.equal(r.artikDegil, "2027-02-28");
  assert.deepEqual(r.hafta, ["2026-W53", "2027-W01", "2026-W01"], "4 Oca 2027 Pazartesi: geçen hafta 2026'nın 53. haftası; 5 Oca 2026: geçen hafta 2026'nın 1. haftası (29 Ara–4 Oca)");
  assert.deepEqual(r.aylar, ["2027-01", "2026-12", "2026-11", "2026-10", "2026-09", "2026-08", "2026-07", "2026-06", "2026-05", "2026-04", "2026-03", "2026-02"]);
  assert.deepEqual(r.ceyrek, ["2027-Q1", "2026-Q4", "2026-Q3", "2026-Q2"]);
  assert.deepEqual(r.gunler.slice(0, 4), ["2027-01-02", "2027-01-01", "2026-12-31", "2026-12-30"]); assert.equal(r.gunler.length, 14);
});

test("F-16: dönem raporu seçenekleri ve «önceki ay» santralin gününden; cihazdan bağımsız", () => {
  const t = an("2026-12-31T21:30:00Z");
  const r = herCihazda(() => ({ ist: [dn.raporOncekiAy(t), dn.raporDonemSecenekleri(t)[0].kod, dn.raporDonemSecenekleri(t).at(-2)!.kod], ny: [dn.raporOncekiAy(t, "America/New_York"), dn.raporDonemSecenekleri(t, "America/New_York")[0].kod],
    ocak: dn.raporOncekiAy(TSI(2027, 1, 15)), mart: dn.raporOncekiAy(TSI(2028, 3, 1, 0, 30)) }));
  assert.deepEqual(r.ist, ["2026-12", "2026-12", "2027"]); assert.deepEqual(r.ny, ["2026-11", "2026-11"]); assert.equal(r.ocak, "2026-12"); assert.equal(r.mart, "2028-02");
});

// ------------------------------------------------------------------ F-02: «süren» notu (gerçek kip yanıtı ve örnek kip aynı kural)
test("F-02: dönemin son gününde pencere kırpılmamıştır ama dönem sürer → «(süren)»; kapanmış dönemde not yok; eski kayıt eski kuralla", () => {
  assert.equal(dn.donemSurenNotu({ kirpildi: false, suruyor: true }), " (süren)", "31 Aralık: sunucu kirpildi=false, suruyor=true");
  assert.equal(dn.donemSurenNotu({ kirpildi: true, suruyor: true }), " (süren)", "30 Aralık");
  assert.equal(dn.donemSurenNotu({ kirpildi: false, suruyor: false }), "", "1 Ocak: kapandı");
  assert.equal(dn.donemSurenNotu({ kirpildi: true, suren: false }), " (gece hesabı bekleniyor)", "örnek kip: kapandı ama gece hesabı henüz yok");
  assert.equal(dn.donemSurenNotu({ kirpildi: true }), " (süren)"); assert.equal(dn.donemSurenNotu({ kirpildi: false }), "", "alan yoksa (eski kayıt) eski kural");
});

// ------------------------------------------------------------------ F-17 / F-12 (örnek kip)
test("F-17: örnek kip dört cihazda aynı — dönem, süren, kayıt penceresi, hesap zamanı; hesap zamanı asla gelecekte değil", () => {
  const anlar = [TSI(2026, 12, 30, 12), TSI(2026, 12, 31, 12), TSI(2026, 12, 31, 23, 59), TSI(2027, 1, 1, 0, 30), TSI(2027, 1, 1, 3, 54), TSI(2027, 1, 1, 3, 55), TSI(2028, 2, 29, 12), TSI(2028, 3, 1, 0, 30)];
  const kodlar = ["2026-12", "2026-12-31", "2026-W53", "2026-Q4", "2026", "2027-01", "2028-02"];
  const r = herCihazda(() => anlar.map((t) => kodlar.map((k) => {
    const d = orn.ornekDonem(k, t); const o = orn.ornekFinansalEtki(k, t) as any;
    assert.ok(new Date(o.hesap_zamani).getTime() <= t.getTime(), `${k} @ ${t.toISOString()}: hesap ${o.hesap_zamani} gelecekte olamaz`);
    return [d.suren, d.kirpildi, d.saat, d.takvim_saat, d.bas, d.bit, d.takvim_bit, o.hesap_zamani, o.kayitli, o.uretim.gerceklesen.saat];
  })), "örnek kip");
  const aralik = (i: number) => r[i][0].slice(0, 8);
  assert.deepEqual(aralik(0), [true, true, 696, 744, "2026-12-01", "2026-12-30", "2027-01-01", "2026-12-30T03:55:00+03:00"], "30 Ara öğlen: sürüyor, kayıt 29 Ara sonuna kadar");
  assert.deepEqual(aralik(1), [true, true, 720, 744, "2026-12-01", "2026-12-31", "2027-01-01", "2026-12-31T03:55:00+03:00"], "31 Ara öğlen (son gün): sürüyor");
  assert.deepEqual(aralik(3), [false, true, 720, 744, "2026-12-01", "2026-12-31", "2027-01-01", "2026-12-31T03:55:00+03:00"], "1 Oca 00:30: dönem kapandı, gece hesabı bekleniyor (kesin kayıt değil)");
  assert.deepEqual(aralik(4), [false, true, 720, 744, "2026-12-01", "2026-12-31", "2027-01-01", "2026-12-31T03:55:00+03:00"], "1 Oca 03:54: hâlâ dünkü hesap");
  assert.deepEqual(aralik(5), [false, false, 744, 744, "2026-12-01", "2027-01-01", "2027-01-01", "2027-01-01T03:55:00+03:00"], "1 Oca 03:55: tam ay, kayıtlı");
  assert.deepEqual(r[6][6].slice(0, 7), [true, true, 672, 696, "2028-02-01", "2028-02-29", "2028-03-01"], "29 Şub 2028 öğlen: artık yıl Şubatı 696 saat, kayıt 28 Şub sonuna kadar");
});

test("F-12 (örnek kip): bugünün henüz yaşanmamış saatleri pencereye girmez, eksik ölçüm sayılmaz — günün her saatinde, dört cihazda", () => {
  const saatler = [0, 1, 3, 4, 9, 12, 18, 23];
  herCihazda(() => saatler.map((h) => {
    const t = TSI(2026, 12, 19, h, 30); const o = orn.ornekFinansalEtki("2026-12", t) as any; const d = o.donem;
    assert.ok(tk.gunBasi(d.bit) <= t.getTime(), `${h}:30 — pencere bitişi (${d.bit} 00:00 TSİ) şimdiden ileride değil`);
    assert.equal(d.saat, tk.aralikSaati(d.bas, d.bit), "pencere saati = takvim aritmetiği");
    const u = o.uretim.gerceklesen; const dis = u.kapsama.dislanan; const disToplam = (dis.eksik ?? 0) + (dis["bayrak:frozen_value"] ?? 0);
    assert.equal(u.saat + disToplam, d.saat, "ölçülen + dışlanan = pencere saati (pencere dışındaki gelecek saat hiçbir sayıma girmez)");
    assert.ok(d.takvim_saat === 744 && d.saat < 744, "takvim 744 saat ayrı alanda; tek başına hata değildir");
    return [d.bit, d.saat, u.saat, disToplam];
  }), "örnek kip saatleri");
  const sabah = orn.ornekFinansalEtki("2026-12", TSI(2026, 12, 19, 3, 30)) as any, ogle = orn.ornekFinansalEtki("2026-12", TSI(2026, 12, 19, 12)) as any;
  assert.deepEqual([sabah.donem.bit, sabah.donem.saat, ogle.donem.bit, ogle.donem.saat], ["2026-12-18", 408, "2026-12-19", 432], "03:55 öncesi kayıt 17 Ara sonuna, sonrası 18 Ara sonuna kadar");
});

test("F-17: örnek sağlık şeridi ve tahmin günleri cihazdan bağımsız; son ölçüm son tamamlanmış saat", () => {
  const t = TSI(2026, 12, 31, 23, 30);
  const r = herCihazda(() => { const s = orn.ornekSaglik(t) as any; return [orn.ornekSonOlcum(t).toISOString(), s.son_scada, s.son_scada_iso, orn.ornekTahmin("72h").gunluk.map((g: any) => g.tarih), orn.sonGeceHesabi(t).toISOString()]; });
  assert.deepEqual(r, ["2026-12-31T19:00:00.000Z", "31 Ara 2026", "2026-12-31T19:00:00.000Z", ["2026-07-30", "2026-07-31", "2026-08-01"], "2026-12-31T00:55:00.000Z"]);
});

// ------------------------------------------------------------------ D09-02: paylaşım bitişi
test("D09-02 kabul: 2027-02-29 reddedilir, 2028-02-29 geçerlidir; takvimde olmayan gün sunucuya gitmez", () => {
  const etkin = { id: "p", ad: "GES", kaynak: "secim" as const };
  const f = (bitis: string) => ({ santral: "p", eposta: "ortak@karsi.test", izinler: ["tahmin:oku"], bitis, takmaAd: "" });
  herCihazda(() => {
    assert.deepEqual(ps.dogrula(f("2027-02-29"), etkin, "2026-12-21"), ["bitiş tarihi geçersiz"]);
    assert.deepEqual(ps.dogrula(f("2026-02-30"), etkin, "2026-01-01"), ["bitiş tarihi geçersiz"]);
    assert.deepEqual(ps.dogrula(f("2027-13-01"), etkin, "2026-12-21"), ["bitiş tarihi geçersiz"]);
    assert.deepEqual(ps.dogrula(f("2028-02-29"), etkin, "2026-12-21"), []);
    assert.deepEqual(ps.dogrula(f(""), etkin, "2026-12-21"), [], "boş bitiş = süresiz (değişmedi)");
    return 1;
  });
});

test("D09-02: «bugün / dün» sunucunun gün sınırıyla (İstanbul) eşleşir — sınırın iki yanında, dört cihazda", () => {
  const etkin = { id: "p", ad: "GES", kaynak: "secim" as const };
  const f = (bitis: string) => ({ santral: "p", eposta: "ortak@karsi.test", izinler: ["tahmin:oku"], bitis, takmaAd: "" });
  const r = herCihazda(() => {
    const once = ps.paylasimBugun(an("2026-12-31T20:59:59Z")), sonra = ps.paylasimBugun(an("2026-12-31T21:00:00Z"));
    return { once, sonra,
      onceDun: ps.dogrula(f("2026-12-30"), etkin, once), onceBugun: ps.dogrula(f("2026-12-31"), etkin, once),
      sonraDun: ps.dogrula(f("2026-12-31"), etkin, sonra), sonraBugun: ps.dogrula(f("2027-01-01"), etkin, sonra), sonraIleri: ps.dogrula(f("2028-02-29"), etkin, sonra) };
  }, "paylaşım günü");
  assert.deepEqual([r.once, r.sonra], ["2026-12-31", "2027-01-01"], "piyasa günü 21:00 UTC'de döner");
  assert.deepEqual(r.onceDun, ["bitiş tarihi geçmişte kalamaz"]); assert.deepEqual(r.onceBugun, [], "bugün geçerli (o gün dâhil)");
  assert.deepEqual(r.sonraDun, ["bitiş tarihi geçmişte kalamaz"], "21:00 UTC'den sonra 31 Aralık DÜNdür: sunucu reddeder, istemci de (eski: UTC günüyle kabul ediyordu)");
  assert.deepEqual(r.sonraBugun, []); assert.deepEqual(r.sonraIleri, []);
});

// ------------------------------------------------------------------ gerçek kip: saat yazımı ve kaynak pinleri
test("F-16: saat yazımı cihazdan bağımsız — 03:55 TSİ gece hesabı her cihazda 03:55; santral dilimi verilirse o dilim", () => {
  assert.deepEqual(herCihazda(() => [bc.zamanTr("2026-12-19T00:55:00Z"), bc.zamanTr("2026-12-31T21:30:00Z"), bc.zamanTr("2026-12-19T00:55:00Z", "Europe/Berlin"), bc.zamanTr(null)]),
    ["19.12.2026 03:55 TSİ", "01.01.2027 00:30 TSİ", `19.12.2026 01:55 ${bc.saatDilimiEtiketi("Europe/Berlin")}`, "—"]);   // T4.5-Ek: dilim etiketi
});

test("kaynak pinleri: cihaz tarihinden gün türeten eski kalıplar kalktı; seçiciler işlevin dilimini kullanır", () => {
  const oku = (p: string) => readFileSync(new URL(`../../src/${p}`, import.meta.url), "utf8");
  const pay = oku("features/sayfalar/Paylasim.tsx");
  assert.match(pay, /const bugun = paylasimBugun\(\);/); assert.doesNotMatch(pay, /toISOString\(\)\.slice\(0, 10\)/);
  assert.doesNotMatch(oku("lib/paylasimSecim.ts"), /Date\.parse\(/);
  const don = oku("lib/donem.ts"); const govde = don.slice(don.indexOf("export function donemSecenekleri"), don.indexOf("export function varsayilanDonem"));
  assert.doesNotMatch(govde, /getFullYear|getMonth|getDate\(|setDate\(/, "dönem seçici cihazın yerel tarih parçalarını kullanmaz");
  const orn2 = oku("api/ornek.ts"); const dz = orn2.slice(orn2.indexOf("export function sonGeceHesabi"), orn2.indexOf("export function ornekSaatKumesi"));
  assert.doesNotMatch(dz, /getFullYear|getMonth|getDate\(|setDate\(|getHours|new Date\(\+/, "örnek dönem cihazın yerel tarih parçalarını kullanmaz");
  assert.match(oku("features/sayfalar/finans/FemUst.tsx"), /donemSecenekleri\(p\.tur, new Date\(\), tz\)/);
  assert.match(oku("features/sayfalar/FinansalEtki.tsx"), /varsayilanDonem\("ay", new Date\(\), santralTz\)/);
  assert.match(oku("features/sayfalar/FinansalEtki.tsx"), /\$\{donemSurenNotu\(o\.donem\)\}/);
  assert.match(oku("features/sayfalar/Digerleri.tsx"), /raporDonemSecenekleri\(new Date\(\), santralTz\)/);
  for (const d of ["features/sayfalar/Portfoyler.tsx", "features/sayfalar/Mutabakat.tsx", "features/sayfalar/Aylik.tsx"])
    assert.doesNotMatch(oku(d), /new Date\(\)\.get(Month|FullYear|Date)\(|d\.setMonth\(/, `${d}: cihaz tarihinden ay/gün türetilmez`);
});
