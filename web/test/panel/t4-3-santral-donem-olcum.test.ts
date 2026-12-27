import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { ornekDonem, ornekFinansalEtki, ornekSaglik, ornekSonOlcum, sonGeceHesabi } = await import("../../src/api/ornek.ts");
const { tazelikDurumu } = await import("../../src/lib/durum.ts");
const oku = (p: string) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");

/** T4.3 (19.12.2026) — Duet bağımsız denetimi F-01…F-04: aynı ayda santral değişimi, süren dönem/hesap zamanı, örnek zaman çizelgesi, üst şerit tazelik ışığı. */

// T4.5-C (F-17): D(...) TSİ duvar saatidir (Europe/Istanbul, yıl boyu UTC+3) — mutlak an olarak kurulur. Eski tanım `new Date(y, m - 1, d, h, mi)` cihazın yerel
// saatini kullanıyordu: beklentiler yalnız İstanbul cihazında «TSİ» anlamına geliyordu (UTC'de ürün de cihaz saatini kullandığı için tesadüfen geçiyor, Tokyo'da
// düşüyordu). Ürün artık cihazdan bağımsız piyasa dilimini kullanır; aşağıdaki beklenti DEĞERLERİ değişmedi, yalnız girdinin anlamı sabitlendi.
const D = (y: number, m: number, d: number, h = 12, mi = 0) => new Date(Date.UTC(y, m - 1, d, h - 3, mi));

test("T4.3 F-02: hesap zamanı asla gelecekte değil — 03:54'te dünkü, 03:55'te bugünkü gece hesabı", () => {
  assert.equal(+sonGeceHesabi(D(2026, 12, 19, 3, 54)), +D(2026, 12, 18, 3, 55));
  assert.equal(+sonGeceHesabi(D(2026, 12, 19, 3, 55)), +D(2026, 12, 19, 3, 55));
  assert.equal(+sonGeceHesabi(D(2026, 12, 19, 3, 56)), +D(2026, 12, 19, 3, 55));
  assert.equal(+sonGeceHesabi(D(2026, 12, 19, 0, 0)), +D(2026, 12, 18, 3, 55));
  for (const simdi of [D(2026, 12, 19, 1), D(2026, 12, 31, 12), D(2027, 1, 1, 1), D(2024, 2, 29, 3, 55)])
    for (const kod of ["2026-12-18", "2026-W51", "2026-12", "2026-Q4", "2026", "2024-02"]) {
      const o = ornekFinansalEtki(kod, simdi) as any;
      assert.ok(new Date(o.hesap_zamani).getTime() <= simdi.getTime(), `${kod} @ ${simdi.toISOString()}: hesap ${o.hesap_zamani}`);
      assert.equal(o.kayitli, !o.donem.kirpildi, `${kod}: kapanmamış/hesaplanmamış dönem kesin kayıt değildir`);
    }
});

test("T4.3 F-02: dönem tablosu — takvim, süren, kayıt penceresi ayrı (son günden önceki gün / son gün / ertesi gün × saatler)", () => {
  const satir = (kod: string, simdi: Date) => { const d = ornekDonem(kod, simdi); return [d.suren, d.kirpildi, d.saat, d.takvim_saat, d.bas, d.bit]; };
  // AY: 30 Ara (son günden önceki gün), 31 Ara öğlen (son gün: sürüyor, pencere 30 Ara sonu), 1 Oca 01:00 (kapandı ama gece hesabı yok), 1 Oca 03:55 (kapandı, hesap var → tam)
  assert.deepEqual(satir("2026-12", D(2026, 12, 30)), [true, true, 696, 744, "2026-12-01", "2026-12-30"]);
  assert.deepEqual(satir("2026-12", D(2026, 12, 31)), [true, true, 720, 744, "2026-12-01", "2026-12-31"]);
  assert.deepEqual(satir("2026-12", D(2027, 1, 1, 1)), [false, true, 720, 744, "2026-12-01", "2026-12-31"]);
  assert.deepEqual(satir("2026-12", D(2027, 1, 1, 3, 55)), [false, false, 744, 744, "2026-12-01", "2027-01-01"]);
  assert.deepEqual(satir("2026-12", D(2027, 1, 2)), [false, false, 744, 744, "2026-12-01", "2027-01-01"]);
  // GÜN: bugün → pencere boş (takvim korunur); dün 03:54 → henüz yok; dün 03:55 → tam
  assert.deepEqual(satir("2026-12-19", D(2026, 12, 19, 12)), [true, true, 0, 24, "2026-12-19", "2026-12-20"]);
  assert.deepEqual(satir("2026-12-18", D(2026, 12, 19, 3, 54)), [false, true, 0, 24, "2026-12-18", "2026-12-19"]);
  assert.deepEqual(satir("2026-12-18", D(2026, 12, 19, 3, 55)), [false, false, 24, 24, "2026-12-18", "2026-12-19"]);
  // HAFTA (W51 = 14–20 Ara): 19 Ara öğlen → 14–18 = 120 saat; 21 Ara 01:00 → 144 (20 Ara hesabı yok); 21 Ara 04:00 → 168
  assert.deepEqual(satir("2026-W51", D(2026, 12, 19)), [true, true, 120, 168, "2026-12-14", "2026-12-19"]);
  assert.deepEqual(satir("2026-W51", D(2026, 12, 21, 1)), [false, true, 144, 168, "2026-12-14", "2026-12-20"]);
  assert.deepEqual(satir("2026-W51", D(2026, 12, 21, 4)), [false, false, 168, 168, "2026-12-14", "2026-12-21"]);
  // ÇEYREK ve YIL: 31 Ara öğlen süren (pencere 30 Ara sonu), 1 Oca 00:00 kapandı ama hesap yok
  assert.deepEqual(satir("2026-Q4", D(2026, 12, 31)), [true, true, 2184, 2208, "2026-10-01", "2026-12-31"]);
  assert.deepEqual(satir("2026", D(2027, 1, 1, 0)), [false, true, 8736, 8760, "2026-01-01", "2026-12-31"]);
  assert.deepEqual(satir("2026", D(2027, 1, 1, 3, 55)), [false, false, 8760, 8760, "2026-01-01", "2027-01-01"]);
  // ARTIK ŞUBAT 2024: 29 Şub öğlen sürüyor (28 gün = 672), 1 Mar 03:55 tam 696
  assert.deepEqual(satir("2024-02", D(2024, 2, 29)), [true, true, 672, 696, "2024-02-01", "2024-02-29"]);
  assert.deepEqual(satir("2024-02", D(2024, 3, 1, 3, 55)), [false, false, 696, 696, "2024-02-01", "2024-03-01"]);
  // geçmiş dönemler değişmedi (T4.2 tablosu)
  assert.deepEqual(satir("2026-06", D(2026, 12, 19)), [false, false, 720, 720, "2026-06-01", "2026-07-01"]);
  assert.deepEqual(satir("2026-10", D(2026, 12, 19)), [false, false, 744, 744, "2026-10-01", "2026-11-01"]);
});

test("T4.3 F-02: süren Aralık örneği — hesap zamanı son gece 03:55 TSİ, kayıtlı değil, not takvim/hesap/gelecek saatleri ayırır", () => {
  const simdi = D(2026, 12, 19, 12); const o = ornekFinansalEtki("2026-12", simdi) as any;
  assert.equal(o.hesap_zamani, "2026-12-19T03:55:00+03:00"); assert.equal(o.kayitli, false); assert.equal(o.donem.saat, 432);
  assert.match(o.uretim.notlar[0], /Dönem takvimi 744 saat; gece hesabı \(2026-12-19 03:55\) itibarıyla 432 saat hesaba girdi, kalan 312 saat gelecek/);
  const t = ornekFinansalEtki("2026-10", simdi) as any; assert.equal(t.kayitli, true); assert.equal(t.hesap_zamani, "2026-11-01T03:55:00+03:00");
  assert.equal(t.toplam.tutar_tl, 2326200, "Ekim kontrol örneği değişmedi");
});

test("T4.3 F-01: özet şeridi ve finansal etki aynı son ölçümü kullanır; Haziran tam örnek; son ölçümden sonraki saatler ölçülmüş sayılmaz", () => {
  const simdi = D(2026, 12, 19, 12); const son = ornekSonOlcum(simdi);
  assert.equal(+son, +D(2026, 12, 19, 11), "son ölçüm = son tamamlanmış saat");
  const sg = ornekSaglik(simdi) as any;
  assert.equal(sg.son_scada_iso, son.toISOString()); assert.equal(sg.kesinti_gun, 0); assert.equal(sg.veri_durumu.kod, "taze" /* Paket 6 (F-14): örnek kip sunucu sözlüğünü üretir; eski beklenti «guncel» idi (kanit/06_F14_F15_F12/once) */); assert.equal(sg.veri_durumu.yas_saat, 1);
  const haz = ornekFinansalEtki("2026-06", simdi) as any; assert.deepEqual([haz.donem.saat, haz.uretim.gerceklesen.saat], [720, 697], "Haziran tam örnek korunur");
  const ara = ornekFinansalEtki("2026-12", simdi) as any; assert.ok(ara.uretim.gerceklesen.saat <= 432);
  // kesinti örneği: son ölçüm 10 Ara 23:00 → 11–18 Ara penceresi ölçümsüz; eksik = 432 − ölçülen; tutarlar yine ölçülen saatten
  const kes = ornekFinansalEtki("2026-12", simdi, { sonOlcum: D(2026, 12, 10, 23) }) as any; const u = kes.uretim;
  assert.ok(u.gerceklesen.saat <= 240, `ölçülen ${u.gerceklesen.saat} ≤ 240`); assert.equal(u.gerceklesen.saat + u.gerceklesen.kapsama.dislanan.eksik + u.gerceklesen.kapsama.dislanan["bayrak:frozen_value"], 432);
  assert.match(u.notlar[1], /saati son geçerli ölçümden sonra/);
  assert.equal(u.gerceklesen.mwh, Math.round(u.gerceklesen.saat * 1198.2 / 720 * 10) / 10, "MWh ölçülen saatten bağımsız hesaplandı");
  assert.ok(Math.abs(kes.gelir.toplam.tutar_tl - u.gerceklesen.mwh * 2000) < 1, "gelir = ölçülen MWh × 2.000");
  // ölçüm hiç yok (bugünün günlük dönemi): tutar null, sıfır değil
  const bos = ornekFinansalEtki("2026-12-19", simdi) as any;
  assert.equal(bos.donem.saat, 0); assert.equal(bos.toplam.tutar_tl, null); assert.equal(bos.gelir.toplam.tutar_tl, null); assert.equal(bos.uretim.gerceklesen.mwh, null); assert.equal(bos.kayitli, false);
  const kesTam = ornekFinansalEtki("2026-06", simdi, { sonOlcum: D(2026, 5, 31, 23) }) as any;
  assert.equal(kesTam.uretim.gerceklesen.saat, 0); assert.equal(kesTam.toplam.tutar_tl, null); assert.equal(kesTam.uretim.sapma.olcumsuz_program_mwh, 0, "ölçüm yok ≠ gerçek sıfır: gece saatlerinin program MWh değeri 0 (gerçek sıfır) ayrı alandadır");
  assert.equal(oku("src/api/ornek.ts").includes('son_scada: "30 Nis 2026"'), false, "sabit son SCADA kalktı");
});

test("T4.3 F-03: tek tazelik kuralı — gecikmiş saatlik ölçümde yeşil ışık yok; 31 saat gecikme amber + metin; bilgi eksik gri; açık alarm karışmaz", () => {
  const sag = (v: any, kesinti: number | null = 0) => tazelikDurumu({ son_scada: "18 Ara 2026", kesinti_gun: kesinti, veri_durumu: v });
  assert.deepEqual(sag({ kod: "gecikmis", etiket: "veri gecikmiş", yas_saat: 31 }, 1), { kod: "gecikmis", sinif: "nokta-isik--gecikti", metin: "veri gecikmiş · son geçerli ölçüm 31 saat önce" });
  assert.deepEqual(sag({ kod: "yok", etiket: "ölçüm yok", yas_saat: null }), { kod: "gecikmis", sinif: "nokta-isik--gecikti", metin: "ölçüm yok" });
  assert.deepEqual(sag({ kod: "guncel", etiket: "veri güncel", yas_saat: 1.4 }), { kod: "guncel", sinif: "nokta-isik--saglikli", metin: "veri güncel · son geçerli ölçüm 1 saat önce" });   // YH-011: şerit «sağlıklı» demez; alan yokken sunucunun etiketi
  assert.equal(sag(undefined).sinif, "nokta-isik--yok"); assert.match(sag(undefined).metin, /saatlik tazelik bilgisi yok/);
  assert.equal(sag(null).sinif, "nokta-isik--yok");
  assert.deepEqual(sag({ kod: "guncel", etiket: "veri güncel", yas_saat: 1 }, 3), { kod: "kesinti", sinif: "nokta-isik--gecikti", metin: "3 gündür yeni veri yok" }, "günlük kesinti saatlik tazelikten önce");
  assert.equal(tazelikDurumu({ son_scada: null, kesinti_gun: null }).sinif, "nokta-isik--yok");
  const k = oku("src/shell/Kabuk.tsx");
  assert.match(k, /const tazelik = tazelikDurumu\(sg\);/); assert.match(k, /className=\{"nokta-isik " \+ tazelik\.sinif\}/);
  assert.equal(/nokta-isik--saglikli/.test(k), false, "Kabuk ışık sınıfını kendisi seçmez (tek kural lib/durum)");
  assert.match(k, /tazelik\.kod === "guncel" \|\| tazelik\.kod === "bugun_yok" \? tazelik\.metin : <span key="tazelik" className="meta-uyari">\{tazelik\.metin\}<\/span>/);   // YH-011
});

test("T4.3 F-04: sonuç, geçmiş ve saatlik döküm istek bağlamına bağlı (santral · dönem · üretim · pozisyon); eski yanıt yeni bağlamı ezmez; tercih korunur", () => {
  const f = oku("src/features/sayfalar/FinansalEtki.tsx");
  assert.match(f, /const bagAnahtar = \(p: string, k: string, u: string \| null, poz: "program" \| "uretim"\) => `\$\{p\}\|\$\{k\}\|\$\{u \?\? ""\}\|\$\{poz\}`;/);
  assert.match(f, /const anahtar = bagAnahtar\(plantId, kod, uretim, pozisyon\); const anahtarRef = useRef\(anahtar\);/);
  // T4.4 (F-20): beklenti güncellendi. Eski satır `const o = oHam === null ? null : anahtarRef.current === anahtar ? … : undefined` idi; `null`
  // (hata / boş) durumu bağlama bağlı olmadığından A'nın hata görünümü B başlığı altında bir kare çiziliyordu (KANIT/D03 t13 F20_1–3).
  assert.match(f, /const o = anahtarRef\.current !== anahtar \? undefined : oHam === null \? null : donemUyumlu\(oHam, kod\);/, "çizim anında yabancı bağlamın sonucu VE hata durumu iskelet");
  assert.match(f, /let acik = true; anahtarRef\.current = bagAnahtar\(plantId, kod, uretim, pozisyon\); setO\(donemUyumlu\(bellektekiSonuc\(plantId, kod, uretim, pozisyon\), kod\)\); setGecmis\(undefined\);/);
  assert.match(f, /const gecmisAc = \(\) => \{ if \(gecmis !== undefined\) return; const k = anahtar; api\.finansalEtkiGecmis\(plantId, kod\)\.then\(\(v\) => \{ if \(anahtarRef\.current === k\) setGecmis\(v\); \}, \(\) => \{ if \(anahtarRef\.current === k\) setGecmis\(null\); \}\); \};/);
  assert.equal(/then\(setGecmis,/.test(f), false, "geç gelen geçmiş yanıtı doğrudan yazılmaz");
  assert.match(f, /<details className="katla fem-katla" open=\{gecmisAcik\} onToggle=/, "geçmiş açık tercihi çerçeve yeniden kurulunca korunur");
  const d = oku("src/features/sayfalar/finans/DonemSonucu.tsx");
  assert.match(d, /const baglamRef = useRef\(`\$\{plantId\}\|\$\{pencereGun\}`\);/);
  assert.match(d, /if \(baglamRef\.current !== k\) \{ baglamRef\.current = k; setV\(undefined\); \}/, "santral/pencere değişince eski döküm düşer, yeniden istenir");
  assert.match(d, /const vG = baglamRef\.current === `\$\{plantId\}\|\$\{pencereGun\}` \? v : undefined;/);
  assert.match(d, /\{!acik \|\| vG === undefined \? <SatirlarIskeleti satir=\{4\} \/> : vG === null \?/);
  assert.equal(/\bv\.satirlar|\{v && <p/.test(d), false, "ham v çizilmez");
  assert.match(d, /useState\(dokumAcikTercih\)/); assert.match(d, /open=\{acik\} onToggle=\{\(e\) => \{ dokumAcikTercih = e\.currentTarget\.open; setAcik\(e\.currentTarget\.open\); \}\}/);
  assert.match(d, /api\.dengesizlikSaatlik\(plantId, Math\.max\(14, Math\.min\(365, pencereGun \|\| 30\)\), 48\)/, "«son 48 saat» anlamı korunur");
});
