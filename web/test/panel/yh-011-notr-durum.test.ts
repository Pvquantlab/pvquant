// YH-011 asgari (27.12.2026; kapsamlı ürün denetimi G1-B03, G2-B01, G8-B10) — NÖTR «bugün ölçüm yok» durumu.
// Sorun: son geçerli ölçüm 20 saat eskiyken ve bugün hiç ölçüm yokken üst şerit «veri akışı sağlıklı», Santralim rozeti «veri güncel» diyordu.
// Kural: 48 saat eşiği ve sunucu kodu aynı. Sunucu `bugun_olcum` olgusunu ekler; ölçüm 48 saat içinde ama bugüne ait değilse şerit ve rozet
// NÖTR'dür (ışık gri, rozet nötr; ürün sahibi kararı), kaynağın ritim notu yazılır. Şerit «sağlıklı» hükmü vermez. Alan yoksa (eski sunucu) eski davranış.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { register } from "node:module";
register("./ts-cozucu.mjs", import.meta.url);
const { BUGUN_YOK_ETIKET, GUNCEL_ETIKET, VERI_DURUMU_ROZET, kaynakRitmi, tazelikDurumu, veriDurumuMetni, veriDurumuTuru } = await import("../../src/lib/durum.ts");
const { ornekSaglik } = await import("../../src/api/ornek.ts");

const oku = (yol: string) => readFileSync(fileURLToPath(new URL(yol, import.meta.url)), "utf8");
const SIMDI = Date.parse("2026-12-27T14:30:00Z");
const iso = (saatOnce: number) => new Date(SIMDI - saatOnce * 36e5).toISOString();
const EPIAS = { kaynak_kod: "epias", kaynak_ad: "EPİAŞ Şeffaflık", kaynak_etiket: "…", kaynak_ritim: "EPİAŞ Şeffaflık verisi günde bir kez, gece alınır" };
const SCADA = { kaynak_kod: "scada", kaynak_ad: "SCADA", kaynak_etiket: "…" };
const taze = (yas: number, bugun?: boolean) => ({ kod: "taze", nitelik: "olculmus", etiket: "veri güncel", yas_saat: yas, ...(bugun === undefined ? {} : { bugun_olcum: bugun }) });
const serit = (v: unknown, yas: number, kaynak?: unknown) => tazelikDurumu({ son_scada: "26 Ara 2026", son_scada_iso: iso(yas), kesinti_gun: Math.floor(yas / 24), veri_durumu: v as never, olcum_kaynagi: kaynak as never }, SIMDI);

test("YH-011: 48 saat içinde ama bugün ölçüm yok — şerit nötr (ışık gri), «sağlıklı» demez, kaynağın ritmini yazar", () => {
  const s = serit(taze(18.5, false), 18.5, EPIAS);
  assert.deepEqual(s, { kod: "bugun_yok", sinif: "nokta-isik--yok", metin: "bugün ölçüm yok · son geçerli ölçüm 19 saat önce · EPİAŞ Şeffaflık verisi günde bir kez, gece alınır" });
  // ritim bilinmiyorsa (tesis ölçümü) uydurulmaz
  assert.equal(serit(taze(20, false), 20, SCADA).metin, "bugün ölçüm yok · son geçerli ölçüm 20 saat önce");
  assert.equal(serit(taze(20, false), 20, null).metin, "bugün ölçüm yok · son geçerli ölçüm 20 saat önce");
  // gece yarısından hemen sonra: yarım saat önceki ölçüm dünündür — yine nötr, yeşil değil
  assert.equal(serit(taze(0.5, false), 0.5).sinif, "nokta-isik--yok");
  for (const y of [1, 18.5, 30, 47.9]) assert.doesNotMatch(serit(taze(y, false), y, EPIAS).metin, /sağlıklı|güncel/i, `yaş ${y}`);
  assert.equal(BUGUN_YOK_ETIKET, "bugün ölçüm yok");
});

test("YH-011: bugün ölçüm varsa «ölçüm güncel» (yeşil); şerit hiçbir durumda «sağlıklı» yazmaz", () => {
  assert.deepEqual(serit(taze(1.5, true), 1.5, EPIAS), { kod: "guncel", sinif: "nokta-isik--saglikli", metin: "ölçüm güncel · son geçerli ölçüm 2 saat önce" });
  assert.equal(GUNCEL_ETIKET, "ölçüm güncel");
  // eski sunucu (alan yok): durum eskisi gibi yeşil; metin sunucunun etiketi — «veri akışı sağlıklı» yok
  assert.deepEqual(serit(taze(20), 20), { kod: "guncel", sinif: "nokta-isik--saglikli", metin: "veri güncel · son geçerli ölçüm 20 saat önce" });
  const durumlar = [serit(taze(1, true), 1), serit(taze(20, false), 20, EPIAS), serit(taze(20), 20), serit({ kod: "gecikmis", etiket: "son ölçüm 2 gün önce", yas_saat: 50, bugun_olcum: false }, 50),
                    serit(undefined, 1), serit(null, 1), tazelikDurumu({ son_scada: null, kesinti_gun: null }, SIMDI)];
  for (const d of durumlar) assert.doesNotMatch(d.metin, /sağlıklı/i, d.metin);
  assert.doesNotMatch(oku("../../src/lib/durum.ts").split("export function tazelikDurumu")[1], /metin: [`"][^`"]*sağlıklı/, "şerit metinlerinde «sağlıklı» sözcüğü kalmadı");
});

test("YH-011: öteki durumlar değişmedi — ölçüm hiç yok (gri), 48 saati aşmış (amber), günlük kesinti, gelecek", () => {
  assert.deepEqual(tazelikDurumu({ son_scada: null, kesinti_gun: null, olcum_kaynagi: EPIAS }, SIMDI), { kod: "yok", sinif: "nokta-isik--yok", metin: "Ölçüm verisi henüz yüklenmedi" });
  assert.deepEqual(serit({ kod: "gecikmis", nitelik: "gecikmis", etiket: "son ölçüm 2 gün önce", yas_saat: 50, bugun_olcum: false }, 50, EPIAS),
    { kod: "gecikmis", sinif: "nokta-isik--gecikti", metin: "son ölçüm 2 gün önce · son geçerli ölçüm 50 saat önce" });
  assert.equal(tazelikDurumu({ son_scada: "20 Ara 2026", son_scada_iso: iso(170), kesinti_gun: 7, veri_durumu: taze(170, false) as never }, SIMDI).kod, "kesinti");
  assert.equal(serit({ ...taze(0, true), kod: "gelecek" }, -3).kod, "gelecek");
  assert.equal(serit(taze(1, false), -3).kod, "gelecek", "ham zaman ilerideyse nötr de gösterilmez");
});

test("YH-011: Santralim rozeti şeritle aynı kuraldan — nötr rozet «bugün ölçüm yok», açıklamada süre ve ritim", () => {
  assert.equal(veriDurumuTuru(taze(18.5, false), iso(18.5), SIMDI), "bugun_yok"); assert.equal(VERI_DURUMU_ROZET.bugun_yok, "rozet-notr");
  assert.deepEqual(veriDurumuMetni(taze(18.5, false), iso(18.5), SIMDI, EPIAS), { tur: "bugun_yok", etiket: "bugün ölçüm yok", aciklama: "son geçerli ölçüm 19 saat önce; EPİAŞ Şeffaflık verisi günde bir kez, gece alınır" });
  assert.deepEqual(veriDurumuMetni(taze(18.5, false), iso(18.5), SIMDI), { tur: "bugun_yok", etiket: "bugün ölçüm yok", aciklama: "son geçerli ölçüm 19 saat önce" });
  assert.deepEqual(veriDurumuMetni(taze(2, true), iso(2), SIMDI, EPIAS), { tur: "saglikli", etiket: "ölçüm güncel", aciklama: "son geçerli ölçüm 2 saat önce" });
  assert.deepEqual(veriDurumuMetni(taze(20), iso(20), SIMDI), { tur: "saglikli", etiket: "veri güncel", aciklama: "son geçerli ölçüm 20 saat önce" }, "eski sunucu: eski davranış");
  // şerit ile rozet aynı girdide aynı hükmü verir (olumlu / nötr / uyarı)
  const SINIF = { "nokta-isik--saglikli": "rozet-ok", "nokta-isik--yok": "rozet-notr", "nokta-isik--gecikti": "rozet-uyari" } as const;
  for (const [v, y] of [[taze(1, true), 1], [taze(18.5, false), 18.5], [taze(47, false), 47], [taze(20), 20], [{ kod: "gecikmis", etiket: "son ölçüm 2 gün önce", yas_saat: 50, bugun_olcum: false }, 50]] as const)
    assert.equal(VERI_DURUMU_ROZET[veriDurumuMetni(v as never, iso(y), SIMDI).tur], SINIF[serit(v, y).sinif], `yaş ${y}`);
  assert.equal(kaynakRitmi(EPIAS), EPIAS.kaynak_ritim); assert.equal(kaynakRitmi(SCADA), null); assert.equal(kaynakRitmi({ kaynak_ritim: "  " }), null); assert.equal(kaynakRitmi(null), null);
});

test("YH-011: ekran ve sunucu bağlantıları (kaynak sabitleri); örnek kip sunucunun alanını üretir", () => {
  const kabuk = oku("../../src/shell/Kabuk.tsx"), santralim = oku("../../src/features/santralim/Santralim.tsx"), parca = oku("../../src/features/sayfalar/parcalar.tsx");
  assert.match(kabuk, /tazelik\.kod === "guncel" \|\| tazelik\.kod === "bugun_yok" \? tazelik\.metin/, "nötr durum uyarı rengi almaz");
  assert.equal((santralim.match(/<VeriDurumu d=\{s\.veri_durumu\} sonIso=\{s\.son_scada_iso\} kaynak=\{s\.olcum_kaynagi\}/g) ?? []).length, 3, "Santralim'in üç rozeti kaynağı geçirir");
  assert.doesNotMatch(santralim, /<VeriDurumu d=\{s\.veri_durumu\} sonIso=\{s\.son_scada_iso\} (kucuk=\{false\} )?\/>/);
  assert.match(parca, /veriDurumuMetni\(d, sonIso, undefined, kaynak\)/);
  const kalite = oku("../../../src/pvquant/services/kalite_sozlugu.py"), uygunluk = oku("../../../src/pvquant/services/olcum_uygunluk_service.py");
  assert.match(kalite, /ek\["bugun_olcum"\] = /); assert.match(kalite, /TAZELIK_ESIK_SAAT = 48\.0/, "eşik değişmedi");
  assert.ok(uygunluk.includes('"epias": "EPİAŞ Şeffaflık verisi günde bir kez, gece alınır"'));
  // örnek kip: son ölçüm = son tamamlanmış saat → gündüz «ölçüm güncel»; gece yarısından sonraki ilk saatte dünün ölçümü → nötr
  const gunduz = ornekSaglik(new Date("2026-07-30T10:30:00Z"));
  assert.equal(gunduz.veri_durumu!.bugun_olcum, true); assert.equal(tazelikDurumu(gunduz, Date.parse("2026-07-30T10:30:00Z")).metin, "ölçüm güncel · son geçerli ölçüm 2 saat önce");
  const gece = ornekSaglik(new Date("2026-07-29T21:30:00Z"));   // 30.07 00:30 TSİ; son ölçüm 29.07 23:00 TSİ
  assert.equal(gece.veri_durumu!.bugun_olcum, false); assert.equal(tazelikDurumu(gece, Date.parse("2026-07-29T21:30:00Z")).kod, "bugun_yok");
});
