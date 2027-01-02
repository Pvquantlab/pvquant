/** Paket 7 (T-02, T-10, F-06) — gün kapsamı web tarafında YENİDEN HESAPLANMAZ; sunucunun ortak yardımcısının çıktısı gösterilir.
 *  Girdi satırları sunucunun gerçek çıktı biçimidir (gun_kapsami.GunKapsami.sozluk; aynı senaryolar Python testinde:
 *  tests/test_p8_t01_t02_gun_kapsami.py, KANIT/D05 M00–M13). Hedef gün 22 Haz 2026 (İstanbul), 3 günlük pencere. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { gunKapsamiNotu, haftaKapsamiNotu } = await import("../../src/lib/durum.ts");
const { gunlukToplamlar } = await import("../../src/features/sayfalar/tahminPencere.ts");
const oku = (p: string) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");

const TZ = "Europe/Istanbul";
const TAM = { gun: "2026-06-22", kapsam: "tam", gecerli_gunduz_saat: 14, beklenen_gunduz_saat: 14, saat: 24, takvim_saat: 24, neden: null, aciklama: "" };
const KISMI = { ...TAM, kapsam: "kismi", gecerli_gunduz_saat: 13, saat: 23, neden: "eksik", aciklama: "kısmi: 13/14 gündüz saati" };
const VERI_YOK = { ...TAM, kapsam: "veri_yok", gecerli_gunduz_saat: 0, saat: 10, neden: "eksik", aciklama: "gündüz saatleri için tahmin yok (hava verisi eksik)" };
const UFUK = { ...TAM, gun: "2026-06-23", kapsam: "kismi", gecerli_gunduz_saat: 7, saat: 13, neden: "ufuk", aciklama: "tahmin günün 7/14 gündüz saatini kapsıyor" };

/** 21 Haz 00:00 İstanbul'dan 72 saat; gündüz (06–19 yerel) 500 kW, gece 0. `atla(yerelGun, yerelSaat)` true ise satır yok. */
function seri(atla: (gun: number, saat: number) => boolean = () => false, saatSayisi = 72) {
  const bas = Date.UTC(2026, 5, 20, 21, 0, 0), out: { ts: string; p50_kw: number; p10_kw: number | null; p90_kw: number | null }[] = [];
  for (let i = 0; i < saatSayisi; i++) {
    const gun = Math.floor(i / 24), saat = i % 24;
    if (atla(gun, saat)) continue;
    const kw = saat >= 6 && saat <= 19 ? 500 : 0;
    out.push({ ts: new Date(bas + i * 36e5).toISOString(), p50_kw: kw, p10_kw: kw * 0.8, p90_kw: kw * 1.2 });
  }
  return out;
}

test("not sözlüğü: tam günde not yok; kısmi ve veri yok günde sunucunun açıklaması; alan yoksa (eski sunucu) not yok", () => {
  assert.equal(gunKapsamiNotu(TAM), null); assert.equal(gunKapsamiNotu(null), null); assert.equal(gunKapsamiNotu(undefined), null);
  assert.equal(gunKapsamiNotu(KISMI), "kısmi: 13/14 gündüz saati");
  assert.equal(gunKapsamiNotu(VERI_YOK), "gündüz saatleri için tahmin yok (hava verisi eksik)");
  assert.equal(gunKapsamiNotu(UFUK), "tahmin günün 7/14 gündüz saatini kapsıyor");
  assert.equal(gunKapsamiNotu({ kapsam: "kismi" }), "kısmi gün"); assert.equal(gunKapsamiNotu({ kapsam: "veri_yok", aciklama: "" }), "tahmin yok");
  assert.equal(haftaKapsamiNotu(null), null); assert.equal(haftaKapsamiNotu({ gun: 7, tam: 7, kismi: 0, veri_yok: 0 }), null);
  assert.equal(haftaKapsamiNotu({ gun: 7, tam: 5, kismi: 1, veri_yok: 1 }), "eksik ya da kısmi gün: 2");
});

test("tam veri: kapsam verilse de verilmese de günlük toplamlar AYNI (sayılar değişmez)", () => {
  const s = seri();
  const eski = gunlukToplamlar(s, TZ);
  const yeni = gunlukToplamlar(s, TZ, [{ ...TAM, gun: "2026-06-21" }, TAM, { ...TAM, gun: "2026-06-23" }]);
  assert.deepEqual(yeni, eski);
  assert.deepEqual(eski.map((g) => [g.etiket, g.p50Kwh, g.saat, g.kismi, g.kapsamNotu]), [["21 Haz", 7000, 24, false, null], ["22 Haz", 7000, 24, false, null], ["23 Haz", 7000, 24, false, null]]);
});

test("M03/M04: gündüz satırı yok, gece 0 kW var → toplam «0» değil boş; satır yerinde ve açıklamalı (eski: 0 kWh, kısmi yıldızıyla)", () => {
  const s = seri((gun, saat) => gun === 1 && saat >= 6 && saat <= 19);
  const eski = gunlukToplamlar(s, TZ);
  assert.equal(eski[1].p50Kwh, 0, "eski davranış: gece satırlarının toplamı 0 kWh");
  const yeni = gunlukToplamlar(s, TZ, [VERI_YOK]);
  assert.equal(yeni.length, 3); assert.equal(yeni[1].etiket, "22 Haz"); assert.equal(yeni[1].p50Kwh, null); assert.equal(yeni[1].p10Kwh, null);
  assert.equal(yeni[1].kapsamNotu, "gündüz saatleri için tahmin yok (hava verisi eksik)"); assert.equal(yeni[2].p50Kwh, 7000, "sonraki gün öne kaymaz");
});

test("M01/M02: hiç satırı olmayan ara gün listeden KAYBOLMAZ (eski: 21 ve 23 Haziran art arda)", () => {
  const s = seri((gun) => gun === 1);
  assert.deepEqual(gunlukToplamlar(s, TZ).map((g) => g.etiket), ["21 Haz", "23 Haz"]);
  const yeni = gunlukToplamlar(s, TZ, [{ ...VERI_YOK, saat: 0 }]);
  assert.deepEqual(yeni.map((g) => [g.etiket, g.p50Kwh, g.saat]), [["21 Haz", 7000, 24], ["22 Haz", null, 0], ["23 Haz", 7000, 24]]);
  assert.equal(yeni[1].kismi, true); assert.equal(yeni[1].kapsamNotu, "gündüz saatleri için tahmin yok (hava verisi eksik)");
});

test("M06/M07: öğlen 1 saat eksik → toplam var olan saatlerin toplamı, sunucunun notuyla işaretli", () => {
  const yeni = gunlukToplamlar(seri((gun, saat) => gun === 1 && saat === 12), TZ, [KISMI]);
  assert.equal(yeni[1].p50Kwh, 6500); assert.equal(yeni[1].saat, 23); assert.equal(yeni[1].kismi, true); assert.equal(yeni[1].kapsamNotu, "kısmi: 13/14 gündüz saati");
});

test("M09: gerçek sıfır üretim günü tam gündür — 0 kWh sayı olarak kalır, not yok", () => {
  const s = seri().map((x, i) => (Math.floor(i / 24) === 1 ? { ...x, p50_kw: 0, p10_kw: 0, p90_kw: 0 } : x));
  const yeni = gunlukToplamlar(s, TZ, [TAM]);
  assert.equal(yeni[1].p50Kwh, 0); assert.equal(yeni[1].kapsamNotu, null); assert.equal(yeni[1].kismi, false);
});

test("öngörü ufku: kuyruktaki gece kırpığı eskisi gibi düşer; ufuk kırpığı «eksik» sayılmaz; kuyruktaki GÜNDÜZÜ EKSİK gün düşmez", () => {
  const kuyruk = seri(() => false, 75);                                     // 3 gün + 3 gece saati
  assert.equal(gunlukToplamlar(kuyruk, TZ, [{ ...UFUK, gun: "2026-06-24", kapsam: "veri_yok", aciklama: "tahmin bu günü kapsamıyor" }]).length, 3);
  const yarim = seri((gun, saat) => gun === 2 && saat >= 13);              // son gün 13:00'te biter (ufuk)
  const y = gunlukToplamlar(yarim, TZ, [UFUK]);
  assert.equal(y[2].kismi, true); assert.equal(y[2].kapsamNotu, null, "ufuk kırpığı yıldızla (*) anlatılır; eksik notu yazılmaz"); assert.equal(y[2].p50Kwh, 3500);
  const sonGunEksik = seri((gun, saat) => gun === 2 && saat >= 6 && saat <= 19);   // son günün gündüzü yok, gece 0 var
  assert.equal(gunlukToplamlar(sonGunEksik, TZ).length, 2, "eski davranış: gün sessizce düşer");
  const d = gunlukToplamlar(sonGunEksik, TZ, [{ ...VERI_YOK, gun: "2026-06-23" }]);
  assert.equal(d.length, 3); assert.equal(d[2].p50Kwh, null); assert.equal(d[2].kapsamNotu, "gündüz saatleri için tahmin yok (hava verisi eksik)");
});

test("yüzeyler sunucunun kapsamını kullanır: Santralim kartları ve 7 gün tablosu, Genel bakış, Tahminler tablosu, portföy KPI", () => {
  const santralim = oku("src/features/santralim/Santralim.tsx");
  assert.match(santralim, /gunKapsamiNotu\(o\.bugun_kapsam\) \?\? "gün sonu itibarıyla"/);
  assert.match(santralim, /gunKapsamiNotu\(o\.yarin_kapsam\) \?\?/);
  assert.match(santralim, /haftaKapsamiNotu\(o\.hafta_kapsam\) \?\?/);
  assert.match(santralim, /gunKapsamiNotu\(g\.kapsam\) && <span className="hucre-alt soluk t-kucuk"/);
  const istemci = oku("src/api/client.ts");
  assert.match(istemci, /gunler: g\.gunler\.map\(\(x, i\) => \(\{ etiket: x\.etiket, mwh: x\.mwh, kapsam: g\.gunler_kapsam\?\.\[i\] \?\? null \}\)\)/, "mwh null geçirilir (eski: ?? 0)");
  assert.doesNotMatch(istemci, /mwh: x\.mwh \?\? 0/);
  const genel = oku("src/features/genel/GenelBakis.tsx");
  assert.match(genel, /gunKapsamiNotu\(b\.beklenen_kapsam\)/); assert.match(genel, /gunKapsamiNotu\(y\.beklenen_kapsam\)/);
  const tahminler = oku("src/features/sayfalar/Tahminler.tsx");
  assert.match(tahminler, /gunlukToplamlar\(dilim\.saatlik, ozet\.tz, seri\?\.gun_kapsami \?\? \[\]\)/);
  assert.match(tahminler, /g\.p50Kwh == null \? "—" : sayiTr\(g\.p50Kwh \/ 1000, mwhOndalik\(g\.p50Kwh\)\)/);   // YH-006: tablo MWh (kapsam kuralı aynı: null → tire)
  assert.match(oku("src/features/sayfalar/portfoy/GenelBakis.tsx"), /k\.yarin\.kapsam_notu && <div className="pf-kpi-alt">/);
  // kapsam istemcide yeniden hesaplanmaz: güneş konumu ya da gündüz saati sayımı web kaynağında yok
  assert.doesNotMatch(oku("src/lib/durum.ts"), /beklenen_gunduz_saat\s*[-+*/]/);
});
